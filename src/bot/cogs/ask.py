from discord.ext import commands
from ..helpers import NO_HISTORY, safe_name
from ...constants.api import claude
from ...constants.output import command, persona
from ...utils import ask as ask_utils, images, previews, times
from ...utils.text import duration, join, plural, split_message
from dataclasses import dataclass, field
from yarl import URL
import discord, aiohttp, asyncio, base64, logging, os, sys

log = logging.getLogger(__name__)

NO_MENTIONS = discord.AllowedMentions.none()
SOMETHING_WRONG = "something went wrong on my end... try again in a bit?"

# Replies ping the person who used the command, and nobody else, even if the text names someone.
REPLY_PING = discord.AllowedMentions(everyone=False, users=False, roles=False, replied_user=True)

# Discord's error code for replying in a channel whose message history she can't read.
CANT_REPLY = 160002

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

PICTURE_TOOL = {
    "name": "view_profile_picture",
    "description": persona.view_profile_picture_description,
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {"name": {"type": "string", "description": persona.view_profile_picture_name_description}},
        "required": ["name"],
        "additionalProperties": False,
    },
}


@dataclass
class Request:
    '''What one use of a command asks Claude.

    text is what the person typed after the command, which may ask for a length. sent holds the images sent with
    the command, from images_sent, and chat_images the ones in the chat, by number. paid turns True once Claude
    has responded, even if there turns out to be nothing to post. download_seconds is how much longer its images
    may take to download.'''

    mode: str
    prompt: str
    text: str | None = None
    sent: list = field(default_factory=list)
    chat_images: dict = field(default_factory=dict)
    paid: bool = False
    download_seconds: float = claude.all_images_seconds


def make_client():
    '''Makes the API client.

    Importing the library takes seconds, so this runs in a worker thread and not when Marnie starts.'''

    import anthropic
    timeout = anthropic.Timeout(claude.request_seconds, connect=claude.connect_seconds)
    return anthropic.AsyncAnthropic(timeout=timeout, max_retries=claude.max_retries)


def answer_text(response) -> str | None:
    '''Pulls the answer out of an API response. Returns None when there's nothing to post.

    Only what's inside the <reply> tags is sent, so Claude's working-out never shows up in
    chat. An answer without tags is sent whole, unless it ran out of tokens, because then it's only
    Claude's draft. One cut off after <reply> lacks the end tag.'''

    if response.stop_reason == "refusal":
        return None

    text = "".join(block.text for block in response.content if block.type == "text")
    if "<reply>" in text:
        text = text.rpartition("<reply>")[2]
    elif response.stop_reason == "max_tokens":
        return None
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

    return persona.exact_length.format(count=plural(count, "sentence"))


def transcript_of(history, **options) -> tuple[str | None, dict]:
    '''The recent chat as text for !settle and !review, kept within the limits in claude.py, and its images
    by number.'''

    return ask_utils.chat_transcript(
        history, command.prefix, claude.history_max_characters, claude.history_max_message_characters, **options,
    )


def join_parts(*parts: str | None) -> str:
    '''The parts of a prompt with an empty line between them. Empty ones are left out.'''

    return "\n\n".join(filter(None, parts))


def names_of(members) -> str:
    return join([ask_utils.name_of(member) for member in members])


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

    return " ".join(filter(None, [ask_utils.typed_words(text, ctx.message.mentions).strip(), own_previews(ctx)]))


def replied_message(ctx, replied) -> str:
    '''The message a command replies to, for the prompt, after a line on how to read it. Empty without one.'''

    quoted = ask_utils.quoted_message(replied, claude.replied_max_characters) if replied is not None else ""
    return join_parts(persona.replying_instructions.format(asker=ask_utils.name_of(ctx.author)), quoted) if quoted else ""


def replied_post(ctx, replied) -> str:
    '''The same for !settle and !review, which only use it when it has a link with a preview.'''

    quoted = replied_message(ctx, replied)
    return quoted if previews.MARK in quoted else ""


