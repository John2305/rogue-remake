"""The command loop, movement, vision, searching, stairs, picking up and dropping, the pack, item names, determinism."""

import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import Game, GameOptions  # noqa: E402
from core.game import replay, Recording  # noqa: E402
from core import actions as A  # noqa: E402
from core.const import (FLOOR, F_REAL, ISKNOW, POTION, RING, R_ADDSTR, SCROLL, STAIRS,  # noqa: E402
                        STICK, TRAP, WEAPON, ARMOR, FOOD, GOLD, AMULET, DOOR)
from core.things import new_item, inv_name  # noqa: E402
from core.weapons import init_weapon  # noqa: E402


def floor_neighbors(g):
    out = []
    for dy, dx, k in ((0, -1, "h"), (1, 0, "j"), (-1, 0, "k"), (0, 1, "l")):
        y, x = g.hero.y + dy, g.hero.x + dx
        if g.chat(y, x) == FLOOR and g.moat(y, x) is None and (g.flat(y, x) & F_REAL):
            out.append((k, y, x))
    return out


def quiet_game(seed=12345):
    """Start a game and clear this level's monsters (they would block the way)."""
    game = Game(seed)
    g = game._g
    for m in list(g.mlist):
        g.set_moat(m.t_pos.y, m.t_pos.x, None)
        g.screen.mvaddch(m.t_pos.y, m.t_pos.x, m.t_oldch)
    g.mlist.clear()
    return game


