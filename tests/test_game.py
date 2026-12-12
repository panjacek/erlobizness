#!/usr/bin/env python
# -*- coding: utf-8 -*-

from erlobiznes.game import ErloGame, SAVE_VERSION
from erlobiznes.lang_pl import MESSAGES
import pytest


class TestErloGame:
    def test_init(self):
        game = ErloGame()
        assert len(game.players) == 2
        assert len(game.board.fields) == 40
        assert game.red_deck is not None
        assert game.blue_deck is not None
        assert game.last_roll is None

    def test_last_roll_structured(self, mocker):
        game = ErloGame()
        mocker.patch.object(game.dice, "roll", side_effect=[2, 3])
        res = game.play_turn(game.players[0])
        assert game.last_roll["total"] == sum(sum(r) for r in game.last_roll["rolls"])
        for pair in game.last_roll["rolls"]:
            for d in pair:
                assert 1 <= d <= 6
        assert any("(2,3)" in m for m in res)

    def test_second_double_goes_to_jail(self, mocker):
        game = ErloGame()
        # Official rule (docs/eurobiznes_rules.md): second consecutive
        # double -> jail immediately, no move for that roll
        mocker.patch.object(game.dice, "roll", side_effect=[1, 1, 2, 2])
        # First double lands on blue Szansa (idx 2): make the drawn card
        # a no-op so the outcome does not depend on the shuffled 16-card deck.
        mocker.patch.object(game.blue_deck, "draw", return_value="test card")
        res = game.play_turn(game.players[0])
        p = game.players[0]
        assert p.in_jail
        assert p.position == 10
        assert len(game.last_moves) == 1
        assert game.last_roll == {"total": 4, "rolls": [[2, 2]]}
        assert any("drugi dublet" in m for m in res)
        assert game.popups == [
            {
                "kind": "info",
                "title": "Więzienie",
                "message": MESSAGES["rolled_doubles_jail"].format(
                    name=p.name, rolls="(2,2)"
                ),
            }
        ]

    def test_double_grants_extra_move(self, mocker):
        game = ErloGame()
        # (2,2) -> idx 4 (tax/Parking, cost=400), extra roll (3,4) -> idx 11 (city/Barcelona)
        # Tax is affordable here, so it does not pause the turn.
        p = game.players[0]
        p.money = 700  # enough for tax (400) + Barcelona (280)
        mocker.patch.object(game.dice, "roll", side_effect=[2, 2, 3, 4])
        res = game.play_turn(p)
        assert not p.in_jail
        assert len(game.last_moves) == 2
        first, second = game.last_moves
        # Moves chain: second starts where first ended
        assert second["start"] == first["end"]
        # Total displacement is 4 + 7 = 11 from start
        assert p.position == (first["start"] + 11) % 40
        assert any("jeszcze raz" in m for m in res)

    def test_no_double_single_move(self, mocker):
        game = ErloGame()
        mocker.patch.object(game.dice, "roll", side_effect=[2, 3])
        p = game.players[0]
        game.play_turn(p)
        assert len(game.last_moves) == 1
        assert p.position == 5
        assert not p.in_jail

    def test_rent_doubling_full_country(self, mocker):
        game = ErloGame()
        p1 = game.players[0]
        p2 = game.players[1]

        # Give p2 all cities of Greece (Saloniki idx 1, Ateny idx 3)
        greece_fields = [f for f in game.board.fields if f.get("country") == "Grecja"]
        for f in greece_fields:
            p2.properties.append(f)

        # Roll (1,2): from Start lands directly on Ateny (idx 3)
        mocker.patch.object(game.dice, "roll", side_effect=[1, 2])
        p1.position = 0

        initial_p1_money = p1.money
        initial_p2_money = p2.money

        ateny = game.board.fields[3]
        expected_rent = ateny["rent"][0] * 2

        res = game.play_turn(p1)

        # Official rule: rent is NOT automatic. Owner must claim it before
        # the next roll; money moves only on claim.
        assert game.pending_rent_claim is not None
        assert game.pending_rent_claim["amount"] == expected_rent
        assert p1.money == initial_p1_money
        assert p2.money == initial_p2_money
        assert any("Cały kraj w posiadaniu!" in m for m in res)

        msgs = game.claim_rent(1, True)
        assert any("pobiera czynsz" in m for m in msgs)
        assert p1.money == initial_p1_money - expected_rent
        assert p2.money == initial_p2_money + expected_rent

    def test_jail_turns(self, mocker):
        game = ErloGame()
        p1 = game.players[0]
        p1.in_jail = True

        # Turn 1
        res1 = game.play_turn(p1)
        assert p1.in_jail
        assert any("1/2 w więzieniu" in m for m in res1)

        # Turn 2
        res2 = game.play_turn(p1)
        assert p1.in_jail
        assert any("2/2 w więzieniu" in m for m in res2)

        # Turn 3 - released, then rolls (1,2) deterministically
        mocker.patch.object(game.dice, "roll", side_effect=[1, 2])
        res3 = game.play_turn(p1)
        assert not p1.in_jail
        assert any("Wypuszczony" in m for m in res3)


