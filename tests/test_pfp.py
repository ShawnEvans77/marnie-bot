'''!pfp, and profile pictures in the AI commands.'''

import asyncio
from types import SimpleNamespace

import pytest

from src.constants.output import persona
from src.utils.ask import one_member, pictures_asked_for
from .ai_fakes import (
    ALL_COMMANDS, ASH, GARY, MARNIE, OTHER, UNAVAILABLE, FakeAskCtx, color_of, image_chat, make_cog,
    message, person, picture, picture_call, response, run, tool_names, view_call,
)
from .fakes import FakeAttachment, FakeCtx, avatar


# !pfp

def pfp(marnie, query=None, **options):
    ctx = FakeCtx(SimpleNamespace(members=[ASH, GARY]), ASH, **options)
    asyncio.run(marnie.bot.get_command("pfp")(ctx, query=query))
    ((text, sent),) = ctx.calls
    return text, sent.get("embed")


@pytest.mark.parametrize("query, name", [
    (None, "Ash"), ("gary", "Gary"), ("GAR", "Gary"), ("<@2>", "Gary"), ("@gary", "Gary"),
])
def test_pfp_shows_yours_or_someone_elses(marnie, query, name):
    text, embed = pfp(marnie, query)

    assert text is None
    assert embed.description == f"**{name}**'s profile picture"
    assert embed.image.url == "https://cdn.discordapp.com/avatars/1/snom.png?size=1024"


def test_pfp_of_nobody_says_so(marnie):
    assert pfp(marnie, "riley") == ("i couldn't find anybody named \"riley\"... check their spelling?", None)


def test_pfp_without_embeds_is_a_link(marnie):
    assert pfp(marnie, embed_links=False) == ("https://cdn.discordapp.com/avatars/1/snom.png?size=1024", None)


# Which pictures are sent right away

@pytest.mark.parametrize("text, expected", [
    ("what is my profile picture?", [ASH]),
    ("RATE MY PFP", [ASH]),
    ("how's my new discord avatar", [ASH]),
    ("what's your pfp?", [MARNIE]),
    ("describe <@2>'s profile pic", [GARY]),
    ("whose pfp is better, <@2> or <@3>?", [GARY, OTHER]),
    ("is my pfp better than <@2>'s?", [ASH, GARY]),
    ("<@2> says my pfp is ugly, is he right?", [ASH]),
    ("is my pfp better than your pfp?", [ASH, MARNIE]),
    # The tool is for these, because it isn't clear who they mean, or the picture can't be seen anymore.
    ("what's gary's pfp?", []),
    ("what's my friend's pfp?", []),
    ("did you like my old pfp?", []),
    ("who is <@2>?", []),
    ("what's a pfpx?", []),
    ("", []),
    (None, []),
])
def test_pictures_are_only_sent_when_its_clear_whose(text, expected):
    assert pictures_asked_for(text, [GARY, OTHER], ASH, MARNIE) == expected


@pytest.mark.parametrize("name", ALL_COMMANDS)
def test_your_own_picture_is_sent_right_away(name):
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx(history=[message(GARY, "hi")])

    run(cog, ctx, name, "what is my profile picture?")

    assert ctx.sent == ["ok"]
    (call,) = messages.calls
    label, image, prompt = call["messages"][0]["content"]
    assert label["text"] == "ash's profile picture:"
    assert color_of(image) == "red"
    assert "what is my profile picture?" in prompt["text"]
    assert persona.profile_pictures in call["system"]


def test_a_small_still_picture_is_downloaded():
    dancer = person(5, "Dancer")
    dancer.display_avatar = avatar(picture(), animated=True)
    cog, _ = make_cog(response("ok"))

    run(cog, FakeAskCtx(author=dancer), "ask", "rate my pfp")

    assert dancer.display_avatar._state.downloads == ["https://cdn.discordapp.com/avatars/1/a_snom.png?size=512"]


@pytest.mark.parametrize("name", ["ask", "settle"])
def test_two_pictures_can_be_compared(name):
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx(mentions=[GARY, OTHER], history=[message(GARY, "hi")])

    run(cog, ctx, name, "is my pfp better than <@2>'s?")

    content = messages.calls[0]["messages"][0]["content"]
    assert [color_of(block) for block in content if block["type"] == "image"] == ["red", "blue"]


def test_only_so_many_pictures_are_sent():
    cog, messages = make_cog(response("ok"))

    run(cog, FakeAskCtx(mentions=[GARY, OTHER, ASH]), "ask", "whose pfp is best, <@2>, <@3>, or <@1>?")

    content = messages.calls[0]["messages"][0]["content"]
    assert [block["type"] for block in content].count("image") == 2
    assert content[-2]["text"] == "ash's profile picture: it wasn't sent, so you haven't seen it."


def test_your_picture_leaves_room_for_an_image_in_the_chat():
    cog, messages = make_cog([view_call(2), response("ok")])

    run(cog, FakeAskCtx(history=image_chat()), "ask", "would the image above be good as my pfp?")

    assert color_of(messages.calls[0]["messages"][0]["content"][1]) == "red"
    assert color_of(result_of(messages)["content"][0]) == "blue"


def test_your_picture_can_be_compared_with_someone_named():
    cog, messages = make_cog([picture_call("gary"), response("ok")])

    run(cog, FakeAskCtx(), "ask", "is my pfp better than gary's?")

    assert color_of(messages.calls[0]["messages"][0]["content"][1]) == "red"
    assert color_of(result_of(messages)["content"][1]) == "blue"


