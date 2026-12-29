import asyncio
import subprocess
import sys

import pytest

from .fakes import FakeCtx, avatar



def test_muted_in_dms_replies_instead_of_crashing(marnie):
    ctx = FakeCtx(guild=None)

    asyncio.run(marnie.bot.get_command("muted")(ctx))

    assert ctx.sent == ["i can only check who's muted in a server, not in dms."]


def test_pick_with_no_options_names_pick(marnie):
    ctx = FakeCtx()

    asyncio.run(marnie.bot.get_command("pick")(ctx, query=None))

    assert "``!weak``" not in ctx.sent[0]
    assert "``!pick socks, shoes``" in ctx.sent[0]


def test_weak_finder_can_be_imported_first():
    result = subprocess.run(
        [sys.executable, "-c", "import src.utils.weak_finder as w; w.Weak()"],
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr


def test_close_match_ignores_capital_letters():
    from src.utils import game_lists

    assert game_lists.pokemon.close_match("PIKACHUU") == game_lists.pokemon.close_match("pikachuu") == "pikachu"
    assert game_lists.pokemon.close_match("PIKACHU") is None


def test_display_name_prefers_server_nickname():
    from types import SimpleNamespace
    from src.bot.helpers import display_name

    member = SimpleNamespace(display_name="snommy", global_name="Snom Fan", name="snomfan")
    user = SimpleNamespace(global_name="Snom Fan", name="snomfan")

    assert display_name(member) == "snommy"
    assert display_name(user) == "Snom Fan"


def test_pick_ignores_blank_options(marnie):
    for query in ("socks,", ",socks", " , ,socks, "):
        ctx = FakeCtx()
        asyncio.run(marnie.bot.get_command("pick")(ctx, query=query))
        assert ctx.sent == ["i'm goin' with socks"]


def test_pick_with_only_commas_explains_itself(marnie):
    ctx = FakeCtx()

    asyncio.run(marnie.bot.get_command("pick")(ctx, query=" , ,"))

    assert "from **no options**" in ctx.sent[0]


@pytest.mark.parametrize("name", ["id", "pfp"])
def test_dms_only_find_people_from_shared_servers(marnie, monkeypatch, name):
    from types import SimpleNamespace

    def person(user_id, name): return SimpleNamespace(id=user_id, name=name, global_name=name.title(), display_avatar=avatar())

    ash, gary, riley = person(1, "ash"), person(2, "gary"), person(3, "riley")
    ash.mutual_guilds = [SimpleNamespace(members=[ash, gary])]
    monkeypatch.setattr(type(marnie.bot), "users", [ash, gary, riley])

    def ask(query):
        ctx = FakeCtx(author=ash)
        asyncio.run(marnie.bot.get_command(name)(ctx, query=query))
        text, options = ctx.calls[0]
        return text or options["embed"].description

    assert ask("gary") == {"id": "**Gary**'s discord id is ``2``.", "pfp": "**Gary**'s profile picture"}[name]
    for query in ("riley", "ril", "<@3>"): assert ask(query).startswith("i couldn't find anybody")
