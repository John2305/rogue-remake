"""Two bugs that could leave normal play stuck.

A. An item question with no suitable item: the frontend sends the original '*' for the player, and core says "you
   don't have anything appropriate" and ends the question as the original does (the only way out of wizard.c
   whatis(insist=TRUE)).
B. "Give up this game" works at any time: after confirming, the frontend closes its own popups first, then sends the
   original Ctrl-C + 'y'; Ctrl+C on the keyboard goes straight to core at any time (Original keys).
"""

from __future__ import annotations

import os
import shutil
import tempfile
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from core import Game, replay  # noqa: E402
from core.const import POTION, SCROLL, S_ID_POTION  # noqa: E402
from core.debug_start import DEBUG_ONLY_new_game_at_depth  # noqa: E402
from frontend.bindings import Bindings  # noqa: E402
from frontend.controls import Menu  # noqa: E402
from frontend.i18n import set_language  # noqa: E402
from frontend.saves import SaveStore  # noqa: E402
from frontend.session import Session  # noqa: E402


def kit_game_with_id_potion():
    """Find a game with a full kit from the debug start: the pack has a scroll of identify potion. Returns (game,
    scroll letter, [potion letters])."""
    for seed in range(1, 400):
        g = DEBUG_ONLY_new_game_at_depth(seed, 1, kit=True)
        scroll = [o.o_packch for o in g._g.pack if o.o_type == SCROLL and o.o_which == S_ID_POTION]
        if scroll:
            pots = [o.o_packch for o in g._g.pack if o.o_type == POTION]
            return g, scroll[0], pots
    raise AssertionError("no seed with a scroll of identify potion")


def msg_ids(s):
    out = []
    for mr in s.result.message_records if s.result is not None else ():
        for p in mr.parts:
            if p.rec is not None:
                out.append(p.rec.id)
    return out


class Base(unittest.TestCase):
    def setUp(self):
        set_language("en")
        self.dir = tempfile.mkdtemp(prefix="rogue_test_stuck_")
        self.store = SaveStore(os.path.join(self.dir, "saves"))

    def tearDown(self):
        set_language("en")
        shutil.rmtree(self.dir, ignore_errors=True)

    def session(self, seed=3, preset="modern", game=None, auto_more=True):
        s = Session(self.store, seed_fn=lambda: seed, bindings=Bindings({"preset": preset}))
        s.prefs["auto_more"] = auto_more
        if game is not None:
            s.start(game)
        else:
            s.press("\r")
        self.assertEqual(s.mode, "play")
        return s

    def assert_replays(self, g):
        self.assertEqual(replay(g.recording).state_digest(), g.state_digest())

    def throw_away_potions(self, s, pots):
        """Throw the potions away one by one (t -> direction -> potion letter; original keys, replayable)."""
        for p in pots:
            s.press("t")
            s.press("h")
            self.assertEqual(s.game.waiting.kind, "item")
            s.press(p)
            self.assertEqual(s.game.waiting.kind, "command")
        self.assertFalse(any(l.type_char == "!" for l in s.view.inventory))


