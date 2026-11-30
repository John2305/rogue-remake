"""The codex: six groups of checks.

1. Every id in the unique-message table exists in core/msgcat.py; every kind name exists in core's tables; shared
   messages are not in the table.
2. Using core's internal interface (allowed in tests, not in the frontend), every potion / scroll / wand is made and
   used once: kinds the game identifies itself have names in discoveries; kinds it does not identify but the table
   lists produce the expected ids; the shared lines really come from two / three kinds; the three "visible change"
   cases are recognised by the rules.
3. Unlocking: no monsters unlock while hallucinating; nothing unlocks while watching or while loading rebuilds state;
   "unlock all" does not rewrite the records.
4. Display names: a unique message before unlocking does not change the name; after unlocking it does; the text in the
   message area, message log and game log stays verbatim.
5. Playing the same keys with the codex opened / closed and display names changed in between leaves the recording and
   the state hash unchanged.
6. Both language packs are complete, every character is in the font, and every proper name is in the glossary.
"""

import os
import sys
import unittest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

from core import MESSAGE_CATALOG, tables  # noqa: E402
from core.const import (ARMOR, POTION, RING, SCROLL, STICK, ISHALU, R_ADDSTR, WEAPON)  # noqa: E402
from frontend import codex as C  # noqa: E402
from frontend.usage import UseTracker  # noqa: E402
from test_items import empty_game, give, put_monster, free_dir  # noqa: E402

ESC = "\x1b"
POT_NAMES = [o.name for o in tables.POT_INFO]
SCR_NAMES = [o.name for o in tables.SCR_INFO]
RING_NAMES = [o.name for o in tables.RING_INFO]
WS_NAMES = [o.name for o in tables.WS_INFO]
CORE_NAMES = {"potion": POT_NAMES, "scroll": SCR_NAMES, "ring": RING_NAMES, "stick": WS_NAMES,
              "weapon": [o.name for o in tables.WEAP_INFO if o.name], "armor": [o.name for o in tables.ARM_INFO]}


def ids_of(res) -> list:
    out = []
    for mr in getattr(res, "message_records", ()) or ():
        for p in getattr(mr, "parts", ()):
            if p.rec is not None:
                out.append(p.rec.id)
    return out


def run(game, keys) -> list:
    """Send keys, skipping naming prompts (ESC) and --More--; returns all message ids."""
    ids = []
    res = game.send(keys)
    ids += ids_of(res)
    for _ in range(5):
        if game.over or game.waiting.kind == "command":
            break
        res = game.send(ESC if game.waiting.kind == "line" else " ")
        ids += ids_of(res)
    return ids


class TableTest(unittest.TestCase):
    def test_unique_ids_exist_and_kinds_are_real(self):
        for mid, (cat, kind) in C.UNIQUE.items():
            self.assertIn(mid, MESSAGE_CATALOG, mid)
            self.assertIn(kind, CORE_NAMES[cat], (mid, kind))
        for mid in C.SHARED:
            self.assertIn(mid, MESSAGE_CATALOG)
            self.assertNotIn(mid, C.UNIQUE)
        for mid in C.STR_MSGS + C.POTION_OWN:
            self.assertIn(mid, MESSAGE_CATALOG)

    def test_entry_lists_match_core_tables(self):
        groups = dict(C.ITEM_GROUPS)
        for cat in ("potion", "scroll", "ring", "stick", "weapon", "armor"):
            self.assertEqual(sorted(groups[cat]), sorted(CORE_NAMES[cat]), cat)
        self.assertEqual(sum(len(v) for v in groups.values()), 81)
        self.assertEqual(len(C.TERRAIN), 18)
        self.assertEqual("".join(C.MONSTER_ORDER), "KEBSHIROZLCQANYFTWPXUMVGJD")
        self.assertEqual(C.page_total("monster"), 26)
        self.assertEqual(C.page_total("item"), 81)

    def test_store_roundtrip_and_bad_file(self):
        import tempfile
        import shutil
        d = tempfile.mkdtemp(prefix="rogue_codex_")
        try:
            p = os.path.join(d, "codex.json")
            s = C.CodexStore(p)
            self.assertTrue(s.unlock("potion", "healing", "known"))
            self.assertFalse(s.unlock("potion", "healing", "known"))
            self.assertFalse(s.unlock("potion", "no such", "known"))
            s.set_name("potion", "healing", "\u56de\u8840\u6c34")
            s.set_name("weapon", "mace", "x")           # weapons cannot get a display name
            s.set_name("ring", "stealth", "x")          # locked entries cannot get one
            s2 = C.CodexStore(p)
            self.assertTrue(s2.is_unlocked("potion", "healing"))
            self.assertEqual(s2.name_of("potion", "healing"), "\u56de\u8840\u6c34")
            self.assertEqual(s2.names, {"potion:healing": "\u56de\u8840\u6c34"})
            self.assertEqual(s2.new, ["potion:healing"])
            s2.set_unlock_all(True)
            self.assertTrue(s2.visible("ring", "stealth"))
            self.assertFalse(s2.is_unlocked("ring", "stealth"))      # "unlock all" does not rewrite the records
            with open(p, "w", encoding="utf-8") as f:
                f.write("{broken")
            s3 = C.CodexStore(p)
            self.assertEqual(s3.unlocked, {})
        finally:
            shutil.rmtree(d, ignore_errors=True)


