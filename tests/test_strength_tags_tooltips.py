"""Status tags and the strength breakdown, the hunger counter, buttons sized by use, hover popups, and the three layers
of an item's "name / display name / note"."""

from __future__ import annotations

import os
import random
import shutil
import tempfile
import unittest
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from core import Game, MsgRecord, Part, Rec  # noqa: E402
from core.debug_start import DEBUG_ONLY_new_game_at_depth  # noqa: E402
from frontend import layout as L  # noqa: E402
from frontend.bindings import Bindings  # noqa: E402
from frontend.i18n import Msg, records, set_language, text, ui  # noqa: E402
from frontend.notes import Notes  # noqa: E402
from frontend.saves import SaveStore  # noqa: E402
from frontend.session import Session  # noqa: E402
from frontend.tracker import StatTracker, rebuild  # noqa: E402


def V(s, rings=None):
    """A fake view: strength on the status line, rings in the equipment bar (hand -> letter)."""
    inv = [SimpleNamespace(type_char="=", in_use=h, letter=l) for h, l in (rings or {}).items()]
    return SimpleNamespace(status=SimpleNamespace(str=s), inventory=inv)


def M(*ids, args=None):
    """A fake step's messages: one message made of parts with these ids in order."""
    return [Msg("x", MsgRecord(tuple(Part(Rec(i, dict(args or {})), "x") for i in ids)))]


def step(t, a, b, *ids, ra=None, rb=None, args=None):
    t.update(V(a, ra), V(b, rb), M(*ids, args=args) if ids else [])
    return t


def kit(seed=5, preset="modern", store=None) -> Session:
    s = Session(store, seed_fn=lambda: seed, bindings=Bindings({"preset": preset}))
    s.start(DEBUG_ONLY_new_game_at_depth(seed, 4, kit=True))
    return s


def center(rect):
    x, y, w, h = rect
    return x + w // 2, y + h // 2


