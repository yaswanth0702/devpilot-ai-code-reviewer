def mean_or_none(values):
    """Return the mean or None for empty input."""
    if not values:
        return None
    return sum(values) / len(values)
