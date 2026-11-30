"""Monster attack animations, armor rust, item icons, the pack list, torches while blind, fading.

What these tests guard:
- Attack tiers follow frontend/tiers.py; contact attacks (aquator, ice monster, leprechaun, nymph) do not flash and
  each has its own animation; rattlesnake poison, wraith level drain and vampire drain trigger special actions by
  message; monsters that vanish after acting still finish their animation; the item a nymph stole is drawn as the line
  missing from the pack. All of this uses only the views before and after and the message records.
- The frontend counts how often the armor rusted (frontend/rust.py): it only changes the icons in the equipment bar /
  pack, is kept in the save's side file, survives dropping and picking up again, is rebuilt from the recording for
  older saves; the recording and the hash are unaffected.
- Every item icon is a native 32-pixel one (frontend/assets/icons32/): none of the game's item tile names is missing.
- Each line of the pack list fits a 32-pixel icon; when it does not fit, the wheel and the keyboard scroll it (no keys
  sent).
- Floor left on screen around the hero while blind does not give a dark room torches.
"""

import os
import shutil
import sys
import tempfile
import unittest
from types import SimpleNamespace

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from core.msgrec import MsgRecord, Part, R  # noqa: E402
from frontend import anim32  # noqa: E402
from frontend import animdata as AD  # noqa: E402
from frontend import scene32  # noqa: E402
from frontend.anim import Animator, build  # noqa: E402
from frontend.animevents import derive, stolen_line  # noqa: E402
from frontend.bindings import Bindings  # noqa: E402
from frontend.i18n import set_language  # noqa: E402
from frontend.rust import RustTracker, rust_after  # noqa: E402
from frontend.saves import SaveStore  # noqa: E402
from frontend.session import Session  # noqa: E402
from frontend.tiers import tiers, variant  # noqa: E402

anim32.load_all()


def line(letter, type_char, kind=None, n=1, in_use=None, look=None):
    args = {"n": n}
    if kind is not None:
        args["name"] = R("w", c="kind", s=kind)
    if look is not None:
        args["look"] = R("w", c=look[0], s=look[1])
    return SimpleNamespace(letter=letter, type_char=type_char, in_use=in_use, name="x",
                           name_record=SimpleNamespace(id="item", args=args))


def view(rows, hp=12, max_hp=12, level=1, visible=None, inventory=()):
    screen = [" " * 80] + [r.ljust(80) for r in rows] + [" " * 80] * (23 - len(rows))
    if visible is None:
        visible = frozenset((y, x) for y in range(1, 23) for x in range(80))
    return SimpleNamespace(screen=tuple(screen), visible=frozenset(visible), standout=(),
                           status=SimpleNamespace(level=level, hp=hp, max_hp=max_hp),
                           inventory=tuple(inventory), settings={"terse": False})


def mon(name):
    return R("mon", name=R("w", c="monster", s=name))


def msgs(*recs):
    return tuple(MsgRecord(parts=(Part(r, "x"),)) for r in recs)


def res(*ids):
    return SimpleNamespace(message_records=msgs(*[R(i) for i in ids]))


ROOM = ["|..........|"] * 6


def room(**put):
    rows = [list(r) for r in ROOM]
    for k, (y, x) in put.items():
        rows[y - 1][x] = "@" if k == "at" else k[0]
    return ["".join(r) for r in rows]


