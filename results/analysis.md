# Hex bot backtest

**Recommended entry** is `hex_bot.py` with **V6 tuned**. It averaged **3,128.7 points per 1,000-round subgame** (3.129 per round) across 270 selection subgames. It earned **844,741 total personal points** across the six full tournaments and ranked **1–2 out of 11**.

The 10th-percentile result was 2,885.8, the worst result was 2,424, and the standard deviation was 375.8. The paired mean advantage over V8 tuned was +14.4 points (161 wins, 14 losses, and 95 ties in personal score on identical opponent pairs). The simulated entrant mix is an assumption. A real field with a different mix of hardcoded or adaptive bots can change the ranking.

## Which components paid off

| Default strategy | Mean per game | Change from prior ablation | P10 | Worst |
|---|---:|---:|---:|---:|
| V0 Always F | 1,967.8 | — | 0.0 | 0 |
| V1 Always L | 2,594.8 | — | 1,500.0 | 0 |
| V1 Always R | 2,749.9 | — | 1,500.0 | 3 |
| V2 Adaptive lateral | 2,952.4 | — | 2,975.0 | 1,981 |
| V3 Full-history EV | 2,982.9 | +30.5 | 2,892.8 | 996 |
| V4 Claim + EV | 2,988.1 | +5.2 | 2,664.0 | 1,800 |
| V5 + Sharing | 2,977.7 | -10.3 | 2,664.0 | 1,800 |
| V6 + Periodicity | 3,029.4 | +51.6 | 2,667.0 | 2,000 |
| V7 + Reacquisition | 3,001.8 | -27.5 | 2,639.7 | 2,000 |
| V8 + Conditional models | 3,004.1 | +2.3 | 2,640.0 | 2,000 |

The V4–V8 rows use their initial settings for the ablation. V4 introduces a 100-round claim and switches the full-history fallback to a rolling window. The V4–V3 difference includes both changes. V5 through V8 each switch on the component named in the row.

- **Aggressive acquisition with rolling fallback** changed the matched mean by +5.2 points and improved 101 subgames while reducing 166.
- **Forward-sharing negotiation** changed the matched mean by -10.3 points and improved 21 subgames while reducing 114.
- **Periodicity** changed the matched mean by +51.6 points and improved 36 subgames while reducing 12.
- **Scheduled and adaptive reacquisition** changed the matched mean by -27.5 points and improved 8 subgames while reducing 130.
- **Conditional prediction and model selection** changed the matched mean by +2.3 points and improved 23 subgames while reducing 9.

## Configuration and parameter screening

The selected strategy is V6. The submission uses the values below. Lower-numbered variants ignore settings for components they do not use.

| Parameter | Selected value |
|---|---:|
| commitment | 10 |
| window | 60 |
| resistance | 0.43 |
| joint resistance | 0.42 |
| collision streak | 7 |
| negotiation | 15 |
| sharing sides | 2 |
| forward success | 0.75 |
| share enter margin | 0.02 |
| share exit margin | 0.15 |
| cooldown | 60 |
| clear streak | 3 |
| reinvasion | 12 |
| scheduled | 500 |
| period confidence | 0.82 |
| model gain | 0.025 |
| model min count | 5 |
| model window | 64 |
| model validation | 12 |
| model epoch | 24 |

The one-factor screen favored a 10-round initial claim (3,105.3 points on average). The lowest screened mean was 2,612.1 at 250 rounds. Settings were combined and compared on a larger development sample before evaluation.

The one-factor screen favored a 15-round negotiation trial (2,900.8 points on average). The lowest screened mean was 2,815.4 at 90 rounds. Settings were combined and compared on a larger development sample before evaluation.

## Held-out fields and confirmation

| Field | Mean per game | SD | Worst |
|---|---:|---:|---:|
| adaptive field | 3,253.6 | 422.3 | 2,781 |
| aggressive field | 3,015.6 | 134.9 | 2,955 |
| predictable field | 3,116.8 | 445.7 | 2,424 |

| Selected entry tournament | Seed | Rank | Total points |
|---|---:|---:|---:|
| adaptive field | 6901 | 1/11 | 146,509 |
| adaptive field | 9743 | 1/11 | 146,314 |
| aggressive field | 6901 | 1/11 | 135,701 |
| aggressive field | 9743 | 1/11 | 135,704 |
| predictable field | 6901 | 2/11 | 140,464 |
| predictable field | 9743 | 2/11 | 140,049 |
| confirmation mixed | 25121 | 1/11 | 140,708 |
| confirmation mixed | 67191 | 1/11 | 140,557 |
| confirmation adaptive | 25121 | 3/11 | 149,108 |
| confirmation adaptive | 67191 | 3/11 | 149,261 |

Confirmation used two additional field compositions and two new seeds, with configurations fixed before those games.

