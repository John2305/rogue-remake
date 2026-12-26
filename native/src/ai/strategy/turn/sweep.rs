//! Fill gaps between ordinary exploration and the search planner. A doorway
//! can be missed on the side facing a visited slot, or beside a partial wall.
use super::*;
use crate::ai::cognition::map::neighbours;

impl Strategy {
    /// The guard may have ruled out every unexplored door for the rest
    /// of the floor. Keep its exclusions for ordinary exploration. A
    /// separate per-door distance record bounds this last attempt even
    /// if a move fails, is interrupted, or takes us back to a prior cell.
    pub(super) fn retry_exit(
        &mut self,
        w: &World,
        tree: &Tree,
        stage: i32,
        bl: &HashSet<Goal>,
        blocked: &HashSet<usize>,
    ) -> Option<Decision> {
        if w.amulet || w.depth >= k::AMULETLEVEL || bl.is_empty() {
            return None;
        }
        let here = idx(w.me.pos);
        let fronts = w.map.frontiers();
        if fronts.iter().any(|&(i, kind, _)| {
            i != here && (kind != "door" || !bl.contains(&Goal::numbered("explore", i as i32)))
        }) {
            return None;
        }
        let danger = self.excluded_cells(w, stage, blocked)?;
        let (len, door, path) = fronts
            .into_iter()
            .filter_map(|(i, _, _)| {
                if i == here || self.route_blocked(w, tree, i) {
                    return None;
                }
                let path = tree.path_to(i)?;
                (!path.is_empty() && path.iter().all(|c| !danger.contains(c))).then_some((
                    path.len(),
                    i,
                    path,
                ))
            })
            .min()?;
        let goal = Goal::numbered("retry_door", door as i32);
        if bl.contains(&goal) || !self.closer(&goal, len as i32) {
            return None;
        }
        Some(self.step(
            w,
            &path,
            Thought::new("explore.retry_door").with("n", len),
            Some(goal),
            true,
            "explore",
        ))
    }

    fn excluded_cells(
        &self,
        w: &World,
        stage: i32,
        blocked: &HashSet<usize>,
    ) -> Option<HashSet<usize>> {
        let me = &w.me;
        let m = &w.map;
        if w.stairs.is_some()
            || stage >= 3
            || me.blind == Some(true)
            || me.halluc == Some(true)
            || me.confused == Some(true)
            || me.held == Some(true)
            || self.hunter_now.is_some()
            || w.monsters.iter().any(|mon| {
                mon.awake != Some(false)
                    && nav::chebyshev(mon.pos, me.pos) <= self.params.safe_radius
            })
        {
            return None;
        }
        let (mut unsafe_cells, rooms) = self.sleeper_zones(w);
        unsafe_cells.extend(rooms);
        unsafe_cells.extend(self.doors_to_leave(w));
        unsafe_cells.extend(blocked);
        unsafe_cells.extend(m.trap.keys());
        unsafe_cells.extend(w.monsters.iter().map(|mon| idx(mon.pos)));
        Some(unsafe_cells)
    }

    /// A passage tip can be visible but never visited. At the map edge
    /// every in-bounds neighbour may already have been in view. That makes
    /// it neither a frontier nor a stood-on search candidate. Visit it once
    /// and let the ordinary search planner handle the next decision.
    pub(super) fn visit_end(
        &mut self,
        w: &World,
        tree: &Tree,
        stage: i32,
        bl: &HashSet<Goal>,
        blocked: &HashSet<usize>,
    ) -> Option<Decision> {
        if w.depth < 2 || matches!(w.me.hunger.as_str(), "Hungry" | "Weak" | "Faint") {
            return None;
        }
        let m = &w.map;
        let unsafe_cells = self.excluded_cells(w, stage, blocked)?;
        let (len, end, path) =
            m.ground
                .iter()
                .enumerate()
                .filter_map(|(i, &ch)| {
                    if ch != '#'
                        || m.known[i] == 0
                        || m.stood[i] != 0
                        || !tree.dist.contains(i)
                        || neighbours(i).any(|j| m.near_stood[j] == 0)
                        || nav::moves(m.nav(), i, None).len() != 1
                        || !neighbours(i)
                            .any(|j| m.known[j] == 0 && !m.walkable(j) && m.searched[j] < 5)
                        || bl.contains(&Goal::at("search", pos(i)))
                        || self.route_blocked(w, tree, i)
                    {
                        return None;
                    }
                    let path = tree.path_to(i)?;
                    (!path.is_empty() && !path.iter().any(|c| unsafe_cells.contains(c)))
                        .then_some((path.len(), i, path))
                })
                .min()?;
        let goal = Goal::at("search", pos(end));
        let progress = self.closer(&goal, len as i32);
        Some(self.step(
            w,
            &path,
            Thought::new("search.deadend").with("n", len),
            Some(goal),
            progress,
            "search",
        ))
    }

