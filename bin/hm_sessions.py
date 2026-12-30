"""Select personal Hivemind sessions from indexes first. Never emit or cache message bodies."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import tempfile
from collections import Counter, defaultdict
from contextlib import closing
from datetime import date, datetime
from pathlib import Path

HC = re.compile(r'<hc\b[^>]*>.*?</hc>', re.S)
NOTICE = re.compile(r"^(/|# AGENTS\.md|<|\[(?:Request interrupted|Pasted|Image #\d+\]$)|"
                    r"This session is being continued|.*?\bROOT-HANDOVER\.md\b|"
                    r"You are (?:the|a) .*\b(?:root|coordinator)\b)", re.I)
JOB = re.compile(r"\bj(\d+)(?=-|\b)", re.I)
TOKEN_FIELDS = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "output_tokens")


def records(path, select=lambda b: True):
    with path.open("rb") as raw:
        for b in raw:
            if select(b):
                try:
                    x = json.loads(b)
                    if isinstance(x, dict):
                        yield x
                except (ValueError, RecursionError):
                    continue  # including an unfinished last line


def inside(path, root):
    return path.is_absolute() and path.resolve() == path and path.is_relative_to(root) and path.is_file()


def stamp(value):
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value)
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone().replace(tzinfo=None)


class Sessions:
    def __init__(self, root, code):
        self.root, self.code = root, code
        self.paths, self.jobs = {}, {}
        self.events, self.tokens = Counter(), Counter()
        self.seen, self.days = set(), set()
        self.writes = defaultdict(list)
        self.errors = 0

    def dispatch(self, key, line, role):
        self.jobs[key] = role
        if re.search(r"\bblind\b", line, re.I) and role == "unknown":
            self.jobs[key] = "visual-reviewer"
        for path in re.findall(r"/[^·\s,()]+", line):
            if path.startswith(str(self.root.parent) + "/"):
                self.paths[Path(path)] = key

    def worker(self, cwd):
        if cwd in self.paths:
            return self.jobs[self.paths[cwd]]
        # A J number alone in a different checkout proves nothing.
        if cwd.is_relative_to(self.root.parent / "worktrees"):
            if m := JOB.search(cwd.name):
                return self.jobs.get("J" + m[1])

    def input(self, t, role, text, uid=None, paste=False):
        text = text.strip()
        if not text:
            return
        digest = hashlib.sha256(text.encode()).digest()
        key = t, role, digest
        if key in self.seen or (uid and (role, uid) in self.seen):
            return
        self.seen.add(key)
        if uid:
            self.seen.add((role, uid))
        day = t.date()
        self.days.add((day, role))
        if role == "coordinator":
            self.events[day, "turns"] += 1
            return
        envelopes = HC.findall(text)
        for msg in envelopes:
            sender = re.match(r'<hc from="(\w+)(?: ([^"]+))?"', msg)
            if not sender or sender[2] != "coord-" + self.code:
                continue
            self.events[day, "sent"] += 1
            if re.search(r"\b(?:[DP]\d+ (?:asked|open)|Usage held|tell: (?:decide|blocked)|needs? the person|permission question)\b", msg, re.I):
                self.events[day, "needed"] += 1
            elif "You asked:" not in msg:
                self.events[day, "uncertain"] += 1
        body = HC.sub("", text).strip()
        if (not body or paste or NOTICE.search(body) or "[Pasted text" in body or "<hc" in body
                or len(body) > 500 and body.count("\n") >= 5):
            return
        self.events[day, "human"] += 1

    def write(self, t, text):
        # Match only commands that name a log writer. Never treat a search or its output as a write.
        if not re.search(r"(?:coordinator|\$\w+)['\"]?\s+log\b|>>|\btee -a\b|write_text\(|\.write\(", text):
            return
        plain = text.replace('\\"', '"').replace("'\\''", "'").replace("\\n", "\n")
        plain = plain.replace("'\"'\"'", "'")
        for line in plain.splitlines():
            for m in re.finditer(r"\b([JDP]\d+ (?:r\d+ )?(?:result|dispatched|authori[sz]ed|asked|decided|tried|settled by the root))\b", line):
                self.writes[m[1]].append((t, line[m.start():]))

    def times(self, entries):
        for e in entries:
            if e.when:
                continue
            prefix = e.text.partition(" · ")[0]
            for t, line in self.writes.get(prefix, []):
                if t.date() == e.day and (line.startswith(e.text[:65]) or
                                          line.startswith(prefix + " · ") and "$" in line[:65]):
                    e.when = t
                    break
        self.writes.clear()


def owner(cwd, projects):
    if ".." in cwd.parts or not cwd.is_relative_to(projects[0].root.parent):
        return None, None
    for p in projects:
        if cwd == p.root:
            return p, None
    matches = [(p, p.worker(cwd)) for p in projects if p.worker(cwd)]
    return matches[0] if len(matches) == 1 else (None, None)


def identify(p, worker, messages):
    """Require an hc exchange with this project's coordinator or a logged job."""
    coord = False
    for text in messages:
        if not text.startswith("<hc"):
            continue
        if worker:
            return worker
        if re.match(r'<hc from="\w+ coord-' + p.code + r'"', text):
            return "root"
        if m := re.match(r'<hc from="\w+ [^"]*?\bj(\d+)-', text, re.I):
            if "J" + m[1] in p.jobs:
                coord = True
    return "manager" if coord else None  # root before coordinators, or the coordinator


