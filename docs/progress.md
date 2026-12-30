# Progress

- [x] **Phase 0, Setup:** repository, Docker Compose, health checks, design tokens, status page
- [x] **Phase 1, Vertical slice:** upload, job, basic features, heuristic curve, plain report
- [ ] **Phase 2, Full analysis:** speech, text, faces, caching, live progress
- [ ] **Phase 3, Hero UI:** scan and autopsy screens
- [ ] **Phase 4, Agent:** tools, loop, limits, trace, report, no-key fallback
- [ ] **Phase 5, Fix it:** rendering, simulation, comparison, download
- [ ] **Phase 6, Truth:** insights, calibration, evaluation, locked predictions, scoreboard
- [ ] **Phase 7, Ship:** landing page, login, rate limits, deployment

## Known gaps

- The rules and their thresholds are guesses. They have only run on generated test patterns, never on a
  real reel. Motion thresholds in particular need checking against real footage.
- Speech, on-screen text and faces are not measured yet, so a talking head with one long shot is judged
  too harshly.
- The report page checks for progress every second. Server-Sent Events arrive in Phase 2.
- There is no list of past analyses until Phase 6. A report is reachable only by its address.
- There are no automated browser tests. The flow was checked by script and by eye.
