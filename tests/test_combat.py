"""Fighting, monster movement, turns and daemons."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import Game  # noqa: E402
from core import actions as A  # noqa: E402
from core.const import FLOOR, F_REAL, ISRUN, ISHASTE, ISMEAN, ISTARGET  # noqa: E402
from core.monsters import new_monster, new_monster_thing  # noqa: E402
from core.state import Coord  # noqa: E402
from core.things import new_item  # noqa: E402

DIRS = {"h": (0, -1), "j": (1, 0), "k": (-1, 0), "l": (0, 1)}


def empty_game(seed=12345, keep_wanderers=False):
    game = Game(seed)
    g = game._g
    for m in list(g.mlist):
        g.set_moat(m.t_pos.y, m.t_pos.x, None)
        g.screen.mvaddch(m.t_pos.y, m.t_pos.x, m.t_oldch)
    g.mlist.clear()
    if not keep_wanderers:
        # Stop the wandering-monster fuse so no other monster shows up in the middle of the test
        for d in g.d_list:
            if d.d_func in ("swander", "rollwand"):
                d.d_type = 0
    return game


def free_dir(g):
    for k, (dy, dx) in DIRS.items():
        y, x = g.hero.y + dy, g.hero.x + dx
        if g.chat(y, x) == FLOOR and g.moat(y, x) is None and (g.flat(y, x) & F_REAL):
            return k, y, x
    raise RuntimeError("no free floor next to hero")


def put_monster(g, t, y, x, awake=True, hp=None):
    tp = new_monster_thing(g)
    new_monster(g, tp, t, Coord(y, x))
    if awake:
        tp.t_flags |= ISRUN
        tp.t_dest = g.hero
    if hp is not None:
        tp.t_stats.s_hpt = tp.t_stats.s_maxhp = hp
    return tp


class TestFight(unittest.TestCase):
    def test_kill_gives_experience(self):
        game = empty_game()
        g = game._g
        k, y, x = free_dir(g)
        tp = put_monster(g, "K", y, x, awake=False, hp=1)
        tp.t_stats.s_arm = 10
        exp0 = g.pstats.s_exp
        for _ in range(60):
            r = game.send(k)
            if tp not in g.mlist:
                break
        self.assertNotIn(tp, g.mlist)
        self.assertGreater(g.pstats.s_exp, exp0)
        self.assertIsNone(g.moat(y, x))

    def test_monster_attacks_player(self):
        game = empty_game()
        g = game._g
        k, y, x = free_dir(g)
        put_monster(g, "H", y, x, awake=True, hp=500)
        g.pstats.s_hpt = g.pstats.s_maxhp = 500
        msgs = []
        for _ in range(30):
            msgs += game.send(".").messages
        self.assertTrue(any("hobgoblin" in m for m in msgs), msgs)
        self.assertLess(g.pstats.s_hpt, 500)

    def test_fight_to_death_and_interrupt(self):
        def setup():
            game = empty_game(777)
            g = game._g
            k, y, x = free_dir(g)
            # Rattlesnake: during automatic fighting ordinary hit / miss messages are not shown (to_death), but the bite
            # message appears as usual
            tp = put_monster(g, "R", y, x, awake=True, hp=400)
            tp.t_stats.s_arm = 10
            g.pstats.s_hpt = g.pstats.s_maxhp = 5000
            return game, k, tp
        game, k, tp = setup()
        r = game.send("F" + k)
        g = game._g
        self.assertNotIn(tp, g.mlist)               # fought until the monster died
        self.assertGreater(r.turns, 5)
        self.assertGreater(len(r.more_points), 3)
        # Ctrl-C + n at the 2nd --More--: to_death is cleared and the fight stops there
        game2, k2, tp2 = setup()
        r2 = game2.send(A.interrupt_keys("F" + k2, 2))
        self.assertIn(tp2, game2._g.mlist)
        self.assertFalse(game2._g.to_death)
        self.assertLess(r2.turns, r.turns)
        self.assertEqual(game2.waiting.kind, "command")

    def test_f_stops_near_death(self):
        game = empty_game(4)
        g = game._g
        k, y, x = free_dir(g)
        tp = put_monster(g, "H", y, x, awake=True, hp=3000)
        g.pstats.s_hpt = g.pstats.s_maxhp = 60
        game.send("f" + k)
        # f stops when the player's hit points are no more than the worst single hit taken in this fight (or the monster dies)
        self.assertFalse(g.to_death)
        self.assertGreater(g.pstats.s_hpt, 0)

    def test_no_monster_there(self):
        game = empty_game()
        k, y, x = free_dir(game._g)
        r = game.send("f" + k)
        self.assertEqual(r.messages[-1], "I see no monster there")
        self.assertEqual(r.turns, 0)


class TestMonsters(unittest.TestCase):
    def test_monster_chases(self):
        game = empty_game(99)
        g = game._g
        rp = g.proom
        # put it in the same room, far from the player
        best = None
        for yy in range(rp.r_pos.y + 1, rp.r_pos.y + rp.r_max.y - 1):
            for xx in range(rp.r_pos.x + 1, rp.r_pos.x + rp.r_max.x - 1):
                if g.chat(yy, xx) == FLOOR and g.moat(yy, xx) is None:
                    d = (yy - g.hero.y) ** 2 + (xx - g.hero.x) ** 2
                    if best is None or d > best[0]:
                        best = (d, yy, xx)
        d0, y, x = best
        tp = put_monster(g, "Z", y, x, awake=True, hp=100)
        g.pstats.s_hpt = g.pstats.s_maxhp = 500
        game.send(".")
        d1 = (tp.t_pos.y - g.hero.y) ** 2 + (tp.t_pos.x - g.hero.x) ** 2
        self.assertLessEqual(d1, d0)

    def test_haste_moves_twice(self):
        game = empty_game(5)
        g = game._g
        from core.chase import move_monst
        k, y, x = free_dir(g)
        tp = put_monster(g, "K", y, x, awake=True, hp=50)
        tp.t_flags |= ISHASTE
        calls = []
        import core.chase as ch
        orig = ch.do_chase
        ch.do_chase = lambda gg, t: calls.append(t) or 0
        try:
            move_monst(g, tp)
        finally:
            ch.do_chase = orig
        self.assertEqual(len(calls), 2)

    def test_overlap_logged_not_crash(self):
        """Q-37: when the target is not the player and the player blocks the nearest step, the monster walks onto the
        player's cell; only logged, no crash."""
        for seed in range(1, 200):
            game = empty_game(seed)
            g = game._g
            found = None
            for k, (dy, dx) in DIRS.items():
                y, x = g.hero.y + dy, g.hero.x + dx
                ty, tx = g.hero.y - dy, g.hero.x - dx       # the cell on the other side of the player
                if (g.chat(y, x) == FLOOR and g.chat(ty, tx) == FLOOR
                        and g.flat(y, x) & F_REAL and g.flat(ty, tx) & F_REAL):
                    found = (k, y, x, ty, tx)
                    break
            if found:
                break
        k, y, x, ty, tx = found
        obj = new_item(g)
        obj.o_type = "!"
        obj.o_count = 1
        obj.o_pos.set(ty, tx)
        g.lvl_obj.insert(0, obj)
        g.set_chat(ty, tx, "!")
        tp = put_monster(g, "O", y, x, awake=True, hp=50)
        tp.t_dest = obj.o_pos
        tp.t_flags &= ~0o40          # drop ISGREED so it does not switch to chasing the player
        from core.chase import do_chase
        g.pstats.s_hpt = g.pstats.s_maxhp = 500
        for _ in range(3):
            do_chase(g, tp)
        kinds = [r.kind for r in g.log]
        self.assertIn("overlap", kinds)
        game.send(".")                                # moving on afterwards does not crash
        game.send(k)


