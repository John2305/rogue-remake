# -*- coding: utf-8 -*-
# Registration of the monster strips. The attack-tier tables and function live in frontend/tiers.py. The strips of
# A / G / I / J / P are replaced by the newer ones in heroes.py (registered later, same names).
"""Registration of 24 monsters' strips (idle, walk, attack tiers, reveal).

SHEETS32[strip] = (frame width, height, anchor x, anchor y), 32 pixels per cell; the anchor goes to the middle of the
cell's bottom edge (anchor y may be smaller than the strip's height).
The images already include the lunge, lift and effects, so Frame.fwd / up are 0; mirror=True (drawn facing right
only). The white flash, the icy blue and the hero's armor rust are not part of the images.
KEYS32[(unit, action, variant)] = strip. Actions: idle (registered as STAND), walk, attack, reveal; the attack
variant is the tier: "miss" (hits empty, the target does not flash), "light", "heavy", "contact" (contact without
damage), "touch" (touched, nothing happened). Monsters without "heavy" also register "light" as
(letter, "attack", None).

Three more tables:
  STATES32[strip] = the target's state per frame: "" nothing, "hit" white flash, "touch" contact (no flash),
                    "ice" / "ice2" icy blue / half blue, "rust" / "rust2" armor rusting. Only strips with string
                    states are listed; other strips use Seq.hits.
  CARRY32[strip]  = where the centre of "the item taken from the target" is drawn in each frame (pixels relative to
                    the anchor; None = not drawn in that frame). Used by the nymph: the item's image comes from the
                    game, as the player knows it (an unknown potion is drawn by its colour), not from the strip.
  ALPHA32[strip]  = the whole strip is already drawn at this opacity (phantom); a note only, not applied again.

How the tier is chosen: the DMAX / HEAVY_AT / CONTACT / NO_SPLIT tables plus tiers() (a pure function using only
the hit points lost on the status line and who hit in the messages)."""

from frontend.animdata import Frame, Seq

SHEETS32 = {}      # strip -> (frame width, height, anchor x, anchor y)
SEQS32 = {}        # strip -> Seq
KEYS32 = {}        # (unit, action, variant) -> strip
UNITS32 = {}       # unit -> {"shadow": shadow size, "big": big creature (corner marks on its cell)}
STATES32 = {}      # strip -> the target's state per frame
CARRY32 = {}       # strip -> where the taken item is drawn in each frame
ALPHA32 = {}       # strip -> opacity (already drawn into the image)

UNITS32["K"] = {"shadow": "fly", "big": False}      # kestrel
UNITS32["E"] = {"shadow": "m", "big": False}      # emu
UNITS32["B"] = {"shadow": "fly", "big": False}      # bat
UNITS32["S"] = {"shadow": "m", "big": False}      # snake
UNITS32["H"] = {"shadow": "m", "big": False}      # hobgoblin
UNITS32["I"] = {"shadow": "m", "big": False}      # ice monster
UNITS32["R"] = {"shadow": "m", "big": False}      # rattlesnake
UNITS32["O"] = {"shadow": "m", "big": False}      # orc
UNITS32["Z"] = {"shadow": "m", "big": False}      # zombie
UNITS32["L"] = {"shadow": "s", "big": False}      # leprechaun
UNITS32["C"] = {"shadow": "xl", "big": True}      # centaur
UNITS32["Q"] = {"shadow": "l", "big": True}      # quagga
UNITS32["A"] = {"shadow": "m", "big": False}      # aquator
UNITS32["N"] = {"shadow": "m", "big": False}      # nymph
UNITS32["Y"] = {"shadow": "l", "big": True}      # yeti
UNITS32["F"] = {"shadow": "m", "big": False}      # venus flytrap
UNITS32["T"] = {"shadow": "l", "big": True}      # troll
UNITS32["W"] = {"shadow": "m", "big": False}      # wraith
UNITS32["P"] = {"shadow": "m", "big": False}      # phantom
UNITS32["X"] = {"shadow": "m", "big": False}      # xeroc
UNITS32["U"] = {"shadow": "xl", "big": True}      # black unicorn
UNITS32["V"] = {"shadow": "m", "big": False}      # vampire
UNITS32["G"] = {"shadow": "flyl", "big": True}      # griffin
UNITS32["J"] = {"shadow": "xl", "big": True}      # jabberwock

