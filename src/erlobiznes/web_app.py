from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from .game import ErloGame
from .i18n import SUPPORTED_LANGS, get_messages, lang_override_var, normalize_lang
from .models import (
    TradeOffer,
    TradeResponse,
    AuctionBid,
    AuctionPass,
    MortgageRequest,
    BuildRequest,
    RentClaimRequest,
)
import json
import os
import tempfile


SAVE_PATH = os.environ.get("ERLO_SAVE_PATH") or os.path.join(
    tempfile.gettempdir(), "erlobiznes_save.json"
)


class LangRequest(BaseModel):
    lang: str


class PurchaseDecision(BaseModel):
    decision: Literal["buy", "decline"]


class DebugState(BaseModel):
    state: dict


def create_app() -> FastAPI:
    application = FastAPI()

    application.state.game = ErloGame()
    try:
        if os.path.exists(SAVE_PATH):
            with open(SAVE_PATH) as f:
                application.state.game.restore(json.load(f))
    except Exception:
        application.state.game = ErloGame()

    static_dir = os.path.join(os.path.dirname(__file__), "static")
    if not os.path.exists(static_dir):
        os.makedirs(static_dir)

    templates = Jinja2Templates(directory=static_dir)
    application.mount("/static", StaticFiles(directory=static_dir), name="static")

    def persist():
        try:
            with open(SAVE_PATH, "w") as f:
                json.dump(application.state.game.save(), f)
        except Exception:
            pass

    def advance_turn():
        g = application.state.game
        if g.pending_extra_roll:
            # Doubles paused the turn (purchase/payment): the roller keeps the
            # turn. play_turn() consumes the flag and resumes the streak.
            return
        g.current_player_idx = g._next_active_idx(g.current_player_idx)
        # New player's turn: previous player's build allowance expires.
        g._reset_build_round(g.current_player_idx)

    def over_payload():
        persist()
        return {"messages": [], "state": application.state.game.get_state()}

    @application.middleware("http")
    async def lang_middleware(request: Request, call_next):
        # Read requests may localize their response via header/query without
        # mutating the saved/shared game language. The override lives in a
        # ContextVar read by ErloGame.lang, so concurrent requests never see
        # each other's language and nothing is persisted. Persistent
        # switching goes through POST /lang.
        raw = request.headers.get("x-erlo-lang") or request.query_params.get("lang")
        if raw and request.method in ("GET", "HEAD", "OPTIONS"):
            token = lang_override_var.set(normalize_lang(raw))
            try:
                return await call_next(request)
            finally:
                lang_override_var.reset(token)
        return await call_next(request)

    @application.get("/langs")
    async def list_langs():
        return {"langs": list(SUPPORTED_LANGS), "default": "pl"}

    @application.post("/lang")
    async def set_game_lang(req: LangRequest):
        g = application.state.game
        g.set_lang(req.lang)
        persist()
        return {
            "lang": g.lang,
            "messages": get_messages(g.lang),
            "state": g.get_state(),
        }

    @application.get("/favicon.ico", include_in_schema=False)
    async def favicon():
        from fastapi.responses import Response

        return Response(content=b"", media_type="image/x-icon")

    @application.get("/", response_class=HTMLResponse)
    async def read_root(request: Request):
        return templates.TemplateResponse(request, "index.html")

    @application.get("/state")
    async def get_state():
        return application.state.game.get_state()

    @application.post("/roll")
    async def roll():
        g = application.state.game
        if g.game_over:
            persist()
            return {
                "messages": [],
                "state": g.get_state(),
                "moves": [],
                "rolled_by": g.current_player_idx,
                "roll": None,
                "popups": [],
            }

        if g.pending_purchase is not None:
            p = g.players[g.pending_purchase["player_idx"]]
            return {
                "messages": [g.messages["purchase_required"].format(name=p.name)],
                "state": g.get_state(),
                "moves": [],
                "rolled_by": g.current_player_idx,
                "roll": None,
                "popups": [],
            }

        if g.pending_payment is not None:
            p = g.players[g.pending_payment["player_idx"]]
            return {
                "messages": [g.messages["payment_required"].format(name=p.name)],
                "state": g.get_state(),
                "moves": [],
                "rolled_by": g.current_player_idx,
                "roll": None,
                "popups": [],
            }

        if g.pending_rent_claim is not None:
            o = g.players[g.pending_rent_claim["owner_idx"]]
            return {
                "messages": [g.messages["rent_claim_required"].format(name=o.name)],
                "state": g.get_state(),
                "moves": [],
                "rolled_by": g.current_player_idx,
                "roll": None,
                "popups": [],
            }

        if g.active_auction is not None:
            return {
                "messages": [g.messages["auction_in_progress"]],
                "state": g.get_state(),
                "moves": [],
                "rolled_by": g.current_player_idx,
                "roll": None,
                "popups": [],
            }

        rolled_by = g.current_player_idx
        player = g.players[g.current_player_idx]
        messages = g.play_turn(player)

        if player.money < 0 and not g.pending_payment:
            # e.g. chance-card charges: liquidate to the bank.
            messages = messages + g.declare_bankruptcy(rolled_by, None)

        if (
            not g.game_over
            and g.pending_purchase is None
            and g.pending_payment is None
            and g.pending_rent_claim is None
        ):
            advance_turn()

        persist()
        return {
            "messages": messages,
            "state": g.get_state(),
            "moves": g.last_moves,
            "rolled_by": rolled_by,
            "roll": g.last_roll,
            "popups": g.popups,
        }

    @application.post("/purchase/decide")
    async def purchase_decide(decision: PurchaseDecision):
        g = application.state.game
        if g.game_over:
            return over_payload()
        had_pending = g.pending_purchase is not None
        messages = g.decide_purchase(decision.decision == "buy")
        if (
            had_pending
            and g.pending_purchase is None
            and g.active_auction is None
            and not g.game_over
        ):
            advance_turn()
        elif g.active_auction is not None:
            g.current_player_idx = g.active_auction["auction_turn"]
        persist()
        return {"messages": messages, "state": g.get_state()}

    @application.post("/trade/offer")
    async def trade_offer(offer: TradeOffer):
        g = application.state.game
        if g.game_over:
            return over_payload()
        if offer.proposer_idx != g.current_player_idx:
            raise HTTPException(
                status_code=400, detail="Only current player can propose trade"
            )
        messages = g.propose_trade(
            offer.proposer_idx,
            offer.target_idx,
            offer.property_name,
            offer.price,
            offer.action,
        )
        persist()
        return {"messages": messages, "state": g.get_state()}

    @application.post("/trade/respond")
    async def trade_respond(resp: TradeResponse):
        g = application.state.game
        if g.game_over:
            return over_payload()
        messages = g.respond_trade(resp.responder_idx, resp.response, resp.new_price)
        persist()
        return {"messages": messages, "state": g.get_state()}

    @application.post("/auction/bid")
    async def auction_bid(bid: AuctionBid):
        g = application.state.game
        if g.game_over:
            return over_payload()
        messages = g.place_bid(bid.player_idx, bid.amount)
        if g.active_auction is not None:
            g.current_player_idx = g.active_auction["auction_turn"]
        persist()
        return {"messages": messages, "state": g.get_state()}

    @application.post("/auction/pass")
    async def auction_pass(pass_req: AuctionPass):
        g = application.state.game
        if g.game_over:
            return over_payload()
        had_auction = g.active_auction is not None
        original_player = g.active_auction["original_player"] if had_auction else None
        messages = g.pass_bid(pass_req.player_idx)
        if not had_auction:
            # Nothing to pass on: pass_bid() already reported it. Do not
            # touch the turn, and do not compute (original_player + 1) below.
            persist()
            return {"messages": messages, "state": g.get_state()}
        if g.active_auction is not None:
            g.current_player_idx = g.active_auction["auction_turn"]
        elif g.pending_extra_roll:
            # The original player rolled doubles before the auction; hand the
            # turn back so play_turn() can resume the streak.
            g.current_player_idx = original_player
        else:
            # Auction ended: turn goes to player after the original decliner
            g.current_player_idx = g._next_active_idx(original_player)
        persist()
        return {"messages": messages, "state": g.get_state()}

    @application.post("/mortgage")
    async def mortgage(req: MortgageRequest):
        g = application.state.game
        if g.game_over:
            return over_payload()
        messages = g.handle_mortgage(req.player_idx, req.property_id)
        persist()
        return {"messages": messages, "state": g.get_state()}

    @application.post("/unmortgage")
    async def unmortgage(req: MortgageRequest):
        g = application.state.game
        if g.game_over:
            return over_payload()
        messages = g.handle_unmortgage(req.player_idx, req.property_id)
        persist()
        return {"messages": messages, "state": g.get_state()}

    @application.post("/purchase/try")
    async def purchase_try():
        g = application.state.game
        if g.game_over:
            return over_payload()
        had_pending = g.pending_purchase is not None
        messages = g.try_buy_after_mortgage()
        if had_pending and g.pending_purchase is None and not g.game_over:
            advance_turn()
        persist()
        return {"messages": messages, "state": g.get_state()}

    @application.post("/purchase/auction")
    async def purchase_auction():
        g = application.state.game
        if g.game_over:
            return over_payload()
        if g.pending_purchase is not None and not g.pending_purchase.get(
            "awaiting_mortgage"
        ):
            persist()
            return {"messages": [], "state": g.get_state()}
        had_pending = g.pending_purchase is not None
        messages = g.start_auction_from_pending()
        if g.active_auction is not None:
            g.current_player_idx = g.active_auction["auction_turn"]
        elif had_pending and g.pending_purchase is None and not g.game_over:
            advance_turn()
        persist()
        return {"messages": messages, "state": g.get_state()}

    @application.post("/payment/resolve")
    async def payment_resolve():
        g = application.state.game
        if g.game_over:
            return over_payload()
        had_pending = g.pending_payment is not None
        messages = g.resolve_pending_payment()
        if had_pending and g.pending_payment is None and not g.game_over:
            advance_turn()
        persist()
        return {"messages": messages, "state": g.get_state()}

    @application.post("/build")
    async def build(req: BuildRequest):
        g = application.state.game
        if g.game_over:
            return over_payload()
        messages = g.handle_build(req.player_idx, req.property_id, req.mode)
        persist()
        return {"messages": messages, "state": g.get_state()}

    @application.post("/sell-building")
    async def sell_building(req: MortgageRequest):
        g = application.state.game
        if g.game_over:
            return over_payload()
        messages = g.handle_sell_building(req.player_idx, req.property_id)
        persist()
        return {"messages": messages, "state": g.get_state()}

    @application.post("/rent/claim")
    async def rent_claim(req: RentClaimRequest):
        g = application.state.game
        if g.game_over:
            return over_payload()
        payer_idx = g.pending_rent_claim["player_idx"] if g.pending_rent_claim else None
        messages = g.claim_rent(req.player_idx, req.claim)
        if payer_idx is not None and g.pending_rent_claim is None:
            if g.pending_payment is not None:
                g.current_player_idx = payer_idx
            elif g.pending_extra_roll:
                g.current_player_idx = payer_idx
            elif not g.game_over:
                g.current_player_idx = g._next_active_idx(payer_idx)
        persist()
        return {"messages": messages, "state": g.get_state()}

    @application.post("/game/end")
    async def game_end():
        g = application.state.game
        if g.game_over:
            return over_payload()
        if g.active_auction is not None:
            return {
                "messages": [g.messages["auction_in_progress"]],
                "state": g.get_state(),
            }
        messages = g.finish_by_net_worth()
        persist()
        return {"messages": messages, "state": g.get_state()}

    @application.post("/reset")
    async def reset(request: Request):
        # Optional JSON body: {"banker_idx": int, "banker_is_player": bool}.
        # No body (existing clients/tests) -> defaults.
        banker_idx, banker_is_player = 0, True
        try:
            body = await request.json()
        except Exception:
            body = {}
        new_game = ErloGame(lang=application.state.game.lang)
        if isinstance(body, dict):
            candidate = body.get("banker_idx")
            # type() is int, not isinstance: bool is an int subclass (True==1).
            if type(candidate) is int and 0 <= candidate < len(new_game.players):
                banker_idx = candidate
            if isinstance(body.get("banker_is_player"), bool):
                banker_is_player = body["banker_is_player"]
        new_game.banker_idx = banker_idx
        new_game.banker_is_player = banker_is_player
        application.state.game = new_game
        persist()
        return {"message": "Game reset", "state": application.state.game.get_state()}

    @application.post("/debug/state")
    async def debug_state(payload: DebugState):
        if os.environ.get("ERLO_ALLOW_INJECTION") != "1":
            raise HTTPException(status_code=403, detail="State injection disabled")
        new_game = ErloGame(lang=application.state.game.lang)
        new_game.restore(payload.state)
        application.state.game = new_game
        return {
            "message": "state injected",
            "state": application.state.game.get_state(),
        }

    return application


app = create_app()


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("WEB_PORT") or 8000)
    uvicorn.run(app, host="0.0.0.0", port=port)
