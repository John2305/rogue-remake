"""The codex. Does not depend on pygame.

The codex is an encyclopedia kept across games, with five pages: How to play, Monsters, Items, Terrain, Rules. "How
to play" and "Rules" can be read in full from the start; monsters, items and terrain unlock once seen / recognised in
the player's own games (`observe()`).

This module has:
- the entry tables: groups and entries of each page (keys are always the original English names, matching core's
  tables and the first column of the glossary);
- the unique-message table `UNIQUE` (taken from the source, message by message): messages that belong to exactly one
  kind of thing which the game does not recognise by itself; the frontend matches them by **message id** (independent
  of the interface language and of the colours or fruit names in the message). The shared `pot.nothing`, `scr.loss`
  and `zap.nothing` are not in it;
- `CodexStore`: `codex.json` (across games: unlock records, display names, "new" marks, the page last viewed, the
  "unlock all" switch);
- `observe()`: unlocking by the rules below. Uses only the screen, pack and `discoveries` of `view()`, this step's
  message ids, the status tags (hallucination) and the frontend's own trap records; never reads the truth, sends no
  keys, is not part of the recording. Not called while watching or while rebuilding state from a save.

Rules: things confirmed only by a unique message do not unlock (they unlock when the game shows the real name);
display names exist only for potions, scrolls, rings and wands / staffs; the monster page is ordered by depth of
appearance (the original lvl_mons); watching a game neither uses display names nor unlocks anything.
"""

from __future__ import annotations

import datetime
import json
import os

from . import rules

PAGES = ("play", "monster", "item", "terrain", "rules")
OPEN_PAGES = ("play", "rules")                  # the two pages readable in full from the start

PLAY_SECTIONS = ("search", "searching", "walk", "goal", "tips", "turns", "screen", "mouse", "save", "keys")
RULE_SECTIONS = ("tohit", "damage", "strength", "armor", "hp", "exp", "hunger", "identify", "curse", "status",
                 "monsters", "ending")

MONSTER_ORDER = tuple(rules.LVL_MONS)           # by depth of appearance (kestrel, emu, ... dragon)

POTIONS = ("healing", "extra healing", "gain strength", "restore strength", "haste self", "see invisible",
           "monster detection", "magic detection", "raise level", "levitation", "confusion", "blindness",
           "hallucination", "poison")
SCROLLS = ("identify potion", "identify scroll", "identify weapon", "identify armor",
           "identify ring, wand or staff", "enchant weapon", "enchant armor", "protect armor", "remove curse",
           "magic mapping", "teleportation", "hold monster", "monster confusion", "scare monster",
           "food detection", "sleep", "create monster", "aggravate monsters")
RINGS = ("protection", "add strength", "sustain strength", "searching", "see invisible", "dexterity",
         "increase damage", "regeneration", "slow digestion", "stealth", "maintain armor", "adornment",
         "aggravate monster", "teleportation")
STICKS = ("light", "lightning", "fire", "cold", "magic missile", "polymorph", "slow monster", "haste monster",
          "teleport away", "teleport to", "invisibility", "cancellation", "drain life", "nothing")
ARMORS = ("leather armor", "ring mail", "studded leather armor", "scale mail", "chain mail", "splint mail",
          "banded mail", "plate mail")
ITEM_GROUPS = (
    ("potion", POTIONS),
    ("scroll", SCROLLS),
    ("ring", RINGS),
    ("stick", STICKS),
    ("weapon", rules.WEAPON_ORDER),
    ("armor", ARMORS),
    ("food", ("food", "fruit")),
    ("misc", ("gold", "amulet")),
)
RANDOM_CATS = ("potion", "scroll", "ring", "stick")      # the four kinds whose looks are shuffled each game: they have "how to recognise" and can get display names
TRAP_KINDS = ("trap_door", "trap_bear", "trap_sleep", "trap_arrow", "trap_dart", "trap_telep", "trap_rust",
              "trap_myst")
TERRAIN = ("wall", "door", "secret_door", "floor_lit", "floor_dark", "passage", "hidden_passage", "maze",
           "stairs", "trap") + TRAP_KINDS

TYPE_CAT = {"!": "potion", "?": "scroll", "=": "ring", "/": "stick"}
CAT_TYPE = {v: k for k, v in TYPE_CAT.items()}
GENERIC_ICON = {"potion": "gen_potion", "scroll": "gen_scroll", "ring": "gen_ring", "stick": "gen_stick"}
MAX_NAME = 30                                   # maximum display width of a display name (CJK counts 2)

