"""Frontend input: key bindings, hold to walk, mouse, popup menus. Does not depend on pygame.

A mixin of Session: every input method ends up calling Session.press(original keys), so core only receives original
keys and the recording only holds original keys. What the frontend decides from comes only from view() (screen
characters, pack letters and type characters, what is in use). The interface never hides, greys out or filters
actions by properties the player cannot see (curses, charges, real names, ...); menus list entries by visible type only.
"""

from __future__ import annotations

from collections import deque
from types import SimpleNamespace

from core import Rec

from . import layout as L
from .bindings import BY_ID, DIR_DELTA, DELTA_DIR, HOLD_DELAY, MOVE_KEYS, Bindings, HoldRunner
from collections import Counter
from .i18n import Msg, ui
from .itemicons import kind_key
from .notes import (ALL_TYPES, MAX_NOTE, NOTE_TYPES, OTHER_TYPES, fit_width,
                    kind_of_line, line_key, note_key, stick_kind_of)
from .keys import raw_char
from . import rules

ESC = "\x1b"
CONTINUE = ("space", "enter")
NAV = {"up": "up", "kp8": "up", "down": "down", "kp2": "down", "left": "left", "kp4": "left",
       "right": "right", "kp6": "right", "pageup": "pgup", "pagedown": "pgdn", "home": "home",
       "end": "end"}
MOVE_NAV = {"up": "up", "down": "down", "left": "left", "right": "right"}

# Screen character -> the answer of the original '/' command (the table of command.c identify(); static rules, the
# frontend keeps its own copy and never sends '/' to core)
IDENT = {"|": "wall of a room", "-": "wall of a room", "*": "gold", "%": "a staircase", "+": "door",
         ".": "room floor", "@": "you", "#": "passage", "^": "trap", "!": "potion", "?": "scroll",
         ":": "food", ")": "weapon", "]": "armor", ",": "the Amulet of Yendor", "=": "ring",
         "/": "wand or staff"}
MONSTER_NAMES = ("aquator", "bat", "centaur", "dragon", "emu", "venus flytrap", "griffin",
                 "hobgoblin", "ice monster", "jabberwock", "kestrel", "leprechaun", "medusa",
                 "nymph", "orc", "phantom", "quagga", "rattlesnake", "snake", "troll",
                 "black unicorn", "vampire", "wraith", "xeroc", "yeti", "zombie")
ITEM_CHARS = set("!?:)]=/*,")

CALLABLE, R_OR_S = -1, -2


def type_ok(item_type, type_char: str) -> bool:
    """The filter of pack.c inventory() (which items the original lists when * is pressed): type character only."""
    if not item_type:
        return True
    if item_type == type_char:
        return True
    if item_type == CALLABLE and type_char not in (":", ","):
        return True
    if item_type == R_OR_S and type_char in ("=", "/"):
        return True
    return False


def whatis(ch: str) -> Rec | None:
    """The answer (record) of the original '/' command for a character on screen; None for a blank cell."""
    if ch == " " or not ch:
        return None
    if "A" <= ch <= "Z":
        desc = Rec("w", {"c": "monster", "s": MONSTER_NAMES[ord(ch) - 65]})
    else:
        desc = Rec("w", {"c": "ident", "s": IDENT.get(ch, "unknown character")})
    return Rec("what", {"ch": ch, "desc": desc})


def whatis_msg(ch: str) -> Msg | None:
    r = whatis(ch)
    if r is None:
        return None
    from .i18n import render
    return Msg(render(r, "en"), r)


class MenuItem:
    def __init__(self, label, action=None, key: str = "", desc=None):
        self.label = label        # a Msg, or (UI text key, arguments): the text is fetched in the current language when drawn
        self.action = action      # None = a heading line that cannot be chosen
        self.key = key            # key hint shown on the right (already display text)
        self.desc = desc          # description shown while selected (hovered): (UI text key, arguments) or None


class Menu:
    """A popup menu. kind: ctx (right click / clicking yourself / clicking a trap), item (a pack item), game (the Esc
    menu), use (choosing an item for "use")."""

    def __init__(self, kind: str, title, items, anchor=None) -> None:
        self.kind = kind
        self.title = title
        self.items = items
        self.anchor = anchor
        self.sel = next((i for i, it in enumerate(items) if it.action is not None), 0)
        self.scroll = 0                     # first entry shown, when not all of them fit on the screen
        self.view_rows = len(items)         # how many fit, see fit()
        self.follow = True                  # keep the selected entry in view (the wheel looks elsewhere)

    def move(self, d: int) -> None:
        n = len(self.items)
        for k in range(1, n + 1):
            j = (self.sel + d * k) % n
            if self.items[j].action is not None:
                self.sel = j
                self.follow = True
                return

    def page(self, d: int) -> None:
        """PgUp / PgDn: a screenful up or down, without going round at the ends."""
        rows = [i for i, it in enumerate(self.items) if it.action is not None]
        want = self.sel + d * max(1, self.view_rows - 1)
        ahead = [i for i in rows if (i >= want if d > 0 else i <= want)]
        if rows:
            self.sel = (min(ahead) if d > 0 else max(ahead)) if ahead else rows[-1 if d > 0 else 0]
            self.follow = True

    def scroll_by(self, d: int) -> None:
        self.follow = False
        self.scroll = max(0, min(len(self.items) - self.view_rows, self.scroll + d))

    def fit(self, rows: int) -> range:
        """The entries to draw when at most `rows` of them fit on the screen."""
        self.view_rows = min(len(self.items), rows)
        if self.follow:
            self.scroll = max(self.sel - self.view_rows + 1, min(self.scroll, self.sel))
        self.scroll = max(0, min(self.scroll, len(self.items) - self.view_rows))
        return range(self.scroll, self.scroll + self.view_rows)


class TextPanel:
    """Key reference, message log: scrollable text. Each entry of lines is a Msg or three columns (left, middle, right)."""

    def __init__(self, kind: str, title_key: str, lines) -> None:
        self.kind = kind
        self.title_key = title_key
        self.lines = list(lines)
        self.scroll = 0
        self.view_rows = 20                 # updated by the renderer to the real line height

    def move(self, d: int) -> None:
        top = max(0, len(self.lines) - self.view_rows)
        self.scroll = max(0, min(top, self.scroll + d))


class NoteEdit:
    """The note box: edit the note of one kind of item. Enter saves (Enter on an empty line deletes the note), Esc
    cancels. The input method is enabled while the box is open (so Chinese can be typed). Display names are given in
    the codex instead."""

    kind = "note"

    def __init__(self, key: str, item_kind: str, title: Msg, text: str = "") -> None:
        self.key = key
        self.item_kind = item_kind
        self.title = title
        self.text = text or ""


# Pace of continuous searching ("search until ..." menu, holding the search key / button): the first turn is normal,
# a search and then a pause of SEARCH_FIRST_GAP seconds (the question mark pops up); after that SEARCH_FAST_RATE turns
# per second, at most SEARCH_BURST per frame. Each turn still sends the original s one at a time and checks one at a
# time whether to stop; once stopped it is back to the normal pace (nothing more is sent automatically)
SEARCH_FIRST_GAP = 0.25
SEARCH_FAST_RATE = 120.0
SEARCH_BURST = 4
SEARCH_HOLD_DELAY = 0.3   # holding the search key / button longer than this = continuous search, released = stop
REST_MAX = 3000           # at most this many at once (a change of hunger state takes about two thousand turns at most)
SEARCH_MAX = 300          # "search until something is found" searches at most this many turns


DISC_TABS = ("all", "!", "?", "=", "/", "other")


class DiscPanel:
    """The discoveries list: shown directly, with All / Potions / Scrolls / Rings / Wands tabs at the top.
    Its content comes only from view().discoveries (what the original's D command can list: kinds that are known or
    have been called something) and the kinds the player has written notes for; each entry is followed by that kind's
    note, and clicking an entry (or Enter) edits the note. Sends no keys to core."""

    kind = "disc"

    def __init__(self) -> None:
        self.tab = 0
        self.sel = 0
        self.scroll = 0
        self.view_rows = 14


def _sgn(n: int) -> str:
    return "%+d" % n


