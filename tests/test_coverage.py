'''Tests for !coverage. They read the Showdown data in assets/json, so they need no internet.

The expected answers came from running /coverage in Showdown's own code on 2026-12-29 (commit 3d04c82).'''

import asyncio
from io import BytesIO
from types import SimpleNamespace

import discord
import pytest
from PIL import Image

from scripts import build_learnsets
from src.utils import coverage as c, dexsearch
from src.utils.dexsearch import SearchError
from .fakes import FakeCtx


def answer(query: str) -> str:
    return c.build_text(c.coverage(query))


@pytest.mark.parametrize("query, title, super_effective, neutral, resists, immunities", [
    ("ice, ground", "Ice + Ground", "Dragon, Electric, Fire, Flying, Grass, Ground, Poison, Rock, Steel",
     "Bug, Dark, Fairy, Fighting, Ghost, Ice, Normal, Psychic, Stellar, Water", "None", "None"),
    ("freeze-dry, flying press", "Freeze-Dry + Flying Press", "Dark, Dragon, Fighting, Flying, Grass, Ground, Ice, Normal, Water",
     "Bug, Electric, Fairy, Fire, Ghost, Poison, Psychic, Rock, Steel, Stellar", "None", "None"),
    ("hp fire", "Hidden Power Fire", "Bug, Grass, Ice, Steel",
     "Dark, Electric, Fairy, Fighting, Flying, Ghost, Ground, Normal, Poison, Psychic, Stellar", "Dragon, Fire, Rock, Water", "None"),
    ("nihil light", "Nihil Light", "Dragon",
     "Bug, Dark, Electric, Fairy, Fighting, Fire, Flying, Ghost, Grass, Ground, Ice, Normal, Poison, Psychic, Rock, Stellar, Water", "Steel", "None"),
    # Older gens list types in their own order.
    ("gen4, ice", "Ice", "Grass, Dragon, Flying, Ground",
     "Electric, Dark, Bug, Fighting, Ghost, Normal, Poison, Psychic, Rock", "Steel, Fire, Ice, Water", "None"),
    ("ice, gen 1", "Ice", "Grass, Dragon, Flying, Ground",
     "Bug, Fire, Ghost, Poison, Psychic, Electric, Fighting, Normal, Rock", "Ice, Water", "None"),
])
def test_answers_match_showdown(query, title, super_effective, neutral, resists, immunities):
    assert answer(query) == (f"Coverage for {title}:\n**Super Effective**: {super_effective}\n**Neutral**: {neutral}\n"
                             f"**Resists**: {resists}\n**Immunities**: {immunities}")


def test_immunities_are_listed():
    assert answer("electric").endswith("**Immunities**: Ground")


def test_struggle_hits_everything_for_normal_damage():
    assert set(c.coverage("struggle").best.values()) == {1}


def test_moves_can_be_split_like_on_showdown():
    assert answer("ice beam/earthquake") == answer("ice beam + earthquake") == answer("Ice Beam,EARTHQUAKE")


def test_status_moves_are_ignored():
    assert answer("toxic, ice") == answer("ice")


@pytest.mark.parametrize("query, expected", [
    ("asdf", "Type or move 'asdf' not found."),
    ("ice, gen9, ground", "Type or move 'gen9' not found."),
    ("gen1, u-turn", "Move 'uturn' is not available in Gen 1."),
    ("toxic", "No moves using a type table for determining damage were specified."),
    ("all", "No moves using a type table for determining damage were specified."),
    ("fire, water, grass, ice, rock", "Specify a maximum of 4 moves or types."),
])
def test_errors_match_showdown(query, expected):
    with pytest.raises(SearchError) as caught:
        c.coverage(query)
    assert str(caught.value) == expected


def test_a_very_long_name_still_fits_in_a_message():
    with pytest.raises(SearchError) as caught:
        c.coverage("a" * 1990)
    assert len(str(caught.value)) < 200


def test_every_move_has_data_in_every_gen():
    for gen in range(1, 10):
        for move in dexsearch.data().moves.values():
            if move["gen"] <= gen: c.find_source(gen, move["id"])


def test_the_table_has_every_pair_of_types():
    result = c.coverage("electric, all")
    names, cells = list(result.best), c.table(result)

    def cell(first, second):
        return cells[names.index(first)][names.index(second)]

    assert result.show_table and len(cells) == 19
    assert cell("Water", "Flying") == cell("Flying", "Water") == 4
    assert cell("Water", "Ground") == 0
    assert cell("Grass", "Dragon") == 0.25
    assert cell("Water", "Water") == 2


def test_the_table_explains_thousand_arrows():
    assert c.THOUSAND_ARROWS_NOTE in c.table_text(c.coverage("thousand arrows, all"))
    assert c.table_text(c.coverage("ice, all")) == "Coverage for Ice:"


def test_older_gens_are_built_like_showdown_loads_them():
    parent = {"a": {"x": 1, "y": 1}, "b": {"x": 1}, "c": {"x": 1}}
    built = build_learnsets.inherit(parent, {"b": {"inherit": True, "y": 2}, "a": {"x": 3}, "c": None})

    assert built == {"b": {"x": 1, "y": 2}, "a": {"x": 3}}
    assert list(built) == ["b", "a"]


# The command

def run(marnie, query, ctx):
    asyncio.run(marnie.bot.get_command("coverage")(ctx, query=query))
    return ctx


class Author:
    def __init__(self, closed: bool = False):
        self.closed = closed
        self.calls = []

    async def send(self, content=None, **options):
        if self.closed: raise discord.Forbidden(SimpleNamespace(status=403, reason="Forbidden"), "closed")
        self.calls.append((content, options))


def test_command_answers_errors_and_asks_for_moves(marnie):
    assert run(marnie, "ice, ground", FakeCtx()).sent == [answer("ice, ground")]
    assert run(marnie, "asdf", FakeCtx()).sent == ["Type or move 'asdf' not found."]
    assert "!coverage ice beam, earthquake" in run(marnie, None, FakeCtx()).sent[0]
    assert marnie.bot.get_command("cover") is marnie.bot.get_command("coverage")


def test_the_table_goes_to_dms_from_a_server(marnie):
    author = Author()
    ctx = run(marnie, "ice, all", FakeCtx(guild=object(), author=author))

    assert ctx.sent == ["check your dms, i've sent you the table."]
    [(text, options)] = author.calls
    assert text == "Coverage for Ice:"

    picture = Image.open(BytesIO(options["file"].fp.read()))
    assert picture.size == (c.CELL[0] * 20, c.CELL[1] * 20)
    # Grass and Ground together take 4x from Ice.
    names = list(c.coverage("ice").best)
    corner = ((names.index("Ground") + 1) * c.CELL[0] + 3, (names.index("Grass") + 1) * c.CELL[1] + 3)
    assert "#%02X%02X%02X" % picture.getpixel(corner) == c.SUPER_COLORS[0]


def test_closed_dms_and_dms(marnie):
    assert "open your dms" in run(marnie, "ice, all", FakeCtx(guild=object(), author=Author(closed=True))).sent[0]

    [(text, options)] = run(marnie, "ice, all", FakeCtx()).calls
    assert text == "Coverage for Ice:" and options["file"].filename == "coverage.png"
