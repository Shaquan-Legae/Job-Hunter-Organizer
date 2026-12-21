from datetime import date

import pytest

from app.dates import resolve

MONDAY = date(2026, 12, 21)

SURE = {
    "2027-01-08": "2027-01-08", "8 January 2027": "2027-01-08", "Friday 8 January 2027": "2027-01-08",
    "by the 12th of January": "2027-01-12", "January 12": "2027-01-12", "before 8 Jan": "2027-01-08",
    "18 December": "2026-12-18", "13/01/2027": "2027-01-13", "5 May 2027": "2027-05-05",
    "today": "2026-12-21", "tonight": "2026-12-21", "tomorrow morning": "2026-12-22", "tmrw": "2026-12-22",
    "the day after tomorrow": "2026-12-23", "in 3 days": "2026-12-24", "within two weeks": "2027-01-04",
    "by Friday": "2026-12-25", "end of the week": "2026-12-25", "end of the month": "2026-12-31",
    "end of January": "2027-01-31",
}
UNSURE = {
    "next Friday": "2027-01-01",            # this week's Friday, or next week's?
    "05/01/2027": "2027-01-05",             # 5 January here, 1 May in the United States
    "Monday": "2026-12-28",                 # written on a Monday: today, or a week from now?
    "Thursday 8 January 2027": "2027-01-08",  # 8 January 2027 is a Friday
}


@pytest.mark.parametrize("words, expected", SURE.items())
def test_clear_dates(words, expected):
    assert resolve(words, MONDAY) == (date.fromisoformat(expected), True)


@pytest.mark.parametrize("words, expected", UNSURE.items())
def test_dates_worth_asking_about(words, expected):
    assert resolve(words, MONDAY) == (date.fromisoformat(expected), False)


@pytest.mark.parametrize("words", ["soon", "asap", "next week", "mid January", "over the weekend", "31 February 2027"])
def test_no_exact_day_means_no_date(words):
    assert resolve(words, MONDAY)[0] is None


def test_dates_count_from_when_the_note_was_written():
    assert resolve("tomorrow", date(2026, 12, 1))[0] == date(2026, 12, 2)
