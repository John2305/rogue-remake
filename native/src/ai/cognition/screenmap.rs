//! The map as remembered from the screen: ground, doors, stairs, traps and items.
use super::map::{LevelMap, Rooms, in_level, neighbours, slot_box, slot_of};
use crate::ai::knowledge as k;
use crate::ai::model::{FloorItem, World};
use crate::ai::nav::{CELLS, Pos, W, chebyshev, idx, pos};
use crate::ai::senses::{Acc, PublicView};
use crate::ai::value::Value;
use crate::messages::{MessageRecord, Part, Record, Tag, Value as Arg};
use std::collections::{BTreeMap, BTreeSet};
use std::rc::Rc;
mod memory;
pub use memory::rooms_on_screen;

pub const MOVES: [(char, Pos); 8] = [
    ('h', (0, -1)),
    ('j', (1, 0)),
    ('k', (-1, 0)),
    ('l', (0, 1)),
    ('y', (-1, -1)),
    ('u', (-1, 1)),
    ('b', (1, -1)),
    ('n', (1, 1)),
];
pub fn direction(keys: &str) -> Option<Pos> {
    MOVES
        .iter()
        .find(|(c, _)| keys.len() == 1 && keys.as_bytes()[0] == *c as u8)
        .map(|(_, p)| *p)
}
pub fn public_message_id(part: &Part) -> Option<&'static str> {
    let Tag::Structured(r) = &part.tag else {
        return None;
    };
    Some(
        if r.id == "bolt.dragon" && part.text.eq_ignore_ascii_case("the flame bounces") {
            "bolt.bounce"
        } else {
            r.id
        },
    )
}
pub fn msg_recs(messages: &[MessageRecord]) -> Vec<Record> {
    messages
        .iter()
        .flat_map(|m| &m.parts)
        .filter_map(|part| {
            let Tag::Structured(r) = &part.tag else {
                return None;
            };
            Some(match r.id {
                "scr.hold" => Record::new(r.id).arg(
                    "minimum",
                    match part.text.to_ascii_lowercase().as_str() {
                        "the monster freezes" => 1,
                        "the monsters around you freeze" => 2,
                        _ => 0,
                    },
                ),
                "hit" | "miss"
                    if part.text.eq_ignore_ascii_case("you hit")
                        || part.text.eq_ignore_ascii_case("you miss") =>
                {
                    Record::new(r.id)
                        .arg("er", Arg::None)
                        .arg("ee", Record::new(""))
                }
                "bolt.dragon" if public_message_id(part) == Some("bolt.bounce") => {
                    Record::new("bolt.bounce").arg("name", "flame")
                }
                _ => r.clone(),
            })
        })
        .collect()
}
pub fn arg<'a>(rec: &'a Record, name: &str) -> Option<&'a Arg> {
    rec.args.iter().find(|(k, _)| *k == name).map(|(_, v)| v)
}
pub fn sub<'a>(rec: &'a Record, name: &str) -> Option<&'a Record> {
    match arg(rec, name) {
        Some(Arg::Record(r)) => Some(r),
        _ => None,
    }
}
pub fn arg_text<'a>(rec: &'a Record, name: &str) -> Option<&'a str> {
    match arg(rec, name) {
        Some(Arg::Text(s)) => Some(s),
        _ => None,
    }
}
pub fn mon_name(rec: Option<&Record>) -> Option<&str> {
    let r = rec?;
    arg_text(r, "name").or_else(|| arg_text(sub(r, "name")?, "s"))
}
pub fn push_value(data: &mut Value, key: &str, value: Value) {
    let mut a = data
        .get(key)
        .and_then(Value::as_array)
        .unwrap_or(&[])
        .to_vec();
    a.push(value);
    data.set(key, a);
}
fn empty_floor(p: Pos, cls: char) -> FloorItem {
    FloorItem {
        pos: p,
        cls,
        which: None,
        count: 1,
        hplus: None,
        dplus: None,
        arm: None,
        cursed: None,
        found: None,
        known: None,
        dmg: None,
    }
}
pub fn seen(mask: &[bool], p: Pos) -> bool {
    in_level(p) && mask.get(idx(p)) == Some(&true)
}

