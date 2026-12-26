//! Damage distributions, freezing chains, and conditional combat outcomes.
use super::*;
mod duel;
pub use duel::*;

pub fn my_round(me: &Fighter, foe: &Foe) -> (f64, Vec<f64>) {
    let ph = hit_chance(me.lvl, foe.arm, me.hplus + str_plus(me.strength));
    let mut dist = vec![1. - ph];
    if let Some((n, s)) = parse_dice(&me.dmg).first() {
        let bonus = me.dplus + add_dam(me.strength);
        for (v, p) in dice_dist(*n, *s).into_iter().enumerate() {
            if p != 0. {
                let d = (v as i32 + bonus).max(0) as usize;
                if dist.len() <= d {
                    dist.resize(d + 1, 0.);
                }
                dist[d] += ph * p;
            }
        }
    }
    (ph, dist)
}
pub fn mon_hit(me: &Fighter, foe: &Foe, plus4: bool) -> f64 {
    hit_chance(
        foe.lvl,
        me.arm,
        4 * i32::from(plus4) + str_plus(MONSTER_STR),
    )
}
pub fn foe_round(me: &Fighter, foe: &Foe) -> Vec<f64> {
    if foe.kind == 'F' {
        return vec![0., 0., 1.];
    }
    let pm = mon_hit(me, foe, me.plus4);
    if foe.kind == 'f' {
        let (_, mine) = my_round(me, foe);
        let ed = py_sum(mine.iter().enumerate().map(|(d, p)| d as f64 * p));
        let r = if ed > 0. {
            (foe.hp as f64 / ed).min(60.)
        } else {
            60.
        };
        let vf = parse_dice(&foe.dmg).first().map_or(0, |t| t.0) as f64;
        let avg = (vf + pm * (r + 1.) / 2. + pm).round_ties_even().max(1.) as usize;
        let mut out = vec![0.; avg + 1];
        out[avg] = 1.;
        return out;
    }
    let mut eq = SPECIAL_EQ
        .iter()
        .find(|(k, _)| *k == foe.kind)
        .map_or(0, |(_, d)| *d) as usize;
    if foe.kind == 'A' && !me.rustable {
        eq = 0;
    }
    let mut total = vec![1.];
    for (n, s) in parse_dice(&foe.dmg) {
        let mut seg = vec![1. - pm];
        for (v, p) in dice_dist(n, s).into_iter().enumerate() {
            if p != 0. {
                let d = v + eq;
                if seg.len() <= d {
                    seg.resize(d + 1, 0.);
                }
                seg[d] += pm * p;
            }
        }
        total = conv(&total, &seg);
        if matches!(foe.kind, 'R' | 'A') {
            eq = 0;
        }
    }
    if foe.kind == 'D' {
        let sv = save_magic(me.lvl, 0);
        let f = 1. / DRAGONSHOT as f64;
        for v in &mut total {
            *v *= 1. - f;
        }
        total[0] += f * sv;
        for (v, p) in dice_dist(6, 6).into_iter().enumerate() {
            if p != 0. {
                if total.len() <= v {
                    total.resize(v + 1, 0.);
                }
                total[v] += f * (1. - sv) * p;
            }
        }
    }
    total
}
fn nz(a: &[f64]) -> Vec<(usize, f64)> {
    a.iter()
        .copied()
        .enumerate()
        .filter(|(_, p)| *p != 0.)
        .collect()
}
pub fn hit_me(cur: &[f64], attack: &[(usize, f64)]) -> Vec<f64> {
    let mut out = vec![0.; cur.len()];
    for (a, &x) in cur.iter().enumerate().skip(1) {
        if x == 0. {
            continue;
        }
        for &(d, p) in attack {
            if d >= a {
                break;
            }
            out[a - d] += x * p;
        }
    }
    out
}

