from discord.ext import commands
from ..constants.output import command
from ..servers import web_server
from .cogs import ALL_COGS
from dotenv import load_dotenv
import discord, logging, os, signal

log = logging.getLogger(__name__)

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
        '''Makes the bot to go online and start accepting commands.

        Ctrl+C, or Render turning her off, logs her out and ends the program. If she can't log in, the
        web server keeps running, so the website can say what went wrong.'''

        set_up_logs()
        # Render stops the old Marnie with SIGTERM after each deploy. In Docker, Linux ignores it unless
        # the program handles it, and then two Marnies answer at once. This treats it like Ctrl+C.
        signal.signal(signal.SIGTERM, lambda *_: signal.raise_signal(signal.SIGINT))
        server = web_server.keep_alive(self.bot)

        try:
            self.bot.run(self.token, log_handler=None)
        except Exception:
            log.exception("marnie couldn't start, or lost her connection for good")
            # Waiting a second at a time lets Ctrl+C work on Windows.
            while server.is_alive(): server.join(1)
