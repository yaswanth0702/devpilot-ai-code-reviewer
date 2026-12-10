def add_tag(tag, tags=None):
    """When tags is omitted, start a new independent list."""
    if tags is None:
        tags = []
    tags.append(tag)
    return tags