# ---------------------------------------------------------------- 2. really using things through core
POT = {n: i for i, n in enumerate(POT_NAMES)}
SCR = {n: i for i, n in enumerate(SCR_NAMES)}
WS = {n: i for i, n in enumerate(WS_NAMES)}


def known(game, t, which) -> bool:
    g = game._g
    info = {POTION: g.pot_info, SCROLL: g.scr_info, STICK: g.ws_info, RING: g.ring_info}[t]
    return info[which].oi_know


def use(game, t, which, cmd, extra="", setup=None):
    g = game._g
    info = {POTION: g.pot_info, SCROLL: g.scr_info, STICK: g.ws_info}[t]
    info[which].oi_know = False
    o = give(g, t, which)
    if setup:
        setup(g)
    return run(game, cmd + o.o_packch + extra)


def clear_magic(g):
    g.lvl_obj.clear()
    for m in g.mlist:
        m.t_pack.clear()


SELF_POTIONS = {"hallucination", "poison", "gain strength", "healing", "raise level", "extra healing",
                "haste self", "blindness", "levitation", "confusion"}
SELF_SCROLLS = {"magic mapping", "sleep", "identify potion", "identify scroll", "identify weapon",
                "identify armor", "identify ring, wand or staff"}


class CorePotionTest(unittest.TestCase):
    def test_self_identifying_potions(self):
        for name in SELF_POTIONS:
            game = empty_game(7)
            use(game, POTION, POT[name], "q")
            self.assertTrue(known(game, POTION, POT[name]), name)

    def test_unique_potions_not_self(self):
        for name, mid in (("see invisible", "pot.seeinvis"), ("restore strength", "pot.restore")):
            game = empty_game(7)
            ids = use(game, POTION, POT[name], "q")
            self.assertFalse(known(game, POTION, POT[name]), name)
            self.assertIn(mid, ids)
            self.assertEqual(C.UNIQUE[mid], ("potion", name))

    def test_confusion_while_hallucinating(self):
        game = empty_game(7)
        game._g.player.t_flags |= ISHALU
        ids = use(game, POTION, POT["confusion"], "q")
        self.assertIn("pot.confuse.halu", ids)
        self.assertFalse(known(game, POTION, POT["confusion"]))

    def test_strange_feeling_is_shared(self):
        for name in ("monster detection", "magic detection"):
            game = empty_game(7)
            ids = use(game, POTION, POT[name], "q", setup=clear_magic)
            self.assertIn("pot.nothing", ids, name)
            self.assertFalse(known(game, POTION, POT[name]))

    def test_monster_detection_silent_with_monsters(self):
        game = empty_game(7)
        g = game._g
        # Put a monster far away (the hero cannot see it): after quaffing there is no message from the potion itself
        far = None
        for r in g.rooms:
            if r.r_max.x > 0 and not (r.r_pos.x <= g.hero.x < r.r_pos.x + r.r_max.x and
                                      r.r_pos.y <= g.hero.y < r.r_pos.y + r.r_max.y):
                far = (r.r_pos.y + 1, r.r_pos.x + 1)
                break
        self.assertIsNotNone(far)
        put_monster(g, "Z", *far)
        ids = use(game, POTION, POT["monster detection"], "q")
        self.assertFalse([i for i in ids if i.startswith("pot.")], ids)
        self.assertFalse(known(game, POTION, POT["monster detection"]))


