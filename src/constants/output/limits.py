'''Limits the commands use and the help menu mentions. The AI commands' limits are in constants/api/claude.py.'''

# !wc and !top read up to this many recent messages in a channel.
chat_messages = 10000

# How many people !top and !topmute list.
top_people = 3

# How long people have to answer !wtp.
wtp_seconds = 30
