//! The three named players.

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Recipe {
    /// The newest player: `SecondWin` plus what came out of going through everything the two
    /// winners and 34 heroes who nearly won had carried. It slows a dangerous monster and then
    /// hits it and steps back in turn, puts on better armour and takes better weapons at once,
    /// picks up what lies next to it before it goes on looking for the stairs, tries no unknown
    /// potions with the amulet in the pack, and keeps a cursed weapon instead of pulling at it.
    Final,
    /// The player that won for the second time, unchanged: `FirstWin` plus what was learned from
    /// its win. Once it has walked a maze completely it no longer searches for hidden doors inside
    /// it. From level 17 on, a wounded hero walks away from a fight he may lose and heals on the
    /// way.
    SecondWin,
    /// The player that won for the first time, unchanged.
    FirstWin,
}

impl Recipe {
    pub const ALL: [Self; 3] = [Self::Final, Self::SecondWin, Self::FirstWin];
    pub fn name(self) -> &'static str {
        match self {
            Self::Final => "final",
            Self::SecondWin => "second-win",
            Self::FirstWin => "first-win",
        }
    }
    pub fn parse(name: &str) -> Option<Self> {
        Self::ALL.into_iter().find(|r| r.name() == name)
    }
}
