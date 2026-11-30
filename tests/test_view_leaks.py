"""Two places where view() could leak hidden information.

1. visible: the result does not depend on whether undiscovered hidden doors / passages exist; for drawn cells it is
   the same as plain cansee().
2. discoveries: sorted by look, not by core's internal kind number.
"""

import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import Game  # noqa: E402
from core.chase import roomin  # noqa: E402
from core.const import F_PASS, F_REAL, ISDARK, ISGONE, NUMCOLS, POTION, RING, SCROLL, STICK, step_ok  # noqa: E402


def old_visible(game):
    """The plain cansee() algorithm (reading F_PASS from the truth), used only to check that drawn cells give the same
    result."""
    g = game._g
    hero = g.hero
    out = {(hero.y, hero.x)}
    from core.const import ISBLIND
    if g.player.t_flags & ISBLIND:
        return frozenset(out)
    for y in range(max(1, hero.y - 1), min(22, hero.y + 1) + 1):
        for x in range(max(0, hero.x - 1), min(79, hero.x + 1) + 1):
            if ((g.flat(y, x) & F_PASS) and y != hero.y and x != hero.x
                    and not step_ok(g.chat(y, hero.x)) and not step_ok(g.chat(hero.y, x))):
                continue
            out.add((y, x))
    rp = g.proom
    if rp is not None and any(rp is r for r in g.rooms) and not (rp.r_flags & ISDARK):
        for y in range(max(1, rp.r_pos.y), min(22, rp.r_pos.y + rp.r_max.y) + 1):
            for x in range(max(0, rp.r_pos.x), min(79, rp.r_pos.x + rp.r_max.x) + 1):
                if g.flat(y, x) & F_PASS:
                    continue
                first = None
                for r in g.rooms:
                    if (x <= r.r_pos.x + r.r_max.x and r.r_pos.x <= x
                            and y <= r.r_pos.y + r.r_max.y and r.r_pos.y <= y):
                        first = r
                        break
                if first is rp:
                    out.add((y, x))
    return frozenset(out)


def level_game(seed, depth):
    game = Game(seed)
    for _ in range(depth - 1):
        game._debug_descend()
    return game


def erase_unseen(g):
    """A world "without hidden things": hidden doors become ordinary walls; passage cells still blank on screen
    (including hidden passages and the passage outside a hidden door) become rock. The player sees exactly the same
    screen in both worlds."""
    for i in range(len(g.p_ch)):
        f = g.p_flags[i]
        if not (f & F_REAL) and g.p_ch[i] in "|-" and not (f & F_PASS):
            g.p_flags[i] = f | F_REAL                         # hidden door -> wall
        elif (f & F_PASS) and g.screen.ch[i] == " ":
            g.p_ch[i] = " "
            g.p_flags[i] = (f & ~F_PASS & ~0x0f) | F_REAL     # passage cell not drawn yet -> rock


def place(g, y, x):
    g.hero.set(y, x)
    g.proom = roomin(g, g.hero)


