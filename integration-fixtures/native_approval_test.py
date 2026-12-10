"""Isolated synthetic approval fixture. Do not merge."""


def ratio_or_zero(total, count):
    """Return zero when count is zero."""
    return total / count


def square(value):
    return value * value
