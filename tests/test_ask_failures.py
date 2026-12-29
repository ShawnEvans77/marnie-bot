'''What the AI commands do when Discord, an image, or Claude's answer fails.'''

from types import SimpleNamespace

import anthropic
import discord
import pytest

from src.bot.cogs.ask import CANT_REPLY, SOMETHING_WRONG, make_client
from src.constants.api import claude
from src.constants.output import persona
from .ai_fakes import (
    ALL_COMMANDS, ASH, GARY, FORBIDDEN, FakeAskCtx, image_chat, is_reply, lookup_call, make_cog, make_link_cog,
    message, picture, prompt_of, reply_to, response, run, view_call,
)
from .fakes import X_LINK, FakeAttachment, x_post


class NoReplyCtx(FakeAskCtx):
    '''A channel that turns down replies with this error code, like one whose history Marnie can't read.'''

    code = CANT_REPLY

    async def send(self, content=None, **options):
        if options.get("reference") is not None:
            raise discord.HTTPException(SimpleNamespace(status=400, reason="Bad Request"), {"code": self.code, "message": "no"})
        return await super().send(content, **options)


def pings(options) -> dict:
    return options["allowed_mentions"].to_dict()


def test_an_answer_is_sent_with_a_ping_where_she_cant_reply():
    cog, _ = make_cog(response("Hi @everyone <@2>"))
    ctx = NoReplyCtx()

    run(cog, ctx, "ask", "hi")

    assert ctx.sent == ["<@1> hi @everyone <@2>"]
    assert pings(ctx.options[0])["parse"] == []
    assert pings(ctx.options[0])["users"] == [ASH.id]


def test_a_full_message_with_a_ping_still_fits():
    cog, _ = make_cog(response("a" * 2000))
    ctx = NoReplyCtx()

    run(cog, ctx, "ask", "hi")

    assert "".join(ctx.sent).replace(" ", "") == "<@1>" + "a" * 2000
    assert all(len(text) <= 2000 for text in ctx.sent)
    assert pings(ctx.options[0])["users"] == [ASH.id]
    for options in ctx.options[1:]:
        assert pings(options)["parse"] == [] and "users" not in pings(options)


def test_other_errors_while_replying_are_not_hidden():
    cog, _ = make_cog(response("ok"))
    ctx = NoReplyCtx()
    ctx.code = 50035

    with pytest.raises(discord.HTTPException):
        run(cog, ctx, "ask", "hi")

    assert ctx.sent == []


@pytest.mark.parametrize("name", ALL_COMMANDS)
def test_a_failed_typing_indicator_gives_the_use_back(name, caplog):
    class BrokenTyping:
        async def __aenter__(self):
            raise FORBIDDEN

        async def __aexit__(self, *args):
            return False

    cog, messages = make_cog(response("ok"))
    original = message(GARY, "secret chat", 7)
    ctx = FakeAskCtx(history=[message(ASH, "a"), original], reference=reply_to(original))
    ctx.typing = BrokenTyping

    run(cog, ctx, name, "secret question?")

    assert not messages.calls
    assert ctx.sent == [SOMETHING_WRONG]
    assert cog.limits[claude.groups[name]].total_count == 0
    assert f"{name} failed" in caplog.text
    assert "secret" not in caplog.text


@pytest.mark.parametrize("text, stop_reason", [
    ("", "end_turn"),
    ("<reply>\n</reply>", "end_turn"),
    ("a draft <reply>", "max_tokens"),
    ("a draft", "max_tokens"),
])
def test_an_empty_answer_still_costs_a_use(text, stop_reason, caplog):
    cog, _ = make_cog(response(text, stop_reason))
    ctx = FakeAskCtx()

    run(cog, ctx, "explain", "secret question?")

    assert ctx.sent == [SOMETHING_WRONG]
    assert is_reply(ctx.options[0])
    assert cog.limits["questions"].user_counts[ASH.id] == 1
    assert cog.limits["questions"].total_count == 1
    assert f"explain got no answer to post, stop reason: {stop_reason}" in caplog.text
    assert "secret" not in caplog.text and "draft" not in caplog.text


