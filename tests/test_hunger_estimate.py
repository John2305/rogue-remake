"""The hunger estimate's residue constraint."""

from __future__ import annotations

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from core import Game  # noqa: E402


class HungerResidueTest(unittest.TestCase):
    """With the number known exactly before losing control and a fixed use d per turn, the player can work out the
    exact value when a line is crossed, so the number is shown."""

    def _known_ring(self, g, which):
        from core.const import LEFT
        gg = g._g
        ring = next(o for o in gg.pack)
        ring.o_type = "="
        ring.o_which = which
        gg.ring_info[which].oi_know = True
        gg.cur_ring[LEFT] = ring
        return gg

    def test_exact_after_sleep_with_fixed_ring(self):
        from core.daemons import _food_est_turn, _food_use_range, food_estimate
        from core.const import R_REGEN
        shown = set()
        for unseen in (1, 3, 7, 12):
            g = Game(4)
            gg = self._known_ring(g, R_REGEN)
            d, d2 = _food_use_range(gg)
            self.assertEqual(d, d2)
            self.assertGreaterEqual(d, 2)
            truth = 401
            gg.food_lo = gg.food_hi = truth
            for _ in range(unseen):
                gg.food_unseen = True
                _food_est_turn(gg, None, d, d)
                truth -= d
            self.assertEqual(food_estimate(gg), (None, "time"))       # after waking up: unknown how many turns were slept
            while truth - d >= 300:
                _food_est_turn(gg, None, d, d)
                truth -= d
                self.assertLessEqual(gg.food_lo, truth)
                self.assertGreaterEqual(gg.food_hi, truth)
            truth -= d
            _food_est_turn(gg, "hungry", d, d)
            self.assertEqual(food_estimate(gg), (truth, ""))          # line crossed: the window is d wide and only one value fits the residue
            shown.add(truth)
        self.assertEqual(len(shown), 1, shown)                         # independent of how many turns were slept (same residue)

    def test_amulet_zero_use_sleep_keeps_number(self):
        from core.daemons import _food_est_turn, food_estimate
        g = Game(4)
        gg = g._g
        gg.food_lo = gg.food_hi = 700
        for _ in range(5):
            gg.food_unseen = True
            _food_est_turn(gg, None, 0, 0)                             # wearing the amulet, no rings: a use of 0 per turn
        self.assertEqual(food_estimate(gg), (700, ""))

    def test_no_residue_from_range(self):
        """Not exact before losing control (after eating): still cannot be worked out."""
        from core.daemons import _food_est_turn, food_estimate
        g = Game(4)
        gg = g._g
        gg.food_lo, gg.food_hi = 381, 421
        gg.food_unseen = True
        _food_est_turn(gg, None, 3, 3)
        while gg.food_hi >= 303:
            _food_est_turn(gg, None, 3, 3)
        _food_est_turn(gg, "hungry", 3, 3)
        self.assertEqual(food_estimate(gg), (None, "time"))

    def test_real_games_never_wrong(self):
        """In random games the number shown always equals the real value."""
        import random
        rnd = random.Random(7)
        keys = "hjklyubn" * 3 + "s" * 6 + "."
        from core.const import R_REGEN, R_SEARCH
        for seed in range(1, 9):
            g = Game(seed)
            gg = g._g
            if seed % 2:                                               # wearing a known ring with a fixed use
                self._known_ring(g, R_REGEN if seed % 4 == 1 else R_SEARCH)
                gg.food_lo = gg.food_hi = gg.food_left
            for _ in range(1500):
                if g.over:
                    break
                k = rnd.choice(keys) if g.waiting.kind == "command" else "\x1b"
                if rnd.random() < 0.01:
                    gg.no_command = rnd.randint(2, 9)
                g.send(k)
                v = g.view()
                if v.hunger_left is not None:
                    self.assertEqual(v.hunger_left, g.truth().player.food_left)


class _FrontBase(unittest.TestCase):
    def setUp(self):
        import shutil
        import sys
        import tempfile
        from frontend.i18n import set_language
        from frontend.saves import SaveStore
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        sys.path.insert(0, os.path.join(root, "tools"))
        self.dir = tempfile.mkdtemp(prefix="rogue_test_packb_")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.store = SaveStore(os.path.join(self.dir, "saves"))
        set_language("en")
        self.addCleanup(set_language, "en")

    def session(self, preset="modern", settings=None):
        from frontend.bindings import Bindings
        from frontend.session import Session
        if settings is not None:
            settings.keys_chosen = True
        return Session(self.store, seed_fn=lambda: 4321, bindings=Bindings({"preset": preset}),
                       settings=settings)

    def draw(self, s):
        import pygame
        from frontend.render import H, Renderer, W
        pygame.init()
        pygame.display.set_mode((8, 8))
        if not hasattr(self, "_r"):
            self._r = Renderer()
        self._r.draw(pygame.Surface((W, H)), s)


if __name__ == "__main__":
    unittest.main()
