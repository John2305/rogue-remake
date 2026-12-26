//! Mutable state shared by native commands, perception and message callbacks.

use crate::chase::Chase;
use crate::daemons::{AFTER, Function, Schedule, TimedPlayer};
use crate::dungeon::Coord;
use crate::inventory::{Inventory, Knowledge};
use crate::items::ItemGenerator;
use crate::level::{Level, LevelLog};
use crate::messages::{self, MessageHost, Messages, Outcome, QuitHost, Record, Tag};
use crate::perception::{Gaze, Perception, PerceptionHost};
use crate::rng::Streams;
use crate::screen::{Screen, Status, StatusCache};

#[derive(Debug, Clone)]
pub struct Options {
    pub terse: bool,
    pub jump: bool,
    pub see_floor: bool,
    pub passgo: bool,
    pub fruit: String,
    pub name: String,
    pub inv_describe: bool,
    pub inven: String,
    pub flush: bool,
    pub tombstone: bool,
    pub file: String,
    pub unicode_input: bool,
    pub fix_player_isrun: bool,
    pub fix_wraith_drain: bool,
    pub fix_passage12: bool,
    pub fix_treasure_overlap: bool,
    pub fix_kamikaze: bool,
    pub fix_mfind: bool,
    pub fix_seeinvis: bool,
    pub fix_regen: bool,
    pub fix_flytrap: bool,
    pub fix_magic_missile: bool,
    pub fix_relocate_dest: bool,
}

impl Default for Options {
    fn default() -> Self {
        Self {
            terse: false,
            jump: false,
            see_floor: true,
            passgo: false,
            fruit: "slime-mold".into(),
            name: "Rodney".into(),
            inv_describe: true,
            inven: "overwrite".into(),
            flush: false,
            tombstone: true,
            file: "rogue.save".into(),
            unicode_input: true,
            fix_player_isrun: false,
            fix_wraith_drain: false,
            fix_passage12: false,
            fix_treasure_overlap: false,
            fix_kamikaze: false,
            fix_mfind: false,
            fix_seeinvis: false,
            fix_regen: false,
            fix_flytrap: false,
            fix_magic_missile: false,
            fix_relocate_dest: false,
        }
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Stop {
    Quit,
    Saved,
    Killed(char),
    Won,
    Runaway,
    GeneratorEnded,
    RuleError(&'static str),
    RecursionError(String),
    Unsupported(&'static str),
}

#[derive(Debug, Clone)]
pub struct Runtime {
    pub options: Options,
    pub inventory: Inventory,
    pub knowledge: Knowledge,
    pub player: TimedPlayer,
    pub chase: Chase,
    pub motion: crate::movement::Movement,
    pub battle: crate::battle::BattleState,
    pub ending: Option<crate::ending::Ending>,
    pub events: Vec<(&'static str, Vec<(&'static str, crate::messages::Value)>)>,
    pub strength: i32,
    pub max_strength: i32,
    pub experience: i32,
    pub armor: i32,
    pub gold: i32,
    pub no_move: i32,
    pub damage: String,
    pub timers: Schedule,
    pub io: Messages,
    pub status: StatusCache,
    pub turn: i32,
    pub last_score: i32,
    pub stat_msg: bool,
    pub format_buffer: String,
    pub explicit_quit: bool,
    pub cmd_remaining: i32,
    pub previous_command: char,
    pub previous_direction: char,
    pub last_command: char,
    pub last_direction: char,
    pub saved_delta: Coord,
    pub dir_key: char,
    pub direction: char,
    pub listing: crate::item_commands::Listing,
    pub zap_bolt: crate::items::Item,
    pub create_pos: Coord,
    pub command_start: (usize, usize),
    pub key_position: (usize, usize),
    pub count_key: char,
    pub new_count: bool,
    pub again: bool,
    pub move_on: bool,
}

impl Runtime {
    pub fn status_input(&self, level: &Level) -> Status {
        Status {
            depth: level.depth,
            gold: self.gold,
            hp: self.player.hp as i32,
            max_hp: self.player.max_hp as i32,
            strength: self.strength,
            max_strength: self.max_strength,
            armor_class: self
                .inventory
                .armor
                .and_then(|id| self.inventory.get(id))
                .map_or(self.armor, |o| o.arm),
            experience_level: self.player.level,
            experience: self.experience,
            hunger: self.player.hungry_state as usize,
        }
    }
}

#[derive(Debug, Clone)]
pub struct World {
    pub level: Level,
    pub sight: Perception,
    pub streams: Streams,
    pub runtime: Runtime,
}

pub struct Context<'a> {
    pub level: &'a mut Level,
    pub sight: &'a mut Perception,
    pub streams: &'a mut Streams,
    pub runtime: &'a mut Runtime,
}

impl MessageHost for Context<'_> {
    type End = Stop;
    fn messages(&mut self) -> &mut Messages {
        &mut self.runtime.io
    }
    fn screen(&mut self) -> &mut Screen {
        &mut self.sight.screen
    }
    fn look_for_more(&mut self) -> Result<(), Stop> {
        self.sight
            .look(self.level, false, self.streams, self.runtime)
    }
    fn quit_from_more(&mut self) -> Result<(), Stop> {
        messages::quit_sync(self)
    }
}

impl QuitHost for Context<'_> {
    fn explicit_quit_command(&self) -> bool {
        self.runtime.explicit_quit
    }
    fn quit_accepted(&mut self) -> Stop {
        Stop::Quit
    }
    fn quit_declined(&mut self) -> Result<(), Stop> {
        self.sight.screen.clear_to_end(Coord::default());
        self.draw_status();
        self.runtime.io.position = 0;
        self.runtime.chase.count = 0;
        self.runtime.chase.to_death = false;
        Ok(())
    }
}

