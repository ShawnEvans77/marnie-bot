'''The logic behind !ms: which moves fit all of these search terms?

This is a port of Pokemon Showdown's /movesearch (runMovesearch in server/chat-plugins/datasearch.ts,
and getMovePool in sim/dex-species.ts). It reads Showdown's moves, converted to JSON by
scripts/build_learnsets.py, so it needs no internet.

A query works like !ds: a move has to fit every comma-separated term, up to three alternatives split
by | mean "any of these", and ! in front means "not". A term can be a type, a category, a contest
condition, a flag like "sound" or "contact", a gen, a status or volatile status, "boosts" or "lowers"
or "zboosts" and a stat, "targets" and a target, a range like "bp > 100", priority, recovery,
zrecovery, recoil, pivot, or a Pokemon, which means the moves it can learn. "bp desc" sorts,
"natdex" adds moves that aren't in Gen 9, and "all" asks for every result.

Left out on purpose: mods and past gens (mod=, maxgen, /ms1 to /ms8), and Max Moves, which Showdown
only lists for Gen 8. Marnie's own nicknames for Pokemon work too.
'''

import json, math, os, re
from dataclasses import dataclass, field
from functools import cache
from ..constants.files import filenames, folders
from . import learn
from .dexsearch import GEN, MAX_ALTERNATIVES, MAX_QUERY_LENGTH, SearchError, is_integer, js_parse_float, js_parse_int, js_same
from .learn import HM_GEN4, source_gen, to_id

CATEGORIES = ('physical', 'special', 'status')
CONTEST_TYPES = ('beautiful', 'clever', 'cool', 'cute', 'tough')
FLAGS = (
    'allyanim', 'bypasssub', 'bite', 'bullet', 'cantusetwice', 'charge', 'contact', 'dance', 'defrost', 'distance', 'failcopycat',
    'failencore', 'failinstruct', 'failmefirst', 'failmimic', 'futuremove', 'gravity', 'heal', 'metronome', 'mirror', 'mustpressure',
    'noassist', 'nonsky', 'noparentalbond', 'nosketch', 'nosleeptalk', 'pledgecombo', 'powder', 'protect', 'pulse', 'punch', 'recharge',
    'reflectable', 'slicing', 'snatch', 'sound', 'wind',
    'highcrit', 'multihit', 'ohko', 'protection', 'secondary', 'zmove',
)
FLAG_ALIASES = {
    'bypassessubstitute': 'bypasssub', 'z': 'zmove', 'multi': 'multihit', 'crit': 'highcrit', 'sheerforce': 'secondary',
    'thaw': 'defrost', 'thaws': 'defrost', 'melt': 'defrost', 'melts': 'defrost', 'defrosts': 'defrost',
    'slices': 'slicing', 'slice': 'slicing',
    'bounceable': 'reflectable', 'magiccoat': 'reflectable', 'magicbounce': 'reflectable',
}
MAX_MOVE_WORDS = ('max', 'maxmove', 'gmax', 'gmaxmove')
STATUSES = ('psn', 'tox', 'brn', 'par', 'frz', 'slp')
VOLATILE_STATUSES = ('flinch', 'confusion', 'partiallytrapped', 'trapped')
STATUS_ALIASES = {
    'toxic': 'tox', 'poison': 'psn', 'burn': 'brn', 'paralyze': 'par', 'freeze': 'frz', 'sleep': 'slp',
    'confuse': 'confusion', 'partiallytrap': 'partiallytrapped', 'flinche': 'flinch',
}
STATS = ('hp', 'atk', 'def', 'spa', 'spd', 'spe', 'accuracy', 'evasion')
STAT_ALIASES = {
    'attack': 'atk', 'defense': 'def', 'specialattack': 'spa', 'spatk': 'spa', 'specialdefense': 'spd', 'spdef': 'spd',
    'speed': 'spe', 'acc': 'accuracy', 'evasiveness': 'evasion',
}
PROPERTIES = {'basepower': 'basePower', 'bp': 'basePower', 'power': 'basePower', 'accuracy': 'accuracy', 'acc': 'accuracy', 'priority': 'priority', 'pp': 'pp'}
TARGETS = {
    'oneally': 'adjacentAlly', 'userorally': 'adjacentAllyOrSelf', 'oneadjacentopponent': 'adjacentFoe', 'all': 'all',
    'alladjacent': 'allAdjacent', 'alladjacentopponents': 'allAdjacentFoes', 'userandallies': 'allies', 'usersside': 'allySide',
    'usersteam': 'allyTeam', 'any': 'any', 'opponentsside': 'foeSide', 'oneadjacent': 'normal', 'randomadjacent': 'randomNormal',
    'scripted': 'scripted', 'user': 'self',
}

