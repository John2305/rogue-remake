"""Drawing the codex panel. Called by render.Renderer.draw_codex().

A full page of 1280x720: a row of five page tabs at the top ("unlocked / total"), "Unlock all" and close at the top
right; a 320-wide list on the left; on the right the entry (a 64x64 image = the 32-pixel image at 2x, name, display
name, a few paragraphs, "This game", date of first unlock) or a section's text.
"""

from __future__ import annotations

import pygame

from core import Rec

from . import codex as C
from . import codex_text as T
from . import palette as P
from .i18n import render, text, ui
from .layout import H, W

LIST_W = 320
GREEN = 11


def draw(r, c, s, p) -> None:
    f, sf = r.font, r.sfont
    store = p.store
    c.fill(P.rgb(P.BG))
    rect = pygame.Rect(16, 16, W - 32, H - 32)
    r._box(c, rect, P.BG, P.ACCENT, 2)
    r._hit(s, rect, ("noop",))
    # ---- top row
    x = rect.x + 20
    y = rect.y + 12
    f.draw(c, ui("codex.title"), x, y, P.ACCENT)
    x += f.width(ui("codex.title")) + 28
    th = f.cell_h + 10
    for page in C.PAGES:
        lab = T.page_title(page)
        if page not in C.OPEN_PAGES:
            lab += " %d/%d" % (store.unlocked_count(page) if not store.unlock_all else C.page_total(page),
                               C.page_total(page))
        w = sf.width(lab) + 22
        tr = pygame.Rect(x, y - 4, w, th)
        on = page == p.page
        r._box(c, tr, P.PANEL if on else P.BG, P.ACCENT if on else P.PANEL_EDGE, 1)
        sf.draw(c, lab, tr.x + 11, r._vcenter(sf, tr.y, tr.h), P.TEXT if on else P.TEXT_DIM)
        r._hit(s, tr, ("codex", "page", page))
        x += w + 8
    close = ui("codex.close")
    cw = sf.width(close) + 22
    cr = pygame.Rect(rect.right - cw - 12, y - 4, cw, th)
    r._box(c, cr, P.PANEL, P.PANEL_EDGE, 1)
    sf.draw(c, close, cr.x + 11, r._vcenter(sf, cr.y, cr.h), P.TEXT)
    r._hit(s, cr, ("codex", "close"))
    ua = ui("codex.unlock_all", state=ui("codex.on" if store.unlock_all else "codex.off"))
    uw = sf.width(ua) + 22
    ur = pygame.Rect(cr.x - uw - 10, y - 4, uw, th)
    r._box(c, ur, P.PANEL if store.unlock_all else P.BG, P.ACCENT if store.unlock_all else P.PANEL_EDGE, 1)
    sf.draw(c, ua, ur.x + 11, r._vcenter(sf, ur.y, ur.h), P.TEXT if store.unlock_all else P.TEXT_DIM)
    r._hit(s, ur, ("codex", "unlock"))
    top = y + th + 10
    pygame.draw.line(c, P.rgb(P.PANEL_EDGE), (rect.x + 8, top - 4), (rect.right - 8, top - 4), 1)
    bottom = rect.bottom - sf.cell_h - 18
    # "Enter: display name" is only written on entries that can be renamed (potions, scrolls, rings, wands / staffs)
    sf.draw(c, ui("codex.footer_name" if p.can_name() else "codex.footer"), rect.x + 20, rect.bottom - sf.cell_h - 10, P.TEXT_DIM, max_w=rect.w - 40)
    # ---- list on the left
    lx = rect.x + 10
    _draw_list(r, c, s, p, pygame.Rect(lx, top, LIST_W, bottom - top))
    pygame.draw.line(c, P.rgb(P.PANEL_EDGE), (lx + LIST_W + 8, top), (lx + LIST_W + 8, bottom), 1)
    # ---- right side
    body = pygame.Rect(lx + LIST_W + 24, top + 4, rect.right - (lx + LIST_W + 24) - 20, bottom - top - 4)
    row = p.current()
    if row is None:
        pass
    elif row[0] == "section":
        _draw_section(r, c, s, p, body, row[1], row[2])
    elif row[0] == "entry":
        _draw_entry(r, c, s, p, body, row[1], row[2])
    elif row[0] == "locked":
        _draw_locked(r, c, s, p, body, row[1])
    if p.confirm:
        _draw_confirm(r, c, s)


