"""Tests for every rule in docs/eurobiznes_rules.md not covered elsewhere."""

import pytest
from fastapi.testclient import TestClient

from erlobiznes.cards import collect_from_each_player, pay_each_player
from erlobiznes.game import BANK_HOTELS, BANK_HOUSES, ErloGame
from erlobiznes.player import (
    STARTING_BANKNOTES,
    STARTING_CASH,
    Player,
    banknote_breakdown,
)
from erlobiznes.web_app import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def _pin_polish(tmp_path, monkeypatch):
    # Language persists on the shared app (and in saves); pin the default so
    # Polish message assertions don't depend on ambient save state.
    from erlobiznes import web_app

    monkeypatch.setattr(web_app, "SAVE_PATH", str(tmp_path / "erlo_save.json"))
    app.state.game.set_lang("pl")


def give_group(game, player, country):
    fields = [f for f in game.board.fields if f.get("country") == country]
    player.properties.extend(fields)
    return fields


def reset_build_round(game):
    game.build_round_owner_idx = None


class TestStartAndBanker:
    def test_starting_cash_exact_banknotes(self):
        assert STARTING_BANKNOTES == {
            1000: 1,
            500: 2,
            100: 6,
            50: 4,
            20: 5,
            10: 8,
            5: 4,
        }
        assert (
            sum(d * n for d, n in STARTING_BANKNOTES.items()) == STARTING_CASH == 3000
        )
        assert Player("X").money == 3000

    def test_banknote_breakdown_uses_only_denominations(self):
        for amount in (0, 4, 17, 1234, 3000):
            bd = banknote_breakdown(amount)
            assert sum(int(d) * n for d, n in bd.items()) <= amount
            assert all(int(d) in (1000, 500, 100, 50, 20, 10, 5) for d in bd)

    def test_banker_defaults_and_non_playing(self):
        state = ErloGame().get_state()
        assert state["banker_idx"] == 0
        assert state["banker_is_player"] is True
        g = ErloGame(banker_idx=1, banker_is_player=False)
        assert g.get_state()["banker_idx"] == 1
        assert g.get_state()["banker_is_player"] is False

    def test_fresh_state_banknotes_are_exact_official_breakdown(self):
        expected = {"1000": 1, "500": 2, "100": 6, "50": 4, "20": 5, "10": 8, "5": 4}
        state = ErloGame().get_state()
        for p in state["players"]:
            assert p["banknotes"] == expected
            assert sum(int(d) * n for d, n in p["banknotes"].items()) == 3000

    def test_banknotes_after_transaction_use_bank_change(self):
        from erlobiznes.player import banknotes_view

        p = Player("X")
        assert banknotes_view(p) == {
            "1000": 1,
            "500": 2,
            "100": 6,
            "50": 4,
            "20": 5,
            "10": 8,
            "5": 4,
        }
        p.pay(120)
        view = banknotes_view(p)
        assert sum(int(d) * n for d, n in view.items()) == 2880

    def test_bank_supply(self):
        g = ErloGame()
        assert (BANK_HOUSES, BANK_HOTELS) == (32, 12)
        assert g.bank_houses == 32 and g.bank_hotels == 12
        state = g.get_state()
        assert state["bank_houses"] == 32 and state["bank_hotels"] == 12


