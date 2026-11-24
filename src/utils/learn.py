'''The logic behind !learn: can a Pokemon learn these moves, and how?

This is a port of Pokemon Showdown's /learn (runLearn in server/chat-plugins/datasearch.ts, which
calls checkCanLearn and validateMoves in sim/team-validator.ts). It reads Showdown's learnsets,
converted to JSON by scripts/build_learnsets.py, so it needs no internet.

A learnset maps each move to its sources. A source is a generation and a letter, sometimes with more
after it: "9M" is a Gen 9 TM, "8L33" is level 33 in Gen 8, "7E" is a Gen 7 egg move, "6S2" is the
Pokemon's event number 2 from Gen 6, "5D" is the Gen 5 Dream World, "7V" is a Virtual Console
transfer, "8V" is a HOME transfer from Let's Go, "9T" is a tutor and "9R" is a special method.

Left out on purpose, so answers can differ from Showdown's in rare cases:
- Gens 1 and 2, which use their own learnsets and trading-back rules.
- Formats (like gen9ou) and /learnlc. Rulesets are a generation, "min source gen N", or "pentagon".
- The list of possible fathers for an egg move. Egg moves are shown without them, and a move that
  has no valid father in a past gen still counts as learnable.
- Moves that are only legal through the HOME relearner using BDSP or Legends: Arceus learnsets.
'''

import json, math, os, re
from dataclasses import dataclass, field
from thefuzz import fuzz, process
from ..constants.files import filenames, folders
from ..constants.output import aliases as marnie_aliases, thresholds
from .fetcher import Fetcher

NEWEST_GEN = 9
OLDEST_GEN = 3
MAX_QUERY_LENGTH = 300
MAX_ANSWER_LENGTH = 1900  # Discord allows 2000 characters per message

HM_GEN3 = ('cut', 'fly', 'surf', 'strength', 'flash', 'rocksmash', 'waterfall', 'dive')
HM_GEN4 = ('cut', 'fly', 'surf', 'strength', 'rocksmash', 'waterfall', 'rockclimb')
HIDDEN_WORDS = ('ha', 'hidden', 'hiddenability')

SOURCE_NAMES = {
    '7V': "virtual console transfer from gen 1-2", '8V': "Pokémon Home transfer from LGPE",
    'E': "", 'S': "event", 'D': "dream world", 'X': "traded-back ", 'Y': "traded-back event",
}

FORME_WORDS = {
    'alola': ('a', 'alola', 'alolan'),
    'galar': ('g', 'galar', 'galarian'),
    'hisui': ('h', 'hisui', 'hisuian'),
    'paldea': ('p', 'paldea', 'paldean'),
    'mega': ('m', 'mega'),
    'primal': ('p', 'primal'),
}


def to_id(text) -> str:
    '''Showdown's toID: lowercase, keeping only letters and digits.'''

    return re.sub(r"[^a-z0-9]+", "", str(text or "").lower())


def source_gen(source: str) -> int:
    return int(source[0])


def list_string(names: list[str]) -> str:
    '''Joins names the way Showdown does: "A", "A and B", or "A, B, and C".'''

    if len(names) <= 1: return "".join(names)
    if len(names) == 2: return f"{names[0]} and {names[1]}"
    return f"{', '.join(names[:-1])}, and {names[-1]}"


class Data:
    '''Showdown's species, moves, learnsets, and aliases, loaded from assets/json.'''

    def __init__(self, folder: str = os.path.join(folders.asset, folders.json)):
        def load(filename):
            with open(os.path.join(folder, filename), encoding="utf-8") as file:
                return json.load(file)

        self.learnsets = load(filenames.learnsets_json)
        self.species = load(filenames.species_json)
        self.moves = load(filenames.learn_moves_json)
        aliases = load(filenames.aliases_json)
        self.species_aliases, self.move_aliases = aliases["species"], aliases["moves"]

        for species_id, species in self.species.items(): species["id"] = species_id
        for move_id, move in self.moves.items(): move["id"] = move_id

        self.species_by_num = {}
        for species in self.species.values():
            if species["num"] > 0 and not species["forme"]:
                self.species_by_num.setdefault(species["num"], species)

    def get_species(self, name) -> dict | None:
        return self.species.get(to_id(name)) if name else None


_data = None


def data() -> Data:
    '''Loads the data the first time it is needed, so starting Marnie stays quick.'''

    global _data
    if _data is None: _data = Data()
    return _data


