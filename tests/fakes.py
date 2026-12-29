'''Stand-ins for Discord that the tests share.'''

import datetime
from io import BytesIO
from types import SimpleNamespace

import discord
from PIL import Image


class FakeTyping:
    '''What ctx.typing() returns.'''

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


class FakeCtx:
    '''A command's context. sent holds the text of each message, and calls holds (text, options) pairs.'''

    def __init__(self, guild=None, author=None, embed_links: bool = True, reply=None, attach_files: bool = True):
        self.guild = guild
        self.author = author
        self.command = None
        self.me = SimpleNamespace()
        self.channel = SimpleNamespace(permissions_for=lambda member: SimpleNamespace(embed_links=embed_links, attach_files=attach_files))
        self.calls = []
        self.reply = reply

    @property
    def sent(self) -> list:
        return [content for content, _ in self.calls]

    async def send(self, content=None, **kwargs):
        self.calls.append((content, kwargs))
        return self.reply


def freeze_time(monkeypatch, module, now: datetime.datetime):
    '''Makes datetime.datetime.now() always return the same time in a module that uses `import datetime`.'''

    class FrozenDatetime(datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            return now

    monkeypatch.setattr(module.datetime, "datetime", FrozenDatetime)


def png(size=(50, 100), color=(0, 255, 0, 255)) -> bytes:
    '''A picture of a single color.'''

    output = BytesIO()
    Image.new("RGBA", size, color).save(output, format="PNG")
    return output.getvalue()


class FakeAttachment:
    '''A file attached to a message. data is what downloading it gives, or the error it raises.'''

    def __init__(self, attachment_id: int, data=b"", content_type: str | None = "image/png", size: int = 0):
        self.id = attachment_id
        self.data = data
        self.content_type = content_type
        self.size = size
        self.width = self.height = None
        self.reads = 0

    async def read(self) -> bytes:
        self.reads += 1
        if isinstance(self.data, Exception):
            raise self.data
        return self.data


X_LINK = "https://fixupx.com/snom/status/1"

# Discord's copy of https://pbs.twimg.com/media/snom.jpg?name=orig, written the way Discord writes it.
PHOTO = "https://images-ext-1.discordapp.net/external/abc/%3Fname%3Dorig/https/pbs.twimg.com/media/snom.jpg"


def x_post(description="i caught a snom", photo: str | None = PHOTO, **fields) -> discord.Embed:
    '''The preview Discord adds to a link to an X post, with links behind its counts like the real ones.'''

    data = {
        "type": "rich", "url": X_LINK, "author": {"name": "Ash (@ash)"},
        "description": f"{description}\n\n**[💬](https://x.com/intent/tweet?in_reply_to=1) 520\u2002[🔁](https://x.com/intent/retweet?tweet_id=1) 204**",
    }
    if photo:
        data["image"] = {
            "url": "https://pbs.twimg.com/media/snom.jpg?name=orig", "proxy_url": photo, "width": 1200, "height": 800,
            "content_type": "image/jpeg", "flags": 0,
        }
    return discord.Embed.from_dict({**data, **fields})


def avatar(data=b"", animated: bool = False) -> discord.Asset:
    '''A real profile picture asset. data is what downloading it gives, or the error it raises. Its state keeps
    the addresses that were downloaded.'''

    downloads = []

    async def get_from_cdn(url) -> bytes:
        downloads.append(url)
        if isinstance(data, Exception):
            raise data
        return data

    state = SimpleNamespace(http=SimpleNamespace(get_from_cdn=get_from_cdn), downloads=downloads)
    return discord.Asset._from_avatar(state, 1, "a_snom" if animated else "snom")


class FakeResponse:
    def __init__(self, data: dict):
        self.data = data

    def json(self) -> dict:
        return self.data
