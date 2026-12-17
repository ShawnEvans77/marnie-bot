import asyncio
import datetime
from types import SimpleNamespace

import pytest

from src.bot.cogs.ask import Ask, answer_text
from src.constants.api import claude
from src.utils.ask import UsageLimits, lowercase_outside_code, settle_transcript, split_message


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


def person(user_id, name):
    return SimpleNamespace(id=user_id, display_name=name, name=name.lower())


def message(author, content):
    return SimpleNamespace(author=author, content=content)


ASH, GARY, OTHER = person(1, "Ash"), person(2, "Gary"), person(3, "Brock")


def test_settle_transcript_keeps_only_the_two_people():
    messages = [
        message(ASH, "pikachu is the best"),
        message(OTHER, "who cares"),
        message(GARY, "No, Eevee is"),
        message(ASH, "!dt pikachu"),
    ]

    transcript = settle_transcript(messages, ASH, GARY, "!", 8000, 400)
    assert transcript == "ash: pikachu is the best\ngary: No, Eevee is"


def test_settle_transcript_needs_both_people():
    messages = [message(ASH, "hello?")]
    assert settle_transcript(messages, ASH, GARY, "!", 8000, 400) is None


def test_settle_transcript_keeps_newest_when_too_long():
    messages = [message(ASH, "old " * 50), message(GARY, "middle"), message(ASH, "newest")]
    transcript = settle_transcript(messages, ASH, GARY, "!", 40, 400)
    assert transcript == "gary: middle\nash: newest"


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
    def __init__(self, history=()):
        self.recent = list(history)

    async def history(self, limit=None, before=None):
        for item in reversed(self.recent[-limit:]):
            yield item


class FakeCtx:
    def __init__(self, author=ASH, mentions=(), history=()):
        self.author = author
        self.me = person(99, "Marnie")
        self.guild = SimpleNamespace(members=[ASH, GARY, OTHER])
        self.channel = FakeChannel(history)
        self.message = SimpleNamespace(mentions=list(mentions))
        self.sent = []

    async def send(self, content=None, **kwargs):
        self.sent.append(content)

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
    assert cog.limits.check(ASH.id) is None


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


def test_settle_with_nobody_tagged_explains_usage():
    cog, messages = make_cog(response("ok"))
    ctx = FakeCtx()

    asyncio.run(cog.settle.callback(cog, ctx, query=None))

    assert not messages.calls
    assert "who's arguing" in ctx.sent[0]


def test_settle_without_both_talking_is_refunded():
    cog, messages = make_cog(response("ok"))
    ctx = FakeCtx(mentions=[GARY], history=[message(ASH, "hi")])

    asyncio.run(cog.settle.callback(cog, ctx, query="@gary"))

    assert not messages.calls
    assert "nothing to settle" in ctx.sent[0]
    assert cog.limits.check(ASH.id) is None