# ---------------------------------------------------------------- unique messages
# message id -> (kind, type). Only messages "the game does not recognise by itself (or only sometimes), yet which can
# only come from this one type"; types the game identifies itself need no entry (view().discoveries already names them).
UNIQUE = {
    "pot.seeinvis": ("potion", "see invisible"),
    "pot.restore": ("potion", "restore strength"),
    "pot.confuse.halu": ("potion", "confusion"),        # quaffing confusion while hallucinating; the game does not identify it (do_pot(P_CONFUSE, !trip))
    "scr.confuse": ("scroll", "monster confusion"),
    "scr.enchant_armor": ("scroll", "enchant armor"),
    "scr.enchant_weapon": ("scroll", "enchant weapon"),
    "scr.protect": ("scroll", "protect armor"),
    "scr.remove": ("scroll", "remove curse"),
    "scr.remove.halu": ("scroll", "remove curse"),
    "scr.scare": ("scroll", "scare monster"),
    "scr.aggr": ("scroll", "aggravate monsters"),
    "scr.food.none": ("scroll", "food detection"),
    "scr.create.none": ("scroll", "create monster"),
    "zap.drain.weak": ("stick", "drain life"),
    "zap.drain.none": ("stick", "drain life"),
}
SHARED = ("pot.nothing", "pot.nothing.halu", "scr.loss", "zap.nothing")     # shared messages that cannot confirm anything (checked by tests)

# "No message, but a visible change that belongs to one type only" (three cases) is decided in usage.py:
# potion of monster detection (no message from the potion itself this step), scroll of teleportation (no message from
# the scroll itself, the position changed), ring of add strength (strength changed in the step it was put on and no
# other message this step changes strength; unchanged strength recognises nothing).
POTION_OWN_PREFIX = ("pot.",)
POTION_OWN = ("haste.faint", "quaff.bad")
SCROLL_OWN_PREFIX = ("scr.",)
STR_MSGS = ("bite.weaker", "trap.dart.hit", "pot.poison", "pot.strength", "pot.restore")

MONSTER_BY_NAME = {m[0]: ch for ch, m in rules.MONSTERS.items()}


def entry_key(cat: str, name: str) -> str:
    return cat + ":" + name


def split_key(key: str) -> tuple:
    cat, _, name = key.partition(":")
    return cat, name


def page_entries(page: str) -> list:
    """The entries of a page: [(group name, [(kind, name), ...]), ...]. How to play / Rules have one group whose
    entries are sections."""
    if page == "monster":
        return [("monster", [("monster", ch) for ch in MONSTER_ORDER])]
    if page == "item":
        return [(g, [(g, n) for n in names]) for g, names in ITEM_GROUPS]
    if page == "terrain":
        return [("terrain", [("terrain", n) for n in TERRAIN])]
    if page == "play":
        return [("play", [("play", n) for n in PLAY_SECTIONS])]
    if page == "rules":
        return [("rules", [("rules", n) for n in RULE_SECTIONS])]
    raise KeyError(page)


def page_total(page: str) -> int:
    return sum(len(es) for _g, es in page_entries(page))


def all_entries(page: str) -> list:
    return [e for _g, es in page_entries(page) for e in es]


def icon_of(cat: str, name: str) -> str | None:
    """The 32-pixel icon name of an entry (monsters and terrain are drawn differently; None here). The four kinds with
    random looks always use the generic icon (colours, titles, stones and materials are reshuffled every game, so any
    particular one would be wrong)."""
    from .itemicons import KIND_ICONS
    if cat in GENERIC_ICON:
        return GENERIC_ICON[cat]
    if cat == "weapon":
        return KIND_ICONS["weapon"].get(name)
    if cat == "armor":
        return KIND_ICONS["armor"].get(name)
    if cat == "food":
        return "item_food"
    if cat == "misc":
        return "item_gold" if name == "gold" else "item_amulet"
    if cat == "terrain" and name.startswith("trap"):
        return name
    return None


def today() -> str:
    return datetime.date.today().isoformat()


