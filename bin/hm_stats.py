"""Local statistics. Each figure comes from a dated log entry or an observed session event."""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import median

from hm_sessions import Sessions

UNKNOWN = "unknown"
KINDS = ("misread", "wrong look", "noise", "slow", "wrong fact")
MARK = re.compile(r"(\d\d:\d\d:\d\d) · (" + "|".join(KINDS) + r") · (sure|unsure)")
ENTRY = re.compile(r"^([JDP]\d+)\s+(?:r(\d+)\s+)?(no result|same as|four hours|settled by the root|[a-z]+)\b", re.I)
CLOCK = re.compile(r"(?<!\d)([01]?\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?\b")
PERSON = re.compile(r"\(the person,\s*[^)]*\d[^)]*\)", re.I)
MIN_JUDGED = 10
ORIGINS = ("started", "from earlier", "start unknown")
STATES = ("started", "done", "failed", "dropped", "unclear")
VERDICTS = ("first", "after changes", "changes asked", "turned down", "never judged", "unsure")


@dataclass
class Entry:
    day: date
    line: int
    key: str
    turn: int
    action: str
    text: str
    when: datetime | None = None

    @property
    def ref(self):
        return f"{self.day}:{self.line}"


def elapsed(start, end):
    if start and end and start.when and end.when:
        seconds = (end.when - start.when).total_seconds()
        if seconds >= 0:
            return seconds


def duration(seconds):
    if seconds is None:
        return UNKNOWN
    return f"{round(seconds)}s" if seconds < 60 else f"{round(seconds/60)}m"


def age(entry):
    if entry and entry.when:
        return max(0, (datetime.now() - entry.when).total_seconds())


@dataclass
class Question:
    ask: Entry | None = None
    reply: Entry | None = None
    state: str = "waiting"
    sources: set = field(default_factory=set)

    def record(self, e):
        if e.action in ("asked", "reopened"):
            if not self.ask:
                self.ask = e
            self.sources.update(re.findall(r"\bJ\d+\b", e.text.partition("from:")[2]))
            self.reply, self.state = None, "waiting"
        elif e.action == "settled by the root" or (e.action in ("decided", "answered") and
                                                  re.search(r"\bby (?:the )?root\b|\(the root,", e.text, re.I) and not PERSON.search(e.text)):
            self.reply, self.state = e, "root"
        elif e.action in ("tried", "decided", "answered", "corrected"):
            self.reply, self.state = e, "person" if PERSON.search(e.text) else UNKNOWN
        elif e.action in ("deferred", "waits", "open", "skipped"):
            self.reply, self.state = None, "waiting" if e.action != "skipped" else "skipped"


def judgement(e):
    """Only assess the person's part of an attributed answer. Leave ambiguous text for review."""
    if not (person := PERSON.search(e.text)):
        return "unsure"
    words = e.text[:person.start()].split("·")[-1].strip(' "“”').casefold()
    words = re.sub(r"^(?:[a-z]|\d+)\)\s*", "", words)
    if not words or re.search(r"\b(?:push|merge|deploy|publish|release|upload|install|defer|later)\b", words):
        return "unsure"
    if re.match(r"^(?:(?:i |absolutely )*love[d]?\b|(?:yes|yep|approved)\b)", words) and re.search(
            r"\b(?:but|except|notes?|changes?|if anything|needs?|fix|tweak|only if)\b", words):
        return "changes asked"
    if re.search(r"\b(?:reject(?:ed)?|hate(?:d)?|turn(?:ed)? down|do not like|don.t like|not approved|awful|ridiculous)\b", words) or words in ("no", "nope", "neither"):
        return "turned down"
    if re.search(r"\b(?:not|never|maybe|unsure|don.t|isn.t|no)\b", words):
        return "unsure"
    if (re.search(r"\b(?:approv(?:e|ed)|accept(?:ed)?|love(?:d)? (?:it|this|that|both)|looks? (?:good|right|great)|happy with|that is the one)\b", words)
            or re.fullmatch(r"(?:yes|yep|yeah|agree[d]?|great|perfect|love it|[a-z]+ \d+|go with [a-z0-9]+)[.! ]*", words)
            or re.match(r"^(?:yes|yep)\b.*\b(?:but|change|notes?)\b", words)):
        if re.search(r"\b(?:but|except|notes?|changes?|if anything|needs?|fix|tweak|only if)\b", words):
            return "changes asked"
        return "first"
    return "unsure"


