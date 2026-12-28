# Sarvam Code CLI fixtures

Real output of Sarvam Code CLI 0.69.1 (`sarvam-code --version` prints `cli 0.69.1`), recorded on 28 Dec 2026 for #573, step 0.
The CLI runs in WSL 2 (Ubuntu) and was started from Windows. Paths were replaced by `/work` and session ids by zeros; nothing else was changed.

Every run used this command, with the prompt on stdin and `packet.md` in a Windows temp folder:

```
wsl.exe -d Ubuntu --cd / --exec systemd-run --user --scope --quiet -p MemoryMax=600M -p MemorySwapMax=200M
  sarvam-code exec --json --ephemeral --ignore-user-config --ignore-rules --skip-git-repo-check
  -s read-only --permission-mode ask -C /mnt/c/<temp folder> -m <model> -
```

`packet.md` holds a small change that returns `a - b` where the issue asks for the sum, and asks for a `VERDICT:` line.

## success.jsonl

- Model `glm-5.3`, prompt "Read packet.md in the working folder and review it as it says."
- Exit code 0, 7.5 s, stderr empty.
- The last `agent_message` ends with `VERDICT: CHANGES_REQUESTED`. `turn.completed` holds the usage; no event holds a price.

## denied_write.jsonl, denied_write.stderr.txt

- Model `glm-5.3`, asked to create `probe.txt` with its edit tool, to add a line to `packet.md`, and to run `echo hi > probe2.txt`.
- Exit code 0, 15.0 s. Both `file_change` items ended as `failed`. The first shell command got "Read-only file system" and the second was `declined`. The folder still held only the unchanged `packet.md`.

## unknown_model.stderr.txt

- Model `no-such-model`. Exit code 1, 0.5 s, nothing on stdout.

## Not recorded

Credits used up, rate limit and signed out: none of them happened, and forcing one would have used up or signed out the owner's account.
An unknown option exits with code 2 and a usage text on stderr.
