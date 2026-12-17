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

# Replies ping the person who used the command, and nobody else, even if the text names someone.
REPLY_PING = discord.AllowedMentions(everyone=False, users=False, roles=False, replied_user=True)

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


async def say(ctx, content: str):
    '''Sends a message as a Discord reply to the command, pinging the person who used it, so it
    is clear whose question an answer goes with. If the command message was deleted, it is sent
    as a normal message instead.'''

    await ctx.send(
        content,
        reference=ctx.message.to_reference(fail_if_not_exists=False),
        allowed_mentions=REPLY_PING,
    )


class Ask(commands.Cog):
    '''!ask, !explain, !comment, !settle, and !review: answered by Claude, in Marnie's voice.'''

    def __init__(self, bot: commands.Bot, client=None):
        self.bot = bot
        self.client = client
        self.limits = {
            group: ask_utils.UsageLimits(limit["cooldown_seconds"], limit["per_user"], limit["total"])
            for group, limit in claude.limits.items()
        }

    def get_client(self):
        '''Makes the API client on first use, so the bot still starts without a key.'''

        if self.client is None and anthropic is not None and os.getenv("ANTHROPIC_API_KEY"):
            self.client = anthropic.AsyncAnthropic()
        return self.client

    def limits_for(self, mode: str) -> ask_utils.UsageLimits:
        return self.limits[claude.groups[mode]]

    @commands.command()
    async def ask(self, ctx, *, question: str = None):
        await self.answer_question(ctx, question, "ask")

    @commands.command()
    async def explain(self, ctx, *, question: str = None):
        await self.answer_question(ctx, question, "explain")

    @commands.command()
    async def comment(self, ctx, *, question: str = None):
        original = await self.replied_to(ctx)
        if original is None:
            await say(ctx, f"reply to a message with ``{command.prefix}comment`` and i'll tell you what i think of it <3")
            return

        content = (original.content or "").strip()
        if not content:
            await say(ctx, "that message has no words for me to read...")
            return

        if question and len(question) > claude.max_question_length:
            await say(ctx, f"that's a lot... keep it under {claude.max_question_length} characters for me <3")
            return

        if not await self.ready(ctx, "comment"):
            return

        if len(content) > claude.comment_max_characters:
            content = content[:claude.comment_max_characters] + "..."

        prompt = f"{persona.comment_instructions}\n\n<message>\n{ask_utils.name_of(original.author)}: {content}\n</message>"
        if question and question.strip():
            prompt += f"\n\n{ask_utils.name_of(ctx.author)} also said: {question.strip()}"

        await self.reply(ctx, prompt, "comment")

    async def replied_to(self, ctx):
        '''The message the command replies to, or None if it isn't a reply or the message is gone.'''

        reference = ctx.message.reference
        if reference is None:
            return None

        resolved = reference.resolved
        if resolved is not None and not isinstance(resolved, discord.DeletedReferencedMessage):
            return resolved

        if reference.message_id is None:
            return None

        try:
            return await ctx.channel.fetch_message(reference.message_id)
        except discord.HTTPException:
            return None

    @commands.command()
    async def settle(self, ctx, *, query: str = None):
        if ctx.guild is None:
            await say(ctx, "i can only settle arguments inside a server, silly!")
            return

        people = self.people_to_settle(ctx, query)
        if not await self.ready(ctx, "settle"):
            return

        history = await self.recent_messages(ctx, "settle")
        if history is None:
            return

        transcript = ask_utils.chat_transcript(
            history, command.prefix, claude.history_max_characters, claude.history_max_message_characters,
            people=people, min_people=2,
        )
        if transcript is None:
            self.limits_for("settle").refund(ctx.author.id)
            if people:
                names = " and ".join(f"**{ask_utils.name_of(member)}**" for member in people)
                await say(ctx, f"i don't see {names} both talking here recently... nothing to settle")
            else:
                await say(ctx, "i don't see anyone going back and forth here recently... nothing to settle")
            return

        prompt = persona.settle_instructions
        if people:
            names = " and ".join(ask_utils.name_of(member) for member in people)
            prompt += "\n\n" + persona.settle_focus.format(names=names)
        prompt += f"\n\n<chat>\n{transcript}\n</chat>"

        await self.reply(ctx, prompt, "settle")

    @commands.command()
    async def review(self, ctx):
        if ctx.guild is None:
            await say(ctx, "i can only review chats inside a server, silly!")
            return

        if not await self.ready(ctx, "review"):
            return

        history = await self.recent_messages(ctx, "review")
        if history is None:
            return

        transcript = ask_utils.chat_transcript(
            history, command.prefix, claude.history_max_characters, claude.history_max_message_characters,
        )
        if transcript is None:
            self.limits_for("review").refund(ctx.author.id)
            await say(ctx, "there's nothing here for me to review yet...")
            return

        prompt = f"{persona.review_instructions}\n\n<chat>\n{transcript}\n</chat>"
        await self.reply(ctx, prompt, "review")

    async def recent_messages(self, ctx, mode: str):
        '''The channel's recent messages before the command, oldest first. None (and a refund) if Marnie can't read them.'''

        try:
            history = [message async for message in ctx.channel.history(limit=claude.history_limit, before=ctx.message)]
        except discord.Forbidden:
            self.limits_for(mode).refund(ctx.author.id)
            await say(ctx, "sorry, i'm not allowed to read this channel's message history...")
            return None

        history.reverse()
        return history

    def people_to_settle(self, ctx, query: str | None):
        '''The two people in an argument: two tagged people, or the asker and one tagged person.

        Returns None when the command doesn't name two people, so the whole chat is read.'''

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

        return people[:2]

    async def answer_question(self, ctx, question: str | None, mode: str):
        if not question or not question.strip():
            await say(ctx, f"ask me something! like ``{command.prefix}{mode} why is the sky blue?``")
            return

        if len(question) > claude.max_question_length:
            await say(ctx, f"that's a lot... keep it under {claude.max_question_length} characters for me <3")
            return

        if not await self.ready(ctx, mode):
            return

        await self.reply(ctx, question.strip(), mode)

    async def ready(self, ctx, mode: str) -> bool:
        '''Checks the key and the limits, and counts the use. Tells the person when they have to wait.'''

        if self.get_client() is None:
            await say(ctx, "i'm not set up to answer questions yet... the owner needs to add an api key 🖤")
            return False

        group = claude.groups[mode]
        limits = self.limits[group]
        reason = limits.check(ctx.author.id)

        if reason == "total":
            await say(ctx, f"i've used up all of today's {group}... try again tomorrow <3")
            return False
        if reason == "user":
            await say(ctx, f"you've used all {claude.limits[group]['per_user']} of your {group} for today lmao. try again tomorrow 💕")
            return False
        if reason == "cooldown":
            await say(ctx, f"slow down... try again in {ask_utils.wait_text(limits.seconds_left(ctx.author.id))} <3")
            return False

        limits.use(ctx.author.id)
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
                self.limits_for(mode).refund(ctx.author.id)
                log.exception("%s failed", mode)
                await say(ctx, error_message(error))
                return

        text = answer_text(response)
        if text is None:
            await say(ctx, "i'd rather not answer that one, sorry 🖤")
            return

        if response.stop_reason == "max_tokens":
            text += "..."

        # Only the first piece replies (and pings), so a long answer pings once.
        for number, piece in enumerate(ask_utils.split_message(ask_utils.lowercase_outside_code(text))):
            if number == 0:
                await say(ctx, piece)
            else:
                await ctx.send(piece, allowed_mentions=NO_MENTIONS)
