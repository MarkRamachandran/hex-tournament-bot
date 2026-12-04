"""Confirm selected V9 on new random streams and an unseen field composition."""
import csv
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import backtester
import optimize
from benchmark_v9 import Agent, OUT, cases, populations, spec
from optimize import dump_csv, exact_tournaments


def main():
    chosen = json.loads((OUT / "v9_selected.json").read_text())
    matrix = cases()
    with (OUT / "v9_summary.csv").open() as stream:
        results = list(csv.DictReader(stream))
    names = [chosen["strategy"], "V6 10", "V8 100",
             *(next(row["strategy"] for row in results if row["strategy"].startswith(v))
               for v in ("V6", "V8"))]
    candidates = {n: matrix[n] for n in dict.fromkeys(names)}
    groups = populations()
    confirmation = {p: groups[p] for p in ("adaptive field", "aggressive field",
                                          "adversarial original", "adversarial novel")}
    confirmation["unseen mixed strategy stress"] = (
        "Claim 15 then adaptive EV", "Claim 250 then adaptive EV",
        "Jittered reclaim", "Change-point claimant", "Conditional EV",
        "Delayed sharing recognizer", "Cycle FFL", "Always F",
        "Commit through 8 collisions", "Half L then F", "EV 60",
    )
    backtester.Agent = Agent
    optimize.spec = spec
    with ProcessPoolExecutor(max_workers=2) as pool:
        table, _ = exact_tournaments(pool, candidates, confirmation, (241006, 240710))
    for row in table:
        peers = [x["average"] for x in table
                 if x["population"] == row["population"] and x["seed"] == row["seed"]]
        row["regret"] = max(peers) - row["average"]
    dump_csv(Path("results/v9_confirmation.csv"), table)


if __name__ == "__main__":
    main()
