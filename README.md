# Hex tournament bot

A Python 3.10+ entry for a repeated three-player Hex tournament. In each simultaneous round, a bot can move forward (`F`, 4 points), left or right (`L` or `R`, 3 points), or backward (`B`, 2 points). Forward and lateral collisions score zero. Backward is always safe. Tournament rank is based on cumulative personal points.

The selected V9 starts with a 100-round forward commitment and uses a 60-round cutoff when both opponents persistently block. It can extend the opening when blocking declines across two consecutive observation windows. It tests forward sharing for 15 rounds and checks for a chance to reclaim an open center. The entry reconstructs its state from completed histories each time `move(mine, left, right)` is called.

## Run locally

```sh
python3 backtester.py --list-opponents
python3 backtester.py --seed 42 "Always F" "Cycle FFL" "EV 24"
python3 -m unittest discover -s tests -v
```

Copy the root `hex_bot.py` into the official runner's `bots/` directory when entering the tournament. Keep the rest of this repository outside that directory.

## Results

In the two-seed sweep across eight populations, V9 averaged **3,178.6 points per 1,000-round subgame**, with **2,918.7** in its lowest-scoring population. It had the lowest worst-population regret (**129.2 points**) among 51 tested configurations. In fresh confirmation runs it averaged **3,157.6** and placed **1st–3rd**.

The recorded live check timed 8,000 calls under the official 100 ms alarm, with a maximum of **10.15 ms**, zero timeouts, and zero mismatches with the simulator. To reproduce a live timing check, run `python3 validate_live.py --out results/local_live.json` on a platform with `SIGALRM` and `setitimer`.

- [V9 report](results/v9_report.md) and [per-seed tournament results](results/v9_tournaments.csv)
- [Fresh confirmation](results/v9_confirmation.csv) and [claimant comparisons](results/v9_claimants.csv)
- [Earlier strategy results](results/analysis.md) and [development notes](strategy.md)

## Repository layout

| Path | Purpose |
|---|---|
| `hex_bot.py` | Standalone tournament submission |
| `backtester.py` | Scoring, matchup simulation, and round-robin ranking |
| `opponents/` | Shared baseline policies, including fixed, random, periodic, reactive, and predictive opponents |
| `benchmark_v9.py` and `followup.py` | Adversarial lineups and their additional opponent policies |
| `tests/` | Score rules, simultaneous histories, stateless replay, phase logic, and prediction |
| `results/` | Recorded scores, rank tables, timing, plots, and experiment data |

The V9 sweep and confirmation can be rerun with `python3 benchmark_v9.py`, `python3 confirm_v9.py`, and `python3 report_v9.py`. They take several minutes. The older chart generator uses Matplotlib.
