"""The packaged build: file locations, the error log, the version number, test-only features switched off."""

from __future__ import annotations

import os
import sys
import unittest
from unittest import mock

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")


class PathsTest(unittest.TestCase):
    def test_dev_paths_unchanged(self):
        from frontend import paths
        self.assertFalse(paths.frozen())
        self.assertEqual(paths.saves_dir(), os.path.join(paths.ROOT, "saves"))
        self.assertEqual(paths.user_dir(), os.path.join(paths.ROOT, "userdata"))

    def test_frozen_paths_in_appdata(self):
        from frontend import paths
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.dict(os.environ, {"APPDATA": r"C:\Users\someone\AppData\Roaming"}):
            self.assertTrue(paths.frozen())
            self.assertEqual(paths.user_dir(), os.path.join(r"C:\Users\someone\AppData\Roaming", "ROGUE"))
            self.assertEqual(paths.saves_dir(), os.path.join(paths.user_dir(), "saves"))
            self.assertEqual(paths.error_log(), os.path.join(paths.user_dir(), "error.log"))
            self.assertFalse(paths.user_dir().startswith(paths.ROOT))



class CrashAndVersionTest(unittest.TestCase):
    def test_crash_is_logged_not_raised(self):
        import tempfile
        from frontend import app
        d = tempfile.mkdtemp(prefix="rogue_crash_")
        log = os.path.join(d, "error.log")
        try:
            with mock.patch("frontend.paths.error_log", return_value=log), \
                    mock.patch.object(app, "_main", side_effect=RuntimeError("boom")):
                self.assertEqual(app.main([]), 1)
            with open(log, encoding="utf-8") as f:
                text = f.read()
            self.assertIn("RuntimeError: boom", text)
            self.assertIn("v0.", text)
        finally:
            import shutil
            shutil.rmtree(d, ignore_errors=True)

    def test_version_text(self):
        from frontend.version import VERSION, version_text
        self.assertTrue(version_text().startswith("v" + VERSION))
        self.assertIn("(dev)", version_text())          # running from source: no build date



class TestOnlyOffTest(unittest.TestCase):
    def test_frozen_refuses_debug_saves(self):
        import shutil
        import tempfile
        from core.debug_start import DEBUG_ONLY_new_game_at_depth
        from frontend.saves import SaveStore
        from frontend.session import Session
        d = tempfile.mkdtemp(prefix="rogue_pack_")
        try:
            store = SaveStore(d)
            store.write("dbg", DEBUG_ONLY_new_game_at_depth(3, 5).recording.to_json())
            s = Session(store)
            with mock.patch("frontend.session.frozen", return_value=True):
                self.assertFalse(s.load("dbg"))
            self.assertEqual(s.mode, "title")
            self.assertTrue(store.exists("dbg"))          # a save that cannot be loaded is not deleted
            s2 = Session(store)
            self.assertTrue(s2.load("dbg"))                # running from source can still load it
        finally:
            shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()


class GlossaryTest(unittest.TestCase):
    """The packaged build must find the glossary (otherwise item names would be English)."""

    def test_dev_reads_repo_glossary(self):
        from frontend import paths
        from frontend.i18n import zh
        self.assertEqual(zh.GLOSSARY_PATH, os.path.join(paths.ROOT, "docs", "i18n-glossary.md"))
        self.assertNotEqual(zh.W("armor", "ring mail"), "ring mail")
        self.assertNotEqual(zh.W("stone", "tiger eye"), "tiger eye")

    def test_frozen_path_under_meipass(self):
        from frontend import paths
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(sys, "_MEIPASS", r"C:\game\_internal", create=True):
            self.assertEqual(paths.repo_file("docs", "i18n-glossary.md"),
                             os.path.join(r"C:\game\_internal", "docs", "i18n-glossary.md"))

    def test_missing_glossary_raises_in_dev(self):
        from frontend.i18n import zh
        with self.assertRaises(zh.GlossaryError):
            zh.load_glossary(os.path.join(os.path.dirname(__file__), "no_such_glossary.md"))
        with mock.patch.object(zh, "load_glossary", side_effect=zh.GlossaryError("x")):
            with self.assertRaises(zh.GlossaryError):
                zh._initial_glossary()

    def test_missing_glossary_logged_when_frozen(self):
        from frontend.i18n import zh
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(zh, "load_glossary", side_effect=zh.GlossaryError("x")), \
                mock.patch("frontend.app.write_crash_log") as log:
            self.assertEqual(zh._initial_glossary(), {})
            self.assertEqual(log.call_count, 1)

    def test_incomplete_glossary_raises(self):
        import tempfile
        from frontend.i18n import zh
        fd, p = tempfile.mkstemp(suffix=".md")
        os.close(fd)
        try:
            with open(p, "w", encoding="utf-8") as f:
                f.write("## 1. \u602a\u7269\uff08monster\uff09\n\n| \u82f1\u6587 | \u4e2d\u6587 |\n|---|---|\n| `bat` | \u8759\u8760 |\n")
            with self.assertRaises(zh.GlossaryError):
                zh.load_glossary(p)
        finally:
            os.remove(p)
