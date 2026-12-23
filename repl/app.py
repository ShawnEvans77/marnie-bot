'''Marnie's REPL: her commands in a terminal, plus a few slash commands for working on her.
Start it with py -m repl.repl, which also makes /reload work.'''

from .look import DIM, MAX_WIDTH, PINK, SOFT, TEXT, body, bubble, card, markdown
from .repl import RELOAD, RELOAD_TIMING
from .welcome import HEIGHT, Welcome
from pathlib import Path
from rich import box
from rich.console import Console, Group
from rich.highlighter import JSONHighlighter
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text
import argparse, asyncio, json, os, sys, time

HISTORY_FILE = ".marnie_repl_history"
MESSAGE_LIMIT = 2000
EMBED_LIMIT = 6000
JSON_LINES = 40
GOODBYE = "bye bye! <3"
LEAVE = ("exit", "quit", "exit()", "quit()")
CLEAR = ("clear", "cls")


class PlainInput:
    '''Reads lines without prompt_toolkit, for when commands are piped in or the output goes to a file.'''

    async def ask(self) -> str:
        return self.read()

    async def guess(self, seconds: float) -> str:
        return self.read()

    @staticmethod
    def read() -> str:
        line = sys.stdin.readline()
        if not line: raise EOFError
        return line.lstrip("\ufeff").strip()


class TypedInput:
    '''Reads lines from the input box, and keeps past commands in a file in your home folder.'''

    def __init__(self, names, hint):
        from .input_box import build
        from .suggestions import Suggestions
        from prompt_toolkit.history import FileHistory

        self.build = build
        self.hint = hint
        self.history = FileHistory(str(Path.home() / HISTORY_FILE))
        self.suggestions = Suggestions(names, self.history)

    async def ask(self) -> str:
        return (await self.build(self.hint, completer=self.suggestions, history=self.history).run_async()).strip()

    async def guess(self, seconds: float) -> str:
        '''Waits for one guess, with no suggestions or history. Raises TimeoutError when the time is up.'''

        deadline = time.monotonic() + seconds

        def hint() -> str:
            return f"  {max(0, round(deadline - time.monotonic()))} seconds left · ctrl+c to give up"

        return (await asyncio.wait_for(self.build(hint, mark="who? ", refresh_interval=0.5, ctrl_c_clears=False).run_async(), seconds)).strip()


