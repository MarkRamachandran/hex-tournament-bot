"""Paired follow-up benchmarks for the submitted Hex bot."""

import argparse
import itertools
import json
import random
import statistics
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from backtester import ROUNDS, play, seed_of
from hex_bot import Config, Strategy
from opponents import Agent, Bot, BY_NAME, ev_move, phase_anchor, variant
from optimize import ENTRY, aggregate, dump_csv
from report import game_key, group

CONFIG = Config(version=6, commitment=10, window=60, negotiation=15)


class NoSharing(Strategy):
    def negotiate(self, left_resists, reason):
        self.concede("sharing disabled")


class BenchmarkAgent(Agent):
    def __init__(self, bot, seed, no_sharing=False):
        super().__init__(bot, seed)
        if no_sharing and bot.name == ENTRY:
            self.engine = NoSharing(bot.args[0], track=True)

    def finite_claim(self, mine, left, right, duration, release):
        if len(mine) < duration:
            return "F"
        return ev_move(left, right, 24, allow_forward=release == "EV")

    def skeptical(self, mine, left, right):
        if len(mine) < 40:
            return "F"
        if any(phase_anchor(history, (3, 4, 2), 2) == "F" for history in (left, right)):
            return "F"
        return ev_move(left, right, 40)


def run(trio, seed, no_sharing=False, trace=False):
    with patch("backtester.Agent", lambda bot, key: BenchmarkAgent(bot, key, no_sharing)):
        return play(trio, seed, focus_name=ENTRY, trace=trace)


def finite_claim(duration, release="EV"):
    mode = "adaptive EV" if release == "EV" else "guaranteed exit"
    return Bot(f"Claim {duration} then {mode}", "finite forward", "finite_claim", (duration, release))


def configuration(name, original):
    if name == "V6 without sharing":
        return CONFIG, True
    if name == "V6 submitted":
        return CONFIG, False
    if name.startswith("V6 claim "):
        return replace(CONFIG, commitment=int(name.split()[-1])), False
    if name == "V8 default":
        return Config(), False
    if name == "V8 tuned":
        return Config(**original["configs"]["V8 tuned"]), False
    if name == "V3 EV":
        return Config(version=3), False
    if name == "Always F":
        return Config(version=0), False
    raise KeyError(name)


def pair_aggregate(rows, a, b, name, key=game_key):
    original = {key(row): row["points"] for row in rows if row["label"] == a}
    other = {key(row): row["points"] for row in rows if row["label"] == b}
    assert original.keys() == other.keys()
    diffs = [other[k] - value for k, value in original.items()]
    return dict(group=name, games=len(diffs), v6_average=statistics.fmean(original.values()),
                comparison_average=statistics.fmean(other.values()),
                difference=statistics.fmean(diffs), comparison_wins=sum(x > 0 for x in diffs),
                v6_wins=sum(x < 0 for x in diffs), ties=sum(x == 0 for x in diffs))


def cached_comparisons(data):
    sensitivity = group(data["sensitivity"],
                        lambda r: [int(r["population"].split("%")[0])]
                        if r["label"] in ("Selected", "Always F") else [])
    forward = []
    for level, rows in sorted(sensitivity.items()):
        result = pair_aggregate(rows, "Selected", "Always F", level,
                                key=lambda row: (row["population"], *row["opponents"]))
        forward.append(result)

    confirmation = [row for row in data["confirm"]
                    if row["label"] in ("V6 tuned", "V8 + Conditional models")]
    by_category = group(confirmation, lambda r: set(r["categories"]))
    categories = [pair_aggregate(confirmation, "V6 tuned", "V8 + Conditional models", "Overall")]
    categories.extend(pair_aggregate(rows, "V6 tuned", "V8 + Conditional models", cat)
                      for cat, rows in sorted(by_category.items(), key=lambda pt: pt[0]))
    by_pair = group(confirmation, lambda r: [(r["population"], *row_pair(r))])
    largest = [pair_aggregate(rows, "V6 tuned", "V8 + Conditional models", " / ".join(pair))
               for pair, rows in sorted(by_pair.items())]
    by_field = group(confirmation, lambda r: [r["population"]])
    fields = [pair_aggregate(rows, "V6 tuned", "V8 + Conditional models", field)
              for field, rows in sorted(by_field.items())]
    return forward, categories, largest, fields


