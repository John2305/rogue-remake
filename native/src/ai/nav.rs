//! Paths through a perceived level. Indices refer to the 24 by 80 character screen.
use std::cmp::Reverse;
use std::collections::{BinaryHeap, HashMap, HashSet, VecDeque};
use std::ops::Index;
use std::rc::Rc;

pub const W: usize = 80;
pub const CELLS: usize = 24 * W;
pub type Pos = (i32, i32);
pub const DIR_KEYS: [(Pos, char); 8] = [
    ((-1, 0), 'k'),
    ((1, 0), 'j'),
    ((0, -1), 'h'),
    ((0, 1), 'l'),
    ((-1, -1), 'y'),
    ((-1, 1), 'u'),
    ((1, -1), 'b'),
    ((1, 1), 'n'),
];

#[derive(Debug, Clone, Copy)]
pub struct NavMap<'a> {
    pub walk: &'a [u8],
    pub stepok: &'a [u8],
    pub traps: &'a [bool],
}

pub fn idx((y, x): Pos) -> usize {
    (y * W as i32 + x) as usize
}
pub fn pos(i: usize) -> Pos {
    ((i / W) as i32, (i % W) as i32)
}
/// The screen cell numbered `y * 80 + x`, when that number lies on the screen.
///
/// Used for the ring of cells around a monster. Beside the left or right edge x may be -1 or 80:
/// the number then falls on the neighbouring row, where the cell is never one the hero can use.
pub fn ring_cell((y, x): Pos) -> Option<usize> {
    let n = y * W as i32 + x;
    (0..CELLS as i32).contains(&n).then_some(n as usize)
}

pub fn dir_key(a: Pos, b: Pos) -> Option<char> {
    DIR_KEYS
        .iter()
        .find(|(d, _)| *d == (b.0 - a.0, b.1 - a.1))
        .map(|(_, k)| *k)
}
pub fn step(a: Pos, key: char) -> Option<Pos> {
    DIR_KEYS
        .iter()
        .find(|(_, k)| *k == key)
        .map(|((dy, dx), _)| (a.0 + dy, a.1 + dx))
}
pub fn chebyshev(a: Pos, b: Pos) -> i32 {
    (a.0 - b.0).abs().max((a.1 - b.1).abs())
}
pub fn adjacent(a: Pos, b: Pos) -> bool {
    chebyshev(a, b) == 1
}
pub fn diag_ok(lm: NavMap, i: usize, j: usize) -> bool {
    let (ay, ax) = (i / W, i % W);
    let (by, bx) = (j / W, j % W);
    ay == by || ax == bx || (lm.stepok[by * W + ax] != 0 && lm.stepok[ay * W + bx] != 0)
}
pub fn can_step(lm: NavMap, a: Pos, b: Pos) -> bool {
    adjacent(a, b) && diag_ok(lm, idx(a), idx(b))
}
fn neighbours(i: usize) -> impl Iterator<Item = usize> {
    let (y, x) = pos(i);
    DIR_KEYS.iter().filter_map(move |((dy, dx), _)| {
        let p = (y + dy, x + dx);
        ((1..=22).contains(&p.0) && (0..W as i32).contains(&p.1)).then(|| idx(p))
    })
}

pub fn moves(lm: NavMap<'_>, i: usize, ok: Option<&[u8]>) -> Vec<usize> {
    let ok = ok.unwrap_or(lm.walk);
    neighbours(i)
        .filter(|&j| ok[j] != 0 && diag_ok(lm, i, j))
        .collect()
}
pub fn passable(lm: NavMap, blocked: &[usize], extra: &[usize], traps: bool) -> Vec<u8> {
    let mut ok = lm.walk.to_vec();
    for &i in extra {
        ok[i] = 1;
    }
    if !traps && lm.traps.contains(&true) {
        for (i, t) in lm.traps.iter().enumerate() {
            if *t {
                ok[i] = 0;
            }
        }
    }
    for &i in blocked {
        ok[i] = 0;
    }
    ok
}

