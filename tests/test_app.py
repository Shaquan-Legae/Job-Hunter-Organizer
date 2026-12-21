"""Everything except the AI's reading. The AI is replaced by a fixed answer, so these never need a key."""
import json
from datetime import date

from app.extract import RawNote, check
from app.plan import day_plan, rank

NOTE = "Please send me your CV by Friday. Thandi will phone your references soon."
CV = {"quote": "send me your CV by Friday", "task": "Send CV", "owner": "Me", "due_words": "by Friday",
      "minutes": 30, "importance": "high"}
CALL = {"quote": "Thandi will phone your references", "task": "Phone references", "owner": "Thandi",
        "due_words": "soon", "minutes": 20, "importance": "normal"}


def answer(*tasks):
    return json.dumps({"title": "CV", "company": "Karoo", "summary": "Send a CV.", "tasks": tasks})


def checked(*tasks, note=NOTE):
    return check(RawNote.model_validate_json(answer(*tasks)), note, date(2026, 12, 21))["tasks"]


# --- checking the AI's answer

def test_supported_task_is_kept_without_flags():
    task = checked(CV)[0]
    assert (task["owner"], task["due"], task["flags"]) == ("Me", "2026-12-25", "[]")


def test_invented_quote_owner_and_deadline_are_flagged_and_removed():
    task = checked({**CV, "quote": "bring your ID", "owner": "Peter", "due_words": "by 3 March"})[0]
    assert (task["quote"], task["owner"], task["due"]) == ("", None, None)
    assert len(json.loads(task["flags"])) == 3


def test_me_needs_support_in_the_quote():
    assert checked({**CV, "quote": "Thandi will phone"})[0]["owner"] is None


def test_owner_must_be_a_whole_word():
    assert checked({**CALL, "owner": "Than"})[0]["owner"] is None


def test_curly_quotes_and_line_breaks_still_match():
    assert checked({**CV, "quote": "it's due"}, note="it’s\n due for me")[0]["quote"] == "it's due"


def test_vague_deadline_keeps_the_words_but_has_no_date():
    task = checked(CALL)[0]
    assert (task["due"], task["due_words"]) == (None, "soon")


def test_repeated_and_empty_tasks_are_dropped():
    assert len(checked(CV, CV, {**CV, "task": " "})) == 1


# --- ranking and planning

def task(id, due=None, importance="normal", minutes=30):
    return {"id": id, "due": due, "importance": importance, "minutes": minutes}


def test_ranking_order():
    tasks = [task(1), task(2, "2027-02-01"), task(3, "2026-12-26"), task(4, "2026-12-23"),
             task(5, "2026-12-21"), task(6, "2026-12-20"), task(7, "2026-12-23", "high")]
    ranked = rank(tasks, date(2026, 12, 21))
    assert [t["id"] for t in ranked] == [6, 5, 7, 4, 3, 2, 1]
    assert ranked[0]["why"] == "Overdue by 1 day"


def test_important_never_passes_work_due_today():
    ranked = rank([task(1, "2026-12-22", "high"), task(2, "2026-12-21")], date(2026, 12, 21))
    assert ranked[0]["id"] == 2


def test_plan_fits_the_time_and_warns_about_urgent_work():
    ranked = rank([task(1, "2026-12-21", minutes=90), task(2, "2026-12-21", minutes=60), task(3, minutes=30)],
                  date(2026, 12, 21))
    assert day_plan(ranked, 100) == {"tasks": [1], "minutes_used": 90, "urgent_left_out": [2]}