class TiersTest(unittest.TestCase):
    def test_round3_table(self):
        """Attack tiers: 10 monsters have light and heavy hits, the others do not; contact attacks take no part."""
        self.assertEqual(tiers(13, [("T", True)]), ["heavy"])
        self.assertEqual(tiers(12, [("T", True)]), ["light"])
        self.assertEqual(tiers(18, [("U", True)]), ["light"])            # the black unicorn's threshold is 19
        self.assertEqual(tiers(19, [("U", True)]), ["heavy"])
        self.assertEqual(tiers(9, [("J", True)]), ["heavy"])             # jabberwock: the bite hit
        self.assertEqual(tiers(40, [("D", True)]), ["light"])            # dragon, medusa, snake, kestrel have no light / heavy split
        self.assertEqual(tiers(3, [("S", True)]), ["light"])
        self.assertEqual(tiers(4, [("K", True)]), ["light"])
        self.assertEqual(tiers(0, [("L", True), ("N", True), ("A", True), ("I", True)]), ["contact"] * 4)
        self.assertEqual(tiers(1, [("H", True)], died=True), ["heavy"])  # the hit that kills the hero
        self.assertEqual(tiers(2, [("B", True)], died=True), ["light"])  # no heavy attack available
        self.assertEqual(tiers(5, [("H", False), ("O", True)]), ["miss", "light"])

    def test_variant_by_following_message(self):
        self.assertEqual(variant("A", "contact", ("rust.weaker",)), "contact")
        self.assertEqual(variant("A", "contact", ()), "touch")           # drenched but the armor is fine
        self.assertEqual(variant("N", "contact", ("fight.stole",)), "contact")
        self.assertEqual(variant("N", "contact", ()), "touch")           # a touch with nothing to steal
        self.assertEqual(variant("I", "contact", ()), "contact")         # the ice monster always
        self.assertEqual(variant("L", "contact", ("fight.purse",)), "contact")   # the gold really went down: coins jump over
        self.assertEqual(variant("L", "contact", ()), "vanish")          # no gold / nothing lost: only its vanishing is shown
        self.assertEqual(variant("R", "light", ("bite.weaker",)), "special")
        self.assertEqual(variant("R", "light", ("bite.sust",)), "light")
        self.assertEqual(variant("W", "light", ("fight.drain",)), "special")
        self.assertEqual(variant("V", "light", ("fight.drain",)), "special")
        self.assertEqual(variant("V", "miss", ("fight.drain",)), "miss")
        self.assertEqual(variant("T", "heavy", ("fight.drain",)), "heavy")
        for letter in "RWV":
            self.assertIn("special", AD.seq(letter, "attack", "special").frames[0].img)
        for letter in "AN":
            self.assertIn("touch", AD.seq(letter, "attack", "touch").frames[0].img)
            self.assertIn("touch", AD.seq(letter, "attack").frames[0].img)      # an unknown variant falls back to the "nothing happened" set


