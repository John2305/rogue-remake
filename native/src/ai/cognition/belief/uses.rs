//! Count uses, never query charges. Except for light (announced on use)
//! a stick starts with at most seven charges. Stop counting at the first
//! break in continuity, even when a similar stick reappears later.
use super::*;

impl ItemsBelief {
    pub(super) fn count_uses(&mut self, v: &PublicView, ids: &[&str]) {
        let same = |letter: char, look: &str| {
            !look.is_empty()
                && v.inventory
                    .iter()
                    .any(|i| i.type_char == '/' && i.letter == letter && i.appearance == look)
        };
        self.spent.retain(|&c, (look, _)| same(c, look));
        let Some(p) = self.pending.as_mut() else {
            return;
        };
        let Some(c) = p.letter else { return };
        if p.cmd != 'z' || p.class != Some('/') || p.counted || v.waiting.kind != "command" {
            return;
        }
        p.counted = true;
        if !same(c, &p.app)
            || ids.iter().any(|id| {
                matches!(*id, "zap.nothing" | "zap.bad" | "zap.drain.weak")
                    || id.starts_with("zap.light.")
            })
        {
            return;
        }
        self.spent.entry(c).or_insert_with(|| (p.app.clone(), 0)).1 += 1;
    }

    /// An alternative with a positive lower bound can be preferred before
    /// the seventh use. Never turn this ranking into a displayed charge.
    pub(super) fn track_stock(&mut self, v: &PublicView, w: &mut World) {
        let tracked = self
            .stock_from_start
            .get_or_insert(w.depth == 1 && w.turn <= 1 && self.inv.is_empty());
        if !*tracked {
            return;
        }
        // Losing any stick of this appearance makes a future letter
        // assignment ambiguous, even if the lost stick was not yet named.
        for prev in self.inv.iter().filter(|i| i.type_char == '/') {
            if !v.inventory.iter().any(|i| {
                i.letter == prev.letter && i.type_char == '/' && i.appearance == prev.appearance
            }) {
                self.retired_sticks.insert(prev.appearance.clone());
            }
        }
        if w.depth < 17 && !w.amulet || self.spent.is_empty() {
            return;
        }
        let mut changes = Value::object();
        let mut any = false;
        for (&letter, (look, n)) in &self.spent {
            if !(3..7).contains(n) || look.is_empty() || self.retired_sticks.contains(look) {
                continue;
            }
            let Some(old) = v
                .inventory
                .iter()
                .find(|i| i.letter == letter && i.type_char == '/' && i.appearance == *look)
            else {
                continue;
            };
            let Some(kind) = word(&old.name_record, "real") else {
                continue;
            };
            if !matches!(kind, "polymorph" | "teleport away" | "slow monster")
                || number(&old.name_record, "charges").is_some()
                || self.empty.get(&letter) == Some(&key(old))
            {
                continue;
            }
            let other = v
                .inventory
                .iter()
                .filter(|i| {
                    if i.type_char != '/'
                        || i.letter == letter
                        || i.appearance != *look
                        || word(&i.name_record, "real") != Some(kind)
                    {
                        return false;
                    }
                    if let Some(left) = number(&i.name_record, "charges") {
                        return left > 0;
                    }
                    self.empty.get(&i.letter) != Some(&key(i))
                        && self
                            .spent
                            .get(&i.letter)
                            .is_none_or(|(a, count)| a == look && *count < 3)
                })
                .map(|i| i.letter)
                .min();
            if let Some(other) = other {
                changes.set(letter.to_string(), other);
                any = true;
            }
        }
        if any {
            w.extra.set("fuller_wand", changes);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ai::cognition::test_support::{events, frame};

    fn stick(look: &str) -> InvLine {
        InvLine {
            letter: 'b',
            type_char: '/',
            name: "a wand".into(),
            in_use: "",
            name_record: Record::new("stick").arg("look", look.to_owned()),
            appearance: look.into(),
        }
    }

    fn zap(b: &mut ItemsBelief, v: &PublicView, w: &mut World, messages: &[&'static str]) {
        b.note_keys("z", "command");
        b.note_keys("l", "direction");
        b.note_keys("b", "item");
        b.update(v, &events(messages), w);
    }

    /// Zap wand `b` three times with a second one like it in slot `m`, then ask which of the two
    /// to take next at level 17.
    fn spare(mode: &str) -> Option<String> {
        let mut b = ItemsBelief::default();
        let mut w = World {
            depth: if mode == "late" { 17 } else { 1 },
            extra: Value::object(),
            ..Default::default()
        };
        let mut v = frame((9, 4));
        v.discoveries.push(('/', vec![]));
        let mut original = stick("elm");
        let kind = if mode == "light" {
            "light"
        } else {
            "polymorph"
        };
        original.name_record = original.name_record.arg("real", kind.to_owned());
        let mut other = original.clone();
        other.letter = 'm';
        if mode == "known" {
            original.name_record = original.name_record.arg("charges", 1);
        }
        if mode == "empty" {
            other.name_record = other.name_record.arg("charges", 0);
        }
        if mode == "unknown" {
            other.name_record = stick("elm").name_record;
        }
        v.inventory = vec![original, other];
        b.update(&v, &Acc::default(), &mut w);
        if mode == "dropped" {
            let item = v.inventory.pop().unwrap();
            b.update(&v, &Acc::default(), &mut w);
            v.inventory.push(item);
            b.update(&v, &Acc::default(), &mut w);
        }
        for _ in 0..3 {
            zap(&mut b, &v, &mut w, &[]);
        }
        assert!(w.extra.get("fuller_wand").is_none());
        w.depth = 17;
        if mode == "both" {
            b.spent.insert('m', ("elm".into(), 3));
        }
        if mode == "two" {
            b.spent.insert('b', ("elm".into(), 2));
        }
        b.note_keys("s", "command");
        b.update(&v, &Acc::default(), &mut w);
        w.extra
            .get("fuller_wand")?
            .get("b")?
            .as_str()
            .map(str::to_owned)
    }

    #[test]
    fn after_three_uses_a_fresh_wand_of_the_same_kind_is_preferred() {
        assert_eq!(spare("fresh").as_deref(), Some("m"));
        for mode in ["known", "two", "both", "light", "empty", "unknown"] {
            assert_eq!(spare(mode), None, "{mode}");
        }
    }

    #[test]
    fn a_gap_in_the_history_of_the_wands_gives_no_preference() {
        assert_eq!(spare("dropped"), None);
        assert_eq!(spare("late"), None);
    }

    #[test]
    fn a_wand_kept_in_its_slot_counts_as_empty_after_seven_uses() {
        for mode in ["normal", "stolen", "fresh", "light", "weak"] {
            let mut b = ItemsBelief::default();
            let mut w = World {
                extra: Value::object(),
                ..Default::default()
            };
            let mut v = frame((9, 4));
            v.discoveries.push(('/', vec![]));
            v.inventory = vec![stick("elm")];
            b.update(&v, &Acc::default(), &mut w);
            for _ in 0..6 {
                zap(&mut b, &v, &mut w, &[]);
                b.count_uses(&v, &[]);
                assert_eq!(w.pack[0].arm, None);
            }
            b.note_keys("s", "command");
            if mode == "stolen" {
                v.inventory.clear();
                b.update(&v, &Acc::default(), &mut w);
                v.inventory.push(stick("elm"));
            }
            if mode == "fresh" {
                v.inventory[0] = stick("oak");
            }
            b.update(&v, &Acc::default(), &mut w);
            let response: &[&str] = match mode {
                "light" => &["zap.light.room"],
                "weak" => &["zap.drain.weak"],
                _ => &[],
            };
            zap(&mut b, &v, &mut w, response);
            assert_eq!(w.pack[0].arm, (mode == "normal").then_some(0), "{mode}");
        }
    }
}
