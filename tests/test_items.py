"""Effects of potions, scrolls, wands, rings, weapons and armor; curses, identification, naming."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import Game  # noqa: E402
from core.const import (ARMOR, CANHUH, CANSEE, FLOOR, F_REAL, ISBLIND, ISCURSED, ISHALU,  # noqa: E402
                        ISHASTE, ISHELD, ISHUH, ISKNOW, ISLEVIT, ISPROT, ISRUN, POTION, RING,
                        SCROLL, SEEMONST, STICK, WEAPON, P_BLIND, P_CONFUSE, P_HASTE, P_HEALING,
                        P_LEVIT, P_LSD, P_MFIND, P_POISON, P_RAISE, P_RESTORE, P_SEEINVIS,
                        P_STRENGTH, P_TFIND, P_XHEAL, S_AGGR, S_ARMOR, S_CONFUSE, S_CREATE,
                        S_ENCH, S_FDET, S_HOLD, S_ID_POTION, S_MAP, S_PROTECT, S_REMOVE, S_SCARE,
                        S_SLEEP, S_TELEP, R_ADDSTR, R_PROTECT, R_SEARCH, R_SEEINVIS, WS_COLD,
                        WS_DRAIN, WS_FIRE, WS_HASTE_M, WS_INVIS, WS_LIGHT, WS_MISSILE, WS_NOP,
                        WS_POLYMORPH, WS_SLOW_M, WS_TELAWAY, WS_CANCEL)
from core.monsters import new_monster, new_monster_thing  # noqa: E402
from core.pack import add_pack  # noqa: E402
from core.state import Coord  # noqa: E402
from core.things import new_item, inv_name  # noqa: E402
from core.weapons import init_weapon  # noqa: E402
from core.sticks import fix_stick  # noqa: E402

DIRS = {"h": (0, -1), "j": (1, 0), "k": (-1, 0), "l": (0, 1)}


def empty_game(seed=12345):
    game = Game(seed)
    g = game._g
    for m in list(g.mlist):
        g.set_moat(m.t_pos.y, m.t_pos.x, None)
        g.screen.mvaddch(m.t_pos.y, m.t_pos.x, m.t_oldch)
    g.mlist.clear()
    for d in g.d_list:
        if d.d_func in ("swander", "rollwand"):
            d.d_type = 0
    g.pstats.s_hpt = g.pstats.s_maxhp = 200
    return game


def give(g, t, which, **kw):
    o = new_item(g)
    o.o_type = t
    o.o_which = which
    o.o_count = kw.pop("count", 1)
    if t == STICK:
        fix_stick(g, o)
    if t == WEAPON:
        init_weapon(g, o, which)
    for k, v in kw.items():
        setattr(o, k, v)
    add_pack(g, o, True)
    return o


def free_dir(g):
    for k, (dy, dx) in DIRS.items():
        y, x = g.hero.y + dy, g.hero.x + dx
        if g.chat(y, x) == FLOOR and g.moat(y, x) is None and (g.flat(y, x) & F_REAL):
            return k, y, x
    raise RuntimeError("no free floor")


def put_monster(g, t, y, x, hp=50):
    tp = new_monster_thing(g)
    new_monster(g, tp, t, Coord(y, x))
    tp.t_stats.s_hpt = tp.t_stats.s_maxhp = hp
    return tp


def finish(game):
    """Answer the naming prompt after using up an unidentified item (plain Enter / ESC)."""
    while game.waiting.kind in ("line", "more"):
        game.send("\x1b" if game.waiting.kind == "line" else " ")


class TestPotions(unittest.TestCase):
    def quaff(self, which, game=None):
        game = game or empty_game()
        g = game._g
        o = give(g, POTION, which)
        r = game.send("q" + o.o_packch)
        msgs = list(r.messages)
        while game.waiting.kind in ("line", "more"):
            msgs += game.send("\x1b" if game.waiting.kind == "line" else " ").messages
        return game, g, msgs

    def test_healing(self):
        game = empty_game()
        g = game._g
        g.pstats.s_hpt = 10
        game, g, m = self.quaff(P_HEALING, game)
        self.assertIn("You begin to feel better", m)
        self.assertGreater(g.pstats.s_hpt, 10)
        self.assertTrue(g.pot_info[P_HEALING].oi_know)

    def test_strength_poison_restore(self):
        game, g, m = self.quaff(P_STRENGTH)
        self.assertEqual(g.pstats.s_str, 17)
        self.assertEqual(g.max_stats.s_str, 17)
        game, g, m = self.quaff(P_POISON, game)
        self.assertLess(g.pstats.s_str, 17)
        game, g, m = self.quaff(P_RESTORE, game)
        self.assertEqual(g.pstats.s_str, 17)

    def test_confusion_and_duration(self):
        game, g, m = self.quaff(P_CONFUSE)
        self.assertTrue(g.player.t_flags & ISHUH)
        game.send("25.")
        self.assertFalse(g.player.t_flags & ISHUH)

    def test_blind_and_heal_cures(self):
        game, g, m = self.quaff(P_BLIND)
        self.assertTrue(g.player.t_flags & ISBLIND)
        self.assertIn("A cloak of darkness falls around you", m)
        game, g, m = self.quaff(P_HEALING, game)
        self.assertFalse(g.player.t_flags & ISBLIND)

    def test_hallucination_and_xheal(self):
        game, g, m = self.quaff(P_LSD)
        self.assertTrue(g.player.t_flags & ISHALU)
        game.send("5.")
        game, g, m = self.quaff(P_XHEAL, game)
        self.assertFalse(g.player.t_flags & ISHALU)

    def test_haste_takes_no_time(self):
        game = empty_game()
        g = game._g
        o = give(g, POTION, P_HASTE)
        r = game.send("q" + o.o_packch)
        self.assertEqual(r.turns, 0)
        self.assertTrue(g.player.t_flags & ISHASTE)
        r = game.send("10.")
        self.assertLessEqual(r.turns, 6)               # hasted: two actions per turn
        game.send("20.")
        self.assertFalse(g.player.t_flags & ISHASTE)

    def test_levitation(self):
        game, g, m = self.quaff(P_LEVIT)
        self.assertTrue(g.player.t_flags & ISLEVIT)
        r = game.send(">")
        self.assertEqual(r.messages[-1], "You can't.  You're floating off the ground!")

    def test_raise_level(self):
        game, g, m = self.quaff(P_RAISE)
        self.assertEqual(g.pstats.s_lvl, 2)
        self.assertIn("Welcome to level 2", m)

    def test_see_invisible(self):
        game, g, m = self.quaff(P_SEEINVIS)
        self.assertTrue(g.player.t_flags & CANSEE)
        self.assertIn("This potion tastes like slime-mold juice", m)

    def test_monster_detection_and_magic_detection(self):
        game = empty_game()
        g = game._g
        put_monster(g, "Z", 20, 70) if g.chat(20, 70) != " " else None
        game, g, m = self.quaff(P_MFIND, game)
        self.assertTrue(g.player.t_flags & SEEMONST)
        game.send("25.")
        self.assertFalse(g.player.t_flags & SEEMONST)
        game = empty_game(5)
        g = game._g
        o = give(g, POTION, P_TFIND)
        r = game.send("q" + o.o_packch)
        if game.waiting.kind == "more":
            self.assertIn("You sense the presence of magic", game.waiting.lines[0])

    def test_unknown_potion_asks_name(self):
        game = empty_game()
        g = game._g
        o = give(g, POTION, P_CONFUSE)
        g.pot_info[P_CONFUSE].oi_know = False
        game.send("q" + o.o_packch)
        # A potion of confusion is identified when quaffed (do_pot knowit), so no name is asked
        self.assertEqual(game.waiting.kind, "command")
        o = give(g, POTION, P_SEEINVIS)
        game.send("q" + o.o_packch)
        self.assertEqual(game.waiting.kind, "line")
        game.send("tasty\n")
        self.assertEqual(g.pot_info[P_SEEINVIS].oi_guess, "tasty")

    def test_not_a_potion(self):
        game = empty_game()
        r = game.send("qc")
        self.assertEqual(r.messages[-1], "Yuk! Why would you want to drink that?")
        self.assertEqual(r.turns, 1)


class TestScrolls(unittest.TestCase):
    def read(self, which, game=None):
        game = game or empty_game()
        g = game._g
        o = give(g, SCROLL, which)
        r = game.send("r" + o.o_packch)
        msgs = list(r.messages)
        while game.waiting.kind in ("line", "more", "item"):
            k = {"line": "\x1b", "more": " ", "item": "a"}[game.waiting.kind]
            msgs += game.send(k).messages
        return game, g, msgs

    def test_enchant_armor_and_protect(self):
        game = empty_game()
        g = game._g
        arm0 = g.cur_armor.o_arm
        game, g, m = self.read(S_ARMOR, game)
        self.assertEqual(g.cur_armor.o_arm, arm0 - 1)
        game, g, m = self.read(S_PROTECT, game)
        self.assertTrue(g.cur_armor.o_flags & ISPROT)

    def test_enchant_weapon(self):
        game, g, m = self.read(S_ENCH)
        w = g.cur_weapon
        self.assertEqual(w.o_hplus + w.o_dplus, 3)
        self.assertTrue(any(x.startswith("Your mace glows") for x in m), m)

    def test_remove_curse(self):
        game = empty_game()
        g = game._g
        g.cur_armor.o_flags |= ISCURSED
        r = game.send("T")
        self.assertEqual(r.messages[-1], "You can't.  It appears to be cursed")
        game, g, m = self.read(S_REMOVE, game)
        self.assertFalse(g.cur_armor.o_flags & ISCURSED)

    def test_sleep(self):
        game = empty_game()
        g = game._g
        o = give(g, SCROLL, S_SLEEP)
        r = game.send("r" + o.o_packch)
        self.assertIn("You fall asleep", r.messages)
        self.assertIn("You can move again", r.messages)   # no keys are read while asleep: one send sleeps it off
        self.assertGreaterEqual(r.turns, 5)

    def test_magic_mapping(self):
        game, g, m = self.read(S_MAP)
        sc = game.view().screen
        self.assertIn("%", "".join(sc[1:23]))

    def test_identify(self):
        game = empty_game()
        g = game._g
        p = give(g, POTION, P_HEALING)
        g.pot_info[P_HEALING].oi_know = False
        s = give(g, SCROLL, S_ID_POTION)
        r = game.send("r" + s.o_packch)
        self.assertEqual(game.waiting.kind, "item")
        r = game.send(p.o_packch)
        self.assertTrue(g.pot_info[P_HEALING].oi_know)
        self.assertTrue(r.messages[-1].startswith("A potion of healing("))

    def test_teleport_and_aggravate_and_hold(self):
        game, g, m = self.read(S_TELEP)
        game, g, m = self.read(S_AGGR, game)
        self.assertIn("You hear a high pitched humming noise", m)
        game, g, m = self.read(S_HOLD, game)
        self.assertIn("You feel a strange sense of loss", m)

    def test_create_monster(self):
        game = empty_game()
        g = game._g
        game, g, m = self.read(S_CREATE, game)
        self.assertEqual(len(g.mlist), 1)

    def test_scare_monster_on_floor(self):
        game = empty_game()
        g = game._g
        s = give(g, SCROLL, S_SCARE)
        game.send("d" + s.o_packch)
        r = game.send(",")
        # A scare monster scroll picked up once (ISFOUND) turns to dust when picked up again after dropping it
        self.assertEqual(r.messages[-1], "The scroll turns to dust as you pick it up")

    def test_scroll_message_ids(self):
        """Reading a scare monster scroll gives message id scr.scare; a create monster scroll with no room around gives
        scr.create.none. The text is the original's."""
        def ids(res):
            return [p.rec.id for m in res.message_records for p in m.parts if p.rec is not None]
        game = empty_game()
        g = game._g
        o = give(g, SCROLL, S_SCARE)
        r = game.send("r" + o.o_packch)
        self.assertIn("scr.scare", ids(r))
        self.assertIn("You hear maniacal laughter in the distance", r.messages)
        game = empty_game()
        g = game._g
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                y, x = g.hero.y + dy, g.hero.x + dx
                if (dy or dx) and g.moat(y, x) is None and g.chat(y, x) not in "|- ":
                    put_monster(g, "Z", y, x)
        o = give(g, SCROLL, S_CREATE)
        r = game.send("r" + o.o_packch)
        self.assertIn("scr.create.none", ids(r))
        self.assertIn("You hear a faint cry of anguish in the distance", r.messages)

    def test_confuse_monster(self):
        game, g, m = self.read(S_CONFUSE)
        self.assertTrue(g.player.t_flags & CANHUH)


