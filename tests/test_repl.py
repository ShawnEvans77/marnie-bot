'''The REPL in repl/, without a real terminal: what it prints, what it suggests, and what it does with typed keys.'''

import asyncio, io, json, re
from io import BytesIO
from types import SimpleNamespace as Fake

import pytest
import requests
from PIL import Image
from prompt_toolkit.application import create_app_session
from prompt_toolkit.history import FileHistory, InMemoryHistory
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput
from rich.console import Console

from repl import app, input_box, look, mascot, pictures, repl as launcher, suggestions, terminal_bot, welcome
from src.constants.output import help as h
from src.utils import wtp_round

SNOM = {
    "name": "snom", "height": 3, "weight": 38, "species": {"name": "snom", "url": "https://pokeapi.co/api/v2/pokemon-species/872/"},
    "types": [{"type": {"name": "ice"}}, {"type": {"name": "bug"}}],
    "stats": [{"base_stat": value, "stat": {"name": name}} for name, value in (
        ("hp", 30), ("attack", 25), ("defense", 35), ("special-attack", 45), ("special-defense", 30), ("speed", 20))],
    "abilities": [{"ability": {"name": "shield-dust"}, "is_hidden": False}, {"ability": {"name": "ice-scales"}, "is_hidden": True}],
    "sprites": {"front_default": "https://example.test/snom.png", "other": {}},
}


def png(size=(40, 20), color=(255, 0, 0, 255), margin: int = 10) -> bytes:
    '''A solid rectangle with a see-through margin around it.'''

    image = Image.new("RGBA", (size[0] + margin * 2, size[1] + margin * 2), (0, 0, 0, 0))
    image.paste(color, (margin, margin, margin + size[0], margin + size[1]))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.fixture
def web(monkeypatch):
    '''Answers every request with made-up data. Put an exception in "error" to make requests fail.'''

    state = {"error": None, "urls": []}

    def send(adapter, request, **options):
        state["urls"].append(request.url)
        if state["error"]: raise state["error"]
        response = requests.Response()
        response.status_code, response.url, response.request = 200, request.url, request
        response._content = png() if request.url.endswith(".png") else json.dumps(SNOM if "/pokemon/" in request.url else {}).encode()
        return response

    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", send)
    return state


class Runner:
    '''A REPL that writes to memory. run() types lines and returns what they printed.'''

    def __init__(self, ai: bool = False, width: int = 100, color: str | None = "truecolor"):
        self.output = io.StringIO()
        console = Console(file=self.output, width=width, height=40, color_system=color, force_terminal=False, highlight=False)
        self.repl = app.Repl(console, ai)
        self.loop = asyncio.Runner()
        self.loop.run(self.repl.bot.start())

    def run(self, *lines: str) -> str:
        self.output.seek(0)
        self.output.truncate()
        for line in lines: self.code = self.loop.run(self.repl.handle(line))
        return self.text()

    def text(self) -> str:
        return re.sub(r"\x1b\[[0-9;]*m", "", self.output.getvalue())

    def close(self):
        self.loop.run(self.repl.bot.close())
        self.loop.close()


@pytest.fixture
def make_repl():
    made = []

    def make(**options) -> Runner:
        made.append(Runner(**options))
        return made[-1]

    yield make
    for runner in made: runner.close()


@pytest.fixture
def repl(make_repl):
    return make_repl()


# Commands

def test_every_discord_command_is_accounted_for():
    listed = {usage.partition(" ")[0] for page in h.pages for _, usage, _ in page["commands"]} | {"help"}
    handled = (*terminal_bot.POKEMON_COMMANDS, *terminal_bot.AI_COMMANDS, *terminal_bot.REPL_VERSIONS,
               *terminal_bot.NEEDS_SERVER, *terminal_bot.NEEDS_RUNNING_BOT)
    assert listed == set(handled)
    assert len(handled) == len(set(handled))


