# Progress

- [x] **Phase 0, Setup:** repository, Docker Compose, health checks, design tokens, status page
- [x] **Phase 1, Vertical slice:** upload, job, basic features, heuristic curve, plain report
- [x] **Phase 2, Full analysis:** speech, text, faces, caching, live progress
- [x] **Phase 3, Hero UI:** scan and autopsy screens
- [x] **Phase 4, Agent:** tools, loop, limits, trace, report, no-key fallback
- [x] **Phase 5, Fix it:** rendering, simulation, comparison, download
- [x] **Phase 6, Truth:** insights, calibration, evaluation, locked predictions, scoreboard
- [x] **Phase 7, Ship:** landing page, login, rate limits, deployment setup, demo script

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
- The AI agent has never run against the live Anthropic API, because there was no key. Its loop was tested
  through the real library with scripted replies, so how good its fixes are is unknown.
- An edit is tested with the same rules that found the problem. A gain shows that the rules are satisfied,
  not that viewers stay.
- The fixed rules know few edits: trim an end, cut a gap, bring the creator's own text forward, or speed up
  a dull stretch. A still shot with speech over it only gets advice that was not tested.
- Hook text is drawn in one plain font. It has no emoji and no scripts such as Hindi, and such plans are
  refused.
- Testing three edits of a 90 s video took about a minute and a half. The report can be read meanwhile.
- The report was checked in Chromium only. Some phones record HEVC video, which not every browser can
  play; the report then says so and still works.
- The new cut is at most 1080 by 1920 and 60 frames per second. HDR video, which many phones record, is
  untested and may come out with different colours.
- Making the new cut of an 84 s full-size test video took about 70 s, because it is also measured again.
- Edits are all or nothing: a creator cannot yet leave out one of the fixes or change a time.
- No real result has ever been entered. Calibration was tested with simulated results only, so nothing is
  known yet about how good the predictions are.
- "Locked before posting" rests on trust: the app knows when a prediction was locked and when results were
  entered, not when the reel was posted. Someone with access to the database could also change a row.
- Deleting a video keeps its locked prediction, file name and results on the scoreboard, on purpose.
- Uploading the same reel twice and entering results for both lets the evaluation learn from a copy of the
  reel it is judged on, which makes it look better than it is. The app does not detect this.
- Finished reports keep the prediction they were made with. To use a new calibration, upload again.
- The demo page is online at https://viral-or-dead.vercel.app. The full app is not: analysing a video needs about
  1 GB of memory, more than the free hosting that was looked at offers.
- The public setup has run end to end on one machine with a local certificate, never on a public address.
- Bucket storage was tested against a stand-in for S3, not against a real provider.
- The login is one password without a second factor or a way to reset it, other than changing `.env`.
- The rate limits count in fixed blocks of time, so up to twice the limit can pass around the change of a block.
- The model trained on public engagement data (Stage C in the brief) was not built. It needs a dataset with a
  suitable licence.
- There are no automated browser tests. The flow was checked by script and by eye.
