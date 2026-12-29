#!/usr/bin/env python3
"""Opens what a project has declared for its results, for the Catch Up panel's dashboard.

    dashboard.py show   --file FILE                              what is declared for each job, as far as it is there, as JSON
    dashboard.py open   --file FILE --job J3 --rev r1 --id ID    opens one declared link, or names the tab to read it in
    dashboard.py open   --file FILE --subject Nettle --id ID     the same for a link of a whole subject
    dashboard.py reveal --file FILE --job J3 --rev r1            shows the job's folder, or a file of it, in Finder
    dashboard.py launch --file FILE --job J3 --rev r1 --id ID    names the tab that starts a reviewed launcher
    dashboard.py run    --file FILE --job J3 --rev r1 --id ID    what that tab runs: checks it all again, then becomes it

FILE is written by hand and kept with the person's Herdr. README.md says what may be in it, and nothing else says what can
be opened or started: from a run log only a job and a revision ever come here. Everything is checked when it is drawn and
again when it is pressed. No run log is read or written here. The file also says which card a job is on: SUBJECTS.md has
that part, and subjects.py joins it with the log. Stdlib only, Python 3.9 or newer.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

LARGEST = 1 << 20
TOP = {"project", "controller", "places", "worktrees", "jobs", "views", "subjects"}
PARTS = {"kind", "open", "reveal", "decided", "launch", "subject", "tell"}
ABOUT = {"about", "also", "view", "open"}
TELL = ("decide", "ready", "issue", "blocked", "history")  # why the person is told of a result, or that they are not
DOT = " · "
# What `open` shows. Anything else might be run by it, or end up in an app that uploads it: .md belongs to Notion on some Macs.
VIEWED = {".html", ".htm", ".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".mp4", ".mov", ".wav", ".mp3"}
READ = {".md", ".txt"}  # read in a terminal tab


class Refused(Exception):
    """Why nothing was opened or started, in words for the person."""


def ident(item: dict) -> str:
    """Names a button. It changes with anything about it, so a press only counts for what was on screen."""
    return hashlib.sha256(json.dumps(item, sort_keys=True).encode()).hexdigest()[:12]


def shaped(item, needed: tuple, lists: tuple = ()) -> bool:
    """Whether it has all of `needed`, as words, and beside them nothing but lists of words named in `lists`."""
    return (isinstance(item, dict) and set(needed) <= set(item) <= {*needed, *lists}
            and all(isinstance(item[name], str) and item[name].strip() for name in needed)
            and all(isinstance(item[name], list) and all(isinstance(word, str) for word in item[name]) for name in lists if name in item))


def same(name: str) -> str:
    """What two names of one subject have in common: capitals and spaces at the ends make no difference."""
    return name.strip().casefold()


def named(name) -> bool:
    return isinstance(name, str) and bool(name.strip()) and DOT not in name and len(name) <= 60


def wrong(key: str, entry) -> str | None:
    """What is the matter with one job's entry."""
    if not re.fullmatch(r"J[0-9]+( r[0-9]+)?", key):
        return "this is no job, like J3, and no revision of one, like J3 r2."
    if not isinstance(entry, dict):
        return "its entry has to be in braces."
    if unknown := set(entry) - PARTS:
        return f"“{sorted(unknown)[0]}” is not known here."
    for name in ("kind", "reveal"):
        if name in entry and not (isinstance(entry[name], str) and entry[name].strip()):
            return f"“{name}” has to be words."
    answers = entry.get("decided", {})  # by revision: an answer to one is no answer to what the next one asks
    if not isinstance(answers, dict) or not all(re.fullmatch(r"r[0-9]+", rev) and isinstance(text, str) and text.strip() for rev, text in answers.items()):
        return "“decided” has to say which revision was answered, like {\"r1\": \"the long nose\"}."
    for name, needed, lists in (("open", ("label", "path"), ()), ("launch", ("label", "run", "commit", "sha256"), ("with", "uses"))):
        items = entry.get(name, [])
        if not isinstance(items, list) or not all(shaped(item, needed, lists) for item in items):
            return f"“{name}” has to be a list, and everything in it needs {', '.join(needed)}."
    return None


