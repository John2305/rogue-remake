//! How the wands, scrolls and potions in the pack are used in a fight, before it and to avoid it.
use super::items::{self, Tool};
use super::turn::Strategy;
use crate::ai::act::use_info;
use crate::ai::{
    act::{Decision, Goal, GoalPart, Intent, Thought},
    knowledge as k,
    model::{Mon, PackItem, World},
    nav::{self, Pos, Traps, Tree, idx, pos},
    value::Value,
};
use std::collections::{BTreeMap, BTreeSet, HashSet};
mod calibrate;
mod crossing;
mod dance;
mod early;
mod fight;
mod footwork;
macro_rules! args{($($k:literal=>$v:expr),* $(,)?)=>{Value::fields([$(($k,Value::from($v))),*])};}
use args;
fn glyph(m: &Mon) -> char {
    m.kind.unwrap_or(m.letter)
}
fn goal(kind: &str, x: GoalPart) -> Goal {
    Goal(vec![GoalPart::Text(kind.into()), x])
}
fn gtext(k: &str, x: &str) -> Goal {
    goal(k, GoalPart::Text(x.into()))
}
fn decision(
    i: Intent,
    id: &str,
    args: Value,
    g: Goal,
    p: bool,
    r: &str,
    info: Option<Value>,
) -> Decision {
    Decision {
        intent: i,
        thought: Thought {
            id: id.into(),
            args,
        },
        goal: Some(g),
        progress: p,
        rule: r.into(),
        info,
    }
}
fn gpos(g: Option<&Goal>) -> Option<Pos> {
    if let Some(GoalPart::Position(p)) = g?.0.get(1) {
        Some(*p)
    } else {
        None
    }
}
fn gname(d: &Decision) -> &str {
    d.goal.as_ref().map(Goal::kind).unwrap_or("")
}
fn directions() -> impl Iterator<Item = char> {
    nav::DIR_KEYS.into_iter().map(|(_, d)| d)
}
fn line(w: &World, id: i32, src: Option<Pos>) -> Option<char> {
    directions().find(|&d| items::ray_target(w, d, src).is_some_and(|m| m.ident == id))
}
fn move_list(w: &World) -> Vec<usize> {
    let mut moves = nav::moves(w.map.nav(), idx(w.me.pos), None);
    moves.sort_unstable();
    moves
}
fn path(w: &World, src: usize, dst: usize, blocked: &[usize], traps: Traps) -> Option<Vec<usize>> {
    nav::path(w.map.nav(), src, &[dst], blocked, &[], traps)
}
fn pack(w: &World, cls: char, k: i32) -> Option<&PackItem> {
    w.pack
        .iter()
        .find(|i| i.cls == cls && i.which == Some(k) && i.count > 0)
}
fn charges(w: &World, k: i32) -> i32 {
    w.pack
        .iter()
        .filter(|i| i.cls == '/' && i.which == Some(k))
        .map(|i| i.arm.unwrap_or(0).max(0))
        .sum()
}
fn stealth_ring(w: &World, worn: Option<bool>) -> Option<&PackItem> {
    w.pack.iter().find(|i| {
        i.cls == '='
            && i.which == Some(12)
            && i.cursed != Some(true)
            && worn.is_none_or(|b| !i.in_use.is_empty() == b)
    })
}
#[derive(Clone, Debug)]
pub struct Mode {
    pub time: f64,
    pub door: f64,
    pub engage: String,
    pub names: Vec<String>,
}
impl Mode {
    fn value(&self) -> Value {
        args!("time"=>self.time,"door"=>self.door,"engage"=>self.engage.clone(),"names"=>self.names.clone())
    }
}
type ModeKey = (
    i32,
    Vec<Option<i32>>,
    Vec<(char, Option<i32>, i32, Option<i32>)>,
);
#[derive(Clone)]
pub struct State {
    pub depth: Option<i32>,
    pub clock: Option<(i32, i32, Option<i32>)>,
    pub polyd: BTreeMap<i32, i32>,
    pub mode_log: Value,
    cache: Option<(ModeKey, Mode)>,
    stage: i32,
    last_ok: bool,
    pub cross_from: Option<Goal>,
    dance: dance::State,
}
impl Default for State {
    fn default() -> Self {
        Self {
            depth: None,
            clock: None,
            polyd: Default::default(),
            mode_log: Value::object(),
            cache: None,
            stage: 2,
            last_ok: false,
            cross_from: None,
            dance: Default::default(),
        }
    }
}
impl Strategy {
    pub fn kit_new_level(&mut self, w: &World) {
        self.kit.depth = Some(w.depth);
        self.kit.clock = None;
        self.kit.polyd.clear();
        self.kit.dance.new_level();
    }
    pub fn kit_wearing_stealth(&self, w: &World) -> bool {
        w.me.rings.iter().any(|i| i.which == Some(12))
    }
    pub fn kit_has(&self, w: &World, cls: char, k: i32) -> bool {
        pack(w, cls, k).is_some()
    }
    pub fn kit_mode(&mut self, w: &World) -> Option<Mode> {
        let key = (
            w.depth,
            w.me.rings.iter().map(|i| i.which).collect(),
            w.pack
                .iter()
                .map(|i| (i.cls, i.which, i.count, i.arm))
                .collect(),
        );
        if let Some((k, m)) = &self.kit.cache {
            if k == &key {
                return Some(m.clone());
            }
        }
        let rows = [
            ("stealth", 1., 0., self.kit_wearing_stealth(w)),
            ("poly", 0.7, 0.6, charges(w, k::WS_POLYMORPH) >= 3),
            ("hold", 0.8, 0.7, self.kit_has(w, '?', k::S_HOLD)),
            ("scare", 0.8, 0.8, self.kit_has(w, '?', k::S_SCARE)),
            ("away", 0.8, 0.7, charges(w, k::WS_TELAWAY) >= 2),
            ("slow", 0.9, 1., charges(w, k::WS_SLOW_M) >= 2),
            ("drain", 1., 1., charges(w, k::WS_DRAIN) >= 1),
            ("cancel", 1., 1., charges(w, k::WS_CANCEL) >= 1),
        ];
        let mut m = Mode {
            time: 1.5,
            door: 1.,
            engage: String::new(),
            names: vec![],
        };
        for (n, t, d, on) in rows {
            if on {
                m.names.push(n.into());
                m.time = m.time.min(t);
                m.door = m.door.min(d);
                if n == "scare" {
                    m.engage = "GJTUV".into();
                }
            }
        }
        if m.names.is_empty() {
            m.names.push("none".into());
        }
        self.kit.cache = Some((key, m.clone()));
        let k = w.depth.to_string();
        if self.kit.mode_log.get(&k).is_none()
            && matches!(&self.kit.mode_log,Value::Object(v) if v.len()<40)
        {
            self.kit.mode_log.set(k, m.value());
        }
        Some(m)
    }
    pub fn kit_door_mult(&mut self, w: &World, kind: Option<char>) -> f64 {
        let Some(m) = self.kit_mode(w) else { return 1. };
        m.names
            .iter()
            .map(|n| match n.as_str() {
                "stealth" => 0.,
                "poly" => 0.6,
                "hold" | "away" => 0.7,
                "scare" if kind != Some('D') => 0.8,
                "cancel" if matches!(kind, Some('D' | 'M')) => 0.5,
                _ => 1.,
            })
            .fold(1., f64::min)
    }
    pub fn kit_after(&mut self, w: &World, d: &Decision) {
        match d.intent {
            Intent::Zap { letter, target, .. } => {
                let i = w.pack.iter().find(|i| i.letter == letter);
                match i.and_then(|i| i.which) {
                    Some(k::WS_TELAWAY) => {
                        self.kit.clock = Some((w.depth, w.turn + self.params.away_turns, target));
                    }
                    Some(k::WS_POLYMORPH) => {
                        if let Some(id) = target {
                            self.kit.polyd.insert(id, w.turn);
                        }
                    }
                    _ => {}
                }
            }
            Intent::Read(l)
                if w.pack
                    .iter()
                    .any(|i| i.letter == l && i.which == Some(k::S_TELEP)) =>
            {
                self.kit.clock = Some((w.depth, w.turn + self.params.away_turns, None));
            }
            _ => {}
        }
    }
    pub fn kit_clock_on(&self, w: &World) -> bool {
        self.kit
            .clock
            .is_some_and(|(d, t, _)| w.depth == d && w.turn < t)
    }
}
