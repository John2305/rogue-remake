//! Potions and the map overlay shared by detection items.
use crate::commands::Session;
use crate::daemons::{AFTER, BEFORE, Function};
use crate::dungeon::{Coord, HEIGHT, WIDTH};
use crate::input::{ItemFilter, Request};
use crate::item_commands::{equipment::cell, word};
use crate::item_tables::ARMOR_CLASS;
use crate::items::Item;
use crate::level::LevelLog;
use crate::messages::Record;
use crate::world::{Stop, World};

const HALLUCINATING: i32 = 0o4000;
const DETECT: i32 = 0o40000;

impl World {
    pub(crate) fn look_now(&mut self, wake: bool) -> Result<(), Stop> {
        self.sight
            .look(&mut self.level, wake, &mut self.streams, &mut self.runtime)
    }

    fn potion_fuse(&mut self, func: Function, arg: i32, time: i32, phase: i32) {
        if !self.runtime.timers.fuse(func, arg, time, phase) {
            self.level.logs.push(LevelLog {
                depth: self.level.depth,
                turn: self.level.log_turn,
                kind: "daemon_overflow",
                pos: None,
                detail: "ran out of fuse slots".into(),
            });
        }
    }

    fn has_fuse(&self, func: Function) -> bool {
        self.runtime
            .timers
            .slots
            .iter()
            .any(|s| s.phase != 0 && s.function == Some(func))
    }

    fn stairs_seen(&self) -> bool {
        let pos = self.level.stairs;
        if self.sight.screen.get(pos) == '%' || self.level.hero == pos {
            return true;
        }
        self.level.monster_cells[cell(pos).unwrap()]
            .and_then(|id| self.level.monsters.iter().find(|m| m.uid == id))
            .is_some_and(|m| {
                (self.level.see_monster(m) && m.flags & 0o20000 != 0)
                    || (self.level.player_flags & DETECT != 0 && m.old_char == b'%')
            })
    }
}

impl Session {
    pub(crate) fn known(&self, class: u8, which: usize) {
        self.with(|w| {
            w.runtime
                .knowledge
                .identify_mut(class, which)
                .unwrap()
                .known = true
        });
    }

    pub(crate) fn trip(&self) -> bool {
        self.with(|w| w.level.player_flags & HALLUCINATING != 0)
    }

    pub(crate) async fn show_marks(
        &self,
        text: &str,
        id: &'static str,
        marks: &[Coord],
        ch: char,
    ) -> Result<(), Stop> {
        let mut rows = [[' '; WIDTH]; HEIGHT];
        for p in marks {
            if cell(*p).is_some() {
                rows[p.y as usize][p.x as usize] = ch;
            }
        }
        for (target, source) in rows[0].iter_mut().zip(text.chars()) {
            *target = source;
        }
        let mut request = Request::new("more", String::new());
        request.lines = rows.iter().map(|b| b.iter().collect()).collect();
        request.line_records = vec![None; HEIGHT];
        request.line_records[0] = Some(Record::new(id));
        self.wait_for(' ', request).await
    }

    fn pot_nothing(&self) -> Result<(), Stop> {
        if self.trip() {
            self.simple(
                "pot.nothing.halu",
                "you have a normal feeling for a moment, then it passes",
            )
        } else {
            self.simple(
                "pot.nothing",
                "you have a strange feeling for a moment, then it passes",
            )
        }
    }

