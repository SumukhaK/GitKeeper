# Demo video

A 122-second narrated walkthrough of GitKeeper **v0.2.1**, recorded on 1 January 2027.
It shows the animated title bar, Kitsune on Home, Sarvam Code as a builder, and the merge.

**[Watch the video](https://cdn.jsdelivr.net/gh/SumukhaK/GitKeeper@39d40bf804cd164611559476510a4bfed77315fb/docs/demo-video/demo.mp4)**
(MP4, 1080p, about 11 MB). The playable link uses the jsDelivr mirror; the source file is
[`demo.mp4`](demo.mp4) in this folder. Captions are on screen and in [`demo.srt`](demo.srt).

The app on screen is the real v0.2.1 window, moving and clicked as you would. The repositories,
pull requests, model steps, test result and usage numbers are sample data. No model, engine
or GitHub call was made. Waiting time is cut out, also the four minutes between two pictures of the title bar.
Kitsune chooses her moves herself in the app; for the video they were started one after the other.

## Scenes

| Time | Scene |
|---|---|
| 0:00 | Title |
| 0:09 | The fox opens Home |
| 0:16 | The title bar: fire forges a katana, and rain brings the water |
| 0:32 | Settings: golden cracks, the eclipse, and the switch for the animation |
| 0:43 | Kitsune walks, climbs, chases a butterfly and naps |
| 0:56 | One Kitsune for each repository, and a new tail |
| 1:13 | Sarvam Code joins the Build and fix list |
| 1:27 | OpenCode reaches its limit, and Sarvam Code takes over the build |
| 1:36 | Your turn: Kitsune waits at the Reviewer card, and you merge |
| 1:48 | Nine tails after the merge |
| 1:55 | Close |

## How it was made

1. A Python script opened the real QML window and view models with a temporary store of
   sample data, clicked its buttons, and took 30 pictures for each second on a stepped clock.
   It used the tag `v0.2.1` (commit `89debff`).
   It ran on Linux, with Selawik, Cascadia Mono and Gelasio in place of the Windows fonts.
2. The title, captions, cursor and the three Windows buttons at the top right were drawn with Pillow.
   On a PC, Windows draws those buttons over GitKeeper's title bar.
3. Narration is Microsoft Edge neural TTS (`edge-tts`, voice `en-GB-RyanNeural`), one clip
   per scene; the clicks and the SRT follow the spoken words.
4. ffmpeg encoded the video and audio (H.264 CRF 20, AAC, 1080p) with fast-start MP4.