class TestWands(unittest.TestCase):
    def zap(self, which, d, game):
        g = game._g
        o = give(g, STICK, which)
        r = game.send("z" + d + o.o_packch)
        return o, r

    def test_light(self):
        game = empty_game()
        g = game._g
        o, r = self.zap(WS_LIGHT, "h", game)
        self.assertTrue(g.ws_info[WS_LIGHT].oi_know)

    def test_charges_and_nothing(self):
        game = empty_game()
        g = game._g
        o = give(g, STICK, WS_NOP)
        n = o.o_charges
        game.send("zh" + o.o_packch)
        self.assertEqual(o.o_charges, n - 1)       # the effects are checked one by one in tests/test_sticks_effects.py
        o.o_charges = 0
        r = game.send("zh" + o.o_packch)
        self.assertEqual(r.messages[-1], "Nothing happens")
        self.assertEqual(o.o_charges, 0)

    def test_bolt_and_missile_hit_monster(self):
        for which in (WS_FIRE, WS_COLD, WS_MISSILE, WS_SLOW_M, WS_HASTE_M, WS_INVIS,
                      WS_POLYMORPH, WS_CANCEL, WS_TELAWAY):
            game = empty_game(3)
            g = game._g
            k, y, x = free_dir(g)
            tp = put_monster(g, "Z", y, x, hp=500)
            o, r = self.zap(which, k, game)
            self.assertEqual(game.waiting.kind, "command", which)

    def test_drain(self):
        game = empty_game()
        g = game._g
        o, r = self.zap(WS_DRAIN, "h", game)
        self.assertEqual(r.messages[-1], "You have a tingling feeling")