def row_pair(row):
    return tuple(sorted(row["opponents"]))


def make_cases():
    from optimize import population, HOLDOUT, CONFIRM
    cases = []
    for scope, pools, seeds in (("held-out", HOLDOUT, (6901, 9743)),
                                ("confirmation", CONFIRM, (25121, 67191))):
        for title, names in pools.items():
            for a, b in itertools.combinations(population(names), 2):
                for seed in seeds:
                    cases.append(((None, a, b), seed, scope, title))
    return cases


def compare_cases(job):
    label, cfg, no_sharing, cases = job
    result_rows = []
    for seats, seed, scope, title in cases:
        trio = tuple(variant(ENTRY, cfg) if bot is None else bot for bot in seats)
        result = run(trio, seed, no_sharing)
        row = dict(result.focus)
        row.update(label=label, seed=seed, scope=scope, population=title,
                   opponents=tuple(bot.name for bot in seats if bot is not None))
        result_rows.append(row)
    return result_rows


def free_center_after(trace, focus, duration):
    """First round with candidate alone in the center after the claim expires."""
    for row in trace[duration:]:
        if row[1 + focus] == "F" and row[4 + focus] == 4:
            return row[0]
    return None


def claimant_games(job):
    duration, release, third, config, seed = job
    claimant = finite_claim(duration, release)
    scores = []
    for seats in itertools.permutations((variant(ENTRY, config), claimant, third)):
        result = run(seats, seed, trace=True)
        focus = result.names.index(ENTRY)
        rival = result.names.index(claimant.name)
        rows = result.trace
        scores.append(dict(duration=duration, release=release, third=third.name, seed=seed,
                           config_claim=config.commitment, seat=focus, points=result.totals[focus],
                           rival_points=result.totals[rival],
                           candidate_reclaim=free_center_after(rows, focus, duration),
                           late_rival_f=sum(r[1 + rival] == "F" for r in rows[duration:]) /
                           (ROUNDS - duration),
                           early_clashes=sum(r[1 + focus] == r[1 + rival] == "F"
                                             for r in rows[:duration])))
    return scores


def claimant_grid(pool):
    third = ("Always B", "EV 24", "Conditional EV")
    seeds = (4150, 5167)
    settings = (CONFIG, replace(CONFIG, commitment=25), replace(CONFIG, commitment=50))
    jobs = [(d, release, BY_NAME[bot], cfg, seed)
            for d in (15, 25, 50, 100, 250) for release in ("exit", "EV")
            for bot in third for cfg in settings for seed in seeds]
    rows = [row for batch in pool.map(claimant_games, jobs) for row in batch]
    grouped = group(rows, lambda r: [(r["duration"], r["release"], r["third"], r["config_claim"])])
    summary = []
    for (duration, release, third, claim), games in sorted(grouped.items()):
        retakes = [r["candidate_reclaim"] for r in games if r["candidate_reclaim"] is not None]
        summary.append(dict(duration=duration, release=release, third=third, commitment=claim,
                            games=len(games), average=statistics.fmean(r["points"] for r in games),
                            rival_average=statistics.fmean(r["rival_points"] for r in games),
                            candidate_reclaimed=len(retakes),
                            mean_first_clear_f=statistics.fmean(retakes) if retakes else None,
                            rival_post_claim_f=statistics.fmean(r["late_rival_f"] for r in games)))
    return rows, summary


