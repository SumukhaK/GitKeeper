# Demo video

A 106-second narrated walkthrough of GitKeeper **v0.1.7**, recorded on 23 December 2026.
It shows the Builder and Reviewer cards on Home, Stop, the second review and the merge.

**[Watch the video](https://cdn.jsdelivr.net/gh/SumukhaK/GitKeeper@8d7299e8ec3da8e922d5acd7ebb7542c1e0d553b/docs/demo-video/demo.mp4)**
(MP4, 1080p, about 6.5 MB). The playable link uses the jsDelivr mirror; the source file is
[`demo.mp4`](demo.mp4) in this folder. Captions are on screen and in [`demo.srt`](demo.srt).

The app on screen is the real v0.1.7 window, moving and clicked as you would. The repositories,
pull requests, model steps and usage numbers are sample data, and no model or GitHub call was made.
Waiting time is cut out. The one card about saved runs is text, not a screen of the app.

## Scenes

| Time | Scene |
|---|---|
| 0:00 | Title |
| 0:09 | First-run setup |
| 0:15 | The fox opens Home |
| 0:23 | Builder card: start the next task |
| 0:33 | Builder and Reviewer working side by side |
| 0:43 | Stop, Start, and a build that carries on |
| 0:57 | Reviews: who has each pull request, and the build on its way |
| 1:05 | A fix, then the second review |
| 1:20 | Your turn: check the commit and merge |
| 1:31 | What GitKeeper keeps on your computer |
| 1:39 | Close |

## How it was made

1. A Python script opened the real QML window and view models from the `v0.1.7` tag with a temporary
   store of sample data, clicked its buttons, and took 30 pictures for each second on a stepped clock.
   It ran on Linux, with Selawik, Cascadia Mono and Gelasio in place of the Windows fonts.
2. The title, captions and cursor were drawn with Pillow in the app's `Theme` colours.
3. Narration is Microsoft Edge neural TTS (`edge-tts`, voice `en-GB-RyanNeural`), one clip
   per scene; the clicks and the SRT follow the spoken words.
4. ffmpeg encoded the video and audio (H.264 CRF 20, AAC, 1080p) with fast-start MP4.
