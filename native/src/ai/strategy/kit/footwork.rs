//! Forecast a few alternating blows using only the remembered walking
//! graph. A pursuer may disagree with the projection. Beat checks the
//! actual next observation, even for a turn or a change of direction.
use super::*;

type Rank = (i32, i32);

fn squared(a: Pos, b: Pos) -> i32 {
    (a.0 - b.0).pow(2) + (a.1 - b.1).pow(2)
}

impl Strategy {
    pub(in crate::ai::strategy) fn turn_in_passage(
        w: &World,
        enemy: Pos,
        here: Pos,
        to: Pos,
    ) -> bool {
        let map = &w.map;
        w.depth >= 13
            && nav::adjacent(to, enemy)
            && !nav::can_step(map.nav(), enemy, to)
            && nav::can_step(map.nav(), here, to)
            && [here, to].iter().all(|&p| {
                let c = idx(p);
                map.known[c] != 0 && map.walkable(c) && matches!(map.ground[c], '#' | '+')
            })
    }

    fn room_to_step(&self, w: &World, m: &Mon, j: usize) -> bool {
        let map = &w.map;
        map.known[j] != 0
            && !map.known_trap(j)
            && !map.trap.contains_key(&j)
            && !self.no_touch.contains(&j)
            && !map.items.contains_key(&j)
            && matches!(map.ground[j], '.' | '#' | '+')
            && !w
                .monsters
                .iter()
                .any(|x| x.ident != m.ident && nav::chebyshev(x.pos, pos(j)) <= 2)
    }

    // Estimate where a single ordinary pursuer can end up. The hero's
    // current square is about to be vacant and is usually the best step.
    // Do not assume a particular result when two replies are equally close.
    fn follow_to(w: &World, m: &Mon, enemy: Pos, j: usize) -> Option<Pos> {
        let mut nearest = i32::MAX;
        let mut reply = None;
        for cell in nav::moves(w.map.nav(), idx(enemy), None) {
            if cell == j
                || w.monsters
                    .iter()
                    .any(|n| n.ident != m.ident && idx(n.pos) == cell)
            {
                continue;
            }
            let d = squared(pos(cell), pos(j));
            if d < nearest {
                nearest = d;
                reply = Some(pos(cell));
            } else if d == nearest {
                reply = None;
            }
        }
        reply.filter(|&p| nav::can_step(w.map.nav(), p, pos(j)))
    }

    // Return the number of safe pursuit steps and of previously walked
    // squares on one short route. Re-plan on every real movement.
    fn retreat_value(
        &self,
        w: &World,
        m: &Mon,
        here: Pos,
        enemy: Pos,
        j: usize,
        steps: i32,
    ) -> Option<Rank> {
        let to = pos(j);
        if to == enemy
            || !self.room_to_step(w, m, j)
            || nav::chebyshev(to, enemy) != 2 && !Self::turn_in_passage(w, enemy, here, to)
        {
            return None;
        }
        let new = Self::follow_to(w, m, enemy, j)?;
        let used = i32::from(w.map.stood[j] != 0);
        let mut best = (0, 0);
        if steps > 1 {
            for c in nav::moves(w.map.nav(), j, None) {
                if let Some(r) = self.retreat_value(w, m, to, new, c, steps - 1) {
                    best = best.max(r);
                    if best == (steps - 1, steps - 1) {
                        break;
                    }
                }
            }
        }
        Some((1 + best.0, used + best.1))
    }