@pytest.mark.parametrize("line", ["dt snom", "!dt snom", "  !DT   snom ", "/dt snom"])
def test_the_exclamation_mark_is_optional(repl, web, line):
    assert "Snom - Dex #: 872" in repl.run(line)


def test_typos_are_forgiven_like_in_discord(repl, web):
    assert 'hmm... "snomm"? guess you meant snom.' in repl.run("dt snomm")


@pytest.mark.parametrize("name", ["dt", "dex", "compare", "weak", "coverage", "learn", "ds", "ms", "sprite", "shiny", "art", "pick"])
def test_commands_without_a_query_explain_themselves(repl, name):
    assert f"!{name}" in repl.run(name)
    assert f"``!{name} " in repl.repl.last.messages[0].content


def test_dex_is_a_card_with_stats_types_and_a_picture(repl, web):
    text = repl.run("dex snom")
    assert "Snom • #872" in text
    assert "SP. ATK  45 ███" in text
    assert "Shield Dust" in text and "Ice Scales (hidden)" in text
    assert "Fire x4" in text
    assert "▀" in text
    assert web["urls"][-1] == "https://example.test/snom.png"


def test_cards_draw_the_sprite_instead_of_the_art(repl, web, monkeypatch):
    art = {"official-artwork": {"front_default": "https://example.test/art.png"}}
    monkeypatch.setitem(SNOM["sprites"], "other", art)
    assert "▀" in repl.run("dex snom") and web["urls"][-1] == "https://example.test/snom.png"
    monkeypatch.setitem(SNOM["sprites"], "front_default", None)
    assert "▀" in repl.run("dex snom") and web["urls"][-1] == "https://example.test/art.png"


def test_a_narrow_card_has_no_picture_and_fits(make_repl, web):
    text = make_repl(width=50).run("dex snom")
    assert "Snom • #872" in text and "▀" not in text
    assert max(len(line) for line in text.splitlines()) <= 50
    assert not any(url.endswith(".png") for url in web["urls"])


def test_weak_shows_double_matchups(repl):
    text = repl.run("weak fire/flying")
    assert "Rock x4" in text and "Grass x1/4" in text and "Ground" in text


def test_ds_all_shows_every_result(repl):
    short, everything = repl.run("ds water"), repl.run("ds water, all")
    assert "more." in short and "i'll dm you" not in short
    assert len(everything) > len(short) and "more." not in everything


def test_ds_mistakes_are_explained(repl):
    assert "could not be found in any of the search categories" in repl.run("ds asdfghjkl")


def test_ms_and_compare(repl, web, monkeypatch):
    async def download(url): return png()
    monkeypatch.setattr(repl.repl.bot.bot.get_cog("Pokedex"), "download", download)
    assert "Overheat • Fire special • 130 power" in " ".join(repl.run("ms fire, bp = 130").split())
    text = repl.run("compare snom, frosmoth")
    assert "Snom vs Frosmoth" in text and "45 ██████   SPA   ██████  45" in text and "▀" in text


def test_learn_and_pick(repl):
    assert "Pikachu can learn Surf" in repl.run("learn pikachu, surf")
    assert "i'm goin' with socks" in repl.run("pick socks")


@pytest.mark.parametrize("command", ["dt snom", "dex snom", "weak snom", "sprite snom", "art snom", "randmon"])
def test_pokeapi_being_down_is_explained(repl, web, command):
    web["error"] = requests.ConnectionError("down")
    assert "i couldn't reach pokeapi right now" in repl.run(command)


def test_a_card_is_shown_even_if_its_picture_fails(repl, web, monkeypatch):
    monkeypatch.setattr(requests, "get", lambda *args, **options: (_ for _ in ()).throw(requests.Timeout()))
    text = repl.run("dex snom")
    assert "Snom • #872" in text and "▀" not in text


