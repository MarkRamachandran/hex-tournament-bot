"""Run staged parameter screening and held-out 1,000-round Hex experiments."""

import argparse
import csv
import itertools
import json
import random
import statistics
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, replace
from pathlib import Path

from backtester import ROUNDS, play, seed_of
from hex_bot import Config, MOVES
from opponents import BY_NAME, POOL, fixed, variant


ENTRY = "00 Entry"
DEFAULT = Config()
AXES = {
    "commitment": (10, 25, 50, 75, 100, 150, 200, 250),
    "window": (10, 20, 25, 30, 60, 100),
    "resistance": (0.28, 0.35, 0.43, 0.55, 0.70),
    "joint_resistance": (0.30, 0.42, 0.55, 0.70),
    "collision_streak": (4, 7, 12, 20),
    "negotiation": (9, 15, 30, 60, 90),
    "forward_success": (0.55, 0.65, 0.75, 0.85, 0.95),
    "share_enter_margin": (0.0, 0.02, 0.10, 0.25),
    "sharing_sides": (1, 2, 3),
    "clear_streak": (2, 3, 5, 8),
    "reinvasion": (6, 12, 24, 40),
    "scheduled": (250, 500, 750),
    "cooldown": (24, 60, 100, 160),
    "period_confidence": (0.72, 0.82, 0.90, 0.96),
    "model_gain": (0.005, 0.025, 0.05, 0.08),
    "model_min_count": (3, 5, 8),
    "model_window": (32, 64, 100),
}
DEVELOPMENT = (
    "Always F", "Always L", "Uniform", "Forward biased", "Lateral biased",
    "Cycle FL", "Cycle LLF", "Cycle FFL", "Switch after collision", "EV 24",
    "EV 8", "Commit 10", "Commit 100", "Sharing recognizer", "Half F then B",
    "Aggressive copy",
)
HOLDOUT = {
    "adaptive field": ("Always F", "Always R", "Left-biased mix", "Cycle FR",
                       "Repeat on success", "EV full", "EV 60", "Commit 25",
                       "Delayed sharing recognizer", "Period-aware EV"),
    "aggressive field": ("Always F", "Always F / A", "Always F / B",
                         "Commit 250", "Commit through 22 collisions",
                         "Contests forward", "Reacquisition opponent", "Right-biased mix",
                         "Half L then F", "Predictive copy"),
    "predictable field": ("Always B", "Forward/back mix", "Cycle RRF",
                          "Cycle LRLFFBRLF", "Cycle FRRBLFLBRLFRBLLRFRB",
                          "Toward forward opponent", "Decay forward aggression",
                          "EV decay", "Conditional EV", "Half F then EV"),
}
CONFIRM = {
    "confirmation mixed": ("Always F", "Always L", "Right-biased mix", "Cycle RRF",
                           "EV 60", "Commit 50", "Sharing recognizer",
                           "Half F then EV", "Period-aware EV", "Reacquisition opponent"),
    "confirmation adaptive": ("Always B", "Lateral biased", "Cycle FL", "Repeat on success",
                              "EV 8", "EV 24", "Commit through 8 collisions",
                              "Delayed sharing recognizer", "Conditional EV", "Aggressive copy"),
}
SENSITIVITY = (
    ("Commit 50", "Cycle FFL", "EV 60", "Uniform", "Always L", "Conditional EV",
     "Commit 25", "Delayed sharing recognizer", "Half F then B", "Lateral biased"),
    ("Predictive copy", "Contests forward", "EV full", "Right-biased mix", "Cycle RRF",
     "Repeat on success", "Always R", "Period-aware EV", "Half L then F", "EV decay"),
)
SCREEN_ANCHORS = (
    ("Always F", "Always L"), ("Sharing recognizer", "Always L"),
    ("EV 24", "Commit 100"), ("Half F then B", "EV 8"),
    ("Uniform", "Forward biased"), ("Cycle FFL", "Cycle FL"),
    ("Always F", "Commit 100"), ("Aggressive copy", "Sharing recognizer"),
)


def spec(name):
    if name.startswith("Always F / "):
        return fixed("F", name)
    if name.endswith(" / copy"):
        return replace(BY_NAME[name.removesuffix(" / copy")], name=name)
    return BY_NAME[name]


def population(names):
    return tuple(sorted((spec(name) for name in names), key=lambda bot: bot.name))


def seats(left, right, arrangement):
    trio = (None, left, right)
    return tuple(trio[i] for i in tuple(itertools.permutations(range(3)))[arrangement])


