'''Images in the AI commands: attached, replied to, or opened from the chat.'''

from types import SimpleNamespace

import pytest

from src.constants.api import claude
from src.constants.output import persona
from .ai_fakes import (
    ALL_COMMANDS, ASH, GARY, UNAVAILABLE, FakeAskCtx, chat_text, color_of, image_chat, make_cog, message,
    picture, prompt_of, reply_to, replying, response, run, tool_names, view_call,
)
from .fakes import FakeAttachment


@pytest.mark.parametrize("name", ALL_COMMANDS)
def test_an_attached_image_is_sent_right_away(name):
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx(attachments=[FakeAttachment(1, picture())])

    run(cog, ctx, name, "is this real?")

    assert ctx.sent == ["ok"]
    label, image, prompt = messages.calls[0]["messages"][0]["content"]
    assert label["text"] == "image sent by ash:"
    assert color_of(image) == "red"
    assert "is this real?" in prompt["text"]
    assert persona.images in messages.calls[0]["system"]
    assert "view_image" not in tool_names(messages.calls[0])


@pytest.mark.parametrize("name", ALL_COMMANDS)
def test_an_image_in_the_replied_message_is_sent_right_away(name):
    cog, messages = make_cog(response("ok"))
    original = message(GARY, "", 7, attachments=[FakeAttachment(1, picture())])
    ctx = FakeAskCtx(history=[original], reference=reply_to(original))

    run(cog, ctx, name)

    assert ctx.sent == ["ok"]
    label, image, prompt = messages.calls[0]["messages"][0]["content"]
    assert label["text"] == "[image 1] sent by gary:"
    assert color_of(image) == "red"
    assert "gary: [image 1]" in prompt["text"]
    assert "view_image" not in tool_names(messages.calls[0])


@pytest.mark.parametrize("name, text, expected", [
    ("ask", None, "what's this?"),
    ("explain", "<@2>", "what's this? @gary"),
    ("settle", "in 2 sentences", "settle the argument in the image. in 2 sentences"),
    ("settle", None, "settle the argument in the image."),
    ("settle", "<@2>", "settle the argument in the image. @gary"),
    ("review", None, "review the image, with a score out of 10."),
])
def test_an_image_alone_is_enough(name, text, expected):
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx(mentions=[GARY], attachments=[FakeAttachment(1, picture())])

    run(cog, ctx, name, text)

    assert ctx.sent == ["ok"]
    assert expected in messages.calls[0]["messages"][0]["content"][-1]["text"]


def test_words_with_an_image_are_the_question():
    cog, messages = make_cog(response("ok"))

    run(cog, FakeAskCtx(attachments=[FakeAttachment(1, picture())]), "ask", "answer this please")

    assert messages.calls[0]["messages"][0]["content"][-1]["text"].startswith("answer this please\n\n")


@pytest.mark.parametrize("name", ["ask", "comment"])
def test_a_broken_image_does_not_hide_the_words_with_it(name):
    cog, messages = make_cog(response("ok"))
    original = message(GARY, "snom evolves at level 20", 7, attachments=[FakeAttachment(1, b"broken")])
    ctx = FakeAskCtx(history=[original], reference=reply_to(original))

    run(cog, ctx, name, "is this true?")

    assert ctx.sent == ["ok"]
    note, prompt = messages.calls[0]["messages"][0]["content"]
    assert note["text"] == "[image 1] sent by gary: it couldn't be opened, so you can't see it."
    assert "gary: snom evolves at level 20" in prompt["text"]


def test_a_broken_image_alone_in_the_replied_message_is_refunded():
    cog, messages = make_cog(response("ok"))
    original = message(GARY, "", 7, attachments=[FakeAttachment(1, b"broken")])
    ctx = FakeAskCtx(history=[original], reference=reply_to(original))

    run(cog, ctx, "comment")

    assert not messages.calls and "is it broken?" in ctx.sent[0]
    assert cog.limits["questions"].total_count == 0


def test_one_broken_image_does_not_stop_the_others():
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx(attachments=[FakeAttachment(1, b"broken"), FakeAttachment(2, picture("blue"))])

    run(cog, ctx, "review", "which is better?")

    assert ctx.sent == ["ok"]
    note, label, image, _ = messages.calls[0]["messages"][0]["content"]
    assert "couldn't be opened" in note["text"]
    assert color_of(image) == "blue"


def test_only_so_many_images_are_sent():
    pictures = [FakeAttachment(number, picture()) for number in range(3)]
    cog, messages = make_cog(response("ok"))

    run(cog, FakeAskCtx(attachments=pictures), "ask", "which is best?")
    run(cog, FakeAskCtx(attachments=pictures), "review", "which is best?")

    for call, sent in zip(messages.calls, (1, 2)):
        content = call["messages"][0]["content"]
        assert [block["type"] for block in content].count("image") == sent
        assert f"{3 - sent} more of the images they sent were left out" in content[-2]["text"]
    assert [image.reads for image in pictures] == [2, 1, 0]


def test_comment_looks_at_the_message_before_its_own_image():
    cog, messages = make_cog(response("ok"))
    original = message(GARY, "my snom", 7, attachments=[FakeAttachment(1, picture("red"))])
    ctx = FakeAskCtx(history=[original], reference=reply_to(original), attachments=[FakeAttachment(2, picture("blue"))])

    run(cog, ctx, "comment")

    assert color_of(messages.calls[0]["messages"][0]["content"][1]) == "red"