def _draw_list(r, c, s, p, area) -> None:
    f, sf = r.font, r.sfont
    rows = p.rows()
    lh = 34
    p.list_view = max(1, area.h // lh)
    p.list_rect = tuple(area)
    sel = p.sel[p.page]
    sc = p.list_scroll[p.page]
    if getattr(p, "follow", True):          # scroll the entry into view only after the keyboard / a click changed it; a wheel position is not pulled back
        if sel < sc:
            sc = sel
        elif sel >= sc + p.list_view:
            sc = sel - p.list_view + 1
        p.follow = False
    sc = max(0, min(sc, max(0, len(rows) - p.list_view)))
    p.list_scroll[p.page] = sc
    store = p.store
    y = area.y
    for i in range(sc, min(len(rows), sc + p.list_view)):
        row = rows[i]
        rr = pygame.Rect(area.x, y, area.w, lh - 2)
        kind = row[0]
        if kind == "group":
            cat = row[1]
            es = dict(C.ITEM_GROUPS)[cat]
            a = sum(1 for n in es if store.visible(cat, n))
            sf.draw(c, ui("codex.group_count", name=T.group_title(cat), a=a, b=len(es)), rr.x + 6,
                    r._vcenter(sf, rr.y, rr.h), P.ACCENT, max_w=rr.w - 8)
        else:
            if i == sel:
                c.fill(P.rgb(P.PANEL), rr)
            r._hit(s, rr, ("codex", "row", i))
            ix = rr.x + 6
            if kind == "section":
                sf.draw(c, T.section(row[1], row[2])[0], ix + 4, r._vcenter(sf, rr.y, rr.h),
                        P.TEXT if i == sel else P.TEXT_DIM, max_w=rr.w - 12)
            elif kind == "entry":
                cat, name = row[1], row[2]
                img = _small_icon(r, cat, name)
                if img is not None:
                    c.blit(img, (ix, rr.y + (rr.h - img.get_height()) // 2))
                tx = ix + 38
                if C.entry_key(cat, name) in store.new:
                    nw = sf.width(ui("codex.new"))
                    sf.draw(c, ui("codex.new"), tx, r._vcenter(sf, rr.y, rr.h), GREEN)
                    tx += nw + 6
                lab = T.full_name(cat, name)
                if cat == "monster":
                    lab += " " + name
                sf.draw(c, lab, tx, r._vcenter(sf, rr.y, rr.h), P.TEXT if i == sel else P.TEXT_DIM,
                        max_w=rr.right - tx - 4)
            elif kind == "locked":
                img = _locked_icon(r, row[1])
                if img is not None:
                    c.blit(img, (ix, rr.y + (rr.h - img.get_height()) // 2))
                sf.draw(c, ui("codex.locked_row", n=row[2]), ix + 38, r._vcenter(sf, rr.y, rr.h),
                        P.TEXT_DIM, max_w=rr.w - 46)
        y += lh
    if len(rows) > p.list_view:
        # scroll bar
        bar = pygame.Rect(area.right - 4, area.y, 3, area.h)
        c.fill(P.rgb(P.PANEL), bar)
        k = area.h / float(len(rows))
        c.fill(P.rgb(P.PANEL_EDGE), (bar.x, area.y + int(sc * k), 3, max(6, int(p.list_view * k))))


# ---------------------------------------------------------------- images
def _scaled(img, box: int):
    if img is None:
        return None
    w, h = img.get_size()
    k = min(box / float(w), box / float(h))
    if k >= 2:
        k = int(k)
        return pygame.transform.scale(img, (w * k, h * k))
    return pygame.transform.smoothscale(img, (max(1, int(w * k)), max(1, int(h * k))))


TERRAIN_TILES = {"wall": ("N_0_1", "lit"), "door": ("Nd_0_1", "lit"), "secret_door": ("N_0_1", "lit"),
                 "floor_lit": ("floor_1_1", "lit"), "floor_dark": ("floor_1_1", "warm"),
                 "passage": ("corr_1_1", "lit"), "hidden_passage": ("corr_1_1", "lit"),
                 "maze": ("corr_1_2", "lit"), "stairs": ("stairs", "lit")}


def _picture(r, cat: str, name: str):
    """The 32-pixel image of an entry (native size); None when there is none."""
    if cat == "monster":
        return r.unit_frame("mon_" + name)
    if cat == "terrain" and name in TERRAIN_TILES:
        tile, state = TERRAIN_TILES[name]
        art = r.world().art
        img = art.env(tile, state)
        if img is None:
            return None
        out = img.copy()
        if name in ("secret_door", "hidden_passage"):
            mk = art.marks.get("found")
            if mk is not None:
                out.blit(mk, (out.get_width() - mk.get_width(), 0))
        return out
    return r.icon(C.icon_of(cat, name))


def _small_icon(r, cat, name):
    cache = r.__dict__.setdefault("_codex_small", {})
    if (cat, name) not in cache:
        img = _picture(r, cat, name)
        cache[(cat, name)] = _scaled(img, 28) if img is not None and max(img.get_size()) > 28 else img
    return cache[(cat, name)]


def _locked_icon(r, grp):
    name = C.GENERIC_ICON.get(grp) or {"weapon": "item_weapon", "armor": "item_armor", "food": "item_food",
                                       "misc": "item_gold"}.get(grp)
    img = r.icon(name, True) if name else None
    if img is not None and max(img.get_size()) > 28:
        img = _scaled(img, 28)
    return img


# ---------------------------------------------------------------- right side
def _wrap_rows(r, f, t, w, col, lead=0):
    return [(ln, col, lead if i else 0) for i, ln in enumerate(r.wrap(f, t, w - lead))]


def _draw_entry(r, c, s, p, body, cat, name) -> None:
    f, sf = r.font, r.sfont
    store = p.store
    pic = _picture(r, cat, name)
    box = pygame.Rect(body.x, body.y, 72, 72)
    r._box(c, box, P.PANEL, P.PANEL_EDGE, 1)
    big = _scaled(pic, 64) if pic is not None else None
    if big is not None:
        c.blit(big, (box.x + (72 - big.get_width()) // 2, box.y + (72 - big.get_height()) // 2))
    nx = box.right + 16
    title = T.full_name(cat, name) + ("  " + name if cat == "monster" else "")
    f.draw(c, title, nx, body.y + 4, P.ACCENT, max_w=body.right - nx)
    y = body.y + 4 + f.cell_h + 8
    sub = _stat_line(cat, name)
    if sub:
        sf.draw(c, sub, nx, y, P.TEXT, max_w=body.right - nx)
        y += sf.cell_h + 8
    if cat in C.RANDOM_CATS:
        y = _draw_name_field(r, c, s, p, nx, y, body.right - nx, cat, name)
    y = max(y, box.bottom + 12)
    # paragraphs (scrollable)
    e = T.entry(cat, name, s)
    labels = T.labels_for(cat)
    lab_w = max(sf.width(labels[k]) for k in labels) + 14
    rows = []
    for k in ("what", "use", "ex", "how"):
        if not e.get(k):
            continue
        lines = r.wrap(f, e[k], body.w - lab_w)
        for i, ln in enumerate(lines):
            rows.append((labels[k] if i == 0 else "", ln, P.TEXT))
        rows.append(None)
    extra = _this_game(s, cat, name) if p.in_game else []
    if extra:
        rows.append((ui("codex.this_game"), "", P.ACCENT))
        for t in extra:
            for i, ln in enumerate(r.wrap(f, t, body.w - lab_w)):
                rows.append(("", ln, P.TEXT))
        rows.append(None)
    d = store.unlocked.get(cat, {}).get(name)
    if d:
        how = store.how.get(C.entry_key(cat, name), "seen")
        rows.append(("", ui("codex.first", date=d, how=ui("codex.how." + how)), P.TEXT_DIM))
    lh = f.cell_h + 6
    p.view_rows = max(1, (body.bottom - y) // lh)
    p.total_rows = len(rows)
    p.scroll = max(0, min(p.scroll, max(0, len(rows) - p.view_rows)))
    for row in rows[p.scroll:p.scroll + p.view_rows]:
        if row is not None:
            lab, ln, col = row
            if lab:
                sf.draw(c, lab, body.x, y + (lh - sf.cell_h) // 2, GREEN if col != P.ACCENT else P.ACCENT)
            if ln:
                f.draw(c, ln, body.x + lab_w, y + (lh - f.cell_h) // 2, col, max_w=body.w - lab_w)
        y += lh


def _stat_line(cat, name) -> str:
    from . import rules
    if cat == "monster":
        return T.monster_line(name)
    if cat == "weapon":
        wield, hurl, _l = rules.WEAPONS[name]
        thrown = T._pack().ARROW_THROWN if name == "arrow" else rules.dice(hurl)
        return ui("codex.weapon_line", w=rules.dice(wield), t=thrown)
    if cat == "armor":
        return ui("codex.armor_line", a=rules.ARMOR_VALUE[name])
    return ""


def _draw_name_field(r, c, s, p, x, y, w, cat, name) -> int:
    f, sf = r.font, r.sfont
    lab = ui("codex.dispname")
    sf.draw(c, lab, x, y + 4, P.TEXT_DIM)
    fx = x + sf.width(lab) + 6
    fw = min(360, w - (fx - x) - 140)
    field = pygame.Rect(fx, y, fw, f.cell_h + 10)
    editing = p.editing is not None
    r._box(c, field, P.PANEL, P.ACCENT if editing else P.PANEL_EDGE, 1)
    if editing:
        tx = f.draw(c, p.editing, field.x + 8, field.y + 5, P.TEXT, max_w=fw - 24)
        tx = r.draw_preedit(c, s, f, min(tx, field.right - 16), field.y + 5)
        f.draw(c, "_", min(tx, field.right - 16), field.y + 5, P.ACCENT)
    else:
        cur = p.store.name_of(cat, name)
        if cur:
            f.draw(c, cur, field.x + 8, field.y + 5, P.TEXT, max_w=fw - 16)
        else:
            sf.draw(c, ui("codex.dispname.none"), field.x + 8, r._vcenter(sf, field.y, field.h), P.TEXT_DIM,
                    max_w=fw - 16)
    r._hit(s, field, ("codex", "name"))
    bt = ui("codex.dispname.save" if editing else "codex.dispname.edit")
    bw = sf.width(bt) + 22
    br = pygame.Rect(field.right + 10, y, bw, f.cell_h + 10)
    r._box(c, br, P.PANEL, P.ACCENT, 1)
    sf.draw(c, bt, br.x + 11, r._vcenter(sf, br.y, br.h), P.TEXT)
    r._hit(s, br, ("codex", "save" if editing else "name"))
    y = field.bottom + 6
    if editing:
        for ln in r.wrap(sf, ui("codex.edit.hint"), w):
            sf.draw(c, ln, x, y, P.TEXT_DIM)
            y += sf.cell_h + 2
    return y + 4


def _this_game(s, cat, name) -> list:
    """"This game": the looks confirmed as this type in the current game (named by the game / told by a message), and
    when it was last used. Only when opened during a game and something could be confirmed in it."""
    if cat not in C.RANDOM_CATS or getattr(s, "view", None) is None or getattr(s, "watch", None) is not None:
        return []
    t = C.CAT_TYPE[cat]
    out = []
    usage = getattr(s, "usage", None)
    pairs = []
    for d in (s.view.discoveries or {}).get(t, ()):
        if d.get("name") == name:
            pairs.append((d["appearance"], d.get("stick_kind"), "known"))
    if usage is not None:
        for k, v in usage.confirmed.items():
            if v == name and k[:1] == t and p_visible(s, cat, name):
                app = k[2:]
                if not any(a == app for a, _sk, _h in pairs):
                    pairs.append((app, None, "msg"))
    for app, sk, how in pairs:
        look = _look_text(t, app, sk)
        out.append(ui("codex.map." + how, look=look, name=T.full_name(cat, name)))
        if usage is not None:
            for kind, a in usage.last_use(t + ":" + app):
                out.append(ui(kind, **a))
    return out


def p_visible(s, cat, name) -> bool:
    return s.codex.visible(cat, name)


def _look_text(t: str, app: str, stick_kind=None) -> str:
    """The name of a look: "brown potion", "scroll titled 'ipnih bek'", "emerald ring", "iron wand"."""
    a = {"t": t, "n": 1, "drop": False}
    if t == "?":
        a["title"] = app
    else:
        cat = {"!": "color", "=": "stone"}.get(t) or ("wood" if stick_kind == "staff" else "metal")
        a["look"] = Rec("w", {"c": cat, "s": app})
        a["kind"] = {"!": "potion", "=": "ring"}.get(t) or (stick_kind or "wand")
    return render(Rec("item", a))


def _draw_locked(r, c, s, p, body, grp) -> None:
    f, sf = r.font, r.sfont
    img = _locked_icon(r, grp)
    box = pygame.Rect(body.x, body.y, 72, 72)
    r._box(c, box, P.PANEL, P.PANEL_EDGE, 1)
    if img is not None:
        big = _scaled(img, 64)
        c.blit(big, (box.x + (72 - big.get_width()) // 2, box.y + (72 - big.get_height()) // 2))
    else:
        f.draw(c, "?", box.x + 30, box.y + 26, P.TEXT_DIM)
    f.draw(c, ui("codex.locked.name"), box.right + 16, body.y + 4, P.TEXT_DIM)
    key = ("codex.locked.monster" if grp == "monster" else "codex.locked.terrain" if grp == "terrain"
           else "codex.locked.random" if grp in C.RANDOM_CATS else "codex.locked.item")
    y = box.bottom + 16
    for ln in r.wrap(f, ui(key), body.w):
        f.draw(c, ln, body.x, y, P.TEXT)
        y += f.cell_h + 6
    p.total_rows = p.view_rows = 1


def _draw_section(r, c, s, p, body, page, sid) -> None:
    f = r.font
    title = T.section(page, sid)[0]
    f.draw(c, title, body.x, body.y, P.ACCENT, max_w=body.w)
    top = body.y + f.cell_h + 12
    rows = section_rows(r, s, page, sid, body.w)
    lh = f.cell_h + 6
    p.total_rows = len(rows)
    p.view_rows = max(1, (body.bottom - top) // lh)
    p.scroll = max(0, min(p.scroll, max(0, len(rows) - p.view_rows)))
    y = top
    for row in rows[p.scroll:p.scroll + p.view_rows]:
        kind = row[0]
        if kind == "text":
            _k, x, t, col, font = row
            font.draw(c, t, body.x + x, y + (lh - font.cell_h) // 2, col, max_w=body.w - x)
        elif kind == "cells":
            _k, cells, xs, col, font = row
            for t, x in zip(cells, xs):
                font.draw(c, t, body.x + x, y + (lh - font.cell_h) // 2, col)
        y += lh
    if len(rows) > p.view_rows:
        bar = pygame.Rect(body.right + 6, top, 3, body.bottom - top)
        c.fill(P.rgb(P.PANEL), bar)
        k = bar.h / float(len(rows))
        c.fill(P.rgb(P.PANEL_EDGE), (bar.x, top + int(p.scroll * k), 3, max(6, int(p.view_rows * k))))


def section_rows(r, s, page, sid, bw: int) -> list:
    """Lay out a section's content blocks line by line (wrapping, table column widths). Cached until the language /
    section / key preset changes."""
    from .i18n import current_language
    b = getattr(s, "bindings", None)
    key = (current_language(), page, sid, bw, getattr(b, "preset", None), id(b),
           repr(getattr(b, "data", None)) if b is not None else None)
    cache = r.__dict__.setdefault("_codex_rows", {})
    if key in cache:
        return cache[key]
    f, sf = r.font, r.sfont
    rows = []
    tip = T._pack().TIP + T._pack().TIP_SEP
    for b in T.blocks(s, page, sid):
        kind = b[0]
        if kind == "gap":
            rows.append(("gap",))
        elif kind == "h":
            if rows and rows[-1][0] != "gap":
                rows.append(("gap",))
            rows.append(("text", 0, b[1], P.ACCENT, f))
        elif kind == "p":
            for ln in r.wrap(f, b[1], bw):
                rows.append(("text", 0, ln, P.TEXT, f))
        elif kind in ("li", "tip", "gli"):
            lead = "" if kind == "tip" else "- "
            t = tip + b[1] if kind == "tip" else b[1]
            col = P.TEXT if kind == "li" else GREEN
            ind = f.width(lead)
            for i, ln in enumerate(r.wrap(f, t, bw - ind)):
                rows.append(("text", 0 if i == 0 else ind, (lead + ln) if i == 0 else ln, col, f))
        elif kind == "table":
            table = b[1]
            ncol = max(len(rw) for rw in table)
            font = f
            widths = []
            for trial in (f, sf):
                widths = [max(trial.width(rw[i]) if i < len(rw) else 0 for rw in table) + 18 for i in range(ncol)]
                font = trial
                if sum(widths) <= bw:
                    break
            xs, x = [], 0
            for wd in widths:
                xs.append(x)
                x += wd
            for j, rw in enumerate(table):
                rows.append(("cells", list(rw), xs, P.ACCENT if j == 0 else P.TEXT, font))
        elif kind == "keys":
            left, mid, right = b[1]
            rows.append(("cells", [left, mid, right], [0, int(bw * 0.48), int(bw * 0.80)], P.TEXT, sf))
    if len(cache) > 64:
        cache.clear()
    cache[key] = rows
    return rows


def _draw_confirm(r, c, s) -> None:
    f, sf = r.font, r.sfont
    w = 640
    lines = r.wrap(f, ui("codex.confirm"), w - 40)
    h = len(lines) * (f.cell_h + 6) + f.cell_h + 70
    rect = pygame.Rect((W - w) // 2, (H - h) // 2, w, h)
    r._box(c, rect, P.BG, P.ACCENT, 2)
    r._hit(s, rect, ("noop",))
    y = rect.y + 18
    for ln in lines:
        f.draw(c, ln, rect.x + 20, y, P.TEXT)
        y += f.cell_h + 6
    x = rect.right - 20
    for key, act in (("codex.confirm.no", "no"), ("codex.confirm.yes", "yes")):
        t = ui(key)
        bw = f.width(t) + 30
        x -= bw
        br = pygame.Rect(x, rect.bottom - f.cell_h - 24, bw, f.cell_h + 12)
        r._box(c, br, P.PANEL, P.ACCENT if act == "yes" else P.PANEL_EDGE, 1)
        f.draw(c, t, br.x + 15, br.y + 6, P.TEXT)
        r._hit(s, br, ("codex", act))
        x -= 12
