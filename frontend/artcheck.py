"""Asset self-check: are the 32-pixel assets complete and readable?

Why it exists: when a strip or icon cannot be read the game raises no error (world32.Art32.sheet() falls back to
the usual image, Icons32 skips an extra icon sheet it cannot read), so a file missing from a package does not show
in the exe's behaviour. This checks everything that should be there, item by item:

- Strips: every registered strip (animdata.SHEETS, from the registration modules in frontend/anim32/, which are code,
  not assets) can be read; every "strip:frame" referenced by a registered Seq is within that strip's frame count; the
  total number of strips = EXPECT_STRIPS.
- Icons: every name the code uses (the item kind table, generic icons per type character, generic icons for items
  never picked up, traps, buttons, rusty armor) exists; the total number of icons = EXPECT_ICONS (only matches when
  all three icon sheets were read).
- Environment tiles: all five lighting states (EXPECT_ENV_STATES) are there, each with every name in env32.json and
  both door kinds.
- Units: all 26 monsters have a 32-pixel standing image; both hero looks have their own image for each of the ten
  holds (empty-handed + nine weapons / arrows, no falling back to empty-handed).
- Fonts: the pixel font and the Chinese font files are present.

When art is added, update these numbers (tests/test_artcheck.py will remind you).
Sends no keys and does not touch the game state. In the packaged build frontend/selftest.py runs it as the
["art_check"] step and writes the result into result.json.
"""

from __future__ import annotations

import os

EXPECT_STRIPS = 221             # registered strips in frontend/assets/anim32/*.png
EXPECT_ICONS = 175              # 156 in icons32.png + 19 new names in icons32_traps_ui.png (the 4 in icons32_overrides.png replace existing ones)
EXPECT_ENV_STATES = ("lit", "mem", "dim", "warm", "orb")
MONSTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
HERO_HOLDS = (None, "mace", "long sword", "two handed sword", "short bow", "dagger", "spear", "dart",
              "shuriken", "arrow")


def _required_icons(renderer) -> set:
    from . import layout as L
    from . import traps
    from .assets import GENERIC_ICONS
    from .itemicons import CHAR_ICONS, KIND_ICONS
    need = {n for d in KIND_ICONS.values() for n in d.values()}
    need |= {n for n in CHAR_ICONS.values() if n.startswith(("item_", "trap"))}
    need |= set(GENERIC_ICONS.values())
    need |= {traps.UNKNOWN} | set(traps.KINDS)
    need |= {b.icon for b in L.BUTTONS if b.icon and b.icon != "player"}
    for names in renderer.a.icons.armor_rust.values():
        need |= set(names)
    return need


def run(renderer) -> dict:
    """Run the checks and return {"ok": bool, ...details}. renderer = the Renderer the frontend is using (the set it
    loaded is what gets checked)."""
    from . import anim32
    from . import animdata as AD
    from .assets import ASSET_DIR, CJK_FONT_FILE
    anim32.load_all()
    art = renderer.world().art
    icons = renderer.a.icons
    out: dict = {"problems": []}
    bad = out["problems"]

    # strips
    missing, nframes = [], {}
    for name in sorted(AD.SHEETS):
        art.sheet(name, 0)
        frames = art._sheets.get(name, (None,))[0]
        if not frames:
            missing.append(name)
        else:
            nframes[name] = len(frames)
    out["strips_registered"] = len(AD.SHEETS)
    out["strips_loaded"] = len(nframes)
    if missing:
        bad.append("strips not loadable: %s" % ", ".join(missing[:20]))
    if len(AD.SHEETS) != EXPECT_STRIPS:
        bad.append("strips registered %d, expected %d" % (len(AD.SHEETS), EXPECT_STRIPS))
    refs_bad = []
    seqs = list(AD.SEQS.items()) + [(k, v) for k, v in AD.STAND.items()]
    for key, sq in seqs:
        for f in getattr(sq, "frames", ()):
            ref = AD.sheet_ref(f.img)
            if ref is None:
                continue
            n = nframes.get(ref[0])
            if n is None or not (0 <= ref[1] < n):
                refs_bad.append("%s -> %s" % (key, f.img))
    if refs_bad:
        bad.append("frames out of range: %s" % "; ".join(sorted(set(refs_bad))[:20]))

    # icons
    need = _required_icons(renderer)
    miss_icons = sorted(n for n in need if not icons.has(n))
    out["icons"] = len(icons.normal)
    out["icons_required"] = len(need)
    if miss_icons:
        bad.append("icons missing: %s" % ", ".join(miss_icons[:30]))
    if len(icons.normal) != EXPECT_ICONS:
        bad.append("icons %d, expected %d" % (len(icons.normal), EXPECT_ICONS))

    # environment tiles
    import json
    with open(os.path.join(ASSET_DIR, "world32", "env32.json"), encoding="utf-8") as f:
        env_names = json.load(f)["names"]
    with open(os.path.join(ASSET_DIR, "world32", "env32_doors.json"), encoding="utf-8") as f:
        door_names = json.load(f)["rows"]
    out["env_states"] = list(art.states)
    if tuple(art.states) != EXPECT_ENV_STATES:
        bad.append("env states %s, expected %s" % (list(art.states), list(EXPECT_ENV_STATES)))
    for st in EXPECT_ENV_STATES:
        d = art.envs.get(st) or {}
        lack = [n for n in list(env_names) + list(door_names) if n not in d]
        if lack:
            bad.append("env %s missing %d tiles (%s)" % (st, len(lack), ", ".join(lack[:5])))

    # units
    mons = []
    for c in MONSTERS:
        st = AD.stand(c, "walk")
        ref = AD.sheet_ref(st.frames[0].img) if st is not None else None
        if ref is None or art.sheet(*ref) is None:
            mons.append(c)
    out["monsters_with_art"] = len(MONSTERS) - len(mons)
    if mons:
        bad.append("monsters without 32 art: %s" % "".join(mons))
    hero_bad = []
    for look in AD.HERO_LOOKS:
        for w in HERO_HOLDS:
            st = AD.STAND.get((look, w)) or AD._walk0(look, w)
            ref = AD.sheet_ref(st.frames[0].img) if st is not None else None
            if not AD.has_art(look, w) or ref is None or art.sheet(*ref) is None:
                hero_bad.append("%s/%s" % (look, w or "empty"))
    out["hero_holds"] = len(AD.HERO_LOOKS) * len(HERO_HOLDS) - len(hero_bad)
    if hero_bad:
        bad.append("hero holds without 32 art: %s" % ", ".join(hero_bad))

    # fonts
    for p in (os.path.join(ASSET_DIR, "font", "font.png"), os.path.join(ASSET_DIR, "font", "font.json"),
              CJK_FONT_FILE):
        if not os.path.exists(p):
            bad.append("font file missing: %s" % os.path.relpath(p, ASSET_DIR))
    out["ok"] = not bad
    return out
