"""Screen layout (canvas pixels) and the table of on-screen buttons. Does not depend on pygame: Session uses it to
find out where the mouse is, render.py to draw.

The canvas is 1280x720 (16:9) and the map keeps its full cell size; below the map are the status line, the pack
cells, the equipment bar and the button area. The scale is the largest integer factor that fits: 4K 3x (filling the
screen exactly), 1440p 2x, 1080p 1x (app.py choose_scale).

- The message area uses the status line's font size (line height 24): 5 lines = 124 pixels; a small "message log"
  button sits at its top left and the message text starts to its right.
- Buttons (search, stairs up / down, rest, discoveries, help, menu) sit at the bottom right, sized by how often they
  are used (see the notes above BUTTONS); the equipment bar (4 lines) is at the bottom left; the pack is in the
  middle, in blocks by type (food / weapons / armor / potions / scrolls / rings / wands and staffs / other), each with
  a small heading and cells in columns. The left and right parts have the same width, so the pack is centred and the
  layout symmetric.
- Keyboard-only mode (General settings page): no button area; equipment bar + pack are centred as one group.
- The positions of the pack blocks depend on the pack's contents (display only; letters and contents follow the
  original), so the pack cell positions are computed by bottom(pack lines, keyboard-only mode) (cached by
  Session.bottom()).

There is no hint bar under the status line; what it would show appears in popups next to the pointer.

y:   0 message area 124 (5 lines) | 124 map 352 | 476 status line 28 | 504 equipment bar / pack / buttons 216
"""

from __future__ import annotations

W, H = 1280, 720
MSG_Y, MSG_H = 0, 124
MSG_ROWS, MSG_LH = 5, 24               # message area: 5 lines in the status line's font size, line spacing 24
MSG_X = 56                             # where message text starts (the "message log" button is to the left)
LOG_BTN = (6, 8, 42, 42)               # the "message log" button at the top left of the message area
MAP_Y = 124
MAP_ROWS, MAP_COLS = 22, 80            # screen rows 1..22
STATUS_Y, STATUS_H = 476, 28
HUNGER_RECT = (1280 - 236, STATUS_Y + 3, 228, 22)   # the hunger counter at the end of the status line
BOTTOM_Y = 504                         # top of the bottom area
TEXT_PAD = 8

# The three bottom parts: equipment bar on the left, pack in the middle, buttons on the right (same width, symmetric)
BOT_Y, BOT_H = 508, 208                # content area (4 pixels margin above and below)
SIDE_W = 284
SIDE_GAP = 12
INV_W = W - 2 * (8 + SIDE_W + SIDE_GAP)          # 672
EQUIP_SLOTS = ("weapon", "armor", "left", "right")
EQUIP_ROW, EQUIP_GAP = 49, 4
# Button area, sized by how often each button is used: the left column holds the big "search" button (in the original
# resting and searching both take a turn and regenerate / use food the same, and searching also checks the 8 cells
# around); the middle column holds the combined "up / down" stairs button (full height, upper / lower half); the
# right column holds four smaller buttons ("rest", "discoveries", "help", "menu")
BTN_GAP = 4
BTN_BIG_W, BTN_STAIRS_W = 104, 76
BTN_SMALL_W = SIDE_W - BTN_BIG_W - BTN_STAIRS_W - 2 * BTN_GAP      # 96
BTN_SMALL_N = 4
BTN_COLS, BTN_ROWS = 3, 3              # nominal columns / rows (column 0 big button, column 1 stairs, column 2 small buttons)

# Pack blocks: (type character, UI text key); type character None = other (the amulet, etc.)
INV_GROUPS = ((":", "food"), (")", "weapon"), ("]", "armor"), ("!", "potion"), ("?", "scroll"),
              ("=", "ring"), ("/", "stick"), (None, "other"))
INV_HEAD = 16                          # the small heading above each block
INV_GROUP_GAP = 10
# Cell sizes tried in turn: (side, gap, rows, letter / count in double-size font)
INV_SIZES = ((58, 4, 3, True), (52, 4, 3, True), (44, 4, 4, False))


