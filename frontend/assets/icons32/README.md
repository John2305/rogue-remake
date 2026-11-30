# frontend/assets/icons32/: 32x32 icons

Item, trap and button icons, 32x32 each. They are used for items on the floor, thrown items in flight, the equipment
bar, pack cells, the pack list, the item popup, the discoveries list and buttons (`frontend/assets.py Icons32`,
`Renderer.icon()`, `World32.item_img()`).

| File | Content |
|---|---|
| `icons32.png` + `icons32.json` | 156 icons, 16 per row: every item kind (`item_potion`, `kw_mace`, `ka_chain_mail`, `kp_amber`, `kr_agate`, `ks_oaken`, `km_iron`, ...; the names are listed in `frontend/itemicons.py`) and rusty armor `ka_<kind>_rust1` / `_rust2` / `_rust3` (leather armor never rusts). `armor_rust` in the JSON maps each armor to its rusty icons. |
| `icons32_traps_ui.png` + `icons32_traps_ui.json` | 20 icons, 10 per row: traps (`trap` for an unknown kind, `trap_door`, `trap_arrow`, `trap_sleep`, `trap_bear`, `trap_telep`, `trap_dart`, `trap_rust`, `trap_myst`), generic icons for items never picked up (`gen_potion`, `gen_scroll`, `gen_ring`, `gen_stick`, `gen_weapon`, `gen_armor`), button icons (`btn_search`, `btn_up`, `btn_down`, `btn_rest`), and a redrawn clear potion `kp_clear`. |
| `icons32_overrides.png` + `icons32_overrides.json` | 4 icons that replace earlier ones of the same name: `trap_arrow`, `trap_dart`, `trap_rust`, `gen_potion` (a bottle in a sack). |

The sheets are loaded in the order above; an icon in a later sheet replaces the one with the same name in an earlier
sheet (`replaces` in the JSON lists them). The "only remembered" look of an icon (darker, half desaturated) is
computed when it is loaded. `frontend/artcheck.py` checks that all 175 names are present.

The icons are original pixel art made for this project and are released with the rest of the project under the
3-clause BSD license (see [`LICENSE`](../../../LICENSE)).