#[derive(Debug, Clone)]
pub struct ScreenMap {
    pub map: Rc<LevelMap>,
    pub skip_walked_mazes: bool,
    pub sweep_depth: i32,
    keys: String,
    item_order: Vec<usize>,
    rows: Vec<Vec<char>>,
    items: BTreeMap<usize, (char, i32, bool)>,
    pub stair_cands: Vec<usize>,
    trap_kind: BTreeMap<usize, i32>,
    slot_lit: BTreeMap<i32, bool>,
    mimic_cells: BTreeSet<usize>,
    prev_pos: Option<Pos>,
    prev_visible: Vec<bool>,
    no_stairs: BTreeSet<usize>,
}
impl Default for ScreenMap {
    fn default() -> Self {
        Self {
            map: Rc::new(LevelMap::new()),
            skip_walked_mazes: false,
            sweep_depth: crate::ai::config::Params::default().sweep_depth,
            keys: String::new(),
            item_order: Vec::new(),
            rows: vec![vec![]; 24],
            items: BTreeMap::new(),
            stair_cands: vec![],
            trap_kind: BTreeMap::new(),
            slot_lit: BTreeMap::new(),
            mimic_cells: BTreeSet::new(),
            prev_pos: None,
            prev_visible: vec![false; CELLS],
            no_stairs: BTreeSet::new(),
        }
    }
}
impl ScreenMap {
    pub fn new_level(&mut self) {
        *self = Self {
            skip_walked_mazes: self.skip_walked_mazes,
            sweep_depth: self.sweep_depth,
            keys: std::mem::take(&mut self.keys),
            ..Default::default()
        };
    }
    pub fn note_search(&mut self, p: Pos, n: i32) {
        Rc::make_mut(&mut self.map).credit_neighbours(p, n);
    }
    pub fn note_keys(&mut self, keys: &str, waiting: &str) {
        if waiting == "command" {
            self.keys = keys.to_owned();
        }
    }
    fn remove_item(&mut self, i: usize) -> bool {
        if self.items.remove(&i).is_none() {
            return false;
        }
        self.item_order.retain(|&j| i != j);
        true
    }
    pub fn forget(&mut self, cells: &[usize], w: &mut World) {
        for &i in cells {
            if !self.mimic_cells.insert(i) {
                continue;
            }
            self.stair_cands.retain(|&j| j != i);
            self.remove_item(i);
            let m = Rc::make_mut(&mut self.map);
            if m.known[i] != 0 && (m.ground[i] == '%' || k::ITEM_CHARS.contains(m.ground[i])) {
                m.known[i] = 0;
                m.ground[i] = ' ';
            }
            m.under_mon.insert(i);
            m.walk[i] = 1;
            m.version += 1;
            self.refresh(i);
        }
        w.items.retain(|it| !cells.contains(&idx(it.pos)));
        w.stairs = self.stair_cands.first().copied().map(pos);
        Rc::make_mut(&mut self.map).stairs_known = w.stairs.is_some();
        w.map = Rc::clone(&self.map);
    }
    pub fn finish_stairs(&mut self, w: &mut World) {
        let mut cells: Vec<_> = w
            .monsters
            .iter()
            .filter(|m| m.disguised)
            .map(|m| idx(m.pos))
            .collect();
        if w.events
            .iter()
            .any(|s| matches!(s.as_str(), "xeroc" | "xeroc.halu"))
        {
            cells.extend(
                w.monsters
                    .iter()
                    .filter(|m| {
                        m.kind.unwrap_or(m.letter) == 'X' && chebyshev(m.pos, w.me.pos) <= 1
                    })
                    .map(|m| idx(m.pos)),
            );
        }
        self.forget(&cells, w);
    }
    pub fn update(&mut self, v: &PublicView, acc: &Acc, w: &mut World) {
        let hero = w.me.pos;
        let here = idx(hero);
        let blind = w.me.blind == Some(true);
        let halluc = w.me.halluc == Some(true);
        {
            let lm = Rc::make_mut(&mut self.map);
            lm.skip_walked_mazes = self.skip_walked_mazes;
            lm.sweep_depth = self.sweep_depth;
            lm.here = Some(here);
        }
        let recs = msg_recs(&acc.message_records);
        let ids: BTreeSet<_> = recs.iter().map(|r| r.id).collect();
        self.stand(here, blind);
        if ids.contains("stairs.nodown") && self.stair_cands.contains(&here) {
            self.stair_cands.retain(|&j| j != here);
            self.no_stairs.insert(here);
            let m = Rc::make_mut(&mut self.map);
            m.ground[here] = '.';
            m.known[here] = 1;
            m.version += 1;
            self.refresh(here);
        }
        if ["pack.now", "gold.found", "pack.dust"]
            .iter()
            .any(|k| ids.contains(k))
        {
            if self.remove_item(here) {
                Rc::make_mut(&mut self.map).version += 1;
                self.refresh(here);
            }
            Rc::make_mut(&mut self.map).dropped.remove(&here);
        }
        for r in recs.iter().filter(|r| r.id == "drop.done") {
            if let Some(cls) = sub(r, "item")
                .and_then(|s| arg_text(s, "t"))
                .and_then(|s| s.chars().next())
                .filter(|&c| k::ITEM_CHARS.contains(c))
            {
                if self.items.insert(here, (cls, w.turn, false)).is_none() {
                    self.item_order.push(here);
                }
                let m = Rc::make_mut(&mut self.map);
                m.dropped.insert(here, cls);
                m.version += 1;
                self.refresh(here);
            }
        }
        if !blind {
            if !halluc && ids.contains("search.door") {
                self.covered_door(v, hero);
            }
            // A xeroc can hide real stairs. Walking off its former square
            // gives a new observation of the ground. Never trust a distant
            // redraw, a moving disguise, or a failed stair attempt.
            if !halluc
                && (w.depth >= 13 || w.amulet)
                && let Some(i) = self.prev_pos.filter(|&p| chebyshev(p, hero) == 1).map(idx)
                && self.mimic_cells.contains(&i)
                && self.map.stood[i] != 0
                && !self.no_stairs.contains(&i)
                && v.visible[i]
                && !v.standout.contains(&pos(i))
                && self.rows[i / W][i % W] == '@'
                && v.screen[i / W][i % W] == '%'
            {
                self.mimic_cells.remove(&i);
            }
            self.merge(v, hero, halluc, w.turn);
        }
        self.traps(&recs, hero, &v.screen, halluc);
        if !blind {
            self.rooms_lit(hero, &v.visible);
        }
        let m = Rc::make_mut(&mut self.map);
        m.visible.clone_from(&v.visible);
        m.seen.clone_from(&m.known);
        self.prev_pos = Some(hero);
        self.prev_visible.clone_from(&v.visible);
        m.item_order.clone_from(&self.item_order);
        m.items = self.items.iter().map(|(&i, &(c, _, _))| (i, c)).collect();
        w.items = self
            .items
            .iter()
            .map(|(&i, &(c, _, _))| empty_floor(pos(i), c))
            .collect();
        w.stairs = self.stair_cands.first().copied().map(pos);
        m.depth = w.depth;
        let (rooms, dark, sure, slots) = rooms_on_screen(m, &self.slot_lit);
        m.room_rects.clone_from(&rooms);
        m.room_sure.clone_from(&sure);
        m.room_slots.clone_from(&slots);
        w.rooms = rooms;
        w.room_dark = dark;
        w.rooms_slot = slots;
        w.map = Rc::clone(&self.map);
    }
}

