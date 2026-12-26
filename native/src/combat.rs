//! Combat arithmetic from fight.c, misc.c, and monsters.c.
use crate::rng::Rng;

pub(crate) const STR_PLUS: [i32; 32] = [
    -7, -6, -5, -4, -3, -2, -1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 2, 2, 2, 2,
    2, 2, 3,
];
pub(crate) const ADD_DAM: [i32; 32] = [
    -7, -6, -5, -4, -3, -2, -1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 2, 3, 3, 4, 5, 5, 5, 5, 5, 5, 5,
    5, 5, 6,
];
pub const E_LEVELS: [i64; 21] = [
    10, 20, 40, 80, 160, 320, 640, 1300, 2600, 5200, 13000, 26000, 50000, 100000, 200000, 400000,
    800000, 2000000, 4000000, 8000000, 0,
];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Ring {
    Other,
    Protection(i32),
    Strength(i32),
    Accuracy(i32),
    Damage(i32),
}

#[derive(Clone, Copy, Debug)]
pub struct Weapon<'a> {
    pub uid: u64,
    pub kind: i32,
    pub hit_plus: i32,
    pub damage_plus: i32,
    pub damage: &'a str,
    pub thrown_damage: &'a str,
    pub launcher: i32,
    pub missile: bool,
}

#[derive(Clone, Copy, Debug)]
pub struct Equipment<'a> {
    pub wielded: Option<Weapon<'a>>,
    pub armor: Option<i32>,
    pub rings: [Ring; 2],
}

#[derive(Clone, Copy, Debug)]
pub struct Attacker<'a> {
    pub player: bool,
    pub level: i32,
    pub strength: u8,
    pub damage: &'a str,
}

#[derive(Clone, Copy, Debug)]
pub struct Defender {
    pub player: bool,
    pub armor: i32,
    pub running: bool,
}

#[derive(Clone, Copy, Debug, Default)]
pub struct CombatFlags {
    pub fix_player_isrun: bool,
    pub player_no_command: i32,
    /// The target's ISRUN state sampled *before* fight() calls runto().
    pub target_was_running: bool,
}

#[derive(Debug, Default, PartialEq, Eq)]
pub struct AttackResult {
    /// A successful zero-damage attack still triggers monster special effects.
    pub hit: bool,
    pub damage: i64,
}

pub fn swing(rng: &mut Rng, attacker_level: i32, defender_armor: i32, hit_plus: i32) -> bool {
    i64::from(rng.rnd(20)) + i64::from(hit_plus)
        >= 20 - i64::from(attacker_level) - i64::from(defender_armor)
}

fn atoi(text: &str) -> i32 {
    let text = text.trim_start_matches([' ', '\t', '\n', '\r', '\x0c', '\x0b']);
    let mut bytes = text.bytes().peekable();
    let negative = bytes.next_if(|ch| *ch == b'-').is_some();
    if !negative {
        bytes.next_if(|ch| *ch == b'+');
    }
    let number = bytes
        .take_while(u8::is_ascii_digit)
        .fold(0, |number: i32, digit| {
            number * 10 + i32::from(digit - b'0')
        });
    if negative { -number } else { number }
}