/// Keep Python dictionary insertion order when clients iterate reachable cells.
#[derive(Clone, Debug)]
pub struct CellMap<T> {
    values: Vec<Option<T>>,
    order: Vec<usize>,
}
impl<T> Default for CellMap<T> {
    fn default() -> Self {
        Self {
            values: (0..CELLS).map(|_| None).collect(),
            order: Vec::new(),
        }
    }
}
impl<T> CellMap<T> {
    pub fn get(&self, i: usize) -> Option<&T> {
        self.values.get(i)?.as_ref()
    }
    pub fn contains(&self, i: usize) -> bool {
        self.get(i).is_some()
    }
    pub fn insert(&mut self, i: usize, v: T) {
        if self.values[i].is_none() {
            self.order.push(i);
        }
        self.values[i] = Some(v);
    }
    pub fn iter(&self) -> impl Iterator<Item = (usize, &T)> {
        self.order
            .iter()
            .map(|&i| (i, self.values[i].as_ref().unwrap()))
    }
}
impl<T> Index<usize> for CellMap<T> {
    type Output = T;
    fn index(&self, i: usize) -> &T {
        self.get(i).unwrap()
    }
}
pub type DistMap = CellMap<i32>;

fn route(parent: impl Fn(usize) -> usize, start: usize, mut end: usize) -> Vec<usize> {
    let mut result = Vec::new();
    while end != start {
        result.push(end);
        end = parent(end);
    }
    result.reverse();
    result
}

pub fn bfs_path(lm: NavMap, s: usize, goals: &HashSet<usize>, ok: &[u8]) -> Option<Vec<usize>> {
    if goals.contains(&s) {
        return Some(Vec::new());
    }
    let mut par = CellMap::default();
    par.insert(s, s);
    let mut q = VecDeque::from([s]);
    while let Some(i) = q.pop_front() {
        for j in neighbours(i) {
            if par.contains(j) || !diag_ok(lm, i, j) {
                continue;
            }
            // A monster or a closed cell may be an attack/search destination.
            if goals.contains(&j) {
                par.insert(j, i);
                return Some(route(|i| par[i], s, j));
            }
            if ok[j] != 0 {
                par.insert(j, i);
                q.push_back(j);
            }
        }
    }
    None
}
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Traps {
    Avoid,
    Never,
    Ok,
}
pub fn path(
    lm: NavMap,
    s: usize,
    goals: &[usize],
    blocked: &[usize],
    extra: &[usize],
    traps: Traps,
) -> Option<Vec<usize>> {
    if goals.is_empty() {
        return None;
    }
    let goals = goals.iter().copied().collect();
    if traps != Traps::Ok && lm.traps.contains(&true) {
        let p = bfs_path(lm, s, &goals, &passable(lm, blocked, extra, false));
        if p.is_some() || traps == Traps::Never {
            return p;
        }
    }
    bfs_path(lm, s, &goals, &passable(lm, blocked, extra, true))
}

fn bfs(lm: NavMap, s: usize, ok: &[u8], mut parent: Option<&mut CellMap<i32>>) -> DistMap {
    let mut dist = CellMap::default();
    dist.order.reserve(256);
    dist.insert(s, 0);
    // One byte answers both "passable" and "not queued". The board is
    // small, and a corridor has many blocked or already visited neighbours.
    let mut free = [0u8; CELLS];
    free[W..23 * W].copy_from_slice(&ok[W..23 * W]);
    free[s] = 0;
    if let Some(p) = parent.as_mut() {
        p.values[s] = Some(-1);
    }
    // Discovery order is already the FIFO. Keep DIR_KEYS tie breaking, even
    // for a start outside play rows. Only the destination must be in bounds.
    let mut head = 0;
    while head < dist.order.len() {
        let i = dist.order[head];
        head += 1;
        let d = dist[i] + 1;
        let mut visit = |j: usize| {
            if free[j] != 0 {
                free[j] = 0;
                dist.values[j] = Some(d);
                dist.order.push(j);
                if let Some(p) = parent.as_mut() {
                    p.values[j] = Some(i as i32);
                }
            }
        };
        let x = i % W;
        let up = i >= 2 * W;
        let down = i < 22 * W;
        let horizontal = (W..23 * W).contains(&i);
        if up {
            visit(i - W);
        }
        if down {
            visit(i + W);
        }
        if horizontal && x > 0 {
            visit(i - 1);
        }
        if horizontal && x + 1 < W {
            visit(i + 1);
        }
        // Diagonals check the two orthogonal terrain cells, not the
        // temporary passability mask (a blocked monster can be adjacent).
        let left = x > 0 && lm.stepok[i - 1] != 0;
        let right = x + 1 < W && lm.stepok[i + 1] != 0;
        if up && lm.stepok[i - W] != 0 {
            if left {
                visit(i - W - 1);
            }
            if right {
                visit(i - W + 1);
            }
        }
        if down && lm.stepok[i + W] != 0 {
            if left {
                visit(i + W - 1);
            }
            if right {
                visit(i + W + 1);
            }
        }
    }
    // Parent entries are created in precisely the same discovery order.
    if let Some(p) = parent {
        p.order.clone_from(&dist.order);
    }
    dist
}
pub fn dist_map(lm: NavMap, s: usize, blocked: &[usize], extra: &[usize], traps: bool) -> DistMap {
    let ok = passable(lm, blocked, extra, traps);
    if let Some((dist, _)) = cached_tree(lm, s, &ok) {
        return (*dist).clone();
    }
    // Several plans price the walk back to the same staircase. Keep the
    // distance-only calls separate, so they do not evict the player's tree.
    struct Distances {
        s: usize,
        ok: Vec<u8>,
        stepok: Vec<u8>,
        dist: DistMap,
    }
    thread_local! {
        static MAPS: std::cell::RefCell<Vec<Distances>> = const { std::cell::RefCell::new(Vec::new()) };
    }
    MAPS.with(|maps| {
        let mut entries = maps.borrow_mut();
        if let Some(entry) = entries
            .iter()
            .rev()
            .find(|e| e.s == s && e.ok == ok && e.stepok == lm.stepok)
        {
            return entry.dist.clone();
        }
        let dist = bfs(lm, s, &ok, None);
        if entries.len() == 3 {
            entries.remove(0);
        }
        entries.push(Distances {
            s,
            ok,
            stepok: lm.stepok.to_vec(),
            dist: dist.clone(),
        });
        dist
    })
}

