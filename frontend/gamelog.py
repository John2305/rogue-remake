"""Game logs: every real game automatically keeps a readable log of the whole game (plain text, UTF-8).

Purpose: players can look back at how they died, and a log someone sends in can be replayed step for step.

- Location: game-logs\\ under the data directory (`paths.gamelogs_dir()`: userdata\\game-logs\\ when running
  from source, %APPDATA%\\ROGUE\\game-logs\\ in the packaged build). File name
  `rogue-date-time-name-state.txt`, where state is playing / saved / died / won / quit / error (the game
  stopped on an internal error). Only the most recent KEEP finished games are kept (by modification time);
  older ones are deleted, and only files whose names match FILE_RE are ever deleted.
- A new game creates the file with a header (seed, rules version = core's CORE_VERSION, game version, start
  time, character name, key preset, language, starting options). Every send() then appends one line (step,
  turn, level, keys) followed by that step's messages, indented (Chinese / original English). Each write
  opens, appends and closes the file, so the content survives closing the window or a crash.
- What gets written is decided by core's recording (`Game.recording.chunks`, one chunk per send()): after
  each step the recording is aligned with the steps already written (`GameLog.sync`). The frontend may abort
  at a --More-- and resend, a save drops the S command itself, a failed save goes back to before the S, and
  so on; whenever the recording is shorter than or differs from what was written, an "undo N steps" line is
  written first. Replaying the keys in the file (after applying the undo lines) therefore gives exactly the
  recording.
- Save and quit / autosave on window close: a line is written, the file is renamed to "saved", and the file
  name is stored in the side file next to the save (`"gamelog"`). Loading the save continues the same file
  with a "continued from a save" line. If the original file cannot be found (rotated away, an old save), a
  new one is started that first repeats the keys already in the save (without messages).
- Result: died / won / quit (/ internal error), level reached, cause of death, score, total turns.
- Only real games are logged; games started from the test-only debug start are not.
- Replaying relies only on the seed, the rules version, the starting options and the key sequence; messages,
  turns and levels are only for people to read.
- Fields for people only, not used for replay (older logs without them still load and replay): the header's
  `player:`, and each step's hit points "now/max" (the values the player could see on the status bar; steps
  written without a turn get "?").
- Games played by the computer (the `ai` package) use the same format. Their header says `player: AI (recipe)`,
  and a step can carry one more line, the thought: why the computer chose it, "[id values] Chinese / English".
- Rotation (keep only the latest KEEP games) applies only to finished games (died / won / quit / error);
  saved / playing logs are never rotated. The "kept" subfolder of game-logs (shown as "Kept forever") is
  never touched: "Keep this game forever" on the result screen copies a log there
  (`GameLogStore.keep_copy`, adding a suffix instead of overwriting), and players can also put any log there
  by hand.

The Chinese half of the bilingual file format lives in frontend/i18n/gamelog_zh.py. This module does not
depend on pygame.
"""

from __future__ import annotations

import json
import os
import re
import time

from .i18n import gamelog_zh as Z
from .paths import gamelogs_dir

KEEP = 30
KEPT_DIR = "kept"                   # "Kept forever" subfolder of game-logs: never rotated
ENDED = ("died", "won", "quit", "error")    # only these are rotated (saved / playing never are)
FILE_RE = re.compile(r"^rogue-\d{8}-\d{6}(?:-\d+)?-.+-(playing|saved|died|won|quit|error)\.txt$")
STATE_OF_REASON = {"killed": "died", "won": "won", "quit": "quit", "anomaly": "error"}

# ---------------------------------------------------------------- how keys are written
KEY_NAMES = {" ": "SPACE", "\r": "ENTER", "\x1b": "ESC", "\t": "TAB", "\x08": "BS", "\x7f": "DEL"}
NAME_KEYS = {v: k for k, v in KEY_NAMES.items()}
EMPTY = Z.EMPTY_KEYS


