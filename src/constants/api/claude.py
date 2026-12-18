'''Settings for Marnie's AI commands: !ask, !explain, !comment, !settle, and !review.

The API key is read from ANTHROPIC_API_KEY in .env. These limits keep the bill small and predictable.'''

model = "claude-opus-5-5"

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
# Worst case for a whole day, with every limit used up: about $2, plus a little for member lookups.
groups = {
    "ask": "questions",
    "explain": "questions",
    "comment": "questions",
    "settle": "settles",
    "review": "reviews",
}

limits = {
    "questions": {"cooldown_seconds": 150, "per_user": 10, "total": 100},
    "settles": {"cooldown_seconds": 150, "per_user": 5, "total": 20},
    "reviews": {"cooldown_seconds": 600, "per_user": 3, "total": 10},
}

# After any AI command, a person waits this long before using any other one.
# A group's own cooldown above can be longer, like !review's 10 minutes between reviews.
shared_cooldown_seconds = 150

# Commands with their own daily limit per person, on top of their group's. Each use still
# counts toward the group, so 3 !explains leave 7 of someone's 10 questions.
command_limits = {
    "explain": 3,
}

# Longest question someone may ask, in characters.
max_question_length = 1000

# !comment reads at most this many characters of the message it replies to.
comment_max_characters = 2000

# !settle and !review read up to this many recent messages in the channel,
# and send at most this many characters of them.
history_limit = 100
history_max_characters = 8000
history_max_message_characters = 400

# When someone types words after !settle or !review, the names of at most this many
# members are sent too, so Claude can tell who they mean.
member_list_max = 100

# In a server, every AI command may look up members (usernames, nicknames, ids) when it
# needs to know who someone is. Each lookup is one more request, usually under a cent.
max_lookups = 2
