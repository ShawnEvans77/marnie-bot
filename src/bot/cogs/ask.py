from discord.ext import commands
from ..helpers import find_member
from ...constants.api import claude
from ...constants.output import command, persona
from ...utils import ask as ask_utils
import discord, logging, os

try:
    import anthropic
except ImportError:  # The bot still runs without the AI commands.
    anthropic = None

log = logging.getLogger(__name__)

NO_MENTIONS = discord.AllowedMentions.none()

# Server-side fallback: if the model declines a request for policy reasons,
# the API retries it on a fallback model in the same call.
FALLBACK_BETA = "server-side-fallback-2026-07-01"


def answer_text(response) -> str | None:
    '''Pulls the answer out of an API response. Returns None when the model declined.'''

    if response.stop_reason == "refusal":
        return None

    text = "".join(block.text for block in response.content if block.type == "text").strip()
    return text or None


def error_message(error: Exception) -> str:
    '''What Marnie says when the API call fails.'''

    if anthropic is not None:
        message = str(getattr(error, "message", error)).lower()

        if isinstance(error, anthropic.AuthenticationError):
            return "my api key isn't working... someone tell the owner to check it 🖤"
        if isinstance(error, anthropic.PaymentRequiredError) or "credit" in message or "spend limit" in message:
            return "i'm out of question money for now... someone tell the owner lmao 🖤"
        if isinstance(error, anthropic.RateLimitError):
            return "too many questions at once... try again in a minute <3"
        if isinstance(error, (anthropic.APIConnectionError, anthropic.InternalServerError)):
            return "i can't reach my brain right now... try again in a bit?"

    return "something went wrong on my end... try again in a bit?"


class Ask(commands.Cog):
    '''!ask, !explain, and !settle: questions answered by Claude, in Marnie's voice.'''

    def __init__(self, bot: commands.Bot, client=None):
        self.bot = bot
        self.client = client
        self.limits = ask_utils.UsageLimits(claude.cooldown_seconds, claude.daily_limit_per_user, claude.daily_limit_total)

    def get_client(self):
        '''Makes the API client on first use, so the bot still starts without a key.'''

        if self.client is None and anthropic is not None and os.getenv("ANTHROPIC_API_KEY"):
            self.client = anthropic.AsyncAnthropic()
        return self.client

    @commands.command()
    async def ask(self, ctx, *, question: str = None):
        await self.answer_question(ctx, question, "ask")

    @commands.command()
    async def explain(self, ctx, *, question: str = None):
        await self.answer_question(ctx, question, "explain")

    @commands.command()
    async def settle(self, ctx, *, query: str = None):
        if ctx.guild is None:
            await ctx.send("i can only settle arguments inside a server, silly!")
            return

        people = self.people_to_settle(ctx, query)
        if people is None:
            await ctx.send(
                f"who's arguing? tag them, like ``{command.prefix}settle @someone @someoneelse``, "
                f"or just ``{command.prefix}settle @someone`` if it's you vs them."
            )
            return

        first, second = people
        if not await self.ready(ctx):
            return

        try:
            history = [message async for message in ctx.channel.history(limit=claude.settle_history_limit, before=ctx.message)]
        except discord.Forbidden:
            self.limits.refund(ctx.author.id)
            await ctx.send("sorry, i'm not allowed to read this channel's message history...")
            return

        transcript = ask_utils.settle_transcript(
            reversed(history), first, second, command.prefix,
            claude.settle_max_characters, claude.settle_max_message_characters,
        )
        if transcript is None:
            self.limits.refund(ctx.author.id)
            await ctx.send(
                f"i don't see **{ask_utils.name_of(first)}** and **{ask_utils.name_of(second)}** both talking here recently... nothing to settle",
                allowed_mentions=NO_MENTIONS,
            )
            return

        prompt = f"{persona.settle_instructions}\n\n<chat>\n{transcript}\n</chat>"
        await self.reply(ctx, prompt, "settle")

    def people_to_settle(self, ctx, query: str | None):
        '''Finds the two people in an argument: two tagged people, or the asker and one tagged person.'''

        people = [member for member in ctx.message.mentions if member.id != ctx.me.id]

        if not people and query:
            for name in query.replace(",", " ").split():
                member = find_member(ctx.guild, name)
                if member is not None and member not in people:
                    people.append(member)

        if len(people) == 1 and people[0].id != ctx.author.id:
            people.insert(0, ctx.author)

        if len(people) < 2 or people[0].id == people[1].id:
            return None

        return people[0], people[1]

    async def answer_question(self, ctx, question: str | None, mode: str):
        if not question or not question.strip():
            await ctx.send(f"ask me something! like ``{command.prefix}{mode} why is the sky blue?``")
            return

        if len(question) > claude.max_question_length:
            await ctx.send(f"that's a lot... keep it under {claude.max_question_length} characters for me <3")
            return

        if not await self.ready(ctx):
            return

        await self.reply(ctx, question.strip(), mode)

    async def ready(self, ctx) -> bool:
        '''Checks the key and the limits, and counts the question. Tells the person when they have to wait.'''

        if self.get_client() is None:
            await ctx.send("i'm not set up to answer questions yet... the owner needs to add an api key 🖤")
            return False

        reason = self.limits.check(ctx.author.id)

        if reason == "total":
            await ctx.send("i've answered all the questions i can for today... try again tomorrow <3")
            return False
        if reason == "user":
            await ctx.send(f"you've used all {claude.daily_limit_per_user} of your questions for today lmao. try again tomorrow 💕")
            return False
        if reason == "cooldown":
            await ctx.send(f"slow down... ask again in {self.limits.seconds_left(ctx.author.id)} seconds <3")
            return False

        self.limits.use(ctx.author.id)
        return True

    async def reply(self, ctx, prompt: str, mode: str):
        '''Asks Claude and sends the answer, split into as many messages as it needs.'''

        async with ctx.typing():
            try:
                response = await self.client.beta.messages.create(
                    model=claude.model,
                    max_tokens=claude.max_tokens[mode],
                    output_config={"effort": claude.effort},
                    system=f"{persona.personality}\n\n{persona.lengths[mode]}",
                    messages=[{"role": "user", "content": prompt}],
                    betas=[FALLBACK_BETA],
                    fallbacks="default",
                )
            except Exception as error:
                self.limits.refund(ctx.author.id)
                log.exception("%s failed", mode)
                await ctx.send(error_message(error))
                return

        text = answer_text(response)
        if text is None:
            await ctx.send("i'd rather not answer that one, sorry 🖤")
            return

        if response.stop_reason == "max_tokens":
            text += "..."

        for piece in ask_utils.split_message(ask_utils.lowercase_outside_code(text)):
            await ctx.send(piece, allowed_mentions=NO_MENTIONS)
