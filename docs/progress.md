# Progress

- [x] **Phase 0, Setup:** repository, Docker Compose, health checks, design tokens, status page
- [x] **Phase 1, Vertical slice:** upload, job, basic features, heuristic curve, plain report
- [x] **Phase 2, Full analysis:** speech, text, faces, caching, live progress
- [x] **Phase 3, Hero UI:** scan and autopsy screens
- [ ] **Phase 4, Agent:** tools, loop, limits, trace, report, no-key fallback
- [ ] **Phase 5, Fix it:** rendering, simulation, comparison, download
- [ ] **Phase 6, Truth:** insights, calibration, evaluation, locked predictions, scoreboard
- [ ] **Phase 7, Ship:** landing page, login, rate limits, deployment

## Known gaps

- The rules and their thresholds are guesses. They have only run on generated clips with a computer
  voice, never on a real reel.
- Speech times can be off by up to about half a second.
- On-screen text is read once per second after the hook, so text shown for less than a second can be
  missed. The reader is not set up for every script; Hindi and other Indic scripts are untested.
- The `base` speech model is chosen for speed. Accents, slang and speech over loud music are untested.
- Faces, brightness, beats and loop similarity are measured but no rule uses them yet.
- The verdict limits are hand-set and longer videos find them harder: under the current rules a
  video longer than about 43 s cannot be called viral, however good it is.
- The ranked fixes from the brief's report screen arrive with the agent in Phase 4. Until then the report
  shows weak moments and their evidence.
- The report was checked in Chromium only. Some phones record HEVC video, which not every browser can
  play; the report then says so and still works.
- There is no list of past analyses until Phase 6. A report is reachable only by its address.
- There are no automated browser tests. The flow was checked by script and by eye.
