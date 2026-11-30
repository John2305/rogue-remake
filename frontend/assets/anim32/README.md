# frontend/assets/anim32/: 32-pixel animation strips

Each PNG is one action ("strip"): frames of equal size side by side on a transparent background, drawn facing
right (the game mirrors them to face left). There are 221 registered strips:

| Strips | Content |
|---|---|
| `<letter>_idle`, `_walk`, `_attack_miss`, `_attack_light`, and where needed `_attack_heavy`, `_attack_contact`, `_attack_touch`, `_attack_special`, `X_reveal`, `D_coiled`, `D_melee`, `D_fire`, `M_gaze` | the 26 monsters |
| `hero_...` (look a1) and `c3_...` (look c3): `walk` / `attack` for the ten holds (empty-handed, `mace`, `sword`, `sword2h`, `bow`, `dagger`, `spear`, `dart`, `shuriken`, `arrow`), `throw` (six kinds), `zap` | hero movement and attacks |
| `hero_` / `c3_` `quaff`, `read`, `eat`, `ringon`, `ringoff`, `armoron`, `armoroff`, `death`, `hurt[_<weapon>]` | hero body actions (drawn empty-handed: the weapon is put away while they play) |
| `hero_` / `c3_` `levelup`, `rest`, `dazed`, `rusted`, `search` | effects drawn over the hero (the strip does not contain the hero; `search` is registered but unused) |

Frame size, anchor point, milliseconds per frame, hit frames and release frames of every strip are registered in
the modules under `frontend/anim32/` (format and how to add a monster or an action: `frontend/anim32/__init__.py`).
`frontend/artcheck.py` checks that every registered strip can be read.

The strips are original pixel art made for this project and are released with the rest of the project under the
3-clause BSD license (see [`LICENSE`](../../../LICENSE)).
