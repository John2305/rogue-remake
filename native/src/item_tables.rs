//! The objects of the game: names, probabilities and values.

pub struct ObjectKind {
    pub name: &'static str,
    pub probability: i32,
    pub worth: i32,
}

impl ObjectKind {
    const fn new(name: &'static str, probability: i32, worth: i32) -> Self {
        Self {
            name,
            probability,
            worth,
        }
    }
}

pub const ARM_INFO: [ObjectKind; 8] = [
    ObjectKind::new("leather armor", 20, 20),
    ObjectKind::new("ring mail", 15, 25),
    ObjectKind::new("studded leather armor", 15, 20),
    ObjectKind::new("scale mail", 13, 30),
    ObjectKind::new("chain mail", 12, 75),
    ObjectKind::new("splint mail", 10, 80),
    ObjectKind::new("banded mail", 10, 90),
    ObjectKind::new("plate mail", 5, 150),
];

pub const POT_INFO: [ObjectKind; 14] = [
    ObjectKind::new("confusion", 7, 5),
    ObjectKind::new("hallucination", 8, 5),
    ObjectKind::new("poison", 8, 5),
    ObjectKind::new("gain strength", 13, 150),
    ObjectKind::new("see invisible", 3, 100),
    ObjectKind::new("healing", 13, 130),
    ObjectKind::new("monster detection", 6, 130),
    ObjectKind::new("magic detection", 6, 105),
    ObjectKind::new("raise level", 2, 250),
    ObjectKind::new("extra healing", 5, 200),
    ObjectKind::new("haste self", 5, 190),
    ObjectKind::new("restore strength", 13, 130),
    ObjectKind::new("blindness", 5, 5),
    ObjectKind::new("levitation", 6, 75),
];

pub const RING_INFO: [ObjectKind; 14] = [
    ObjectKind::new("protection", 9, 400),
    ObjectKind::new("add strength", 9, 400),
    ObjectKind::new("sustain strength", 5, 280),
    ObjectKind::new("searching", 10, 420),
    ObjectKind::new("see invisible", 10, 310),
    ObjectKind::new("adornment", 1, 10),
    ObjectKind::new("aggravate monster", 10, 10),
    ObjectKind::new("dexterity", 8, 440),
    ObjectKind::new("increase damage", 8, 400),
    ObjectKind::new("regeneration", 4, 460),
    ObjectKind::new("slow digestion", 9, 240),
    ObjectKind::new("teleportation", 5, 30),
    ObjectKind::new("stealth", 7, 470),
    ObjectKind::new("maintain armor", 5, 380),
];

pub const SCR_INFO: [ObjectKind; 18] = [
    ObjectKind::new("monster confusion", 7, 140),
    ObjectKind::new("magic mapping", 4, 150),
    ObjectKind::new("hold monster", 2, 180),
    ObjectKind::new("sleep", 3, 5),
    ObjectKind::new("enchant armor", 7, 160),
    ObjectKind::new("identify potion", 10, 80),
    ObjectKind::new("identify scroll", 10, 80),
    ObjectKind::new("identify weapon", 6, 80),
    ObjectKind::new("identify armor", 7, 100),
    ObjectKind::new("identify ring, wand or staff", 10, 115),
    ObjectKind::new("scare monster", 3, 200),
    ObjectKind::new("food detection", 2, 60),
    ObjectKind::new("teleportation", 5, 165),
    ObjectKind::new("enchant weapon", 8, 150),
    ObjectKind::new("create monster", 4, 75),
    ObjectKind::new("remove curse", 7, 105),
    ObjectKind::new("aggravate monsters", 3, 20),
    ObjectKind::new("protect armor", 2, 250),
];

pub const WEAP_INFO: [ObjectKind; 9] = [
    ObjectKind::new("mace", 11, 8),
    ObjectKind::new("long sword", 11, 15),
    ObjectKind::new("short bow", 12, 15),
    ObjectKind::new("arrow", 12, 1),
    ObjectKind::new("dagger", 8, 3),
    ObjectKind::new("two handed sword", 10, 75),
    ObjectKind::new("dart", 12, 2),
    ObjectKind::new("shuriken", 12, 5),
    ObjectKind::new("spear", 12, 5),
];

pub const WS_INFO: [ObjectKind; 14] = [
    ObjectKind::new("light", 12, 250),
    ObjectKind::new("invisibility", 6, 5),
    ObjectKind::new("lightning", 3, 330),
    ObjectKind::new("fire", 3, 330),
    ObjectKind::new("cold", 3, 330),
    ObjectKind::new("polymorph", 15, 310),
    ObjectKind::new("magic missile", 10, 170),
    ObjectKind::new("haste monster", 10, 5),
    ObjectKind::new("slow monster", 11, 350),
    ObjectKind::new("drain life", 9, 300),
    ObjectKind::new("nothing", 1, 5),
    ObjectKind::new("teleport away", 6, 340),
    ObjectKind::new("teleport to", 6, 50),
    ObjectKind::new("cancellation", 5, 280),
];

