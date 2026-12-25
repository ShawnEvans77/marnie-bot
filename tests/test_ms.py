'''Tests for !ms. They read the Showdown data in assets/json, so they need no internet.

The expected results were checked against /ms on play.pokemonshowdown.com on 2026-12-24. If
scripts/build_learnsets.py pulls newer Showdown data, the counts here may need updating.'''

import asyncio
from types import SimpleNamespace

import pytest

from scripts import build_learnsets
from src.bot import ds_embed, ms_embed
from src.constants.output import dex as d
from src.utils import learn, movesearch as ms
from src.utils.dexsearch import SearchError
from .fakes import FakeCtx


def names(query: str) -> list[str]:
    return [move["name"] for move in ms.movesearch(query).moves]


def error(query: str) -> str:
    with pytest.raises(SearchError) as caught:
        ms.movesearch(query)
    return str(caught.value)


@pytest.mark.parametrize("query, count", [
    ("fire", 36), ("water type", 38), ("!fire, special, bp >= 120", 29), ("!cool, !tough, !cute, !clever, fire", 18),
    ("sound", 30), ("!contact, physical", 61), ("crit, natdex", 31), ("sheer force, ice", 13), ("!secondary, fire", 16),
    ("zmove", 0), ("zmove, natdex", 35), ("reflectable", 70), ("protect, dark", 37), ("!protect", 34), ("!gen 1, !gen 2, normal, physical", 15),
    ("recovery", 32), ("!recovery, grass", 42), ("recoil", 12), ("zrecovery, natdex", 12), ("pivot", 7), ("bp < 40", 279),
    ("40 <= bp, bp < 50", 34), ("acc >= 100, status", 44), ("priority", 31), ("priority -", 11), ("boosts attack", 21),
    ("!boosts atk, dark", 4), ("lowers spe", 19), ("!lowers spa, dragon", 3), ("zboosts atk", 17), ("burn", 23), ("sleep", 7),
    ("flinch", 25), ("trap", 13), ("trapped", 5), ("targets all adjacent pokemon", 15), ("targets user's side", 10),
    ("fire | water, physical", 27), ("sound | punch | bite", 56), ("recovery | pivot", 39), ("garchomp", 64), ("smeargle, sound", 30),
    ("raichu-alola, status", 28), ("pikachu-original, status", 25),
])
def test_counts_match_showdown(query, count):
    assert len(names(query)) == count


@pytest.mark.parametrize("query, expected", [
    ("fire, bp > 100", ["Armor Cannon", "Blast Burn", "Blue Flare", "Eruption", "Fire Blast", "Flare Blitz", "Overheat", "Pyro Ball", "Raging Fury"]),
    ("bite", ["Bite", "Crunch", "Fire Fang", "Ice Fang", "Jaw Lock", "Poison Fang", "Psychic Fangs", "Thunder Fang"]),
    ("priority = -6", ["Circle Throw", "Dragon Tail", "Roar", "Teleport", "Whirlwind"]),
    ("acc > 100, special", ["Aura Sphere", "Clear Smog", "Disarming Voice", "Hyperspace Hole", "Magical Leaf", "Shock Wave", "Swift", "Tachyon Cutter"]),
    ("toxic", ["Malignant Chain", "Poison Fang", "Toxic"]),
])
def test_lists_match_showdown(query, expected):
    assert names(query) == expected


def test_sorting_matches_showdown():
    found = ms.movesearch("electric, bp desc")

    assert [move["name"] for move in found.moves][:5] == ["Bolt Strike", "Electro Shot", "Double Shock", "Volt Tackle", "Zap Cannon"]
    # Moves that never miss sort lowest, like Showdown turning "true" into 1.
    assert names("ice, accuracy asc")[:6] == ["Aurora Veil", "Chilly Reception", "Haze", "Mist", "Snowscape", "Sheer Cold"]


