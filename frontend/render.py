"""Draws the Session onto a fixed-size canvas (1280x720 canvas pixels, layout in layout.py). The window scales it by
an integer factor.

Top to bottom: the message area (5 lines in the status line's font size, with a "message log" button at the top left),
the map (through the camera, 32 per cell), the status line, and the bottom (no hint bar: hover information appears in
popups next to the pointer, one-off hints float below the middle of the map): the equipment bar on the left, the pack
in blocks by type in the middle, the buttons on the right (keyboard-only mode has no buttons and centres equipment bar
+ pack). The map is drawn at 32 pixels per cell (frontend/world32.py; visible cells normal, remembered ones dimmed).
All text on screen goes through the language layer (frontend/i18n); the font follows the language (English: the
ASCII pixel font; Chinese: Fusion Pixel Font), and widths are always measured with the actual font (CJK takes two cells).

Clickable popups (menus, the item popup, the settings screen, ...) register their positions in session.hits while
being drawn, and Session.click() uses them to find what was clicked; fixed parts (map, pack cells, buttons) are
resolved by layout.py directly.
"""

from __future__ import annotations

import pygame

from . import layout as L
from . import palette as P, statusbar
from .assets import Assets
from .itemicons import CHAR_ICONS, KIND_ICONS, icon_name
from .i18n import Msg, font_kind, records, text, ui

W, H = L.W, L.H
MSG_Y, MSG_H = L.MSG_Y, L.MSG_H
MAP_Y = L.MAP_Y
STATUS_Y, STATUS_H = L.STATUS_Y, L.STATUS_H
TEXT_PAD = L.TEXT_PAD

USE_LABELS = {"weapon": "equip.weapon", "armor": "equip.armor", "left": "equip.left",
              "right": "equip.right"}


STACK_KINDS = ("arrow", "dart", "shuriken")       # the ISMANY weapons of weapons.c (stacks)


def item_count(line) -> str:
    """The count at the top right of a pack cell: the number in the original item name (n of name_record). Stacking
    types (potions, scrolls, food, arrows / darts / shuriken) show it even for 1; the others (armor, rings, wands, ...,
    whose original names never give a number) only when there is more than 1."""
    a = getattr(getattr(line, "name_record", None), "args", None)
    n = a.get("n") if isinstance(a, dict) else None
    if not isinstance(n, int) or n < 1:
        return ""
    from .itemicons import kind_key
    k = kind_key(line)
    stack = line.type_char in ("!", "?", ":") or (k is not None and k[0] == "weapon"
                                                   and k[1] in STACK_KINDS)
    return str(n) if (stack or n > 1) else ""


def equip_name(line) -> Msg:
    """The name in the equipment bar: the equipment-bar line already says "in hand / being worn / left or right hand",
    so the same note at the end of the name is removed."""
    rec = getattr(line, "name_record", None)
    a = getattr(rec, "args", None)
    if not isinstance(a, dict) or "use" not in a:
        return records.item_name(line)
    from core import Rec
    from .i18n import render
    r2 = Rec("item", {k: v for k, v in a.items() if k != "use"})
    return Msg(render(r2, "en"), r2)


def label(x) -> str:
    """Text of a menu item / hint: a Msg, (UI text key, arguments) or already text. Msg arguments are rendered in the
    current language first."""
    if x is None:
        return ""
    if isinstance(x, Msg):
        return text(x)
    if isinstance(x, tuple):
        return ui(x[0], **{k: (text(v) if isinstance(v, Msg) else v) for k, v in x[1].items()})
    return str(x)


# Colour of detected marks on the minimap: bright purple, not in the palette and distinct from every other dot
DETECT_RGB = (214, 112, 238)

# Punctuation that must not start a line (CJK full-width punctuation, quotes, ellipsis, dash, and ASCII)
_NO_LINE_START = set("\uff0c\u3002\u3001\uff1b\uff1a\uff01\uff1f\uff09\u300d\u300f\u201d\u2019\u300b\u3009\u2026\u2014,.;:!?)")


