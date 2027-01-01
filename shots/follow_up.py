"""Ask a real model the follow-up question for an approval that has no PROOF list.

python follow_up.py <packet.md of a finished run> <model> <output folder>   (inside a GitKeeper checkout)
"""
import shutil, sys
from pathlib import Path

sys.path.insert(0, str(Path("src").resolve()))
from gitkeeper.relay.autopilot_review import _lists_follow_up
from gitkeeper.relay.engine import Run
from gitkeeper.relay.opencode import OpenCodeEngine
from gitkeeper.relay.verdict import parse_follow_up_proof

packet, model, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
folder = out / "follow-up"
folder.mkdir(parents=True)
shutil.copyfile(packet, folder / "packet.md")
question = _lists_follow_up((), True, "The change does what the issue asks.\n\nVERDICT: APPROVE")
result = OpenCodeEngine().run(Run(model, question, folder.resolve(), (str((folder / "packet.md").resolve()),), read_only=True))
text = f"model {model}\nerror: {result.error_kind} {result.raw_error[:200]}\n\n== question ==\n{question}\n\n== answer ==\n{result.text}\n\n== read as ==\n" + "\n".join(map(str, parse_follow_up_proof(result.text)))
(out / "follow-up.txt").write_text(text, encoding="utf-8")
print(text)
