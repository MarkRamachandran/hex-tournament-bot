# Strategy development

These notes reconstruct the design decisions recorded during development.

## Start with expected value

The first prototype asked which move would have earned the most against recent opponent pairs. A joint clear-center estimate mattered because either opponent could block forward. The prototype worked against predictable opponents, but it could make the same concession every round. If it took an uncontested side for 3 and a rival held forward for 4, the rival pulled ahead. Deliberately colliding would deny the rival points, but the tournament objective is cumulative personal score.

## Treat early collisions as an investment

The initial hypothesis was that stubborn forward play could induce adaptive opponents to give way. We originally considered committing for 100–250 rounds. The first held-out tournaments favored a 10-round V6 instead. Default periodic prediction added 51.6 points per subgame in the staged ablation. Scheduled reacquisition lost 27.5 in that comparison, and the added conditional prediction in V8 recovered only 2.3.

## Preserve the sharing experiment

Against one persistent forward player, we offered two lateral rounds and reserved every third round for forward. The matched removal of sharing from tuned V6 showed a small average benefit of 6.9 points across 450 games. Sharing lowered scores in more games than it improved, but a few gains were large. We kept the short 15-round trial to limit the cost of trying.

That trial exposed a bug in the continuation rule. V6 could keep sharing for the rest of a game after a claimant gave up completely. In the 15-round claimant fixture, V9 took forward on round 27 and scored 3,945. V6 and V8 scored 3,296 at the same opening setting.

## Test against patient claimants

The 10-round V6 was first or second in the original selection tournaments but ninth or tenth out of 13 in the later adversarial field. When a 50-round claimant could keep forward after its initial commitment, V6 earned 2,955 and the claimant earned 3,940 in the isolated fixture. Extending only the opening to 100 rounds explained most of default V8's advantage in that field. That made the opponent mix central to deciding how long to hold forward.

## V9 selection

The final sweep compared V6, V8, and V9 at matching opening lengths and added distinct cutoffs for one or two blockers. V9 also looks for a newly clear center after sharing or conceding. Extensions require a substantial reduction in recent blocking while we keep trying forward. Evidence of improvement justifies a bounded test.

We selected the 100-round opening with a 60-round two-blocker cutoff, 24-round evidence-based extensions, and a 15-round sharing trial. It minimized worst-population regret among 51 tested configurations. A 10-round V6 had a higher raw minimum across the original sweep, while the selected V9 stayed closer to the best strategy across fields and won both fresh runs in the unseen stress field.

The extensions had a small average benefit of 1.6 points over the equivalent V9 with extensions disabled. Their worst-population regret tied. The cooldown can also delay recovery from some early strategy changes. These are limitations of the current design and useful boundaries for interpreting the results.

[Original analysis](results/analysis.md) · [Follow-up ablations](results/followup_attribution.csv) · [V9 sweep and confirmation](results/v9_report.md)