class CoreScrollTest(unittest.TestCase):
    def test_self_identifying_scrolls(self):
        for name in SELF_SCROLLS:
            game = empty_game(7)
            use(game, SCROLL, SCR[name], "r", extra=ESC)
            self.assertTrue(known(game, SCROLL, SCR[name]), name)

    def test_unique_scrolls(self):
        cases = {"monster confusion": "scr.confuse", "enchant armor": "scr.enchant_armor",
                 "enchant weapon": "scr.enchant_weapon", "protect armor": "scr.protect",
                 "remove curse": "scr.remove", "scare monster": "scr.scare",
                 "aggravate monsters": "scr.aggr"}
        for name, mid in cases.items():
            game = empty_game(7)
            ids = use(game, SCROLL, SCR[name], "r")
            self.assertIn(mid, ids, name)
            self.assertFalse(known(game, SCROLL, SCR[name]), name)
            self.assertEqual(C.UNIQUE[mid], ("scroll", name))

    def test_food_detection_none(self):
        game = empty_game(7)
        ids = use(game, SCROLL, SCR["food detection"], "r", setup=lambda g: g.lvl_obj.clear())
        self.assertIn("scr.food.none", ids)
        self.assertFalse(known(game, SCROLL, SCR["food detection"]))

    def test_strange_loss_is_shared(self):
        def no_weapon(g):
            g.cur_weapon = None

        def no_armor(g):
            g.cur_armor = None
        for name, setup in (("hold monster", None), ("enchant weapon", no_weapon), ("protect armor", no_armor)):
            game = empty_game(7)
            ids = use(game, SCROLL, SCR[name], "r", setup=setup)
            self.assertIn("scr.loss", ids, name)

    def test_silent_scrolls(self):
        """Enchant armor (no armor worn), create monster (successful), teleportation: no message from the scroll itself
        after reading."""
        def no_armor(g):
            g.cur_armor = None
        for name, setup in (("enchant armor", no_armor), ("create monster", None), ("teleportation", None)):
            game = empty_game(7)
            ids = use(game, SCROLL, SCR[name], "r", setup=setup)
            self.assertFalse([i for i in ids if i.startswith("scr.")], (name, ids))


class CoreStickTest(unittest.TestCase):
    def test_drain_life_messages(self):
        game = empty_game(7)
        ids = use(game, STICK, WS["drain life"], "zh")
        self.assertIn("zap.drain.none", ids)
        game = empty_game(7)

        def weak(g):
            g.pstats.s_hpt = 1
        ids = use(game, STICK, WS["drain life"], "zh", setup=weak)
        self.assertIn("zap.drain.weak", ids)
        self.assertFalse(known(game, STICK, WS["drain life"]))


