//! One decision: danger first, then the peaceful chores; the first rule with an answer wins.
//! `select` is the list of rules in their order. The functions before it prepare what it looks at.
use super::*;
use crate::ai::guard::Advice;
use std::borrow::Cow;

// Public track identifiers start at one. A disappeared cell has no
// confirmed identity. Retain the existing contact record and its format.
const NO_TRACK: i32 = 0;

fn values<'a>(w: &'a World, key: &str) -> &'a [Value] {
    w.extra
        .get(key)
        .and_then(Value::as_array)
        .unwrap_or_default()
}
fn coord(v: &Value) -> Option<Pos> {
    let a = v.as_array()?;
    Some((a.first()?.as_int()? as i32, a.get(1)?.as_int()? as i32))
}
pub(super) fn eat(it: &PackItem) -> Decision {
    decision(
        Intent::Eat(it.letter),
        Thought::new("eat.hungry"),
        Some(letter_goal("eat", it.letter)),
        false,
        "eat",
    )
}
impl Strategy {
    // A previously dropped scroll can be the only return path out of a
    // room. Leave its location in memory so the hero still steps over it.
    fn cross_old_scroll(&self, w: &World, stage: i32) -> bool {
        let me = &w.me;
        (w.depth >= 13 || w.amulet)
            && (stage >= 1 || w.level_turns >= 220 && w.stairs.is_none())
            && !self.items.dropped_scare.contains(&idx(me.pos))
            && ![me.confused, me.blind, me.halluc, me.held].contains(&Some(true))
            && !w
                .events
                .iter()
                .any(|e| matches!(e.as_str(), "hit" | "miss" | "gaze"))
            && !truthy(w.extra.get("unseen_attack"))
            && !w
                .monsters
                .iter()
                .any(|m| nav::chebyshev(m.pos, me.pos) <= 6)
    }

    // A quiet disappearance makes one remembered square a poor aim point.
    // Keep the original track for reassociation and anonymous attack reports.
    fn discount_vanished(&mut self, world: &mut Cow<'_, World>) {
        let w = world.as_ref();
        if !w.fade_window()
            || [w.me.held, w.me.confused, w.me.blind, w.me.halluc].contains(&Some(true))
            || w.extra
                .get("unseen_attack")
                .and_then(|a| a.get("turn"))
                .and_then(Value::as_int)
                == Some(i64::from(w.turn))
        {
            self.faded = None;
            return;
        }
        if let Some(key) = w.extra.get("quiet_zap").and_then(Value::as_str)
            && let Some(dir) = key.chars().nth(1)
            && let Some(cell) = nav::step(w.me.pos, dir)
            && let Some(m) = w.monsters.iter().find(|m| !m.visible && m.pos == cell)
        {
            self.faded = Some((m.ident, cell, w.turn + 3));
        }
        let Some((id, cell, until)) = self.faded else {
            return;
        };
        if w.turn > until
            || !w
                .monsters
                .iter()
                .any(|m| m.ident == id && !m.visible && m.pos == cell)
        {
            self.faded = None;
            return;
        }
        world.to_mut().monsters.retain(|m| m.ident != id);
    }

    fn disappearance(&mut self, world: &mut Cow<'_, World>, stage: i32) -> Option<Pos> {
        if world.extra.get("vacated").is_some()
            || self.faded.is_some_and(|(id, _, _)| id == NO_TRACK)
        {
            return self.avoid_vacated(world, stage);
        }
        self.discount_vanished(world);
        None
    }

    // A silent square after a named polymorph is a poor aim point. Ignore
    // stale occupants of that square in this decision only, preserving the
    // actual tracks in cognition for new evidence.
    fn avoid_vacated(&mut self, world: &mut Cow<'_, World>, stage: i32) -> Option<Pos> {
        let w = world.as_ref();
        if w.depth < 17
            || stage != 0
            || [w.me.held, w.me.blind, w.me.halluc].contains(&Some(true))
            || matches!(w.me.hunger.as_str(), "Weak" | "Faint")
            || w.events
                .iter()
                .any(|e| matches!(e.as_str(), "hit" | "miss" | "gaze" | "killed"))
            || w.extra
                .get("unseen_attack")
                .and_then(|a| a.get("turn"))
                .and_then(Value::as_int)
                == Some(i64::from(w.turn))
            || w.monsters
                .iter()
                .any(|m| m.visible && nav::chebyshev(w.me.pos, m.pos) <= 4)
        {
            self.faded = None;
            return None;
        }
        if let Some(p) = w.extra.get("vacated").and_then(coord) {
            self.faded = Some((NO_TRACK, p, w.turn + 23));
        }
        let (NO_TRACK, p, until) = self.faded? else {
            return None;
        };
        if w.turn > until
            || w.me.pos == p
            || w.stairs == Some(p)
            || w.monsters.iter().any(|m| m.visible && m.pos == p)
        {
            self.faded = None;
            return None;
        }
        if w.monsters.iter().any(|m| !m.visible && m.pos == p) {
            world.to_mut().monsters.retain(|m| m.visible || m.pos != p);
        }
        Some(p)
    }