class DeriveTest(unittest.TestCase):
    def one(self, events):
        atk = [e for e in events if e.kind == "attack"]
        self.assertEqual(len(atk), 1, events)
        return atk[0]

    def test_leprechaun_vanishes_but_still_plays(self):
        """The leprechaun vanishes after hitting: found on the screen before the step, marked gone, its action still plays
        to the end, and it is not drawn afterwards."""
        v0 = view(room(at=(3, 4), L=(3, 5)))
        v1 = view(room(at=(3, 4)))
        e = self.one(derive(v0, v1, msgs(R("hit", er=mon("leprechaun"), ee=None), R("fight.purse")), "s"))
        self.assertEqual((e["by"], e["at"], e["gone"], e["variant"]), ("L", (3, 5), True, "contact"))
        clips, _d = build([e])
        self.assertEqual([c.kind for c in clips], ["act"])               # contact attack: no flash clip
        a = Animator()
        a.play(clips)
        a.tick(1.0)
        a.tick(1.1)
        self.assertEqual([p.letter for p in a.poses()], ["L"])
        # No gold (the original fight.c shows no "your purse feels lighter" when the gold did not go down): it only
        # vanishes, without the coins
        e0 = self.one(derive(v0, v1, msgs(R("hit", er=mon("leprechaun"), ee=None)), "s"))
        self.assertEqual((e0["by"], e0["gone"], e0["variant"]), ("L", True, "vanish"))
        clips0, _d = build([e0])
        self.assertEqual([c.kind for c in clips0], ["fade"])             # no coin strip, no flash either
        a.play(clips0)
        a.tick(5.0)
        alphas = []
        for k in range(30):
            a.tick(5.0 + k * 0.02)
            ps = [p for p in a.poses() if p.letter == "L"]
            alphas.append(ps[0].alpha if ps else None)
            self.assertTrue(all(p.frame is None for p in ps))            # the standing image, no coins
        seen = [x for x in alphas if x is not None]
        self.assertTrue(seen[0] > 200 and seen[-1] < 60 and seen == sorted(seen, reverse=True), seen)
        self.assertIsNone(alphas[-1])                                    # not drawn once faded
        clips2, _d = build([e, e])                                       # with more clips later on the timeline
        a.play(clips2)
        a.tick(2.0)
        a.tick(2.0 + clips2[0].end + 0.01)
        self.assertNotIn(("m", (3, 5)), [c.unit for c in a.clips if c.kind == "act" and c.start <= a.t() < c.end
                                         and c is clips2[0]])

    def test_nymph_steals_item(self):
        potion = line("f", "!", look=("color", "red"))
        inv0 = (line("a", ":", n=2), potion, line("g", "?", n=2))
        v0 = view(room(at=(3, 4), N=(3, 5)), inventory=inv0)
        v1 = view(room(at=(3, 4)), inventory=(inv0[0], inv0[2]))
        self.assertIs(stolen_line(v0, v1), potion)
        e = self.one(derive(v0, v1, msgs(R("hit", er=mon("nymph"), ee=None), R("fight.stole")), "s"))
        self.assertEqual((e["variant"], e["gone"]), ("contact", True))
        self.assertIs(e["carry"], potion)
        clips, _d = build([e])
        a = Animator()
        a.play(clips)
        a.tick(1.0)
        seen = []
        for k in range(40):
            a.tick(1.0 + k * 0.015)
            for p in a.poses():
                if p.letter == "N" and p.carry is not None:
                    seen.append(p.carry)
        self.assertTrue(seen)
        self.assertTrue(all(c[2] is potion for c in seen))
        self.assertTrue(seen[-1][3])                                     # the last frame holding it fades together
        self.assertFalse(seen[0][3])
        # One item fewer in a stack also counts (one stolen from a stack)
        v2 = view(room(at=(3, 4)), inventory=(inv0[0], potion, line("g", "?", n=1)))
        self.assertEqual(stolen_line(v0, v2).letter, "g")
        # A touch that stole nothing: she is still there, using the "nothing happened" set
        e = self.one(derive(v0, view(room(at=(3, 4), N=(3, 5)), inventory=inv0),
                            msgs(R("hit", er=mon("nymph"), ee=None)), "s"))
        self.assertEqual((e["variant"], e["gone"], e.get("carry")), ("touch", False, None))

    def test_ice_monster_freezes_and_tints(self):
        """The original does not say "hits" for an ice monster, only "you are frozen": counted as one contact; the hero
        turns icy blue, no flash."""
        v0 = view(room(at=(3, 4), I=(3, 5)))
        e = self.one(derive(v0, v0, msgs(R("fight.frozen", mon=mon("ice monster"))), "s"))
        self.assertEqual((e["by"], e["hit"], e["variant"]), ("I", True, "contact"))
        clips, _d = build([e])
        self.assertEqual([c.kind for c in clips], ["act"])
        a = Animator()
        a.play(clips)
        a.tick(1.0)
        tints = []
        for k in range(40):
            a.tick(1.0 + k * 0.012)
            hero = [p for p in a.poses() if p.letter == "@"]
            tints.append(hero[0].tint if hero else None)
            self.assertFalse(hero and hero[0].flash)
        self.assertEqual([t for i, t in enumerate(tints) if t and (i == 0 or tints[i - 1] != t)], ["ice", "ice2"])

    def test_aquator_rust_or_not(self):
        v0 = view(room(at=(3, 4), A=(3, 5)))
        e = self.one(derive(v0, v0, msgs(R("hit", er=mon("aquator"), ee=None), R("rust.weaker")), "s"))
        self.assertEqual(e["variant"], "contact")
        a = Animator()
        a.play(build([e])[0])
        a.tick(1.0)
        fx = []
        for k in range(50):
            a.tick(1.0 + k * 0.012)
            hero = [p for p in a.poses() if p.letter == "@"]
            if hero and hero[0].fx:
                fx.append(hero[0].fx)
        self.assertEqual(sorted(set(fx)), [("rusted", 0), ("rusted", 1), ("rusted", 2)])
        e = self.one(derive(v0, v0, msgs(R("hit", er=mon("aquator"), ee=None), R("rust.vanish")), "s"))
        self.assertEqual(e["variant"], "touch")                          # protected armor: no special animation

    def test_special_attacks_flash_and_use_special_strip(self):
        for name, letter, msg in (("rattlesnake", "R", "bite.weaker"), ("wraith", "W", "fight.drain"),
                                  ("vampire", "V", "fight.drain")):
            v0 = view(room(at=(3, 4), **{letter: (3, 5)}), hp=12)
            v1 = view(room(at=(3, 4), **{letter: (3, 5)}), hp=9)
            e = self.one(derive(v0, v1, msgs(R("hit", er=mon(name), ee=None), R(msg)), "s"))
            self.assertEqual(e["variant"], "special", letter)
            clips, _d = build([e])
            act = next(c for c in clips if c.kind == "act")
            self.assertIn("special", act.seq.frames[0].img)
            self.assertTrue(any(c.kind == "hurt" for c in clips), letter)        # hit points lost: the target flashes
            e = self.one(derive(v0, v1, msgs(R("hit", er=mon(name), ee=None)), "s"))
            self.assertEqual(e["variant"], "light", letter)

    def test_two_attackers_each_get_their_own_following_messages(self):
        v0 = view(room(at=(3, 4), R=(3, 5), A=(3, 3)), hp=12)
        v1 = view(room(at=(3, 4), R=(3, 5), A=(3, 3)), hp=10)
        ev = [e for e in derive(v0, v1, msgs(R("hit", er=mon("aquator"), ee=None), R("rust.weaker"),
                                             R("hit", er=mon("rattlesnake"), ee=None)), "s") if e.kind == "attack"]
        self.assertEqual([(e["by"], e["variant"]) for e in ev], [("A", "contact"), ("R", "light")])