# ---------------------------------------------------------------- UseTracker confirmations (the frontend only sees the view and messages)
class TrackerTest(unittest.TestCase):
    def track(self, game, t, which, cmd, extra="", setup=None):
        g = game._g
        info = {POTION: g.pot_info, SCROLL: g.scr_info, STICK: g.ws_info, RING: g.ring_info}[t]
        info[which].oi_know = False
        o = give(g, t, which)
        if setup:
            setup(g)
        u = UseTracker()
        v = game.view()
        line = [l for l in v.inventory if l.letter == o.o_packch][0]
        res = game.send(cmd)
        chunks = [cmd]
        u.begin(game, game.view(), chunks, line, game.turn)
        keys = o.o_packch + extra
        from frontend.i18n import records
        for k in [keys] + [ESC] * 3:
            if game.waiting.kind == "command" and k == ESC:
                break
            res = game.send(k if game.waiting.kind != "line" else ESC)
            u.after_step(game, game.view(), records.step_messages(res), ids_of(res))
        return u, line

    def test_unique_message_confirms(self):
        game = empty_game(7)
        u, line = self.track(game, POTION, POT["see invisible"], "q")
        self.assertEqual(u.confirmed.get("!:" + line.appearance), "see invisible")
        self.assertIn("!:" + line.appearance, u.uses)

    def test_shared_message_does_not_confirm(self):
        game = empty_game(7)
        u, line = self.track(game, POTION, POT["magic detection"], "q", setup=clear_magic)
        self.assertEqual(u.confirmed, {})

    def test_teleport_confirms(self):
        game = empty_game(7)
        u, line = self.track(game, SCROLL, SCR["teleportation"], "r")
        # Teleported into another room the game identifies it itself (nothing to record); within the same room it is
        # confirmed by "the position changed"
        if known(game, SCROLL, SCR["teleportation"]):
            self.assertEqual(u.confirmed, {})
        else:
            self.assertEqual(u.confirmed.get("?:" + line.appearance), "teleportation")
        u2 = UseTracker()
        u2.cur = {"key": "?:x", "t": "?", "app": "x", "cmd": "r", "turn": 0, "hero": (5, 5), "mons": {},
                  "msgs": [], "ids": [], "status": (16, 4), "count": 1, "target": None}
        self.assertEqual(u2._confirm(u2.cur, game.view()), "teleportation")

    def test_create_monster_does_not_confirm(self):
        game = empty_game(7)
        u, line = self.track(game, SCROLL, SCR["create monster"], "r")
        self.assertEqual(u.confirmed, {})
        self.assertEqual(u.uses["?:" + line.appearance]["seen"], [["monster"]])

    def ring_on(self, game, o):
        from frontend.i18n import records
        u = UseTracker()
        line = [l for l in game.view().inventory if l.letter == o.o_packch][0]
        game.send("P")
        u.begin(game, game.view(), ["P"], line, game.turn)
        for k in (o.o_packch, "l"):
            if game.waiting.kind == "command":
                break
            res = game.send(k)
            u.after_step(game, game.view(), records.step_messages(res), ids_of(res))
        return u, line

    def test_strength_ring(self):
        game = empty_game(7)
        g = game._g
        g.ring_info[R_ADDSTR].oi_know = False
        o = give(g, RING, R_ADDSTR, o_arm=2)
        u, line = self.ring_on(game, o)
        self.assertEqual(u.confirmed.get("=:" + line.appearance), "add strength")
        self.assertFalse(known(game, RING, R_ADDSTR))

    def test_strength_ring_capped_not_confirmed(self):
        game = empty_game(7)
        g = game._g
        g.ring_info[R_ADDSTR].oi_know = False
        g.pstats.s_str = 31
        g.max_stats.s_str = 31
        game.send("s")                           # the status line is redrawn as 31
        self.assertEqual(game.view().status.str, 31)
        o = give(g, RING, R_ADDSTR, o_arm=2)
        u, line = self.ring_on(game, o)
        self.assertEqual(game.view().status.str, 31)
        self.assertEqual(u.confirmed, {})


# ---------------------------------------------------------------- 6. text: both packs complete, proper names in the glossary, every character in the font
def _strings(v):
    if isinstance(v, str):
        yield v
    elif isinstance(v, dict):
        for x in v.values():
            yield from _strings(x)
    elif isinstance(v, (tuple, list)):
        for x in v:
            yield from _strings(x)


PACK_NAMES = ("PAGE", "PLAY", "RULES", "MON", "ITEM", "TERRAIN", "GROUP", "LABELS", "LABELS_MON",
              "LABELS_TERRAIN", "TERRAIN_NAME", "TABLE_HEAD")
# Wordings that disagree with the glossary, and older translations since renamed: they must not appear in the codex
OFF_GLOSSARY = ("\u9489\u5934\u9524", "\u751f\u9508\u9677\u9631", "\u9677\u9631\u95e8", "\u50ac\u7720\u6c14", "\u4fdd\u62a4\u6212\u6307", "\u5b81\u8299", "\u76d4\u7532", "\u52a0\u529b\u91cf")


