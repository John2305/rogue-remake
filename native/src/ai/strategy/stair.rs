//! Retreats to stairs, arrival hazards, fights and waits on a known exit.
use super::turn::Strategy;
use crate::ai::act::{Decision, Goal, Intent, Thought};
use crate::ai::knowledge as k;
use crate::ai::model::{Mon, World};
use crate::ai::nav::{self, Chaser, Traps, Tree, idx};
use crate::ai::value::Value;
use std::collections::{BTreeMap, HashSet};
mod retreat;
mod tactics;

#[derive(Clone, Default)]
pub struct State {
    pub vf_est: i32,
    pub depth: Option<i32>,
    pub route: Option<Vec<usize>>,
    pub route_tgt: Option<i32>,
    pub open_done: bool,
    pub base_done: bool,
    pub level_done: bool,
    pub n: BTreeMap<String, i32>,
    pub escape_hp: Vec<i32>,
    pub no_retreat: HashSet<i32>,
    flies: HashSet<i32>,
    waits: BTreeMap<i32, i32>,
    flips: BTreeMap<i32, i32>,
    stall: BTreeMap<i32, i32>,
    best: BTreeMap<i32, usize>,
    prev_cell: Option<usize>,
    last_retreat: Option<(i32, i32)>,
    decisions: i32,
    restarts: BTreeMap<i32, i32>,
}
fn kind(m: &Mon) -> char {
    m.kind.unwrap_or(m.letter)
}
fn reach(w: &World, m: &Mon, fast: bool) -> &'static str {
    if nav::can_step(w.map.nav(), w.me.pos, m.pos) {
        return "adj";
    }
    let d = nav::chebyshev(m.pos, w.me.pos);
    if fast && (d == 2 || m.flies() && d <= 4) {
        "two"
    } else {
        "far"
    }
}
fn no_s1(w: &World) -> bool {
    w.me.frozen.unwrap_or(0) != 0 || w.me.hunger == "Faint" || w.me.food.lo <= 1.
}
fn applies(mons: &[&Mon]) -> bool {
    !mons.is_empty()
        && !mons
            .iter()
            .any(|m| matches!(kind(m), 'I' | 'F') || k::RANGED.contains(kind(m)))
}
fn decision(intent: Intent, thought: Thought, goal: Goal, progress: bool) -> Decision {
    Decision {
        intent,
        thought,
        goal: Some(goal),
        progress,
        rule: "stair".into(),
        info: None,
    }
}
fn leave(w: &World, down: &str, up: &str, m: Option<&Mon>, args: Value) -> Decision {
    let mut th =
        Thought::new(if w.amulet { up } else { down }).with("m", m.map(kind).unwrap_or('?'));
    if let Value::Object(fields) = args {
        for (k, v) in fields {
            th.args.set(k, v);
        }
    }
    decision(
        if w.amulet {
            Intent::Ascend
        } else {
            Intent::Descend
        },
        th,
        Goal::at("stairs", w.stairs.unwrap()),
        false,
    )
}
impl State {
    fn new_level(&mut self, depth: i32) {
        let (vf_est, flies, n, escape_hp, decisions) = (
            self.vf_est,
            std::mem::take(&mut self.flies),
            std::mem::take(&mut self.n),
            std::mem::take(&mut self.escape_hp),
            self.decisions,
        );
        *self = Self {
            depth: Some(depth),
            vf_est,
            flies,
            n,
            escape_hp,
            decisions,
            ..Self::default()
        };
    }
}
impl Strategy {
    pub fn stair_tick(&mut self, w: &World) {
        let st = &mut self.stair;
        st.decisions += 1;
        if st.depth != Some(w.depth) {
            st.new_level(w.depth);
        }
        if w.events.iter().any(|e| e == "defeated") {
            let alive: HashSet<_> = w.monsters.iter().map(|m| m.ident).collect();
            if !st.flies.is_empty() && st.flies.is_disjoint(&alive) {
                st.vf_est = 0;
            }
        }
        st.flies = w
            .monsters
            .iter()
            .filter(|m| kind(m) == 'F' && nav::chebyshev(m.pos, w.me.pos) <= 1)
            .map(|m| m.ident)
            .collect();
        if w.me.held == Some(true) && !st.flies.is_empty() {
            st.vf_est += 1;
        }
        for m in &w.monsters {
            if kind(m) == 'F' {
                st.vf_est = st.vf_est.max(k::dice_max(&m.dmg));
            }
        }
    }
    pub fn stair_usable(&self, w: &World) -> bool {
        w.stairs.is_some() && w.me.levit != Some(true)
    }
    pub fn stair_burst_of(&self, w: &World, m: &Mon) -> i32 {
        if m.awake == Some(false) || m.held == Some(true) || m.disguised {
            return 0;
        }
        let c = kind(m);
        let fire = k::RANGED.contains(c)
            && k::flame_reach(m.pos, w.me.pos)
            && Self::clear(w, m.pos, w.me.pos);
        let cancel = m.cancelled == Some(true) || k::DRAIN_MAX.iter().any(|(key, _)| *key == c);
        k::burst(
            c,
            &m.dmg,
            reach(w, m, m.hasted == Some(true)),
            fire,
            m.hasted == Some(true),
            cancel,
            self.stair.vf_est,
        )
    }
    pub fn stair_burst_now<'w>(&self, w: &'w World) -> (i32, Option<&'w Mon>) {
        let (mut sum, mut peak, mut worst) = (0, 0, None);
        for m in &w.monsters {
            let b = self.stair_burst_of(w, m);
            sum += b;
            if b > peak {
                peak = b;
                worst = Some(m);
            }
        }
        (sum, worst)
    }
    pub fn stair_escape(&mut self, w: &World) -> Option<Decision> {
        if !self.stair_usable(w) || w.stairs != Some(w.me.pos) {
            return None;
        }
        let (b, m) = self.stair_burst_now(w);
        if b <= 0 || b < w.me.hp {
            return None;
        }
        let limit = self.params.stay_p_burst;
        if let Some(d) = self.stair_deep_rescue(w, limit, 3, None) {
            return Some(d);
        }
        if self.stair.escape_hp.len() < 20 {
            self.stair.escape_hp.push(w.me.hp);
        }
        Some(leave(
            w,
            "stairs.escape",
            "stairs.escape_up",
            m,
            Value::fields([("hp", w.me.hp.into())]),
        ))
    }
    pub fn stair_chasers<'w>(&self, w: &'w World, tree: &Tree, extra: &[&'w Mon]) -> Vec<&'w Mon> {
        let mut ids = HashSet::new();
        extra
            .iter()
            .copied()
            .chain(&w.monsters)
            .filter(|m| {
                if ids.contains(&m.ident)
                    || m.awake == Some(false)
                    || m.disguised
                    || m.held == Some(true)
                {
                    return false;
                }
                if !nav::can_step(w.map.nav(), w.me.pos, m.pos)
                    && (m.targets_me == Some(false)
                        || tree
                            .dist_to(idx(m.pos))
                            .unwrap_or_else(|| nav::chebyshev(m.pos, w.me.pos))
                            > self.params.stair_chase)
                {
                    return false;
                }
                ids.insert(m.ident);
                true
            })
            .collect()
    }
    pub fn stair_kite_set<'w>(
        &self,
        w: &World,
        chasers: &[&'w Mon],
    ) -> (Vec<usize>, Vec<Chaser>, Vec<&'w Mon>) {
        let (mut cells, mut kinds, mut kept) = (vec![], vec![], vec![]);
        for &m in chasers {
            let s = m.slowed == Some(true);
            if s && !m.flies() && nav::chebyshev(m.pos, w.me.pos) > 1 {
                continue;
            }
            cells.push(idx(m.pos));
            kinds.push(Chaser {
                fly: !s && m.flies(),
                haste: !s && m.hasted == Some(true),
            });
            kept.push(m);
        }
        (cells, kinds, kept)
    }
}
