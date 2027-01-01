"""The job store: one small file for each job, which programs read in place of the run log's sentences.

    <state>/<project key>/jobs/J3.json

`<state>` is $XDG_STATE_HOME/hivemind, or ~/.local/state/hivemind. It is outside every project, so no worktree holds
a copy and a blind reviewer's folder says nothing of it. bin/coordinator writes here and nobody else does: a record
is changed under a lock and put in place whole, and the line that the run log gets is made from the record, so the
two cannot say different things. Stdlib only.
"""
from __future__ import annotations

import contextlib
import fcntl
import fnmatch
import json
import os
import re
import shlex
import tempfile
import time
from datetime import datetime
from pathlib import Path

JOB = re.compile(r"J[1-9]\d*")
NEED = re.compile(r"[JDP][1-9]\d*")
OPEN, CLOSED, DROPPED = "open", "closed", "dropped"
FIELDS = ("subject", "role", "launcher", "terminal", "worktree", "branch", "base")
BLANK = {**dict.fromkeys(FIELDS, ""), "scope": [], "protect": [], "needs": [], "shared": "", "opened": "", "closed": "", "events": []}


class Wrong(Exception):
    """Why nothing was written, in words for whoever asked."""


class Broken(Wrong):
    """A record that is there and cannot be read: a full disk, a hand in the file. It stands in the way of its own job only."""


def state_home(env: dict | None = None) -> Path:
    env = os.environ if env is None else env
    if env.get("XDG_STATE_HOME"):
        return Path(env["XDG_STATE_HOME"]) / "hivemind"
    if not env.get("HOME"):
        raise Wrong("HOME is not set, so there is no place to keep the job store")
    return Path(env["HOME"]) / ".local" / "state" / "hivemind"


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def number(job: str) -> int:
    return int(job[1:])


def clean(path: str) -> str:
    """A scope path as git names it: from the top of the checkout, with `/`, and a folder ends in `/`."""
    text = path.strip().replace(os.sep, "/")
    folder = text.endswith("/")
    parts = [part for part in text.split("/") if part not in ("", ".")]
    if not parts or text.startswith("/") or ".." in parts:
        raise Wrong(f"a scope path is given from the top of the checkout, without `..`: {path!r}. The whole checkout is '*'")
    return "/".join(parts) + ("/" if folder else "")


def covers(pattern: str, path: str) -> bool:
    """Whether a scope path takes in a file: a folder everything under it, a pattern with * what it matches, a file itself."""
    if any(c in pattern for c in "*?["):
        return fnmatch.fnmatchcase(path, pattern) or fnmatch.fnmatchcase(path, pattern.rstrip("/") + "/*")
    return path.startswith(pattern) if pattern.endswith("/") else path == pattern or path.startswith(pattern + "/")


def overlap(one: str, other: str) -> bool:
    """Whether two scope paths could both own one file. A pattern is taken at its fixed start, so this errs towards yes."""
    def start(pattern: str) -> str:
        fixed = re.split(r"[*?\[]", pattern, maxsplit=1)[0]
        return fixed if fixed == pattern else fixed.rpartition("/")[0] + "/" if "/" in fixed else ""
    a, b = start(one), start(other)
    if not a or not b:
        return True
    return covers(a, b.rstrip("/")) or covers(b, a.rstrip("/"))


def take(held: int, what: str, seconds: float = 10) -> None:
    """The lock on an open file or folder, or a refusal: a program that hangs with it in hand stops nobody for good."""
    until = time.monotonic() + seconds
    while True:
        try:
            return fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if time.monotonic() >= until:
                raise Wrong(f"{what} is locked by another program. Nothing was changed: try again")
            time.sleep(0.05)