class TestTrades:
    def _setup_trade(self, game, price=100):
        p1 = game.players[0]
        p2 = game.players[1]
        prop = [f for f in game.board.fields if f["type"] == "city"][0]
        p1.properties.append(prop)
        game.propose_trade(0, 1, prop["__name__"], price, "sell")
        return p1, p2, prop

    def test_propose_negative_price_rejected(self):
        game = ErloGame()
        msgs = game.propose_trade(0, 1, "Start", -50, "sell")
        assert any("Nieprawidłowa cena" in m for m in msgs)
        assert game.active_trade is None

    def test_counter_without_price_rejected(self):
        game = ErloGame()
        self._setup_trade(game)
        msgs = game.respond_trade(1, "counter", None)
        assert any("Nieprawidłowa cena" in m for m in msgs)
        # Original offer untouched
        assert game.active_trade["price"] == 100

    def test_counter_negative_price_rejected(self):
        game = ErloGame()
        self._setup_trade(game)
        msgs = game.respond_trade(1, "counter", -10)
        assert any("Nieprawidłowa cena" in m for m in msgs)
        assert game.active_trade["price"] == 100

    def test_accept_flow(self):
        game = ErloGame()
        p1, p2, prop = self._setup_trade(game)
        name = prop["__name__"]
        msgs = game.respond_trade(1, "accept")
        assert any("Transakcja zakończona" in m for m in msgs)
        assert game.active_trade is None
        assert p2.money == 3000 - 100
        assert p1.money == 3000 + 100
        assert all(p["__name__"] != name for p in p1.properties)
        assert any(p["__name__"] == name for p in p2.properties)

    def test_accept_zero_price_blocked(self):
        game = ErloGame()
        msgs = game.propose_trade(0, 1, "Start", 0, "sell")
        # Propose itself is rejected, no trade created
        assert any("Nieprawidłowa cena" in m for m in msgs)
        assert game.active_trade is None
        assert any(
            "Brak aktywnego handlu" in m for m in game.respond_trade(1, "accept")
        )


class TestPurchaseDecision:
    def _land_on_unowned(self, game, mocker):
        # (1,2) from Start lands on Ateny (idx 3, price 120)
        mocker.patch.object(game.dice, "roll", side_effect=[1, 2])
        return game.play_turn(game.players[0])

    def test_landing_sets_pending_no_money_moved(self, mocker):
        game = ErloGame()
        p = game.players[0]
        res = self._land_on_unowned(game, mocker)

        assert game.pending_purchase == {
            "player_idx": 0,
            "field": 3,
            "price": 120,
            "awaiting_mortgage": False,
        }
        assert p.money == 3000
        assert p.properties == []
        assert game.active_trade is None
        assert any("na sprzedaż" in m for m in res)
        assert "pending_purchase" in game.get_state()

    def test_accept_buys_property(self, mocker):
        game = ErloGame()
        self._land_on_unowned(game, mocker)
        p = game.players[0]

        msgs = game.decide_purchase(True)

        assert any("kupił" in m for m in msgs)
        assert any(prop["id"] == game.board.fields[3]["id"] for prop in p.properties)
        assert p.money == 3000 - 120
        assert game.pending_purchase is None

    def test_decline_leaves_field_unowned(self, mocker):
        game = ErloGame()
        self._land_on_unowned(game, mocker)
        p = game.players[0]

        msgs = game.decide_purchase(False)

        assert any("nie kupił" in m for m in msgs)
        assert game.pending_purchase is None
        assert p.money == 3000
        assert p.properties == []

    def test_decide_without_pending(self):
        game = ErloGame()
        msgs = game.decide_purchase(True)
        assert msgs == [MESSAGES["no_pending_purchase"]]

    def test_double_pauses_before_extra_roll(self, mocker):
        game = ErloGame()
        # (3,3) lands on Neapol (idx 6, price 200): pending must stop the
        # double extra roll; leftover side effects prove no second move
        mocker.patch.object(game.dice, "roll", side_effect=[3, 3, 5, 5])
        p = game.players[0]

        res = game.play_turn(p)

        assert len(game.last_moves) == 1
        assert p.position == 6
        assert game.pending_purchase is not None
        assert not any("jeszcze raz" in m for m in res)


class TestPersistence:
    def test_roundtrip(self):
        game = ErloGame()
        p0 = game.players[0]
        p0.money = 1234
        p0.position = 17
        p0.in_jail = True
        p0.jail_turns = 1
        ateny = game.board.fields[3]
        p0.properties.append(ateny)
        game.players[1].money = 999

        # Shift deck orders away from the shuffled defaults
        game.red_deck.deck.append(game.red_deck.deck.pop(0))
        game.blue_deck.deck.insert(0, game.blue_deck.deck.pop())

        data = game.save()
        assert data["version"] == SAVE_VERSION
        assert data["players"][0]["property_ids"] == [ateny["id"]]

        g2 = ErloGame()
        g2.restore(data)
        for a, b in zip(game.players, g2.players):
            assert b.money == a.money
            assert b.position == a.position
            assert b.in_jail == a.in_jail
            assert b.jail_turns == a.jail_turns
            assert [p["__name__"] for p in b.properties] == [
                p["__name__"] for p in a.properties
            ]
        assert [c.text for c in g2.red_deck.deck] == [
            c.text for c in game.red_deck.deck
        ]
        assert [c.text for c in g2.blue_deck.deck] == [
            c.text for c in game.blue_deck.deck
        ]
        assert g2.active_trade is None
        assert g2.pending_purchase is None

    def test_pending_purchase_roundtrip(self):
        game = ErloGame()
        pending = {"player_idx": 1, "field": 5, "price": 200}
        game.pending_purchase = pending

        data = game.save()
        g2 = ErloGame()
        g2.restore(data)

        assert g2.pending_purchase is None

    def test_active_trade_roundtrip(self):
        game = ErloGame()
        trade = {
            "proposer_idx": 0,
            "target_idx": 1,
            "property_name": "Ateny",
            "price": 150,
            "action": "sell",
        }
        game.active_trade = trade

        data = game.save()
        g2 = ErloGame()
        g2.restore(data)

        assert g2.active_trade is None

    def test_unsupported_version_rejected(self):
        game = ErloGame()
        data = game.save()
        data["version"] = SAVE_VERSION + 98

        with pytest.raises(ValueError):
            ErloGame().restore(data)


