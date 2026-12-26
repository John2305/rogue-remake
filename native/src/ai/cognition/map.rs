//! What the player knows about the level: terrain, what it has walked and searched.
use crate::ai::nav::{self, CELLS, CellMap, NavMap, Pos, W, idx, pos};
use std::cell::RefCell;
use std::collections::{BTreeMap, BTreeSet};
mod search;
mod sweep;
pub use search::Frontier;

pub type Rect = (i32, i32, i32, i32);
pub type Rooms = (Vec<Rect>, Vec<bool>, Vec<bool>, Vec<i32>);
#[derive(Clone, Debug, PartialEq)]
pub struct SearchSpot {
    pub spot: Pos,
    pub confidence: f64,
    pub hidden: Option<Pos>,
    pub cost: Option<f64>,
}

#[derive(Clone, Debug, Default)]
pub struct SearchOptions {
    pub blocked: Vec<usize>,
    pub nospot: BTreeSet<usize>,
    pub blacklist: BTreeSet<Pos>,
    pub spent: Option<BTreeMap<Pos, i32>>,
    pub rounds: Option<i32>,
    pub costs: bool,
}
#[derive(Clone, Debug, Default)]
pub struct SearchState {
    pub spot_order: Vec<Pos>,
    pub spot_limit: BTreeMap<Pos, i32>,
    pub spot_kind: BTreeMap<Pos, char>,
}
#[derive(Clone, Debug)]
pub struct LevelMap {
    pub pch: Vec<char>,
    pub walk: Vec<u8>,
    pub stepok: Vec<u8>,
    pub trap: BTreeMap<usize, (Option<i32>, bool)>,
    pub trap_order: Vec<usize>,
    pub item_order: Vec<usize>,
    trap_mask: Vec<bool>,
    pub seen: Vec<u8>,
    pub searched: Vec<u8>,
    pub visible: Vec<bool>,
    pub items: BTreeMap<usize, char>,
    pub known: Vec<u8>,
    pub stood: Vec<u8>,
    pub near_stood: Vec<u8>,
    pub ground: Vec<char>,
    pub under_mon: BTreeSet<usize>,
    pub stairs_known: bool,
    pub version: u64,
    pub depth: i32,
    /// First level on which `relevant_only` applies (`Params::sweep_depth`).
    pub sweep_depth: i32,
    /// The final recipe: once a maze has been walked completely, do not search inside it.
    pub skip_walked_mazes: bool,
    pub room_rects: Vec<Rect>,
    pub room_sure: Vec<bool>,
    pub room_slots: Vec<i32>,
    pub dropped: BTreeMap<usize, char>,
    pub here: Option<usize>,
    pub halu_dirty: BTreeSet<usize>,
    pub search: RefCell<SearchState>,
    pub(crate) rooms_cache: Option<(u64, Rooms)>,
    sweep_memo: sweep::Memo,
    front_cache: RefCell<Option<(u64, bool, bool, Vec<Frontier>)>>,
    cand_cache: RefCell<Option<search::CandidateCache>>,
}
impl Default for LevelMap {
    fn default() -> Self {
        Self::new()
    }
}
impl LevelMap {
    pub fn new() -> Self {
        Self {
            pch: vec![' '; CELLS],
            walk: vec![0; CELLS],
            stepok: vec![0; CELLS],
            trap: BTreeMap::new(),
            trap_order: Vec::new(),
            item_order: Vec::new(),
            trap_mask: vec![false; CELLS],
            seen: vec![0; CELLS],
            searched: vec![0; CELLS],
            visible: vec![false; CELLS],
            items: BTreeMap::new(),
            known: vec![0; CELLS],
            stood: vec![0; CELLS],
            near_stood: vec![0; CELLS],
            ground: vec![' '; CELLS],
            under_mon: BTreeSet::new(),
            stairs_known: false,
            version: 0,
            depth: 0,
            sweep_depth: crate::ai::config::Params::default().sweep_depth,
            skip_walked_mazes: false,
            room_rects: Vec::new(),
            room_sure: Vec::new(),
            room_slots: Vec::new(),
            dropped: BTreeMap::new(),
            here: None,
            halu_dirty: BTreeSet::new(),
            search: RefCell::default(),
            rooms_cache: None,
            front_cache: RefCell::default(),
            sweep_memo: sweep::Memo::default(),
            cand_cache: RefCell::default(),
        }
    }
    pub fn nav(&self) -> NavMap<'_> {
        NavMap {
            walk: &self.walk,
            stepok: &self.stepok,
            traps: &self.trap_mask,
        }
    }
    pub fn set_trap(&mut self, i: usize, kind: Option<i32>) {
        if self.trap.insert(i, (kind, true)).is_none() {
            self.trap_order.push(i);
        }
        self.trap_mask[i] = true;
    }
    pub fn walkable(&self, i: usize) -> bool {
        self.walk[i] != 0
    }
    pub fn known_trap(&self, i: usize) -> bool {
        self.trap_mask[i]
    }
    pub fn credit_neighbours(&mut self, p: Pos, n: i32) {
        for j in neighbours(idx(p)) {
            self.searched[j] = (self.searched[j] as i32 + n).clamp(0, 255) as u8;
        }
    }
    /// What the first search spot on the way to `goal` costs in steps and searches.
    pub fn first_plan_cost(&self, start: Pos, goal: Pos, blocked: Vec<usize>) -> Option<f64> {
        let opts = SearchOptions {
            costs: true,
            blocked,
            ..Default::default()
        };
        let first = self.search_plan(start, &[goal], &opts).into_iter().next()?;
        // A guessed hidden cell adds its distance to the goal; everything else is whole steps.
        first
            .cost
            .map(|c| if first.hidden.is_some() { c } else { c.trunc() })
    }
    pub fn search_plan(&self, start: Pos, goals: &[Pos], opts: &SearchOptions) -> Vec<SearchSpot> {
        self.screen_plan(start, goals, opts)
    }
}
pub fn in_level(p: Pos) -> bool {
    (1..=22).contains(&p.0) && (0..W as i32).contains(&p.1)
}
// Terrain never changes which cells border a square. This order is
// row-major, distinct from the movement order used by navigation.
static ADJACENT: [(u8, [u16; 8]); CELLS] = {
    let mut table = [(0, [0; 8]); CELLS];
    let mut i = 0;
    while i < CELLS {
        let mut n = 0;
        let mut offset = 0;
        while offset < 9 {
            let y = (i / W) as i32 + offset / 3 - 1;
            let x = (i % W) as i32 + offset % 3 - 1;
            if offset != 4 && y >= 1 && y <= 22 && x >= 0 && x < W as i32 {
                table[i].1[n] = (y * W as i32 + x) as u16;
                n += 1;
            }
            offset += 1;
        }
        table[i].0 = n as u8;
        i += 1;
    }
    table
};

pub fn neighbours(i: usize) -> impl Iterator<Item = usize> {
    let cells = ADJACENT
        .get(i)
        .map_or(&[][..], |(n, row)| &row[..*n as usize]);
    cells.iter().map(|&j| usize::from(j))
}

#[test]
fn neighbourhoods_preserve_row_order_including_status_lines() {
    for i in 0..=CELLS {
        let (y, x) = pos(i);
        let expected: Vec<_> = (y - 1..=y + 1)
            .flat_map(|yy| (x - 1..=x + 1).map(move |xx| (yy, xx)))
            .filter(|&p| p != (y, x) && in_level(p))
            .map(idx)
            .collect();
        assert_eq!(neighbours(i).collect::<Vec<_>>(), expected);
    }
}
pub fn slot_of((y, x): Pos) -> i32 {
    (y.max(0) / 8).min(2) * 3 + ((x - 1).max(0) / 26).min(2)
}
pub fn slot_box(s: i32) -> Rect {
    let tx = 1 + 26 * (s % 3);
    let ty = 8 * (s / 3);
    (1.max(ty), tx, ty + 6, tx + 24)
}