class Store:
    def __init__(self, key: str, home: Path | None = None):
        self.folder = (home or state_home()) / key / "jobs"

    def path(self, job: str) -> Path:
        if not JOB.fullmatch(job):
            raise Wrong(f"a job is J and its number, like J3, and not {job!r}")
        return self.folder / f"{job}.json"

    def get(self, job: str) -> dict | None:
        try:
            record = json.loads(self.path(job).read_text())
            if record["id"] != job or record["status"] not in (OPEN, CLOSED, DROPPED):
                raise ValueError
            record = {**BLANK, **record}
            if any(type(record[name]) is not type(usual) for name, usual in BLANK.items()):
                raise ValueError
            datetime.fromisoformat(record["opened"])
            return record
        except FileNotFoundError:
            return None
        except (OSError, ValueError, KeyError, TypeError):
            raise Broken(f"{self.path(job)} cannot be read as a record. Nothing was changed")

    def need(self, job: str) -> dict:
        record = self.get(job)
        if record is None:
            raise Wrong(f"the job store has no {job}. Open it first: job open {job} …")
        return record

    def all(self) -> list[dict]:
        """Every record that can be read. One that cannot is in `broken`, and keeps nobody from the others."""
        return self.sorted_out()[0]

    def broken(self) -> list[str]:
        return self.sorted_out()[1]

    def sorted_out(self) -> tuple[list[dict], list[str]]:
        records, broken = [], []
        for job in sorted((path.stem for path in self.folder.glob("J*.json") if JOB.fullmatch(path.stem)), key=number):
            try:
                records += filter(None, [self.get(job)])
            except Broken:
                broken.append(job)
        return records, broken

    @contextlib.contextmanager
    def locked(self):
        """One writer at a time for the whole store, so that two jobs opened in the same moment see each other's scope."""
        self.folder.mkdir(parents=True, exist_ok=True)
        held = os.open(self.folder, os.O_RDONLY)
        try:
            take(held, "the job store")
            yield
        finally:
            os.close(held)

    def put(self, record: dict) -> None:
        """Written beside and moved in place, so that a reader never finds half a record."""
        with tempfile.NamedTemporaryFile("w", dir=self.folder, prefix=".", suffix=".tmp", delete=False, encoding="utf-8") as draft:
            try:
                json.dump(record, draft, indent=1, ensure_ascii=False)
                draft.write("\n")
                draft.flush()
                os.fsync(draft.fileno())
                os.replace(draft.name, self.path(record["id"]))
            except BaseException:  # a full disk: what was there stays, and no draft is left beside it
                with contextlib.suppress(OSError):
                    os.unlink(draft.name)
                raise

    def close_broken(self, job: str, status: str) -> Path:
        """A job whose record cannot be read can still be closed. What was there is kept beside it, and the number stays used."""
        with self.locked():
            aside = self.path(job).with_suffix(f".unreadable-{time.time_ns()}")
            os.replace(self.path(job), aside)
            record = {**BLANK, "id": job, "status": status, "opened": now(), "closed": now(), "events": []}
            self.note(record, f"{status}, without what it held: that is in {aside.name}")
            self.put(record)
        return aside

    def open(self, job: str, facts: dict, scope: list[str], needs: list[str], shared: str = "", protect: list[str] = ()) -> dict:
        scope, protect = (list(dict.fromkeys(clean(path) for path in paths)) for paths in (scope, protect))
        for need in needs:
            if not NEED.fullmatch(need) or need == job:
                raise Wrong(f"a job waits for other jobs, decisions or trials by their numbers (J2, D5, P1), and not for {need!r}")
        with self.locked():
            if self.get(job):
                raise Wrong(f"{job} is in the job store already, and a number is never used twice. Nothing was written")
            taken = [(other["id"], theirs, mine) for other in self.all() if other["status"] == OPEN
                     for theirs in other["scope"] for mine in scope if overlap(theirs, mine)]
            if taken and not shared:
                said = "; ".join(f"{owner} owns {theirs}" for owner, theirs, _ in taken[:3])
                raise Wrong(f"no two running jobs own the same path, and {said}. Give {job} other paths, close that job first, "
                            "or say why they may share with --shared \"…\". Nothing was written")
            record = {"id": job, "status": OPEN, **{name: facts.get(name) or "" for name in FIELDS}, "scope": scope, "protect": protect,
                      "needs": list(dict.fromkeys(needs)), "shared": shared, "opened": now(), "closed": "", "events": []}
            self.note(record, "opened")
            self.put(record)
        return record

    def widen(self, job: str, scope: list[str], protect: list[str], shared: str = "") -> dict:
        """More paths for a job that runs. What it has is never taken away here: a worker may have built on it."""
        scope, protect = (list(dict.fromkeys(clean(path) for path in paths)) for paths in (scope, protect))
        with self.locked():
            record = self.need(job)
            if record["status"] != OPEN:
                raise Wrong(f"{job} is {record['status']}, and only a running job has a scope. Nothing was written")
            taken = [(other["id"], theirs) for other in self.all() if other["status"] == OPEN and other["id"] != job
                     for theirs in other["scope"] for mine in scope if overlap(theirs, mine)]
            if taken and not shared:
                said = "; ".join(f"{owner} owns {theirs}" for owner, theirs in taken[:3])
                raise Wrong(f"no two running jobs own the same path, and {said}. Say why they may share with --shared \"…\". Nothing was written")
            record["scope"] = list(dict.fromkeys(record["scope"] + scope))
            record["protect"] = list(dict.fromkeys(record.get("protect", []) + protect))
            record["shared"] = shared or record["shared"]
            self.note(record, "scope widened")
            self.put(record)
        return record

    def change(self, job: str, what: str, **fields) -> dict:
        with self.locked():
            record = self.need(job)
            record.update(fields)
            self.note(record, what)
            self.put(record)
        return record

    @staticmethod
    def note(record: dict, what: str) -> None:
        record["events"].append({"at": now(), "what": what})

    def met(self, need: str, answered: set[str]) -> bool:
        """A job is met once it is closed, a decision or a trial once the log has the person's answer to it. `answered` is what
        the log says of each."""
        if need[0] == "J":
            try:
                other = self.get(need)
            except Broken:
                return False
            if other:
                return other["status"] == CLOSED
        return need in answered  # also a job from before the store: then the log's `closed` line says it

    def waiting(self, record: dict, answered: set[str]) -> list[str]:
        return [need for need in record["needs"] if not self.met(need, answered)]


