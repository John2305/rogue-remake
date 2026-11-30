"""Key bindings, on-screen buttons, holding to walk, mouse, the automatic item popup, the small name box, the settings
screen.

Everything is driven headless on a Session (no pygame window); what is checked is "the original keys sent to core"
(the chunks of the recording).
"""

import os
import shutil
import sys
import tempfile
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from core import Game  # noqa: E402
from core.debug_start import DEBUG_ONLY_new_game_at_depth  # noqa: E402  (test-only)
from frontend import layout as L  # noqa: E402
from frontend.bindings import BY_ID, FUNCTIONS, Bindings  # noqa: E402
from frontend.i18n import set_language  # noqa: E402
from frontend.saves import SaveStore  # noqa: E402
from frontend.session import Session  # noqa: E402

# The Modern keys (symbol keys only as aliases, call has no default key, ) ] = @ are not in the Modern preset).
# function -> (original keys, Modern triggers)
MODERN = {
    "up": ("k", ["w", "up", "kp8"]), "down": ("j", ["s", "down", "kp2"]),
    "left": ("h", ["a", "left", "kp4"]), "right": ("l", ["d", "right", "kp6"]),
    "upleft": ("y", ["q", "home", "kp7"]), "upright": ("u", ["e", "pageup", "kp9"]),
    "downleft": ("b", ["z", "end", "kp1"]), "downright": ("n", ["c", "pagedown", "kp3"]),
    # no default keys with Shift+letter
    "rest": (".", ["v", ".", "kp5"]), "rest20": ("20.", []), "search": ("s", ["x"]),
    "search10": ("10s", []), "pickup": (",", ["g", ","]), "down_stairs": (">", ["l"]),
    "up_stairs": ("<", []), "move_nopick": ("m", ["m"]), "fight": ("f", []),
    "fight_death": ("F", []), "throw": ("t", ["t"]), "zap": ("z", ["j"]), "again": ("a", []),
    "inventory": ("i", ["i", "tab", "mouse:middle"]), "inv_one": ("I", []),
    "quaff": ("q", ["p"]), "read": ("r", ["r"]), "eat": ("e", ["b"]), "wield": ("w", ["h"]),
    "wear": ("W", []), "takeoff": ("T", []), "puton": ("P", []), "remove": ("R", []),
    "drop": ("d", ["k", "delete"]), "call": ("c", []), "whatis": ("/", []),
    "trap_id": ("^", []), "help_orig": ("?", []), "discoveries": ("D", []),
    "cur_weapon": (")", []), "cur_armor": ("]", []), "cur_rings": ("=", []), "stats": ("@", []),
    "last_msg": ("\x10", ["ctrl+p"]), "redraw": ("\x12", ["ctrl+r"]), "options": ("o", ["o"]),
    "save": ("S", []), "quit": ("Q", []), "version": ("v", []),
}
# Original keys: exactly the original's keys
ORIGINAL_EXTRA = {"up": ["up", "kp8"], "down": ["down", "kp2"], "left": ["left", "kp4"],
                  "right": ["right", "kp6"], "upleft": ["home", "kp7"], "upright": ["pageup", "kp9"],
                  "downleft": ["end", "kp1"], "downright": ["pagedown", "kp3"], "rest": ["kp5"],
                  "inventory": ["mouse:middle"]}

# The on-screen buttons.
# button -> (key chunks sent by a left click, key chunks sent by a right click); None = no keys (a frontend function)
# "Up / Down" are the two halves of one combined button
BUTTON_KEYS = {
    # rest right click: the "rest until ..." menu, no keys sent directly
    "rest": (["."], None), "search": (["s"], None),
    "down": ([">"], None), "up": (["<"], None), "discoveries": ([], None),
    "help": ([], None), "menu": ([], None),     # "help" has no right-click action
}


def center(rect):
    x, y, w, h = rect
    return x + w // 2, y + h // 2


