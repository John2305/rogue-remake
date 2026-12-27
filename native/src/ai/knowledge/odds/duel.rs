//! Combat until a side is defeated, or until the player descends the stairs.
use super::*;

#[derive(Clone, Copy)]
pub struct DuelOptions<'a> {
    pub first: bool,
    pub pre: &'a [&'a Foe],
    pub haste: i32,
    pub confuse_q: Option<f64>,
    pub slow0: bool,
}
impl Default for DuelOptions<'_> {
    fn default() -> Self {
        Self {
            first: true,
            pre: &[],
            haste: 0,
            confuse_q: None,
            slow0: false,
        }
    }
}

#[derive(Clone, PartialEq, Eq, Hash)]
struct DuelKey {
    me: Fighter,
    foes: Vec<Foe>,
    first: bool,
    pre: Vec<Foe>,
    haste: i32,
    confuse: Option<u64>,
    slow: bool,
}
thread_local! {
    static DUELS: RefCell<Memo<DuelKey,Duel>> = RefCell::new(Memo::new(20000));
}
pub fn duel(me: &Fighter, foes: &[Foe], opts: DuelOptions) -> Duel {
    let key = DuelKey {
        me: me.clone(),
        foes: foes.to_vec(),
        first: opts.first,
        pre: opts.pre.iter().map(|f| (*f).clone()).collect(),
        haste: opts.haste,
        confuse: opts.confuse_q.map(f64::to_bits),
        slow: opts.slow0,
    };
    if let Some(v) = DUELS.with(|cache| cache.borrow_mut().get(&key)) {
        return v;
    }
    let result = compute(me, foes, opts, 0);
    DUELS.with(|cache| cache.borrow_mut().insert(key, result));
    result
}
fn free_win(hp: i32) -> Duel {
    Duel {
        p_win: 1.,
        hp_left: hp as f64,
        rounds: 0.,
    }
}
fn lost() -> Duel {
    Duel {
        p_win: 0.,
        hp_left: 0.,
        rounds: 0.,
    }
}
fn combined_attacks<'a>(me: &Fighter, foes: impl IntoIterator<Item = &'a Foe>) -> Vec<f64> {
    let mut damage = vec![1.];
    for f in foes {
        damage = conv(&damage, &foe_round(me, f));
    }
    damage
}
fn swing(current: &[f64], mine: &[(usize, f64)]) -> Vec<f64> {
    let mut next = vec![0.; current.len()];
    for (i, &x) in current.iter().enumerate() {
        if x == 0. {
            continue;
        }
        for &(d, p) in mine {
            let j = i + d;
            if j >= current.len() {
                break;
            }
            next[j] += x * p;
        }
    }
    next
}
fn reduce_army(me: &Fighter, foes: &[Foe], pre: &[&Foe]) -> Duel {
    let other: Vec<_> = foes.iter().filter(|f| f.kind != 'I').cloned().collect();
    let mut p = 1.;
    for f in foes {
        if f.kind == 'I' {
            p *= ice_duel(me, f, !pre.contains(&f));
        }
    }
    let rest = if other.is_empty() {
        free_win(me.hp)
    } else {
        let active: Vec<_> = pre.iter().copied().filter(|f| f.kind != 'I').collect();
        duel(
            me,
            &other,
            DuelOptions {
                pre: &active,
                ..Default::default()
            },
        )
    };
    let (_, mine) = my_round(me, &foes[0]);
    let ed = py_sum(mine.iter().enumerate().map(|(d, x)| d as f64 * x));
    let rounds = if ed > 0. {
        foes.iter()
            .filter(|f| f.kind == 'I')
            .map(|f| f.hp)
            .sum::<i32>() as f64
            / ed
    } else {
        0.
    };
    Duel {
        p_win: (p * rest.p_win).min(1.),
        hp_left: rest.hp_left,
        rounds: rounds + rest.rounds,
    }
}