class RustTest(unittest.TestCase):
    def armor(self, letter="b", kind="chain mail", worn=True):
        return line(letter, "]", kind=kind, in_use="armor" if worn else None)

    def test_counting_rules(self):
        self.assertEqual([rust_after(n, "rust.weaker") for n in range(5)], [1, 2, 3, 3, 3])
        self.assertEqual([rust_after(n, "scr.enchant_armor") for n in range(4)], [0, 0, 1, 2])
        t = RustTracker()
        v = view(room(at=(3, 4)), inventory=(self.armor(),))
        t.update(None, v, None)
        seq = ["rust.weaker", "rust.weaker", "scr.enchant_armor", "rust.weaker", "rust.weaker", "rust.weaker"] \
            + ["scr.enchant_armor"] * 5
        got = []
        for m in seq:
            rusted = t.update(v, v, res(m))
            self.assertEqual(rusted, m == "rust.weaker")
            got.append(t.count(v.inventory[0]))
        self.assertEqual(got, [1, 2, 1, 2, 3, 3, 2, 1, 0, 0, 0])
        self.assertFalse(t.update(v, v, res("rust.vanish", "hit")))       # protected: not counted
        # Without armor these two messages are not counted against another armor
        v2 = view(room(at=(3, 4)), inventory=(self.armor(worn=False),))
        t.update(v, v2, res("rust.weaker"))
        self.assertEqual(t.count(v2.inventory[0]), 0)

    def test_follows_the_armor_through_drop_and_pickup(self):
        t = RustTracker()
        worn = view(room(at=(3, 4)), inventory=(self.armor(),))
        t.update(None, worn, None)
        t.update(worn, worn, res("rust.weaker"))
        t.update(worn, worn, res("rust.weaker"))
        off = view(room(at=(3, 4)), inventory=(self.armor(worn=False),))
        t.update(worn, off, None)
        self.assertEqual(t.count(off.inventory[0]), 2)                    # taken off but still in the pack: unchanged
        gone = view(room(at=(3, 4)), inventory=())
        t.update(off, gone, None)                                         # dropped underfoot
        self.assertEqual(t.floor, [{"pos": [3, 4], "kind": "chain mail", "n": 2}])
        away = view(room(at=(3, 7)), inventory=())
        t.update(gone, away, None)
        other = view(room(at=(3, 7)), inventory=(self.armor("c", "chain mail", worn=False),))
        t.update(away, other, None)                                       # another armor of the same kind picked up on another cell: a different one
        self.assertEqual(t.count(other.inventory[0]), 0)
        back = view(room(at=(3, 4)), inventory=other.inventory)
        t.update(other, back, None)
        both = view(room(at=(3, 4)), inventory=other.inventory + (self.armor("d", "chain mail", worn=False),))
        t.update(back, both, None)                                        # back on the spot and picked up (recognised even with a new letter)
        self.assertEqual(t.count(both.inventory[1]), 2)
        self.assertEqual(t.floor, [])
        self.assertEqual(RustTracker.from_dict(t.to_dict()).to_dict(), t.to_dict())
        down = view(room(at=(3, 4)), level=2, inventory=())
        t.update(both, down, None)
        self.assertEqual(t.floor, [])                                     # a new level: the floor records are cleared
        self.assertEqual(RustTracker.from_dict({"pack": {"b": {"kind": 3}}, "floor": [1]}).to_dict()["pack"], {})


