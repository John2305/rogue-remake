//! Live turn processing, including reentrant effects on the running scheduler.
use crate::chase::{ChaseContext, ChaseHost};
use crate::command_text::TRAP_NAMES;
use crate::daemons::{
    self, AFTER, Action, BEFORE, DisplayState, FoodRing, Function, MonsterGlyph, Schedule,
    TimedMap, TimedPlayer, TimedWorld,
};
use crate::dungeon::{Coord, GONE, HEIGHT, REAL, RoomId, WIDTH};
use crate::level::{Level, LevelLog};
use crate::messages::{self, Record, Tag};
use crate::movement::MoveHost;
use crate::perception::Perception;
use crate::rng::Streams;
use crate::world::{Context, Runtime, Stop, World};
use std::mem;

#[path = "turns_pickup.rs"]
mod pickup;

fn index(p: Coord) -> usize {
    p.y as usize * WIDTH + p.x as usize
}

fn room_flags(lv: &Level) -> u8 {
    match lv.hero_room {
        Some(RoomId::Room(i)) => lv.dungeon.rooms[i].flags,
        Some(RoomId::Passage(i)) => lv.dungeon.passages[i].flags,
        None => 0,
    }
}

struct MoveCallbacks;
impl MoveHost for MoveCallbacks {
    fn fight(&mut self, ctx: &mut Context<'_>, p: Coord) -> Result<(), Stop> {
        let weapon = ctx
            .runtime
            .inventory
            .weapon
            .and_then(|id| ctx.runtime.inventory.get(id))
            .cloned();
        ctx.player_attack(p, weapon, false).map(|_| ())
    }
    fn death(&mut self, _: &mut Context<'_>, killer: char) -> Stop {
        Stop::Killed(killer)
    }
}

pub(crate) struct ChaseCallbacks<'a>(&'a mut Runtime);
impl ChaseCallbacks<'_> {
    fn run<T>(&mut self, chase: &mut ChaseContext<'_>, f: impl FnOnce(&mut Context<'_>) -> T) -> T {
        // Hands the real chase state to callbacks, including nested movement and combat.
        mem::swap(&mut self.0.chase, chase.state);
        let mut ctx = Context {
            runtime: self.0,
            level: chase.level,
            sight: chase.sight,
            streams: chase.streams,
        };
        let result = f(&mut ctx);
        mem::swap(&mut self.0.chase, chase.state);
        result
    }
}
impl ChaseHost for ChaseCallbacks<'_> {
    type End = Stop;
    fn attack(&mut self, chase: &mut ChaseContext<'_>, id: u32) -> Result<bool, Stop> {
        self.run(chase, |ctx| ctx.monster_attack(id))
    }
    fn fire_bolt(&mut self, chase: &mut ChaseContext<'_>, shooter: Coord) -> Result<(), Stop> {
        self.run(chase, |ctx| {
            let mut delta = ctx.runtime.chase.delta;
            let result = ctx.fire_bolt(shooter, &mut delta, "flame");
            ctx.runtime.chase.delta = delta;
            result
        })
    }
    fn end_message(&mut self, chase: &mut ChaseContext<'_>) -> Result<(), Stop> {
        self.run(chase, |ctx| messages::end(ctx, Tag::Pending).map(|_| ()))
    }
    fn bizarre(&mut self, chase: &mut ChaseContext<'_>, p: Coord) -> Result<(), Stop> {
        self.run(chase, |ctx| {
            ctx.message(
                &format!("in some bizarre place ({}, {})", p.y, p.x),
                Record::new("bizarre").arg("y", p.y).arg("x", p.x),
            )
            .map(|_| ())
        })
    }
}

