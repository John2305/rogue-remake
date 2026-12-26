"""python -m ai: let the computer play, or watch the game it won."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time

from . import run

# What the finished players did with one seed: number of inputs, SHA-256 of the inputs, how it ended, on which level.
CHECK_SEED = 2010328847
EXPECTED = {
    "first-win": (19783, "31486885575e1fdd", "won", 26),
    "final": (12424, "3565d39af4d4fd9b", "killed", 24),
}


def keys_hash(chunks) -> str:
    return hashlib.sha256(json.dumps(list(chunks)).encode()).hexdigest()


def describe(result: dict, turns: int) -> str:
    how = {"won": "WON: out of the dungeon with the amulet",
           "killed": "killed by %s on level %s" % (result.get("killer"), result.get("level")),
           "quit": "gave up on level %s" % result.get("level")}.get(result.get("reason"), "stopped")
    return "%s, %s points, %d turns" % (how, result.get("score", 0), turns)


def show(path: str, lang: str | None) -> int:
    from frontend.app import main
    return main(["--watch", path] + (["--lang", lang] if lang else []))


def play(a) -> int:
    job = run.Job(a.recipe, a.seed, a.best_of, a.log_dir)
    start = time.perf_counter()
    while not job.work(0.5):
        print("\rgame %d of %d   level %d   turn %d      " % (job.number, job.tries, job.game.level, job.game.turn),
              end="", flush=True)
    g = job.game
    print("\rseed %d: %s" % (g.seed, describe(g.result, g.turn)))
    print("%d inputs, %.1f s. Log: %s" % (g.player.steps, time.perf_counter() - start, job.path))
    return 0 if a.no_watch else show(job.path, a.lang)


def replay(a) -> int:
    return show(run.FIRST_WIN_LOG, a.lang)


def check(a) -> int:
    ok = True
    for recipe, want in EXPECTED.items():
        start = time.perf_counter()
        g = run.AiGame(recipe, CHECK_SEED).play()
        chunks = g.game.chunks()
        got = (len(chunks), keys_hash(chunks)[:16], g.result.get("reason"), g.result.get("level"))
        same = got == want
        ok = ok and same
        print("%-9s %s  %d inputs, sha256 %s..., %s (%.1f s)" % (
            recipe, "ok " if same else "NOT THE SAME", got[0], got[1], describe(g.result, g.turn),
            time.perf_counter() - start))
    print("This build plays exactly like the finished players." if ok else "This build plays differently.")
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m ai", description="The computer player of the Rogue remake")
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("play", help="play a new game, then show it in the pixel version")
    p.add_argument("--recipe", choices=run.RECIPES, default="final",
                   help="final: the finished player (default); first-win: the one that won for the first time")
    p.add_argument("--seed", type=int, help="the number that decides the dungeon (default: a random one)")
    p.add_argument("--best-of", type=int, default=1, metavar="N", help="play N games and show the one that got deepest")
    p.add_argument("--no-watch", action="store_true", help="only write the log")
    p.add_argument("--log-dir", metavar="DIR", help="where the log goes (default: userdata/ai-games)")
    p.add_argument("--lang", choices=("en", "zh"), help="language of the pixel version")
    p.set_defaults(run=play)
    p = sub.add_parser("replay", help="show the first game the computer won")
    p.add_argument("--lang", choices=("en", "zh"), help="language of the pixel version")
    p.set_defaults(run=replay)
    p = sub.add_parser("check", help="does this build play exactly like the finished players?")
    p.set_defaults(run=check)
    a = ap.parse_args(argv)
    if a.command == "play" and a.best_of < 1:
        ap.error("--best-of needs at least one game")
    if a.command == "play" and a.seed is not None and a.best_of > 1:
        ap.error("--seed is one game: it cannot be combined with --best-of")
    try:
        return a.run(a)
    except run.NotBuilt as e:
        print(e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
