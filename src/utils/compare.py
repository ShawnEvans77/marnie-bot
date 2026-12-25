'''The logic behind !compare: reading which two Pokemon to compare, the stat table, and the picture of both.'''

from ..constants.output import dex as d
from . import dex
from .fetcher import Fetcher
from io import BytesIO
from PIL import Image, ImageDraw
import re

SEPARATORS = re.compile(r"\s*[,/]\s*|\s+(?:vs\.?|versus|and)\s+", re.IGNORECASE)
BAR_WIDTH = 6
STAT_LABELS = ("HP", "ATK", "DEF", "SPA", "SPD", "SPE")

PICTURE_SIZE = (800, 400)
SLANT = 60      # how far the line between the two halves leans
ART_SIZE = 350


def split_names(query: str) -> list[str]:
    '''Splits a query into Pokemon names at commas, slashes, "vs", or "and". Without any of those,
    "garchomp dragonite" still works if both halves are exactly Pokemon and the whole isn't one.'''

    names = [name for name in SEPARATORS.split(query.strip()) if name]
    if len(names) != 1: return names

    def known(words: list[str]) -> bool:
        name, fuzzy = Fetcher.pokemon_name(" ".join(words))
        return name is not None and not fuzzy

    words = names[0].split()
    if len(words) < 2 or len(words) > 8 or known(words): return names

    for end in range(1, len(words)):
        if known(words[:end]) and known(words[end:]): return [" ".join(words[:end]), " ".join(words[end:])]

    return names


def stat_table(first: dict, second: dict) -> str | None:
    '''Both Pokemon's base stats, with bars that grow out from the middle and an arrow pointing at the
    higher one. Returns None unless both have all six stats.'''

    left, right = dex.stats(first), dex.stats(second)
    if not left or not right: return None

    # The highest stat of the two is a full bar, so the differences are as easy to see as they can be.
    highest = max(*left, *right, 1)

    def bar(value: int | float) -> int:
        return max(round(value / highest * BAR_WIDTH), 1) if value > 0 else 0

    def middle(label: str, a: int | float, b: int | float) -> str:
        return f"{'<' if a > b else ' '} {label:<3} {'>' if b > a else ' '}"

    lines = [
        f"{a:>3} {d.bar_empty * (BAR_WIDTH - bar(a))}{d.bar_full * bar(a)} {middle(label, a, b)} "
        f"{d.bar_full * bar(b)}{d.bar_empty * (BAR_WIDTH - bar(b))} {b:>3}"
        for label, a, b in zip(STAT_LABELS, left, right)
    ]

    # The totals sit next to the label, because a bar for them would be on a different scale.
    a, b = sum(left), sum(right)
    lines.append(f"{a:>{BAR_WIDTH + 4}} {middle('BST', a, b)} {b}")

    return "\n".join(lines)


def speed_line(first_name: str, second_name: str, first: dict, second: dict) -> str | None:
    '''Which Pokemon has the higher base speed, and by how much.'''

    left, right = dex.stats(first), dex.stats(second)
    if not left or not right: return None

    gap = left[-1] - right[-1]
    if gap == 0: return "same base speed... it's a speed tie!"

    return f"**{first_name if gap > 0 else second_name}** is faster by {abs(gap)} base speed!"


def draw(first: bytes, second: bytes, colors: tuple[int, int]) -> bytes:
    '''Draws two Pokemon side by side as a PNG, each on its own type's color. Raises an OSError if either
    picture can't be read, or a ValueError if one is empty.'''

    width, height = PICTURE_SIZE
    scale = 2  # Drawn twice as big and shrunk, so the slanted line comes out smooth.
    top, bottom = (width + SLANT) / 2 * scale, (width - SLANT) / 2 * scale

    canvas = Image.new("RGB", (width * scale, height * scale), f"#{colors[0]:06x}")
    pen = ImageDraw.Draw(canvas)
    pen.polygon([(top, 0), (width * scale, 0), (width * scale, height * scale), (bottom, height * scale)], fill=f"#{colors[1]:06x}")
    pen.line([(top, 0), (bottom, height * scale)], fill="white", width=8 * scale)
    canvas = canvas.resize(PICTURE_SIZE, Image.Resampling.LANCZOS).convert("RGBA")

    for picture, center in ((first, width // 4), (second, width * 3 // 4)):
        art = Image.open(BytesIO(picture)).convert("RGBA")
        bounds = art.getchannel("A").getbbox()
        if bounds is None: raise ValueError("the picture is empty")

        art = art.crop(bounds)
        size = min(ART_SIZE / art.width, ART_SIZE / art.height)
        # A small sprite keeps its hard pixels when it's made bigger.
        method = Image.Resampling.NEAREST if size > 2 else Image.Resampling.LANCZOS
        art = art.resize((max(1, round(art.width * size)), max(1, round(art.height * size))), method)
        canvas.alpha_composite(art, (center - art.width // 2, (height - art.height) // 2))

    output = BytesIO()
    canvas.convert("RGB").save(output, format="PNG")
    return output.getvalue()
