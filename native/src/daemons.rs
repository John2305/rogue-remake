//! Ordered daemon/fuse slots and their turn-dependent rules.
use crate::rng::Streams;

#[path = "hunger.rs"]
pub mod hunger;
pub use hunger::{FoodEstimate, FoodRing, HungerEvent};

pub const BEFORE: i32 = 1;
pub const AFTER: i32 = 2;
const CANSEE: u32 = 0o2;
const BLIND: u32 = 0o4;
const LEVITATING: u32 = 0o10;
const HASTED: u32 = 0o100;
const CONFUSED: u32 = 0o1000;
const HALLUCINATING: u32 = 0o4000;
const RUNNING: u32 = 0o20000;
const SEE_MONSTERS: u32 = 0o40000;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Function {
    Runners,
    Doctor,
    Stomach,
    Swander,
    Rollwand,
    Unconfuse,
    Unsee,
    Sight,
    NoHaste,
    ComeDown,
    Visuals,
    Land,
    TurnSee,
}

impl Function {
    pub fn name(self) -> &'static str {
        use Function::*;
        match self {
            Runners => "runners",
            Doctor => "doctor",
            Stomach => "stomach",
            Swander => "swander",
            Rollwand => "rollwand",
            Unconfuse => "unconfuse",
            Unsee => "unsee",
            Sight => "sight",
            NoHaste => "nohaste",
            ComeDown => "come_down",
            Visuals => "visuals",
            Land => "land",
            TurnSee => "turn_see",
        }
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct Slot {
    pub phase: i32,
    pub function: Option<Function>,
    pub arg: i32,
    pub time: i32,
}

#[derive(Clone, Debug, Default, PartialEq, Eq)]
pub struct Schedule {
    pub slots: [Slot; 20],
}

impl Schedule {
    /// A full table leaves all slots intact. The caller reports daemon_overflow.
    pub fn fuse(&mut self, function: Function, arg: i32, time: i32, phase: i32) -> bool {
        if let Some(slot) = self.slots.iter_mut().find(|s| s.phase == 0) {
            *slot = Slot {
                phase,
                function: Some(function),
                arg,
                time,
            };
            true
        } else {
            false
        }
    }

    pub fn start(&mut self, function: Function, arg: i32, phase: i32) -> bool {
        self.fuse(function, arg, -1, phase)
    }

    fn find(&mut self, function: Function) -> Option<&mut Slot> {
        self.slots
            .iter_mut()
            .find(|s| s.phase != 0 && s.function == Some(function))
    }

    pub fn extinguish(&mut self, function: Function) {
        if let Some(slot) = self.find(function) {
            // Inactive slots still expose their previous function, argument and time.
            slot.phase = 0;
        }
    }

    pub fn lengthen(&mut self, function: Function, by: i32) {
        if let Some(slot) = self.find(function) {
            slot.time += by;
        }
    }

