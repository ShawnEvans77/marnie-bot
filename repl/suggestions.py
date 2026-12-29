'''What the REPL suggests while you type: commands first, then whatever fits the command.'''

from src.constants.output import help as h
from src.utils import dexsearch, game_lists, movesearch
from prompt_toolkit.completion import Completer, Completion
import re

MAX_SUGGESTIONS = 40

SLASH_COMMANDS = {
    "raw": "the exact text discord would get, and how long it is.",
    "json": "what pokeapi sent back.",
    "time": "turns the timer for every command on or off.",
    "reload": "restarts me with your code changes.",
    "clear": "clears the screen.",
    "exit": "bye bye! ctrl+d works too.",
}

DESCRIPTIONS = {usage.partition(" ")[0]: text for page in h.pages for _, usage, text in page["commands"]}
DESCRIPTIONS["help"] = "lists everything that works in here."
# There are no DMs in a terminal.
DESCRIPTIONS["coverage"] = DESCRIPTIONS["coverage"].replace("i'll dm you a table", "i'll show you a table")
DESCRIPTIONS["ds"] = DESCRIPTIONS["ds"].replace("i'll dm you every result", "i'll show you every result")


def summary(name: str) -> str:
    '''The first sentence of a command's description.'''

    return re.split(r"(?<=[.!?]) ", DESCRIPTIONS[name])[0]


def names_of(*kinds: str) -> list[tuple[str, str]]:
    lists = {"pokemon": game_lists.pokemon, "type": game_lists.types, "item": game_lists.items,
             "move": game_lists.moves, "ability": game_lists.abilities}
    return [(name, kind) for kind in kinds for name in lists[kind]]


def search_terms() -> list[tuple[str, str]]:
    '''What !ds can search for. It is typed with spaces, like "volt switch".'''

    words = [(name, "type") for name in game_lists.types]
    words += [(tier, "tier") for tier in dexsearch.ALL_TIERS]
    words += [(color, "color") for color in dexsearch.ALL_COLORS]
    words += [(word, "search") for word in ("recovery", "zrecovery", "priority", "pivot", "restricted", "all")]
    words += [(f"{word} {name}", "search") for word in ("resists", "weak") for name in game_lists.types]
    return words + [(name.replace("-", " "), kind) for name, kind in names_of("move", "ability")]


def move_search_terms() -> list[tuple[str, str]]:
    '''What !ms can search for.'''

    words = [(name, "type") for name in game_lists.types if name in movesearch.types()]
    words += [(category, "category") for category in movesearch.CATEGORIES]
    words += [(flag, "flag") for flag in movesearch.FLAGS]
    words += [(word, "status") for word in ("burn", "paralyze", "poison", "toxic", "sleep", "freeze", "flinch", "confuse", "trap")]
    words += [(word, "search") for word in ("priority", "recovery", "recoil", "pivot", "natdex", "all", "bp desc", "bp asc")]
    words += [(f"{word} {stat}", "search") for word in ("boosts", "lowers") for stat in movesearch.STATS if stat != "hp"]
    return words + names_of("pokemon")


def used_names(past_commands: list[str]) -> dict[str, int]:
    '''Everything past commands asked about, as {name: how many commands ago}.'''

    used = {}
    for age, line in enumerate(reversed(past_commands)):
        _, _, query = line.strip().lower().partition(" ")
        for piece in (line, query, *re.split(r"[,/|]", query)):
            if name := piece.strip(" !").replace(" ", "-"): used.setdefault(name, age)
    return used


def matching(typed: str, choices: list[tuple[str, str]], used: dict[str, int] = {}) -> list[tuple[str, str]]:
    '''Choices that start with what was typed, then ones that only contain it. Spaces and dashes are the
    same. In both groups, names used recently come first.'''

    wanted = typed.lower().replace(" ", "-")
    starts, contains = [], []
    for name, kind in choices:
        key = name.replace(" ", "-")
        if key == wanted: continue
        if key.startswith(wanted): starts.append((name, kind))
        elif wanted in key: contains.append((name, kind))
    def recent_first(choice: tuple[str, str]) -> float:
        return used.get(choice[0].replace(" ", "-"), float("inf"))

    return (sorted(starts, key=recent_first) + sorted(contains, key=recent_first))[:MAX_SUGGESTIONS]


def split_query(name: str, query: str) -> tuple[str, list[tuple[str, str]]]:
    '''The part of a query being typed, and everything that could go there.'''

    if name in ("dt", "dex"):
        return query, names_of("pokemon", "move", "ability", "item")
    if name in ("sprite", "shiny", "art"):
        return query, names_of("pokemon")
    if name == "compare":
        return re.split(r"[,/]", query)[-1], names_of("pokemon")
    if name == "weak":
        pieces = re.split(r"[,/]", query)
        return pieces[-1], names_of("type") if len(pieces) > 1 else names_of("type", "pokemon")
    if name == "coverage":
        return re.split(r"[,/+]", query)[-1], names_of("type", "move") + [("all", "search")]
    if name == "learn":
        *before, last = query.split(",")
        if not [piece for piece in before if not piece.strip().lower().startswith("gen")]:
            return last, names_of("pokemon")
        return last, names_of("move")
    if name == "ds":
        return re.split(r"[,|]", query)[-1].lstrip(" !"), search_terms()
    if name == "ms":
        return re.split(r"[,|]", query)[-1].lstrip(" !"), move_search_terms()
    return "", []


class Suggestions(Completer):
    '''Suggestions for prompt_toolkit. names are the commands that work, without the "!".
    history is prompt_toolkit's history of past commands.'''

    def __init__(self, names, history=None):
        self.names = names
        self.history = history

    def get_completions(self, document, complete_event):
        yield from self.suggest(document.text_before_cursor.lstrip())

    def suggest(self, text: str, bare: bool = True):
        '''bare is whether names work without a command here.'''

        first, space, query = text.partition(" ")

        if not space:
            if first.startswith("/"):
                choices = [(f"/{name}", about) for name, about in SLASH_COMMANDS.items()]
            else:
                mark = "!" if first.startswith("!") else ""
                choices = [(mark + name, summary(name).replace("``", "")) for name in self.names]
            for name, about in choices:
                if name.startswith(first.lower()) and name != first:
                    yield Completion(name, -len(first), display_meta=about)
            if bare and len(first) > 1 and first[0] not in "!/": yield from self.names_like(text)
            return

        # "/raw dt mor" gets the same suggestions as "dt mor".
        if first in ("/raw", "/json"):
            yield from self.suggest(query.lstrip(), bare=False)
            return

        name = first.lstrip("!/").lower()
        if bare and first[0] not in "!/" and name not in DESCRIPTIONS:
            yield from self.names_like(text)
            return
        yield from self.fitting(*split_query(name, query))

    def names_like(self, text: str):
        '''Names on their own work too: "snom" is "dt snom", and "fire/water" is "weak fire/water".'''

        if "/" in text: yield from self.fitting(*split_query("weak", text))
        else: yield from self.fitting(text, names_of("pokemon", "type", "move", "ability", "item"))

    def fitting(self, typed: str, choices: list[tuple[str, str]]):
        typed = typed.lstrip()
        if typed:
            used = used_names(self.history.get_strings()) if self.history else {}
            for name, kind in matching(typed, choices, used):
                yield Completion(name, -len(typed), display_meta=kind)