def test_pokemon_names_can_be_nicknames_and_can_be_excluded():
    assert names("chomp") == names("garchomp")
    assert set(names("pikachu, !raichu")) == set(names("pikachu")) - set(names("raichu"))


def test_a_missing_comma_is_not_ignored():
    assert error("frosmoth special") == "'frosmoth special' could not be found in any of the search categories."
    assert names("giratina-altered") == names("giratina") == names("giratina origin")
    assert names("galarian zapdos") == names("zapdos-galar")


def test_a_pokemon_that_left_the_games_needs_natdex():
    assert names("weedle") == []
    assert "Poison Sting" in names("weedle, natdex")


def test_no_search_word_is_read_as_a_pokemon():
    words = [*ms.STATUS_ALIASES, *ms.STATUSES, *ms.VOLATILE_STATUSES, "trap", "trapping", "priority", "priority +", "priority -",
             *(f"{word} {stat}" for word in ("boosts", "lowers", "zboosts") for stat in (*ms.STATS, *ms.STAT_ALIASES))]

    assert [word for word in words if learn.exact_species(word)] == []


def test_every_flag_finds_something():
    assert [flag for flag in ms.FLAGS if not names(f"{flag}, natdex")] == []


@pytest.mark.parametrize("query, expected", [
    ("fire | !fire", "A search cannot both exclude and include a type."),
    ("a|b|c|d", "No more than 3 alternatives for each parameter may be used."),
    ("snom | pikachu", "A Pokémon learnset cannot have alternative parameters."),
    ("snom, snom", "A search should not include a Pokémon twice."),
    ("snom, !snom", "A search cannot both exclude and include the same Pokémon."),
    ("boosts asdf", "'asdf' is not a recognized stat."),
    ("targets asdf", "'asdf' isn't a valid move target."),
    ("foo > 5", "'foo > 5' did not contain a valid property."),
    ("bp > foo", "No value given to compare with 'bp > foo'."),
    ("!bp > 5", "You cannot use the negation symbol '!' in stat ranges."),
    ("priority x", "Priority type 'x' not recognized."),
    ("asdf", "'asdf' could not be found in any of the search categories."),
])
def test_errors_match_showdown(query, expected):
    assert error(query) == expected


@pytest.mark.parametrize("query, expected", [
    ("gmax", "can't search for"), ("mod=gen4, fire", "can't search for"), ("maxgen 4", "can't search for"), ("50 < bp < 100", "split it up"),
    ("!priority", "priority = 0"), ("all", "every single move"), ("natdex", "every single move"), (" , ", "what do you want"), ("fire, " * 60, "way too long"),
])
def test_marnies_own_errors(query, expected):
    assert expected in error(query)


# Embeds

def embeds(query: str, full: bool = False, in_dm: bool = False):
    return ms_embed.build_embeds(query, ms.movesearch(query), full=full, in_dm=in_dm)


def test_a_few_moves_get_a_line_each():
    embed = embeds("fire, bp > 100")[0]

    assert embed.title == "!ms fire, bp > 100 (9 results)"
    assert embed.description.split("\n")[4] == "**Fire Blast** • Fire special • 110 power • 85% accurate • 5 pp"
    assert embed.color.value == d.type_colors["fire"]


def test_move_lines_handle_moves_without_numbers():
    lines = {name: ms_embed.numbers(move) for move in ms.moves().values() for name in [move["name"]]}

    assert lines["Swords Dance"] == "Normal status • 20 pp"
    assert lines["Swift"] == "Normal special • 60 power • never misses • 20 pp"
    assert lines["Low Kick"] == "Fighting physical • power varies • 100% accurate • 20 pp"
    assert lines["Roar"] == "Normal status • 20 pp • -6 priority"
    assert lines["Extreme Speed"].endswith("+2 priority")


def test_medium_and_long_lists():
    assert ", ".join(names("recoil, natdex")) == embeds("recoil, natdex")[0].description

    description = embeds("sound | punch | bite")[0].description
    assert description.count("**") == 20 and "and 46 more." in description and "dm you" in description
    assert "dm you" not in embeds("sound | punch | bite", in_dm=True)[0].description