class TestChanceDecksFull:
    def test_sixteen_each_unique(self):
        g = ErloGame()
        for deck in (g.red_deck, g.blue_deck):
            assert len(deck.cards) == 16
            assert len({c.text for c in deck.cards}) == 16

    def test_get_out_of_jail_token_escapes_immediately(self):
        p = Player("X")
        p.in_jail = True
        p.get_out_of_jail_free = 1
        escaped, _ = p.attempt_jail_escape()
        assert escaped and not p.in_jail and p.get_out_of_jail_free == 0
        assert p.jail_turns == 0

    def test_collect_insolvent_payer_defers_then_bankrupts_to_collector(self):
        g = ErloGame()
        collector, payer = g.players
        payer.money = 10
        collect_from_each_player(g, collector, 50)
        assert not payer.bankrupt
        assert g.pending_payment is not None
        assert g.pending_payment["player_idx"] == 1
        assert g.pending_payment["recipient_idx"] == 0
        assert g.pending_payment["off_turn"] is True
        msgs = g.resolve_pending_payment()
        assert payer.bankrupt and payer.money == 0
        assert collector.money == 3000 + 10
        assert any(collector.name in m and "bankrutuje" in m for m in msgs)
        assert g.game_over and g.winner == collector.name

    def test_jailed_collect_debtor_bankrupts_without_liquidation_deadlock(self):
        g = ErloGame()
        collector, payer = g.players
        saloniki = g.board.fields[1]
        payer.properties.append(saloniki)
        payer.money = 10
        payer.in_jail = True
        collect_from_each_player(g, collector, 50)
        assert g.pending_payment is not None
        blocked = g.handle_mortgage(1, saloniki["id"])
        assert any("więzieniu" in m for m in blocked)
        msgs = g.resolve_pending_payment()
        assert g.pending_payment is None
        assert payer.bankrupt and payer.money == 0
        assert collector.money == 3000 + 10
        assert saloniki in collector.properties
        assert any("bankrutuje" in m for m in msgs)
        assert g.game_over and g.winner == collector.name

    def test_collect_insolvent_payer_can_mortgage_before_paying(self):
        g = ErloGame()
        collector, payer = g.players
        saloniki = g.board.fields[1]
        payer.properties.append(saloniki)
        payer.money = 10
        collect_from_each_player(g, collector, 50)
        assert g.pending_payment is not None and not payer.bankrupt
        msgs = g.handle_mortgage(1, saloniki["id"])
        assert any("zastawia" in m for m in msgs)
        assert payer.money == 70
        g.resolve_pending_payment()
        assert g.pending_payment is None
        assert not payer.bankrupt
        assert payer.money == 20
        assert collector.money == 3050

    def test_collect_queues_behind_existing_pending_and_pauses_doubles(self):
        g = ErloGame()
        p0, p1 = g.players
        p0.position = 0
        p1.money = 5
        card = next(
            c
            for c in g.blue_deck.cards
            if c.text == "Każdy gracz płaci Ci 10 $ za usługi"
        )
        g.blue_deck.deck.remove(card)
        g.blue_deck.deck.insert(0, card)
        # Simulate a pre-existing deferred payment: the collect debt queues
        # behind it instead of bankrupting the payer mid-roll.
        g.pending_payment = {
            "player_idx": 1,
            "amount": 1,
            "recipient_idx": 0,
            "reason": "card",
            "off_turn": True,
        }
        g.dice.roll = iter([1, 1]).__next__
        msgs = g.play_turn(p0)
        assert not g.game_over
        assert not p1.bankrupt
        assert len(g.pending_payments) == 1
        assert g.pending_payments[0]["amount"] == 10
        assert g.pending_payments[0]["player_idx"] == 1
        assert g.pending_extra_roll == 1  # doubles pause owed after payments
        assert not any("idzie do więzienia" in m for m in msgs)
        assert not p0.in_jail  # no phantom extra roll
        # Drain sequentially: first payment settles, queued one promotes and
        # bankrupts (payer cannot cover 10$ from the remaining 4$).
        g.resolve_pending_payment()
        assert g.pending_payment is not None
        assert g.pending_payment["amount"] == 10
        msgs = g.resolve_pending_payment()
        assert p1.bankrupt
        assert any("bankrutuje" in m for m in msgs)
        assert g.game_over and g.winner == p0.name

    def test_collect_two_short_payers_both_defer_and_mortgage_sequentially(self):
        from erlobiznes.player import Player

        g = ErloGame()
        g.players.append(Player("Ann"))
        collector, payer1, payer2 = g.players
        saloniki, ateny = g.board.fields[1], g.board.fields[3]
        payer1.properties.append(saloniki)
        payer2.properties.append(ateny)
        payer1.money = payer2.money = 10
        collect_from_each_player(g, collector, 50)
        assert not payer1.bankrupt and not payer2.bankrupt
        assert g.pending_payment["player_idx"] == 1
        assert len(g.pending_payments) == 1
        assert g.pending_payments[0]["player_idx"] == 2
        assert g.pending_payments[0]["off_turn"] is True
        # Queue survives save/restore.
        g2 = ErloGame()
        g2.players.append(Player("Ann"))
        g2.restore(g.save())
        assert g2.pending_payment["player_idx"] == 1
        assert g2.pending_payments[0]["player_idx"] == 2
        # Payer 1 mortgages and pays; payer 2 promotes, then does the same.
        assert any("zastawia" in m for m in g.handle_mortgage(1, saloniki["id"]))
        g.resolve_pending_payment()
        assert payer1.money == 20 and not payer1.bankrupt
        assert g.pending_payment is not None
        assert g.pending_payment["player_idx"] == 2
        assert any("zastawia" in m for m in g.handle_mortgage(2, ateny["id"]))
        g.resolve_pending_payment()
        assert g.pending_payment is None
        assert payer2.money == 20 and not payer2.bankrupt
        assert collector.money == 3100

    def test_off_turn_debtor_bankruptcy_preserves_doubles_extra_roll(self):
        from erlobiznes.player import Player

        g = ErloGame()
        g.players.append(Player("Ann"))
        collector, payer1, payer2 = g.players
        ateny = g.board.fields[3]
        payer2.properties.append(ateny)
        payer1.money = 5
        payer2.money = 10
        g.current_player_idx = 0
        g.pending_extra_roll = 1  # collector rolled doubles before the card
        collect_from_each_player(g, collector, 50)
        g.resolve_pending_payment()  # payer1 bankrupts; payer2 promotes
        assert payer1.bankrupt
        assert g.pending_payment["player_idx"] == 2
        assert g.pending_extra_roll == 1
        g.handle_mortgage(2, ateny["id"])
        g.resolve_pending_payment()
        assert g.pending_payment is None
        assert g.pending_extra_roll == 1

    def test_movement_card_resolves_landing_field(self):
        g = ErloGame()
        p = g.players[0]
        # Field 22 is red chance; forward 3 lands on unowned railway 25.
        card = next(
            c for c in g.red_deck.cards if c.text == "Posuwasz się naprzód o 3 pola"
        )
        g.red_deck.deck.remove(card)
        g.red_deck.deck.insert(0, card)
        p.position = 22
        p.money = 100
        g._resolve_field(p, 22, 7)
        assert p.position == 25
        assert g.pending_purchase is not None
        assert g.pending_purchase["field"] == 25

    def test_movement_card_to_owned_city_creates_rent_claim(self):
        g = ErloGame()
        payer, owner = g.players
        wieden = g.board.fields[39]
        owner.properties.append(wieden)
        card = next(c for c in g.red_deck.cards if c.text == "Jedziesz do Wiednia")
        g.red_deck.deck.remove(card)
        g.red_deck.deck.insert(0, card)
        payer.position = 22
        g._resolve_field(payer, 22, 7)
        assert payer.position == 39
        assert g.pending_rent_claim is not None
        assert g.pending_rent_claim["field_id"] == wieden["id"]

    def test_collect_and_pay_each_skip_bankrupt(self):
        g = ErloGame()
        bankrupt = Player("Carol")
        bankrupt.bankrupt = True
        bankrupt.money = 700
        g.players.append(bankrupt)
        collector, other = g.players[0], g.players[1]
        collect_from_each_player(g, collector, 50)
        assert bankrupt.money == 700
        assert collector.money == 3000 + 50
        assert other.money == 3000 - 50
        pay_each_player(g, collector, 10)
        assert bankrupt.money == 700
        assert collector.money == 3000 + 50 - 10
        assert other.money == 3000 - 50 + 10


