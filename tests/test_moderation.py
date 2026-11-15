import asyncio
import datetime

import discord
import pytest

from src.bot.cogs import moderation
from src.bot.cogs.moderation import Moderation, discord_mute_preset, mute_duration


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
    (dict(seconds=60), "60 seconds"),
    (dict(seconds=58), "60 seconds"),
    (dict(minutes=4, seconds=58), "5 minutes"),
    (dict(minutes=9, seconds=58), "10 minutes"),
    (dict(minutes=59, seconds=58), "1 hour"),
    (dict(hours=23, minutes=59, seconds=58), "1 day"),
    (dict(days=7), "a week"),
    (dict(days=6, hours=23, minutes=59, seconds=58), "a week"),
    (dict(days=6, hours=23, minutes=50), "a week"),
    (dict(seconds=30), None),
    (dict(minutes=7), None),
    (dict(hours=2), None),
    (dict(days=6, hours=22), None),
    (dict(days=14), None),
])
def test_discord_mute_preset(frozen_now, left, expected):
    assert discord_mute_preset(until(**left)) == expected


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


def test_preset_mute_announcements_are_rounded(frozen_now):
    sent = announce("announce_mute_start", FakeMember(until(minutes=9, seconds=59)))

    assert sent[0][0] == "**snom** was muted for 10 minutes"


def test_custom_mute_announcements_are_exact(frozen_now):
    sent = announce("announce_mute_start", FakeMember(until(hours=2, minutes=30)))

    assert sent[0][0] == "**snom** was muted for 2 hours and 30 minutes"


def test_mute_cease_announcement_pings_member(frozen_now):
    member = FakeMember()
    sent = announce("announce_mute_cease", member)
    content, kwargs = sent[0]

    assert content == "**snom** is no longer muted. welcome back, <@42>! <3"
    mentions = kwargs["allowed_mentions"]
    assert mentions.users == [member]
    assert mentions.everyone is False and mentions.roles is False


class FakeGuildMember:
    def __init__(self, member_id, name, guild):
        self.id = member_id
        self.name = name
        self.display_name = name.title()
        self.global_name = None
        self.guild = guild


class FakeGuild:
    def __init__(self, *names):
        self.id = 7
        self.members = [FakeGuildMember(i, name, self) for i, name in enumerate(names, start=1)]

    def get_member(self, member_id):
        return next((m for m in self.members if m.id == member_id), None)


class FakeCtx(FakeChannel):
    def __init__(self, guild, author=None):
        super().__init__()
        self.guild = guild
        self.author = author


def run_command(marnie, name, ctx, **kwargs):
    asyncio.run(marnie.bot.get_command(name)(ctx, **kwargs))
    return ctx.sent[0][0]


def mute(marnie, member, times=1):
    cog = marnie.bot.get_cog("Moderation")
    for _ in range(times):
        cog.count_mute(member)


def test_mutecount_starts_at_zero_for_yourself(marnie):
    guild = FakeGuild("snom", "frosmoth")

    assert run_command(marnie, "mutecount", FakeCtx(guild, author=guild.members[0])) == "**snom** has been muted 0 times since i woke up!"


def test_mutecount_finds_people_by_name(marnie):
    guild = FakeGuild("snom", "frosmoth")
    mute(marnie, guild.members[1])

    assert run_command(marnie, "mutecount", FakeCtx(guild, guild.members[0]), query="frosm") == "**frosmoth** has been muted once since i woke up!"


def test_mutecount_laughs_at_repeat_offenders(marnie):
    guild = FakeGuild("snom")
    mute(marnie, guild.members[0], times=3)

    assert run_command(marnie, "mutecount", FakeCtx(guild), query="snom") == "**snom** has been muted 3 times since i woke up, lmao 🤣"


def test_mutecount_unknown_person(marnie):
    assert run_command(marnie, "mutecount", FakeCtx(FakeGuild("snom")), query="pikachu") == "i couldn't find anybody named \"pikachu\"... check their spelling?"


def test_mutecount_outside_a_server(marnie):
    assert run_command(marnie, "mutecount", FakeCtx(None), query="snom") == "i can only count mutes inside a server, silly!"


def test_topmute_with_nobody_muted(marnie):
    assert run_command(marnie, "topmute", FakeCtx(FakeGuild("snom"))) == "nobody has been muted since i woke up. none to list! 😇"


def test_topmute_lists_only_who_was_muted(marnie):
    guild = FakeGuild("snom", "frosmoth", "eevee")
    mute(marnie, guild.members[1], times=2)
    mute(marnie, guild.members[0])

    assert run_command(marnie, "topmute", FakeCtx(guild)) == (
        "**most muted** since i woke up:\n"
        "🥇 **frosmoth** - 2 mutes\n"
        "🥈 **snom** - 1 mute"
    )


def test_topmute_lists_three_and_skips_people_who_left(marnie):
    guild = FakeGuild("a", "b", "c", "d")
    for times, member in enumerate(guild.members, start=1):
        mute(marnie, member, times)
    guild.members.pop()  # "d", the most muted, left the server

    assert run_command(marnie, "topmute", FakeCtx(guild)) == (
        "**most muted** since i woke up:\n"
        "🥇 **c** - 3 mutes\n"
        "🥈 **b** - 2 mutes\n"
        "🥉 **a** - 1 mute"
    )


def test_new_mutes_are_counted_but_extensions_are_not(marnie, frozen_now):
    cog = marnie.bot.get_cog("Moderation")
    guild = FakeGuild("snom")
    member = guild.members[0]
    cog.announce_mute_start = lambda m: asyncio.sleep(0)
    cog.schedule_mute_cease = lambda m: None

    def update(before, after):
        old, new = FakeGuildMember(1, "snom", guild), FakeGuildMember(1, "snom", guild)
        old.timed_out_until, new.timed_out_until = before, after
        asyncio.run(cog.on_member_update(old, new))

    update(None, until(minutes=5))
    update(until(minutes=5), until(minutes=10))

    assert cog.mute_counts[guild.id][member.id] == 1


def test_uptime(marnie, monkeypatch):
    from src.bot.cogs import utility

    cog = marnie.bot.get_cog("Utility")
    cog.started_at = NOW - datetime.timedelta(hours=2, minutes=5)

    class FrozenDatetime(datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW

    monkeypatch.setattr(utility.datetime, "datetime", FrozenDatetime)

    assert run_command(marnie, "uptime", FakeCtx(None)) == (
        f"i've been online for **2 hours and 5 minutes**! i was last turned on <t:{int(cog.started_at.timestamp())}:f>."
    )
