"""Language registry. KISS: dicts per language, PL is fallback/canonical.

Canonical names (board fields, countries, card texts) stay Polish so game
logic, saves and trade matching never change with language; only display
strings are localized.
"""

from contextvars import ContextVar

SUPPORTED_LANGS = ("pl", "en", "es", "de", "zh")
DEFAULT_LANG = "pl"

# Per-request language override for read requests. Context-local, so a
# concurrent request never sees another request's override and the game's
# persisted language is never mutated by a read.
lang_override_var: ContextVar = ContextVar("erlo_lang_override", default=None)

_ALIASES = {
    "polish": "pl",
    "pl-pl": "pl",
    "pl": "pl",
    "english": "en",
    "en-us": "en",
    "en-gb": "en",
    "en": "en",
    "espanol": "es",
    "español": "es",
    "spanish": "es",
    "es-es": "es",
    "castellano": "es",
    "esp": "es",
    "es": "es",
    "deutsch": "de",
    "german": "de",
    "ger": "de",
    "deu": "de",
    "de-de": "de",
    "deu-de": "de",
    "de": "de",
    "mandarin": "zh",
    "chinese": "zh",
    "zh-cn": "zh",
    "zh-tw": "zh",
    "cmn": "zh",
    "zh-hans": "zh",
    "zh": "zh",
}


def normalize_lang(value):
    """Map any user value (header, ?lang=, alias) to a supported code."""
    if not value:
        return DEFAULT_LANG
    code = str(value).strip().lower()
    if code in _ALIASES:
        return _ALIASES[code]
    primary = code.split("-")[0].split("_")[0].split(",")[0].strip()
    return _ALIASES.get(primary, DEFAULT_LANG)


def get_messages(lang):
    from .lang_pl import MESSAGES as pl

    code = normalize_lang(lang)
    if code == "pl":
        return dict(pl)
    mod = __import__(f"erlobiznes.lang_{code}", fromlist=["MESSAGES"])
    # PL fallback for any key a translation misses.
    return {**pl, **mod.MESSAGES}