def transcript(path, manager, codex=False):
    # Read sequentially in large blocks. Some tool replies and pictures are
    # many MB on one line. Test the header before decoding a record.
    with path.open("rb") as f:
        tail = b""
        while True:
            block = f.read(2**21)
            data = tail + block if block else tail + b"\n"
            i = 0
            while (j := data.find(b"\n", i)) >= 0:
                head = data[i:min(j, i+600)]
                if codex:
                    take = b'"token_count"' in head or manager and (
                        b'"function_call"' in head or b'"custom_tool_call"' in head or b'"user_message"' in head)
                else:
                    take = b'"assistant"' in head or manager and b'"user"' in head and b'"tool_result"' not in head
                if take:
                    try:
                        x = json.loads(data[i:j])
                        if isinstance(x, dict):
                            yield x
                    except (ValueError, RecursionError):
                        pass
                i = j + 1
            if not block:
                break
            tail = data[i:]


def claude(p, path, role, rows, sid):
    responses = {}
    # A response can have several content blocks, each repeating its usage.
    requests = {}
    for x in transcript(path, role in ("root", "manager", "coordinator")):
        if x.get("isSidechain") or x.get("sessionId", sid) != sid or not x.get("timestamp"):
            continue
        message = x.get("message") or {}
        t = stamp(x["timestamp"])
        if x.get("type") == "user":
            body = message.get("content")
            if x.get("isMeta") or x.get("isCompactSummary") or x.get("promptSource") == "system":
                continue
            if isinstance(body, list):
                body = " ".join(part.get("text", "") for part in body if part.get("type") == "text")
            if not isinstance(body, str) or not body:
                continue
            if role == "manager":
                role = "coordinator" if "You are the coordinator" in body else "root"
            if role == "coordinator" and x.get("promptSource", "typed") in ("typed", "queued", "suggestion_accepted"):
                p.input(t, role, body, x.get("promptId") or x.get("uuid"))
            elif role == "root" and "<hc" in body:
                requests[t.timestamp()] = body
        elif x.get("type") == "assistant":
            usage, ident = message.get("usage"), message.get("id")
            if ident and usage and any(k in usage for k in TOKEN_FIELDS):
                responses[ident] = (t.date(), sum(usage.get(k, 0) or 0 for k in TOKEN_FIELDS))
            if role in ("root", "coordinator"):
                for part in message.get("content") or []:
                    if isinstance(part, dict) and part.get("type") == "tool_use":
                        p.write(t, str((part.get("input") or {}).get("command", "")))
    if role == "root":
        # The personal input index survives compaction without replaying it.
        # Recover an hc envelope hidden by a paste placeholder only at its own time.
        for row in rows:
            secs, body = row["timestamp"]/1000, row.get("display", "")
            pasted = bool(row.get("pastedContents"))
            if pasted:
                for ref, value in row["pastedContents"].items():
                    if value.get("content"):
                        body = re.sub(r"\[Pasted text #" + re.escape(ref) + r"[^\]]*\]", lambda _: value["content"], body)
                if "<hc" not in body:
                    body = next((v for k,v in requests.items() if abs(k - secs) < 1), body)
            p.input(stamp(secs), role, body, paste=pasted)
    totals = Counter()
    for ident, (day, total) in responses.items():
        if ident not in p.seen:
            totals[day] += total
            p.seen.add(ident)
    return totals, role


def claude_totals(p, path, role, rows, sid, cache):
    # Only worker token totals are expensive and independent of the log.
    # A replacement, append, truncation or change of parser invalidates the key.
    stat = path.stat()
    key = hashlib.sha256(f"v1:{path}:{stat.st_ino}:{stat.st_size}:{stat.st_mtime_ns}".encode()).hexdigest()
    worker = role not in ("root", "manager", "coordinator")
    if worker and key in cache:
        totals = {date.fromisoformat(k): int(n) for k, n in cache[key].items()}
    else:
        totals, role = claude(p, path, role, rows, sid)
        if worker and totals:
            cache[key] = {day.isoformat(): n for day, n in totals.items()}
    for day, total in totals.items():
        p.tokens[day, role] += total


def token_cache():
    folder = Path(tempfile.gettempdir()).resolve() / f"hm-stats-{os.getuid()}"
    try:
        folder.mkdir(mode=0o700, exist_ok=True)
        if folder.is_symlink() or folder.stat().st_uid != os.getuid() or folder.stat().st_mode & 0o077:
            return None, {}
        path = folder / "tokens.json"
        if not path.exists():
            return path, {}
        if inside(path, folder):
            cache = json.loads(path.read_text())
            if isinstance(cache, dict):
                return path, cache
    except (OSError, ValueError):
        pass
    return None, {}