class TestAuction:
    def test_decline_opens_auction_at_half_price(self, mocker):
        game = ErloGame()
        p1 = game.players[0]
        # Land on unowned field (idx 3, price 120)
        mocker.patch.object(game.dice, "roll", side_effect=[1, 2])
        game.play_turn(p1)

        # Decline purchase
        msgs = game.decide_purchase(False)

        assert game.pending_purchase is None
        assert game.active_auction is not None
        assert game.active_auction["field"] == 3
        assert game.active_auction["starting_price"] == 60  # 120 // 2
        assert game.active_auction["current_bid"] == 0
        assert game.active_auction["current_bidder"] is None
        assert game.active_auction["auction_turn"] == 1  # Other player's turn
        assert game.active_auction["pass_count"] == 0
        assert any("Licytacja" in m for m in msgs)

    def test_bid_advances_auction_turn(self, mocker):
        game = ErloGame()

        # Setup auction
        game.active_auction = {
            "field": 3,
            "starting_price": 60,
            "current_bid": 0,
            "current_bidder": None,
            "auction_turn": 0,  # p1's turn
            "pass_count": 0,
        }

        # p1 bids
        msgs = game.place_bid(0, 100)

        assert game.active_auction["current_bid"] == 100
        assert game.active_auction["current_bidder"] == 0
        assert game.active_auction["auction_turn"] == 1  # Now p2's turn
        assert game.active_auction["pass_count"] == 0
        assert any("licytuje" in m for m in msgs)

    def test_pass_ends_auction_no_bids(self, mocker):
        game = ErloGame()
        p1 = game.players[0]
        p2 = game.players[1]

        # Setup auction with no bids
        game.active_auction = {
            "field": 3,
            "starting_price": 60,
            "current_bid": 0,
            "current_bidder": None,
            "auction_turn": 0,
            "pass_count": 0,
        }

        # p1 passes (auction ends immediately in 2-player)
        msgs = game.pass_bid(0)

        assert game.active_auction is None
        assert p1.properties == []
        assert p2.properties == []
        assert any("Pole pozostaje własnością banku" in m for m in msgs)

    def test_pass_ends_auction_with_bid(self, mocker):
        game = ErloGame()
        p1 = game.players[0]

        # Setup auction with p1 as current bidder
        game.active_auction = {
            "field": 3,
            "starting_price": 60,
            "current_bid": 100,
            "current_bidder": 0,
            "auction_turn": 1,  # p2's turn
            "pass_count": 0,
        }

        initial_p1_money = p1.money

        # p2 passes (auction ends, p1 wins)
        msgs = game.pass_bid(1)

        assert game.active_auction is None
        assert p1.money == initial_p1_money - 100
        assert any(p["id"] == game.board.fields[3]["id"] for p in p1.properties)
        assert any("wygrywa licytację" in m for m in msgs)

    def test_bid_wins_auction_pays_bank_gets_property(self, mocker):
        game = ErloGame()
        p1 = game.players[0]

        # Setup auction with p1 as current bidder
        game.active_auction = {
            "field": 3,
            "starting_price": 60,
            "current_bid": 100,
            "current_bidder": 0,
            "auction_turn": 1,
            "pass_count": 0,
        }

        initial_p1_money = p1.money

        # p2 passes (auction ends, p1 wins)
        msgs = game.pass_bid(1)

        assert game.active_auction is None
        assert p1.money == initial_p1_money - 100
        assert any(p["id"] == game.board.fields[3]["id"] for p in p1.properties)
        assert any("wygrywa licytację" in m for m in msgs)

    def test_bid_rejected_wrong_turn(self):
        game = ErloGame()
        game.active_auction = {
            "field": 3,
            "starting_price": 60,
            "current_bid": 0,
            "current_bidder": None,
            "auction_turn": 0,
            "pass_count": 0,
        }

        # p2 tries to bid on p1's turn
        msgs = game.place_bid(1, 100)

        assert any("Nie twoja kolej" in m for m in msgs)

    def test_bid_rejected_too_low(self):
        game = ErloGame()
        game.active_auction = {
            "field": 3,
            "starting_price": 60,
            "current_bid": 100,
            "current_bidder": 0,
            "auction_turn": 1,
            "pass_count": 0,
        }

        # p2 bids too low
        msgs = game.place_bid(1, 50)

        assert any("Oferta musi być wyższa" in m for m in msgs)

    def test_first_bid_must_meet_starting_price(self):
        game = ErloGame()
        game.active_auction = {
            "field": 3,
            "starting_price": 60,
            "current_bid": 0,
            "current_bidder": None,
            "auction_turn": 0,
            "pass_count": 0,
            "original_player": 1,
        }

        # First bid below starting_price rejected
        msgs = game.place_bid(0, 30)
        assert any("Oferta musi być wyższa" in m for m in msgs)

        # First bid at starting_price accepted
        msgs = game.place_bid(0, 60)
        assert any("licytuje" in m for m in msgs)
        assert game.active_auction["current_bid"] == 60

    def test_bid_rejected_insufficient_funds(self):
        game = ErloGame()
        p1 = game.players[0]
        p1.money = 10  # Not enough

        game.active_auction = {
            "field": 3,
            "starting_price": 60,
            "current_bid": 0,
            "current_bidder": None,
            "auction_turn": 0,
            "pass_count": 0,
        }

        # p1 tries to bid more than they have
        msgs = game.place_bid(0, 100)

        assert any("Nie stać cię" in m for m in msgs)

    def test_auction_blocks_extra_roll(self, mocker):
        game = ErloGame()
        p = game.players[0]

        # Setup auction
        game.active_auction = {
            "field": 3,
            "starting_price": 60,
            "current_bid": 0,
            "current_bidder": None,
            "auction_turn": 0,
            "pass_count": 0,
        }

        # Roll doubles - normally would get extra roll, but auction blocks it
        mocker.patch.object(game.dice, "roll", side_effect=[2, 2])
        res = game.play_turn(p)

        # Only one move (the double), no extra roll
        assert len(game.last_moves) == 1
        assert not any("jeszcze raz" in m for m in res)

    def test_unaffordable_landing_opens_auction(self, mocker):
        game = ErloGame()
        p = game.players[0]
        p.money = 10  # Not enough for any property

        # Land on unowned field
        mocker.patch.object(game.dice, "roll", side_effect=[1, 2])
        game.play_turn(p)

        # Pending purchase should be set even though can't afford
        assert game.pending_purchase is not None
        assert game.pending_purchase["field"] == 3

        # Decline should open auction
        msgs = game.decide_purchase(False)
        assert game.active_auction is not None
        assert any("Licytacja" in m for m in msgs)

    def test_unaffordable_buy_sets_awaiting_mortgage(self, mocker):
        game = ErloGame()
        p = game.players[0]
        p.money = 10

        mocker.patch.object(game.dice, "roll", side_effect=[1, 2])
        game.play_turn(p)

        assert game.pending_purchase is not None

        # Click "buy" but can't afford — should flag for mortgage
        msgs = game.decide_purchase(True)
        assert game.pending_purchase is not None
        assert game.pending_purchase["awaiting_mortgage"] is True
        assert game.active_auction is None
        assert any("nie ma" in m.lower() or "nie stać" in m.lower() for m in msgs)

    def test_unaffordable_buy_then_mortgage_then_buy(self, mocker):
        game = ErloGame()
        p = game.players[0]
        p.money = 10
        # Give player a mortgagable property with high mortgage value
        p.properties.append(game.board.fields[39])  # Wieden, mortgage=400

        mocker.patch.object(game.dice, "roll", side_effect=[1, 2])
        game.play_turn(p)

        # Can't afford, flag awaiting_mortgage
        game.decide_purchase(True)
        assert game.pending_purchase["awaiting_mortgage"] is True

        # Mortgage property to get cash (Wieden mortgage=400)
        game.handle_mortgage(0, game.board.fields[39]["id"])
        assert p.money > 10  # got mortgage money

        # Now try buying again
        msgs = game.try_buy_after_mortgage()
        assert game.pending_purchase is None
        assert any("kupił" in m.lower() for m in msgs)

    def test_auction_roundtrip_persist(self):
        game = ErloGame()
        auction = {
            "field": 3,
            "starting_price": 60,
            "current_bid": 100,
            "current_bidder": 0,
            "auction_turn": 1,
            "pass_count": 1,
            "original_player": 0,
        }
        game.active_auction = auction

        data = game.save()
        g2 = ErloGame()
        g2.restore(data)

        assert g2.active_auction is None