class TestCommandLoop(unittest.TestCase):
    def test_first_command_waits(self):
        game = Game(1)
        self.assertEqual(game.waiting.kind, "command")
        self.assertEqual(game.view().screen[game._g.hero.y][game._g.hero.x], "@")

    def test_free_commands_take_no_time(self):
        game = quiet_game()
        for k in ("i", " ", "@", ")", "]", "=", "v", "\x10", "\x12", "D\x1b", "/a", "?h", "Z",
                  "I\x1b"):
            r = game.send(k)
            while game.waiting.kind == "more":
                r = game.send(" ")
            self.assertEqual(game.waiting.kind, "command", k)
            self.assertEqual(r.turns, 0, k)

    def test_rest_and_search_take_time(self):
        game = quiet_game()
        self.assertEqual(game.send(".").turns, 1)
        self.assertEqual(game.send("s").turns, 1)
        self.assertEqual(game.send("5s").turns, 5)
        self.assertEqual(game.send("3.").turns, 3)

    def test_illegal_command(self):
        game = quiet_game()
        r = game.send("Z")
        self.assertEqual(r.messages, ("Illegal command 'Z'",))
        # the message of an illegal command is not kept for Ctrl-P
        r = game.send("v")
        r = game.send("Z")
        r = game.send("\x10")
        self.assertEqual(r.messages, ("Version 5.4.4. (mctesq was here)",))

    def test_version_and_status(self):
        game = quiet_game()
        r = game.send("@")
        self.assertTrue(r.messages[0].startswith("Level: 1  Gold: 0"))

    def test_move_and_wall(self):
        game = quiet_game()
        g = game._g
        nb = floor_neighbors(g)
        self.assertTrue(nb)
        k, y, x = nb[0]
        r = game.send(k)
        self.assertEqual((g.hero.y, g.hero.x), (y, x))
        self.assertEqual(r.turns, 1)

    def test_run_stops_at_wall(self):
        game = quiet_game()
        g = game._g
        for k in "HJKL":
            r = game.send(k)
            self.assertEqual(game.waiting.kind, "command")
        self.assertFalse(g.running)

    def test_count_and_repeat(self):
        game = quiet_game()
        r = game.send("s")
        r = game.send("a")
        self.assertEqual(r.turns, 1)
        self.assertEqual(game._g.last_comm, "s")

    def test_inventory_overlay(self):
        game = quiet_game()
        r = game.send("i")
        self.assertEqual(r.waiting.kind, "more")
        self.assertEqual(r.waiting.lines[0], "a) Some food")
        self.assertEqual(r.waiting.lines[-1], "--Press space to continue--")
        game.send("x")                  # a non-space key is dropped and it keeps waiting
        self.assertEqual(game.waiting.kind, "more")
        game.send(" ")
        self.assertEqual(game.waiting.kind, "command")

    def test_get_item_prompt_and_escape(self):
        game = quiet_game()
        r = game.send("d")
        self.assertEqual(r.waiting.kind, "item")
        self.assertIn("Which object do you want to drop? (* for list):", r.waiting.prompt)
        r = game.send("\x1b")
        self.assertEqual(r.turns, 0)
        r = game.send("dz")
        self.assertIn("'z' is not a valid item", r.messages)

    def test_drop_and_pickup(self):
        game = quiet_game()
        g = game._g
        n0 = len(g.pack)
        r = game.send("da")               # drop the food
        self.assertEqual(r.messages[-1], "Dropped some food")
        self.assertEqual(len(g.pack), n0 - 1)
        self.assertEqual(g.chat(g.hero.y, g.hero.x), FOOD)
        r = game.send(",")
        self.assertEqual(r.messages[-1], "You now have some food (a)")
        self.assertEqual(len(g.pack), n0)
        r = game.send(",")
        self.assertEqual(r.messages[-1], "There is nothing here to pick up")

    def test_wear_takeoff_wield(self):
        game = quiet_game()
        g = game._g
        r = game.send("T")
        self.assertEqual(r.messages[-1], "You used to be wearing b) +1 ring mail [protection 4]")
        self.assertIsNone(g.cur_armor)
        r = game.send("Wb")
        self.assertEqual(r.messages[-1], "You are now wearing +1 ring mail [protection 4]")
        r = game.send("wd")
        self.assertEqual(r.messages[-1], "You are now wielding a +1,+0 short bow (d)")
        r = game.send(")")
        self.assertEqual(r.messages[-1], "You are wielding (d) a +1,+0 short bow")

    def test_stairs(self):
        game = quiet_game()
        g = game._g
        r = game.send(">")
        self.assertEqual(r.messages[-1], "I see no way down")
        g.hero.copy_from(g.stairs)
        r = game.send(">")
        self.assertEqual(g.level, 2)
        self.assertEqual(r.turns, 0)
        r = game.send("<")
        self.assertIn(r.messages[-1], ("I see no way up", "Your way is magically blocked"))

    def test_search_finds_secret_door(self):
        game = quiet_game()
        g = game._g
        # make a hidden door next to the player
        rp = g.proom
        y = rp.r_pos.y
        x = g.hero.x
        g.hero.y = y + 1
        game.send(".")
        g.set_chat(y, x, "-")
        g.set_flat(y, x, g.flat(y, x) & ~F_REAL)
        found = False
        for _ in range(200):
            r = game.send("s")
            if "A secret door" in r.messages:
                found = True
                break
        self.assertTrue(found)
        self.assertEqual(g.chat(y, x), DOOR)

    def test_trap_identify(self):
        game = quiet_game()
        g = game._g
        nb = floor_neighbors(g)
        k, y, x = nb[0]
        g.set_chat(y, x, TRAP)
        g.set_flat(y, x, (g.flat(y, x) & ~7) | 3)
        r = game.send("^" + k)
        self.assertEqual(r.messages[-1], "You have found a beartrap")
        r = game.send(k)                     # step onto it
        self.assertEqual(r.messages[-1], "You are caught in a bear trap")
        r = game.send(k)
        self.assertEqual(r.messages[-1], "You are still stuck in the bear trap")

    def test_interrupt_at_more(self):
        """Ctrl-C + n at the k-th --More--: count is cleared (the effect of the original quit()) and the command stops."""
        def setup():
            game = quiet_game()
            game._g.no_move = 50           # caught in a bear trap: one message per turn
            return game
        game = setup()
        r = game.send("9h")
        self.assertEqual(r.turns, 9)
        self.assertEqual(len(r.messages), 9)
        self.assertEqual(len(r.more_points), 8)
        game = setup()
        r = game.send(A.interrupt_keys("9h", 3))
        # The 3rd --More-- comes before the 4th turn's messages; the original quit() prompt follows the message waiting to be shown
        self.assertEqual(r.messages[-1], "You are still stuck in the bear trapreally quit?")
        self.assertEqual(r.turns, 4)
        self.assertEqual(game._g.count, 0)
        self.assertEqual(game.waiting.kind, "command")

    def test_long_message_wraps_like_curses(self):
        """A message reaching 80 columns: curses wraps to row 1, and clrtoeol erases the rest of row 1 (map memory)."""
        from core import io
        game = quiet_game()
        g = game._g
        g.screen.mvaddstr(1, 0, "#" * 80)
        g.mpos = 0
        io.msg(g, "x" * 85)
        self.assertEqual(g.screen.row(0), "X" + "x" * 79)
        self.assertEqual(g.screen.row(1), "xxxxx" + " " * 75)

    def test_empty_guess_counts_as_named(self):
        """The original tests the oi_guess pointer: an empty name also counts as named (no more asking; the item name
        shows "called ")."""
        game = quiet_game()
        g = game._g
        p = new_item(g)
        p.o_type = POTION
        p.o_which = 2
        p.o_count = 1
        g.pot_info[2].oi_guess = ""
        self.assertTrue(inv_name(g, p, False).startswith("A potion called ("))

    def test_shell_escape_waits_for_return(self):
        game = quiet_game()
        r = game.send("!")
        self.assertEqual(r.waiting.kind, "more")
        game.send(" ")
        self.assertEqual(game.waiting.kind, "more")
        game.send("\r")
        self.assertEqual(game.waiting.kind, "command")

    def test_call(self):
        game = quiet_game()
        g = game._g
        p = new_item(g)
        p.o_type = POTION
        p.o_which = 5
        p.o_count = 1
        from core.pack import add_pack
        add_pack(g, p, True)
        letter = p.o_packch
        r = game.send("c" + letter)
        self.assertEqual(r.waiting.kind, "line")
        r = game.send("heal?\n")
        self.assertEqual(g.pot_info[5].oi_guess, "heal?")
        self.assertTrue(inv_name(g, p, False).startswith("A potion called heal?("))
        r = game.send("c" + letter)
        self.assertIn('Was called "heal?"', r.messages)

    def test_options_toggle_terse(self):
        game = quiet_game()
        g = game._g
        r = game.send("o")
        self.assertEqual(r.waiting.kind, "option")
        game.send("t")            # terse = True
        game.send("\x1b")         # leave the options
        self.assertEqual(game.waiting.kind, "more")
        game.send(" ")
        self.assertTrue(g.terse)
        r = game.send("Z")
        self.assertEqual(r.messages[-1], "Illegal command 'Z'")
        r = game.send(",")
        self.assertEqual(r.messages[-1], "Nothing here")

    def test_quit(self):
        game = quiet_game()
        r = game.send("Q")
        self.assertEqual(r.messages[-1], "Really quit?")
        r = game.send("n")
        self.assertEqual(game.waiting.kind, "command")
        r = game.send("Qy")
        self.assertTrue(game.over)
        self.assertEqual(game.waiting.kind, "game_over")


