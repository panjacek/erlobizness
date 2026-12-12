import random

# Localized card titles keyed by canonical Polish text (save identity).
CARD_TITLES = {
    "en": {
        "Wracasz do Startu": "Back to Start",
        "Idziesz do Więzienia": "Go to Jail",
        "Wychodzisz wolny z więzienia": "Get out of jail free",
        "Mandat za szybką jazdę": "Speeding fine",
        "Bank wypłaca Ci procenty": "Bank pays dividend",
        "Zwrot podatku": "Tax refund",
        "Idziesz do najbliższych Kolei": "Go to the nearest railway",
        "Urodziny! Każdy gracz płaci Ci 50 $": "Birthday! Every player pays you 50 $",
        "Naprawy domu: 25 $ za dom, 100 $ za hotel": "House repairs: 25 $ per house, 100 $ per hotel",
        "Wygrałeś konkurs piękności. Otrzymujesz 100 $": "You won a beauty contest. Receive 100 $",
        "Cofnij się o 3 pola": "Move back 3 fields",
        "Posuwasz się naprzód o 3 pola": "Move forward 3 fields",
        "Jedziesz do Wiednia": "Go to Vienna",
        "Rachunek za szpital": "Hospital bill",
        "Płacisz składkę ubezpieczeniową 200 $": "Pay insurance premium 200 $",
        "Dziedziczysz 150 $": "Inherit 150 $",
        "Płacisz za szkołę": "Pay for school",
        "Wygrana w Totolotka": "Lottery win",
        "Idziesz do najbliższego wodociągu/elektrowni": "Go to the nearest utility",
        "Bank udziela pożyczki. Otrzymujesz 150 $": "Bank loan. Receive 150 $",
        "Płacisz mandat 50 $": "Pay a 50 $ fine",
        "Obchodzisz urodziny banku: otrzymujesz 100 $": "Bank anniversary: receive 100 $",
        "Naprawy ulic: 40 $ za dom, 115 $ za hotel": "Street repairs: 40 $ per house, 115 $ per hotel",
        "Akcje rosną! Otrzymujesz 150 $": "Shares rise! Receive 150 $",
        "Płacisz podatek od luksusu 100 $": "Pay luxury tax 100 $",
        "Zwrot kaucji. Otrzymujesz 100 $": "Deposit refund. Receive 100 $",
        "Posuwasz się naprzód o 2 pola": "Move forward 2 fields",
        "Każdy gracz płaci Ci 10 $ za usługi": "Every player pays you 10 $ for services",
        "Płacisz każdemu graczowi 50 $": "Pay each player 50 $",
    },
    "es": {
        "Wracasz do Startu": "Vuelta a la Salida",
        "Idziesz do Więzienia": "Ve a la cárcel",
        "Wychodzisz wolny z więzienia": "Sal de la cárcel gratis",
        "Mandat za szybką jazdę": "Multa por exceso de velocidad",
        "Bank wypłaca Ci procenty": "El banco paga intereses",
        "Zwrot podatku": "Reembolso de impuestos",
        "Idziesz do najbliższych Kolei": "Ve al ferrocarril más cercano",
        "Urodziny! Każdy gracz płaci Ci 50 $": "¡Cumpleaños! Cada jugador te paga 50 $",
        "Naprawy domu: 25 $ za dom, 100 $ za hotel": "Reparaciones: 25 $ por casa, 100 $ por hotel",
        "Wygrałeś konkurs piękności. Otrzymujesz 100 $": "Ganaste un concurso de belleza. Recibe 100 $",
        "Cofnij się o 3 pola": "Retrocede 3 casillas",
        "Posuwasz się naprzód o 3 pola": "Avanza 3 casillas",
        "Jedziesz do Wiednia": "Ve a Viena",
        "Rachunek za szpital": "Factura del hospital",
        "Płacisz składkę ubezpieczeniową 200 $": "Paga la prima del seguro 200 $",
        "Dziedziczysz 150 $": "Heredas 150 $",
        "Płacisz za szkołę": "Paga la escuela",
        "Wygrana w Totolotka": "Premio de lotería",
        "Idziesz do najbliższego wodociągu/elektrowni": "Ve al servicio más cercano",
        "Bank udziela pożyczki. Otrzymujesz 150 $": "Préstamo bancario. Recibe 150 $",
        "Płacisz mandat 50 $": "Paga una multa de 50 $",
        "Obchodzisz urodziny banku: otrzymujesz 100 $": "Aniversario del banco: recibe 100 $",
        "Naprawy ulic: 40 $ za dom, 115 $ za hotel": "Reparaciones viales: 40 $ por casa, 115 $ por hotel",
        "Akcje rosną! Otrzymujesz 150 $": "Suben las acciones. Recibe 150 $",
        "Płacisz podatek od luksusu 100 $": "Paga el impuesto de lujo 100 $",
        "Zwrot kaucji. Otrzymujesz 100 $": "Reembolso de depósito. Recibe 100 $",
        "Posuwasz się naprzód o 2 pola": "Avanza 2 casillas",
        "Każdy gracz płaci Ci 10 $ za usługi": "Cada jugador te paga 10 $ por servicios",
        "Płacisz każdemu graczowi 50 $": "Paga a cada jugador 50 $",
    },
    "de": {
        "Wracasz do Startu": "Zurück zu Start",
        "Idziesz do Więzienia": "Gehe ins Gefängnis",
        "Wychodzisz wolny z więzienia": "Aus dem Gefängnis frei",
        "Mandat za szybką jazdę": "Bußgeld für zu schnelles Fahren",
        "Bank wypłaca Ci procenty": "Bank zahlt Zinsen",
        "Zwrot podatku": "Steuererstattung",
        "Idziesz do najbliższych Kolei": "Gehe zur nächsten Bahn",
        "Urodziny! Każdy gracz płaci Ci 50 $": "Geburtstag! Jeder Spieler zahlt dir 50 $",
        "Naprawy domu: 25 $ za dom, 100 $ za hotel": "Hausreparaturen: 25 $ pro Haus, 100 $ pro Hotel",
        "Wygrałeś konkurs piękności. Otrzymujesz 100 $": "Schönheitswettbewerb gewonnen. Erhalte 100 $",
        "Cofnij się o 3 pola": "Gehe 3 Felder zurück",
        "Posuwasz się naprzód o 3 pola": "Gehe 3 Felder vor",
        "Jedziesz do Wiednia": "Gehe nach Wien",
        "Rachunek za szpital": "Krankenhausrechnung",
        "Płacisz składkę ubezpieczeniową 200 $": "Zahle Versicherungsprämie 200 $",
        "Dziedziczysz 150 $": "Du erbst 150 $",
        "Płacisz za szkołę": "Zahle für die Schule",
        "Wygrana w Totolotka": "Lotteriegewinn",
        "Idziesz do najbliższego wodociągu/elektrowni": "Gehe zum nächsten Versorgungswerk",
        "Bank udziela pożyczki. Otrzymujesz 150 $": "Bankdarlehen. Erhalte 150 $",
        "Płacisz mandat 50 $": "Zahle 50 $ Bußgeld",
        "Obchodzisz urodziny banku: otrzymujesz 100 $": "Bankjubiläum: erhalte 100 $",
        "Naprawy ulic: 40 $ za dom, 115 $ za hotel": "Straßenreparaturen: 40 $ pro Haus, 115 $ pro Hotel",
        "Akcje rosną! Otrzymujesz 150 $": "Aktien steigen! Erhalte 150 $",
        "Płacisz podatek od luksusu 100 $": "Zahle Luxussteuer 100 $",
        "Zwrot kaucji. Otrzymujesz 100 $": "Kaution zurück. Erhalte 100 $",
        "Posuwasz się naprzód o 2 pola": "Gehe 2 Felder vor",
        "Każdy gracz płaci Ci 10 $ za usługi": "Jeder Spieler zahlt dir 10 $ für Dienstleistungen",
        "Płacisz każdemu graczowi 50 $": "Zahle jedem Spieler 50 $",
    },
    "zh": {
        "Wracasz do Startu": "回到起点",
        "Idziesz do Więzienia": "进监狱",
        "Wychodzisz wolny z więzienia": "出狱卡",
        "Mandat za szybką jazdę": "超速罚款",
        "Bank wypłaca Ci procenty": "银行支付利息",
        "Zwrot podatku": "退税",
        "Idziesz do najbliższych Kolei": "前往最近的铁路",
        "Urodziny! Każdy gracz płaci Ci 50 $": "生日！每位玩家付你 50 $",
        "Naprawy domu: 25 $ za dom, 100 $ za hotel": "房屋维修：每栋房 25 $，每座酒店 100 $",
        "Wygrałeś konkurs piękności. Otrzymujesz 100 $": "你赢得选美比赛，获得 100 $",
        "Cofnij się o 3 pola": "后退 3 格",
        "Posuwasz się naprzód o 3 pola": "前进 3 格",
        "Jedziesz do Wiednia": "前往维也纳",
        "Rachunek za szpital": "医院账单",
        "Płacisz składkę ubezpieczeniową 200 $": "支付保险费 200 $",
        "Dziedziczysz 150 $": "继承 150 $",
        "Płacisz za szkołę": "支付学费",
        "Wygrana w Totolotka": "彩票中奖",
        "Idziesz do najbliższego wodociągu/elektrowni": "前往最近的公用事业",
        "Bank udziela pożyczki. Otrzymujesz 150 $": "银行贷款：获得 150 $",
        "Płacisz mandat 50 $": "支付 50 $ 罚款",
        "Obchodzisz urodziny banku: otrzymujesz 100 $": "银行周年纪念：获得 100 $",
        "Naprawy ulic: 40 $ za dom, 115 $ za hotel": "街道维修：每栋房 40 $，每座酒店 115 $",
        "Akcje rosną! Otrzymujesz 150 $": "股票上涨：获得 150 $",
        "Płacisz podatek od luksusu 100 $": "支付奢侈税 100 $",
        "Zwrot kaucji. Otrzymujesz 100 $": "押金退还：获得 100 $",
        "Posuwasz się naprzód o 2 pola": "前进 2 格",
        "Każdy gracz płaci Ci 10 $ za usługi": "每位玩家付你 10 $ 服务费",
        "Płacisz każdemu graczowi 50 $": "向每位玩家支付 50 $",
    },
}


