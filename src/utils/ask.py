'''Helpers for Marnie's AI commands that don't need Discord or the API.'''

from ..constants.api import claude
from .images import images_in
from .previews import NO_TAGS, link_previews
from .text import shorten
from .times import day, sent_at, times_to_timestamps, timestamps_to_words
import datetime, math, re, time

DISCORD_MESSAGE_LIMIT = 2000

# Code and links, which can stop working if they're changed.
CODE_OR_LINK = re.compile(r"(```.*?```|`[^`\n]*`|https?://\S+)", re.DOTALL)


class UsageLimits:
    '''Tracks a cooldown per person, a daily limit per person, and a daily limit for everyone together.

    A command can also have a smaller daily limit per person inside the shared one, given in
    command_limits, like {"explain": 5}. Commands in no_cooldown don't start the cooldown. Days reset at midnight UTC. Pass clock and today to control time in tests.'''

    def __init__(self, cooldown_seconds: float, daily_per_user: int, daily_total: int,
                 command_limits: dict[str, int] | None = None, no_cooldown=(), clock=time.monotonic,
                 today=lambda: datetime.datetime.now(datetime.UTC).date()):
        self.cooldown_seconds = cooldown_seconds
        self.daily_per_user = daily_per_user
        self.daily_total = daily_total
        self.command_limits = command_limits or {}
        self.no_cooldown = no_cooldown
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
        if command not in self.no_cooldown:
            self.last_used[user_id] = self.clock()
        self.user_counts[user_id] = self.user_counts.get(user_id, 0) + 1
        self.command_counts[user_id, command] = self.command_counts.get((user_id, command), 0) + 1
        self.total_count += 1

    def refund(self, user_id: int, command: str | None = None):
        '''Takes back one question that failed before it could be answered.'''

        if self.user_counts.get(user_id, 0) > 0:
            self.user_counts[user_id] -= 1
            self.total_count -= 1
        if self.command_counts.get((user_id, command), 0) > 0:
            self.command_counts[user_id, command] -= 1
        if command not in self.no_cooldown:
            self.last_used.pop(user_id, None)


def for_discord(text: str, now: datetime.datetime) -> str:
    '''Lowercases an answer and turns its times into Discord's timestamps, but leaves `inline code`,
    ```code blocks```, and links alone.'''

    parts = CODE_OR_LINK.split(text)
    return "".join(part if index % 2 else times_to_timestamps(part.lower(), now) for index, part in enumerate(parts))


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

    quote = with_images(shorten(" ".join(words_of(original).split()), max_characters), original)
    said = f': "{quote}"' if quote else ""
    return f" (replying to {name_of(original.author)}{said})"


def words_of(message, max_preview_characters: int = claude.link_max_characters) -> str:
    '''What a message says, with names and times instead of Discord's codes, along with any message it forwards.'''

    words = [words_in(message, max_preview_characters)]
    for forwarded in getattr(message, "message_snapshots", ()):
        text = words_in(forwarded, max_preview_characters)
        if text:
            words.append(f"[forwarded message] {text}")
    return codes_to_words(" ".join(filter(None, words)), getattr(message, "mentions", ()))


def words_in(message, max_preview_characters: int) -> str:
    '''A message's text and the previews of its links. Without any text, like Marnie's !dex answers, it's
    what its embeds say.'''

    text = (getattr(message, "content", None) or "").strip()
    if not text:
        parts = (part for embed in getattr(message, "embeds", ()) for part in (embed.title, embed.description) if part)
        return timestamps_to_words("\n".join(parts)).translate(NO_TAGS)
    return " ".join(filter(None, [text, link_previews(message, max_preview_characters)]))


def with_images(words: str, message) -> str:
    '''Adds an [image] for each image in a message to what it says.'''

    return " ".join(filter(None, [words, *("[image]" for _ in images_in(message))]))


def quoted_message(message, max_characters: int) -> str:
    '''The message a command replies to, for the prompt. Empty when it has no words or images.'''

    words = with_images(shorten(words_of(message, claude.link_sent_max_characters), max_characters), message)
    return f"<message>\n{name_of(message.author)}: {words}\n</message>" if words else ""


