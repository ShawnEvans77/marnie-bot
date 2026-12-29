import asyncio
import datetime
from types import SimpleNamespace

import discord
import pytest

from src.bot.cogs import moderation
from src.bot.cogs.moderation import Moderation, can_send, discord_mute_preset, mute_duration
from .fakes import FakeCtx, freeze_time


NOW = datetime.datetime(2026, 1, 1, tzinfo=datetime.UTC)


@pytest.fixture
def frozen_now(monkeypatch):
    freeze_time(monkeypatch, moderation, NOW)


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
    channel = FakeCtx()
    cog.mute_announcement_channel = lambda guild, m: channel
    asyncio.run(getattr(cog, method)(member))
    return channel.calls


def test_week_mute_announcement_is_rounded(frozen_now):
    sent = announce("announce_mute_start", FakeMember(until(days=6, hours=23, minutes=58)))

    assert sent[0][0] == "**snom** got muted for a whole week. what did they do?"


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

    assert content == "**snom** is no longer muted. welcome back, <@42>. behave, got it?"
    mentions = kwargs["allowed_mentions"]
    assert mentions.users == [member]
    assert mentions.everyone is False and mentions.roles is False


@pytest.mark.parametrize("method", ["announce_mute_start", "announce_mute_cease"])
def test_names_with_markdown_are_shown_as_typed(frozen_now, method):
    member = FakeMember(until(minutes=5))
    member.display_name = "__Ash__"

    assert announce(method, member)[0][0].startswith(r"**\_\_ash\_\_** ")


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


def run_command(marnie, name, ctx, **kwargs):
    asyncio.run(marnie.bot.get_command(name)(ctx, **kwargs))
    return ctx.sent[0]


def mute(marnie, member, times=1):
    cog = marnie.bot.get_cog("Moderation")
    for _ in range(times):
        cog.count_mute(member)


def test_mutecount_starts_at_zero_for_yourself(marnie):
    guild = FakeGuild("snom", "frosmoth")

    assert run_command(marnie, "mutecount", FakeCtx(guild, author=guild.members[0])) == "**snom** has been muted 0 times since i woke up."


def test_mutecount_finds_people_by_name(marnie):
    guild = FakeGuild("snom", "frosmoth")
    mute(marnie, guild.members[1])

    assert run_command(marnie, "mutecount", FakeCtx(guild, guild.members[0]), query="frosm") == "**frosmoth** has been muted once since i woke up."


def test_mutecount_calls_out_repeat_offenders(marnie):
    guild = FakeGuild("snom")
    mute(marnie, guild.members[0], times=3)

    assert run_command(marnie, "mutecount", FakeCtx(guild), query="snom") == "**snom** has been muted 3 times since i woke up... a proper troublemaker."


def test_mutecount_unknown_person(marnie):
    assert run_command(marnie, "mutecount", FakeCtx(FakeGuild("snom")), query="pikachu") == "i couldn't find anybody named \"pikachu\"... check their spelling?"


def test_mutecount_outside_a_server(marnie):
    assert run_command(marnie, "mutecount", FakeCtx(None), query="snom") == "i can only count mutes in a server, not in dms."


def test_topmute_with_nobody_muted(marnie):
    assert run_command(marnie, "topmute", FakeCtx(FakeGuild("snom"))) == "nobody's been muted since i woke up. good on you lot."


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

    freeze_time(monkeypatch, utility, NOW)

    assert run_command(marnie, "uptime", FakeCtx(None)) == (
        f"i've been up for **2 hours and 5 minutes**, since <t:{int(cog.started_at.timestamp())}:f>."
    )


@pytest.fixture
def unmuting(monkeypatch):
    '''A Moderation cog whose timed unmutes don't really sleep. Returns it with who it announced and how long it slept.'''

    cog = Moderation(bot=None)
    announced, slept = [], []
    real_sleep = asyncio.sleep

    async def sleep(delay):
        slept.append(delay)
        await real_sleep(0)

    async def announce_mute_cease(member):
        announced.append(member)

    monkeypatch.setattr(moderation.asyncio, "sleep", sleep)
    cog.announce_mute_cease = announce_mute_cease
    return cog, announced, slept


def muted_member(guild_id=7, **left):
    '''A muted member, whose server says (when asked again) that the mute is over.'''

    member = FakeMember(until(**left))
    unmuted = FakeMember()

    async def fetch_member(member_id):
        return unmuted

    member.guild = SimpleNamespace(id=guild_id, members=[member], fetch_member=fetch_member)
    return member, unmuted


def test_unmute_is_announced_when_the_time_runs_out(frozen_now, unmuting):
    cog, announced, slept = unmuting
    member, unmuted = muted_member(minutes=5)

    async def scenario():
        cog.schedule_mute_cease(member)
        await asyncio.gather(*cog.mute_cease_tasks.values())

    asyncio.run(scenario())

    assert slept == [300]
    assert announced == [unmuted]
    assert cog.mute_cease_tasks == {}


def test_unmute_is_not_announced_if_the_mute_was_extended(frozen_now, unmuting):
    cog, announced, _ = unmuting
    member, still_muted = muted_member(minutes=5)
    still_muted.timed_out_until = until(hours=1)

    asyncio.run(cog.announce_mute_cease_after_timeout(member.guild, member.id, member.timed_out_until))

    assert announced == []


