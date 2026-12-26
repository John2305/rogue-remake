//! Stalled-command, movement-loop, and turn-limit accounting based on perceived game state.
use super::act::{Decision, Goal, GoalPart, Intent, Thought};
use super::nav::{DIR_KEYS, Pos};
use std::collections::{HashMap, HashSet, VecDeque};

#[derive(Clone, Debug)]
pub struct Limits {
    pub max_steps: i32,
    pub max_turns: i32,
    pub level_turns: i32,
    pub window_turns: i32,
    pub window_steps: i32,
    pub noeffect_repeat: i32,
    pub loop_window: usize,
    pub loop_count: usize,
    pub random_walk: i32,
    pub replan_cooldown: i32,
}
impl Default for Limits {
    fn default() -> Self {
        Self {
            max_steps: 80000,
            max_turns: 60000,
            level_turns: 2500,
            window_turns: 120,
            window_steps: 60,
            noeffect_repeat: 2,
            loop_window: 40,
            loop_count: 8,
            random_walk: 40,
            replan_cooldown: 400,
        }
    }
}

pub struct GuardWorld<'a> {
    pub keep_looking: bool,
    pub known_exit: bool,
    pub turn: i32,
    pub depth: i32,
    pub max_depth: i32,
    pub level_turns: i32,
    pub kills: i32,
    pub pos: Pos,
    pub hp: i32,
    pub gold: i32,
    pub pack_count: i32,
    pub pack: &'a [(char, i32)],
    pub walk: &'a [u8],
}
#[derive(Clone, Debug, Eq, PartialEq)]
struct Snapshot {
    turn: i32,
    pos: Pos,
    depth: i32,
    pack: Vec<(char, i32)>,
    hp: i32,
    gold: i32,
}
impl GuardWorld<'_> {
    fn snapshot(&self) -> Snapshot {
        Snapshot {
            turn: self.turn,
            pos: self.pos,
            depth: self.depth,
            pack: self.pack.to_vec(),
            hp: self.hp,
            gold: self.gold,
        }
    }
}
#[derive(Clone, Debug)]
struct Previous {
    snap: Snapshot,
    goal: Option<Goal>,
    keys: String,
    resting: bool,
    progress: bool,
}
#[derive(Clone, Debug)]
pub struct Advice {
    pub blacklist: HashSet<Goal>,
    pub stage: i32,
}

const STAGES: [&str; 6] = [
    "",
    "stuck.replan",
    "stuck.force_descend",
    "stuck.search",
    "stuck.random_walk",
    "stuck.give_up",
];

/// A Mersenne Twister with a fixed seed, only for the random walk of a stuck hero. It has
/// nothing to do with the game's dice, and it is the same in every game.
#[derive(Clone, Debug)]
struct Random {
    mt: [u32; 624],
    index: usize,
}
impl Random {
    fn new(seed: u32) -> Self {
        let mut mt = [0u32; 624];
        mt[0] = 19650218;
        for i in 1..624 {
            let x = mt[i - 1];
            mt[i] = 1812433253u32
                .wrapping_mul(x ^ (x >> 30))
                .wrapping_add(i as u32);
        }
        let mut i = 1;
        for _ in 0..624 {
            let x = mt[i - 1];
            mt[i] = (mt[i] ^ (x ^ (x >> 30)).wrapping_mul(1664525)).wrapping_add(seed);
            i += 1;
            if i == 624 {
                mt[0] = mt[623];
                i = 1
            }
        }
        for _ in 0..623 {
            let x = mt[i - 1];
            mt[i] = (mt[i] ^ (x ^ (x >> 30)).wrapping_mul(1566083941)).wrapping_sub(i as u32);
            i += 1;
            if i == 624 {
                mt[0] = mt[623];
                i = 1
            }
        }
        mt[0] = 1 << 31;
        Self { mt, index: 624 }
    }
    fn word(&mut self) -> u32 {
        if self.index == 624 {
            for i in 0..624 {
                let y = (self.mt[i] & 0x80000000) | (self.mt[(i + 1) % 624] & 0x7fffffff);
                self.mt[i] =
                    self.mt[(i + 397) % 624] ^ (y >> 1) ^ if y & 1 != 0 { 0x9908b0df } else { 0 };
            }
            self.index = 0;
        }
        let mut y = self.mt[self.index];
        self.index += 1;
        y ^= y >> 11;
        y ^= (y << 7) & 0x9d2c5680;
        y ^= (y << 15) & 0xefc60000;
        y ^ (y >> 18)
    }
    fn choose(&mut self, n: usize) -> usize {
        let bits = usize::BITS - n.leading_zeros();
        loop {
            let r = (self.word() >> (32 - bits)) as usize;
            if r < n {
                return r;
            }
        }
    }
}