def _msg(game, key, **kw):
    msgs = getattr(game, "messages", {}) or {}
    tpl = msgs.get(key, key)
    return tpl.format(**kw) if kw else tpl


def card_title(game, canonical):
    lang = getattr(game, "lang", "pl")
    return CARD_TITLES.get(lang, {}).get(canonical, canonical)


class Card:
    def __init__(self, text, action):
        self.text = text
        self.action = action  # function(game, player) -> str


def move_to_start(game, player):
    player.position = 0
    player.receive(400)
    return _msg(game, "card_move_start")


def move_forward(game, player, steps):
    cross, new_pos = player.walk(steps, len(game.board.fields))
    if cross and not player.in_jail:
        player.receive(cross * 400)
    return _msg(game, "card_move_forward", steps=steps)


def move_back(game, player, steps):
    player.position = (player.position - steps) % len(game.board.fields)
    return _msg(game, "card_move_back", steps=steps)


def _go_to_field(game, player, pos):
    # Collect the 400 $ Start bonus when the move passes Start (forward move).
    if pos < player.position:
        player.receive(400)
    player.position = pos
    return _msg(
        game,
        "card_move_to",
        field=game.field_name(game.board.fields[pos])
        if hasattr(game, "field_name")
        else game.board.fields[pos]["__name__"],
    )


