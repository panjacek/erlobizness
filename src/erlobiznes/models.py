from typing import Literal

from pydantic import BaseModel


class TradeOffer(BaseModel):
    proposer_idx: int
    target_idx: int
    property_name: str
    price: int
    action: Literal["buy", "sell"]


class TradeResponse(BaseModel):
    responder_idx: int
    response: Literal["accept", "reject", "counter"]
    new_price: int | None = None


class AuctionBid(BaseModel):
    player_idx: int
    amount: int


class AuctionPass(BaseModel):
    player_idx: int


class MortgageRequest(BaseModel):
    player_idx: int
    property_id: int


class BuildRequest(BaseModel):
    player_idx: int
    property_id: int
    mode: Literal["house", "hotel"] = "house"


class RentClaimRequest(BaseModel):
    player_idx: int
    claim: bool
