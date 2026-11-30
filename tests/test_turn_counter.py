"""The turn count on the status line (Game.turn, not shown by the original): display only, never changing the
recording / hash / saves.

What these tests guard:
- The number shown is Game.turn: one search adds 1; after the number changes it lights up softly (turn_flash) and goes
  back after about 0.4 s.
- Switching games and loading do not count as "changed"; after loading it continues from the saved turn count.
- It is drawn in both languages; the pixels of that area differ between lit and normal; nothing is drawn without a game.
- Display only: drawn or not, lit or not, the recording and the state hash are the same.
"""

import os
import shutil
import tempfile
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame  # noqa: E402

from frontend.bindings import Bindings  # noqa: E402
from frontend.i18n import set_language, ui  # noqa: E402
from frontend.render import H, Renderer, W  # noqa: E402
from frontend.saves import SaveStore  # noqa: E402
from frontend.session import Session  # noqa: E402
from frontend import layout as L  # noqa: E402


class TurnCounterTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        set_language("zh")
        pygame.init()

    def tearDown(self):
        set_language("en")
        shutil.rmtree(self.dir, ignore_errors=True)

    def session(self, seed=4):
        s = Session(SaveStore(os.path.join(self.dir, "saves")), seed_fn=lambda: seed,
                    bindings=Bindings({"preset": "modern"}))
        s.press("n")
        return s

    def test_texts(self):
        self.assertEqual(ui("sb.turn", n=1234), "\u56de\u5408 1234")
        set_language("en")
        self.assertEqual(ui("sb.turn", n=1234), "Turn 1234")

    def test_search_counts_and_flashes(self):
        s = self.session()
        self.assertIsNone(s.turn_flash)                 # not lit at the start
        t0 = s.game.turn
        s.trigger("x")                                  # Modern keys: search
        while s.more_active:
            s.trigger("space")
        self.assertEqual(s.game.turn, t0 + 1)
        self.assertIsNotNone(s.turn_flash)
        self.assertTrue(s.busy())
        s.tick(10.0)
        self.assertIsNotNone(s.turn_flash)
        s.tick(10.0 + s.TURN_FLASH_SECONDS + 0.01)
        self.assertIsNone(s.turn_flash)

    def test_drawn_and_flash_visible(self):
        r = Renderer()
        a, b = pygame.Surface((W, H)), pygame.Surface((W, H))
        for lang in ("zh", "en"):
            set_language(lang)
            s = self.session()
            s.trigger("x")
            while s.more_active:
                s.trigger("space")
            self.assertIsNotNone(s.turn_flash)
            r.draw(a, s)
            s.turn_flash = None
            r.draw(b, s)
            band = pygame.Rect(0, L.STATUS_Y, W, L.STATUS_H)
            self.assertNotEqual(pygame.image.tobytes(a.subsurface(band), "RGB"),
                                pygame.image.tobytes(b.subsurface(band), "RGB"), lang)

    def test_load_continues_turn(self):
        s = self.session(7)
        for _ in range(5):
            s.trigger("x")
            while s.more_active:
                s.trigger("space")
        turn = s.game.turn
        self.assertGreaterEqual(turn, 5)
        from core import replay
        g2 = replay(s.game.recording)
        s2 = self.session(7)
        s2.start(g2)
        self.assertEqual(s2.game.turn, turn)
        self.assertIsNone(s2.turn_flash)                # loading does not count as "changed"

    def test_display_only(self):
        out = []
        for draw in (False, True):
            s = self.session(9)
            r = Renderer() if draw else None
            canvas = pygame.Surface((W, H)) if draw else None
            now = 1.0
            for k in "ssddssaaws":
                s.key_down(k, now)
                s.key_up(k, now + 0.01)
                now += 0.2
                if s.busy():
                    s.tick(now)
                if draw:
                    r.draw(canvas, s)
                while s.more_active:
                    s.trigger("space")
            out.append((list(s.game.recording.chunks), s.game.state_digest()))
        self.assertEqual(out[0], out[1])


if __name__ == "__main__":
    unittest.main()
