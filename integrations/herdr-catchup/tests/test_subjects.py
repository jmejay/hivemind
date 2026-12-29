"""Tests for the cards of a dashboard (mods/hm-catchup/subjects.py): one for each subject. Stdlib only, offline.

What has to hold is that nothing is lost. Whatever the log and the dashboard file say, every result is on exactly one card, and
what the guide's command calls unread is open on it, unless the file sorted that very revision away. Every log is made for a test.
"""
from __future__ import annotations

import json
import random
import shutil
import subprocess
import sys
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

from test_catchup import CARDS, DAY, EARLIER, PANEL, Base, result

HELPER = PANEL / "mods" / "hm-catchup" / "subjects.py"


def load():
    sys.path.insert(0, str(HELPER.parent))
    try:
        with mock.patch.object(sys, "dont_write_bytecode", True):
            import subjects
        return subjects
    finally:
        sys.path.pop(0)


def told(key: str, tell: str | None = None, subject: str | None = None, **more) -> str:
    return result(key, **more) + (f" · subject: {subject}" if subject else "") + (f" · tell: {tell}" if tell else "")


class Cards(Base):
    def setUp(self):
        super().setUp()
        self.file = self.root / "nettle.json"
        self.declare({})

    def declare(self, jobs: dict, **more) -> None:
        self.file.write_text(json.dumps({"project": str(self.project), "places": {}, "jobs": jobs, **more}))

    def posted(self, *lines: str, day: str = DAY) -> None:
        self.log(day, *(text for line in lines for text in (line, " ".join(line.split(" ")[:2]) + " reported · x")))

    def ask(self, verb: str = "show", *args: str) -> subprocess.CompletedProcess:
        done = subprocess.run(["python3", "-I", "-X", "utf8", str(HELPER), verb, "--file", str(self.file), *(args or ("--project", str(self.project)))],
                              env=self.env, cwd=self.root, capture_output=True, timeout=60)
        self.assertEqual(done.stderr, b"", done.stderr.decode())
        return done

    def cards(self) -> dict:
        done = self.ask()
        self.assertEqual((done.returncode, done.stdout.count(b"\n")), (0, 1), done.stdout)
        done.stdout.decode("ascii")  # whatever the locale of the window that asks
        self.said = json.loads(done.stdout)
        self.assertTrue(self.said["ok"], self.said)
        return {card["name"]: card for card in self.said["cards"]}

    def open(self, card: dict) -> list[str]:
        """What stands on a card: J3 r1 decide unread."""
        return [f"{i['job']} {i['rev']} {i['word'] or '?'} {i['state']}" for i in card["items"]]

    def past(self, card: dict) -> list[str]:
        return [" ".join(filter(None, (i["job"], i["rev"], i["kind"]))) for i in card["past"]]


