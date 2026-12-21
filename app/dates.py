"""Turns the date words found in a note into a calendar date.

The AI never does this. It only copies the words ("by Friday"), and this file does the maths,
so the same words always give the same date and every rule can be tested.

It works in three steps: tidy the words, find every date in them, then decide. The date is only
"sure" if everything in the phrase agrees: one date, no other weekday, and no date words left unread.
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
# "8 January 27" is a year, but "8 January 30 min call" and "31 January, 20 posts" are not.
YEAR = r"(?:,? (20\d\d\b|'\d\d\b|(?<!, )[23]\d\b(?= ?(?:$|[,;.:()@]|at\b|by\b|end of day\b))))?"
TO = r" ?(?:-|/|&|to|and|or) ?"
FROM = r"\b(?:day|week|month)s? (?:from|before|after(?! tomorrow)|of)\b"

# Counted from something else: "the day before the interview", "last Friday", "Friday week".
RELATIVE = rf"\blast (?:week|month|{DAY})|{FROM}|{DAY} week\b(?! \d)|\b(?<!next )(?<!this )week (?:today|tomorrow|on|{DAY})|\bfortnight\b"

TIDY = [(re.compile(pattern), plain) for pattern, plain in (
    (r"[‐‑‒–—]", "-"), (r"’", "'"), (r"\s+", " "),
    (r"\b(tmrw?|tmw|tomorow|tommorow|tommorrow)\b", "tomorrow"),
    (r"\beow\b", "end of week"), (r"\beom\b|\bmonth[- ]end\b", "end of month"), (r"\byear[- ]end\b", "end of year"),
    (r"\b(eod|cob|eob|(?:close|end) of business)\b", "end of day"),
    # Times go, so their numbers can't be read as days or years. 15.01 stays: it may be a date.
    (r"(?<![\d/.-])\d{1,2}(?:[:h][0-5]\d|\.(?:00|1[3-9]|[2-5]\d))\b(?![/.-]\d)(?: ?[ap]\.?m\b)?", " "),
    (r"(?<![\d/.-])\d{1,2} ?(?:[ap]\.?m|h)\b(?! ?ours?)(?<!\bin \dh)(?<!\bin \d\dh)", " "),
    (r"(?<= )(?!20[2-9]\d)(?:[01]\d|2[0-3])[0-5]\d\b(?![/.-])", " "),
    (rf"\d{{1,2}}{NTH}(?:(?:,| or| and| to|/|-) ?\d{{1,2}}{NTH})*[- ]years?\b", " "),  # "2nd or 3rd year students"
    (r"\b(\d{1,2}) ([-/]) (\d{1,2}) \2 (\d{4})\b", r"\1\2\3\2\4"),
    (r"\b(twenty|thirty) (?=[a-z]+(?:st|nd|rd|th)\b)", r"\1-"),
    (rf"(?<=\d) (?={NTH}\b)", ""),
    (rf"(?<=\d)({NTH}?)\.?(?: ?[-/] ?| )?(?=(?:{'|'.join(MONTHS)}))", r"\1 "),    # 8-Jan, 15thJan, 15. Jan
    (rf"\b({'|'.join(MONTHS)})([a-z]*)(?=\d)", r"\1\2 "),                          # Jan15
    (rf"{MONTH}(?: ?[-/] ?| )?(?:the )?(?=\d)", r"\1 "),                            # Jan-15, March the 8th
    (rf"\bend-(?={MONTH})", "end "),
    (r"\b(?:within |in )?(\w+) (day|week)s? from (?:today|now)\b", r"in \1 \2s"),
    (rf"\b({'|'.join(ORDINALS)})(?=,? (?:of )?{MONTH})", lambda m: f"{ORDINALS.index(m[1]) + 1}th"),
    # "You may apply": only a month next to a number or after by, in, of, end, mid, early, late.
    (r"(?<!\d )(?<!\d[a-z][a-z] )(?<!\d[a-z][a-z], )(?<!by )(?<!in )(?<!of )(?<!end )(?<!mid )(?<!mid-)(?<!early )(?<!late )\bmay\b(?! \d)",
     "might"),
    (r" +", " "),
)]


def resolve(words: str, written_on: date) -> tuple[date | None, bool]:
    """Return (date, sure). The date is None when the words name no exact day ("soon").

    `sure` is False when the words could be read in two ways or hold something this file can't read.
    """
    text = words.lower().strip()
    for pattern, plain in TIDY:
        text = pattern.sub(plain, text)
    text = text.strip()
    weekdays = {DAYS.index(m[1][:3]) for m in re.finditer(DAY, text)}

    found, rest = _find(text, written_on, weekdays)
    if not found:
        vague = not weekdays and not re.search(rf"\d|{RELATIVE}", rest)  # "soon", "mid January"
        return None, vague
    # The last date wins ("the 15th, no wait, the 12th"), but two different dates are never sure.
    _, day, sure, kind = max(found, key=lambda f: f[0])
    if day is None:
        return None, False
    unread = kind != "calendar" and re.search(rf"{MONTH}|\d{NTH}\b", rest)
    unread = unread or (kind == "weekday" and re.search(r"\d", rest))  # "Tuesday 24 8"
    if kind == "weekday" and re.search(MONTH, rest):  # "first Monday of January" is not this Monday
        return None, False
    same = {f[1] for f in found} == {day}
    if weekdays and kind != "weekday":  # it must agree, and then it also settles 05/01 against 01/05
        sure = sure is not False and weekdays == {day.weekday()}
    return day, bool(same and not unread and sure)


def _find(text: str, written_on: date, weekdays: set[int]) -> tuple[list, str]:
    """Every date in the text as (position, date, sure, kind), and the text without them."""
    found = []

    def take(kind, pattern, read):
        nonlocal text
        for m in re.finditer(pattern, text):
            relative = re.search(FROM + r" (?:the )?$", text[:m.start()])  # "5 days before 8 January"
            found.append((m.start(), *((None, False) if relative else read(m)), kind))
        text = re.sub(pattern, lambda m: " " * len(m[0]), text)

    def after(days):
        return written_on + timedelta(days=days)

    def numeric(m):
        # South African order: day first. 03/04 could be read as 4 March, so it is not sure.
        day, month, year = int(m[1]), int(m[2]), m[3]
        exact, sure = (_date(int(year) + 2000 * (len(year) == 2), month, day), True) if year else _nearest(day, month, written_on)
        return exact, sure and (day > 12 or day == month or None)  # None: a weekday can settle it

    def named(day, month, year, one_day):
        month = MONTHS.index(month[:3]) + 1
        exact, sure = (_date(2000 + int(year[-2:]), month, int(day)), True) if year else _nearest(int(day), month, written_on)
        return exact, sure and one_day

    def month_end(m):
        month = MONTHS.index(m[1][:3]) + 1
        year = int(m[2]) if m[2] else written_on.year + (month < written_on.month)
        return date(year, month, monthrange(year, month)[1]), True

    take("calendar", r"\b(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?!\d)", lambda m: (_date(int(m[1]), int(m[2]), int(m[3])), True))
    take("calendar", r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})\b", numeric)
    take("calendar", rf"\bend (?:of )?{MONTH}(?: (20\d\d))?", month_end)
    # The optional first day is a range: "8-10 January", "15 & 16 January".
    take("calendar", rf"(?:\b(\d{{1,2}}){NTH}?{TO})?\b(\d{{1,2}}){NTH}?,?(?: of)? {MONTH}{YEAR}",
         lambda m: named(m[2], m[3], m[4], not m[1]))
    take("calendar", rf"{MONTH} (?:(\d{{1,2}}){NTH}?{TO})?(\d{{1,2}}){NTH}?\b{YEAR}", lambda m: named(m[3], m[1], m[4], not m[2]))
    take("calendar", r"\b(?!24/7\b)(\d{1,2})/(\d{1,2})()\b", numeric)

    # "the 15th" or "Friday the 8th", but not "the 2nd interview".
    take("day number", rf"\b(\d{{1,2}}){NTH}\b(?= ?(?:$|[,.;:()&@!?-]|\d|(?:at|by|before|and|or|to|for|latest|please|noon|midnight"
         r"|in the|if|end of day)\b)| of (this|next) month\b)( of (?:this|next) month)?",
         lambda m: (_day_number(int(m[1]), written_on, m[2]), True))
    if not found and re.search(RELATIVE, text):
        return [], text

    take("near", r"\bday after tomorrow\b", lambda m: (after(2), True))
    take("near", r"\btomorrow\b", lambda m: (after(1), True))
    take("near", r"\b(?:today|tonight|this (?:morning|afternoon|evening))\b", lambda m: (written_on, True))
    count = rf"(\d{{1,3}}|an?|{'|'.join(NUMBERS)})(?: \(\w+\))?(?: calendar)? ?(h|d|w)(?:ours?|rs?|ays?|eeks?)?\b"
    for pattern in (rf"\b(?:in|within|have|valid for) (?:the next )?{count}(?! (?:or|of|from|before|after)\b)", rf"\b{count} left\b"):
        take("near", pattern, lambda m: (after(_count(m[1]) // 24 if m[2] == "h" else _count(m[1]) * (7 if m[2] == "w" else 1)), True))

    def end_of_month(m):
        first = written_on.replace(day=1) + timedelta(days=32 if m[1] else 0)
        return first.replace(day=monthrange(first.year, first.month)[1]), True

    take("near", r"\bend of (?:the |this )?(next )?month\b", end_of_month)
    take("near", r"\bend of (?:the |this )?year\b", lambda m: (date(written_on.year, 12, 31), True))
    if not weekdays:
        take("near", r"\bend of (?:the |this )?(next )?week\b", lambda m: (
            after(11 - written_on.weekday()) if m[1] else after((4 - written_on.weekday()) % 7), written_on.weekday() < 5))
        if not found:  # not "the 15th, end of day"
            take("near", r"\bend of (?:the )?day\b|\bmidnight\b", lambda m: (written_on, True))

    def weekday(m):
        wanted = DAYS.index(m[1][:3])
        if m[2]:  # "Friday 15" is a date if the 15th is a Friday
            by_number = _day_number(int(m[2]), written_on)
            if by_number and by_number.weekday() == wanted:
                return by_number, True
        if "next" in text:  # "next Friday": the coming one, or the one after? Pick next week and ask.
            return after(7 + wanted - written_on.weekday()), "next week" in text
        ahead = (wanted - written_on.weekday()) % 7
        return after(ahead or 7), ahead != 0 and not m[2]

    if not found:  # otherwise the weekday only checks the date that was found
        take("weekday", rf"{DAY}(?: (\d{{1,2}})\b)?", weekday)
    return found, text


def _count(word: str) -> int:
    return int(word) if word.isdigit() else NUMBERS.index(word) + 1 if word in NUMBERS else 1


def _day_number(day: int, written_on: date, which: str | None = None) -> date | None:
    """The next date with this day number, or the one in "this" or "next" month if the words say so."""
    for ahead in {"this": (0,), "next": (1,)}.get(which, range(3)):
        year, month = divmod(written_on.year * 12 + written_on.month - 1 + ahead, 12)
        found = _date(year, month + 1, day)
        if found and (which or found >= written_on):
            return found
    return None


def _nearest(day: int, month: int, written_on: date) -> tuple[date | None, bool]:
    """No year given. "8 January" in a December note means next month; a date just past stays in the past."""
    for year in (written_on.year - 1, written_on.year, written_on.year + 1):
        found = _date(year, month, day)
        if found and (written_on - found).days <= 60:
            return found, -330 <= (written_on - found).days <= 14  # "30 November" in January: last year or this one?
    return None, False


def _date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None