# Moves that cause a status with code Showdown doesn't describe in their data, which /movesearch lists by hand.
EXTRA_STATUS = {
    'slp': ('yawn',), 'brn': ('triattack',), 'frz': ('triattack',), 'par': ('triattack',),
    'partiallytrapped': ('gmaxcentiferno', 'gmaxsandblast'), 'trapped': ('fairylock', 'octolock'),
}
# Protect can't block moves like these anyway, so they never count for or against "protect".
UNPROTECTABLE_TARGETS = ('all', 'allyTeam', 'allySide', 'foeSide', 'self')

SEARCHABLE = ("type, category, power, accuracy, pp, priority, gen, flags like ``sound`` or ``contact``, status, boosts, lowers, "
              "targets, recovery, recoil, pivot, contest type, or a pokemon's name")


def unsupported(term: str) -> SearchError:
    return SearchError(f"sorry, ``!ms`` can't search for '{term}'... i can search by {SEARCHABLE}!")


@cache
def moves() -> dict:
    '''Loads the moves the first time they are needed, so starting Marnie stays quick.'''

    with open(os.path.join(folders.asset, folders.json, filenames.movesearch_json), encoding="utf-8") as file:
        store = json.load(file)

    for move_id, move in store.items(): move["id"] = move_id
    return store


@cache
def types() -> dict:
    '''Every type, by its lowercase name. No move is Stellar, but Showdown still knows the type.'''

    return {name.lower(): name for name in ('Stellar', *(move["type"] for move in moves().values()))}


def movepool(species: dict, natdex: bool) -> set[str]:
    '''Every move a species can have in Gen 9 (Showdown's getMovePool). natdex also counts moves it only
    learned in past gens.'''

    learner = learn.Learner(GEN, GEN, learn.data())
    pool, egg_moves_only = set(), False

    for relative, learnset in learner.full_learnset(species):
        egg_moves_only = egg_moves_only or learner.egg_moves_only(relative, species)

        for move_id, sources in learnset.items():
            if relative["isNonstandard"] != 'CAP' and move_id in HM_GEN4 and not any(source_gen(source) >= 5 for source in sources):
                continue

            if egg_moves_only: learns = any(source.startswith('9E') for source in sources)
            else: learns = natdex or any(source.startswith('9') for source in sources)
            if not learns: continue

            pool.add(move_id)

            if move_id == 'sketch' and relative["isNonstandard"] != 'CAP':
                pool.update(other for other, move in moves().items() if 'nosketch' not in move["flags"] and not move["isNonstandard"])
                break

        # A regional evolution, like Alolan Raichu, only gets egg moves from its earlier stages.
        if relative["evoRegion"]: egg_moves_only = True

    return pool


def new_group() -> dict:
    '''One comma-separated term, with its alternatives (Showdown's MoveOrGroup). Except for ranges,
    each category maps a value to True (wanted) or False (not wanted).'''

    return {
        'type': {}, 'category': {}, 'contestType': {}, 'target': {}, 'gen': {}, 'flags': {}, 'other': {}, 'range': {},
        'boosts': {}, 'lowers': {}, 'zboosts': {}, 'status': {}, 'volatileStatus': {},
    }


@dataclass
class Result:
    '''The moves that fit a search, in the order to show them.

    Attributes:
        moves - The moves' data, from movesearch.json.
        show_all - Whether "all" was asked for.
        sort - The property the moves are sorted by, or None if they're in alphabetical order.
        natdex - Whether moves that aren't in Gen 9 were included.
        learned_by - The Pokemon whose moves were searched, as (name, whether it can learn them).
    '''

    moves: list[dict] = field(default_factory=list)
    show_all: bool = False
    sort: str | None = None
    natdex: bool = False
    learned_by: list[tuple[str, bool]] = field(default_factory=list)


