# -*- coding: utf-8 -*-
"""Registration of the hero body actions and effects, plus medusa, bat and dragon strips that replace earlier ones
(registered last, see MODULES in frontend/anim32/__init__.py).

Contents:
  Medusa M: M_idle, M_attack_miss, M_attack_light (pixel-identical to the earlier M_attack), M_gaze.
            M_walk is unchanged and not here.
  Bat B: B_idle, B_walk, B_attack_miss, B_attack_light (replace the same-named strips; only the colours changed).
  Dragon D: D_melee, D_fire (replace the same-named strips; frame sizes, anchors, milliseconds, hit and release
            frames unchanged).
  Heroes a1 (named hero in the strip names) and c3, 22 strips each:
    8 body actions (the empty-handed body: the weapon is put away first): <unit>_quaff / read / eat / ringon /
    ringoff / armoron / armoroff / death.
    10 hurt strips (by what is in hand; the weapon stays in hand): <unit>_hurt[_weapon], no weapon name =
    empty-handed. Matched by animdata.key_of, no KEYS32 needed.
    4 overlay effects (without the hero in the strip, like hero_rusted): <unit>_levelup / search / rest / dazed.

**Three tables the game does not read** (the trigger logic lives in the frontend code):
  OVERLAY32: effect-only strips without the hero, drawn over the hero's current image (hero.fx in world32.py).
  HOLD32: strips that stop on their last frame when finished (death).
  TRIGGER32: what triggers each action (original command key / message id).
gaze / gaze2 / gaze3 in STATES32["M_gaze"] = frames 0 / 1 / 2 of the "dazed" effect on the hero being gazed at
(TARGET_FX32, written like rust)."""

from frontend.animdata import Frame, Seq

SHEETS32 = {}      # strip -> (frame width, height, anchor x, anchor y)
SEQS32 = {}        # strip -> Seq
KEYS32 = {}        # (unit, action, variant) -> strip (not needed for heroes)
UNITS32 = {"M": {"shadow": "l", "big": True}, "B": {"shadow": "fly", "big": False}}
STATES32 = {}      # strip -> the target's state per frame
TARGET_FX32 = {"gaze": ("dazed", 0), "gaze2": ("dazed", 1), "gaze3": ("dazed", 2)}

# ---- medusa
SHEETS32["M_idle"] = (45, 68, 19, 68)      # idle (loop): chest rises and falls, snake hair sways, tail tip curls
SEQS32["M_idle"] = Seq((Frame(320, "M_idle:0"), Frame(320, "M_idle:1"), Frame(320, "M_idle:2"), Frame(320, "M_idle:3"),), loop=True, mirror=True)
SHEETS32["M_attack_miss"] = (80, 73, 19, 73)      # attack, miss: the tail lashes too low and slaps the floor (dust) -> pulls back -> the snake hair strikes at nothing
SEQS32["M_attack_miss"] = Seq((Frame(130, "M_attack_miss:0"), Frame(110, "M_attack_miss:1"), Frame(90, "M_attack_miss:2"), Frame(130, "M_attack_miss:3"),), mirror=True)
SHEETS32["M_attack_light"] = (83, 69, 19, 69)      # attack, light (pixel-identical to the earlier M_attack): tail lash hits -> pulls back -> snake hair bites
SEQS32["M_attack_light"] = Seq((Frame(130, "M_attack_light:0"), Frame(110, "M_attack_light:1"), Frame(90, "M_attack_light:2"), Frame(130, "M_attack_light:3"),), hits=(1, 3), mirror=True)
SHEETS32["M_gaze"] = (57, 73, 19, 73)      # gaze (triggered by the message gaze; no damage, no flash): hair rises, upper body draws up -> eyes light up -> rings of light spread out -> settles
SEQS32["M_gaze"] = Seq((Frame(150, "M_gaze:0"), Frame(130, "M_gaze:1"), Frame(110, "M_gaze:2"), Frame(110, "M_gaze:3"), Frame(100, "M_gaze:4"),), mirror=True)
KEYS32[("M", "idle", None)] = "M_idle"
KEYS32[("M", "attack", "miss")] = "M_attack_miss"
KEYS32[("M", "attack", "light")] = "M_attack_light"
KEYS32[("M", "attack", None)] = "M_attack_light"      # fallback (replaces the earlier M_attack)
KEYS32[("M", "gaze", None)] = "M_gaze"
STATES32["M_gaze"] = ('', '', 'gaze', 'gaze2', 'gaze3')

