"""Fire / throw names, hover descriptions, the discoveries list, item notes, naming in Chinese, walking, the IME.

Everything is driven headless on a Session. Checks "the original keys sent to core" (recording chunks) and the
frontend's own state.
"""

import json
import os
import shutil
import tempfile
import unittest
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from core import Game, MsgRecord, Part, Rec  # noqa: E402
from core.debug_start import DEBUG_ONLY_new_game_at_depth  # noqa: E402  (test-only)
from core.game import Recording, replay  # noqa: E402
from frontend import layout as L  # noqa: E402
from frontend.bindings import Bindings  # noqa: E402
from frontend.i18n import set_language, text  # noqa: E402
from frontend.notes import Notes  # noqa: E402
from frontend.saves import SaveStore  # noqa: E402
from frontend.session import Session  # noqa: E402

NAME = "\u7ea2\u8272\u7684\u836f"          # a name typed in Chinese


def center(rect):
    x, y, w, h = rect
    return x + w // 2, y + h // 2


class Base(unittest.TestCase):
    def setUp(self):
        set_language("en")
        self.dir = tempfile.mkdtemp(prefix="rogue_test_fb3b_")
        self.store = SaveStore(os.path.join(self.dir, "saves"))

    def tearDown(self):
        set_language("en")
        shutil.rmtree(self.dir, ignore_errors=True)

    def session(self, seed=5, preset="modern", kit=True):
        b = Bindings({"preset": preset})
        s = Session(self.store, seed_fn=lambda: seed, bindings=b)
        s.start(DEBUG_ONLY_new_game_at_depth(seed, 4, kit=True) if kit else Game(seed))
        return s

    def first(self, s, ch):
        return next(l for l in s.view.inventory if l.type_char == ch and not l.in_use)


class FireLabelTest(Base):
    def test_bow_fire_in_item_menu(self):
        """There is no "throw" button; with a bow in hand, firing is in the right-click menu of the bow / arrows."""
        s = self.session()
        self.assertNotIn("throw", L.BUTTON_BY_ID)
        bow = next((l for l in s.view.inventory if "short bow" in l.name), None)
        self.assertIsNotNone(bow)
        s.run_steps(((None, "w"), ("item", bow.letter)))
        while s.more_active:
            s.press(" ")
        self.assertTrue(s.wielding_bow())
        main, common = s.item_actions(s.inv_line(bow.letter))
        self.assertEqual(main[0][0], "act.fire")


class TipTest(Base):
    def test_tip_explains_only_shown_bonuses(self):
        s = self.session()
        for l in s.view.inventory:
            tip = s.item_tip(l.letter)
            self.assertEqual(text(tip[0]), l.name)
            keys = [x[0] for x in tip[1:]]
            if l.type_char == ")":
                shown = "," in l.name.split(" ")[1] if len(l.name.split(" ")) > 1 else False
                self.assertEqual("tip.weapon" in keys, shown, l.name)
            if l.type_char == "]":
                self.assertEqual("tip.armor" in keys, "[" in l.name, l.name)
            if l.type_char not in ")]":
                self.assertNotIn("tip.weapon", keys)
                self.assertNotIn("tip.armor", keys)
        arm = next(l for l in s.view.inventory if l.type_char == "]")
        tip = s.item_tip(arm.letter)
        a = arm.name_record.args
        self.assertIn(("tip.armor", {"p": "%+d" % a["plus"], "ac": a["ac"]}), tip)

    def test_hover_from_grid(self):
        s = self.session()
        l = s.view.inventory[0]
        s.motion(*center(s.inv_rect(l.letter)))
        self.assertEqual(s.hover, ("inv", l.letter, "grid"))


