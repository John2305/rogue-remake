"""32-pixel drawing, strip registration, decorative light, the camera centring on what is visible, clicking the
minimap.

What these tests guard:
- Presentation only: playing the same keys with minimap clicks, dragging, different animation speeds, ticking and
  drawing every frame mixed in gives exactly the same recording (chunks) and state hash; light orb records are only
  display data, kept in the save's side file, and older saves (without them) load as usual.
- Registration: the registered strips are all present, their files exist and frame counts match; a registration with
  KEYS32, three attack tiers and anchors not at the strip's bottom edge is merged directly.
- Light reveals nothing: torches hang only in lit rooms seen in full that have "remembered floor" under the wall or
  contain the hero; dark rooms have none; the lantern's warm light only falls on cells visible right now; the camera
  only looks at terrain visible right now.
- Camera: in a lit room the whole room is centred and the camera stays still while the hero walks; in corridors / dark
  rooms the hero is centred; switching targets is a smooth, continuous transition; with animations off it jumps; when
  a wand of light lights a dark room the camera follows the light's timing to centre the whole room.
"""

import os
import random
import shutil
import sys
import tempfile
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from frontend import animdata as AD  # noqa: E402
from frontend import anim32  # noqa: E402
from frontend import layout as L  # noqa: E402
from frontend import lights as LT  # noqa: E402
from frontend import scene32  # noqa: E402
from frontend.bindings import Bindings  # noqa: E402
from frontend.camera import Camera  # noqa: E402
from frontend.i18n import set_language  # noqa: E402
from frontend.saves import SaveStore  # noqa: E402
from frontend.session import Session  # noqa: E402
from frontend.tiers import tiers  # noqa: E402

anim32.load_all()
ANIM_DIR = os.path.join(ROOT, "frontend", "assets", "anim32")


def screen_of(rows: dict) -> list:
    """{screen row: text} -> a fake 24-row screen."""
    return [rows.get(y, "").ljust(80) for y in range(24)]


class FakeView:
    def __init__(self, rows, visible, level=1):
        self.screen = screen_of(rows)
        self.visible = frozenset(visible)
        self.standout = ()

        class St:
            pass
        self.status = St()
        self.status.level = level


LIT_ROOM = {3: "    ---------+----", 4: "    |............|", 5: "    +.....@......|", 6: "    |............|",
            7: "    --------------"}


def room_cells(top, left, bottom, right):
    return {(y, x) for y in range(top, bottom + 1) for x in range(left, right + 1)}


