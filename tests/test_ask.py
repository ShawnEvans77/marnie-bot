'''The AI commands: their answers, limits, refunds, and what each one asks Claude.'''

import asyncio
import subprocess
import sys
import threading
from types import SimpleNamespace

import anthropic
import pytest

from src.bot.cogs.ask import REPLY_PING, Ask, answer_text, error_message, length_for
from src.constants.api import claude
from src.constants.output import persona
from .ai_fakes import (
    ALL_COMMANDS, ASH, BOT, FORBIDDEN, GARY, OTHER, UNAVAILABLE, Clock, FakeAskCtx, is_reply, lookup_call,
    make_cog, message, prompt_of, reply_to, response, run, tool_names, unreadable,
)


def test_a_requested_length_replaces_the_usual_one():
    assert length_for("review", None) == persona.lengths["review"]

    for mode in persona.lengths:
        usual = length_for(mode, "hi")
        assert length_for(mode, "hi, in 0 sentences") == usual
        assert length_for(mode, "hi, in 40 sentences") == usual
        assert "exactly 3 sentences" in length_for(mode, "in 3 sentences")
        assert "exactly 1 sentence," in length_for(mode, "in one sentence")


@pytest.mark.parametrize("name", ALL_COMMANDS)
def test_every_ai_command_listens_to_a_requested_length(name):
    cog, messages = make_cog(response("ok"))
    original = message(GARY, "eevee is best", 7)
    ctx = FakeAskCtx(history=[message(ASH, "a"), message(GARY, "b"), original], reference=reply_to(original))

    run(cog, ctx, name, "is gary right? in 2 sentences")

    prompt = prompt_of(messages)
    assert prompt.endswith(length_for(name, "in 2 sentences"))
    assert "exactly 2 sentences" in prompt
    assert persona.lengths[name] not in prompt


def test_a_length_alone_is_not_a_question():
    for name, usual in (("review", persona.review_instructions), ("settle", persona.settle_instructions)):
        cog, messages = make_cog(response("ok"))
        ctx = FakeAskCtx(history=[message(ASH, "a"), message(GARY, "b")])
        run(cog, ctx, name, "in 2 sentences")

        prompt = prompt_of(messages)
        assert prompt.startswith(usual)
        assert "exactly 2 sentences" in prompt


def test_a_question_for_review_is_only_answered():
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx(history=[message(ASH, "a"), message(GARY, "b")])
    run(cog, ctx, "review", "who was the funniest?")

    prompt = prompt_of(messages)
    assert prompt.startswith("ash asked you something about the recent chat")
    assert persona.review_instructions not in prompt
    assert prompt.endswith(persona.lengths["review_question"])


@pytest.mark.parametrize("name, query", [
    ("settle", None), ("settle", "is ash right?"), ("review", None), ("review", "is ash's link any good?"),
])
def test_settle_and_review_check_links_used_as_proof(name, query):
    cog, messages = make_cog(response("ok"))

    run(cog, FakeAskCtx(history=[message(ASH, "a"), message(GARY, "b")]), name, query)

    assert prompt_of(messages).count(persona.sources) == 1


def test_chat_commands_explain_the_reply_quotes():
    for name, query in (("settle", None), ("settle", "is ash right?"), ("review", None)):
        cog, messages = make_cog(response("ok"))
        ctx = FakeAskCtx(history=[message(ASH, "a"), message(GARY, "b")])
        run(cog, ctx, name, query)
        assert persona.chat_note in prompt_of(messages)


def test_answer_text_skips_thinking_and_refusals():
    assert answer_text(response("Hi")) == "Hi"
    assert answer_text(response("", stop_reason="refusal")) is None


@pytest.mark.parametrize("text, expected", [
    ("john must mean ash.\n<reply>\nAsh wins\n</reply>", "Ash wins"),
    ("thinking <reply>cut off", "cut off"),
    ("<reply>done</reply> that should do it", "done"),
    ("<reply></reply>", None),
])
def test_answer_text_only_sends_the_reply(text, expected):
    assert answer_text(response(text)) == expected


