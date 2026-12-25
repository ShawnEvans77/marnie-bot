'''Very long messages must still get a reply that fits in a Discord message.'''

import asyncio
from types import SimpleNamespace

import pytest

from src.utils.text import shorten
from .fakes import FakeCtx, FakeTyping

LONG = "zq" * 990


def test_shorten_leaves_normal_text_alone():
    assert shorten("a" * 100) == "a" * 100
    assert shorten("a" * 101) == "a" * 100 + "..."


@pytest.mark.parametrize("name", ["dt", "dex", "weak", "sprite", "shiny", "art", "learn", "ds", "ms", "compare", "id", "wc", "mutecount", "pick"])
def test_every_command_answers_a_very_long_message(marnie, name):
    ctx = FakeCtx(guild=SimpleNamespace(id=1, members=[]))
    ctx.typing = FakeTyping

    asyncio.run(marnie.bot.get_command(name)(ctx, query=LONG))

    assert ctx.sent
    assert all(0 < len(text) <= 2000 for text in ctx.sent)


def test_unknown_words_are_repeated_in_short(marnie):
    ctx = FakeCtx()

    asyncio.run(marnie.bot.get_command("dt")(ctx, query=LONG))

    assert ctx.sent == [f"i don't know what \"{'zq' * 50}...\" is... check your spelling?"]


def test_pick_never_cuts_the_option_it_picked(marnie):
    ctx = FakeCtx()

    asyncio.run(marnie.bot.get_command("pick")(ctx, query=LONG))

    assert "".join(ctx.sent).replace("i randomly selected:", "").strip() == LONG
