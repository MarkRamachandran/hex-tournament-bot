"""Seeded matchup and exact round-robin runner using official Hex scoring."""

import argparse
import hashlib
import itertools
import json
import random
import time
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

from hex_bot import CONFIG, MOVES, Config
from opponents import Agent, BY_NAME, variant


ROUNDS = 1000
TIME_LIMIT = 0.1


def score_round(moves):
    """Official tournament scoring with clockwise seat order."""
    points = []
    for seat, move in enumerate(moves):
        left_neighbor = moves[(seat + 1) % 3]
        right_neighbor = moves[(seat + 2) % 3]
        if move == "B":
            points.append(2)
        elif move == "F" and moves.count("F") == 1:
            points.append(4)
        elif move == "L" and left_neighbor != "R":
            points.append(3)
        elif move == "R" and right_neighbor != "L":
            points.append(3)
        else:
            points.append(0)
    return points


SCORES = {moves: score_round(moves) for moves in itertools.product(MOVES, repeat=3)}


def seed_of(seed, *names):
    data = "\0".join(map(str, (seed, *names))).encode()
    return int.from_bytes(hashlib.blake2b(data, digest_size=8).digest(), "big")


@dataclass
class GameResult:
    names: tuple
    totals: tuple
    focus: dict
    trace: list


def play(trio, seed, rounds=ROUNDS, focus_name=None, trace=False, measure=True):
    """Play simultaneously, passing the current subgame's completed histories."""
    names = tuple(bot.name for bot in trio)
    game_seed = seed_of(seed, *sorted(name for name in names if name != focus_name))
    # Candidate changes leave the opponent RNG streams unchanged.
    agents = [Agent(bot, seed_of(game_seed, bot.name)) for bot in trio]
    fallbacks = [random.Random(seed_of(game_seed, bot.name, "fallback")) for bot in trio]
    history = [[], [], []]
    view = [(history[i], history[(i + 1) % 3], history[(i + 2) % 3]) for i in range(3)]
    totals = [0, 0, 0]
    focus_index = names.index(focus_name) if focus_name in names else -1
    move_counts = dict.fromkeys(MOVES, 0)
    collisions = dict.fromkeys(MOVES, 0)
    trace_rows = []
    invalid = timeouts = 0
    max_s = sum_s = 0.0

    for turn in range(rounds):
        picks = []
        for seat, agent in enumerate(agents):
            timed = measure and seat == focus_index
            start = time.perf_counter() if timed else 0
            try:
                action = agent.decide(*view[seat])
            except Exception:
                action = None
            elapsed = (time.perf_counter() - start) if timed else 0
            if action not in MOVES or elapsed >= TIME_LIMIT:
                if seat == focus_index:
                    invalid += 1
                    timeouts += elapsed >= TIME_LIMIT
                action = fallbacks[seat].choice(MOVES)
            if timed:
                max_s = max(max_s, elapsed)
                sum_s += elapsed
            picks.append(action)
        score = SCORES[tuple(picks)]
        if focus_index >= 0:
            action = picks[focus_index]
            move_counts[action] += 1
            collisions[action] += score[focus_index] == 0
            if trace:
                trace_rows.append((turn + 1, *picks, *score))
        for seat in range(3):
            totals[seat] += score[seat]
            history[seat].append(picks[seat])
        for seat, agent in enumerate(agents):
            agent.observe(picks[seat], picks[(seat + 1) % 3], picks[(seat + 2) % 3])

    focus = {}
    if focus_index >= 0:
        focus_bot = agents[focus_index]
        events = (focus_bot.engine.events or []) if focus_bot.engine else []
        focus = {
            "points": totals[focus_index], "rounds": rounds, "seat": focus_index,
            "moves": move_counts, "collisions": collisions, "invalid": invalid,
            "timeouts": timeouts, "sum_s": sum_s, "max_s": max_s, "events": events,
        }
        if focus_bot.engine:
            focus.update(summarize_strategy(focus_bot.engine, rounds))
    return GameResult(names, tuple(totals), focus, trace_rows)


