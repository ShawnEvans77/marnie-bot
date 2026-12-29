'''Tests for !ds. They read the Showdown data in assets/json, so they need no internet.

The expected results were checked against /ds on play.pokemonshowdown.com on 2026-11-25. If
scripts/build_learnsets.py pulls newer Showdown data, the counts here may need updating.'''

import asyncio
from types import SimpleNamespace

import discord
import pytest

from scripts import build_learnsets
from src.bot import ds_embed
from src.utils import dexsearch as ds
from src.utils.dexsearch import Result, SearchError
from .fakes import FakeCtx


def names(query: str) -> list[str]:
    return ds.dexsearch(query).names


def error(query: str) -> str:
    with pytest.raises(SearchError) as caught:
        ds.dexsearch(query)
    return str(caught.value)


# The searches from Showdown screenshots: how many results, and the first ten shown.
@pytest.mark.parametrize("query, count, first", [
    ("fire", 76, ["Arcanine", "Arcanine-Hisui", "Arceus-Fire", "Armarouge", "Blaziken", "Braixen", "Camerupt", "Carkol", "Ceruledge", "Chandelure"]),
    ("water,bst>50", 115, ["Alomomola", "Araquanid", "Arceus-Water", "Arrokuda", "Azumarill", "Barboach", "Barraskewda", "Basculegion", "Basculin", "Blastoise"]),
    ("blue", 146, ["Alcremie-Mint-Cream", "Altaria", "Arctibax", "Articuno", "Avalugg", "Avalugg-Hisui", "Azelf", "Azumarill", "Azurill", "Bagon"]),
    ("ground", 64, ["Arceus-Ground", "Barboach", "Camerupt", "Clodsire", "Diglett", "Diglett-Alola", "Donphan", "Drilbur", "Dugtrio", "Dugtrio-Alola"]),
])
def test_matches_showdowns_screenshots(query, count, first):
    found = names(query)

    assert len(found) == count
    assert found[:10] == first


def test_a_short_list_matches_showdown_exactly():
    assert names("atk=50") == [
        "Azumarill", "Carbink", "Charcadet", "Chimecho", "Cryogonal", "Drifloon", "Electrode", "Electrode-Hisui",
        "Fletchling", "Goomy", "Haunter", "Litleo", "Lombre", "Magcargo", "Minccino", "Noctowl", "Oddish", "Pawmi",
        "Pelipper", "Plusle", "Poliwag", "Rabsca", "Regice", "Rellor", "Rotom", "Snorunt", "Swinub", "Tandemaus", "Tatsugiri",
    ]


@pytest.mark.parametrize("query, count", [
    ("priority", 380), ("pivot", 290), ("recovery", 285), ("zrecovery", 398),
    ("!recovery, ou", 21), ("pivot, uu", 18),
    ("weak flying press", 228), ("resists flying press", 268), ("weak freeze dry", 344),
    ("weak thousand arrows", 250), ("resists ground", 189), ("weak sheer cold", 0), ("resists seismic toss", 57),
    ("resists fire | resists water, steel", 6), ("intim", 39), ("intimidate | moxie", 46),
    ("undiscovered, !restricted", 106), ("tier < pu", 516), ("tier <= lc, water", 36), ("lc", 222),
    ("zubl|publ", 15), ("cap", 39), ("duber", 35), ("!duu, !dou, !duber, ou", 19), ("!red, !blue, ou", 28),
    ("weight<1", 30), ("atk>spa, spe>120", 13), ("bst > 650", 28), ("100<spe, ice", 9),
    ("psychic", 183), ("psychic type", 80), ("tera blast, ou", 36), ("eq, steel", 27), ("stellar", 0),
])
def test_counts_match_showdown(query, count):
    assert len(names(query)) == count