class NotesTest(Base):
    def test_note_from_item_menu_and_tip(self):
        s = self.session()
        p = self.first(s, "!")
        n0 = len(s.game.recording.chunks)
        s.open_item_menu(p.letter)
        labels = [it.label[0] for it in s.ui[-1].items if isinstance(it.label, tuple)]
        self.assertIn("act.note", labels)
        it = next(it for it in s.ui[-1].items if isinstance(it.label, tuple)
                  and it.label[0] == "act.note")
        s.ui.pop()
        s.menu_action(it.action)
        self.assertEqual(s.ui[-1].kind, "note")
        for t in ("h", "i", "space", "text:" + NAME):
            s.trigger(t)
        self.assertTrue(s.wants_ime())
        s.trigger("enter")
        self.assertFalse(s.ui)
        self.assertFalse(s.wants_ime())
        self.assertEqual(s.notes.for_line(p), "hi " + NAME)
        self.assertEqual(list(s.game.recording.chunks[n0:]), [])         # no keys sent at all
        self.assertIn(("tip.note", {"note": "hi " + NAME}), s.item_tip(p.letter))
        # Weapons, armor and food have a "note" entry too (by kind name)
        w = self.first(s, ")")
        s.open_item_menu(w.letter)
        labels = [it.label[0] for it in s.ui[-1].items if isinstance(it.label, tuple)]
        self.assertIn("act.note", labels)

    def test_empty_enter_deletes(self):
        s = self.session()
        p = self.first(s, "?")
        s.notes.set_for_line(p, "x")
        s.open_note_for_letter(p.letter)
        s.trigger("delete")
        s.trigger("enter")
        self.assertIsNone(s.notes.for_line(p))

    def test_pickup_flash(self):
        s = self.session()
        p = self.first(s, "=")
        s.notes.set_for_line(p, "maybe teleport")
        mr = MsgRecord((Part(Rec("pack.now", {"letter": p.letter, "item": "x", "terse": False}),
                             "x"),), True)
        s._pickup_note(SimpleNamespace(message_records=(mr,)))
        self.assertEqual(s.hint_text(), ("note.flash", {"note": "maybe teleport"}))

    def test_saved_with_game_and_new_game_clears(self):
        s = self.session(kit=False, seed=8)
        food = s.view.inventory[0]
        s.notes.set("!:red", "heal?", "potion")
        s.press("S")
        s.press("y")
        self.assertEqual(s.mode, "end")
        names = self.store.list()
        self.assertEqual(names, ["rogue.save"])                          # the side file is not in the load list
        self.assertTrue(os.path.exists(self.store.path("rogue.save") + ".notes.json"))
        s2 = Session(self.store, seed_fn=lambda: 8, bindings=Bindings({"preset": "modern"}))
        self.assertTrue(s2.load("rogue.save"))
        self.assertEqual(s2.notes.get("!:red"), "heal?")
        self.assertFalse(os.path.exists(self.store.path("rogue.save") + ".notes.json"))
        s2.start(Game(9))
        self.assertFalse(s2.notes)
        _ = food

    def test_bad_sidecar_ignored(self):
        self.assertFalse(Notes.from_json("not json"))
        n = Notes.from_json(json.dumps({"notes": {"!:red": {"text": "a", "kind": "potion"},
                                                  "): x": {"text": "b", "kind": "potion"}}}))
        self.assertEqual(list(n.items), ["!:red"])


