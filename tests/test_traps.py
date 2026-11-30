"""Traps drawn by kind.

Checks: the rules by which the frontend records the kind of each trap (frontend/traps.py: found by searching,
identified, stepped on, the four conditions for teleport traps); random names searched / identified while hallucinating
are not recorded, nor anything that does not match; which icon the map uses; saved with the game, rebuilt by replaying
the recording for older saves; no keys sent.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from core.debug_start import DEBUG_ONLY_new_game_at_depth  # noqa: E402
from frontend.bindings import Bindings  # noqa: E402
from frontend.i18n import set_language  # noqa: E402
from frontend.saves import SaveStore  # noqa: E402
from frontend.session import Session  # noqa: E402
from frontend.traps import BY_NAME, KINDS, TrapTracker  # noqa: E402
from tests.test_monster_anims_icons import R, msgs, view  # noqa: E402


def rows(*put):
    r = [list("|..........|") for _ in range(6)]
    for y, x, ch in put:
        r[y - 1][x] = ch
    return ["".join(x) for x in r]


def found(*names):
    return SimpleNamespace(message_records=msgs(*[R("search.trap", trap=R("w", c="trap", s=n)) for n in names]))


def ident(name):
    return SimpleNamespace(message_records=msgs(R("trapid", trap=R("w", c="trap", s=name))))


def step(*ids):
    return SimpleNamespace(message_records=msgs(*[R(i) for i in ids]))


class TrackerTest(unittest.TestCase):
    def tracker(self, v):
        t = TrapTracker()
        t.update(None, v, None)
        return t

    def test_names_cover_the_eight_kinds(self):
        from core import tables
        self.assertEqual(list(BY_NAME), list(tables.TR_NAME))               # names and order follow core's trap name table
        self.assertEqual(len(set(KINDS)), 8)

    def test_search_assigns_in_scan_order(self):
        v0 = view(rows((3, 5, "@")))
        t = self.tracker(v0)
        self.assertEqual(t.icon_at(2, 4), "trap")                               # not recorded: the generic image
        v1 = view(rows((3, 5, "@"), (2, 6, "^")))
        t.update(v0, v1, found("a beartrap"), "s")
        self.assertEqual(t.icon_at(2, 6), "trap_bear")
        # Two found at once: the order of the messages = top to bottom, left to right
        v2 = view(rows((3, 5, "@"), (2, 6, "^"), (4, 4, "^"), (3, 6, "^")))
        t.update(v1, v2, found("a rust trap", "a teleport trap"), "s")
        self.assertEqual((t.icon_at(3, 6), t.icon_at(4, 4)), ("trap_rust", "trap_telep"))
        self.assertEqual(t.icon_at(2, 6), "trap_bear")

    def test_search_not_sure_means_generic(self):
        v0 = view(rows((3, 5, "@")))
        two = view(rows((3, 5, "@"), (2, 6, "^"), (4, 4, "^")))
        one = view(rows((3, 5, "@"), (2, 6, "^")))
        t = self.tracker(v0)
        t.update(v0, two, found("a beartrap"), "s")                             # one message, two new cells: no match
        self.assertTrue(t.trivial())
        t.update(v0, one, found("a beartrap"), "s", {"halu"})                   # hallucinating: the name is random, not recorded
        self.assertTrue(t.trivial())
        t.update(v0, one, found("a strange trap"), "s")                         # an unknown name
        self.assertTrue(t.trivial())
        far = view(rows((3, 5, "@"), (1, 9, "^")))                              # not next to the hero (revealed by magic mapping)
        t.update(v0, far, step("scr.map"), "ra")
        self.assertTrue(t.trivial())
        self.assertEqual(t.icon_at(1, 9), "trap")

    def test_identify_uses_the_direction_key(self):
        v = view(rows((3, 5, "@"), (3, 6, "^"), (2, 5, "^")))
        t = self.tracker(v)
        t.update(v, v, ident("a poison dart trap"), "^l")
        self.assertEqual((t.icon_at(3, 6), t.icon_at(2, 5)), ("trap_dart", "trap"))
        t.update(v, v, ident("a sleeping gas trap"), "^k", {"halu"})            # identified while hallucinating: not recorded
        self.assertEqual(t.icon_at(2, 5), "trap")
        t.update(v, v, ident("a sleeping gas trap"), "^k")
        self.assertEqual(t.icon_at(2, 5), "trap_sleep")
        t.update(v, v, ident("a trapdoor"), "^j")                               # no trap in that direction: not recorded
        self.assertEqual(len(t.cells), 2)

    def test_stepping_on_one(self):
        v0 = view(rows((3, 5, "@")))
        v1 = view(rows((3, 6, "@")))
        for mid, kind in (("trap.bear", "trap_bear"), ("trap.sleep", "trap_sleep"), ("trap.arrow.miss", "trap_arrow"),
                          ("trap.dart.hit", "trap_dart"), ("trap.rust", "trap_rust"), ("trap.myst.7", "trap_myst")):
            t = self.tracker(v0)
            t.update(v0, v1, step(mid), "l", {"halu"})                          # the effect of stepping on it is real: recorded even while hallucinating
            self.assertEqual(t.icon_at(3, 6), kind, mid)
        t = self.tracker(v0)
        t.update(v0, view(rows((3, 6, "@")), level=2), step("trap.door"), "l")  # trapdoor: new level, cleared
        self.assertTrue(t.trivial())

    def test_teleport_trap_needs_all_four_conditions(self):
        v0 = view(rows((3, 2, "@")))
        gone = view(rows((3, 3, "^"), (6, 9, "@")))                             # one step right, the hero is far away and that cell became ^
        t = self.tracker(v0)
        t.update(v0, gone, step(), "l")
        self.assertEqual(t.icon_at(3, 3), "trap_telep")
        for name, (v1, r, keys, tags) in {
            "not a single step": (gone, step(), "L", ()),
            "with a count": (gone, step(), "3l", ()),
            "with a trap message": (gone, step("trap.myst.1"), "l", ()),
            "hero still next to it": (view(rows((3, 3, "^"), (4, 3, "@"))), step(), "l", ()),
            "target cell is not ^": (view(rows((6, 9, "@"))), step(), "l", ()),
            "levitating": (gone, step(), "l", {"levit"}),
            "confused": (gone, step(), "l", {"confused"}),
        }.items():
            t = self.tracker(v0)
            t.update(v0, v1, r, keys, tags)
            self.assertNotEqual(t.icon_at(3, 3), "trap_telep", name)

    def test_dict_round_trip_and_garbage(self):
        v0 = view(rows((3, 5, "@")))
        t = self.tracker(v0)
        t.update(v0, view(rows((3, 5, "@"), (2, 6, "^"))), found("a beartrap"), "s")
        d = json.loads(json.dumps(t.to_dict()))
        self.assertEqual(TrapTracker.from_dict(d).to_dict(), t.to_dict())
        for bad in (None, [], {"cells": "x"}, {"cells": [[1], [99, 99, "trap_bear"], [2, 2, "trap"], [2, 2, 5]]}):
            self.assertTrue(TrapTracker.from_dict(bad).trivial(), bad)


class GameTest(unittest.TestCase):
    def setUp(self):
        import pygame
        pygame.init()
        set_language("en")
        self.dir = tempfile.mkdtemp(prefix="rogue_test_traps_")

    def tearDown(self):
        set_language("en")
        shutil.rmtree(self.dir, ignore_errors=True)

    def test_real_search_identify_icons_save_and_rebuild(self):
        """A trap found by searching in a real game: the kind recorded matches the message, and identifying it agrees;
        the main view uses that kind's icon; it is saved with the game, and an older save without this entry is rebuilt
        from the recording with the same result."""
        import pygame
        from frontend.render import H, Renderer, W
        s = hit = None
        for seed in range(1, 200):
            s = Session(SaveStore(os.path.join(self.dir, "saves")), seed_fn=lambda: seed,
                        bindings=Bindings({"preset": "modern"}))
            s.prefs["hints"] = False
            s.start(DEBUG_ONLY_new_game_at_depth(seed, 12))
            for _ in range(12):
                if s.game.over or s.mode != "play" or s.game.waiting.kind != "command":
                    break
                n = len(s.game.recording.chunks)
                s.press("s")
                while s.more_active:
                    s.press(" ")
                ids = [p.rec.id for mr in s.result.message_records for p in mr.parts if p.rec is not None]
                if "search.trap" in ids and len(s.traps.cells) == 1 and s.mode == "play" and not s.game.over:
                    hit = n
                    break
            if hit is not None:
                break
        self.assertIsNotNone(hit, "no seed found a trap by searching")
        (cell, kind), = s.traps.cells.items()
        hero = s.hero_pos()
        self.assertEqual(s.screen_char(*cell), "^")
        self.assertEqual(max(abs(cell[0] - hero[0]), abs(cell[1] - hero[1])), 1)
        self.assertIn(kind, KINDS)
        r = Renderer()
        self.assertEqual(r.floor_icon(s, cell[0], cell[1], "^"), kind)
        self.assertEqual(r.floor_icon(s, 1, 1, "^"), "trap")                    # not recorded elsewhere: the generic image
        self.assertTrue(all(r.a.icons.has(k) for k in KINDS + ("trap",)))
        c = pygame.Surface((W, H))
        names = set()
        orig = r.world().item_img

        def spy(name, dim=False):
            names.add(name)
            return orig(name, dim)
        r.world().item_img = spy
        r.draw(c, s)
        self.assertIn(kind, names)                                              # the main view draws this kind
        # Hover / left click / right-click menu descriptions name the kind (the same records as the icon); unrecorded
        # traps are still just "trap"
        from frontend.i18n import text as tx
        from frontend.traps import NAME_OF
        tip = s.map_tip(*cell)
        self.assertEqual(tip[0][0].text, "'^': " + NAME_OF[kind])
        self.assertEqual(tip[0][0].rec.args["desc"].args, {"c": "trap", "s": NAME_OF[kind]})
        set_language("zh")
        self.assertNotIn("\u9677\u9631\u300d", tx(tip[0][0]))
        self.assertTrue(tx(tip[0][0]).startswith("\u300c^\u300d\uff1a"))
        set_language("en")
        n0 = len(s.game.recording.chunks)
        s.map_menu(cell[0], cell[1])
        self.assertEqual(s.ui[-1].items[0].label.text, "'^': " + NAME_OF[kind])
        s.ui.pop()
        saved = dict(s.traps.cells)
        s.traps.cells.clear()
        self.assertEqual(s.map_tip(*cell)[0][0].text, "'^': trap")              # kind unknown: as before
        s.traps.cells.update(saved)
        self.assertEqual(len(s.game.recording.chunks), n0)                      # no keys sent
        if s.game.waiting.kind == "command":                                    # identify it once more: the kind stays the same
            d = (cell[0] - hero[0], cell[1] - hero[1])
            key = {(0, -1): "h", (0, 1): "l", (-1, 0): "k", (1, 0): "j", (-1, -1): "y", (-1, 1): "u", (1, -1): "b",
                   (1, 1): "n"}[d]
            s.press("^")
            s.press(key)
            while s.more_active:
                s.press(" ")
            self.assertEqual(s.traps.cells.get(cell), kind)
        if s.game.over or s.mode != "play" or s.game.waiting.kind != "command":
            return
        want = s.traps.to_dict()
        s.press("S")
        s.press("y")
        self.assertEqual(s.mode, "end")
        notes = s.store.read_notes("rogue.save")
        self.assertEqual(json.loads(notes)["traps"], want)
        rec = s.store.read("rogue.save")
        d = json.loads(notes)
        del d["traps"]
        s.store.write("rogue.save", rec)
        s.store.write_notes("rogue.save", json.dumps(d))
        s2 = Session(SaveStore(os.path.join(self.dir, "saves")), seed_fn=lambda: 1,
                     bindings=Bindings({"preset": "modern"}))
        self.assertTrue(s2.load("rogue.save"))
        self.assertEqual(s2.traps.to_dict(), want)


if __name__ == "__main__":
    unittest.main()