SHEETS32["K_idle"] = (33, 50, 23, 50)      # idle
SEQS32["K_idle"] = Seq((Frame(100, "K_idle:0"), Frame(100, "K_idle:1"), Frame(100, "K_idle:2"), Frame(100, "K_idle:3"),), loop=True, mirror=True)
KEYS32[("K", "idle", None)] = "K_idle"
SHEETS32["K_walk"] = (33, 50, 23, 50)      # walk
SEQS32["K_walk"] = Seq((Frame(100, "K_walk:0"), Frame(100, "K_walk:1"), Frame(100, "K_walk:2"), Frame(100, "K_walk:3"),), loop=True, mirror=True)
KEYS32[("K", "walk", None)] = "K_walk"
SHEETS32["K_attack_miss"] = (52, 67, 16, 67)      # attack, miss: rises -> folds its wings and dives -> skims over the hat -> pulls up and circles back
SEQS32["K_attack_miss"] = Seq((Frame(110, "K_attack_miss:0"), Frame(60, "K_attack_miss:1"), Frame(80, "K_attack_miss:2"), Frame(100, "K_attack_miss:3"), Frame(100, "K_attack_miss:4"),), mirror=True)
KEYS32[("K", "attack", "miss")] = "K_attack_miss"
SHEETS32["K_attack_light"] = (51, 59, 16, 59)      # attack, light (normal): rises -> folds its wings and dives -> talons strike -> pulls up
SEQS32["K_attack_light"] = Seq((Frame(110, "K_attack_light:0"), Frame(60, "K_attack_light:1"), Frame(100, "K_attack_light:2"), Frame(90, "K_attack_light:3"),), hits=(2,), mirror=True)
KEYS32[("K", "attack", "light")] = "K_attack_light"
SHEETS32["E_idle"] = (34, 50, 18, 50)      # idle
SEQS32["E_idle"] = Seq((Frame(520, "E_idle:0"), Frame(520, "E_idle:1"),), loop=True, mirror=True)
KEYS32[("E", "idle", None)] = "E_idle"
SHEETS32["E_walk"] = (36, 50, 18, 50)      # walk
SEQS32["E_walk"] = Seq((Frame(150, "E_walk:0"), Frame(150, "E_walk:1"), Frame(150, "E_walk:2"), Frame(150, "E_walk:3"),), loop=True, mirror=True)
KEYS32[("E", "walk", None)] = "E_walk"
SHEETS32["E_attack_miss"] = (56, 51, 18, 51)      # attack, miss: head back -> neck swings down and pecks at nothing, beak hits the floor
SEQS32["E_attack_miss"] = Seq((Frame(110, "E_attack_miss:0"), Frame(50, "E_attack_miss:1"), Frame(110, "E_attack_miss:2"), Frame(100, "E_attack_miss:3"),), mirror=True)
KEYS32[("E", "attack", "miss")] = "E_attack_miss"
SHEETS32["E_attack_light"] = (53, 51, 18, 51)      # attack, light (normal): head back -> neck swings down -> peck hits -> pulls back
SEQS32["E_attack_light"] = Seq((Frame(110, "E_attack_light:0"), Frame(50, "E_attack_light:1"), Frame(100, "E_attack_light:2"), Frame(80, "E_attack_light:3"),), hits=(2,), mirror=True)
KEYS32[("E", "attack", "light")] = "E_attack_light"
SHEETS32["B_idle"] = (42, 39, 21, 39)      # idle
SEQS32["B_idle"] = Seq((Frame(110, "B_idle:0"), Frame(110, "B_idle:1"), Frame(110, "B_idle:2"), Frame(110, "B_idle:3"),), loop=True, mirror=True)
KEYS32[("B", "idle", None)] = "B_idle"
SHEETS32["B_walk"] = (42, 39, 21, 39)      # walk
SEQS32["B_walk"] = Seq((Frame(110, "B_walk:0"), Frame(110, "B_walk:1"), Frame(110, "B_walk:2"), Frame(110, "B_walk:3"),), loop=True, mirror=True)
KEYS32[("B", "walk", None)] = "B_walk"
SHEETS32["B_attack_miss"] = (65, 65, 22, 65)      # attack, miss: swoops down over the head and circles back
SEQS32["B_attack_miss"] = Seq((Frame(110, "B_attack_miss:0"), Frame(60, "B_attack_miss:1"), Frame(90, "B_attack_miss:2"), Frame(100, "B_attack_miss:3"), Frame(100, "B_attack_miss:4"),), mirror=True)
KEYS32[("B", "attack", "miss")] = "B_attack_miss"
SHEETS32["B_attack_light"] = (63, 47, 22, 47)      # attack, light (normal): swoops down and bites
SEQS32["B_attack_light"] = Seq((Frame(110, "B_attack_light:0"), Frame(60, "B_attack_light:1"), Frame(100, "B_attack_light:2"), Frame(90, "B_attack_light:3"),), hits=(2,), mirror=True)
KEYS32[("B", "attack", "light")] = "B_attack_light"
SHEETS32["S_idle"] = (35, 33, 14, 33)      # idle
SEQS32["S_idle"] = Seq((Frame(640, "S_idle:0"), Frame(220, "S_idle:1"), Frame(420, "S_idle:2"), Frame(220, "S_idle:3"),), loop=True, mirror=True)
KEYS32[("S", "idle", None)] = "S_idle"
SHEETS32["S_walk"] = (33, 33, 15, 33)      # walk
SEQS32["S_walk"] = Seq((Frame(170, "S_walk:0"), Frame(170, "S_walk:1"), Frame(170, "S_walk:2"), Frame(170, "S_walk:3"),), loop=True, mirror=True)
KEYS32[("S", "walk", None)] = "S_walk"
SHEETS32["S_attack_miss"] = (40, 37, 14, 37)      # attack, miss: strikes and bites at nothing, chin hits the floor
SEQS32["S_attack_miss"] = Seq((Frame(140, "S_attack_miss:0"), Frame(50, "S_attack_miss:1"), Frame(120, "S_attack_miss:2"), Frame(110, "S_attack_miss:3"),), mirror=True)
KEYS32[("S", "attack", "miss")] = "S_attack_miss"
SHEETS32["S_attack_light"] = (47, 37, 14, 37)      # attack, light (normal): head pulls back -> strikes -> bites the leg -> pulls back
SEQS32["S_attack_light"] = Seq((Frame(140, "S_attack_light:0"), Frame(50, "S_attack_light:1"), Frame(110, "S_attack_light:2"), Frame(100, "S_attack_light:3"),), hits=(2,), mirror=True)
KEYS32[("S", "attack", "light")] = "S_attack_light"
SHEETS32["H_idle"] = (40, 47, 13, 47)      # idle
SEQS32["H_idle"] = Seq((Frame(520, "H_idle:0"), Frame(520, "H_idle:1"),), loop=True, mirror=True)
KEYS32[("H", "idle", None)] = "H_idle"
SHEETS32["H_walk"] = (46, 47, 14, 47)      # walk
SEQS32["H_walk"] = Seq((Frame(170, "H_walk:0"), Frame(170, "H_walk:1"), Frame(170, "H_walk:2"), Frame(170, "H_walk:3"),), loop=True, mirror=True)
KEYS32[("H", "walk", None)] = "H_walk"
SHEETS32["H_attack_miss"] = (59, 61, 22, 60)      # attack, miss: the club swings down just short and hits the floor
SEQS32["H_attack_miss"] = Seq((Frame(110, "H_attack_miss:0"), Frame(60, "H_attack_miss:1"), Frame(110, "H_attack_miss:2"), Frame(110, "H_attack_miss:3"),), mirror=True)
KEYS32[("H", "attack", "miss")] = "H_attack_miss"
SHEETS32["H_attack_light"] = (59, 61, 22, 61)      # attack, light (normal): club raised behind the head and swung down
SEQS32["H_attack_light"] = Seq((Frame(110, "H_attack_light:0"), Frame(60, "H_attack_light:1"), Frame(110, "H_attack_light:2"), Frame(90, "H_attack_light:3"),), hits=(2,), mirror=True)
KEYS32[("H", "attack", "light")] = "H_attack_light"
SHEETS32["H_attack_heavy"] = (68, 69, 19, 68)      # attack, heavy: club in both hands, jumps and comes down with it
SEQS32["H_attack_heavy"] = Seq((Frame(100, "H_attack_heavy:0"), Frame(140, "H_attack_heavy:1"), Frame(50, "H_attack_heavy:2"), Frame(130, "H_attack_heavy:3"), Frame(100, "H_attack_heavy:4"),), hits=(3,), mirror=True)
KEYS32[("H", "attack", "heavy")] = "H_attack_heavy"
SHEETS32["I_idle"] = (37, 43, 19, 43)      # idle
SEQS32["I_idle"] = Seq((Frame(520, "I_idle:0"), Frame(520, "I_idle:1"), Frame(520, "I_idle:2"), Frame(520, "I_idle:3"),), loop=True, mirror=True)
KEYS32[("I", "idle", None)] = "I_idle"
SHEETS32["I_walk"] = (42, 43, 21, 43)      # walk
SEQS32["I_walk"] = Seq((Frame(170, "I_walk:0"), Frame(170, "I_walk:1"), Frame(170, "I_walk:2"), Frame(170, "I_walk:3"),), loop=True, mirror=True)
KEYS32[("I", "walk", None)] = "I_walk"
SHEETS32["I_attack_miss"] = (56, 45, 27, 45)      # attack, miss: an ice spike shoots out, sticks in the floor and shatters
SEQS32["I_attack_miss"] = Seq((Frame(140, "I_attack_miss:0"), Frame(60, "I_attack_miss:1"), Frame(120, "I_attack_miss:2"), Frame(110, "I_attack_miss:3"),), mirror=True)
KEYS32[("I", "attack", "miss")] = "I_attack_miss"
SHEETS32["I_attack_contact"] = (82, 52, 27, 52)      # attack, contact (no damage, no flash): gathers cold -> ice spike shoots out -> hits (hero turns icy blue, a ring of ice crystals bursts around) -> withdraws (half blue, ice shards, white mist)
SEQS32["I_attack_contact"] = Seq((Frame(140, "I_attack_contact:0"), Frame(60, "I_attack_contact:1"), Frame(130, "I_attack_contact:2"), Frame(100, "I_attack_contact:3"),), mirror=True)
KEYS32[("I", "attack", "contact")] = "I_attack_contact"
STATES32["I_attack_contact"] = ('', '', 'ice', 'ice2')
SHEETS32["R_idle"] = (46, 37, 23, 37)      # idle
SEQS32["R_idle"] = Seq((Frame(560, "R_idle:0"), Frame(180, "R_idle:1"), Frame(180, "R_idle:2"), Frame(180, "R_idle:3"),), loop=True, mirror=True)
KEYS32[("R", "idle", None)] = "R_idle"
SHEETS32["R_walk"] = (40, 37, 20, 37)      # walk
SEQS32["R_walk"] = Seq((Frame(170, "R_walk:0"), Frame(170, "R_walk:1"), Frame(170, "R_walk:2"), Frame(170, "R_walk:3"),), loop=True, mirror=True)
KEYS32[("R", "walk", None)] = "R_walk"
SHEETS32["R_attack_miss"] = (53, 40, 23, 40)      # attack, miss: strikes and bites at nothing, chin hits the floor
SEQS32["R_attack_miss"] = Seq((Frame(150, "R_attack_miss:0"), Frame(50, "R_attack_miss:1"), Frame(120, "R_attack_miss:2"), Frame(110, "R_attack_miss:3"),), mirror=True)
KEYS32[("R", "attack", "miss")] = "R_attack_miss"
SHEETS32["R_attack_light"] = (55, 40, 23, 40)      # attack, light (normal): neck pulls back, rattle shakes -> strikes -> bites -> pulls back
SEQS32["R_attack_light"] = Seq((Frame(150, "R_attack_light:0"), Frame(50, "R_attack_light:1"), Frame(120, "R_attack_light:2"), Frame(100, "R_attack_light:3"),), hits=(2,), mirror=True)
KEYS32[("R", "attack", "light")] = "R_attack_light"
SHEETS32["R_attack_special"] = (64, 40, 23, 40)      # attack, special (triggered by a message): poison (used when the message bite.weaker appears): bites and holds on, venom drips, green bubbles go up the leg
SEQS32["R_attack_special"] = Seq((Frame(140, "R_attack_special:0"), Frame(50, "R_attack_special:1"), Frame(130, "R_attack_special:2"), Frame(130, "R_attack_special:3"), Frame(100, "R_attack_special:4"),), hits=(2,), mirror=True)
KEYS32[("R", "attack", "special")] = "R_attack_special"
SHEETS32["O_idle"] = (43, 47, 13, 47)      # idle
SEQS32["O_idle"] = Seq((Frame(520, "O_idle:0"), Frame(520, "O_idle:1"),), loop=True, mirror=True)
KEYS32[("O", "idle", None)] = "O_idle"
SHEETS32["O_walk"] = (48, 47, 14, 47)      # walk
SEQS32["O_walk"] = Seq((Frame(170, "O_walk:0"), Frame(170, "O_walk:1"), Frame(170, "O_walk:2"), Frame(170, "O_walk:3"),), loop=True, mirror=True)
KEYS32[("O", "walk", None)] = "O_walk"
SHEETS32["O_attack_miss"] = (59, 66, 22, 61)      # attack, miss: the axe comes down just short and chops the floor
SEQS32["O_attack_miss"] = Seq((Frame(110, "O_attack_miss:0"), Frame(60, "O_attack_miss:1"), Frame(110, "O_attack_miss:2"), Frame(110, "O_attack_miss:3"),), mirror=True)
KEYS32[("O", "attack", "miss")] = "O_attack_miss"
SHEETS32["O_attack_light"] = (59, 61, 22, 61)      # attack, light (normal): axe raised behind the head and brought down
SEQS32["O_attack_light"] = Seq((Frame(110, "O_attack_light:0"), Frame(60, "O_attack_light:1"), Frame(110, "O_attack_light:2"), Frame(90, "O_attack_light:3"),), hits=(2,), mirror=True)
KEYS32[("O", "attack", "light")] = "O_attack_light"
SHEETS32["O_attack_heavy"] = (78, 65, 29, 63)      # attack, heavy: axe in both hands, swung up from behind along the floor, a full circle over the head and down (feet stay planted)
SEQS32["O_attack_heavy"] = Seq((Frame(120, "O_attack_heavy:0"), Frame(60, "O_attack_heavy:1"), Frame(90, "O_attack_heavy:2"), Frame(130, "O_attack_heavy:3"), Frame(100, "O_attack_heavy:4"),), hits=(3,), mirror=True)
KEYS32[("O", "attack", "heavy")] = "O_attack_heavy"
SHEETS32["Z_idle"] = (38, 48, 10, 48)      # idle
SEQS32["Z_idle"] = Seq((Frame(520, "Z_idle:0"), Frame(520, "Z_idle:1"),), loop=True, mirror=True)
KEYS32[("Z", "idle", None)] = "Z_idle"
SHEETS32["Z_walk"] = (40, 47, 12, 47)      # walk
SEQS32["Z_walk"] = Seq((Frame(190, "Z_walk:0"), Frame(190, "Z_walk:1"), Frame(190, "Z_walk:2"), Frame(190, "Z_walk:3"),), loop=True, mirror=True)
KEYS32[("Z", "walk", None)] = "Z_walk"
SHEETS32["Z_attack_miss"] = (40, 51, 11, 51)      # attack, miss: lunges forward with both hands and grabs nothing, stumbles
SEQS32["Z_attack_miss"] = Seq((Frame(120, "Z_attack_miss:0"), Frame(70, "Z_attack_miss:1"), Frame(130, "Z_attack_miss:2"), Frame(110, "Z_attack_miss:3"),), mirror=True)
KEYS32[("Z", "attack", "miss")] = "Z_attack_miss"
SHEETS32["Z_attack_light"] = (55, 55, 20, 55)      # attack, light (normal): one hand raised and clawing down
SEQS32["Z_attack_light"] = Seq((Frame(130, "Z_attack_light:0"), Frame(60, "Z_attack_light:1"), Frame(120, "Z_attack_light:2"), Frame(100, "Z_attack_light:3"),), hits=(2,), mirror=True)
KEYS32[("Z", "attack", "light")] = "Z_attack_light"
SHEETS32["Z_attack_heavy"] = (55, 50, 13, 50)      # attack, heavy: grabs the shoulders with both hands and leans in to bite
SEQS32["Z_attack_heavy"] = Seq((Frame(120, "Z_attack_heavy:0"), Frame(70, "Z_attack_heavy:1"), Frame(140, "Z_attack_heavy:2"), Frame(90, "Z_attack_heavy:3"), Frame(100, "Z_attack_heavy:4"),), hits=(2,), mirror=True)
KEYS32[("Z", "attack", "heavy")] = "Z_attack_heavy"
SHEETS32["L_idle"] = (20, 33, 8, 33)      # idle
SEQS32["L_idle"] = Seq((Frame(520, "L_idle:0"), Frame(520, "L_idle:1"),), loop=True, mirror=True)
KEYS32[("L", "idle", None)] = "L_idle"
SHEETS32["L_walk"] = (23, 36, 10, 36)      # walk
SEQS32["L_walk"] = Seq((Frame(150, "L_walk:0"), Frame(150, "L_walk:1"), Frame(150, "L_walk:2"), Frame(150, "L_walk:3"),), loop=True, mirror=True)
KEYS32[("L", "walk", None)] = "L_walk"
SHEETS32["L_attack_miss"] = (33, 32, 7, 32)      # attack, miss: grabs at nothing and tumbles forward
SEQS32["L_attack_miss"] = Seq((Frame(100, "L_attack_miss:0"), Frame(60, "L_attack_miss:1"), Frame(130, "L_attack_miss:2"), Frame(110, "L_attack_miss:3"),), mirror=True)
KEYS32[("L", "attack", "miss")] = "L_attack_miss"
SHEETS32["L_attack_contact"] = (41, 37, 10, 37)      # attack, contact (no damage, no flash): reaches -> snatches -> holds up the gold (coins jump over from the target's belt) -> fades -> vanishes
SEQS32["L_attack_contact"] = Seq((Frame(90, "L_attack_contact:0"), Frame(90, "L_attack_contact:1"), Frame(130, "L_attack_contact:2"), Frame(110, "L_attack_contact:3"), Frame(110, "L_attack_contact:4"),), mirror=True)
KEYS32[("L", "attack", "contact")] = "L_attack_contact"
STATES32["L_attack_contact"] = ('', 'touch', '', '', '')
SHEETS32["C_idle"] = (51, 68, 41, 68)      # idle
SEQS32["C_idle"] = Seq((Frame(640, "C_idle:0"), Frame(640, "C_idle:1"),), loop=True, mirror=True)
KEYS32[("C", "idle", None)] = "C_idle"
SHEETS32["C_walk"] = (55, 68, 44, 68)      # walk
SEQS32["C_walk"] = Seq((Frame(170, "C_walk:0"), Frame(170, "C_walk:1"), Frame(170, "C_walk:2"), Frame(170, "C_walk:3"),), loop=True, mirror=True)
KEYS32[("C", "walk", None)] = "C_walk"
SHEETS32["C_attack_miss"] = (79, 63, 46, 63)      # attack, miss: the thrust goes wide, the spear tip hits the floor at the target's feet and is pulled out
SEQS32["C_attack_miss"] = Seq((Frame(140, "C_attack_miss:0"), Frame(60, "C_attack_miss:1"), Frame(130, "C_attack_miss:2"), Frame(110, "C_attack_miss:3"),), mirror=True)
KEYS32[("C", "attack", "miss")] = "C_attack_miss"
SHEETS32["C_attack_light"] = (83, 63, 46, 63)      # attack, light (normal): spear raised over the shoulder -> thrust -> hits -> pulled back
SEQS32["C_attack_light"] = Seq((Frame(140, "C_attack_light:0"), Frame(60, "C_attack_light:1"), Frame(120, "C_attack_light:2"), Frame(100, "C_attack_light:3"),), hits=(2,), mirror=True)
KEYS32[("C", "attack", "light")] = "C_attack_light"
SHEETS32["C_attack_heavy"] = (90, 70, 45, 70)      # attack, heavy: rears up, front hooves come down, the spear thrusts right after (both count as hits)
SEQS32["C_attack_heavy"] = Seq((Frame(90, "C_attack_heavy:0"), Frame(140, "C_attack_heavy:1"), Frame(80, "C_attack_heavy:2"), Frame(110, "C_attack_heavy:3"), Frame(90, "C_attack_heavy:4"), Frame(80, "C_attack_heavy:5"),), hits=(2, 3), mirror=True)
KEYS32[("C", "attack", "heavy")] = "C_attack_heavy"
SHEETS32["Q_idle"] = (57, 56, 40, 56)      # idle
SEQS32["Q_idle"] = Seq((Frame(640, "Q_idle:0"), Frame(640, "Q_idle:1"),), loop=True, mirror=True)
KEYS32[("Q", "idle", None)] = "Q_idle"
SHEETS32["Q_walk"] = (59, 58, 42, 58)      # walk
SEQS32["Q_walk"] = Seq((Frame(170, "Q_walk:0"), Frame(170, "Q_walk:1"), Frame(170, "Q_walk:2"), Frame(170, "Q_walk:3"),), loop=True, mirror=True)
KEYS32[("Q", "walk", None)] = "Q_walk"
SHEETS32["Q_attack_miss"] = (68, 56, 44, 56)      # attack, miss: stretches its neck and bites at nothing, teeth clack, shakes its head
SEQS32["Q_attack_miss"] = Seq((Frame(120, "Q_attack_miss:0"), Frame(60, "Q_attack_miss:1"), Frame(120, "Q_attack_miss:2"), Frame(110, "Q_attack_miss:3"),), mirror=True)
KEYS32[("Q", "attack", "miss")] = "Q_attack_miss"
SHEETS32["Q_attack_light"] = (76, 56, 44, 56)      # attack, light (normal): neck pulls back and stretches out to bite
SEQS32["Q_attack_light"] = Seq((Frame(120, "Q_attack_light:0"), Frame(110, "Q_attack_light:1"), Frame(100, "Q_attack_light:2"),), hits=(1,), mirror=True)
KEYS32[("Q", "attack", "light")] = "Q_attack_light"
SHEETS32["Q_attack_heavy"] = (85, 63, 44, 63)      # attack, heavy: bites, then kicks with a raised front hoof (both count as hits)
SEQS32["Q_attack_heavy"] = Seq((Frame(110, "Q_attack_heavy:0"), Frame(90, "Q_attack_heavy:1"), Frame(70, "Q_attack_heavy:2"), Frame(110, "Q_attack_heavy:3"), Frame(90, "Q_attack_heavy:4"), Frame(80, "Q_attack_heavy:5"),), hits=(1, 3), mirror=True)
KEYS32[("Q", "attack", "heavy")] = "Q_attack_heavy"
SHEETS32["A_idle"] = (35, 40, 22, 40)      # idle
SEQS32["A_idle"] = Seq((Frame(520, "A_idle:0"), Frame(520, "A_idle:1"),), loop=True, mirror=True)
KEYS32[("A", "idle", None)] = "A_idle"
SHEETS32["A_walk"] = (42, 40, 23, 40)      # walk
SEQS32["A_walk"] = Seq((Frame(170, "A_walk:0"), Frame(170, "A_walk:1"), Frame(170, "A_walk:2"), Frame(170, "A_walk:3"),), loop=True, mirror=True)
KEYS32[("A", "walk", None)] = "A_walk"
SHEETS32["A_attack_miss"] = (55, 45, 24, 45)      # attack, miss: the wave crashes down just short onto the floor, splashing
SEQS32["A_attack_miss"] = Seq((Frame(130, "A_attack_miss:0"), Frame(70, "A_attack_miss:1"), Frame(120, "A_attack_miss:2"), Frame(110, "A_attack_miss:3"),), mirror=True)
KEYS32[("A", "attack", "miss")] = "A_attack_miss"
SHEETS32["A_attack_contact"] = (68, 45, 24, 45)      # attack, contact (no damage, no flash): wave leans back -> crashes forward -> drenches the target (rust spots appear on the armor, flakes fall) -> water runs down -> withdraws
SEQS32["A_attack_contact"] = Seq((Frame(130, "A_attack_contact:0"), Frame(70, "A_attack_contact:1"), Frame(130, "A_attack_contact:2"), Frame(110, "A_attack_contact:3"), Frame(90, "A_attack_contact:4"),), mirror=True)
KEYS32[("A", "attack", "contact")] = "A_attack_contact"
STATES32["A_attack_contact"] = ('', '', 'rust', 'rust2', '')
SHEETS32["A_attack_touch"] = (68, 45, 24, 45)      # attack, touched but nothing happened: drenched, but the armor is fine (no armor / leather / protected): the water just runs off
SEQS32["A_attack_touch"] = Seq((Frame(130, "A_attack_touch:0"), Frame(70, "A_attack_touch:1"), Frame(130, "A_attack_touch:2"), Frame(110, "A_attack_touch:3"), Frame(90, "A_attack_touch:4"),), mirror=True)
KEYS32[("A", "attack", "touch")] = "A_attack_touch"
STATES32["A_attack_touch"] = ('', '', 'touch', '', '')
SHEETS32["N_idle"] = (22, 45, 11, 45)      # idle
SEQS32["N_idle"] = Seq((Frame(520, "N_idle:0"), Frame(520, "N_idle:1"),), loop=True, mirror=True)
KEYS32[("N", "idle", None)] = "N_idle"
SHEETS32["N_walk"] = (24, 45, 11, 45)      # walk
SEQS32["N_walk"] = Seq((Frame(170, "N_walk:0"), Frame(170, "N_walk:1"), Frame(170, "N_walk:2"), Frame(170, "N_walk:3"),), loop=True, mirror=True)
KEYS32[("N", "walk", None)] = "N_walk"
SHEETS32["N_attack_miss"] = (34, 44, 9, 44)      # attack, miss: reaches out and touches nothing, sways forward
SEQS32["N_attack_miss"] = Seq((Frame(110, "N_attack_miss:0"), Frame(70, "N_attack_miss:1"), Frame(120, "N_attack_miss:2"), Frame(110, "N_attack_miss:3"),), mirror=True)
KEYS32[("N", "attack", "miss")] = "N_attack_miss"
SHEETS32["N_attack_contact"] = (40, 44, 12, 44)      # attack, contact (no damage, no flash): reaches -> touches -> the stolen item flies into her hand -> she fades holding it -> vanishes
SEQS32["N_attack_contact"] = Seq((Frame(100, "N_attack_contact:0"), Frame(110, "N_attack_contact:1"), Frame(110, "N_attack_contact:2"), Frame(110, "N_attack_contact:3"), Frame(110, "N_attack_contact:4"),), mirror=True)
KEYS32[("N", "attack", "contact")] = "N_attack_contact"
STATES32["N_attack_contact"] = ('', 'touch', '', '', '')
CARRY32["N_attack_contact"] = (None, (29, -24), (20, -35), (11, -36), None)
SHEETS32["N_attack_touch"] = (37, 44, 10, 44)      # attack, touched but nothing happened: a touch with nothing to steal: reaches -> touches -> pulls back (she does not vanish)
SEQS32["N_attack_touch"] = Seq((Frame(100, "N_attack_touch:0"), Frame(110, "N_attack_touch:1"), Frame(110, "N_attack_touch:2"), Frame(100, "N_attack_touch:3"),), mirror=True)
KEYS32[("N", "attack", "touch")] = "N_attack_touch"
STATES32["N_attack_touch"] = ('', 'touch', '', '')
SHEETS32["Y_idle"] = (56, 62, 30, 62)      # idle
SEQS32["Y_idle"] = Seq((Frame(640, "Y_idle:0"), Frame(640, "Y_idle:1"),), loop=True, mirror=True)
KEYS32[("Y", "idle", None)] = "Y_idle"
SHEETS32["Y_walk"] = (64, 62, 32, 62)      # walk
SEQS32["Y_walk"] = Seq((Frame(170, "Y_walk:0"), Frame(170, "Y_walk:1"), Frame(170, "Y_walk:2"), Frame(170, "Y_walk:3"),), loop=True, mirror=True)
KEYS32[("Y", "walk", None)] = "Y_walk"
SHEETS32["Y_attack_miss"] = (79, 85, 39, 85)      # attack, miss: one claw swipes at nothing and slaps the floor
SEQS32["Y_attack_miss"] = Seq((Frame(130, "Y_attack_miss:0"), Frame(60, "Y_attack_miss:1"), Frame(120, "Y_attack_miss:2"), Frame(120, "Y_attack_miss:3"),), mirror=True)
KEYS32[("Y", "attack", "miss")] = "Y_attack_miss"
SHEETS32["Y_attack_light"] = (80, 85, 39, 85)      # attack, light (normal): one claw swipes down
SEQS32["Y_attack_light"] = Seq((Frame(140, "Y_attack_light:0"), Frame(60, "Y_attack_light:1"), Frame(130, "Y_attack_light:2"), Frame(110, "Y_attack_light:3"),), hits=(2,), mirror=True)
KEYS32[("Y", "attack", "light")] = "Y_attack_light"
SHEETS32["Y_attack_heavy"] = (87, 85, 39, 85)      # attack, heavy: near claw, then far claw right after (both count as hits)
SEQS32["Y_attack_heavy"] = Seq((Frame(120, "Y_attack_heavy:0"), Frame(50, "Y_attack_heavy:1"), Frame(100, "Y_attack_heavy:2"), Frame(80, "Y_attack_heavy:3"), Frame(120, "Y_attack_heavy:4"), Frame(100, "Y_attack_heavy:5"),), hits=(2, 4), mirror=True)
KEYS32[("Y", "attack", "heavy")] = "Y_attack_heavy"
SHEETS32["F_idle"] = (39, 43, 18, 43)      # idle
SEQS32["F_idle"] = Seq((Frame(320, "F_idle:0"), Frame(320, "F_idle:1"), Frame(320, "F_idle:2"), Frame(320, "F_idle:3"),), loop=True, mirror=True)
KEYS32[("F", "idle", None)] = "F_idle"
SHEETS32["F_attack_miss"] = (45, 49, 18, 49)      # attack, miss: lunges and bites at nothing, the jaws snap shut and spring back
SEQS32["F_attack_miss"] = Seq((Frame(130, "F_attack_miss:0"), Frame(60, "F_attack_miss:1"), Frame(120, "F_attack_miss:2"), Frame(110, "F_attack_miss:3"),), mirror=True)
KEYS32[("F", "attack", "miss")] = "F_attack_miss"
SHEETS32["F_attack_light"] = (53, 49, 18, 49)      # attack, light (normal): opens wide -> lunges -> snaps shut on the target -> pulls back
SEQS32["F_attack_light"] = Seq((Frame(130, "F_attack_light:0"), Frame(60, "F_attack_light:1"), Frame(140, "F_attack_light:2"), Frame(100, "F_attack_light:3"),), hits=(2,), mirror=True)
KEYS32[("F", "attack", "light")] = "F_attack_light"
SHEETS32["T_idle"] = (53, 61, 28, 61)      # idle
SEQS32["T_idle"] = Seq((Frame(640, "T_idle:0"), Frame(640, "T_idle:1"),), loop=True, mirror=True)
KEYS32[("T", "idle", None)] = "T_idle"
SHEETS32["T_walk"] = (60, 61, 29, 61)      # walk
SEQS32["T_walk"] = Seq((Frame(170, "T_walk:0"), Frame(170, "T_walk:1"), Frame(170, "T_walk:2"), Frame(170, "T_walk:3"),), loop=True, mirror=True)
KEYS32[("T", "walk", None)] = "T_walk"
SHEETS32["T_attack_miss"] = (81, 86, 40, 86)      # attack, miss: a slap at nothing, hits the floor
SEQS32["T_attack_miss"] = Seq((Frame(130, "T_attack_miss:0"), Frame(60, "T_attack_miss:1"), Frame(120, "T_attack_miss:2"), Frame(120, "T_attack_miss:3"),), mirror=True)
KEYS32[("T", "attack", "miss")] = "T_attack_miss"
SHEETS32["T_attack_light"] = (81, 86, 40, 86)      # attack, light (normal): a slap on the head
SEQS32["T_attack_light"] = Seq((Frame(140, "T_attack_light:0"), Frame(60, "T_attack_light:1"), Frame(130, "T_attack_light:2"), Frame(110, "T_attack_light:3"),), hits=(2,), mirror=True)
KEYS32[("T", "attack", "light")] = "T_attack_light"
SHEETS32["T_attack_heavy"] = (92, 86, 39, 86)      # attack, heavy: both fists together, raised overhead and smashed down
SEQS32["T_attack_heavy"] = Seq((Frame(110, "T_attack_heavy:0"), Frame(170, "T_attack_heavy:1"), Frame(50, "T_attack_heavy:2"), Frame(130, "T_attack_heavy:3"), Frame(70, "T_attack_heavy:4"), Frame(70, "T_attack_heavy:5"),), hits=(3,), mirror=True)
KEYS32[("T", "attack", "heavy")] = "T_attack_heavy"
SHEETS32["W_idle"] = (33, 53, 15, 53)      # idle
SEQS32["W_idle"] = Seq((Frame(260, "W_idle:0"), Frame(260, "W_idle:1"), Frame(260, "W_idle:2"), Frame(260, "W_idle:3"),), loop=True, mirror=True)
KEYS32[("W", "idle", None)] = "W_idle"
SHEETS32["W_walk"] = (33, 53, 15, 53)      # walk
SEQS32["W_walk"] = Seq((Frame(170, "W_walk:0"), Frame(170, "W_walk:1"), Frame(170, "W_walk:2"), Frame(170, "W_walk:3"),), loop=True, mirror=True)
KEYS32[("W", "walk", None)] = "W_walk"
SHEETS32["W_attack_miss"] = (44, 52, 16, 52)      # attack, miss: claws down at the air in front of the hero and lurches forward
SEQS32["W_attack_miss"] = Seq((Frame(120, "W_attack_miss:0"), Frame(70, "W_attack_miss:1"), Frame(110, "W_attack_miss:2"), Frame(110, "W_attack_miss:3"),), mirror=True)
KEYS32[("W", "attack", "miss")] = "W_attack_miss"
SHEETS32["W_attack_light"] = (52, 52, 16, 52)      # attack, light (normal): drifts over -> bony hand touches -> rests there -> pulls back
SEQS32["W_attack_light"] = Seq((Frame(120, "W_attack_light:0"), Frame(110, "W_attack_light:1"), Frame(90, "W_attack_light:2"), Frame(100, "W_attack_light:3"),), hits=(1,), mirror=True)
KEYS32[("W", "attack", "light")] = "W_attack_light"
SHEETS32["W_attack_special"] = (53, 56, 16, 56)      # attack, special (triggered by a message): drains a level (message fight.drain): two more frames of draining after the touch, cyan light flows from the hero's head into the hood, eyes glow
SEQS32["W_attack_special"] = Seq((Frame(120, "W_attack_special:0"), Frame(90, "W_attack_special:1"), Frame(110, "W_attack_special:2"), Frame(110, "W_attack_special:3"), Frame(100, "W_attack_special:4"),), hits=(1,), mirror=True)
KEYS32[("W", "attack", "special")] = "W_attack_special"
SHEETS32["P_idle"] = (26, 54, 13, 54)      # idle
SEQS32["P_idle"] = Seq((Frame(260, "P_idle:0"), Frame(260, "P_idle:1"), Frame(260, "P_idle:2"), Frame(260, "P_idle:3"),), loop=True, mirror=True)
KEYS32[("P", "idle", None)] = "P_idle"
ALPHA32["P_idle"] = 0.62
SHEETS32["P_walk"] = (27, 54, 13, 54)      # walk
SEQS32["P_walk"] = Seq((Frame(170, "P_walk:0"), Frame(170, "P_walk:1"), Frame(170, "P_walk:2"), Frame(170, "P_walk:3"),), loop=True, mirror=True)
KEYS32[("P", "walk", None)] = "P_walk"
ALPHA32["P_walk"] = 0.62
SHEETS32["P_attack_miss"] = (47, 54, 18, 54)      # attack, miss: fades -> one hand turns solid and grabs at nothing -> the hand scatters into specks of light
SEQS32["P_attack_miss"] = Seq((Frame(120, "P_attack_miss:0"), Frame(80, "P_attack_miss:1"), Frame(110, "P_attack_miss:2"), Frame(110, "P_attack_miss:3"),), mirror=True)
KEYS32[("P", "attack", "miss")] = "P_attack_miss"
ALPHA32["P_attack_miss"] = 0.62
SHEETS32["P_attack_light"] = (60, 53, 18, 53)      # attack, light (normal): fades -> one hand turns solid and reaches -> fully solid, hits -> fades again
SEQS32["P_attack_light"] = Seq((Frame(120, "P_attack_light:0"), Frame(70, "P_attack_light:1"), Frame(110, "P_attack_light:2"), Frame(110, "P_attack_light:3"),), hits=(2,), mirror=True)
KEYS32[("P", "attack", "light")] = "P_attack_light"
ALPHA32["P_attack_light"] = 0.62
SHEETS32["X_idle"] = (40, 38, 18, 38)      # idle
SEQS32["X_idle"] = Seq((Frame(520, "X_idle:0"), Frame(520, "X_idle:1"),), loop=True, mirror=True)
KEYS32[("X", "idle", None)] = "X_idle"
SHEETS32["X_walk"] = (44, 47, 20, 47)      # walk
SEQS32["X_walk"] = Seq((Frame(130, "X_walk:0"), Frame(110, "X_walk:1"), Frame(130, "X_walk:2"), Frame(110, "X_walk:3"),), loop=True, mirror=True)
KEYS32[("X", "walk", None)] = "X_walk"
SHEETS32["X_attack_miss"] = (56, 55, 24, 55)      # attack, miss: jumps and bites at nothing, lands with its mouth shut
SEQS32["X_attack_miss"] = Seq((Frame(120, "X_attack_miss:0"), Frame(80, "X_attack_miss:1"), Frame(110, "X_attack_miss:2"), Frame(90, "X_attack_miss:3"), Frame(80, "X_attack_miss:4"),), mirror=True)
KEYS32[("X", "attack", "miss")] = "X_attack_miss"
SHEETS32["X_attack_light"] = (59, 55, 22, 55)      # attack, light (normal): mouth shut, crouches -> jumps with its mouth wide open -> bites -> lets go
SEQS32["X_attack_light"] = Seq((Frame(120, "X_attack_light:0"), Frame(80, "X_attack_light:1"), Frame(120, "X_attack_light:2"), Frame(100, "X_attack_light:3"),), hits=(2,), mirror=True)
KEYS32[("X", "attack", "light")] = "X_attack_light"
SHEETS32["X_reveal"] = (55, 53, 26, 53)      # reveal: follows "the item lifts a little": still a chest -> the lid snaps open -> the tongue lashes out and drops -> settles
SEQS32["X_reveal"] = Seq((Frame(60, "X_reveal:0"), Frame(80, "X_reveal:1"), Frame(90, "X_reveal:2"), Frame(80, "X_reveal:3"),), mirror=True)
KEYS32[("X", "reveal_tail", None)] = "X_reveal"
SEQS32["X_reveal_full"] = Seq((Frame(120, "was"), Frame(120, "was", 0, 4), Frame(60, "X_reveal:0"), Frame(80, "X_reveal:1"), Frame(90, "X_reveal:2"), Frame(80, "X_reveal:3"),), hits=(2,), long=True, mirror=True)
KEYS32[("X", "reveal", None)] = "X_reveal_full"
SHEETS32["U_idle"] = (76, 70, 50, 70)      # idle
SEQS32["U_idle"] = Seq((Frame(640, "U_idle:0"), Frame(640, "U_idle:1"),), loop=True, mirror=True)
KEYS32[("U", "idle", None)] = "U_idle"
SHEETS32["U_walk"] = (79, 72, 53, 72)      # walk
SEQS32["U_walk"] = Seq((Frame(170, "U_walk:0"), Frame(170, "U_walk:1"), Frame(170, "U_walk:2"), Frame(170, "U_walk:3"),), loop=True, mirror=True)
KEYS32[("U", "walk", None)] = "U_walk"
SHEETS32["U_attack_miss"] = (83, 74, 55, 74)      # attack, miss: half rears and kicks, just out of reach
SEQS32["U_attack_miss"] = Seq((Frame(110, "U_attack_miss:0"), Frame(80, "U_attack_miss:1"), Frame(120, "U_attack_miss:2"), Frame(120, "U_attack_miss:3"),), mirror=True)
KEYS32[("U", "attack", "miss")] = "U_attack_miss"
SHEETS32["U_attack_light"] = (92, 74, 55, 74)      # attack, light (normal): half rears, one front hoof kicks out
SEQS32["U_attack_light"] = Seq((Frame(120, "U_attack_light:0"), Frame(80, "U_attack_light:1"), Frame(120, "U_attack_light:2"), Frame(110, "U_attack_light:3"),), hits=(2,), mirror=True)
KEYS32[("U", "attack", "light")] = "U_attack_light"
SHEETS32["U_attack_heavy"] = (102, 75, 55, 75)      # attack, heavy: rears up fully, both front hooves kick one after the other
SEQS32["U_attack_heavy"] = Seq((Frame(100, "U_attack_heavy:0"), Frame(150, "U_attack_heavy:1"), Frame(70, "U_attack_heavy:2"), Frame(110, "U_attack_heavy:3"), Frame(80, "U_attack_heavy:4"), Frame(80, "U_attack_heavy:5"),), hits=(2, 3), mirror=True)
KEYS32[("U", "attack", "heavy")] = "U_attack_heavy"
SHEETS32["V_idle"] = (30, 48, 15, 48)      # idle
SEQS32["V_idle"] = Seq((Frame(520, "V_idle:0"), Frame(520, "V_idle:1"),), loop=True, mirror=True)
KEYS32[("V", "idle", None)] = "V_idle"
SHEETS32["V_walk"] = (34, 48, 16, 48)      # walk
SEQS32["V_walk"] = Seq((Frame(170, "V_walk:0"), Frame(170, "V_walk:1"), Frame(170, "V_walk:2"), Frame(170, "V_walk:3"),), loop=True, mirror=True)
KEYS32[("V", "walk", None)] = "V_walk"
SHEETS32["V_attack_miss"] = (51, 53, 15, 53)      # attack, miss: pounces at nothing, claws empty space, the cape swings forward
SEQS32["V_attack_miss"] = Seq((Frame(110, "V_attack_miss:0"), Frame(70, "V_attack_miss:1"), Frame(120, "V_attack_miss:2"), Frame(110, "V_attack_miss:3"),), mirror=True)
KEYS32[("V", "attack", "miss")] = "V_attack_miss"
SHEETS32["V_attack_light"] = (48, 53, 15, 53)      # attack, light (normal): crouches -> cape spreads as it pounces and claws -> drops back
SEQS32["V_attack_light"] = Seq((Frame(120, "V_attack_light:0"), Frame(70, "V_attack_light:1"), Frame(120, "V_attack_light:2"), Frame(100, "V_attack_light:3"),), hits=(2,), mirror=True)
KEYS32[("V", "attack", "light")] = "V_attack_light"
SHEETS32["V_attack_special"] = (54, 53, 15, 53)      # attack, special (triggered by a message): drinks blood (used when fight.drain appears): pounces and bites the neck, red specks flow from the target to it
SEQS32["V_attack_special"] = Seq((Frame(110, "V_attack_special:0"), Frame(70, "V_attack_special:1"), Frame(150, "V_attack_special:2"), Frame(120, "V_attack_special:3"), Frame(100, "V_attack_special:4"),), hits=(2,), mirror=True)
KEYS32[("V", "attack", "special")] = "V_attack_special"
SHEETS32["G_idle"] = (70, 87, 44, 87)      # idle
SEQS32["G_idle"] = Seq((Frame(130, "G_idle:0"), Frame(130, "G_idle:1"), Frame(130, "G_idle:2"), Frame(130, "G_idle:3"),), loop=True, mirror=True)
KEYS32[("G", "idle", None)] = "G_idle"
SHEETS32["G_walk"] = (70, 87, 44, 87)      # walk
SEQS32["G_walk"] = Seq((Frame(130, "G_walk:0"), Frame(130, "G_walk:1"), Frame(130, "G_walk:2"), Frame(130, "G_walk:3"),), loop=True, mirror=True)
KEYS32[("G", "walk", None)] = "G_walk"
SHEETS32["G_attack_miss"] = (90, 109, 48, 109)      # attack, miss: dives over the head, talons grab nothing, circles back
SEQS32["G_attack_miss"] = Seq((Frame(130, "G_attack_miss:0"), Frame(70, "G_attack_miss:1"), Frame(110, "G_attack_miss:2"), Frame(110, "G_attack_miss:3"), Frame(90, "G_attack_miss:4"),), mirror=True)
KEYS32[("G", "attack", "miss")] = "G_attack_miss"
SHEETS32["G_attack_light"] = (88, 97, 48, 97)      # attack, light (normal): wings up, rises -> dives, talons strike -> pulls up -> steadies
SEQS32["G_attack_light"] = Seq((Frame(130, "G_attack_light:0"), Frame(110, "G_attack_light:1"), Frame(90, "G_attack_light:2"), Frame(90, "G_attack_light:3"),), hits=(1,), mirror=True)
KEYS32[("G", "attack", "light")] = "G_attack_light"
SHEETS32["G_attack_heavy"] = (96, 97, 48, 97)      # attack, heavy: talons strike, then the beak pecks right after (both count as hits)
SEQS32["G_attack_heavy"] = Seq((Frame(120, "G_attack_heavy:0"), Frame(90, "G_attack_heavy:1"), Frame(80, "G_attack_heavy:2"), Frame(110, "G_attack_heavy:3"), Frame(90, "G_attack_heavy:4"), Frame(90, "G_attack_heavy:5"),), hits=(1, 3), mirror=True)
KEYS32[("G", "attack", "heavy")] = "G_attack_heavy"
SHEETS32["J_idle"] = (86, 77, 54, 77)      # idle
SEQS32["J_idle"] = Seq((Frame(640, "J_idle:0"), Frame(640, "J_idle:1"),), loop=True, mirror=True)
KEYS32[("J", "idle", None)] = "J_idle"
SHEETS32["J_walk"] = (90, 76, 54, 76)      # walk
SEQS32["J_walk"] = Seq((Frame(180, "J_walk:0"), Frame(180, "J_walk:1"), Frame(180, "J_walk:2"), Frame(180, "J_walk:3"),), loop=True, mirror=True)
KEYS32[("J", "walk", None)] = "J_walk"
SHEETS32["J_attack_miss"] = (89, 77, 54, 77)      # attack, miss: front claws raised and brought down, out of reach, grabbing nothing
SEQS32["J_attack_miss"] = Seq((Frame(130, "J_attack_miss:0"), Frame(70, "J_attack_miss:1"), Frame(110, "J_attack_miss:2"), Frame(110, "J_attack_miss:3"),), mirror=True)
KEYS32[("J", "attack", "miss")] = "J_attack_miss"
SHEETS32["J_attack_light"] = (90, 77, 54, 77)      # attack, light (normal): front claws raised -> claw down -> drag across -> pulled back
SEQS32["J_attack_light"] = Seq((Frame(130, "J_attack_light:0"), Frame(110, "J_attack_light:1"), Frame(80, "J_attack_light:2"), Frame(100, "J_attack_light:3"),), hits=(1,), mirror=True)
KEYS32[("J", "attack", "light")] = "J_attack_light"
SHEETS32["J_attack_heavy"] = (97, 79, 55, 79)      # attack, heavy: neck back, jaws open -> neck swings over -> lunges and bites (holds longer) -> shakes while biting -> pulls back
SEQS32["J_attack_heavy"] = Seq((Frame(140, "J_attack_heavy:0"), Frame(60, "J_attack_heavy:1"), Frame(140, "J_attack_heavy:2"), Frame(70, "J_attack_heavy:3"), Frame(100, "J_attack_heavy:4"),), hits=(2,), mirror=True)
KEYS32[("J", "attack", "heavy")] = "J_attack_heavy"