# Localized display names, keyed by canonical Polish board name.
FIELD_NAMES = {
    "en": {
        "Start": "Start",
        "Saloniki": "Thessaloniki",
        "Szansa": "Chance",
        "Ateny": "Athens",
        "Parking Strzeżony": "Guarded Parking",
        "Koleje Południowe": "Southern Railway",
        "Neapol": "Naples",
        "Mediolan": "Milan",
        "Rzym": "Rome",
        "Więzienie": "Jail",
        "Barcelona": "Barcelona",
        "Elektrownia": "Power Plant",
        "Sewilla": "Seville",
        "Madryt": "Madrid",
        "Koleje Zachodnie": "Western Railway",
        "Liverpool": "Liverpool",
        "Glasgow": "Glasgow",
        "Londyn": "London",
        "Darmowy Parking": "Free Parking",
        "Rotterdam": "Rotterdam",
        "Bruksela": "Brussels",
        "Amsterdam": "Amsterdam",
        "Koleje Północne": "Northern Railway",
        "Malmo": "Malmö",
        "Goteborg": "Gothenburg",
        "Wodociągi": "Waterworks",
        "Sztokholm": "Stockholm",
        "Idź do więzienia": "Go to Jail",
        "Frankfurt": "Frankfurt",
        "Kolonia": "Cologne",
        "Bonn": "Bonn",
        "Koleje Wschodnie": "Eastern Railway",
        "Innsbruck": "Innsbruck",
        "Podatek od wzbogacenia": "Wealth Tax",
        "Wiedeń": "Vienna",
    },
    "es": {
        "Start": "Salida",
        "Saloniki": "Salónica",
        "Szansa": "Suerte",
        "Ateny": "Atenas",
        "Parking Strzeżony": "Parking vigilado",
        "Koleje Południowe": "Ferrocarril sur",
        "Neapol": "Nápoles",
        "Mediolan": "Milán",
        "Rzym": "Roma",
        "Więzienie": "Cárcel",
        "Barcelona": "Barcelona",
        "Elektrownia": "Central eléctrica",
        "Sewilla": "Sevilla",
        "Madryt": "Madrid",
        "Koleje Zachodnie": "Ferrocarril oeste",
        "Liverpool": "Liverpool",
        "Glasgow": "Glasgow",
        "Londyn": "Londres",
        "Darmowy Parking": "Parking gratuito",
        "Rotterdam": "Róterdam",
        "Bruksela": "Bruselas",
        "Amsterdam": "Ámsterdam",
        "Koleje Północne": "Ferrocarril norte",
        "Malmo": "Malmö",
        "Goteborg": "Gotemburgo",
        "Wodociągi": "Suministro de agua",
        "Sztokholm": "Estocolmo",
        "Idź do więzienia": "Ve a la cárcel",
        "Frankfurt": "Fráncfort",
        "Kolonia": "Colonia",
        "Bonn": "Bonn",
        "Koleje Wschodnie": "Ferrocarril este",
        "Innsbruck": "Innsbruck",
        "Podatek od wzbogacenia": "Impuesto de riqueza",
        "Wiedeń": "Viena",
    },
    "de": {
        "Start": "Start",
        "Saloniki": "Thessaloniki",
        "Szansa": "Chance",
        "Ateny": "Athen",
        "Parking Strzeżony": "Bewachter Parkplatz",
        "Koleje Południowe": "Südbahn",
        "Neapol": "Neapel",
        "Mediolan": "Mailand",
        "Rzym": "Rom",
        "Więzienie": "Gefängnis",
        "Barcelona": "Barcelona",
        "Elektrownia": "Kraftwerk",
        "Sewilla": "Sevilla",
        "Madryt": "Madrid",
        "Koleje Zachodnie": "Westbahn",
        "Liverpool": "Liverpool",
        "Glasgow": "Glasgow",
        "Londyn": "London",
        "Darmowy Parking": "Kostenloser Parkplatz",
        "Rotterdam": "Rotterdam",
        "Bruksela": "Brüssel",
        "Amsterdam": "Amsterdam",
        "Koleje Północne": "Nordbahn",
        "Malmo": "Malmö",
        "Goteborg": "Göteborg",
        "Wodociągi": "Wasserwerk",
        "Sztokholm": "Stockholm",
        "Idź do więzienia": "Ins Gefängnis",
        "Frankfurt": "Frankfurt",
        "Kolonia": "Köln",
        "Bonn": "Bonn",
        "Koleje Wschodnie": "Ostbahn",
        "Innsbruck": "Innsbruck",
        "Podatek od wzbogacenia": "Vermögenssteuer",
        "Wiedeń": "Wien",
    },
    "zh": {
        "Start": "起点",
        "Saloniki": "萨洛尼卡",
        "Szansa": "机会",
        "Ateny": "雅典",
        "Parking Strzeżony": "收费停车场",
        "Koleje Południowe": "南方铁路",
        "Neapol": "那不勒斯",
        "Mediolan": "米兰",
        "Rzym": "罗马",
        "Więzienie": "监狱",
        "Barcelona": "巴塞罗那",
        "Elektrownia": "电厂",
        "Sewilla": "塞维利亚",
        "Madryt": "马德里",
        "Koleje Zachodnie": "西方铁路",
        "Liverpool": "利物浦",
        "Glasgow": "格拉斯哥",
        "Londyn": "伦敦",
        "Darmowy Parking": "免费停车场",
        "Rotterdam": "鹿特丹",
        "Bruksela": "布鲁塞尔",
        "Amsterdam": "阿姆斯特丹",
        "Koleje Północne": "北方铁路",
        "Malmo": "马尔默",
        "Goteborg": "哥德堡",
        "Wodociągi": "自来水厂",
        "Sztokholm": "斯德哥尔摩",
        "Idź do więzienia": "进监狱",
        "Frankfurt": "法兰克福",
        "Kolonia": "科隆",
        "Bonn": "波恩",
        "Koleje Wschodnie": "东方铁路",
        "Innsbruck": "因斯布鲁克",
        "Podatek od wzbogacenia": "财富税",
        "Wiedeń": "维也纳",
    },
}

COUNTRIES = {
    "en": {
        "Grecja": "Greece",
        "Włochy": "Italy",
        "Hiszpania": "Spain",
        "Anglia": "England",
        "Benelux": "Benelux",
        "Szwecja": "Sweden",
        "RFN": "West Germany",
        "Austria": "Austria",
    },
    "es": {
        "Grecja": "Grecia",
        "Włochy": "Italia",
        "Hiszpania": "España",
        "Anglia": "Inglaterra",
        "Benelux": "Benelux",
        "Szwecja": "Suecia",
        "RFN": "Alemania Occidental",
        "Austria": "Austria",
    },
    "de": {
        "Grecja": "Griechenland",
        "Włochy": "Italien",
        "Hiszpania": "Spanien",
        "Anglia": "England",
        "Benelux": "Benelux",
        "Szwecja": "Schweden",
        "RFN": "BRD",
        "Austria": "Österreich",
    },
    "zh": {
        "Grecja": "希腊",
        "Włochy": "意大利",
        "Hiszpania": "西班牙",
        "Anglia": "英格兰",
        "Benelux": "比荷卢",
        "Szwecja": "瑞典",
        "RFN": "西德",
        "Austria": "奥地利",
    },
}


def field_display_name(canonical, lang):
    code = normalize_lang(lang)
    if code == "pl":
        return canonical
    return FIELD_NAMES.get(code, {}).get(canonical, canonical)


def country_display_name(canonical, lang):
    code = normalize_lang(lang)
    if not canonical or code == "pl":
        return canonical
    return COUNTRIES.get(code, {}).get(canonical, canonical)
