# Product brief

The owner's specification, lightly condensed. The honesty, engineering and design rules are in `CLAUDE.md`.

## Product

A creator uploads a short vertical video. An AI agent watches and listens, predicts the second viewers
will swipe away, explains why with evidence, and produces a better cut.

**10-second demo:** drop in a reel, watch the scan run, see the retention curve draw itself, and get a
verdict such as "Biggest drop predicted at 0:03. Your hook text appears at 0:04. Move it to the start."
Click "Fix it" and compare the two cuts side by side.

**Users:** small Instagram creators. The first is the owner's page, Mindset HQ (motivation reels).
It is also a solo semester 6 Agentic AI project and a resume piece, so the agent must make real tool
choices and predictions must be measured honestly.

**Non-goals for v1:** predicting view counts, scraping Instagram, auto-posting, payments, team accounts,
a mobile app.

## Stack

- Frontend: Next.js App Router, strict TypeScript, Tailwind CSS, Motion, accessible headless components,
  custom SVG retention chart
- Backend: FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL
- Jobs: Redis and a Python worker; progress over Server-Sent Events
- Storage: local folder in development, S3-compatible in production, behind one interface
- Video and ML: FFmpeg, PySceneDetect, faster-whisper, an OCR library, librosa, OpenCV, scikit-learn,
  LightGBM
- LLM: Anthropic API with tool use; model name from `ANTHROPIC_MODEL`. Check the official docs for model
  names and the tool-use format.
- If a choice causes a real problem, tell the owner and propose a replacement before switching.

## Analysis pipeline

Input: MP4 or MOV, 3 to 90 seconds, up to 200 MB. Warn on non-vertical video, but accept it.
Extract one row of features per second:

| Signal | Features |
|---|---|
| Visual | scene cuts, seconds since last cut, motion, brightness, contrast, face present, face size |
| Text | on-screen text present, amount of text, first time text appears |
| Speech | words per second, silence, time of first spoken word |
| Audio | loudness, loudness change, beat strength |
| Structure | position in video, total duration, hook window (first 3 s), similarity of last frame to first |

Store the transcript, scene list and features so a re-run does not repeat finished steps. A video with no
speech, no audio track or no text must still work.

## Prediction model

Model the chance of leaving at each second (a discrete-time hazard). Retention at second *t* is the
running product of `1 - hazard`, so the curve can never rise. No replays in v1.

- **Stage A, heuristic:** transparent weighted rules in a config file, each with a comment. Works with no
  training data.
- **Stage B, calibrated:** the owner enters real insights. Support any mix of a full or partial retention
  graph, average watch time (match to the area under the curve), and skip rate at about 3 seconds (match
  to one point; the exact second is settable). With about 20 reels, fit only a few calibration parameters
  with strong regularisation. Do not train a large model on 20 videos.
- **Stage C, trained:** a LightGBM hazard model, only once a large enough dataset is available.
  Investigate SnapUGC and other public datasets: check access, licence and real labels, then report to
  the owner before using one.

**Evaluation**
- Split by video, never by second. With small data, leave one video out.
- Baselines: the average curve of the training videos, and duration only.
- Report retention MAE, average-watch-time error, and how often the biggest drop is found within 1 second
  (only on reels with a retention graph).
- If the model does not beat the baselines, say so in the app and in `docs/model-card.md`.

**Prediction challenge:** lock in a prediction before posting (timestamped, cannot be edited), then enter
real results. A public scoreboard shows every locked prediction, including the misses.

## Agent

A real tool-using loop, not one long prompt. The agent decides what to investigate from what it has seen.

Tools: `get_video_summary()`, `get_transcript(start, end)`, `get_features(start, end)`,
`get_retention_prediction()`, `view_frames(timestamps)`, `simulate_edit(edit_plan)` (edits a temporary
copy, re-extracts features, predicts again), `submit_report(report)` (validated by schema).

Edit operations: trim, remove a segment, move a segment, speed up a segment, add hook text. Validate every
plan: times inside the video, no overlaps, at least 3 seconds left.

Behaviour:
1. Find the biggest predicted drops.
2. Investigate each with tools.
3. Form a cause and propose an edit.
4. Test it with `simulate_edit`.
5. Keep it only if predicted retention improves; otherwise try something else.
6. Submit at most 3 ranked fixes plus one combined edit plan.

Limits: 12 tool calls and 3 simulations per run, a timeout, and logged token use. Save the full trace so
the UI can replay it. Show tool actions and short findings, not hidden reasoning.

No API key: show the prediction and rule-based tips, labelled `Rule-based`.

The report must state that better predicted retention is an estimate, because the model has not proved that
the edit causes the gain.

## Screens

1. **Landing:** one bold line, a big drop zone, a live interactive demo curve labelled as a demo. No
   generic three-card feature grid.
2. **Scan:** the video plays while a scan line passes over it; real pipeline stages light up as they
   finish. Progress reflects job events, never a fake timer.
3. **Autopsy report (hero):** vertical video left, retention curve right, synced. Hovering or dragging on
   the curve scrubs the video. Drop points pulse and open their evidence. Below: a timeline with lanes for
   cuts, speech, text and loudness, then the ranked fixes.
4. **Fix it:** original and new cut side by side, playing in sync, both curves overlaid, download button.
5. **Agent trace:** step-by-step replay of tools used and findings.
6. **My reels:** past analyses, entry form for real insights, CSV import.
7. **Scoreboard:** locked predictions against reality, plus current model metrics.

Every screen has proper empty, loading, error and failed-job states.

## Design direction

A forensic lab for videos: precise, cinematic, a little dramatic. A professional editing tool, not a
template. Near-black neutral background, warm off-white text, signal green for alive, hot red for dead. No
purple gradients, no glass cards everywhere. One characterful display face, one clean text face, one
monospace face with tabular numbers for timecodes. Strong grid, dense where data matters, generous
elsewhere. The heartbeat line is the logo mark, the loading state and the hero chart.

Motion: the curve draws left to right in about 1.2 s, then drop points appear in order. The verdict lands
with one stamp-like movement. Shared-element transition from upload thumbnail to scan to report.
Micro-interactions 150 to 250 ms, larger transitions 400 to 600 ms. Animate transform and opacity where
possible; aim for 60 fps.

## Phases

- **0, Setup.** Done when one command opens a styled page that talks to the API.
- **1, Vertical slice:** upload, job, basic features (cuts, loudness, motion), heuristic curve, plain
  report page. Done when a real reel can be uploaded and shows a curve.
- **2, Full analysis:** speech, text, faces, caching, live progress. Done when a reel with no audio and a
  reel with no text both work.
- **3, Hero UI:** scan and autopsy screens with full design and motion. Screenshot at 375, 768 and
  1440 px, critique and fix before showing the owner.
- **4, Agent:** tools, loop, limits, trace, structured report, no-key fallback.
- **5, Fix it:** edit rendering, simulation, side-by-side comparison, download.
- **6, Truth:** insights entry, calibration, evaluation, locked predictions, scoreboard, model card.
- **7, Ship:** landing page, login, rate limits, deployment, README with architecture diagram, demo script
  for a 90-second video.