# ---- bat (same names as before)
SHEETS32["B_idle"] = (42, 40, 21, 40)      # idle (loop, flapping all the time)
SEQS32["B_idle"] = Seq((Frame(110, "B_idle:0"), Frame(110, "B_idle:1"), Frame(110, "B_idle:2"), Frame(110, "B_idle:3"),), loop=True, mirror=True)
SHEETS32["B_walk"] = (42, 40, 21, 40)      # moving (loop)
SEQS32["B_walk"] = Seq((Frame(110, "B_walk:0"), Frame(110, "B_walk:1"), Frame(110, "B_walk:2"), Frame(110, "B_walk:3"),), loop=True, mirror=True)
SHEETS32["B_attack_miss"] = (65, 66, 22, 66)      # attack, miss: swoops down over the head and circles back
SEQS32["B_attack_miss"] = Seq((Frame(110, "B_attack_miss:0"), Frame(60, "B_attack_miss:1"), Frame(90, "B_attack_miss:2"), Frame(100, "B_attack_miss:3"), Frame(100, "B_attack_miss:4"),), mirror=True)
SHEETS32["B_attack_light"] = (63, 48, 22, 48)      # attack, light: swoops down and bites
SEQS32["B_attack_light"] = Seq((Frame(110, "B_attack_light:0"), Frame(60, "B_attack_light:1"), Frame(100, "B_attack_light:2"), Frame(90, "B_attack_light:3"),), hits=(2,), mirror=True)
KEYS32[("B", "idle", None)] = "B_idle"
KEYS32[("B", "walk", None)] = "B_walk"
KEYS32[("B", "attack", "miss")] = "B_attack_miss"
KEYS32[("B", "attack", "light")] = "B_attack_light"
KEYS32[("B", "attack", None)] = "B_attack_light"      # fallback

# ---- dragon (same names as before; only the far wing is drawn differently)
SHEETS32["D_melee"] = (133, 88, 66, 88)
SEQS32["D_melee"] = Seq((Frame(90, "D_melee:0"), Frame(80, "D_melee:1"), Frame(90, "D_melee:2"), Frame(80, "D_melee:3"), Frame(110, "D_melee:4"), Frame(110, "D_melee:5"),), hits=(1, 3, 5), mirror=True)
SHEETS32["D_fire"] = (177, 95, 66, 95)
SEQS32["D_fire"] = Seq((Frame(170, "D_fire:0"), Frame(220, "D_fire:1"), Frame(90, "D_fire:2"), Frame(90, "D_fire:3"), Frame(90, "D_fire:4"), Frame(160, "D_fire:5"),), hits=(3, 4), launch=2, long=True, mirror=True)

