import json

import pytest
from fastapi.testclient import TestClient
from erlobiznes.web_app import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def isolated_save_path(tmp_path, monkeypatch):
    """Point SAVE_PATH into tmp_path so tests never touch the real tempdir."""
    from erlobiznes import web_app

    path = tmp_path / "erlo_save.json"
    monkeypatch.setattr(web_app, "SAVE_PATH", str(path))
    # Language persists on the shared app (and in saves); pin it so message
    # assertions stay in the default Polish regardless of ambient state.
    web_app.app.state.game.set_lang("pl")
    return path


def _roll_to_pending(mocker):
    """Reset, then deterministically land on Ateny (idx 3)."""
    client.post("/reset")
    mocker.patch.object(app.state.game.dice, "roll", side_effect=[1, 2])
    return client.post("/roll").json()


def test_read_main():
    response = client.get("/")
    assert response.status_code == 200
    assert "ErloBiznes" in response.text


def test_get_state():
    response = client.get("/state")
    assert response.status_code == 200
    data = response.json()
    assert "players" in data
    assert "board" in data
    assert "current_player_idx" in data


def test_roll_dice(mocker):
    client.post("/reset")
    mocker.patch.object(app.state.game.dice, "roll", side_effect=[1, 3])

    idx1 = 0

    response = client.post("/roll")
    assert response.status_code == 200
    data = response.json()
    assert "messages" in data
    assert data["rolled_by"] == idx1
    assert data["state"]["current_player_idx"] == (idx1 + 1) % 2

    moves = data["moves"]
    assert isinstance(moves, list) and len(moves) > 0
    for move in moves:
        roll = move["roll"]
        assert 2 <= roll["total"] <= 12
        pair = roll["rolls"][0]
        assert len(pair) == 2
        for d in pair:
            assert 1 <= d <= 6
        assert roll["total"] == sum(pair)
        assert move["end"] == (move["start"] + roll["total"]) % 40
    for prev, nxt in zip(moves, moves[1:]):
        assert nxt["start"] == prev["end"]


def test_roll_returns_chance_card_for_popup(mocker):
    client.post("/reset")
    game = app.state.game
    card = next(c for c in game.red_deck.cards if c.text == "Wracasz do Startu")
    game.red_deck.deck.remove(card)
    game.red_deck.deck.insert(0, card)
    mocker.patch.object(game.dice, "roll", side_effect=[3, 4])

    data = client.post("/roll").json()

    assert data["popups"] == [
        {
            "kind": "chance",
            "title": "Wracasz do Startu",
            "message": game.messages["card_move_start"],
        }
    ]
    assert any("Wracasz do Startu:" in m for m in data["messages"])


def test_chance_charge_defers_to_payment_modal(mocker):
    client.post("/reset")
    game = app.state.game
    p = game.players[0]
    p.money = 50
    wieden = game.board.fields[39]
    p.properties.append(wieden)
    card = next(
        c
        for c in game.red_deck.cards
        if c.text == "Płacisz składkę ubezpieczeniową 200 $"
    )
    game.red_deck.deck.remove(card)
    game.red_deck.deck.insert(0, card)
    mocker.patch.object(game.dice, "roll", side_effect=[3, 4])

    data = client.post("/roll").json()

    assert data["state"]["pending_payment"] == {
        "player_idx": 0,
        "amount": 200,
        "recipient_idx": None,
        "reason": "card",
    }
    assert data["state"]["game_over"] is False
    assert data["state"]["players"][0]["bankrupt"] is False
    assert data["state"]["players"][0]["money"] == 50

    mortgage = client.post(
        "/mortgage", json={"player_idx": 0, "property_id": wieden["id"]}
    ).json()
    assert mortgage["state"]["players"][0]["money"] == 450
    assert mortgage["state"]["pending_payment"] is not None

    resolved = client.post("/payment/resolve").json()
    assert resolved["state"]["pending_payment"] is None
    assert resolved["state"]["players"][0]["bankrupt"] is False
    assert resolved["state"]["players"][0]["money"] == 250
    assert resolved["state"]["current_player_idx"] == 1


def test_roll_returns_jail_popup(mocker):
    client.post("/reset")
    game = app.state.game
    jail_idx = next(
        i for i, f in enumerate(game.board.fields) if f["type"] == "go_to_jail"
    )
    game.players[0].position = (jail_idx - 3) % 40
    mocker.patch.object(game.dice, "roll", side_effect=[1, 2])

    data = client.post("/roll").json()

    assert data["popups"] == [
        {
            "kind": "info",
            "title": game.messages["popup_jail_title"],
            "message": game.messages["go_to_jail"].format(name=game.players[0].name),
        }
    ]
    assert game.players[0].in_jail is True