def side_x(kb_only: bool) -> tuple:
    """(equipment bar x, pack area x, button area x or None)."""
    if kb_only:
        x0 = (W - (SIDE_W + SIDE_GAP + INV_W)) // 2
        return x0, x0 + SIDE_W + SIDE_GAP, None
    return 8, 8 + SIDE_W + SIDE_GAP, W - 8 - SIDE_W


def in_msg_area(x: int, y: int) -> bool:
    """Whether canvas coordinates are inside the message area at the top (a left click there opens the message log)."""
    return MSG_Y <= y < MSG_Y + MSG_H and 0 <= x < W


MAP_H = 352                            # height of the map area (the camera shows 11 rows at 32 per cell)
MAP_RECT = (0, MAP_Y, W, MAP_H)
# The minimap at the top right (one cell = 3x3 canvas pixels, 240x66, a 2-pixel border) and the "Back to you" button
MINI_CELL = 3
MINI_RECT = (W - 8 - (MAP_COLS * MINI_CELL + 4), MAP_Y + 6, MAP_COLS * MINI_CELL + 4, MAP_ROWS * MINI_CELL + 4)


def mini_inner() -> tuple:
    x, y, w, h = MINI_RECT
    return (x + 2, y + 2, w - 4, h - 4)


def equip_rect(i: int, kb_only: bool = False) -> tuple:
    x = side_x(kb_only)[0]
    return (x, BOT_Y + i * (EQUIP_ROW + EQUIP_GAP), SIDE_W, EQUIP_ROW)


def _btn_area() -> tuple:
    x = side_x(False)[2]
    return x, BOT_Y, SIDE_W, BOT_H


def button_rect(c: int, r: int) -> tuple:
    """The rectangle of the button nominally at column c, row r (buttons differ in size): column 0 is the big "search"
    button (the whole column), column 1 the upper and lower halves of the combined stairs button, column 2 the four
    small buttons (rest, discoveries, help, menu)."""
    x, y, w, h = _btn_area()
    if c == 0:
        return (x, y, BTN_BIG_W, h)
    if c == 1:
        sx, sy, sw, sh = stairs_rect()
        top = sh // 2
        return (sx, sy, sw, top) if r == 0 else (sx, sy + top, sw, sh - top)
    sh = (h - (BTN_SMALL_N - 1) * BTN_GAP) // BTN_SMALL_N
    sx = x + BTN_BIG_W + BTN_STAIRS_W + 2 * BTN_GAP
    return (sx, y + r * (sh + BTN_GAP), BTN_SMALL_W, sh)


def stairs_rect() -> tuple:
    """The whole combined "up / down" stairs button (middle column, full height of the button area; upper half up,
    lower half down)."""
    x, y, _w, h = _btn_area()
    return (x + BTN_BIG_W + BTN_GAP, y, BTN_STAIRS_W, h)


def btn_rect(b) -> tuple:
    """The clickable area of a button (or of half of the combined button)."""
    return button_rect(b.col, b.row)


def inside(rect, x: int, y: int) -> bool:
    rx, ry, rw, rh = rect
    return rx <= x < rx + rw and ry <= y < ry + rh


def group_of(type_char: str) -> int:
    for i, (c, _k) in enumerate(INV_GROUPS):
        if c == type_char:
            return i
    return len(INV_GROUPS) - 1


