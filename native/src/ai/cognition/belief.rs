//! The player inventory is classified from its visible names, discoveries and action history.
use super::equipment::equip;
use super::screenmap::{arg, arg_text, msg_recs, sub};
use crate::ai::knowledge as k;
use crate::ai::model::{PackItem, World};
use crate::ai::nav::Pos;
use crate::ai::senses::{Acc, Discovery, InvLine, PublicView};
use crate::ai::value::Value;
use crate::messages::{Record, Value as Arg};
use std::collections::{BTreeMap, BTreeSet};
mod effects;
mod odds;
mod reuse;
mod uses;
use odds::{Counts, Known, Narrow};

const CLASSES: [char; 4] = ['!', '?', '=', '/'];
type ItemKey = (char, String);
#[derive(Clone, Default)]
struct ClassState {
    apps: Counts,
    known: Known,
    narrow: Narrow,
    tried: BTreeSet<String>,
}

#[derive(Clone, Default)]
struct Pending {
    cmd: char,
    letter: Option<char>,
    class: Option<char>,
    app: String,
    counted: bool,
    hp: Option<i32>,
    pos: Option<Pos>,
    armor: bool,
    weapon: bool,
}

#[derive(Clone, Default)]
pub struct ItemsBelief {
    evidence: reuse::Evidence,
    classes: BTreeMap<char, ClassState>,
    empty: BTreeMap<char, ItemKey>,
    spent: BTreeMap<char, (String, i32)>,
    stock_from_start: Option<bool>,
    retired_sticks: BTreeSet<String>,
    cursed: BTreeMap<char, (ItemKey, bool)>,
    prot: BTreeMap<char, ItemKey>,
    inv: Vec<InvLine>,
    cmd: Option<char>,
    pending: Option<Pending>,
    answers: Vec<char>,
    prev_hp: Option<i32>,
    prev_pos: Option<Pos>,
    learned: Vec<(char, String, i32)>,
    scroll_labels: BTreeMap<String, String>,
    last_labels: BTreeMap<String, i32>,
}

fn word<'a>(r: &'a Record, key: &str) -> Option<&'a str> {
    arg_text(r, key).or_else(|| arg_text(sub(r, key)?, "s"))
}
fn number(r: &Record, key: &str) -> Option<i32> {
    if let Some(Arg::Number(n)) = arg(r, key) {
        Some(*n as i32)
    } else {
        None
    }
}
fn key(l: &InvLine) -> ItemKey {
    (
        l.type_char,
        word(&l.name_record, "name")
            .filter(|n| !n.is_empty())
            .unwrap_or(&l.appearance)
            .into(),
    )
}
fn index(names: &[&str], s: Option<&str>) -> Option<i32> {
    names.iter().position(|&n| Some(n) == s).map(|i| i as i32)
}

impl ItemsBelief {
    pub fn note_keys(&mut self, keys: &str, waiting: &str) {
        if waiting == "command" {
            self.cmd = keys.chars().next();
            self.answers.clear();
            self.pending = self
                .cmd
                .filter(|&c| "qrzPWwTRde".contains(c))
                .map(|cmd| Pending {
                    cmd,
                    hp: self.prev_hp,
                    pos: self.prev_pos,
                    armor: self.inv.iter().any(|l| l.in_use == "armor"),
                    weapon: self
                        .inv
                        .iter()
                        .any(|l| l.in_use == "weapon" && l.type_char == ')'),
                    ..Default::default()
                });
        } else if waiting == "item" && keys.chars().count() == 1 {
            let letter = keys.chars().next().unwrap();
            self.answers.push(letter);
            if let Some(p) = self.pending.as_mut().filter(|p| p.letter.is_none()) {
                p.letter = Some(letter);
                if let Some(l) = self.inv.iter().find(|l| l.letter == letter) {
                    p.class = Some(l.type_char);
                    p.app = l.appearance.clone();
                }
            }
        }
    }

