# Model card

## Current model: `heuristic-1`

**What it is:** hand-set rules in `packages/model/vod_model/heuristic.toml`. It has not been trained,
calibrated or evaluated, so there are no accuracy figures to report.

**Input:** time since the last cut, motion and loudness for each second.

**Output:** the chance of leaving during each second, turned into a retention curve that can never rise.

**The shaded band** is the curve with every chance of leaving multiplied by 0.6 and by 1.6. It shows
sensitivity to the rules being wrong. It is not a statistical confidence interval.

**Do not use it to** predict views, or as proof that an edit will keep viewers.

Measured evaluation against baselines arrives in Phase 6.
