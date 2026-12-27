//! The tables of the game: monsters, weapons, armour and how often each item turns up.
use super::{MonInfo, WeapInfo};
pub const ISGREED: i32 = 0o000040;
pub const ISINVIS: i32 = 0o002000;
pub const ISMEAN: i32 = 0o004000;
pub const ISREGEN: i32 = 0o010000;
pub const ISFLY: i32 = 0o040000;
pub const AMULETLEVEL: i32 = 26;
pub const MAXPACK: i32 = 23;
pub const PLAYER_BASE_ARM: i32 = 10;
pub const MONSTER_STR: i32 = 10;
pub const DRAGONSHOT: i32 = 5;
pub const BOLT_LENGTH: i32 = 6;
pub const VS_MAGIC: i32 = 3;
pub const BOW: i32 = 2;
pub const ARROW: i32 = 3;
pub const BORE_LEVEL: i32 = 50;
pub const LEATHER: i32 = 0;
pub const R_SUSTARM: i32 = 13;
pub const FLAME_MAX: i32 = 36;
pub const LVL_MONS: &str = "KEBSHIROZLCQANYFTWPXUMVGJD";
pub const PLAYER_FIST: &str = "1x4";
pub const ITEM_CHARS: &str = "!?:)],=/*";
pub const FOOD: char = ':';
pub const GOLD: char = '*';
pub const AMULET: char = ',';
pub const FLYERS: &str = "BKG";
pub const RANGED: &str = "D";
pub const SPECIAL_EQ: [(char, i32); 4] = [('R', 2), ('A', 6), ('W', 2), ('V', 1)];
pub const DRAIN_MAX: [(char, i32); 2] = [('W', 10), ('V', 3)];
pub const T_ARROW: i32 = 1;
pub const T_SLEEP: i32 = 2;
pub const T_BEAR: i32 = 3;
pub const T_TELEP: i32 = 4;
pub const T_DART: i32 = 5;
pub const T_RUST: i32 = 6;
pub const T_MYST: i32 = 7;
pub const P_CONFUSE: i32 = 0;
pub const P_LSD: i32 = 1;
pub const P_POISON: i32 = 2;
pub const P_STRENGTH: i32 = 3;
pub const P_SEEINVIS: i32 = 4;
pub const P_HEALING: i32 = 5;
pub const P_MFIND: i32 = 6;
pub const P_TFIND: i32 = 7;
pub const P_RAISE: i32 = 8;
pub const P_XHEAL: i32 = 9;
pub const P_HASTE: i32 = 10;
pub const P_RESTORE: i32 = 11;
pub const P_BLIND: i32 = 12;
pub const P_LEVIT: i32 = 13;
pub const S_CONFUSE: i32 = 0;
pub const S_MAP: i32 = 1;
pub const S_HOLD: i32 = 2;
pub const S_SLEEP: i32 = 3;
pub const S_ARMOR: i32 = 4;
pub const S_ID_POTION: i32 = 5;
pub const S_ID_SCROLL: i32 = 6;
pub const S_ID_R_OR_S: i32 = 9;
pub const S_SCARE: i32 = 10;
pub const S_FDET: i32 = 11;
pub const S_TELEP: i32 = 12;
pub const S_ENCH: i32 = 13;
pub const S_CREATE: i32 = 14;
pub const S_REMOVE: i32 = 15;
pub const S_AGGR: i32 = 16;
pub const S_PROTECT: i32 = 17;
pub const WS_LIGHT: i32 = 0;
pub const WS_INVIS: i32 = 1;
pub const WS_ELECT: i32 = 2;
pub const WS_FIRE: i32 = 3;
pub const WS_COLD: i32 = 4;
pub const WS_POLYMORPH: i32 = 5;
pub const WS_MISSILE: i32 = 6;
pub const WS_HASTE_M: i32 = 7;
pub const WS_SLOW_M: i32 = 8;
pub const WS_DRAIN: i32 = 9;
pub const WS_TELAWAY: i32 = 11;
pub const WS_TELTO: i32 = 12;
pub const WS_CANCEL: i32 = 13;
pub const R_PROTECT: i32 = 0;
pub const R_SUSTSTR: i32 = 2;
pub const R_ADDHIT: i32 = 7;
pub const R_ADDDAM: i32 = 8;
pub const R_REGEN: i32 = 9;
pub const ARMORS: [&str; 8] = [
    "leather armor",
    "ring mail",
    "studded leather armor",
    "scale mail",
    "chain mail",
    "splint mail",
    "banded mail",
    "plate mail",
];
pub const A_CLASS: [i32; 8] = [8, 7, 7, 6, 5, 4, 4, 3];
pub const STR_PLUS: [i32; 32] = [
    -7, -6, -5, -4, -3, -2, -1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 2, 2, 2, 2,
    2, 2, 3,
];
pub const ADD_DAM: [i32; 32] = [
    -7, -6, -5, -4, -3, -2, -1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 2, 3, 3, 4, 5, 5, 5, 5, 5, 5, 5,
    5, 5, 6,
];
pub const E_LEVELS: [i32; 21] = [
    10, 20, 40, 80, 160, 320, 640, 1300, 2600, 5200, 13000, 26000, 50000, 100000, 200000, 400000,
    800000, 2000000, 4000000, 8000000, 0,
];
pub const POTIONS: [&str; 14] = [
    "confusion",
    "hallucination",
    "poison",
    "gain strength",
    "see invisible",
    "healing",
    "monster detection",
    "magic detection",
    "raise level",
    "extra healing",
    "haste self",
    "restore strength",
    "blindness",
    "levitation",
];
pub const SCROLLS: [&str; 18] = [
    "monster confusion",
    "magic mapping",
    "hold monster",
    "sleep",
    "enchant armor",
    "identify potion",
    "identify scroll",
    "identify weapon",
    "identify armor",
    "identify ring, wand or staff",
    "scare monster",
    "food detection",
    "teleportation",
    "enchant weapon",
    "create monster",
    "remove curse",
    "aggravate monsters",
    "protect armor",
];
pub const STICKS: [&str; 14] = [
    "light",
    "invisibility",
    "lightning",
    "fire",
    "cold",
    "polymorph",
    "magic missile",
    "haste monster",
    "slow monster",
    "drain life",
    "nothing",
    "teleport away",
    "teleport to",
    "cancellation",
];
pub const RINGS: [&str; 14] = [
    "protection",
    "add strength",
    "sustain strength",
    "searching",
    "see invisible",
    "adornment",
    "aggravate monster",
    "dexterity",
    "increase damage",
    "regeneration",
    "slow digestion",
    "teleportation",
    "stealth",
    "maintain armor",
];
pub const POT_PROB: [i32; 14] = [7, 8, 8, 13, 3, 13, 6, 6, 2, 5, 5, 13, 5, 6];
pub const SCR_PROB: [i32; 18] = [7, 4, 2, 3, 7, 10, 10, 6, 7, 10, 3, 2, 5, 8, 4, 7, 3, 2];
pub const RING_PROB: [i32; 14] = [9, 9, 5, 10, 10, 1, 10, 8, 8, 4, 9, 5, 7, 5];
pub const WS_PROB: [i32; 14] = [12, 6, 3, 3, 3, 15, 10, 10, 11, 9, 1, 6, 6, 5];
pub const MONSTERS: [MonInfo; 26] = [
    MonInfo {
        name: "aquator",
        lvl: 5,
        arm: 2,
        dmg: "0x0/0x0",
        flags: ISMEAN,
        exp: 20,
    },
    MonInfo {
        name: "bat",
        lvl: 1,
        arm: 3,
        dmg: "1x2",
        flags: ISFLY,
        exp: 1,
    },
    MonInfo {
        name: "centaur",
        lvl: 4,
        arm: 4,
        dmg: "1x2/1x5/1x5",
        flags: 0,
        exp: 17,
    },
    MonInfo {
        name: "dragon",
        lvl: 10,
        arm: -1,
        dmg: "1x8/1x8/3x10",
        flags: ISMEAN,
        exp: 5000,
    },
    MonInfo {
        name: "emu",
        lvl: 1,
        arm: 7,
        dmg: "1x2",
        flags: ISMEAN,
        exp: 2,
    },
    MonInfo {
        name: "venus flytrap",
        lvl: 8,
        arm: 3,
        dmg: "%%%x0",
        flags: ISMEAN,
        exp: 80,
    },
    MonInfo {
        name: "griffin",
        lvl: 13,
        arm: 2,
        dmg: "4x3/3x5",
        flags: ISMEAN | ISFLY | ISREGEN,
        exp: 2000,
    },
    MonInfo {
        name: "hobgoblin",
        lvl: 1,
        arm: 5,
        dmg: "1x8",
        flags: ISMEAN,
        exp: 3,
    },
    MonInfo {
        name: "ice monster",
        lvl: 1,
        arm: 9,
        dmg: "0x0",
        flags: 0,
        exp: 5,
    },
    MonInfo {
        name: "jabberwock",
        lvl: 15,
        arm: 6,
        dmg: "2x12/2x4",
        flags: 0,
        exp: 3000,
    },
    MonInfo {
        name: "kestrel",
        lvl: 1,
        arm: 7,
        dmg: "1x4",
        flags: ISMEAN | ISFLY,
        exp: 1,
    },
    MonInfo {
        name: "leprechaun",
        lvl: 3,
        arm: 8,
        dmg: "1x1",
        flags: 0,
        exp: 10,
    },
    MonInfo {
        name: "medusa",
        lvl: 8,
        arm: 2,
        dmg: "3x4/3x4/2x5",
        flags: ISMEAN,
        exp: 200,
    },
    MonInfo {
        name: "nymph",
        lvl: 3,
        arm: 9,
        dmg: "0x0",
        flags: 0,
        exp: 37,
    },
    MonInfo {
        name: "orc",
        lvl: 1,
        arm: 6,
        dmg: "1x8",
        flags: ISGREED,
        exp: 5,
    },
    MonInfo {
        name: "phantom",
        lvl: 8,
        arm: 3,
        dmg: "4x4",
        flags: ISINVIS,
        exp: 120,
    },
    MonInfo {
        name: "quagga",
        lvl: 3,
        arm: 3,
        dmg: "1x5/1x5",
        flags: ISMEAN,
        exp: 15,
    },
    MonInfo {
        name: "rattlesnake",
        lvl: 2,
        arm: 3,
        dmg: "1x6",
        flags: ISMEAN,
        exp: 9,
    },
    MonInfo {
        name: "snake",
        lvl: 1,
        arm: 5,
        dmg: "1x3",
        flags: ISMEAN,
        exp: 2,
    },
    MonInfo {
        name: "troll",
        lvl: 6,
        arm: 4,
        dmg: "1x8/1x8/2x6",
        flags: ISREGEN | ISMEAN,
        exp: 120,
    },
    MonInfo {
        name: "black unicorn",
        lvl: 7,
        arm: -2,
        dmg: "1x9/1x9/2x9",
        flags: ISMEAN,
        exp: 190,
    },
    MonInfo {
        name: "vampire",
        lvl: 8,
        arm: 1,
        dmg: "1x10",
        flags: ISREGEN | ISMEAN,
        exp: 350,
    },
    MonInfo {
        name: "wraith",
        lvl: 5,
        arm: 4,
        dmg: "1x6",
        flags: 0,
        exp: 55,
    },
    MonInfo {
        name: "xeroc",
        lvl: 7,
        arm: 7,
        dmg: "4x4",
        flags: 0,
        exp: 100,
    },
    MonInfo {
        name: "yeti",
        lvl: 4,
        arm: 6,
        dmg: "1x6/1x6",
        flags: 0,
        exp: 50,
    },
    MonInfo {
        name: "zombie",
        lvl: 2,
        arm: 8,
        dmg: "1x8",
        flags: ISMEAN,
        exp: 6,
    },
];
pub const WEAPONS: [WeapInfo; 9] = [
    WeapInfo {
        name: "mace",
        dam: "2x4",
        hrl: "1x3",
    },
    WeapInfo {
        name: "long sword",
        dam: "3x4",
        hrl: "1x2",
    },
    WeapInfo {
        name: "short bow",
        dam: "1x1",
        hrl: "1x1",
    },
    WeapInfo {
        name: "arrow",
        dam: "1x1",
        hrl: "2x3",
    },
    WeapInfo {
        name: "dagger",
        dam: "1x6",
        hrl: "1x4",
    },
    WeapInfo {
        name: "two handed sword",
        dam: "4x4",
        hrl: "1x2",
    },
    WeapInfo {
        name: "dart",
        dam: "1x1",
        hrl: "1x3",
    },
    WeapInfo {
        name: "shuriken",
        dam: "1x2",
        hrl: "2x4",
    },
    WeapInfo {
        name: "spear",
        dam: "2x3",
        hrl: "1x6",
    },
];