    // The guard also flags longer search circuits. Only three consecutive
    // round trips between two cells qualify. Remember the pattern for the
    // current recovery attempt, until the guard reports progress.
    fn alternating_stall(&mut self, here: Pos, stage: i32) -> bool {
        const STEPS: i32 = 6;
        let (previous, last, n) = self.flytrap_cycle.unwrap_or((here, here, 0));
        let count = if stage > 0 && self.stage > 0 && n == STEPS {
            STEPS
        } else if here == last {
            0
        } else if here == previous {
            (n + 1).min(STEPS)
        } else {
            1
        };
        self.flytrap_cycle = Some((last, here, count));
        stage > 0 && count == STEPS
    }
    // A longer exploration circuit can return to an identical blocked
    // doorway without alternating between two squares. Demand three
    // separate reappearances from the same vantage and a guard alarm.
    fn circuit_contact(&mut self, w: &World, harmed: bool) -> Option<i32> {
        if harmed
            || [w.me.blind, w.me.halluc, w.me.confused, w.me.held].contains(&Some(true))
            || truthy(w.extra.get("unseen_attack"))
            || w.events
                .iter()
                .any(|s| matches!(s.as_str(), "hit" | "miss" | "gaze"))
        {
            self.circuit = None;
            return None;
        }
        let [value] = values(w, "revisited_edge") else {
            return None;
        };
        let id = i32::try_from(value.as_int()?).ok()?;
        let m = w.monsters.iter().find(|m| m.ident == id && m.visible)?;
        if m.disguised
            || m.awake.is_some()
            || m.targets_me == Some(true)
            || nav::chebyshev(w.me.pos, m.pos) != 1
        {
            self.circuit = None;
            return None;
        }
        let count = match self.circuit {
            Some((t, p, old, last, n))
                if t == id
                    && p == m.pos
                    && old == w.me.pos
                    && (3..=16).contains(&(w.turn - last)) =>
            {
                (n + 1).min(3)
            }
            _ => 1,
        };
        self.circuit = Some((id, m.pos, w.me.pos, w.turn, count));
        (count >= 3 && self.stage > 0).then_some(id)
    }

    // Seeing the same square every other step does not establish sleep.
    // After three round trips allow a short detour. Check every new
    // screen before taking a second or third step along the same obstacle.
    fn bypass_stall(&mut self, view: &mut Cow<'_, World>) -> Option<i32> {
        let w = view.as_ref();
        let me = &w.me;
        let (previous, last, run) = self.flytrap_cycle?;
        let last_hp = self.last_hp.replace(me.hp);
        let continuing = self.passing.take();
        let circuit = self.circuit_contact(w, last_hp.is_none_or(|hp| me.hp < hp));
        if continuing.is_none() && circuit.is_none() && values(w, "reseen_square").is_empty() {
            return None;
        }
        let eligible = if w.amulet || w.depth >= k::AMULETLEVEL {
            true
        } else {
            w.depth >= 13
        };
        if (continuing.is_none() && circuit.is_none() && run < 6)
            || last != me.pos
            || nav::chebyshev(previous, last) != 1
            || !eligible
            || me.hp * 2 < me.max_hp
            || last_hp.is_none_or(|hp| me.hp < hp)
            || [me.halluc, me.blind, me.confused, me.held].contains(&Some(true))
            || me.stuck_trap.unwrap_or(0) > 0
            || me.frozen.unwrap_or(0) > 0
            || truthy(w.extra.get("unseen_attack"))
            || w.events
                .iter()
                .any(|s| matches!(s.as_str(), "hit" | "miss" | "gaze"))
        {
            return None;
        }
        let mut close = w
            .monsters
            .iter()
            .filter(|m| m.visible || nav::chebyshev(m.pos, last) <= 3);
        let m = close.next()?;
        let id = m.ident;
        if close.next().is_some()
            || !m.visible
            || m.disguised
            || m.awake.is_some()
            || m.targets_me == Some(true)
            || nav::chebyshev(m.pos, last) != 1
        {
            return None;
        }
        let since = if let Some((track, square, since)) = continuing {
            if id != track || m.pos != square || !(1..=2).contains(&(w.turn - since)) {
                return None;
            }
            since
        } else {
            let brief = run >= 6
                && values(w, "reseen_square")
                    .iter()
                    .any(|v| v.as_int() == Some(i64::from(id)));
            if nav::chebyshev(m.pos, previous) != 2 || (!brief && circuit != Some(id)) {
                return None;
            }
            if circuit == Some(id) {
                self.circuit = None;
                self.around = Some((m.pos, w.turn + 72));
            }
            w.turn
        };
        self.passing = Some((id, m.pos, since));
        let m = view.to_mut().monsters.iter_mut().find(|m| m.ident == id)?;
        m.targets_me = Some(false);
        self.feared.remove(&id);
        if self.flee_from == Some(id) {
            self.flee_from = None;
            self.flee_path = None;
        }
        Some(id)
    }

