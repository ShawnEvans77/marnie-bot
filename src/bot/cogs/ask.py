from discord.ext import commands
from ...constants.api import claude
from ...constants.output import command, persona
from ...utils import ask as ask_utils, images, previews, times
from ...utils.text import duration
from yarl import URL
import discord, aiohttp, asyncio, base64, datetime, logging, os, sys

log = logging.getLogger(__name__)

NO_MENTIONS = discord.AllowedMentions.none()
SOMETHING_WRONG = "something went wrong on my end... try again in a bit?"

# Replies ping the person who used the command, and nobody else, even if the text names someone.
REPLY_PING = discord.AllowedMentions(everyone=False, users=False, roles=False, replied_user=True)

# What reading messages and images from Discord can raise. A timeout is an OSError too.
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

IMAGE_TOOL = {
    "name": "view_image",
    "description": persona.view_image_description,
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {"number": {"type": "integer", "description": persona.view_image_number_description}},
        "required": ["number"],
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
            return "my api key isn't working... someone tell the owner to check it"
        if isinstance(error, anthropic.PaymentRequiredError) or "credit" in message or "spend limit" in message:
            return "i'm out of question money for now... someone tell the owner"
        if isinstance(error, anthropic.RateLimitError):
            return "too many questions at once... try again in a minute"
        if isinstance(error, (anthropic.APIConnectionError, anthropic.InternalServerError)):
            return "i can't reach my brain right now... try again in a bit?"

    return SOMETHING_WRONG


def kind_of(mode: str, request: str | None) -> str:
    '''"review_question" for a !review that asks something, and the command itself for everything else.'''

    if mode == "review" and request and not ask_utils.only_asks_for_length(request):
        return "review_question"
    return mode


def length_for(mode: str, request: str | None) -> str:
    '''How long the answer should be. A shorter length the person asked for replaces the usual one,
    so Claude never sees two lengths that disagree.'''

    mode = kind_of(mode, request)
    count = ask_utils.sentences_asked_for(request)
    if count is None or not 1 <= count <= persona.most_sentences[mode]:
        return persona.lengths[mode]

    return persona.exact_length.format(count=f"{count} sentence{'s' if count != 1 else ''}")


def transcript_of(history, **options) -> tuple[str | None, dict]:
    '''The recent chat as text for !settle and !review, kept within the limits in claude.py, and its images
    by number.'''

    chat_images = {}
    transcript = ask_utils.chat_transcript(
        history, command.prefix, claude.history_max_characters, claude.history_max_message_characters,
        images=chat_images, **options,
    )
    return transcript, chat_images


def images_sent(*messages) -> list[tuple]:
    '''Every image attached to or linked in these messages, with the message it's in. A message can be None.
    Attached ones come first, because only so many are looked at and a link has words too.'''

    found = [(message, image) for message in messages if message is not None for image in images.images_in(message)]
    return sorted(found, key=lambda pair: isinstance(pair[1], images.LinkedImage))


def own_previews(ctx) -> str:
    '''The previews of the links typed in a command, for the prompt. Together they get as much room as a
    replied message, split evenly, so a long one can't hide the others.'''

    share = claude.replied_max_characters // max(1, len(previews.link_embeds(ctx.message)))
    return previews.link_previews(ctx.message, min(claude.link_sent_max_characters, share))


def with_previews(ctx, text: str) -> str:
    '''What someone typed after a command, in words Claude can read, and the previews of its links.'''

    return " ".join(filter(None, [ask_utils.codes_to_words(text, ctx.message.mentions).strip(), own_previews(ctx)]))


def replied_message(ctx, replied) -> str:
    '''The message a command replies to, for the prompt, after a line on how to read it. Empty without one.'''

    quoted = ask_utils.quoted_message(replied, claude.replied_max_characters) if replied is not None else ""
    return f"{persona.replying_instructions.format(asker=ask_utils.name_of(ctx.author))}\n\n{quoted}" if quoted else ""


def replied_post(ctx, replied) -> str:
    '''The same for !settle and !review, which only use it when it has a link with a preview.'''

    quoted = replied_message(ctx, replied)
    return quoted if previews.MARK in quoted else ""


def request_about(ctx, mode: str, query: str | None, sent: list, post: str) -> str | None:
    '''What someone typed after !settle or !review. If that doesn't say what they want, it's about the image
    they sent, or the post they linked or replied to.'''

    only_links = all(isinstance(image, images.LinkedImage) for _, image in sent)
    if only_links and (post or own_previews(ctx)):
        return ask_utils.request_with_image(query, persona.only_a_post[mode])
    if sent:
        return ask_utils.request_with_image(query, persona.only_an_image[mode])
    return query


def time_and_place(ctx) -> str:
    '''What time it is and where the command was used, for the prompt.'''

    now = persona.time.format(now=times.date_and_time(ctx.message.created_at), zone=times.ZONE_NAME)
    if ctx.guild is None:
        return f"{now}\n\n{persona.in_dms}"

    # A thread discord.py hasn't heard of yet has no name.
    channel = getattr(ctx.channel, "name", "unknown")
    return f"{now}\n\n{persona.in_server.format(channel=channel, server=ctx.guild.name)}"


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
        self.image_lock = asyncio.Lock()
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

    async def cog_before_invoke(self, ctx):
        '''Discord adds a link's preview a moment after the message, so this waits for every link's before the
        command runs.'''

        message = ctx.message
        links = set(previews.SHOWN_LINK.findall(message.content))
        if message.flags.suppress_embeds or len(message.embeds) >= len(links):
            return

        def has_previews(before, after) -> bool:
            return after.id == message.id and len(after.embeds) >= len(links)

        try:
            _, edited = await self.bot.wait_for("message_edit", check=has_previews, timeout=claude.link_seconds)
        except TimeoutError:
            return  # Some links have no preview. discord.py already added the others to the message.
        message.embeds = edited.embeds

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
        # What she's asked about comes first, even if the command has an image of its own.
        sent = images_sent(original) + images_sent(ctx.message)
        linked = own_previews(ctx)

        if original is not None:
            quoted = ask_utils.quoted_message(original, claude.replied_max_characters)
            if not quoted:
                await say(ctx, "that message has no words or images for me to look at...")
                return
        elif sent or linked or self.cant_see(ctx):
            # The image or link on the command is what to comment on. ready() turns down a file she can't see.
            shown = f"{linked} [image]".strip() if sent else linked
            quoted = f"<message>\n{ask_utils.name_of(ctx.author)}: {shown}\n</message>"
        else:
            await say(ctx, f"reply to a message with ``{command.prefix}comment``, or attach an image or a link, and i'll tell you what i think of it")
            return

        if await self.too_long(ctx, question or ""):
            return

        if not await self.ready(ctx, "comment"):
            return

        chat, chat_images = await self.context(ctx, original)
        parts = [chat, persona.comment_instructions, quoted]
        if question and question.strip():
            said = f"{ask_utils.name_of(ctx.author)} also said: {ask_utils.codes_to_words(question.strip(), ctx.message.mentions)}"
            # Without a reply, the previews are already in the message above.
            parts.append(f"{said} {linked}" if linked and original is not None else said)

        await self.reply(ctx, "\n\n".join(filter(None, parts)), "comment", question, sent, chat_images)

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

    async def context(self, ctx, replied=None) -> tuple[str, dict]:
        '''The chat around the message the command replies to, or before the command, for the prompt, and
        its images by number.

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
            return "", {}

        chat_images = {}
        transcript = ask_utils.chat_transcript(
            history[::-1], None, claude.context_max_characters, claude.context_max_message_characters,
            me=ctx.me, replied=replied, images=chat_images, now=ctx.message.created_at,
        )
        if transcript is None:
            return "", {}

        instructions = persona.context_instructions.format(asker=ask_utils.name_of(ctx.author))
        return f"{instructions}\n\n<chat>\n{transcript}\n</chat>", chat_images

    @commands.command()
    async def settle(self, ctx, *, query: str = None):
        if ctx.guild is None:
            await say(ctx, "i can only settle arguments in a server, not in dms.")
            return

        replied = await self.replied_to(ctx)
        sent = images_sent(ctx.message, replied)
        post = replied_post(ctx, replied)
        query = request_about(ctx, "settle", query, sent, post)

        pinged = ask_utils.pinged_people(query, ctx.message.mentions, ctx.me.id)
        if ask_utils.has_words(query) and not ask_utils.only_asks_for_length(query):
            await self.settle_described(ctx, query, pinged, sent, post)
            return

        people = self.people_to_settle(ctx, pinged)
        if not await self.ready(ctx, "settle"):
            return

        history = await self.recent_messages(ctx, "settle")
        if history is None:
            return

        transcript, chat_images = transcript_of(history, people=people, min_people=2)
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

        await self.reply(ctx, prompt, "settle", query, [], chat_images)

    async def settle_described(self, ctx, query: str, pinged: list, sent: list, post: str):
        '''Settles an argument described in words or shown in an image or a post, or between people named
        without pinging them.

        Claude works out who is meant, from the member list and the recent chat. The people don't
        need to have talked recently, because the description may be all there is.'''

        if await self.too_long(ctx, query) or not await self.ready(ctx, "settle"):
            return

        history = await self.recent_messages(ctx, "settle")
        if history is None:
            return

        transcript, chat_images = transcript_of(history)

        prompt = persona.settle_described_instructions.format(asker=ask_utils.name_of(ctx.author))
        if pinged:
            names = " and ".join(ask_utils.name_of(member) for member in pinged)
            prompt += "\n\n" + persona.settle_pinged.format(names=names)
        prompt += self.request_and_members(ctx, query, post)
        prompt += f"\n\n<chat>\n{transcript or persona.empty_chat}\n</chat>"

        await self.reply(ctx, prompt, "settle", query, sent, chat_images)

    @commands.command()
    async def review(self, ctx, *, query: str = None):
        if ctx.guild is None:
            await say(ctx, "i can only review chats in a server, not in dms.")
            return

        replied = await self.replied_to(ctx)
        sent = images_sent(ctx.message, replied)
        post = replied_post(ctx, replied)
        query = request_about(ctx, "review", (query or "").strip(), sent, post)

        if await self.too_long(ctx, query) or not await self.ready(ctx, "review"):
            return

        history = await self.recent_messages(ctx, "review")
        if history is None:
            return

        transcript, chat_images = transcript_of(history)
        if transcript is None and not (sent or post or own_previews(ctx)):
            self.refund(ctx, "review")
            await say(ctx, "there's nothing here for me to review yet...")
            return

        if kind_of("review", query) == "review_question":
            prompt = persona.review_question_instructions.format(asker=ask_utils.name_of(ctx.author))
            prompt += self.request_and_members(ctx, query, post)
        else:
            prompt = persona.review_instructions
        prompt += f"\n\n<chat>\n{transcript or persona.empty_chat}\n</chat>"
        await self.reply(ctx, prompt, "review", query, sent, chat_images)

    def request_and_members(self, ctx, query: str, post: str) -> str:
        '''What the person typed after the command, the post they replied to, and who is in the server, for the prompt.'''

        request = f"<request>\n{with_previews(ctx, query)}\n</request>"
        members = f"<members>\n{ask_utils.member_list(ctx.guild.members, claude.member_list_max)}\n</members>"
        return "".join(f"\n\n{part}" for part in (request, post, members) if part)

    async def too_long(self, ctx, text: str) -> bool:
        '''Tells the person when their text is over the limit.'''

        if len(text) <= claude.max_question_length:
            return False

        await say(ctx, f"that's a lot... keep it under {claude.max_question_length} characters for me")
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
        replied = await self.replied_to(ctx)
        sent = images_sent(ctx.message, replied)
        question = (question or "").strip()
        if sent and not ask_utils.has_words(question):
            question = f"{persona.only_an_image[mode]} {question}".strip()

        # Someone who only sent a file she can't see hears about that instead, from ready().
        if not question and not self.cant_see(ctx):
            await say(ctx, f"ask me something! like ``{command.prefix}{mode} why is the sky blue?``")
            return

        if await self.too_long(ctx, question) or not await self.ready(ctx, mode):
            return

        chat, chat_images = await self.context(ctx, replied)
        parts = [chat, replied_message(ctx, replied), with_previews(ctx, question)]
        await self.reply(ctx, "\n\n".join(filter(None, parts)), mode, question, sent, chat_images)

    def cant_see(self, ctx) -> bool:
        '''True when the files attached to the command have no image that Claude can see.'''

        attachments = getattr(ctx.message, "attachments", None)
        return bool(attachments) and not any(images.can_see(file.content_type) for file in attachments)

    async def ready(self, ctx, mode: str) -> bool:
        '''Checks the attached files, the key, and the limits, and counts the use. Tells the person what's wrong
        or when they have to wait.'''

        if self.cant_see(ctx):
            await say(ctx, "i can only look at png, jpg, webp, and gif images... that one's something else")
            return False

        if await self.get_client() is None:
            await say(ctx, "i'm not set up to answer questions yet... the owner needs to add an api key")
            return False

        group = claude.groups[mode]
        limits = self.limits[group]
        reason = limits.check(ctx.author.id, mode)

        if reason == "total":
            await say(ctx, f"i've used up all of today's {group}... try again tomorrow")
            return False
        if reason == "user":
            await say(ctx, f"you've used all {claude.limits[group]['per_user']} of your {group} for today. try again tomorrow")
            return False
        if reason == "command":
            await say(ctx, f"you've used all {claude.command_limits[mode]} of your ``{command.prefix}{mode}`` uses for today. you've still got ``{command.prefix}ask``, though")
            return False

        # Every AI command except the ones in no_cooldown starts the shared cooldown.
        wait = 0 if mode in claude.no_cooldown else max(
            limits.seconds_left(ctx.author.id),
            *(used.seconds_left(ctx.author.id, claude.shared_cooldown_seconds) for used in self.limits.values()),
        )
        if wait > 0:
            await say(ctx, f"slow down... try again in {duration(wait)}")
            return False

        limits.use(ctx.author.id, mode)
        return True

    async def download(self, image) -> bytes:
        '''Downloads an image. Raises an ImageError if it can't.'''

        try:
            async with asyncio.timeout(claude.image_seconds):
                if isinstance(image, images.LinkedImage):
                    # The address is signed, so it only works exactly as Discord wrote it. As plain text,
                    # aiohttp would tidy it first, and Discord would answer 401.
                    data = await self.bot.http.get_from_cdn(URL(image.url, encoded=True))
                else:
                    data = await image.read()
        except READ_ERRORS as error:
            log.warning("couldn't download an image: %s, status %s", type(error).__name__, getattr(error, "status", None))
            raise images.ImageError("i couldn't download that image... try again in a bit?") from error

        if len(data) > claude.image_max_bytes:
            raise images.ImageError(images.TOO_BIG)
        return data

    async def image_block(self, image) -> dict:
        '''Downloads an image and shrinks it, for the prompt. Raises an ImageError if it can't.'''

        if images.too_big(image):
            raise images.ImageError(images.TOO_BIG)

        # Images are opened one at a time, because that takes a lot of memory. Linked ones are also downloaded
        # one at a time, because their size in bytes isn't known before that.
        linked = isinstance(image, images.LinkedImage)
        data = None if linked else await self.download(image)
        async with self.image_lock:
            if linked:
                data = await self.download(image)
            data = await asyncio.to_thread(images.shrink, data)

        return {
            "type": "image",
            "source": {"type": "base64", "media_type": "image/png", "data": base64.b64encode(data).decode()},
        }

    async def sent_blocks(self, ctx, sent: list, chat_images: dict, limit: int) -> list[dict]:
        '''The images sent with a command, each with a line saying whose it is. The ones that are also in
        the chat keep their number from there.

        When none of them can be used, this raises an ImageError, unless they're all in a replied message
        that also has words, or in posts, which have words too. Then the question may be about those, so
        Claude is only told.'''

        numbers = {image.id: number for number, image in chat_images.items()}
        blocks = []
        opened = False
        problem = None

        for message, image in sent[:limit]:
            linked = isinstance(image, images.LinkedImage)
            name = f"[image {numbers[image.id]}]" if image.id in numbers else "image"
            label = f"{name} {'from a link ' if linked else ''}sent by {ask_utils.name_of(message.author)}"
            try:
                blocks += [{"type": "text", "text": f"{label}:"}, await self.image_block(image)]
                opened = True
            except images.ImageError as error:
                blocks.append({"type": "text", "text": f"{label}: {persona.image_unopened}"})
                words = ask_utils.words_of(message)
                only_image = previews.MARK not in words if linked else (message is ctx.message or not words)
                if only_image:
                    problem = error

        if problem is not None and not opened:
            raise problem

        if len(sent) > limit:
            blocks.append({"type": "text", "text": persona.images_left_out.format(count=len(sent) - limit, limit=limit)})

        return blocks

    async def answer(self, ctx, prompt: str, mode: str, request: str | None, sent: list, chat_images: dict):
        '''Claude's final response. Claude may look up members (in a server) or open images from the chat
        first if it needs to.'''

        limit = claude.max_images[kind_of(mode, request)]
        content = f"{prompt}\n\n{length_for(mode, request)}"
        if sent:
            content = [*await self.sent_blocks(ctx, sent, chat_images, limit), {"type": "text", "text": content}]

        sent_ids = {image.id for _, image in sent[:limit]}
        unopened = {number: image for number, image in chat_images.items() if image.id not in sent_ids}
        images_left = limit - len(sent_ids)

        asker = persona.asker.format(
            name=ask_utils.name_of(ctx.author), username=ctx.author.name, id=ctx.author.id,
        )
        system = [persona.personality, persona.length_requests, persona.reply_format, asker]
        tools = []
        if ctx.guild is not None:
            system.append(persona.lookup)
            tools.append(LOOKUP_TOOL)
        if previews.MARK in prompt:
            system.append(persona.link_previews)
        if sent or chat_images:
            system.append(persona.images)
        if unopened and images_left > 0:
            system.append(persona.view_image)
            tools.append(IMAGE_TOOL)
        system.append(time_and_place(ctx))

        options = {"tools": tools} if tools else {}
        messages = [{"role": "user", "content": content}]
        lookups = 0

        while True:
            if tools and lookups == claude.max_lookups:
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

            # A tool call that came out malformed. The rest of the response can be cut off, so none of it
            # is used. Raising here gives the person their use back.
            if response.stop_reason == "schema_enforcement_failed":
                raise RuntimeError("Claude's tool call didn't match its schema")

            if response.stop_reason != "tool_use" or lookups == claude.max_lookups:
                return response

            lookups += 1
            results = []
            for call in response.content:
                if call.type != "tool_use":
                    continue
                if call.name == IMAGE_TOOL["name"]:
                    results.append(await self.open_image(call, unopened if images_left > 0 else {}))
                    images_left -= 1
                else:
                    results.append(self.run_lookup(ctx, call))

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

    async def open_image(self, call, chat_images: dict) -> dict:
        '''Answers Claude's request to see an image from the chat.'''

        result = {"type": "tool_result", "tool_use_id": call.id}
        number = call.input.get("number") if isinstance(call.input, dict) else None
        image = chat_images.get(number) if isinstance(number, int) else None
        if image is None:
            return {**result, "content": "you can't open that image. answer without it", "is_error": True}

        try:
            return {**result, "content": [await self.image_block(image)]}
        except images.ImageError:
            return {**result, "content": "that image couldn't be opened. answer without it", "is_error": True}

    async def reply(self, ctx, prompt: str, mode: str, request: str | None, sent: list, chat_images: dict):
        '''Asks Claude and sends the answer, split into as many messages as it needs.

        request is what the person typed after the command, which may ask for a length. sent holds the images
        sent with the command, from images_sent, and chat_images the ones in the chat, by number.'''

        async with ctx.typing():
            try:
                response = await self.answer(ctx, prompt, mode, request, sent, chat_images)
            except images.ImageError as error:
                self.refund(ctx, mode)
                await say(ctx, str(error))
                return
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
            await say(ctx, "i'd rather not answer that one, sorry")
            return

        if response.stop_reason == "max_tokens":
            text += "..."

        # Only the first piece replies (and pings), so a long answer pings once.
        for number, piece in enumerate(ask_utils.split_message(ask_utils.for_discord(text, ctx.message.created_at))):
            if number == 0:
                await say(ctx, piece)
            else:
                await ctx.send(piece, allowed_mentions=NO_MENTIONS)
