'''Tests for !compare: reading the two names, the stat table, the picture, and the command.'''

import asyncio
from io import BytesIO

import aiohttp
import pytest
from PIL import Image

from src.bot import compare_embed
from src.constants.output import dex as d
from src.utils import compare, lookups
from src.utils.dex import DexEntry
from src.utils.fetcher import Fetcher
from .fakes import FakeCtx, FakeResponse
from .test_dex import fields, fits_discord_limits

RED, BLUE = 0xff0000, 0x0000ff


def pokemon(stats, types, abilities=(("sand-veil", False),)) -> dict:
    return {
        "types": [{"type": {"name": name}} for name in types], "height": 19, "weight": 950,
        "stats": [{"base_stat": value, "stat": {"name": name}} for name, value in zip(d.stat_keys, stats)],
        "abilities": [{"ability": {"name": name}, "is_hidden": hidden} for name, hidden in abilities],
        "sprites": {"front_default": "https://example.test/sprite.png"},
    }


GARCHOMP = pokemon((108, 130, 95, 80, 85, 102), ("dragon", "ground"), (("sand-veil", False), ("rough-skin", True)))
DRAGONITE = pokemon((91, 134, 95, 100, 100, 80), ("dragon", "flying"), (("inner-focus", False), ("multiscale", True)))


def entry(name: str, data: dict) -> DexEntry:
    return DexEntry(kind="pokemon", name=name, data=data)


def png(size=(50, 100), color=(0, 255, 0, 255)) -> bytes:
    output = BytesIO()
    Image.new("RGBA", size, color).save(output, format="PNG")
    return output.getvalue()


@pytest.mark.parametrize("query, expected", [
    ("garchomp, dragonite", ["garchomp", "dragonite"]),
    ("garchomp,dragonite,", ["garchomp", "dragonite"]),
    ("garchomp / dragonite", ["garchomp", "dragonite"]),
    ("garchomp VS. dragonite", ["garchomp", "dragonite"]),
    ("garchomp and dragonite", ["garchomp", "dragonite"]),
    ("garchomp dragonite", ["garchomp", "dragonite"]),
    ("iron valiant mr mime", ["iron valiant", "mr mime"]),
    ("mega charizard x snom", ["mega charizard x", "snom"]),
    ("iron valiant", ["iron valiant"]),
    ("mega charizard x", ["mega charizard x"]),
    ("garchomp", ["garchomp"]),
    ("a, b, c", ["a", "b", "c"]),
    (",", []),
])
def test_split_names(query, expected):
    assert compare.split_names(query) == expected


def test_stat_table():
    assert compare.stat_table(GARCHOMP, DRAGONITE) == "\n".join((
        "108 ░█████ < HP    ████░░  91",
        "130 ██████   ATK > ██████ 134",
        " 95 ░░████   DEF   ████░░  95",
        " 80 ░░████   SPA > ████░░ 100",
        " 85 ░░████   SPD > ████░░ 100",
        "102 ░█████ < SPE   ████░░  80",
        "       600   BST   600",
    ))


def test_stat_table_lines_up_at_the_extremes():
    lines = compare.stat_table(pokemon((1, 5, 255, 0, 1, 20), ()), pokemon((255, 5, 5, 0, 255, 180), ())).split("\n")

    assert {len(line) for line in lines[:-1]} == {29}
    assert compare.stat_table(pokemon((0,) * 6, ()), pokemon((0,) * 6, ()))


def test_missing_stats_are_left_out():
    embed = compare_embed.build_embed(entry("snom", {}), entry("garchomp", GARCHOMP))

    assert "base stats" not in fields(embed) and embed.description is None
    assert fits_discord_limits(embed)


def test_embed():
    embed = compare_embed.build_embed(entry("garchomp", GARCHOMP), entry("dragonite", DRAGONITE), picture=True)

    assert embed.title == "Garchomp vs Dragonite"
    assert embed.description == "**Garchomp** is faster by 22 base speed!"
    assert list(fields(embed)) == ["Garchomp • #445", "Dragonite • #149", "base stats", "Garchomp is weak to", "Dragonite is weak to"]
    assert fields(embed)["Garchomp • #445"] == "**Dragon / Ground**\nSand Veil\nRough Skin *(hidden)*\n1.9 m / 95.0 kg"
    assert fields(embed)["Garchomp is weak to"] == "**Ice (4x)**, Dragon, Fairy\n*immune to Electric*"
    assert embed.image.url == "attachment://compare.png"
    assert fits_discord_limits(embed)