def screen_cases(size, seed, anchors=()):
    rng = random.Random(seed)
    fixed_pairs = {frozenset(pair) for pair in anchors}
    options = [pair for pair in itertools.combinations(DEVELOPMENT, 2)
               if frozenset(pair) not in fixed_pairs]
    pairs = list(anchors) + rng.sample(options, size - len(anchors))
    return [(seats(spec(a), spec(b), rng.randrange(6)), seed_of(seed, i) % (1 << 32))
            for i, (a, b) in enumerate(pairs)]


def run_cases(config, cases, label="", category="", trace=False):
    candidate = variant(ENTRY, config)
    outputs = []
    for trio, seed in cases:
        actual = tuple(candidate if bot is None else bot for bot in trio)
        result = play(actual, seed, focus_name=ENTRY, trace=trace)
        row = dict(result.focus)
        row.update(label=label, population=category, seed=seed,
                   opponents=[bot.name for bot in trio if bot is not None],
                   categories=[bot.category for bot in trio if bot is not None],
                   totals=dict(zip(result.names, result.totals)))
        if trace:
            row["trace"] = result.trace
        outputs.append(row)
    return outputs


def ranked_scores(args):
    label, config, cases = args
    scores = [row["points"] for row in run_cases(config, cases, label)]
    return label, statistics.fmean(scores), min(scores)


def percentile(values, p):
    sorted_values = sorted(values)
    index = (len(sorted_values) - 1) * p
    low = int(index)
    fraction = index - low
    return sorted_values[low] + fraction * (sorted_values[min(low + 1, len(values) - 1)]
                                             - sorted_values[low])


def aggregate(rows):
    scores = [row["points"] for row in rows]
    n = len(scores)
    rounds = sum(row["rounds"] for row in rows)
    moves = {m: sum(row["moves"][m] for row in rows) for m in MOVES}
    collisions = {m: sum(row["collisions"][m] for row in rows) for m in MOVES}
    measurements = {
        "games": n, "points_per_round": sum(scores) / rounds,
        "avg_points": statistics.fmean(scores), "total_points": sum(scores),
        "sd": statistics.pstdev(scores), "p05": percentile(scores, 0.05),
        "p10": percentile(scores, 0.10), "minimum": min(scores),
        "execution_ms_avg": 1000 * sum(row["sum_s"] for row in rows) / rounds,
        "execution_ms_max": 1000 * max(row["max_s"] for row in rows),
        "invalid": sum(row["invalid"] for row in rows),
        "timeouts": sum(row["timeouts"] for row in rows),
    }
    for move in MOVES:
        measurements[f"{move}_freq"] = moves[move] / rounds
        measurements[f"{move}_collision"] = collisions[move] / max(1, moves[move])
    for metric in ("ownership", "negotiations", "negotiation_successes", "failed_negotiations",
                   "initial_sacrifices", "failed_share_sacrifices", "failed_share_rounds",
                   "reinvasions", "profitable_reinvasions", "reinvasion_points", "reinvasion_rounds",
                   "reinvasion_gain"):
        measurements[metric] = sum(row.get(metric, 0) for row in rows)
    measurements["ownership_rate"] = measurements["ownership"] / n
    measurements["negotiation_success_rate"] = (
        measurements["negotiation_successes"] / max(1, measurements["negotiations"]))
    measurements["initial_sacrifices_per_game"] = measurements["initial_sacrifices"] / n
    measurements["failed_share_sacrifices_per_attempt"] = (
        measurements["failed_share_sacrifices"] / max(1, measurements["failed_negotiations"]))
    measurements["reinvasion_attempts_per_game"] = measurements["reinvasions"] / n
    measurements["profitable_reinvasion_rate"] = (
        measurements["profitable_reinvasions"] / max(1, measurements["reinvasions"]))
    measurements["reinvasion_points_per_round"] = (
        measurements["reinvasion_points"] / max(1, measurements["reinvasion_rounds"]))
    measurements["reinvasion_gain_per_attempt"] = (
        measurements["reinvasion_gain"] / max(1, measurements["reinvasions"]))
    return measurements


def simulation_worker(args):
    return run_cases(*args)


def opposition_worker(job):
    label, names, seed = job
    entries = population(names)
    totals = dict.fromkeys((bot.name for bot in entries), 0)
    for trio in itertools.combinations(entries, 3):
        result = play(trio, seed, measure=False)
        for name, points in zip(result.names, result.totals):
            totals[name] += points
    return label, seed, totals