// Only these three inputs are consulted by bfs. Copies of the masks
// also catch edits through the same map.
struct RecentTree {
    start: usize,
    ok: Vec<u8>,
    stepok: Vec<u8>,
    dist: Rc<DistMap>,
    par: Rc<CellMap<i32>>,
}

thread_local! {
    static RECENT: std::cell::RefCell<Vec<RecentTree>> = const { std::cell::RefCell::new(Vec::new()) };
}

fn cached_tree(lm: NavMap, s: usize, ok: &[u8]) -> Option<(Rc<DistMap>, Rc<CellMap<i32>>)> {
    RECENT.with(|list| {
        let list = list.borrow();
        let t = list
            .iter()
            .rev()
            .find(|t| t.start == s && t.ok == ok && t.stepok == lm.stepok)?;
        Some((Rc::clone(&t.dist), Rc::clone(&t.par)))
    })
}

#[derive(Clone, Debug)]
pub struct Tree<'a> {
    pub lm: NavMap<'a>,
    pub s: usize,
    /// The squares the paths may use.
    pub ok: Vec<u8>,
    pub dist: Rc<DistMap>,
    pub par: Rc<CellMap<i32>>,
}
impl<'a> Tree<'a> {
    pub fn new(lm: NavMap<'a>, s: usize, blocked: &[usize], extra: &[usize], traps: bool) -> Self {
        let ok = passable(lm, blocked, extra, traps);
        Self::from_passable(lm, s, ok)
    }
    pub fn from_passable(lm: NavMap<'a>, s: usize, ok: Vec<u8>) -> Self {
        let (dist, par) = cached_tree(lm, s, &ok).unwrap_or_else(|| {
            let mut par = CellMap::default();
            let dist = Rc::new(bfs(lm, s, &ok, Some(&mut par)));
            let par = Rc::new(par);
            RECENT.with(|list| {
                let mut list = list.borrow_mut();
                if list.len() == 2 {
                    list.remove(0);
                }
                list.push(RecentTree {
                    start: s,
                    ok: ok.clone(),
                    stepok: lm.stepok.to_vec(),
                    dist: Rc::clone(&dist),
                    par: Rc::clone(&par),
                });
            });
            (dist, par)
        });
        Self {
            lm,
            s,
            ok,
            dist,
            par,
        }
    }
    pub fn entry(&self, g: usize) -> Option<(usize, i32)> {
        if let Some(&d) = self.dist.get(g) {
            return Some((g, d));
        }
        neighbours(g)
            .filter(|&j| diag_ok(self.lm, j, g))
            .filter_map(|j| self.dist.get(j).map(|d| (j, d + 1)))
            .min_by_key(|&(_, d)| d)
    }
    pub fn dist_to(&self, g: usize) -> Option<i32> {
        self.entry(g).map(|(_, d)| d)
    }
    pub fn path_to(&self, g: usize) -> Option<Vec<usize>> {
        let (j, _) = self.entry(g)?;
        let mut result = route(|i| self.par[i] as usize, self.s, j);
        if j != g {
            result.push(g);
        }
        Some(result)
    }
}