ADVERSARIAL = (
    finite_claim(15), finite_claim(25), finite_claim(50), finite_claim(100), finite_claim(250),
    BY_NAME["Conditional EV"], BY_NAME["Predictive copy"], BY_NAME["Aggressive copy"],
    BY_NAME["Contests forward"], BY_NAME["Commit through 22 collisions"],
    Bot("Sharing skeptic", "strategic", "skeptical"),
    BY_NAME["Always F"],
)
SEEDS = (37199, 17231, 60897, 94477)
CANDIDATES = ("V6 submitted", "V6 without sharing", "V6 claim 25", "V6 claim 50", "V6 claim 100",
              "V8 default", "V8 tuned", "V3 EV", "Always F")


def adversarial_games(job):
    label, config, no_sharing, seed = job
    order = [*ADVERSARIAL, None]
    random.Random(seed_of(seed, "adversarial seat order")).shuffle(order)
    totals = dict.fromkeys((bot.name if bot is not None else ENTRY for bot in order), 0)
    focus = []
    for triple in itertools.combinations(order, 3):
        if (label is None) != (None not in triple):
            continue
        trio = tuple(variant(ENTRY, config) if bot is None else bot for bot in triple)
        match = run(trio, seed, no_sharing)
        for name, score in zip(match.names, match.totals):
            totals[name] += score
        if match.focus:
            focus.append(match.focus)
    return label, seed, totals, focus


def adversarial(pool, original):
    cached = {seed: scores for _, seed, scores, _ in pool.map(adversarial_games,
              [(None, None, False, seed) for seed in SEEDS])}
    jobs = [(name, *configuration(name, original), seed)
            for name in CANDIDATES for seed in SEEDS]
    results = []
    for label, seed, added, focus in pool.map(adversarial_games, jobs):
        scores = {name: score + added[name] for name, score in cached[seed].items()}
        results.append(dict(strategy=label, seed=seed, own_games=len(focus), all_trios=286,
                            rank=1 + sum(score > scores[ENTRY] for score in scores.values()),
                            leader=max(scores, key=scores.get), total=scores[ENTRY],
                            **aggregate(focus)))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--out", type=Path, default=Path("results"))
    args = parser.parse_args()
    base = json.loads((args.out / "experiments.json").read_text())
    forward, categories, pair_deltas, fields = cached_comparisons(base)
    print("Recomputed archived comparisons from game records", flush=True)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        cases = make_cases()
        sharing_rows = [row for batch in pool.map(compare_cases, [
            (label, *configuration(label, base), cases)
            for label in ("V6 submitted", "V6 without sharing")]) for row in batch]
        original = {game_key(row): row["points"] for row in [*base["heldout"], *base["confirm"]]
                    if row["label"] == "V6 tuned"}
        assert all(original[game_key(row)] == row["points"] for row in sharing_rows
                   if row["label"] == "V6 submitted")
        no_sharing = [pair_aggregate(sharing_rows, "V6 submitted", "V6 without sharing", "Pooled")]
        no_sharing.extend(pair_aggregate(rows, "V6 submitted", "V6 without sharing", label)
                          for label, rows in group(sharing_rows, lambda r: [r["scope"]]).items())
        no_sharing.extend(pair_aggregate(rows, "V6 submitted", "V6 without sharing", label)
                          for label, rows in group(sharing_rows, lambda r: [r["population"]]).items())
        print("Validated baseline parity and ran the negotiation ablation", flush=True)
        claimant_rows, claimant = claimant_grid(pool)
        print(f"Ran {len(claimant_rows)} claimant subgames across all seat permutations", flush=True)
        stress = adversarial(pool, base)
        print(f"Scored {len(stress)} complete adversarial round robins", flush=True)

    for name, rows in (("always_f", forward), ("v8_categories", categories), ("v8_pairs", pair_deltas),
                       ("v8_fields", fields), ("no_sharing", no_sharing), ("claimants", claimant),
                       ("claimants_raw", claimant_rows), ("adversarial", stress)):
        dump_csv(args.out / f"followup_{name}.csv", rows)


if __name__ == "__main__":
    main()
