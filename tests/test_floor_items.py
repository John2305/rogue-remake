"""Items on the floor are drawn two ways, "held before" or not.

Checks: which cell the frontend records for dropped / thrown things (frontend/floor.py), with nothing recorded in the
uncertain cases; things never held get a generic icon (a placeholder): the potion is no particular colour, the weapon no
particular weapon; saved with the game, rebuilt by replaying the recording for older saves; no keys sent.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from frontend.bindings import Bindings  # noqa: E402
from frontend.floor import FloorTracker, parse  # noqa: E402
from frontend.i18n import set_language  # noqa: E402
from frontend.itemicons import KIND_ICONS  # noqa: E402
from frontend.saves import SaveStore  # noqa: E402
from frontend.session import Session  # noqa: E402
from tests.test_monster_anims_icons import line, res, view  # noqa: E402

KEYS = {(0, -1): "h", (0, 1): "l", (-1, 0): "k", (1, 0): "j"}


def arrows(n):
    l = line("e", ")", kind="arrow", n=n)
    l.name = "%d arrows" % n
    return l


def rows(*put):
    """A six-row room; put = (row, column, character)... (rows start at 1, as on screen)."""
    r = [list("|..........|") for _ in range(6)]
    for y, x, ch in put:
        r[y - 1][x] = ch
    return ["".join(x) for x in r]


class TrackerTest(unittest.TestCase):
    def tracker(self, v):
        t = FloorTracker()
        t.update(None, v, None)
        return t

    def test_parse(self):
        self.assertEqual(parse("de"), ("drop", "e"))
        self.assertEqual(parse("d*e"), ("drop", "e"))
        self.assertEqual(parse("tle"), ("throw", (0, 1), "e"))
        self.assertEqual(parse("3tl*e"), ("throw", (0, 1), "e"))
        for k in ("", "t", "tl", "d", "h", "s", "ze", "qe"):
            self.assertIsNone(parse(k), k)

    def test_throw_lands_and_is_remembered_then_forgotten(self):
        v0 = view(rows((2, 2, "@")), inventory=[arrows(5)])
        t = self.tracker(v0)
        v1 = view(rows((2, 2, "@"), (3, 8, ")")), inventory=[arrows(4)])        # landed one cell beside the line
        t.update(v0, v1, res(), "tle")
        self.assertEqual(t.kind_at(3, 8, ")"), ("weapon", "arrow"))
        self.assertIsNone(t.kind_at(3, 8, "!"))                                 # the type does not match: does not count
        self.assertIsNone(t.kind_at(2, 8, ")"))
        v2 = view(rows((2, 2, "@"), (3, 8, "K")), inventory=[arrows(4)])        # a monster stands on it: still remembered
        t.update(v1, v2, res(), "s")
        self.assertEqual(t.kind_at(3, 8, ")"), ("weapon", "arrow"))
        v3 = view(rows((2, 2, "@")), inventory=[arrows(4)])                     # the cell became floor: picked up, forgotten
        t.update(v2, v3, res(), "s")
        self.assertTrue(t.trivial())

    def test_not_sure_means_not_recorded(self):
        v0 = view(rows((2, 2, "@"), (2, 8, "K")), inventory=[arrows(5)])
        cases = {
            "hit something (thunk)": (rows((2, 2, "@"), (2, 8, "K"), (3, 8, ")")), res("thunk"), "tle"),
            "vanished on landing": (rows((2, 2, "@"), (2, 8, "K"), (3, 8, ")")), res("fall.vanish"), "tle"),
            "two new cells": (rows((2, 2, "@"), (2, 8, "K"), (3, 8, ")"), (1, 7, ")")), res(), "tle"),
            "uncovered by a monster moving away": (rows((2, 2, "@"), (2, 8, ")"), (3, 9, "K")), res(), "tle"),
            "not near the line": (rows((2, 2, "@"), (2, 8, "K"), (5, 3, ")")), res(), "tle"),
            "nothing appeared on screen": (rows((2, 2, "@"), (2, 8, "K")), res(), "tle"),
            "not a throw command": (rows((2, 2, "@"), (2, 8, "K"), (3, 8, ")")), res(), "s"),
        }
        for name, (new_rows, r, keys) in cases.items():
            t = self.tracker(v0)
            t.update(v0, view(new_rows, inventory=[arrows(4)]), r, keys)
            self.assertTrue(t.trivial(), name)
        t = self.tracker(v0)                                                    # the pack line did not go down: not recorded
        t.update(v0, view(rows((2, 2, "@"), (2, 8, "K"), (3, 8, ")")), inventory=[arrows(5)]), res(), "tle")
        self.assertTrue(t.trivial())
        t = self.tracker(v0)                                                    # the hero moved: not recorded
        t.update(v0, view(rows((2, 3, "@"), (2, 8, "K"), (3, 8, ")")), inventory=[arrows(4)]), res(), "tle")
        self.assertTrue(t.trivial())

    def test_drop_needs_the_message_and_only_kinds_with_their_own_icon(self):
        potion = line("f", "!", look=("color", "blue"))
        potion.name = "a blue potion"
        scroll = line("g", "?")
        scroll.name = "a scroll"
        v0 = view(rows((2, 2, "@")), inventory=[potion, scroll])
        t = self.tracker(v0)
        t.update(v0, view(rows((2, 2, "@")), inventory=[scroll]), res(), "df")          # no drop.done
        self.assertTrue(t.trivial())
        t.update(v0, view(rows((2, 2, "@")), inventory=[scroll]), res("drop.done"), "df")
        self.assertEqual(t.kind_at(2, 2, "!"), ("color", "blue"))
        t2 = self.tracker(v0)
        t2.update(v0, view(rows((2, 2, "@")), inventory=[potion]), res("drop.done"), "dg")
        self.assertEqual(t2.kind_at(2, 2, "?"), ("char", "?"))                  # scroll: a held one is drawn as the open sheet
        food = line("a", ":")
        food.name = "some food"
        v5 = view(rows((2, 2, "@")), inventory=[food])
        t3 = self.tracker(v5)
        t3.update(v5, view(rows((2, 2, "@")), inventory=[]), res("drop.done"), "da")
        self.assertTrue(t3.trivial())                                           # food has only one icon: nothing to record
        v9 = view(rows((2, 2, "@")), level=2, inventory=[scroll])               # new level: cleared
        t.update(v0, v9, res(), "s")
        self.assertTrue(t.trivial())

    def test_dict_round_trip_and_garbage(self):
        v0 = view(rows((2, 2, "@")), inventory=[arrows(5)])
        t = self.tracker(v0)
        t.update(v0, view(rows((2, 2, "@"), (2, 6, ")")), inventory=[arrows(4)]), res(), "tle")
        d = json.loads(json.dumps(t.to_dict()))
        self.assertEqual(FloorTracker.from_dict(d).to_dict(), t.to_dict())
        for bad in (None, [], {"items": "x"}, {"items": [[1], [99, 99, ")", "weapon", "arrow"], [2, 2, ":", "a", "b"],
                                                          [2, 2, ")", 3, 4]]}):
            self.assertTrue(FloorTracker.from_dict(bad).trivial(), bad)


class GameTest(unittest.TestCase):
    def setUp(self):
        import pygame
        pygame.init()
        set_language("en")
        self.dir = tempfile.mkdtemp(prefix="rogue_test_floor_")

    def tearDown(self):
        set_language("en")
        shutil.rmtree(self.dir, ignore_errors=True)

    def session(self, seed):
        s = Session(SaveStore(os.path.join(self.dir, "saves")), seed_fn=lambda: seed,
                    bindings=Bindings({"preset": "modern"}))
        s.prefs["hints"] = False
        s.press("n")
        return s

    def lit(self):
        for seed in range(1, 40):
            s = self.session(seed)
            rect, hero = s.lit_rect(), s.hero_pos()
            if rect is not None and rect[0] < hero[0] < rect[2] and rect[1] + 3 < hero[1] < rect[3] - 3 \
                    and not any("A" <= ch <= "Z" for row in s.view.screen[1:23] for ch in row):
                return s
        self.fail("no lit start room")

    def step(self, s, d):
        s.press(KEYS[d])
        while s.more_active:
            s.press(" ")

    def test_drop_then_generic_vs_known_icons_save_and_rebuild(self):
        from frontend.assets import GENERIC_ICONS
        from frontend.render import Renderer
        s = self.lit()
        r = Renderer()
        hero = s.hero_pos()
        a = next(l for l in s.view.inventory if "arrow" in l.name)
        s.press("d")
        s.press(a.letter)
        while s.more_active:
            s.press(" ")
        self.assertEqual(s.floor.kind_at(hero[0], hero[1], ")"), ("weapon", "arrow"))
        self.step(s, (0, 1))
        self.assertEqual(s.screen_char(*hero), ")")
        known = r.floor_icon(s, hero[0], hero[1], ")")
        self.assertEqual(known, KIND_ICONS["weapon"]["arrow"])            # held and dropped: as the player knows it
        self.assertTrue(r.a.icons.has(known))
        # Never held: one generic icon per type; scrolls, food and gold have only one icon, which is used as is
        self.assertEqual(r.floor_icon(s, hero[0], hero[1] + 3, ")"), "gen_weapon")
        for ch, name in GENERIC_ICONS.items():
            self.assertEqual(r.floor_icon(s, 3, 3, ch), name)
            g = r.a.icons.get(name)
            self.assertEqual(g.get_size(), (32, 32))
            self.assertIsNotNone(r.a.icons.get(name, True))                     # the dark "only remembered" version exists too
        self.assertEqual(set(GENERIC_ICONS), set("!?)]=/"))
        self.assertEqual(r.floor_icon(s, 3, 3, "*"), "item_gold")
        self.assertEqual(r.floor_icon(s, 3, 3, ":"), "item_food")               # food uses one image only
        s.floor.items[(3, 3)] = {"ch": "?", "kind": ("char", "?")}              # a scroll held and dropped: the open sheet
        self.assertEqual(r.floor_icon(s, 3, 3, "?"), "item_scroll")
        del s.floor.items[(3, 3)]
        self.assertEqual(r.floor_icon(s, 3, 3, "?"), "gen_scroll")
        # The generic potion (a bottle in a sack): fully opaque (nothing shows through), and the sack's colour is far
        # from the white / grey / silver / clear potions
        import pygame
        g = r.a.icons.get("gen_potion")
        self.assertTrue(all(g.get_at((x, y)).a in (0, 255) for x in range(32) for y in range(32)))

        def belly(img):
            px = [img.get_at((x, y)) for y in range(18, 26) for x in range(11, 21)]
            return tuple(sum(c[i] for c in px) / float(len(px)) for i in range(3))
        mine = belly(g)
        for other in ("kp_white", "kp_grey", "kp_silver", "kp_clear"):
            o = belly(r.a.icons.get(other))
            dist = sum((a - b) ** 2 for a, b in zip(mine, o)) ** 0.5
            self.assertGreater(dist, 45, (other, mine, o))
        # The sack's outline matches the belly of the other potion bottles (clearly a bottle in a sack); the cork shows
        # above it; clearly different from gold coins
        ref = r.a.icons.get("kp_clear")
        for y in range(15, 30):
            self.assertEqual([bool(g.get_at((x, y)).a) for x in range(32)],
                             [bool(ref.get_at((x, y)).a) for x in range(32)], y)
        self.assertEqual([tuple(g.get_at((x, y))) for y in range(1, 6) for x in range(32)],
                         [tuple(ref.get_at((x, y))) for y in range(1, 6) for x in range(32)])      # cork
        gold = r.a.icons.get("item_gold")
        differ = sum(1 for y in range(32) for x in range(32) if bool(g.get_at((x, y)).a) != bool(gold.get_at((x, y)).a))
        self.assertGreater(differ, 150)
        dist = sum((a - b) ** 2 for a, b in zip(mine, belly(gold))) ** 0.5
        self.assertGreater(dist, 45, (mine, belly(gold)))
        clear = r.a.icons.get("kp_clear")                                       # the clear potion was redrawn: opaque too
        self.assertTrue(all(clear.get_at((x, y)).a in (0, 255) for x in range(32) for y in range(32)))
        c = pygame.Surface((1280, 720))
        r.draw(c, s)                                                            # it can be drawn
        names = set()
        orig = r.world().item_img

        def spy(name, dim=False):
            names.add(name)
            return orig(name, dim)
        r.world().item_img = spy
        r.world().tag = None
        r.draw(c, s)
        self.assertIn(known, names)
        self.assertNotIn("item_weapon", names)                                  # the main view no longer shows that sword
        # Saved with the game; older saves without this entry in the side file are rebuilt from the recording, with the same result
        want = s.floor.to_dict()
        self.assertEqual(len(want["items"]), 1)
        s.press("S")
        s.press("y")
        self.assertEqual(s.mode, "end")
        notes = s.store.read_notes("rogue.save")
        self.assertEqual(json.loads(notes)["floor"], want)
        rec = s.store.read("rogue.save")
        s2 = Session(SaveStore(os.path.join(self.dir, "saves")), seed_fn=lambda: 1,
                     bindings=Bindings({"preset": "modern"}))
        self.assertTrue(s2.load("rogue.save"))
        self.assertEqual(s2.floor.to_dict(), want)
        d = json.loads(notes)
        del d["floor"]
        s2.store.write("rogue.save", rec)
        s2.store.write_notes("rogue.save", json.dumps(d))
        s3 = Session(SaveStore(os.path.join(self.dir, "saves")), seed_fn=lambda: 1,
                     bindings=Bindings({"preset": "modern"}))
        self.assertTrue(s3.load("rogue.save"))
        self.assertEqual(s3.floor.to_dict(), want)
        self.step(s3, (0, -1))                                                  # walk back, pick it up, walk away: forgotten
        self.step(s3, (0, -1))
        self.assertTrue(s3.floor.trivial())

    def test_thrown_arrows_are_remembered_where_they_show_up(self):
        s = self.lit()
        n0 = len(s.game.recording.chunks)
        hero = s.hero_pos()
        got = 0
        for d in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            before = {(y, x) for y in range(1, 23) for x in range(80) if s.screen_char(y, x) == ")"}
            a = next((l for l in s.view.inventory if "arrow" in l.name), None)
            if a is None:
                break
            s.press("t")
            s.press(KEYS[d])
            s.press(a.letter)
            while s.more_active:
                s.press(" ")
            self.assertEqual(s.hero_pos(), hero)
            after = {(y, x) for y in range(1, 23) for x in range(80) if s.screen_char(y, x) == ")"}
            new = after - before
            if len(new) == 1:
                (cell,) = new
                self.assertEqual(s.floor.kind_at(cell[0], cell[1], ")"), ("weapon", "arrow"), d)
                got += 1
        self.assertGreaterEqual(got, 2)
        self.assertEqual(len(s.floor.items), got)
        self.assertGreater(len(s.game.recording.chunks), n0)


if __name__ == "__main__":
    unittest.main()
