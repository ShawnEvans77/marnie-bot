'''How the REPL looks: her colors, Discord's markdown drawn in a terminal, and embeds as cards.'''

from src.constants.output import dex as d
from rich import box
from rich.console import Group
from rich.measure import Measurement
from rich.panel import Panel
from rich.spinner import SPINNERS
from rich.table import Table
from rich.text import Text
from src.utils.times import TIMESTAMP, timestamps_to_words
from . import pictures
import re

PINK = "#ff76aa"
SOFT = "#ffb3d1"
DIM = "#9a8791"
TEXT = "#e6dce1"  # set on purpose, because some themes make plain text a bright color
MAX_WIDTH = 100

# How wide a card has to be to fit a picture beside its text, and how big that picture is.
PICTURE_CARD_WIDTH = 72
PICTURE_SIZE = (32, 18)

SPINNERS["hearts"] = {"interval": 160, "frames": ["·", "♡", "♥", "♡"]}

MARKDOWN = re.compile(
    r"\\(?P<escaped>[^\w\s])"
    r"|```(?:\w*\n)?(?P<block>.*?)```"
    r"|``(?P<code>.+?)``"
    r"|`(?P<short_code>[^`\n]+)`"
    rf"|(?P<time>{TIMESTAMP.pattern})"
    r"|\*\*(?P<bold>.+?)\*\*"
    r"|\*(?=\S)(?P<star>[^*\n]+?)(?<=\S)\*"
    r"|(?<!\w)_(?=\S)(?P<under>[^_\n]+?)(?<=\S)_(?!\w)",
    re.DOTALL,
)
TYPE_LINE = re.compile(r"\*\*(\w+):\*\* (.+)")
STAT_LINE = re.compile(r"(.+?)\s+(\d+) ([█░]+)")
RULE = re.compile(r"-{10,}")


def hex_color(value: int) -> str:
    return f"#{value:06x}"


def chip(name: str, note: str = "") -> Text:
    '''A type's name on its own color, with black or white text, whichever is easier to read.'''

    value = d.type_colors[name.lower()]
    red, green, blue = value >> 16, value >> 8 & 255, value & 255
    text_color = "#1d1519" if red * 0.299 + green * 0.587 + blue * 0.114 > 135 else "#ffffff"
    return Text(f" {name}{note} ", f"bold {text_color} on {hex_color(value)}")


class Chips:
    '''Type chips that wrap between chips, never inside one.'''

    def __init__(self, names: list[tuple[str, str]], label: str | None = None):
        self.pieces = ([Text(label, f"bold {SOFT}")] if label else []) + [chip(*name) for name in names]

    def __rich_measure__(self, console, options) -> Measurement:
        widths = [piece.cell_len for piece in self.pieces]
        return Measurement(max(widths), sum(widths) + len(widths) - 1).with_maximum(options.max_width)

    def __rich_console__(self, console, options):
        line = Text(no_wrap=True)
        for piece in self.pieces:
            if line.cell_len and line.cell_len + 1 + piece.cell_len > options.max_width:
                yield line
                line = Text(no_wrap=True)
            if line.cell_len: line.append(" ")
            line.append_text(piece)
        yield line


def read_types(text: str, label: str = "") -> list[tuple[str, str]] | None:
    '''Reads a list like "Fire, **Ice**" or "Fire / Flying" as types. Returns None if anything in it isn't
    a type. !weak puts double weaknesses and double resistances in bold, so those say x4 or x1/4.'''

    names = []
    for part in re.split(r", | / ", text.strip()):
        name = part.strip("*")
        if name.lower() not in d.type_colors: return None
        names.append((name, "" if name == part else " x4" if label.lower().startswith("weak") else " x1/4"))
    return names


def markdown(text: str, style: str = "") -> Text:
    '''Discord's markdown as styled text. A type in italics, like the ones in !dt, becomes a chip.
    Timestamps become normal times.'''

    result = Text(style=style)
    end = 0

    for match in MARKDOWN.finditer(text):
        result.append(text[end:match.start()])
        end = match.end()
        kind, inside = match.lastgroup, match[match.lastgroup]

        if kind in ("escaped", "block"):
            result.append(inside)
        elif kind in ("code", "short_code"):
            result.append(inside, f"bold {PINK}")
        elif kind == "time":
            result.append(timestamps_to_words(inside))
        elif kind == "bold":
            piece = markdown(inside)
            piece.stylize(f"bold {SOFT}")
            result.append_text(piece)
        elif inside.lower() in d.type_colors:
            result.append_text(chip(inside))
        else:
            piece = markdown(inside)
            piece.stylize("italic")
            result.append_text(piece)

    result.append(text[end:])
    return result


