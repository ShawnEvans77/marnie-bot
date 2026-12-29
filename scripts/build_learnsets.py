'''Rebuilds Marnie's copy of Pokemon Showdown's data, which !learn, !ds, !ms, and !coverage read.

Showdown keeps its data as TypeScript object literals. This script downloads those files, reads
them with a small parser written for that subset of JavaScript, keeps only what those
commands need, and writes plain JSON to assets/json/:

    learnsets.json  {species id: {move id: [sources like "9M", "8L33", "7E", "6S2"]}}
    species.json    {species id: {name, gen, forme, baseSpecies, prevo, changesFrom, ...}}
    moves.json      {move id: {name, gen, type, category, priority, ...}}
    aliases.json    {"species": {alias id: species id}, "moves": {...}, "abilities": {...}}
    abilities.json  {ability id: name}
    typechart.json  {defending type: {attacking type: 0 normal, 1 weak, 2 resists, 3 immune}}
    dexsearch.json  {species id: {name, types, tier, baseStats, ...}}, every Pokemon /dexsearch looks at
    movesearch.json {move id: {name, type, category, basePower, flags, ...}}, every move /movesearch looks at
    coverage.json   {"typecharts": {gen: {types, damageTaken}}, "moves": {gen: {move id: {type, damages, ...}}}}

Run it from the repo root with:  py -m scripts.build_learnsets
Like the CSVs, the JSON is a snapshot that only changes when this is run and the result committed.'''

from src.utils.learn import to_id
import json, os, re, urllib.request

ROOT_URL = "https://raw.githubusercontent.com/smogon/pokemon-showdown/refs/heads/master/"
BASE_URL = ROOT_URL + "data/"
OUT_DIR = os.path.join("assets", "json")

# Moves whose type matchups are changed by code (onEffectiveness), which src/utils/dexsearch.py
# and src/utils/coverage.py copy by hand. The build warns if Showdown adds another one.
EFFECTIVENESS_MOVES = {'flyingpress', 'freezedry', 'thousandarrows'}


# The older gens whose folder in data/mods/ has its own type chart. The others use the next gen's.
TYPECHART_GENS = (8, 6, 5, 2, 1)

# Stands in for a value the parser skips, like a function or a regex.
SKIPPED = object()