class TextTest(unittest.TestCase):
    def packs(self):
        from frontend.i18n import codex_en, codex_zh
        return codex_zh, codex_en

    def test_both_packs_complete(self):
        zh, en = self.packs()
        for name in PACK_NAMES:
            a, b = getattr(zh, name), getattr(en, name)
            self.assertEqual(set(a), set(b), name)
        for cat, names in C.ITEM_GROUPS:
            for p in (zh, en):
                self.assertEqual(set(p.ITEM[cat]), set(names), cat)
                for n in names:
                    t = p.ITEM[cat][n]
                    self.assertEqual(len(t), 4 if cat in C.RANDOM_CATS else 3, (cat, n))
                    self.assertTrue(all(x.strip() for x in t), (cat, n))
        for p in (zh, en):
            self.assertEqual(set(p.MON), set(C.MONSTER_ORDER))
            self.assertEqual(set(p.TERRAIN), set(C.TERRAIN))
            self.assertEqual(set(p.PLAY), set(C.PLAY_SECTIONS))
            self.assertEqual(set(p.RULES), set(C.RULE_SECTIONS))
            self.assertEqual(set(p.GROUP), set(dict(C.ITEM_GROUPS)))

    def test_placeholders_name_glossary_entries(self):
        """Names in placeholders are glossary words (the English column), and no placeholders are left after expansion."""
        from frontend import codex_text as T
        from frontend.i18n import zh as zhpack
        from frontend.traps import NAME_OF
        g = zhpack.GLOSS
        cat_of = {"p": "potion", "s": "scroll", "r": "ring", "st": "stick", "w": "weapon", "a": "armor"}
        zh, en = self.packs()
        for p in (zh, en):
            for name in PACK_NAMES:
                for s in _strings(getattr(p, name)):
                    for kind, arg in T.placeholders(s):
                        if kind in ("k", "fruit"):
                            continue
                        if kind == "m":
                            self.assertIn(arg, C.rules.MONSTERS, s)
                            self.assertIn(C.rules.MONSTERS[arg][0], g["monster"])
                        elif kind == "t":
                            self.assertIn(NAME_OF[arg], g["trap"], s)
                        else:
                            self.assertIn(arg, g[cat_of[kind]], (kind, arg))

    def test_no_off_glossary_names(self):
        zh, _en = self.packs()
        for name in PACK_NAMES:
            for s in _strings(getattr(zh, name)):
                for bad in OFF_GLOSSARY:
                    self.assertNotIn(bad, s)
                import re
                self.assertIsNone(re.search(r"(?<!\u6761)\u5e26\u7532|(?<!\u5267)\u6bd2\u836f\u6c34", s), s)

    def test_export_has_no_leftover_placeholders(self):
        import re
        from frontend import codex_text as T
        from frontend.bindings import Bindings
        from frontend.session import Session
        s = Session(bindings=Bindings({"preset": "modern"}))
        for code in ("zh", "en"):
            t = T.plain_text(s, code)
            self.assertEqual(re.findall(r"\{[a-z]+:[^}]*\}|\{fruit\}", t), [])
            self.assertNotIn("**", t)

    def test_every_char_in_font(self):
        from test_i18n_zh import _covered_chars
        ok = _covered_chars()
        zh, _en = self.packs()
        src = "".join(x for name in PACK_NAMES for x in _strings(getattr(zh, name)))
        src += "".join(_strings([zh.ARROW_THROWN, zh.LEVELS_NOTE, zh.LEVELS_RANGE, zh.LEVELS_DEEP, zh.MON_LINE,
                                 zh.KEYS_EDIT, zh.MON_NOTE, zh.ITEM_NOTE, zh.FOOD_NAME, zh.FRUIT_NAME]))
        missing = sorted(set(c for c in src if ord(c) > 0x2000 and not ok(c)))
        self.assertEqual(missing, [], "missing from the font: " + "".join(missing))

    def test_english_is_ascii(self):
        _zh, en = self.packs()
        names = PACK_NAMES + ("ARROW_THROWN", "LEVELS_NOTE", "LEVELS_RANGE", "LEVELS_DEEP", "MON_LINE", "KEYS_EDIT",
                              "MON_NOTE", "ITEM_NOTE", "FOOD_NAME", "FRUIT_NAME")
        bad = [s for n in names for s in _strings(getattr(en, n))
               if any(ord(c) > 126 or (ord(c) < 32 and c != chr(10)) for c in s)]
        self.assertEqual(bad, [])

    def test_rule_tables_match_core(self):
        from frontend import rules
        for i, m in enumerate(tables.MONSTERS):
            self.assertEqual(rules.MONSTER_EXP[chr(65 + i)], m.exp)
        for i, a in enumerate(tables.ARM_INFO):
            self.assertEqual(rules.ARMOR_VALUE[a.name], 10 - tables.A_CLASS[i])