class TestRings(unittest.TestCase):
    def test_add_strength_and_remove(self):
        game = empty_game()
        g = game._g
        r = give(g, RING, R_ADDSTR, o_arm=2)
        game.send("P" + r.o_packch + "l")
        self.assertEqual(g.pstats.s_str, 18)
        game.send("R")
        self.assertEqual(g.pstats.s_str, 16)

    def test_two_rings_ask_hand(self):
        game = empty_game()
        g = game._g
        r1 = give(g, RING, R_PROTECT, o_arm=1)
        r2 = give(g, RING, R_SEARCH)
        game.send("P" + r1.o_packch)
        self.assertEqual(game.waiting.kind, "hand")
        game.send("r")
        game.send("P" + r2.o_packch)        # the left hand is free: not asked again
        self.assertIs(g.cur_ring[0], r2)
        self.assertIs(g.cur_ring[1], r1)
        game.send("R")
        self.assertEqual(game.waiting.kind, "hand")
        game.send("\x1b")

    def test_see_invisible_ring(self):
        game = empty_game()
        g = game._g
        r = give(g, RING, R_SEEINVIS)
        game.send("P" + r.o_packch + "l")
        self.assertTrue(g.player.t_flags & CANSEE)
        game.send("R")
        self.assertFalse(g.player.t_flags & CANSEE)

    def test_cursed_ring_stays(self):
        game = empty_game()
        g = game._g
        r = give(g, RING, R_PROTECT, o_arm=-1, o_flags=ISCURSED)
        game.send("P" + r.o_packch + "l")
        m = game.send("R").messages
        self.assertEqual(m[-1], "You can't.  It appears to be cursed")


