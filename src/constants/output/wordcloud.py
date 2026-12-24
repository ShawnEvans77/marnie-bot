'''Constants used when generating word clouds.'''

# Left out of word clouds, along with the wordcloud library's own list.
extra_stopwords = {
    "im", "ive", "ill", "id", "dont", "didnt", "doesnt", "cant", "couldnt",
    "thats", "theres", "youre", "youve", "youll", "theyre", "weve", "whats",
    "would", "could", "also", "like", "just", "yeah", "yes", "nah", "lol",
    "ok", "okay", "got", "get", "one", "two", "really", "much", "thing",
    "know", "new", "even", "people",
}

# Words on the library's list, like "she'll", that spell a different word without their apostrophe.
# Chat words lose their apostrophes before they are counted, so leaving these out would hide the real word.
real_words = {"hell", "shed", "shell", "wed"}
