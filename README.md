# Viral or Dead

**Find the second viewers are predicted to swipe away, see why, and test a better cut.**

**[Try the demo report](https://viral-or-dead.vercel.app)** in your browser. To analyse your own videos, [run the app](#quick-start).

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.12](https://img.shields.io/badge/python-3.12-3776ab)
![Next.js 16](https://img.shields.io/badge/next.js-16-black)
![FastAPI](https://img.shields.io/badge/fastapi-009688)
![PostgreSQL 18](https://img.shields.io/badge/postgresql-18-4169e1)
![API key: optional](https://img.shields.io/badge/api%20key-optional-2fd07f)

Upload a short vertical video. Viral or Dead measures its cuts, movement, sound, speech and on-screen text,
predicts how many viewers are still watching at every second, and explains each big drop with the signal
behind it. It then tests edits on a copy, renders the new cut and plays it beside the original.

It runs on your own computer with Docker, on an ordinary CPU, without an API key. You can also
[put it online](docs/deployment.md) behind a login.

![A tour: a reel is uploaded and scanned, the report shows the predicted curve, and the new cut plays beside the original](docs/images/demo.gif)

<sub>Waiting times are sped up. The reel is a demo clip, drawn and voiced by a computer. Every percentage is
an estimate.</sub>

> [!IMPORTANT]
> **How accurate is it? Nobody knows yet.** The curve comes from hand-set rules that have not been checked
> against real viewers. The app says so on every prediction, and has the tools to
> [find out](#checking-it-against-real-viewers). It predicts where people leave, not whether a video goes
> viral: "Viral", "Survives" and "Dead" are playful labels for the predicted share watched.

## Contents

- [Features](#features)
- [Screenshots](#screenshots)
- [Quick start](#quick-start)
- [How it works](#how-it-works)
- [Checking it against real viewers](#checking-it-against-real-viewers)
- [The optional AI agent](#the-optional-ai-agent)
- [Architecture](#architecture)
- [Put it online](#put-it-online)
- [API](#api)
- [Configuration](#configuration)
- [Privacy and security](#privacy-and-security)
- [Development](#development)
- [Project structure](#project-structure)
- [Limitations](#limitations)
- [Roadmap](#roadmap)
- [Documentation](#documentation)
- [License](#license)

## Features

**The report**
- A predicted retention curve with a shaded band that shows how unsure the rules are.
- The biggest drops, each with a timestamp and the measurement behind it, such as "Sound is 47 dB below its
  usual level".
- The video, the curve and a timeline of cuts, speech, text and sound move together. Drag anywhere to see that
  moment.

**The fixes**
- Up to three edits: trim, remove a gap, move a part, change speed or add hook text.
- Each edit is made on a temporary copy, measured again and predicted again. Edits that do not help are dropped.
- Any shorter video scores higher, so that part of the gain is always shown separately.
- "Step by step" lists everything that was checked and tested.

**The new cut**
- "Fix it" renders the tested edits, plays both versions side by side and draws both curves on one chart.
- Download the result as an MP4. The original is never changed.

**The scoreboard**
- Lock a prediction before you post. No button and no API route can change it afterwards.
- Enter real results by hand or by CSV, and see hits and misses together.
- With 10 or more reels, adjust the rules to your own audience and measure them against two simple baselines.

## Screenshots

| The report | The new cut |
|---|---|
| ![The report: verdict, video, predicted curve with three marked drops, and a timeline of signals](docs/images/report.png) | ![The original and the new cut side by side, with both predicted curves on one chart](docs/images/compare.png) |

| The fixes | The scoreboard |
|---|---|
| ![Two fixes with their evidence and predicted gain, and every step that led to them](docs/images/fixes.png) | ![A locked prediction that is waiting for real results](docs/images/scoreboard.png) |

| The start page, with a demo to try | My reels |
|---|---|
| ![The start page with its upload area and an interactive demo](docs/images/landing.png) | ![The form for real watch time, skip rate and retention graph](docs/images/reels.png) |

| On a phone |
|---|
| ![The start page, the report and the comparison on a phone](docs/images/phone.png) |

## Quick start

You need [Docker](https://docs.docker.com/get-docker/) with Compose and about 4 GB of free disk space.

```bash
git clone https://github.com/Eahiya/viral-or-dead.git
```

```bash
cd viral-or-dead
```

```bash
docker compose up --build
```

Open **http://localhost:3000** and drop in an MP4 or MOV of 3 to 90 seconds, up to 200 MB.

The first build downloads a 145 MB speech model from Hugging Face. If something does not work, the System
status page shows which service is down.

## How it works

```mermaid
flowchart LR
    A[Upload] --> B[Measure<br/>every second]
    B --> C[Predict<br/>retention]
    C --> D[Explain<br/>the drops]
    D --> E[Test edits<br/>on a copy]
    E --> F[Render<br/>the new cut]
    C -.-> G[Lock the<br/>prediction]
    G -.-> H[Compare with<br/>real results]
    H -. adjust the rules .-> C
```

### 1. Measure

Each step stores its result, so running an analysis again skips the finished steps.

| Step | Tools | What it measures |
|---|---|---|
| Picture | FFmpeg, PySceneDetect | Cuts, movement, brightness, contrast, how well the end loops |
| Sound | FFmpeg, librosa | Loudness and beats |
| Faces | OpenCV with YuNet | How much of the frame a face fills |
| Text | RapidOCR | Words on screen and when they appear |
| Speech | faster-whisper | Spoken words with their times |

### 2. Predict

Every second gets a **hazard**: the chance that someone still watching leaves during it.

$$h_t = \text{base} + \text{opening}_t + \sum_i w_i \cdot s_{i,t} \qquad\qquad R_t = \prod_{k \le t} (1 - h_k)$$

Retention $R_t$ is what is left after each loss, so the curve can never rise. Each signal strength $s$ runs
from 0 to 1.

| Signal | Starts to count | Counts fully | Weight |
|---|---|---|---|
| Same shot | 3 s without a cut | 8 s | 0.025 |
| Little movement | 1.5% change between frames | 0.3% | 0.020 |
| Quiet | 10 dB below the usual level | 25 dB | 0.030 |
| Nothing said or written | half of the second | all of it | 0.020 |

Signals count 1.5 times as much in the first 3 seconds. While someone speaks, a still picture counts less.
Faces, brightness, contrast, beats and looping are measured but not used yet. All of these numbers are guesses
and live in one commented file,
[`heuristic.toml`](packages/model/vod_model/heuristic.toml).

The score is the share of the video an average viewer is predicted to watch: from 55% the label is "Viral", from
35% "Survives", and below that "Dead".

### 3. Test and render

```mermaid
flowchart TD
    A[Biggest predicted drops] --> B[Look at the evidence:<br/>words, sound, picture]
    B --> C[Propose an edit]
    C --> D[Make the edit on a temporary copy]
    D --> E[Measure and predict again]
    E --> F{Gain of at least 0.5 points<br/>beyond being shorter?}
    F -- yes --> G[Keep it]
    F -- no --> H[Drop it]
    G --> I{Another drop and<br/>fewer than 3 tests?}
    H --> I
    I -- yes --> B
    I -- no --> J[Report the kept fixes]
    J --> K[Fix it: render at full quality,<br/>measure once more, compare]
```

The same rules find a problem and judge its fix. A gain shows that the rules are satisfied, not that real
viewers stay.

## Checking it against real viewers

```mermaid
flowchart TD
    A[Lock the prediction] --> B[Post the reel]
    B --> C[Enter the real watch time,<br/>skip rate or retention graph]
    C --> D[Scoreboard: hit or miss]
    C --> E{10 or more reels<br/>with results?}
    E -- no --> F[No accuracy figures are shown]
    E -- yes --> G[Leave out one reel at a time,<br/>learn from the others, predict it]
    G --> H{Better than the rules<br/>as written?}
    H -- yes --> I[New predictions use<br/>Trained model vX]
    H -- no --> J[Keep the rules as written]
    G --> K[Compare with two baselines:<br/>average curve and length only]
```

- Calibration changes only three numbers: the usual loss, the opening and the weight of weak signals. They are
  pulled towards the original rules, because a few dozen reels cannot support more.
- If the model does not clearly beat the baselines, the scoreboard says so.
- **There are no accuracy figures in this README because no real results have been entered yet.**

The [model card](docs/model-card.md) has the full method and its limits.

## The optional AI agent

Without a key, fixes come from fixed rules, are labelled `Rule-based` and cost nothing. With a key, an AI agent
chooses what to investigate and which edits to test. It works through the same tools and the same checks: it
cannot report evidence that was not measured or a gain that was not simulated.

To turn it on, copy the example settings, fill in `ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL`, and start the app
again.

```bash
cp .env.example .env
```

The agent sends the measurements, the words that are said or shown, and up to a few frames of each video to
Anthropic, **which charges for every run**. A run stops at 12 tool calls, 3 tested edits, 6 minutes, or the first
reply that takes it past 200,000 tokens. If it stops early, the rules take over and the report says so.

The agent has been tested with scripted replies only, never against the live API.

## Architecture

```mermaid
flowchart LR
    U[Browser] --> W[Web app<br/>Next.js, React]
    U <-->|uploads, reports,<br/>live progress| A[API<br/>FastAPI]
    A --> P[(PostgreSQL)]
    A --> V[(Uploads volume)]
    A -->|jobs| R[(Redis)]
    R --> K[Worker<br/>FFmpeg, Whisper, OCR]
    K --> P
    K --> V
    K -->|progress| R
    K -. only with a key .-> C[Anthropic API]
```

| Layer | Technology |
|---|---|
| Web | Next.js 16, React 19, TypeScript 6, Tailwind CSS 4, Motion, Radix UI |
| API | FastAPI, Pydantic, SQLAlchemy 2, Alembic, server-sent events |
| Jobs | RQ on Redis 8 |
| Data | PostgreSQL 18, files in a Docker volume |
| Analysis | FFmpeg, PySceneDetect, OpenCV, librosa, faster-whisper, RapidOCR |
| Model | Hand-set hazard model, calibrated with SciPy |
| Online | Caddy for HTTPS, an optional S3-compatible bucket for videos |
| Tests | pytest, Vitest, Ruff, mypy, ESLint |

## Put it online

One command starts a public copy on your own server, with HTTPS, one owner password and rate limits.

```mermaid
flowchart LR
    U[Browser] -->|HTTPS| C[Caddy]
    C -->|/api| G{Logged in?}
    C -->|everything else| W[Web app]
    G -- yes --> A[All of the API]
    G -- no --> B[Scoreboard and login only]
    A --> S[(Uploads volume<br/>or S3 bucket)]
```

Follow the [deployment guide](docs/deployment.md).

## API

The API runs on http://localhost:8000, with interactive documentation at http://localhost:8000/docs.

| Method and path | Purpose |
|---|---|
| `POST /analyses` | Upload a video and start its analysis |
| `GET /analyses/{id}` | The status and the report |
| `DELETE /analyses/{id}` | Delete the video, the report and derived files |
| `POST /analyses/{id}/retry` | Run a failed analysis again |
| `GET /analyses/{id}/content` | Spoken words and on-screen text |
| `GET /analyses/{id}/video` | The uploaded video |
| `GET`, `POST /analyses/{id}/fixes` | Read the fixes, or look for them |
| `GET`, `POST /analyses/{id}/cut` | Read the new cut, or make it |
| `GET /analyses/{id}/cut/video` | The new cut as an MP4 |
| `GET`, `POST /analyses/{id}/lock` | Read the locked prediction, or lock it |
| `PUT /analyses/{id}/insights` | Save real results |
| `GET /reels`, `GET /reels.csv` | All reels, as JSON or CSV |
| `POST /reels/import` | Import real results from a CSV file |
| `GET /scoreboard` | Locked predictions and model figures |
| `POST /calibrations` | Adjust the rules to the real results |
| `GET`, `POST`, `DELETE /session` | See whether you are logged in, log in, log out |
| `GET /health`, `GET /health/live` | State of every service, or of the API alone |

Live progress is sent as server-sent events from `/analyses/{id}/events`, `/analyses/{id}/fixes/events` and
`/analyses/{id}/cut/events`.

## Configuration

Everything has a working default. To change something, copy `.env.example` to `.env`.

| Variable | Default | Purpose |
|---|---|---|
| `WEB_PORT` | `3000` | Port of the web app |
| `API_PORT` | `8000` | Port of the API. Build again after changing it |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | `vod` | Local database login |
| `ANTHROPIC_API_KEY` | empty | Turns on the AI agent, together with the model |
| `ANTHROPIC_MODEL` | empty | The model the agent uses |

A public copy has a few more, listed in the [deployment guide](docs/deployment.md).

## Privacy and security

- Videos stay in a Docker volume on your computer. Without a key, nothing about them is sent anywhere.
- Deleting an analysis deletes its video and derived files. A **locked** prediction, its file name and its
  results stay on the scoreboard, so that a miss cannot be hidden.
- Uploads are checked by their real content, not their file extension, and stored under random names.
- Text inside a video is treated as material to analyse, never as instructions to the agent.
- On your own computer there is no login, and ports are open to this computer only. **To put the app on the
  internet, use the [public setup](docs/deployment.md)**, which will not start without a password.
- In the public setup every route needs the login unless it is on a short list of public ones. The scoreboard is
  public, including the file names of locked reels.

## Development

You need Python 3.12 or later, [uv](https://docs.astral.sh/uv/), Node.js 22 or later and FFmpeg.

```bash
uv sync && npm --prefix apps/web ci
```

This runs every linter, type check and test at the same time. The tests need no running services.

```bash
./scripts/check.sh
```

## Project structure

```
apps/
├── web/        # Next.js app: upload, scan, report, comparison, My reels, scoreboard
├── api/        # FastAPI routes, database models and migrations
└── worker/     # Background jobs: analysis, fixes, rendering
packages/
├── analysis/   # Measures the video, applies and renders edits
├── model/      # Hazard maths, rules, calibration, evaluation
└── agent/      # Tools, AI agent loop and the rule-based fallback
deploy/         # HTTPS and routing for a public copy
docs/           # Deployment guide, model card, decisions, progress, demo script, original brief
scripts/        # check.sh
```

## Limitations

- The rules have only run on generated clips with a computer voice, never on a real reel.
- Under the current rules a video longer than about 43 seconds cannot be called "Viral", however good it is.
- The shaded band shows what happens if the rules are too harsh or too kind. It is not a confidence interval.
- Text in Hindi and other Indic scripts is untested, and added hook text has no emoji.
- Checked in Chromium only. HDR video is untested.
- The public setup was tested on one machine, not yet on a public address.

The [progress page](docs/progress.md) lists every known gap.

## Roadmap

- [x] Analysis, prediction and live progress
- [x] Report with synchronised video, curve and timeline
- [x] Tested fixes, with an optional AI agent
- [x] New cut with side-by-side comparison
- [x] Real results, calibration, locked predictions and scoreboard
- [x] Interactive demo, login, rate limits and a public setup
- [ ] First evaluation on real reels

## Documentation

- [Deployment](docs/deployment.md): a public copy with HTTPS and a login
- [Model card](docs/model-card.md): what the model does, how it is evaluated and when not to use it
- [Decisions](docs/decisions.md): what was chosen and why
- [Progress](docs/progress.md): phases and known gaps
- [Demo script](docs/demo-script.md): a 90-second video, shot by shot
- [Brief](docs/brief.md): the original goal and rules

## License

Released under the [MIT License](LICENSE). Copyright © 2026 Eahiya Azad.

The licence covers this project's code. The bundled YuNet face detector is by Shiqi Yu, under its own
[BSD 3-Clause licence](packages/analysis/vod_analysis/models/yunet.LICENSE). Other libraries, models and fonts
keep their own licences.
