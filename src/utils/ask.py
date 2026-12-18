'''Helpers for Marnie's AI commands that don't need Discord or the API.'''

import datetime, math, re, time

DISCORD_MESSAGE_LIMIT = 2000

CODE_SPAN = re.compile(r"(```.*?```|`[^`\n]*`)", re.DOTALL)


class UsageLimits:
    '''Tracks a cooldown per person, a daily limit per person, and a daily limit for everyone together.

    A command can also have a smaller daily limit per person inside the shared one, given in
    command_limits, like {"explain": 5}. Days reset at midnight UTC. Pass clock and today to control time in tests.'''

    def __init__(self, cooldown_seconds: float, daily_per_user: int, daily_total: int,
                 command_limits: dict[str, int] | None = None, clock=time.monotonic,
                 today=lambda: datetime.datetime.now(datetime.UTC).date()):
        self.cooldown_seconds = cooldown_seconds
        self.daily_per_user = daily_per_user
        self.daily_total = daily_total
        self.command_limits = command_limits or {}
        self.clock = clock
        self.today = today
        self.last_used = {}
        self.day = None
        self.user_counts = {}
        self.command_counts = {}
        self.total_count = 0

    def reset_if_new_day(self):
        if self.day != self.today():
            self.day = self.today()
            self.user_counts = {}
            self.command_counts = {}
            self.total_count = 0

    def check(self, user_id: int, command: str | None = None) -> str | None:
        '''Returns why a person can't ask right now, or None if they can.'''

        self.reset_if_new_day()

        if self.total_count >= self.daily_total:
            return "total"

        if self.user_counts.get(user_id, 0) >= self.daily_per_user:
            return "user"

        if command in self.command_limits and self.command_counts.get((user_id, command), 0) >= self.command_limits[command]:
            return "command"

        last = self.last_used.get(user_id)
        if last is not None and self.clock() - last < self.cooldown_seconds:
            return "cooldown"

        return None

    def seconds_left(self, user_id: int, cooldown_seconds: float | None = None) -> int:
        '''How many whole seconds are left on someone's cooldown, or 0 when it's over.

        Pass cooldown_seconds to measure a different cooldown from the same last use.'''

        if cooldown_seconds is None:
            cooldown_seconds = self.cooldown_seconds

        last = self.last_used.get(user_id)
        if last is None:
            return 0
        return max(0, math.ceil(cooldown_seconds - (self.clock() - last)))

    def use(self, user_id: int, command: str | None = None):
        '''Counts one question.'''

        self.reset_if_new_day()
        self.last_used[user_id] = self.clock()
        self.user_counts[user_id] = self.user_counts.get(user_id, 0) + 1
        self.command_counts[user_id, command] = self.command_counts.get((user_id, command), 0) + 1
        self.total_count += 1

    def refund(self, user_id: int, command: str | None = None):
        '''Takes back one question that failed before it could be answered.'''

        if self.user_counts.get(user_id, 0) > 0:
            self.user_counts[user_id] -= 1
            self.total_count = max(0, self.total_count - 1)
        if self.command_counts.get((user_id, command), 0) > 0:
            self.command_counts[user_id, command] -= 1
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


def reply_context(message, by_id: dict, max_characters: int) -> str:
    '''Who a message replies to and what they said, like ` (replying to ash: "hi")`. Empty when it isn't a reply.

    by_id holds the other messages in the chat, for when Discord didn't send the original along.
    A deleted original has no author, so it is left out.'''

    reference = getattr(message, "reference", None)
    if reference is None:
        return ""

    original = reference.resolved
    if original is None:
        original = by_id.get(reference.message_id)
    if getattr(original, "author", None) is None:
        return ""

    quote = " ".join(pings_to_names(original.content or "", getattr(original, "mentions", ())).split())
    if len(quote) > max_characters:
        quote = quote[:max_characters] + "..."

    said = f': "{quote}"' if quote else ""
    return f" (replying to {name_of(original.author)}{said})"


def chat_transcript(messages, prefix: str, max_characters: int, max_message_characters: int, people=None, min_people: int = 1,
                    max_quote_characters: int = 80) -> str | None:
    '''Builds the chat log !settle and !review send, oldest first, newest kept when it's too long.

    messages are discord.py messages, oldest first. Bots, commands, and empty messages are skipped.
    With people (a list of members), only their messages are kept, and each of them must have said something.
    Without people, everyone's messages are kept, and at least min_people people must have talked.
    A Discord reply also shows who it answers and the start of that message.
    Returns None when there's nothing to send.'''

    allowed = None if people is None else {member.id for member in people}
    by_id = {getattr(message, "id", None): message for message in messages}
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

        content = pings_to_names(content, getattr(message, "mentions", ()))

        if len(content) > max_message_characters:
            content = content[:max_message_characters] + "..."

        lines.append(f"{name_of(author)}{reply_context(message, by_id, max_quote_characters)}: {content}")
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


