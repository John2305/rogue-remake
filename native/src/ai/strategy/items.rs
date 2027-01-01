//! Inventory, equipment and survival decisions, using only the player's observations.
use super::turn::Strategy;
use crate::ai::act::use_info;
use crate::ai::{
    act::{Decision, Goal, GoalPart, Intent, Thought},
    knowledge::{self as k, DuelOptions, Fighter},
    model::{FloorItem, Mon, PackItem, World},
    nav::{self, Pos, Tree, idx},
    value::Value,
};
use std::collections::{BTreeMap, BTreeSet, HashSet};
macro_rules! fields { ($($k:literal => $v:expr),* $(,)?) => {Value::fields([$(($k,Value::from($v))),*])}; }
macro_rules! th { ($id:expr $(,$k:literal => $v:expr)* $(,)?)=>{Thought{id:($id).into(),args:fields!($($k=>$v),*)}};}
trait Part {
    fn part(self) -> GoalPart;
}
impl Part for &str {
    fn part(self) -> GoalPart {
        GoalPart::Text(self.into())
    }
}
impl Part for char {
    fn part(self) -> GoalPart {
        GoalPart::Text(self.to_string())
    }
}
impl Part for i32 {
    fn part(self) -> GoalPart {
        GoalPart::Number(self)
    }
}
impl Part for usize {
    fn part(self) -> GoalPart {
        GoalPart::Number(self as i32)
    }
}
impl Part for Pos {
    fn part(self) -> GoalPart {
        GoalPart::Position(self)
    }
}
macro_rules! goal { ($($v:expr),+)=>{Goal(vec![$(($v).part()),+])}; }
mod equip;
mod lastditch;
mod loot;
mod potions;
mod rescue;
mod rings;
mod scrolls;
mod trial;
mod veil;
pub use lastditch::{Tool, drain_group, ray_target};
pub use trial::identify_pick;
/// What an unknown thing is called on the screen.
pub(super) fn look(i: &PackItem) -> &str {
    trial::appearance(i)
}
pub(super) fn dec(
    intent: Intent,
    thought: Thought,
    goal: Goal,
    progress: bool,
    rule: &str,
    info: Option<Value>,
) -> Decision {
    Decision {
        intent,
        thought,
        goal: Some(goal),
        progress,
        rule: rule.into(),
        info,
    }
}
fn visible_name(cls: char, which: Option<i32>) -> &'static str {
    let s = k::kind_name(cls, which);
    if s == "?" || !"!?)]".contains(cls) {
        "object"
    } else {
        s
    }
}
pub fn item_arg(cls: char, which: Option<i32>) -> String {
    if which.is_none() && "!?=/)]".contains(cls) {
        cls.to_string()
    } else {
        format!("{cls}{}", visible_name(cls, which))
    }
}
fn item(i: &PackItem) -> String {
    item_arg(i.cls, i.which)
}
fn glyph(m: &Mon) -> char {
    m.kind.unwrap_or(m.letter)
}
pub(super) fn find<'a>(w: &'a World, cls: char, which: &[i32]) -> Option<&'a PackItem> {
    w.pack.iter().find(|i| {
        i.cls == cls
            && i.count > 0
            && (which.is_empty() || i.which.is_some_and(|n| which.contains(&n)))
    })
}
fn count(w: &World, cls: char, which: &[i32]) -> i32 {
    w.pack
        .iter()
        .filter(|i| i.cls == cls && i.which.is_some_and(|n| which.contains(&n)))
        .map(|i| i.count)
        .sum()
}
fn safe(w: &World, tree: &Tree, radius: i32, targeting: bool) -> bool {
    !w.monsters.iter().any(|m| {
        m.awake != Some(false)
            && (!targeting || m.targets_me != Some(false))
            && tree.dist_to(idx(m.pos)).unwrap_or(99) <= radius
    })
}
fn vflag(v: &Value, key: &str) -> bool {
    v.get(key).and_then(Value::as_bool).unwrap_or(false)
}
/// Why the armour is off, or about to change.
#[derive(Clone, Copy, PartialEq)]
pub enum ArmorPlan {
    Rust,
    Swap,
}
#[derive(Clone)]
pub struct State {
    pub depth: Option<i32>,
    pub scare_cell: Option<usize>,
    pub scare_since: i32,
    pub dropped_scare: BTreeSet<usize>,
    pub armor_plan: Option<ArmorPlan>,
    // Optional short window after taking off a good unprotected suit.
    // A spent window stays spent until the next floor.
    pub rust_off: BTreeMap<i32, i32>,
    pub pending_thought: Option<String>,
    pub nap_goal: Option<usize>,
    pub min_p1: f64,
    pub wand_scale: f64,
    pub stay: bool,
    pub allow: Option<BTreeSet<String>>,
    pub entry: Option<String>,
    pub unreach: Vec<(i32, FloorItem)>,
    pub trial: trial::TrialState,
}
impl Default for State {
    fn default() -> Self {
        Self {
            depth: None,
            scare_cell: None,
            scare_since: 0,
            dropped_scare: Default::default(),
            armor_plan: None,
            rust_off: Default::default(),
            pending_thought: None,
            nap_goal: None,
            min_p1: 0.,
            wand_scale: 1.,
            stay: false,
            allow: None,
            entry: None,
            unreach: vec![],
            trial: Default::default(),
        }
    }
}
impl Strategy {
    pub(in crate::ai::strategy) fn drop_refused(&self, w: &World) -> bool {
        None == Some(idx(w.me.pos))
    }

