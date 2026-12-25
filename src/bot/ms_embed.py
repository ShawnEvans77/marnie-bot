'''The embeds Marnie sends for !ms. The search itself is in src/utils/movesearch.py.

Lists are cut short like !ds's. When there's only a handful of moves to show, each gets a line with its
type, power, accuracy, and PP.'''

from ..constants.output import dex as d
from ..utils.dex import clip
from ..utils.movesearch import Result
from .ds_embed import HINT_DM, HINT_SERVER, MAX_SHOWN, SHORT_LENGTH, pages, title
import discord

NO_RESULTS = "No moves found."
HINT_NATDEX = "i only look at moves you can use in gen 9. add ``natdex`` to your search to find older ones too!"


def numbers(move: dict) -> str:
    '''What a move is and what it does, like "Fire special • 110 power • 85% accurate • 5 pp".'''

    parts = [f"{move['type']} {move['category'].lower()}"]

    if move["category"] != "Status":
        parts.append(f"{move['basePower']} power" if move["basePower"] else "power varies")
        if move["accuracy"] is True: parts.append("never misses")

    if move["accuracy"] is not True: parts.append(f"{move['accuracy']}% accurate")
    parts.append(f"{move['pp']} pp")
    if move["priority"]: parts.append(f"{move['priority']:+d} priority")

    return " • ".join(parts)


def names(result: Result) -> list[str]:
    '''The moves' names. A sorted search shows what it sorted by too, like "Overheat (130)".'''

    if not result.sort: return [move["name"] for move in result.moves]

    return [f"{move['name']} ({'-' if move[result.sort] is True else move[result.sort]})" for move in result.moves]


def heading(result: Result) -> str:
    '''Whose moves were searched, since a nickname could have meant a different Pokemon.'''

    groups = (("can learn", True), ("can't learn", False))
    parts = [f"{', '.join(name for name, learns in result.learned_by if learns == wanted)} {label}"
             for label, wanted in groups if any(learns == wanted for _, learns in result.learned_by)]

    return f"*moves {' and '.join(parts)}*\n\n" if parts else ""


def color(shown: list[dict]) -> int:
    '''The color of the moves' type if they all share one, or Marnie's pink.'''

    types = {move["type"].lower() for move in shown}
    return d.type_colors.get(types.pop(), d.default_color) if len(types) == 1 else d.default_color


def build_embeds(query: str, result: Result, full: bool, in_dm: bool) -> list[discord.Embed]:
    '''Builds the embeds for a search. The first has the title. A cut-short list says how to see the rest.'''

    moves = result.moves
    is_short = not full and len(moves) > MAX_SHOWN

    if not moves:
        descriptions = [NO_RESULTS if result.natdex else f"{NO_RESULTS}\n\n{HINT_NATDEX}"]
    elif is_short or len(moves) <= SHORT_LENGTH:
        shown = moves[:SHORT_LENGTH]
        text = "\n".join(f"**{move['name']}** • {numbers(move)}" for move in shown)
        if is_short: text += f"\n\nand {len(moves) - SHORT_LENGTH} more. {HINT_DM if in_dm else HINT_SERVER}"
        if len(moves) == 1: text += f"\n\nwant to know what it does? try ``!dex {moves[0]['name'].lower()}``!"
        descriptions = [text]
    else:
        # The heading only goes on the first page, but every page leaves room for it.
        descriptions = pages(names(result), d.description_limit - len(heading(result)))

    descriptions[0] = clip(heading(result) + descriptions[0], d.description_limit)
    embeds = []

    for number, description in enumerate(descriptions, start=1):
        embed = discord.Embed(title=title(query, len(moves), "ms") if number == 1 else None, description=description, color=color(moves))
        if len(descriptions) > 1: embed.set_footer(text=f"page {number}/{len(descriptions)}")
        embeds.append(embed)

    return embeds


def build_text(query: str, result: Result, in_dm: bool) -> str:
    '''The same answer as plain text, for channels where Marnie can't send embeds. Always cut short.'''

    found = names(result)

    if not found: body = NO_RESULTS if result.natdex else f"{NO_RESULTS} {HINT_NATDEX}"
    elif len(found) > MAX_SHOWN: body = f"{', '.join(found[:SHORT_LENGTH])}, and {len(found) - SHORT_LENGTH} more.\n\n{HINT_DM if in_dm else HINT_SERVER}"
    else: body = ", ".join(found)

    return f"**{title(query, len(found), 'ms')}**\n{heading(result)}{body}"
