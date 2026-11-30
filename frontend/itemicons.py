"""Name tables for item icons. Does not depend on pygame.

Only what the player can see in the name is used (`InvLine.name_record`): the kind names of weapons and armor (the
original always shows them), potion colours, ring stones, wand / staff materials (randomly matched each game, so
colouring by look reveals no effect). After the real name is known the icon still follows the look. Items on the map
that were never held use each type's generic icon (assets.GENERIC_ICONS).

Two tables (all names are 32x32 icons in frontend/assets/icons32/):
- CHAR_ICONS: screen character -> name. Items are item_..., traps trap; there are also names for terrain (floor,
  passage, door, wall_h / wall_v, stairs) and units (player, mon_A...mon_Z), which the 32-pixel drawing (world32 /
  scene32) uses to recognise a cell rather than as icons.
- KIND_ICONS: {category: {kind name / look name: icon name}}, built as "prefix + the name with spaces replaced by
  underscores": kw_ weapons, ka_ armor, kp_ potion colours, kr_ ring stones, ks_ woods, km_ metals. Names come from the
  original tables (core/tables.py), one icon each.
"""

from __future__ import annotations

from core import tables

CHAR_ICONS: dict = {
    "!": "item_potion", "#": "passage", "$": "item_magic", "%": "stairs", ")": "item_weapon", "*": "item_gold",
    "+": "door", ",": "item_amulet", "-": "wall_h", ".": "floor", "/": "item_stick", ":": "item_food",
    "=": "item_ring", "?": "item_scroll", "@": "player", "]": "item_armor", "^": "trap", "|": "wall_v",
}
CHAR_ICONS.update({c: "mon_" + c for c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ"})

_PREFIX = {"weapon": "kw_", "armor": "ka_", "color": "kp_", "stone": "kr_", "wood": "ks_", "metal": "km_"}
_NAMES = {
    "weapon": [w[0] for w in tables.WEAP_INFO if w[0]],
    "armor": [a[0] for a in tables.ARM_INFO],
    "color": list(tables.RAINBOW),
    "stone": [s[0] for s in tables.STONES],
    "wood": list(tables.WOOD),
    "metal": list(tables.METAL),
}
KIND_ICONS: dict = {cat: {n: _PREFIX[cat] + n.replace(" ", "_") for n in names} for cat, names in _NAMES.items()}

# category of the look word in name_record (Rec('w', c=...)) -> category of KIND_ICONS
_LOOK_CATS = ("color", "stone", "wood", "metal")


def _word(r):
    args = getattr(r, "args", None)
    if not isinstance(args, dict):
        return None, None
    return args.get("c"), args.get("s")


def kind_key(line) -> tuple[str, str] | None:
    """(KIND_ICONS category, name): weapons / armor by kind, potions / rings / wands by look; None otherwise."""
    rec = getattr(line, "name_record", None)
    a = getattr(rec, "args", None)
    if not isinstance(a, dict):
        return None
    t = line.type_char
    if t in (")", "]"):
        _c, s = _word(a.get("name"))
        return ("weapon" if t == ")" else "armor", s) if s else None
    if t in ("!", "=", "/"):
        c, s = _word(a.get("look"))
        if c in _LOOK_CATS and s:
            return c, s
    return None


def icon_name(line, kinds: dict | None = None, chars: dict | None = None) -> str | None:
    """This item's icon name: the specific kind's icon if there is one, otherwise the type character's generic icon."""
    kinds = KIND_ICONS if kinds is None else kinds
    chars = CHAR_ICONS if chars is None else chars
    k = kind_key(line)
    if k is not None:
        name = kinds.get(k[0], {}).get(k[1])
        if name:
            return name
    return chars.get(line.type_char)
