//! Status recovery, rest, foraging, exploration and departure.
use super::*;
impl Strategy {
    pub(super) fn peacetime(
        &mut self,
        w: &World,
        tree: &Tree,
        bl: &HashSet<Goal>,
        blocked: &HashSet<usize>,
        fzone: &HashSet<usize>,
        adj: &[&Mon],
        food: &[&PackItem],
        hungry: bool,
        hunter: Option<&Mon>,
        stage: i32,
    ) -> Decision {
        let me = &w.me;
        if me.confused == Some(true) && adj.is_empty() {
            return decision(
                Intent::Search(1),
                Thought::new("state.confused"),
                Some(Goal::at("confused", me.pos)),
                true,
                "confused",
            );
        }
        if me.blind == Some(true) && adj.is_empty() {
            choose!(self.items_blind(w));
            return decision(
                Intent::Search(1),
                Thought::new("state.blind"),
                Some(Goal::at("blind", me.pos)),
                true,
                "blind",
            );
        }
        if me.halluc == Some(true) && adj.is_empty() {
            choose!(self.short_recovery(w));
        }
        if me.halluc == Some(true) && adj.is_empty() && w.stairs.is_none() {
            return decision(
                Intent::Search(1),
                Thought::new("state.halluc"),
                Some(Goal::at("halluc", me.pos)),
                true,
                "halluc",
            );
        }
        if hungry && let Some(it) = food.first() {
            return super::decide::eat(it);
        }
        if hunter.is_none() {
            choose!(self.items_upkeep(w, tree));
        }
        if w.depth >= k::AMULETLEVEL && !w.amulet {
            choose!(self.deep_first(w, tree, bl, blocked, stage, hunter));
        }
        if stage < 2 && hunter.is_none() && adj.is_empty() && !truthy(w.extra.get("unseen_attack"))
        {
            choose!(self.search_arrival(w));
        }
        let clock = self.kit_clock_on(w);
        let starving = hungry && food.is_empty();
        let can_rest =
            !(hunter.is_some() && Some(me.pos) != w.stairs) && !(clock && Some(me.pos) != w.stairs);
        if can_rest {
            choose!(self.rest(w, tree, bl, blocked, stage, starving, hunter.is_some()));
        }
        if hunter.is_some() {
            choose!(self.amulet_on_the_way(w, tree, bl));
        }
        if let Some(stairs) = w.stairs
            && stage < 3
            && !w.map.frontiers().is_empty()
            && tree.path_to(idx(stairs)).is_none()
            && nav::path(
                w.map.nav(),
                idx(me.pos),
                &[idx(stairs)],
                &routes::list(blocked),
                &[],
                Traps::Ok,
            )
            .is_none()
        {
            choose!(self.explore_pick(
                w,
                tree,
                bl,
                blocked,
                "reach",
                None,
                stage,
                fzone,
                Some(stairs)
            ));
        }
        if stage < 2 {
            choose!(self.stair_open_way(w, tree, bl, blocked));
        }
        if w.amulet
            && let Some(stairs) = w.stairs
        {
            if me.pos == stairs {
                return decision(
                    Intent::Ascend,
                    Thought::new("stairs.ascend").with("d", (w.depth - 1).max(0)),
                    Some(Goal::at("up", stairs)),
                    false,
                    "up",
                );
            }
            if let Some(p) = tree.path_to(idx(stairs)).filter(|p| !p.is_empty()) {
                return self.step(
                    w,
                    &p,
                    Thought::new("stairs.go").with("n", p.len()),
                    Some(Goal::at("stairs", stairs)),
                    false,
                    "up",
                );
            }
        }
        let soft = if w.depth >= 17 {
            1_000_000_000
        } else if w.depth <= 12 {
            self.params.level_soft_shallow
        } else {
            self.params.level_soft_turns
        };
        let mut budget = (w.level_turns < soft) && hunter.is_none() && !w.amulet;
        if clock {
            budget = false
        }
        let near = self.params.explore_near;
        if w.stairs.is_none() && w.depth >= self.params.stair_first_depth && !starving {
            if w.handy
                && budget
                && stage == 0
                && adj.is_empty()
                && !w.amulet
                && (13..k::AMULETLEVEL).contains(&w.depth)
                && ![me.levit, me.halluc, me.held].contains(&Some(true))
            {
                choose!(self.pick_up_near(w, tree, bl, blocked));
            }
            choose!(self.find_stairs(w, tree, bl, blocked, stage, fzone));
        }
        let mut got = if (clock || (me.levit == Some(true))) && stage < 2 && !starving {
            self.fetch(w, tree, bl, false, blocked, true)
        } else if stage < 2 && (budget || starving) {
            self.fetch(w, tree, bl, starving, blocked, false)
        } else {
            None
        };
        if got.is_none() && stage == 2 && self.amulet_in_reach(w, tree) {
            got = self.fetch(w, tree, bl, false, blocked, true);
        }
        let explore = stage < 2 && budget && !starving;
        let h = if explore && !(w.depth >= 17) {
            self.hunt(w, tree, bl)
        } else {
            None
        };
        let ice = if explore {
            self.sniper_hunt(w, tree, bl)
        } else {
            None
        };
        let options = [got, h, ice];
        if let Some(d) = options.iter().flatten().find(|d| d.goal == self.commit) {
            return d.clone();
        }
        if let Some(d) = options.into_iter().flatten().next() {
            self.commit.clone_from(&d.goal);
            return d;
        }
        self.commit = None;
        if explore {
            choose!(self.search_items(w, tree, bl, blocked));
        }
        choose!(self.explore_more(w, tree, bl, blocked, stage, budget, starving, fzone, near));
        self.descend(w, tree, stage, bl, starving, budget, blocked, fzone)
    }
    /// What lies a step or two away is taken before the search for the stairs goes on. Later the
    /// hero would have to come back for it, or never does.
    fn pick_up_near(
        &mut self,
        w: &World,
        tree: &Tree,
        bl: &HashSet<Goal>,
        blocked: &HashSet<usize>,
    ) -> Option<Decision> {
        let food = self.room_for_food(w);
        let near = |it: &FloorItem| {
            let cell = idx(it.pos);
            match it.cls {
                '/' | '?' | '!' => matches!(tree.dist_to(cell), Some(1..=2)),
                k::FOOD => {
                    food && !w.map.dropped.contains_key(&cell)
                        && matches!(tree.dist.get(cell), Some(1..=3))
                }
                _ => false,
            }
        };
        if !w.items.iter().any(near)
            || w.monsters.iter().any(|m| {
                m.awake != Some(false) && nav::chebyshev(m.pos, w.me.pos) <= self.params.safe_radius
            })
        {
            return None;
        }
        let (halo, room) = self.sleeper_zones(w);
        let mut choices: Vec<(i32, &FloorItem)> = self
            .items_wants(w, tree)
            .into_values()
            .filter(|(_, it)| near(it))
            .collect();
        if food {
            let meals = w.items.iter().filter(|it| it.cls == k::FOOD && near(it));
            choices.extend(meals.map(|it| (30, it)));
        }
        choices.sort_by_key(|(v, it)| (tree.dist_to(idx(it.pos)), -*v, it.pos));
        for (_, it) in choices {
            let cell = idx(it.pos);
            let goal = Goal::at("item", it.pos);
            if bl.contains(&goal) || self.route_blocked(w, tree, cell) {
                continue;
            }
            let Some(path) = tree.path_to(cell) else {
                continue;
            };
            if path.iter().any(|c| {
                blocked.contains(c)
                    || halo.contains(c)
                    || room.contains(c)
                    || w.mon_at(pos(*c)).is_some()
                    || w.map.trap.contains_key(c)
            }) {
                continue;
            }
            if w.pack_count >= k::MAXPACK {
                return self.items_make_room(w);
            }
            let th = if it.cls == k::FOOD {
                Thought::new("get.food").with("n", path.len())
            } else {
                self.items_fetch_thought(it, path.len())
            };
            return Some(self.step(w, &path, th, Some(goal), false, "fetch"));
        }
        None
    }
    fn find_stairs(
        &mut self,
        w: &World,
        tree: &Tree,
        bl: &HashSet<Goal>,
        blocked: &HashSet<usize>,
        stage: i32,
        fzone: &HashSet<usize>,
    ) -> Option<Decision> {
        offer!(self.explore_map_scroll(w, tree));
        offer!(self.explore_trapdoor(w, blocked));
        self.explore_pick(w, tree, bl, blocked, "stairs", None, stage, fzone, None)
    }
    fn explore_more(
        &mut self,
        w: &World,
        tree: &Tree,
        bl: &HashSet<Goal>,
        blocked: &HashSet<usize>,
        stage: i32,
        budget: bool,
        starving: bool,
        fzone: &HashSet<usize>,
        near: i32,
    ) -> Option<Decision> {
        if w.stairs.is_none() {
            offer!(self.find_stairs(w, tree, bl, blocked, stage, fzone));
            offer!(self.relocate_unseen(w, tree, bl));
            return self.explore_search(w, tree, bl, blocked, stage, "stairs", 0.);
        }
        if w.depth >= k::AMULETLEVEL
            && !w.amulet
            && stage < 2
            && !starving
            && !w.items.iter().any(|i| i.cls == k::AMULET)
        {
            offer!(self.explore_pick(w, tree, bl, blocked, "amulet", None, stage, fzone, None));
            if !self.explore_amulet_searched() {
                offer!(self.explore_search(w, tree, bl, blocked, stage, "amulet", 0.6));
                self.explore_amulet_done();
            }
        }
        if stage >= 2 || w.amulet || starving || !budget {
            return None;
        }
        if w.depth <= 12 {
            let action = self.explore_pick(
                w,
                tree,
                bl,
                blocked,
                "budget",
                None,
                0,
                &HashSet::new(),
                None,
            );
            return action;
        }
        if w.depth <= 16 {
            if near == 0 && self.params.explore_near > 0 {
                return None;
            }
            let action = self.explore_pick(
                w,
                tree,
                bl,
                blocked,
                "near",
                Some(near),
                0,
                &HashSet::new(),
                None,
            );
            return action;
        }
        None
    }
    fn rest(
        &mut self,
        w: &World,
        tree: &Tree,
        bl: &HashSet<Goal>,
        blocked: &HashSet<usize>,
        stage: i32,
        starving: bool,
        hunted: bool,
    ) -> Option<Decision> {
        let me = &w.me;
        if starving || me.max_hp <= 0 || self.unseen_flame_recent(w) {
            self.resting = false;
            return None;
        }
        let ratio = f64::from(me.hp) / f64::from(me.max_hp);
        if ratio < self.params.rest_below {
            self.resting = true
        }
        if self.resting && ratio >= self.params.rest_until {
            self.resting = false
        }
        if !self.resting || (stage >= 2 && ratio >= 0.3) {
            return None;
        }
        let close: Vec<_> = w
            .monsters
            .iter()
            .filter(|m| {
                m.awake != Some(false)
                    && tree.dist_to(idx(m.pos)).unwrap_or(99) <= self.params.safe_radius
            })
            .collect();
        if close.iter().any(|m| m.targets_me != Some(false)) {
            return None;
        }
        if self.restspot_skip(w, stage, ratio, hunted) {
            return None;
        }
        if self.press_on(w, stage, ratio, hunted) {
            return None;
        }
        if w.amulet
            && w.stairs.is_some()
            && w.stairs != Some(me.pos)
            && ratio >= self.params.rest_when_cut_off
        {
            return None;
        }
        if w.depth >= 22
            && let Some(cap) = self.deep_rest_cap(w, tree, ratio)
        {
            match cap {
                deep::RestCap::Skip => return None,
                deep::RestCap::Go(d) => return Some(d),
                deep::RestCap::Rest => {}
            }
        }
        offer!(self.rest_away(w, tree));
        offer!(self.stair_rest_spot(w, tree));
        offer!(self.restspot_go(w, tree, bl, blocked, stage, ratio, hunted));
        let n = if close.is_empty() {
            self.chunk(w, self.params.rest_chunk)
        } else {
            1
        };
        let id = if w.stairs == Some(me.pos) {
            "rest.search_stairs"
        } else {
            "rest.search"
        };
        Some(decision(
            Intent::Search(n),
            Thought::new(id).with("hp", me.hp).with("max", me.max_hp),
            Some(Goal::at("rest", me.pos)),
            false,
            "rest",
        ))
    }
    fn rest_away(&mut self, w: &World, tree: &Tree) -> Option<Decision> {
        let me = &w.me;
        let need = self.need(w);
        let stealth = self.kit_wearing_stealth(w);
        if !stealth
            && let Some(m) = w.monsters.iter().find(|m| {
                m.awake == Some(false)
                    && m.held != Some(true)
                    && !m.disguised
                    && self.deep_mean(m)
                    && nav::chebyshev(m.pos, me.pos) <= 1
                    && self.duel(w, &[m], true).p_win < need
            })
            && let Some(c) = self.away_cell(w)
        {
            return Some(self.step(
                w,
                &[c],
                Thought::new("rest.away").with("m", m.kind),
                Some(Goal::at("rest", me.pos)),
                false,
                "rest",
            ));
        }
        let stairs = w.stairs?;
        if w.depth < self.params.rest_away_depth || me.levit == Some(true) || me.pos == stairs {
            return None;
        }
        let path = tree.path_to(idx(stairs)).filter(|p| !p.is_empty())?;
        // The way there would heal him before he arrives, and then he would turn back.
        if w.walks_to_heal
            && (me.max_hp - me.hp) as f32 <= super::heal::healing(w) * path.len() as f32
        {
            return None;
        }
        let (halo, room) = self.sleeper_zones(w);
        let Some(&bad) = path.iter().find(|c| halo.contains(c) || room.contains(c)) else {
            let goal = Goal::at("rest", stairs);
            let prog = self.closer(&goal, path.len() as i32);
            return Some(self.step(
                w,
                &path,
                Thought::new("rest.go_stairs").with("n", path.len()),
                Some(goal),
                prog,
                "rest",
            ));
        };
        let sleeper = w
            .monsters
            .iter()
            .filter(|m| m.awake == Some(false))
            .min_by_key(|m| (nav::chebyshev(m.pos, pos(bad)), m.ident));
        let n = if self.busy(w) {
            1
        } else {
            self.chunk(w, self.params.rest_chunk)
        };
        Some(decision(
            Intent::Search(n),
            Thought::new("rest.first")
                .with("m", sleeper.map_or(Value::from('?'), |m| m.kind.into()))
                .with("hp", me.hp)
                .with("max", me.max_hp),
            Some(Goal::at("rest", me.pos)),
            false,
            "rest",
        ))
    }
    pub(super) fn busy(&self, w: &World) -> bool {
        w.monsters.iter().any(|m| {
            m.awake != Some(false) && nav::chebyshev(m.pos, w.me.pos) <= self.params.safe_radius
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ai::cognition::map::{LevelMap, SearchOptions};
    use std::rc::Rc;

    /// Level 6 with the stairs unknown. The hero is hurt and stands in a long explored passage,
    /// away from its dead end at (9,60), which the search plan ranks first.
    fn passage(hero: Pos, hp: i32) -> World {
        let mut m = LevelMap::new();
        m.depth = 6;
        for x in 31..=60 {
            let i = idx((9, x));
            m.known[i] = 1;
            m.ground[i] = '#';
            m.pch[i] = '#';
            m.walk[i] = 1;
            m.stepok[i] = 1;
            m.stood[i] = 1;
        }
        for x in 30..=61 {
            for y in 8..=10 {
                m.near_stood[idx((y, x))] = 1;
            }
        }
        m.here = Some(idx(hero));
        let mut w = World::default();
        w.depth = 6;
        w.me.pos = hero;
        w.me.hp = hp;
        w.me.max_hp = 20;
        w.me.lvl = 3;
        w.map = Rc::new(m);
        w
    }

    fn rest_as(w: &World, hunted: bool) -> Option<Decision> {
        let blocked: HashSet<usize> = w
            .monsters
            .iter()
            .filter(|m| m.awake == Some(false))
            .map(|m| idx(m.pos))
            .collect();
        let tree = Tree::new(
            w.map.nav(),
            idx(w.me.pos),
            &routes::list(&blocked),
            &[],
            false,
        );
        Strategy::new().rest(w, &tree, &HashSet::new(), &blocked, 0, false, hunted)
    }

    fn rests_in_place(d: Option<Decision>) -> bool {
        matches!(d.map(|d| d.intent), Some(Intent::Search(_)))
    }

    fn bat_near(w: &mut World) {
        w.monsters.push(Mon {
            ident: 1,
            letter: 'B',
            pos: (9, 50),
            visible: true,
            awake: Some(true),
            targets_me: Some(false),
            ..Mon::default()
        });
    }

    #[test]
    fn a_teleport_scroll_is_read_only_when_no_unexplored_place_can_be_reached() {
        let mut w = passage((9, 50), 20);
        w.depth = 17;
        w.pack.push(PackItem {
            letter: 'b',
            cls: '?',
            which: Some(k::S_TELEP),
            known: Some(true),
            count: 1,
            ..Default::default()
        });
        let ask = |w: &World| {
            let t = Tree::new(w.map.nav(), idx(w.me.pos), &[], &[], false);
            Strategy::new()
                .relocate_unseen(w, &t, &HashSet::new())
                .map(|d| d.intent)
        };
        assert_eq!(ask(&w), Some(Intent::Read('b')));
        w.amulet = true;
        assert_eq!(ask(&w), Some(Intent::Read('b')));
        w.pack[0].known = Some(false);
        assert!(ask(&w).is_none());
        w.pack[0].known = Some(true);
        w.stairs = Some((9, 60));
        assert!(ask(&w).is_none());
        w.stairs = None;
        bat_near(&mut w);
        assert!(ask(&w).is_none());
        w.monsters.clear();
        let m = Rc::make_mut(&mut w.map);
        m.stood[idx((9, 60))] = 0;
        m.ground[idx((9, 60))] = '+';
        m.version += 1;
        assert!(ask(&w).is_none());
    }

    #[test]
    fn a_few_missing_points_are_not_worth_the_way_back_to_the_stairs() {
        // Level 11 heals 5 points in six quiet turns: fifteen steps bring back twelve.
        for (hp, heals_on_the_way) in [(17, true), (5, false)] {
            let mut w = passage((9, 45), hp);
            w.depth = 20;
            w.me.lvl = 11;
            w.stairs = Some((9, 60));
            for walks_to_heal in [false, true] {
                w.walks_to_heal = walks_to_heal;
                let t = Tree::new(w.map.nav(), idx(w.me.pos), &[], &[], false);
                let goes = Strategy::new().rest_away(&w, &t).is_some();
                assert_eq!(goes, !(walks_to_heal && heals_on_the_way), "{hp}");
            }
        }
    }

    #[test]
    fn plan_ranks_the_eastern_dead_end_first() {
        let w = passage((9, 45), 10);
        let plan = w.map.search_plan(w.me.pos, &[], &SearchOptions::default());
        assert_eq!(plan.first().map(|c| c.spot), Some((9, 60)));
    }

    #[test]
    fn hurt_hero_walks_to_the_dead_end_to_rest() {
        let w = passage((9, 45), 10);
        let d = rest_as(&w, false).expect("a step toward the dead end");
        assert_eq!(d.intent, Intent::Step('l'));
        assert_eq!(d.goal, Some(Goal::at("rest", (9, 60))));
        assert_eq!(d.thought.id, "search.rest_spot");
        assert_eq!(d.rule, "rest");
    }

    #[test]
    fn on_the_spot_the_hero_rests_there() {
        assert!(rests_in_place(rest_as(&passage((9, 60), 10), false)));
    }

    #[test]
    fn low_hit_points_keep_the_walk_short() {
        // below a third of the hit points the walk is at most six steps
        assert!(rests_in_place(rest_as(&passage((9, 45), 5), false)));
        let d = rest_as(&passage((9, 55), 5), false).unwrap();
        assert_eq!(d.intent, Intent::Step('l'));
    }

    #[test]
    fn a_hero_with_a_new_door_close_by_rests_there_instead_of_walking_far() {
        let mut w = passage((9, 45), 10);
        w.depth = 13;
        let m = Rc::make_mut(&mut w.map);
        m.depth = 13;
        let door = idx((9, 42));
        m.stood[door] = 0;
        m.ground[door] = '+';
        m.pch[door] = '+';
        let act = |w: &World, hunted: bool| rest_as(w, hunted).unwrap().intent;
        assert_eq!(act(&w, false), Intent::Search(1));
        w.me.pos = (9, 43);
        Rc::make_mut(&mut w.map).here = Some(idx(w.me.pos));
        assert_eq!(act(&w, false), Intent::Search(1));
        // Otherwise he walks to the dead end: with a pursuer, on a higher level, in a bear trap
        // or when the stairs are known to the map.
        assert_eq!(act(&w, true), Intent::Step('l'));
        w.depth = 10;
        assert_eq!(act(&w, false), Intent::Step('l'));
        w.depth = 13;
        w.me.stuck_trap = Some(1);
        assert_eq!(act(&w, false), Intent::Step('l'));
        w.me.stuck_trap = Some(0);
        Rc::make_mut(&mut w.map).stairs_known = true;
        assert_eq!(act(&w, false), Intent::Step('l'));
    }

    #[test]
    fn nearly_healed_hero_does_not_rest_when_calm() {
        assert!(rest_as(&passage((9, 45), 19), false).is_none());
        // below nine tenths, with a monster near, a pursuer or known stairs he rests
        assert!(rest_as(&passage((9, 45), 17), false).is_some());
        let mut w = passage((9, 45), 19);
        bat_near(&mut w);
        assert!(rest_as(&w, false).is_some());
        assert!(rest_as(&passage((9, 45), 19), true).is_some());
        let mut w = passage((9, 45), 19);
        w.stairs = Some((3, 3));
        assert!(rest_as(&w, false).is_some());
    }

    #[test]
    fn known_stairs_or_a_monster_near_keep_the_rest_in_place() {
        let mut w = passage((9, 45), 10);
        w.stairs = Some((3, 3));
        assert!(rests_in_place(rest_as(&w, false)));
        let mut w = passage((9, 45), 10);
        bat_near(&mut w);
        assert!(rests_in_place(rest_as(&w, false)));
    }

    #[test]
    fn the_walk_keeps_out_of_a_sleeping_trolls_halo() {
        let mut w = passage((9, 45), 10);
        w.monsters.push(Mon {
            ident: 2,
            letter: 'T',
            kind: Some('T'),
            pos: (8, 52),
            visible: true,
            awake: Some(false),
            ..Mon::default()
        });
        let d = rest_as(&w, false).expect("a rest");
        assert_ne!(d.intent, Intent::Step('l'));
        assert_ne!(d.goal, Some(Goal::at("rest", (9, 60))));
    }

    /// Level 2 with the stairs known, but not reachable by this passage, and a mace in hand.
    fn shallow(hp: i32) -> World {
        let mut w = passage((9, 45), hp);
        Rc::get_mut(&mut w.map).unwrap().depth = 2;
        w.depth = 2;
        w.stairs = Some((3, 3));
        w.me.strength = 16;
        w.me.max_str = 16;
        w.me.ac = 6;
        w.me.w_dmg = "2x4".into();
        w.me.w_hplus = 1;
        w.me.w_dplus = 1;
        w
    }

    #[test]
    fn on_a_shallow_level_a_hero_who_is_well_enough_goes_on_without_resting() {
        assert!(rest_as(&shallow(12), false).is_none());
        assert!(rests_in_place(rest_as(&shallow(11), false)));
        assert!(rests_in_place(rest_as(&shallow(12), true)));
    }

    /// Nothing is adjacent: he drinks another unknown potion while he has one, otherwise he
    /// waits where he stands.
    #[test]
    fn blind_on_the_stairs_waits_instead_of_descending() {
        let mut w = shallow(20);
        w.stairs = Some(w.me.pos);
        w.me.blind = Some(true);
        let mut p = Strategy::new();
        let tree = Tree::new(w.map.nav(), idx(w.me.pos), &[], &[], false);
        let none = HashSet::new();
        let d = p.peacetime(
            &w,
            &tree,
            &HashSet::new(),
            &none,
            &none,
            &[],
            &[],
            false,
            None,
            0,
        );
        assert_eq!(d.intent, Intent::Search(1));
        assert_eq!(d.thought.id, "state.blind");
        w.pack.push(PackItem {
            letter: 'e',
            cls: '!',
            name: "potion".into(),
            count: 1,
            ..PackItem::default()
        });
        let d = p.peacetime(
            &w,
            &tree,
            &HashSet::new(),
            &none,
            &none,
            &[],
            &[],
            false,
            None,
            0,
        );
        assert_eq!(d.intent, Intent::Quaff('e'));
    }

    #[test]
    fn blind_on_the_stairs_he_leaves_when_something_unseen_attacks() {
        let mut w = shallow(20);
        w.stairs = Some(w.me.pos);
        w.me.blind = Some(true);
        w.extra = Value::fields([(
            "unseen_attack",
            Value::fields([("turn", w.turn.into()), ("n", 1.into())]),
        )]);
        let tree = Tree::new(w.map.nav(), idx(w.me.pos), &[], &[], false);
        let go = |w: &World| {
            Strategy::new()
                .unseen_attacked(w, &tree, &[])
                .unwrap()
                .intent
        };
        assert_eq!(go(&w), Intent::Descend);
        w.amulet = true;
        assert_eq!(go(&w), Intent::Ascend);
    }
}