class Base(unittest.TestCase):
    def setUp(self):
        set_language("en")
        self.dir = tempfile.mkdtemp(prefix="rogue_test_controls_")
        self.store = SaveStore(os.path.join(self.dir, "saves"))

    def tearDown(self):
        set_language("en")
        shutil.rmtree(self.dir, ignore_errors=True)

    def session(self, seed=3, preset="modern", game=None):
        b = Bindings({"preset": preset})
        s = Session(self.store, seed_fn=lambda: seed, bindings=b)
        if game is not None:
            s.start(game)
        else:
            s.press("\r")
        self.assertEqual(s.mode, "play")
        return s

    def chunks(self, s, n0):
        return list(s.game.recording.chunks[n0:])


class BindingTableTest(Base):
    def test_modern_table(self):
        b = Bindings({"preset": "modern"})
        for fid, (keys, trigs) in MODERN.items():
            self.assertEqual(b.triggers(fid), trigs, fid)
            self.assertEqual(b.keys_of(fid), keys, fid)
            for t in trigs:
                if not t.startswith("mouse:"):
                    self.assertEqual(b.command(t), (fid, None), (fid, t))
        self.assertEqual(set(MODERN) | {"use", "keyref", "msglog", "menu", "language",
                                         "map_primary", "map_secondary", "rest_until",
                                         "stairs_view", "recenter"}, set(BY_ID))
        self.assertEqual(b.triggers("rest_until"), [])            # no Shift+N
        for f in FUNCTIONS:                                          # no Shift+letter in the Modern preset
            for t in b.triggers(f.id):
                self.assertFalse(len(t) == 1 and t.isalpha() and t.isupper(), (f.id, t))
                self.assertNotIn(t, ("<", ">", "^", "?"), f.id)       # symbols that need Shift on a US keyboard

    def test_modern_no_symbol_primary(self):
        """Functions that use symbol keys in the original have a letter or function key as their main key (first
        trigger) in the Modern preset."""
        b = Bindings({"preset": "modern"})
        for f in FUNCTIONS:
            ts = b.triggers(f.id)
            if ts and f.keys and any(c in f.keys for c in "><.,/^?"):
                t = ts[0]
                self.assertTrue(len(t) > 1 or t.isalpha(), (f.id, t))

    def test_original_table(self):
        b = Bindings({"preset": "original"})
        for fid, (keys, _t) in MODERN.items():
            want = ([keys] if BY_ID[fid].group != "move" else [keys])
            if fid in ("rest20", "search10"):
                want = []
            elif fid == "last_msg":
                want = ["ctrl+p"]
            elif fid == "redraw":
                want = ["ctrl+r"]
            self.assertEqual(b.triggers(fid), want + ORIGINAL_EXTRA.get(fid, []), fid)

    def test_run_variants(self):
        m = Bindings({"preset": "modern"})
        # Modern keys bind no run / careful-run modifier by default (holding = walking); players can choose their own
        self.assertIsNone(m.command("W"))
        self.assertIsNone(m.command("ctrl+w"))
        m.set_modifier("run", "shift")
        m.set_modifier("careful", "ctrl")
        self.assertEqual(m.command("W"), ("up", "run"))
        self.assertEqual(m.keys_of("up", "run"), "K")
        self.assertEqual(m.command("ctrl+w"), ("up", "careful"))
        self.assertEqual(m.keys_of("up", "careful"), "\x0b")
        self.assertEqual(m.command("shift+up"), ("up", "run"))
        self.assertEqual(m.command("ctrl+kp3"), ("downright", "careful"))
        self.assertIsNone(m.command("H"))                         # H (wear armor) is not a default key
        o = Bindings({"preset": "original"})
        self.assertEqual(o.command("K"), ("up", "run"))
        self.assertEqual(o.command("ctrl+k"), ("up", "careful"))
        self.assertEqual(o.command("shift+left"), ("left", "run"))

    def test_no_duplicate_triggers(self):
        for p in ("modern", "original"):
            b = Bindings({"preset": p})
            seen = {}
            for f in FUNCTIONS:
                for t in b.triggers(f.id):
                    self.assertNotIn(t, seen, (p, t, f.id, seen.get(t)))
                    seen[t] = f.id

    def test_every_binding_sends_its_keys(self):
        """Each binding sends the same original key chunks as the function table while reading a command (both presets)."""
        for p in ("modern", "original"):
            b = Bindings({"preset": p})
            for f in FUNCTIONS:
                if f.keys is None or f.group == "move":
                    continue
                for t in b.triggers(f.id):
                    if t.startswith("mouse:"):
                        continue
                    s = self.session(5, p)
                    n0 = len(s.game.recording.chunks)
                    s.trigger(t)
                    got = self.chunks(s, n0)
                    if p == "modern" and f.id == "discoveries":
                        # Modern keys open the discoveries list directly instead of sending D
                        self.assertEqual(got, [], t)
                        self.assertEqual(s.ui[-1].kind, "disc")
                        continue
                    self.assertEqual(got[:len(f.keys)], list(f.keys), (p, f.id, t))
            for fid in ("up", "downleft"):
                for t in b.triggers(fid):
                    s = self.session(5, p)
                    n0 = len(s.game.recording.chunks)
                    s.key_down(t, 0.0)
                    s.key_up(t, 0.05)
                    self.assertEqual(self.chunks(s, n0), [b.keys_of(fid)], (p, fid, t))


