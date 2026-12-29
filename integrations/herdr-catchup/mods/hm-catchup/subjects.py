#!/usr/bin/env python3
"""Puts what is in a project's run log on cards, one for each subject, for the Catch Up panel's dashboard.

    subjects.py show  --file FILE --project DIR    the cards, the work in progress and what can be opened, as JSON
    subjects.py words --file FILE --project DIR    the same in short, for the root to read before the person does

`--from DIR …` can stand for `--project DIR`, as in catchup.py. SUBJECTS.md says which line of the log and which part of FILE
puts a result where. The log has the last word, and FILE sorts single revisions only, so a result that nobody sorted is always
shown. Nothing is written or opened here. Stdlib only, Python 3.9 or newer.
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
        self.views, self.subjects, self.names, self.on, self.tell = [root.name], {}, {}, {}, {}

    def entry(self, job: str, rev: str) -> dict:
        return {}


class Board:
    def __init__(self, root: Path, file: Path):
        self.root, self.folder = root, catchup.log_folder(root)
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
        self.cards: dict[str, dict] = {}

    # --- where things belong

    def name(self, job: str) -> str:
        """The subject a job is on, or the job itself."""
        said = same(text(self.logs.subject.get(job, b"")))
        return self.file.names.get(said) or self.spelled.get(said) or self.file.on.get(job) or job if said else self.file.on.get(job, job)

    def view(self, name: str) -> str:
        return self.file.subjects[name]["view"] if name in self.file.subjects else self.file.views[0]

    def card(self, job: str) -> dict:
        name = self.name(job)
        if same(name) not in self.cards:
            about = self.file.subjects.get(name, {}).get("about") or (self.file.entry(job, "").get("kind") if name == job else None)
            self.cards[same(name)] = {"id": hashlib.sha256(same(name).encode()).hexdigest()[:8], "name": name, "about": about, "view": self.view(name),
                                      "alone": name == job, "items": [], "past": []}
        return self.cards[same(name)]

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
        said.update(kind="result", word=word, state=state, asks=asks, at=logs.place[key], answer=answer, read=receipt[1] if receipt else None,
                    title=(words if there else None) or said["what"] or bare, why=words or None if word == "history" else None,
                    told=words or None if not there and word != "history" else None,
                    ask=said["needs"] if there and not words and wants(said["needs"]) else None)
        return there, said

    def work(self) -> list[dict]:
        """What began and has come to nothing yet, the newest first."""
        rows = []
        for job, (how, log, raw, at) in self.logs.began.items():
            line = text(raw)
            bare = re.split(r" · (?:subject|tell): ", line)[0].partition(DOT)[2]
            slug = re.search(rf"\b{job.lower()}-([a-z0-9][a-z0-9-]*)", line)
            rows.append({"job": job, "name": self.name(job), "view": self.view(self.name(job)), "log": log, "line": line, "at": at,
                         "how": "handed in" if job in self.logs.owed else BEGAN.get(how, "started"),
                         "title": self.file.entry(job, "").get("kind") or (slug[1].replace("-", " ") if slug else bare)})
        return sorted(rows, key=lambda row: -row["at"])

    def missing(self) -> list[dict]:
        """What ended and nobody wrote down, except what is only waiting to be looked at."""
        logs, rows = self.logs, []
        for key, (log, raw) in [*((k, v) for k, v in logs.reported.items() if k not in logs.results), *((k, v) for k, v in logs.owed.items() if k not in logs.began)]:
            job, _, rev = key.partition(" ")
            rows.append({"job": job, "rev": rev or None, "log": log, "line": text(raw), "view": self.view(self.name(job))})
        return rows

    def said(self) -> dict:
        for key in self.logs.results:
            there, item = self.result(key)
            if not there:  # what is only looked up needs no more than its words
                item = {name: said for name, said in item.items() if name not in ("line", "seal", "hold", "ask", "asks")}
            self.card(item["job"])["items" if there else "past"].append(item)
        for job, rev, words, log, at in self.logs.answers:
            self.card(job)["past"].append({"kind": "answer", "job": job, "rev": rev, "title": text(words), "log": log, "at": at})
        for card in self.cards.values():
            for part in ("items", "past"):
                card[part].sort(key=lambda item: -item["at"])
            card["place"] = min((self.place(item) for item in card["items"]), key=list(PLACES).index, default="past")
            card["at"] = (card["items"] or card["past"])[0]["at"]
        cards = sorted(self.cards.values(), key=lambda card: (list(PLACES).index(card["place"]), -card["at"]))
        return {"ok": True, "project": catchup.project_said(self.root, self.folder), "hold": self.logs.hold(), "views": self.file.views,
                "cards": cards, "work": self.work(), "missing": self.missing(), "declared": self.declared}

    @staticmethod
    def place(item: dict) -> str:
        if item["word"] in ("decide", "blocked", "issue") or item["word"] is None and item["asks"]:
            return "needs"
        return "ready" if item["word"] == "ready" else "unsorted"


def board(root: Path, file: Path) -> dict:
    return Board(root, file).said()


def words(said: dict, file: Path) -> str:
    """The board as the person sees it, and under it what nobody has sorted."""
    lines, count = [], lambda card: f" · {len(card['past'])} in its history" if card["past"] else ""
    for view in said["views"]:
        lines += [""] * bool(lines) + [f"# {view}"]
        for place, heading in PLACES.items():
            cards = [card for card in said["cards"] if card["view"] == view and card["place"] == place]
            lines += [heading] * bool(cards)
            for card in cards:
                lines.append(f"  {card['name']}{count(card)}")
                lines += [DOT.join(["    " + (item["word"] or "?"), f"{item['job']} {item['rev']}", STATES[item["state"]], item["title"],
                                    *([f"needs you: {item['ask']}"] if item["ask"] else [])]) for item in card["items"]]
            if place == "unsorted":
                work = [row for row in said["work"] if row["view"] == view]
                gone = [row for row in said["missing"] if row["view"] == view]
                lines += ["In progress"] * bool(work or gone)
                lines += [f"  {row['name'] + DOT if row['name'] != row['job'] else ''}{row['job']} · {row['how']} · {row['title']}" for row in work]
                lines += [f"  no result written · {row['line']}" for row in gone]
    unsorted = [f"{item['job']} {item['rev']}" for card in said["cards"] for item in card["items"] if item["word"] is None]
    alone = [*dict.fromkeys([card["name"] for card in said["cards"] if card["alone"]] + [row["job"] for row in said["work"] if row["name"] == row["job"]])]
    declared = said["declared"]
    faults = [f"{file.name}: {fault}" for fault in declared["problems"]] if declared["ok"] else [declared["why"]]
    if declared["ok"] and declared["project"] != said["project"]["root"]:
        faults.append(f"{file.name} is for {declared['project']}, so it is not used.")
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
