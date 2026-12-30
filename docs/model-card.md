# Model card

## The rules: `heuristic-2`

**What it is:** hand-set rules in `packages/model/vod_model/heuristic.toml`. No real results have been
entered yet, so there are no accuracy figures to report.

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

## The calibrated model: `Trained model vX`

**What it is:** the same rules, with three parts multiplied by numbers learned from the owner's real reels:
the usual loss per second, the extra loss in the opening, and the weight of weak signals.

**What it learns from:** any mix of average watch time, skip rate at a chosen second, and a full or partial
retention graph. Every reel counts the same, however much was entered. Replays count as one full watch.

**Regularisation:** the numbers are pulled towards 1. Both strengths, `NOISE` and `SPREAD` in
`packages/model/vod_model/calibration.py`, are hand-set guesses.

**When it is used:** from 10 reels with results, and only if it beats the rules as written.

## Evaluation

Each reel is left out once, everything else is learned from the other reels, and the left-out reel is
predicted. Two baselines get the same treatment: the average real curve, and a guess from the video's length
alone. The scoreboard shows the figures and says when the model does not clearly beat them.

| Figure | Meaning |
|---|---|
| Typical gap | Root mean square gap between prediction and results, over everything entered |
| Curve error | Mean absolute error at the graph points entered |
| Watch time error | Mean absolute error of the average watch time |
| Biggest drop found | Within 1 second, after the first 3 seconds, on graphs with a point for every second |

**Results on real reels: none yet.** The code was checked on simulated results whose true multipliers were
known, and it moved towards them. That tests the maths, not the predictions.

**Limits:** all reels come from one creator, so nothing here says how the model does for anyone else. A locked
prediction is a hit when the result lands in the shaded range, which is wide, so hits are not strong evidence.
