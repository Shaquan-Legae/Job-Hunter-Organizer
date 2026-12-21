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
    "EOD Friday": "2026-12-25", "end of day": "2026-12-21", "end of day tomorrow": "2026-12-22",
    "by Fri": "2026-12-25", "Weds": "2026-12-23", "Thurs 5pm": "2026-12-24",
    "Friday the 8th": "2027-01-08", "Monday 4th": "2027-01-04", "by the 15th": "2027-01-15",
    "the 23rd at noon": "2026-12-23", "fifteenth of January": "2027-01-15", "twenty first of January": "2027-01-21",
    "Jan. 8": "2027-01-08", "end January": "2027-01-31", "8 January 0900": "2027-01-08", "8 January 14:00": "2027-01-08",
    "2027/01/05": "2027-01-05", "2027-01-08T10:00": "2027-01-08", "15-01-2027": "2027-01-15", "15/01": "2027-01-15",
    "in 48 hours": "2026-12-23", "last day to apply is 8 January": "2027-01-08",
    "March the 8th": "2027-03-08", "15th, March": "2027-03-15", "8-Jan-2027": "2027-01-08", "15Jan": "2027-01-15", "15Jan2027": "2027-01-15",
    "30 Nov 27": "2027-11-30", "10 Dec '27": "2027-12-10", "8 January 17h00": "2027-01-08", "Jan 8 2pm": "2027-01-08",
    "last day of applications is 15 January 2027": "2027-01-15", "on or before 15 January 2027": "2027-01-15",
    "within 3 days of receipt, by 15 January 2027": "2027-01-15", "15 January 2027 or until filled": "2027-01-15",
    "15 January 2027, the day before the interview": "2027-01-15", "the first may be sent by 15 January": "2027-01-15",
    "by the 15th latest": "2027-01-15", "the 15th by 5pm": "2027-01-15", "15th of next month": "2027-01-15",
    "Fri 15": "2027-01-15", "Friday 5pm": "2026-12-25",
    "within 48 hrs": "2026-12-23", "within 14 (fourteen) days": "2027-01-04", "3 days from now": "2026-12-24",
    "tomorrow, Tuesday": "2026-12-22", "EOW": "2026-12-25", "EOM": "2026-12-31", "COB": "2026-12-21",
    "end of next month": "2027-01-31", "by month end": "2026-12-31", "end of next week": "2027-01-01",
    "you have 48 hours to respond": "2026-12-23", "3 days left to apply": "2026-12-24", "next week Friday": "2027-01-01", "this week Friday": "2026-12-25",
    "closes 31 January, 20 posts available": "2027-01-31", "8 January 30 min call": "2027-01-08",
    "8 January, 24 months experience": "2027-01-08", "30 Nov 27 at 5pm": "2027-11-30", "17:30 January 15": "2027-01-15",
    "the 15th EOD": "2027-01-15", "the 15th @ 5pm": "2027-01-15", "Friday Jan15": "2027-01-15", "15thJan2027": "2027-01-15",
    "15. Jan 27": "2027-01-15", "15 th January 2027": "2027-01-15", "9 th of November 27": "2027-11-09", "15–01–2027": "2027-01-15", "18 / 01 / 2027": "2027-01-18",
    "2027.01.15": "2027-01-15", "Friday 14.30": "2026-12-25",
    "2nd or 3rd year students, closes tomorrow": "2026-12-22", "You may send your CV until tomorrow": "2026-12-22",
    "15 May": "2027-05-15", "23rd, May": "2027-05-23", "by midnight": "2026-12-21", "8 January midnight": "2027-01-08",
}
UNSURE = {
    "next Friday": "2027-01-01",            # this week's Friday, or next week's?
    "05/01/2027": "2027-01-05",             # 5 January here, 1 May in the United States
    "Monday": "2026-12-28",                 # written on a Monday: today, or a week from now?
    "Thursday 8 January 2027": "2027-01-08",  # 8 January 2027 is a Friday
    "05/01": "2027-01-05", "next Fri": "2027-01-01", "Monday the 8th": "2027-01-08",
    "8-10 January": "2027-01-10", "today or tomorrow": "2026-12-22",  # two dates in one phrase
    "extended from 8 January to 15 January 2027": "2027-01-15", "January 8-10": "2027-01-10",
    "13/01/2027 - 15/01/2027": "2027-01-15", "8/9 January": "2027-01-09", "the 27th and 28th": "2026-12-28",
    "send it by tomorrow, start date 1 February 2027": "2027-02-01", "posted 10 December, closes in 2 weeks": "2027-01-04",
    "reply by the 18th, start 1 February 2027": "2027-02-01", "closes 31 October": "2026-10-31",
    "apply by tomorrow for the February intake": "2026-12-22",  # a month that was not read as a date
    "Friday 15.01": "2027-01-15", "Friday January 8-15": "2027-01-15", "Tuesday 24 8": "2026-12-22", "by Friday at 10 or 11": "2026-12-25",  # numbers that were not read
    "15 & 16 January": "2027-01-16", "Monday to Friday": "2026-12-25", "tomorrow (Friday)": "2026-12-22",
    "the fifteenth of January I think it was no wait she said the 12th of January": "2027-01-12",
}


@pytest.mark.parametrize("words, expected", SURE.items())
def test_clear_dates(words, expected):
    assert resolve(words, MONDAY) == (date.fromisoformat(expected), True)


@pytest.mark.parametrize("words, expected", UNSURE.items())
def test_dates_worth_asking_about(words, expected):
    assert resolve(words, MONDAY) == (date.fromisoformat(expected), False)


@pytest.mark.parametrize("words", ["soon", "asap", "next week", "mid January", "over the weekend", "31 February 2027",
                                   "before the 2nd interview", "24/7"])
def test_no_exact_day_means_no_date(words):
    assert resolve(words, MONDAY)[0] is None


@pytest.mark.parametrize("words", ["last Friday", "a week from Friday", "Friday week", "the day before 8 January",
                                   "within 10 days of the interview", "31 November", "5 days before 8 January",
                                   "first Monday of January", "2nd Friday of January", "a week today",
                                   "a week on Friday", "Friday fortnight", "Friday week at 5", "the day before the 18th",
                                   "within 5 working days", "18 Febuary 2027", "15.01"])
def test_dates_that_would_be_a_guess_are_asked_about(words):
    assert resolve(words, MONDAY) == (None, False)


def test_a_date_just_past_stays_in_the_past_over_new_year():
    assert resolve("28 December", date(2027, 1, 3))[0] == date(2026, 12, 28)


def test_dates_count_from_when_the_note_was_written():
    assert resolve("tomorrow", date(2026, 12, 1))[0] == date(2026, 12, 2)