class LiteralParser:
    '''Reads a JavaScript object literal, the way Showdown writes its data files.

    It understands objects, arrays, strings, numbers, true/false/null/undefined, comments,
    and trailing commas. Functions (methods like onHit() {...}, arrow functions, and
    function expressions) are skipped and come back as SKIPPED, then dropped from objects.'''

    def __init__(self, text: str):
        self.text = text
        self.pos = 0

    def error(self, message: str):
        line = self.text.count("\n", 0, self.pos) + 1
        raise ValueError(f"{message} at line {line}: {self.text[self.pos:self.pos + 40]!r}")

    def skip_space(self):
        text = self.text
        while self.pos < len(text):
            char = text[self.pos]
            if char in " \t\r\n":
                self.pos += 1
            elif text.startswith("//", self.pos):
                end = text.find("\n", self.pos)
                self.pos = len(text) if end == -1 else end
            elif text.startswith("/*", self.pos):
                end = text.find("*/", self.pos)
                if end == -1: self.error("unclosed comment")
                self.pos = end + 2
            else:
                return

    def peek(self) -> str:
        self.skip_space()
        return self.text[self.pos] if self.pos < len(self.text) else ""

    def expect(self, char: str):
        if self.peek() != char: self.error(f"expected {char!r}")
        self.pos += 1

    def parse_value(self):
        char = self.peek()

        if char == "{": return self.parse_object()
        if char == "[": return self.parse_array()
        if char in "\"'`": return self.parse_string()
        if char == "-" or char.isdigit(): return self.parse_number()
        if char == "(": return self.skip_arrow_function()

        word = self.parse_identifier()

        if word == "true": return True
        if word == "false": return False
        if word in ("null", "undefined"): return None
        if word in ("function", "async"): return self.skip_function_after_keyword()

        self.error(f"unexpected word {word!r}")

    def parse_object(self) -> dict:
        self.expect("{")
        result = {}

        while self.peek() != "}":
            if self.text.startswith("...", self.pos): self.error("spread syntax isn't supported")

            key = self.parse_key()

            if self.peek() == "(":
                # A method, like onHit(target) { ... }
                self.skip_method_rest()
                value = SKIPPED
            else:
                self.expect(":")
                value = self.parse_value()

            if value is not SKIPPED: result[key] = value
            if self.peek() == ",": self.pos += 1

        self.pos += 1
        return result

    def parse_array(self) -> list:
        self.expect("[")
        result = []

        while self.peek() != "]":
            value = self.parse_value()
            if value is not SKIPPED: result.append(value)
            if self.peek() == ",": self.pos += 1

        self.pos += 1
        return result

    def parse_key(self) -> str:
        char = self.peek()
        if char in "\"'": return self.parse_string()
        if char.isdigit(): return str(self.parse_number())

        key = self.parse_identifier()

        # Methods can have modifiers, like `async onHit() {}` or `get name() {}`
        if key in ("async", "get", "set") and self.peek() not in (":", "(", ",", "}"):
            key = self.parse_identifier()

        return key

    def parse_identifier(self) -> str:
        self.skip_space()
        match = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*").match(self.text, self.pos)
        if not match: self.error("expected a name")
        self.pos = match.end()
        return match.group()

    def parse_string(self) -> str:
        quote = self.text[self.pos]
        self.pos += 1
        chars = []

        while True:
            if self.pos >= len(self.text): self.error("unclosed string")
            char = self.text[self.pos]

            if char == quote:
                self.pos += 1
                return "".join(chars)

            if char == "\\":
                escaped = self.text[self.pos + 1]
                if escaped == "u":
                    chars.append(chr(int(self.text[self.pos + 2:self.pos + 6], 16)))
                    self.pos += 6
                    continue
                chars.append({"n": "\n", "t": "\t", "r": "\r"}.get(escaped, escaped))
                self.pos += 2
                continue

            if quote == "`" and self.text.startswith("${", self.pos):
                self.error("template strings with ${} aren't supported")

            chars.append(char)
            self.pos += 1

    def parse_number(self):
        match = re.compile(r"-?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?").match(self.text, self.pos)
        if not match: self.error("expected a number")
        self.pos = match.end()
        number = float(match.group())
        return int(number) if number.is_integer() and "." not in match.group() else number

    def skip_balanced(self, opener: str, closer: str):
        '''Skips from an opening bracket to its matching closer, stepping over strings and comments.'''

        self.expect(opener)
        depth = 1

        while depth:
            if self.pos >= len(self.text): self.error(f"unclosed {opener!r}")
            char = self.text[self.pos]

            if char in "\"'`":
                self.skip_string()
                continue
            if self.text.startswith("//", self.pos) or self.text.startswith("/*", self.pos):
                self.skip_space()
                continue

            if char == opener: depth += 1
            elif char == closer: depth -= 1
            self.pos += 1

    def skip_string(self):
        '''Skips a string inside code. Unlike parse_string, template strings may hold ${...}.'''

        quote = self.text[self.pos]
        self.pos += 1

        while True:
            if self.pos >= len(self.text): self.error("unclosed string")
            char = self.text[self.pos]

            if char == quote:
                self.pos += 1
                return
            if char == "\\":
                self.pos += 2
                continue
            if quote == "`" and self.text.startswith("${", self.pos):
                self.pos += 1
                self.skip_balanced("{", "}")
                continue

            self.pos += 1

    def skip_type_annotation(self):
        '''Skips a TypeScript return type, like `: boolean`, before a function body.'''

        if self.peek() == ":":
            self.pos += 1
            while self.peek() not in ("{", "=", ""):
                self.pos += 1

    def skip_method_rest(self):
        self.skip_balanced("(", ")")
        self.skip_type_annotation()
        self.skip_balanced("{", "}")

    def skip_function_after_keyword(self):
        if self.peek() != "(": self.parse_identifier()  # `async function` or a named function
        if self.peek() != "(": self.parse_identifier()
        self.skip_method_rest()
        return SKIPPED

    def skip_arrow_function(self):
        self.skip_balanced("(", ")")
        self.skip_type_annotation()
        self.skip_space()
        if not self.text.startswith("=>", self.pos): self.error("expected =>")
        self.pos += 2

        if self.peek() == "{":
            self.skip_balanced("{", "}")
        else:
            # An expression body runs until the comma or bracket that ends this value.
            depth = 0
            while self.pos < len(self.text):
                char = self.text[self.pos]
                if char in "([{": depth += 1
                elif char in ")]}":
                    if depth == 0: break
                    depth -= 1
                elif char == "," and depth == 0: break
                self.pos += 1

        return SKIPPED


