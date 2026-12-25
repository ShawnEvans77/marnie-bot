from discord.ext import commands
from ...constants.api import claude
from ...constants.output import command, persona
from ...utils import ask as ask_utils
from ...utils.text import duration
import discord, aiohttp, asyncio, datetime, logging, os, sys

log = logging.getLogger(__name__)

NO_MENTIONS = discord.AllowedMentions.none()
SOMETHING_WRONG = "something went wrong on my end... try again in a bit?"

# Replies ping the person who used the command, and nobody else, even if the text names someone.
REPLY_PING = discord.AllowedMentions(everyone=False, users=False, roles=False, replied_user=True)

# What reading messages from Discord can raise.
READ_ERRORS = (discord.HTTPException, aiohttp.ClientError, OSError)

# Server-side fallback: if the model declines a request for policy reasons,
# the API retries it on a fallback model in the same call.
FALLBACK_BETA = "server-side-fallback-2026-07-01"

LOOKUP_TOOL = {
    "name": "look_up_members",
    "description": persona.lookup_description,
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {"name": {"type": "string", "description": persona.lookup_name_description}},
        "required": ["name"],
        "additionalProperties": False,
    },
}


def make_client():
    '''Makes the API client.

    Importing the library takes seconds, so this runs in a worker thread and not when Marnie starts.'''

    import anthropic
    return anthropic.AsyncAnthropic()


def text_of(response) -> str:
    return "".join(block.text for block in response.content if block.type == "text")


def cut_off_early(response) -> bool:
    '''Returns whether the answer ran out of tokens before its <reply> began, leaving only Claude's draft.'''

    return response.stop_reason == "max_tokens" and "<reply>" not in text_of(response)


def answer_text(response) -> str | None:
    '''Pulls the answer out of an API response. Returns None when the model declined.

    Only what's inside the <reply> tags is sent, so Claude's working-out never shows up in
    chat. An answer without tags is sent whole, and one cut off early may lack the end tag.'''

    if response.stop_reason == "refusal":
        return None

    text = text_of(response)
    if "<reply>" in text:
        text = text.rpartition("<reply>")[2]
    return text.partition("</reply>")[0].strip() or None


def error_message(error: Exception) -> str:
    '''What Marnie says when the API call fails.'''

    # The library is already loaded if it raised this error, so there is no need to import it here.
    anthropic = sys.modules.get("anthropic")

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

    return SOMETHING_WRONG


def length_for(mode: str, request: str | None) -> str:
    '''How long the answer should be. A shorter length the person asked for replaces the usual one,
    so Claude never sees two lengths that disagree.'''

    if mode == "review" and request and not ask_utils.only_asks_for_length(request):
        mode = "review_question"

    count = ask_utils.sentences_asked_for(request)
    if count is None or not 1 <= count <= persona.most_sentences[mode]:
        return persona.lengths[mode]

    return persona.exact_length.format(count=f"{count} sentence{'s' if count != 1 else ''}")


