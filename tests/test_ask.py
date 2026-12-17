import asyncio
import datetime
from types import SimpleNamespace

import discord
import pytest

from src.bot.cogs.ask import REPLY_PING, Ask, answer_text
from src.constants.api import claude
from src.utils.ask import UsageLimits, chat_transcript, lowercase_outside_code, split_message, wait_text


class Clock:
    def __init__(self):
        self.now = 0.0
        self.day = datetime.date(2026, 1, 1)

    def __call__(self):
        return self.now


def make_limits(clock, cooldown=30, per_user=2, total=3):
    return UsageLimits(cooldown, per_user, total, clock=clock, today=lambda: clock.day)


def test_cooldown_then_allowed():
    clock = Clock()
    limits = make_limits(clock)

    assert limits.check(1) is None
    limits.use(1)
    assert limits.check(1) == "cooldown"
    assert limits.seconds_left(1) == 30

    clock.now = 30
    assert limits.check(1) is None


def test_daily_limits_and_reset():
    clock = Clock()
    limits = make_limits(clock, cooldown=0)

    limits.use(1)
    limits.use(1)
    assert limits.check(1) == "user"

    limits.use(2)
    assert limits.check(3) == "total"

    clock.day = datetime.date(2026, 1, 2)
    assert limits.check(1) is None
    assert limits.check(3) is None


def test_refund_gives_the_question_back():
    clock = Clock()
    limits = make_limits(clock)

    limits.use(1)
    limits.refund(1)

    assert limits.check(1) is None
    assert limits.total_count == 0


def test_lowercase_leaves_code_alone():
    text = "Use `print(True)` Here.\n```python\nX = None\n```\nDone <3"
    assert lowercase_outside_code(text) == "use `print(True)` here.\n```python\nX = None\n```\ndone <3"


def test_split_message_fits_discord():
    text = ("word " * 300 + "\n\n") * 3
    pieces = split_message(text, limit=2000)

    assert len(pieces) > 1
    assert all(len(piece) <= 2000 for piece in pieces)
    assert " ".join(pieces).split() == text.split()


def test_short_message_is_not_split():
    assert split_message("hi <3") == ["hi <3"]


def person(user_id, name, bot=False):
    return SimpleNamespace(id=user_id, display_name=name, name=name.lower(), bot=bot)


def message(author, content):
    return SimpleNamespace(author=author, content=content)


ASH, GARY, OTHER = person(1, "Ash"), person(2, "Gary"), person(3, "Brock")


BOT = person(50, "Rotom", bot=True)


def test_transcript_with_people_keeps_only_them():
    messages = [
        message(ASH, "pikachu is the best"),
        message(OTHER, "who cares"),
        message(GARY, "No, Eevee is"),
        message(ASH, "!dt pikachu"),
    ]

    transcript = chat_transcript(messages, "!", 8000, 400, people=[ASH, GARY])
    assert transcript == "ash: pikachu is the best\ngary: No, Eevee is"


def test_transcript_with_people_needs_all_of_them():
    messages = [message(ASH, "hello?"), message(OTHER, "hi")]
    assert chat_transcript(messages, "!", 8000, 400, people=[ASH, GARY]) is None


def test_transcript_without_people_keeps_everyone_but_bots_and_commands():
    messages = [
        message(ASH, "pikachu is the best"),
        message(BOT, "beep"),
        message(OTHER, "who cares"),
        message(GARY, "!wc"),
        message(GARY, ""),
    ]

    transcript = chat_transcript(messages, "!", 8000, 400)
    assert transcript == "ash: pikachu is the best\nbrock: who cares"


def test_transcript_min_people():
    messages = [message(ASH, "talking"), message(ASH, "to myself")]

    assert chat_transcript(messages, "!", 8000, 400, min_people=2) is None
    assert chat_transcript(messages, "!", 8000, 400) == "ash: talking\nash: to myself"
    assert chat_transcript([], "!", 8000, 400) is None


def test_transcript_keeps_newest_when_too_long():
    messages = [message(ASH, "old " * 50), message(GARY, "middle"), message(ASH, "newest")]
    transcript = chat_transcript(messages, "!", 40, 400, people=[ASH, GARY])
    assert transcript == "gary: middle\nash: newest"


def test_transcript_cuts_long_messages():
    transcript = chat_transcript([message(ASH, "a" * 10)], "!", 8000, 4)
    assert transcript == "ash: aaaa..."