def test_roll_blocked_while_purchase_pending(mocker):
    data = _roll_to_pending(mocker)
    assert data["state"]["pending_purchase"] is not None
    idx = data["state"]["current_player_idx"]

    state_resp = client.get("/state")
    assert state_resp.json()["pending_purchase"] is not None

    response = client.post("/roll")
    data = response.json()
    assert any("musi najpierw zdecydować" in m for m in data["messages"])
    assert data["moves"] == []
    assert data["state"]["pending_purchase"] is not None
    assert data["state"]["current_player_idx"] == idx


def test_purchase_decide_buy_advances_turn(mocker):
    _roll_to_pending(mocker)

    response = client.post("/purchase/decide", json={"decision": "buy"})
    assert response.status_code == 200
    data = response.json()
    assert any("kupił" in m for m in data["messages"])

    state = data["state"]
    assert state["pending_purchase"] is None
    prop_names = [p["name"] for p in state["players"][0]["properties"]]
    assert "Ateny" in prop_names
    assert state["players"][0]["money"] == 3000 - 120
    assert state["current_player_idx"] == 1


def test_purchase_decide_decline_leaves_unowned(mocker):
    _roll_to_pending(mocker)

    response = client.post("/purchase/decide", json={"decision": "decline"})
    assert response.status_code == 200
    data = response.json()
    assert any("nie kupił" in m for m in data["messages"])

    state = data["state"]
    assert state["pending_purchase"] is None
    assert state["players"][0]["properties"] == []
    assert state["current_player_idx"] == 1


def test_purchase_decide_invalid_body_rejected():
    response = client.post("/purchase/decide", json={"decision": "foo"})
    assert response.status_code == 422


def test_roll_after_game_over_shape():
    app.state.game.game_over = True
    response = client.post("/roll")
    data = response.json()
    assert data["state"]["game_over"] is True
    assert data["moves"] == []
    app.state.game.game_over = False


def test_reset_game():
    client.post("/roll")
    response = client.post("/reset")
    assert response.status_code == 200
    data = response.json()
    assert data["message"] == "Game reset"

    state_resp = client.get("/state")
    state = state_resp.json()
    assert state["current_player_idx"] == 0
    for p in state["players"]:
        assert p["position"] == 0
        assert p["money"] == 3000


def test_reset_banker_idx_bool_falls_back_to_zero():
    # bool is an int subclass (True == 1); must not be accepted as idx 1.
    resp = client.post("/reset", json={"banker_idx": True})
    assert resp.status_code == 200
    banker_idx = resp.json()["state"]["banker_idx"]
    assert banker_idx == 0
    assert type(banker_idx) is int
    assert client.get("/state").json()["banker_idx"] == 0


def test_reset_banker_idx_out_of_range_falls_back_to_zero():
    resp = client.post("/reset", json={"banker_idx": 99})
    assert resp.status_code == 200
    assert resp.json()["state"]["banker_idx"] == 0
    assert client.get("/state").json()["banker_idx"] == 0


def test_reset_banker_idx_valid_accepted():
    resp = client.post("/reset", json={"banker_idx": 1})
    assert resp.status_code == 200
    assert resp.json()["state"]["banker_idx"] == 1
    client.post("/reset")


