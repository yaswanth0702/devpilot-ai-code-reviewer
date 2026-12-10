def unique_words(words):
    """Return unique words in first-seen order."""
    return list(dict.fromkeys(words))