def exact_tournaments(pool, configs, populations, seeds):
    jobs = [(label, names, seed) for label, names in populations.items() for seed in seeds]
    opposition = {(label, seed): totals
                  for label, seed, totals in pool.map(opposition_worker, jobs)}
    candidate_jobs = []
    keys = []
    for tag, cfg in configs.items():
        for label, names, seed in jobs:
            cases = [((None, a, b), seed) for a, b in itertools.combinations(population(names), 2)]
            candidate_jobs.append((cfg, cases, tag, label))
            keys.append((tag, label, seed, len(names)))
    tables = []
    all_games = []
    for (tag, label, seed, opponents), rows in zip(keys, pool.map(simulation_worker, candidate_jobs)):
        full = dict(opposition[label, seed])
        full[ENTRY] = 0
        for row in rows:
            for name, points in row["totals"].items():
                full[name] += points
        ranking = sorted(full, key=lambda name: (-full[name], name))
        tables.append(dict(strategy=tag, population=label, seed=seed, entrants=opponents + 1,
                           subgames=len(rows), all_trios=len(list(itertools.combinations(full, 3))),
                           rank=1 + sum(value > full[ENTRY] for value in full.values()),
                           total=full[ENTRY], leader=ranking[0], leader_total=full[ranking[0]],
                           average=full[ENTRY] / len(rows)))
        all_games.extend(rows)
    return tables, all_games


def dump_csv(path, rows):
    if not rows:
        return
    keys = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)


def train(pool, out):
    cases = screen_cases(18, 18427, SCREEN_ANCHORS)
    labeled = {f"{field}={value}": replace(DEFAULT, **{field: value})
               for field, values in AXES.items() for value in values}
    jobs = [(label, cfg, cases) for label, cfg in labeled.items()]
    results = list(pool.map(ranked_scores, jobs))
    parameter_rows = []
    winners = {}
    for field, values in AXES.items():
        row = [(label, average, minimum) for label, average, minimum in results
               if label.split("=")[0] == field]
        choice = max(row, key=lambda item: (item[1], item[0] == f"{field}={getattr(DEFAULT, field)}"))
        winners[field] = next(value for value in values if f"{field}={value}" == choice[0])
        for label, average, minimum in row:
            parameter_rows.append(dict(parameter=field, value=label.split("=")[1],
                                       average=average, minimum=minimum, games=len(cases)))
    dump_csv(out / "parameter_screen.csv", parameter_rows)
    print(f"Screened {len(labeled)} one-factor settings on {len(cases)} full subgames each", flush=True)

    confirmation = screen_cases(38, 48121)
    combined = [
        {},
        {name: winners[name] for name in ("commitment", "window", "negotiation")},
        {name: winners[name] for name in ("resistance", "joint_resistance", "collision_streak",
                                         "negotiation", "sharing_sides")},
        {name: winners[name] for name in ("commitment", "window", "resistance",
                                         "joint_resistance", "collision_streak",
                                         "negotiation", "sharing_sides")},
        dict(winners),
    ]
    configs = {}
    training_scores = []
    for version in range(4, 9):
        variants = [replace(DEFAULT, version=version, **params) for params in combined]
        variants.extend(replace(DEFAULT, version=version, commitment=duration,
                                negotiation=winners["negotiation"])
                        for duration in (10, 25, 75, 150, 250))
        variants = list(dict.fromkeys(variants))
        ranked = list(pool.map(ranked_scores, [(str(i), cfg, confirmation)
                                                for i, cfg in enumerate(variants)]))
        index = max(ranked, key=lambda row: (row[1], row[2], -int(row[0])))[0]
        configs[f"V{version} tuned"] = variants[int(index)]
        for label, average, minimum in ranked:
            training_scores.append(dict(version=version, option=label, average=average,
                                        minimum=minimum, chosen=label == index,
                                        settings=json.dumps(asdict(variants[int(label)]))))
    dump_csv(out / "training_confirmation.csv", training_scores)
    return configs


def ablations():
    return {
        "V0 Always F": Config(version=0),
        "V1 Always L": Config(version=1, fixed_side="L"),
        "V1 Always R": Config(version=1, fixed_side="R"),
        "V2 Adaptive lateral": Config(version=2),
        "V3 Full-history EV": Config(version=3),
        "V4 Claim + EV": Config(version=4),
        "V5 + Sharing": Config(version=5),
        "V6 + Periodicity": Config(version=6),
        "V7 + Reacquisition": Config(version=7),
        "V8 + Conditional models": Config(version=8),
    }


