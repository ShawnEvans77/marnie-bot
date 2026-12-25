# marnie

[![Tests](https://github.com/ShawnEvans77/marnie-bot/actions/workflows/tests.yml/badge.svg)](https://github.com/ShawnEvans77/marnie-bot/actions/workflows/tests.yml)

Marnie is a Discord bot for people who love Pokemon! I called her Marnie because who wouldn't want to be a part of Team Yell?

If you have a Discord Server based around Pokemon Showdown and you want a bot emulating that site's commands, Marnie is the bot for you!

I try to keep her online as much as I can!

## Installation

**The easiest way is her website: [marnie-bot.onrender.com](https://marnie-bot.onrender.com).** Press **Add to Discord**, pick your server, and you're done. You can also see if she's online and look through all of her commands there, or try a few on her own team.

[<img src="docs/website.webp" alt="Marnie's website, with an Add to Discord button and a card showing that she's online" width="100%">](https://marnie-bot.onrender.com)

<img src="docs/demo.webp" alt="The website's demo, where Marnie answers !dt grimmsnarl in a Discord-style chat next to six Pokemon to pick from" width="100%">

If you'd rather skip the website, [this link adds her to your server directly](https://discord.com/oauth2/authorize?client_id=1455036822014001168&permissions=117760&integration_type=0&scope=bot). If you want her in direct messages, send a message to her. This is her profile and tag.

<img src="https://i.imgur.com/iTYDXwZ.png"></img>

### Hosting her yourself

If you desire to self-host and customize her to your liking, first get the code:

```
git clone https://github.com/ShawnEvans77/marnie-bot.git
cd marnie-bot
```

Next, make a bot in the [Discord Developer Portal](https://discord.com/developers/applications) and turn on its Server Members and Message Content intents. Put its token in a file named .env:

```
DISCORD_ENV=your-discord-bot-token
```

.env is obviously .gitignore'd by default. Do not commit your API tokens to GitHub!

Then run her with Docker:

```
docker build -t marnie .
docker run --env-file .env -p 8080:8080 marnie
```

If you would prefer not to use Docker, you may do:

```
pip install -r requirements.txt
py -m app.main
```

If you would like to run the program's tests, do:

```
pip install -r requirements-dev.txt
python -m pytest
```

Some of the tests make real requests to PokeAPI. To skip those, do `python -m pytest -m "not network"`. GitHub runs all of them, plus the website's tests, on every push.

### AI answers (!ask, !explain, !comment, !settle, !review)

These commands use the Claude API. To turn them on, add your Anthropic API key to .env next to your Discord token:

```
ANTHROPIC_API_KEY=sk-ant-...
```

Without a key, Marnie still runs; these commands just say she isn't set up yet. You can get a key at platform.claude.com. Buy prepaid credits and leave auto-reload off, so the most she can ever spend is what you loaded. The model, answer lengths, and spending limits are in src/constants/api/claude.py, and her personality is in src/constants/output/persona.py.

In a server, all five commands can look up members when an answer depends on who someone is. A lookup sends their usernames, nicknames, ids, join dates, and account creation dates to the Claude API. Every question also sends the name, username, and id of the person asking.

!ask, !explain, and !comment also read up to 20 messages from the hour before, so a follow-up like "what about 32 bit?" makes sense. If you reply to a message, she reads that message and the chat around it instead, so you can reply to one of her old answers to pick it back up. Those messages are sent to the Claude API with the question. If she isn't allowed to read the channel's history, she answers without it.

You can change her language by editing language.py. View all supported languages [here](https://pokeapi.co/api/v2/language). Marnie's default language is the Queen's English.
## Usage
Commands are typed in this form:

```
!command query
```

Where command is the name of the command and query is your query. For example, if I wanted her to tell me the weaknesses of the fire type, I would do:

```
!weak fire
```

Note that not all commands will use a query. Some commands, like muted and randmon, can be invoked by simply typing `!muted` or `!randmon`.

Marnie implements [fuzzy string matching](https://en.wikipedia.org/wiki/Approximate_string_matching), so she'll still try and parse your typos. 

Here are some examples of what she can output:

<img src="https://i.imgur.com/jT8NyIg.png"></img>
<img src="https://i.imgur.com/om3QHvX.png"></img>
<img src="https://i.imgur.com/gLRHjVb.png">
<img src="https://i.imgur.com/Zgz91u3.png">

For more detail than !dt, there's !dex:

<img src="docs/dex.webp" alt="Marnie's reply to !dex morpeko: its art, dex entry, type, abilities, base stats drawn as bars, weaknesses, resistances, and more" width="100%">

You can ask her anything with !ask, or get a longer answer with !explain:

<img src="docs/explain.webp" alt="Marnie explaining how big a pointer is on a 64-bit system" width="100%">

And !wtp starts a round of Who's That Pokemon. She shows the picture on the left, and the one on the right once somebody gets it:

<img src="docs/wtp.webp" alt="Morpeko as a dark silhouette, then in full color" width="100%">

## Commands
All of her commands are as follows:

* !**help** - Shows all of these in Discord, with buttons to flip between pages.
* !**dt** {query} - Returns information on a Pokemon, Pokemon ability, Pokemon item, or Pokemon move. Pokemon can be queried by their name or dex number.
* !**dex** {query} - A more in-depth !dt, sent as an embed. For a Pokemon it shows the official artwork, dex entry, types, height, weight, abilities, base stats drawn as bars, weaknesses, resistances, immunities, egg groups, gender ratio, catch rate, and evolution line. It also works on abilities, items, and moves. Queries work exactly like !dt: names, dex numbers, aliases, and typos are all understood.
* !**compare** {pokemon}, {pokemon} - Puts two Pokemon side by side in one embed: a picture of both, their types, abilities, height, weight, and weaknesses, which one is faster, and their base stats as bars with an arrow pointing at the higher one. Split them with a comma, a slash, "vs", or "and", like !compare garchomp, dragonite. Names, dex numbers, aliases, and typos are understood like in !dt.
* !**weak** {type} - Lists weaknesses, resistances, and immunities of a given type. You can query a dual type by sending two types separated by slashes or commas to the command. For example, !weak fire/water or !weak fire,water. Like !dt, you can query Pokemon by their name or dex number.
* !**weak** {pokemon} - Lists weaknesses, resistances, and immunities of a given Pokemon.
* !**learn** {gen}, {pokemon}, {moves...} - Says whether a Pokemon can learn the given moves, and how, just like Pokemon Showdown's /learn. It reads Showdown's own learnsets, so it knows events, egg moves, Dream World moves, HM transfer limits, and moves only a pre-evolution learns. The gen is optional and defaults to Gen 9; Gens 3 to 9 are supported, along with "min source gen N". For example, !learn pikachu, surf or !learn gen4, pikachu, surf, volt tackle.
* !**ds** {terms...} - Searches for Pokemon that fit every comma-separated term, just like Pokemon Showdown's /dexsearch, and sends the results as an embed. It reads Showdown's own Gen 9 data, so results match Showdown's. Terms can be a type, tier (singles, doubles, or a range like tier >= uu), color, move, ability, gen, resists, weak, recovery, zrecovery, priority, stat (like spe > 100 or atk = spa), weight, height, egg group, pivot, or restricted. Put ! in front of a term to exclude it, and split up to 3 alternatives with |. For example, !ds fire, ou or !ds water, spe > 100 or !ds !fire, roost | recover. Lists of more than 30 Pokemon are cut short to the first 10, like on Showdown. Add all to get every result: in a server Marnie sends the full list to your DMs, and in her DMs she sends it right there.
* !**ms** {terms...} - Searches for moves that fit every comma-separated term, just like Pokemon Showdown's /movesearch. It reads Showdown's own Gen 9 data. Terms can be a type, category, gen, flag (like sound, contact, punch, or highcrit), status (like burn or flinch), boosts or lowers and a stat (like boosts atk), targets and a target (like targets user), a range of bp, accuracy, pp, or priority (like bp > 100), priority, recovery, recoil, pivot, contest type, or a Pokemon, which means the moves it can learn. ! and | work like in !ds. For example, !ms fire, bp > 100 or !ms garchomp, physical, bp desc. Add asc or desc after bp, accuracy, pp, or priority to sort by it, natdex to include moves that aren't in Gen 9, and all to get every result, like !ds.
* !**pick** {options...} - Selects a random option given a list of options.
* !**randmon** - Returns the information of a random Pokemon.
* !**id** {user} - Returns a Discord ID. With no query, it returns your own. With a query, it looks up a username, nickname, or ping.
* !**wc** {user} - Sends a word cloud image from up to 10000 recent channel messages. Add a username, nickname, or ping, and it filters to that person's words inside the same 10000-message window.
* !**muted** - Lists all timed out server members and the amount of time they are timed out for.
* !**mutecount** {user} - Says how many times a member was muted since Marnie last started. With no query, it counts your own mutes. With a query, it looks up a username, nickname, or ping.
* !**topmute** - Lists the top 3 most muted members since Marnie last started. People who left the server are not counted.
* !**uptime** - Says how long Marnie has been online, and when she was last turned on.
* !**sprite** {pokemon} - Returns a Pokemon's sprite. Like !dt, you can query Pokemon by their name or dex number.
* !**shiny** {pokemon} - Returns a Pokemon's shiny sprite. Like !dt, you can query Pokemon by their name or dex number.
* !**randsprite** - Returns a random Pokemon's sprite.
* !**art** {pokemon} - Returns a Pokemon's official artwork. Like !dt, you can query Pokemon by their name or dex number.
* !**randart** - Returns a random Pokemon's official artwork.
* !**wtp** - Starts a round of Who's That Pokemon! Shows a silhouette, and the first person to type the Pokemon's name within 30 seconds wins. Forms don't matter, so "landorus" is right for Landorus-Therian, and small typos are forgiven.
* !**ask** {question} - Answers a question in Marnie's voice, as briefly as the question allows: a few words for a simple fact, and at most about 6 sentences for a broad question. Use !explain for more detail. She reads the last few messages too, so you can ask a follow-up, or reply to a message to ask about it. Each person gets 20 questions a day, with no wait between them. After any of the other AI commands, a person has to wait 1 minute before using another one, but !ask still works. The whole bot answers at most 100 a day.
* !**explain** {question} - Like !ask, but answers in more detail, about 8 sentences. This is the one to use for "tell me everything about X" questions. Each person gets 3 a day, and they count toward !ask's 20.
* !**comment** - Reply to a message with !comment, and Marnie says what she thinks of it in 1 to 3 sentences. Words after the command are passed along as a question. It shares !ask's limits. Note that it sends the message, and the chat around it, to the Claude API.
* !**settle** {argument} - Reads up to 100 recent messages in the channel and decides who is more right, and why, in about 3 sentences. Ask for a shorter answer, like "in 1 sentence", and she sticks to it (this works for every AI command). You can describe the argument, like "!settle ash says gary cheated, is he right?" or "!settle am i right or was ash right?", and she works out who you mean. You can also just name or tag two people, or one to settle it between you and them. With nothing after it, she finds the argument herself. Each person gets 3 a day, and the whole bot settles at most 20 a day. Note that it sends those messages, the start of any messages they reply to, and the names of the server's members if you type any words after the command, to the Claude API to be judged.
* !**review** {focus} - Reads up to 100 recent messages in the channel and reviews the chat's quality in about 3 sentences, with a score out of 10. Add a question or a person, like "!review who was the funniest?", and she answers just that in a sentence or two. Each person gets 3 a day, and the whole bot reviews at most 10 a day. Note that it sends those messages, the start of any messages they reply to, and the names of the server's members if you add a focus, to the Claude API.
* !**top** - Lists the top 3 chatters in this channel, counted from up to 10000 recent messages. Bots, commands, and people who left the server are not counted.

# REPL

Marnie has a REPL, so you can use her in your terminal without Discord. I use it to try changes and find bugs before they reach the real bot.

<img src="docs/repl-welcome.webp" alt="Marnie's REPL: a welcome box with Mochi, a round cream critter with pink ears and a smile, next to commands to try and recent commands, and an input box suggesting Pokemon, moves, and items for 'dex mor'" width="100%">

You don't need a Discord token. It does need two extra packages, which the live bot doesn't install. From the project's folder:

```
pip install -r requirements-dev.txt
py -m repl.repl
```

The little guy is Mochi. He naps while the REPL loads, which takes a few seconds.

### Typing commands

The `!` is optional, so `dt morpeko` and `!dt morpeko` both work. You can also leave the command out:

| You type | You get |
| --- | --- |
| `morpeko`, `clear smog`, `leftovers` | The same as `!dt`. |
| `fire/water` | The same as `!weak`. |
| `pikchu` | "did you mean `dt pikachu`?" |

Typos, aliases, and dex numbers work the same way as in Discord.

<img src="docs/repl-types.webp" alt="The REPL correcting a typo in !dt and showing the matchups of fire/flying when only the types are typed, with each type in its own color" width="100%">

Suggestions show up while you type, and they fit the command. `!learn` suggests a Pokemon first and then moves, `!ds` suggests types, tiers, moves, and abilities, and `!ms` suggests types, flags, statuses, and Pokemon. Names you used recently come first.

<img src="docs/repl-search.webp" alt="The REPL answering !ds and !learn, and suggesting moves that start with 'thu'" width="100%">

| Key | What it does |
| --- | --- |
| Tab | Picks a suggestion. |
| Esc | Closes the suggestions. |
| Up arrow | Brings back past commands, even from the last time you ran it. |
| Ctrl+C | Clears the line you're typing, or stops a command that is taking too long. |
| Ctrl+D | Quits. |

You can paste several commands at once, one on each line, and each one is shown above its answer.

### Pictures in the terminal

`!dex` is a card with type colors, stat bars, type matchups, and a picture:

<img src="docs/repl-dex.webp" alt="Morpeko's !dex card in the REPL, with its sprite drawn in colored blocks, stat bars, and type matchups" width="100%">

`!sprite`, `!shiny`, `!art`, `!randsprite`, and `!randart` draw the picture on its own:

<img src="docs/repl-sprite.webp" alt="Pikachu's sprite drawn in the terminal with colored blocks" width="100%">

`!wtp` works too. You have 30 seconds to guess, and Ctrl+C gives up:

<img src="docs/repl-wtp.webp" alt="A round of Who's That Pokemon in the terminal, with a black silhouette on pink and a box to type a guess in" width="100%">

Pictures are made of half blocks (`▀`). Each character shows two pixels: the text color is the top one, and the background color is the bottom one. Small sprites are drawn at their real size, one block for each pixel. Ones that need to be a little smaller keep their solid colors, so they stay sharp, and bigger pictures are blended. In a window under 72 characters wide, the `!dex` card leaves its picture out.

`!pick`, `!randmon`, and `!help` work as well, and `help ds` explains one command. The other commands need a Discord server or a running bot, so she'll tell you they don't work there.

### Debugging with it

<img src="docs/repl-dev.webp" alt="The REPL timing a command, then showing its raw Discord text and part of PokeAPI's JSON" width="100%">

| Command | What it does |
| --- | --- |
| `/raw` | Shows exactly what Discord would get from your last command, and how much of Discord's 2,000 character limit it uses. Embeds are shown as JSON. |
| `/json` | Shows what PokeAPI sent back. `/json stats` shows one key, `/json stats.0` goes deeper, `/json 2` shows the second request, and `/json all` doesn't cut it short. |
| `/time` | Turns a timer on or off, which shows how long each command took and how many PokeAPI requests it made. |
| `/reload` | Restarts the REPL with your code changes. |
| `/clear` | Clears the screen. `clear` works too. |
| `/exit` | Quits. `exit` works too. |

`/raw` and `/json` can also run a command first, like `/raw dex snom`. If a command crashes, you get the full error and the REPL keeps running.

You can pipe commands in too:

```
echo "dt snom" | py -m repl.repl
```

### How it works

The REPL doesn't have its own copy of her commands. It runs the bot's real ones and gives them a stand-in for Discord, which keeps each message instead of sending it. The REPL then draws those messages in the terminal, so when a command changes, the REPL's answer changes with it. Only `!wtp` and `!help` are written separately, because in Discord they wait for messages and button presses.

It also keeps PokeAPI's responses to your last command, which is where `/json` gets its data. `/reload` closes the REPL and starts it again as a new process, so every file is loaded fresh.

### AI commands in the REPL

`!ask` and `!explain` are off by default, because they use your Anthropic API key and cost real money. To turn them on:

```
py -m repl.repl --ai
```

The key comes from .env, and her usual cooldown and limits still apply. The daily counts start over each time you start the REPL. There's no chat for her to read here, so she answers each question on its own.

Past commands, including questions, are saved in a file named .marnie_repl_history in your home folder. You can delete it at any time.

## Web app

Marnie has a [website](https://marnie-bot.onrender.com): a home page with her invite link and commands, and a live dashboard that shows whether she's online. It has two parts:

* **A Flask API** in [src/servers/web_server.py](src/servers/web_server.py). It runs in its own thread inside the bot's process and only reads what the bot already has in memory. It never calls Discord, and it returns totals, never the names of servers or people.
* **A React site** in [web/](web), built with Vite, TypeScript and Tailwind. It is a static site hosted apart from the bot, so it loads even when she's asleep.

| Route | What it returns |
| --- | --- |
| `/health` | 200 when the bot is connected to Discord, 503 when she isn't. |
| `/api/status` | Her state, ping, uptime, version, and server, member and command totals. |
| `/api/commands` | Her command list, read from the same text as `!help`. |

Her state is `online`, `starting`, or `unreachable`. Unreachable means the server is running, but Discord won't let it log in or stay connected.

### Running the site locally

```
cd web
npm install
cp .env.example .env
npm run dev
```

`.env.example` points at a hosted Marnie. To use a bot on your own computer, set `VITE_BOT_APIS=local=http://localhost:8080` in `web/.env`, and `WEB_ORIGINS=http://localhost:5173` in the bot's `.env`. `npm test` runs the site's tests, and `npm run build` builds it.

The site keeps its own copy of the command list, so it can show commands while Marnie is asleep. After changing `src/constants/output/help.py`, update the copy (a test fails if you forget):

```
py -m scripts.build_web_data
```

### Hosting it

1. **The site, as a Static Site on Render (free).** Pick this repository, set the Root Directory to `web`, the Build Command to `npm ci && npm run build`, and the Publish Directory to `dist`. Then add `VITE_BOT_APIS`, the bot the site watches, written as `name=url`. For example, `marnie-bot-3=https://marnie-bot-3.onrender.com`. If you list several, split by commas, only the first is used. It is read when the site is built, so redeploy after changing it.
2. **The bot, as a Web Service on Render.** Add `WEB_ORIGINS` with the site's address, like `https://marnie-bot.onrender.com`. Split several with commas. Only these sites can read the API from a browser, and `*` is ignored.
3. **An uptime monitor, like UptimeRobot.** Point it at `/health` on the one Marnie you're using. It keeps her awake, and it tells you when she loses Discord.

To make Render use the health check too, open the service's Settings and set Health Check Path to `/health`. Know what that does first: Render [stops sending traffic](https://render.com/docs/health-checks) to a service that fails for 15 seconds and restarts it after 60. A restart can fix a stuck bot, but if Discord is rate limiting the server, Marnie will keep restarting and logging in again, and the website will say she didn't answer instead of explaining why. Leaving Render's path on `/` and only pointing the uptime monitor at `/health` avoids both.

## Motivation

I'm in a Discord server and we needed a bot that supported these features. I made this bot myself to help out that Discord server.
