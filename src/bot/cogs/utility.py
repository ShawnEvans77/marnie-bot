from discord.ext import commands
from .. import help_menu
from ..helpers import display_name, find_member, find_user, send_text
from ...constants.output import command
from ...utils.text import duration, shorten
import random, datetime


class Utility(commands.Cog):
    '''General commands: !help, !pick, !id, and !uptime.'''

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.started_at = datetime.datetime.now(datetime.UTC)

    @commands.command()
    async def uptime(self, ctx):
        online_for = duration((datetime.datetime.now(datetime.UTC) - self.started_at).total_seconds())
        started = int(self.started_at.timestamp())

        await ctx.send(f"i've been online for **{online_for}**! i was last turned on <t:{started}:f>.")

    @commands.command(name="help")
    async def help_(self, ctx):
        if not ctx.channel.permissions_for(ctx.me).embed_links:
            for text_page in help_menu.build_text_pages(command.prefix):
                await ctx.send(text_page)
            return

        avatar_url = self.bot.user.display_avatar.url if self.bot.user is not None else None
        menu = help_menu.HelpMenu(help_menu.build_embeds(command.prefix, avatar_url))
        menu.message = await ctx.send(embed=menu.embeds[0], view=menu)

    @commands.command()
    async def pick(self, ctx, *, query: str = None):
        options = [option.strip() for option in (query or "").split(",") if option.strip()]

        if options:
            await send_text(ctx, f"i randomly selected: {random.choice(options)}")
        else:
            await ctx.send("how can i ``!pick`` from **no options**?\n\nremember, if you wanna use the ``!pick`` command, you type a set of comma separated values after ``!pick``. for example: ``!pick socks, shoes``")

    def shared_users(self, person) -> list:
        '''Everyone who is in a server with both this person and Marnie. In a DM, nobody else can be looked up.'''

        shared = {member.id for guild in person.mutual_guilds for member in guild.members}
        return [user for user in self.bot.users if user.id in shared]

    @commands.command(name="id")
    async def id_(self, ctx, *, query: str = None):
        if query is None:
            await ctx.send(f"your discord id is ``{ctx.author.id}``.")
            return

        user = find_member(ctx.guild, query) if ctx.guild is not None else find_user(self.shared_users(ctx.author), query)
        if user is None:
            await ctx.send(f"i couldn't find anybody named \"{shorten(query)}\"... check their spelling?")
            return

        await ctx.send(f"**{display_name(user)}**'s discord id is ``{user.id}``.")
