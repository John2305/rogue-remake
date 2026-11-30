# frontend/assets/world32/: 32x32 environment tiles and light

The tiles and light pieces the map is drawn with (`frontend/world32.py`, `Art32`): four-facade walls with their
shadows, doors, stairs, a checkerboard floor with chips and cracks, corridors, remembered cells, torches, the
lantern, and the light orb of the wand of light.

| File | Content |
|---|---|
| `env32_lit.png` `env32_mem.png` `env32_dim.png` `env32_warm.png` `env32_orb.png` | environment tile sheets (32 per cell, 16 tiles per row) in five lighting states: lit room / remembered / dark base colour / warm lantern light / the cold light of a wand of light |
| `env32.json` | the order of tile names: `floor_r_c`, `corr_r_c`, walls `N S W E NW NE SW SE flat` + `_r_c`, doors `Nd Sd Wd Ed` + `_r_c` (r, c = row % 4, column % 4: brick joints, chips and cracks vary with position and neighbouring tiles join up), `stairs` (drawn over the floor), `torch` (the torch holder, drawn over an upper wall) |
| `env32_doors.png` + `env32_doors.json` | doors whose direction cannot be told yet (the walls beside them not seen): one row each for `door_flat` (horizontal) and `door_vflat` (vertical), one column per lighting state (lit mem dim warm orb) |
| `fx32_edges.png` | wall shadows cast on the floor (9 pixels at the top, 6 left, 3 right, 3 bottom) and the dark edge of corridors next to blank cells: black with opacity |
| `fx32_flames.png` | 3 flame frames + one still frame for remembered rooms |
| `fx32_glow_wall.png` `fx32_glow_floor.png` `fx32_glow_orb.png` | additive glows, 3 levels each: torchlight on the wall, on the floor, the floor under a light orb |
| `fx32_orb.png` | 3 phases of the light orb + the small ball in flight (24x24, centre at 12, 12) |
| `fx32_lantern.png` | the lantern mask, 224x224: white, opacity in 5 steps with a dithered band between steps |
| `fx32_shadows.png` | 7 shadows under units: s m l xl fly flyl item |
| `fx32_markers.png` | cell markers: the ring under the hero, the ring under monsters, the four yellow corners of big creatures |
| `fx32_marks.png` + `fx32_marks.json` | marks popping up above heads: the small question mark of searching and two exclamation marks (16x16 each) |
| `fx32.json` | name and size of every piece in the `fx32_*` sheets above |

Walls, floor and corridors come in 16 variants each by (row % 4, column % 4). Wall shadows and the dark edges of
corridors are separate images that the game lays over a cell according to the neighbouring cells on screen. A
vertical wall whose direction cannot be told uses the flat-topped wall `flat` turned 90 degrees when loaded.
`frontend/artcheck.py` checks that all five lighting states and every name are present.

The tiles are original pixel art made for this project and are released with the rest of the project under the
3-clause BSD license (see [`LICENSE`](../../../LICENSE)).