def parse_export(text: str, name: str) -> dict:
    '''Parses `export const <name>: SomeType = { ... };` and returns the object.'''

    match = re.search(rf"export const {name}\b[^=]*=\s*", text)
    if not match: raise ValueError(f"couldn't find export {name}")

    parser = LiteralParser(text)
    parser.pos = match.end()
    return parser.parse_value()


def species_gen(entry: dict) -> int:
    '''Works out a species' generation the way Showdown's Species constructor does.'''

    if entry.get("gen"): return entry["gen"]

    num, forme = entry.get("num", 0), entry.get("forme", "")
    is_mega, is_primal = "Mega" in forme, forme == "Primal"

    if num < 1: return 0
    if num >= 906 or "Paldea" in forme: return 9
    if num >= 810 or forme in ("Gmax", "Galar", "Galar-Zen", "Hisui"): return 8
    if num >= 722 or forme.startswith("Alola") or forme == "Starter": return 7
    if num >= 650 or is_mega or is_primal: return 6
    if num >= 494: return 5
    if num >= 387: return 4
    if num >= 252: return 3
    if num >= 152: return 2
    return 1


def move_gen(entry: dict) -> int:
    '''Works out a move's generation the way Showdown's Move constructor does.'''

    if entry.get("gen"): return entry["gen"]

    num = entry.get("num", 0)
    for minimum, gen in ((827, 9), (743, 8), (622, 7), (560, 6), (468, 5), (355, 4), (252, 3), (166, 2), (1, 1)):
        if num >= minimum and not (gen == 9 and entry.get("isMax")): return gen
    return 0


def build_species(pokedex: dict, formats_data: dict) -> dict:
    '''Keeps the species fields !learn uses, with Showdown's defaults filled in. Whether a species
    is nonstandard (CAP, Past, and so on) lives in formats-data.ts, not pokedex.ts.'''

    species = {}

    for species_id, entry in pokedex.items():
        if entry.get("isCosmeticForme"):
            # Showdown fills a cosmetic forme in from its base species, like Gastrodon-East from Gastrodon.
            base = {key: value for key, value in pokedex[to_id(entry["baseSpecies"])].items() if key != "cosmeticFormes"}
            entry = {**base, **entry}

        name = entry["name"]
        forme = entry.get("forme", "")
        base_species = entry.get("baseSpecies", name)
        is_mega_or_primal = "Mega" in forme or forme == "Primal"
        battle_only = entry.get("battleOnly") or (base_species if is_mega_or_primal else None)
        changes_from = entry.get("changesFrom") or (battle_only if battle_only != base_species else base_species)
        if isinstance(changes_from, list): changes_from = changes_from[0]

        species[species_id] = {
            "name": name,
            "num": entry.get("num", 0),
            "gen": species_gen(entry),
            "forme": forme,
            "baseSpecies": base_species,
            "prevo": entry.get("prevo", ""),
            "evos": entry.get("evos", []),
            "hiddenAbility": entry.get("abilities", {}).get("H"),
            "changesFrom": changes_from,
            "isNonstandard": formats_data.get(species_id, {}).get("isNonstandard") or entry.get("isNonstandard"),
            "evoRegion": entry.get("evoRegion"),
            "evoType": entry.get("evoType"),
            "evoMove": entry.get("evoMove"),
        }

        # Cosmetic formes, like Gastrodon-East, share their base species' data.
        for cosmetic in entry.get("cosmeticFormes", []):
            if to_id(cosmetic) not in pokedex:
                species[to_id(cosmetic)] = {**species[species_id], "name": cosmetic}

    return species


def build_moves(moves: dict) -> dict:
    '''Keeps the move fields !learn and !ds use.'''

    return {
        move_id: {
            "name": entry["name"],
            "gen": move_gen(entry),
            "type": entry.get("type"),
            "category": entry.get("category"),
            "priority": entry.get("priority") or 0,
            "selfSwitch": bool(entry.get("selfSwitch")),
            "ohko": bool(entry.get("ohko")),
            "fixedDamage": entry.get("damage") is not None,
            "isZ": bool(entry.get("isZ")),
            "isMax": bool(entry.get("isMax")),
            "nosketch": bool(entry.get("flags", {}).get("nosketch")),
        }
        for move_id, entry in moves.items()
    }


