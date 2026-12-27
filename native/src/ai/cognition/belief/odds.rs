//! Ordered item appearance priors and the twenty rounds of row/column normalization.
use crate::ai::knowledge::{kind_prob, pow, py_sum};
use std::collections::{BTreeMap, BTreeSet};

pub type Counts = BTreeMap<String, i32>;
pub type Known = BTreeMap<String, i32>;
pub type Narrow = BTreeMap<String, BTreeSet<i32>>;
pub type Table = BTreeMap<String, Vec<(i32, f64)>>;

pub fn odds(
    class: char,
    counts: &Counts,
    known: &Known,
    narrow: &Narrow,
    match_kinds: bool,
) -> (Table, bool) {
    let prior = kind_prob(class).expect("appearance class");
    let taken: BTreeSet<_> = known.values().copied().collect();
    let mut rows = Table::new();
    for (app, &count) in counts {
        if known.contains_key(app) {
            continue;
        }
        let nonzero: Vec<i32> = prior
            .iter()
            .enumerate()
            .filter_map(|(k, &p)| (p > 0).then_some(k as i32))
            .collect();
        let available: Vec<_> = nonzero
            .iter()
            .copied()
            .filter(|k| !taken.contains(k))
            .collect();
        let mut support = available
            .iter()
            .copied()
            .filter(|k| narrow.get(app).is_none_or(|s| s.contains(k)))
            .collect::<Vec<_>>();
        if support.is_empty() {
            support = if available.is_empty() {
                nonzero
            } else {
                available
            };
        }
        rows.insert(
            app.clone(),
            support
                .into_iter()
                .map(|k| (k, pow(prior[k as usize] as f64, count.max(1) as u32)))
                .collect(),
        );
    }
    let pruned = match_kinds && prune(&mut rows, prior.len());
    for _ in 0..20 {
        normalize(&mut rows);
        let mut columns = vec![0.0f64; prior.len()];
        for row in rows.values() {
            for &(k, v) in row {
                columns[k as usize] += v;
            }
        }
        for row in rows.values_mut() {
            for (k, v) in row {
                *v /= columns[*k as usize].max(1.0);
            }
        }
    }
    normalize(&mut rows);
    (rows, pruned)
}

fn normalize(rows: &mut Table) {
    for row in rows.values_mut() {
        let sum = py_sum(row.iter().map(|(_, p)| *p));
        if sum > 0.0 {
            for (_, p) in row {
                *p /= sum;
            }
        }
    }
}

// Match each observed appearance to a distinct kind. An edge is viable iff
// it can lead to an unused kind or back to the one assigned to its row.
fn prune(rows: &mut Table, kinds: usize) -> bool {
    fn assign(
        row: usize,
        support: &[Vec<usize>],
        owner: &mut [Option<usize>],
        visited: &mut [bool],
    ) -> bool {
        for &k in &support[row] {
            if std::mem::replace(&mut visited[k], true) {
                continue;
            }
            if owner[k].is_none_or(|other| assign(other, support, owner, visited)) {
                owner[k] = Some(row);
                return true;
            }
        }
        false
    }
    let support: Vec<Vec<usize>> = rows
        .values()
        .map(|r| r.iter().map(|(k, _)| *k as usize).collect())
        .collect();
    let mut order: Vec<_> = (0..support.len()).collect();
    order.sort_by_key(|&r| support[r].len());
    let mut owner = vec![None; kinds];
    for row in order {
        if !assign(row, &support, &mut owner, &mut vec![false; kinds]) {
            return false;
        }
    }
    let mut reach = Vec::with_capacity(kinds);
    for origin in 0..kinds {
        let mut seen = vec![false; kinds];
        seen[origin] = true;
        let mut stack = vec![origin];
        while let Some(k) = stack.pop() {
            if let Some(r) = owner[k] {
                for &next in &support[r] {
                    if !std::mem::replace(&mut seen[next], true) {
                        stack.push(next);
                    }
                }
            }
        }
        reach.push(seen);
    }
    let mut changed = false;
    for (row, weights) in rows.values_mut().enumerate() {
        let old = weights.len();
        weights.retain(|(k, _)| {
            reach[*k as usize]
                .iter()
                .enumerate()
                .any(|(j, &on)| on && owner[j].is_none_or(|r| r == row))
        });
        changed |= weights.len() != old;
    }
    changed
}
