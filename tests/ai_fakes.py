'''Stand-ins for Discord and the Claude API that the tests of the AI commands share.'''

import asyncio
import base64
import datetime
import io
from types import SimpleNamespace

import discord
from PIL import Image
from yarl import URL

from src.bot.cogs.ask import REPLY_PING, Ask
from src.constants.api import claude
from src.utils.ask import chat_transcript
from .fakes import X_LINK, FakeAttachment, FakeCtx, FakeTyping, avatar, png

ALL_COMMANDS = ["ask", "explain", "comment", "settle", "review"]

# When every command is used: 7:00 am in New York.
NOW = datetime.datetime(2026, 1, 1, 12, tzinfo=datetime.UTC)


class Clock:
    '''A clock and a calendar for UsageLimits that only move when a test says so.'''

    def __init__(self):
        self.now = 0.0
        self.day = datetime.date(2026, 1, 1)

    def __call__(self):
        return self.now


# People and messages

def person(user_id, name, bot=False, color="red"):
    return SimpleNamespace(
        id=user_id, display_name=name, name=name.lower(), bot=bot, roles=[], guild=SimpleNamespace(owner_id=None),
        display_avatar=avatar(png((20, 10), color)),
    )


ASH, GARY, OTHER = person(1, "Ash"), person(2, "Gary", color="blue"), person(3, "Brock")
BOT, MARNIE = person(50, "Rotom", bot=True), person(99, "Marnie", bot=True)


def message(author, content, message_id=None, minutes_ago=1, reference=None, attachments=(), embeds=()):
    return SimpleNamespace(
        id=message_id, author=author, content=content, reference=reference, attachments=list(attachments),
        embeds=list(embeds), created_at=NOW - datetime.timedelta(minutes=minutes_ago),
    )


def replying(author, content, original=None, message_id=None):
    '''A message in the chat that replies to another one.'''

    return message(author, content, reference=SimpleNamespace(resolved=original, message_id=message_id))


def reply_to(original):
    '''The reference of a command that replies to this message.'''

    return SimpleNamespace(resolved=original, message_id=original.id)


def picture(color="red") -> bytes:
    return png((20, 10), color)


def image_chat() -> list:
    return [
        message(GARY, "look", 1, attachments=[FakeAttachment(1, picture("red"))]),
        message(OTHER, "", 2, attachments=[FakeAttachment(2, picture("blue")), FakeAttachment(3, content_type="video/mp4")]),
    ]


# What Claude reads for a message with x_post() as its link's preview.
POST_WORDS = f"{X_LINK} [link preview: Ash (@ash): i caught a snom **💬 520 🔁 204**]"


# Discord

FORBIDDEN = discord.Forbidden(SimpleNamespace(status=403, reason="Forbidden"), "no")
UNAVAILABLE = discord.DiscordServerError(SimpleNamespace(status=503, reason="Unavailable"), "no")


def unreadable(error):
    '''A channel history that fails with this error.'''

    async def history(**options):
        raise error
        yield

    return history


class FakeGuildChannel:
    '''A channel in the server's list. Everyone can see it, or only the people in seen_by.'''

    def __init__(self, name, kind="text", position=0, seen_by=None):
        self.name = name
        self.type = kind
        self.position = position
        self.seen_by = seen_by
        self.overwrites = list(seen_by or ())

    def permissions_for(self, member):
        return SimpleNamespace(view_channel=self.seen_by is None or member.id in {person.id for person in self.seen_by})


class FakeChannel(FakeGuildChannel):
    def __init__(self, history=(), stored=()):
        super().__init__("general")
        self.recent = list(history)
        self.stored = {item.id: item for item in stored}

    async def fetch_message(self, message_id):
        if message_id not in self.stored:
            raise discord.NotFound(SimpleNamespace(status=404, reason="Not Found"), "Unknown Message")
        return self.stored[message_id]

    async def history(self, limit=None, before=None, around=None):
        '''Newest first, like Discord. Times are only checked when they're given as times.'''

        end = len(self.recent)
        if around is not None:
            end = [item.id for item in self.recent].index(around.id) + limit // 2 + 1

        for item in reversed(self.recent[max(0, end - limit):end]):
            if isinstance(before, datetime.datetime) and item.created_at >= before:
                continue
            yield item


