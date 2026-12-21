"""Turns the date words found in a note into a calendar date.

The AI never does this. It only copies the words ("by Friday"), and this file does the maths,
so the same words always give the same date and every rule can be tested.

It works in three steps: tidy the words, find every date in them, then decide. Two different dates
in one phrase, or a weekday that disagrees with the date, means "not sure", and the screen asks.
"""
import re
from calendar import monthrange
from datetime import date, timedelta

DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
NUMBERS = ("one two three four five six seven eight nine ten eleven twelve thirteen fourteen").split()
ORDINALS = ("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth "
            "fourteenth fifteenth sixteenth seventeenth eighteenth nineteenth twentieth twenty-first "
            "twenty-second twenty-third twenty-fourth twenty-fifth twenty-sixth twenty-seventh twenty-eighth "
            "twenty-ninth thirtieth thirty-first").split()

DAY = r"\b(mon|tues?|wed(?:s|nes)?|thu(?:rs?)?|fri|sat(?:ur)?|sun)(?:day)?\b"
MONTH = (r"\b(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may(?! (?:be|have|not|also|close|apply|submit)\b)"
         r"|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\b\.?")
NTH = r"(?:st|nd|rd|th)"
CLOCK = r"(?! ?(?:[:.h]\d|h\b|[ap]\.?m\b)|\d)"  # the number before this is not a time
YEAR = rf"(?:,? (20\d{{2}}\b|'\d{{2}}\b|[23]\d\b{CLOCK}))?"  # so "8 January 0900" and "14:00" are not years
TO = r" ?(?:-|–|/|&|to|and|or) ?"

# Counted from something else: "the day before the interview", "last Friday", "Friday week".
RELATIVE = (rf"\blast (?:week|month|{DAY})|\b(?:day|week|month)s? (?:from|before|after(?! tomorrow)|of)\b"
            rf"|{DAY} week\b(?! \d)|\bweek (?:today|tomorrow|on|{DAY})|\bfortnight\b")


def resolve(words: str, written_on: date) -> tuple[date | None, bool]:
    """Return (date, sure). The date is None when the words name no exact day ("soon").

    `sure` is False when the words could be read in two ways or make no real date.
    """
    text = _tidy(words)
    weekdays = list(dict.fromkeys(DAYS.index(m[1][:3]) for m in re.finditer(DAY, text)))

    found, rest = _calendar_dates(text, written_on)
    if found:
        return _decide(found, weekdays)
    if re.search(MONTH, rest):  # "mid January" is vague; "first Monday of January" is exact, but not handled
        return None, not weekdays
    if found := _day_numbers(text, written_on):
        return _decide(found, weekdays)
    if re.search(RELATIVE, text):
        return None, False
    return _near_dates(text, written_on, weekdays)


def _tidy(words: str) -> str:
    """One spelling for each thing, so the rules below stay short."""
    text = " ".join(words.lower().replace("’", "'").split())
    for pattern, plain in (
        (r"\b(tmrw?|tmw|tomorow|tommorow|tommorrow)\b", "tomorrow"),
        (r"\beow\b", "end of week"), (r"\beom\b", "end of month"),
        (r"\b(eod|cob|close of business)\b", "end of day"),
        (r"\b(twenty|thirty) (?=[a-z]+(?:st|nd|rd|th)\b)", r"\1-"),
        (rf"(?<=\d)(?={'|'.join(MONTHS)})|(?<=[a-z])(?=20\d\d\b)", " "),  # 15jan2027
        (rf"(?<=\d)({NTH}?)[-/ ]?(?={MONTH})", r"\1 "),          # 8-Jan
        (rf"{MONTH}[-/ ]?(?:the )?(?=\d)", r"\1 "),               # Jan-15, March the 8th
        (rf"\bend-(?={MONTH})", "end "),
        (r"\b(?:within |in )?(\w+) (day|week)s? from (?:today|now)\b", r"in \1 \2s"),
    ):
        text = re.sub(pattern, plain, text)
    return re.sub(rf"\b({'|'.join(ORDINALS)})(?=,? (?:of )?{MONTH})", lambda m: f"{ORDINALS.index(m[1]) + 1}th", text)