    pub fn tick<E>(
        &mut self,
        phase: i32,
        mut dispatch: impl FnMut(&mut Self, Function, i32) -> Result<(), E>,
    ) -> Result<(), E> {
        for fuses in [false, true] {
            for i in 0..self.slots.len() {
                let slot = &mut self.slots[i];
                if slot.phase != phase {
                    continue;
                }
                if fuses && slot.time > 0 {
                    slot.time -= 1;
                    if slot.time != 0 {
                        continue;
                    }
                    slot.phase = 0;
                } else if fuses || slot.time != -1 {
                    continue;
                }
                let (function, arg) = (slot.function.unwrap(), slot.arg);
                dispatch(self, function, arg)?;
            }
        }
        Ok(())
    }
}

#[derive(Clone, Debug, Default)]
pub struct TimedPlayer {
    pub level: i32,
    pub hp: i64,
    pub max_hp: i64,
    pub quiet: i32,
    pub flags: u32,
    pub between: i32,
    pub food_left: i32,
    pub estimate: FoodEstimate,
    pub hungry_state: i32,
    pub no_command: i32,
    pub rings: [Option<FoodRing>; 2],
    pub amulet: bool,
    pub running: bool,
    pub to_death: bool,
    pub count: i32,
    pub terse: bool,
    pub fix_regen: bool,
    pub fix_seeinvis: bool,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Display {
    Unsee,
    ComeDown,
    Visuals,
    TurnSee(bool),
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Action {
    Message {
        id: &'static str,
        terse: Option<bool>,
    },
    Runners(i32),
    Wanderer,
    EnterRoom,
    Starve,
    DaemonOverflow,
    Display(Display),
}

/// Dispatch synchronously. Runners and wandering can consume draws and change the live schedule.
/// Starvation finishes the game by returning its terminal error; hunger bookkeeping still runs.
pub trait TimedWorld {
    type Error;
    fn act(
        &mut self,
        action: Action,
        player: &mut TimedPlayer,
        schedule: &mut Schedule,
        rng: &mut Streams,
    ) -> Result<(), Self::Error>;
    fn room_is_gone(&self) -> bool;
}

impl TimedPlayer {
    fn message(&self, normal: &'static str, hallucination: &'static str, terse: bool) -> Action {
        Action::Message {
            id: if self.flags & HALLUCINATING != 0 {
                hallucination
            } else {
                normal
            },
            terse: terse.then_some(self.terse),
        }
    }

    pub fn doctor(&mut self, rng: &mut Streams) {
        let old = self.hp;
        self.quiet += 1;
        if self.level < 8 {
            if self.quiet + 2 * self.level > 20 {
                self.hp += 1;
            }
        } else if self.quiet >= 3 {
            self.hp += i64::from(rng.game.rnd(self.level - 7)) + 1;
        }
        let natural = self.hp != old;
        self.hp += self.rings.iter().flatten().filter(|r| r.kind == 9).count() as i64;
        if old != self.hp {
            self.hp = self.hp.min(self.max_hp);
            if !self.fix_regen || natural {
                self.quiet = 0;
            }
        }
    }

    fn stomach_step<W: TimedWorld>(
        &mut self,
        schedule: &mut Schedule,
        rng: &mut Streams,
        world: &mut W,
    ) -> Result<Option<HungerEvent>, W::Error> {
        let old_state = self.hungry_state;
        let old_food = self.food_left;
        let event;
        if old_food <= 0 {
            self.food_left -= 1;
            if old_food < -850 {
                world.act(Action::Starve, self, schedule, rng)?;
            }
            if self.no_command != 0 || rng.game.rnd(5) != 0 {
                return Ok(None);
            }
            self.no_command += rng.game.rnd(8) + 4;
            self.hungry_state = 3;
            event = HungerEvent::Faint;
        } else {
            let [left, right] = self.rings;
            let left_cost = left.map_or(0, |r| r.eat(&mut rng.game));
            let right_cost = right.map_or(0, |r| r.eat(&mut rng.game));
            self.food_left -= left_cost + right_cost + 1 - i32::from(self.amulet);
            if old_food >= 150 && self.food_left < 150 {
                self.hungry_state = 2;
                event = HungerEvent::Weak;
            } else if old_food >= 300 && self.food_left < 300 {
                self.hungry_state = 1;
                event = HungerEvent::Hungry;
            } else {
                return Ok(None);
            }
        }
        let message = match event {
            HungerEvent::Faint => self.message("hunger.faint", "hunger.faint.halu", true),
            HungerEvent::Hungry => self.message("hunger.hungry", "hunger.hungry.halu", true),
            HungerEvent::Weak => self.message("hunger.weak", "hunger.weak.halu", false),
        };
        world.act(message, self, schedule, rng)?;
        if old_state != self.hungry_state {
            self.flags &= !RUNNING;
            self.running = false;
            self.to_death = false;
            self.count = 0;
        }
        Ok(Some(event))
    }

    pub fn dispatch<W: TimedWorld>(
        &mut self,
        schedule: &mut Schedule,
        function: Function,
        arg: i32,
        rng: &mut Streams,
        world: &mut W,
    ) -> Result<(), W::Error> {
        use Function::*;
        let action = match function {
            Runners => Action::Runners(arg),
            Doctor => {
                self.doctor(rng);
                return Ok(());
            }
            Stomach => {
                let range = hunger::use_range(self.rings, self.amulet);
                let event = self.stomach_step(schedule, rng, world);
                self.estimate
                    .turn(event.as_ref().ok().copied().flatten(), range);
                return event.map(|_| ());
            }
            Swander => {
                if schedule.start(Rollwand, 0, BEFORE) {
                    return Ok(());
                }
                Action::DaemonOverflow
            }
            Rollwand => {
                self.between += 1;
                if self.between >= 4 {
                    if rng.game.roll(1, 6) == 4 {
                        world.act(Action::Wanderer, self, schedule, rng)?;
                        schedule.extinguish(Rollwand);
                        let time = rng.game.spread(70);
                        if !schedule.fuse(Swander, 0, time, BEFORE) {
                            world.act(Action::DaemonOverflow, self, schedule, rng)?;
                        }
                    }
                    self.between = 0;
                }
                return Ok(());
            }
            Unconfuse => {
                self.flags &= !CONFUSED;
                self.message("unconfuse", "unconfuse.halu", false)
            }
            Unsee => {
                if self.fix_seeinvis && self.rings.iter().flatten().any(|r| r.kind == 4) {
                    return Ok(());
                }
                world.act(Action::Display(Display::Unsee), self, schedule, rng)?;
                self.flags &= !CANSEE;
                return Ok(());
            }
            Sight => {
                if self.flags & BLIND == 0 {
                    return Ok(());
                }
                schedule.extinguish(Sight);
                self.flags &= !BLIND;
                if !world.room_is_gone() {
                    world.act(Action::EnterRoom, self, schedule, rng)?;
                }
                self.message("sight", "sight.halu", false)
            }
            NoHaste => {
                self.flags &= !HASTED;
                self.message("nohaste", "nohaste", false)
            }
            ComeDown => {
                if self.flags & HALLUCINATING == 0 {
                    return Ok(());
                }
                schedule.extinguish(Visuals);
                self.flags &= !HALLUCINATING;
                if self.flags & BLIND != 0 {
                    return Ok(());
                }
                world.act(Action::Display(Display::ComeDown), self, schedule, rng)?;
                self.message("comedown", "comedown", false)
            }
            Visuals => Action::Display(Display::Visuals),
            Land => {
                self.flags &= !LEVITATING;
                self.message("land", "land.halu", false)
            }
            TurnSee => {
                let off = arg != 0;
                world.act(Action::Display(Display::TurnSee(off)), self, schedule, rng)?;
                if off {
                    self.flags &= !SEE_MONSTERS;
                } else {
                    self.flags |= SEE_MONSTERS;
                }
                return Ok(());
            }
        };
        world.act(action, self, schedule, rng)
    }

    pub fn add_haste<W: TimedWorld>(
        &mut self,
        potion: bool,
        schedule: &mut Schedule,
        rng: &mut Streams,
        world: &mut W,
    ) -> Result<bool, W::Error> {
        if self.flags & HASTED != 0 {
            self.no_command += rng.game.rnd(8);
            self.flags &= !(RUNNING | HASTED);
            schedule.extinguish(Function::NoHaste);
            let message = self.message("haste.faint", "haste.faint", false);
            world.act(message, self, schedule, rng)?;
            return Ok(false);
        }
        self.flags |= HASTED;
        if potion && !schedule.fuse(Function::NoHaste, 0, rng.game.rnd(4) + 4, AFTER) {
            world.act(Action::DaemonOverflow, self, schedule, rng)?;
        }
        Ok(true)
    }

    /// Called at the forced-rest branch of command(), after look and status.
    pub fn skip_command<W: TimedWorld>(
        &mut self,
        schedule: &mut Schedule,
        rng: &mut Streams,
        world: &mut W,
    ) -> Result<(), W::Error> {
        self.estimate.unseen = true;
        self.no_command -= 1;
        if self.no_command == 0 {
            self.flags |= RUNNING;
            let message = self.message("move.again", "move.again", false);
            world.act(message, self, schedule, rng)?;
        }
        Ok(())
    }
}

/// Query geometry in the same order as Python; a query can append a map anomaly to the game log.
pub trait TimedMap {
    type Position: Copy;
    fn object_count(&self) -> usize;
    fn object(&self, i: usize) -> (Self::Position, char);
    fn monster_count(&self) -> usize;
    fn monster(&self, i: usize) -> MonsterGlyph<Self::Position>;
    fn cansee(&mut self, pos: Self::Position) -> bool;
    fn see_monster(&mut self, i: usize) -> bool;
    fn terrain(&self, pos: Self::Position) -> char;
    fn draw(&mut self, pos: Self::Position, glyph: char, standout: bool);
}

#[derive(Clone, Copy, Debug)]
pub struct MonsterGlyph<P> {
    pub pos: P,
    pub kind: char,
    pub disguise: char,
    pub old: char,
    pub invisible: bool,
}

#[derive(Clone, Copy, Debug)]
pub struct DisplayState<P> {
    pub level: i32,
    pub flags: u32,
    pub stairs: P,
    pub seen_stairs: bool,
    pub after: bool,
    pub running: bool,
    pub jump: bool,
}

fn random_thing(rng: &mut crate::rng::Rng, level: i32) -> char {
    let symbols = b"!?=/:)]%*,";
    let count = if level >= 26 { 10 } else { 9 };
    char::from(symbols[rng.rnd(count) as usize])
}

/// Apply an Action::Display to the live map. The return value is turn_see's add_new.
pub fn draw_effect<M: TimedMap>(
    effect: Display,
    g: DisplayState<M::Position>,
    map: &mut M,
    rng: &mut crate::rng::Rng,
) -> bool {
    let detect = g.flags & SEE_MONSTERS != 0;
    if effect == Display::Visuals && (!g.after || (g.running && g.jump)) {
        return false;
    }
    if matches!(effect, Display::Visuals | Display::ComeDown) {
        for i in 0..map.object_count() {
            let (pos, mut ch) = map.object(i);
            if map.cansee(pos) {
                if effect == Display::Visuals {
                    ch = random_thing(rng, g.level);
                }
                map.draw(pos, ch, false);
            }
        }
    }
    if effect == Display::Visuals && !g.seen_stairs && map.cansee(g.stairs) {
        map.draw(g.stairs, random_thing(rng, g.level), false);
    }
    let mut add_new = false;
    for i in 0..map.monster_count() {
        let mon = map.monster(i);
        match effect {
            Display::Unsee => {
                if mon.invisible && map.see_monster(i) {
                    map.draw(mon.pos, mon.old, false);
                }
            }
            Display::ComeDown => {
                if map.cansee(mon.pos) {
                    let ch = if !mon.invisible || g.flags & CANSEE != 0 {
                        mon.disguise
                    } else {
                        map.terrain(mon.pos)
                    };
                    map.draw(mon.pos, ch, false);
                } else if detect {
                    map.draw(mon.pos, mon.kind, true);
                }
            }
            Display::Visuals => {
                if map.see_monster(i) {
                    let ch = if mon.kind == 'X' && mon.disguise != 'X' {
                        random_thing(rng, g.level)
                    } else {
                        char::from(b'A' + rng.rnd(26) as u8)
                    };
                    map.draw(mon.pos, ch, false);
                } else if detect {
                    map.draw(mon.pos, char::from(b'A' + rng.rnd(26) as u8), true);
                }
            }
            Display::TurnSee(off) => {
                let visible = map.see_monster(i);
                if off {
                    if !visible {
                        map.draw(mon.pos, mon.old, false);
                    }
                } else {
                    let ch = if g.flags & HALLUCINATING == 0 {
                        mon.kind
                    } else {
                        char::from(b'A' + rng.rnd(26) as u8)
                    };
                    map.draw(mon.pos, ch, !visible);
                    add_new |= !visible;
                }
            }
        }
    }
    add_new
}