@dataclass
class Job:
    key: str
    start: Entry | None = None
    go: Entry | None = None
    end: Entry | None = None
    first: Entry | None = None
    role: str = UNKNOWN
    launcher: str = UNKNOWN
    state: str = "open"
    closed: bool = False
    four: bool = False
    replaced: set = field(default_factory=set)
    votes: dict = field(default_factory=dict)
    results: dict = field(default_factory=dict)
    follow: str | None = None

    def record(self, e, roles, launchers):
        action = e.action
        if action in ("dispatched", "outcome"):
            if action == "dispatched":
                self.start = self.start or e
                self.closed = False
            for pattern, attr in ((roles, "role"), (launchers, "launcher")):
                if m := pattern.search(e.text):
                    setattr(self, attr, m[0])
        elif action in ("authorised", "authorized", "go"):
            self.go = self.go or e
        elif action == "closed":
            self.closed = True
        elif action == "four hours":
            self.four = True
        elif action in ("failed", "dropped", "abandoned", "cancelled", "no result", "result"):
            if e.turn and self.end and self.end.turn > e.turn:
                return
            stage = re.split(r"\s*·\s*", e.text, maxsplit=2)[:2]
            title = " ".join(stage).lower()
            if re.search(r"\b(?:dropped|abandoned|cancelled|stopped|scrapped)\b", title):
                self.state = "dropped"
            elif re.search(r"\b(?:failed|failure)\b", title):
                self.state = "failed"
            elif action == "no result" or re.search(r"\b(?:partial|blocked|unfinished)\b", title):
                self.state = "unclear"
            else:
                self.state = "done"
            self.end = e
            if action == "result":
                self.first = self.first or e
                self.results[e.turn or 1] = e
        elif action == "decision":
            self.vote(e, e.turn or max(self.results, default=1))
        if action == "tell" and not re.search(r"\b(?:superseded|replaced)\b", e.text, re.I):
            self.replaced.discard(e.turn or max(self.results, default=1))
        elif action in ("tell", "decision", "superseded", "replaced") and re.search(r"\b(?:superseded|replaced)\b", e.text, re.I):
            self.replaced.add(e.turn or max(self.results, default=1))

    def vote(self, e, turn):
        if turn in self.results:
            self.votes[turn] = (judgement(e), e)
            if m := re.search(r"\b(?:follow-up|new job|changes?|fix(?:es)?|next|to|in)[: ]+J(\d+)\b", e.text, re.I):
                self.follow = "J" + m[1]

    @property
    def seconds(self):
        return elapsed(self.go or self.start, self.first)

    @property
    def open(self):
        return bool(self.start and not self.closed and max(self.results, default=1) not in self.replaced
                    and self.state in ("open", "unclear"))

    def verdict(self, jobs):
        turn = max(self.results, default=0)
        if turn in self.replaced or turn not in self.votes:
            return "never judged", turn
        v, _ = self.votes[turn]
        if v == "changes asked" and self.follow in jobs and self.follow != self.key:
            other = jobs[self.follow]
            n = max(other.results, default=0)
            later = other.votes.get(n, (None,))[0]
            if n not in other.replaced and later in ("first", "turned down"):
                return ("after changes" if later == "first" else later), turn + n
        return ("after changes" if turn > 1 and v == "first" else v), turn


def pattern(names):
    return re.compile(r"(?<![\w-])(?:" + "|".join(map(re.escape, sorted(names))) + r")(?![\w-])") if names else re.compile("(?!)")


