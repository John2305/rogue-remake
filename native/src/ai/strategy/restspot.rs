//! While the stairs are unknown, rest where the rest also searches.
//!
//! `s` searches the hero's eight neighbours whether he means to rest or to search
//! (`search()` in command.c), and hit points come back while walking as well as while resting
//! (`doctor()` in daemons.c runs every turn; only a fight resets `quiet`). So a hero who needs
//! rest first walks to the next spot of the search plan (dead ends, doors with nothing outside,
//! room walls facing unreached slots, ...) and rests there; once that spot has had its searches,
//! the plan moves on to the next one by itself. And with nothing near and no pursuer known, he
//! does not rest for the last tenth of his hit points.
use super::turn::{Strategy, truthy};
use crate::ai::act::{Decision, Goal, Intent, Thought};
use crate::ai::knowledge as k;
use crate::ai::model::World;
use crate::ai::nav::{self, Tree, idx};
use std::collections::HashSet;

/// Longest walk to a search spot for a rest.
pub const REST_WALK_MAX: usize = 40;
/// Share of the expected turns to full hit points that the walk may take, so that some rest is
/// left for the spot itself.
pub const REST_WALK_SHARE: f64 = 0.5;
/// Below this share of the maximum hit points the walk is kept short.
pub const LOW_HP: f64 = 1.0 / 3.0;
/// Longest walk below `LOW_HP`.
pub const LOW_HP_WALK_MAX: usize = 6;
/// Share of the maximum hit points from which the hero goes on without resting.
pub const NEARLY_HEALED: f64 = 0.9;

impl Strategy {
    /// Stairs unknown, no guard escalation, no monster awake or maybe awake within the safe
    /// radius, and the hero able to walk and search normally.
    fn restspot_calm(&self, w: &World, stage: i32) -> bool {
        let me = &w.me;
        w.stairs.is_none()
            && stage < 2
            && me.blind != Some(true)
            && me.halluc != Some(true)
            && me.confused != Some(true)
            && me.held != Some(true)
            && !w.monsters.iter().any(|m| {
                m.awake != Some(false) && nav::chebyshev(m.pos, me.pos) <= self.params.safe_radius
            })
    }

    /// True when this rest should be skipped: nearly healed, calm, no pursuer known.
    pub(super) fn restspot_skip(
        &mut self,
        w: &World,
        stage: i32,
        ratio: f64,
        hunted: bool,
    ) -> bool {
        if hunted || (ratio < NEARLY_HEALED) || !self.restspot_calm(w, stage) {
            return false;
        }
        true
    }

    /// A short path to new terrain. All intermediate squares are familiar.
    fn nearby_frontier(
        &self,
        w: &World,
        tree: &Tree,
        bl: &HashSet<Goal>,
        avoid: impl Fn(usize) -> bool,
    ) -> Option<(usize, Vec<usize>)> {
        if w.depth < 11
            || w.map.stairs_known
            || w.me.levit == Some(true)
            || w.me.stuck_trap.unwrap_or(0) > 0
            || truthy(w.extra.get("unseen_attack"))
            || w.monsters.iter().any(|m| m.visible)
            || bl.contains(&Goal::at("rest", w.me.pos))
        {
            return None;
        }
        let (distance, target) = w
            .map
            .frontiers()
            .into_iter()
            .filter(|&(cell, kind, _)| {
                matches!(kind, "door" | "passage" | "room")
                    && w.map.stood[cell] == 0
                    && !bl.contains(&Goal::numbered("explore", cell as i32))
                    && !bl.contains(&Goal::at("rest", nav::pos(cell)))
            })
            .filter_map(|(cell, _, _)| tree.dist_to(cell).map(|d| (d, cell)))
            .min()?;
        if !(1..=6).contains(&distance) {
            return None;
        }
        let path = tree.path_to(target)?;
        if path.is_empty()
            || path
                .iter()
                .any(|&c| avoid(c) || w.map.known_trap(c) || (c != target && w.map.stood[c] == 0))
        {
            return None;
        }
        Some((target, path))
    }

    /// Only reconsider an actual detour to a search site. Keep a nearby
    /// unvisited frontier within reach while recovering. Never enter it
    /// on this rule. Re-evaluate the ordinary safety checks after one turn.
    fn local_recovery(
        &mut self,
        w: &World,
        tree: &Tree,
        bl: &HashSet<Goal>,
        avoid: impl Fn(usize) -> bool,
        walk: &[usize],
    ) -> Option<Decision> {
        if walk.len() < 4 {
            return None;
        }
        let (_, path) = self.nearby_frontier(w, tree, bl, avoid)?;
        let distance = path.len();
        if distance + 2 > walk.len() || path[0] == walk[0] {
            return None;
        }
        Some(super::support::decision(
            Intent::Search(1),
            Thought::new("rest.search")
                .with("hp", w.me.hp)
                .with("max", w.me.max_hp),
            Goal::at("rest", w.me.pos),
            false,
            "rest",
        ))
    }