class StrengthTest(unittest.TestCase):
    """The parts of the strength breakdown add up to the strength shown, for all kinds of event combinations."""

    def check(self, t, shown):
        self.assertEqual(t.total(), shown)
        self.assertEqual(t.last, shown)

    def test_bite_and_dart(self):
        t = StatTracker.start(V(16))
        step(t, 16, 15, "bite.weaker")
        self.assertEqual((t.weakness, t.weak), (1, {"bite": 1}))
        self.check(t, 15)
        step(t, 15, 15, "trap.dart.hit")             # poison dart: same message, strength not lost
        self.assertEqual((t.weakness, t.other), (1, 0))
        step(t, 15, 14, "trap.dart.hit")             # lost
        self.assertEqual(t.weak, {"bite": 1, "dart": 1})
        self.check(t, 14)
        self.assertEqual(t.tags_now(), ["weak"])

    def test_poison_and_strength_potion(self):
        t = StatTracker.start(V(16))
        step(t, 16, 13, "pot.poison")
        self.assertEqual(t.weak, {"poison": 3})
        step(t, 13, 14, "pot.strength")               # weakness regained
        self.assertEqual((t.weakness, t.recovered, t.potion), (2, 1, 0))
        lines = [x for x, _s in t.tag_lines("weak", ui)]
        self.assertTrue(any(ui("stat.recovered", n=1) == x for x in lines))
        step(t, 14, 15, "pot.strength")
        step(t, 15, 16, "pot.strength")               # back at the maximum: the whole line cleared
        self.assertEqual((t.weakness, t.weak, t.recovered, t.potion), (0, {}, 0, 0))
        self.assertEqual(t.tags_now(), [])
        step(t, 16, 17, "pot.strength")               # above the original maximum
        self.assertEqual(t.potion, 1)
        self.check(t, 17)

    def test_restore(self):
        t = StatTracker.start(V(16))
        step(t, 16, 17, "pot.strength")
        step(t, 17, 19, rb={"left": "f"})             # put on a +2 ring
        step(t, 19, 18, "bite.weaker", ra={"left": "f"}, rb={"left": "f"})
        step(t, 18, 15, "pot.poison", ra={"left": "f"}, rb={"left": "f"})
        self.assertEqual(t.weakness, 4)
        step(t, 15, 19, "pot.restore", ra={"left": "f"}, rb={"left": "f"})
        self.assertEqual((t.weakness, t.potion, t.rings), (0, 1, {"left": 2}))
        self.check(t, 19)

    def test_rings_on_off_positive_negative(self):
        t = StatTracker.start(V(16))
        step(t, 16, 18, rb={"left": "f"})
        step(t, 18, 17, ra={"left": "f"}, rb={"left": "f", "right": "g"})   # a -1 ring
        self.assertEqual(t.rings, {"left": 2, "right": -1})
        self.check(t, 17)
        lines = [x for x, _s in t.str_lines(17, ui)]
        self.assertTrue(any(ui("stat.str.ring.right", n="-1") in x for x in lines))
        step(t, 17, 15, ra={"left": "f", "right": "g"}, rb={"right": "g"})   # took off the left one: this line goes away
        self.assertEqual(t.rings, {"right": -1})
        self.assertEqual(t.other, 0)
        step(t, 15, 16, ra={"right": "g"})
        self.assertEqual((t.rings, t.other), ({}, 0))
        self.check(t, 16)

    def test_bite_while_putting_on_ring(self):
        """Put on a ring and bitten in the same turn: the bite is -1, the ring takes the rest of the change."""
        t = StatTracker.start(V(16))
        step(t, 16, 17, "bite.weaker", rb={"left": "f"})
        self.assertEqual((t.rings, t.weakness), ({"left": 2}, 1))
        self.check(t, 17)

    def test_clamp_goes_to_other(self):
        t = StatTracker.start(V(16))
        t.other, t.last = -13, 3                      # strength is already 3
        step(t, 3, 3, "bite.weaker")                  # clamped at 3: the unexplained difference goes into "other"
        self.assertEqual((t.weakness, t.other), (1, -12))
        self.check(t, 3)
        u = StatTracker.start(V(16))
        u.other, u.last = 14, 30
        step(u, 30, 31, rb={"left": "f"})             # a +3 ring clamped at 31: the ring is recorded as +1 by the number's change
        step(u, 31, 28, ra={"left": "f"})             # taking it off loses 3: the extra 2 go into "other"
        self.assertEqual((u.rings, u.other), ({}, 12))
        self.check(u, 28)
        lines = [x for x, _s in u.str_lines(28, ui)]
        self.assertTrue(any(ui("stat.str.other", n="+12") == x for x in lines))

    def test_unexplained_change_other(self):
        t = StatTracker.start(V(16))
        step(t, 16, 14)
        self.assertEqual(t.other, -2)
        self.check(t, 14)

    def test_save_load_roundtrip(self):
        t = StatTracker.start(V(16))
        step(t, 16, 15, "bite.weaker")
        step(t, 15, 17, rb={"right": "q"})
        t.update(V(17, {"right": "q"}), V(17, {"right": "q"}),
                 M("gaze", args={"mon": Rec("w", {"c": "monster", "s": "medusa"})}))
        import json
        d = json.loads(json.dumps(t.to_dict()))
        u = StatTracker.from_dict(d)
        self.assertEqual(u, t)
        self.assertEqual(u.tags["confused"].args["mon"].args["s"], "medusa")
        self.assertIsNone(StatTracker.from_json("not json"))
        self.assertIsNone(StatTracker.from_json('{"notes": {}}'))


class TagTest(unittest.TestCase):
    def test_start_and_end_messages(self):
        t = StatTracker.start(V(16))
        pairs = [("pot.confuse", "unconfuse", "confused"), ("gaze", "unconfuse.halu", "confused"),
                 ("pot.blind", "sight", "blind"), ("pot.lsd", "comedown", "halu"),
                 ("pot.haste", "nohaste", "haste"), ("pot.haste", "haste.faint", "haste"),
                 ("pot.levit", "land", "levit"), ("scr.confuse", "fight.hands", "hands")]
        for a, b, tag in pairs:
            step(t, 16, 16, a)
            self.assertIn(tag, t.tags_now(), a)
            step(t, 16, 16, b)
            self.assertNotIn(tag, t.tags_now(), b)

    def test_halu_ends_silently_while_blind(self):
        """Hallucination ending while blind gives no come_down message; when blindness ends, "the veil of darkness
        lifts" shows hallucination is over."""
        t = StatTracker.start(V(16))
        step(t, 16, 16, "pot.lsd")
        step(t, 16, 16, "pot.blind.halu")
        step(t, 16, 16, "sight.halu")                  # "far out!...": still hallucinating
        self.assertEqual(t.tags_now(), ["halu"])
        step(t, 16, 16, "pot.blind")
        step(t, 16, 16, "sight")
        self.assertEqual(t.tags_now(), [])

    def test_no_tag_for_see_invisible(self):
        t = StatTracker.start(V(16))
        step(t, 16, 16, "pot.see")
        self.assertEqual(t.tags_now(), [])

    def test_detail_has_start_message(self):
        set_language("zh")
        try:
            t = StatTracker.start(V(16))
            step(t, 16, 16, "pot.confuse")
            lines = [x for x, _s in t.tag_lines("confused", ui)]
            self.assertEqual(lines[0], "\u6df7\u4e71")
            self.assertTrue(lines[1].startswith("\u5f00\u59cb\uff1a"))
        finally:
            set_language("en")


