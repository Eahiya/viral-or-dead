# Model card

## Current model: `heuristic-2`

**What it is:** hand-set rules in `packages/model/vod_model/heuristic.toml`. It has not been trained,
calibrated or evaluated, so there are no accuracy figures to report.

**Input:** time since the last cut, motion, loudness, speech and on-screen text for each second.
Faces, brightness, contrast, beats and loop similarity are measured but not used.

**Output:** the chance of leaving during each second, turned into a retention curve that can never rise.

**The shaded band** is the curve with every chance of leaving multiplied by 0.6 and by 1.6. It shows
sensitivity to the rules being wrong. It is not a statistical confidence interval.

**The verdict** is a playful label on the predicted retention score, which is the share of the video an
average viewer is predicted to watch. From 55% it says viral, from 35% survives, and below that dead. Both
limits are hand-set.

**Testing an edit** means predicting again for an edited copy. Any shorter video scores higher under these
rules, so the report separates that part from the rest. An edit is kept only if the rest is at least 0.5
points, because encoding a copy without any edit already moved the score by up to 0.2 points on six
generated clips. The same rules find the problem and judge the fix, so a gain is not independent evidence.

**Do not use it to** predict views, or as proof that an edit will keep viewers.

Measured evaluation against baselines arrives in Phase 6.