# ---- hero a1: body actions (empty-handed; the weapon is put away first)
SHEETS32["hero_quaff"] = (39, 49, 16, 49)      # a1 quaffs a potion (weapon put away first, back to the usual pose afterwards)
SEQS32["hero_quaff"] = Seq((Frame(90, "hero_quaff:0"), Frame(90, "hero_quaff:1"), Frame(160, "hero_quaff:2"), Frame(100, "hero_quaff:3"), Frame(90, "hero_quaff:4"),), mirror=True)
SHEETS32["hero_read"] = (40, 49, 14, 49)      # a1 reads a scroll (weapon put away first, back to the usual pose afterwards)
SEQS32["hero_read"] = Seq((Frame(90, "hero_read:0"), Frame(110, "hero_read:1"), Frame(180, "hero_read:2"), Frame(110, "hero_read:3"), Frame(90, "hero_read:4"),), mirror=True)
SHEETS32["hero_eat"] = (35, 49, 14, 49)      # a1 eats (weapon put away first, back to the usual pose afterwards)
SEQS32["hero_eat"] = Seq((Frame(90, "hero_eat:0"), Frame(90, "hero_eat:1"), Frame(100, "hero_eat:2"), Frame(100, "hero_eat:3"), Frame(90, "hero_eat:4"), Frame(100, "hero_eat:5"),), mirror=True)
SHEETS32["hero_ringon"] = (34, 49, 14, 49)      # a1 puts on a ring (weapon put away first, back to the usual pose afterwards)
SEQS32["hero_ringon"] = Seq((Frame(100, "hero_ringon:0"), Frame(110, "hero_ringon:1"), Frame(130, "hero_ringon:2"), Frame(90, "hero_ringon:3"),), mirror=True)
SHEETS32["hero_ringoff"] = (33, 49, 14, 49)      # a1 removes a ring (weapon put away first, back to the usual pose afterwards)
SEQS32["hero_ringoff"] = Seq((Frame(100, "hero_ringoff:0"), Frame(110, "hero_ringoff:1"), Frame(110, "hero_ringoff:2"), Frame(90, "hero_ringoff:3"),), mirror=True)
SHEETS32["hero_armoron"] = (33, 59, 14, 59)      # a1 puts on armor (weapon put away first, back to the usual pose afterwards)
SEQS32["hero_armoron"] = Seq((Frame(110, "hero_armoron:0"), Frame(120, "hero_armoron:1"), Frame(130, "hero_armoron:2"), Frame(120, "hero_armoron:3"), Frame(110, "hero_armoron:4"),), mirror=True)
SHEETS32["hero_armoroff"] = (33, 59, 14, 59)      # a1 takes off armor (weapon put away first, back to the usual pose afterwards)
SEQS32["hero_armoroff"] = Seq((Frame(110, "hero_armoroff:0"), Frame(130, "hero_armoroff:1"), Frame(110, "hero_armoroff:2"), Frame(120, "hero_armoroff:3"),), mirror=True)
SHEETS32["hero_death"] = (79, 49, 31, 49)      # a1 dies (stops on the last frame)
SEQS32["hero_death"] = Seq((Frame(110, "hero_death:0"), Frame(130, "hero_death:1"), Frame(140, "hero_death:2"), Frame(170, "hero_death:3"), Frame(350, "hero_death:4"),), long=True, mirror=True)
# ---- hero a1: hurt (frame 0 = the 70 ms white flash, frame 1 = recovering)
SHEETS32["hero_hurt"] = (35, 49, 22, 49)      # a1 hurt: empty-handed
SEQS32["hero_hurt"] = Seq((Frame(70, "hero_hurt:0"), Frame(110, "hero_hurt:1"),), mirror=True)
SHEETS32["hero_hurt_mace"] = (45, 50, 22, 50)      # a1 hurt: mace
SEQS32["hero_hurt_mace"] = Seq((Frame(70, "hero_hurt_mace:0"), Frame(110, "hero_hurt_mace:1"),), mirror=True)
SHEETS32["hero_hurt_sword"] = (40, 50, 22, 50)      # a1 hurt: long sword
SEQS32["hero_hurt_sword"] = Seq((Frame(70, "hero_hurt_sword:0"), Frame(110, "hero_hurt_sword:1"),), mirror=True)
SHEETS32["hero_hurt_sword2h"] = (39, 58, 22, 58)      # a1 hurt: two-handed sword
SEQS32["hero_hurt_sword2h"] = Seq((Frame(70, "hero_hurt_sword2h:0"), Frame(110, "hero_hurt_sword2h:1"),), mirror=True)
SHEETS32["hero_hurt_dagger"] = (40, 49, 22, 49)      # a1 hurt: dagger
SEQS32["hero_hurt_dagger"] = Seq((Frame(70, "hero_hurt_dagger:0"), Frame(110, "hero_hurt_dagger:1"),), mirror=True)
SHEETS32["hero_hurt_spear"] = (50, 49, 22, 49)      # a1 hurt: spear
SEQS32["hero_hurt_spear"] = Seq((Frame(70, "hero_hurt_spear:0"), Frame(110, "hero_hurt_spear:1"),), mirror=True)
SHEETS32["hero_hurt_bow"] = (35, 49, 22, 49)      # a1 hurt: short bow
SEQS32["hero_hurt_bow"] = Seq((Frame(70, "hero_hurt_bow:0"), Frame(110, "hero_hurt_bow:1"),), mirror=True)
SHEETS32["hero_hurt_dart"] = (40, 49, 22, 49)      # a1 hurt: dart
SEQS32["hero_hurt_dart"] = Seq((Frame(70, "hero_hurt_dart:0"), Frame(110, "hero_hurt_dart:1"),), mirror=True)
SHEETS32["hero_hurt_shuriken"] = (36, 49, 22, 49)      # a1 hurt: shuriken
SEQS32["hero_hurt_shuriken"] = Seq((Frame(70, "hero_hurt_shuriken:0"), Frame(110, "hero_hurt_shuriken:1"),), mirror=True)
SHEETS32["hero_hurt_arrow"] = (42, 49, 22, 49)      # a1 hurt: arrow
SEQS32["hero_hurt_arrow"] = Seq((Frame(70, "hero_hurt_arrow:0"), Frame(110, "hero_hurt_arrow:1"),), mirror=True)
# ---- hero a1: overlay effects (the hero is not in the strip)
SHEETS32["hero_levelup"] = (31, 66, 14, 65)      # a1 level up: a halo rises from the feet to above the head, a golden up arrow overhead (effect only, drawn over the hero)
SEQS32["hero_levelup"] = Seq((Frame(100, "hero_levelup:0"), Frame(100, "hero_levelup:1"), Frame(110, "hero_levelup:2"), Frame(110, "hero_levelup:3"), Frame(130, "hero_levelup:4"),), mirror=True)
SHEETS32["hero_search"] = (90, 73, 44, 51)      # a1 search: a ripple spreads from the feet to the eight cells around (effect only, drawn over the hero)
SEQS32["hero_search"] = Seq((Frame(70, "hero_search:0"), Frame(70, "hero_search:1"), Frame(80, "hero_search:2"),), mirror=True)
SHEETS32["hero_rest"] = (16, 58, 5, 58)      # a1 rest: "· · ·" appears one dot at a time above the head (effect only, drawn over the hero)
SEQS32["hero_rest"] = Seq((Frame(110, "hero_rest:0"), Frame(110, "hero_rest:1"), Frame(170, "hero_rest:2"),), mirror=True)
SHEETS32["hero_dazed"] = (33, 55, 14, 55)      # a1 dazed: three stars circle above the head (effect only, drawn over the hero)
SEQS32["hero_dazed"] = Seq((Frame(110, "hero_dazed:0"), Frame(110, "hero_dazed:1"), Frame(110, "hero_dazed:2"), Frame(110, "hero_dazed:3"),), mirror=True)

