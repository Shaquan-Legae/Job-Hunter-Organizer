"""Runs the sample notes through the real AI and compares the result with samples/expected.json.

    python try_samples.py

Writes what the AI returned to samples/results.md, right or wrong.
"""
import json
import re
import time
from datetime import date
from pathlib import Path

from app.ai import MODEL, AIError
from app.extract import read_note

FOLDER = Path(__file__).parent / "samples"


def fits(task: dict, want: dict) -> bool:
    return (any(word in task["task"].lower() for word in want["about"])
            and all(task[f] == want[f] for f in ("owner", "due") if f in want))


def problems(result: dict, expected: dict) -> list[str]:
    tasks, found = result["tasks"], []
    for want in expected["tasks"]:
        match = [t for t in tasks if any(word in t["task"].lower() for word in want["about"])]
        if not match:
            found.append(f"Missed the task about “{want['about'][0]}”.")
            continue
        fields = [f for f in ("owner", "due") if f in want]
        if not any(fits(t, want) for t in match):  # one task must have it all right
            found.append(f"“{match[0]['task']}”: " + ", ".join(
                f"{f} is {match[0][f]}, should be {want[f]}" for f in fields if match[0][f] != want[f]) + ".")
        elif "due" in want and any(t["due"] not in (None, want["due"]) for t in match
                                   if not any(fits(t, other) for other in expected["tasks"])):
            found.append(f"“{match[0]['task']}” also has a wrong date.")
        if "not_owner" in want and any(t["owner"] == want["not_owner"] for t in match):
            found.append(f"“{match[0]['task']}”: owner should not be {want['not_owner']}.")
    for word in expected.get("never", []):
        found += [f"“{t['task']}” should not be a task." for t in tasks
                  if re.search(rf"\b{word}", f"{t['task']} {t['quote']}".lower())]
    if len(tasks) > expected.get("at_most", 99):
        found.append(f"Found {len(tasks)} tasks, should be at most {expected['at_most']}.")
    return found


def main():
    expected = json.loads((FOLDER / "expected.json").read_text())
    lines, passed = [], 0
    for name, want in expected["samples"].items():
        start = time.time()
        try:
            result = read_note((FOLDER / f"{name}.txt").read_text(), date.fromisoformat(expected["written_on"]))
        except AIError as error:  # keep the results of the other samples
            print(f"FAIL  {name}  {error}")
            lines += [f"## {name}: not read", "", str(error), ""]
            continue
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
