from discord.ext import commands
from ..helpers import display_name, find_member, safe_name
from ...utils import word_counts
from ...utils.text import shorten
from collections import Counter
import discord, asyncio, logging

# A full window takes about 6 MB, and Render's free tier only has 512 MB.
MAX_WINDOWS = 20
NO_HISTORY = "sorry, i'm not allowed to read this channel's message history..."


class ChatStats(commands.Cog):
    '''!wc and !top. Both read one cached window of each channel's latest messages,
    which is warmed in the background on a channel's first message after startup.

    Only max_windows of them are kept. Once there are that many, a channel without one gets it when
    someone uses a command there, in place of the channel that has been quiet the longest.'''

    def __init__(self, bot: commands.Bot, message_limit: int = word_counts.MESSAGE_LIMIT, max_windows: int = MAX_WINDOWS):
        self.bot = bot
        self.message_limit = message_limit
        self.max_windows = max_windows
        self.windows = {}  # The channel used the longest ago comes first.
        self.locks = {}
        self.warm_queue = None
        self.warm_task = None
        self.warm_pending = set()
        self.warm_skipped = set()

    def cog_unload(self):
        if self.warm_task is not None:
            self.warm_task.cancel()

    @commands.command()
    async def wc(self, ctx, *, query: str = None):
        async with ctx.typing():
            target_member = None

            if query is not None:
                if ctx.guild is None:
                    await ctx.send("i can only look up someone's messages in a server, not in dms.")
                    return

                target_member = find_member(ctx.guild, query)
                if target_member is None:
                    await ctx.send(f"i couldn't find anybody named \"{shorten(query)}\"... check their spelling?")
                    return

            try:
                frequencies = await self.collect_word_counts(ctx.channel, target_member)
            except discord.Forbidden:
                await ctx.send(NO_HISTORY)
                return

            if not frequencies:
                if target_member is not None:
                    await ctx.send(f"**{safe_name(target_member)}** hasn't said anything in the last {self.message_limit} messages here...")
                else:
                    await ctx.send(file=word_counts.blank_image())
                return

            await ctx.send(file=await asyncio.to_thread(word_counts.wordcloud_image, frequencies))

    @commands.command()
    async def top(self, ctx):
        async with ctx.typing():
            try:
                window = await self.refresh(ctx.channel)
            except discord.Forbidden:
                await ctx.send(NO_HISTORY)
                return

            def name_for(user_id: int) -> str | None:
                user = ctx.guild.get_member(user_id) if ctx.guild is not None else self.bot.get_user(user_id)
                return display_name(user) if user is not None else None

            await ctx.send(
                word_counts.top_chatters_message(window, name_for),
                allowed_mentions=discord.AllowedMentions.none(),
            )

    @commands.Cog.listener()
    async def on_message(self, message):
        window = self.windows.get(message.channel.id)
        if window is not None:
            word_counts.add_message(window, message, self.message_limit)
            self.keep(message.channel.id, window)

        self.schedule_warmup(message.channel)

    @commands.Cog.listener()
    async def on_disconnect(self):
        # Messages sent from here on may never arrive, and the first one after reconnecting moves
        # newest_id past them. Remembering this spot lets refresh() go back for them.
        for window in self.windows.values():
            if window["catch_up_from"] is None:
                window["catch_up_from"] = window["newest_id"]

    @commands.Cog.listener()
    async def on_raw_message_edit(self, payload):
        window = self.windows.get(payload.channel_id)
        if window is not None:
            word_counts.edit_message(window, payload.message)

    @commands.Cog.listener()
    async def on_raw_message_delete(self, payload):
        self.delete_messages(payload.channel_id, [payload.message_id])

    @commands.Cog.listener()
    async def on_raw_bulk_message_delete(self, payload):
        self.delete_messages(payload.channel_id, payload.message_ids)

    def delete_messages(self, channel_id: int, message_ids):
        window = self.windows.get(channel_id)
        if window is not None:
            word_counts.delete_messages(window, message_ids)

    async def collect_word_counts(self, channel, target_member: discord.Member | None) -> Counter:
        '''Brings the channel's window up to date and returns word frequencies.'''

        window = await self.refresh(channel)
        return word_counts.word_counts(window, target_member.id if target_member is not None else None)

    def lock(self, channel_id: int) -> asyncio.Lock:
        '''Returns the lock that keeps one channel's window from being fetched twice at once.'''

        if channel_id not in self.locks:
            self.locks[channel_id] = asyncio.Lock()
        return self.locks[channel_id]

    def keep(self, channel_id: int, window: dict):
        '''Stores a window as the last used one, and drops the one used the longest ago if there are too many.'''

        self.windows.pop(channel_id, None)
        self.windows[channel_id] = window

        if len(self.windows) > self.max_windows:
            del self.windows[next(iter(self.windows))]

    async def rebuild(self, channel) -> dict:
        '''Rebuilds a channel's window from its history. Callers must hold the channel's lock.'''

        window = word_counts.empty_window()
        recent_messages = [message async for message in channel.history(limit=self.message_limit)]

        # history() without `after` is newest-first; add oldest-first so the window trims correctly.
        for message in reversed(recent_messages):
            word_counts.add_message(window, message, self.message_limit)

        self.keep(channel.id, window)
        return window

    async def missed_messages(self, channel, window: dict) -> list:
        '''Fetches messages sent while the bot was disconnected or a rebuild was running, oldest first.'''

        catch_up_from = window["catch_up_from"]
        window["catch_up_from"] = None

        try:
            return [
                message async for message in channel.history(
                    limit=self.message_limit,
                    after=discord.Object(id=catch_up_from or window["newest_id"]),
                    oldest_first=True,
                )
            ]
        except BaseException:
            # The gap is still there, so the next refresh has to try again.
            window["catch_up_from"] = catch_up_from or window["catch_up_from"]
            raise

    async def refresh(self, channel) -> dict:
        '''Brings a channel's window up to date, building it first if needed.'''

        async with self.lock(channel.id):
            window = self.windows.get(channel.id)

            if window is None or window["newest_id"] is None:
                window = await self.rebuild(channel)
                if window["newest_id"] is None:
                    return window

            new_messages = await self.missed_messages(channel, window)

            if len(new_messages) >= self.message_limit:
                window = await self.rebuild(channel)
                if window["newest_id"] is None:
                    return window
                new_messages = await self.missed_messages(channel, window)

            for message in new_messages:
                word_counts.add_message(window, message, self.message_limit)

            # Messages that arrived while the missed ones were fetched were added before them.
            if new_messages:
                word_counts.sort_messages(window)

            self.keep(channel.id, window)
            return window

    def schedule_warmup(self, channel):
        '''Queues a background window build the first time a server channel gets a message.'''

        guild = getattr(channel, "guild", None)
        if guild is None or guild.me is None:
            return

        channel_id = channel.id
        if channel_id in self.windows or channel_id in self.warm_pending or channel_id in self.warm_skipped:
            return

        # Warming never pushes out another window. Otherwise busy channels would keep rebuilding each other's.
        if len(self.windows) + len(self.warm_pending) >= self.max_windows:
            return

        if not channel.permissions_for(guild.me).read_message_history:
            return

        if self.warm_queue is None:
            self.warm_queue = asyncio.Queue()

        self.warm_pending.add(channel_id)
        self.warm_queue.put_nowait(channel)

        if self.warm_task is None or self.warm_task.done():
            self.warm_task = asyncio.create_task(self.run_warmups())

    async def run_warmups(self):
        '''Builds queued windows one at a time so a restart does not flood Discord with requests.'''

        while True:
            channel = await self.warm_queue.get()
            try:
                if channel.id not in self.windows and len(self.windows) < self.max_windows:
                    await self.refresh(channel)
            except discord.Forbidden:
                self.warm_skipped.add(channel.id)
            except Exception:
                logging.getLogger(__name__).exception("wc warm-up failed for channel %s", channel.id)
            finally:
                self.warm_pending.discard(channel.id)