class Project:
    def __init__(self, root, folder, code, roles, launchers):
        self.root, self.code = root, code
        self.jobs, self.questions, self.marks = {}, {}, {}
        self.days, self.entries, self.alias = set(), [], {}
        self.sessions = Sessions(root, code)
        self.roles, self.launchers = pattern(set(roles) - {"coordinator"}), pattern(launchers)
        self.errors = 0
        for file in sorted(folder.glob("worker-log-????-??-??.md")):
            if file.is_symlink() or not file.is_file():
                continue
            try:
                day = date.fromisoformat(file.stem[11:])
                lines = file.read_text().splitlines()
            except (ValueError, OSError):
                self.errors += 1
                continue
            self.days.add(day)
            for i, line in enumerate(lines, 1):
                self.line(day, i, line.strip())
        for src, dest in self.alias.items():
            if dest in self.questions and src in self.questions and src != dest:
                old, new = self.questions.pop(src), self.questions[dest]
                if old.ask and (not new.ask or old.ask.day < new.ask.day):
                    new.ask = old.ask
                new.sources.update(old.sources)

    def line(self, day, i, line):
        if line.startswith("Correction · "):
            if mark := MARK.fullmatch(line[13:]):
                self.marks[day, mark[1]] = (mark[2], mark[3], "log")
            return
        stamp = None
        if m := re.match(r"^\[?(\d\d?:\d\d(?::\d\d)?)\]?\s+", line):
            stamp, line = CLOCK.fullmatch(m[1]), line[m.end():]
        m = ENTRY.match(line)
        if not m:
            return
        key, turn, action = m[1].upper(), int(m[2] or 0), m[3].lower()
        e = Entry(day, i, key, turn, action, line)
        if not stamp:
            personal = PERSON.search(line)
            clock = personal[0] if personal else line[m.end():].split(" · ")[-1].strip()
            stamp = CLOCK.search(clock) if personal else re.fullmatch(r"(?:at )?" + CLOCK.pattern, clock)
        if stamp:
            e.when = datetime(day.year, day.month, day.day, *(int(x or 0) for x in stamp.groups()))
        self.entries.append(e)
        if key.startswith("J"):
            job = self.jobs.setdefault(key, Job(key))
            job.record(e, self.roles, self.launchers)
            if action == "dispatched":
                self.sessions.dispatch(key, line, job.role)
                job.role = self.sessions.jobs[key]
            elif action == "result":
                for number in re.findall(r"\b[DP]\d+\b", line.partition("needs you:")[2].split("·")[0]):
                    self.questions.setdefault(number, Question()).sources.add(key)
        else:
            self.questions.setdefault(key, Question()).record(e)
            if action == "same as" and (to := re.search(r"same as ([DP]\d+)", line)):
                self.alias[key] = to[1]

    def complete(self, home):
        # An answer may follow the job by days. Resolve it before filtering the dates.
        for q in self.questions.values():
            if q.state != "person":
                continue
            e = q.reply
            links = q.sources or set(re.findall(r"\bJ\d+\b", e.text))
            if len(links) == 1 and (job := self.jobs.get(next(iter(links)))):
                eligible = [n for n, r in job.results.items() if (r.day, r.line) <= (e.day, e.line)]
                if eligible:
                    turn = max(eligible)
                    if turn not in job.votes or (judgement(e) == "changes asked" and job.votes[turn][0] == "first"):
                        job.vote(e, turn)
        for child in self.jobs.values():
            if not child.go:
                continue
            for parent in set(re.findall(r"\bJ\d+\b", child.go.text)) - {child.key}:
                job = self.jobs.get(parent)
                if job and job.votes and job.votes[max(job.votes)][0] == "changes asked":
                    job.follow = job.follow or child.key
        file = home / ".local/state/hivemind/stats" / (self.code + ".tsv")
        if file.is_file() and not file.is_symlink():
            try:
                for line in file.read_text().splitlines():
                    stamp, kind, certainty = line.split("\t")
                    t = datetime.fromisoformat(stamp)
                    if kind in KINDS and certainty in ("sure", "unsure"):
                        self.marks.setdefault((t.date(), t.strftime("%H:%M:%S")), (kind, certainty, "estimate"))
            except (ValueError, OSError):
                self.errors += 1


