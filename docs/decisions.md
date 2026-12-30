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
| faster-whisper `base` model, built into the image | Fast enough on a laptop CPU, handles many languages, and needs no download on first use. To use another, change the download and `WHISPER_MODEL` in the `Dockerfile`. |
| One speech retry instead of five | Whisper retries repeated phrases. On a looping test clip this was three times faster with the same words. |
| RapidOCR instead of Tesseract | Its models ship in the package and it read styled overlay text correctly in a trial. |
| YuNet face detector stored in the repository | 320 KB, BSD licence, about 10 ms per frame, and no download step. |
| Text and faces are sampled twice a second in the hook, then once a second | Reading text is slow. Frames that barely change reuse the previous result. |
| Each step's result is stored with a version | Running an analysis again skips finished steps. Changing a step's version makes only that step run again. |
| Live updates carry the state in the database, not the message | A lost message can delay the page but never make it show something untrue. |
| Only counted progress is shown as a percentage | Steps that cannot count their work say "Running". |
| React's own `ViewTransition` for the move from thumbnail to scan to report | Next.js supports it without setup, and browsers without it simply skip the animation. |
| Motion for the playhead and the reveal | One shared value moves the video, the curve and the timeline without redrawing the chart 60 times a second. |
| Radix for tabs and the delete dialog | Keyboard and screen reader behaviour is already right, and it brings no styling. |
| Heartbeats are drawn on the curve, but only between true values | The line keeps its meaning, beat height shows the share still watching, and exact figures are written above the chart. |
| Hovering shows a moment, clicking or dragging moves the playhead | Hovering while the video plays does nothing, so playback is never interrupted by accident. |
| The rules and the AI agent share the same tools and the same checks | Neither can report evidence that was not measured, a gain that was not simulated, or an edit that did not help. |
| Our code attaches evidence and gains to a fix, not the AI model | The model picks a second and an edit. It cannot invent the numbers beside them. |
| A gain excludes what the shorter length gives | Otherwise cutting anything at all would look like an improvement. |
| The trace holds actions and findings written by our code | It can be replayed and checked. The model's reasoning is neither stored nor shown. |
| A hand-written loop on the Messages API instead of an agent framework | The limits, the trace and the fallback are the point of this phase, and they fit in one short file. |
| Looking for fixes is a separate job with lower priority | The report opens as soon as the analysis is done, and new uploads go first. |
| No default model name | Which model to pay for is the owner's choice, and names change. A key without a model uses the rules and says why. |
| Text over 20 characters is never sped up | The prediction would rise, but viewers could not finish reading. |
| The finished cut is measured again, not only the quick copy | The comparison then describes the file people download. |
| The two cuts share one clock from the start | It shows how long a viewer has waited in each. Matching scenes would hide what the edit does. |
| The compared curves are plain lines, without heartbeats | Beats on two crossing curves could not be told apart. The new cut is solid green and the original dashed. |
| Each piece of an edit opens the video by itself | Moving a late piece to the front would otherwise keep minutes of full-size frames in memory. |
| Searching for fixes again drops the new cut | It was made from edits that may no longer be recommended. |
| Calibration changes three multipliers, pulled towards 1 | Twenty reels cannot support more. One extreme reel must not rewrite the rules. |
| A calibration is used only if it beats the rules as written on reels it has not seen | Fitting always looks better on the reels it was fitted to. |
| At least 10 reels before any accuracy figure is shown | Fewer say more about the reels than about the rules. |
| A calibrated prediction is labelled `Trained model vX` and stores its multipliers | Fixes and new cuts are judged by the same model that made the report, even after a newer calibration. |
| The biggest drop is compared after the first 3 seconds | Every video loses most viewers at the start, so finding that drop would score 100% for any method. |
| Graphs are compared only at the points entered | Filling gaps would invent results. |
| A lead under 1 point over a baseline is not called a win | With so few reels it is as likely to be luck. |
| Locked predictions are copies that no route can change, and outlive their video | Otherwise a miss could be deleted. |
| A CSV import is all or nothing | A half-imported file is hard to correct. |
| One owner password instead of accounts | The app is for one creator, and team accounts are a non-goal. |
| Every route needs the login unless a short list says otherwise | A forgotten check on a new route then closes it instead of opening it. |
| Logins are random tokens in Redis, keyed together with the password | Logging out really ends a login, and changing the password ends all of them. |
| When Redis is down nobody can log in | Letting people in without a check would be worse than a short outage. |
| Caddy puts the web app and the API on one address | The login cookie can be strict, which also stops other sites from using it, and HTTPS needs no setup. |
| The bucket stays private and the browser gets links that expire after an hour | Videos do not have to pass through the API, and a copied link soon stops working. |
| The worker downloads a temporary copy from the bucket | FFmpeg and OpenCV read files. The copy is removed after the job, so deleting a video leaves none behind. |
| The demo on the start page is drawn by code | It uses real measurements of a generated reel, and no video file has to be committed. |