#[test]
fn cached_paths_depend_on_origin_walls_diagonals_and_blockers() {
    let a = idx((3, 4));
    let z = idx((4, 5));
    let mut walk = vec![0; CELLS];
    let mut traps = vec![false; CELLS];
    for i in [a, a + 1, z - 1, z] {
        walk[i] = 1;
    }
    let mut diag = walk.clone();
    {
        let lm = NavMap {
            walk: &walk,
            stepok: &diag,
            traps: &traps,
        };
        let tree = Tree::new(lm, a, &[], &[], false);
        assert_eq!(tree.path_to(z), Some(vec![z]));
        assert!(Rc::ptr_eq(
            &tree.dist,
            &Tree::new(lm, a, &[], &[], false).dist
        ));
        assert_eq!(dist_map(lm, z, &[], &[], true)[z], 0);
        assert!(!Tree::new(lm, a, &[z], &[], false).dist.contains(z));
    }
    diag[z - 1] = 0;
    traps[a + 1] = true;
    let lm = NavMap {
        walk: &walk,
        stepok: &diag,
        traps: &traps,
    };
    let tree = Tree::new(lm, a, &[], &[], false);
    assert_eq!(tree.path_to(z), Some(vec![z - 1, z]));
    assert_eq!(dist_map(lm, a, &[], &[], false)[z], 2);
    assert!(!Tree::new(lm, a, &[z - 1], &[], false).dist.contains(z));
}

pub fn dist_cp(a: usize, b: usize) -> i32 {
    let (ay, ax) = pos(a);
    let (by, bx) = pos(b);
    (ay - by) * (ay - by) + (ax - bx) * (ax - bx)
}
pub fn strikes(lm: NavMap, c: usize, me: usize) -> bool {
    chebyshev(pos(c), pos(me)) == 1 && diag_ok(lm, c, me)
}
pub fn chase_step(
    lm: NavMap,
    c: usize,
    me: usize,
    occ: &HashSet<usize>,
    far: &mut HashMap<usize, DistMap>,
) -> usize {
    let mut best = (dist_cp(c, me), chebyshev(pos(c), pos(me)), c);
    let mut options = Vec::with_capacity(8);
    for j in neighbours(c) {
        if j == me || occ.contains(&j) || lm.stepok[j] == 0 || lm.walk[j] == 0 || !diag_ok(lm, c, j)
        {
            continue;
        }
        options.push(j);
        best = best.min((dist_cp(j, me), chebyshev(pos(j), pos(me)), j));
    }
    if best.2 != c {
        return best.2;
    }
    let dm = far
        .entry(me)
        .or_insert_with(|| dist_map(lm, me, &[], &[], true));
    options
        .into_iter()
        .filter_map(|j| dm.get(j).copied().map(|d| (d, j)))
        .filter(|(d, _)| dm.get(c).is_none_or(|cur| d < cur))
        .min()
        .map_or(c, |(_, j)| j)
}

