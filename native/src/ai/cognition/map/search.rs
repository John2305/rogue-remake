//! Search candidates inferred from screen memory, doors, passages and inferred rooms.
use super::*;

pub type Frontier = (usize, &'static str, i32);
#[derive(Clone, Debug, PartialEq)]
pub struct Candidate {
    pub spot: usize,
    /// Why here: A dead end of a passage, B door with nothing behind it, C wall of a room, E dead end
    /// in a maze, M rim of a maze, S anything else that is left.
    pub kind: char,
    pub conf: f64,
    pub hid: Option<usize>,
    pub cover: Vec<usize>,
    pub limit: i32,
    pub exp: i32,
    pub wall: Option<(i32, i32)>,
    pub done: i32,
    pub lim: i32,
}
impl Candidate {
    fn new(
        spot: usize,
        kind: char,
        conf: f64,
        hid: Option<usize>,
        cover: Vec<usize>,
        limit: i32,
        exp: i32,
    ) -> Self {
        Self {
            spot,
            kind,
            conf,
            hid,
            cover,
            limit,
            exp,
            wall: None,
            done: 0,
            lim: 0,
        }
    }
}
#[derive(Clone, Debug)]
pub(super) struct CandidateCache {
    version: u64,
    searched: Vec<u8>,
    depth: i32,
    here: Option<usize>,
    maze_whole: bool,
    inputs: CandidateInputs,
    result: Vec<Candidate>,
}
/// Everything `build_candidates` reads besides the cache key (depth and the hero's cell). It
/// never reads the search counts: each `s` raises the counts around the hero, so with them in
/// the key a rest in place would rebuild the same list every turn.
#[derive(Clone, Debug, Default)]
pub(super) struct CandidateInputs {
    known: Vec<u8>,
    ground: Vec<char>,
    stood: Vec<u8>,
    near_stood: Vec<u8>,
    walk: Vec<u8>,
    stepok: Vec<u8>,
    trap_mask: Vec<bool>,
    items: BTreeMap<usize, char>,
    room_rects: Vec<Rect>,
    room_sure: Vec<bool>,
    room_slots: Vec<i32>,
}
impl CandidateInputs {
    fn of(m: &LevelMap) -> Self {
        Self {
            known: m.known.clone(),
            ground: m.ground.clone(),
            stood: m.stood.clone(),
            near_stood: m.near_stood.clone(),
            walk: m.walk.clone(),
            stepok: m.stepok.clone(),
            trap_mask: m.trap_mask.clone(),
            items: m.items.clone(),
            room_rects: m.room_rects.clone(),
            room_sure: m.room_sure.clone(),
            room_slots: m.room_slots.clone(),
        }
    }
    fn same(&self, m: &LevelMap) -> bool {
        self.known == m.known
            && self.ground == m.ground
            && self.stood == m.stood
            && self.near_stood == m.near_stood
            && self.walk == m.walk
            && self.stepok == m.stepok
            && self.trap_mask == m.trap_mask
            && self.items == m.items
            && self.room_rects == m.room_rects
            && self.room_sure == m.room_sure
            && self.room_slots == m.room_slots
    }
}
impl LevelMap {
    pub(super) fn seen_cell(&self, j: usize) -> bool {
        self.known[j] != 0
            || self.items.contains_key(&j)
            || (self.walkable(j) && self.under_mon.contains(&j))
    }
    pub fn frontiers(&self) -> Vec<Frontier> {
        let rel = self.relevant_only();
        if let Some((v, stairs, swept, out)) = &*self.front_cache.borrow() {
            if *v == self.version && *stairs == self.stairs_known && *swept == rel {
                return out.clone();
            }
        }
        let mut out = Vec::new();
        let sweep = rel.then(|| self.sweep());
        // Only items can make an unknown tile a frontier. Visit those by
        // index so blank cells don't each need a tree lookup. The final
        // sort below preserves the same exploration order.
        for &i in self.items.keys() {
            if (W..23 * W).contains(&i)
                && self.known[i] == 0
                && self.stood[i] == 0
                && neighbours(i).any(|j| self.near_stood[j] == 0)
                && neighbours(i).any(|j| !self.seen_cell(j))
            {
                out.push((i, "item", slot_of(pos(i))));
            }
        }
        for i in W..23 * W {
            if self.known[i] == 0 {
                continue;
            }
            let stood = self.stood[i] != 0;
            let kind = match self.ground[i] {
                '#' if !stood && neighbours(i).any(|j| self.near_stood[j] == 0) => Some("passage"),
                '+' if !stood => Some("door"),
                '.' | '%' | '^' if neighbours(i).any(|j| !self.seen_cell(j)) => {
                    // Unseen cells on a wall that cannot hold a door do not count.
                    if sweep.as_ref().is_some_and(|s| s.counts(self, i) == (0, 0)) {
                        None
                    } else {
                        Some("room")
                    }
                }
                _ => None,
            };
            if let Some(k) = kind {
                out.push((i, k, slot_of(pos(i))));
            }
        }
        if !self.stairs_known {
            for &i in &self.halu_dirty {
                if self.walkable(i) && self.stood[i] == 0 && !out.iter().any(|t| t.0 == i) {
                    out.push((i, "item", slot_of(pos(i))));
                }
            }
            if out.is_empty() {
                for &i in &self.under_mon {
                    if self.known[i] == 0 && self.walkable(i) && self.stood[i] == 0 {
                        out.push((i, "mon", slot_of(pos(i))));
                    }
                }
            }
        }
        out.sort();
        self.front_cache
            .replace(Some((self.version, self.stairs_known, rel, out.clone())));
        out
    }
    pub fn maze_slots(&self) -> BTreeSet<i32> {
        let mut count = [0; 9];
        let mut bad = [false; 9];
        for i in W..23 * W {
            if self.known[i] == 0 {
                continue;
            }
            let p = pos(i);
            let s = slot_of(p);
            let (y, x, ye, xe) = slot_box(s);
            if !(y - 1..=ye).contains(&p.0) || !(x - 1..=xe).contains(&p.1) {
                continue;
            }
            match self.ground[i] {
                '#' => count[s as usize] += 1,
                '-' | '|' | '.' => bad[s as usize] = true,
                _ => {}
            }
        }
        (0..9)
            .filter(|&i| !bad[i] && count[i] >= 12)
            .map(|s| s as i32)
            .collect()
    }
    pub fn candidates(&self) -> Vec<Candidate> {
        let maze_whole = self.skip_walked_mazes;
        if let Some(c) = self.cand_cache.borrow_mut().as_mut() {
            if (c.version, c.depth, c.here, c.maze_whole)
                == (self.version, self.depth, self.here, maze_whole)
            {
                if c.searched == self.searched {
                    return c.result.clone();
                }
                // Only the search counts changed: with the same inputs a rebuild returns this
                // very list, and taking the new counts leaves the cache as a rebuild would.
                if c.inputs.same(self) {
                    c.searched.clone_from(&self.searched);
                    return c.result.clone();
                }
            }
        }
        let out = if self.depth <= 1 {
            vec![]
        } else {
            self.build_candidates()
        };
        self.cand_cache.replace(Some(CandidateCache {
            version: self.version,
            searched: self.searched.clone(),
            depth: self.depth,
            here: self.here,
            maze_whole,
            inputs: CandidateInputs::of(self),
            result: out.clone(),
        }));
        out
    }
    /// A stood dead end beside a known wall cell. `do_rooms()` keeps every room, and
    /// so every wall, inside its slot's box. A gone room's spot keeps its eight neighbours in its
    /// own slot, where no room stands, so it never touches a wall. A maze has no walls, and the
    /// only wall a maze cell can touch is the top wall of a middle-row room on line 8, under the
    /// last line (7) of a top-row maze (`dig()` allows `newy == Maxy`); so a wall under line 7
    /// counts only when the dead end's own slot is known to hold a room. Every other dead end is
    /// a cell of a `conn()` passage, which has two path neighbours at every cell but its ends;
    /// the hero stood on it and saw at most one way on, so one of its eight neighbours is an
    /// unfound hidden passage cell or secret door, and searching there is certain to find it.
    fn wall_dead_end(&self, i: usize) -> bool {
        let (y, x) = pos(i);
        [(-1, 0), (1, 0), (0, -1), (0, 1)]
            .into_iter()
            .any(|(dy, dx)| {
                let p = (y + dy, x + dx);
                in_level(p)
                    && {
                        let j = idx(p);
                        self.known[j] != 0 && "-|".contains(self.ground[j])
                    }
                    && (y != 7 || dy != 1 || self.slot_has_room(slot_of((y, x))))
            })
    }
    /// A known wall, door or floor cell inside the slot's box: the slot holds a room, not a maze.
    fn slot_has_room(&self, s: i32) -> bool {
        let (y0, x0, y1, x1) = slot_box(s);
        (y0..=y1).any(|y| {
            (x0..=x1).any(|x| {
                let j = idx((y, x));
                self.known[j] != 0 && "-|+.".contains(self.ground[j])
            })
        })
    }
    /// The lattice in rooms.c starts at column zero for the left column of slots.
    /// Its top row runs from 1 through 7 (dig accepts Maxy), unlike a regular room.
    fn maze_box(s: i32) -> Rect {
        let (y, x, _, _) = slot_box(s);
        let x = if x == 1 { 0 } else { x };
        (y, x, y + 6, x + 24)
    }

    /// `maze_slots` only counts passage squares, so a bundle of ordinary corridors passes too.
    /// dig() never opens a square that is an odd number of steps from the corner both ways.
    fn on_lattice(&self, s: i32) -> bool {
        let (top, left, bottom, right) = Self::maze_box(s);
        (top..=bottom).all(|y| {
            (left..=right).all(|x| {
                let i = idx((y, x));
                (y - top) % 2 == 0
                    || (x - left) % 2 == 0
                    || self.known[i] == 0
                    || self.ground[i] != '#'
            })
        })
    }

    /// Is a hidden way possible at this maze tip? A maze fills its lattice, so a node two squares
    /// on that is still missing means a part of the maze, perhaps with the stairs, is cut off
    /// right here. Out of the maze a way only leads from the rim, towards a slot not reached yet.
    fn maze_search(&self, c: &Candidate, s: i32, reached: &BTreeSet<i32>) -> bool {
        let (y, x) = pos(c.spot);
        let (top, left, bottom, right) = Self::maze_box(s);
        let inside = |y, x| (top..=bottom).contains(&y) && (left..=right).contains(&x);
        if !inside(y, x) {
            return true; // passage in the same slot, outside the maze
        }
        let unknown = |p| {
            let j = idx(p);
            self.known[j] == 0 && !self.walkable(j) && !self.items.contains_key(&j)
        };
        let rim = y == top || y == bottom || x == left || x == right;
        if !rim && c.kind == 'M' {
            return false; // a rim candidate that lies one row inside
        }
        // A dead end (E) is searched all round, a rim square (M) or a last resort (S) in one direction.
        for (dy, dx) in [(-1, 0), (1, 0), (0, -1), (0, 1)] {
            let gap = (y + dy, x + dx);
            if !in_level(gap) || (c.kind != 'E' && c.hid != Some(idx(gap))) || !unknown(gap) {
                continue;
            }
            if !rim || inside(gap.0, gap.1) {
                let far = (y + 2 * dy, x + 2 * dx);
                if inside(far.0, far.1) && unknown(far) {
                    return true;
                }
                continue;
            }
            let (row, col) = (s / 3 + dy, s % 3 + dx);
            if inside(gap.0, gap.1)
                || !(0..3).contains(&row)
                || !(0..3).contains(&col)
                || reached.contains(&(3 * row + col))
            {
                continue;
            }
            // One link per pair of slots. An already visible crossing suffices even
            // when we have not yet walked through it to the neighbouring room.
            let crosses = |y, x| self.walkable(idx((y, x))) && self.walkable(idx((y + dy, x + dx)));
            let linked = if dx == 0 {
                (left..=right).any(|xx| crosses(y, xx))
            } else {
                (top..=bottom).any(|yy| crosses(yy, x))
            };
            if !linked {
                return true;
            }
        }
        false
    }

    fn build_candidates(&self) -> Vec<Candidate> {
        let mut out = Vec::new();
        let reach = self
            .here
            .map(|i| nav::dist_map(self.nav(), i, &[], &[], true));
        let reached: BTreeSet<_> = (W..23 * W)
            .filter(|&i| self.stood[i] != 0 && reach.as_ref().is_none_or(|r| r.contains(i)))
            .map(|i| slot_of(pos(i)))
            .collect();
        let maze = self.maze_slots();
        for i in W..23 * W {
            if self.known[i] == 0 || self.stood[i] == 0 || self.ground[i] != '#' {
                continue;
            }
            let next = nav::moves(self.nav(), i, None);
            if next.len() > 1 {
                continue;
            }
            let (y, x) = pos(i);
            let s = slot_of((y, x));
            let hidden = next.first().and_then(|&j| {
                let (by, bx) = pos(j);
                let p = (2 * y - by, 2 * x - bx);
                in_level(p).then(|| idx(p))
            });
            let cover: Vec<_> = neighbours(i)
                .filter(|&j| self.known[j] == 0 && !self.walkable(j))
                .collect();
            if cover.is_empty() {
                continue;
            }
            if maze.contains(&s) {
                out.push(Candidate::new(i, 'E', 0.1, hidden, cover, 6, 6));
                continue;
            }
            let (y0, x0, y1, x1) = slot_box(s);
            let conf = if self.wall_dead_end(i) {
                1.
            } else if y0 < y && y < y1 && x0 < x && x < x1 && !self.room_slots.contains(&s) {
                0.6
            } else {
                0.85
            };
            out.push(Candidate::new(i, 'A', conf, hidden, cover, 12, 4));
        }
        for i in W..23 * W {
            if self.known[i] == 0 || self.stood[i] == 0 || self.ground[i] != '+' {
                continue;
            }
            let (y, x) = pos(i);
            let Some((dy, dx)) =
                [(-1, 0), (1, 0), (0, -1), (0, 1)]
                    .into_iter()
                    .find(|&(dy, dx)| {
                        let p = (y + dy, x + dx);
                        if !in_level(p) {
                            return false;
                        }
                        let j = idx(p);
                        (self.known[j] != 0 && ".%^".contains(self.ground[j]))
                            || self.items.contains_key(&j)
                    })
            else {
                continue;
            };
            let p = (y - dy, x - dx);
            if !in_level(p) {
                continue;
            }
            let o = idx(p);
            if self.known[o] != 0 || self.walkable(o) {
                continue;
            }
            out.push(Candidate::new(i, 'B', 0.95, Some(o), vec![o], 10, 3));
        }
        for &s in &maze {
            let (y0, x0, y1, x1) = slot_box(s);
            for i in W..23 * W {
                if self.known[i] == 0 || self.ground[i] != '#' || !self.walkable(i) {
                    continue;
                }
                let (y, x) = pos(i);
                if slot_of((y, x)) != s {
                    continue;
                }
                for (dy, dx, edge) in [
                    (0, -1, x <= x0 + 1),
                    (0, 1, x >= x1 - 1),
                    (-1, 0, y <= y0 + 1),
                    (1, 0, y >= y1 - 1),
                ] {
                    let p = (y + dy, x + dx);
                    if !edge || !in_level(p) {
                        continue;
                    }
                    let o = idx(p);
                    if self.known[o] == 0 && !self.walkable(o) {
                        out.push(Candidate::new(i, 'M', 0.15, Some(o), vec![o], 6, 6));
                    }
                }
            }
        }
        let p = (self.depth - 1).clamp(0, 10) as f64 / 50.;
        let conf = 0.8 * p / (0.8 * p + 0.2);
        for (&(y0, x0, h, w), &s) in self
            .room_rects
            .iter()
            .zip(&self.room_slots)
            .take(self.room_sure.len())
        {
            let (y1, x1) = (y0 + h - 1, x0 + w - 1);
            let (row, col) = (s / 3, s % 3);
            let mut sides: Vec<(i32, Vec<Pos>, Pos)> = Vec::new();
            if row > 0 {
                sides.push((s - 3, (x0 + 1..x1).map(|x| (y0, x)).collect(), (1, 0)));
            }
            if row < 2 {
                sides.push((s + 3, (x0 + 1..x1).map(|x| (y1, x)).collect(), (-1, 0)));
            }
            if col > 0 {
                sides.push((s - 1, (y0 + 1..y1).map(|y| (y, x0)).collect(), (0, 1)));
            }
            if col < 2 {
                sides.push((s + 1, (y0 + 1..y1).map(|y| (y, x1)).collect(), (0, -1)));
            }
            for (to, cells, (dy, dx)) in sides {
                if reached.contains(&to) || cells.is_empty() {
                    continue;
                }
                let ids: Vec<_> = cells.iter().copied().map(idx).collect();
                if !ids
                    .iter()
                    .all(|&i| self.known[i] != 0 && "-|".contains(self.ground[i]))
                {
                    continue;
                }
                let mut ks: Vec<_> = (1..ids.len()).step_by(3).collect();
                if ks.is_empty() {
                    ks.push(0);
                }
                if ks.last().unwrap() + 1 < ids.len() - 1 {
                    ks.push(ids.len() - 1);
                }
                for k in ks {
                    let (y, x) = cells[k];
                    let spot = idx((y + dy, x + dx));
                    if self.known[spot] == 0 || !self.walkable(spot) {
                        continue;
                    }
                    let cover = ids[k.saturating_sub(1)..(k + 2).min(ids.len())].to_vec();
                    let probability = conf;
                    let mut c = Candidate::new(spot, 'C', probability, Some(ids[k]), cover, 5, 8);
                    c.wall = Some((s, to));
                    out.push(c);
                }
            }
        }
        for i in W..23 * W {
            if self.known[i] == 0 || self.ground[i] != '#' || self.near_stood[i] == 0 {
                continue;
            }
            let (y, x) = pos(i);
            for (dy, dx) in [(0, 1), (0, -1), (1, 0), (-1, 0)] {
                let (q, b) = ((y + dy, x + dx), (y - dy, x - dx));
                if !in_level(q) || !in_level(b) {
                    continue;
                }
                let (q, b) = (idx(q), idx(b));
                if self.known[q] != 0
                    || self.walkable(q)
                    || self.known[b] == 0
                    || !"#+".contains(self.ground[b])
                {
                    continue;
                }
                out.push(Candidate::new(i, 'S', 0.05, Some(q), vec![q], 5, 4));
            }
        }
        if self.skip_walked_mazes && !maze.is_empty() {
            // A room entered before a teleport is still visited. Do not change the
            // reachable-slot test used by ordinary room walls above.
            let mut visited = reached;
            for i in W..23 * W {
                if self.stood[i] != 0 && self.known[i] != 0 && ".%^".contains(self.ground[i]) {
                    visited.insert(slot_of(pos(i)));
                }
            }
            out.retain(|c| {
                let s = slot_of(pos(c.spot));
                !matches!(c.kind, 'E' | 'M' | 'S')
                    || !maze.contains(&s)
                    || !self.on_lattice(s)
                    || self.maze_search(c, s, &visited)
            });
        }
        out
    }
    fn live_candidates(&self, round: i32, last: bool) -> Vec<Candidate> {
        let mut options = Vec::new();
        for mut c in self.candidates() {
            if (c.kind == 'S') != last {
                continue;
            }
            c.lim = c.limit * round;
            c.done = c
                .cover
                .iter()
                .map(|&j| self.searched[j] as i32)
                .min()
                .unwrap();
            if c.done < c.lim {
                options.push(c);
            }
        }
        if !last && options.iter().filter(|c| c.kind != 'E').count() == 1 {
            options.iter_mut().find(|c| c.kind != 'E').unwrap().conf = 1.;
        }
        options
    }
    pub(super) fn screen_plan(
        &self,
        start: Pos,
        goals: &[Pos],
        opts: &SearchOptions,
    ) -> Vec<SearchSpot> {
        let s = idx(start);
        let walk_cost = {
            let mut d = CellMap::default();
            for (j, &v) in nav::dist_map(self.nav(), s, &opts.blocked, &[], true).iter() {
                d.insert(j, v as f64);
            }
            d
        };
        let mut live = Vec::new();
        'outer: for last in [false, true] {
            for round in 1..=opts.rounds.unwrap_or(6) {
                let mut options = self.live_candidates(round, last);
                if let Some(spent) = &opts.spent {
                    options.retain(|c| {
                        let p = pos(c.spot);
                        let sure = c.conf >= 1.;
                        if spent.get(&p).copied().unwrap_or(0) >= c.lim {
                            return false;
                        }
                        sure || !opts.blacklist.contains(&p)
                    });
                }
                live = options
                    .into_iter()
                    .filter(|c| walk_cost.contains(c.spot) && !opts.nospot.contains(&c.spot))
                    .collect();
                if !live.is_empty() {
                    break 'outer;
                }
            }
        }
        let mut state = self.search.borrow_mut();
        state.spot_order.clear();
        if live.is_empty() {
            state.spot_limit.clear();
            return vec![];
        }
        let mut best: BTreeMap<usize, (f64, Candidate, f64)> = BTreeMap::new();
        for c in live {
            let mut cost = walk_cost[c.spot] + c.exp as f64;
            if let Some((y, x)) = c.hid.map(pos) {
                if let Some(gap) = goals
                    .iter()
                    .map(|&(a, b)| (y - a).abs() + (x - b).abs())
                    .min()
                {
                    cost += gap as f64 / 4.;
                }
            }
            let score = c.conf / (cost + 1.);
            if best.get(&c.spot).is_none_or(|old| score > old.0) {
                best.insert(c.spot, (score, c, cost));
            }
        }
        let mut order: Vec<_> = best.into_values().collect();
        order.sort_by(|a, b| b.0.total_cmp(&a.0).then(a.1.spot.cmp(&b.1.spot)));
        state.spot_kind.clear();
        state.spot_limit.clear();
        order
            .into_iter()
            .take(6)
            .map(|(_, c, cost)| {
                let spot = pos(c.spot);
                state.spot_order.push(spot);
                state.spot_limit.insert(spot, c.lim);
                state.spot_kind.insert(spot, c.kind);
                SearchSpot {
                    spot,
                    confidence: c.conf,
                    hidden: c.hid.map(pos),
                    cost: opts.costs.then_some(cost),
                }
            })
            .collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A corridor along row 9 from (9,55) west to its dead end at (9,51), which the hero stood
    /// on. With `wall` the cell west of the dead end shows the right wall of a room ('|' at
    /// (9,50)); `reverse` writes the same screen memory in the opposite order.
    fn dead_end(wall: bool, reverse: bool) -> LevelMap {
        let mut cells: Vec<(Pos, char)> = (51..=55).map(|x| ((9, x), '#')).collect();
        if wall {
            cells.push(((9, 50), '|'));
        }
        if reverse {
            cells.reverse();
        }
        screen(&cells, (9, 55))
    }

    /// Screen memory of the given cells on level 9, every '#' stood on, the hero at `here`.
    fn screen(cells: &[(Pos, char)], here: Pos) -> LevelMap {
        let mut m = LevelMap::new();
        m.depth = 9;
        for &(p, ch) in cells {
            let i = idx(p);
            m.known[i] = 1;
            m.ground[i] = ch;
            m.pch[i] = ch;
            if ch == '#' {
                m.walk[i] = 1;
                m.stepok[i] = 1;
                m.stood[i] = 1;
                for j in neighbours(i) {
                    m.near_stood[j] = 1;
                }
            }
        }
        m.here = Some(idx(here));
        m
    }

    fn dead_end_conf(m: &LevelMap) -> f64 {
        m.candidates()
            .into_iter()
            .find(|c| c.kind == 'A' && c.spot == idx((9, 51)))
            .expect("the dead end is a search candidate")
            .conf
    }

    /// The visible part of a maze: a passage along a whole row and a short branch from it to
    /// `p`, the square under test, plus the `extra` cells. The final player looks at it.
    fn maze_tip(p: Pos, dy: i32, extra: &[Pos]) -> LevelMap {
        let (_, left, _, _) = LevelMap::maze_box(slot_of(p));
        let mut cells: Vec<_> = (left..=left + 24)
            .map(|x| ((p.0 + 2 * dy, x), '#'))
            .collect();
        cells.extend([(p, '#'), ((p.0 + dy, p.1), '#')]);
        cells.extend(extra.iter().map(|&at| (at, '#')));
        let mut m = screen(&cells, p);
        // The first-win player searches around every tip.
        assert!(at(&m, p).contains('E'));
        m.skip_walked_mazes = true;
        m
    }

    /// The kinds of search candidates at `p`.
    fn at(m: &LevelMap, p: Pos) -> String {
        m.candidates()
            .iter()
            .filter(|c| c.spot == idx(p))
            .map(|c| c.kind)
            .collect()
    }

    #[test]
    fn a_maze_tip_needs_a_missing_node_and_an_unseen_gap() {
        let p = (10, 39);
        let all = [(8, 39), (10, 37), (10, 41)];
        assert!(at(&maze_tip(p, 1, &all), p).is_empty());
        let partial = maze_tip(p, 1, &all[1..]);
        assert!(at(&partial, p).contains('E'));
        let mut blocked = partial.clone();
        blocked.items.insert(idx((9, 39)), '!');
        blocked.version += 1;
        assert!(at(&blocked, p).is_empty());
    }

    #[test]
    fn a_tip_on_the_rim_counts_while_the_next_node_along_the_rim_is_missing() {
        let p = (22, 41);
        assert!(at(&maze_tip(p, -1, &[(22, 39)]), p).contains('E'));
        assert!(at(&maze_tip(p, -1, &[(22, 39), (22, 43)]), p).is_empty());
    }

    #[test]
    fn a_corner_keeps_the_other_side_until_it_is_linked() {
        // The top right corner of slot 6. A crossing to slot 7 is known, though not walked.
        let p = (16, 24);
        let mut m = maze_tip(p, 1, &[(16, 22), (18, 25)]);
        assert!(at(&m, p).contains('E'));
        let exits: Vec<_> = m
            .candidates()
            .iter()
            .filter(|c| c.kind == 'M' && c.spot == idx(p))
            .map(|c| pos(c.hid.unwrap()))
            .collect();
        assert_eq!(exits, [(15, 24)]);
        // Once the hero has been in the room of slot 3 above, that side is settled too.
        let room = idx((11, 12));
        m.known[room] = 1;
        m.ground[room] = '.';
        m.stood[room] = 1;
        m.version += 1;
        assert!(at(&m, p).is_empty());
        // The bottom left corner of the map has no other side.
        assert!(at(&maze_tip((22, 0), -1, &[(22, 2)]), (22, 0)).is_empty());
    }

    #[test]
    fn an_edge_facing_an_unvisited_slot_is_searched_and_the_map_border_is_not() {
        let north = (1, 39);
        assert!(at(&maze_tip(north, 1, &[(1, 37), (1, 41)]), north).is_empty());
        let south = (7, 39);
        let kinds = at(&maze_tip(south, -1, &[(7, 37), (7, 41)]), south);
        assert!(kinds.contains('M') && kinds.contains('E'));
        let mut linked = maze_tip(south, -1, &[(7, 37), (7, 41), (7, 43), (8, 43)]);
        linked.stood[idx((8, 43))] = 0;
        linked.version += 1;
        assert!(at(&linked, south).is_empty());
    }

    #[test]
    fn a_bundle_of_plain_corridors_is_not_taken_for_a_maze() {
        // No maze ever opens (13, 40), so these are corridors and nothing is filtered.
        let p = (10, 39);
        let mut m = maze_tip(p, 1, &[(8, 39), (10, 37), (10, 41), (13, 40)]);
        let after = m.candidates();
        assert!(at(&m, p).contains('E'));
        m.skip_walked_mazes = false;
        assert_eq!(m.candidates(), after);
    }

    #[test]
    fn skipping_walked_mazes_only_removes_candidates_inside_a_maze() {
        let mut m = dead_end(true, false);
        let before = m.candidates();
        m.skip_walked_mazes = true;
        assert_eq!(m.candidates(), before);
        let mut m = maze_tip((10, 39), 1, &[(8, 39), (10, 37), (10, 41), (12, 52)]);
        let after = m.candidates();
        // (12, 52) lies in the same slot, one step outside the maze.
        let passage = at(&m, (12, 52));
        assert!(!passage.is_empty());
        m.skip_walked_mazes = false;
        let before = m.candidates();
        assert!(after.len() < before.len());
        assert_eq!(
            after,
            before
                .into_iter()
                .filter(|c| after.contains(c))
                .collect::<Vec<_>>()
        );
        assert_eq!(at(&m, (12, 52)), passage);
    }

    #[test]
    fn a_blank_wall_is_searched_in_rounds_of_five_up_to_six_rounds() {
        // A fully seen room in the middle slot, with no door on any wall.
        let here = (10, 35);
        let mut m = screen(&[], here);
        m.depth = 17;
        m.room_slots.push(4);
        m.room_rects.push((9, 30, 5, 12));
        m.room_sure.push(true);
        for y in 9..=13 {
            for x in 30..=41 {
                let j = idx((y, x));
                m.known[j] = 1;
                m.ground[j] = if y == 9 || y == 13 {
                    '-'
                } else if x == 30 || x == 41 {
                    '|'
                } else {
                    '.'
                };
                m.walk[j] = u8::from(m.ground[j] == '.');
                m.stepok[j] = m.walk[j];
            }
        }
        m.stood[idx(here)] = 1;
        let opts = SearchOptions::default();
        for (searched, limit) in [(0, 5), (5, 10), (29, 30)] {
            m.searched.fill(searched);
            let plan = m.screen_plan(here, &[], &opts);
            assert_eq!(plan[0].spot.0, 10);
            assert_eq!(m.search.borrow().spot_limit[&plan[0].spot], limit);
        }
        m.searched.fill(30);
        assert!(m.screen_plan(here, &[], &opts).is_empty());
    }

    #[test]
    fn only_a_dead_end_beside_a_wall_is_sure() {
        assert_eq!(dead_end_conf(&dead_end(true, false)), 1.0);
        assert_eq!(dead_end_conf(&dead_end(false, false)), 0.85);
    }

    fn conf_at(m: &LevelMap, p: Pos) -> f64 {
        m.candidates()
            .into_iter()
            .find(|c| c.kind == 'A' && c.spot == idx(p))
            .expect("the dead end is a search candidate")
            .conf
    }

    /// `dig()` lets a top-row maze reach its slot's last line (`newy == Maxy`), right above the
    /// top wall of the room below. Such a dead end can be a real one, so the wall under it makes
    /// it sure only once its own slot is known to hold a room.
    #[test]
    fn a_wall_under_line_seven_needs_a_room_in_the_slot() {
        let mut cells: Vec<(Pos, char)> = (53..=57).map(|x| ((7, x), '#')).collect();
        cells.extend((53..=57).map(|x| ((8, x), '-')));
        assert_eq!(conf_at(&screen(&cells, (7, 57)), (7, 53)), 0.85);
        cells.extend((60..=64).map(|x| ((5, x), '-')));
        assert_eq!(conf_at(&screen(&cells, (7, 57)), (7, 53)), 1.0);
    }

    /// Beside a room's left wall the passage cell lies in the slot to the west (x = 26), which
    /// no maze cell or gone room's spot can reach, so that wall makes the dead end sure.
    #[test]
    fn a_wall_of_the_next_slot_across_makes_a_dead_end_sure() {
        let mut cells: Vec<(Pos, char)> = (22..=26).map(|x| ((13, x), '#')).collect();
        cells.extend((11..=15).map(|y| ((y, 27), '|')));
        assert_eq!(conf_at(&screen(&cells, (13, 22)), (13, 26)), 1.0);
    }

    /// Behind this screen the dead end can hide a secret door
    /// at (9,50) (the passage ran straight at the room) or a hidden passage cell beside the wall
    /// (the turn of `conn()` ran along the room); both truths show the same screen memory, and
    /// the map block reads nothing else, so the candidates agree however the screen was filled.
    #[test]
    fn the_same_screen_gives_the_same_candidates() {
        let door_behind = dead_end(true, false);
        let passage_behind = dead_end(true, true);
        assert_eq!(door_behind.candidates(), passage_behind.candidates());
        assert_eq!(dead_end_conf(&passage_behind), 1.0);
    }

    /// The cache key's fields and the inputs of `build_candidates` as one tuple, to compare the
    /// cache with the state a rebuild leaves.
    fn cache_state(m: &LevelMap) -> (u64, Vec<u8>, i32, Option<usize>, Vec<Candidate>) {
        let c = m.cand_cache.borrow();
        let c = c.as_ref().expect("a cached list");
        assert!(c.inputs.same(m));
        (
            c.version,
            c.searched.clone(),
            c.depth,
            c.here,
            c.result.clone(),
        )
    }

    /// A rest on the dead end raises the search counts around it and nothing else: the cached
    /// list is reused, equal to a rebuild, and the cache ends as a rebuild leaves it. When an
    /// input changes without a version bump (here the cell west of the dead end turns walkable,
    /// so it is no longer a dead end), the list is rebuilt as before.
    #[test]
    fn search_counts_alone_reuse_the_cached_candidates() {
        let mut m = dead_end(false, false);
        let first = m.candidates();
        assert!(
            first
                .iter()
                .any(|c| c.kind == 'A' && c.spot == idx((9, 51)))
        );
        m.credit_neighbours((9, 51), 1);
        assert_eq!(m.candidates(), m.build_candidates());
        assert_eq!(m.candidates(), first);
        let rebuilt = m.clone();
        rebuilt.cand_cache.replace(None);
        assert_eq!(rebuilt.candidates(), first);
        assert_eq!(cache_state(&m), cache_state(&rebuilt));
        m.walk[idx((9, 50))] = 1;
        m.credit_neighbours((9, 51), 1);
        let changed = m.candidates();
        assert_eq!(changed, m.build_candidates());
        assert!(
            !changed
                .iter()
                .any(|c| c.kind == 'A' && c.spot == idx((9, 51)))
        );
    }
}