thread_local! {
    static RETURNS: RefCell<Memo<(u64,u64),Vec<f64>>> = RefCell::new(Memo::new(256));
    static ICE: RefCell<Memo<(Fighter,Foe,bool),f64>> = RefCell::new(Memo::new(20000));
}
pub fn ice_return(pf: f64, p1: f64) -> Vec<f64> {
    let key = (pf.to_bits(), p1.to_bits());
    if let Some(v) = RETURNS.with(|c| c.borrow_mut().get(&key)) {
        return v;
    }
    const N: usize = BORE_LEVEL as usize;
    let mut a = [[0.; N + 1]; N];
    for (m, row) in a.iter_mut().enumerate() {
        row[m] += 1.;
        if m == 0 {
            row[N] += 1. - p1;
            for r in [2, 3] {
                row[r - 1] -= p1 * 0.5;
            }
        } else {
            row[m - 1] -= 1. - pf;
            for r in [2, 3] {
                if m + r <= N {
                    row[m + r - 1] -= pf * 0.5;
                }
            }
        }
    }
    for c in 0..N {
        let mut pivot = c;
        for r in c + 1..N {
            if a[r][c].abs() > a[pivot][c].abs() {
                pivot = r;
            }
        }
        a.swap(c, pivot);
        let row = a[c];
        let pv = row[c];
        if pv.abs() < 1e-15 {
            continue;
        }
        for (r, rr) in a.iter_mut().enumerate() {
            if r != c && rr[c] != 0. {
                let f = rr[c] / pv;
                for k in c..=N {
                    rr[k] -= f * row[k];
                }
            }
        }
    }
    let mut out = vec![1.];
    for (n, row) in a.iter().enumerate() {
        let pv = row[n];
        out.push(if pv.abs() > 1e-15 {
            (row[N] / pv).clamp(0., 1.)
        } else {
            0.
        });
    }
    RETURNS.with(|c| c.borrow_mut().insert(key, out.clone()));
    out
}
pub fn ice_duel(me: &Fighter, foe: &Foe, first: bool) -> f64 {
    let key = (me.clone(), foe.clone(), first);
    if let Some(v) = ICE.with(|c| c.borrow_mut().get(&key)) {
        return v;
    }
    let (ph, mine) = my_round(me, foe);
    if ph <= 0. {
        return 0.;
    }
    let pt = mon_hit(me, foe, true);
    let pf = mon_hit(me, foe, false);
    let r = ice_return(pt, pf);
    let rbar = 0.5 * (r[2] + r[3]);
    let high = foe.hp.max(1) as usize;
    let mut kill = vec![0.; high + 1];
    for (h, p) in kill.iter_mut().enumerate().skip(1) {
        *p = py_sum(mine.iter().skip(h).copied());
    }
    let mut wf = vec![1.; high + 1];
    let cf = (1. - pf) + pf * rbar;
    for h in 1..=high {
        let mut acc = kill[h];
        for d in 1..h.min(mine.len()) {
            acc += mine[d] * cf * wf[h - d];
        }
        let den = 1. - mine[0] * cf;
        wf[h] = if den > 1e-15 { acc / den } else { 0. };
    }
    let (w0, p0) = if me.plus4 {
        let mut wt = vec![1.; high + 1];
        for h in 1..=high {
            let mut acc = kill[h] + mine[0] * pt * rbar * wf[h];
            for d in 1..h.min(mine.len()) {
                acc += mine[d] * ((1. - pt) * wt[h - d] + pt * rbar * wf[h - d]);
            }
            let den = 1. - mine[0] * (1. - pt);
            wt[h] = if den > 1e-15 { acc / den } else { 0. };
        }
        (wt[high], pt)
    } else {
        (wf[high], pf)
    };
    let result = (if first {
        w0
    } else {
        (1. - p0) * w0 + p0 * rbar * wf[high]
    })
    .min(1.);
    ICE.with(|c| c.borrow_mut().insert(key, result));
    result
}

