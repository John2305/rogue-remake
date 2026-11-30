"""State and keys of the codex panel. Does not depend on pygame (drawn by render.draw_codex).

A full-page panel; opening it during a game sends no keys and uses no turn. Five page tabs at the top (with "unlocked /
total"), "Unlock all" and close at the top right; on the left a list in groups (locked entries of a group merge into
one line "??? (N kinds)"), on the right the entry or a section's text.

Keys (the panel's own navigation keys, not in the key bindings, so no letters are written): Left / Right / Tab switch
pages, Up / Down choose an entry, PgUp / PgDn / wheel scroll the text, Enter edits the display name (only the four
kinds with random looks; Enter again saves, Esc cancels), Esc closes. "Unlock all" is clicked with the mouse (asked
once the first time) or switched on the General settings page.
"""

from __future__ import annotations

from . import codex as C
from .notes import fit_width


def rows(store, page: str) -> list:
    """The lines of the list on the left: ("group", name) group heading / ("entry", kind, name) / ("locked", group,
    count) / ("section", page, section). The monster page is ordered by depth of appearance; locked entries merge into
    one line at the end of their group."""
    out = []
    if page in C.OPEN_PAGES:
        for _g, es in C.page_entries(page):
            out.extend(("section", page, n) for _c, n in es)
        return out
    for grp, es in C.page_entries(page):
        if page == "item":
            out.append(("group", grp))
        shown = [(c, n) for c, n in es if store.visible(c, n)]
        out.extend(("entry", c, n) for c, n in shown)
        left = len(es) - len(shown)
        if left:
            out.append(("locked", grp, left))
    return out


def selectable(row) -> bool:
    return row[0] in ("entry", "locked", "section")