# ---------------------------------------------------------------- 3. unlocking (in a real Session)
class SessionUnlockTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        from frontend.i18n import set_language
        set_language("en")
        self.dir = tempfile.mkdtemp(prefix="rogue_codex_s_")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.dir, ignore_errors=True)

    def session(self, seed=5):
        from frontend.bindings import Bindings
        from frontend.saves import SaveStore
        from frontend.session import Session
        s = Session(SaveStore(os.path.join(self.dir, "saves")), seed_fn=lambda: seed,
                    bindings=Bindings({"preset": "original"}))
        s.prefs["hints"] = False
        s.press("\r")
        return s

    def test_starting_kit_unlocked_on_first_step(self):
        s = self.session()
        u = s.codex.unlocked
        self.assertEqual(set(u["weapon"]), {"mace", "short bow", "arrow"})
        self.assertEqual(set(u["armor"]), {"ring mail"})
        self.assertEqual(set(u["food"]), {"food"})
        self.assertIn("weapon:mace", s.codex.new)

    def test_hallucination_blocks_monster_and_stairs(self):
        s = self.session()
        v = s.view
        rows = list(v.screen)
        rows[5] = rows[5][:10] + "H%" + rows[5][12:]
        from types import SimpleNamespace
        fake = SimpleNamespace(screen=tuple(rows), discoveries={}, inventory=(), status=v.status)
        st = C.CodexStore()
        C.observe(st, None, fake, None, halu=True)
        self.assertNotIn("monster", st.unlocked)
        self.assertNotIn("stairs", st.unlocked.get("terrain", {}))
        C.observe(st, None, fake, None, halu=False)
        self.assertIn("H", st.unlocked["monster"])
        self.assertIn("stairs", st.unlocked["terrain"])

    def test_watching_does_not_unlock(self):
        from types import SimpleNamespace
        s = self.session()
        s.codex = C.CodexStore()
        s.watch = SimpleNamespace()
        s._send("s")
        self.assertEqual(s.codex.unlocked, {})
        s.watch = None
        s._send("s")
        self.assertNotEqual(s.codex.unlocked, {})

    def test_load_only_observes_final_view(self):
        """The replay done to rebuild state when loading does not unlock anything: only the screen after loading is
        looked at, once."""
        s = self.session()
        for k in "ssss":
            s.press(k)
        self.assertIsNotNone(s.on_close())          # autosave on window close
        name = None
        from frontend.session import Session
        from frontend.saves import SaveStore
        from frontend.bindings import Bindings
        calls = []
        orig = C.observe

        def spy(*a, **k):
            calls.append(1)
            return orig(*a, **k)
        C.observe = spy
        try:
            s2 = Session(SaveStore(os.path.join(self.dir, "saves")), bindings=Bindings({"preset": "original"}))
            saves = s2.store.list()
            self.assertTrue(saves, name)
            s2.load(saves[0])
        finally:
            C.observe = orig
        self.assertEqual(len(calls), 1)


