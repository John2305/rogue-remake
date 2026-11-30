"""Edge cases matching the original: Ctrl-C in the slow inventory, tabs in help, the hunger estimate, non-ASCII keys,
"search until ..." results, replay_steps, and a few small fixes."""

from __future__ import annotations

import os
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

from core import Game, GameOptions, replay  # noqa: E402


class SlowInventoryCtrlCTest(unittest.TestCase):
    """Ctrl-C + n at a --More-- of the slow inventory = pressing ESC in the original: the list stops.
    Source: io.c endmsg under msg_esc does `while ((ch = readchar()) != ' ') if (ch == ESCAPE) return ESCAPE`;
    readchar() runs quit(0) on Ctrl-C and, if the game goes on, returns 27."""

    def test_ctrl_c_n_stops_slow_list(self):
        g = Game(1, GameOptions(inven="slow"))
        r = g.send("i\x03n")
        # Ctrl-C at the first --More-- (after line a, line b waiting): the original puts really quit? after line b and stops after n
        self.assertEqual(len(r.messages), 2)
        self.assertTrue(r.messages[1].endswith("really quit?"))
        self.assertFalse(any(m.startswith("c)") for m in r.messages))
        self.assertEqual(r.waiting.kind, "command")
        self.assertFalse(g.over)

    def test_same_as_escape_after_quit_prompt(self):
        """The state after Ctrl-C + n is the same as stopping with ESC: later keys are new commands, no longer eaten by
        the --More--."""
        g = Game(1, GameOptions(inven="slow"))
        g.send("i\x03n")
        after = g.send(" ").messages          # space is a new command (an unknown command, as in the original)
        h = Game(1, GameOptions(inven="slow"))
        h.send("i\x1b")
        self.assertEqual(after, h.send(" ").messages)

    def test_ctrl_c_at_second_more(self):
        g = Game(1, GameOptions(inven="slow"))
        r = g.send("i \x03n")
        self.assertEqual(len(r.messages), 3)
        self.assertTrue(r.messages[2].startswith("c)") and r.messages[2].endswith("really quit?"))

    def test_ctrl_c_y_still_quits(self):
        g = Game(1, GameOptions(inven="slow"))
        g.send("i\x03y")
        self.assertTrue(g.over)

    def test_normal_inventory_unchanged(self):
        """Without slow, as before: after Ctrl-C + n it keeps waiting for space (wait_for(' ')) and does not stop."""
        g = Game(1, GameOptions())
        r = g.send("i\x03n")
        self.assertEqual(r.waiting.kind, "more")
        self.assertFalse(g.over)

    def test_replays(self):
        g = Game(1, GameOptions(inven="slow"))
        for k in ("i\x03n", "i \x03n", "i\x03\x03", "s"):
            g.send(k)
        self.assertEqual(replay(g.recording).state_digest(), g.state_digest())


class HelpTabTest(unittest.TestCase):
    """Tabs in the single-key help are shown as curses waddch does: spaces up to the next multiple of 8."""

    def test_single_key_help_row0(self):
        g = Game(1, GameOptions())
        g.send("?h")
        row = g.view().screen[0]
        self.assertTrue(row.startswith("h       left"), repr(row))
        self.assertNotIn("\t", row)

    def test_tab_wraps_at_line_end(self):
        from core.state import Screen
        sc = Screen()
        y, x = sc.addstr_wrap(0, 75, "ab\tc")
        self.assertEqual(sc.row(0)[75:], "ab   ")
        self.assertEqual(sc.row(1)[0], "c")
        self.assertEqual((y, x), (1, 1))
        y, x = sc.addstr_wrap(2, 3, "\tX")
        self.assertEqual(sc.row(2)[:9], "   " + " " * 5 + "X")
        self.assertEqual((y, x), (2, 9))

    def test_replay_unchanged(self):
        g = Game(3, GameOptions())
        for k in ("?h", "?l", "?*", " ", "s"):
            g.send(k)
        self.assertEqual(replay(g.recording).state_digest(), g.state_digest())


