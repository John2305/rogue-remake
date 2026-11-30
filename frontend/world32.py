"""Drawing the map at 32 pixels per cell.

What is drawn comes only from the player's screen (PlayerView.screen), the cells visible right now (visible), standout
cells (standout), plus the light orbs the frontend remembers (lights.LightState). Light is decoration on top: it never
means that far-away things are hard to see, and it reveals nothing beyond the screen.

The order within a frame (everything is drawn through the camera straight onto the map area of the canvas):
1. Terrain base: one off-screen image of the whole level (2560x704), cached per cell, redrawing only changed cells
   (scene32.SceneCache); each frame blits the visible part.
   The 32-pixel environment tiles are in frontend/assets/world32/ (four-facade walls and their shadows, doors
   (including ones whose direction cannot be told), stairs, checkerboard floor, corridors, five lighting states);
   traps are drawn with 32-pixel icons like items.
2. The lantern's warm light: the ring of visible cells in dark rooms / corridors turns warm, darkening in steps with
   distance from the lantern (mask fx32_lantern.png).
3. Torches (upper walls of lit rooms): two additive glows on the wall and the floor plus the flame, a 6-frame loop,
   each torch out of step; the cold light on the floor under a light orb. Glows are drawn only inside the room's
   rectangle (walls included).
4. Things on screen, row by row from the top: items, traps, monsters, the hero. Units use the 32-pixel strips
   registered in animdata, with a cell marker and a shadow underneath, and may be larger than a cell (all 26 monsters
   and the hero have images, checked by frontend/artcheck.py; anything missing is simply not drawn). When a big image
   covers something in a neighbouring cell, that thing shows through half-transparent in its own cell. Units in an
   animation are drawn with the image and offset the animation gives.
5. Defeated monsters dissolving, projectiles, the wand of light's orb and spreading ring (outside the ring things still
   look as before the zap).

Caching: environment tiles, strip frames, flipped / silhouette / translucent copies, the base image, the lantern's warm
layer and the picture before the ring spreads are only recomputed when they change; each frame only blits.
"""

from __future__ import annotations

import json
import math
import os

import pygame

from . import animdata as AD
from . import layout as L
from . import lights as LT
from . import mapview
from . import palette as P
from .camera import _px
from .itemicons import CHAR_ICONS
from .scene32 import SceneCache, lit_room

T = 32
MAP_W, MAP_H = L.MAP_COLS * T, L.MAP_ROWS * T
HERE = os.path.dirname(os.path.abspath(__file__))
WORLD32_DIR = os.path.join(HERE, "assets", "world32")
ANIM_DIR = os.path.join(HERE, "assets", "anim32")
SEE_THROUGH = 150                   # opacity of things showing through under a big image


def _conv(s):
    """With a window, convert to the window's pixel format (faster blits); without one (tests) leave as is."""
    if pygame.display.get_surface() is None:
        return s
    try:
        return s.convert_alpha()
    except pygame.error:
        return s