def test_commands_that_need_discord_say_so(repl):
    assert "needs a discord server" in repl.run("wc")
    assert "just a terminal" in repl.run("uptime")
    assert "did you mean !dex?" in repl.run("dexx snom")
    assert "type help" in repl.run("qqqqqqqq")


@pytest.mark.parametrize("line", ["snom", " Snom ", "872"])
def test_a_name_alone_is_looked_up(repl, web, line):
    assert "Snom - Dex #: 872" in repl.run(line)


@pytest.mark.parametrize("line", ["clear smog", "Clear Body", "weak armor", "shiny stone", "shiny charm"])
def test_names_that_start_with_a_command(repl, monkeypatch, line):
    asked = []

    async def answer(name, query): asked.append((name, query))

    monkeypatch.setattr(repl.repl, "answer", answer)
    monkeypatch.setattr(repl.repl.console, "clear", lambda: pytest.fail("cleared the screen"))
    repl.run(line)
    assert asked == [("dt", line)] and repl.code is None
    if not line.lower().startswith("clear"):
        repl.run(f"!{line}")
        assert asked[1][0] == line.split()[0]


def test_leaving_and_clearing_need_their_own_line(repl):
    assert "type just exit" in repl.run("exit now") and repl.code is None
    assert "type just clear" in repl.run("clear please")
    for line in ("exit", " quit ", "/exit", "/quit"):
        repl.run(line)
        assert repl.code == 0


@pytest.mark.parametrize("line, title", [("water", "Water:"), ("fire/water", "Fire/Water:"), ("Fire water", "Fire/Water:"), ("fire, flying", "Fire/Flying:")])
def test_types_alone_show_their_matchups(repl, line, title):
    text = repl.run(line)
    assert title in text and "Weaknesses:" in text and "guess" not in text


def test_typos_in_bare_names(repl):
    assert "did you mean dt pikachu?" in repl.run("pikchu")
    assert "did you mean dt shiny-stone?" in repl.run("shinny stone")
    assert "did you mean !weak?" in repl.run("waek fire")
    for line in ("hello", "commands", "asdf"): assert "did you mean dt" not in repl.run(line)


def test_unknown_words_get_sensible_answers(repl):
    assert "try dt pikachu or weak pikachu" in repl.run("pikachu weak")
    for line in ("hi marnie", "help me"): assert "did you mean" not in repl.run(line)
    assert "what i can do in here" in repl.run("?")
    assert "dm you" not in repl.run("help ds")


def test_hints_fit_narrow_windows(make_repl):
    for width in (30, 60, 100):
        hint = make_repl(width=width).repl.hint()
        assert len(hint) < width and hint.endswith("ctrl+d to leave")


def test_empty_lines_do_nothing(repl):
    assert repl.run("", "   ", "!") == ""


def test_help_lists_what_works(repl):
    text = repl.run("help")
    for name in repl.repl.names: assert f"!{name} " in text
    for name in suggestions.SLASH_COMMANDS: assert f"/{name} " in text
    assert "!ask" not in text and "!wc" not in text
    assert "roost | recover" in " ".join(repl.run("help ds").split())
    assert "what pokeapi sent back" in repl.run("help /json")


# AI

def test_ai_is_off_unless_asked_for(repl):
    assert "costs real money" in repl.run("ask hi")
    assert repl.repl.bot.bot.get_command("ask") is None


def test_ai_without_a_key(make_repl):
    repl = make_repl(ai=True)
    assert "i'm not set up to answer questions yet" in repl.run("ask hi")
    assert "ask me something" in repl.run("explain")
    assert "needs a discord server" in repl.run("settle")


