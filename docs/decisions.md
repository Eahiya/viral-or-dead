# Decisions

| Decision | Why |
|---|---|
| Python image is based on Ubuntu 24.04 (Python 3.12, FFmpeg 6.1) | One image gives FFmpeg and a Python version with good ML wheel support. The API and worker share it. |
| RQ for jobs | Small, Redis-based and enough for one worker. Celery would add settings we do not need. |
| The browser calls the API directly, with CORS limited to the web app | Avoids passing 200 MB uploads and live progress through Next.js. |
| TypeScript 6.0 and ESLint 9, not the newest majors | `typescript-eslint` does not support TypeScript 7 yet, and one of Next.js's lint plugins does not support ESLint 10. |
| Ports bind to 127.0.0.1 | There is no login yet, so nothing should be reachable from the network. |
| Fonts are bundled from npm | Builds do not depend on a font service, and visitors are not sent to one. |
| `/health` returns 503 with a full report when a service is down | Monitoring sees the failure, and the page can still say which part failed. |
| The upload is the raw request body, not a form | The 200 MB limit then applies while bytes arrive, instead of after the whole file is on disk. |
| Weak moments are ranked by loss beyond the usual loss for that second | Ranked by total loss, the first second would win on every video and tell the creator nothing. |
| No audio track means unknown, a silent track means quiet | A missing track is not evidence that viewers leave. |
| `scenedetect-headless` instead of `scenedetect` | Same project and author, without desktop display libraries a server does not need. |
| API and worker tests use SQLite in memory | Tests run without services. The migration was checked against the models on PostgreSQL. |
