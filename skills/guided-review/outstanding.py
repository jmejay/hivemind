#!/usr/bin/env python3
"""List every question that still waits for the person, from a project's own records. It writes nothing.

    outstanding.py --logs docs/runs [--list docs/decisions.md] [--handoffs docs/handoffs]

It prints OPEN and LATER for the questions with a number, NOT LISTED for what a job asked and nobody numbered, and CHECK
where the records do not agree. SKILL.md beside this file says what to do with each. What posted, read and answered mean
is the guide's to say (agent.md, 7.8 and 7.9). A question leaves the list only by the person's own words, or by a line
that says where it went: nothing is dropped in silence. Stdlib only, Python 3.9 or newer.
"""
from __future__ import annotations

import argparse
import datetime
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

# The run log (agent.md, 7.9)
LINE = re.compile(r"(J\d+)( r\d+)? (?:(result|reported|no result|handoff|closed|blocked|resumed) |"
                  r"(read|tell|decision|subject) · )(.*)")
OF_A_RESULT = ("result", "reported", "read", "tell")  # the others are about its job, and `decision` is about either
READ = re.compile(r'".+" \(the person, .+\)')
FIELDS = ("stage", "what", "see", "needs you", "next", "subject", "tell")
NOTHING = re.compile(r"(?:none|nothing|n/a)\b|-*$", re.I)

# A question with a number, in the log (`D6 asked · Music · which track · from: J5 r1`) or on the list's own page
NUMBER = re.compile(r"\b[DP]\d+\b")
IN_LOG = re.compile(r"([DP]\d+) (.*)")
ON_PAGE = re.compile(r"(?:[-*+] +|\d+[.)] +|#+ +|\| *)?\**([DP]\d+)\b[\s.:)*|·–-]*(.*)")
WORD = re.compile(r"(?:asked|decided|tried|deferred|skipped|waits|reopened|(?:still )?open|same as)\b")
THEIRS = re.compile(r"(?:^|· *)(?:\w+: )?[*_]*[\"“].+?[\"”][*_]* \(the person, [^)]+\)")
LABELS = ("from", "see", "recommend", "recommended", "covers", "not", "back")

# Where a question came from: `J5 r1`, `J13 handoff 3, 4`, `J13 handoff` for all of it, or a job alone
ENTRY = r"(?:(?!J\d)[A-Z]{0,3}\d+|Decide|Play/test)"
SOURCE = re.compile(rf"(J\d+)(?: (r\d+)| (handoff)(?: ({ENTRY}(?:(?:, and |, | and ){ENTRY})*))?)?")

# A handoff: whose it is, its four sections with the part that follows them, and an entry of a list, numbered or not
FIRST_LINE = re.compile(r"[#*\s]*(?:handoff\W+)?(J\d+)\b", re.I)
IN_A_NAME = re.compile(r"(?<![a-z0-9])(J\d+)(?![a-z0-9])", re.I)
QUESTIONS = ("Play/test", "Decide")
SECTION = re.compile(r"\s*(?:(#+) +|(?:(?:[-*]|\d+\.) +)?\*\*)"
                     r"(Know|Play/test|Decide|Pending(?:[/-]excluded)?|Built on)(?=[.:*]|\s*$)[.:*]*\s*(.*)")
ITEM = re.compile(r"(\s*)([-*+] +|\| *)?"
                  r"(?:(?:\*\*)?((?!J\d)[A-Z]{0,3}\d+)(?:[.):](?:\*\*)? +|\*\*[.):]? +| +[·|] +))?(.*)")


class Refused(Exception):
    """Why nothing was listed, in words for the reader."""


@dataclass
class Result:
    """One result of a job, and what became of it."""
    where: str
    written: int = 0  # when its line came, as the number of lines read by then
    ask: str = ""  # empty if it asks nothing
    wants: bool = False  # it waits for an answer: `ask` is not only news of something to try
    see: str = ""
    quiet: bool = False  # its own line says `tell: history`
    posted: bool = False
    read: bool = False
    answer: str = ""  # its decision line, and when that came
    answered: int = 0
    gone: str = ""  # why a later `tell · history` line took it off the list

    def state(self) -> str:
        if self.answer:
            return "answered"
        if self.posted:
            return "read, not answered" if self.read else "posted, not read"
        return "logged as history" if self.quiet else "not posted yet"

    def listed(self) -> bool:
        """Whether the catch-up command of the guide lists it (7.9), as pending or as unread."""
        return bool(self.written and not (self.read or self.answer or self.gone or self.quiet))

    def asks(self) -> bool:
        return bool(self.ask and not self.answer and not self.gone)