class TestBuilding:
    def test_requires_full_group(self):
        g = ErloGame()
        p = g.players[0]
        saloniki = g.board.fields[1]
        p.properties.append(saloniki)
        msgs = g.handle_build(0, saloniki["id"], "house")
        assert any("wszystkie miasta" in m for m in msgs)
        assert g.bank_houses == 32 and p.money == 3000

    def test_build_house_cost_and_supply(self):
        g = ErloGame()
        p = g.players[0]
        fields = give_group(g, p, "Grecja")
        msgs = g.handle_build(0, fields[0]["id"], "house")
        assert any("buduje dom" in m for m in msgs)
        assert p.money == 3000 - 100
        assert g.bank_houses == 31
        assert g.get_state()["players"][0]["properties"][0]["houses"] == 1

    def test_proportional_building(self):
        g = ErloGame()
        p = g.players[0]
        fields = give_group(g, p, "Grecja")
        g.handle_build(0, fields[0]["id"], "house")
        reset_build_round(g)
        # Second house on same city while other city has none: rejected.
        msgs = g.handle_build(0, fields[0]["id"], "house")
        assert any("proporcjonalna" in m for m in msgs)
        msgs = g.handle_build(0, fields[1]["id"], "house")
        assert any("buduje dom" in m for m in msgs)

    def test_max_three_houses_per_round_one_per_city(self):
        g = ErloGame()
        p = g.players[0]
        fields = give_group(g, p, "Włochy")  # 3 cities
        for f in fields:
            g.handle_build(0, f["id"], "house")
        assert g.builds_this_round == 3
        msgs = g.handle_build(0, fields[0]["id"], "house")
        assert any("Maksymalnie 3 domy" in m for m in msgs)
        # New round (other player builds, then back): allowed again.
        other = g.players[1]
        give_group(g, other, "Grecja")
        g.current_player_idx = 1
        g.handle_build(1, other.properties[0]["id"], "house")
        g.current_player_idx = 0
        msgs = g.handle_build(0, fields[0]["id"], "house")
        assert any("buduje dom" in m for m in msgs)

    def test_build_round_resets_after_opponent_turn_without_building(self, mocker):
        # Regression: A builds 3 (round limit), B takes a whole turn
        # building nothing, then A must be able to build again. Previously
        # the counter only reset when a *different* player built, so B's
        # idle turn left A blocked forever.
        g = ErloGame()
        a, b = g.players
        fields = give_group(g, a, "Włochy")  # 3 cities
        for f in fields:
            msgs = g.handle_build(0, f["id"], "house")
            assert any("buduje dom" in m for m in msgs)
        assert g.builds_this_round == 3
        msgs = g.handle_build(0, fields[0]["id"], "house")
        assert any("Maksymalnie 3 domy" in m for m in msgs)

        # B's turn: rolls, builds nothing, turn passes.
        g.current_player_idx = 1
        mocker.patch.object(g.dice, "roll", side_effect=[1, 2])
        g.play_turn(b)  # lands Ateny (unowned) -> pending purchase, cleared below
        g.pending_purchase = None
        assert g.build_round_owner_idx == 1
        assert g.builds_this_round == 0

        # A again: allowance restored.
        g.current_player_idx = 0
        msgs = g.handle_build(0, fields[0]["id"], "house")
        assert any("buduje dom" in m for m in msgs)
        assert g.builds_this_round == 1

    def test_own_roll_does_not_reset_pre_roll_builds(self, mocker):
        # Builds made before rolling belong to the current turn: the
        # player's own play_turn must not wipe the counter (otherwise
        # building 3 before + 3 after a double-roll would be allowed).
        g = ErloGame()
        a = g.players[0]
        fields = give_group(g, a, "Włochy")
        g.handle_build(0, fields[0]["id"], "house")
        assert g.builds_this_round == 1
        mocker.patch.object(g.dice, "roll", side_effect=[1, 3])  # tax, affordable
        g.play_turn(a)
        assert g.builds_this_round == 1
        assert fields[0]["id"] in g.built_props_this_round

    def test_hotel_upgrade_returns_houses(self):
        g = ErloGame()
        p = g.players[0]
        fields = give_group(g, p, "Grecja")
        for _ in range(4):
            for f in fields:
                reset_build_round(g)
                g.handle_build(0, f["id"], "house")
        assert g.bank_houses == 32 - 8
        reset_build_round(g)
        money = p.money
        msgs = g.handle_build(0, fields[0]["id"], "hotel")
        assert any("hotel" in m for m in msgs)
        assert p.money == money - 100  # hotel fee = house_cost
        assert g.bank_houses == 32 - 8 + 4
        assert g.bank_hotels == 11
        prop_state = g.get_state()["players"][0]["properties"][0]
        assert prop_state["hotel"] is True

    def test_hotel_requires_four_houses(self):
        g = ErloGame()
        p = g.players[0]
        fields = give_group(g, p, "Grecja")
        g.handle_build(0, fields[0]["id"], "house")
        money = p.money
        # Fresh round, so rejection comes from houses<4, not per-round cap.
        reset_build_round(g)
        msgs = g.handle_build(0, fields[0]["id"], "hotel")
        assert any("Maksymalnie 4 domy" in m for m in msgs)
        assert g.bank_hotels == 12
        assert g.bank_houses == 31
        assert p.money == money
        assert g._level(fields[0]["id"]) == 1

    def test_jailed_player_cannot_sell_building(self):
        g = ErloGame()
        p = g.players[0]
        fields = give_group(g, p, "Grecja")
        g.handle_build(0, fields[0]["id"], "house")
        money = p.money
        p.in_jail = True
        msgs = g.handle_sell_building(0, fields[0]["id"])
        assert any("więzieniu" in m for m in msgs)
        assert p.money == money
        assert g._level(fields[0]["id"]) == 1
        assert g.bank_houses == 31

    def test_build_blocked_mortgaged_group_and_jail(self):
        g = ErloGame()
        p = g.players[0]
        fields = give_group(g, p, "Grecja")
        p.mortgage_property(fields[1]["id"])
        msgs = g.handle_build(0, fields[0]["id"], "house")
        assert any("zastawionej" in m for m in msgs)

        g2 = ErloGame()
        p2 = g2.players[0]
        give_group(g2, p2, "Grecja")
        p2.in_jail = True
        msgs = g2.handle_build(0, p2.properties[0]["id"], "house")
        assert any("więzieniu" in m for m in msgs)

    def test_sell_building_half_value_proportional(self):
        g = ErloGame()
        p = g.players[0]
        fields = give_group(g, p, "Grecja")
        g.handle_build(0, fields[0]["id"], "house")
        money = p.money
        msgs = g.handle_sell_building(0, fields[0]["id"])
        assert any("sprzedaje budynek" in m for m in msgs)
        assert p.money == money + 50  # half of 100
        assert g.bank_houses == 32
        # nothing left to sell
        assert g.handle_sell_building(0, fields[0]["id"])

    def test_sell_not_proportional_rejected(self):
        g = ErloGame()
        p = g.players[0]
        fields = give_group(g, p, "Grecja")
        g.handle_build(0, fields[0]["id"], "house")
        reset_build_round(g)
        g.handle_build(0, fields[1]["id"], "house")
        # both at 1: either may sell; build second on first then try other
        reset_build_round(g)
        g.handle_build(0, fields[0]["id"], "house")
        msgs = g.handle_sell_building(0, fields[1]["id"])
        assert any("proporcjonalna" in m for m in msgs)

    def test_hotel_downgrade_on_sell(self):
        g = ErloGame()
        p = g.players[0]
        fields = give_group(g, p, "Grecja")
        for _ in range(4):
            for f in fields:
                reset_build_round(g)
                g.handle_build(0, f["id"], "house")
        reset_build_round(g)
        g.handle_build(0, fields[0]["id"], "hotel")
        houses_before = g.bank_houses
        money = p.money
        msgs = g.handle_sell_building(0, fields[0]["id"])
        assert any("hotel" in m for m in msgs)
        assert p.money == money + 50
        assert g.bank_houses == houses_before - 4
        assert g.bank_hotels == 12
        assert g._level(fields[0]["id"]) == 4

    def test_hotel_sells_outright_when_bank_lacks_houses(self):
        g = ErloGame()
        p = g.players[0]
        fields = give_group(g, p, "Grecja")
        g.buildings[fields[0]["id"]] = {"houses": 0, "hotel": True}
        g.bank_houses = 0
        g.bank_hotels = 11
        money = p.money
        msgs = g.handle_sell_building(0, fields[0]["id"])
        assert any("hotel" in m for m in msgs)
        assert p.money == money + 250  # 5 levels x half of house_cost
        assert g.bank_houses == 0
        assert g.bank_hotels == 12
        assert g._level(fields[0]["id"]) == 0

    def test_deferred_payment_can_sell_hotel_when_bank_lacks_houses(self):
        g = ErloGame()
        p = g.players[0]
        fields = give_group(g, p, "Grecja")
        g.buildings[fields[0]["id"]] = {"houses": 0, "hotel": True}
        g.bank_houses = 0
        p.money = 0
        g.pending_payment = {
            "player_idx": 0,
            "amount": 200,
            "recipient_idx": None,
            "reason": "card",
        }
        g.handle_sell_building(0, fields[0]["id"])
        msgs = g.resolve_pending_payment()
        assert not p.bankrupt
        assert g.pending_payment is None
        assert p.money == 50
        assert not any("nadal nie stać" in m for m in msgs)


