'''Very long messages must still get a reply that fits in a Discord message.'''

import asyncio
from types import SimpleNamespace

import pytest

from src.utils.text import shorten, split_message
from .fakes import FakeCtx, FakeTyping

LONG = "zq" * 990


def test_shorten_leaves_normal_text_alone():
    assert shorten("a" * 100) == "a" * 100
    assert shorten("a" * 101) == "a" * 100 + "..."


@pytest.mark.parametrize("name", ["dt", "dex", "weak", "sprite", "shiny", "art", "learn", "ds", "ms", "compare", "id", "pfp", "wc", "mutecount", "pick"])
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

    assert "".join(ctx.sent).replace("i'm goin' with", "").strip() == LONG


def test_split_message_fits_discord():
    text = ("word " * 300 + "\n\n") * 3
    pieces = split_message(text, limit=2000)

    assert len(pieces) > 1
    assert all(len(piece) <= 2000 for piece in pieces)
    assert " ".join(pieces).split() == text.split()


def test_a_split_code_block_is_closed_and_opened_again():
    code = "".join(f"if x == {number}:\n    print(x)\n" for number in range(200))
    pieces = split_message(f"look:\n```py\n{code}```\nneat, right?")

    assert len(pieces) > 1
    assert all(len(piece) <= 2000 and piece.count("```") == 2 for piece in pieces)
    assert all(piece.startswith("```py\n") for piece in pieces[1:])

    # Nothing is lost, not even the spaces at the start of a line.
    joined = "\n".join(pieces).replace("\n```\n```py\n", "\n")
    assert joined == f"look:\n```py\n{code}```\nneat, right?"


def test_a_code_block_that_ends_at_the_split_leaves_no_empty_block():
    code = "```\n" + "x" * 1990
    pieces = split_message(f"{code}\n```\n" + "bye " * 10)

    assert pieces == [f"{code}\n```", ("bye " * 10).strip()]


def test_short_message_is_not_split():
    assert split_message("hi <3") == ["hi <3"]