def stat_color(value: int) -> str:
    for limit, color in ((50, "#ff6b6b"), (80, "#ffa45c"), (100, "#ffd166"), (120, "#8bd672")):
        if value < limit: return color
    return "#4ecdc4"


def stats(block: str) -> Text:
    '''The stat bars from !dex, each colored by how good the stat is.'''

    result = Text(no_wrap=True)
    for number, line in enumerate(block.strip("\n").split("\n")):
        if number: result.append("\n")
        if match := STAT_LINE.fullmatch(line):
            name, value, bar = match.groups()
            filled = bar.rstrip(d.bar_empty)
            result.append(line[:line.index(bar)], "bold")
            result.append(filled, stat_color(int(value)))
            result.append(bar[len(filled):], "#5a4a52")
        else:
            result.append(line, f"bold {SOFT}")
    return result


def body(text: str) -> Group:
    '''A whole message: markdown, with the dashes from !dt drawn as lines and lists of types as chips.'''

    parts, plain = [], []

    def flush():
        if plain: parts.append(markdown("\n".join(plain)))
        plain.clear()

    for line in text.split("\n"):
        types = TYPE_LINE.fullmatch(line)
        names = read_types(types[2], types[1]) if types else None
        if RULE.fullmatch(line):
            flush()
            parts.append(Text("─" * len(line), DIM, no_wrap=True, overflow="crop"))
        elif names:
            flush()
            parts.append(Chips(names, f"{types[1]}:"))
        else:
            plain.append(line)

    flush()
    return Group(*parts)


def bubble(content) -> Table:
    '''Something Marnie says, with a heart in front.'''

    row = Table.grid(padding=(0, 1))
    row.add_column(width=1)
    row.add_column()
    row.add_row(Text("♥", PINK), content)
    return row


def field(name: str, value: str) -> Group:
    if value.startswith("```"):
        content = stats(value.strip("`"))
    elif names := read_types(value, name):
        content = Chips(names)
    else:
        content = markdown(value)
    return Group(Text(name, f"bold {PINK}"), content)


def field_rows(fields: list, columns: int) -> list:
    '''Lays out an embed's fields like Discord does: inline ones side by side, the others on their own.'''

    rows, inline = [], []

    def flush():
        if not inline: return
        grid = Table.grid(padding=(0, 2), expand=True)
        for _ in range(columns): grid.add_column(ratio=1)
        for start in range(0, len(inline), columns):
            if start: grid.add_row()
            grid.add_row(*inline[start:start + columns])
        rows.extend((Text(), grid))
        inline.clear()

    for item in fields:
        if item.inline:
            inline.append(field(item.name, item.value))
        else:
            flush()
            rows.extend((Text(), field(item.name, item.value)))

    flush()
    return rows


def card(embed, width: int, picture: bytes | None = None) -> Panel:
    '''An embed as a card with a border in its color. If there's room, its picture goes beside
    everything down to the first full-width field, which for a Pokemon is its stats.'''

    color = hex_color(embed.color.value) if embed.color else PINK
    drawing = None
    if picture and width >= PICTURE_CARD_WIDTH:
        try:
            drawing = pictures.draw(picture, *PICTURE_SIZE)
        except OSError:
            pass  # A card is still useful without its picture.

    fields = list(embed.fields)
    split = 0
    if drawing:
        split = next((number for number, item in enumerate(fields, start=1) if not item.inline), len(fields))

    top = [markdown(embed.description)] if embed.description else []
    top += field_rows(fields[:split], 2)
    if drawing:
        beside = Table.grid(padding=(0, 2), expand=True)
        beside.add_column(ratio=1)
        beside.add_column(width=PICTURE_SIZE[0], justify="center", vertical="middle")
        beside.add_row(Group(*top), drawing)
        top = [beside]

    return Panel(
        Group(*top, *field_rows(fields[split:], 3 if width >= 60 else 2)),
        title=markdown(embed.title, f"bold {SOFT}") if embed.title else None,
        title_align="left",
        subtitle=Text(embed.footer.text, DIM) if embed.footer.text else None,
        subtitle_align="right",
        border_style=color, box=box.ROUNDED, padding=(1, 2), width=width,
    )