def go_to_nearest_railway(game, player):
    railways = [i for i, f in enumerate(game.board.fields) if f["type"] == "railway"]
    ahead = min(railways, key=lambda i: (i - player.position) % len(game.board.fields))
    return _go_to_field(game, player, ahead)


def go_to_nearest_utility(game, player):
    utilities = [i for i, f in enumerate(game.board.fields) if f["type"] == "utility"]
    ahead = min(utilities, key=lambda i: (i - player.position) % len(game.board.fields))
    return _go_to_field(game, player, ahead)


def pay_speeding_fine(game, player):
    game.charge_player(player, 30, reason="card")
    return _msg(game, "card_pay", amount=30)


def hospital_bill(game, player):
    game.charge_player(player, 100, reason="card")
    return _msg(game, "card_pay", amount=100)


def bank_dividend(game, player):
    player.receive(100)
    return _msg(game, "card_receive", amount=100)


def tax_refund(game, player):
    player.receive(20)
    return _msg(game, "card_receive", amount=20)


def go_to_jail_card(game, player):
    game._send_to_jail(player)
    return _msg(game, "go_to_jail", name=player.name)


def get_out_of_jail_free_card(game, player):
    player.get_out_of_jail_free += 1
    return _msg(game, "card_get_out_of_jail_free")


def pay_each_player(game, player, amount):
    others = [p for p in game.players if p is not player and not p.bankrupt]
    if others:
        recipients = [
            {"player_idx": game.players.index(other), "amount": amount}
            for other in others
        ]
        game.charge_player(
            player, amount * len(others), reason="card", recipients=recipients
        )
    return _msg(game, "card_pay_each", amount=amount)


def collect_from_each_player(game, player, amount):
    collector_idx = game.players.index(player)
    others = [p for p in game.players if p is not player and not p.bankrupt]
    # Solvent payers pay now; short payers use the normal deferred-payment
    # flow so they can sell/mortgage before bankruptcy to the collector.
    short = []
    for other in others:
        if other.money >= amount:
            other.pay(amount)
            player.receive(amount)
        else:
            short.append(other)
    for other in short:
        idx = game.players.index(other)
        # charge_player queues behind any active pending payment, so every
        # short payer (not just the first) gets the mortgage/sell rescue
        # flow sequentially; insolvent ones bankrupt on resolve.
        game.charge_player(
            other,
            amount,
            reason="card",
            recipient_idx=collector_idx,
            off_turn=idx != game.current_player_idx,
        )
    return _msg(game, "card_collect_each", amount=amount)


