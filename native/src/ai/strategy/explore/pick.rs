//! Which unexplored place to go to next.
use super::*;

impl Strategy {
    // "mon" means the terrain under a monster was never seen. Merely
    // walking up to a stationary J or W to check it can start a fight.
    // Defer the observation while searching for other exits. Keep the
    // underlying map, combat choices and the stall recovery intact.
    fn defer_occupied(&mut self, w: &World, fr: &mut Vec<Frontier>, stage: i32) {
        if stage != 0
            || !w.amulet
            || w.depth < 17
            || w.stairs.is_some()
            || w.map.stairs_known
            || matches!(w.me.hunger.as_str(), "Weak" | "Faint")
            || [w.me.held, w.me.blind, w.me.halluc, w.me.confused].contains(&Some(true))
            || w.me.stuck_trap.unwrap_or(0) > 0
            || w.me.frozen.unwrap_or(0) > 0
            || w.events
                .iter()
                .any(|e| matches!(e.as_str(), "hit" | "miss" | "gaze" | "killed"))
            || truth(w.extra.get("unseen_attack"))
            || w.monsters.iter().any(|m| {
                nav::chebyshev(m.pos, w.me.pos) <= 4
                    && (m.awake == Some(true) || m.targets_me == Some(true))
            })
        {
            return;
        }
        let Some(level) = &mut self.explore.lv else {
            return;
        };
        fr.retain(|&(c, kind, _)| {
            if kind != "mon" || w.map.known[c] != 0 || w.map.stood[c] != 0 {
                return true;
            }
            // Remember an unresolved square only for this floor, so a
            // step back into darkness does not cause an immediate U-turn.
            let key = format!("deferred_{c}");
            if let Some(m) = w.monsters.iter().find(|m| m.visible && idx(m.pos) == c) {
                let quiet = !m.disguised && m.awake != Some(true) && m.targets_me != Some(true);
                let adjacent = nav::chebyshev(m.pos, w.me.pos) == 1;
                let on_return = quiet && matches!(m.kind, Some('J' | 'W'));
                if !on_return || adjacent {
                    level.set(key.clone(), on_return);
                }
            }
            !truth(level.get(&key))
        });
    }

    /// Compare a search with the cost of retracing the path we chose.
    /// Count only visited squares before the first new one. The stairs
    /// might turn up elsewhere, so count the outward journey only.
    fn search_before_retrace(&mut self, w: &World, path: &[usize]) -> Option<Decision> {
        let m = &w.map;
        let me = &w.me;
        let here = idx(me.pos);
        if (w.amulet || !(13..k::AMULETLEVEL).contains(&w.depth))
            || w.stairs.is_some()
            || m.stairs_known
            || !matches!(m.ground[here], '#' | '+')
            || m.stood[here] == 0
            || [me.blind, me.halluc, me.confused, me.held, me.hasted].contains(&Some(true))
            || me.frozen.unwrap_or(0) > 0
            || me.stuck_trap.unwrap_or(0) > 0
            || !me.hunger.is_empty()
            || self.hunter_now.is_some()
            || self.unseen_flame_recent(w)
            || truth(w.extra.get("unseen_attack"))
            || w.monsters.iter().any(|mon| {
                let d = nav::chebyshev(mon.pos, me.pos);
                d <= 1 || (d <= self.params.safe_radius && mon.awake != Some(false))
            })
        {
            return None;
        }
        let walk = path.iter().take_while(|&&j| m.stood[j] != 0).count();
        if walk <= 3
            || m.items.contains_key(path.last()?)
            || (m.ground[here] == '#' && nav::moves(m.nav(), here, None).len() > 1)
        {
            return None;
        }
        let c = m
            .candidates()
            .into_iter()
            .find(|c| c.spot == here && matches!(c.kind, 'A' | 'B'))?;
        let done = c.cover.iter().map(|&j| i32::from(m.searched[j])).min()?;
        // The public map gives a prior, not a guarantee. For a likely
        // passage use 1/3, for a wall at a dead end use 1/5. Discount by
        // previous misses, including searches from neighbouring positions.
        let chance: f64 = if c.kind == 'A' && c.conf >= 1. {
            0.2
        } else {
            1. / 3.
        };
        let prior = c.conf.min(0.95);
        let mut limit = done;
        while limit < c.limit {
            let residual = prior * (1. - chance).powi(limit);
            if (walk as f64) * chance * residual <= 1. - prior + residual {
                break;
            }
            limit += 1;
        }
        if limit == done {
            return None;
        }
        let count = self
            .chunk(w, self.params.search_chunk)
            .max(1)
            .min(limit - done);
        Some(self.search_on_the_spot(w, c.kind, done, count))
    }

