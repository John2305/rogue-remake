//! Ice monsters freeze the hero with every hit: ask for better odds, and walk around a sleeping one.
use super::turn::Strategy;
use crate::ai::{
    act::{Decision, Goal, Intent, Thought},
    model::{Mon, World},
    nav,
};
use std::collections::HashMap;

#[derive(Clone, Default)]
pub struct State {
    pub avoided: HashMap<i32, i32>,
}
impl Strategy {
    pub fn forget_ice(&mut self, _: &World) {
        self.ice.avoided.clear();
    }
    pub fn ice_odds(&mut self, order: &[&Mon], p_win: f64, need: f64) -> f64 {
        let limit = self.params.ice_need;
        if p_win >= limit || !order.iter().any(|m| m.kind.unwrap_or(m.letter) == 'I') {
            return need;
        }
        need.max(limit)
    }
    pub fn walk_around_ice(&mut self, w: &World, order: &[&Mon], p_win: f64) -> Option<Decision> {
        if p_win >= self.params.ice_need
            || order
                .iter()
                .any(|m| m.kind.unwrap_or(m.letter) != 'I' || m.awake == Some(true))
        {
            return None;
        }
        let tgt = order.first()?;
        let visits = self.ice.avoided.get(&tgt.ident).copied().unwrap_or(0);
        if visits >= self.params.ice_avoid_max {
            return None;
        }
        let here = w.me.pos;
        let (_, to) = nav::DIR_KEYS
            .iter()
            .filter_map(|((dy, dx), _)| {
                let to = (here.0 + dy, here.1 + dx);
                if !(1..=22).contains(&to.0) || !(0..80).contains(&to.1) || w.mon_at(to).is_some() {
                    return None;
                }
                let i = nav::idx(to);
                if w.map.walk[i] == 0
                    || w.map.known_trap(i)
                    || !nav::can_step(w.map.nav(), here, to)
                {
                    return None;
                }
                let d = order.iter().map(|m| nav::chebyshev(to, m.pos)).min()?;
                (d >= 2).then_some((-d, to))
            })
            .min()?;
        self.ice.avoided.insert(tgt.ident, visits + 1);
        let th = Thought::new("ice.avoid")
            .with("m", tgt.kind)
            .with("p", Self::pct(p_win));
        Some(Decision {
            intent: Intent::Step(nav::dir_key(here, to)?),
            thought: th,
            goal: Some(Goal::numbered("ice_avoid", tgt.ident)),
            rule: "wait".into(),
            progress: false,
            info: None,
        })
    }
}
