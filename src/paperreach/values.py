"""Validation shared by operator-facing records."""
import re


class Rejected(ValueError):
    """An operator can correct the input and submit a new request."""


def key(value, field):
    if not isinstance(value, str) or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,63}', value):
        raise Rejected(f'{field} must be an identifier of 1–64 characters')
    return value


def integer(value, field, *, minimum=-10**16, maximum=10**16):
    if type(value) is not int or not minimum <= value <= maximum:
        raise Rejected(f'{field} must be an integer between {minimum} and {maximum}')
    return value


def boolean(value, field):
    if type(value) is not bool:
        raise Rejected(f'{field} must be a boolean')
    return value


def label(value, field):
    if not isinstance(value, str) or not value.strip() or len(value) > 160:
        raise Rejected(f'{field} must contain 1–160 characters')
    return value.strip()


def record(data, required, optional=()):
    if not isinstance(data, dict):
        raise Rejected('record must be an object')
    absent = set(required) - data.keys()
    excess = data.keys() - set(required) - set(optional)
    if absent or excess:
        raise Rejected(f'missing fields {sorted(absent)}, unexpected fields {sorted(excess)}')
    return data
