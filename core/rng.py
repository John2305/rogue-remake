"""Random number generators (docs/spec/01-rng-and-init.md §1).

The original:
    #define RN (((seed = seed*11109+13849) >> 16) & 0xffff)      /* extern.h */
    int rnd(int range) { return range == 0 ? 0 : abs((int) RN) % range; }   /* main.c */
    roll(number, sides): sum of `number` times rnd(sides)+1           /* main.c */
    spread(nm) = nm - nm/20 + rnd(nm/10)                              /* misc.c */

seed is a C 32-bit signed int; multiply-add overflow wraps around in two's complement (quirk Q-01).

There is also an interface generator ui_rng (quirk Q-02, spec 01 §1.5): the same algorithm, seeded with a value
derived from the game seed by derive_ui_seed(); used only by calls that affect nothing but the display.
"""

from __future__ import annotations

_M32 = 0xFFFFFFFF


def to_int32(v: int) -> int:
    """Truncate any integer to a 32-bit signed integer (C int wrap-around)."""
    v &= _M32
    return v - 0x100000000 if v & 0x80000000 else v


def c_div(a: int, b: int) -> int:
    """C integer division (truncates toward zero)."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


def derive_ui_seed(seed: int) -> int:
    """Derive the interface generator's seed from the game seed (spec 01 §1.5)."""
    h = (to_int32(seed) + 0x9E3779B9) & _M32
    h ^= h >> 16
    h = (h * 0x85EBCA6B) & _M32
    h ^= h >> 13
    h = (h * 0xC2B2AE35) & _M32
    h ^= h >> 16
    return to_int32(h)


class RNG:
    """The original's linear congruential generator."""

    __slots__ = ("seed",)

    def __init__(self, seed: int) -> None:
        self.seed = to_int32(seed)

    def rn(self) -> int:
        """Macro RN: advance once and return 0..65535."""
        s = (self.seed * 11109 + 13849) & _M32
        if s & 0x80000000:
            s -= 0x100000000
        self.seed = s
        return (s >> 16) & 0xFFFF          # Python's >> on negative numbers is an arithmetic shift, as in C

    def rnd(self, range_: int) -> int:
        """rnd(range): returns 0 and does **not** advance seed when range == 0."""
        if range_ == 0:
            return 0
        r = self.rn()                      # never negative, abs() has no effect
        return r % abs(range_)             # C's %: the sign follows the dividend (non-negative)

    def roll(self, number: int, sides: int) -> int:
        """roll(number, sides): 0 with no random number used when number == 0 (as in the original); for
        number < 0 the original main.c `while (number--)` would loop about 2^32 times, which never happens in a
        real game, and the remake treats it as 0 (spec 01 §1.1)."""
        total = 0
        while number > 0:
            total += self.rnd(sides) + 1
            number -= 1
        return total

    def spread(self, nm: int) -> int:
        """spread(nm) = nm - nm/20 + rnd(nm/10) (integer division)."""
        return nm - c_div(nm, 20) + self.rnd(c_div(nm, 10))

    def state(self) -> int:
        return self.seed


def make_rngs(seed: int) -> tuple[RNG, RNG]:
    """Returns (game generator, interface generator)."""
    s = to_int32(seed)
    return RNG(s), RNG(derive_ui_seed(s))