def transcript_of(history, **options) -> str | None:
    '''The recent chat as text for !settle and !review, kept within the limits in claude.py.'''

    return ask_utils.chat_transcript(
        history, command.prefix, claude.history_max_characters, claude.history_max_message_characters, **options,
    )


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
        self.client_lock = asyncio.Lock()
        self.limits = {
            group: ask_utils.UsageLimits(
                limit["cooldown_seconds"], limit["per_user"], limit["total"], claude.command_limits, claude.no_cooldown,
            )
            for group, limit in claude.limits.items()
        }

    @commands.Cog.listener()
    async def on_ready(self):
        # Gets the slow part done before anyone asks something.
        await self.get_client()

    async def get_client(self):
        '''Returns the API client, making it the first time. None if there is no key.'''

        if self.client is None and os.getenv("ANTHROPIC_API_KEY"):
            async with self.client_lock:
                if self.client is None:
                    self.client = await asyncio.to_thread(make_client)

        return self.client

    def refund(self, ctx, mode: str):
        '''Gives a use back when it didn't get an answer.'''

        self.limits[claude.groups[mode]].refund(ctx.author.id, mode)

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

        quoted = ask_utils.quoted_message(original, claude.replied_max_characters)
        if not quoted:
            await say(ctx, "that message has no words for me to read...")
            return

        if await self.too_long(ctx, question or ""):
            return

        if not await self.ready(ctx, "comment"):
            return

        parts = [await self.context(ctx, original), persona.comment_instructions, quoted]
        if question and question.strip():
            parts.append(f"{ask_utils.name_of(ctx.author)} also said: {ask_utils.pings_to_names(question.strip(), ctx.message.mentions)}")

        await self.reply(ctx, "\n\n".join(filter(None, parts)), "comment", question)

    async def replied_to(self, ctx):
        '''The message the command replies to, or None if it isn't a reply or the message is gone.'''

        reference = ctx.message.reference
        if reference is None:
            return None

        resolved = reference.resolved
        if isinstance(resolved, discord.DeletedReferencedMessage):
            return None
        if resolved is not None:
            return resolved

        if reference.message_id is None:
            return None

        try:
            return await ctx.channel.fetch_message(reference.message_id)
        except READ_ERRORS:
            return None

    async def context(self, ctx, replied=None) -> str:
        '''The chat around the message the command replies to, or before the command, for the prompt.

        It only helps Claude follow along, so it's empty when nobody talked or Marnie can't read the chat.'''

        center = ctx.message if replied is None else replied
        nearby = datetime.timedelta(minutes=claude.context_minutes)

        try:
            history = [message async for message in ctx.channel.history(
                limit=claude.context_limit,
                around=replied,
                after=center.created_at - nearby,
                before=min(center.created_at + nearby, ctx.message.created_at),
                oldest_first=False,
            )]
        except READ_ERRORS as error:
            log.warning("answering without the chat, because it couldn't be read: %s", type(error).__name__)
            return ""

        transcript = ask_utils.chat_transcript(
            history[::-1], None, claude.context_max_characters, claude.context_max_message_characters,
            me=ctx.me, replied=replied,
        )
        if transcript is None:
            return ""

        instructions = persona.context_instructions.format(asker=ask_utils.name_of(ctx.author))
        return f"{instructions}\n\n<chat>\n{transcript}\n</chat>"

    @commands.command()
    async def settle(self, ctx, *, query: str = None):
        if ctx.guild is None:
            await say(ctx, "i can only settle arguments inside a server, silly!")
            return

        pinged = ask_utils.pinged_people(query, ctx.message.mentions, ctx.me.id)
        if ask_utils.has_words(query) and not ask_utils.only_asks_for_length(query):
            await self.settle_described(ctx, query, pinged)
            return

        people = self.people_to_settle(ctx, pinged)
        if not await self.ready(ctx, "settle"):
            return

        history = await self.recent_messages(ctx, "settle")
        if history is None:
            return

        transcript = transcript_of(history, people=people, min_people=2)
        if transcript is None:
            self.refund(ctx, "settle")
            if people:
                names = " and ".join(f"**{discord.utils.escape_markdown(ask_utils.name_of(member))}**" for member in people)
                await say(ctx, f"i don't see {names} both talking here recently... nothing to settle")
            else:
                await say(ctx, "i don't see anyone going back and forth here recently... nothing to settle")
            return

        prompt = persona.settle_instructions
        if people:
            names = " and ".join(ask_utils.name_of(member) for member in people)
            prompt += "\n\n" + persona.settle_focus.format(names=names)
        prompt += f"\n\n<chat>\n{transcript}\n</chat>"

        await self.reply(ctx, prompt, "settle", query)

    async def settle_described(self, ctx, query: str, pinged: list):
        '''Settles an argument described in words, or between people named without pinging them.

        Claude works out who is meant, from the member list and the recent chat. The people don't
        need to have talked recently, because the description may be all there is.'''

        if await self.too_long(ctx, query) or not await self.ready(ctx, "settle"):
            return

        history = await self.recent_messages(ctx, "settle")
        if history is None:
            return

        transcript = transcript_of(history)

        prompt = persona.settle_described_instructions.format(asker=ask_utils.name_of(ctx.author))
        if pinged:
            names = " and ".join(ask_utils.name_of(member) for member in pinged)
            prompt += "\n\n" + persona.settle_pinged.format(names=names)
        prompt += self.request_and_members(ctx, query)
        prompt += f"\n\n<chat>\n{transcript or persona.empty_chat}\n</chat>"

        await self.reply(ctx, prompt, "settle", query)

    @commands.command()
    async def review(self, ctx, *, query: str = None):
        if ctx.guild is None:
            await say(ctx, "i can only review chats inside a server, silly!")
            return

        query = (query or "").strip()
        if await self.too_long(ctx, query) or not await self.ready(ctx, "review"):
            return

        history = await self.recent_messages(ctx, "review")
        if history is None:
            return

        transcript = transcript_of(history)
        if transcript is None:
            self.refund(ctx, "review")
            await say(ctx, "there's nothing here for me to review yet...")
            return

        if query and not ask_utils.only_asks_for_length(query):
            prompt = persona.review_question_instructions.format(asker=ask_utils.name_of(ctx.author))
            prompt += self.request_and_members(ctx, query)
        else:
            prompt = persona.review_instructions
        prompt += f"\n\n<chat>\n{transcript}\n</chat>"
        await self.reply(ctx, prompt, "review", query)

    def request_and_members(self, ctx, query: str) -> str:
        '''What the person typed after the command, and who is in the server, for the prompt.'''

        request = ask_utils.pings_to_names(query, ctx.message.mentions).strip()
        members = ask_utils.member_list(ctx.guild.members, claude.member_list_max)
        return f"\n\n<request>\n{request}\n</request>\n\n<members>\n{members}\n</members>"

    async def too_long(self, ctx, text: str) -> bool:
        '''Tells the person when their text is over the limit.'''

        if len(text) <= claude.max_question_length:
            return False

        await say(ctx, f"that's a lot... keep it under {claude.max_question_length} characters for me <3")
        return True

    async def recent_messages(self, ctx, mode: str):
        '''The channel's recent messages before the command, oldest first. None (and a refund) if Marnie can't read them.'''

        try:
            history = [message async for message in ctx.channel.history(limit=claude.history_limit, before=ctx.message)]
        except discord.Forbidden:
            self.refund(ctx, mode)
            await say(ctx, "sorry, i'm not allowed to read this channel's message history...")
            return None
        except READ_ERRORS:
            self.refund(ctx, mode)
            log.exception("%s couldn't read the chat", mode)
            await say(ctx, "sorry, i couldn't read the chat right now... try again in a bit?")
            return None

        history.reverse()
        return history

    def people_to_settle(self, ctx, pinged: list):
        '''The two people in an argument: two pinged people, or the asker and one pinged person.

        Returns None when nobody else is pinged, so the whole chat is read.'''

        people = list(pinged)
        if len(people) == 1 and people[0].id != ctx.author.id:
            people.insert(0, ctx.author)

        return people[:2] if len(people) >= 2 else None

    async def answer_question(self, ctx, question: str | None, mode: str):
        if not question or not question.strip():
            await say(ctx, f"ask me something! like ``{command.prefix}{mode} why is the sky blue?``")
            return

        if await self.too_long(ctx, question) or not await self.ready(ctx, mode):
            return

        replied = await self.replied_to(ctx)
        quoted = ask_utils.quoted_message(replied, claude.replied_max_characters) if replied is not None else ""

        parts = [await self.context(ctx, replied)]
        if quoted:
            parts += [persona.replying_instructions.format(asker=ask_utils.name_of(ctx.author)), quoted]
        parts.append(ask_utils.pings_to_names(question.strip(), ctx.message.mentions))

        await self.reply(ctx, "\n\n".join(filter(None, parts)), mode, question)

    async def ready(self, ctx, mode: str) -> bool:
        '''Checks the key and the limits, and counts the use. Tells the person when they have to wait.'''

        if await self.get_client() is None:
            await say(ctx, "i'm not set up to answer questions yet... the owner needs to add an api key 🖤")
            return False

        group = claude.groups[mode]
        limits = self.limits[group]
        reason = limits.check(ctx.author.id, mode)

        if reason == "total":
            await say(ctx, f"i've used up all of today's {group}... try again tomorrow <3")
            return False
        if reason == "user":
            await say(ctx, f"you've used all {claude.limits[group]['per_user']} of your {group} for today lmao. try again tomorrow 💕")
            return False
        if reason == "command":
            await say(ctx, f"you've used all {claude.command_limits[mode]} of your ``{command.prefix}{mode}`` uses for today lmao. you still have ``{command.prefix}ask`` tho 💕")
            return False

        # Every AI command except the ones in no_cooldown starts the shared cooldown.
        wait = 0 if mode in claude.no_cooldown else max(
            limits.seconds_left(ctx.author.id),
            *(used.seconds_left(ctx.author.id, claude.shared_cooldown_seconds) for used in self.limits.values()),
        )
        if wait > 0:
            await say(ctx, f"slow down... try again in {duration(wait)} <3")
            return False

        limits.use(ctx.author.id, mode)
        return True

    async def answer(self, ctx, prompt: str, mode: str, request: str | None = None):
        '''Claude's final response. In a server, Claude may look up members first if it needs to.'''

        asker = persona.asker.format(
            name=ask_utils.name_of(ctx.author), username=ctx.author.name, id=ctx.author.id,
        )
        system = [persona.personality, persona.length_requests, persona.reply_format, asker]
        options = {}
        if ctx.guild is not None:
            system.append(persona.lookup)
            options["tools"] = [LOOKUP_TOOL]

        messages = [{"role": "user", "content": f"{prompt}\n\n{length_for(mode, request)}"}]
        lookups = 0

        while True:
            if options and lookups == claude.max_lookups:
                options["tool_choice"] = {"type": "none"}

            response = await self.client.beta.messages.create(
                model=claude.model,
                max_tokens=claude.max_tokens[mode],
                output_config={"effort": claude.effort},
                system="\n\n".join(system),
                messages=messages,
                betas=[FALLBACK_BETA],
                fallbacks="default",
                **options,
            )
            # How much each request really costs, without anything people typed.
            log.info("%s used %d input and %d output tokens", mode, response.usage.input_tokens, response.usage.output_tokens)

            # A lookup that came out malformed. The rest of the response can be cut off, so none of it
            # is used. Raising here gives the person their use back.
            if response.stop_reason == "schema_enforcement_failed":
                raise RuntimeError("Claude's member lookup didn't match its schema")

            if response.stop_reason != "tool_use" or lookups == claude.max_lookups:
                return response

            lookups += 1
            results = [self.run_lookup(ctx, block) for block in response.content if block.type == "tool_use"]
            messages = messages + [
                {"role": "assistant", "content": response.content},
                {"role": "user", "content": results},
            ]

    def run_lookup(self, ctx, call) -> dict:
        '''Answers one of Claude's member lookups.'''

        result = {"type": "tool_result", "tool_use_id": call.id}
        name = call.input.get("name") if isinstance(call.input, dict) else None
        if call.name != LOOKUP_TOOL["name"] or not isinstance(name, str):
            return {**result, "content": "use look_up_members with a name", "is_error": True}

        return {**result, "content": ask_utils.look_up_members(ctx.guild.members, name, claude.member_list_max)}

    async def reply(self, ctx, prompt: str, mode: str, request: str | None = None):
        '''Asks Claude and sends the answer, split into as many messages as it needs.

        request is what the person typed after the command, which may ask for a length.'''

        async with ctx.typing():
            try:
                response = await self.answer(ctx, prompt, mode, request)
            except Exception as error:
                self.refund(ctx, mode)
                log.exception("%s failed", mode)
                await say(ctx, error_message(error))
                return

        # What was asked is left out, so the logs never hold people's messages.
        if response.stop_reason == "refusal":
            log.warning(
                "%s refused, category: %s, request id: %s", mode,
                getattr(getattr(response, "stop_details", None), "category", None),
                getattr(response, "_request_id", None),
            )

        if cut_off_early(response):
            self.refund(ctx, mode)
            log.warning("%s ran out of tokens before its answer began", mode)
            await say(ctx, SOMETHING_WRONG)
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