class TestNymph(unittest.TestCase):
    def test_nymph_steals_one_of_stack(self):
        """Q-42 (a): only one of a stack is stolen; the message shows the count after the 1 is taken."""
        for seed in range(1, 60):
            game = empty_game(seed)
            g = game._g
            for o in list(g.pack):
                if o not in (g.cur_armor, g.cur_weapon):
                    g.pack.remove(o)
                    g.pack_used[ord(o.o_packch) - 97] = False
                    g.inpack -= 1
            p = give(g, POTION, P_HEALING, count=3)
            k, y, x = free_dir(g)
            tp = put_monster(g, "N", y, x, hp=500)
            tp.t_flags |= ISRUN
            tp.t_dest = g.hero
            got = None
            for _ in range(40):
                r = game.send(".")
                if any(m.startswith("She stole") for m in r.messages):
                    got = [m for m in r.messages if m.startswith("She stole")][0]
                    break
            if got:
                self.assertIn("2 ", got)
                self.assertEqual(p.o_count, 2)
                self.assertIn(p, g.pack)
                self.assertNotIn(tp, g.mlist)
                return
        self.fail("nymph never stole")

    def test_armor_stolen_while_putting_on(self):
        """Q-78: the armor is stolen during the extra turn of putting it on (waste_time) -> it counts as not worn, no
        "you are now wearing", and it does not become the current armor (the original uses the pointer after freeing
        it, undefined behaviour)."""
        for seed in range(1, 80):
            game = empty_game(seed)
            g = game._g
            armor = g.cur_armor
            for o in list(g.pack):
                if o is not armor and o is not g.cur_weapon:
                    g.pack.remove(o)
                    g.pack_used[ord(o.o_packch) - 97] = False
                    g.inpack -= 1
            game.send("T")
            if g.cur_armor is not None or not any(o is armor for o in g.pack):
                continue
            k, y, x = free_dir(g)
            tp = put_monster(g, "N", y, x, hp=500)
            tp.t_flags |= ISRUN
            tp.t_dest = g.hero
            for _ in range(10):
                r = game.send("W" + armor.o_packch)
                stole = any(m.startswith("She stole") for m in r.messages)
                if stole and not any(o is armor for o in g.pack):
                    self.assertIsNone(g.cur_armor)
                    self.assertFalse(any("wearing" in m for m in r.messages), r.messages)
                    self.assertEqual(game.waiting.kind, "command")
                    return
                if g.cur_armor is not armor or not any(o is armor for o in g.pack):
                    break                       # stolen after it was put on (worn armor is not stolen): try another seed
                game.send("T")
                if g.cur_armor is not None or not any(o is armor for o in g.pack):
                    break
        self.fail("nymph never stole the armor while it was being put on")


if __name__ == "__main__":
    unittest.main()