    // Keep the single obstructed cell out of quiet exploration long enough
    // to follow an alternative after the doorway passes out of sight.
    // Seeing it clear, finding stairs, or an immediate threat takes priority.
    fn circuit_barrier(&mut self, w: &World) -> Option<usize> {
        let (pos, until) = self.around?;
        if w.turn > until
            || w.me.pos == pos
            || w.stairs.is_some()
            || (nav::chebyshev(w.me.pos, pos) == 1
                && !w.monsters.iter().any(|m| m.pos == pos && m.visible))
        {
            self.around = None;
            return None;
        }
        if w.monsters.iter().any(|m| {
            m.visible && m.pos != pos && m.awake != Some(false) && m.targets_me != Some(false)
        }) || w
            .monsters
            .iter()
            .any(|m| m.pos == pos && m.awake == Some(true))
        {
            return None;
        }
        Some(idx(pos))
    }

    // A flytrap can strike or hold an adjacent hero but cannot follow one
    // down a passage. Keep its occupied cell and danger zone on the map.
    fn end_flytrap_retreat(&mut self, world: &mut Cow<'_, World>, stage: i32) {
        // Ordinary retreat is working until the guard reports a stall. Breaking
        // it on the first safe square can turn a good route into a new loop.
        if stage < 1 {
            return;
        }
        let Some(id) = self.flee_from else { return };
        if world.stairs.is_some()
            || world.me.held == Some(true)
            || world.me.halluc == Some(true)
            || !world.monsters.iter().any(|m| {
                m.ident == id
                    && kind(m) == 'F'
                    && !m.disguised
                    && nav::chebyshev(world.me.pos, m.pos) > 1
            })
        {
            return;
        }
        for m in &mut world.to_mut().monsters {
            if m.ident == id {
                m.targets_me = Some(false);
            }
        }
        self.feared.remove(&id);
        self.flee_from = None;
        self.flee_path = None;
    }