class HungerEstimateTest(unittest.TestCase):
    """The hunger estimate."""

    def _known_ring(self, g, which):
        from core.const import LEFT
        gg = g._g
        ring = next(o for o in gg.pack)
        ring.o_type = "="
        ring.o_which = which
        gg.ring_info[which].oi_know = True
        gg.cur_ring[LEFT] = ring
        return gg

    def test_unseen_turns_count_not_remembered(self):
        """Different numbers of lost turns (1 / 3 / 7), everything else equal -> exactly the same display when crossing
        the hungry line (a fixed use of 2 per turn)."""
        from core.daemons import _food_est_turn, food_estimate
        from core.const import R_REGEN
        after, out = set(), set()
        for unseen in (1, 3, 7):
            g = Game(4)
            gg = self._known_ring(g, R_REGEN)          # a known ring of regeneration: a fixed use of 1 + 2 = 3 per turn
            gg.food_lo, gg.food_hi = 381, 421          # after eating: the range is not a single point anyway
            for _ in range(unseen):
                gg.food_unseen = True
                _food_est_turn(gg, None, 3, 3)
            after.add((gg.food_lo, gg.food_hi))        # after losing control: the estimate does not remember how many turns passed
            while gg.food_hi >= 303:
                _food_est_turn(gg, None, 3, 3)
            _food_est_turn(gg, "hungry", 3, 3)
            out.add((gg.food_lo, gg.food_hi, food_estimate(gg)))
        self.assertEqual(len(after), 1, after)
        self.assertEqual(len(out), 1, out)
        self.assertEqual(next(iter(out))[2], (None, "time"))   # only known to be within 297-299: shows "?"

    def test_shown_number_still_truth_after_sleep(self):
        """Without rings (a use of 1 per turn): "?" after sleeping, then exactly 299 when crossing the hungry line, the
        same as the real value."""
        g = Game(2)
        gg = g._g
        gg.no_command = 5                              # asleep for 5 turns, as after a sleeping gas trap
        g.send("s")
        self.assertIsNone(g.view().hunger_left)
        while not g.over and g.view().status.hunger != "Hungry":
            g.send("s" if g.waiting.kind == "command" else "\x1b")
        if g.over:
            self.skipTest("died")
        self.assertEqual(g.view().hunger_left, 299)
        self.assertEqual(g.truth().player.food_left, 299)

    def test_thrown_amulet_still_counts(self):
        """After throwing the amulet (the original does not clear the amulet flag), the number shown still equals the
        real value."""
        from core.state import Item
        from core.const import AMULET
        g = Game(5)
        gg = g._g
        amu = Item(10 ** 6)
        amu.o_type = AMULET
        amu.o_count = 1
        amu.o_packch = "z"
        gg.pack.append(amu)
        gg.amulet = True
        gg.food_lo = gg.food_hi = gg.food_left
        g.send("s")
        gg.pack.remove(amu)                            # thrown: no longer in the pack, the amulet flag stays true as in the original
        for _ in range(20):
            g.send("s")
        v = g.view()
        self.assertEqual(v.hunger_left, g.truth().player.food_left)
        gg.amulet = False                              # dropped with d: the flag is cleared, 1 per turn as usual
        for _ in range(20):
            g.send("s")
        self.assertEqual(g.view().hunger_left, g.truth().player.food_left)


class _FrontBase(unittest.TestCase):
    def setUp(self):
        import shutil
        import tempfile
        from frontend.bindings import Bindings
        from frontend.i18n import set_language
        from frontend.saves import SaveStore
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.store = SaveStore(os.path.join(self.tmp, "saves"))
        set_language("zh")
        self.addCleanup(set_language, "zh")

    def session(self, seed=1, preset="modern", options=None):
        from frontend.bindings import Bindings
        from frontend.session import Session
        s = Session(self.store, seed_fn=lambda: seed, bindings=Bindings({"preset": preset}))
        s.prefs["auto_more"] = True
        s.start(Game(seed, options or GameOptions()))
        return s

    def assert_ascii_recording(self, s):
        """The recording holds only original keys (ASCII), except text typed into a name (Q-76)."""
        for chunk in s.game.recording.chunks:
            self.assertTrue(all(ord(c) < 128 for c in chunk), repr(chunk))


class NonAsciiKeyTest(_FrontBase):
    """Non-ASCII characters such as é and ß reach core only in naming input."""

    def test_command_and_prompts_drop_non_ascii(self):
        for preset in ("original", "modern"):
            s = self.session(3, preset)
            for t in ("é", "ß", "à", "ç", "€"):
                s.trigger(t)                         # while reading a command (Original keys: unbound keys go to core as they are)
            s.trigger("q")                           # quaff: an item question
            if s.game.waiting.kind == "item":
                for t in ("é", "ß"):
                    s.trigger(t)
                self.assertEqual(s.game.waiting.kind, "item")
                s.trigger("esc")
            self.assert_ascii_recording(s)

    def test_quit_answer_drops_non_ascii(self):
        s = self.session(3, "original")
        s.trigger("ctrl+c")
        for t in ("é", "ß"):
            s.trigger(t)
        self.assert_ascii_recording(s)
        self.assertFalse(s.game.over)

    def test_call_name_keeps_unicode(self):
        """Naming (the get_str of the original c command) accepts CJK characters and é, per Q-76."""
        s = self.session(3, "original")
        s.trigger("c")
        if s.game.waiting.kind == "item":
            s.trigger("b")                           # armor (food cannot be named)
        self.assertEqual(s.game.waiting.kind, "line")
        s.trigger("text:é\u6c34")
        s.trigger("ß")
        self.assertIn("é\u6c34ß", s.game.waiting.text)
        s.trigger("enter")
        self.assertIn("é\u6c34ß", "".join(s.game.recording.chunks))

    def test_unicode_off_in_name_drops(self):
        s = self.session(3, "original", GameOptions(unicode_input=False))
        s.trigger("c")
        if s.game.waiting.kind == "item":
            s.trigger("b")                           # armor (food cannot be named)
        s.trigger("é")
        s.trigger("x")
        self.assertEqual(s.game.waiting.text, "x")
        s.trigger("esc")
        self.assert_ascii_recording(s)


