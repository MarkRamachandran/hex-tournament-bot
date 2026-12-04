"""Produce annotated backtester tables, a written report, and publication-ready plots."""

import argparse
import csv
import itertools
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

from optimize import CONFIRM, aggregate, dump_csv


VARIANT_LABELS = ("V0 Always F", "V1 Always L", "V1 Always R", "V2 Adaptive lateral",
                  "V3 Full-history EV", "V4 Claim + EV", "V5 + Sharing", "V6 + Periodicity",
                  "V7 + Reacquisition", "V8 + Conditional models")
PHASE_COLORS = {"claim": "#26877c", "share": "#9752a0", "exploit": "#4479b1",
                "reinvade": "#bd632d"}
COLORS = ("#1a776c", "#a1463b", "#604e9d", "#3a6898", "#d16838", "#575b63")


def group(rows, key):
    groups = defaultdict(list)
    for row in rows:
        for label in key(row):
            groups[label].append(row)
    return groups


def fmt(value):
    return f"{value:,.1f}"


def percent(value):
    return f"{value:.1%}"


def game_key(row):
    return row["population"], row["seed"], *row["opponents"]


def pooled_categories(rows):
    return {category: aggregate(values) for category, values in sorted(
        group(rows, lambda r: set(r["categories"])).items())}


def seating_breakdown(rows):
    def orientation(row):
        opponents = row["opponents"]
        left, right = reversed(opponents) if row["seat"] == 1 else opponents
        return [(left, right)]

    directions = group([r for r in rows if r["population"] == "all seat permutations"], orientation)
    return [dict(left=a, right=b, games=len(games),
                 average=statistics.fmean(row["points"] for row in games))
            for (a, b), games in sorted(directions.items())]


def delta(rows, strategy, benchmark):
    by_case = {game_key(r): r["points"] for r in rows if r["label"] == benchmark}
    changes = [r["points"] - by_case[game_key(r)] for r in rows if r["label"] == strategy]
    return statistics.fmean(changes), sum(value > 0 for value in changes), sum(value < 0 for value in changes)


def score_references(axis):
    for score in (2000, 3000, 4000):
        axis.axhline(score, linestyle="--", linewidth=0.7, color="#a4acb1", zorder=0)
    axis.set_ylim(1900, 4080)


