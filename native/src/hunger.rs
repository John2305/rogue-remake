//! The player's observable food interval and its residue constraint.
use crate::rng::Rng;

const USES: [i32; 14] = [1, 1, 1, -3, -5, 0, 0, -3, -3, 2, -2, 0, 1, 1];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct FoodRing {
    pub kind: usize,
    /// Identification of this kind in the shared ring table.
    pub known: bool,
}

impl FoodRing {
    pub fn eat(self, rng: &mut Rng) -> i32 {
        let mut cost = USES[self.kind];
        if cost < 0 {
            cost = i32::from(rng.rnd(-cost) == 0);
        }
        if self.kind == 10 { -cost } else { cost }
    }

    fn range(self) -> (i32, i32) {
        if !self.known {
            return (-1, 2);
        }
        let cost = USES[self.kind];
        if cost >= 0 {
            (cost, cost)
        } else if self.kind == 10 {
            (-1, 0)
        } else {
            (0, 1)
        }
    }

    fn uncertain(self) -> bool {
        !self.known || USES[self.kind] < 0
    }
}

pub fn use_range(rings: [Option<FoodRing>; 2], amulet: bool) -> (i32, i32) {
    let mut low = 1 - i32::from(amulet);
    let mut high = low;
    for ring in rings.into_iter().flatten() {
        let (a, b) = ring.range();
        low += a;
        high += b;
    }
    (low, high)
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum HungerEvent {
    Hungry,
    Weak,
    Faint,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct FoodEstimate {
    pub low: i32,
    pub high: i32,
    pub modulus: i32,
    pub residue: i32,
    pub unseen: bool,
}

impl Default for FoodEstimate {
    fn default() -> Self {
        Self {
            low: 1300,
            high: 1300,
            modulus: 1,
            residue: 0,
            unseen: false,
        }
    }
}

impl FoodEstimate {
    pub fn display(self, rings: [Option<FoodRing>; 2]) -> (Option<i32>, &'static str) {
        if rings.into_iter().flatten().any(FoodRing::uncertain) {
            (None, "ring")
        } else if self.low == self.high {
            (Some(self.low), "")
        } else {
            (None, "time")
        }
    }

    pub fn eat(&mut self) {
        self.low = (self.low.max(0) + 1100).min(2000);
        self.high = (self.high.max(0) + 1499).min(2000);
        self.modulus = 1;
        self.residue = 0;
    }

    fn normalize(&mut self) {
        let m = self.modulus;
        if m <= 1 {
            return;
        }
        let mut lo = self.low;
        let mut hi = self.high;
        if lo >= 1 {
            lo += (self.residue - lo).rem_euclid(m);
        }
        if hi >= 1 {
            hi = (hi - (hi - self.residue).rem_euclid(m)).max(0);
        }
        if lo > hi {
            self.modulus = 1;
            self.residue = 0;
        } else {
            self.low = lo;
            self.high = hi;
        }
    }

    pub fn turn(&mut self, event: Option<HungerEvent>, (dmin, dmax): (i32, i32)) {
        let (lo, hi) = (self.low, self.high);
        if self.unseen && dmin == 0 && dmax == 0 && lo >= 1 {
            self.unseen = false;
            return;
        }
        let (mut m, mut r) = (self.modulus, self.residue);
        if dmin != dmax {
            (m, r) = (1, 0);
        } else if self.unseen {
            if lo == hi && dmin >= 2 {
                (m, r) = (dmin, lo.rem_euclid(dmin));
            } else if m >= 2 && dmin.rem_euclid(m) != 0 {
                (m, r) = (1, 0);
            }
        } else if m >= 2 {
            r = (r - dmin).rem_euclid(m);
        }

        let mut nlo = i32::MAX;
        let mut nhi = i32::MIN;
        if lo <= 0 {
            nlo = lo - 1;
            nhi = hi.min(0) - 1;
        }
        if hi >= 1 {
            nlo = nlo.min(lo.max(1) - dmax);
            nhi = nhi.max(hi - dmin);
        }
        if self.unseen {
            nlo = -851;
            nhi = nhi.max(hi);
        }
        self.unseen = false;
        let bound = match event {
            Some(HungerEvent::Hungry) => Some((Some(300 - dmax), 299)),
            Some(HungerEvent::Weak) => Some((Some(150 - dmax), 149)),
            Some(HungerEvent::Faint) => Some((None, -1)),
            None => None,
        };
        if let Some((blo, bhi)) = bound {
            if let Some(low) = blo {
                nlo = nlo.max(low);
            }
            nhi = nhi.min(bhi);
            if nlo > nhi {
                nlo = blo.unwrap_or(nhi - 1_000_000);
                nhi = bhi;
                (m, r) = (1, 0);
            }
        }
        self.low = nlo;
        self.high = nhi;
        self.modulus = m;
        self.residue = if m >= 2 { r } else { 0 };
        self.normalize();
    }
}