def test_ask_sends_marnies_answer_in_lowercase():
    cog, messages = make_cog(response("The Sky Is Blue Because Of Rayleigh Scattering <3"))
    ctx = FakeAskCtx()

    run(cog, ctx, "ask", "why is the sky blue?")

    assert ctx.sent == ["the sky is blue because of rayleigh scattering <3"]
    call = messages.calls[0]
    assert call["model"] == claude.model
    assert call["fallbacks"] == "default"
    assert persona.lengths["ask"] in call["messages"][0]["content"]
    assert persona.lengths["explain"] not in call["messages"][0]["content"]


def test_explain_asks_for_more_detail():
    cog, messages = make_cog(response("ok"))
    run(cog, FakeAskCtx(), "explain", "how do magnets work?")
    assert persona.lengths["explain"] in prompt_of(messages)


def test_cooldown_stops_a_second_explain():
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx()

    run(cog, ctx, "explain", "one")
    run(cog, ctx, "explain", "two")

    assert len(messages.calls) == 1
    assert ctx.sent[-1].startswith("slow down")


def test_ask_never_waits_and_never_makes_others_wait():
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx()

    for name in ("ask", "ask", "explain", "ask"):
        run(cog, ctx, name, "hi")

    assert ctx.sent == ["ok"] * 4
    assert cog.limits["questions"].user_counts[ASH.id] == 4


def test_a_failed_ask_leaves_the_cooldown_of_other_commands():
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx()

    run(cog, ctx, "explain", "hi")
    messages.reply = RuntimeError("boom")
    run(cog, ctx, "ask", "hi")
    run(cog, ctx, "explain", "hi")

    assert len(messages.calls) == 2
    assert ctx.sent[-1].startswith("slow down")


def test_other_ai_commands_share_one_cooldown():
    cog, messages = make_cog(response("ok"))
    clock = Clock()
    for limits in cog.limits.values():
        limits.clock = clock
    ctx = FakeAskCtx(history=[message(ASH, "a"), message(GARY, "b")])

    run(cog, ctx, "explain", "hi")
    run(cog, ctx, "settle")
    assert len(messages.calls) == 1
    assert ctx.sent[-1] == "slow down... try again in 1 minute"

    clock.now = 59
    run(cog, ctx, "review")
    assert len(messages.calls) == 1
    assert ctx.sent[-1] == "slow down... try again in 1 second"

    clock.now = 60
    run(cog, ctx, "review")
    assert len(messages.calls) == 2

    clock.now = 120
    run(cog, ctx, "explain", "hi")
    assert len(messages.calls) == 3


def test_cooldown_is_per_person():
    cog, messages = make_cog(response("ok"))
    run(cog, FakeAskCtx(), "explain", "hi")
    run(cog, FakeAskCtx(author=GARY), "explain", "hi")
    assert len(messages.calls) == 2


def ask_many(cog, ctx, name, times):
    for number in range(times):
        cog.limits["questions"].last_used.clear()  # Skips the cooldown.
        run(cog, ctx, name, f"question {number}")


def test_explain_has_its_own_limit_inside_the_shared_one():
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx()

    ask_many(cog, ctx, "explain", 6)
    assert len(messages.calls) == 3
    assert ctx.sent[-1] == "you've used all 3 of your ``!explain`` uses for today. you've still got ``!ask``, though"

    ask_many(cog, ctx, "ask", 18)
    assert len(messages.calls) == 20
    assert ctx.sent[-1] == "you've used all 20 of your questions for today. try again tomorrow"


def test_ask_can_use_up_the_questions_before_explain():
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx()

    ask_many(cog, ctx, "ask", 20)
    ask_many(cog, ctx, "explain", 1)

    assert len(messages.calls) == 20
    assert ctx.sent[-1].startswith("you've used all 20 of your questions")


def test_failed_explains_are_given_back():
    cog, messages = make_cog(RuntimeError("boom"))
    ask_many(cog, FakeAskCtx(), "explain", 6)
    assert len(messages.calls) == 6