def test_wait_text():
    assert wait_text(45) == "45 seconds"
    assert wait_text(60) == "1 minute"
    assert wait_text(570) == "9 minutes and 30 seconds"
    assert wait_text(0) == "1 second"


def response(text, stop_reason="end_turn"):
    return SimpleNamespace(
        stop_reason=stop_reason,
        content=[SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=text)],
    )


def test_answer_text_skips_thinking_and_refusals():
    assert answer_text(response("Hi")) == "Hi"
    assert answer_text(response("", stop_reason="refusal")) is None


class FakeMessages:
    def __init__(self, reply):
        self.reply = reply
        self.calls = []

    async def create(self, **kwargs):
        self.calls.append(kwargs)
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


class FakeTyping:
    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False


class FakeChannel:
    def __init__(self, history=(), stored=()):
        self.recent = list(history)
        self.stored = {item.id: item for item in stored}

    async def fetch_message(self, message_id):
        if message_id not in self.stored:
            raise discord.NotFound(SimpleNamespace(status=404, reason="Not Found"), "Unknown Message")
        return self.stored[message_id]

    async def history(self, limit=None, before=None):
        for item in reversed(self.recent[-limit:]):
            yield item


class FakeCtx:
    def __init__(self, author=ASH, mentions=(), history=(), reference=None, stored=()):
        self.author = author
        self.me = person(99, "Marnie")
        self.guild = SimpleNamespace(members=[ASH, GARY, OTHER])
        self.channel = FakeChannel(history, stored)
        self.message = SimpleNamespace(mentions=list(mentions), reference=reference, to_reference=self.to_reference)
        self.sent = []
        self.options = []

    @staticmethod
    def to_reference(fail_if_not_exists=True):
        return SimpleNamespace(command_message=True, fail_if_not_exists=fail_if_not_exists)

    async def send(self, content=None, **kwargs):
        self.sent.append(content)
        self.options.append(kwargs)

    def typing(self):
        return FakeTyping()


def make_cog(reply):
    messages = FakeMessages(reply)
    return Ask(bot=None, client=SimpleNamespace(beta=SimpleNamespace(messages=messages))), messages


def test_ask_sends_marnies_answer_in_lowercase():
    cog, messages = make_cog(response("The Sky Is Blue Because Of Rayleigh Scattering <3"))
    ctx = FakeCtx()

    asyncio.run(cog.ask.callback(cog, ctx, question="why is the sky blue?"))

    assert ctx.sent == ["the sky is blue because of rayleigh scattering <3"]
    call = messages.calls[0]
    assert call["model"] == claude.model
    assert call["fallbacks"] == "default"
    assert "3 to 5 sentences" in call["system"]
    assert "never more" in call["system"]
    assert "10 sentences" not in call["system"]


def test_explain_asks_for_more_detail():
    cog, messages = make_cog(response("ok"))
    asyncio.run(cog.explain.callback(cog, FakeCtx(), question="how do magnets work?"))
    assert "about 10 sentences" in messages.calls[0]["system"]


def test_cooldown_stops_a_second_question():
    cog, messages = make_cog(response("ok"))
    ctx = FakeCtx()

    asyncio.run(cog.ask.callback(cog, ctx, question="one"))
    asyncio.run(cog.ask.callback(cog, ctx, question="two"))

    assert len(messages.calls) == 1
    assert ctx.sent[-1].startswith("slow down")


def test_failed_call_is_refunded():
    cog, _ = make_cog(RuntimeError("boom"))
    ctx = FakeCtx()

    asyncio.run(cog.ask.callback(cog, ctx, question="hi"))

    assert ctx.sent == ["something went wrong on my end... try again in a bit?"]
    assert cog.limits["questions"].check(ASH.id) is None
    assert is_reply(ctx.options[0])


def is_reply(options) -> bool:
    '''True when a message was sent as a reply to the command that pings only its author.'''

    reference = options.get("reference")
    return (
        reference is not None
        and reference.command_message
        and reference.fail_if_not_exists is False
        and options.get("allowed_mentions") is REPLY_PING
    )


def test_answer_replies_to_the_asker_and_pings_only_them():
    cog, _ = make_cog(response("ok"))
    ctx = FakeCtx()

    asyncio.run(cog.ask.callback(cog, ctx, question="hi"))

    assert ctx.sent == ["ok"]
    assert is_reply(ctx.options[0])
    mentions = REPLY_PING.to_dict()
    assert mentions["replied_user"] is True
    assert mentions["parse"] == []


