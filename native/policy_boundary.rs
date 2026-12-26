//! Compile the player on its own, without the game.
//!
//! The player's modules are put into a separate crate root that contains only the types they may
//! use: what `senses` hands over, the input request and the message records. The rules of the game,
//! the runner that owns a game and Python are not there. If any of the player's modules reaches for
//! the real map, a monster's true position or the identity of an unknown item, this crate does not
//! compile and the build stops.
use std::env;
use std::fmt::Write;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

/// Everything the player consists of. `runner` and the two files of `senses` that read the game
/// are left out on purpose: they are the only code on the other side of the boundary.
const PLAYER: &[&str] = &[
    "act",
    "cognition",
    "config",
    "guard",
    "knowledge",
    "model",
    "nav",
    "player",
    "strategy",
    "thoughts",
    "value",
];

/// A player that looks at the game itself. It must not compile, or the boundary has a hole.
const PEEK: &str = "fn peek(game: &crate::world::World) -> i32 { game.level.depth }\n";

pub fn check() {
    println!("cargo:rerun-if-changed=policy_boundary.rs");
    let src = Path::new(&env::var_os("CARGO_MANIFEST_DIR").unwrap()).join("src");
    if let Err(errors) = compile("player_alone", &player(&src)) {
        panic!("the player does not compile on what the screen shows alone:\n{errors}");
    }
    let peeking = compile("player_peeking", &(player(&src) + PEEK));
    assert!(
        peeking.is_err_and(|errors| errors.contains("`world`")),
        "the player can reach the game itself"
    );
}

fn player(src: &Path) -> String {
    let mut body = String::from(
        "#![forbid(unsafe_code)]\n#![allow(dead_code,unused_imports,unused_macros)]\n",
    );
    for (name, file) in [
        ("input", "input/request.rs"),
        ("messages", "messages/data.rs"),
    ] {
        writeln!(body, "#[path = {:?}] mod {name};", src.join(file)).unwrap();
    }
    writeln!(body, "#[path = {:?}] mod ai {{", src.join("ai")).unwrap();
    for module in PLAYER {
        writeln!(body, "pub mod {module};").unwrap();
    }
    body.push_str("pub mod senses { mod public_data; pub use public_data::*; }\n}\n");
    body
}

/// Type-check a crate of its own. The compiler's messages if it fails.
fn compile(name: &str, source: &str) -> Result<(), String> {
    let out = PathBuf::from(env::var_os("OUT_DIR").unwrap());
    let file = out.join(format!("{name}.rs"));
    fs::write(&file, source).unwrap();
    let mut command = Command::new(env::var_os("RUSTC").unwrap_or_else(|| "rustc".into()));
    command.args(["--crate-type=lib", "--edition=2024", "--emit=metadata"]);
    if let Some(target) = env::var_os("TARGET") {
        command.arg("--target").arg(target);
    }
    let result = command
        .arg(&file)
        .arg("-o")
        .arg(out.join(format!("{name}.rmeta")))
        .output()
        .expect("run rustc for the player alone");
    if result.status.success() {
        Ok(())
    } else {
        Err(String::from_utf8_lossy(&result.stderr).into_owned())
    }
}
