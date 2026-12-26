# SPDX-License-Identifier: GPL-3.0-or-later
"""GTK-independent lexicographic fractional indexing for shape z-order.

Uses base-36 lowercase digits (``0-9a-z``) so keys sort identically in Python,
JSON, PostgreSQL ``COLLATE "C"``, and JavaScript.
"""

ALPHABET = '0123456789abcdefghijklmnopqrstuvwxyz'
BASE = len(ALPHABET)
_CHAR_TO_IDX = {ch: idx for idx, ch in enumerate(ALPHABET)}
ZERO = ALPHABET[0]
MID = ALPHABET[BASE // 2]  # 'i'


def _digit_value(key: str, index: int, default: int) -> int:
    if index >= len(key):
        return default
    return _CHAR_TO_IDX[key[index]]


def _strip_trailing_zeros(key: str) -> str:
    stripped = key.rstrip(ZERO)
    return stripped if stripped else ZERO


def key_between(a: str | None, b: str | None) -> str:
    """Return a key strictly between ``a`` and ``b`` under ASCII string order.

    Pass ``a=None`` to generate a key before ``b``, ``b=None`` to generate one
    after ``a``, or both ``None`` for the initial key.
    """
    if a is None and b is None:
        return MID

    if a is not None and b is not None and a >= b:
        raise ValueError(f'expected a < b, got {a!r} >= {b!r}')

    if a is None:
        # Generate a key strictly less than b (avoiding empty or all-zero dead ends).
        assert b is not None
        prefix: list[str] = []
        idx = 0
        while True:
            hi = _digit_value(b, idx, 0)
            if hi > 1:
                prefix.append(ALPHABET[hi // 2])
                return ''.join(prefix)
            if hi == 1:
                prefix.append(ZERO)
                # Append a midpoint digit after the zero so key < b strictly.
                prefix.append(MID)
                return ''.join(prefix)
            prefix.append(ZERO)
            idx += 1

    if b is None:
        # Generate a key strictly greater than a.
        prefix = []
        idx = 0
        while True:
            lo = _digit_value(a, idx, 0)
            if lo < BASE - 1:
                prefix.append(ALPHABET[lo + (BASE - lo) // 2])
                return ''.join(prefix)
            prefix.append(ALPHABET[BASE - 1])
            idx += 1

    # Both a and b are provided with a < b.
    prefix = []
    idx = 0
    while True:
        lo = _digit_value(a, idx, 0)
        hi = _digit_value(b, idx, BASE)
        if lo == hi:
            prefix.append(ALPHABET[lo])
            idx += 1
            continue
        if hi - lo > 1:
            prefix.append(ALPHABET[lo + (hi - lo) // 2])
            return _strip_trailing_zeros(''.join(prefix))
        # Adjacent digits: keep lo and move strictly between the tail of a and the ceiling.
        prefix.append(ALPHABET[lo])
        tail_idx = idx + 1
        while True:
            t_lo = _digit_value(a, tail_idx, 0)
            if t_lo < BASE - 1:
                prefix.append(ALPHABET[t_lo + (BASE - t_lo) // 2])
                return ''.join(prefix)
            prefix.append(ALPHABET[BASE - 1])
            tail_idx += 1


def generate_keys(count: int, start: str | None = None, end: str | None = None) -> list[str]:
    """Generate ``count`` strictly ascending keys between ``start`` and ``end``."""
    keys: list[str] = []
    prev = start
    for _ in range(count):
        key = key_between(prev, end)
        keys.append(key)
        prev = key
    return keys