pub fn roll_em(
    rng: &mut Rng,
    attacker: Attacker<'_>,
    defender: Defender,
    weapon: Option<Weapon<'_>>,
    equipment: Equipment<'_>,
    hurled: bool,
    flags: CombatFlags,
) -> AttackResult {
    let mut damage = attacker.damage;
    let mut hit_plus = 0;
    let mut damage_plus = 0;
    if let Some(weapon) = weapon {
        damage = weapon.damage;
        hit_plus = weapon.hit_plus;
        damage_plus = weapon.damage_plus;
        if equipment.wielded.is_some_and(|w| w.uid == weapon.uid) {
            for ring in equipment.rings {
                match ring {
                    Ring::Accuracy(plus) => hit_plus += plus,
                    Ring::Damage(plus) => damage_plus += plus,
                    _ => {}
                }
            }
        }
        if hurled {
            if let Some(bow) = equipment
                .wielded
                .filter(|bow| weapon.missile && bow.kind == weapon.launcher)
            {
                damage = weapon.thrown_damage;
                hit_plus += bow.hit_plus;
                damage_plus += bow.damage_plus;
            } else if weapon.launcher < 0 {
                damage = weapon.thrown_damage;
            }
        }
    }
    let vulnerable = if flags.fix_player_isrun && defender.player {
        flags.player_no_command > 0
    } else if flags.fix_player_isrun && attacker.player {
        !flags.target_was_running
    } else {
        !defender.running
    };
    if vulnerable {
        hit_plus += 4;
    }
    let mut armor = defender.armor;
    if defender.player {
        armor = equipment.armor.unwrap_or(armor);
        for ring in equipment.rings {
            if let Ring::Protection(plus) = ring {
                armor -= plus;
            }
        }
    }
    let strength = usize::from(attacker.strength);
    let mut outcome = AttackResult::default();
    // Python searches for the next 'x', then searches for '/' from just after it.
    // Splitting on '/' first changes what malformed components consume.
    let mut rest = damage;
    while let Some((dice_text, after_x)) = rest.split_once('x') {
        let dice = atoi(dice_text);
        let sides = atoi(after_x);
        if swing(rng, attacker.level, armor, hit_plus + STR_PLUS[strength]) {
            let rolled = rng.roll(dice, sides);
            outcome.hit = true;
            outcome.damage +=
                (rolled + i64::from(damage_plus) + i64::from(ADD_DAM[strength])).max(0);
        }
        match after_x.split_once('/') {
            Some((_, next)) => rest = next,
            None => break,
        }
    }
    outcome
}

pub fn save_throw(rng: &mut Rng, which: i32, level: i32) -> bool {
    rng.roll(1, 20) >= i64::from(14 + which - level.div_euclid(2))
}

pub fn save(rng: &mut Rng, mut which: i32, player_level: i32, rings: [Ring; 2]) -> bool {
    if which == 3 {
        // VS_MAGIC
        for ring in rings {
            if let Ring::Protection(plus) = ring {
                which -= plus;
            }
        }
    }
    save_throw(rng, which, player_level)
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct LevelChange {
    pub new_level: i32,
    /// Add to current and maximum HP; emit level.welcome only when this level increased.
    pub hp_gain: i64,
}

pub fn check_level(rng: &mut Rng, experience: i64, previous_level: i32) -> LevelChange {
    let thresholds = &E_LEVELS[..E_LEVELS.len() - 1];
    let new_level = thresholds.partition_point(|&threshold| threshold <= experience) as i32 + 1;
    let hp_gain = rng.roll(new_level - previous_level, 10);
    LevelChange { new_level, hp_gain }
}

/// At level 21 the sentinel is zero and a raise-level potion gives one XP.
pub fn raise_level(rng: &mut Rng, previous_level: i32) -> (i64, LevelChange) {
    let experience = E_LEVELS[(previous_level - 1) as usize] + 1;
    (experience, check_level(rng, experience, previous_level))
}

pub fn add_str(strength: i32, amount: i32) -> i32 {
    (i64::from(strength) + i64::from(amount)).clamp(3, 31) as i32
}

pub fn change_strength(strength: i32, maximum: i32, amount: i32, rings: [Ring; 2]) -> (i32, i32) {
    if amount == 0 {
        return (strength, maximum);
    }
    let new_strength = add_str(strength, amount);
    let mut underlying = new_strength;
    for ring in rings {
        if let Ring::Strength(plus) = ring {
            underlying = add_str(underlying, -plus);
        }
    }
    (new_strength, maximum.max(underlying))
}

pub fn goldcalc(rng: &mut Rng, dungeon_level: i32) -> i32 {
    rng.rnd(50 + 10 * dungeon_level) + 2
}