class Search:
    '''Reads a query, then finds the moves that fit it, like Showdown's runMovesearch.'''

    def __init__(self):
        self.groups = []
        self.pokemon = []  # (species, whether it can learn the moves)
        self.show_all = False
        self.natdex = False
        self.sort = None  # (property, whether the highest come first)

    @staticmethod
    def want(choices: dict, value, is_not: bool, what: str):
        '''Adds a value to one of a term's categories, unless the term already says the opposite.'''

        if choices.get(value, not is_not) == is_not: raise SearchError(f"A search cannot both exclude and include {what}.")
        choices[value] = not is_not

    def parse(self, terms: list[str]):
        for term in terms:
            if re.sub(r"[^a-z0-9=]+", "", term.lower()).startswith('mod=') or re.match(r"max\s*gen", term.strip(), re.IGNORECASE):
                raise unsupported(term.strip())

            parameters = term.split("|")
            if len(parameters) > MAX_ALTERNATIVES:
                raise SearchError(f"No more than {MAX_ALTERNATIVES} alternatives for each parameter may be used.")

            group = new_group()
            for parameter in parameters: self.parse_parameter(group, parameter, alone=len(parameters) == 1)
            if any(group.values()): self.groups.append(group)

    def parse_parameter(self, group: dict, parameter: str, alone: bool):
        '''Reads one alternative, checking what it could be in Showdown's order.'''

        target = parameter.strip().lower()
        is_not = target.startswith('!')
        if is_not: target = target[1:].strip()
        target_id = to_id(target)

        type_id = to_id(target[:target.index('type')]) if target.endswith('type') else target_id
        if type_id in types(): return self.want(group['type'], types()[type_id], is_not, "a type")
        if target in CATEGORIES: return self.want(group['category'], target.capitalize(), is_not, "a category")
        if target in CONTEST_TYPES: return self.want(group['contestType'], target.capitalize(), is_not, "a contest condition")

        if target.startswith('targets '):
            name = to_id(target.removeprefix('targets '))
            if name in ('allpokemon', 'anypokemon') or 'adjacent' in name: name = name.replace('pokemon', '', 1)
            if name not in TARGETS: raise SearchError(f"'{name}' isn't a valid move target.")
            return self.want(group['target'], TARGETS[name], is_not, "a move target")

        if target in MAX_MOVE_WORDS: raise unsupported(target)
        flag = FLAG_ALIASES.get(target_id, target_id)
        if flag in FLAGS: return self.want(group['flags'], flag, is_not, f"'{flag}'")

        for prefix in ('gen', 'g'):
            number = target.removeprefix(prefix)
            if number != target and is_integer(js_parse_float(number)) and 0 < js_parse_int(number) <= GEN:
                return self.want(group['gen'], js_parse_int(number), is_not, f"'{target}'")

        if target in ('all', 'natdex'):
            if not alone: raise SearchError(f"The parameter '{target}' cannot have alternative parameters.")
            if target == 'all': self.show_all = True
            else: self.natdex = not is_not
            return

        if match := re.fullmatch(r"(.*) (asc|desc)", target):
            if not alone: raise SearchError(f"The parameter '{match[2]}' cannot have alternative parameters.")
            if to_id(match[1]) not in PROPERTIES: raise SearchError(f"'{target}' did not contain a valid property.")
            self.sort = (PROPERTIES[to_id(match[1])], match[2] == 'desc')
            return

        if target in ('recovery', 'recoil', 'zrecovery', 'pivot'):
            return self.want(group['other'], target, is_not, f"{target} moves")

        # "giratina-altered" may match by its first word, but "snom special" is two terms missing a comma.
        if not target_id.isdigit() and (species := learn.exact_species(target, first_word=" " not in target)):
            return self.add_pokemon(species, is_not, alone)

        if re.search(r"[><=]", target): return self.parse_range(group, target, is_not)

        if target.startswith('priority'):
            sign = target.removeprefix('priority').strip()
            if sign not in ('', '+', '-'): raise SearchError(f"Priority type '{sign}' not recognized.")
            if is_not: raise SearchError("i can't search for !priority... try ``priority = 0`` or ``priority <= 0`` instead!")
            if 'priority' in group['range']: raise SearchError("Priority cannot be set with both shorthand and inequality range.")
            group['range']['priority'] = {'less' if sign == '-' else 'greater': 0}
            return

        for category in ('boosts', 'lowers', 'zboosts'):
            if target.startswith(f"{category} "):
                stat = to_id(target.removeprefix(category))
                stat = STAT_ALIASES.get(stat, stat)
                if stat not in STATS: raise SearchError(f"'{target.removeprefix(category).strip()}' is not a recognized stat.")
                return self.want(group[category], stat, is_not, "a stat boost")

        status = target.removesuffix('s')
        status = STATUS_ALIASES.get(status, status)
        if status in STATUSES: return self.want(group['status'], status, is_not, "a status")
        if status in VOLATILE_STATUSES: return self.want(group['volatileStatus'], status, is_not, "a volatile status")
        if status in ('trap', 'trapping'):
            for kind in ('partiallytrapped', 'trapped'): self.want(group['volatileStatus'], kind, is_not, "a volatile status")
            return

        raise SearchError(f"'{target}' could not be found in any of the search categories.")

    def add_pokemon(self, species: dict, is_not: bool, alone: bool):
        if not alone: raise SearchError("A Pokémon learnset cannot have alternative parameters.")

        for other, learns in self.pokemon:
            if other["name"] == species["name"]:
                if learns == is_not: raise SearchError("A search cannot both exclude and include the same Pokémon.")
                raise SearchError("A search should not include a Pokémon twice.")

        self.pokemon.append((species, not is_not))

    @staticmethod
    def parse_range(group: dict, target: str, is_not: bool):
        '''Reads a range, like "bp > 100", "100 < bp", or "priority = -6".'''

        if is_not: raise SearchError("You cannot use the negation symbol '!' in stat ranges.")

        operator = re.search(r"[><=]=?", target).group()
        left, right = re.sub(r"\s", "", target).split(operator, 1)
        if re.search(r"[><=]", right): raise SearchError(f"'{target}' has more than one inequality symbol... split it up, like ``bp > 50, bp < 100``!")

        flipped = not math.isnan(js_parse_float(left))
        name, value = (right, js_parse_float(left)) if flipped else (left, js_parse_float(right))

        if math.isnan(value): raise SearchError(f"No value given to compare with '{target}'.")
        if to_id(name) not in PROPERTIES: raise SearchError(f"'{target}' did not contain a valid property.")

        directions = []
        if operator[0] in '<>': directions.append('less' if (operator[0] == '<') != flipped else 'greater')
        if operator[-1] == '=': directions.append('equal')

        limits = group['range'].setdefault(PROPERTIES[to_id(name)], {})
        for direction in directions:
            if direction in limits: raise SearchError(f"Invalid property range for {PROPERTIES[to_id(name)]}.")
            limits[direction] = value

    @staticmethod
    def in_range(move: dict, name: str, limits: dict) -> bool:
        '''Whether a move's power, accuracy, PP, or priority is in a range. The accuracy of a move that
        never misses is True. An attack like that is above any limit, and never below one.'''

        value = move[name]
        if 'less' in limits and value is not True and value < limits['less']: return True
        if 'greater' in limits and ((value is True and move["category"] != 'Status') or value > limits['greater']): return True
        return 'equal' in limits and js_same(value, limits['equal'])

    def matches(self, group: dict, move: dict) -> bool:
        '''Whether a move fits one search term (any of its alternatives).'''

        # A move has exactly one of each of these, so "not fire" fits every move of another type.
        for category in ('type', 'category', 'contestType', 'target', 'gen'):
            choices = group[category]
            if choices.get(move[category]) or (False in choices.values() and move[category] not in choices): return True

        for flag, wanted in group['flags'].items():
            if (flag in move["flags"]) == wanted and not (flag == 'protect' and move["target"] in UNPROTECTABLE_TARGETS): return True

        if any(move[name] == wanted for name, wanted in group['other'].items()): return True
        if any(self.in_range(move, name, limits) for name, limits in group['range'].items()): return True

        # Moves that don't change stats at all fit neither "boosts atk" nor "!boosts atk", like on Showdown.
        for category, sign in (('boosts', 1), ('lowers', -1), ('zboosts', 1)):
            changes = move[category]
            if changes is not None and any((changes.get(stat, 0) * sign > 0) == wanted for stat, wanted in group[category].items()): return True

        for category in ('status', 'volatileStatus'):
            for status, wanted in group[category].items():
                if (status in move[category] or move["id"] in EXTRA_STATUS.get(status, ())) == wanted: return True

        return False

    def run(self) -> list[dict]:
        allowed = (None, 'Past', 'Unobtainable') if self.natdex else (None,)
        found = [move for move in moves().values() if move["isNonstandard"] in allowed and not move["isMax"]]

        for species, learns in self.pokemon:
            pool = movepool(species, self.natdex)
            found = [move for move in found if (move["id"] in pool) == learns]

        found = [move for move in found if all(self.matches(group, move) for group in self.groups)]
        found.sort(key=lambda move: move["name"])

        if self.sort:
            name, highest_first = self.sort
            found.sort(key=lambda move: -move[name] if highest_first else +move[name])

        return found


def movesearch(text: str) -> Result:
    '''Runs a !ms query. Raises SearchError with Marnie's message if the query can't be run.'''

    if len(text) > MAX_QUERY_LENGTH: raise SearchError("that search is way too long for me... try fewer terms?")

    # Empty terms, like the one after a trailing comma, are skipped.
    terms = [term for term in text.split(",") if term.strip()]
    if not terms: raise SearchError("what do you want me to search for? try something like ``!ms fire, bp > 100``.")

    search = Search()
    search.parse(terms)

    if not (search.groups or search.pokemon or search.sort):
        raise SearchError("that would be every single move, silly! add something to search for, like ``!ms fire, all``.")

    return Result(search.run(), search.show_all, search.sort and search.sort[0], search.natdex,
                  [(species["name"], learns) for species, learns in search.pokemon])
