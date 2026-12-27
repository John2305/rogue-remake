//! What an experienced player knows about the game: monsters, items, and the odds of a fight.
use std::cell::RefCell;
use std::collections::{HashMap, VecDeque};
use std::hash::Hash;

mod odds;
mod tables;
pub use odds::*;
pub use tables::*;

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct MonInfo {
    pub name: &'static str,
    pub lvl: i32,
    pub arm: i32,
    pub dmg: &'static str,
    pub flags: i32,
    pub exp: i32,
}
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct WeapInfo {
    pub name: &'static str,
    pub dam: &'static str,
    pub hrl: &'static str,
}
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct MonsterStats {
    pub name: &'static str,
    pub lvl: i32,
    pub arm: i32,
    pub dmg: &'static str,
    pub flags: i32,
    pub haste: bool,
}

#[derive(Debug, Clone, PartialEq, Eq, Hash)]
pub struct Fighter {
    pub hp: i32,
    pub lvl: i32,
    pub strength: i32,
    pub dmg: String,
    pub hplus: i32,
    pub dplus: i32,
    pub arm: i32,
    pub plus4: bool,
    pub rustable: bool,
}
#[derive(Debug, Clone, PartialEq, Eq, Hash)]
pub struct Foe {
    pub kind: char,
    pub hp: i32,
    pub lvl: i32,
    pub arm: i32,
    pub dmg: String,
}
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Duel {
    pub p_win: f64,
    pub hp_left: f64,
    pub rounds: f64,
}

pub fn monster(letter: char) -> Option<&'static MonInfo> {
    letter
        .is_ascii_uppercase()
        .then(|| &MONSTERS[letter as usize - 'A' as usize])
}
pub fn monster_name(letter: &str) -> &str {
    if letter.len() == 1 {
        monster(letter.as_bytes()[0] as char).map_or(letter, |m| m.name)
    } else {
        letter
    }
}
pub fn monster_stats(letter: char, depth: i32) -> Option<MonsterStats> {
    let m = monster(letter)?;
    let add = (depth - AMULETLEVEL).max(0);
    Some(MonsterStats {
        name: m.name,
        lvl: m.lvl + add,
        arm: m.arm - add,
        dmg: m.dmg,
        flags: m.flags,
        haste: depth > 29,
    })
}
pub fn kind_names(kind: char) -> Option<&'static [&'static str]> {
    match kind {
        '!' => Some(&POTIONS),
        '?' => Some(&SCROLLS),
        '=' => Some(&RINGS),
        '/' => Some(&STICKS),
        _ => None,
    }
}
pub fn kind_prob(kind: char) -> Option<&'static [i32]> {
    match kind {
        '!' => Some(&POT_PROB),
        '?' => Some(&SCR_PROB),
        '=' => Some(&RING_PROB),
        '/' => Some(&WS_PROB),
        _ => None,
    }
}
pub fn str_plus(s: i32) -> i32 {
    STR_PLUS[s.clamp(0, 31) as usize]
}
pub fn add_dam(s: i32) -> i32 {
    ADD_DAM[s.clamp(0, 31) as usize]
}
pub fn str_value(s: i32) -> (i32, i32) {
    (str_plus(s), add_dam(s))
}
pub fn regen_turns(lvl: i32) -> f64 {
    if lvl < 8 {
        (21 - 2 * lvl) as f64
    } else {
        3.0 / ((lvl - 6) as f64 / 2.0)
    }
}
pub fn hit_chance(lvl: i32, arm: i32, plus: i32) -> f64 {
    (lvl + arm + plus).clamp(0, 20) as f64 / 20.0
}

