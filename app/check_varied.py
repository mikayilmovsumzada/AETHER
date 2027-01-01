"""Asks the REAL local brain the same things again and again and prints the answers:  python -B app/check_varied.py

First as ten different people (nothing remembered between them), then as one person in one conversation. About a minute.
Says how alike the most alike two answers are; whether they are good Azerbaijani has to be read by a person.
"""
import re
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

HOME = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HOME), str(HOME / "app")]

from app.check_identity import FakeAgents, ask, server

chat = server.chat
varied = chat.local.varied
WHO = "sen nesen ve seni kim qurub?"
PEOPLE = [(WHO, 10), ("özün haqqında daha uzun danış", 3), ("sən kimsən? qısa cavab ver", 4), ("adın nədir?", 4), ("hansı modellə işləyirsən?", 3), ("sən Gemma-san?", 2), ("sən ChatGPT-sən?", 2), ("Linux nədir? qısa cavab ver", 4), ("Python nədir?", 3)]
ONE = [WHO] * 5 + ["qısa de", "daha ətraflı danış", "başqa cür de"] + ["Linux nədir?"] * 4 + ["salam"] * 3 + ["mənə motivasiya ver"] * 3


def alike(answers):
    return max((varied.near(a, b) for n, a in enumerate(answers) for b in answers[:n]), default=0)


def main():
    began = time.monotonic()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        root = Path(folder, "root")
        root.mkdir()
        brain = chat.local.Local(sys.argv[1] if len(sys.argv) > 1 else "gemma")
        with mock.patch.object(server.build, "ROOT", root):
            here = server.make(0, journal=Path(folder, "data", "journal.jsonl"), agents=FakeAgents(), brain=brain)
            talk = here.chat

            def fresh():
                talk.said, talk.notes, talk.task, brain.turns, brain.new, brain.past, brain.topic = [], [], None, [], True, varied.Past(), None
                brain.question = ""
            try:
                for words, times in PEOPLE:
                    answers = []
                    print(f"\n== {times} ayrı adam: {words}", flush=True)
                    for _ in range(times):
                        fresh()
                        answers.append(ask(talk, words))
                        print(" -", " ".join(answers[-1].split()), flush=True)
                    print(f"   ən oxşar iki cavab: {alike(answers):.2f}")
                fresh()
                print("\n== bir adam, bir söhbət")
                said = {}
                for words in ONE:
                    said.setdefault(words, []).append(ask(talk, words))
                    print(f" «{words}»", " ".join(said[words][-1].split()), flush=True)
                for words, answers in said.items():
                    if len(answers) > 1:
                        print(f"   {words}: {alike(answers):.2f}")
            finally:
                talk.close()
                here.server_close()
    print(f"{time.monotonic() - began:.0f} saniyə")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
