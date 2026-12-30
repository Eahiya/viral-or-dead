# Progress

- [x] **Phase 0, Setup:** repository, Docker Compose, health checks, design tokens, status page
- [ ] **Phase 1, Vertical slice:** upload, job, basic features, heuristic curve, plain report
- [ ] **Phase 2, Full analysis:** speech, text, faces, caching, live progress
- [ ] **Phase 3, Hero UI:** scan and autopsy screens
- [ ] **Phase 4, Agent:** tools, loop, limits, trace, report, no-key fallback
- [ ] **Phase 5, Fix it:** rendering, simulation, comparison, download
- [ ] **Phase 6, Truth:** insights, calibration, evaluation, locked predictions, scoreboard
- [ ] **Phase 7, Ship:** landing page, login, rate limits, deployment

## Known gaps

- The queue has no jobs yet, so only the worker's heartbeat is tested, not a job running end to end.
- `migrations/versions` is empty. The first tables arrive in Phase 1.
- There are no automated browser tests. The status page was checked by script and by eye.