def _calendar_dates(text: str, written_on: date) -> tuple[list, str]:
    """Every date with a month in it, in reading order, as (date, sure). Also the words left over."""
    found = []

    def take(pattern, read):
        nonlocal text
        for m in re.finditer(pattern, text):
            # "5 days before 8 January" is not 8 January.
            relative = re.search(r"\b(?:day|week|month)s? (?:from|before|after|of) (?:the )?$", text[:m.start()])
            found.append((m.start(), *((None, False) if relative else read(m))))
        text = re.sub(pattern, lambda m: " " * len(m[0]), text)

    def numeric(m):
        # South African order: day first. 03/04 could be read as 4 March, so it is not "sure".
        day, month, year = int(m[1]), int(m[2]), m[3]
        exact = _date(int(year) + 2000 * (len(year) == 2), month, day) if year else _nearest(day, month, written_on)
        return exact, day > 12 or day == month

    def named(day, month, year, one_day=True):
        month = MONTHS.index(month[:3]) + 1
        return (_date(2000 + int(year[-2:]), month, int(day)) if year else _nearest(int(day), month, written_on)), one_day

    def month_end(m):
        month = MONTHS.index(m[1][:3]) + 1
        year = int(m[2]) if m[2] else written_on.year + (month < written_on.month)
        return date(year, month, monthrange(year, month)[1]), True

    take(r"\b(\d{4})[-/](\d{1,2})[-/](\d{1,2})(?!\d)", lambda m: (_date(int(m[1]), int(m[2]), int(m[3])), True))
    take(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})\b", numeric)
    take(rf"\bend (?:of )?{MONTH}(?: (20\d{{2}}))?", month_end)
    # The optional first day is a range: "8-10 January", "15 & 16 January".
    take(rf"(?:\b(\d{{1,2}}){NTH}?{TO})?\b(\d{{1,2}}){NTH}?,?(?: of)? {MONTH}{YEAR}",
         lambda m: named(m[2], m[3], m[4], not m[1]))
    take(rf"{MONTH} (?:(\d{{1,2}}){NTH}?{TO})?(\d{{1,2}}){NTH}?\b{CLOCK}{YEAR}",
         lambda m: named(m[3], m[1], m[4], not m[2]))
    take(r"\b(?!24/7\b)(\d{1,2})/(\d{1,2})()\b", numeric)
    return [(day, sure) for _, day, sure in sorted(found, key=lambda f: f[0])], text


def _day_numbers(text: str, written_on: date) -> list:
    """ "the 15th" or "Friday the 8th", but not "the 2nd interview"."""
    found = []
    follows = r"(?= ?(?:$|[,.;:()&–-]|\d|at\b|by\b|before\b|and\b|or\b|to\b|for\b|latest\b|please\b|noon\b|of (this|next) month\b))"
    for m in re.finditer(rf"\b(\d{{1,2}}){NTH}\b{follows}", text):
        start = 1 if m[2] == "next" else 0
        for ahead in (start,) if m[2] else range(3):
            year, month = divmod(written_on.year * 12 + written_on.month - 1 + ahead, 12)
            day = _date(year, month + 1, int(m[1]))
            if m[2] or (day and day >= written_on):
                break
        found.append((day, True))
    return found


def _near_dates(text: str, written_on: date, weekdays: list[int]) -> tuple[date | None, bool]:
    """Dates counted from the day of the note: "tomorrow", "in 3 days", "by Friday"."""
    found = []
    if "tomorrow" in text:
        found.append((written_on + timedelta(days=2 if "day after tomorrow" in text else 1), True))
    if re.search(r"\b(today|tonight|this (morning|afternoon|evening))\b", text):
        found.insert(0, (written_on, True))
    if m := re.search(rf"\b(?:in|within) (?:the next )?(\d{{1,3}}|an?|{'|'.join(NUMBERS)})(?: \(\w+\))?(?: calendar)? ?"
                      r"(h|d|w)(?:ours?|rs?|ays?|eeks?)?\b", text):
        count = int(m[1]) if m[1].isdigit() else NUMBERS.index(m[1]) + 1 if m[1] in NUMBERS else 1
        found.append((written_on + timedelta(days={"h": count // 24, "d": count, "w": count * 7}[m[2]]), True))
    if m := re.search(r"\bend of (?:the |this )?(next )?month\b", text):
        first = written_on.replace(day=1) + timedelta(days=32 if m[1] else 0)
        found.append((first.replace(day=monthrange(first.year, first.month)[1]), True))
    if re.search(r"\bend of (the |this )?week\b", text) and not weekdays:
        found.append((written_on + timedelta(days=(4 - written_on.weekday()) % 7), written_on.weekday() < 5))
    if not found and not weekdays and re.search(r"\bend of (the )?day\b", text):  # not "end of day Friday"
        found.append((written_on, True))
    if found:
        return _decide(found, weekdays)

    for weekday in weekdays:
        ahead = (weekday - written_on.weekday()) % 7
        day, sure = written_on + timedelta(days=ahead or 7), ahead != 0
        if "next" in text:  # "next Friday": the coming one, or the one after? Pick next week and ask.
            day, sure = written_on + timedelta(days=7 + weekday - written_on.weekday()), False
        if m := re.search(rf"{DAY} (\d{{1,2}})\b{CLOCK}", text):  # "Friday 15": the date, unless it doesn't fit
            by_number = _day_numbers(f"{m[2]}th", written_on)[0][0]
            fits = by_number is not None and by_number.weekday() == weekday
            day, sure = by_number if fits else day, fits
        found.append((day, sure))
    return _decide(found, []) if found else (None, True)


def _decide(found: list, weekdays: list[int]) -> tuple[date | None, bool]:
    """The last date wins ("the 15th, no wait, the 12th"), but two different dates are never "sure"."""
    day, sure = found[-1]
    same = len({d for d, _ in found}) == 1
    agrees = not weekdays or (day is not None and weekdays == [day.weekday()])
    # A weekday settles 05/01 against 01/05.
    return day, day is not None and same and agrees and (sure or bool(weekdays))


def _nearest(day: int, month: int, written_on: date) -> date | None:
    """No year given. "8 January" in a December note means next month; a date just past stays in the past."""
    for year in (written_on.year - 1, written_on.year, written_on.year + 1):
        found = _date(year, month, day)
        if found and (written_on - found).days <= 60:
            return found
    return None


def _date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None
