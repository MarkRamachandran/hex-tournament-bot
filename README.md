# Hex Tournament Bot

A Python-based competitive strategy bot for a repeated three-player game, combining game theory, probabilistic opponent modeling, expected value maximization, and robust parameter optimization.

## Game Overview

In each simultaneous round, three competing bots choose one of four moves:

| Move | Points | Risk |
|---|---:|---|
| Forward (F) | 4 | Collision |
| Left (L) | 3 | Collision |
| Right (R) | 3 | Collision |
| Backward (B) | 2 | None |

Collisions yield zero points. Backward is always safe. Tournament rankings are determined by cumulative personal points.

The objective is to maximize long-term payoffs against opponents with unknown and potentially adaptive strategies.

## Strategy

The final implementation (V9) combines several strategic approaches:

- **Strategic commitment:** Initially contest forward, sacrificing short-term expected value to encourage opponents to concede the highest-paying position.
- **Cooperative signaling:** Attempt to establish profitable sharing arrangements with persistent blockers through recognizable movement patterns.
- **Expected value maximization:** Estimate collision probabilities using recent opponent behavior, accounting for joint probabilities rather than assuming independence.
- **Predictive modeling:** Detect periodic and conditional opponent behavior, adopting predictive models when they outperform historical frequency estimates on separate validation data.
- **Dynamic adaptation:** Exploit temporary openings, reclaim abandoned positions, and use cooldowns and asymmetric thresholds to prevent excessive strategy switching.
- **Robust optimization:** Calibrate parameters through backtesting and minimax regret analysis across diverse opponent populations.

The strategy balances immediate expected payoff against the potential long-term benefits of influencing opponent behavior.

See [strategy.md](strategy.md) for detailed strategy and development notes.

## Backtesting and Optimization

A custom backtesting framework evaluates the bot against fixed, random, periodic, reactive, and predictive opponents.

51 strategy configurations were evaluated across eight tournament populations using two seeds. Parameters were selected using minimax regret rather than exclusively maximizing average performance, reducing dependence on the composition of the tournament field.

The selected configuration was subsequently evaluated in fresh confirmation runs.

## Results

| Metric | V9 Performance |
|---|---:|
| Average benchmark score per 1,000 rounds | 3,178.6 |
| Lowest-scoring benchmark population | 2,918.7 |
| Worst-population regret | 129.2 |
| Fresh confirmation average | 3,157.6 |
| Simulated tournament placements | 1st–3rd |
| Maximum observed execution time | 10.15 ms |
| Tournament execution limit | 100 ms |
| Validated function calls | 8,000 |
| Timeouts | 0 |
| Mismatches with simulator | 0 |

V9 achieved the lowest worst-population regret among the 51 tested configurations.

These results reflect simulated tournament performance. Actual performance depends on the strategies employed by competing bots.

### Detailed Results

- [V9 benchmark report](results/v9_report.md)
- [Per-seed tournament results](results/v9_tournaments.csv)
- [Fresh confirmation results](results/v9_confirmation.csv)
- [Claimant comparisons](results/v9_claimants.csv)
- [Earlier strategy experiments](results/analysis.md)

## Technical Implementation

The standalone tournament bot uses only the Python standard library and reconstructs its internal state from completed move histories each time `move(mine, left, right)` is called, satisfying the tournament's stateless execution requirement.

The testing framework covers scoring rules, simultaneous move histories, stateless replay, strategic phase transitions, and opponent prediction.

## Repository Layout

| Path | Purpose |
|---|---|
| `hex_bot.py` | Standalone tournament submission |
| `backtester.py` | Matchup simulation and tournament scoring |
| `opponents/` | Baseline and adaptive opponent policies |
| `optimize.py` | Strategy parameter optimization |
| `benchmark_v9.py` | V9 benchmark experiments |
| `tests/` | Automated correctness tests |
| `results/` | Benchmark data, reports, and plots |
| `strategy.md` | Detailed strategic reasoning |

## Running Locally

Requires Python 3.10 or later.

List available opponents:

```sh
python3 backtester.py --list-opponents
```

Run an example tournament:

```sh
python3 backtester.py --seed 42 "Always F" "Cycle FFL" "EV 24"
```

Run automated tests:

```sh
python3 -m unittest discover -s tests -v
```

### Reproducing Benchmarks

```sh
python3 benchmark_v9.py
python3 confirm_v9.py
python3 report_v9.py
```

These experiments take several minutes.

### Execution-Time Validation

```sh
python3 validate_live.py --out results/local_live.json
```

Timing validation requires a platform supporting `SIGALRM` and `setitimer`. The older chart generator requires Matplotlib.

### Tournament Submission

Copy only `hex_bot.py` into the official runner's `bots/` directory. Keep the rest of the repository outside that directory.
