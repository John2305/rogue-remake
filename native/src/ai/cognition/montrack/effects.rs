//! Public message and wand effects on existing tracks.
use super::*;

impl MonTrack {
    pub(super) fn hold(&mut self, w: &World, v: &PublicView, r: &Record) {
        let minimum = if let Some(Arg::Number(n)) = arg(r, "minimum") {
            *n as usize
        } else {
            0
        };
        let me = w.me.pos;
        let near: Vec<_> = self
            .tracks
            .values()
            .filter(|t| t.on_screen && t.lost_at.is_none() && chebyshev(t.pos, me) <= 2)
            .collect();
        let occupied: BTreeSet<_> = near
            .iter()
            .map(|t| t.pos)
            .chain(std::iter::once(me))
            .collect();
        let candidates: Vec<_> = near
            .iter()
            .filter(|t| t.held != Some(true))
            .map(|t| t.id)
            .collect();
        let forced = minimum != 0
            && candidates.len() == minimum
            && w.me.halluc != Some(true)
            && ((me.0 - 2).max(1)..=(me.0 + 2).min(22)).all(|y| {
                ((me.1 - 2).max(0)..=(me.1 + 2).min(79)).all(|x| {
                    seen(&v.visible, (y, x))
                        && (occupied.contains(&(y, x))
                            || "|-".contains(v.screen[y as usize][x as usize]))
                })
            });
        for id in candidates {
            let t = self.tracks.get_mut(&id).unwrap();
            if t.awake == Some(true) || forced {
                t.held = Some(true);
                t.awake = Some(false);
            }
        }
    }
    pub(super) fn wand(
        &mut self,
        w: &mut World,
        ids: &[&str],
        prev: Pos,
        d: Pos,
        letter: char,
        targets: Option<(Vec<Track>, Option<i32>)>,
        matched: &BTreeMap<i32, usize>,
        nt: &BTreeMap<i32, usize>,
        no: &[usize],
    ) {
        let wand = self.pack_prev.iter().find(|p| p.letter == letter);
        let mut kind = wand.and_then(|p| p.which);
        let ray = kind == Some(k::WS_POLYMORPH)
            && if w.amulet || w.depth >= k::AMULETLEVEL {
                true
            } else {
                w.depth >= 13
            };
        // Empty and rejected zaps haven't removed any creature. Retain the
        // observation, including any independently visible movement.
        if ray && (ids.contains(&"zap.nothing") || ids.contains(&"zap.bad")) {
            return;
        }
        let mut target = self.line_target(prev, d, 20);
        let changes = matches!(
            kind,
            Some(k::WS_SLOW_M | k::WS_HASTE_M | k::WS_CANCEL | k::WS_POLYMORPH)
        );
        let has_targets = targets.is_some();
        if let Some((possible, certain)) = targets
            && wand.is_some()
            && (kind.is_none() || changes)
            && !ids.iter().any(|&s| {
                s.starts_with("zap.light.")
                    || s.starts_with("zap.drain.")
                    || s.starts_with("zap.missile.")
                    || matches!(s, "zap.nothing" | "zap.bad")
            })
        {
            target =
                certain.filter(|id| matched.get(id).is_some_and(|&i| nt[id] == 1 && no[i] == 1));
            if kind.is_none() || target.is_none() {
                for mut original in possible {
                    let t = self.tracks.get_mut(&original.id).unwrap_or(&mut original);
                    uncertain_effect(t, kind);
                }
            }
            if target.is_none() {
                kind = None;
            }
        }
        if kind == Some(k::WS_POLYMORPH) {
            if let Some(id) = target {
                self.tracks.remove(&id);
            }
            // A later arrival elsewhere on the screen cannot be identified
            // as the subject of this ray. There is no evidence it is asleep.
            if ray {
            } else {
                self.pending_poly = Some((d, w.turn));
            }
            return;
        }
        let Some(t) = target.and_then(|id| self.tracks.get_mut(&id)) else {
            return;
        };
        match kind {
            Some(k::WS_SLOW_M) => {
                if has_targets && t.hasted.is_none() {
                    t.slowed = None;
                    t.hasted = Some(false);
                } else if t.hasted == Some(true) {
                    t.hasted = Some(false);
                } else {
                    t.slowed = Some(true);
                }
            }
            Some(k::WS_HASTE_M) => {
                if has_targets && t.slowed.is_none() {
                    t.hasted = None;
                    t.slowed = Some(false);
                } else if t.slowed == Some(true) {
                    t.slowed = Some(false);
                } else {
                    t.hasted = Some(true);
                }
            }
            Some(k::WS_CANCEL) => t.cancelled = Some(true),
            _ => {}
        }
    }
    pub(super) fn publish(&mut self, w: &mut World, view: &PublicView, recs: &[Record]) {
        let dep = w.depth;
        let turn = w.turn;
        let ghost = w.me.halluc == Some(true);
        let sp = ghost.then(|| typical(dep));
        let room = |p| room_of(&w.rooms, &w.rooms_slot, p);
        let mut in_room = BTreeMap::new();
        let mut items_room = BTreeMap::new();
        for t in self
            .tracks
            .values()
            .filter(|t| t.lost_at.is_none_or(|last| turn - last <= LOST_KEEP))
        {
            if let Some(r) = room(t.pos) {
                *in_room.entry(r).or_insert(0) += 1;
            }
        }
        for &i in w.map.items.keys() {
            if let Some(r) = room(pos(i)) {
                *items_room.entry(r).or_insert(0) += 1;
            }
        }
        w.monsters.clear();
        for t in self
            .tracks
            .values_mut()
            .filter(|t| t.lost_at.is_none_or(|last| turn - last <= LOST_KEEP))
        {
            let c = sp.unwrap_or(t.letter);
            let s = stats(c, dep);
            let (lo, q70, hi) = *t.hp_q.get_or_insert_with(|| quantiles(&t.hp));
            let r = room(t.pos);
            let mean = r
                .as_ref()
                .is_some_and(|r| {
                    in_room.get(r).copied().unwrap_or(0) >= 3
                        || items_room.get(r).copied().unwrap_or(0) >= 4
                })
                .then_some(true);
            let targets = (t.letter == 'O'
                && t.awake == Some(false)
                && w.map.items.contains_key(&idx(t.pos))
                || t.away >= 2)
                .then_some(false);
            let mut awake = t.awake;
            if t.lost_at.is_some() {
                awake = Some(true);
            }
            w.monsters.push(Mon {
                ident: t.id,
                letter: t.letter,
                kind: Some(c),
                pos: t.pos,
                visible: t.on_screen && t.lost_at.is_none(),
                awake,
                held: t.held,
                slowed: t.slowed,
                hasted: t.hasted,
                confused: Some(t.conf_until.is_some_and(|u| turn <= u)),
                cancelled: t.cancelled,
                invisible: Some(false),
                hp: Est {
                    lo: lo as f64,
                    hi: hi as f64,
                    mean: q70 as f64,
                },
                max_hp: None,
                lvl: s.lvl,
                ac: s.arm,
                dmg: s.dmg.to_owned(),
                targets_me: targets,
                disguised: false,
                mean,
                gazed: if t.letter == 'M' { t.gazed } else { None },
                room: r,
                acts_next: None,
            });
        }
        w.amulet_carrier = None;
        w.extra.set("mimic_blind", true);
        w.extra.set("mons_blind", true);
        if recs
            .iter()
            .any(|r| r.id == "hit" && no_arg(r, "er") && sub(r, "ee").is_some_and(is_unseen))
        {
            w.extra.set("hit_unseen", vec![true]);
        }
        w.unseen = view.visible.iter().filter(|v| **v).count() <= 9 || w.me.blind == Some(true);
        if let Some(&last) = self.unseen_hits.last() {
            let mut event = Value::object();
            event.set("turn", last);
            event.set("n", self.unseen_hits.len());
            w.extra.set("unseen_attack", event);
        }
        if let Some(t) = self.flame_at.filter(|t| turn - t <= FLAME_KEEP) {
            w.extra.set("flame", t);
        }
    }
}
/// A wand of this kind may have hit this monster: forget what it could have changed.
fn uncertain_effect(t: &mut Track, kind: Option<i32>) {
    let lose = |v: &mut Option<bool>| *v = None;
    match kind {
        None | Some(k::WS_POLYMORPH) => {
            lose(&mut t.slowed);
            lose(&mut t.hasted);
            lose(&mut t.cancelled);
        }
        Some(k::WS_HASTE_M) => {
            if t.slowed != Some(false) {
                lose(&mut t.slowed);
            }
            if t.hasted != Some(true) {
                lose(&mut t.hasted);
            }
        }
        Some(k::WS_SLOW_M) => {
            if t.hasted != Some(false) {
                lose(&mut t.hasted);
            }
            if t.slowed != Some(true) {
                lose(&mut t.slowed);
            }
        }
        Some(k::WS_CANCEL) if t.cancelled != Some(true) => lose(&mut t.cancelled),
        _ => {}
    }
    if matches!(
        kind,
        None | Some(k::WS_POLYMORPH | k::WS_HASTE_M | k::WS_SLOW_M)
    ) && t.held == Some(true)
    {
        lose(&mut t.held);
        t.awake = None;
    }
}
