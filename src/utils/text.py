'''Small text helpers.'''

import re

DISCORD_MESSAGE_LIMIT = 2000

# A person pinged in a message's raw text, like <@123> (or the older <@!123>).
PING = re.compile(r"<@!?(\d+)>")


def shorten(text: str, limit: int = 100) -> str:
    '''Cuts long text short with "...". For repeating what someone typed, so the reply always fits in one message.'''

    return text if len(text) <= limit else text[:limit].rstrip() + "..."


def plural(value: int, value_name: str) -> str:
    '''Useful for writing unit names with appropiate plurality.'''

    return f"{value} {value_name}{'s' if value != 1 else ''}"


def duration(total_seconds: float) -> str:
    '''Formats a length of time, like "1 hour and 5 minutes" or "2 days, 3 hours, and 1 second".'''

    total = max(0, int(total_seconds))
    days, rem_hours = total // 86400, total % 86400
    hours, rem_min = rem_hours // 3600, rem_hours % 3600
    minutes, rem_sec = rem_min // 60, rem_min % 60
    duration_parts = []

    if days > 0:
        duration_parts.append(plural(days, 'day'))
    if hours > 0:
        duration_parts.append(plural(hours, 'hour'))
    if minutes > 0:
        duration_parts.append(plural(minutes, 'minute'))
    if rem_sec > 0 or not duration_parts:
        duration_parts.append(plural(rem_sec, 'second'))

    return join(duration_parts)


def join(names: list[str]) -> str:
    '''Joins names the way Showdown does: "A", "A and B", or "A, B, and C".'''

    if len(names) <= 2: return " and ".join(names)
    return f"{', '.join(names[:-1])}, and {names[-1]}"


def split_message(text: str, limit: int = DISCORD_MESSAGE_LIMIT) -> list[str]:
    '''Splits text into pieces that fit in Discord messages, at paragraph, line, or word breaks when it can.
    A code block that gets split is closed at the end of one piece and opened again in the next.'''

    pieces = []
    text = text.strip()
    closing = "\n```"

    while len(text) > limit:
        room = limit - len(closing) if "```" in text else limit
        window = text[:room]

        for separator in ("\n\n", "\n", " "):
            cut = window.rfind(separator)
            if cut >= room // 2:
                break
        else:
            cut = room

        piece, text = text[:cut].rstrip(), text[cut:]

        if piece.count("```") % 2 == 0:
            text = text.lstrip()
        else:
            # Only the line break is dropped, because spaces at the start of a line of code matter.
            text = text.lstrip("\n")
            language = re.match(r"\w{0,20}(?=\n)|", piece.rpartition("```")[2]).group()
            piece += closing
            text = text[3:].lstrip() if text.startswith("```") else f"```{language}\n{text}"

        pieces.append(piece)

    if text:
        pieces.append(text)

    return pieces
