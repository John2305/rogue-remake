"""Effects of wands / staffs: damage, status, position and charges checked one by one against the original sticks.c.

Every wand gets at least one check of its real effect (a do_zap that only chose an item and did nothing must fail);
the comments name the matching source.

Effects with a saving throw (save_throw(VS_MAGIC, monster)) look for both outcomes, "hit" and "saved", over a range of
seeds and check each.
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import tables  # noqa: E402
from core.const import (CANHUH, F_PASS, ISCANC, ISDARK, ISGONE, ISHASTE, ISHELD, ISINVIS,  # noqa: E402
                        ISRUN, ISSLOW, STICK, WEAPON, WS_CANCEL, WS_COLD, WS_DRAIN, WS_ELECT,
                        WS_FIRE, WS_HASTE_M, WS_INVIS, WS_LIGHT, WS_MISSILE, WS_NOP, WS_POLYMORPH,
                        WS_SLOW_M, WS_TELAWAY, WS_TELTO, step_ok)
from core.chase import roomin  # noqa: E402
from tests.test_items import DIRS, empty_game, free_dir, give, put_monster  # noqa: E402

SEEDS = range(1, 120)


def zap(game, obj, d):
    """The 'z' command: direction first, then the item (command.c: case 'z': if (get_dir()) do_zap();)."""
    return game.send("z" + d + obj.o_packch)


def low(msgs):
    return [m.lower() for m in msgs]


def line_dir(g, n):
    """n free floor cells in a row (no monsters) in some direction next to the player: returns (direction key,
    [(y, x)...]) or None."""
    for k, (dy, dx) in DIRS.items():
        cells = [(g.hero.y + dy * i, g.hero.x + dx * i) for i in range(1, n + 1)]
        if all(g.chat(y, x) == "." and g.moat(y, x) is None for (y, x) in cells):
            return k, cells
    return None


def wall_dir(g):
    for k, (dy, dx) in DIRS.items():
        if g.chat(g.hero.y + dy, g.hero.x + dx) in "|-":
            return k
    return None


class ChargeTest(unittest.TestCase):
    def test_every_zap_uses_one_charge(self):
        """obj->o_charges-- at the end of do_zap() (every kind uses a charge except the two early returns below)."""
        for which in range(14):
            if which == WS_DRAIN:
                continue                                       # tested separately (a charge is used with or without a target)
            game = empty_game(7)
            g = game._g
            o = give(g, STICK, which)
            n = o.o_charges
            self.assertGreater(n, 0)
            zap(game, o, "h")
            while game.waiting.kind in ("more", "line"):
                game.send("\x1b" if game.waiting.kind == "line" else " ")
            self.assertEqual(o.o_charges, n - 1, which)

    def test_empty_wand_does_nothing(self):
        """o_charges == 0: msg("nothing happens") and return; charges never go negative."""
        game = empty_game()
        g = game._g
        o = give(g, STICK, WS_FIRE)
        o.o_charges = 0
        k, y, x = free_dir(g)
        tp = put_monster(g, "Z", y, x, hp=500)
        r = zap(game, o, k)
        self.assertEqual(r.messages[-1], "Nothing happens")
        self.assertEqual(o.o_charges, 0)
        self.assertEqual(tp.t_stats.s_hpt, 500)
        self.assertFalse(g.ws_info[WS_FIRE].oi_know)

    def test_not_a_stick(self):
        """Not a wand: after = FALSE, msg("you can't zap with that!"), no turn used."""
        game = empty_game()
        g = game._g
        weapon = g.cur_weapon
        t0 = g.turn
        r = game.send("zh" + weapon.o_packch)
        self.assertEqual(r.messages[-1], "You can't zap with that!")
        self.assertEqual(g.turn, t0)
        self.assertEqual(weapon.o_type, WEAPON)


class LightTest(unittest.TestCase):
    def test_lights_dark_room(self):
        """WS_LIGHT: proom->r_flags &= ~ISDARK; enter_room(&hero); message "the room is lit by a shimmering ... light"."""
        game = empty_game()
        g = game._g
        g.proom.r_flags |= ISDARK
        o = give(g, STICK, WS_LIGHT)
        n = o.o_charges
        r = zap(game, o, "h")
        self.assertFalse(g.proom.r_flags & ISDARK)
        self.assertTrue(g.ws_info[WS_LIGHT].oi_know)
        self.assertTrue(any(m.startswith("The room is lit by a shimmering") for m in r.messages), r.messages)
        self.assertEqual(o.o_charges, n - 1)

    def test_corridor(self):
        """In a passage (proom has ISGONE): only "the corridor glows and then fades", and a charge is used as usual."""
        game = empty_game()
        g = game._g
        spot = None
        for y in range(1, 23):
            for x in range(80):
                if (g.flat(y, x) & F_PASS) and step_ok(g.chat(y, x)) and g.moat(y, x) is None:
                    spot = (y, x)
                    break
            if spot:
                break
        g.hero.set(*spot)
        g.proom = roomin(g, g.hero)
        self.assertTrue(g.proom.r_flags & ISGONE)
        o = give(g, STICK, WS_LIGHT)
        n = o.o_charges
        r = zap(game, o, "h")
        self.assertIn("The corridor glows and then fades", r.messages)
        self.assertEqual(o.o_charges, n - 1)


class BoltTest(unittest.TestCase):
    """WS_ELECT / WS_FIRE / WS_COLD: fire_bolt(&hero, &delta, name); a hit deals 6x6 + add_dam(strength) (o_hplus 100
    always hits); when the monster saves, "the <name> whizzes past <monster>" without damage. Afterwards
    ws_info[which].oi_know = TRUE."""

    def _run(self, which, name, letter="Z"):
        hit = saved = 0
        for seed in SEEDS:
            game = empty_game(seed)
            g = game._g
            k, y, x = free_dir(g)
            tp = put_monster(g, letter, y, x, hp=500)
            o = give(g, STICK, which)
            n = o.o_charges
            r = zap(game, o, k)
            ms = low(r.messages)
            drop = 500 - tp.t_stats.s_hpt
            self.assertEqual(o.o_charges, n - 1)
            self.assertTrue(g.ws_info[which].oi_know)
            if any(("whizzes past" in m) for m in ms):
                saved += 1
                self.assertEqual(drop, 0, ms)
            elif letter == "D" and name == "flame":
                self.assertIn("the flame bounces off the dragon", ms)
                self.assertEqual(drop, 0)
                hit += 1
            else:
                bonus = tables.ADD_DAM[g.pstats.s_str]
                self.assertTrue(6 + bonus <= drop <= 36 + bonus, (which, seed, drop, ms))
                hit += 1
            if hit and saved:
                return
        self.fail("did not see both a hit and a save: hit=%d saved=%d" % (hit, saved))

    def test_fire(self):
        self._run(WS_FIRE, "flame")

    def test_cold(self):
        self._run(WS_COLD, "ice")

    def test_lightning(self):
        self._run(WS_ELECT, "bolt")

    def test_flame_bounces_off_dragon(self):
        """The dragon without a save: addmsg("the flame bounces") + " off the dragon", hit_monster is not called (no
        damage)."""
        self._run(WS_FIRE, "flame", letter="D")

    def test_bounce_off_wall_hits_hero(self):
        """Zapping at a wall: "the bolt bounces" off the wall and passes the player on the way back: roll(6, 6) damage
        without a save, "whizzes by you" with one."""
        got_hit = got_miss = False
        for seed in SEEDS:
            game = empty_game(seed)
            g = game._g
            k = wall_dir(g)
            if k is None:
                continue
            o = give(g, STICK, WS_ELECT)
            hp0 = g.pstats.s_hpt
            r = zap(game, o, k)
            ms = low(r.messages)
            self.assertIn("the bolt bounces", ms)
            if "you are hit by the bolt" in ms:
                self.assertTrue(6 <= hp0 - g.pstats.s_hpt <= 36, hp0 - g.pstats.s_hpt)
                got_hit = True
            elif "the bolt whizzes by you" in ms:
                self.assertEqual(g.pstats.s_hpt, hp0)
                got_miss = True
            if got_hit and got_miss:
                return
        self.fail("hit=%s miss=%s" % (got_hit, got_miss))


class MissileTest(unittest.TestCase):
    def test_missile(self):
        """WS_MISSILE: bolt 1x4, o_hplus 100, o_dplus 1, ISMISL, o_launch = the wielded weapon's kind -> by roll_em's
        launcher rule the wielded weapon's o_hplus / o_dplus are added (Q-30, as in the original by default); the
        monster saves or it misses -> "the missle vanishes with a puff of smoke"."""
        hit = saved = 0
        for seed in SEEDS:
            game = empty_game(seed)
            g = game._g
            k, y, x = free_dir(g)
            tp = put_monster(g, "Z", y, x, hp=500)
            o = give(g, STICK, WS_MISSILE)
            n = o.o_charges
            w = g.cur_weapon
            r = zap(game, o, k)
            ms = low(r.messages)
            drop = 500 - tp.t_stats.s_hpt
            self.assertEqual(o.o_charges, n - 1)
            self.assertTrue(g.ws_info[WS_MISSILE].oi_know)
            if "the missle vanishes with a puff of smoke" in ms:
                self.assertEqual(drop, 0)
                saved += 1
            else:
                base = 1 + w.o_dplus + tables.ADD_DAM[g.pstats.s_str]
                self.assertTrue(base + 1 <= drop <= base + 4, (seed, drop, ms))
                hit += 1
            if hit and saved:
                return
        self.fail("hit=%d saved=%d" % (hit, saved))

    def test_missile_no_target(self):
        game = empty_game()
        g = game._g
        o = give(g, STICK, WS_MISSILE)
        r = zap(game, o, "h")
        self.assertIn("the missle vanishes with a puff of smoke", low(r.messages))


class StatusWandTest(unittest.TestCase):
    """The monster on the first cell along the line where step_ok is false (while (step_ok(winat(y, x))) ...)."""

    def _target(self, seed=3, letter="Z", hp=500, dist=1):
        game = empty_game(seed)
        g = game._g
        if dist == 1:
            k, y, x = free_dir(g)
        else:
            ld = line_dir(g, dist)
            if ld is None:
                return None
            k, cells = ld
            y, x = cells[-1]
        tp = put_monster(g, letter, y, x, hp=hp)
        return game, g, k, tp

    def test_invisible(self):
        """WS_INVIS: tp->t_flags |= ISINVIS."""
        game, g, k, tp = self._target()
        o = give(g, STICK, WS_INVIS)
        zap(game, o, k)
        self.assertTrue(tp.t_flags & ISINVIS)
        self.assertEqual(tp.t_stats.s_hpt, 500)

    def test_flytrap_lets_go(self):
        """When the target is a venus flytrap F, player.t_flags &= ~ISHELD first (all five "find a monster along a
        line" wands do this; invisibility is used here)."""
        game, g, k, tp = self._target(letter="F")
        g.player.t_flags |= ISHELD
        o = give(g, STICK, WS_INVIS)
        zap(game, o, k)
        # In the same turn the flytrap attacks again and may grab once more; check that it really became invisible before
        # looking at messages / state
        self.assertTrue(tp.t_flags & ISINVIS)

    def test_flytrap_lets_go_flag(self):
        """Calling the do_zap branch directly (without the monster moves at the end of the turn): ISHELD is cleared."""
        from core.sticks import do_zap
        game, g, k, tp = self._target(letter="F")
        o = give(g, STICK, WS_CANCEL)
        g.player.t_flags |= ISHELD
        dy, dx = DIRS[k]
        g.delta.y, g.delta.x = dy, dx
        gen = do_zap(g)
        next(gen)                                   # get_item reads a key
        try:
            gen.send(o.o_packch)
        except StopIteration:
            pass
        self.assertFalse(g.player.t_flags & ISHELD)
        self.assertTrue(tp.t_flags & ISCANC)

    def test_cancel(self):
        """WS_CANCEL: ISCANC; clears ISINVIS | CANHUH; t_disguise = t_type."""
        game, g, k, tp = self._target(letter="M")
        tp.t_flags |= ISINVIS | CANHUH
        tp.t_disguise = "Q"                     # any letter (step_ok is false, so the bolt stops at it)
        o = give(g, STICK, WS_CANCEL)
        zap(game, o, k)
        self.assertTrue(tp.t_flags & ISCANC)
        self.assertFalse(tp.t_flags & (ISINVIS | CANHUH))
        self.assertEqual(tp.t_disguise, "M")

    def test_disguised_xeroc_is_passed_over(self):
        """A xeroc disguised as an item: winat() returns the disguise character ('!'), step_ok('!') is true and the line
        passes it; that is how the original works, so a cancellation wand cannot hit it (it hits the wall behind,
        nothing happens, and a charge is used as usual)."""
        game, g, k, tp = self._target(letter="X")
        tp.t_disguise = "!"
        o = give(g, STICK, WS_CANCEL)
        n = o.o_charges
        zap(game, o, k)
        self.assertFalse(tp.t_flags & ISCANC)
        self.assertEqual(tp.t_disguise, "!")
        self.assertEqual(o.o_charges, n - 1)

    def test_haste(self):
        """WS_HASTE_M: a slowed monster returns to normal (ISSLOW cleared, not hasted); otherwise ISHASTE is added;
        then runto (ISRUN)."""
        game, g, k, tp = self._target()
        o = give(g, STICK, WS_HASTE_M)
        zap(game, o, k)
        self.assertTrue(tp.t_flags & ISHASTE)
        self.assertTrue(tp.t_flags & ISRUN)
        game, g, k, tp = self._target()
        tp.t_flags |= ISSLOW
        o = give(g, STICK, WS_HASTE_M)
        zap(game, o, k)
        self.assertFalse(tp.t_flags & ISSLOW)
        self.assertFalse(tp.t_flags & ISHASTE)

    def test_slow(self):
        """WS_SLOW_M: a hasted monster returns to normal (ISHASTE cleared, not slowed); otherwise ISSLOW is added;
        t_turn = TRUE; runto."""
        game, g, k, tp = self._target()
        o = give(g, STICK, WS_SLOW_M)
        zap(game, o, k)
        self.assertTrue(tp.t_flags & ISSLOW)
        self.assertTrue(tp.t_flags & ISRUN)
        game, g, k, tp = self._target()
        tp.t_flags |= ISHASTE
        o = give(g, STICK, WS_SLOW_M)
        zap(game, o, k)
        self.assertFalse(tp.t_flags & ISHASTE)
        self.assertFalse(tp.t_flags & ISSLOW)

    def test_polymorph(self):
        """WS_POLYMORPH: the same monster structure gets new_monster(tp, rnd(26)+'A', same position): kind, hit points
        and flags all start over; t_oldch and t_pack (what it carries) are kept; identified when the change is seen."""
        changed = 0
        for seed in SEEDS:
            r = self._target(seed)
            game, g, k, tp = r
            pos = tp.t_pos.tup()
            loot = give(g, STICK, WS_NOP)
            g.pack.remove(loot)
            g.pack_used[ord(loot.o_packch) - 97] = False
            g.inpack -= 1
            tp.t_pack = [loot]
            tp.t_flags |= ISCANC | ISHASTE
            oldch = tp.t_oldch
            o = give(g, STICK, WS_POLYMORPH)
            zap(game, o, k)
            self.assertIn(tp, g.mlist)
            self.assertEqual(tp.t_pos.tup(), pos)
            self.assertIs(g.moat(*pos), tp)
            self.assertEqual(tp.t_pack, [loot])
            self.assertEqual(tp.t_oldch, oldch)
            self.assertNotEqual(tp.t_stats.s_hpt, 500)             # hit points rolled again for the new kind
            self.assertFalse(tp.t_flags & ISCANC)                  # all old flags cleared
            self.assertTrue(g.ws_info[WS_POLYMORPH].oi_know)      # seen: identified
            if tp.t_type != "Z":
                changed += 1
            if changed >= 3:
                return
        self.fail("polymorph never changed the monster type")

    def test_teleport_away(self):
        """WS_TELAWAY: find_floor(NULL, &new_pos, FALSE, TRUE) until it is not the player's position; t_dest = &hero;
        ISRUN; relocate."""
        game, g, k, tp = self._target()
        tp.t_flags |= ISHELD                     # a held monster does not move this turn, so the landing spot can be checked
        old = tp.t_pos.tup()
        o = give(g, STICK, WS_TELAWAY)
        zap(game, o, k)
        new = tp.t_pos.tup()
        self.assertNotEqual(new, old)
        self.assertNotEqual(new, g.hero.tup())
        self.assertIs(g.moat(*new), tp)
        self.assertIsNone(g.moat(*old))
        self.assertTrue(tp.t_flags & ISRUN)
        self.assertIn(roomin(g, tp.t_pos), g.rooms)
        self.assertTrue(step_ok(g.chat(*new)))

    def test_teleport_to(self):
        """WS_TELTO: new_pos = hero + delta (pulled to the cell in front of the player)."""
        for seed in SEEDS:
            r = self._target(seed, dist=3)
            if r is None:
                continue
            game, g, k, tp = r
            tp.t_flags |= ISHELD
            o = give(g, STICK, WS_TELTO)
            dy, dx = DIRS[k]
            want = (g.hero.y + dy, g.hero.x + dx)
            zap(game, o, k)
            self.assertEqual(tp.t_pos.tup(), want)
            self.assertIs(g.moat(*want), tp)
            self.assertTrue(tp.t_flags & ISRUN)
            return
        self.fail("no straight line of 3 floor squares")

    def test_nothing_wand(self):
        """WS_NOP: does nothing (break), a charge is used as usual; the monster is unchanged."""
        game, g, k, tp = self._target()
        flags = tp.t_flags
        o = give(g, STICK, WS_NOP)
        n = o.o_charges
        zap(game, o, k)
        self.assertEqual(o.o_charges, n - 1)
        self.assertEqual(tp.t_stats.s_hpt, 500)
        self.assertEqual(tp.t_flags & (ISINVIS | ISCANC | ISHASTE | ISSLOW), flags & (ISINVIS | ISCANC | ISHASTE | ISSLOW))


class DrainTest(unittest.TestCase):
    def _room_cells(self, g, n):
        rp = g.proom
        out = []
        for y in range(rp.r_pos.y + 1, rp.r_pos.y + rp.r_max.y - 1):
            for x in range(rp.r_pos.x + 1, rp.r_pos.x + rp.r_max.x - 1):
                if g.chat(y, x) == "." and g.moat(y, x) is None and (y, x) != g.hero.tup():
                    if abs(y - g.hero.y) > 1 or abs(x - g.hero.x) > 1:
                        out.append((y, x))
        return out[:n]

    def test_drain_splits_half_hp(self):
        """drain(): pstats.s_hpt /= 2; cnt = s_hpt / number of targets; each monster loses cnt, those at <= 0 are
        killed(); the rest runto."""
        game = empty_game(3)
        g = game._g
        cells = self._room_cells(g, 2)
        self.assertEqual(len(cells), 2)
        g.pstats.s_hpt = 101
        a = put_monster(g, "Z", *cells[0], hp=80)
        b = put_monster(g, "Z", *cells[1], hp=20)
        other = None
        for rp in g.rooms:                          # one in another room: unaffected
            if rp is g.proom or rp.r_flags & ISGONE:
                continue
            y, x = rp.r_pos.y + 1, rp.r_pos.x + 1
            if g.chat(y, x) == "." and g.moat(y, x) is None:
                other = put_monster(g, "Z", y, x, hp=80)
                break
        o = give(g, STICK, WS_DRAIN)
        n = o.o_charges
        zap(game, o, "h")
        # 101 / 2 = 50 (integer division); 50 / 2 = 25
        self.assertEqual(g.pstats.s_hpt, 50)
        self.assertEqual(a.t_stats.s_hpt, 55)
        self.assertNotIn(b, g.mlist)                # 20 - 25 <= 0: killed()
        self.assertEqual(o.o_charges, n - 1)
        if other is not None:
            self.assertEqual(other.t_stats.s_hpt, 80)

    def test_drain_too_weak(self):
        """pstats.s_hpt < 2: msg("you are too weak to use it") and return, no charge used (Q-36)."""
        game = empty_game()
        g = game._g
        g.pstats.s_hpt = 1
        o = give(g, STICK, WS_DRAIN)
        n = o.o_charges
        r = zap(game, o, "h")
        self.assertIn("You are too weak to use it", r.messages)
        self.assertEqual(o.o_charges, n)
        self.assertEqual(g.pstats.s_hpt, 1)

    def test_drain_nobody(self):
        """No target: msg("you have a tingling feeling"), hit points unchanged; a charge is used as usual (o_charges--
        after drain() returns)."""
        game = empty_game()
        g = game._g
        o = give(g, STICK, WS_DRAIN)
        n = o.o_charges
        hp = g.pstats.s_hpt
        r = zap(game, o, "h")
        self.assertEqual(r.messages[-1], "You have a tingling feeling")
        self.assertEqual(g.pstats.s_hpt, hp)
        self.assertEqual(o.o_charges, n - 1)


if __name__ == "__main__":
    unittest.main()
