from .i18n import get_messages, normalize_lang

# Banknotes issued by the bank (official rules: "Elementy gry").
BANKNOTE_DENOMINATIONS = [1000, 500, 100, 50, 20, 10, 5]

# Exact starting cash breakdown from the official rules:
# 1x1000, 2x500, 6x100, 4x50, 5x20, 8x10, 4x5 = 3000 $.
STARTING_BANKNOTES = {1000: 1, 500: 2, 100: 6, 50: 4, 20: 5, 10: 8, 5: 4}
STARTING_CASH = 3000


def banknote_breakdown(amount):
    """Greedy breakdown of `amount` into banknote denominations.

    Used as the bank's change-making view after transactions: largest
    notes first, remainder below 5 $ unrepresented (amounts like a 4 $
    rent cannot be paid in physical notes). A fresh player instead holds
    the exact official starting breakdown (see Player.banknotes).
    """
    remaining = max(int(amount), 0)
    result = {}
    for denom in BANKNOTE_DENOMINATIONS:
        count, remaining = divmod(remaining, denom)
        if count:
            result[denom] = count
    return result


def banknotes_view(player):
    """State view of a player's notes: the held inventory while it sums
    to current money (fresh game = exact official starting breakdown),
    otherwise the greedy change-making breakdown of current money."""
    held = player.banknotes
    if sum(d * n for d, n in held.items()) == player.money:
        return {str(d): n for d, n in held.items() if n}
    return {str(d): n for d, n in banknote_breakdown(player.money).items()}


class Player:
    def __init__(self, name):
        self.name = name
        self.position = 0
        self.money = STARTING_CASH
        self.properties = []
        self.mortgaged = set()
        self.in_jail = False
        self.jail_turns = 0
        self.get_out_of_jail_free = 0
        self.bankrupt = False
        # Held notes: exact official starting breakdown (sums to 3000).
        # pay()/receive() refresh it via bank change-making.
        self.banknotes = dict(STARTING_BANKNOTES)

    def is_mortgaged(self, prop_id):
        return prop_id in self.mortgaged

    def mortgage_property(self, prop_id):
        self.mortgaged.add(prop_id)

    def unmortgage_property(self, prop_id):
        self.mortgaged.discard(prop_id)

    def attempt_jail_escape(self, lang=None):
        # lang=None keeps legacy English for direct callers/tests; the game
        # passes its configured language.
        msgs = get_messages(normalize_lang(lang) if lang else "en")
        # A "get out of jail free" chance card is used up before skip-counting.
        if self.get_out_of_jail_free > 0:
            self.get_out_of_jail_free -= 1
            self.in_jail = False
            self.jail_turns = 0
            return True, msgs["jail_released_card"]
        self.jail_turns += 1
        if self.jail_turns >= 3:
            self.in_jail = False
            self.jail_turns = 0
            return True, msgs["jail_released_skip"]
        return False, msgs["jail_turn"].format(turn=self.jail_turns)

    def walk(self, steps, board_size):
        """make a walk over a board
        Args:
            steps: number of steps to move
            board_size: size of the board
        Returns:
            number of times crossed 0 point,
            position on board
        """
        if self.in_jail:
            return 0, self.position

        new_position = self.position + steps
        cross = new_position // board_size
        self.position = new_position % board_size

        return cross, self.position

    def _refresh_banknotes(self):
        # Bank makes change: held notes become the greedy breakdown of
        # the new balance (sub-5 $ remainder unrepresented).
        self.banknotes = banknote_breakdown(self.money)

    def pay(self, amount):
        """Deduct money unconditionally. May go negative; callers detect
        bankruptcy via money < 0 after the turn."""
        self.money -= amount
        self._refresh_banknotes()

    def receive(self, amount):
        self.money += amount
        self._refresh_banknotes()