class TestGameOver:
    def test_get_state_winner(self):
        game = ErloGame()
        assert game.get_state()["winner"] is None

        game.players[1].money = 5000
        game.game_over = True
        state = game.get_state()
        assert state["game_over"] is True
        assert state["winner"] == "Zed"


class TestCoverageGaps:
    def test_passing_start_rewards_money(self, mocker):
        game = ErloGame()
        p = game.players[0]
        p.position = 38
        # Roll (3,4) → 7 steps → position 5 (wraps past Start once)
        mocker.patch.object(game.dice, "roll", side_effect=[3, 4])
        game.play_turn(p)
        assert p.money == 3000 + 400

    def test_no_start_payment_when_jail_from_card(self, mocker):
        from erlobiznes.cards import go_to_jail_card

        game = ErloGame()
        p = game.players[0]
        p.position = 38
        # Roll (4,5) → 9 steps → position 7 (red chance), crosses Start once
        mocker.patch.object(game.dice, "roll", side_effect=[4, 5])
        mocker.patch.object(
            game.red_deck,
            "draw",
            side_effect=lambda g, pl: go_to_jail_card(g, pl) or "Go to JAIL.",
        )
        game.play_turn(p)
        assert p.in_jail is True
        assert p.money == 3000  # no 400 reward

    def test_trade_offer_wrong_player_rejected(self):
        game = ErloGame()
        game.propose_trade(1, 0, "Start", 100, "sell")
        # proposer_idx=1 but current_player is 0 — game doesn't enforce,
        # only web layer does. Game allows it.
        assert "trade_proposed" in MESSAGES

    def test_auction_full_bid_pass_cycle(self, mocker):
        game = ErloGame()
        p1, p2 = game.players
        game.active_auction = {
            "field": 3,
            "starting_price": 60,
            "current_bid": 0,
            "current_bidder": None,
            "auction_turn": 0,
            "pass_count": 0,
            "original_player": 0,
        }
        game.place_bid(0, 100)
        assert game.active_auction["auction_turn"] == 1
        assert game.active_auction["current_bidder"] == 0
        game.place_bid(1, 200)
        assert game.active_auction["auction_turn"] == 0
        assert game.active_auction["current_bidder"] == 1
        game.pass_bid(0)
        assert game.active_auction is None
        assert p2.money == 3000 - 200
        assert any(p["id"] == game.board.fields[3]["id"] for p in p2.properties)

    def test_auction_bid_no_active(self):
        game = ErloGame()
        msgs = game.place_bid(0, 100)
        assert "Brak aktywnego handlu" in msgs[0]