def test_ai_answers(make_repl):
    calls = []

    async def create(**options):
        calls.append(options)
        return Fake(stop_reason="end_turn", usage=Fake(input_tokens=1, output_tokens=1), content=[Fake(type="text", text="<reply>Hi **cutie**</reply>")])

    repl = make_repl(ai=True)
    repl.repl.bot.bot.get_cog("Ask").client = Fake(beta=Fake(messages=Fake(create=create)))
    assert "hi cutie" in repl.run("ask hello")
    assert [tool["name"] for tool in calls[0]["tools"]] == ["view_profile_picture"]
    assert "hi cutie" in repl.run("explain hello")
    assert "slow down" in repl.run("explain again")
    assert len(calls) == 2


# Pictures

def test_pictures_are_cropped_and_fit():
    drawing = pictures.draw(png((40, 20)), 64, 32).plain.split("\n")
    assert len(drawing) == 10 and all(line == "▀" * 40 for line in drawing)
    small = pictures.draw(png((400, 200)), 20, 32).plain.split("\n")
    assert len(small) == 5 and all(len(line) == 20 for line in small)


def test_an_odd_height_ends_in_half_a_row():
    picture = pictures.draw(png((3, 3)), 10, 10)
    assert picture.plain == "▀▀▀\n▀▀▀"
    assert picture.spans[-1].style.bgcolor is None


def test_small_shrinks_keep_solid_colors():
    red, blue = (255, 0, 0, 255), (0, 0, 255, 255)
    image = Image.new("RGBA", (40, 40), red)
    image.paste(blue, (20, 0, 40, 40))
    data = io.BytesIO()
    image.save(data, "PNG")

    sharp = pictures.shrink(data.getvalue(), 31, 40)
    assert sharp.size == (31, 31) and {color for _, color in sharp.getcolors()} == {red, blue}
    blended = pictures.shrink(data.getvalue(), 15, 40)
    assert blended.size == (15, 15) and len(blended.getcolors()) > 2


def test_picture_messages(repl, make_repl):
    message = terminal_bot.Message(file_name="snom.png", file=png())
    repl.repl.show(message)
    assert "▀" in repl.text() and "snom.png" in repl.text()

    colorless = make_repl(color=None)
    colorless.repl.show(message)
    assert "i can't draw without colors" in colorless.text()

    repl.repl.show(terminal_bot.Message(file_name="bad.png", file=b"not a picture"))
    assert "couldn't open that picture" in repl.text()


@pytest.mark.network
@pytest.mark.parametrize("command", ["sprite snom", "shiny snom", "art snom", "randsprite"])
def test_real_pictures(repl, command):
    text = repl.run(command)
    assert "▀" in text and ".png" in text


# !wtp

@pytest.fixture
def game(repl, monkeypatch):
    '''A round of !wtp about Snom. guesses holds what gets typed; an exception in it is raised.'''

    guesses = []

    async def fetch_round():
        return wtp_round.build_round("snom", "snom", png())

    async def guess(seconds):
        guess = guesses.pop(0)
        if isinstance(guess, BaseException): raise guess
        return guess

    monkeypatch.setattr(wtp_round, "fetch_round", fetch_round)
    repl.repl.input.guess = guess
    return guesses


def test_wtp_right_and_wrong_guesses(repl, game):
    game += ["pikachu", "", "Snom!"]
    text = repl.run("wtp")
    assert text.count("nope, not that one") == 1
    assert "nice one! it's Snom!" in text


@pytest.mark.parametrize("ending, says", [(TimeoutError(), "time's up! it's Snom!"), (KeyboardInterrupt(), "giving up? it's Snom!"), (EOFError(), "giving up? it's Snom!")])
def test_wtp_without_a_winner(repl, game, ending, says):
    game.append(ending)
    assert says in repl.run("wtp")


def test_wtp_without_a_picture(repl, monkeypatch):
    async def fetch_round(): return None
    monkeypatch.setattr(wtp_round, "fetch_round", fetch_round)
    assert "i couldn't find a pokemon to show" in repl.run("wtp")


# Slash commands

