"""Separate version effects from settings in the V6/V8 comparison."""

import argparse
import statistics
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

from followup import SEEDS, adversarial_games, compare_cases, make_cases, pair_aggregate
from hex_bot import Config
from optimize import ENTRY, dump_csv

CONFIG = Config(version=6, commitment=10, window=60, negotiation=15)


CONFIGURATIONS = {
    "V6 submitted": CONFIG,
    "V6 submitted settings, claim 100": replace(CONFIG, commitment=100),
    "V6 with default V8 settings": Config(version=6),
    "V7 with default V8 settings": Config(version=7),
    "V8 default": Config(),
    "V7 with submitted settings": replace(CONFIG, version=7),
    "V8 with submitted settings": replace(CONFIG, version=8),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--out", type=Path, default=Path("results"))
    args = parser.parse_args()
    cases = make_cases()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        rows = [row for batch in pool.map(compare_cases, [
            (label, config, False, cases) for label, config in CONFIGURATIONS.items()
        ]) for row in batch]
        summary = []
        for scope in ("held-out", "confirmation"):
            matches = [row for row in rows if row["scope"] == scope]
            for label in CONFIGURATIONS:
                result = pair_aggregate(matches, "V6 submitted", label, scope)
                summary.append(dict(strategy=label, **result))

        no_sharing = pool.submit(compare_cases, ("V6 without sharing", CONFIG, True, cases)).result()
        baseline = {tuple((r["population"], r["seed"], *r["opponents"])): r["points"]
                    for r in rows if r["label"] == "V6 submitted"}
        changes = [dict(population=r["population"], seed=r["seed"], left=r["opponents"][0],
                        right=r["opponents"][1], with_sharing=baseline[k],
                        without_sharing=r["points"], difference=r["points"] - baseline[k])
                   for r in no_sharing for k in [(r["population"], r["seed"], *r["opponents"])]]
        dump_csv(args.out / "followup_no_sharing_games.csv", changes)

        opponent_totals = {seed: scores for _, seed, scores, _ in pool.map(
            adversarial_games, [(None, None, False, seed) for seed in SEEDS])}
        adversarial = []
        jobs = [(label, config, False, seed) for label, config in CONFIGURATIONS.items()
                for seed in SEEDS]
        for label, seed, added, focus in pool.map(adversarial_games, jobs):
            total = {name: points + added[name] for name, points in opponent_totals[seed].items()}
            adversarial.append(dict(strategy=label, seed=seed,
                                    avg_points=statistics.fmean(r["points"] for r in focus),
                                    total=total[ENTRY],
                                    rank=1 + sum(points > total[ENTRY] for points in total.values())))

    dump_csv(args.out / "followup_attribution.csv", summary)
    dump_csv(args.out / "followup_adversarial_attribution.csv", adversarial)


if __name__ == "__main__":
    main()