def chat_transcript(messages, prefix: str | None, max_characters: int, max_message_characters: int, people=None,
                    min_people: int = 1, max_quote_characters: int = 80, me=None, replied=None,
                    images: dict | None = None, now: datetime.datetime | None = None) -> str | None:
    '''Builds the chat log the AI commands send, oldest first.

    messages are discord.py messages, oldest first. Bots, empty messages, and commands (which start with prefix)
    are skipped. Without a prefix, commands are kept. With me (Marnie herself), her own messages are kept, and
    marked "(you)" because anyone can take her name. Only real messages start a line: a message's other lines are
    indented, so nobody can fake what someone else said.
    When the chat is too long, its newest messages are kept. With replied (the message a command replies to), the
    ones closest to it are kept instead, and it's cut to the length of a quote, because it's also sent in full.
    With people (a list of members), only their messages are kept, and each of them must have said something.
    Without people, everyone's messages are kept, and at least min_people people must have talked.
    A Discord reply also shows who it answers and the start of that message.
    When the chat is too long, link previews get the room its other words leave, or link_chat_share of it if
    that's more. The rest of the links are kept without one.
    With images (an empty dict), each image is marked like "[image 2]", and the ones in the finished log are
    added to the dict by number.
    With now (the time of the command), each message starts with when it was sent, like "[9:06 pm]".
    Returns None when there's nothing to send.'''

    allowed = None if people is None else {member.id for member in people}
    by_id = {getattr(message, "id", None): message for message in messages}
    lines = []
    lines_without_previews = []
    line_images = []
    image_count = 0
    authors = set()
    middle = len(messages)

    for message in messages:
        longest = max_message_characters
        if replied is not None and message.id == replied.id:
            middle = len(lines)
            longest = max_quote_characters

        author = message.author
        is_me = me is not None and author.id == me.id
        if getattr(author, "bot", False) and not is_me:
            continue
        if allowed is not None and author.id not in allowed:
            continue

        content = shorten(words_of(message), longest)
        if prefix is not None and content.startswith(prefix):
            continue

        numbered = dict(enumerate(images_in(message), image_count + 1)) if images is not None else {}
        if not content and not numbered:
            continue

        sent = f"[{sent_at(message.created_at, now)}] " if now is not None else ""
        speaker = f"{sent}{name_of(author)}{' (you)' if is_me else ''}{reply_context(message, by_id, max_quote_characters)}"
        marks = [f"[image {number}]" for number in numbered]

        def line(words: str) -> str:
            return f"{speaker}: {' '.join(filter(None, [words, *marks]))}".replace("\n", "\n  ")

        lines.append(line(content))
        lines_without_previews.append(line(shorten(words_of(message, 0), longest)))
        line_images.append(numbered)
        image_count += len(numbered)
        authors.add(author.id)

    if len(authors) < min_people or (allowed is not None and authors != allowed):
        return None

    closest = sorted(range(len(lines)), key=lambda index: abs(index - middle))
    if sum(len(line) + 1 for line in lines) > max_characters:
        words_length = sum(len(line) + 1 for line in lines_without_previews)
        preview_room = max(max_characters * claude.link_chat_share, max_characters - words_length)
        for index in closest:
            preview_length = len(lines[index]) - len(lines_without_previews[index])
            if preview_length > preview_room:
                lines[index] = lines_without_previews[index]
            else:
                preview_room -= preview_length

    kept = []
    used = 0
    for index in closest:
        used += len(lines[index]) + 1
        if used > max_characters:
            break
        kept.append(index)

    if images is not None:
        for index in sorted(kept):
            images.update(line_images[index])

    return "\n".join(lines[index] for index in sorted(kept)) or None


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


def request_with_image(text: str | None, only_an_image: str) -> str:
    '''What someone typed with an image or a link. If that doesn't say what they want, only_an_image goes in front.'''

    text = (text or "").strip()
    words = " ".join(word for word in text.split() if "://" not in word)
    if has_words(words) and not only_asks_for_length(words):
        return text
    return f"{only_an_image} {text}".strip()


def codes_to_words(text: str, mentions) -> str:
    '''Swaps each ping for the person's name and each timestamp for its time, so Claude doesn't see bare numbers.'''

    by_id = {member.id: member for member in mentions}

    def name(match) -> str:
        member = by_id.get(int(match.group(1)))
        return f"@{name_of(member)}" if member else "@someone"

    return timestamps_to_words(PING.sub(name, text))


def member_details(member) -> str:
    '''Everything the member lookup tells Claude about one person, on one line.'''

    details = [f"shown as: {member.display_name}", f"username: {member.name}"]
    if getattr(member, "global_name", None):
        details.append(f"account display name: {member.global_name}")
    if getattr(member, "nick", None):
        details.append(f"server nickname: {member.nick}")
    details.append(f"id: {member.id}")
    if getattr(member, "joined_at", None):
        details.append(f"joined server: {day(member.joined_at)}")
    if getattr(member, "created_at", None):
        details.append(f"account made: {day(member.created_at)}")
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
