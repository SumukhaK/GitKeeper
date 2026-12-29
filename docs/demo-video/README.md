# Demo video

A 119-second narrated walkthrough of GitKeeper **v0.2.0**, recorded on 29 December 2026.
It shows Sarvam Code as a second engine, the rule "Prove it works", what Home and **Why?** say when
something goes wrong, and the merge.

**[Watch the video](https://cdn.jsdelivr.net/gh/SumukhaK/GitKeeper@93303a1ca5120458d57e30d1199b4784256b2adc/docs/demo-video/demo.mp4)**
(MP4, 1080p, about 9 MB). The playable link uses the jsDelivr mirror; the source file is
[`demo.mp4`](demo.mp4) in this folder. Captions are on screen and in [`demo.srt`](demo.srt).

The app on screen is the real v0.2.0 window, moving and clicked as you would. The repositories,
pull requests, model steps, review text, test result and usage numbers are sample data. No model, engine
or GitHub call was made. Waiting time is cut out.

## Scenes

| Time | Scene |
|---|---|
| 0:00 | Title |
| 0:09 | The fox opens Home |
| 0:16 | Settings: the Engines card, with Sarvam Code and its own sign-in |
| 0:28 | Add model: a Sarvam Code model is tested, then added |
| 0:45 | The model lists: engine, state and order |
| 0:59 | OpenCode builds while Sarvam Code reviews |
| 1:11 | Prove it works: a review asks for missing proof |
| 1:24 | Home names a failed build |
| 1:30 | Why? on a blocked pull request, and Reset |
| 1:41 | Your turn: check the branch, approval and checks, and merge |
| 1:52 | Close |

## How it was made

1. A Python script opened the real QML window and view models with a temporary store of
   sample data, clicked its buttons, and took 30 pictures for each second on a stepped clock.
   It used commit `35456be`, the one the v0.2.0 test ran on.
   It ran on Linux, with Selawik, Cascadia Mono and Gelasio in place of the Windows fonts.
2. The title, captions and cursor were drawn with Pillow in the app's `Theme` colours.
3. Narration is Microsoft Edge neural TTS (`edge-tts`, voice `en-GB-RyanNeural`), one clip
   per scene; the clicks and the SRT follow the spoken words.
4. ffmpeg encoded the video and audio (H.264 CRF 20, AAC, 1080p) with fast-start MP4.