class ButtonTest(Base):
    def test_buttons_send_doc_keys(self):
        self.assertEqual(len(L.BUTTONS), 7)            # no "identify trap", "what is this", "repeat" buttons
        self.assertEqual({b.id for b in L.BUTTONS}, set(BUTTON_KEYS))
        for b in L.BUTTONS:
            left, right = BUTTON_KEYS[b.id]
            for button, want in (("left", left), ("right", right)):
                s = self.session(9)
                n0 = len(s.game.recording.chunks)
                s.click(*center(L.btn_rect(b)), button)
                got = self.chunks(s, n0)
                self.assertEqual(got, want or [], (b.id, button))
        s = self.session(9)
        b = L.BUTTON_BY_ID["menu"]
        s.click(*center(L.button_rect(b.col, b.row)), "left")
        self.assertEqual(s.ui[-1].kind, "game")

    def test_buttons_never_disabled(self):
        """Buttons are never greyed out; clicking a button in the middle of a prompt sends no keys and only gives a hint."""
        s = self.session(9)
        s.trigger("h")                                        # Modern h = wield -> choose an item (there is a weapon in
        self.assertEqual(s.game.waiting.kind, "item")         # the pack; an item question with no suitable item sends * automatically)
        n0 = len(s.game.recording.chunks)
        s.click(*center(L.button_rect(0, 0)), "left")
        self.assertEqual(self.chunks(s, n0), [])
        self.assertEqual(s.hint[0], "hint.busy")


class HoldTest(Base):
    """Holding = walking (a series of ordinary single-step moves)."""

    def test_long_press_walks_single_steps(self):
        from frontend.bindings import HOLD_DELAY, WALK_RATE
        a = self.session(4)
        n0 = len(a.game.recording.chunks)
        a.key_down("d", 0.0)
        a.tick(HOLD_DELAY / 2)
        self.assertEqual(self.chunks(a, n0), [])
        t = HOLD_DELAY
        for _ in range(int(WALK_RATE) + 1):                # about one second
            a.tick(t)
            t += 1.0 / WALK_RATE
        got = self.chunks(a, n0)
        self.assertTrue(got, got)
        self.assertTrue(all(k == "l" for k in got), got)     # only ordinary single steps, no capital-letter runs
        a.key_up("d", t)
        n1 = len(a.game.recording.chunks)
        a.tick(t + 1.0)
        self.assertEqual(len(a.game.recording.chunks), n1)  # releasing stops at once

    def test_tap_is_step(self):
        a = self.session(4)
        n0 = len(a.game.recording.chunks)
        a.key_down("d", 0.0)
        a.key_up("d", 0.06)
        a.tick(0.5)
        self.assertEqual(self.chunks(a, n0), ["l"])
        o = self.session(4, "original")
        o.key_down("right", 0.0)                             # Original keys: a tap is one step too
        o.key_up("right", 0.05)
        o.tick(1.0)
        self.assertEqual(self.chunks(o, n0), ["l"])
        o2 = self.session(4, "original")                    # Original keys also walk when held
        o2.key_down("l", 0.0)
        t = 0.0
        for _ in range(10):
            t += 0.1
            o2.tick(t)
        got = self.chunks(o2, n0)
        self.assertGreater(len(got), 1, got)
        self.assertTrue(all(k == "l" for k in got), got)

    def test_stops_when_stuck(self):
        a = self.session(4)
        n0 = len(a.game.recording.chunks)
        a.key_down("a", 0.0)
        t = 0.0
        for _ in range(80):
            t += 0.05
            a.tick(t)
        got = self.chunks(a, n0)
        self.assertTrue(got and all(k in "hjkl" for k in got), got)   # single steps only (turning in corridors)
        self.assertLess(len(got), 40, got)                   # stops after hitting a wall (not moving), no repeated keys on the spot
        self.assertTrue(a.hold.pending["stopped"])

    def test_other_key_interrupts_pending_tap(self):
        a = self.session(4)
        n0 = len(a.game.recording.chunks)
        a.key_down("d", 0.0)
        a.key_down("x", 0.1)                                 # Modern x = search
        self.assertEqual(self.chunks(a, n0), ["l", "s"])