    fn scroll_titles(&mut self, discoveries: &[Discovery]) -> BTreeMap<String, String> {
        let mut counts = BTreeMap::new();
        for d in discoveries.iter().filter(|d| d.name.is_none()) {
            if let Some(guess) = &d.guess {
                *counts.entry(guess.clone()).or_insert(0) += 1;
            }
        }
        if counts != self.last_labels {
            let identified: BTreeSet<_> = discoveries
                .iter()
                .filter(|d| d.name.as_deref().is_some_and(|s| !s.is_empty()))
                .map(|d| &d.appearance)
                .collect();
            self.scroll_labels.retain(|title, tag| {
                !identified.contains(title)
                    && counts.get(tag).copied().unwrap_or(0)
                        >= self.last_labels.get(tag).copied().unwrap_or(0)
            });
            let mut added = counts
                .iter()
                .filter(|(tag, n)| **n > self.last_labels.get(*tag).copied().unwrap_or(0))
                .map(|(k, _)| k);
            if matches!(self.cmd, Some('r' | 'c'))
                && let Some(tag) = added.next()
                && added.next().is_none()
                && let Some(l) = self.inv.iter().find(|l| {
                    self.answers.first() == Some(&l.letter)
                        && l.type_char == '?'
                        && !l.appearance.is_empty()
                })
            {
                self.scroll_labels.insert(l.appearance.clone(), tag.clone());
            }
            self.last_labels = counts;
        }
        self.scroll_labels
            .iter()
            .filter(|(_, tag)| self.last_labels.get(*tag) == Some(&1))
            .map(|(title, tag)| (tag.clone(), title.clone()))
            .collect()
    }

    fn update_stock(&mut self, v: &PublicView, ids: &[&str], w: &mut World) {
        self.count_uses(v, ids);
        self.track_stock(v, w);
    }