    pub(in crate::ai::strategy) fn can_drop_here(&self, w: &World) -> bool {
        let i = idx(w.me.pos);
        !self.drop_refused(w)
            && !w.map.trap.contains_key(&i)
            && w.stairs != Some(w.me.pos)
            && ".#".contains(w.map.pch[i])
    }

    pub fn items_tick(&mut self, w: &World) {
        self.items.unreach.clear();
        if self.items.depth != Some(w.depth) {
            self.items.depth = Some(w.depth);
            self.items.scare_cell = None;
            self.items.dropped_scare.clear();
            self.items.nap_goal = None;
            self.items.rust_off.clear();
        }
        self.items_trial_tick(w);
    }
    pub fn items_avoid_cells(&self, w: &World) -> HashSet<usize> {
        self.items
            .dropped_scare
            .iter()
            .copied()
            .filter(|i| *i != idx(w.me.pos))
            .collect()
    }
    pub fn items_fighter(&self, w: &World, mut f: Fighter) -> Fighter {
        if w.me.rust_safe == Some(true) {
            f.rustable = false;
        }
        f
    }
    pub fn items_melee_weapon<'w>(&self, w: &'w World) -> Option<&'w PackItem> {
        self.rank_weapon(w, true)
    }
    pub fn items_hunt_allow(&self, w: &World, m: &Mon) -> bool {
        glyph(m) == 'A' && self.rust_huntable(w, m)
    }
    pub fn items_hunt_fighter(&self, w: &World, m: &Mon, mut f: Fighter) -> Fighter {
        if self.items_hunt_allow(w, m) {
            f.rustable = false;
        }
        f
    }
    pub fn items_fetch_thought(&self, i: &FloorItem, n: usize) -> Thought {
        th!("get.item","it"=>item_arg(i.cls,i.which),"n"=>n)
    }
    pub fn items_block_teleport(&mut self, w: &World, m: &Mon) -> Option<Decision> {
        let it = find(w, '?', &[k::S_TELEP])?;
        let info = use_info("read", k::kind_name('?', it.which));
        Some(dec(
            Intent::Read(it.letter),
            th!("block.teleport","m"=>m.kind),
            goal!("blocker", m.ident),
            true,
            "blocker",
            Some(info),
        ))
    }
    pub fn items_upkeep(&mut self, w: &World, t: &Tree) -> Option<Decision> {
        if !safe(w, t, self.params.safe_radius, true) {
            return None;
        }
        if let Some(d) = self.equip_upkeep(w, t) {
            return Some(d);
        }
        if let Some(d) = self.items_ring_upkeep(w) {
            return Some(d);
        }
        if let Some(d) = self.scroll_upkeep(w) {
            return Some(d);
        }
        if let Some(d) = self.potion_upkeep(w) {
            return Some(d);
        }
        if let Some(d) = self.nap(w, t) {
            return Some(d);
        }
        self.trial_upkeep(w).or_else(|| None)
    }
    pub fn items_before_descend(&mut self, w: &World) -> Option<Decision> {
        if let Some(d) = self.wear_back(w, true) {
            return Some(d);
        }
        self.trial_at_stairs(w)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::rc::Rc;

    #[test]
    fn an_item_is_only_dropped_on_plain_floor() {
        let s = Strategy::new();
        let mut w = World {
            depth: 17,
            ..World::default()
        };
        w.me.pos = (6, 6);
        assert!(!s.can_drop_here(&w));
        Rc::make_mut(&mut w.map).pch[idx((6, 6))] = '.';
        assert!(s.can_drop_here(&w));
        let mut trap = w.clone();
        Rc::make_mut(&mut trap.map).set_trap(idx((6, 6)), Some(k::T_SLEEP));
        assert!(!s.can_drop_here(&trap));
        w.stairs = Some(w.me.pos);
        assert!(!s.can_drop_here(&w));
    }
}
