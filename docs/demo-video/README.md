# Demo video

A 3-minute narrated walkthrough of GitKeeper with **autopilot** on, recorded on 3 December 2026.
Autopilot reviews, fixes and merges pull requests through the OpenCode CLI, using only Go-plan models.

**▶ [Watch the video](demo.mp4)** (MP4, 1080p, about 4.7 MB). English subtitles are burned
into the video and also provided as [`demo.srt`](demo.srt).

Every frame is tagged with what it is:

- **Real app** (green): screenshots of the real QML app, driven by the real autopilot code
  (`Autopilot.step`, `review_once`, `fix_once`, the ladders, the merge). GitHub and the
  OpenCode CLI are stand-ins that return realistic replies. The PR is Setu-mobile #18, with
  its real title, body and diff. Every status line, rest time and PR comment comes from that run.
- **Real app, autopilot off** (brown): the manual relay, from the 1 December recording.
- **Code facts** (brown): cards that set out the config, the loop and the safety rules exactly
  as the code has them.

It was recorded from `main` plus A13 (#163, last model per row and local rest times) and the
Settings scroll fix (#165).

## Scenes

| Time | Scene |
|---|---|
| 0:00 | Title |
| 0:13 | The autopilot loop |
| 0:34 | Setup: config and OpenCode Go login |
| 0:53 | The fox |
| 0:59 | Settings: model ladders |
| 1:19 | Reviews: autopilot line and Pause |
| 1:29 | Review ladder: limit, rest, read-only review |
| 1:47 | Fix ladder: push to the same branch |
| 1:56 | CI and re-review: approved |
| 2:04 | Auto-merge, pinned |
| 2:10 | The PR's comment trail |
| 2:17 | Pause and resume |
| 2:24 | What keeps it safe |
| 2:47 | Autopilot off: the manual relay |
| 2:59 | Close |

## How it was made

1. A Python harness started the app offscreen (`QT_QPA_PLATFORM=offscreen`, scale 1.5)
   through `compose()`, with autopilot enabled in the config. It ran four `Autopilot.step`
   calls (review → fix → re-review → merge) and grabbed the window after each one.
2. The first review model (kimi-k3.1-pro) was made to return a usage-limit error. That shows
   the real ladder moving to the next model and resting the first.
3. Cards were drawn with Pillow (Inter, DejaVu Sans Mono). Narration is Microsoft Edge neural
   TTS (`edge-tts`, voice en-GB-RyanNeural), one clip per sentence.
4. ffmpeg encoded one clip per sentence (H.264 CRF 20, AAC), joined them with the concat
   demuxer, and wrote the SRT from the clip timings.