fn compute(me: &Fighter, foes: &[Foe], opts: DuelOptions, exposed: usize) -> Duel {
    if foes.is_empty() {
        return free_win(me.hp);
    }
    if me.hp <= 0 {
        return lost();
    }
    let pre: Vec<_> = if !opts.first && opts.pre.is_empty() {
        foes.iter().collect()
    } else {
        opts.pre.to_vec()
    };
    if foes.iter().any(|f| f.kind == 'I') {
        return reduce_army(me, foes, &pre);
    }
    let hp = me.hp as usize;
    let mut hp_dist = vec![0.; hp + 1];
    hp_dist[hp] = 1.;
    if !pre.is_empty() {
        hp_dist = hit_me(&hp_dist, &nz(&combined_attacks(me, pre.iter().copied())));
    }
    let mut rounds_total = 0.;
    for (k, target) in foes.iter().enumerate() {
        let (ph, mine) = my_round(me, target);
        let att_nz = nz(&combined_attacks(me, &foes[k..]));
        let h = target.hp.max(1) as usize;
        let mut s_me = vec![0.; h];
        s_me[0] = 1.;
        let mut alive_prev = 1.;
        let mut cur = hp_dist;
        let mut new = vec![0.; hp + 1];
        let mut exp_rounds = 0.;
        let mut t = 0;
        let mine_nz = nz(&mine);
        let short = (exposed != 0).then(|| {
            let swing_prob = 9. / (9. + 4. * exposed as f64);
            let mut mix: Vec<_> = mine.iter().map(|p| p * swing_prob).collect();
            mix[0] += 1. - swing_prob;
            nz(&mix)
        });
        let cq = if k == 0 { opts.confuse_q } else { None };
        let slow = opts.slow0 && k == 0;
        let others = if slow || cq.is_some() {
            combined_attacks(me, &foes[k + 1..])
        } else {
            vec![]
        };
        let sl_nz = if slow { nz(&others) } else { vec![] };
        let a0 = if cq.is_some() {
            foe_round(me, target)
        } else {
            vec![]
        };
        let miss0 = mine.first().copied().unwrap_or(1.);
        while alive_prev > 1e-6 && t < 400 {
            let available = py_sum(cur.iter().copied());
            if available <= 1e-7 {
                break;
            }
            t += 1;
            // Do not assume we know the remaining confusion duration or
            // that today's geometry describes the entire fight.
            let strikes = short.as_ref().filter(|_| t <= 4).unwrap_or(&mine_nz);
            s_me = swing(&s_me, strikes);
            if t <= opts.haste {
                s_me = swing(&s_me, &mine_nz);
            }
            let alive = py_sum(s_me.iter().copied());
            let kill_now = alive_prev - alive;
            if kill_now > 0. {
                for a in 1..=hp {
                    if cur[a] != 0. {
                        new[a] += kill_now * cur[a];
                    }
                }
                exp_rounds += kill_now * t as f64 * available;
            }
            alive_prev = alive;
            if ph <= 0. {
                break;
            }
            if slow && t % 2 == 1 {
                cur = hit_me(&cur, &sl_nz);
            } else if let Some(q) = cq {
                let w0 = pow(miss0, (t + t.min(opts.haste)) as u32);
                let mut mix: Vec<_> = a0.iter().map(|x| x * (w0 + (1. - w0) * q)).collect();
                mix[0] += (1. - w0) * (1. - q);
                cur = hit_me(&cur, &nz(&conv(&mix, &others)));
            } else {
                cur = hit_me(&cur, &att_nz);
            }
        }
        hp_dist = new;
        rounds_total += exp_rounds;
    }
    let win = py_sum(hp_dist.iter().copied());
    if win <= 0. {
        return lost();
    }
    Duel {
        p_win: win.min(1.),
        hp_left: py_sum(hp_dist.iter().enumerate().map(|(a, x)| a as f64 * x)) / win,
        rounds: rounds_total / win,
    }
}
pub fn stair_duel(me: &Fighter, foes: &[Foe], bursts: &[i32]) -> f64 {
    if foes.is_empty() {
        return 1.;
    }
    if me.hp <= 0 {
        return 0.;
    }
    let hp = me.hp as usize;
    let mut hp_dist = vec![0.; hp + 1];
    hp_dist[hp] = 1.;
    for (k, target) in foes.iter().enumerate() {
        let b = bursts.get(k).copied().unwrap_or(0).clamp(0, me.hp) as usize;
        let (ph, mine) = my_round(me, target);
        let mine_nz = nz(&mine);
        let att_nz = nz(&combined_attacks(me, &foes[k..]));
        let h = target.hp.max(1) as usize;
        let mut s_me = vec![0.; h];
        s_me[0] = 1.;
        let mut alive_prev = 1.;
        let mut cur = hp_dist;
        let mut new = vec![0.; hp + 1];
        let mut t = 0;
        while alive_prev > 1e-6 && t < 400 && py_sum(cur.iter().copied()) > 1e-7 {
            t += 1;
            for p in cur.iter_mut().take(b + 1).skip(1) {
                *p = 0.;
            }
            s_me = swing(&s_me, &mine_nz);
            let alive = py_sum(s_me.iter().copied());
            let kill_now = alive_prev - alive;
            if kill_now > 0. {
                for a in 1..=hp {
                    if cur[a] != 0. {
                        new[a] += kill_now * cur[a];
                    }
                }
            }
            alive_prev = alive;
            if ph <= 0. {
                break;
            }
            cur = hit_me(&cur, &att_nz);
        }
        hp_dist = new;
    }
    py_sum(hp_dist).min(1.)
}