class Renderer:
    def __init__(self, assets: Assets | None = None) -> None:
        self.a = assets or Assets()
        self._big = None
        self._fonts()

    def _fonts(self) -> None:
        self.font, self.sfont = self.a.text_fonts(font_kind())

    def item_tile(self, line) -> str | None:
        """The icon name of an item in the pack (by exact kind / look, see itemicons.py). Armor uses the icon for not
        rusted / rusted once / twice / three times or more, by the frontend's rust count (frontend/rust.py)."""
        name = icon_name(line)
        rust = getattr(self, "_rust", None)
        if name and rust is not None and getattr(line, "type_char", "") == "]":
            n = rust.count(line)
            if n > 0 and self.a.icons.has("%s_rust%d" % (name, n)):
                return "%s_rust%d" % (name, n)
        return name

    def world(self):
        """The 32-pixel drawing set (frontend/world32.py; built when first needed)."""
        w = getattr(self, "world32", None)
        if w is None:
            from .world32 import World32
            w = self.world32 = World32(self)
        return w

    def floor_icon(self, s, y: int, x: int, ch: str) -> str | None:
        """Which icon the item character ch at map cell (y, x) uses: things the player held and then dropped / threw
        (remembered by the frontend, frontend/floor.py) are drawn as the player knows them; things never held get their
        type's generic icon (which says nothing about the exact kind)."""
        from .assets import GENERIC_ICONS
        if ch == "^":
            # Traps: those whose kind the player knows (searched, identified, stepped on; remembered by the frontend,
            # frontend/traps.py) are drawn by kind, the others with the generic image
            tr = getattr(s, "traps", None)
            name = tr.icon_at(y, x) if tr is not None else "trap"
            return name if self.a.icons.has(name) else "trap"
        fl = getattr(s, "floor", None)
        k = fl.kind_at(y, x, ch) if fl is not None else None
        if k is not None:
            name = CHAR_ICONS.get(k[1]) if k[0] == "char" else KIND_ICONS.get(k[0], {}).get(k[1])
            if name and self.a.icons.has(name):
                return name
        return GENERIC_ICONS.get(ch, CHAR_ICONS.get(ch))

    def unit_frame(self, name: str):
        """Tile name of a monster / the hero (mon_X, player) -> the standing frame of its 32-pixel image (native size);
        None when there is none."""
        from . import animdata as AD
        if not name or not (name == "player" or name.startswith("mon_")):
            return None
        unit = AD.hero_unit("a1", None) if name == "player" else name[4:]
        st = AD.stand(unit, None if name == "player" else "walk")
        ref = AD.sheet_ref(st.frames[0].img) if st is not None else None
        got = self.world().art.sheet(*ref) if ref is not None else None
        return got[0] if got is not None else None

    def unit_icon(self, name: str, dim: bool = False):
        """Tile name of a monster / the hero (mon_X, player) -> a 32x32 small image: the standing frame of its 32-pixel
        image with the feet at the middle of the bottom edge; larger ones (the dragon etc.) are scaled down to fit. None
        when there is no image."""
        cache = self.__dict__.setdefault("_unit32", {})
        if (name, dim) in cache:
            return cache[(name, dim)]
        img = self.unit_frame(name)
        out = None
        if img is not None:
            iw, ih = img.get_size()
            if iw > 32 or ih > 32:
                k = min(32.0 / iw, 32.0 / ih)
                img = pygame.transform.smoothscale(img, (max(1, int(iw * k)), max(1, int(ih * k))))
                iw, ih = img.get_size()
            out = pygame.Surface((32, 32), pygame.SRCALPHA)
            out.blit(img, ((32 - iw) // 2, 32 - ih))
            if dim:
                from .assets import dim_surface
                out = dim_surface(out)
        cache[(name, dim)] = out
        return out

    def icon(self, name, dim: bool = False):
        """Icons of items, traps and buttons (native 32x32, frontend/assets/icons32/); monsters / the hero use the
        standing frame of their 32-pixel image (unit_icon). None when the name does not exist (artcheck checks that
        the assets are complete)."""
        img = self.a.icons.get(name, dim) if name else None
        if img is None and name and (name == "player" or name.startswith("mon_")):
            img = self.unit_icon(name, dim)
        return img

    def _hit(self, s, rect, action) -> None:
        s.hits.append((tuple(rect), action))

    # ---------------------------------------------------------------- entry point
    def draw(self, canvas: pygame.Surface, s) -> None:
        self._fonts()                      # the language may just have switched
        self._rust = getattr(s, "rust", None)   # how often the armor rusted (for choosing icons)
        s.hits = []
        s.ime_spot = None                  # canvas position of the text cursor (for the IME candidate window; set when drawing a text box)
        canvas.fill(P.rgb(P.BG))
        if s.mode == "first":
            self.draw_first(canvas, s)
        elif s.mode == "title":
            self.draw_title(canvas, s)
        elif s.mode == "load":
            self.draw_load(canvas, s)
        elif s.mode == "end":
            self.draw_end(canvas, s)
        elif s.mode == "watchlist":
            self.draw_watchlist(canvas, s)
        else:
            self.draw_play(canvas, s)
        s.hits_state = s.hit_state()       # the screen state the clickable areas registered this frame belong to
        try:
            self._draw_ui(canvas, s)
        finally:
            s.hits_state = s.hit_state()
        self.draw_overlay_tips(canvas, s)

    def _draw_ui(self, canvas, s) -> None:
        for u in list(s.ui):
            kind = getattr(u, "kind", "")
            if kind == "settings":
                canvas.fill(P.rgb(P.BG))        # settings, key reference and message log are full-page panels
                self.draw_settings(canvas, s, u)
            elif kind == "note":
                self.draw_note_edit(canvas, s, u)
            elif kind == "disc":
                self.draw_disc(canvas, s, u)
            elif kind == "codex":
                from .codex_draw import draw as draw_codex
                draw_codex(self, canvas, s, u)  # the codex is a full-page panel
            elif hasattr(u, "items"):
                self.draw_menu(canvas, s, u)
            elif getattr(u, "kind", "") == "msglog" and s.mode == "play":
                self.draw_msglog(canvas, s, u)     # the message log covers the map area; the message area stays visible
            else:
                canvas.fill(P.rgb(P.BG))
                self.draw_textpanel(canvas, s, u)

    def _vcenter(self, font, y: int, h: int) -> int:
        return y + (h - font.cell_h) // 2

    def _fit_font(self, t: str, max_w: int):
        """Use the smaller font when a line does not fit."""
        if self.font.width(t) <= max_w:
            return self.font
        return self.sfont

    def _box(self, c, rect, fill=P.BG, edge=P.PANEL_EDGE, width: int = 2) -> None:
        r = pygame.Rect(rect)
        c.fill(P.rgb(fill), r)
        pygame.draw.rect(c, P.rgb(edge), r, width)

    # ---------------------------------------------------------------- the game screen
    def draw_play(self, c: pygame.Surface, s) -> None:
        ov = s.overlay()
        box = s.call_box()
        marks = s.detect_marks() if hasattr(s, "detect_marks") else ()
        if ov is not None and ov[0] == "map":
            # Detect magic / food: the main view shows the player's screen as usual with the marks on top, the minimap
            # shows every mark, and the message area holds that line plus a grey explanation
            hint = ui("detect.hint" if s.minimap_shown() else "detect.hint.nomini")
            self.draw_messages(c, s, [(text(s.map_title()), "prompt", None), (hint, "old", None)])
        else:
            rows = s.message_rows()
            if box is not None and rows and rows[-1][1] == "prompt":
                rows = rows[:-1]           # naming uses the small input box below
            self.draw_messages(c, s, rows)
        v = s.view
        self.draw_world(c, s, v.screen, v.visible, v.standout, marks=marks)   # map + dissolve animations, through the camera
        self.draw_map_marks(c, s)
        self.draw_minimap(c, s)            # the minimap at the top right
        self.draw_recenter(c, s)           # the "Back to you" button while the camera is away from the hero
        self.draw_status(c, s.view, s)
        self.draw_bottom(c, s)
        self.draw_answer_buttons(c, s)
        if ov is not None and ov[0] == "inventory":
            self.draw_inventory(c, s, ov[1], s.inventory_lines())
        elif ov is not None and ov[0] == "text":
            self.draw_text_panel(c, [text(m) for m in ov[1]], ov[2], s.panel_footer())
        choices = s.item_choices()
        if choices is not None:
            self.draw_choices(c, s, choices)
        if box is not None:
            self.draw_call_box(c, s, box)
        self.draw_toast(c, s)
        if getattr(s, "watch", None) is not None:
            self.draw_thought(c, s)
            self.draw_watch_notice(c, s)

    def draw_stat_tags(self, c, s, v, seg_rects: dict, tags, x: int, right: int) -> None:
        """The status tags after "experience" on the status line (Weak N, Confused, ...); the positions of the status
        line's parts are measured by draw_status and passed in (seg_rects: strength / armor / level and experience).
        The positions are registered for the mouse (s.stat_rects)."""
        rects = dict(seg_rects)
        hov = s.hover[1] if s.hover is not None and s.hover[0] == "stat" else None
        labs = [s.stats.tag_label(tag, ui) for tag in tags]
        tf = self.font
        if sum(tf.width(l) + 20 for l in labs) > right - x:
            tf = self.sfont                 # does not fit: the whole row uses the smaller font; if it still does not fit, "+N" at the end
        for k, (tag, lab) in enumerate(zip(tags, labs)):
            w = tf.width(lab) + 14
            more = len(tags) - k - 1
            if x + w + (tf.width("+%d" % more) + 20 if more else 0) > right:
                rest = "+%d" % (len(tags) - k)
                tf.draw(c, rest, x, STATUS_Y + (STATUS_H - tf.cell_h) // 2 + 1, P.TEXT_DIM)
                break
            r = pygame.Rect(x, STATUS_Y + 3, w, STATUS_H - 6)
            col = 9 if tag == "weak" else P.ACCENT          # weak in orange, the others yellow
            on = hov == tag or s.stat_pin == tag
            self._box(c, r, P.BG, col if on else P.PANEL_EDGE, 2 if on else 1)
            tf.draw(c, lab, r.x + 7, r.y + (r.h - tf.cell_h) // 2 + 1, col)
            rects[tag] = tuple(r)
            x += w + 6
        for k in seg_rects:
            if hov == k or s.stat_pin == k:
                pygame.draw.rect(c, P.rgb(P.ACCENT), pygame.Rect(rects[k]), 1)
        s.stat_rects = rects

    def draw_overlay_tips(self, c, s) -> None:
        """Popups: drawn after every popup / menu, on top."""
        self.last_tip_rects = []                # popup rectangles drawn this frame (the packaged self-test checks they stay on screen)
        if s.mode == "play":
            drawn = []
            for tip in s.tooltips():
                r = self.draw_tip(c, s, tip, drawn)
                if r is not None:
                    drawn.append(r)
            self.last_tip_rects = drawn

    def draw_messages(self, c, s, rows) -> None:
        """The message area: 5 lines in the status line's font size (a line that does not fit uses the smaller font),
        text starting right of the "message log" button. This action's messages white, earlier ones dimmed, questions /
        input lines in the accent colour (with a cursor), the --More-- of manual confirmation yellow; the top line may
        be "... N in all, click to see"."""
        lh = L.MSG_LH
        y = MSG_Y + 2
        marker = ui("more")
        x0 = L.MSG_X
        maxw = W - x0 - TEXT_PAD
        for t, style, cursor in rows[-L.MSG_ROWS:]:
            col = {"cur": P.TEXT, "old": P.TEXT_DIM, "prompt": P.ACCENT, "more": P.TEXT,
                   "summary": P.TEXT_DIM}.get(style, P.TEXT)
            f = self.font if self.font.width(t + "_") <= maxw else self.sfont
            ty = y + (lh - f.cell_h) // 2
            if style == "more" and t.endswith(marker):
                x = f.draw(c, t[:-len(marker)], x0, ty, col, max_w=maxw - f.width(marker))
                f.draw(c, marker, x, ty, P.ACCENT)
            else:
                f.draw(c, t, x0, ty, col, max_w=maxw)
            if cursor is not None:
                cx = x0 + f.width(t[:cursor])
                f.draw(c, "_", cx, ty, P.ACCENT)
                s.ime_spot = (cx, ty + f.cell_h, f.cell_h)
            if style in ("prompt", "more") and (t, style, cursor) == rows[-1]:
                k = s.prompt_hint()           # usage notes in grey after the question
                if k:
                    h = ui(k)
                    hf = self.sfont
                    end = x0 + f.width(t + "_") + 24
                    if end + hf.width(h) <= W - TEXT_PAD - self._answer_w(s):
                        hf.draw(c, h, end, y + (lh - hf.cell_h) // 2, P.TEXT_DIM)
            y += lh
        pygame.draw.line(c, P.rgb(P.PANEL), (0, MSG_H - 1), (W - 1, MSG_H - 1))
        self.draw_log_button(c, s)

    def draw_log_button(self, c, s) -> None:
        """The small "message log" button at the top left of the message area (same as F3 or clicking the message area)."""
        r = pygame.Rect(L.LOG_BTN)
        top = s.ui[-1] if s.ui else None
        on = getattr(top, "kind", "") == "msglog"
        hov = s.hover is not None and s.hover[0] == "logbtn"
        self._box(c, r, P.PANEL if (on or hov) else P.BG, P.ACCENT if (on or hov) else P.PANEL_EDGE,
                  2 if hov else 1)
        c.blit(self.icon("item_scroll"), (r.x + (r.w - 32) // 2, r.y + (r.h - 32) // 2))

    def _answer_w(self, s) -> int:
        """The width taken by the yes / no, left / right hand buttons at the right end of the message area (0 when none)."""
        if s.more_active or s.view is None:
            return 0
        if s.modal is not None or s.view.waiting.kind in ("yesno", "hand"):
            return 260
        return 0

    def draw_answer_buttons(self, c, s) -> None:
        """Yes / no, left / right hand prompts: buttons at the right end of the message bar (clicking = pressing y / n, l / r)."""
        if s.more_active:
            return
        if s.modal is not None:
            pairs = (("ans.yes", "y"), ("ans.no", "n"))
        else:
            k = s.view.waiting.kind if s.view else ""
            if k == "yesno":
                pairs = (("ans.yes", "y"), ("ans.no", "n"))
            elif k == "hand":
                pairs = (("ans.left", "l"), ("ans.right", "r"))
            else:
                return
        f = self.sfont if self.font.cell_h > 20 else self.font
        x = W - 8
        for key, ch in reversed(pairs):
            t = ui(key, key=ch)                 # the original key this button sends is in brackets (the answer keys of the question are fixed)
            w = f.width(t) + 20
            x -= w
            bh = f.cell_h + 8
            r = (x, MSG_H - bh - 3, w, bh)
            self._box(c, r, P.PANEL, P.ACCENT, 1)
            f.draw(c, t, x + 10, r[1] + 4, P.TEXT)
            self._hit(s, r, ("raw", ch))
            x -= 8

    # ---------------------------------------------------------------- camera
    def draw_world(self, c, s, screen, visible, standout, fx: bool = True, marks=()) -> None:
        """The map drawn into the map area through the camera, at 32 pixels per cell (frontend/world32.py: 32-pixel
        environment tiles, strips, decorative light). Outside the level a dark diagonal pattern is drawn (to tell it
        from the black of "never seen") and the level's edge is outlined. Only what is on screen is drawn; marks are
        the marks of detect magic / food (Session.detect_marks()), drawn on top."""
        self.world().draw(c, s, screen, visible, standout, fx, marks=marks)

    def _silhouette(self, img):
        """The silhouette for the white flash: the image's opaque part painted near white (cached)."""
        cache = self.__dict__.setdefault("_sil", {})
        sil = cache.get(img)
        if sil is None:
            sil = pygame.mask.from_surface(img).to_surface(setcolor=(255, 255, 255, 215), unsetcolor=(0, 0, 0, 0))
            cache[img] = sil
        return sil

    OUT_STEP = 8                     # spacing of the diagonal pattern outside the map (canvas pixels)

    def draw_outside(self, c, cam) -> None:
        """The part of the map area outside the level: a dark diagonal pattern over the background (moving with the
        camera), and a dark grey line around the level's edge."""
        k = self.OUT_STEP
        pat = getattr(self, "_outside", None)
        if pat is None:
            pw, ph = W + 2 * k, L.MAP_H + 2 * k
            pat = self._outside = pygame.Surface((pw, ph))
            pat.fill(P.rgb(P.BG))
            col = P.rgb(1)
            for d in range(-ph, pw + ph, k):          # diagonal lines from bottom left to top right, k apart
                pygame.draw.line(pat, col, (d, ph - 1), (d + ph - 1, 0))
        ox, oy = cam.pos
        c.blit(pat, (-k - (ox % k), MAP_Y - k - (oy % k)))
        cs = cam.cs
        edge = pygame.Rect(-ox - 2, MAP_Y - oy - 2, L.MAP_COLS * cs + 4, L.MAP_ROWS * cs + 4)
        c.fill(P.rgb(P.BG), edge)
        pygame.draw.rect(c, P.rgb(3), edge, 1)

    def draw_minimap(self, c, s) -> None:
        """The minimap at the top right: a scaled-down copy of the player's screen (view().screen), one cell = 3x3 canvas
        pixels. The hero, stairs, monsters shown on screen and items seen are dots; walls, doors, floor and corridors
        show the shape of rooms and corridors; the green frame is what the main view shows now. Nothing that is not on
        screen is drawn (unseen places are black; the original never shows monsters out of sight).
        Click zones follow the original's fixed 3x3 blocks (frontend/zones.py). The block under the mouse lights up
        faintly and the outline of the room seen in it brightens (when only corridors were seen, the cell to go to);
        a click = the main view moves there. Blocks where nothing was seen do not light up."""
        if not (hasattr(s, "minimap_shown") and s.minimap_shown()):
            return
        v = s.view
        r = pygame.Rect(L.MINI_RECT)
        self._box(c, r, P.BG, P.PANEL_EDGE, 2)
        ix, iy, iw, ih = L.mini_inner()
        c.blit(self.minimap_surface(v.screen, v.visible, v.standout), (ix, iy))
        n = L.MINI_CELL
        hv = s.hover
        if hv is not None and hv[0] == "minimap" and len(hv) == 3:
            from . import zones
            info = s.zone_target((hv[1], hv[2])) if hasattr(s, "zone_target") else zones.zone_info(
                v.screen, (hv[1], hv[2]))
            if info is not None:
                y0, x0, y1, x1 = zones.zone_cells((hv[1], hv[2]))
                zr = pygame.Rect(ix + x0 * n, iy + (y0 - 1) * n, (x1 - x0 + 1) * n, (y1 - y0 + 1) * n)
                veil = pygame.Surface(zr.size, pygame.SRCALPHA)
                veil.fill((222, 238, 214, 34))                      # this block lights up faintly
                c.blit(veil, zr.topleft)
                pygame.draw.rect(c, P.rgb(P.PANEL_EDGE), zr, 1)
                if info["kind"] in ("room", "marks"):
                    a0, b0, a1, b1 = info["rect"]                    # the outline of the room seen / the detected marks brightens
                    rr = pygame.Rect(ix + b0 * n - 1, iy + (a0 - 1) * n - 1, (b1 - b0 + 1) * n + 2,
                                     (a1 - a0 + 1) * n + 2).clip(pygame.Rect(ix, iy, iw, ih))
                else:
                    cy, cx = info["cell"]                            # only corridors seen: the cell to go to
                    rr = pygame.Rect(ix + cx * n - 2, iy + (cy - 1) * n - 2, n + 4, n + 4).clip(
                        pygame.Rect(ix, iy, iw, ih))
                pygame.draw.rect(c, P.rgb(P.ACCENT), rr, 1)
        marks = s.detect_marks() if hasattr(s, "detect_marks") else ()
        for y, x, _ch in marks:                 # detected marks: bright purple dots one size bigger than the yellow item dots
            pygame.draw.rect(c, DETECT_RGB, (ix + x * n - 1, iy + (y - 1) * n - 1, n + 2, n + 2))
        top, left, bottom, right = s.camera().view_cells()
        fr = pygame.Rect(ix + round(left * n), iy + round(top * n), round((right - left) * n),
                         round((bottom - top) * n))
        clip = c.get_clip()
        c.set_clip(pygame.Rect(ix, iy, iw, ih))
        pygame.draw.rect(c, P.rgb(11), fr, 1)
        c.set_clip(clip)

    MINI_ITEMS = frozenset("!?:)]=/*,$")

    def minimap_surface(self, screen, visible, standout) -> pygame.Surface:
        """The minimap's content (cached by screen, visible cells and standout cells)."""
        key = (tuple(screen[1:23]), frozenset(visible) if visible is not None else None, tuple(standout))
        cache = getattr(self, "_mini_cache", None)
        if cache is not None and cache[0] == key:
            return cache[1]
        n = L.MINI_CELL
        surf = pygame.Surface((L.MAP_COLS * n, L.MAP_ROWS * n))
        surf.fill(P.rgb(P.BG))
        so = set(standout)
        hero = None
        stairs = []
        for y in range(1, 23):
            row = screen[y] if y < len(screen) else ""
            for x in range(min(80, len(row))):
                ch = row[x]
                if ch == " ":
                    continue
                seen = visible is None or (y, x) in visible
                px, py = x * n, (y - 1) * n
                if ch == "@":
                    hero = (px, py)
                    continue
                if ch == "%":
                    stairs.append((px, py))
                full = True
                if ch in "-|":
                    col = 7 if seen else 3              # wall: grey-brown when visible, dark grey when remembered
                elif ch == ".":
                    col, full = 1, seen                 # floor: remembered floor only draws a middle dot (darker)
                elif ch == "#":
                    col = 4                             # corridor: brown
                elif ch in "+^":
                    col = 9                             # door, known trap: orange
                elif ch == "%":
                    col = 13                            # stairs: cyan
                elif ch in self.MINI_ITEMS:
                    col = 14                            # item: yellow
                elif "A" <= ch <= "Z":
                    col = 8 if (y, x) in so else 6      # monster: red; detected (standout) blue
                else:
                    col = 10
                if full:
                    surf.fill(P.rgb(col), (px, py, n, n))
                else:
                    surf.fill(P.rgb(col), (px + 1, py + 1, 1, 1))
        for px, py in stairs:                           # stairs: a cyan dot inside a cyan square (distinct from the hero's white cross)
            pygame.draw.rect(surf, P.rgb(13), (px - 2, py - 2, n + 4, n + 4), 1)
        if hero is not None:                            # the hero: white, one size bigger than other dots (a cross)
            px, py = hero
            surf.fill(P.rgb(P.TEXT), (px - 1, py, n + 2, n))
            surf.fill(P.rgb(P.TEXT), (px, py - 1, n, n + 2))
        self._mini_cache = (key, surf)
        return surf

    def draw_recenter(self, c, s) -> None:
        """While the camera is away from the hero (dragged): the "Back to you" button under the minimap (same as Esc, F6
        or any action of the hero)."""
        if not (hasattr(s, "cam_free") and s.cam_free()):
            return
        f = self.font
        t = ui("cam.back")
        k = s.key_hint("recenter") if hasattr(s, "key_hint") else ""
        if k:
            t += ui("cam.back.key", key=k)
        w = f.width(t) + 28
        h = f.cell_h + 14
        mr = pygame.Rect(L.MINI_RECT)
        r = pygame.Rect(mr.right - w, mr.bottom + 6, w, h)
        hov = s.hover is not None and s.hover[0] == "recenter"
        self._box(c, r, P.PANEL, P.ACCENT, 3 if hov else 2)
        f.draw(c, t, r.x + 14, r.y + (h - f.cell_h) // 2 + 1, P.TEXT)
        self._hit(s, r, ("recenter",))

    def fx_colors(self, tile_name: str) -> list:
        """The most frequent opaque colours of an image (particles of a defeated monster take its colours), taken from
        the 32-pixel images (the monster's standing frame, item icons); white when there are none."""
        cache = self.__dict__.setdefault("_fx_colors", {})
        if tile_name in cache:
            return cache[tile_name]
        surf = self.unit_frame(tile_name)
        if surf is None:
            surf = self.a.icons.get(tile_name)
        if surf is None:
            cache[tile_name] = [(255, 255, 255)]
            return cache[tile_name]
        count = {}
        w, h = surf.get_size()
        for yy in range(h):
            for xx in range(w):
                col = surf.get_at((xx, yy))
                if col.a > 128:
                    k = (col.r, col.g, col.b)
                    count[k] = count.get(k, 0) + 1
        cols = [k for k, _n in sorted(count.items(), key=lambda kv: -kv[1])][:4] or [(255, 255, 255)]
        cache[tile_name] = cols
        return cols

    def draw_map_marks(self, c, s) -> None:
        """While choosing a direction, mark the 8 cells around; frame the cell under the mouse / chosen in look mode.
        Only an interface hint, without any game information."""
        v = s.view
        hero = s.hero_pos()
        rect = s.cell_box                  # through the camera
        clip = c.get_clip()
        c.set_clip(pygame.Rect(L.MAP_RECT))
        if hero is not None and v.waiting.kind == "direction" and not s.more_active:
            for dy in (-1, 0, 1):
                for dx in (-1, 0, 1):
                    if (dy, dx) == (0, 0):
                        continue
                    y, x = hero[0] + dy, hero[1] + dx
                    if 1 <= y <= 22 and 0 <= x < 80:
                        pygame.draw.rect(c, P.rgb(P.ACCENT), pygame.Rect(rect(y, x)), 1)
        cell = None
        if getattr(s, "pin", None) is not None:
            cell = s.pin
        elif s.hover is not None and s.hover[0] == "map" and not s.ui:
            cell = s.hover[1:]
        if cell is not None:
            pygame.draw.rect(c, P.rgb(P.TEXT), pygame.Rect(rect(*cell)), 1)
        c.set_clip(clip)

    SB_GAP = 16                      # gap between the parts of the status line (canvas pixels)
    TURN_COL = 7                     # turn count: grey-brown (dark grey 3 is nearly invisible on the dark blue status line)
    TURN_FLASH_COL = 10              # the turn count just changed: light grey-blue (a soft highlight)

    def draw_status(self, c, v, s=None) -> None:
        """The status line: laid out from the values, labels grey and numbers white; a 3-pixel bar under hit points and
        experience (hit points orange below half, red below a quarter); after a level drain with enough experience to
        regain it, experience turns yellow with a triangle; level 21 says "max". The content comes from
        frontend/statusbar.py. core's screen row 23 is unchanged."""
        r = pygame.Rect(0, STATUS_Y, W, STATUS_H)
        c.fill(P.rgb(P.PANEL), r)
        cell = s.hunger_cell() if s is not None else None
        right = L.HUNGER_RECT[0] - 8 if cell else W - TEXT_PAD
        tags = s.stats.tags_now() if s is not None and hasattr(s, "stats") else []
        seg_rects = {}
        x = TEXT_PAD
        game = getattr(s, "game", None) if s is not None else None
        if game is not None and v.screen[23].strip():
            # Turn count (Game.turn: one per pass of the original main loop; the original does not show it): left of the
            # hunger counter, small and dark grey; lights up softly right after it changes (session.turn_flash), so time
            # passing shows even when a search finds nothing
            tt = ui("sb.turn", n=game.turn)
            tf = self.sfont
            tcol = self.TURN_FLASH_COL if s.turn_lit() else self.TURN_COL
            tx = right - tf.width(tt)
            tf.draw(c, tt, tx, self._vcenter(tf, STATUS_Y, STATUS_H), tcol)
            right = tx - 12
        if v.screen[23].strip():            # nothing is drawn before the original has drawn the status line (screen row 23 blank)
            segs = statusbar.segments(v.status, ui)
            f = self.font

            def seg_w(font, sg):
                w = sum(font.width(t) for t, _c, _n in sg.runs)
                return w + (font.cell_h // 2 + 4 if sg.mark else 0)
            total = sum(seg_w(f, sg) for sg in segs) + self.SB_GAP * (len(segs) - 1)
            if total > right - TEXT_PAD:
                f = self.sfont
            ty = self._vcenter(f, STATUS_Y, STATUS_H) - 1
            for sg in segs:
                x0 = x
                nx0 = nx1 = None
                for t, col, is_num in sg.runs:
                    if is_num:
                        nx0 = x
                    x = f.draw(c, t, x, ty, col)
                    if is_num:
                        nx1 = x
                if sg.mark:                     # the triangle: drawn as a small shape (independent of the font having it)
                    h = max(6, f.cell_h // 2)
                    bx, by = x + 3, ty + (f.cell_h - h) // 2
                    pygame.draw.polygon(c, P.rgb(P.ACCENT), [(bx, by + h), (bx + h, by + h), (bx + h // 2, by)])
                    x = bx + h + 1
                if sg.bar is not None and nx0 is not None:
                    frac, bcol = sg.bar
                    by = STATUS_Y + STATUS_H - 4
                    pygame.draw.rect(c, P.rgb(P.BG), pygame.Rect(nx0, by, nx1 - nx0, 3))
                    fw = int(round((nx1 - nx0) * max(0.0, min(1.0, frac))))
                    if fw > 0:
                        pygame.draw.rect(c, P.rgb(bcol), pygame.Rect(nx0, by, fw, 3))
                if sg.key in ("str", "arm"):
                    seg_rects[sg.key] = (x0 - 4, STATUS_Y + 2, x - x0 + 8, STATUS_H - 4)
                elif sg.key == "lv":
                    lv_x0 = x0
                elif sg.key == "exp":
                    seg_rects["exp"] = (lv_x0 - 4, STATUS_Y + 2, x - lv_x0 + 8, STATUS_H - 4)
                x += self.SB_GAP
        if s is not None:
            self.draw_stat_tags(c, s, v, seg_rects, tags, x, right)
        if cell is not None:                 # the hunger counter at the end
            label_, col, _tip = cell
            hr = pygame.Rect(L.HUNGER_RECT)
            hov = s.hover is not None and s.hover[0] == "hunger"
            self._box(c, hr, P.BG, col if hov else P.PANEL_EDGE, 1)
            hf = self.font if self.font.width(label_) <= hr.w - 12 else self.sfont
            hf.draw(c, label_, hr.x + (hr.w - hf.width(label_)) // 2,
                    hr.y + (hr.h - hf.cell_h) // 2 + 1, col)

    # ---------------------------------------------------------------- popups
    TIP_MAX_W = 560                  # maximum popup width (canvas pixels); long descriptions wrap

    def wrap(self, f, t: str, maxw: int) -> list:
        """Wrap by the font's actual widths: English by word, CJK character by character."""
        if f.width(t) <= maxw:
            return [t]
        out, cur = [], ""
        tokens = []
        word = ""
        for ch in t:
            if ord(ch) < 128 and ch != " ":
                word += ch
            else:
                if word:
                    tokens.append(word)
                    word = ""
                tokens.append(ch)
        if word:
            tokens.append(word)
        for tok in tokens:
            if f.width(cur + tok) <= maxw or not cur:
                cur += tok
                while f.width(cur) > maxw and len(cur) > 1:     # a word longer than the whole line: cut it
                    k = len(cur) - 1
                    while k > 1 and f.width(cur[:k]) > maxw:
                        k -= 1
                    out.append(cur[:k])
                    cur = cur[k:]
            else:
                out.append(cur.rstrip())
                cur = tok.lstrip() if tok == " " else tok
        if cur.strip():
            out.append(cur.rstrip())
        # CJK punctuation never starts a line: punctuation at the start of a line moves back to the end of the previous
        # one (going slightly over is fine)
        for i in range(1, len(out)):
            while out[i] and out[i][0] in _NO_LINE_START and out[i - 1]:
                out[i - 1] += out[i][0]
                out[i] = out[i][1:]
        return [x for x in out if x] or [""]

    @staticmethod
    def place_tip(w: int, h: int, anchor, avoid=None) -> pygame.Rect:
        """Popup position: right above anchor (what the pointer is on), else below, else to the right / left; never off
        screen and never covering anchor. avoid: rectangles to avoid covering if possible (popups already drawn)."""
        ax, ay, aw, ah = anchor
        x = min(max(4, ax), W - w - 4)
        cands = [(x, ay - h - 6), (x, ay + ah + 6)]
        cands += [(ax + aw + 8, min(max(4, ay), H - h - 4)), (ax - w - 8, min(max(4, ay), H - h - 4))]
        a = pygame.Rect(anchor)
        for cx, cy in cands:
            r = pygame.Rect(cx, cy, w, h)
            if r.left < 2 or r.top < 2 or r.right > W - 2 or r.bottom > H - 2:
                continue
            if r.colliderect(a) or any(r.colliderect(o) for o in (avoid or ())):
                continue
            return r
        for cx, cy in cands:
            r = pygame.Rect(cx, cy, w, h)
            if r.left >= 2 and r.top >= 2 and r.right <= W - 2 and r.bottom <= H - 2 \
                    and not r.colliderect(a):
                return r
        return pygame.Rect(min(max(4, ax), W - w - 4), max(2, min(ay - h - 6, H - h - 4)), w, h)

    def tip_lines(self, tip) -> list:
        """The lines of a popup: [(text, colour, font)], long ones wrapped."""
        f = self.font
        col = {"title": P.TEXT, "text": P.TEXT, "info": P.ACCENT, "dim": P.TEXT_DIM,
               "warn": P.WARN, "good": 11}
        out = []
        for content, style in tip["lines"]:
            t = label(content)
            if not t:
                continue
            for part in self.wrap(f, t, self.TIP_MAX_W - 24):
                out.append((part, col.get(style, P.TEXT), f))
        return out

    def draw_tip(self, c, s, tip, avoid=None):
        """One popup: a frame (accent colour when pinned) and its lines. Returns the rectangle drawn."""
        rows = self.tip_lines(tip)
        if not rows:
            return None
        lh = self.font.cell_h + 6
        w = min(max(f.width(t) for t, _c, f in rows) + 24, W - 8)
        h = len(rows) * lh + 12
        if tip.get("side"):
            ax, ay, aw, ah = tip["anchor"]
            anchor = (ax, ay, aw, ah)
            r = pygame.Rect(ax + aw + 8, ay, w, h)
            if r.right > W - 4:
                r.x = ax - w - 8
            r.y = min(max(4, r.y), H - h - 4)
            if r.x < 4:
                r = self.place_tip(w, h, anchor, avoid)
        else:
            r = self.place_tip(w, h, tip["anchor"], avoid)
        self._box(c, r, P.BG, P.ACCENT if tip.get("pinned") else P.PANEL_EDGE, 2 if tip.get("pinned") else 1)
        y = r.y + 6
        for t, col, f in rows:
            f.draw(c, t, r.x + 12, y + (lh - f.cell_h) // 2, col, max_w=w - 20)
            y += lh
        if tip.get("pinned"):
            pygame.draw.rect(c, P.rgb(P.ACCENT), pygame.Rect(tip["anchor"]), 1)
        return r

    def draw_toast(self, c, s) -> None:
        """A one-off hint: below the middle of the map area; above it when the mouse is there."""
        t = s.toast()
        if t is None:
            return
        content, style = t
        txt = label(content)
        if not txt:
            return
        f = self.font
        lines = self.wrap(f, txt, W - 120)
        lh = f.cell_h + 6
        w = max(f.width(x) for x in lines) + 32
        h = len(lines) * lh + 12
        r = pygame.Rect((W - w) // 2, STATUS_Y - h - 8, w, h)
        mx, my = getattr(s, "mouse", (0, 0))
        if r.collidepoint(mx, my):
            r.y = MAP_Y + 8
        col = {"warn": P.WARN, "info": P.ACCENT, "dim": P.TEXT}.get(style, P.TEXT)
        self._box(c, r, P.BG, col if style == "warn" else P.PANEL_EDGE, 2 if style == "warn" else 1)
        y = r.y + 6
        for x in lines:
            f.draw(c, x, r.x + (w - f.width(x)) // 2, y + (lh - f.cell_h) // 2, col)
            y += lh

    # ---------------------------------------------------------------- bottom: equipment bar, pack, buttons
    def draw_bottom(self, c, s) -> None:
        """The pack in blocks by type (each block with a small heading, cells in columns, block positions following the
        pack's contents; letters and contents follow the original), with the count always shown at the top right of
        each cell."""
        v = s.view
        panel = s.bottom()
        inv = {l.letter: l for l in v.inventory}
        choices = s.item_choices()
        hl = {l.letter for l in choices} if choices else set()
        hover = s.hover[1] if s.hover and s.hover[0] == "inv" else None
        hf = self.sfont
        for key, (x, y, w, h) in panel.groups:
            t = ui("invgrp." + key)
            tw = hf.width(t)
            tx = x + (w - tw) // 2 if tw <= w else x - min(L.INV_GROUP_GAP // 2, (tw - w) // 2)
            hf.draw(c, t, tx, y + (h - hf.cell_h) // 2, P.TEXT_DIM)
        if not inv:
            t = ui("inv.empty")
            ax, ay, aw, ah = panel.inv_area
            self.font.draw(c, t, ax + (aw - self.font.width(t)) // 2, ay + 40, P.DIM[P.TEXT_DIM])
        lf = self.a.font if panel.big else self.a.small      # letters, counts: the ASCII pixel font
        size = panel.cell
        for letter, r in panel.cells.items():
            rect = pygame.Rect(r)
            l = inv.get(letter)
            fill = P.PANEL if letter in hl else P.BG
            edge = P.ACCENT if letter == hover else P.PANEL_EDGE
            self._box(c, rect, fill, edge, 1)
            if l is None:
                continue
            tile = self.item_tile(l)
            if tile:
                c.blit(self.icon(tile), (rect.x + (size - 32) // 2, rect.bottom - 32 - (2 if panel.big else 1)))
            if l.in_use:
                pygame.draw.rect(c, P.rgb(P.ACCENT), pygame.Rect(rect.x + 1, rect.y + 1,
                                                                rect.w - 2, rect.h - 2), 1)
            lf.draw(c, letter, rect.x + 3, rect.y + 2, P.TEXT)
            n = item_count(l)
            if n:
                cf = lf if lf.width(n) <= size // 2 else self.a.small
                cf.draw(c, n, rect.right - 3 - cf.width(n), rect.y + 2, P.ACCENT)
        self.draw_equipment(c, s, panel)
        if getattr(s, "watch", None) is not None:
            if s.watch_bar:
                self.draw_watch_panel(c, s)      # while watching, the button area becomes the playback controls (nothing when hidden)
        else:
            self.draw_buttons(c, s, panel)

    def draw_equipment(self, c, s, panel=None) -> None:
        """The equipment bar: 4 lines (weapon, armor, left hand, right hand), each with an icon + a small heading + the name."""
        v = s.view
        panel = panel or s.bottom()
        f, sf = self.font, self.sfont
        by_use = {l.in_use: l for l in v.inventory if l.in_use}
        hover = s.hover[1] if s.hover and s.hover[0] == "inv" else None
        for i, use in enumerate(L.EQUIP_SLOTS):
            x0, y0, w, h = panel.equip[i]
            line = by_use.get(use)
            on = line is not None and line.letter == hover
            self._box(c, (x0, y0, w, h), P.BG, P.ACCENT if on else P.PANEL, 1)
            if use == "armor" and hasattr(s, "rust_lit") and s.rust_lit():
                # The armor was just splashed with rust: this cell's frame lights up for about 0.4 s (rust colour)
                pygame.draw.rect(c, (228, 136, 48), pygame.Rect(x0, y0, w, h), 3)
            if line is not None:
                tile = self.item_tile(line)
                if tile:
                    c.blit(self.icon(tile), (x0 + 5, y0 + (h - 32) // 2))
            lx = x0 + 44
            maxw = x0 + w - lx - 6
            sf.draw(c, ui(USE_LABELS[use]).strip().rstrip(":\uff1a"), lx, y0 + 2, P.TEXT_DIM)
            if line is not None:
                # The name follows the codex display name (when confirmed in this game and unlocked in the codex)
                nm = s.shown_equip(line) if hasattr(s, "shown_equip") else equip_name(line)
                t = line.letter + ") " + text(nm)
                tf = f if f.width(t) <= maxw else sf
                tf.draw(c, t, lx, y0 + h - tf.cell_h - 3, P.TEXT, max_w=maxw)
            else:
                f.draw(c, ui("equip.none"), lx, y0 + h - f.cell_h - 3, P.DIM[P.TEXT_DIM], max_w=maxw)

    def draw_buttons(self, c, s, panel=None) -> None:
        """The button area (sized by how often each is used; not drawn in keyboard-only mode): the big "search" button
        (the whole left column, a 3x icon above and the name below), the combined up / down stairs button (middle
        column, upper and lower halves), 4 small buttons (rest, discoveries, help, menu: icon, name, the current key at
        the top right). A button with a right-click action has a small dot at the top left."""
        panel = panel or s.bottom()
        hover = s.hover[1] if s.hover and s.hover[0] == "button" else None
        sf = self.sfont
        kf = self.a.small if font_kind() == "ascii" else sf
        for b in L.BUTTONS:
            r = panel.buttons.get(b.id)
            if r is None:
                continue
            rect = pygame.Rect(r)
            on = b.id == hover
            if b.half is not None:
                # The combined "up / down" button: one frame, a dividing line in the middle, hover highlights only that half
                if b.half == 0:
                    whole = pygame.Rect(L.stairs_rect())
                    self._box(c, whole, P.PANEL, P.PANEL_EDGE, 1)
                    pygame.draw.line(c, P.rgb(P.PANEL_EDGE), (whole.x + 4, rect.bottom),
                                     (whole.right - 5, rect.bottom))
                if on:
                    pygame.draw.rect(c, P.rgb(P.ACCENT), rect, 2)
            else:
                self._box(c, rect, P.PANEL, P.ACCENT if on else P.PANEL_EDGE, 2 if on else 1)
            fid = b.key_of or (b.left[1] if b.left and b.left[0] == "func" else None)
            k = s.key_hint(fid) if fid else ""
            name = ui(s.button_label_key(b))
            if b.size in ("big", "stairs"):
                # Icon above, name centred below. The 32-pixel icons: scaled 2x nearest-neighbour = 64 in the big button
                # (search), native 32 on the stairs button
                isz = 64 if b.size == "big" else 32
                f = self.font if self.font.width(name) <= rect.w - 8 else sf
                total = isz + 6 + f.cell_h
                iy = rect.y + (rect.h - total) // 2 + 2
                tile = self.icon(b.icon) if b.icon else None
                if tile is not None:
                    if isz != 32:
                        big = self.__dict__.setdefault("_btn_big", {})
                        if b.icon not in big:
                            big[b.icon] = pygame.transform.scale(tile, (isz, isz))
                        tile = big[b.icon]
                    c.blit(tile, (rect.x + (rect.w - isz) // 2, iy))
                f.draw(c, name, rect.x + (rect.w - f.width(name)) // 2, iy + isz + 6, P.TEXT,
                       max_w=rect.w - 6)
            else:
                # Small buttons: icon + name (no icon when it does not fit), centred as a whole. Item icons are the native
                # 32-pixel ones ("help" the scroll, "discoveries" the magic marker, "rest" the campfire)
                f = self.font if self.font.width(name) <= rect.w - 12 else sf
                isz, gap = 32, 4
                img = self.icon(b.icon) if b.icon else None
                icon = b.icon if img is not None and f.width(name) + isz + gap <= rect.w - 12 else None
                tw = f.width(name) + (isz + gap if icon else 0)
                x = rect.x + (rect.w - tw) // 2
                if icon:
                    c.blit(img, (x, rect.y + (rect.h - isz) // 2 + 1))
                    x += isz + gap
                f.draw(c, name, x, rect.y + (rect.h - f.cell_h) // 2 + 1, P.TEXT, max_w=rect.w - 8)
            if k:                            # the current key: small text at the top right
                k = kf.fit(k, rect.w // 2 - 6)
                kf.draw(c, k, rect.right - 4 - kf.width(k), rect.y + 3, P.TEXT_DIM)
            if b.right is not None:          # has a right-click action: a small dot at the top left
                c.fill(P.rgb(P.TEXT_DIM), pygame.Rect(rect.x + 4, rect.y + 4, 2, 2))
            if b.id == "help" and getattr(s, "watch", None) is None and getattr(getattr(s, "codex", None), "new", None):
                # The codex has newly unlocked entries not viewed yet: a green dot at the bottom right of "help" (no
                # popup, no interruption)
                pygame.draw.circle(c, P.rgb(11), (rect.right - 9, rect.bottom - 9), 4)

    # ---------------------------------------------------------------- overlays (core's hw window)
    def _panel(self, c, rect: pygame.Rect) -> None:
        c.fill(P.rgb(P.BG), rect)
        pygame.draw.rect(c, P.rgb(P.PANEL_EDGE), rect, 2)

    def _panel_font(self, n: int):
        """Font and line height for overlays: with many lines that do not fit in the normal font, the smaller font is
        used (no overlapping)."""
        avail = H - MAP_Y - 24
        f = self.font
        lh = max(16, f.cell_h + 2)
        if n * lh > avail:
            if f.cell_h <= 20:              # ASCII font: tighter line spacing (the glyphs already include blank space)
                lh = max(16, avail // max(1, n))
            else:
                f = self.sfont
                lh = max(f.cell_h + 2, min(f.cell_h + 6, avail // max(1, n)))
        return f, lh

    def draw_inventory(self, c, s, lines, inv: dict, pick: bool = False) -> None:
        texts = [text(m) for m in lines]
        if hasattr(s, "shown_line"):
            # The item popup and the original i list follow the codex display names too (the same names as the pack
            # and equipment bar)
            for i, m in enumerate(lines):
                raw = m.text
                l = inv.get(raw[0]) if len(raw) >= 3 and raw[1] == ")" else None
                if l is not None and getattr(l, "letter", None) == raw[0]:
                    texts[i] = text(s.shown_line(l))
        # Each line fits a 32-pixel icon (line height INV_ROW); when it does not fit on one page it can be scrolled
        # (wheel, up / down / page / Home / End; Session.inv_scroll), and the bottom line says "items N to M". The
        # original pack holds at most 23 items, so one page is usually enough
        f = self.font
        lh = self.INV_ROW
        isz = 32
        sf = self.sfont
        avail = H - MAP_Y - 24
        rows = max(1, avail // lh)
        total = len(texts)
        scroll = 0
        foot = None
        if total > rows:
            rows = max(1, (avail - sf.cell_h - 8) // lh)
            scroll = max(0, min(getattr(s, "inv_scroll", 0), total - rows))
            foot = ui("inv.footer", a=scroll + 1, b=min(total, scroll + rows), n=total)
        s.inv_scroll = scroll
        s.inv_page = (rows, total)
        width = max([f.width(t) for t in texts] + [sf.width(foot or "") - isz], default=10) + isz + 8 + 32
        width = min(width, W - 16)
        shown = min(total - scroll, rows)
        height = shown * lh + 16 + (sf.cell_h + 8 if foot else 0)
        rect = pygame.Rect(W - width - 8, MAP_Y + 4, width, height)
        if rect.bottom > H - 4:
            rect.y = max(0, H - 4 - height)
        self._panel(c, rect)
        y = rect.y + 8
        maxw = rect.right - (rect.x + 16 + isz + 8) - 8
        hover = s.hover[1] if s.hover and s.hover[0] == "inv" else None
        for m, t in list(zip(lines, texts))[scroll:scroll + rows]:
            x = rect.x + 16
            raw = m.text
            if len(raw) >= 3 and raw[1] == ")":
                if raw[0] == hover:
                    c.fill(P.rgb(P.PANEL), pygame.Rect(rect.x + 4, y, rect.w - 8, lh))
                line = inv.get(raw[0])
                tile = self.item_tile(line) if line is not None else None
                img = self.icon(tile) if tile else None
                if img is not None:
                    c.blit(img, (x, y + (lh - isz) // 2))
                f.draw(c, t, x + isz + 8, y + (lh - f.cell_h) // 2 + 1, P.TEXT, max_w=maxw)
                self._hit(s, (rect.x + 4, y, rect.w - 8, lh), ("pick", raw[0]))
            else:
                f.draw(c, t, x + isz + 8, y + (lh - f.cell_h) // 2 + 1, P.ACCENT, max_w=maxw)
            y += lh
        if foot:
            sf.draw(c, foot, rect.x + 16, rect.bottom - sf.cell_h - 8, P.TEXT_DIM, max_w=rect.w - 24)

    INV_ROW = 36                     # line height of the pack list / item popup / discoveries list (fits a 32-pixel icon)

    def draw_choices(self, c, s, choices) -> None:
        """The item popup opened automatically when choosing an item: the same items the original lists on *."""
        if not choices:
            t = ui("pick.none")
            f = self.font
            rect = pygame.Rect(W - f.width(t) - 48, MAP_Y + 4, f.width(t) + 40, f.cell_h + 16)
            self._panel(c, rect)
            f.draw(c, t, rect.x + 20, rect.y + 8, P.TEXT_DIM)
            return
        from core import Rec
        lines = [Msg(l.letter + ") " + l.name, Rec("inv.line", {"letter": l.letter,
                                                                 "item": l.name_record}))
                 for l in choices]
        self.draw_inventory(c, s, lines, s.inventory_lines(), pick=True)

    def draw_call_box(self, c, s, box: str) -> None:
        """The small name box (opened only when the player asks to name something; for the automatic prompt the
        frontend presses Esc, so that one is only seen when watching older logs). The prompt and the typed text come
        from screen row 0 (core echoes them as the original get_str does)."""
        line, cursor = s.top_line()
        f = self.font
        hint = ui("call.hint.cmd")
        w = max(f.width(line) + 60, self.sfont.width(hint) + 40, 560)
        w = min(w, W - 40)
        h = f.cell_h * 2 + self.sfont.cell_h + 40
        rect = pygame.Rect((W - w) // 2, MAP_Y + 60, w, h)
        self._box(c, rect, P.BG, P.ACCENT, 2)
        y = rect.y + 12
        f.draw(c, line, rect.x + 20, y, P.TEXT, max_w=w - 40)
        if cursor is not None:
            cx = rect.x + 20 + f.width(line[:cursor])
            cx = self.draw_preedit(c, s, f, cx, y)
            f.draw(c, "_", cx, y, P.ACCENT)
        y += f.cell_h + 14
        self.sfont.draw(c, hint, rect.x + 20, y, P.TEXT_DIM, max_w=w - 40)

    def draw_preedit(self, c, s, f, x: int, y: int) -> int:
        """What the IME is composing and has not committed yet (TEXTEDITING): drawn at the cursor in the accent colour,
        underlined; returns x after drawing. Also records the cursor position (the candidate window goes right below)."""
        pre = getattr(s, "ime_preedit", "") or ""
        s.ime_spot = (x, y + f.cell_h, f.cell_h)
        if not pre:
            return x
        x2 = f.draw(c, pre, x, y, P.ACCENT)
        pygame.draw.line(c, P.rgb(P.ACCENT), (x, y + f.cell_h), (x2 - 1, y + f.cell_h))
        return x2

    # ---------------------------------------------------------------- hover hints, notes, discoveries
    def draw_note_edit(self, c, s, ne) -> None:
        """The note box: titled with the name of the kind of item; Enter saves, Enter on an empty line deletes, Esc
        cancels."""
        f, sf = self.font, self.sfont
        title = ui("note.title", name=text(ne.title))
        hint = ui("note.hint")
        w = max(f.width(title) + 60, sf.width(hint) + 40, f.width(ne.text) + 80, 620)
        w = min(w, W - 40)
        h = f.cell_h * 3 + sf.cell_h + 60
        rect = pygame.Rect((W - w) // 2, MAP_Y + 50, w, h)
        self._box(c, rect, P.BG, P.ACCENT, 2)
        self._hit(s, rect, ("noop",))
        y = rect.y + 12
        f.draw(c, title, rect.x + 20, y, P.ACCENT, max_w=w - 40)
        y += f.cell_h + 12
        field = pygame.Rect(rect.x + 16, y - 4, w - 32, f.cell_h + 10)
        self._box(c, field, P.PANEL, P.PANEL_EDGE, 1)
        tx = f.draw(c, ne.text, rect.x + 24, y + 1, P.TEXT, max_w=w - 60)
        tx = self.draw_preedit(c, s, f, min(tx, rect.right - 40), y + 1)
        f.draw(c, "_", min(tx, rect.right - 40), y + 1, P.ACCENT)
        y += f.cell_h + 16
        sf.draw(c, hint, rect.x + 20, y, P.TEXT_DIM, max_w=w - 40)
        t = ui("note.ok")
        bw = f.width(t) + 28
        br = pygame.Rect(rect.right - bw - 16, rect.bottom - f.cell_h - 20, bw, f.cell_h + 10)
        self._box(c, br, P.PANEL, P.ACCENT, 1)
        f.draw(c, t, br.x + 14, br.y + 5, P.TEXT)
        self._hit(s, br, ("note_ok",))

    def draw_disc(self, c, s, p) -> None:
        """The discoveries list: tabs (All / Potions / Scrolls / Rings / Wands), each entry with its name and note.
        Covers the map area; the buttons below stay visible (clicking "discoveries" again closes it)."""
        from .controls import DISC_TABS
        f, sf = self.font, self.sfont
        rect = pygame.Rect(24, MAP_Y + 2, W - 48, L.BOTTOM_Y - MAP_Y - 4)
        self._box(c, rect, P.BG, P.ACCENT, 2)
        self._hit(s, rect, ("noop",))
        x0 = rect.x + 16
        f.draw(c, ui("disc.title"), x0, rect.y + 10, P.ACCENT)
        tx = x0 + f.width(ui("disc.title")) + 40
        for i, key in enumerate(DISC_TABS):
            name = ui("disc.tab." + key)
            r = pygame.Rect(tx - 10, rect.y + 6, f.width(name) + 20, f.cell_h + 10)
            if i == p.tab:
                self._box(c, r, P.PANEL, P.ACCENT, 1)
            f.draw(c, name, tx, rect.y + 11, P.TEXT if i == p.tab else P.TEXT_DIM)
            self._hit(s, r, ("disc", "tab", i))
            tx += r.w + 10
        rows = s.disc_entries(p.tab)
        lh = self.INV_ROW                   # fits a 32-pixel icon
        top = rect.y + f.cell_h + 26
        foot = sf.cell_h + 12
        p.view_rows = max(1, (rect.bottom - foot - top) // lh)
        p.scroll = max(0, min(p.scroll, max(0, len(rows) - p.view_rows)))
        p.sel = max(0, min(p.sel, max(0, len(rows) - 1)))
        name_w = (rect.w - 48) * 11 // 20
        y = top
        if not rows:
            f.draw(c, ui("disc.empty"), x0 + 8, y + 4, P.TEXT_DIM)
        for i in range(p.scroll, min(len(rows), p.scroll + p.view_rows)):
            e = rows[i]
            r = pygame.Rect(rect.x + 6, y, rect.w - 12, lh)
            if i == p.sel:
                c.fill(P.rgb(P.PANEL), r)
            tile = self.item_tile(e["line"])
            img = self.icon(tile) if tile else None
            if img is not None:
                c.blit(img, (x0, y + (lh - 32) // 2))
            ty = y + (lh - f.cell_h) // 2 + 1
            ICON = 32                       # icon width
            orig = e.get("orig")
            if orig is not None and text(orig) != text(e["msg"]):
                # The name follows the codex display name; when it differs from the game's, the game's name follows in grey
                nx = f.draw(c, text(e["msg"]), x0 + ICON + 10, ty, P.TEXT, max_w=name_w - ICON - 14)
                rest = x0 + name_w - nx - 16
                if rest > 40:
                    sf.draw(c, ui("disc.orig", name=text(orig)), nx + 8,
                            y + (lh - sf.cell_h) // 2, P.TEXT_DIM, max_w=rest)
            else:
                nx = f.draw(c, text(e["msg"]), x0 + ICON + 10, ty, P.TEXT, max_w=name_w - ICON - 14)
                rule = e.get("rule")
                rest = x0 + name_w - nx - 16
                if rule is not None and rest > 40:      # a weapon's damage dice (fixed rules)
                    sf.draw(c, ui(rule[0], **rule[1]), nx + 10, y + (lh - sf.cell_h) // 2, P.TEXT_DIM,
                            max_w=rest)
            if e["note"]:
                f.draw(c, e["note"], x0 + name_w + 10, ty, P.ACCENT, max_w=rect.right - x0 - name_w - 30)
            elif e.get("use"):                # without a note, what happened when it was last used (in grey)
                sf.draw(c, ui("use.last", turn=e.get("use_turn") or 0, what=e["use"]), x0 + name_w + 10,
                        y + (lh - sf.cell_h) // 2, P.TEXT_DIM, max_w=rect.right - x0 - name_w - 30)
            else:
                sf.draw(c, ui("disc.nonote"), x0 + name_w + 10, y + (lh - sf.cell_h) // 2,
                        P.DIM[P.TEXT_DIM], max_w=rect.right - x0 - name_w - 30)
            self._hit(s, r, ("disc", "row", i))
            y += lh
        t = ui("disc.help")
        if len(rows) > p.view_rows:
            t += "    " + ui("panel.footer", a=p.scroll + 1, b=min(len(rows), p.scroll + p.view_rows),
                           n=len(rows))
        sf.draw(c, t, x0, rect.bottom - sf.cell_h - 8, P.TEXT_DIM, max_w=rect.w - 32)

    def draw_text_panel(self, c, texts, cursor: int, footer: str | None = None) -> None:
        texts = list(texts)
        n = len(texts) + (1 if footer else 0)
        f, lh = self._panel_font(n)
        width = max([f.width(t) for t in texts] + [f.width(footer or "")]) + 32
        width = min(max(width, 120), W - 8)
        height = n * lh + 16
        rect = pygame.Rect(4, MAP_Y + 4, width, height)
        if rect.bottom > H - 4:
            rect.y = max(0, H - 4 - height)
        self._panel(c, rect)
        y = rect.y + 8
        for i, t in enumerate(texts):
            if i == cursor:
                c.fill(P.rgb(P.PANEL), pygame.Rect(rect.x + 4, y, rect.w - 8, lh))
            col = P.ACCENT if (t.startswith("--") and t.endswith("--")) or (
                t.startswith("——") and t.endswith("——")) else P.TEXT
            f.draw(c, t, rect.x + 16, y + (lh - f.cell_h) // 2 + 1, col, max_w=rect.w - 24)
            y += lh
        if footer:
            f.draw(c, footer, rect.x + 16, y + (lh - f.cell_h) // 2 + 1, P.TEXT_DIM,
                   max_w=rect.w - 24)

    # ---------------------------------------------------------------- the frontend's popups
    def draw_menu(self, c, s, m) -> None:
        f = self.font
        lh = f.cell_h + 10
        rows = list(m.items)
        title = label(m.title) if m.title is not None else None
        texts = [label(it.label) for it in rows]
        keyw = max([self.sfont.width(it.key) for it in rows if it.key] + [0])
        width = max([f.width(t) for t in texts] + [f.width(title or "")]) + keyw + 56
        width = min(max(width, 220), W - 16)
        extra = (lh if title else 0) + 16
        shown = m.fit((H - 8 - extra) // lh)
        height = len(shown) * lh + extra
        if m.anchor is not None:
            x, y = m.anchor
            x = min(max(4, x + 8), W - width - 4)
            y = min(max(4, y - lh // 2), H - height - 4)
        else:
            x, y = (W - width) // 2, max(MAP_Y + 8, (H - height) // 2 - 60)
        rect = pygame.Rect(x, y, width, height)
        self._box(c, rect, P.BG, P.ACCENT, 2)
        self._hit(s, rect, ("noop",))
        yy = y + 8
        if title:
            f.draw(c, title, x + 16, yy + 5, P.ACCENT, max_w=width - 32)
            yy += lh
        scrolls = len(shown) < len(rows)
        if scrolls:
            bar = pygame.Rect(x + width - 7, yy, 3, len(shown) * lh)
            c.fill(P.rgb(P.PANEL), bar)
            k = bar.h / float(len(rows))
            c.fill(P.rgb(P.PANEL_EDGE), (bar.x, bar.y + int(m.scroll * k), 3, max(6, int(len(shown) * k))))
        for i in shown:
            it, t = rows[i], texts[i]
            r = pygame.Rect(x + 4, yy, width - (14 if scrolls else 8), lh)
            if it.action is None:
                f.draw(c, t, x + 16, yy + 5, P.ACCENT if i == 0 else P.TEXT_DIM, max_w=width - 32)
            else:
                if i == m.sel:
                    c.fill(P.rgb(P.PANEL), r)
                f.draw(c, t, x + 16, yy + 5, P.TEXT, max_w=width - 32 - keyw)
                if it.key:
                    self.sfont.draw(c, it.key, r.right - 10 - self.sfont.width(it.key),
                                    yy + (lh - self.sfont.cell_h) // 2, P.TEXT_DIM)
                if s.ui and s.ui[-1] is m:
                    # ('menu', index) refers to the topmost menu: menus covered by it are not registered (otherwise a
                    # click could reach a menu underneath)
                    self._hit(s, r, ("menu", i))
            yy += lh

    def draw_msglog(self, c, s, p) -> None:
        """The message log (F3 / left click on the message area): covers the map and the bottom area; the message area at
        the top stays visible (click it again, click outside or Esc to close)."""
        rect = pygame.Rect(24, MAP_Y + 2, W - 48, H - MAP_Y - 8)
        self._box(c, rect, P.BG, P.ACCENT, 2)
        self._hit(s, rect, ("noop",))
        f = self.font
        f.draw(c, ui(p.title_key), rect.x + 20, rect.y + 10, P.ACCENT)
        lh = f.cell_h + 6
        top = rect.y + 10 + f.cell_h + 10
        rows = max(1, (rect.bottom - 40 - top) // lh)
        p.view_rows = rows
        p.scroll = max(0, min(p.scroll, max(0, len(p.lines) - rows)))
        y = top
        for item in p.lines[p.scroll:p.scroll + rows]:
            f.draw(c, text(item) if isinstance(item, Msg) else str(item), rect.x + 20, y, P.TEXT,
                   max_w=rect.w - 40)
            y += lh
        foot = ui("panel.footer", a=p.scroll + 1, b=min(len(p.lines), p.scroll + rows),
                  n=len(p.lines))
        self.sfont.draw(c, foot, rect.x + 20, rect.bottom - self.sfont.cell_h - 10, P.TEXT_DIM)


    def draw_textpanel(self, c, s, p) -> None:
        rect = pygame.Rect(40, 36, W - 80, H - 72)
        self._box(c, rect, P.BG, P.ACCENT, 2)
        self._hit(s, rect, ("noop",))
        f = self.font
        f.draw(c, ui(p.title_key), rect.x + 20, rect.y + 10, P.ACCENT)
        sf = self.sfont if (f.cell_h > 20 and p.kind != "msglog") else f   # the message log uses the normal size
        lh = sf.cell_h + 6
        top = rect.y + 10 + f.cell_h + 10
        rows = max(1, (rect.bottom - 40 - top) // lh)
        p.view_rows = rows
        p.scroll = max(0, min(p.scroll, max(0, len(p.lines) - rows)))
        y = top
        cols = (rect.x + 20, rect.x + 420, rect.x + 900)
        for item in p.lines[p.scroll:p.scroll + rows]:
            if isinstance(item, tuple):
                a, b, o = item
                sf.draw(c, ui(a), cols[0], y, P.TEXT, max_w=cols[1] - cols[0] - 10)
                sf.draw(c, b, cols[1], y, P.ACCENT, max_w=cols[2] - cols[1] - 10)
                if o:
                    sf.draw(c, ui("keyref.orig", k=o), cols[2], y, P.TEXT_DIM)
            else:
                t = text(item)
                head = getattr(item.rec, "id", "") == "fe.heading"
                sf.draw(c, t, cols[0], y, P.ACCENT if head else P.TEXT, max_w=rect.w - 40)
            y += lh
        foot = ui("panel.footer", a=p.scroll + 1, b=min(len(p.lines), p.scroll + rows),
                  n=len(p.lines))
        sf.draw(c, foot, rect.x + 20, rect.bottom - sf.cell_h - 10, P.TEXT_DIM)

    # ---------------------------------------------------------------- the settings screen
    def draw_settings(self, c, s, st) -> None:
        from .bindings import MAX_TRIGGERS
        from .settings_ui import TABS
        rect = pygame.Rect(24, 16, W - 48, H - 32)
        self._box(c, rect, P.BG, P.ACCENT, 2)
        self._hit(s, rect, ("noop",))
        f, sf = self.font, self.sfont
        x0 = rect.x + 20
        f.draw(c, ui("set.title"), x0, rect.y + 10, P.ACCENT)
        tx = x0 + f.width(ui("set.title")) + 40
        for i, t in enumerate(TABS):
            name = ui("set.tab." + t)
            r = pygame.Rect(tx - 10, rect.y + 6, f.width(name) + 20, f.cell_h + 10)
            if i == st.tab:
                self._box(c, r, P.PANEL, P.ACCENT, 1)
            f.draw(c, name, tx, rect.y + 11, P.TEXT if i == st.tab else P.TEXT_DIM)
            self._hit(s, r, ("settings", "tab", i))
            tx += r.w + 12
        lh = f.cell_h + 6
        top = rect.y + 20 + f.cell_h + 16 + sf.cell_h
        foot_h = 3 * (sf.cell_h + 8) + 10
        nrows = max(1, (rect.bottom - foot_h - top) // lh)
        st.view_rows = nrows
        rows = st.rows()
        st.scroll = max(0, min(st.scroll, max(0, len(rows) - nrows)))
        unbound = st.unbound()
        col_orig, col_cells, cell_w = x0 + 330, x0 + 440, 210
        if TABS[st.tab] == "keys":
            sf.draw(c, ui("set.col.func"), x0 + 8, top - sf.cell_h - 4, P.TEXT_DIM)
            sf.draw(c, ui("set.col.orig"), col_orig, top - sf.cell_h - 4, P.TEXT_DIM)
            for k in range(MAX_TRIGGERS):
                sf.draw(c, ui("set.col.trig", n=k + 1), col_cells + k * cell_w,
                        top - sf.cell_h - 4, P.TEXT_DIM)
        y = top
        for i in range(st.scroll, min(len(rows), st.scroll + nrows)):
            r = rows[i]
            line = pygame.Rect(x0 - 6, y, rect.w - 28, lh)
            sel = i == st.row
            if sel and r[0] != "fn":
                c.fill(P.rgb(P.PANEL), line)
            if r[0] == "fn":
                fid = r[1]
                col = P.WARN if fid in unbound else P.TEXT
                if sel:
                    c.fill(P.rgb(P.PANEL), pygame.Rect(x0 - 6, y, col_cells - x0, lh))
                f.draw(c, ui("fn." + fid), x0 + 8, y + 3, col, max_w=col_orig - x0 - 16)
                sf.draw(c, s.orig_key_name(fid), col_orig, y + (lh - sf.cell_h) // 2, P.TEXT_DIM)
                trigs = st.work.triggers(fid)
                for k in range(MAX_TRIGGERS):
                    cr = pygame.Rect(col_cells + k * cell_w, y + 1, cell_w - 10, lh - 2)
                    cap = st.capture_at == (fid, k)
                    edge = P.ACCENT if (sel and st.col == k) or cap else P.PANEL
                    self._box(c, cr, P.PANEL if cap else P.BG, edge, 1)
                    t = ui("set.press") if cap else (s.key_name(trigs[k]) if k < len(trigs)
                                                     else "-")
                    sf.draw(c, t, cr.x + 8, cr.y + (cr.h - sf.cell_h) // 2,
                            P.ACCENT if cap else (P.TEXT if k < len(trigs) else P.TEXT_DIM),
                            max_w=cr.w - 12)
                    self._hit(s, cr, ("settings", "cell", i, k))
                self._hit(s, pygame.Rect(x0 - 6, y, col_cells - x0, lh), ("settings", "row", i))
            elif r[0] == "hero_look":
                self._hit(s, line, ("settings", "row", i))
                self._draw_hero_looks(c, s, st, i, x0, y, lh, rect.right - 20)
            else:
                name, value, dim = self._setting_row(s, st, r)
                f.draw(c, name, x0 + 8, y + 3, P.TEXT_DIM if dim else P.TEXT, max_w=580)
                if value:
                    f.draw(c, value, x0 + 620, y + 3, P.TEXT_DIM if dim else P.ACCENT,
                           max_w=rect.right - x0 - 640)
                self._hit(s, line, ("settings", "row", i))
            y += lh
        if len(rows) > nrows:
            t = ui("panel.footer", a=st.scroll + 1, b=min(len(rows), st.scroll + nrows), n=len(rows))
            sf.draw(c, t, rect.right - 20 - sf.width(t), rect.y + 14 + f.cell_h, P.TEXT_DIM)
        # bottom: hints and buttons
        fy = rect.bottom - foot_h
        pygame.draw.line(c, P.rgb(P.PANEL), (rect.x + 4, fy), (rect.right - 4, fy))
        note = None
        if st.notice is not None:
            note = ui(st.notice[0], **st.notice[1])
        elif st.capture_at is not None:
            note = ui("set.capture", fn=ui("fn." + st.capture_at[0]))
        elif TABS[st.tab] == "keys" and unbound:
            note = ui("set.unbound", n=len(unbound))
        sf.draw(c, ui("set.help." + TABS[st.tab]), x0, fy + 8, P.TEXT_DIM, max_w=rect.w - 40)
        if note:
            sf.draw(c, note, x0, fy + 8 + sf.cell_h + 8, P.WARN, max_w=rect.w - 40)
        bx = rect.right - 20
        for key, act in (("set.cancel", "cancel"), ("set.save", "save")):
            t = ui(key)
            bw = f.width(t) + 28
            bx -= bw
            br = pygame.Rect(bx, rect.bottom - f.cell_h - 22, bw, f.cell_h + 12)
            self._box(c, br, P.PANEL, P.ACCENT if act == "save" else P.PANEL_EDGE, 1)
            f.draw(c, t, bx + 14, br.y + 6, P.TEXT)
            self._hit(s, br, ("settings", act))
            bx -= 12
        if st.dirty:
            sf.draw(c, ui("set.dirty"), x0, rect.bottom - sf.cell_h - 14, P.ACCENT)
        # dialogs: conflicts, confirming before leaving
        if st.conflict is not None:
            cf = st.conflict
            other = ui("fn." + cf["other"])
            msg = ui("set.conflict.auto" if cf["auto"] else "set.conflict",
                     key=s.key_name(cf["trig"]), other=other, fn=ui("fn." + cf["fid"]))
            fn = ui("fn." + cf["fid"])
            self._dialog(c, s, msg, [(ui("set.choice." + ch, fn=fn), ("settings", "choice", ch))
                                     for ch in st.conflict_choices()], cf["sel"])
        elif st.leaving:
            self._dialog(c, s, ui("set.leave"), [
                (ui("set.save"), ("settings", "leave", "save")),
                (ui("set.discard"), ("settings", "leave", "discard")),
                (ui("set.stay"), ("settings", "leave", "stay"))], 0)

    def _draw_hero_looks(self, c, s, st, i: int, x0: int, y: int, lh: int, right: int) -> None:
        """The "hero look" line of the General settings page: four names side by side, the selected one framed; those
        with images (a1, c3) in normal colours and clickable; those without images yet (d1, d2) dimmed with "(not
        available)" after them and no clickable area (clicking does nothing, no popup). When the line does not fit, the
        two unavailable ones use the smaller font first, then the whole line."""
        from .animdata import HERO_LOOKS, HERO_LOOKS_LOCKED
        f, sf = self.font, self.sfont
        f.draw(c, ui("set.hero_look"), x0 + 8, y + 3, P.TEXT, max_w=180)
        cur = st.gen.get("hero_look", "a1")
        looks = [(k, ui("set.hero_look." + k), False) for k in HERO_LOOKS]
        looks += [(k, ui("set.hero_look." + k) + ui("set.hero_look.locked"), True) for k in HERO_LOOKS_LOCKED]
        x = x0 + 8 + max(f.width(ui("set.hero_look")) + 32, 192)
        gap, pad = 16, 8

        def total(fonts):
            return sum(fonts[lk].width(t) + 2 * pad for _k, t, lk in looks) + gap * (len(looks) - 1)
        fonts = {False: f, True: f}
        if total(fonts) > right - x:
            fonts = {False: f, True: sf}
            if total(fonts) > right - x:
                fonts = {False: sf, True: sf}
        for k, t, locked in looks:
            ff = fonts[locked]
            w = ff.width(t) + 2 * pad
            box = pygame.Rect(x, y + 1, w, lh - 2)
            if k == cur and not locked:
                self._box(c, box, P.PANEL, P.ACCENT, 1)
            ff.draw(c, t, x + pad, y + (lh - ff.cell_h) // 2 + 1,
                    P.TEXT_DIM if locked else (P.ACCENT if k == cur else P.TEXT), max_w=right - x - pad)
            if locked:
                self._hit(s, box, ("noop",))       # covers this line's clickable area: clicking does nothing
            else:
                self._hit(s, box, ("settings", "look", i, k))
            x += w + gap

    def _setting_row(self, s, st, r):
        from .i18n import LANGUAGES, current_language
        k = r[0]
        yes, no = ui("set.on"), ui("set.off")
        if k == "lang":
            lk = s.key_hint("language") if hasattr(s, "key_hint") else ""  # the key that switches language, in the current preset (nothing when unbound)
            return ui("set.lang"), LANGUAGES[current_language()] + ("  (%s)" % lk if lk else ""), False
        if k == "auto_more":
            return ui("set.auto_more"), yes if st.gen.get("auto_more", True) else no, False
        if k == "walk_rate":
            return ui("set.walk_rate"), ui("set.steps", n=st.gen.get("walk_rate", 12)), False
        if k == "keyboard_only":
            return ui("set.keyboard_only"), yes if st.gen.get("keyboard_only", False) else no, False
        if k == "codex_open":
            return ui("set.codex_open"), "", False
        if k == "codex_all":
            cx = getattr(s, "codex", None)
            return ui("set.codex_all"), yes if cx is not None and cx.unlock_all else no, False
        if k == "anim":
            from .anim import anim_mode
            return ui("set.anim"), ui("set.anim." + anim_mode(st.gen.get("anim", "normal"))), False
        if k == "hero_look":
            return ui("set.hero_look"), ui("set.hero_look." + str(st.gen.get("hero_look", "a1"))), False
        if k == "minimap":
            return ui("set.minimap"), yes if st.gen.get("minimap", True) else no, False
        if k == "music":
            from .music import MUSIC_DIR, GAME_TRACK, find_track
            v = yes if st.gen.get("music", True) else no
            if find_track(MUSIC_DIR, GAME_TRACK) is None:
                v += ui("set.music.none")                # no track yet: it can still be switched, it just plays nothing
            return ui("set.music"), v, False
        if k == "music_volume":
            n = st.gen.get("music_volume", 20)
            bar = "[" + "#" * (n // 10) + "-" * (10 - n // 10) + "]"
            return ui("set.music_volume"), "%s %d%%" % (bar, n), False
        d = st.work.data
        if k == "preset":
            return ui("set.preset"), ui("preset." + d["preset"]), False
        if k == "run_mod":
            return ui("set.run_mod"), ui("mod." + st.work.modifier("run")), False
        if k == "careful_mod":
            return ui("set.careful_mod"), ui("mod." + st.work.modifier("careful")), False
        if k == "chord":
            return ui("set.chord"), yes if d["chord_diagonals"] else no, False
        if k == "chord_ms":
            return (ui("set.chord_ms"), ui("set.ms", n=d["chord_window_ms"]),
                    not d["chord_diagonals"])
        if k == "reset":
            return ui("set.reset", preset=ui("preset." + d["preset"])), "", False
        if k == "opt_open":
            return ui("set.opt_open"), "", False
        if k == "opt":
            name = r[1]
            cur = (s.view.settings if (st.in_game and s.view is not None
                                       and getattr(s.view, "settings", None)) else st.opts)
            v = cur.get(name)
            if st.edit is not None and st.edit[0] == name:
                v = st.edit[1] + "_"
            elif isinstance(v, bool):
                v = yes if v else no
            elif name == "inven":
                v = ui("set.inven." + str(v))
            return ui("set.opt." + name), str(v), st.in_game          # the internal names (terse etc.) are not shown after it
        return str(r), "", False

    def _dialog(self, c, s, msg: str, buttons, sel: int) -> None:
        f = self.font
        bw = [f.width(t) + 28 for t, _ in buttons]
        w = max(f.width(msg) + 60, sum(bw) + 12 * len(bw) + 40)
        w = min(w, W - 80)
        h = f.cell_h * 2 + 60
        rect = pygame.Rect((W - w) // 2, (H - h) // 2, w, h)
        self._box(c, rect, P.BG, P.WARN, 2)
        f.draw(c, msg, rect.x + 30, rect.y + 14, P.TEXT, max_w=w - 60)
        x = rect.right - 20
        for i in range(len(buttons) - 1, -1, -1):
            t, act = buttons[i]
            x -= bw[i]
            br = pygame.Rect(x, rect.bottom - f.cell_h - 24, bw[i], f.cell_h + 12)
            self._box(c, br, P.PANEL, P.ACCENT if i == sel else P.PANEL_EDGE, 1)
            f.draw(c, t, x + 14, br.y + 6, P.TEXT)
            self._hit(s, br, act)
            x -= 12

    # ---------------------------------------------------------------- other screens
    def big_font(self):
        if self._big is None:
            from .assets import Font
            self._big = Font(scale=8)
        return self._big

    def _center(self, c, t: str, y: int, color: int, font=None) -> None:
        font = font or self.font
        font.draw(c, t, max(0, (W - font.width(t)) // 2), y, color)

    def _title_art(self, c) -> None:
        big = self.big_font()
        self._center(c, ui("title.name"), 60, P.ACCENT, big)
        self._center(c, ui("title.subtitle"), 150, P.TEXT_DIM)
        row = ["mon_" + ch for ch in "BKOSZTHVDJ"] + ["item_amulet"]
        total = len(row) * 40
        x = (W - total) // 2 + 4
        for name in row:
            c.blit(self.icon(name), (x, 190))       # the amulet is a native 32-pixel icon; monsters use their standing 32-pixel frame
            x += 40

    def draw_title(self, c, s) -> None:
        self._title_art(c)
        labels = s.title_labels()
        y = 260
        step = 36
        lw = max(self.font.width("> " + t + "  ") for t in labels)
        x0 = (W - lw) // 2
        for i, t in enumerate(labels):
            sel = i == s.menu
            self.font.draw(c, ("> " if sel else "  ") + t, x0, y, P.TEXT if sel else P.TEXT_DIM)
            self._hit(s, (x0 - 10, y - 6, lw + 20, step - 4), ("title", i))
            y += step
        if s.notice:
            col = P.INFO if getattr(s, "notice_style", "warn") == "info" else P.WARN
            self._center(c, s.notice, y + 6, col)
        lk = s.key_hint("language") if hasattr(s, "key_hint") else ""      # the key that switches language, in the current preset
        lang = ui("title.keys.lang", key=lk) if lk else ui("title.keys.lang.nokey")
        self._center(c, ui("title.keys", lang=lang), H - 64, P.DIM[P.TEXT_DIM])
        from .version import version_text
        self._center(c, ui("title.version") + "    " + version_text(), H - 34, P.DIM[P.TEXT_DIM])

    def draw_first(self, c, s) -> None:
        """First start: choosing the key preset (Modern keys by default)."""
        self._title_art(c)
        self._center(c, ui("first.question"), 250, P.TEXT)
        y = 300
        for i, p in enumerate(s.FIRST_ITEMS):
            sel = i == s.menu
            r = pygame.Rect(160, y - 8, W - 320, 2 * self.font.cell_h + 30)
            self._box(c, r, P.PANEL if sel else P.BG, P.ACCENT if sel else P.PANEL_EDGE,
                      2 if sel else 1)
            self.font.draw(c, ("> " if sel else "  ") + ui("preset." + p), r.x + 20, y, P.TEXT)
            self.sfont.draw(c, ui("first.desc." + p), r.x + 56, y + self.font.cell_h + 8,
                            P.TEXT_DIM, max_w=r.w - 80)
            self._hit(s, r, ("first", i))
            y += r.h + 16
        self._center(c, ui("first.keys"), H - 64, P.DIM[P.TEXT_DIM])

    def draw_load(self, c, s) -> None:
        self._center(c, ui("load.title"), 40, P.ACCENT)
        y = 90
        f = self.font
        step = max(22, f.cell_h + 2)
        for i, name in enumerate(s.saves[:20]):
            sel = i == s.menu
            label_ = ("> " if sel else "  ") + name
            f.draw(c, label_, 360, y, P.TEXT if sel else P.TEXT_DIM)
            self._hit(s, (340, y - 2, W - 680, step), ("loadrow", i))
            y += step
        self._center(c, ui("load.keys"), H - 40, P.DIM[P.TEXT_DIM])

    def draw_end(self, c, s) -> None:
        page = s.end_pages[s.end_page]
        texts = [s.end_text(m) for m in page]
        hl = s.end_highlight()
        while texts and not texts[-1].strip():
            texts.pop()
        lead = 0
        while texts and not texts[0].strip() and len(texts) > 1:
            texts.pop(0)
            lead += 1
        f, lh = self._panel_font(max(len(texts), 1) + 2)
        width = max((f.width(t.rstrip()) for t in texts), default=1)
        x0 = max(TEXT_PAD, (W - width) // 2)
        y0 = max(8, (H - 40 - len(texts) * lh) // 2)
        for i, t in enumerate(texts):
            col = P.ACCENT if (hl is not None and i + lead == hl) else P.TEXT
            f.draw(c, t.rstrip(), x0, y0 + i * lh, col)
        if getattr(s, "watch", None) is not None:
            self.draw_watch_end(c, s)            # watching: watch again / back
            return
        self._center(c, ui("end.continue"), H - 30, P.ACCENT)
        if getattr(s, "end_log", None):
            self.draw_keep_button(c, s)

    def draw_keep_button(self, c, s) -> None:
        """"Keep this game forever" at the bottom right of the result screen (grey "Kept" after copying, with a line
        below saying where it was copied)."""
        f, sf = self.font, self.sfont
        kept = bool(s.end_kept)
        t = ui("end.kept") if kept else ui("end.keep") + ui("end.keep.key", key=s.END_KEEP_KEY.upper())
        w = f.width(t) + 32
        r = pygame.Rect(W - w - 24, H - 116, w, f.cell_h + 16)
        hover = s.hover is not None and s.hover[0] == "keeplog"
        self._box(c, r, P.BG if kept else P.PANEL, P.PANEL_EDGE if kept else (P.ACCENT if hover else P.INFO),
                  1 if kept else 2)
        f.draw(c, t, r.x + 16, r.y + 8, P.TEXT_DIM if kept else P.TEXT)
        if not kept:
            self._hit(s, r, ("keeplog",))
        note = None
        if kept:
            note, col = ui("end.kept.where", path=s.end_kept), P.INFO
        elif s.end_keep_err:
            note, col = ui("end.keep.failed", err=s.end_keep_err), P.WARN
        if note:
            for k, ln in enumerate(self.wrap(sf, note, W - 48)[:2]):
                sf.draw(c, ln, W - 24 - sf.width(ln), r.bottom + 4 + k * (sf.cell_h + 2), col)

    # ================================================================ watching recorded games (frontend/watch.py)
    def draw_watchlist(self, c, s) -> None:
        """Two-column list: "Kept forever" on the left, "Recent games" on the right. Each line: date time, character
        name, result, level, player."""
        from .watch import row_text
        wl = s.wl
        f, sf = self.font, self.sfont
        self._center(c, ui("watch.title"), 22, P.ACCENT)
        gap = 24
        colw = (W - 3 * gap) // 2
        top = 64
        lh = f.cell_h + 8
        box_h = 44 + s.WL_ROWS * lh + 8
        for col in (0, 1):
            x = gap + col * (colw + gap)
            rows = wl["cols"][col]
            active = col == wl["col"]
            rect = pygame.Rect(x, top, colw, box_h)
            self._box(c, rect, P.BG, P.ACCENT if active else P.PANEL_EDGE, 2 if active else 1)
            head = ui("watch.col.kept" if col == 0 else "watch.col.recent", n=len(rows))
            f.draw(c, head, x + 16, top + 10, P.ACCENT if active else P.TEXT_DIM)
            self._hit(s, (x, top, colw, 40), ("wlcol", col))
            y = top + 44
            if not rows:
                f.draw(c, ui("watch.col.empty"), x + 16, y + 4, P.DIM[P.TEXT_DIM])
                if col == 0:
                    yy = y + lh + 8
                    for ln in self.wrap(sf, ui("watch.col.kept_hint"), colw - 32):
                        sf.draw(c, ln, x + 16, yy, P.TEXT_DIM)
                        yy += sf.cell_h + 4
                continue
            first = wl["scroll"][col]
            for i in range(first, min(len(rows), first + s.WL_ROWS)):
                r = pygame.Rect(x + 6, y, colw - 12, lh - 2)
                sel = i == wl["sel"][col]
                if sel:
                    self._box(c, r, P.PANEL, P.ACCENT if active else P.PANEL_EDGE, 1)
                t = row_text(rows[i])
                tf = f if f.width(t) <= r.w - 20 else sf
                col_t = P.ACCENT if rows[i]["result"] == "won" else (P.TEXT if (sel or active) else P.TEXT_DIM)
                tf.draw(c, t, r.x + 10, r.y + (r.h - tf.cell_h) // 2, col_t, max_w=r.w - 20)
                self._hit(s, r, ("wlrow", col, i))
                y += lh
            if len(rows) > s.WL_ROWS:                 # scroll bar
                bar = pygame.Rect(rect.right - 8, top + 44, 4, s.WL_ROWS * lh)
                c.fill(P.rgb(P.PANEL), bar)
                hh = max(12, bar.h * s.WL_ROWS // len(rows))
                yy = bar.y + (bar.h - hh) * first // max(1, len(rows) - s.WL_ROWS)
                c.fill(P.rgb(P.PANEL_EDGE), pygame.Rect(bar.x, yy, bar.w, hh))
        if getattr(s, "wl_notice", None):
            self._center(c, s.wl_notice, top + box_h + 10, P.WARN)
        self._center(c, ui("watch.list.keys"), H - 34, P.DIM[P.TEXT_DIM])

    WATCH_BUTTONS = (
        (("pause", "watch.btn.pause", "Space"), ("step", "watch.btn.step", "→"), ("bar", "watch.btn.bar", "H")),
        (("slower", "watch.btn.slower", "-"), ("faster", "watch.btn.faster", "+"),
         ("thoughts", "watch.btn.thoughts", "T")),
        (("next", "watch.btn.next", "N"), ("levels", "watch.btn.levels", "L"),
         ("near_end", "watch.btn.near_end", "E")),
        (("restart", "watch.btn.restart", "R"), ("back", "watch.btn.back", "Esc")),
    )

    def draw_watch_panel(self, c, s) -> None:
        """The button area becomes the playback controls: two lines of status at the top (playing / paused, speed, step,
        level, turn) and a progress bar, then 4 rows of buttons (the keyboard key in small text at the top right)."""
        st = s.watch_status()
        w = s.watch
        x, y, bw, bh = L.side_x(False)[2], L.BOT_Y, L.SIDE_W, L.BOT_H
        f, sf = self.font, self.sfont
        kf = self.a.small
        if st["phase"] == "done" or w.error:
            state, scol = "watch.st.done", P.TEXT_DIM
        elif st["paused"]:
            state, scol = "watch.st.paused", P.TEXT
        else:
            state, scol = "watch.st.playing", P.INFO
        t1 = ui(state) + "   " + ui("watch.st.speed", x="%g" % st["speed"])
        f.draw(c, t1, x + 2, y - 2, scol, max_w=bw - 4)
        t2 = ui("watch.st.pos", i=st["idx"], n=st["total"], lv=st["level"], t=st["turn"])
        y2 = y + f.cell_h + 1
        sf.draw(c, t2, x + 2, y2, P.TEXT_DIM, max_w=bw - 4)
        py = y2 + sf.cell_h + 4
        bar = pygame.Rect(x, py, bw, 6)
        c.fill(P.rgb(P.PANEL), bar)
        if st["total"]:
            c.fill(P.rgb(P.INFO), pygame.Rect(x, py, bw * st["idx"] // st["total"], 6))
        by = py + 12
        gap = 4
        rows = self.WATCH_BUTTONS
        rh = (y + bh - by - gap * (len(rows) - 1)) // len(rows)
        for ri, row in enumerate(rows):
            cw = (bw - gap * (len(row) - 1)) // len(row)
            for ci, (act, key, k) in enumerate(row):
                r = pygame.Rect(x + ci * (cw + gap), by + ri * (rh + gap), cw, rh)
                lab = key
                dim = False
                if act == "pause" and st["paused"]:
                    lab = "watch.btn.play"
                if act == "thoughts":
                    if not st["thoughts"]:
                        lab = "watch.btn.thoughts.off"
                    dim = not st["has_thoughts"]
                if act == "pause" and (st["phase"] == "done" or w.error):
                    dim = True
                on = r.collidepoint(*getattr(s, "mouse", (-1, -1)))
                self._box(c, r, P.PANEL, P.ACCENT if on else P.PANEL_EDGE, 2 if on else 1)
                name = ui(lab)
                kw = kf.width(k) + 6
                tf = f if f.width(name) <= r.w - kw - 6 else sf
                tf.draw(c, name, r.x + max(3, (r.w - kw - tf.width(name)) // 2 + 2),
                        r.y + (r.h - tf.cell_h) // 2 + 1, P.TEXT_DIM if dim else P.TEXT, max_w=r.w - kw - 4)
                kf.draw(c, k, r.right - 3 - kf.width(k), r.y + 3, P.TEXT_DIM)
                self._hit(s, r, ("watch", act))

    THOUGHT_W = 460

    def _far_corner(self, s, w: int, h: int) -> pygame.Rect:
        """Room for a box of this size in the corner of the map area farthest from the hero, never over the hero or
        the cells around him, and not over the minimap."""
        rx, ry, rw, rh = s.cell_box(*s.hero_pos()) if s.hero_pos() is not None else (W // 2, MAP_Y + 176, 0, 0)
        top, bottom = MAP_Y + 6, STATUS_Y - 6 - h
        corners = [(16, top), (W - w - 16, top), (16, bottom), (W - w - 16, bottom)]
        if s.minimap_shown():
            del corners[1]
        near = pygame.Rect(rx - rw, ry - rh, 3 * rw, 3 * rh)
        free = [p for p in corners if not pygame.Rect(*p, w, h).colliderect(near)] or corners
        hx, hy = rx + rw // 2, ry + rh // 2
        best = max(free, key=lambda p: (p[0] + w / 2 - hx) ** 2 + (p[1] + h / 2 - hy) ** 2)
        return pygame.Rect(*best, w, h)

    def draw_thought(self, c, s) -> None:
        """Why the computer chose the step just played: a small box in a corner of the map."""
        th = s.watch.thought() if s.watch_thoughts else ""
        if not th:
            return
        f = self.font
        w, lh = self.THOUGHT_W, f.cell_h + 4
        lines = self.wrap(f, th, w - 28)[:5]
        h = (len(lines) + 1) * lh + 16
        if s.overlay() is None:
            r = self._far_corner(s, w, h)
        else:                                       # the pack list and other texts lie at the top: stay below them
            r = pygame.Rect(16, STATUS_Y - 6 - h, w, h)
        self._box(c, r, P.BG, P.INFO, 2)
        self.sfont.draw(c, ui("watch.thought"), r.x + 14, r.y + 8, P.INFO)
        for i, ln in enumerate(lines):
            f.draw(c, ln, r.x + 14, r.y + 8 + (i + 1) * lh, P.TEXT, max_w=w - 24)

    def draw_watch_notice(self, c, s) -> None:
        """While the control bar is shown: a line about playback (the recording ended, another version, an error, ...),
        floating below the middle of the map area."""
        w = s.watch
        if w is None or not s.watch_bar or w.notice is None:
            return
        key, args = w.notice
        warn = key in ("watch.broken", "watch.version")
        f = self.font
        lines = self.wrap(f, ui(key, **args), W - 160)
        lh = f.cell_h + 6
        bw = max(f.width(x) for x in lines) + 32
        r = pygame.Rect((W - bw) // 2, STATUS_Y - len(lines) * lh - 20, bw, len(lines) * lh + 12)
        col = P.WARN if warn else P.INFO
        self._box(c, r, P.BG, col, 2)
        yy = r.y + 6
        for ln in lines:
            f.draw(c, ln, r.x + (bw - f.width(ln)) // 2, yy + (lh - f.cell_h) // 2, col)
            yy += lh

    def draw_watch_end(self, c, s) -> None:
        """The watch result screen: page number and the "Watch again" / "Back" buttons."""
        f, sf = self.font, self.sfont
        n = len(s.end_pages)
        if n > 1:
            self._center(c, ui("watch.end.page", i=s.end_page + 1, n=n), H - 92, P.TEXT_DIM, sf)
        labels = [(ui("watch.end.restart", key="R"), "restart"), (ui("watch.end.back"), "back")]
        widths = [f.width(t) + 40 for t, _a in labels]
        x = (W - sum(widths) - 24) // 2
        for (t, act), bw in zip(labels, widths):
            r = pygame.Rect(x, H - 62, bw, f.cell_h + 16)
            self._box(c, r, P.PANEL, P.INFO if act == "restart" else P.PANEL_EDGE, 2)
            f.draw(c, t, r.x + 20, r.y + 8, P.TEXT)
            self._hit(s, r, ("watch", act))
            x += bw + 24