# ---------------------------------------------------------------- registration
class RegistryTest(unittest.TestCase):
    def test_round1_art_is_registered(self):
        for w in ("mace", "two handed sword", "short bow"):
            self.assertEqual(AD.hero_unit("a1", w), "a1", w)
            self.assertIsNotNone(AD.stand("a1", w))
            self.assertTrue(AD.seq("a1", "walk", w).loop)
        self.assertEqual(AD.seq("a1", "attack", "mace").hits, (3,))
        self.assertEqual(AD.seq("a1", "shoot", "arrow").launch, 3)        # the attack strip with a bow = shooting
        self.assertIs(AD.seq("a1", "attack", "short bow"), AD.LUNGE)      # hitting in melee with a bow: the placeholder lunge
        self.assertEqual(AD.hero_unit("c3", "two handed sword"), "c3")
        self.assertEqual(AD.seq("c3", "attack", "two handed sword").hits, (3,))
        self.assertEqual(AD.seq("D", "attack").hits, (1, 3, 5))
        self.assertTrue(AD.seq("D", "fire").long)
        self.assertTrue(AD.stand("D", "coiled").loop)
        self.assertEqual(AD.stand("D", "walk").frames[0].img, "D_walk:0")  # after moving, standing = frame 0 of walking
        self.assertEqual(AD.stand("M", "coiled").frames[0].img, "M_idle:0")   # the medusa has a drawn idle
        self.assertEqual(AD.seq("M", "attack").hits, (1, 3))

    def test_all_art_registered_and_never_a_wrong_weapon(self):
        """Both looks x ten weapon poses and all 26 monsters have 32-pixel images; when what is in hand has no image of
        its own the empty-handed image is used, never a weapon other than the one in hand; only a look that does not
        exist falls back to the placeholder unit."""
        holds = {None: "", "mace": "_mace", "long sword": "_sword", "two handed sword": "_sword2h",
                 "short bow": "_bow", "dagger": "_dagger", "spear": "_spear", "dart": "_dart",
                 "shuriken": "_shuriken", "arrow": "_arrow"}
        for look, pre in (("a1", "hero"), ("c3", "c3")):
            for w, suffix in holds.items():
                self.assertEqual(AD.hero_unit(look, w), look, (look, w))
                self.assertEqual(AD.stand(look, w).frames[0].img, "%s_walk%s:0" % (pre, suffix))
                self.assertTrue(AD.seq(look, "walk", w).loop)
                if w != "short bow":
                    self.assertEqual(AD.seq(look, "attack", w).frames[0].img, "%s_attack%s:0" % (pre, suffix))
            self.assertIs(AD.seq(look, "attack", "short bow"), AD.LUNGE)      # hitting in melee with a bow: bow still in hand, a lunge
            self.assertEqual(AD.seq(look, "shoot", "arrow").frames[0].img, pre + "_attack_bow:0")
            for odd in ("wand of light", "potion"):                           # not a weapon in hand: the empty-handed image
                self.assertEqual(AD.hero_unit(look, odd), look)
                self.assertEqual(AD.stand(look, odd).frames[0].img, pre + "_walk:0")
                self.assertEqual(AD.seq(look, "attack", odd).frames[0].img, pre + "_attack:0")
            for kind in ("dart", "dagger", "shuriken", "spear", "arrow"):
                self.assertEqual(AD.seq(look, "throw", kind).frames[0].img, "%s_throw_%s:0" % (pre, kind))
            self.assertEqual(AD.seq(look, "throw", "potion").frames[0].img, pre + "_throw:0")
            self.assertEqual(AD.seq(look, "rusted").frames[0].img, pre + "_rusted:0")
            self.assertEqual(AD.seq(look, "zap").frames[0].img, pre + "_zap:1")
        self.assertEqual(AD.hero_unit("nobody", "mace"), "hero")              # no such look: the placeholder unit
        for letter in "ABCDEFGHIJKLMNOPQRSTUVWXYZ":
            self.assertIsNotNone(AD.stand(letter, "coiled"), letter)
            self.assertIsNotNone(AD.stand(letter, "walk"), letter)
            self.assertIsNot(AD.seq(letter, "attack", "light"), AD.LUNGE, letter)
            if letter != "F":                                                 # the venus flytrap does not walk
                self.assertIsNot(AD.seq(letter, "walk"), AD.WALK, letter)
        self.assertEqual(AD.UNITS["B"]["shadow"], "fly")                      # the only fliers are bat, kestrel, griffin
        self.assertEqual(AD.UNITS["K"]["shadow"], "fly")
        self.assertEqual(AD.UNITS["G"]["shadow"], "flyl")
        self.assertEqual({u for u, m in AD.UNITS.items() if m.get("shadow", "").startswith("fly")}, {"B", "K", "G"})
        self.assertEqual(AD.SHEETS["D_melee"], (133, 88, 66, 88))             # the later dragon strip replaces the same-named earlier one
        self.assertEqual(AD.SHEETS["D_fire"], (177, 95, 66, 95))
        self.assertEqual(AD.SHEETS["hero_attack_bow"][0], 43)                 # the arrow is no longer drawn after release
        self.assertEqual(AD.STATES["A_attack_contact"], ("", "", "rust", "rust2", "rust3"))
        self.assertEqual(AD.TARGET_FX["rust2"], ("rusted", 1))

    def test_sheet_files_match_registration(self):
        import pygame
        pygame.init()
        used = set()
        for sq in list(AD.SEQS.values()) + list(AD.STAND.values()):
            for f in sq.frames:
                ref = AD.sheet_ref(f.img)
                if ref is not None:
                    used.add(ref)
        self.assertGreater(len(used), 50)
        sizes = {}
        for name, idx in sorted(used):
            self.assertIn(name, AD.SHEETS, name)
            if name not in sizes:
                sizes[name] = pygame.image.load(os.path.join(ANIM_DIR, name + ".png")).get_size()
            w, h, ax, ay = AD.SHEETS[name]
            self.assertEqual(sizes[name][1], h, name)
            self.assertEqual(sizes[name][0] % w, 0, name)
            self.assertLess(idx, sizes[name][0] // w, (name, idx))
            self.assertTrue(0 <= ax <= w and 0 < ay <= h, name)

    def test_round2_style_registration(self):
        """A registration with KEYS32, three attack tiers, an idle and anchor y smaller than the strip's height merges
        directly into the tables."""
        F, S = AD.Frame, AD.Seq
        saved = (dict(AD.SEQS), dict(AD.STAND), dict(AD.SHEETS), dict(AD.UNITS))
        try:
            for d in (AD.SEQS, AD.STAND):                 # these two letters have images now: remove them first, as if not drawn yet
                for k in [k for k in d if k[0] in "QR" or (k[0] == "stand" and k[1] in "QR")]:
                    del d[k]
            AD._DERIVED.clear()
            sheets = {"Q_idle": (36, 47, 13, 47), "Q_walk": (41, 47, 14, 47), "Q_attack_miss": (59, 61, 22, 60),
                      "Q_attack_light": (59, 61, 22, 61), "Q_attack_heavy": (68, 69, 19, 68)}
            seqs = {"Q_idle": S((F(520, "Q_idle:0"), F(520, "Q_idle:1")), loop=True, mirror=True),
                    "Q_walk": S(tuple(F(170, "Q_walk:%d" % i) for i in range(4)), loop=True, mirror=True),
                    "Q_attack_miss": S(tuple(F(100, "Q_attack_miss:%d" % i) for i in range(4)), mirror=True),
                    "Q_attack_light": S(tuple(F(100, "Q_attack_light:%d" % i) for i in range(4)), hits=(2,),
                                        mirror=True),
                    "Q_attack_heavy": S(tuple(F(100, "Q_attack_heavy:%d" % i) for i in range(5)), hits=(3,),
                                        mirror=True)}
            keys = {("Q", "idle", None): "Q_idle", ("Q", "walk", None): "Q_walk",
                    ("Q", "attack", "miss"): "Q_attack_miss", ("Q", "attack", "light"): "Q_attack_light",
                    ("Q", "attack", None): "Q_attack_light", ("Q", "attack", "heavy"): "Q_attack_heavy"}
            done = AD.register(sheets, seqs, keys, {"Q": {"shadow": "l", "big": False}})
            self.assertIn(("stand", "Q", None), done)
            self.assertIs(AD.stand("Q", "coiled"), seqs["Q_idle"])        # a drawn idle
            self.assertIs(AD.stand("Q", "walk"), seqs["Q_idle"])
            for tier in AD.TIERS:
                self.assertIs(AD.seq("Q", "attack", tier), seqs["Q_attack_" + tier])
            self.assertIs(AD.seq("Q", "attack", "contact"), seqs["Q_attack_light"])   # no such tier: falls back to the one without a variant
            self.assertEqual(AD.SHEETS["Q_attack_heavy"], (68, 69, 19, 68))           # anchor y differs from the strip's height
            # without KEYS32, strips are recognised by name
            AD.register({"R_walk": (30, 30, 15, 30)}, {"R_walk": S((F(100, "R_walk:0"),), loop=True)})
            self.assertEqual(AD.stand("R", "coiled").frames[0].img, "R_walk:0")
            self.assertEqual(AD.key_of("hero_attack_sword2h"), ("hero", "attack", "sword2h"))
            self.assertEqual(AD.key_of("D_coiled"), ("D", "coiled", None))
            self.assertIsNone(AD.key_of("readme"))
        finally:
            for d, old in zip((AD.SEQS, AD.STAND, AD.SHEETS, AD.UNITS), saved):
                d.clear()
                d.update(old)
            AD._DERIVED.clear()

    def test_tiers_examples(self):
        """Examples of attack tiers."""
        self.assertEqual(tiers(5, [("T", True)]), ["light"])
        self.assertEqual(tiers(13, [("T", True)]), ["heavy"])
        self.assertEqual(tiers(12, [("T", True)]), ["light"])
        self.assertEqual(tiers(7, [("H", True)]), ["heavy"])
        self.assertEqual(tiers(20, [("T", True), ("H", True)]), ["heavy", "light"])
        self.assertEqual(tiers(3, [("I", True), ("H", True)]), ["contact", "light"])
        self.assertEqual(tiers(1, [("H", True)], died=True), ["heavy"])
        self.assertEqual(tiers(30, [("D", True)], other_damage=True), ["light"])
        self.assertEqual(tiers(0, [("H", False), ("B", True)]), ["miss", "light"])


# ---------------------------------------------------------------- screen -> what to draw
class SceneTest(unittest.TestCase):
    def test_wall_kinds_from_screen(self):
        scr = screen_of(LIT_ROOM)
        k = scene32.wall_kind
        self.assertEqual(k(scr, 3, 4), "NW")
        self.assertEqual(k(scr, 3, 17), "NE")
        self.assertEqual(k(scr, 7, 4), "SW")
        self.assertEqual(k(scr, 7, 17), "SE")
        self.assertEqual(k(scr, 3, 9), "N")
        self.assertEqual(k(scr, 7, 9), "S")
        self.assertEqual(k(scr, 4, 4), "W")
        self.assertEqual(k(scr, 6, 17), "E")
        self.assertEqual(k(scr, 3, 13), "N")              # a door in the upper wall
        self.assertEqual(k(scr, 5, 4), "W")               # a door in the left wall

    def test_dark_room_walls_stay_readable(self):
        """Dark room: after walking away the floor is erased from the screen, and the remaining walls are still
        recognised by their corners / memory; walls nothing can be inferred for are drawn flat-topped."""
        rows = {3: "    --------------", 4: "    |            |", 5: "    |", 7: "       -----"}
        scr = screen_of(rows)
        self.assertEqual(scene32.wall_kind(scr, 3, 9), "N")               # found the corner along the wall
        self.assertEqual(scene32.wall_kind(scr, 4, 4), "W")
        self.assertEqual(scene32.wall_kind(scr, 4, 17), "E")
        self.assertIsNone(scene32.wall_kind(scr, 7, 9))                   # a lone piece of horizontal wall: direction unknown
        sc = scene32.SceneCache()
        memo = {(7, 9): "S"}                                              # seen clearly before: remembered
        sc.update(scr, frozenset(), (), None, (), memo, {})
        self.assertTrue(sc.desc[(7, 9)][0].startswith("S_"))
        self.assertTrue(sc.desc[(7, 8)][0].startswith("flat_"))
        self.assertEqual(sc.torches, [])

    def test_door_seen_from_corridor(self):
        scr = screen_of({5: "  ###+"})
        self.assertEqual(scene32.wall_kind(scr, 5, 5), "W")               # corridor on the left: the room is on the right

    def test_lit_room_rect_and_torches(self):
        room = room_cells(3, 4, 7, 17)
        v = FakeView(LIT_ROOM, room)
        rect = scene32.lit_room(v)
        self.assertEqual(rect, (3, 4, 7, 17))
        sc = scene32.SceneCache()
        self.assertTrue(sc.update(v.screen, v.visible, (), rect, (), {}, {"@": "player"}))
        self.assertEqual({d[1] for d in sc.desc.values()}, {"lit"})
        self.assertEqual(sc.dims, [])
        ts = [(y, x) for y, x, mem in sc.torches]
        self.assertEqual(len(ts), 2)
        self.assertTrue(all(y == 3 and v.screen[y][x] == "-" for y, x in ts))
        self.assertTrue(all(not mem for _y, _x, mem in sc.torches))
        self.assertEqual([t.ch for t in sc.things], ["@"])
        self.assertFalse(sc.update(v.screen, v.visible, (), rect, (), {}, {"@": "player"}))   # unchanged: no redraw
        self.assertEqual(sc.dirty, [])
        # A room lit by a wand of light: cold light, no torches
        sc.update(v.screen, v.visible, (), rect, (rect,), {}, {"@": "player"})
        self.assertEqual(sc.torches, [])
        self.assertEqual({d[1] for d in sc.desc.values()}, {"orb"})

    def test_remembered_lit_room_keeps_torches_dark_room_has_none(self):
        rows = dict(LIT_ROOM)
        rows[5] = "   @+............|"                                       # the hero in the corridor outside the door
        hero = (5, 3)
        vis = {(y, x) for y in (4, 5, 6) for x in (2, 3, 4)}
        v = FakeView(rows, vis)
        self.assertIsNone(scene32.lit_room(v))                             # only the surroundings are visible: hero centred
        sc = scene32.SceneCache()
        sc.update(v.screen, v.visible, (), None, (), {}, {"@": "player"})
        self.assertEqual(len(sc.torches), 2)
        self.assertTrue(all(mem for _y, _x, mem in sc.torches))            # a remembered room: still flames
        self.assertEqual(sc.desc[(4, 9)][1], "mem")
        self.assertEqual(sc.desc[(5, 4)][1], "dim")                        # the door is right next to the hero: lit by the lantern
        self.assertTrue(set(sc.dims) <= vis)
        # Dark room: the screen only has the floor around the hero, the rest of the floor was erased
        dark = {3: "    --------------", 4: "    |...         |", 5: "    +.@.         |", 6: "    |...         |",
                7: "    --------------"}
        v2 = FakeView(dark, {(y, x) for y in (4, 5, 6) for x in (5, 6, 7)})
        self.assertIsNone(scene32.lit_room(v2))
        sc2 = scene32.SceneCache()
        sc2.update(v2.screen, v2.visible, (), None, (), {}, {"@": "player"})
        self.assertEqual(sc2.torches, [])
        self.assertEqual({sc2.desc[c][1] for c in v2.visible if c in sc2.desc}, {"dim"})
        self.assertEqual({d[1] for c, d in sc2.desc.items() if c not in v2.visible}, {"mem"})
        self.assertEqual(set(sc2.dims), {c for c in v2.visible if v2.screen[c[0]][c[1]] != " "})
        self.assertEqual(hero, (5, 3))

    def test_torch_slots(self):
        self.assertEqual(scene32.torch_slots(10, 15), [13])
        self.assertEqual(len(scene32.torch_slots(0, 24)), 4)               # the widest room (23 cells inside)
        for left, right in ((0, 5), (3, 20), (10, 34)):
            xs = scene32.torch_slots(left, right)
            self.assertTrue(all(left < x < right for x in xs))
            self.assertEqual(len(set(xs)), len(xs))


# ---------------------------------------------------------------- camera
class CameraRuleTest(unittest.TestCase):
    def test_room_focus_and_tween_is_continuous(self):
        cam = Camera()
        cam.sync((5, 3))
        self.assertEqual(cam.pos, cam.centered((5, 3)))
        focus = (5.0, 10.5)
        cam.plan = {"dur": 0.36, "ease": "outcubic"}
        cam.sync((5, 4), focus=focus)                       # stepping into the doorway: the target becomes the whole room
        self.assertTrue(cam.moving())
        self.assertEqual(cam.pos, cam.centered(focus))      # not ticked yet: counts as arrived
        cam.tick(10.0)
        cam.sync((5, 4), focus=focus)
        self.assertEqual(cam.pos, cam.centered((5, 3)))     # the transition starts from the actual position a moment ago
        xs = []
        t = 10.0
        while cam.moving() and t < 11.0:
            t += 1 / 60
            cam.tick(t)
            cam.sync((5, 5), focus=focus)                   # the hero keeps walking in the room: the target is unchanged
            xs.append(cam.pos[0])
        self.assertEqual(cam.pos, cam.centered(focus))
        self.assertTrue(0.3 < t - 10.0 < 0.45)
        self.assertTrue(all(b >= a for a, b in zip(xs, xs[1:])))            # always moving one way, no bounce
        self.assertLess(max(b - a for a, b in zip(xs, xs[1:])), 60)         # no frame jumps far
        cam.sync((5, 9), focus=focus)
        self.assertEqual(cam.pos, cam.centered(focus))      # walking in the room: the camera stays

    def test_retarget_midway_and_off(self):
        cam = Camera()
        cam.sync((5, 3))
        cam.tick(1.0)
        cam.sync((5, 4), focus=(5.0, 20.0))
        cam.tick(1.0)
        cam.tick(1.1)
        cam.sync((5, 4), focus=(5.0, 20.0))
        mid = cam.pos
        self.assertNotIn(mid, (cam.centered((5, 3)), cam.centered((5.0, 20.0))))
        cam.sync((5, 3))                                    # walking out again halfway: continues from the current position, no jump
        cam.tick(1.1)
        cam.sync((5, 3))
        self.assertEqual(cam.pos, mid)
        cam.tick(2.0)
        cam.sync((5, 3))
        self.assertEqual(cam.pos, cam.centered((5, 3)))
        self.assertFalse(cam.moving())
        off = Camera()
        off.smooth = False                                  # animations "off": no transition, straight there
        off.sync((5, 3))
        off.sync((5, 4), focus=(5.0, 20.0))
        self.assertFalse(off.moving())
        self.assertEqual(off.pos, off.centered((5.0, 20.0)))

    def test_drag_and_recenter_use_the_rule(self):
        cam = Camera()
        focus = (5.0, 20.0)
        cam.sync((5, 10), focus=focus)
        cam.look_at(0, 0)
        self.assertTrue(cam.free)
        cam.sync((5, 11), focus=focus)
        self.assertEqual(cam.pos, (0, 0))
        self.assertTrue(cam.recenter())
        cam.sync((5, 11), focus=focus)
        self.assertEqual(cam.pos, cam.centered(focus))
        self.assertFalse(cam.moving())


# ---------------------------------------------------------------- the whole frontend
class Base(unittest.TestCase):
    def setUp(self):
        set_language("en")
        self.dir = tempfile.mkdtemp(prefix="rogue_test_v3_")

    def tearDown(self):
        set_language("en")
        shutil.rmtree(self.dir, ignore_errors=True)

    def session(self, seed=5, anim="normal", look="a1"):
        s = Session(SaveStore(os.path.join(self.dir, "saves")), seed_fn=lambda: seed,
                    bindings=Bindings({"preset": "modern"}))
        s.prefs["anim"] = anim
        s.prefs["hints"] = False
        s.prefs["hero_look"] = look
        s.press("\r")
        self.assertEqual(s.mode, "play")
        return s

    def dark_room_wand(self, anim="normal"):
        """A fixed scene in a dark room with a wand of light in the pack (the debug-start game of
        tools/dark_room_scene.py). Returns (session, None)."""
        from dark_room_scene import dark_room_session
        s = Session(SaveStore(os.path.join(self.dir, "saves")), seed_fn=lambda: 4321,
                    bindings=Bindings({"preset": "original"}))
        s.prefs["anim"] = anim
        dark_room_session(s)
        return s, None

    def zap_light(self, s, w):
        from dark_room_scene import zap_light
        zap_light(s)


class HeroLookRowTest(Base):
    def test_locked_looks_shown_but_not_clickable(self):
        """The "hero look" line of the General settings page shows four names side by side; d1, d2 are dimmed with "(not
        available)" and clicking them does not change the settings; clicking a1, c3 selects them."""
        import pygame
        from frontend import layout as L
        from frontend.render import H, Renderer, W
        pygame.init()
        for lang in ("zh", "en"):
            set_language(lang)
            s = self.session(5)
            s.open_settings()
            st = s.ui[-1]
            st.row = st.rows().index(("hero_look",))
            r, c = Renderer(), pygame.Surface((W, H))
            r.draw(c, s)
            looks = {a[3]: rect for rect, a in s.hits if a[:2] == ("settings", "look")}
            self.assertEqual(set(looks), {"a1", "c3"})              # d1, d2 have no clickable area
            row = next(rect for rect, a in s.hits if a[:2] == ("settings", "row") and st.rows()[a[2]] == ("hero_look",))
            for rect in looks.values():
                self.assertTrue(L.inside(row, rect[0] + 2, rect[1] + 2))
                self.assertLessEqual(rect[0] + rect[2], W - 24)       # the line fits
            noops = [rect for rect, a in s.hits if a == ("noop",) and rect[1] == looks["a1"][1]]
            self.assertEqual(len(noops), 2)                          # d1, d2 cover this line: clicking does nothing
            for rect in noops:
                self.assertLessEqual(rect[0] + rect[2], W - 24)
                s.click(rect[0] + rect[2] // 2, rect[1] + rect[3] // 2, "left")
                self.assertEqual(st.gen.get("hero_look", "a1"), "a1")
                self.assertFalse(st.dirty)
            x, y, w, h = looks["c3"]
            s.click(x + w // 2, y + h // 2, "left")
            self.assertEqual(st.gen["hero_look"], "c3")
            r.draw(c, s)
            self.assertNotIn(st.gen["hero_look"], ("d1", "d2"))


class RenderTest(Base):
    def test_native_32_draw_and_placeholders(self):
        import pygame
        from frontend.render import H, Renderer, W
        pygame.init()
        r, c = Renderer(), pygame.Surface((W, H))
        s = self.session(3)
        s.tick(1.0)
        r.draw(c, s)
        w32 = r.world32
        self.assertEqual(s.camera().cs, 32)
        hero = [e for e in w32.entries if e.hero]
        self.assertEqual(len(hero), 1)
        self.assertGreater(hero[0].img.get_height(), 40)                    # a1 with a mace: a 32-pixel image taller than one cell
        self.assertTrue(hero[0].under)                                      # cell marker and shadow underneath
        hy, hx = s.hero_pos()
        self.assertEqual(hero[0].x + 17, hx * 32 + 16)                      # anchor x on the cell's middle line
        self.assertEqual(hero[0].y + 51, hy * 32)                           # anchor y on the cell's bottom edge
        self.assertIn(LT.TORCH_MS, s.ambient_periods)                       # the lit starting room has torches
        # An unknown look (old settings file, hand edits): drawn as a1
        a1_img = hero[0].img
        s.prefs["hero_look"] = "nobody"
        r.draw(c, s)
        hero = [e for e in w32.entries if e.hero][0]
        self.assertIs(hero.img, a1_img)
        # Changing the look or what is in hand: always 32-pixel images; empty-handed image when not holding a weapon
        s.prefs["hero_look"] = "c3"
        s.hero_weapon_kind = lambda: "two handed sword"
        r.draw(c, s)
        self.assertEqual([e for e in w32.entries if e.hero][0].img.get_height(), 69)
        s.prefs["hero_look"] = "a1"
        s.hero_weapon_kind = lambda: "long sword"
        r.draw(c, s)
        self.assertEqual([e for e in w32.entries if e.hero][0].img.get_size(), AD.SHEETS["hero_walk_sword"][:2])
        s.hero_weapon_kind = lambda: "potion"
        r.draw(c, s)
        self.assertEqual([e for e in w32.entries if e.hero][0].img.get_size(), AD.SHEETS["hero_walk"][:2])

    def test_units_have_markers_and_dim_ones_are_placeholders(self):
        import pygame
        from frontend.render import H, Renderer, W
        pygame.init()
        r = Renderer()
        r.draw(pygame.Surface((W, H)), self.session(3))
        w32 = r.world32

        class S:                                              # only these are used
            hero_face = 1
            units = None

            @staticmethod
            def hero_weapon_kind():
                return "mace"

            @staticmethod
            def hero_look():
                return "a1"
        for letter, corners in (("D", True), ("M", True), ("T", True), ("B", False), ("S", False), ("G", True)):
            e = w32._unit_entry(S, (5, 10), letter, (0, 0), None, 0, 0.0, (5, 12))
            self.assertEqual(e.corners, corners, letter)                    # big creatures: four yellow corners on the cell
            self.assertTrue(e.under, letter)                                # all have a cell marker and a shadow
        dim = w32._unit_entry(S, (5, 10), "T", (0, 0), None, 0, 0.0, (5, 12), dim=True)
        lit = w32._unit_entry(S, (5, 10), "T", (0, 0), None, 0, 0.0, (5, 12))
        self.assertEqual(dim.img.get_size(), lit.img.get_size())            # a remembered monster: the same 32-pixel image, dimmed
        self.assertIsNot(dim.img, lit.img)
        self.assertFalse(dim.under)                                         # no ring and shadow underneath
        self.assertEqual((dim.x, dim.y), (lit.x, lit.y))
        d = w32._unit_entry(S, (5, 10), "D", (0, 0), None, 0, 0.0, (5, 12))
        self.assertEqual(d.img.get_size(), (75, 72))                        # not moved yet: coiled
        self.assertEqual(d.y + 72, 5 * 32)                                  # anchor on the cell's bottom edge
        self.assertTrue(d.corners)

    def test_cached_base_matches_fresh_draw(self):
        """The base image cached per cell: the picture after dozens of steps is pixel-identical to one drawn from scratch
        by a brand-new renderer."""
        import pygame
        from frontend.render import H, Renderer, W
        pygame.init()
        s = self.session(7, anim="off")
        r, c = Renderer(), pygame.Surface((W, H))
        rng = random.Random(1)
        for i in range(120):
            s.trigger(rng.choice("wasd"))
            while s.more_active:
                s.trigger("space")
            if s.game.over:
                break
            r.draw(c, s)
            if i % 20 == 19:
                c2 = pygame.Surface((W, H))
                Renderer().draw(c2, s)
                self.assertEqual(pygame.image.tobytes(c, "RGB"), pygame.image.tobytes(c2, "RGB"), i)


class InvariantTest(Base):
    def play(self, seed, anim, extras: bool):
        import pygame
        from frontend.render import H, Renderer, W
        pygame.init()
        s = self.session(seed, anim)
        rng = random.Random(seed)
        vr = random.Random(seed + 1)
        r, c = (Renderer(), pygame.Surface((W, H))) if extras else (None, None)
        t = 1.0
        ix, iy, _iw, _ih = L.mini_inner()
        for _ in range(140):
            if s.game.over or s.mode != "play":
                break
            if extras:
                k = vr.randrange(8)
                if k == 0:
                    s.click(ix + 5, iy + 5, "left")             # clicking the minimap: the main view moves to that block (no keys)
                    s.release(ix + 5, iy + 5, "left")
                    r.draw(c, s)
                    s.click(600, L.MAP_Y + 100, "left")         # another click on the map: info about this cell (no keys)
                    s.release(600, L.MAP_Y + 100, "left")
                elif k == 1:
                    s.key_down("f5", t)
                    s.key_up("f5", t + 0.01)
                    r.draw(c, s)
                    s.key_down("f5", t)
                    s.key_up("f5", t + 0.01)
                elif k == 2:
                    s.click(640, 300, "left")
                    s.motion(700, 320, held=True)
                    s.motion(800, 360, held=True)
                    s.release(800, 360, "left")
                for _f in range(vr.randrange(4)):
                    t += 1 / 60
                    s.tick(t)
                    r.draw(c, s)
            s.trigger(rng.choice("wasdx"))
            while s.more_active:
                s.trigger("space")
        return list(s.game.recording.chunks), s.game.state_digest()

    def test_same_recording_with_view_fx(self):
        base = self.play(11, "normal", False)
        self.assertGreater(len(base[0]), 60)
        for anim in ("normal", "fast", "off"):
            self.assertEqual(self.play(11, anim, True), base, anim)


class DoorTransitionTest(Base):
    def test_walking_through_a_door_pans_smoothly(self):
        """Walking in and out of a lit room by holding a key at normal speed: the camera moves smoothly between "hero
        centred" and "whole room centred" with positions continuous frame by frame; each step's slide during the
        transition is as usual (together with the walking schedule)."""
        found = 0
        for seed in (3, 5, 7, 2, 11):
            s = self.session(seed)
            rng = random.Random(seed)
            t = 1.0
            for _ in range(500):
                if s.game.over or found >= 2:
                    break
                while s.more_active:
                    s.trigger("space")
                lit0 = s.lit_rect()
                s.anim.skip()
                k = rng.choice("wasd")
                s.key_down(k, t)
                s.key_up(k, t + 0.01)
                if (lit0 is None) == (s.lit_rect() is None) or s.more_active:
                    t += 1.0
                    s.tick(t)
                    self.assertFalse(s.cam.moving())
                    continue
                self.assertTrue(s.cam.moving(), (seed, lit0, s.lit_rect()))
                self.assertTrue(s.busy())                           # app.py ticks on time and paces frames
                self.assertTrue(s.fx_due())
                s.tick(t + 0.02)
                pos = [s.camera().pos]
                tt = t + 0.02
                while s.cam.moving() and tt < t + 2.0:
                    tt += 1 / 60
                    s.tick(tt)
                    pos.append(s.camera().pos)
                self.assertTrue(0.25 < tt - t < 0.6, tt - t)        # CAM_ROOM_MS is about 360 ms
                jump = max(abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in zip(pos, pos[1:]))
                self.assertLess(jump, 80, pos)                      # no frame jumps far
                rect = s.lit_rect()
                cell = ((rect[0] + rect[2]) / 2.0, (rect[1] + rect[3]) / 2.0) if rect else s.hero_pos()
                self.assertEqual(pos[-1], tuple(int(v + 0.5) if v >= 0 else -int(-v + 0.5)
                                                for v in s.cam.centered(cell)))
                found += 1
                t = tt + 1.0
        self.assertGreaterEqual(found, 2)


class LightWandTest(Base):
    def test_wand_lights_room_orb_camera_and_save(self):
        import pygame
        from core import replay
        from frontend.render import H, Renderer, W
        pygame.init()
        s, w = self.dark_room_wand()
        self.assertIsNone(s.lit_rect())                                     # dark room: only the surroundings are visible
        hero = s.hero_pos()
        s.tick(5.0)
        s.tick(5.9)                                                         # the step that came here has finished sliding
        self.assertEqual(s.camera().pos, s.cam.centered(hero))              # hero centred
        r, c = Renderer(), pygame.Surface((W, H))
        r.draw(c, s)
        self.assertEqual(s.ambient_periods, ())                             # no torches in a dark room
        n0 = len(s.game.recording.chunks)
        self.zap_light(s, w)
        rect = s.lit_rect()
        self.assertIsNotNone(rect)
        self.assertEqual(len(s.lights.orbs), 1)
        orb = s.lights.orbs[0]
        self.assertEqual(tuple(orb["rect"]), rect)
        self.assertFalse(orb["torch"])
        x0, y0, x1, y1 = LT.room_px(rect)
        self.assertTrue(x0 < orb["pos"][0] < x1 and y0 < orb["pos"][1] < y1)
        kinds = [cl.kind for cl in s.anim.clips]
        self.assertIn("orb", kinds)
        self.assertIn("spread", kinds)
        # Camera: still before the ring starts, then moving slowly to centre the whole room; positions continuous
        focus = ((rect[0] + rect[2]) / 2.0, (rect[1] + rect[3]) / 2.0)
        goal = tuple(int(v + 0.5) if v >= 0 else -int(-v + 0.5) for v in s.cam.centered(focus))
        s.tick(6.0)
        start = s.camera().pos
        self.assertEqual(start, s.cam.centered(hero))
        sp = next(cl for cl in s.anim.clips if cl.kind == "spread")
        t, pos, phases = 6.0, [start], []
        while t < 6.0 + 3.0:
            t += 1 / 60
            s.tick(t)
            pos.append(s.camera().pos)
            lf = s.anim.light()
            phases.append(lf["phase"] if lf else None)
            r.draw(c, s)
        self.assertEqual([p for i, p in enumerate(phases) if p and (i == 0 or phases[i - 1] != p)],
                         ["wait", "fly", "bloom", "spread"])
        self.assertEqual(pos[int(sp.start * 60) - 1], start)                # the camera did not move before the ring started
        self.assertEqual(pos[-1], goal)
        self.assertFalse(s.cam.moving())
        step = max(abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in zip(pos, pos[1:]))
        self.assertLess(step, 40)                                           # no frame jumps far
        self.assertIn(LT.LIGHT_ORB_PHASE_MS, s.ambient_periods)             # the orb stays in the air
        self.assertNotIn(LT.TORCH_MS, s.ambient_periods)                    # a room lit by the wand gets no torches
        # Frontend only: the recording only gained these three original keys and replays identically
        self.assertEqual(list(s.game.recording.chunks[n0:]), ["z", "h", s.game.recording.chunks[-1]])
        self.assertEqual(replay(s.game.recording).state_digest(), s.game.state_digest())
        # The orb is kept in the save's side file and is still there after loading; an older side file (without it) loads as usual
        s.press("S")
        s.press("y")
        self.assertEqual(s.mode, "end")
        store = s.store
        notes = store.read_notes("rogue.save")
        self.assertIn('"lights"', notes)
        s2 = Session(SaveStore(os.path.join(self.dir, "saves")), seed_fn=lambda: 1,
                     bindings=Bindings({"preset": "original"}))
        s2.store = store
        self.assertTrue(s2.load("rogue.save"))
        self.assertEqual(s2.lights.orbs, [orb])
        self.assertEqual(s2.lit_rect(), rect)
        s3 = Session(SaveStore(os.path.join(self.dir, "saves")), seed_fn=lambda: 1,
                     bindings=Bindings({"preset": "original"}))
        s3._lights_restore('{"version": 2, "notes": {}}')
        self.assertEqual(s3.lights.orbs, [])

    def test_wand_with_animation_off(self):
        s, w = self.dark_room_wand(anim="off")
        self.zap_light(s, w)
        rect = s.lit_rect()
        self.assertEqual(s.anim.clips, [])
        self.assertEqual(len(s.lights.orbs), 1)
        self.assertFalse(s.cam.moving())                                    # no transition: straight there
        focus = ((rect[0] + rect[2]) / 2.0, (rect[1] + rect[3]) / 2.0)
        self.assertEqual(s.camera().pos, tuple(int(v + 0.5) if v >= 0 else -int(-v + 0.5) for v in s.cam.centered(focus)))
        self.assertEqual(s.ambient_ms(), 0.0)
        self.assertIsNone(s.ambient_stamp(3.0))                             # no timed redraws for ambient animation

    def test_orbs_clear_on_new_level_and_bad_data(self):
        ls = LT.LightState()

        class V:
            class status:
                level = 3
        ls.on_view(V)
        ls.add_orb((3, 4, 7, 17), was_lit=False)
        self.assertEqual(ls.cold_rects(), ((3, 4, 7, 17),))
        d = ls.to_dict()
        self.assertEqual(LT.LightState.from_dict(d).orbs, ls.orbs)
        V.status.level = 4
        ls.on_view(V)
        self.assertEqual(ls.orbs, [])                                       # gone after a new level
        self.assertEqual(LT.LightState.from_dict({"orbs": [{"rect": "x"}, 5, {"rect": [1, 2, 3], "pos": [1, 2]}]}).orbs,
                         [])
        self.assertEqual(LT.LightState.from_dict(None).orbs, [])

    def test_wand_plan_numbers(self):
        """The reference room: 21x9 cells including walls, the hero 7 cells left of and 2 cells below the room's centre."""
        rect = (1, 12, 9, 32)
        plan = LT.wand_plan((7, 15), 1, rect)
        self.assertEqual(plan["orb"], (22 * 32 + 16, 4 * 32 + 16 - 56))
        self.assertEqual(plan["c"][1], plan["orb"][1] + 30)
        self.assertTrue(360 <= plan["spread_ms"] <= 700)
        self.assertTrue(200 <= plan["fly_ms"] <= 320)
        self.assertEqual(LT.light_fly_ms(221), 270)
        self.assertEqual(LT.light_spread_ms(393), 650)


if __name__ == "__main__":
    unittest.main()
