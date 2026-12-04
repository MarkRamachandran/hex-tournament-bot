"""Measure the real standalone move function under the 100 ms official alarm."""

import argparse
import json
import signal
import time
from pathlib import Path
from unittest.mock import patch

import hex_bot
from backtester import ROUNDS, TIME_LIMIT, play
from hex_bot import Config, MOVES
from opponents import BY_NAME, fixed, variant


FIXTURES = (
    ("unopposed", "Always L", "Always B"),
    ("contested", "Always F", "Always L"),
    ("two stubborn opponents", "Always F", "Always F / other"),
    ("negotiation", "Sharing recognizer", "Always B"),
    ("long-period forecast", "Cycle FRRBLFLBRLFRBLLRFRB", "Conditional EV"),
    ("midgame shift", "Half F then B", "EV 24"),
    ("reactive opponents", "Predictive copy", "Switch after collision"),
    ("random opponents", "Uniform", "Forward biased"),
)


class TooSlow(Exception):
    pass


def timeout(signum, frame):
    raise TooSlow


def opponent(name):
    return fixed("F", name) if name.endswith("/ other") else BY_NAME[name]


def validate(config, seed):
    old_handler = signal.signal(signal.SIGALRM, timeout)
    data = []
    try:
        with patch.object(hex_bot, "CONFIG", config):
            for i, (label, a, b) in enumerate(FIXTURES):
                focus = variant("Entry", config)
                trio = [focus, opponent(a), opponent(b)]
                shift = i % 3
                trio = trio[-shift:] + trio[:-shift] if shift else trio
                expected = play(trio, seed + i, focus_name="Entry", trace=True)
                seat = expected.names.index("Entry")
                history = [[], [], []]
                samples = []
                invalid = timeouts = mismatches = 0
                for _, *rest in expected.trace:
                    moves = rest[:3]
                    signal.setitimer(signal.ITIMER_REAL, TIME_LIMIT)
                    start = time.perf_counter()
                    try:
                        action = hex_bot.move(list(history[seat]), list(history[(seat + 1) % 3]),
                                              list(history[(seat + 2) % 3]))
                    except TooSlow:
                        timeouts += 1
                        action = None
                    except Exception:
                        action = None
                    finally:
                        elapsed = time.perf_counter() - start
                        signal.setitimer(signal.ITIMER_REAL, 0)
                    invalid += action not in MOVES
                    mismatches += action != moves[seat]
                    samples.append(elapsed)
                    for j, m in enumerate(moves):
                        history[j].append(m)
                assert len(samples) == ROUNDS
                data.append(dict(fixture=label, seat=seat, rounds=len(samples), points=expected.totals[seat],
                                 avg_ms=1000 * sum(samples) / len(samples),
                                 max_ms=1000 * max(samples), invalid=invalid, timeouts=timeouts,
                                 parity_mismatches=mismatches))
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, old_handler)
    summary = dict(calls=sum(row["rounds"] for row in data),
                   avg_ms=sum(row["avg_ms"] * row["rounds"] for row in data)
                   / sum(row["rounds"] for row in data),
                   max_ms=max(row["max_ms"] for row in data),
                   invalid=sum(row["invalid"] for row in data),
                   timeouts=sum(row["timeouts"] for row in data),
                   parity_mismatches=sum(row["parity_mismatches"] for row in data))
    return dict(summary=summary, fixtures=data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("results/live_validation.json"))
    parser.add_argument("--config", type=Path, help="JSON settings or a recommended_config.json file")
    args = parser.parse_args()
    selected = hex_bot.CONFIG
    if args.config:
        payload = json.loads(args.config.read_text())
        selected = Config(**payload.get("settings", payload))
    results = {"selected": validate(selected, 314269),
               "full_v8_default": validate(Config(), 314269)}
    args.out.write_text(json.dumps(results, indent=2) + "\n")
    for label, result in results.items():
        print(label, json.dumps(result["summary"]))
        assert all(result["summary"][key] == 0
                   for key in ("invalid", "timeouts", "parity_mismatches"))


if __name__ == "__main__":
    main()
