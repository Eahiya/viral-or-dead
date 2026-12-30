# Viral or Dead

Upload a short vertical video and see the second viewers are predicted to swipe away, why, and how a
different cut might hold them longer.

**Status: Phase 2.** Upload a reel and get a heuristic retention curve based on cuts, motion, sound, speech
and on-screen text.
The rules are hand-set and have not been tested against real viewers.

## Run it

You need Docker with Compose and about 4 GB of free disk space. No API key is required. The first build
downloads a 145 MB speech model from Hugging Face; after that, analysis runs entirely on your computer.

```bash
docker compose up --build
```

Open http://localhost:3000. If something does not work, the System status page shows
which service is down. Uploads stay on your computer, in a Docker volume. To change ports, copy
`.env.example` to `.env`.

## Develop

You need Python 3.12 or later, [uv](https://docs.astral.sh/uv/) and Node.js 22 or later.

```bash
uv sync && npm --prefix apps/web ci
```

```bash
./scripts/check.sh
```

See [the brief](docs/brief.md), [decisions](docs/decisions.md) and [progress](docs/progress.md).