def test_speed_ties():
    assert "speed tie" in compare.speed_line("A", "B", GARCHOMP, GARCHOMP)
    assert compare.speed_line("A", "B", DRAGONITE, GARCHOMP).startswith("**B** is faster")


def test_matching_first_types_use_the_second_type():
    assert compare_embed.colors(entry("a", GARCHOMP), entry("b", DRAGONITE)) == (d.type_colors["dragon"], d.type_colors["flying"])


def test_picture():
    image = Image.open(BytesIO(compare.draw(png(), png((3, 2)), (RED, BLUE))))

    assert image.size == compare.PICTURE_SIZE
    assert image.getpixel((2, 2)) == (255, 0, 0) and image.getpixel((797, 397)) == (0, 0, 255)
    assert image.getpixel((200, 200)) == image.getpixel((600, 200)) == (0, 255, 0)
    assert image.getpixel((400, 200)) == (255, 255, 255)


# The command

@pytest.fixture
def web(marnie, monkeypatch):
    '''Fakes PokeAPI and picture downloads. Set "error" to make the downloads fail.'''

    state = {"error": None}

    async def download(url):
        if state["error"]: raise state["error"]
        return png()

    monkeypatch.setattr(Fetcher, "get", lambda url: FakeResponse(GARCHOMP if url.endswith("/garchomp") else DRAGONITE))
    monkeypatch.setattr(marnie.bot.get_cog("Pokedex"), "download", download)
    return state


def run(marnie, query=None, **options) -> FakeCtx:
    ctx = FakeCtx(**options)
    command = marnie.bot.get_command("compare")
    asyncio.run(command(ctx, query=query) if query is not None else command(ctx))
    return ctx


def test_the_command_sends_one_embed_with_a_picture(marnie, web):
    ctx = run(marnie, "chomp, dnite")
    (content, options), = ctx.calls

    assert content is None
    assert options["embed"].title == "Garchomp vs Dragonite"
    assert options["file"].filename == "compare.png"


def test_typos_are_noted(marnie, web):
    assert run(marnie, "garchommp, dragonite").sent == ['ummmm... "garchommp"? perhaps you meant garchomp?']


@pytest.mark.parametrize("error", [aiohttp.ClientError(), asyncio.TimeoutError(), OSError("bad picture")])
def test_no_picture_still_sends_the_embed(marnie, web, error):
    web["error"] = error
    _, options = run(marnie, "garchomp, dragonite").calls[0]

    assert "file" not in options and options["embed"].image.url is None


def test_without_permission_to_attach_files(marnie, web):
    _, options = run(marnie, "garchomp, dragonite", attach_files=False).calls[0]

    assert "file" not in options and options["embed"].image.url is None


def test_without_permission_to_embed(marnie, web):
    ctx = run(marnie, "garchomp, dragonite", embed_links=False)

    assert ctx.sent[0].startswith("**Garchomp vs Dragonite**") and "BST" in ctx.sent[0]


@pytest.mark.parametrize("query, expected", [
    (None, "!compare garchomp, dragonite"), ("garchomp", "only **one**"), ("snom, pikachu, ditto", "**3**"), (",", "**0**"),
    ("garchomp, chomp", "both times, silly"), ("garchomp, qqqqqqq", "i don't think qqqqqqq is a pokemon"),
    ("xxxxxxx, qqqqqqq", "i don't think xxxxxxx is a pokemon... check your spelling?\ni don't think qqqqqqq"),
])
def test_mistakes_are_explained(marnie, query, expected):
    assert expected in run(marnie, query).sent[0]


@pytest.mark.network
def test_real_pokemon():
    first, second = lookups.fetcher.compare("garchomp", "mega charizard x")

    assert (first.name, second.name) == ("garchomp", "charizard-mega-x")
    assert compare.stat_table(first.data, second.data).endswith("BST > 634")
