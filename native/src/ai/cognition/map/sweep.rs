//! Which unseen cells around a room floor cell are still worth looking at.
//!
//! `do_rooms()` keeps one room inside each of the nine slot boxes, and `do_passages()` joins two
//! adjacent slots at most once, so a room wall holds at most one door and only when a slot lies
//! on its far side. A dark room shows the hero only the eight cells around him; without this
//! view every floor cell with any unseen neighbour is a frontier, walls and corners included.
use super::*;
use crate::ai::knowledge as k;
use std::rc::Rc;

// Frontier search and route scoring may both ask for the same room
// analysis. Cache only the active one.
#[derive(Clone, Debug, Default)]
pub(super) struct Memo(RefCell<Option<Rc<Sweep>>>);

#[derive(Clone, Debug)]
struct Terrain {
    known: Vec<u8>,
    ground: Vec<char>,
    stood: Vec<u8>,
    walk: Vec<u8>,
    stepok: Vec<u8>,
    items: BTreeMap<usize, char>,
    under_mon: BTreeSet<usize>,
}
impl Terrain {
    fn matches(&self, m: &LevelMap) -> bool {
        self.stood == m.stood
            && self.known == m.known
            && self.walk == m.walk
            && self.stepok == m.stepok
            && self.ground == m.ground
            && self.items == m.items
            && self.under_mon == m.under_mon
    }
}

/// The four wall lines seen so far around one room floor cell: top, bottom, left, right.
type Lines = [Option<i32>; 4];

#[derive(Clone, Debug)]
pub struct Sweep {
    terrain: Option<Terrain>,
    /// Leave out cells that cannot matter; otherwise every unseen neighbour counts.
    relevant_only: bool,
    /// Rows of the known `-` cells and columns of the known `|` cells, per slot.
    rows: [Vec<i32>; 9],
    cols: [Vec<i32>; 9],
    doors: [Vec<Pos>; 9],
    /// Connected component of every known walkable cell reached from a stood cell (0 = none).
    label: Vec<u16>,
    /// Components holding a stood floor, stairs or trap cell of each slot: the hero was inside
    /// that slot's room or maze.
    entered: [BTreeSet<u16>; 9],
}

impl LevelMap {
    /// From `sweep_depth` down to the level above the amulet's, leave out cells that cannot matter.
    pub fn relevant_only(&self) -> bool {
        self.depth >= self.sweep_depth && self.depth < k::AMULETLEVEL
    }
    pub fn sweep(&self) -> Rc<Sweep> {
        self.build_sweep(self.relevant_only())
    }
    fn build_sweep(&self, relevant_only: bool) -> Rc<Sweep> {
        if relevant_only
            && let Some(s) = self.sweep_memo.0.borrow().as_ref()
            && s.terrain.as_ref().is_some_and(|t| t.matches(self))
        {
            return Rc::clone(s);
        }
        let mut out = Sweep {
            terrain: None,
            relevant_only,
            rows: Default::default(),
            cols: Default::default(),
            doors: Default::default(),
            label: vec![],
            entered: Default::default(),
        };
        if !out.relevant_only {
            return Rc::new(out);
        }
        out.terrain = Some(Terrain {
            known: self.known.clone(),
            ground: self.ground.clone(),
            stood: self.stood.clone(),
            walk: self.walk.clone(),
            stepok: self.stepok.clone(),
            items: self.items.clone(),
            under_mon: self.under_mon.clone(),
        });
        out.label = vec![0; CELLS];
        let mut next = 0;
        // Walls and connectivity are independent. Visit known cells once,
        // in the same order for each, and only look up a room for a mark.
        for i in W..23 * W {
            if self.known[i] == 0 {
                continue;
            }
            if matches!(self.ground[i], '-' | '|' | '+') {
                let p = pos(i);
                let s = slot_of(p) as usize;
                let (y0, x0, y1, x1) = slot_box(s as i32);
                if (y0..=y1).contains(&p.0) && (x0..=x1).contains(&p.1) {
                    match self.ground[i] {
                        '-' if !out.rows[s].contains(&p.0) => out.rows[s].push(p.0),
                        '|' if !out.cols[s].contains(&p.1) => out.cols[s].push(p.1),
                        '+' => out.doors[s].push(p),
                        _ => {}
                    }
                }
            }
            if self.stood[i] == 0 {
                continue;
            }
            if out.label[i] == 0 {
                next += 1;
                out.label[i] = next;
                for (j, _) in nav::dist_map(self.nav(), i, &[], &[], true).iter() {
                    out.label[j] = next;
                }
            }
            // Floor, stairs and traps lie only inside the room or maze of their own slot
            // (`find_floor()` picks a room that is not gone), so a stood one proves the hero was
            // in it. A stood `#` proves nothing: passages cross a slot box outside a dark room
            // not seen yet just as they run to the junction of a room that is gone, and the wall
            // facing that slot may hold the only door to the room.
            if matches!(self.ground[i], '.' | '%' | '^') {
                out.entered[slot_of(pos(i)) as usize].insert(out.label[i]);
            }
        }
        let shared = Rc::new(out);
        self.sweep_memo.0.replace(Some(Rc::clone(&shared)));
        shared
    }
}

