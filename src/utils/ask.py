'''Helpers for Marnie's AI commands that don't need Discord or the API.'''

from ..constants.api import claude
from .images import images_in
from .previews import INVISIBLE, NO_TAGS, link_previews
from .text import PING, shorten
from .times import day, sent_at, times_to_timestamps, timestamps_to_words
from dataclasses import dataclass
import datetime, math, re, time

# Code and links, which can stop working if they're changed. An answer that was cut off may lack the closing ```.
CODE_OR_LINK = re.compile(r"(```.*?(?:```|\Z)|`[^`\n]*`|https?://\S+)", re.DOTALL)

# The tags the prompts use, except <time>, which is a real HTML tag and can't end anything. Only lowercase ones
# count, because people paste code like List<Message>. An end tag counts even without its >, because Claude could
# still read it as the end.
TAG_NAMES = "chat|message|request|members|channels|reply|examples"
PROMPT_TAG = re.compile(
    rf"<\s*/\s*(?:{TAG_NAMES})\b(?:[^<>]*>)?|<\s*(?:{TAG_NAMES})(?:\s+\w+\s*=[^<>]*|\s*/?)>",
)

# The marks that stand for a link's preview or a numbered image, like [image 2]. A plain [image] is left alone,
# because it's common in code, like sizes[image].
PROMPT_MARK = re.compile(r"\[\s*(?:link\s+preview(?:[^\[\]<>]*\])?|image\s+\d+\s*\])", re.IGNORECASE)

# What marks Marnie's own messages in the chat, and anything close enough for Claude to mistake for it. It's taken
# out of names, because in a real test she believed that "marnie [you]" was her.
YOU_MARK = re.compile(r"[(\[\s]*[(\[]\s*you\s*[)\]]+", re.IGNORECASE)

# What comes between a name and what that person said. A name like "ash :3" is fine.
SPEAKER_COLON = re.compile(r":(?=\s|$)")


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

    mentions = getattr(message, "mentions", ())
    words = [words_in(message, mentions, max_preview_characters)]
    for forwarded in getattr(message, "message_snapshots", ()):
        text = words_in(forwarded, mentions, max_preview_characters)
        if text:
            words.append(f"[forwarded message] {text}")
    return " ".join(filter(None, words))


def words_in(message, mentions, max_preview_characters: int) -> str:
    '''A message's text and the previews of its links. Without any text, like Marnie's !dex answers, it's
    what its embeds say.'''

    text = typed_words(getattr(message, "content", None) or "", mentions).strip()
    if not text:
        parts = (part for embed in getattr(message, "embeds", ()) for part in (embed.title, embed.description) if part)
        return codes_to_words("\n".join(parts), mentions).translate(NO_TAGS)
    return " ".join(filter(None, [text, link_previews(message, max_preview_characters)]))


def with_images(words: str, message) -> str:
    '''Adds an [image] for each image in a message to what it says.'''

    return " ".join(filter(None, [words, *("[image]" for _ in images_in(message))]))


def tagged(tag: str, text: str) -> str:
    '''Text inside a tag like <chat>, which is how the prompts mark what's only for reading.'''

    return f"<{tag}>\n{text}\n</{tag}>"


def quoted_message(message, max_characters: int) -> str:
    '''The message a command replies to, for the prompt. Empty when it has no words or images.'''

    words = with_images(shorten(words_of(message, claude.link_sent_max_characters), max_characters), message)
    return tagged("message", f"{name_of(message.author)}: {words}") if words else ""


@dataclass
class ChatLine:
    '''One message in the chat log. images holds its images by number.'''

    author_id: int
    text: str
    without_previews: str
    images: dict


def chat_transcript(messages, prefix: str | None, max_characters: int, max_message_characters: int, people=None,
                    min_people: int = 1, max_quote_characters: int = 80, me=None, replied=None,
                    now: datetime.datetime | None = None) -> tuple[str | None, dict]:
    '''Builds the chat log the AI commands send, and the images marked in it by number, like "[image 2]".

    messages are discord.py messages, and both they and the log go from oldest to newest. The log is None when
    there's nothing to send. chat_lines says what goes in it, and fit_lines what is kept when it's too long.
    With people (a list of members), only their messages are kept, and each of them must have said something.
    Without people, everyone's messages are kept, and at least min_people people must have talked.'''

    allowed = None if people is None else {member.id for member in people}
    lines, middle = chat_lines(messages, prefix, max_message_characters, allowed, max_quote_characters, me, replied, now)

    authors = {line.author_id for line in lines}
    if len(authors) < min_people or (allowed is not None and authors != allowed):
        return None, {}

    kept = fit_lines(lines, middle, max_characters)
    images = {number: image for line in kept for number, image in line.images.items()}
    return "\n".join(line.text for line in kept) or None, images


