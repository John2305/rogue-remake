//! What the rules remember from turn to turn, and the helpers they share.
use super::{commitment, deep, explore, ice, items, kit, press_on, stair, still, tether, unseen};
use crate::ai::act::{Decision, Goal, GoalPart, Intent, Thought};
use crate::ai::config::Params;
use crate::ai::knowledge::{self as k, Duel, DuelOptions, Fighter, Foe};
use crate::ai::model::{FloorItem, Mon, PackItem, World};
use crate::ai::nav::{self, Pos, Traps, Tree, idx, pos};
use crate::ai::value::Value;
use std::collections::{BTreeMap, HashMap, HashSet};

macro_rules! choose {
    ($expr:expr) => {
        if let Some(decision) = $expr {
            return decision;
        }
    };
}
macro_rules! offer {
    ($expr:expr) => {
        if let Some(decision) = $expr {
            return Some(decision);
        }
    };
}
mod blocker;
mod combat;
mod decide;
mod descend;
mod encounter;
mod escape;
mod fetch;
mod heal;
mod meal;
mod peacetime;
mod ranged;
mod return_search;
mod routes;
mod search;
mod sweep;
mod threats;
pub use combat::Strike;

#[derive(Clone)]
pub struct Strategy {
    pub params: Params,
    pub items: items::State,
    pub stair: stair::State,
    pub tether: tether::State,
    pub commitment: commitment::State,
    pub deep: deep::State,
    pub kit: kit::State,
    pub still: still::State,
    pub ice: ice::State,
    pub explore: explore::State,
    pub unseen: unseen::State,
    pub press_on: press_on::State,
    heal: heal::State,
    /// The amulet has been picked up.
    amulet_seen: bool,
    pub(super) return_rings_off: bool,
    pub blacklist: HashSet<Goal>,
    pub depth: Option<i32>,
    pub resting: bool,
    pub waits: HashMap<i32, i32>,
    pub far_waits: HashMap<i32, i32>,
    pub searched_at: BTreeMap<Pos, i32>,
    pub commit: Option<Goal>,
    pub flee_from: Option<i32>,
    pub flee_path: Option<Vec<usize>>,
    /// Previous two public positions and the length of their alternating run.
    flytrap_cycle: Option<(Pos, Pos, i32)>,
    /// Contact, last seen square and public turn when a cautious detour began.
    passing: Option<(i32, Pos, i32)>,
    /// Last reappearing obstacle, our vantage point, time and count.
    circuit: Option<(i32, Pos, Pos, i32, i32)>,
    /// An impassable contact on an already repeated exploration circuit.
    around: Option<(Pos, i32)>,
    faded: Option<(i32, Pos, i32)>,
    pub best_dist: HashMap<Goal, i32>,
    pub shot_depth: Option<i32>,
    pub feared: HashMap<i32, i32>,
    pub block_since: HashMap<i32, i32>,
    pub last_hp: Option<i32>,
    pub no_touch: HashSet<usize>,
    pub hidden_foes: Vec<Mon>,
    pub landed: bool,
    pub gazed: HashSet<i32>,
    pub block_forced: HashSet<i32>,
    pub hidden_since: Option<i32>,
    pub hidden_wait_over: bool,
    pub slow_at: HashMap<i32, i32>,
    pub act_turn: Option<i32>,
    pub stage: i32,
    pub hunter_now: Option<i32>,
}

fn decision(
    intent: Intent,
    thought: Thought,
    goal: Option<Goal>,
    progress: bool,
    rule: &str,
) -> Decision {
    Decision {
        intent,
        thought,
        goal,
        progress,
        rule: rule.into(),
        info: None,
    }
}
fn letter_goal(kind: &str, letter: char) -> Goal {
    Goal(vec![
        GoalPart::Text(kind.into()),
        GoalPart::Text(letter.to_string()),
    ])
}
fn in_room((y, x): Pos, (ry, rx, h, w): (i32, i32, i32, i32)) -> bool {
    (ry..ry + h).contains(&y) && (rx..rx + w).contains(&x)
}
pub(super) fn truthy(v: Option<&Value>) -> bool {
    match v {
        None | Some(Value::Null) => false,
        Some(Value::Bool(b)) => *b,
        Some(Value::Int(i)) => *i != 0,
        Some(Value::Float(n)) => *n != 0.,
        Some(Value::Str(s)) => !s.is_empty(),
        Some(Value::Array(a)) => !a.is_empty(),
        Some(Value::Object(d)) => !d.is_empty(),
    }
}
fn kind(m: &Mon) -> char {
    m.kind.unwrap_or(m.letter)
}
fn vflag(v: &Value, key: &str) -> bool {
    v.get(key).and_then(Value::as_bool).unwrap_or(false)
}

