'''Works out what a line means when it has no command in it, like "snom", "fire/water", or "pikchu".'''

from src.utils import game_lists
from src.utils.fetcher import Fetcher
from thefuzz import fuzz, process
import re

LISTS = (game_lists.pokemon, game_lists.moves, game_lists.items, game_lists.abilities)
ALL_NAMES = list(dict.fromkeys(name for names in LISTS for name in names))
CLOSE_ENOUGH = 85  # lower than this, and words like "hello" become pokemon


def is_name(text: str) -> bool:
    '''Whether this is exactly a pokemon, move, item, or ability. Typos don't count.'''

    name = Fetcher.sanitize(text)
    if Fetcher.special_name(name) or Fetcher.mon_sanitize(name) in game_lists.pokemon: return True
    return any(name in names for names in LISTS)


def as_types(text: str) -> str | None:
    '''"fire", "fire/water", and "fire water" as something !weak understands, or None if it isn't only types.'''

    words = re.split(r"[\s,/]+", text.strip().lower())
    return "/".join(words) if len(words) <= 2 and all(word in game_lists.types for word in words) else None


def close_name(text: str) -> tuple[str | None, int]:
    '''The name this is most likely a typo of, and how close it is out of 100. (None, 0) if nothing is.'''

    name = Fetcher.sanitize(text)
    if len(name) < 4: return None, 0
    return process.extractOne(name, ALL_NAMES, processor=None, scorer=fuzz.ratio, score_cutoff=CLOSE_ENOUGH) or (None, 0)