def dispatched_line(record: dict) -> str:
    """The run log's `dispatched` line, as the guide gives it (7.9), from the record."""
    parts = [f"{record['id']} dispatched", record["terminal"], record["role"], record["worktree"],
             f"branch {record['branch']} from {record['base']}", "scope " + ", ".join(record["scope"])]
    if record["launcher"]:
        parts.append(f"launcher {record['launcher']}")
    return " · ".join(parts)


def age(since: str, until: str = "") -> str:
    spent = (datetime.fromisoformat(until or now()) - datetime.fromisoformat(since)).total_seconds()
    return f"{spent / 3600:.1f} h" if spent >= 3600 else f"{int(spent // 60)} min"


def board_line(record: dict, waits: list[str], runs: str) -> str:
    parts = [record["id"], record["subject"] or "no subject", " ".join(filter(None, (record["role"], record["launcher"]))),
             f"{record['terminal']} ({runs})" if runs else record["terminal"], age(record["opened"])]
    if waits:
        parts.append("waits for " + ", ".join(waits))
    parts.append("scope " + ", ".join(record["scope"]))
    return " · ".join(parts)


# --- the scope guard: what a commit in a job's worktree may hold (bin/coordinator scope-check, run by git's pre-commit hook)

GUARD = "hivemind-scope.json"  # in the worktree's own git folder: beside its HEAD, never in a commit, and of that worktree only
HOOK_MARK = "# hivemind scope guard"
REFUSED = 3  # the exit code of a refusal. Python and the shell end with others when something is wrong with them
GIT_FOLDER = "git-folder"  # in the store, beside `jobs`: which repository has the hook, so that an uninstall finds it


def guard_text(records: list[dict]) -> str:
    """The rules of one worktree: nearly always one job's. If two open jobs share it, what either may commit."""
    def both(name: str) -> list[str]:
        return list(dict.fromkeys(path for record in records for path in record[name]))
    jobs = [record["id"] for record in records]
    return json.dumps({"job": " and ".join(jobs), "jobs": jobs, "allow": both("scope"), "protect": both("protect")}, indent=1) + "\n"


def hook_text(helper: str) -> str:
    """Only the helper's own word for a refusal stops a commit. Gone after an uninstall, half installed or broken, it lets all through."""
    return (f"#!/bin/sh\n{HOOK_MARK}: a job's commit stays inside the paths it was given. Written by hivemind's coordinator.\n"
            f"helper={shlex.quote(helper)}\n"
            '[ -f "$helper" ] && command -v python3 >/dev/null 2>&1 || exit 0\n'
            'python3 -I -B "$helper" scope-check\n'
            f"[ $? -ne {REFUSED} ]\n")


