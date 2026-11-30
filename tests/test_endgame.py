"""Experience and levels, maximum hit points, death and the tombstone, quitting, the value of items when winning,
saving and loading."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import Game, GameOptions, load_game  # noqa: E402
from core.const import AMULET, FOOD, POTION, STICK, ISKNOW, P_HEALING  # noqa: E402
from core.misc import check_level  # noqa: E402
from core.pack import add_pack  # noqa: E402
from core.things import new_item  # noqa: E402
from core.rip import death, killname  # noqa: E402
from core.io import GameOver  # noqa: E402


class TestLevels(unittest.TestCase):
    def test_check_level(self):
        game = Game(1)
        g = game._g
        g.pstats.s_exp = 10
        hp0 = g.pstats.s_maxhp
        check_level(g)
        self.assertEqual(g.pstats.s_lvl, 2)
        self.assertGreater(g.pstats.s_maxhp, hp0)
        self.assertLessEqual(g.pstats.s_maxhp, hp0 + 10)
        self.assertEqual(g.messages[-1], "Welcome to level 2")
        g.pstats.s_exp = 1300
        check_level(g)
        self.assertEqual(g.pstats.s_lvl, 9)

    def test_wraith_drain_default_and_fix(self):
        from core.fight import attack
        from core.monsters import new_monster, new_monster_thing
        from core.state import Coord
        for fix in (False, True):
            game = Game(3, GameOptions(fix_wraith_drain=fix))
            g = game._g
            g.pstats.s_exp = 50          # level 4 (40..79)
            check_level(g)
            self.assertEqual(g.pstats.s_lvl, 4)
            tp = new_monster_thing(g)
            new_monster(g, tp, "W", Coord(g.hero.y, g.hero.x + 1))
            g.pstats.s_hpt = g.pstats.s_maxhp = 1000
            for _ in range(400):
                lvl0 = g.pstats.s_lvl
                attack(g, tp)
                if g.pstats.s_lvl < lvl0:
                    break
            self.assertEqual(g.pstats.s_lvl, 3)
            check_level(g)
            # As in the original (Q-27): experience is set to the level-4 threshold + 1, and the next check brings level 4 back
            self.assertEqual(g.pstats.s_lvl, 3 if fix else 4)


class TestEndings(unittest.TestCase):
    def test_death_screen_and_score(self):
        game = Game(5)
        g = game._g
        g.purse = 105
        with self.assertRaises(GameOver) as cm:
            death(g, "H")
        d = cm.exception.detail
        self.assertEqual(d["score"], 95)              # minus 10%
        self.assertEqual(d["flags"], 0)
        self.assertEqual(d["killer"], "a hobgoblin")
        self.assertEqual(d["level"], 1)
        scr = d["screen"]
        self.assertIn("REST", scr[10])
        self.assertIn("95 Au", scr[15])
        self.assertIn("hobgoblin", scr[17])

    def test_killnames(self):
        g = Game(1)._g
        self.assertEqual(killname(g, "s", True), "starvation")
        self.assertEqual(killname(g, "a", True), "an arrow")
        self.assertEqual(killname(g, "h", False), "hypothermia")
        self.assertEqual(killname(g, "E", True), "an emu")

    def test_starvation(self):
        game = Game(9)
        g = game._g
        g.food_left = -849
        for d in g.d_list:
            if d.d_func in ("swander", "rollwand"):
                d.d_type = 0
        g.pstats.s_hpt = g.pstats.s_maxhp = 100000
        for m in list(g.mlist):
            g.set_moat(m.t_pos.y, m.t_pos.x, None)
        g.mlist.clear()
        for _ in range(50):
            if game.over:
                break
            game.send(".")
        self.assertTrue(game.over)
        self.assertEqual(game.result["monst"], "s")
        self.assertEqual(game.result["killer"], "starvation")

    def test_quit_no_penalty(self):
        game = Game(5)
        game._g.purse = 105
        game.send("Qy")
        self.assertEqual(game.result["score"], 105)
        self.assertEqual(game.result["flags"], 1)

    def test_total_winner(self):
        game = Game(11)
        g = game._g
        g.level = 1
        g.max_level = 26
        am = new_item(g)
        am.o_type = AMULET
        add_pack(g, am, True)
        p = new_item(g)
        p.o_type = POTION
        p.o_which = P_HEALING
        p.o_count = 2
        add_pack(g, p, True)
        g.purse = 500
        g.hero.copy_from(g.stairs)
        game.send("<")
        self.assertTrue(game.over)
        r = game.result
        self.assertEqual(r["reason"], "won")
        self.assertEqual(r["flags"], 2)
        self.assertEqual(r["level"], 26)
        worth = {i["letter"]: i["worth"] for i in r["items"]}
        self.assertEqual(worth[am.o_packch], 1000)
        self.assertEqual(worth[p.o_packch], 130 * 2 // 2)       # unidentified: half
        self.assertEqual(r["score"], 500 + sum(worth.values()))

    def test_amulet_up_stairs(self):
        game = Game(12)
        g = game._g
        g.level = 5
        am = new_item(g)
        am.o_type = AMULET
        add_pack(g, am, True)
        g.hero.copy_from(g.stairs)
        r = game.send("<")
        self.assertEqual(g.level, 4)
        self.assertIn("You feel a wrenching sensation in your gut", r.messages)


class TestSave(unittest.TestCase):
    def test_save_command_and_load(self):
        game = Game(42)
        game.send("hjkl")
        game.send("s")
        game.send("S")
        self.assertEqual(game.waiting.kind, "yesno")
        r = game.send("y")
        self.assertTrue(game.over)
        self.assertEqual(game.result["reason"], "saved")
        loaded = load_game(game.save_recording.to_json())
        ref = Game(42)
        ref.send("hjkl")
        ref.send("s")
        self.assertEqual(loaded.state_digest(), ref.state_digest())
        self.assertFalse(loaded.over)

    def test_save_cancel(self):
        game = Game(42)
        game.send("S\x1b")
        self.assertFalse(game.over)
        self.assertEqual(game.waiting.kind, "command")

    def test_save_string(self):
        game = Game(8)
        game.send("jjjj")
        again = load_game(game.save_string())
        self.assertEqual(again.state_digest(), game.state_digest())


if __name__ == "__main__":
    unittest.main()