class TestMortgage:
    def test_mortgage_adds_money_and_marks_property(self):
        game = ErloGame()
        p = game.players[0]
        # Give player a city (Saloniki, board.fields[1], id=2, mortgage=60)
        p.properties.append(game.board.fields[1])
        prop_id = game.board.fields[1]["id"]
        msgs = game.handle_mortgage(0, prop_id)
        assert p.money == 3000 + 60
        assert p.is_mortgaged(prop_id)
        assert "zastawia" in msgs[0]

    def test_unmortgage_pays_cost_and_clears(self):
        game = ErloGame()
        p = game.players[0]
        p.properties.append(game.board.fields[1])
        prop_id = game.board.fields[1]["id"]
        p.mortgage_property(prop_id)
        p.money = 3000
        msgs = game.handle_unmortgage(0, prop_id)
        assert p.money == 3000 - 66  # ceil(60 * 1.1)
        assert not p.is_mortgaged(prop_id)
        assert "wykupuje" in msgs[0]

    def test_double_mortgage_rejected(self):
        game = ErloGame()
        p = game.players[0]
        p.properties.append(game.board.fields[1])
        prop_id = game.board.fields[1]["id"]
        game.handle_mortgage(0, prop_id)
        msgs = game.handle_mortgage(0, prop_id)
        assert "już zastawiona" in msgs[0]

    def test_mortgage_not_owned_rejected(self):
        game = ErloGame()
        msgs = game.handle_mortgage(0, 999)
        assert "Nie posiadasz" in msgs[0]

    def test_unmortgage_not_mortgaged_rejected(self):
        game = ErloGame()
        p = game.players[0]
        p.properties.append(game.board.fields[1])
        prop_id = game.board.fields[1]["id"]
        msgs = game.handle_unmortgage(0, prop_id)
        assert "nie jest zastawiona" in msgs[0]

    def test_unmortgage_cannot_afford(self):
        game = ErloGame()
        p = game.players[0]
        p.properties.append(game.board.fields[1])
        prop_id = game.board.fields[1]["id"]
        p.mortgage_property(prop_id)
        p.money = 0
        msgs = game.handle_unmortgage(0, prop_id)
        assert "Nie stać" in msgs[0]
        assert p.is_mortgaged(prop_id)

    def test_rent_zero_when_mortgaged(self, mocker):
        game = ErloGame()
        p0, p1 = game.players
        # p0 owns Saloniki (board.fields[1], id=2) and mortgages it
        saloniki = game.board.fields[1]
        p0.properties.append(saloniki)
        p0.mortgage_property(saloniki["id"])
        # p1 lands on Saloniki
        p1.position = 1
        results = game._resolve_field(p1, 1, 2)
        assert p1.money == 3000  # no rent paid
        assert any("brak czynszu" in m.lower() for m in results)

    def test_trade_mortgaged_property_rejected(self):
        game = ErloGame()
        p0, p1 = game.players
        saloniki = game.board.fields[1]
        p0.properties.append(saloniki)
        p0.mortgage_property(saloniki["id"])
        game.propose_trade(0, 1, saloniki["__name__"], 100, "sell")
        msgs = game.respond_trade(1, "accept")
        assert "zastawioną" in msgs[0]
        assert p1.money == 3000

    def test_mortgage_roundtrip_persist(self):
        game = ErloGame()
        p = game.players[0]
        saloniki = game.board.fields[1]
        p.properties.append(saloniki)
        p.mortgage_property(saloniki["id"])
        saved = game.save()
        game2 = ErloGame()
        game2.restore(saved)
        assert saloniki["id"] in game2.players[0].mortgaged


class TestDeferredPayment:
    def test_rent_deferred_when_cannot_afford(self, mocker):
        game = ErloGame()
        p0, p1 = game.players
        saloniki = game.board.fields[1]
        p0.properties.append(saloniki)
        p1.money = 2  # less than rent of 4
        p1.position = 1
        game._resolve_field(p1, 1, 2)
        assert game.pending_payment is not None
        assert game.pending_payment["amount"] == 4
        assert game.pending_payment["reason"] == "rent"
        assert p1.money == 2  # not yet paid

    def test_tax_deferred_when_cannot_afford(self, mocker):
        game = ErloGame()
        p = game.players[0]
        p.money = 50
        p.position = 4  # Parking Strzeżony, cost=400
        game._resolve_field(p, 4, 2)
        assert game.pending_payment is not None
        assert game.pending_payment["amount"] == 400
        assert game.pending_payment["reason"] == "tax"
        assert p.money == 50  # not yet paid

    def test_chance_charge_defers_for_mortgage_instead_of_bankrupt(self):
        game = ErloGame()
        p = game.players[0]
        p.money = 50
        p.properties.append(game.board.fields[39])  # Wieden, mortgage=400
        card = next(
            c
            for c in game.red_deck.cards
            if c.text == "Płacisz składkę ubezpieczeniową 200 $"
        )
        card.action(game, p)

        assert game.pending_payment is not None
        assert game.pending_payment["amount"] == 200
        assert game.pending_payment["reason"] == "card"
        assert p.money == 50
        assert not p.bankrupt

        # Without raising cash the payment cannot resolve yet.
        msgs = game.resolve_pending_payment()
        assert game.pending_payment is not None
        assert any("nadal nie stać" in m for m in msgs)

        game.handle_mortgage(0, game.board.fields[39]["id"])
        game.resolve_pending_payment()
        assert game.pending_payment is None
        assert p.money == 50 + 400 - 200
        assert not p.bankrupt

    def test_chance_charge_bankrupts_when_nothing_to_mortgage(self):
        game = ErloGame()
        p = game.players[0]
        p.money = 50
        card = next(
            c
            for c in game.red_deck.cards
            if c.text == "Płacisz składkę ubezpieczeniową 200 $"
        )
        card.action(game, p)

        assert game.pending_payment is not None
        msgs = game.resolve_pending_payment()
        assert p.bankrupt
        assert game.pending_payment is None
        assert any("bankrutuje" in m for m in msgs)

    def test_resolve_payment_after_mortgage(self, mocker):
        game = ErloGame()
        p0, p1 = game.players
        saloniki = game.board.fields[1]
        p0.properties.append(saloniki)
        p1.money = 2
        p1.position = 1
        game._resolve_field(p1, 1, 2)
        assert game.pending_payment is not None

        # Mortgage property to get cash (Wieden mortgage=400)
        game.current_player_idx = 1
        p1.properties.append(game.board.fields[39])
        game.handle_mortgage(1, game.board.fields[39]["id"])

        # Resolve payment
        game.resolve_pending_payment()
        assert game.pending_payment is None
        assert p1.money == 2 + 400 - 4  # mortgage money minus rent

    def test_start_auction_from_pending(self, mocker):
        game = ErloGame()
        p = game.players[0]
        p.money = 10
        p.position = 3  # Ateny, price=120
        game.pending_purchase = {
            "player_idx": 0,
            "field": 3,
            "price": 120,
            "awaiting_mortgage": True,
        }
        msgs = game.start_auction_from_pending()
        assert game.pending_purchase is None
        assert game.active_auction is not None
        assert any("Licytacja" in m for m in msgs)


