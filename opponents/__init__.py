"""Seeded opponent fixtures for Hex tournaments."""

from dataclasses import dataclass
from random import Random

from hex_bot import Config, MOVES, Strategy, collision, strategy_for


@dataclass(frozen=True)
class Bot:
    name: str
    category: str
    kind: str
    args: tuple = ()


def variant(name, config):
    return Bot(name, "submission variants", "variant", (config,))


def fixed(action, name=None):
    return Bot(name or f"Always {action}", "hardcoded forward" if action == "F" else
               "static lateral/back", "fixed", (action,))


def weighted(name, weights):
    return Bot(name, "random", "weighted", (weights,))


def cycle(pattern):
    return Bot(f"Cycle {pattern}", "periodic", "cycle", (pattern,))


def ev_move(left, right, window=None, allow_forward=True, decay=None):
    if not left:
        return "F" if allow_forward else "L"
    count = min(len(left), window) if window else len(left)
    left, right = left[-count:], right[-count:]
    if decay is None:
        scores = [4 * sum(a != "F" and b != "F" for a, b in zip(left, right)),
                  2 * count, 3 * (count - left.count("R")),
                  3 * (count - right.count("L"))]
    else:
        weight, scores = 1.0, [0.0] * 4
        for a, b in zip(reversed(left), reversed(right)):
            scores[0] += 4 * weight * (a != "F" and b != "F")
            scores[1] += 2 * weight
            scores[2] += 3 * weight * (a != "R")
            scores[3] += 3 * weight * (b != "L")
            weight *= decay
    order = (0, 2, 3, 1) if allow_forward else (2, 3, 1)
    return MOVES[max(order, key=scores.__getitem__)]


def phase_anchor(foe, sizes, confirmation_rounds):
    """Recognize a single reserved F slot surrounded by a consistent side."""
    for period in sizes:
        width = period * confirmation_rounds
        if len(foe) < width:
            continue
        block = foe[-period:]
        if block.count("F") == 1 and (block.count("L") == period - 1
                                      or block.count("R") == period - 1):
            if foe[-width:] == block * confirmation_rounds:
                return block[0]
    return None


class Agent:
    """A fresh instance per seat in the simulator; only completed moves are recorded."""

    def __init__(self, spec, seed):
        self.spec = spec
        self.rng = Random(seed)
        self.policy = getattr(self, spec.kind)
        self.engine = None
        self.clear_total = 0
        if spec.kind == "variant":
            cfg = spec.args[0]
            if cfg.version >= 4:
                self.engine = strategy_for(cfg, track=True)
        elif spec.kind == "predictive":
            self.engine = Strategy(spec.args[0], track=False)
            self.engine.phase = "exploit"
            self.engine.cooldown_until = 10**9

    def observe(self, mine, left, right):
        if self.engine is not None:
            self.engine.observe(mine, left, right)
        if self.spec.kind == "variant":
            self.clear_total += left != "F" and right != "F"

    def decide(self, mine, left, right):
        return self.policy(mine, left, right, *self.spec.args)

    def variant(self, mine, left, right, cfg):
        if self.engine is not None:
            return self.engine.select()
        if cfg.version == 0:
            return "F"
        if cfg.version == 1:
            return cfg.fixed_side
        n = len(mine)
        if not n:
            return "L" if cfg.version == 2 else "F"
        if cfg.version == 2:
            return ev_move(left, right, cfg.window, allow_forward=False)
        values = (4 * self.clear_total, 2 * n, 3 * (n - left.count("R")),
                  3 * (n - right.count("L")))
        return MOVES[max((0, 2, 3, 1), key=values.__getitem__)]

    def fixed(self, mine, left, right, action):
        return action

    def weighted(self, mine, left, right, weights):
        return self.rng.choices(MOVES, weights, k=1)[0]

    def cycle(self, mine, left, right, pattern):
        return pattern[len(mine) % len(pattern)]

    def switch(self, mine, left, right):
        if not mine:
            return "F"
        if not collision(mine[-1], left[-1], right[-1]):
            return mine[-1]
        return MOVES[(MOVES.index(mine[-1]) + 1) % 4]

    def repeat_success(self, mine, left, right):
        if mine and not collision(mine[-1], left[-1], right[-1]):
            return mine[-1]
        options = [action for action in MOVES if not mine or action != mine[-1]]
        return self.rng.choice(options)

    def toward(self, mine, left, right, window):
        if not mine:
            return "F"
        return "L" if left[-window:].count("F") >= right[-window:].count("F") else "R"

    def decay_forward(self, mine, left, right, window):
        if not mine:
            return "F"
        attempts = sum(a == "F" for a in mine[-window:])
        hits = sum(a == "F" and (b == "F" or c == "F")
                   for a, b, c in zip(mine[-window:], left[-window:], right[-window:]))
        chance = max(0.06, 0.95 - 1.1 * hits / max(1, attempts))
        return "F" if self.rng.random() < chance else ev_move(left, right, 20, False)

    def ev(self, mine, left, right, window, decay):
        return ev_move(left, right, window, decay=decay)

    def predictive(self, mine, left, right, cfg):
        return self.engine.select() if mine else "F"

    def commit(self, mine, left, right, rounds):
        return "F" if len(mine) < rounds else ev_move(left, right, 24)

    def until_hits(self, mine, left, right, limit, minimum):
        n = len(mine)
        if n < max(limit, minimum):
            return "F"
        # A single scan checks whether the first run of consecutive collisions
        # has occurred while this fixture was still claiming ownership.
        if mine[-1] == "F" and "L" not in mine and "R" not in mine and "B" not in mine:
            hits = all(mine[t] == "F" and (left[t] == "F" or right[t] == "F")
                       for t in range(n - limit, n))
            if not hits:
                return "F"
        return ev_move(left, right, 24, allow_forward=False)

    def cooperator(self, mine, left, right, resolve, confirmation_rounds):
        if len(mine) < resolve:
            return "F"
        l_slot = phase_anchor(left, (3, 4, 2), confirmation_rounds)
        r_slot = phase_anchor(right, (3, 4, 2), confirmation_rounds)
        if l_slot == "F" or r_slot == "F":
            return ev_move(left, right, 18, allow_forward=False)
        return "F"

    def reclaim(self, mine, left, right, initial, cadence):
        n = len(mine)
        if n < initial or n % cadence < 8:
            return "F"
        return ev_move(left, right, 28)

    def change(self, mine, left, right, first, second):
        action = first if len(mine) < 500 else second
        return action if action != "EV" else ev_move(left, right, 24)


