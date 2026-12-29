#!/usr/bin/env python3
"""Reads a project's run log for the Catch Up panel, and writes down that the person read a result.

    catchup.py list --project DIR     what is pending, unread or without a result, as JSON
    catchup.py list --from DIR …      the same, for the project that DIR is in (of several, the first one with a log)
    catchup.py mark --project DIR --job J15 --rev r1 --seal HASH …
                                      adds one `read` line for that result to the newest log. Given several times, for each

The log is the only record. Section 7.9 of Hivemind's guide (agent.md) says what its lines mean, and `Logs` follows
the catch-up command there, pattern by pattern. `list` opens files for reading only. `mark` adds a line only when the
result is reported, unread and still worded as the person saw it (HASH comes from `list`). Anything uncertain is
refused with a reason, and nothing is written: of several results, all are marked or none. subjects.py reads the same `Logs`
for the cards of a dashboard. Stdlib only, Python 3.9 or newer.
"""
from __future__ import annotations

import argparse
import datetime
import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

WAIT = 3.0  # seconds to wait for a program that has the log locked
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
FIELDS = {"stage": "stage", "what": "what", "see": "see", "needs you": "needs", "next": "next", "subject": "subject", "tell": "tell"}
DOT = " · ".encode()

# The catch-up command's own patterns, on bytes and one line at a time, as awk has them.
RESULT = re.compile(rb"(J[0-9]+) (r[0-9]+) result ")
NO_RESULT = re.compile(rb"(J[0-9]+) no result ")
REPORTED = re.compile(rb"(J[0-9]+) (r[0-9]+) reported ")
READ = re.compile(rb'(J[0-9]+) (r[0-9]+) read \xc2\xb7 ".+" \(the person, .+\)')
HANDOFF = re.compile(rb"(J[0-9]+) handoff ")
CLOSED = re.compile(rb"(J[0-9]+) closed ")
TELL = re.compile(rb"(J[0-9]+) (r[0-9]+) tell \xc2\xb7 ")
SUBJECT = re.compile(rb"(J[0-9]+) subject \xc2\xb7 ")
DECISION = re.compile(rb"(J[0-9]+)( r[0-9]+)? decision \xc2\xb7 (.*)")
# Not the command's: work that began, and what ends it without a result. One line may close several jobs.
BEGAN = re.compile(rb"(J[0-9]+) (dispatched|dispatch|queued|planned)\b")
ENDED = re.compile(rb"(J[0-9]+(?:(?:,| and|, and)? J[0-9]+)*) (?:closed|cancelled)\b")


class Refused(Exception):
    """Why nothing was listed or nothing was written, in words for the person."""


class NoLog(Refused):
    """There is no log here, which is not the same as an unclear one: another folder may be tried."""


def log_names(folder: Path) -> list[str]:
    try:
        names = os.listdir(folder)
    except (FileNotFoundError, NotADirectoryError):
        return []
    except OSError as error:
        raise Refused(f"{folder} could not be read: {error.strerror}.")
    return sorted((n for n in names if n.startswith("worker-log-") and n.endswith(".md")), key=os.fsencode)


def log_folder(root: Path) -> Path:
    """Where the project keeps its logs: in its own folder, or in docs/runs as the guide writes it. Never a guess."""
    if not root.is_dir():
        raise NoLog(f"{root} is not a folder.")
    places = [place for place in (root, root / "docs" / "runs") if log_names(place)]
    if not places:
        raise NoLog(f"No run log for {root.name}: there is no worker-log-….md in {root} or in its docs/runs folder.")
    if len(places) > 1:
        raise Refused(f"{root.name} has run logs in two places, {places[0]} and {places[1]}, so it is not certain which one is in use.")
    return places[0]