pub fn exposure(hp: i32, actions: i32, q: f64) -> Vec<f64> {
    let mut dist = vec![0.; hp.max(0) as usize + 1];
    if hp <= 0 {
        return dist;
    }
    dist[hp as usize] = 1.;
    if actions <= 0 || q <= 0. {
        return dist;
    }
    let mut att = vec![(0, 1. - q)];
    att.extend(nz(&dice_dist(6, 6)).into_iter().map(|(d, p)| (d, q * p)));
    for _ in 0..actions {
        dist = hit_me(&dist, &att);
    }
    dist
}
pub fn duel_mixed(me: &Fighter, hp_dist: &[f64], foes: &[Foe], first: bool, buckets: i32) -> f64 {
    let total = py_sum(hp_dist.iter().copied());
    if total <= 0. {
        return 0.;
    }
    let step = total / buckets as f64;
    let mut out = 0.;
    let (mut acc, mut mass, mut wsum) = (0., 0., 0.);
    let evaluate = |p: f64, w: f64| {
        let hp = (w / p).round_ties_even().max(1.) as i32;
        p * duel(
            &Fighter { hp, ..me.clone() },
            foes,
            DuelOptions {
                first,
                ..Default::default()
            },
        )
        .p_win
    };
    for (h, &x) in hp_dist.iter().enumerate() {
        if x <= 0. || h == 0 {
            continue;
        }
        mass += x;
        wsum += x * h as f64;
        acc += x;
        if acc >= step - 1e-12 {
            out += evaluate(mass, wsum);
            mass = 0.;
            wsum = 0.;
            acc = 0.;
        }
    }
    if mass > 0. {
        out += evaluate(mass, wsum);
    }
    out.min(1.)
}
pub fn expected_hits_to_kill(me: &Fighter, foe: &Foe) -> f64 {
    let (_, mine) = my_round(me, foe);
    let ed = py_sum(mine.iter().enumerate().map(|(d, p)| d as f64 * p));
    if ed > 0. { foe.hp as f64 / ed } else { 1e9 }
}
/// Damage is enumerated in increasing order, then remaining HP in Python
/// insertion order. Equal floating point likelihoods still take this order.
fn shot_damage(hp: i32, mine: &[f64], shots: i32) -> (f64, Vec<(i32, f64)>) {
    let mut dist = vec![(hp.max(1), 1.)];
    let mut dead = 0.;
    for _ in 0..shots {
        let mut by_hp = vec![None; hp.max(1) as usize + 1];
        let mut next: Vec<(i32, f64)> = Vec::new();
        for (h, x) in dist {
            for (d, &p) in mine.iter().enumerate() {
                if p == 0. {
                    continue;
                }
                let alive = h - d as i32;
                if alive <= 0 {
                    dead += x * p;
                    continue;
                }
                let entry = &mut by_hp[alive as usize];
                let i: usize = *entry.get_or_insert_with(|| {
                    next.push((alive, 0.));
                    next.len() - 1
                });
                next[i].1 += x * p;
            }
        }
        dist = next;
    }
    (dead, dist)
}
pub fn kill_within(shooter: &Fighter, foe: &Foe, shots: i32) -> f64 {
    let (_, mine) = my_round(shooter, foe);
    shot_damage(foe.hp, &mine, shots).0.min(1.)
}
fn after_damage(
    then: &Fighter,
    foes: &[Foe],
    pre: &[&Foe],
    dead: f64,
    mut live: Vec<(i32, f64)>,
) -> f64 {
    let mut out = 0.;
    if dead != 0. {
        let still: Vec<_> = pre
            .iter()
            .copied()
            .filter(|f| !std::ptr::eq(*f, &foes[0]))
            .collect();
        out += dead
            * duel(
                then,
                &foes[1..],
                DuelOptions {
                    first: true,
                    pre: &still,
                    ..Default::default()
                },
            )
            .p_win;
    }
    live.sort_by_key(|(h, _)| *h);
    let mut targets = foes.to_vec();
    for (h, x) in live {
        targets[0].hp = h;
        let damaged: Vec<_> = pre
            .iter()
            .map(|f| {
                if std::ptr::eq(*f, &foes[0]) {
                    &targets[0]
                } else {
                    *f
                }
            })
            .collect();
        out += x * duel(
            then,
            &targets,
            DuelOptions {
                first: true,
                pre: &damaged,
                ..Default::default()
            },
        )
        .p_win;
    }
    out.min(1.)
}
pub fn duel_after_shots(
    shooter: &Fighter,
    foes: &[Foe],
    shots: i32,
    then: &Fighter,
    pre: &[&Foe],
) -> f64 {
    let Some(target) = foes.first() else {
        return 1.;
    };
    let (dead, live) = if shots > 0 {
        shot_damage(target.hp, &my_round(shooter, target).1, shots)
    } else {
        (0., vec![(target.hp.max(1), 1.)])
    };
    after_damage(then, foes, pre, dead, live)
}
pub fn duel_after_dist(then: &Fighter, foes: &[Foe], dmg: &[f64], pre: &[&Foe]) -> f64 {
    let Some(target) = foes.first() else {
        return 1.;
    };
    let mut dead = 0.;
    let mut live = Vec::new();
    for (d, p) in nz(dmg) {
        let h = target.hp.max(1) - d as i32;
        if h <= 0 {
            dead += p;
        } else {
            live.push((h, 0. + p));
        }
    }
    after_damage(then, foes, pre, dead, live)
}