POOL = (
    *(fixed(a) for a in MOVES),
    weighted("Uniform", (1, 1, 1, 1)),
    weighted("Forward biased", (7, 1, 1, 1)),
    weighted("Lateral biased", (1, 0.5, 4, 4)),
    weighted("Left-biased mix", (2, 1, 6, 1)),
    weighted("Right-biased mix", (1, 3, 1, 5)),
    weighted("Forward/back mix", (5, 5, 1, 1)),
    *(cycle(s) for s in ("FL", "FR", "LLF", "RRF", "FFL", "LRLFFBRLF",
                        "FRRBLFLBRLFRBLLRFRB")),
    Bot("Switch after collision", "reactive", "switch"),
    Bot("Repeat on success", "reactive", "repeat_success"),
    Bot("Toward forward opponent", "reactive", "toward", (25,)),
    Bot("Decay forward aggression", "reactive", "decay_forward", (20,)),
    *(Bot(f"EV {w or 'full'}", "adaptive EV", "ev", (w, None))
      for w in (None, 8, 24, 60)),
    Bot("EV decay", "adaptive EV", "ev", (75, 0.93)),
    Bot("Conditional EV", "predictive", "predictive", (Config(version=8),)),
    Bot("Period-aware EV", "predictive", "predictive", (Config(version=6),)),
    *(Bot(f"Commit {n}", "finite forward", "commit", (n,))
      for n in (10, 25, 50, 100, 250)),
    Bot("Commit through 8 collisions", "finite forward", "until_hits", (8, 12)),
    Bot("Commit through 22 collisions", "finite forward", "until_hits", (22, 25)),
    Bot("Sharing recognizer", "cooperation", "cooperator", (0, 2)),
    Bot("Delayed sharing recognizer", "cooperation", "cooperator", (40, 3)),
    Bot("Contests forward", "strategic", "reclaim", (220, 63)),
    Bot("Reacquisition opponent", "strategic", "reclaim", (20, 125)),
    Bot("Half F then B", "strategic", "change", ("F", "B")),
    Bot("Half L then F", "strategic", "change", ("L", "F")),
    Bot("Half F then EV", "strategic", "change", ("F", "EV")),
    variant("Aggressive copy", Config(version=7, commitment=50)),
    variant("Predictive copy", Config(version=8, commitment=25)),
)
BY_NAME = {bot.name: bot for bot in POOL}