impl Context<'_> {
    pub(crate) fn with_chase<T>(
        &mut self,
        f: impl FnOnce(&mut ChaseContext<'_>, &mut ChaseCallbacks<'_>) -> T,
    ) -> T {
        let mut state = mem::take(&mut self.runtime.chase);
        let mut chase = ChaseContext {
            state: &mut state,
            level: self.level,
            sight: self.sight,
            streams: self.streams,
        };
        let result = f(&mut chase, &mut ChaseCallbacks(self.runtime));
        self.runtime.chase = state;
        result
    }
    pub fn relocate_monster(&mut self, uid: u32, dest: Coord) -> Result<(), Stop> {
        if let Some(i) = self.level.monsters.iter().position(|m| m.uid == uid) {
            self.with_chase(|c, h| c.relocate(i, dest, h))?;
        }
        Ok(())
    }
    /// Apply equipment changes before look, level placement and time-dependent rules.
    pub fn sync_equipment(&mut self) {
        let inv = &self.runtime.inventory;
        let rings = inv.rings.map(|id| id.and_then(|id| inv.get(id)));
        self.sight.protection = rings.map(|o| o.filter(|o| o.which == 0).map_or(0, |o| o.arm));
        self.sight.stealth = rings.iter().flatten().any(|o| o.which == 12);
        self.sight.player_level = self.runtime.player.level;
        self.level.wearing_aggravation = rings.iter().flatten().any(|o| o.which == 6);
        self.level.amulet = inv.amulet;
        self.runtime.player.amulet = inv.amulet;
        self.runtime.player.rings = rings.map(|o| {
            o.map(|o| FoodRing {
                kind: o.which,
                known: self.runtime.knowledge.rings[o.which].known,
            })
        });
    }
    fn read_timed_fields(&mut self) {
        self.sync_equipment();
        let p = &mut self.runtime.player;
        p.quiet = self.runtime.chase.quiet;
        p.count = self.runtime.chase.count;
        p.flags = self.level.player_flags as u32;
        p.to_death = self.runtime.chase.to_death;
        p.running = self.sight.running;
    }
    fn write_timed_fields(&mut self) {
        let p = &self.runtime.player;
        self.runtime.chase.quiet = p.quiet;
        self.runtime.chase.count = p.count;
        self.runtime.chase.to_death = p.to_death;
        self.level.player_flags = p.flags as i32;
        self.sight.running = p.running;
    }
    pub fn search(&mut self) -> Result<(), Stop> {
        let hero = self.level.hero;
        let additional = if self.level.player_flags & 0o4000 != 0 {
            3
        } else {
            0
        } + if self.level.player_flags & 4 != 0 {
            2
        } else {
            0
        };
        let mut found = false;
        for y in hero.y - 1..=hero.y + 1 {
            for x in hero.x - 1..=hero.x + 1 {
                let p = Coord::new(y, x);
                if p == hero || !(0..HEIGHT as i32).contains(&y) || !(0..WIDTH as i32).contains(&x)
                {
                    continue;
                }
                let i = index(p);
                let flags = self.level.dungeon.flags[i];
                if flags & REAL != 0 {
                    continue;
                }
                match self.level.dungeon.chars[i] {
                    b'|' | b'-' => {
                        if self.streams.game.rnd(5 + additional) != 0 {
                            continue;
                        }
                        self.level.dungeon.chars[i] = b'+';
                        self.message("a secret door", Record::new("search.door"))?;
                    }
                    b'.' => {
                        if self.streams.game.rnd(2 + additional) != 0 {
                            continue;
                        }
                        self.level.dungeon.chars[i] = b'^';
                        let terse = self.runtime.options.terse;
                        if !terse {
                            messages::add(self, "you found ", Tag::Pending)?;
                        }
                        let hallucinating = self.level.player_flags & 0o4000 != 0;
                        let kind = if hallucinating {
                            self.streams.display.rnd(8) as usize
                        } else {
                            (flags & 7) as usize
                        };
                        let name = TRAP_NAMES[kind];
                        self.message(
                            name,
                            Record::new("search.trap")
                                .arg("trap", Record::new("w").arg("c", "trap").arg("s", name))
                                .arg("terse", terse),
                        )?;
                        if !hallucinating {
                            self.level.dungeon.flags[i] |= 0x40;
                        }
                    }
                    b' ' => {
                        if self.streams.game.rnd(3 + additional) != 0 {
                            continue;
                        }
                        self.level.dungeon.chars[i] = b'#';
                    }
                    _ => continue,
                }
                found = true;
                self.level.dungeon.flags[i] |= REAL;
                self.runtime.chase.count = 0;
                self.sight.running = false;
            }
        }
        if found {
            self.sight
                .look(self.level, false, self.streams, self.runtime)?;
        }
        Ok(())
    }
}

struct Map<'a>(&'a Level, &'a mut Perception);
impl TimedMap for Map<'_> {
    type Position = Coord;
    fn object_count(&self) -> usize {
        self.0.objects.len()
    }
    fn object(&self, i: usize) -> (Coord, char) {
        let o = &self.0.objects[i];
        (o.pos, o.class as char)
    }
    fn monster_count(&self) -> usize {
        self.0.monsters.len()
    }
    fn monster(&self, i: usize) -> MonsterGlyph<Coord> {
        let m = &self.0.monsters[i];
        MonsterGlyph {
            pos: m.pos,
            kind: m.kind as char,
            disguise: m.disguise as char,
            old: m.old_char as char,
            invisible: m.flags & 0o2000 != 0,
        }
    }
    fn cansee(&mut self, p: Coord) -> bool {
        self.1.can_see(self.0, p)
    }
    fn see_monster(&mut self, i: usize) -> bool {
        self.0.see_monster(&self.0.monsters[i])
    }
    fn terrain(&self, p: Coord) -> char {
        self.0.dungeon.chars[index(p)] as char
    }
    fn draw(&mut self, p: Coord, ch: char, so: bool) {
        self.1.screen.put(p, ch, so);
    }
}

