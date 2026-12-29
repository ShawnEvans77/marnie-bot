# marnie

[![Tests](https://github.com/ShawnEvans77/marnie-bot/actions/workflows/tests.yml/badge.svg)](https://github.com/ShawnEvans77/marnie-bot/actions/workflows/tests.yml)

Marnie is a Discord bot for people who love Pokemon! I called her Marnie because who wouldn't want to be a part of Team Yell?

If you have a Discord Server based around Pokemon Showdown and you want a bot emulating that site's commands, Marnie is the bot for you!

She has 29 commands. She can look up and compare Pokemon, check movesets, search like Showdown's `/dexsearch` and `/movesearch`, play Who's That Pokemon, make word clouds, and answer questions with Claude. She also says so in chat when someone gets muted, and again when they're back.

I try to keep her online as much as I can!

* [Installation](#installation)
* [Usage](#usage)
* [Commands](#commands)
* [REPL](#repl)
* [Web app](#web-app)
* [Where her data comes from](#where-her-data-comes-from)
* [Motivation](#motivation)

## Installation

**The easiest way is her website: [marnie-bot.onrender.com](https://marnie-bot.onrender.com).** Press **Add to Discord**, pick your server, and you're done. You can also see if she's online and look through all of her commands there, or try a few on her own team.

[<img src="docs/website.webp" alt="Marnie's website, with an Add to Discord button and a card showing that she's online" width="100%">](https://marnie-bot.onrender.com)

<img src="docs/demo.webp" alt="The website's demo, where Marnie answers !dt grimmsnarl in a Discord-style chat next to six Pokemon to pick from" width="100%">

If you'd rather skip the website, [this link adds her to your server directly](https://discord.com/oauth2/authorize?client_id=1455036822014001168&permissions=117760&integration_type=0&scope=bot). If you want her in direct messages, send a message to `Marnie#6376`.

<img src="docs/profile.webp" alt="Marnie's Discord profile, with the tag Marnie#6376" width="100%">

### Running her yourself

If you desire to self-host and customize her to your liking, [her website](https://marnie-bot.onrender.com/#self-host) has the short version of these steps, with buttons to copy each one:

<img src="docs/website-self-host.webp" alt="The website's Host her yourself section, with steps to get the code, add your keys, and run her, next to a picture of Marnie and Morpeko on a hot pink floor" width="100%">

First, get the code:

```
git clone https://github.com/ShawnEvans77/marnie-bot.git
cd marnie-bot
```

Next, make a bot in the [Discord Developer Portal](https://discord.com/developers/applications) and turn on its Server Members and Message Content intents. To invite your bot, use the link above with your own bot's client id in it. The link asks for the permissions she needs, which are viewing channels, reading message history, sending messages, embedding links, and attaching files. Then put your bot's token in a file named .env:

```
DISCORD_ENV=your-discord-bot-token
```

.env is obviously .gitignore'd by default. Do not commit your API tokens to GitHub!

Then run her with Docker:

```
docker build -t marnie .
docker run --env-file .env -p 8080:8080 marnie
```

If you would prefer not to use Docker, you may do this instead. Docker and the tests on GitHub use Python 3.14. `py` is the Windows launcher, so on a Mac or Linux, type `python3` wherever you see `py`.

```
pip install -r requirements.txt
py -m app.main
```

If you would like to run the program's tests, do:

```
pip install -r requirements-dev.txt
python -m pytest
```

Some of the tests make real requests to PokeAPI. To skip those, do `python -m pytest -m "not network"`. No test uses your Discord token or calls the Claude API, so running them is free. GitHub runs all of them, plus the website's tests, on every push.

These are all of the settings .env can have:

| Setting | What it does |
| --- | --- |
| `DISCORD_ENV` | Your Discord bot's token. This is the only one she needs. |
| `ANTHROPIC_API_KEY` | Turns on the [AI commands](#ai-answers-ask-explain-comment-settle-review). |
| `WEB_ORIGINS` | The websites allowed to read her [web API](#web-app), split by commas. |

Marnie has no database. The mute counts, the AI commands' daily limits, and the messages behind !wc and !top are kept in memory, so they start over when she restarts.

You can change the language of her dex entries and of her move, item, and ability descriptions in [src/constants/api/language.py](src/constants/api/language.py). View all supported languages [here](https://pokeapi.co/api/v2/language). Marnie's default language is the Queen's English, and everything else she says stays in it.

### AI answers (!ask, !explain, !comment, !settle, !review)

These commands use the Claude API. To turn them on, add your Anthropic API key to .env next to your Discord token:

```
ANTHROPIC_API_KEY=sk-ant-...
```

Without a key, Marnie still runs, and these commands just say she isn't set up yet. You can get a key at platform.claude.com. Buy prepaid credits and leave auto-reload off, so the most she can ever spend is what you loaded. The model, answer lengths, and spending limits are in [src/constants/api/claude.py](src/constants/api/claude.py), and her personality is in [src/constants/output/persona.py](src/constants/output/persona.py).

Here is what gets sent to the Claude API. In a server, all five commands can look up members when an answer depends on who someone is. A lookup sends their usernames, nicknames, ids, join dates, and account creation dates. Every question also sends the name, username, and id of the person asking, the date and time, the names of the server and channel, and the names and kinds of up to 100 of the server's channels, so she can answer things like "which channel is voice chat?". Channels that someone reading her answer couldn't see are never sent.

!ask, !explain, and !comment also read the last 50 messages, however old they are, with the time each one was sent, so a follow-up like "what about 32 bit?" makes sense. If you reply to a message, she reads that message and the chat around it instead, so you can reply to one of her old answers to pick it back up. Those messages are sent with the question. If she isn't allowed to read the channel's history, she answers without it.

Claude reads and writes times in New York time, which you can change with `time_zone` in claude.py. When she tells you what time something happens, Marnie turns it into a Discord timestamp, so everyone sees it in their own time zone.

All five commands can look at images (PNG, JPG, WebP, and the first frame of a GIF). An image attached to the command, or to the message it replies to, is always sent. Any other image in the messages she reads is only sent if Claude asks to see it, because the question depends on it, and a plain !review never opens any. With !ask, !settle, and a !review with a question, she looks at every image the answer depends on, up to a safety cap of 10. !explain and !comment look at 1 image per answer. Each one is shrunk to about 1000 pixels first, which keeps small text readable and costs about 0.3 cents. The photo of a linked X post, or a link straight to an image, works the same way as an uploaded one.

They can look at profile pictures as well, like "!ask what is my profile picture?". When you ask about your own, Marnie's, or that of someone you ping, the picture is sent with the question, up to 2 of them, which costs about 0.14 cents each. For anyone else, Claude asks for it by name, which takes a second request and about doubles the cost of the question. Those count toward the images she can look at per answer. A plain !review never uses any. Claude can describe a photo of a real person, but it won't say who they are from their face. In a direct message, she can only see your picture and her own.

They can read links too. Discord adds a preview to most links, like an X post's author and text, and Marnie sends those words along with the message, up to 300 characters for each link in the chat, or 1,000 for one in the command or the message it replies to (2,000 for all of them together). In a chat too long to send in full, previews only get a third of the room, or whatever the messages leave if that's more, so links don't push out what people said. That costs about 0.05 cents a link. !settle and !review also check whether a link someone uses as proof really backs up their point. She never opens the page itself, so she can't read a whole article or watch a video, and she only downloads Discord's own copy of a photo.

!settle and !review send up to 100 recent messages from the channel, along with the start of any messages they reply to. If you type any words after either command, the names of up to 100 of the server's members are sent too, so she can tell who you mean.

## Usage

Commands are typed in this form:

```
!command query
```

Where command is the name of the command and query is your query. For example, if I wanted her to tell me the weaknesses of the fire type, I would do:

```
!weak fire
```

Note that not all commands will use a query. Some commands, like !muted and !randmon, can be invoked by simply typing `!muted` or `!randmon`.

Marnie implements [fuzzy string matching](https://en.wikipedia.org/wiki/Approximate_string_matching), so she'll still try and parse your typos. She also knows some nicknames, like "lando-t" and "dnite", and she understands dex numbers. If PokeAPI is down or something breaks, she tells you instead of going quiet.

She works in direct messages too, but !muted, !mutecount, !topmute, !settle, and !review only work in a server.

<img src="docs/weak.webp" alt="Marnie's reply to !weak abomasnow, listing its weaknesses, resistances, and immunities" width="100%">
<img src="docs/dt.webp" alt="Marnie's reply to !dt morpeko, listing its dex number, type, weight, stats, and ability" width="100%">
<img src="docs/sprite.webp" alt="Marnie's reply to !sprite raichu alola, a picture of Alolan Raichu" width="100%">
<img src="docs/typo.webp" alt="Marnie correcting !dt sliiimethrower to Flamethrower and showing the move" width="100%">
<img src="docs/dex.webp" alt="Marnie's reply to !dex morpeko: its art, dex entry, type, abilities, base stats drawn as bars, weaknesses, resistances, and more" width="100%">
<img src="docs/ask.webp" alt="Marnie suggesting a curry with rice for dinner, or eggs on toast" width="100%">
<img src="docs/explain.webp" alt="Marnie explaining how big a pointer is on a 64-bit system" width="100%">

## Commands

You can search her commands on [her website](https://marnie-bot.onrender.com/#commands), and click an example to copy it:

<img src="docs/website-commands.webp" alt="The website's command list, with a search for 'mute' that found !muted, !mutecount, and !topmute" width="100%">

All of her commands are as follows, in the same order as !help:

### Pokemon

* !**dt** {query} - Returns information on a Pokemon, Pokemon ability, Pokemon item, or Pokemon move. Pokemon can be queried by their name or dex number.
* !**dex** {query} - A more in-depth !dt, sent as an embed. For a Pokemon it shows the official artwork, dex entry, types, height, weight, abilities, base stats drawn as bars, weaknesses, resistances, immunities, egg groups, gender ratio, catch rate, and evolution line. It also works on abilities, items, and moves. Queries work exactly like !dt: names, dex numbers, aliases, and typos are all understood.
* !**compare** {pokemon}, {pokemon} - Puts two Pokemon side by side in one embed: a picture of both, their types, abilities, height, weight, and weaknesses, which one is faster, and their base stats as bars with an arrow pointing at the higher one. Split them with a comma, a slash, "vs", or "and", like !compare garchomp, dragonite. Names, dex numbers, aliases, and typos are understood like in !dt.
* !**weak** {type or pokemon} - Lists the weaknesses, resistances, and immunities of a type or a Pokemon. For a dual type, split the two types with a slash or a comma, like !weak fire/water or !weak fire,water. A type in bold counts double, like 4x damage instead of 2x. Like !dt, you can query Pokemon by their name or dex number. It takes one Pokemon at a time.
* !**coverage** {moves or types...} - Provides the best effectiveness match-up against all defending types for up to four moves or attacking types, just like Pokemon Showdown's /coverage. For each type, only the most effective of your moves counts. It reads Showdown's own type charts and moves, so its answers match Showdown's. Split them with commas, slashes, or plus signs, like !coverage ice beam, earthquake. Put a gen first to use an older game's types and moves, like !coverage gen4, ice, ground. Add all to get a table of all type combinations: in a server Marnie sends it to your DMs, and in her DMs she sends it right there. !cover works too.
* !**learn** {gen}, {pokemon}, {moves...} - Says whether a Pokemon can learn the given moves, and how, just like Pokemon Showdown's /learn. It reads Showdown's own learnsets, so it knows events, egg moves, Dream World moves, HM transfer limits, and moves only a pre-evolution learns. The gen is optional and defaults to Gen 9; Gens 3 to 9 are supported, along with "min source gen N". For example, !learn pikachu, surf or !learn gen4, pikachu, surf, volt tackle.
* !**ds** {terms...} - Searches for Pokemon that fit every comma-separated term, just like Pokemon Showdown's /dexsearch, and sends the results as an embed. It reads Showdown's own Gen 9 data, so results match Showdown's. Terms can be a type, tier (singles, doubles, or a range like tier >= uu), color, move, ability, gen, resists, weak, recovery, zrecovery, priority, stat (like spe > 100 or atk = spa), weight, height, egg group, pivot, or restricted. Put ! in front of a term to exclude it, and split up to 3 alternatives with |. For example, !ds fire, ou or !ds water, spe > 100 or !ds !fire, roost | recover. Lists of more than 30 Pokemon are cut short to the first 10, like on Showdown. Add all to get every result: in a server Marnie sends the full list to your DMs, and in her DMs she sends it right there.
* !**ms** {terms...} - Searches for moves that fit every comma-separated term, just like Pokemon Showdown's /movesearch. It reads Showdown's own Gen 9 data. Terms can be a type, category, gen, flag (like sound, contact, punch, or highcrit), status (like burn or flinch), boosts or lowers and a stat (like boosts atk), targets and a target (like targets user), a range of bp, accuracy, pp, or priority (like bp > 100), priority, recovery, recoil, pivot, contest type, or a Pokemon, which means the moves it can learn. ! and | work like in !ds. For example, !ms fire, bp > 100 or !ms garchomp, physical, bp desc. Add asc or desc after bp, accuracy, pp, or priority to sort by it, natdex to include moves that aren't in Gen 9, and all to get every result, like !ds.
* !**randmon** - Returns the information of a random Pokemon, like !dt does.
* !**sprite** {pokemon} - Returns a Pokemon's sprite. Like !dt, you can query Pokemon by their name or dex number.
* !**shiny** {pokemon} - Returns a Pokemon's shiny sprite. Like !dt, you can query Pokemon by their name or dex number.
* !**art** {pokemon} - Returns a Pokemon's official artwork. Like !dt, you can query Pokemon by their name or dex number.
* !**randsprite** - Returns a random Pokemon's sprite.
* !**randart** - Returns a random Pokemon's official artwork.

### Fun and server

* !**wtp** - Starts a round of Who's That Pokemon! Shows a silhouette, and the first person to type the Pokemon's name within 30 seconds wins. Forms don't matter, so "landorus" is right for Landorus-Therian, and small typos are forgiven.
* !**pick** {options...} - Selects a random option from a list. Split the options with commas, like !pick socks, shoes.
* !**wc** {user} - Sends a word cloud image from up to 10000 recent channel messages. Add a username, nickname, or ping, and it filters to that person's words inside the same 10000-message window.
* !**top** - Lists the top 3 chatters in this channel, counted from up to 10000 recent messages. Bots, commands, and people who left the server are not counted.
* !**muted** - Lists all timed-out server members and the amount of time they are timed out for.
* !**mutecount** {user} - Says how many times a member was muted since Marnie last started. With no query, it counts your own mutes. With a query, it looks up a username, nickname, or ping.
* !**topmute** - Lists the top 3 most muted members since Marnie last started. People who left the server are not counted.
* !**uptime** - Says how long Marnie has been online, and when she was last turned on.
* !**id** {user} - Returns a Discord ID. With no query, it returns your own. With a query, it looks up a username, nickname, or ping.
* !**pfp** {user} - Shows a profile picture. With no query, it shows your own. With a query, it looks up a username, nickname, or ping. If they have a different picture in the server, it shows that one.
* !**help** - Shows all of these in Discord, with buttons to flip between pages.

Marnie also announces mutes without being asked. When someone is timed out, she says for how long in the channel they last talked in, or in #general if she doesn't know it or can't post there. She posts again when the timeout ends.

### Ask Marnie

These use the Claude API. [AI answers](#ai-answers-ask-explain-comment-settle-review) explains how to turn them on and what they send. The daily limits start over at midnight UTC, and a use is given back if something goes wrong before Claude responds.

* !**ask** {question} - Answers a question in Marnie's voice, as briefly as the question allows: a few words for a simple fact, and at most about 6 sentences for a broad question. Use !explain for more detail. She reads the last few messages too, so you can ask a follow-up, or reply to a message to ask about it. Attach an image or reply to one, and she looks at it, or ask about one in the chat, like "!ask is the image above real?". Links with a preview, like X posts, work the same way (both work for every AI command). Each person gets 20 questions a day, with no wait between them. After any of the other AI commands, a person has to wait 1 minute before using another one, but !ask still works. The whole bot answers at most 100 a day, counting !explain and !comment. A question can be up to 1,000 characters long.
* !**explain** {question} - Like !ask, but answers in more detail, about 8 sentences. This is the one to use for "tell me everything about X" questions. Each person gets 3 a day, and they count toward !ask's 20.
* !**comment** - Reply to a message, an image, or a link with !comment, and Marnie says what she thinks of it in 1 to 3 sentences. Words after the command are passed along as a question, and you can ask one without replying to anything too. It shares !ask's limits.
* !**settle** {argument} - Reads up to 100 recent messages in the channel and decides who is more right, and why, in about 3 sentences. Ask for a shorter answer, like "in 1 sentence", and she sticks to it (this works for every AI command). You can describe the argument, like "!settle ash says gary cheated, is he right?" or "!settle am i right or was ash right?", and she works out who you mean. You can also just name or tag two people, or one to settle it between you and them. With nothing after it, she finds the argument herself, or settles the one in an image you attach or reply to. Each person gets 3 a day, and the whole bot settles at most 20 a day.
* !**review** {focus} - Reads up to 100 recent messages in the channel and reviews the chat's quality in about 3 sentences, with a score out of 10. Add a question or a person, like "!review who was the funniest?", and she answers just that in a sentence or two. Attach an image or reply to one, and she reviews that instead. Each person gets 3 a day, and the whole bot reviews at most 10 a day.

## REPL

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

Suggestions show up while you type, and they fit the command. `!coverage` suggests types and moves, `!learn` suggests a Pokemon first and then moves, `!ds` suggests types, tiers, moves, and abilities, and `!ms` suggests types, flags, statuses, and Pokemon. Names you used recently come first.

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

<img src="docs/repl-dex.webp" alt="Morpeko's !dex card in the REPL, with its sprite drawn in colored blocks, stat bars, and type matchups" width="100%">
<img src="docs/repl-sprite.webp" alt="Pikachu's sprite drawn in the terminal with colored blocks" width="100%">
<img src="docs/repl-wtp.webp" alt="A round of Who's That Pokemon in the terminal, with a black silhouette on pink and a box to type a guess in" width="100%">

`!compare`, `!shiny`, `!art`, `!randsprite`, and `!randart` draw pictures too. In `!wtp`, you have 30 seconds to guess, and Ctrl+C gives up.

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

Marnie has a [website](https://marnie-bot.onrender.com). It's one page with her invite link, her live status, a demo you can click through, her command list, and the steps to host her. It has two parts:

* A Flask API in [src/servers/web_server.py](src/servers/web_server.py). It runs in its own thread inside the bot's process and only reads what the bot already has in memory. It never calls Discord, and it returns totals, never the names of servers or people. It listens on port 8080.
* A React site in [web/](web), built with Vite, TypeScript and Tailwind. It is a static site hosted apart from the bot, so it loads even when she's asleep.

| Route | What it returns |
| --- | --- |
| `/health` | 200 when the bot is connected to Discord, 503 when she isn't. |
| `/api/status` | Her state, name, avatar, ping, uptime, version, and server, member and command totals. |
| `/api/commands` | Her command list, read from the same text as `!help`. |

You can see them at http://localhost:8080 while she's running. Her state is `online`, `starting`, or `unreachable`. Unreachable means the server is running, but Discord won't let it log in or stay connected.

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

The same script saves her replies for the demo, so it needs internet. Run it again if the replies of !dt, !weak, or !shiny change.

### Hosting them on Render

1. The site is a Static Site, which is free. Pick this repository, set the Root Directory to `web`, the Build Command to `npm ci && npm run build`, and the Publish Directory to `dist`. Then add `VITE_BOT_APIS`, the bot the site watches, written as `name=url`. For example, `marnie-bot-3=https://marnie-bot-3.onrender.com`. If you list several, split by commas, only the first is used. It is read when the site is built, so redeploy after changing it.
2. The bot is a Web Service, and Render builds it from the Dockerfile. Add `DISCORD_ENV`, and `ANTHROPIC_API_KEY` if you want the AI commands. Also add `WEB_ORIGINS` with the site's address, like `https://marnie-bot.onrender.com`. Split several with commas. Only these sites can read the API from a browser, and `*` is ignored.
3. Free Web Services fall asleep when nobody visits them, so use an uptime monitor, like UptimeRobot. Point it at `/health` on the one Marnie you're using. It keeps her awake, and it tells you when she loses Discord.

Render deploys her again when you push. To only deploy pushes that pass the tests, set Auto-Deploy to "After CI Checks Pass" in the bot's Settings.

To make Render use the health check too, open the service's Settings and set Health Check Path to `/health`. Know what that does first: Render [stops sending traffic](https://render.com/docs/health-checks) to a service that fails for 15 seconds and restarts it after 60. A restart can fix a stuck bot, but if Discord is rate limiting the server, Marnie will keep restarting and logging in again, and the website will say she didn't answer instead of explaining why. Leaving Render's path on `/` and only pointing the uptime monitor at `/health` avoids both.

## Where her data comes from

Live Pokemon data comes from [PokeAPI](https://pokeapi.co). !dt, !dex, !compare, !weak, !wtp, and the picture commands use it. She doesn't save its answers, so they're always up to date.

The names she recognizes are in [assets/csv/](assets/csv), which has about 1,350 Pokemon, 937 moves, 2,222 items, and 374 abilities. She checks what you typed against those lists, and fixes typos with them, before she asks PokeAPI for anything.

!coverage, !learn, !ds, and !ms use [Pokemon Showdown's](https://github.com/smogon/pokemon-showdown) data instead. It's saved in [assets/json/](assets/json), so those commands work without the internet. To download the newest version from Showdown's GitHub, do:

```
py -m scripts.build_learnsets
```

Neither folder updates by itself. A new Pokemon has to be added to the CSVs before she knows its name.

## Motivation

I'm in a Discord server and we needed a bot that supported these features. I made this bot myself to help out that Discord server.