def encode_keys(s: str) -> str:
    """A chunk of keys -> readable form: keys separated by spaces; SPACE, ENTER, ESC, ^letter for Ctrl+letter,
    U+XXXX for whitespace or unprintable characters, everything else as is (including characters typed into
    a name)."""
    if s == "":
        return EMPTY
    out = []
    for ch in s:
        if ch in KEY_NAMES:
            out.append(KEY_NAMES[ch])
        elif ord(ch) < 32:
            out.append("^" + chr(ord(ch) + 64))
        elif ch.isspace() or not ch.isprintable():
            out.append("U+%04X" % ord(ch))
        else:
            out.append(ch)
    return " ".join(out)


def decode_keys(t: str) -> str:
    """Inverse of encode_keys."""
    t = t.strip()
    if t == EMPTY:
        return ""
    out = []
    for tok in t.split(" "):
        if tok == "":
            continue
        if tok in NAME_KEYS:
            out.append(NAME_KEYS[tok])
        elif len(tok) == 1:
            out.append(tok)
        elif len(tok) == 2 and tok[0] == "^" and 64 <= ord(tok[1]) < 96:
            out.append(chr(ord(tok[1]) - 64))
        elif tok.startswith("U+"):
            out.append(chr(int(tok[2:], 16)))
        else:
            raise ValueError("bad key token %r" % tok)
    return "".join(out)


# ---------------------------------------------------------------- fixed strings of the file format
STEPS_HEAD = Z.STEPS_HEAD
END_HEAD = Z.END_HEAD
STEP_RE = Z.STEP_RE                 # hit points after turn and level are optional (older logs lack them)
MSG_MARK = "    · "                 # one message of this step (Chinese / original English)
PLAYER_HUMAN = Z.PLAYER_HUMAN
PLAYER_AI = "AI"
THOUGHT_MARK = Z.THOUGHT_MARK
UNDO_RE = Z.UNDO_RE
KV_RE = re.compile(r"^([a-z_]+): (.*)$")
RESUME_MARK = Z.RESUME_MARK
SUSPEND_MARKS = Z.SUSPEND_MARKS
UNDO_TEXT = Z.UNDO_TEXT
HEADER_COMMENT = Z.HEADER_COMMENT
STEPS_COMMENT = Z.STEPS_COMMENT


def now_text() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime())


def safe_name(name: str) -> str:
    """Character name -> part of a file name: keeps letters and digits (any script), underscores and hyphens,
    at most 20 characters."""
    out = "".join(ch if (ch.isalnum() or ch in "_-") else "_" for ch in (name or "").strip())
    out = out.strip("_")[:20]
    return out or "noname"


def message_pairs(res) -> list[tuple[str, str]]:
    """The messages of one step as [(Chinese, original English)], empty ones dropped."""
    from .i18n import _is_msgrec, render, render_message
    from .i18n import records
    out = []
    for m in records.step_messages(res):
        en = (m.text or "").strip()
        zh = en
        r = m.rec
        if r is not None:
            try:
                zh = (render_message(r, "zh") if _is_msgrec(r) else render(r, "zh")).strip()
            except Exception:
                zh = en
        zh = zh.expandtabs(8).replace("\n", " ")
        en = en.expandtabs(8).replace("\n", " ")
        if zh or en:
            out.append((zh, en))
    return out


