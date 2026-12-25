import asyncio
import json

import pytest
from src.utils.fetcher import Fetcher
from src.utils import game_lists, lookups
from src.constants.types import type_chart
from .fakes import FakeCtx

w = lookups.weaker

@pytest.mark.parametrize('query, expected', [
        ('fire', "Fire:\n**Weaknesses:** Ground, Rock, Water\n**Resistances:** Bug, Fairy, Fire, Grass, Ice, Steel\n**Immunities:** None"),
        pytest.param('metagross', "Metagross - (Steel/Psychic):\n**Weaknesses:** Dark, Fire, Ghost, Ground\n**Resistances:** Dragon, Fairy, Flying, Grass, Ice, Normal, **Psychic**, Rock, Steel\n**Immunities:** Poison", marks=pytest.mark.network)
])
def test_weak_single(query: str, expected: str):
    assert w.weak(query) == expected

@pytest.mark.parametrize('type_1, type_2, expected', [
        ('fire', 'fairy', "Fire/Fairy:\n**Weaknesses:** Ground, Poison, Rock, Water\n**Resistances:** **Bug**, Dark, Fairy, Fighting, Fire, Grass, Ice\n**Immunities:** Dragon")
])
def test_weak_dual(type_1: str, type_2: str, expected: str):
    assert w.weak(type_1, type_2) == expected


def test_type_chart_matches_showdown():
    with open("assets/json/typechart.json", encoding="utf-8") as file:
        showdown = json.load(file)

    # Showdown numbers how a defending type takes a hit: normal, weak, resistant, immune.
    damage = {0: 1, 1: type_chart.super_dmg, 2: type_chart.resist_dmg, 3: type_chart.no_dmg}
    wrong = [
        f"{attacker} on {defender}"
        for attacker in type_chart.all_types
        for defender in type_chart.all_types
        if type_chart.matchups[attacker].get(defender, type_chart.normal_dmg) != damage[showdown[defender.title()][attacker.title()]]
    ]

    assert wrong == []


def test_a_pokemon_with_no_types_yet_is_not_given_matchups(monkeypatch):
    monkeypatch.setattr(Fetcher, "get_types", lambda pokemon: [])

    assert w.weak("snom") == "sorry, i don't know what type snom is right now"


def test_only_the_unknown_word_is_called_unknown():
    assert w.weak("qzxqzx", " Fire") == "i don't think \"qzxqzx\" is a type or a pokemon... check your spelling?"


@pytest.mark.parametrize("types, right", [
    (("steel", "gost"), ("steel", "ghost")),  # not Seel
    (("electric", "gost"), ("electric", "ghost")),  # not Electrike
    (("electrc",), ("electric",)),
])
def test_a_mistyped_type_is_not_a_pokemon(types, right):
    assert w.weak(*types).endswith(w.weak(*right))
    assert w.weak(*types).startswith("i don't know what type")


@pytest.mark.parametrize("query", [("pikachu", "charizard"), ("fire", "pikachu"), ("pikachu", "fire")])
def test_only_one_pokemon_at_a_time(query):
    assert w.weak(*query).startswith("i can only do **one** pokemon at a time")


def test_a_mistyped_pokemon_is_still_guessed(monkeypatch):
    monkeypatch.setattr(Fetcher, "get_types", lambda pokemon: ["electric"])

    assert "you meant pikachu\n\nPikachu - (Electric):" in w.weak("pikachuu")


def test_type_chart_and_type_csv_have_the_same_types():
    assert set(type_chart.all_types) == set(game_lists.types)


def test_the_same_type_twice_counts_once():
    assert w.weak("fire", "fire") == w.weak("fire") == w.weak("Fire", " fire")
    assert w.weak("fyre", "fire").endswith(w.weak("fire"))


@pytest.mark.parametrize("query, expected", [
    ("fire,", ("fire",)), ("/fire", ("fire",)), ("fire, water, ", ("fire", "water")),
])
def test_extra_commas_and_slashes_are_ignored(marnie, query, expected):
    ctx = FakeCtx()
    asyncio.run(marnie.bot.get_command("weak")(ctx, query=query))

    assert ctx.sent == [w.weak(*expected)]


def test_only_commas_is_nothing(marnie):
    ctx = FakeCtx()
    asyncio.run(marnie.bot.get_command("weak")(ctx, query=" , "))

    assert "on **nothing**" in ctx.sent[0]
