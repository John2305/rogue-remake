# docs

- [`spec/`](spec/README.md) — the rules specification of Rogue 5.4.4, written by reading the original C source
  function by function. `core/` implements it. Start with [`spec/README.md`](spec/README.md);
  [`spec/quirks.md`](spec/quirks.md) lists the bugs and odd behaviours of the original and what the remake does about
  each one.
- [`i18n-glossary.md`](i18n-glossary.md) — English / Chinese names of monsters, items and other terms.
  The Chinese language pack reads this file at run time, so editing it changes the names in the game.
- [`images/`](images/) — screenshots used in the top-level README.

The original C source is not part of this repository; the specification refers to its files by name (`command.c`,
`fight.c`, ...).
