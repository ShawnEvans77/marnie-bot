from discord.ext import commands
from ..helpers import display_name, find_member, safe_name, send_text
from ...utils.ranking import top_lines
from ...utils.text import duration, plural, shorten
from collections import Counter
import discord, asyncio, datetime, logging

log = logging.getLogger(__name__)


def is_timed_out(member: discord.Member) -> bool:
    '''Returns whether a member is currently timed out.'''

    return member.timed_out_until is not None and member.timed_out_until > datetime.datetime.now(datetime.UTC)


def mute_duration(timed_out_until: datetime.datetime) -> str:
    '''Formats how long is left on a timeout, like "1 hour and 5 minutes".'''

    return duration((timed_out_until - datetime.datetime.now(datetime.UTC)).total_seconds())


def top_muted_message(mute_counts: Counter, name_for) -> str:
    '''Formats the most-muted members since Marnie last started. name_for is explained in ranking.top_lines.'''

    lines = top_lines(mute_counts, name_for, "mute")
    if not lines:
        return "nobody's been muted since i woke up. good on you lot."

    return "\n".join(["**most muted** since i woke up:", *lines])


DISCORD_MUTE_PRESETS = [
    ("60 seconds", 60),
    ("5 minutes", 5 * 60),
    ("10 minutes", 10 * 60),
    ("1 hour", 3600),
    ("1 day", 86400),
    ("a week", 7 * 86400),
]


def discord_mute_preset(timed_out_until: datetime.datetime) -> str | None:
    '''Returns the Discord timeout preset a mute is from, e.g. "a week" for 6 days 23 hours 59 minutes.

    Marnie hears about a mute a moment after it starts, so a little time is already gone. A mute counts as a
    preset when it is within 10% of it (at most an hour). Returns None for custom lengths.'''

    total = (timed_out_until - datetime.datetime.now(datetime.UTC)).total_seconds()

    for label, length in DISCORD_MUTE_PRESETS:
        if abs(total - length) <= min(length * 0.1, 3600):
            return label

    return None


def can_send(channel, guild: discord.Guild) -> bool:
    '''Returns whether Marnie can send messages in a channel.'''

    if channel is None or guild.me is None:
        return False

    permissions = channel.permissions_for(guild.me)
    # Each of these is only about its own kind of channel, and Discord can allow one without the other.
    may_send = permissions.send_messages_in_threads if isinstance(channel, discord.Thread) else permissions.send_messages
    return permissions.view_channel and may_send


async def fetch_fresh_member(guild: discord.Guild, member_id: int) -> discord.Member | None:
    '''Fetches a fresh member object when possible.'''

    try:
        return await guild.fetch_member(member_id)
    except discord.NotFound:
        return None
    except discord.HTTPException:
        return guild.get_member(member_id)


