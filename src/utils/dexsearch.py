'''The logic behind !ds: which Pokemon fit all of these search terms?

This is a port of Pokemon Showdown's /dexsearch (runDexsearch in server/chat-plugins/datasearch.ts).
It reads Showdown's Pokedex, converted to JSON by scripts/build_learnsets.py, so it needs no internet.
Move searches reuse !learn's port of Showdown's team validator, with Gen 9 OU's rules like /ds uses.

A query is search terms split by commas. A Pokemon has to fit every term. Inside a term, up to three
alternatives split by | mean "any of these", and ! in front of one means "not". The categories are:
type, tier (singles or doubles, or a range like "tier >= uu"), color, move, ability, gen, resists,
weak, recovery, zrecovery, priority, stats (hp, atk, def, spa, spd, spe, bst, num, gen), weight,
height, egg group, pivot, and restricted. "all" asks for every result instead of a short list.

Left out on purpose: mods and rules (mod=, rule=, maxgen, /ds1 to /ds8), natdex, unreleased,
mega, gmax, fully evolved, regional formes, monotype, and sorting (asc/desc), plus the "tier" and
"dtier" stat sorts. Like /ds in a room with no format, it searches Gen 9.
'''

import json, math, os, re, unicodedata
from dataclasses import dataclass, field
from ..constants.files import filenames, folders
from . import learn
from .learn import to_id

GEN = 9
MAX_QUERY_LENGTH = 300
MAX_ALTERNATIVES = 3

ALL_TIERS = {
    'anythinggoes': 'AG', 'ag': 'AG',
    'uber': 'Uber', 'ubers': 'Uber', 'ou': 'OU',
    'uubl': 'UUBL', 'uu': 'UU',
    'rubl': 'RUBL', 'ru': 'RU',
    'nubl': 'NUBL', 'nu': 'NU',
    'publ': 'PUBL', 'pu': 'PU',
    'zubl': 'ZUBL', 'zu': 'ZU',
    'nfe': 'NFE',
    'lc': 'LC',
    'cap': 'CAP', 'caplc': 'CAP LC', 'capnfe': 'CAP NFE',
}
SINGLES_TIER_VALUES = {
    'AG': 14, 'Uber': 13,
    'OU': 12, 'CAP': 12,
    'UUBL': 11, 'UU': 10,
    'RUBL': 9, 'RU': 8,
    'NUBL': 7, 'NU': 6,
    'PUBL': 5, 'PU': 4,
    'ZUBL': 3, 'ZU': 2,
    'NFE': 1, 'CAP NFE': 1,
    'LC': 0, 'CAP LC': 0,
    'Illegal': -1,
}
ALL_DOUBLES_TIERS = {
    'doublesubers': 'DUber', 'doublesuber': 'DUber', 'duber': 'DUber', 'dubers': 'DUber',
    'doublesou': 'DOU', 'dou': 'DOU',
    'doublesbl': 'DBL', 'dbl': 'DBL',
    'doublesuu': 'DUU', 'duu': 'DUU',
    'doublesnu': '(DUU)', 'dnu': '(DUU)',
}
DOUBLES_TIER_VALUES = {
    'DUber': 4, 'DOU': 3,
    'DBL': 2, 'DUU': 1,
    '(DUU)': 0,
    'NFE': -1,
    'LC': -2,
    'Illegal': -3,
}
ALL_COLORS = ('green', 'red', 'blue', 'white', 'brown', 'yellow', 'purple', 'pink', 'gray', 'black')
ALL_EGG_GROUPS = {
    'amorphous': 'Amorphous', 'bug': 'Bug', 'ditto': 'Ditto', 'dragon': 'Dragon', 'fairy': 'Fairy',
    'field': 'Field', 'flying': 'Flying', 'grass': 'Grass', 'humanlike': 'Human-Like', 'mineral': 'Mineral',
    'monster': 'Monster', 'undiscovered': 'Undiscovered', 'water1': 'Water 1', 'water2': 'Water 2', 'water3': 'Water 3',
}
ALL_FORMES = ('alola', 'galar', 'hisui', 'paldea', 'primal', 'therian', 'totem')
# Showdown's list also has tier and dtier, which only sort; sorting is left out.
ALL_STATS = ('hp', 'atk', 'def', 'spa', 'spd', 'spe', 'bst', 'weight', 'height', 'gen', 'num')
STAT_ALIASES = {
    'attack': 'atk', 'defense': 'def', 'specialattack': 'spa', 'spc': 'spa', 'special': 'spa', 'spatk': 'spa',
    'specialdefense': 'spd', 'spdef': 'spd', 'speed': 'spe', 'wt': 'weight', 'ht': 'height', 'generation': 'gen',
}
RECOVERY_MOVES = (
    "healorder", "junglehealing", "lifedew", "milkdrink", "moonlight", "morningsun", "recover",
    "roost", "shoreup", "slackoff", "softboiled", "strengthsap", "synthesis", "wish",
)
ZRECOVERY_MOVES = (
    "aromatherapy", "bellydrum", "conversion2", "haze", "healbell", "mist",
    "psychup", "refresh", "spite", "stockpile", "teleport", "transform",
)