def repairs_bill(game, player, per_house, per_hotel):
    houses = 0
    hotels = 0
    for prop in player.properties:
        building = game.buildings.get(prop["id"], {})
        if building.get("hotel"):
            hotels += 1
        else:
            houses += building.get("houses", 0)
    cost = houses * per_house + hotels * per_hotel
    game.charge_player(player, cost, reason="card")
    return _msg(
        game, "card_repairs", per_house=per_house, per_hotel=per_hotel, cost=cost
    )


def _fixed(amount):
    def action(game, player):
        if amount < 0:
            game.charge_player(player, -amount, reason="card")
            return _msg(game, "card_pay", amount=-amount)
        player.receive(amount)
        return _msg(game, "card_receive", amount=amount)

    return action


def _move_steps(steps):
    def action(game, player):
        return move_forward(game, player, steps)

    return action


def _move_back_steps(steps):
    def action(game, player):
        return move_back(game, player, steps)

    return action


def _collected(amount):
    def action(game, player):
        return collect_from_each_player(game, player, amount)

    return action


def _paid_to_each(amount):
    def action(game, player):
        return pay_each_player(game, player, amount)

    return action


def _repairs(per_house, per_hotel):
    def action(game, player):
        return repairs_bill(game, player, per_house, per_hotel)

    return action


def _go_to(pos):
    def action(game, player):
        return _go_to_field(game, player, pos)

    return action


class CardDeck:
    def __init__(self, cards):
        self.cards = cards
        self.reset()

    def reset(self):
        self.deck = self.cards[:]
        random.shuffle(self.deck)

    def draw(self, game, player):
        if not self.deck:
            self.reset()
        card = self.deck.pop(0)
        message = card.action(game, player)
        title = card_title(game, card.text)
        popups = getattr(game, "popups", None)
        if popups is not None:
            popups.append({"kind": "chance", "title": title, "message": message})
        return f"{title}: {message}"


# Official rules: 2 sets of 16 chance cards (red and blue).
def get_default_red_deck():
    cards = [
        Card("Wracasz do Startu", move_to_start),
        Card("Idziesz do Więzienia", go_to_jail_card),
        Card("Wychodzisz wolny z więzienia", get_out_of_jail_free_card),
        Card("Mandat za szybką jazdę", pay_speeding_fine),
        Card("Bank wypłaca Ci procenty", bank_dividend),
        Card("Zwrot podatku", tax_refund),
        Card("Idziesz do najbliższych Kolei", go_to_nearest_railway),
        Card("Urodziny! Każdy gracz płaci Ci 50 $", _collected(50)),
        Card("Naprawy domu: 25 $ za dom, 100 $ za hotel", _repairs(25, 100)),
        Card("Wygrałeś konkurs piękności. Otrzymujesz 100 $", _fixed(100)),
        Card("Cofnij się o 3 pola", _move_back_steps(3)),
        Card("Posuwasz się naprzód o 3 pola", _move_steps(3)),
        Card("Jedziesz do Wiednia", _go_to(39)),
        Card("Rachunek za szpital", hospital_bill),
        Card("Płacisz składkę ubezpieczeniową 200 $", _fixed(-200)),
        Card("Dziedziczysz 150 $", _fixed(150)),
    ]
    return CardDeck(cards)


def get_default_blue_deck():
    cards = [
        Card("Płacisz za szkołę", _fixed(-300)),
        Card("Wygrana w Totolotka", _fixed(200)),
        Card("Idziesz do Więzienia", go_to_jail_card),
        Card("Wychodzisz wolny z więzienia", get_out_of_jail_free_card),
        Card("Idziesz do najbliższego wodociągu/elektrowni", go_to_nearest_utility),
        Card("Bank udziela pożyczki. Otrzymujesz 150 $", _fixed(150)),
        Card("Płacisz mandat 50 $", _fixed(-50)),
        Card("Obchodzisz urodziny banku: otrzymujesz 100 $", _fixed(100)),
        Card("Naprawy ulic: 40 $ za dom, 115 $ za hotel", _repairs(40, 115)),
        Card("Akcje rosną! Otrzymujesz 150 $", _fixed(150)),
        Card("Płacisz podatek od luksusu 100 $", _fixed(-100)),
        Card("Zwrot kaucji. Otrzymujesz 100 $", _fixed(100)),
        Card("Cofnij się o 3 pola", _move_back_steps(3)),
        Card("Posuwasz się naprzód o 2 pola", _move_steps(2)),
        Card("Każdy gracz płaci Ci 10 $ za usługi", _collected(10)),
        Card("Płacisz każdemu graczowi 50 $", _paid_to_each(50)),
    ]
    return CardDeck(cards)