class Summary:
    def __init__(self, projects, start, end):
        self.count = Counter()
        self.by = {"Role": defaultdict(Counter), "Launcher": defaultdict(Counter)}
        self.jobs, self.questions = [], []
        self.times, self.waits, self.marks, self.tokens = [], [], Counter(), Counter()
        self.coverage, self.rounds = set(), Counter()
        self.parts = defaultdict(Counter)
        self.errors = 0

        def includes(day):
            return start <= day <= end

        for p in projects:
            self.errors += p.errors + p.sessions.errors
            if any(j.start for j in p.jobs.values()):
                self.coverage.add("current log")
            if any(includes(e.day) for e in p.entries if e.action in ("dispatched", "result", "asked", "no result", "failed", "dropped")):
                self.coverage.add("log")
            for j in p.jobs.values():
                self.count["open"] += int(j.open)
                began = j.start and includes(j.start.day)
                ended = j.end and includes(j.end.day)
                if not (began or ended or j.open):
                    continue
                verdict, rounds = j.verdict(p.jobs)
                self.jobs.append((j, verdict, rounds))
                states = []
                if began or ended:
                    origin = "started" if began else "from earlier" if j.start and j.start.day < start else "start unknown"
                    states.extend(("jobs", origin))
                if ended:
                    states.append(j.state)
                elif began:
                    states.append("no ending in span")
                for state in states:
                    self.count[state] += 1
                    self.by["Role"][j.role][state] += 1
                    self.by["Launcher"][j.launcher][state] += 1
                if ended and j.results:
                    self.count["results"] += 1
                    if j.seconds is not None:
                        self.times.append(j.seconds)
                if ended and j.state == "done":
                    self.count[verdict] += 1
                    if verdict == "after changes":
                        self.rounds[rounds] += 1
                    self.coverage.add("results")
                if ended or (j.open and began):
                    seconds = age(j.go or j.start) if j.open and not j.first else j.seconds
                    if j.four or (seconds is not None and seconds >= 14400):
                        self.count["four"] += 1
                    elif seconds is None:
                        self.count["untimed"] += 1
                    else:
                        self.count["under"] += 1
            for key, q in p.questions.items():
                if not q.ask or not includes(q.ask.day):
                    continue
                self.questions.append((key, q))
                self.count[key[0]] += 1
                self.count[q.state] += 1
                wait = elapsed(q.ask, q.reply)
                if q.state == "person" and wait is not None:
                    self.waits.append(wait)
            for (day, _), (kind, certainty, source) in p.marks.items():
                if includes(day):
                    self.coverage.add(source + " marks")
                    self.marks[kind if certainty == "sure" else "unsure"] += 1
            for day, role in p.sessions.days:
                if includes(day):
                    self.coverage.add(role + " session")
            for (day, key), n in p.sessions.events.items():
                if includes(day):
                    self.count[key] += n
            for (day, role), n in p.sessions.tokens.items():
                if includes(day):
                    self.tokens[role] += n
                    self.parts[role].update(p.sessions.parts[day, role])

    def known(self, key, source="log"):
        return self.count[key] if source in self.coverage else "?"

    def top(self, name):
        n = self.count
        judged = sum(n[x] for x in ("first", "after changes", "turned down"))
        rate = f"{judged} judged of {n['done']} done" if "log" in self.coverage else "?"
        if judged >= MIN_JUDGED:
            rate = f"{n['first']/judged:.0%} of " + rate
        corrections = "?"
        if self.marks:
            corrections = str(sum(self.marks.values()) - self.marks["unsure"])
            if "estimate marks" in self.coverage:
                corrections += "*"
        wait = duration(median(self.waits)) if self.waits else "?"
        return (f"{name:<18} {rate:>32} {corrections:>11} {wait:>8} "
                f"{self.known('open', 'current log'):>13}")


def token_line(parts, total):
    return "  ".join(f"{title} {parts.get(key, '?')}" for key, title in
                     (("fresh", "fresh input"), ("written", "cache writes"), ("read", "cache reads"),
                      ("output", "output"))) + f"  sum incl. reads {total}"


def timed(values, total):
    return f"{duration(median(values)) if values else '?'} ({len(values)}/{total} timed)"


