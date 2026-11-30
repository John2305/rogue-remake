"""Vision and map memory, stopping when running, passgo turning, the wake-up check after commands that take no time
(Q-61)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import Game, GameOptions  # noqa: E402
from core.const import FLOOR, ISDARK, ISGONE, ISMAZE, ISRUN, ISMEAN, PASSAGE  # noqa: E402
from core.monsters import new_monster, new_monster_thing  # noqa: E402
from core.state import Coord  # noqa: E402
from core.rooms import enter_room  # noqa: E402


def find_game(pred, seeds=range(1, 400), opts=None):
    for s in seeds:
        game = Game(s, opts)
        if pred(game._g):
            return game
    raise unittest.SkipTest("no suitable seed")


class TestVision(unittest.TestCase):
    def test_lit_room_drawn_on_entry(self):
        game = find_game(lambda g: not (g.proom.r_flags & (ISDARK | ISGONE | ISMAZE)))
        g = game._g
        rp = g.proom
        sc = game.view().screen
        # Lit room: the whole room (corners included) is drawn as soon as you enter
        self.assertEqual(sc[rp.r_pos.y][rp.r_pos.x], "-")
        y2 = rp.r_pos.y + rp.r_max.y - 1
        x2 = rp.r_pos.x + rp.r_max.x - 1
        self.assertEqual(sc[y2][x2], "-")

    def test_dark_room_only_neighbours(self):
        game = None
        for seed in range(1, 300):
            cand = Game(seed)
            for _ in range(7):
                cand._debug_descend()             # dark rooms only appear deeper down
            if (cand._g.proom.r_flags & (ISDARK | ISGONE | ISMAZE)) == ISDARK:
                game = cand
                break
        if game is None:
            self.skipTest("no dark room start")
        game.send(" ")                            # let the command loop run look() once
        g = game._g
        sc = game.view().screen
        hy, hx = g.hero.y, g.hero.x
        rp = g.proom
        far = [(y, x) for y in range(rp.r_pos.y + 1, rp.r_pos.y + rp.r_max.y - 1)
               for x in range(rp.r_pos.x + 1, rp.r_pos.x + rp.r_max.x - 1)
               if (y - hy) ** 2 + (x - hx) ** 2 > 2 and g.chat(y, x) == FLOOR]
        for y, x in far:
            self.assertEqual(sc[y][x], " ")

    def test_free_command_wakes_neighbour(self):
        """Q-61: look(TRUE) after a command that takes no time also rolls the wake-up check for adjacent mean monsters."""
        woke = 0
        for seed in range(1, 60):
            game = Game(seed)
            g = game._g
            for m in list(g.mlist):
                g.set_moat(m.t_pos.y, m.t_pos.x, None)
            g.mlist.clear()
            y, x = g.hero.y, g.hero.x + 1
            if g.chat(y, x) != FLOOR:
                continue
            tp = new_monster_thing(g)
            new_monster(g, tp, "Z", Coord(y, x))       # zombie: ISMEAN, asleep
            tp.t_flags &= ~ISRUN
            for _ in range(10):
                r = game.send("i")
                game.send(" ")
                self.assertEqual(r.turns, 0)
            if tp.t_flags & ISRUN:
                woke += 1
        self.assertGreater(woke, 0)


class TestRunning(unittest.TestCase):
    def test_passgo_follows_corner(self):
        opts = GameOptions(passgo=True)
        for seed in range(1, 300):
            game = Game(seed, opts)
            g = game._g
            # find a passage leading out of a door: the player stands on the passage cell outside it, then runs
            for ex in g.proom.r_exit:
                for dy, dx, k in ((0, -1, "H"), (0, 1, "L"), (-1, 0, "K"), (1, 0, "J")):
                    y, x = ex.y + dy, ex.x + dx
                    if g.chat(y, x) == PASSAGE:
                        g.hero.set(y, x)
                        g.proom = g.passages[g.flat(y, x) & 0x0F]
                        game.send("s")
                        y0, x0 = g.hero.y, g.hero.x
                        r = game.send(k)
                        if (g.hero.y, g.hero.x) != (y0, x0):
                            self.assertEqual(game.waiting.kind, "command")
                            return
        self.skipTest("no corridor found")


if __name__ == "__main__":
    unittest.main()