class TestRentWithBuildingsAndClaim:
    def test_rent_by_house_level_not_doubled(self, mocker):
        g = ErloGame()
        owner = g.players[1]
        fields = give_group(g, owner, "Grecja")
        g.buildings[fields[0]["id"]] = {"houses": 1, "hotel": False}
        payer = g.players[0]
        payer.position = 1
        g._resolve_field(payer, 1, 2)
        assert g.pending_rent_claim["amount"] == fields[0]["rent"][1]
        assert g.pending_rent_claim["amount"] != fields[0]["rent"][0] * 2

    def test_rent_hotel_level(self):
        g = ErloGame()
        owner = g.players[1]
        fields = give_group(g, owner, "Grecja")
        g.buildings[fields[0]["id"]] = {"houses": 0, "hotel": True}
        payer = g.players[0]
        payer.position = 1
        g._resolve_field(payer, 1, 2)
        assert g.pending_rent_claim["amount"] == fields[0]["rent"][5]

    def test_claim_forfeit_and_wrong_owner(self, mocker):
        g = ErloGame()
        owner = g.players[1]
        saloniki = g.board.fields[1]
        owner.properties.append(saloniki)
        payer = g.players[0]
        payer.position = 1
        g._resolve_field(payer, 1, 2)
        assert g.claim_rent(0, True)  # payer is not owner
        assert g.pending_rent_claim is not None
        msgs = g.claim_rent(1, False)
        assert any("nie upomniał" in m for m in msgs)
        assert payer.money == 3000 and owner.money == 3000
        assert g.pending_rent_claim is None

    def test_jailed_owner_no_rent(self):
        g = ErloGame()
        owner = g.players[1]
        saloniki = g.board.fields[1]
        owner.properties.append(saloniki)
        owner.in_jail = True
        payer = g.players[0]
        payer.position = 1
        msgs = g._resolve_field(payer, 1, 2)
        assert payer.money == 3000 and owner.money == 3000
        assert g.pending_rent_claim is None
        assert any("więzieniu" in m for m in msgs)


