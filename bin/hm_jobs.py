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
PLANNED, OPEN, CLOSED, DROPPED = "planned", "open", "closed", "dropped"  # a planned job has no worker, no worktree and no guard, and owns no path yet
PROVISIONAL = "provisional"  # where a job stands that is closed and went ahead of the person's answer. It is no status of a record
AHEAD = 2  # how many such jobs there are at most, until the person has settled one
FIELDS = ("subject", "role", "launcher", "terminal", "worktree", "branch", "base")
BLANK = {**dict.fromkeys(FIELDS, ""), "scope": [], "protect": [], "needs": [], "shared": "", "opened": "", "closed": "", "events": [],
         "what": "", "planned": "", "part_of": "", "holds": False,  # `holds`: a larger job, like a version, which is the jobs that are `part_of` it
         "provisional": {}}  # `on` the decision that is open, what was `assumed`, and what it costs to `undo`. Empty again once it is kept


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
            if record["id"] != job or record["status"] not in (PLANNED, OPEN, CLOSED, DROPPED):
                raise ValueError
            record = {**BLANK, **record}
            if any(type(record[name]) is not type(usual) for name, usual in BLANK.items()) or set(record["provisional"]) not in (set(), {"on", "assumed", "undo"}):
                raise ValueError
            datetime.fromisoformat(record["opened"] if record["status"] == OPEN else record["opened"] or record["planned"])
            return record
        except FileNotFoundError:
            return None
        except (OSError, ValueError, KeyError, TypeError):
            raise Broken(f"{self.path(job)} cannot be read as a record. Nothing was changed. When that job is over, job close {job} \"…\" "
                         "closes it, and keeps what was there beside it")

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
        try:
            names = os.listdir(self.folder)  # and not `glob`, which calls a folder that it may not read an empty one
        except FileNotFoundError:
            names = []
        for job in sorted((name[:-5] for name in names if name.endswith(".json") and JOB.fullmatch(name[:-5])), key=number):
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

    def close_broken(self, job: str, status: str, provisional: dict | None = None) -> Path:
        """A job whose record cannot be read can still be closed. What was there is kept beside it, and the number stays used.
        `provisional` is what the log says it went ahead with: a broken file does not make that the person's answer."""
        with self.locked():
            aside = self.path(job).with_suffix(f".unreadable-{time.time_ns()}")
            os.replace(self.path(job), aside)
            record = {**BLANK, "id": job, "status": status, "opened": now(), "closed": now(), "events": [], "provisional": provisional or {}}
            self.note(record, f"{status}, without what it held: that is in {aside.name}")
            self.put(record)
        return aside

    def open(self, job: str, facts: dict, scope: list[str], needs: list[str], shared: str = "", protect: list[str] = (), into: str = "",
             provisional: dict | None = None) -> dict:
        """A new record, or the one of a planned job, which has its paths and its needs already."""
        scope, protect = (list(dict.fromkeys(clean(path) for path in paths)) for paths in (scope, protect))
        numbers(job, needs)
        with self.locked():
            records, broken = self.sorted_out()
            plan = self.get(job)
            if plan and (plan["holds"] or parts(job, records)):
                raise Wrong(f"{job} is a larger job, and no worker gets it: start the jobs in it. Nothing was written")
            if plan and plan["status"] != PLANNED:
                raise Wrong(f"{job} is in the job store already, and a number is never used twice. Nothing was written")
            if plan:
                said = {"scope": scope, "needs": list(dict.fromkeys(needs)), "subject": facts.get("subject"), "part_of": into}
                if other := [name for name, value in said.items() if value and not same(name, value, plan[name])]:
                    raise Wrong(f"{job} is planned with another {' and '.join(OPTIONS[name] for name in other)}. Leave that out, or change the plan first: "
                                f"job plan {job} --change …. Nothing was written")
                scope, needs, into = plan["scope"], plan["needs"], plan["part_of"]
                facts = {**facts, "subject": plan["subject"]}
            elif not scope:
                raise Wrong(f"say which paths {job} owns: --scope PATH …. Only a planned job has them already. Nothing was written")
            elif into:
                larger(into, records)
            if provisional:
                may_go_ahead(facts, needs, records, broken)
            if (taken := owners(scope, job, records)) and not shared:
                said = "; ".join(f"{owner} owns {theirs}" for owner, theirs in taken[:3])
                raise Wrong(f"no two running jobs own the same path, and {said}. Give {job} other paths, close that job first, "
                            "or say why they may share with --shared \"…\". Nothing was written")
            record = {**(plan or {**BLANK, "id": job, "events": []}), "status": OPEN, **{name: facts.get(name) or "" for name in FIELDS}, "scope": scope,
                      "protect": protect, "needs": list(dict.fromkeys(needs)), "shared": shared, "opened": now(), "closed": "", "part_of": into,
                      "provisional": provisional or {}}
            self.note(record, "opened")
            self.put(record)
        return record

    def plan(self, job: str, given: dict, change: bool = False) -> dict:
        """A job before it starts, or a larger one that holds others. With `change`, what is given takes the place of what was there,
        and the rest stays. Of a job that has started only the larger one it is in can change."""
        given = {name: value for name, value in given.items() if value is not None}
        if "scope" in given:
            given["scope"] = list(dict.fromkeys(clean(path) for path in given["scope"]))
        if "needs" in given:
            numbers(job, given["needs"])
            given["needs"] = list(dict.fromkeys(given["needs"]))
        with self.locked():
            records, _ = self.sorted_out()
            there = self.get(job)
            if there and not change:
                raise Wrong(f"{job} is in the job store already, and a number is never used twice. If you mean its plan: job plan {job} --change …. "
                            "Nothing was written")
            if change and not there:
                raise Wrong(f"the job store has no {job} whose plan could change. To plan it, leave out --change. Nothing was written")
            record = {**(there or {**BLANK, "id": job, "status": PLANNED, "planned": now(), "events": []}), **given}
            big = record["holds"] or bool(parts(job, records))
            if there and there["status"] != PLANNED and not big and set(given) != {"part_of"}:
                raise Wrong(f"{job} is {there['status']}, and has no plan any more: only --in can change. A running job gets more paths with "
                            f"job scope {job} --add PATH --why \"…\". Nothing was written")
            if big and record["part_of"]:
                raise Wrong(f"{job} is a larger job, and goes in no other. Put the jobs in it there instead. Nothing was written")
            if big and (record["scope"] or record["needs"]):
                raise Wrong(f"{job} is a larger job, and has no paths, no needs and no worker of its own: give those to the jobs in it. Nothing was written")
            needed = ("subject",) if big else ("subject", "what", "scope") if record["status"] == PLANNED else ()
            if missing := [name for name in needed if not record[name]]:
                raise Wrong(f"say what {job} is: {', '.join(f'--{name}' for name in missing)} …. Nothing was written")
            if record["part_of"] and given.get("part_of"):
                larger(record["part_of"], records)
            if circle := around(record, records):
                raise Wrong(f"{job} would wait for itself: {' → '.join(circle)}. Leave out one of these. Nothing was written")
            self.note(record, "plan changed" if there else "planned")
            self.put(record)
        return record

    def widen(self, job: str, scope: list[str], protect: list[str], shared: str = "") -> dict:
        """More paths for a job that runs. What it has is never taken away here: a worker may have built on it."""
        scope, protect = (list(dict.fromkeys(clean(path) for path in paths)) for paths in (scope, protect))
        with self.locked():
            record = self.need(job)
            if record["status"] != OPEN:
                way = f" Change the plan instead: job plan {job} --change --scope PATH …" if record["status"] == PLANNED else ""
                raise Wrong(f"{job} is {record['status']}, and only a running job has a scope.{way} Nothing was written")
            if (taken := owners(scope, job, self.all())) and not shared:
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

    def keep(self, job: str) -> dict:
        """What went ahead is what the person answered: from now on it is a job like any other."""
        if not self.need(job)["provisional"] or self.need(job)["status"] == DROPPED:
            raise Wrong(f"{job} is not provisional. Nothing was written")
        return self.change(job, "kept", provisional={})

    @staticmethod
    def note(record: dict, what: str) -> None:
        record["events"].append({"at": now(), "what": what})

    # What a job waits for. `answered` is what the log says: each decision and trial with the person's answer, and each closed job from
    # before the store. `known` is what `sorted_out` gave, for whoever asks about many jobs at once.

    def standing(self, job: str, known: tuple | None = None) -> tuple[str | None, dict[str, str]]:
        """Where a job stands, and where each job in it does. A larger one is finished when all in it are, but for those given up, and
        never while there is a record that cannot be read: that job may be in it."""
        records, broken = known or self.sorted_out()
        record = next((one for one in records if one["id"] == job), None)
        inside = {one["id"]: stands(one) for one in parts(job, records)}
        if not record or not (record["holds"] or inside):
            return record and stands(record), {}
        if broken or {PLANNED, OPEN, PROVISIONAL} & set(inside.values()):
            return PLANNED, inside
        return CLOSED if CLOSED in inside.values() else DROPPED if record["status"] == DROPPED else PLANNED, inside

    def waiting(self, record: dict, answered: set[str], known: tuple | None = None) -> list[str]:
        known = known or self.sorted_out()

        def met(need: str) -> bool:
            if need[0] == "J" and need not in known[1] and (stands := self.standing(need, known)[0]):
                return stands == CLOSED
            return need in answered and need not in known[1] or need == record["provisional"].get("on")
        return [need for need in record["needs"] if not met(need)]

    def stops(self, record: dict, answered: set[str], known: tuple | None = None) -> list[str]:
        """Why a planned job cannot start yet, a few words for each reason. Nothing if it can."""
        known = known or self.sorted_out()
        owned: dict[str, list[str]] = {}
        for owner, path in owners(record["scope"], record["id"], known[0]):
            owned.setdefault(owner, []).append(path)
        why = {owner: f"{owner}, which runs and owns {' and '.join(dict.fromkeys(paths))}" for owner, paths in owned.items()}

        def said(need: str) -> str:
            if need in known[1]:
                return f"{need} (its record cannot be read)"
            stands = self.standing(need, known)[0] if need[0] == "J" else OPEN
            if stands == PROVISIONAL:
                return f"{need} (provisional on {next(one['provisional']['on'] for one in known[0] if one['id'] == need)})"
            return {None: f"{need} (the job store does not have it)", DROPPED: f"{need} (given up: job plan {record['id']} --change --needs …)"}.get(stands, need)
        waits = self.waiting(record, answered, known)
        return [why.pop(need, None) or said(need) for need in waits] + list(why.values())


