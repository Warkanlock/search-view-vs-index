"""Deterministic fake records. Same seed, same rows, on any machine.

All words are built from syllables, so no real name of a person or a company
is used on purpose. Word frequency follows a Zipf curve, like real text.
"""
import itertools
import random
from datetime import datetime, timedelta, timezone

from .spec import TENANTS, TYPES

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)
SYLLABLES = [c + v for c in "bdfgklmnprstvz" for v in "aeiou"]


def _words(seed, n, sizes):
    rng, seen = random.Random(seed), {}
    while len(seen) < n:
        seen["".join(rng.choices(SYLLABLES, k=rng.choice(sizes)))] = None
    return list(seen)


def _zipf(n, s=1.0):
    return list(itertools.accumulate(1 / (k + 1) ** s for k in range(n)))


WORDS = _words("words", 20_000, (2, 3, 4))
NAMES = [w.capitalize() for w in _words("names", 3_000, (3, 4))]
CITIES = [w.capitalize() + "ville" for w in _words("cities", 800, (2, 3))]
_pairs = random.Random("companies")
COMPANIES = [" ".join(_pairs.sample(NAMES, 2)) for _ in range(60_000)]

W_WORDS, W_CITIES = _zipf(len(WORDS)), _zipf(len(CITIES))
W_COMPANIES, W_TENANTS = _zipf(len(COMPANIES), 0.6), _zipf(TENANTS)


def _column(kind, rng, first_id, n):
    if kind.startswith("code:"):
        return [f"{kind[5:]}{i:08d}" for i in range(first_id, first_id + n)]
    if kind.startswith("text"):
        size = int(kind[4:])
        words = iter(rng.choices(WORDS, cum_weights=W_WORDS, k=size * n))
        return [" ".join(group) for group in zip(*[words] * size)]
    if kind == "company":
        return rng.choices(COMPANIES, cum_weights=W_COMPANIES, k=n)
    if kind == "city":
        return rng.choices(CITIES, cum_weights=W_CITIES, k=n)
    if kind == "person":
        return [f"{a} {b}" for a, b in zip(rng.choices(NAMES, k=n), rng.choices(NAMES, k=n))]
    if kind == "email":
        return [f"{a.lower()}@example.com" for a in rng.choices(NAMES, k=n)]
    raise ValueError(kind)


def rows(record_type, first_id, n):
    """Rows [first_id, first_id + n) of one type, ready for COPY."""
    rng = random.Random(f"{record_type}:{first_id}")
    tenants = rng.choices(range(1, TENANTS + 1), cum_weights=W_TENANTS, k=n)
    created = [NOW - timedelta(seconds=rng.randrange(3 * 365 * 86400)) for _ in range(n)]
    columns = [_column(kind, rng, first_id, n) for _, kind in TYPES[record_type][1]]
    return zip(range(first_id, first_id + n), tenants, (c.isoformat() for c in created), *columns)