CATEGORIES = ("type, tier, color, moves, ability, gen, resists, weak, recovery, zrecovery, priority, "
              "stats, weight, height, egg group, pivot, and restricted")


class SearchError(Exception):
    '''A query Marnie can't run, with the message to send back.'''


def unsupported(term: str) -> SearchError:
    return SearchError(f"sorry, ``!ds`` can't search for '{term}'... i can search by {CATEGORIES}!")


def js_parse_float(text: str) -> float:
    '''JavaScript's parseFloat: reads the number at the start of the text, or NaN.'''

    match = re.match(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?", text.lstrip())
    return float(match.group()) if match else math.nan


def js_parse_int(text: str) -> float:
    '''JavaScript's parseInt with no radix: reads the whole number at the start of the text, or NaN.'''

    match = re.match(r"([+-]?)(0[xX]([0-9a-fA-F]+)|(\d+))", text.lstrip())
    if not match: return math.nan
    number = int(match.group(3), 16) if match.group(3) else int(match.group(4))
    return -number if match.group(1) == '-' else number


def is_integer(number: float) -> bool:
    '''JavaScript's Number.isInteger.'''

    return math.isfinite(number) and number == int(number)


def js_number(value) -> float:
    '''JavaScript's unary +, for the stored stat values (a number, or true for stat-to-stat searches).'''

    return 1.0 if value is True else float(value)


def js_same(a, b) -> bool:
    '''JavaScript's ===, for stored stat values. Unlike Python's ==, true is not the same as 1.'''

    return (a is True) == (b is True) and a == b


# How ICU's root collation, which JavaScript's localeCompare uses, orders the punctuation in
# Pokemon names. Showdown sorts its results with localeCompare.
PUNCTUATION_ORDER = " _-,;:!?.'‘’\"()[]{}@*/\\&#%`^+<=>|~$"


def name_sort_key(name: str):
    '''Sorts names like JavaScript's localeCompare: punctuation first, then digits, then letters,
    ignoring accents and then case unless everything else is the same.'''

    primary, secondary, tertiary = [], [], []

    for char in unicodedata.normalize("NFD", name):
        if unicodedata.combining(char):
            if secondary: secondary[-1] += ord(char)
            continue
        if char in PUNCTUATION_ORDER: primary.append((0, PUNCTUATION_ORDER.index(char)))
        elif char.isdigit(): primary.append((1, int(char)))
        elif char.isalpha(): primary.append((2, char.lower()))
        else: primary.append((0, len(PUNCTUATION_ORDER) + ord(char)))
        secondary.append(0)
        tertiary.append(1 if char.isupper() else 0)

    return primary, secondary, tertiary


class Data:
    '''What /dexsearch searches: every Pokemon in Showdown's Gen 9 Pokedex, plus abilities and types.
    Moves, aliases, and learnsets come from !learn's data.'''

    def __init__(self, folder: str = os.path.join(folders.asset, folders.json)):
        def load(filename):
            with open(os.path.join(folder, filename), encoding="utf-8") as file:
                return json.load(file)

        self.pokemon = load(filenames.dexsearch_json)
        self.abilities = load(filenames.abilities_json)
        self.ability_aliases = load(filenames.aliases_json)["abilities"]
        self.typechart = load(filenames.typechart_json)
        self.types = {name.lower(): name for name in self.typechart}

        for species_id, mon in self.pokemon.items(): mon["id"] = species_id

        self.learn = learn.data()
        self.moves = self.learn.moves
        self.move_aliases = self.learn.move_aliases

    def get_move(self, name: str) -> dict | None:
        '''Finds a move like Showdown's Dex.moves.get: by id, alias, or Hidden Power type.'''

        move_id = to_id(name)
        if move_id in self.move_aliases: return self.moves[self.move_aliases[move_id]]
        if move_id.startswith('hiddenpower'): move_id = re.match(r"[a-z]*", move_id).group()
        return self.moves.get(move_id)

    def get_ability(self, name: str) -> str | None:
        '''Finds an ability's name like Showdown's Dex.abilities.get: by id or alias.'''

        ability_id = to_id(name)
        ability_id = self.ability_aliases.get(ability_id, ability_id)
        return self.abilities.get(ability_id)

    def is_type_name(self, name: str) -> bool:
        '''Showdown's Dex.types.isName: a type, capitalized the usual way, like "Fire".'''

        lowered = name.lower()
        return bool(name) and name == lowered[:1].upper() + lowered[1:] and lowered in self.types

    def immune(self, attacking_type: str, types: list[str]) -> bool:
        return any(self.typechart.get(type_name, {}).get(attacking_type) == 3 for type_name in types)

    def effectiveness(self, attacking_type: str, defending_type: str) -> int:
        code = self.typechart.get(defending_type, {}).get(attacking_type)
        return 1 if code == 1 else -1 if code == 2 else 0


_data = None


def data() -> Data:
    '''Loads the data the first time it is needed, so starting Marnie stays quick.'''

    global _data
    if _data is None: _data = Data()
    return _data


def new_group() -> dict:
    '''One comma-separated search term, with its alternatives (Showdown's DexOrGroup).
    Each category maps a value to True (wanted) or False (not wanted).'''

    return {
        'abilities': {}, 'tiers': {}, 'doublesTiers': {}, 'colors': {}, 'egg groups': {}, 'formes': {},
        'gens': {}, 'moves': {}, 'types': {}, 'resists': {}, 'weak': {}, 'stats': {}, 'skip': False,
    }


@dataclass
class Result:
    '''The Pokemon that fit a search, in Showdown's order, and whether "all" was asked for.'''

    names: list[str] = field(default_factory=list)
    show_all: bool = False


class Search:
    '''Reads a query into searches, then runs them, like Showdown's runDexsearch.'''

    def __init__(self, store: Data):
        self.data = store
        self.searches = []
        self.show_all = False
        self.tier_search = None
        self.cap_search = None
        self.restricted_search = None
        self.tier_inequality_search = False

    def valid_parameter(self, category: str, param, is_not: bool, text: str) -> str | None:
        '''Showdown's check for a term repeated, contradicted, or impossible next to an earlier term.'''

        for group in self.searches:
            current = group.get(category)
            if current is None: continue
            if category in ('tiers', 'doubles tiers') and self.tier_inequality_search: continue

            if category == 'stats':
                result = self.valid_stat_inequality(current, *param, text)
                if not result: continue
                return result

            if param not in current:
                if category in ('colors', 'gens'):
                    for value in current.values():
                        if value != is_not and not is_not: return f"A Pokémon cannot have multiple {category}."
                continue

            if current[param] == is_not: return f"A search cannot both include and exclude '{text}'."
            return f"The search included '{'!' if is_not else ''}{text}' more than once."

        return None

    @staticmethod
    def valid_stat_inequality(stats: dict, stat_key: str, direction: str, compare_to: str, value, text: str) -> str | None:
        '''Showdown's validStatInequality: catches stat ranges that repeat or can't be met.'''

        def get(stat, way, other):
            return stats.get(stat, {}).get(way, {}).get(other)

        value = math.nan if value is True else value
        g_value = get(stat_key, direction, compare_to)
        swap_value = get(compare_to, direction, stat_key)

        if direction == 'equal':
            g_equality = g_value or swap_value
            greater = get(stat_key, 'greater', compare_to) or get(compare_to, 'greater', stat_key)
            less = get(stat_key, 'less', compare_to) or get(compare_to, 'less', stat_key)
            inclusive_greater = g_equality and js_same(g_equality, greater)
            inclusive_less = g_equality and js_same(g_equality, less)
            g_inclusive_inequality = (greater and inclusive_greater) or (less and inclusive_less)

            if g_equality and not (re.search(r"[><]=", text) or g_inclusive_inequality):
                return f"The search already included '{text}' or another inequality which makes it redundant."
            elif compare_to == 'numeric':
                if ((greater and ((inclusive_greater and value < js_number(greater)) or (not inclusive_greater and value <= js_number(greater)))) or
                        (less and ((inclusive_less and value > js_number(less)) or (not inclusive_less and value >= js_number(less))))):
                    return f"The search '{text}' creates an invalid range."
            elif not g_equality and (greater or less):
                return f"The search '{text}' creates an invalid range."
        else:
            inverse_direction = 'less' if direction == 'greater' else 'greater'
            inverse_value = get(stat_key, inverse_direction, compare_to)
            inverse_swap_value = get(compare_to, inverse_direction, stat_key)
            g_equality = get(stat_key, 'equal', compare_to) or get(compare_to, 'equal', stat_key)
            check_equality = '=' in text and g_equality

            if g_value or inverse_swap_value:
                return f"The search already included '{text}' or another inequality which makes it redundant."
            elif compare_to == 'numeric' and (inverse_value or g_equality):
                result = value - js_number(inverse_value or g_equality)
                if ((direction == 'greater' and ((check_equality and result > 0) or (not check_equality and result >= 0))) or
                        (direction == 'less' and ((check_equality and result < 0) or (not check_equality and result <= 0)))):
                    return f"The search '{text}' creates an invalid range."
            elif compare_to != 'numeric' and ((not check_equality and (swap_value or inverse_value)) or ('=' not in text and g_equality)):
                return f"The search '{text}' creates an invalid range."

        return None

    def check(self, category: str, param, is_not: bool, text: str):
        if invalid := self.valid_parameter(category, param, is_not, text): raise SearchError(invalid)

    def add_moves(self, group: dict, move_ids, is_not: bool, text: str):
        '''Adds a list of moves as alternatives, like recovery or pivot. "Not" any of them becomes
        a separate "not" search for each move, and drops the rest of this term, like Showdown.'''

        for move_id in move_ids:
            self.check('moves', move_id, is_not, text)
            if is_not:
                group['skip'] = True
                buffer = new_group()
                buffer['moves'][move_id] = False
                self.searches.append(buffer)
            else:
                group['moves'][move_id] = True

    def parse(self, terms: list[str]):
        '''Reads each comma-separated term the way runDexsearch does, checking categories in its order.'''

        for term in terms:
            sanitized = re.sub(r"[^a-z0-9=]+", "", term.lower())
            if sanitized.startswith('mod=') or sanitized.startswith('rule='):
                raise unsupported(term.strip())
            if re.match(r"max\s*gen", term.strip(), re.IGNORECASE):
                raise unsupported(term.strip())

            group = new_group()
            parameters = term.split("|")
            if len(parameters) > MAX_ALTERNATIVES:
                raise SearchError(f"No more than {MAX_ALTERNATIVES} alternatives for each parameter may be used.")

            for parameter in parameters:
                if self.parse_parameter(group, parameter, len(parameters)) == 'break': break

            if not group['skip']: self.searches.append(group)

    def parse_parameter(self, group: dict, parameter: str, alternatives: int):
        is_not = False
        target = parameter.strip().lower()
        if target.startswith('!'):
            is_not = True
            target = target[1:]

        if target.endswith(' asc') or target.endswith(' desc'): raise unsupported(target)

        is_tier_inequality = False
        tier_inequality = [False, False]
        if target.startswith('tier'):
            if is_not: raise SearchError("You cannot use the negation symbol '!' with inequality tier searches.")
            target = target[4:].strip()
            if not target.startswith('>') and not target.startswith('<'):
                raise SearchError("You must use an inequality operator '>' or '<' with performing tier inequality searches.")
            is_tier_inequality = True
            self.tier_inequality_search = True
            tier_inequality[0] = target.startswith('>')
            target = target[1:].strip()
            tier_inequality[1] = target.startswith('=')
            if tier_inequality[1]: target = target[1:].strip()

        if ability := self.data.get_ability(target):
            self.check('abilities', to_id(ability), is_not, ability)
            group['abilities'][ability] = not is_not
            return

        if to_id(target) in ALL_TIERS:
            target = ALL_TIERS[to_id(target)]
            if target.startswith("CAP"):
                if self.cap_search == is_not: raise SearchError("A search cannot both include and exclude CAP tiers.")
                self.cap_search = not is_not
            self.check('tiers', target, is_not, target)
            self.tier_search = self.tier_search or not is_not
            if is_tier_inequality:
                tier_value = SINGLES_TIER_VALUES[target]
                for key, value in SINGLES_TIER_VALUES.items():
                    use_tier = (value > tier_value and tier_inequality[0]) or (value < tier_value and not tier_inequality[0])
                    if use_tier and (not key.startswith('CAP') or self.cap_search):
                        group['tiers'][key] = True
                    elif tier_value == value and tier_inequality[1]:
                        group['tiers'][key] = True
            else:
                group['tiers'][target] = not is_not
            return

        if to_id(target) in ALL_DOUBLES_TIERS:
            target = ALL_DOUBLES_TIERS[to_id(target)]
            self.check('doubles tiers', target, is_not, target)
            self.tier_search = self.tier_search or not is_not
            if is_tier_inequality:
                tier_value = DOUBLES_TIER_VALUES[target]
                for key, value in DOUBLES_TIER_VALUES.items():
                    if (value > tier_value and tier_inequality[0]) or (value < tier_value and not tier_inequality[0]):
                        group['doublesTiers'][key] = True
                    elif tier_value == value and tier_inequality[1]:
                        group['doublesTiers'][key] = True
            else:
                group['doublesTiers'][target] = not is_not
            return

        if target in ALL_COLORS:
            target = target.capitalize()
            self.check('colors', target, is_not, target)
            group['colors'][target] = not is_not
            return

        if move := self.data.get_move(target):
            self.check('moves', move["id"], is_not, target)
            group['moves'][move["id"]] = not is_not
            return

        type_id = to_id(target[:target.index('type')]) if target.endswith('type') else to_id(target)
        if type_id in self.data.types:
            target = self.data.types[type_id]
            self.check('types', target, is_not, target)
            if (group['types'].get(target) and is_not) or (group['types'].get(target) is False and not is_not):
                raise SearchError('A search cannot both exclude and include a type.')
            group['types'][target] = not is_not
            return

        if to_id(target) in ('mono', 'monotype'): raise unsupported(target)
        if target in ('natdex', 'unreleased'): raise unsupported(target)

        group_index = target.find('group')
        if group_index == -1: group_index = len(target)
        if group_index != len(target) or to_id(target) in ALL_EGG_GROUPS:
            target = to_id(target[:group_index])
            if target not in ALL_EGG_GROUPS: raise SearchError(f"'{target}' is not a recognized egg group.")
            target = ALL_EGG_GROUPS[target]
            self.check('egg groups', target, is_not, target)
            group['egg groups'][target] = not is_not
            return

        target_int = 0
        if target[:1] == 'g' and is_integer(js_parse_float(target[1:])):
            target_int = js_parse_int(target[1:].strip())
        elif target[:3] == 'gen' and is_integer(js_parse_float(target[3:])):
            target_int = js_parse_int(target[3:].strip())
        if 0 < target_int <= GEN:
            self.check('gens', target_int, is_not, target)
            group['gens'][target_int] = not is_not
            return

        if target == 'all':
            if alternatives > 1: raise SearchError("The parameter 'all' cannot have alternative parameters.")
            self.show_all = True
            group['skip'] = True
            return 'break'

        if to_id(target) in ALL_FORMES: raise unsupported(target)
        if target in ('megas', 'mega', 'gmax', 'gigantamax', 'fully evolved', 'fullyevolved', 'fe'): raise unsupported(target)

        if target in ('restricted legendary', 'restrictedlegendary', 'restricted'):
            if self.restricted_search == is_not: raise SearchError("A search cannot include and exclude 'restricted legendary'.")
            if alternatives > 1: raise SearchError("The parameter 'restricted legendary' cannot have alternative parameters.")
            self.restricted_search = not is_not
            group['skip'] = True
            return 'break'

        if target == 'recovery':
            self.add_moves(group, RECOVERY_MOVES, is_not, target)
            return

        if target == 'zrecovery':
            self.add_moves(group, ZRECOVERY_MOVES, is_not, target)
            return

        if target == 'priority':
            self.add_moves(group, [
                move_id for move_id, move in self.data.moves.items()
                if move["category"] != "Status" and move_id != "bide" and move["priority"] > 0
            ], is_not, target)
            return

        for prefix, category in (('resists ', 'resists'), ('weak ', 'weak')):
            if target[:len(prefix)] == prefix:
                rest = target[len(prefix):]
                name = rest[:1].upper() + rest[1:]
                if not self.data.is_type_name(name):
                    if to_id(name) not in self.data.moves: raise SearchError(f"'{name}' is not a recognized type or move.")
                    if self.data.get_move(name)["category"] == 'Status':
                        raise SearchError(f"'{name}' is a status move and can't be used with '{category}'.")
                self.check(category, name, is_not, target)
                group[category][name] = not is_not
                return

        if target == 'pivot':
            self.add_moves(group, [
                move_id for move_id, move in self.data.moves.items()
                if move["selfSwitch"] and move_id not in ('revivalblessing', 'batonpass')
            ], is_not, target)
            return

        inequality = re.search(r"[><=]", target)
        if inequality:
            self.parse_stat(group, target, inequality.start(), is_not)
            return

        raise SearchError(f"'{target}' could not be found in any of the search categories.")

    def parse_stat(self, group: dict, target: str, index: int, is_not: bool):
        '''Reads a stat range, like "spe > 100", "100 < spe", "atk = 50", or "atk > spa".'''

        if is_not: raise SearchError("You cannot use the negation symbol '!' in stat ranges.")
        operator = target[index:index + 2] if target[index + 1:index + 2] == '=' else target[index]
        parts = re.sub(r"\s", "", target).split(operator)
        if len(parts) > 2 or re.search(r"[><=]", parts[1]):
            raise SearchError(f"'{target}' contained more than one inequality symbol.")

        directions = []
        if not math.isnan(js_parse_float(parts[0])):
            # like 100 < spe
            value, stat_key, compare_to = js_parse_float(parts[0]), parts[1], 'numeric'
            if operator.startswith('>'): directions.append('less')
            if operator.startswith('<'): directions.append('greater')
        elif not math.isnan(js_parse_float(parts[1])):
            # like spe > 100
            value, stat_key, compare_to = js_parse_float(parts[1]), parts[0], 'numeric'
            if operator.startswith('<'): directions.append('less')
            if operator.startswith('>'): directions.append('greater')
        else:
            # like atk = spa
            value, stat_key, compare_to = True, parts[0], parts[1]
            if operator.startswith('<'): directions.append('less')
            if operator.startswith('>'): directions.append('greater')
            stat_key = STAT_ALIASES.get(stat_key, stat_key)
            compare_to = STAT_ALIASES.get(compare_to, compare_to)
            if stat_key not in ALL_STATS or compare_to not in ALL_STATS:
                raise SearchError(f"'{target}' did not contain a valid stat to compare with another stat.")

        if operator.endswith('='): directions.append('equal')
        stat_key = STAT_ALIASES.get(stat_key, stat_key)
        if stat_key not in ALL_STATS: raise SearchError(f"'{target}' contained an invalid stat.")
        if value is not True and value <= 0: raise SearchError("Specify a positive value for numeric comparison.")

        stats = group['stats'].setdefault(stat_key, {})
        for direction in directions:
            if direction not in stats:
                stats[direction] = {}
            elif stats[direction].get(compare_to):
                raise SearchError(f"Duplicate stat inequality and type for {stat_key}.")
            self.check('stats', (stat_key, direction, compare_to, value), is_not, target)
            stats[direction][compare_to] = value

    def stat(self, mon: dict, stat: str) -> float:
        if stat == 'bst': return sum(mon["baseStats"].values())
        if stat == 'weight': return mon["weightkg"] * 10 / 10
        if stat == 'height': return mon["heightm"]
        if stat == 'gen': return mon["gen"]
        if stat == 'num': return mon["num"]
        return mon["baseStats"][stat]

    def matchup(self, name: str, mon: dict) -> tuple[bool, int]:
        '''Whether a type or move can hit this Pokemon, and how well (+1 weak, -1 resists, per type).'''

        move = self.data.get_move(name)
        move_id = move["id"] if move else ''
        attacking_type = (move and move["type"]) or name
        types = mon["types"]

        not_immune = ((move_id == 'thousandarrows' or not self.data.immune(attacking_type, types)) and
                      not (move_id == 'sheercold' and 'Ice' in types))
        effectiveness = 0

        if not_immune and not (move and (move["ohko"] or move["fixedDamage"])):
            for defending_type in types:
                type_mod = self.data.effectiveness(attacking_type, defending_type)
                # The moves whose matchups Showdown changes with code (onEffectiveness)
                if move_id == 'flyingpress': type_mod += self.data.effectiveness('Flying', defending_type)
                elif move_id == 'freezedry' and defending_type == 'Water': type_mod = 1
                effectiveness += type_mod

        return not_immune, effectiveness

    def matches(self, alts: dict, mon: dict, learner) -> bool:
        '''Whether a Pokemon fits one search term (any of its alternatives).'''

        if alts['gens']:
            if alts['gens'].get(mon["gen"]): return True
            if False in alts['gens'].values() and alts['gens'].get(mon["gen"]) is not False: return True

        if alts['colors']:
            if alts['colors'].get(mon["color"]): return True
            if False in alts['colors'].values() and alts['colors'].get(mon["color"]) is not False: return True

        for egg_group, wanted in alts['egg groups'].items():
            if (egg_group in mon["eggGroups"]) == wanted: return True

        if alts['tiers']:
            tier = mon["tier"]
            if tier.startswith('('): tier = tier[1:-1]
            if alts['tiers'].get(tier): return True
            if False in alts['tiers'].values() and alts['tiers'].get(tier) is not False: return True
            # First-stage Pokemon in another tier still count as LC if Gen 9 LC allows them.
            if alts['tiers'].get('LC') and mon["lcEligible"]: return True

        if alts['doublesTiers']:
            tier = mon["doublesTier"]
            if tier.startswith('(') and tier != '(DUU)': tier = tier[1:-1]
            if alts['doublesTiers'].get(tier): return True
            if False in alts['doublesTiers'].values() and alts['doublesTiers'].get(tier) is not False: return True

        for type_name, wanted in alts['types'].items():
            if (type_name in mon["types"]) == wanted: return True

        for name, wanted in alts['resists'].items():
            not_immune, effectiveness = self.matchup(name, mon)
            if wanted and (not not_immune or effectiveness < 0): return True
            if not wanted and not_immune and effectiveness >= 0: return True

        for name, wanted in alts['weak'].items():
            not_immune, effectiveness = self.matchup(name, mon)
            if wanted and not_immune and effectiveness >= 1: return True
            if not wanted and (not not_immune or effectiveness < 1): return True

        for ability, wanted in alts['abilities'].items():
            if (ability in mon["abilities"]) == wanted: return True

        for stat, directions in alts['stats'].items():
            mon_stat = self.stat(mon, stat)
            for direction, comparisons in directions.items():
                for other, check_stat in comparisons.items():
                    if not check_stat: continue
                    compare_to = self.stat(mon, other) if check_stat is True else check_stat
                    if ((direction == 'less' and mon_stat < compare_to) or
                            (direction == 'greater' and mon_stat > compare_to) or
                            (direction == 'equal' and mon_stat == compare_to)):
                        return True

        if learner:
            species = self.data.learn.species[mon["id"]]
            for move_id, wanted in alts['moves'].items():
                move = self.data.moves[move_id]
                sources = learner.all_sources(species)
                can_learn = learner.check_can_learn(move, species, sources) is None
                if can_learn == wanted: return True
                if not sources.size(): break

        return False

    def run(self) -> list[dict]:
        '''Finds every Pokemon that fits all the searches, in Showdown's order.'''

        dex = {}
        for species_id, mon in self.data.pokemon.items():
            if (mon["gen"] <= GEN and mon["tier"] not in ('Unreleased', 'Illegal')
                    and (not mon["tier"].startswith("CAP") or self.cap_search)
                    and (self.restricted_search is None or self.restricted_search == mon["restricted"])):
                dex[species_id] = mon

        # Checks the terms with the fewest alternatives first, since they rule out the most.
        self.searches.sort(key=lambda search: sum(len(value) for value in search.values() if isinstance(value, dict)))

        learner = None
        if any(search['moves'] for search in self.searches):
            # Showdown checks moves with Gen 9 OU's validator, so only moves Gen 9 games can teach count.
            learner = learn.Learner(GEN, GEN, self.data.learn)

        for alts in self.searches:
            for species_id in list(dex):
                if not self.matches(alts, dex[species_id], learner): del dex[species_id]

        results, result_ids = [], set()

        for mon in sorted(dex.values(), key=lambda mon: name_sort_key(mon["name"])):
            forme, base_species = mon["forme"], mon["baseSpecies"]
            is_regional_form = (forme in ("Alola", "Galar", "Hisui") or forme.startswith("Paldea")) and base_species != "Pikachu"
            mask_form = base_species == "Ogerpon" and not forme.endswith("Tera")

            # Formes are left out when their base species is already listed, except regional formes.
            if not is_regional_form and not mask_form and to_id(base_species) in result_ids: continue
            battle_only = mon["battleOnly"]
            if forme.endswith("Tera") and isinstance(battle_only, str) and to_id(battle_only) in result_ids: continue
            if forme.endswith('Gmax') and not self.tier_search: continue

            results.append(mon)
            result_ids.add(mon["id"])

        return results


def dexsearch(text: str) -> Result:
    '''Runs a !ds query. Raises SearchError with Marnie's message if the query can't be run.'''

    if len(text) > MAX_QUERY_LENGTH: raise SearchError("that search is way too long for me... try fewer terms?")

    # Empty terms, like the one after a trailing comma, are skipped.
    terms = [term for term in text.split(",") if term.strip()]
    if not terms: raise SearchError("what do you want me to search for? try something like ``!ds fire, ou``.")

    search = Search(data())
    search.parse(terms)

    if search.show_all and not search.searches and search.restricted_search is None:
        raise SearchError("No search parameters other than all were found. Try ``!help`` for more information on this command.")

    return Result([mon["name"] for mon in search.run()], search.show_all)