@pytest.mark.parametrize("query, expected", [
    ("recovery, ou", ["Alomomola", "Clefable", "Corviknight", "Deoxys-Speed", "Dragonite", "Gholdengo", "Hatterene", "Iron Moth",
                      "Moltres", "Ogerpon", "Ogerpon-Wellspring", "Pecharunt", "Primarina", "Slowking-Galar", "Zapdos"]),
    ("restricted", ["Calyrex", "Cosmoem", "Cosmog", "Dialga", "Eternatus", "Giratina", "Groudon", "Ho-Oh", "Koraidon", "Kyogre", "Kyurem",
                    "Lugia", "Lunala", "Mewtwo", "Miraidon", "Necrozma", "Palkia", "Rayquaza", "Reshiram", "Solgaleo", "Terapagos",
                    "Zacian", "Zamazenta", "Zekrom"]),
    ("volt tackle", ["Pichu", "Pikachu", "Raichu", "Raichu-Alola", "Smeargle"]),
    ("gen 5, ou", ["Alomomola", "Kyurem", "Landorus-Therian", "Tornadus-Therian"]),
    ("weight > 900", ["Cosmoem", "Eternatus", "Groudon", "Mudsdale"]),
    ("weak fire, weak water", ["Diglett-Alola", "Dugtrio-Alola", "Excadrill", "Iron Treads", "Mamoswine", "Piloswine", "Swinub"]),
    ("dnu, fire, flying", ["Charizard", "Moltres", "Oricorio", "Talonflame"]),
    ("!water, water3", ["Crabominable", "Crabrawler", "Klawf"]),
    ("hp=255", ["Blissey"]),
])
def test_lists_match_showdown(query, expected):
    assert names(query) == expected


def test_formes_are_left_out_when_their_base_species_is_there():
    found = names("ice")

    assert "Eiscue" in found and "Eiscue-Noice" not in found


def test_regional_formes_and_cosmetic_formes_still_show():
    assert "Arcanine-Hisui" in names("fire")
    assert "Alcremie-Mint-Cream" in names("blue")


def test_pivot_leaves_out_baton_pass():
    found = names("pivot")

    assert "Corviknight" in found  # U-turn
    assert "Clefable" in names("baton pass") and "Clefable" not in found


def test_moves_only_count_if_gen_9_can_teach_them():
    assert "Charizard" not in names("roost, fire")  # like !learn charizard, roost


def test_not_and_or_work():
    fire = set(names("fire"))
    not_fire_ou = names("!fire, ou")

    assert not fire & set(not_fire_ou)
    assert set(names("fire | water")) >= fire


def test_every_result_fits_a_stat_search():
    store = ds.data()
    by_name = {mon["name"]: mon for mon in store.pokemon.values()}

    for name in names("spe >= 120, atk > spa"):
        stats = by_name[name]["baseStats"]
        assert stats["spe"] >= 120 and stats["atk"] > stats["spa"]


def test_trailing_commas_and_spacing_are_fine():
    assert names("fire,") == names("  FIRE ") == names("fire type")


@pytest.mark.parametrize("query, expected", [
    ("fire, !fire", "A search cannot both include and exclude 'Fire'."),
    ("red, blue", "A Pokémon cannot have multiple colors."),
    ("a|b|c|d", "No more than 3 alternatives for each parameter may be used."),
    ("spe > 100, spe < 50", "The search 'spe < 50' creates an invalid range."),
    ("resists eq", "'Eq' is not a recognized type or move."),
    ("fire group", "'fire' is not a recognized egg group."),
    ("tier ou", "You must use an inequality operator '>' or '<' with performing tier inequality searches."),
    ("!spe>100", "You cannot use the negation symbol '!' in stat ranges."),
    ("spe>100, spe>=101", "The search already included 'spe>=101' or another inequality which makes it redundant."),
    ("g5, g6", "A Pokémon cannot have multiple gens."),
    ("fire, fire", "The search included 'Fire' more than once."),
    ("resists splash", "'Splash' is a status move and can't be used with 'resists'."),
    ("xyz", "'xyz' could not be found in any of the search categories."),
    ("atk > spa, spa > atk", "The search 'spa > atk' creates an invalid range."),
    ("all", "No search parameters other than all were found. Try ``!help`` for more information on this command."),
])
def test_errors_match_showdown(query, expected):
    assert error(query) == expected


@pytest.mark.parametrize("query", ["mega", "fire, gmax", "fe", "alola", "monotype", "natdex", "unreleased",
                                   "spe desc", "mod=gen8, fire", "rule=alphabetcup", "maxgen 4"])