# ---------------------------------------------------------------- reading
def read_log(path: str, messages: bool = False) -> dict:
    """Read a game log. Returns {'header': {...}, 'chunks': [key chunks], 'auto': [bool], 'marks': [(turn, level)
    or None], 'hp': [(hp, max hp) or None], 'thoughts': [the computer's reason or ''], 'end': {...} or None,
    'resumes': number of continues, 'suspends': number of save-and-quits, 'undos': number of undo lines}; with
    messages=True also 'messages': [[that step's message lines, verbatim]]. The undo lines have already been
    applied, so chunks is exactly the game's recording; every other list lines up with chunks. Older logs without
    hit points give None in hp."""
    header: dict = {}
    end = None
    chunks: list[str] = []
    auto: list[bool] = []
    marks: list = []
    hps: list = []
    thoughts: list[str] = []
    msgs: list = []
    resumes = suspends = undos = 0
    state = "head"
    with open(path, encoding="utf-8") as f:
        for raw in f:
            line = raw.rstrip("\r\n")
            if line == STEPS_HEAD:
                state = "steps"
                continue
            if line == END_HEAD:
                state = "end"
                end = {}
                continue
            if line.startswith(RESUME_MARK):
                resumes += 1
                state = "steps"
                continue
            if line.startswith(SUSPEND_MARKS):
                suspends += 1
                continue
            if state == "steps" and chunks and line.startswith(THOUGHT_MARK):
                th = line[len(THOUGHT_MARK):].strip()
                if th == Z.THOUGHT_SAME:
                    th = thoughts[-2] if len(thoughts) > 1 else ""
                thoughts[-1] = th
                continue
            if messages and state == "steps" and chunks and line.startswith(MSG_MARK):
                msgs[-1].append(line[len(MSG_MARK):])
                continue
            if not line or line.startswith("#") or line.startswith(" "):
                continue
            if state == "head" or state == "end":
                m = KV_RE.match(line)
                if m:
                    (header if state == "head" else end)[m.group(1)] = m.group(2)
                continue
            m = STEP_RE.match(line)
            if m:
                chunks.append(decode_keys(m.group(6)))
                auto.append(bool(m.group(5)))
                t, d = m.group(2), m.group(3)
                marks.append((int(t), int(d)) if t.isdigit() and d.isdigit() else None)
                hps.append(parse_hp(m.group(4)))
                thoughts.append("")
                msgs.append([])
                continue
            m = UNDO_RE.match(line)
            if m:
                undos += 1
                k = int(m.group(1))
                if k > len(chunks):
                    raise ValueError("undo past the start")
                for col in (chunks, auto, marks, hps, thoughts, msgs):
                    del col[len(col) - k:]
    out = {"header": header, "chunks": chunks, "auto": auto, "marks": marks, "hp": hps, "thoughts": thoughts,
           "end": end, "resumes": resumes, "suspends": suspends, "undos": undos}
    if messages:
        out["messages"] = msgs
    return out


def parse_hp(t):
    """"12/16" -> (12, 16); missing, "?" or malformed -> None."""
    if not t or "/" not in t:
        return None
    a, _, b = t.partition("/")
    try:
        return int(a), int(b)
    except ValueError:
        return None


def is_ai(header: dict) -> bool:
    """Was this game played by the computer? (Older logs have no player field: a person.)"""
    return str(header.get("player", "")).startswith(PLAYER_AI)


_TAG_RE = re.compile(r"^\[[^\]]*\]\s*")


def thought_text(raw: str, lang: str = "en") -> str:
    """A step's thought as shown to people: without the leading "[id values]", in one language."""
    s = _TAG_RE.sub("", (raw or "").strip(), count=1)
    if Z.SEP not in s:
        return s
    zh, _, en = s.partition(Z.SEP)
    return (zh if lang == "zh" else en).strip()