def trapping_moves(moves_text: str) -> set[str]:
    '''The moves that trap their target with code: an onHit, on its own or inside "secondary" or "self",
    that adds the "trapped" volatile. /movesearch looks for the same thing in the compiled functions.'''

    found, move, section, inner = set(), None, None, None

    for line in moves_text.splitlines():
        if match := re.match(r"\t([a-z0-9]+): \{", line): move, section, inner = match.group(1), None, None
        elif match := re.match(r"\t\t(\w+)", line): section, inner = match.group(1), None
        elif match := re.match(r"\t\t\t(\w+)", line): inner = match.group(1)

        if re.search(r"\b(?:target|pokemon)\.addVolatile\(['\"]trapped['\"],", line):
            if section == "onHit" or (section in ("secondary", "self") and inner == "onHit"): found.add(move)

    return found


def build_movesearch(moves: dict, moves_text: str) -> dict:
    '''Builds what /movesearch checks for every move, with the defaults from Showdown's Move constructor.
    An empty object counts as true in JavaScript, so optional objects are compared with None.'''

    trapping = trapping_moves(moves_text)

    def build(move_id: str, entry: dict) -> dict:
        flags = entry.get("flags", {})
        secondary = entry.get("secondary")
        secondaries = entry.get("secondaries") or ([secondary] if secondary is not None else [])
        z_move = entry.get("zMove") or {}

        computed = {
            "secondary": bool(secondaries) or bool(entry.get("hasSheerForceBoost")),
            "zmove": bool(entry.get("isZ")),
            "highcrit": bool(entry.get("willCrit")) or (entry.get("critRatio") or 1) > 1,
            "multihit": bool(entry.get("multihit")),
            "protection": bool(entry.get("stallingMove")) and move_id != "endure",
            "ohko": bool(entry.get("ohko")),
        }

        def first_boosts(*holders):
            # The first of these that has stat changes is the only one that counts.
            return next((holder["boosts"] for holder in holders if holder and holder.get("boosts") is not None), None)

        volatiles = [part.get("volatileStatus") for part in (entry, *secondaries)]
        if move_id in trapping: volatiles.append("trapped")

        return {
            "name": entry["name"],
            "gen": move_gen(entry),
            "type": entry["type"],
            "category": entry["category"],
            "target": entry["target"],
            "contestType": entry.get("contestType") or "Cool",
            "basePower": entry["basePower"],
            "accuracy": entry["accuracy"],
            "pp": entry["pp"],
            "priority": entry.get("priority") or 0,
            "flags": sorted({*flags, *(flag for flag, has in computed.items() if has)}),
            "isMax": bool(entry.get("isMax")),
            "isNonstandard": entry.get("isNonstandard"),
            "recovery": entry.get("drain") is not None or "heal" in flags,
            "zrecovery": z_move.get("effect") == "heal",
            "recoil": entry.get("recoil") is not None or bool(entry.get("hasCrashDamage")),
            "pivot": bool(entry.get("selfSwitch")) and move_id not in ("revivalblessing", "batonpass"),
            "boosts": first_boosts(entry, (secondary or {}).get("self"), entry.get("selfBoost")),
            "lowers": first_boosts(entry, secondary, entry.get("self")),
            "zboosts": z_move.get("boost"),
            "status": sorted({part["status"] for part in (entry, *secondaries) if part.get("status")}),
            "volatileStatus": sorted({volatile for volatile in volatiles if volatile}),
        }

    return {move_id: build(move_id, entry) for move_id, entry in moves.items()}