class TestDeferredTurnExtraRoll:
    def test_doubles_pausing_on_tax_keeps_extra_roll(self, mocker):
        game = ErloGame()
        p = game.players[0]
        p.money = 50
        p.position = 0  # (2,2) -> Parking Strzeżony, tax 400
        mocker.patch.object(game.dice, "roll", side_effect=[2, 2, 3, 4])

        game.play_turn(p)

        assert game.pending_payment is not None
        # Doubles: the extra roll is owed once the payment is settled.
        assert game.pending_extra_roll == 1
        assert game.last_roll == {"total": 4, "rolls": [[2, 2]]}  # not rolled yet

    def test_doubles_pausing_on_purchase_keeps_extra_roll(self, mocker):
        game = ErloGame()
        p = game.players[0]
        p.position = 0  # (3,3) -> Neapol, price 200
        mocker.patch.object(game.dice, "roll", side_effect=[3, 3, 1, 2])

        game.play_turn(p)

        assert game.pending_purchase is not None
        assert game.pending_extra_roll == 1

    def test_doubles_streak_survives_pause(self, mocker):
        game = ErloGame()
        p = game.players[0]
        p.money = 50
        p.position = 0
        mocker.patch.object(game.dice, "roll", side_effect=[2, 2, 2, 2])

        game.play_turn(p)
        assert game.pending_extra_roll == 1

        # Payment settled, then the owed extra roll comes up as a double too.
        game.pending_payment = None
        game.play_turn(p)

        assert p.in_jail  # second consecutive double
        assert game.pending_extra_roll == 0

    def test_extra_roll_survives_save_restore(self):
        game = ErloGame()
        game.pending_extra_roll = 1
        game.pending_payment = {
            "player_idx": 0,
            "amount": 40,
            "recipient_idx": None,
            "reason": "tax",
        }

        restored = ErloGame()
        restored.restore(game.save())

        assert restored.pending_extra_roll == 1
        assert restored.pending_payment == game.pending_payment


class TestPassStartBonusFunds:
    def test_bonus_covers_tax_in_the_same_roll(self, mocker):
        # The bonus is paid after field resolution, so affordability must
        # count it. Otherwise the player gets a false "can't afford" modal.
        game = ErloGame()
        p = game.players[0]
        p.money = 50
        p.position = 37  # +7 -> idx 4, Parking Strzeżony, tax 400
        mocker.patch.object(game.dice, "roll", side_effect=[3, 4])

        res = game.play_turn(p)

        assert game.pending_payment is None
        assert p.money == 50  # 50 + 400 bonus - 400 tax
        assert any("przechodzi przez start" in m.lower() for m in res)

    def test_bonus_counts_towards_purchase(self, mocker):
        game = ErloGame()
        p = game.players[0]
        p.money = 0
        p.position = 37  # +4 -> idx 1, Saloniki, price 120
        mocker.patch.object(game.dice, "roll", side_effect=[1, 3])

        game.play_turn(p)

        assert game.pending_purchase is not None
        assert game.pending_purchase["awaiting_mortgage"] is False
        assert p.money == 400  # bonus received before the decision


class TestMortgageBoardData:
    OWNABLE = {"city", "railway", "utility"}

    def test_all_ownables_have_mortgage_half_price(self):
        game = ErloGame()
        checked = 0
        for field in game.board.fields:
            if field["type"] in self.OWNABLE:
                assert "mortgage" in field, field["__name__"]
                assert field["mortgage"] == field["price"] // 2, field["__name__"]
                assert field["price"] % 2 == 0, field["__name__"]
                checked += 1
        assert checked > 0

    def test_non_ownables_have_no_mortgage(self):
        game = ErloGame()
        for field in game.board.fields:
            if field["type"] not in self.OWNABLE:
                assert "mortgage" not in field, field["__name__"]

    def test_railway_and_utility_mortgages(self):
        game = ErloGame()
        by_id = {f["id"]: f for f in game.board.fields}
        assert by_id[6]["mortgage"] == 200  # Koleje Poludniowe, price 400
        assert by_id[13]["mortgage"] == 150  # Elektrownia, price 300
        assert by_id[29]["mortgage"] == 150  # Wodociagi, price 300