class TestDaemons(unittest.TestCase):
    def test_hunger_and_regen(self):
        game = empty_game()
        g = game._g
        f0 = g.food_left
        game.send("10.")
        self.assertEqual(g.food_left, f0 - 10)
        g.pstats.s_hpt = 5
        game.send("40.")
        self.assertGreater(g.pstats.s_hpt, 5)

    def test_hungry_message(self):
        game = empty_game()
        g = game._g
        g.food_left = 301
        r = game.send("3.")
        self.assertIn("You are starting to get hungry", r.messages)
        self.assertEqual(g.hungry_state, 1)

    def test_wanderer_appears(self):
        game = empty_game(2024, keep_wanderers=True)
        g = game._g
        n0 = len(g.mlist)
        g.pstats.s_hpt = g.pstats.s_maxhp = 100000
        for _ in range(60):
            game.send("20s")
            if len(g.mlist) > n0:
                break
        self.assertGreater(len(g.mlist), n0)


class TestWandererSaturated(unittest.TestCase):
    """Quirk Q-73 addendum: when every cell where a monster could go is taken in all rooms, adding a wandering monster
    must not hang."""

    def _saturate(self, seed, keep_free=0, keep_wanderers=False):
        from core.chase import roomin
        from core.const import F_PASS, ISGONE, step_ok
        game = empty_game(seed, keep_wanderers=keep_wanderers)
        g = game._g
        # move the player onto the first passage cell (outside every room)
        spot = None
        for y in range(1, 23):
            for x in range(80):
                if (g.flat(y, x) & F_PASS) and step_ok(g.chat(y, x)) and g.moat(y, x) is None:
                    c = Coord(y, x)
                    if roomin(g, c) not in g.rooms:
                        spot = (y, x)
                        break
            if spot:
                break
        self.assertIsNotNone(spot)
        g.hero.set(*spot)
        g.proom = roomin(g, g.hero)
        free = []
        for rp in g.rooms:
            if rp.r_flags & ISGONE:
                continue
            for y in range(rp.r_pos.y + 1, rp.r_pos.y + rp.r_max.y - 1):
                for x in range(rp.r_pos.x + 1, rp.r_pos.x + rp.r_max.x - 1):
                    if g.moat(y, x) is None and step_ok(g.chat(y, x)) and (y, x) != spot:
                        free.append((y, x))
        kept = free[len(free) - keep_free:] if keep_free else []
        for (y, x) in free[:len(free) - keep_free]:
            tp = new_monster_thing(g)
            new_monster(g, tp, "I", Coord(y, x))
        return game, kept

    def test_all_rooms_full_gives_up(self):
        from core.monsters import _wander_spot_exists, wanderer
        game, _ = self._saturate(2)
        g = game._g
        self.assertGreater(len(g.mlist), 100)
        self.assertFalse(_wander_spot_exists(g))
        n0 = len(g.mlist)
        nlog = len(g.log)
        wanderer(g)                                   # without the limit this never returns
        self.assertEqual(len(g.mlist), n0)
        self.assertTrue(any(r.kind == "no_wander_spot" for r in g.log[nlog:]))

    def test_one_free_spot_still_found(self):
        """With only one cell left it is still picked as in the original (the limit is far above what is needed)."""
        from core.monsters import wanderer
        game, kept = self._saturate(2, keep_free=1)
        g = game._g
        n0 = len(g.mlist)
        wanderer(g)
        self.assertEqual(len(g.mlist), n0 + 1)
        self.assertEqual(g.mlist[0].t_pos.tup(), kept[0])

    def test_full_rooms_in_play_do_not_hang(self):
        """Advancing with normal keys (wandering-monster fuse on) does not hang either: rest until a wanderer is due."""
        game, _ = self._saturate(5, keep_wanderers=True)
        g = game._g
        g.pstats.s_hpt = g.pstats.s_maxhp = 100000
        nlog = len(g.log)
        for _ in range(40):
            game.send("20s")
            if any(r.kind == "no_wander_spot" for r in g.log[nlog:]):
                break
        self.assertTrue(any(r.kind == "no_wander_spot" for r in g.log[nlog:]))


if __name__ == "__main__":
    unittest.main()
