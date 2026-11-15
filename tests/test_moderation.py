import asyncio
import datetime

import discord
import pytest

from src.bot.cogs import moderation
from src.bot.cogs.moderation import Moderation, mute_duration, rounded_mute_duration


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
    (dict(days=6, hours=23), "a week"),
    (dict(days=6, hours=23, minutes=59, seconds=58), "a week"),
    (dict(weeks=1), "a week"),
    (dict(days=13, hours=23), "2 weeks"),
    (dict(days=27, hours=23, minutes=59), "4 weeks"),
    (dict(days=10), "10 days"),
    (dict(hours=23, minutes=59, seconds=59), "a day"),
    (dict(days=1, hours=13), "2 days"),
    (dict(minutes=59, seconds=59), "an hour"),
    (dict(hours=2, minutes=10), "2 hours"),
    (dict(minutes=9, seconds=59), "10 minutes"),
    (dict(minutes=4, seconds=58), "5 minutes"),
    (dict(seconds=59.6), "a minute"),
    (dict(seconds=30), "30 seconds"),
    (dict(seconds=0), "a second"),
])
def test_rounded_mute_duration(frozen_now, left, expected):
    assert rounded_mute_duration(until(**left)) == expected


def test_muted_command_duration_is_not_rounded(frozen_now):
    assert mute_duration(until(days=6, hours=23)) == "6 days and 23 hours"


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


def test_mute_start_announcement_is_rounded(frozen_now):
    sent = announce("announce_mute_start", FakeMember(until(days=6, hours=23)))

    assert sent[0][0] == "**snom** got muted for a week, lmao 🤣"


def test_mute_cease_announcement_pings_member(frozen_now):
    member = FakeMember()
    sent = announce("announce_mute_cease", member)
    content, kwargs = sent[0]

    assert content == "**snom** is no longer muted. welcome back, <@42>! <3"
    mentions = kwargs["allowed_mentions"]
    assert mentions.users == [member]
    assert mentions.everyone is False and mentions.roles is False
