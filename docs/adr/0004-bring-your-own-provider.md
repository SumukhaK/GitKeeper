# 4. Bring your own model provider for review, fix and build runs

**Status:** Part 1 (Phase A) Accepted and built (2026-12-10, #405–#408, #420); Part 2 (Phase B)
Proposed (#409–#415). Work: issues #405–#415 and #420 (BYO1–BYO11, BYO4b).
Design discussion: #375.

## Context

GitKeeper began as a personal tool on the OpenCode Go plan. Review, fix and build runs
accept only `opencode-go/` models: the model catalog filters to them, a ladder entry may
hold exactly one `/`, both default ladders are Go models, and Home and Settings show only
the Go plan's quota and ask for a Go API key.

GitKeeper is becoming a product other people use. They should bring the model accounts
they already pay for, or a model they run themselves, and the coding-agent CLI they
already use.

Two words are used throughout:

- **Engine:** the coding-agent CLI that runs a review, fix or build (OpenCode, Claude
  Code, Codex CLI, Gemini CLI).
- **Provider:** whoever serves the model (OpenCode Go, Anthropic, OpenAI, Google,
  OpenRouter, GitHub Copilot, a local server).

Autopilot is being replaced by owner-approved steps (ADR 0003, TG1–TG11), but each step
still needs a model, so this decision applies either way.

## Options

1. **A GitKeeper-owned HTTP client per provider.** GitKeeper would call each provider's
   API itself. Rejected: it duplicates what agent CLIs already do (tool calls, file edits,
   git, retries) and adds a client and a key to maintain for every provider.
2. **One "OpenAI-compatible" adapter.** Covers many hosted and local servers with one
   client. Rejected: a plain chat endpoint cannot edit files without a tool-calling agent
   around it, which is exactly what an engine is.
3. **Every provider through OpenCode, plus an engine seam for other agent CLIs.**
   OpenCode already speaks 75+ providers and local servers once the owner signs in. An
   `Engine` seam lets CLIs that are not OpenCode providers join later.

## Decision

Option 3, in two phases.

### Part 1 (Phase A): every provider through OpenCode

OpenCode stays the default engine. GitKeeper accepts **every provider OpenCode is signed
in to** (`opencode auth login`), not only `opencode-go/`. Model IDs are
`provider/model`, and the model part may hold more slashes
(`openrouter/anthropic/claude-sonnet-4.5`). Local models (Ollama, LM Studio, llama.cpp)
come in through OpenCode's own custom-provider config, so GitKeeper needs no HTTP client
of its own. When none of a ladder's models is available, GitKeeper says so and waits
instead of failing every run.

### Part 2 (Phase B): an engine seam

A `Run` request (model, message, directory, files, read-only flag, timeout, limit
patterns) goes to an `Engine` (`run(Run) -> RunResult`, `version_error()`, `detect()`).
OpenCode becomes the first engine with no change in behaviour.

A ladder entry with no prefix runs on OpenCode, so every existing config keeps working.
`claude-code:<model>`, `codex:<model>` and `gemini:<model>` pick another engine. Ladders
may mix engines, and a rate-limited model still falls back to the next one.

### Rules for every engine

Each is enforced in code and covered by a test in the slice that adds the engine.

- **The reviewer is read-only.** Each engine enforces it in its own settings, and a test
  shows that an edit, a write and a shell command are refused.
- **GitKeeper stores no provider keys.** Each engine uses its own sign-in or the
  provider's environment variable. The optional OpenCode Go usage key is the one
  exception and stays where it is.
- **Prompts go on stdin, not argv**, for engines other than OpenCode: Windows npm `.cmd`
  shims cut multi-line arguments.
- **No engine can merge or approve.** Only the owner merges (#379).
- No new Python dependency.

### Usage

Providers have no common usage API. GitKeeper records the tokens and the estimated cost
of its own runs, for every engine, and shows them per model on Home. Costs are the
engine's estimate and can be $0 on subscription plans. Provider quota APIs are optional
extras: the OpenCode Go plan card stays, shown only to Go users (a Go model in a ladder or
a saved Go key). GitKeeper asks for no provider keys except that optional Go usage key.

### Fit with ADR 0003

The Telegram `/go` gate (TG11) sits above the engine and does not change. Messages name
the model string as it is written in the ladder.

## Consequences

- Anyone with an OpenCode sign-in, or later one of the other agent CLIs, can use
  GitKeeper; the Go plan is no longer required.
- Settings lists models from every signed-in provider and names the providers it sees.
- Home shows GitKeeper's own usage for any provider; the Go meters and the Go key appear
  only for Go users.
- Model names are read from the engine or typed by the owner; GitKeeper hardcodes no
  model list beyond the existing default ladders.
- Workers still run with the owner's git credentials on every engine. The disallowed
  command lists block merges and approvals, but a worker can push to its own branch; that
  is the existing trust model.
- TECHNICAL.md §10 and §15 describe Phase A (run usage table, catalog, model notices).