#[derive(Clone, Debug)]
pub struct Guard {
    pub limits: Limits,
    rng: Random,
    pub depth: Option<i32>,
    pub blacklist: HashSet<Goal>,
    pub stage: i32,
    pub stage_turn: i32,
    pub stage_step: i32,
    pub level_hard: i32,
    history: VecDeque<(Pos, String)>,
    pub walk_left: i32,
    pending_thought: Option<&'static str>,
    last: Option<Previous>,
    noeffect: HashMap<(Pos, String), i32>,
    visited: HashSet<Pos>,
    best: Option<[i32; 5]>,
    pub steps: i32,
    pub turn: i32,
    pub last_target: Option<Goal>,
    pub cooldown: HashMap<Goal, i32>,
}
impl Guard {
    pub fn new(limits: Limits) -> Self {
        Self {
            limits,
            rng: Random::new(97),
            depth: None,
            blacklist: HashSet::new(),
            stage: 0,
            stage_turn: 0,
            stage_step: 0,
            level_hard: 0,
            history: VecDeque::new(),
            walk_left: 0,
            pending_thought: None,
            last: None,
            noeffect: HashMap::new(),
            visited: HashSet::new(),
            best: None,
            steps: 0,
            turn: 0,
            last_target: None,
            cooldown: HashMap::new(),
        }
    }
    pub fn check_limits(&self, turn: i32, steps: i32) -> Option<(&'static str, i32)> {
        if steps >= self.limits.max_steps {
            Some(("limit.steps", steps))
        } else if turn >= self.limits.max_turns {
            Some(("limit.turns", turn))
        } else {
            None
        }
    }
    fn resume_search(&mut self, w: &GuardWorld<'_>) {
        // Stage 2 allows the existing wall and dead-end searches. Preserve
        // the map and spent searches, but reopen rejected routes after a walk.
        self.stage = 2;
        self.stage_turn = w.turn;
        self.stage_step = self.steps;
        self.walk_left = 0;
        self.pending_thought = None;
        self.history.clear();
        self.cooldown.clear();
        self.blacklist.clear();
        self.noeffect.clear();
    }
    fn escalate(&mut self, w: &GuardWorld<'_>) {
        if w.keep_looking && self.stage >= 4 {
            self.resume_search(w);
            return;
        }
        if self.stage >= 5 {
            return;
        }
        self.stage += 1;
        self.stage_turn = w.turn;
        self.stage_step = self.steps;
        self.history.clear();
        let thought = STAGES[self.stage as usize];
        let goal = self.last.as_ref().and_then(|l| l.goal.clone());
        self.pending_thought = Some(thought);
        if self.stage == 1 {
            if let Some(goal) = goal {
                self.blacklist.insert(goal);
            }
            if let Some(target) = &self.last_target {
                self.cooldown
                    .insert(target.clone(), w.turn + self.limits.replan_cooldown);
            }
        }
        if self.stage == 4 {
            self.walk_left = self.limits.random_walk
        }
    }