class ChoicesTest(Base):
    def test_auto_popup_matches_star(self):
        """The popup shown automatically when choosing an item = the items the original lists on *."""
        cmds = [("q", None), ("r", None), ("e", None), ("w", None), ("W", None), ("P", None),
                ("d", None), ("c", None), ("t", "l"), ("z", "l")]
        checked = 0
        for seed in (31, 32, 33):
            g = DEBUG_ONLY_new_game_at_depth(seed, 8, kit=True)
            for key, d in cmds:
                s = self.session(game=g.clone())
                s.press(key)
                if d is not None and s.game.waiting.kind == "direction":
                    s.press(d)
                if s.game.waiting.kind != "item" or s.more_active:
                    continue
                mine = [l.letter for l in s.item_choices()]
                g2 = s.game.clone()
                r = g2.send("*")
                if g2.waiting.kind == "more" and g2.waiting.lines:
                    star = [ln[0] for ln in g2.waiting.lines if len(ln) > 2 and ln[1] == ")"]
                else:                                # with only one item the original shows it in a message
                    star = [m[0] for m in r.messages if len(m) > 2 and m[1] == ")"]
                    if not star:
                        self.assertTrue(any("appropriate" in m for m in r.messages), r.messages)
                self.assertEqual(mine, star, (seed, key))
                checked += 1
        self.assertGreater(checked, 20)

    def test_click_and_letter_select(self):
        g = DEBUG_ONLY_new_game_at_depth(31, 8, kit=True)
        s = self.session(game=g)
        s.trigger("p")                                        # quaff
        choices = s.item_choices()
        self.assertTrue(choices)
        n0 = len(s.game.recording.chunks)
        s.click(*center(s.inv_rect(choices[0].letter)), "left")
        self.assertEqual(self.chunks(s, n0)[:1], [choices[0].letter])

    def test_I_prompt_has_no_popup(self):
        s = self.session(5)
        s.trigger("I")
        if s.game.waiting.kind == "item":
            self.assertIsNone(s.item_choices())