def plot_results(path, data, sweep):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.backends.backend_pdf import PdfPages
    from matplotlib.patches import Patch

    plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False,
                         "font.family": "DejaVu Sans", "axes.labelcolor": "#253441",
                         "axes.titleweight": "bold", "axes.grid": False})
    selected = data["selected"]
    held = [r for r in data["heldout"] if r["label"] == selected]
    traces = [r for r in data["matchup"] if "trace" in r]
    summaries = data["summary"]
    sensitivity = group(data["sensitivity"], lambda r: [(r["label"], int(r["population"].split("%")[0]))])

    with PdfPages(path) as pdf:
        fig, (curve, timeline) = plt.subplots(2, 1, figsize=(10.8, 7.8), layout="constrained",
                                              gridspec_kw={"height_ratios": (2, 1)})
        fig.suptitle("Representative 1,000-round games · V8 reference", fontsize=15, fontweight="bold")
        for slope in (2, 3, 4):
            curve.plot((0, 1000), (0, slope * 1000), color="#a4acb1", lw=0.8, linestyle="--")
            curve.annotate(f"{slope * 1000:,}", (1000, slope * 1000), xytext=(3, 2),
                           textcoords="offset points", color="#61717b", fontsize=8)
        for i, row in enumerate(traces):
            totals = list(itertools.accumulate(t[4 + row["seat"]] for t in row["trace"]))
            curve.plot(range(1001), [0] + totals, label=row["population"], color=COLORS[i], lw=1.6)
            transitions = [(0, "claim")] + [(t, phase) for t, phase, _ in row["events"]
                                              if phase in ("share", "exploit", "reinvade")]
            for (a, phase), (b, _) in zip(transitions, transitions[1:] + [(1000, "end")]):
                timeline.broken_barh([(a, b - a)], (i - 0.32, 0.64),
                                     color=PHASE_COLORS[phase])
        curve.set(ylabel="Cumulative points", xlim=(0, 1060), ylim=(0, 4120))
        curve.legend(loc="upper left", frameon=False, ncol=2, fontsize=8)
        timeline.set(xlabel="Round", xlim=(0, 1000), yticks=range(len(traces)),
                     yticklabels=[r["population"] for r in traces])
        timeline.invert_yaxis()
        timeline.legend(handles=[Patch(color=color, label=phase.title()) for phase, color in PHASE_COLORS.items()],
                        ncol=4, loc="lower center", bbox_to_anchor=(0.5, -0.47), frameon=False)
        pdf.savefig(fig)
        plt.close(fig)

        fig, axes = plt.subplots(2, 2, figsize=(11, 8), layout="constrained")
        fig.suptitle("Parameter sensitivity and held-out score distribution", fontsize=15, fontweight="bold")
        for field, title, axis in (("commitment", "Initial forward commitment", axes[0, 0]),
                                   ("negotiation", "Negotiation trial length", axes[0, 1])):
            values = sorted((int(row["value"]), float(row["average"]), float(row["minimum"]))
                            for row in sweep if row["parameter"] == field)
            score_references(axis)
            axis.plot([v[0] for v in values], [v[1] for v in values], marker="o", color=COLORS[0],
                      label="Mean")
            axis.plot([v[0] for v in values], [v[2] for v in values], marker="x",
                      linestyle=":", color=COLORS[1], label="Worst game")
            axis.set(title=title, xlabel="Rounds", ylabel="Points per subgame", xticks=[v[0] for v in values])
            axis.legend(frameon=False)
        axis = axes[1, 0]
        densities = sorted({k[1] for k in sensitivity})
        score_references(axis)
        for i, strategy in enumerate(dict.fromkeys(key[0] for key in sensitivity)):
            scores = [statistics.fmean(r["points"] for r in sensitivity[strategy, k]) for k in densities]
            axis.plot(densities, scores, marker="o", label=strategy, color=COLORS[i])
        theory = [4000 * math.comb(10 - k // 10, 2) / math.comb(10, 2) for k in densities]
        axis.plot(densities, theory, linestyle=":", color="#505761", label="Always F if others yield")
        axis.set(title="Hardcoded forward opponents", xlabel="Hardcoded F in opponent pool (%)",
                 ylabel="Points per subgame", xticks=densities, ylim=(0, 4090))
        axis.legend(frameon=False, fontsize=8)
        axis = axes[1, 1]
        axis.hist([r["points"] for r in held], bins=range(0, 4101, 100), color=COLORS[0], alpha=0.9)
        for score in (2000, 3000, 4000):
            axis.axvline(score, linestyle="--", linewidth=0.7, color="#a4acb1")
        axis.set(title="Selected bot on held-out fields", xlabel="Points per subgame",
                 ylabel="Subgames", xlim=(1900, 4100))
        pdf.savefig(fig)
        plt.close(fig)

        axis_names = data["matchup_axes"]
        labels = ("Always F", "Always L", "Uniform", "Cycle FFL", "Switch", "EV 24",
                  "Commit 100", "Delayed co-op", "F then B", "Conditional EV", "Strategy copy")
        matchup = group([r for r in data["matchup"] if r["population"] == "all seat permutations"],
                        lambda r: [frozenset(r["heatmap_pair"])])
        heatmap = [[statistics.fmean(r["points"] for r in matchup[frozenset((a, b))])
                    for b in axis_names] for a in axis_names]
        fig, axis = plt.subplots(figsize=(11, 8.3), layout="constrained")
        image = axis.imshow(heatmap, vmin=2000, vmax=4000, cmap="YlGnBu")
        axis.set(title=f"Selected strategy matchup scores · {selected}",
                 xticks=range(len(labels)), yticks=range(len(labels)),
                 xticklabels=labels, yticklabels=labels, xlabel="Opponent", ylabel="Opponent")
        plt.setp(axis.get_xticklabels(), rotation=40, ha="right", rotation_mode="anchor")
        for i, row in enumerate(heatmap):
            for j, value in enumerate(row):
                axis.text(j, i, f"{value:.0f}", ha="center", va="center", fontsize=8,
                          color="white" if value > 3350 else "#182632")
        fig.colorbar(image, ax=axis, fraction=0.043, label="Points per subgame",
                     ticks=(2000, 2500, 3000, 3500, 4000))
        pdf.savefig(fig)
        plt.close(fig)

        fig, (bars, risk) = plt.subplots(1, 2, figsize=(12.5, 6.2), layout="constrained",
                                         gridspec_kw={"width_ratios": (1.2, 1)})
        fig.suptitle("Ablations and downside risk · held-out fields", fontsize=15, fontweight="bold")
        shown = list(VARIANT_LABELS) + ([selected] if selected not in VARIANT_LABELS else [])
        scores = [summaries[tag]["avg_points"] for tag in shown]
        bars.barh(shown, scores, color=[COLORS[0] if tag == selected else "#7298b0" for tag in shown])
        bars.invert_yaxis()
        bars.set(xlabel="Mean points per subgame", xlim=(0, 4250))
        for mark in (2000, 3000, 4000):
            bars.axvline(mark, linestyle="--", linewidth=0.7, color="#a4acb1")
        for y, score in enumerate(scores):
            bars.text(score + 30, y, f"{score:,.0f}", va="center", fontsize=8)
        risk_tags = tuple(dict.fromkeys(("V0 Always F", "V2 Adaptive lateral", "V3 Full-history EV",
                                        "V4 Claim + EV", "V5 + Sharing", "V8 + Conditional models",
                                        selected)))
        for i, tag in enumerate(risk_tags):
            stats = summaries[tag]
            risk.plot([stats["p10"], stats["avg_points"]], [i, i], color="#657e8c", lw=1.3)
            risk.scatter(stats["p10"], i, color=COLORS[1], marker="D", zorder=3,
                         label="10th percentile" if i == 0 else None)
            risk.scatter(stats["avg_points"], i, color=COLORS[0], marker="o", zorder=4,
                         label="Mean" if i == 0 else None)
        for mark in (2000, 3000, 4000):
            risk.axvline(mark, linestyle="--", linewidth=0.6, color="#a4acb1")
        risk.set(title="Mean and downside by strategy", xlabel="Points per subgame",
                 xlim=(-80, 4200), yticks=range(len(risk_tags)),
                 yticklabels=[tag.split()[0] if tag != selected else "Selected" for tag in risk_tags])
        risk.invert_yaxis()
        risk.legend(frameon=False, loc="upper left", bbox_to_anchor=(0, -0.11), ncol=2)
        pdf.savefig(fig)
        plt.close(fig)


def write_analysis(path, data, sweep, live):
    selected = data["selected"]
    configs = data["configs"]
    rows = data["heldout"]
    confirmation = data["confirm"]
    summary = data["summary"]
    chosen = summary[selected]
    fields = group([r for r in rows if r["label"] == selected], lambda r: [r["population"]])
    selected_ranks = [r for r in data["tournament_rankings"] if r["strategy"] == selected]
    main_ranks = [r["rank"] for r in selected_ranks if r["population"] not in CONFIRM]
    runtime = live["selected"]["summary"]
    comparison = data["runner_up"]
    change, improved, worsened = delta(rows, selected, comparison)

    lines = [
        "# Hex bot backtester",
        "",
        f"**Recommended entry** is `hex_bot.py` with **{selected}**. It averaged "
        f"**{fmt(chosen['avg_points'])} points per 1,000-round subgame** "
        f"({chosen['points_per_round']:.3f} per round) across {chosen['games']} selection subgames. "
        f"It earned **{chosen['total_points']:,} total personal points** across the six full "
        f"tournaments and ranked **{min(main_ranks)}–{max(main_ranks)} out of 11**.",
        "",
        f"The 10th-percentile result was {fmt(chosen['p10'])}, the worst result was "
        f"{chosen['minimum']:,}, and the standard deviation was {fmt(chosen['sd'])}. "
        f"The paired mean advantage over {comparison} was {change:+.1f} points "
        f"({improved} wins, {worsened} losses, and {chosen['games'] - improved - worsened} ties "
        "in personal score on identical opponent pairs). The simulated entrant mix is an "
        "assumption. A real field with a different mix of hardcoded or adaptive bots can change the ranking.",
        "",
        "## Which components paid off",
        "",
        "| Default strategy | Mean per game | Change from prior ablation | P10 | Worst |",
        "|---|---:|---:|---:|---:|",
    ]
    for i, label in enumerate(VARIANT_LABELS):
        stats = summary[label]
        prior = VARIANT_LABELS[i-1] if i >= 4 else None
        change_text = "—" if prior is None else f"{stats['avg_points'] - summary[prior]['avg_points']:+.1f}"
        lines.append(f"| {label} | {fmt(stats['avg_points'])} | {change_text} | {fmt(stats['p10'])} | {stats['minimum']:,} |")
    lines.extend(("", "The V4–V8 rows use their initial settings for the ablation. V4 introduces a "
                       "100-round claim and switches the full-history fallback to a rolling window. "
                       "The V4–V3 difference includes both changes. V5 through V8 each switch on "
                       "the component named in the row.",
                  ""))
    for before, after, description in (
        (VARIANT_LABELS[4], VARIANT_LABELS[5], "Aggressive acquisition with rolling fallback"),
        (VARIANT_LABELS[5], VARIANT_LABELS[6], "Forward-sharing negotiation"),
        (VARIANT_LABELS[6], VARIANT_LABELS[7], "Periodicity"),
        (VARIANT_LABELS[7], VARIANT_LABELS[8], "Scheduled and adaptive reacquisition"),
        (VARIANT_LABELS[8], VARIANT_LABELS[9], "Conditional prediction and model selection"),
    ):
        mean, up, down = delta(rows, after, before)
        lines.append(f"- **{description}** changed the matched mean by {mean:+.1f} points "
                     f"and improved {up} subgames while reducing {down}.")
    lines += ["", "## Configuration and parameter screening", "",
              f"The selected strategy is V{configs[selected]['version']}. "
              "The submission uses the values below. Lower-numbered variants ignore settings "
              "for components they do not use.", "",
              "| Parameter | Selected value |", "|---|---:|"]
    for key, value in configs[selected].items():
        if key not in ("version", "fixed_side"):
            lines.append(f"| {key.replace('_', ' ')} | {value} |")
    for key, description in (("commitment", "initial claim"), ("negotiation", "negotiation trial")):
        options = [r for r in sweep if r["parameter"] == key]
        best = max(options, key=lambda r: float(r["average"]))
        worst = min(options, key=lambda r: float(r["average"]))
        lines += ["", f"The one-factor screen favored a {best['value']}-round {description} "
                       f"({fmt(float(best['average']))} points on average). The lowest screened mean "
                       f"was {fmt(float(worst['average']))} at {worst['value']} rounds. "
                       "Settings were combined and compared on a larger development sample before evaluation."]
    lines += ["", "## Held-out fields and confirmation", "",
              "| Field | Mean per game | SD | Worst |",
              "|---|---:|---:|---:|"]
    for label, field in fields.items():
        stats = aggregate(field)
        lines.append(f"| {label} | {fmt(stats['avg_points'])} | {fmt(stats['sd'])} | {stats['minimum']:,} |")
    lines += ["", "| Selected entry tournament | Seed | Rank | Total points |",
              "|---|---:|---:|---:|"]
    for row in selected_ranks:
        lines.append(f"| {row['population']} | {row['seed']} | {row['rank']}/{row['entrants']} | {row['total']:,} |")
    lines += ["", "Confirmation used two additional field compositions and two new seeds, with "
              "configurations fixed before those games.", "",
              "| Confirmation configuration | Mean per game | P10 | Worst |", "|---|---:|---:|---:|"]
    confirmed = group(confirmation, lambda r: [r["label"]])
    confirmation_stats = {name: aggregate(games) for name, games in confirmed.items()}
    for label, stats in sorted(confirmation_stats.items(), key=lambda pair: -pair[1]["avg_points"]):
        lines.append(f"| {label} | {fmt(stats['avg_points'])} | {fmt(stats['p10'])} | {stats['minimum']:,} |")
    winner = max(confirmation_stats, key=lambda name: confirmation_stats[name]["avg_points"])
    if winner != selected:
        lines += ["", f"{winner} led the separate confirmation by "
                  f"{confirmation_stats[winner]['avg_points'] - confirmation_stats[selected]['avg_points']:.1f} "
                  "points per game. That reversal shows the recommendation depends on the entrant mix."]
    lines += ["", "## How the selected bot earned points", "",
              "| Opponent category present | Subgames | Mean per game | P10 |",
              "|---|---:|---:|---:|"]
    categories = pooled_categories([r for r in rows if r["label"] == selected])
    for name, stats in categories.items():
        lines.append(f"| {name} | {stats['games']} | {fmt(stats['avg_points'])} | {fmt(stats['p10'])} |")
    lines += ["", "Each subgame contributes to every opponent category present, so category counts overlap.", "",
              "| Move | Share of moves | Collision rate when played |", "|---|---:|---:|"]
    for direction in ("F", "L", "R", "B"):
        rate = percent(chosen[f"{direction}_collision"]) if chosen[f"{direction}_freq"] else "—"
        lines.append(f"| {direction} | {percent(chosen[f'{direction}_freq'])} | {rate} |")
    lines += ["",
              f"- Initial ownership met the 80% clear-center criterion in "
              f"{chosen['ownership']} of {chosen['games']} games. The initial protected claim cost "
              f"{chosen['initial_sacrifices_per_game']:.1f} zero-point rounds per subgame.",
              f"- {chosen['negotiation_successes']} of {chosen['negotiations']} sharing trials passed. "
              f"Failed trials averaged {chosen['failed_share_sacrifices_per_attempt']:.1f} "
              "zero-point forward rounds."]
    if chosen["reinvasions"]:
        lines.append(f"- {chosen['profitable_reinvasions']} of {chosen['reinvasions']} selected-strategy "
                     f"reinvasions or scheduled sharing retries were profitable. They averaged "
                     f"{chosen['reinvasion_gain_per_attempt']:+.1f} points per attempt.")
    lines += ["", "| Default reacquisition variant | Attempts | Profitable | Mean points gained per attempt |",
              "|---|---:|---:|---:|"]
    for label in (VARIANT_LABELS[8], VARIANT_LABELS[9]):
        stats = summary[label]
        lines.append(f"| {label} | {stats['reinvasions']} | {stats['profitable_reinvasions']} | "
                     f"{stats['reinvasion_gain_per_attempt']:+.1f} |")
    lines += ["", "Reacquisition profit compares the observed interval against the best fixed "
              "lateral or backward move on those rounds. It includes any ownership that the attempt "
              "established. Changing our move could also have changed later opponent behavior."]
    seats = group([r for r in data["matchup"] if r["population"] == "all seat permutations"],
                  lambda r: [r["seat"]])
    seat_scores = [statistics.fmean(r["points"] for r in seats[index]) for index in range(3)]
    directions = {(row["left"], row["right"]): row["average"]
                  for row in seating_breakdown(data["matchup"])}
    largest = max((abs(points - directions[b, a]), a, b)
                  for (a, b), points in directions.items() if a < b)
    lines += ["", f"Clockwise seat rotations produced means of {fmt(seat_scores[0])}, "
              f"{fmt(seat_scores[1])}, and {fmt(seat_scores[2])} in the permutation tests. "
              f"Swapping which opponent sat on the left changed the largest matchup mean by "
              f"{fmt(largest[0])} points, against {largest[1]} and {largest[2]}. "
              "See `seating_matchups.csv` for both directions of each pairing.",
              "",
              "## Sensitivity to hardcoded forward bots", "",
              "| Hardcoded F share | Selected | Always F | Adaptive lateral | Full V8 default |",
              "|---:|---:|---:|---:|---:|"]
    sens = group(data["sensitivity"], lambda r: [(r["label"], int(r["population"].split("%")[0]))])
    for k in sorted({k[1] for k in sens}):
        values = [fmt(statistics.fmean(r["points"] for r in sens[label, k]))
                  for label in ("Selected", "Always F", "Adaptive lateral", "Full V8 default")]
        lines.append(f"| {k}% | {' | '.join(values)} |")
    lines += ["", "Each sensitivity point enumerates the 45 possible opponent pairs in each of two "
              "10-opponent fields with no replacement. The theoretical Always-F reference assumes "
              "every flexible opponent yields immediately. Under that assumption the expected score "
              "is 4,000 times the fraction of pairs without a hardcoded F entrant. The 13.4% "
              "break-even figure uses independent draws and a guaranteed 3,000-point lateral alternative.",
              "", "## Validation and reproducibility", "",
              f"- The submission was timed with the runner’s 100 ms alarm and history copies over "
              f"{runtime['calls']:,} live calls. It averaged **{runtime['avg_ms']:.3f} ms** with a "
              f"**{runtime['max_ms']:.3f} ms** maximum, {runtime['invalid']} invalid moves, "
              f"{runtime['timeouts']} timeouts, and {runtime['parity_mismatches']} mismatches "
              "against the simulator.",
              f"- The selected strategy had {chosen['invalid']} invalid moves and {chosen['timeouts']} "
              "timeouts on the held-out simulator path. `live_validation.json` measures the actual "
              "submission. The timing columns in `heldout_strategies.csv` measure the "
              "incremental simulation path.",
              "- The simulator tested every trio in each round robin. It used distinct named entries, "
              "identical opponent seeds across candidates, and fresh histories per subgame. "
              "The heatmap averages all six seat permutations with two seeds per matchup.",
              "- The one-factor screen used 18 full subgames per setting. The development "
              "confirmation used 38 per candidate configuration. The held-out selection used "
              "three 11-entrant fields and two new seeds per field. Different populations reused "
              "some standard opponent types. The tuning and evaluation games used different seeds "
              "and pairings.",
              "- Model validation trains on a chronological prefix and scores on later completed "
              "rounds. Predictions forecast joint center availability directly. Backtest "
              "acceleration caches data from completed rounds and is checked against per-call replay.",
              "",
              "The raw game records are in `experiments.json`. The CSV files contain the parameter "
              "screens, field rankings, category summaries, and aggregate strategy metrics. "
              "`hex_backtest.pdf` contains the charts.",
              ""]
    path.write_text("\n".join(lines))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=Path("results"))
    args = parser.parse_args()
    out = args.results
    data = json.loads((out / "experiments.json").read_text())
    with (out / "parameter_screen.csv").open() as stream:
        sweep = list(csv.DictReader(stream))
    live = json.loads((out / "live_validation.json").read_text())
    selected = [r for r in data["heldout"] if r["label"] == data["selected"]]
    dump_csv(out / "opponent_categories.csv", [dict(category=name, **value)
                                               for name, value in pooled_categories(selected).items()])
    dump_csv(out / "seating_matchups.csv", seating_breakdown(data["matchup"]))
    sensitivity = group(data["sensitivity"], lambda r: [(r["label"], int(r["population"].split("%")[0]))])
    dump_csv(out / "forward_sensitivity.csv", [dict(strategy=name, hardcoded_f_pct=k, **aggregate(games))
                                                for (name, k), games in sensitivity.items()])
    plot_results(out / "hex_backtest.pdf", data, sweep)
    write_analysis(out / "analysis.md", data, sweep, live)


if __name__ == "__main__":
    main()
