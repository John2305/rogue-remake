//! Builds the player's picture of the game (`World`) from what the screen showed: the map, the
//! monsters, the hero's own condition and the items, each with its own memory.
use super::{
    belief::ItemsBelief,
    montrack::MonTrack,
    screenmap::{ScreenMap, public_message_id},
    selfstate::SelfState,
};
use crate::ai::config::Recipe;
use crate::ai::model::World;
use crate::ai::nav::Pos;
use crate::ai::senses::Observation;
use crate::ai::value::Value;

/// The player's picture of the game, rebuilt at every command prompt.
#[derive(Clone)]
pub struct Cognition {
    recipe: Recipe,
    map: ScreenMap,
    mons: MonTrack,
    own: SelfState,
    items: ItemsBelief,
    pub current: Option<World>,
    depth: Option<i32>,
    level_start: i32,
    max_depth: i32,
    kills: i32,
}
impl Cognition {
    pub fn new(recipe: Recipe) -> Self {
        let mut map = ScreenMap::default();
        map.skip_walked_mazes = recipe != Recipe::FirstWin;
        Self {
            recipe,
            map,
            mons: MonTrack::new(),
            own: SelfState::new(),
            items: ItemsBelief::default(),
            current: None,
            depth: None,
            level_start: 0,
            max_depth: 0,
            kills: 0,
        }
    }
    pub fn note_keys(&mut self, keys: &str, waiting: &str) {
        self.own.note_keys(keys, waiting);
        self.map.note_keys(keys, waiting);
        self.mons.note_keys(keys, waiting);
        self.items.note_keys(keys, waiting);
    }
    pub fn note_search(&mut self, p: Pos, n: i32) {
        self.map.note_search(p, n);
    }
    pub fn observe(&mut self, raw: &Observation) -> &World {
        let v = &raw.view;
        let previous = self
            .current
            .take()
            .and_then(|old| self.items.previous(v, &raw.acc, old));
        let same_pack = previous.is_some();
        // Cloning the empty template shares its placeholder map. An edit
        // before the real map is attached still goes through Rc::make_mut.
        thread_local! { static BLANK: World = World::default(); }
        let mut w = World {
            extra: Value::object(),
            ..BLANK.with(Clone::clone)
        };
        if let Some(r) = &raw.result {
            for part in r.message_records.iter().flat_map(|m| &m.parts) {
                if let Some(id) = public_message_id(part) {
                    w.events.push(id.into());
                }
            }
        }
        self.own.update(v, &raw.acc, &mut w);
        let new_level = self.depth != Some(w.depth);
        if new_level {
            self.level_start = w.turn;
            self.depth = Some(w.depth);
            self.own.new_level();
            self.map.new_level();
            self.mons.new_level();
        }
        self.max_depth = self.max_depth.max(w.depth);
        self.kills += w.events.iter().filter(|id| *id == "defeated").count() as i32;
        w.max_depth = self.max_depth;
        w.walks_to_heal = self.recipe != Recipe::FirstWin && w.max_depth >= 17;
        w.handy = self.recipe == Recipe::Final;
        w.level_turns = w.turn - self.level_start;
        w.kills = self.kills;
        self.map.update(v, &raw.acc, &mut w);
        self.own.set_rooms(&w);
        w.me.room = self.own.room_of(w.me.pos);
        if !new_level
            && w.depth >= 17
            && let Some(p) = self.mons.empty_after_poly(v, &raw.acc, &w)
        {
            w.extra.set("vacated", p);
        }
        if !new_level
            && w.fade_window()
            && let Some(pair) = self.mons.quiet_zap(v, &raw.acc, &w)
        {
            w.extra.set("quiet_zap", pair);
        }
        let sound = !new_level && w.sound_window();
        let step = if sound {
            self.mons.attack_step(&w)
        } else {
            None
        };
        if sound && let Some(cell) = self.mons.melee_contact(v, &raw.acc, &w) {
            w.extra.set("melee_contact", cell);
        }
        if sound && self.mons.forget_before_hold(&raw.acc) {
            w.extra.set("heard_hold", true);
        }
        if !new_level && w.walks_to_heal {
            self.mons.forget_unseen_dead(&raw.acc);
        }
        self.mons.update(v, &raw.acc, &mut w);
        if let Some((old, repeated)) = step
            && w.extra
                .get("unseen_attack")
                .and_then(|e| e.get("turn"))
                .and_then(Value::as_int)
                == Some(i64::from(w.turn))
        {
            w.extra.set("attack_origin", old);
            w.extra.set("attacked_before", repeated);
        }
        self.map.finish_stairs(&mut w);
        self.items.observe(v, &raw.acc, &mut w, previous);
        self.own.note_world(&w);
        self.mons.note_observation(&w, same_pack);
        self.current.insert(w)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ai::cognition::test_support::frame;
    use crate::ai::senses::Acc;

    #[test]
    fn the_newer_players_walk_to_heal_from_level_17_on_and_all_the_way_home() {
        for (recipe, expected) in [
            (Recipe::Final, [false, true, true]),
            (Recipe::SecondWin, [false, true, true]),
            (Recipe::FirstWin, [false; 3]),
        ] {
            let mut mind = Cognition::new(recipe);
            let walks = [16, 17, 9].map(|level| {
                let mut view = frame((6, 10));
                view.status.level = level;
                let seen = Observation {
                    view,
                    result: None,
                    acc: Acc::default(),
                };
                mind.observe(&seen).walks_to_heal
            });
            assert_eq!(walks, expected, "{}", recipe.name());
        }
    }
}
