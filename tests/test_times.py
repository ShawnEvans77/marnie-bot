'''The times Marnie's AI commands read and write.'''

import datetime

import pytest

from src.utils.times import clock, date_and_time, sent_at, times_to_timestamps, timestamps_to_words

# Monday, December 28, 2026 at 9:06 pm in New York.
NOW = datetime.datetime(2026, 12, 29, 2, 6, tzinfo=datetime.UTC)


def utc(*parts) -> datetime.datetime:
    return datetime.datetime(*parts, tzinfo=datetime.UTC)


def test_the_date_is_the_one_in_new_york():
    assert date_and_time(NOW) == "monday, december 28, 2026 at 9:06 pm"


@pytest.mark.parametrize("moment, expected", [
    (utc(2026, 12, 28, 5), "12:00 am"),
    (utc(2026, 12, 28, 17, 5), "12:05 pm"),
    (utc(2026, 7, 1, 17, 5), "1:05 pm"),  # Daylight saving time.
])
def test_clock(moment, expected):
    assert clock(moment) == expected


def test_a_message_from_another_day_shows_its_date():
    assert sent_at(utc(2026, 12, 28, 5), NOW) == "12:00 am"
    assert sent_at(utc(2026, 12, 28, 4, 59), NOW) == "dec 27, 11:59 pm"
    assert sent_at(utc(2025, 12, 28, 17), NOW) == "dec 28 2025, 12:00 pm"


@pytest.mark.parametrize("text, expected", [
    ("at <t:1798517160>", "at monday, december 28, 2026 at 11:06 pm new york time"),
    ("<t:1798517160:R>", "monday, december 28, 2026 at 11:06 pm new york time"),
    ("<t:9999999999999:f>", "<t:9999999999999:f>"),
    ("<t:snom>", "<t:snom>"),
])
def test_timestamps_to_words(text, expected):
    assert timestamps_to_words(text) == expected


@pytest.mark.parametrize("written, expected", [
    ("2026-12-28 23:06", "<t:1798517160:t>"),
    (" 2026-12-28T23:06:00 ", "<t:1798517160:t>"),
    ("2026-12-29 04:06+00:00", "<t:1798517160:t>"),
    ("2026-07-01 13:05", "<t:1782925500:f>"),  # Daylight saving time, and far enough away to need the date.
    ("2026-12-28 9:07", "<t:1798466820:t>"),
    ("2027-12-25", "2027-12-25"),
    ("11:06 pm", "11:06 pm"),
    ("2026-13-45 99:99", "2026-13-45 99:99"),
    ("9999-12-31 23:59", "<t:253402318740:f>"),
])
def test_times_to_timestamps(written, expected):
    assert times_to_timestamps(f"it's at <time>{written}</time>, ok?", NOW) == f"it's at {expected}, ok?"


def test_a_time_that_was_cut_off_leaves_no_tag():
    assert times_to_timestamps("it's at <time>2026-12-...", NOW) == "it's at 2026-12-..."


def test_an_answer_can_mention_the_html_tag():
    text = "the <time> tag marks a date, and </time> ends it"
    assert times_to_timestamps(text, NOW) == text


def test_every_time_in_an_answer_is_changed():
    text = "<time>2026-12-28 23:06</time> or <time>2026-12-28 23:07</time>"
    assert times_to_timestamps(text, NOW) == "<t:1798517160:t> or <t:1798517220:t>"