class OneCardTest(Cards):
    def test_every_job_of_a_subject_is_on_one_card_with_the_newest_news_first(self):
        self.posted(told("J3 r1", "decide", "Nettle"), day=EARLIER)
        self.log(EARLIER, told("J4 r1", "history", "nettle"), "J5 dispatched · t4d", "J5 subject · NETTLE ")
        self.posted(told("J5 r1", "ready", "Nettle"), told("J9 r1", "ready", "Gorse"))
        cards = self.cards()
        self.assertEqual(sorted(cards), ["Gorse", "Nettle"])
        self.assertEqual((self.open(cards["Nettle"]), self.past(cards["Nettle"])), (["J5 r1 ready unread", "J3 r1 decide unread"], ["J4 r1 result"]))
        self.assertEqual([card["name"] for card in self.said["cards"]], ["Nettle", "Gorse"])  # what needs an answer, then the rest
        self.assertEqual([cards[name]["place"] for name in ("Nettle", "Gorse")], ["needs", "ready"])

    def test_cards_come_with_the_newest_news_first(self):
        self.posted(told("J3 r1", "decide", "Nettle"), told("J4 r1", "decide", "Gorse"), day=EARLIER)
        self.assertEqual(list(self.cards()), ["Gorse", "Nettle"])
        self.posted(told("J5 r1", "issue", "Nettle"))
        self.assertEqual(list(self.cards()), ["Nettle", "Gorse"])
        self.log(DAY, told("J6 r1", "history", "Gorse"))  # routine work moves nothing
        self.assertEqual(list(self.cards()), ["Nettle", "Gorse"])
        self.log(DAY, "J4 r1 tell · decide · P2 is still open")
        self.assertEqual(list(self.cards()), ["Gorse", "Nettle"])

    def test_the_word_says_where_the_card_is(self):
        for word, needs, place in (("decide", "nothing", "needs"), ("blocked", "nothing", "needs"), ("issue", "nothing", "needs"), ("ready", "P1", "ready"),
                                   ("ready", "nothing", "ready"), ("history", "P1", "past"), (None, "P1", "needs"), (None, "nothing", "unsorted"),
                                   (None, "none yet", "unsorted"), ("maybe", "nothing", "unsorted"), ("maybe", "D1", "needs")):
            with self.subTest(word=word, needs=needs):
                self.path().unlink(missing_ok=True)
                self.posted(told("J3 r1", word, needs=needs))
                self.assertEqual(self.cards()["J3"]["place"], place)

    def test_what_follows_the_word_is_what_the_card_says(self):
        self.posted(told("J3 r1", "decide", needs="KT11"), told("J4 r1", "ready", needs="P1, drive it"), told("J5 r1", "ready"))
        self.log(DAY, "J3 r1 tell · decide · Choose an engine · small or big")
        cards = self.cards()
        self.assertEqual([(cards[job]["items"][0]["title"], cards[job]["items"][0]["ask"]) for job in ("J3", "J4", "J5")],
                         [("Choose an engine · small or big", None), ("the lamps match the sheet", "P1, drive it"), ("the lamps match the sheet", None)])
        self.assertEqual(cards["J3"]["items"][0]["needs"], "KT11")  # still there to look up

    def test_a_result_without_words_still_has_a_title(self):
        self.posted("J3 r1 result · lamps done", "J4 r1 result · stage: branch")
        self.assertEqual([self.cards()[job]["items"][0]["title"] for job in ("J3", "J4")], ["lamps done", "stage: branch"])

    def test_a_result_that_is_not_posted_yet_says_so(self):
        self.log(DAY, told("J3 r1", "ready", "Nettle"))
        self.assertEqual(self.open(self.cards()["Nettle"]), ["J3 r1 ready pending"])


