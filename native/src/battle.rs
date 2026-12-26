//! Attacks and monster special effects on the live native world.
use crate::chase::ChaseContext;
use crate::combat::{self, Attacker, CombatFlags, Defender, Equipment, Ring, Weapon};
use crate::command_text::MONSTER_NAMES;
use crate::dungeon::{Coord, HEIGHT, RoomId, WIDTH};
use crate::inventory::{NameOptions, Taken};
use crate::item_tables::{ARMOR_CLASS, RAINBOW, WEAP_INFO};
use crate::items::Item;
use crate::level::LevelLog;
use crate::messages::{self, Record, Tag, Value};
use crate::world::{Context, Stop};

const HITS: [&str; 8] = [
    " scored an excellent hit on ",
    " hit ",
    " have injured ",
    " swing and hit ",
    " scored an excellent hit on ",
    " hit ",
    " has injured ",
    " swings and hits ",
];
const MISSES: [&str; 8] = [
    " miss",
    " swing and miss",
    " barely miss",
    " don't hit",
    " misses",
    " swings and misses",
    " barely misses",
    " doesn't hit",
];

#[derive(Clone, Debug, Default)]
pub struct BattleState {
    pub vf_hit: i32,
    pub max_hit: i64,
    pub fix_target_running: bool,
    pub fall_pos: Coord,
}

#[derive(Clone, Debug)]
pub struct MonsterName {
    pub text: String,
    pub record: Record,
}

fn word(category: &'static str, name: &str) -> Record {
    Record::new("w").arg("c", category).arg("s", name)
}

fn weapon(o: &Item) -> Weapon<'_> {
    Weapon {
        uid: u64::from(o.uid),
        kind: o.which as i32,
        hit_plus: o.hit,
        damage_plus: o.damage_bonus,
        damage: &o.damage,
        thrown_damage: &o.hurled,
        launcher: o.launcher,
        missile: o.flags & 4 != 0,
    }
}

fn magic(o: &Item) -> bool {
    match o.class {
        b']' => o.flags & 0o40 != 0 || o.arm != ARMOR_CLASS[o.which],
        b')' => o.hit != 0 || o.damage_bonus != 0,
        b'!' | b'?' | b'/' | b'=' | b',' => true,
        _ => false,
    }
}