pub const RAINBOW: [&str; 27] = [
    "amber",
    "aquamarine",
    "black",
    "blue",
    "brown",
    "clear",
    "crimson",
    "cyan",
    "ecru",
    "gold",
    "green",
    "grey",
    "magenta",
    "orange",
    "pink",
    "plaid",
    "purple",
    "red",
    "silver",
    "tan",
    "tangerine",
    "topaz",
    "turquoise",
    "vermilion",
    "violet",
    "white",
    "yellow",
];

pub const SYLLS: [&str; 147] = [
    "a", "ab", "ag", "aks", "ala", "an", "app", "arg", "arze", "ash", "bek", "bie", "bit", "bjor",
    "blu", "bot", "bu", "byt", "comp", "con", "cos", "cre", "dalf", "dan", "den", "do", "e", "eep",
    "el", "eng", "er", "ere", "erk", "esh", "evs", "fa", "fid", "fri", "fu", "gan", "gar", "glen",
    "gop", "gre", "ha", "hyd", "i", "ing", "ip", "ish", "it", "ite", "iv", "jo", "kho", "kli",
    "klis", "la", "lech", "mar", "me", "mi", "mic", "mik", "mon", "mung", "mur", "nej", "nelg",
    "nep", "ner", "nes", "nes", "nih", "nin", "o", "od", "ood", "org", "orn", "ox", "oxy", "pay",
    "ple", "plu", "po", "pot", "prok", "re", "rea", "rhov", "ri", "ro", "rog", "rok", "rol", "sa",
    "san", "sat", "sef", "seh", "shu", "ski", "sna", "sne", "snik", "sno", "so", "sol", "sri",
    "sta", "sun", "ta", "tab", "tem", "ther", "ti", "tox", "trol", "tue", "turs", "u", "ulk", "um",
    "un", "uni", "ur", "val", "viv", "vly", "vom", "wah", "wed", "werg", "wex", "whon", "wun",
    "xo", "y", "yot", "yu", "zant", "zeb", "zim", "zok", "zon", "zum",
];

pub const WOOD: [&str; 33] = [
    "avocado wood",
    "balsa",
    "bamboo",
    "banyan",
    "birch",
    "cedar",
    "cherry",
    "cinnibar",
    "cypress",
    "dogwood",
    "driftwood",
    "ebony",
    "elm",
    "eucalyptus",
    "fall",
    "hemlock",
    "holly",
    "ironwood",
    "kukui wood",
    "mahogany",
    "manzanita",
    "maple",
    "oaken",
    "persimmon wood",
    "pecan",
    "pine",
    "poplar",
    "redwood",
    "rosewood",
    "spruce",
    "teak",
    "walnut",
    "zebrawood",
];

pub const METAL: [&str; 22] = [
    "aluminum",
    "beryllium",
    "bone",
    "brass",
    "bronze",
    "copper",
    "electrum",
    "gold",
    "iron",
    "lead",
    "magnesium",
    "mercury",
    "nickel",
    "pewter",
    "platinum",
    "steel",
    "silver",
    "silicon",
    "tin",
    "titanium",
    "tungsten",
    "zinc",
];

pub const STONES: [(&str, i32); 26] = [
    ("agate", 25),
    ("alexandrite", 40),
    ("amethyst", 50),
    ("carnelian", 40),
    ("diamond", 300),
    ("emerald", 300),
    ("germanium", 225),
    ("granite", 5),
    ("garnet", 50),
    ("jade", 150),
    ("kryptonite", 300),
    ("lapis lazuli", 50),
    ("moonstone", 50),
    ("obsidian", 15),
    ("onyx", 60),
    ("opal", 200),
    ("pearl", 220),
    ("peridot", 63),
    ("ruby", 350),
    ("sapphire", 285),
    ("stibotantalite", 200),
    ("tiger eye", 50),
    ("topaz", 60),
    ("turquoise", 70),
    ("taaffeite", 300),
    ("zircon", 80),
];

pub const ARMOR_CLASS: [i32; 8] = [8, 7, 7, 6, 5, 4, 4, 3];
pub const THINGS_PROB: [i32; 7] = [26, 36, 16, 7, 7, 4, 4];

pub struct WeaponKind {
    pub damage: &'static str,
    pub hurled: &'static str,
    pub launcher: i32,
    pub flags: i32,
}

pub const WEAPONS: [WeaponKind; 9] = [
    WeaponKind {
        damage: "2x4",
        hurled: "1x3",
        launcher: -1,
        flags: 0,
    },
    WeaponKind {
        damage: "3x4",
        hurled: "1x2",
        launcher: -1,
        flags: 0,
    },
    WeaponKind {
        damage: "1x1",
        hurled: "1x1",
        launcher: -1,
        flags: 0,
    },
    WeaponKind {
        damage: "1x1",
        hurled: "2x3",
        launcher: 2,
        flags: 12,
    },
    WeaponKind {
        damage: "1x6",
        hurled: "1x4",
        launcher: -1,
        flags: 4,
    },
    WeaponKind {
        damage: "4x4",
        hurled: "1x2",
        launcher: -1,
        flags: 0,
    },
    WeaponKind {
        damage: "1x1",
        hurled: "1x3",
        launcher: -1,
        flags: 12,
    },
    WeaponKind {
        damage: "1x2",
        hurled: "2x4",
        launcher: -1,
        flags: 12,
    },
    WeaponKind {
        damage: "2x3",
        hurled: "1x6",
        launcher: -1,
        flags: 4,
    },
];
