from . import player, cards
from .board import Board
from .dice import Dice
from .lang_pl import MESSAGES

SAVE_VERSION = 1


class ErloGame:
    def __init__(self):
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
        # Consecutive doubles carried across a paused turn (see play_turn).
        self.pending_extra_roll = 0
        self.active_auction = None
        self.current_player_idx = 0
        self.last_roll = None
        self.last_moves = []

    def login_players(self):
        # TODO: implement proper player login
        self.players = [player.Player("Jo"), player.Player("Zed")]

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

    def play_turn(self, p):
        results = []
        self.last_moves = []
        results.append(MESSAGES["turn_start"].format(name=p.name))

        if p.in_jail:
            escaped, msg = p.attempt_jail_escape()
            results.append(msg)
            if not escaped:
                return results
            results.append(MESSAGES["jail_free"].format(name=p.name))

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
                results.append(
                    MESSAGES["rolled_doubles_jail"].format(
                        name=p.name, rolls=rolls_desc
                    )
                )
                self._send_to_jail(p)
                return results

            start = p.position
            cross, new_pos = p.walk(steps, len(self.board.fields))
            self.last_moves.append(
                {"roll": dict(self.last_roll), "start": start, "end": new_pos}
            )
            results.append(
                MESSAGES["rolled_info"].format(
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
                    MESSAGES["passed_start"].format(name=p.name, reward=bonus)
                )
                p.receive(bonus)

            # Jail (field or card) always ends the turn
            if p.in_jail:
                return results

            # A purchase, payment or auction pauses the turn. Doubles still
            # owe an extra roll, so carry the streak across the pause.
            if (
                self.pending_purchase is not None
                or self.pending_payment is not None
                or self.active_auction is not None
            ):
                if is_double:
                    self.pending_extra_roll = doubles
                return results

            if not is_double:
                return results
            results.append(MESSAGES["extra_roll"].format(name=p.name))

    def _resolve_field(self, p, pos, steps, bonus=0):
        results = []
        field = self.board.fields[pos]
        # Funds available once the pass-Start bonus is paid. The bonus is
        # awarded after this call (see play_turn), so include it here.
        cash = p.money + bonus
        results.append(
            MESSAGES["landed_on"].format(
                field_name=field["__name__"], field_type=field["type"]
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
                    if owner.is_mortgaged(field["id"]):
                        results.append(MESSAGES["property_mortgaged_no_rent"])
                    elif field["type"] == "city":
                        # Basic rent (index 0)
                        rent = field.get("rent", [10])[0]
                        # Eurobiznes: double rent if owner has all cities of that country
                        if self._is_group_complete(owner, field.get("country")):
                            rent *= 2
                            results.append(MESSAGES["country_bonus"].format(rent=rent))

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
                            MESSAGES["utility_rent"].format(
                                steps=steps, mult=mult, rent=rent
                            )
                        )

                    if rent > 0:
                        if cash < rent:
                            self.pending_payment = {
                                "player_idx": self.players.index(p),
                                "amount": rent,
                                "recipient_idx": self.players.index(owner),
                                "reason": "rent",
                            }
                            results.append(
                                MESSAGES["cannot_afford_rent"].format(
                                    name=p.name, rent=rent, owner_name=owner.name
                                )
                            )
                        else:
                            results.append(
                                MESSAGES["paying_rent"].format(
                                    owner_name=owner.name, rent=rent
                                )
                            )
                            p.pay(rent)
                            owner.receive(rent)
                else:
                    results.append(MESSAGES["own_property"])
            else:
                price = field.get("price", 0)
                results.append(MESSAGES["unowned_price"].format(price=price))
                self.pending_purchase = {
                    "player_idx": self.players.index(p),
                    "field": pos,
                    "price": price,
                    "awaiting_mortgage": cash < price,
                }

        elif field["type"] == "tax":
            cost = field.get("cost", 200)
            if cash < cost:
                self.pending_payment = {
                    "player_idx": self.players.index(p),
                    "amount": cost,
                    "recipient_idx": None,
                    "reason": "tax",
                }
                results.append(
                    MESSAGES["cannot_afford_tax"].format(
                        name=p.name, field_name=field["__name__"], cost=cost
                    )
                )
            else:
                results.append(
                    MESSAGES["tax_paid"].format(field_name=field["__name__"], cost=cost)
                )
                p.pay(cost)

        elif field["type"] == "chance":
            if field.get("color") == "red":
                msg = self.red_deck.draw(self, p)
            else:
                msg = self.blue_deck.draw(self, p)
            results.append(msg)

        elif field["type"] == "go_to_jail":
            results.append(MESSAGES["go_to_jail"].format(name=p.name))
            self._send_to_jail(p)

        return results

    def propose_trade(self, proposer_idx, target_idx, property_name, price, action):
        """Action is 'buy' or 'sell' from proposer's perspective."""
        if not isinstance(price, int) or price <= 0:
            return [MESSAGES["invalid_price"]]
        self.active_trade = {
            "proposer_idx": proposer_idx,
            "target_idx": target_idx,
            "property_name": property_name,
            "price": price,
            "action": action,
        }
        return [MESSAGES["trade_proposed"]]

    def respond_trade(self, responder_idx, response, new_price=None):
        if not self.active_trade:
            return [MESSAGES["no_active_trade"]]

        proposer_idx = self.active_trade["proposer_idx"]
        target_idx = self.active_trade["target_idx"]
        property_name = self.active_trade["property_name"]
        price = self.active_trade["price"]
        action = self.active_trade["action"]

        if responder_idx != target_idx:
            return [MESSAGES["waiting_for_other"]]

        proposer = self.players[proposer_idx]
        target = self.players[target_idx]

        if response == "reject":
            self.active_trade = None
            return [MESSAGES["trade_rejected"]]

        if response == "counter":
            if not isinstance(new_price, int) or new_price <= 0:
                return [MESSAGES["invalid_price"]]
            self.active_trade = {
                "proposer_idx": target_idx,
                "target_idx": proposer_idx,
                "property_name": property_name,
                "price": new_price,
                "action": "sell" if action == "buy" else "buy",
            }
            return [MESSAGES["counter_sent"]]

        if response == "accept":
            # Determine buyer and seller based on action from proposer perspective
            if action == "buy":
                buyer, seller = proposer, target
            else:
                buyer, seller = target, proposer

            if not isinstance(price, int) or price <= 0:
                self.active_trade = None
                return [MESSAGES["invalid_price"]]

            if buyer.money < price:
                self.active_trade = None
                return [MESSAGES["not_enough_money"]]

            # Find property
            prop_found = None
            for p in seller.properties:
                if p["__name__"] == property_name or p.get("name") == property_name:
                    prop_found = p
                    break

            if not prop_found:
                self.active_trade = None
                return [MESSAGES["seller_does_not_own"]]

            if seller.is_mortgaged(prop_found["id"]):
                self.active_trade = None
                return [MESSAGES["cannot_trade_mortgaged"]]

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
                MESSAGES["trade_success"].format(
                    buyer_name=buyer.name,
                    property_name=property_name,
                    seller_name=seller.name,
                    price=price,
                )
            ]

        return [MESSAGES["unknown_response"]]

    def decide_purchase(self, accept: bool) -> list[str]:
        if not self.pending_purchase:
            return [MESSAGES["no_pending_purchase"]]
        p = self.players[self.pending_purchase["player_idx"]]
        pos = self.pending_purchase["field"]
        price = self.pending_purchase["price"]
        field_name = self.board.fields[pos]["__name__"]

        if not accept:
            # Start auction at half price
            self.active_auction = self._open_auction(
                pos, price, self.pending_purchase["player_idx"]
            )
            self.pending_purchase = None
            return [
                MESSAGES["declined_purchase"].format(
                    name=p.name, field_name=field_name
                ),
                MESSAGES["auction_opened"].format(
                    field_name=field_name, price=price // 2
                ),
            ]

        # Guard: funds may have changed since landing
        if p.money < price:
            self.pending_purchase["awaiting_mortgage"] = True
            return [
                MESSAGES["cannot_afford"].format(name=p.name, field_name=field_name),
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
            "auction_turn": (player_idx + 1) % len(self.players),
            "pass_count": 0,
            "original_player": player_idx,
        }

    def _complete_purchase(self, p, pos: int, price: int) -> list[str]:
        field_name = self.board.fields[pos]["__name__"]
        p.pay(price)
        p.properties.append(self.board.fields[pos])
        self.pending_purchase = None
        return [MESSAGES["bought_property"].format(name=p.name, field_name=field_name)]

    def _find_property(self, p, prop_id: int):
        for field in p.properties:
            if field["id"] == prop_id:
                return field
        return None

    def handle_mortgage(self, player_idx: int, prop_id: int) -> list[str]:
        if player_idx != self.current_player_idx:
            return [MESSAGES["not_your_turn"]]
        p = self.players[player_idx]
        prop = self._find_property(p, prop_id)
        if not prop:
            return [MESSAGES["property_not_owned"]]
        if p.is_mortgaged(prop_id):
            return [MESSAGES["property_already_mortgaged"]]
        p.receive(prop["mortgage"])
        p.mortgage_property(prop_id)
        return [
            MESSAGES["mortgaged"].format(
                name=p.name, field_name=prop["__name__"], amount=prop["mortgage"]
            )
        ]

    def handle_unmortgage(self, player_idx: int, prop_id: int) -> list[str]:
        if player_idx != self.current_player_idx:
            return [MESSAGES["not_your_turn"]]
        p = self.players[player_idx]
        prop = self._find_property(p, prop_id)
        if not prop:
            return [MESSAGES["property_not_owned"]]
        if not p.is_mortgaged(prop_id):
            return [MESSAGES["property_not_mortgaged"]]
        cost = self._unmortgage_cost(prop)
        if p.money < cost:
            return [MESSAGES["cannot_unmortgage"]]
        p.pay(cost)
        p.unmortgage_property(prop_id)
        return [
            MESSAGES["unmortgaged"].format(
                name=p.name, field_name=prop["__name__"], amount=cost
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
            field_name = self.board.fields[pos]["__name__"]
            return [
                MESSAGES["cannot_afford"].format(name=p.name, field_name=field_name)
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
        field_name = self.board.fields[pos]["__name__"]
        self.active_auction = self._open_auction(
            pos, price, self.pending_purchase["player_idx"]
        )
        self.pending_purchase = None
        return [
            MESSAGES["declined_purchase"].format(name=p.name, field_name=field_name),
            MESSAGES["auction_opened"].format(field_name=field_name, price=price // 2),
        ]

    def resolve_pending_payment(self) -> list[str]:
        if not self.pending_payment:
            return []
        if self.pending_payment["player_idx"] != self.current_player_idx:
            return [MESSAGES["not_your_turn"]]
        p = self.players[self.pending_payment["player_idx"]]
        amount = self.pending_payment["amount"]
        recipient_idx = self.pending_payment["recipient_idx"]
        reason = self.pending_payment["reason"]
        reason_label = MESSAGES.get(f"reason_{reason}", reason)
        if p.money < amount:
            # Intended rule: only mortgage values count as raisable cash.
            # Selling/trading a property for cash is a separate mechanic and
            # is not considered here — a player with one cheap property can
            # still go bankrupt on a large tax.
            raiseable = sum(
                prop["mortgage"]
                for prop in p.properties
                if not p.is_mortgaged(prop["id"])
            )
            if p.money + raiseable < amount:
                # Nothing left to mortgage: no way out of this payment.
                # Without this the player is stuck forever, because /roll is
                # blocked while pending_payment is set.
                #
                # Trade whatever cash is left to the creditor, then zero the
                # debtor. Zeroing matters: get_state() declares the richest
                # player the winner, so a debtor left holding cash could be
                # declared winner of their own bankruptcy.
                remaining = max(p.money, 0)
                self.pending_payment = None
                self.pending_extra_roll = 0
                self.game_over = True
                if remaining and recipient_idx is not None:
                    self.players[recipient_idx].receive(remaining)
                p.money = 0
                # Pin the winner now. get_state() otherwise picks the
                # richest player, and the debtor (just zeroed, not negative)
                # would beat creditors who are themselves in the red.
                others = [o for o in self.players if o is not p]
                if others:
                    # Same key+direction as get_state()'s fallback: min on
                    # (-money, name) = richest, ties to alphabetically-first.
                    # (max here would pick the poorest.)
                    self.winner = min(others, key=lambda o: (-o.money, o.name)).name
                return [
                    MESSAGES["payment_bankrupt"].format(
                        name=p.name, amount=amount, reason=reason_label
                    )
                ]
            return [
                MESSAGES["still_cannot_afford"].format(
                    name=p.name, amount=amount, reason=reason_label
                )
            ]
        p.pay(amount)
        if recipient_idx is not None:
            self.players[recipient_idx].receive(amount)
        self.pending_payment = None
        return []

    def place_bid(self, player_idx: int, amount: int) -> list[str]:
        if not self.active_auction:
            return [MESSAGES["no_active_trade"]]

        if player_idx != self.active_auction["auction_turn"]:
            return [MESSAGES["not_your_auction_turn"]]

        if self.active_auction["current_bidder"] is None:
            if amount < self.active_auction["starting_price"]:
                return [MESSAGES["bid_too_low"]]
        elif amount <= self.active_auction["current_bid"]:
            return [MESSAGES["bid_too_low"]]

        p = self.players[player_idx]
        if p.money < amount:
            return [MESSAGES["cannot_afford_bid"]]

        self.active_auction["current_bid"] = amount
        self.active_auction["current_bidder"] = player_idx
        self.active_auction["pass_count"] = 0
        self.active_auction["auction_turn"] = (player_idx + 1) % len(self.players)

        field_name = self.board.fields[self.active_auction["field"]]["__name__"]
        return [
            MESSAGES["auction_bid"].format(
                name=p.name, amount=amount, field_name=field_name
            )
        ]

    def pass_bid(self, player_idx: int) -> list[str]:
        if not self.active_auction:
            return [MESSAGES["no_active_trade"]]

        if player_idx != self.active_auction["auction_turn"]:
            return [MESSAGES["not_your_auction_turn"]]

        self.active_auction["pass_count"] += 1
        self.active_auction["auction_turn"] = (player_idx + 1) % len(self.players)

        p = self.players[player_idx]
        field_name = self.board.fields[self.active_auction["field"]]["__name__"]

        # Check if auction ends (all but one passed)
        if self.active_auction["pass_count"] >= len(self.players) - 1:
            if self.active_auction["current_bidder"] is not None:
                winner = self.players[self.active_auction["current_bidder"]]
                amount = self.active_auction["current_bid"]
                winner.pay(amount)
                winner.properties.append(
                    self.board.fields[self.active_auction["field"]]
                )
                self.active_auction = None
                return [
                    MESSAGES["auction_pass"].format(name=p.name),
                    MESSAGES["auction_won"].format(
                        name=winner.name, field_name=field_name, amount=amount
                    ),
                ]
            else:
                self.active_auction = None
                return [
                    MESSAGES["auction_pass"].format(name=p.name),
                    MESSAGES["auction_no_bids"].format(field_name=field_name),
                ]

        return [MESSAGES["auction_pass"].format(name=p.name)]

    def get_state(self):
        winner = self.winner
        if self.game_over and winner is None:
            # Richest wins; ties resolved by alphabetically-first name
            winner = min(self.players, key=lambda p: (-p.money, p.name)).name
        return {
            "players": [
                {
                    "name": p.name,
                    "position": p.position,
                    "money": p.money,
                    "properties": [
                        {
                            "id": prop["id"],
                            "name": prop["__name__"],
                            "type": prop["type"],
                            "country": prop.get("country"),
                            "mortgaged": p.is_mortgaged(prop["id"]),
                            "mortgage_value": prop.get("mortgage", 0),
                        }
                        for prop in p.properties
                    ],
                    "in_jail": p.in_jail,
                }
                for p in self.players
            ],
            "board": [
                {
                    "name": f["__name__"],
                    "type": f["type"],
                    "country": f.get("country"),
                }
                for f in self.board.fields
            ],
            "game_over": self.game_over,
            "winner": winner,
            "active_trade": self.active_trade,
            "pending_purchase": self.pending_purchase,
            "pending_payment": self.pending_payment,
            "active_auction": self.active_auction,
            "current_player_idx": self.current_player_idx,
        }

    def save(self) -> dict:
        return {
            "version": SAVE_VERSION,
            "players": [
                {
                    "name": p.name,
                    "position": p.position,
                    "money": p.money,
                    "in_jail": p.in_jail,
                    "jail_turns": p.jail_turns,
                    "property_ids": [prop["id"] for prop in p.properties],
                    "mortgaged_ids": sorted(p.mortgaged),
                }
                for p in self.players
            ],
            "deck_red": [card.text for card in self.red_deck.deck],
            "deck_blue": [card.text for card in self.blue_deck.deck],
            "active_trade": self.active_trade or None,
            "pending_purchase": self.pending_purchase or None,
            "pending_payment": self.pending_payment or None,
            "pending_extra_roll": self.pending_extra_roll,
            "active_auction": self.active_auction or None,
            "current_player_idx": self.current_player_idx,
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
        self.active_trade = None
        self.pending_purchase = None
        self.pending_payment = data.get("pending_payment") or None
        self.pending_extra_roll = (
            data.get("pending_extra_roll", 0) if self.pending_payment else 0
        )
        self.active_auction = None
        self.current_player_idx = data.get("current_player_idx", 0)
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
