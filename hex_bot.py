"""Stateless tournament entry for the three-player Hex movement game."""

from collections import deque
from dataclasses import dataclass


MOVES = ("F", "B", "L", "R")
RISKY = ("F", "L", "R")
MODES = ("opponent", "own", "opponent_two", "collision", "configuration")


@dataclass(frozen=True)
class Config:
    version: int = 8
    fixed_side: str = "L"
    commitment: int = 100
    window: int = 25
    resistance: float = 0.43
    joint_resistance: float = 0.42
    collision_streak: int = 7
    negotiation: int = 30
    sharing_sides: int = 2
    forward_success: float = 0.75
    share_enter_margin: float = 0.02
    share_exit_margin: float = 0.15
    cooldown: int = 60
    clear_streak: int = 3
    reinvasion: int = 12
    scheduled: int = 500
    period_confidence: float = 0.82
    model_gain: float = 0.025
    model_min_count: int = 5
    model_window: int = 64
    model_validation: int = 12
    model_epoch: int = 24
    two_commitment: int = 0
    extension: int = 0
    max_extensions: int = 2
    release_clear: int = 8


# Selected by population minimax regret.
CONFIG = Config(version=9, window=60, negotiation=15, two_commitment=60, extension=24)


def payoffs(left, right):
    """Points for F, B, L, R against the given simultaneous opponent moves."""
    return (4 * (left != "F" and right != "F"), 2,
            3 * (left != "R"), 3 * (right != "L"))


def choose(values, order):
    return max(order, key=values.__getitem__)


def predicted_values(probabilities):
    clear, left_safe, right_safe = probabilities
    return {"F": 4 * clear, "B": 2, "L": 3 * left_safe, "R": 3 * right_safe}


def collision(action, left, right):
    if action == "F":
        return left == "F" or right == "F"
    if action == "L":
        return left == "R"
    if action == "R":
        return right == "L"
    return False


def simple(mine, left, right, config):
    if config.version == 0:
        return "F"
    if config.version == 1:
        return config.fixed_side
    n = len(mine)
    if n == 0:
        return "L" if config.version == 2 else "F"
    start = max(0, n - config.window) if config.version == 2 else 0
    size = n - start
    left_safe = size - left[start:].count("R")
    right_safe = size - right[start:].count("L")
    if config.version == 2:
        return choose({"L": 3 * left_safe, "R": 3 * right_safe, "B": 2 * size},
                      ("L", "R", "B"))
    clear = sum(a != "F" and b != "F" for a, b in zip(left, right))
    return choose({"F": 4 * clear, "L": 3 * left_safe, "R": 3 * right_safe, "B": 2 * size},
                  ("F", "L", "R", "B"))


