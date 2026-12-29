'''Small helpers shared by more than one cog.'''

from ..utils.text import PING, split_message
import discord

NO_HISTORY = "sorry, i'm not allowed to read this channel's message history..."


def display_name(user) -> str:
    '''Returns a user's best available display name: their server nickname, else their global name, else their username.'''

    return getattr(user, "display_name", None) or user.global_name or user.name


def safe_name(user) -> str:
    '''A display name for putting in a message, so a name like "__ash__" isn't read as formatting.'''

    return discord.utils.escape_markdown(display_name(user))


async def send_text(ctx, text: str):
    '''Sends an answer, in more than one message if it is too long for Discord (like !dt substitute).'''

    for piece in split_message(text):
        await ctx.send(piece)


def find_by_name(people, query: str, name_fields: tuple[str, ...]):
    '''Finds the person a query pings. Without a ping, finds the first person whose name fields match
    the query exactly, else the first partial match.'''

    people = list(people)

    if ping := PING.fullmatch(query.strip()):
        return discord.utils.get(people, id=int(ping[1]))

    cleaned = query.strip().lstrip("@").casefold()
    if not cleaned:
        return None

    def names_for(person) -> list[str]:
        return [value.casefold() for value in (getattr(person, field, None) for field in name_fields) if value]

    for person in people:
        if cleaned in names_for(person):
            return person

    for person in people:
        if any(cleaned in value for value in names_for(person)):
            return person

    return None


def find_member(guild: discord.Guild, query: str) -> discord.Member | None:
    '''Finds a guild member by ping, username, display name, or nickname.'''

    return find_by_name(guild.members, query, ("name", "display_name", "global_name"))


def find_user(users, query: str) -> discord.User | None:
    '''Finds a Discord user by ping, username, or global name outside a guild context.'''

    return find_by_name(users, query, ("name", "global_name"))