pub fn atoi(t: &str) -> i32 {
    // The source takes ord(ch) - 48 for every Unicode digit, including superscripts.
    const NON_ASCII_DIGITS: &[(u32, u32)] = &[
        (0xb2, 0xb3),
        (0xb9, 0xb9),
        (0x660, 0x669),
        (0x6f0, 0x6f9),
        (0x7c0, 0x7c9),
        (0x966, 0x96f),
        (0x9e6, 0x9ef),
        (0xa66, 0xa6f),
        (0xae6, 0xaef),
        (0xb66, 0xb6f),
        (0xbe6, 0xbef),
        (0xc66, 0xc6f),
        (0xce6, 0xcef),
        (0xd66, 0xd6f),
        (0xde6, 0xdef),
        (0xe50, 0xe59),
        (0xed0, 0xed9),
        (0xf20, 0xf29),
        (0x1040, 0x1049),
        (0x1090, 0x1099),
        (0x1369, 0x1371),
        (0x17e0, 0x17e9),
        (0x1810, 0x1819),
        (0x1946, 0x194f),
        (0x19d0, 0x19da),
        (0x1a80, 0x1a89),
        (0x1a90, 0x1a99),
        (0x1b50, 0x1b59),
        (0x1bb0, 0x1bb9),
        (0x1c40, 0x1c49),
        (0x1c50, 0x1c59),
        (0x2070, 0x2070),
        (0x2074, 0x2079),
        (0x2080, 0x2089),
        (0x2460, 0x2468),
        (0x2474, 0x247c),
        (0x2488, 0x2490),
        (0x24ea, 0x24ea),
        (0x24f5, 0x24fd),
        (0x24ff, 0x24ff),
        (0x2776, 0x277e),
        (0x2780, 0x2788),
        (0x278a, 0x2792),
        (0xa620, 0xa629),
        (0xa8d0, 0xa8d9),
        (0xa900, 0xa909),
        (0xa9d0, 0xa9d9),
        (0xa9f0, 0xa9f9),
        (0xaa50, 0xaa59),
        (0xabf0, 0xabf9),
        (0xff10, 0xff19),
        (0x104a0, 0x104a9),
        (0x10a40, 0x10a43),
        (0x10d30, 0x10d39),
        (0x10d40, 0x10d49),
        (0x10e60, 0x10e68),
        (0x11052, 0x1105a),
        (0x11066, 0x1106f),
        (0x110f0, 0x110f9),
        (0x11136, 0x1113f),
        (0x111d0, 0x111d9),
        (0x112f0, 0x112f9),
        (0x11450, 0x11459),
        (0x114d0, 0x114d9),
        (0x11650, 0x11659),
        (0x116c0, 0x116c9),
        (0x116d0, 0x116e3),
        (0x11730, 0x11739),
        (0x118e0, 0x118e9),
        (0x11950, 0x11959),
        (0x11bf0, 0x11bf9),
        (0x11c50, 0x11c59),
        (0x11d50, 0x11d59),
        (0x11da0, 0x11da9),
        (0x11f50, 0x11f59),
        (0x16130, 0x16139),
        (0x16a60, 0x16a69),
        (0x16ac0, 0x16ac9),
        (0x16b50, 0x16b59),
        (0x16d70, 0x16d79),
        (0x1ccf0, 0x1ccf9),
        (0x1d7ce, 0x1d7ff),
        (0x1e140, 0x1e149),
        (0x1e2f0, 0x1e2f9),
        (0x1e4f0, 0x1e4f9),
        (0x1e5f1, 0x1e5fa),
        (0x1e950, 0x1e959),
        (0x1f100, 0x1f10a),
        (0x1fbf0, 0x1fbf9),
    ];
    let t = t.trim_matches(|c: char| c.is_whitespace() || ('\u{1c}'..='\u{1f}').contains(&c));
    let neg = t.starts_with('-');
    let mut value = 0;
    for ch in t.trim_start_matches(['+', '-']).chars() {
        if !ch.is_ascii_digit()
            && !NON_ASCII_DIGITS
                .iter()
                .any(|&(lo, hi)| (lo..=hi).contains(&(ch as u32)))
        {
            break;
        }
        value = value * 10 + ch as i32 - 48;
    }
    if neg { -value } else { value }
}
pub fn parse_dice(s: &str) -> Vec<(i32, i32)> {
    s.split('/')
        .filter_map(|part| part.split_once('x').map(|(a, b)| (atoi(a), atoi(b))))
        .collect()
}
pub fn conv(a: &[f64], b: &[f64]) -> Vec<f64> {
    let mut out = vec![0.; (a.len() + b.len()).saturating_sub(1)];
    for (i, &x) in a.iter().enumerate() {
        if x != 0. {
            for (j, &y) in b.iter().enumerate() {
                if y != 0. {
                    out[i + j] += x * y;
                }
            }
        }
    }
    out
}

