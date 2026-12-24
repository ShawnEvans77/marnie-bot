import asyncio
from collections import Counter
from types import SimpleNamespace

import discord
import pytest
from PIL import Image

from src.bot.cogs.chat_stats import ChatStats
from src.utils import word_counts as wcount
from .fakes import FakeCtx, FakeTyping


def words(text):
    return wcount.filter_stopwords(wcount.tokenize_unfiltered(text))


def make_message(message_id: int, content: str, author_id: int = 1, bot: bool = False):
    return SimpleNamespace(id=message_id, content=content, author=SimpleNamespace(id=author_id, bot=bot))


class FakeChannel:
    '''Mimics discord.py history(): newest-first by default, oldest-first when `after` is given.'''

    def __init__(self, channel_id: int, messages):
        self.id = channel_id
        self.messages = sorted(messages, key=lambda message: message.id)

    async def history(self, limit=None, after=None, oldest_first=None):
        if oldest_first is None:
            oldest_first = after is not None

        selected = [message for message in self.messages if after is None or message.id > after.id]
        selected = selected[:limit] if oldest_first else list(reversed(selected))[:limit]

        for message in selected:
            yield message


@pytest.fixture
def stats():
    return ChatStats(bot=None)


@pytest.mark.parametrize('text, expected', [
    ("Pokémon are cool", ["pokémon", "are", "cool"]),
    ("I don't KNOW", ["dont", "know"]),
    ("rock- -type well-known", ["rock", "type", "well-known"]),
    ("gen9 is 2good", ["gen9", "is", "good"]),
    ("a b c", []),
])
def test_tokenize_unfiltered(text, expected):
    assert wcount.tokenize_unfiltered(text) == expected


def test_tokenize_filters_stopwords():
    assert words("the snom is the best") == ["snom", "best"]


@pytest.mark.parametrize('message', [
    make_message(1, "!wc someone"),
    make_message(1, "snom snom", bot=True),
    make_message(1, ""),
    make_message(1, "https://example.com"),
])
def test_build_entry_skips_messages_without_words(message):
    entry = wcount.build_entry(message)
    assert entry["author_id"] is None
    assert entry["counts"] is None


def test_build_entry_marks_stopword_only_messages_as_fallback():
    entry = wcount.build_entry(make_message(1, "the and the"))
    assert entry["fallback"] is True
    assert entry["counts"] == Counter({"the": 2, "and": 1})


def test_window_trims_oldest_and_drops_zero_counts():
    cache = wcount.empty_window()

    wcount.add_message(cache, make_message(1, "snom", author_id=7), limit=2)
    wcount.add_message(cache, make_message(2, "frosmoth"), limit=2)
    wcount.add_message(cache, make_message(3, "frosmoth"), limit=2)

    assert cache["message_counts"] == Counter({"frosmoth": 2})
    assert 7 not in cache["author_counts"]
    assert 1 not in cache["by_id"]
    assert len(cache["messages"]) == 2


def test_duplicate_messages_are_not_counted_twice():
    cache = wcount.empty_window()
    message = make_message(1, "snom")

    wcount.add_message(cache, message)
    wcount.add_message(cache, message)
    assert cache["message_counts"] == Counter({"snom": 1})


def test_edit_replaces_words(stats):
    cache = wcount.empty_window()
    stats.windows[10] = cache
    wcount.add_message(cache, make_message(1, "snom snom"))

    asyncio.run(stats.on_raw_message_edit(SimpleNamespace(channel_id=10, message=make_message(1, "frosmoth"))))

    assert cache["message_counts"] == Counter({"frosmoth": 1})
    assert cache["author_counts"] == {1: Counter({"frosmoth": 1})}


def test_delete_removes_words_but_keeps_slot(stats):
    cache = wcount.empty_window()
    stats.windows[10] = cache
    wcount.add_message(cache, make_message(1, "snom"))
    wcount.add_message(cache, make_message(2, "frosmoth"))

    stats.delete_messages(10, [1, 999])

    assert cache["message_counts"] == Counter({"frosmoth": 1})
    assert len(cache["messages"]) == 2