def test_an_attached_image_goes_before_a_profile_picture():
    cog, messages = make_cog(response("ok"))

    run(cog, FakeAskCtx(attachments=[FakeAttachment(1, picture("blue"))]), "explain", "is this better than my pfp?")

    label, image, own_label, own, _ = messages.calls[0]["messages"][0]["content"]
    assert label["text"] == "image sent by ash:" and color_of(image) == "blue"
    assert own_label["text"] == "ash's profile picture:" and color_of(own) == "red"
    assert "never guess" in persona.profile_pictures and persona.profile_pictures in messages.calls[0]["system"]
    assert tool_names(messages.calls[0]) == ["look_up_members"]


def test_a_picture_that_wont_download_does_not_stop_the_answer():
    unlucky = person(5, "Unlucky")
    unlucky.display_avatar = avatar(UNAVAILABLE)
    cog, messages = make_cog(response("ok"))
    ctx = FakeAskCtx(author=unlucky)

    run(cog, ctx, "ask", "rate my pfp")

    assert ctx.sent == ["ok"]
    assert messages.calls[0]["messages"][0]["content"][0]["text"] == "unlucky's profile picture: it couldn't be opened, so you can't see it."


def test_in_dms_only_your_picture_and_hers_can_be_seen():
    cog, messages = make_cog([picture_call("gary"), picture_call("marnie"), response("ok")])
    ctx = FakeAskCtx(mentions=[GARY])
    ctx.guild = None

    run(cog, ctx, "ask", "what's <@2>'s pfp?")

    assert ctx.sent == ["ok"]
    assert isinstance(messages.calls[0]["messages"][0]["content"], str)
    refused, shown = (messages.calls[2]["messages"][index]["content"][0] for index in (2, 4))
    assert refused["is_error"] and "username: gary" not in refused["content"]
    assert shown["content"][0]["text"] == "marnie's profile picture:"


# The tool

def result_of(messages, call=1) -> dict:
    (result,) = messages.calls[call]["messages"][-1]["content"]
    return result


@pytest.mark.parametrize("name", ["gary", "2", "@Gary", "gar"])
def test_claude_can_look_at_a_profile_picture(name):
    cog, messages = make_cog([picture_call(name), response("It's Blue")])
    ctx = FakeAskCtx()

    run(cog, ctx, "ask", "what's gary's pfp?")

    assert ctx.sent == ["it's blue"]
    assert persona.view_profile_picture in messages.calls[0]["system"]
    result = result_of(messages)
    label, image = result["content"]
    assert "is_error" not in result and result["tool_use_id"] == "call_1"
    assert label["text"] == "gary's profile picture:" and color_of(image) == "blue"


@pytest.mark.parametrize("name", ["ar", "nobody", ""])
def test_an_unclear_name_gets_people_to_pick_from(name):
    cog, messages = make_cog([picture_call(name), picture_call("2"), response("ok")])
    ctx = FakeAskCtx()
    ctx.guild.members.append(person(6, "Mark"))

    run(cog, ctx, "explain", "what's that person's pfp?")

    assert ctx.sent == ["ok"]
    result = result_of(messages)
    assert result["is_error"] and result["content"].startswith(persona.which_person)
    assert "id: 2" in result["content"] and "id: 6" in result["content"]
    # Asking about nobody didn't use up the one image.
    assert color_of(result_of(messages, 2)["content"][1]) == "blue"


def test_a_name_without_text_gets_an_error_back():
    cog, messages = make_cog([picture_call(None), response("ok")])

    run(cog, FakeAskCtx(), "ask", "what's gary's pfp?")

    assert result_of(messages) == {"type": "tool_result", "tool_use_id": "call_1", "is_error": True, "content": "use view_profile_picture with a name"}


def test_profile_pictures_and_chat_images_share_one_limit():
    calls = view_call(1)
    calls.content.append(picture_call("gary", "call_2").content[1])
    cog, messages = make_cog([calls, response("ok")])

    run(cog, FakeAskCtx(history=image_chat()), "explain", "which is better?")

    opened, refused = messages.calls[1]["messages"][2]["content"]
    assert "is_error" not in opened
    assert refused["is_error"] and refused["content"] == persona.image_limit.format(limit=1)


def test_a_picture_the_tool_cant_download_gets_an_error_back():
    unlucky = person(5, "Unlucky")
    unlucky.display_avatar = avatar(UNAVAILABLE)
    cog, messages = make_cog([picture_call("unlucky"), response("ok")])
    ctx = FakeAskCtx()
    ctx.guild.members.append(unlucky)

    run(cog, ctx, "ask", "what's unlucky's pfp?")

    assert ctx.sent == ["ok"]
    assert result_of(messages)["is_error"] and "couldn't be opened" in result_of(messages)["content"]


def test_a_plain_review_cant_see_profile_pictures():
    cog, messages = make_cog(response("ok"))

    run(cog, FakeAskCtx(history=[message(GARY, "hi")]), "review")

    assert "view_profile_picture" not in tool_names(messages.calls[0])
    assert "profile picture" not in messages.calls[0]["system"]


def test_a_whole_name_counts_for_more_than_a_part():
    dasher, twin = person(7, "Dasher"), person(8, "Gary")

    assert one_member([dasher, ASH], "ash") is ASH
    assert one_member([dasher, GARY], "ash") is dasher
    assert one_member([GARY, twin], "gary") is None
    assert one_member([GARY, twin], "8") is twin