def test_left_out_categories_say_so(query):
    assert "can't search for" in error(query)


def test_empty_and_huge_queries_get_a_friendly_answer():
    assert "what do you want me to search for" in error(" , ")
    assert "way too long" in error("fire, " * 60)


def test_all_is_noted():
    assert ds.dexsearch("fire, all") == Result(names("fire"), show_all=True)
    assert not ds.dexsearch("fire").show_all


def test_names_sort_like_javascript():
    # Sorted with Node's localeCompare, which Showdown uses
    expected = ["Farfetch’d", "Farfetch’d-Galar", "Flabébé", "Floette", "Ho-Oh", "Hoothoot", "Mr. Mime", "Mr. Rime",
                "Porygon-Z", "Porygon2", "Type: Null", "Typhlosion", "Zygarde", "Zygarde-10%"]

    assert sorted(reversed(expected), key=ds.name_sort_key) == expected


def test_every_pokemon_has_learnset_data_for_move_searches():
    store = ds.data()

    assert all(species_id in store.learn.species for species_id in store.pokemon)


def test_js_number_parsing_matches_javascript():
    assert ds.js_parse_float(" 5abc") == 5
    assert ds.js_parse_float(".5") == 0.5
    assert ds.js_parse_int("0x5") == 5
    assert ds.js_parse_int("5.9") == 5


# Embeds

def test_long_lists_are_cut_to_ten_like_showdown():
    result = ds.dexsearch("fire")
    embed = ds_embed.build_embeds("fire", result, full=False, in_dm=False)[0]

    assert embed.title == "!ds fire (76 results)"
    assert embed.description.startswith("Arcanine, Arcanine-Hisui, Arceus-Fire,")
    assert "Chandelure, and 66 more." in embed.description
    assert "dm you" in embed.description


def test_up_to_thirty_results_are_all_shown():
    embed = ds_embed.build_embeds("atk=50", ds.dexsearch("atk=50"), full=False, in_dm=False)[0]

    assert embed.description.endswith("Tandemaus, Tatsugiri")
    assert "more" not in embed.description


def test_every_result_is_split_over_embeds_that_fit_discord():
    result = ds.dexsearch("tier < pu, all")
    embeds = ds_embed.build_embeds("tier < pu, all", result, full=True, in_dm=True)

    assert len(embeds) > 1
    assert all(len(embed.description) <= 4096 and len(embed) <= 6000 for embed in embeds)
    shown = ", ".join(embed.description.rstrip(",") for embed in embeds).split(", ")
    assert shown == result.names


def test_pages_leave_room_for_the_comma_at_the_end():
    # Two names and ", " fill the limit exactly, so the comma for the next page wouldn't fit.
    assert ds_embed.pages(["aaaa", "bbbb", "cccc"], limit=10) == ["aaaa,", "bbbb,", "cccc"]
    assert ds_embed.pages(["aaaa", "bbbb", "cccc"], limit=11) == ["aaaa, bbbb,", "cccc"]


@pytest.mark.parametrize("query", ["protect, all", "!steel, all", "!flying, all", "atk > 30, all"])
def test_searches_that_used_to_be_one_character_too_long(query):
    embeds = ds_embed.build_embeds(query, ds.dexsearch(query), full=True, in_dm=True)

    assert all(len(embed.description) <= 4096 for embed in embeds)


def test_no_results_and_one_result_read_naturally():
    assert ds_embed.build_embeds("stellar", Result([]), full=False, in_dm=False)[0].description == "No Pokémon found."
    assert ds_embed.build_embeds("hp=255", Result(["Blissey"]), full=False, in_dm=False)[0].title == "!ds hp=255 (1 result)"


def test_titles_fit_and_escape_markdown():
    title = ds_embed.title("*" * 300, 5)

    assert len(title) <= 256
    assert title.endswith("(5 results)")
    assert ds_embed.title("**fire**", 1) == "!ds \\*\\*fire\\*\\* (1 result)"