# A person pinged in a message's raw text, like <@123> (or the older <@!123>).
PING = re.compile(r"<@!?(\d+)>")

# Words that only join two pings, like "@ash vs @gary".
JOINERS = {"and", "v", "vs", "versus", "or", "with"}


def pinged_people(text: str | None, mentions, skip_id: int) -> list:
    '''The people pinged in a command's text, in the order they were typed, each once.

    Goes by the text because Discord's own list is unordered, and also holds the author
    of the message a command replies to. skip_id is Marnie's own id.'''

    by_id = {member.id: member for member in mentions}
    ids = dict.fromkeys(int(user_id) for user_id in PING.findall(text or ""))
    return [by_id[user_id] for user_id in ids if user_id in by_id and user_id != skip_id]


def has_words(text: str | None) -> bool:
    '''True when a command's text says something besides pings and the words joining them.'''

    words = re.findall(r"\w+", PING.sub(" ", text or "").lower())
    return any(word not in JOINERS for word in words)


NUMBER_WORDS = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")

SENTENCE_COUNT = re.compile(rf"\b(\d{{1,3}}|{'|'.join(NUMBER_WORDS)})[ -]sentences?\b", re.IGNORECASE)


def sentences_asked_for(text: str | None) -> int | None:
    '''The number of sentences someone asked for, like 3 for "answer in three sentences". None if they didn't.'''

    found = SENTENCE_COUNT.findall(text or "")
    if not found:
        return None

    number = found[-1].lower()
    return int(number) if number.isdigit() else NUMBER_WORDS.index(number) + 1


# Words that only ask for a short answer, like "be succinct and answer in 3 sentences please".
LENGTH_WORDS = {
    "a", "and", "answer", "be", "brief", "briefly", "concise", "exactly", "in", "it", "just", "keep", "make", "max",
    "only", "please", "pls", "quick", "quickly", "review", "settle", "short", "succinct", "succint", "this", "with",
}


def only_asks_for_length(text: str | None) -> bool:
    '''True when a command's text says how long the answer should be and nothing else.'''

    words = re.findall(r"\w+", SENTENCE_COUNT.sub(" ", text or "").lower())
    return bool((text or "").strip()) and all(word in LENGTH_WORDS for word in words)


def pings_to_names(text: str, mentions) -> str:
    '''Swaps each ping for the person's name, so Claude doesn't see a bare id.'''

    by_id = {member.id: member for member in mentions}

    def name(match) -> str:
        member = by_id.get(int(match.group(1)))
        return f"@{name_of(member)}" if member else "@someone"

    return PING.sub(name, text)


def member_details(member) -> str:
    '''Everything the member lookup tells Claude about one person, on one line.'''

    details = [f"shown as: {member.display_name}", f"username: {member.name}"]
    if getattr(member, "global_name", None):
        details.append(f"account display name: {member.global_name}")
    if getattr(member, "nick", None):
        details.append(f"server nickname: {member.nick}")
    details.append(f"id: {member.id}")
    if getattr(member, "joined_at", None):
        details.append(f"joined server: {member.joined_at:%Y-%m-%d}")
    if getattr(member, "created_at", None):
        details.append(f"account made: {member.created_at:%Y-%m-%d}")
    if getattr(member, "bot", False):
        details.append("is a bot")
    return ", ".join(details)


def look_up_members(members, name: str, max_members: int) -> str:
    '''Answers Claude's member lookup: the people whose names or id match, else everyone.

    Everyone is sent when nothing matches, because a typo or an odd nickname is easier
    for Claude to spot in the whole list.'''

    members = list(members)
    wanted = name.strip().lstrip("@").casefold()

    def matches(member) -> bool:
        fields = (member.name, member.display_name, getattr(member, "global_name", None))
        return wanted == str(member.id) or any(wanted in field.casefold() for field in fields if field)

    found = [member for member in members if matches(member)] if wanted else []
    heading = "matching members:"
    if not found:
        found = members
        heading = f"nobody's name contains \"{name}\". the server's members:" if wanted else "the server's members:"

    return "\n".join([heading, *(member_details(member) for member in found[:max_members])])


def member_list(members, max_members: int) -> str:
    '''The server's people, one per line, with any other names they go by. Bots are left out.'''

    lines = []
    for member in members:
        if getattr(member, "bot", False):
            continue

        shown = name_of(member)
        others = []
        for other in (getattr(member, "global_name", None), member.name):
            if other and other.lower() != shown and other.lower() not in others:
                others.append(other.lower())

        lines.append(f"{shown} (also called {', '.join(others)})" if others else shown)

    return "\n".join(lines[:max_members])


def name_of(member) -> str:
    return (getattr(member, "display_name", None) or member.name).lower()