@dataclass
class Sources:
    '''Every way a Pokemon could have been obtained (Showdown's PokemonSources).

    sources holds exact sources, like an event or an egg. before, when not 0, also stands for
    "obtained any way at all, in this gen or earlier".'''

    sources: list = field(default_factory=list)
    before: int = 0
    after: int = 0
    is_hidden: bool = False
    baby_only: str = ''
    restricted_move: str = ''
    domain: list | None = None
    evo_carry: int = 0
    sketch_move: str = ''
    hm: str = ''
    restrictive_moves: list = field(default_factory=list)

    def size(self) -> float:
        return math.inf if self.before else len(self.sources)

    def add(self, source: str):
        if not self.sources or self.sources[-1] != source: self.sources.append(source)

    def add_gen(self, gen: int):
        self.before = max(self.before, gen)

    def intersect(self, other: 'Sources'):
        '''Keeps only the ways of obtaining the Pokemon that both sets allow.'''

        if other.before or self.before:
            # "before" means every source up to that gen, so fill those in before intersecting.
            if other.before > self.before:
                other.sources += [source for source in self.sources if source_gen(source) <= other.before]
            elif self.before > other.before:
                self.sources += [source for source in other.sources if source_gen(source) <= self.before]
            self.before = min(other.before, self.before)

        if self.sources:
            others = set(other.sources)
            self.sources = [source for source in self.sources if source in others]

        if other.restricted_move and other.restricted_move != self.restricted_move:
            if self.restricted_move:
                self.sources, self.before = [], 0
            else:
                self.restricted_move = other.restricted_move

        # Showdown keeps the first move's domain (its later filter result is thrown away), and so do we.
        if other.domain is not None and self.domain is None: self.domain = other.domain

        self.evo_carry += other.evo_carry
        self.after = max(self.after, other.after)
        if other.is_hidden: self.is_hidden = True


