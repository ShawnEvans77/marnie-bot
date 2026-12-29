import asyncio
from types import SimpleNamespace

import discord

from src.bot import help_menu
from src.constants.output import help as h
from .fakes import FakeCtx
from src.constants.api import claude


class FakeResponse:
    def __init__(self):
        self.edits = []

    async def edit_message(self, **kwargs):
        self.edits.append(kwargs)


class FakeMessage:
    def __init__(self):
        self.edits = []

    async def edit(self, **kwargs):
        self.edits.append(kwargs)


def documented_commands() -> list[str]:
    return [usage.split(" ")[0] for page in h.pages for _, usage, _ in page["commands"]]


def test_every_command_is_documented_exactly_once(marnie):
    real_commands = sorted(command.name for command in marnie.bot.commands if command.name != "help")

    assert sorted(documented_commands()) == real_commands


def test_embeds_fit_discord_limits():
    embeds = help_menu.build_embeds("!", "https://example.com/avatar.png")

    assert len(embeds) == len(h.pages) == 3

    for number, embed in enumerate(embeds, start=1):
        assert len(embed.title) <= 256
        assert len(embed.description) <= 4096
        assert 1 <= len(embed.fields) <= 25
        assert all(len(field.name) <= 256 and 1 <= len(field.value) <= 1024 for field in embed.fields)
        assert len(embed) <= 6000
        assert embed.footer.text.startswith(f"page {number}/3")
        assert embed.color.value == 0xff76aa
        assert embed.thumbnail.url == "https://example.com/avatar.png"


def test_embed_fields_show_the_prefix_and_usage():
    first_page = help_menu.build_embeds("!")[0]

    assert first_page.fields[0].name == "📖 !dt {query}"
    assert first_page.thumbnail.url is None


def test_text_pages_fit_in_discord_messages():
    texts = help_menu.build_text_pages("!")

    assert len(texts) == 4
    assert all(len(text) <= 2000 for text in texts)
    assert "* !**dt** {query} - " in texts[0]
    # The Pokemon page is too long for one message, so it's split between two commands.
    assert texts[1].startswith("* !**")
    assert "* !**wtp** - " in texts[2]
    assert "* !**ask** {question} - " in texts[3]


def test_buttons_flip_pages_and_switch_off_at_the_ends():
    async def scenario():
        menu = help_menu.HelpMenu(help_menu.build_embeds("!"))
        assert (menu.previous_page.disabled, menu.next_page.disabled, menu.page_number.label) == (True, False, "page 1/3")
        assert menu.page_number.disabled is True

        forward = SimpleNamespace(response=FakeResponse())
        await menu.next_page.callback(forward)
        assert forward.response.edits == [{"embed": menu.embeds[1], "view": menu}]
        assert (menu.previous_page.disabled, menu.next_page.disabled, menu.page_number.label) == (False, False, "page 2/3")

        back = SimpleNamespace(response=FakeResponse())
        await menu.previous_page.callback(back)
        assert back.response.edits == [{"embed": menu.embeds[0], "view": menu}]
        assert (menu.previous_page.disabled, menu.next_page.disabled, menu.page_number.label) == (True, False, "page 1/3")

        # A stray press past either end stays on a real page.
        await menu.show_page(SimpleNamespace(response=FakeResponse()), 99)
        assert menu.page == 2
        assert (menu.previous_page.disabled, menu.next_page.disabled, menu.page_number.label) == (False, True, "page 3/3")
        await menu.show_page(SimpleNamespace(response=FakeResponse()), -5)
        assert menu.page == 0

        menu.stop()

    asyncio.run(scenario())


def test_buttons_grey_out_on_timeout():
    async def scenario():
        menu = help_menu.HelpMenu(help_menu.build_embeds("!"))
        menu.message = FakeMessage()

        await menu.on_timeout()

        assert all(button.disabled for button in menu.children)
        assert menu.message.edits == [{"view": menu}]
        menu.stop()

    asyncio.run(scenario())


def test_help_command_sends_the_menu(marnie):
    async def scenario():
        ctx = FakeCtx(embed_links=True, reply=FakeMessage())
        await marnie.bot.get_command("help")(ctx)

        assert len(ctx.calls) == 1
        content, kwargs = ctx.calls[0]
        menu = kwargs["view"]
        assert content is None
        assert isinstance(menu, help_menu.HelpMenu)
        assert kwargs["embed"] is menu.embeds[0]
        assert isinstance(menu.message, FakeMessage)
        assert isinstance(kwargs["embed"], discord.Embed)
        menu.stop()

    asyncio.run(scenario())


def test_help_command_falls_back_to_text_without_embed_permission(marnie):
    async def scenario():
        ctx = FakeCtx(embed_links=False, reply=FakeMessage())
        await marnie.bot.get_command("help")(ctx)

        assert [content for content, _ in ctx.calls] == help_menu.build_text_pages("!")
        assert all(kwargs == {} for _, kwargs in ctx.calls)

    asyncio.run(scenario())


def test_wait_a_minute_is_still_true():
    '''The menu says "wait a minute" in words, so unlike the other limits it isn't filled in from the settings.'''

    assert claude.shared_cooldown_seconds == 60
