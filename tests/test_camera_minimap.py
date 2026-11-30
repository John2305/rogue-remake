"""Camera following, dragging the view, minimap (frontend/camera.py, controls.py, render.py).

What these tests guard:
- The camera only changes "where we look": dragging the main view, clicking / dragging the minimap, F5, F6 and "Back
  to you" send no keys; playing the same keys with these mixed in gives exactly the same recording (chunks) and state
  hash as without them.
- With the camera only following the hero, the hero is in the middle of the map area (also at the map's edge); mouse
  conversion goes through the camera (the cell clicked is the cell drawn). With the hero in a lit room the camera aims
  at the room's centre (tests/test_world32_scene.py), so after "Back to you" the comparison is against "where it should
  be right now", home().
- Clicking a block of the minimap = the main view moves to the room seen in that block; F5 = look at the stairs.
- The minimap only draws what is on screen (view().screen): a blank screen cell is always background on the minimap.
"""

import os
import random
import shutil
import tempfile
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from frontend import layout as L  # noqa: E402
from frontend import palette as P  # noqa: E402
from frontend.bindings import Bindings  # noqa: E402
from frontend.camera import Camera  # noqa: E402
from frontend.i18n import set_language  # noqa: E402
from frontend.saves import SaveStore  # noqa: E402
from frontend.session import Session  # noqa: E402


def center(rect):
    x, y, w, h = rect
    return x + w // 2, y + h // 2


def home(s):
    """Where the camera should be right now: hero in a lit room = the whole room centred, otherwise the hero centred."""
    import math
    rect = s.lit_rect()
    cell = ((rect[0] + rect[2]) / 2.0, (rect[1] + rect[3]) / 2.0) if rect is not None else s.hero_pos()
    return tuple(int(math.floor(v + 0.5)) for v in s.cam.centered(cell))


