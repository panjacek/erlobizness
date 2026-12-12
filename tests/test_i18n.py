import asyncio
import json
import pathlib
import re

import httpx

import pytest
from fastapi.testclient import TestClient

from erlobiznes.game import ErloGame
from erlobiznes.i18n import SUPPORTED_LANGS, lang_override_var, normalize_lang
from erlobiznes.lang_pl import MESSAGES as PL_BACKEND
from erlobiznes.web_app import create_app


@pytest.fixture(autouse=True)
def _isolated_save_path(tmp_path, monkeypatch):
    from erlobiznes import web_app

    monkeypatch.setattr(web_app, "SAVE_PATH", str(tmp_path / "erlo_save.json"))


def _placeholders(text):
    return sorted(re.findall(r"\{(\w+)\}", text))


def _ui(lang):
    path = (
        pathlib.Path(__file__).parent.parent
        / "src/erlobiznes/static/lang"
        / f"{lang}.json"
    )
    return json.loads(path.read_text(encoding="utf-8"))


def _keyset(obj, prefix=""):
    keys = set()
    for k, v in obj.items():
        keys.add(prefix + k)
        if isinstance(v, dict):
            keys |= _keyset(v, prefix + k + ".")
        elif isinstance(v, list):
            for idx, item in enumerate(v):
                if isinstance(item, dict):
                    keys |= _keyset(item, f"{prefix}{k}[{idx}].")
    return keys


def _raw_messages(lang):
    # Raw module, bypassing get_messages()'s PL fallback merge: a missing
    # translation key must fail here, not silently render Polish.
    import importlib

    return importlib.import_module(f"erlobiznes.lang_{lang}").MESSAGES


@pytest.mark.parametrize("lang", SUPPORTED_LANGS)
def test_backend_messages_parity(lang):
    msgs = _raw_messages(lang)
    assert set(msgs) == set(PL_BACKEND)
    for key in PL_BACKEND:
        assert msgs[key], key
        assert _placeholders(msgs[key]) == _placeholders(PL_BACKEND[key]), key


@pytest.mark.parametrize("lang", [c for c in SUPPORTED_LANGS if c != "pl"])
def test_field_and_country_names_complete(lang):
    from erlobiznes.i18n import COUNTRIES, FIELD_NAMES

    board_path = (
        pathlib.Path(__file__).parent.parent / "src/erlobiznes/board_layout.json"
    )
    board = json.loads(board_path.read_text(encoding="utf-8"))["pl"]
    canonical_fields = {f["__name__"] for f in board}
    canonical_countries = {f["country"] for f in board if f.get("country")}
    assert set(FIELD_NAMES[lang]) == canonical_fields
    assert set(COUNTRIES[lang]) == canonical_countries


@pytest.mark.parametrize("lang", [c for c in SUPPORTED_LANGS if c != "pl"])
def test_card_titles_complete(lang):
    from erlobiznes.cards import (
        CARD_TITLES,
        get_default_blue_deck,
        get_default_red_deck,
    )

    texts = {c.text for c in get_default_red_deck().cards} | {
        c.text for c in get_default_blue_deck().cards
    }
    assert set(CARD_TITLES[lang]) == texts


@pytest.mark.parametrize("lang", SUPPORTED_LANGS)
def test_ui_json_parity_and_rules(lang):
    data = _ui(lang)
    assert _keyset(data) == _keyset(_ui("pl"))
    assert data["rules"]["title"]
    assert len(data["rules"]["sections"]) >= 9
    for section in data["rules"]["sections"]:
        assert section["h"] and section["b"]


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("pl", "pl"),
        ("EN", "en"),
        ("esp", "es"),
        ("Spanish", "es"),
        ("ger", "de"),
        ("de-DE", "de"),
        ("mandarin", "zh"),
        ("zh-CN", "zh"),
        ("cmn", "zh"),
        ("xx", "pl"),
        (None, "pl"),
        ("", "pl"),
    ],
)
def test_normalize_lang(raw, expected):
    assert normalize_lang(raw) == expected


@pytest.mark.parametrize(
    "lang,needle",
    [("en", "turn"), ("es", "Turno"), ("de", "Runde"), ("zh", "回合"), ("pl", "Tura")],
)
def test_game_messages_localized(lang, needle):
    game = ErloGame(lang=lang)
    assert needle in game.messages["turn_start"]
    state = game.get_state()
    assert state["lang"] == lang
    assert state["board"][1]["name"] == "Saloniki"  # canonical stays PL
    assert state["board"][1]["display_name"]


def test_game_default_lang_is_polish():
    assert ErloGame().lang == "pl"


def test_jail_messages_localized():
    game = ErloGame(lang="es")
    p = game.players[0]
    p.in_jail = True
    msgs = game.play_turn(p)
    assert any("en la cárcel" in m for m in msgs)