class KeepTest(Cards):
    """What leaves a card, and what does not."""

    READ = ' read · "I read it" (the person, 28 Dec 23:50 via Herdr panel)'

    def test_reading_takes_news_off_the_card_and_never_a_question(self):
        self.posted(told("J3 r1", "ready", "Nettle"), told("J4 r1", "ready", "Nettle", needs="P1, drive it"), told("J5 r1", "decide", "Nettle"),
                    told("J6 r1", "issue", "Nettle"), told("J7 r1", "blocked", "Nettle"), told("J8 r1", None, "Nettle", needs="D1"), told("J9 r1", None, "Nettle"))
        self.log(DAY, *(f"J{n} r1{self.READ}" for n in range(3, 10)))
        card = self.cards()["Nettle"]
        self.assertEqual(self.open(card), ["J8 r1 ? read", "J7 r1 blocked read", "J5 r1 decide read", "J4 r1 ready read"])
        self.assertEqual(self.past(card), ["J9 r1 result", "J6 r1 result", "J3 r1 result"])
        self.assertIn("28 Dec 23:50 via Herdr panel", card["past"][0]["read"])

    def test_an_answer_takes_the_question_off_and_is_kept_with_what_was_answered(self):
        self.posted(told("J3 r1", "decide", "Nettle", needs="D1"))
        self.log(DAY, 'J3 r1 decision · "the long nose" (the person, 28 Dec)')
        card = self.cards()["Nettle"]
        self.assertEqual((card["place"], self.open(card), self.past(card)), ("past", [], ["J3 r1 answer", "J3 r1 result"]))
        self.assertEqual((card["past"][0]["title"], card["past"][1]["answer"]), ('"the long nose" (the person, 28 Dec)',) * 2)
        self.assertEqual(card["past"][1]["read"], None)  # nobody said that they read it

    def test_what_is_new_brings_the_card_back(self):
        self.posted(told("J3 r1", "ready", "Nettle"))
        self.log(DAY, f"J3 r1{self.READ}")
        self.assertEqual(self.cards()["Nettle"]["place"], "past")
        self.posted(told("J3 r2", "ready", "Nettle"))
        card = self.cards()["Nettle"]
        self.assertEqual((card["place"], self.open(card), self.past(card)), ("ready", ["J3 r2 ready unread"], ["J3 r1 result"]))

    def test_what_is_told_about_a_result_after_it_was_read_is_news_again(self):
        self.posted(told("J6 r1", "ready", "Nettle"), day=EARLIER)
        self.log(EARLIER, f"J6 r1{self.READ}")
        self.assertEqual(self.cards()["Nettle"]["place"], "past")
        self.log(DAY, "J6 r1 tell · issue · the lamps vanish in fog, found by J9")
        card = self.cards()["Nettle"]
        item = card["items"][0]
        self.assertEqual((card["place"], self.open(card)), ("needs", ["J6 r1 issue unread"]))
        self.assertEqual((item["title"], item["posted"]), ("the lamps vanish in fog, found by J9", self.path().name))
        self.assertEqual(self.mark("J6 r1", item["seal"])[0], 0)
        card = self.cards()["Nettle"]
        self.assertEqual((card["place"], self.past(card)), ("past", ["J6 r1 result"]))
        self.assertEqual(card["past"][0]["told"], "the lamps vanish in fog, found by J9")  # and stays to be found

    def test_a_question_that_is_told_again_is_unread_until_it_is_read_again_and_open_until_it_is_answered(self):
        self.posted(told("J3 r1", "decide", "Nettle", needs="D1 and P2"))
        self.log(DAY, f"J3 r1{self.READ}", "J3 r1 decision · D1 is yes", "J3 r1 tell · decide · P2 is still open")
        self.assertEqual(self.open(self.cards()["Nettle"]), ["J3 r1 decide unread"])
        self.log(DAY, f"J3 r1{self.READ}")
        self.assertEqual(self.open(self.cards()["Nettle"]), ["J3 r1 decide read"])

    def test_that_a_result_is_history_brings_nothing_back(self):
        self.posted(told("J3 r1", "ready", "Nettle"))
        self.log(DAY, f"J3 r1{self.READ}", "J3 r1 tell · issue · fog", "J3 r1 tell · history · fixed in J8 r1")
        self.assertEqual(self.cards()["Nettle"]["place"], "past")

    def test_a_newer_result_closes_no_older_question(self):
        self.posted(told("J3 r1", "decide", "Nettle"), told("J3 r2", "ready", "Nettle"), told("J8 r1", "ready", "Nettle"))
        self.assertIn("J3 r1 decide unread", self.open(self.cards()["Nettle"]))

    def test_an_older_version_goes_to_history_with_the_reason_when_the_log_says_so(self):
        self.posted(told("J3 r1", "ready", "Nettle"), told("J8 r1", "ready", "Nettle"))
        self.log(DAY, "J3 r1 tell · history · superseded by J8 r1")
        card = self.cards()["Nettle"]
        self.assertEqual((self.open(card), self.past(card), card["past"][0]["why"]), (["J8 r1 ready unread"], ["J3 r1 result"], "superseded by J8 r1"))

    def test_an_answer_that_came_before_the_result_is_kept_and_settles_nothing(self):
        self.log(EARLIER, "J3 decision · the turbo")
        self.posted(told("J3 r1", "decide", "Nettle"))
        card = self.cards()["Nettle"]
        self.assertEqual((self.open(card), self.past(card)), (["J3 r1 decide unread"], ["J3 answer"]))