class Bottom:
    """One layout result for the bottom area. cells: letter -> cell rectangle; groups: [(UI text key, heading
    rectangle)]; equip: the 4 equipment-bar rectangles; buttons: button id -> rectangle (empty in keyboard-only mode)."""

    def __init__(self, inventory, kb_only: bool) -> None:
        ex, ix, bx = side_x(kb_only)
        self.kb_only = kb_only
        self.inv_area = (ix, BOT_Y, INV_W, BOT_H)
        self.equip = [equip_rect(i, kb_only) for i in range(len(EQUIP_SLOTS))]
        self.buttons = {} if bx is None else {b.id: btn_rect(b) for b in BUTTONS}
        groups = [[] for _ in INV_GROUPS]
        for l in sorted(inventory, key=lambda l: l.letter):
            groups[group_of(l.type_char)].append(l.letter)
        used = [(INV_GROUPS[i][1], letters) for i, letters in enumerate(groups) if letters]
        self.cells: dict = {}
        self.groups: list = []
        self.cell, self.big = INV_SIZES[0][0], INV_SIZES[0][3]
        for size, gap, rows, big in INV_SIZES:
            cols = [(len(ls) + rows - 1) // rows for _k, ls in used]
            width = sum(c * (size + gap) - gap for c in cols) + INV_GROUP_GAP * max(0, len(used) - 1)
            if width <= INV_W or (size, gap, rows, big) == INV_SIZES[-1]:
                break
        self.cell, self.big = size, big
        x = ix + max(0, (INV_W - width) // 2)
        for (key, letters), nc in zip(used, cols):
            gw = nc * (size + gap) - gap
            self.groups.append((key, (x, BOT_Y, gw, INV_HEAD)))
            for k, letter in enumerate(letters):
                c, r = k // rows, k % rows
                self.cells[letter] = (x + c * (size + gap), BOT_Y + INV_HEAD + r * (size + gap),
                                      size, size)
            x += gw + INV_GROUP_GAP

    def inv_at(self, x: int, y: int):
        for letter, rect in self.cells.items():
            if inside(rect, x, y):
                return letter
        return None

    def equip_at(self, x: int, y: int):
        for i, slot in enumerate(EQUIP_SLOTS):
            if inside(self.equip[i], x, y):
                return slot
        return None

    def button_at(self, x: int, y: int):
        for bid, rect in self.buttons.items():
            if inside(rect, x, y):
                return BUTTON_BY_ID[bid]
        return None


class Button:
    """An on-screen button. left / right are actions: ('func', function name) = send that function's original keys (the
    same table as the key bindings); ('steps', ((expected waiting.kind or None, keys), ...)) = a series of original
    keys; ('ui', name) = a frontend function of its own (no keys sent); None = nothing."""

    def __init__(self, id, row, col, icon, left, right=None, key_of=None, half=None):
        self.id, self.row, self.col, self.icon = id, row, col, icon
        self.size = ("big", "stairs", "small")[col]   # sized by how often it is used
        self.left, self.right = left, right
        self.key_of = key_of            # which function's current key is shown on the button (default: the left action's function)
        self.half = half                # half of the combined button: 0 = upper half, 1 = lower half, None = an ordinary button

    @property
    def label_key(self) -> str:
        return "btn." + self.id


def _b(*a, **k):
    return Button(*a, **k)


# There are no "choose an item" buttons and no "fight" button: their keyboard shortcuts remain, item actions live in
# the pack's right-click menu, and f / F only in the right-click monster menu. "Up" and "Down" are one button (upper
# half up <, lower half down >; both halves are always clickable and core judges them as the original does).
# "Identify trap", "What is this" and "Repeat" have no buttons (Modern keys give them no default keys, they stay in the
# key list; Original keys keep ^ / a; identifying a trap also works by right-clicking a trap next to you = ^ +
# direction).
# "Search" takes the biggest cell; its right-click menu "search until ..." covers 10 / 20 / 50 turns, until something
# is found, until hit points are full and until the hunger state changes (all sending original s repeatedly); the
# "rest" button's right-click menu only has the plain "rest".
BUTTONS = (
    _b("search", 0, 0, "btn_search", ("func", "search"), ("ui", "search_menu")),   # right click: search until ...
    _b("up", 0, 1, "btn_up", ("func", "up_stairs"), half=0),
    _b("down", 1, 1, "btn_down", ("func", "down_stairs"), half=1),
    _b("rest", 0, 2, "btn_rest", ("func", "rest"), ("ui", "rest_menu")),        # right click: only "rest"
    _b("discoveries", 1, 2, "item_magic", ("ui", "disc"), None, key_of="discoveries"),
    # "Help" opens the codex (the key table is on the codex's "How to play" page)
    _b("help", 2, 2, "item_scroll", ("ui", "keyref"), None, key_of="keyref"),
    _b("menu", 3, 2, None, ("ui", "menu"), None, key_of="menu"),
)
BUTTON_BY_ID = {b.id: b for b in BUTTONS}