def test_raw_is_exactly_what_discord_gets(repl, web):
    text = repl.run("/raw dt snom")
    sent = repl.repl.last.messages[0].content
    assert sent in text and "**Type:** _Ice_/_Bug_" in sent
    assert f"{len(sent)} / 2,000 characters" in text


def test_raw_embeds_and_mistakes(repl, web):
    assert "run a command first" in repl.run("/raw")
    assert "/ 6,000 characters of embed text" in repl.run("dex snom", "/raw")
    assert "shows your last command" in repl.run("/raw blah")


def test_raw_never_shows_an_older_answer(repl, web, monkeypatch):
    assert "nothing to show" in repl.run("dt snom", "help", "/raw").split("the ! is optional")[1]

    async def no_round(): return None

    monkeypatch.setattr("src.utils.wtp_round.fetch_round", no_round)
    assert "nothing to show" in repl.run("dt snom", "wtp", "/raw")


def test_json(repl, web):
    assert "run a command first" in repl.run("/json")
    text = repl.run("dt snom", "/json")
    assert "https://pokeapi.co/api/v2/pokemon/snom" in text and "more lines" in text
    assert "more lines" not in repl.run("/json all")
    assert '"base_stat": 30' in repl.run("/json stats.0")
    assert "there's no nope" in repl.run("/json nope")
    assert "there's no stats.99" in repl.run("/json stats.99")
    assert "i only have 1" in repl.run("/json 7")
    assert "2 of 2" in repl.run("/json dex snom", "/json 2")
    assert "didn't ask pokeapi" in repl.run("/json weak fire")


def test_time(repl, web):
    assert "took" not in repl.run("dt snom")
    text = repl.run("/time", "dt snom")
    assert "took" in text and "1 pokeapi request" in text
    assert "took" not in repl.run("/time", "dt snom")


def test_notes_stay_grey(repl):
    repl.repl.console.style = look.TEXT
    repl.repl.note("psst")
    grey = ";".join(str(int(look.DIM[start:start + 2], 16)) for start in (1, 3, 5))
    assert f"38;2;{grey}mpsst" in repl.output.getvalue()


@pytest.mark.parametrize("line, code", [("exit", 0), ("exit()", 0), ("/exit", 0), ("quit", 0), ("/reload", launcher.RELOAD), ("help", None)])
def test_leaving(repl, line, code):
    repl.run(line)
    assert repl.code == code


def test_the_loop_survives_errors(repl, monkeypatch):
    lines = iter(["dt boom", "stop", "pick yay\npick two", KeyboardInterrupt(), EOFError()])

    async def ask():
        line = next(lines)
        if isinstance(line, BaseException): raise line
        return line

    handle = repl.repl.handle

    async def sometimes_broken(line):
        if line == "dt boom": raise RuntimeError("boom")
        if line == "stop": raise KeyboardInterrupt
        return await handle(line)

    repl.repl.input.ask = ask
    monkeypatch.setattr(repl.repl, "handle", sometimes_broken)
    assert app.loop(repl.repl, repl.loop) == 0
    for text in ("something broke", "RuntimeError: boom", "okay, i stopped!", "goin' with yay", "> pick two", "goin' with two", "wanna leave?", "bye bye!"):
        assert text in repl.text()


def test_pasted_commands_do_not_stop_each_other(repl, monkeypatch):
    lines = iter(["pick a\nboom\n\npick b", "pick c\nstop\npick d\npick e", EOFError()])

    async def ask():
        line = next(lines)
        if isinstance(line, BaseException): raise line
        return line

    handle = repl.repl.handle

    async def sometimes_broken(line):
        if line == "boom": raise RuntimeError("boom")
        if line == "stop": raise KeyboardInterrupt
        return await handle(line)

    repl.repl.input.ask = ask
    monkeypatch.setattr(repl.repl, "handle", sometimes_broken)
    app.loop(repl.repl, repl.loop)
    text = repl.text()
    places = [text.index(part) for part in ("> pick a", "goin' with a", "> boom", "RuntimeError: boom", "> pick b", "goin' with b", "goin' with c", "skipped the other 2")]
    assert places == sorted(places) and "goin' with d" not in text


