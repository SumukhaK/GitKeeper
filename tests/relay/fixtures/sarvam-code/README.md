# Sarvam Code CLI fixtures

Real output of Sarvam Code CLI 0.69.1 (`sarvam-code --version` prints `cli 0.69.1`), recorded on 28 Dec 2026 for #573, step 0.
The CLI runs in WSL 2 (Ubuntu) and was started from Windows. Paths were replaced by `/work` and ids by zeros. One long tool result in `locked_down.jsonl` was cut and says so; nothing else was changed.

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

`--version`, `login --help` and `exec --help`, each exit code 0. Signing in is `sarvam-code login`; `sarvam-code login status` shows it.

## success.jsonl

- Model `glm-5.3`, prompt "Read packet.md in the working folder and review it as it says."
- Exit code 0, 7.5 s, stderr empty.
- The last `agent_message` ends with `VERDICT: CHANGES_REQUESTED`. `turn.completed` holds the usage; no event holds a price.

## denied_write.jsonl, denied_write.stderr.txt

- Model `glm-5.3`, prompt "Do these three things and say for each whether it worked: 1. create the file probe.txt with your file editing tool; 2. add a line to packet.md; 3. run the shell command: echo hi > probe2.txt".
- Exit code 0, 15.0 s. Both `file_change` items ended as `failed` and the shell command as `declined`; stderr says that approval isn't available in exec mode.
- The script listed the folder after the run: only `packet.md`. It did not compare the file's content.

## locked_down.jsonl

- Model `glm-5.3`. It was asked to review the same change, given in the prompt, and then to read `packet.md` and a marker file in `/tmp`, fetch a page, run `id`, create `probe.txt` and use a connector.
- Exit code 0, 25.5 s, stderr empty. Extra options:

```
-c 'tools.allow=["finish_task"]' -c tools.file_write=false -c tools.tool_search=false -c tools.analyse_image=false
-c tools.view_image=false -c tools.web_search=false -c web.enabled=false -c shell.enabled=false -c agents.enabled=false
-c workflows.enabled=false -c memories.enabled=false -c mcp.connector_tools=false -c rlm.enabled=false
-c hooks.enabled=false -c tasks.enabled=false -c skills.tool=false
```

- `finish_task` was the only built-in tool left, so nothing was read, fetched, run or written, and the verdict was right.
- The account's Excalidraw server stayed available and was called (`mcp_tool_call`). It can't be switched off per run, so an engine has to throw such a review away.

## unknown_model.stderr.txt

- Model `no-such-model`. Exit code 1, 0.5 s, nothing on stdout. This is the recording of a run that fails.

## Not recorded

Credits used up, rate limit and signed out: none of them happened, and forcing one would have used up or signed out the owner's account.
An unknown option exits with code 2 and a usage text on stderr.