class CameraMathTest(unittest.TestCase):
    def test_hero_centered_everywhere(self):
        cam = Camera()
        for hero in ((1, 0), (22, 79), (11, 40), (1, 79), (22, 0), (5, 3)):
            cam.sync(hero)
            x, y, w, h = cam.cell_rect(*hero)
            self.assertEqual((w, h), (32, 32))
            self.assertEqual((x + w // 2, y + h // 2), (L.W // 2, L.MAP_Y + L.MAP_H // 2), hero)
            self.assertEqual(cam.map_cell(x + 1, y + 1), hero)
            self.assertFalse(cam.free)

    def test_round_trip_and_outside(self):
        cam = Camera()
        cam.sync((1, 0))                                   # top-left corner: half a screen outside the map
        self.assertIsNone(cam.map_cell(10, L.MAP_Y + 5))   # pointing outside the map
        self.assertIsNone(cam.map_cell(10, L.MAP_Y - 5))   # not in the map area
        for row in range(1, 23):
            for col in range(0, 80, 7):
                r = cam.cell_rect(row, col)
                if L.inside(L.MAP_RECT, *center(r)):
                    self.assertEqual(cam.map_cell(*center(r)), (row, col))

    def test_drag_clamp_and_recenter(self):
        cam = Camera()
        cam.sync((11, 40))
        cam.look_at(-99999, -99999)
        self.assertTrue(cam.free)
        top, left, _b, _r = cam.view_cells()
        self.assertEqual((left, top), (-20.0, -5.5))      # the view's centre goes at most to the level's corner
        cam.sync((12, 41))                                 # the hero moved, but we are still looking elsewhere
        self.assertTrue(cam.free)
        self.assertTrue(cam.recenter())
        self.assertEqual(cam.pos, cam.centered((12, 41)))


class Base(unittest.TestCase):
    def setUp(self):
        set_language("en")
        self.dir = tempfile.mkdtemp(prefix="rogue_test_camera_")

    def tearDown(self):
        set_language("en")
        shutil.rmtree(self.dir, ignore_errors=True)

    def session(self, seed=5, preset="modern"):
        s = Session(SaveStore(os.path.join(self.dir, "saves")), seed_fn=lambda: seed,
                    bindings=Bindings({"preset": preset}))
        s.press("\r")
        self.assertEqual(s.mode, "play")
        return s

    def drag(self, s, x0, y0, x1, y1):
        s.click(x0, y0, "left")
        s.motion((x0 + x1) // 2, (y0 + y1) // 2, held=True)
        s.motion(x1, y1, held=True)
        s.release(x1, y1, "left")


class DragTest(Base):
    def test_drag_moves_view_sends_nothing(self):
        s = self.session()
        hero = s.hero_pos()
        n0, d0 = len(s.game.recording.chunks), s.game.state_digest()
        pos0 = s.camera().pos
        self.drag(s, 640, 300, 400, 250)
        self.assertEqual(s.cam.pos, (pos0[0] + 240, pos0[1] + 50))
        self.assertTrue(s.cam_free())
        self.assertIsNone(s.pin)                           # dragged: not "click to see info"
        self.assertEqual(len(s.game.recording.chunks), n0)
        self.assertEqual(s.game.state_digest(), d0)
        self.assertEqual(s.hero_pos(), hero)
        # After dragging, cells over there can still be clicked for info (converted through the camera)
        cell = s.cell_at(200, 200)
        if cell is not None and s.screen_char(*cell) != " ":
            s.click(200, 200, "left")
            s.release(200, 200, "left")
            self.assertEqual(s.pin, cell)

    def test_small_move_is_a_click(self):
        s = self.session()
        hero = s.hero_pos()
        x, y = center(s.cell_box(*hero))
        s.click(x, y, "left")
        s.motion(x + 3, y + 2, held=True)                   # below the dragging distance
        s.release(x + 3, y + 2, "left")
        self.assertFalse(s.cam_free())
        self.assertEqual(s.pin, hero)

    def test_recenter_ways(self):
        s = self.session()
        for how in ("esc", "f6", "button", "action"):
            self.drag(s, 640, 300, 900, 380)
            self.assertTrue(s.cam_free(), how)
            n0 = len(s.game.recording.chunks)
            if how in ("esc", "f6"):
                s.key_down(how, 0.0)
                self.assertEqual(len(s.game.recording.chunks), n0)   # Esc first returns to the hero: no menu, no keys
                self.assertEqual(s.ui, [])
            elif how == "button":
                import pygame
                from frontend.render import H, Renderer, W
                pygame.init()
                Renderer().draw(pygame.Surface((W, H)), s)
                rect = next(r for r, a in s.hits if a == ("recenter",))
                s.click(*center(rect), "left")
                self.assertEqual(len(s.game.recording.chunks), n0)
            else:
                s.trigger("x")                             # Modern keys: search once
                self.assertEqual(len(s.game.recording.chunks), n0 + 1)
            self.assertFalse(s.cam_free(), how)
            self.assertEqual(s.camera().pos, home(s), how)

    def test_minimap_click_moves_view_to_the_room_in_that_block(self):
        """The minimap's click zones are the fixed nine blocks. Clicking a block = the main view moves to the room seen
        in it (the whole room centred) and "Back to you" appears; clicking a block where nothing was seen does nothing;
        no keys are sent."""
        from frontend import zones
        s = self.session()
        ix, iy, iw, ih = L.mini_inner()
        n = L.MINI_CELL
        n0, d0, hero = len(s.game.recording.chunks), s.game.state_digest(), s.hero_pos()
        home = s.camera().pos
        seen = [z for z in ((r, c) for r in range(3) for c in range(3)) if zones.zone_info(s.view.screen, z)]
        blank = [z for z in ((r, c) for r in range(3) for c in range(3)) if z not in seen]
        self.assertIn(zones.zone_of(*hero), seen)
        self.assertTrue(blank)                                          # at the start most blocks have not been seen

        def spot(z, where=0.5):
            y0, x0, y1, x1 = zones.zone_cells(z)
            return (ix + int((x0 + (x1 - x0) * where) * n) + 1, iy + int((y0 - 1 + (y1 - y0) * where) * n) + 1)

        for z in blank:                                                 # blocks never seen: no reaction, no highlight
            s.motion(*spot(z))
            self.assertEqual(s.hover, ("minimap",))
            s.click(*spot(z), "left")
            s.release(*spot(z), "left")
            self.assertFalse(s.cam_free())
            self.assertEqual(s.camera().pos, home)
        z = zones.zone_of(*hero)
        info = zones.zone_info(s.view.screen, z)
        self.assertEqual(info["kind"], "room")
        self.drag(s, 640, 300, 900, 380)                                # first drag somewhere else
        self.assertTrue(s.cam_free())
        for where in (0.02, 0.5, 0.98):                                 # anywhere inside the block is the same (whatever the room's size)
            s.motion(*spot(z, where))
            self.assertEqual(s.hover, ("minimap", z[0], z[1]))
            s.click(*spot(z, where), "left")
            s.release(*spot(z, where), "left")
            want = s.camera().centered(info["center"])
            self.assertEqual(s.camera().pos, tuple(int(v + 0.5) if v >= 0 else -int(-v + 0.5) for v in want))
            self.assertEqual(s.ui, [])
        self.assertFalse(hasattr(s, "overview"))
        s.key_down("f6", 6.0)                                           # back to the hero
        self.assertFalse(s.cam_free())
        # F5 = "look at the stairs": nothing happens while no stairs are on screen
        if not any("%" in row for row in s.view.screen[1:23]):
            s.key_down("f5", 7.0)
            s.key_up("f5", 7.05)
            self.assertFalse(s.cam_free())
            self.assertEqual(s.camera().pos, home)
        # After the stairs have been seen (replacing a far cell of the screen the renderer sees with stairs): move to the
        # room seen in the block of the stairs
        import types
        base = s.view
        scr = list(base.screen)
        far = next(zz for zz in ((2, 2), (0, 0), (2, 0), (0, 2)) if zz != z)
        y0, x0, y1, x1 = zones.zone_cells(far)
        cy, cx = (y0 + y1) // 2, (x0 + x1) // 2
        for yy in (cy - 1, cy, cy + 1):
            scr[yy] = scr[yy][:cx - 2] + ("|.%.|" if yy == cy else "-----") + scr[yy][cx + 3:]
        v2 = types.SimpleNamespace(**{k: getattr(base, k) for k in dir(base) if not k.startswith("_")})
        v2.screen = tuple(scr)
        s.view = v2
        s._lit_cache = None
        s.key_down("f5", 8.0)
        s.key_up("f5", 8.05)
        self.assertTrue(s.cam_free())
        want = s.camera().centered(zones.zone_info(v2.screen, far)["center"])
        self.assertEqual(s.camera().pos, tuple(int(v + 0.5) if v >= 0 else -int(-v + 0.5) for v in want))
        s.key_down("esc", 9.0)                                          # Esc comes back
        s.key_up("esc", 9.05)
        self.assertFalse(s.cam_free())
        self.assertEqual(s.ui, [])
        s.view = base
        s._lit_cache = None
        self.assertEqual(len(s.game.recording.chunks), n0)
        self.assertEqual(s.game.state_digest(), d0)
        s.click(ix + 30, iy + 30, "right")                  # the cells under the minimap take no right-click menu
        self.assertEqual(s.ui, [])

    def test_zone_info_room_path_and_blank(self):
        """The nine blocks and "what was seen" in each: a room -> its bounding box and centre; only corridors -> a
        junction; nothing -> None."""
        from frontend import zones
        rows = [" " * 80 for _ in range(24)]

        def put(y, x, t):
            rows[y] = rows[y][:x] + t + rows[y][x + len(t):]

        put(2, 3, "-----")                                  # top left: a small 5x4 room
        put(3, 3, "|...|")
        put(4, 3, "|..!+")
        put(5, 3, "-----")
        put(4, 8, "######")                                 # the corridor outside the door, running into the top-middle block
        for x in range(27, 40):                             # top middle: only corridors seen, (4, 33) is a junction
            put(4, x, "#")
        put(3, 33, "#")
        put(2, 33, "#")
        put(20, 60, "K")                                    # bottom right: a detected monster (what lies underneath is unknown) does not count as seen
        scr = tuple(rows)
        self.assertEqual([zones.zone_of(1, 0), zones.zone_of(7, 26), zones.zone_of(8, 27), zones.zone_of(15, 52),
                          zones.zone_of(16, 53), zones.zone_of(22, 79)],
                         [(0, 0), (0, 0), (1, 1), (1, 1), (2, 2), (2, 2)])
        cells = set()
        for r in range(3):
            for c in range(3):
                y0, x0, y1, x1 = zones.zone_cells((r, c))
                for y in range(y0, y1 + 1):
                    for x in range(x0, x1 + 1):
                        self.assertEqual(zones.zone_of(y, x), (r, c))
                        cells.add((y, x))
        self.assertEqual(len(cells), 22 * 80)               # the nine blocks fill everything exactly
        a = zones.zone_info(scr, (0, 0))
        self.assertEqual((a["kind"], a["rect"], a["center"]), ("room", (2, 3, 5, 7), (3.5, 5.0)))
        b = zones.zone_info(scr, (0, 1))
        self.assertEqual((b["kind"], b["cell"]), ("path", (4, 33)))
        for z in ((0, 2), (1, 0), (1, 1), (1, 2), (2, 0), (2, 1), (2, 2)):
            self.assertIsNone(zones.zone_info(scr, z), z)

    def test_minimap_right_click_is_not_a_menu(self):
        s = self.session()
        ix, iy, iw, ih = L.mini_inner()
        s.click(ix + 30, iy + 30, "right")                  # the cells under the minimap take no right-click menu
        self.assertEqual(s.ui, [])

    def test_direction_prompt_click_still_picks(self):
        s = self.session(7)
        hy, hx = s.hero_pos()
        s.trigger("t")
        self.assertEqual(s.game.waiting.kind, "direction")
        s.click(*center(s.cell_box(hy, max(0, hx - 4))), "left")
        self.assertEqual(list(s.game.recording.chunks[-2:]), ["t", "h"])
        self.assertIsNone(s.drag)


class RecordingUnchangedTest(Base):
    """Playing the same keys with camera actions mixed in: exactly the same recording and state hash."""

    def play(self, with_view: bool, seed: int):
        s = self.session(seed)
        rng = random.Random(seed)
        vr = random.Random(seed + 1)
        ix, iy, iw, ih = L.mini_inner()
        for _ in range(150):
            if with_view:
                k = vr.randrange(6)
                if k == 0:
                    self.drag(s, vr.randrange(0, 1280), vr.randrange(L.MAP_Y + 80, L.MAP_Y + 352),
                              vr.randrange(0, 1280), vr.randrange(L.MAP_Y + 80, L.MAP_Y + 352))
                elif k == 1:
                    s.click(ix + vr.randrange(iw), iy + vr.randrange(ih), "left")
                    s.release(0, 0, "left")
                elif k == 2:
                    s.key_down("f5", 0.0)
                    s.key_up("f5", 0.05)
                elif k == 3:
                    s.key_down("f6", 0.0)
            t = rng.choice("wasdqezcx")
            s.key_down(t, 0.0)
            s.key_up(t, 0.05)
            if s.more_active:
                s.trigger("space")
            if s.game.over:
                break
        s.ui = []
        return list(s.game.recording.chunks), s.game.state_digest()

    def test_same_recording_and_digest(self):
        for seed in (5, 11):
            self.assertEqual(self.play(False, seed), self.play(True, seed), seed)


class MinimapTest(Base):
    def test_only_screen_content(self):
        import pygame
        from frontend.render import Renderer
        pygame.init()
        s = self.session(9)
        rng = random.Random(1)
        for _ in range(80):
            s.trigger(rng.choice("wasdqezc"))
            if s.more_active:
                s.trigger("space")
        v = s.view
        surf = Renderer().minimap_surface(v.screen, v.visible, v.standout)
        bg = P.rgb(P.BG)
        hero = s.hero_pos()
        n = L.MINI_CELL
        for y in range(1, 23):
            for x in range(80):
                if v.screen[y][x] != " ":
                    continue
                if hero is not None and abs(y - hero[0]) + abs(x - hero[1]) == 1:
                    continue                               # the hero's cross reaches 1 pixel into the edge of the neighbouring cell
                for dy in range(n):
                    for dx in range(n):
                        self.assertEqual(tuple(surf.get_at((x * n + dx, (y - 1) * n + dy)))[:3], bg,
                                         (y, x))

    def test_old_settings_file_with_removed_items(self):
        """Older settings files with the removed "map_view" / "overview" entries and keys bound to F5: ignored when read,
        no error."""
        import json
        from frontend.settings import Settings
        d = os.path.join(self.dir, "ud_old")
        st = Settings(d)
        st.general["map_view"] = "full"
        st.general["overview"] = "standard"
        st.keys_chosen = True
        st.save()
        with open(st.path, encoding="utf-8") as f:
            raw = json.load(f)
        for preset in raw.get("keys", {}).get("custom", {}).values():
            if isinstance(preset, dict):
                preset["fullmap"] = ["f9"]
        with open(st.path, "w", encoding="utf-8") as f:
            json.dump(raw, f)
        st2 = Settings(d)
        self.assertNotIn("map_view", st2.general)
        self.assertNotIn("overview", st2.general)
        s = Session(SaveStore(os.path.join(self.dir, "saves_old")), seed_fn=lambda: 5,
                    bindings=Bindings(st2.keys), settings=st2)
        s.press("n")
        self.assertTrue(s.minimap_shown())
        s.key_down("f9", 0.0)
        s.key_up("f9", 0.05)
        self.assertEqual(s.ui, [])


class RenderTest(Base):
    def test_minimap_hover_and_dragged_camera_draw(self):
        """The minimap with a block hovered (that block lit) and the camera dragged beyond the map can both be drawn."""
        import pygame
        from frontend.render import H, Renderer, W
        pygame.init()
        s = self.session(5)
        s.prefs["hints"] = False
        r = Renderer()
        c = pygame.Surface((W, H))
        r.draw(c, s)
        before = pygame.image.tobytes(c.subsurface(pygame.Rect(L.MINI_RECT)).copy(), "RGB")
        from frontend import zones
        z = zones.zone_of(*s.hero_pos())
        s.hover = ("minimap", z[0], z[1])
        r.draw(c, s)
        self.assertNotEqual(pygame.image.tobytes(c.subsurface(pygame.Rect(L.MINI_RECT)).copy(), "RGB"), before)
        s.hover = None
        self.drag(s, 640, 300, 1100, 460)                 # camera dragged beyond the map can still be drawn
        r.draw(c, s)


if __name__ == "__main__":
    unittest.main()