def test_refresh_builds_then_adds_new_messages_in_order():
    stats = ChatStats(bot=None, message_limit=3)
    channel = FakeChannel(10, [make_message(i, f"word{i}") for i in range(1, 5)])

    cache = asyncio.run(stats.refresh(channel))
    assert [entry["id"] for entry in cache["messages"]] == [2, 3, 4]

    channel.messages += [make_message(5, "word5"), make_message(6, "word6")]
    cache = asyncio.run(stats.refresh(channel))

    assert [entry["id"] for entry in cache["messages"]] == [4, 5, 6]
    assert cache["message_counts"] == Counter({"word4": 1, "word5": 1, "word6": 1})


def test_collect_word_counts_for_one_member(stats):
    channel = FakeChannel(10, [make_message(1, "snom", author_id=1), make_message(2, "frosmoth", author_id=2)])
    member = SimpleNamespace(id=2)

    assert asyncio.run(stats.collect_word_counts(channel, member)) == Counter({"frosmoth": 1})


def chatty_cache() -> dict:
    '''Author 1 sends 3 messages, author 2 sends 2, authors 3 and 4 send 1 each. A bot and a command are ignored.'''

    cache = wcount.empty_window()
    messages = [
        make_message(1, "snom", author_id=1),
        make_message(2, "", author_id=1),
        make_message(3, "the", author_id=1),
        make_message(4, "frosmoth", author_id=2),
        make_message(5, "frosmoth", author_id=2),
        make_message(6, "hello", author_id=3),
        make_message(7, "hello", author_id=4),
        make_message(8, "beep", author_id=9, bot=True),
        make_message(9, "!top", author_id=4),
    ]

    for message in messages:
        wcount.add_message(cache, message)

    return cache


NAMES = {1: "Snom_Fan", 2: "Bea", 3: "Cy", 4: "Dee"}


def test_top_chatters_lists_three_in_order():
    assert wcount.top_chatters_message(chatty_cache(), NAMES.get) == (
        "**top chatters** out of the last 9 messages here:\n"
        "🥇 **snom\\_fan** - 3 messages\n"
        "🥈 **bea** - 2 messages\n"
        "🥉 **cy** - 1 message"
    )


def test_top_chatters_skips_people_who_left():
    names = {2: "Bea", 3: "Cy", 4: "Dee"}

    assert wcount.top_chatters_message(chatty_cache(), names.get) == (
        "**top chatters** out of the last 9 messages here:\n"
        "🥇 **bea** - 2 messages\n"
        "🥈 **cy** - 1 message\n"
        "🥉 **dee** - 1 message"
    )


def test_top_chatters_follow_deletes_and_window_trimming():
    cache = chatty_cache()

    wcount.delete_messages(cache, [1, 2])
    assert cache["chatter_counts"] == Counter({1: 1, 2: 2, 3: 1, 4: 1})

    wcount.add_message(cache, make_message(10, "hi", author_id=3), limit=3)
    assert cache["chatter_counts"] == Counter({3: 1})


def test_top_chatters_with_nobody():
    assert wcount.top_chatters_message(wcount.empty_window(), NAMES.get) == "nobody has chatted here yet..."


def test_wordcloud_image_is_full_size():
    file = wcount.wordcloud_image(Counter({"snom": 5, "frosmoth": 3, "marnie": 2}))
    assert Image.open(file.fp).size == (1800, 1100)


def test_new_messages_update_a_warm_window(stats):
    cache = wcount.empty_window()
    stats.windows[10] = cache
    message = make_message(1, "snom")
    message.channel = SimpleNamespace(id=10, guild=None)

    asyncio.run(stats.on_message(message))

    assert cache["message_counts"] == Counter({"snom": 1})


def test_messages_missed_during_an_outage_are_fetched_later():
    stats = ChatStats(bot=None, message_limit=5)
    channel = FakeChannel(10, [make_message(i, f"word{i}") for i in range(1, 4)])
    asyncio.run(stats.refresh(channel))

    asyncio.run(stats.on_disconnect())
    channel.messages += [make_message(4, "word4"), make_message(5, "word5"), make_message(6, "word6")]
    # Only the last one arrives live, after she reconnects. A second disconnect must not lose the spot.
    wcount.add_message(stats.windows[10], channel.messages[-1], limit=5)
    asyncio.run(stats.on_disconnect())

    window = asyncio.run(stats.refresh(channel))

    assert [entry["id"] for entry in window["messages"]] == [2, 3, 4, 5, 6]
    assert window["message_counts"] == Counter({f"word{i}": 1 for i in range(2, 7)})
    assert window["catch_up_from"] is None