impl Sweep {
    fn lines(&self, (y, x): Pos, s: usize) -> Lines {
        [
            self.rows[s].iter().copied().filter(|&r| r < y).max(),
            self.rows[s].iter().copied().filter(|&r| r > y).min(),
            self.cols[s].iter().copied().filter(|&c| c < x).max(),
            self.cols[s].iter().copied().filter(|&c| c > x).min(),
        ]
    }
    /// The wall on this side can still hold a door worth finding: a slot lies beyond it, no door
    /// is known on it, and the hero has not stood in that slot's room on ground connected to
    /// this cell.
    fn live(&self, i: usize, s: usize, side: usize, line: i32) -> bool {
        let to = match side {
            0 if s >= 3 => s - 3,
            1 if s < 6 => s + 3,
            2 if s % 3 > 0 => s - 1,
            3 if s % 3 < 2 => s + 1,
            _ => return false,
        };
        let on_line = |p: &Pos| if side < 2 { p.0 == line } else { p.1 == line };
        if self.doors[s].iter().any(on_line) {
            return false;
        }
        self.label[i] == 0 || !self.entered[to].contains(&self.label[i])
    }
    /// The unseen neighbours of room floor cell `i`, split in two: `a` lie on no known wall line
    /// (room cells, or a wall line not seen yet), `b` lie on one known wall line that can still
    /// hold a door. A cell on two known wall lines is a corner and counts as neither; a cell on
    /// a wall that cannot hold a door any more is dropped.
    pub fn counts(&self, m: &LevelMap, i: usize) -> (i32, i32) {
        let (mut a, mut b) = (0, 0);
        self.for_each_view(m, i, |_, wall| {
            if wall {
                b += 1;
            } else {
                a += 1;
            }
        });
        (a, b)
    }
    /// Iterate the exact same useful cells for route planning. The boolean
    /// marks a wall observation, not a claim that a door exists there.
    pub(crate) fn for_each_view(&self, m: &LevelMap, i: usize, mut see: impl FnMut(usize, bool)) {
        let p = pos(i);
        if !self.relevant_only {
            for j in neighbours(i).filter(|&j| !m.seen_cell(j)) {
                see(j, false);
            }
            return;
        }
        let s = slot_of(p) as usize;
        let lines = self.lines(p, s);
        for j in neighbours(i) {
            if m.seen_cell(j) {
                continue;
            }
            let (y, x) = pos(j);
            let row = (0..2).find(|&d| lines[d] == Some(y));
            let col = (2..4).find(|&d| lines[d] == Some(x));
            match (row, col) {
                (None, None) => see(j, false),
                (Some(_), Some(_)) => {}
                (Some(d), None) | (None, Some(d)) => {
                    if self.live(i, s, d, lines[d].unwrap()) {
                        see(j, true);
                    }
                }
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_analysis_is_shared_only_while_the_known_terrain_is_the_same() {
        let mut m = dark_room(13, 35);
        let s = m.sweep();
        assert!(Rc::ptr_eq(&s, &m.sweep()));
        m.stepok[idx((10, 35))] ^= 1;
        let t = m.sweep();
        assert!(!Rc::ptr_eq(&s, &t));
        m.under_mon.insert(idx((11, 32)));
        assert!(!Rc::ptr_eq(&t, &m.sweep()));
    }

    /// A dark room of the middle slot (4): walls on rows 9 and 13, columns 30 and 40. The hero
    /// walked along row 10 from (10,31) to (10,`to`), so rows 9 to 11 are known up to one column
    /// past him; the left wall is known beside his first steps.
    fn dark_room(depth: i32, to: i32) -> LevelMap {
        let mut m = LevelMap::new();
        m.depth = depth;
        let put = |m: &mut LevelMap, p: Pos, ch: char| {
            let i = idx(p);
            m.known[i] = 1;
            m.ground[i] = ch;
            m.pch[i] = ch;
            if ch != '-' && ch != '|' {
                m.walk[i] = 1;
                m.stepok[i] = 1;
            }
        };
        for x in 30..=to + 1 {
            put(&mut m, (9, x), '-');
        }
        put(&mut m, (10, 30), '|');
        put(&mut m, (11, 30), '|');
        for x in 31..=to + 1 {
            put(&mut m, (10, x), '.');
            put(&mut m, (11, x), '.');
        }
        for x in 31..=to {
            let i = idx((10, x));
            m.stood[i] = 1;
            for j in neighbours(i) {
                m.near_stood[j] = 1;
            }
        }
        m.here = Some(idx((10, to)));
        m
    }
    fn room_frontiers(m: &LevelMap) -> Vec<Pos> {
        m.frontiers()
            .into_iter()
            .filter(|f| f.1 == "room")
            .map(|f| pos(f.0))
            .collect()
    }

    #[test]
    fn cells_that_can_still_show_room_or_a_door_stay_frontiers() {
        let m = dark_room(13, 34);
        // Nothing is dropped here: row 12 is not a known wall line, and the top wall faces
        // slot 1, which the hero has not entered.
        let want: Vec<Pos> = vec![(10, 35), (11, 31), (11, 32), (11, 33), (11, 34), (11, 35)];
        assert_eq!(room_frontiers(&m), want);
        let s = m.sweep();
        // (10,35) sees one unseen top wall cell (9,36) and two room cells (10,36), (11,36).
        assert_eq!(s.counts(&m, idx((10, 35))), (2, 1));
    }

    #[test]
    fn a_wall_with_a_known_door_or_an_entered_far_slot_is_not_swept() {
        let mut m = dark_room(13, 34);
        // A door on the top wall: its remaining cells cannot hold another one.
        let d = idx((9, 32));
        m.ground[d] = '+';
        m.pch[d] = '+';
        m.walk[d] = 1;
        m.version += 1;
        let s = m.sweep();
        assert_eq!(s.counts(&m, idx((10, 35))), (2, 0));

        // No door known, but the hero stood in the room of slot 1 on connected ground.
        let mut m = dark_room(13, 34);
        // The known route leaves by a door in the left wall and climbs a passage to the bottom
        // door of that room, so the top wall itself shows no door.
        let route = [
            ((11, 30), '+'),
            ((11, 29), '#'),
            ((10, 29), '#'),
            ((9, 29), '#'),
            ((8, 29), '#'),
            ((7, 29), '#'),
            ((6, 29), '+'),
            ((5, 29), '.'),
        ];
        for (p, ch) in route {
            let i = idx(p);
            m.known[i] = 1;
            m.ground[i] = ch;
            m.pch[i] = ch;
            m.walk[i] = 1;
            m.stepok[i] = 1;
        }
        m.stood[idx((5, 29))] = 1;
        let s = m.sweep();
        assert_eq!(s.counts(&m, idx((10, 35))), (2, 0));
        // The same far room reached only by a teleport (no known route) leaves the wall live.
        let j = idx((8, 29));
        m.known[j] = 0;
        m.ground[j] = ' ';
        m.pch[j] = ' ';
        m.walk[j] = 0;
        m.stepok[j] = 0;
        let s = m.sweep();
        assert_eq!(s.counts(&m, idx((10, 35))), (2, 1));
    }

    #[test]
    fn a_wall_facing_the_edge_of_the_map_and_corners_are_dropped() {
        // The same room shape moved to slot 3 (left column): its left wall faces no slot.
        let mut m = LevelMap::new();
        m.depth = 13;
        let mut put = |p: Pos, ch: char| {
            let i = idx(p);
            m.known[i] = 1;
            m.ground[i] = ch;
            m.pch[i] = ch;
        };
        // Floor (10,4) and (11,4) known; left wall known at (10,3); top wall known at (9,4).
        put((10, 4), '.');
        put((11, 4), '.');
        put((10, 3), '|');
        put((9, 4), '-');
        put((9, 5), '-');
        put((10, 5), '.');
        put((11, 5), '.');
        put((12, 4), '.');
        put((12, 5), '.');
        put((12, 6), '.');
        put((10, 6), '.');
        put((11, 6), '.');
        put((9, 6), '-');
        let s = m.sweep();
        // (10,4): unseen (9,3) is the corner of both known lines, (11,3) lies on the left wall,
        // which faces the edge of the map. Neither counts.
        assert_eq!(s.counts(&m, idx((10, 4))), (0, 0));
        // (11,4) has the unseen (11,3) and (12,3), both on the dead left wall line.
        assert_eq!(s.counts(&m, idx((11, 4))), (0, 0));
        assert!(
            !m.frontiers()
                .iter()
                .any(|f| f.0 == idx((10, 4)) || f.0 == idx((11, 4)))
        );
        // (12,4) still looks at row 13, which is no known wall line.
        assert!(room_frontiers(&m).contains(&(12, 4)));
    }

    #[test]
    fn the_same_screen_memory_gives_the_same_sweep() {
        // The known and stood cells written in two orders, read with a warm and a cold frontier
        // cache, give one frontier list and one set of counts.
        let build = |rev: bool| {
            let mut m = dark_room(13, 34);
            let mut route = vec![
                ((11, 30), '+'),
                ((11, 29), '#'),
                ((10, 29), '#'),
                ((9, 29), '#'),
                ((8, 29), '#'),
                ((7, 29), '#'),
                ((6, 29), '+'),
                ((5, 29), '.'),
            ];
            if rev {
                route.reverse();
            }
            for (p, ch) in route {
                let i = idx(p);
                m.known[i] = 1;
                m.ground[i] = ch;
                m.pch[i] = ch;
                m.walk[i] = 1;
                m.stepok[i] = 1;
            }
            m.stood[idx((5, 29))] = 1;
            m.version += 1;
            m
        };
        let a = build(false);
        let b = build(true);
        let list = |m: &LevelMap| m.frontiers().iter().map(|f| (f.0, f.1)).collect::<Vec<_>>();
        let warm = list(&a);
        assert_eq!(list(&a), warm);
        assert_eq!(list(&b), warm);
        let (sa, sb) = (a.sweep(), b.sweep());
        for i in (0..a.known.len()).filter(|&i| a.known[i] != 0) {
            assert_eq!(sa.counts(&a, i), sb.counts(&b, i), "cell {:?}", pos(i));
        }
    }

    #[test]
    fn cells_are_left_out_from_the_set_depth_to_just_above_the_amulet() {
        for (depth, on) in [(1, true), (12, true), (13, true), (25, true), (26, false)] {
            let m = dark_room(depth, 34);
            assert_eq!(m.relevant_only(), on, "depth {depth}");
        }
        let mut m = dark_room(12, 34);
        m.sweep_depth = 13;
        assert!(!m.relevant_only());
        m.depth = 13;
        assert!(m.relevant_only());
    }

    /// Reads a map saved from a real game (`sweep_cases/`). The first line holds the level, the
    /// hero's row and column and whether the stairs are known. Each screen row then takes two
    /// lines: the ground, and two hex digits per cell with the bits read below.
    fn saved_map(text: &str) -> LevelMap {
        let mut m = LevelMap::new();
        let mut lines = text.lines();
        let head: Vec<i32> = lines
            .next()
            .unwrap()
            .split(' ')
            .filter_map(|t| t.parse().ok())
            .collect();
        m.depth = head[0];
        m.here = Some(idx((head[1], head[2])));
        m.stairs_known = head[3] == 1;
        for y in 1..23 {
            let g: Vec<char> = lines.next().unwrap().chars().skip(2).collect();
            let f = lines.next().unwrap().as_bytes();
            for x in 0..W {
                let i = idx((y, x as i32));
                let hex = std::str::from_utf8(&f[2 + 2 * x..4 + 2 * x]).unwrap();
                let bits = u8::from_str_radix(hex, 16).unwrap();
                let on = |b: u8| (bits >> b) & 1;
                m.stood[i] = on(0);
                m.near_stood[i] = on(1);
                m.walk[i] = on(2);
                m.stepok[i] = on(3);
                if on(4) == 1 {
                    m.items.insert(i, '?');
                }
                if on(5) == 1 {
                    m.under_mon.insert(i);
                }
                if on(6) == 1 {
                    m.known[i] = 1;
                    m.ground[i] = g[x];
                    m.pch[i] = g[x];
                }
                if on(7) == 1 {
                    m.halu_dirty.insert(i);
                }
            }
        }
        m
    }
    /// `dark_room` plus a walked route: out by a door in the left wall at (11,30) and along the
    /// given cells, all stood.
    fn with_route(cells: &[(Pos, char)]) -> LevelMap {
        let mut m = dark_room(13, 34);
        let mut all = vec![((11, 30), '+')];
        all.extend_from_slice(cells);
        for (p, ch) in all {
            let i = idx(p);
            m.known[i] = 1;
            m.ground[i] = ch;
            m.pch[i] = ch;
            m.walk[i] = 1;
            m.stepok[i] = 1;
            m.stood[i] = 1;
        }
        m.version += 1;
        m
    }
    fn line(from: Pos, to: Pos) -> Vec<(Pos, char)> {
        let (dy, dx) = ((to.0 - from.0).signum(), (to.1 - from.1).signum());
        let n = (to.0 - from.0).abs().max((to.1 - from.1).abs());
        (0..=n)
            .map(|k| ((from.0 + dy * k, from.1 + dx * k), '#'))
            .collect()
    }

    // In each of the three saved maps the slot beyond a wall holds a dark room the hero has not
    // entered. He walked only passages in its slot box, and the unseen door on the wall leads to
    // that room.
    #[test]
    fn a_wall_facing_a_room_only_walked_around_stays_live_below() {
        // The hero is at (5,64) in the room of slot 2; the door to slot 5 is at (6,62).
        let m = saved_map(include_str!("sweep_cases/level-15-wall-below.txt"));
        assert_eq!((m.depth, m.here), (15, Some(idx((5, 64)))));
        assert!(m.maze_slots().contains(&5));
        assert!(room_frontiers(&m).contains(&(5, 63)));
    }

    #[test]
    fn a_wall_facing_a_room_only_walked_around_stays_live_to_the_right() {
        // The hero is at (9,21) in the room of slot 3; the door to slot 4 is at (11,22).
        let m = saved_map(include_str!("sweep_cases/level-10-wall-right.txt"));
        assert_eq!((m.depth, m.here), (10, Some(idx((9, 21)))));
        assert!(m.maze_slots().contains(&4));
        assert!(room_frontiers(&m).contains(&(10, 21)));
    }

    #[test]
    fn a_wall_facing_a_room_only_walked_around_stays_live_above() {
        // The hero is at (17,61) in the room of slot 8; the door to slot 5 is at (16,59).
        let m = saved_map(include_str!("sweep_cases/level-5-wall-above.txt"));
        assert_eq!((m.depth, m.here), (5, Some(idx((17, 61)))));
        assert!(m.maze_slots().contains(&5));
        let f = room_frontiers(&m);
        assert!(f.contains(&(17, 59)) && f.contains(&(17, 60)));
    }

    #[test]
    fn passages_walked_in_the_far_slot_leave_the_wall_live() {
        // Passages around a dark room not seen yet: up the left side of slot 1 and along its
        // top, 17 stood `#` and no wall or floor of that slot on the screen.
        let mut route = line((11, 29), (2, 29));
        route.extend(line((2, 30), (2, 40)));
        let m = with_route(&route);
        assert!(m.maze_slots().contains(&1));
        assert_eq!(m.sweep().counts(&m, idx((10, 35))), (2, 1));
        // The junction of a room that is gone looks the same from the screen: three arms meeting
        // at (4,38). The far side of the top wall may still be a room, so the wall stays live.
        let mut route = line((11, 29), (4, 29));
        route.extend(line((4, 30), (4, 46)));
        route.extend(line((3, 38), (1, 38)));
        let m = with_route(&route);
        assert!(m.maze_slots().contains(&1));
        assert_eq!(m.sweep().counts(&m, idx((10, 35))), (2, 1));
    }

    #[test]
    fn a_maze_counts_as_entered_only_by_its_stairs_or_a_trap() {
        // A maze fills slot 1: a spine along row 7 with teeth up every other column.
        let mut route = line((11, 29), (7, 29));
        route.extend(line((7, 30), (7, 45)));
        for x in [31, 33, 35, 37, 39, 41] {
            route.extend(line((6, x), (3, x)));
        }
        let m = with_route(&route);
        assert!(m.maze_slots().contains(&1));
        // Its passages alone do not tell it from the cases above.
        assert_eq!(m.sweep().counts(&m, idx((10, 35))), (2, 1));
        // Stairs and traps lie only inside a room or a maze, so standing on one settles it.
        let mut m = with_route(&route);
        let t = idx((3, 35));
        m.ground[t] = '^';
        m.pch[t] = '^';
        assert_eq!(m.sweep().counts(&m, idx((10, 35))), (2, 0));
        let mut m = with_route(&route);
        m.ground[t] = '%';
        m.pch[t] = '%';
        assert_eq!(m.sweep().counts(&m, idx((10, 35))), (2, 0));
    }

    #[test]
    fn a_far_slot_entered_without_a_known_route_leaves_the_wall_live() {
        // The hero stood on a trap of slot 1 after a teleport; no known ground joins it to the
        // room below, so a door on the top wall would still be the way there.
        let mut m = dark_room(13, 34);
        for (p, ch) in [((3, 35), '^'), ((3, 36), '.'), ((3, 34), '.')] {
            let i = idx(p);
            m.known[i] = 1;
            m.ground[i] = ch;
            m.pch[i] = ch;
            m.walk[i] = 1;
            m.stepok[i] = 1;
        }
        m.stood[idx((3, 35))] = 1;
        m.version += 1;
        assert_eq!(m.sweep().counts(&m, idx((10, 35))), (2, 1));
        // Passages walked in that slot and joined to the room below do not change it: the stood
        // trap is still in another component.
        let mut joined = with_route(&line((11, 29), (2, 29)));
        for (p, ch) in [((3, 35), '^'), ((3, 36), '.'), ((3, 34), '.')] {
            let i = idx(p);
            joined.known[i] = 1;
            joined.ground[i] = ch;
            joined.pch[i] = ch;
            joined.walk[i] = 1;
            joined.stepok[i] = 1;
        }
        joined.stood[idx((3, 35))] = 1;
        assert_eq!(joined.sweep().counts(&joined, idx((10, 35))), (2, 1));
    }

    #[test]
    fn the_frontier_cache_follows_the_depth() {
        // The room at the edge of the map again: from `sweep_depth` on, two floor cells beside
        // the dead left wall are no frontiers. The map version does not change below.
        let mut m = LevelMap::new();
        m.sweep_depth = 13;
        m.depth = 13;
        let cells = [
            ((10, 4), '.'),
            ((11, 4), '.'),
            ((10, 3), '|'),
            ((9, 4), '-'),
            ((9, 5), '-'),
            ((10, 5), '.'),
            ((11, 5), '.'),
            ((12, 4), '.'),
            ((12, 5), '.'),
            ((12, 6), '.'),
            ((10, 6), '.'),
            ((11, 6), '.'),
            ((9, 6), '-'),
        ];
        for (p, ch) in cells {
            let i = idx(p);
            m.known[i] = 1;
            m.ground[i] = ch;
            m.pch[i] = ch;
        }
        let on = m.frontiers();
        m.depth = 12;
        let off = m.frontiers();
        assert_eq!(off.len(), on.len() + 2);
        assert!(on.iter().all(|f| off.contains(f)));
        m.depth = 13;
        assert_eq!(m.frontiers(), on);
    }
}
