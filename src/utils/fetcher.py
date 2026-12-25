from ..constants.api import urls, language
from ..constants.output import aliases, formatters, nationalities, prefixes
from ..lists.abstracted.list import List
from . import game_lists
from .dex import DexEntry, art_url, title
from .text import shorten
from collections.abc import Callable
from typing import NamedTuple
from requests.adapters import HTTPAdapter
from thefuzz import fuzz
from urllib3.util.retry import Retry
import requests, pandas

def build_session() -> requests.Session:
    '''Builds the one session every PokeAPI request goes through. A session keeps its connection
    open between requests, so only the first lookup pays to set the connection up.
    A request that fails because the connection dropped, or because PokeAPI had a brief
    server error, is tried one more time.'''

    session = requests.Session()
    retries = Retry(total=1, backoff_factor=0.2, status_forcelist=(502, 503, 504), allowed_methods=("GET",))
    adapter = HTTPAdapter(max_retries=retries)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session

class Kind(NamedTuple):
    '''One kind of thing Marnie can look up: what it's called, the names that exist, the PokeAPI
    URL those names go on the end of, and the function that writes its !dt text.'''

    label: str
    names: List
    url: str
    describe: Callable

class Found(NamedTuple):
    '''What a query turned out to mean: its kind, its name, PokeAPI's answer, and whether it was
    only a fuzzy match.'''

    kind: Kind
    name: str
    response: requests.models.Response
    fuzzy: bool