impl Context<'_> {
    pub fn draw_status(&mut self) {
        let input = self.runtime.status_input(self.level);
        self.runtime
            .status
            .update(input, false, &mut self.sight.screen);
    }

    pub fn message(&mut self, text: &str, record: Record) -> Result<Outcome, Stop> {
        messages::show(self, text, Tag::Structured(record))
    }
}

impl PerceptionHost for Runtime {
    type Error = Stop;
    fn gaze(
        &mut self,
        sight: &mut Perception,
        level: &mut Level,
        streams: &mut Streams,
        gaze: Gaze,
    ) -> Result<(), Stop> {
        if gaze.extend {
            self.timers.lengthen(Function::Unconfuse, gaze.duration);
        } else if !self
            .timers
            .fuse(Function::Unconfuse, 0, gaze.duration, AFTER)
        {
            level.logs.push(LevelLog {
                turn: level.log_turn,
                depth: level.depth,
                kind: "daemon_overflow",
                pos: None,
                detail: "ran out of fuse slots".into(),
            });
        }
        let (name, mon) = if gaze.seen {
            (
                "the medusa",
                Record::new("mon").arg(
                    "name",
                    Record::new("w").arg("c", "monster").arg("s", "medusa"),
                ),
            )
        } else {
            (
                if self.options.terse {
                    "it"
                } else {
                    "something"
                },
                Record::new("mon")
                    .arg("unseen", true)
                    .arg("terse", self.options.terse),
            )
        };
        let mut host = Context {
            level,
            sight,
            streams,
            runtime: self,
        };
        messages::add(&mut host, name, Tag::Pending)?;
        if name != "it" {
            messages::add(&mut host, "'", Tag::Pending)?;
        }
        host.message(
            "s gaze has confused you",
            Record::new("gaze").arg("mon", mon),
        )?;
        Ok(())
    }
}

impl World {
    pub fn new(seed: i32, options: Options) -> Result<Self, Stop> {
        let mut streams = Streams::new(seed);
        let (items, pack) = ItemGenerator::start(&mut streams.game);
        let format_buffer = items.names.scrolls.last().unwrap().clone();
        let mut level = Level::new(items, 6, options.fix_passage12);
        level.fix_treasure_overlap = options.fix_treasure_overlap;
        let mut sight = Perception {
            jump: options.jump,
            see_floor: options.see_floor,
            ..Default::default()
        };
        let player = TimedPlayer {
            level: 1,
            hp: 12,
            max_hp: 12,
            food_left: 1300,
            terse: options.terse,
            fix_regen: options.fix_regen,
            fix_seeinvis: options.fix_seeinvis,
            ..Default::default()
        };
        let chase = Chase {
            fix_relocate_dest: options.fix_relocate_dest,
            ..Default::default()
        };
        let mut runtime = Runtime {
            options,
            inventory: Inventory::starting(pack),
            knowledge: Knowledge::default(),
            player,
            chase,
            motion: Default::default(),
            battle: Default::default(),
            ending: None,
            events: Vec::new(),
            strength: 16,
            max_strength: 16,
            experience: 0,
            armor: 10,
            gold: 0,
            no_move: 0,
            damage: "1x4".into(),
            timers: Schedule::default(),
            io: Messages::default(),
            status: StatusCache::default(),
            turn: 0,
            last_score: -1,
            stat_msg: false,
            format_buffer,
            explicit_quit: false,
            cmd_remaining: 0,
            previous_command: '\0',
            previous_direction: '\0',
            last_command: '\0',
            dir_key: '\0',
            direction: '\0',
            listing: Default::default(),
            zap_bolt: crate::items::Item::blank(0),
            create_pos: Coord::default(),
            last_direction: '\0',
            saved_delta: Coord::default(),
            command_start: (0, 0),
            key_position: (0, 0),
            count_key: '\0',
            new_count: false,
            again: false,
            move_on: false,
        };
        level.generate(1, &mut streams.game);
        sight.finish_level(&mut level, &mut streams, &mut runtime)?;
        runtime.timers.start(Function::Runners, 0, AFTER);
        runtime.timers.start(Function::Doctor, 0, AFTER);
        runtime
            .timers
            .fuse(Function::Swander, 0, streams.game.spread(70), AFTER);
        runtime.timers.start(Function::Stomach, 0, AFTER);
        Ok(Self {
            level,
            sight,
            streams,
            runtime,
        })
    }

    pub fn play(&mut self) {
        self.sight.old_pos = self.level.hero;
        self.sight.old_room = self.level.room_at(self.level.hero);
        self.runtime.io.begin_chunk("");
    }

    pub fn context(&mut self) -> Context<'_> {
        Context {
            level: &mut self.level,
            sight: &mut self.sight,
            streams: &mut self.streams,
            runtime: &mut self.runtime,
        }
    }

    pub fn prepare_input(&mut self) -> Result<(), Stop> {
        self.runtime.again = false;
        if self.runtime.chase.has_hit {
            messages::end(&mut self.context(), Tag::Pending)?;
            self.runtime.chase.has_hit = false;
        }
        self.context().sync_equipment();
        self.sight
            .look(&mut self.level, true, &mut self.streams, &mut self.runtime)?;
        if !self.sight.running {
            self.sight.door_stop = false;
        }
        self.context().draw_status();
        self.runtime.last_score = self.runtime.gold;
        self.runtime.motion.take = 0;
        self.sight.after = true;
        Ok(())
    }
}
