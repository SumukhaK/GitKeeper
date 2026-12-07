# Demo video

A 100-second narrated walkthrough of GitKeeper **v0.1.3**, recorded on 7 December 2026.
It shows the Home update: first-run setup, connections, live autopilot and the kitsune.

**[Watch the video](demo.mp4)** (MP4, 1080p, about 2.1 MB). Captions are on screen and
in [`demo.srt`](demo.srt).

Every frame is tagged with what it is:

- **Real app** (green): QML renders of the real black UI on `main`, with representative
  PR data and the same states the app shows. The model and GitHub replies are
  representative, not a live run.
- **Code facts** (orange): short cards with the setup, loop and safety rules exactly as
  the code has them.

It was recorded from `main` after v0.1.3, which includes Home, repository management,
focus PRs, runtime start/stop, the auth fallback, the kitsune and first-run setup.

## Scenes

| Time | Scene |
|---|---|
| 0:00 | Title |
| 0:11 | Home: idle kitsune |
| 0:20 | First-run setup |
| 0:29 | Settings: Repositories |
| 0:39 | Settings: Connections |
| 0:48 | Home: Start, live log and Stop |
| 1:02 | Auth fallback: commands, terminal, third retry |
| 1:13 | Reviews: focused PR |
| 1:23 | Merge: kitsune celebration and safety rules |
| 1:34 | Close |

## How it was made

1. A Python QML harness rendered the black UI at 1280×720 (1.5× scale) in the Home,
   setup, repositories, connections, auth and focused-review states, with representative
   Setu-mobile #18 data.
2. Cards and captions were drawn with Pillow using the app's `Theme` colours.
3. Narration is Microsoft Edge neural TTS (`edge-tts`, voice `en-GB-RyanNeural`), one clip
   per scene; the SRT uses the clip timings.
4. ffmpeg encoded the stills and audio (H.264 CRF 20, AAC, 1080p) with fast-start MP4.