impl Context<'_> {
    fn monster_index(&self, uid: u32) -> usize {
        self.level
            .monsters
            .iter()
            .position(|m| m.uid == uid)
            .expect("monster is on this level")
    }

    pub fn monster_name(&mut self, uid: u32) -> MonsterName {
        let m = &self.level.monsters[self.monster_index(uid)];
        let player = self.level.player_flags;
        if !self.level.see_monster(m) && player & 0o40000 == 0 {
            let terse = self.runtime.options.terse;
            return MonsterName {
                text: if terse { "it" } else { "something" }.into(),
                record: Record::new("mon").arg("unseen", true).arg("terse", terse),
            };
        }
        let idx = if player & 0o4000 != 0 {
            let glyph = self.sight.screen.get(m.pos);
            if glyph.is_ascii_uppercase() {
                glyph as usize - 'A' as usize
            } else {
                self.streams.display.rnd(26) as usize
            }
        } else {
            (m.kind - b'A') as usize
        };
        let name = MONSTER_NAMES[idx];
        MonsterName {
            text: format!("the {name}"),
            record: Record::new("mon").arg("name", word("monster", name)),
        }
    }

    fn combat_rings(&self) -> [Ring; 2] {
        let pack = &self.runtime.inventory;
        pack.rings.map(|uid| match uid.and_then(|id| pack.get(id)) {
            Some(o) => match o.which {
                0 => Ring::Protection(o.arm),
                1 => Ring::Strength(o.arm),
                7 => Ring::Accuracy(o.arm),
                8 => Ring::Damage(o.arm),
                _ => Ring::Other,
            },
            None => Ring::Other,
        })
    }

    pub fn player_save(&mut self, which: i32) -> bool {
        let rings = self.combat_rings();
        combat::save(
            &mut self.streams.game,
            which,
            self.runtime.player.level,
            rings,
        )
    }

    pub fn change_player_strength(&mut self, amount: i32) {
        (self.runtime.strength, self.runtime.max_strength) = combat::change_strength(
            self.runtime.strength,
            self.runtime.max_strength,
            amount,
            self.combat_rings(),
        );
    }

    fn hit_rolls(
        &mut self,
        i: usize,
        player_attacks: bool,
        w: Option<&Item>,
        hurled: bool,
    ) -> bool {
        let rings = self.combat_rings();
        let pack = &self.runtime.inventory;
        let gear = Equipment {
            rings,
            armor: pack.armor.and_then(|id| pack.get(id)).map(|o| o.arm),
            wielded: pack.weapon.and_then(|id| pack.get(id)).map(weapon),
        };
        let m = &self.level.monsters[i];
        let (att, def) = if player_attacks {
            (
                Attacker {
                    player: true,
                    level: self.runtime.player.level,
                    strength: self.runtime.strength as u8,
                    damage: &self.runtime.damage,
                },
                Defender {
                    player: false,
                    armor: m.armor,
                    running: m.flags & 0o20000 != 0,
                },
            )
        } else {
            (
                Attacker {
                    player: false,
                    level: m.level,
                    strength: m.strength as u8,
                    damage: &m.damage,
                },
                Defender {
                    player: true,
                    armor: self.runtime.armor,
                    running: self.level.player_flags & 0o20000 != 0,
                },
            )
        };
        let state = &mut self.runtime.battle;
        let flags = CombatFlags {
            fix_player_isrun: self.runtime.options.fix_player_isrun,
            player_no_command: self.runtime.player.no_command,
            target_was_running: state.fix_target_running,
        };
        let hit = combat::roll_em(
            &mut self.streams.game,
            att,
            def,
            w.map(weapon),
            gear,
            hurled,
            flags,
        );
        if player_attacks {
            self.level.monsters[i].hp -= hit.damage as i32;
        } else {
            self.runtime.player.hp -= hit.damage;
        }
        hit.hit
    }

    fn combat_message(&mut self, id: &'static str, text: &str) -> Result<(), Stop> {
        self.message(text, Record::new(id)).map(|_| ())
    }

    fn pending(&mut self, text: &str) -> Result<(), Stop> {
        messages::add(self, text, Tag::Pending)
    }

    fn combat_end(&mut self) -> Result<(), Stop> {
        messages::end(self, Tag::Pending).map(|_| ())
    }

    fn combat_line(
        &mut self,
        mon: &MonsterName,
        player: bool,
        hit: bool,
        no_end: bool,
    ) -> Result<(), Stop> {
        if self.runtime.chase.to_death {
            return Ok(());
        }
        let mut subject = if player {
            "You".into()
        } else {
            mon.text.clone()
        };
        subject[..1].make_ascii_uppercase();
        self.pending(&subject)?;
        let terse = self.runtime.options.terse;
        let idx = if terse {
            0
        } else {
            self.streams.display.rnd(4) as usize
        } + if player { 0 } else { 4 };
        self.pending(if hit && terse {
            " hit"
        } else if hit {
            HITS[idx]
        } else {
            MISSES[idx]
        })?;
        if !terse {
            let target = if player { &mon.text } else { "you" };
            if hit {
                self.pending(target)?;
            } else {
                self.pending(&format!(" {target}"))?;
            }
        }
        let value = Value::Record(mon.record.clone());
        let i = if hit && terse {
            Value::None
        } else {
            Value::Number(idx as i64)
        };
        let rec = Record::new(if hit { "hit" } else { "miss" })
            .arg("er", if player { Value::None } else { value.clone() })
            .arg("ee", if player { value } else { Value::None })
            .arg("i", i)
            .arg("terse", terse);
        self.runtime.io.tag(Tag::Structured(rec));
        if !no_end {
            self.combat_end()?;
        }
        Ok(())
    }

    fn thrown_line(&mut self, o: &Item, name: &MonsterName, hit: bool) -> Result<(), Stop> {
        if self.runtime.chase.to_death {
            return Ok(());
        }
        let weapon = if o.class == b')' {
            let text = if o.which == 9 {
                self.runtime.knowledge.bolt_name.as_deref().unwrap_or("")
            } else {
                WEAP_INFO[o.which].name
            };
            let rec = Value::Record(word("weapon", text));
            self.pending(&format!(
                "the {text} {} ",
                if hit { "hits" } else { "misses" }
            ))?;
            rec
        } else {
            self.pending(if hit { "you hit " } else { "you missed " })?;
            Value::None
        };
        let rec = Record::new(if hit { "thunk" } else { "bounce" })
            .arg("weapon", weapon)
            .arg("mon", name.record.clone());
        messages::add(self, &name.text, Tag::Structured(rec))?;
        if !self.runtime.options.terse {
            self.combat_end()?;
        }
        Ok(())
    }

    fn reveal_xeroc(&mut self, i: usize) -> bool {
        let m = &mut self.level.monsters[i];
        if m.kind != b'X' || m.disguise == b'X' || self.level.player_flags & 4 != 0 {
            return false;
        }
        m.disguise = b'X';
        if self.level.player_flags & 0o4000 != 0 {
            self.sight.screen.put(
                m.pos,
                char::from(b'A' + self.streams.display.rnd(26) as u8),
                false,
            );
        }
        true
    }

    /// fight()
    pub fn player_attack(
        &mut self,
        pos: Coord,
        weapon: Option<Item>,
        thrown: bool,
    ) -> Result<bool, Stop> {
        let cell = ((0..WIDTH as i32).contains(&pos.x) && (0..HEIGHT as i32).contains(&pos.y))
            .then(|| (pos.y * WIDTH as i32 + pos.x) as usize);
        let Some(uid) = cell.and_then(|j| self.level.monster_cells[j]) else {
            self.level.logs.push(LevelLog {
                depth: self.level.depth,
                turn: self.level.log_turn,
                kind: "fight_nothing",
                pos: Some(pos),
                detail: "fight() found no monster".into(),
            });
            return Ok(false);
        };
        let i = self.monster_index(uid);
        self.runtime.chase.count = 0;
        self.runtime.chase.quiet = 0;
        self.runtime.player.quiet = 0;
        self.runtime.battle.fix_target_running = self.level.monsters[i].flags & 0o20000 != 0;
        ChaseContext {
            state: &mut self.runtime.chase,
            level: self.level,
            sight: self.sight,
            streams: self.streams,
        }
        .runto(pos);
        if self.reveal_xeroc(i) {
            if self.level.player_flags & 0o4000 != 0 {
                self.combat_message("xeroc.halu", "heavy!  That's a nasty critter!")?;
            } else {
                self.combat_message("xeroc", "wait!  That's a xeroc!")?;
            }
            if !thrown {
                return Ok(false);
            }
        }
        let name = self.monster_name(uid);
        self.runtime.chase.has_hit = self.runtime.options.terse && !self.runtime.chase.to_death;
        let hit = self.hit_rolls(i, true, weapon.as_ref(), thrown);
        if thrown {
            self.thrown_line(weapon.as_ref().expect("a hurl has an item"), &name, hit)?;
        } else {
            self.combat_line(&name, true, hit, self.runtime.options.terse)?;
        }
        if hit {
            let confuse = self.level.player_flags & 1 != 0;
            if confuse {
                self.level.monsters[i].flags |= 0o1000;
                self.level.player_flags &= !1;
                self.combat_end()?;
                self.runtime.chase.has_hit = false;
                let color = if self.level.player_flags & 0o4000 != 0 {
                    RAINBOW[self.streams.display.rnd(RAINBOW.len() as i32) as usize]
                } else {
                    "red"
                };
                self.message(
                    &format!("your hands stop glowing {color}"),
                    Record::new("fight.hands").arg("color", word("color", color)),
                )?;
            }
            if self.level.monsters[i].hp <= 0 {
                self.killed(uid, true)?;
            } else if confuse && self.level.player_flags & 4 == 0 {
                self.message(
                    &format!("{} appears confused", name.text),
                    Record::new("fight.confused").arg("mon", name.record),
                )?;
            }
        }
        Ok(hit)
    }
}

