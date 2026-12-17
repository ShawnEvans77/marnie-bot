'''Helpers for Marnie's AI commands that don't need Discord or the API.'''

import datetime, re, time

DISCORD_MESSAGE_LIMIT = 2000

CODE_SPAN = re.compile(r"(```.*?```|`[^`\n]*`)", re.DOTALL)


class UsageLimits:
    '''Tracks a cooldown per person, a daily limit per person, and a daily limit for everyone together.

    Days reset at midnight UTC. Pass clock and today to control time in tests.'''

    def __init__(self, cooldown_seconds: float, daily_per_user: int, daily_total: int,
                 clock=time.monotonic, today=lambda: datetime.datetime.now(datetime.UTC).date()):
        self.cooldown_seconds = cooldown_seconds
        self.daily_per_user = daily_per_user
        self.daily_total = daily_total
        self.clock = clock
        self.today = today
        self.last_used = {}
        self.day = None
        self.user_counts = {}
        self.total_count = 0

    def reset_if_new_day(self):
        if self.day != self.today():
            self.day = self.today()
            self.user_counts = {}
            self.total_count = 0

    def check(self, user_id: int) -> str | None:
        '''Returns why a person can't ask right now, or None if they can.'''

        self.reset_if_new_day()

        if self.total_count >= self.daily_total:
            return "total"

        if self.user_counts.get(user_id, 0) >= self.daily_per_user:
            return "user"

        last = self.last_used.get(user_id)
        if last is not None and self.clock() - last < self.cooldown_seconds:
            return "cooldown"

        return None

    def seconds_left(self, user_id: int) -> int:
        '''How many whole seconds are left on someone's cooldown.'''

        last = self.last_used.get(user_id)
        if last is None:
            return 0
        return max(1, int(self.cooldown_seconds - (self.clock() - last) + 0.999))

    def use(self, user_id: int):
        '''Counts one question.'''

        self.reset_if_new_day()
        self.last_used[user_id] = self.clock()
        self.user_counts[user_id] = self.user_counts.get(user_id, 0) + 1
        self.total_count += 1

    def refund(self, user_id: int):
        '''Takes back one question that failed before it could be answered.'''

        if self.user_counts.get(user_id, 0) > 0:
            self.user_counts[user_id] -= 1
            self.total_count = max(0, self.total_count - 1)
        self.last_used.pop(user_id, None)


def lowercase_outside_code(text: str) -> str:
    '''Lowercases text, but leaves `inline code` and ```code blocks``` alone.'''

    parts = CODE_SPAN.split(text)
    return "".join(part if index % 2 else part.lower() for index, part in enumerate(parts))


def split_message(text: str, limit: int = DISCORD_MESSAGE_LIMIT) -> list[str]:
    '''Splits text into pieces that fit in Discord messages, at paragraph, line, or word breaks when it can.'''

    pieces = []
    text = text.strip()

    while len(text) > limit:
        window = text[:limit]

        for separator in ("\n\n", "\n", " "):
            cut = window.rfind(separator)
            if cut >= limit // 2:
                break
        else:
            cut = limit

        pieces.append(text[:cut].rstrip())
        text = text[cut:].lstrip()

    if text:
        pieces.append(text)

    return pieces


def chat_transcript(messages, prefix: str, max_characters: int, max_message_characters: int, people=None, min_people: int = 1) -> str | None:
    '''Builds the chat log !settle and !review send, oldest first, newest kept when it's too long.

    messages are discord.py messages, oldest first. Bots, commands, and empty messages are skipped.
    With people (a list of members), only their messages are kept, and each of them must have said something.
    Without people, everyone's messages are kept, and at least min_people people must have talked.
    Returns None when there's nothing to send.'''

    allowed = None if people is None else {member.id for member in people}
    lines = []
    authors = set()

    for message in messages:
        author = message.author
        if getattr(author, "bot", False):
            continue
        if allowed is not None and author.id not in allowed:
            continue

        content = (message.content or "").strip()
        if not content or content.startswith(prefix):
            continue

        if len(content) > max_message_characters:
            content = content[:max_message_characters] + "..."

        lines.append(f"{name_of(author)}: {content}")
        authors.add(author.id)

    if len(authors) < min_people or (allowed is not None and authors != allowed):
        return None

    kept = []
    used = 0
    for line in reversed(lines):
        if used + len(line) + 1 > max_characters:
            break
        kept.append(line)
        used += len(line) + 1

    return "\n".join(reversed(kept)) or None


def wait_text(seconds: int) -> str:
    '''How long to wait, in words: "45 seconds", "1 minute", "9 minutes and 30 seconds".'''

    minutes, seconds = divmod(max(1, seconds), 60)
    parts = []
    if minutes:
        parts.append(f"{minutes} minute{'s' if minutes != 1 else ''}")
    if seconds:
        parts.append(f"{seconds} second{'s' if seconds != 1 else ''}")
    return " and ".join(parts)


def name_of(member) -> str:
    return (getattr(member, "display_name", None) or member.name).lower()
