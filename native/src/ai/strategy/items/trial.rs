//! Testing unknown potions, scrolls and wands where a bad surprise is affordable.
use super::*;
use crate::input::ItemFilter;
use crate::messages::Value as MsgValue;
// A visible reply is evidence against immediately paying for the same
// experiment. It does not identify an effect or an item's remaining uses.
#[derive(Clone)]
struct Reply {
    depth: i32,
    turn: i32,
    hero: Pos,
    target: Pos,
    track: i32,
    glyph: char,
    appearance: String,
    confirmed: bool,
}

impl Reply {
    fn target(w: &World) -> Option<&Mon> {
        Self::target_in(w, false)
    }

    fn target_in(w: &World, home: bool) -> Option<&Mon> {
        if !home && (w.amulet || !(13..k::AMULETLEVEL).contains(&w.depth))
            || home && w.depth < 13
            || [w.me.blind, w.me.confused, w.me.halluc].contains(&Some(true))
            || vflag(&w.extra, "unseen_attack")
        {
            return None;
        }
        let mut close = w
            .monsters
            .iter()
            .filter(|m| m.visible && nav::chebyshev(w.me.pos, m.pos) == 1);
        let m = close.next()?;
        (close.next().is_none() && !m.disguised && m.awake != Some(false)).then_some(m)
    }

    fn from_zap(w: &World, id: i32, letter: char) -> Option<Self> {
        let m = Self::target(w)?;
        if m.ident != id {
            return None;
        }
        let i = w
            .pack
            .iter()
            .find(|i| i.letter == letter && i.cls == '/' && i.which.is_none())?;
        Some(Self {
            depth: w.depth,
            turn: w.turn,
            hero: w.me.pos,
            target: m.pos,
            track: m.ident,
            glyph: glyph(m),
            appearance: app(i),
            confirmed: false,
        })
    }

    fn same(&self, w: &World) -> bool {
        w.depth == self.depth
            && w.me.pos == self.hero
            && Self::target(w).is_some_and(|m| {
                m.pos == self.target && m.ident == self.track && glyph(m) == self.glyph
            })
    }

    fn observe(&mut self, w: &World) -> bool {
        if !self.same(w) {
            return false;
        }
        if !self.confirmed {
            self.confirmed = w.turn == self.turn + 1
                && !w.events.is_empty()
                && w.events
                    .iter()
                    .all(|s| matches!(s.as_str(), "hit" | "miss"));
        }
        self.confirmed
    }
}