class TestBuiltRestrictions:
    def test_trade_built_rejected_until_buildings_sold(self):
        g = ErloGame()
        p = g.players[0]
        fields = give_group(g, p, "Grecja")
        g.handle_build(0, fields[0]["id"], "house")
        g.propose_trade(0, 1, fields[0]["__name__"], 100, "sell")
        msgs = g.respond_trade(1, "accept")
        assert any("budynki" in m for m in msgs)
        assert g.handle_sell_building(0, fields[0]["id"])
        g.propose_trade(0, 1, fields[0]["__name__"], 100, "sell")
        msgs = g.respond_trade(1, "accept")
        assert any("Transakcja" in m for m in msgs)

    def test_mortgage_built_group_rejected(self):
        g = ErloGame()
        p = g.players[0]
        fields = give_group(g, p, "Grecja")
        g.handle_build(0, fields[0]["id"], "house")
        msgs = g.handle_mortgage(0, fields[1]["id"])
        assert any("budynki" in m for m in msgs)
        assert not p.is_mortgaged(fields[1]["id"])

    def test_jailed_cannot_trade_or_mortgage(self):
        g = ErloGame()
        p = g.players[0]
        saloniki = g.board.fields[1]
        p.properties.append(saloniki)
        p.in_jail = True
        assert any(
            "więzieniu" in m for m in g.propose_trade(0, 1, "Saloniki", 100, "sell")
        )
        assert any("więzieniu" in m for m in g.handle_mortgage(0, saloniki["id"]))


