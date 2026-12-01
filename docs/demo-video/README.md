# Demo video

A 3½-minute narrated walkthrough, recorded on 1 December 2026 from `main` after the v1 relay
(R1–R19) merged.

**▶ [Watch the video](demo.mp4)** (MP4, 1080p, about 5.5 MB). English subtitles are burned
into the video and also provided as [`demo.srt`](demo.srt).

It has two parts, and every frame is tagged with which one it belongs to:

- **The app today** (green tag): the real GitKeeper app working through a full review round,
  a CI failure, the caps, Reset and Settings.
- **Autopilot** (amber **PLANNED** tag): the design agreed on 1 December 2026, in which
  GitKeeper runs review and fixes itself through the OpenCode CLI. It is drawn as diagrams
  because it is not built yet (tasks A1–A10, issues #118–#127). The video will be recorded
  again on the real screens once those land.

## Scenes

| Time | Scene |
|---|---|
| 0:00 | Title |
| 0:12 | The loop |
| 0:27 | Setup |
| 0:40 | The fox |
| 0:46 | Reviews tab |
| 1:02 | Copy review packet |
| 1:12 | Record verdict |
| 1:26 | Re-review and approve |
| 1:37 | Merge |
| 1:47 | CI-fix prompt |
| 1:56 | Caps, blocked, Reset |
| 2:07 | Settings |
| 2:12 | Autopilot (planned) |
| 2:25 | Autopilot: review ladder |
| 2:43 | Autopilot: fixer ladder |
| 3:03 | Autopilot: auto-merge |
| 3:13 | Autopilot: brakes |
| 3:23 | Close |

## How it was made

- **The app scenes are the real app.** The real QML, view models, `RelayStore`,
  `RelayPoller`, state machine, packet and prompt builders and verdict parser ran offscreen
  with PySide6 at 1.5× scale. Each step was driven by clicking the app's own buttons.
- **Demo data, nothing written to GitHub.** A fake GitHub client stood in for the network. It
  served Setu-mobile PR #18's real title, description and diff. The GitKeeper PR (#141, "A3:
  Autopilot section in the local config") is invented, and so are the review verdicts, the CI
  failures and the commit SHAs after #18's real head. No comment or merge reached GitHub.
- **The packet card** shows an excerpt of the real text that "Copy review packet" produced
  for #18.
- **The autopilot scenes** are diagrams drawn with Pillow from `docs/TECHNICAL.md` §15. The
  model IDs and `opencode run` flags match OpenCode CLI 1.19.6.
- **Narration:** an AI voice (`en-GB-RyanNeural` via `edge-tts`) reads the script, one clip
  per sentence, so each subtitle lines up with its audio.
- **Assembly:** each sentence clip was encoded with ffmpeg, and the clips were then joined.
- Recording it turned up a real layout bug: the fox covered the home-screen text. It was fixed
  in #131 before recording.
