#!/usr/bin/env python3
"""Puts what is in a project's run log on cards, one for each subject, for the Catch Up panel's dashboard.

    subjects.py show  --file FILE --project DIR    the cards, the work in progress and what can be opened, as JSON
    subjects.py words --file FILE --project DIR    the same in short, for the root to read before the person does

`--from DIR …` can stand for `--project DIR`, as in catchup.py. SUBJECTS.md says which line of the log and which part of FILE
puts a result where. The log has the last word, and FILE sorts single revisions only, so a result that nobody sorted is always
shown. A view of FILE may have a file of its own, for a project with a log of its own: its cards are put in that view, beside
those this log has there. Nothing is written or opened here. Stdlib only, Python 3.9 or newer.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # Herdr loads a mod again when a file appears beside it
sys.path.insert(0, str(Path(__file__).resolve().parent))  # which `python3 -I` leaves out

import catchup
import dashboard
from dashboard import DOT, TELL, same

PLACES = {"needs": "Needs you", "ready": "Ready to try", "unsorted": "Not sorted yet", "past": "History"}
STATES = {"unread": "unread", "pending": "not posted yet", "read": "read, still open"}
BEGAN = {"queued": "queued", "planned": "planned"}


def text(raw: bytes) -> str:
    return raw.decode(errors="replace")


def wants(needs: str | None) -> bool:
    """Whether `needs you` asks for something. “Nothing”, “none yet” and an empty one do not."""
    return bool(needs) and not re.fullmatch(r"\s*(nothing|none|no)( yet)?\.?\s*", needs, re.I)


class Nobody:
    """Stands for a dashboard file that cannot be used: nothing is sorted by it."""

    def __init__(self, root: Path):
        self.views, self.subjects, self.names, self.on, self.tell, self.others = [root.name], {}, {}, {}, {}, {}

    def entry(self, job: str, rev: str) -> dict:
        return {}


class Board:
    """What one log has for the cards. With `first` it puts that on the cards of that board, in its view `there`, and `number`
    says in every row that it is from this log and not from that one: the same job number may be in both."""

    def __init__(self, root: Path, file: Path, first: Board | None = None, there: str = "", number: int = 0):
        self.root, self.folder, self.path = root, catchup.log_folder(root), str(file)
        self.logs, self.file = catchup.Logs(self.folder), Nobody(root)
        try:
            declared = dashboard.Dashboard(file)
            self.declared = declared.show()
            if declared.project == str(root):
                self.file = declared
        except dashboard.Refused as why:
            self.declared = {"ok": False, "why": str(why)}
        # A subject is written the way the file has it, or else the way the log had it last.
        self.spelled = {same(text(name)): text(name).strip() for name in self.logs.subject.values()}
        self.first, self.there, self.number = first, there, number
        # The subjects both can have a job of: those the first file puts in this view, by every name it knows for them.
        self.shared = {said: name for said, name in first.file.names.items() if first.file.subjects[name]["view"] == there} if first else {}
        self.names = {**self.file.names, **self.shared}
        self.cards: dict[str, dict] = first.cards if first else {}
        if self.declared["ok"]:  # by the names the cards have
            self.declared["subjects"] = {self.names.get(same(name), name): said for name, said in self.declared["subjects"].items()}

    # --- where things belong

    def name(self, job: str) -> str:
        """The subject a job is on, or the job itself."""
        said, sorted_on = same(text(self.logs.subject.get(job, b""))), self.file.on.get(job)
        return self.names.get(said) or self.spelled.get(said) or self.names.get(same(sorted_on or "")) or job

    def view(self, name: str) -> str:
        return self.there if self.first else self.file.subjects[name]["view"] if name in self.file.subjects else self.file.views[0]

    def card(self, job: str) -> dict:
        name = self.name(job)
        shared = same(name) in self.shared
        key = same(name) if shared or not self.first else f"{self.number} {same(name)}"
        card = self.cards.setdefault(key, {"id": hashlib.sha256(key.encode()).hexdigest()[:8], "name": name, "about": None, "view": self.view(name),
                                           "alone": name == job, "items": [], "past": []})
        for file in (self.file, *([self.first.file] if shared else [])):
            card["about"] = card["about"] or file.subjects.get(file.names.get(same(name)), {}).get("about")
        card["about"] = card["about"] or (self.file.entry(job, "").get("kind") if name == job else None)
        return card

    # --- what there is

    def result(self, key: str) -> tuple[bool, dict]:
        """One result, and whether it is still something for the person."""
        logs, said = self.logs, catchup.described(self.logs, key)
        word, _, words = (text(logs.tell.get(key, b"")) or self.file.tell.get(key, "")).partition(DOT)
        word = word if word in TELL else None
        answer = text(logs.settled[key]) if key in logs.settled else None
        if answer is None and key not in logs.retold:
            answer = self.file.entry(said["job"], said["rev"]).get("decided", {}).get(said["rev"])
        state = "read" if logs.seen(key) else "unread" if key in logs.reported else "pending"
        asks = word in ("decide", "blocked") or wants(said["needs"])
        there = word != "history" and answer is None and (state != "read" or asks)
        bare = re.sub(r"^J\d+ r\d+ result\s*(· )?", "", said["line"])
        receipt = re.search(r"\(the person, (.+)\)", text(logs.read[key])) if key in logs.read else None
        if there and said["posted"]:  # what was told about it later has the later date
            said["posted"] = max(said["posted"], logs.retold.get(key, ""))
        said.update(kind="result", word=word, state=state, asks=asks, at=logs.place[key], answer=answer, read=receipt[1] if receipt else None, **{"from": self.number},
                    title=(words if there else None) or said["what"] or bare, why=words or None if word == "history" else None,
                    told=words or None if not there and word != "history" else None,
                    ask=said["needs"] if there and not words and wants(said["needs"]) else None)
        return there, said

    def work(self) -> list[dict]:
        """What began and has come to nothing yet."""
        rows = []
        for job, (how, log, raw, at) in self.logs.began.items():
            line = text(raw)
            bare = re.split(r" · (?:subject|tell): ", line)[0].partition(DOT)[2]
            slug = re.search(rf"\b{job.lower()}-([a-z0-9][a-z0-9-]*)", line)
            rows.append({"job": job, "from": self.number, "name": self.name(job), "view": self.view(self.name(job)), "log": log, "line": line, "at": at,
                         "how": "handed in" if job in self.logs.owed else BEGAN.get(how, "started"),
                         "title": self.file.entry(job, "").get("kind") or (slug[1].replace("-", " ") if slug else bare)})
        return rows

    def missing(self) -> list[dict]:
        """What ended and nobody wrote down, except what is only waiting to be looked at."""
        logs, rows = self.logs, []
        for key, (log, raw) in [*((k, v) for k, v in logs.reported.items() if k not in logs.results), *((k, v) for k, v in logs.owed.items() if k not in logs.began)]:
            job, _, rev = key.partition(" ")
            rows.append({"job": job, "rev": rev or None, "from": self.number, "log": log, "line": text(raw), "view": self.view(self.name(job))})
        return rows

    def fill(self) -> dict:
        """Puts every result and every answer on its card, and says which log that was."""
        for key in self.logs.results:
            there, item = self.result(key)
            if not there:  # what is only looked up needs no more than its words
                item = {name: said for name, said in item.items() if name not in ("line", "seal", "hold", "ask", "asks")}
            self.card(item["job"])["items" if there else "past"].append(item)
        for job, rev, words, log, at in self.logs.answers:
            self.card(job)["past"].append({"kind": "answer", "job": job, "rev": rev, "from": self.number, "title": text(words), "log": log, "at": at})
        return {"file": self.path, "project": catchup.project_said(self.root, self.folder), "hold": self.logs.hold(), "declared": self.declared}


def place(item: dict) -> str:
    if item["word"] in ("decide", "blocked", "issue") or item["word"] is None and item["asks"]:
        return "needs"
    return "ready" if item["word"] == "ready" else "unsorted"


def beside(first: Board, view: str, file: Path, number: int) -> tuple[Board | None, dict]:
    """The log of a view that has a file of its own, and what is to be said about it. Whatever is the matter with either, what
    the first log has in that view stays. One that is only not there yet is no trouble."""
    said = {"view": view, "file": str(file), "why": None, "project": None, "hold": None, "declared": None}
    try:
        root = Path(dashboard.Dashboard(file).project)
        if not root.is_dir():
            raise catchup.Refused(f"{root} is not a folder.")
        if root.samefile(first.root):
            raise catchup.Refused(f"{file.name} is for {root}, and the log of that is shown already.")
        said["project"] = {"name": root.name, "root": str(root), "logs": None}
        other = Board(root, file, first, view, number)
    except catchup.NoLog:
        return None, said
    except (catchup.Refused, dashboard.Refused) as why:
        return None, {**said, "why": str(why)}
    return other, {**said, **other.fill()}


def board(root: Path, file: Path) -> dict:
    first = Board(root, file)
    said, boards, others = first.fill(), [first], []
    for number, (view, own) in enumerate(first.file.others.items(), 1):
        other, about = beside(first, view, own, number)
        boards += [other] if other else []
        others.append(about)
    for card in first.cards.values():
        for part in ("items", "past"):
            card[part].sort(key=lambda item: -item["at"])
        card["place"] = min(map(place, card["items"]), key=list(PLACES).index, default="past")
        card["at"] = (card["items"] or card["past"])[0]["at"]
    return {"ok": True, **said, "views": first.file.views, "cards": sorted(first.cards.values(), key=lambda card: (list(PLACES).index(card["place"]), -card["at"])),
            "work": sorted((row for one in boards for row in one.work()), key=lambda row: -row["at"]), "missing": [row for one in boards for row in one.missing()], "others": others}


def words(said: dict, file: Path) -> str:
    """The board as the person sees it, and under it what nobody has sorted. What is from another log says from which."""
    lines, count = [], lambda card: f" · {len(card['past'])} in its history" if card["past"] else ""
    log = lambda row: f"in {said['others'][row['from'] - 1]['project']['name']}" if row["from"] else ""
    job = lambda row: " ".join(filter(None, (row["job"], row.get("rev"), log(row))))
    for view in said["views"]:
        lines += [""] * bool(lines) + [f"# {view}"]
        for place, heading in PLACES.items():
            cards = [card for card in said["cards"] if card["view"] == view and card["place"] == place]
            lines += [heading] * bool(cards)
            for card in cards:
                lines.append(f"  {card['name']}{count(card)}")
                lines += [DOT.join(["    " + (item["word"] or "?"), job(item), STATES[item["state"]], item["title"],
                                    *([f"needs you: {item['ask']}"] if item["ask"] else [])]) for item in card["items"]]
            if place == "unsorted":
                work = [row for row in said["work"] if row["view"] == view]
                gone = [row for row in said["missing"] if row["view"] == view]
                lines += ["In progress"] * bool(work or gone)
                lines += [f"  {row['name'] + DOT if row['name'] != row['job'] else ''}{job(row)} · {row['how']} · {row['title']}" for row in work]
                lines += [f"  no result written · {log(row) + ': ' if row['from'] else ''}{row['line']}" for row in gone]
    unsorted = [job(item) for card in said["cards"] for item in card["items"] if item["word"] is None]
    alone = [*dict.fromkeys([" ".join(filter(None, (card["name"], log((card["items"] or card["past"])[0])))) for card in said["cards"] if card["alone"]]
                            + [job(row) for row in said["work"] if row["name"] == row["job"]])]
    faults = []
    for name, one in ((file.name, said), *((Path(other["file"]).name, other) for other in said["others"])):
        declared = one["declared"]
        if not declared:
            faults.append(f"{one['view']}: " + (one["why"] or f"no run log yet in {one['project']['root']}."))
            continue
        faults += [f"{name}: {fault}" for fault in declared["problems"]] if declared["ok"] else [declared["why"]]
        if declared["ok"] and declared["project"] != one["project"]["root"]:
            faults.append(f"{name} is for {declared['project']}, so it is not used.")
    below = ([f"Not sorted, so shown until read: {', '.join(unsorted)}"] if unsorted else []) + ([f"Without a subject: {', '.join(alone)}"] if alone else []) + faults
    return "\n".join([*lines, *([""] if below else []), *below]) + "\n"


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="One card for each subject of a project.", allow_abbrev=False)
    parser.add_argument("verb", choices=("show", "words"))
    parser.add_argument("--file", required=True)
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--project", metavar="DIR")
    which.add_argument("--from", metavar="DIR", dest="starts", action="append")
    args = parser.parse_args(argv)
    try:
        root = catchup.whole(args.project) if args.project else catchup.project_of([catchup.whole(start) for start in args.starts])
        file = catchup.whole(args.file)
        said = board(root, file)
    except catchup.Refused as why:
        said = {"ok": False, "why": str(why)}
    print(words(said, file).rstrip("\n") if said["ok"] and args.verb == "words" else json.dumps(said) if args.verb == "show" else said["why"])
    return 0 if said["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
