'''Settings for Marnie's AI commands: !ask, !explain, !comment, !settle, and !review.

The API key is read from ANTHROPIC_API_KEY in .env. These limits keep the bill small and predictable.'''

model = "claude-opus-5-6"

# Thinking depth. "low" is plenty for chat and keeps each answer cheap.
effort = "low"

# Hard caps on how many tokens one answer may use, thinking included.
# The prompt asks for short answers; these only stop a runaway answer.
max_tokens = {
    "ask": 1500,
    "explain": 2000,
    "comment": 1500,
    "settle": 2500,
    "review": 2500,
}

# Spending limits. Each command belongs to one group, and each group has its own
# cooldown per person, daily limit per person, and daily limit for the whole bot.
# A use counts as soon as the command is typed, and is given back if the answer fails.
# !settle and !review read 100 messages, so they cost
# about twice as much as a question (about 2 cents) and get smaller limits.
# Worst case for a whole day, with every limit used up: about $2.50, plus a little for member lookups.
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
# messages, sent within this many minutes, and at most this many characters of them.
# That adds about 0.3 cents to a question in a busy channel, and never more than about 0.5.
# A message can be longer here than in !settle, so that a whole !explain answer fits.
context_limit = 20
context_minutes = 60
context_max_characters = 3000
context_max_message_characters = 1000

# !settle and !review read up to this many recent messages in the channel,
# and send at most this many characters of them.
history_limit = 100
history_max_characters = 8000
history_max_message_characters = 400

# When someone types words after !settle or !review, the names of at most this many
# members are sent too, so Claude can tell who they mean.
member_list_max = 100

# In a server, every AI command may look up members (usernames, nicknames, ids) when it
# needs to know who someone is. Each lookup is one more request, usually about a cent.
max_lookups = 2