OPTIONS = {"scope": "--scope", "needs": "--needs", "subject": "--subject", "part_of": "--in"}


def same(name: str, one, other) -> bool:
    """Whether two values say the same, in whatever order, and with or without the `/` of a folder."""
    return {path.rstrip("/") for path in one} == {path.rstrip("/") for path in other} if name in ("scope", "needs") else one == other


def numbers(job: str, needs: list[str]) -> None:
    for need in needs:
        if not NEED.fullmatch(need) or need == job:
            raise Wrong(f"a job waits for other jobs, decisions or trials by their numbers (J2, D5, P1), and not for {need!r}")


def stands(record: dict) -> str:
    return PROVISIONAL if record["status"] == CLOSED and record["provisional"] else record["status"]


def ahead(records: list[dict]) -> list[dict]:
    """The jobs that went ahead of an answer and are neither kept nor given up, whether they still run or not."""
    return [record for record in records if record["provisional"] and record["status"] != DROPPED]


def may_go_ahead(facts: dict, needs: list[str], records: list[dict], broken: list[str]) -> None:
    """Refuses a provisional job that would be one too many, that builds on another, or that has no branch of its own."""
    others = [record["id"] for record in ahead(records)]
    if broken:
        raise Wrong(f"the record of {', '.join(broken)} cannot be read, and may be a provisional one too. Nothing was written")
    if len(others) >= AHEAD:
        raise Wrong(f"{' and '.join(others)} are provisional already, and {AHEAD} is the most until the person has settled one. Nothing was written")
    if built_on := [need for need in needs if need in others]:
        raise Wrong(f"{built_on[0]} is provisional, and no provisional job builds on another. Nothing was written")
    for record in records:
        if record["status"] == OPEN and (record["branch"] == facts["branch"] or record["worktree"] == facts["worktree"]):
            raise Wrong(f"a provisional job has a branch and a worktree of its own, and {record['id']} works there. Nothing was written")


