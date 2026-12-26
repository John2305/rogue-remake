//! The game stream and the independent display stream both use 32-bit LCGs.

#[derive(Debug, Copy, Clone, PartialEq, Eq)]
pub struct Rng {
    seed: u32,
}

impl Rng {
    pub fn new(seed: i32) -> Self {
        Self { seed: seed as u32 }
    }

    pub fn state(&self) -> i32 {
        self.seed as i32
    }

    pub fn rn(&mut self) -> u16 {
        self.seed = self.seed.wrapping_mul(11109).wrapping_add(13849);
        (self.seed >> 16) as u16
    }

    pub fn rnd(&mut self, range: i32) -> i32 {
        if range == 0 {
            return 0;
        }
        (u32::from(self.rn()) % range.unsigned_abs()) as i32
    }

    pub fn roll(&mut self, number: i32, sides: i32) -> i64 {
        (0..number).map(|_| i64::from(self.rnd(sides)) + 1).sum()
    }

    pub fn spread(&mut self, base: i32) -> i32 {
        base - base / 20 + self.rnd(base / 10)
    }
}

pub fn derive_ui_seed(seed: i32) -> i32 {
    let mut bits = (seed as u32).wrapping_add(0x9e3779b9);
    bits ^= bits >> 16;
    bits = bits.wrapping_mul(0x85ebca6b);
    bits ^= bits >> 13;
    bits = bits.wrapping_mul(0xc2b2ae35);
    (bits ^ (bits >> 16)) as i32
}

/// The game's dice and a second stream for wording that does not affect the game.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Streams {
    pub game: Rng,
    pub display: Rng,
}

impl Streams {
    pub fn new(seed: i32) -> Self {
        Self {
            game: Rng::new(seed),
            display: Rng::new(derive_ui_seed(seed)),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn python_stream_vectors() {
        for (seed, display, draws, final_state) in [
            (0, -1832243442, [0, 2347, 63404, 46984, 22084], 1447319045),
            (1, -1767835285, [0, 4230, 11079, 8107, 23287], 1526146330),
            (-1, 920564995, [0, 464, 50193, 20325, 20881], 1368491760),
            (
                i32::MAX,
                849629901,
                [32768, 33232, 17425, 53093, 53649],
                -778991888,
            ),
            (
                i32::MIN,
                -1122851478,
                [32768, 35115, 30636, 14216, 54852],
                -700164603,
            ),
        ] {
            let mut streams = Streams::new(seed);
            assert_eq!(streams.display.state(), display);
            for expected in draws {
                assert_eq!(streams.game.rn(), expected);
            }
            assert_eq!(streams.game.state(), final_state);
            assert_eq!(streams.display.state(), display);
        }
    }

    #[test]
    fn zero_draws_and_signed_bounds() {
        let mut rng = Rng::new(-42);
        assert_eq!(rng.rnd(0), 0);
        assert_eq!(rng.roll(-1, 3), 0);
        assert_eq!(rng.roll(3, 0), 3);
        assert_eq!(rng.state(), -42);
        assert_eq!(
            [-101, -20, -9, 0, 9, 20, 101].map(|v| rng.spread(v)),
            [-87, -19, -9, 0, 9, 20, 101]
        );
        assert_eq!(rng.state(), -1581445646);
        let mut other = rng;
        assert_eq!(rng.rnd(i32::MIN), i32::from(other.rn()));
    }
}
