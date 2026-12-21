from discord.ext import commands
import datetime


class Status(commands.Cog):
    '''Keeps the numbers Marnie's website shows. It has no commands of its own.'''

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.commands_run = 0
        self.disconnected_at = None

    @commands.Cog.listener()
    async def on_command(self, ctx):
        self.commands_run += 1

    @commands.Cog.listener()
    async def on_disconnect(self):
        # Failed reconnects fire this again, and the outage began at the first one.
        if self.disconnected_at is None:
            self.disconnected_at = datetime.datetime.now(datetime.UTC)

    @commands.Cog.listener()
    async def on_ready(self):
        self.disconnected_at = None

    @commands.Cog.listener()
    async def on_resumed(self):
        self.disconnected_at = None