class Learner:
    '''Checks moves against one generation's rules, like Showdown's TeamValidator.'''

    def __init__(self, gen: int, min_source_gen: int, data: Data):
        self.gen = gen
        self.min_source_gen = min_source_gen
        self.data = data

    def species(self, name) -> dict | None:
        return self.data.get_species(name)

    def all_sources(self, species: dict) -> Sources:
        min_source_gen = max(self.min_source_gen, 3 if self.gen >= 3 else 1, species["gen"])
        return Sources(before=self.gen, after=min_source_gen)

    def learnset_parent(self, species: dict, checking_moves: bool = False) -> dict | None:
        '''Where a species' learnset continues: its base forme, its prevo, or what it changes from.'''

        if species["id"] not in self.data.learnsets and species["forme"]:
            return self.species(species["changesFrom"] or species["baseSpecies"])

        if species["prevo"]:
            prevo = self.species(species["prevo"])
            if prevo is None or prevo["gen"] > max(2, self.gen): return None
            return prevo

        if species["changesFrom"] and species["baseSpecies"] != "Kyurem":
            return self.species(species["changesFrom"])

        base = self.species(species["baseSpecies"])
        if checking_moves and base and base["prevo"]:
            # Like Cap Pikachu, which can have Pichu's egg moves in Gen 9
            while base["prevo"]:
                base = self.species(base["prevo"])
            return base

        return None

    def full_learnset(self, species: dict) -> list[tuple[dict, dict]]:
        '''The species' own learnset, then every learnset it inherits from, in order.'''

        out, checked = [], set()

        while species and species["id"] not in checked:
            checked.add(species["id"])

            if species["id"] in self.data.learnsets:
                out.append((species, self.data.learnsets[species["id"]]))
                species = self.learnset_parent(species, True)
                continue

            target = species["changesFrom"] or species["baseSpecies"]
            if target != species["name"]:
                species = self.species(target)
                continue

            if species["isNonstandard"]: return out

            if species["prevo"] and to_id(species["prevo"]) in self.data.learnsets:
                species = self.species(species["prevo"])
                continue

            return out

        return out

    def egg_moves_only(self, child: dict, father: dict | None) -> bool:
        if father and child["baseSpecies"] == father["baseSpecies"]: return False

        while father:
            if father["name"] == child["name"]: return False
            father = self.learnset_parent(father)

        return True

    def check_can_learn(self, move: dict, original: dict, set_sources: Sources) -> str | None:
        '''Returns None if the move fits the sources so far (narrowing them), or the problem.'''

        move_id = move["id"]
        gen, min_source_gen = self.gen, self.min_source_gen
        can_learn_species = []
        cant_learn_reason = None
        limit1, sketch, blocked_hm = True, False, False
        baby_only = ''
        min_learn_gen = gen
        move_sources = Sources()

        full_learnset = self.full_learnset(original)
        if not full_learnset: return " can't learn any moves at all."

        for species, learnset in full_learnset:
            checking_prevo = species["baseSpecies"] != original["baseSpecies"]
            if checking_prevo and not move_sources.size():
                if not set_sources.baby_only or not species["prevo"]: baby_only = species["id"]

            forme_cant_inherit = self.egg_moves_only(species, original)
            if forme_cant_inherit and gen < 9: break

            sources = list(learnset.get(move_id, []))

            if move_id == 'sketch':
                sketch = True
            elif 'sketch' in learnset:
                if move["nosketch"] or move["isZ"] or move["isMax"]:
                    cant_learn_reason = "can't be Sketched."
                elif move["gen"] > 7 and gen == 8:
                    cant_learn_reason = f"can't be Sketched because it's a Gen {move['gen']} move and Sketch isn't available in Gen {move['gen']}."
                else:
                    if not sources or not move_sources.size(): sketch = True
                    sources = learnset['sketch'] + sources

            can_use_home_relearner = False

            for learned in sources:
                learned_gen, kind = source_gen(learned), learned[1]

                if forme_cant_inherit and (kind != 'E' or learned_gen < 9): continue

                if (set_sources.domain is not None and f"{learned_gen}{to_id(species['baseSpecies'])}" not in set_sources.domain
                        and (kind != 'E' or learned_gen < 8)):
                    cant_learn_reason = cant_learn_reason or f"is incompatible with {', '.join(set_sources.restrictive_moves)}."
                    continue

                if learned_gen < min_source_gen and not can_use_home_relearner:
                    cant_learn_reason = cant_learn_reason or f"can't be transferred from Gen {learned_gen} to {min_source_gen}."
                    continue

                if learned_gen > gen:
                    cant_learn_reason = cant_learn_reason or f"can't be transferred from Gen {learned_gen} to {gen}."
                    continue

                if learned_gen == 9 and kind != 'S': can_use_home_relearner = True

                if original["evoRegion"] == 'Alola' and checking_prevo and learned_gen >= 8 and (gen < 9 or kind != 'E'):
                    cant_learn_reason = f"is from a {species['name']} that can't be transferred to USUM to evolve into {original['name']}."
                    continue

                if species["isNonstandard"] != 'CAP':
                    if gen >= 4 and learned_gen <= 3 and move_id in HM_GEN3:
                        cant_learn_reason = "can't be transferred from Gen 3 to 4 because it's an HM move."
                        continue
                    if gen >= 5 and learned_gen <= 4 and move_id in HM_GEN4:
                        cant_learn_reason = "can't be transferred from Gen 4 to 5 because it's an HM move."
                        continue
                    if gen >= 5 and move_id in ('defog', 'whirlpool') and learned_gen <= 4: blocked_hm = True

                # Level-up moves always count: !learn checks a level 100 Pokemon, like /learn does.

                if (learned_gen >= 8 and kind == 'E') or kind in 'LMTR':
                    if learned_gen == gen and kind != 'R':
                        # Learnable right now in this gen, by any Pokemon of the species.
                        if not move_sources.evo_carry and not baby_only: return None
                    if kind == 'R' and not move_sources.before: move_sources.restricted_move = move_id
                    limit1 = False
                    move_sources.add_gen(learned_gen)
                elif kind == 'E':
                    move_sources.add(f"{learned_gen}E{species['id'] if species['prevo'] else ''}")
                elif kind == 'S':
                    move_sources.add(f"{learned} {species['id']}")
                elif kind == 'D':
                    move_sources.add(f"{learned}{species['id']}")
                elif kind == 'V' and min_source_gen < learned_gen:
                    move_sources.add(learned)

                if kind == 'E' and learned_gen >= 8 and to_id(original["baseSpecies"]) not in can_learn_species:
                    can_learn_species.append(to_id(original["baseSpecies"]))
                if to_id(species["baseSpecies"]) not in can_learn_species:
                    can_learn_species.append(to_id(species["baseSpecies"]))
                min_learn_gen = min(min_learn_gen, learned_gen)

            if not move_sources.size():
                if ((species["evoType"] == 'levelMove' and species["evoMove"] != move["name"]) or
                        (species["id"] == 'sylveon' and move["type"] != 'Fairy')):
                    move_sources.evo_carry = 1

        if limit1 and sketch:
            if set_sources.sketch_move:
                return f" can't Sketch {move['name']} and {set_sources.sketch_move} because it can only Sketch 1 move."
            set_sources.sketch_move = move["name"]

        if blocked_hm:
            if set_sources.hm: return " can't simultaneously transfer Defog and Whirlpool from Gen 4 to 5."
            set_sources.hm = move_id

        if move["name"] not in set_sources.restrictive_moves: set_sources.restrictive_moves.append(move["name"])

        self.build_domain(original, can_learn_species, min_learn_gen, move_sources)

        if not move_sources.size():
            if cant_learn_reason: return f"'s move {move['name']} {cant_learn_reason}"
            return f" can't learn {move['name']}."

        backup = (list(set_sources.sources), set_sources.before)
        set_sources.intersect(move_sources)

        if not set_sources.size():
            set_sources.sources, set_sources.before = backup
            return f"'s moves {', '.join(set_sources.restrictive_moves)} are incompatible."

        if baby_only: set_sources.baby_only = baby_only
        return None

    def build_domain(self, original: dict, can_learn_species: list, min_learn_gen: int, move_sources: Sources):
        '''Records which (gen, species) movepools this move could come from, so a move only a prevo
        learns can't be combined with one only its evolution learns in a gen it couldn't have.'''

        next_species = original
        if next_species["id"] not in self.data.learnsets:
            next_species = self.species(next_species["changesFrom"] or next_species["baseSpecies"])

        species_count = 0

        while next_species:
            base_id = to_id(next_species["baseSpecies"])

            for gen in range(next_species["gen"], self.gen + 1):
                if (base_id in can_learn_species or
                        0 < species_count < len(can_learn_species) or
                        (species_count == 0 and gen >= min_learn_gen) or
                        (species_count == len(can_learn_species) and gen <= move_sources.before)):
                    if move_sources.domain is None: move_sources.domain = []
                    move_sources.domain.append(f"{gen}{base_id}")

            if next_species["id"] in can_learn_species: species_count += 1
            next_species = self.species(next_species["prevo"])

    def validate_moves(self, species: dict, moves: list[dict], set_sources: Sources) -> list[str]:
        name = species["name"]
        problems = []

        for move in moves:
            if problem := self.check_can_learn(move, species, set_sources):
                problems.append(f"{name}{problem}")
                break

        if set_sources.size() and set_sources.evo_carry > 3:
            if set_sources.before < 6: set_sources.before = 0
            set_sources.sources = [source for source in set_sources.sources if source[1] == 'E' and source_gen(source) >= 6]
            if not set_sources.size():
                prevo = species["prevo"]
                evo_move = species["evoMove"] or "a Fairy-type move"
                problems.append(f"{name} needs to know {evo_move} to evolve, so it can only know 3 other moves from {prevo}.")

        if problems: return problems

        if set_sources.is_hidden:
            set_sources.sources = [source for source in set_sources.sources if source_gen(source) >= 5]
            if set_sources.before < 5: set_sources.before = 0

        if set_sources.baby_only and set_sources.sources:
            baby = self.species(set_sources.baby_only)
            baby_evo = to_id(baby["evos"][0]) if baby["evos"] else ''

            def from_baby(source: str) -> bool:
                if source[1] == 'S' and source.split(' ')[1] != baby["id"]: return False
                if source[1] in 'ED' and baby_evo and source[2:] == baby_evo: return False
                return True

            set_sources.sources = [source for source in set_sources.sources if from_baby(source)]
            if not set_sources.size():
                problems.append(f"{name}'s event/egg moves are from an evolution, and are incompatible with its moves from {baby['name']}.")

        if set_sources.baby_only and set_sources.size() and self.gen > 2:
            baby = self.species(set_sources.baby_only)
            set_sources.sources = [
                source for source in set_sources.sources
                if not (baby["gen"] > source_gen(source) and not source.startswith('1ST'))
                and not (baby["gen"] > 2 and source == '7V')
            ]
            if set_sources.before < baby["gen"]: set_sources.before = 0
            if not set_sources.size():
                problems.append(f"{name} has moves from before Gen {baby['gen']}, which are incompatible with its moves from {baby['name']}.")

        return problems