    /// A step toward the search spot to rest on, or `None` to rest where the hero is
    /// (he already stands on the first fitting spot, or none fits).
    ///
    /// The spots come in the plan's order. A spot fits when the guard has not given up
    /// on it, the step tree reaches it (that tree already keeps off known traps, sleeping
    /// monsters, fly-trap zones and scare-scroll cells), the way and the spot keep out of the
    /// halo and the room of any sleeping monster the hero would lose to (`sleeper_zones`), and
    /// the way is at most the step cap: half the expected turns to full hit points, at most
    /// `REST_WALK_MAX`, and at most `LOW_HP_WALK_MAX` below `LOW_HP` of the maximum.
    pub(super) fn restspot_go(
        &mut self,
        w: &World,
        tree: &Tree,
        bl: &HashSet<Goal>,
        blocked: &HashSet<usize>,
        stage: i32,
        ratio: f64,
        hunted: bool,
    ) -> Option<Decision> {
        if !self.restspot_calm(w, stage) {
            return None;
        }
        let me = &w.me;
        let mut opt = crate::ai::cognition::map::SearchOptions::default();
        opt.blocked = blocked.iter().copied().collect();
        let plan = w.map.search_plan(me.pos, &[], &opt);
        if plan.is_empty() {
            return None;
        }
        let missing = f64::from((me.max_hp - me.hp).max(0));
        let mut cap = ((REST_WALK_SHARE * missing * k::regen_turns(me.lvl)).floor() as usize)
            .min(REST_WALK_MAX);
        if ratio < LOW_HP {
            cap = cap.min(LOW_HP_WALK_MAX);
        }
        let (halo, room) = self.sleeper_zones(w);
        for cand in plan {
            let spot = cand.spot;
            let goal = Goal::at("rest", spot);
            if bl.contains(&goal) || bl.contains(&Goal::at("search", spot)) {
                continue;
            }
            if spot == me.pos {
                return None;
            }
            let Some(path) = tree
                .path_to(idx(spot))
                .filter(|p| !p.is_empty() && p.len() <= cap)
            else {
                continue;
            };
            if path.iter().any(|c| halo.contains(c) || room.contains(c)) {
                continue;
            }
            if !hunted
                && stage == 0
                && let Some(d) = self.local_recovery(
                    w,
                    tree,
                    bl,
                    |c| halo.contains(&c) || room.contains(&c),
                    &path,
                )
            {
                return Some(d);
            }
            let progress = self.closer(&goal, path.len() as i32);
            return Some(self.step(
                w,
                &path,
                Thought::new("search.rest_spot").with("n", path.len()),
                Some(goal),
                progress,
                "rest",
            ));
        }
        None
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ai::model::LevelMap;
    use std::rc::Rc;

    #[test]
    fn the_hero_rests_beside_a_nearby_unseen_room_instead_of_walking_far_to_rest() {
        let mut m = LevelMap::new();
        let here = idx((12, 21));
        m.depth = 26;
        m.here = Some(here);
        m.stood[here] = 1;
        for j in [here - 1, here] {
            m.known[j] = 1;
            m.ground[j] = '.';
            m.pch[j] = '.';
            m.walk[j] = 1;
            m.stepok[j] = 1;
        }
        let mut w = World {
            depth: 26,
            map: Rc::new(m),
            ..World::default()
        };
        w.me.pos = (12, 21);
        // The walk to the search spot leads east, the unexamined cell lies to the west.
        let stays = |w: &World, walk: usize| {
            let tree = Tree::new(w.map.nav(), here, &[], &[], false);
            let walk: Vec<usize> = (1..=walk).map(|n| here + n).collect();
            Strategy::new()
                .local_recovery(w, &tree, &HashSet::new(), |_| false, &walk)
                .map(|d| d.intent)
        };
        assert_eq!(stays(&w, 11), Some(Intent::Search(1)));
        assert!(stays(&w, 3).is_none());
        w.depth = 10;
        assert!(stays(&w, 11).is_none());
        w.depth = 26;
        Rc::make_mut(&mut w.map).stood[here - 1] = 1;
        assert!(stays(&w, 11).is_none());
    }
}
