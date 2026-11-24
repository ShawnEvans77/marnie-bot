'''Rebuilds Marnie's copy of Pokemon Showdown's learnset data, which !learn reads.

Showdown keeps its data as TypeScript object literals. This script downloads five of those files,
reads them with a small parser written for that subset of JavaScript, keeps only what !learn
needs, and writes plain JSON to assets/json/:

    learnsets.json  {species id: {move id: [sources like "9M", "8L33", "7E", "6S2"]}}
    species.json    {species id: {name, gen, forme, baseSpecies, prevo, changesFrom, ...}}
    moves.json      {move id: {name, gen, ...}}
    aliases.json    {"species": {alias id: species id}, "moves": {alias id: move id}}

Run it from the repo root with:  py -m scripts.build_learnsets
Like the CSVs, the JSON is a snapshot that only changes when this is run and the result committed.'''

import json, os, re, sys, urllib.request

BASE_URL = "https://raw.githubusercontent.com/smogon/pokemon-showdown/refs/heads/master/data/"
OUT_DIR = os.path.join("assets", "json")


def to_id(text) -> str:
    '''Showdown's toID: lowercase, keeping only letters and digits.'''

    return re.sub(r"[^a-z0-9]+", "", str(text).lower())


class Skipped:
    '''Stands in for a value the parser skips, like a function or a regex.'''


SKIPPED = Skipped()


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
    '''Keeps the move fields !learn uses.'''

    return {
        move_id: {
            "name": entry["name"],
            "gen": move_gen(entry),
            "type": entry.get("type"),
            "isNonstandard": entry.get("isNonstandard"),
            "isZ": bool(entry.get("isZ")),
            "isMax": bool(entry.get("isMax")),
            "nosketch": bool(entry.get("flags", {}).get("nosketch")),
        }
        for move_id, entry in moves.items()
    }


def build_aliases(aliases: dict, species: dict, moves: dict) -> dict:
    '''Splits Showdown's aliases into the ones that point at a species and the ones that point at a move.
    Aliases for formats, items, and abilities are left out.'''

    result = {"species": {}, "moves": {}}

    for alias, target in aliases.items():
        target_id = to_id(target)
        if target_id in species: result["species"][alias] = target_id
        elif target_id in moves: result["moves"][alias] = target_id

    return result


def download(filename: str) -> str:
    with urllib.request.urlopen(BASE_URL + filename, timeout=60) as response:
        return response.read().decode("utf-8")


def main():
    learnsets_raw = parse_export(download("learnsets.ts"), "Learnsets")
    pokedex_raw = parse_export(download("pokedex.ts"), "Pokedex")
    moves_raw = parse_export(download("moves.ts"), "Moves")
    aliases_raw = parse_export(download("aliases.ts"), "Aliases")
    formats_data_raw = parse_export(download("formats-data.ts"), "FormatsData")

    species = build_species(pokedex_raw, formats_data_raw)
    moves = build_moves(moves_raw)
    learnsets = {species_id: entry["learnset"] for species_id, entry in learnsets_raw.items() if "learnset" in entry}
    aliases = build_aliases(aliases_raw, species, moves)

    os.makedirs(OUT_DIR, exist_ok=True)

    for filename, data in (("learnsets.json", learnsets), ("species.json", species), ("moves.json", moves), ("aliases.json", aliases)):
        with open(os.path.join(OUT_DIR, filename), "w", encoding="utf-8", newline="\n") as file:
            json.dump(data, file, separators=(",", ":"), sort_keys=True)

    print(f"{len(learnsets)} learnsets, {len(species)} species, {len(moves)} moves, "
          f"{len(aliases['species'])} species aliases, {len(aliases['moves'])} move aliases")


if __name__ == "__main__":
    sys.exit(main())
