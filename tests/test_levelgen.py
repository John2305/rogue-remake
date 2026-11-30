"""Basic checks: start-up initialisation, dungeon generation does not crash, the same seed gives the same result."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import Game  # noqa: E402
from core.const import AMULET, STAIRS, step_ok  # noqa: E402

SEEDS = (1, 2, 3, 12345, -987654321)
LEVELS = 26


def run_levels(seed):
    """Go down level after level to level 26 from the start, returning each level's state hash."""
    game = Game(seed)
    digests = [game.state_digest()]
    for _ in range(LEVELS - 1):
        game._debug_descend()
        digests.append(game.state_digest())
    return game, digests


class TestInit(unittest.TestCase):
    def test_starting_pack(self):
        g = Game(12345)._g
        self.assertEqual([o.o_packch for o in g.pack], list("abcde"))
        self.assertEqual([o.o_type for o in g.pack], [":", "]", ")", ")", ")"])
        arrows = g.pack[4]
        self.assertTrue(25 <= arrows.o_count <= 39)
        self.assertEqual(arrows.o_group, 2)
        self.assertEqual(g.inpack, 5)
        self.assertIs(g.cur_weapon, g.pack[2])
        self.assertIs(g.cur_armor, g.pack[1])

    def test_name_tables(self):
        g = Game(12345)._g
        self.assertEqual(len(set(g.p_colors)), 14)
        self.assertEqual(len(set(g.r_stones)), 14)
        self.assertEqual(len(set(g.ws_made)), 14)
        self.assertTrue(all(g.s_names))
        # After init_probs the probability tables are cumulative, ending at 100
        for info in (g.things, g.pot_info, g.scr_info, g.ring_info, g.ws_info, g.arm_info):
            self.assertEqual(info[-1].oi_prob, 100)
        self.assertEqual(g.weap_info[8].oi_prob, 100)

    def test_daemons_registered(self):
        g = Game(1)._g
        funcs = [d.d_func for d in g.d_list[:4]]
        self.assertEqual(funcs, ["runners", "doctor", "swander", "stomach"])
        self.assertTrue(67 <= g.d_list[2].d_time <= 73)


class TestLevelGen(unittest.TestCase):
    def test_26_levels_no_crash(self):
        for seed in SEEDS:
            game, _ = run_levels(seed)
            g = game._g
            self.assertEqual(g.level, LEVELS)
            # level 26 always has the amulet
            self.assertTrue(any(o.o_type == AMULET for o in g.lvl_obj), seed)
            self.assertFalse([r for r in g.log if r.kind in ("bizarre_place", "connectivity")],
                             seed)

    def test_level_invariants(self):
        for seed in SEEDS:
            game = Game(seed)
            for lv in range(1, LEVELS + 1):
                if lv > 1:
                    game._debug_descend()
                g = game._g
                hy, hx = g.hero.y, g.hero.x
                self.assertTrue(step_ok(g.chat(hy, hx)), (seed, lv))
                self.assertEqual(g.screen.mvinch(hy, hx), "@", (seed, lv))
                self.assertEqual(g.chat(g.stairs.y, g.stairs.x), STAIRS, (seed, lv))
                for m in g.mlist:
                    self.assertIs(g.moat(m.t_pos.y, m.t_pos.x), m)
                for o in g.lvl_obj:
                    self.assertTrue(1 <= o.o_pos.y <= 22 and 0 <= o.o_pos.x <= 79)
                rows = game.render_truth().split("\n")
                self.assertEqual(len(rows), 24)
                self.assertTrue(all(len(r) == 80 for r in rows))
                self.assertEqual(len(game.view().screen), 24)

    def test_same_seed_same_result(self):
        for seed in SEEDS:
            _, d1 = run_levels(seed)
            _, d2 = run_levels(seed)
            self.assertEqual(d1, d2, seed)

    def test_different_seeds_differ(self):
        self.assertNotEqual(Game(1).state_digest(), Game(2).state_digest())


if __name__ == "__main__":
    unittest.main()