class Repl:
    def __init__(self, console: Console, ai: bool = False, typed: bool = False):
        # These load pandas and discord.py, which takes a second or two.
        from . import names, suggestions, terminal_bot

        self.console = console
        self.ai = ai
        self.known = names
        self.suggestions = suggestions
        self.commands = terminal_bot
        self.bot = terminal_bot.TerminalBot(ai)
        self.names = self.bot.names + terminal_bot.REPL_VERSIONS
        self.input = TypedInput(self.names, self.hint) if typed else PlainInput()
        self.timing = False
        self.last = None
        self.slash = {"raw": self.raw, "json": self.json, "time": self.toggle_time, "clear": self.clear}

    @property
    def width(self) -> int:
        return min(self.console.width, MAX_WIDTH)

    def hint(self) -> str:
        hints = ["tab to finish a word", "↑ for past commands", "help", "ctrl+d to leave"]
        if self.timing: hints.append("timer on")
        if self.ai: hints.append("ai on")
        # In a narrow window the first ones go, so how to leave is always there.
        while len(hints) > 1 and len(" · ".join(hints)) + 2 >= self.console.width: hints.pop(0)
        return "  " + " · ".join(hints)

    # Talking

    def say(self, text: str):
        self.console.print(bubble(body(text)), width=self.width)

    def show(self, message):
        '''Shows one of her messages: its text, its embed, and its picture.'''

        if message.content: self.say(message.content)
        if message.embed: self.console.print(card(message.embed, self.width, self.thumbnail(message.embed)))
        if message.file: self.show_picture(message.file, message.file_name)

    def show_picture(self, picture: bytes, name: str | None = None):
        from . import pictures

        if self.console.color_system is None:
            self.say(f"this is a picture ({name or 'no name'}), but i can't draw without colors...")
            return
        try:
            drawing = pictures.draw(picture, min(self.width - 4, 64), max(8, min(self.console.height - 6, 32)))
        except OSError:
            self.say("sorry, i couldn't open that picture...")
            return
        self.console.print(bubble(Group(drawing, Text(name, DIM)) if name else drawing))

    def thumbnail(self, embed) -> bytes | None:
        '''Downloads the picture on a card. The card is shown without one if that fails.
        Pokemon get their sprite, because the official art turns to mush when it's this small.'''

        import requests
        from .look import PICTURE_CARD_WIDTH
        from src.utils import dex

        if not embed.thumbnail.url or self.console.color_system is None or self.width < PICTURE_CARD_WIDTH:
            return None

        url = embed.thumbnail.url
        for response in self.last.responses if self.last else ():
            try:
                data = response.json()
            except ValueError:
                continue
            if dex.art_url(data) == url: url = dex.sprite_url(data) or url

        try:
            with self.waiting("marnie is drawing..."):
                response = requests.get(url, timeout=10)
                response.raise_for_status()
            return response.content
        except requests.RequestException:
            return None

    def waiting(self, text: str):
        return self.console.status(Text(text, SOFT), spinner="hearts", spinner_style=PINK)

    # Commands

    def parse(self, line: str) -> tuple[str, str]:
        '''Splits a line into its command and the rest. The "!" is optional.'''

        name, _, query = line.strip().partition(" ")
        name = name.lower()
        if name == "/quit": name = "/exit"
        # Only on their own, because "clear smog" is a move.
        if not query.strip():
            if name in LEAVE: name = "/exit"
            if name in CLEAR: name = "/clear"
        if name in ("?", "/?"): name = "help"
        # "/dt" means "!dt", unless it is a slash command.
        if name.startswith("/") and name[1:] not in self.suggestions.SLASH_COMMANDS: name = name[1:]
        return name.lstrip("!"), query.strip()

    async def handle(self, line: str) -> int | None:
        '''Runs one line. Returns an exit code if the REPL should stop.'''

        name, query = self.parse(line)
        if not name: return None

        # Names that start with a command's name, like "weak armor" and "shiny stone".
        if query and line.strip()[0] not in "!/" and self.known.is_name(line):
            await self.answer("dt", line.strip())
            return None

        if name == "/exit":
            self.say(GOODBYE)
            return 0
        if name == "/reload":
            self.say("one sec, getting your changes...")
            return RELOAD_TIMING if self.timing else RELOAD
        if name.startswith("/"):
            await self.slash[name[1:]](query)
        elif name == "help":
            self.help(query)
            self.last = None
        elif name == "wtp":
            self.last = None
            await self.wtp()
        elif name in self.bot.names:
            await self.answer(name, query)
        else:
            await self.without_command(name, line.strip())
        return None

    async def without_command(self, name: str, line: str):
        '''Answers a line that doesn't start with a command.'''

        first = line.split()[0]
        if self.known.is_name(line): await self.answer("dt", line)
        elif types := self.known.as_types(line): await self.answer("weak", types)
        elif name in LEAVE + CLEAR: self.say(f"if you mean the command, type just ``{name}``!")
        elif self.known.is_name(first): self.say(f"what about {first}? try ``dt {first}`` or ``weak {first}``!")
        else: self.say(self.cant_run(name, line))

    async def answer(self, name: str, query: str):
        await self.run(name, query)
        for message in self.last.messages: self.show(message)
        if self.timing: self.show_time()

    async def run(self, name: str, query: str):
        '''Runs one of her commands and remembers the answer for /raw and /json.'''

        # If this one fails, /raw shouldn't show the one before it.
        self.last = None
        with self.waiting("marnie is thinking..." if name in self.commands.AI_COMMANDS else "marnie is looking..."):
            self.last = await self.bot.run(name, query)

    def cant_run(self, name: str, line: str = "") -> str:
        '''What she says about a command that doesn't work here. line is everything that was typed, in case
        it is a pokemon with a typo.'''

        from src.utils.text import shorten
        from thefuzz import fuzz

        if name in self.commands.AI_COMMANDS:
            return f"``!{name}`` costs real money, so it's off. start me with ``py -m repl.repl --ai`` to use it!"
        if name in self.commands.NEEDS_SERVER:
            return f"``!{name}`` needs a discord server, so it doesn't work in here..."
        if name in self.commands.NEEDS_RUNNING_BOT:
            return f"``!{name}`` is about the real bot, and i'm just a terminal..."

        close = max(self.names, key=lambda known: fuzz.ratio(name, known))
        score = fuzz.ratio(name, close)
        found, found_score = self.known.close_name(line)
        if found_score > score: hint = f"did you mean ``dt {found}``?"
        elif score >= 60: hint = f"did you mean ``!{close}``?"
        else: hint = "type ``help`` to see what i can do!"
        return f"i don't know the command \"{shorten(name, 40)}\"... {hint}"

    def help(self, query: str = ""):
        '''Lists every command that works here, or explains one of them.'''

        about = self.suggestions
        name = query.lower().lstrip("!/")

        if name in about.SLASH_COMMANDS:
            self.say(f"``/{name}`` {about.SLASH_COMMANDS[name]}")
        elif name in self.names:
            self.say(f"``!{name}`` {about.DESCRIPTIONS[name]}")
        elif name:
            self.say(self.cant_run(name))
        else:
            table = Table.grid(padding=(0, 2))
            table.add_column(style=f"bold {PINK}", no_wrap=True)
            table.add_column()
            for command in self.names: table.add_row(f"!{command}", markdown(about.summary(command)))
            table.add_row()
            for command, text in about.SLASH_COMMANDS.items(): table.add_row(f"/{command}", text)
            table.add_row()
            table.add_row("", Text("the ! is optional. try \"help ds\" for more about one command.", DIM))
            self.console.print(Panel(
                table, title=Text("what i can do in here", f"bold {SOFT}"), title_align="left",
                border_style=PINK, box=box.ROUNDED, padding=(1, 2), width=self.width,
            ))

    async def wtp(self):
        '''A round of who's that pokemon. In Discord this waits for messages, so it is written again here.'''

        from src.constants.output import limits
        from src.utils import wtp_round

        with self.waiting("marnie is hiding a pokemon..."):
            game = await wtp_round.fetch_round()
        if game is None:
            self.say("sorry, i couldn't find a pokemon to show right now... try ``!wtp`` again in a bit?")
            return

        self.show_picture(game["silhouette"])
        self.say(f"**who's that pokemon?** type its name! you have {limits.wtp_seconds} seconds.")

        deadline = time.monotonic() + limits.wtp_seconds
        ending = "time's up! it's"
        while (left := deadline - time.monotonic()) > 0:
            try:
                guess = await self.input.guess(left)
            except TimeoutError:
                break
            except (EOFError, KeyboardInterrupt):
                ending = "aw, giving up? it's"
                break
            if time.monotonic() > deadline: break
            if wtp_round.guess_matches(guess, game):
                ending = "you got it! it's"
                break
            if guess: self.say("nope, not that one... keep going!")

        self.show_picture(game["reveal"])
        self.say(f"{ending} **{game['name']}**!")

    # Slash commands

    async def run_first(self, query: str) -> bool:
        '''Lets "/raw dt snom" run a command first. Returns whether there is an answer to look at.'''

        name, rest = self.parse(query)
        if name in self.bot.names: await self.run(name, rest)
        if self.last is None: self.say("there's nothing to show yet... run a command first, like ``dt morpeko``!")
        return self.last is not None

    async def raw(self, query: str):
        '''Prints each message exactly as Discord would get it.'''

        if query and self.parse(query)[0] not in self.bot.names:
            self.say("``/raw`` shows your last command, or you can give it one, like ``/raw dt morpeko``.")
            return
        if not await self.run_first(query): return

        messages = self.last.messages
        for number, message in enumerate(messages, start=1):
            self.heading(f"message {number} of {len(messages)}")
            if message.content is not None:
                self.exactly(message.content)
                self.count(len(message.content), MESSAGE_LIMIT)
            if message.embed:
                self.exactly(json.dumps(message.embed.to_dict(), indent=2, ensure_ascii=False))
                self.count(len(message.embed), EMBED_LIMIT, "characters of embed text")
            if message.file:
                self.note(f"{message.file_name}, {len(message.file):,} bytes")

    async def json(self, query: str):
        '''Prints what PokeAPI sent. The query can be a command to run, the number of a request, a key
        like "stats" or "sprites.other", and "all" to not cut it short.'''

        is_command = self.parse(query)[0] in self.bot.names
        if not await self.run_first(query): return

        responses = self.last.responses
        if not responses:
            self.say("that one didn't ask pokeapi for anything!")
            return

        number, path, full = 1, None, False
        for word in [] if is_command else query.split():
            if word.lower() == "all": full = True
            elif word.isdecimal(): number = int(word)
            else: path = word
        if not 1 <= number <= len(responses):
            self.say(f"i only have {len(responses)} of those... try ``/json 1``.")
            return

        response = responses[number - 1]
        try:
            data = response.json()
        except ValueError:
            data = response.text

        for key in path.split(".") if path else ():
            try:
                data = data[int(key)] if isinstance(data, list) else data[key]
            except (KeyError, IndexError, ValueError, TypeError):
                self.say(f"there's no ``{path}`` in there...")
                return

        self.heading(f"{number} of {len(responses)} · {response.status_code} · {response.url}")
        lines = json.dumps(data, indent=2, ensure_ascii=False).split("\n")
        shown = lines if full else lines[:JSON_LINES]
        self.console.print(JSONHighlighter()("\n".join(shown)), soft_wrap=True)

        hints = []
        if len(shown) < len(lines): hints.append(f"{len(lines) - len(shown):,} more lines, see them with /json all")
        if len(responses) > 1: hints.append(f"/json 1 to {len(responses)} for each request")
        if isinstance(data, dict) and not path: hints.append("/json stats for just one key" if "stats" in data else "/json name for just one key")
        if hints: self.note(" · ".join(hints))

    async def toggle_time(self, query: str):
        self.timing = not self.timing
        self.say("okay, i'll time every command!" if self.timing else "okay, no more timing!")

    async def clear(self, query: str):
        self.console.clear()

    def heading(self, text: str):
        self.console.rule(Text(text, SOFT, overflow="ellipsis"), align="left", style=DIM)

    def note(self, text: str, style: str = DIM):
        '''A small grey line. The style is on the text, because the console's own style wins over print's.'''

        self.console.print(Text(text, style))

    def exactly(self, text: str):
        '''Prints text untouched: no markdown, and no line breaks of its own, so it can be copied.'''

        self.console.print(Text(text), soft_wrap=True)

    def count(self, length: int, limit: int, unit: str = "characters"):
        self.note(f"{length:,} / {limit:,} {unit}", DIM if length <= limit else "bold red")

    def show_time(self):
        requests = len(self.last.responses)
        asked = f" · {requests} pokeapi request{'' if requests == 1 else 's'}" if requests else ""
        self.note(f"  took {self.last.seconds:.2f} seconds{asked}")