def test_sorted_lists_show_what_they_are_sorted_by():
    assert embeds("dance, bp desc")[0].description.startswith("Petal Dance (120), Revelation Dance (90), Aqua Step (80)")


def test_whose_moves_is_shown():
    assert embeds("chomp, dragon")[0].description.startswith("*moves Garchomp can learn*\n\n")
    assert embeds("snom, !pikachu")[0].description.startswith("*moves Snom can learn and Pikachu can't learn*\n\n")


def test_no_results_suggest_natdex():
    assert "natdex" in embeds("zmove")[0].description
    assert embeds("natdex, fire, ohko")[0].description == ms_embed.NO_RESULTS


@pytest.mark.parametrize("query", ["natdex, !fire", "smeargle", "bp desc", "natdex, bp desc", "smeargle, natdex, bp asc"])
def test_everything_fits_in_discord(query):
    result = ms.movesearch(query)
    sent = embeds(query, full=True)
    shown = ", ".join(embed.description.split("*\n\n")[-1].rstrip(",") for embed in sent)

    assert shown == ", ".join(ms_embed.names(result))
    assert all(len(embed.description) <= 4096 and len(embed) <= 6000 for embed in sent)
    assert len(ms_embed.build_text(query, result, in_dm=False)) <= 2000


def test_plain_text():
    assert ms_embed.build_text("bite", ms.movesearch("bite"), False).startswith("**!ms bite (8 results)**\nBite, Crunch,")


# The command

class FakeAuthor:
    def __init__(self):
        self.sent = []

    async def send(self, content=None, **kwargs):
        self.sent.append(kwargs["embed"])


def run(marnie, query=None, **options) -> FakeCtx:
    ctx = FakeCtx(SimpleNamespace(), FakeAuthor(), **options)
    command = marnie.bot.get_command("ms")
    asyncio.run(command(ctx, query=query) if query is not None else command(ctx))
    return ctx


def test_the_command(marnie):
    assert run(marnie, "bite").calls[0][1]["embed"].title == "!ms bite (8 results)"
    assert "``!ms fire, bp > 100``" in run(marnie).sent[0]
    assert run(marnie, "bite", embed_links=False).sent[0].startswith("**!ms bite (8 results)**")


def test_all_goes_to_dms(marnie):
    ctx = run(marnie, "fire, all")

    assert ctx.sent == ["ok cutie i dmed your query! <3"]
    assert ctx.author.sent[0].description.count(", ") == 35


def test_mistakes_never_ping(marnie):
    content, options = run(marnie, "@everyone").calls[0]

    assert "could not be found" in content and options["allowed_mentions"].everyone is False


# The data build

def test_an_empty_secondary_still_counts():
    move = {"name": "X", "num": 1, "type": "Fire", "category": "Special", "target": "normal", "basePower": 1, "accuracy": True, "pp": 5, "secondary": {}}
    built = build_learnsets.build_movesearch({"x": move, "y": {**move, "secondary": None}}, "")

    assert built["x"]["flags"] == ["secondary"] and built["y"]["flags"] == []


def test_trapping_code_is_found():
    text = '''\tblock: {
\t\tonHit(target, source, move) {
\t\t\treturn target.addVolatile('trapped', source, move, 'trapper');
\t\t},
\t},
\tnoretreat: {
\t\tcondition: {
\t\t\tonStart(pokemon) {
\t\t\t\tif (!pokemon.addVolatile('trapped')) return false;
\t\t\t},
\t\t},
\t},
\tanchorshot: {
\t\tsecondary: {
\t\t\tonHit(target, source, move) {
\t\t\t\ttarget.addVolatile('trapped', source, move, 'trapper');
'''
    assert build_learnsets.trapping_moves(text) == {"block", "anchorshot"}