class TestItemNames(unittest.TestCase):
    def setUp(self):
        self.game = Game(4242)
        self.g = self.game._g

    def mk(self, t, which, **kw):
        o = new_item(self.g)
        o.o_type = t
        o.o_which = which
        o.o_count = kw.pop("count", 1)
        for k, v in kw.items():
            setattr(o, k, v)
        return o

    def test_names(self):
        g = self.g
        col = g.p_colors[0]
        o = self.mk(POTION, 0)
        self.assertEqual(inv_name(g, o, False), "A%s %s potion" % ("n" if col[0] in "aeiou" else "", col))
        o.o_count = 3
        self.assertEqual(inv_name(g, o, False), "3 %s potions" % col)
        g.pot_info[0].oi_know = True
        self.assertEqual(inv_name(g, o, True), "3 potions of confusion(%s)" % col)
        s = self.mk(SCROLL, 1)
        self.assertEqual(inv_name(g, s, False), "A scroll titled '%s'" % g.s_names[1])
        w = self.mk(WEAPON, 0)
        init_weapon(g, w, 3)
        w.o_count = 30
        self.assertEqual(inv_name(g, w, False), "30 arrows")
        w.o_flags |= ISKNOW
        self.assertEqual(inv_name(g, w, False), "30 +0,+0 arrows")
        w.o_count = 1
        self.assertEqual(inv_name(g, w, False), "An +0,+0 arrow")      # Q-66
        a = self.mk(ARMOR, 7, o_arm=2, o_flags=ISKNOW)
        self.assertEqual(inv_name(g, a, False), "+1 plate mail [protection 8]")
        r = self.mk(RING, R_ADDSTR, o_arm=2, o_flags=ISKNOW)
        g.ring_info[R_ADDSTR].oi_know = True
        self.assertEqual(inv_name(g, r, False),
                         "A ring of add strength [+2](%s)" % g.r_stones[R_ADDSTR])
        st = self.mk(STICK, 0, o_arm=12, o_flags=ISKNOW)
        g.ws_info[0].oi_know = True
        self.assertEqual(inv_name(g, st, False),
                         "A %s of light [12 charges](%s)" % (g.ws_type[0], g.ws_made[0]))
        f = self.mk(FOOD, 1)
        self.assertEqual(inv_name(g, f, False), "A slime-mold")
        f.o_count = 2
        self.assertEqual(inv_name(g, f, False), "2 slime-molds")
        gold = self.mk(GOLD, 0, o_arm=37)
        self.assertEqual(inv_name(g, gold, False), "37 Gold pieces")
        am = self.mk(AMULET, 0)
        self.assertEqual(inv_name(g, am, True), "the Amulet of Yendor")