class Base(unittest.TestCase):
    def setUp(self):
        set_language("en")
        self.dir = tempfile.mkdtemp(prefix="rogue_test_v3b_")

    def tearDown(self):
        set_language("en")
        shutil.rmtree(self.dir, ignore_errors=True)

    def session(self, seed=5, preset="modern"):
        s = Session(SaveStore(os.path.join(self.dir, "saves")), seed_fn=lambda: seed,
                    bindings=Bindings({"preset": preset}))
        s.prefs["hints"] = False
        s.press("\r")
        return s


class IconsTest(Base):
    def test_every_item_tile_has_a_32_icon(self):
        import pygame
        from frontend.render import Renderer
        pygame.init()
        r = Renderer()
        from frontend.itemicons import CHAR_ICONS, KIND_ICONS
        icons = r.a.icons
        self.assertEqual(len(icons.normal), 156 + 19)                    # 156 in icons32.png + 19 new names in icons32_traps_ui.png
        items = [n for n in CHAR_ICONS.values() if n.startswith("item_")]
        items += [n for d in KIND_ICONS.values() for n in d.values()]
        self.assertEqual(len(items), 135)
        self.assertEqual([n for n in items if not icons.has(n)], [])       # none of the game's item icon names is missing
        for name, img in icons.normal.items():
            self.assertEqual(img.get_size(), (32, 32), name)
        for kind, names in KIND_ICONS["armor"].items():
            if kind == "leather armor":
                self.assertFalse(icons.has(names + "_rust1"))              # leather armor never rusts
            else:
                self.assertTrue(all(icons.has("%s_rust%d" % (names, n)) for n in (1, 2, 3)), kind)
        self.assertEqual(r.icon("item_gold").get_size(), (32, 32))
        self.assertIsNot(r.icon("item_gold", dim=True), r.icon("item_gold"))
        self.assertEqual(r.icon("player").get_size(), (32, 32))            # not an item: the standing 32-pixel frame
        self.assertIsNone(r.icon("no such thing"))

    def test_rusty_armor_icon_and_flash_and_save(self):
        import pygame
        from frontend.render import H, Renderer, W
        pygame.init()
        s = self.session(5)
        r, c = Renderer(), pygame.Surface((W, H))
        armor = next(l for l in s.view.inventory if l.in_use == "armor")
        r.draw(c, s)
        name0 = r.item_tile(armor)
        self.assertNotIn("rust", name0)
        before = pygame.image.tobytes(c, "RGB")
        n0, d0 = len(s.game.recording.chunks), s.game.state_digest()
        for k in (1, 2, 3, 3):
            if s.rust.update(s.view, s.view, res("rust.weaker")):
                s.rust_flash = {"until": None}
            self.assertEqual(r.item_tile(armor), "%s_rust%d" % (name0, k))
        self.assertTrue(s.rust_lit())
        self.assertTrue(s.busy())
        s.tick(10.0)
        r.draw(c, s)
        lit = pygame.image.tobytes(c, "RGB")
        self.assertNotEqual(lit, before)
        s.tick(10.5)                                                        # after about 0.4 s the frame is no longer lit
        self.assertFalse(s.rust_lit())
        r.draw(c, s)
        self.assertNotEqual(pygame.image.tobytes(c, "RGB"), lit)
        s.rust.update(s.view, s.view, res("scr.enchant_armor"))
        self.assertEqual(r.item_tile(armor), name0 + "_rust2")              # an enchant armor scroll goes back one step
        self.assertEqual((len(s.game.recording.chunks), s.game.state_digest()), (n0, d0))   # frontend only
        # Kept in the save's side file; an older side file (without this entry) is rebuilt from the recording (no rust
        # in this game = 0)
        want = s.rust.to_dict()
        while s.game.waiting.kind != "command":
            s.press("\\x1b")
        s.press("S")
        s.press("y")
        self.assertEqual(s.mode, "end")
        import json
        notes = s.store.read_notes("rogue.save")
        self.assertEqual(json.loads(notes)["rust"], want)
        rec = s.store.read("rogue.save")
        s2 = Session(SaveStore(os.path.join(self.dir, "saves")), seed_fn=lambda: 1,
                     bindings=Bindings({"preset": "modern"}))
        self.assertTrue(s2.load("rogue.save"))
        self.assertEqual(s2.rust.to_dict(), want)
        d = json.loads(notes)
        del d["rust"]
        s2.store.write("rogue.save", rec)
        s2.store.write_notes("rogue.save", json.dumps(d))
        s3 = Session(SaveStore(os.path.join(self.dir, "saves")), seed_fn=lambda: 1,
                     bindings=Bindings({"preset": "modern"}))
        self.assertTrue(s3.load("rogue.save"))
        self.assertTrue(s3.rust.trivial())