def test_failed_call_is_refunded():
    cog, _ = make_cog(RuntimeError("boom"))
    ctx = FakeAskCtx()

    run(cog, ctx, "ask", "hi")

    assert ctx.sent == ["something went wrong on my end... try again in a bit?"]
    assert cog.limits["questions"].total_count == 0
    assert is_reply(ctx.options[0])


def api_error(kind, message="no"):
    '''One of the library's own errors, made without a real request.'''

    if issubclass(kind, anthropic.APIConnectionError):
        return kind(request=SimpleNamespace())
    status = getattr(kind, "status_code", 500)
    return kind(message, response=SimpleNamespace(request=None, status_code=status, headers={}), body=None)


@pytest.mark.parametrize("error, says", [
    (api_error(anthropic.AuthenticationError), "my api key isn't working"),
    (api_error(anthropic.PaymentRequiredError), "out of question money"),
    (api_error(anthropic.BadRequestError, "Your credit balance is too low"), "out of question money"),
    (api_error(anthropic.RateLimitError, "This would go over your monthly spend limit"), "out of question money"),
    (api_error(anthropic.RateLimitError), "too many questions at once"),
    (api_error(anthropic.APIConnectionError), "can't reach my brain"),
    (api_error(anthropic.APITimeoutError), "can't reach my brain"),
    (api_error(anthropic.InternalServerError), "can't reach my brain"),
    (api_error(anthropic.BadRequestError), "something went wrong on my end"),
    (RuntimeError("boom"), "something went wrong on my end"),
])
def test_each_api_error_says_what_is_wrong(error, says):
    cog, _ = make_cog(error)
    ctx = FakeAskCtx()

    run(cog, ctx, "ask", "hi")

    assert says in error_message(error)
    assert ctx.sent == [error_message(error)]
    assert cog.limits["questions"].total_count == 0


def test_malformed_lookup_is_never_sent_but_costs_a_use():
    cog, messages = make_cog(response("<reply>ash is", stop_reason="schema_enforcement_failed"))
    ctx = FakeAskCtx()

    run(cog, ctx, "ask", "who is ash?")

    assert len(messages.calls) == 1
    assert ctx.sent == ["something went wrong on my end... try again in a bit?"]
    assert cog.limits["questions"].total_count == 1


@pytest.mark.parametrize("details, category", [
    (SimpleNamespace(category="reasoning_extraction"), "reasoning_extraction"),
    (None, "None"),
])
def test_refusal_logs_its_category_but_not_the_question(caplog, details, category):
    refused = response("", stop_reason="refusal")
    refused.stop_details = details
    cog, _ = make_cog(refused)
    ctx = FakeAskCtx()

    run(cog, ctx, "ask", "my secret question")

    assert ctx.sent == ["i'd rather not answer that one, sorry"]
    assert f"ask refused, category: {category}" in caplog.text
    assert "secret" not in caplog.text


def test_answer_replies_to_the_asker_and_pings_only_them():
    cog, _ = make_cog(response("ok"))
    ctx = FakeAskCtx()

    run(cog, ctx, "ask", "hi")

    assert ctx.sent == ["ok"]
    assert is_reply(ctx.options[0])
    mentions = REPLY_PING.to_dict()
    assert mentions["replied_user"] is True
    assert mentions["parse"] == []


def test_long_answer_replies_with_its_first_piece_only():
    cog, _ = make_cog(response(("word " * 500 + "\n\n") * 2))
    ctx = FakeAskCtx()

    run(cog, ctx, "ask", "hi")

    assert len(ctx.sent) > 1
    assert is_reply(ctx.options[0])
    for options in ctx.options[1:]:
        assert "reference" not in options
        assert options["allowed_mentions"].to_dict()["parse"] == []