    pub fn note(&mut self, w: &GuardWorld<'_>, steps: i32) {
        self.steps = steps;
        self.turn = w.turn;
        if self.depth != Some(w.depth) {
            self.depth = Some(w.depth);
            self.blacklist.clear();
            self.cooldown.clear();
            self.last_target = None;
            self.stage = 0;
            self.stage_turn = w.turn;
            self.stage_step = steps;
            self.level_hard = 0;
            self.history.clear();
            self.visited.clear();
            self.noeffect.clear();
            self.best = None;
        }
        if let Some(last) = &self.last {
            if last.snap == w.snapshot() {
                let key = (w.pos, last.keys.clone());
                let n = self.noeffect.entry(key).or_default();
                *n += 1;
                if *n >= self.limits.noeffect_repeat {
                    *n = 0;
                    let g = last.goal.clone().unwrap_or_else(|| {
                        Goal(vec![
                            GoalPart::Text("pos".into()),
                            GoalPart::Position(w.pos),
                            GoalPart::Text(last.keys.clone()),
                        ])
                    });
                    self.blacklist.insert(g);
                    self.pending_thought = Some("stuck.noeffect");
                }
            } else {
                self.noeffect.clear()
            }
        }
        let mut progress = self.visited.insert(w.pos);
        let best = [
            w.max_depth,
            w.kills,
            w.gold,
            w.pack_count,
            self.visited.len() as i32,
        ];
        match self.best {
            None => self.best = Some(best),
            Some(old) if best > old => {
                progress |= best.iter().zip(old).any(|(a, b)| *a > b);
                self.best = Some(std::array::from_fn(|i| best[i].max(old[i])));
            }
            _ => {}
        }
        if let Some(last) = &self.last {
            progress |= last.resting && w.hp > last.snap.hp || last.progress
        }
        if progress {
            self.stage = 0;
            self.stage_turn = w.turn;
            self.stage_step = steps;
        } else if (w.turn - self.stage_turn >= self.limits.window_turns
            && steps - self.stage_step >= self.limits.window_steps)
            || steps - self.stage_step >= 4 * self.limits.window_steps
        {
            self.escalate(w)
        }
        let lt = w.level_turns;
        let limit = self.limits.level_turns;
        let hard = if lt >= limit + 1500 {
            5
        } else if lt >= limit + 1000 {
            4
        } else if lt >= limit {
            2
        } else {
            0
        };
        if hard > self.level_hard {
            self.level_hard = hard;
            // A return player's fifth escalation deliberately goes back
            // to stage 2. Apply only the escalations due at this boundary.
            for _ in self.stage..hard {
                self.escalate(w)
            }
        }
        if w.keep_looking && self.stage >= 5 {
            self.resume_search(w);
        }
    }

    pub fn remember(&mut self, w: &GuardWorld<'_>, decision: &Decision, keys: &str) {
        self.last = Some(Previous {
            snap: w.snapshot(),
            goal: decision.goal.clone(),
            keys: keys.into(),
            resting: matches!(decision.intent, Intent::Rest(_) | Intent::Search(_)),
            progress: decision.progress,
        });
        if let Some(g) = &decision.goal {
            if matches!(g.kind(), "item" | "mon" | "search" | "ice") {
                self.last_target = Some(g.clone())
            }
        }
        if matches!(decision.intent, Intent::Step(_)) {
            self.history.push_back((w.pos, decision.thought.id.clone()));
            if self.history.len() > self.limits.loop_window {
                self.history.pop_front();
            }
            if self.history.len() >= self.limits.loop_count && self.may_repeat() {
                let mut counts = HashMap::new();
                let hit = self.history.iter().any(|x| {
                    let c = counts.entry(x).or_insert(0usize);
                    *c += 1;
                    *c >= self.limits.loop_count
                });
                if hit {
                    self.escalate(w)
                }
            }
        }
    }

    fn may_repeat(&self) -> bool {
        // A repeated (cell, thought) needs at least as many visits to
        // the same cell. Bucket collisions only cause extra full checks.
        let Ok(limit) = u8::try_from(self.limits.loop_count) else {
            return true;
        };
        let mut counts = [0u8; 128];
        self.history.iter().any(|&((y, x), _)| {
            let key = y.wrapping_mul(83).wrapping_add(x) as usize & 127;
            counts[key] += 1;
            counts[key] >= limit
        })
    }

