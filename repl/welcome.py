'''The box at the top when the REPL starts. Mochi naps in it until everything is loaded.'''

from .look import DIM, MAX_WIDTH, PINK, SOFT, TEXT, markdown
from . import mascot
from rich import box
from rich.console import Console, Group
from rich.padding import Padding
from rich.panel import Panel
from rich.rule import Rule
from rich.table import Table
from rich.text import Text
import random, time

LINE = "#7d4a61"  # the lines inside the box
HEIGHT = 14  # with the tip under it
TWO_COLUMNS = 74  # a narrower window only gets Mochi's half
RECENT = 3

# What closes the REPL, and what clears the screen. Neither is worth showing as a recent command.
LEAVE = ("exit", "quit", "exit()", "quit()")
CLEAR = ("clear", "cls")

EXAMPLES = (
    ("dex morpeko", "look up a pokemon"),
    ("weak fire/water", "type matchups"),
    ("wtp", "guess the pokemon"),
)

# One of these is under the box each time, unless AI is on.
TIPS = (
    "``/raw`` shows exactly what discord gets",
    "``/json`` shows what pokeapi sent back",
    "``/json stats.0`` digs into pokeapi's answer",
    "``/reload`` picks up your code changes",
    "``/time`` shows how slow a command is",
    "``help`` lists everything i can do",
    "``help ds`` explains one command",
    "typos are okay, try ``dt mega alakasham``",
    "add ``all`` to ``ds`` to see every result",
    "press ctrl+c to stop a slow command",
    "start me with ``--ai`` to use ``ask`` and ``explain``",
)


def recent_commands(past_commands: list[str]) -> list[str]:
    '''The last few different commands, newest first. past_commands has the newest one last.'''

    lines = (" ".join(line.split()) for line in reversed(past_commands))
    useful = (line for line in lines if line and not line.startswith("/") and line.lower() not in (*LEAVE, *CLEAR, "help", "?"))
    return list(dict.fromkeys(useful))[:RECENT]


class Welcome:
    def __init__(self, console: Console, ai: bool = False, past_commands: list[str] = ()):
        self.console = console
        self.recent = recent_commands(past_commands)
        self.note = "ai is on, and it costs real money!" if ai else f"tip: {random.choice(TIPS)}"
        self.started = time.monotonic()
        self.ready = False

    def left(self) -> Group:
        rows = mascot.portrait() if self.ready else mascot.sleeping(time.monotonic() - self.started)
        words = Text("hi hi! <3", f"bold {TEXT}", justify="center") if self.ready else Text("loading...", DIM, justify="center")
        return Group(words, mascot.draw(rows))

    def right(self) -> Group:
        examples = Table.grid(padding=(0, 2))
        for example, meaning in EXAMPLES: examples.add_row(Text(example, SOFT), Text(meaning, DIM))

        recent = [Text(line, TEXT, no_wrap=True, overflow="ellipsis") for line in self.recent] or [Text("nothing yet", DIM)]
        # Always the same height, so the box is too.
        recent += [Text("")] * (RECENT - len(recent))
        return Group(Text("try these", f"bold {PINK}"), examples, Rule(style=LINE), Text("recent commands", f"bold {PINK}"), *recent)

    def __rich__(self) -> Group:
        width = min(self.console.width, MAX_WIDTH)
        inside = Table.grid(padding=(0, 1))
        inside.add_column(width=mascot.WIDTH)

        if width >= TWO_COLUMNS:
            inside.expand = True
            inside.add_column(width=1)
            inside.add_column(ratio=1)
            left = self.left()
            divider = Text("\n".join("│" * (mascot.HEIGHT // 2 + 2)), LINE)
            inside.add_row(left, divider, self.right())
        else:
            width = min(width, mascot.WIDTH + 4)
            inside.add_row(self.left())

        panel = Panel(inside, title=Text("marnie's repl", f"bold {PINK}"), title_align="left", box=box.ROUNDED, border_style=PINK, width=width)
        return Group(Text(""), panel, Text(""), Padding(markdown(self.note, DIM), (0, 0, 0, 2)))
