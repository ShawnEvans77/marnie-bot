'''The logic behind !coverage: how well do these moves, together, hit every type?

This is a port of Pokemon Showdown's /coverage (in server/chat-commands/info.ts). It reads Showdown's
type charts and moves, converted to JSON by scripts/build_learnsets.py, so it needs no internet.

For each defending type, only the most effective of the moves counts. A query is up to four moves or
attacking types, split by commas, slashes, or plus signs. "gen4" first or last uses that gen's type chart
and moves, and "all" or "table" asks for the table of every type combination.

Types are listed in Showdown's order, which isn't alphabetical in every gen. Left out on purpose:
format names, like "gen4ou" (use "gen4").'''

import re
from dataclasses import dataclass, field
from functools import cache
from io import BytesIO
from PIL import Image, ImageDraw, ImageFont
from ..constants.files import filenames
from . import dexsearch
from .dexsearch import SearchError
from .learn import load_json, to_id
from .text import shorten

GEN = 9
MAX_SOURCES = 4
IMMUNE = -5  # Showdown's number for "nothing hits this type"

THOUSAND_ARROWS_NOTE = "Thousand Arrows has neutral type effectiveness on Flying-type Pokémon if not already smacked down."

# The table's cell and number colors, from Showdown: immune, resisted, super effective, and neutral.
IMMUNE_COLORS = ("#666666", "#000000")
RESIST_COLORS = ("#AA5544", "#660000")
SUPER_COLORS = ("#559955", "#003300")
NEUTRAL_COLORS = ("#6688AA", "#000066")
CELL = (76, 28)


@cache
def data() -> dict:
    '''Each gen's type chart, and its moves: gen 9 has every move, and older gens only what was different.'''

    return load_json(filenames.coverage_json)


@dataclass
class Source:
    '''One attacking type or move.'''

    name: str
    type: str
    move_id: str | None = None
    ignores_immunity: bool = False


@dataclass
class Result:
    '''The best damage multiplier against each type, in Showdown's order. 0 means immune.'''

    gen: int
    sources: list[Source] = field(default_factory=list)
    best: dict[str, float] = field(default_factory=dict)
    show_table: bool = False

    @property
    def title(self) -> str:
        return f"Coverage for {' + '.join(source.name for source in self.sources)}:"


def damage_code(gen: int, attacker: str, defender: str) -> int:
    '''Showdown's damageTaken: 0 is normal damage, 1 is super effective, 2 is resisted, and 3 is immune.'''

    return data()["typecharts"][str(gen)]["damageTaken"][defender].get(attacker, 0)


def effectiveness(gen: int, attacker: str, defender: str) -> int:
    '''1 for super effective, -1 for resisted, and 0 for anything else, even immune.'''

    return {1: 1, 2: -1}.get(damage_code(gen, attacker, defender), 0)


def source_effectiveness(gen: int, source: Source, defender: str) -> int:
    '''effectiveness, with the moves that change it by code (onEffectiveness in Showdown's moves.ts).
    Thousand Arrows has one too, but it does nothing outside of a battle.'''

    if source.move_id == "freezedry" and defender == "Water": return 1

    normal = effectiveness(gen, source.type, defender)
    return normal + effectiveness(gen, "Flying", defender) if source.move_id == "flyingpress" else normal


def is_immune(gen: int, source: Source, *defenders: str) -> bool:
    return not source.ignores_immunity and any(damage_code(gen, source.type, defender) == 3 for defender in defenders)


def multiplier(stages: int) -> float:
    return 0 if stages == IMMUNE else 2.0 ** stages


def read_gen(terms: list[str]) -> int:
    '''Takes a gen, like "gen4", off the start or end of the terms. Without one, it's gen 9.'''

    # Like Showdown, a gen on its own is only looked for at the start.
    for index in (0, -1) if len(terms) > 1 else (0,):
        if terms and (match := re.fullmatch(r"gen([1-9])", to_id(terms[index]))):
            del terms[index]
            return int(match.group(1))

    return GEN


