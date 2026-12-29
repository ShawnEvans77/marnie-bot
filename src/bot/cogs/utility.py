from discord.ext import commands
from .. import help_menu
from ..helpers import find_member, find_user, safe_name, send_text
from ...constants.output import command
from ...utils.text import duration, shorten
import discord, random, datetime


class Utility(commands.Cog):
    '''General commands: !help, !pick, !id, !pfp, and !uptime.'''

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.started_at = datetime.datetime.now(datetime.UTC)

    @commands.command()
    async def uptime(self, ctx):
        online_for = duration((datetime.datetime.now(datetime.UTC) - self.started_at).total_seconds())
        started = int(self.started_at.timestamp())

        await ctx.send(f"i've been up for **{online_for}**, since <t:{started}:f>.")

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
            await send_text(ctx, f"i'm goin' with {random.choice(options)}")
        else:
            await ctx.send("how can i ``!pick`` from **no options**? give me a few, split with commas, like ``!pick socks, shoes``.")

    def shared_users(self, person) -> list:
        '''Everyone who is in a server with both this person and Marnie. In a DM, nobody else can be looked up.'''

        shared = {member.id for guild in person.mutual_guilds for member in guild.members}
        return [user for user in self.bot.users if user.id in shared]

    @commands.command(name="id")
    async def id_(self, ctx, *, query: str = None):
        if query is None:
            await ctx.send(f"your discord id is ``{ctx.author.id}``.")
            return

        user = await self.find_person(ctx, query)
        if user is not None:
            await ctx.send(f"**{safe_name(user)}**'s discord id is ``{user.id}``.")

    @commands.command()
    async def pfp(self, ctx, *, query: str = None):
        user = ctx.author if query is None else await self.find_person(ctx, query)
        if user is None:
            return

        # The one they use in this server, if they have one. Animated ones stay animated.
        url = user.display_avatar.with_size(1024).url
        if not ctx.channel.permissions_for(ctx.me).embed_links:
            await ctx.send(url)
            return

        await ctx.send(embed=discord.Embed(description=f"**{safe_name(user)}**'s profile picture").set_image(url=url))

    async def find_person(self, ctx, query: str):
        '''The person a command names by ping, username, or nickname. If there's nobody like that, she says so
        and this is None.'''

        user = find_member(ctx.guild, query) if ctx.guild is not None else find_user(self.shared_users(ctx.author), query)
        if user is None:
            await ctx.send(f"i couldn't find anybody named \"{shorten(query)}\"... check their spelling?")
        return user
