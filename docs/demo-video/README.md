# Demo video

A 3-minute narrated walkthrough of GitKeeper's **black UI**, recorded on 7 December 2026.
Autopilot reviews, fixes and merges pull requests through the OpenCode CLI, using only Go-plan models.

**▶ [Watch the video](https://github.com/user-attachments/assets/3eb8fed0-ed9e-472c-bce1-b2f84e6e5d8e)** (MP4, 1080p,
about 4.2 MB). English subtitles are burned into the video and also provided as [`demo.srt`](demo.srt).

Every frame is tagged with what it is:

- **Real app** (green): QML renders of the real black UI on `main`, with representative PR data
  (Setu-mobile #18) and the same autopilot states the app shows. The flow is the one the relay
  implements; the model and GitHub replies are representative, not a live run.
- **Code facts** (orange): cards with the config, the loop and the safety rules exactly as the
  code has them.

It was recorded from `main` after the black UI integration (#189), which already includes
A13 (#163, last model per row and local rest times) and the Settings scroll fix (#165).

## Scenes

| Time | Scene |
|---|---|
| 0:00 | Title |
| 0:14 | The autopilot loop |
| 0:37 | Setup: config and required checks |
| 0:47 | Setup: OpenCode Go login |
| 0:54 | Run the companion |
| 0:58 | The fox: the black-UI home screen |
| 1:04 | Settings: the two model ladders |
| 1:18 | Settings: Save and Reset |
| 1:26 | Reviews: autopilot line and Pause |
| 1:37 | Review ladder: limit, rest, read-only review |
| 1:56 | Fix ladder: worker prompt, same branch |
| 2:09 | Re-review: ready to merge |
| 2:20 | The PR's comment trail |
| 2:27 | Pause and resume |
| 2:35 | Safety: read-only reviewer |
| 2:43 | Safety: pinned merge |
| 2:48 | Safety: three strikes |
| 3:02 | Autopilot off: the manual relay |
| 3:13 | Close |

## How it was made

1. A Python QML harness rendered the black UI at 900×620 (1.5× scale) in the home, review,
   settings, pause and manual states, with representative Setu-mobile #18 data.
2. Cards were drawn with Pillow (Segoe UI, Consolas) using the app's `Theme` colours.
3. Narration is Microsoft Edge neural TTS (`edge-tts`, voice `en-GB-RyanNeural`), one clip per
   sentence; the SRT is generated from the clip timings.
4. ffmpeg encoded the stills and audio (H.264 CRF 20, AAC) and burned the subtitles with libass.
