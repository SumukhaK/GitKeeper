# Demo video

A 124-second narrated walkthrough of GitKeeper **v0.1.9**, recorded on 25 December 2026.
It shows the new Home, Reviews and Settings, a Windows notification, and the merge.

**[Watch the video](https://cdn.jsdelivr.net/gh/SumukhaK/GitKeeper@87000bc627cc2a401c73701b7b305c76f363a27b/docs/demo-video/demo.mp4)**
(MP4, 1080p, about 9.6 MB). The playable link uses the jsDelivr mirror; the source file is
[`demo.mp4`](demo.mp4) in this folder. Captions are on screen and in [`demo.srt`](demo.srt).

The app on screen is the real v0.1.9 window, moving and clicked as you would. The repositories,
pull requests, model steps and usage numbers are sample data, and no model or GitHub call was made.
Waiting time is cut out.

In two scenes the desktop around the window is a drawing: the text editor, the taskbar and the frame of the
Windows notification. The text in the notification comes from the app.

## Scenes

| Time | Scene |
|---|---|
| 0:00 | Title |
| 0:09 | First-run setup |
| 0:15 | The fox opens Home |
| 0:23 | Home: one line on top, and colour on the cards that work, wait or need you |
| 0:36 | Queue: drag a task to build it sooner |
| 0:44 | Start a build: the task, model, branch and result |
| 0:56 | Reviews: four groups, and the step of every pull request |
| 1:12 | A notification opens the pull request that is ready |
| 1:23 | Your turn: check the branch, approval and checks, and merge |
| 1:33 | A stopped build: Details |
| 1:40 | Settings: five sections, model lists and notifications |
| 1:51 | Starting GitKeeper again shows the open window |
| 1:57 | Close |

## How it was made

1. A Python script opened the real QML window and view models with a temporary store of
   sample data, clicked its buttons, and took 30 pictures for each second on a stepped clock.
   It used the `v0.1.9` release commit, `78e29f6`.
   It ran on Linux, with Selawik, Cascadia Mono and Gelasio in place of the Windows fonts.
2. The title, captions, cursor and desktop were drawn with Pillow in the app's `Theme` colours.
3. Narration is Microsoft Edge neural TTS (`edge-tts`, voice `en-GB-RyanNeural`), one clip
   per scene; the clicks and the SRT follow the spoken words.
4. ffmpeg encoded the video and audio (H.264 CRF 20, AAC, 1080p) with fast-start MP4.