# ---------------------------------------------------------------- across games: codex.json
class CodexStore:
    """Reading and writing codex.json. path=None: in memory only (tests, no settings file). Written like settings.py:
    a temporary file first, then renamed; a damaged file or unknown fields are ignored and start empty without an
    error; when it cannot be written, this save is skipped and the game goes on."""

    VERSION = 1

    def __init__(self, path: str | None = None) -> None:
        self.path = path
        self.unlock_all = False
        self.unlocked: dict = {}        # {kind: {name: date}}
        self.how: dict = {}             # {key: how it was unlocked (seen / known / pack / killed / found / won)}
        self.names: dict = {}           # {key: display name} (only the four kinds with random looks)
        self.new: list = []             # keys newly unlocked and not viewed in the codex yet
        self.last_page = "play"
        self.save_failed = False
        if path is not None:
            self.load()

    # ------------------------------------------------------------ file
    def load(self) -> None:
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            return
        if not isinstance(d, dict):
            return
        self.unlock_all = d.get("unlock_all") is True
        un = d.get("unlocked")
        if isinstance(un, dict):
            for cat, m in un.items():
                if isinstance(cat, str) and isinstance(m, dict):
                    ok = {n: v for n, v in m.items() if isinstance(n, str) and isinstance(v, str)
                          and known_entry(cat, n)}
                    if ok:
                        self.unlocked[cat] = ok
        how = d.get("how")
        if isinstance(how, dict):
            self.how = {k: v for k, v in how.items() if isinstance(k, str) and isinstance(v, str)}
        names = d.get("names")
        if isinstance(names, dict):
            for k, v in names.items():
                cat, n = split_key(k) if isinstance(k, str) else ("", "")
                if cat in RANDOM_CATS and known_entry(cat, n) and isinstance(v, str) and v.strip():
                    self.names[k] = fit_name(v)
        new = d.get("new")
        if isinstance(new, list):
            self.new = [k for k in new if isinstance(k, str) and self.is_unlocked(*split_key(k))]
        lp = d.get("last_page")
        if lp in PAGES:
            self.last_page = lp

    def to_dict(self) -> dict:
        return {"version": self.VERSION, "unlock_all": self.unlock_all, "unlocked": self.unlocked,
                "how": self.how, "names": self.names, "new": self.new, "last_page": self.last_page}

    def save(self) -> None:
        if self.path is None:
            return
        try:
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.to_dict(), f, ensure_ascii=False, indent=1, sort_keys=True)
            os.replace(tmp, self.path)
            self.save_failed = False
        except OSError:
            self.save_failed = True

    # ------------------------------------------------------------ unlocking
    def is_unlocked(self, cat: str, name: str) -> bool:
        if cat in ("play", "rules"):
            return True
        return name in self.unlocked.get(cat, {})

    def visible(self, cat: str, name: str) -> bool:
        """Whether this entry can be read in the codex (unlocked by the player, or "unlock all" is on)."""
        return self.unlock_all or self.is_unlocked(cat, name)

    def unlock(self, cat: str, name: str, how: str = "seen", save: bool = True) -> bool:
        """Unlock an entry; an already unlocked one stays as is. Returns whether it was newly unlocked."""
        if not known_entry(cat, name) or self.is_unlocked(cat, name):
            return False
        self.unlocked.setdefault(cat, {})[name] = today()
        key = entry_key(cat, name)
        self.how[key] = how
        if key not in self.new:
            self.new.append(key)
        if save:
            self.save()
        return True

    def unlocked_count(self, page: str) -> int:
        return sum(1 for c, n in all_entries(page) if self.is_unlocked(c, n))

    def seen(self, key: str) -> None:
        """This entry was viewed in the codex: remove its "new" mark."""
        if key in self.new:
            self.new.remove(key)
            self.save()

    def set_unlock_all(self, on: bool) -> None:
        self.unlock_all = bool(on)
        self.save()

    def set_last_page(self, page: str) -> None:
        if page in PAGES and page != self.last_page:
            self.last_page = page
            self.save()

    # ------------------------------------------------------------ display names
    def name_of(self, cat: str, name: str) -> str | None:
        return self.names.get(entry_key(cat, name))

    def set_name(self, cat: str, name: str, text: str) -> None:
        """Empty text = remove the display name (back to the real name). Only items of the four kinds with random looks
        can get one, and only once unlocked."""
        if cat not in RANDOM_CATS or not self.visible(cat, name):
            return
        key = entry_key(cat, name)
        text = fit_name(text.strip())
        if text:
            self.names[key] = text
        else:
            self.names.pop(key, None)
        self.save()


def known_entry(cat: str, name: str) -> bool:
    if cat == "monster":
        return name in rules.MONSTERS
    if cat == "terrain":
        return name in TERRAIN
    for g, names in ITEM_GROUPS:
        if g == cat:
            return name in names
    return False


def fit_name(s: str) -> str:
    from .notes import fit_width
    return fit_width(s, MAX_NAME)


# ---------------------------------------------------------------- unlock rules
def _at(screen, y: int, x: int) -> str:
    if 0 <= y < len(screen):
        row = screen[y]
        return row[x] if 0 <= x < len(row) else " "
    return " "


def _hero(view):
    for y in range(1, 23):
        row = view.screen[y] if y < len(view.screen) else ""
        x = row.find("@")
        if x >= 0:
            return (y, x)
    return None


