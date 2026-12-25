'''The embeds Marnie sends for !ds. The search itself is in src/utils/dexsearch.py.

Like Showdown, a search with more than 30 results is cut short: it shows the first 10 and how many
more there are. Asking for every result shows the whole list, split over as many embeds as it takes.'''

from ..constants.output import command, dex as d
from ..utils.dexsearch import Result
import discord

MAX_SHOWN = 30       # Showdown's MAX_RANDOM_RESULTS: more results than this get cut short
SHORT_LENGTH = 10    # Showdown's RESULTS_MAX_LENGTH: how many results a cut-short list shows
TITLE_LIMIT = 256

NO_RESULTS = "No Pokémon found."
HINT_SERVER = "want every result? add ``all`` to your search and i'll dm you the whole list! <3"
HINT_DM = "want every result? add ``all`` to your search! <3"


def title(query: str, count: int, name: str = "ds") -> str:
    '''The search and how many results it found, like "!ds fire (76 results)".'''

    start = f"{command.prefix}{name} "
    end = f" ({count} result{'' if count == 1 else 's'})"
    shown = discord.utils.escape_markdown(" ".join(query.split()))

    room = TITLE_LIMIT - len(start) - len(end)
    if len(shown) > room: shown = shown[:room - 1].rstrip("\\") + "…"

    return start + shown + end


def is_short(result: Result, full: bool) -> bool:
    '''Whether the list gets cut short: more than 30 results, unless every result was asked for.'''

    return not full and len(result.names) > MAX_SHOWN


def short_list(names: list[str]) -> str:
    return f"{', '.join(names[:SHORT_LENGTH])}, and {len(names) - SHORT_LENGTH} more."


def pages(names: list[str], limit: int = d.description_limit) -> list[str]:
    '''Splits a long list of names into pieces that each fit in one embed.'''

    pieces, current = [], ""

    for name in names:
        joined = f"{current}, {name}" if current else name
        if len(joined) + 1 > limit:  # The 1 is the comma that a page ends with.
            pieces.append(current + ",")
            current = name
        else:
            current = joined

    return pieces + [current]


def page_embeds(heading: str, descriptions: list[str], color: int) -> list[discord.Embed]:
    '''Makes one embed for each description. The first has the title, and more than one get page numbers.'''

    embeds = []

    for number, description in enumerate(descriptions, start=1):
        embed = discord.Embed(title=heading if number == 1 else None, description=description, color=color)
        if len(descriptions) > 1: embed.set_footer(text=f"page {number}/{len(descriptions)}")
        embeds.append(embed)

    return embeds


def build_embeds(query: str, result: Result, full: bool, in_dm: bool) -> list[discord.Embed]:
    '''Builds the embeds for a search. The first has the title. A cut-short list says how to see the rest.'''

    names = result.names

    if not names:
        descriptions = [NO_RESULTS]
    elif is_short(result, full):
        descriptions = [f"{short_list(names)}\n\n{HINT_DM if in_dm else HINT_SERVER}"]
    else:
        descriptions = pages(names)

    return page_embeds(title(query, len(names)), descriptions, d.default_color)


def build_text(query: str, result: Result, in_dm: bool) -> str:
    '''The same answer as plain text, for channels where Marnie can't send embeds. Always cut short.'''

    names = result.names

    if not names: body = NO_RESULTS
    elif is_short(result, False): body = f"{short_list(names)}\n\n{HINT_DM if in_dm else HINT_SERVER}"
    else: body = ", ".join(names)

    return f"**{title(query, len(names))}**\n{body}"
