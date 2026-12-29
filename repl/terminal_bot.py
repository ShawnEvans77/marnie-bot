'''Runs Marnie's real commands without Discord. Each one gets a stand-in for Discord's context that
keeps what she sends instead of sending it, so answers here can't differ from the ones in Discord.'''

from src.bot.cogs.ask import Ask
from src.bot.cogs.errors import pokeapi_error_message
from src.bot.cogs.pokedex import Pokedex
from src.bot.cogs.utility import Utility
from src.constants.output import command
from src.utils.fetcher import Fetcher
from contextlib import nullcontext
from contextvars import ContextVar
from dataclasses import dataclass, field
from discord.ext import commands
from dotenv import load_dotenv
from types import SimpleNamespace
import discord, requests, time

POKEMON_COMMANDS = ("dt", "dex", "compare", "weak", "coverage", "learn", "ds", "ms", "randmon", "sprite", "shiny", "art", "randsprite", "randart", "pick")
AI_COMMANDS = ("ask", "explain")

# These two are written again in app.py, because in Discord they wait for messages and button presses.
REPL_VERSIONS = ("wtp", "help")

NEEDS_SERVER = ("wc", "top", "id", "pfp", "comment", "settle", "review", "muted", "mutecount", "topmute")
NEEDS_RUNNING_BOT = ("uptime",)

# The PokeAPI responses of the command that is running. Worker threads get a copy of the context they were
# started from, so a command that was stopped with Ctrl+C can't add its late answers to the next one.
_responses = ContextVar("responses", default=None)


@dataclass
class Message:
    '''One message Discord would have gotten.'''

    content: str | None = None
    embed: discord.Embed | None = None
    file_name: str | None = None
    file: bytes | None = None


@dataclass
class Answer:
    '''Everything one command did.'''

    messages: list[Message] = field(default_factory=list)
    responses: list[requests.Response] = field(default_factory=list)
    seconds: float = 0


class NoPicture:
    '''A profile picture that can't be opened, because nobody has one here.'''

    def with_size(self, size): return self
    def with_format(self, name): return self
    async def read(self): raise OSError("there are no profile pictures in a terminal")


class TerminalContext:
    '''What a command sees instead of Discord. It looks like a direct message, so nothing needs a server.'''

    def __init__(self, messages: list[Message]):
        self.messages = messages
        self.guild = None
        self.me = SimpleNamespace(id=0, name="marnie", display_name="marnie", display_avatar=NoPicture())
        self.author = SimpleNamespace(id=1, name="friend", display_name="friend", display_avatar=NoPicture())
        self.channel = SimpleNamespace(permissions_for=lambda member: discord.Permissions.all(), history=self.history)
        self.message = SimpleNamespace(
            mentions=[], reference=None, created_at=discord.utils.utcnow(), to_reference=lambda **options: None,
        )

    async def history(self, **options):
        '''There is no chat to read here, so !ask and !explain answer each question on its own.'''

        for message in (): yield message

    def typing(self):
        return nullcontext()

    async def send(self, content=None, *, embed=None, file=None, **options):
        self.messages.append(Message(
            content, embed,
            file.filename if file else None,
            file.fp.read() if file else None,
        ))


class TerminalBot:
    '''Marnie with only the cogs that work in a terminal. She never logs in to Discord.'''

    def __init__(self, ai: bool = False):
        self.ai = ai
        self.names = POKEMON_COMMANDS + (AI_COMMANDS if ai else ())
        self.bot = commands.Bot(command_prefix=command.prefix, intents=discord.Intents.default(), help_command=None)

        # .env is only read when the AI commands need its key.
        if ai: load_dotenv()

    async def start(self):
        for cog in (Pokedex, Utility, *((Ask,) if self.ai else ())):
            await self.bot.add_cog(cog(self.bot))
        Fetcher.session.hooks["response"].append(self.keep_response)

    async def close(self):
        Fetcher.session.hooks["response"].remove(self.keep_response)
        for name in list(self.bot.cogs):
            await self.bot.remove_cog(name)

    @staticmethod
    def keep_response(response: requests.Response, **options):
        kept = _responses.get()
        if kept is not None: kept.append(response)

    async def run(self, name: str, query: str = "") -> Answer:
        '''Runs one command. If PokeAPI fails, the answer is what she says about it in Discord.'''

        answer = Answer()
        found = self.bot.get_command(name)
        parameter = next(iter(found.clean_params), None)
        options = {parameter: query} if parameter and query else {}

        token = _responses.set(answer.responses)
        started = time.perf_counter()
        try:
            await found(TerminalContext(answer.messages), **options)
        except requests.RequestException as error:
            answer.messages.append(Message(pokeapi_error_message(error)))
        finally:
            answer.seconds = time.perf_counter() - started
            _responses.reset(token)
        return answer
