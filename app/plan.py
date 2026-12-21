"""Decides what matters most. Plain rules, so the screen can say why a task is where it is."""
from datetime import date


def rank(tasks: list[dict], today: date) -> list[dict]:
    """Most urgent first. Adds `why`, the reason shown next to each task."""
    for task in tasks:
        days = (date.fromisoformat(task["due"]) - today).days if task["due"] else None
        if days is None:
            level, why = 5, "No exact date"
        elif days < 0:
            level, why = 0, f"Overdue by {-days} day{'s' * (days != -1)}"
        elif days == 0:
            level, why = 1, "Due today"
        else:
            level = 2 if days <= 3 else 3 if days <= 7 else 4
            why = "Due tomorrow" if days == 1 else f"Due in {days} days"
        if task["importance"] == "high":
            why += ", important"
            level -= level > 1  # one step up, but never above work that is due today
        task["level"], task["why"] = level, why
        task["urgent"] = days is not None and days <= 0
    return sorted(tasks, key=lambda t: (t["level"], t["due"] or "9999", t["importance"] != "high", t["id"]))


def day_plan(ranked: list[dict], minutes: int) -> dict:
    """Fill the time available from the top of the list, and warn about urgent work left out."""
    picked, left = [], minutes
    for task in ranked:
        if task["minutes"] <= left:
            picked.append(task["id"])
            left -= task["minutes"]
    missed = [t["id"] for t in ranked if t["urgent"] and t["id"] not in picked]
    return {"tasks": picked, "minutes_used": minutes - left, "urgent_left_out": missed}