class NoFitItemTest(Base):
    def test_identify_scroll_without_potions_ends(self):
        """Reading a scroll of identify potion with no potion in the pack -> the frontend sends * automatically, the
        question ends as in the original, back to reading a command."""
        g, scroll, pots = kit_game_with_id_potion()
        s = self.session(game=g)
        self.throw_away_potions(s, pots)
        s.press("r")
        s.press(scroll)
        self.assertEqual(s.game.waiting.kind, "command")
        self.assertEqual(s.game.recording.chunks[-1], "*")
        self.assertIn("inv.noappropriate", msg_ids(s))
        self.assertIsNone(s.item_choices())
        self.assert_replays(s.game)

    def test_identify_scroll_with_potion_still_asks(self):
        """With a suitable item the popup opens as usual; Esc sends Esc (whatis says one must be identified and asks
        again, as in the original)."""
        g, scroll, pots = kit_game_with_id_potion()
        s = self.session(game=g)
        s.press("r")
        s.press(scroll)
        self.assertEqual(s.game.waiting.kind, "item")
        self.assertTrue(s.item_choices())
        n0 = len(s.game.recording.chunks)
        s.trigger("esc")
        self.assertEqual(list(s.game.recording.chunks[n0:]), ["\x1b"])
        self.assertEqual(s.game.waiting.kind, "item")      # as in the original: something must be identified
        self.assertIn("ident.must", msg_ids(s))
        s.press(pots[0])
        self.assertEqual(s.game.waiting.kind, "command")
        self.assert_replays(s.game)

    def test_other_item_prompts_do_not_stick(self):
        """No potions, scrolls or rings in the starting pack: the quaff / read / put-on questions end automatically;
        "wield" still asks since there are weapons to choose."""
        for preset, keys in (("modern", ("p", "r")), ("original", ("q", "r", "P"))):
            s = self.session(5, preset)
            for k in keys:
                n0 = len(s.game.recording.chunks)
                s.trigger(k)
                self.assertEqual(s.game.waiting.kind, "command", (preset, k))
                self.assertEqual(list(s.game.recording.chunks[n0:])[-1], "*", (preset, k))
                self.assertIn("inv.noappropriate", msg_ids(s))
            s.trigger("h" if preset == "modern" else "w")
            self.assertEqual(s.game.waiting.kind, "item")
            self.assertTrue(s.item_choices())
            self.assert_replays(s.game)

    def test_count_prefix_repeats(self):
        """A count prefix (9q): the original asks again each time, and the frontend sends * each time until the count is
        used up and a command is read again."""
        s = self.session(5, "original")
        n0 = len(s.game.recording.chunks)
        s.trigger("9")
        s.trigger("q")
        self.assertEqual(s.game.waiting.kind, "command")
        got = list(s.game.recording.chunks[n0:])
        self.assertEqual(got, ["9", "q"] + ["*"] * 9)
        self.assert_replays(s.game)

    def test_menu_wield_anything_not_preempted(self):
        """Key series in which the frontend chooses an item for the player (the right-click menu "wield" on a potion: w
        -> potion letter) are not pre-empted by the automatic *: with no weapon in the pack w's question has no suitable
        item, but the menu's next step chooses this one, and the original lets you wield anything."""
        g, scroll, pots = kit_game_with_id_potion()
        s = self.session(game=g)
        weapons = [l.letter for l in s.view.inventory if l.type_char == ")" and not l.in_use]
        for w in weapons:                   # throw away the weapons not in hand, then drop the one in hand (w chooses a potion)
            s.press("t")
            s.press("h")
            s.press(w)
        l = s.inv_line(pots[0])
        main, common = s.item_actions(l)
        act = next(a for k, a, f in common if k == "act.wield")
        s.menu_action(act)
        self.assertEqual(s.game.waiting.kind, "command")
        self.assertNotEqual(s.game.recording.chunks[-1], "*")
        self.assertEqual(next(x for x in s.view.inventory if x.letter == pots[0]).in_use, "weapon")
        self.assert_replays(s.game)

    def test_manual_more_then_auto_star(self):
        """With manual --More-- confirmation: * is sent only after the --More-- is dismissed."""
        g, scroll, pots = kit_game_with_id_potion()
        s = self.session(game=g, auto_more=False)
        self.throw_away_potions(s, pots)
        while s.more_active:
            s.press(" ")
        s.press("r")
        s.press(scroll)
        while s.more_active:
            s.press(" ")
        self.assertEqual(s.game.waiting.kind, "command")
        while s.more_active:
            s.press(" ")
        self.assert_replays(s.game)

    def test_stuck_save_loads_and_continues(self):
        """A save stuck on this question (autosaved on window close in the middle of it): after loading, * is still sent
        automatically and play goes on normally."""
        g, scroll, pots = kit_game_with_id_potion()
        for p in pots:                          # drive core directly (not through the frontend, as an older save would be)
            g.send("t")
            g.send("h")
            g.send(p)
        g.send("r")
        g.send(scroll)
        self.assertEqual(g.waiting.kind, "item")
        g.send("\x1b")                          # Esc only says one must be identified and asks again
        self.assertEqual(g.waiting.kind, "item")
        name, rec = g.auto_save()
        self.store.write(name, rec)
        s = Session(self.store, seed_fn=lambda: 1, bindings=Bindings({"preset": "modern"}))
        self.assertTrue(s.load(name))
        self.assertEqual(s.game.waiting.kind, "command")
        self.assertEqual(s.game.recording.chunks[-1], "*")
        s.press("s")
        self.assertEqual(s.game.waiting.kind, "command")
        self.assert_replays(s.game)