/// CPython's built-in float sum uses Neumaier compensation since 3.12.
pub(crate) fn py_sum(values: impl IntoIterator<Item = f64>) -> f64 {
    let (mut hi, mut lo) = (0.0f64, 0.0f64);
    for x in values {
        let t = hi + x;
        lo += if hi.abs() >= x.abs() {
            (hi - t) + x
        } else {
            (x - t) + hi
        };
        hi = t;
    }
    if lo != 0. && lo.is_finite() {
        hi + lo
    } else {
        hi
    }
}
/// `x` to the power `n`. `f64::powf` is left to the C library, which does not promise the last digit:
/// it can differ from one system to the next. A game must not depend on the system it is played on,
/// so the odds use this instead: repeated squaring with twice the precision, rounded once at the end.
pub(crate) fn pow(x: f64, mut n: u32) -> f64 {
    let (mut result, mut square) = ((1., 0.), (x, 0.));
    while n > 0 {
        if n & 1 == 1 {
            result = mul_twofold(result, square);
        }
        n >>= 1;
        if n > 0 {
            square = mul_twofold(square, square);
        }
    }
    result.0 + result.1
}
/// The product of two numbers that are each the sum of a large and a small part (Dekker).
fn mul_twofold((a, b): (f64, f64), (c, d): (f64, f64)) -> (f64, f64) {
    let split = |v: f64| {
        let t = 134_217_729. * v;
        let high = t - (t - v);
        (high, v - high)
    };
    let product = a * c;
    let ((ah, al), (ch, cl)) = (split(a), split(c));
    let rest = ((ah * ch - product) + ah * cl + al * ch) + al * cl + (a * d + b * c);
    let sum = product + rest;
    (sum, rest - (sum - product))
}
pub fn mean_dice(s: &str) -> f64 {
    py_sum(
        parse_dice(s)
            .into_iter()
            .filter(|&(n, m)| n > 0 && m > 0)
            .map(|(n, m)| (n * (m + 1)) as f64 / 2.),
    )
}
pub fn dice_max(s: &str) -> i32 {
    parse_dice(s).into_iter().map(|(n, m)| n * m).sum()
}

struct Memo<K, V> {
    entries: HashMap<K, (V, u64)>,
    touched: VecDeque<(K, u64)>,
    seq: u64,
    capacity: usize,
}
impl<K: Hash + Eq + Clone, V: Clone> Memo<K, V> {
    fn new(capacity: usize) -> Self {
        Self {
            entries: HashMap::new(),
            touched: VecDeque::new(),
            seq: 0,
            capacity,
        }
    }
    fn stamp(&mut self, k: &K) -> u64 {
        if self.touched.len() > 2 * self.capacity {
            self.touched
                .retain(|(key, when)| self.entries.get(key).is_some_and(|entry| entry.1 == *when));
        }
        self.seq += 1;
        self.touched.push_back((k.clone(), self.seq));
        self.seq
    }
    fn get(&mut self, k: &K) -> Option<V> {
        if !self.entries.contains_key(k) {
            return None;
        }
        let time = self.stamp(k);
        let (v, used) = self.entries.get_mut(k).unwrap();
        *used = time;
        Some(v.clone())
    }
    fn insert(&mut self, k: K, v: V) {
        let time = self.stamp(&k);
        self.entries.insert(k, (v, time));
        while self.entries.len() > self.capacity {
            let (old, when) = self.touched.pop_front().unwrap();
            if self.entries.get(&old).is_some_and(|entry| entry.1 == when) {
                self.entries.remove(&old);
            }
        }
    }
}
thread_local! {
    static DICE: RefCell<HashMap<(i32,i32),Vec<f64>>> = RefCell::new(HashMap::new());
    static GEAR: RefCell<Memo<(Fighter,i32),f64>> = RefCell::new(Memo::new(4096));
}
pub fn dice_dist(n: i32, s: i32) -> Vec<f64> {
    if n <= 0 || s <= 0 {
        return vec![1.];
    }
    if let Some(p) = DICE.with(|cache| cache.borrow().get(&(n, s)).cloned()) {
        return p;
    }
    let mut dist = vec![1.];
    let mut one = vec![1. / s as f64; s as usize + 1];
    one[0] = 0.;
    for _ in 0..n {
        dist = conv(&dist, &one);
    }
    DICE.with(|cache| cache.borrow_mut().insert((n, s), dist.clone()));
    dist
}
pub fn save_magic(lvl: i32, prot: i32) -> f64 {
    (21 - (14 + VS_MAGIC - prot - lvl.div_euclid(2))).clamp(0, 20) as f64 / 20.
}
pub fn save_magic_mon(lvl: i32) -> f64 {
    save_magic(lvl, 0)
}
pub fn flame_hit(lvl: i32) -> f64 {
    (1. - save_magic(lvl, 0)) / DRAGONSHOT as f64
}
pub fn flame_reach((ay, ax): (i32, i32), (by, bx): (i32, i32)) -> bool {
    let (dy, dx) = (by - ay, bx - ax);
    (dy != 0 || dx != 0)
        && (dy == 0 || dx == 0 || dy.abs() == dx.abs())
        && dy * dy + dx * dx <= BOLT_LENGTH * BOLT_LENGTH
}
pub fn level_population(depth: i32) -> Vec<(char, f64)> {
    let mut weights: Vec<(char, f64)> = Vec::new();
    let mut add = |i: usize, value: f64| {
        let c = LVL_MONS.as_bytes()[i] as char;
        if let Some((_, w)) = weights.iter_mut().find(|(k, _)| *k == c) {
            *w += value;
        } else {
            weights.push((c, value));
        }
    };
    for r in 0..10 {
        let d = depth + r - 6;
        if d < 0 {
            for i in 0..5 {
                add(i, 0.1 / 5.);
            }
        } else if d > 25 {
            for i in 21..26 {
                add(i, 0.1 / 5.);
            }
        } else {
            add(d as usize, 0.1);
        }
    }
    weights
}
pub fn typical_foes(depth: i32) -> Vec<(char, f64)> {
    let mut w = level_population(depth);
    w.retain(|(c, _)| !"FLNA".contains(*c));
    let total = py_sum(w.iter().map(|p| p.1));
    for (_, p) in &mut w {
        *p /= total;
    }
    w.sort_by_key(|p| p.0);
    w
}
pub fn typical_foe(letter: char, depth: i32) -> Foe {
    let st = monster_stats(letter, depth).expect("known monster species");
    Foe {
        kind: letter,
        hp: ((4.5 * st.lvl as f64).round_ties_even() as i32).max(1),
        lvl: st.lvl,
        arm: st.arm,
        dmg: st.dmg.to_owned(),
    }
}
pub fn gear_score(me: &Fighter, depth: i32) -> f64 {
    // Routine upkeep considers the same few pieces on consecutive
    // commands. Compare the complete fighter by reference before copying
    // its damage string into the longer-lived memo's access queue.
    thread_local! {
        static RECENT: RefCell<Vec<(i32, Fighter, f64)>> = const { RefCell::new(Vec::new()) };
    }
    if let Some(value) = RECENT.with(|r| {
        r.borrow()
            .iter()
            .rev()
            .find(|(d, f, _)| *d == depth && f == me)
            .map(|v| v.2)
    }) {
        return value;
    }
    let value = memoized_gear_score(me, depth);
    RECENT.with(|r| {
        let mut recent = r.borrow_mut();
        if recent.len() == 8 {
            recent.remove(0);
        }
        recent.push((depth, me.clone(), value));
    });
    value
}