    /// Nothing left on the ordinary shortlist. Check wall segments
    /// and passage sides even in previously visited rooms or mazes.
    /// Every attempt is charged to the tile being revealed. Searching
    /// from another square also consumes its allowance.
    fn residual_mass(w: &World, cell: usize) -> (i32, i32) {
        let m = &w.map;
        let (y, x) = pos(cell);
        let in_passage = matches!(m.ground[cell], '#' | '+');
        let end = in_passage && nav::moves(m.nav(), cell, None).len() <= 1;
        let mut mass = 0;
        let mut tries = 0;
        for j in neighbours(cell) {
            let (r, c) = pos(j);
            if m.walkable(j) || m.items.contains_key(&j) || m.under_mon.contains(&j) {
                continue;
            }
            let wall = m.known[j] != 0
                && match m.ground[j] {
                    '-' => y != r,
                    '|' => x != c,
                    _ => false,
                };
            // From a passage a blank can hide a door or a passage.
            // Limit sideways probing and prefer the continuation of a tip.
            let gap = in_passage && m.known[j] == 0 && m.near_stood[j] != 0 && (y == r || x == c);
            if !wall && !gap {
                continue;
            }
            let spent = i32::from(m.searched[j]);
            let (cap, weight, miss): (i32, f64, f64) = if wall || end {
                (18, 1000., 0.8)
            } else {
                (7, 200., 2. / 3.)
            };
            if spent < cap {
                mass += (weight * miss.powi(spent)).round() as i32;
                tries = tries.max(cap - spent);
            }
        }
        (mass, tries)
    }

