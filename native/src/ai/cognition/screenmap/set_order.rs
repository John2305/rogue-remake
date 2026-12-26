//! Preserve CPython set iteration when unchanged screen rows are reconfirmed.
//! The order is observable if confirmation discovers multiple marked cells.
use super::*;

#[derive(Clone, Copy)]
struct Entry {
    index: usize,
    hash: u64,
}
struct Set {
    table: Vec<Option<Entry>>,
    used: usize,
}
impl Set {
    fn new() -> Self {
        Self {
            table: vec![None; 8],
            used: 0,
        }
    }
    fn place(&mut self, e: Entry) -> bool {
        let mask = self.table.len() - 1;
        let mut perturb = e.hash;
        let mut i = e.hash as usize & mask;
        loop {
            let stop = if i + 9 <= mask { i + 9 } else { i };
            for slot in &mut self.table[i..=stop] {
                match slot {
                    None => {
                        *slot = Some(e);
                        self.used += 1;
                        return true;
                    }
                    Some(old) if old.index == e.index => return false,
                    _ => {}
                }
            }
            perturb >>= 5;
            i = (i * 5 + 1 + perturb as usize) & mask;
        }
    }
    fn resize(&mut self, minimum: usize) {
        let mut size = 8;
        while size <= minimum {
            size *= 2;
        }
        if size == self.table.len() {
            return;
        }
        let old = std::mem::replace(&mut self.table, vec![None; size]);
        self.used = 0;
        for e in old.into_iter().flatten() {
            self.place(e);
        }
    }
    fn add(&mut self, e: Entry) {
        if self.place(e) && self.used * 5 >= (self.table.len() - 1) * 3 {
            self.resize(self.used * 4);
        }
    }
    fn update(&mut self, other: &Set) {
        if other.used == 0 {
            return;
        }
        if (self.used + other.used) * 5 >= (self.table.len() - 1) * 3 {
            self.resize((self.used + other.used) * 2);
        }
        if self.used == 0 && self.table.len() == other.table.len() {
            self.table.clone_from(&other.table);
            self.used = other.used;
            return;
        }
        for &e in other.table.iter().flatten() {
            self.place(e);
        }
    }
}
fn tuple_hash((y, x): Pos) -> u64 {
    let mut hash = 2870177450012600261u64;
    for value in [y, x] {
        hash = hash.wrapping_add((value as u64).wrapping_mul(14029467366897019727));
        hash = hash.rotate_left(31).wrapping_mul(11400714785074694791);
    }
    hash = hash.wrapping_add(2 ^ (2870177450012600261u64 ^ 3527539));
    if hash == u64::MAX { 1546275796 } else { hash }
}
pub fn confirm_order(hero: Pos, visible: &[bool], entered: bool) -> Vec<usize> {
    let mut near = Set::new();
    for i in neighbours(idx(hero)) {
        near.add(Entry {
            index: i,
            hash: i as u64,
        });
    }
    let mut confirm = Set::new();
    confirm.update(&near);
    if entered {
        let mut coords = Set::new();
        for i in std::iter::once(idx(hero))
            .chain(neighbours(idx(hero)))
            .chain(0..visible.len())
        {
            if visible[i] {
                coords.add(Entry {
                    index: i,
                    hash: tuple_hash(pos(i)),
                });
            }
        }
        let mut frozen = Set::new();
        frozen.update(&coords);
        let mut cells = Set::new();
        for e in frozen.table.into_iter().flatten() {
            cells.add(Entry {
                index: e.index,
                hash: e.index as u64,
            });
        }
        confirm.update(&cells);
    }
    confirm
        .table
        .into_iter()
        .flatten()
        .map(|e| e.index)
        .collect()
}
