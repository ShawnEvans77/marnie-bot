'''Every name Marnie recognises, loaded from assets/csv once, when this file is first imported.'''

from ..lists.implemented import ability_list as al, move_list as ml, pokedex as pd, item_list as il, type_list as ty

pokemon = pd.Pokedex()
items = il.ItemList()
moves = ml.MoveList()
abilities = al.AbilityList()
types = ty.TypeList()
