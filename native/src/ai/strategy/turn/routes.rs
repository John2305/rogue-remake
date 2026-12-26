//! Route safety, lines of fire and dangerous terrain.
use super::*;
pub(super) fn around((y, x): Pos) -> impl Iterator<Item = usize> {
    (y - 1..=y + 1)
        .flat_map(move |yy| (x - 1..=x + 1).filter_map(move |xx| nav::ring_cell((yy, xx))))
}
fn occupied(w: &World) -> HashSet<usize> {
    w.monsters.iter().map(|m| idx(m.pos)).collect()
}
pub(super) fn list(cells: &HashSet<usize>) -> Vec<usize> {
    cells.iter().copied().collect()
}
impl Strategy {
    pub fn away_cell(&self, w: &World) -> Option<usize> {
        let occ = occupied(w);
        nav::moves(w.map.nav(), idx(w.me.pos), None)
            .into_iter()
            .filter(|j| {
                !occ.contains(j)
                    && !w.map.trap.contains_key(j)
                    && !w
                        .monsters
                        .iter()
                        .any(|m| nav::chebyshev(pos(*j), m.pos) <= 1)
            })
            .min()
    }
    pub fn strict_ok(&mut self, w: &World, chasers: &[&Mon], path: &[usize]) -> bool {
        for m in chasers {
            let dm = nav::dist_map(w.map.nav(), idx(m.pos), &[], &[], true);
            let v = self.speed_x(m);
            if path.iter().enumerate().any(|(i, &c)| {
                dm.get(c)
                    .is_some_and(|&d| f64::from(d) <= (i + 1) as f64 * v)
            }) {
                return false;
            }
        }
        true
    }
    fn committed(&self, w: &World, tgt: &Mon, danger: &HashSet<usize>) -> Option<Vec<usize>> {
        let p = self.flee_path.as_deref()?;
        if self.flee_from != Some(tgt.ident) {
            return None;
        }
        let here = idx(w.me.pos);
        let p = &p[p.iter().position(|&c| c == here).map_or(0, |i| i + 1)..];
        if p.is_empty()
            || p.last().copied() != w.stairs.map(idx)
            || !nav::can_step(w.map.nav(), w.me.pos, pos(p[0]))
            || p.iter().any(|c| danger.contains(c))
        {
            return None;
        }
        Some(p.to_vec())
    }
    pub fn flee_route(&self, w: &World, tgt: &Mon) -> (Option<Vec<usize>>, bool) {
        let Some(stairs) = w.stairs else {
            return (None, false);
        };
        let mut danger = HashSet::new();
        for m in &w.monsters {
            if m.awake == Some(false) {
                danger.insert(idx(m.pos));
            } else {
                danger.extend(around(m.pos));
            }
        }
        let here = idx(w.me.pos);
        danger.remove(&here);
        if let Some(p) = self.committed(w, tgt, &danger) {
            return (Some(p), true);
        }
        (
            nav::path(
                w.map.nav(),
                here,
                &[idx(stairs)],
                &list(&danger),
                &[],
                Traps::Avoid,
            ),
            false,
        )
    }
    pub fn route_blocked(&self, w: &World, tree: &Tree, goal: usize) -> bool {
        if self.feared.is_empty() {
            return false;
        }
        let cells = tree.path_to(goal).unwrap_or_default();
        w.monsters.iter().any(|m| {
            self.feared.contains_key(&m.ident)
                && m.awake != Some(false)
                && std::iter::once(goal)
                    .chain(cells.iter().copied())
                    .any(|c| nav::chebyshev(pos(c), m.pos) <= self.params.route_danger)
        })
    }
    pub fn walls_never(&self, w: &World) -> HashSet<usize> {
        w.monsters
            .iter()
            .filter(|m| {
                (m.awake == Some(false) || m.held == Some(true))
                    && self.duel(w, &[m], true).p_win < self.params.never_block_p
            })
            .map(|m| idx(m.pos))
            .collect()
    }
    pub fn walls(&self, w: &World) -> HashSet<usize> {
        let mut walls = HashSet::new();
        let need = self.need(w);
        for m in &w.monsters {
            if (m.awake != Some(false) && kind(m) != 'F') || self.duel(w, &[m], true).p_win >= need
            {
                continue;
            }
            if kind(m) == 'F' {
                walls.extend(around(m.pos));
            } else {
                walls.insert(idx(m.pos));
            }
        }
        walls.remove(&idx(w.me.pos));
        walls
    }
    pub fn doors_to_leave(&self, w: &World) -> HashSet<usize> {
        if !self.kit_has(w, '?', k::S_SCARE) || !self.deep_is_cut(w) {
            return HashSet::new();
        }
        w.map
            .pch
            .iter()
            .enumerate()
            .filter_map(|(i, &c)| (c == '+').then_some(i))
            .collect()
    }
    pub fn sleeper_zones(&self, w: &World) -> (HashSet<usize>, HashSet<usize>) {
        let mut halo = HashSet::new();
        let mut room = HashSet::new();
        if self.kit_wearing_stealth(w) {
            return (halo, room);
        }
        let need = self.need(w);
        let rect = |r: (i32, i32, i32, i32)| {
            (r.0..r.0 + r.2).flat_map(move |y| (r.1..r.1 + r.3).map(move |x| idx((y, x))))
        };
        if w.me.blind != Some(true) && w.me.halluc != Some(true) {
            for m in &w.monsters {
                if kind(m) != 'M'
                    || m.awake == Some(false)
                    || m.cancelled == Some(true)
                    || m.gazed == Some(true)
                    || m.disguised
                {
                    continue;
                }
                if let Some((i, &r)) = w
                    .rooms
                    .iter()
                    .enumerate()
                    .find(|(_, r)| in_room(m.pos, **r))
                    && w.room_dark.get(i) == Some(&false)
                    && !in_room(w.me.pos, r)
                {
                    room.extend(rect(r))
                }
            }
        }
        for m in &w.monsters {
            if m.awake != Some(false)
                || m.held == Some(true)
                || m.disguised
                || kind(m) == 'F'
                || (!self.deep_mean(m))
                || self.duel(w, &[m], true).p_win >= need
            {
                continue;
            }
            halo.extend(around(m.pos));
            if let Some(&r) = w.rooms.iter().find(|&&r| in_room(m.pos, r))
                && !in_room(w.me.pos, r)
            {
                room.extend(rect(r))
            }
        }
        halo.remove(&idx(w.me.pos));
        (halo, room)
    }
    pub fn clear(w: &World, a: Pos, b: Pos) -> bool {
        let dy = (b.0 - a.0).signum();
        let dx = (b.1 - a.1).signum();
        let n = nav::chebyshev(a, b);
        (1..n).all(|i| !" |-+".contains(w.map.pch[idx((a.0 + dy * i, a.1 + dx * i))]))
    }
    pub fn in_fire(&self, w: &World, src: Pos, dst: Pos) -> bool {
        k::flame_reach(src, dst) && Self::clear(w, src, dst)
    }
    pub fn fire_steps(&self, w: &World, m: &Mon, p: &[usize]) -> i32 {
        let room = w.rooms.iter().find(|&&r| in_room(m.pos, r));
        p.iter()
            .copied()
            .map(pos)
            .filter(|&c| {
                room.map_or_else(
                    || !w.rooms.iter().any(|&r| in_room(c, r)),
                    |&r| in_room(c, r),
                ) && self.in_fire(w, m.pos, c)
            })
            .count() as i32
    }
    pub fn line(&self, w: &World, target: Pos, src: Option<Pos>) -> Option<char> {
        let s = src.unwrap_or(w.me.pos);
        let dy = target.0 - s.0;
        let dx = target.1 - s.1;
        if (dy == 0 && dx == 0) || (dy != 0 && dx != 0 && dy.abs() != dx.abs()) {
            return None;
        }
        let (sy, sx) = (dy.signum(), dx.signum());
        for i in 1..nav::chebyshev(s, target) {
            let p = (s.0 + i * sy, s.1 + i * sx);
            let c = w.map.pch[idx(p)];
            if " |-+".contains(c) || c.is_ascii_alphabetic() || w.mon_at(p).is_some() {
                return None;
            }
        }
        nav::dir_key(s, (s.0 + sy, s.1 + sx))
    }
    pub fn trap_note(&self, w: &World, path: &[usize], th: Thought) -> Thought {
        if path.is_empty()
            || !w
                .map
                .trap
                .keys()
                .any(|&i| nav::chebyshev(pos(i), w.me.pos) <= 1)
        {
            return th;
        }
        let alt = nav::path(
            w.map.nav(),
            idx(w.me.pos),
            &[*path.last().unwrap()],
            &list(&occupied(w)),
            &[],
            Traps::Ok,
        );
        if let Some(first) = alt.as_deref().and_then(|p| p.first())
            && *first != path[0]
            && w.map.trap.contains_key(first)
        {
            return Thought::new("avoid.trap");
        }
        th
    }
    pub fn beat_route(&mut self, w: &World, chasers: &[&Mon]) -> Option<Vec<usize>> {
        let stair = idx(w.stairs?);
        let p = self.flee_route(w, chasers.first()?).0?;
        if p.is_empty() {
            return None;
        }
        for m in chasers {
            if let Some(&d) = nav::dist_map(w.map.nav(), idx(m.pos), &[], &[], true).get(stair)
                && d <= p.len() as i32 * self.speed(m)
            {
                return None;
            }
        }
        Some(p)
    }
    pub fn beat(&mut self, w: &World, chasers: &[&Mon], p: i32, tgt: &Mon) -> Option<Decision> {
        let path = self.beat_route(w, chasers)?;
        let stairs = w.stairs?;
        self.flee_from = Some(tgt.ident);
        self.flee_path = Some(path.clone());
        self.feared.entry(tgt.ident).or_insert(w.turn);
        self.commit_to_exit(w, "stairs", tgt, idx(stairs), p);
        let g = Goal::at("flee", stairs);
        let closer = self.closer(&g, path.len() as i32);
        let th = Thought::new("flee.beat")
            .with("m", tgt.kind)
            .with("p", p)
            .with("n", path.len());
        Some(self.step(w, &path, th, Some(g), closer, "flee"))
    }
    pub fn quiet_path(
        &self,
        w: &World,
        tree: &Tree,
        it: &FloorItem,
        halo: &HashSet<usize>,
        room: &HashSet<usize>,
        value: f64,
        blocked: &HashSet<usize>,
        only_food: bool,
    ) -> Option<Vec<usize>> {
        let gi = idx(it.pos);
        if it.cls == ',' || (only_food && it.cls == ':') {
            return tree.path_to(gi);
        }
        let strict = it.cls == '*'
            || (it.cls == ')' && it.which == Some(k::ARROW))
            || (it.cls != ':' && value < self.params.risk_value as f64);
        if halo.contains(&gi) || (strict && room.contains(&gi)) {
            return None;
        }
        let mut avoid = blocked.clone();
        avoid.extend(halo);
        if strict {
            avoid.extend(room)
        }
        nav::path(
            w.map.nav(),
            idx(w.me.pos),
            &[gi],
            &list(&avoid),
            &[],
            Traps::Never,
        )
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
        w.stairs = Some((1, 6));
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
    fn the_squares_around_an_edge_square_stay_on_the_map() {
        let ring: HashSet<usize> = around((1, 0)).collect();
        assert!(ring.iter().all(|&i| i < CELLS), "{ring:?}");
        // The square at x = -1 of row 0 has no number and is left out. On the other rows it is
        // the last column of the row above.
        let want: HashSet<usize> = [0, 1, 79, 80, 81, 159, 160, 161].into_iter().collect();
        assert_eq!(ring, want);
    }

    #[test]
    fn a_monster_at_the_edge_does_not_block_the_way_to_the_stairs() {
        let w = corner();
        let p = Strategy::new();
        let (path, committed) = p.flee_route(&w, &w.monsters[0]);
        assert_eq!(path, Some(vec![82, 83, 84, 85, 86]));
        assert!(!committed);
    }
}