def build_aliases(aliases: dict, species: dict, moves: dict, abilities: dict) -> dict:
    '''Splits Showdown's aliases by what they point at: a species, a move, or an ability.
    Aliases for formats and items are left out.'''

    result = {"species": {}, "moves": {}, "abilities": {}}

    for alias, target in aliases.items():
        target_id = to_id(target)
        if target_id in species: result["species"][alias] = target_id
        elif target_id in moves: result["moves"][alias] = target_id
        elif target_id in abilities: result["abilities"][alias] = target_id

    # Showdown checks aliases first, so an alias always wins over a move or ability with the same id.
    # The split above only matches that if no alias is also a move or ability id. Check that it isn't.
    clashes = [alias for alias in aliases if alias in moves or alias in abilities]
    if clashes: raise ValueError(f"aliases that are also move or ability ids: {clashes}")

    return result


def build_typechart(typechart: dict) -> dict:
    '''Keeps how much damage each type takes from each attacking type, by type name.'''

    return {
        type_id.capitalize(): {attacker: code for attacker, code in entry["damageTaken"].items() if attacker[0].isupper()}
        for type_id, entry in typechart.items()
    }


def inherit(parent: dict, child: dict) -> dict:
    '''Lays an older gen's data over the next gen's, the way Showdown's loadData does. The child's entries
    come first, which is why older gens list their types in a different order.'''

    merged = {}

    for key, entry in child.items():
        if entry is None: continue
        if entry.get("inherit"): entry = {**parent.get(key, {}), **{name: value for name, value in entry.items() if name != "inherit"}}
        merged[key] = entry

    return merged | {key: entry for key, entry in parent.items() if key not in child}


def parse_power_moves(text: str) -> dict:
    '''Parses a moves.ts, and marks the moves whose power is worked out by code (basePowerCallback),
    since the parser drops functions.'''

    moves, current = parse_export(text, "Moves"), None

    for line in text.splitlines():
        if match := re.match(r"\t(\w+): \{", line): current = match.group(1)
        elif match := re.match(r"\t\tbasePowerCallback(.*)", line):
            moves[current]["basePowerCallback"] = not match.group(1).startswith((": undefined", ": null"))

    return moves


def build_coverage(moves_texts: dict[int, str], typechart_texts: dict[int, str]) -> dict:
    '''Builds what /coverage checks, for every gen. Both arguments are {gen: file}, and need gen 9.
    Gen 9 lists every move, and older gens only list the moves that were different.'''

    moves, typechart = {}, {}
    result = {"typecharts": {}, "moves": {}}

    for gen in range(9, 0, -1):
        moves = inherit(moves, parse_power_moves(moves_texts[gen]))
        if gen in typechart_texts: typechart = inherit(typechart, parse_export(typechart_texts[gen], "TypeChart"))

        result["typecharts"][str(gen)] = {
            "types": [type_id.capitalize() for type_id, entry in typechart.items() if not entry.get("isNonstandard")],
            "damageTaken": {
                type_name: {attacker: code for attacker, code in codes.items() if code}
                for type_name, codes in build_typechart(typechart).items()
            },
        }

        details = {
            move_id: {
                "type": entry["type"],
                "damages": bool(entry.get("basePower") or entry.get("basePowerCallback")),
                "ignoresImmunity": entry.get("ignoreImmunity", entry["category"] == "Status") not in (False, None),
            }
            for move_id, entry in moves.items()
        }
        newest = result["moves"].get("9", {})
        result["moves"][str(gen)] = {move_id: entry for move_id, entry in details.items() if entry != newest.get(move_id)}

    return result


def js_to_id(value) -> str:
    '''Showdown's toID, which turns anything that isn't a string or a number (like a list) into "".'''

    if isinstance(value, (int, float)): value = str(value)
    if not isinstance(value, str): return ""
    return to_id(value)


def lc_banned_ids(banlist: list[str], pokedex: dict, aliases: dict) -> tuple[set, set]:
    '''Reads the Pokemon in a format's banlist the way Showdown's validateBanRule does. Returns the
    species ids banned on their own and the base species ids whose every forme is banned.'''

    species_bans, base_bans = set(), set()

    for rule in banlist:
        rule_id = to_id(rule)
        target = to_id(aliases.get(rule_id, rule_id))

        if target in pokedex:
            entry = pokedex[target]
            if (entry.get("otherFormes") or entry.get("cosmeticFormes")) and rule_id == target:
                base_bans.add(target)
            else:
                species_bans.add(target)
        elif target.endswith("base") and target[:-4] in pokedex:
            species_bans.add(target[:-4])

    return species_bans, base_bans


