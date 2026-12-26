//! Refuse to build a player that could look behind the screen (see `policy_boundary.rs`).
mod policy_boundary;

fn main() {
    println!("cargo:rerun-if-changed=src");
    policy_boundary::check();
}