def chat_lines(messages, prefix: str | None, max_message_characters: int, allowed: set | None, max_quote_characters: int,
               me, replied, now: datetime.datetime | None) -> tuple[list[ChatLine], int]:
    '''Turns messages into lines, and says which line is the middle of the chat: the message a command replies to
    (replied), or else the end.

    Bots, empty messages, and commands (which start with prefix) are skipped, and so is everyone whose id isn't
    in allowed, unless that's None. Without a prefix, commands are kept.
    With me (Marnie herself), her own messages are kept, and marked "(you)" because anyone can take her name.
    Only real messages start a line: a message's other lines are indented, so nobody can fake what someone else said.
    The replied message is cut to the length of a quote, because it's also sent in full.
    A Discord reply also shows who it answers and the start of that message.
    With now (the time of the command), each line starts with when it was sent, like "[9:06 pm]".'''

    by_id = {getattr(message, "id", None): message for message in messages}
    lines = []
    image_count = 0
    middle = len(messages)  # Past the last line, so the newest are the closest.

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
        if prefix is not None and is_command(content, prefix):
            continue

        numbered = dict(enumerate(images_in(message), image_count + 1))
        if not content and not numbered:
            continue
        image_count += len(numbered)

        sent = f"[{sent_at(message.created_at, now)}] " if now is not None else ""
        speaker = f"{sent}{name_of(author)}{' (you)' if is_me else ''}{reply_context(message, by_id, max_quote_characters)}"
        marks = [f"[image {number}]" for number in numbered]

        def line(words: str) -> str:
            return f"{speaker}: {' '.join(filter(None, [words, *marks]))}".replace("\n", "\n  ")

        lines.append(ChatLine(author.id, line(content), line(shorten(words_of(message, 0), longest)), numbered))

    return lines, middle


def is_command(text: str, prefix: str) -> bool:
    '''True for "!dt snom", but not for "!!! wrong" or "!".'''

    return text.startswith(prefix) and text[len(prefix):][:1].isalpha()


def fit_lines(lines: list[ChatLine], middle: int, max_characters: int) -> list[ChatLine]:
    '''The lines closest to the middle one that fit in max_characters, in their old order.

    When they don't all fit, link previews get the room the other words leave, or link_chat_share of it if
    that's more. The rest of the links are kept without one.'''

    closest = sorted(range(len(lines)), key=lambda index: abs(index - middle))

    if sum(len(line.text) + 1 for line in lines) > max_characters:
        words_length = sum(len(line.without_previews) + 1 for line in lines)
        preview_room = max(max_characters * claude.link_chat_share, max_characters - words_length)
        for index in closest:
            line = lines[index]
            preview_length = len(line.text) - len(line.without_previews)
            if preview_length > preview_room:
                line.text = line.without_previews
            else:
                preview_room -= preview_length

    kept = []
    used = 0
    for index in closest:
        used += len(lines[index].text) + 1
        if used > max_characters:
            break
        kept.append(index)

    return [lines[index] for index in sorted(kept)]


# Words that only join two pings, like "@ash vs @gary".
JOINERS = {"and", "v", "vs", "versus", "or", "with"}


def pinged_people(text: str | None, mentions, skip_id: int | None) -> list:
    '''The people pinged in a command's text, in the order they were typed, each once.

    Goes by the text because Discord's own list is unordered, and also holds the author
    of the message a command replies to. skip_id is Marnie's own id, or None to keep her too.'''

    by_id = {member.id: member for member in mentions}
    ids = dict.fromkeys(int(user_id) for user_id in PING.findall(text or ""))
    return [by_id[user_id] for user_id in ids if user_id in by_id and user_id != skip_id]


