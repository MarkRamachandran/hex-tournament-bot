"""Summarize the V9 sweep and independent confirmation."""
import csv
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path("results")


def read(name):
    with (ROOT / name).open() as stream:
        return list(csv.DictReader(stream))


def report():
    winner = json.loads((ROOT / "v9_selected.json").read_text())
    selected = winner["strategy"]
    summary = read("v9_summary.csv")
    tournaments = read("v9_tournaments.csv")
    confirmation = read("v9_confirmation.csv")
    rows = [r for r in tournaments if r["strategy"] == selected]
    output = [
        "# Hex V9 results", "",
        f"**Selected {selected}.** Population-weighted mean {winner['average']:.1f}. "
        f"Worst population {winner['worst']:.1f} and worst regret {winner['worst_regret']:.1f}.",
        "",
        "All candidates used a 60-round window and a 15-round sharing trial. Regret is the "
        "difference from the best tested policy in the same field, using the two-seed mean. "
        "Fields have equal weight regardless of opponent count. The V9 selection minimizes worst "
        "regret, with worst-population and average scores as tiebreaks.", "",
        "| Population | V9 mean | Rankings | Regret |",
        "|---|---:|---|---:|",
    ]
    for label in dict.fromkeys(r["population"] for r in rows):
        field = [r for r in rows if r["population"] == label]
        ranks = ", ".join(f"{r['rank']}/{r['entrants']}" for r in field)
        output.append(f"| {label} | {float(field[0]['population_mean']):.1f} | {ranks} | "
                      f"{float(field[0]['regret']):.1f} |")
    output.extend(("", "| Strategy | Mean | Worst field | Worst regret | Mean rank | Worst rank |",
                   "|---|---:|---:|---:|---:|---:|"))
    for label in dict.fromkeys((selected, *(next(r["strategy"] for r in summary if r["strategy"].startswith(v))
                              for v in ("V6", "V8")), "V6 10", "V8 100")):
        row = next(r for r in summary if r["strategy"] == label)
        output.append(f"| {label} | {float(row['average']):.1f} | {float(row['worst']):.1f} | "
                      f"{float(row['worst_regret']):.1f} | {float(row['mean_rank']):.2f} | {row['worst_rank']} |")
    output.extend(("", "## Confirmation", "",
                   "| Strategy | Equal-field mean | Worst field | Worst per-run regret | Ranks |",
                   "|---|---:|---:|---:|---|"))
    by_strategy = defaultdict(list)
    for row in confirmation:
        by_strategy[row["strategy"]].append(row)
    for label, games in by_strategy.items():
        by_field = defaultdict(list)
        for row in games:
            by_field[row["population"]].append(float(row["average"]))
        fields = [mean(points) for points in by_field.values()]
        ranks = "–".join(str(f(int(r["rank"]) for r in games)) for f in (min, max))
        output.append(f"| {label} | {mean(fields):.1f} | {min(fields):.1f} | "
                      f"{max(float(r['regret']) for r in games):.1f} | {ranks} |")
    output.extend(("", "See the tournament CSVs for individual seed ranks and totals and "
                   "the claimant CSV for all blocker counts, commitment lengths, and fallback types."))
    (ROOT / "v9_report.md").write_text("\n".join(output) + "\n")


if __name__ == "__main__":
    report()
