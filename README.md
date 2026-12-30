# Viral or Dead

Upload a short vertical video and see the second viewers are predicted to swipe away, why, and how a
different cut might hold them longer.

**Status: Phase 6.** Upload a reel, watch the scan, and get a report where the video, the predicted
retention curve and a timeline of cuts, speech, text and sound move together. Below it are up to three
fixes, tested on a copy of the video, and every step that led to them. "Fix it" renders the new cut, plays
it beside the original with both curves on one chart, and lets you download it.

The curve is an estimate from hand-set rules, and nobody knows yet how good it is. To find out, lock a
prediction before you post, enter the real numbers in "My reels", and compare them on the scoreboard. From
10 reels with results, the app can adjust its rules to them and measure itself against two simple baselines.

## Run it

You need Docker with Compose and about 4 GB of free disk space. No API key is required. The first build
downloads a 145 MB speech model from Hugging Face; after that, without a key, everything runs on your
computer.

```bash
docker compose up --build
```

Open http://localhost:3000. If something does not work, the System status page shows
which service is down. Uploads stay on your computer, in a Docker volume. To change ports, copy
`.env.example` to `.env`.

## Let an AI agent look for the fixes (optional)

Without a key, fixes come from fixed rules, are labelled `Rule-based` and cost nothing. With a key, an AI
agent decides what to investigate and which edits to test. To turn it on, copy `.env.example` to `.env`,
set `ANTHROPIC_API_KEY` and `ANTHROPIC_MODEL`, and start the app again.

The agent sends the measurements, the words that are said or shown, and up to a few frames of each video
to Anthropic, which charges for every run. A run stops at 12 tool calls, 3 tested edits, 6 minutes, or the
first reply that takes it past 200,000 tokens. If it stops early, the rules take over and the report says so.

## Develop

You need Python 3.12 or later, [uv](https://docs.astral.sh/uv/) and Node.js 22 or later.

```bash
uv sync && npm --prefix apps/web ci
```

```bash
./scripts/check.sh
```

See [the brief](docs/brief.md), [decisions](docs/decisions.md) and [progress](docs/progress.md).