def summarize_strategy(engine, rounds):
    history = engine.history
    events = engine.events
    cfg = engine.config
    phases = [(0, "claim", None)]
    phases.extend((t, name, detail) for t, name, detail in events
                  if name in ("share", "exploit", "reinvade"))
    phases.append((rounds, "end", None))
    ownership = sum(name == "ownership" and detail == "claim" for _, name, detail in events)
    shares = [t for t, name, _ in events if name == "share"]
    successes = sum(name == "negotiation_success" for _, name, _ in events)
    failed = {t for t, name, _ in events if name == "negotiation_failure"}
    initial_losses = sum(m == "F" and (l == "F" or r == "F")
                         for m, l, r in history[:cfg.commitment])
    failed_losses = failed_rounds = retry_points = retry_rounds = retry_gains = 0
    retries = profitable_retries = 0
    for (a, phase, detail), (b, _, _) in zip(phases, phases[1:]):
        if phase == "share" and b in failed:
            failed_rounds += b - a
            failed_losses += sum(m == "F" and (l == "F" or r == "F")
                                 for m, l, r in history[a:b])
        is_retry = phase == "reinvade" or (phase == "share" and detail[1] == "scheduled")
        if is_retry:
            retries += 1
            # Judge the whole resulting phase against the best fixed non-forward
            # move on those same rounds. This is a descriptive counterfactual.
            actual = sum(SCORES[(m, l, r)][0] for m, l, r in history[a:b])
            fixed_best = max(sum(SCORES[(m, l, r)][0] for _, l, r in history[a:b])
                             for m in ("B", "L", "R"))
            retry_points += actual
            retry_rounds += b - a
            retry_gains += actual - fixed_best
            profitable_retries += actual > fixed_best
    return {
        "ownership": ownership, "negotiations": len(shares),
        "negotiation_successes": successes, "failed_negotiations": len(failed),
        "initial_sacrifices": initial_losses, "failed_share_sacrifices": failed_losses,
        "failed_share_rounds": failed_rounds, "reinvasions": retries,
        "profitable_reinvasions": profitable_retries, "reinvasion_points": retry_points,
        "reinvasion_rounds": retry_rounds, "reinvasion_gain": retry_gains,
    }


def tournament(population, seed, rounds=ROUNDS, focus=None, trace=False):
    """Enumerate each unique trio of named entries exactly once."""
    totals = defaultdict(int, {bot.name: 0 for bot in population})
    results = []
    for trio in itertools.combinations(sorted(population, key=lambda bot: bot.name), 3):
        result = play(trio, seed, rounds, focus, trace)
        results.append(result)
        for name, points in zip(result.names, result.totals):
            totals[name] += points
    ranks = {name: 1 + sum(other > points for other in totals.values())
             for name, points in totals.items()}
    return totals, ranks, results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("opponents", nargs="*", default=("Always F", "Always L", "Uniform",
                                                       "EV 24", "Sharing recognizer"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--rounds", type=int, default=ROUNDS)
    parser.add_argument("--config", type=Path, help="JSON settings or a recommended_config.json file")
    parser.add_argument("--list-opponents", action="store_true")
    parser.add_argument("--details", action="store_true", help="include per-subgame statistics")
    args = parser.parse_args()
    if args.list_opponents:
        for name, bot in BY_NAME.items():
            print(f"{name:35} {bot.category}")
        return
    if args.rounds < 1 or len(args.opponents) < 2 or len(set(args.opponents)) != len(args.opponents):
        parser.error("use a positive number of rounds and at least two distinct opponent names")
    unknown = set(args.opponents) - BY_NAME.keys()
    if unknown:
        parser.error(f"unknown opponents: {', '.join(sorted(unknown))}")
    config = CONFIG
    if args.config:
        payload = json.loads(args.config.read_text())
        config = Config(**payload.get("settings", payload))
    name = "Entry"
    population = (variant(name, config), *(BY_NAME[key] for key in args.opponents))
    totals, ranks, games = tournament(population, args.seed, args.rounds, name)
    report = {"scores": totals, "ranks": ranks}
    if args.details:
        report["games"] = [asdict(game) for game in games]
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