# ---------------------------------------------------------------- 5. opening the codex and renaming do not affect the recording
class RecordingTest(unittest.TestCase):
    def play(self, codex_noise: bool):
        from frontend.bindings import Bindings
        from frontend.session import Session
        from frontend.i18n import set_language
        set_language("zh")
        s = Session(seed_fn=lambda: 9, bindings=Bindings({"preset": "modern"}))
        s.prefs["hints"] = False
        s.press("\r")
        s.codex.unlock_all = True
        for i, k in enumerate("ssssssss"):
            if codex_noise and i % 3 == 0:
                s.trigger("f1")
                for t in ("tab", "down", "down", "enter", "text:\u56de\u8840\u6c34", "enter", "right", "esc"):
                    s.trigger(t)
            s.press(k)
        set_language("en")
        return s

    def test_codex_does_not_touch_recording(self):
        a, b = self.play(False), self.play(True)
        self.assertEqual(a.game.recording.chunks, b.game.recording.chunks)
        self.assertEqual(a.game.state_digest(), b.game.state_digest())
        self.assertEqual(b.ui, [])


# ---------------------------------------------------------------- 4. display names: the same name in six places, messages verbatim
class ShownNameTest(unittest.TestCase):
    """The six places a name appears (equipment bar, item popup, the original i list, the "use" list, item menu titles,
    discoveries) and the hover all use the same name; a unique message before unlocking does not change it, unlocking
    does; once a display name is given all six use it; the message area / message log stay verbatim."""

    def setUp(self):
        from frontend.i18n import set_language
        set_language("zh")

    def tearDown(self):
        from frontend.i18n import set_language
        set_language("en")

    def session(self):
        from core.const import P_SEEINVIS
        from frontend.bindings import Bindings
        from frontend.session import Session
        s = Session(seed_fn=lambda: 5, bindings=Bindings({"preset": "original"}))
        s.prefs["hints"] = False
        s.press("\r")
        g = s.game._g
        g.pot_info[P_SEEINVIS].oi_know = False
        g.ring_info[R_ADDSTR].oi_know = False
        self.pot = give(g, POTION, P_SEEINVIS, count=3)
        self.ring = give(g, RING, R_ADDSTR, o_arm=2)
        s.view = s.game.view()
        return s

    def drawn_texts(self, s):
        """Draw a frame and collect all text drawn."""
        import pygame
        from frontend.assets import CJKFont, Font
        from frontend.render import Renderer
        from frontend.layout import W, H
        pygame.display.init()
        if pygame.display.get_surface() is None:
            pygame.display.set_mode((1, 1))
        seen = []
        olds = (Font.draw, CJKFont.draw)

        def rec(orig):
            def f(self, surf, text, *a, **k):
                seen.append(text)
                return orig(self, surf, text, *a, **k)
            return f
        Font.draw, CJKFont.draw = rec(olds[0]), rec(olds[1])
        try:
            r = Renderer()
            r.draw(pygame.Surface((W, H)), s)
        finally:
            Font.draw, CJKFont.draw = olds
        return seen

    def places(self, s, line):
        """The name of this item (without its letter) in the six places + the hover."""
        from frontend.i18n import text
        out = {}
        out["tip"] = text(s.shown_name(line)) if not s.item_tip(line.letter) else (
            s.item_tip(line.letter)[0] if isinstance(s.item_tip(line.letter)[0], str) else text(s.item_tip(line.letter)[0]))
        s.open_use_picker()
        out["use"] = text(next(it.label for it in s.ui[-1].items if it.action == ("use", line.letter)))[3:]
        s.ui.pop()
        s.open_item_menu(line.letter)
        out["menu"] = text(s.ui[-1].items[0].label)[3:]
        s.ui.pop()
        rows = [e for e in s.disc_entries(0) if e["key"] == line.type_char + ":" + line.appearance]
        out["disc"] = text(rows[0]["msg"]) if rows else None
        return out

    def test_six_places_follow_codex(self):
        from frontend.i18n import text
        s = self.session()
        letter = self.pot.o_packch
        s.press("q")
        s.press(letter)                                  # quaff one: "this potion tastes like ... juice" belongs to see invisible only
        line = s.inv_line(letter)
        key = "!:" + line.appearance
        self.assertEqual(s.usage.confirmed.get(key), "see invisible")
        self.assertFalse(s.codex.is_unlocked("potion", "see invisible"))   # confirmed only by a message: not unlocked
        orig = text(s.shown_name(line))
        self.assertNotIn("\u8bc6\u9690", orig)                                     # not unlocked: not identified for the player
        msgs0 = [text(m) for m in s.msglog]
        s.codex.unlock("potion", "see invisible", "known")
        p = self.places(s, line)
        self.assertIn("\u8bc6\u9690\u836f\u6c34", p["tip"])
        disc = p.pop("disc")                                   # discoveries list kinds, without a count
        self.assertEqual(len(set(p.values())), 1, p)
        self.assertIn(disc, p["tip"])
        # the item popup and the original i list (text drawn)
        s.press("q")
        drawn = self.drawn_texts(s)
        self.assertTrue(any(p["tip"] in t for t in drawn), drawn)
        s.press("\x1b")
        s.press("i")
        drawn = self.drawn_texts(s)
        self.assertTrue(any(p["tip"] in t for t in drawn), drawn)
        s.press(" ")
        # With a display name all six places use it; the colour and count in brackets stay
        s.codex.set_name("potion", "see invisible", "\u770b\u9690\u5f62\u6c34")
        p = self.places(s, line)
        self.assertTrue(p.pop("disc").startswith("\u770b\u9690\u5f62\u6c34\uff08"))
        self.assertEqual(len(set(p.values())), 1, p)
        self.assertTrue(p["tip"].startswith("2 \u74f6\u770b\u9690\u5f62\u6c34\uff08"), p)
        # the second line of the hover gives the name in the game
        tip = s.item_tip(letter)
        self.assertEqual(tip[1][0], "tip.orig")
        # the message log stays verbatim
        self.assertEqual([text(m) for m in s.msglog][:len(msgs0)], msgs0)
        # as is while watching
        from types import SimpleNamespace
        s.watch = SimpleNamespace()
        self.assertEqual(text(s.shown_name(line)), orig)
        s.watch = None

    def test_equipment_bar_strength_ring(self):
        from frontend.i18n import text
        s = self.session()
        letter = self.ring.o_packch
        for k in ("P", letter, "l"):
            if s.game.waiting.kind == "command" and k != "P":
                break
            s.press(k)
        line = s.inv_line(letter)
        self.assertEqual(s.usage.confirmed.get("=:" + line.appearance), "add strength")
        s.codex.unlock_all = True
        eq = text(s.shown_equip(line))
        self.assertIn("\u529b\u91cf\u6212\u6307", eq)
        drawn = self.drawn_texts(s)
        self.assertTrue(any(eq in t for t in drawn), drawn)
        p = self.places(s, line)
        self.assertTrue(all(eq in v for v in p.values()), (eq, p))     # the other places add "(on left hand)"


