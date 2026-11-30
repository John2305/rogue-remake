"""Reference vectors of the random number generator (docs/spec/01-rng-and-init.md §1.2, §1.5)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.rng import RNG, derive_ui_seed, make_rngs, to_int32  # noqa: E402

# initial seed -> 6 times (new seed, RN), copied from spec 01 §1.2
VECTORS = {
    0: [(13849, 0), (153862390, 2347), (-139679449, 63404), (-1215791236, 46984),
        (1447319045, 22084), (-2090271470, 33640)],
    1: [(24958, 0), (277272271, 4230), (726121156, 11079), (531353965, 8107),
        (1526146330, 23287), (1723676507, 26301)],
    12345: [(137154454, 2092), (-1064546745, 49292), (-2004810468, 34945),
            (-2034045403, 34498), (-387423822, 59624), (-333994157, 60439)],
    -1: [(2740, 0), (30452509, 464), (-1005480054, 50193), (1332030859, 20325),
         (1368491760, 20881), (-1609252151, 40980)],
    2147483647: [(-2147480908, 32768), (-2117031139, 33232), (1142003594, 17425),
                 (-815452789, 53093), (-778991888, 53649), (538231497, 8212)],
}

# reference values from spec 01 §1.5
UI_SEEDS = {0: -1832243442, 1: -1767835285, 12345: 1200724404,
            -1: 920564995, 2147483647: 849629901}


class TestRN(unittest.TestCase):
    def test_reference_vectors(self):
        for start, steps in VECTORS.items():
            r = RNG(start)
            for i, (seed, rn) in enumerate(steps):
                got = r.rn()
                self.assertEqual((r.seed, got), (seed, rn), f"seed {start} step {i + 1}")

    def test_rnd_zero_does_not_advance(self):
        r = RNG(12345)
        self.assertEqual(r.rnd(0), 0)
        self.assertEqual(r.seed, 12345)

    def test_rnd_one_advances(self):
        r = RNG(12345)
        self.assertEqual(r.rnd(1), 0)
        self.assertEqual(r.seed, 137154454)

    def test_rnd_modulo(self):
        r = RNG(12345)
        # RN is 2092, 49292, 34945 in turn
        self.assertEqual(r.rnd(10), 2092 % 10)
        self.assertEqual(r.rnd(7), 49292 % 7)
        self.assertEqual(r.rnd(-3), 34945 % 3)   # C's % with a negative divisor

    def test_roll(self):
        r = RNG(12345)
        self.assertEqual(r.roll(3, 6), (2092 % 6 + 1) + (49292 % 6 + 1) + (34945 % 6 + 1))
        r = RNG(12345)
        self.assertEqual(r.roll(4, 0), 4)        # rnd(0)+1 = 1, no advance
        self.assertEqual(r.seed, 12345)
        self.assertEqual(r.roll(0, 8), 0)
        self.assertEqual(r.seed, 12345)

    def test_spread(self):
        r = RNG(12345)
        self.assertEqual(r.spread(2), 2)         # rnd(0)
        self.assertEqual(r.seed, 12345)
        self.assertEqual(r.spread(70), 70 - 3 + 2092 % 7)

    def test_int32(self):
        self.assertEqual(to_int32(2 ** 31), -2 ** 31)
        self.assertEqual(to_int32(-2 ** 31 - 1), 2 ** 31 - 1)
        self.assertEqual(RNG(2 ** 32 + 5).seed, 5)


class TestUiRng(unittest.TestCase):
    def test_derive(self):
        for s, ui in UI_SEEDS.items():
            self.assertEqual(derive_ui_seed(s), ui)

    def test_make_rngs_independent(self):
        g, u = make_rngs(12345)
        self.assertEqual(g.seed, 12345)
        self.assertEqual(u.seed, UI_SEEDS[12345])
        u.rnd(100)
        self.assertEqual(g.seed, 12345)


if __name__ == "__main__":
    unittest.main()
