import asyncio
import datetime

import discord
import pytest

from src.bot.cogs import moderation
from src.bot.cogs.moderation import Moderation, is_about_a_week, mute_duration


NOW = datetime.datetime(2026, 1, 1, tzinfo=datetime.UTC)


@pytest.fixture
def frozen_now(monkeypatch):
    class FrozenDatetime(datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW

    monkeypatch.setattr(moderation.datetime, "datetime", FrozenDatetime)


def until(**kwargs):
    return NOW + datetime.timedelta(**kwargs)


@pytest.mark.parametrize("left, expected", [
    (dict(days=7), True),
    (dict(days=6, hours=23, minutes=59, seconds=58), True),
    (dict(days=6, hours=23, minutes=50), True),
    (dict(days=6, hours=23, minutes=31), True),
    (dict(days=6, hours=23, minutes=29), False),
    (dict(days=6, hours=22), False),
    (dict(days=7, hours=1), False),
    (dict(days=14), False),
    (dict(hours=23, minutes=59), False),
])
def test_is_about_a_week(frozen_now, left, expected):
    assert is_about_a_week(until(**left)) is expected


def test_muted_command_duration_is_not_rounded(frozen_now):
    assert mute_duration(until(days=6, hours=23, minutes=58)) == "6 days, 23 hours, and 58 minutes"


class FakeChannel:
    def __init__(self):
        self.sent = []

    async def send(self, content=None, **kwargs):
        self.sent.append((content, kwargs))


class FakeMember:
    def __init__(self, timed_out_until=None):
        self.id = 42
        self.display_name = "Snom"
        self.name = "snom"
        self.mention = "<@42>"
        self.timed_out_until = timed_out_until
        self.guild = None


def announce(method, member):
    cog = Moderation(bot=None)
    channel = FakeChannel()
    cog.mute_announcement_channel = lambda guild, m: channel
    asyncio.run(getattr(cog, method)(member))
    return channel.sent


def test_week_mute_announcement_is_rounded(frozen_now):
    sent = announce("announce_mute_start", FakeMember(until(days=6, hours=23, minutes=58)))

    assert sent[0][0] == "**snom** got muted for a week, lmao 🤣"


def test_other_mute_announcements_are_exact(frozen_now):
    sent = announce("announce_mute_start", FakeMember(until(minutes=9, seconds=59)))

    assert sent[0][0] == "**snom** was muted for 9 minutes and 59 seconds"


def test_mute_cease_announcement_pings_member(frozen_now):
    member = FakeMember()
    sent = announce("announce_mute_cease", member)
    content, kwargs = sent[0]

    assert content == "**snom** is no longer muted. welcome back, <@42>! <3"
    mentions = kwargs["allowed_mentions"]
    assert mentions.users == [member]
    assert mentions.everyone is False and mentions.roles is False
