"""Registration of the 32-pixel animation strips. Does not depend on pygame.

**Adding a 32-pixel monster / a set of hero actions** (no rendering code needs to change):

1. Put the strip (PNG: frames of equal size side by side, transparent background, facing right only) into
   `frontend/assets/anim32/`, named after the strip + `.png`.
2. Register it in a module of this package (a new one or an existing one), in this format:

       from frontend.animdata import Frame, Seq
       SHEETS32 = {}      # strip name -> (frame width, height, anchor x, anchor y) in pixels, 32 per cell; the anchor goes to the middle of the cell's bottom edge
       SEQS32 = {}        # strip name -> Seq (frame images are written "strip:frame"; fwd / up are 0 when the image already includes the lunge / lift)
       KEYS32 = {}        # optional: (unit, action, variant) -> strip name. Strips not listed are matched by name: <unit>_<action>[_<variant>]
       UNITS32 = {}       # optional: unit -> {"shadow": "s"|"m"|"l"|"xl"|"fly"|"flyl", "big": True|False}
       STATES32 = {}      # optional: strip name -> the target's state per frame ("touch" no white flash, "ice" / "ice2" icy blue, "rust"... rust effects)
       CARRY32 = {}       # optional: strip name -> where the stolen item is drawn in each frame (relative to the anchor; None = not drawn)
       TARGET_FX32 = {}   # optional: state -> (hero action name, frame): an effect drawn over the hero being attacked

   - Units: monsters are the letters `A`..`Z`; the hero looks are `hero` (= a1) and `c3`.
   - Actions: `walk` (4-frame loop; frame 0 doubles as the standing image), `attack` (for monsters the variant is
     the tier: `miss` / `light` / `heavy` / `contact` (contact without damage) / `touch` (touched, nothing
     happened) / `special` (a special action triggered by a message); monsters without tiers also register one
     strip without a variant, used as the fallback), `melee` (= attack), `fire` (dragon breath), `idle` / `stand`
     (standing image, may loop), `coiled` (the dragon before it has moved), `reveal` (a xeroc giving itself
     away), `zap`, `throw`, `shoot`, `rusted` (the effect drawn over the hero when the armor rusts), `gaze`
     (the medusa's gaze).
   - The hero also has body actions `quaff` `read` `eat` `ringon` `ringoff` `armoron` `armoroff` `death` (the
     empty-handed body, no variant: the weapon is put away while they play); `hurt` (variant = the weapon in hand:
     the pose after the white flash of being hit); and effect-only overlays `levelup` `rest` `dazed` (`search`
     ripples are registered but unused: searching shows question marks above the head instead).
   - The hero's variant = the weapon in hand: `mace` `sword` (long sword) `sword2h` (two-handed sword) `bow`
     (short bow) `dagger` `spear` `dart` `shuriken` `arrow`; no variant = empty-handed. The bow's `attack` strip
     shows shooting and is registered as `shoot`. The variant of `throw` = the kind of item thrown; no variant =
     throwing anything else.
   - Unregistered actions fall back to a placeholder action (the normal image plus movement); unregistered weapons
     use the empty-handed image of that look. A monster without images cannot be drawn: all 26 monsters and the
     ten weapon poses of both looks have images, and frontend/artcheck.py checks that.
3. If you created a new module, add its name (without .py) to MODULES below. Later registrations replace earlier
   ones with the same key, so redrawing a monster only takes registering it again in a later module.

If a strip cannot be read (missing file), that frame falls back to the normal image without an error, so a
missing file does not show on screen; the asset self-check catches it (frontend/artcheck.py; the packaged build's
self-test runs it). Sources: `frontend/assets/anim32/README.md`.
"""

from __future__ import annotations

import importlib

from .. import animdata

# Registered in this order; later ones replace earlier ones. dragon_medusa: the dragon's coiled / walk strips and
# the medusa's walk; monsters: 24 monsters; heroes: every weapon pose of heroes a1 / c3, throwing, zapping, the rust
# effect, the dragon's melee / fire, and newer griffin, ice monster, phantom, jabberwock and aquator strips;
# hero_actions: the medusa's idle / miss / light / gaze, brighter bat strips, the dragon's far wing, and the body
# actions, hurt, death and overlay effects of heroes a1 / c3.
# hero_actions.py also has the tables OVERLAY32 / HOLD32 / TRIGGER32 (and MON_TRIGGER32), not read here: they only
# describe the triggers as data; the actual trigger logic is in frontend/animevents.py (HERO_ACTS etc.) and
# frontend/anim.py build()
MODULES = ("dragon_medusa", "monsters", "heroes", "hero_actions")
_loaded: list = []


def load_all(force: bool = False) -> list:
    """Merge the registrations of every module in MODULES into animdata's tables (only once). Returns the
    registered keys."""
    if _loaded and not force:
        return _loaded
    out = []
    for name in MODULES:
        m = importlib.import_module(__name__ + "." + name)
        out += animdata.register(getattr(m, "SHEETS32", {}), getattr(m, "SEQS32", {}), getattr(m, "KEYS32", None),
                                 getattr(m, "UNITS32", None), getattr(m, "STATES32", None),
                                 getattr(m, "CARRY32", None), getattr(m, "TARGET_FX32", None))
    _loaded[:] = out
    return _loaded