def test_refusals_and_usage_messages_reply_too():
    cog, _ = make_cog(response("ok"))
    ctx = FakeAskCtx()

    run(cog, ctx, "explain")
    run(cog, ctx, "explain", "one")
    run(cog, ctx, "explain", "two")

    assert ctx.sent[0].startswith("ask me something")
    assert ctx.sent[-1].startswith("slow down")
    assert all(is_reply(options) for options in ctx.options)


def test_ask_without_key_says_so(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    cog = Ask(bot=None)
    ctx = FakeAskCtx()

    run(cog, ctx, "ask", "hi")

    assert "api key" in ctx.sent[0]


def test_settle_between_asker_and_one_tagged_person():
    cog, messages = make_cog(response("Gary Wins"))
    history = [message(ASH, "fire beats grass"), message(GARY, "water beats fire though")]
    ctx = FakeAskCtx(mentions=[GARY], history=history)

    run(cog, ctx, "settle", "<@2>")

    assert ctx.sent == ["gary wins"]
    prompt = prompt_of(messages)
    assert "ash: fire beats grass\ngary: water beats fire though" in prompt


def test_settle_with_nobody_tagged_reads_everyone():
    cog, messages = make_cog(response("Brock Is Right"))
    history = [message(ASH, "fire beats grass"), message(OTHER, "rock beats fire"), message(BOT, "beep")]
    ctx = FakeAskCtx(history=history)

    run(cog, ctx, "settle")

    assert ctx.sent == ["brock is right"]
    call = messages.calls[0]
    prompt = call["messages"][0]["content"]
    assert "ash: fire beats grass\nbrock: rock beats fire" in prompt
    assert "beep" not in prompt
    assert "focus on" not in prompt
    assert persona.lengths["settle"] in call["messages"][0]["content"]
    assert call["max_tokens"] == claude.max_tokens["settle"]


def test_settle_with_tags_focuses_on_them():
    cog, messages = make_cog(response("ok"))
    history = [message(ASH, "fire beats grass"), message(OTHER, "who cares"), message(GARY, "water beats fire")]
    ctx = FakeAskCtx(mentions=[ASH, GARY], history=history)

    run(cog, ctx, "settle", "<@1> <@2>")

    prompt = prompt_of(messages)
    assert "focus on the argument between ash and gary" in prompt
    assert "who cares" not in prompt


def test_settle_with_one_person_talking_is_refunded():
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx(history=[message(ASH, "hello?"), message(ASH, "anyone?")])

    run(cog, ctx, "settle")

    assert not messages.calls
    assert "nothing to settle" in ctx.sent[0]
    assert cog.limits["settles"].check(ASH.id) is None


def test_settle_has_its_own_limits():
    cog, messages = make_cog(response("ok"))
    clock = Clock()
    for limits in cog.limits.values():
        limits.clock = clock
    history = [message(ASH, "a"), message(GARY, "b")]
    ctx = FakeAskCtx(history=history)

    run(cog, ctx, "settle")
    run(cog, ctx, "settle")
    assert len(messages.calls) == 1
    assert ctx.sent[-1] == "slow down... try again in 1 minute"

    # Using up the day's settles still leaves questions.
    cog.limits["settles"].user_counts[ASH.id] = claude.limits["settles"]["per_user"]
    run(cog, ctx, "ask", "still allowed?")
    assert len(messages.calls) == 2


def test_settle_daily_limit_message():
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx(history=[message(ASH, "a"), message(GARY, "b")])
    cog.limits["settles"].user_counts[ASH.id] = claude.limits["settles"]["per_user"]
    cog.limits["settles"].day = cog.limits["settles"].today()

    run(cog, ctx, "settle")

    assert not messages.calls
    assert ctx.sent == [f"you've used all {claude.limits['settles']['per_user']} of your settles for today. try again tomorrow"]


def test_review_reads_the_chat():
    cog, messages = make_cog(response("Solid Chat, 7/10"))
    ctx = FakeAskCtx(history=[message(ASH, "good morning"), message(GARY, "!dt eevee"), message(OTHER, "morning!")])

    run(cog, ctx, "review")

    assert ctx.sent == ["solid chat, 7/10"]
    call = messages.calls[0]
    prompt = call["messages"][0]["content"]
    assert "review the recent chat" in prompt
    assert "ash: good morning\nbrock: morning!" in prompt
    assert persona.lengths["review"] in call["messages"][0]["content"]


def test_review_with_empty_chat_is_refunded():
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx(history=[message(BOT, "beep")])

    run(cog, ctx, "review")

    assert not messages.calls
    assert "nothing here" in ctx.sent[0]
    assert cog.limits["reviews"].check(ASH.id) is None


@pytest.mark.parametrize("name, group", [("settle", "settles"), ("review", "reviews")])
@pytest.mark.parametrize("error, says", [
    (FORBIDDEN, "not allowed to read"),
    (UNAVAILABLE, "couldn't read the chat right now"),
    (ConnectionResetError(), "couldn't read the chat right now"),
])
def test_a_chat_that_cant_be_read_is_refunded(name, group, error, says):
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx()
    ctx.channel.history = unreadable(error)

    run(cog, ctx, name)

    assert not messages.calls
    assert says in ctx.sent[0]
    assert cog.limits[group].check(ASH.id) is None


def test_review_cooldown_is_one_minute():
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx(history=[message(GARY, "hi")])

    run(cog, ctx, "review")
    run(cog, ctx, "review")

    assert len(messages.calls) == 1
    assert ctx.sent[-1] == "slow down... try again in 1 minute"


def test_comment_on_a_replied_message():
    cog, messages = make_cog(response("Hot Take But Fair"))
    original = message(GARY, "eevee is the best starter", 7)
    ctx = FakeAskCtx(history=[original], reference=reply_to(original))

    run(cog, ctx, "comment")

    assert ctx.sent == ["hot take but fair"]
    call = messages.calls[0]
    prompt = call["messages"][0]["content"]
    assert "gary: eevee is the best starter" in prompt
    assert "also said" not in prompt
    assert persona.lengths["comment"] in call["messages"][0]["content"]


def test_comment_passes_the_question_along():
    cog, messages = make_cog(response("ok"))
    original = message(GARY, "eevee is the best starter", 7)
    ctx = FakeAskCtx(history=[original], reference=reply_to(original))

    run(cog, ctx, "comment", "is he right?")

    assert "ash also said: is he right?" in prompt_of(messages)


def test_comment_fetches_an_uncached_message():
    cog, messages = make_cog(response("ok"))
    original = message(GARY, "fetched", 7)
    ctx = FakeAskCtx(history=[original], reference=SimpleNamespace(resolved=None, message_id=7), stored=[original])

    run(cog, ctx, "comment")

    assert "gary: fetched" in prompt_of(messages)


def test_comment_without_a_reply_explains_usage():
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx()

    run(cog, ctx, "comment")

    assert not messages.calls
    assert "reply to a message" in ctx.sent[0]
    assert cog.limits["questions"].check(ASH.id) is None


def test_comment_on_a_deleted_message_explains_usage():
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx(reference=SimpleNamespace(resolved=None, message_id=404))

    run(cog, ctx, "comment")

    assert not messages.calls
    assert "reply to a message" in ctx.sent[0]


def test_comment_on_a_message_without_words():
    cog, messages = make_cog(response("ok"))
    original = message(GARY, "", 7)
    ctx = FakeAskCtx(history=[original], reference=reply_to(original))

    run(cog, ctx, "comment")

    assert not messages.calls
    assert "no words" in ctx.sent[0]


def test_settle_without_both_talking_is_refunded():
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx(mentions=[GARY], history=[message(ASH, "hi")])

    run(cog, ctx, "settle", "<@2>")

    assert not messages.calls
    assert "nothing to settle" in ctx.sent[0]
    assert cog.limits["settles"].check(ASH.id) is None


def test_settle_with_a_description_sends_it_with_members_and_chat():
    cog, messages = make_cog(response("Gary Is Right"))
    history = [message(ASH, "he muted me again"), message(OTHER, "lmao")]
    ctx = FakeAskCtx(author=OTHER, history=history)
    query = "Ash keeps getting muted by Gary. Ash thinks this is unjust. Is Ash right?"

    run(cog, ctx, "settle", query)

    assert ctx.sent == ["gary is right"]
    prompt = prompt_of(messages)
    assert f"<request>\n{query}\n</request>" in prompt
    assert "<members>\nash\ngary\nbrock\n</members>" in prompt
    assert "<chat>\nash: he muted me again\nbrock: lmao\n</chat>" in prompt
    assert "brock asked you to settle" in prompt
    assert "pinged in the request" not in prompt
    assert "{" not in prompt


def test_settle_with_a_description_works_in_a_quiet_channel():
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx()

    run(cog, ctx, "settle", "ash {says} gary cheated")

    assert ctx.sent == ["ok"]
    assert "ash {says} gary cheated" in prompt_of(messages)
    assert "nobody has talked here recently" in prompt_of(messages)


def test_settle_with_pings_and_words_names_the_pinged_people():
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx(author=OTHER, mentions=[GARY, ASH], history=[message(OTHER, "hi")])

    run(cog, ctx, "settle", "<@1> keeps getting muted by <@2>, is that fair?")

    prompt = prompt_of(messages)
    assert "@ash keeps getting muted by @gary, is that fair?" in prompt
    assert "the people pinged in the request are ash and gary." in prompt
    assert "brock: hi" in prompt


def test_settle_with_plain_names_leaves_the_matching_to_claude():
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx(history=[message(ASH, "a"), message(GARY, "b")])

    run(cog, ctx, "settle", "ash gary")

    assert "<request>\nash gary\n</request>" in prompt_of(messages)


def test_settle_as_a_reply_does_not_count_the_replied_person_as_pinged():
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx(mentions=[GARY], history=[message(ASH, "a"), message(OTHER, "b")])

    run(cog, ctx, "settle")

    assert "ash: a\nbrock: b" in prompt_of(messages)


@pytest.mark.parametrize("name, group", [("settle", "settles"), ("review", "reviews")])
def test_long_text_is_turned_down_for_free(name, group):
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx(history=[message(ASH, "a"), message(GARY, "b")])

    run(cog, ctx, name, "a" * (claude.max_question_length + 1))

    assert not messages.calls
    assert "that's a lot" in ctx.sent[0]
    assert cog.limits[group].check(ASH.id) is None


def test_review_passes_the_request_along():
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx(mentions=[GARY], history=[message(GARY, "knock knock")])

    run(cog, ctx, "review", "was <@2> funny?")

    prompt = prompt_of(messages)
    assert "<request>\nwas @gary funny?\n</request>" in prompt
    assert "<members>" in prompt
    assert "never mean, even if the request asks" in prompt
    assert "gary: knock knock" in prompt


def test_review_without_text_has_no_request():
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx(history=[message(GARY, "hi")])

    run(cog, ctx, "review")

    assert "<request>" not in prompt_of(messages)
    assert "<members>" not in prompt_of(messages)


def test_times_in_an_answer_become_discord_timestamps():
    cog, _ = make_cog(response("It Starts At <time>2026-01-01 09:00</time>. In HTML: `<time>2026-01-01 09:00</time>`"))
    ctx = FakeAskCtx()
    run(cog, ctx, "ask", "when's the raid?")

    assert ctx.sent == ["it starts at <t:1767276000:t>. in html: `<time>2026-01-01 09:00</time>`"]


def test_token_use_is_logged_without_the_question(caplog):
    cog, _ = make_cog(response("ok"))
    with caplog.at_level("INFO", logger="src"):
        run(cog, FakeAskCtx(history=[message(GARY, "secret chat")]), "ask", "secret question")

    assert "ask used 1200 input and 80 output tokens" in caplog.text
    assert "secret" not in caplog.text


def test_ask_can_look_someone_up():
    call = lookup_call("gary")
    cog, messages = make_cog([call, response("Gary's Id Is 2")])
    ctx = FakeAskCtx()

    run(cog, ctx, "ask", "what's gary's id?")

    assert ctx.sent == ["gary's id is 2"]
    first, second = messages.calls
    assert first["tools"][0]["name"] == "look_up_members"
    assert "tool_choice" not in first
    assert len(first["messages"]) == 1
    assert second["messages"][1] == {"role": "assistant", "content": call.content}
    assert second["messages"][2]["content"] == [{
        "type": "tool_result", "tool_use_id": "call_1",
        "content": "matching members:\nshown as: Gary, username: gary, id: 2",
    }]


def test_lookups_stop_at_the_limit():
    cog, messages = make_cog([lookup_call("a")] * claude.max_lookups + [response("Ok")])
    ctx = FakeAskCtx()

    run(cog, ctx, "ask", "who?")

    assert ctx.sent == ["ok"]
    assert len(messages.calls) == claude.max_lookups + 1
    assert messages.calls[-1]["tool_choice"] == {"type": "none"}
    assert "tool_choice" not in messages.calls[-2]


def test_a_wrong_lookup_gets_an_error_back():
    cog, messages = make_cog([lookup_call("a", tool="ban_members"), response("ok")])

    run(cog, FakeAskCtx(), "ask", "who?")

    assert messages.calls[1]["messages"][2]["content"][0]["is_error"] is True


def test_no_lookup_in_dms():
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx()
    ctx.guild = None

    run(cog, ctx, "ask", "hi")

    assert tool_names(messages.calls[0]) == ["view_profile_picture"]
    assert "look_up_members" not in messages.calls[0]["system"]


def test_an_answer_cut_off_before_it_began_is_not_posted(caplog):
    cog, _ = make_cog(response("Draft: maybe say something about clouds", stop_reason="max_tokens"))
    ctx = FakeAskCtx()

    run(cog, ctx, "ask", "why is the sky blue?")

    assert ctx.sent == ["something went wrong on my end... try again in a bit?"]
    assert cog.limits["questions"].check(ASH.id, "ask") is None  # The use was given back.
    assert "why is the sky blue" not in caplog.text


def test_an_answer_cut_off_partway_is_still_posted():
    cog, _ = make_cog(response("Draft <reply>Because Light", stop_reason="max_tokens"))
    ctx = FakeAskCtx()

    run(cog, ctx, "ask", "why is the sky blue?")

    assert ctx.sent == ["because light..."]


def test_client_is_made_once_in_the_background(monkeypatch):
    threads = []

    def make_client():
        threads.append(threading.current_thread())
        return SimpleNamespace()

    monkeypatch.setenv("ANTHROPIC_API_KEY", "fake")
    monkeypatch.setattr("src.bot.cogs.ask.make_client", make_client)
    cog = Ask(bot=None)

    async def scenario():
        await asyncio.gather(cog.on_ready(), cog.get_client(), cog.get_client())

    asyncio.run(scenario())

    assert cog.client is not None
    assert len(threads) == 1 and threads[0] is not threading.main_thread()


def test_starting_up_does_not_load_the_slow_claude_library():
    code = "import sys, src.bot.marnie; sys.exit('anthropic' in sys.modules)"

    assert subprocess.run([sys.executable, "-c", code]).returncode == 0


def test_every_ai_command_has_all_of_its_settings():
    names = {command.name for command in Ask(bot=None).get_commands()}
    # A !review that asks something is answered differently, so it has a few settings of its own.
    kinds = names | {"review_question"}

    assert names == set(ALL_COMMANDS)
    assert set(claude.groups) == set(claude.max_tokens) == names
    assert set(claude.groups.values()) == set(claude.limits)
    assert set(claude.command_limits) <= names and claude.no_cooldown <= names
    assert set(claude.max_images) == set(persona.lengths) == set(persona.most_sentences) == kinds

    # !comment never needs a question to go with an image, and only !settle and !review tell a post from a photo.
    assert set(persona.only_an_image) == names - {"comment"}
    assert set(persona.only_a_post) == {"settle", "review"}