def read_claude(store, projects):
    index = store / "history.jsonl"
    if not inside(index, store):
        return
    # Only this top-level store may be shared. Never enumerate project folders.
    shared = store / "projects"
    if shared.is_symlink():
        shared = shared.readlink()
        if not shared.is_absolute():
            shared = store / shared
        shared = Path(os.path.abspath(shared))
    if shared.resolve() != shared:
        return
    groups = defaultdict(list)
    prefix = str(projects[0].root.parent).encode() + b"/"
    for row in records(index, lambda b: prefix in b):
        cwd = Path(row.get("project") or "")
        sid = row.get("sessionId") or ""
        if not re.fullmatch(r"[a-zA-Z0-9-]+", sid):
            continue
        p, worker = owner(cwd, projects)
        if p:
            groups[p, worker, cwd, sid].append(row)
    saved, cache = token_cache()
    size = len(cache)
    for (p, worker, cwd, sid), rows in groups.items():
        role = identify(p, worker, (r.get("display", "") for r in rows))
        if not role:
            continue
        path = shared / re.sub("[^A-Za-z0-9]", "-", str(cwd)) / (sid + ".jsonl")
        if inside(path, shared):
            try:
                claude_totals(p, path, role, rows, sid, cache)
            except (OSError, ValueError, TypeError, AttributeError, OverflowError):
                p.errors += 1

    if saved and size != len(cache):
        try:
            with tempfile.NamedTemporaryFile("w", dir=saved.parent, delete=False) as target:
                json.dump(cache, target)
            os.replace(target.name, saved)
        except OSError:
            pass  # caching is optional


def codex(p, path, role, history):
    last = 0
    manager = role in ("manager", "root", "coordinator")
    if role == "manager":
        role = "coordinator" if any("You are the coordinator" in x["text"] for x in history[:1]) else "root"
    for x in history if manager else ():
        p.input(stamp(x["ts"]), role, x["text"])
    for x in transcript(path, manager, codex=True):
        payload = x.get("payload") or {}
        t = stamp(x["timestamp"])
        kind = payload.get("type")
        if kind == "token_count":
            usage = (payload.get("info") or {}).get("total_token_usage") or {}
            value = usage.get("total_tokens")
            if isinstance(value, int) and value >= last:
                p.tokens[t.date(), role] += value - last
                last = value
        elif kind == "user_message" and not history:
            p.input(t, role, payload.get("message", ""))
        elif kind in ("function_call", "custom_tool_call"):
            p.write(t, payload.get("arguments") or payload.get("input") or "")


def read_codex(store, projects):
    # Query metadata only. Never probe arbitrary rollout files to learn their cwd.
    dbs = sorted(f for f in store.glob("state_*.sqlite") if inside(f, store))
    if not dbs:
        return
    selected = {}
    with closing(sqlite3.connect(dbs[-1].as_uri() + "?mode=ro", uri=True, timeout=0.2)) as db:
        query = """SELECT id,cwd,rollout_path,first_user_message,created_at,updated_at,tokens_used
                   FROM threads WHERE cwd LIKE ? AND first_user_message != ''"""
        for sid, cwd, path, first, start, end, total in db.execute(query, (str(projects[0].root.parent) + "/%",)):
            p, worker = owner(Path(cwd), projects)
            if p and (not worker or first.startswith("<hc")):
                selected[sid] = p, worker, Path(path), first, start, end, total
    history = defaultdict(list)
    index = store / "history.jsonl"
    if inside(index, store):
        for row in records(index):
            sid = row.get("session_id")
            if sid in selected and not selected[sid][1]:
                history[sid].append(row)
    for sid, (p, worker, path, first, start, end, total) in selected.items():
        role = identify(p, worker, [first, *(x["text"] for x in history[sid])])
        if not role or not inside(path, store / "sessions"):
            continue
        try:
            if worker and total and stamp(start).date() == stamp(end).date():
                p.tokens[stamp(start).date(), role] += total
            else:
                codex(p, path, role, history[sid])
        except (OSError, ValueError, TypeError, AttributeError, OverflowError):
            p.errors += 1


def read_sessions(home, projects, parent, account):
    allowed = [p.sessions for p in projects if p.root.parent == parent and p.days]
    if not allowed or not re.fullmatch("[A-Za-z0-9_-]+", account):
        return
    for reader, program in ((read_claude, "claude"), (read_codex, "codex")):
        try:
            store = home / f".{program}-{account}"
            if not store.is_symlink():
                reader(store, allowed)
        except (OSError, sqlite3.Error, ValueError, TypeError, KeyError):
            for p in allowed:
                p.errors += 1
    for p in projects:
        p.sessions.times(p.entries)