class DiscTest(Base):
    def test_modern_key_and_button_toggle_without_keys(self):
        s = self.session()
        s.bindings.set_triggers("discoveries", ["J"])    # Modern keys do not bind Shift+J by default
        n0 = len(s.game.recording.chunks)
        s.trigger("J")
        self.assertEqual(s.ui[-1].kind, "disc")
        s.trigger("J")
        self.assertFalse(s.ui)
        b = L.BUTTON_BY_ID["discoveries"]
        s.click(*center(L.button_rect(b.col, b.row)), "left")
        self.assertEqual(s.ui[-1].kind, "disc")
        s.click(*center(L.button_rect(b.col, b.row)), "left")
        self.assertFalse(s.ui)
        s.trigger("J")
        s.trigger("esc")
        self.assertFalse(s.ui)
        self.assertEqual(list(s.game.recording.chunks[n0:]), [])

    def test_original_D_unchanged(self):
        s = self.session(preset="original")
        n0 = len(s.game.recording.chunks)
        s.trigger("D")
        self.assertEqual(list(s.game.recording.chunks[n0:]), ["D"])
        self.assertEqual(s.game.waiting.kind, "char")                    # the original asks for the type first

    def test_entries_only_known_or_named_or_noted(self):
        s = self.session()
        # Weapon kinds in the pack are listed too (with damage dice); otherwise only known / named / noted kinds as before
        self.assertEqual([e for e in s.disc_entries(0) if e["t"] != ")"], [])
        p = self.first(s, "!")
        s.run_steps(((None, "c"), ("item", p.letter)))
        for ch in "fizzy":
            s.press(ch)
        s.press("\r")
        sc = self.first(s, "?")
        s.notes.set_for_line(sc, "read later")
        rows = [r for r in s.disc_entries(0) if r["t"] != ")"]      # weapons in the pack come last
        self.assertEqual([(r["t"], r["group"]) for r in rows], [("!", 1), ("?", 2)])
        self.assertIn("fizzy", rows[0]["msg"].text)
        self.assertIn(sc.appearance, rows[1]["msg"].text)                 # an unidentified scroll shows only its title
        self.assertEqual(rows[1]["note"], "read later")
        self.assertEqual([r["t"] for r in s.disc_entries(1)], ["!"])
        self.assertEqual([r["t"] for r in s.disc_entries(2)], ["?"])
        self.assertEqual(s.disc_entries(3), [])
        # Clicking an entry = that kind's note box (display names are given in the codex)
        s.toggle_disc()
        s._hit(("disc", "row", 0), "left")
        self.assertEqual(s.ui[-1].kind, "note")
        self.assertIn("fizzy", s.ui[-1].title.text)
        s.trigger("x")
        s.trigger("enter")
        self.assertEqual(s.notes.for_line(p), "x")
        self.assertEqual(s.ui[-1].kind, "disc")


class UnicodeNameTest(Base):
    def test_chinese_call_name_replays(self):
        g = DEBUG_ONLY_new_game_at_depth(5, 4, kit=True)
        p = next(l for l in g.view().inventory if l.type_char == "!")
        g.send("c")
        g.send(p.letter)
        for ch in NAME:
            g.send(ch)
        g.send("\r")
        line = next(l for l in g.view().inventory if l.letter == p.letter)
        self.assertIn(NAME, line.name)
        js = g.recording.to_json()
        g2 = replay(Recording.from_json(js))
        self.assertEqual(g2.state_digest(), g.state_digest())
        # Older recordings without unicode_input: ASCII only as before (replays unchanged)
        d = json.loads(js)
        del d["options"]["unicode_input"]
        g3 = replay(Recording.from_json(json.dumps(d)))
        line3 = next(l for l in g3.view().inventory if l.letter == p.letter)
        self.assertNotIn(NAME, line3.name)

    def test_ime_text_goes_to_call_box(self):
        s = self.session()
        p = self.first(s, "!")
        s.run_steps(((None, "c"), ("item", p.letter)))
        self.assertEqual(s.call_box(), "cmd")
        self.assertTrue(s.wants_ime())
        s.trigger("text:" + NAME)
        s.trigger("enter")
        line = next(l for l in s.view.inventory if l.letter == p.letter)
        self.assertIn(NAME, line.name)
        self.assertFalse(s.wants_ime())