class ControlsMixin:
    # ================================================================ initialisation (called by Session.__init__)
    def _init_controls(self, bindings: Bindings | None) -> None:
        if bindings is None:
            bindings = Bindings(self.settings.keys if self.settings is not None else None)
        self.bindings = bindings
        self.hold = HoldRunner()
        self.hold.configure(bindings.data["chord_diagonals"], bindings.data["chord_window_ms"])
        self.ui: list = []              # stack of popups / panels (the top one receives input)
        self.hits: list = []            # clickable areas registered by the renderer (rect, action); the last drawn is on top
        self.hits_state = None          # hit_state() at registration
        self.hover = None
        self.hint = None                # a one-off hint (UI text)
        self.msglog = deque(maxlen=400)
        self.autofill: dict = {}
        self.pin = None                # the map cell pinned by a left click (y, x)
        self.pin_item = None            # the item pinned by a left click on a pack cell / the equipment bar (letter, 'grid'/'equip')
        self.pick_flash = None          # picked up an item that has a note / display name: {letter, lines, until}
        self.turn_flash = None          # the turn count on the status line just changed: {"until": time or None} (a soft highlight)
        self.want_fullscreen = False
        self.note_flash = None          # the line shown when an item with a note is picked up (UI text key, arguments)
        self.resting = None             # "rest until ..." / "search ..." in progress: {goal, n, limit, next, ...}
        self.nav_hold = None            # up / down held in a panel: {trig, top, next} (keeps moving the selection until released)
        self.search_hold = None         # search key / button held: {trig, t (time pressed, None = set at the next tick), stopped}
        self.foot = None                # (hero position, screen character underfoot or None): inferred from the screen only, for right-clicking yourself
        self.mouse = (0, 0)             # last mouse position (canvas coordinates; where hover boxes go)
        self.ime_preedit = ""           # what the IME is composing and has not committed yet (TEXTEDITING)
        from .anim import Animator
        from .animevents import UnitTracker
        self.anim = Animator()          # all animations (frontend only)
        self.units = UnitTracker()      # whether each visible monster has moved since it was seen (chooses poses)
        self.ime_spot = None            # canvas position of the text cursor (x, bottom of the text, text height), filled in by the renderer
        from .camera import Camera
        self.cam = Camera()             # the map camera (follows the hero, dragging)
        self.drag = None                # dragging the main view with the left button: dict (see _drag_begin)
        # Decorative light (the light orb records are saved in the save's side file), which way the hero faces (only
        # from the directions walked / attacked), and the clock of things that keep moving in the scenery
        from .lights import LightState
        self.lights = LightState()
        self.hero_face = 1
        self.ambient_periods = ()       # filled in by the renderer: which constantly moving things were drawn last frame (periods, ms)
        self._amb_now = 0.0
        self._amb_seen = None

    def _reset_controls(self) -> None:
        if getattr(self, "cam", None) is not None:
            self.cam.free = False
            self.cam.anchor = None
            self.cam.snap()
        if getattr(self, "lights", None) is not None:
            self.lights.reset()
        self.hero_face = 1
        self.ambient_periods = ()
        self.drag = None
        self.hold.cancel()
        if getattr(self, "anim", None) is not None:
            self.anim.clear()
        if getattr(self, "units", None) is not None:
            self.units.reset()
        self.autofill = {}
        self.pin = None
        self.pin_item = None
        self.pick_flash = None
        self.turn_flash = None
        self.hover = None
        self.hint = None
        self.note_flash = None
        self.resting = None
        self.search_hold = None
        self.msglog.clear()
        self.ui = []

    def apply_bindings(self, b: Bindings) -> None:
        self.bindings = b
        self.hold.configure(b.data["chord_diagonals"], b.data["chord_window_ms"])

    def hit_state(self) -> tuple:
        """The screen state when clickable areas were registered. When the state changed (a popup opened or closed,
        the mode changed, the game advanced, ...) and nothing has been redrawn yet, the old areas are void, so a click
        right after Esc closed a menu in the same group of events does not land on a menu item that no longer exists."""
        top = self.ui[-1] if self.ui else None
        g = self.game
        return (self.mode, len(self.ui), id(top), getattr(top, "tab", None),
                getattr(top, "scroll", None), getattr(top, "chapter", None),
                self.more_active, self.modal is not None,
                g.waiting.kind if g is not None else None,
                len(g.recording.chunks) if g is not None else 0, self.menu)

    @property
    def modern(self) -> bool:
        return self.bindings.preset == "modern"

    # ================================================================ state
    def at_command(self) -> bool:
        return (self.mode == "play" and self.game is not None and not self.game.over
                and self.modal is None and not self.more_active
                and self.game.waiting.kind == "command")

    def hero_pos(self):
        if self.view is None:
            return None
        for y in range(1, 23):
            x = self.view.screen[y].find("@")
            if x >= 0:
                return (y, x)
        return None

    def screen_char(self, y: int, x: int) -> str:
        row = self.view.screen[y] if self.view else ""
        return row[x] if 0 <= x < len(row) else " "

    def inv_line(self, letter: str):
        if self.view is None:
            return None
        for l in self.view.inventory:
            if l.letter == letter:
                return l
        return None

    def wielding_bow(self) -> bool:
        """Holding a bow (weapon kind visible in the equipment bar): the "throw" button and menu item read "fire",
        and still send the original t."""
        if self.view is None:
            return False
        return any(l.in_use == "weapon" and kind_key(l) == ("weapon", "short bow")
                   for l in self.view.inventory)

    def arrow_letters(self) -> list:
        """The letters of the arrow stacks in the pack (by the visible kind name arrow)."""
        if self.view is None:
            return []
        return [l.letter for l in self.view.inventory if kind_key(l) == ("weapon", "arrow")]

    def fire_autofill(self) -> dict:
        """Firing: when core asks what to throw and the pack has exactly one stack of arrows, answer it automatically;
        with several stacks or none, no automatic answer (the item popup opens for the player to choose or cancel)."""
        arrows = self.arrow_letters()
        return {"item": arrows[0]} if len(arrows) == 1 else {}

    def button_label_key(self, b) -> str:
        return b.label_key

    # ---------------------------------------------------------------- layout of the bottom area
    @property
    def kb_only(self) -> bool:
        """Keyboard-only mode (General settings page, off by default): no button area, equipment bar + pack centred."""
        return bool(getattr(self, "prefs", {}).get("keyboard_only", False))

    def bottom(self) -> L.Bottom:
        """The pack's block positions depend on the pack's contents (L.Bottom); cached by (letters and types of the
        pack lines, keyboard-only mode)."""
        inv = self.view.inventory if self.view is not None else ()
        key = (tuple((l.letter, l.type_char) for l in inv), self.kb_only)
        c = getattr(self, "_bottom", None)
        if c is None or c[0] != key:
            c = self._bottom = (key, L.Bottom(inv, self.kb_only))
        return c[1]

    def inv_rect(self, letter: str):
        return self.bottom().cells.get(letter)

    # ================================================================ camera
    # Only changes "where we look": sends no keys, not recorded, does not touch the game state. The only source is the
    # screen of view() (the hero = the @ on screen).
    DRAG_START = 6                  # moving more than this many canvas pixels with the left button held counts as dragging (releasing within it is still a click)

    DETECT_KINDS = {"$": "magic", ":": "food"}

    def detect_marks(self) -> tuple:
        """The marks of a potion of magic detection / scroll of food detection: while core shows that full 24-line
        screen (overlay() 'map'), the '$' (magic) and ':' (food) on rows 1-22 -> ((row, column, character), ...); () when
        it is not open. Only the characters of that screen, exactly what the original's blank screen shows (things
        carried by monsters are drawn at the monster's position without further explanation); the map is drawn from
        the player's own screen memory as usual. Gone once the --More-- is dismissed and not remembered (as in the
        original). Cached per view."""
        v = self.view
        if v is None or self.mode != "play":
            return ()
        c = getattr(self, "_detect_cache", None)
        if c is not None and c[0] is v and c[1] == self.more_active and c[2] is self.modal:
            return c[3]
        out = ()
        ov = self.overlay()
        if ov is not None and ov[0] == "map":
            out = tuple((y, x, ch) for y, row in enumerate(ov[1][1:23], 1) for x, ch in enumerate(row)
                        if ch in self.DETECT_KINDS)
        self._detect_cache = (v, self.more_active, self.modal, out)
        return out

    def zone_target(self, zone):
        """Where a click on one of the minimap's nine blocks goes right now (the zone_info format of
        frontend/zones.py; None = the click does nothing). While the detection marks are shown, a block with marks goes
        to the middle of the marks' bounding box ({"kind": "marks", ...}; also for blocks never visited), otherwise as
        usual."""
        from . import zones
        if self.view is None:
            return None
        marks = [(y, x) for y, x, _ch in self.detect_marks() if zones.zone_of(y, x) == tuple(zone)]
        if marks:
            rect = (min(m[0] for m in marks), min(m[1] for m in marks), max(m[0] for m in marks),
                    max(m[1] for m in marks))
            return {"kind": "marks", "rect": rect, "center": ((rect[0] + rect[2]) / 2.0, (rect[1] + rect[3]) / 2.0)}
        return zones.zone_info(self.view.screen, tuple(zone))

    def camera(self):
        """Aim the camera at the current screen and return it (called before drawing and before converting mouse
        positions, so it is always current). With the hero in a lit room (the whole room visible) it aims at the
        room's centre, otherwise at where the hero is drawn (the animation's drift)."""
        drift = self.anim.cam_drift() if getattr(self, "anim", None) is not None else (0.0, 0.0)
        rect = self.lit_rect()
        focus = ((rect[0] + rect[2]) / 2.0, (rect[1] + rect[3]) / 2.0) if rect is not None else None
        self.cam.smooth = self.anim_mode() != "off" if hasattr(self, "anim_mode") else True
        self.cam.sync(self.hero_pos(), drift=drift, focus=focus)
        return self.cam

    def lit_rect(self):
        """The rectangle (walls included) of the lit room the hero is in right now; None when not in a lit room. Only
        the screen of view() and the cells visible right now (scene32.lit_room): not detected monsters, not remembered
        cells. Cached per view."""
        v = self.view
        if v is None or self.mode != "play":
            return None
        c = getattr(self, "_lit_cache", None)
        if c is None or c[0] is not v:
            from .scene32 import lit_room
            c = self._lit_cache = (v, lit_room(v, self.hero_pos()))
        return c[1]

    def hero_weapon_kind(self):
        """The kind of weapon visible in the equipment bar (original English name; None when empty-handed / unknown).
        Cached per view."""
        v = self.view
        c = getattr(self, "_weapon_cache", None)
        if c is None or c[0] is not v:
            from .animevents import hero_weapon
            c = self._weapon_cache = (v, hero_weapon(v) if v is not None else None)
        return c[1]

    def hero_look(self) -> str:
        """The hero's look (General settings page): a1 (default) / c3. Unknown values (old settings files, hand
        edits) count as a1."""
        from .animdata import HERO_LOOKS
        look = getattr(self, "prefs", {}).get("hero_look", "a1")
        return look if look in HERO_LOOKS else "a1"

    # ---------------------------------------------------------------- things that keep moving in the scenery (flames, light orbs, idle poses)
    def ambient_ms(self) -> float:
        """The clock of ambient animation (ms). Stays at 0 with animations off: flames, orbs and idle poses stand still."""
        if hasattr(self, "anim_mode") and self.anim_mode() == "off":
            return 0.0
        return self._amb_now * 1000.0

    def ambient_stamp(self, now: float):
        """Which beat each constantly moving thing on screen is at right now; None when there are none (or animations
        are off, or not on the game screen). app.py redraws on time accordingly."""
        per = self.ambient_periods
        if not per or self.mode != "play" or self.ui or (hasattr(self, "anim_mode") and self.anim_mode() == "off"):
            return None
        return tuple(int(now * 1000.0 // p) for p in per)

    def ambient_wait_ms(self, now: float):
        """Milliseconds until the ambient animation changes frame next; None when there is no ambient animation."""
        if self.ambient_stamp(now) is None:
            return None
        ms = now * 1000.0
        return max(1, int(min((ms // p + 1) * p - ms for p in self.ambient_periods)) + 1)

    def ambient_due(self, now: float) -> bool:
        """The ambient animation is due to change frame (not on the same beat as the last time it was asked)."""
        st = self.ambient_stamp(now)
        if st is None:
            self._amb_seen = None
            return False
        if st != self._amb_seen:
            self._amb_seen = st
            self._amb_now = now
            return True
        return False

    def cell_at(self, x: int, y: int):
        """Canvas coordinates -> screen cell (through the camera); None when not on the map."""
        return self.camera().map_cell(x, y)

    def cell_box(self, row: int, col: int) -> tuple:
        """Screen cell -> canvas rectangle (through the camera)."""
        return self.camera().cell_rect(row, col)

    def minimap_shown(self) -> bool:
        """The minimap at the top right: can be turned off in the settings; only on the game screen (including watching)."""
        return (self.mode == "play" and self.view is not None
                and bool(getattr(self, "prefs", {}).get("minimap", True)))

    def cam_free(self) -> bool:
        """The camera has left the hero (dragged): a "Back to you" button appears on the map."""
        return self.mode == "play" and self.view is not None and self.camera().free

    def recenter(self) -> bool:
        """Jump the camera back to the hero ("Back to you" button, F6, Esc, any action of the hero). Returns whether it
        had left the hero."""
        self.drag = None
        return self.cam.recenter()

    def minimap_zone(self, x: int, y: int):
        """Which of the nine blocks this point of the minimap (canvas coordinates) belongs to, and what the player has
        seen in it (frontend/zones.py) -> ((row, column), info); None when nothing in the block has been seen. Only
        the screen of view()."""
        if self.view is None:
            return None
        from . import zones
        ix, iy, _iw, _ih = L.mini_inner()
        n = L.MINI_CELL
        col = max(0, min(L.MAP_COLS - 1, (x - ix) // n))
        row = max(1, min(L.MAP_ROWS, (y - iy) // n + 1))
        z = zones.zone_of(row, col)
        info = self.zone_target(z)
        return (z, info) if info is not None else None

    def minimap_click(self, x: int, y: int) -> bool:
        """Click on the minimap: the main view moves the room seen in that block to the middle (the same algorithm as
        "whole lit room centred"; to that cell when only a corridor has been seen). The camera counts as "away from the
        hero": the "Back to you" button appears and Esc, F6 or any action come back. Nothing happens when nothing in the
        block has been seen. Sends no keys, not recorded. Returns whether the view moved."""
        got = self.minimap_zone(x, y)
        if got is None:
            return False
        self._look_at_zone(got[1])
        return True

    def _look_at_zone(self, info) -> None:
        cam = self.camera()
        gx, gy = cam.centered(info["center"])
        cam.look_at(int(gx + 0.5) if gx >= 0 else -int(-gx + 0.5), int(gy + 0.5) if gy >= 0 else -int(-gy + 0.5))
        self.drag = None
        self.pin = None

    def look_at_stairs(self) -> bool:
        """F5 "look at the stairs": the main view moves to the room of the stairs already seen (like clicking that
        block on the minimap; come back with "Back to you", Esc or F6). Nothing happens while no stairs are on screen
        (never seen, or the hero standing on them hides them). Only the screen of view(); sends no keys, not recorded.
        Returns whether the view moved."""
        if self.mode != "play" or self.view is None or self.ui:
            return False
        from . import zones
        scr = self.view.screen
        for y in range(1, min(23, len(scr))):
            x = scr[y].find("%")
            if x >= 0:
                info = zones.zone_info(scr, zones.zone_of(y, x))
                if info is None:
                    return False
                self._look_at_zone(info)
                return True
        return False

    def dragging(self) -> bool:
        return self.drag is not None and self.drag.get("on", False)

    def _drag_begin(self, where: str, x: int, y: int) -> None:
        """Left button down on the main view: dragging starts only after moving more than DRAG_START. (The minimap is
        not dragged: clicking it = moving to that block.)"""
        cam = self.camera()
        self.drag = {"where": where, "x": x, "y": y, "pos": cam.pos, "on": False}

    def _drag_move(self, x: int, y: int) -> bool:
        """Moving with the left button held. Returns whether dragging (hover is not updated while dragging)."""
        d = self.drag
        if d is None:
            return False
        dx, dy = x - d["x"], y - d["y"]
        if not d["on"]:
            if dx * dx + dy * dy < self.DRAG_START * self.DRAG_START:
                return False
            d["on"] = True
            self.pin = None                 # dragging started: this press is not "click to look at a cell"
        self.camera().look_at(d["pos"][0] - dx, d["pos"][1] - dy)
        return True

    def release(self, x: int, y: int, button: str) -> None:
        """Mouse button released (app.py MOUSEBUTTONUP): ends dragging; continuous search from holding the "search"
        button stops here."""
        self._search_release("mouse:" + button)
        if button == "left" and self.drag is not None:
            if self.mode == "play" and self.view is not None:
                self._drag_move(x, y)
            self.drag = None
            self.motion(x, y)

    def _view_click(self, x: int, y: int, button: str) -> bool:
        """Camera-related clicks ("Back to you" button, minimap, starting to drag the main view). Returns True when
        handled (nothing else is done with this click). A left press on the main view only records the start point and
        returns False: without dragging it is still "click to see the cell's info"."""
        if self.mode != "play" or self.view is None or self.ui:
            return False
        if self.minimap_shown() and L.inside(L.MINI_RECT, x, y):
            if button == "left":
                self.minimap_click(x, y)        # clicking one of the nine blocks = the main view moves to the room seen there
            return True                         # the cells under the minimap take no right-click menu
        if button == "left" and L.inside(L.MAP_RECT, x, y) and not (
                self.game is not None and self.game.waiting.kind == "direction"):
            self._drag_begin("map", x, y)       # while choosing a direction a left click on the map chooses it, no dragging
        return False

    # ================================================================ keyboard: down / up / timer
    def key_down(self, trig: str, now: float = 0.0) -> None:
        """A key (or a trigger other than a mouse button) went down. With Modern keys an ordinary direction key while
        reading a command goes to the hold logic (tap = one step, hold = walk); everything else is handled directly."""
        if getattr(self, "end_wait", False) and self.anim.dying():
            self.anim.skip()                # the hero is falling: this press only fast-forwards to the last frame; one more press goes to the tombstone
            return
        self.anim.skip()                    # an animation playing ends at once (it does not block this press)
        self.pin = None
        self.nav_hold = None                # another key: up / down held in a panel stops repeating
        self.pin_item = None
        if self.resting is not None:
            self.stop_rest()                # during "search until ...": any key stops at once (and does nothing else)
            self.search_hold = None
            if not self.quit_key(trig):     # with Original keys Ctrl+C always goes to core
                return
        self.search_hold = None
        if self._search_key(trig):
            # Search key: one search now as usual; held longer than SEARCH_HOLD_DELAY it keeps searching (_tick) until released
            if self.hold.active() and not self.hold.pending["walking"]:
                fid = self.hold.pending["fid"]       # cut short a direction key not decided yet: it counts as a tap and takes one step first
                self.hold.cancel()
                self._move(fid, None)
            elif self.hold.active():
                self.hold.cancel()
            self.trigger(trig)
            if self._search_key(trig):
                self.search_hold = {"trig": trig, "t": now, "stopped": False}
            return
        if trig == "esc" and self.hold.active() and self.hold.pending["walking"]:
            self.hold.cancel()              # Esc while walking = stop, no menu opens
            return
        b = self._hold_candidate(trig)
        if b is not None:
            tap = self.hold.press(b, trig, now)
            if tap:
                self._move(tap, None)
            return
        if self.hold.active() and not self.hold.pending["walking"]:
            fid = self.hold.pending["fid"]       # another key cut short a direction key not decided yet: it counts as a tap
            self.hold.cancel()
            self._move(fid, None)
        elif self.hold.active():
            self.hold.cancel()
        self.trigger(trig)
        self._nav_hold_begin(trig, now)

    # In panels (codex, discoveries, settings, menus, message log, ...) holding up / down keeps moving the selection, with
    # the same delay and rate as walking (bindings.HOLD_DELAY, the walking rate setting) and stops when released. System
    # key repeat is not used (keys.py), so it is timed here
    def _nav_hold_begin(self, trig: str, now: float) -> None:
        top = self.ui[-1] if self.ui else None
        if top is None or self._nav(trig) not in ("up", "down") or not self._nav_hold_ok(top):
            return
        self.nav_hold = {"trig": trig, "top": top, "next": now + HOLD_DELAY}

    @staticmethod
    def _nav_hold_ok(top) -> bool:
        if getattr(top, "kind", "") == "settings":
            return not (top.capturing() or top.edit is not None or top.conflict is not None or top.leaving)
        if getattr(top, "kind", "") == "codex":
            return top.editing is None and not top.confirm
        return isinstance(top, (DiscPanel, TextPanel, Menu))

    def _nav_hold_tick(self, now: float) -> None:
        h = self.nav_hold
        top = self.ui[-1] if self.ui else None
        if h is None:
            return
        if top is not h["top"] or not self._nav_hold_ok(top):
            self.nav_hold = None            # the panel closed / changed / a text box opened: stop repeating
            return
        period = 1.0 / float(max(5, min(20, getattr(self, "prefs", {}).get("walk_rate", 12))))
        n = 0
        while now >= h["next"] and n < 4:
            self.trigger(h["trig"])
            h["next"] += period
            n += 1
            if self.nav_hold is None or (self.ui[-1] if self.ui else None) is not h["top"]:
                self.nav_hold = None
                return
        if now >= h["next"]:
            h["next"] = now + period        # too far behind (a hiccup): do not catch up all at once

    def key_up(self, trig: str, now: float = 0.0) -> None:
        h = self.nav_hold
        if h is not None and h["trig"] == trig:
            self.nav_hold = None
        self._search_release(trig)
        fid = self.hold.release(trig, now)
        if fid and self.at_command() and not self.ui:
            self._move(fid, None)

    def _search_key(self, trig: str) -> bool:
        """Whether this key is "search" right now (reading a command, no popup, no variant)."""
        if not self.at_command() or self.ui:
            return False
        b = self.bindings.command(trig)
        return b is not None and b[0] == "search" and b[1] is None

    def _search_release(self, trig: str) -> None:
        """Search key / button released: continuous searching started by holding it stops here."""
        h = self.search_hold
        if h is None or h["trig"] != trig:
            return
        self.search_hold = None
        if self.resting is not None and self.resting["goal"] == "hold":
            self.stop_rest()

    def cancel_holds(self) -> None:
        """The window lost focus (no release events will arrive): held direction and search keys count as released."""
        self.hold.cancel()
        self.nav_hold = None
        h = self.search_hold
        if h is not None:
            self._search_release(h["trig"])

    def busy(self) -> bool:
        """The frontend is sending keys on a timer (walking, rest until ...), or a popup is due to disappear (the line
        shown when an item with a note is picked up): app.py calls tick() on time accordingly."""
        anim_due = self.anim.due(getattr(self, "more_active", False))
        sh = self.search_hold
        return (self.hold.active() or self.resting is not None or self.pick_flash is not None
                or (sh is not None and not sh["stopped"]) or self.nav_hold is not None
                or self.turn_lit() or self.cam.moving() or self.rust_lit()
                or anim_due)

    def fx_due(self) -> bool:
        """A transition is playing on screen: the animation timeline, dissolving defeated monsters, or the camera
        panning between two targets (app.py paces frames by it)."""
        return self.anim.due(getattr(self, "more_active", False), decor=False) or self.cam.moving()

    RUST_FLASH_SECONDS = 0.4        # how long the equipment-bar cell's frame lights up after the armor just rusted

    def rust_lit(self) -> bool:
        return getattr(self, "rust_flash", None) is not None

    # ---------------------------------------------------------------- scrolling the pack list / item popup
    def inv_list_open(self) -> bool:
        """core's inventory (the original i) or the item popup shown when choosing an item is open."""
        if self.mode != "play" or self.view is None or self.ui:
            return False
        ov = self.overlay()
        return (ov is not None and ov[0] == "inventory") or self.item_choices() is not None

    def inv_scroll_by(self, d) -> bool:
        """Scroll the pack list when it does not fit on one page: d = lines, or "home" / "end". Returns True when it
        scrolled (the list is open and does not fit)."""
        rows, total = getattr(self, "inv_page", (0, 0))
        if total <= rows or not self.inv_list_open():
            return False
        top = total - rows
        if d == "home":
            self.inv_scroll = 0
        elif d == "end":
            self.inv_scroll = top
        else:
            self.inv_scroll = max(0, min(top, self.inv_scroll + int(d)))
        return True

    TURN_FLASH_SECONDS = 0.4        # the turn count on the status line changed: how long it lights up

    def turn_lit(self) -> bool:
        """The turn count on the status line is lit (just changed). Not lit while watching is paused, and no wake-up
        is scheduled for it then (paused means the whole picture stands still)."""
        if getattr(self, "turn_flash", None) is None:
            return False
        w = getattr(self, "watch", None)
        return not (w is not None and w.paused)
    FLASH_SECONDS = 3.0             # how many seconds the line about a picked-up item with a note / display name floats

    def tick(self, now: float) -> None:
        self._amb_now = now                 # the clock of ambient animation (flames, light orbs, idle poses)
        try:
            self._tick(now)
        finally:
            self.cam.tick(now)              # a camera transition is timed from the first tick after it was created (including a step taken in this tick)

    def _tick(self, now: float) -> None:
        if self.anim.fx or self.anim.clips or self.anim.marks:
            if not getattr(self, "more_active", False):
                self.anim.release()         # every manually confirmed --More-- is done: held monsters start dissolving
            self.anim.tick(now)
        f = self.pick_flash
        if f is not None:
            if f.get("until") is None:
                f["until"] = now + self.FLASH_SECONDS
            elif now >= f["until"]:
                self.pick_flash = None
        tf = getattr(self, "turn_flash", None)
        if tf is not None:
            if tf.get("until") is None:
                tf["until"] = now + self.TURN_FLASH_SECONDS
            elif now >= tf["until"]:
                self.turn_flash = None
        rf = getattr(self, "rust_flash", None)
        if rf is not None:
            if rf.get("until") is None:
                rf["until"] = now + self.RUST_FLASH_SECONDS
            elif now >= rf["until"]:
                self.rust_flash = None
        sh = self.search_hold
        if sh is not None and not sh["stopped"] and self.resting is None:
            if sh["t"] is None:
                sh["t"] = now
            if not self.at_command() or self.ui:
                sh["stopped"] = True        # no longer reading a command after this search (a --More-- appeared, etc.): nothing more until released
            elif now - sh["t"] >= SEARCH_HOLD_DELAY:
                self.start_rest("hold")
        if self.resting is not None:
            self._rest_tick(now)
        self._nav_hold_tick(now)
        if not self.hold.active():
            return
        idle = self.at_command() and not self.ui
        hp_ = self.hold.pending
        if hp_ is not None and hp_.get("wait_anim"):
            # A step with a monster in view: the animation plays at normal speed before the next step (as if the
            # player kept pressing the same key)
            if self.anim.running():
                return
            hp_["wait_anim"] = False
        self.hold.rate = float(max(5, min(20, getattr(self, "prefs", {}).get("walk_rate", 12))))
        fid = self.hold.poll(now, idle)
        if fid:
            self._walk_step(fid)

    def _hold_candidate(self, trig: str):
        # Original keys also walk when a key is held (holding a key in the original terminal repeats it anyway)
        if not self.at_command() or self.ui:
            return None
        b = self.bindings.command(trig)
        if b is None or b[1] is not None or BY_ID[b[0]].group != "move":
            return None
        return b[0]

    def _move(self, fid: str, variant) -> None:
        if self.at_command():
            hero = self.hero_pos()
            tgt = None
            if hero is not None and variant is None:
                dy, dx = DIR_DELTA[MOVE_KEYS[fid]]
                tgt = ((hero[0] + dy, hero[1] + dx), self.screen_char(hero[0] + dy, hero[1] + dx))
            self.press(self.bindings.keys_of(fid, variant))
            # Remember what is underfoot (for walking's "on a passage" / "entered a room"; only from the screen
            # characters before the step)
            self._under = tgt if tgt is not None and self.hero_pos() == tgt[0] else None

    # ---------------------------------------------------------------- hold to walk
    WALKABLE = ("#", "+")                    # screen characters that count as "walkable" when turning / counting branches in corridors (passage, door)
    ORTHO = {"up": ("left", "right"), "down": ("left", "right"), "left": ("up", "down"),
             "right": ("up", "down")}

    def _blocked(self, y: int, x: int) -> bool:
        """The "cannot go" of move.c do_move: out of bounds, or the screen shows ' ', '|', '-'."""
        if not (1 <= y <= 22 and 0 <= x < 80):
            return True
        return self.screen_char(y, x) in (" ", "|", "-")

    def _corridor_open(self, y: int, x: int) -> bool:
        """Cells that count as "walkable" when turning / counting branches in corridors: passages, doors, and items
        lying in corridors (in maze rooms items lie in the corridor)."""
        ch = self.screen_char(y, x)
        return ch in self.WALKABLE or ch in ITEM_CHARS

    def _monsters_on_screen(self) -> Counter:
        v = self.view
        c = Counter()
        for y in range(1, 23):
            for ch in v.screen[y]:
                if "A" <= ch <= "Z":
                    c[ch] += 1
        return c

    def _walk_step(self, fid: str) -> None:
        """One step of walking: decide from what is visible on screen whether to turn and whether to stop, then send an
        ordinary single-step move key. This is not pathfinding: it never chooses a branch for the player, it only
        follows the one way there is.

        Turning (like the original passgo, the turn_ok part of move.c do_move, but from the screen only): on a passage,
        walking straight, the way ahead is blocked and only one side has a passage or door -> turn to that side.
        Stopping (reaching a door, entering a room and ordinary messages without --More-- do not stop):
        - A junction (besides the way back, two or more walkable straight directions). If every branch of the junction
          was already on the player's map before this step and the current direction (after an automatic bend) can
          still be walked -> no stop, keep going that way; if the current direction is a dead end, or a branch is seen
          for the first time this step -> stop, never choosing for the player.
        - A monster not seen during this hold appeared (counting each letter on screen; while hallucinating the
          letters are scrambled, so only the total is compared).
        - A --More-- appeared this step; this step did not move (walked into a wall, held, ...); core is not waiting
          for a command.
        - Hit points lost not from a monster (a trap, ...). Being hit by monsters does not stop it: one can keep
          walking with monsters in view, like holding the same key, and each step's animation plays at normal speed
          before the next step (session._animate, _tick).
        It does not step onto a trap ^ already shown, nor onto a monster letter: walking into one would attack, and
        holding a key never attacks for the player; attacking needs a new key press."""
        p = self.hold.pending
        hero = self.hero_pos()
        if p is None or hero is None or not self.at_command():
            self.hold.stop()
            return
        if p["steps"] == 0 and p["under"] is None:
            u = getattr(self, "_under", None)
            p["under"] = u[1] if u is not None and u[0] == hero else None
        if p.get("seen") is None:
            p["seen"] = self._monsters_on_screen()       # monsters already on screen when this hold started
            p["seen_total"] = sum(p["seen"].values())
            p["halu"] = "halu" in getattr(getattr(self, "stats", None), "tags", ())
        mb = MOVE_KEYS[fid]
        dy, dx = DIR_DELTA[mb]
        if p["under"] == "#" and fid in self.ORTHO:
            # Like move.c do_move, only ' ', '|', '-' or out of bounds ahead count as blocked and make passgo turn;
            # items, stairs, floor and so on are walkable, so keep going straight (traps ^ and monsters still stop below)
            if self._blocked(hero[0] + dy, hero[1] + dx):
                sides = []
                for sfid in self.ORTHO[fid]:
                    sy, sx = DIR_DELTA[MOVE_KEYS[sfid]]
                    if self._corridor_open(hero[0] + sy, hero[1] + sx):
                        sides.append(sfid)
                if len(sides) != 1:
                    self.hold.stop()
                    return
                fid = sides[0]
                p["fid"] = fid
                dy, dx = DIR_DELTA[MOVE_KEYS[fid]]
        tgt = self.screen_char(hero[0] + dy, hero[1] + dx)
        if tgt == "^" or "A" <= tgt <= "Z":
            self.hold.stop()
            return
        hp = self.view.status.hp
        before = self.view.screen
        n0 = len(self.game.recording.chunks)
        self._move(fid, None)
        if len(self.game.recording.chunks) == n0:
            self.hold.stop()
            return
        res = self.result
        moved = self.hero_pos()
        # Monsters not seen during this hold: count each letter on screen (more than the most seen during this hold =
        # a newcomer). While hallucinating letters change every step, so only the total is compared and scrambled
        # letters are not remembered; the step right after hallucination ends also compares only the total and then
        # starts again from the current screen (otherwise the real letters appearing would cause an extra stop)
        seen, mons = p["seen"], self._monsters_on_screen()
        total = sum(mons.values())
        halu = "halu" in getattr(getattr(self, "stats", None), "tags", ())
        if halu or p.get("halu"):
            fresh = total > p["seen_total"]
            if not halu:
                seen.clear()
                seen.update(mons)
        else:
            fresh = any(n > seen.get(ch, 0) for ch, n in mons.items())
            for ch, n in mons.items():
                seen[ch] = max(seen.get(ch, 0), n)
        p["halu"] = halu
        p["seen_total"] = max(p["seen_total"], total)
        # Hit points lost: hits from monsters do not stop it; losing hit points with no monster attacking (a trap, ...) still stops
        hit = any(_monster_attack(m) for m in getattr(self, "msgs", ()) or ())
        stop = (moved == hero or moved is None or bool(res.more_points)
                or not self.at_command() or (self.view.status.hp < hp and not hit) or fresh)
        # Items in corridors: picking them up leaves passage underneath (stepping from a passage onto an item cell still counts as on a passage)
        under = "#" if (tgt in ITEM_CHARS and p["under"] == "#") else tgt
        p["prev"], p["under"] = hero, under
        self._under = (moved, under) if moved is not None and moved != hero else None
        p["steps"] += 1
        if under == "#" and moved is not None and not stop:
            exits = []
            for sfid in ("up", "down", "left", "right"):
                sy, sx = DIR_DELTA[MOVE_KEYS[sfid]]
                q = (moved[0] + sy, moved[1] + sx)
                if q != hero and self._corridor_open(*q):
                    exits.append(q)
            if len(exits) >= 2:
                # A junction. If every branch was on the map before this step and the current direction can still be
                # walked: keep going that way; otherwise stop without choosing for the player (the current direction
                # is a dead end; a branch seen for the first time this step; walking diagonally)
                def was_open(q):
                    row = before[q[0]] if 0 <= q[0] < len(before) else ""
                    ch = row[q[1]] if 0 <= q[1] < len(row) else " "
                    return ch in self.WALKABLE or ch in ITEM_CHARS
                ahead = (moved[0] + dy, moved[1] + dx)
                if not (fid in self.ORTHO and ahead in exits and all(was_open(q) for q in exits)):
                    stop = True
        if stop:
            self.hold.stop()

    # ================================================================ triggers (keyboard, mouse buttons independent of position)
    def quit_key(self, t: str) -> bool:
        """Ctrl+C with Original keys: goes to core at any time as in the original (cannot be rebound). With Modern keys
        Ctrl+C has no special role and is an ordinary key (unbound by default, rebindable; "careful run down-right" when
        Ctrl is the careful-run modifier)."""
        return t == "ctrl+c" and not self.modern

    def _raw(self, t: str) -> str:
        """The original key a trigger stands for as is, in a choice mode. Ctrl+C with Modern keys is not sent as the
        original Ctrl-C (giving up goes through the menu); Ctrl+C with Original keys has already gone to core at the
        start of trigger()."""
        if t == "ctrl+c" and self.modern:
            return ""
        return raw_char(t)

    def trigger(self, t: str) -> None:
        if not t:
            return
        self.hint = None
        self.pin = None                 # the next action: the cell info pinned with the left button disappears
        self.pin_item = None
        g = self.bindings.global_func(t)
        top = self.ui[-1] if self.ui else None
        if g == "language" and not (getattr(top, "kind", "") == "settings"
                                    and (top.capturing() or top.edit is not None)):
            self.toggle_language()          # F2: switch language at any time (except while rebinding keys: F2 can be bound to something else)
            return
        if self.quit_key(t) and self.mode == "play" and not (
                getattr(top, "kind", "") == "settings" and top.capturing()):
            self.ctrl_c()                   # Original keys: Ctrl+C goes to core at any time (cannot be rebound)
            return
        # Esc in layers (the same in both presets). The frontend's popups (menus, panels, ...) lie over any question and
        # are the "top layer", so Esc closes them first; then pinned popups; then a question -> cancelled as in the
        # original (Esc goes to core); at a manually confirmed --More-- -> stop a continuous action (f / F, count);
        # while walking or "searching until ..." -> stop (key_down); when none of these applies (core is reading a
        # command) -> open the menu.
        if self.ui:
            self._ui_trigger(self.ui[-1], t)
            return
        nav = NAV.get(t)
        if nav in ("up", "down", "pgup", "pgdn", "home", "end"):
            # When the pack list / item popup does not fit on one page these keys scroll it (not sent to core; as usual when it fits)
            page = max(1, getattr(self, "inv_page", (1, 0))[0] - 1)
            step = {"up": -1, "down": 1, "pgup": -page, "pgdn": page}.get(nav, nav)
            if self.inv_scroll_by(step):
                return
        if t == "esc" and self.cam_free():
            self.recenter()                 # after dragging the view, Esc first brings the camera back to the hero
            return
        if t == "esc" and getattr(self, "stat_pin", None) is not None:
            self.stat_pin = None            # Esc first closes a pinned strength / status-tag popup
            return
        if t.startswith("text:"):
            # A string committed by the IME (the IME is enabled only while the name box is open): passed to core's
            # get_str one character at a time
            if self.mode == "play" and self.game is not None and not self.more_active \
                    and self.modal is None and self.game.waiting.kind == "line":
                for ch in t[5:]:
                    if self.game.waiting.kind != "line":
                        break
                    self.press(ch)
            return
        if g is not None and self.mode in ("play", "title", "end", "load", "first"):
            if self._global(g):
                return
        if self.mode == "first":
            self._first_trigger(t)
            return
        if self.mode != "play":
            self._nav_trigger(t)
            return
        if self.modal is not None:
            r = self._raw(t)
            if r:
                self.press(r)
            return
        if self.more_active:
            if t in CONTINUE:
                self.press(" ")
            elif t == "esc":
                self.press(ESC)
            return
        if self.game.over:
            self.press(" ")                 # the last messages held after death: any key goes to the tombstone
            return
        w = self.game.waiting
        kind = w.kind
        if kind in ("command", "count"):
            self._command_trigger(t, kind)
        elif kind == "direction":
            b = self.bindings.command(t)
            if b is not None and BY_ID[b[0]].group == "move":
                self.press(MOVE_KEYS[b[0]])
            elif t == "esc":
                self.press(ESC)
            elif not self.modern:
                r = self._raw(t)
                if r:
                    self.press(r)
        elif kind == "more":
            if t in CONTINUE:
                self.press(" ")
            else:
                r = self._raw(t)
                if r:
                    self.press(r)
        else:
            r = self._raw(t)
            if r:
                self.press(r)

    def _command_trigger(self, t: str, kind: str) -> None:
        if len(t) == 1 and t.isdigit():
            self.press(t)                   # count prefix: digit keys are not handled by the bindings
            return
        if t == "esc":
            if kind == "command":
                self.open_menu()            # both presets: Esc with nothing to cancel = menu
            else:
                self.press(ESC)             # after a count prefix: cancel as in the original
            return
        b = self.bindings.command(t)
        if b is not None:
            self.do_function(b[0], b[1], counted=(kind == "count"))
            return
        if not self.modern:
            r = self._raw(t)                # Original keys: unbound keys go to core as they are (the original's illegal command, etc.)
            if r:
                self.press(r)
        elif kind == "count":
            r = self._raw(t)
            if r == ESC:
                self.press(r)
        else:
            self.hint = ("hint.unbound", {"key": self.key_name(t)})

    def _global(self, fid: str) -> bool:
        if fid == "language":
            self.toggle_language()
            return True
        if self.mode != "play":
            if fid == "keyref" and self.mode == "title":
                self.open_codex()
                return True
            return False
        if fid == "keyref":
            self.open_codex()                   # F1 / "Help" opens the codex (the key table is the last section of the "How to play" page)
        elif fid == "stairs_view":
            self.look_at_stairs()               # F5: look at the room of the stairs (nothing happens before the stairs have been seen)
        elif fid == "recenter":
            self.recenter()                     # F6: camera back to the hero
        elif fid == "msglog":
            self.open_msglog()
        elif fid == "menu":
            self.open_menu()
        return True

    def do_function(self, fid: str, variant=None, counted: bool = False) -> None:
        """Run a function (while reading a command)."""
        f = BY_ID[fid]
        if fid == "discoveries" and self.modern and not counted:
            self.toggle_disc()              # Modern keys open the list directly (Original keys send D)
            return
        if f.keys is None and f.group != "move":
            if fid == "use":
                self.open_use_picker()
            elif fid == "rest_until":
                self.open_search_menu()     # "rest until ..." lives in the search button's right-click menu
            elif fid in ("keyref", "msglog", "menu", "language", "stairs_view", "recenter"):
                self._global(fid)
            return
        keys = self.bindings.keys_of(fid, variant)
        if counted:
            keys = keys.lstrip("0123456789") or keys   # a count was already typed: do not add the function's own count
        for c in keys:
            if self.mode != "play" or self.more_active or self.modal is not None or self.game.over:
                break
            self.press(c)

    def run_steps(self, steps, autofill=None, need_command: bool = True) -> bool:
        """Send a series of original keys: each step (expected waiting.kind or None, keys); stops when the expectation
        does not match (as core.actions does).
        autofill: answer automatically when core asks for this kind of input later (e.g. zapping: the player chooses
        the direction first, then the item letter is filled in)."""
        if need_command and not self.at_command():
            self.hint = ("hint.busy", {})
            return False
        self.autofill = dict(autofill or {})
        self._in_steps = True               # later in this series the frontend may answer an item choice for the player, so * is not sent automatically yet
        try:
            for kind, key in steps:
                if self.mode != "play" or self.more_active or self.modal is not None or self.game.over:
                    break
                if kind is not None and self.game.waiting.kind != kind:
                    break
                self.press(key)
        finally:
            self._in_steps = False
        self._auto_answer()
        return True

    def _after_step(self) -> None:
        """After every step: automatic answers (autofill); Esc at the original's naming prompt after quaffing / reading;
        * when an item question has no suitable item. Not done while watching (watch.py: the log already contains the
        keys sent automatically at the time)."""
        if self.mode != "play" or self.game is None or self.game.over:
            self.autofill = {}
            return
        if self.more_active or self.modal is not None:
            return
        kind = self.game.waiting.kind
        if kind == "command":
            self.autofill = {}
        elif kind in self.autofill:
            key = self.autofill.pop(kind)
            self.press_auto(key)            # marked "automatic" in the game log
            return
        self._auto_answer()

    def _auto_answer(self) -> None:
        if not self._auto_call_esc():
            self._auto_star()

    def _auto_call_esc(self) -> bool:
        """After quaffing a potion / reading a scroll of a kind not yet known or named, the original asks "what do you
        want to call it" (misc.c call_it). The frontend presses Esc for the player (exactly as if the player had
        skipped it with Esc: the recording only has an original Esc, marked "automatic" in the game log); with a count
        prefix it presses it every time. The name box the player asks for (c, or a repeating a c) still opens.
        The message area keeps this action's messages as _auto_star does. Returns whether Esc was pressed."""
        if getattr(self, "_in_steps", False) or self.more_active or self.modal is not None:
            return False
        if self.call_box() != "auto":
            return False
        prev = tuple(self.batch) if self.batch_fresh else ()
        self.press_auto(ESC)
        if prev:
            if self.batch_fresh:
                self.batch = prev + tuple(self.batch)
            else:
                self.batch, self.batch_fresh = prev, True
        return True

    def no_fit_items(self) -> bool:
        """core asks which item (get_item, item_type not empty) and the pack has no suitable item at all: decided the
        same way as the original's pack.c inventory(pack, type) when * is pressed (type_ok, visible type characters
        only)."""
        if self.mode != "play" or self.game is None or self.game.over or self.view is None:
            return False
        w = self.game.waiting
        if w.kind != "item" or w.item_type is None:
            return False
        return not any(type_ok(w.item_type, l.type_char) for l in self.view.inventory)

    def _auto_star(self) -> None:
        """An item question with no suitable item in the pack: no popup; the frontend sends the original '*' for the
        player, and core, as the original pack.c get_item -> inventory(pack, type), says "you don't have anything
        appropriate" and ends the question. This is the only way out of wizard.c whatis(insist=TRUE) (identify
        scroll), where Esc only says "you must identify something" and asks again. With suitable items the popup opens
        as usual and Esc still sends Esc. The recording only has an original '*'. Not sent when later keys of the
        frontend's series will choose an item for the player (menu items such as "wield")."""
        if getattr(self, "_in_steps", False) or self.more_active or self.modal is not None:
            return
        if not self.no_fit_items():
            return
        run = 0
        for c in reversed(self.chunks):
            if c != "*":
                break
            run += 1
        if run:
            # Stopped here again right after sending *: with a count prefix (e.g. 9q) the original asks again each
            # time, so send it again if core said "nothing appropriate"; if core did not say so (it listed items,
            # which should not happen) stop repeating. Safety limit 300 (a count is at most 255).
            ids = {p.rec.id for mr in getattr(self.result, "message_records", ()) or ()
                   for p in mr.parts if p.rec is not None}
            if "inv.noappropriate" not in ids or run >= 300:
                return
        prev = tuple(self.batch) if self.batch_fresh else ()
        self.press_auto("*")                # marked "automatic" in the game log
        if prev:                            # message area: keep this action's messages (e.g. "this is a scroll of identify potion")
            if self.batch_fresh:
                self.batch = prev + tuple(self.batch)
            else:
                self.batch, self.batch_fresh = prev, True

    # ================================================================ navigation on the title screen etc.
    def _nav(self, t: str):
        if t in NAV:
            return NAV[t]
        b = self.bindings.command(t)
        if b is not None and b[1] is None and b[0] in MOVE_NAV:
            return MOVE_NAV[b[0]]
        return None

    def _nav_trigger(self, t: str) -> None:
        nav = self._nav(t)
        legacy = {"up": "k", "down": "j", "left": "<left>", "right": "<right>"}
        if nav in legacy:
            self.press(legacy[nav])
            return
        if t in ("enter", "space"):
            self.press("\r" if t == "enter" else " ")
            return
        r = raw_char(t)
        if r and r not in "jkhl":
            self.press(r)

    # ---------------------------------------------------------------- first start: choosing the key preset
    FIRST_ITEMS = ("modern", "original")

    def _first_trigger(self, t: str) -> None:
        nav = self._nav(t)
        if nav in ("up", "down", "left", "right"):
            self.menu = 1 - self.menu
        elif t in ("enter", "space"):
            self.choose_first(self.FIRST_ITEMS[self.menu])
        elif t in ("1", "kp1"):
            self.choose_first("modern")
        elif t in ("2", "kp2"):
            self.choose_first("original")

    def choose_first(self, preset: str) -> None:
        b = Bindings(self.bindings.to_dict())
        b.set_preset(preset)
        self.apply_bindings(b)
        if self.settings is not None:
            self.settings.keys = b.to_dict()
            self.settings.keys_chosen = True
            try:
                self.settings.save()
            except OSError:
                pass
        self.mode = "title"
        self.menu = 0

    # ================================================================ popups
    def _ui_trigger(self, top, t: str) -> None:
        if getattr(top, "kind", "") == "settings":
            top.trigger(t)
            return
        if isinstance(top, NoteEdit):
            self._note_trigger(top, t)
            return
        if isinstance(top, DiscPanel):
            self._disc_trigger(top, t)
            return
        if getattr(top, "kind", "") == "codex":
            if not top.key(t, self._nav(t)) or (self.bindings.global_func(t) == "keyref" and top.editing is None):
                self.ui.pop()
            return
        if t == "esc":
            self.ui.pop()
            return
        if isinstance(top, TextPanel):
            nav = self._nav(t)
            step = {"up": -1, "down": 1, "pgup": -10, "pgdn": 10, "home": -10 ** 6,
                    "end": 10 ** 6}.get(nav)
            if step is not None:
                top.move(step)
            elif t in ("enter", "space") or self.bindings.global_func(t) == top.kind:
                self.ui.pop()
            return
        if isinstance(top, Menu):
            if top.kind == "use" and len(t) == 1 and "a" <= t <= "z":
                for i, it in enumerate(top.items):
                    if it.action == ("use", t):
                        self.ui.pop()
                        self.use_item(t)
                        return
                return
            nav = NAV.get(t) if top.kind == "use" else self._nav(t)
            if nav == "up":
                top.move(-1)
            elif nav == "down":
                top.move(1)
            elif nav in ("pgup", "pgdn"):
                top.page(-1 if nav == "pgup" else 1)
            elif nav in ("home", "end"):
                top.page(-len(top.items) if nav == "home" else len(top.items))
            elif t in ("enter", "space"):
                it = top.items[top.sel] if top.items else None
                if it is not None and it.action is not None:
                    self.ui.pop()
                    self.menu_action(it.action)
            elif len(t) == 1 and t.isdigit() and t != "0":
                n = int(t)
                acts = [it for it in top.items if it.action is not None]
                if n <= len(acts):
                    self.ui.pop()
                    self.menu_action(acts[n - 1].action)
            elif top.kind == "game" and self.bindings.global_func(t) == "menu":
                self.ui.pop()

    def menu_action(self, a) -> None:
        kind = a[0]
        if kind == "steps":
            self.run_steps(a[1], a[2] if len(a) > 2 else None)
        elif kind == "func":
            if self.at_command():
                self.do_function(a[1])
            else:
                self.hint = ("hint.busy", {})
        elif kind == "use":
            self.use_item(a[1])
        elif kind == "itemmenu":
            self.open_item_menu(a[1])
        elif kind == "ui":
            name = a[1]
            if name == "settings":
                self.open_settings()
            elif name in ("keyref", "codex"):
                self.open_codex()
            elif name == "msglog":
                self.open_msglog()
            elif name == "logs":
                self.open_logs_folder()
            elif name == "close":
                pass
        elif kind == "raw":
            self.press(a[1])
        elif kind == "note":
            self.open_note_for_letter(a[1])
        elif kind == "rest":
            self.start_rest(a[1], a[2] if len(a) > 2 else 0)
        elif kind == "quit_confirm":
            self.open_quit_confirm()
        elif kind == "quit_now":
            self.quit_now()
        elif kind == "save":
            self.save_from_menu()

    # ---------------------------------------------------------------- notes
    def open_note_for_letter(self, letter: str) -> None:
        l = self.inv_line(letter)
        key = line_key(l) if l is not None else None
        if key is None:
            return
        self.ui.append(NoteEdit(key, kind_of_line(l), self.shown_name(l), self.notes.get(key) or ""))

    def open_note(self, entry: dict) -> None:
        self.ui.append(NoteEdit(entry["key"], entry["kind"], entry["msg"], entry.get("note") or ""))

    def _note_trigger(self, top: NoteEdit, t: str) -> None:
        if t == "esc":
            self.ui.pop()
        elif t == "enter":
            self.notes.set(top.key, top.text, top.item_kind)
            self.ui.pop()
        elif t == "backspace":
            top.text = top.text[:-1]
        elif t == "delete":
            top.text = ""
        else:
            add = " " if t == "space" else t[5:] if t.startswith("text:") else (
                t if len(t) == 1 and t.isprintable() else "")
            top.text = fit_width(top.text + add, MAX_NOTE)

    def wants_ime(self) -> bool:
        """Whether the IME should be enabled right now: only while a text box (the small name box, the note box, the
        name + note editor) is open."""
        top = self.ui[-1] if self.ui else None
        if isinstance(top, NoteEdit):
            return True
        if getattr(top, "kind", "") == "codex":
            return top.editing is not None         # editing a display name in the codex
        return not self.ui and self.call_box() is not None and self.modal is None

    def _pickup_note(self, res) -> None:
        """Something was picked up this step (pack.now message) and that kind of item has a note: float it for a few
        seconds next to the newly picked-up cell."""
        self.note_flash = None
        for mr in getattr(res, "message_records", ()) or ():
            for p in getattr(mr, "parts", ()):
                r = p.rec
                if r is not None and r.id == "pack.now":
                    letter = r.args.get("letter", "")
                    l = self.inv_line(letter)
                    if l is None:
                        continue
                    lines = []
                    note = self.notes.for_line(l)
                    if note:
                        lines.append(("note.flash", {"note": note}))
                    if lines:
                        self.pick_flash = {"letter": letter, "lines": lines, "until": None}

    def item_tip(self, letter: str) -> list:
        """The hover box over an item in a pack cell / the equipment bar: name, an explanation of the bonuses already
        shown in the name, when it was last used, and the note for that kind. Only explains what the screen already
        shows (nothing for unidentified items or bonuses not in the name). Fixed rules that are the same in every game
        may be shown: for weapons, the damage dice of that kind (wielded, thrown; frontend/rules.py). The name follows
        the codex display name (shown_name); when it differs from the game's, the second line gives "Name in the game:
        ..."."""
        l = self.inv_line(letter)
        if l is None:
            return []
        shown = self.shown_name(l)
        orig = records_item_name(l)
        out = [shown]
        if shown.rec is not orig.rec or shown.text != orig.text:
            out.append(("tip.orig", {"name": orig}))
        a = getattr(l.name_record, "args", {}) or {}
        if l.type_char == ")" and isinstance(a.get("plus"), tuple):
            h, d = a["plus"]
            out.append(("tip.weapon", {"h": _sgn(h), "d": _sgn(d)}))
        rule = self.weapon_rule(l)
        if rule is not None:
            out.append(rule)
        elif l.type_char == "]" and "plus" in a and "ac" in a:
            out.append(("tip.armor", {"p": _sgn(a["plus"]), "ac": a["ac"]}))
        if self.watch is None:
            out.extend(self.usage.last_use(line_key(l)))
        note = self.notes.for_line(l)
        if note:
            out.append(("tip.note", {"note": note}))
        return out

    # ---------------------------------------------------------------- shown names
    def shown_name(self, line) -> Msg:
        """The name shown for an item in the pack: the codex display name (the real name if none was given) when this
        game confirms which kind it is and the codex has it unlocked; otherwise as is. Six places (equipment bar, pack
        popup / item popup, the original i list, the "use" list, item menu titles, discoveries) and hovering go
        through here; the message area, message log, tombstone and game log do not (they are verbatim original text).
        As is while watching."""
        from .usage import shown_name
        return shown_name(line, self.view, self.usage.confirmed, self.codex, watching=self.watch is not None)

    def shown_line(self, line) -> Msg:
        """A line with its letter like "a) name" (for lists and menu titles)."""
        from core import Rec
        m = self.shown_name(line)
        if m.rec is not None:
            return Msg(line.letter + ") " + m.text, Rec("inv.line", {"letter": line.letter, "item": m.rec}))
        from .i18n import text as _text
        return Msg(line.letter + ") " + _text(m))

    def shown_equip(self, line) -> Msg:
        """The name in the equipment bar: without the trailing "(weapon in hand / being worn / on left / right hand)"
        note (the equipment-bar line already says that)."""
        a = getattr(getattr(line, "name_record", None), "args", None)
        if isinstance(a, dict) and "use" in a:
            from core import Rec
            from .i18n import render as _render
            r2 = Rec("item", {k: v for k, v in a.items() if k != "use"})
            line = SimpleNamespace(letter=line.letter, type_char=line.type_char, name_record=r2,
                                   appearance=getattr(line, "appearance", ""), name=_render(r2, "en"))
        return self.shown_name(line)

    # ---------------------------------------------------------------- the discoveries list
    def toggle_disc(self) -> None:
        top = self.ui[-1] if self.ui else None
        if isinstance(top, DiscPanel):
            self.ui.pop()
        elif self.mode == "play" and self.view is not None:
            self.ui.append(DiscPanel())

    def disc_entries(self, tab: int = 0) -> list:
        """Entries of the list: {key, t, app, kind, group, guess, real, msg (shown name), orig (the game's name), note,
        use (last used), line (for drawing the icon)}. Sources: view().discoveries (kinds known / named, what the
        original's D command lists), kinds used or confirmed by a message in this game, and kinds with notes (weapons,
        armor, food and the amulet can have notes too; they appear under "All" and "Other"). Ordered by type, then
        known (real name, alphabetical), named / used (name, alphabetical), notes only (look, alphabetical): never in
        core's internal kind order, so the order reveals nothing about unknown kinds."""
        from core import Rec
        from .i18n import render
        want = DISC_TABS[tab] if 0 <= tab < len(DISC_TABS) else "all"
        disc = self.view.discoveries if self.view is not None else {}
        seen = set()
        rows = []

        def make(t, app, name, guess, kind):
            a = {"t": t, "n": 1, "drop": False}
            if t in OTHER_TYPES:
                if t in (")", "]"):
                    a["name"] = Rec("w", {"c": "weapon" if t == ")" else "armor", "s": app})
                elif t == ":" and app == "fruit":
                    st = getattr(self.view, "settings", None) or {}
                    a["fruit"] = Rec("w", {"c": "fruit", "s": st.get("fruit") or "slime-mold"})
            else:
                look_cat = {"!": "color", "=": "stone"}.get(t) or ("wood" if kind == "staff" else "metal")
                real_cat = {"!": "potion", "?": "scroll", "=": "ring", "/": "stick"}[t]
                if t != "?":
                    a["look"] = Rec("w", {"c": look_cat, "s": app})
                    a["kind"] = kind
                if name:
                    a["real"] = Rec("w", {"c": real_cat, "s": name})
                elif guess is not None:
                    a["guess"] = guess
                elif t == "?":
                    a["title"] = app
            rec = Rec("item", a)
            key = note_key(t, app)
            used = self.usage.uses.get(key) if self.watch is None else None
            group = 0 if name else 1 if (guess is not None or used or key in self.usage.confirmed) else 2
            line = SimpleNamespace(type_char=t, name_record=rec, appearance=app, name=render(rec, "en"))
            rows.append({"key": key, "t": t, "app": app, "kind": kind, "group": group,
                         "guess": guess, "real": name,
                         "sort": (ALL_TYPES.index(t), group, (name or guess or app).lower()),
                         "msg": self.shown_name(line), "orig": Msg(line.name, rec), "note": self.notes.get(key),
                         "use": self.usage.use_text(used) if used else None,
                         "use_turn": used.get("turn") if used else None,
                         "line": line})
            seen.add(key)

        for t in ALL_TYPES:
            if want != "all" and want != t and not (want == "other" and t in OTHER_TYPES):
                continue
            if t in NOTE_TYPES:
                for d in disc.get(t, ()):
                    kind = {"!": "potion", "?": "scroll", "=": "ring"}.get(t) or d.get("stick_kind", "wand")
                    make(t, d["appearance"], d.get("name"), d.get("guess"), kind)
                # kinds used or confirmed by a message in this game (not identified yet)
                for key in sorted(set(self.usage.uses) | set(self.usage.confirmed)):
                    if key[:1] == t and key not in seen and self.watch is None:
                        app = key[2:]
                        kind = {"!": "potion", "?": "scroll", "=": "ring"}.get(t)
                        if kind is None:
                            kind = next((stick_kind_of(l_) for l_ in self.view.inventory
                                         if l_.type_char == "/" and l_.appearance == app), "wand")
                        make(t, app, None, None, kind)
            for key, e in sorted(self.notes.items.items()):
                if e["t"] == t and key not in seen:
                    make(t, e["app"], None, None, e["kind"])     # kinds with notes
            if t == ")" and self.view is not None:
                # weapon kinds in the pack are listed too (the original always shows the kind name), with their damage dice
                for l in self.view.inventory:
                    k = kind_key(l) if l.type_char == ")" else None
                    if k is not None and note_key(")", k[1]) not in seen:
                        make(")", k[1], None, None, "weapon")
        for r in rows:
            if r["t"] == ")":
                r["rule"] = self.weapon_rule(r["line"])
        rows.sort(key=lambda r: r["sort"])
        return rows

    def open_disc_edit(self, entry: dict) -> None:
        """Clicking an entry in the discoveries list: opens that kind's note box directly (display names are given in
        the codex)."""
        if entry.get("key"):
            self.open_note(entry)

    def _disc_trigger(self, top: DiscPanel, t: str) -> None:
        b = self.bindings.command(t)
        if t == "esc" or (b is not None and b[0] == "discoveries"):
            self.ui.pop()
            return
        rows = self.disc_entries(top.tab)
        nav = NAV.get(t) or (self._nav(t) if t != "tab" else None)
        if t == "tab" or nav == "right":
            top.tab = (top.tab + 1) % len(DISC_TABS)
            top.sel = top.scroll = 0
        elif t == "shift+tab" or nav == "left":
            top.tab = (top.tab - 1) % len(DISC_TABS)
            top.sel = top.scroll = 0
        elif nav in ("up", "down", "pgup", "pgdn"):
            d = {"up": -1, "down": 1, "pgup": -10, "pgdn": 10}[nav]
            top.sel = max(0, min(len(rows) - 1, top.sel + d)) if rows else 0
            if top.sel < top.scroll:
                top.scroll = top.sel
            elif top.sel >= top.scroll + top.view_rows:
                top.scroll = top.sel - top.view_rows + 1
        elif t in ("enter", "space") and rows:
            self.open_disc_edit(rows[min(top.sel, len(rows) - 1)])
        elif len(t) == 1 and t in "123456":
            top.tab = int(t) - 1
            top.sel = top.scroll = 0

    # ---------------------------------------------------------------- rest until ...
    def open_rest_menu(self, anchor=None) -> None:
        """The right-click menu of the "rest" button. "Rest until ..." lives in the search button's right-click menu;
        only the plain "rest" (the original ., one turn) is here."""
        items = [MenuItem(("rest.once", {}), ("func", "rest"), self.key_hint("rest"))]
        self.ui.append(Menu("rest", ("rest.menu.title", {}), items, anchor))

    def open_search_menu(self, anchor=None) -> None:
        """The right-click menu of the "search" button: 10 / 20 / 50 turns, until something is found, until hit points
        are full, until the hunger state changes. Every one sends original s keys one at a time; as in the original it
        stops on finding a secret door / hidden passage / trap (_rest_tick), and the other stop conditions remain."""
        items = [MenuItem(("search.n", {"n": n}), ("rest", "turns", n)) for n in (10, 20, 50)]
        items += [MenuItem(("search.found", {}), ("rest", "found", SEARCH_MAX)),
                  MenuItem(("rest.hp", {}), ("rest", "hp")),
                  MenuItem(("rest.hunger", {}), ("rest", "hunger"))]
        self.ui.append(Menu("search", ("search.title", {}), items, anchor))

    def _track_foot(self, old, res) -> None:
        """Whether there is an item underfoot (whether "pick up" appears in the menu of right-clicking yourself):
        inferred from the screen only: on arriving at a cell, the character it showed before; gone after picking up
        (you now have / gold / a scroll turning to dust); there after dropping (dropped)."""
        hero = self.hero_pos()
        if hero is None or self.view is None:
            self.foot = None
            return
        if old is None or old.status.level != self.view.status.level:
            self.foot = (hero, None)
            return
        ch = self.foot[1] if self.foot is not None and self.foot[0] == hero else None
        oh = None
        for y in range(1, 23):
            x = old.screen[y].find("@")
            if x >= 0:
                oh = (y, x)
                break
        if oh is not None and oh != hero:
            row = old.screen[hero[0]]
            ch = row[hero[1]] if hero[1] < len(row) else None
        from .session import msg_ids
        from .i18n import records
        ids = set()
        for m in records.step_messages(res):
            ids |= msg_ids(m)
        if ids & {"pack.now", "gold.found", "pack.dust"}:
            ch = None
        if "drop.done" in ids:
            ch = ")"
        self.foot = (hero, ch)

    def item_underfoot(self) -> bool:
        hero = self.hero_pos()
        return (self.foot is not None and hero is not None and self.foot[0] == hero
                and self.foot[1] is not None and self.foot[1] in ITEM_CHARS)

    def start_rest(self, goal: str, n: int = 0) -> None:
        """Start "rest until ...": each later tick sends one original s (search); the recording is only a series of s.
        Only looks at what the player can see (hit points and hunger state on the status line, monster letters on
        screen, messages)."""
        if not self.at_command():
            self.hint = ("hint.busy", {})
            return
        st = self.view.status
        if goal == "hp" and st.hp >= st.max_hp:
            self.note_flash = ("rest.already", {})
            return
        limit = max(0, min(REST_MAX, n)) if goal in ("turns", "search", "found") else REST_MAX
        if limit <= 0:
            return
        # goal == "hold": the search key / button is held (the first turn already searched normally when pressed; this is the faster pace)
        self.resting = {"goal": goal, "n": 0, "limit": limit, "next": None,
                        "hunger": st.hunger, "fast": goal == "hold"}

    def stop_rest(self, done: bool = False, found: bool = False, notfound: bool = False) -> None:
        r = self.resting
        self.resting = None
        if r is not None:
            end = (".end.found" if found else ".end.notfound" if notfound else ".end.done" if done
                   else ".end.stopped")
            if r["n"] > 0 or r["goal"] != "hold":
                self.note_flash = ("search" + end, {"n": r["n"]})
        if self.search_hold is not None:
            self.search_hold["stopped"] = True      # stopped by itself: no more searching while the key is still held; press again to search

    def _rest_tick(self, now: float) -> None:
        r = self.resting
        if not self.at_command() or self.ui:
            self.stop_rest()
            return
        if r["next"] is not None and now < r["next"]:
            return
        if not r.get("fast"):
            # The first turn as usual: search, then a pause (the question mark pops up), then faster
            r["fast"] = True
            r["next"] = now + SEARCH_FIRST_GAP
            self._rest_step()
            return
        late = (now - r["next"]) if r["next"] is not None else 0.0
        r["next"] = now + 1.0 / SEARCH_FAST_RATE
        for _ in range(max(1, min(SEARCH_BURST, int(late * SEARCH_FAST_RATE) + 1))):
            if not self._rest_step():
                break

    def _rest_step(self) -> bool:
        """One turn of continuous searching: send an original s, then check whether to stop (found something, a
        message, hit points lost, a new monster, goal reached). Returns True to keep searching."""
        r = self.resting
        st = self.view.status
        hp, mons = st.hp, self._monsters_on_screen()
        around = self._around(self.hero_pos())
        n0 = len(self.game.recording.chunks)
        self.press("s")
        if len(self.game.recording.chunks) == n0:
            self.stop_rest()
            return False
        r["n"] += 1
        res = self.result
        st = self.view.status
        goal = r["goal"]
        new_around = self._around(self.hero_pos())
        if around is not None and new_around is not None and any(
                a != b and b in "+#^" for a, b in zip(around, new_around)):
            # Found something (a neighbouring cell became a door, passage or trap): stop like the count = 0 in the
            # original command.c search(). This applies to every goal
            self.stop_rest(done=(goal == "found"), found=True)
            return False
        danger = (not self.at_command() or st.hp < hp
                  or any(k > mons.get(ch, 0) for ch, k in self._monsters_on_screen().items()))
        reached = ((goal == "hp" and st.hp >= st.max_hp) or (goal == "hunger" and st.hunger != r["hunger"])
                   or r["n"] >= r["limit"])
        # The goal is checked before "stop on any message": a change of hunger state always brings a hunger message
        # from core, which would otherwise always report "stopped"; only dangers (hit points lost, a new monster, no
        # longer reading a command) still count as "stopped"
        if reached and not danger:
            if goal == "found":
                self.stop_rest(notfound=True)   # searched up to the limit and found nothing
            else:
                self.stop_rest(done=True)
            return False
        if bool(res.messages) or bool(res.more_points) or danger:
            self.stop_rest()
            return False
        return True

    def _around(self, hero):
        if hero is None:
            return None
        return tuple(self.screen_char(hero[0] + dy, hero[1] + dx)
                     for dy in (-1, 0, 1) for dx in (-1, 0, 1) if (dy, dx) != (0, 0))

    def open_menu(self) -> None:
        S = lambda k: (k, {})  # noqa: E731
        items = [MenuItem(S("menu.continue"), ("ui", "close")),
                 MenuItem(S("menu.settings"), ("ui", "settings")),
                 MenuItem(S("menu.codex"), ("ui", "codex"), self.key_hint("keyref")),
                 MenuItem(S("menu.msglog"), ("ui", "msglog"), self.key_hint("msglog")),
                 MenuItem(S("menu.about"), ("steps", ((None, "v"),))),
                 MenuItem(S("menu.logs"), ("ui", "logs")),
                 MenuItem(S("menu.save"), ("save",), self.key_hint("save")),
                 MenuItem(S("menu.quit"), ("quit_confirm",), "" if self.modern else "Ctrl+C")]
        self.ui.append(Menu("game", ("menu.title", {}), items))

    # ---------------------------------------------------------------- giving up this game
    def open_quit_confirm(self) -> None:
        """"Give up this game" is confirmed by the frontend first (not through core, no keys sent)."""
        S = lambda k: (k, {})  # noqa: E731
        self.ui.append(Menu("game", S("quit.confirm"), [
            MenuItem(S("quit.confirm.yes"), ("quit_now",)),
            MenuItem(S("quit.confirm.no"), ("ui", "close"))]))

    def _close_overlays(self) -> None:
        """Close the frontend's own popups and pinned popups, stop walking / resting, clear automatic answers. Sends no keys."""
        self.ui = []
        self.pin = None
        self.pin_item = None
        self.stat_pin = None
        self.hold.cancel()
        self.resting = None
        self.autofill = {}

    def _settle_for_quit(self) -> bool:
        """Before giving up / Ctrl+C: deal with the frontend's own questions. Returns False when no key needs to be sent
        (the game is already over, or "really quit?" is already being asked). While "File exists. overwrite?" is asked
        (core already ended the game at S and the save has not been written), go back to before the S as "drop the
        save, keep playing" and continue from there."""
        if self.end_wait or (self.game.over and self.modal is None and not self.more_active):
            return False                    # the game is already over (death, etc.)
        if self.modal is not None:
            if self.modal[0] != "overwrite":
                return False
            from core import load_game
            _, _name, rec, _m = self.modal
            self.modal = None
            notes, stats, lights, rust = self.notes, self.stats, self.lights, self.rust
            floor, traps = self.floor, self.traps
            self._glog_keep = True          # the same game: the game log continues (an undo line removes the S steps)
            self.start(load_game(rec))
            self.notes, self.stats, self.lights, self.rust = notes, stats, lights, rust
            self.floor, self.traps = floor, traps
            self.backup = self.game.clone()
            self.chunks = []
        return True

    def ctrl_c(self) -> None:
        """Ctrl+C with Original keys (cannot be rebound; with Modern keys Ctrl+C is an ordinary key, see quit_key):
        goes straight to core at any time, and core asks "really quit?" as the original does (the original's main.c
        quit() is triggered by SIGINT; core/io.py handles Ctrl-C at every key read as the original does). The
        frontend's own popups are closed first. At a manually confirmed --More-- it asks at that --More--, as the
        original does (session._more_key)."""
        if self.mode != "play" or self.game is None:
            return
        self._close_overlays()
        if self.modal is not None and self.modal[0] == "quit":
            return                          # "really quit?" is already being asked
        if not self._settle_for_quit():
            return
        if self.more_active:
            if self.backup is not None and self.chunks:
                self._more_key("\x03")
                return
            self.more_idx = len(self.result.more_points)   # no backup (first step after loading): skip the remaining --More--
            if self.game.over:
                self._game_over()
                return
        self.press("\x03")

    def quit_now(self) -> None:
        """"Give up this game" (after confirming in the menu): giving up always wins, unaffected by any question,
        --More-- or popup. The frontend's own popups are closed first, then the original Ctrl-C + 'y' is sent (the
        original can ask "really quit?" at any key read); the recording only has these two original keys. At a manually
        confirmed --More--, as in the original, Ctrl-C is pressed at the current --More-- and answered y (back to the
        backup before the command, resending the original keys + spaces + Ctrl-C + y)."""
        if self.mode != "play" or self.game is None:
            return
        self._close_overlays()
        if self.modal is not None and self.modal[0] == "quit":
            self._modal_key("y")            # "really quit?" is being asked: answer y
            return
        if not self._settle_for_quit():
            return
        if self.more_active:
            k = self.more_idx + 1
            if self.backup is not None and self.chunks:
                self._resend(self.chunks[-1] + " " * (k - 1) + "\x03y", k)
                return
            self.more_idx = len(self.result.more_points)
            if self.game.over:
                self._game_over()
                return
        self.press("\x03y")

    def save_from_menu(self) -> None:
        """Menu "Save and quit": the original S is a command and only works while reading a command (only what the
        original could send is sent)."""
        if not self.at_command():
            self.hint = ("hint.save_busy", {})
            return
        self.run_steps(((None, "S"),))

    def open_settings(self) -> None:
        from .settings_ui import SettingsScreen
        self.ui.append(SettingsScreen(self, in_game=(self.mode == "play")))

    def open_codex(self, page: str | None = None) -> None:
        """The codex (sends no keys, uses no turn, can be opened at any time). Pressing it again while open closes it."""
        from .codex_ui import CodexPanel
        top = self.ui[-1] if self.ui else None
        if getattr(top, "kind", "") == "codex":
            if page is None:
                self.ui.pop()
            else:
                top.set_page(page)
            return
        self.ui.append(CodexPanel(self.codex, page, in_game=(self.mode == "play")))

    def open_msglog(self) -> None:
        p = TextPanel("msglog", "msglog.title", list(self.msglog) or [Msg("", Rec("fe.empty", {}))])
        p.scroll = 10 ** 6
        self.ui.append(p)

    # ---------------------------------------------------------------- the combined "use" key
    def open_use_picker(self) -> None:
        if not self.view.inventory:
            self.hint = ("hint.empty_pack", {})
            return
        items = [MenuItem(self.shown_line(l), ("use", l.letter)) for l in self.view.inventory]
        self.ui.append(Menu("use", ("use.title", {}), items))

    def use_item(self, letter: str) -> None:
        """"Use": looks only at the item's type character (and whether it is in use) and sends the matching original
        command."""
        l = self.inv_line(letter)
        if l is None:
            return
        c = l.type_char
        if c == "!":
            self.run_steps(((None, "q"), ("item", letter)))
        elif c == "?":
            self.run_steps(((None, "r"), ("item", letter)))
        elif c == ":":
            self.run_steps(((None, "e"), ("item", letter)))
        elif c == ")":
            self.run_steps(((None, "w"), ("item", letter)))
        elif c == "]":
            if l.in_use == "armor":
                self.run_steps(((None, "T"),))
            else:
                self.run_steps(((None, "W"), ("item", letter)))
        elif c == "=":
            if l.in_use in ("left", "right"):
                self.run_steps(((None, "R"),), {"hand": "l" if l.in_use == "left" else "r"})
            else:
                self.run_steps(((None, "P"), ("item", letter)))
        elif c == "/":
            self.run_steps(((None, "z"),), {"item": letter})
        else:
            self.hint = ("hint.cant_use", {})

    # ---------------------------------------------------------------- right-click menu of pack items
    def item_actions(self, l) -> tuple:
        """The right-click menu of this item: (this type's original commands, general commands), each entry (UI text
        key act.*, action, function name).

        First the commands of the type (eat, quaff, read, put on / remove, wear / take off, zap; with a bow in hand,
        "fire" on the bow and arrows), then the general commands for every item: throw (or "throw this bow"), drop,
        wield (w), call, note, and finally inspect (I). Decided only by the visible type character, kind names (bow,
        arrow) and "in use", never by curses, real names, charges or other hidden properties; menu items send original
        keys directly and core judges them as the original does (the original lets you try any command on any item)."""
        L_ = l.letter
        q = lambda key: ("steps", ((None, key), ("item", L_)))  # noqa: E731
        c = l.type_char
        main = []
        if c == ":":
            main.append(("act.eat", q("e"), "eat"))
        elif c == "!":
            main.append(("act.quaff", q("q"), "quaff"))
        elif c == "?":
            main.append(("act.read", q("r"), "read"))
        elif c == "=":
            if l.in_use in ("left", "right"):
                main.append(("act.remove", ("steps", ((None, "R"),),
                                            {"hand": "l" if l.in_use == "left" else "r"}), "remove"))
            else:
                main.append(("act.puton", q("P"), "puton"))
        elif c == "]":
            if l.in_use == "armor":
                main.append(("act.takeoff", ("steps", ((None, "T"),)), "takeoff"))
            else:
                main.append(("act.wear", q("W"), "wear"))
        elif c == "/":
            main.append(("act.zap", ("steps", ((None, "z"),), {"item": L_}), "zap"))
        bow = self.wielding_bow()
        kind = kind_key(l)
        throw_self = ("steps", ((None, "t"),), {"item": L_})
        if kind == ("weapon", "short bow") and l.in_use == "weapon":
            # Fire: t asks the direction first (get_dir), then missile() asks what to throw; answered automatically
            # when the pack has exactly one stack of arrows
            main.append(("act.fire", ("steps", ((None, "t"),), self.fire_autofill()), "throw"))
            throw = ("act.throw_bow", throw_self, "throw")
        elif kind == ("weapon", "arrow") and bow:
            main.append(("act.fire", throw_self, "throw"))
            throw = None
        else:
            throw = ("act.throw", throw_self, "throw")
        common = ([throw] if throw is not None else []) + [
            ("act.drop", q("d"), "drop"), ("act.wield", q("w"), "wield")] + (
            [] if self.modern else [("act.call", q("c"), "call")]) + [   # Modern keys have no "call"
            ("act.note", ("note", L_), None),
            ("act.inv_one", q("I"), "inv_one")]
        return main, common

    def open_item_menu(self, letter: str, anchor=None) -> None:
        l = self.inv_line(letter)
        if l is None:
            return
        main, common = self.item_actions(l)
        items = [MenuItem(self.shown_line(l))]
        for key, a, fid in main:
            items.append(MenuItem((key, {}), a, self.key_hint(fid) if fid else ""))
        if main:
            items.append(MenuItem(("act.more", {})))
        for key, a, fid in common:
            if key == "act.note" and line_key(l) is None:
                continue
            items.append(MenuItem((key, {}), a, self.key_hint(fid) if fid else ""))
        top = self.ui[-1] if self.ui else None
        if isinstance(top, Menu) and top.kind == "item":
            # Right-clicking another line of the original inventory list replaces the item menu already open instead
            # of stacking a second one (stacked menus raised IndexError when the mouse moved over the lower menu's lines)
            self.ui.pop()
        self.ui.append(Menu("item", None, items, anchor))

    # ---------------------------------------------------------------- context menu on the map
    def map_menu(self, y: int, x: int, anchor=None) -> None:
        hero = self.hero_pos()
        ch = self.screen_char(y, x)
        items = []
        name = self.what_at(y, x)
        if name is not None:
            items.append(MenuItem(self._remembered(name, y, x)))
        if hero is not None:
            dy, dx = y - hero[0], x - hero[1]
            d = DELTA_DIR.get((dy, dx))
            F = lambda fid: ("func", fid)  # noqa: E731
            if (dy, dx) == (0, 0):
                # "Pick up" appears only when there is an item underfoot (inferred from the screen); searching 10 times
                # is in the "search" right-click menu
                fids = ["rest", "search"] + (["pickup"] if self.item_underfoot() else []) + [
                    "down_stairs", "up_stairs"]
                for fid in fids:
                    items.append(MenuItem(("fn." + fid, {}), F(fid), self.key_hint(fid)))
            elif d is not None:
                if ch == "^":
                    items.append(MenuItem(("ctx.trap_id", {}), ("steps", ((None, "^"),
                                                                          ("direction", d)))))
                    items.append(MenuItem(("ctx.step_on", {}), ("steps", ((None, d),))))
                elif "A" <= ch <= "Z":
                    # f / F live only here (no default keys with Modern keys). The descriptions follow command.c /
                    # fight.c: f attacks every turn until it dies, it leaves its spot, another monster attacks you,
                    # the hunger state changes, or your hit points are no more than the worst hit taken during this
                    # fight; F (kamikaze) ignores hit points. Only works on visible monsters.
                    items.append(MenuItem(("ctx.attack", {}), ("steps", ((None, d),)), "",
                                          ("ctx.attack.desc", {})))
                    items.append(MenuItem(("ctx.fight", {}), ("steps", ((None, "f"),
                                                                        ("direction", d))),
                                          self.key_hint("fight"), ("ctx.fight.desc", {})))
                    items.append(MenuItem(("ctx.fight_death", {}), ("steps", ((None, "F"),
                                                                              ("direction", d))),
                                          self.key_hint("fight_death"), ("ctx.fight_death.desc", {})))
                elif ch in ITEM_CHARS:
                    items.append(MenuItem(("ctx.walk_pick", {}), ("steps", ((None, d),))))
                    items.append(MenuItem(("ctx.walk_nopick", {}), ("steps", ((None, "m"),
                                                                              ("direction", d)))))
                elif ch != " ":
                    items.append(MenuItem(("ctx.walk", {}), ("steps", ((None, d),))))
            elif "A" <= ch <= "Z" and (dy == 0 or dx == 0 or abs(dy) == abs(dx)):
                s = (1 if dy > 0 else -1 if dy < 0 else 0, 1 if dx > 0 else -1 if dx < 0 else 0)
                d = DELTA_DIR[s]
                fire = self.wielding_bow()
                items.append(MenuItem(("ctx.fire_at" if fire else "ctx.throw_at", {}),
                                      ("steps", ((None, "t"), ("direction", d)),
                                       self.fire_autofill() if fire else {})))
                items.append(MenuItem(("ctx.zap_at", {}), ("steps", ((None, "z"),
                                                                     ("direction", d)))))
        if items:
            self.ui.append(Menu("ctx", None, items, anchor))

    def _remembered(self, m: Msg, y: int, x: int) -> Msg:
        if self.view.visible is not None and (y, x) not in self.view.visible:
            return Msg(m.text, Rec("fe.remembered", {"what": m.rec}))
        return m

    # ================================================================ mouse
    def click(self, x: int, y: int, button: str, mods=()) -> None:
        """A mouse press at canvas coordinates. button: left / right / middle / x1 / x2; mods: {'shift','ctrl','alt'}."""
        if getattr(self, "end_wait", False) and self.anim.dying():
            self.anim.skip()                # the hero is falling: this click only fast-forwards to the last frame; one more click goes to the tombstone
            return
        self.anim.skip()                    # an animation playing ends at once (it does not block this click)
        self.hint = None
        self.pin = None                 # clicking elsewhere: the pinned cell info disappears (set again below when clicking the map)
        self.pin_item = None
        if self.resting is not None:
            self.stop_rest()                # during "rest until ...": a click stops at once
            return
        trig = "".join(m + "+" for m in ("ctrl", "alt", "shift") if m in mods) + "mouse:" + button
        top = self.ui[-1] if self.ui else None
        if top is not None and getattr(top, "kind", "") == "settings" and top.capturing():
            top.capture_trigger(trig)
            return
        hits = self.hits if getattr(self, "hits_state", None) == self.hit_state() else []
        for rect, action in reversed(hits):
            if L.inside(rect, x, y):
                self._hit(action, button)
                return
        if top is not None:
            b = self.bottom().button_at(x, y) if self.mode == "play" else None
            if isinstance(top, DiscPanel) and b is not None and b.id == "discoveries":
                self.ui.pop()                  # the discoveries button clicked again: close the list
            elif isinstance(top, (Menu, DiscPanel)) or button == "right" or (
                    isinstance(top, TextPanel) and top.kind == "msglog"):
                self.ui.pop()                  # a click outside the popup (message log: also clicking the message area again): close it
            return
        if self.mode == "end":
            if button == "left":
                self.press(" ")               # end screen: a click = next page
            return
        if self.mode != "play" or self.game is None:
            return
        if button == "left" and L.inside(L.LOG_BTN, x, y):
            self.open_msglog()                # the "message log" button at the top left of the message area
            return
        if self.modal is not None:
            return
        if self.more_active:
            if button == "left":
                b = self.bottom().button_at(x, y)
                if b is not None and b.left is not None and b.left[0] == "ui" and                         b.left[1] in ("menu", "keyref", "disc"):
                    # The "Menu", "Help" and "Discoveries" buttons also open at a --More-- (like F10, F1: no keys
                    # sent) instead of counting as "continue"
                    self.press_button(b, "left")
                    return
                self.press(" ")               # at a --More-- a left click anywhere else = continue
            return
        if button == "left" and L.in_msg_area(x, y):
            if self.detect_marks():
                self.press(" ")               # detection marks shown: clicking the message area = done looking (like space)
                return
            self.open_msglog()                # a left click on the message area opens the message log
            return
        if button == "left":
            for key, r in (getattr(self, "stat_rects", None) or {}).items():
                if L.inside(r, x, y):         # clicking strength / a status tag = pin its popup (click again to close)
                    self.stat_pin = None if self.stat_pin == key else key
                    return
        if self.game.over:
            if button == "left":
                self.press(" ")               # the last messages held after death: a click goes to the tombstone
            return
        if self._view_click(x, y, button):
            return                            # the minimap (click / drag = look there)
        panel = self.bottom()
        b = panel.button_at(x, y)
        if b is not None:
            search = b.id == "search" and button == "left" and self.at_command()
            self.press_button(b, button)
            if search and self.at_command() and not self.ui:
                # Holding the "search" button = continuous search (like holding the search key), stops when released
                self.search_hold = {"trig": "mouse:left", "t": None, "stopped": False}
            return
        letter = panel.inv_at(x, y)
        if letter is not None:
            self._inv_click(letter, button, (x, y))
            return
        slot = panel.equip_at(x, y)
        if slot is not None:
            l = next((l for l in self.view.inventory if l.in_use == slot), None)
            if l is not None:
                self._inv_click(l.letter, button, (x, y), "equip")
            return
        cell = self.cell_at(x, y)
        if cell is not None:
            self._map_click(cell, button, trig, set(mods), (x, y))

    def _hit(self, action, button: str) -> None:
        kind = action[0]
        if kind == "menu":                     # ('menu', index): an entry of the topmost menu
            top = self.ui[-1] if self.ui else None
            if isinstance(top, Menu) and 0 <= action[1] < len(top.items):
                it = top.items[action[1]]
                if button == "right" and top.kind == "use" and it.action:
                    self.ui.pop()
                    self.open_item_menu(it.action[1])
                    return
                if it.action is not None and button == "left":
                    self.ui.pop()
                    self.menu_action(it.action)
            return
        if kind == "pick":                     # a line of the item popup / core's inventory
            if button == "left":
                if self.game.waiting.kind == "item" and not self.more_active:
                    self.press(action[1])
            elif button == "right":
                self.open_item_menu(action[1])
            return
        if kind == "raw":
            if button == "left":
                self.press(action[1])
            return
        if kind == "title":
            if button == "left":
                self.menu = action[1]
                self._title_choose(self.TITLE_ITEMS[action[1]])
            return
        if kind == "keeplog":                  # "Keep this game forever" on the result screen
            if button == "left":
                self.keep_log()
            return
        if kind == "recenter":                 # the "Back to you" button on the map
            if button == "left":
                self.recenter()
            return
        if kind == "loadrow":                  # a line of the load list
            if button == "left" and 0 <= action[1] < len(self.saves):
                self.menu = action[1]
                self._load_key("\r")
            return
        if kind == "codex":                    # codex: ('codex', 'page' / 'row' / 'close' / 'unlock' / ...)
            top = self.ui[-1] if self.ui else None
            if getattr(top, "kind", "") == "codex" and button == "left":
                if not top.click(action):
                    self.ui.pop()
            return
        if kind == "first":
            if button == "left":
                self.choose_first(self.FIRST_ITEMS[action[1]])
            return
        if kind == "settings":
            top = self.ui[-1] if self.ui else None
            if top is not None and getattr(top, "kind", "") == "settings":
                top.click(action[1:], button)
            return
        if kind == "close":
            if self.ui:
                self.ui.pop()
            return
        if kind == "disc":                     # discoveries list: ('disc', 'tab' / 'row', index)
            top = self.ui[-1] if self.ui else None
            if isinstance(top, DiscPanel) and button == "left":
                if action[1] == "tab":
                    top.tab = action[2]
                    top.sel = top.scroll = 0
                else:
                    rows = self.disc_entries(top.tab)
                    if 0 <= action[2] < len(rows):
                        top.sel = action[2]
                        self.open_disc_edit(rows[action[2]])
            return
        if kind == "note_ok":
            top = self.ui[-1] if self.ui else None
            if isinstance(top, NoteEdit) and button == "left":
                self._note_trigger(top, "enter")
            return
        if kind == "panel":                    # scrolling in a panel
            top = self.ui[-1] if self.ui else None
            if isinstance(top, TextPanel):
                top.move(action[1])

    def press_button(self, b, button: str) -> None:
        act = b.left if button == "left" else b.right if button == "right" else None
        if act is None:
            return
        kind = act[0]
        if kind == "ui":
            name = act[1]
            if name == "keyref":
                self.open_codex()                # the "Help" button opens the codex
            elif name == "menu":
                self.open_menu()
            elif name == "disc":
                self.toggle_disc()
            elif name in ("rest_menu", "search_menu"):
                if self.at_command():
                    (self.open_rest_menu if name == "rest_menu" else self.open_search_menu)()
                else:
                    self.hint = ("hint.busy", {})
            return
        if not self.at_command():
            self.hint = ("hint.busy", {})
            return
        if kind == "func":
            self.do_function(act[1])
        elif kind == "steps":
            self.run_steps(act[1])

    def _inv_click(self, letter: str, button: str, pos, where: str = "grid") -> None:
        l = self.inv_line(letter)
        w = self.game.waiting
        if button == "left":
            if w.kind == "item":
                self.press(letter)            # choosing an item: clicking one = pressing its letter (any type can be chosen, as in the original)
            elif l is not None:
                # A left click pins this item (the popup stays next to it until the next action)
                self.pin_item = (letter, where)
        elif button == "right" and l is not None:
            self.open_item_menu(letter, pos)

    def _map_click(self, cell, button: str, trig: str, mods: set, pos) -> None:
        """The mouse on the map (hover for information, right click for a menu, left click to choose; the mouse does
        not move the hero)."""
        y, x = cell
        w = self.game.waiting
        hero = self.hero_pos()
        if w.kind == "direction":
            if button == "right":
                self.press(ESC)
                return
            if self.bindings.map_func("mouse:" + button) != "map_primary" or hero is None:
                return
            dy, dx = y - hero[0], x - hero[1]
            if (dy, dx) != (0, 0) and (dy == 0 or dx == 0 or abs(dy) == abs(dx)):
                s = (1 if dy > 0 else -1 if dy < 0 else 0, 1 if dx > 0 else -1 if dx < 0 else 0)
                self.press(DELTA_DIR[s])
            else:
                self.hint = ("hint.eight_dirs", {})
            return
        base = "mouse:" + button
        fid = self.bindings.map_func(base) if not mods - {"shift", "ctrl"} else None
        if fid == "map_primary":
            # A left click on the map = show this cell's basic information (as hovering does), staying until the next
            # action or a click elsewhere; no menu, no keys sent
            if whatis(self.screen_char(y, x)) is not None:
                self.pin = (y, x)
            return
        if w.kind != "command":
            return
        if fid == "map_secondary":
            self.map_menu(y, x, pos)
        else:
            b = self.bindings.command(trig)
            if b is not None:
                self.do_function(b[0], b[1])

    def motion(self, x: int, y: int, held: bool = False) -> None:
        """Mouse movement: update the hover information (reads view() only, sends no keys). held: left button held
        (app.py passes it from MOUSEMOTION's buttons; moving with the left button held = dragging the map / minimap).
        A leftover drag ends here when no button is held."""
        self.hover = None
        self.mouse = (x, y)
        if self.mode != "play" or self.view is None:
            return
        if self.drag is not None:
            if held and self._drag_move(x, y):
                return                          # no hover information while dragging the main view / minimap
            if not held:
                self.drag = None
        hits = self.hits if getattr(self, "hits_state", None) == self.hit_state() else []
        for rect, action in reversed(hits):
            if L.inside(rect, x, y):
                if action[0] in ("pick",):
                    self.hover = ("inv", action[1])
                elif action[0] == "recenter":
                    self.hover = ("recenter",)
                elif action[0] == "menu":
                    top = self.ui[-1] if self.ui else None
                    if isinstance(top, Menu) and 0 <= action[1] < len(top.items) \
                            and top.items[action[1]].action is not None:
                        top.sel = action[1]
                return
        if L.inside(L.LOG_BTN, x, y):
            self.hover = ("logbtn",)
            return
        if self.ui:
            return
        panel = self.bottom()
        b = panel.button_at(x, y)
        if b is not None:
            self.hover = ("button", b.id)
            return
        if L.inside(L.HUNGER_RECT, x, y):
            self.hover = ("hunger",)
            return
        for key, r in (getattr(self, "stat_rects", None) or {}).items():
            if L.inside(r, x, y):
                self.hover = ("stat", key)      # strength / status tag
                return
        letter = panel.inv_at(x, y)
        if letter is not None:
            if self.inv_line(letter) is not None:
                self.hover = ("inv", letter, "grid")
            return
        slot = panel.equip_at(x, y)
        if slot is not None:
            l = next((l for l in self.view.inventory if l.in_use == slot), None)
            if l is not None:
                self.hover = ("inv", l.letter, "equip")
            return
        if self.minimap_shown() and L.inside(L.MINI_RECT, x, y):
            z = self.minimap_zone(x, y)
            # Something seen in this block: hover by block (that block lights up on screen, the room outline brightens);
            # nothing seen: only the minimap's description
            self.hover = ("minimap", z[0][0], z[0][1]) if z is not None else ("minimap",)
            return
        cell = self.cell_at(x, y)
        if cell is not None:
            self.hover = ("map",) + cell

    def wheel(self, dy: int) -> None:
        top = self.ui[-1] if self.ui else None
        if top is None and self.inv_scroll_by(-3 * dy):
            return                          # the wheel scrolls the pack list / item popup when it does not fit on one page
        if isinstance(top, TextPanel):
            top.move(-3 * dy)
        elif isinstance(top, Menu):
            top.scroll_by(-3 * dy)
        elif isinstance(top, DiscPanel):
            n = len(self.disc_entries(top.tab))
            top.scroll = max(0, min(max(0, n - top.view_rows), top.scroll - 3 * dy))
        elif top is not None and getattr(top, "kind", "") == "settings":
            top.scroll_by(-3 * dy)
        elif top is not None and getattr(top, "kind", "") == "codex":
            mp = getattr(self, "mouse", None)
            lr = getattr(top, "list_rect", None)
            top.wheel(dy, over_list=bool(mp and lr and lr[0] <= mp[0] < lr[0] + lr[2] and lr[1] <= mp[1] < lr[1] + lr[3]))

    # ================================================================ content for the renderer
    def item_choices(self):
        """While core asks "which item" (get_item), the items the original would list on * (shown automatically).
        The 'I' command's prompt (item_type None) has no * list in the original, so nothing is shown."""
        if self.mode != "play" or self.view is None or self.more_active or self.modal is not None:
            return None
        w = self.view.waiting
        if w.kind != "item" or w.item_type is None or self.ui:
            return None
        return [l for l in self.view.inventory if type_ok(w.item_type, l.type_char)]

    def call_box(self):
        """While core asks for a name (get_str with the prompt call.prompt): 'auto' = the naming prompt the original
        shows by itself after using an unidentified item (misc.c call_it; the frontend presses Esc for the player, so it
        is only seen while watching); 'cmd' = the player's own c command (or a repeating a c); None = not naming.
        Decided from the command tracked like the original (lastcmd.py), not just from the first key (otherwise
        repeating "quaff" with a would take the automatic prompt for one the player asked for)."""
        if self.mode != "play" or self.view is None or self.more_active:
            return None
        w = self.view.waiting
        if w.kind != "line":
            return None
        r0 = self.view.row0_record
        parts = getattr(r0, "parts", ()) if r0 is not None else ()
        if not any(p.rec is not None and p.rec.id == "call.prompt" for p in parts):
            return None
        return "cmd" if self.cmds.own_call() else "auto"

    # ---------------------------------------------------------------- popups and hints
    def toast(self):
        """A hint that does not follow the mouse: (content, style 'warn'/'info'/'dim') or None. Drawn below the middle
        of the map area (above it when the mouse is there). The content is (UI text key, arguments) or a Msg."""
        if self.mode != "play" or self.view is None:
            return None
        if self.hint is not None:
            return self.hint, "warn"
        if getattr(self, "end_wait", False):
            return ("hint.dead", {}), "warn"
        if self.resting is not None:
            return ("search.running", {"n": self.resting["n"]}), "info"
        if self.note_flash is not None and not self.more_active:
            return self.note_flash, "info"
        return None

    def prompt_hint(self):
        """Grey usage notes after the prompt line: choosing a direction, typing a line, a manually confirmed --More--.
        A UI text key or None."""
        if self.mode != "play" or self.view is None or self.modal is not None:
            return None
        if self.more_active:
            return "hint.more"
        if self.call_box() is not None:
            return None
        return {"direction": "hint.direction", "line": "hint.line"}.get(self.view.waiting.kind)

    def _hit_rect(self, action):
        hits = self.hits if getattr(self, "hits_state", None) == self.hit_state() else []
        for rect, a in reversed(hits):
            if a == action:
                return rect
        return None

    def _item_anchor(self, letter: str, where: str):
        panel = self.bottom()
        if where == "equip":
            l = self.inv_line(letter)
            if l is not None and l.in_use in L.EQUIP_SLOTS:
                return panel.equip[L.EQUIP_SLOTS.index(l.in_use)]
        if where == "pick":
            r = self._hit_rect(("pick", letter))
            if r is not None:
                return r
        return panel.cells.get(letter)

    def what_at(self, y: int, x: int):
        """What this map cell is (shared by hovering, left click and the first line of the right-click menu): the
        answer of the original '/' command; for a trap whose kind the player knows (the same records as the map icons,
        frontend/traps.py) the kind is named, otherwise just "trap". None for a blank cell."""
        ch = self.screen_char(y, x)
        if ch == "^":
            name = self.traps.name_at(y, x) if getattr(self, "traps", None) is not None else None
            if name is not None:
                from .i18n import render
                r = Rec("what", {"ch": ch, "desc": Rec("w", {"c": "trap", "s": name})})
                return Msg(render(r, "en"), r)
        return whatis_msg(ch)

    def map_tip(self, y: int, x: int) -> list:
        for my, mx, mch in self.detect_marks():
            if (my, mx) == (y, x):           # a detected mark: only says magic or food, not what lies underneath
                return [(("detect.tip." + self.DETECT_KINDS[mch], {}), "title")]
        ch = self.screen_char(y, x)
        m = self.what_at(y, x)
        if m is None:
            return []
        return [(self._remembered(m, y, x), "title")] + self.monster_rule(ch)

    # ---------------------------------------------------------------- fixed rule information
    def weapon_rule(self, l):
        """The damage dice of a weapon kind (fixed rules, the same in every game): (UI text key, arguments) or None. By
        the visible kind name only."""
        k = kind_key(l) if l is not None and l.type_char == ")" else None
        if k is None or k[0] != "weapon":
            return None
        w = rules.weapon_dice(k[1])
        if w is None:
            return None
        wield, hurl, launcher = w
        if k[1] == "arrow":
            return ("tip.dice.arrow", {"w": rules.dice(wield), "t": rules.dice(hurl)})
        if k[1] == "short bow":
            return ("tip.dice.bow", {"w": rules.dice(wield)})
        return ("tip.dice", {"w": rules.dice(wield), "t": rules.dice(hurl)})

    def monster_rule(self, ch: str) -> list:
        """The fixed values of a monster kind (level, armor, attack dice, traits): the kind comes only from the letter
        shown on screen (whatever is shown while hallucinating), truth() is never read; below level 26 they follow the
        current level (monsters.c new_monster()). Hit points are random and not shown."""
        if not ("A" <= ch <= "Z") or self.view is None:
            return []
        st = rules.monster_stats(ch, self.view.status.level)
        if st is None:
            return []
        if ch == "F":
            dmg = ui("mon.dmg.flytrap")
        elif all(p == "0x0" for p in st["dmg"].split("/")):
            dmg = ui("mon.dmg.none")
        else:
            dmg = rules.dice(st["dmg"])
        out = [(("mon.stats", {"lvl": st["lvl"], "arm": st["arm"], "dmg": dmg}), "info")]
        tags = [ui("mon.flag." + f) for f in st["flags"]]
        if st["haste"]:
            tags.append(ui("mon.flag.haste"))
        if tags:
            out.append((ui("mon.flags", list=ui("list.sep").join(tags)), "text"))
        if st["add"]:
            out.append((("mon.deep", {"n": st["add"]}), "dim"))
        return out

    def button_tip(self, bid: str) -> list:
        """A button's popup: name, description, the current key (and the original key), the right-click action."""
        b = L.BUTTON_BY_ID[bid]
        lk = self.button_label_key(b)
        out = [((lk, {}), "title"), ((lk + ".desc", {}), "text")]
        fid = b.key_of or (b.left[1] if b.left and b.left[0] == "func" else None)
        if fid:
            keys = ", ".join(self.key_name(t) for t in self.bindings.triggers(fid)) or ui("hint.nokey")
            t = ui("hint.keys", keys=keys).strip()
            if BY_ID[fid].keys is not None or BY_ID[fid].group == "move":
                t += ui("hint.orig", orig=self.orig_key_name(fid))
            out.append((t, "dim"))
        if b.right is not None:
            out.append((ui("hint.right", what=ui(b.label_key + ".right")).strip(), "info"))
        return out

    def stat_tip(self, key: str):
        """The popup content for the strength breakdown, level / experience, armor or a status tag (strength and tags
        are worked out from public events, frontend/tracker.py); None when the tag has gone."""
        st = self.stats
        if key == "str":
            lines = st.str_lines(self.view.status.str, ui)
        elif key == "exp":                    # level / experience (fixed rules)
            from .statusbar import exp_tip
            lines = exp_tip(self.view.status, ui)
        elif key == "arm":                    # armor without rings of protection
            from .statusbar import arm_tip
            lines = arm_tip(self.view.status, ui)
        elif key in st.tags_now():
            lines = st.tag_lines(key, ui)
        else:
            return None
        return lines + [(ui("stat.click"), "dim")]

    def _item_lines(self, letter: str) -> list:
        return [(x, "title" if i == 0 else "info") for i, x in enumerate(self.item_tip(letter))]

    @staticmethod
    def _full_panel(u) -> bool:
        """Full-page panels (codex, settings, discoveries, message log): they cover the map, and map / pack popups are
        not drawn."""
        return getattr(u, "kind", "") in ("codex", "settings") or isinstance(u, (DiscPanel, TextPanel))

    def tooltips(self) -> list:
        """The popups to draw right now: [{lines: [(content, style)], anchor: rect, pinned}]. Content is a Msg,
        (UI text key, arguments) or text; style title / text / info / dim. A popup is drawn next to its anchor (what
        the pointer is on) without covering it. Pinned ones (a cell / item clicked with the left button) come first,
        the hovered one last."""
        if self.mode != "play" or self.view is None:
            return []
        out = []
        top = self.ui[-1] if self.ui else None
        if any(self._full_panel(u) for u in self.ui):
            # Full-page panels cover the map and the pack, so their popups are not drawn (even when the mouse has not
            # moved). Discoveries and the message log count as full-page panels too, also with a note box opened on top
            return []
        if isinstance(top, Menu) and top.items and 0 <= top.sel < len(top.items) and \
                top.items[top.sel].desc is not None:
            r = self._hit_rect(("menu", top.sel))
            if r is None:                     # not drawn yet: stick to where the menu was opened
                ax, ay = top.anchor if top.anchor else (L.W // 2, L.MAP_Y + 40)
                r = (ax, ay, 1, 1)
            if r is not None:                 # the description of a menu entry (e.g. "fight" on a right-clicked monster)
                out.append({"lines": [(top.items[top.sel].desc, "text")], "anchor": r, "pinned": False,
                            "side": True})
        hv = self.hover
        pinned = None
        sp = getattr(self, "stat_pin", None)
        if sp is not None:
            r = (getattr(self, "stat_rects", None) or {}).get(sp)
            lines = self.stat_tip(sp)
            if lines is None:
                self.stat_pin = None          # the tag has gone
            elif r is not None:
                pinned = ("stat", sp)
                out.append({"lines": lines, "anchor": r, "pinned": True})
        if self.pin is not None and not self.ui:
            lines = self.map_tip(*self.pin)
            if lines:
                pinned = ("map",) + tuple(self.pin)
                out.append({"lines": lines, "anchor": self.cell_box(*self.pin), "pinned": True})
        if self.pin_item is not None and not self.ui:
            letter, where = self.pin_item
            lines = self._item_lines(letter)
            r = self._item_anchor(letter, where)
            if lines and r is not None:
                pinned = ("inv", letter, where)
                out.append({"lines": lines, "anchor": r, "pinned": True})
        f = self.pick_flash
        if f is not None and not self.ui:
            r = self.bottom().cells.get(f["letter"])
            if r is not None and self.inv_line(f["letter"]) is not None:
                out.append({"lines": [(x, "info") for x in f["lines"]], "anchor": r, "pinned": True})
        if hv is None or (pinned is not None and tuple(hv) == pinned):
            return out
        kind = hv[0]
        if kind == "map" and not self.ui:
            lines = self.map_tip(hv[1], hv[2])
            if lines:
                out.append({"lines": lines, "anchor": self.cell_box(hv[1], hv[2]), "pinned": False})
        elif kind == "minimap" and not self.ui:
            out.append({"lines": [(("hint.minimap", {}), "text")],
                        "anchor": L.MINI_RECT, "pinned": False})
        elif kind == "inv":
            where = hv[2] if len(hv) > 2 else "pick"
            lines = self._item_lines(hv[1])
            r = self._item_anchor(hv[1], where)
            if lines and r is not None:
                out.append({"lines": lines, "anchor": r, "pinned": False})
        elif kind == "button":
            r = self.bottom().buttons.get(hv[1])
            if r is not None:
                out.append({"lines": self.button_tip(hv[1]), "anchor": r, "pinned": False})
        elif kind == "hunger":
            label_, _col, tip = self.hunger_cell()
            out.append({"lines": [(label_, "title"), ((tip, {}), "text")], "anchor": L.HUNGER_RECT,
                        "pinned": False})
        elif kind == "stat" and not self.ui:
            r = (getattr(self, "stat_rects", None) or {}).get(hv[1])
            lines = self.stat_tip(hv[1])
            if r is not None and lines is not None:
                out.append({"lines": lines, "anchor": r, "pinned": False})
        elif kind == "logbtn":
            out.append({"lines": [(("hint.logbtn", {"key": self.key_hint("msglog") or "-"}), "text")],
                        "anchor": L.LOG_BTN, "pinned": False})
        return out

    def hint_text(self):
        """A one-off hint, or the first line of the topmost popup: (UI text key, arguments), a Msg or text; when there
        is none, the usage notes of the prompt line."""
        t = self.toast()
        if t is not None:
            return t[0]
        tips = self.tooltips()
        if tips:
            return tips[-1]["lines"][0][0]
        k = self.prompt_hint()
        return (k, {}) if k else None

    # ---------------------------------------------------------------- the hunger counter
    def hunger_cell(self):
        """The hunger counter at the end of the status line: (text, palette colour, UI text key of the hover
        description). Its stages and when they change follow the status line (the original's hungry_state display);
        the number comes from view().hunger_left (worked out by core from public information, None when it cannot be)."""
        from . import palette as P
        v = self.view
        st = getattr(v.status, "hunger", "") if v is not None else ""
        if st in ("Hungry", "Weak"):
            word = ui("hunger.hungry" if st == "Hungry" else "hunger.weak")
            n = getattr(v, "hunger_left", None)
            col = 14 if st == "Hungry" else 9
            if n is None:
                why = getattr(v, "hunger_unsure", "") or "time"
                return word + " ?", col, "hunger.tip." + why
            return "%s %d" % (word, max(0, n)), col, "hunger.tip.count"
        if st == "Faint":
            return ui("hunger.faint"), P.WARN, "hunger.tip.faint"
        return ui("hunger.fed"), P.TEXT_DIM, "hunger.tip.fed"

    # ---------------------------------------------------------------- key names
    def key_name(self, t: str) -> str:
        return key_label(t)

    def key_hint(self, fid: str) -> str:
        if fid not in BY_ID:
            return ""
        t = self.bindings.first_trigger(fid)
        return key_label(t) if t else ""

    def orig_key_name(self, fid: str) -> str:
        f = BY_ID[fid]
        if f.group == "move":
            return MOVE_KEYS[fid]
        if f.keys is None:
            return "-"
        return "".join(_ctl(c) for c in f.keys)

    def mod_name(self, m: str) -> str:
        return ui("mod." + m)


MONSTER_ATTACK_IDS = frozenset({"fight.frozen", "bite.weaker", "bite.sust", "fight.drain",
                                "fight.purse", "fight.stole"})


def _monster_attack(m) -> bool:
    """Messages of a monster attacking the player (hit / miss on the player, or the effect of a special attack): not
    produced by "this use"."""
    parts = getattr(getattr(m, "rec", None), "parts", None) or ()
    for p in parts:
        r = p.rec
        if r is None:
            continue
        if r.id in ("hit", "miss") and r.args.get("ee") is None:
            return True
        if r.id in MONSTER_ATTACK_IDS:
            return True
    return False


def records_item_name(l) -> Msg:
    from .i18n import records
    return records.item_name(l)


def _ctl(c: str) -> str:
    if ord(c) < 32:
        return "^" + chr(ord(c) + 64)
    return c


KEY_NAMES = {"up": "key.up", "down": "key.down", "left": "key.left", "right": "key.right",
             "home": "Home", "end": "End", "pageup": "PgUp", "pagedown": "PgDn", "enter": "Enter",
             "esc": "Esc", "tab": "Tab", "backspace": "Backspace", "delete": "Del", "insert": "Ins",
             "space": "key.space"}


def key_label(t: str) -> str:
    """The display name of a trigger (in the current language): 'W' -> 'Shift+W', 'kp8' -> 'Keypad 8',
    'mouse:left' -> 'Left mouse button'."""
    if not t:
        return ""
    prefix = ""
    rest = t
    while True:
        for m in ("ctrl+", "alt+", "shift+"):
            if rest.startswith(m) and len(rest) > len(m):
                prefix += m[:-1].capitalize() + "+"
                rest = rest[len(m):]
                break
        else:
            break
    if rest.startswith("mouse:"):
        return prefix + ui("key.mouse." + rest[6:])
    if len(rest) == 1:
        if rest.isalpha() and rest.isupper():
            return prefix + "Shift+" + rest
        return prefix + rest.upper()
    if rest.startswith("kp") and len(rest) == 3:
        return prefix + ui("key.kp", n=rest[2])
    if rest.startswith("f") and rest[1:].isdigit():
        return prefix + rest.upper()
    name = KEY_NAMES.get(rest, rest)
    return prefix + (ui(name) if name.startswith("key.") else name)


__all__ = ["ControlsMixin", "Menu", "MenuItem", "TextPanel", "NoteEdit", "DiscPanel",
           "DISC_TABS",
           "type_ok", "whatis", "key_label"]
_unused = (DIR_DELTA,)
