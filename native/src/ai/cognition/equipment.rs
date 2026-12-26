//! What the worn and wielded items add to a fight, as far as the player knows them.
use crate::ai::knowledge as k;
use crate::ai::model::{Me, PackItem};

pub fn equip(me: &mut Me, armor: Option<PackItem>, weapon: Option<PackItem>, rings: Vec<PackItem>) {
    let base = armor
        .as_ref()
        .and_then(|a| a.arm)
        .unwrap_or(k::PLAYER_BASE_ARM);
    let mut ac = base;
    me.w_hplus = weapon.as_ref().and_then(|a| a.hplus).unwrap_or(0);
    me.w_dplus = weapon.as_ref().and_then(|a| a.dplus).unwrap_or(0);
    me.w_dmg = weapon
        .as_ref()
        .and_then(|a| a.dmg.as_deref())
        .filter(|s| !s.is_empty())
        .unwrap_or(k::PLAYER_FIST)
        .into();
    for ring in &rings {
        let amount = ring.arm.unwrap_or(0);
        match ring.which {
            Some(k::R_PROTECT) => ac -= amount,
            Some(k::R_ADDDAM) if weapon.is_some() => me.w_dplus += amount,
            Some(k::R_ADDHIT) if weapon.is_some() => me.w_hplus += amount,
            _ => {}
        }
    }
    me.rust_safe = Some(
        armor.as_ref().is_none_or(|a| {
            a.which == Some(k::LEATHER) || a.arm.unwrap_or(0) >= 9 || a.prot == Some(true)
        }) || rings.iter().any(|r| r.which == Some(k::R_SUSTARM)),
    );
    me.ac = ac;
    me.ring_ac = base - ac;
    me.weapon = weapon;
    me.armor = armor;
    me.rings = rings;
}