class TestBankruptcyRules:
    def test_bankruptcy_hotel_liquidation_does_not_double_count_houses(self):
        # Regression: 4 houses were returned to bank at hotel upgrade, so
        # liquidation must not return them again (32 -> 36 supply bug).
        g = ErloGame()
        debtor = g.players[0]
        fields = give_group(g, debtor, "Grecja")
        g.buildings[fields[0]["id"]] = {"houses": 0, "hotel": True}
        g.bank_houses = 32
        g.bank_hotels = 11
        g.declare_bankruptcy(0, None)
        assert g.bank_houses == 32
        assert g.bank_hotels == 12

    def test_bankruptcy_to_player_transfers_cash_properties_buildings_sold(self):
        g = ErloGame()
        debtor, creditor = g.players
        fields = give_group(g, debtor, "Grecja")
        g.buildings[fields[0]["id"]] = {"houses": 1, "hotel": False}
        g.bank_houses -= 1
        debtor.money = 10
        creditor.money = 500
        g.pending_payment = {
            "player_idx": 0,
            "amount": 99999,
            "recipient_idx": 1,
            "reason": "rent",
        }
        g.resolve_pending_payment()
        assert debtor.bankrupt and debtor.properties == [] and debtor.money == 0
        # creditor gets remaining cash + 50 building-sale proceeds
        assert creditor.money == 500 + 10 + 50
        assert {p["id"] for p in creditor.properties} == {f["id"] for f in fields}
        assert g.bank_houses == 32  # house returned to bank
        assert g.game_over and g.winner == creditor.name  # sole survivor

    def test_bankruptcy_to_bank_properties_return(self):
        g = ErloGame()
        debtor = g.players[0]
        give_group(g, debtor, "Grecja")
        debtor.money = 0
        g.pending_payment = {
            "player_idx": 0,
            "amount": 99999,
            "recipient_idx": None,
            "reason": "tax",
        }
        msgs = g.resolve_pending_payment()
        assert any("wobec banku" in m for m in msgs)
        assert debtor.bankrupt and debtor.properties == []
        assert all(not debtor.is_mortgaged(f["id"]) for f in g.board.fields)
        assert g.game_over and g.winner == "Zed"

    def test_building_sale_value_counts_as_raiseable(self):
        g = ErloGame()
        debtor = g.players[0]
        fields = give_group(g, debtor, "Grecja")
        g.buildings[fields[0]["id"]] = {"houses": 4, "hotel": False}
        debtor.money = 0
        # owes 150: building sale (200) + mortgages can cover -> not bankrupt yet
        g.pending_payment = {
            "player_idx": 0,
            "amount": 150,
            "recipient_idx": None,
            "reason": "tax",
        }
        msgs = g.resolve_pending_payment()
        assert not debtor.bankrupt
        assert any("nadal nie stać" in m for m in msgs)
        assert g.pending_payment is not None


class TestDeferredPayEachBankruptcy:
    def test_two_player_deferred_pay_each_bankruptcy_pays_other_player(self):
        g = ErloGame()
        debtor, creditor = g.players
        fields = give_group(g, debtor, "Grecja")
        for field in fields:
            debtor.mortgaged.add(field["id"])  # no raiseable funds left
        debtor.money = 10
        creditor.money = 500
        pay_each_player(g, debtor, 50)
        assert g.pending_payment is not None
        assert g.pending_payment["amount"] == 50
        assert g.pending_payment["recipients"] == [{"player_idx": 1, "amount": 50}]
        assert g.pending_payment["recipient_idx"] is None

        msgs = g.resolve_pending_payment()
        assert debtor.bankrupt and debtor.properties == [] and debtor.money == 0
        assert creditor.money == 500 + 10
        assert {p["id"] for p in creditor.properties} == {f["id"] for f in fields}
        assert any(creditor.name in m and "wobec" in m for m in msgs)
        assert not any("banku" in m for m in msgs)
        assert g.game_over and g.winner == creditor.name

    def test_deferred_pay_each_success_pays_all_recipients(self):
        from erlobiznes.player import Player

        g = ErloGame()
        g.players.append(Player("Ann"))
        debtor, creditor, other = g.players
        debtor.money = 50  # owes 50 to each of two others, so 100 total
        creditor.money = 100
        other.money = 200
        pay_each_player(g, debtor, 50)
        assert g.pending_payment is not None
        assert g.pending_payment["amount"] == 100
        assert debtor.money == 50

        debtor.receive(50)
        msgs = g.resolve_pending_payment()
        assert msgs == []
        assert g.pending_payment is None
        assert debtor.money == 0
        assert creditor.money == 150
        assert other.money == 250
        assert not debtor.bankrupt

    def test_multi_recipient_deferred_pay_each_bankruptcy_splits_assets(self):
        from erlobiznes.player import Player

        g = ErloGame()
        g.players.append(Player("Ann"))
        debtor, creditor, other = g.players
        fields = give_group(g, debtor, "Grecja")
        for field in fields:
            debtor.mortgaged.add(field["id"])  # no raiseable funds left
        debtor.money = 11
        creditor.money = 100
        other.money = 200
        pay_each_player(g, debtor, 50)
        assert g.pending_payment is not None
        assert g.pending_payment["amount"] == 100
        assert len(g.pending_payment["recipients"]) == 2

        msgs = g.resolve_pending_payment()
        assert debtor.bankrupt and debtor.properties == [] and debtor.money == 0
        # 11 split equally: floor 5 each, rounding remainder to first creditor.
        assert creditor.money == 100 + 6
        assert other.money == 200 + 5
        # Properties go to the largest claimant (tie -> first listed).
        assert {p["id"] for p in creditor.properties} == {f["id"] for f in fields}
        assert other.properties == []
        assert any(
            creditor.name in m and other.name in m and "graczy" in m for m in msgs
        )
        assert not g.game_over  # two survivors remain


