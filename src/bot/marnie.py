from discord.ext import commands
from ..constants.output import command
from ..servers import web_server
from .cogs import ALL_COGS
from dotenv import load_dotenv
import discord, logging, os

def set_up_logs():
    '''Logs to the console, which is what Render shows: what Marnie does, and any library's problems.'''

    discord.utils.setup_logging(level=logging.WARNING)
    logging.getLogger("src").setLevel(logging.INFO)


class Marnie:
    '''The Marnie Class represents your Discord Bot. Its commands live in the cogs in src/bot/cogs/.'''

    def __init__(self):
        load_dotenv()
        self.token = os.getenv('DISCORD_ENV')
        self.intents = discord.Intents.default()
        self.intents.message_content = True
        self.intents.members = True
        self.bot = commands.Bot(
            command_prefix=command.prefix,
            intents=self.intents,
            help_command=None,
            # Some commands repeat what people type, which must never ping a whole server or role.
            allowed_mentions=discord.AllowedMentions(everyone=False, roles=False),
        )
        self.bot.setup_hook = self.load_cogs

        @self.bot.event
        async def on_ready():
            print("-------------------------------")
            print("marnie bot fully operational! <3")
            print("-------------------------------")

    async def load_cogs(self):
        '''Adds every cog to the bot. discord.py calls this once while logging in.'''

        for cog in ALL_COGS:
            await self.bot.add_cog(cog(self.bot))

    def start(self):
        '''Makes the bot to go online and start accepting commands.'''

        set_up_logs()
        web_server.keep_alive(self.bot)
        self.bot.run(self.token, log_handler=None)