class SessionStatTest(unittest.TestCase):
    def setUp(self):
        set_language("en")
        self.dir = tempfile.mkdtemp(prefix="rogue_test_3e_")
        self.store = SaveStore(os.path.join(self.dir, "saves"))

    def tearDown(self):
        set_language("en")
        shutil.rmtree(self.dir, ignore_errors=True)

    def play(self, s, n, seed):
        rnd = random.Random(seed)
        for _ in range(n):
            if s.mode != "play" or s.game.over or s.end_wait:
                break
            while s.more_active:
                s.press(" ")
            k = s.game.waiting.kind
            if k == "command":
                key = rnd.choice("hjklyubnhjklyubnsqqrPPRR.")
            elif k == "item":
                key = rnd.choice("abcdefghijklmnopqrstuvw")
            elif k == "direction":
                key = rnd.choice("hjkl")
            elif k == "hand":
                key = rnd.choice("lr")
            elif k in ("yesno",):
                key = "n"
            elif k == "line":
                key = "\x1b"
            else:
                key = " "
            s.press(key)
            if s.view.status.str:
                self.assertEqual(s.stats.total(), s.view.status.str)

    def test_live_equals_rebuild_and_save_load(self):
        for seed in (7, 8, 9, 11, 13, 17):
            s = kit(seed, store=self.store)
            self.play(s, 400, seed)
            if s.mode == "play" and not s.game.over and not s.end_wait:
                break
        else:
            self.skipTest("game ended early")
        rec = s.game.recording.to_json()
        self.assertEqual(rebuild(rec), s.stats)
        want = s.stats.to_dict()
        while s.game.waiting.kind != "command":
            s.press("\x1b")
        s.press("S")
        s.press("y")
        self.assertEqual(s.mode, "end")
        s2 = Session(self.store, seed_fn=lambda: 1, bindings=Bindings({"preset": "modern"}))
        self.assertTrue(s2.load("rogue.save"))
        self.assertEqual(s2.stats.to_dict(), want)

    def test_old_save_without_stats_rebuilds(self):
        s = Session(self.store, seed_fn=lambda: 3, bindings=Bindings({"preset": "modern"}))
        s.start(Game(3))
        s.stats.weak, s.stats.other = {"bite": 1}, 1          # pretend there is content (the worked-out state is deleted after saving)
        s.press("S")
        s.press("y")
        p = self.store.path("rogue.save") + ".notes.json"
        self.assertTrue(os.path.exists(p))
        os.remove(p)
        s2 = Session(self.store, seed_fn=lambda: 1, bindings=Bindings({"preset": "modern"}))
        self.assertTrue(s2.load("rogue.save"))
        self.assertEqual(s2.stats.weakness, 0)                # rebuilt by replay: no strength lost since the start
        self.assertEqual(s2.stats.total(), s2.view.status.str)

    def test_status_line_single_strength(self):
        s = Session(seed_fn=lambda: 3, bindings=Bindings({"preset": "modern"}))
        s.start(Game(3))
        t = text(records.status_line(s.view, strip_hunger=True))
        self.assertIn("Str: 16", t)
        self.assertNotIn("16(16)", t)
        set_language("zh")
        t = text(records.status_line(s.view, strip_hunger=True))
        self.assertIn("\u529b\u91cf 16 ", t)
        self.assertNotIn("16(16)", t)

    def test_render_tags_and_pin(self):
        import pygame
        from frontend.render import H, Renderer, W
        pygame.init()
        pygame.display.set_mode((1, 1))
        s = kit(5)
        s.stats.update(V(16), V(15), M("bite.weaker", "pot.confuse"))
        r, c = Renderer(), pygame.Surface((W, H))
        r.draw(c, s)
        self.assertIn("weak", s.stat_rects)
        self.assertIn("confused", s.stat_rects)
        self.assertIn("str", s.stat_rects)
        s.motion(*center(s.stat_rects["str"]))
        self.assertEqual(s.hover, ("stat", "str"))
        tips = s.tooltips()
        self.assertEqual(tips[-1]["lines"][0][0], ui("stat.str.title", n=s.view.status.str))
        s.click(*center(s.stat_rects["weak"]), "left")
        self.assertEqual(s.stat_pin, "weak")
        r.draw(c, s)
        self.assertTrue(any(t["pinned"] for t in s.tooltips()))
        s.trigger("esc")                                      # Esc first closes the pinned popup (no menu)
        self.assertIsNone(s.stat_pin)
        self.assertEqual(s.ui, [])


