# Architecture

How the backend, frontend and tests fit together. Implemented rules:
[`rules.md`](rules.md); official Eurobiznes reference:
[`eurobiznes_rules.md`](eurobiznes_rules.md); CI pipeline: [`ci.md`](ci.md).

## Module map

| module | responsibility |
|--------|----------------|
| `src/erlobiznes/dice.py` | `Dice.roll()` — one random 1–6 pip value |
| `src/erlobiznes/board.py` + `board_layout.json` | `Board` loads the 40-field layout (`pl` section): `__name__`, `type`, `country`, `price`, `rent[]`, `rent_multiplier[]`, chance color |
| `src/erlobiznes/player.py` | `Player`: money/position/properties/in_jail; `walk()` (returns crossings of Start), `attempt_jail_escape()` (skip 2 turns), `pay()`/`receive()` (pay may go negative) |
| `src/erlobiznes/cards.py` | Chance cards as action functions + `CardDeck.draw()`; red and blue decks |
| `src/erlobiznes/lang_pl.py` + `lang_en/es/de/zh.py` | `MESSAGES` — backend log templates per language (same keys; PL canonical/default) |
| `src/erlobiznes/i18n.py` | `SUPPORTED_LANGS`, `normalize_lang()` aliases (esp/ger/mandarin…), localized board/country display names |
| `src/erlobiznes/game.py` | `ErloGame` engine: `play_turn`, field resolution (rent/buy/tax/chance/jail), trade state (`active_trade`, pending purchase, `active_auction`), `get_state()` |
| `src/erlobiznes/web_app.py` | FastAPI app factory (`create_app`), game stored on `app.state.game` |
| `src/erlobiznes/static/main.js` | UI: board render, dice/pawn animation, trade modals, log; consumes structured API data only |
| `src/erlobiznes/static/lang/{pl,en,es,de,zh}.json` | UI strings via `data-i18n` keys + `rules.sections` (frontend i18n; header switcher persists in localStorage, sends `X-Erlo-Lang`; backend resolves lang from that header / `?lang=` only (headerless requests keep current lang), `POST /lang` to switch) |

## Request flow: `POST /roll`

1. Frontend disables the roll button, POSTs `/roll`.
2. `web_app.roll()` takes `game.players[current_player_idx]` and calls
   `ErloGame.play_turn()`.
3. `play_turn` rolls two dice in a loop: a double resolves then grants an
   extra roll; the **second consecutive double sends the player to jail**
   without moving that roll. Every physical dice move is appended to
   `last_moves[]` as `{"roll": {"total", "rolls"}, "start", "end"}`.
4. The landing field resolves: rent (×2 full-country for cities, count-based
   railways, dice-sum × multiplier utilities), purchase, tax, chance card,
   jail. Passing Start pays 400 per crossing.
5. Back in `web_app`: `money < 0` → `game_over`; otherwise
   `current_player_idx` advances to the next player.
6. Response shape:

```json
{
  "messages": ["...Polish log lines..."],
  "state": { "players": [...], "board": [...], "game_over": false,
             "active_trade": null, "current_player_idx": 1 },
  "moves": [{"roll": {"total": 5, "rolls": [[2, 3]]}, "start": 0, "end": 5}],
  "rolled_by": 0,
  "roll": {"total": 5, "rolls": [[2, 3]]},
  "popups": [
    {"kind": "chance", "title": "Chance card title", "message": "Localized effect"},
    {"kind": "info", "title": "Jail", "message": "Jo goes to jail!"}
  ]
}
```

7. Frontend animates each entry of `moves[]` in order (~1.1 s 3D dice tumble:
   CSS cube spins through faces, bounces, settles on the rolled value; the
   total pops only after settling, then 140 ms per field step). It reads positions/totals from the JSON —
   it never parses the human-readable log strings (those are display-only).
   Each popup in `popups[]` (drawn chance cards and jail notices) is shown as
   an info popup; the roll button stays disabled until its OK button (or
   backdrop) is clicked.
8. Purchase decision flow: an unowned property sets `game.pending_purchase`.
   `/roll` refuses while a purchase is pending; the client shows buy/decline
   buttons that POST `/purchase/decide` with `{decision: "buy" | "decline"}`.
9. Auction flow: declining (or unaffordable) starts `game.active_auction`
   at half price. `/roll` refuses during auction. Client shows bid/pass
   buttons; POST `/auction/bid` or `/auction/pass`. Auction ends when all
   but one player pass: winner pays bank, or field stays unowned.

## State ownership

The whole match lives in `app.state.game` (an `ErloGame` instance) managed
by `create_app()` factory. `current_player_idx` is now part of game state.
There is no session handling by design (hot-seat POC). Documented limitation:
**multi-tab** — every open tab shares the same server-side game; two tabs
are two views of one match, not two matches, and either can act as the
current player. Single uvicorn worker assumed; state is lost on restart
(only `/reset` rebuilds it).

## API contract

| endpoint | request | response essentials |
|----------|---------|---------------------|
| `GET /state` | – | players (name, position, money, properties, in_jail), board (40 fields), `game_over`, `active_trade`, `active_auction`, `current_player_idx` |
| `POST /roll` | – | `{messages, state, moves[], rolled_by, roll}`; empty moves + current state if game over; refused while purchase/auction pending |
| `POST /purchase/decide` | `{decision: "buy"\|"decline"}` | messages + state; resolves `pending_purchase`, may start `active_auction`, advances turn |
| `POST /auction/bid` | `{player_idx, amount}` | messages + state; advances turn if auction closes |
| `POST /auction/pass` | `{player_idx}` | messages + state; advances turn if auction closes |
| `POST /trade/offer` | `{proposer_idx, target_idx, property_name, price, action: "buy"\|"sell"}` | messages + state (with `active_trade` set); HTTP 400 if proposer ≠ current player; price must be positive int |
| `POST /trade/respond` | `{responder_idx, response: "accept"\|"reject"\|"counter", new_price?}` | messages + state; accept swaps money+property after funds check, counter flips roles and keeps the offer alive on invalid input |
| `POST /build` | `{player_idx, property_id, mode: "house"\|"hotel"}` | messages + state; proportional/full-group/max-3 rules enforced server-side |
| `POST /sell-building` | `{player_idx, property_id}` | messages + state; half value, proportional teardown |
| `POST /rent/claim` | `{player_idx (owner), claim: bool}` | messages + state; transfers or forfeits rent, advances turn (or keeps it for doubles / pending payment) |
| `POST /game/end` | – | timed end by net worth; sets `game_over` + `winner` |
| `POST /reset` | optional `{banker_idx, banker_is_player}` | fresh game, `current_player_idx = 0` |

Every response carries `current_player_idx` inside `state`; the frontend
treats it as authoritative.

## Testing pyramid

| layer | location | tool | covers / does NOT cover |
|-------|----------|------|-------------------------|
| unit | `tests/test_*.py` | pytest (+pytest-mock) | engine rules with mocked dice rolls, player math, trades, FastAPI routes via TestClient. No browser, no real JS. |
| DOM unit | `tests/main.test.js` | vitest (jsdom) | `main.js` helpers: dice rendering, board validation, marker/ownership classes. No server, no network. |
| e2e | `e2e/ui.spec.js` | Playwright, Chromium only | real app booted via `webServer` (uvicorn), seeded via API calls: board render, roll animation, trade propose→counter→accept, reset. Not multi-browser/mobile; not rules-edge coverage. |