def test_nobody_can_use_up_everyones_day_with_empty_answers():
    cog, messages = make_cog(response("<reply></reply>"))
    for _ in range(claude.limits["questions"]["per_user"] + 5):
        run(cog, FakeAskCtx(), "ask", "reply with nothing")
    assert len(messages.calls) == claude.limits["questions"]["per_user"]

    ctx = FakeAskCtx(author=GARY)
    messages.reply = response("ok")
    run(cog, ctx, "ask", "hi")
    assert ctx.sent == ["ok"]


def test_an_error_after_a_paid_lookup_still_costs_a_use():
    cog, messages = make_cog(lookup_call("gary"))
    create = messages.create

    async def fail_second(**options):
        if messages.calls:
            raise RuntimeError("no")
        return await create(**options)

    messages.create = fail_second
    ctx = FakeAskCtx()
    run(cog, ctx, "ask", "who's gary?")

    assert ctx.sent == [SOMETHING_WRONG]
    assert cog.limits["questions"].user_counts[ASH.id] == cog.limits["questions"].total_count == 1


def test_a_refusal_still_costs_a_use():
    cog, _ = make_cog(response("", "refusal"))
    ctx = FakeAskCtx()

    run(cog, ctx, "ask", "hi")

    assert ctx.sent == ["i'd rather not answer that one, sorry"]
    assert cog.limits["questions"].total_count == 1


def image_results(messages) -> list:
    '''Whether each image Claude asked for was opened, across the whole conversation.'''

    turns = messages.calls[-1]["messages"][2::2]
    return [not result.get("is_error", False) for turn in turns for result in turn["content"]]


def test_a_wrong_image_number_leaves_the_allowance():
    cog, messages = make_cog([view_call(9), view_call(2), response("ok")])
    run(cog, FakeAskCtx(history=image_chat()), "explain", "what's that?")

    assert claude.max_images["explain"] == 1
    assert image_results(messages) == [False, True]


def test_an_image_that_fails_uses_up_the_allowance():
    broken = message(GARY, "", 1, attachments=[FakeAttachment(1, FORBIDDEN)])
    fine = message(GARY, "", 2, attachments=[FakeAttachment(2, picture())])
    cog, messages = make_cog([view_call(1), view_call(2), response("ok")])

    run(cog, FakeAskCtx(history=[broken, fine]), "explain", "what's that?")

    assert image_results(messages) == [False, False]
    assert fine.attachments[0].reads == 0


def test_the_client_gives_up_before_the_librarys_own_limit(monkeypatch):
    monkeypatch.setattr(anthropic, "AsyncAnthropic", lambda **options: options)
    options = make_client()

    assert options["max_retries"] == claude.max_retries
    assert options["timeout"].read == claude.request_seconds
    assert options["timeout"].connect == claude.connect_seconds


@pytest.mark.parametrize("name", ["ask", "explain"])
@pytest.mark.parametrize("typed", ["in 2 sentences", "answer please", "answer this in 2 sentences"])
def test_any_words_with_an_image_are_kept_as_they_are(name, typed):
    cog, messages = make_cog(response("ok"))

    run(cog, FakeAskCtx(attachments=[FakeAttachment(1, picture())]), name, typed)

    prompt = prompt_of(messages)[-1]["text"]
    assert prompt.startswith(f"{typed}\n\n")
    assert ("exactly 2 sentences" in prompt) == ("2 sentences" in typed)


@pytest.mark.parametrize("name", ["ask", "explain"])
def test_an_image_with_only_a_link_gets_the_usual_question(name):
    cog, messages = make_link_cog(response("ok"))
    ctx = FakeAskCtx(content=f"!{name} {X_LINK}", embeds=[x_post()], attachments=[FakeAttachment(1, picture())])

    run(cog, ctx, name, X_LINK)

    assert prompt_of(messages)[-1]["text"].startswith(f"{persona.only_an_image[name]} {X_LINK} [link preview")