class RestUntilTest(Base):
    """"Rest until ...": one original s per step, stopping when the goal is reached or something happens; a key / click
    stops it at once."""

    def run_rest(self, s, steps=400):
        t = 0.0
        for _ in range(steps):
            t += 0.05
            s.tick(t)
            if s.resting is None:
                break

    def test_menu_from_button_and_key(self):
        # "rest until ..." lives in the "search" button's right-click menu
        s = self.session(kit=False, seed=3)
        b = L.BUTTON_BY_ID["search"]
        r = L.BUTTON_BY_ID["rest"]
        n0 = len(s.game.recording.chunks)
        s.click(*center(L.button_rect(b.col, b.row)), "right")
        self.assertEqual(s.ui[-1].kind, "search")
        s.trigger("esc")
        s.bindings.set_triggers("rest_until", ["N"])         # not bound by default; players can bind it themselves
        s.trigger("N")
        self.assertEqual(s.ui[-1].kind, "search")
        s.trigger("esc")
        s.click(*center(L.button_rect(r.col, r.row)), "right")    # the rest button's right-click menu only has "rest"
        self.assertEqual(s.ui[-1].kind, "rest")
        self.assertEqual(len(s.ui[-1].items), 1)
        s.trigger("esc")
        s.click(*center(L.button_rect(r.col, r.row)), "left")   # a left click is still a single rest
        self.assertEqual(list(s.game.recording.chunks[n0:]), ["."])

    def test_turns_sends_only_s_and_key_stops(self):
        s = self.session(kit=False, seed=3)
        n0 = len(s.game.recording.chunks)
        s.open_search_menu()
        s.trigger("1")                                       # first entry: 10 turns (the search button's right-click menu)
        self.assertEqual(s.ui, [])
        self.run_rest(s)
        got = list(s.game.recording.chunks[n0:])
        self.assertTrue(got and set(got) == {"s"}, got)
        self.assertLessEqual(len(got), 10)
        s.start_rest("turns", 100)
        s.tick(10.0)
        s.key_down("x", 10.01)                               # any key: stops at once and does nothing else
        n1 = len(s.game.recording.chunks)
        s.tick(11.0)
        self.assertIsNone(s.resting)
        self.assertEqual(len(s.game.recording.chunks), n1)
        self.assertEqual(set(s.game.recording.chunks[n0:]), {"s"})

    def test_hp_goal(self):
        g = Game(3)
        s = self.session(kit=False, seed=3)
        s.start(g)
        s.start_rest("hp")
        self.assertIsNone(s.resting)                         # hit points already full: does not start
        self.assertEqual(s.note_flash, ("rest.already", {}))
        s.start_rest("hunger")
        self.run_rest(s, 3000)
        self.assertIsNone(s.resting)
        self.assertIn(s.note_flash[0], ("search.end.done", "search.end.stopped", "search.end.found"))


class _Grid:
    """A small map for walking tests: screen characters only."""

    def __init__(self, rows, hero):
        self.rows = [list(r.ljust(80)) for r in rows]
        self.hero = hero