struct TimeCallbacks<'a> {
    level: &'a mut Level,
    sight: &'a mut Perception,
    runtime: &'a mut Runtime,
}

impl TimedWorld for TimeCallbacks<'_> {
    type Error = Stop;
    fn room_is_gone(&self) -> bool {
        room_flags(self.level) & GONE != 0
    }
    fn act(
        &mut self,
        action: Action,
        p: &mut TimedPlayer,
        queue: &mut Schedule,
        rng: &mut Streams,
    ) -> Result<(), Stop> {
        // Nested look, combat or equipment changes see the active player and timer slots.
        mem::swap(&mut self.runtime.player, p);
        mem::swap(&mut self.runtime.timers, queue);
        let mut ctx = Context {
            level: self.level,
            sight: self.sight,
            runtime: self.runtime,
            streams: rng,
        };
        ctx.write_timed_fields();
        let result = match action {
            Action::Message { id, terse } => timed_message(&mut ctx, id, terse),
            Action::Runners(_) => ctx.with_chase(|c, h| c.runners(h)),
            Action::Wanderer => {
                ctx.wanderer();
                Ok(())
            }
            Action::EnterRoom => {
                ctx.sight
                    .enter_room(ctx.level, ctx.level.hero, ctx.streams, ctx.runtime)
            }
            Action::Starve => Err(Stop::Killed('s')),
            Action::DaemonOverflow => {
                ctx.level.logs.push(LevelLog {
                    depth: ctx.level.depth,
                    turn: ctx.level.log_turn,
                    kind: "daemon_overflow",
                    pos: None,
                    detail: "ran out of fuse slots".into(),
                });
                Ok(())
            }
            Action::Display(effect) => {
                let state = DisplayState {
                    level: ctx.level.depth,
                    flags: ctx.level.player_flags as u32,
                    stairs: ctx.level.stairs,
                    seen_stairs: ctx.level.seen_stairs,
                    after: ctx.sight.after,
                    running: ctx.sight.running,
                    jump: ctx.sight.jump,
                };
                daemons::draw_effect(
                    effect,
                    state,
                    &mut Map(ctx.level, ctx.sight),
                    &mut ctx.streams.display,
                );
                Ok(())
            }
        };
        ctx.read_timed_fields();
        mem::swap(&mut self.runtime.timers, queue);
        mem::swap(&mut self.runtime.player, p);
        result
    }
}

fn timed_message(ctx: &mut Context<'_>, id: &'static str, terse: Option<bool>) -> Result<(), Stop> {
    let short = terse.unwrap_or(false);
    let text = match id {
        "hunger.faint" | "hunger.faint.halu" => {
            let hallu = id.ends_with(".halu");
            if !short {
                messages::add(
                    ctx,
                    if hallu {
                        "the munchies overpower your motor capabilities.  "
                    } else {
                        "you feel too weak from lack of food.  "
                    },
                    Tag::Pending,
                )?;
            }
            if hallu { "You freak out" } else { "You faint" }
        }
        "hunger.hungry" => {
            if short {
                "getting hungry"
            } else {
                "you are starting to get hungry"
            }
        }
        "hunger.hungry.halu" => {
            if short {
                "getting the munchies"
            } else {
                "you are getting the munchies"
            }
        }
        "hunger.weak" => "you are starting to feel weak",
        "hunger.weak.halu" => "the munchies are interfering with your motor capabilites",
        "unconfuse" => "you feel less confused now",
        "unconfuse.halu" => "you feel less trippy now",
        "sight" => "the veil of darkness lifts",
        "sight.halu" => "far out!  Everything is all cosmic again",
        "nohaste" => "you feel yourself slowing down",
        "comedown" => "Everything looks SO boring now.",
        "land" => "you float gently to the ground",
        "land.halu" => "bummer!  You've hit the ground",
        "haste.faint" => "you faint from exhaustion",
        "move.again" => "you can move again",
        _ => unreachable!("unknown timed message {id}"),
    };
    let mut rec = Record::new(id);
    if let Some(b) = terse {
        rec = rec.arg("terse", b);
    }
    ctx.message(text, rec)?;
    Ok(())
}

