'''What !dt and !dex decide a query means. PokeAPI is faked, so these need no internet.'''

import asyncio

import pytest
import requests

from src.constants.api import language
from src.utils import lookups
from src.utils.fetcher import Fetcher
from .fakes import FakeCtx, FakeResponse

f = lookups.fetcher

MOVE = {"type": {"name": "normal"}, "damage_class": {"name": "status"}}


def text(words: str, language: str = "en") -> dict:
    return {"effect_entries": [{"effect": words, "language": {"name": language}}]}


@pytest.fixture
def pokeapi(monkeypatch):
    '''Answers every request with the data stored under the end of its URL, or with a plain effect.'''

    answers = {}

    def get(url):
        return FakeResponse(next((data for end, data in answers.items() if url.endswith(end)), MOVE | text("does something.")))

    monkeypatch.setattr(Fetcher, "get", staticmethod(get))
    return answers


def found(query: str) -> list[tuple[str, str]]:
    return [(match.kind.label, match.name) for match in f.find(query)]


@pytest.mark.parametrize("typo, expected", [
    ("thuder", ("move", "thunder")),           # not the item ether
    ("contary", ("ability", "contrary")),      # not the move counter
    ("super-lck", ("ability", "super-luck")),  # not the item super-lure
    ("pikachuu", ("pokemon", "pikachu")),
    ("mega alakasham", ("pokemon", "alakazam-mega")),
])
def test_typos_find_the_closest_name_in_any_list(pokeapi, typo, expected):
    assert found(typo) == [expected]
    assert f.find(typo)[0].fuzzy is True


@pytest.mark.parametrize("query, expected", [
    ("paldean wooper", "wooper-paldea"),
    ("therian landorus", "landorus-therian"),
    ("black kyurem", "kyurem-black"),
    ("white kyurem", "kyurem-white"),
    ("galarian mr mime", "mr-mime-galar"),
    ("galarian articuno", "articuno-galar"),
    ("mega charizard y", "charizard-mega-y"),
])
def test_forms_can_come_first(pokeapi, query, expected):
    assert found(query) == [("pokemon", expected)]
    assert f.find(query)[0].fuzzy is False


def test_items_that_start_with_a_form_word_are_still_items(pokeapi):
    assert found("black sludge") == [("item", "black-sludge")]
    assert found("white herb") == [("item", "white-herb")]


def test_exact_names_beat_the_first_word_of_a_pokemon(pokeapi):
    assert found("iron") == [("item", "iron")]
    assert found("landorus") == [("pokemon", "landorus-incarnate")]


def test_a_shared_name_shows_everything_it_means(pokeapi, marnie):
    pokeapi["item/metronome"] = text("Held: powers up a repeated move.")
    pokeapi["move/metronome"] = MOVE | text("Uses a random move.")

    assert found("metronome") == [("item", "metronome"), ("move", "metronome")]

    answer = f.dt("metronome")
    assert "Held: powers up a repeated move." in answer and "Uses a random move." in answer
    assert all(set(line) == {"-"} or "---" not in line for line in answer.splitlines())

    ctx = FakeCtx()
    asyncio.run(marnie.bot.get_command("dex")(ctx, query="metronome"))
    assert [options["embed"].description for _, options in ctx.calls] == ["Held: powers up a repeated move.", "Uses a random move."]


def test_a_shared_name_with_nothing_to_say_is_left_out(pokeapi):
    pokeapi["ability/celebrate"] = {"effect_entries": [], "flavor_text_entries": []}

    assert found("celebrate") == [("move", "celebrate")]


def test_languages_without_effect_text_use_the_games_text(monkeypatch):
    data = text("Restores HP.") | {"flavor_text_entries": [
        {"text": "Restaura PS.", "language": {"name": "es"}},
        {"text": "Restores a little HP.", "language": {"name": "en"}},
    ]}

    assert Fetcher.get_effect(data) == "Restores HP."
    monkeypatch.setattr(language, "curr_lang", "es")
    assert Fetcher.get_effect(data) == "Restaura PS."


def test_a_shared_name_survives_one_failed_lookup(monkeypatch):
    def get(url):
        if broken in url: raise requests.Timeout()
        return FakeResponse(MOVE | text("does something."))

    monkeypatch.setattr(Fetcher, "get", staticmethod(get))

    broken = "/move/"
    assert found("metronome") == [("item", "metronome")]

    broken = "pokeapi"
    with pytest.raises(requests.Timeout): f.find("metronome")


@pytest.mark.parametrize("query, expected", [
    ("nihil light", ("move", "nihil-light")),
    ("special order", ("ability", "special-order")),
])
def test_the_newest_names_are_known(pokeapi, query, expected):
    assert found(query) == [expected]