# ---- hero c3: body actions (empty-handed; the weapon is put away first)
SHEETS32["c3_quaff"] = (43, 39, 15, 39)      # c3 quaffs a potion (weapon put away first, back to the usual pose afterwards)
SEQS32["c3_quaff"] = Seq((Frame(90, "c3_quaff:0"), Frame(100, "c3_quaff:1"), Frame(160, "c3_quaff:2"), Frame(100, "c3_quaff:3"), Frame(90, "c3_quaff:4"),), mirror=True)
SHEETS32["c3_read"] = (48, 39, 15, 39)      # c3 reads a scroll (weapon put away first, back to the usual pose afterwards)
SEQS32["c3_read"] = Seq((Frame(90, "c3_read:0"), Frame(110, "c3_read:1"), Frame(180, "c3_read:2"), Frame(110, "c3_read:3"), Frame(90, "c3_read:4"),), mirror=True)
SHEETS32["c3_eat"] = (44, 39, 15, 39)      # c3 eats (weapon put away first, back to the usual pose afterwards)
SEQS32["c3_eat"] = Seq((Frame(90, "c3_eat:0"), Frame(90, "c3_eat:1"), Frame(100, "c3_eat:2"), Frame(100, "c3_eat:3"), Frame(90, "c3_eat:4"), Frame(100, "c3_eat:5"),), mirror=True)
SHEETS32["c3_ringon"] = (46, 39, 15, 39)      # c3 puts on a ring (weapon put away first, back to the usual pose afterwards)
SEQS32["c3_ringon"] = Seq((Frame(100, "c3_ringon:0"), Frame(110, "c3_ringon:1"), Frame(130, "c3_ringon:2"), Frame(90, "c3_ringon:3"),), mirror=True)
SHEETS32["c3_ringoff"] = (46, 39, 15, 39)      # c3 removes a ring (weapon put away first, back to the usual pose afterwards)
SEQS32["c3_ringoff"] = Seq((Frame(100, "c3_ringoff:0"), Frame(110, "c3_ringoff:1"), Frame(110, "c3_ringoff:2"), Frame(90, "c3_ringoff:3"),), mirror=True)
SHEETS32["c3_armoron"] = (47, 50, 15, 50)      # c3 puts on armor (weapon put away first, back to the usual pose afterwards)
SEQS32["c3_armoron"] = Seq((Frame(110, "c3_armoron:0"), Frame(120, "c3_armoron:1"), Frame(130, "c3_armoron:2"), Frame(120, "c3_armoron:3"),), mirror=True)
SHEETS32["c3_armoroff"] = (51, 50, 15, 50)      # c3 takes off armor (weapon put away first, back to the usual pose afterwards)
SEQS32["c3_armoroff"] = Seq((Frame(110, "c3_armoroff:0"), Frame(120, "c3_armoroff:1"), Frame(110, "c3_armoroff:2"), Frame(120, "c3_armoroff:3"),), mirror=True)
SHEETS32["c3_death"] = (47, 37, 17, 37)      # c3 dies (stops on the last frame)
SEQS32["c3_death"] = Seq((Frame(110, "c3_death:0"), Frame(130, "c3_death:1"), Frame(140, "c3_death:2"), Frame(170, "c3_death:3"), Frame(350, "c3_death:4"),), long=True, mirror=True)
# ---- hero c3: hurt (frame 0 = the 70 ms white flash, frame 1 = recovering)
SHEETS32["c3_hurt"] = (39, 39, 19, 39)      # c3 hurt: empty-handed
SEQS32["c3_hurt"] = Seq((Frame(70, "c3_hurt:0"), Frame(110, "c3_hurt:1"),), mirror=True)
SHEETS32["c3_hurt_mace"] = (47, 61, 19, 61)      # c3 hurt: mace
SEQS32["c3_hurt_mace"] = Seq((Frame(70, "c3_hurt_mace:0"), Frame(110, "c3_hurt_mace:1"),), mirror=True)
SHEETS32["c3_hurt_sword"] = (44, 59, 19, 59)      # c3 hurt: long sword
SEQS32["c3_hurt_sword"] = Seq((Frame(70, "c3_hurt_sword:0"), Frame(110, "c3_hurt_sword:1"),), mirror=True)
SHEETS32["c3_hurt_sword2h"] = (46, 62, 19, 62)      # c3 hurt: two-handed sword
SEQS32["c3_hurt_sword2h"] = Seq((Frame(70, "c3_hurt_sword2h:0"), Frame(110, "c3_hurt_sword2h:1"),), mirror=True)
SHEETS32["c3_hurt_dagger"] = (44, 50, 19, 50)      # c3 hurt: dagger
SEQS32["c3_hurt_dagger"] = Seq((Frame(70, "c3_hurt_dagger:0"), Frame(110, "c3_hurt_dagger:1"),), mirror=True)
SHEETS32["c3_hurt_spear"] = (59, 50, 19, 50)      # c3 hurt: spear
SEQS32["c3_hurt_spear"] = Seq((Frame(70, "c3_hurt_spear:0"), Frame(110, "c3_hurt_spear:1"),), mirror=True)
SHEETS32["c3_hurt_bow"] = (44, 44, 19, 44)      # c3 hurt: short bow
SEQS32["c3_hurt_bow"] = Seq((Frame(70, "c3_hurt_bow:0"), Frame(110, "c3_hurt_bow:1"),), mirror=True)
SHEETS32["c3_hurt_dart"] = (46, 49, 19, 49)      # c3 hurt: dart
SEQS32["c3_hurt_dart"] = Seq((Frame(70, "c3_hurt_dart:0"), Frame(110, "c3_hurt_dart:1"),), mirror=True)
SHEETS32["c3_hurt_shuriken"] = (43, 42, 19, 42)      # c3 hurt: shuriken
SEQS32["c3_hurt_shuriken"] = Seq((Frame(70, "c3_hurt_shuriken:0"), Frame(110, "c3_hurt_shuriken:1"),), mirror=True)
SHEETS32["c3_hurt_arrow"] = (47, 54, 19, 54)      # c3 hurt: arrow
SEQS32["c3_hurt_arrow"] = Seq((Frame(70, "c3_hurt_arrow:0"), Frame(110, "c3_hurt_arrow:1"),), mirror=True)
# ---- hero c3: overlay effects (the hero is not in the strip)
SHEETS32["c3_levelup"] = (35, 56, 18, 55)      # c3 level up: a halo rises from the feet to above the head, a golden up arrow overhead (effect only, drawn over the hero)
SEQS32["c3_levelup"] = Seq((Frame(100, "c3_levelup:0"), Frame(100, "c3_levelup:1"), Frame(110, "c3_levelup:2"), Frame(110, "c3_levelup:3"), Frame(130, "c3_levelup:4"),), mirror=True)
SHEETS32["c3_search"] = (90, 73, 44, 51)      # c3 search: a ripple spreads from the feet to the eight cells around (effect only, drawn over the hero)
SEQS32["c3_search"] = Seq((Frame(70, "c3_search:0"), Frame(70, "c3_search:1"), Frame(80, "c3_search:2"),), mirror=True)
SHEETS32["c3_rest"] = (16, 48, 7, 48)      # c3 rest: "· · ·" appears one dot at a time above the head (effect only, drawn over the hero)
SEQS32["c3_rest"] = Seq((Frame(110, "c3_rest:0"), Frame(110, "c3_rest:1"), Frame(170, "c3_rest:2"),), mirror=True)
SHEETS32["c3_dazed"] = (35, 42, 17, 42)      # c3 dazed: three stars circle above the head (effect only, drawn over the hero)
SEQS32["c3_dazed"] = Seq((Frame(110, "c3_dazed:0"), Frame(110, "c3_dazed:1"), Frame(110, "c3_dazed:2"), Frame(110, "c3_dazed:3"),), mirror=True)