impl Context<'_> {
    pub fn remove_mon(&mut self, uid: u32, killed: bool) -> Result<(), Stop> {
        let i = self.monster_index(uid);
        let pos = self.level.monsters[i].pos;
        // Drop in pack order while the monster still occupies its square: fall may
        // update its old_char and the final screen write must use that updated value.
        while !self.level.monsters[i].pack.is_empty() {
            let mut obj = self.level.monsters[i].pack.remove(0);
            obj.pos = pos;
            if killed {
                self.fall(obj);
            }
        }
        let cell = (pos.y * WIDTH as i32 + pos.x) as usize;
        if self.level.monster_cells[cell] != Some(uid) {
            self.level.logs.push(LevelLog {
                depth: self.level.depth,
                turn: self.level.log_turn,
                kind: "overlap",
                pos: Some(pos),
                detail: "remove_mon: square holds another creature".into(),
            });
        }
        self.level.monster_cells[cell] = None;
        let m = self.level.monsters.remove(i);
        self.sight.screen.put(pos, char::from(m.old_char), false);
        if m.flags & 0o200 != 0 {
            self.runtime.chase.kamikaze = false;
            self.runtime.chase.to_death = false;
            if self.runtime.options.flush {
                self.runtime.io.pending_keys.clear();
            }
        }
        Ok(())
    }

    pub fn check_experience(&mut self) -> Result<(), Stop> {
        let previous = self.runtime.player.level;
        let change = combat::check_level(
            &mut self.streams.game,
            self.runtime.experience.into(),
            previous,
        );
        self.runtime.player.level = change.new_level;
        self.sight.player_level = change.new_level;
        if change.new_level > previous {
            self.runtime.player.hp += change.hp_gain;
            self.runtime.player.max_hp += change.hp_gain;
            self.message(
                &format!("welcome to level {}", change.new_level),
                Record::new("level.welcome").arg("n", change.new_level),
            )?;
        }
        Ok(())
    }

    pub fn killed(&mut self, uid: u32, print: bool) -> Result<(), Stop> {
        let i = self.monster_index(uid);
        let m = &self.level.monsters[i];
        self.runtime.experience += m.experience;
        match m.kind {
            b'F' => {
                self.level.player_flags &= !0o400;
                self.runtime.battle.vf_hit = 0;
                self.level.monster_damage[5] = "000x0".into();
            }
            b'L' => {
                if let Some(id) = m.room {
                    let previous = match id {
                        RoomId::Room(j) => self.level.dungeon.rooms[j].gold,
                        RoomId::Passage(j) => self.level.dungeon.passages[j].gold,
                    };
                    let (pos, success) = self.fallpos(m.pos, previous);
                    match id {
                        RoomId::Room(j) => self.level.dungeon.rooms[j].gold = pos,
                        RoomId::Passage(j) => self.level.dungeon.passages[j].gold = pos,
                    }
                    if success && self.level.depth >= self.level.max_depth {
                        let mut gold = Item::blank(self.level.allocate_uid());
                        gold.class = b'*';
                        gold.arm = combat::goldcalc(&mut self.streams.game, self.level.depth);
                        if self.player_save(3) {
                            for _ in 0..4 {
                                gold.arm +=
                                    combat::goldcalc(&mut self.streams.game, self.level.depth);
                            }
                        }
                        self.level.monsters[i].pack.insert(0, gold);
                    }
                }
            }
            _ => (),
        }
        let name = self.monster_name(uid);
        self.remove_mon(uid, true)?;
        if print {
            let cont = self.runtime.chase.has_hit;
            if cont {
                self.pending(".  Defeated ")?;
                self.runtime.chase.has_hit = false;
            } else {
                if !self.runtime.options.terse {
                    self.pending("you have ")?;
                }
                self.pending("defeated ")?;
            }
            self.message(
                &name.text,
                Record::new("defeated")
                    .arg("mon", name.record)
                    .arg("cont", cont)
                    .arg("terse", self.runtime.options.terse),
            )?;
        }
        self.check_experience()?;
        if self.runtime.options.flush {
            self.runtime.io.pending_keys.clear();
        }
        Ok(())
    }

    fn separator(&mut self) -> Result<(), Stop> {
        messages::add(self, ".  ", Tag::Structured(Record::new("sep")))
    }

    fn monster_special(&mut self, i: usize, name: &MonsterName) -> Result<bool, Stop> {
        let kind = self.level.monsters[i].kind;
        let uid = self.level.monsters[i].uid;
        let terse = self.runtime.options.terse;
        match kind {
            b'A' => self.rust_armor()?,
            b'I' => {
                self.level.player_flags &= !0o20000;
                if self.runtime.player.no_command == 0 {
                    self.pending("you are frozen")?;
                    if !terse {
                        self.pending(&format!(" by the {}", name.text))?;
                    }
                    messages::end(
                        self,
                        Tag::Structured(
                            Record::new("fight.frozen")
                                .arg("mon", name.record.clone())
                                .arg("terse", terse),
                        ),
                    )?;
                }
                self.runtime.player.no_command += self.streams.game.rnd(2) + 2;
                if self.runtime.player.no_command > 50 {
                    return Err(Stop::Killed('h'));
                }
            }
            b'R' if !self.player_save(0) => {
                let sustain = self
                    .runtime
                    .inventory
                    .rings
                    .iter()
                    .flatten()
                    .any(|&id| self.runtime.inventory.get(id).is_some_and(|o| o.which == 2));
                if !sustain {
                    self.change_player_strength(-1);
                    self.message(
                        if terse {
                            "a bite has weakened you"
                        } else {
                            "you feel a bite in your leg and now feel weaker"
                        },
                        Record::new("bite.weaker").arg("terse", terse),
                    )?;
                } else if !self.runtime.chase.to_death {
                    self.message(
                        if terse {
                            "bite has no effect"
                        } else {
                            "a bite momentarily weakens you"
                        },
                        Record::new("bite.sust").arg("terse", terse),
                    )?;
                }
            }
            b'W' | b'V' => {
                if self.streams.game.rnd(100) < if kind == b'W' { 15 } else { 30 } {
                    let sides = if kind == b'W' {
                        if self.runtime.experience == 0 {
                            return Err(Stop::Killed('W'));
                        }
                        self.runtime.player.level -= 1;
                        let lvl = self.runtime.player.level;
                        self.runtime.experience = if lvl == 0 {
                            self.runtime.player.level = 1;
                            0
                        } else if self.runtime.options.fix_wraith_drain {
                            if lvl >= 2 {
                                (combat::E_LEVELS[(lvl - 2) as usize] + 1) as i32
                            } else {
                                1
                            }
                        } else {
                            (combat::E_LEVELS[(lvl - 1) as usize] + 1) as i32
                        };
                        self.sight.player_level = self.runtime.player.level;
                        10
                    } else {
                        3
                    };
                    let fewer = self.streams.game.roll(1, sides);
                    self.runtime.player.hp = (self.runtime.player.hp - fewer).max(1);
                    self.runtime.player.max_hp -= fewer;
                    if self.runtime.player.max_hp <= 0 {
                        return Err(Stop::Killed(char::from(kind)));
                    }
                    self.combat_message("fight.drain", "you suddenly feel weaker")?;
                }
            }
            b'F' => {
                self.level.player_flags |= 0o400;
                self.runtime.battle.vf_hit += 1;
                let dice = format!("{}x1", self.runtime.battle.vf_hit);
                if self.runtime.options.fix_flytrap {
                    self.level.monsters[i].damage = dice;
                } else {
                    self.level.monster_damage[5] = dice;
                }
                self.runtime.player.hp -= 1;
                if self.runtime.player.hp <= 0 {
                    return Err(Stop::Killed('F'));
                }
            }
            b'L' => {
                let purse = self.runtime.gold;
                self.runtime.gold -= combat::goldcalc(&mut self.streams.game, self.level.depth);
                if !self.player_save(3) {
                    for _ in 0..4 {
                        self.runtime.gold -=
                            combat::goldcalc(&mut self.streams.game, self.level.depth);
                    }
                }
                self.runtime.gold = self.runtime.gold.max(0);
                self.remove_mon(uid, false)?;
                if self.runtime.gold != purse {
                    self.combat_message("fight.purse", "your purse feels lighter")?;
                }
                return Ok(true);
            }
            b'N' => {
                let pack = &self.runtime.inventory;
                let mut selected = None;
                let mut n = 0;
                for o in &pack.items {
                    let id = Some(o.uid);
                    if id != pack.armor
                        && id != pack.weapon
                        && !pack.rings.contains(&id)
                        && magic(o)
                    {
                        n += 1;
                        if self.streams.game.rnd(n) == 0 {
                            selected = id;
                        }
                    }
                }
                if let Some(target) = selected {
                    let pos = self.level.monsters[i].pos;
                    if let Some(id) =
                        self.level.monster_cells[(pos.y * WIDTH as i32 + pos.x) as usize]
                    {
                        self.remove_mon(id, false)?;
                    } else {
                        self.level.logs.push(LevelLog {
                            depth: self.level.depth,
                            turn: self.level.log_turn,
                            kind: "remove_nothing",
                            pos: Some(pos),
                            detail: "remove_mon() with no monster".into(),
                        });
                    }
                    let inv = &mut self.runtime.inventory;
                    let item = match inv
                        .leave(target, false, false, &mut self.level.last_uid)
                        .unwrap()
                    {
                        Taken::Detached(o) => o,
                        Taken::StillInPack(id) => inv.get(id).unwrap().clone(),
                    };
                    let name = inv.name(
                        &item,
                        &self.runtime.knowledge,
                        &self.level.items.names,
                        NameOptions {
                            fruit: &self.runtime.options.fruit,
                            terse,
                            describe: self.runtime.options.inv_describe,
                        },
                        true,
                    );
                    self.runtime.format_buffer = name.text.clone();
                    self.message(
                        &format!("she stole {}!", name.text),
                        Record::new("fight.stole").arg("item", name.record),
                    )?;
                    return Ok(true);
                }
            }
            _ => (),
        }
        Ok(false)
    }

    /// attack()
    pub fn monster_attack(&mut self, uid: u32) -> Result<bool, Stop> {
        let i = self.monster_index(uid);
        let m = &self.level.monsters[i];
        self.sight.running = false;
        self.runtime.chase.count = 0;
        self.runtime.chase.quiet = 0;
        self.runtime.player.quiet = 0;
        if self.runtime.chase.to_death && m.flags & 0o200 == 0 {
            self.runtime.chase.to_death = false;
            self.runtime.chase.kamikaze = false;
        }
        let kind = m.kind;
        self.reveal_xeroc(i);
        let name = self.monster_name(uid);
        let old_hp = self.runtime.player.hp;
        let mut gone = false;
        if self.hit_rolls(i, false, None, false) {
            if kind != b'I' {
                if self.runtime.chase.has_hit {
                    self.separator()?;
                }
                self.combat_line(&name, false, true, false)?;
            } else if self.runtime.chase.has_hit {
                self.combat_end()?;
            }
            self.runtime.chase.has_hit = false;
            if self.runtime.player.hp <= 0 {
                return Err(Stop::Killed(char::from(kind)));
            }
            if !self.runtime.chase.kamikaze {
                self.runtime.battle.max_hit = self
                    .runtime
                    .battle
                    .max_hit
                    .max(old_hp - self.runtime.player.hp);
                if self.runtime.player.hp <= self.runtime.battle.max_hit {
                    self.runtime.chase.to_death = false;
                }
            }
            if self.level.monsters[i].flags & 0o10 == 0 {
                gone = self.monster_special(i, &name)?;
            }
        } else if kind != b'I' {
            if self.runtime.chase.has_hit {
                self.separator()?;
                self.runtime.chase.has_hit = false;
            }
            if kind == b'F' {
                self.runtime.player.hp -= i64::from(self.runtime.battle.vf_hit);
                if self.runtime.player.hp <= 0 {
                    return Err(Stop::Killed('F'));
                }
            }
            self.combat_line(&name, false, false, false)?;
        }
        if self.runtime.options.flush && !self.runtime.chase.to_death {
            self.runtime.io.pending_keys.clear();
        }
        self.runtime.chase.count = 0;
        self.draw_status();
        Ok(gone)
    }
}