class FakeAskCtx(FakeCtx):
    '''The context of an AI command, used by Ash in a server with Gary and Brock.'''

    def __init__(self, author=ASH, mentions=(), history=(), reference=None, stored=(), attachments=(), content="", embeds=()):
        channel = FakeChannel(history, stored)
        guild = SimpleNamespace(members=[ASH, GARY, OTHER], name="Snom Fans", chunked=True, channels=[channel])
        super().__init__(guild, author)
        self.me = MARNIE
        self.channel = channel
        self.message = SimpleNamespace(
            mentions=list(mentions), reference=reference, created_at=NOW, to_reference=self.to_reference,
            author=author, attachments=list(attachments), id=1000, content=content, embeds=list(embeds),
            flags=discord.MessageFlags(),
        )

    @property
    def options(self) -> list:
        return [options for _, options in self.calls]

    @staticmethod
    def to_reference(fail_if_not_exists=True):
        return SimpleNamespace(command_message=True, fail_if_not_exists=fail_if_not_exists)

    def typing(self):
        return FakeTyping()


def is_reply(options) -> bool:
    '''True when a message was sent as a reply to the command that pings only its author.'''

    reference = options.get("reference")
    return (
        reference is not None
        and reference.command_message
        and reference.fail_if_not_exists is False
        and options.get("allowed_mentions") is REPLY_PING
    )


class FakeBot:
    '''Hands out Discord's copy of a linked photo, and the preview Discord adds to a message a moment later.'''

    def __init__(self, photo=None, preview=None):
        self.http = self
        self.photo = photo
        self.preview = preview
        self.downloads = []
        self.waits = 0

    async def get_from_cdn(self, url) -> bytes:
        # The address that would really be requested. aiohttp rewrites one that's given as text.
        self.downloads.append(str(URL(url)))
        if isinstance(self.photo, Exception):
            raise self.photo
        return self.photo

    async def wait_for(self, event, check, timeout):
        self.waits += 1
        assert (event, timeout) == ("message_edit", claude.link_seconds)
        for edited in self.preview or ():
            if check(None, edited):
                return None, edited
        raise TimeoutError


# The Claude API

USAGE = SimpleNamespace(input_tokens=1200, output_tokens=80)


def response(text, stop_reason="end_turn"):
    return SimpleNamespace(
        usage=USAGE,
        stop_reason=stop_reason,
        content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=text)],
    )


def lookup_call(name, call_id="call_1", tool="look_up_members"):
    '''A response where Claude looks someone up.'''

    return SimpleNamespace(
        usage=USAGE,
        stop_reason="tool_use",
        content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="tool_use", id=call_id, name=tool, input={"name": name}),
        ],
    )


def view_call(number, call_id="call_1"):
    '''A response where Claude opens an image from the chat.'''

    call = lookup_call("", call_id, "view_image")
    call.content[1].input = {"number": number}
    return call


class FakeMessages:
    '''The API's messages. reply is the response to give, an error to raise, or a list of responses to give in
    order. calls holds what was sent each time.'''

    def __init__(self, reply):
        self.reply = reply
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        if isinstance(self.reply, list):
            return self.reply[min(len(self.calls), len(self.reply)) - 1]
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


def picture_call(name, call_id="call_1"):
    '''A response where Claude looks at someone's profile picture.'''

    return lookup_call(name, call_id, "view_profile_picture")


def make_cog(reply):
    messages = FakeMessages(reply)
    return Ask(bot=None, client=SimpleNamespace(beta=SimpleNamespace(messages=messages))), messages


def make_link_cog(reply, photo=None):
    cog, messages = make_cog(reply)
    cog.bot = FakeBot(picture() if photo is None else photo)
    return cog, messages


# Using a command, and what was sent to Claude

def run(cog, ctx, name, text=None):
    option = "question" if name in ("ask", "explain", "comment") else "query"
    asyncio.run(getattr(cog, name).callback(cog, ctx, **{option: text}))


def prompt_of(messages) -> str:
    return messages.calls[0]["messages"][0]["content"]


def ask_with(command_name="ask", question="what about 32 bit?", **options):
    '''Runs a command and returns its prompt.'''

    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx(**options)
    run(cog, ctx, command_name, question)
    assert ctx.sent == ["ok"]
    return prompt_of(messages)


def chat_text(messages, prefix, *limits, **options) -> str | None:
    '''Only the words of a transcript, for tests that aren't about its images.'''

    return chat_transcript(messages, prefix, *limits, **options)[0]


def tool_names(call) -> list:
    return [tool["name"] for tool in call.get("tools", ())]


def color_of(block) -> str:
    '''The color of an image sent to Claude.'''

    assert block["type"] == "image" and block["source"]["media_type"] == "image/png"
    colors = {(255, 0, 0): "red", (0, 0, 255): "blue"}
    return colors[Image.open(io.BytesIO(base64.b64decode(block["source"]["data"]))).getpixel((0, 0))]
