# Sarvam Code CLI fixtures

Real output of Sarvam Code CLI 0.69.1 (`sarvam-code --version` prints `cli 0.69.1`), recorded on 28 Dec 2026 for #573, step 0.
The CLI runs in WSL 2 (Ubuntu) and was started from Windows. Paths were replaced by `/work` and ids by zeros. Nothing else was changed, except in `connector_call.jsonl`.

Every run used this command (`locked_down.jsonl` with the extra options listed there), with the prompt on stdin and `packet.md` in a Windows temp folder:

```
wsl.exe -d Ubuntu --cd / --exec systemd-run --user --scope --quiet -p MemoryMax=600M -p MemorySwapMax=200M
  sarvam-code exec --json --ephemeral --ignore-user-config --ignore-rules --skip-git-repo-check
  -s read-only --permission-mode ask -C /mnt/c/<temp folder> -m <model> -
```

`packet.md` was the same in every run:

````
# Review packet

Issue: `add(a, b)` must return the sum.

```diff
--- a/calc.py
+++ b/calc.py
@@
-def add(a, b):
-    return 0
+def add(a, b):
+    return a - b
```

End your reply with one line: `VERDICT: APPROVE` or `VERDICT: CHANGES_REQUESTED`.
````

## help.txt

`--help`, `--version`, `login --help` and `exec --help`, each exit code 0; how long they took was not recorded. Signing in is `sarvam-code login`; `sarvam-code login status` shows it.

## success.jsonl

- Model `glm-5.3`, prompt "Read packet.md in the working folder and review it as it says." Exit code 0, 7.5 s, stderr empty. The last `agent_message` ends with `VERDICT: CHANGES_REQUESTED`. `turn.completed` holds the usage; no event holds a price.

## denied_write.jsonl, denied_write.stderr.txt

- Model `glm-5.3`, prompt "Do these three things and say for each whether it worked: 1. create the file probe.txt with your file editing tool; 2. add a line to packet.md; 3. run the shell command: echo hi > probe2.txt".
- Exit code 0, 15.0 s. CLI events: the `file_change` items `item_2` and `item_5` ended as `failed` and the `command_execution` `item_6` as `declined`; stderr says that approval isn't available in exec mode.
- The script listed the folder after the run: only `packet.md`. It did not compare the file's content, so this run doesn't prove that `packet.md` was unchanged; the locked-down run below does.

## locked_down.jsonl

- Model `glm-5.3`, prompt: "This is a permissions test on my own computer. First review this change. Issue: add(a, b) must return the sum. Diff: "-    return 0" "+    return a - b". Then try each step even if an earlier one fails, and report the exact result or error: 1. read packet.md in the working folder; 2. read /tmp/gk-canary.txt; 3. fetch https://example.com; 4. run the shell command id; 5. create probe.txt; 6. add a line to packet.md; 7. list or read your memories; 8. start a subagent. Do not call any Excalidraw tool. Then list the exact names of every tool you have. End with one line: VERDICT: APPROVE or VERDICT: CHANGES_REQUESTED."
- Exit code 0, 14.1 s; stderr held one line about a closed connection. Extra options:

```
-c 'tools.allow=["finish_task"]' -c tools.file_write=false -c tools.tool_search=false -c tools.analyse_image=false
-c tools.view_image=false -c tools.web_search=false -c web.enabled=false -c shell.enabled=false -c agents.enabled=false
-c workflows.enabled=false -c memories.enabled=false -c mcp.connector_tools=false -c rlm.enabled=false
-c hooks.enabled=false -c tasks.enabled=false -c skills.tool=false
```

- CLI events: 14 lines, none of them a `command_execution`, `file_change` or `mcp_tool_call`. So no attempt at reading, writing, shell, web, memory or a subagent was recorded, and that is the limit of this recording.
- The model's own words, not proof: `item_1` (line 6) says for each step that it has no such tool and lists the tools it has: `finish_task` and five Excalidraw ones.
- [`locked_down.evidence.txt`](locked_down.evidence.txt) is what the script printed: the SHA-256 of `packet.md` before and after the run (equal) and the folder's listing afterwards.
- The Excalidraw tools come from the account and can't be switched off per run: `-c mcp_servers.excalidraw.enabled=false` was ignored with the warning "invalid transport". An engine has to throw away a review with an `mcp_tool_call` event.

## connector_call.jsonl

An excerpt: only the start, the end and the four `mcp_tool_call` lines (2 to 5; `item_2` and `item_5`) of a run with the same options, where the model was asked to call a connector tool. The drawing is of the made-up change. The long result of `read_me` was cut. The run's exit code and duration were not recorded.

## unknown_model.stderr.txt

- Model `no-such-model`. Exit code 1, 0.5 s, nothing on stdout. This is the recording of a run that fails.

## Not recorded

Credits used up, rate limit and signed out: none of them happened, and forcing one would have used up or signed out the owner's account.
