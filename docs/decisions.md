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