fn memoized_gear_score(me: &Fighter, depth: i32) -> f64 {
    let key = (me.clone(), depth);
    if let Some(v) = GEAR.with(|cache| cache.borrow_mut().get(&key)) {
        return v;
    }
    let mut out = 0.;
    for tier in [depth, depth + 1] {
        let d = tier.max(1);
        for (c, wt) in typical_foes(d) {
            out += 0.5 * wt * duel(me, &[typical_foe(c, d)], DuelOptions::default()).p_win;
        }
    }
    GEAR.with(|cache| cache.borrow_mut().insert(key, out));
    out
}

pub fn burst(
    kind: char,
    dmg: &str,
    reach: &str,
    in_fire: bool,
    hasted: bool,
    cancelled: bool,
    vf_hit: i32,
) -> i32 {
    let melee = if kind == 'F' {
        (dice_max(dmg) + 1).max(vf_hit)
    } else {
        dice_max(dmg)
            + if cancelled {
                0
            } else {
                DRAIN_MAX
                    .iter()
                    .find(|(k, _)| *k == kind)
                    .map_or(0, |(_, d)| *d)
            }
    };
    let fire = if RANGED.contains(kind) && in_fire && !cancelled {
        FLAME_MAX
    } else {
        0
    };
    let acts = if hasted { 2 } else { 1 };
    match reach {
        "adj" => acts * melee.max(fire),
        "two" if hasted => (2 * fire).max(melee),
        "two" => fire,
        _ => acts * fire,
    }
}

/// The name of an item kind, "?" when the kind is not known.
pub fn kind_name(cls: char, which: Option<i32>) -> &'static str {
    let Some(n) = which else { return "?" };
    fn index<T>(a: &[T], n: i32) -> Option<&T> {
        let i = if n < 0 { n + a.len() as i32 } else { n };
        usize::try_from(i).ok().and_then(|i| a.get(i))
    }
    match cls {
        '!' => index(&POTIONS, n).copied(),
        '?' => index(&SCROLLS, n).copied(),
        ')' => index(&WEAPONS, n).map(|w| w.name),
        ']' => index(&ARMORS, n).copied(),
        '=' => index(&RINGS, n).copied(),
        '/' => index(&STICKS, n).copied(),
        _ => None,
    }
    .unwrap_or("?")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn powers_are_exact_to_the_last_digit() {
        for (x, n, result) in [
            (27., 11, 5559060566555523.),
            (0.35, 7, 0.0006433929687499997),
            (0.95, 404, 1.0007752046919397e-9),
            (0.6499999999999999, 33, 6.701017763813612e-7),
            (0.9583333333333333, 284, 5.632650219099351e-6), // powf on Windows: ...504e-6
            (0., 3, 0.),
            (1., 800, 1.),
        ] {
            assert_eq!(pow(x, n), result, "{x} ^ {n}");
        }
    }
}