class InventoryListTest(Base):
    def test_rows_fit_32_icons_and_scroll(self):
        import pygame
        from core.debug_start import DEBUG_ONLY_new_game_at_depth
        from frontend.render import H, Renderer, W
        pygame.init()
        s = self.session(5, preset="original")
        for seed in range(1, 30):
            g = DEBUG_ONLY_new_game_at_depth(seed, 5, kit=True)
            if len(g.view().inventory) >= 20:
                break
        s.start(g)
        r, c = Renderer(), pygame.Surface((W, H))
        n0 = len(s.game.recording.chunks)
        s.press("i")
        self.assertTrue(s.inv_list_open())
        r.draw(c, s)
        rows, total = s.inv_page
        self.assertGreater(total, rows)                                     # does not fit on one page
        self.assertGreaterEqual(r.INV_ROW, 34)
        picks = [(rect, a) for rect, a in s.hits if a[0] == "pick"]
        self.assertEqual(len(picks), rows)
        self.assertTrue(all(rect[3] == r.INV_ROW for rect, _a in picks))
        first = picks[0][1][1]
        n1 = len(s.game.recording.chunks)
        s.wheel(-1)                                                         # wheel down
        self.assertEqual(s.inv_scroll, 3)
        r.draw(c, s)
        self.assertNotEqual([a for _r, a in s.hits if a[0] == "pick"][0][1], first)
        s.trigger("end")
        r.draw(c, s)
        self.assertEqual(s.inv_scroll, total - rows)
        s.trigger("up")
        self.assertEqual(s.inv_scroll, total - rows - 1)
        s.trigger("home")
        self.assertEqual(s.inv_scroll, 0)
        s.trigger("pagedown")
        self.assertEqual(s.inv_scroll, min(total - rows, rows - 1))
        self.assertTrue(s.inv_list_open())
        self.assertEqual(len(s.game.recording.chunks), n1)                  # scrolling sends no keys
        self.assertEqual(n1, n0 + 1)
        s.press(" ")                                                        # closed with space as in the original
        self.assertFalse(s.inv_list_open())
        self.assertEqual(s.inv_scroll, 0)
        s.trigger("end")                                                    # without the list these keys work as usual (no scrolling, no error)


