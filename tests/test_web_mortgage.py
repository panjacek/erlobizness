import pytest
from fastapi.testclient import TestClient
from erlobiznes.web_app import app

client = TestClient(app)

SALONIKI_ID = 2  # board.fields[1], price 120, mortgage 60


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


def _inject(monkeypatch, mutate):
    """Reset, mutate a save payload, inject via /debug/state. Returns state."""
    monkeypatch.setenv("ERLO_ALLOW_INJECTION", "1")
    client.post("/reset")
    payload = app.state.game.save()
    mutate(payload)
    resp = client.post("/debug/state", json={"state": payload})
    assert resp.status_code == 200
    return client.get("/state").json()


def _own_saloniki(payload, money=3000, current=0, mortgaged=False):
    payload["players"][0]["money"] = money
    payload["players"][0]["property_ids"] = [SALONIKI_ID]
    payload["players"][0]["mortgaged_ids"] = [SALONIKI_ID] if mortgaged else []
    payload["current_player_idx"] = current


class TestMortgageWeb:
    def test_mortgage_adds_money_and_marks(self, monkeypatch):
        _inject(monkeypatch, _own_saloniki)
        resp = client.post(
            "/mortgage", json={"player_idx": 0, "property_id": SALONIKI_ID}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert any("zastawia" in m for m in data["messages"])
        assert data["state"]["players"][0]["money"] == 3000 + 60
        assert data["state"]["players"][0]["properties"][0]["mortgaged"] is True

    def test_mortgage_blocked_wrong_turn(self, monkeypatch):
        def setup(payload):
            _own_saloniki(payload, current=1)

        _inject(monkeypatch, setup)
        resp = client.post(
            "/mortgage", json={"player_idx": 0, "property_id": SALONIKI_ID}
        )
        data = resp.json()
        assert any("Nie twoja kolej" in m for m in data["messages"])
        assert data["state"]["players"][0]["money"] == 3000
        assert data["state"]["players"][0]["properties"][0]["mortgaged"] is False

    def test_double_mortgage_rejected(self, monkeypatch):
        _inject(monkeypatch, _own_saloniki)
        client.post("/mortgage", json={"player_idx": 0, "property_id": SALONIKI_ID})
        resp = client.post(
            "/mortgage", json={"player_idx": 0, "property_id": SALONIKI_ID}
        )
        data = resp.json()
        assert any("już zastawiona" in m for m in data["messages"])
        assert data["state"]["players"][0]["money"] == 3000 + 60

    def test_mortgage_game_over_guard(self, monkeypatch):
        def setup(payload):
            _own_saloniki(payload)
            payload["game_over"] = True

        _inject(monkeypatch, setup)
        resp = client.post(
            "/mortgage", json={"player_idx": 0, "property_id": SALONIKI_ID}
        )
        data = resp.json()
        assert data["messages"] == []
        assert data["state"]["players"][0]["money"] == 3000


class TestUnmortgageWeb:
    def test_unmortgage_pays_cost_and_clears(self, monkeypatch):
        def setup(payload):
            _own_saloniki(payload, mortgaged=True)

        _inject(monkeypatch, setup)
        resp = client.post(
            "/unmortgage", json={"player_idx": 0, "property_id": SALONIKI_ID}
        )
        assert resp.status_code == 200
        data = resp.json()
        assert any("wykupuje" in m for m in data["messages"])
        assert data["state"]["players"][0]["money"] == 3000 - 66
        assert data["state"]["players"][0]["properties"][0]["mortgaged"] is False

    def test_unmortgage_blocked_wrong_turn(self, monkeypatch):
        def setup(payload):
            _own_saloniki(payload, mortgaged=True, current=1)

        _inject(monkeypatch, setup)
        resp = client.post(
            "/unmortgage", json={"player_idx": 0, "property_id": SALONIKI_ID}
        )
        data = resp.json()
        assert any("Nie twoja kolej" in m for m in data["messages"])
        assert data["state"]["players"][0]["properties"][0]["mortgaged"] is True

    def test_unmortgage_cannot_afford(self, monkeypatch):
        def setup(payload):
            _own_saloniki(payload, money=0, mortgaged=True)

        _inject(monkeypatch, setup)
        resp = client.post(
            "/unmortgage", json={"player_idx": 0, "property_id": SALONIKI_ID}
        )
        data = resp.json()
        assert any("Nie stać" in m for m in data["messages"])
        assert data["state"]["players"][0]["money"] == 0
        assert data["state"]["players"][0]["properties"][0]["mortgaged"] is True

    def test_unmortgage_game_over_guard(self, monkeypatch):
        def setup(payload):
            _own_saloniki(payload, mortgaged=True)
            payload["game_over"] = True

        _inject(monkeypatch, setup)
        resp = client.post(
            "/unmortgage", json={"player_idx": 0, "property_id": SALONIKI_ID}
        )
        data = resp.json()
        assert data["messages"] == []
        assert data["state"]["players"][0]["properties"][0]["mortgaged"] is True


class TestPendingEndpointsNoTurnSkip:
    """Regression: these endpoints used to call advance_turn() when nothing
    was pending, so repeating a POST skipped turns arbitrarily."""

    def _current(self):
        return client.get("/state").json()["current_player_idx"]

    def test_purchase_try_with_nothing_pending_keeps_turn(self, monkeypatch):
        _inject(monkeypatch, _own_saloniki)
        assert self._current() == 0
        for _ in range(3):
            resp = client.post("/purchase/try")
            assert resp.status_code == 200
        assert self._current() == 0

    def test_purchase_auction_with_nothing_pending_keeps_turn(self, monkeypatch):
        _inject(monkeypatch, _own_saloniki)
        assert self._current() == 0
        for _ in range(3):
            resp = client.post("/purchase/auction")
            assert resp.status_code == 200
            assert resp.json()["state"]["active_auction"] is None
        assert self._current() == 0

    def test_payment_resolve_with_nothing_pending_keeps_turn(self, monkeypatch):
        _inject(monkeypatch, _own_saloniki)
        assert self._current() == 0
        for _ in range(3):
            resp = client.post("/payment/resolve")
            assert resp.status_code == 200
        assert self._current() == 0

    def test_payment_resolve_advances_only_after_real_payment(self, monkeypatch):
        def setup(payload):
            payload["players"][0]["money"] = 50
            payload["players"][0]["property_ids"] = []
            payload["pending_payment"] = {
                "player_idx": 0,
                "amount": 40,
                "recipient_idx": None,
                "reason": "tax",
            }
            payload["current_player_idx"] = 0

        _inject(monkeypatch, setup)
        assert self._current() == 0
        resp = client.post("/payment/resolve")
        data = resp.json()
        assert data["state"]["pending_payment"] is None
        assert data["state"]["players"][0]["money"] == 10
        assert self._current() == 1

    def test_payment_resolve_bankrupt_no_turn_advance(self, monkeypatch):
        def setup(payload):
            payload["players"][0]["money"] = 0
            payload["players"][0]["property_ids"] = []
            payload["pending_payment"] = {
                "player_idx": 0,
                "amount": 400,
                "recipient_idx": None,
                "reason": "tax",
            }
            payload["current_player_idx"] = 0

        _inject(monkeypatch, setup)
        resp = client.post("/payment/resolve")
        data = resp.json()
        assert data["state"]["game_over"] is True
        assert data["state"]["pending_payment"] is None
        assert self._current() == 0


class TestPendingPurchaseWebFlows:
    def test_purchase_auction_from_awaiting_mortgage_starts_auction(self):
        client.post("/reset")
        g = app.state.game
        g.pending_purchase = {
            "player_idx": 0,
            "field": 3,
            "price": 120,
            "awaiting_mortgage": True,
        }
        g.current_player_idx = 0

        data = client.post("/purchase/auction").json()

        assert data["state"]["pending_purchase"] is None
        assert data["state"]["active_auction"]["field"] == 3
        assert data["state"]["current_player_idx"] == 1

    def test_purchase_try_buys_after_mortgage(self):
        client.post("/reset")
        g = app.state.game
        p = g.players[0]
        p.money = 10
        p.properties.append(g.board.fields[39])  # Wieden, mortgage 400
        g.pending_purchase = {
            "player_idx": 0,
            "field": 3,
            "price": 120,
            "awaiting_mortgage": True,
        }
        g.current_player_idx = 0
        prop_id = g.board.fields[39]["id"]

        client.post("/mortgage", json={"player_idx": 0, "property_id": prop_id})
        data = client.post("/purchase/try").json()

        assert data["state"]["pending_purchase"] is None
        assert any("kupił" in m for m in data["messages"])
        assert data["state"]["current_player_idx"] == 1


class TestDoublesExtraRollWeb:
    def test_extra_roll_kept_after_deferred_payment(self, mocker):
        client.post("/reset")
        g = app.state.game
        p = g.players[0]
        p.money = 350  # less than the 400 tax
        p.properties.append(g.board.fields[39])  # Wieden, mortgage 400
        p.position = 0  # (2,2) -> Parking Strzeżony, tax 400
        prop_id = g.board.fields[39]["id"]
        mocker.patch.object(g.dice, "roll", side_effect=[2, 2])

        data = client.post("/roll").json()
        assert data["state"]["pending_payment"] is not None
        idx = data["state"]["current_player_idx"]
        assert idx == 0

        client.post("/mortgage", json={"player_idx": 0, "property_id": prop_id})
        data = client.post("/payment/resolve").json()

        assert data["state"]["pending_payment"] is None
        # Doubles: the same player keeps the turn for the extra roll.
        assert data["state"]["current_player_idx"] == idx

        mocker.patch.object(g.dice, "roll", side_effect=[1, 2])
        data = client.post("/roll").json()
        assert data["rolled_by"] == idx

    def test_second_double_after_pause_sends_to_jail(self, mocker):
        client.post("/reset")
        g = app.state.game
        p = g.players[0]
        p.money = 350
        p.properties.append(g.board.fields[39])  # Wieden, mortgage 400
        p.position = 0
        prop_id = g.board.fields[39]["id"]
        mocker.patch.object(g.dice, "roll", side_effect=[2, 2])

        data = client.post("/roll").json()
        assert data["state"]["pending_payment"] is not None

        client.post("/mortgage", json={"player_idx": 0, "property_id": prop_id})
        client.post("/payment/resolve")

        # The streak survived the pause: another double sends the player
        # to jail instead of granting a third roll.
        mocker.patch.object(g.dice, "roll", side_effect=[2, 2])
        data = client.post("/roll").json()
        assert data["state"]["players"][0]["in_jail"] is True