    /// One step: the answer of the first rule that has one, then a last look at it (would another key be safer,
    /// is there room for the amulet, is a scroll in the way) before it becomes keys.
    pub fn decide(&mut self, original: &World, advice: &Advice) -> Decision {
        self.still_observe(original);
        self.note_trouble(original);
        self.no_touch.clear();
        self.hidden_foes.clear();
        let mut filtered = Cow::Borrowed(original);
        if original.handy {
            self.watch_rhythm(original);
            self.recall_slow(&mut filtered);
        }
        if !original.monsters.is_empty() {
            let dist = nav::dist_map(original.map.nav(), idx(original.me.pos), &[], &[], true);
            if original.monsters.iter().any(|m| !dist.contains(idx(m.pos))) {
                filtered
                    .to_mut()
                    .monsters
                    .retain(|m| dist.contains(idx(m.pos)));
                let ids: HashSet<_> = filtered.monsters.iter().map(|m| m.ident).collect();
                self.hidden_foes = original
                    .monsters
                    .iter()
                    .filter(|m| {
                        !ids.contains(&m.ident)
                            && m.awake != Some(false)
                            && !m.disguised
                            && m.held != Some(true)
                    })
                    .cloned()
                    .collect();
            }
        }
        let w: &World = &filtered;
        self.unseen_note(w);
        if w.handy {
            if self.depth != Some(w.depth) {
                self.new_level(w);
            }
            if let Some(d) = self.slow_dance(w) {
                self.act_turn = Some(w.turn);
                return d;
            }
        }
        let mut d = self.select(w, advice);
        if d.rule == "fallback"
            && w.amulet
            && let Some(next) = self.return_search(w)
        {
            d = next;
        }
        if let Some(m) = self.unseen_guard_step(w, &d) {
            d = m
        }
        if let Some(m) = self.kit_post(w, &d) {
            d = m
        }
        if Self::late_lift(w)
            && let Some(pot) = self.float_at_door(w, &d)
        {
            d = pot;
        }
        if let Some(m) = self.room_for_amulet(w, &d) {
            d = m
        }
        if let Some(m) = self.step_over_scroll(w, &d) {
            d = m
        }
        if let Some(hit) = self.swing_probe(w, &d) {
            d = hit;
        }
        if w.handy
            && let Some(hit) = self.blow_not_rezap(w, &d)
        {
            d = hit;
        }
        if let Some(q) = self.before_blow(w, &d) {
            d = q;
        }
        // Keep the selected effect, aim and target. Only the inventory
        // letter in this command may change, before recording the action.
        if let Intent::Zap { letter, .. } = &mut d.intent
            && let Some(other) = original
                .extra
                .get("fuller_wand")
                .and_then(|v| v.get(&letter.to_string()))
                .and_then(Value::as_str)
                .and_then(|v| v.chars().next())
        {
            *letter = other;
        }
        if let Intent::Zap {
            letter,
            target: Some(id),
            ..
        } = d.intent
            && w.pack
                .iter()
                .find(|i| i.letter == letter)
                .is_some_and(|i| i.which == Some(k::WS_SLOW_M))
        {
            self.slow_at.insert(id, w.turn);
        }
        self.note_beat(w, &d.intent);
        if w.handy {
            self.note_probe(original, &d);
        }
        self.act_turn = Some(w.turn);
        self.gazed.extend(
            w.monsters
                .iter()
                .filter(|m| {
                    kind(m) == 'M' && m.awake != Some(false) && nav::chebyshev(m.pos, w.me.pos) <= 1
                })
                .map(|m| m.ident),
        );
        if let Some(id) = self.items.pending_thought.take() {
            d.thought = Thought::new(id)
        }
        if matches!(d.intent, Intent::Throw { .. }) {
            self.shot_depth = Some(w.depth)
        }
        if let Intent::Attack { target, .. } = d.intent
            && Self::bow_in_hand(w)
            && let Some(it) = self.melee_weapon(w)
            && !advice.blacklist.contains(&letter_goal("arm", it.letter))
        {
            let m = w.monsters.iter().find(|m| Some(m.ident) == target);
            let p = d
                .thought
                .args
                .get("p")
                .filter(|v| **v != Value::Null)
                .cloned()
                .unwrap_or_else(|| {
                    m.map_or(0, |m| Self::pct(self.duel(w, &[m], false).p_win))
                        .into()
                });
            let th = Thought::new("arm.melee_fight")
                .with("m", m.map_or(Value::from('?'), |m| m.kind.into()))
                .with("p", p);
            d = decision(
                Intent::Wield(it.letter),
                th,
                Some(letter_goal("arm", it.letter)),
                false,
                &d.rule,
            );
        }
        self.kit_after(w, &d);
        d
    }
    /// The rules in their order. `choose!` returns as soon as one has an answer.
    fn select(&mut self, original: &World, advice: &Advice) -> Decision {
        if self.depth != Some(original.depth) {
            self.new_level(original);
        }
        let w = original;
        let mut world = Cow::Borrowed(w);
        let vacated = self.disappearance(&mut world, advice.stage);
        if Self::late_lift(w)
            && advice.stage == 0
            && let Some(view) = self.quiet_contacts(&world)
        {
            world = Cow::Owned(view);
        }
        let mut quiet = HashSet::new();
        if self.alternating_stall(world.me.pos, advice.stage) {
            self.end_flytrap_retreat(&mut world, advice.stage);
        }
        if let Some(id) = self.bypass_stall(&mut world) {
            quiet.insert(id);
        }
        let w = world.as_ref();
        let me = &w.me;
        let here = idx(me.pos);
        let just_amulet = w.amulet && !self.amulet_seen;
        self.amulet_seen |= w.amulet;
        let stage = advice.stage;
        self.stage = stage;
        let mut bl = advice.blacklist.clone();
        self.blacklist.clone_from(&bl);
        self.items_tick(w);
        self.stair_tick(w);
        self.tether.tick(w);
        self.explore_tick(w);
        let mut fzone: HashSet<_> = w
            .monsters
            .iter()
            .filter(|m| kind(m) == 'F')
            .flat_map(|m| routes::around(m.pos))
            .collect();
        fzone.remove(&here);
        let mut blocked = fzone.clone();
        blocked.extend(
            w.monsters
                .iter()
                .filter(|m| m.awake == Some(false) || quiet.contains(&m.ident))
                .map(|m| idx(m.pos)),
        );
        if !self.cross_old_scroll(w, stage) {
            blocked.extend(self.items_avoid_cells(w));
        }
        if let Some(cell) = self.circuit_barrier(w) {
            blocked.insert(cell);
        }
        if let Some(p) = vacated {
            blocked.insert(idx(p));
        }
        let tree = Tree::new(w.map.nav(), here, &routes::list(&blocked), &[], false);
        bl = self.keep_amulet_goal(w, &tree, &bl);
        self.blacklist.clone_from(&bl);
        let food: Vec<_> = w.food_items().collect();
        let hungry = matches!(me.hunger.as_str(), "Hungry" | "Weak" | "Faint");
        let adj: Vec<_> = w
            .monsters
            .iter()
            .filter(|m| nav::can_step(w.map.nav(), me.pos, m.pos))
            .collect();
        let awake: Vec<_> = adj
            .iter()
            .copied()
            .filter(|m| m.awake != Some(false) && !quiet.contains(&m.ident))
            .collect();
        let threats: Vec<_> = w
            .monsters
            .iter()
            .filter(|m| {
                m.awake != Some(false)
                    && m.targets_me != Some(false)
                    && nav::chebyshev(m.pos, me.pos) <= 2
            })
            .collect();
        if w.amulet {
            choose!(self.return_ring_budget(w));
        }
        if w.amulet && !w.handy {
            choose!(self.return_sample(w));
        }
        choose!(self.items_standing(w, &tree));
        choose!(self.stair_escape(w));
        if w.amulet {
            choose!(self.deep_up_leave(w));
        }
        choose!(self.burst_rescue(w, &tree));
        if me.held == Some(true)
            && let Some(&m) = adj.iter().find(|m| kind(m) == 'F')
        {
            if Self::exit_here(w) {
                let p = self.duel(w, &[m], true).p_win;
                if p < self.need(w) {
                    return self.leave_now(
                        w,
                        Some(m),
                        "flee.held_stairs",
                        Value::fields([("p", Self::pct(p).into())]),
                    );
                }
            }
            choose!(self.items_held(w, m));
            let p = self.duel(w, &[m], true).p_win;
            if p < self.need(w) {
                choose!(self.items_rescue(w, &[m], p, true, 2, false));
            }
            return decision(
                Intent::Attack {
                    dir: nav::dir_key(me.pos, m.pos).unwrap(),
                    target: Some(m.ident),
                },
                Thought::new("fight.held"),
                Some(Goal::numbered("mon", m.ident)),
                false,
                "held",
            );
        }
        let delay = hungry && !food.is_empty() && self.defer_meal(w, stage);
        if delay && me.hunger == "Weak" && me.food.lo <= 12. {
            return decision(
                Intent::Search(1),
                Thought::new("nap.delay"),
                Some(Goal::at("rest", me.pos)),
                false,
                "nap",
            );
        }
        if !delay
            && matches!(me.hunger.as_str(), "Weak" | "Faint")
            && let Some(i) = food.first()
        {
            return eat(i);
        }
        choose!(self.unseen_attacked(w, &tree, &awake));
        if me.confused == Some(true) {
            if vacated.is_some_and(|p| nav::chebyshev(me.pos, p) == 1)
                && awake.is_empty()
                && threats.is_empty()
                && w.stairs != Some(me.pos)
            {
                return decision(
                    Intent::Search(1),
                    Thought::new("state.confused"),
                    Some(Goal::at("confused", me.pos)),
                    true,
                    "confused",
                );
            }
            choose!(self.deep_confused(w, &awake));
        }
        let need = self.need(w);
        let inc = self.incoming(w, &tree);
        if self.landed {
            self.landed = false;
            if awake.is_empty() {
                choose!(self.landing(w, &tree, &blocked));
            }
        }
        let hunter = if stage < 2 && w.stairs.is_some_and(|p| tree.path_to(idx(p)).is_some()) {
            self.hunter(w, &tree)
        } else {
            None
        };
        self.hunter_now = hunter.map(|m| m.ident);
        if stage >= 4 {
            self.no_touch = self.walls_never(w)
        }
        if just_amulet {
            choose!(self.deep_up_pickup(w, &tree));
        }
        if w.depth >= 17 && stage < 3 {
            choose!(self.deep_cut_threat(w, &tree, &awake));
        }
        choose!(self.items_rust_guard(w, &tree, &awake));
        if w.amulet_carrier.is_some() {
            choose!(self.deep_carry(w, &tree, stage));
        }
        choose!(self.encounter(w, &tree, &bl, &blocked, &awake, &threats, &inc, need));
        self.peacetime(
            w,
            &tree,
            &bl,
            &blocked,
            &fzone,
            &adj,
            &food,
            hungry && !delay,
            hunter,
            stage,
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_square_vacated_by_polymorph_replaces_the_doubt_about_a_vanished_monster() {
        let mut s = Strategy::new();
        let mut w = World {
            depth: 23,
            turn: 31,
            ..Default::default()
        };
        let p = (3, 2);
        w.me.pos = (3, 3);
        w.monsters.push(Mon {
            ident: 8,
            pos: p,
            visible: false,
            ..Default::default()
        });
        w.extra = Value::fields([("quiet_zap", "mh".into())]);
        assert_eq!(s.disappearance(&mut Cow::Borrowed(&w), 0), None);
        assert_eq!(s.faded, Some((8, p, 34)));
        w.me.confused = Some(true);
        w.extra = Value::fields([("vacated", p.into())]);
        assert_eq!(s.disappearance(&mut Cow::Borrowed(&w), 0), Some(p));
        w.extra = Value::object();
        w.turn += 9;
        assert_eq!(s.disappearance(&mut Cow::Borrowed(&w), 0), Some(p));
        w.turn += 15;
        assert_eq!(s.disappearance(&mut Cow::Borrowed(&w), 0), None);
        assert_eq!(w.monsters.len(), 1);
    }

    #[test]
    fn vacated_contact_is_temporary_and_yields_to_new_evidence() {
        let mut s = Strategy::new();
        let mut w = World {
            depth: 25,
            turn: 200,
            ..Default::default()
        };
        w.me.pos = (6, 8);
        w.me.confused = Some(true);
        let p = (6, 7);
        w.extra = Value::fields([("vacated", p.into())]);
        w.monsters.push(Mon {
            ident: 8,
            pos: p,
            visible: false,
            ..Default::default()
        });
        let mut view = Cow::Borrowed(&w);
        assert_eq!(s.avoid_vacated(&mut view, 0), Some(p));
        assert!(view.monsters.is_empty());
        assert_eq!(w.monsters.len(), 1);
        w.extra = Value::object();
        w.turn += 23;
        assert_eq!(s.avoid_vacated(&mut Cow::Borrowed(&w), 0), Some(p));
        w.turn += 1;
        assert!(s.avoid_vacated(&mut Cow::Borrowed(&w), 0).is_none());
        for j in 0..6 {
            let mut v = w.clone();
            v.extra = Value::fields([("vacated", p.into())]);
            match j {
                0 => v.events.push("hit".into()),
                1 => v.monsters[0].visible = true,
                2 => v.me.hunger = "Weak".into(),
                3 => v.stairs = Some(p),
                4 => v.depth = 16,
                _ => (),
            }
            assert!(
                s.avoid_vacated(&mut Cow::Borrowed(&v), i32::from(j == 5))
                    .is_none()
            );
        }
    }

    /// The hero retreats from a flytrap two squares to the east. A troll stands to the west.
    fn trial() -> (Strategy, World) {
        let mut s = Strategy::new();
        s.flee_from = Some(7);
        s.feared.insert(7, 10);
        let mut w = World::default();
        w.me.pos = (6, 6);
        for (ident, letter) in [(7, 'F'), (8, 'T')] {
            w.monsters.push(Mon {
                ident,
                letter,
                kind: Some(letter),
                pos: (6, 8),
                targets_me: Some(true),
                ..Default::default()
            });
        }
        w.monsters[1].pos = (6, 4);
        (s, w)
    }

    #[test]
    fn an_old_scroll_is_still_stepped_over_after_opening_a_quiet_route() {
        let (mut s, mut w) = trial();
        w.depth = 17;
        w.monsters.clear();
        s.items.dropped_scare.insert(idx((6, 7)));
        assert!(!s.cross_old_scroll(&w, 0));
        assert!(s.cross_old_scroll(&w, 2));
        w.level_turns = 300;
        assert!(s.cross_old_scroll(&w, 0));
        let d = decision(
            Intent::Step('l'),
            Thought::new("search.go"),
            None,
            false,
            "search",
        );
        assert_eq!(
            s.step_over_scroll(&w, &d).unwrap().intent,
            Intent::StepOver('l')
        );
        w.monsters.push(Mon {
            pos: (6, 8),
            ..Default::default()
        });
        assert!(!s.cross_old_scroll(&w, 2));
        w.monsters.clear();
        w.me.pos = (6, 7);
        assert!(!s.cross_old_scroll(&w, 2));
    }

    #[test]
    fn a_monster_that_vanished_after_a_silent_zap_is_ignored_until_new_evidence() {
        let (mut s, mut w) = trial();
        w.me.held = Some(false);
        w.depth = 17;
        w.turn = 70;
        w.monsters[1].pos = (6, 5);
        w.monsters[1].visible = false;
        w.extra = Value::object();
        w.extra.set("quiet_zap", "ah");
        w.depth = 12;
        let mut early = Cow::Borrowed(&w);
        s.discount_vanished(&mut early);
        assert_eq!(early.monsters.len(), 2);
        assert!(s.faded.is_none());
        w.depth = 17;
        let mut copy = Cow::Borrowed(&w);
        s.discount_vanished(&mut copy);
        assert_eq!(copy.monsters.len(), 1);
        assert_eq!(copy.monsters[0].ident, 7);
        assert_eq!(w.monsters.len(), 2);
        w.turn += 1;
        w.extra = Value::object();
        let mut another = Cow::Borrowed(&w);
        s.discount_vanished(&mut another);
        assert_eq!(another.monsters.len(), 1);
        w.extra
            .set("unseen_attack", Value::fields([("turn", w.turn.into())]));
        let mut contact = Cow::Borrowed(&w);
        s.discount_vanished(&mut contact);
        assert_eq!(contact.monsters.len(), 2);
        assert!(s.faded.is_none());
        w.extra = Value::object();
        w.extra.set("quiet_zap", "ah");
        w.monsters[1].visible = true;
        s.discount_vanished(&mut Cow::Borrowed(&w));
        assert!(s.faded.is_none());
        w.monsters[1].visible = false;
        w.amulet = true;
        s.discount_vanished(&mut Cow::Borrowed(&w));
        assert!(s.faded.is_none());
    }

    #[test]
    fn a_motionless_monster_in_the_way_is_passed_without_assuming_it_sleeps() {
        let (mut s, mut w) = trial();
        w.depth = 22;
        w.me.hp = 51;
        w.me.max_hp = 59;
        w.monsters.truncate(1);
        let m = &mut w.monsters[0];
        m.visible = true;
        m.letter = 'J';
        m.kind = Some('J');
        m.targets_me = None;
        m.pos = (6, 7);
        w.extra = Value::fields([("reseen_square", Value::Array(vec![7.into()]))]);
        assert!(s.last_hp.is_none());
        for x in [6, 5, 6, 5, 6, 5] {
            s.alternating_stall((6, x), 0);
            assert!(s.bypass_stall(&mut Cow::Borrowed(&w)).is_none());
        }
        assert_eq!(s.last_hp, Some(51));
        assert_eq!(s.bypass_stall(&mut Cow::Borrowed(&w)), None);
        s.alternating_stall((6, 6), 0);
        for change in 0..9 {
            let mut v = w.clone();
            match change {
                0 => v.monsters[0].awake = Some(true),
                1 => v.monsters[0].visible = false,
                2 => v.monsters[0].pos = (7, 6),
                3 => v.me.hp -= 1,
                4 => v.events.push("miss".into()),
                5 => v.extra = Value::object(),
                6 => v.monsters.push(v.monsters[0].clone()),
                7 => v.depth = 12,
                _ => v.me.halluc = Some(true),
            }
            assert_eq!(s.bypass_stall(&mut Cow::Borrowed(&v)), None);
        }
        let mut view = Cow::Borrowed(&w);
        assert_eq!(s.bypass_stall(&mut view), Some(7));
        assert_eq!(view.monsters[0].awake, None);
        assert_eq!(view.monsters[0].targets_me, Some(false));
        assert_eq!(w.monsters[0].targets_me, None);
        assert_eq!(s.flee_from, None);
        let saved = s.passing;
        let mut next = w.clone();
        next.me.pos = (5, 7);
        next.turn += 1;
        next.extra = Value::object();
        s.alternating_stall(next.me.pos, 0);
        for j in 0..5 {
            s.passing = saved;
            let mut changed = next.clone();
            match j {
                0 => changed.me.hp -= 2,
                1 => changed.monsters[0].pos = (6, 8),
                2 => changed.monsters[0].ident += 1,
                3 => changed.events.push("miss".into()),
                _ => changed.turn += 2,
            }
            assert!(s.bypass_stall(&mut Cow::Borrowed(&changed)).is_none());
            assert!(s.passing.is_none());
        }
        s.passing = saved;
        assert_eq!(s.bypass_stall(&mut Cow::Borrowed(&next)), Some(7));
        assert_eq!(s.passing, saved);
    }

    #[test]
    fn a_longer_circuit_needs_separate_sightings_and_stalled_progress() {
        let (mut s, mut w) = trial();
        w.depth = 22;
        w.me.hp = 60;
        w.me.max_hp = 60;
        w.monsters.truncate(1);
        let m = &mut w.monsters[0];
        m.visible = true;
        m.letter = 'J';
        m.kind = Some('J');
        m.targets_me = None;
        m.pos = (6, 7);
        w.extra = Value::fields([("revisited_edge", Value::Array(vec![7.into()]))]);
        for t in [8, 16, 24] {
            w.turn = t;
            assert_eq!(s.circuit_contact(&w, false), None);
        }
        s.stage = 1;
        w.turn = 32;
        let saved = s.circuit;
        assert_eq!(s.circuit_contact(&w, true), None);
        assert!(s.circuit.is_none());
        for change in 0..6 {
            let mut v = w.clone();
            s.circuit = saved;
            match change {
                0 => v.me.pos = (7, 7),
                1 => v.monsters[0].pos = (7, 6),
                2 => v.turn += 10,
                3 => v.monsters[0].awake = Some(true),
                4 => v.me.confused = Some(true),
                _ => v.events.push("miss".into()),
            }
            assert_eq!(s.circuit_contact(&v, false), None);
        }
        s.circuit = saved;
        s.flytrap_cycle = Some(((6, 5), w.me.pos, 1));
        s.last_hp = Some(60);
        assert_eq!(s.bypass_stall(&mut Cow::Borrowed(&w)), Some(7));
        assert_eq!(s.circuit, None);
        assert_eq!(w.monsters[0].targets_me, None);
        w.me.pos = (6, 5);
        w.monsters.clear();
        w.turn += 3;
        assert_eq!(s.circuit_barrier(&w), Some(idx((6, 7))));
        w.stairs = Some((6, 9));
        assert!(s.circuit_barrier(&w).is_none());
        assert!(s.around.is_none());
        s.around = Some(((6, 7), w.turn + 72));
        w.stairs = None;
        w.me.pos = (6, 6);
        assert!(s.circuit_barrier(&w).is_none());
        assert!(s.around.is_none());
        s.around = Some(((6, 7), w.turn + 72));
        w.me.pos = (6, 4);
        w.turn += 73;
        assert!(s.circuit_barrier(&w).is_none());
    }

    #[test]
    fn a_stall_needs_six_steps_between_two_squares_and_a_guard_alarm() {
        let (mut s, _) = trial();
        for x in [1, 2, 3, 2, 1, 2, 3, 2, 1, 1, 1, 1] {
            assert!(!s.alternating_stall((6, x), 1));
        }
        for x in [2, 1, 2, 1, 2, 1] {
            assert!(!s.alternating_stall((6, x), 0));
        }
        assert!(s.alternating_stall((6, 2), 1));
        s.stage = 1;
        assert!(s.alternating_stall((6, 3), 2));
        assert!(!s.alternating_stall((6, 4), 0));
        assert!(!s.alternating_stall((6, 5), 1));
    }

    #[test]
    fn a_stalled_retreat_from_a_flytrap_ends_but_other_pursuers_still_count() {
        let (mut s, w) = trial();
        let mut view = Cow::Borrowed(&w);
        s.end_flytrap_retreat(&mut view, 1);
        assert_eq!(s.flee_from, None);
        assert!(!s.feared.contains_key(&7));
        assert_eq!(view.monsters[0].targets_me, Some(false));
        assert_eq!(view.monsters[1].targets_me, Some(true));
        assert_eq!(w.monsters[0].targets_me, Some(true));
    }

    #[test]
    fn the_retreat_goes_on_in_contact_when_impaired_or_with_known_stairs() {
        for case in 0..7 {
            let (mut s, mut w) = trial();
            match case {
                0 => w.me.pos = (6, 7),
                1 => w.me.held = Some(true),
                2 => w.me.halluc = Some(true),
                3 => w.stairs = Some((6, 1)),
                4 => w.monsters[0].disguised = true,
                5 => w.monsters[0].kind = Some('T'),
                _ => (),
            }
            let mut view = Cow::Borrowed(&w);
            s.end_flytrap_retreat(&mut view, if case == 6 { 0 } else { 1 });
            assert!(matches!(view, Cow::Borrowed(_)));
            assert_eq!(s.flee_from, Some(7));
        }
    }
}
