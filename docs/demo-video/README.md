# Demo video

A 106-second narrated walkthrough of GitKeeper **v0.1.3**, recorded on 7 December 2026.
It shows the Home update: first-run setup, connections, live autopilot and the kitsune.

**[Watch the video](https://cdn.jsdelivr.net/gh/SumukhaK/GitKeeper@a6b2002f55afbf00f33987408d61ff1882317f06/docs/demo-video/demo.mp4)**
(MP4, 1080p, about 2.2 MB). The playable link uses the jsDelivr mirror; the source file is
[`demo.mp4`](demo.mp4) in this folder. Captions are on screen and in [`demo.srt`](demo.srt).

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
| 0:11 | Launch: the fox on the desktop |
| 0:18 | Home: idle kitsune |
| 0:26 | First-run setup |
| 0:35 | Settings: Repositories |
| 0:44 | Settings: Connections |
| 0:53 | Home: Start, live log and Stop |
| 1:07 | Auth fallback: commands, terminal, third retry |
| 1:19 | Reviews: focused PR |
| 1:28 | Merge: kitsune celebration and safety rules |
| 1:39 | Close |

## How it was made

1. A Python QML harness rendered the black UI at 1280×720 (1.5× scale) in the launch,
   Home, setup, repositories, connections, auth and focused-review states, with representative
   Setu-mobile #18 data.
2. Cards and captions were drawn with Pillow using the app's `Theme` colours.
3. Narration is Microsoft Edge neural TTS (`edge-tts`, voice `en-GB-RyanNeural`), one clip
   per scene; the SRT uses the clip timings.
4. ffmpeg encoded the stills and audio (H.264 CRF 20, AAC, 1080p) with fast-start MP4.
