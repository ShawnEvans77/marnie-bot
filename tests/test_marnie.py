'''Marnie's own setup: who she can ping, what she logs, and that tests can't reach real accounts.'''

import asyncio
import logging
import os
import signal
from types import SimpleNamespace

import anthropic
import discord
import pytest

from src.bot import marnie as marnie_module
from src.bot.cogs.moderation import Moderation


def test_repeated_text_cannot_ping_everyone_or_roles(marnie):
    allowed = marnie.bot.allowed_mentions

    assert allowed.everyone is False
    assert allowed.roles is False
    assert "users" in allowed.to_dict()["parse"]  # The !wtp winner still gets pinged.


def test_tests_cannot_reach_real_accounts(marnie):
    assert marnie.token is None
    assert os.getenv("ANTHROPIC_API_KEY") is None
    with pytest.raises(AssertionError):
        anthropic.AsyncAnthropic()


def test_commands_are_logged_without_what_was_typed(marnie, caplog):
    ctx = SimpleNamespace(command="ask", author="ash", channel="general", guild="Pallet Town",
                          message=SimpleNamespace(content="!ask my secret"))

    with caplog.at_level(logging.INFO, logger="src"):
        asyncio.run(marnie.bot.get_cog("Activity").on_command(ctx))

    assert caplog.messages == ["!ask used by ash in #general (Pallet Town)"]


class FakeMember:
    display_name = "Ash"
    mention = "<@1>"
    guild = "Pallet Town"

    def __init__(self, seconds: int):
        self.timed_out_until = discord.utils.utcnow() + discord.utils.datetime.timedelta(seconds=seconds)

    def __str__(self):
        return "ash"


def test_mutes_are_logged_even_with_nowhere_to_announce_them(caplog):
    cog = Moderation(bot=None)
    cog.mute_announcement_channel = lambda guild, member: None

    with caplog.at_level(logging.INFO, logger="src"):
        asyncio.run(cog.announce_mute_start(FakeMember(300.5)))
        asyncio.run(cog.announce_mute_cease(FakeMember(0)))

    assert caplog.messages == ["ash was muted for 5 minutes in Pallet Town", "ash is no longer muted in Pallet Town"]


def test_logs_show_her_activity_but_only_problems_from_libraries():
    root, src = logging.getLogger(), logging.getLogger("src")
    before = root.level, src.level, root.handlers[:]

    try:
        marnie_module.set_up_logs()
        assert logging.getLogger("src.bot.cogs.activity").isEnabledFor(logging.INFO)
        assert not logging.getLogger("discord.gateway").isEnabledFor(logging.INFO)
        assert logging.getLogger("discord.gateway").isEnabledFor(logging.WARNING)
    finally:
        root.setLevel(before[0])
        src.setLevel(before[1])
        root.handlers[:] = before[2]


class FakeServer:
    '''The web server's thread. It ends after a few waits, so a test doesn't go on forever.'''

    def __init__(self):
        self.waits = 0

    def is_alive(self):
        return self.waits < 3

    def join(self, seconds):
        self.waits += 1


@pytest.fixture
def startable(marnie, monkeypatch):
    '''A Marnie whose start() reaches neither Discord nor a port. Returns her with her web server.'''

    server = FakeServer()
    monkeypatch.setattr(marnie_module.web_server, "keep_alive", lambda bot: server)
    monkeypatch.setattr(marnie_module, "set_up_logs", lambda: None)
    marnie.token = "fake"
    before = signal.getsignal(signal.SIGTERM)
    yield marnie, server
    signal.signal(signal.SIGTERM, before)


@pytest.mark.parametrize("stop", [signal.SIGTERM, signal.SIGINT])
def test_being_told_to_stop_logs_her_out_and_ends_the_program(startable, monkeypatch, stop):
    marnie, server = startable

    async def start(token, reconnect):
        signal.raise_signal(stop)
        await asyncio.sleep(30)

    monkeypatch.setattr(marnie.bot, "start", start)
    marnie.start()

    assert marnie.bot.is_closed()
    assert server.waits == 0


def test_the_web_server_outlives_a_failed_login(startable, monkeypatch, caplog):
    marnie, server = startable

    async def start(token, reconnect):
        raise discord.LoginFailure("bad token")

    monkeypatch.setattr(marnie.bot, "start", start)
    marnie.start()

    assert server.waits == 3
    assert "bad token" in caplog.text
