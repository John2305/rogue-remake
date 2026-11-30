"""Free wheel scrolling of the codex list, holding up / down in panels, "Enter: display name" only on entries that can
be renamed, no map / pack popups over full-page panels (including discoveries and the message log), and "last used"
turn numbers matching the status line."""

import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from core.debug_start import DEBUG_ONLY_new_game_at_depth  # noqa: E402
from frontend import codex as C  # noqa: E402
from frontend.bindings import HOLD_DELAY, Bindings  # noqa: E402
from frontend.controls import DiscPanel, TextPanel  # noqa: E402
from frontend.i18n import set_language  # noqa: E402
from frontend.saves import SaveStore  # noqa: E402
from frontend.session import Session  # noqa: E402


class Base(unittest.TestCase):
    def setUp(self):
        set_language("en")
        self.dir = tempfile.mkdtemp(prefix="rogue_fix021_")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.dir, ignore_errors=True)

    def session(self, seed=5, preset="modern"):
        s = Session(SaveStore(os.path.join(self.dir, "saves")), seed_fn=lambda: seed,
                    bindings=Bindings({"preset": preset}))
        s.press("\r")
        return s

    def draw(self, s):
        import pygame
        from frontend.render import H, Renderer, W
        Renderer().draw(pygame.Surface((W, H)), s)


class CodexScrollTest(Base):
    def open_items(self, s):
        s.trigger("f1")
        p = s.ui[-1]
        self.assertEqual(p.kind, "codex")
        p.store.unlock_all = True
        p.set_page("item")
        self.draw(s)
        return p

    def test_wheel_scrolls_past_selection(self):
        s = self.session()
        p = self.open_items(s)
        self.assertGreater(len(p.rows()), p.list_view)
        sel = p.sel["item"]
        lr = p.list_rect
        s.mouse = (lr[0] + 5, lr[1] + 5)
        for _ in range(40):
            s.wheel(-1)
            self.draw(s)
        top = len(p.rows()) - p.list_view
        self.assertEqual(p.list_scroll["item"], top)       # scrolled to the bottom and not pulled back to the selection
        self.assertEqual(p.sel["item"], sel)                # the selection did not change
        self.assertGreater(top, sel)
        s.trigger("down")                                   # the keyboard changed the entry: scroll it into view again
        self.draw(s)
        i = p.sel["item"]
        self.assertTrue(p.list_scroll["item"] <= i < p.list_scroll["item"] + p.list_view)

    def test_hold_down_repeats_and_stops(self):
        s = self.session()
        p = self.open_items(s)
        s.key_down("down", 10.0)
        a = p.sel["item"]
        self.assertTrue(s.busy())
        s.tick(10.0 + HOLD_DELAY * 0.5)
        self.assertEqual(p.sel["item"], a)                  # no repeating within the delay
        s.tick(10.0 + HOLD_DELAY + 0.01)
        b = p.sel["item"]
        self.assertGreater(b, a)
        s.tick(10.0 + HOLD_DELAY + 0.5)
        c = p.sel["item"]
        self.assertGreater(c, b)
        s.key_up("down", 10.0 + HOLD_DELAY + 0.5)
        s.tick(12.0)
        self.assertEqual(p.sel["item"], c)                  # stops when released

    def test_hold_in_disc_panel(self):
        s = self.session()
        s.ui.append(DiscPanel())
        self.draw(s)
        rows = s.disc_entries(0)
        self.assertGreater(len(rows), 2)
        s.key_down("down", 0.0)
        self.assertEqual(s.ui[-1].sel, 1)
        s.tick(HOLD_DELAY + 0.2)
        self.assertGreater(s.ui[-1].sel, 1)
        s.key_up("down", 1.0)

    def test_footer_enter_only_when_nameable(self):
        s = self.session()
        p = self.open_items(s)
        rs = p.rows()
        for i, r in enumerate(rs):
            if r[0] != "entry":
                continue
            p.select(i)
            self.assertEqual(p.can_name(), r[1] in C.RANDOM_CATS)
        for page in ("play", "monster", "rules"):
            p.set_page(page)
            if page in C.PAGES:
                self.assertFalse(p.can_name())
        from frontend.i18n import ui
        self.assertNotIn("Enter", ui("codex.footer"))
        self.assertIn("Enter", ui("codex.footer_name"))


class FullPanelTooltipTest(Base):
    def test_no_item_tooltip_over_disc_or_log(self):
        s = self.session()
        cell = s.bottom().cells["a"]
        s.motion(cell[0] + 5, cell[1] + 5)
        self.assertTrue(s.tooltips())
        s.ui.append(DiscPanel())
        self.assertEqual(s.tooltips(), [])
        s.ui[-1] = TextPanel("msglog", "msglog.title", [])
        self.assertEqual(s.tooltips(), [])
        s.ui.clear()
        self.assertTrue(s.tooltips())


class LastUseTurnTest(Base):
    def test_turn_is_status_bar_turn_after_use(self):
        s = Session(SaveStore(os.path.join(self.dir, "saves")), seed_fn=lambda: 5,
                    bindings=Bindings({"preset": "original"}))
        s.start(DEBUG_ONLY_new_game_at_depth(5, 3, kit=True))
        l = next(l for l in s.view.inventory if l.type_char == "!")
        t0 = s.game.turn
        s.press("q")
        s.press(l.letter)
        for _ in range(20):
            if s.game.over or s.game.waiting.kind == "command":
                break
            s.press(" " if s.game.waiting.kind == "more" else "\x1b")
        key = "!:" + l.appearance
        self.assertIn(key, s.usage.uses)
        self.assertEqual(s.usage.uses[key]["turn"], s.game.turn)
        self.assertGreater(s.usage.uses[key]["turn"], t0)


if __name__ == "__main__":
    unittest.main()