impl Strategy {
    pub fn new() -> Self {
        Self {
            params: Params::default(),
            items: Default::default(),
            stair: Default::default(),
            tether: Default::default(),
            commitment: Default::default(),
            deep: Default::default(),
            kit: Default::default(),
            still: Default::default(),
            ice: Default::default(),
            explore: Default::default(),
            unseen: Default::default(),
            press_on: Default::default(),
            heal: Default::default(),
            amulet_seen: false,
            return_rings_off: false,
            blacklist: Default::default(),
            depth: None,
            resting: false,
            waits: Default::default(),
            searched_at: Default::default(),
            commit: None,
            flee_from: None,
            flee_path: None,
            flytrap_cycle: None,
            passing: None,
            circuit: None,
            around: None,
            faded: None,
            best_dist: Default::default(),
            shot_depth: None,
            feared: Default::default(),
            block_since: Default::default(),
            last_hp: None,
            no_touch: Default::default(),
            hidden_foes: vec![],
            landed: false,
            gazed: Default::default(),
            block_forced: Default::default(),
            hidden_since: None,
            hidden_wait_over: false,
            slow_at: Default::default(),
            act_turn: None,
            stage: 0,
            far_waits: Default::default(),
            hunter_now: None,
        }
    }

    fn new_level(&mut self, w: &World) {
        self.depth = Some(w.depth);
        self.resting = false;
        self.waits.clear();
        self.far_waits.clear();
        self.searched_at.clear();
        self.commit = None;
        self.flee_from = None;
        self.flee_path = None;
        self.flytrap_cycle = None;
        self.passing = None;
        self.circuit = None;
        self.around = None;
        self.heal = Default::default();
        self.faded = None;
        self.best_dist.clear();
        self.feared.clear();
        self.block_since.clear();
        self.block_forced.clear();
        self.hidden_since = None;
        self.hidden_wait_over = false;
        self.landed = true;
        self.gazed.clear();
        self.forget_commitments(w);
        self.deep_new_level(w);
        self.kit_new_level(w);
        self.forget_ice(w);
        self.explore_new_level(w);
        self.unseen_new_level();
    }
    pub fn chunk(&mut self, w: &World, n: i32) -> i32 {
        let k = if w.unseen {
            n.min(if w.depth >= self.params.rest_dark_depth {
                self.params.rest_chunk_dark
            } else {
                self.params.rest_chunk_dark_shallow
            })
        } else if vflag(&w.extra, "mons_blind") {
            n.min(self.params.rest_chunk_lit)
        } else {
            return n;
        };
        if k > 1 {
            return 1;
        }
        k
    }
    pub fn closer(&mut self, goal: &Goal, n: i32) -> bool {
        if self.best_dist.get(goal).is_none_or(|old| n < *old) {
            self.best_dist.insert(goal.clone(), n);
            true
        } else {
            false
        }
    }
    pub fn erratic(m: &Mon) -> bool {
        kind(m) == 'B' || m.confused == Some(true)
    }
    pub fn pct(p: f64) -> i32 {
        (p * 100.).round_ties_even() as i32
    }
    pub fn mean(m: &Mon) -> bool {
        k::monster(kind(m)).is_some_and(|v| v.flags & k::ISMEAN != 0)
    }
    pub fn step(
        &self,
        w: &World,
        path: &[usize],
        th: Thought,
        goal: Option<Goal>,
        progress: bool,
        rule: &str,
    ) -> Decision {
        decision(
            Intent::Step(nav::dir_key(w.me.pos, pos(path[0])).expect("adjacent step")),
            th,
            goal,
            progress,
            rule,
        )
    }
    pub fn exit_here(w: &World) -> bool {
        w.stairs == Some(w.me.pos) && w.me.levit != Some(true)
    }
    pub fn leave_now(&self, w: &World, m: Option<&Mon>, tid: &str, args: Value) -> Decision {
        let mut th =
            Thought::new(tid).with("m", m.map_or_else(|| '?'.into(), |v| Value::from(v.kind)));
        if let Value::Object(fields) = args {
            for (k, v) in fields {
                th.args.set(k, v)
            }
        }
        let goal = Goal(vec![
            GoalPart::Text("flee".into()),
            w.stairs.map_or(GoalPart::Null, GoalPart::Position),
        ]);
        decision(
            if w.amulet {
                Intent::Ascend
            } else {
                Intent::Descend
            },
            th,
            Some(goal),
            false,
            "flee",
        )
    }
}