def owners(scope: list[str], job: str, records: list[dict]) -> list[tuple[str, str]]:
    """The running jobs, and their paths, that one of these paths runs into."""
    return [(other["id"], theirs) for other in records if other["status"] == OPEN and other["id"] != job
            for theirs in other["scope"] if any(overlap(theirs, mine) for mine in scope)]


def parts(job: str, records: list[dict]) -> list[dict]:
    return [record for record in records if record["part_of"] == job]


def larger(job: str, records: list[dict]) -> None:
    """Refuses a number that holds no jobs."""
    record = next((one for one in records if one["id"] == job), None)
    if record and record["status"] == DROPPED and record["holds"]:
        raise Wrong(f"{job} was given up. Plan another: job plan J… --larger --subject \"…\". Nothing was written")
    if not record or not (record["holds"] or parts(job, records)):
        raise Wrong(f"{job} is no larger job that holds others. Plan one, with a number of its own: job plan J… --larger --subject \"…\". Nothing was written")


def around(record: dict, records: list[dict]) -> list[str]:
    """The way from a planned job through what it needs back to itself. A larger one needs all that is in it. Nothing if there is none."""
    by = {**{one["id"]: one for one in records}, record["id"]: record}
    seen = set()

    def follow(job: str, way: list[str]) -> list[str]:
        for need in [*by[job]["needs"], *(one["id"] for one in parts(job, list(by.values())))]:
            if need == record["id"]:
                return [*way, need]
            if need in by and need not in seen and by[need]["status"] in (PLANNED, OPEN):
                seen.add(need)
                if found := follow(need, [*way, need]):
                    return found
        return []
    return follow(record["id"], [record["id"]])


