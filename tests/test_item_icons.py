"""Kind icons in the pack / equipment bar."""

import unittest

from core import tables
from core.debug_start import DEBUG_ONLY_new_game_at_depth
from frontend.itemicons import CHAR_ICONS, KIND_ICONS, icon_name, kind_key


def _meta():
    """The name tables live in itemicons.py."""
    names = {n for d in KIND_ICONS.values() for n in d.values()} | set(CHAR_ICONS.values())
    return {"kinds": KIND_ICONS, "chars": CHAR_ICONS, "names": sorted(names)}


class ItemIconTest(unittest.TestCase):
    def test_every_kind_and_appearance_has_a_tile(self):
        meta = _meta()
        kinds, names = meta["kinds"], set(meta["names"])
        want = {
            "weapon": [w[0] for w in tables.WEAP_INFO if w[0]],
            "armor": [a[0] for a in tables.ARM_INFO],
            "color": list(tables.RAINBOW),
            "stone": [s[0] for s in tables.STONES],
            "wood": list(tables.WOOD),
            "metal": list(tables.METAL),
        }
        for cat, lst in want.items():
            for name in lst:
                self.assertIn(name, kinds[cat], (cat, name))
                self.assertIn(kinds[cat][name], names)
            # one different tile per look within a type
            self.assertEqual(len({kinds[cat][n] for n in lst}), len(lst), cat)

    def test_map_tiles_unchanged(self):
        # the map still uses the generic tile of the type character
        chars = _meta()["chars"]
        for ch, name in ((")", "item_weapon"), ("!", "item_potion"), ("=", "item_ring"),
                         ("/", "item_stick"), ("]", "item_armor")):
            self.assertEqual(chars[ch], name)

    def test_inventory_uses_specific_tiles(self):
        meta = _meta()
        for seed in (3, 11):
            g = DEBUG_ONLY_new_game_at_depth(seed, 4, kit=True)
            inv = g.view().inventory
            self.assertTrue(inv)
            for l in inv:
                name = icon_name(l, meta["kinds"], meta["chars"])
                self.assertIsNotNone(name, l.name)
                if l.type_char in ")]!=/":
                    self.assertIsNotNone(kind_key(l), l.name)
                    self.assertNotEqual(name, meta["chars"][l.type_char], l.name)


if __name__ == "__main__":
    unittest.main()