class WalkTest(unittest.TestCase):
    """Turning and stopping while walking (ControlsMixin._walk_step), driven on a fake screen: screen characters only."""

    def make(self, rows, hero):
        from frontend.bindings import HoldRunner
        from frontend.controls import ControlsMixin

        grid = _Grid(rows, hero)

        class W(ControlsMixin):
            modern = True

            def __init__(self):
                self.hold = HoldRunner()
                self.sent = []
                self.ui = []
                self.look = None
                self.game = SimpleNamespace(recording=SimpleNamespace(chunks=self.sent))
                self.result = SimpleNamespace(messages=(), more_points=())
                self._view()

            def _view(self):
                scr = ["".join(r) for r in grid.rows]
                y, x = grid.hero
                scr[y] = scr[y][:x] + "@" + scr[y][x + 1:]
                self.view = SimpleNamespace(screen=tuple([""] + scr + [""] * (23 - len(scr))),
                                            status=SimpleNamespace(hp=10))

            def at_command(self):
                return True

            def hero_pos(self):
                return (grid.hero[0] + 1, grid.hero[1])

            def screen_char(self, y, x):
                row = self.view.screen[y] if 0 <= y < len(self.view.screen) else ""
                return row[x] if 0 <= x < len(row) else " "

            def _move(self, fid, variant):
                from frontend.bindings import DIR_DELTA, MOVE_KEYS
                k = MOVE_KEYS[fid]
                self.sent.append(k)
                dy, dx = DIR_DELTA[k]
                y, x = grid.hero
                if grid.rows[y + dy][x + dx] in "#+.%":
                    grid.hero = (y + dy, x + dx)
                self._view()

        w = W()
        return w

    def walk(self, w, fid, steps=40):
        w.hold.press(fid, "x", 0.0)
        t = 0.3
        for _ in range(steps):
            f = w.hold.poll(t, True)
            if f:
                w._walk_step(f)
            t += 0.12
        return "".join(w.sent)

    def test_turns_along_corridor_through_door(self):
        # Reaching a door does not stop (only being unable to go on does)
        rows = ["########   ",
                "       #   ",
                "       #   ",
                "       ##+ "]
        w = self.make(rows, (0, 0))
        self.assertEqual(self.walk(w, "right"), "lllllll" + "jjj" + "lll")
        self.assertTrue(w.hold.pending["stopped"])

    def test_stops_at_fork(self):
        rows = ["     #     ",
                "######     ",
                "     #     "]
        w = self.make(rows, (1, 0))
        self.assertEqual(self.walk(w, "right"), "lllll")     # stops at the junction without choosing for the player
        self.assertTrue(w.hold.pending["stopped"])

    def test_dead_end_stops(self):
        rows = ["####   ",
                "       "]
        w = self.make(rows, (0, 0))
        self.assertEqual(self.walk(w, "right"), "lll")
        self.assertTrue(w.hold.pending["stopped"])

    def test_no_step_onto_trap_or_monster(self):
        w = self.make(["###^###"], (0, 0))
        self.assertEqual(self.walk(w, "right"), "ll")
        w = self.make(["###K###"], (0, 0))
        self.assertEqual(self.walk(w, "right"), "ll")

    def test_room_entry_does_not_stop(self):
        rows = ["##+....."]
        w = self.make(rows, (0, 0))
        self.assertEqual(self.walk(w, "right"), "llllllll")  # doors and entering rooms do not stop; stops at the wall


class ImeReaderTest(unittest.TestCase):
    """The IME is enabled only while a text box is open (KeyReader.ime_mode): keys during composition belong to the
    IME, and the committed text is sent as one string."""

    def test_ime_mode(self):
        import pygame
        from frontend.keys import KeyReader
        E = pygame.event.Event
        r = KeyReader()
        r.set_ime(True)
        self.assertEqual(r.feed(E(pygame.KEYDOWN, key=pygame.K_n, mod=0, scancode=17)), [])
        self.assertEqual(r.feed(E(pygame.TEXTEDITING, text="n", start=0, length=1)), [])
        self.assertEqual(r.feed(E(pygame.KEYDOWN, key=pygame.K_RETURN, mod=0, scancode=40)), [])
        self.assertEqual(r.feed(E(pygame.TEXTEDITING, text="", start=0, length=0)), [])
        self.assertEqual(r.feed(E(pygame.TEXTINPUT, text=NAME)), [("down", "text:" + NAME, None)])
        # The IME's English mode / typing directly: an ordinary single key as usual
        self.assertEqual(r.feed(E(pygame.KEYDOWN, key=pygame.K_a, mod=0, scancode=4)), [])
        self.assertEqual(r.feed(E(pygame.TEXTINPUT, text="a")), [("down", "a", 4)])
        self.assertEqual(r.feed(E(pygame.KEYDOWN, key=pygame.K_RETURN, mod=0, scancode=40)),
                         [("down", "enter", 40)])
        r.set_ime(False)
        # After disabling it again: if the IME still composes, keys fall back to key codes, and a committed string is dropped
        self.assertEqual(r.feed(E(pygame.KEYDOWN, key=pygame.K_s, mod=0, scancode=22)), [])
        self.assertEqual(r.feed(E(pygame.TEXTEDITING, text="s", start=0, length=1)),
                         [("down", "s", 22)])
        self.assertEqual(r.feed(E(pygame.TEXTINPUT, text=NAME)), [])


if __name__ == "__main__":
    unittest.main()
