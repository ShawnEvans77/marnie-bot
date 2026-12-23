import asyncio

import anthropic
import pytest
import requests

from src.bot.marnie import Marnie


@pytest.fixture(autouse=True)
def no_real_keys(monkeypatch):
    '''Keeps .env out of every test, so no test can log in to Discord or spend money on the Claude API.'''

    def refuse(*args, **kwargs):
        raise AssertionError("tests must use a fake Claude client")

    monkeypatch.setattr("src.bot.marnie.load_dotenv", lambda: None)
    monkeypatch.setattr("repl.terminal_bot.load_dotenv", lambda: None)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("DISCORD_ENV", raising=False)
    monkeypatch.setattr(anthropic, "AsyncAnthropic", refuse)


@pytest.fixture(autouse=True)
def no_surprise_requests(request, monkeypatch):
    '''Only tests marked with @pytest.mark.network may reach PokeAPI, so the rest pass without internet.'''

    def refuse(*args, **kwargs):
        raise AssertionError("mark this test with @pytest.mark.network, or fake the request")

    if request.node.get_closest_marker("network") is None:
        monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", refuse)


@pytest.fixture
def marnie():
    '''A Marnie with all of its cogs loaded.'''

    bot = Marnie()
    asyncio.run(bot.load_cogs())
    return bot
