import json

import pytest
import src.constants.getters.get_objs as get_objs
from src.constants.types import type_chart, type_map

w = get_objs.weaker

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
        for attacker, row in type_map.t_map.items()
        for defender, column in type_map.t_map.items()
        if type_chart.type_matrix[row][column] != damage[showdown[defender.title()][attacker.title()]]
    ]

    assert wrong == []


def test_only_the_unknown_word_is_called_unknown():
    assert w.weak("qzxqzx", " Fire") == "i don't think \"qzxqzx\" is a type or a pokemon... check your spelling?"
