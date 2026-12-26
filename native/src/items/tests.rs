use super::{Item, ItemGenerator};
use crate::rng::Rng;

fn field(hash: &mut u64, value: impl ToString) {
    for byte in value.to_string().bytes().chain([0]) {
        *hash = (*hash ^ u64::from(byte)).wrapping_mul(1099511628211);
    }
}

fn item_fields(hash: &mut u64, item: &Item) {
    field(hash, item.uid);
    field(hash, item.class);
    field(hash, item.which);
    for value in [
        item.count,
        item.hit,
        item.damage_bonus,
        item.arm,
        item.flags,
        item.group,
    ] {
        field(hash, value);
    }
    field(hash, &item.damage);
    field(hash, &item.hurled);
    field(hash, item.launcher);
    field(hash, item.letter);
    field(hash, item.pos.y);
    field(hash, item.pos.x);
}

#[test]
fn python_start_and_4096_consecutive_item_draws() {
    // The expected values come from the Python rules (`core/`). Hash each NUL-terminated field in
    // order, including the state of the random stream after every single item.
    for (seed, expected, final_state) in [
        (0, 0x828690c5a78a22ca, -667528568),
        (1, 0x7237bcc30ddad803, 1860633977),
        (-1, 0x9c684c8e6667c495, -238725919),
        (-2147483648, 0x953a79e79aa5caec, 2069969284),
        (2147483647, 0x201b7359827b9ef4, 868308123),
        (12345, 0xe9b13111d1182d94, 2023163771),
        (314159, 0x808f6328ac4c1682, -599796089),
        (1118, 0x8968709c015d5eb6, 1362644423),
    ] {
        let mut rng = Rng::new(seed);
        let (mut items, pack) = ItemGenerator::start(&mut rng);
        let names = &items.names;
        let mut hash = 14695981039346656037;
        for name in &names.scrolls {
            field(&mut hash, name);
        }
        for name in names.colors {
            field(&mut hash, name);
        }
        for name in names.stones {
            field(&mut hash, name);
        }
        for worth in names.ring_worth {
            field(&mut hash, worth);
        }
        for name in names.materials {
            field(&mut hash, name);
        }
        for name in names.stick_types {
            field(&mut hash, name);
        }
        for item in &pack {
            item_fields(&mut hash, item);
        }
        for i in 0..4096 {
            if i % 31 == 0 {
                items.no_food += 1;
            }
            let item = items.next(7 + i, &mut rng);
            item_fields(&mut hash, &item);
            field(&mut hash, rng.state());
            field(&mut hash, items.no_food);
            field(&mut hash, items.group);
        }
        assert_eq!(hash, expected, "seed {seed}");
        assert_eq!(rng.state(), final_state, "seed {seed}");
    }
}