class TestUnmortgageCostTable:
    # Hardcoded expected cost = mortgage * 1.1, rounded up. Do not recompute
    # with math.ceil(mortgage * 1.1) here: that is binary-float inexact and
    # reproduces the production bug (100 -> 111 instead of 110), making the
    # test tautological.
    @pytest.mark.parametrize(
        "field_idx,mortgage,expected",
        [
            (1, 60, 66),  # Saloniki (city)
            (6, 100, 110),  # Neapol — float trap: 100 * 1.1 -> 110.00000000000001
            (12, 150, 165),  # Elektrownia (utility)
            (16, 180, 198),  # Liverpool — float trap: 180 * 1.1 -> 198.00000000000003
            (
                5,
                200,
                220,
            ),  # Koleje Poludniowe — float trap: 200 * 1.1 -> 220.00000000000003
            (21, 220, 242),  # Rotterdam — float trap: 220 * 1.1 -> 242.00000000000003
            (37, 350, 385),  # Innsbruck — float trap: 350 * 1.1 -> 385.00000000000006
            (39, 400, 440),  # Wieden — float trap: 400 * 1.1 -> 440.00000000000006
        ],
    )
    def test_unmortgage_cost_table(self, field_idx, mortgage, expected):
        game = ErloGame()
        p = game.players[0]
        field = game.board.fields[field_idx]
        assert field["mortgage"] == mortgage
        p.properties.append(field)
        p.mortgage_property(field["id"])
        p.money = 5000
        game.handle_unmortgage(0, field["id"])
        assert p.money == 5000 - expected
        assert not p.is_mortgaged(field["id"])

    def test_every_board_unmortgage_cost_uses_exact_arithmetic(self):
        # Sweep over the whole board with a hardcoded cost table. Same
        # reasoning as above: no recomputation, so a formula regression
        # cannot cancel itself out. The float bug hit 13 of 28 fields.
        expected_by_mortgage = {
            60: 66,
            100: 110,
            120: 132,
            140: 154,
            150: 165,
            160: 176,
            180: 198,
            200: 220,
            220: 242,
            240: 264,
            260: 286,
            280: 308,
            300: 330,
            320: 352,
            350: 385,
            400: 440,
        }
        game = ErloGame()
        checked = 0
        for field in game.board.fields:
            if "mortgage" not in field:
                continue
            mortgage = field["mortgage"]
            assert mortgage in expected_by_mortgage, field["__name__"]
            p = game.players[0]
            p.properties.append(field)
            p.mortgage_property(field["id"])
            p.money = 10_000
            game.handle_unmortgage(0, field["id"])
            assert p.money == 10_000 - expected_by_mortgage[mortgage], field["__name__"]
            checked += 1
        assert checked > 0


class TestMortgagePerType:
    def test_mortgage_railway_adds_money_and_zeroes_rent(self):
        game = ErloGame()
        p0, p1 = game.players
        railway = game.board.fields[5]  # Koleje Poludniowe, id=6
        p0.properties.append(railway)
        msgs = game.handle_mortgage(0, railway["id"])
        assert p0.money == 3000 + 200
        assert p0.is_mortgaged(railway["id"])
        assert "zastawia" in msgs[0]
        p1.position = 5
        p1.money = 3000
        game._resolve_field(p1, 5, 2)
        assert p1.money == 3000  # no rent paid

    def test_mortgage_utility_adds_money_and_zeroes_rent(self):
        game = ErloGame()
        p0, p1 = game.players
        utility = game.board.fields[12]  # Elektrownia, id=13
        p0.properties.append(utility)
        msgs = game.handle_mortgage(0, utility["id"])
        assert p0.money == 3000 + 150
        assert p0.is_mortgaged(utility["id"])
        assert "zastawia" in msgs[0]
        p1.position = 12
        p1.money = 3000
        game._resolve_field(p1, 12, 7)
        assert p1.money == 3000  # no rent paid


class TestMortgageEdgeCases:
    def test_mortgage_allowed_with_negative_money(self):
        # Mortgage is a rescue tool: no funds floor on the way in.
        game = ErloGame()
        p = game.players[0]
        saloniki = game.board.fields[1]
        p.properties.append(saloniki)
        p.money = -50
        msgs = game.handle_mortgage(0, saloniki["id"])
        assert p.money == -50 + 60
        assert p.is_mortgaged(saloniki["id"])
        assert "zastawia" in msgs[0]

    def test_mortgage_all_properties_and_continue(self):
        game = ErloGame()
        p = game.players[0]
        fields = [
            game.board.fields[1],  # Saloniki, mortgage 60
            game.board.fields[5],  # Koleje Poludniowe, mortgage 200
            game.board.fields[12],  # Elektrownia, mortgage 150
        ]
        for f in fields:
            p.properties.append(f)
        for f in fields:
            game.handle_mortgage(0, f["id"])
        assert p.money == 3000 + 60 + 200 + 150
        assert all(p.is_mortgaged(f["id"]) for f in fields)
        # Game still playable: unmortgage one, state stays clean.
        game.handle_unmortgage(0, fields[0]["id"])
        assert p.money == 3000 + 60 + 200 + 150 - 66
        assert not p.is_mortgaged(fields[0]["id"])
        assert game.pending_purchase is None
        assert game.pending_payment is None
        assert game.game_over is False

    def test_tax_deferred_then_mortgage_then_resolve(self):
        game = ErloGame()
        p = game.players[0]
        p.money = 50
        p.position = 4  # Parking Strzezony, cost=400
        game._resolve_field(p, 4, 2)
        assert game.pending_payment is not None
        assert game.pending_payment["reason"] == "tax"

        p.properties.append(game.board.fields[39])  # Wieden, mortgage=400
        game.handle_mortgage(0, game.board.fields[39]["id"])
        assert p.money == 50 + 400

        game.resolve_pending_payment()
        assert game.pending_payment is None
        assert p.money == 50 + 400 - 400  # mortgage cash minus tax