def test_chance_card_localized():
    game = ErloGame(lang="de")
    p = game.players[0]
    card = next(c for c in game.red_deck.cards if c.text == "Zwrot podatku")
    game.red_deck.deck.remove(card)
    game.red_deck.deck.insert(0, card)
    p.position = 4  # roll 3 -> red chance field 7
    game.dice.roll = iter([1, 2]).__next__
    msgs = game.play_turn(p)
    joined = " ".join(msgs)
    assert "Runde von" in joined
    assert "Tura gracza" not in joined
    assert game.popups
    popup = game.popups[0]
    assert popup["kind"] == "chance"
    assert popup["title"] == "Steuererstattung"
    assert popup["message"] == "Erhalte 20 $."
    assert "Otrzymujesz" not in popup["message"]


def test_web_lang_switch():
    client = TestClient(create_app())
    assert client.get("/langs").json()["langs"] == list(SUPPORTED_LANGS)
    resp = client.post("/lang", json={"lang": "esp"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["lang"] == "es"
    assert data["state"]["lang"] == "es"
    assert data["state"]["board"][1]["display_name"] == "Salónica"
    # Header switch also works on state
    resp = client.get("/state", headers={"X-Erlo-Lang": "mandarin"})
    assert resp.json()["lang"] == "zh"
    assert resp.json()["board"][0]["display_name"] == "起点"
    # Unknown language falls back to Polish
    resp = client.post("/lang", json={"lang": "xx"})
    assert resp.json()["lang"] == "pl"


def test_headerless_request_keeps_chosen_language():
    client = TestClient(create_app())
    assert client.post("/lang", json={"lang": "de"}).json()["lang"] == "de"
    # No explicit lang header/query: must not reset to default, and must not
    # follow Accept-Language either.
    assert client.get("/state").json()["lang"] == "de"
    resp = client.get("/state", headers={"Accept-Language": "en-US"})
    assert resp.json()["lang"] == "de"
    # An explicit header still switches.
    resp = client.get("/state", headers={"X-Erlo-Lang": "es"})
    assert resp.json()["lang"] == "es"


def test_read_language_override_does_not_mutate_saved_language():
    client = TestClient(create_app())
    assert client.post("/lang", json={"lang": "es"}).json()["lang"] == "es"
    # Static/state reads with a header localize only that response.
    resp = client.get("/static/lang/zh.json", headers={"X-Erlo-Lang": "zh"})
    assert resp.status_code == 200
    resp = client.get("/state", headers={"X-Erlo-Lang": "zh"})
    assert resp.json()["lang"] == "zh"
    assert client.get("/state").json()["lang"] == "es"
    assert client.get("/state?lang=xx").json()["lang"] == "pl"
    assert client.get("/state").json()["lang"] == "es"


def test_lang_override_contextvar_is_request_local():
    game = ErloGame(lang="es")
    token = lang_override_var.set(normalize_lang("zh"))
    try:
        # Effective language is overridden, persisted language is not, and
        # even save() (which persist() calls) keeps the base language.
        assert game.lang == "zh"
        assert game.get_state()["lang"] == "zh"
        assert game.save()["lang"] == "es"
    finally:
        lang_override_var.reset(token)
    assert game.lang == "es"


def test_concurrent_read_overrides_are_isolated():
    app = create_app()

    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://t") as c:
            await c.post("/lang", json={"lang": "es"})
            results = await asyncio.gather(
                c.get("/state", headers={"X-Erlo-Lang": "zh"}),
                c.get("/state", headers={"X-Erlo-Lang": "de"}),
                c.get("/state"),
            )
            return [r.json()["lang"] for r in results]

    assert asyncio.run(run()) == ["zh", "de", "es"]
    assert app.state.game.lang == "es"
    assert app.state.game.save()["lang"] == "es"


def test_get_out_of_jail_free_card_grants_token_without_releasing():
    from erlobiznes.cards import get_out_of_jail_free_card

    game = ErloGame(lang="en")
    p = game.players[0]
    p.in_jail = True
    msg = get_out_of_jail_free_card(game, p)
    assert p.get_out_of_jail_free == 1
    assert p.in_jail  # token granted, player not released
    assert "Keep it" in msg
    assert "Released" not in msg


def test_trade_success_uses_localized_property_name():
    game = ErloGame(lang="es")
    prop = game.board.fields[1]  # Saloniki -> Salónica
    game.players[0].properties.append(prop)
    game.propose_trade(0, 1, prop["__name__"], 100, "sell")
    msgs = game.respond_trade(1, "accept")
    assert any("Salónica" in m for m in msgs)
    assert not any("Saloniki" in m for m in msgs)