@dataclass
class Query:
    '''A parsed !learn query.'''

    gen: int = NEWEST_GEN
    min_source_gen: int | None = None
    species: str = ''
    moves: list = field(default_factory=list)
    hidden: bool = False


def parse_ruleset(token: str) -> int | None:
    '''Returns the gen for a "genN" token, or None.'''

    match = re.fullmatch(r"gen(\d)", to_id(token))
    return int(match.group(1)) if match else None


def parse_query(text: str) -> Query | str:
    '''Splits "[ruleset], pokemon, move, move..." the way Showdown does. The generation can come
    first or last. Returns Marnie's message if something is wrong.'''

    targets = [target.strip() for target in text.split(",")]
    targets = [target for target in targets if target]
    query = Query()

    if targets and (gen := parse_ruleset(targets[0])) is not None:
        query.gen = gen
        targets.pop(0)
    elif len(targets) > 1 and (gen := parse_ruleset(targets[-1])) is not None:
        query.gen = gen
        targets.pop()

    while targets:
        token = to_id(targets[0])
        if token == 'pentagon':
            query.min_source_gen = 6
        elif token.startswith('minsourcegen'):
            number = token[len('minsourcegen'):]
            if not number.isdigit() or int(number) < 1:
                return f"\"{targets[0]}\" isn't a min source gen i understand... try something like ``min source gen 8``."
            query.min_source_gen = int(number)
        else:
            break
        targets.pop(0)

    if query.gen < OLDEST_GEN or query.gen > NEWEST_GEN:
        return f"i only know how pokemon learn moves in gens {OLDEST_GEN} to {NEWEST_GEN}, sorry!"

    if not targets:
        return "you have to tell me a pokemon and a move, silly! like ``!learn pikachu, surf``."

    query.species = targets.pop(0)

    for target in targets:
        if to_id(target) in HIDDEN_WORDS:
            query.hidden = True
        else:
            query.moves.append(target)

    return query