def past_commands() -> list[str]:
    '''Past commands, with the newest one last. This reads prompt_toolkit's file without its help, because
    importing it would keep the welcome box waiting. Commands are the lines that start with a +.'''

    try:
        lines = (Path.home() / HISTORY_FILE).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    return [line[1:] for line in lines if line.startswith("+")]


def load(console: Console, ai: bool, typed: bool, welcome: Welcome | None) -> Repl:
    '''Loads everything, and shows the welcome box unless it's None. Mochi naps in it until the loading
    is done, if it's a real window with colors and enough room.'''

    if welcome and typed and console.color_system is not None and console.height > HEIGHT + 2:
        with Live(welcome, console=console, refresh_per_second=15):
            repl = Repl(console, ai, typed)
            welcome.ready = True
        return repl

    with console.status(Text("loading...", SOFT), spinner="hearts", spinner_style=PINK):
        repl = Repl(console, ai, typed)
    if welcome:
        welcome.ready = True
        console.print(welcome)
    return repl


def loop(repl: Repl, runner: asyncio.Runner) -> int:
    '''Reads and runs lines until it's time to stop. Nothing that goes wrong in a command ends the REPL.'''

    while True:
        try:
            line = runner.run(repl.input.ask())
        except KeyboardInterrupt:
            repl.say("wanna leave? press ctrl+d, or type ``exit`` <3")
            repl.console.print()
            continue
        except EOFError:
            repl.say(GOODBYE)
            return 0

        # Pasting can put several commands in one go, one on each line.
        commands = [command.strip() for command in line.splitlines() if command.strip()]
        if not commands: repl.console.print()
        for number, command in enumerate(commands, start=1):
            if len(commands) > 1: repl.console.print(Text.assemble(("> ", f"bold {PINK}"), command))
            try:
                code = runner.run(repl.handle(command))
                if code is not None: return code
            except KeyboardInterrupt:
                skipped = len(commands) - number
                repl.say(f"okay, i stopped! i skipped the other {skipped} too." if skipped else "okay, i stopped!")
                break
            except Exception:
                repl.say("oh no, something broke... here's what happened:")
                repl.console.print_exception()
            finally:
                repl.console.print()


