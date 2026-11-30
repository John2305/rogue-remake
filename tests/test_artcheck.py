"""Asset self-check (frontend/artcheck.py).

What these tests guard: the 32-pixel assets in the repository are complete (every registered strip can be read, the
icon count matches, five lighting states, 26 monsters, ten weapon poses for both hero looks), and the self-check
notices when something is missing (an unreadable strip, one icon fewer). The packaged build runs the same check in the
exe as the selftest step ["art_check"].
"""

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame  # noqa: E402

from frontend import anim32  # noqa: E402
from frontend import animdata as AD  # noqa: E402
from frontend import artcheck  # noqa: E402
from frontend.render import Renderer  # noqa: E402


class ArtCheckTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        anim32.load_all()
        cls.r = Renderer()

    def test_repo_art_complete(self):
        res = artcheck.run(self.r)
        self.assertEqual(res["problems"], [])
        self.assertTrue(res["ok"])
        self.assertEqual(res["strips_loaded"], artcheck.EXPECT_STRIPS)
        self.assertEqual(res["icons"], artcheck.EXPECT_ICONS)
        self.assertEqual(res["monsters_with_art"], 26)
        self.assertEqual(res["hero_holds"], 2 * 10)

    def test_every_strip_file_is_registered(self):
        # A strip put into anim32/ but never registered also counts as missing (the game could never draw it)
        d = os.path.join(os.path.dirname(artcheck.__file__), "assets", "anim32")
        files = {os.path.splitext(f)[0] for f in os.listdir(d) if f.endswith(".png")}
        self.assertEqual(files, set(AD.SHEETS))

    def test_missing_strip_is_reported(self):
        AD.SHEETS["Z_walk_nosuchfile"] = (32, 32, 16, 32)
        try:
            res = artcheck.run(Renderer())
        finally:
            del AD.SHEETS["Z_walk_nosuchfile"]
        self.assertFalse(res["ok"])
        self.assertTrue(any("Z_walk_nosuchfile" in p for p in res["problems"]))

    def test_missing_icon_is_reported(self):
        r = Renderer()
        r.a.icons.normal.pop("trap_myst")
        res = artcheck.run(r)
        self.assertFalse(res["ok"])
        self.assertTrue(any("trap_myst" in p for p in res["problems"]))


if __name__ == "__main__":
    unittest.main()