class QuitAnytimeTest(Base):
    def quit_via_menu(self, s):
        s.open_menu()
        top = s.ui[-1]
        item = next(it for it in top.items if it.action == ("quit_confirm",))
        s.ui.pop()
        s.menu_action(item.action)
        conf = s.ui[-1]
        self.assertIsInstance(conf, Menu)
        n0 = len(s.game.recording.chunks)
        yes = next(it for it in conf.items if it.action == ("quit_now",))
        s.ui.pop()
        s.menu_action(yes.action)
        return n0

    def check_quit(self, s, n0, before=None):
        g = s.game
        self.assertTrue(g.over)
        self.assertEqual(g.result["reason"], "quit")
        keys = "".join(g.recording.chunks[n0:])
        self.assertTrue(keys.endswith("\x03y"), repr(keys))
        self.assertEqual(s.ui, [])
        self.assert_replays(g)
        self.assertEqual(s.mode, "end")

    def test_quit_in_item_prompt(self):
        s = self.session(7)
        s.trigger("h")                                   # wield -> choose an item
        self.assertEqual(s.game.waiting.kind, "item")
        n0 = self.quit_via_menu(s)
        self.assertEqual(list(s.game.recording.chunks[n0:]), ["\x03y"])
        self.check_quit(s, n0)

    def test_quit_in_direction_prompt(self):
        s = self.session(7)
        s.trigger("t")                                   # throw -> choose a direction
        self.assertEqual(s.game.waiting.kind, "direction")
        n0 = self.quit_via_menu(s)
        self.check_quit(s, n0)

    def test_quit_in_call_input(self):
        s = self.session(7, "original")
        mace = next(l.letter for l in s.view.inventory if l.in_use == "weapon")
        s.press("c")
        s.press(mace)
        self.assertEqual(s.game.waiting.kind, "line")
        s.press("a")                                     # one character already typed
        n0 = self.quit_via_menu(s)
        self.check_quit(s, n0)

    def test_quit_at_more(self):
        """With manual --More-- confirmation: as in the original, Ctrl-C at this --More-- answered y (resending the
        original keys + Ctrl-C + y)."""
        g, scroll, pots = kit_game_with_id_potion()
        s = self.session(game=g, auto_more=False)
        s.press("r")
        s.press(scroll)                                 # "this is a scroll of identify" --More-- choose an item
        self.assertTrue(s.more_active)
        n0 = len(s.game.recording.chunks) - 1
        self.quit_via_menu(s)
        self.assertEqual(s.game.recording.chunks[n0], scroll + "\x03y")
        while s.mode == "play" and s.more_active:
            s.press(" ")
        self.check_quit(s, n0)

    def test_quit_with_panels_open(self):
        """A popup (discoveries, message log, note box) open during an item question: giving up still works, the popup
        is closed first."""
        s = self.session(9)
        s.trigger("h")
        s.toggle_disc()
        s.open_msglog()
        n0 = self.quit_via_menu(s)
        self.check_quit(s, n0)

    def test_quit_while_really_quit_asked(self):
        s = self.session(9, "original")      # only Ctrl+C with Original keys goes to core
        s.trigger("ctrl+c")
        self.assertEqual(s.game.waiting.kind, "yesno")
        n0 = self.quit_via_menu(s)
        self.check_quit(s, n0)

    def test_ctrl_c_always_goes_to_core(self):
        """Ctrl+C on the keyboard (Original keys, cannot be rebound): while reading a command, choosing an item, choosing
        a direction or typing a line it goes to core, which asks really quit?; answering n continues the game. With
        Modern keys Ctrl+C is an ordinary key (tests/test_controls_rules_music.py)."""
        for preset in ("original",):
            for setup in ("", "item", "direction"):
                s = self.session(11, preset)
                if setup == "item":
                    s.trigger("h" if preset == "modern" else "w")
                elif setup == "direction":
                    s.trigger("t")
                s.open_msglog()
                n0 = len(s.game.recording.chunks)
                s.key_down("ctrl+c", 0.0)
                self.assertEqual(list(s.game.recording.chunks[n0:]), ["\x03"], (preset, setup))
                self.assertEqual(s.game.waiting.kind, "yesno")
                self.assertEqual(s.ui, [])
                s.trigger("n")
                self.assertFalse(s.game.over)
                self.assert_replays(s.game)

    def test_ctrl_c_not_bindable(self):
        b = Bindings({"preset": "original"})          # only with Original keys is Ctrl+C fixed
        self.assertEqual(b.modifier("careful"), "ctrl")
        self.assertIsNone(b.command("ctrl+c"))
        self.assertEqual(b.command("ctrl+n"), ("downright", "careful"))
        self.assertEqual(b.command("ctrl+pagedown"), ("downright", "careful"))

    def test_frontend_features_during_prompts(self):
        """During a question: frontend functions that send no keys can be opened at any time (key reference, message
        log, language, settings, discoveries, menu); save and quit has to send the original S, which the original only
        accepts while reading a command (during a question only a hint is shown, no keys sent)."""
        s = self.session(13)
        s.trigger("h")
        self.assertEqual(s.game.waiting.kind, "item")
        n0 = len(s.game.recording.chunks)
        for t, kind in (("f1", None), ("f3", "msglog"), ("f10", "game")):
            s.trigger(t)
            self.assertTrue(s.ui, t)
            if kind:
                self.assertEqual(s.ui[-1].kind, kind)
            s.ui = []
        s.trigger("f2")
        set_language("en")
        s.open_settings()
        self.assertEqual(s.ui[-1].kind, "settings")
        s.ui = []
        s.toggle_disc()
        self.assertTrue(s.ui)
        s.ui = []
        s.open_menu()
        save = next(it for it in s.ui[-1].items if it.action == ("save",))
        s.ui.pop()
        s.menu_action(save.action)
        self.assertEqual(s.hint[0], "hint.save_busy")
        self.assertEqual(len(s.game.recording.chunks), n0)
        self.assertEqual(s.game.waiting.kind, "item")


if __name__ == "__main__":
    unittest.main()