    pub(super) fn search_residual(
        &mut self,
        w: &World,
        tree: &Tree,
        stage: i32,
        bl: &HashSet<Goal>,
        blocked: &HashSet<usize>,
    ) -> Option<Decision> {
        let m = &w.map;
        let scope = !w.amulet && (13..k::AMULETLEVEL).contains(&w.depth);
        if !scope
            || m.stairs_known
            || !w.me.hunger.is_empty()
            || truthy(w.extra.get("unseen_attack"))
            || self.unseen_flame_recent(w)
        {
            return None;
        }
        let avoid = self.excluded_cells(w, stage, blocked)?;
        let mut best = None;
        let mut score = 0;
        for (cell, &ch) in m.ground.iter().enumerate() {
            if m.known[cell] == 0
                || !matches!(ch, '.' | '#' | '+')
                || !m.walkable(cell)
                || avoid.contains(&cell)
            {
                continue;
            }
            let Some(distance) = tree.dist_to(cell) else {
                continue;
            };
            let (mass, tries) = Self::residual_mass(w, cell);
            let value = 100 * mass / (5 + distance);
            if value <= score || self.route_blocked(w, tree, cell) {
                continue;
            }
            let goal = Goal::at("search", pos(cell));
            if bl.contains(&goal) {
                continue;
            }
            let Some(path) = tree.path_to(cell) else {
                continue;
            };
            if path.iter().any(|j| avoid.contains(j)) {
                continue;
            }
            score = value;
            best = Some((goal, path, tries));
        }
        let (goal, path, tries) = best?;
        if !path.is_empty() {
            let progress = self.closer(&goal, path.len() as i32);
            return Some(self.step(
                w,
                &path,
                Thought::new("search.spot").with("n", path.len()),
                Some(goal),
                progress,
                "search",
            ));
        }
        let n = self.chunk(w, self.params.search_chunk).min(tries).max(1);
        *self.searched_at.entry(w.me.pos).or_default() += n;
        Some(decision(
            Intent::Search(n),
            Thought::new("search.seam").with("n", n),
            Some(goal),
            false,
            "search",
        ))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ai::cognition::map::LevelMap;
    use std::rc::Rc;

    fn edge() -> World {
        let mut w = World::default();
        w.depth = 17;
        w.me.pos = (11, 39);
        let mut m = LevelMap::new();
        for x in 39..=42 {
            let i = idx((11, x));
            m.known[i] = 1;
            m.ground[i] = '.';
            m.walk[i] = 1;
            m.stepok[i] = 1;
        }
        for y in 10..=12 {
            let i = idx((y, 43));
            m.known[i] = 1;
            m.ground[i] = '|';
        }
        w.map = Rc::new(m);
        w
    }

    fn last_plan(w: &World, stage: i32, blocked: &[usize]) -> Decision {
        let tree = Tree::new(w.map.nav(), idx(w.me.pos), &[], &[], false);
        Strategy::new().descend(
            w,
            &tree,
            stage,
            &HashSet::new(),
            false,
            false,
            &blocked.iter().copied().collect(),
            &HashSet::new(),
        )
    }

    #[test]
    fn an_exhausted_straight_passage_has_an_unchecked_side() {
        let mut w = edge();
        let hole = idx((12, 41));
        let m = Rc::make_mut(&mut w.map);
        m.searched.fill(40);
        m.searched[hole] = 0;
        m.near_stood[hole] = 1;
        for x in 39..=42 {
            let i = idx((11, x));
            m.ground[i] = '#';
            m.pch[i] = '#';
            m.stood[i] = 1;
        }
        let idle = |w: &World| last_plan(w, 0, &[]).rule == "fallback";
        assert_eq!(last_plan(&w, 0, &[]).intent, Intent::Step('l'));
        assert_eq!(last_plan(&w, 0, &[idx((11, 40))]).rule, "fallback");
        assert_eq!(last_plan(&w, 3, &[]).rule, "fallback");
        w.me.pos = (11, 41);
        let d = last_plan(&w, 0, &[]);
        assert!(matches!(d.intent, Intent::Search(1..)));
        assert!(!d.progress);
        assert!(!idle(&w));
        w.me.held = Some(true);
        assert!(idle(&w));
        w.me.held = Some(false);
        w.depth = 12;
        assert!(idle(&w));
        w.depth = 13;
        w.amulet = true;
        assert!(idle(&w));
        w.amulet = false;
        Rc::make_mut(&mut w.map).credit_neighbours((11, 40), 24);
        assert!(idle(&w));
    }

    #[test]
    fn fallback_rechecks_a_wall_with_few_attempts_and_stops() {
        let mut w = edge();
        w.me.pos = (11, 42);
        Rc::make_mut(&mut w.map).credit_neighbours(w.me.pos, 12);
        let d = last_plan(&w, 0, &[]);
        assert_ne!(d.rule, "fallback");
        assert!(matches!(d.intent, Intent::Search(1..)));
        Rc::make_mut(&mut w.map).credit_neighbours(w.me.pos, 12);
        assert_eq!(last_plan(&w, 0, &[]).rule, "fallback");
    }

    #[test]
    fn exhausted_doors_allow_only_strictly_shorter_safe_routes() {
        let mut w = World::default();
        let mut m = LevelMap::new();
        w.depth = 4;
        m.depth = w.depth;
        w.me.pos = (12, 47);
        let door = idx((12, 49));
        for x in 47..=49 {
            let i = idx((12, x));
            m.known[i] = 1;
            m.ground[i] = if i == door { '+' } else { '#' };
            m.walk[i] = 1;
            m.stepok[i] = 1;
            m.stood[i] = u8::from(i != door);
        }
        w.map = Rc::new(m);
        let banned = HashSet::from([Goal::numbered("explore", door as i32)]);
        let mut policy = Strategy::new();
        let mut go = |w: &World, bl: &HashSet<Goal>, blocked: &HashSet<usize>| {
            let tree = Tree::new(w.map.nav(), idx(w.me.pos), &[], &[], false);
            policy
                .descend(w, &tree, 0, bl, false, false, blocked, &HashSet::new())
                .intent
        };
        let empty = HashSet::new();
        assert_eq!(w.map.frontiers().len(), 1);
        assert_eq!(go(&w, &HashSet::new(), &empty), Intent::Search(1));
        assert_eq!(go(&w, &banned, &HashSet::from([door])), Intent::Search(1));
        assert_eq!(go(&w, &banned, &empty), Intent::Step('l'));
        assert_eq!(go(&w, &banned, &empty), Intent::Search(1));
        w.me.pos = (12, 48);
        assert_eq!(go(&w, &banned, &empty), Intent::Step('l'));
        w.me.pos = (12, 47);
        assert_eq!(go(&w, &banned, &empty), Intent::Search(1));
    }

    #[test]
    fn a_passage_at_the_edge_can_fall_between_frontiers_and_searches() {
        let mut w = World::default();
        let mut m = LevelMap::new();
        w.depth = 17;
        m.depth = w.depth;
        w.me.pos = (2, 39);
        let here = idx(w.me.pos);
        let end = idx((1, 39));
        for cell in [here, end] {
            m.known[cell] = 1;
            m.ground[cell] = '#';
            m.walk[cell] = 1;
            m.stepok[cell] = 1;
            m.near_stood[cell] = 1;
        }
        m.stood[here] = 1;
        for j in neighbours(here) {
            m.near_stood[j] = 1;
        }
        assert!(m.frontiers().is_empty());
        assert!(!m.candidates().iter().any(|c| c.spot == end));
        w.map = Rc::new(m);
        let pick = |w: &World| {
            let tree = Tree::new(w.map.nav(), here, &[], &[], false);
            Strategy::new().visit_end(w, &tree, 0, &HashSet::new(), &HashSet::new())
        };
        assert_eq!(pick(&w).unwrap().intent, Intent::Step('k'));
        let fallback = |w: &World, starving: bool| {
            let tree = Tree::new(w.map.nav(), here, &[], &[], false);
            let mut policy = Strategy::new();
            let empty = HashSet::new();
            policy
                .descend(
                    w,
                    &tree,
                    0,
                    &HashSet::new(),
                    starving,
                    false,
                    &empty,
                    &empty,
                )
                .intent
        };
        assert_eq!(fallback(&w, true), Intent::Search(1));
        assert_eq!(fallback(&w, false), Intent::Step('k'));
        Rc::get_mut(&mut w.map).unwrap().stood[end] = 1;
        assert!(pick(&w).is_none());
        assert!(matches!(fallback(&w, false), Intent::Search(_)));
    }
}
