'''The medal list that !top and !topmute share.'''

from ..constants.output import limits
from .text import plural
from collections import Counter
import discord

MEDALS = ("🥇", "🥈", "🥉")


def top_lines(counts: Counter, name_for, unit: str) -> list[str]:
    '''One line for each of the top people, like "🥇 **snom** - 3 mutes". Empty if there is nobody to list.

    counts maps a user id to a number. name_for maps a user id to a display name, or None for
    people who can't be found (like members who left the server), who are skipped.'''

    named = ((name_for(user_id), count) for user_id, count in counts.most_common())
    ranked = [(name, count) for name, count in named if name is not None][:limits.top_people]

    return [
        f"{medal} **{discord.utils.escape_markdown(name.lower())}** - {plural(count, unit)}"
        for medal, (name, count) in zip(MEDALS, ranked)
    ]