def hook_line(helper: str) -> str:
    """The same for a hook that is the project's own, as one line that may stand anywhere in it."""
    there = shlex.quote(helper)
    return f"[ ! -x {there} ] || {there} scope-check || [ $? -ne {REFUSED} ] || exit 1"


def our_hook(text: str) -> bool:
    """Whether a hook is as it was written here, for any helper. One that somebody added to is theirs."""
    return bool(re.fullmatch(re.escape(hook_text("HELPER")).replace("HELPER", "[^\n]+"), text))


def guards(common: Path) -> list[Path]:
    """The scope files in a repository's git folder: each worktree has its own."""
    return [path for path in (common / GUARD, *sorted(common.glob(f"worktrees/*/{GUARD}"))) if path.is_file()]


def judge(rules: dict, staged: list[tuple[str, str]]) -> tuple[list[str], list[str]]:
    """Of what a commit holds, as (status, path): the paths outside the job's scope, and the protected ones it changes or deletes.
    A new file among the protected ones is new evidence, and is let through if it is in scope."""
    outside = [path for _status, path in staged if not any(covers(pattern, path) for pattern in rules["allow"])]
    harmed = [path for status, path in staged if status[:1] != "A" and any(covers(pattern, path) for pattern in rules.get("protect", []))]
    return outside, harmed


def refusal(rules: dict, outside: list[str], harmed: list[str]) -> str:
    lines = [f"hivemind scope guard: {rules['job']} may not commit this, and nothing was committed."]
    if outside:
        lines.append(f"  outside its scope ({', '.join(rules['allow'])}): {', '.join(outside)}")
    if harmed:
        lines.append(f"  protected, and not to be changed or deleted: {', '.join(harmed)}")
    lines.append("Take them out of the commit (git restore --staged <path>) and commit the rest. If the job needs them, say so to whoever "
                 "gave you the job, and wait: the scope is theirs to widen. Do not go round this with --no-verify.")
    job = rules["jobs"][0] if rules.get("jobs") else rules["job"]
    lines.append(f"(For them: coordinator job scope {job} --add PATH --why \"…\" widens it, and coordinator job close {job} \"…\" ends the check.)")
    return "\n".join(lines)


# --- lessons: which ones the jobs' handoffs named as used, and which as wrong

LESSON = re.compile(r"^- \*\*((?:[a-z][a-z0-9]*-)+[1-9]\d*) · (.+?)\*\*", re.M)


def lessons_in(folders: list[Path]) -> dict[str, str]:
    """Every lesson by its number, with its rule: from the installed lessons files, or the source's and its packs'."""
    return {number: rule.strip() for folder in folders for path in sorted(folder.glob("*.md")) if path.stem != "README"
            for number, rule in LESSON.findall(path.read_text())}


def short(rule: str, words: int = 6) -> str:
    said = rule.split()
    return " ".join(said[:words]).rstrip(".,:;") if len(said) > words else rule.rstrip(".")


def tally(home: Path | None = None) -> dict[str, dict]:
    """For each lesson that any job of any project named: how often as used, how often as wrong, and when last."""
    counts: dict[str, dict] = {}
    for path in sorted((home or state_home()).glob("*/jobs/J*.json")):
        try:
            said = [(kind, number, str(note.get("at", ""))[:10]) for note in json.loads(path.read_text()).get("lessons") or []
                    for kind in ("used", "wrong") for number in note.get(kind, []) if isinstance(number, str)]
        except (OSError, ValueError, AttributeError, TypeError):  # a record that cannot be read counts nothing, and stops nothing
            continue
        for kind, number, day in said:
            one = counts.setdefault(number, {"used": 0, "wrong": 0, "last": ""})
            one[kind] += 1
            one["last"] = max(one["last"], day)
    return counts


def pruning_order(known: dict[str, str], counts: dict[str, dict]) -> list[str]:
    """What goes first when a file is full, as far as counting can say: most often wrong, then never used, then longest unused."""
    def place(number: str):
        one = counts.get(number, {"used": 0, "wrong": 0, "last": ""})
        return -one["wrong"], one["used"] > 0, one["last"], number
    return sorted(known, key=place)
