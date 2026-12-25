'''The embed Marnie sends for !compare. The stat table and the picture are made in src/utils/compare.py.'''

from ..constants.output import dex as d
from ..utils import compare, dex
from .dex_embed import add_field, dex_number, matchups, type_color
import discord

PICTURE_NAME = "compare.png"


def color(entry: dex.DexEntry) -> int:
    '''The color of a Pokemon's first type.'''

    types = dex.type_names(entry.data)
    return type_color(types[0] if types else None)


def colors(first: dex.DexEntry, second: dex.DexEntry) -> tuple[int, int]:
    '''A color for each Pokemon's half of the picture. If their first types match, the second one's
    other type is used, so the halves still look different when they can.'''

    left, right = color(first), color(second)
    if left == right: right = type_color((dex.type_names(second.data) or [None])[-1])

    return left, right


def profile(entry: dex.DexEntry) -> str:
    '''A Pokemon's types, abilities, and size.'''

    lines = ["**" + " / ".join(name.title() for name in dex.type_names(entry.data)) + "**"] if dex.type_names(entry.data) else []
    lines += [dex.title(name) + (" *(hidden)*" if hidden else "") for name, hidden in dex.abilities(entry.data)]

    if size := " / ".join(part for part in (dex.height(entry.data), dex.weight(entry.data)) if part): lines.append(size)

    return "\n".join(lines) or "i don't have data for this one yet, sorry..."


def weaknesses(entry: dex.DexEntry) -> str | None:
    '''What a Pokemon's types are weak and immune to, with double weaknesses marked.'''

    found = matchups(dex.type_names(entry.data))
    if not found: return None

    weak, _, immune = found
    doubles = [f"{name[:-2]} (4x)**" for name in weak if name.startswith("**")]
    text = ", ".join(doubles + [name for name in weak if not name.startswith("**")]) or "nothing"

    return text + (f"\n*immune to {', '.join(immune)}*" if immune else "")


def build_embed(first: dex.DexEntry, second: dex.DexEntry, picture: bool = False) -> discord.Embed:
    '''Builds the embed. picture is whether the drawing of both Pokemon is sent along with it.'''

    names = first.name.title(), second.name.title()
    embed = discord.Embed(
        title=f"{names[0]} vs {names[1]}",
        description=compare.speed_line(*names, first.data, second.data),
        color=color(first),
    )

    for entry, name in zip((first, second), names):
        number = dex_number(entry)
        add_field(embed, name + (f" • #{number}" if number else ""), profile(entry))

    if table := compare.stat_table(first.data, second.data):
        add_field(embed, "base stats", f"```\n{table}\n```", inline=False)

    for entry, name in zip((first, second), names):
        add_field(embed, f"{name} is weak to", weaknesses(entry))

    if picture: embed.set_image(url=f"attachment://{PICTURE_NAME}")
    embed.set_footer(text=d.footer)

    return embed


def build_text(first: dex.DexEntry, second: dex.DexEntry) -> str:
    '''The same answer as plain text, for channels where Marnie can't send embeds.'''

    embed = build_embed(first, second)
    parts = [f"**{embed.title}**", embed.description, *(f"**{field.name}**\n{field.value}" for field in embed.fields)]

    return "\n\n".join(part for part in parts if part)