class FileTest(Cards):
    """The dashboard file sorts what the log does not say. The log has the last word, and nothing new is ever sorted by it."""

    def test_older_jobs_are_put_on_their_cards_and_told_as_the_file_says(self):
        self.declare({"J3": {"subject": "Nettle", "tell": {"r1": "decide · Approve the lamps"}}, "J4": {"subject": "Nettle", "tell": {"r1": "history · blind review"}}},
                     subjects={"Nettle": {"about": "Small rally car"}})
        self.posted(told("J3 r1", needs="shape"), told("J4 r1", needs="shape later"))
        card = self.cards()["Nettle"]
        self.assertEqual((card["about"], self.open(card), card["items"][0]["title"], card["past"][0]["why"]),
                         ("Small rally car", ["J3 r1 decide unread"], "Approve the lamps", "blind review"))

    def test_a_result_that_came_after_the_file_was_written_is_shown(self):
        self.declare({"J3": {"subject": "Nettle", "tell": {"r1": "history"}, "decided": {"r1": "yes"}}}, subjects={"Nettle": {}})
        self.posted(told("J3 r1"), told("J3 r2"))
        self.assertEqual(self.open(self.cards()["Nettle"]), ["J3 r2 ? unread"])

    def test_the_log_has_the_last_word(self):
        self.declare({"J3": {"subject": "Nettle", "tell": {"r1": "history", "r2": "ready"}}, "J4": {"subject": "Nettle", "decided": {"r1": "yes"}}}, subjects={"Nettle": {}, "Gorse": {}})
        self.posted(told("J3 r1", "ready"), told("J3 r2", "history"), told("J4 r1", "decide"))
        self.log(DAY, "J3 subject · Gorse")
        cards = self.cards()
        self.assertEqual((self.open(cards["Gorse"]), self.past(cards["Gorse"]), cards["Nettle"]["place"]), (["J3 r1 ready unread"], ["J3 r2 result"], "past"))
        self.log(DAY, "J4 r1 tell · decide · P2 is still open")
        self.assertEqual(self.open(self.cards()["Nettle"]), ["J4 r1 decide unread"])

    def test_other_names_of_a_subject_lead_to_its_card(self):
        self.declare({}, subjects={"Marlin": {"also": ["Hecktrak"]}})
        self.posted(told("J3 r1", "ready", "hecktrak"), told("J4 r1", "ready", "MARLIN"))
        self.assertEqual(list(self.cards()), ["Marlin"])

    def test_a_job_nobody_sorted_has_a_card_by_itself_where_it_is_seen(self):
        self.declare({}, views=[{"name": "Rally"}, {"name": "Tools"}], subjects={"Panel": {"view": "Tools"}})
        self.posted(told("J3 r1", needs="D1"), told("J4 r1"), told("J5 r1", "ready", "Panel"), told("J6 r1", "ready", "Fresh"))
        cards = self.cards()
        self.assertEqual({name: (card["view"], card["place"]) for name, card in cards.items()},
                         {"J3": ("Rally", "needs"), "J4": ("Rally", "unsorted"), "Panel": ("Tools", "ready"), "Fresh": ("Rally", "ready")})
        self.assertEqual(self.said["views"], ["Rally", "Tools"])

    def test_without_a_usable_file_every_result_is_still_there(self):
        self.posted(told("J3 r1", needs="D1"), told("J4 r1", "ready", "Nettle"))
        for text in ("{", '{"project": "/somewhere/else", "places": {}, "jobs": {"J3": {"subject": "Nettle", "tell": {"r1": "history"}}}, "subjects": {"Nettle": {}}}', None):
            with self.subTest(text=text):
                self.file.write_text(text) if text else self.file.unlink()
                cards = self.cards()
                self.assertEqual({name: self.open(card) for name, card in cards.items()}, {"J3": ["J3 r1 ? unread"], "Nettle": ["J4 r1 ready unread"]})
                self.assertEqual(self.said["views"], ["nettle"])
                self.assertEqual(self.said["declared"]["ok"], text is not None and text != "{")

    def test_what_is_declared_comes_with_the_cards(self):
        self.declare({"J3": {"kind": "Car model"}, "J4": {"subject": "Nowhere"}})
        self.posted(told("J3 r1", "ready"))
        self.cards()
        self.assertEqual((self.said["declared"]["jobs"]["J3"]["kind"], len(self.said["declared"]["problems"])), ("Car model", 1))


