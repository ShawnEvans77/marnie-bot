'''Tests for !learn. They read the Showdown data in assets/json, so they need no internet.'''

import asyncio

import pytest

from scripts import build_learnsets
from src.utils import learn as l


class FakeCtx:
    def __init__(self):
        self.sent = []

    async def send(self, content=None, **kwargs):
        self.sent.append(content)


def test_matches_showdowns_answer_for_pikachu_surf():
    assert l.learn("pikachu, surf") == (
        "In Gen 9, Pikachu **can** learn Surf from:\n"
        "• anywhere (move is level-up/tutor/TM/HM/egg in Gen 9)"
    )


def test_gen_9_only_counts_moves_gen_9_can_teach():
    assert l.learn("charizard, roost") == (
        "In Gen 9, Charizard **can't** learn Roost because:\n"
        "• Charizard's move Roost can't be transferred from Gen 8 to 9."
    )


def test_a_move_it_never_learns_gets_the_short_answer():
    assert l.learn("pikachu, flamethrower") == "In Gen 9, Pikachu **can't** learn Flamethrower."


def test_moves_only_a_prevo_learns_say_which_prevo():
    answer = l.learn("raichu, volt tackle")

    assert answer.startswith("In Gen 9, Raichu **can** learn Volt Tackle from:")
    assert answer.endswith("• must be obtained as Pichu")


def test_the_gen_can_come_first_or_last():
    first, last = l.learn("gen8, pikachu, surf"), l.learn("pikachu, surf, gen8")

    assert first == last
    assert first.startswith("In Gen 8, Pikachu **can** learn Surf")


def test_event_only_moves_list_the_events():
    assert l.learn("gen4, pikachu, surf") == (
        "In Gen 4, Pikachu **can** learn Surf only when obtained from:\n"
        "• Gen 4 event"
    )


def test_hms_cant_be_transferred_out_of_gen_3():
    assert "can't be transferred from Gen 3 to 4 because it's an HM move." in l.learn("gen4, pikachu, fly")


def test_egg_moves_need_an_egg():
    assert l.learn("gen6, azumarill, belly drum, aqua jet") == (
        "In Gen 6, Azumarill **can** learn Belly Drum and Aqua Jet only when obtained from:\n"
        "• Gen 4 marill egg\n"
        "• Gen 5 marill egg\n"
        "• Gen 6 marill egg"
    )


def test_an_event_move_and_an_egg_move_together_are_incompatible():
    answer = l.learn("gen5, chansey, seismic toss, aromatherapy, wish")

    assert answer.startswith("In Gen 5, Chansey **can't** learn Seismic Toss, Aromatherapy, and Wish because:")
    assert "are incompatible." in answer


def test_several_moves_use_all_moves_wording():
    assert l.learn("lando-t, stealth rock, uturn") == (
        "In Gen 9, Landorus-Therian **can** learn Stealth Rock and U-turn from:\n"
        "• anywhere (all moves are level-up/tutor/TM/HM/egg in Gen 9)"
    )


def test_min_source_gen_shows_in_the_answer():
    assert l.learn("min source gen 8, pikachu, surf").startswith("In Gen 9 (Min Source Gen = 8), Pikachu **can**")


def test_hidden_ability_names_the_ability():
    assert l.learn("pikachu, surf, ha").startswith("In Gen 9, Lightning Rod Pikachu **can** learn Surf")


@pytest.mark.parametrize("query, name", [
    ("ttar, dd", "Tyranitar"),                         # Showdown's aliases
    ("zard, dragon dance", "Charizard"),               # Marnie's own aliases
    ("mega charizard x, dragon dance", "Charizard-Mega-X"),
    ("galarian zapdos, thunderous kick", "Zapdos-Galar"),
    ("giratina-altered, shadow force", "Giratina"),    # PokeAPI's name for the default forme
    ("25, thunderbolt", "Pikachu"),                    # dex number
    ("gastrodon east, recover", "Gastrodon-East"),     # cosmetic forme
])
def test_finds_pokemon_many_ways(query, name):
    assert f", {name} **can" in l.learn(query)


def test_forgives_typos_and_says_so():
    answer = l.learn("pikachoo, srf")

    assert answer.splitlines()[:2] == [
        'ummmm... "pikachoo"? perhaps you meant Pikachu?',
        'ummmm... "srf"? perhaps you meant Surf?',
    ]
    assert "Pikachu **can** learn Surf" in answer


@pytest.mark.parametrize("query, expected", [
    ("pikachu", "what move do you want to know about?"),
    ("zz, surf", "i don't know a pokemon called \"zz\""),
    ("pikachu, asdfgh", "i don't know a move called \"asdfgh\""),
    ("gen8, meowscarada, tackle", "Meowscarada didn't exist yet in gen 8"),
    ("gen8, smeargle, flower trick", "Flower Trick didn't exist yet in gen 8"),
    ("gen2, pikachu, surf", "i only know how pokemon learn moves in gens 3 to 9"),
    ("min source gen x, pikachu, surf", "isn't a min source gen i understand"),
    ("pikachu, " + "surf, " * 60, "that query is way too long"),
])
def test_bad_queries_get_a_friendly_answer(query, expected):
    assert expected in l.learn(query)


def test_long_answers_fit_in_one_discord_message():
    answer = l.fit("In Gen 9, Mew **can** learn stuff from:\n" + "• Gen 3 event\n" * 300)

    assert len(answer) <= 2000
    assert answer.endswith("• ...and more")


def test_command_sends_the_answer(marnie):
    ctx = FakeCtx()
    asyncio.run(marnie.bot.get_command("learn")(ctx, query="pikachu, surf"))

    assert ctx.sent == [l.learn("pikachu, surf")]


def test_command_with_no_query_explains_itself(marnie):
    ctx = FakeCtx()
    asyncio.run(marnie.bot.get_command("learn")(ctx))

    assert "``!learn pikachu, surf``" in ctx.sent[0]


def test_converter_reads_typescript_object_literals():
    text = '''export const Thing: import('x').Table = {
        // a comment
        pikachu: {num: 25, name: "Pikachu", list: ["9M", '8L33',], nested: {flag: true, none: null}},
        "quoted-key": {
            onHit(target, source) { if (x) { return `${source} {}`; } },
            condition: {duration: 2, onStart: function () { return '}'; }, onEnd: (a) => a + 1},
            basePower: -1.5,
        },
    };'''

    assert build_learnsets.parse_export(text, "Thing") == {
        "pikachu": {"num": 25, "name": "Pikachu", "list": ["9M", "8L33"], "nested": {"flag": True, "none": None}},
        "quoted-key": {"condition": {"duration": 2}, "basePower": -1.5},
    }


def test_converter_works_out_generations_like_showdown():
    assert build_learnsets.species_gen({"num": 26, "forme": "Alola"}) == 7
    assert build_learnsets.species_gen({"num": 6, "forme": "Mega-X"}) == 6
    assert build_learnsets.species_gen({"num": 906}) == 9
    assert build_learnsets.move_gen({"num": 57}) == 1
    assert build_learnsets.move_gen({"num": 900}) == 9