    pub(super) fn try_corner(
        &self,
        w: &World,
        m: &Mon,
        ordinary: Option<usize>,
    ) -> Option<(usize, &'static str)> {
        if self.stage != 0 || w.depth < 13 {
            return None;
        }
        let extend = (17..k::AMULETLEVEL).contains(&w.depth) && !w.amulet;
        if !extend && ordinary.is_some() {
            return None;
        }
        let start = w.me.pos;
        let mut best = None;
        let mut score = (0, 0);
        if let Some(j) = ordinary {
            score = self
                .retreat_value(w, m, start, m.pos, j, 4)
                .unwrap_or((1, 0));
            if score.0 >= 3 {
                return None;
            }
        }
        for j in nav::moves(w.map.nav(), idx(start), None) {
            if Some(j) == ordinary {
                continue;
            }
            let bend = Self::turn_in_passage(w, m.pos, start, pos(j));
            if !bend && !extend {
                continue;
            }
            let Some(value) = self.retreat_value(w, m, start, m.pos, j, 4) else {
                continue;
            };
            if value.0 < 2 && (!bend || w.map.stood[j] == 0) {
                continue;
            }
            if value > score && (best.is_some() || value.0 > score.0) {
                best = Some((j, if bend { "bend" } else { "path" }));
                score = value;
            }
        }
        best
    }

    // In an open room, a free swing can be spent changing sides when
    // the wall behind the player would otherwise end the fight.
    pub(super) fn try_wheel(&self, w: &World, m: &Mon) -> Option<usize> {
        let me = &w.me;
        if w.amulet
            || !(17..k::AMULETLEVEL).contains(&w.depth)
            || self.stage != 0
            || me.hp < 2
            || !me.hunger.is_empty()
            || w.map.ground[idx(me.pos)] != '.'
            || !nav::can_step(w.map.nav(), m.pos, me.pos)
            || w.stairs == Some(me.pos)
            || m.hp.hi <= 2.
        {
            return None;
        }
        let candidates = nav::moves(w.map.nav(), idx(me.pos), None);
        if candidates.iter().any(|&j| {
            self.retreat_value(w, m, me.pos, m.pos, j, 2)
                .is_some_and(|r| r.0 >= 2)
        }) {
            return None;
        }
        candidates
            .into_iter()
            .filter_map(|j| {
                if !self.room_to_step(w, m, j)
                    || w.map.ground[j] != '.'
                    || !nav::can_step(w.map.nav(), m.pos, pos(j))
                {
                    return None;
                }
                let best = nav::moves(w.map.nav(), j, None)
                    .into_iter()
                    .filter_map(|next| self.retreat_value(w, m, pos(j), m.pos, next, 4))
                    .max()?;
                (best.0 >= 3).then(|| (best, w.map.stood[j] != 0, std::cmp::Reverse(j)))
            })
            .max()
            .map(|(_, _, a)| a.0)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::rc::Rc;

    #[test]
    fn estimate_counts_only_safe_known_moves_and_the_vacated_square_opens() {
        let mut w = World {
            depth: 20,
            ..World::default()
        };
        w.me.pos = (7, 13);
        let m = Mon {
            pos: (7, 12),
            ident: 6,
            ..Mon::default()
        };
        w.monsters.push(m.clone());
        let map = Rc::make_mut(&mut w.map);
        for x in 12..=17 {
            let j = idx((7, x));
            map.walk[j] = 1;
            map.known[j] = 1;
            map.stepok[j] = 1;
            map.ground[j] = '#';
            map.stood[j] = 1;
        }
        let mut s = Strategy::new();
        let next = idx((7, 14));
        assert_eq!(Strategy::follow_to(&w, &m, m.pos, next), Some(w.me.pos));
        assert_eq!(
            s.retreat_value(&w, &m, w.me.pos, m.pos, next, 4),
            Some((4, 4))
        );
        assert_eq!(s.try_corner(&w, &m, Some(next)), None);
        assert_eq!(s.try_corner(&w, &m, None), Some((next, "path")));
        s.no_touch.insert(idx((7, 15)));
        assert_eq!(s.try_corner(&w, &m, None), None);
        s.no_touch.clear();
        Rc::make_mut(&mut w.map).known[next] = 0;
        assert_eq!(s.try_corner(&w, &m, None), None);
    }
}