#[cfg(test)]
mod door_tests {
    use super::*;
    use crate::ai::cognition::test_support::{events, frame};
    use crate::ai::nav;

    #[test]
    fn a_monster_in_a_wall_after_finding_a_door_stands_in_that_door() {
        for mode in [
            "open", "quiet", "blind", "halluc", "distant", "diagonal", "old",
        ] {
            let mut m = ScreenMap::default();
            let hero = (10, 21);
            let cell = if mode == "diagonal" {
                (9, 20)
            } else {
                (10, 20)
            };
            let i = idx(cell);
            let mut w = World {
                depth: 13,
                extra: Value::object(),
                ..Default::default()
            };
            w.me.pos = hero;
            let mut v = frame(hero);
            v.visible[i] = true;
            v.screen[i / W][i % W] = '|';
            m.update(&v, &Acc::default(), &mut w);
            assert_eq!(w.map.walk[i], 0);
            let version = w.map.version;
            v.screen[i / W][i % W] = 'T';
            v.visible[i] = mode != "distant";
            w.me.blind = Some(mode == "blind");
            w.me.halluc = Some(mode == "halluc");
            if mode == "old" {
                m.update(&v, &Acc::default(), &mut w);
            }
            m.note_keys("s", "command");
            let acc = if mode == "quiet" {
                Acc::default()
            } else {
                events(&["search.door"])
            };
            m.update(&v, &acc, &mut w);
            let open = mode == "open";
            assert_eq!(w.map.ground[i], if open { '+' } else { '|' }, "{mode}");
            let dist = nav::dist_map(w.map.nav(), idx(hero), &[], &[], true);
            assert_eq!(dist.contains(i), open, "{mode}");
            if open {
                assert!(w.map.version > version);
                v.screen[i / W][i % W] = '+';
                m.update(&v, &Acc::default(), &mut w);
                assert_eq!(w.map.pch[i], '+');
            }
        }
    }
}

