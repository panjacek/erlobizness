# Roadmap

Honest TODO list for future work. Implemented-rule deviations live in
[`rules.md`](rules.md) → "Gaps"; this file is the plan-of-record for new
features and refactors.

## Big rocks

### 1. Game sessions / multi-tab support (deferred - largest)

Single global `ErloGame` + `current_player_idx` module globals in
`web_app.py`: every visitor shares one match, two tabs race each other.

- `POST /games` creates session, returns id + join token
- all routes take game id; state per session (dict of games or SQLite)
- frontend stores id in localStorage/URL
- unlocks: more than 2 players, remote play, spectator mode

## Gameplay features (missing vs official rules)

See [`eurobiznes_rules.md`](eurobiznes_rules.md) for the source rules.

- [x] **Auction** when player declines to buy (banker auctions at half price)
- [x] **Building**: houses (max 4/city), hotels, proportional-build rule,
      max 3 per round; API + frontend build panel (2026-12-12)
- [x] **Mortgage** (zastaw): borrow from bank, redeem +10% interest;
      bankruptcy liquidates buildings then mortgages/transfers (2026-12-12)
- [x] **Rent claiming**: owner must demand rent before next roll
      (`POST /rent/claim`); roll blocked while claim pending (2026-12-12)
- [x] **Chance decks full content**: 2 x 16 cards (2026-12-12)
- [x] **Start reward exception**: no 400$ when heading straight to jail
- [x] **Win condition**: timed game end -> net-worth count
      (`POST /game/end`); sole-survivor ending (2026-12-12)

## Smaller items

- [ ] Animate chance-card teleports via `moves[]` (pawn currently jumps)
- [ ] README screenshot (`make screenshot` target idea: Playwright Docker
      one-liner against running server)
- [ ] Mobile layout pass for board/dice panels
- [x] Board field labels scale with board size (2026-12-14): `.board-container`
      is an inline-size container with `minmax(0, 1fr)` cells, `.field` font is
      `clamp(0.6rem, 1.4cqw, 1.4rem)` + weight 500, and `fitFieldLabels()`
      lowers/clips it per field so long names stay unbroken (full name in
      `title`); pawn pieces scale with field height (`--pawn-scale`).
      Side-panel rem text scales too via
      `html { font-size: clamp(1rem, 0.9vw, 1.25rem) }`
- [x] i18n switcher PL/EN/ES/DE/ZH (UI, backend messages, board, cards,
      rules screen) — remaining: single source of truth instead of
      `lang_*.py` + `static/lang/*.json` split

## Done (for context)

Buy-decision phase, persistence, coverage in CI, browser E2E suite,
game-over/winner screen, structured `moves[]` animation API, second-double
jail rule per official rules.
