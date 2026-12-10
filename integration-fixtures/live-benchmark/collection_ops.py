def last_or_none(items):
    """Return the last item or None if empty."""
    if not items:
        return None
    return items[len(items)]
