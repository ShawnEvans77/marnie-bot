'''Dates and times for Marnie's AI commands.

Claude reads and writes normal times in one time zone (claude.time_zone). Discord's timestamps, like
<t:1798517160:t>, show everyone their own time instead, so the times she writes are turned into those.
A moment is always a datetime with a time zone, like discord.py's created_at.'''

from ..constants.api import claude
from zoneinfo import ZoneInfo
import datetime, re

ZONE = ZoneInfo(claude.time_zone)

# Like "new york".
ZONE_NAME = claude.time_zone.rpartition("/")[2].replace("_", " ").lower()

TIMESTAMP = re.compile(r"<t:(-?\d{1,13})(?::[a-zA-Z])?>")

# A time in Claude's answer, like <time>2026-12-28 23:06</time>. An answer that was cut off may lack the end tag.
# It has to start with a number, so an answer about HTML can still mention the <time> tag.
WRITTEN_TIME = re.compile(r"<time>\s*(\d[^<>]*)(?:</time>|$)")

# Times further away than this are shown with their date.
SAME_DAY = datetime.timedelta(hours=12)


def clock(moment: datetime.datetime) -> str:
    '''Like "9:06 pm".'''

    return f"{moment.astimezone(ZONE):%I:%M %p}".lstrip("0").lower()


def date_and_time(moment: datetime.datetime) -> str:
    '''Like "monday, december 28, 2026 at 9:06 pm".'''

    local = moment.astimezone(ZONE)
    return f"{local:%A, %B} {local.day}, {local.year} at {clock(local)}".lower()


def day(moment: datetime.datetime) -> str:
    '''Like "2026-12-28".'''

    return f"{moment.astimezone(ZONE):%Y-%m-%d}"


def sent_at(moment: datetime.datetime, now: datetime.datetime) -> str:
    '''When a message was sent, like "9:06 pm", or "dec 25, 9:06 pm" on another day than now. Another year is shown too.'''

    local, today = moment.astimezone(ZONE), now.astimezone(ZONE)
    if local.date() == today.date():
        return clock(local)
    year = f" {local.year}" if local.year != today.year else ""
    return f"{local:%b} {local.day}{year}, {clock(local)}".lower()


def timestamps_to_words(text: str) -> str:
    '''Swaps Discord's timestamps for normal times, so Claude doesn't see a bare number. They say which time zone
    they're in, because a time that someone typed could be in any.'''

    def words(match) -> str:
        try:
            return f"{date_and_time(datetime.datetime.fromtimestamp(int(match[1]), ZONE))} {ZONE_NAME} time"
        except (ValueError, OverflowError, OSError):
            return match[0]  # Further away than Python's dates go.

    return TIMESTAMP.sub(words, text)


def times_to_timestamps(text: str, now: datetime.datetime) -> str:
    '''Swaps the times Claude wrote for Discord's timestamps. One that isn't a date and a time keeps its words.'''

    def timestamp(match) -> str:
        written = match[1].strip()
        try:
            # Python only reads hours with two digits.
            moment = datetime.datetime.fromisoformat(re.sub(r" (?=\d:)", " 0", written))
        except ValueError:
            return written

        # A date alone would become midnight in one time zone, which is the day before in others.
        if ":" not in written:
            return written

        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=ZONE)
        style = "t" if abs(moment - now) < SAME_DAY else "f"
        return f"<t:{int(moment.timestamp())}:{style}>"

    return WRITTEN_TIME.sub(timestamp, text)