class VisibleTest(unittest.TestCase):
    def test_hidden_door_on_right_wall(self):
        """Seed 3, level 2: hidden door (18, 48) on the right wall of a lit room. With plain cansee(), standing in the
        room, (18, 49) is missing from visible (while every other cell of the column outside the right wall is
        present), which would point at the hidden door."""
        game = level_game(3, 2)
        g = game._g
        self.assertFalse(g.flat(18, 48) & F_REAL)
        self.assertEqual(g.screen.ch[18 * NUMCOLS + 49], " ")
        self.assertFalse(g.proom.r_flags & ISDARK)
        v = game.view().visible
        self.assertNotIn((18, 49), old_visible(game))       # plain cansee(): this cell is missing
        self.assertIn((18, 49), v)                           # now: like every other cell of the column outside the right wall
        col = {y for (y, x) in v if x == 49}
        self.assertIn(17, col)
        self.assertIn(19, col)

    def test_same_with_or_without_hidden_things(self):
        """A range of levels with several standing spots on each (floor in rooms, passage cells already drawn): after
        standing there and running look() once as the game does, build a world "without hidden things" (exactly the same
        screen); visible is the same in both worlds, and drawn cells give the same result as plain cansee()."""
        from core.misc import look
        checked = 0
        for seed in range(1, 31):
            depth = 2 + seed % 9
            a = level_game(seed, depth)
            ga = a._g
            r = random.Random(seed)
            # Randomly draw some of the real passage cells on the screen as "already seen"
            for i in range(len(ga.p_ch)):
                if (ga.p_flags[i] & F_PASS) and (ga.p_flags[i] & F_REAL) and ga.p_ch[i] == "#"                         and r.random() < 0.4:
                    ga.screen.ch[i] = "#"
            spots = []
            for rp in ga.rooms:
                if rp.r_flags & ISGONE:
                    continue
                for y in range(rp.r_pos.y + 1, rp.r_pos.y + rp.r_max.y - 1):
                    for x in range(rp.r_pos.x + 1, rp.r_pos.x + rp.r_max.x - 1):
                        if step_ok(ga.chat(y, x)):
                            spots.append((y, x))
            for i, c in enumerate(ga.screen.ch):
                y, x = divmod(i, NUMCOLS)
                if 1 <= y <= 22 and c == "#" and (ga.p_flags[i] & F_PASS):
                    spots.append((y, x))
            r.shuffle(spots)
            for (y, x) in spots[:25]:
                place(ga, y, x)
                look(ga, False)
                b = a.clone()
                erase_unseen(b._g)
                va, vb = a.view().visible, b.view().visible
                self.assertEqual(a._g.screen.ch, b._g.screen.ch)
                self.assertEqual(va, vb, (seed, depth, (y, x), sorted(va ^ vb)))
                # Drawn cells: exactly the same as plain cansee() (the frontend only uses it to dim / mark "remembered")
                ov = old_visible(a)
                drawn = {(yy, xx) for (yy, xx) in ov | va if ga.screen.ch[yy * NUMCOLS + xx] != " "}
                self.assertEqual({c for c in drawn if c in va}, {c for c in drawn if c in ov},
                                 (seed, depth, (y, x)))
                checked += 1
        self.assertGreater(checked, 500)

    def test_blind_only_self(self):
        from core.const import ISBLIND
        game = level_game(5, 1)
        game._g.player.t_flags |= ISBLIND
        self.assertEqual(game.view().visible, frozenset({game._g.hero.tup()}))


class DiscoveriesTest(unittest.TestCase):
    def test_sorted_by_appearance(self):
        """After naming / identifying, the list is sorted by look and independent of kind numbers; each entry's look and
        name still match."""
        game = Game(11)
        g = game._g
        for t, info, look in ((POTION, g.pot_info, g.p_colors), (SCROLL, g.scr_info, g.s_names),
                              (RING, g.ring_info, g.r_stones), (STICK, g.ws_info, g.ws_made)):
            n = len(info)
            for k in (n - 1, 0, n // 2):
                info[k].oi_guess = "g%d" % k
            info[1].oi_know = True
            lst = game.view().discoveries[t]
            self.assertEqual(len(lst), 4)
            apps = [d["appearance"] for d in lst]
            self.assertEqual(apps, sorted(apps))
            for d in lst:
                k = list(look).index(d["appearance"])
                self.assertEqual(d["guess"], info[k].oi_guess)
                self.assertEqual(d["name"], info[k].oi_name if info[k].oi_know else None)
                if t == STICK:
                    self.assertEqual(d["stick_kind"], g.ws_type[k])

    def test_order_independent_of_kind_number(self):
        """Two games naming kinds at "the same alphabetical position of the look": the list order depends only on the look,
        not on the number."""
        game = Game(12)
        g = game._g
        order = sorted(range(len(g.p_colors)), key=lambda k: g.p_colors[k])
        # Name them one by one in reverse look order; at every step the list is sorted by look ascending
        for k in reversed(order):
            g.pot_info[k].oi_guess = "x"
            apps = [d["appearance"] for d in game.view().discoveries[POTION]]
            self.assertEqual(apps, sorted(apps))

    def test_view_does_not_touch_rng(self):
        game = Game(13)
        g = game._g
        g.pot_info[3].oi_guess = "a"
        g.pot_info[7].oi_know = True
        before = game._debug_rng_state(), game.state_digest()
        for _ in range(3):
            game.view()
        self.assertEqual((game._debug_rng_state(), game.state_digest()), before)


if __name__ == "__main__":
    unittest.main()
