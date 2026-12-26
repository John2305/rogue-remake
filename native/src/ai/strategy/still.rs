//! Which pursuers have stopped moving, and for how long. A plan to walk away need not count them.
use super::turn::Strategy;
use crate::ai::{
    model::{Mon, World},
    nav::{self, Pos},
};
use std::collections::HashMap;

#[derive(Clone, Default)]
pub struct State {
    /// Every monster that may be awake: where it is, and the turn it was first seen there.
    since: HashMap<i32, (Pos, i32)>,
    turn: Option<i32>,
    depth: Option<i32>,
}
impl Strategy {
    pub fn still_observe(&mut self, w: &World) {
        let s = &mut self.still;
        let same_level = s.depth.is_none_or(|d| d == w.depth);
        let unbroken = same_level && s.turn.is_some_and(|t| (0..=1).contains(&(w.turn - t)));
        s.since = w
            .monsters
            .iter()
            .filter(|m| m.awake != Some(false))
            .map(|m| {
                let since = s
                    .since
                    .get(&m.ident)
                    .filter(|(p, _)| unbroken && *p == m.pos)
                    .map_or(w.turn, |(_, t)| *t);
                (m.ident, (m.pos, since))
            })
            .collect();
        s.turn = Some(w.turn);
        s.depth = Some(w.depth);
    }
    pub fn still_for(&self, w: &World, m: &Mon) -> i32 {
        self.still
            .since
            .get(&m.ident)
            .filter(|(p, _)| *p == m.pos && self.still.turn == Some(w.turn))
            .map_or(0, |(_, t)| w.turn - t)
    }
    /// The monsters a plan to walk away has to count: those that moved lately or stand close.
    pub fn still_drop<'m>(&self, w: &World, mons: &[&'m Mon]) -> Vec<&'m Mon> {
        mons.iter()
            .copied()
            .filter(|m| {
                self.still_for(w, m) < self.params.kite_still || nav::chebyshev(w.me.pos, m.pos) < 2
            })
            .collect()
    }
}