class BlindTorchTest(unittest.TestCase):
    DARK = {3: "    --------------", 4: "    |...         |", 5: "    +.@.         |", 6: "    |...         |",
            7: "    --------------"}

    def scr(self, rows):
        return [rows.get(y, "").ljust(80) for y in range(24)]

    def test_blind_leftover_floor_is_not_a_lit_room(self):
        scr = self.scr(self.DARK)
        sc = scene32.SceneCache()
        sc.update(scr, frozenset({(5, 6)}), (), None, (), {}, {"@": "player"})       # blind: only the hero's own cell is visible
        self.assertEqual(sc.torches, [])
        full = dict(self.DARK)
        full[4] = "    |............|"                                              # the first row is entirely on screen
        sc2 = scene32.SceneCache()
        sc2.update(self.scr(full), frozenset({(5, 6)}), (), None, (), {}, {"@": "player"})
        self.assertEqual(len(sc2.torches), 2)                                       # floor left far away: really a lit room
        # No longer blind and walked away, those few floor cells still on screen: the first row is not complete, no torches
        away = dict(self.DARK)
        away[5] = "    +...         |"
        away[6] = "    |...     @   |"
        sc3 = scene32.SceneCache()
        vis = {(y, x) for y in (5, 6, 7) for x in (12, 13, 14)}
        sc3.update(self.scr(away), frozenset(vis), (), None, (), {}, {"@": "player"})
        self.assertEqual(sc3.torches, [])

    def test_known_dark_room_never_gets_torches(self):
        from frontend.lights import LightState
        tiny = {3: "    -----", 4: "    |...|", 5: "    +.@.|", 6: "    |...|", 7: "    -----"}
        scr = self.scr(tiny)
        ls = LightState()
        v = SimpleNamespace(screen=scr, visible=frozenset((y, x) for y in (4, 5, 6) for x in (5, 6, 7)),
                            status=SimpleNamespace(level=1))
        ls.on_view(v)
        ls.note_room(v, (5, 6), None)                                               # not blind, only the surroundings visible: a dark room
        self.assertEqual(ls.dark, {(3, 4, 8)})
        self.assertEqual(scene32.room_above(scr, 5, 6), (3, 4, 8))
        sc = scene32.SceneCache()
        sc.update(scr, frozenset({(5, 6)}), (), None, (), {}, {"@": "player"}, dark=frozenset(ls.dark))
        self.assertEqual(sc.torches, [])
        gone = dict(tiny)
        gone[5] = "  @ +...|"                                                       # the hero left; the whole room's floor is still on screen
        sc.update(self.scr(gone), frozenset({(5, 2)}), (), None, (), {}, {"@": "player"}, dark=frozenset(ls.dark))
        self.assertEqual(sc.torches, [])
        sc.update(self.scr(gone), frozenset({(5, 2)}), (), None, (), {}, {"@": "player"}, dark=frozenset())
        self.assertEqual(len(sc.torches), 1)                                        # only misjudged when it is not known to be dark
        ls.note_room(v, (5, 6), (3, 4, 7, 8))                                       # lit later by a wand of light
        self.assertEqual(ls.dark, set())


class FadeTest(Base):
    def test_fading_unit_fades_its_ring_and_shadow_too(self):
        """When a leprechaun fades out on the spot, the red ring and the shadow under it fade along with it; the row of
        monsters on the title screen and the little figure on the "rest" button use the 32-pixel images."""
        import pygame
        from frontend.render import H, Renderer, W
        pygame.init()
        r = Renderer()
        r.draw(pygame.Surface((W, H)), self.session(3))
        w = r.world()

        class S:
            hero_face = 1
            units = None

            @staticmethod
            def hero_weapon_kind():
                return "mace"

            @staticmethod
            def hero_look():
                return "a1"
        e = w._unit_entry(S, (5, 10), "L", (0, 0), None, 0, 0.0, (5, 12))
        self.assertTrue(e.under)
        faded = []
        orig = w.art.faded

        def spy(img, alpha):
            faded.append((img, alpha))
            return orig(img, alpha)
        w.art.faded = spy
        w._blit_entries(pygame.Surface((W, H)), [e], 0, 0, None)
        self.assertEqual(faded, [])                                         # not fading: ring and shadow drawn as usual
        e.alpha = 96
        w._blit_entries(pygame.Surface((W, H)), [e], 0, 0, None)
        for img, _x, _y in e.under:
            self.assertIn((img, 96), faded)
        self.assertIn((e.img, 96), faded)
        for name in ("mon_D", "mon_B", "player"):                           # monster / hero icons: the 32-pixel images
            ic = r.icon(name)
            self.assertEqual(ic.get_size(), (32, 32))
            self.assertIs(ic, r.unit_icon(name))
        self.assertIsNotNone(r.icon("mon_D", True))


if __name__ == "__main__":
    unittest.main()