def main_checkout(folder: Path) -> Path:
    """The main checkout of the repository `folder` is in, because a worktree's own copy of a log goes out of date."""
    if not folder.is_dir():
        raise NoLog(f"{folder} is not a folder.")
    env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    try:
        done = subprocess.run(["git", "-C", str(folder), "worktree", "list", "--porcelain"], env={**env, "LC_ALL": "C"},
                              stdin=subprocess.DEVNULL, capture_output=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Refused(f"git could not say which project {folder} is in: {error}")
    if done.returncode:
        if b"not a git repository" in done.stderr:
            return folder
        raise Refused(f"git could not say which project {folder} is in: {done.stderr.decode(errors='replace').strip()}")
    first = done.stdout.split(b"\n\n")[0].split(b"\n")
    if b"bare" in first:
        raise Refused(f"The repository of {folder} has no main checkout. Choose the project's folder instead.")
    return Path(os.fsdecode(first[0][len(b"worktree "):]))


def project_of(folders: list[Path]) -> Path:
    """The project of the first folder that leads to a log. The panel gives a terminal's folder, then its starter's:
    a worker may be in another repository than the root that keeps the log."""
    nothing = []
    for folder in folders:
        try:
            root = main_checkout(folder)
            log_folder(root)
            return root
        except NoLog as why:
            nothing.append(why)
    raise nothing[0]


def dated(name: str) -> datetime.date | None:
    found = re.fullmatch(r"worker-log-([0-9]{4})-([0-9]{2})-([0-9]{2})\.md", name)
    try:
        return datetime.date(*map(int, found.groups())) if found else None
    except ValueError:
        return None


class Logs:
    """What the lines of a folder's logs add up to, read in the order the catch-up command reads them."""

    def __init__(self, folder: Path):
        self.folder, self.names, self.plain = folder, log_names(folder), True
        self.results: dict[str, tuple[str, bytes]] = {}  # "J15 r1": the log it is in, and the line
        self.wordings: dict[str, set[bytes]] = {}
        self.reported: dict[str, tuple[str, bytes]] = {}
        self.read: dict[str, bytes] = {}  # and the line that says so
        self.owed: dict[str, tuple[str, bytes]] = {}
        self.tell: dict[str, bytes] = {}  # by result: why the person is told, `history` if they are not, and what follows the word
        self.retold: dict[str, str] = {}  # by result, if it got a `tell` line of its own: the log with the last one
        self.again: set[str] = set()  # the results that were told as something other than history after they were read
        self.subject: dict[str, bytes] = {}  # by job: the card it is on
        self.settled: dict[str, bytes] = {}  # by result: the last answer written after it was posted
        self.answers: list[tuple[str, str | None, bytes, str, int]] = []  # each one: job, revision, words, log, place
        self.began: dict[str, tuple[str, str, bytes, int]] = {}  # by job, while nothing has come of it: how, log, line, place
        self.place: dict[str, int] = {}  # by result: how far down the logs it was written, or was last given to the person
        self.lines = 0  # how far down this is. It starts with the day of the log, so that it says what is newer in two projects too
        settled = set()
        for name in self.names:
            if not (folder / name).is_file():
                raise Refused(f"{name} is not a file.")
            try:
                data = (folder / name).read_bytes()
            except OSError as error:
                raise Refused(f"{name} could not be read: {error.strerror}.")
            self.plain = self.plain and b"\0" not in data
            self.lines = max(self.lines, dated(name).toordinal() * 10**6 if dated(name) else 0)
            for line in data.split(b"\n"):
                self.take(name, line, settled)

    def take(self, name: str, line: bytes, settled: set[str]) -> None:
        self.lines += 1
        if found := ENDED.match(line):  # no `elif` below: to the command it may be a line of its own kind too
            for job in re.findall(rb"J[0-9]+", found[1]):
                self.began.pop(job.decode(), None)
        elif found := BEGAN.match(line):
            self.began[found[1].decode()] = (found[2].decode(), name, line, self.lines)
            if on := part(line, b"subject"):
                self.put_on(found[1].decode(), on)
        if found := RESULT.match(line):
            job, key = found[1].decode(), key_of(found)
            self.results[key] = (name, line)
            self.wordings.setdefault(key, set()).add(line)
            self.place[key] = self.lines
            self.tell[key] = part(line, b"tell")
            if on := part(line, b"subject"):
                self.put_on(job, on)
            self.began.pop(job, None)
            settled.add(job)
            self.owed.pop(job, None)
        elif found := TELL.match(line):
            key = key_of(found)
            self.tell[key], self.retold[key] = line.split(DOT, 1)[1], name
            self.settled.pop(key, None)
            self.again.discard(key)
            if word_of(self.tell[key]) != b"history":
                self.place[key] = self.lines
                if key in self.read:
                    self.again.add(key)
        elif found := SUBJECT.match(line):
            self.put_on(found[1].decode(), line.split(DOT)[1])
        elif found := NO_RESULT.match(line):
            settled.add(found[1].decode())
            self.owed.pop(found[1].decode(), None)
            self.began.pop(found[1].decode(), None)
        elif found := REPORTED.match(line):
            self.reported[key_of(found)] = (name, line)
        elif found := READ.match(line):
            if key_of(found) in self.reported:
                self.read[key_of(found)] = line
                self.again.discard(key_of(found))
        elif found := DECISION.match(line):
            job, rev = found[1].decode(), found[2].decode().strip() if found[2] else None
            self.answers.append((job, rev, found[3], name, self.lines))
            for key in self.reported:  # what they had not been shown by then is not what they answered
                if key == f"{job} {rev}" or rev is None and key.startswith(f"{job} "):
                    self.settled[key] = found[3]
        elif found := HANDOFF.match(line):
            self.owed[found[1].decode()] = (name, line)
        elif found := CLOSED.match(line):
            job = found[1].decode()
            if job not in settled and job not in self.owed:
                self.owed[job] = (name, line)

    def put_on(self, job: str, subject: bytes) -> None:
        self.subject.pop(job, None)  # so that the one written last is also the last in here
        self.subject[job] = subject

    def told(self, key: str) -> bool:
        """Whether the guide's command lists this result: it is not history, not answered and not read to the end."""
        return word_of(self.tell.get(key, b"")) != b"history" and key not in self.settled and not self.seen(key)

    def seen(self, key: str) -> bool:
        """Whether the person read all there is about this result, also what was told about it later."""
        return key in self.read and key not in self.again

    def seal(self, key: str) -> str:
        """Stands for what the person was shown of this result: its line, and the last `tell` line about it."""
        return sealed(b"\n".join([self.results[key][1], *([self.tell[key]] if key in self.retold else [])]))

    def hold(self) -> str | None:
        """Why no line can be added with certainty, whichever result it is for."""
        if not self.names:
            return "The run log is gone."
        for name in self.names:
            if not dated(name):
                return f"{name} has no date in its name, so it is not certain which log comes last."
        newest = self.names[-1]
        if dated(newest) > datetime.date.today():
            return f"{newest} is dated after today, so it is not certain which log comes last."
        if (self.folder / newest).is_symlink():
            return f"{newest} is a link to another file, and this panel only writes to the log itself."
        if not self.plain:
            return "A run log is not plain text, so it is not certain how its lines are read."
        if not os.access(self.folder / newest, os.W_OK):
            return f"{newest} could not be written: you have no permission to change it."
        return None

    def hold_on(self, key: str) -> str | None:
        """Why this one result cannot be marked, though it is unread."""
        if len(self.wordings[key]) > 1:
            return f"The log has a result line for {key} more than once, with different words. Ask the root which one is right."
        return None

    def refuse_unless_unread(self, key: str, seal: str) -> None:
        if why := self.hold():
            raise Refused(why)
        if key not in self.results:  # nor is there one for anything that is no job and revision
            raise Refused(f"There is no result line for {key} in the log.")
        if key not in self.reported:
            raise Refused(f"{key} has not been posted to you yet, so there is nothing to mark.")
        if self.seen(key):
            raise Refused(f"{key} is already marked read.")
        if why := self.hold_on(key):
            raise Refused(why)
        if self.seal(key) != seal:
            raise Refused(f"What the log says about {key} changed after you were shown it. Read it again first.")


def key_of(found: re.Match) -> str:
    return f"{found[1].decode()} {found[2].decode()}"


def part(line: bytes, name: bytes) -> bytes:
    """What a line says under `name: `, up to the next dot. The last one counts, as in the guide's command."""
    said = [text[len(name) + 2:] for text in line.split(DOT)[1:] if text.startswith(name + b": ")]
    return said[-1] if said else b""


def word_of(told: bytes) -> bytes:
    return told.split(DOT)[0]


def sealed(line: bytes) -> str:
    return hashlib.sha256(line).hexdigest()


def fields(line: str) -> dict:
    """The named parts of a result line. A part without a known name belongs to the one before it."""
    said, name = dict.fromkeys(FIELDS.values()), None
    for part in line.split(" · ")[1:]:
        label, colon, text = part.partition(": ")
        if colon and label in FIELDS and said[FIELDS[label]] is None:
            name = FIELDS[label]
            said[name] = text.strip()
        elif name:
            said[name] += f" · {part}"
    return said


def whole(given: str) -> Path:
    return Path(os.path.abspath(os.path.expanduser(given)))


def project_said(root: Path, folder: Path) -> dict:
    named = root.parent.parent if root.parts[-2:] == ("docs", "runs") else root
    return {"name": named.name, "root": str(root), "logs": str(folder)}


def described(logs: Logs, key: str) -> dict:
    """One result, as the log has it."""
    (job, rev), (name, raw) = key.split(" "), logs.results[key]
    line, news = raw.decode(errors="replace"), logs.tell[key].split(DOT, 1)[-1].decode(errors="replace") if key in logs.again else None
    return {"job": job, "rev": rev, "log": name, "posted": logs.reported[key][0] if key in logs.reported else None,
            "line": line, **fields(line), "news": news, "seal": logs.seal(key), "hold": logs.hold_on(key)}


def listing(root: Path, most: int | None = None) -> dict:
    """What is unread, pending and missing: the first `most` of each, and how many there are."""
    folder = log_folder(root)
    logs = Logs(folder)
    unread, pending, missing = [], [], []
    for key in logs.results:
        if logs.told(key):
            (unread if key in logs.reported else pending).append(described(logs, key))
    for key, (name, raw) in [*((k, v) for k, v in logs.reported.items() if k not in logs.results), *logs.owed.items()]:
        job, _, rev = key.partition(" ")
        missing.append({"job": job, "rev": rev or None, "log": name, "line": raw.decode(errors="replace")})
    lists = {"unread": unread, "pending": pending, "missing": missing}
    return {"ok": True, "project": project_said(root, folder), "hold": logs.hold(),
            "counts": {name: len(items) for name, items in lists.items()}, **{name: items[:most] for name, items in lists.items()},
            "read": [k for k in logs.read if k in logs.results]}


def read_line(job: str, rev: str, now: time.struct_time) -> str:
    return f'{job} {rev} read · "I read it" (the person, {now.tm_mday} {MONTHS[now.tm_mon - 1]} {now.tm_hour:02}:{now.tm_min:02} via Herdr panel)'


def lock(log, until: float) -> None:
    while True:
        try:
            return fcntl.flock(log, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if time.monotonic() > until:
                raise Refused("The log is busy: another program has it locked. Nothing was written, so try again.")
            time.sleep(0.02)


def mark(root: Path, job: str, rev: str, seal: str, *more: tuple[str, str, str]) -> dict:
    """Adds the person's `read` line for one result, or for it and `more` of them, or refuses them all. A seal is the one it was
    shown with. Only ever adds to the end of a log that exists."""
    seals = {f"{job} {rev}": seal for job, rev, seal in ((job, rev, seal), *more)}
    folder, until = log_folder(root), time.monotonic() + WAIT

    def look() -> Logs:
        logs = Logs(folder)
        for key, seal in seals.items():
            logs.refuse_unless_unread(key, seal)
        return logs

    while True:
        logs = look()
        path = folder / logs.names[-1]
        try:
            with open(os.open(path, os.O_RDWR | os.O_APPEND | os.O_NOFOLLOW), "r+b", buffering=0) as log:
                lock(log, until)
                logs = look()  # again, now that no other panel can write
                here = os.fstat(log.fileno())
                if logs.names[-1] != path.name or not os.path.samestat(here, os.lstat(path)):
                    continue  # replaced, or a newer log was started, while this waited
                now = time.localtime()
                line = "\n".join(read_line(*key.split(" "), now) for key in seals)
                ended = not here.st_size or os.pread(log.fileno(), 1, here.st_size - 1) == b"\n"
                log.write(f"{'' if ended else chr(10)}{line}\n".encode())
                os.fsync(log.fileno())
        except OSError as error:
            raise Refused(f"{path.name} could not be written: {error.strerror}.")
        logs = Logs(folder)
        if lost := [key for key in seals if not logs.seen(key)]:
            raise Refused(f"The line for {lost[0]} is not in the log: another program saved over it. Nothing is marked, so try again.")
        return {"ok": True, "log": path.name, "line": line}


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="The Catch Up panel's hand on a project's run log.", allow_abbrev=False)
    verbs = parser.add_subparsers(dest="verb", required=True)
    show = verbs.add_parser("list", allow_abbrev=False)
    which = show.add_mutually_exclusive_group(required=True)
    which.add_argument("--project", metavar="DIR")
    which.add_argument("--from", metavar="DIR", dest="starts", action="append")
    show.add_argument("--most", metavar="N", type=int)
    add = verbs.add_parser("mark", allow_abbrev=False)
    add.add_argument("--project", required=True)
    for name in ("job", "rev", "seal"):
        add.add_argument(f"--{name}", required=True, action="append")
    args = parser.parse_args(argv)
    if args.verb == "mark" and not len(args.job) == len(args.rev) == len(args.seal):
        parser.error("every --job needs its own --rev and --seal")
    try:
        if args.verb == "mark":
            first, *more = zip(args.job, args.rev, args.seal)
            said = mark(whole(args.project), *first, *more)
        else:
            said = listing(whole(args.project) if args.project else project_of([whole(start) for start in args.starts]), args.most)
    except Refused as why:
        said = {"ok": False, "why": str(why)}
    print(json.dumps(said))
    return 0 if said["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