def show_welcome(width: int, ai: bool = False, past: list[str] = ()) -> str:
    console = Console(file=io.StringIO(), width=width, height=40, force_terminal=True, legacy_windows=False, color_system="truecolor")
    box = welcome.Welcome(console, ai, past)
    box.ready = True
    console.print(box)
    lines = re.sub(r"\x1b\[[0-9;]*m", "", console.file.getvalue()).splitlines()
    assert max(map(len, lines)) <= width
    return "\n".join(lines)


def test_welcome():
    text = show_welcome(100, past=["dt snom", "weak ghost", "/raw", "dt  snom", "learn snom, surf", "exit", "quit()"])
    assert all(words in text for words in ("marnie's repl", "hi hi! <3", "▀", "try these", "tip: "))
    recent = [text.index(line) for line in ("learn snom, surf", "dt snom", "weak ghost")]
    assert recent == sorted(recent) and text.count("dt snom") == 1 and "/raw │" not in text and "exit" not in text
    assert "nothing yet" in show_welcome(100)
    assert "real money" in show_welcome(100, ai=True)


def test_past_commands_match_what_the_input_box_saves(monkeypatch, tmp_path):
    monkeypatch.setattr(app.Path, "home", lambda: tmp_path)
    assert app.past_commands() == []
    history = FileHistory(str(tmp_path / app.HISTORY_FILE))
    for line in ("dt flabébé", "pick a\npick b"): history.store_string(line)
    assert app.past_commands() == ["dt flabébé", "pick a", "pick b"]


def test_welcome_fits_any_window(monkeypatch):
    long = ["learn gen4, pikachu, " + "surf, " * 30]
    assert "try these" in show_welcome(welcome.TWO_COLUMNS, past=long)
    for width in (welcome.TWO_COLUMNS - 1, 50, 34):
        text = show_welcome(width, past=long)
        assert "▀" in text and "try these" not in text
    for tip in welcome.TIPS:
        monkeypatch.setattr(welcome, "TIPS", (tip,))
        for past in ([], long): assert len(show_welcome(100, past=past).splitlines()) == welcome.HEIGHT


# Mochi

def test_sleeping_mochi():
    naps = [mascot.sleeping(number / 20) for number in range(80)]
    for rows in (*naps, mascot.portrait()):
        assert len(rows) % 2 == 0 and len({len(row) for row in rows}) == 1
        assert set("".join(rows)) <= set(mascot.COLORS) | {"."}
    assert {(len(rows), len(rows[0])) for rows in naps} == {(mascot.HEIGHT, mascot.WIDTH)}
    assert len(set(map(tuple, naps))) > 4


def test_mochi_is_symmetrical():
    shape = [["." if letter == "." else "e" if letter == "e" else "x" for letter in row] for row in mascot.portrait()]
    assert all(row == row[::-1] for row in shape)


@pytest.mark.parametrize("typed", [True, False])
def test_loading_never_waits_longer_than_it_has_to(monkeypatch, typed):
    monkeypatch.setattr(app.time, "sleep", lambda seconds: pytest.fail("the loading screen waited for no reason"))
    monkeypatch.setattr(app, "TypedInput", lambda names, hint: None)
    console = Console(file=io.StringIO(), width=90, height=40, color_system="truecolor", force_terminal=True)
    box = welcome.Welcome(console)
    assert isinstance(app.load(console, False, typed, box), app.Repl)
    text = console.file.getvalue()
    assert box.ready and "loading..." in text and "hi hi! <3" in text and text.index("loading...") < text.index("hi hi! <3")


# Text