# Words for a profile picture, and the ways to ask for one's own or for Marnie's. Someone's "old pfp" is left out,
# because only the current one can be seen.
PICTURE = r"(?:pfps?|avatars?|profile\s*(?:pics?|pictures?|photos?|images?))\b"
PICTURE_WORD = re.compile(rf"\b{PICTURE}", re.IGNORECASE)
MY_PICTURE = re.compile(rf"\bmy\s+(?:(?:new|current|own|discord|server)\s+)*{PICTURE}", re.IGNORECASE)
YOUR_PICTURE = re.compile(rf"\b(?:your|ur)\s+(?:(?:new|current|own|discord|server)\s+)*{PICTURE}", re.IGNORECASE)

# A ping that owns something, like "@ash's".
OWNER_PING = re.compile(rf"{PING.pattern}\s*['’]?s\b", re.IGNORECASE)


def pictures_asked_for(text: str | None, mentions, asker, me) -> list:
    '''The people whose profile pictures a command is clearly about, like the asker for "rate my pfp".

    Sending those right away saves a whole request, which costs far more than a picture. For the rest, like
    "what's gary's pfp?", Claude has a tool. When it's about the asker's or Marnie's own (me), another ping is
    only someone to talk to, unless it's like "@ash's".'''

    text = text or ""
    if not PICTURE_WORD.search(text):
        return []

    owners = [person for person, words in ((asker, MY_PICTURE), (me, YOUR_PICTURE)) if words.search(text)]
    pings = " ".join(match[0] for match in OWNER_PING.finditer(text)) if owners else text
    people = [*owners, *pinged_people(pings, mentions, None)]
    return list({person.id: person for person in people}.values())


def has_words(text: str | None) -> bool:
    '''True when a command's text says something besides pings and the words joining them.'''

    words = re.findall(r"\w+", PING.sub(" ", text or "").lower())
    return any(word not in JOINERS for word in words)


NUMBER_WORDS = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")

# Before a number, these mean sentences that already exist, like "the difference between these 2 sentences".
NOT_A_LENGTH = ("these", "those", "the", "between", "my", "his", "her", "their", "first", "last", "other", "following")

SENTENCE_COUNT = re.compile(rf"{''.join(rf'(?<!\b{word}\s)' for word in NOT_A_LENGTH)}\b(\d{{1,3}}|{'|'.join(NUMBER_WORDS)})[ -]sentences?\b", re.IGNORECASE)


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


def without_links(text: str) -> str:
    return " ".join(word for word in text.split() if "://" not in word)


def request_with_image(text: str | None, only_an_image: str) -> str:
    '''What someone typed with an image or a link. If that doesn't say what they want, only_an_image goes in front.'''

    text = (text or "").strip()
    words = without_links(text)
    if has_words(words) and not only_asks_for_length(words):
        return text
    return f"{only_an_image} {text}".strip()


def without_marks(text: str) -> str:
    '''Text someone typed, with the tags and marks that prompts use written another way, like ‹chat› and (image 2).
    Otherwise it could end the chat early, or show a link preview or an image that isn't there.'''

    def rewrite(match) -> str:
        return match[0].translate(NO_TAGS)

    return PROMPT_MARK.sub(rewrite, PROMPT_TAG.sub(rewrite, INVISIBLE.sub("", text)))


def typed_words(text: str, mentions) -> str:
    '''What someone typed, for a prompt: without the marks prompts use, and with names and times instead of
    Discord's codes.'''

    return codes_to_words(without_marks(text), mentions)


def codes_to_words(text: str, mentions) -> str:
    '''Swaps each ping for the person's name and each timestamp for its time, so Claude doesn't see bare numbers.'''

    by_id = {member.id: member for member in mentions}

    def name(match) -> str:
        member = by_id.get(int(match.group(1)))
        return f"@{name_of(member)}" if member else "@someone"

    return timestamps_to_words(PING.sub(name, text))


def member_details(member) -> str:
    '''Everything the member lookup tells Claude about one person, on one line.'''

    details = [f"shown as: {clean_name(member.display_name) or member.name}", f"username: {member.name}"]
    if global_name := clean_name(getattr(member, "global_name", None)):
        details.append(f"account display name: {global_name}")
    if nick := clean_name(getattr(member, "nick", None)):
        details.append(f"server nickname: {nick}")
    details.append(f"id: {member.id}")
    if getattr(member, "joined_at", None):
        details.append(f"joined server: {day(member.joined_at)}")
    if getattr(member, "created_at", None):
        details.append(f"account made: {day(member.created_at)}")
    if getattr(member, "bot", False):
        details.append("is a bot")
    return ", ".join(details)


