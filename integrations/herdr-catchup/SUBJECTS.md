# Cards: what the log says, and what the dashboard file adds

A dashboard shows **one card for each subject**: a car, the sound, a release. Every job that serves a subject is on its
card. This page says which line or field puts it there. The run log is the only record. The dashboard file adds links, and
sorts results that were logged before the log could say it.

## In the run log

The lines are the guide's ([`agent.md`](../../agent.md), section 7.9, "Cards"):

```text
J3 dispatched · j3-nettle-lamps (t4d) · …
J3 subject · Nettle
J3 r1 result · stage: … · what: … · see: … · needs you: P1, drive it in rain · next: … · subject: Nettle · tell: ready
J3 r1 reported · 28 Dec 17:40
J3 r1 read · "read J3" (the person, 28 Dec 18:20)
J3 r1 decision · "keep the amber band" (the person, 28 Dec 18:20)
J3 r1 tell · history · superseded by J8 r1
J8 r1 tell · history · discussed · "fine, leave them like that" (the person, 29 Dec 18:20)
```

- **`subject`** belongs to the job. The last one written counts. Capitals and spaces at the ends make no difference. It may also
  stand at the end of the line that starts the job: `J3 dispatched · … · subject: Nettle`.
- **`tell`** belongs to one result. The last one written counts. In a `tell` line, what follows the word is shown on the card.

| `tell` | On the card | Until |
|---|---|---|
| `decide` | Needs you | it is answered |
| `blocked` | Needs you: only the person can unblock it | it is answered |
| `issue` | Needs you: a significant problem | it is read, and answered if `needs you` asks something |
| `ready` | Ready to try | it is read, and answered if `needs you` asks something |
| `history` | In the card's history only. Never unread, and needs no `reported` line | |
| none, or another word | Needs you if `needs you` asks something. Else "Not sorted yet" | it is read, and answered if it asks something |

- **An answer** is a `decision` line. `J3 r1 decision · …` answers that result, and `J3 decision · …` every result of J3. Either
  counts only for what has a `reported` line above it: nobody can have answered what they were not shown. An answered result goes
  to history. Nothing is marked read by that.
- **Talked through** is a `tell · history · discussed` line, which the root writes with `coordinator discussed`. The result goes to
  history and says "discussed" there, with the person's words, and in full under "Talked through" when it is opened. It is not marked read.
- **Still open after an answer?** Write `J3 r1 tell · decide · P2 is still open`. A `tell` line after the answer opens it again.
- **A problem in something they read?** Write `J3 r1 tell · issue · the lamps vanish in fog, found by J9`. A `tell` line after the
  `read` line, with any word but `history`, is news: the result is unread again, with these words. The guide's command lists it again
  too, until there is a second `read` line.
- **A newer result never closes an older question.** The card shows both, the newest first.
- **In progress** is a job with a `dispatched`, `queued` or `planned` line and nothing after it that ends it: a result,
  `no result`, `closed` or `cancelled`.

## In the dashboard file

Beside what `README.md` describes:

```json
{
  "views": [{ "name": "Nettle Rally" }, { "name": "Hivemind", "file": "hivemind.json" }],
  "subjects": {
    "Nettle": { "about": "Small rally car", "also": ["Old Nettle"], "open": [{ "label": "Gallery", "path": "gallery/nettle/index.html" }] },
    "Catch Up panel": { "view": "Hivemind" }
  },
  "jobs": {
    "J3": { "subject": "Nettle", "tell": { "r1": "decide · Approve the lamps" }, "kind": "Car model", "open": [] },
    "J4": { "subject": "Nettle", "tell": { "r1": "history · blind review" } }
  }
}
```

| | |
|---|---|
| `views` | The projects the panel can show, one at a time. The first opens, and gets every subject without a `view` and every job nobody has sorted. `file`: for a project with a log of its own, see below |
| `subjects` | The cards, by name. `about`: a few words beside the name. `also`: its other names, in the log or in a job here, so a card can be renamed without touching either. `view`: the project it belongs to. `open`: links for the whole subject |
| `subject` in a job | The card it is on. It has to be one of `subjects`, or one of their other names |
| `tell` in a job | **By revision**, one of the five words, then ` · ` and the words for the card if the log's are hard to read. It never counts for a later revision, so what is new always shows |

**The log wins:** a `subject` or `tell` in the log counts, whatever this file says. A job in neither is a card by itself in the
first view, and stays unread until it is read. Nothing is hidden because nobody sorted it.

## A view with a log of its own

Work on the tools around a project has a run log of its own, in the folder of that project (guide, section 7.9). To see it beside
the rest, give its view the dashboard file of that project: `{ "name": "Hivemind", "file": "hivemind.json" }`. That is a file like any
other, with its own `project`, `places` and `jobs`. Its path counts from the folder of the file that names it.

![One card with a result from each log, the menu with both log folders, and what is said when one of them can't be used](tests/pictures/pass-6-logs.jpg)

*Drawn from what Herdr's own engine built, on a made-up project. It is not a screenshot of Herdr.*

The view then shows both logs: the cards this log already has there, and everything in the other one. Nothing is moved or copied, so
older jobs stay in the log they were written in.

- **A subject in both is one card,** if this file puts that subject in this view. Its links are those of both files. What is newer goes
  by the day of the log. Within one day it goes by how far down its own log a line is, so there the order between the two means nothing.
- **The same job number in both is two jobs.** Each has the links of its own file, and ✓ writes the `read` line in the log the result
  is from. If one of the logs can't take a line, only its own results wait, and the view says why.
- **No log yet?** The view is as it was, and the first line of the new log shows up by itself. Anything that is wrong with the file or
  the log is said in that view, and the cards of this log stay.
- **Discuss** writes `J3 r1 in the log of hivemind`, and goes to the `controller` in that file, or to this file's if it names none.
- `views` in the other file counts only where that file is shown by itself.