@pytest.mark.parametrize("name", ALL_COMMANDS)
def test_other_files_are_turned_down_for_free(name):
    cog, messages = make_cog(response("ok"))
    original = message(GARY, "hi", 7)
    ctx = FakeAskCtx(history=[original], reference=reply_to(original), attachments=[FakeAttachment(1, content_type="video/mp4")])

    run(cog, ctx, name)

    assert not messages.calls
    assert "i can only look at png" in ctx.sent[0]


def test_comment_without_a_reply_or_an_image_says_what_to_do():
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx()

    run(cog, ctx, "comment")

    assert not messages.calls
    assert "or attach an image" in ctx.sent[0]
    assert not any(limits.total_count for limits in cog.limits.values())


@pytest.mark.parametrize("attachment, says", [
    (FakeAttachment(1, b"not an image"), "is it broken?"),
    (FakeAttachment(1, picture(), size=claude.image_max_bytes + 1), "too big"),
    (FakeAttachment(1, UNAVAILABLE), "couldn't download"),
    (FakeAttachment(1, TimeoutError()), "couldn't download"),
])
def test_an_image_that_cant_be_used_is_refunded(attachment, says):
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx(attachments=[attachment])

    run(cog, ctx, "explain", "what's this?")

    assert not messages.calls
    assert says in ctx.sent[0]
    assert cog.limits["questions"].total_count == 0
    assert cog.limits["questions"].seconds_left(ASH.id) == 0


def test_claude_can_open_an_image_from_the_chat():
    chat = image_chat()
    cog, messages = make_cog([view_call(2), response("It's Blue")])
    ctx = FakeAskCtx(history=chat)

    run(cog, ctx, "ask", "what color is the image above?")

    assert ctx.sent == ["it's blue"]
    first, second = messages.calls
    assert "] gary: look [image 1]\n[6:59 am] brock: [image 2]\n</chat>" in first["messages"][0]["content"]
    assert tool_names(first) == ["look_up_members", "view_image", "view_profile_picture"]
    assert persona.view_image in first["system"]
    (result,) = second["messages"][2]["content"]
    assert result["tool_use_id"] == "call_1" and "is_error" not in result
    assert color_of(result["content"][0]) == "blue"
    assert chat[0].attachments[0].reads == 0


def test_images_can_be_opened_in_dms():
    cog, messages = make_cog([view_call(1), response("ok")])
    ctx = FakeAskCtx(history=image_chat())
    ctx.guild = None

    run(cog, ctx, "ask", "what's that?")

    assert ctx.sent == ["ok"]
    assert tool_names(messages.calls[0]) == ["view_image", "view_profile_picture"]


@pytest.mark.parametrize("name, opened", [("ask", 1), ("review", 2)])
def test_claude_can_only_open_so_many_images(name, opened):
    chat = [message(GARY, "", number, attachments=[FakeAttachment(number, picture())]) for number in (1, 2, 3)]
    calls = view_call(1)
    calls.content += [view_call(2, "call_2").content[1], view_call(3, "call_3").content[1]]
    cog, messages = make_cog([calls, response("ok")])

    run(cog, FakeAskCtx(history=chat), name, "which is best?")

    results = messages.calls[1]["messages"][2]["content"]
    assert [result.get("is_error", False) for result in results] == [False] * opened + [True] * (3 - opened)
    assert sum(item.attachments[0].reads for item in chat) == opened


@pytest.mark.parametrize("number", [9, "1", None])
def test_a_wrong_image_number_gets_an_error_back(number):
    cog, messages = make_cog([view_call(number), response("ok")])
    ctx = FakeAskCtx(history=image_chat())

    run(cog, ctx, "ask", "what's that?")

    assert ctx.sent == ["ok"]
    assert messages.calls[1]["messages"][2]["content"][0]["is_error"] is True


def test_a_broken_image_in_the_chat_does_not_stop_the_answer():
    chat = [message(GARY, "", 1, attachments=[FakeAttachment(1, b"broken")])]
    cog, messages = make_cog([view_call(1), response("Can't See It")])
    ctx = FakeAskCtx(history=chat)

    run(cog, ctx, "ask", "what's that?")

    assert ctx.sent == ["can't see it"]
    assert messages.calls[1]["messages"][2]["content"][0]["is_error"] is True


def test_a_plain_review_knows_about_images_but_cant_open_them():
    cog, messages = make_cog(response("ok"))

    run(cog, FakeAskCtx(history=image_chat()), "review")

    assert "gary: look [image 1]" in prompt_of(messages) and persona.images in messages.calls[0]["system"]
    assert tool_names(messages.calls[0]) == ["look_up_members"]


def test_a_chat_without_images_costs_nothing_extra():
    cog, messages = make_cog(response("ok"))

    run(cog, FakeAskCtx(history=[message(GARY, "hi")]), "ask", "hi")

    assert tool_names(messages.calls[0]) == ["look_up_members", "view_profile_picture"]
    assert persona.images not in messages.calls[0]["system"]


def test_reply_quotes_and_forwards_show_images():
    original = message(GARY, "", 1, attachments=[FakeAttachment(1)])
    forward = message(ASH, "", 2)
    forward.message_snapshots = [SimpleNamespace(attachments=[FakeAttachment(2)])]
    chat = [replying(ASH, "lmao", original), forward]

    assert chat_text(chat, "!", 8000, 400) == 'ash (replying to gary: "[image]"): lmao\nash: [image 1]'