    fn timed_potion(&self, which: usize, know: bool) -> Result<(), Stop> {
        let (flag, func, time) = match which {
            0 => (0o1000, Function::Unconfuse, 20),
            1 => (HALLUCINATING, Function::ComeDown, 850),
            4 => (2, Function::Unsee, 850),
            12 => (4, Function::Sight, 850),
            13 => (8, Function::Land, 30),
            _ => unreachable!(),
        };
        self.with(|w| {
            w.runtime.knowledge.potions[which].known |= know;
            let t = w.streams.game.spread(time);
            if w.level.player_flags & flag == 0 {
                w.level.player_flags |= flag;
                w.potion_fuse(func, 0, t, AFTER);
                w.look_now(false)?;
            } else {
                w.runtime.timers.lengthen(func, t);
            }
            Ok::<_, Stop>(())
        })?;
        if which == 4 {
            let (text, fruit) = self.with(|w| {
                (
                    w.runtime.format_buffer.clone(),
                    w.runtime.options.fruit.clone(),
                )
            });
            return self.message(
                &text,
                Record::new("pot.seeinvis").arg("fruit", word("fruit", &fruit)),
            );
        }
        let (id, text) = match (which, self.trip()) {
            (0, true) => ("pot.confuse.halu", "what a tripy feeling!"),
            (0, false) => ("pot.confuse", "wait, what's going on here. Huh? What? Who?"),
            (1, true) => ("pot.lsd.halu", "Oh, wow!  Everything seems so cosmic!"),
            (1, false) => ("pot.lsd", "Oh, wow!  Everything seems so cosmic!"),
            (12, true) => ("pot.blind.halu", "oh, bummer!  Everything is dark!  Help!"),
            (12, false) => ("pot.blind", "a cloak of darkness falls around you"),
            (13, true) => ("pot.levit.halu", "oh, wow!  You're floating in the air!"),
            (13, false) => ("pot.levit", "you start to float in the air"),
            _ => unreachable!(),
        };
        self.simple(id, text)
    }

