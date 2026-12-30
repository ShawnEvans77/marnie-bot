'''Settings for Marnie's AI commands: !ask, !explain, !comment, !settle, and !review.

The API key is read from ANTHROPIC_API_KEY in .env. These limits keep the bill small and predictable.'''

model = "claude-opus-5-6"

# Thinking depth. "medium" is being tried out to see if answers get better. "low" is cheaper, because thinking is
# billed as output and counts toward max_tokens below.
effort = "medium"

# Hard caps on how many tokens one answer may use, thinking included.
# The prompt asks for short answers; these only stop a runaway answer.
max_tokens = {
    "ask": 1500,
    "explain": 2000,
    "comment": 1500,
    "settle": 2500,
    "review": 2500,
}

# How long one request to the API may take. The longest answer is 2,500 tokens, which takes 100 seconds even at
# a slow 25 tokens a second. The rest is for reading the prompt and its images, and for a fallback model
# starting over in the same request. The library's own limit is 10 minutes, too long to leave someone waiting.
request_seconds = 180

# How long connecting may take, so an outage is noticed right away.
connect_seconds = 5

# How many times the library retries a request that failed or took too long. Only once, because a request that
# took too long may still be charged for.
max_retries = 1

# Spending limits. Each command belongs to one group, and each group has its own
# cooldown per person, daily limit per person, and daily limit for the whole bot.
# A use counts as soon as the command is typed, and is given back if it fails before Claude responds.
# !settle and !review read 100 messages, so they cost
# about twice as much as a question (about 2 cents) and get smaller limits.
# These costs were worked out at low effort, so medium costs somewhat more.
# Worst case for a whole day, with every limit used up: about $3.70, plus a little for member lookups,
# about $8 more if every answer also looked at as many images as it may, about $1 more if every command
# was also about two profile pictures, and about 40 cents more if
# every command had links with very long previews. Images are sent again with each later request of the same
# answer, so looking someone up after opening them adds their cost again.
groups = {
    "ask": "questions",
    "explain": "questions",
    "comment": "questions",
    "settle": "settles",
    "review": "reviews",
}

limits = {
    "questions": {"cooldown_seconds": 60, "per_user": 20, "total": 100},
    "settles": {"cooldown_seconds": 60, "per_user": 3, "total": 20},
    "reviews": {"cooldown_seconds": 60, "per_user": 3, "total": 10},
}

# After any AI command except the ones in no_cooldown, a person waits this long before using another.
# A group's own cooldown above can be longer, which makes repeats of that group wait more.
shared_cooldown_seconds = 60

# Commands that never wait for a cooldown and never start one, so follow-ups can come right away.
# Their daily limits still apply, so this doesn't change the most a day can cost.
no_cooldown = {"ask"}

# Commands with their own daily limit per person, on top of their group's. Each use still
# counts toward the group, so 3 !explains leave 17 of someone's 20 questions.
command_limits = {
    "explain": 3,
}

# Longest question someone may ask, in characters.
max_question_length = 1000

# When a question or !comment replies to a message, at most this many characters of it are sent.
replied_max_characters = 2000

# !ask, !explain, and !comment also read the chat around them, so follow-ups make sense: up to this many
# messages, however old they are, and at most this many characters of them.
# That adds about 0.6 cents to a question, and never more than about 1.1.
# A message can be longer here than in !settle, so that a whole !explain answer fits.
context_limit = 50
context_max_characters = 7500
context_max_message_characters = 1000

# The time zone of the times Claude reads and writes. Her answers use Discord's timestamps, so everyone still
# sees their own.
time_zone = "America/New_York"

# !settle and !review read up to this many recent messages in the channel,
# and send at most this many characters of them.
history_limit = 100
history_max_characters = 8000
history_max_message_characters = 400

# Discord adds a preview to most links, like an X post's author, text, and photo. The words are sent with the
# message, up to this many characters for each link in the chat, which is about 0.05 cents. In the chat they
# count toward the limits above, so they never make a full chat cost more.
link_max_characters = 300

# The same for a link in the message a command replies to, or typed after the command itself. Several links
# also share replied_max_characters.
link_sent_max_characters = 1000

# When a chat is too long to send in full, previews may fill this much of it, or more if what people said leaves
# room, so that many links don't push out the chat. The newest messages keep their previews, or the ones closest
# to a replied message.
link_chat_share = 1 / 3

# A preview shows up a moment after its message. This is how long to wait for one after a command.
link_seconds = 4

# When someone types words after !settle or !review, the names of at most this many
# members are sent too, so Claude can tell who they mean.
member_list_max = 100

# Every AI command in a server is sent the names of at most this many channels. A server with 20 channels adds
# about 100 tokens to a request, which is about 0.05 cents.
channel_list_max = 100

# How long to wait for Discord to send a server's members, when Marnie doesn't have all of them yet.
member_seconds = 5

# In a server, every AI command may look up members (usernames, nicknames, ids) when it
# needs to know who someone is, and any of them may open an image from the chat or a profile picture. Each time
# is one more request, usually about a cent, and this is the most of them per answer.
max_lookups = 2

# The most images one answer may look at. An image attached to the command, or to the message it
# replies to, is sent right away, and so is the photo of a post linked there. The rest of the chat's
# images are only opened if Claude asks to, and so are profile pictures, except the ones below. A plain !review can't open any, because a channel full of
# memes would cost too much.
# !ask, !settle, and a !review with a question are meant to look at every image the answer depends on, so 10 is
# only a safety cap. The chat they read could hold hundreds, and without a cap one question about all of them
# could cost dollars.
max_images = {
    "ask": 10,
    "explain": 1,
    "comment": 1,
    "settle": 10,
    "review": 0,
    "review_question": 10,
}

# Images are shrunk until their long side is this many pixels, which makes most of them cost about
# 0.3 cents. In a test on 2026-12-27, Opus 5.6 still read everything in tweets, code, tables, and
# diagrams at 1000, but at 768 it got a third of the code from a 1440p screen wrong.
image_long_side = 1000

# A long screenshot stops shrinking when its short side gets this small, so its text stays readable.
# The API shrinks anything longer than the max side by itself. No image costs more than about 0.6 cents.
image_short_side = 460
image_max_side = 2576

# The width of a profile picture sent to Claude. It has to be a power of 2. At 512 one costs about 0.14 cents.
profile_picture_size = 512

# When a command is clearly about someone's profile picture, like "rate my pfp", it's sent right away, up to this
# many of them. They don't count toward max_images, or "would the image above be a good pfp for me?" couldn't
# open that image. Sending one costs far less than the extra request it takes Claude to ask for it.
profile_pictures_sent = 2

# Bigger files aren't used, and images with more pixels aren't opened. An uploaded file that's too big isn't
# even downloaded, but Discord doesn't say how big a linked one is before that. Render's free server has
# 512 MB of memory, she uses about 210 of it, and opening a WebP this big takes about 200 more. A JPEG
# can be read at a smaller size, so it may have more pixels, like the 48 million of a phone photo.
image_max_bytes = 20_000_000
image_max_pixels = 12_500_000
image_max_jpeg_pixels = 50_000_000

# How long downloading an image may take, and all the images of one answer together. They're downloaded one
# after another, so without the second limit, 10 slow ones would keep someone waiting for minutes.
image_seconds = 15
all_images_seconds = 30