def test_markdown():
    assert look.markdown("**a** ``b`` `c` *d* _e_ \\*f\\* x_y_z 2 * 3 * 4").plain == "a b c d e *f* x_y_z 2 * 3 * 4"
    assert look.markdown("**Leftovers\n**Held").plain == "Leftovers\nHeld"
    assert look.markdown("_Fire_").plain == " Fire "
    assert look.markdown("**at** <t:1798517160:t> `<t:1:t>`").plain == "at monday, december 28, 2026 at 11:06 pm new york time <t:1:t>"


def test_type_lists():
    assert look.read_types("Fire, **Ice**", "Weaknesses") == [("Fire", ""), ("Ice", " x4")]
    assert look.read_types("Fire / Flying") == [("Fire", ""), ("Flying", "")]
    assert look.read_types("Fire, Sword") is None and look.read_types("None") is None


# Suggestions

def suggest(text: str, ai: bool = False) -> list[str]:
    names = terminal_bot.POKEMON_COMMANDS + terminal_bot.REPL_VERSIONS + (terminal_bot.AI_COMMANDS if ai else ())
    return [completion.text for completion in suggestions.Suggestions(names).suggest(text)]


def test_command_suggestions():
    assert suggest("d") == ["dt", "dex", "ds"]
    assert suggest("!de") == ["!dex"]
    assert suggest("/r") == ["/raw", "/reload"]
    assert "ask" not in suggest("as") and suggest("as", ai=True)[0] == "ask"


@pytest.mark.parametrize("typed, expected", [
    ("dt morpeko-f", "morpeko-full-belly"), ("!dex ice sca", "ice-scales"), ("sprite snor", "snorlax"), ("weak fir", "fire"),
    ("weak fire/fly", "flying"), ("coverage ice, earthq", "earthquake"), ("learn pika", "pikachu"), ("learn gen4, pika", "pikachu"), ("learn pikachu, sur", "surf"),
    ("ds fire, volt sw", "volt switch"), ("ds !wat", "water"), ("compare snom, frosm", "frosmoth"), ("ms fire, prio", "priority"), ("ms garcho", "garchomp"), ("/raw dt snor", "snorlax"),
])
def test_query_suggestions(typed, expected):
    assert suggest(typed)[0] == expected


def test_recently_used_names_come_first():
    history = InMemoryHistory(["dt snom", "learn snorlax, surf", "ds volt switch"])
    list_ = suggestions.Suggestions(terminal_bot.POKEMON_COMMANDS, history)
    history._loaded_strings, history._loaded = ["ds volt switch", "learn snorlax, surf", "dt snom"], True
    first = lambda text: [completion.text for completion in list_.suggest(text)][:2]
    assert first("dt sn") == ["snorlax", "snom"]
    assert first("ds v")[0] == "volt switch"
    assert suggest("dt sn")[:2] != ["snorlax", "snom"]


def test_bare_names_are_suggested():
    assert suggest("sno")[:3] == ["snorlax", "snorunt", "snover"] and "snom" in suggest("sno")
    assert suggest("we")[0] == "weak"
    assert "clear-smog" in suggest("clear sm")
    assert suggest("fire/wat") == ["water"]
    assert "snom" not in suggest("!sno") + suggest("/raw sno")


def test_no_suggestions_where_none_fit():
    assert suggest("dt ") == [] and suggest("pick a") == [] and suggest("nope a") == [] and suggest("sprite surf") == []


# Typing

def press(keys: str, **options) -> str:
    with create_pipe_input() as typed, create_app_session(input=typed, output=DummyOutput()):
        typed.send_text(keys)
        return asyncio.run(input_box.build(lambda: "hint", input=typed, output=DummyOutput(), **options).run_async())


def test_typing_and_past_commands():
    history = InMemoryHistory(["dt snom", "weak fire"])
    assert press("dt morpeko\r", history=history) == "dt morpeko"
    assert list(history.load_history_strings())[0] == "dt morpeko"


