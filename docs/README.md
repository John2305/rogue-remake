# docs

- [`spec/`](spec/README.md) — the rules specification of Rogue 5.4.4, written by reading the original C source
  function by function. `core/` implements it, and `native/src/` a second time in Rust. Start with [`spec/README.md`](spec/README.md);
  [`spec/quirks.md`](spec/quirks.md) lists the bugs and odd behaviours of the original and what the remake does about
  each one.
- [`ai.md`](ai.md) ([简体中文](ai.zh.md), [日本語](ai.ja.md)) — the computer player: what it can see, how it decides,
  how it was measured, and the two games it won.
- [`i18n-glossary.md`](i18n-glossary.md) — English / Chinese names of monsters, items and other terms.
  The Chinese language pack reads this file at run time, so editing it changes the names in the game. The computer
  player's Chinese thoughts take the names from it when they are compiled.
- [`images/`](images/) — screenshots used in the top-level README.

The original C source is not part of this repository; the specification refers to its files by name (`command.c`,
`fight.c`, ...).