def _maze_seen(screen) -> bool:
    """Whether the screen shows a maze: in one of the nine blocks the corridors have 4 or more junctions (connected to
    corridors on three or more sides). Ordinary corridors rarely have that many in one block; a maze fills its whole
    block with corridors and junctions everywhere. Screen characters only (an inaccuracy only affects when this one
    entry unlocks)."""
    from .zones import zone_cells
    for zr in range(3):
        for zc in range(3):
            y0, x0, y1, x1 = zone_cells((zr, zc))
            forks = 0
            for y in range(y0, y1 + 1):
                for x in range(x0, x1 + 1):
                    if _at(screen, y, x) != "#":
                        continue
                    n = sum(1 for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)) if _at(screen, y + dy, x + dx) == "#")
                    if n >= 3:
                        forks += 1
            if forks >= 4:
                return True
    return False


def observe(store: CodexStore, old_view, view, res=None, *, halu: bool = False, traps=None, dark: bool = False,
            lit: bool = False, result=None) -> list:
    """Unlock by what is visible after a step. Returns the newly unlocked keys (in order).
    halu: the "hallucinating" tag was present before or after this step (monsters and stairs do not unlock then);
    traps: the trap kinds recorded by the frontend (traps.TrapTracker cell -> icon name; traps searched / identified
    while hallucinating are never recorded); dark / lit: the hero is in a dark / lit room right now (the frontend's
    inference); result: Game.result when this game ended (killed by a monster / the final tally after winning)."""
    out = []

    def un(cat, name, how):
        if store.unlock(cat, name, how, save=False):
            out.append(entry_key(cat, name))

    if view is None:
        return out
    scr = view.screen
    chars = set()
    for y in range(1, 23):
        row = scr[y] if y < len(scr) else ""
        chars.update(row)
    # ---- monsters: its letter appears on screen (visible or detected with a frame both count; a disguised xeroc is not a letter). Not while hallucinating
    if not halu:
        for ch in sorted(chars):
            if "A" <= ch <= "Z":
                un("monster", ch, "seen")
    # ---- terrain
    if "|" in chars or "-" in chars:
        un("terrain", "wall", "seen")
    if "+" in chars:
        un("terrain", "door", "seen")
    if "#" in chars:
        un("terrain", "passage", "seen")
    if "%" in chars and not halu:
        un("terrain", "stairs", "seen")
    if "^" in chars:
        un("terrain", "trap", "seen")
    if lit:
        un("terrain", "floor_lit", "seen")
    if dark:
        un("terrain", "floor_dark", "seen")
    for kind in sorted(set((traps or {}).values())):
        if kind in TRAP_KINDS:
            un("terrain", kind, "seen")
    if "#" in chars and _maze_seen(scr):
        un("terrain", "maze", "seen")
    if old_view is not None:
        h0, h1 = _hero(old_view), _hero(view)
        if h0 is not None and h0 == h1:
            from .animevents import search_found
            for c in search_found(old_view.screen, scr, h1):
                ch = _at(scr, *c)
                if ch == "+":
                    un("terrain", "secret_door", "found")
                elif ch == "#":
                    un("terrain", "hidden_passage", "found")
    # ---- the four kinds with random looks: the game shows its real name
    for t, cat in TYPE_CAT.items():
        for d in (view.discoveries or {}).get(t, ()):
            if d.get("name"):
                un(cat, d["name"], "known")
    # ---- pack
    for l in view.inventory:
        _unlock_line(un, l, "pack")
    gold = getattr(getattr(view, "status", None), "gold", 0) or 0
    if gold > 0:
        un("misc", "gold", "pack")
    # ---- end of the game
    if result:
        kr = result.get("killer_record")
        a = getattr(kr, "args", None)
        m = a.get("monst") if isinstance(a, dict) else None
        if isinstance(m, str) and len(m) == 1 and "A" <= m <= "Z":
            un("monster", m, "killed")          # its name is on the tombstone (the real name even while hallucinating: rip.c killname)
        for it in result.get("items") or ():
            nr = it.get("name_record") if isinstance(it, dict) else None
            if nr is not None:
                from types import SimpleNamespace
                _unlock_line(un, SimpleNamespace(type_char=nr.args.get("t"), name_record=nr), "won")
    if out:
        store.save()
    return out


def _unlock_line(un, line, how: str) -> None:
    t = getattr(line, "type_char", "")
    a = getattr(getattr(line, "name_record", None), "args", None)
    if not isinstance(a, dict):
        return
    if t in TYPE_CAT:
        real = a.get("real")
        s = getattr(real, "args", {}).get("s") if real is not None else None
        if s:
            un(TYPE_CAT[t], s, "known" if how == "pack" else how)
    elif t in (")", "]"):
        s = getattr(a.get("name"), "args", {}).get("s")
        if s:
            un("weapon" if t == ")" else "armor", s, how)
    elif t == ":":
        un("food", "fruit" if "fruit" in a else "food", how)
    elif t == ",":
        un("misc", "amulet", how)
    elif t == "*":
        un("misc", "gold", how)