def request_about(ctx, mode: str, query: str | None, sent: list, post: str) -> str:
    '''What someone typed after !settle or !review. If that doesn't say what they want, it's about the image
    they sent, or the post they linked or replied to.'''

    only_links = all(isinstance(image, images.LinkedImage) for _, image in sent)
    if only_links and (post or own_previews(ctx)):
        return ask_utils.request_with_image(query, persona.only_a_post[mode])
    if sent:
        return ask_utils.request_with_image(query, persona.only_an_image[mode])
    return (query or "").strip()


def request_and_members(ctx, query: str, post: str) -> str:
    '''What the person typed after the command, the post they replied to, and who is in the server, for the prompt.'''

    members = ask_utils.member_list(ctx.guild.members, claude.member_list_max)
    return join_parts(ask_utils.tagged("request", with_previews(ctx, query)), post, ask_utils.tagged("members", members))


async def channels_here(ctx) -> str:
    '''The server's channels, for the prompt. Only the ones that everyone who can read the answer can see.'''

    try:
        # Someone she doesn't know about could be reading too, so every member has to be loaded first.
        if not ctx.guild.chunked:
            async with asyncio.timeout(claude.member_seconds):
                await ctx.guild.chunk()
        channels = ask_utils.shared_channels(ctx.channel, ctx.author, ctx.guild.members, ctx.guild.channels)
    except (TimeoutError, discord.ClientException) as error:
        log.warning("answering without the channel list: %s", type(error).__name__)
        return persona.channels_unknown

    if not channels:
        return persona.channels_unknown
    return join_parts(persona.channels, ask_utils.tagged("channels", ask_utils.channel_list(channels, claude.channel_list_max)))


async def time_and_place(ctx) -> str:
    '''What time it is, where the command was used, and the server's channels, for the prompt.'''

    now = persona.time.format(now=times.date_and_time(ctx.message.created_at), zone=times.ZONE_NAME)
    if ctx.guild is None:
        return join_parts(now, persona.in_dms)

    # A thread discord.py hasn't heard of yet has no name.
    channel = ask_utils.clean_name(getattr(ctx.channel, "name", None)) or "unknown"
    place = persona.in_server.format(channel=channel, server=ask_utils.clean_name(ctx.guild.name))
    return join_parts(now, place, await channels_here(ctx))


async def system_and_tools(ctx, request: Request, images_left: int, unopened: dict,
                           pictures_sent: bool) -> tuple[str, list[dict]]:
    '''The system prompt, and the tools Claude may use. Each part is only sent when it's needed, to save money.

    images_left is how many more images Claude may look at, and unopened holds the ones in the chat.
    pictures_sent is True when profile pictures were sent with the prompt.'''

    asker = persona.asker.format(name=ask_utils.name_of(ctx.author), username=ctx.author.name, id=ctx.author.id)
    system = [persona.personality, persona.length_requests, persona.reply_format, asker]
    tools = []

    if ctx.guild is not None:
        system.append(persona.lookup)
        tools.append(LOOKUP_TOOL)
    if previews.MARK in request.prompt:
        system.append(persona.link_previews)
    if request.sent or request.chat_images:
        system.append(persona.images)
    if unopened and images_left > 0:
        system.append(persona.view_image.format(count=images_left))
        tools.append(IMAGE_TOOL)
    if pictures_sent or images_left > 0:
        system.append(persona.profile_pictures)
    if images_left > 0:
        system.append(persona.view_profile_picture)
        tools.append(PICTURE_TOOL)

    system.append(await time_and_place(ctx))
    return join_parts(*system), tools


def people_here(ctx) -> list:
    '''Everyone whose profile picture Claude may see: the server's members, or the two people in a DM.'''

    return list(ctx.guild.members) if ctx.guild is not None else [ctx.author, ctx.me]


