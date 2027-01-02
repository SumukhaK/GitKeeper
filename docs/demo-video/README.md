# Demo video

A 123-second narrated walkthrough of GitKeeper **v0.2.2**, recorded on 2 January 2027.
It shows the new icon and Kitsune, the two-row cards on Home, a fix by Sarvam Code, an approval without proof, and the merge.

**[Watch the video](https://cdn.jsdelivr.net/gh/SumukhaK/GitKeeper@d9617a228357a9db04330ee46b94f909effb5fc4/docs/demo-video/demo.mp4)**
(MP4, 1080p, about 9 MB). The playable link uses the jsDelivr mirror; the source file is
[`demo.mp4`](demo.mp4) in this folder. Captions are on screen and in [`demo.srt`](demo.srt).

The app on screen is the real v0.2.2 window, moving and clicked as you would. The repositories,
pull requests, model steps and usage numbers are sample data. No model, engine
or GitHub call was made. Waiting time is cut out, also the minutes between two steps of a run.
Kitsune chooses her moves herself in the app; for the video they were started one after the other.

## Scenes

| Time | Scene |
|---|---|
| 0:00 | Title |
| 0:09 | The new icon, and the fox that opens Home |
| 0:18 | Kitsune as she is drawn now, and another repository's Kitsune |
| 0:35 | The Builders card: a build and a fix at the same time, then what comes next |
| 0:55 | The Reviewer card: the pull request that needs you, and the review that runs |
| 1:10 | Sarvam Code fixes a pull request, and the checks start again |
| 1:22 | An approval without proof is refused, and Reset starts the review again |
| 1:38 | Your turn: Kitsune waits at the Reviewer card, and you merge |
| 1:49 | Nine tails after the merge |
| 1:56 | Close |

## How it was made

1. A Python script opened the real QML window and view models with a temporary store of
   sample data, clicked its buttons, and took 30 pictures for each second on a stepped clock.
   It used the tag `v0.2.2` (commit `243be23`).
   It ran on Linux, with Selawik, Cascadia Mono and Gelasio in place of the Windows fonts.
2. The title, captions, cursor, the Windows desktop with the icon and the three Windows buttons at the top right were drawn with Pillow.
   On a PC, Windows draws those buttons over GitKeeper's title bar.
3. Narration is Microsoft Edge neural TTS (`edge-tts`, voice `en-GB-RyanNeural`), one clip
   per scene; the clicks and the SRT follow the spoken words.
4. ffmpeg encoded the video and audio (H.264 CRF 20, AAC, 1080p) with fast-start MP4.
