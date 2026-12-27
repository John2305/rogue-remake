"""python -m ai batch: play new games in several processes until one is won.

Everything goes into one folder, and the same command goes on where it was stopped:

    games.csv        one line per game: seed, deepest level, amulet (0 or 1), how it ended
    deep.jsonl.gz    the games that got to level 17: seed, version, deepest level, how it ended, all keys
    playing/SEED     the keys of a game that is past level 17 right now, written at every new level
    won/             a won game: SEED-keys.json, SEED-checked.txt and, last of all, the log with the thoughts

The first game the computer player won lost its keys because writing down the result failed. So the keys come first
here: they are on the disk before anybody asks how the game ended, and they are read back and played again without
the player before anything else is done with a win.
"""

from __future__ import annotations

import gzip
import json
import os
import queue
import signal
import subprocess
import sys
import threading
import time
import traceback

from . import run

DEEP = 17


def write(path: str, text: str) -> None:
    """All of it or nothing, and on the disk when this returns."""
    with open(path + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(path + ".tmp", path)


def tape(g) -> str:
    return json.dumps({"seed": g.seed, "version": g.recipe, "keys": list(g.game.chunks())})


def replay(path: str):
    """The game again from the seed and the keys in this file alone, without the player."""
    with open(path, encoding="utf-8") as f:
        rec = json.load(f)
    game = run.native().Game(rec["seed"], run.GameOptions(name="AI"))
    for keys in rec["keys"]:
        if game.over:
            break
        game.send(keys)
    return game


def save_win(g, folder: str) -> None:
    name = os.path.join(folder, "won", str(g.seed))
    write(name + "-keys.json", tape(g))
    again = replay(name + "-keys.json")
    same = again.over and again.chunks() == g.game.chunks() and again.turn == g.turn and again.result == g.result
    write(name + "-checked.txt", "%s: %d keys read back from the file and played again without the player.\n"
          % ("the same game, won" if same else "NOT THE SAME", len(g.game.chunks())))
    try:
        run.AiGame(g.recipe, g.seed, os.path.join(folder, "won")).play()
    except Exception:                                   # the keys are safe, whatever goes wrong from here on
        write(name + "-error.txt", traceback.format_exc())


def play(seed: int, recipe: str, folder: str) -> list:
    """One game: seed, deepest level, amulet, how it ended, and the keys if it got to level 17."""
    g = run.AiGame(recipe, seed)
    live, level, keys = os.path.join(folder, "playing", str(seed)), 1, None
    while not g.advance(500 if g.deepest < DEEP - 1 else 40):
        if g.level != level:
            level = g.level
            if g.deepest >= DEEP:
                write(live, tape(g))
    if g.deepest >= DEEP:
        keys = tape(g)
        write(live, keys)                               # complete, before the result is looked at
    end = g.result.get("reason") or g.player.outcome or "stopped"
    if end == "won":
        save_win(g, folder)
    amulet = end == "won" or g.deepest >= 26 and any(i.type_char == "," for i in g.game.view().inventory)
    return [seed, g.deepest, int(amulet), "killed by " + g.result["killer"] if end == "killed" else end, keys]


def worker(a) -> int:
    """Reads one seed per line and answers with one line per game. Ends when the main process does."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)        # Ctrl+C is for the main process: this game is played to the end
    for line in sys.stdin:
        try:
            answer = play(int(line), a.recipe, a.out)
        except Exception:
            answer = traceback.format_exc()
        try:
            print(json.dumps(answer), flush=True)
        except OSError:                                 # the main process is gone, nobody listens any more
            os._exit(1)
    return 0


def table(folder: str) -> list:
    """games.csv as (seed, level, amulet, end). A last line that a crash cut short is removed from the file."""
    path = os.path.join(folder, "games.csv")
    if not os.path.exists(path):
        return []
    with open(path, "r+b") as f:
        data = f.read()
        whole = data.rfind(b"\n") + 1
        f.truncate(whole)
    rows = (line.split(",", 3) for line in data[:whole].decode().splitlines())
    return [(int(seed), int(level), int(amulet), end) for seed, level, amulet, end in rows]


def main(a) -> int:
    run.native()
    a.out = os.path.abspath(a.out)
    if a.worker:
        return worker(a)
    for sub in ("playing", "won"):
        os.makedirs(os.path.join(a.out, sub), exist_ok=True)
    count = {"games": 0, "level 17": 0, "level 20": 0, "level 26": 0, "amulet": 0, "won": 0}

    def add(_seed: int, level: int, amulet: int, end: str) -> None:
        for key, yes in zip(count, (1, level >= 17, level >= 20, level >= 26, amulet, end == "won")):
            count[key] += yes

    done = set()
    for row in table(a.out):
        add(*row)
        done.add(row[0])
    if count["won"]:
        print("already won, see", os.path.join(a.out, "won"))
        return 0
    seeds = (s for s in range(a.first, a.first + a.games if a.games else 2 ** 31) if s not in done)
    before, start, said, stop, trouble, answers = count["games"], time.time(), 0., [], [], queue.Queue()
    for s in (signal.SIGINT, signal.SIGTERM):
        signal.signal(s, lambda *_: stop.append("stopped, the same command goes on from here"))
    busy = {}                                           # process -> the seed it is playing

    def give(p) -> None:
        seed = None if stop or trouble else next(seeds, None)
        busy[p] = seed
        try:
            if seed is None:
                p.stdin.close()
            else:
                p.stdin.write("%d\n" % seed)
                p.stdin.flush()
        except OSError:                                 # it is gone, `listen` will say so
            pass

    def listen(p) -> None:
        for line in p.stdout:
            answers.put((p, json.loads(line)))
        answers.put((p, None))

    def report() -> None:
        speed = (count["games"] - before) / max(1e-9, time.time() - start) * 3600
        reached = ", ".join("%s: %d" % x for x in count.items())
        print(time.strftime("%H:%M"), reached, "(%d an hour)" % speed, flush=True)

    for _ in range(a.workers):
        p = subprocess.Popen([sys.executable, "-m", "ai", "batch", "--worker", "--first", "1", "--recipe", a.recipe,
                              "--out", a.out], stdin=subprocess.PIPE, stdout=subprocess.PIPE, encoding="utf-8",
                             cwd=run.repo_file())
        threading.Thread(target=listen, args=(p,), daemon=True).start()
        give(p)
    with open(os.path.join(a.out, "games.csv"), "a", encoding="utf-8", newline="\n") as games, \
            open(os.path.join(a.out, "deep.jsonl.gz"), "ab") as deep:
        while busy:
            if time.time() - said > 60:
                said = time.time()
                report()
            try:
                p, answer = answers.get(timeout=0.5)
            except queue.Empty:
                continue
            if answer is None:
                seed = busy.pop(p)
                if seed is not None:
                    trouble.append("a process ended while it played seed %d" % seed)
                continue
            if isinstance(answer, str):
                trouble.append(answer)
            else:
                *row, keys = answer
                if keys:
                    line = json.dumps({**json.loads(keys), "level": row[1], "end": row[3]}) + "\n"
                    deep.write(gzip.compress(line.encode()))
                    deep.flush()
                games.write("%d,%d,%d,%s\n" % tuple(row))
                games.flush()
                add(*row)
                if keys:
                    os.remove(os.path.join(a.out, "playing", str(row[0])))
                if row[3] == "won":
                    stop.append("WON with seed %d, see %s" % (row[0], os.path.join(a.out, "won")))
            give(p)
    report()
    print("\n".join(dict.fromkeys(trouble or stop or ["all games played"])))
    return 1 if trouble else 0