def periods(bits, train, holdout, confidence):
    """Fit period on the training prefix. Return its lag and training accuracy."""
    training_bits = bits >> holdout
    best_accuracy = confidence
    best_period = 0
    for period in range(2, min(20, train // 3) + 1):
        comparisons = train - period
        mismatches = ((training_bits ^ (training_bits >> period))
                      & ((1 << comparisons) - 1)).bit_count()
        accuracy = 1 - mismatches / comparisons
        if accuracy > best_accuracy:
            best_accuracy, best_period = accuracy, period
    return best_period, min(0.99, best_accuracy)


def context_at(history, t):
    """Features for event t, using rounds strictly before t."""
    mine, left, right = history[t - 1]
    _, prior_left, prior_right = history[t - 2]
    left_hit = collision(left, right, mine)
    right_hit = collision(right, mine, left)
    # Event order is center clear, left clear, right clear.
    own = mine
    config = (mine, left, right)
    return (
        ((left, right), own, (prior_left, left, prior_right, right),
         (left_hit, right_hit), config),
        (left, own, (prior_left, left), left_hit, config),
        (right, own, (prior_right, right), right_hit, config),
    )


def fit_models(history, bits, config):
    """Fit and score predictors on disjoint, chronological slices."""
    n = len(history)
    holdout = config.model_validation
    train = min(config.model_window, n - holdout - 2)
    if train < 2 * holdout:
        return (None, None, None)
    end = n - holdout
    mask = (1 << train) - 1
    base = [(((b >> holdout) & mask).bit_count() + 0.5) / (train + 1)
            for b in bits]
    outcomes = [(b & ((1 << holdout) - 1)).bit_count() for b in bits]
    errors = [o * (1 - p) ** 2 + (holdout - o) * p ** 2 for o, p in zip(outcomes, base)]
    best_errors = [score - holdout * config.model_gain for score in errors]
    models = [None, None, None]

    for k, event_bits in enumerate(bits):
        lag, accuracy = periods(event_bits, train, holdout, config.period_confidence)
        if lag:
            errors_at_lag = ((event_bits ^ (event_bits >> lag))
                             & ((1 << holdout) - 1)).bit_count()
            loss = errors_at_lag * accuracy ** 2 + (holdout - errors_at_lag) * (1 - accuracy) ** 2
            if loss < best_errors[k]:
                best_errors[k] = loss
                models[k] = ("period", lag, accuracy)

    if config.version < 8:
        return tuple(models)

    # Each event is modeled from paired rounds, including the joint center event.
    counts = [[{} for _ in MODES] for _ in RISKY]
    for t in range(end - train, end):
        features = context_at(history, t)
        index = n - 1 - t
        for k, keys in enumerate(features):
            y = (bits[k] >> index) & 1
            for group, key in zip(counts[k], keys):
                pair = group.get(key)
                if pair is None:
                    group[key] = [1, y]
                else:
                    pair[0] += 1
                    pair[1] += y

    loss = [[0.0] * len(MODES) for _ in RISKY]
    used = [[0] * len(MODES) for _ in RISKY]
    for t in range(end, n):
        features = context_at(history, t)
        index = n - 1 - t
        for k, keys in enumerate(features):
            y = (bits[k] >> index) & 1
            for j, key in enumerate(keys):
                count, hits = counts[k][j].get(key, (0, 0))
                p = base[k]
                if count >= config.model_min_count:
                    p = (hits + 2 * p) / (count + 2)
                    used[k][j] += 1
                loss[k][j] += (p - y) ** 2

    for k in range(3):
        for j, model_loss in enumerate(loss[k]):
            if used[k][j] >= holdout // 2 and model_loss < best_errors[k]:
                best_errors[k] = model_loss
                models[k] = ("conditional", j, counts[k][j])
    return tuple(models)


def forecast(history, bits, models, window, min_count):
    n = len(history)
    width = min(n, window)
    mask = (1 << width) - 1
    probabilities = [((b & mask).bit_count() + 0.5) / (width + 1) for b in bits]
    features = None
    for k, model in enumerate(models):
        if model is None:
            continue
        kind, index, estimate = model
        if kind == "period":
            event = (bits[k] >> (index - 1)) & 1
            probabilities[k] = estimate if event else 1 - estimate
        else:
            if features is None:
                features = context_at(history, n)
            count, hits = estimate.get(features[k][index], (0, 0))
            if count >= min_count:
                probabilities[k] = (hits + 2 * probabilities[k]) / (count + 2)
    return probabilities


class Strategy:
    """Per-subgame reconstruction. An entry point creates a new instance per call."""

    def __init__(self, config, track=False):
        self.config = config
        self.history = []
        self.bits = [0, 0, 0]
        self.recent = deque()
        self.left_f = 0
        self.right_f = 0
        self.our_f = 0
        self.our_hits = 0
        self.clear_run = 0
        self.collision_run = 0
        self.phase = "claim"
        self.start = 0
        self.duration = config.commitment
        self.cooldown_until = 0
        self.scheduled_used = False
        self.side = "L"
        self.shared = False
        self.ownership = False
        self.fit_anchor = -1
        self.models = (None, None, None)
        self.events = [] if track else None

    def log(self, label, detail=None):
        if self.events is not None:
            self.events.append((len(self.history), label, detail))

    def observe(self, mine, left, right):
        self.history.append((mine, left, right))
        lf, rf, own = left == "F", right == "F", mine == "F"
        clear = not (lf or rf)
        hit = own and not clear
        self.bits[0] = (self.bits[0] << 1) | clear
        self.bits[1] = (self.bits[1] << 1) | (left != "R")
        self.bits[2] = (self.bits[2] << 1) | (right != "L")
        if len(self.recent) == self.config.window:
            old_l, old_r, old_f, old_hit = self.recent.popleft()
            self.left_f -= old_l
            self.right_f -= old_r
            self.our_f -= old_f
            self.our_hits -= old_hit
        self.recent.append((lf, rf, own, hit))
        self.left_f += lf
        self.right_f += rf
        self.our_f += own
        self.our_hits += hit
        self.clear_run = self.clear_run + 1 if clear else 0
        self.collision_run = self.collision_run + 1 if hit else 0
        self.advance()

    def frequencies(self):
        width = len(self.recent)
        mask = (1 << width) - 1
        return tuple((b & mask).bit_count() / width for b in self.bits)

    def resistors(self, split=False):
        n = len(self.recent)
        threshold = self.config.resistance * n
        left = self.left_f >= threshold
        right = self.right_f >= threshold
        if split and not (left or right):
            left = self.left_f >= threshold / 2
            right = self.right_f >= threshold / 2
        return left, right

    def enter(self, phase, detail=None):
        self.phase = phase
        self.start = len(self.history)
        self.log(phase, detail)

    def concede(self, reason):
        self.cooldown_until = len(self.history) + self.config.cooldown
        self.enter("exploit", reason)

    def negotiate(self, left_resists, reason):
        self.side = "L" if left_resists else "R"
        self.shared = False
        cycle = self.config.sharing_sides + 1
        self.duration = ((self.config.negotiation + cycle - 1) // cycle) * cycle
        self.enter("share", (self.side, reason))

    def reinvade(self, reason):
        n = len(self.history)
        self.duration = max(3, min(self.config.reinvasion, (1000 - n) // 10))
        self.ownership = False
        self.enter("reinvade", reason)

    def evaluate_sharing(self, begin, end):
        cycle = self.config.sharing_sides + 1
        forward_count = forward_wins = lateral_wins = points = 0
        occupant_regular = occupant_reserved = 0
        for t in range(begin, end):
            mine, left, right = self.history[t]
            scheduled = "F" if (t - self.start + 1) % cycle == 0 else self.side
            values = payoffs(left, right)
            points += values[MOVES.index(mine)]
            occupant_forward = (left if self.side == "L" else right) == "F"
            if scheduled == "F":
                forward_count += 1
                forward_wins += mine == "F" and values[0] == 4
                occupant_reserved += occupant_forward
            else:
                lateral_wins += mine == scheduled and values[MOVES.index(scheduled)] == 3
                occupant_regular += occupant_forward
        width = end - begin
        lateral_count = width - forward_count
        rate = forward_wins / forward_count
        contrast = occupant_regular / lateral_count - occupant_reserved / forward_count
        return points / width, rate, lateral_wins / lateral_count, contrast

    def advance(self):
        cfg = self.config
        n = len(self.history)
        age = n - self.start
        if self.phase in ("claim", "reinvade"):
            if age < self.duration:
                return
            clear, left_safe, right_safe = self.frequencies()
            strength = self.our_hits / max(1, self.our_f)
            established = 0.07 if self.ownership else 0.0
            unprofitable = (1 - clear >= cfg.joint_resistance + established
                            and strength >= cfg.joint_resistance + established
                            and 4 * clear + 0.12 < max(2, 3 * left_safe, 3 * right_safe))
            if unprofitable or self.collision_run >= cfg.collision_streak:
                left, right = self.resistors(split=True)
                if self.phase == "reinvade" and not self.ownership:
                    self.log("reinvasion_result", False)
                if cfg.version >= 5 and left != right and n >= self.cooldown_until and n < 900:
                    self.negotiate(left, "resistance")
                else:
                    self.concede("resistance")
            elif not self.ownership and clear >= 0.80:
                self.ownership = True
                self.log("ownership", self.phase)
                if self.phase == "reinvade":
                    self.log("reinvasion_result", True)
            return
        if self.phase == "share":
            cycle = cfg.sharing_sides + 1
            if age < self.duration or (age - self.duration) % cycle:
                return
            begin = self.start if not self.shared else max(self.start, n - 4 * cycle)
            score, forward, lateral, adaptation = self.evaluate_sharing(begin, n)
            _, left_safe, right_safe = self.frequencies()
            alternative = max(2, 3 * left_safe, 3 * right_safe)
            required = alternative + (-cfg.share_exit_margin if self.shared else cfg.share_enter_margin)
            profitable = score >= required
            if not self.shared and lateral == 1.0:
                # The economic floor changes with the number of lateral slots only
                # when the available alternative falls below a guaranteed side.
                break_even = (cycle * alternative - 3 * cfg.sharing_sides) / 4
                bound = max(0, min(1, break_even + cfg.forward_success - 0.75))
                profitable = profitable and forward >= bound
            if profitable:
                if not self.shared:
                    self.log("negotiation_success", (score, forward, lateral, adaptation))
                    self.shared = True
            else:
                tag = "negotiation_exit" if self.shared else "negotiation_failure"
                self.log(tag, (score, forward, lateral, adaptation))
                self.concede(tag)
            return
        if cfg.version < 7 or n < self.cooldown_until or n >= 920:
            return
        if not self.scheduled_used and cfg.scheduled <= n <= cfg.scheduled + 60:
            self.scheduled_used = True
            left, right = self.resistors()
            if left != right:
                self.negotiate(left, "scheduled")
                return
            if not (left or right):
                self.reinvade("scheduled")
                return
        if self.clear_run == cfg.clear_streak:
            # Preserve brief periodic openings for the predictor rather than
            # committing through the next known occupied slot.
            check = min(n, max(cfg.window, 45))
            lag, _ = periods(self.bits[0], check, 0, cfg.period_confidence)
            if not lag or (self.bits[0] & ((1 << lag) - 1)).bit_count() == lag:
                self.reinvade("clear_streak")

    def select(self):
        if self.phase in ("claim", "reinvade"):
            return "F"
        n = len(self.history)
        cfg = self.config
        if self.phase == "share":
            return "F" if (n - self.start + 1) % (cfg.sharing_sides + 1) == 0 else self.side
        if cfg.version >= 6:
            anchor = n - n % cfg.model_epoch
            if self.fit_anchor != anchor:
                # At a given anchor these values depend only on the same prefix.
                elapsed = n - anchor
                self.models = fit_models(self.history[:anchor],
                                         [b >> elapsed for b in self.bits], cfg)
                self.fit_anchor = anchor
            probabilities = forecast(self.history, self.bits, self.models, cfg.window,
                                     cfg.model_min_count)
        else:
            probabilities = self.frequencies()
        left, right = self.resistors()
        order = ("F", "R", "L", "B") if right and not left else ("F", "L", "R", "B")
        return choose(predicted_values(probabilities), order)


class StrategyV9(Strategy):
    """Evidence-based opening extensions and attempts to take a newly clear center."""

    def __init__(self, config, track=False):
        super().__init__(config, track)
        self.extensions = 0

    def improving_resistance(self):
        # Require a sustained reduction from each recent blocker while we
        # continued playing F. An isolated side move supplies little evidence.
        recent = self.history[-24:]
        if len(recent) < 24 or any(m != "F" for m, _, _ in recent):
            return False
        for seat in (1, 2):
            before = sum(r[seat] == "F" for r in recent[:12])
            after = sum(r[seat] == "F" for r in recent[12:])
            if before >= 6 and (before - after < 4 or after > 7):
                return False
        return (sum(l == "F" or r == "F" for _, l, r in recent[:12])
                - sum(l == "F" or r == "F" for _, l, r in recent[12:]) >= 3)

    def sustainable_clear(self, threshold):
        if self.clear_run < threshold:
            return False
        # A reliable rhythm with occupied slots calls for individual probes.
        width = min(len(self.history), 64)
        lag, accuracy = periods(self.bits[0], width, 0, 0.94)
        return (not lag or accuracy < 0.97
                or (self.bits[0] & ((1 << lag) - 1)).bit_count() == lag)

    def negotiate(self, left_resists, reason):
        if self.phase == "reinvade":
            self.concede("failed_reacquisition")
            return
        super().negotiate(left_resists, reason)

    def advance(self):
        cfg = self.config
        n = len(self.history)
        age = n - self.start
        if self.phase == "claim":
            both = all(self.resistors())
            limit = cfg.two_commitment if both and cfg.two_commitment else cfg.commitment
            if n < limit or n < self.duration and self.extensions:
                return
            checkpoint = self.duration if self.extensions else limit
            self.duration = checkpoint
            if (n == checkpoint and cfg.extension
                    and self.extensions < cfg.max_extensions and self.improving_resistance()):
                self.extensions += 1
                self.duration = n + cfg.extension
                self.log("extension", self.duration)
                return
        if self.phase == "share" and self.shared:
            width = min(24, age)
            clear = (self.bits[0] & ((1 << width) - 1)).bit_count()
            fresh_opening = self.sustainable_clear(cfg.release_clear)
            if fresh_opening or (width == 24 and clear >= 22):
                width = cfg.release_clear if fresh_opening else width
                recent = self.history[-width:]
                forward_value = 4 * sum(l != "F" and r != "F" for _, l, r in recent)
                sharing_value = sum(payoffs(l, r)[MOVES.index(m)] for m, l, r in recent)
                if forward_value > sharing_value + 0.15 * width:
                    self.reinvade("sharing_center_clear")
                    return
        if self.phase == "exploit" and n < 960:
            # A fresh clear streak bypasses stale long-window frequency estimates.
            # After a failed probe the inherited cooldown prevents rapid retries.
            if n >= self.cooldown_until and self.sustainable_clear(cfg.clear_streak):
                self.reinvade("center_regime_change")
            return
        super().advance()


def strategy_for(config, track=False):
    cls = StrategyV9 if config.version >= 9 else Strategy
    return cls(config, track)


def move(mine: list[str], left: list[str], right: list[str]) -> str:
    """Tournament entry point. Each call reconstructs its own local state."""
    if CONFIG.version <= 3:
        return simple(mine, left, right, CONFIG)
    strategy = strategy_for(CONFIG)
    for previous in zip(mine, left, right):
        strategy.observe(*previous)
    return strategy.select()