def species_candidates(query: str):
    '''The ids a species query might mean, best guess first.'''

    query_id = to_id(query)
    lowered = query.strip().lower()

    if query_id == 'nidoran' and lowered.endswith('♀'): yield 'nidoranf'
    if query_id == 'nidoran' and lowered.endswith('♂'): yield 'nidoranm'

    yield query_id

    # Marnie's own nicknames point at PokeAPI names, like "landorus-incarnate".
    alias_key = re.sub(r"\s+", "-", lowered)
    if alias_key in marnie_aliases.alias_map:
        pokeapi_name = marnie_aliases.alias_map[alias_key]
        yield to_id(pokeapi_name)
        yield to_id(pokeapi_name.split("-")[0])

    # Marnie's way of reading "mega charizard x" and "galarian zapdos"
    yield to_id(Fetcher.mon_sanitize(Fetcher.sanitize(query)))

    # PokeAPI's default forms, like "giratina-altered", are plain "giratina" on Showdown.
    words = re.split(r"[\s\-]+", lowered)
    if len(words) > 1: yield to_id(words[0])


def find_species(query: str) -> tuple[dict, bool] | None:
    '''Finds the species a query means, the way Showdown does, plus Marnie's nicknames and typo
    forgiveness. Returns the species and whether it was only a fuzzy guess.'''

    store = data()
    query_id = to_id(query)

    if query_id.isdigit():
        species = store.species_by_num.get(int(query_id))
        return (species, False) if species else None

    for candidate in species_candidates(query):
        if candidate in store.species: return store.species[candidate], False
        if candidate in store.species_aliases: return store.species[store.species_aliases[candidate]], False

        # "megaalakazam", "alakazammega", "galarianzapdos", "zapdosg", and so on
        for forme, words in FORME_WORDS.items():
            name = ''
            for word in words:
                if candidate.startswith(word): name = candidate[len(word):]
                elif candidate.endswith(word): name = candidate[:-len(word)]
            name = store.species_aliases.get(name, name)
            if name + forme in store.species: return store.species[name + forme], False

    match = process.extractOne(query_id, list(store.species), scorer=fuzz.ratio, score_cutoff=thresholds.poke_threshold)
    return (store.species[match[0]], True) if match else None


def find_move(query: str) -> tuple[dict, bool] | None:
    '''Finds the move a query means. Returns the move and whether it was only a fuzzy guess.'''

    store = data()
    query_id = to_id(query)

    if query_id in store.moves: return store.moves[query_id], False
    if query_id in store.move_aliases: return store.moves[store.move_aliases[query_id]], False

    match = process.extractOne(query_id, list(store.moves), scorer=fuzz.ratio, score_cutoff=thresholds.move_threshold)
    return (store.moves[match[0]], True) if match else None