class TestPersistenceWeb:
    def test_roll_writes_save_file(self, mocker, isolated_save_path):
        client.post("/reset")
        mocker.patch.object(app.state.game.dice, "roll", side_effect=[1, 3])
        resp = client.post("/roll")
        assert resp.status_code == 200

        assert isolated_save_path.exists()
        data = json.loads(isolated_save_path.read_text())
        assert "players" in data
        assert data["version"] == 1

    def test_reset_persists_fresh_game_and_language(self, isolated_save_path):
        isolated_save_path.write_text("{}")
        client.post("/lang", json={"lang": "es"})
        resp = client.post("/reset")
        assert resp.status_code == 200
        assert resp.json()["state"]["lang"] == "es"
        assert isolated_save_path.exists()
        data = json.loads(isolated_save_path.read_text())
        assert data["lang"] == "es"
        assert data["players"][0]["money"] == 3000

    def test_debug_state_disabled_without_env(self, monkeypatch):
        monkeypatch.delenv("ERLO_ALLOW_INJECTION", raising=False)
        resp = client.post("/debug/state", json={"state": {}})
        assert resp.status_code == 403

    def test_debug_state_injects_full_state(self, monkeypatch):
        monkeypatch.delenv("ERLO_ALLOW_INJECTION", raising=False)
        monkeypatch.setenv("ERLO_ALLOW_INJECTION", "1")

        client.post("/reset")
        payload_state = app.state.game.save()
        payload_state["players"][0]["money"] = 777
        payload_state["players"][0]["position"] = 13
        payload_state["current_player_idx"] = 0

        resp = client.post("/debug/state", json={"state": payload_state})
        assert resp.status_code == 200
        assert resp.json()["message"] == "state injected"

        after = client.get("/state").json()
        assert after["players"][0]["money"] == 777
        assert after["players"][0]["position"] == 13
        assert after["current_player_idx"] == 0

        client.post("/reset")

    def test_game_over_state_reports_winner(self, monkeypatch):
        monkeypatch.delenv("ERLO_ALLOW_INJECTION", raising=False)
        monkeypatch.setenv("ERLO_ALLOW_INJECTION", "1")

        client.post("/reset")
        payload_state = app.state.game.save()
        payload_state["game_over"] = True
        payload_state["players"][0]["money"] = -100
        payload_state["current_player_idx"] = 0

        resp = client.post("/debug/state", json={"state": payload_state})
        assert resp.status_code == 200

        after = client.get("/state").json()
        assert after["game_over"] is True
        assert after["winner"] == after["players"][1]["name"]

        client.post("/reset")

    def test_trade_blocked_after_game_over(self, monkeypatch):
        # A post-game trade would mutate final balances while `winner` is
        # already pinned, so the end screen could show a winner whose money
        # no longer matches the scoreboard.
        monkeypatch.delenv("ERLO_ALLOW_INJECTION", raising=False)
        monkeypatch.setenv("ERLO_ALLOW_INJECTION", "1")

        client.post("/reset")
        payload_state = app.state.game.save()
        payload_state["game_over"] = True
        payload_state["players"][0]["money"] = 500
        payload_state["players"][1]["money"] = 100
        payload_state["current_player_idx"] = 0
        assert (
            client.post("/debug/state", json={"state": payload_state}).status_code
            == 200
        )

        before = client.get("/state").json()
        offer = client.post(
            "/trade/offer",
            json={
                "proposer_idx": 0,
                "target_idx": 1,
                "property_name": "Saloniki",
                "price": 1,
                "action": "sell",
            },
        )
        assert offer.status_code == 200
        assert offer.json()["messages"] == []
        after_offer = client.get("/state").json()
        assert after_offer["players"][0]["money"] == before["players"][0]["money"]

        respond = client.post(
            "/trade/respond", json={"responder_idx": 1, "response": "accept"}
        )
        assert respond.status_code == 200
        assert respond.json()["messages"] == []
        after_respond = client.get("/state").json()
        assert after_respond["players"][1]["money"] == before["players"][1]["money"]

        client.post("/reset")


