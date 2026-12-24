from ..constants.types import type_chart as tc
from . import game_lists
from .fetcher import Fetcher
from .text import shorten
from math import prod
from thefuzz import fuzz

class Weak:
    '''Utility class for finding a type's weaknesses, resistances, and immunities, in that order.'''

    def weak(self, *args: str) -> str:
        '''Returns all of the weaknesses, resistances, and immunities of a given Pokemon.'''

        num_args = len(args)

        if num_args != 1 and num_args != 2:
            return f"you can only send a maximum of **two** types or **one** pokemon to ``!weak``... you sent {num_args} arguments..."

        orig_args = args
        args = [Fetcher.sanitize(arg) for arg in args]

        if all(arg in tc.all_types for arg in args):
            return Weak.get_weak_types(*args)

        pokemon = [Weak.find_pokemon(arg) for arg in args]

        if num_args == 2 and any(pokemon):
            return "i can only do **one** pokemon at a time, or **two** types... try them one by one?"

        if pokemon[0]:
            return self.get_weak_pokemon(pokemon[0])

        # Two words are always types, so "steel/gost" doesn't turn into Seel.
        if num_args == 1 and (closest_mon := Weak.close_pokemon(args[0])):
            return f"i don't know what pokemon \"{shorten(orig_args[0])}\" is so i'll guess that you meant {closest_mon}\n\n" + self.get_weak_pokemon(closest_mon)

        answer = ""

        for i in range(num_args):
            if closest_type := game_lists.types.close_match(args[i]):
                answer += f"i don't know what type \"{shorten(orig_args[i])}\" is so i'll guess that you meant {closest_type}\n"
                args[i] = closest_type

        answer += "\n" if len(answer) > 0 else ""

        if all(arg in tc.all_types for arg in args):
            return answer + Weak.get_weak_types(*args)
                
        return "\n".join(f"i don't think \"{shorten(orig_arg)}\" is a type or a pokemon... check your spelling?" for orig_arg, arg in zip(orig_args, args) if arg not in tc.all_types)
    
    @staticmethod
    def find_pokemon(query: str) -> str | None:
        '''Returns the Pokemon a query names exactly, by its name, alias, or dex number.'''

        name = Fetcher.mon_sanitize(query)

        return Fetcher.special_name(query) or (name if name in game_lists.pokemon else None)

    @staticmethod
    def close_pokemon(query: str) -> str | None:
        '''Returns the Pokemon a typo is closest to, or None if it is closer to a type.'''

        name = Fetcher.mon_sanitize(query)
        pokemon, type = game_lists.pokemon.close_match(name), game_lists.types.close_match(query)

        if pokemon and type and fuzz.ratio(query, type) > fuzz.ratio(name, pokemon): return None

        return pokemon

    def get_weak_pokemon(self, pokemon: str) -> str:
        '''Asks PokeAPI for a Pokemon's types, then lists its weaknesses, resistances, and immunities.'''

        types = Fetcher.get_types(pokemon)

        if not types: return f"sorry, i don't know what type {pokemon} is right now"

        return Weak.get_weak(f"{pokemon.title()} - ({Weak.title_type(*types)})", *types)

    @staticmethod
    def get_weak_types(*types: str) -> str:
        '''Lists the weaknesses, resistances, and immunities of one or two types. The same type twice counts once.'''

        types = tuple(dict.fromkeys(types))

        return Weak.get_weak(Weak.title_type(*types), *types)

    @staticmethod
    def get_weak(title: str, *types: str) -> str:
        '''Writes out the weaknesses, resistances, and immunities of one or two types.'''

        lines = [f"**{label}:** {", ".join(names) or "None"}" for label, names in zip(("Weaknesses", "Resistances", "Immunities"), Weak.matchups(*types))]

        return "\n".join([f"{title}:", *lines])

    @staticmethod
    def matchups(*types: str) -> list[list[str]]:
        '''Returns the weaknesses, resistances, and immunities of one or two types, each in
        alphabetical order. Double weaknesses and double resistances are in bold.'''

        weaknesses, resistances, immunities = [], [], []

        for attacker in sorted(tc.all_types):
            damage = prod(tc.matchups[attacker].get(defender, tc.normal_dmg) for defender in types)
            name = attacker.capitalize()

            if damage in (tc.super_dmg*2, tc.resist_dmg/2): name = f"**{name}**"

            if damage == tc.no_dmg: immunities.append(name)
            elif damage > tc.normal_dmg: weaknesses.append(name)
            elif damage < tc.normal_dmg: resistances.append(name)

        return [weaknesses, resistances, immunities]

    @staticmethod
    def title_type(*types: str) -> str:
        '''Titles types properly.'''

        return "/".join(type.title() for type in types)
