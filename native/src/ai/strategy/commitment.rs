//! Stick to a decision: the exit the hero is running to, the amulet, the way past a blocker.
use super::turn::Strategy;
use crate::ai::{
    act::{Decision, Goal, Thought},
    knowledge as k,
    model::{FloorItem, Mon, World},
    nav::{self, Traps, Tree, idx, pos},
};
use std::collections::{HashMap, HashSet};

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum ExitKind {
    Stairs,
    Trap(i32),
}
impl From<&str> for ExitKind {
    fn from(s: &str) -> Self {
        assert_eq!(s, "stairs");
        Self::Stairs
    }
}
impl From<i32> for ExitKind {
    fn from(i: i32) -> Self {
        Self::Trap(i)
    }
}
#[derive(Clone)]
pub struct ExitLock {
    pub kind: ExitKind,
    pub mon: i32,
    pub letter: char,
    pub goal: usize,
    pub depth: i32,
    pub p: i32,
    pub onto: bool,
}
#[derive(Clone, Default)]
pub struct State {
    pub lock: Option<ExitLock>,
    block_last: HashMap<i32, String>,
    block_flips: HashMap<i32, i32>,
    block_hard: HashSet<i32>,
}
impl Strategy {
    pub fn forget_commitments(&mut self, _: &World) {
        let s = &mut self.commitment;
        s.lock = None;
        s.block_last.clear();
        s.block_flips.clear();
        s.block_hard.clear();
    }
    pub fn cells_near_monsters(&self, w: &World) -> HashSet<usize> {
        let mut out = HashSet::new();
        for m in &w.monsters {
            if m.awake == Some(false) {
                out.insert(idx(m.pos));
            } else {
                for dy in -1..=1 {
                    for dx in -1..=1 {
                        out.extend(nav::ring_cell((m.pos.0 + dy, m.pos.1 + dx)));
                    }
                }
            }
        }
        out.remove(&idx(w.me.pos));
        out
    }
    pub fn amulet_on_floor<'w>(&self, w: &'w World) -> Option<&'w FloorItem> {
        if w.amulet || w.depth < k::AMULETLEVEL {
            None
        } else {
            w.items.iter().find(|it| it.cls == k::AMULET)
        }
    }
    pub fn keep_amulet_goal(
        &mut self,
        w: &World,
        tree: &Tree,
        bl: &HashSet<Goal>,
    ) -> HashSet<Goal> {
        let mut out = bl.clone();
        if let Some(it) = self.amulet_on_floor(w)
            && tree.dist_to(idx(it.pos)).is_some()
        {
            out.remove(&Goal::at("item", it.pos));
        }
        out
    }
    pub fn amulet_in_reach(&self, w: &World, tree: &Tree) -> bool {
        self.amulet_on_floor(w)
            .is_some_and(|it| tree.dist_to(idx(it.pos)).is_some())
    }
    pub fn amulet_on_the_way(
        &mut self,
        w: &World,
        tree: &Tree,
        bl: &HashSet<Goal>,
    ) -> Option<Decision> {
        let it = self.amulet_on_floor(w)?;
        let st = idx(w.stairs?);
        let goal = Goal::at("item", it.pos);
        if bl.contains(&goal) || w.mon_at(it.pos).is_some() {
            return None;
        }
        let i = idx(it.pos);
        let path = tree.path_to(i)?;
        if path.is_empty() {
            return None;
        }
        let d0 = tree.dist_to(st)?;
        let d2 = *nav::dist_map(w.map.nav(), st, &[], &[], true).get(i)?;
        let extra = path.len() as i32 + d2 - d0;
        if d2 > 1 && extra > self.params.amulet_detour {
            return None;
        }
        let th = Thought::new("get.amulet_onway")
            .with("n", path.len())
            .with("a", extra.max(0));
        let progress = self.closer(&goal, path.len() as i32);
        Some(self.step(w, &path, th, Some(goal), progress, "fetch"))
    }
    pub fn note_blocker_plan(&mut self, ident: i32, kind: &str) {
        let s = &mut self.commitment;
        if s.block_last
            .insert(ident, kind.into())
            .is_some_and(|old| old != kind)
        {
            let n = s.block_flips.entry(ident).or_default();
            *n += 1;
            if *n >= self.params.block_flips && s.block_hard.insert(ident) {
                self.block_forced.insert(ident);
            }
        }
    }
    pub fn blocker_plan_fixed(&self, id: i32) -> bool {
        self.commitment.block_hard.contains(&id)
    }
    pub fn commit_to_exit<'m>(
        &mut self,
        w: &World,
        kind: impl Into<ExitKind>,
        mon: impl Into<Option<&'m Mon>>,
        goal: usize,
        p: i32,
    ) {
        let Some(m) = mon.into() else {
            return;
        };
        let kind = kind.into();
        if self.commitment.lock.as_ref().is_some_and(|l| {
            l.mon == m.ident && l.kind == kind && l.goal == goal && l.depth == w.depth
        }) {
            return;
        }
        self.commitment.lock = Some(ExitLock {
            kind,
            mon: m.ident,
            letter: m.kind.unwrap_or(m.letter),
            goal,
            depth: w.depth,
            p,
            onto: false,
        });
    }
    fn commitment_holds(&mut self, w: &World, stage: i32) -> bool {
        let Some(l) = &self.commitment.lock else {
            return false;
        };
        let ok = l.depth == w.depth
            && stage < 3
            && w.monsters
                .iter()
                .any(|m| m.ident == l.mon && m.awake != Some(false))
            && match l.kind {
                ExitKind::Stairs => true,
                ExitKind::Trap(k) => {
                    w.map.trap.get(&l.goal).is_some_and(|&(n, _)| n == Some(k))
                        && idx(w.me.pos) != l.goal
                        && !l.onto
                        && (k != 0 || self.tether_trapdoor_ok(w))
                }
            };
        if !ok {
            self.commitment.lock = None;
        }
        ok
    }
    pub fn commitment_from(&mut self, w: &World, chasers: &[&Mon], stage: i32) -> Option<ExitLock> {
        if !self.commitment_holds(w, stage) {
            return None;
        }
        self.commitment
            .lock
            .clone()
            .filter(|l| chasers.iter().any(|m| m.ident == l.mon))
    }
    pub fn knows_trap_exit(&self, w: &World) -> bool {
        !super::tether::exits(w, 4).is_empty()
            || self.tether_trapdoor_ok(w) && !super::tether::exits(w, 0).is_empty()
    }
    pub fn step_to_trap(&mut self, w: &World) -> Option<Decision> {
        let l = self.commitment.lock.clone()?;
        let mut bad = self.cells_near_monsters(w);
        bad.remove(&l.goal);
        let Some(path) = nav::path(
            w.map.nav(),
            idx(w.me.pos),
            &[l.goal],
            &bad.into_iter().collect::<Vec<_>>(),
            &[],
            Traps::Never,
        )
        .filter(|p| !p.is_empty()) else {
            self.commitment.lock = None;
            return None;
        };
        let door = l.kind == ExitKind::Trap(0);
        if path.len() == 1 {
            self.commitment.lock.as_mut()?.onto = true;
        }
        self.flee_from = Some(l.mon);
        self.flee_path = None;
        let th = Thought::new(if door {
            "flee.trapdoor"
        } else {
            "flee.teleport_trap"
        })
        .with("m", l.letter)
        .with("p", l.p)
        .with("n", path.len());
        let progress = self.closer(&Goal::numbered("flee", l.goal as i32), path.len() as i32);
        Some(self.step(
            w,
            &path,
            th,
            Some(Goal::at("flee", pos(l.goal))),
            progress,
            "flee",
        ))
    }
    pub fn step_to_committed_exit(&mut self, w: &World, stage: i32) -> Option<Decision> {
        if self.commitment_holds(w, stage)
            && self.commitment.lock.as_ref()?.kind != ExitKind::Stairs
        {
            self.step_to_trap(w)
        } else {
            None
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ai::cognition::map::LevelMap;
    use crate::ai::nav::CELLS;
    use std::rc::Rc;

    /// The hero in the top-left corner of a maze, at (1,1), next to an orc at (1,0): the squares
    /// around the orc reach beyond the left edge of the map.
    fn corner() -> World {
        let mut m = LevelMap::new();
        m.depth = 7;
        for x in 1..=6 {
            let i = idx((1, x));
            m.known[i] = 1;
            m.ground[i] = '#';
            m.pch[i] = '#';
            m.walk[i] = 1;
            m.stepok[i] = 1;
        }
        let mut w = World::default();
        w.depth = 7;
        w.me.pos = (1, 1);
        w.me.hp = 20;
        w.me.max_hp = 20;
        w.monsters.push(Mon {
            ident: 1,
            letter: 'O',
            pos: (1, 0),
            visible: true,
            ..Mon::default()
        });
        w.map = Rc::new(m);
        w
    }

    #[test]
    fn the_danger_around_a_monster_at_the_edge_stays_on_the_map() {
        let danger = Strategy::new().cells_near_monsters(&corner());
        assert!(danger.iter().all(|&i| i < CELLS), "{danger:?}");
        // The square at x = -1 of row 0 has no number and is left out. On the other rows it is
        // the last column of the row above.
        let want: HashSet<usize> = [0, 1, 79, 80, 159, 160, 161].into_iter().collect();
        assert_eq!(danger, want);
    }

    #[test]
    fn the_way_up_is_checked_beside_a_monster_at_the_edge() {
        let mut w = corner();
        w.stairs = Some((1, 6));
        assert!(Strategy::new().deep_up_escape(&w));
    }
}