class TestAuctionWeb:
    def test_roll_blocked_during_auction(self, mocker):
        client.post("/reset")
        app.state.game.active_auction = {
            "field": 3,
            "starting_price": 60,
            "current_bid": 0,
            "current_bidder": None,
            "auction_turn": 0,
            "pass_count": 0,
            "original_player": 0,
        }

        response = client.post("/roll")
        data = response.json()
        assert any("Trwa licytacja" in m for m in data["messages"])
        assert data["moves"] == []
        assert data["state"]["active_auction"] is not None

        app.state.game.active_auction = None

    def test_auction_bid_endpoint_advances_turn_on_close(self, mocker):
        client.post("/reset")
        app.state.game.active_auction = {
            "field": 3,
            "starting_price": 60,
            "current_bid": 0,
            "current_bidder": None,
            "auction_turn": 0,
            "pass_count": 0,
            "original_player": 0,
        }
        app.state.game.current_player_idx = 0

        response = client.post("/auction/bid", json={"player_idx": 0, "amount": 100})
        assert response.status_code == 200
        data = response.json()
        assert any("licytuje" in m for m in data["messages"])
        assert data["state"]["active_auction"]["current_bid"] == 100
        assert data["state"]["active_auction"]["auction_turn"] == 1

        response = client.post("/auction/pass", json={"player_idx": 1})
        assert response.status_code == 200
        data = response.json()
        assert any("wygrywa licytację" in m for m in data["messages"])
        assert data["state"]["active_auction"] is None
        assert data["state"]["current_player_idx"] == 1

        client.post("/reset")

    def test_auction_pass_endpoint_advances_turn_on_close(self, mocker):
        client.post("/reset")
        app.state.game.active_auction = {
            "field": 3,
            "starting_price": 60,
            "current_bid": 0,
            "current_bidder": None,
            "auction_turn": 0,
            "pass_count": 0,
            "original_player": 0,
        }
        app.state.game.current_player_idx = 0

        response = client.post("/auction/pass", json={"player_idx": 0})
        assert response.status_code == 200
        data = response.json()
        assert any("Pole pozostaje własnością banku" in m for m in data["messages"])
        assert data["state"]["active_auction"] is None
        assert data["state"]["current_player_idx"] == 1

        client.post("/reset")

    def test_auction_pass_with_no_auction_does_not_500(self):
        # Regression: with no auction open, original_player was None and the
        # endpoint computed (None + 1) -> TypeError -> HTTP 500. Reachable by
        # double-clicking the pass button.
        client.post("/reset")

        response = client.post("/auction/pass", json={"player_idx": 0})
        assert response.status_code == 200
        data = response.json()
        assert data["state"]["active_auction"] is None
        assert data["state"]["current_player_idx"] == 0

        # Second click, same state: still no crash, turn still unmoved.
        response = client.post("/auction/pass", json={"player_idx": 0})
        assert response.status_code == 200
        assert response.json()["state"]["current_player_idx"] == 0

        client.post("/reset")

    def test_auction_bid_rejected_wrong_turn(self):
        client.post("/reset")
        app.state.game.active_auction = {
            "field": 3,
            "starting_price": 60,
            "current_bid": 0,
            "current_bidder": None,
            "auction_turn": 0,
            "pass_count": 0,
            "original_player": 0,
        }

        response = client.post("/auction/bid", json={"player_idx": 1, "amount": 100})
        assert response.status_code == 200
        data = response.json()
        assert any("Nie twoja kolej" in m for m in data["messages"])

        app.state.game.active_auction = None

    def test_decline_starts_auction(self, mocker):
        client.post("/reset")
        mocker.patch.object(app.state.game.dice, "roll", side_effect=[1, 2])
        response = client.post("/roll")
        data = response.json()
        assert data["state"]["pending_purchase"] is not None

        response = client.post("/purchase/decide", json={"decision": "decline"})
        data = response.json()
        assert any("Licytacja" in m for m in data["messages"])
        assert data["state"]["active_auction"] is not None
        assert data["state"]["active_auction"]["starting_price"] == 60
        assert data["state"]["current_player_idx"] == 1

        client.post("/reset")

    def test_full_auction_flow_roll_decline_bid_pass(self, mocker):
        client.post("/reset")
        g = app.state.game
        # Player 1's later roll lands on tax (4), not random chance.
        mocker.patch.object(g.dice, "roll", side_effect=[1, 2, 1, 3])

        resp = client.post("/roll").json()
        assert resp["state"]["pending_purchase"] is not None
        assert resp["state"]["current_player_idx"] == 0

        resp = client.post("/purchase/decide", json={"decision": "decline"}).json()
        assert resp["state"]["active_auction"] is not None
        assert resp["state"]["active_auction"]["original_player"] == 0
        assert resp["state"]["current_player_idx"] == 1

        resp = client.post("/auction/bid", json={"player_idx": 1, "amount": 100}).json()
        assert resp["state"]["active_auction"]["auction_turn"] == 0
        assert resp["state"]["current_player_idx"] == 0

        resp = client.post("/auction/pass", json={"player_idx": 0}).json()
        assert resp["state"]["active_auction"] is None
        assert resp["state"]["current_player_idx"] == 1

        resp = client.post("/roll").json()
        assert resp["state"]["current_player_idx"] == 0

        client.post("/reset")

    def test_full_auction_flow_no_bids(self, mocker):
        client.post("/reset")
        g = app.state.game
        # First roll lands on unowned Ateny (3); after the auction, player 1
        # rolls 4 onto the tax field (no random chance-card branch).
        mocker.patch.object(g.dice, "roll", side_effect=[1, 2, 1, 3])

        client.post("/roll")
        resp = client.post("/purchase/decide", json={"decision": "decline"}).json()
        assert resp["state"]["current_player_idx"] == 1
        assert resp["state"]["active_auction"]["original_player"] == 0

        resp = client.post("/auction/pass", json={"player_idx": 1}).json()
        assert resp["state"]["active_auction"] is None
        assert resp["state"]["current_player_idx"] == 1

        resp = client.post("/roll").json()
        assert resp["state"]["current_player_idx"] == 0

        client.post("/reset")