class TestAuctionAndBuildPersistence:
    def test_jailed_player_cannot_bid_auction_but_can_pass(self):
        g = ErloGame()
        p1 = g.players[1]
        p1.in_jail = True
        g.active_auction = {
            "field": 1,
            "starting_price": 50,
            "current_bid": 0,
            "current_bidder": None,
            "auction_turn": 1,
            "pass_count": 0,
            "original_player": 0,
        }
        msgs = g.place_bid(1, 100)
        assert any("więzieniu" in m for m in msgs)
        assert g.active_auction["current_bidder"] is None
        assert g.active_auction["current_bid"] == 0
        g.pass_bid(1)
        assert g.active_auction is None

    def test_jailed_player_cannot_counter_trade(self):
        g = ErloGame()
        proposer, target = g.players
        saloniki = g.board.fields[1]
        proposer.properties.append(saloniki)
        g.propose_trade(0, 1, saloniki["__name__"], 100, "sell")
        target.in_jail = True
        msgs = g.respond_trade(1, "counter", new_price=200)
        assert any("więzieniu" in m for m in msgs)
        assert g.active_trade["proposer_idx"] == 0
        assert g.active_trade["price"] == 100

    def test_auction_pass_ends_with_one_active_opponent(self):
        from erlobiznes.player import Player

        g = ErloGame()
        g.players.append(Player("Ann"))
        g.players[1].bankrupt = True
        g.active_auction = {
            "field": 1,
            "starting_price": 50,
            "current_bid": 0,
            "current_bidder": None,
            "auction_turn": 0,
            "pass_count": 0,
            "original_player": 0,
        }
        g.place_bid(0, 100)
        assert g.active_auction["auction_turn"] == 2
        g.pass_bid(2)
        assert g.active_auction is None
        assert g.players[0].money == 3000 - 100
        assert any(p["id"] == g.board.fields[1]["id"] for p in g.players[0].properties)

    def test_build_round_allowance_survives_restore(self):
        g = ErloGame()
        fields = give_group(g, g.players[0], "Grecja")
        g.handle_build(0, fields[0]["id"], "house")
        saved = g.save()
        g2 = ErloGame()
        g2.restore(saved)
        assert g2.build_round_owner_idx == 0
        assert g2.builds_this_round == 1
        assert g2.built_props_this_round == {fields[0]["id"]}
        msgs = g2.handle_build(0, fields[0]["id"], "house")
        assert any("Maksymalnie" in m for m in msgs)

    def test_rent_claim_rechecks_ownership(self):
        g = ErloGame()
        owner, payer = g.players[1], g.players[0]
        saloniki = g.board.fields[1]
        owner.properties.append(saloniki)
        g.pending_rent_claim = {
            "player_idx": 0,
            "owner_idx": 1,
            "amount": 4,
            "field_id": saloniki["id"],
            "field_name": "Saloniki",
        }
        owner.properties.remove(saloniki)
        payer.properties.append(saloniki)
        msgs = g.claim_rent(1, True)
        assert owner.money == 3000
        assert payer.money == 3000
        assert g.pending_rent_claim is None
        assert msgs

    def test_chance_charge_uses_pending_start_bonus(self):
        g = ErloGame()
        p = g.players[0]
        p.money = 50
        p.position = 38
        card = next(
            c
            for c in g.red_deck.cards
            if c.text == "Płacisz składkę ubezpieczeniową 200 $"
        )
        g.red_deck.deck.remove(card)
        g.red_deck.deck.insert(0, card)
        # Roll (4,5) lands on red chance 7 while crossing Start: bonus 400 pending.
        g.dice.roll = iter([4, 5]).__next__
        g._bonus_available = 0
        msgs = g.play_turn(p)
        assert p.position == 7
        assert g.pending_payment is None
        assert p.money == 50 + 400 - 200
        assert any("ubezpieczeniową" in m for m in msgs)

    def test_collect_does_not_lend_collector_start_bonus_to_payer(self):
        g = ErloGame()
        collector, payer = g.players
        collector.position = 38
        payer.money = 10
        card = next(
            c
            for c in g.red_deck.cards
            if c.text == "Urodziny! Każdy gracz płaci Ci 50 $"
        )
        g.red_deck.deck.remove(card)
        g.red_deck.deck.insert(0, card)
        g.dice.roll = iter([4, 5]).__next__
        g.play_turn(collector)
        assert payer.money == 10
        assert not payer.bankrupt
        assert g.pending_payment is not None
        assert g.pending_payment["player_idx"] == 1
        assert g.pending_payment["off_turn"] is True