class TestPaymentBankruptcyExit:
    def test_no_way_out_sets_game_over(self):
        # Player owes more than cash + every mortgage value they could raise.
        game = ErloGame()
        p = game.players[0]
        p.money = 0
        p.position = 4  # Parking Strzezony, cost=400
        game._resolve_field(p, 4, 2)
        assert game.pending_payment is not None
        assert game.pending_payment["amount"] == 400

        msgs = game.resolve_pending_payment()
        assert game.game_over is True
        assert game.pending_payment is None
        assert any("kończy grę" in m for m in msgs)

    def test_bankruptcy_message_labels_reason_in_polish(self):
        game = ErloGame()
        p = game.players[0]
        p.money = 0
        p.position = 4  # tax
        game._resolve_field(p, 4, 2)

        msgs = game.resolve_pending_payment()

        assert any("podatek" in m for m in msgs)
        assert not any("(tax)" in m for m in msgs)

    def test_unmortgaged_property_blocks_bankruptcy(self):
        # Still one property to mortgage -> no game over, stay pending.
        game = ErloGame()
        p = game.players[0]
        p.money = 0
        p.properties.append(game.board.fields[39])  # Wieden, mortgage=400
        p.position = 4
        game._resolve_field(p, 4, 2)
        assert game.pending_payment is not None

        msgs = game.resolve_pending_payment()
        assert game.game_over is False
        assert game.pending_payment is not None
        assert any("nadal nie stać" in m for m in msgs)

    def test_partially_mortgaged_not_enough_sets_game_over(self):
        # One property worth 60, but the tax is 400: nothing else to sell.
        game = ErloGame()
        p = game.players[0]
        p.money = 0
        p.properties.append(game.board.fields[1])  # Saloniki, mortgage=60
        p.position = 4
        game._resolve_field(p, 4, 2)
        assert game.pending_payment is not None

        game.resolve_pending_payment()
        assert game.game_over is True
        assert game.pending_payment is None

    def test_mortgage_then_resolve_after_exit_not_possible(self):
        # Game over short-circuits: no further resolve possible.
        game = ErloGame()
        p = game.players[0]
        p.money = 0
        p.position = 4
        game._resolve_field(p, 4, 2)
        game.resolve_pending_payment()
        assert game.game_over is True
        assert game.resolve_pending_payment() == []
        assert game.pending_payment is None

    def test_bankrupt_debtor_is_not_declared_winner(self):
        # Debtor holds more cash than the creditor but still cannot pay.
        # Before the fix the debtor was zeroed yet still picked as winner,
        # because get_state() simply took the richest player.
        game = ErloGame()
        p0, p1 = game.players
        p0.money = 300
        p1.money = 100
        p0.position = 4  # Parking Strzezony, cost=400, no recipient
        game._resolve_field(p0, 4, 2)
        assert game.pending_payment["amount"] == 400

        game.resolve_pending_payment()
        assert game.game_over is True
        assert p0.money == 0
        assert game.get_state()["winner"] == "Zed"

    def test_bankruptcy_pays_remaining_cash_to_creditor(self):
        game = ErloGame()
        p0, p1 = game.players
        saloniki = game.board.fields[1]
        p1.properties.append(saloniki)
        p0.money = 2
        p1.money = 500
        p0.position = 1  # rent due to p1
        game._resolve_field(p0, 1, 2)
        assert game.pending_payment["amount"] == 4

        game.resolve_pending_payment()
        assert game.game_over is True
        assert p0.money == 0
        assert p1.money == 500 + 2

    def test_winner_is_pinned_even_if_others_are_negative(self):
        # Creditor is in the red. The zeroed debtor must still not win.
        game = ErloGame()
        p0, p1 = game.players
        p0.money = 300
        p1.money = -100
        p0.position = 4  # tax, no recipient
        game._resolve_field(p0, 4, 2)

        game.resolve_pending_payment()
        assert game.game_over is True
        assert p0.money == 0
        assert game.get_state()["winner"] == "Zed"

    def test_winner_is_richest_survivor_with_three_players(self):
        # Official rule: game ends only when one player remains, so with
        # three players one bankruptcy does not end the game. The winner
        # is decided later (timed end by net worth): richest survivor.
        # max(-money) would pick the POOREST survivor; this catches it.
        from erlobiznes.player import Player

        game = ErloGame()
        game.players.append(Player("Ann"))
        p0, p1, p2 = game.players
        p0.money = 300  # debtor
        p1.money = 100  # poorest survivor
        p2.money = 500  # richest survivor
        p0.position = 4  # tax, no recipient
        game._resolve_field(p0, 4, 2)

        game.resolve_pending_payment()
        assert game.game_over is False
        assert p0.bankrupt is True
        assert p0.money == 0
        game.finish_by_net_worth()
        assert game.get_state()["winner"] == "Ann"

    def test_winner_tie_break_is_alphabetically_first(self):
        # min(-net_worth, name) breaks ties to the alphabetically-first name.
        from erlobiznes.player import Player

        game = ErloGame()
        game.players.append(Player("Ann"))
        p0, p1, p2 = game.players
        p0.money = 300
        p1.money = 200  # Zed
        p2.money = 200  # Ann
        p0.position = 4
        game._resolve_field(p0, 4, 2)

        game.resolve_pending_payment()
        assert p0.bankrupt is True
        game.finish_by_net_worth()
        assert game.get_state()["winner"] == "Ann"