class WorkTest(Cards):
    """In progress is what began and has come to nothing yet."""

    def work(self) -> list[tuple]:
        self.cards()
        return [(w["job"], w["name"], w["how"]) for w in self.said["work"]]

    def test_a_job_is_in_progress_from_its_start_until_something_came_of_it(self):
        self.log(EARLIER, *(f"J{n} dispatched · t{n}" for n in range(3, 12)), "J12 queued · after J3", "J13 planned · x", "J14 dispatch · t14")
        self.posted(told("J3 r1", "history"))
        self.log(DAY, "J4 no result · a review", "J5 closed · t5", "J6 cancelled by the person", "J7 J8 closed · t7", "J9 and J10 closed · t9", "J11 handoff · commit 1a2b3c4")
        self.assertEqual(self.work(), [("J14", "J14", "started"), ("J13", "J13", "planned"), ("J12", "J12", "queued"), ("J11", "J11", "handed in")])

    def test_further_work_on_a_job_is_in_progress_again(self):
        self.posted(told("J3 r1", "ready", "Nettle"), day=EARLIER)
        self.log(DAY, "J3 dispatched · again")
        self.assertEqual(self.work(), [("J3", "Nettle", "started")])

    def test_it_has_its_subject_before_there_is_a_result(self):
        self.declare({"J3": {"subject": "Nettle", "kind": "New lamps"}}, views=[{"name": "Rally"}, {"name": "Tools"}], subjects={"Nettle": {}, "Panel": {"view": "Tools"}})
        self.log(DAY, "J3 dispatched · t3", "J4 dispatched · t4", "J4 subject · panel", "J5 dispatched · j5-gorse-sound (t4d) · audio-engineer · /a/b", "J6 dispatched · t6 Opus, a new horn")
        self.cards()
        self.assertEqual([(w["job"], w["name"], w["view"], w["title"]) for w in self.said["work"]],
                         [("J6", "J6", "Rally", "t6 Opus, a new horn"), ("J5", "J5", "Rally", "gorse sound"), ("J4", "Panel", "Tools", "t4"), ("J3", "Nettle", "Rally", "New lamps")])

    def test_the_line_that_starts_a_job_may_name_its_subject_too(self):
        self.log(EARLIER, "J3 dispatched · t3, route A and B · subject: Corkscrew · tell: history")
        self.assertEqual(self.work(), [("J3", "Corkscrew", "started")])
        self.assertEqual(self.said["work"][0]["title"], "t3, route A and B")
        self.posted(told("J3 r1", "decide"))
        self.assertEqual(self.open(self.cards()["Corkscrew"]), ["J3 r1 decide unread"])

    def test_a_job_that_ended_without_a_result_is_named(self):
        self.declare({"J5": {"subject": "Panel"}}, views=[{"name": "Rally"}, {"name": "Tools"}], subjects={"Panel": {"view": "Tools"}})
        self.log(DAY, "J3 closed · t3", "J4 r1 reported · x", "J5 dispatched · t5", "J5 handoff · x", "J5 closed · t5", "J6 dispatched · t6", "J6 handoff · x")
        self.cards()
        self.assertEqual([(m["job"], m["view"]) for m in self.said["missing"]], [("J4", "Rally"), ("J3", "Rally"), ("J5", "Tools")])


