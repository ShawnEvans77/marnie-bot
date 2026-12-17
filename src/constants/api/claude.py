'''Settings for Marnie's AI commands: !ask, !explain, and !settle.

The API key is read from ANTHROPIC_API_KEY in .env. These limits keep the bill small and predictable.'''

model = "claude-sonnet-5-5"

# Thinking depth. "low" is plenty for chat and keeps each answer cheap.
effort = "low"

# Hard caps on how many tokens one answer may use, thinking included.
# The prompt asks for short answers; these only stop a runaway answer.
max_tokens = {
    "ask": 1500,
    "explain": 2000,
    "settle": 1500,
}

# Spending limits. A question counts toward them as soon as it is asked.
cooldown_seconds = 30
daily_limit_per_user = 20
daily_limit_total = 100

# Longest question someone may ask, in characters.
max_question_length = 1000

# !settle reads up to this many recent messages in the channel,
# and sends at most this many characters of them.
settle_history_limit = 100
settle_max_characters = 8000
settle_max_message_characters = 400