def git(folder: Path, *args: str) -> str:
    """Asks git, without taking a lock or writing anything: somebody may be at work in there."""
    env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    try:
        done = subprocess.run(["git", "--no-optional-locks", "--literal-pathspecs", "-c", "core.fsmonitor=false", "-C", str(folder), *args],
                              env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Refused(f"git could not say whether it is as it was reviewed: {error}")
    if done.returncode:
        raise Refused(f"no commit is known for {folder}, so it is not certain that it is as it was reviewed.")
    return done.stdout.decode(errors="replace").strip()


def finder(*args: str) -> None:
    try:
        done = subprocess.run(["open", *args], stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Refused(f"It could not be opened: {error}")
    if done.returncode:
        raise Refused(f"It could not be opened: {done.stderr.decode(errors='replace').strip()}")


def runs(path: Path) -> bool:
    """Whether opening it could start something. macOS runs a folder with Contents in it as a program."""
    return (path / "Contents").exists() if path.is_dir() else path.suffix.lower() not in VIEWED | READ


class Dashboard:
    def __init__(self, file: Path):
        self.file, name = file, file.name
        try:
            if file.stat().st_size > LARGEST:
                raise Refused(f"{name} is too long to be a dashboard file.")
            said = json.loads(file.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise Refused(f"{name} is not there: {file}")
        except OSError as error:
            raise Refused(f"{name} could not be read: {error.strerror}.")
        except ValueError as error:
            raise Refused(f"{name} is not JSON: {error}")
        if not isinstance(said, dict) or not isinstance(said.get("project"), str) or not all(isinstance(said.get(part), dict) for part in ("places", "jobs")):
            raise Refused(f"{name} is not a dashboard file: it needs a project, places and jobs.")
        if unknown := set(said) - TOP:
            raise Refused(f"{name}: “{sorted(unknown)[0]}” is not known here.")
        folders = {"project": said["project"], **said["places"]}
        for what, folder in folders.items():
            if not isinstance(folder, str) or not os.path.isabs(os.path.expanduser(folder)):
                raise Refused(f"{name}: {what} needs a whole path, or one that starts with ~.")
        self.places = {what: Path(os.path.expanduser(folder)) for what, folder in said["places"].items()}
        self.project = os.path.abspath(os.path.expanduser(said["project"]))
        self.controller = said.get("controller")
        if self.controller is not None and not isinstance(self.controller, str):
            raise Refused(f"{name}: controller has to be a terminal, like t7p.")
        if "worktrees" in said and said["worktrees"] not in list(self.places):
            raise Refused(f"{name}: worktrees says {said['worktrees']}, which is not one of the places.")
        self.trees = self.worktrees(self.places.get(said.get("worktrees")))
        self.problems, self.jobs = [], {}
        self.others: dict[str, Path] = {}     # by view: the dashboard file it has of its own, for a project with a log of its own
        self.views = self.projects(said.get("views"))
        self.subjects: dict[str, dict] = {}   # by name, as it is written in the file
        self.names: dict[str, str] = {}       # and by every name it has, in the form `same` gives
        self.describe(said.get("subjects", {}))
        self.on: dict[str, str] = {}          # by job: its subject
        self.tell: dict[str, str] = {}        # by result: a word of TELL, and what follows it
        for key, entry in said["jobs"].items():
            if isinstance(entry, dict) and (why := self.sort(key, entry)):
                self.problems.append(f"{key}: {why}")
            if why := wrong(key, entry):
                self.problems.append(f"{key}: {why}")
            else:
                self.jobs[key] = entry

    def projects(self, views) -> list[str]:
        """What the panel can show, one at a time. The first is where everything is that nobody put elsewhere."""
        if views is None:
            return [Path(self.project).name]
        names = [view["name"].strip() for view in views if isinstance(view, dict) and {"name"} <= set(view) <= {"name", "file"} and named(view["name"])] if isinstance(views, list) else []
        if not names or len(names) != len(views) or len(set(map(same, names))) != len(names):
            self.problems.append('views: it has to be a list like [{"name": "Rally"}, {"name": "Tools"}], with different names.')
            return [Path(self.project).name]
        for place, (name, view) in enumerate(zip(names, views)):
            if "file" not in view:
                continue
            path = self.file.parent / os.path.expanduser(view["file"].strip()) if isinstance(view["file"], str) and view["file"].strip() else self.file
            if not place:
                self.problems.append(f"views: “{name}” is the project of this file, so it can have no “file” of its own.")
            elif path == self.file:
                self.problems.append(f"views: the “file” of “{name}” has to be another dashboard file.")
            else:
                self.others[name] = path
        return names

    def describe(self, subjects) -> None:
        """Takes over the cards. A mistake in one is named, and costs it only that part: its jobs stay together."""
        if not isinstance(subjects, dict):
            return self.problems.append("subjects: it has to be in braces, with a name for each.")
        for name, said in subjects.items():
            if not named(name) or same(name) in self.names:
                self.problems.append(f"“{name}”: this is no name for a subject, or another one has it.")
                continue
            said, faults = said if isinstance(said, dict) else {"": None}, []
            if unknown := set(said) - ABOUT:
                faults.append(f"“{sorted(unknown)[0]}” is not known here.")
            about, also, view, links = said.get("about"), said.get("also", []), said.get("view"), said.get("open", [])
            if about is not None and not (isinstance(about, str) and about.strip()):
                about = faults.append("“about” has to be words.")
            if not isinstance(also, list) or not all(map(named, also)):
                also = faults.append("“also” has to be a list of names.") or []
            at = next((known for known in self.views if isinstance(view, str) and same(known) == same(view)), None)
            if view is not None and at is None:
                faults.append(f"its view “{view}” is not one of the views.")
            if not isinstance(links, list) or not all(shaped(link, ("label", "path")) for link in links):
                links = faults.append("“open” has to be a list, and everything in it needs label, path.") or []
            self.names[same(name)] = name
            self.subjects[name] = {"about": about, "also": also, "view": at or self.views[0], "open": links}
            self.problems += [f"{name}: {fault}" for fault in faults]
        for name, said in self.subjects.items():
            for other in list(said["also"]):
                if self.names.setdefault(same(other), name) != name:
                    said["also"].remove(other)
                    self.problems.append(f"{name}: “{other}” is the name of {self.names[same(other)]} already.")

    def sort(self, key: str, entry: dict) -> str | None:
        """Takes over which subject a job is on and what its results are told as, or says what is the matter with that."""
        if not {"subject", "tell"} & set(entry):
            return None
        if not re.fullmatch(r"J[0-9]+", key):
            return "“subject” and “tell” belong in the entry of the job itself." if re.fullmatch(r"J[0-9]+ r[0-9]+", key) else None
        subject, tell = entry.get("subject"), entry.get("tell", {})
        if "subject" in entry and not (isinstance(subject, str) and same(subject) in self.names):
            return f"its subject “{subject}” is not one of the subjects."
        if not isinstance(tell, dict) or not all(re.fullmatch(r"r[0-9]+", rev) and isinstance(told, str) and told.split(DOT)[0] in TELL for rev, told in tell.items()):
            return f"“tell” has to say for each revision which of {', '.join(TELL)} it is, like {{\"r1\": \"ready · Drive it in rain\"}}."
        if subject is not None:
            self.on[key] = self.names[same(subject)]
        self.tell.update({f"{key} {rev}": told for rev, told in tell.items()})
        return None

    @staticmethod
    def worktrees(place: Path | None) -> dict[str, Path]:
        """Each job's own folder, like j3-lamps, where there is just one."""
        found: dict[str, list[Path]] = {}
        for path in sorted(place.iterdir()) if place and place.is_dir() else []:
            if (name := re.match(r"[jJ]([0-9]+)-", path.name)) and path.is_dir():
                found.setdefault(f"J{name[1]}", []).append(path)
        return {job: paths[0] for job, paths in found.items() if len(paths) == 1}

    def entry(self, job: str, rev: str) -> dict:
        key = f"{job} {rev}"
        return self.jobs[key] if key in self.jobs else self.jobs.get(job, {})

    def located(self, at: str) -> Path:
        name, _, rest = at.partition("/")
        if name not in self.places:
            raise Refused(f"{at} is in {name}, which is not one of the places in {self.file.name}.")
        place = self.places[name].resolve()
        path = (place / rest).resolve()
        if path != place and place not in path.parents:
            raise Refused(f"{at} leads outside its place.")
        if not path.exists():
            raise Refused(f"{at} is not there.")
        return path

    def shown_by_opening(self, item: dict) -> Path:
        path = self.located(item["path"])
        if runs(path):
            raise Refused(f"{item['path']} is no page, picture, film, sound or text, so it is only shown in Finder.")
        return path

    def ready(self, item: dict) -> tuple[Path, Path]:
        """The launcher and the top of its repository, if everything is as it was when somebody reviewed it."""
        script = self.located(item["run"])
        if not script.is_file() or not os.access(script, os.X_OK):
            raise Refused(f"{item['run']} may not be started: it is not a program.")
        if hashlib.sha256(script.read_bytes()).hexdigest() != item["sha256"]:
            raise Refused(f"{script.name} changed since it was reviewed, so it is not started from here.")
        top = Path(git(script.parent, "rev-parse", "--show-toplevel"))
        if (now := git(top, "rev-parse", "HEAD")) != item["commit"]:
            raise Refused(f"its folder is at another commit than the reviewed one: {now[:7]}, not {item['commit'][:7]}.")
        if changed := git(top, "status", "--porcelain", "--untracked-files=all", "--", *item.get("uses", [])):
            raise Refused(f"what it uses changed since it was reviewed: {changed.splitlines()[0].strip()}")
        return script, top

    def to_reveal(self, job: str, rev: str) -> Path:
        entry = self.entry(job, rev)
        for find in ([lambda: self.located(entry["reveal"])] if "reveal" in entry else []) \
                + ([lambda: self.trees[job]] if job in self.trees else []) \
                + [lambda item=item: self.located(item["path"]) for item in entry.get("open", [])]:
            try:
                return find()
            except Refused:
                continue
        raise Refused(f"Nothing is declared for {job} that could be shown in Finder.")

    def offered(self, items: list[dict], check, gone: list[str]) -> list[dict]:
        """The buttons for those that are there. Why the others are not goes to `gone`."""
        kept = []
        for item in items:
            try:
                check(item)
                kept.append({"id": ident(item), "label": item["label"]})
            except Refused as why:
                gone.append(f"{item['label']}: {why}")
        return kept

    def chosen(self, part: str, job: str, rev: str, id: str) -> dict:
        for item in self.entry(job, rev).get(part, []):
            if ident(item) == id:
                return item
        raise Refused(f"What is declared for {job} changed since it was shown. Press ↻ and look again.")

    # --- the verbs

    def show(self) -> dict:
        jobs = {}
        for key in [*self.jobs, *(job for job in self.trees if job not in self.jobs)]:
            job, _, rev = key.partition(" ")
            entry, gone = self.entry(job, rev), []
            links = self.offered(entry.get("open", []), self.shown_by_opening, gone)
            launchers = self.offered(entry.get("launch", []), self.ready, gone)
            if "reveal" in entry:
                try:
                    self.located(entry["reveal"])
                except Refused as why:
                    gone.append(f"Folder: {why}")
            try:
                reveal = self.to_reveal(job, rev).name
            except Refused:
                reveal = None
            told = {result.split(" ")[1]: words for result, words in self.tell.items() if result.split(" ")[0] == key}
            jobs[key] = {"kind": entry.get("kind"), "decided": entry.get("decided", {}), "open": links, "launch": launchers, "reveal": reveal, "gone": gone,
                         "subject": self.on.get(key), "tell": told}
        subjects = {}
        for name, subject in self.subjects.items():
            gone = []
            subjects[name] = {**subject, "open": self.offered(subject["open"], self.shown_by_opening, gone), "gone": gone}
        return {"ok": True, "project": self.project, "controller": self.controller, "views": self.views, "subjects": subjects, "jobs": jobs, "problems": self.problems}

    def open(self, id: str, job: str | None = None, rev: str | None = None, subject: str | None = None) -> dict:
        if subject is None:
            item, whose = self.chosen("open", job, rev, id), job
        else:
            whose = self.names.get(same(subject))
            item = next((link for link in self.subjects.get(whose, {}).get("open", []) if ident(link) == id), None)
            if item is None:
                raise Refused(f"What is declared for {subject} changed since it was shown. Press ↻ and look again.")
        path = self.shown_by_opening(item)
        if path.is_file() and path.suffix.lower() in READ:
            reader = ["glow", "-p"] if path.suffix.lower() == ".md" and shutil.which("glow") else ["less"]
            return {"ok": True, "tab": {"name": f"{whose} {item['label']}", "folder": str(path.parent), "argv": [*reader, str(path)]}}
        finder(str(path))
        return {"ok": True}

    def reveal(self, job: str, rev: str) -> dict:
        path = self.to_reveal(job, rev)
        finder(*(["-R"] if runs(path) or path.is_file() else []), str(path))
        return {"ok": True}

    def launch(self, job: str, rev: str, id: str) -> dict:
        item = self.chosen("launch", job, rev, id)
        _, top = self.ready(item)
        return {"ok": True, "tab": {"name": f"{job} {item['label']}", "folder": str(top), "argv": [
            "python3", "-I", "-X", "utf8", str(Path(__file__).resolve()), "run", "--file", str(self.file), "--job", job, "--rev", rev, "--id", id]}}

    def run(self, job: str, rev: str, id: str) -> None:
        item = self.chosen("launch", job, rev, id)
        script, top = self.ready(item)
        words = [str(script), *item.get("with", [])]
        print(f"{job} {rev} · {item['label']}\n{' '.join(words)}\n", flush=True)
        os.chdir(top)
        os.execv(script, words)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Opens what a project has declared for its results.", allow_abbrev=False)
    verbs = parser.add_subparsers(dest="verb", required=True)
    for verb, needed in {"show": (), "open": ("job", "rev", "id"), "reveal": ("job", "rev"), "launch": ("job", "rev", "id"), "run": ("job", "rev", "id")}.items():
        sub = verbs.add_parser(verb, allow_abbrev=False)
        for name in ("file", *needed):
            sub.add_argument(f"--{name}", required=verb != "open" or name in ("file", "id"))
        if verb == "open":
            sub.add_argument("--subject")
    args = vars(parser.parse_args(argv))
    if args["verb"] == "open":  # a result's link or a subject's, and nothing in between
        args = {name: given for name, given in args.items() if given is not None}
        if {"job", "rev", "subject"} & set(args) not in ({"job", "rev"}, {"subject"}):
            parser.error("open needs --job and --rev, or --subject")
    verb, file = args.pop("verb"), Path(os.path.abspath(os.path.expanduser(args.pop("file"))))
    try:
        for name, shape in (("job", r"J[0-9]+"), ("rev", r"r[0-9]+"), ("id", r"[0-9a-f]{12}")):
            if name in args and not re.fullmatch(shape, args[name]):
                raise Refused(f"“{args[name]}” is no {name}.")
        said = getattr(Dashboard(file), verb)(**args)
    except Refused as why:
        if verb == "run":
            print(f"Not started: {why}", file=sys.stderr)
            return 1
        said = {"ok": False, "why": str(why)}
    print(json.dumps(said))
    return 0 if said["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
