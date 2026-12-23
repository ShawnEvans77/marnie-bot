import random

from src.utils import game_lists


def test_randmon_never_picks_past_the_last_pokemon(monkeypatch):
    '''Forces the highest roll: it must still be a real Pokemon.'''

    monkeypatch.setattr(random, "randint", lambda low, high: high)
    highest = game_lists.pokemon.randmon()

    assert highest == game_lists.pokemon.get_num_pokemon()
    assert game_lists.pokemon.by_number(str(highest)) is not None


def test_randmon_lowest_pick_is_the_first_pokemon(monkeypatch):
    monkeypatch.setattr(random, "randint", lambda low, high: low)

    assert game_lists.pokemon.by_number(str(game_lists.pokemon.randmon())) == "bulbasaur"