def parse_format_banlist(formats_text: str, format_name: str) -> list[str]:
    '''Finds a format in config/formats.ts and returns its banlist.'''

    start = formats_text.find(f'name: "{format_name}"')
    if start == -1: raise ValueError(f"couldn't find the format {format_name}")

    end = formats_text.find("name: ", start + 1)
    match = re.compile(r"banlist:\s*").search(formats_text, start, end)
    if not match: return []

    parser = LiteralParser(formats_text)
    parser.pos = match.end()
    return parser.parse_value()


def build_dexsearch(pokedex: dict, formats_data: dict, learnsets_raw: dict, aliases: dict, lc_banlist: list[str]) -> dict:
    '''Builds every Pokemon /dexsearch looks at (Showdown's species.all()), the way Showdown's
    DexSpecies.getByID fills in each one: tiers fall back to the base species, cosmetic formes copy
    their base species, and nfe only counts evolutions that exist.'''

    def nonstandard(species_id: str):
        if species_id not in pokedex: return "Custom"  # Showdown's made-up stand-in for a missing species
        fd, entry = formats_data.get(species_id, {}), pokedex[species_id]
        return fd["isNonstandard"] if "isNonstandard" in fd else entry.get("isNonstandard")

    def build(species_id: str) -> dict:
        entry = pokedex[species_id]
        base_tags = pokedex[to_id(entry["baseSpecies"])].get("tags") if entry.get("baseSpecies") else None
        data = {"tags": base_tags, **entry, **formats_data.get(species_id, {})}

        name = data["name"]
        forme = data.get("forme", "")
        base_species = data.get("baseSpecies") or name
        is_mega, is_primal = "Mega" in forme, forme == "Primal"
        battle_only = data.get("battleOnly") or (base_species if is_mega or is_primal else None)

        tier, doubles_tier = data.get("tier", ""), data.get("doublesTier", "")
        if not tier and not doubles_tier and not data.get("natDexTier") and base_species != name:
            if base_species == "Mimikyu":
                source = formats_data[to_id(base_species)]
            elif species_id.endswith("totem"):
                source = formats_data.get(species_id[:-5], {})
            elif battle_only:
                source = formats_data.get(js_to_id(battle_only), {})
            else:
                source = formats_data[to_id(base_species)]
            tier = source.get("tier") or "Illegal"
            doubles_tier = source.get("doublesTier") or tier
        tier = tier or "Illegal"
        doubles_tier = doubles_tier or tier

        species_nonstandard = data.get("isNonstandard")
        nfe = any(
            not nonstandard(to_id(evo)) or nonstandard(to_id(evo)) in (species_nonstandard, "Unobtainable")
            for evo in data.get("evos", [])
        )

        return {
            "name": name,
            "num": data.get("num", 0),
            "gen": species_gen(data),
            "forme": forme,
            "baseSpecies": base_species,
            "prevo": data.get("prevo", ""),
            "types": data.get("types", []),
            "abilities": list(data.get("abilities", {}).values()),
            "baseStats": data.get("baseStats", {"hp": 0, "atk": 0, "def": 0, "spa": 0, "spd": 0, "spe": 0}),
            "weightkg": data.get("weightkg", 0),
            "heightm": data.get("heightm", 0),
            "color": data.get("color", ""),
            "eggGroups": data.get("eggGroups", []),
            "restricted": "Restricted Legendary" in (data.get("tags") or []),
            "tier": tier,
            "doublesTier": doubles_tier,
            "battleOnly": battle_only,
            "isNonstandard": species_nonstandard,
            "nfe": nfe,
        }

    result = {}

    for species_id, entry in pokedex.items():
        if not entry.get("isCosmeticForme"):
            result[species_id] = build(species_id)

    for species_id, entry in pokedex.items():
        if entry.get("isCosmeticForme"):
            # Showdown reaches these through an alias to the base species, then lays the forme over it.
            # A cosmetic forme only has its own name, forme, and color.
            base = result[to_id(aliases[species_id])]
            result[species_id] = {
                **base, "name": f"{base['baseSpecies']}-{entry['forme']}", "forme": entry["forme"],
                "baseSpecies": entry["baseSpecies"], "color": entry.get("color", base["color"]),
            }

    # /ds lc also finds first-stage Pokemon in other tiers if Gen 9 LC allows them
    # (the LC check in runDexsearch, using RuleTable.isBannedSpecies).
    species_bans, base_bans = lc_banned_ids(lc_banlist, pokedex, aliases)

    for species_id, mon in result.items():
        banned = (species_id in species_bans or to_id(mon["baseSpecies"]) in base_bans
                  or bool(mon["isNonstandard"]))
        learnset = learnsets_raw.get(species_id)
        if learnset is not None and learnset.get("eventData") and learnset.get("eventOnly"):
            event_ok = any(event.get("level") and event["level"] <= 5 for event in learnset["eventData"])
        else:
            event_ok = True
        mon["lcEligible"] = not mon["prevo"] and mon["nfe"] and not banned and event_ok
        for key in ("isNonstandard", "prevo", "nfe"): del mon[key]

    return result