def report(projects, home, args, parent, account):
    from hm_sessions import read_sessions
    end = date.fromisoformat(args.until) if args.until else date.today()
    start = {"today": end, "week": end - timedelta(days=6), "all": date.min}.get(args.period)
    if start is None:
        start = date.fromisoformat(args.period)
        if not args.until:
            end = start
    if start > end:
        raise ValueError
    for p in projects:
        p.complete(home)
    read_sessions(home, projects, parent, account)
    a = Summary(projects, start, end)
    n = a.count
    print(f"{'All records' if start == date.min else start} through {end}   ·   ? unknown   ·   * ESTIMATE")
    print(f"{'Project':<18} {'Accepted first time':>32} {'Corrections':>11} {'Wait':>8} {'Jobs open now':>13}")
    for p in projects:
        print(Summary([p], start, end).top(p.root.name))
    if len(projects) != 1:
        print(a.top("All projects"))
    print(f"Run logs · first-time estimate from {MIN_JUDGED}+ judged · median personal wait")
    print(f"Jobs in span {a.known('jobs')}   " + "  ".join(f"{s} {a.known(s)}" for s in ORIGINS))
    print("Outcomes   " + "  ".join(f"{s} {a.known(s)}" for s in (*STATES[1:], "no ending in span")))
    print("Judged " + "  ".join(f"{s} {a.known(s, 'results')}" for s in VERDICTS))
    if a.rounds:
        print("After changes   " + "  ".join(f"{r} rounds × {k}" for r, k in sorted(a.rounds.items())))
    print(f"To first result   {timed(a.times, n['results'])}   "
          f"4h or more {n['four'] if n['under'] or n['four'] else '?'}   unknown {a.known('untimed')}")
    print(f"Asked   D {a.known('D')}   P {a.known('P')}   settled by the root {a.known('root')}   "
          f"questions waiting {a.known('waiting')}   person {a.known('person')}   {timed(a.waits, n['person'])}")
    if n['skipped'] or n[UNKNOWN]:
        print(f"Other answers   skipped {n['skipped']}   unclear {n[UNKNOWN]}")
    print("Correction marks   " + ("  ".join(f"{k} {a.marks[k]}" for k in (*KINDS, "unsure")) if a.marks else "?"))
    print(f"Sessions · observed only   your messages ~{a.known('human', 'root session')}   "
          f"coordinator turns ~{a.known('turns', 'coordinator session')}")
    print(f"To root {a.known('sent', 'root session')}   needed you {n['needed'] if n['sent'] > n['uncertain'] else '?'}   "
          f"unclear {a.known('uncertain', 'root session')}")
    parts = Counter()
    for counts in a.parts.values():
        parts.update(counts)
    print("Tokens observed   " + token_line(parts, sum(a.tokens.values()) if a.tokens else "?").replace("  cache reads", "\n                  cache reads"))
    if a.errors:
        print(f"Unreadable sources {a.errors}. Counts are partial.")
    if not args.details:
        print("Use --details for jobs, decisions, role, launcher and token counts.")
        return
    for p in projects:
        s = Summary([p], start, end)
        print(f"\n{p.root.name} · refs are log date:line · times from log or matching session write")
        print("Coverage   " + (", ".join(sorted(s.coverage)) or "?"))
        print("Session counts   " + "  ".join(f"{k} {s.known(k, source + ' session')}"
              for k, source in (("human", "root"), ("turns", "coordinator"), ("sent", "root"), ("needed", "root"))))
        for label, table in s.by.items():
            columns = (*ORIGINS, *STATES[1:], "no ending in span")
            print(f"{label:<24}" + "".join(f"{k:>{max(14, len(k)+2)}}" for k in columns))
            for key, counts in sorted(table.items()):
                print(f"{key:<24}" + "".join(f"{counts[k]:>{max(14, len(k)+2)}}" for k in columns))
        for role, total in sorted(s.tokens.items()):
            print(f"Tokens {role}   " + token_line(s.parts[role], total))
        for j, v, rounds in sorted(s.jobs, key=lambda x: int(x[0].key[1:])):
            vote = j.votes.get(max(j.results, default=0))
            fields = [j.key, j.role, j.launcher, j.state if j.end or j.open else UNKNOWN,
                      "go", (j.go or j.start).ref if j.go or j.start else "?",
                      "first", j.first.ref if j.first else "?", duration(j.seconds)]
            if j.end and j.end != j.first:
                fields.extend(["latest", j.end.ref])
            if j.open:
                fields.extend(["open now", duration(age(j.go or j.start))])
            if j.results:
                fields.extend([v, f"rounds {rounds}"])
            if vote:
                fields.append(vote[1].ref)
            print(*fields)
        for key, q in s.questions:
            wait = age(q.ask) if q.state == "waiting" else elapsed(q.ask, q.reply)
            print(key, q.ask.ref, q.state, q.reply.ref if q.reply else "?", duration(wait))
