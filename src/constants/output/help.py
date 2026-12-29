'''The words in Marnie's help menu.

Each page has a title, an emoji, a short blurb, and its commands.
Each command is (emoji, usage, description). Usage is written without the command prefix.
Numbers come from the real settings, so the menu can't disagree with what Marnie does.'''

from ..api import claude
from . import limits

questions, settles, reviews = (claude.limits[group]["per_user"] for group in ("questions", "settles", "reviews"))

# Examples for the website, for commands whose descriptions don't show one. Written without the prefix.
examples = {
    "sprite": ("sprite snom",),
    "shiny": ("shiny grimmsnarl",),
    "art": ("art morpeko",),
    "wc": ("wc", "wc ash"),
    "mutecount": ("mutecount", "mutecount gary"),
    "id": ("id", "id ash"),
    "pfp": ("pfp", "pfp ash"),
    "explain": ("explain how do z-moves work?",),
    "review": ("review", "review who was the funniest?"),
}

intro = "type a command just like the examples. don't worry about typos, i'll work out what you meant."

pages = (
    {
        "title": "pokemon commands",
        "emoji": "🌸",
        "blurb": "everything i know about pokemon!",
        "commands": (
            ("📖", "dt {query}", "info on a pokemon, ability, item, or move. you can look pokemon up by name or dex number, like ``!dt morpeko`` or ``!dt 877``."),
            ("📚", "dex {query}", "like ``!dt``, but with more detail: official art, stat bars, type matchups, the dex entry, breeding info, and the evolution line. works on pokemon, abilities, items, and moves, like ``!dex morpeko``."),
            ("🆚", "compare {pokemon}, {pokemon}", "two pokemon side by side, like ``!compare garchomp, dragonite``."),
            ("🛡️", "weak {type or pokemon}", "weaknesses, resistances, and immunities of a type or a pokemon. for two types, split them with a slash or a comma, like ``!weak fire/water``."),
            ("⚔️", "coverage {moves or types...}", "the best effectiveness match-up against all defending types for up to four moves or attacking types, just like showdown's ``/coverage``, like ``!coverage ice beam, earthquake`` or ``!coverage gen4, ice, ground``. add ``all`` and i'll dm you a table of all type combinations."),
            ("🎓", "learn {gen}, {pokemon}, {moves...}", "can a pokemon learn these moves, and how? just like showdown's ``/learn``. the gen is optional and means gen 9 if you leave it out, like ``!learn pikachu, surf`` or ``!learn gen4, pikachu, surf, volt tackle``."),
            ("🔎", "ds {terms...}", "search for pokemon, just like showdown's ``/dexsearch``. split terms with commas, and i'll find pokemon that fit them all. search by type, tier, color, move, ability, gen, resists, weak, recovery, zrecovery, priority, stats, weight, height, egg group, pivot, or restricted. ``!`` means not, ``|`` means or, like ``!ds fire, ou``, ``!ds water, spe > 100``, or ``!ds !fire, roost | recover``. big lists get cut short, so add ``all`` and i'll dm you every result!"),
            ("🥊", "ms {terms...}", "like ``!ds``, but for moves. search by type, category, power, accuracy, pp, priority, flag, status, or who learns it, like ``!ms fire, bp > 100`` or ``!ms snom, special``."),
            ("🎲", "randmon", "info on a random pokemon."),
            ("👾", "sprite {pokemon}", "a pokemon's sprite, by name or dex number."),
            ("✨", "shiny {pokemon}", "a pokemon's shiny sprite, by name or dex number."),
            ("🎨", "art {pokemon}", "a pokemon's big official artwork, by name or dex number."),
            ("🎁", "randsprite", "a random pokemon's sprite."),
            ("🖼️", "randart", "a random pokemon's official artwork."),
        ),
    },
    {
        "title": "fun & server commands",
        "emoji": "🎀",
        "blurb": "games, chat stats, and server stuff!",
        "commands": (
            ("❓", "wtp", f"who's that pokemon! i show a silhouette, and the first person to type its name within {limits.wtp_seconds} seconds wins. forms don't matter, so \"landorus\" is right for landorus-therian."),
            ("🎯", "pick {options...}", "i pick one option at random. split them with commas, like ``!pick socks, shoes``."),
            ("☁️", "wc {user}", f"a word cloud from up to {limits.chat_messages} recent messages in this channel. add a username or nickname to see just that person's words."),
            ("🏆", "top", f"the top {limits.top_people} chatters in this channel, out of up to {limits.chat_messages} recent messages. bots, commands, and people who left don't count."),
            ("🔇", "muted", "everyone who is timed out, and for how much longer."),
            ("🔢", "mutecount {user}", "how many times someone was muted since i last woke up. with no name it's you, with a username or nickname it's them."),
            ("🚨", "topmute", f"the top {limits.top_people} most muted people since i last woke up."),
            ("⏰", "uptime", "how long i've been online, and when i was last turned on."),
            ("🪪", "id {user}", "a discord id. with no name it's yours, with a username or nickname it's theirs."),
            ("📸", "pfp {user}", "a profile picture. with no name it's yours, with a username, nickname, or ping it's theirs."),
        ),
    },
    {
        "title": "ask marnie",
        "emoji": "💭",
        "blurb": "i'll answer you myself! i can look up who's who in the server too, so use names, nicknames, or pings.",
        "commands": (
            ("💬", "ask {question}", f"ask me anything and i'll keep it short, like ``!ask why is the sky blue?``. want more? use ``!explain``. i read the last few messages, so follow-ups work, and you can reply to a message to ask about it. every command on this page can look at images and links too, like x posts: send one, reply to one, or ask about one in the chat, like ``!ask is the image above real?``. i can see profile pictures too, like ``!ask what's my pfp?``. you get {questions} questions a day, and you never have to wait between them. after any other command on this page, wait a minute before using another one."),
            ("📝", "explain {question}", f"like ``!ask``, but i go into more detail, about 8 sentences. you get {claude.command_limits['explain']} a day, and they count toward your {questions} questions."),
            ("🗨️", "comment", "reply to any message or image with ``!comment`` and i'll tell you what i think of it. you can add a question after it, like ``!comment is this true?``, or just ask one on its own. it shares ``!ask``'s limits."),
            ("⚖️", "settle {argument}", f"i read the last {claude.history_limit} messages and decide who's right and why, in about 3 sentences. tell me what it's about, like ``!settle ash says gary cheated, is he right?``, or just name or tag two people. ``!settle am i right or was ash right?`` works too. name or tag one to settle it between you and them, or nobody and i'll find the argument myself. you get {settles} a day."),
            ("🧐", "review {focus}", f"i read the last {claude.history_limit} messages and give the chat a quick review in about 3 sentences, with a score out of 10. ask something, like ``!review who was the funniest?``, and i'll just answer that. you get {reviews} a day."),
        ),
    },
)