def planned_line(record: dict) -> str:
    """The run log's line for a plan. A later one for the same job takes its place."""
    line = [f"{record['id']} planned", record["subject"]] + ([record["what"]] if record["what"] else [])
    if record["holds"]:
        return " · ".join([*line, "holds other jobs"])
    line.append("scope " + ", ".join(record["scope"]))
    if record["needs"]:
        line.append("needs " + ", ".join(record["needs"]))
    return " · ".join(line + ([f"part of {record['part_of']}"] if record["part_of"] else []))


def part_line(record: dict) -> str:
    return f"{record['id']} part of {record['part_of'] or 'no larger job'}"


def given_up_line(job: str, why: str) -> str:
    """Not `closed`: for a job that ran, that word asks for a result."""
    return f"{job} plan given up · {why}"


def dispatched_line(record: dict) -> str:
    """The run log's `dispatched` line, as the guide gives it (7.9), from the record."""
    parts = [f"{record['id']} dispatched", record["terminal"], record["role"], record["worktree"],
             f"branch {record['branch']} from {record['base']}", "scope " + ", ".join(record["scope"])]
    if record["launcher"]:
        parts.append(f"launcher {record['launcher']}")
    return " · ".join(parts)


def provisional_line(record: dict) -> str:
    """Written to be read back by `went_ahead`, and by the guided review."""
    about = record["provisional"]
    return f"{record['id']} provisional · {about['on']} · assumed: {about['assumed']} · undo: {about['undo']}"


def went_ahead(job: str, log: list[str]) -> dict:
    """What the log says a job went ahead with, if that is still open: for a job whose record cannot be read."""
    found = {}
    for line in log:
        if said := re.match(rf"{job} provisional · (D\d+) · assumed: (.*) · undo: (.*)", line):
            found = {"on": said[1], "assumed": said[2], "undo": said[3]}
        elif re.match(rf"{job} (kept|closed · dropped)\b", line):
            found = {}
    return found


def age(since: str, until: str = "") -> str:
    spent = (datetime.fromisoformat(until or now()) - datetime.fromisoformat(since)).total_seconds()
    return f"{spent / 3600:.1f} h" if spent >= 3600 else f"{int(spent // 60)} min"


def larger_line(record: dict, inside: dict[str, str], broken: list[str]) -> str:
    given_up = list(inside.values()).count(DROPPED)
    done = f"{list(inside.values()).count(CLOSED)} of {len(inside) - given_up} done" if inside else "nothing in it yet"
    return " · ".join([record["id"], record["subject"] or "no subject", done + (f", {given_up} given up" if given_up else "")
                       + (f". {', '.join(broken)} may be in it too" if broken else "")])


def plan_line(record: dict, stops: list[str]) -> str:
    return f"{record['id']} · {record['subject']} · planned · " + (f"waits for {', '.join(stops)}" if stops else "can start")


def ahead_line(record: dict) -> str:
    about = record["provisional"]
    return " · ".join([record["id"], record["subject"] or "no subject", f"provisional on {about['on']}", f"assumed: {about['assumed']}",
                       f"to undo: {about['undo']}", record["status"]])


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