# Effect-only strips without the hero (drawn over the hero's current image; the hero's image does not change or flash)
OVERLAY32 = ('hero_levelup', 'hero_search', 'hero_rest', 'hero_dazed', 'c3_levelup', 'c3_search', 'c3_rest', 'c3_dazed')
# Stop on the last frame when finished (until the screen switches to the tombstone)
HOLD32 = ('hero_death', 'c3_death')

# Triggers: action -> {"cmd": the first original key of the command, "msg": play only if one of these appears, "not_msg": do not play if one of these appears}
TRIGGER32 = {
    'quaff': {'cmd': 'q', 'not_msg': ('quaff.bad',)},      # quaff: an item was chosen and the turn was really used (no quaff.bad)
    'read': {'cmd': 'r', 'not_msg': ('read.bad',)},      # read: the same (no read.bad)
    'eat': {'cmd': 'e', 'not_msg': ('eat.inedible',)},      # eat: the same (no eat.inedible)
    'ringon': {'cmd': 'P', 'msg': ('ring.on',)},      # put on a ring: ring.on appears
    'ringoff': {'cmd': 'R', 'msg': ('ring.off',)},      # remove a ring: ring.off appears
    'armoron': {'cmd': 'W', 'msg': ('wear.now',)},      # put on armor: wear.now appears
    'armoroff': {'cmd': 'T', 'msg': ('takeoff.done',)},      # take off armor: takeoff.done appears
    'search': {'cmd': 's'},      # search: a single s (not played with a count prefix or repeated "search until ...")
    'rest': {'cmd': '.'},      # rest: a single . (not played with a count prefix)
    'levelup': {'msg': ('level.welcome',)},      # level up: level.welcome appears (after the step's other animations)
    'dazed': {'msg': ('gaze', 'pot.confuse', 'pot.confuse.halu')},      # dazed: the medusa's gaze (gaze); a potion of confusion may use it too
    'hurt': {},      # hurt: the white flash of the hero being hit (the hurt clip in anim.py), and still alive after this step
    'death': {},      # death: hit points <= 0 after this step (status line), after the last hit; stops on the last frame
}
# The medusa's gaze: when the message gaze appears, the visible M plays M_gaze (facing the hero) while the hero plays dazed
MON_TRIGGER32 = {("M", "gaze"): {"msg": ("gaze",)}}

