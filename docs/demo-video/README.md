# Demo video

A 118-second narrated walkthrough of GitKeeper **v0.1.8**, recorded on 24 December 2026.
It shows the Queue page, Details and Why? when work stops, the Diagnostics page and the merge.

**[Watch the video](https://cdn.jsdelivr.net/gh/SumukhaK/GitKeeper@3f388e9ca9b643050833a35e8389a35de8605e22/docs/demo-video/demo.mp4)**
(MP4, 1080p, about 8 MB). The playable link uses the jsDelivr mirror; the source file is
[`demo.mp4`](demo.mp4) in this folder. Captions are on screen and in [`demo.srt`](demo.srt).

The app on screen is the real v0.1.8 window, moving and clicked as you would. The repositories,
pull requests, model steps and usage numbers are sample data, and no model or GitHub call was made.
Waiting time is cut out.

## Scenes

| Time | Scene |
|---|---|
| 0:00 | Title |
| 0:09 | First-run setup |
| 0:15 | The fox opens Home |
| 0:23 | Builder card: the next task, and the way to the queue |
| 0:30 | Queue: drag a task to build it sooner |
| 0:45 | Group by repository, Arrange and Undo |
| 0:55 | Start the task that was moved, while another model reviews |
| 1:06 | A stopped build: Details, the model's output and the log |
| 1:17 | Reviews: Why? on a blocked pull request |
| 1:24 | Diagnostics: problems, model runs and Export |
| 1:40 | Your turn: check the commit and merge |
| 1:51 | Close |

## How it was made

1. A Python script opened the real QML window and view models with a temporary store of
   sample data, clicked its buttons, and took 30 pictures for each second on a stepped clock.
   It used commit `a6e1a57`; `src/` is the same there as in the `v0.1.8` tag.
   It ran on Linux, with Selawik, Cascadia Mono and Gelasio in place of the Windows fonts.
2. The title, captions and cursor were drawn with Pillow in the app's `Theme` colours.
3. Narration is Microsoft Edge neural TTS (`edge-tts`, voice `en-GB-RyanNeural`), one clip
   per scene; the clicks and the SRT follow the spoken words.
4. ffmpeg encoded the video and audio (H.264 CRF 20, AAC, 1080p) with fast-start MP4.
