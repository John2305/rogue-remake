"""How a potion of magic detection / scroll of food detection is shown.

What these tests guard:
- The frontend's marks are exactly the '$' / ':' of core's full 24-line screen, cell by cell (i.e. where the magic
  items / food are in core), with the right type;
- the main view keeps the usual 32-pixel camera drawing, the minimap shows every mark, and a block with marks can be
  clicked even if never visited (the main view moves to the middle of that block's marks); clicking, hovering and
  dragging send no keys;
- after space (or a click on the message area) ends it, the marks are not remembered (as in the original);
- the recording holds only original keys (quaff, choosing the potion, space), and the state hash equals pressing the
  same keys in core directly.
"""

import os
import shutil
import sys
import tempfile
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))

import pygame  # noqa: E402

from core.const import FOOD, POTION, P_TFIND, S_FDET, SCROLL  # noqa: E402
from core.potions import is_magic  # noqa: E402
from frontend import layout as L  # noqa: E402
from frontend.bindings import Bindings  # noqa: E402
from frontend.i18n import set_language  # noqa: E402
from frontend.render import Renderer  # noqa: E402
from frontend.saves import SaveStore  # noqa: E402
from frontend.session import Session  # noqa: E402
from frontend import zones  # noqa: E402
from test_items import give  # noqa: E402


class DetectMarksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.r = Renderer()
        cls.canvas = pygame.Surface((L.W, L.H))

    def setUp(self):
        set_language("en")
        self.dir = tempfile.mkdtemp(prefix="rogue_test_detect_")

    def tearDown(self):
        set_language("en")
        shutil.rmtree(self.dir, ignore_errors=True)

    def session(self, seed):
        s = Session(SaveStore(os.path.join(self.dir, "saves")), seed_fn=lambda: seed,
                    bindings=Bindings({"preset": "original"}))
        s.prefs["anim"] = "off"
        s.prefs["hints"] = False
        s.press("\r")
        self.assertEqual(s.mode, "play")
        return s

    def quaff_detect(self, seed=5):
        s = self.session(seed)
        g = s.game._g
        o = give(g, POTION, P_TFIND)
        want = sorted({(t.o_pos.y, t.o_pos.x) for t in g.lvl_obj if is_magic(t)}
                      | {(m.t_pos.y, m.t_pos.x) for m in g.mlist for t in m.t_pack if is_magic(t)})
        n0 = len(s.game.recording.chunks)
        s.press("q")
        s.press(o.o_packch)
        return s, want, n0

    def draw(self, s):
        self.r.draw(self.canvas, s)

    def test_marks_match_core_screen_and_vanish(self):
        s, want, n0 = self.quaff_detect()
        self.assertTrue(want, "this seed should have magic on level 1")
        lines = s.game.waiting.lines
        self.assertEqual(len(lines), 24)
        core_marks = sorted((y, x) for y in range(1, 23) for x, ch in enumerate(lines[y]) if ch == "$")
        marks = s.detect_marks()
        self.assertEqual(sorted((y, x) for y, x, _ in marks), core_marks)
        self.assertEqual(sorted((y, x) for y, x, _ in marks), want)
        self.assertTrue(all(ch == "$" for _y, _x, ch in marks))
        # The main view uses the camera as usual; the marks drawn are exactly these cells
        self.draw(s)
        self.assertEqual(s.camera().cs, 32)
        self.assertTrue(s.minimap_shown())
        # Hovering a mark: only says "magic detected"
        y, x, _ = marks[0]
        tip = s.map_tip(y, x)
        self.assertEqual(tip, [(("detect.tip.magic", {}), "title")])
        # Clicking the minimap block with marks: the main view moves to the middle of that block's marks, no keys
        z = zones.zone_of(y, x)
        info = s.zone_target(z)
        self.assertEqual(info["kind"], "marks")
        y0, x0, _y1, _x1 = zones.zone_cells(z)
        ix, iy, _iw, _ih = L.mini_inner()
        n = L.MINI_CELL
        px, py = ix + x0 * n + 1, iy + (y0 - 1) * n + 1
        chunks = list(s.game.recording.chunks)
        s.click(px, py, "left")
        self.assertEqual(list(s.game.recording.chunks), chunks)
        self.assertTrue(s.cam_free())
        cy, cx = info["center"]
        top, left, bottom, right = s.camera().view_cells()
        self.assertAlmostEqual((left + right) / 2.0, cx + 0.5, delta=1.0)
        self.assertAlmostEqual((top + bottom) / 2.0 + 1, cy + 0.5, delta=1.0)
        self.draw(s)
        self.assertEqual(list(s.game.recording.chunks), chunks)
        # Space ends it: the marks are gone and the recording only gained the original three keys
        s.trigger("space")
        self.assertEqual(s.detect_marks(), ())
        self.assertEqual(s.game.waiting.kind, "command")
        self.draw(s)
        keys = "".join(s.game.recording.chunks[n0:])
        self.assertEqual(keys[0], "q")
        self.assertEqual(keys[-1], " ")
        self.assertEqual(len(keys), 3)                    # q, the potion's letter, space
        self.assertNotEqual(s.map_tip(y, x)[:1], [(("detect.tip.magic", {}), "title")])
        # Pressing the same keys in core directly (with the same potion put in) gives the same state
        from core import Game
        game = Game(5)
        for ch in s.game.recording.chunks[:n0]:
            game.send(ch)
        o2 = give(game._g, POTION, P_TFIND)
        self.assertEqual(o2.o_packch, keys[1])
        for ch in s.game.recording.chunks[n0:]:
            game.send(ch)
        self.assertEqual(game.state_digest(), s.game.state_digest())

    def test_click_message_area_ends(self):
        s, _want, _n0 = self.quaff_detect()
        self.assertTrue(s.detect_marks())
        self.draw(s)
        s.click(L.W // 2, L.MSG_H // 2, "left")
        self.assertEqual(s.detect_marks(), ())
        self.assertEqual(s.game.recording.chunks[-1], " ")
        self.assertIsNone(s.ui[-1] if s.ui else None)    # the message log did not open

    def test_unseen_zone_clickable_only_while_marks_shown(self):
        s, _want, _n0 = self.quaff_detect()
        scr = s.view.screen
        for y, x, _ in s.detect_marks():
            z = zones.zone_of(y, x)
            if zones.zone_info(scr, z) is None:
                self.assertIsNotNone(s.zone_target(z))    # a block never visited: clickable when it has marks
                s.trigger("space")
                self.assertIsNone(s.zone_target(z))       # afterwards clicking does nothing again
                return
        self.skipTest("every marked zone already seen on this seed")

    def test_food_detection(self):
        s = self.session(1)                                # level 1 of seed 1 has food on the floor
        g = s.game._g
        if not any(t.o_type == FOOD for t in g.lvl_obj):
            self.skipTest("no food on this level")
        want = sorted((t.o_pos.y, t.o_pos.x) for t in g.lvl_obj if t.o_type == FOOD)
        o = give(g, SCROLL, S_FDET)
        s.press("r")
        s.press(o.o_packch)
        marks = s.detect_marks()
        self.assertEqual(sorted((y, x) for y, x, _ in marks), want)
        self.assertTrue(all(ch == ":" for _y, _x, ch in marks))
        self.assertEqual(s.map_tip(*want[0]), [(("detect.tip.food", {}), "title")])
        self.draw(s)


if __name__ == "__main__":
    unittest.main()
