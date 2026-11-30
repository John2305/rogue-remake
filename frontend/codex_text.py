"""Expanding codex text and building content blocks for layout. Does not depend on pygame.

The text is in frontend/i18n/codex_zh.py and codex_en.py (their module notes describe the format). Here:
- `expand()`: expands placeholders: keys follow the current key preset (no key letters are hard-coded in the text),
  proper names come from the glossary;
- `blocks()`: a section's text -> content blocks; [[weapons]] and the like become tables generated from fixed rules;
- `entry()`: the paragraphs of a monster / item / terrain entry; `entry_name()`: the entry's name (as in the glossary).
"""

from __future__ import annotations

import re

from core import Rec

from . import codex as C
from . import rules

_PH = re.compile(r"\{(k|m|p|s|r|st|w|a|t):([^{}]+)\}|\{(fruit)\}")


def _pack(code: str | None = None):
    from .i18n import current_language
    code = code or current_language()
    if code == "zh":
        from .i18n import codex_zh as mod
    else:
        from .i18n import codex_en as mod
    return mod


def _word(cat: str, s: str) -> str:
    from .i18n import render
    return render(Rec("w", {"c": cat, "s": s}))


def full_name(cat: str, name: str, code: str | None = None) -> str:
    """An entry's name: potions / scrolls / rings / wands get their full name ("potion of healing"); everything else
    is the glossary word."""
    from .i18n import current_language
    code = code or current_language()
    if cat in ("potion", "scroll", "ring", "stick"):
        # {word}: the glossary word in the current language; {name}: the English kind name
        fmt = _pack(code).FULL_NAME[cat]
        return fmt.format(word=_word(cat, name) if "{word}" in fmt else "", name=name)
    if cat == "monster":
        return _word("monster", rules.MONSTERS[name][0])
    if cat in ("weapon", "armor"):
        return _word(cat, name)
    if cat == "food":
        if name == "fruit":
            return _pack(code).FRUIT_NAME
        return _pack(code).FOOD_NAME
    if cat == "misc":
        return _word("ident", "the Amulet of Yendor") if name == "amulet" else _word("type", "gold")
    if cat == "terrain":
        if name in C.TRAP_KINDS:
            return trap_name(name)
        return _pack(code).TERRAIN_NAME[name]
    if cat in ("play", "rules"):
        return section(cat, name)[0]
    return name


def trap_name(icon: str) -> str:
    from .traps import NAME_OF
    from .i18n import current_language
    raw = NAME_OF.get(icon, icon)
    if current_language() == "zh":
        return _word("trap", raw)
    return raw.split(" ", 1)[1] if raw.startswith(("a ", "an ")) else raw


def fruit_name(session=None) -> str:
    st = getattr(getattr(session, "view", None), "settings", None) or {}
    return _word("fruit", st.get("fruit") or "slime-mold")


def key_of(session, fid: str) -> str:
    """Display name of the first key currently bound to function fid; '' when unbound."""
    b = getattr(session, "bindings", None)
    if b is None:
        return ""
    try:
        if hasattr(b, "available") and not b.available(fid):
            return ""
        t = b.first_trigger(fid)
    except KeyError:
        return ""
    if not t:
        return ""
    return session.key_name(t) if hasattr(session, "key_name") else t


def expand(s: str, session=None) -> str:
    def rep(m):
        kind, arg, fruit = m.group(1), m.group(2), m.group(3)
        if fruit:
            return fruit_name(session)
        if kind == "k":
            return "/".join(key_of(session, f) or "—" for f in arg.split(","))
        if kind == "m":
            return full_name("monster", arg)
        if kind == "t":
            return trap_name(arg)
        cat = {"p": "potion", "s": "scroll", "r": "ring", "st": "stick", "w": "weapon", "a": "armor"}[kind]
        return full_name(cat, arg)
    return _PH.sub(rep, s)


def placeholders(s: str) -> list:
    """Every placeholder in a text [(kind, argument)] (for tests)."""
    return [(m.group(1) or m.group(3), m.group(2)) for m in _PH.finditer(s)]


# ---------------------------------------------------------------- sections, entries
def page_title(page: str) -> str:
    return _pack().PAGE[page]