class MouseTest(Base):
    def test_map_clicks(self):
        s = self.session(7)
        hy, hx = s.hero_pos()
        for (dy, dx), d in (((0, 1), "l"), ((0, -1), "h"), ((1, 0), "j"), ((-1, 0), "k")):
            ch = s.screen_char(hy + dy, hx + dx)
            if ch in ".#+":
                break
        else:
            self.skipTest("no free neighbour")
        x, y = center(s.cell_box(hy + dy, hx + dx))
        g0 = s.game.clone()
        n0 = len(s.game.recording.chunks)
        # The mouse does not move the hero: left-clicking next to you, Shift / Ctrl+click, clicking far away or on
        # yourself send no keys
        for mods in ((), {"shift"}, {"ctrl"}):
            s.click(x, y, "left", mods)
        s.click(*center(s.cell_box(hy, min(79, hx + 5))), "left")
        s.click(*center(s.cell_box(hy, hx)), "left")
        self.assertEqual(self.chunks(s, n0), [])
        self.assertEqual(s.ui, [])
        # The right-click context menu is unchanged: its "walk there" still works
        s.click(x, y, "right")
        m = s.ui[-1]
        self.assertEqual(m.kind, "ctx")
        i = next(i for i, it in enumerate(m.items) if it.action is not None
                 and it.label[0] in ("ctx.walk", "ctx.walk_pick", "ctx.attack"))
        m.sel = i
        s.trigger("enter")
        self.assertEqual(self.chunks(s, n0), [d])
        me = self.session(game=g0.clone())
        me.click(*center(me.cell_box(hy, hx)), "right")                # right-click yourself: menu
        self.assertEqual(me.ui[-1].kind, "ctx")

    def test_direction_by_click_and_more_click(self):
        s = self.session(7)
        hy, hx = s.hero_pos()
        n0 = len(s.game.recording.chunks)
        s.trigger("t")                                        # throw -> choose a direction
        self.assertEqual(s.game.waiting.kind, "direction")
        s.click(*center(s.cell_box(hy, max(0, hx - 4))), "left")      # far away on the same row = left
        self.assertEqual(self.chunks(s, n0)[:2], ["t", "h"])
        s2 = self.session(7)
        s2.trigger("t")
        s2.click(*center(s2.cell_box(min(22, hy + 2), min(79, hx + 1))), "left")
        self.assertEqual(s2.game.waiting.kind, "direction")  # not on one of the eight lines: no keys
        s2.click(*center(s2.cell_box(hy, hx)), "right")
        self.assertEqual(self.chunks(s2, n0), ["t", "\x1b"])

    def test_item_menu_from_grid(self):
        s = self.session(5)
        food = next(l for l in s.view.inventory if l.type_char == ":")
        s.click(*center(s.inv_rect(food.letter)), "right")
        m = s.ui[-1]
        acts = [it.label[0] for it in m.items if it.action is not None]
        self.assertEqual(acts[:3], ["act.eat", "act.throw", "act.drop"])
        self.assertNotIn("act.call", acts)       # Modern keys have no "call" (only Original keys do)
        n0 = len(s.game.recording.chunks)
        s.trigger("enter")                                    # first entry: eat
        self.assertEqual(self.chunks(s, n0), ["e", food.letter])

    def test_call_only_in_item_menu(self):
        """"Call" is in the pack's right-click menu, only with Original keys (Modern keys have no call at all)."""
        s = self.session(5)
        weapon = next(l for l in s.view.inventory if l.type_char == ")")
        s.open_item_menu(weapon.letter)
        self.assertNotIn("act.call", [it.label[0] for it in s.ui[-1].items if it.action is not None])
        s.ui.clear()
        s = self.session(5, preset="original")
        weapon = next(l for l in s.view.inventory if l.type_char == ")")
        s.open_item_menu(weapon.letter)
        labels = [it.label[0] for it in s.ui[-1].items if it.action is not None]
        self.assertIn("act.call", labels)
        self.assertEqual(Bindings({"preset": "modern"}).triggers("call"), [])
        self.assertFalse(Bindings({"preset": "modern"}).available("call"))
        i = next(i for i, it in enumerate(s.ui[-1].items) if it.action and it.label[0] == "act.call")
        s.ui[-1].sel = i
        n0 = len(s.game.recording.chunks)
        s.trigger("enter")
        self.assertEqual(self.chunks(s, n0), ["c", weapon.letter])
        self.assertEqual(s.call_box(), "cmd")

    def test_throw_from_menu_autofills_item(self):
        s = self.session(5)
        weapon = next(l for l in s.view.inventory if l.type_char == ")" and not l.in_use)
        s.open_item_menu(weapon.letter)
        i = next(i for i, it in enumerate(s.ui[-1].items) if it.action and it.label[0] == "act.throw")
        s.ui[-1].sel = i
        n0 = len(s.game.recording.chunks)
        s.trigger("enter")
        self.assertEqual(s.game.waiting.kind, "direction")
        s.trigger("a")                                        # Modern a = left
        self.assertEqual(self.chunks(s, n0)[:3], ["t", "h", weapon.letter])

    def test_remove_ring_autofills_hand(self):
        g = DEBUG_ONLY_new_game_at_depth(31, 8, kit=True)
        s = self.session(game=g)
        rings = [l for l in s.view.inventory if l.type_char == "="]
        self.assertGreaterEqual(len(rings), 2)
        for l, hand in zip(rings[:2], "lr"):
            s.press("P")
            s.press(l.letter)
            if s.game.waiting.kind == "hand":
                s.press(hand)
            while s.more_active:
                s.press(" ")
        worn = [l for l in s.view.inventory if l.in_use in ("left", "right")]
        if len(worn) < 2:
            self.skipTest("rings not both worn")
        target = worn[1]
        s.open_item_menu(target.letter)
        i = next(i for i, it in enumerate(s.ui[-1].items) if it.action and it.label[0] == "act.remove")
        s.ui[-1].sel = i
        n0 = len(s.game.recording.chunks)
        s.trigger("enter")
        self.assertEqual(self.chunks(s, n0), ["R", "l" if target.in_use == "left" else "r"])