def test_long_answer_replies_with_its_first_piece_only():
    cog, _ = make_cog(response(("word " * 500 + "\n\n") * 2))
    ctx = FakeCtx()

    asyncio.run(cog.ask.callback(cog, ctx, question="hi"))

    assert len(ctx.sent) > 1
    assert is_reply(ctx.options[0])
    for options in ctx.options[1:]:
        assert "reference" not in options
        assert options["allowed_mentions"].to_dict()["parse"] == []


def test_refusals_and_usage_messages_reply_too():
    cog, _ = make_cog(response("ok"))
    ctx = FakeCtx()

    asyncio.run(cog.ask.callback(cog, ctx, question=None))
    asyncio.run(cog.ask.callback(cog, ctx, question="one"))
    asyncio.run(cog.ask.callback(cog, ctx, question="two"))

    assert ctx.sent[0].startswith("ask me something")
    assert ctx.sent[-1].startswith("slow down")
    assert all(is_reply(options) for options in ctx.options)


def test_ask_without_key_says_so(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    cog = Ask(bot=None)
    ctx = FakeCtx()

    asyncio.run(cog.ask.callback(cog, ctx, question="hi"))

    assert "api key" in ctx.sent[0]


def test_settle_between_asker_and_one_tagged_person():
    cog, messages = make_cog(response("Gary Wins"))
    history = [message(ASH, "fire beats grass"), message(GARY, "water beats fire though")]
    ctx = FakeCtx(mentions=[GARY], history=history)

    asyncio.run(cog.settle.callback(cog, ctx, query="@gary"))

    assert ctx.sent == ["gary wins"]
    prompt = messages.calls[0]["messages"][0]["content"]
    assert "ash: fire beats grass\ngary: water beats fire though" in prompt


def test_settle_with_nobody_tagged_reads_everyone():
    cog, messages = make_cog(response("Brock Is Right"))
    history = [message(ASH, "fire beats grass"), message(OTHER, "rock beats fire"), message(BOT, "beep")]
    ctx = FakeCtx(history=history)

    asyncio.run(cog.settle.callback(cog, ctx, query=None))

    assert ctx.sent == ["brock is right"]
    call = messages.calls[0]
    prompt = call["messages"][0]["content"]
    assert "ash: fire beats grass\nbrock: rock beats fire" in prompt
    assert "beep" not in prompt
    assert "focus on" not in prompt
    assert "about 10 sentences" in call["system"]
    assert call["max_tokens"] == claude.max_tokens["settle"]


def test_settle_with_tags_focuses_on_them():
    cog, messages = make_cog(response("ok"))
    history = [message(ASH, "fire beats grass"), message(OTHER, "who cares"), message(GARY, "water beats fire")]
    ctx = FakeCtx(mentions=[ASH, GARY], history=history)

    asyncio.run(cog.settle.callback(cog, ctx, query="@ash @gary"))

    prompt = messages.calls[0]["messages"][0]["content"]
    assert "focus on the argument between ash and gary" in prompt
    assert "who cares" not in prompt


def test_settle_with_one_person_talking_is_refunded():
    cog, messages = make_cog(response("ok"))
    ctx = FakeCtx(history=[message(ASH, "hello?"), message(ASH, "anyone?")])

    asyncio.run(cog.settle.callback(cog, ctx, query=None))

    assert not messages.calls
    assert "nothing to settle" in ctx.sent[0]
    assert cog.limits["settles"].check(ASH.id) is None


def test_settle_has_its_own_limits():
    cog, messages = make_cog(response("ok"))
    history = [message(ASH, "a"), message(GARY, "b")]
    ctx = FakeCtx(history=history)

    asyncio.run(cog.settle.callback(cog, ctx, query=None))
    asyncio.run(cog.settle.callback(cog, ctx, query=None))
    asyncio.run(cog.ask.callback(cog, ctx, question="still allowed?"))

    assert len(messages.calls) == 2
    assert ctx.sent[1] == "slow down... try again in 2 minutes <3"


def test_settle_daily_limit_message():
    cog, messages = make_cog(response("ok"))
    ctx = FakeCtx(history=[message(ASH, "a"), message(GARY, "b")])
    cog.limits["settles"].user_counts[ASH.id] = claude.limits["settles"]["per_user"]
    cog.limits["settles"].day = cog.limits["settles"].today()

    asyncio.run(cog.settle.callback(cog, ctx, query=None))

    assert not messages.calls
    assert ctx.sent == [f"you've used all {claude.limits['settles']['per_user']} of your settles for today lmao. try again tomorrow 💕"]


def test_review_reads_the_chat():
    cog, messages = make_cog(response("Solid Chat, 7/10"))
    ctx = FakeCtx(history=[message(ASH, "good morning"), message(GARY, "!dt eevee"), message(OTHER, "morning!")])

    asyncio.run(cog.review.callback(cog, ctx))

    assert ctx.sent == ["solid chat, 7/10"]
    call = messages.calls[0]
    prompt = call["messages"][0]["content"]
    assert "quality" in prompt
    assert "ash: good morning\nbrock: morning!" in prompt
    assert "about 10 sentences" in call["system"]


def test_review_with_empty_chat_is_refunded():
    cog, messages = make_cog(response("ok"))
    ctx = FakeCtx(history=[message(BOT, "beep")])

    asyncio.run(cog.review.callback(cog, ctx))

    assert not messages.calls
    assert "nothing here" in ctx.sent[0]
    assert cog.limits["reviews"].check(ASH.id) is None


def test_review_cooldown_is_ten_minutes():
    cog, messages = make_cog(response("ok"))
    ctx = FakeCtx(history=[message(GARY, "hi")])

    asyncio.run(cog.review.callback(cog, ctx))
    asyncio.run(cog.review.callback(cog, ctx))

    assert len(messages.calls) == 1
    assert ctx.sent[-1] == "slow down... try again in 10 minutes <3"


def reply_to(original):
    return SimpleNamespace(resolved=original, message_id=original.id)


def test_comment_on_a_replied_message():
    cog, messages = make_cog(response("Hot Take But Fair"))
    original = SimpleNamespace(id=7, author=GARY, content="eevee is the best starter")
    ctx = FakeCtx(reference=reply_to(original))

    asyncio.run(cog.comment.callback(cog, ctx, question=None))

    assert ctx.sent == ["hot take but fair"]
    call = messages.calls[0]
    prompt = call["messages"][0]["content"]
    assert "gary: eevee is the best starter" in prompt
    assert "also said" not in prompt
    assert "3 to 5 sentences" in call["system"]


def test_comment_passes_the_question_along():
    cog, messages = make_cog(response("ok"))
    original = SimpleNamespace(id=7, author=GARY, content="eevee is the best starter")
    ctx = FakeCtx(reference=reply_to(original))

    asyncio.run(cog.comment.callback(cog, ctx, question="is he right?"))

    assert "ash also said: is he right?" in messages.calls[0]["messages"][0]["content"]


def test_comment_fetches_an_uncached_message():
    cog, messages = make_cog(response("ok"))
    original = SimpleNamespace(id=7, author=GARY, content="fetched")
    ctx = FakeCtx(reference=SimpleNamespace(resolved=None, message_id=7), stored=[original])

    asyncio.run(cog.comment.callback(cog, ctx, question=None))

    assert "gary: fetched" in messages.calls[0]["messages"][0]["content"]


def test_comment_without_a_reply_explains_usage():
    cog, messages = make_cog(response("ok"))
    ctx = FakeCtx()

    asyncio.run(cog.comment.callback(cog, ctx, question=None))

    assert not messages.calls
    assert "reply to a message" in ctx.sent[0]
    assert cog.limits["questions"].check(ASH.id) is None


def test_comment_on_a_deleted_message_explains_usage():
    cog, messages = make_cog(response("ok"))
    ctx = FakeCtx(reference=SimpleNamespace(resolved=None, message_id=404))

    asyncio.run(cog.comment.callback(cog, ctx, question=None))

    assert not messages.calls
    assert "reply to a message" in ctx.sent[0]


def test_comment_on_a_message_without_words():
    cog, messages = make_cog(response("ok"))
    original = SimpleNamespace(id=7, author=GARY, content="")
    ctx = FakeCtx(reference=reply_to(original))

    asyncio.run(cog.comment.callback(cog, ctx, question=None))

    assert not messages.calls
    assert "no words" in ctx.sent[0]


def test_settle_without_both_talking_is_refunded():
    cog, messages = make_cog(response("ok"))
    ctx = FakeCtx(mentions=[GARY], history=[message(ASH, "hi")])

    asyncio.run(cog.settle.callback(cog, ctx, query="@gary"))

    assert not messages.calls
    assert "nothing to settle" in ctx.sent[0]
    assert cog.limits["settles"].check(ASH.id) is None