def test_plain_text_fits_one_message():
    text = ds_embed.build_text("fire", ds.dexsearch("fire"), in_dm=False)

    assert text.startswith("**!ds fire (76 results)**")
    assert len(text) <= 2000


# The command

class FakeAuthor:
    def __init__(self, dms_open: bool = True):
        self.sent = []
        self.dms_open = dms_open

    async def send(self, content=None, **kwargs):
        if not self.dms_open:
            raise discord.Forbidden(SimpleNamespace(status=403, reason="Forbidden"), "Cannot send messages to this user")
        self.sent.append((content, kwargs))


def make_ctx(in_dm: bool = False, embed_links: bool = True, dms_open: bool = True) -> FakeCtx:
    return FakeCtx(None if in_dm else SimpleNamespace(), FakeAuthor(dms_open), embed_links)


def run(marnie, ctx, query=None):
    command = marnie.bot.get_command("ds")
    asyncio.run(command(ctx, query=query) if query is not None else command(ctx))


def test_in_a_server_it_sends_a_short_embed(marnie):
    ctx = make_ctx()
    run(marnie, ctx, "fire")

    assert len(ctx.calls) == 1
    assert ctx.calls[0][1]["embed"].title == "!ds fire (76 results)"
    assert ctx.author.sent == []


def test_all_in_a_server_goes_to_dms(marnie):
    ctx = make_ctx()
    run(marnie, ctx, "fire, all")

    assert ctx.calls == [("check your dms, i've sent you the lot.", {})]
    embeds = [kwargs["embed"] for _, kwargs in ctx.author.sent]
    assert "and 66 more" not in embeds[0].description
    assert embeds[0].description.count(", ") == 75


def test_all_in_a_dm_shows_everything_there(marnie):
    ctx = make_ctx(in_dm=True)
    run(marnie, ctx, "fire, all")

    assert ctx.author.sent == []
    assert ctx.calls[0][1]["embed"].description.count(", ") == 75


def test_no_all_in_a_dm_is_still_short(marnie):
    ctx = make_ctx(in_dm=True)
    run(marnie, ctx, "fire")

    description = ctx.calls[0][1]["embed"].description
    assert "and 66 more" in description and "dm you" not in description


def test_closed_dms_are_explained(marnie):
    ctx = make_ctx(dms_open=False)
    run(marnie, ctx, "fire, all")

    assert "couldn't" in ctx.calls[0][0]


def test_errors_are_sent_without_pings(marnie):
    ctx = make_ctx()
    run(marnie, ctx, "@everyone")

    content, kwargs = ctx.calls[0]
    assert content == "'@everyone' could not be found in any of the search categories."
    assert kwargs["allowed_mentions"].everyone is False


def test_no_embed_permission_sends_text(marnie):
    ctx = make_ctx(embed_links=False)
    run(marnie, ctx, "fire")

    assert ctx.calls[0][0].startswith("**!ds fire (76 results)**")


def test_command_with_no_query_explains_itself(marnie):
    ctx = make_ctx()
    run(marnie, ctx)

    assert "``!ds fire, ou``" in ctx.calls[0][0]


# The data build

def test_lc_bans_read_like_showdown():
    pokedex = {"vulpix": {"otherFormes": ["Vulpix-Alola"]}, "vulpixalola": {}, "diglett": {"otherFormes": ["Diglett-Alola"]}, "scyther": {}}

    species, bases = build_learnsets.lc_banned_ids(["Vulpix", "Diglett-Base", "Scyther", "Heat Rock"], pokedex, {})

    assert bases == {"vulpix"}
    assert species == {"diglett", "scyther"}


def test_format_banlists_are_found():
    text = 'export const Formats = [\n{name: "[Gen 9] LC", ruleset: [], banlist: [\'Scyther\', "Sneasel"]},\n{name: "Other", banlist: ["X"]}];'

    assert build_learnsets.parse_format_banlist(text, "[Gen 9] LC") == ["Scyther", "Sneasel"]


def test_lists_become_empty_ids_like_showdown():
    assert build_learnsets.js_to_id(["Necrozma-Dawn-Wings", "Necrozma-Dusk-Mane"]) == ""
    assert build_learnsets.js_to_id("Mr. Mime") == "mrmime"