#[cfg(test)]
mod map_tests {
    use super::*;
    use crate::ai::cognition::test_support::frame;

    fn memory() -> (ScreenMap, World, PublicView) {
        let mut map = ScreenMap::default();
        let mut w = World {
            depth: 1,
            extra: Value::object(),
            ..Default::default()
        };
        w.me.pos = (18, 48);
        let v = frame(w.me.pos);
        map.update(&v, &Acc::default(), &mut w);
        (map, w, v)
    }

    #[test]
    fn items_and_doors_on_the_first_map_row_are_kept() {
        let (mut map, mut w, mut v) = memory();
        v.screen[1][0] = ')';
        v.screen[1][31] = '+';
        map.update(&v, &Acc::default(), &mut w);
        assert_eq!(w.map.items.get(&W), Some(&')'));
        assert_eq!(w.map.ground[W + 31], '+');
    }
}

#[cfg(test)]
mod stairs_tests {
    use super::*;
    use crate::ai::cognition::test_support::frame;
    use crate::ai::model::Mon;

    const CELL: Pos = (11, 3);

    fn first() -> (ScreenMap, World, PublicView) {
        let mut map = ScreenMap::default();
        let mut w = World {
            depth: 15,
            extra: Value::object(),
            ..Default::default()
        };
        w.me.pos = (11, 4);
        let mut v = frame(w.me.pos);
        v.screen[11][3] = '%';
        v.visible[idx(CELL)] = true;
        map.update(&v, &Acc::default(), &mut w);
        assert_eq!(w.stairs, Some(CELL));
        (map, w, v)
    }

    #[test]
    fn a_stepped_on_disguise_needs_a_new_clear_stair_glyph_under_the_hero() {
        for variant in 0..8 {
            let (mut map, mut w, _) = first();
            let i = idx(CELL);
            map.forget(&[i], &mut w);
            assert_eq!(w.stairs, None);
            w.me.pos = CELL;
            map.update(&frame(CELL), &Acc::default(), &mut w);
            w.me.pos = if variant == 1 { (11, 12) } else { (11, 4) };
            let mut v = frame(w.me.pos);
            v.screen[11][3] = '%';
            v.visible[i] = true;
            match variant {
                2 => v.visible[i] = false,
                3 => w.me.halluc = Some(true),
                4 => w.me.blind = Some(true),
                5 => v.standout.push(CELL),
                6 => {
                    map.no_stairs.insert(i);
                }
                7 => v.screen[11][3] = '?',
                _ => (),
            }
            map.update(&v, &Acc::default(), &mut w);
            assert_eq!(w.stairs, (variant == 0).then_some(CELL));
            assert_eq!(map.mimic_cells.contains(&i), variant != 0);
        }
    }

    #[test]
    fn a_xeroc_seen_through_leaves_no_stairs_behind() {
        for disguised in [true, false] {
            let (mut map, mut w, _) = first();
            // Either the monster list marks the disguise, or the game says that one was pulled
            // off and an X stands beside the hero.
            w.monsters = vec![Mon {
                letter: 'X',
                pos: CELL,
                disguised,
                ..Default::default()
            }];
            map.finish_stairs(&mut w);
            assert_eq!(w.stairs, (!disguised).then_some(CELL));
            w.events = vec!["xeroc".into()];
            map.finish_stairs(&mut w);
            assert_eq!(w.stairs, None);
            assert!(!w.map.stairs_known);
            assert_ne!(w.map.ground[idx(CELL)], '%');
            assert_ne!(w.map.walk[idx(CELL)], 0);
        }
    }

    #[test]
    fn cover_and_unreliable_redraws_do_not_remove_real_stairs() {
        let (mut map, mut w, mut v) = first();
        for (glyph, visible, halluc, blind) in [
            ('A', true, false, false),
            (' ', true, false, false),
            ('.', false, false, false),
            ('X', true, true, false),
            ('.', true, false, true),
        ] {
            v.screen[11][3] = glyph;
            v.visible[idx(CELL)] = visible;
            w.me.halluc = Some(halluc);
            w.me.blind = Some(blind);
            map.update(&v, &Acc::default(), &mut w);
            assert_eq!(w.stairs, Some(CELL));
        }
    }
}