# Fallback: (letter, "attack", None), used when the frontend does not know a variant (special / contact / touch) or the monster has no tiers
KEYS32[("K", "attack", None)] = "K_attack_light"
KEYS32[("E", "attack", None)] = "E_attack_light"
KEYS32[("B", "attack", None)] = "B_attack_light"
KEYS32[("S", "attack", None)] = "S_attack_light"
KEYS32[("H", "attack", None)] = "H_attack_light"
KEYS32[("I", "attack", None)] = "I_attack_contact"
KEYS32[("R", "attack", None)] = "R_attack_light"
KEYS32[("O", "attack", None)] = "O_attack_light"
KEYS32[("Z", "attack", None)] = "Z_attack_light"
KEYS32[("L", "attack", None)] = "L_attack_contact"
KEYS32[("C", "attack", None)] = "C_attack_light"
KEYS32[("Q", "attack", None)] = "Q_attack_light"
KEYS32[("A", "attack", None)] = "A_attack_touch"
KEYS32[("N", "attack", None)] = "N_attack_touch"
KEYS32[("Y", "attack", None)] = "Y_attack_light"
KEYS32[("F", "attack", None)] = "F_attack_light"
KEYS32[("T", "attack", None)] = "T_attack_light"
KEYS32[("W", "attack", None)] = "W_attack_light"
KEYS32[("P", "attack", None)] = "P_attack_light"
KEYS32[("X", "attack", None)] = "X_attack_light"
KEYS32[("U", "attack", None)] = "U_attack_light"
KEYS32[("V", "attack", None)] = "V_attack_light"
KEYS32[("G", "attack", None)] = "G_attack_light"
KEYS32[("J", "attack", None)] = "J_attack_light"