    pub(crate) async fn quaff(&self) -> Result<(), Stop> {
        let Some(uid) = self.choose_item("quaff", ItemFilter::Class('!')).await? else {
            return Ok(());
        };
        let item = self.item_copy(uid);
        if item.class != b'!' {
            return self.variant(
                "quaff.bad",
                "yuk! Why would you want to drink that?",
                "that's undrinkable",
            );
        }
        self.with(|w| {
            if w.runtime.inventory.weapon == Some(uid) {
                w.runtime.inventory.weapon = None;
            }
        });
        let trip = self.trip();
        self.consume(uid);
        let kind = item.which;
        match kind {
            0 => self.timed_potion(kind, !trip)?,
            1 => {
                if !trip {
                    self.with(|w| {
                        if w.level.player_flags & DETECT != 0 {
                            w.sight
                                .turn_see(&mut w.level, false, &mut w.streams.display);
                        }
                        w.potion_fuse(Function::Visuals, 0, -1, BEFORE);
                        w.level.seen_stairs = w.stairs_seen();
                    });
                }
                self.timed_potion(kind, true)?;
            }
            2 => {
                self.known(b'!', kind);
                let protected = self.with(|w| {
                    w.runtime
                        .inventory
                        .rings
                        .iter()
                        .flatten()
                        .any(|id| w.runtime.inventory.get(*id).is_some_and(|x| x.which == 2))
                });
                if protected {
                    self.simple("pot.poison.sust", "you feel momentarily sick")?;
                } else {
                    self.with(|w| {
                        let loss = -(w.streams.game.rnd(3) + 1);
                        w.context().change_player_strength(loss);
                    });
                    self.simple("pot.poison", "you feel very sick now")?;
                    self.with(|w| w.timed_effect(Function::ComeDown, 0))?;
                }
            }
            3 => {
                self.known(b'!', kind);
                self.with(|w| w.context().change_player_strength(1));
                self.simple(
                    "pot.strength",
                    "you feel stronger, now.  What bulging muscles!",
                )?;
            }
            4 => {
                let show = self.with(|w| {
                    w.runtime.format_buffer =
                        format!("this potion tastes like {} juice", w.runtime.options.fruit);
                    let prior = w.level.player_flags & 2 != 0;
                    if w.runtime.options.fix_seeinvis && prior && !w.has_fuse(Function::Unsee) {
                        w.level.player_flags &= !2;
                        false
                    } else {
                        prior
                    }
                });
                self.timed_potion(kind, false)?;
                if !show {
                    self.with(|w| w.context().invis_on());
                }
                self.with(|w| w.timed_effect(Function::Sight, 0))?;
            }
            5 | 9 => {
                self.known(b'!', kind);
                self.with(|w| {
                    let p = &mut w.runtime.player;
                    p.hp += w.streams.game.roll(p.level, if kind == 5 { 4 } else { 8 });
                    if p.hp > p.max_hp {
                        if kind == 9 && p.hp > p.max_hp + i64::from(p.level) + 1 {
                            p.max_hp += 1;
                        }
                        p.max_hp += 1;
                        p.hp = p.max_hp;
                    }
                });
                self.with(|w| w.timed_effect(Function::Sight, 0))?;
                if kind == 9 {
                    self.with(|w| w.timed_effect(Function::ComeDown, 0))?;
                    self.simple("pot.xheal", "you begin to feel much better")?;
                } else {
                    self.simple("pot.heal", "you begin to feel better")?;
                }
            }
            6 => {
                let (shows, fix) = self.with(|w| {
                    w.level.player_flags |= DETECT;
                    let fix = w.runtime.options.fix_mfind;
                    if fix && w.has_fuse(Function::TurnSee) {
                        w.runtime.timers.lengthen(Function::TurnSee, 20);
                    } else {
                        w.potion_fuse(Function::TurnSee, 1, 20, AFTER);
                    }
                    (
                        w.sight
                            .turn_see(&mut w.level, false, &mut w.streams.display),
                        fix,
                    )
                });
                if !shows {
                    self.pot_nothing()?;
                } else if fix {
                    self.known(b'!', kind);
                }
            }
            7 => {
                let marks = self.with(|w| {
                    let mut marks = Vec::new();
                    if !w.level.objects.is_empty() {
                        marks.extend(w.level.objects.iter().filter(|i| magic(i)).map(|i| i.pos));
                        for m in &w.level.monsters {
                            marks.extend(m.pack.iter().filter(|i| magic(i)).map(|_| m.pos));
                        }
                    }
                    marks
                });
                if marks.is_empty() {
                    self.pot_nothing()?;
                } else {
                    self.known(b'!', kind);
                    self.show_marks(
                        "You sense the presence of magic on this level.--More--",
                        "pot.magic",
                        &marks,
                        '$',
                    )
                    .await?;
                }
            }
            8 => {
                self.known(b'!', kind);
                self.simple("pot.raise", "you suddenly feel much more skillful")?;
                self.with(|w| {
                    let p = &mut w.runtime.player;
                    let (xp, change) = crate::combat::raise_level(&mut w.streams.game, p.level);
                    let before = p.level;
                    w.runtime.experience = xp as i32;
                    p.level = change.new_level;
                    p.max_hp += change.hp_gain;
                    p.hp += change.hp_gain;
                    let new = p.level;
                    if new > before {
                        w.context().message(
                            &format!("welcome to level {new}"),
                            Record::new("level.welcome").arg("n", new),
                        )?;
                    }
                    Ok::<_, Stop>(())
                })?;
            }
            10 => {
                self.known(b'!', kind);
                self.after(false);
                if self.with(|w| w.add_haste(true))? {
                    self.simple("pot.haste", "you feel yourself moving much faster")?;
                }
            }
            11 => {
                self.with(|w| {
                    let r = &mut w.runtime;
                    let bonuses = r.inventory.rings.map(|id| {
                        id.and_then(|id| r.inventory.get(id))
                            .filter(|ring| ring.which == 1)
                            .map(|ring| ring.arm)
                    });
                    for b in bonuses.iter().flatten() {
                        r.strength = crate::combat::add_str(r.strength, -b);
                    }
                    r.strength = r.strength.max(r.max_strength);
                    for b in bonuses.iter().flatten() {
                        r.strength = crate::combat::add_str(r.strength, *b);
                    }
                });
                self.simple(
                    "pot.restore",
                    "hey, this tastes great.  It make you feel warm all over",
                )?;
            }
            12 | 13 => self.timed_potion(kind, true)?,
            _ => unreachable!(),
        }
        self.with(|w| w.context().draw_status());
        self.call_it(b'!', kind).await
    }
}

fn magic(item: &Item) -> bool {
    match item.class {
        b']' => item.flags & 0o40 != 0 || item.arm != ARMOR_CLASS[item.which],
        b')' => item.hit != 0 || item.damage_bonus != 0,
        class => matches!(class, b'!' | b'?' | b'/' | b'=' | b','),
    }
}