    pub fn explore_pick(
        &mut self,
        w: &World,
        tree: &Tree,
        bl: &HashSet<Goal>,
        blocked: &HashSet<usize>,
        why: &str,
        near_stairs: Option<i32>,
        stage: i32,
        fzone: &HashSet<usize>,
        toward: Option<Pos>,
    ) -> Option<Decision> {
        let mut fr = w.map.frontiers();
        if why == "stairs" && toward.is_none() && fr.iter().any(|x| x.1 == "mon") {
            self.defer_occupied(w, &mut fr, stage);
        }
        if (w.amulet || w.depth >= 17)
            && stage == 0
            && w.me.confused != Some(true)
            && w.me.held != Some(true)
            && let Some(d) = self.survey_light(w, why, &fr)
        {
            return Some(d);
        }
        if fr.is_empty() {
            return None;
        }
        let here = idx(w.me.pos);
        let (halo, room) = self.sleeper_zones(w);
        let mut avoid: HashSet<_> = halo.union(&room).copied().collect();
        avoid.remove(&here);
        let mut walls = blocked.clone();
        walls.extend(&avoid);
        let wall_vec = walls.iter().copied().collect::<Vec<_>>();
        let safe;
        let mut t = if avoid.is_empty() {
            tree
        } else {
            safe = Tree::new(w.map.nav(), here, &wall_vec, &[], false);
            &safe
        };
        let my_slot = ".%^+".contains(w.map.pch[here]).then(|| slot_of(w.me.pos));
        let smap = if why == "near" {
            w.stairs
                .map(|p| nav::dist_map(w.map.nav(), idx(p), &[], &[], true))
        } else {
            None
        };
        // Among the frontiers of the hero's own room at the same distance, go first to
        // the one that shows the most cells still worth seeing.
        let sweep = (w.depth >= self.params.sweep_depth).then(|| w.map.sweep());
        let gather = |tr: &Tree| {
            let mut out = vec![];
            for &(cell, kind, slot) in &fr {
                if cell == here || bl.contains(&Goal::numbered("explore", cell as i32)) {
                    continue;
                }
                let Some(d) = tr.dist_to(cell) else {
                    continue;
                };
                if let Some(dm) = &smap {
                    let back = dm.get(cell).copied();
                    let limit = near_stairs.unwrap_or(0);
                    if back.is_none_or(|n| d + n - dm.get(here).copied().unwrap_or(0) > limit) {
                        continue;
                    }
                }
                let (pri, cost) = if let Some(target) = toward {
                    (1, 2 * d + nav::chebyshev(pos(cell), target))
                } else {
                    (i32::from(kind != "room" || Some(slot) != my_slot), 2 * d)
                };
                let gain = match &sweep {
                    Some(s) if pri == 0 && toward.is_none() => {
                        let (a, b) = s.counts(&w.map, cell);
                        -(10 * a + 6 * b)
                    }
                    _ => 0,
                };
                if !known_trap(w, cell) {
                    out.push((pri, cost, gain, cell, kind));
                }
            }
            out
        };
        let mut cand = gather(t);
        let over;
        if cand.is_empty() {
            over = Tree::new(w.map.nav(), here, &wall_vec, &[], true);
            cand = gather(&over);
            if !cand.is_empty() {
                t = &over;
            }
        }
        let Some((_, _, _, cell, kind)) = cand.iter().copied().min() else {
            if matches!(why, "stairs" | "reach") {
                return self.explore_blocked(w, tree, &fr, bl, stage, fzone);
            }
            return None;
        };
        let p = t.path_to(cell).filter(|p| !p.is_empty())?;
        let n = p.len();
        if why == "stairs"
            && stage == 0
            && toward.is_none()
            && !bl.contains(&Goal::at("search", w.me.pos))
            && let Some(d) = self.search_before_retrace(w, &p)
        {
            return Some(d);
        }
        if why == "near"
            && !w.amulet
            && (13..=16).contains(&w.depth)
            && w.stairs.is_some_and(|s| tree.dist_to(idx(s)).is_some())
            && ![
                w.me.levit,
                w.me.blind,
                w.me.confused,
                w.me.halluc,
                w.me.held,
            ]
            .contains(&Some(true))
        {
            return None;
        }
        let tid = match why {
            "stairs" if w.depth >= self.params.stair_first_depth && kind != "mon" => {
                "explore.stairs"
            }
            "amulet" => "explore.amulet",
            "reach" => "explore.reach",
            _ => match kind {
                "door" => "explore.door",
                "passage" | "item" => "explore.passage",
                "room" => "explore.dark",
                "mon" => "explore.monster",
                _ => unreachable!(),
            },
        };
        let g = Goal::numbered("explore", cell as i32);
        let progress = self.closer(&g, n as i32);
        let th = self.trap_note(w, &p, Thought::new(tid).with("n", n));
        Some(self.step(w, &p, th, Some(g), progress, "explore"))
    }
    fn explore_blocked(
        &mut self,
        w: &World,
        tree: &Tree,
        fr: &[Frontier],
        bl: &HashSet<Goal>,
        stage: i32,
        fzone: &HashSet<usize>,
    ) -> Option<Decision> {
        let here = idx(w.me.pos);
        let dm = nav::dist_map(w.map.nav(), here, &[], &[], true);
        let mut order: Vec<_> = fr
            .iter()
            .filter(|&&(c, _, _)| !known_trap(w, c))
            .filter_map(|&(c, _, _)| {
                dm.get(c)
                    .filter(|_| c != here && !bl.contains(&Goal::numbered("explore", c as i32)))
                    .map(|&n| (n, c))
            })
            .collect();
        order.sort_unstable();
        for (_, c) in order.into_iter().take(6) {
            if let Some(m) = self.blocker_on_way(w, c, fzone) {
                return self.blocker(w, tree, &m, stage);
            }
        }
        None
    }
}