class TestDeterminism(unittest.TestCase):
    def play(self, seed, n=1500, depth=0):
        from core.debug_start import DEBUG_ONLY_new_game_at_depth
        rng = random.Random(seed)
        game = DEBUG_ONLY_new_game_at_depth(seed, depth) if depth else Game(seed)
        keys = "hjklyubnHJKLYUBN.s,ie>"
        for _ in range(n):
            if game.over:
                break
            k = rng.choice(keys)
            if game.waiting.kind == "more":
                k = " "
            elif game.waiting.kind == "item":
                k = rng.choice("abcde\x1b")
            game.send(k)
        return game

    def test_replay_identical(self):
        for seed, depth in ((5, 0), (77, 0), (31337, 7)):
            game = self.play(seed, depth=depth)
            rec = Recording.from_json(game.recording.to_json())
            again = replay(rec)
            self.assertEqual(game.state_digest(), again.state_digest(), seed)
            self.assertEqual(game.view().screen, again.view().screen)

    def test_clone(self):
        game = self.play(9, 300)
        c = game.clone()
        self.assertEqual(c.state_digest(), game.state_digest())
        game.send("s")
        c.send("s")
        self.assertEqual(c.state_digest(), game.state_digest())

    def test_fast_clone_matches_replay(self):
        """Stopped at a command key read, clone() deep-copies; both sides playing on and a replay of the recording all
        give exactly the same result."""
        import random as _r
        for seed in (3, 17, 99):
            game = self.play(seed, 400)
            if game.over or game.waiting.kind != "command":
                continue
            c = game.clone()
            self.assertIsNot(c._g, game._g)
            rng = _r.Random(seed)
            for _ in range(150):
                if game.over:
                    break
                k = rng.choice("hjklyubnHJKLs.F") if game.waiting.kind == "command" else " "
                game.send(k)
                c.send(k)
            self.assertEqual(c.state_digest(), game.state_digest())
            self.assertEqual(replay(game.recording).state_digest(), game.state_digest())


class TestActions(unittest.TestCase):
    def test_action_keys(self):
        self.assertEqual(A.Move("h").keys(), "h")
        self.assertEqual(A.Run("l").keys(), "L")
        self.assertEqual(A.RunUntil("j").keys(), "\x0a")
        self.assertEqual(A.Count(10, A.Search()).keys(), "10s")
        self.assertEqual(A.interrupt_keys("Fh", 3), "Fh  \x03n")

    def test_act_conditional_steps(self):
        game = quiet_game()
        r = game.act(A.Drop("a"))
        self.assertEqual(r.messages[-1], "Dropped some food")
        r = game.act(A.Wear("b"))           # already worn: nothing else is asked
        self.assertEqual(game.waiting.kind, "command")


if __name__ == "__main__":
    unittest.main()
