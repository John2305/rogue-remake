"""Naming prompts.

What these tests guard:
- After quaffing / reading something not identified or named yet, when the original asks "what do you want to call
  it", the frontend presses Esc for the player: the recording only gains one original Esc (the same as the player
  skipping it with Esc), the message area keeps this action's messages, and the state equals pressing the same keys
  in core directly;
- the prompt appearing when a (repeat last command) repeats "quaff" is the automatic one too and is dismissed;
- with Original keys c still opens the name box and it is not dismissed (when a repeats c the original says "you ran
  out", which is not taken for the automatic prompt either);
- a save stopped right at the automatic prompt: dismissed after loading as well; older saves (no "cmd" in the side
  file) are worked out from the recording;
- Modern keys: no "call" in the pack's right-click menu, no call in the key list, and keys bound to it in older
  settings have no effect; Original keys still have it.
"""

import os
import shutil
import sys
import tempfile
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))

from core import Game  # noqa: E402
from core.const import POTION, P_SEEINVIS  # noqa: E402
from frontend.bindings import Bindings  # noqa: E402
from frontend.i18n import set_language  # noqa: E402
from frontend.lastcmd import CmdMirror, rebuild  # noqa: E402
from frontend.saves import SaveStore  # noqa: E402
from frontend.session import Session  # noqa: E402
from test_items import give  # noqa: E402

ESC = "\x1b"


class CallAutoTest(unittest.TestCase):
    def setUp(self):
        set_language("en")
        self.dir = tempfile.mkdtemp(prefix="rogue_test_call_")
        self.store = SaveStore(os.path.join(self.dir, "saves"))

    def tearDown(self):
        set_language("en")
        shutil.rmtree(self.dir, ignore_errors=True)

    def session(self, preset="modern", seed=5):
        s = Session(self.store, seed_fn=lambda: seed, bindings=Bindings({"preset": preset}))
        s.prefs["hints"] = False
        s.press("\r")
        self.assertEqual(s.mode, "play")
        return s

    def give_unknown(self, s, count=1):
        g = s.game._g
        g.pot_info[P_SEEINVIS].oi_know = False
        return give(g, POTION, P_SEEINVIS, count=count)

    def test_quaff_unknown_auto_esc(self):
        s = self.session("original")
        o = self.give_unknown(s)
        n0 = len(s.game.recording.chunks)
        s.press("q")
        s.press(o.o_packch)
        self.assertEqual(s.game.waiting.kind, "command")         # the name box was dismissed for the player
        self.assertIsNone(s.call_box())
        self.assertEqual(list(s.game.recording.chunks[n0:]), ["q", o.o_packch, ESC])
        self.assertTrue(s.batch_fresh and s.batch)                # this action's messages are still in the message area
        self.assertIsNone(s.game._g.pot_info[P_SEEINVIS].oi_guess)
        # the state equals pressing the same keys in core directly
        game = Game(5)
        for ch in s.game.recording.chunks[:n0]:
            game.send(ch)
        game._g.pot_info[P_SEEINVIS].oi_know = False
        give(game._g, POTION, P_SEEINVIS)
        for ch in s.game.recording.chunks[n0:]:
            game.send(ch)
        self.assertEqual(game.state_digest(), s.game.state_digest())

    def test_again_repeating_quaff_is_auto(self):
        s = self.session("original")
        o = self.give_unknown(s, count=2)
        s.press("q")
        s.press(o.o_packch)
        n0 = len(s.game.recording.chunks)
        s.press("a")                                               # repeat "quaff": the second of the same stack
        self.assertEqual(s.game.waiting.kind, "command")
        self.assertEqual(list(s.game.recording.chunks[n0:]), ["a", ESC])

    def test_own_call_stays_open_and_again_repeats_it(self):
        s = self.session("original")
        o = self.give_unknown(s, count=3)
        s.press("q")
        s.press(o.o_packch)                                        # automatic: dismissed
        s.press("c")
        s.press(o.o_packch)
        self.assertEqual(s.call_box(), "cmd")                      # the player's own: stays open
        self.assertEqual(s.game.waiting.kind, "line")
        for ch in "fizz\r":
            s.press(ch)
        self.assertEqual(s.game._g.pot_info[P_SEEINVIS].oi_guess, "fizz")
        n0 = len(s.game.recording.chunks)
        s.press("a")                     # a repeating c: the original's last_pick is empty, it says "you ran out", asks no name, and no Esc is pressed
        self.assertEqual(s.game.waiting.kind, "command")
        self.assertEqual(list(s.game.recording.chunks[n0:]), ["a"])
        # "quaff" with a count prefix does not update the last command (command.c): a later a still repeats "quaff"
        m = CmdMirror()
        for kind, keys in (("command", "c"), ("item", "a"), ("line", "x\r"), ("command", "3"), ("count", "s")):
            m.sent(kind, keys)
        self.assertEqual((m.last, m.letter), ("c", "s"))
        m.sent("command", "a")
        self.assertTrue(m.own_call())

    def test_load_at_auto_prompt_and_old_save(self):
        # Use core directly to reach the automatic name prompt and store it as an "old save" (no side file)
        game = Game(5)
        game._g.pot_info[P_SEEINVIS].oi_know = False
        o = give(game._g, POTION, P_SEEINVIS)
        # give changes the game state directly, so the recording cannot replay it: only check the inference and the
        # handling after loading within this game
        game.send("q")
        game.send(o.o_packch)
        self.assertEqual(game.waiting.kind, "line")
        s = self.session("original")
        s.start(game)
        s.cmds = CmdMirror()                                        # no "cmd" in the side file when loading
        s.cmds.sent("command", "q")
        s.cmds.sent("item", o.o_packch)
        s._auto_answer()
        self.assertEqual(s.game.waiting.kind, "command")
        # Inference: replay the recording chunk by chunk
        g2 = Game(9)
        for ch in ("c", "\x1b", "q"):
            g2.send(ch)
        m = rebuild(g2.recording.to_json())
        self.assertEqual(m.last, "q")

    def test_save_keeps_cmd_mirror(self):
        s = self.session("original")
        s.press("c")
        s.trigger("esc")
        s._store_write("t1", s.game.recording.to_json())
        notes = self.store.read_notes("t1")
        self.assertIn('"cmd"', notes)
        self.assertIn('"last": "c"', notes)

    def test_modern_has_no_call(self):
        s = self.session("modern")
        letter = s.view.inventory[0].letter
        _main, common = s.item_actions(s.inv_line(letter))
        self.assertNotIn("act.call", [k for k, _a, _f in common])
        b = Bindings({"preset": "modern"})
        self.assertFalse(b.available("call"))
        b.set_triggers("call", ["f9"])                              # bound in an older settings file: no effect
        b.rebuild()
        self.assertIsNone(b.command("f9"))
        from frontend.settings_ui import SettingsScreen
        ui = SettingsScreen(s, in_game=True)
        ui.tab = 1
        self.assertNotIn(("fn", "call"), ui.rows())
        so = self.session("original")
        _main, common = so.item_actions(so.inv_line(letter))
        self.assertIn("act.call", [k for k, _a, _f in common])
        self.assertTrue(Bindings({"preset": "original"}).available("call"))


if __name__ == "__main__":
    unittest.main()