    pub fn advice(&self) -> Advice {
        let mut blacklist = self.blacklist.clone();
        blacklist.extend(
            self.cooldown
                .iter()
                .filter(|(_, t)| **t > self.turn)
                .map(|(g, _)| g.clone()),
        );
        Advice {
            blacklist,
            stage: self.stage,
        }
    }
    pub fn filter(
        &mut self,
        w: &GuardWorld<'_>,
        mut d: Decision,
        avoid: &HashSet<usize>,
    ) -> Decision {
        if self.stage >= 5 && !w.keep_looking {
            let mut quit = Decision::new(Intent::Quit("stuck.give_up".into()), "stuck.give_up");
            quit.rule = "guard".into();
            return quit;
        }
        if w.keep_looking
            && matches!(d.intent, Intent::Ascend)
            && self
                .last
                .as_ref()
                .is_some_and(|last| last.keys == "<" && last.snap == w.snapshot())
        {
            // Another '<' in the same unchanged turn cannot outlast levitation.
            let mut wait = Decision::new(Intent::Search(1), "stuck.search");
            wait.rule = "guard".into();
            return wait;
        }
        let keep = d
            .info
            .as_ref()
            .and_then(|i| i.get("guard_keep"))
            .and_then(|v| v.as_bool())
            .unwrap_or(false);
        if self.stage == 4
            && self.walk_left > 0
            && !(w.keep_looking
                && (w.known_exit
                    || matches!(
                        d.intent,
                        Intent::Ascend
                            | Intent::Zap { .. }
                            | Intent::Quaff(_)
                            | Intent::Read(_)
                            | Intent::RemoveRing(_)
                    )))
            && !matches!(
                d.intent,
                Intent::Attack { .. } | Intent::Throw { .. } | Intent::Eat(_)
            )
            && d.rule != "flee"
            && !keep
        {
            self.walk_left -= 1;
            let mut dirs: Vec<char> = DIR_KEYS
                .iter()
                .filter_map(|&((dy, dx), k)| {
                    let i = (w.pos.0 + dy) * 80 + w.pos.1 + dx;
                    let at = if i < 0 { w.walk.len() as i32 + i } else { i };
                    (w.walk.get(at as usize).is_some_and(|b| *b != 0)
                        && !avoid.contains(&(i as usize)))
                    .then_some(k)
                })
                .collect();
            if !dirs.is_empty() {
                dirs.sort_unstable();
                let mut walk = Decision::new(
                    Intent::Step(dirs[self.rng.choose(dirs.len())]),
                    "stuck.random_walk",
                );
                walk.goal = Some(Goal::at("random", w.pos));
                walk.rule = "guard".into();
                return walk;
            }
        }
        if let Some(th) = self.pending_thought.take() {
            if d.thought.id != th {
                d.thought = Thought::new(th);
                d.info = None;
            }
        }
        d
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_stuck_player_told_to_keep_looking_starts_over_instead_of_quitting() {
        for keep_looking in [false, true] {
            let mut g = Guard::new(Limits::default());
            let w = GuardWorld {
                keep_looking,
                known_exit: false,
                turn: 5100,
                depth: 6,
                max_depth: 27,
                level_turns: 4000,
                kills: 0,
                pos: (12, 19),
                hp: 50,
                gold: 0,
                pack_count: 1,
                pack: &[('a', 1)],
                walk: &[1; 1920],
            };
            g.note(&w, 5100);
            assert_eq!(g.stage, if keep_looking { 2 } else { 5 });
            let d = g.filter(
                &w,
                Decision::new(Intent::Search(3), "search"),
                &HashSet::new(),
            );
            assert_eq!(matches!(d.intent, Intent::Quit(_)), !keep_looking);
            if keep_looking {
                g.stage = 4;
                g.walk_left = 40;
                let d = g.filter(
                    &w,
                    Decision::new(Intent::Ascend, "stairs.up"),
                    &HashSet::new(),
                );
                assert!(matches!(d.intent, Intent::Ascend));
                g.escalate(&w);
                assert_eq!(g.stage, 2);
                let climb = Decision::new(Intent::Ascend, "stairs.ascend");
                g.remember(&w, &climb, "<");
                assert!(matches!(
                    g.filter(&w, climb, &HashSet::new()).intent,
                    Intent::Search(1)
                ));
                assert!(g.check_limits(60000, 5500).is_some());
            }
        }
    }
}
