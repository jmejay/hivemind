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
import tempfile
from datetime import datetime
from pathlib import Path

JOB = re.compile(r"J[1-9]\d*")
NEED = re.compile(r"[JDP][1-9]\d*")
OPEN, CLOSED, DROPPED = "open", "closed", "dropped"
FIELDS = ("subject", "role", "launcher", "terminal", "worktree", "branch", "base")


class Wrong(Exception):
    """Why nothing was written, in words for whoever asked."""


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
        raise Wrong(f"a scope path is given from the top of the checkout, without `..`: {path!r}")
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


class Store:
    def __init__(self, key: str, home: Path | None = None):
        self.folder = (home or state_home()) / key / "jobs"

    def path(self, job: str) -> Path:
        if not JOB.fullmatch(job):
            raise Wrong(f"a job is J and its number, like J3, and not {job!r}")
        return self.folder / f"{job}.json"

    def get(self, job: str) -> dict | None:
        try:
            return json.loads(self.path(job).read_text())
        except FileNotFoundError:
            return None
        except ValueError:
            raise Wrong(f"{self.path(job)} cannot be read as a record. Nothing was changed")

    def need(self, job: str) -> dict:
        record = self.get(job)
        if record is None:
            raise Wrong(f"the job store has no {job}. Open it first: job open {job} …")
        return record

    def all(self) -> list[dict]:
        found = [self.get(path.stem) for path in self.folder.glob("J*.json") if JOB.fullmatch(path.stem)]
        return sorted((record for record in found if record), key=lambda record: number(record["id"]))

    @contextlib.contextmanager
    def locked(self):
        """One writer at a time for the whole store, so that two jobs opened in the same moment see each other's scope."""
        self.folder.mkdir(parents=True, exist_ok=True)
        held = os.open(self.folder, os.O_RDONLY)
        try:
            fcntl.flock(held, fcntl.LOCK_EX)
            yield
        finally:
            os.close(held)

    def put(self, record: dict) -> None:
        """Written beside and moved in place, so that a reader never finds half a record."""
        with tempfile.NamedTemporaryFile("w", dir=self.folder, prefix=".", suffix=".tmp", delete=False) as draft:
            json.dump(record, draft, indent=1, ensure_ascii=False)
            draft.write("\n")
        os.replace(draft.name, self.path(record["id"]))

    def open(self, job: str, facts: dict, scope: list[str], needs: list[str], shared: str = "") -> dict:
        scope = list(dict.fromkeys(clean(path) for path in scope))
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
            record = {"id": job, "status": OPEN, **{name: facts.get(name) or "" for name in FIELDS}, "scope": scope,
                      "needs": list(dict.fromkeys(needs)), "shared": shared, "opened": now(), "closed": "", "events": []}
            self.note(record, "opened")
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
        """A job is met once it is closed, a decision or a trial once the log has the person's answer to it."""
        if need[0] == "J":
            other = self.get(need)
            return bool(other) and other["status"] == CLOSED
        return need in answered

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