def check_effectiveness_moves(moves_text: str):
    '''Warns if a move other than the known ones changes its type matchups with code.'''

    found, current = set(), None
    for line in moves_text.splitlines():
        if match := re.match(r"\t([a-z0-9]+): \{", line): current = match.group(1)
        if line.startswith("\t\tonEffectiveness("): found.add(current)

    if found != EFFECTIVENESS_MOVES:
        print(f"WARNING: moves with onEffectiveness changed to {sorted(found)}; update src/utils/dexsearch.py and coverage.py")


def download(filename: str, base_url: str = BASE_URL) -> str:
    with urllib.request.urlopen(base_url + filename, timeout=60) as response:
        return response.read().decode("utf-8")


def main():
    learnsets_raw = parse_export(download("learnsets.ts"), "Learnsets")
    pokedex_raw = parse_export(download("pokedex.ts"), "Pokedex")
    moves_text = download("moves.ts")
    moves_raw = parse_export(moves_text, "Moves")
    aliases_raw = parse_export(download("aliases.ts"), "Aliases")
    formats_data_raw = parse_export(download("formats-data.ts"), "FormatsData")
    abilities_raw = parse_export(download("abilities.ts"), "Abilities")
    typechart_text = download("typechart.ts")
    typechart_raw = parse_export(typechart_text, "TypeChart")
    old_moves_texts = {gen: download(f"mods/gen{gen}/moves.ts") for gen in range(1, 9)}
    old_typechart_texts = {gen: download(f"mods/gen{gen}/typechart.ts") for gen in TYPECHART_GENS}
    lc_banlist = parse_format_banlist(download("config/formats.ts", ROOT_URL), "[Gen 9] LC")

    check_effectiveness_moves(moves_text)

    species = build_species(pokedex_raw, formats_data_raw)
    moves = build_moves(moves_raw)
    learnsets = {species_id: entry["learnset"] for species_id, entry in learnsets_raw.items() if "learnset" in entry}
    abilities = {ability_id: entry["name"] for ability_id, entry in abilities_raw.items()}
    aliases = build_aliases(aliases_raw, species, moves, abilities)
    alias_ids = {alias: to_id(target) for alias, target in aliases_raw.items()}
    dexsearch = build_dexsearch(pokedex_raw, formats_data_raw, learnsets_raw, alias_ids, lc_banlist)
    typechart = build_typechart(typechart_raw)
    movesearch = build_movesearch(moves_raw, moves_text)
    coverage = build_coverage({9: moves_text, **old_moves_texts}, {9: typechart_text, **old_typechart_texts})

    os.makedirs(OUT_DIR, exist_ok=True)

    outputs = (("learnsets.json", learnsets), ("species.json", species), ("moves.json", moves), ("aliases.json", aliases),
               ("abilities.json", abilities), ("typechart.json", typechart), ("dexsearch.json", dexsearch),
               ("movesearch.json", movesearch), ("coverage.json", coverage))

    for filename, data in outputs:
        with open(os.path.join(OUT_DIR, filename), "w", encoding="utf-8", newline="\n") as file:
            json.dump(data, file, separators=(",", ":"), sort_keys=True)

    print(f"{len(learnsets)} learnsets, {len(species)} species, {len(moves)} moves, {len(abilities)} abilities, "
          f"{len(dexsearch)} dexsearch pokemon, {len(aliases['species'])} species aliases, "
          f"{len(aliases['moves'])} move aliases, {len(aliases['abilities'])} ability aliases")


if __name__ == "__main__":
    main()