class Fetcher:
    '''The Fetcher class is a wrapper for PokeAPI. Queries should be sent to the dt() function, 
    which parses the query to determine if it is a move, item, ability, or Pokemon.
    After determining what type of object the query is, it invokes the appropiate subroutine to find the appropiate data.
    The class imports a constants module that contains Pokemon aliases and lists of items.
    
    Attributes:
        kinds - Every kind of thing a query can be, in the order they are tried. Pokemon come first.
        session - The shared connection to PokeAPI.
        timeout - How many seconds one request may take before it is given up on.
    '''

    session = build_session()
    timeout = 10

    @staticmethod
    def get(url: str) -> requests.models.Response:
        '''Makes a PokeAPI request on the shared session. Nothing is remembered between calls,
        so the data is always fresh. Raises a requests.RequestException if PokeAPI can't be
        reached, takes too long, or answers with an error.'''

        response = Fetcher.session.get(url, timeout=Fetcher.timeout)
        response.raise_for_status()
        return response

    def __init__(self):
        self.kinds = (
            Kind("pokemon", game_lists.pokemon, urls.poke_url, self.dt_pokemon),
            Kind("item", game_lists.items, urls.item_url, self.dt_item),
            Kind("move", game_lists.moves, urls.move_url, self.dt_move),
            Kind("ability", game_lists.abilities, urls.ability_url, self.dt_ability),
        )

    def dt(self, query: str) -> str:
        '''Returns a query on a specified Pokemon item. Invokes the appropiate subroutine depending on if the input query
        is a Pokemon, item, ability, or move.'''

        found = self.find(query)

        if not found: return Fetcher.unknown(query)

        note = Fetcher.fuzzy(query, found[0].name) if found[0].fuzzy else ""

        return note + "\n".join(match.kind.describe(match.name, match.response) for match in found)

    def dex(self, query: str) -> DexEntry | str:
        '''Looks a query up the same way dt() does, but returns everything the !dex embed needs
        instead of text. Returns Marnie's "i don't know" message if the query matches nothing.

        For a Pokemon it also asks PokeAPI for the species (dex entry, egg groups, and so on) and
        its evolution chain. Those two are extras: if either can't be fetched, it is left as None
        and the embed simply leaves that part out.

        If the name belongs to more than one thing, the others are in the entry's "also".'''

        found = self.find(query)

        if not found: return Fetcher.unknown(query)

        entry, *entry_also = [DexEntry(kind=match.kind.label, name=match.name, data=match.response.json()) for match in found]
        entry.also = entry_also

        if found[0].fuzzy: entry.note = Fetcher.fuzzy(query, entry.name).strip()

        if entry.kind == "pokemon":
            entry.species = Fetcher.get_extra((entry.data.get('species') or {}).get('url'))
            entry.evolution = Fetcher.get_extra(((entry.species or {}).get('evolution_chain') or {}).get('url'))

        return entry

    def find(self, query: str) -> list[Found]:
        '''Works out what a query means and requests it from PokeAPI. Tries, in order: an exact name,
        then a Pokemon alias, dex number, or flavor, then the closest fuzzy match in any list.
        Returns an empty list if nothing matches.

        There is almost always one match. A few names are shared, like the item and the move
        Metronome, and then every one of them is returned.'''

        sanitized_query = Fetcher.sanitize(query)

        def request(kind: Kind, name: str, fuzzy: bool = False) -> Found:
            return Found(kind, name, Fetcher.get(kind.url+name), fuzzy)

        def spellings(kind: Kind) -> list[str]:
            if kind.label != "pokemon": return [sanitized_query]

            # PokeAPI writes "mega alakazam" as "alakazam-mega", so that order is tried first.
            return [Fetcher.mon_sanitize(sanitized_query), sanitized_query]

        exact = []

        for kind in self.kinds:
            if name := next((name for name in spellings(kind) if name in kind.names), None):
                try:
                    exact.append(request(kind, name))
                except requests.RequestException:
                    # The other things with this name are extras, so losing one doesn't lose the answer.
                    if not exact: raise

        # Celebrate is a move, and also an ability from a spin-off that PokeAPI says nothing about.
        # Extra matches like that ability are left out.
        if exact: return exact[:1] + [match for match in exact[1:] if Fetcher.get_effect(match.response.json())]

        if name := Fetcher.special_name(sanitized_query):
            return [request(self.kinds[0], name)]

        closest = []

        for kind in self.kinds:
            for spelling in spellings(kind):
                if name := kind.names.close_match(spelling):
                    closest.append((fuzz.ratio(spelling, name), kind, name))
                    break

        if not closest: return []

        # max() keeps the first of equal scores, so a Pokemon wins a tie.
        _, kind, name = max(closest, key=lambda match: match[0])

        return [request(kind, name, fuzzy=True)]

    def dt_pokemon(self, pokemon: str, response: requests.models.Response) -> str:
        '''Returns information on a given Pokemon. Information returned consists of the Pokemon's
        name, generation, type, abilities, base stats, and base stat total.'''
        
        json = response.json()
        stats, types, abilities = json['stats'], json['types'], json['abilities']

        type = f"_{types[0]['type']['name'].title()}_"

        if len(types) == 2: type += f"/_{types[1]['type']['name'].title()}_"

        answer = f"**{pokemon.title()}** - **Dex #**: {game_lists.pokemon.get_species_id(pokemon)} | **{formatters.type}:** {type} | **Weight:** {int(json['weight']) / 10:.2f} kg"

        answer += "\n"
        get_stats = []

        total = 0

        for i in range(len(formatters.stat_names)):
            get_stats.append(f"**{formatters.stat_names[i]}**: {stats[i]['base_stat']}")
            total += stats[i]['base_stat']

        answer += f"{" | ".join(get_stats)} | **BST**: {total}\n" 

        for i in range(len(abilities)):

            ability_label = f"**Ab. {i+1}**" if not abilities[i]['is_hidden'] else "**HA**"
            answer += f"{ability_label}: {title(abilities[i]['ability']['name'])}"

            if i != len(abilities) - 1: answer += " | "

        answer += "**Ab. 1**: N/A\n" if not abilities else "\n"
        return Fetcher.beautify(answer)
    
    def dt_item(self, item: str, response: requests.models.Response) -> str:
        '''Returns information on a Pokemon item. Information consists of a simple description of what the item does.'''

        answer = f"**{title(item)}\n**"

        json = response.json()
        answer += f"{Fetcher.get_effect(json)}\n"

        return Fetcher.beautify(answer)
    
    def dt_move(self, move: str, response: requests.models.Response) -> str:
        '''Returns information on a Pokemon move. Information consists of the moves accuracy, PP, generation, and type.'''

        answer = f"**{title(move)}** - "

        accuracy = game_lists.moves.get_accuracy(move)
        power = game_lists.moves.get_power(move)
        pp = game_lists.moves.get_pp(move)

        json = response.json()

        answer += f"**{formatters.generation}**: {game_lists.moves.get_generation(move)} | "
        answer += f"**{formatters.type}:** _{json['type']['name'].title()}_ | "
        answer += f"**Power**: {power if not pandas.isnull(power) else "-"} | "
        answer += f"**Accuracy**: {accuracy if not pandas.isnull(accuracy) else "-"} | "
        answer += f"**PP**: {pp if not pandas.isnull(pp) else "-"} | "
        answer += f"**Category**: {json['damage_class']['name'].title()}"

        answer += "\n"
        answer += f"{Fetcher.get_move_effect(json)}\n"

        return Fetcher.beautify(answer)

    def dt_ability(self, ability: str, response: requests.models.Response) -> str:
        '''Returns information on a Pokemon ability. Information consists of the ability's generation and effect.'''

        answer = f"**{title(ability)}** "
        answer += f"- **{formatters.generation}**: {game_lists.abilities.get_generation(ability)}\n"

        json = response.json()
        answer += f"{Fetcher.get_effect(json)}\n"

        return Fetcher.beautify(answer)
    
    def sprite(self, query: str, shiny: bool) -> list | str:
        '''Finds the Pokemon a query means, then returns its sprite.'''

        if shiny:
            return self.picture(query, "shiny sprite", lambda json: json['sprites']['front_shiny'])

        return self.picture(query, "sprite", lambda json: json['sprites']['front_default'])

    def art(self, query: str) -> list | str:
        '''Finds the Pokemon a query means, then returns its official artwork, a large picture with
        a transparent background.'''

        return self.picture(query, "art", art_url)

    def picture(self, query: str, label: str, find_url: Callable) -> list | str:
        '''Finds the Pokemon a query means, then returns its picture as [URL, Pokemon]. Returns
        Marnie's message instead if there is no such Pokemon, or if it has no such picture.'''

        pokemon, _ = Fetcher.pokemon_name(query)

        if not pokemon: return Fetcher.not_a_pokemon(query)

        url = find_url(Fetcher.get(urls.poke_url+pokemon).json())

        return [url, pokemon] if url else f"sorry, {pokemon} has no {label} right now"

    def compare(self, first: str, second: str) -> tuple[DexEntry, DexEntry] | str:
        '''Looks up two Pokemon for !compare. Returns Marnie's message instead if either isn't a
        Pokemon, or if both are the same one.'''

        found = [(query, *Fetcher.pokemon_name(query)) for query in (first, second)]

        if unknown := [Fetcher.not_a_pokemon(query) for query, name, _ in found if not name]: return "\n".join(unknown)
        if found[0][1] == found[1][1]: return f"that's {found[0][1]} both times, silly! it's a tie <3"

        return tuple(DexEntry(kind="pokemon", name=name, data=Fetcher.get(urls.poke_url+name).json(),
                              note=Fetcher.fuzzy(query, name).strip() if fuzzy else None) for query, name, fuzzy in found)

    @staticmethod
    def pokemon_name(query: str) -> tuple[str | None, bool]:
        '''Finds the Pokemon a query means by name, alias, dex number, or typo. Returns its PokeAPI name,
        or None, and whether it was only a fuzzy match.'''

        sanitized_query = Fetcher.mon_sanitize(Fetcher.sanitize(query))

        if name := Fetcher.special_name(sanitized_query): return name, False
        if sanitized_query in game_lists.pokemon: return sanitized_query, False

        name = game_lists.pokemon.close_match(sanitized_query)
        return name, name is not None

    @staticmethod
    def not_a_pokemon(query: str) -> str:
        '''Message for a query that isn't a Pokemon, for the commands that only take one.'''

        return f"i don't think {shorten(query)} is a pokemon... check your spelling?"

    @staticmethod
    def get_types(pokemon: str) -> list[str]:
        '''Asks PokeAPI for a Pokemon's one or two types.'''

        return [slot['type']['name'] for slot in Fetcher.get(urls.poke_url+pokemon).json().get('types') or []]

    @staticmethod
    def special_name(query: str) -> str | None:
        '''Returns the Pokemon a query means if it is an alias, dex number, or flavor. Otherwise returns None.'''

        if query in aliases.alias_map: return aliases.alias_map[query]

        # isnumeric() also accepts "²", which int() refuses.
        if query.isdecimal(): return game_lists.pokemon.by_number(query)

        return game_lists.pokemon.flavor(query)

    @staticmethod
    def sanitize(token: str) -> str:
        '''Removes trailing spaces, replaces spaces with dashes.'''

        return token.strip().lower().replace(" ", "-")
    
    @staticmethod
    def mon_sanitize(token: str) -> str:
        '''Rearranges Pokemon with a modifier where the modifier is typed first. For example, token "Mega Alakazam" becomes Alakazam-Mega. Parses queries like "Galarian Zapdos" into "Zapdos-Galar" so the API can recognize it.'''

        tokens = token.split("-")
        
        tokens[0] = nationalities.nat_map.get(tokens[0], tokens[0])

        if (tokens[0] in prefixes.pre_tuple) and (len(tokens) >= 2):
            form, *name = tokens
            orders = ["-".join([*name[:end], form, *name[end:]]) for end in range(1, len(name) + 1)]

            # The form goes after the first word ("charizard-mega-y"), unless the Pokemon's name is longer ("mr-mime-galar").
            return next((order for order in orders if order in game_lists.pokemon), orders[0])

        return token
             
    @staticmethod
    def beautify(output: str) -> str:
        '''Helper method to print bot output easily.'''

        return f"{formatters.hr}\n" + output + f"{formatters.hr}"
    
    @staticmethod
    def fuzzy(erroneous: str, correct: str) -> str:
        '''Message for an approximate string match.'''

        return f"ummmm... \"{shorten(erroneous)}\"? perhaps you meant {correct}?\n"
    
    @staticmethod
    def get_effect(json) -> str:
        '''Returns the effect of a move, item, or ability in the system assigned language.
        Function exists for error checking purposes, sometimes PokeAPI puts the English Desc. in different places.'''

        effect = ""

        for entry in json.get('effect_entries') or []:
            if entry['language']['name'] == language.curr_lang:
                effect = entry['effect']

        # PokeAPI's own effect text is only in a few languages. The games' text is in many more.
        if not effect:
            for entry in json.get('flavor_text_entries') or []:
                if entry['language']['name'] == language.curr_lang:                        
                    effect = entry['text'] if 'text' in entry else entry['flavor_text']

        return effect
    
    @staticmethod
    def get_move_effect(json) -> str:
        '''Returns the effect of a move, with the move's real effect chance written in.'''

        effect = Fetcher.get_effect(json)

        return effect if formatters.placeholder not in effect else effect.replace(formatters.placeholder, str(json.get('effect_chance')) + "%")

    @staticmethod
    def get_extra(url: str | None) -> dict | None:
        '''Requests extra data that an answer can do without. Returns None, instead of raising,
        if there is no URL, PokeAPI can't be reached, or the answer isn't a JSON object.'''

        if not url: return None

        try:
            extra = Fetcher.get(url).json()
        except (requests.RequestException, ValueError):
            return None

        return extra if isinstance(extra, dict) else None

    @staticmethod
    def unknown(query: str) -> str:
        '''Message for a query that matches nothing.'''

        return f"i don't know what \"{shorten(query)}\" is... check your spelling?"
