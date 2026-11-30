"""The Chinese language pack: reading the glossary, font coverage, switching language, Chinese spacing rules."""

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from core import Game  # noqa: E402
from frontend.i18n import set_language, text  # noqa: E402
from frontend.i18n import zh  # noqa: E402


def _covered_chars():
    """The characters the font has."""
    import pygame.freetype
    from frontend.assets import CJK_FONT_FILE
    pygame.freetype.init()
    f = pygame.freetype.Font(CJK_FONT_FILE, 12)
    return lambda c: f.get_metrics(c)[0] is not None


class ZhPackTest(unittest.TestCase):
    def test_glossary_loaded(self):
        g = zh.GLOSS
        self.assertEqual(len(g["monster"]), 26)
        self.assertEqual(g["monster"]["jabberwock"], "\u70b8\u8116\u9f99")
        for cat in ("potion", "scroll", "ring", "stick", "weapon", "armor", "color", "stone",
                    "wood", "metal", "trap", "help", "option"):
            self.assertIn(cat, g)
        self.assertEqual(len(g["color"]), 27)
        self.assertEqual(len(g["stone"]), 26)

    def test_every_char_in_font(self):
        """Every character the language pack and the glossary can show is in the font."""
        import ast
        ok = _covered_chars()
        with open(zh.__file__, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
        docs = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and node.body:
                first = node.body[0]
                if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                    docs.add(id(first.value))
            if isinstance(node, ast.Assign) and any(
                    isinstance(t, ast.Name) and t.id.startswith("_CJK") for t in node.targets):
                docs.add(id(node.value))           # endpoints of character ranges in regular expressions, never shown
        src = "".join(n.value for n in ast.walk(tree)
                      if isinstance(n, ast.Constant) and isinstance(n.value, str)
                      and id(n) not in docs)
        src += "".join(v for cat in zh.GLOSS.values() for v in cat.values())
        from frontend.i18n import ui_zh                 # interface text (buttons, menus, settings, ...)
        src += "".join(ui_zh.UI3.values()) + "".join(ui_zh.MESSAGES3.values())
        # The codex text is checked by tests/test_codex.py
        missing = sorted(set(c for c in src if ord(c) > 0x2000 and not ok(c)))
        self.assertEqual(missing, [], "missing from the font: " + "".join(missing))

    def test_english_ui_is_ascii(self):
        """The English interface uses the ASCII pixel font, so English interface text may only use ASCII."""
        from frontend.i18n import en
        bad = {k: v for k, v in en.UI.items() if any(ord(c) > 126 for c in v)}
        self.assertEqual(bad, {})

    def test_text_switches_with_language(self):
        g = Game(5)
        line = g.view().inventory[0]
        from frontend.i18n import Msg
        m = Msg(line.name, line.name_record)
        try:
            set_language("zh")
            self.assertEqual(text(m), "\u4e00\u4efd\u53e3\u7cae")
            set_language("en")
            self.assertEqual(text(m), "Some food")
        finally:
            set_language("en")

    def test_spacing(self):
        self.assertEqual(zh.spacing("\u4f60\u8d70\u5230\u4e86 \u94cd\u9b54\u6756 \u4e0a"), "\u4f60\u8d70\u5230\u4e86\u94cd\u9b54\u6756\u4e0a")
        self.assertEqual(zh.spacing("\u4f60\u627e\u5230\u4e86275\u679a\u91d1\u5e01"), "\u4f60\u627e\u5230\u4e86 275 \u679a\u91d1\u5e01")
        self.assertEqual(zh.spacing("\u7b2c 1 \u5c42  \u91d1\u5e01 0"), "\u7b2c 1 \u5c42  \u91d1\u5e01 0")


if __name__ == "__main__":
    unittest.main()