class StaleHitTest(Base):
    def test_closed_menu_regions_are_ignored(self):
        """In one group of events, Esc closes a menu and a click right after lands where a menu item was: the closed
        menu's item must not run."""
        import pygame
        from frontend.render import H, Renderer, W
        s = self.session(7)
        r = Renderer()
        c = pygame.Surface((W, H))
        hy, hx = s.hero_pos()
        r.draw(c, s)
        s.click(*center(s.cell_box(hy, hx)), "right")      # right-click yourself: menu
        r.draw(c, s)
        rect = next(rc for rc, a in s.hits if a == ("menu", 1))
        s.trigger("esc")                                    # close the menu (not redrawn yet)
        n0 = len(s.game.recording.chunks)
        s.click(*center(rect), "left")
        self.assertEqual(self.chunks(s, n0)[:1] != ["."], True)
        r.draw(c, s)
        s.click(*center(s.cell_box(hy, hx)), "right")
        r.draw(c, s)
        rect = next(rc for rc, a in s.hits if a == ("menu", 1))
        s.click(*center(rect), "left")                      # click after drawing: the first entry "rest"
        self.assertEqual(self.chunks(s, n0)[-1:], ["."])


class ModeKeysTest(Base):
    def test_modern_esc_opens_menu_original_sends(self):
        # Esc in layers, the same in both presets: while reading a command with nothing to cancel = open the menu
        for preset in ("modern", "original"):
            s = self.session(3, preset)
            n0 = len(s.game.recording.chunks)
            s.trigger("esc")
            self.assertEqual(self.chunks(s, n0), [])
            self.assertEqual(s.ui[-1].kind, "game")
            s.trigger("esc")
            self.assertEqual(s.ui, [])

    def test_unbound_and_direction_prompt(self):
        s = self.session(3)
        n0 = len(s.game.recording.chunks)
        s.trigger("K")                                        # Shift+K: unbound in the Modern preset
        self.assertEqual(self.chunks(s, n0), [])
        s.trigger("j")                                        # Modern j = zap -> choose a direction
        self.assertEqual(s.game.waiting.kind, "direction")
        s.trigger("h")                                        # Modern h is not a direction: nothing sent
        s.trigger("e")                                        # Modern e = up-right -> u
        self.assertEqual(self.chunks(s, n0)[:2], ["z", "u"])

    def test_count_then_command(self):
        s = self.session(3)
        n0 = len(s.game.recording.chunks)
        s.trigger("5")
        s.trigger("x")                                        # Modern x = search
        self.assertEqual(self.chunks(s, n0)[:2], ["5", "s"])

    def test_item_prompt_letters_are_raw(self):
        s = self.session(3)
        s.trigger("b")                                        # Modern b = eat
        self.assertEqual(s.game.waiting.kind, "item")
        n0 = len(s.game.recording.chunks)
        s.trigger("w")                                        # choosing an item, w is item w, not "up"
        self.assertEqual(self.chunks(s, n0), ["w"])