impl World {
    fn with_time<T>(
        &mut self,
        schedule: &mut Schedule,
        f: impl FnOnce(&mut TimedPlayer, &mut Schedule, &mut Streams, &mut TimeCallbacks<'_>) -> T,
    ) -> T {
        self.context().read_timed_fields();
        let mut player = mem::take(&mut self.runtime.player);
        let mut host = TimeCallbacks {
            level: &mut self.level,
            sight: &mut self.sight,
            runtime: &mut self.runtime,
        };
        let result = f(&mut player, schedule, &mut self.streams, &mut host);
        self.runtime.player = player;
        self.context().write_timed_fields();
        result
    }
    pub fn tick(&mut self, phase: i32) -> Result<(), Stop> {
        let mut schedule = mem::take(&mut self.runtime.timers);
        let result = schedule.tick(phase, |queue, func, arg| {
            self.with_time(queue, |p, s, r, h| p.dispatch(s, func, arg, r, h))
        });
        self.runtime.timers = schedule;
        result
    }
    fn use_time<T>(
        &mut self,
        f: impl FnOnce(&mut TimedPlayer, &mut Schedule, &mut Streams, &mut TimeCallbacks<'_>) -> T,
    ) -> T {
        let mut schedule = mem::take(&mut self.runtime.timers);
        let result = self.with_time(&mut schedule, f);
        self.runtime.timers = schedule;
        result
    }
    pub fn timed_effect(&mut self, func: Function, arg: i32) -> Result<(), Stop> {
        self.use_time(|p, s, r, h| p.dispatch(s, func, arg, r, h))
    }
    pub fn add_haste(&mut self, potion: bool) -> Result<bool, Stop> {
        self.use_time(|p, s, r, h| p.add_haste(potion, s, r, h))
    }
    pub fn skip_command(&mut self) -> Result<(), Stop> {
        self.use_time(|p, s, r, h| p.skip_command(s, r, h))
    }
    pub fn waste_time(&mut self) -> Result<(), Stop> {
        self.tick(BEFORE)?;
        self.tick(AFTER)
    }
    pub fn after_rings(&mut self) -> Result<(), Stop> {
        for hand in 0..2 {
            match self.runtime.inventory.rings[hand]
                .and_then(|id| self.runtime.inventory.get(id))
                .map(|o| o.which)
            {
                Some(3) => self.search()?,
                Some(11) if self.streams.game.rnd(50) == 0 => self.context().teleport()?,
                _ => (),
            }
        }
        Ok(())
    }
    pub fn new_level(&mut self, depth: i32) -> Result<(), Stop> {
        self.context().sync_equipment();
        self.level.generate(depth, &mut self.streams.game);
        self.sight
            .finish_level(&mut self.level, &mut self.streams, &mut self.runtime)
    }
    pub fn command_move(&mut self, dy: i32, dx: i32) -> Result<(), Stop> {
        let mut ctx = self.context();
        ctx.sync_equipment();
        ctx.do_move(dy, dx, &mut MoveCallbacks)
    }
    pub fn search(&mut self) -> Result<(), Stop> {
        self.context().search()
    }
    pub fn stairs(&mut self, down: bool) -> Result<(), Stop> {
        if self.level.player_flags & 0o10 != 0 {
            self.context().message(
                "You can't.  You're floating off the ground!",
                Record::new("levit"),
            )?;
            return Ok(());
        }
        if self.level.dungeon.chars[index(self.level.hero)] != b'%' {
            if down {
                self.context()
                    .message("I see no way down", Record::new("stairs.nodown"))?;
            } else {
                self.context()
                    .message("I see no way up", Record::new("stairs.noup"))?;
            }
            return Ok(());
        }
        if down {
            self.level.seen_stairs = false;
            self.new_level(self.level.depth + 1)?;
        } else if self.runtime.inventory.amulet {
            self.level.depth -= 1;
            if self.level.depth == 0 {
                return Err(Stop::Won);
            }
            self.new_level(self.level.depth)?;
            self.context().message(
                "you feel a wrenching sensation in your gut",
                Record::new("stairs.up"),
            )?;
        } else {
            self.context().message(
                "your way is magically blocked",
                Record::new("stairs.blocked"),
            )?;
            return Ok(());
        }
        self.runtime
            .events
            .push(("new_level", vec![("level", self.level.depth.into())]));
        Ok(())
    }
}