#[derive(Clone)]
pub struct TrialState {
    hp: Option<i32>,
    hurt: i32,
    stop: Option<i32>,
    replies: Vec<Reply>,
    beat: Option<beat::Beat>,
    tonic: Option<i32>,
}
impl Default for TrialState {
    fn default() -> Self {
        Self {
            hp: None,
            hurt: -999,
            stop: None,
            replies: vec![],
            beat: None,
            tonic: None,
        }
    }
}
const CURES: [i32; 3] = [k::P_HEALING, k::P_XHEAL, k::P_SEEINVIS];
const BAD: [i32; 4] = [k::P_CONFUSE, k::P_LSD, k::P_POISON, k::P_BLIND];
pub(super) fn use_info(kind: &str, key: &str, tid: &str, p0: f64, p1: f64, stairs: bool) -> Value {
    fields!("item_use"=>kind,"key"=>key,"trial_use"=>Value::Array(vec![tid.into(),p0.into(),p1.into(),stairs.into()]))
}
pub(super) fn appearance(i: &PackItem) -> &str {
    if let Some(rec) = &i.name_rec {
        for key in ["look", "title"] {
            if let Some((_, v)) = rec.args.iter().find(|(k, _)| *k == key) {
                match v {
                    MsgValue::Text(s) => return s,
                    MsgValue::Record(rec) => {
                        return rec
                            .args
                            .iter()
                            .find_map(|(k, v)| {
                                if *k == "s" {
                                    if let MsgValue::Text(s) = v {
                                        Some(s.as_str())
                                    } else {
                                        None
                                    }
                                } else {
                                    None
                                }
                            })
                            .unwrap_or("");
                    }
                    MsgValue::None => continue,
                    _ => return "",
                }
            }
        }
    }
    ""
}
pub(super) fn app(i: &PackItem) -> String {
    let s = appearance(i);
    if s.is_empty() {
        i.letter.to_string()
    } else {
        s.into()
    }
}
pub(super) fn tried(w: &World, cls: char, i: &PackItem) -> bool {
    let n = app(i);
    w.extra
        .get("kind_tried")
        .and_then(|v| v.get(&cls.to_string()))
        .and_then(Value::as_array)
        .is_some_and(|a| a.iter().any(|v| v.as_str() == Some(n.as_str())))
}
fn unknown(w: &World, cls: char) -> Vec<&PackItem> {
    w.pack
        .iter()
        .filter(|i| i.cls == cls && i.which.is_none() && i.count > 0)
        .collect()
}
fn fresh<'w>(w: &World, cls: char, items: Vec<&'w PackItem>) -> Vec<&'w PackItem> {
    let mut seen: BTreeMap<String, &PackItem> = BTreeMap::new();
    for i in items {
        if !tried(w, cls, i) {
            let e = seen.entry(app(i)).or_insert(i);
            if i.count > e.count {
                *e = i;
            }
        }
    }
    let mut out: Vec<_> = seen.into_values().collect();
    out.sort_by_key(|i| (std::cmp::Reverse(i.count), i.letter));
    out
}
fn gear_target(w: &World, cls: char) -> Option<&PackItem> {
    let gear = || {
        w.pack
            .iter()
            .filter(|i| i.cls == cls && i.which.is_some() && i.known != Some(true) && i.count > 0)
    };
    if cls == ']' {
        return gear().min_by_key(|i| (k::A_CLASS[i.which.unwrap() as usize], i.letter));
    }
    gear()
        .filter(|i| matches!(i.which, Some(5 | 1)))
        .min_by_key(|i| (i.which != Some(5), i.letter))
        .or_else(|| gear().find(|i| i.in_use == "weapon"))
}
pub fn rod_target(w: &World, filter: Option<&ItemFilter>) -> Option<char> {
    // Spend an existing shared prompt. Never cause an extra scroll read.
    if w.amulet
        || !(1..13).contains(&w.depth)
        || !matches!(filter, Some(ItemFilter::Code(-2)))
        || unknown(w, '=').is_empty()
    {
        return None;
    }
    live_wands(w)
        .into_iter()
        .min_by_key(|i| (tried(w, '/', i), i.letter))
        .map(|i| i.letter)
}
pub fn identify_pick(w: &World, filter: Option<&ItemFilter>) -> Option<char> {
    if let Some(letter) = rod_target(w, filter) {
        return Some(letter);
    }
    let classes = match filter {
        Some(ItemFilter::Code(-2)) => "=/".to_owned(),
        Some(ItemFilter::Code(-1)) => "=/?!".into(),
        Some(ItemFilter::Class(c)) if "!?=/".contains(*c) => c.to_string(),
        _ => return None,
    };
    for c in classes.chars() {
        let cand = unknown(w, c);
        if cand.is_empty() {
            continue;
        }
        let pick = if c == '?' || c == '!' && w.depth <= 6 {
            let kinds: &[i32] = if c == '?' {
                &[k::S_TELEP, k::S_SCARE, k::S_HOLD, k::S_MAP]
            } else {
                &BAD
            };
            cand.into_iter()
                .map(|i| {
                    let o = w.kind_odds(i);
                    (
                        i,
                        crate::ai::knowledge::py_sum(
                            kinds
                                .iter()
                                .map(|k| o.iter().find(|(n, _)| n == k).map_or(0., |(_, p)| *p)),
                        ),
                    )
                })
                .max_by(|(i, a), (j, b)| a.total_cmp(b).then_with(|| j.letter.cmp(&i.letter)))
                .map(|(i, _)| i)
        } else if c == '!' {
            cand.into_iter()
                .max_by_key(|i| (i.count, std::cmp::Reverse(i.letter)))
        } else if c == '=' {
            cand.iter()
                .copied()
                .find(|i| i.in_use.is_empty())
                .or_else(|| cand.first().copied())
        } else {
            cand.first().copied()
        };
        return pick.map(|i| i.letter);
    }
    None
}
fn test_item(i: &PackItem, stairs: bool) -> Decision {
    let (kind, key, id, intent) = if i.cls == '?' {
        (
            "read",
            "unknown scroll",
            "trial.read",
            Intent::Read(i.letter),
        )
    } else {
        (
            "quaff",
            "unknown potion",
            "trial.quaff",
            Intent::Quaff(i.letter),
        )
    };
    dec(
        intent,
        th!(id,"n"=>i.count),
        goal!("trial", i.letter),
        false,
        "trial",
        Some(use_info(kind, key, id, 0., 0., stairs)),
    )
}
/// An unidentified wand that is not known to be empty.
fn live_wands(w: &World) -> Vec<&PackItem> {
    unknown(w, '/')
        .into_iter()
        .filter(|x| x.arm.is_none_or(|a| a > 0))
        .collect()
}
fn dressed(w: &World) -> bool {
    w.me.armor.is_some() && w.me.weapon.as_ref().is_some_and(|i| i.cls == ')')
}
impl Strategy {
    pub fn items_record_trial_use(&mut self, w: &World, info: &Value, letter: char) {
        let Some(a) = info.get("trial_use").and_then(Value::as_array) else {
            return;
        };
        let tid = a[0].as_str().unwrap();
        let state = &mut self.items.trial;
        if tid == "gamble.zap"
            && let Some(id) = info.get("trial_contact").and_then(Value::as_int)
            && let Some(reply) = Reply::from_zap(w, id as i32, letter)
        {
            state.replies.push(reply);
        }
    }
    pub(super) fn items_trial_tick(&mut self, w: &World) {
        let s = &mut self.items.trial;
        s.replies.retain_mut(|p| p.observe(w));
        if s.hp.is_some_and(|n| w.me.hp < n) {
            s.hurt = w.turn;
        }
        s.hp = Some(w.me.hp);
        let aggr = w.events.iter().any(|x| x == "scr.aggr");
        let learned = w
            .extra
            .get("learned")
            .and_then(Value::as_array)
            .unwrap_or(&[]);
        let summoned = learned.iter().filter_map(Value::as_array).any(|x| {
            x.len() == 3
                && x[0].as_str() == Some("?")
                && x[2].as_int() == Some(i64::from(k::S_CREATE))
        });
        if aggr || summoned {
            s.stop = Some(w.depth);
        }
    }
    /// The next unidentified scroll to try, most numerous first, without the kept ones.
    fn trial_scroll<'w>(&mut self, w: &'w World) -> Option<&'w PackItem> {
        let list = fresh(w, '?', unknown(w, '?'));
        list.first().copied()
    }
    fn trial_ok(&self, w: &World, frac: f64) -> bool {
        let m = &w.me;
        ![m.confused, m.blind, m.halluc, m.levit, m.held].contains(&Some(true))
            && m.max_hp > 0
            && f64::from(m.hp) >= frac * f64::from(m.max_hp)
            && w.turn - self.items.trial.hurt >= 5
            && !vflag(&w.extra, "unseen_attack")
            && self.items.trial.stop != Some(w.depth)
            && !w
                .monsters
                .iter()
                .any(|m| m.awake != Some(false) && m.visible)
    }
    pub fn items_blind(&self, w: &World) -> Option<Decision> {
        if w.me.blind != Some(true) || w.turn - self.items.trial.hurt < 5 {
            return None;
        }
        if let Some(i) = find(w, '!', &CURES) {
            return Some(dec(
                Intent::Quaff(i.letter),
                th!("trial.cure"),
                goal!("trial", i.letter),
                false,
                "trial",
                Some(use_info(
                    "quaff",
                    k::kind_name('!', i.which),
                    "trial.cure",
                    0.,
                    0.,
                    false,
                )),
            ));
        }
        if w.amulet {
            return None;
        }
        fresh(w, '!', unknown(w, '!'))
            .first()
            .map(|i| test_item(i, false))
    }
    fn trial_identify(&mut self, w: &World) -> Option<Decision> {
        for i in &w.pack {
            if i.cls != '?' || i.count <= 0 {
                continue;
            }
            let cls = match i.which {
                Some(k::S_ID_POTION) => "!",
                Some(k::S_ID_SCROLL) => "?",
                Some(k::S_ID_R_OR_S) => "=/",
                _ => continue,
            };
            let gear = "])".contains(cls);
            if gear && gear_target(w, cls.chars().next().unwrap()).is_none() {
                continue;
            }
            if gear || cls.chars().any(|c| !unknown(w, c).is_empty()) {
                let name = k::kind_name('?', i.which);
                return Some(dec(
                    Intent::Read(i.letter),
                    th!("trial.identify","scr"=>format!("?{name}")),
                    goal!("trial", i.letter),
                    false,
                    "trial",
                    Some(use_info("read", name, "trial.identify", 0., 0., false)),
                ));
            }
        }
        None
    }
    // Only the player's current beliefs enter the comparison. Prefer a
    // duplicate so a discovered cure can still be kept for an emergency.
    pub(in crate::ai::strategy) fn return_sample(&mut self, w: &World) -> Option<Decision> {
        if !w.amulet
            || w.depth < 16
            || w.level_turns < 6
            || w.me.hp < 30
            || !self.trial_ok(w, 0.9)
            || !w.me.hunger.is_empty()
            || w.me.hasted == Some(true)
            || w.me.frozen.unwrap_or(0) > 0
            || w.monsters
                .iter()
                .any(|m| nav::chebyshev(w.me.pos, m.pos) <= 6)
        {
            return None;
        }
        let stairs = w.stairs == Some(w.me.pos);
        if !stairs && w.stairs.is_some() {
            return None;
        }
        let missing = (w.me.max_str - w.me.strength).clamp(0, 6);
        let it = fresh(w, '!', unknown(w, '!'))
            .into_iter()
            .filter_map(|i| {
                if self.blacklist.contains(&goal!("trial", i.letter)) {
                    return None;
                }
                let mut value = 0.;
                for (kind, q) in w.kind_odds(i) {
                    value += q * match kind {
                        k::P_RAISE => 5.,
                        k::P_STRENGTH => 2.,
                        k::P_RESTORE => f64::from(missing),
                        k::P_HEALING | k::P_XHEAL => {
                            if i.count > 1 {
                                3.
                            } else {
                                1.
                            }
                        }
                        k::P_MFIND | k::P_SEEINVIS if !stairs => 2.,
                        k::P_POISON => -3.,
                        k::P_BLIND | k::P_LSD => {
                            if stairs {
                                -2.
                            } else {
                                -4.
                            }
                        }
                        k::P_CONFUSE | k::P_LEVIT => -1.,
                        _ => 0.,
                    };
                }
                (value > 0.2).then_some((value, i))
            })
            .max_by(|(x, a), (y, b)| x.total_cmp(y).then(b.letter.cmp(&a.letter)))?
            .1;
        Some(test_item(it, stairs))
    }

    pub(super) fn trial_upkeep(&mut self, w: &World) -> Option<Decision> {
        if let Some(d) = self.items_blind(w) {
            return Some(d);
        }
        if !self.trial_ok(w, 0.8) {
            return None;
        }
        if let Some(d) = self.trial_identify(w) {
            return Some(d);
        }
        if let Some(d) = self.stack_trial(w) {
            return Some(d);
        }
        if w.amulet || w.depth > self.params.try_anywhere_depth {
            return None;
        }
        if dressed(w) {
            if let Some(i) = self.trial_scroll(w) {
                return Some(test_item(i, false));
            }
        }
        None
    }
    pub(super) fn trial_at_stairs(&mut self, w: &World) -> Option<Decision> {
        if w.stairs != Some(w.me.pos) || w.amulet || !self.trial_ok(w, 0.8) {
            return None;
        }
        if dressed(w) {
            if let Some(i) = self.trial_scroll(w) {
                return Some(test_item(i, true));
            }
        }
        if let Some(d) = self.sample_trial(w) {
            return Some(d);
        }
        for i in fresh(w, '!', unknown(w, '!')) {
            if w.pack
                .iter()
                .any(|p| p.cls == '!' && p.which.is_some_and(|k| CURES.contains(&k)))
                || !w
                    .kind_odds(i)
                    .iter()
                    .any(|(k, p)| *k == k::P_BLIND && *p > 0.)
            {
                if self.keep_dose(w, i) {
                    return None;
                }
                return Some(test_item(i, true));
            }
            if w.depth <= self.params.try_anywhere_depth {
                continue;
            }
        }
        self.recovery_bid(w)
    }

    pub fn items_try_wand(&mut self, w: &World, order: &[&Mon]) -> Option<Decision> {
        if order.len() != 1 {
            return None;
        }
        let m = order[0];
        if !self.trial_ok(w, 0.7) || w.me.weapon.as_ref().is_none_or(|i| i.cls != ')') {
            return None;
        }
        if m.awake == Some(false)
            || nav::chebyshev(m.pos, w.me.pos) > 1
            || !nav::can_step(w.map.nav(), w.me.pos, m.pos)
            || w.monsters
                .iter()
                .any(|x| x.ident != m.ident && x.awake != Some(false))
        {
            return None;
        }
        let fresh = fresh(w, '/', live_wands(w));
        let it = fresh.first().copied()?;
        let dir = nav::dir_key(w.me.pos, m.pos)?;
        let mut p = m.pos;
        for _ in 0..3 {
            p = nav::step(p, dir)?;
            if !(1..=22).contains(&p.0)
                || !(0..80).contains(&p.1)
                || " |-+".contains(w.map.pch[idx(p)])
            {
                return None;
            }
        }
        let mut f = self.fighter(w);
        f.hp = (w.me.hp / 2).max(1);
        if k::duel(&f, &[m.foe()], DuelOptions::default()).p_win < 0.95 {
            return None;
        }
        let info = use_info("zap", "unknown wand", "trial.zap", 0., 0., false);
        Some(dec(
            Intent::Zap {
                dir,
                letter: it.letter,
                target: Some(m.ident),
            },
            th!("trial.zap","m"=>m.kind),
            goal!("trial", it.letter),
            false,
            "trial",
            Some(info),
        ))
    }
}
mod beat;
mod gamble;
mod reserve;
mod sample;

#[cfg(test)]
mod tests;
