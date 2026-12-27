//! The two named players.

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum Recipe {
    /// The finished player: `FirstWin` plus what was learned from its win. Once it has walked a
    /// maze completely it no longer searches for hidden doors inside it. From level 17 on, a
    /// wounded hero walks away from a fight he may lose and heals on the way.
    Final,
    /// The player that won for the first time, unchanged.
    FirstWin,
}

impl Recipe {
    pub const ALL: [Self; 2] = [Self::Final, Self::FirstWin];
    pub fn name(self) -> &'static str {
        match self {
            Self::Final => "final",
            Self::FirstWin => "first-win",
        }
    }
    pub fn parse(name: &str) -> Option<Self> {
        Self::ALL.into_iter().find(|r| r.name() == name)
    }
}
