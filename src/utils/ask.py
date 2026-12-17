'''Helpers for !ask, !explain, and !settle that don't need Discord or the API.'''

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


def settle_transcript(messages, first, second, prefix: str, max_characters: int, max_message_characters: int) -> str | None:
    '''Builds the chat log !settle sends: only the two people's messages, oldest first, newest kept when it's too long.

    messages are discord.py messages, oldest first. first and second are the two members.
    Commands are skipped. Returns None unless both people said something.'''

    names = {first.id: name_of(first), second.id: name_of(second)}
    lines = []

    for message in messages:
        if message.author.id not in names:
            continue

        content = (message.content or "").strip()
        if not content or content.startswith(prefix):
            continue

        if len(content) > max_message_characters:
            content = content[:max_message_characters] + "..."

        lines.append((message.author.id, f"{names[message.author.id]}: {content}"))

    if {author for author, _ in lines} != set(names):
        return None

    kept = []
    used = 0
    for _, line in reversed(lines):
        if used + len(line) + 1 > max_characters:
            break
        kept.append(line)
        used += len(line) + 1

    return "\n".join(reversed(kept))


def name_of(member) -> str:
    return (getattr(member, "display_name", None) or member.name).lower()
