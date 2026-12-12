from . import player, cards
from .board import Board
from .dice import Dice
from .i18n import (
    DEFAULT_LANG,
    country_display_name,
    field_display_name,
    get_messages,
    lang_override_var,
    normalize_lang,
)

SAVE_VERSION = 1

# Official rules: bank holds 32 houses and 12 hotels.
BANK_HOUSES = 32
BANK_HOTELS = 12
MAX_HOUSES_PER_CITY = 4
MAX_BUILDS_PER_ROUND = 3


class ErloGame:
    def __init__(self, banker_idx=0, banker_is_player=True, lang=DEFAULT_LANG):
        self._lang = normalize_lang(lang)
        self.login_players()
        self.board = Board()
        self.dice = Dice()
        self.red_deck = cards.get_default_red_deck()
        self.blue_deck = cards.get_default_blue_deck()
        self.game_over = False
        self.winner = None
        self.active_trade = None
        self.pending_purchase = None
        self.pending_payment = None
        # Further deferred payments queued behind pending_payment (e.g. a
        # collect-from-each card with two short payers). Promoted one by
        # one as each payment resolves.
        self.pending_payments = []
        self.pending_rent_claim = None
        # Consecutive doubles carried across a paused turn (see play_turn).
        self.pending_extra_roll = 0
        self.active_auction = None
        self.current_player_idx = 0
        self.last_roll = None
        self.last_moves = []
        # Structured info popups (chance cards, jail notices) for the current turn.
        self.popups = []
        # Chosen banker (official rules: may play or not).
        self.banker_idx = banker_idx
        self.banker_is_player = banker_is_player
        # Buildings by property id: {"houses": 0-4, "hotel": bool}
        self.buildings = {}
        self.bank_houses = BANK_HOUSES
        self.bank_hotels = BANK_HOTELS
        # "Max 3 per round, one per city" tracking; resets when a different
        # player starts building (new player's turn).
        self.build_round_owner_idx = None
        self.builds_this_round = 0
        self.built_props_this_round = set()
        # Per-resolution transient state (pass-Start funds, card move chain).
        self._bonus_available = 0
        self._bonus_player = None
        self._card_move_depth = 0
        self._card_extra_messages = []

    def login_players(self):
        # TODO: implement proper player login
        self.players = [player.Player("Jo"), player.Player("Zed")]

    @property
    def lang(self):
        # A read request's ContextVar override wins for this request only;
        # the persisted language (_lang) is never mutated by reads.
        override = lang_override_var.get()
        return override if override else self._lang

    @lang.setter
    def lang(self, value):
        self._lang = normalize_lang(value)

    @property
    def messages(self):
        return get_messages(self.lang)

    def set_lang(self, lang):
        self.lang = normalize_lang(lang)

    def field_name(self, field):
        name = field["__name__"] if isinstance(field, dict) else field
        return field_display_name(name, self.lang)

    def _get_owned_in_group(self, owner, field_type, country=None):
        count = 0
        for prop in owner.properties:
            if prop["type"] == field_type:
                if country is None or prop.get("country") == country:
                    count += 1
        return count

    def _is_group_complete(self, owner, country):
        if not country:
            return False
        total_in_country = sum(
            1 for f in self.board.fields if f.get("country") == country
        )
        owned_in_country = self._get_owned_in_group(owner, "city", country)
        return total_in_country == owned_in_country

    def _send_to_jail(self, p):
        p.in_jail = True
        p.position = 10
        p.jail_turns = 0

    def _group_fields(self, country):
        return [f for f in self.board.fields if f.get("country") == country]

    def _building(self, prop_id):
        return self.buildings.setdefault(prop_id, {"houses": 0, "hotel": False})

    def _level(self, prop_id):
        """Development level: 0-4 houses, 5 = hotel."""
        b = self.buildings.get(prop_id)
        if not b:
            return 0
        return 5 if b.get("hotel") else b.get("houses", 0)

    def _has_buildings_in_group(self, country):
        return any(self._level(f["id"]) > 0 for f in self._group_fields(country))

    def _active_players(self):
        return [p for p in self.players if not p.bankrupt]

    def _next_active_idx(self, idx):
        n = len(self.players)
        for step in range(1, n + 1):
            cand = (idx + step) % n
            if not self.players[cand].bankrupt:
                return cand
        return idx

    def net_worth(self, p):
        """Timed-end valuation: cash + unmortgaged terrain value
        + 1/2 value of mortgaged terrain + buildings value."""
        total = p.money
        for prop in p.properties:
            if p.is_mortgaged(prop["id"]):
                total += prop.get("mortgage", prop.get("price", 0) // 2)
            else:
                total += prop.get("price", 0)
            total += self._level(prop["id"]) * prop.get("house_cost", 0)
        return total

    def finish_by_net_worth(self):
        standings = sorted(
            self._active_players(), key=lambda p: (-self.net_worth(p), p.name)
        )
        self.game_over = True
        self.winner = standings[0].name if standings else None
        top = standings[0] if standings else None
        worth = self.net_worth(top) if top else 0
        return [self.messages["timed_end"].format(name=self.winner, worth=worth)]

    def _city_rent(self, owner, field):
        level = self._level(field["id"])
        rents = field.get("rent", [10])
        if level == 0:
            rent = rents[0]
            if self._is_group_complete(owner, field.get("country")):
                rent *= 2
            return rent
        return rents[min(level, len(rents) - 1)]

    def _reset_build_round(self, player_idx):
        if self.build_round_owner_idx != player_idx:
            self.build_round_owner_idx = player_idx
            self.builds_this_round = 0
            self.built_props_this_round = set()

    def play_turn(self, p):
        results = []
        self.last_moves = []
        self.popups = []
        self._card_extra_messages = []
        results.append(self.messages["turn_start"].format(name=p.name))

        # New turn for a different player expires the previous player's
        # build allowance ("max 3 per round"), even if that player built
        # nothing in between. Same player re-entering (pre-roll builds,
        # or owner unchanged) keeps their allowance; a paused turn
        # resumed via pending_extra_roll is not a new turn.
        if self.pending_extra_roll == 0:
            self._reset_build_round(self.players.index(p))

        if p.in_jail:
            escaped, msg = p.attempt_jail_escape(self.lang)
            results.append(msg)
            if not escaped:
                return results
            results.append(self.messages["jail_free"].format(name=p.name))

        # Doubles grant an extra roll; second consecutive double -> jail
        # (official Eurobiznes rule, see docs/eurobiznes_rules.md).
        # A paused turn resumes this streak instead of restarting it.
        doubles = self.pending_extra_roll
        self.pending_extra_roll = 0
        while True:
            d1, d2 = self.dice.roll(), self.dice.roll()
            is_double = d1 == d2
            doubles = doubles + 1 if is_double else 0
            steps = d1 + d2
            self.last_roll = {"total": steps, "rolls": [[d1, d2]]}
            rolls_desc = f"({d1},{d2})"

            if doubles == 2:
                jail_msg = self.messages["rolled_doubles_jail"].format(
                    name=p.name, rolls=rolls_desc
                )
                results.append(jail_msg)
                self.popups.append(
                    {
                        "kind": "info",
                        "title": self.messages["popup_jail_title"],
                        "message": jail_msg,
                    }
                )
                self._send_to_jail(p)
                return results

            start = p.position
            cross, new_pos = p.walk(steps, len(self.board.fields))
            self.last_moves.append(
                {"roll": dict(self.last_roll), "start": start, "end": new_pos}
            )
            results.append(
                self.messages["rolled_info"].format(
                    name=p.name, steps=steps, rolls=rolls_desc
                )
            )

            # Passing Start is paid after field resolution so a card that
            # sends the player to jail pays nothing (#6). The bonus still
            # counts as available funds during resolution, because rent,
            # tax and purchase fields cannot send the player to jail.
            bonus = cross * 400
            results.extend(self._resolve_field(p, new_pos, steps, bonus=bonus))

            if cross > 0 and not p.in_jail:
                results.append(
                    self.messages["passed_start"].format(name=p.name, reward=bonus)
                )
                p.receive(bonus)

            # Bankruptcy/game-over during resolution ends the turn immediately.
            if self.game_over:
                return results

            # Jail (field or card) always ends the turn
            if p.in_jail:
                return results

            # A purchase, payment or auction pauses the turn. Doubles still
            # owe an extra roll, so carry the streak across the pause.
            if (
                self.pending_purchase is not None
                or self.pending_payment is not None
                or self.pending_rent_claim is not None
                or self.active_auction is not None
            ):
                if is_double:
                    self.pending_extra_roll = doubles
                return results

            if not is_double:
                return results
            results.append(self.messages["extra_roll"].format(name=p.name))

    def _resolve_field(self, p, pos, steps, bonus=0):
        results = []
        field = self.board.fields[pos]
        # Funds available once the pass-Start bonus is paid. The bonus is
        # awarded after this call (see play_turn), so include it here.
        cash = p.money + bonus
        results.append(
            self.messages["landed_on"].format(
                field_name=self.field_name(field), field_type=field["type"]
            )
        )

        # Basic logic for different field types
        if field["type"] in ["city", "railway", "utility"]:
            owner = None
            for other_p in self.players:
                if field["id"] in [prop["id"] for prop in other_p.properties]:
                    owner = other_p
                    break

            if owner:
                if owner != p:
                    rent = 0
                    if owner.in_jail:
                        # Jailed owner loses the right to collect rent.
                        results.append(self.messages["owner_in_jail_no_rent"])
                    elif owner.is_mortgaged(field["id"]):
                        results.append(self.messages["property_mortgaged_no_rent"])
                    elif field["type"] == "city":
                        rent = self._city_rent(owner, field)
                        # rent[0] doubled only for unimproved full country
                        if self._level(field["id"]) == 0 and self._is_group_complete(
                            owner, field.get("country")
                        ):
                            results.append(
                                self.messages["country_bonus"].format(rent=rent)
                            )

                    elif field["type"] == "railway":
                        # Railway rent: 50, 100, 200, 400 based on count
                        count = self._get_owned_in_group(owner, "railway")
                        # JSON provides [50, 100, 200, 400]
                        rent_list = field.get("rent", [50, 100, 200, 400])
                        rent = rent_list[min(count - 1, len(rent_list) - 1)]

                    elif field["type"] == "utility":
                        # Utility rent: Sum of dice * multiplier (8x or 20x)
                        count = self._get_owned_in_group(owner, "utility")
                        multipliers = field.get("rent_multiplier", [8, 20])
                        mult = multipliers[min(count - 1, len(multipliers) - 1)]
                        rent = steps * mult
                        results.append(
                            self.messages["utility_rent"].format(
                                steps=steps, mult=mult, rent=rent
                            )
                        )

                    if rent > 0:
                        if cash < rent:
                            self._queue_pending_payment(
                                {
                                    "player_idx": self.players.index(p),
                                    "amount": rent,
                                    "recipient_idx": self.players.index(owner),
                                    "reason": "rent",
                                }
                            )
                            results.append(
                                self.messages["cannot_afford_rent"].format(
                                    name=p.name, rent=rent, owner_name=owner.name
                                )
                            )
                        else:
                            # Official rule: owner must claim rent before the
                            # next player rolls. No automatic transfer.
                            self.pending_rent_claim = {
                                "player_idx": self.players.index(p),
                                "owner_idx": self.players.index(owner),
                                "amount": rent,
                                "field_id": field["id"],
                                "field_name": self.field_name(field),
                            }
                            results.append(
                                self.messages["rent_claim_due"].format(
                                    owner_name=owner.name,
                                    rent=rent,
                                    name=p.name,
                                    field_name=self.field_name(field),
                                )
                            )
                else:
                    results.append(self.messages["own_property"])
            else:
                price = field.get("price", 0)
                results.append(self.messages["unowned_price"].format(price=price))
                self.pending_purchase = {
                    "player_idx": self.players.index(p),
                    "field": pos,
                    "price": price,
                    "awaiting_mortgage": cash < price,
                }

        elif field["type"] == "tax":
            cost = field.get("cost", 200)
            if cash < cost:
                self._queue_pending_payment(
                    {
                        "player_idx": self.players.index(p),
                        "amount": cost,
                        "recipient_idx": None,
                        "reason": "tax",
                    }
                )
                results.append(
                    self.messages["cannot_afford_tax"].format(
                        name=p.name, field_name=self.field_name(field), cost=cost
                    )
                )
            else:
                results.append(
                    self.messages["tax_paid"].format(
                        field_name=self.field_name(field), cost=cost
                    )
                )
                p.pay(cost)

        elif field["type"] == "chance":
            old_pos = p.position
            prev_bonus = self._bonus_available
            prev_bonus_player = self._bonus_player
            self._bonus_available = bonus
            self._bonus_player = p
            try:
                if field.get("color") == "red":
                    msg = self.red_deck.draw(self, p)
                else:
                    msg = self.blue_deck.draw(self, p)
            finally:
                self._bonus_available = prev_bonus
                self._bonus_player = prev_bonus_player
            results.append(msg)
            if self._card_extra_messages:
                results.extend(self._card_extra_messages)
                self._card_extra_messages.clear()
            dest_type = self.board.fields[p.position]["type"]
            if (
                p.position != old_pos
                and not p.in_jail
                and dest_type not in ("start", "jail")
                and self._card_move_depth < 3
            ):
                self._card_move_depth += 1
                try:
                    results.extend(
                        self._resolve_field(p, p.position, steps, bonus=bonus)
                    )
                finally:
                    self._card_move_depth -= 1

        elif field["type"] == "go_to_jail":
            jail_msg = self.messages["go_to_jail"].format(name=p.name)
            results.append(jail_msg)
            self.popups.append(
                {
                    "kind": "info",
                    "title": self.messages["popup_jail_title"],
                    "message": jail_msg,
                }
            )
            self._send_to_jail(p)

        return results

    def claim_rent(self, player_idx: int, claim: bool) -> list[str]:
        """Owner claims (or forfeits) rent before the next roll."""
        if not self.pending_rent_claim:
            return [self.messages["no_pending_rent_claim"]]
        claim_data = self.pending_rent_claim
        if player_idx != claim_data["owner_idx"]:
            return [self.messages["not_rent_owner"]]
        owner = self.players[claim_data["owner_idx"]]
        payer = self.players[claim_data["player_idx"]]
        amount = claim_data["amount"]
        self.pending_rent_claim = None
        if not claim:
            return [
                self.messages["rent_forfeited"].format(
                    owner_name=owner.name, rent=amount
                )
            ]
        if owner.in_jail:
            return [self.messages["owner_in_jail_no_rent"]]
        prop = self._find_property(owner, claim_data["field_id"])
        if not prop:
            return [self.messages["property_not_owned"]]
        if owner.is_mortgaged(prop["id"]):
            return [self.messages["property_mortgaged_no_rent"]]
        if payer.money < amount:
            # Payer can no longer cover it: fall back to mortgage rescue.
            self._queue_pending_payment(
                {
                    "player_idx": claim_data["player_idx"],
                    "amount": amount,
                    "recipient_idx": claim_data["owner_idx"],
                    "reason": "rent",
                }
            )
            return [
                self.messages["cannot_afford_rent"].format(
                    name=payer.name, rent=amount, owner_name=owner.name
                )
            ]
        payer.pay(amount)
        owner.receive(amount)
        return [
            self.messages["rent_claimed"].format(
                owner_name=owner.name, rent=amount, name=payer.name
            )
        ]

    # --- Building -----------------------------------------------------

    def _check_build(self, p, prop, player_idx):
        """Return error message or None. mode house/hotel decided by caller."""
        if p.in_jail:
            return self.messages["player_in_jail_blocked"]
        if prop["type"] != "city":
            return self.messages["build_not_city"]
        if self._is_group_complete(p, prop.get("country")) is False:
            return self.messages["build_not_full_group"]
        if p.is_mortgaged(prop["id"]) or any(
            p.is_mortgaged(f["id"]) for f in self._group_fields(prop.get("country"))
        ):
            return self.messages["build_group_mortgaged"]
        if self._building(prop["id"]).get("hotel"):
            return self.messages["build_already_hotel"]
        self._reset_build_round(player_idx)
        if self.builds_this_round >= MAX_BUILDS_PER_ROUND:
            return self.messages["build_max_per_round"]
        if prop["id"] in self.built_props_this_round:
            return self.messages["build_max_per_round"]
        return None

    def handle_build(
        self, player_idx: int, prop_id: int, mode: str = "house"
    ) -> list[str]:
        if player_idx != self.current_player_idx:
            return [self.messages["not_your_turn"]]
        p = self.players[player_idx]
        prop = self._find_property(p, prop_id)
        if not prop:
            return [self.messages["property_not_owned"]]
        err = self._check_build(p, prop, player_idx)
        if err:
            return [err]
        country = prop.get("country")
        levels = [self._level(f["id"]) for f in self._group_fields(country)]
        building = self._building(prop_id)
        cost = prop.get("house_cost", 0)
        field_name = self.field_name(prop)

        if mode == "hotel":
            if building.get("hotel"):
                return [self.messages["build_already_hotel"]]
            if building.get("houses", 0) < MAX_HOUSES_PER_CITY:
                return [self.messages["build_max_houses"]]
            if self._level(prop_id) != min(levels):
                return [self.messages["build_not_proportional"]]
            if self.bank_hotels <= 0:
                return [self.messages["build_no_hotels_left"]]
            if p.money < cost:
                return [self.messages["cannot_afford_building"]]
            p.pay(cost)
            self.bank_houses += MAX_HOUSES_PER_CITY
            self.bank_hotels -= 1
            building["houses"] = 0
            building["hotel"] = True
            self.builds_this_round += 1
            self.built_props_this_round.add(prop_id)
            return [
                self.messages["hotel_built"].format(
                    name=p.name, field_name=field_name, cost=cost
                )
            ]

        # house
        if building.get("hotel"):
            return [self.messages["build_already_hotel"]]
        if building.get("houses", 0) >= MAX_HOUSES_PER_CITY:
            return [self.messages["build_max_houses"]]
        if self._level(prop_id) != min(levels):
            return [self.messages["build_not_proportional"]]
        if self.bank_houses <= 0:
            return [self.messages["build_no_houses_left"]]
        if p.money < cost:
            return [self.messages["cannot_afford_building"]]
        p.pay(cost)
        self.bank_houses -= 1
        building["houses"] = building.get("houses", 0) + 1
        self.builds_this_round += 1
        self.built_props_this_round.add(prop_id)
        return [
            self.messages["house_built"].format(
                name=p.name, field_name=field_name, cost=cost
            )
        ]

    def handle_sell_building(self, player_idx: int, prop_id: int) -> list[str]:
        if not self._can_act_for_pending_payment(player_idx):
            return [self.messages["not_your_turn"]]
        p = self.players[player_idx]
        prop = self._find_property(p, prop_id)
        if not prop:
            return [self.messages["property_not_owned"]]
        if p.in_jail:
            return [self.messages["player_in_jail_blocked"]]
        building = self._building(prop_id)
        level = self._level(prop_id)
        if level == 0:
            return [self.messages["no_building_to_sell"]]
        levels = [self._level(f["id"]) for f in self._group_fields(prop.get("country"))]
        if level != max(levels):
            return [self.messages["sell_not_proportional"]]
        refund = prop.get("house_cost", 0) // 2
        field_name = self.field_name(prop)
        if building.get("hotel"):
            if self.bank_houses >= MAX_HOUSES_PER_CITY:
                self.bank_houses -= MAX_HOUSES_PER_CITY
                self.bank_hotels += 1
                building["hotel"] = False
                building["houses"] = MAX_HOUSES_PER_CITY
                p.receive(refund)
                return [
                    self.messages["hotel_downgraded"].format(
                        name=p.name, field_name=field_name, amount=refund
                    )
                ]
            # Bank cannot supply 4 houses for a downgrade: sell the hotel
            # (and its 4 house levels) outright so a player is never stuck.
            payout = refund * 5
            self.bank_hotels += 1
            building["hotel"] = False
            building["houses"] = 0
            p.receive(payout)
            return [
                self.messages["hotel_sold"].format(
                    name=p.name, field_name=field_name, amount=payout
                )
            ]
        building["houses"] -= 1
        self.bank_houses += 1
        p.receive(refund)
        return [
            self.messages["building_sold"].format(
                name=p.name, field_name=field_name, amount=refund
            )
        ]

    def _building_sale_value(self, p):
        total = 0
        for prop in p.properties:
            total += self._level(prop["id"]) * (prop.get("house_cost", 0) // 2)
        return total

    def _sell_all_buildings(self, p):
        """Sell every building of `p` to the bank at 1/2; return proceeds."""
        total = 0
        for prop in p.properties:
            level = self._level(prop["id"])
            refund = level * (prop.get("house_cost", 0) // 2)
            total += refund
            building = self._building(prop["id"])
            if building.get("hotel"):
                # 4 houses were already returned to bank at upgrade time.
                self.bank_hotels += 1
            else:
                self.bank_houses += building.get("houses", 0)
            building["houses"] = 0
            building["hotel"] = False
        return total

    def _queue_pending_payment(self, payment):
        """Set `payment` active, or queue it behind the active one."""
        if self.pending_payment is None:
            self.pending_payment = payment
        else:
            self.pending_payments.append(payment)

    def _promote_next_pending_payment(self):
        """Drop the active payment; promote the next queued one, if any."""
        self.pending_payment = None
        while self.pending_payments:
            nxt = self.pending_payments.pop(0)
            idx = nxt.get("player_idx", -1)
            if 0 <= idx < len(self.players) and not self.players[idx].bankrupt:
                self.pending_payment = nxt
                return

    def declare_bankruptcy(
        self, player_idx: int, creditor_idx=None, creditor_claims=None
    ) -> list[str]:
        """Liquidate `p`: buildings to bank at 1/2, then cash+properties
        to the creditor player, or to the bank (properties unowned).

        `creditor_claims` handles debts to multiple players (e.g. a deferred
        pay-each card): remaining cash is split proportionally to the amounts
        owed (rounding remainder goes to the first listed claim) and all
        properties go to the largest claimant (ties keep list order).
        """
        p = self.players[player_idx]
        proceeds = self._sell_all_buildings(p)
        if proceeds:
            p.receive(proceeds)
        cash = max(p.money, 0)
        mortgaged = set(p.mortgaged)
        props = list(p.properties)
        p.properties = []
        p.mortgaged = set()
        p.money = 0
        p.bankrupt = True
        p.in_jail = False
        if creditor_claims:
            claims = [
                (c["player_idx"], max(c.get("amount", 0), 0))
                for c in creditor_claims
                if 0 <= c["player_idx"] < len(self.players)
            ]
        elif creditor_idx is not None:
            claims = [(creditor_idx, 1)]
        else:
            claims = []
        if len(claims) == 1:
            creditor = self.players[claims[0][0]]
            creditor.receive(cash)
            creditor.properties.extend(props)
            creditor.mortgaged |= mortgaged
            msgs = [
                self.messages["bankrupt_to_player"].format(
                    name=p.name, creditor_name=creditor.name
                )
            ]
        elif claims:
            weights = [weight for _, weight in claims]
            total_weight = sum(weights)
            if total_weight <= 0:
                weights = [1 for _ in claims]
                total_weight = len(claims)
            shares = [cash * weight // total_weight for weight in weights]
            shares[0] += cash - sum(shares)
            for (cidx, _), share in zip(claims, shares):
                if share:
                    self.players[cidx].receive(share)
            primary_idx = max(claims, key=lambda claim: claim[1])[0]
            primary = self.players[primary_idx]
            primary.properties.extend(props)
            primary.mortgaged |= mortgaged
            creditor_names = ", ".join(self.players[cidx].name for cidx, _ in claims)
            msgs = [
                self.messages["bankrupt_to_players"].format(
                    name=p.name, creditor_names=creditor_names
                )
            ]
        else:
            msgs = [self.messages["bankrupt_to_bank"].format(name=p.name)]
        self.pending_payment = None
        # Queued debts of the bankrupt player are moot; others stay queued.
        self.pending_payments = [
            q for q in self.pending_payments if q.get("player_idx") != player_idx
        ]
        self.pending_rent_claim = None
        # Only the current roller owns the suspended-turn extra roll. An
        # off-turn debtor going bankrupt must not clear the collector's
        # doubles extra roll.
        if player_idx == self.current_player_idx:
            self.pending_extra_roll = 0
        survivors = self._active_players()
        if len(survivors) == 1:
            self.game_over = True
            self.winner = survivors[0].name
        if not self.game_over:
            self._promote_next_pending_payment()
        return msgs

    def propose_trade(self, proposer_idx, target_idx, property_name, price, action):
        """Action is 'buy' or 'sell' from proposer's perspective."""
        if not isinstance(price, int) or price <= 0:
            return [self.messages["invalid_price"]]
        if self.players[proposer_idx].in_jail:
            return [self.messages["player_in_jail_blocked"]]
        self.active_trade = {
            "proposer_idx": proposer_idx,
            "target_idx": target_idx,
            "property_name": property_name,
            "price": price,
            "action": action,
        }
        return [self.messages["trade_proposed"]]

    def respond_trade(self, responder_idx, response, new_price=None):
        if not self.active_trade:
            return [self.messages["no_active_trade"]]

        proposer_idx = self.active_trade["proposer_idx"]
        target_idx = self.active_trade["target_idx"]
        property_name = self.active_trade["property_name"]
        price = self.active_trade["price"]
        action = self.active_trade["action"]

        if responder_idx != target_idx:
            return [self.messages["waiting_for_other"]]

        proposer = self.players[proposer_idx]
        target = self.players[target_idx]

        if response == "reject":
            self.active_trade = None
            return [self.messages["trade_rejected"]]

        if response == "counter":
            if proposer.in_jail or target.in_jail:
                return [self.messages["player_in_jail_blocked"]]
            if not isinstance(new_price, int) or new_price <= 0:
                return [self.messages["invalid_price"]]
            self.active_trade = {
                "proposer_idx": target_idx,
                "target_idx": proposer_idx,
                "property_name": property_name,
                "price": new_price,
                "action": "sell" if action == "buy" else "buy",
            }
            return [self.messages["counter_sent"]]

        if response == "accept":
            # Determine buyer and seller based on action from proposer perspective
            if action == "buy":
                buyer, seller = proposer, target
            else:
                buyer, seller = target, proposer

            if not isinstance(price, int) or price <= 0:
                self.active_trade = None
                return [self.messages["invalid_price"]]

            if buyer.money < price:
                self.active_trade = None
                return [self.messages["not_enough_money"]]

            # Find property
            prop_found = None
            for p in seller.properties:
                if p["__name__"] == property_name or p.get("name") == property_name:
                    prop_found = p
                    break

            if not prop_found:
                self.active_trade = None
                return [self.messages["seller_does_not_own"]]

            if seller.is_mortgaged(prop_found["id"]):
                self.active_trade = None
                return [self.messages["cannot_trade_mortgaged"]]

            if seller.in_jail or buyer.in_jail:
                self.active_trade = None
                return [self.messages["player_in_jail_blocked"]]

            if self._level(prop_found["id"]) > 0:
                # Built terrain: buildings must be sold to the bank first.
                self.active_trade = None
                return [self.messages["property_built_no_trade"]]

            buyer.pay(price)
            seller.receive(price)

            # Recreate properties lists instead of .remove due to potential dict comparison issues
            seller.properties = [
                p
                for p in seller.properties
                if p.get("__name__") != property_name and p.get("name") != property_name
            ]
            buyer.properties.append(prop_found)

            self.active_trade = None
            return [
                self.messages["trade_success"].format(
                    buyer_name=buyer.name,
                    property_name=self.field_name(prop_found),
                    seller_name=seller.name,
                    price=price,
                )
            ]

        return [self.messages["unknown_response"]]

    def decide_purchase(self, accept: bool) -> list[str]:
        if not self.pending_purchase:
            return [self.messages["no_pending_purchase"]]
        p = self.players[self.pending_purchase["player_idx"]]
        pos = self.pending_purchase["field"]
        price = self.pending_purchase["price"]
        field_name = self.field_name(self.board.fields[pos])

        if not accept:
            # Start auction at half price
            self.active_auction = self._open_auction(
                pos, price, self.pending_purchase["player_idx"]
            )
            self.pending_purchase = None
            return [
                self.messages["declined_purchase"].format(
                    name=p.name, field_name=field_name
                ),
                self.messages["auction_opened"].format(
                    field_name=field_name, price=price // 2
                ),
            ]

        # Guard: funds may have changed since landing
        if p.money < price:
            self.pending_purchase["awaiting_mortgage"] = True
            return [
                self.messages["cannot_afford"].format(
                    name=p.name, field_name=field_name
                ),
            ]

        return self._complete_purchase(p, pos, price)

    @staticmethod
    def _unmortgage_cost(prop: dict) -> int:
        # mortgage * 1.1 rounded up, in integer math. Float (mortgage * 1.1)
        # is inexact (100 * 1.1 -> 110.00000000000001) and ceil() overcharges.
        return (prop["mortgage"] * 11 + 9) // 10

    def _open_auction(self, pos: int, price: int, player_idx: int):
        return {
            "field": pos,
            "starting_price": price // 2,
            "current_bid": 0,
            "current_bidder": None,
            "auction_turn": self._next_active_idx(player_idx),
            "pass_count": 0,
            "original_player": player_idx,
        }

    def _complete_purchase(self, p, pos: int, price: int) -> list[str]:
        field_name = self.field_name(self.board.fields[pos])
        p.pay(price)
        p.properties.append(self.board.fields[pos])
        self.pending_purchase = None
        return [
            self.messages["bought_property"].format(name=p.name, field_name=field_name)
        ]

    def _find_property(self, p, prop_id: int):
        for field in p.properties:
            if field["id"] == prop_id:
                return field
        return None

    def _can_act_for_pending_payment(self, player_idx: int) -> bool:
        return player_idx == self.current_player_idx or (
            self.pending_payment is not None
            and self.pending_payment.get("player_idx") == player_idx
        )

    def handle_mortgage(self, player_idx: int, prop_id: int) -> list[str]:
        if not self._can_act_for_pending_payment(player_idx):
            return [self.messages["not_your_turn"]]
        p = self.players[player_idx]
        prop = self._find_property(p, prop_id)
        if not prop:
            return [self.messages["property_not_owned"]]
        if p.in_jail:
            return [self.messages["player_in_jail_blocked"]]
        if prop["type"] == "city" and self._has_buildings_in_group(prop.get("country")):
            return [self.messages["property_built_no_mortgage"]]
        if p.is_mortgaged(prop_id):
            return [self.messages["property_already_mortgaged"]]
        p.receive(prop["mortgage"])
        p.mortgage_property(prop_id)
        return [
            self.messages["mortgaged"].format(
                name=p.name, field_name=self.field_name(prop), amount=prop["mortgage"]
            )
        ]

    def handle_unmortgage(self, player_idx: int, prop_id: int) -> list[str]:
        if player_idx != self.current_player_idx:
            return [self.messages["not_your_turn"]]
        p = self.players[player_idx]
        prop = self._find_property(p, prop_id)
        if not prop:
            return [self.messages["property_not_owned"]]
        if p.in_jail:
            return [self.messages["player_in_jail_blocked"]]
        if not p.is_mortgaged(prop_id):
            return [self.messages["property_not_mortgaged"]]
        cost = self._unmortgage_cost(prop)
        if p.money < cost:
            return [self.messages["cannot_unmortgage"]]
        p.pay(cost)
        p.unmortgage_property(prop_id)
        return [
            self.messages["unmortgaged"].format(
                name=p.name, field_name=self.field_name(prop), amount=cost
            )
        ]

    def try_buy_after_mortgage(self) -> list[str]:
        if not self.pending_purchase or not self.pending_purchase.get(
            "awaiting_mortgage"
        ):
            return []
        p = self.players[self.pending_purchase["player_idx"]]
        pos = self.pending_purchase["field"]
        price = self.pending_purchase["price"]
        if p.money < price:
            field_name = self.field_name(self.board.fields[pos])
            return [
                self.messages["cannot_afford"].format(
                    name=p.name, field_name=field_name
                )
            ]
        return self._complete_purchase(p, pos, price)

    def start_auction_from_pending(self) -> list[str]:
        if not self.pending_purchase or not self.pending_purchase.get(
            "awaiting_mortgage"
        ):
            return []
        p = self.players[self.pending_purchase["player_idx"]]
        pos = self.pending_purchase["field"]
        price = self.pending_purchase["price"]
        field_name = self.field_name(self.board.fields[pos])
        self.active_auction = self._open_auction(
            pos, price, self.pending_purchase["player_idx"]
        )
        self.pending_purchase = None
        return [
            self.messages["declined_purchase"].format(
                name=p.name, field_name=field_name
            ),
            self.messages["auction_opened"].format(
                field_name=field_name, price=price // 2
            ),
        ]

    def charge_player(
        self,
        player,
        amount,
        reason="card",
        recipient_idx=None,
        recipients=None,
        off_turn=False,
    ):
        """Charge `player`. If cash is short, defer via pending_payment so the
        debt can be covered by mortgaging/selling before bankruptcy."""
        if amount <= 0:
            return
        bonus = self._bonus_available if player is self._bonus_player else 0
        if player.money + bonus >= amount:
            player.pay(amount)
            if recipients:
                for r in recipients:
                    self.players[r["player_idx"]].receive(r["amount"])
            elif recipient_idx is not None:
                self.players[recipient_idx].receive(amount)
            return
        payment = {
            "player_idx": self.players.index(player),
            "amount": amount,
            "recipient_idx": recipient_idx,
            "reason": reason,
        }
        if recipients:
            payment["recipients"] = recipients
        if off_turn:
            payment["off_turn"] = True
        self._queue_pending_payment(payment)

    def resolve_pending_payment(self) -> list[str]:
        if not self.pending_payment:
            return []
        if self.pending_payment[
            "player_idx"
        ] != self.current_player_idx and not self.pending_payment.get("off_turn"):
            return [self.messages["not_your_turn"]]
        p = self.players[self.pending_payment["player_idx"]]
        amount = self.pending_payment["amount"]
        recipient_idx = self.pending_payment["recipient_idx"]
        recipients = self.pending_payment.get("recipients")
        reason = self.pending_payment["reason"]
        reason_label = self.messages.get(f"reason_{reason}", reason)
        if p.money < amount:
            # Raisable cash: building sale value (1/2 to bank) plus mortgage
            # values. A jailed player cannot liquidate property, so only
            # cash counts toward affordability.
            raiseable = (
                0
                if p.in_jail
                else self._building_sale_value(p)
                + sum(
                    prop["mortgage"]
                    for prop in p.properties
                    if not p.is_mortgaged(prop["id"])
                )
            )
            if p.money + raiseable < amount:
                # Nothing left: bankruptcy liquidation (official rules).
                # Buildings sold to bank at 1/2, then cash + properties to
                # creditor(s), or everything to the bank. Game ends only when
                # one player remains (declare_bankruptcy sets that).
                if recipients:
                    msgs = self.declare_bankruptcy(
                        self.pending_payment["player_idx"],
                        creditor_claims=recipients,
                    )
                else:
                    msgs = self.declare_bankruptcy(
                        self.pending_payment["player_idx"], recipient_idx
                    )
                return msgs + [
                    self.messages["payment_bankrupt"].format(
                        name=p.name, amount=amount, reason=reason_label
                    )
                ]
            return [
                self.messages["still_cannot_afford"].format(
                    name=p.name, amount=amount, reason=reason_label
                )
            ]
        p.pay(amount)
        if recipients:
            for r in recipients:
                self.players[r["player_idx"]].receive(r["amount"])
        elif recipient_idx is not None:
            self.players[recipient_idx].receive(amount)
        self._promote_next_pending_payment()
        return []

    def place_bid(self, player_idx: int, amount: int) -> list[str]:
        if not self.active_auction:
            return [self.messages["no_active_trade"]]

        if player_idx != self.active_auction["auction_turn"]:
            return [self.messages["not_your_auction_turn"]]

        if self.active_auction["current_bidder"] is None:
            if amount < self.active_auction["starting_price"]:
                return [self.messages["bid_too_low"]]
        elif amount <= self.active_auction["current_bid"]:
            return [self.messages["bid_too_low"]]

        p = self.players[player_idx]
        if p.in_jail:
            return [self.messages["player_in_jail_blocked"]]
        if p.money < amount:
            return [self.messages["cannot_afford_bid"]]

        self.active_auction["current_bid"] = amount
        self.active_auction["current_bidder"] = player_idx
        self.active_auction["pass_count"] = 0
        self.active_auction["auction_turn"] = self._next_active_idx(player_idx)

        field_name = self.field_name(self.board.fields[self.active_auction["field"]])
        return [
            self.messages["auction_bid"].format(
                name=p.name, amount=amount, field_name=field_name
            )
        ]

    def pass_bid(self, player_idx: int) -> list[str]:
        if not self.active_auction:
            return [self.messages["no_active_trade"]]

        if player_idx != self.active_auction["auction_turn"]:
            return [self.messages["not_your_auction_turn"]]

        self.active_auction["pass_count"] += 1
        self.active_auction["auction_turn"] = self._next_active_idx(player_idx)

        p = self.players[player_idx]
        field_name = self.field_name(self.board.fields[self.active_auction["field"]])

        # Check if auction ends (all active players but one passed)
        active_count = len(self._active_players())
        if self.active_auction["pass_count"] >= max(active_count - 1, 1):
            if self.active_auction["current_bidder"] is not None:
                winner = self.players[self.active_auction["current_bidder"]]
                amount = self.active_auction["current_bid"]
                winner.pay(amount)
                winner.properties.append(
                    self.board.fields[self.active_auction["field"]]
                )
                self.active_auction = None
                return [
                    self.messages["auction_pass"].format(name=p.name),
                    self.messages["auction_won"].format(
                        name=winner.name, field_name=field_name, amount=amount
                    ),
                ]
            else:
                self.active_auction = None
                return [
                    self.messages["auction_pass"].format(name=p.name),
                    self.messages["auction_no_bids"].format(field_name=field_name),
                ]

        return [self.messages["auction_pass"].format(name=p.name)]

    def get_state(self):
        winner = self.winner
        if self.game_over and winner is None:
            # Richest wins; ties resolved by alphabetically-first name
            alive = self._active_players() or self.players
            winner = min(alive, key=lambda p: (-self.net_worth(p), p.name)).name
        return {
            "players": [
                {
                    "name": p.name,
                    "position": p.position,
                    "money": p.money,
                    "banknotes": player.banknotes_view(p),
                    "net_worth": self.net_worth(p),
                    "bankrupt": p.bankrupt,
                    "get_out_of_jail_free": p.get_out_of_jail_free,
                    "properties": [
                        {
                            "id": prop["id"],
                            "name": prop["__name__"],
                            "display_name": self.field_name(prop),
                            "type": prop["type"],
                            "country": prop.get("country"),
                            "mortgaged": p.is_mortgaged(prop["id"]),
                            "mortgage_value": prop.get("mortgage", 0),
                            "price": prop.get("price", 0),
                            "house_cost": prop.get("house_cost", 0),
                            "houses": self.buildings.get(prop["id"], {}).get(
                                "houses", 0
                            ),
                            "hotel": bool(
                                self.buildings.get(prop["id"], {}).get("hotel")
                            ),
                        }
                        for prop in p.properties
                    ],
                    "in_jail": p.in_jail,
                }
                for p in self.players
            ],
            "board": [
                {
                    "id": f["id"],
                    "name": f["__name__"],
                    "display_name": self.field_name(f),
                    "type": f["type"],
                    "country": f.get("country"),
                    "country_name": country_display_name(f.get("country"), self.lang),
                }
                for f in self.board.fields
            ],
            "game_over": self.game_over,
            "lang": self.lang,
            "winner": winner,
            "banker_idx": self.banker_idx,
            "banker_is_player": self.banker_is_player,
            "bank_houses": self.bank_houses,
            "bank_hotels": self.bank_hotels,
            "active_trade": self.active_trade,
            "pending_purchase": self.pending_purchase,
            "pending_payment": self.pending_payment,
            "pending_payments": self.pending_payments,
            "pending_rent_claim": self.pending_rent_claim,
            "active_auction": self.active_auction,
            "current_player_idx": self.current_player_idx,
            "build_round_owner_idx": self.build_round_owner_idx,
            "builds_this_round": self.builds_this_round,
            "built_props_this_round": sorted(self.built_props_this_round),
        }

    def save(self) -> dict:
        return {
            "version": SAVE_VERSION,
            # Persisted language only: a read request's ContextVar override
            # must never leak into the save file.
            "lang": self._lang,
            "players": [
                {
                    "name": p.name,
                    "position": p.position,
                    "money": p.money,
                    "in_jail": p.in_jail,
                    "jail_turns": p.jail_turns,
                    "bankrupt": p.bankrupt,
                    "get_out_of_jail_free": p.get_out_of_jail_free,
                    "banknotes": {str(k): v for k, v in p.banknotes.items()},
                    "property_ids": [prop["id"] for prop in p.properties],
                    "mortgaged_ids": sorted(p.mortgaged),
                }
                for p in self.players
            ],
            "buildings": {str(k): dict(v) for k, v in self.buildings.items()},
            "bank_houses": self.bank_houses,
            "bank_hotels": self.bank_hotels,
            "banker_idx": self.banker_idx,
            "banker_is_player": self.banker_is_player,
            "pending_rent_claim": self.pending_rent_claim or None,
            "deck_red": [card.text for card in self.red_deck.deck],
            "deck_blue": [card.text for card in self.blue_deck.deck],
            "active_trade": self.active_trade or None,
            "pending_purchase": self.pending_purchase or None,
            "pending_payment": self.pending_payment or None,
            "pending_payments": list(self.pending_payments),
            "pending_extra_roll": self.pending_extra_roll,
            "active_auction": self.active_auction or None,
            "current_player_idx": self.current_player_idx,
            "build_round_owner_idx": self.build_round_owner_idx,
            "builds_this_round": self.builds_this_round,
            "built_props_this_round": sorted(self.built_props_this_round),
            "game_over": bool(self.game_over),
            "winner": self.winner,
        }

    def restore(self, data: dict) -> None:
        if data.get("version") != SAVE_VERSION:
            raise ValueError("Unsupported save version")

        field_by_id = {f["id"]: f for f in self.board.fields}
        for saved, live in zip(data.get("players", []), self.players):
            live.name = saved.get("name", live.name)
            live.position = saved.get("position", 0)
            live.money = saved.get("money", 0)
            live.in_jail = saved.get("in_jail", False)
            live.jail_turns = saved.get("jail_turns", 0)
            live.bankrupt = saved.get("bankrupt", False)
            live.get_out_of_jail_free = saved.get("get_out_of_jail_free", 0)
            saved_notes = saved.get("banknotes")
            if isinstance(saved_notes, dict) and saved_notes:
                live.banknotes = {int(k): int(v) for k, v in saved_notes.items()}
            live.properties = [
                field_by_id[fid]
                for fid in saved.get("property_ids", [])
                if fid in field_by_id
            ]
            live.mortgaged = set(saved.get("mortgaged_ids", []))

        saved_red = data.get("deck_red", [])
        red = cards.get_default_red_deck()
        red_by_text = {c.text: c for c in red.cards}
        red.deck = [red_by_text[t] for t in saved_red if t in red_by_text]
        self.red_deck = red

        saved_blue = data.get("deck_blue", [])
        blue = cards.get_default_blue_deck()
        blue_by_text = {c.text: c for c in blue.cards}
        blue.deck = [blue_by_text[t] for t in saved_blue if t in blue_by_text]
        self.blue_deck = blue

        # pending_payment is intentionally restored: the debtor must finish
        # the payment after a restart. Purchase/auction/trade state is not,
        # so a half-finished interaction is simply dropped (and with it any
        # owed doubles extra roll, which only makes sense for a live turn).
        self.buildings = {
            int(k): dict(v) for k, v in (data.get("buildings") or {}).items()
        }
        self.bank_houses = data.get("bank_houses", BANK_HOUSES)
        self.bank_hotels = data.get("bank_hotels", BANK_HOTELS)
        self.banker_idx = data.get("banker_idx", 0)
        self.banker_is_player = data.get("banker_is_player", True)
        self.pending_rent_claim = data.get("pending_rent_claim") or None
        self.build_round_owner_idx = data.get("build_round_owner_idx")
        self.builds_this_round = data.get("builds_this_round", 0)
        self.built_props_this_round = set(data.get("built_props_this_round", []))
        self.active_trade = None
        self.pending_purchase = None
        self.pending_payment = data.get("pending_payment") or None
        queued = data.get("pending_payments") or []
        self.pending_payments = [q for q in queued if isinstance(q, dict)]
        self.pending_extra_roll = (
            data.get("pending_extra_roll", 0)
            if (
                self.pending_payment or self.pending_payments or self.pending_rent_claim
            )
            else 0
        )
        self.active_auction = None
        self.current_player_idx = data.get("current_player_idx", 0)
        self.lang = normalize_lang(data.get("lang", DEFAULT_LANG))
        self.game_over = data.get("game_over", False)
        self.winner = data.get("winner")

    def run_cli(self):
        print("Starting ErloBiznes CLI!")
        turn_count = 0
        while not self.game_over and turn_count < 50:
            for p in self.players:
                messages = self.play_turn(p)
                for msg in messages:
                    print(msg)

                if p.money < 0:
                    print(f"{p.name} is bankrupt! Game over.")
                    self.game_over = True
                    break

            if self.game_over:
                break

            turn_count += 1
            input("\nPress Enter for next round...")


def main():
    my_game = ErloGame()
    my_game.run_cli()


if __name__ == "__main__":
    main()
