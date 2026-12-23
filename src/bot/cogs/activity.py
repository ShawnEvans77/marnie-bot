from discord.ext import commands
import logging

log = logging.getLogger(__name__)


class Activity(commands.Cog):
    '''Logs each command as it is used. It has no commands of its own.'''

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_command(self, ctx):
        # What was typed after the command is left out, so the logs never hold people's messages.
        log.info("!%s used by %s in #%s (%s)", ctx.command, ctx.author, ctx.channel, ctx.guild or "DMs")
