//! Keep the classification of the pack from the preceding command when the
//! pack and the discoveries list still look the same. After inventory
//! actions and messages everything is worked out again.
use super::*;

#[derive(Clone, Default)]
pub(super) struct Evidence {
    discoveries: Option<Vec<(char, Vec<Discovery>)>>,
}

pub(crate) struct Classification {
    pack: Vec<PackItem>,
    count: i32,
    odds: Vec<(char, Vec<(i32, f64)>)>,
    armor: Option<PackItem>,
    weapon: Option<PackItem>,
    rings: Vec<PackItem>,
    tried: Value,
}

impl ItemsBelief {
    // Take only pack data. Holding on to the map here would force the
    // next terrain observation to make a deep copy.
    pub(crate) fn previous(&self, v: &PublicView, acc: &Acc, old: World) -> Option<Classification> {
        let seen = self.evidence.discoveries.as_ref()?;
        if self.pending.is_some()
            || !acc.message_records.is_empty()
            || self.inv != v.inventory
            || *seen != v.discoveries
        {
            return None;
        }
        let Value::Object(mut entries) = old.extra else {
            return None;
        };
        let tried = entries.iter().position(|(k, _)| k == "kind_tried")?;
        Some(Classification {
            pack: old.pack,
            count: old.pack_count,
            odds: old.item_odds,
            armor: old.me.armor,
            weapon: old.me.weapon,
            rings: old.me.rings,
            tried: entries.swap_remove(tried).1,
        })
    }

    pub(crate) fn observe(
        &mut self,
        v: &PublicView,
        acc: &Acc,
        w: &mut World,
        previous: Option<Classification>,
    ) {
        let Some(p) = previous else {
            self.update(v, acc, w);
            // Resolving a scroll title can change the private appearance
            // used by the classifier. Re-evaluate such cases in full.
            self.evidence.discoveries = (self.inv == v.inventory).then(|| v.discoveries.clone());
            return;
        };
        self.learned.clear();
        self.update_stock(v, &[], w);
        self.prev_hp = Some(v.status.hp);
        self.prev_pos = Some(w.me.pos);
        w.pack = p.pack;
        w.pack_count = p.count;
        w.item_odds = p.odds;
        equip(&mut w.me, p.armor, p.weapon, p.rings);
        w.extra.set("kind_tried", p.tried);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ai::cognition::test_support::{events, frame};

    fn blank() -> World {
        World {
            depth: 1,
            extra: Value::object(),
            ..World::default()
        }
    }

    #[test]
    fn an_unchanged_pack_is_reused_while_position_and_health_move_on() {
        let mut b = ItemsBelief::default();
        let mut v = frame((9, 4));
        let empty = Acc::default();
        v.discoveries.push(('/', vec![]));
        v.inventory.push(InvLine {
            letter: 'b',
            type_char: '/',
            name: "a wand".into(),
            in_use: "",
            name_record: Record::new("stick").arg("look", "elm"),
            appearance: "elm".into(),
        });
        let mut old = blank();
        b.observe(&v, &empty, &mut old, None);
        old.extra.set("learned", true);
        v.status.hp = 3;
        let mut expected = blank();
        expected.depth = 17;
        expected.me.pos = (10, 6);
        let mut fresh = expected.clone();
        let cached = b.previous(&v, &empty, old.clone());
        assert!(cached.is_some());
        b.clone().update(&v, &empty, &mut expected);
        b.observe(&v, &empty, &mut fresh, cached);
        assert_eq!(b.prev_hp, Some(3));
        assert_eq!(b.prev_pos, Some((10, 6)));
        assert_eq!(expected.pack, fresh.pack);
        assert_eq!(expected.extra, fresh.extra);
        assert_eq!(expected.item_odds, fresh.item_odds);
        assert!(
            b.previous(&v, &events(&["scr.protect"]), old.clone())
                .is_none()
        );
        let mut other = v.clone();
        other.inventory[0].name_record = other.inventory[0].name_record.clone().arg("charges", 1);
        assert!(b.previous(&other, &empty, old.clone()).is_none());
        other = v.clone();
        other.discoveries.push(('?', vec![]));
        assert!(b.previous(&other, &empty, old.clone()).is_none());
        b.note_keys("z", "command");
        assert!(b.previous(&v, &empty, old).is_none());
    }
}