class OldNotesTest(unittest.TestCase):
    def test_old_disp_merged_into_note(self):
        """Older saves (side-file version 2): the per-game display name is merged into the start of the note, so nothing
        the player wrote is lost."""
        import json
        from frontend.notes import Notes
        d = {"version": 2, "notes": {
            "!:red": {"t": "!", "app": "red", "kind": "potion", "disp": "\u56de\u8840", "text": "\u597d\u559d"},
            "?:abc": {"t": "?", "app": "abc", "kind": "scroll", "disp": "\u4f20\u9001\uff1f"}}}
        n = Notes.from_json(json.dumps(d))
        self.assertEqual(n.get("!:red"), "\u56de\u8840\uff1a\u597d\u559d")
        self.assertEqual(n.get("?:abc"), "\u4f20\u9001\uff1f")
        self.assertEqual(json.loads(n.to_json())["version"], 3)
        self.assertNotIn("disp", n.items["!:red"])


class TooltipOverPanelTest(unittest.TestCase):
    def test_no_item_tooltip_over_codex(self):
        """With the mouse resting on a pack cell, F1 opens the codex: the pack's popup is not drawn over the codex."""
        from frontend.bindings import Bindings
        from frontend.session import Session
        s = Session(seed_fn=lambda: 5, bindings=Bindings({"preset": "modern"}))
        s.press("\r")
        cell = s.bottom().cells["a"]
        s.motion(cell[0] + 5, cell[1] + 5)
        self.assertTrue(s.tooltips())
        s.trigger("f1")
        self.assertEqual(s.ui[-1].kind, "codex")
        self.assertEqual(s.tooltips(), [])


if __name__ == "__main__":
    unittest.main()