class Art32:
    """The 32-pixel assets: environment tiles (five lighting states), small light pieces, strip frames."""

    def __init__(self) -> None:
        with open(os.path.join(WORLD32_DIR, "env32.json"), encoding="utf-8") as f:
            meta = json.load(f)
        with open(os.path.join(WORLD32_DIR, "fx32.json"), encoding="utf-8") as f:
            fx = json.load(f)
        cols = meta["cols"]
        self.states = tuple(meta["states"])
        self.envs: dict = {}
        for st in self.states:
            sheet = _conv(pygame.image.load(os.path.join(WORLD32_DIR, "env32_%s.png" % st)))
            d = {}
            for k, name in enumerate(meta["names"]):
                d[name] = sheet.subsurface(((k % cols) * T, (k // cols) * T, T, T))
            for r in range(4):                          # vertical walls whose direction cannot be told: the flat-topped wall turned 90 degrees
                for c in range(4):
                    d["vflat_%d_%d" % (r, c)] = pygame.transform.rotate(d["flat_%d_%d" % (c, r)], 90)
            self.envs[st] = d
        # Doors whose direction cannot be told (one horizontal, one vertical, five lighting states; one row each, one column per state)
        with open(os.path.join(WORLD32_DIR, "env32_doors.json"), encoding="utf-8") as f:
            dm = json.load(f)
        doors = _conv(pygame.image.load(os.path.join(WORLD32_DIR, "env32_doors.png")))
        for ri, name in enumerate(dm["rows"]):
            for ci, st in enumerate(dm["cols"]):
                if st in self.envs:
                    self.envs[st][name] = doors.subsurface((ci * T, ri * T, T, T))

        def strip(name, w, h=None, alpha=True):
            img = pygame.image.load(os.path.join(WORLD32_DIR, name))
            img = _conv(img) if alpha else (img.convert() if pygame.display.get_surface() is not None else img)
            h = h or img.get_height()
            return [img.subsurface((i * w, 0, w, h)) for i in range(img.get_width() // w)]

        self.edges = dict(zip(fx["edges"], strip("fx32_edges.png", T)))
        fl = strip("fx32_flames.png", T)
        self.flames, self.flame_mem = fl[:fx["flames"]["frames"]], fl[fx["flames"]["mem"]]
        self.glow = {k: strip("fx32_glow_%s.png" % k, fx["glow_" + k][0], alpha=False) for k in ("wall", "floor", "orb")}
        self.glow_size = {k: tuple(fx["glow_" + k]) for k in ("wall", "floor", "orb")}
        ob = strip("fx32_orb.png", fx["orb"]["size"])
        self.orb, self.orb_small, self.orb_c = ob[:3], ob[fx["orb"]["small"]], fx["orb"]["center"]
        self.lantern = _conv(pygame.image.load(os.path.join(WORLD32_DIR, "fx32_lantern.png")))
        self.shadows = dict(zip(fx["shadows"], strip("fx32_shadows.png", T)))
        self.markers = dict(zip(fx["markers"], strip("fx32_markers.png", T)))
        # Small marks popping up above heads (question mark, two exclamation marks; 16x16 each)
        with open(os.path.join(WORLD32_DIR, "fx32_marks.json"), encoding="utf-8") as f:
            mk = json.load(f)
        self.marks = dict(zip(mk["names"], strip("fx32_marks.png", mk["cell"])))
        self._sheets: dict = {}
        self._flip: dict = {}
        self._dimmed: dict = {}
        self._fade: dict = {}
        self._dither: dict = {}

    def env(self, name: str, state: str):
        d = self.envs.get(state) or self.envs["lit"]
        return d.get(name)

    def sheet(self, name: str, idx: int):
        """Frame idx of the strip frontend/assets/anim32/<name>.png -> (image, anchor x, anchor y); None when missing."""
        if name not in self._sheets:
            frames = None
            spec = AD.SHEETS.get(name)
            if spec is not None:
                try:
                    img = _conv(pygame.image.load(os.path.join(ANIM_DIR, name + ".png")))
                    w, h = spec[0], spec[1]
                    frames = [img.subsurface((i * w, 0, w, min(h, img.get_height())))
                              for i in range(img.get_width() // w)]
                except (OSError, pygame.error, ValueError):
                    frames = None
            self._sheets[name] = (frames, spec)
        frames, spec = self._sheets[name]
        if not frames or not (0 <= idx < len(frames)):
            return None
        return frames[idx], spec[2], spec[3]

    def dimmed(self, img):
        """How this image looks when "only remembered" (the same algorithm as dimmed item icons)."""
        d = self._dimmed.get(img)
        if d is None:
            from .assets import dim_surface
            d = self._dimmed[img] = dim_surface(img)
        return d

    def flipped(self, img):
        f = self._flip.get(img)
        if f is None:
            f = self._flip[img] = pygame.transform.flip(img, True, False)
        return f

    def faded(self, img, alpha: int):
        key = (img, alpha)
        f = self._fade.get(key)
        if f is None:
            if len(self._fade) > 600:
                self._fade.clear()
            f = img.copy()
            f.fill((255, 255, 255, alpha), special_flags=pygame.BLEND_RGBA_MULT)
            self._fade[key] = f
        return f

    ICE = (150, 215, 255)

    def tinted(self, img, state: str):
        """An ice monster touched the hero: blend the whole image toward icy blue ("ice" 80% / "ice2" 42%; very dark
        pixels, the outline, stay). Cached per image."""
        key = (img, state)
        t = self._fade.get(key)
        if t is None:
            k = 0.80 if state == "ice" else 0.42
            t = img.copy()
            for y in range(t.get_height()):
                for x in range(t.get_width()):
                    r, g, b, a = t.get_at((x, y))
                    if a and (r + g + b) > 110:
                        t.set_at((x, y), (int(r + (self.ICE[0] - r) * k), int(g + (self.ICE[1] - g) * k),
                                          int(b + (self.ICE[2] - b) * k), a))
            self._fade[key] = t
        return t

    def rotated(self, img, angle: int):
        """Projectiles turn in the direction they fly (weapon icons have the hilt at the bottom left and the point at the
        top right). Cached per image and angle."""
        if not angle:
            return img
        key = (img, "rot", angle)
        r = self._fade.get(key)
        if r is None:
            r = self._fade[key] = pygame.transform.rotate(img, angle)
        return r

    def dither(self, kind: str, w: int, h: int):
        """Dither masks (white, opacity 0 / 255): half = pixels with (x + y) even are transparent; quarter = pixels with
        both x and y even are transparent. Blitted onto an image with BLEND_RGBA_MULT, they punch holes at those pixels."""
        key = (kind, w, h)
        m = self._dither.get(key)
        if m is None:
            if len(self._dither) > 12:
                self._dither.clear()
            cell = pygame.Surface((2, 2), pygame.SRCALPHA)
            cell.fill((255, 255, 255, 255))
            cell.set_at((0, 0), (255, 255, 255, 0))
            if kind == "half":
                cell.set_at((1, 1), (255, 255, 255, 0))
            m = pygame.Surface((w, h), pygame.SRCALPHA)
            m.blit(cell, (0, 0))
            n = 2
            while n < max(w, h):                        # doubling until it covers everything
                m.blit(m, (n, 0), (0, 0, n, n))
                m.blit(m, (0, n), (0, 0, 2 * n, n))
                n *= 2
            self._dither[key] = m
        return m


class Entry:
    """One thing to draw: img blitted at map pixel (x, y); cell = its cell by the rules; big = a big image reaching
    beyond its cell."""

    __slots__ = ("row", "layer", "img", "x", "y", "cell", "big", "under", "flash", "trail", "alpha", "hero", "box",
                 "corners", "face")

    def __init__(self, cell, img, x, y, layer=1) -> None:
        self.cell, self.img, self.x, self.y, self.layer = cell, img, x, y, layer
        self.row = cell[0]
        self.big = False
        self.under = ()                 # drawn underneath: [(image, x, y)] (cell marker, shadow)
        self.flash = False
        self.trail = ()
        self.alpha = None
        self.hero = False
        self.box = False                # standout (detected): a conspicuous frame is drawn first
        self.corners = False
        self.face = 1                   # which way it is drawn facing (1 right / -1 left)


class World32:
    def __init__(self, renderer) -> None:
        self.r = renderer
        self.art = Art32()
        self.scene = SceneCache()
        self.base = pygame.Surface((MAP_W, MAP_H))
        self.base.fill(P.rgb(P.BG))
        self.tag = None
        self._warm = None               # (key, warm layer, top-left map pixel)
        self._warm_masked = None        # (key, masked warm layer)
        self._pre = None                # (key, this room's picture before the ring spreads, half dithered, three-quarters dithered)
        self._ring = None
        self.ambient: set = set()       # which constantly moving things were drawn this frame (their periods, ms)
        self.entries: list = []         # what was drawn in the last frame (for tests)
        from . import anim32
        anim32.load_all()

    # ================================================================ entry point
    def draw(self, c, s, screen, visible, standout, fx: bool = True, marks=()) -> None:
        r, art = self.r, self.art
        cam = s.camera()
        lights = getattr(s, "lights", None) or _NO_LIGHTS
        a = getattr(s, "anim", None) if fx else None
        tag = (id(lights), getattr(getattr(s.view, "status", None), "level", None))
        if tag != self.tag:
            self.tag = tag
            self.scene.reset()
            self.base.fill(P.rgb(P.BG))
            self._warm = self._warm_masked = self._pre = None
        scene = self.scene
        lit = s.lit_rect() if hasattr(s, "lit_rect") else lit_room(s.view)
        scene.update(screen, visible, standout, lit, lights.cold_rects(), lights.walls, CHAR_ICONS,
                     dark=frozenset(getattr(lights, "dark", ())))
        if scene.dirty:
            bg = P.rgb(P.BG)
            for (y, x) in scene.dirty:
                px, py = x * T, (y - 1) * T
                self.base.fill(bg, (px, py, T, T))
                d = scene.desc.get((y, x))
                if d is not None:
                    self.cell(self.base, px, py, d)
        self.ambient = set()
        amb = s.ambient_ms() if hasattr(s, "ambient_ms") else 0.0
        shx, shy = a.shake() if a is not None else (0, 0)
        ox, oy = cam.origin()
        ox, oy = ox + shx, oy + shy
        clip = c.get_clip()
        mrect = pygame.Rect(L.MAP_RECT)
        c.set_clip(mrect)
        r.draw_outside(c, cam)
        src = pygame.Rect(-ox, L.MAP_Y - oy, L.W, L.MAP_H).clip(self.base.get_rect())
        if src.w and src.h:
            c.blit(self.base, (ox + src.x, oy + src.y), src)
        poses = a.poses() if a is not None else []
        hero = s.hero_pos()
        hero_px = self._hero_px(hero, poses)
        lf = a.light() if a is not None else None
        self._lantern(c, s, scene, hero_px, ox, oy)
        self._torches(c, scene, amb, ox, oy, mrect)
        self._orb_glow(c, scene, lights, lf, amb, ox, oy, mrect)
        entries = self._entries(s, scene, poses, hero, amb, screen)
        self._blit_entries(c, entries, ox, oy, mrect)
        if fx and a is not None:
            self._deaths(c, s, a, ox, oy)
            self._missiles(c, a, ox, oy)
        if lf is not None:
            self._light_fx(c, s, lf, entries, ox, oy, mrect)
        self._orbs(c, scene, lights, lf, amb, ox, oy, screen)
        if marks:
            self._detect(c, marks, ox, oy)
        if a is not None and a.marks:
            self._marks(c, a, entries, ox, oy)
        c.set_clip(clip)
        self.entries = entries
        s.ambient_periods = tuple(sorted(self.ambient))

    # ================================================================ terrain
    def cell(self, surf, px: int, py: int, d, state: str | None = None) -> None:
        """Draw one cell's terrain: base tile + what lies on top (wall shadows, the dark edge of corridors, stairs,
        torch holders, glyphs)."""
        art = self.art
        base, st, over = d
        st = state or st
        mem = st == "mem"
        if base is not None:
            img = art.env(base, st)
            if img is not None:
                surf.blit(img, (px, py))
        for o in over:
            if isinstance(o, tuple):
                if o[0] == "torch":
                    surf.blit(art.env("torch", "mem" if (o[1] == "mem" or mem) else "lit"), (px, py))
                elif o[0] == "glyph":
                    self.r.a.font.draw(surf, o[1], px + 10, py + 6, P.DIM[P.TEXT] if mem else P.TEXT)
            elif o == "stairs":
                surf.blit(art.env("stairs", st), (px, py))
            else:
                surf.blit(art.edges[o], (px, py))

    # ================================================================ light
    @staticmethod
    def _hero_px(hero, poses):
        """Where the hero is drawn right now (map pixels, the cell's top-left corner + the animation offset); None when
        there is no hero on screen."""
        if hero is None:
            return None
        x, y = hero[1] * T, (hero[0] - 1) * T
        for p in poses:
            if p.letter == "@":
                return (_px(p.cell[1] * T + p.ox), _px((p.cell[0] - 1) * T + p.oy))
        return (x, y)

    def _lantern(self, c, s, scene, hero_px, ox, oy, surf_origin=None) -> None:
        """The lantern's warm light: only on cells visible right now that are not in a lit room (the original's visible
        ring around the hero), darkening outward in steps."""
        dims = scene.dims
        if not dims or hero_px is None:
            return
        key = (id(scene), scene.key if surf_origin is None else None, tuple(dims))
        w = self._warm if surf_origin is None else None
        if w is None or w[0] != key:
            y0, x0 = min(d[0] for d in dims), min(d[1] for d in dims)
            y1, x1 = max(d[0] for d in dims), max(d[1] for d in dims)
            layer = pygame.Surface(((x1 - x0 + 1) * T, (y1 - y0 + 1) * T), pygame.SRCALPHA)
            for (y, x) in dims:
                d = scene.desc.get((y, x))
                if d is not None:
                    self.cell(layer, (x - x0) * T, (y - y0) * T, d, "warm")
            w = (key, layer, (x0 * T, (y0 - 1) * T))
            if surf_origin is None:
                self._warm = w
                self._warm_masked = None
        face = getattr(s, "hero_face", 1)
        lx = hero_px[0] + (LT.LANTERN_AT[0] if face >= 0 else T - LT.LANTERN_AT[0])
        ly = hero_px[1] + LT.LANTERN_AT[1]
        mk = (key, lx, ly)
        m = self._warm_masked if surf_origin is None else None
        if m is None or m[0] != mk:
            masked = w[1].copy()
            n = self.art.lantern.get_width()
            masked.blit(self.art.lantern, (lx - w[2][0] - n // 2, ly - w[2][1] - n // 2),
                        special_flags=pygame.BLEND_RGBA_MULT)
            m = (mk, masked)
            if surf_origin is None:
                self._warm_masked = m
        c.blit(m[1], (ox + w[2][0], oy + w[2][1]))

    def _torches(self, c, scene, amb, ox, oy, mrect) -> None:
        art = self.art
        if not scene.torches:
            return
        t = int(amb // LT.TORCH_MS)
        lit = [(i, y, x) for i, (y, x, mem) in enumerate(scene.torches) if not mem]
        if lit and scene.lit_rect is not None:
            x0, y0, x1, y1 = LT.room_px(scene.lit_rect)
            c.set_clip(pygame.Rect(ox + x0, oy + y0, x1 - x0, y1 - y0).clip(mrect))
            gw, gf = art.glow["wall"], art.glow["floor"]
            for i, y, x in lit:
                lvl = LT.TORCH_LEVELS[(t + i * 2) % 6]
                px, py = ox + x * T, oy + (y - 1) * T
                if -140 < px < L.W + 140:
                    c.blit(gw[lvl], (px + 16 - 36, py + 12 - 36), special_flags=pygame.BLEND_RGB_ADD)
                    c.blit(gf[lvl], (px + 16 - 66, py + T - 6), special_flags=pygame.BLEND_RGB_ADD)
            c.set_clip(mrect)
        if lit:
            self.ambient.add(LT.TORCH_MS)
        for i, (y, x, mem) in enumerate(scene.torches):
            px, py = ox + x * T, oy + (y - 1) * T
            if -T < px < L.W:
                c.blit(art.flame_mem if mem else art.flames[(t + i) % 3], (px, py))

    def _orb_glow(self, c, scene, lights, lf, amb, ox, oy, mrect) -> None:
        """The cold light on the floor under a light orb: only while the room is visible right now, and only inside the
        room's rectangle."""
        for o in lights.orbs:
            rect = tuple(o["rect"])
            if scene.lit_rect is None or tuple(scene.lit_rect) != rect:
                continue
            if lf is not None and tuple(lf["rect"]) == rect and lf["phase"] != "spread":
                continue                                    # the orb has not arrived yet
            ph = int(amb // LT.LIGHT_ORB_PHASE_MS)
            x0, y0, x1, y1 = LT.room_px(rect)
            c.set_clip(pygame.Rect(ox + x0, oy + y0, x1 - x0, y1 - y0).clip(mrect))
            gw, gh = self.art.glow_size["orb"]
            c.blit(self.art.glow["orb"][(1, 2, 0)[ph % 3]], (ox + o["pos"][0] - gw // 2, oy + o["pos"][1] - gh // 2 + 22),
                   special_flags=pygame.BLEND_RGB_ADD)
            c.set_clip(mrect)
            self.ambient.add(LT.LIGHT_ORB_PHASE_MS)

    def _orbs(self, c, scene, lights, lf, amb, ox, oy, screen) -> None:
        """The light orb itself: bobbing gently with its rays growing and shrinking while the room is visible right now;
        a still small ball when only remembered."""
        art = self.art
        k = art.orb_c
        for o in lights.orbs:
            rect = tuple(o["rect"])
            if lf is not None and tuple(lf["rect"]) == rect:
                continue                                    # playing: drawn by _light_fx
            px, py = o["pos"]
            if scene.lit_rect is not None and tuple(scene.lit_rect) == rect:
                ph = int(amb // LT.LIGHT_ORB_PHASE_MS)
                c.blit(art.orb[ph % 3], (ox + px - k, oy + py + LT.ORB_BOB[ph % 4] - k))
            else:
                row = screen[py // T + 1] if 0 <= py // T + 1 < len(screen) else ""
                if px // T < len(row) and row[px // T] != " ":
                    c.blit(art.orb_small, (ox + px - k, oy + py - k))

    # ================================================================ things on screen
    def unit_meta(self, unit: str, img) -> dict:
        m = AD.UNITS.get(unit)
        if m is None:
            w = img.get_width()
            m = {"shadow": "m" if w <= 44 else ("l" if w <= 64 else "xl"), "big": w > 64}
        return m

    def stand_image(self, unit: str, pose, amb: float):
        """This unit's standing 32-pixel image -> (image, anchor x, anchor y); None when it has none. A looping idle takes
        its frame from the ambient clock."""
        st = AD.stand(unit, pose)
        if st is None:
            return None
        if st.loop and len(st.frames) > 1:
            self.ambient.add(min(f.ms for f in st.frames))
        f = st.frame_at(amb) or st.frames[0]
        ref = AD.sheet_ref(f.img)
        return self.art.sheet(*ref) if ref is not None else None

    def item_img(self, name, dim: bool = False):
        """The image of an item / trap / projectile on the map: the native 32-pixel icon (frontend/assets/icons32/);
        None when there is no such name."""
        if not name:
            return None
        return self.r.a.icons.get(name, dim)

    def _unit_entry(self, s, cell, letter, off, frame, face, amb, hero, was=None, dim=False, tint=None):
        """An Entry for the hero / a monster: frame = this frame of the animation (None = standing); off = offset from
        the cell (pixels). tint: the whole image tinted icy blue ("ice" / "ice2", an ice monster touched the hero)."""
        art = self.art
        chars = CHAR_ICONS
        y, x = cell
        cx, cy = x * T + off[0], (y - 1) * T + off[1]
        is_hero = letter == "@"
        if is_hero:
            unit = AD.hero_unit(getattr(s, "hero_look", lambda: None)(), s.hero_weapon_kind())
            pose = s.hero_weapon_kind()
        else:
            unit = letter
            moved = s.units.moved(cell) if getattr(s, "units", None) is not None else None
            pose = "walk" if moved else "coiled"
        got = None
        ref = frame.img if frame is not None else None
        if ref == "was" and was is not None:
            img = self.item_img(chars.get(was, ""))
            if img is not None:
                return Entry(cell, img, _px(cx), _px(cy))
        else:
            sr = AD.sheet_ref(ref)
            if sr is not None and not dim:
                got = art.sheet(*sr)
        if got is None and not dim:
            got = self.stand_image(unit, pose, amb)
        if got is None and dim:
            # Only remembered (not visible right now): the first standing frame of the 32-pixel image, dimmed and still,
            # without the ring and shadow underneath
            st = AD.stand(unit, pose)
            sr = AD.sheet_ref(st.frames[0].img) if st is not None else None
            g0 = art.sheet(*sr) if sr is not None else None
            if g0 is not None:
                img, ax, ay = g0
                if hero is not None and hero[1] < x:
                    img = art.flipped(img)
                    ax = img.get_width() - ax
                e = Entry(cell, art.dimmed(img), _px(cx + T // 2 - ax), _px(cy + T - ay))
                e.hero = is_hero
                return e
        if got is None:                                     # no 32-pixel image (artcheck reports it): not drawn
            return None
        img, ax, ay = got
        if face == 0:
            if is_hero:
                face = getattr(s, "hero_face", 1)
            else:
                face = -1 if (hero is not None and hero[1] < x) else 1
        if face < 0:
            img = art.flipped(img)
            ax = img.get_width() - ax
        if tint is not None:
            img = art.tinted(img, tint)
        e = Entry(cell, img, _px(cx + T // 2 - ax), _px(cy + T - ay))
        e.hero = is_hero
        e.face = -1 if face < 0 else 1
        meta = self.unit_meta(unit, img)
        e.big = img.get_width() > T + 4 or img.get_height() > T + 4
        bx, by = _px(cx), _px(cy)
        team = meta.get("team") or ("hero" if is_hero else "mon")
        under = [(art.markers[team], bx, by)]
        sh = art.shadows.get(meta.get("shadow", "m"))
        if sh is not None:
            under.append((sh, bx, by))
        e.under = under
        e.corners = bool(meta.get("big"))
        return e

    def _entries(self, s, scene, poses, hero, amb, screen, static_only: bool = False) -> list:
        art = self.art
        chars = CHAR_ICONS
        hide = set()
        if not static_only:
            for p in poses:
                y, x = p.cell
                if 1 <= y < len(screen) and 0 <= x < len(screen[y]) and screen[y][x] == p.letter:
                    hide.add((y, x))
        out = []
        for th in scene.things:
            c = (th.y, th.x)
            ch = th.ch
            name = chars.get(ch)
            if name is None:
                continue
            px, py = th.x * T, (th.y - 1) * T
            if ch == "@" or "A" <= ch <= "Z":
                if c in hide:
                    if th.so:
                        e = Entry(c, None, px, py, 0)
                        e.box = True
                        out.append(e)
                    continue
                if static_only and ch == "@":
                    continue
                # Only remembered (not visible right now and not detected): drawn dimmed; detected ones (standout) are
                # drawn normally with a frame
                e = self._unit_entry(s, c, ch, (0, 0), None, 0, amb, hero, dim=th.dim and not th.so)
                if e is None:
                    continue
                e.box = th.so
                out.append(e)
            else:
                # Items on the floor: held and then dropped / thrown ones as the player knows them, never-held ones with
                # their type's generic icon
                img = self.item_img(self.r.floor_icon(s, th.y, th.x, ch), th.dim and not th.so)
                if img is None:
                    continue
                e = Entry(c, img, px, py, 0)
                e.box = th.so
                if not th.dim and ch in mapview.ITEM_LIKE:
                    e.under = [(art.shadows["item"], px, py)]
                out.append(e)
        if not static_only:
            for p in poses:
                e = self._unit_entry(s, p.cell, p.letter, (p.ox, p.oy), p.frame, -1 if p.mirror else p.face, amb, hero,
                                     was=p.was, tint=p.tint)
                if e is None:
                    continue
                e.flash = p.flash > 0
                if p.alpha is not None:
                    e.alpha = max(0, min(255, p.alpha // 16 * 16))
                if p.top:
                    e.layer = 2
                if p.trail:
                    e.trail = [(_px(tx - p.ox), _px(ty - p.oy), al) for tx, ty, al in p.trail]
                out.append(e)
                fx_x, fx_y = _px(p.cell[1] * T + p.ox), _px((p.cell[0] - 1) * T + p.oy)
                if p.fx is not None and p.letter == "@":
                    # An effect drawn over the hero (the armor rusting): that frame of this look's strip, anchored at the
                    # hero's cell
                    unit = AD.hero_unit(getattr(s, "hero_look", lambda: None)(), s.hero_weapon_kind())
                    sq = AD.SEQS.get((unit, p.fx[0], None))
                    ref = AD.sheet_ref(sq.frames[min(p.fx[1], len(sq.frames) - 1)].img) if sq is not None else None
                    got = art.sheet(*ref) if ref is not None else None
                    if got is not None:
                        img, ax, ay = got
                        if e.face < 0:
                            img = art.flipped(img)
                            ax = img.get_width() - ax
                        o = Entry(p.cell, img, fx_x + T // 2 - ax, fx_y + T - ay, 3)
                        out.append(o)
                if p.carry is not None:
                    # The item a nymph stole: drawn as the player knows it (the pack icon) next to her hand, fading
                    # together with her
                    dx, dy, line, fading = p.carry
                    img = self.r.icon(self.r.item_tile(line)) if line is not None else None
                    if img is not None:
                        o = Entry(p.cell, img, fx_x + T // 2 + dx * e.face - img.get_width() // 2,
                                  fx_y + T + dy - img.get_height() // 2, 3)
                        if fading:
                            o.alpha = 128
                        out.append(o)
        out.sort(key=lambda e: (e.layer, e.row, 1 if e.hero else 0, e.cell[1]))
        return out

    def _blit_entries(self, c, entries, ox, oy, mrect, only=None) -> None:
        art = self.art
        x_lo, x_hi = -ox - 200, -ox + L.W + 200
        y_lo, y_hi = L.MAP_Y - oy - 200, L.MAP_Y - oy + L.MAP_H + 200
        shown = [e for e in entries if x_lo < e.x < x_hi and y_lo < e.y < y_hi]
        if only is None:
            for e in shown:                                 # cell markers, shadows, standout frames: under everything
                if e.box:
                    r = pygame.Rect(ox + e.cell[1] * T, oy + (e.cell[0] - 1) * T, T, T)
                    c.fill(P.rgb(P.STANDOUT_BG), r)
                    pygame.draw.rect(c, P.rgb(P.STANDOUT_EDGE), r, 2)
                for img, ux, uy in e.under:             # fading as a whole (a leprechaun vanishing): the ring and shadow fade with it
                    c.blit(img if e.alpha is None else art.faded(img, e.alpha), (ox + ux, oy + uy))
        for e in shown:
            if e.img is None or (only is not None and e is not only):
                continue
            for tx, ty, al in e.trail:
                c.blit(art.faded(e.img, al), (ox + e.x + tx, oy + e.y + ty))
            c.blit(e.img if e.alpha is None else art.faded(e.img, e.alpha), (ox + e.x, oy + e.y))
            if e.flash:
                c.blit(self.r._silhouette(e.img), (ox + e.x, oy + e.y))
        if only is not None:
            return
        # A big image covers something in a neighbouring cell: that thing shows through half-transparent in its own cell
        bigs = [e for e in shown if e.big and e.img is not None]
        if bigs:
            for b in bigs:
                br = pygame.Rect(b.x, b.y, b.img.get_width(), b.img.get_height())
                for e in shown:
                    if e is b or e.img is None or e.cell == b.cell:
                        continue
                    cr = pygame.Rect(e.cell[1] * T, (e.cell[0] - 1) * T, T, T)
                    if not cr.colliderect(br):
                        continue
                    part = cr.clip(pygame.Rect(e.x, e.y, e.img.get_width(), e.img.get_height()))
                    if part.w and part.h:
                        c.blit(art.faded(e.img, SEE_THROUGH), (ox + part.x, oy + part.y),
                               (part.x - e.x, part.y - e.y, part.w, part.h))
            for b in bigs:
                if b.corners:
                    c.blit(art.markers["corners"], (ox + b.cell[1] * T, oy + (b.cell[0] - 1) * T))

    # ================================================================ detected marks
    DETECT_ICONS = {"$": "item_magic", ":": "item_food"}

    def _detect(self, c, marks, ox, oy) -> None:
        """The marks of a potion of magic detection / scroll of food detection: each marked cell gets a conspicuous frame
        (like detected monsters) + the 32-pixel icon, over whatever the cell already shows (on black where the player has
        not been). Only the cell and the type are drawn, never what lies underneath."""
        r = self.r
        for y, x, ch in marks:
            rect = pygame.Rect(ox + x * T, oy + (y - 1) * T, T, T)
            c.fill(P.rgb(P.STANDOUT_BG), rect)
            pygame.draw.rect(c, P.rgb(P.STANDOUT_EDGE), rect, 2)
            img = r.icon(self.DETECT_ICONS.get(ch))
            if img is not None:
                c.blit(img, rect.topleft)

    # ================================================================ marks above heads
    def _marks(self, c, a, entries, ox, oy) -> None:
        """The small question mark of searching, the yellow exclamation mark of finding something (above the hero), the
        red exclamation mark above a monster coming into view: drawn right above that unit's image, floating up while
        fading (frontend/anim.py Animator.mark_states). Drawn over everything; moved down near the top edge of the map
        area so it is not cut off."""
        art = self.art
        for kind, cell, hero, rise, alpha in a.mark_states():
            img = art.marks.get(kind)
            if img is None or alpha <= 0:
                continue
            top = (cell[0] - 1) * T - 4
            for e in entries:
                if e.img is not None and e.cell == cell and e.layer >= 1 and bool(e.hero) == bool(hero):
                    top = min(top, e.y)
            w, h = img.get_size()
            x = ox + cell[1] * T + (T - w) // 2
            y = max(L.MAP_Y + 1, oy + top - h - rise)
            c.blit(img if alpha >= 255 else art.faded(img, alpha // 16 * 16), (x, y))

    # ================================================================ dissolving, projectiles
    def _deaths(self, c, s, a, ox, oy) -> None:
        if not a.fx:
            return
        now = a.now
        for f in a.fx:
            y, x = f.cell
            name = CHAR_ICONS.get(f.letter)
            if name is None:
                continue
            px, py = ox + x * T, oy + (y - 1) * T
            alpha = f.tile_alpha(now)
            got = self.stand_image(f.letter, "walk", 0.0)
            if alpha > 0 and got is not None:
                img, ax, ay = got
                c.blit(img if alpha >= 255 else self.art.faded(img, alpha // 16 * 16), (px + T // 2 - ax, py + T - ay))
            cols = self.r.fx_colors(name)
            cx, cy = px + T / 2, py + T / 2
            for dx, dy, size, pa, pick in f.particle_states(now):
                col = cols[min(len(cols) - 1, int(pick * len(cols)))]
                sz = size * 4
                dot = pygame.Surface((sz, sz), pygame.SRCALPHA)
                dot.fill((col[0], col[1], col[2], pa))
                c.blit(dot, (int(cx + dx * 2 - sz / 2), int(cy + dy * 2 - sz / 2)))

    def _missiles(self, c, a, ox, oy) -> None:
        r = self.r
        for fy, fx, clip in a.missiles():
            name = None
            item = clip.data.get("item")
            if item is not None:
                name = r.item_tile(item)
            if name is None and clip.data.get("type"):
                name = CHAR_ICONS.get(clip.data["type"])
            img = self.item_img(name) if name else None
            if img is not None:
                if clip.data.get("type") == ")" and clip.path:
                    # Thrown / shot weapons point the way they fly (the icon's point is at the top right: flying up-right needs no turn)
                    dy = clip.path[-1][0] - clip.src[0]
                    dx = clip.path[-1][1] - clip.src[1]
                    sy, sx = (dy > 0) - (dy < 0), (dx > 0) - (dx < 0)
                    ang = {(-1, 1): 0, (-1, 0): 45, (-1, -1): 90, (0, -1): 135, (1, -1): 180, (1, 0): 225,
                           (1, 1): 270, (0, 1): 315}.get((sy, sx), 0)
                    img = self.art.rotated(img, ang)
                w, h = img.get_size()
                c.blit(img, (ox + _px(fx * T) + (T - w) // 2, oy + _px((fy - 1) * T) + (T - h) // 2))

    # ================================================================ wand of light
    def _pre_image(self, s, lf):
        """How this room (walls included) looked before the zap (terrain + lantern + things visible then, without the
        hero), plus two dithered copies."""
        pre = lf["pre"]
        rect = tuple(lf["rect"])
        key = (id(pre), rect)
        if self._pre is not None and self._pre[0] == key:
            return self._pre
        x0, y0, x1, y1 = LT.room_px(rect)
        w, h = x1 - x0, y1 - y0
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        surf.fill(P.rgb(P.BG) + (255,))
        if pre is not None:
            sc = SceneCache()
            lights = getattr(s, "lights", None) or _NO_LIGHTS
            cold = tuple(r for r in lights.cold_rects() if tuple(r) != rect)
            hero = None
            for yy in range(1, min(23, len(pre.screen))):
                xx = pre.screen[yy].find("@")
                if xx >= 0:
                    hero = (yy, xx)
            sc.update(pre.screen, pre.visible, pre.standout, lit_room(pre, hero), cold, dict(lights.walls),
                      CHAR_ICONS, dark=frozenset(getattr(lights, "dark", ())))
            for (y, x), d in sc.desc.items():
                if rect[0] <= y <= rect[2] and rect[1] <= x <= rect[3]:
                    self.cell(surf, x * T - x0, (y - 1) * T - y0, d)
            if hero is not None:
                self._lantern(surf, s, sc, (hero[1] * T, (hero[0] - 1) * T), -x0, -y0, surf_origin=True)
            ents = [e for e in self._entries(s, sc, [], hero, 0.0, pre.screen, static_only=True)
                    if rect[0] <= e.cell[0] <= rect[2] and rect[1] <= e.cell[1] <= rect[3]]
            saved = self.ambient
            self._blit_entries(surf, ents, -x0, L.MAP_Y - y0 - L.MAP_Y, pygame.Rect(0, 0, w, h))
            self.ambient = saved
        half = surf.copy()
        half.blit(self.art.dither("half", w, h), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        quarter = surf.copy()
        quarter.blit(self.art.dither("quarter", w, h), (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        self._pre = (key, surf, half, quarter, (x0, y0, w, h))
        return self._pre

    def _light_fx(self, c, s, lf, entries, ox, oy, mrect) -> None:
        art = self.art
        plan = lf["plan"]
        cx, cy = plan["c"]
        x0, y0, x1, y1 = LT.room_px(lf["rect"])
        room = pygame.Rect(ox + x0, oy + y0, x1 - x0, y1 - y0)
        r = lf["r"]
        if not lf["was_lit"]:
            # Outside the ring things still look as before the zap: the whole "before" picture with a circle cut out,
            # and two dithered bands around it as the transition
            _k, full, half, quarter, (px0, py0, w, h) = self._pre_image(s, lf)
            lx, ly = int(cx - px0), int(cy - py0)
            b1, b2 = LT.LIGHT_EDGE_BANDS_PX
            c.set_clip(room.clip(mrect))
            if lf["phase"] != "spread" or r <= 0:
                c.blit(full, (ox + px0, oy + py0))
            else:
                for img, rad in ((half, r), (quarter, r + b1), (full, r + b1 + b2)):
                    tmp = img.copy()
                    pygame.draw.circle(tmp, (0, 0, 0, 0), (lx, ly), int(rad))
                    c.blit(tmp, (ox + px0, oy + py0))
            c.set_clip(mrect)
            for e in entries:                               # the hero always stays on top (raising the wand is never covered)
                if e.hero:
                    self._blit_entries(c, entries, ox, oy, mrect, only=e)
        if lf["phase"] == "spread" and r > 0:
            # The bright edge of the wave front (additive): only inside the room's rectangle
            w, h = x1 - x0, y1 - y0
            ring = self._ring
            if ring is None or ring.get_size() != (w, h):
                ring = self._ring = pygame.Surface((w, h))
            ring.fill((0, 0, 0))
            k = lf["k"]
            pos = (int(cx - x0), int(cy - y0))
            pygame.draw.circle(ring, (int(18 * k), int(25 * k), int(40 * k)), pos, max(1, int(r - 3 + 4)), 9)
            pygame.draw.circle(ring, (int(40 * k), int(52 * k), int(78 * k)), pos, int(r + 2 + 2), 5)
            c.set_clip(room.clip(mrect))
            c.blit(ring, (ox + x0, oy + y0), special_flags=pygame.BLEND_RGB_ADD)
            c.set_clip(mrect)
        orb = lf["orb"]
        if orb is not None:
            k = art.orb_c
            px, py = ox + int(orb[0]), oy + int(orb[1])
            for tx, ty, i in lf["trail"]:
                col = ((176, 222, 255), (140, 190, 245), (96, 150, 232), (72, 112, 190), (52, 80, 150), (36, 56, 110))[i]
                n = 2 if i < 3 else 1
                c.fill(col, (ox + int(tx), oy + int(ty), n, n))
            if lf.get("small"):
                c.blit(art.orb_small, (px - k, py - k))
            else:
                ph = int(max(0.0, lf["r"]) // 60)
                c.blit(art.orb[ph % 3], (px - k, py - k))


class _NoLights:
    orbs: list = []
    walls: dict = {}
    dark: set = set()

    @staticmethod
    def cold_rects() -> tuple:
        return ()


_NO_LIGHTS = _NoLights()