# ---------------------------------------------------------------- writing
class GameLog:
    """The log file of one game (append only). logged = the key chunks already written (after undos), used to
    align with the recording."""

    def __init__(self, store: "GameLogStore", name: str, logged=None) -> None:
        self.store = store
        self.name = name
        self.logged: list[str] = list(logged or ())

    @property
    def path(self) -> str:
        return os.path.join(self.store.dir, self.name)

    def write(self, lines) -> None:
        with open(self.path, "a", encoding="utf-8") as f:
            f.write("".join(l + "\n" for l in lines))
            f.flush()

    def sync(self, game, res=None, auto: bool = False, level: int | None = None, reason: str | None = None,
             chunks=None, status=None) -> None:
        """Align the recording (chunks, by default game.recording.chunks) with the steps already written: steps
        written but no longer in the recording get an undo line, new chunks get one line each. The last chunk
        carries the turn, the level (level: the caller's view.status.level), hit points (status: the caller's
        view.status, or game.view().status when not given) and that step's messages (res)."""
        if chunks is None:
            chunks = game.recording.chunks
        chunks = tuple(chunks)
        n = len(self.logged)
        if len(chunks) >= n and tuple(self.logged) == chunks[:n]:
            common = n
        else:
            common = 0
            top = min(n, len(chunks))
            while common < top and self.logged[common] == chunks[common]:
                common += 1
        lines = []
        if common < n:
            k = n - common
            if reason is None:
                reason = "resend" if (k == 1 and len(chunks) == n) else "back"
            lines.append(Z.UNDO_LINE % (k, UNDO_TEXT.get(reason, UNDO_TEXT["back"])))
            del self.logged[common:]
        if len(chunks) > common:
            if res is not None and (status is None or level is None):
                st = game.view().status
                status = status if status is not None else st
                level = level if level is not None else st.level
            for i in range(common, len(chunks)):
                last = i == len(chunks) - 1 and res is not None
                t = str(game.turn) if last else "?"
                d = str(level) if last and level is not None else "?"
                hp = "%d/%d" % (status.hp, status.max_hp) if (last and status is not None) else "?"
                tag = Z.KEYS_TAG_AUTO if (last and auto) else Z.KEYS_TAG
                lines.append(Z.STEP_LINE % (i + 1, t, d, hp, tag, encode_keys(chunks[i])))
                if last:
                    for zh, en in message_pairs(res):
                        lines.append(MSG_MARK + (zh if zh == en else Z.PAIR % (zh, en)))
            self.logged.extend(chunks[common:])
        if lines:
            self.write(lines)

    def add_steps(self, steps) -> None:
        """Append steps of a game played outside this module (`rogue_native.Player.advance`), one tuple per step:
        number, keys, turn, level, hit points, maximum, thought, messages, message records."""
        from types import SimpleNamespace
        lines = []
        for n, keys, turn, level, hp, max_hp, thought, messages, recs in steps:
            if n != len(self.logged) + 1:
                raise ValueError("step %d does not follow step %d" % (n, len(self.logged)))
            lines.append(Z.STEP_LINE % (n, turn, level, "%d/%d" % (hp, max_hp), Z.KEYS_TAG, encode_keys(keys)))
            if thought:
                lines.append(THOUGHT_MARK + thought)
            if messages or recs:
                for zh, en in message_pairs(SimpleNamespace(messages=messages, message_records=recs)):
                    lines.append(MSG_MARK + (zh if zh == en else Z.PAIR % (zh, en)))
            self.logged.append(keys)
        if lines:
            self.write(lines)

    def suspend(self, game, kind: str, chunks=None) -> str:
        """Save and quit (kind 'saved', chunks = the chunks of the saved recording) / autosave on window close
        ('closed'): align, write a line, rename the file to "saved". Returns the new file name."""
        self.sync(game, chunks=chunks, reason="save")
        mark = SUSPEND_MARKS[0] if kind == "saved" else SUSPEND_MARKS[1]
        self.write(["%s: %s ----" % (mark, now_text())])
        self.name = self.store.rename(self.name, "saved")
        return self.name

    def abandon(self) -> None:
        """A different game was started while this one was neither finished nor saved (does not happen in normal
        play): an empty log (just created) is deleted, otherwise a line is written and the file is kept."""
        if not self.logged:
            try:
                os.remove(self.path)
            except OSError:
                pass
            return
        self.write([Z.ABANDON_LINE % now_text()])

    def reopen(self) -> None:
        """The save could not be written (invalid file name, etc.) and the game went back to before the S:
        write a line and rename the file back to "playing"."""
        self.write([Z.REOPEN_LINE % now_text()])
        self.name = self.store.rename(self.name, "playing")

    def finish(self, game, result: dict, level: int | None = None) -> str:
        """The game ended (died / won / quit / internal error): align, write the result, rename the file.
        Returns the new file name."""
        self.sync(game, level=level)
        reason = result.get("reason", "")
        state = STATE_OF_REASON.get(reason, "error")
        cause = str(result.get("killer") or "") if reason == "killed" else ""
        cause_zh = cause
        kr = result.get("killer_record")
        if cause and kr is not None:
            try:
                from .i18n import render
                cause_zh = render(kr, "zh")
            except Exception:
                cause_zh = cause
        lvl = result.get("level", level if level is not None else 0)
        score = result.get("score", 0)
        summary = Z.SUMMARY % (Z.RESULT[state], lvl)
        if cause:
            summary += Z.SUMMARY_CAUSE % cause_zh
        summary += Z.SUMMARY_TAIL % (score, game.turn)
        self.write(["", END_HEAD, summary,
                    "result: " + state,
                    "level: %s" % lvl,
                    "cause: " + (cause or "-"),
                    "score: %s" % score,
                    "turns: %d" % game.turn,
                    "ended: " + now_text()])
        self.name = self.store.rename(self.name, state)
        return self.name


