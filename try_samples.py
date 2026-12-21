"""Runs the sample notes through the real AI and compares the result with samples/expected.json.

    python try_samples.py

Writes what the AI returned to samples/results.md, right or wrong.
"""
import json
import time
from datetime import date
from pathlib import Path

from app.ai import MODEL
from app.extract import read_note

FOLDER = Path(__file__).parent / "samples"


def problems(result: dict, expected: dict) -> list[str]:
    tasks, found = result["tasks"], []
    for want in expected["tasks"]:
        match = [t for t in tasks if any(word in t["task"].lower() for word in want["about"])]
        if not match:
            found.append(f"Missed the task about “{want['about'][0]}”.")
            continue
        for field in ("owner", "due"):
            if field in want and all(t[field] != want[field] for t in match):
                found.append(f"“{match[0]['task']}”: {field} is {match[0][field]}, should be {want[field]}.")
        if "not_owner" in want and any(t["owner"] == want["not_owner"] for t in match):
            found.append(f"“{match[0]['task']}”: owner should not be {want['not_owner']}.")
    for word in expected.get("never", []):
        found += [f"“{t['task']}” should not be a task." for t in tasks if word in t["task"].lower().split() or
                  (" " in word and word in t["task"].lower())]
    if len(tasks) > expected.get("at_most", 99):
        found.append(f"Found {len(tasks)} tasks, should be at most {expected['at_most']}.")
    return found


def main():
    expected = json.loads((FOLDER / "expected.json").read_text())
    lines, passed = [], 0
    for name, want in expected["samples"].items():
        start = time.time()
        result = read_note((FOLDER / f"{name}.txt").read_text(), date.fromisoformat(expected["written_on"]))
        wrong = problems(result, want)
        passed += not wrong
        print(f"{'PASS' if not wrong else 'FAIL'}  {name}  ({time.time() - start:.0f}s)")
        lines += [f"## {name}: {'pass' if not wrong else 'needs work'}", "", result["summary"], ""]
        if result["tasks"]:
            lines += ["| Task | Owner | Due | Words in the note | Flags |", "|---|---|---|---|---|"]
            lines += [f"| {t['task']} | {t['owner'] or '–'} | {t['due'] or '–'} | {t['due_words'] or '–'} | "
                      f"{' '.join(json.loads(t['flags'])) or '–'} |" for t in result["tasks"]] + [""]
        lines += [f"- {problem}" for problem in wrong] + [""] * bool(wrong)
        for problem in wrong:
            print("      ", problem)
    head = [f"# Results with {MODEL}", "", f"{passed} of {len(expected['samples'])} samples fully correct. "
            f"Notes are read as if written on {expected['written_on']}. Made by `python try_samples.py`.", ""]
    (FOLDER / "results.md").write_text("\n".join(head + lines).rstrip() + "\n")
    print(f"\n{passed} of {len(expected['samples'])} fully correct with {MODEL}")


if __name__ == "__main__":
    main()
