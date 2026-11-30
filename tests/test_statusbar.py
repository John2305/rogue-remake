"""The status line format (frontend/statusbar.py, render.draw_status)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from core import Game, tables  # noqa: E402
from core import io as core_io  # noqa: E402
from frontend import palette as P  # noqa: E402
from frontend import rules, statusbar  # noqa: E402
from frontend.i18n import set_language, ui  # noqa: E402


class St:
    """A stand-in for view().status (only these fields)."""

    def __init__(self, level=5, gold=312, hp=34, max_hp=52, str_=16, arm=6, exp_level=7, exp=484):
        self.level, self.gold, self.hp, self.max_hp = level, gold, hp, max_hp
        self.str, self.arm, self.exp_level, self.exp = str_, arm, exp_level, exp


def line(segs):
    return "  ".join("".join(t for t, _c, _n in s.runs) for s in segs)


class TableTest(unittest.TestCase):
    def test_e_levels_match_core(self):
        """The fixed table matches core (extern.c e_levels[]) entry by entry; core's table has an extra final 0."""
        self.assertEqual(rules.E_LEVELS, tuple(tables.E_LEVELS[:20]))
        self.assertEqual(tables.E_LEVELS[20], 0)
        self.assertEqual(rules.MAX_LEVEL, 21)


class FormatTest(unittest.TestCase):
    def tearDown(self):
        set_language("zh")

    def test_design_examples(self):
        set_language("zh")
        self.assertEqual(line(statusbar.segments(St(), ui)),
                         "\u7b2c 5 \u5c42  \u91d1\u5e01 312  \u751f\u547d 34/52  \u529b\u91cf 16  \u62a4\u7532 6  \u7b49\u7ea7 7  \u7ecf\u9a8c 484/640")
        set_language("en")
        self.assertEqual(line(statusbar.segments(St(), ui)),
                         "Floor 5  Gold 312  HP 34/52  Str 16  Arm 6  Lv 7  Exp 484/640")

    def test_labels_grey_numbers_white(self):
        set_language("zh")
        for sg in statusbar.segments(St(), ui):
            for t, col, is_num in sg.runs:
                self.assertEqual(col, P.TEXT if is_num else P.TEXT_DIM, (sg.key, t))

    def test_hp_colours(self):
        self.assertIsNone(statusbar.hp_color(26, 52))            # exactly half: as usual
        self.assertEqual(statusbar.hp_color(25, 52), statusbar.HP_LOW)
        self.assertEqual(statusbar.hp_color(13, 52), statusbar.HP_LOW)
        self.assertEqual(statusbar.hp_color(12, 52), statusbar.HP_CRIT)
        set_language("zh")
        hp = [s for s in statusbar.segments(St(hp=12), ui) if s.key == "hp"][0]
        self.assertEqual(hp.bar[1], statusbar.HP_CRIT)
        self.assertAlmostEqual(hp.bar[0], 12 / 52)

    def test_exp_states(self):
        e = statusbar.exp_state(7, 484)
        self.assertEqual((e["state"], e["next"], e["need"], e["to"]), ("normal", 640, 156, 8))
        self.assertAlmostEqual(e["frac"], 484 / 640)
        # A wraith drained a level (fight.c: level - 1, experience = the new level's threshold + 1): experience is
        # already enough to regain it
        e = statusbar.exp_state(6, rules.E_LEVELS[5] + 1)
        self.assertEqual((e["state"], e["next"], e["to"]), ("drained", 320, 7))
        # Drained at level 1: experience goes to 0, shown 0/10 as usual
        e = statusbar.exp_state(1, 0)
        self.assertEqual((e["state"], e["next"]), ("normal", 10))
        # Level 21: no next level
        e = statusbar.exp_state(21, 8000123)
        self.assertEqual((e["state"], e["next"]), ("max", None))

    def test_drained_and_max_display(self):
        set_language("zh")
        segs = statusbar.segments(St(exp_level=6, exp=321), ui)
        ex = segs[-1]
        self.assertTrue(ex.mark)
        self.assertEqual("".join(t for t, _c, _n in ex.runs), "\u7ecf\u9a8c 321/320")
        self.assertEqual([c for _t, c, n in ex.runs if n], [P.ACCENT])
        segs = statusbar.segments(St(exp_level=21, exp=8000123), ui)
        self.assertEqual("".join(t for t, _c, _n in segs[-1].runs), "\u7ecf\u9a8c 8000123\uff08\u6700\u9ad8\u7ea7\uff09")
        self.assertIsNone(segs[-1].bar)

    def test_tips(self):
        set_language("zh")
        tl = [t for t, _s in statusbar.exp_tip(St(), ui)]
        self.assertEqual(tl[0], "\u7b49\u7ea7 7\u3000\u7ecf\u9a8c 484 / 640")
        self.assertIn("\u518d\u5f97 156 \u70b9\u7ecf\u9a8c\u5c31\u5347\u5230\u7b49\u7ea7 8", tl[1])
        self.assertIn("1 \u5230 10", tl[2])
        tl = [t for t, _s in statusbar.exp_tip(St(exp_level=6, exp=321), ui)]
        self.assertIn("\u5e7d\u9b42", tl[1])
        self.assertIn("\u7b49\u7ea7 7", tl[1])
        tl = [t for t, _s in statusbar.exp_tip(St(exp_level=21, exp=8000123), ui)]
        self.assertIn("\u6700\u9ad8", tl[1])
        self.assertIn("\u9632\u62a4\u6212\u6307", statusbar.arm_tip(St(), ui)[1][0])


class RenderTest(unittest.TestCase):
    """Draw a real frame: the positions of the parts are registered for the mouse (strength / armor / level and
    experience), and the popup content comes from statusbar."""

    def test_draw_and_hover(self):
        import shutil
        import tempfile
        import pygame
        from frontend.bindings import Bindings
        from frontend.render import H, Renderer, W
        from frontend.saves import SaveStore
        from frontend.session import Session
        from frontend.settings import Settings
        from frontend.tracker import StatTracker
        pygame.init()
        tmp = tempfile.mkdtemp(prefix="sb_v0_")
        try:
            for lang in ("zh", "en"):
                st = Settings(os.path.join(tmp, "ud" + lang))
                st.keys_chosen = True
                st.language = lang
                s = Session(SaveStore(os.path.join(tmp, "sv" + lang)), seed_fn=lambda: 1,
                            bindings=Bindings({"preset": "modern"}), settings=st)
                set_language(lang)
                game = Game(4)
                g = game._g
                g.pstats.s_lvl, g.pstats.s_exp = 6, 321
                core_io.status(g)
                s._reset_play()
                s.game, s.mode, s.view = game, "play", game.view()
                s.stats = StatTracker.start(s.view)
                s.msgs = s.batch = ()
                r = Renderer()
                c = pygame.Surface((W, H))
                r.draw(c, s)
                self.assertEqual({"str", "arm", "exp"} - set(s.stat_rects), set())
                tip = s.stat_tip("exp")
                self.assertIsNotNone(tip)
                self.assertTrue(any("7" in str(t) for t, _ in tip))
                self.assertIsNotNone(s.stat_tip("arm"))
                # core's screen row 23 still holds the original text (only "how it looks" changed)
                self.assertTrue(s.view.screen[23].startswith("Level: "))
        finally:
            set_language("zh")
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