class SearchGoalEndTest(_FrontBase):
    """"Search until ..." reports "done" when the goal is reached normally."""

    def _run(self, s):
        t = 0.0
        while s.resting is not None and t < 400:
            t += 1.0
            s.tick(t)
        return s.note_flash

    def test_hunger_goal_says_done(self):
        s = self.session(2)
        s.game._g.food_left = 305                    # a few more turns of searching cross the hungry line
        s.start_rest("hunger")
        flash = self._run(s)
        self.assertEqual(flash[0], "search.end.done", flash)
        self.assertEqual(s.view.status.hunger, "Hungry")

    def test_turns_goal_says_done(self):
        s = self.session(2)
        s.start_rest("turns", 5)
        self.assertEqual(self._run(s), ("search.end.done", {"n": 5}))

    def test_hp_goal_says_done(self):
        s = self.session(2)
        s.game._g.player.t_stats.s_hpt -= 2          # two hit points fewer
        s.press("s")                                 # one turn: the status line refreshes as in the original
        self.assertLess(s.view.status.hp, s.view.status.max_hp)
        s.start_rest("hp")
        flash = self._run(s)
        self.assertEqual(flash[0], "search.end.done", flash)


class ReplayStepsTest(_FrontBase):
    """core's replay_steps gives the same result as replay."""

    def test_replay_steps_matches_replay(self):
        from core import Recording, replay_steps
        for g in (Game(5),):
            for k in ("s", "l", "h", "i", " ", "s"):
                g.send(k)
            rec = Recording.from_json(g.recording.to_json())
            steps = list(replay_steps(rec))
            self.assertEqual(len(steps), len(rec.chunks) + 1)
            self.assertIsNone(steps[0][1])
            self.assertEqual(steps[-1][0].state_digest(), replay(rec).state_digest())
            self.assertEqual(steps[-1][0].state_digest(), g.state_digest())


class SmallFixesTest(_FrontBase):
    """Small fixes."""

    def test_title_settings_previews_music(self):
        from frontend.bindings import Bindings
        from frontend.session import Session
        s = Session(self.store, seed_fn=lambda: 1, bindings=Bindings({"preset": "modern"}))
        self.assertEqual(s.mode, "title")
        self.assertFalse(s.music_state()[0])
        s._title_choose("settings")
        self.assertEqual(getattr(s.ui[-1], "kind", ""), "settings")
        want, vol, level = s.music_state()
        self.assertTrue(want)
        self.assertIsNone(level)

class MoreButtonsTest(_FrontBase):
    """At a manually confirmed --More-- the "menu", "help" and "discoveries" buttons still open instead of counting as
    "continue"."""

    def test_buttons_open_at_more(self):
        for bid, kind in (("menu", "Menu"), ("help", "CodexPanel"), ("discoveries", "DiscPanel")):
            s = self.session(12, "original")
            s.prefs["auto_more"] = False
            s.trigger("T")                           # take off armor: this game then shows a hit message -> --More--
            self.assertTrue(s.more_active)
            n = len(s.game.recording.chunks)
            r = s.bottom().buttons[bid]
            s.click(r[0] + 3, r[1] + 3, "left")
            self.assertTrue(s.more_active, bid)              # the --More-- was not dismissed
            self.assertEqual(len(s.game.recording.chunks), n)
            self.assertEqual(type(s.ui[-1]).__name__, kind)


class SaveNameFailTest(_FrontBase):
    """A save file name that cannot be written does not crash: as in the original save.c, a message, then the file name
    is asked again."""

    def test_bad_file_name_asks_again(self):
        s = self.session(4, "original")
        s.trigger("s")
        before = s.game.state_digest()
        s.trigger("S")
        if s.game.waiting.kind != "line":            # answer n to "save file (...)?" first
            s.trigger("n")
        self.assertEqual(s.game.waiting.kind, "line")
        for c in "bad>name|?":
            s.trigger(c)
        s.trigger("enter")                           # core: the game ends as "saved", the frontend fails to write the file
        self.assertEqual(s.mode, "play")
        self.assertFalse(s.game.over)
        self.assertEqual(s.note_flash[0], "save.failed")
        self.assertIn(s.game.waiting.kind, ("line", "char", "yesno", "command"))
        s.trigger("esc")                             # do not save: back to the game as in the original
        if s.game.waiting.kind != "command":
            s.trigger("esc")
        self.assertEqual(s.game.waiting.kind, "command")
        self.assertEqual(s.game.state_digest(), replay(s.game.recording).state_digest())
        self.assertNotEqual(before, "")


if __name__ == "__main__":
    unittest.main()