def matching_members(members, name: str) -> list:
    '''The people with this in one of their names, or with this id. Nobody matches an empty name.'''

    wanted = name.strip().lstrip("@").casefold()

    def matches(member) -> bool:
        return wanted == str(member.id) or any(wanted in field for field in names_in_full(member))

    return [member for member in members if matches(member)] if wanted else []


def names_in_full(member) -> list[str]:
    fields = (member.name, member.display_name, getattr(member, "global_name", None))
    return [field.casefold() for field in fields if field]


def one_member(members, name: str):
    '''The only person this name can mean, or None. A whole name counts for more than a part of one, so "ash"
    is Ash even when there's a Dasher.'''

    found = matching_members(members, name)
    wanted = name.strip().lstrip("@").casefold()
    exact = [member for member in found if wanted == str(member.id) or wanted in names_in_full(member)]
    found = exact or found
    return found[0] if len(found) == 1 else None


def look_up_members(members, name: str, max_members: int) -> str:
    '''Answers Claude's member lookup: the people whose names or id match, else everyone.

    Everyone is sent when nothing matches, because a typo or an odd nickname is easier
    for Claude to spot in the whole list.'''

    members = list(members)
    found = matching_members(members, name)
    heading = "matching members:"
    if not found:
        found = members
        heading = f"nobody's name contains \"{name}\". the server's members:" if name.strip().lstrip("@") else "the server's members:"

    return "\n".join([heading, *(member_details(member) for member in found[:max_members])])


def member_list(members, max_members: int) -> str:
    '''The server's people, one per line, with any other names they go by. Bots are left out.'''

    lines = []
    for member in members:
        if getattr(member, "bot", False):
            continue

        shown = name_of(member)
        others = []
        for name in (getattr(member, "global_name", None), member.name):
            other = clean_name((name or "").lower())
            if other and other != shown and other not in others:
                others.append(other)

        lines.append(f"{shown} (also called {', '.join(others)})" if others else shown)

    return "\n".join(lines[:max_members])


# Discord's names for kinds of channels that people call something else.
CHANNEL_KINDS = {"news": "announcement", "stage_voice": "stage"}


def interchangeable(members, channels) -> list:
    '''One member from each group that can see exactly the same channels, so a big server is quick to check.

    Two people see the same channels when they have the same roles, unless one of them owns the server or a
    channel has a permission just for them.'''

    personal = {target.id for channel in channels for target in channel.overwrites}
    groups = {}
    for member in members:
        alone = member.id in personal or member.id == member.guild.owner_id
        groups.setdefault(member.id if alone else frozenset(role.id for role in member.roles), member)
    return list(groups.values())


def shared_channels(here, asker, members, channels) -> list:
    '''The channels that everyone who can read an answer posted in this channel (here) can also see, from top to
    bottom. Otherwise an answer could give away a private channel. Bots don't count as readers.'''

    channels = [channel for channel in channels if str(channel.type) != "category"]
    people = interchangeable([member for member in members if not member.bot], channels)
    readers = [asker, *(member for member in people if here.permissions_for(member).view_channel)]

    seen = [channel for channel in channels if all(channel.permissions_for(reader).view_channel for reader in readers)]
    return sorted(seen, key=lambda channel: channel.position)


def channel_list(channels, max_channels: int) -> str:
    '''Channels for a prompt, one per line, like "voice: lounge".'''

    lines = []
    for channel in channels[:max_channels]:
        kind = CHANNEL_KINDS.get(str(channel.type), str(channel.type))
        # Lowercase comes first, for the same reason as in name_of.
        lines.append(f"{kind}: {clean_name(channel.name.lower()) or 'unknown'}")

    left_out = len(channels) - max_channels
    if left_out > 0:
        lines.append(f"(and {left_out} more that didn't fit)")
    return "\n".join(lines)


def clean_name(name: str | None) -> str:
    '''A name on one line, without the marks prompts use, so it can't pass for anything else in one.
    Empty when nothing is left.'''

    words = SPEAKER_COLON.sub("", without_marks(name or ""))
    return " ".join(YOU_MARK.sub(" ", words).split())


def name_of(member) -> str:
    '''What to call someone in a prompt: their display name, or their username if that has nothing to show.'''

    # Lowercase comes first, or a name like </CHAT> would turn into a real tag after it was cleaned.
    names = (getattr(member, "display_name", None), getattr(member, "name", None))
    return next(filter(None, (clean_name((name or "").lower()) for name in names)), "someone")