@dataclass
class Question:
    """One number, and the last thing that was said about it."""
    subject: str = ""
    text: str = ""
    before: str = ""  # what it asked first, if that was something else
    see: str = ""
    sources: list[str] = field(default_factory=list)
    state: str = "open"  # or later, or closed
    words: str = ""
    when: int = 0
    tried: bool = False
    same: str = ""  # the number that it goes by


def parts(line: str) -> list[str]:
    return [part.strip() for part in line.split(" · ")]


def named(text: str, name: str) -> str:
    return next((part[len(name) + 2:] for part in parts(text) if part.startswith(f"{name}: ")), "")


def short(text: str, limit: int = 160) -> str:
    text = " ".join(text.replace("**", "").split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " …"


def fields(line: str) -> dict[str, str]:
    """The named parts of a result line. A part without a known name belongs to the one before it."""
    said, name = dict.fromkeys(FIELDS, ""), ""
    for part in parts(line)[1:]:
        label, colon, text = part.partition(": ")
        if colon and label in FIELDS:
            name, said[label] = label, text
        elif name:
            said[name] += f" · {part}"
    return said


def sections(text: str):
    """Each line of a page: its number, the section it stands in, its text, and whether it is that section's heading."""
    section, level = "", 0
    for number, line in enumerate(text.splitlines(), 1):
        heading = SECTION.match(line)
        if heading:
            section, level = heading[2], len(heading[1] or "") or 7
        elif line.startswith("#") and len(line) - len(line.lstrip("#")) <= level:
            section = ""
        yield number, section, heading[3] if heading else line, bool(heading)


class Records:
    """What the logs, the list and the handoffs say, read in that order. Then `outstanding` says what is still open."""

    def __init__(self, today: datetime.date):
        self.today = today
        self.now = 0  # how many lines were read, to tell what came after what
        self.results: dict[str, Result] = {}
        self.questions: dict[str, Question] = {}
        self.subject: dict[str, str] = {}  # by job: its card
        self.blocked: dict[str, tuple[str, str]] = {}  # by job: what its worker asks before it can go on (7.10)
        self.needed: dict[str, tuple[str, str, str]] = {}  # by number: the job that waits for it (routing.md, 6)
        self.ahead: dict[str, tuple[str, str]] = {}  # by job: the decision whose answer it went ahead of, and with what
        self.ended: dict[str, str] = {}  # by job: the line that ended it, until something says what came of it
        self.listed: set[str] = set()  # every source that a question, or a `Not asked` line, names after `from:`
        self.known: set[str] = set()  # numbers that need no question: they are in the list's Know section, or not asked
        self.asked: list[tuple[str, str, str, str]] = []  # each question of a handoff: name, words, section, place
        self.handoffs: set[str] = set()  # the text of each handoff read: every worktree has a copy of a committed one
        self.handed: dict[str, bool] = {}  # the jobs with a handoff in the logs or among the files, and if it was read
        self.loose: dict[str, None] = {}  # answers in the log without the person's words
        self.unsorted: list[str] = []  # what could not be read as questions, and why
        self.last_review = ""
        self.rows: list[tuple[tuple, str]] = []
        self.checks: list[tuple[str, str]] = []  # what a fault is about, and what it is

    # The logs

    def log(self, path: Path, text: str) -> None:
        for number, line in enumerate(text.splitlines(), 1):
            self.now += 1
            self.log_line(line, f"{path}:{number}")
        if text.strip() and not re.search(r"^(?:[JDP]\d+|Guided review) ", text, re.M):
            self.unsorted.append(f"{path} (no line it knows)")

    def log_line(self, line: str, where: str) -> None:
        if m := re.match(r"(J\d+) (?:provisional · (D\d+) · (.*)|kept\b|closed · dropped\b)", line):
            self.ahead.pop(m[1], None)
            if m[2]:
                self.ahead[m[1]] = m[2], m[3]
        m = LINE.match(line)
        word, key = (m[3] or m[4], m[1] + (m[2] or "")) if m else ("", "")
        if word in ("resumed", "handoff", "result", "no result", "closed"):
            self.blocked.pop(m[1], None)
        if word in OF_A_RESULT and m[2]:
            self.result_line(key, word, m[5], line, where)
        elif word == "decision":
            for name, result in self.results.items():  # what had not been posted by then is not what they answered
                if result.posted and (name == key or name.startswith(f"{key} ")):
                    result.answer, result.answered = line, self.now
            self.loose.pop(key, None)
            if not THEIRS.search(m[5]):
                self.loose[key] = None
        elif word and not m[2]:
            if word == "subject":
                self.subject[key] = parts(m[5])[0]
            elif word == "blocked":
                self.blocked[key] = (f"blocked {m[5]}", where)
            elif word == "handoff":
                self.ended[key] = f"{where}: {line}"
                self.handed.setdefault(key, False)
            elif word == "closed":
                self.ended.setdefault(key, f"{where}: {line}")
            elif word == "no result":
                self.ended[key] = ""
        elif m := IN_LOG.match(line):
            self.about(m[1], m[2], in_log=True)
            if m[2].startswith("asked"):
                self.describe(m[1], m[2].partition(" · ")[2])
        elif m := re.match(r"(J\d+) waits for ", line):
            for number in NUMBER.findall(line):
                self.needed.setdefault(number, (m[1], short(line), where))
        elif line.startswith("Guided review · "):
            self.last_review = f"{where.rpartition(':')[0]}: {line}"
        elif line.startswith("Not asked · "):
            self.sources(line, in_log=True)
            self.known.update(NUMBER.findall(line))

    def result_line(self, key: str, word: str, rest: str, line: str, where: str) -> None:
        result, job = self.results.setdefault(key, Result(where)), key.split()[0]
        if word == "result":
            said = fields(line)
            needs = said["needs you"]
            if NOTHING.match(needs) and not NUMBER.search(needs):
                needs = said["what"] if said["tell"] in ("decide", "blocked") else ""
            result.written, result.where, result.gone, result.ask = self.now, where, "", needs
            result.see, result.quiet, result.wants = said["see"], parts(said["tell"])[0] == "history", bool(needs)
            self.subject[job] = said["subject"] or self.subject.get(job, "")
            self.ended[job] = ""
        elif word == "reported":
            result.posted = True
        elif word == "read":
            result.read = result.read or result.posted and bool(READ.match(rest))
        else:  # tell
            tell, *why = parts(rest)
            asks = [] if result.answer or not result.ask else [result.ask]
            result.answer, result.gone = "", (" · ".join(why) or tell) if tell == "history" else ""
            if tell != "history":  # there is news in it, and it asks what is said here too
                result.read = result.quiet = False
                result.wants = tell in ("decide", "blocked") or bool(asks) and result.wants
                result.ask = " · ".join(asks + (why if tell != "issue" else []))

    # A question, in the log or on the page

    def about(self, number: str, text: str, in_log: bool = False, bare: bool = False) -> Question:
        """Take what a line says about a number. The last such line counts. `bare`: the person's words stand on the page
        with no word before them (7.8)."""
        question = self.questions.setdefault(number, Question())
        question.sources += [source for source in self.sources(text, in_log) if source not in question.sources]
        question.see = named(text, "see") or question.see
        word = (WORD.match(text) or [""])[0]
        if not word and not bare or not in_log and question.state == "closed" and "open" not in word:
            return question  # it says nothing new, or the log has the answer already
        question.state, question.when, question.same = "open", self.now, ""
        question.words = "" if word == "asked" else text
        if word in ("decided", "tried", "deferred") and not THEIRS.search(text):
            question.words = f'not in the form "their words" (the person, date): {text}'
        elif word in ("decided", "tried", ""):
            question.state, question.tried = "closed", word == "tried"
        elif word == "deferred":
            question.state = "open" if self.has_come(named(text, "back")) else "later"
        elif word == "waits":
            question.state = "later"
        elif word == "same as":
            question.same = (NUMBER.findall(text) or [""])[0]
        return question

    def has_come(self, day: str) -> bool:
        try:
            return datetime.date.fromisoformat(day) <= self.today
        except ValueError:  # an event and not a day: the reader judges whether it has come
            return False

    def sources(self, text: str, in_log: bool = False) -> list[str]:
        """What a line names after `from:`. In a log, a job alone stands for each result it had by then."""
        found = []
        for job, rev, handoff, entries in SOURCE.findall(named(text, "from")):
            if handoff:
                found += [f"{job} handoff {entry}" for entry in re.findall(ENTRY, entries)] or [f"{job} handoff"]
            elif rev:
                found.append(f"{job} {rev}")
            else:
                found += [key for key in self.results if in_log and key.startswith(f"{job} ")] or [job]
        self.listed.update(found)
        return found

    def describe(self, number: str, text: str) -> None:
        """The card and the words of a question: the first two parts of its line without a label, or the only one."""
        question = self.questions[number]
        plain = [part for part in parts(text)
                 if part and part.partition(": ")[0] not in LABELS and not THEIRS.match(part)]
        subject, words = plain[:2] if len(plain) > 1 else (question.subject, plain[0] if plain else question.text)
        if question.text and (subject, words) != (question.subject, question.text):
            question.before = question.before or f"{question.subject} · {question.text}"
        question.subject, question.text = subject, words

    # The page of the list

    def page(self, path: Path, text: str) -> None:
        number, headed, numbers, other, stray = "", False, 0, False, []
        for place, section, line, heading in sections(text):
            self.now += 1
            item = ON_PAGE.match(line)
            said = re.sub(r"^\s*[-*+]?\s*\**", "", line)
            if heading or section == "Know":
                number = ""
                self.known.update(NUMBER.findall(line))
            elif item:
                number, said = item[1], item[2].replace("|", " · ") if line.startswith("|") else item[2]
                headed, numbers = line.startswith("#"), numbers + 1
                question = self.about(number, said, bare=bool(THEIRS.search(said)))
                if section.startswith("Pending") and question.state == "open":
                    question.state, question.words = "later", question.words or section
                if not WORD.match(said):
                    self.describe(number, said)
            elif line.startswith("#"):
                number = ""
            elif number and (headed or line[:1].isspace()):
                self.about(number, said, bare=bool(THEIRS.match(said)))
            elif said:
                number, other = "", True
                if not self.sources(said) and section in QUESTIONS and not line.startswith("|"):
                    stray.append(str(place))
        if other and not numbers:
            self.unsorted.append(f"{path} (no D or P number)")
        elif stray:
            self.unsorted.append(f"{path}:{', '.join(stray)} (no number)")

    # The handoffs

    def handoff(self, path: Path, text: str, given: bool) -> bool:
        """Take the questions of a handoff. False if the page is none: not called one, no job, no questions."""
        if text in self.handoffs:
            return True
        found: dict[str, list[tuple[str, str, int]]] = {}  # by section: the number of an entry, its words and its line
        for place, section, line, heading in sections(text):
            if section in QUESTIONS:
                entries, (indent, bullet, number, words) = found.setdefault(section, []), ITEM.match(line).groups()
                if heading:
                    depth, listed = None, False
                if words.strip() and (bullet or number) and not heading:  # further in, it belongs to the entry above it
                    if not listed:
                        depth, listed = len(indent), True
                        entries.clear()  # what stood before the first entry was an introduction
                    if len(indent) <= depth:
                        entries.append((number or section, words, place))
                elif words.strip() and not entries:
                    entries.append((section, line, place))
        called = given or "handoff" in path.name.lower()
        job = (FIRST_LINE.match(text) or IN_A_NAME.search(path.name)
               or called and IN_A_NAME.search(path.absolute().parent.name))
        if not (job or called or found):
            return False
        self.handoffs.add(text)
        if not job:
            self.unsorted.append(f"{path} (no job ID)")
            return True
        job = job[1].upper()
        self.handed[job] = True
        if not found:
            self.unsorted.append(f"{job} handoff (no Play/test or Decide)")
        for section, entries in found.items():
            for number, words, place in entries:
                name, words = f"{job} handoff {number}", short(words)
                if not NOTHING.match(words) and not any(known[:2] == (name, words) for known in self.asked):
                    self.asked.append((name, words, section, f"{path}:{place}"))
        return True

    # What is outstanding

    def outstanding(self) -> list[str]:
        linked: dict[str, list[str]] = {}  # by result: the numbers that ask what it asks
        for job, asks in self.blocked.items():
            self.row("OPEN", job, self.subject.get(job, ""), ("", int(job[1:])), *asks)
        self.open_questions(linked)
        self.open_results(linked)
        for place, (name, words, section, where) in enumerate(self.asked):
            job = name.split()[0]
            if name not in self.listed and f"{job} handoff" not in self.listed:
                results = [key for key in self.results if key.startswith(f"{job} ")]
                last = max(results, key=lambda key: int(key.split(" r")[1]), default="")
                self.row("NOT LISTED", name, self.subject.get(job, ""), (2, int(job[1:]), place), words, section,
                         last and f"{last} {self.results[last].state()}", where)
        self.checks += [(job, f"it handed off or closed, and no result says what came of it · {line}")
                        for job, line in self.ended.items() if line]
        self.checks.sort(key=lambda check: (check[0][0] == "J", " " not in check[0]))  # numbers, results, jobs
        lines = [f"LAST REVIEW {self.last_review}"] if self.last_review else []
        lines += [text for _place, text in sorted(self.rows, key=lambda row: row[0])]
        return lines + [f"CHECK {name}: {fault}" for name, fault in self.checks]

    def row(self, kind: str, name: str, subject: str, order: tuple, *rest: str, first: bool = False) -> None:
        """One line of the list. The lines of a card stand together, and those without a card come last. `first`: work has
        gone ahead of the answer, so it comes before all others."""
        text = " · ".join(part for part in rest if part)
        place = (not first, not subject, subject.lower(), ("OPEN", "LATER", "NOT LISTED").index(kind), *order)
        self.rows.append((place, f"{kind} {name} [{subject}] {text}" if subject else f"{kind} {name} {text}"))

    def main_number(self, number: str) -> str:
        """The number that a question goes by. One that leads nowhere, or round in a circle, stays on its own."""
        seen = [number]
        while (same := self.questions[seen[-1]].same) in self.questions:
            if same in seen:
                return number
            seen.append(same)
        return seen[-1]

    def open_questions(self, linked: dict[str, list[str]]) -> None:
        groups: dict[str, list[str]] = {}
        for number in self.questions:
            groups.setdefault(self.main_number(number), []).append(number)
        for number, numbers in groups.items():
            question = self.questions[number]
            own = [source for n in numbers for source in self.questions[n].sources]
            own += [key for key, result in self.results.items() if set(numbers) & set(NUMBER.findall(result.ask))]
            sources = list(dict.fromkeys(self.first_result(source, question) for source in own))
            asking = {key: result for key, result in self.results.items() if key in sources}
            for key in asking:
                linked.setdefault(key, []).append(number)
            if question.state == "closed":
                continue
            asking = {key: result for key, result in asking.items() if not result.gone} or asking  # not a replaced one
            answered = [key for key, result in asking.items() if result.answer and result.answered > question.when]
            if answered:
                self.checks.append((number, f"{', '.join(answered)}, which asked it, has an answer since. Write it "
                                            f"beside {number} too, or write that {number} is open: "
                                            f"{short(asking[answered[-1]].answer)}"))
                continue
            came = [f"{key} ({result.state()}{'' if key in own else f', it asks: {short(result.ask)}'})"
                    for key, result in asking.items()]
            came += [self.without_result(source) for source in sources if source not in self.results]
            also = [other for other in numbers if other != number]
            ahead = " · ".join(f"{job} goes on provisionally · {what}" for job, (on, what) in self.ahead.items() if on in numbers)
            see = question.see or next((r.see for r in reversed(list(asking.values())) if r.see), "")
            self.row(question.state.upper(), number, question.subject, (number[0], int(number[1:])),
                     ahead, short(question.text or "no words yet"), question.before and f"first asked as: {question.before}",
                     came and f"from {', '.join(came)}", also and f"also {', '.join(also)}", short(question.words, 300),
                     see and f"see: {see}", first=bool(ahead))

    def first_result(self, source: str, question: Question) -> str:
        """A job that had no result yet when its question was written stands for the first one that asks something. Not
        if that came after the answer, or, for a question on a page, which has no times, if it is answered already."""
        for key, result in self.results.items():
            if key.startswith(f"{source} ") and result.ask:
                if result.written < question.when if question.state == "closed" else question.when or not result.answer:
                    return key
        return source

    def without_result(self, source: str) -> str:
        if " handoff" in source or any(key.startswith(f"{source} ") for key in self.results):
            return source
        return f"{source} (not in these logs)" if " " in source else f"{source} (no result yet)"

    def still_asks(self, key: str) -> str:
        """What keeps this result open for the person: the numbers without an answer, or its own words if it has no number."""
        result = self.results[key]
        numbers = NUMBER.findall(result.ask) + [number for number, question in self.questions.items()
                                                if key in (self.first_result(source, question) for source in question.sources)]
        numbers = dict.fromkeys(self.main_number(number) if number in self.questions else number for number in numbers)
        if numbers or key in self.listed:
            return ", ".join(n for n in numbers if n not in self.questions or self.questions[n].state != "closed")
        return short(result.ask) if result.wants and result.asks() else ""

    def open_results(self, linked: dict[str, list[str]]) -> None:
        unwritten: dict[str, list[str]] = {}  # by number: the results that name it, when nothing else does
        for key, result in self.results.items():
            job, rev = key.split()
            missing = [number for number in NUMBER.findall(result.ask) if number not in self.questions]
            replaced = re.search(r"superseded by (J\d+ r\d+)", result.gone)
            newer = self.results.get(replaced[1]) if replaced else None
            if result.posted and not result.written:
                self.checks.append((key, f"posted, and no result line says what it was · {result.where}"))
            elif result.gone:
                if result.ask and newer and not (newer.ask or key in linked or key in self.listed):
                    self.checks.append((key, f'it asked "{short(result.ask)}", and {replaced[1]}, which replaced it, '
                                             f"asks nothing · {result.where}"))
            elif not result.asks():
                continue
            elif missing:
                for number in missing:
                    unwritten.setdefault(number, []).append(key)
            elif key in linked:
                if not result.quiet and all(self.questions[number].state == "closed" for number in linked[key]):
                    self.checks.append((key, f"{', '.join(linked[key])} is answered, and the log has no decision line "
                                             f"for this result, so its card still asks · {result.where}"))
            elif key not in self.listed:
                self.row("NOT LISTED", key, self.subject.get(job, ""), (1, int(job[1:]), int(rev[1:])),
                         short(result.ask), result.state(), result.see and f"see: {result.see}", result.where)
        for number, (job, *asks) in self.needed.items():
            if number not in {*self.questions, *self.known, *unwritten}:
                self.row("NOT LISTED", number, self.subject.get(job, ""), (0, int(number[1:])), *asks)
        for number, keys in unwritten.items():
            result = self.results[keys[-1]]
            self.row("NOT LISTED", number, self.subject.get(keys[-1].split()[0], ""), (0, int(number[1:])),
                     f"named by {', '.join(dict.fromkeys(keys))}: {short(result.ask)}", result.state(), result.where)

    def closing(self, read: list[str]) -> list[str]:
        """What was read, and what this list cannot know."""
        kinds = [text.split(" ")[0] for _place, text in self.rows]
        lines = [f"{kinds.count('OPEN')} open, {kinds.count('LATER')} for later, {kinds.count('NOT')} not in the list, "
                 f"{len(self.checks)} to check.",
                 f"Read {', '.join(read[:-1])} and {read[-1]}." if read[1:] else f"Read {read[0]}."]
        not_read = [job for job, was_read in self.handed.items() if not was_read]
        if not_read and not self.handoffs:
            lines.append(f"No handoff was given, and the logs name {len(not_read)}, so what only a handoff asks is not "
                         "here.")
        untried = [number for number, question in self.questions.items()
                   if number[0] == "P" and question.state == "closed" and not question.tried]
        numbers = {*self.questions, *self.known}
        used = {kind: {int(number[1:]) for number in numbers if number[0] == kind} for kind in "DP"}
        if used["D"] & used["P"]:  # a count for each, and not one for both
            gaps = [kind + gap for kind in "DP" for gap in holes(used[kind])]
        else:
            gaps = holes(used["D"] | used["P"])
        for words, names in (("Handoffs not read", not_read if self.handoffs else []),
                             ("Read these yourself, their questions are not listed", self.unsorted),
                             ('Answers in the log without "their words" (the person, date)', self.loose),
                             ("Closed without a try", untried), ("No record of", gaps)):
            lines += [f"{words}: {', '.join(names)}."] if names else []
        return lines


def holes(used: set[int]) -> list[str]:
    """The numbers below the highest that are not there, as `3` or `3-5`."""
    ends = [0, *sorted(used)]
    return [f"{low + 1}" if high - low == 2 else f"{low + 1}-{high - 1}"
            for low, high in zip(ends, ends[1:]) if high - low > 1]


def pages_in(folder: Path) -> list[Path]:
    """Each file called a handoff in this folder and below it, and the other pages right in it, which may be some too."""
    out = []
    for top, folders, files in os.walk(folder):
        folders[:] = sorted(name for name in folders if not name.startswith(".") and name != "node_modules")
        out += [Path(top) / name for name in sorted(files)
                if name.endswith((".md", ".txt")) and ("handoff" in name.lower() or Path(top) == folder)]
    return out


def read_all(records: Records, args: argparse.Namespace) -> list[str]:
    """Read every record, and say which. A path that leads nowhere stops it: an empty list must mean nothing waits."""
    def text(path: Path) -> str:
        return path.read_text(encoding="utf-8", errors="replace")

    logs = {log for path in args.logs for log in (path.glob("worker-log-*.md") if path.is_dir() else [path])}
    if not logs:
        raise Refused(f"no worker-log-<date>.md in {', '.join(map(str, args.logs))}, so nothing was checked")
    for path in sorted(logs, key=lambda path: path.name):
        records.log(path, text(path))
    for path in args.list:
        records.page(path, text(path))
    for path in args.handoffs:
        pages = pages_in(path) if path.is_dir() else [path]
        if not sum(records.handoff(page, text(page), given=not path.is_dir()) for page in pages):
            raise Refused(f"no handoff in {path}, so nothing was checked")
    days = sorted((re.search(r"\d{4}-\d\d-\d\d", path.name) or [path.name])[0] for path in logs)
    count = lambda many, word: f"{many} {word}{'s' * (many > 1)}"
    return [f"{count(len(logs), 'log')} ({' to '.join(dict.fromkeys((days[0], days[-1])))})", *map(str, args.list),
            *([count(len(records.handoffs), "handoff")] if records.handoffs else [])]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--logs", nargs="+", type=Path, required=True, metavar="PATH",
                        help="the folder of the run logs (worker-log-<date>.md), or the logs")
    parser.add_argument("--list", nargs="+", type=Path, default=[], metavar="PAGE",
                        help="the decision and playtest list, if the project keeps it on a page")
    parser.add_argument("--handoffs", nargs="+", type=Path, default=[], metavar="PATH",
                        help="the workers' handoffs, or folders that hold them")
    parser.add_argument("--today", type=datetime.date.fromisoformat, default=datetime.date.today(), metavar="YYYY-MM-DD",
                        help="for deferred questions")
    args = parser.parse_args(argv)
    records = Records(args.today)
    try:
        read = read_all(records, args)
    except (Refused, OSError) as why:
        print(f"outstanding: {why}", file=sys.stderr)
        return 1
    listed = records.outstanding()
    print("\n".join(listed + [""] * bool(listed) + records.closing(read)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