/// A cell the hero knows to be a trap, kept out of the exploration targets.
fn known_trap(w: &World, cell: usize) -> bool {
    w.map.known_trap(cell) || w.map.ground[cell] == '^'
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::ai::cognition::map::LevelMap;
    use std::rc::Rc;

    const HERO: Pos = (10, 20);
    const TRAP: Pos = (10, 22);
    const DOOR: Pos = (9, 20);

    /// One exploration decision for the given reason, by `s` or by a fresh player.
    fn pick_with(s: &mut Strategy, w: &World, why: &str) -> Option<Decision> {
        let tree = Tree::new(w.map.nav(), idx(w.me.pos), &[], &[], false);
        s.explore_pick(
            w,
            &tree,
            &HashSet::new(),
            &HashSet::new(),
            why,
            Some(30),
            0,
            &HashSet::new(),
            None,
        )
    }

    fn pick(w: &World, why: &str) -> Option<Decision> {
        pick_with(&mut Strategy::new(), w, why)
    }

    // The only frontier is an unvisited door. The path to it starts
    // with a variable length of corridor that we have already walked.
    fn return_trip(stood: i32) -> World {
        let mut m = LevelMap::new();
        m.depth = 17;
        m.here = Some(idx(HERO));
        for x in 20..=29 {
            let cell = idx((10, x));
            m.known[cell] = 1;
            m.ground[cell] = if x == 29 { '+' } else { '#' };
            m.pch[cell] = m.ground[cell];
            m.stepok[cell] = 1;
            m.walk[cell] = 1;
            m.stood[cell] = u8::from(x <= 20 + stood);
        }
        for y in 9..=11 {
            for x in 19..=30 {
                m.near_stood[idx((y, x))] = 1;
            }
        }
        let mut w = World {
            depth: 17,
            map: Rc::new(m),
            ..World::default()
        };
        w.me.pos = HERO;
        w.me.hp = 50;
        w.me.max_hp = 50;
        w
    }

    #[test]
    fn on_the_way_up_the_square_under_a_quiet_monster_is_left_for_later() {
        use crate::ai::model::Mon;
        let mut w = return_trip(0);
        w.amulet = true;
        let p = (10, 21);
        let c = idx(p);
        Rc::make_mut(&mut w.map).known[c] = 0;
        let mut s = Strategy::new();
        s.explore_new_level(&w);
        let check = |s: &mut Strategy, w: &World, stage| {
            let mut fr = vec![(c, "mon", 0), (idx(DOOR), "door", 0)];
            s.defer_occupied(w, &mut fr, stage);
            assert_eq!(fr.last().unwrap().1, "door");
            fr.len() == 1
        };
        assert!(!check(&mut s, &w, 0));
        w.monsters.push(Mon {
            pos: p,
            kind: Some('J'),
            visible: true,
            ..Default::default()
        });
        // Any one of these changes keeps the square among the targets.
        for v in 0..8 {
            let mut a = w.clone();
            match v {
                0 => a.amulet = false,
                1 => a.stairs = Some(DOOR),
                2 => a.me.halluc = Some(true),
                3 => a.monsters[0].awake = Some(true),
                4 => a.monsters[0].kind = Some('G'),
                5 => a.monsters[0].targets_me = Some(true),
                6 => a.me.hunger = "Weak".into(),
                _ => Rc::make_mut(&mut a.map).known[c] = 1,
            }
            assert!(!check(&mut s, &a, 0));
        }
        assert!(check(&mut s, &w, 0));
        // Out of sight the square stays deferred, until the player is stuck or changes level.
        w.monsters.clear();
        assert!(check(&mut s, &w, 0));
        assert!(!check(&mut s, &w, 1));
        s.explore_new_level(&w);
        assert!(!check(&mut s, &w, 0));
    }

    #[test]
    fn a_dead_end_is_searched_before_paying_for_a_long_walk_back() {
        let mut w = return_trip(8);
        let go = |w: &World| pick(w, "stairs").unwrap().intent;
        assert!(matches!(go(&w), Intent::Search(1..)));
        assert_eq!(go(&return_trip(1)), Intent::Step('l'));
        assert_eq!(pick(&w, "budget").unwrap().intent, Intent::Step('l'));
        w.me.halluc = Some(true);
        assert_eq!(go(&w), Intent::Step('l'));
        w.me.halluc = Some(false);
        w.depth = 12;
        assert_eq!(go(&w), Intent::Step('l'));
        w.depth = 17;
        w.amulet = true;
        assert_eq!(go(&w), Intent::Step('l'));
        w.amulet = false;
        w.stairs = Some((10, 28));
        assert_eq!(go(&w), Intent::Step('l'));
        w.stairs = None;
        // Enough searches without a find: stop and walk.
        Rc::make_mut(&mut w.map).credit_neighbours(HERO, 12);
        assert_eq!(go(&w), Intent::Step('l'));
    }

    #[test]
    fn on_levels_13_to_16_reachable_stairs_end_the_optional_exploration() {
        let mut w = room(true);
        w.stairs = Some(HERO);
        for depth in 12..=17 {
            w.depth = depth;
            assert_eq!(
                pick(&w, "near").is_none(),
                (13..=16).contains(&depth),
                "level {depth}"
            );
        }
        w.depth = 14;
        assert!(pick(&w, "budget").is_some());
        // A levitating hero cannot take the stairs yet, so he goes on exploring.
        w.me.levit = Some(true);
        assert!(pick(&w, "near").is_some());
        w.me.levit = None;
        w.amulet = true;
        assert!(pick(&w, "near").is_some());
        w.amulet = false;
        w.stairs = None;
        assert!(pick(&w, "stairs").is_some());
    }

    /// A walled strip of dark room with the hero two cells from a known teleport trap. The
    /// trap's east neighbour is unseen, so the trap counts as a frontier. With `door`, an
    /// unvisited door in the north wall is the only other target.
    fn room(door: bool) -> World {
        let mut m = LevelMap::new();
        m.depth = 9;
        let mut put = |p: Pos, ch: char| {
            let i = idx(p);
            m.known[i] = 1;
            m.ground[i] = ch;
            m.pch[i] = ch;
            let open = ".^+".contains(ch);
            m.walk[i] = u8::from(open);
            m.stepok[i] = u8::from(open);
        };
        for x in 19..=23 {
            put((9, x), if door && (9, x) == DOOR { '+' } else { '-' });
            put((11, x), '-');
        }
        put((10, 19), '|');
        put(HERO, '.');
        put((10, 21), '.');
        put(TRAP, '^');
        m.set_trap(idx(TRAP), Some(4));
        m.stood[idx(HERO)] = 1;
        for y in 9..=11 {
            for x in 19..=21 {
                m.near_stood[idx((y, x))] = 1;
            }
        }
        m.here = Some(idx(HERO));
        let mut w = World::default();
        w.depth = 9;
        w.me.pos = HERO;
        w.me.hp = 20;
        w.me.max_hp = 20;
        w.map = Rc::new(m);
        w
    }

    fn target(d: &Option<Decision>) -> Option<Goal> {
        d.as_ref().and_then(|d| d.goal.clone())
    }

    #[test]
    fn a_known_trap_is_not_an_exploration_target() {
        let d = pick(&room(true), "budget");
        assert_eq!(
            target(&d),
            Some(Goal::numbered("explore", idx(DOOR) as i32))
        );
    }

    #[test]
    fn a_trap_left_as_the_only_frontier_is_left_alone() {
        let d = pick(&room(false), "budget");
        assert!(
            d.is_none(),
            "expected no exploration target, got {:?}",
            target(&d)
        );
    }

    /// A dark room two rows high (walls on rows 9 and 12) with the hero at (10,34). The floor
    /// cell west of him has one unseen neighbour, the one east of him three; both are one step
    /// away, and the plain order takes the lower cell number, the western one.
    fn strip(depth: i32) -> World {
        let mut m = LevelMap::new();
        m.depth = depth;
        let mut put = |p: Pos, ch: char| {
            let i = idx(p);
            m.known[i] = 1;
            m.ground[i] = ch;
            m.pch[i] = ch;
            m.walk[i] = u8::from(ch == '.');
            m.stepok[i] = u8::from(ch == '.');
        };
        for x in 33..=35 {
            put((9, x), '-');
            put((12, x), '-');
        }
        for x in 32..=35 {
            put((10, x), '.');
            put((11, x), '.');
        }
        let here = idx((10, 34));
        m.stood[here] = 1;
        for y in 9..=11 {
            for x in 33..=35 {
                m.near_stood[idx((y, x))] = 1;
            }
        }
        m.here = Some(here);
        let mut w = World::default();
        w.depth = depth;
        w.me.pos = (10, 34);
        w.me.hp = 20;
        w.me.max_hp = 20;
        w.map = Rc::new(m);
        w
    }

    /// A room fully seen except for its north-east corner, where two known wall lines meet.
    /// (18,24) is the floor cell next to that corner.
    fn last_corner() -> World {
        let mut m = LevelMap::new();
        m.depth = k::AMULETLEVEL;
        for y in 17..=20 {
            for x in 15..=25 {
                if (y, x) == (17, 25) {
                    continue;
                }
                let i = idx((y, x));
                let ch = match (y, x) {
                    (19, 25) => '+',
                    (17 | 20, _) => '-',
                    (_, 15 | 25) => '|',
                    _ => '.',
                };
                m.known[i] = 1;
                m.ground[i] = ch;
                m.pch[i] = ch;
                m.walk[i] = u8::from(".+".contains(ch));
                m.stepok[i] = m.walk[i];
            }
        }
        let mut w = World::default();
        w.depth = m.depth;
        w.me.pos = (19, 23);
        w.me.hp = 59;
        w.me.max_hp = 59;
        m.here = Some(idx(w.me.pos));
        m.stood[idx(w.me.pos)] = 1;
        m.stood[idx((19, 25))] = 1;
        w.map = Rc::new(m);
        w
    }

    #[test]
    fn the_unseen_corner_of_a_known_room_is_still_a_target() {
        let mut w = last_corner();
        let goal = Goal::numbered("explore", idx((18, 24)) as i32);
        assert_eq!(target(&pick(&w, "stairs")), Some(goal.clone()));
        w.amulet = true;
        assert_eq!(target(&pick(&w, "stairs")), Some(goal));
    }

    #[test]
    fn a_wand_of_light_is_used_once_per_dark_room_from_level_17_and_on_the_way_up() {
        let mut w = strip(16);
        w.rooms.push((9, 29, 4, 10));
        w.room_dark.push(true);
        w.pack.push(PackItem {
            letter: 'j',
            cls: '/',
            which: Some(k::WS_LIGHT),
            count: 1,
            ..Default::default()
        });
        let mut s = Strategy::new();
        let lights = |s: &mut Strategy, w: &World| {
            pick_with(s, w, "stairs")
                .is_some_and(|d| matches!(d.intent, Intent::Zap { letter: 'j', .. }))
        };
        s.explore_new_level(&w);
        assert!(!lights(&mut s, &w));
        w.depth = 17;
        s.explore_new_level(&w);
        w.pack[0].arm = Some(0);
        assert!(!lights(&mut s, &w));
        w.pack[0].arm = None;
        assert!(lights(&mut s, &w));
        assert!(!lights(&mut s, &w));
        w.depth = 15;
        w.amulet = true;
        s.explore_new_level(&w);
        assert!(lights(&mut s, &w));
    }

    #[test]
    fn among_equally_near_cells_the_one_that_shows_more_comes_first() {
        for depth in [1, 13] {
            let d = pick(&strip(depth), "budget");
            assert_eq!(
                target(&d),
                Some(Goal::numbered("explore", idx((10, 35)) as i32))
            );
        }
    }
}
