# Hex V9 results

**Selected V9 100/60 +24.** Population-weighted mean 3178.6. Worst population 2918.7 and worst regret 129.2.

All candidates used a 60-round window and a 15-round sharing trial. Regret is the difference from the best tested policy in the same field, using the two-seed mean. Fields have equal weight regardless of opponent count. The V9 selection minimizes worst regret, with worst-population and average scores as tiebreaks.

| Population | V9 mean | Rankings | Regret |
|---|---:|---|---:|
| adaptive field | 3189.8 | 1/11, 1/11 | 72.6 |
| aggressive field | 2918.7 | 3/11, 3/11 | 129.2 |
| predictable field | 2995.9 | 4/11, 4/11 | 120.5 |
| confirmation mixed | 3117.7 | 1/11, 1/11 | 71.6 |
| confirmation adaptive | 3483.4 | 2/11, 2/11 | 24.8 |
| adversarial original | 3275.9 | 3/13, 3/13 | 0.0 |
| adversarial novel | 3299.7 | 3/12, 3/12 | 75.1 |
| novel strategy shifts | 3147.6 | 3/12, 3/12 | 15.1 |

| Strategy | Mean | Worst field | Worst regret | Mean rank | Worst rank |
|---|---:|---:|---:|---:|---:|
| V9 100/60 +24 | 3178.6 | 2918.7 | 129.2 | 2.50 | 4 |
| V6 100 | 3143.9 | 2895.3 | 189.1 | 2.38 | 4 |
| V8 100 | 3128.0 | 2881.8 | 193.6 | 2.62 | 4 |
| V6 10 | 3122.4 | 3016.3 | 353.8 | 3.56 | 9 |

## Confirmation

| Strategy | Equal-field mean | Worst field | Worst per-run regret | Ranks |
|---|---:|---:|---:|---|
| V9 100/60 +24 | 3157.6 | 2916.3 | 99.1 | 1–3 |
| V6 10 | 3077.6 | 3014.9 | 281.5 | 1–9 |
| V8 100 | 3086.7 | 2879.5 | 140.6 | 1–4 |
| V6 100 | 3092.8 | 2892.9 | 135.5 | 1–4 |

See the tournament CSVs for individual seed ranks and totals and the claimant CSV for all blocker counts, commitment lengths, and fallback types.