def section(page: str, sid: str, code: str | None = None) -> tuple:
    """(title, raw text); page is play / rules."""
    p = _pack(code)
    return (p.PLAY if page == "play" else p.RULES)[sid]


def entry(cat: str, name: str, session=None, code: str | None = None) -> dict:
    """An entry's text (expanded): {"what", "use", "ex", "how" (only the four kinds with random looks)}."""
    p = _pack(code)
    if cat == "monster":
        t = p.MON[name]
    elif cat == "terrain":
        t = p.TERRAIN[name]
    else:
        t = p.ITEM[cat][name]
    keys = ("what", "use", "ex", "how")
    return {k: expand(v, session) for k, v in zip(keys, t)}


def labels_for(cat: str) -> dict:
    p = _pack()
    return p.LABELS_MON if cat == "monster" else p.LABELS_TERRAIN if cat == "terrain" else p.LABELS


def group_title(cat: str) -> str:
    return _pack().GROUP[cat][0]


def group_note(cat: str, session=None) -> str:
    return expand(_pack().GROUP[cat][1], session)


def note(which: str, session=None) -> str:
    p = _pack()
    return expand({"monster": p.MON_NOTE, "item": p.ITEM_NOTE}.get(which, ""), session)


# ---------------------------------------------------------------- content blocks for layout
def blocks(session, page: str, sid: str) -> list:
    """A section's content blocks: [('h', text) subheading / ('p', text) paragraph / ('li', text) list item / ('tip',
    text) tip / ('gli', text) green list item / ('table', [[cell...]...]) table / ('keys', (left, middle, right)) a row
    of the key table / ('gap',)]."""
    raw = expand(section(page, sid)[1], session)
    return parse(raw, session)


def parse(raw: str, session=None) -> list:
    out = []
    table = None
    for line in raw.split("\n"):
        t = line.strip()
        if t in TABLES:
            table = None
            out.extend(TABLES[t](session))
            continue
        if t.startswith("|") and t.endswith("|"):
            cells = [c.strip() for c in t.strip("|").split("|")]
            if table is None:
                table = []
                out.append(("table", table))
            table.append(cells)
            continue
        table = None
        if not t:
            out.append(("gap",))
        elif t.startswith("## "):
            out.append(("h", t[3:]))
        elif t.startswith("- "):
            out.append(("li", t[2:]))
        elif t.startswith("* "):
            out.append(("tip", t[2:]))
        elif t.startswith("+ "):
            out.append(("gli", t[2:]))
        else:
            out.append(("p", t))
    return out


def _weapons(session=None) -> list:
    p = _pack()
    rows = [p.TABLE_HEAD["weapons"].split("|")]
    for k in rules.WEAPON_ORDER:
        wield, hurl, _launcher = rules.WEAPONS[k]
        thrown = p.ARROW_THROWN if k == "arrow" else rules.dice(hurl)
        rows.append([full_name("weapon", k), rules.dice(wield), thrown])
    return [("table", rows)]


def _armors(session=None) -> list:
    p = _pack()
    rows = [p.TABLE_HEAD["armors"].split("|")]
    for k in C.ARMORS:
        rows.append([full_name("armor", k), str(rules.ARMOR_VALUE[k])])
    return [("table", rows)]


def _levels(session=None) -> list:
    p = _pack()
    head = p.TABLE_HEAD["levels"].split("|")
    out = []
    for lo, hi in ((0, 10), (10, 20)):
        rows = [[head[0]] + [str(i + 2) for i in range(lo, hi)],
                [head[1]] + [str(rules.E_LEVELS[i]) for i in range(lo, hi)]]
        out.append(("table", rows))
    out.append(("p", p.LEVELS_NOTE))
    return out


def monster_line(ch: str) -> str:
    """The line of stats under a monster entry's image (values for levels 1-26; fixed rules, rules.py)."""
    p = _pack()
    st = rules.monster_stats(ch, 1)
    lo, hi = rules.appear_levels(ch)
    lv = (p.LEVELS_DEEP if hi is None else p.LEVELS_RANGE).format(a=lo, b=hi if hi is not None else "")
    return p.MON_LINE.format(lvl=st["lvl"], arm=st["arm"], dmg=monster_dmg(ch), exp=rules.MONSTER_EXP[ch], lv=lv)


