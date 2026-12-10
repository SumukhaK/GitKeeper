# 3. Telegram remote control: updates on the phone, fixed commands, no merge

**Status:** Proposed (upcoming feature, 2026-12-10). Work: issues #381–#391 (TG1–TG11).

## Context

The owner never used autopilot and is removing self-merge (#379): agents must not merge
on their own. What is still wanted is to follow GitKeeper from the phone and to move it
one step at a time without sitting at the Windows machine: "start the next task",
"pause after the PR is raised", "what is it doing?".

GitKeeper is a single-owner desktop app. It has no inbound listener and no webhooks
(TECHNICAL §2), keeps the GitHub token out of every file (§9), and treats GitHub as the
record. A remote control must not weaken any of that.

Risks a chat bot adds:

- **Anyone can message a bot.** Bot usernames are public and guessable.
- **Prompt injection.** If chat text reached a worker or reviewer prompt, a message
  would become instructions to a model running with the owner's git credentials.
- **A one-tap merge.** Merging from a phone is the opposite of a deliberate review.
- **Token leaks.** The Bot API puts the token in every URL, so a raw `urllib` error,
  log line or traceback would print it.
- **Stale or replayed commands.** Telegram keeps unread updates for up to 24 hours; a
  `/go` sent last night must not start a build this morning.

## Options

1. **Webhook bot.** Telegram pushes updates to an HTTPS endpoint. Needs a public
   address, a tunnel and a TLS certificate on a home Windows PC, and adds the first
   inbound listener. Rejected.
2. **Long polling, outbound only.** GitKeeper calls `getUpdates` with a 25 s timeout on
   its own thread, using the same `https_open` as GitHub calls. Works behind NAT and
   firewalls, needs nothing open, and stops when the app stops.
3. **A different channel** (email, ntfy, Slack, Discord). Telegram has free bots, a
   good phone app, a command menu (`setMyCommands`) and plain-text messages. Others
   can follow the same module boundaries later if needed.

## Decision

Option 2, under these rules. Each rule is enforced in code and covered by a test in the
issue that builds it.

1. **Locked to one chat.** The owner pairs once: Settings shows a 6-digit code (valid
   10 minutes, 5 tries), the owner sends `/pair <code>` to the bot, and GitKeeper saves
   that chat ID and user ID. Afterwards only a private message from that chat *and* that
   user is handled. Anyone else gets no reply at all, so the bot does not reveal itself.
2. **Fixed commands, no free text.** The parser accepts only these, with no arguments:

   | Command | Does |
   | --- | --- |
   | `/status` | Open PRs and phases, the task being built, paused or not, resting models |
   | `/next` | Shows the next ready task (the same one Home shows) and offers it for 10 min |
   | `/go` | Confirms the step on offer: builds the offered task (TG8), or starts the offered review or fix run (TG11) |
   | `/cancel` | Drops the offer |
   | `/pause`, `/resume` | Sets the existing pause switch (`ladder.set_paused`) |
   | `/help` | Lists the commands; says merging stays on GitHub |

   Only the command name leaves the parser. Hooks take no text, so nothing typed in
   Telegram can reach a prompt, a shell, a path or a GitHub write.
3. **No merge, approve or verdict from Telegram.** When a PR is ready, the message
   links to it on GitHub: "Merge it on GitHub when you're ready. GitKeeper won't merge
   it." Model ladders can't be changed from Telegram either.
4. **Token in Windows Credential Manager.** Saved from Settings through `CredWriteW`
   (ctypes, no new dependency). `config.toml` refuses `token`, `bot_token` and
   `chat_id` keys with a message saying where they go. Bot API errors become fixed
   categories raised `from None`, so the token can't appear in text or tracebacks.
5. **One step, then wait.** After the builder opens a PR it stops (ADR 0002) and says
   so: "Send /next when you want another task." With TG11, a review or fix run is
   offered and starts only after `/go`; the approval is bound to the PR's head SHA, so
   a new push voids it. Nothing advances without an explicit command.
6. **Stale commands are ignored.** A command older than 120 s is answered "Ignored"
   and does nothing. The update offset is saved before a command is handled, so a crash
   never replays it. `/go` re-reads the next task and refuses if it changed.

### Notifications

Sent as plain text (no `parse_mode`, so PR titles can't inject formatting), clipped to
4,096 characters, from a queue drained by the bot thread:

- every PR phase change the poller reports (CI running, failed with attempt N of 3,
  green and waiting for review, changes requested with round N of 3, ready to merge
  with the GitHub link, blocked with a plain reason, merged or closed);
- builder results (PR opened, failed, no commit);
- a new poll error line, and a stopped bot ("Telegram rejected the bot token").

### Fit with the state machine

`relay/state.py` does not change. Telegram is another owner surface, like Home and
Reviews, over the same actions. The bot runs on its own daemon thread with its own
SQLite connection; it talks to the relay only through hooks, the store's settings
table (pause, offers, pairing, offset) and the relay's `wake` event.

### Failure modes

| Failure | Behaviour |
| --- | --- |
| Offline or Telegram down | Back off 5 s doubling to 300 s; the relay is unaffected |
| Token revoked (401) | Bot thread stops; a status line says so; Settings shows it |
| A second GitKeeper polls the same bot (409) | Wait 60 s and retry; status line explains |
| Rate limited (429) | Wait `retry_after`; queued notifications are kept |
| App closed | No updates are read; commands sent meanwhile go stale and are ignored |
| Phone lost or chat hijacked | Remove the token in Settings or revoke it with @BotFather; Unpair. The worst a sender can do is start one build or pause; it can't merge |

## Consequences

- The owner can follow and drive GitKeeper from the phone, one confirmed step at a time.
- Merging stays a deliberate act on GitHub, matching #379 and the "agents never merge" rule.
- Telegram is optional and off by default (`[telegram] enabled = false`).
- New modules: `relay/telegram_api.py`, `credentials.py`, `remote_commands.py`,
  `remote_notify.py`, `remote_pairing.py`, `remote_bot.py`, and later `step_gate.py`.
  No new dependency.
- Messages and command replies are English only for now.
- When this ships, TECHNICAL.md gets a section for it and this ADR becomes Accepted.
