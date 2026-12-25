from discord.ext import commands
from .. import compare_embed, dex_embed, ds_embed, ms_embed
from ..helpers import send_text
from ...utils import compare, dex, dexsearch, game_lists, learn, lookups, movesearch
import discord, asyncio, io, aiohttp

NO_MENTIONS = discord.AllowedMentions.none()


async def lookup(function, *args):
    '''Runs a PokeAPI lookup in a worker thread, so the bot keeps answering everyone else
    while it waits for PokeAPI.'''

    return await asyncio.to_thread(function, *args)


class Pokedex(commands.Cog):
    '''Pokemon lookups: !dt, !dex, !compare, !weak, !learn, !ds, !ms, sprites, and art.'''

    def __init__(self, bot: commands.Bot):
        self.session = None

    async def cog_unload(self):
        if self.session is not None:
            await self.session.close()

    async def download(self, url: str) -> bytes:
        '''Downloads a picture. Every download shares one session, made on the first one.'''

        if self.session is None:
            self.session = aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15))

        async with self.session.get(url) as response:
            response.raise_for_status()
            return await response.read()

    async def send_picture(self, ctx, answer, shiny: bool = False):
        '''Downloads and sends a fetched picture, or sends Marnie's message if there was no picture.'''

        if isinstance(answer, str):
            await ctx.send(answer)
            return

        url, pokemon = answer

        try:
            picture = await self.download(url)
        except (aiohttp.ClientError, asyncio.TimeoutError):
            await ctx.send("sorry, i couldn't download that picture right now... try again in a bit?")
            return

        await ctx.send(file=discord.File(io.BytesIO(picture), f"{'shiny-' if shiny else ''}{pokemon}.png"))

    @commands.command()
    async def dt(self, ctx, *, query: str = None):
        if query is not None:
            await send_text(ctx, await lookup(lookups.fetcher.dt, query))
        else:
            await ctx.send("how can i do ``!dt`` on **nothing**?\n\nyou have to send a query to ``!dt``, silly!\n\nremember, if you wanna use ``!dt``, you type !dt then a Pokemon, Pokemon move, Pokemon ability, or item. for example: ``!dt morpeko``.")

    @commands.command()
    async def dex(self, ctx, *, query: str = None):
        if query is None:
            await ctx.send("how can i do ``!dex`` on **nothing**?\n\nyou have to send a query to ``!dex``, silly!\n\nremember, if you wanna use ``!dex``, you type !dex then a Pokemon, Pokemon move, Pokemon ability, or item. for example: ``!dex morpeko``.")
            return

        if not ctx.channel.permissions_for(ctx.me).embed_links:
            await send_text(ctx, await lookup(lookups.fetcher.dt, query))
            return

        entry = await lookup(lookups.fetcher.dex, query)

        if isinstance(entry, str):
            await send_text(ctx, entry)
        else:
            await ctx.send(entry.note, embed=dex_embed.build_embed(entry))
            for other in entry.also: await ctx.send(embed=dex_embed.build_embed(other))

    async def draw_both(self, entries: tuple[dex.DexEntry, dex.DexEntry]) -> bytes | None:
        '''Draws two Pokemon side by side. Returns None if either has no picture or it can't be
        downloaded, since !compare is still useful without it.'''

        urls = [dex.picture_url(entry.data) for entry in entries]
        if not all(urls): return None

        try:
            pictures = await asyncio.gather(*(self.download(url) for url in urls))
            return await asyncio.to_thread(compare.draw, *pictures, compare_embed.colors(*entries))
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, ValueError):
            return None

    @commands.command(name="compare")
    async def compare_pokemon(self, ctx, *, query: str = None):
        if query is None:
            await ctx.send("how can i compare **nothing**?\n\nyou have to send two pokemon to ``!compare``, silly!\n\nremember, if you wanna use ``!compare``, you type ``!compare`` then two pokemon, split with a comma. for example: ``!compare garchomp, dragonite``.")
            return

        names = compare.split_names(query)

        if len(names) != 2:
            count = "only **one**" if len(names) == 1 else f"**{len(names)}**"
            await ctx.send(f"i compare **two** pokemon at a time, but you sent {count}... split them with a comma, like ``!compare garchomp, dragonite``!")
            return

        entries = await lookup(lookups.fetcher.compare, *names)

        if isinstance(entries, str):
            await ctx.send(entries, allowed_mentions=NO_MENTIONS)
            return

        note = "\n".join(entry.note for entry in entries if entry.note) or None
        permissions = ctx.channel.permissions_for(ctx.me)

        if not permissions.embed_links:
            await send_text(ctx, "\n\n".join(part for part in (note, compare_embed.build_text(*entries)) if part))
            return

        picture = await self.draw_both(entries) if permissions.attach_files else None
        files = {"file": discord.File(io.BytesIO(picture), compare_embed.PICTURE_NAME)} if picture else {}
        await ctx.send(note, embed=compare_embed.build_embed(*entries, picture=picture is not None), allowed_mentions=NO_MENTIONS, **files)

    @commands.command()
    async def weak(self, ctx, *, query: str = None):
        split_char = ',' if ',' in (query or "") else '/'
        names = [name for name in (query or "").split(split_char) if name.strip()]

        if names:
            await ctx.send(await lookup(lookups.weaker.weak, *names))
        else:
            await ctx.send("how can i do ``!weak`` on **nothing**?\n\nyou have to send a type or a pokemon to ``!weak``, silly!\n\nremember, if you wanna use the ``!weak`` command, you type ``!weak`` then a type combo or a pokemon. for instance, you could type ``!weak morpeko``, or you could type ``!weak fire/flying``.")

    @commands.command()
    async def learn(self, ctx, *, query: str = None):
        if query is not None:
            await ctx.send(await asyncio.to_thread(learn.learn, query))
        else:
            await ctx.send("how can i tell you what a pokemon learns if you **don't tell me** the pokemon?\n\nremember, if you wanna use ``!learn``, you type ``!learn`` then a pokemon and some moves, split with commas. for example: ``!learn pikachu, surf``. you can put a gen first too, like ``!learn gen4, pikachu, surf``.")

    @commands.command()
    async def ds(self, ctx, *, query: str = None):
        '''Searches for Pokemon like Showdown's /dexsearch.'''

        if query is None:
            await ctx.send("what pokemon do you want me to **search** for, silly?\n\nremember, if you wanna use ``!ds``, you type ``!ds`` then what you're looking for, split with commas. for example: ``!ds fire, ou`` or ``!ds water, spe > 100``. add ``all`` and i'll send you every result!")
            return

        await self.search(ctx, query, dexsearch.dexsearch, ds_embed)

    @commands.command()
    async def ms(self, ctx, *, query: str = None):
        '''Searches for moves like Showdown's /movesearch.'''

        if query is None:
            await ctx.send("what moves do you want me to **search** for, silly?\n\nremember, if you wanna use ``!ms``, you type ``!ms`` then what you're looking for, split with commas. for example: ``!ms fire, bp > 100`` or ``!ms garchomp, physical``. add ``all`` and i'll send you every result!")
            return

        await self.search(ctx, query, movesearch.movesearch, ms_embed)

    async def search(self, ctx, query: str, find, look):
        '''Runs a !ds or !ms search and sends what it finds. find does the search, and look is the module
        with its embeds. Long lists are cut short. "all" shows every result: in a DM it's sent right
        there, and in a server it's sent to the person's DMs.'''

        try:
            result = await asyncio.to_thread(find, query)
        except dexsearch.SearchError as error:
            await ctx.send(str(error), allowed_mentions=NO_MENTIONS)
            return

        in_dm = ctx.guild is None

        if result.show_all and not in_dm:
            try:
                for embed in look.build_embeds(query, result, full=True, in_dm=True):
                    await ctx.author.send(embed=embed)
            except discord.Forbidden:
                await ctx.send("i tried to dm you, but i couldn't... can you open your dms for me? <3")
                return
            await ctx.send("ok cutie i dmed your query! <3")
            return

        if not in_dm and not ctx.channel.permissions_for(ctx.me).embed_links:
            await ctx.send(look.build_text(query, result, in_dm), allowed_mentions=NO_MENTIONS)
            return

        for embed in look.build_embeds(query, result, full=result.show_all, in_dm=in_dm):
            await ctx.send(embed=embed)

    @commands.command()
    async def randmon(self, ctx):
        await ctx.send(await lookup(lookups.fetcher.dt, str(game_lists.pokemon.randmon())))

    @commands.command()
    async def sprite(self, ctx, *, query: str = None):
        if query is not None:
            await self.send_picture(ctx, await lookup(lookups.fetcher.sprite, query, False))
        else:
            await ctx.send("how can i find a sprite **without knowing** the pokemon to find a sprite for?\n\nremember, if you wanna use the ``!sprite`` command, you type ``!sprite`` then the name of the Pokemon whose sprite you want. for example, ``!sprite pikachu``.")

    @commands.command()
    async def shiny(self, ctx, *, query: str = None):
        if query is not None:
            await self.send_picture(ctx, await lookup(lookups.fetcher.sprite, query, True), shiny=True)
        else:
            await ctx.send("how can i find a shiny sprite **without knowing** the pokemon to find a sprite for?\n\nremember, if you wanna use the ``!shiny`` command, you type ``!shiny`` then the name of the Pokemon whose shiny sprite you want. for example, ``!shiny goodra``.")

    @commands.command()
    async def randsprite(self, ctx):
        await self.send_picture(ctx, await lookup(lookups.fetcher.sprite, str(game_lists.pokemon.randmon()), False))

    @commands.command()
    async def art(self, ctx, *, query: str = None):
        if query is not None:
            await self.send_picture(ctx, await lookup(lookups.fetcher.art, query))
        else:
            await ctx.send("how can i find art **without knowing** the pokemon to find art for?\n\nremember, if you wanna use the ``!art`` command, you type ``!art`` then the name of the Pokemon whose art you want. for example, ``!art morpeko``.")

    @commands.command()
    async def randart(self, ctx):
        await self.send_picture(ctx, await lookup(lookups.fetcher.art, str(game_lists.pokemon.randmon())))