def monster_dmg(ch: str) -> str:
    from .i18n import ui
    st = rules.monster_stats(ch, 1)
    if ch == "F":
        return ui("mon.dmg.flytrap")
    if all(part == "0x0" for part in st["dmg"].split("/")):
        return ui("mon.dmg.none")
    return rules.dice(st["dmg"])


def _keys(session) -> list:
    """Keys: generated from the current bindings (the key reference)."""
    from .bindings import FUNCTIONS, GROUPS
    from .i18n import ui
    out = [("p", _pack().KEYS_EDIT)]
    if session is None or getattr(session, "bindings", None) is None:
        return out
    for grp in GROUPS:
        out.append(("h", ui("grp." + grp)))
        for f in FUNCTIONS:
            if f.group != grp or not session.bindings.available(f.id):
                continue
            keys = ", ".join(session.key_name(t) for t in session.bindings.triggers(f.id)) or "-"
            out.append(("keys", (ui("fn." + f.id), keys, session.orig_key_name(f.id))))
    out.append(("h", ui("keyref.other")))
    out.append(("keys", (ui("keyref.run"), session.mod_name(session.bindings.modifier("run")), "HJKL...")))
    out.append(("keys", (ui("keyref.careful"), session.mod_name(session.bindings.modifier("careful")),
                         "^H^J...")))
    quit_k = "keyref.quit" if session.bindings.preset == "original" else "keyref.quit.modern"
    for k in ("keyref.count", "keyref.esc", "keyref.more", "keyref.fullscreen", "keyref.mouse1",
              "keyref.mouse2", "keyref.drag", "keyref.hold", quit_k):
        out.append(("li", ui(k)))
    return out


TABLES = {"[[weapons]]": _weapons, "[[armors]]": _armors, "[[levels]]": _levels, "[[keys]]": _keys}


# ---------------------------------------------------------------- everything as plain text
def plain_text(session=None, code: str = "zh") -> str:
    """Every entry as plain text (what "Unlock all" shows); used by tests to check the expanded text."""
    from .i18n import current_language, set_language
    old = current_language()
    set_language(code)
    try:
        return _plain(session)
    finally:
        set_language(old)


def _plain(session) -> str:
    out = []

    def para(blks):
        for b in blks:
            k = b[0]
            if k == "gap":
                out.append("")
            elif k == "h":
                out.append("[%s]" % b[1])
            elif k == "p":
                out.append(b[1])
            elif k == "li":
                out.append("  - " + b[1])
            elif k == "tip":
                out.append("  * " + b[1])
            elif k == "gli":
                out.append("  + " + b[1])
            elif k == "table":
                for row in b[1]:
                    out.append("  | " + " | ".join(row) + " |")
            elif k == "keys":
                out.append("  %s: %s (%s)" % b[1])
    for page in C.PAGES:
        out.append("=" * 60)
        out.append("%s" % page_title(page))
        out.append("=" * 60)
        if page in ("play", "rules"):
            for sid in (C.PLAY_SECTIONS if page == "play" else C.RULE_SECTIONS):
                out.append("")
                out.append("■ " + section(page, sid)[0])
                para(blocks(session, page, sid))
            out.append("")
            continue
        if page == "monster":
            out.append(note("monster", session))
        if page == "item":
            out.append(note("item", session))
        for grp, es in C.page_entries(page):
            if page == "item":
                out.append("")
                out.append("-- %s --" % group_title(grp))
                gn = group_note(grp, session)
                if gn:
                    out.append(gn)
            for cat, name in es:
                out.append("")
                head = "■ " + full_name(cat, name)
                if cat == "monster":
                    head += " %s  %s" % (name, monster_line(name))
                out.append(head)
                e = entry(cat, name, session)
                lab = labels_for(cat)
                for k in ("what", "use", "ex", "how"):
                    if e.get(k):
                        out.append("  %s: %s" % (lab[k], e[k]))
        out.append("")
    return "\n".join(out)
