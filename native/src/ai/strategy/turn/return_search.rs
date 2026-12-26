//! Revisit reachable, lightly searched walls and passage ends on the way home.
use super::*;

impl Strategy {
    pub(super) fn return_search(&mut self, w: &World) -> Option<Decision> {
        if w.stairs == Some(w.me.pos)
            || w.me.blind == Some(true)
            || w.me.confused == Some(true)
            || w.me.halluc == Some(true)
            || w.me.held == Some(true)
            || truthy(w.extra.get("unseen_attack"))
            || w.monsters
                .iter()
                .any(|m| m.awake != Some(false) && nav::chebyshev(m.pos, w.me.pos) <= 5)
        {
            return None;
        }
        let m = &w.map;
        let blocked: Vec<_> = w
            .monsters
            .iter()
            .map(|x| idx(x.pos))
            .chain(self.no_touch.iter().copied())
            .collect();
        let tree = Tree::new(m.nav(), idx(w.me.pos), &blocked, &[], false);
        if w.stairs.is_some_and(|s| tree.path_to(idx(s)).is_some()) {
            return None;
        }
        // After ordinary exploration and wall search have both failed,
        // check the uncovered side of a known trap. Target only traps we
        // have not yet stepped on, while healthy and free of close threats.
        if w.level_turns >= 800 && w.me.hp * 3 >= w.me.max_hp * 2 && w.me.hp > 20 {
            let brave = Tree::new(m.nav(), idx(w.me.pos), &blocked, &[], true);
            let goal = brave
                .dist
                .iter()
                .filter(|&(i, _)| {
                    m.known_trap(i)
                        && m.stood[i] == 0
                        && i != idx(w.me.pos)
                        && !self.blacklist.contains(&Goal::at("search", pos(i)))
                        && nav::DIR_KEYS.iter().any(|&((dy, dx), _)| {
                            let (y, x) = pos(i);
                            let (y, x) = (y + dy, x + dx);
                            (1..=22).contains(&y)
                                && (0..80).contains(&x)
                                && m.known[idx((y, x))] == 0
                        })
                })
                .min_by_key(|&(i, &d)| (d, i))
                .map(|(i, _)| i);
            if let Some(i) = goal
                && let Some(path) = brave.path_to(i)
                && let Some(&j) = path.first()
                && let Some(dir) = nav::dir_key(w.me.pos, pos(j))
            {
                return Some(decision(
                    Intent::Step(dir),
                    Thought::new("search.spot").with("n", path.len()),
                    Some(Goal::at("search", pos(i))),
                    false,
                    "search",
                ));
            }
        }
        let (i, _) = tree
            .dist
            .iter()
            .filter_map(|(i, &steps)| {
                let p = pos(i);
                if m.known_trap(i) || self.blacklist.contains(&Goal::at("search", p)) {
                    return None;
                }
                let cost = nav::DIR_KEYS
                    .iter()
                    .filter_map(|&((dy, dx), _)| {
                        let (y, x) = (p.0 + dy, p.1 + dx);
                        if !(1..=22).contains(&y) || !(0..80).contains(&x) {
                            return None;
                        }
                        let j = idx((y, x));
                        if m.walkable(j) {
                            return None;
                        }
                        let penalty = match m.pch[j] {
                            '-' | '|' => 0,
                            ' ' if m.pch[i] == '#' => 3,
                            _ => return None,
                        };
                        Some(i32::from(m.searched[j]) * 4 + penalty)
                    })
                    .min()?;
                Some((i, cost + steps))
            })
            .min_by_key(|&(i, cost)| (cost, i))?;
        let goal = Some(Goal::at("search", pos(i)));
        let path = tree.path_to(i)?;
        if let Some(&next) = path.first() {
            let key = nav::dir_key(w.me.pos, pos(next))?;
            Some(decision(
                Intent::Step(key),
                Thought::new("search.spot").with("n", path.len()),
                goal,
                false,
                "search",
            ))
        } else {
            Some(decision(
                Intent::Search(3),
                Thought::new("search.sweep").with("n", 3),
                goal,
                false,
                "search",
            ))
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::rc::Rc;

    #[test]
    fn an_unvisited_trap_can_hide_the_last_unexplored_room() {
        let mut w = World {
            amulet: true,
            level_turns: 850,
            extra: Value::object(),
            ..Default::default()
        };
        w.me.pos = (10, 20);
        w.me.hp = 40;
        w.me.max_hp = 60;
        let m = Rc::make_mut(&mut w.map);
        for p in [(10, 20), (10, 21)] {
            m.known[idx(p)] = 1;
            m.walk[idx(p)] = 1;
            m.stepok[idx(p)] = 1;
        }
        m.set_trap(idx((10, 21)), None);
        let mut p = Strategy::new();
        assert!(matches!(
            p.return_search(&w).unwrap().intent,
            Intent::Step('l')
        ));
        w.level_turns = 20;
        assert!(p.return_search(&w).is_none());
        w.level_turns = 850;
        Rc::make_mut(&mut w.map).stood[idx((10, 21))] = 1;
        assert!(p.return_search(&w).is_none());
    }

    #[test]
    fn a_wall_searched_often_gives_way_to_an_unsearched_one() {
        let mut w = World {
            amulet: true,
            extra: Value::object(),
            ..Default::default()
        };
        w.me.pos = (6, 3);
        let m = Rc::make_mut(&mut w.map);
        for x in 3..=7 {
            m.walk[idx((6, x))] = 1;
            m.pch[idx((6, x))] = '.';
        }
        m.pch[idx((6, 2))] = '|';
        m.pch[idx((6, 8))] = '|';
        m.searched[idx((6, 2))] = 25;
        let mut p = Strategy::new();
        assert!(matches!(
            p.return_search(&w).unwrap().intent,
            Intent::Step('l')
        ));
        w.me.pos = (6, 7);
        assert!(matches!(
            p.return_search(&w).unwrap().intent,
            Intent::Search(3)
        ));
        w.stairs = Some((6, 4));
        assert!(p.return_search(&w).is_none());
        w.stairs = Some((11, 12));
        w.me.pos = (6, 3);
        assert!(matches!(
            p.return_search(&w).unwrap().intent,
            Intent::Step('l')
        ));
    }
}