class GameLogStore:
    """The game-logs folder: create new logs, find the original log when a save is loaded, rename, rotate."""

    def __init__(self, directory: str | None = None, keep: int | None = KEEP) -> None:
        self.dir = directory or gamelogs_dir()
        self.keep = keep                    # None = never rotate

    @property
    def kept_dir(self) -> str:
        return os.path.join(self.dir, KEPT_DIR)

    def kept_list(self) -> list[str]:
        """The .txt files in the kept folder (any name: players may put logs there by hand)."""
        d = self.kept_dir
        if not os.path.isdir(d):
            return []
        return sorted(n for n in os.listdir(d)
                      if n.lower().endswith(".txt") and os.path.isfile(os.path.join(d, n)))

    def keep_copy(self, path: str) -> str:
        """"Keep this game forever": copy a log into kept (creating it if needed). A name that is already taken
        gets a suffix "-2", "-3", ... instead of being overwritten. Returns the full path of the copy."""
        import shutil
        d = self.kept_dir
        os.makedirs(d, exist_ok=True)
        base = os.path.basename(path)
        stem, ext = os.path.splitext(base)
        dst = os.path.join(d, base)
        i = 2
        while os.path.exists(dst):
            dst = os.path.join(d, "%s-%d%s" % (stem, i, ext))
            i += 1
        # Copy to a temporary name first, then rename (the target is known not to exist), so a failed copy
        # never leaves half a file behind.
        tmp = dst + ".part"
        shutil.copyfile(path, tmp)
        try:
            os.rename(tmp, dst)
        except OSError:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
        return dst

    def list(self) -> list[str]:
        if not os.path.isdir(self.dir):
            return []
        return sorted(n for n in os.listdir(self.dir)
                      if FILE_RE.match(n) and os.path.isfile(os.path.join(self.dir, n)))

    def rename(self, name: str, state: str) -> str:
        """Change the state (the last part of the file name). If the target already exists it is not
        overwritten (two games started in the same second can share a name); the next free number for that
        moment is used instead."""
        m = FILE_RE.match(name)
        if m is None or m.group(1) == state:
            return name
        new = name[:m.start(1)] + state + ".txt"
        if os.path.exists(os.path.join(self.dir, new)):
            stem = name[:m.start(1)]                    # rogue-date-time[-n]-name-
            new = self._free_name(stem, state)
        os.rename(os.path.join(self.dir, name), os.path.join(self.dir, new))
        return new

    STATES = ("playing", "saved", "died", "won", "quit", "error")

    def _stem_taken(self, stem: str) -> bool:
        """Whether some log (in any state) already uses the prefix "rogue-date-time[-n]-name-"."""
        return any(os.path.exists(os.path.join(self.dir, stem + st + ".txt")) for st in self.STATES)

    def _free_name(self, stem: str, state: str) -> str:
        """stem is taken: add a number after the time (-2, -3, ...) until no file in any state uses the
        prefix."""
        m = re.match(r"^(rogue-\d{8}-\d{6})(?:-\d+)?(-.+-)$", stem)
        base, tail = (m.group(1), m.group(2)) if m else (stem.rstrip("-"), "-")
        i = 2
        while self._stem_taken("%s-%d%s" % (base, i, tail)):
            i += 1
        return "%s-%d%s%s.txt" % (base, i, tail, state)

    def rotate(self, protect: str | None = None) -> list[str]:
        """Keep only the latest `keep` finished games (died / won / quit / error, by modification time);
        saved / playing logs are never deleted. Only files directly in game-logs whose names match FILE_RE
        are deleted (the kept subfolder is never touched), and never `protect`. keep=None means no rotation.
        Returns the names of the deleted files."""
        if self.keep is None:
            return []
        names = [n for n in self.list() if FILE_RE.match(n).group(1) in ENDED]
        if len(names) <= self.keep:
            return []

        def mtime(n):
            try:
                return os.path.getmtime(os.path.join(self.dir, n))
            except OSError:
                return 0.0
        names.sort(key=lambda n: (mtime(n), n), reverse=True)
        gone = []
        for n in names[self.keep:]:
            if n == protect:
                continue
            try:
                os.remove(os.path.join(self.dir, n))
                gone.append(n)
            except OSError:
                pass
        return gone

    def _new_name(self, who: str) -> str:
        stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime())
        base = "rogue-%s" % stamp
        tail = "-%s-" % safe_name(who)
        # Another game with the same second and name may already have been renamed to quit / died / ...
        if not self._stem_taken(base + tail):
            return base + tail + "playing.txt"
        return self._free_name(base + tail, "playing")

    def _header(self, game, meta: dict) -> list[str]:
        from core import CORE_VERSION
        from .version import version_text
        rec = game.recording
        ai = str(meta.get("player", "")).startswith(PLAYER_AI)
        return [Z.TITLE, HEADER_COMMENT,
                "seed: %d" % rec.seed,
                "rules: " + (rec.core_version or CORE_VERSION),
                "version: " + version_text(),
                "started: " + now_text(),
                "player: " + str(meta.get("player") or PLAYER_HUMAN),
                "name: " + str(meta.get("name", "")),
                "keys: " + str(meta.get("keys", "")),
                "language: " + str(meta.get("language", "")),
                "options: " + json.dumps(rec.options.to_dict(), ensure_ascii=False, sort_keys=True),
                STEPS_COMMENT] + ([Z.THOUGHTS_COMMENT] if ai else []) + [STEPS_HEAD]

    def new(self, game, meta: dict, backfill: bool = False) -> GameLog:
        """Start a new log (header included). backfill: a save is being loaded but its log was not found; say
        so, then write the keys already in the recording."""
        os.makedirs(self.dir, exist_ok=True)
        log = GameLog(self, self._new_name(meta.get("name", "")))
        lines = self._header(game, meta)
        if backfill:
            lines.extend(Z.BACKFILL)
        log.write(lines)
        self.rotate(protect=log.name)
        return log

    def resume(self, name: str | None, game, meta: dict) -> GameLog:
        """Continue from a save: keep writing the original log (name comes from the save's side file; if it is
        missing or does not match, look for an unfinished log with the same seed) and write a "continued" line.
        If none is found, start a new log that repeats the keys so far. The caller syncs afterwards."""
        seed = game.recording.seed
        chunks = tuple(game.recording.chunks)
        cands = []
        if name and FILE_RE.match(name):
            cands.append(name)
        cands += [n for n in sorted(self.list(), reverse=True) if n != name and n.endswith("-saved.txt")]
        for n in cands:
            try:
                info = read_log(os.path.join(self.dir, n))
                if (info["end"] is not None or info["header"].get("seed") != str(seed)):
                    continue
                logged = info["chunks"]
            except (OSError, ValueError, UnicodeDecodeError):
                continue
            if n != name and tuple(logged[:len(chunks)]) != chunks[:len(logged)]:
                continue
            log = GameLog(self, n, logged)
            log.name = self.rename(n, "playing")
            log.write(["%s: %s ----" % (RESUME_MARK, now_text())])
            self.rotate(protect=log.name)
            return log
        return self.new(game, meta, backfill=True)


def log_recording(info: dict):
    """read_log's result -> core's Recording of that game."""
    from core import GameOptions, Recording
    h = info["header"]
    seed = int(h["seed"])
    opts = dict(json.loads(h.get("options", "{}")))
    opts.setdefault("unicode_input", False)
    return Recording(seed, GameOptions.from_dict(opts), tuple(info["chunks"]), h.get("rules", ""))


def game_at_start(info: dict):
    """For watching: the game as it was before the log's first step."""
    from core import Game
    rec = log_recording(info)
    return Game(rec.seed, rec.options)