def find_source(gen: int, term: str) -> Source | None:
    '''Reads a type or a move. Returns None for a move that doesn't do damage.'''

    type_name = term.capitalize()
    if type_name in data()["typecharts"][str(gen)]["damageTaken"]: return Source(type_name, type_name)

    move = dexsearch.data().get_move(term)
    if move is None: raise SearchError(f"Type or move '{shorten(term)}' not found.")
    if move["gen"] > gen: raise SearchError(f"Move '{shorten(term)}' is not available in Gen {gen}.")

    moves = data()["moves"]
    details = moves[str(gen)].get(move["id"]) or moves[str(GEN)][move["id"]]
    if not details["damages"]: return None

    return Source(move["name"], details["type"], move["id"], details["ignoresImmunity"])


def coverage(query: str) -> Result:
    '''Works out the best matchup against every type. Raises a SearchError with Showdown's own message.'''

    terms = re.split(r"[,+/]", query)
    if not terms[0].strip(): terms.pop()

    gen = read_gen(terms)
    result = Result(gen)

    for term in map(to_id, terms):
        # Showdown skips the name of the data it's already using, which is "base" for gen 9.
        if term == ("base" if gen == GEN else f"gen{gen}"): continue

        if term in ("table", "all"): result.show_table = True
        elif source := find_source(gen, term): result.sources.append(source)

    if not result.sources: raise SearchError("No moves using a type table for determining damage were specified.")
    if len(result.sources) > MAX_SOURCES: raise SearchError(f"Specify a maximum of {MAX_SOURCES} moves or types.")

    for defender in data()["typecharts"][str(gen)]["types"]:
        stages = [IMMUNE]
        for source in result.sources:
            if source.move_id == "struggle": stages.append(0)
            elif not is_immune(gen, source, defender): stages.append(source_effectiveness(gen, source, defender))
        result.best[defender] = multiplier(max(stages))

    return result


def build_text(result: Result) -> str:
    '''Showdown's answer, as a Discord message.'''

    groups = (
        ("Super Effective", lambda damage: damage > 1),
        ("Neutral", lambda damage: damage == 1),
        ("Resists", lambda damage: 0 < damage < 1),
        ("Immunities", lambda damage: damage == 0),
    )
    lines = [f"**{label}**: {', '.join(name for name, damage in result.best.items() if fits(damage)) or 'None'}" for label, fits in groups]

    return "\n".join([result.title, *lines])


def table(result: Result) -> list[list[float]]:
    '''The best multiplier against every pair of types. A type paired with itself is a pure type.'''

    def cell(first: str, second: str) -> float:
        if first == second: return result.best[first]

        # Like on Showdown, Struggle only counts as typeless outside of the table.
        return multiplier(max([IMMUNE] + [
            source_effectiveness(result.gen, source, first) + source_effectiveness(result.gen, source, second)
            for source in result.sources if not is_immune(result.gen, source, first, second)
        ]))

    return [[cell(first, second) for second in result.best] for first in result.best]


def table_text(result: Result) -> str:
    '''The message that goes with the table's picture.'''

    has_arrows = any(source.move_id == "thousandarrows" for source in result.sources)
    return result.title + (f"\n{THOUSAND_ARROWS_NOTE}" if has_arrows else "")


def draw_table(result: Result, type_colors: dict[str, int]) -> bytes:
    '''Draws the table as a PNG, with Showdown's colors for the cells.'''

    names = list(result.best)
    width, height = CELL
    canvas = Image.new("RGB", (width * (len(names) + 1), height * (len(names) + 1)), "#2b2d31")
    pen = ImageDraw.Draw(canvas)
    font = ImageFont.load_default(14)

    def draw_cell(column: int, row: int, text: str, fill: str, color: str):
        x, y = column * width, row * height
        pen.rectangle([x + 1, y + 1, x + width - 2, y + height - 2], fill=fill)
        pen.text((x + width / 2, y + height / 2), text, font=font, fill=color, anchor="mm")

    for index, name in enumerate(names, start=1):
        fill = f"#{type_colors.get(name.lower(), 0x44697D):06x}"
        draw_cell(index, 0, name, fill, "black")
        draw_cell(0, index, name, fill, "black")

    for row, damages in enumerate(table(result), start=1):
        for column, damage in enumerate(damages, start=1):
            colors = (IMMUNE_COLORS if damage == 0 else RESIST_COLORS if damage < 1 else SUPER_COLORS if damage > 1 else NEUTRAL_COLORS)
            draw_cell(column, row, f"{damage:g}", *colors)

    output = BytesIO()
    canvas.save(output, format="PNG")
    return output.getvalue()