@pytest.mark.parametrize("keys, error", [("\x03", KeyboardInterrupt), ("\x04", EOFError), ("dt\x03\x03", KeyboardInterrupt)])
def test_ctrl_c_and_ctrl_d(keys, error):
    with pytest.raises(error): press(keys)


def test_ctrl_c_clears_the_line_first():
    assert press("dt snom\x03weak fire\r") == "weak fire"
    with pytest.raises(KeyboardInterrupt): press("pika\x03", ctrl_c_clears=False)


def test_pasted_lines_stay_separate():
    assert press("\x1b[200~pick c\npick d\x1b[201~\r").splitlines() == ["pick c", "pick d"]


def press_with_menu(*keys: str) -> str:
    '''Presses keys once the suggestions for "dt snorl" are open.'''

    async def go():
        with create_pipe_input() as typed, create_app_session(input=typed, output=DummyOutput()):
            box = input_box.build(lambda: "", completer=suggestions.Suggestions(("dt",)), history=InMemoryHistory(["weak fire"]),
                                  input=typed, output=DummyOutput())
            running = asyncio.create_task(box.run_async())
            await asyncio.sleep(0.1)
            typed.send_text("dt snorl")
            for _ in range(100):
                await asyncio.sleep(0.02)
                if box.current_buffer.complete_state: break
            assert box.current_buffer.complete_state
            for key in keys:
                typed.send_text(key)
                await asyncio.sleep(0.7 if key == "\x1b" else 0.1)
            open_now = box.current_buffer.complete_state is not None
            typed.send_text("\r")
            return await running, open_now

    return asyncio.run(go())


def test_keys_while_suggestions_are_open():
    assert press_with_menu("\t") == ("dt snorlax", True)
    assert press_with_menu("\x1b") == ("dt snorl", False)
    assert press_with_menu("\x1b[A") == ("weak fire", False)


def test_ctrl_d_does_nothing_while_typing():
    assert press("dt\x04 snom\r") == "dt snom"


def test_piped_input(monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("\ufeffdt snom\n\n"))
    lines = app.PlainInput()
    assert asyncio.run(lines.ask()) == "dt snom"
    assert asyncio.run(lines.ask()) == ""
    with pytest.raises(EOFError): asyncio.run(lines.ask())


# Starting

def start(monkeypatch, codes: list[int], terminal: bool = False) -> tuple[int, list]:
    calls = []
    monkeypatch.setattr(launcher.signal, "signal", lambda *args: None)
    monkeypatch.setattr(launcher.subprocess, "call", lambda command: calls.append(command[3:]) or codes.pop(0))
    monkeypatch.setattr(launcher.sys, "argv", ["repl", "--ai"])
    monkeypatch.setattr(launcher.sys, "stdin", type("In", (), {"isatty": lambda self: terminal})())
    return launcher.main(), calls


def test_reload_starts_again(monkeypatch):
    assert start(monkeypatch, [launcher.RELOAD, 0]) == (0, [["--ai"], ["--ai", "--reloaded"]])


def test_reload_keeps_the_timer(repl, monkeypatch):
    repl.run("/time", "/reload")
    assert repl.code == launcher.RELOAD_TIMING
    assert start(monkeypatch, [launcher.RELOAD_TIMING, launcher.RELOAD, 0])[1] == [
        ["--ai"], ["--ai", "--reloaded", "--timing"], ["--ai", "--reloaded"]]


def test_a_broken_reload_can_be_fixed(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda text: "")
    assert start(monkeypatch, [launcher.RELOAD, 1, 0], terminal=True)[0] == 0
    assert start(monkeypatch, [1], terminal=True)[0] == 1


def test_missing_packages_are_explained(monkeypatch, capsys):
    monkeypatch.setattr(launcher, "PACKAGES", ("rich", "not_a_package"))
    assert launcher.main() == 1
    assert "pip install -r requirements-dev.txt" in capsys.readouterr().out