def main():
    parser = argparse.ArgumentParser(prog="py -m repl.repl", description="marnie's commands in your terminal <3")
    parser.add_argument("--ai", action="store_true", help="turn on !ask and !explain, which use your Claude API key and cost money")
    parser.add_argument("--reloaded", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--timing", action="store_true", help=argparse.SUPPRESS)
    options = parser.parse_args()

    # Windows can still default to an old encoding that has no hearts in it.
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")

    # Mochi and the pictures are made of colors, so this setting would turn them into stripes.
    os.environ.pop("NO_COLOR", None)

    console = Console(highlight=False, style=TEXT)
    typed = sys.stdin.isatty() and sys.stdout.isatty()

    welcome = None if options.reloaded else Welcome(console, options.ai, past_commands() if typed else [])
    repl = load(console, options.ai, typed, welcome)
    repl.timing = options.timing

    with asyncio.Runner() as runner:
        runner.run(repl.bot.start())
        try:
            if options.reloaded: repl.say("i'm back, with your changes! <3")
            console.print()
            code = loop(repl, runner)
        finally:
            runner.run(repl.bot.close())

        # A lookup that was stopped with Ctrl+C can still be waiting for PokeAPI in its thread, and Python
        # would wait up to 20 seconds for it. Everything is already closed, so this leaves right away.
        sys.stdout.flush()
        os._exit(code)


if __name__ == "__main__":
    main()