    pub fn update(&mut self, v: &PublicView, acc: &Acc, w: &mut World) {
        self.evidence = Default::default();
        let recs = msg_recs(&acc.message_records);
        let ids: Vec<_> = recs.iter().map(|r| r.id).collect();
        let scrolls = v
            .discoveries
            .iter()
            .find(|(c, _)| *c == '?')
            .map_or(&[][..], |(_, r)| r.as_slice());
        let linked = self.scroll_titles(scrolls);
        let mut known = BTreeMap::<char, Known>::new();
        for (c, rows) in &v.discoveries {
            let reference = known.entry(*c).or_default();
            for row in rows {
                if let Some(i) = index(k::kind_names(*c).unwrap_or(&[]), row.name.as_deref()) {
                    reference.insert(row.appearance.clone(), i);
                }
            }
        }
        self.learned.clear();
        if ids.contains(&"zap.nothing")
            && let Some(p) = &self.pending
            && p.cmd == 'z'
            && p.class == Some('/')
            && let Some(l) = self.inv.iter().find(|l| p.letter == Some(l.letter))
        {
            self.empty.insert(l.letter, key(l));
        }
        self.update_stock(v, &ids, w);
        self.resolve(&ids, &recs, &known, v, w);
        self.curses(&ids);
        let mut inv = v.inventory.clone();
        let mut counts = BTreeMap::<(char, String), i32>::new();
        w.pack.clear();
        w.pack_count = 0;
        for line in &mut inv {
            let r = &line.name_record;
            if line.type_char == '?'
                && let Some(guess) = arg_text(r, "guess")
            {
                line.appearance = linked.get(guess).cloned().unwrap_or_default();
            }
            let cls = line.type_char;
            let mut it = PackItem {
                letter: line.letter,
                cls,
                name: line.name.clone(),
                name_rec: Some(r.clone()),
                in_use: line.in_use.into(),
                count: number(r, "n").unwrap_or(1),
                known: Some(false),
                found: (cls == '?').then_some(true),
                ..Default::default()
            };
            if let Some(names) = k::kind_names(cls) {
                let app = &line.appearance;
                it.which = index(names, word(r, "real"))
                    .or_else(|| known[&cls].get(app).copied())
                    .or_else(|| self.classes.get(&cls)?.known.get(app).copied());
                it.known = Some(it.which.is_some());
                if !app.is_empty() {
                    *counts.entry((cls, app.clone())).or_default() += it.count;
                }
                if cls == '=' {
                    it.arm = number(r, "bonus");
                }
                if cls == '/' {
                    it.arm = number(r, "charges").or_else(|| {
                        (self.empty.get(&line.letter) == Some(&key(line))).then_some(0)
                    });
                    if it.arm.is_none()
                        && it.which != Some(k::WS_LIGHT)
                        && self
                            .spent
                            .get(&line.letter)
                            .is_some_and(|(look, n)| *n >= 7 && look == &line.appearance)
                    {
                        it.arm = Some(0);
                    }
                }
            } else {
                match cls {
                    ')' => {
                        it.which = k::WEAPONS
                            .iter()
                            .position(|wp| Some(wp.name) == word(r, "name"))
                            .map(|i| i as i32);
                        let plus = match arg(r, "plus") {
                            Some(Arg::Tuple(pair)) => Some(pair),
                            _ => None,
                        };
                        it.known = Some(plus.is_some());
                        let delta = |i: usize| match plus.and_then(|p| p.get(i)) {
                            Some(Arg::Number(n)) => *n as i32,
                            _ => 0,
                        };
                        (it.hplus, it.dplus) = (Some(delta(0)), Some(delta(1)));
                        if let Some(i) = it.which {
                            let wp = &k::WEAPONS[i as usize];
                            it.dmg = Some(wp.dam.into());
                            it.hurl = Some(wp.hrl.into());
                        }
                    }
                    ']' => {
                        it.which = index(&k::ARMORS, word(r, "name"));
                        let ac = number(r, "ac");
                        it.known = Some(ac.is_some());
                        it.arm = ac
                            .map(|a| 10 - a)
                            .or_else(|| it.which.map(|i| k::A_CLASS[i as usize] + 1));
                    }
                    ':' => {
                        it.which = Some(i32::from(arg(r, "fruit").is_some()));
                        it.known = Some(true);
                    }
                    ',' => {
                        it.which = Some(0);
                        it.known = Some(true);
                    }
                    _ => {}
                }
            }
            let item_key = key(line);
            it.cursed = self
                .cursed
                .get(&line.letter)
                .and_then(|(k, v)| (k == &item_key).then_some(*v));
            it.prot = (self.prot.get(&line.letter) == Some(&item_key)).then_some(true);
            w.pack_count += if "!?:".contains(cls) { it.count } else { 1 };
            w.pack.push(it);
        }
        let present = |l: &char| inv.iter().any(|line| line.letter == *l);
        self.cursed.retain(|l, _| present(l));
        self.prot.retain(|l, _| present(l));
        self.empty.retain(|l, _| present(l));
        for ((c, app), n) in counts {
            let old = self
                .classes
                .entry(c)
                .or_default()
                .apps
                .entry(app)
                .or_default();
            *old = (*old).max(n);
        }
        for (&c, apps) in &known {
            for app in apps.keys() {
                self.classes
                    .entry(c)
                    .or_default()
                    .apps
                    .entry(app.clone())
                    .or_default();
            }
        }
        let mut tables = BTreeMap::new();
        w.item_odds.clear();
        for (it, line) in w
            .pack
            .iter()
            .zip(&inv)
            .filter(|(it, _)| CLASSES.contains(&it.cls) && it.which.is_none())
        {
            let c = it.cls;
            let tbl = tables.entry(c).or_insert_with(|| {
                let cls = self.classes.get_mut(&c).unwrap();
                let mut combined = known[&c].clone();
                combined.extend(cls.known.clone());
                return odds::odds(c, &cls.apps, &combined, &cls.narrow, false).0;
            });
            let row = if c == '?' && line.appearance.is_empty() {
                odds::odds(
                    c,
                    &Counts::from([(String::new(), it.count)]),
                    &known[&c],
                    &Narrow::new(),
                    false,
                )
                .0
                .remove("")
            } else {
                tbl.get(&line.appearance).cloned()
            };
            if let Some(row) = row.filter(|r| !r.is_empty()) {
                w.item_odds.push((it.letter, row));
            }
        }
        self.inv = inv;
        self.prev_hp = Some(v.status.hp);
        self.prev_pos = Some(w.me.pos);
        let by_use = |usage| w.pack.iter().find(|it| it.in_use == usage).cloned();
        equip(
            &mut w.me,
            by_use("armor"),
            by_use("weapon"),
            w.pack
                .iter()
                .filter(|it| matches!(it.in_use.as_str(), "left" | "right"))
                .cloned()
                .collect(),
        );
        let mut tried = Value::object();
        for c in CLASSES {
            tried.set(
                c.to_string(),
                self.classes
                    .entry(c)
                    .or_default()
                    .tried
                    .iter()
                    .cloned()
                    .collect::<Vec<_>>(),
            );
        }
        w.extra.set("kind_tried", tried);
        if !self.learned.is_empty() {
            w.extra.set(
                "learned",
                self.learned
                    .iter()
                    .map(|(c, s, k)| Value::Array(vec![(*c).into(), s.into(), (*k).into()]))
                    .collect::<Vec<_>>(),
            );
        }
    }
}