class ButtonsAndKeysTest(unittest.TestCase):
    def test_removed_buttons_and_modern_keys(self):
        ids = {b.id for b in L.BUTTONS}
        self.assertEqual(ids, {"rest", "search", "up", "down", "discoveries", "help", "menu"})
        m, o = Bindings({"preset": "modern"}), Bindings({"preset": "original"})
        for fid, key in (("whatis", "/"), ("again", "a"), ("trap_id", "^")):
            self.assertEqual(list(m.triggers(fid)), [], fid)       # Modern keys: no default key (can be bound)
            self.assertIn(key, list(o.triggers(fid)), fid)         # Original keys as before

    def test_trap_menu_identify(self):
        s = kit(5)
        hy, hx = s.hero_pos()
        real = s.screen_char
        s.screen_char = lambda y, x: "^" if (y, x) == (hy, hx + 1) else real(y, x)
        s.map_menu(hy, hx + 1)
        acts = [(it.label[0], it.action) for it in s.ui[-1].items if it.action is not None]
        self.assertEqual(acts[0], ("ctx.trap_id", ("steps", ((None, "^"), ("direction", "l")))))


class TipTest(unittest.TestCase):
    def setUp(self):
        set_language("zh")

    def tearDown(self):
        set_language("en")

    def test_no_hint_bar(self):
        self.assertFalse(hasattr(L, "HINT_Y"))
        self.assertEqual(L.BOTTOM_Y, L.STATUS_Y + L.STATUS_H)
        self.assertEqual(L.BOT_Y + L.BOT_H + 4, L.H)

    def test_hover_and_pin_tooltips(self):
        s = kit(5)
        l = s.view.inventory[0]
        s.motion(*center(s.inv_rect(l.letter)))
        tips = s.tooltips()
        self.assertEqual(len(tips), 1)
        self.assertFalse(tips[0]["pinned"])
        self.assertEqual(tips[0]["anchor"], s.inv_rect(l.letter))
        s.click(*center(s.inv_rect(l.letter)), "left")          # left click pins it
        self.assertEqual(s.pin_item, (l.letter, "grid"))
        s.motion(5, L.MAP_Y + 5)
        self.assertTrue(s.tooltips()[0]["pinned"])
        s.key_down("x")                                         # the next action: gone
        self.assertIsNone(s.pin_item)
        b = L.BUTTON_BY_ID["search"]
        s.motion(*center(L.btn_rect(b)))
        lines = s.tooltips()[-1]["lines"]
        self.assertEqual(lines[0][0], ("btn.search", {}))
        self.assertEqual(len(lines), 4)                         # name, description, key, right-click action

    def test_tooltip_placement_does_not_cover_anchor(self):
        from frontend.render import Renderer, W, H
        for anchor in ((0, L.MAP_Y, 16, 16), (W - 16, L.H - 60, 16, 16), (500, 600, 58, 58),
                       L.btn_rect(L.BUTTON_BY_ID["menu"])):
            r = Renderer.place_tip(400, 120, anchor)
            self.assertTrue(r.left >= 0 and r.top >= 0 and r.right <= W and r.bottom <= H, anchor)
            self.assertFalse(r.colliderect(anchor), anchor)

    def test_pickup_flash_near_cell(self):
        s = kit(5)
        l = s.view.inventory[0]
        s.notes.set_for_line(l, "yum")
        res = SimpleNamespace(message_records=(MsgRecord((Part(Rec("pack.now", {"letter": l.letter}),
                                                                "x"),)),))
        s._pickup_note(res)
        self.assertEqual(s.pick_flash["letter"], l.letter)
        self.assertTrue(s.busy())
        tips = s.tooltips()
        self.assertEqual(tips[0]["anchor"], s.inv_rect(l.letter))
        s.tick(10.0)
        s.tick(10.0 + s.FLASH_SECONDS + 0.1)
        self.assertIsNone(s.pick_flash)


if __name__ == "__main__":
    unittest.main()