def learn(text: str) -> str:
    '''Answers a !learn query, worded like Showdown's /learn.'''

    if len(text) > MAX_QUERY_LENGTH: return "that query is way too long for me... try fewer moves?"

    query = parse_query(text)
    if isinstance(query, str): return query

    notes = []

    found = find_species(query.species)
    if not found: return f"i don't know a pokemon called \"{query.species}\"... check your spelling?"
    species, fuzzy = found
    if fuzzy: notes.append(f"ummmm... \"{query.species}\"? perhaps you meant {species['name']}?")

    if not species["num"] or species["id"] == 'missingno':
        return f"i don't know a pokemon called \"{query.species}\"... check your spelling?"
    if species["gen"] > query.gen:
        return f"{species['name']} didn't exist yet in gen {query.gen}, silly!"

    if not query.moves:
        return f"what move do you want to know about? try something like ``!learn {species['name'].lower()}, protect``."

    moves = []
    for move_query in query.moves:
        found = find_move(move_query)
        if not found: return f"i don't know a move called \"{move_query}\"... check your spelling?"
        move, fuzzy = found
        if fuzzy: notes.append(f"ummmm... \"{move_query}\"? perhaps you meant {move['name']}?")
        if move["gen"] > query.gen: return f"{move['name']} didn't exist yet in gen {query.gen}, silly!"
        moves.append(move)

    if query.min_source_gen is not None:
        min_source_gen = query.min_source_gen
        gen_name = f"Gen {query.gen} (Min Source Gen = {min_source_gen})"
    else:
        # Showdown's Gen 9 only counts moves Gen 9 games can teach; older gens count every gen.
        min_source_gen = query.gen if query.gen >= 9 else 1
        gen_name = f"Gen {query.gen}"

    learner = Learner(query.gen, min_source_gen, data())
    set_sources = learner.all_sources(species)
    if query.hidden: set_sources.is_hidden = True

    problems = learner.validate_moves(species, moves, set_sources)
    answer = describe(species, [move["name"] for move in moves], problems, set_sources, query.gen, gen_name)

    return fit("\n".join(notes + [answer]))


def fit(answer: str) -> str:
    '''Cuts an answer down to fit in one Discord message, a line at a time.'''

    if len(answer) <= MAX_ANSWER_LENGTH: return answer

    lines = answer.split("\n")
    while len("\n".join(lines)) > MAX_ANSWER_LENGTH - 20: lines.pop()
    return "\n".join(lines + ["• ...and more"])


def describe(species: dict, move_names: list[str], problems: list[str], set_sources: Sources, gen: int, gen_name: str) -> str:
    '''Writes the answer the way Showdown's /learn does.'''

    answer = f"In {gen_name}, "
    if set_sources.is_hidden: answer += f"{species['hiddenAbility'] or 'HA'} "
    verdict = "**can't**" if problems else "**can**"
    answer += f"{species['name']} {verdict} learn {list_string(move_names)}"

    if problems:
        expected = f"{species['name']} can't learn {move_names[0]}."
        if len(problems) > 1 or len(move_names) > 1 or problems[0] != expected:
            return answer + " because:\n" + "\n".join(f"• {problem}" for problem in problems)
        return answer + "."

    lines = []
    before = set_sources.before
    sources = set_sources.sources

    if sources or before < gen: answer += " only when obtained"
    answer += " from:"

    for source in sorted(sources):
        line = f"Gen {source[0]} {SOURCE_NAMES.get(source) or SOURCE_NAMES.get(source[1], '')}"
        if source[1] == 'E':
            if len(source) > 2: line += f"{source[2:]} "
            line += "egg"
        if line not in lines: lines.append(line)

    if before:
        where = f"Gen {before} or earlier" if before < gen else "anywhere"
        if len(move_names) == 1:
            methods = "level-up/tutor/TM/HM/egg" if before >= 8 else "level-up/tutor/TM/HM"
            lines.append(f"{where} (move is {methods} in Gen {before})")
        elif gen >= 8:
            or_earlier = f" or level-up/tutor/TM/HM in Gen {before}{' to 7' if before < 7 else ''}" if before < gen else ""
            lines.append(f"{where} (all moves are level-up/tutor/TM/HM/egg in Gen {before}{or_earlier})")
        else:
            lines.append(f"{where} (all moves are level-up/tutor/TM/HM in Gen {min(gen, before)}{f' to {gen}' if before < gen else ''})")

    if set_sources.baby_only and before:
        lines.append(f"must be obtained as {data().species[set_sources.baby_only]['name']}")

    return answer + "\n" + "\n".join(f"• {line}" for line in lines)