def sensitivity(pool, policies):
    jobs = []
    for label, config in policies.items():
        for k in (0, 1, 2, 3, 4, 5, 8):
            for index, arrangement in enumerate(SENSITIVITY):
                entries = [spec(name) for name in arrangement[:10-k]]
                entries += [fixed("F", f"Always F / {i}") for i in range(k)]
                # Enumerate every opponent pair without replacement in each field.
                rng = random.Random(seed_of(90214, index, k))
                cases = [(seats(a, b, rng.randrange(6)), 90214 + index)
                         for a, b in itertools.combinations(entries, 2)]
                jobs.append((config, cases, label, f"{k * 10}% / field {index + 1}"))
    return [row for batch in pool.map(simulation_worker, jobs) for row in batch]


def matchup_details(pool, chosen, full):
    axes = ("Always F", "Always L", "Uniform", "Cycle FFL", "Switch after collision", "EV 24",
            "Commit 100", "Delayed sharing recognizer", "Half F then B", "Conditional EV",
            "Predictive copy")
    jobs = []
    pairs = list(itertools.combinations_with_replacement(axes, 2))
    for a, b in pairs:
        second = spec(b if a != b else f"{b} / copy")
        cases = [(seats(spec(a), second, index), seed)
                 for index in (0, 1, 2, 3, 4, 5) for seed in (3427, 5271)]
        jobs.append((chosen, cases, "Selected", "all seat permutations"))
    rows = []
    for pair, batch in zip(pairs, pool.map(simulation_worker, jobs)):
        for row in batch:
            row["heatmap_pair"] = pair
        rows.extend(batch)
    anchors = (spec("Always B"), spec("EV 24"))
    coverage = [(seats(bot, anchor, (i + j) % 6), 45218)
                for i, bot in enumerate(POOL) for j, anchor in enumerate(anchors)
                if bot.name != anchor.name]
    rows.extend(run_cases(chosen, coverage, "Selected", "baseline coverage"))
    fixtures = [
        ("ownership", "Always L", "Always B"),
        ("negotiation succeeds", "Sharing recognizer", "Always B"),
        ("negotiation fails", "Always F", "Always L"),
        ("persistent two-sided resistance", "Always F", "Always F / A"),
        ("both yield at midgame", "Half F then B", "Half F then B / copy"),
        ("periodic openings", "Cycle FFL", "Cycle RRF"),
    ]
    for title, a, b in fixtures:
        rows.extend(run_cases(full, [((None, spec(a), spec(b)), 34782)],
                              "V8 reference trace", title, True))
    return axes, rows


def save(out, data):
    with (out / "experiments.json").open("w") as stream:
        json.dump(data, stream, separators=(",", ":"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--out", type=Path, default=Path("results"))
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        configs = {**ablations(), **train(pool, args.out)}
        held_tables, held_rows = exact_tournaments(pool, configs, HOLDOUT, (6901, 9743))
        summary = {}
        for label in configs:
            summary[label] = aggregate([row for row in held_rows if row["label"] == label])
        # Rank is secondary. Use a simpler variant to break equal point totals.
        selected = max(configs, key=lambda label: (summary[label]["avg_points"],
                                                    -configs[label].version))
        print(f"Held-out leader: {selected} at {summary[selected]['avg_points']:.2f} per game",
              flush=True)
        full = configs["V8 + Conditional models"]
        runner_up = max((label for label in configs if configs[label] != configs[selected]),
                        key=lambda label: summary[label]["avg_points"])
        contenders = {label: configs[label] for label in dict.fromkeys((
            selected, runner_up, "V3 Full-history EV", "V8 + Conditional models"))}
        confirm_tables, confirm_rows = exact_tournaments(pool, contenders, CONFIRM, (25121, 67191))
        sens = sensitivity(pool, {"Selected": configs[selected], "Always F": Config(version=0),
                                 "Full V8 default": full, "Adaptive lateral": Config(version=2)})
        axes, matchup = matchup_details(pool, configs[selected], full)

    dump_csv(args.out / "heldout_strategies.csv",
             [dict(strategy=name, **row) for name, row in summary.items()])
    dump_csv(args.out / "tournament_rankings.csv", held_tables + confirm_tables)
    params = asdict(configs[selected])
    with (args.out / "recommended_config.json").open("w") as stream:
        json.dump(dict(strategy=selected, settings=params), stream, indent=2)
    data = dict(configs={name: asdict(cfg) for name, cfg in configs.items()},
                selected=selected, runner_up=runner_up, heldout=held_rows, confirm=confirm_rows,
                tournament_rankings=held_tables + confirm_tables, sensitivity=sens,
                matchup=matchup, matchup_axes=axes, summary=summary)
    save(args.out, data)
    print(f"Wrote {len(held_rows) + len(confirm_rows) + len(sens) + len(matchup)} evaluation games",
          flush=True)


if __name__ == "__main__":
    main()
