"""Synthetic live review demonstration. Not application code. Do not merge."""


def average_or_zero(values):
    """Return zero for empty input, otherwise return the arithmetic mean."""
    return sum(values) / len(values)


def last_or_none(items):
    """Return the last item, or None for an empty list."""
    if not items:
        return None
    return items[len(items)]


def append_label(label, labels=[]):
    """When labels is omitted, return a fresh list containing label."""
    labels.append(label)
    return labels


def double(value):
    """Return twice the input."""
    return value * 2
