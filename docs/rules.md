# Implemented rules

Scope: which Eurobiznes rules the engine implements, and where. Official
rules reference (Polish, original source): [`eurobiznes_rules.md`](eurobiznes_rules.md).

## Turn flow

`ErloGame.play_turn` (`src/erlobiznes/game.py`):

1. Player in jail → escape attempt first (see [Jail](#jail)). On failure the
   turn ends; on release the roll happens normally.
2. Roll two dice, move forward, resolve the landing field.
3. Doubles grant an extra roll immediately after resolving. **Second
   consecutive double → jail** (no move for that roll).
4. Landing on jail (field or chance card) always ends the turn.
5. Passing or landing on Start pays 400 per crossing (not when going to
   jail).

## Fields

| type | effect |
|------|--------|
| `city` | buy at `price`, or pay rent by development level `rent[0..5]` (5 = hotel); **×2 only if unimproved and owner holds every city of that country** |
| `railway` | rent by owner's railway count: `[50, 100, 200, 400]` |
| `utility` | rent = dice sum × multiplier: 8× (one utility) / 20× (both) |
| `tax` | pay fixed cost |
| `chance` | draw red/blue card, apply effect; movement cards resolve the destination field (rent, purchase, tax, chained chance) |
| `go_to_jail` | go to jail (position 10) |
| `start` / `parking` | no-op |

## Jail

- Entering: `go_to_jail` field, "Go to Jail" chance card, **second
  consecutive double**. Position set to 10, escape counter reset.
- Escape: skip-based — two skipped turns (`1/2`, `2/2`), released on the
  third turn, then rolls normally. Matches "czekasz 2 kolejki, opuszczasz
  2 rzuty".
- Nobody else is affected by a player going to jail.
- Visiting the jail field (just passing through) has no consequences.
- A jailed player cannot buy, sell/trade, build or mortgage, and collects
  no rent (owner in jail -> no rent due). A "get out of jail free" chance
  card token is consumed before skip-counting.

## Building (houses / hotels)

- Bank supply: 32 houses, 12 hotels (`bank_houses` / `bank_hotels` in state).
- Only on a **full country group**, no city of the group mortgaged.
- **Proportional**: build only on a lowest-level city of the group;
  hotel only from 4 houses when that city is at the group minimum.
- **Max 3 buildings per round/turn, at most 1 per city per round**
  (`builds_this_round` tracking, reset at each new player's turn —
  `play_turn` entry and web `advance_turn` — even if the intervening
  player built nothing; the owner's own roll does not reset it).
- Max 4 houses per city, then hotel (max 1): hotel returns 4 houses to
  the bank, costs `house_cost`, takes 1 hotel from the bank.
- Sell buildings back to the bank at **half** `house_cost`, proportional
  teardown (hotel first; downgrading a hotel uses 4 houses from the bank,
  and if the bank has fewer than 4 houses the hotel is sold outright for
  its full 5-level value instead).
- Built property cannot be **traded or mortgaged** (group-wide for
  mortgage) until buildings are sold. API: `POST /build`,
  `POST /sell-building`; frontend build panel for the current player.

## Rent claiming

- Affordable rent does **not** auto-transfer: it sets `pending_rent_claim`
  and pauses the turn (roll blocked). Owner claims via
  `POST /rent/claim {player_idx, claim}` **before the next roll** —
  `claim:true` transfers, `claim:false` forfeits the rent.
- If the payer can no longer afford it at claim time, the claim converts
  to the existing `pending_payment` mortgage-rescue flow.
- Unaffordable rent at landing goes straight to `pending_payment`.

## Trading

- Proposer must be the current player (`web_app.py` enforces).
- Offers: `{proposer, target, property, price, action=buy|sell}` from the
  proposer's perspective. Price must be a positive int.
- Target responds: accept (money + property swap, funds pre-checked),
  reject, or counter with a new positive price (roles flip).
- Invalid prices are rejected server-side; the original offer survives a
  failed counter.

## Auction

When a player declines to buy an unowned field (or cannot afford it),
a banker auction starts at half price (`game.py:decide_purchase`).

- **Starting price**: `price // 2` (integer division).
- **Turn order**: auction starts with the other player; all players
  (including decliner) may bid.
- **Bidding**: each bid must exceed the current bid; funds checked at bid
  time. Pass count resets on each bid.
- **Passing**: consecutive passes; when `pass_count >= len(players) - 1`:
  - If bids exist: highest bidder pays bank, gets property.
  - If no bids: field stays unowned.
- **Turn blocks**: auction open → `/roll` refused (same as `pending_purchase`).
- **2-player simplification**: one pass ends the auction immediately.

## Money

- Start: 3000 $ with the official banknote breakdown
  (1×1000, 2×500, 6×100, 4×50, 5×20, 8×10, 4×5; `STARTING_BANKNOTES`).
  A fresh player's held `banknotes` in state is exactly that breakdown;
  after `pay`/`receive` the bank makes change (greedy breakdown,
  sub-5 $ remainder unrepresented).
- Chosen banker: `banker_idx` / `banker_is_player` (default player 0,
  playing). Settable via `ErloGame(banker_idx=..., banker_is_player=...)`
  or optional `POST /reset` JSON body.
- `Player.pay` deducts unconditionally and may go negative; buyers are
  pre-checked before purchases/trades, so only rent/tax/cards can push
  below zero.

## Bankruptcy & game end

- Unpayable debt (cash + building-sale value + mortgage values < amount):
  buildings are sold to the bank at 1/2 and returned to the supply, then
  - **to a player creditor**: all remaining cash + all properties
    (mortgage flags kept) transfer to the creditor;
  - **to multiple player creditors** (e.g. deferred pay-each card):
    remaining cash is split proportionally to amounts owed (rounding
    remainder to the first listed creditor) and all properties go to the
    largest claimant (ties: first listed);
  - **to the bank**: cash vanishes, properties return to the bank
    (unowned -> bought/auctioned normally later).
- The bankrupt player is flagged `bankrupt` and skipped in turn rotation.
  The game ends when **one player remains** (winner = sole survivor).
- Chance-card charges that exceed the player's cash use the same deferred
  payment flow (`pending_payment` reason `card`): the player can sell
  buildings and mortgage properties before paying; only if no raiseable
  funds remain does the debt resolve into bankruptcy to the creditor(s) or
  the bank. A bankrupt pay-each debtor settles with its recipients (not the
  bank). Insolvent payers on collect-from-each cards use the same deferred
  payment flow with the collector as creditor (multiple short payers are
  queued and promoted one by one); pending pass-Start funds count toward
  affordability.
- Rent claims are revalidated when claimed (owner must still own the field
  and it must remain unmortgaged). Timed end is blocked while an auction is
  open; auction endpoints are no-ops after game over.
- Timed end: `POST /game/end` -> `finish_by_net_worth()`:
  cash + unmortgaged `price` + mortgaged `mortgage` (= 1/2 price)
  + buildings value (level × `house_cost`). Winner = max net worth
  (ties: alphabetically first). Per-player `net_worth` in state.

## API shape

- `/state` and every POST response carry the authoritative
  `current_player_idx` inside `state`.
- `/roll` additionally returns `moves[]`
  (`{"roll": {"total", "rolls"}, "start", "end"}` per dice move) and
  `rolled_by` — this drives frontend animation; log strings are never parsed.
  Chance-card teleports (move-to-start, go-to-jail card) are not part of
   `moves[]`; the pawn jumps at final render.
- Game state persists across server restarts via a JSON save file (path:
  `ERLO_SAVE_PATH` env, default system tempdir); `/reset` replaces it with
  a fresh game (language preserved).
  `POST /debug/state` allows full-state injection for E2E seeding but only
  when `ERLO_ALLOW_INJECTION=1` (403 otherwise).

## Gaps vs official rules

None known against [`eurobiznes_rules.md`](eurobiznes_rules.md) as of
2026-12-12. Implemented since the original POC: building/hotels with
proportional + max-3-per-round rules, selling buildings at 1/2, mortgage
(+10% redemption) blocked on built groups, rent claiming before the next
roll, bankruptcy liquidation/transfer, sole-survivor and timed
net-worth endings, full 16+16 chance decks, starting banknote
denominations, banker selection, jail buy/sell/rent restrictions.