class TestTimedEnd:
    def test_net_worth_formula(self):
        g = ErloGame()
        p = g.players[0]
        fields = give_group(g, p, "Grecja")  # 120 + 120
        p.money = 1000
        p.mortgage_property(fields[1]["id"])  # counts 60 (half of 120)
        g.buildings[fields[0]["id"]] = {"houses": 2, "hotel": False}  # 200
        assert g.net_worth(p) == 1000 + 120 + 60 + 200

    def test_finish_by_net_worth_picks_richest(self):
        g = ErloGame()
        g.players[0].money = 100
        g.players[1].money = 5000
        msgs = g.finish_by_net_worth()
        assert g.game_over and g.winner == "Zed"
        assert any("Koniec gry" in m for m in msgs)


class TestWebRulesEndpoints:
    def test_rent_claim_blocks_roll_then_transfers(self, mocker):
        client.post("/reset")
        g = app.state.game
        saloniki = g.board.fields[1]
        g.players[1].properties.append(saloniki)
        g.players[0].position = 38
        mocker.patch.object(g.dice, "roll", side_effect=[1, 2])
        data = client.post("/roll").json()
        assert data["state"]["pending_rent_claim"] is not None
        assert data["state"]["pending_rent_claim"]["amount"] == 4
        # crossed Start (+400) but rent not yet moved
        assert data["state"]["players"][0]["money"] == 3400
        blocked = client.post("/roll").json()
        assert blocked["moves"] == []
        resp = client.post("/rent/claim", json={"player_idx": 1, "claim": True}).json()
        assert resp["state"]["pending_rent_claim"] is None
        assert resp["state"]["players"][0]["money"] == 3400 - 4
        assert resp["state"]["players"][1]["money"] == 3000 + 4
        assert resp["state"]["current_player_idx"] == 1
        client.post("/reset")

    def test_build_endpoint_and_timed_end(self):
        client.post("/reset")
        g = app.state.game
        give_group(g, g.players[0], "Grecja")
        prop_id = g.board.fields[1]["id"]
        resp = client.post(
            "/build", json={"player_idx": 0, "property_id": prop_id, "mode": "house"}
        ).json()
        assert any("buduje dom" in m for m in resp["messages"])
        assert resp["state"]["bank_houses"] == 31
        resp = client.post("/game/end").json()
        assert resp["state"]["game_over"] is True
        # p0: 2900 cash + 240 properties + 100 house = 3240 > p1 3000
        assert resp["state"]["winner"] == "Jo"
        client.post("/reset")

    def test_game_end_blocked_during_auction(self):
        client.post("/reset")
        g = app.state.game
        g.active_auction = {
            "field": 1,
            "starting_price": 50,
            "current_bid": 100,
            "current_bidder": 0,
            "auction_turn": 1,
            "pass_count": 0,
            "original_player": 0,
        }
        resp = client.post("/game/end").json()
        assert resp["state"]["game_over"] is False
        assert resp["state"]["active_auction"] is not None
        assert any("licytacja" in m for m in resp["messages"])
        # Once game is over, auction endpoints must not transfer property.
        g.game_over = True
        g.winner = "Jo"
        client.post("/auction/pass", json={"player_idx": 1})
        assert g.players[0].money == 3000
        assert g.players[0].properties == []
        client.post("/reset")

    def test_off_turn_collect_payment_mortgage_and_resolve(self):
        from erlobiznes.cards import collect_from_each_player

        client.post("/reset")
        g = app.state.game
        collector, payer = g.players
        saloniki = g.board.fields[1]
        payer.properties.append(saloniki)
        payer.money = 10
        collect_from_each_player(g, collector, 50)
        assert g.pending_payment is not None and g.pending_payment["off_turn"]
        mortgage = client.post(
            "/mortgage", json={"player_idx": 1, "property_id": saloniki["id"]}
        ).json()
        assert any("zastawia" in m for m in mortgage["messages"])
        assert mortgage["state"]["players"][1]["money"] == 70
        resolved = client.post("/payment/resolve").json()
        assert resolved["state"]["pending_payment"] is None
        assert resolved["state"]["players"][1]["money"] == 20
        assert resolved["state"]["players"][0]["money"] == 3050
        assert resolved["state"]["players"][1]["bankrupt"] is False
        assert resolved["state"]["current_player_idx"] == 1
        client.post("/reset")