class CallBoxTest(Base):
    def test_empty_enter_skips(self):
        """The naming prompt the original shows after use: the frontend presses Esc for the player."""
        found = 0
        for seed in range(40, 60):
            g = DEBUG_ONLY_new_game_at_depth(seed, 6, kit=True)
            for l in g.view().inventory:
                if l.type_char not in "!?":
                    continue
                s = self.session(game=g.clone())
                s.press("q" if l.type_char == "!" else "r")
                s.press(l.letter)
                while s.more_active:
                    s.press(" ")
                if s.mode == "play" and s.game.recording.chunks[-1] == "\x1b":
                    self.assertIsNone(s.call_box())
                    self.assertEqual(s.game.waiting.kind, "command")
                    found += 1
                    break
            if found >= 2:
                break
        self.assertGreater(found, 0)


class SettingsTest(Base):
    def _settings(self):
        from frontend.settings import Settings
        return Settings(os.path.join(self.dir, "userdata"))

    def test_first_run_asks_preset(self):
        st = self._settings()
        self.assertFalse(st.keys_chosen)
        s = Session(self.store, seed_fn=lambda: 3, settings=st)
        self.assertEqual(s.mode, "first")
        self.assertEqual(s.FIRST_ITEMS[s.menu], "modern")    # Modern keys by default
        s.trigger("enter")
        self.assertEqual(s.mode, "title")
        st2 = self._settings()
        self.assertTrue(st2.keys_chosen)
        self.assertEqual(st2.keys["preset"], "modern")
        s2 = Session(self.store, seed_fn=lambda: 3, settings=st2)
        self.assertEqual(s2.mode, "title")

    def test_rebind_conflict_and_save(self):
        st = self._settings()
        st.keys_chosen = True
        s = Session(self.store, seed_fn=lambda: 3, settings=st)
        s.open_settings()
        scr = s.ui[-1]
        scr.set_tab(1)
        row = next(i for i, r in enumerate(scr.rows()) if r == ("fn", "quaff"))
        scr.row, scr.col = row, 1
        scr.trigger("enter")
        self.assertTrue(scr.capturing())
        scr.trigger("x")                                     # x is already "search"
        self.assertIsNotNone(scr.conflict)
        self.assertEqual(scr.conflict["other"], "search")
        scr.trigger("enter")                                 # give it to "quaff"
        self.assertEqual(scr.work.triggers("quaff"), ["p", "x"])
        self.assertEqual(scr.work.triggers("search"), [])
        self.assertIn("search", scr.unbound())
        scr.click(("save",), "left")
        self.assertEqual(s.ui, [])
        st2 = self._settings()
        self.assertEqual(st2.keys["overrides"]["modern"],
                         {"quaff": ["p", "x"], "search": []})   # only what differs from the preset is stored
        self.assertEqual(s.bindings.command("x"), ("quaff", None))

    def test_swap_and_cancel(self):
        b = Bindings({"preset": "modern"})
        b.assign("quaff", 0, "x", mode="swap")
        self.assertEqual(b.triggers("quaff"), ["x"])
        self.assertEqual(b.triggers("search"), ["p"])
        st = self._settings()
        st.keys_chosen = True
        s = Session(self.store, seed_fn=lambda: 3, settings=st)
        s.open_settings()
        scr = s.ui[-1]
        scr.set_tab(1)
        scr.work.set_modifier("run", "shift")                # Modern keys bind no run modifier by default: choose Shift first
        scr.dirty = False
        scr.row = next(i for i, r in enumerate(scr.rows()) if r == ("fn", "eat"))
        scr.trigger("enter")
        scr.trigger("W")                                     # Shift+W = run up (taken automatically)
        self.assertTrue(scr.conflict["auto"])
        scr.trigger("esc")                                   # cancel
        self.assertEqual(scr.work.triggers("eat"), ["b"])
        scr.trigger("esc")                                   # nothing changed: leave directly
        self.assertEqual(s.ui, [])

    def test_mouse_rebind_and_preset_switch_keeps_overrides(self):
        b = Bindings({"preset": "modern"})
        b.assign("search", 1, "mouse:x1", mode="move")
        self.assertEqual(b.triggers("search"), ["x", "mouse:x1"])
        b.set_preset("original")
        self.assertEqual(b.triggers("search"), ["s"])
        b.set_preset("modern")
        self.assertEqual(b.triggers("search"), ["x", "mouse:x1"])
        self.assertEqual(b.mouse_bound()["mouse:x1"], ("search", None))


if __name__ == "__main__":
    unittest.main()