class CodexPanel:
    kind = "codex"

    def __init__(self, store, page: str | None = None, in_game: bool = False) -> None:
        self.store = store
        self.in_game = in_game
        self.page = page if page in C.PAGES else (store.last_page if store.last_page in C.PAGES else "play")
        self.sel = {p: 0 for p in C.PAGES}           # selected line of the list on each page
        self.list_scroll = {p: 0 for p in C.PAGES}
        self.scroll = 0                               # first line shown of the text on the right
        self.view_rows = 20                           # updated by the renderer to the real number of lines
        self.total_rows = 0
        self.list_view = 20
        self.follow = True                            # scroll the selected entry into view at the next draw (after keyboard / click);
                                                      # the wheel only moves list_scroll and leaves this, so the list scrolls freely
        self.editing = None                           # the display name being edited (a string); None = not editing
        self.confirm = False                          # asking "turn on unlock all?"
        self._fix_sel()

    # ------------------------------------------------------------ selection
    def rows(self) -> list:
        return rows(self.store, self.page)

    def current(self):
        rs = self.rows()
        i = self.sel[self.page]
        return rs[i] if 0 <= i < len(rs) else None

    def _fix_sel(self) -> None:
        rs = self.rows()
        i = max(0, min(self.sel[self.page], len(rs) - 1))
        if rs and not selectable(rs[i]):
            j = next((k for k in range(i, len(rs)) if selectable(rs[k])), None)
            if j is None:
                j = next((k for k in range(i, -1, -1) if selectable(rs[k])), 0)
            i = j
        self.sel[self.page] = i
        self._mark_seen()

    def _mark_seen(self) -> None:
        r = self.current()
        if r is not None and r[0] == "entry":
            self.store.seen(C.entry_key(r[1], r[2]))

    def select(self, i: int) -> None:
        self.sel[self.page] = i
        self.follow = True
        self.scroll = 0
        self.editing = None
        self._fix_sel()

    def move(self, d: int) -> None:
        rs = self.rows()
        if not rs:
            return
        i = self.sel[self.page]
        step = 1 if d > 0 else -1
        for _ in range(abs(d)):
            j = i + step
            while 0 <= j < len(rs) and not selectable(rs[j]):
                j += step
            if not (0 <= j < len(rs)):
                break
            i = j
        if i != self.sel[self.page]:
            self.select(i)

    def set_page(self, page: str) -> None:
        if page not in C.PAGES:
            return
        self.page = page
        self.scroll = 0
        self.follow = True
        self.editing = None
        self.confirm = False
        self.store.set_last_page(page)
        self._fix_sel()

    def turn_page(self, d: int) -> None:
        i = C.PAGES.index(self.page)
        self.set_page(C.PAGES[(i + d) % len(C.PAGES)])

    def scroll_body(self, d: int) -> None:
        top = max(0, self.total_rows - self.view_rows)
        self.scroll = max(0, min(top, self.scroll + d))

    # ------------------------------------------------------------ display names
    def can_name(self) -> bool:
        r = self.current()
        return r is not None and r[0] == "entry" and r[1] in C.RANDOM_CATS and self.store.visible(r[1], r[2])

    def begin_edit(self) -> None:
        if self.can_name():
            r = self.current()
            self.editing = self.store.name_of(r[1], r[2]) or ""

    def save_edit(self) -> None:
        r = self.current()
        if self.editing is not None and r is not None and r[0] == "entry":
            self.store.set_name(r[1], r[2], self.editing)
        self.editing = None

    # ------------------------------------------------------------ unlock all
    def toggle_unlock(self) -> None:
        if self.store.unlock_all:
            self.store.set_unlock_all(False)
            self._fix_sel()
        else:
            self.confirm = True

    def answer_confirm(self, yes: bool) -> None:
        self.confirm = False
        if yes:
            self.store.set_unlock_all(True)
        self._fix_sel()

    # ------------------------------------------------------------ keys (passed on by controls._ui_trigger; returns False = close)
    def key(self, t: str, nav) -> bool:
        if self.confirm:
            if t in ("enter", "y", "Y"):
                self.answer_confirm(True)
            elif t in ("esc", "n", "N"):
                self.answer_confirm(False)
            return True
        if self.editing is not None:
            if t == "esc":
                self.editing = None
            elif t == "enter":
                self.save_edit()
            elif t == "backspace":
                self.editing = self.editing[:-1]
            elif t == "delete":
                self.editing = ""
            else:
                add = " " if t == "space" else t[5:] if t.startswith("text:") else (
                    t if len(t) == 1 and t.isprintable() else "")
                self.editing = fit_width(self.editing + add, C.MAX_NAME)
            return True
        if t == "esc":
            return False
        if t == "tab" or nav == "right":
            self.turn_page(1)
        elif t == "shift+tab" or nav == "left":
            self.turn_page(-1)
        elif nav == "up":
            self.move(-1)
        elif nav == "down":
            self.move(1)
        elif nav == "pgup":
            self.scroll_body(-max(1, self.view_rows - 1))
        elif nav == "pgdn" or t == "space":
            self.scroll_body(max(1, self.view_rows - 1))
        elif nav == "home":
            self.scroll = 0
        elif nav == "end":
            self.scroll_body(10 ** 6)
        elif t == "enter":
            self.begin_edit()
        return True

    def click(self, action) -> bool:
        """A mouse click on the panel's ('codex', ...). Returns False = close."""
        what = action[1]
        if self.confirm and what not in ("yes", "no"):
            return True
        if what == "close":
            return False
        if what == "page":
            self.set_page(action[2])
        elif what == "row":
            self.select(action[2])
        elif what == "unlock":
            self.toggle_unlock()
        elif what == "yes":
            self.answer_confirm(True)
        elif what == "no":
            self.answer_confirm(False)
        elif what == "name":
            if self.editing is None:
                self.begin_edit()
        elif what == "save":
            self.save_edit()
        return True

    def wheel(self, dy: int, over_list: bool = False) -> None:
        n = len(self.rows())
        if over_list and (self.page not in C.OPEN_PAGES or n > self.list_view):
            # The wheel scrolls the whole list freely, independent of the selection (the selection may scroll out of view)
            self.list_scroll[self.page] = max(0, min(max(0, n - self.list_view),
                                                     self.list_scroll[self.page] - 3 * dy))
        else:
            self.scroll_body(-3 * dy)
