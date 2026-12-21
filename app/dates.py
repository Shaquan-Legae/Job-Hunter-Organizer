"""Turns the date words found in a note into a calendar date.

The AI never does this. It only copies the words ("by Friday"), and this file does the maths,
so the same words always give the same date and every rule can be tested.
"""
import re
from calendar import monthrange
from datetime import date, timedelta

DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
NUMBERS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "ten": 10}

DAY = r"\b(mon|tues|wednes|thurs|fri|satur|sun)day\b"
MONTH = (r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?"
         r"|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b")


def resolve(words: str, written_on: date) -> tuple[date | None, bool]:
    """Return (date, sure). The date is None when the words name no exact day ("soon").

    `sure` is False when people could read the words in two ways, so the screen can ask.
    """
    text = re.sub(r"\b(tmrw?|tmw|tomorow|tommorow|tommorrow)\b", "tomorrow", " ".join(words.lower().split()))
    weekday = re.search(DAY, text)
    weekday = DAYS.index(weekday[0]) if weekday else None

    if m := re.search(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", text):
        return _check(_date(int(m[1]), int(m[2]), int(m[3])), weekday)
    if m := re.search(r"\b(\d{1,2})[/.](\d{1,2})[/.](\d{4}|\d{2})\b", text):
        # South African order: day first. 03/04 could be read as 4 March, so it is not "sure".
        day, month, year = int(m[1]), int(m[2]), int(m[3])
        found, sure = _check(_date(year + 2000 if year < 100 else year, month, day), weekday)
        return found, sure and (day > 12 or day == month or weekday is not None)
    if m := re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?(?: of)? " + MONTH + r"(?:,? (\d{4})\b)?", text):
        return _check(_named(int(m[1]), m[2], m[3], written_on), weekday)
    if m := re.search(r"\b" + MONTH + r" (\d{1,2})(?:st|nd|rd|th)?\b(?!:)(?:,? (\d{4})\b)?", text):
        return _check(_named(int(m[2]), m[1], m[3], written_on), weekday)
    if m := re.search(r"\bend of " + MONTH + r"(?: (\d{4}))?", text):
        month = MONTHS.index(m[1][:3]) + 1
        year = int(m[2]) if m[2] else written_on.year + (month < written_on.month)
        return date(year, month, monthrange(year, month)[1]), True

    if "day after tomorrow" in text:
        return written_on + timedelta(days=2), True
    if "tomorrow" in text:
        return written_on + timedelta(days=1), True
    if re.search(r"\b(today|tonight|this (morning|afternoon|evening)|end of (the )?day|eod)\b", text):
        return written_on, True
    if m := re.search(r"\b(?:in|within) (?:the next )?(\d{1,3}|" + "|".join(NUMBERS) + r") (day|week)s?\b", text):
        count = NUMBERS.get(m[1]) or int(m[1])
        return written_on + timedelta(days=count * (7 if m[2] == "week" else 1)), True
    if re.search(r"\bend of (the |this )?month\b", text):
        return written_on.replace(day=monthrange(written_on.year, written_on.month)[1]), True
    if re.search(r"\bend of (the |this )?week\b", text):
        return written_on + timedelta(days=(4 - written_on.weekday()) % 7), written_on.weekday() < 5

    if weekday is not None:
        monday = written_on - timedelta(days=written_on.weekday())
        if "next" in text:  # "next Friday": the coming one, or the one after? Pick next week and ask.
            return monday + timedelta(days=7 + weekday), False
        ahead = (weekday - written_on.weekday()) % 7
        return written_on + timedelta(days=ahead or 7), ahead != 0
    return None, True


def _named(day: int, month_name: str, year: str | None, written_on: date) -> date | None:
    month = MONTHS.index(month_name[:3]) + 1
    if year:
        return _date(int(year), month, day)
    found = _date(written_on.year, month, day)
    # "8 January" written in December means next January. A date just past stays in the past.
    if found and (written_on - found).days > 60:
        return _date(written_on.year + 1, month, day)
    return found


def _check(found: date | None, weekday: int | None) -> tuple[date | None, bool]:
    """A weekday that disagrees with the date ("Monday 8 January 2027") is worth asking about."""
    return found, found is not None and (weekday is None or found.weekday() == weekday)


def _date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None