def image_asked_for(call, chat_images: dict):
    '''The image from the chat that Claude wants to open, or None if there's none with that number.'''

    number = call.input.get("number") if isinstance(call.input, dict) else None
    return chat_images.get(number) if isinstance(number, int) else None


def over_limit(call, limit: int) -> dict:
    '''Tells Claude that an image wasn't opened because of the limit, so she doesn't say it's broken.'''

    return {
        "type": "tool_result", "tool_use_id": call.id, "is_error": True,
        "content": persona.image_limit.format(limit=limit),
    }


async def say(ctx, content: str):
    '''Sends a message as a Discord reply to the command, pinging the person who used it, so it
    is clear whose question an answer goes with. If the command message was deleted, it is sent
    as a normal message instead. So is one in a channel where she isn't allowed to reply, with a ping in front.'''

    try:
        await ctx.send(
            content,
            reference=ctx.message.to_reference(fail_if_not_exists=False),
            allowed_mentions=REPLY_PING,
        )
    except discord.HTTPException as error:
        if error.code != CANT_REPLY:
            raise

        # The ping can make a full message too long, so it may take two.
        asker_ping = discord.AllowedMentions(everyone=False, users=[ctx.author], roles=False)
        for number, piece in enumerate(split_message(f"<@{ctx.author.id}> {content}")):
            await ctx.send(piece, allowed_mentions=asker_ping if number == 0 else NO_MENTIONS)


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
        '''Gives a use back when it failed before Claude was paid for it.'''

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
            quoted = ask_utils.tagged("message", f"{ask_utils.name_of(ctx.author)}: {shown}")
        elif ask_utils.has_words(question):
            # Words on their own are a question, like "!comment which channel is voice chat?".
            await self.answer_question(ctx, question, "comment")
            return
        else:
            await say(ctx, f"reply to a message with ``{command.prefix}comment``, or attach an image or a link, and i'll tell you what i think of it")
            return

        if await self.too_long(ctx, question or ""):
            return

        if not await self.ready(ctx, "comment"):
            return

        chat, chat_images = await self.context(ctx, original)
        said = ""
        if question and question.strip():
            # Without a reply, the previews are already in the message above.
            typed = with_previews(ctx, question) if original is not None else ask_utils.typed_words(question.strip(), ctx.message.mentions)
            said = f"{ask_utils.name_of(ctx.author)} also said: {typed}"

        prompt = join_parts(chat, persona.comment_instructions, quoted, said)
        await self.reply(ctx, Request("comment", prompt, question, sent, chat_images))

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

        try:
            history = [message async for message in ctx.channel.history(
                limit=claude.context_limit,
                around=replied,
                before=ctx.message.created_at,
            )]
        except READ_ERRORS as error:
            log.warning("answering without the chat, because it couldn't be read: %s", type(error).__name__)
            return "", {}

        transcript, chat_images = ask_utils.chat_transcript(
            history[::-1], None, claude.context_max_characters, claude.context_max_message_characters,
            me=ctx.me, replied=replied, now=ctx.message.created_at,
        )
        if transcript is None:
            return "", {}

        instructions = persona.context_instructions.format(asker=ask_utils.name_of(ctx.author))
        return join_parts(instructions, ask_utils.tagged("chat", transcript)), chat_images

    async def about(self, ctx, mode: str, query: str | None) -> tuple[str, list, str]:
        '''What a !settle or !review is about: the request, the images sent with it, and the post it replies to.'''

        replied = await self.replied_to(ctx)
        sent = images_sent(ctx.message, replied)
        post = replied_post(ctx, replied)
        return request_about(ctx, mode, query, sent, post), sent, post

    @commands.command()
    async def settle(self, ctx, *, query: str = None):
        if ctx.guild is None:
            await say(ctx, "i can only settle arguments in a server, not in dms.")
            return

        query, sent, post = await self.about(ctx, "settle", query)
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
                names = join([f"**{safe_name(member).lower()}**" for member in people])
                await say(ctx, f"i don't see {names} both talking here recently... nothing to settle")
            else:
                await say(ctx, "i don't see anyone going back and forth here recently... nothing to settle")
            return

        focus = persona.settle_focus.format(names=names_of(people)) if people else ""
        prompt = join_parts(persona.settle_instructions, focus, ask_utils.tagged("chat", transcript))
        await self.reply(ctx, Request("settle", prompt, query, chat_images=chat_images))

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
        prompt = join_parts(
            persona.settle_described_instructions.format(asker=ask_utils.name_of(ctx.author)),
            persona.settle_pinged.format(names=names_of(pinged)) if pinged else "",
            request_and_members(ctx, query, post),
            ask_utils.tagged("chat", transcript or persona.empty_chat),
        )
        await self.reply(ctx, Request("settle", prompt, query, sent, chat_images))

    @commands.command()
    async def review(self, ctx, *, query: str = None):
        if ctx.guild is None:
            await say(ctx, "i can only review chats in a server, not in dms.")
            return

        query, sent, post = await self.about(ctx, "review", query)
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

        parts = [persona.review_instructions]
        if kind_of("review", query) == "review_question":
            question_instructions = persona.review_question_instructions.format(asker=ask_utils.name_of(ctx.author))
            parts = [question_instructions, request_and_members(ctx, query, post)]

        prompt = join_parts(*parts, ask_utils.tagged("chat", transcript or persona.empty_chat))
        await self.reply(ctx, Request("review", prompt, query, sent, chat_images))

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
            await say(ctx, NO_HISTORY)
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
        # Any words are the question. Only pings and links leave it unsaid.
        if sent and not ask_utils.has_words(ask_utils.without_links(question)):
            question = f"{persona.only_an_image[mode]} {question}".strip()

        # Someone who only sent a file she can't see hears about that instead, from ready().
        if not question and not self.cant_see(ctx):
            await say(ctx, f"ask me something! like ``{command.prefix}{mode} why is the sky blue?``")
            return

        if await self.too_long(ctx, question) or not await self.ready(ctx, mode):
            return

        chat, chat_images = await self.context(ctx, replied)
        prompt = join_parts(chat, replied_message(ctx, replied), with_previews(ctx, question))
        await self.reply(ctx, Request(mode, prompt, question, sent, chat_images))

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

    async def download(self, image, request: Request) -> bytes:
        '''Downloads an image. Raises an ImageError if it can't, or if the request's images already took too long.'''

        clock = asyncio.get_running_loop().time
        started = clock()
        try:
            async with asyncio.timeout(min(claude.image_seconds, request.download_seconds)):
                if isinstance(image, images.LinkedImage):
                    # The address is signed, so it only works exactly as Discord wrote it. As plain text,
                    # aiohttp would tidy it first, and Discord would answer 401.
                    data = await self.bot.http.get_from_cdn(URL(image.url, encoded=True))
                else:
                    data = await image.read()
        except READ_ERRORS as error:
            log.warning("couldn't download an image: %s, status %s", type(error).__name__, getattr(error, "status", None))
            raise images.ImageError("i couldn't download that image... try again in a bit?") from error
        finally:
            request.download_seconds -= clock() - started

        if len(data) > claude.image_max_bytes:
            raise images.ImageError(images.TOO_BIG)
        return data

    async def image_block(self, image, request: Request) -> dict:
        '''Downloads an image and shrinks it, for the prompt. Raises an ImageError if it can't.'''

        if images.too_big(image):
            raise images.ImageError(images.TOO_BIG)

        # Images are opened one at a time, because that takes a lot of memory. Linked ones are also downloaded
        # one at a time, because their size in bytes isn't known before that.
        linked = isinstance(image, images.LinkedImage)
        data = None if linked else await self.download(image, request)
        async with self.image_lock:
            if linked:
                data = await self.download(image, request)
            data = await asyncio.to_thread(images.shrink, data)

        return {
            "type": "image",
            "source": {"type": "base64", "media_type": "image/png", "data": base64.b64encode(data).decode()},
        }

    async def sent_blocks(self, ctx, request: Request, limit: int) -> list[dict]:
        '''The images sent with a command, each with a line saying whose it is. The ones that are also in
        the chat keep their number from there.

        When none of them can be used, this raises an ImageError, unless they're all in a replied message
        that also has words, or in posts, which have words too. Then the question may be about those, so
        Claude is only told.'''

        numbers = {image.id: number for number, image in request.chat_images.items()}
        blocks = []
        opened = False
        problem = None

        for message, image in request.sent[:limit]:
            linked = isinstance(image, images.LinkedImage)
            name = f"[image {numbers[image.id]}]" if image.id in numbers else "image"
            label = f"{name} {'from a link ' if linked else ''}sent by {ask_utils.name_of(message.author)}"
            try:
                blocks += [{"type": "text", "text": f"{label}:"}, await self.image_block(image, request)]
                opened = True
            except images.ImageError as error:
                blocks.append({"type": "text", "text": f"{label}: {persona.image_unopened}"})
                words = ask_utils.words_of(message)
                only_image = previews.MARK not in words if linked else (message is ctx.message or not words)
                if only_image:
                    problem = error

        if problem is not None and not opened:
            raise problem

        left_out = len(request.sent) - limit
        if left_out > 0:
            blocks.append({"type": "text", "text": persona.images_left_out.format(count=left_out, limit=limit)})

        return blocks

    async def picture_blocks(self, people: list, request: Request) -> list[dict]:
        '''The profile pictures a command is about, each with a line saying whose it is. Only the first few are
        sent. The question has words too, so Claude is only told about the others.'''

        blocks = []
        for index, person in enumerate(people):
            label = f"{ask_utils.name_of(person)}'s profile picture:"
            if index >= claude.profile_pictures_sent:
                blocks.append({"type": "text", "text": f"{label} {persona.profile_picture_left_out}"})
                continue
            try:
                blocks += [{"type": "text", "text": label}, await self.image_block(images.ProfilePicture(person), request)]
            except images.ImageError:
                blocks.append({"type": "text", "text": f"{label} {persona.image_unopened}"})
        return blocks

    async def answer(self, ctx, request: Request):
        '''Claude's final response. Claude may look up members (in a server), open images from the chat, or look
        at profile pictures first if it needs to.'''

        limit = claude.max_images[kind_of(request.mode, request.text)]
        blocks = await self.sent_blocks(ctx, request, limit) if request.sent else []
        sent_ids = {image.id for _, image in request.sent[:limit]}
        unopened = {number: image for number, image in request.chat_images.items() if image.id not in sent_ids}
        images_left = limit - len(sent_ids)

        # These don't use up images_left. A plain !review has no words to ask for one with, and no images either.
        # In a DM, a ping can't be someone whose picture she may show.
        mentions = ctx.message.mentions if ctx.guild is not None else ()
        pictured = ask_utils.pictures_asked_for(request.text, mentions, ctx.author, ctx.me) if limit else []
        blocks += await self.picture_blocks(pictured, request)

        content = join_parts(request.prompt, length_for(request.mode, request.text))
        if blocks:
            content = [*blocks, {"type": "text", "text": content}]

        system, tools = await system_and_tools(ctx, request, images_left, unopened, pictures_sent=bool(pictured))
        options = {"tools": tools} if tools else {}
        messages = [{"role": "user", "content": content}]
        lookups = 0

        while True:
            if tools and lookups == claude.max_lookups:
                options["tool_choice"] = {"type": "none"}

            response = await self.client.beta.messages.create(
                model=claude.model,
                max_tokens=claude.max_tokens[request.mode],
                output_config={"effort": claude.effort},
                system=system,
                messages=messages,
                betas=[FALLBACK_BETA],
                fallbacks="default",
                **options,
            )
            request.paid = True
            # How much each request really costs, without anything people typed.
            usage = response.usage
            log.info("%s used %d input and %d output tokens", request.mode, usage.input_tokens, usage.output_tokens)

            # A tool call that came out malformed. The rest of the response can be cut off, so none of it
            # is used.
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
                    image = image_asked_for(call, unopened)
                    if image is not None and images_left <= 0:
                        results.append(over_limit(call, limit))
                        continue
                    if image is not None:
                        images_left -= 1  # Even if it can't be opened, because downloading it takes time too.
                    results.append(await self.open_image(call, image, request))
                elif call.name == PICTURE_TOOL["name"]:
                    name = call.input.get("name") if isinstance(call.input, dict) else None
                    person = ask_utils.one_member(people_here(ctx), name) if isinstance(name, str) else None
                    if images_left <= 0:
                        results.append(over_limit(call, limit))
                    elif person is not None:
                        images_left -= 1
                        results.append(await self.open_picture(call, person, request))
                    else:
                        results.append(self.no_picture(ctx, call, name))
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

    async def open_image(self, call, image, request: Request) -> dict:
        '''Answers Claude's request to see an image from the chat. image is None when it can't have the one it
        asked for.'''

        result = {"type": "tool_result", "tool_use_id": call.id}
        if image is None:
            return {**result, "content": "you can't open that image. answer without it", "is_error": True}

        try:
            return {**result, "content": [await self.image_block(image, request)]}
        except images.ImageError:
            return {**result, "content": "that image couldn't be opened. answer without it", "is_error": True}

    async def open_picture(self, call, person, request: Request) -> dict:
        '''Answers Claude's request to see someone's profile picture.'''

        result = {"type": "tool_result", "tool_use_id": call.id}
        label = f"{ask_utils.name_of(person)}'s profile picture:"
        try:
            return {**result, "content": [{"type": "text", "text": label}, await self.image_block(images.ProfilePicture(person), request)]}
        except images.ImageError:
            return {**result, "content": f"{label} {persona.image_unopened}", "is_error": True}

    def no_picture(self, ctx, call, name) -> dict:
        '''Tells Claude why it can't see a profile picture. When the name was the problem, it gets the people to
        pick from.'''

        result = {"type": "tool_result", "tool_use_id": call.id, "is_error": True}
        if not isinstance(name, str):
            return {**result, "content": "use view_profile_picture with a name"}

        people = ask_utils.look_up_members(people_here(ctx), name, claude.member_list_max)
        return {**result, "content": f"{persona.which_person} {people}"}

    async def reply(self, ctx, request: Request):
        '''Asks Claude and sends the answer, split into as many messages as it needs.'''

        mode = request.mode
        try:
            async with ctx.typing():
                response = await self.answer(ctx, request)
        except images.ImageError as error:
            self.refund(ctx, mode)
            await say(ctx, str(error))
            return
        except Exception as error:
            # A use that was paid for always counts, or someone could go past their limit with ones that fail.
            if not request.paid:
                self.refund(ctx, mode)
            log.exception("%s failed", mode)
            await say(ctx, error_message(error))
            return

        if response.stop_reason == "refusal":
            # What was asked is left out, so the logs never hold people's messages.
            log.warning(
                "%s refused, category: %s, request id: %s", mode,
                getattr(getattr(response, "stop_details", None), "category", None),
                getattr(response, "_request_id", None),
            )
            await say(ctx, "i'd rather not answer that one, sorry")
            return

        text = answer_text(response)
        if text is None:
            log.warning("%s got no answer to post, stop reason: %s", mode, response.stop_reason)
            await say(ctx, SOMETHING_WRONG)
            return

        if response.stop_reason == "max_tokens":
            text += "..."

        # Only the first piece replies (and pings), so a long answer pings once.
        for number, piece in enumerate(split_message(ask_utils.for_discord(text, ctx.message.created_at))):
            if number == 0:
                await say(ctx, piece)
            else:
                await ctx.send(piece, allowed_mentions=NO_MENTIONS)
