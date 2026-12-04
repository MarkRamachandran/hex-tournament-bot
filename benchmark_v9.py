"""Matched commitment sweep and population-level regret for Hex V9."""

import csv
import itertools
import json
import statistics
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from pathlib import Path

from followup import ADVERSARIAL, BenchmarkAgent, finite_claim
from hex_bot import Config
from opponents import BY_NAME, Bot, ev_move, collision
from optimize import HOLDOUT, CONFIRM, dump_csv, exact_tournaments
import optimize
import backtester

OUT = Path("results")
DURATIONS = (10, 25, 50, 60, 75, 100, 125, 150, 175, 200, 225, 250)
BASE = Config(window=60, negotiation=15)


class Agent(BenchmarkAgent):
    def sequential_exit(self, mine, left, right):
        n = len(mine)
        if n < 16:
            return "F"
        # Require repeated observed center conflicts before yielding.
        collisions = sum(a == "F" or b == "F" for a, b in zip(left[-36:], right[-36:]))
        target = min(22, 7 + n // 15)
        if n < 175 and collisions < target:
            return "F"
        return ev_move(left, right, 36)

    def opportunity(self, mine, left, right):
        n = len(mine)
        if n < 48 or n % 137 < 9:
            return "F"
        if mine[-1] == "F" and not collision(mine[-1], left[-1], right[-1]):
            return "F"
        if all(a != "F" and b != "F" for a, b in zip(left[-4:], right[-4:])):
            return "F"
        return ev_move(left, right, 16, allow_forward=False)

    def change_detector(self, mine, left, right):
        n = len(mine)
        if n < 80:
            return "F"
        width = 8 if ev_move(left, right, 10) != ev_move(left, right, 50) else 42
        return ev_move(left, right, width, allow_forward=not 420 <= n < 560)

    def backoff(self, mine, left, right):
        n = len(mine)
        if n < 70:
            return "F"
        if n % 160 < 15 and self.rng.random() < 0.85:
            return "F"
        if self.rng.random() < 0.08:
            return self.rng.choice(("L", "R"))
        return ev_move(left, right, 25)


NEW = (
    Bot("Sequential exit", "new adaptive", "sequential_exit"),
    Bot("Opportunistic claimant", "new adaptive", "opportunity"),
    Bot("Change-point claimant", "new adaptive", "change_detector"),
    Bot("Jittered reclaim", "new adaptive", "backoff"),
)
ORIGINAL_SPEC = optimize.spec
EXTRAS = {bot.name: bot for bot in (*ADVERSARIAL, *NEW)}


def spec(name):
    return EXTRAS[name] if name in EXTRAS else ORIGINAL_SPEC(name)


def cases():
    result = {f"V{v} {n}": replace(BASE, version=v, commitment=n)
              for v in (6, 8, 9) for n in DURATIONS}
    for n, two, extra in itertools.product((60, 100, 150), (25, 60), (0, 24)):
        result[f"V9 {n}/{two} +{extra}"] = replace(
            BASE, version=9, commitment=n, two_commitment=two, extension=extra)
    for n in (60, 100, 150):
        result[f"V9 {n} +24"] = replace(BASE, version=9, commitment=n, extension=24)
    return result


def populations():
    names = [bot.name for bot in ADVERSARIAL]
    new = [bot.name for bot in NEW]
    return {**HOLDOUT, **CONFIRM, "adversarial original": tuple(names),
            "adversarial novel": tuple(names[i] for i in (0, 2, 3, 5, 7, 9, 11)) + tuple(new),
            "novel strategy shifts": tuple(names[i] for i in (1, 4, 6, 8, 10)) + tuple(new)
            + ("Half F then B", "Half L then F")}


def main():
    backtester.Agent = Agent
    optimize.spec = spec
    configurations = cases()
    groups = populations()
    # Screen all settings with one seed, then repeat the complete matrix on a
    # different seed, which also changes stochastic opponent trajectories.
    all_tables = []
    with ProcessPoolExecutor(max_workers=2) as pool:
        for seed in (6901, 67191):
            tables, _ = exact_tournaments(pool, configurations, groups, (seed,))
            all_tables.extend(tables)
            print(f"completed seed {seed}", flush=True)
    means = {(name, field): statistics.fmean(
        r["average"] for r in all_tables if r["strategy"] == name and r["population"] == field)
        for name in configurations for field in groups}
    oracle = {field: max(means[name, field] for name in configurations) for field in groups}
    for row in all_tables:
        field, name = row["population"], row["strategy"]
        peers = [r["average"] for r in all_tables if r["population"] == field
                 and r["seed"] == row["seed"]]
        row.update(population_mean=means[name, field], regret=oracle[field] - means[name, field],
                   seed_regret=max(peers) - row["average"])
    summary = []
    for name, cfg in configurations.items():
        points = [means[name, field] for field in groups]
        regret = [oracle[field] - means[name, field] for field in groups]
        ranks = [r["rank"] for r in all_tables if r["strategy"] == name]
        summary.append(dict(strategy=name, average=statistics.fmean(points),
                            worst=min(points), worst_population=min(groups, key=lambda p: means[name, p]),
                            worst_regret=max(regret), mean_regret=statistics.fmean(regret),
                            mean_rank=statistics.fmean(ranks), worst_rank=max(ranks),
                            settings=json.dumps(asdict(cfg))))
    summary.sort(key=lambda r: (r["worst_regret"], -r["worst"], -r["average"]))
    winner = next(r for r in summary if r["strategy"].startswith("V9"))
    dump_csv(OUT / "v9_tournaments.csv", all_tables)
    dump_csv(OUT / "v9_summary.csv", summary)
    (OUT / "v9_selected.json").write_text(json.dumps(winner, indent=2))
    print(winner, flush=True)


if __name__ == "__main__":
    main()