def test_messages_sent_during_a_rebuild_are_kept():
    stats = ChatStats(bot=None, message_limit=5)
    channel = FakeChannel(10, [make_message(i, f"word{i}") for i in range(1, 6)])
    asyncio.run(stats.refresh(channel))
    asyncio.run(stats.on_disconnect())
    channel.messages += [make_message(i, f"word{i}") for i in range(6, 20)]
    history = channel.history

    async def busy_history(limit=None, after=None, oldest_first=None):
        async for message in history(limit, after, oldest_first): yield message
        if after is None: channel.messages.append(make_message(20, "word20"))

    channel.history = busy_history
    window = asyncio.run(stats.refresh(channel))

    assert [entry["id"] for entry in window["messages"]] == [16, 17, 18, 19, 20]


@pytest.mark.parametrize("name", ["wc", "top"])
def test_she_says_when_she_cant_read_the_channel(marnie, name):
    async def forbidden(**kwargs):
        raise discord.Forbidden(SimpleNamespace(status=403, reason="Forbidden"), "missing permissions")
        yield

    ctx = FakeCtx()
    ctx.channel = SimpleNamespace(id=10, history=forbidden)
    ctx.typing = FakeTyping
    asyncio.run(marnie.bot.get_command(name)(ctx))

    assert ctx.sent == ["sorry, i'm not allowed to read this channel's message history..."]


def test_a_failed_catch_up_is_tried_again(stats):
    channel = FakeChannel(10, [make_message(1, "snom")])
    asyncio.run(stats.refresh(channel))
    asyncio.run(stats.on_disconnect())

    async def broken_history(**kwargs):
        raise ConnectionError
        yield

    channel.history = broken_history
    with pytest.raises(ConnectionError):
        asyncio.run(stats.refresh(channel))

    assert stats.windows[10]["catch_up_from"] == 1


def test_filler_words_with_an_apostrophe_are_left_out():
    assert words("she's here but it wasn’t him, they won't and we'll see snom") == ["see", "snom"]
    assert words("shell smash") == ["shell", "smash"]  # not "she'll"


def test_words_the_font_cant_draw_are_left_out(monkeypatch):
    drawn = []
    real = wcount.WordCloud.generate_from_frequencies

    def generate(self, words, **options):
        drawn.append(list(words))
        return real(self, words, **options)

    monkeypatch.setattr(wcount.WordCloud, "generate_from_frequencies", generate)

    wcount.wordcloud_image(Counter({"ポケモン": 5, "포켓몬": 4, "pokémon": 3, "привет": 2}))
    assert drawn[0] == ["pokémon", "привет"]

    file = wcount.wordcloud_image(Counter({"ポケモン": 5}))
    assert Image.open(file.fp).size == Image.open(wcount.blank_image().fp).size


def talk(stats, channel_id: int, message_id: int):
    message = make_message(message_id, "snom")
    message.channel = SimpleNamespace(id=channel_id, guild=None)
    asyncio.run(stats.on_message(message))


def test_only_the_last_used_windows_are_kept():
    stats = ChatStats(bot=None, max_windows=2)
    first, second, third = (FakeChannel(number, [make_message(number, "snom")]) for number in (1, 2, 3))

    asyncio.run(stats.refresh(first))
    asyncio.run(stats.refresh(second))
    talk(stats, 1, 10)  # Now the second channel is the quiet one.
    asyncio.run(stats.refresh(third))
    assert list(stats.windows) == [1, 3]

    asyncio.run(stats.refresh(first))
    asyncio.run(stats.refresh(second))
    assert list(stats.windows) == [1, 2]


def test_warming_up_never_pushes_out_another_window():
    stats = ChatStats(bot=None, max_windows=1)
    guild = SimpleNamespace(me=object())

    def channel(channel_id):
        made = FakeChannel(channel_id, [make_message(channel_id, "snom")])
        made.guild, made.permissions_for = guild, lambda me: SimpleNamespace(read_message_history=True)
        return made

    async def scenario():
        stats.schedule_warmup(channel(1))
        stats.schedule_warmup(channel(2))
        for _ in range(20): await asyncio.sleep(0)
        stats.schedule_warmup(channel(3))
        for _ in range(20): await asyncio.sleep(0)
        stats.cog_unload()

    asyncio.run(scenario())

    assert list(stats.windows) == [1]
    assert stats.warm_pending == set()