class Moderation(commands.Cog):
    '''!muted, !mutecount, and !topmute, plus announcing when members are muted and unmuted.'''

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.last_spoken_channels = {}
        self.mute_cease_tasks = {}
        self.mute_counts = {}

    def cog_unload(self):
        for task in self.mute_cease_tasks.values():
            task.cancel()
        self.mute_cease_tasks.clear()

    @commands.command()
    async def muted(self, ctx):
        if ctx.guild is None:
            await ctx.send("i can only check who's muted in a server, not in dms.")
            return

        # Discord tells Marnie about every mute as it happens, so there is no need to ask about each person.
        lines = [
            f"**{safe_name(member).lower()}** is muted for {mute_duration(member.timed_out_until)}"
            for member in ctx.guild.members if is_timed_out(member)
        ]

        await send_text(ctx, "\n".join(lines) or "nobody is muted right now")

    @commands.command()
    async def mutecount(self, ctx, *, query: str = None):
        if ctx.guild is None:
            await ctx.send("i can only count mutes in a server, not in dms.")
            return

        member = ctx.author if query is None else find_member(ctx.guild, query)
        if member is None:
            await ctx.send(f"i couldn't find anybody named \"{shorten(query)}\"... check their spelling?")
            return

        count = self.mute_counts.get(ctx.guild.id, Counter())[member.id]
        name = safe_name(member).lower()

        await ctx.send(
            f"**{name}** has been muted {'once' if count == 1 else plural(count, 'time')} since i woke up"
            + ("... a proper troublemaker." if count >= 3 else "."),
            allowed_mentions=discord.AllowedMentions.none(),
        )

    @commands.command()
    async def topmute(self, ctx):
        if ctx.guild is None:
            await ctx.send("i can only count mutes in a server, not in dms.")
            return

        def name_for(member_id: int) -> str | None:
            member = ctx.guild.get_member(member_id)
            return display_name(member) if member is not None else None

        await ctx.send(
            top_muted_message(self.mute_counts.get(ctx.guild.id, Counter()), name_for),
            allowed_mentions=discord.AllowedMentions.none(),
        )

    def count_mute(self, member: discord.Member):
        '''Adds one to a member's mute count for their server.'''

        self.mute_counts.setdefault(member.guild.id, Counter())[member.id] += 1

    @commands.Cog.listener()
    async def on_ready(self):
        self.schedule_existing_mute_ceases()

    @commands.Cog.listener()
    async def on_message(self, message):
        self.remember_last_spoken_channel(message)

    @commands.Cog.listener()
    async def on_member_update(self, before, after):
        was_timed_out = is_timed_out(before)
        now_timed_out = is_timed_out(after)

        if was_timed_out and not now_timed_out:
            self.cancel_mute_cease(after)
            await self.announce_mute_cease(after)
            return

        if was_timed_out and now_timed_out:
            if before.timed_out_until != after.timed_out_until:
                self.schedule_mute_cease(after)
            return

        if not now_timed_out:
            return

        self.count_mute(after)
        # Scheduled first, so the unmute is still announced if this message can't be sent.
        self.schedule_mute_cease(after)
        await self.announce_mute_start(after)

    @commands.Cog.listener()
    async def on_member_join(self, member):
        # Leaving and rejoining doesn't end a mute.
        self.schedule_mute_cease(member)

    @commands.Cog.listener()
    async def on_member_remove(self, member):
        self.cancel_mute_cease(member)
        # Someone who is still muted may come back, and their unmute is announced where they last spoke.
        if not is_timed_out(member):
            self.last_spoken_channels.pop((member.guild.id, member.id), None)

    def remember_last_spoken_channel(self, message):
        '''Stores the last server channel a member spoke in.'''

        if message.guild is None or message.author.bot:
            return

        self.last_spoken_channels[(message.guild.id, message.author.id)] = message.channel.id

    def mute_announcement_channel(self, guild: discord.Guild, member: discord.Member):
        '''Finds the best channel for announcing a member timeout: where they last spoke, else #general.'''

        channel_id = self.last_spoken_channels.get((guild.id, member.id))
        channel = guild.get_channel_or_thread(channel_id) if channel_id else None

        if can_send(channel, guild):
            return channel

        general = discord.utils.get(guild.text_channels, name="general")
        return general if can_send(general, guild) else None

    @staticmethod
    def mute_task_key(member: discord.Member) -> tuple[int, int]:
        return (member.guild.id, member.id)

    def cancel_mute_cease(self, member: discord.Member):
        '''Cancels a scheduled mute cease announcement for a member.'''

        task = self.mute_cease_tasks.pop(self.mute_task_key(member), None)
        if task is not None:
            task.cancel()

    def schedule_mute_cease(self, member: discord.Member):
        '''Schedules a mute cease announcement for when the current timeout expires.'''

        if not is_timed_out(member):
            return

        self.start_mute_cease(member, member.timed_out_until)

    def start_mute_cease(self, member: discord.Member, ends_at: datetime.datetime):
        '''Starts the task that announces a mute cease at a given time, in place of the member's old one.'''

        self.cancel_mute_cease(member)
        task = asyncio.create_task(self.announce_mute_cease_after_timeout(member.guild, member.id, ends_at))
        self.mute_cease_tasks[self.mute_task_key(member)] = task

    def schedule_existing_mute_ceases(self):
        '''Schedules mute cease announcements for timed-out members already in cache. Someone who was
        unmuted early while Marnie was disconnected gets theirs now, not when the mute would have ended.'''

        for guild in self.bot.guilds:
            for member in guild.members:
                if is_timed_out(member):
                    self.schedule_mute_cease(member)
                elif self.mute_task_key(member) in self.mute_cease_tasks:
                    self.start_mute_cease(member, datetime.datetime.now(datetime.UTC))

    async def announce_mute_cease_after_timeout(self, guild: discord.Guild, member_id: int, timed_out_until: datetime.datetime):
        '''Sleeps until a timeout expires, then announces if the member is no longer muted.'''

        delay = (timed_out_until - datetime.datetime.now(datetime.UTC)).total_seconds()

        try:
            await asyncio.sleep(delay)
            member = await fetch_fresh_member(guild, member_id)
            if member is not None and not is_timed_out(member):
                await self.announce_mute_cease(member)
        finally:
            key = (guild.id, member_id)
            if self.mute_cease_tasks.get(key) is asyncio.current_task():
                self.mute_cease_tasks.pop(key, None)

    async def announce_mute_start(self, member: discord.Member):
        '''Announces that a member was timed out.'''

        log.info("%s was muted for %s in %s", member, mute_duration(member.timed_out_until), member.guild)

        channel = self.mute_announcement_channel(member.guild, member)
        if channel is None:
            return

        name = safe_name(member).lower()

        preset = discord_mute_preset(member.timed_out_until)

        if preset == "a week":
            message = f"**{name}** got muted for a whole week. what did they do?"
        else:
            message = f"**{name}** was muted for {preset or mute_duration(member.timed_out_until)}"

        await channel.send(
            message,
            allowed_mentions=discord.AllowedMentions.none(),
        )

    async def announce_mute_cease(self, member: discord.Member):
        '''Announces that a member is no longer timed out.'''

        log.info("%s is no longer muted in %s", member, member.guild)

        channel = self.mute_announcement_channel(member.guild, member)
        if channel is None:
            return

        await channel.send(
            f"**{safe_name(member).lower()}** is no longer muted. welcome back, {member.mention}. behave, got it?",
            allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=[member]),
        )