class NothingLostTest(Cards):
    def test_on_logs_and_files_made_at_random_every_result_is_on_one_card_and_what_is_unread_is_open(self):
        subjects, dice, counted = load(), random.Random(75), Counter()
        shapes = ["{j} {r} result · what: {w}", "{j} {r} result · what: {w} · needs you: D1 · subject: Nettle · tell: decide", "{j} {r} result · what: {w} · tell: history",
                  "{j} {r} result · what: {w} · subject: gorse · tell: ready", "{j} {r} reported · x", "{j} {r} reported · x", "{j} {r} reported · x", '{j} {r} read · "x" (the person, x)',
                  "{j} decision · yes", "{j} {r} decision · no", "{j} subject · Nettle", "{j} {r} tell · history · old", "{j} {r} tell · decide · open", "{j} {r} tell · odd", "{j} {r} tell · issue · fog",
                  "{j} dispatched · t4", "{j} handoff · x", "{j} closed · x", "{j} no result · x"]
        for turn in range(200):
            with self.subTest(turn=turn):
                shutil.rmtree(self.folder)
                self.folder.mkdir()
                pick, jobs = ([shape for shape in shapes if " {r} " in shape], 1) if turn % 2 else (shapes, 4)  # what hangs on the order of a few lines
                for day in (EARLIER, DAY):
                    self.log(day, *(dice.choice(pick).format(j=f"J{dice.randint(1, jobs)}", r=f"r{dice.randint(1, 2)}", w="lamps") for _ in range(dice.randint(0, 20))))
                self.declare({f"J{n}": {"subject": dice.choice(["Nettle", "Gorse"]), "tell": {"r1": dice.choice(["history", "ready", "decide · x"])}}
                              for n in range(1, 5) if dice.random() < .4}, subjects={"Nettle": {}, "Gorse": {}})
                said = subjects.board(self.project, self.file)
                away = {f"{job} {rev}" for job, entry in json.loads(self.file.read_text())["jobs"].items() for rev, word in entry["tell"].items() if word == "history"}
                on = [f"{i['job']} {i['rev']}" for card in said["cards"] for i in [*card["items"], *(p for p in card["past"] if p["kind"] == "result")]]
                results = {" ".join(line.split(" ")[:2]) for text, _ in self.files().values() for line in text.decode().split("\n") if " result · " in line and " no result" not in line}
                self.assertEqual((sorted(on), len(on)), (sorted(results), len(set(on))))
                unread = {f"{i['job']} {i['rev']}" for card in said["cards"] for i in card["items"] if i["state"] == "unread"}
                if CARDS:
                    listed = {key.removeprefix("UNREAD ") for key in self.keys() if key.startswith("UNREAD ")}
                    again, shown, read = set(), set(), set()  # what was told after it was read: news here, and not in the guide's list
                    for line in (line for day in (EARLIER, DAY) for line in self.path(day).read_text(encoding="utf-8").split("\n")):
                        key, verb = " ".join(line.split(" ")[:2]), (line.split(" ") + [""] * 3)[2]
                        if verb == "reported":
                            shown.add(key)
                        elif verb == "read" and key in shown:
                            read.add(key), again.discard(key)
                        elif verb == "tell":
                            (again.add if key in read and " tell · history" not in line else again.discard)(key)
                    self.assertEqual((listed - unread - away, unread - listed - again), (set(), set()))
                    counted.update(listed=len(listed), unread=len(unread), again=len(again & unread))
                self.assertEqual(sorted({card["name"].casefold() for card in said["cards"]}), sorted(card["name"].casefold() for card in said["cards"]))
        self.assertTrue(not CARDS or min(counted.values()) > 10, counted)  # logs in which nothing of the kind happens would show nothing

    def test_looking_changes_nothing(self):
        self.posted(told("J3 r1", "ready", "Nettle"))
        before = self.files(), self.file.read_bytes(), sorted(p.name for p in HELPER.parent.iterdir())
        self.cards(), self.ask("words")
        self.assertEqual((self.files(), self.file.read_bytes(), sorted(p.name for p in HELPER.parent.iterdir())), before)


class WordsTest(Cards):
    """The same for the root to read, before the person does."""

    def test_it_says_what_the_person_sees(self):
        self.declare({"J9": {"subject": "Lost"}}, views=[{"name": "Rally"}, {"name": "Tools"}], subjects={"Panel": {"view": "Tools"}})
        self.posted(told("J3 r1", "decide", "Nettle", needs="D1"), told("J4 r1"))
        self.log(DAY, told("J5 r1", "history", "Nettle"), "J6 dispatched · t6 a new horn", told("J7 r1", "ready", "Panel"))
        text = self.ask("words").stdout.decode()
        self.assertEqual(text, """\
# Rally
Needs you
  Nettle · 1 in its history
    decide · J3 r1 · unread · the lamps match the sheet · needs you: D1
Not sorted yet
  J4
    ? · J4 r1 · unread · the lamps match the sheet
In progress
  J6 · started · t6 a new horn

# Tools
Ready to try
  Panel
    ready · J7 r1 · not posted yet · the lamps match the sheet

Not sorted, so shown until read: J4 r1
Without a subject: J4, J6
nettle.json: J9: its subject “Lost” is not one of the subjects.
""")

    def test_a_project_without_a_log_is_refused_in_words(self):
        done = self.ask("show", "--project", str(self.root / "home"))
        self.assertEqual(done.returncode, 1)
        self.assertIn("No run log", json.loads(done.stdout)["why"])


if __name__ == "__main__":
    unittest.main()