#[derive(Clone, Copy, Debug, Default)]
pub struct Chaser {
    pub fly: bool,
    pub haste: bool,
}
pub fn chasers_move(
    lm: NavMap,
    me: usize,
    chasers: &[usize],
    kinds: &[Chaser],
    occupied: &[usize],
    far: &mut HashMap<usize, DistMap>,
) -> Option<Vec<usize>> {
    let mut positions = chasers.to_vec();
    for (i, k) in kinds.iter().enumerate() {
        let mut occ: HashSet<_> = occupied.iter().copied().collect();
        occ.extend(
            positions
                .iter()
                .enumerate()
                .filter_map(|(n, &p)| (n != i).then_some(p)),
        );
        let mut c = positions[i];
        for r in 0..if k.fly { 2 } else { 1 } {
            if r == 1 && dist_cp(c, me) < 3 {
                break;
            }
            for _ in 0..if k.haste { 2 } else { 1 } {
                if strikes(lm, c, me) {
                    return None;
                }
                c = chase_step(lm, c, me, &occ, far);
            }
        }
        positions[i] = c;
    }
    Some(positions)
}
pub fn kite_ok(
    lm: NavMap,
    start: usize,
    path: &[usize],
    chasers: &[usize],
    kinds: &[Chaser],
    occupied: &[usize],
) -> bool {
    let mut far = HashMap::new();
    let mut ch = chasers.to_vec();
    let mut me = start;
    for &j in path {
        if chebyshev(pos(me), pos(j)) != 1
            || !diag_ok(lm, me, j)
            || lm.walk[j] == 0
            || ch.contains(&j)
            || occupied.contains(&j)
        {
            return false;
        }
        me = j;
        let Some(next) = chasers_move(lm, me, &ch, kinds, occupied, &mut far) else {
            return false;
        };
        ch = next;
    }
    true
}
pub fn kite_path(
    lm: NavMap,
    start: usize,
    goals: &[usize],
    chasers: &[usize],
    kinds: &[Chaser],
    blocked: &[usize],
    occupied: &[usize],
    max_depth: i32,
    max_states: usize,
) -> Option<Vec<usize>> {
    kite_search(
        lm, start, goals, chasers, kinds, blocked, occupied, max_depth, max_states,
    )
    .ok()
}
/// `kite_path` with the reason of a failure: `unreach` when no goal can be walked to from the
/// start, `states` when the state limit stopped the search, `depth` when the search ran dry
/// after cutting at least one route at the depth limit, `caught` when every route within the
/// limits ends in a pursuer's reach.
pub fn kite_search(
    lm: NavMap,
    start: usize,
    goals: &[usize],
    chasers: &[usize],
    kinds: &[Chaser],
    blocked: &[usize],
    occupied: &[usize],
    max_depth: i32,
    max_states: usize,
) -> Result<Vec<usize>, &'static str> {
    kite_run(
        lm, start, goals, chasers, kinds, blocked, occupied, max_depth, max_states, false,
    )
}
type KiteState = ((usize, Vec<usize>), Option<usize>, i32);
fn kite_route(states: &[KiteState], id: usize) -> Vec<usize> {
    let mut out = Vec::new();
    let mut cursor = id;
    while let Some(prev) = states[cursor].1 {
        out.push(states[cursor].0.0);
        cursor = prev;
    }
    out.reverse();
    out
}
/// The search behind `kite_path`. `leave_trap` lets the hero start on a trap he already stands on.
pub fn kite_run(
    lm: NavMap,
    start: usize,
    goals: &[usize],
    chasers: &[usize],
    kinds: &[Chaser],
    blocked: &[usize],
    occupied: &[usize],
    max_depth: i32,
    max_states: usize,
    leave_trap: bool,
) -> Result<Vec<usize>, &'static str> {
    let ok = passable(lm, blocked, &[], false);
    let mut hmap = DistMap::default();
    for &g in goals {
        for (j, &d) in dist_map(lm, g, blocked, &[], false).iter() {
            if hmap.get(j).is_none_or(|&v| d < v) {
                hmap.insert(j, d);
            }
        }
    }
    // The reverse walk cannot enter a known trap. If the hero is
    // already there, attach that single source to its legal exits.
    // The forward mask still prevents re-entry or crossing any trap.
    if leave_trap
        && !hmap.contains(start)
        && lm.traps.get(start) == Some(&true)
        && !blocked.contains(&start)
        && let Some(d) = moves(lm, start, Some(&ok))
            .into_iter()
            .filter_map(|j| hmap.get(j).copied())
            .min()
    {
        hmap.insert(start, d + 1);
    }
    let Some(&h) = hmap.get(start) else {
        return Err("unreach");
    };
    let mut cut = false;
    let initial = (start, chasers.to_vec());
    let mut states = vec![(initial.clone(), None::<usize>, 0)];
    let mut seen = HashSet::from([initial]);
    let mut heap = BinaryHeap::from([Reverse((h, 0usize))]);
    let mut far = HashMap::new();
    while let Some(Reverse((_, id))) = heap.pop() {
        let ((me, ch), _, d) = states[id].clone();
        if d > 0 && goals.contains(&me) {
            return Ok(kite_route(&states, id));
        }
        if d >= max_depth {
            cut = true;
            continue;
        }
        for j in neighbours(me) {
            if ok[j] == 0 || ch.contains(&j) || !diag_ok(lm, me, j) {
                continue;
            }
            let Some(&h) = hmap.get(j) else {
                continue;
            };
            let Some(nch) = chasers_move(lm, j, &ch, kinds, occupied, &mut far) else {
                continue;
            };
            let next = (j, nch);
            if !seen.insert(next.clone()) {
                continue;
            }
            if seen.len() > max_states {
                return Err("states");
            }
            heap.push(Reverse((d + 1 + h, states.len())));
            states.push((next, Some(id), d + 1));
        }
    }
    Err(if cut { "depth" } else { "caught" })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bfs_matches_ordered_moves_including_screen_edges() {
        for mask in [0usize, 7, 13] {
            let walk: Vec<_> = (0..CELLS).map(|i| u8::from((i * mask) % 17 < 14)).collect();
            let stepok: Vec<_> = (0..CELLS).map(|i| u8::from((i * mask) % 19 < 15)).collect();
            let lm = NavMap {
                walk: &walk,
                stepok: &stepok,
                traps: &[false; CELLS],
            };
            for start in [
                0,
                W - 1,
                W,
                W * 2 - 1,
                CELLS / 2 + 40,
                W * 23 - 1,
                W * 23,
                CELLS - 1,
            ] {
                let mut q = VecDeque::from([start]);
                let mut expected = DistMap::default();
                let mut parents = CellMap::default();
                expected.insert(start, 0);
                parents.insert(start, -1);
                while let Some(i) = q.pop_front() {
                    for j in moves(lm, i, None) {
                        if !expected.contains(j) {
                            expected.insert(j, expected[i] + 1);
                            parents.insert(j, i as i32);
                            q.push_back(j);
                        }
                    }
                }
                let mut par = CellMap::default();
                let actual = bfs(lm, start, &walk, Some(&mut par));
                assert_eq!(expected.values, actual.values);
                assert_eq!(expected.order, actual.order);
                assert_eq!(parents.values, par.values);
                assert_eq!(parents.order, par.order);
                assert_eq!(bfs(lm, start, &walk, None).order, actual.order);
            }
        }
    }

    /// A passage along row 5 from x = 2 to x = 20, and a lone cell at (10, 40).
    fn passage() -> (Vec<u8>, Vec<bool>) {
        let mut walk = vec![0u8; W * 24];
        for x in 2..=20 {
            walk[idx((5, x))] = 1;
        }
        walk[idx((10, 40))] = 1;
        (walk, vec![false; W * 24])
    }

    #[test]
    fn escape_can_start_on_a_trap_but_cannot_cross_another() {
        let (walk, mut traps) = passage();
        let start = idx((5, 10));
        traps[start] = true;
        let run = |traps: &[bool], allow| {
            let lm = NavMap {
                walk: &walk,
                stepok: &walk,
                traps,
            };
            kite_run(
                lm,
                start,
                &[start + 5],
                &[start - 1],
                &[Chaser::default()],
                &[],
                &[],
                60,
                4000,
                allow,
            )
        };
        assert_eq!(run(&traps, false), Err("unreach"));
        assert_eq!(run(&traps, true), Ok((start + 1..=start + 5).collect()));
        traps[start + 2] = true;
        assert_eq!(run(&traps, true), Err("unreach"));
    }

    #[test]
    fn kite_search_names_why_no_route_was_found() {
        let (walk, traps) = passage();
        let lm = NavMap {
            walk: &walk,
            stepok: &walk,
            traps: &traps,
        };
        let me = idx((5, 10));
        let goal = [idx((5, 18))];
        let slow = [Chaser::default()];
        let run = |goals: &[usize], chaser: Pos, depth: i32, states: usize| {
            kite_search(
                lm,
                me,
                goals,
                &[idx(chaser)],
                &slow,
                &[],
                &[],
                depth,
                states,
            )
        };
        // a pursuer four cells behind never catches up: the route is the eight steps to the goal
        assert_eq!(run(&goal, (5, 6), 60, 4000).map(|p| p.len()), Ok(8));
        assert_eq!(
            kite_path(lm, me, &goal, &[idx((5, 6))], &slow, &[], &[], 60, 4000).map(|p| p.len()),
            Some(8)
        );
        assert_eq!(run(&[idx((10, 40))], (5, 6), 60, 4000), Err("unreach"));
        assert_eq!(run(&goal, (5, 6), 3, 4000), Err("depth"));
        assert_eq!(run(&goal, (5, 6), 60, 2), Err("states"));
        // the pursuer stands between the hero and the goal
        assert_eq!(run(&goal, (5, 12), 60, 4000), Err("caught"));
    }
}
