'''Turns the previews Discord adds to links, like an X post's author and text, into words for Claude.'''

from .text import shorten
import re

# What each preview in a prompt starts with.
MARK = "[link preview"

# A link Discord makes a preview for. It makes none for a link inside <>.
SHOWN_LINK = re.compile(r"(?<!<)https?://\S+")

# Words with a link behind them, like [💬](https://x.com/intent/tweet?in_reply_to=1). The sites that make X
# posts show up properly put one behind each like and repost count, which costs more than the post itself.
HIDDEN_LINK = re.compile(r"\[([^\[\]]*)\]\(<?https?://(?:[^\s()]|\([^\s()]*\))*\)")

# Characters with no width, which some sites use to add empty space.
INVISIBLE = re.compile("[\u200b\u2060\ufe00\ufeff]")

# Prompts mark what's only for reading with tags like <chat>, and previews and images with [], so a page
# can't be allowed to write either.
NO_TAGS = str.maketrans("<>[]", "‹›()")


def link_embeds(message) -> list:
    '''The embeds Discord made for the links in a message. Marnie's own embeds don't come from a link.'''

    if "://" not in (getattr(message, "content", None) or ""):
        return []
    return list(getattr(message, "embeds", ()))


def plain(text: str | None) -> str:
    '''Text on one line, so a page can't fake a line of the chat, without tags or the links behind its words.'''

    return " ".join(INVISIBLE.sub("", HIDDEN_LINK.sub(r"\1", text or "")).translate(NO_TAGS).split())


def preview_text(embed, max_characters: int) -> str:
    '''What one preview says, like "[link preview: Ash (@ash): i caught a snom]". Empty when it has no words.'''

    parts = dict.fromkeys(filter(None, map(plain, (embed.author.name, embed.title, embed.description))))
    text = shorten(": ".join(parts), max_characters)

    # A GIF counts as a video too, but the name in its link already says what it shows.
    video = " of a video you can't watch" if embed.video and embed.type != "gifv" else ""
    if not text:
        return f"{MARK}{video}]" if video else ""
    return f"{MARK}{video}: {text}]"


def link_previews(message, max_characters: int) -> str:
    '''The previews of every link in a message, each cut to max_characters. None of them when that's 0.'''

    if not max_characters:
        return ""
    return " ".join(filter(None, (preview_text(embed, max_characters) for embed in link_embeds(message))))