| Confirmation configuration | Mean per game | P10 | Worst |
|---|---:|---:|---:|
| V8 + Conditional models | 3,257.1 | 2,640.0 | 2,532 |
| V6 tuned | 3,220.2 | 2,955.0 | 2,664 |
| V8 tuned | 3,206.1 | 2,940.0 | 2,664 |
| V3 Full-history EV | 3,021.4 | 2,984.9 | 2,718 |

V8 + Conditional models led the separate confirmation by 36.9 points per game. That reversal shows the recommendation depends on the entrant mix.

## How the selected bot earned points

| Opponent category present | Subgames | Mean per game | P10 |
|---|---:|---:|---:|
| adaptive EV | 52 | 3,415.3 | 2,955.0 |
| cooperation | 18 | 2,960.0 | 2,955.0 |
| finite forward | 52 | 3,007.3 | 2,955.0 |
| hardcoded forward | 66 | 2,964.5 | 2,955.0 |
| periodic | 66 | 2,963.5 | 2,664.0 |
| predictive | 36 | 3,384.5 | 2,775.5 |
| random | 54 | 2,992.9 | 2,825.8 |
| reactive | 52 | 3,327.9 | 2,667.8 |
| static lateral/back | 36 | 3,421.1 | 2,803.5 |
| strategic | 66 | 3,033.4 | 2,955.0 |
| submission variants | 18 | 3,027.8 | 2,969.7 |

Each subgame contributes to every opponent category present, so category counts overlap.

| Move | Share of moves | Collision rate when played |
|---|---:|---:|
| F | 35.4% | 15.2% |
| L | 47.2% | 0.1% |
| R | 17.1% | 1.1% |
| B | 0.3% | 0.0% |

- Initial ownership met the 80% clear-center criterion in 60 of 270 games. The initial protected claim cost 7.0 zero-point rounds per subgame.
- 6 of 116 sharing trials passed. Failed trials averaged 4.4 zero-point forward rounds.

| Default reacquisition variant | Attempts | Profitable | Mean points gained per attempt |
|---|---:|---:|---:|
| V7 + Reacquisition | 251 | 29 | -8.9 |
| V8 + Conditional models | 254 | 30 | -7.0 |

Reacquisition profit compares the observed interval against the best fixed lateral or backward move on those rounds. It includes any ownership that the attempt established. Changing our move could also have changed later opponent behavior.

Clockwise seat rotations produced means of 3,225.1, 3,225.1, and 3,225.1 in the permutation tests. Swapping which opponent sat on the left changed the largest matchup mean by 202.0 points, against Conditional EV and Predictive copy. See `seating_matchups.csv` for both directions of each pairing.

## Sensitivity to hardcoded forward bots

| Hardcoded F share | Selected | Always F | Adaptive lateral | Full V8 default |
|---:|---:|---:|---:|---:|
| 0% | 3,246.7 | 2,576.2 | 2,928.0 | 3,252.2 |
| 10% | 3,168.4 | 1,975.5 | 2,972.7 | 3,111.9 |
| 20% | 3,117.0 | 1,685.5 | 2,974.2 | 3,044.2 |
| 30% | 3,078.4 | 1,409.6 | 2,965.1 | 2,955.6 |
| 40% | 3,045.4 | 960.5 | 2,980.1 | 2,848.1 |
| 50% | 3,005.0 | 594.3 | 2,976.6 | 2,762.4 |
| 80% | 2,973.4 | 44.2 | 3,000.0 | 2,688.5 |

Each sensitivity point enumerates the 45 possible opponent pairs in each of two 10-opponent fields with no replacement. The theoretical Always-F reference assumes every flexible opponent yields immediately. Under that assumption the expected score is 4,000 times the fraction of pairs without a hardcoded F entrant. The 13.4% break-even figure uses independent draws and a guaranteed 3,000-point lateral alternative.

## Validation and reproducibility

- The submission was timed with the runner’s 100 ms alarm and history copies over 8,000 live calls. It averaged **0.658 ms** with a **7.640 ms** maximum, 0 invalid moves, 0 timeouts, and 0 mismatches against the simulator.
- The selected strategy had 0 invalid moves and 0 timeouts on the held-out simulator path. `live_validation.json` measures the actual submission. The timing columns in `heldout_strategies.csv` measure the incremental simulation path.
- The simulator tested every trio in each round robin. It used distinct named entries, identical opponent seeds across candidates, and fresh histories per subgame. The heatmap averages all six seat permutations with two seeds per matchup.
- The one-factor screen used 18 full subgames per setting. The development confirmation used 38 per candidate configuration. The held-out selection used three 11-entrant fields and two new seeds per field. Different populations reused some standard opponent types. The tuning and evaluation games used different seeds and pairings.
- Model validation trains on a chronological prefix and scores on later completed rounds. Predictions forecast joint center availability directly. Backtest acceleration caches data from completed rounds and is checked against per-call replay.

The raw game records are in `experiments.json`. The CSV files contain the parameter screens, field rankings, category summaries, and aggregate strategy metrics. `hex_backtest.pdf` contains the charts.
