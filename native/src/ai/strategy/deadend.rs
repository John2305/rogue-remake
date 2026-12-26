//! While the stairs are unknown, search a dead end or a door with nothing behind it on the spot,
//! before walking off to the next unexplored place. Deep levels only (`DEADEND_FROM`).
use super::explore::dec;
use super::turn::Strategy;
use crate::ai::act::{Decision, Goal, Intent, Thought};
use crate::ai::model::World;
use crate::ai::nav::idx;

/// First level where dead ends are searched on the spot. A door becomes a secret door and a
/// passage cell a hidden one only after `rnd(10) + 1 < level` (`door()` and `putpass()` in
/// passages.c), which always holds from level 11. On shallow levels the search gained nothing.
pub const DEADEND_FROM: i32 = 13;

impl Strategy {
    pub(super) fn stair_trial(w: &World) -> bool {
        w.depth >= DEADEND_FROM || w.amulet
    }

    // Re-evaluate after each search. A newly opened passage, a monster
    // or a revealed door should stop the sequence on that very turn.
    pub(super) fn search_arrival(&mut self, w: &World) -> Option<Decision> {
        let m = &w.map;
        let here = idx(w.me.pos);
        if !Self::stair_trial(w)
            || w.stairs.is_some()
            || m.stairs_known
            || !matches!(m.ground[here], '#' | '+')
            || [w.me.blind, w.me.halluc, w.me.confused, w.me.held].contains(&Some(true))
            || w.monsters
                .iter()
                .any(|a| crate::ai::nav::chebyshev(w.me.pos, a.pos) <= 1)
            || m.ground[here] == '#' && crate::ai::nav::moves(m.nav(), here, None).len() > 1
        {
            return None;
        }
        // Maze tips are kind E. Only a passage tip (A) or a door
        // with a missing outside connection (B) earns this stop.
        let c = m
            .candidates()
            .into_iter()
            .find(|c| c.spot == here && matches!(c.kind, 'A' | 'B'))?;
        let done = c.cover.iter().map(|&j| i32::from(m.searched[j])).min()?;
        (done < 12).then(|| self.search_on_the_spot(w, c.kind, done, 1))
    }

    pub(super) fn search_on_the_spot(
        &mut self,
        w: &World,
        kind: char,
        done: i32,
        count: i32,
    ) -> Decision {
        let me = &w.me;
        *self.searched_at.entry(me.pos).or_default() += count;
        let id = match kind {
            'B' => "search.door_out",
            'C' => "search.wall",
            _ => "search.gap",
        };
        dec(
            Intent::Search(count),
            Thought::new(id).with("n", done + count),
            Goal::at("search", me.pos),
            true,
            "search",
            None,
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ai::cognition::map::LevelMap;
    use crate::ai::nav::Pos;
    use std::rc::Rc;

    /// A corridor along row 9, walked from its east end, that ends at (9,51). The only other
    /// place left to explore is a door near the east end.
    fn corridor(hero: Pos, depth: i32) -> World {
        let mut m = LevelMap::new();
        m.depth = depth;
        for x in 51..=60 {
            let i = idx((9, x));
            m.known[i] = 1;
            m.ground[i] = '#';
            m.pch[i] = '#';
            m.walk[i] = 1;
            m.stepok[i] = 1;
            m.stood[i] = 1;
        }
        for x in 50..=61 {
            for y in 8..=10 {
                m.near_stood[idx((y, x))] = 1;
            }
        }
        let door = idx((12, 62));
        m.known[door] = 1;
        m.ground[door] = '+';
        m.pch[door] = '+';
        m.walk[door] = 1;
        m.stepok[door] = 1;
        m.here = Some(idx(hero));
        let mut w = World::default();
        w.depth = depth;
        w.me.pos = hero;
        w.me.hp = 20;
        w.me.max_hp = 20;
        w.map = Rc::new(m);
        w
    }

    #[test]
    fn a_dead_end_is_searched_twelve_times_one_turn_at_a_time() {
        let mut w = corridor((9, 51), DEADEND_FROM);
        let mut s = Strategy::new();
        for n in [0, 10, 11, 12] {
            Rc::make_mut(&mut w.map).searched.fill(n);
            let action = s.search_arrival(&w).map(|d| d.intent);
            assert_eq!(
                action,
                (n < 12).then_some(Intent::Search(1)),
                "after {n} searches"
            );
        }
        assert_eq!(s.searched_at.get(&(9, 51)).copied(), Some(3));
    }

    #[test]
    fn a_passage_that_goes_on_is_not_searched() {
        let mut s = Strategy::new();
        assert!(s.search_arrival(&corridor((9, 55), DEADEND_FROM)).is_none());
        // The searches opened the next cell of the passage.
        let mut w = corridor((9, 51), DEADEND_FROM);
        let m = Rc::make_mut(&mut w.map);
        let i = idx((9, 50));
        m.ground[i] = '#';
        m.known[i] = 1;
        m.walk[i] = 1;
        m.version += 1;
        assert!(s.search_arrival(&w).is_none());
    }

    #[test]
    fn dead_ends_are_searched_on_deep_levels_and_on_the_way_up() {
        let mut s = Strategy::new();
        for depth in [1, 5, 12] {
            let mut w = corridor((9, 51), depth);
            assert!(s.search_arrival(&w).is_none(), "searched on level {depth}");
            // Level 1 never hides a passage, so there is nothing to look for on the way up.
            w.amulet = true;
            assert_eq!(s.search_arrival(&w).is_some(), depth > 1, "level {depth}");
        }
    }

    #[test]
    fn known_stairs_stop_the_search() {
        let mut w = corridor((9, 51), DEADEND_FROM);
        w.stairs = Some((9, 56));
        assert!(Strategy::new().search_arrival(&w).is_none());
    }
}