def test_unmuting_early_cancels_the_timed_announcement(frozen_now, unmuting):
    cog, announced, _ = unmuting
    member, _ = muted_member(minutes=5)

    async def scenario():
        cog.schedule_mute_cease(member)
        task = cog.mute_cease_tasks[(7, 42)]
        cog.cancel_mute_cease(member)
        await asyncio.gather(task, return_exceptions=True)

    asyncio.run(scenario())

    assert announced == []
    assert cog.mute_cease_tasks == {}


def test_someone_unmuted_while_she_was_disconnected_is_announced_when_she_reconnects(frozen_now, unmuting):
    cog, announced, slept = unmuting
    member, unmuted = muted_member(days=7)
    cog.bot = SimpleNamespace(guilds=[member.guild])

    async def scenario():
        cog.schedule_mute_cease(member)
        old_task = cog.mute_cease_tasks[(7, 42)]
        member.timed_out_until = None
        await cog.on_ready()
        await asyncio.gather(old_task, *cog.mute_cease_tasks.values(), return_exceptions=True)
        assert old_task.cancelled()

    asyncio.run(scenario())

    assert slept == [0]
    assert announced == [unmuted]
    assert cog.mute_cease_tasks == {}


def test_people_already_muted_at_startup_get_an_unmute_announcement(frozen_now, unmuting):
    cog, announced, slept = unmuting
    member, unmuted = muted_member(hours=1)
    not_muted = FakeMember()
    not_muted.id, not_muted.guild = 43, member.guild
    member.guild.members.append(not_muted)
    cog.bot = SimpleNamespace(guilds=[member.guild])

    async def scenario():
        await cog.on_ready()
        await asyncio.gather(*cog.mute_cease_tasks.values())

    asyncio.run(scenario())

    assert slept == [3600]
    assert announced == [unmuted]


def channel_allowing(kind, **permissions):
    '''A channel or thread where Marnie has only these permissions.'''

    class Channel(kind):
        def __init__(self): pass
        def permissions_for(self, member): return discord.Permissions(view_channel=True, **permissions)

    return Channel()


@pytest.mark.parametrize("kind, permissions, expected", [
    (discord.TextChannel, dict(send_messages=True), True),
    (discord.TextChannel, dict(send_messages_in_threads=True), False),
    (discord.Thread, dict(send_messages_in_threads=True), True),
    (discord.Thread, dict(send_messages=True), False),
])
def test_threads_and_channels_have_their_own_permission(kind, permissions, expected):
    assert can_send(channel_allowing(kind, **permissions), SimpleNamespace(me=object())) is expected


def test_unmute_is_still_announced_if_the_mute_message_fails(frozen_now, unmuting):
    cog, announced, _ = unmuting
    member, unmuted = muted_member(minutes=5)

    async def refuse(member):
        raise discord.Forbidden(SimpleNamespace(status=403, reason="Forbidden"), "missing permissions")

    cog.announce_mute_start = refuse

    async def scenario():
        with pytest.raises(discord.Forbidden):
            await cog.on_member_update(SimpleNamespace(timed_out_until=None), member)
        await asyncio.gather(*cog.mute_cease_tasks.values())

    asyncio.run(scenario())

    assert announced == [unmuted]


def test_rejoining_while_muted_still_gets_an_unmute_announcement(frozen_now, unmuting):
    cog, announced, slept = unmuting
    member, unmuted = muted_member(minutes=5)
    cog.last_spoken_channels = {(7, 42): 1}

    async def scenario():
        cog.schedule_mute_cease(member)
        await cog.on_member_remove(member)
        assert cog.mute_cease_tasks == {}
        await cog.on_member_join(member)
        await asyncio.gather(*cog.mute_cease_tasks.values())

    asyncio.run(scenario())

    assert slept == [300]
    assert announced == [unmuted]
    assert cog.last_spoken_channels == {(7, 42): 1}


def test_joining_without_a_mute_schedules_nothing(frozen_now, unmuting):
    cog, _, _ = unmuting
    member = FakeMember()
    member.guild = SimpleNamespace(id=7)
    cog.last_spoken_channels = {(7, 42): 1}

    asyncio.run(cog.on_member_join(member))
    asyncio.run(cog.on_member_remove(member))

    assert cog.mute_cease_tasks == {}
    assert cog.last_spoken_channels == {}


def test_a_long_list_of_muted_people_is_split_and_asks_discord_nothing(marnie, frozen_now):
    guild = FakeGuild(*(f"a_rather_long_member_name_{number}" for number in range(60)), "free")
    for member in guild.members: member.timed_out_until = until(days=6, hours=23, minutes=58)
    guild.members[-1].timed_out_until = until(minutes=-1)
    ctx = FakeCtx(guild)

    asyncio.run(marnie.bot.get_command("muted")(ctx))

    assert len(ctx.sent) > 1 and all(len(text) <= 2000 for text in ctx.sent)
    lines = "\n".join(ctx.sent).splitlines()
    assert len(lines) == 60
    assert lines[0] == "**a\\_rather\\_long\\_member\\_name\\_0** is muted for 6 days, 23 hours, and 58 minutes"


def test_nobody_muted(marnie, frozen_now):
    guild = FakeGuild("snom")
    guild.members[0].timed_out_until = None

    assert run_command(marnie, "muted", FakeCtx(guild)) == "nobody is muted right now"
