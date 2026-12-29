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
J3 decision · "keep the amber band" (the person, 28 Dec 18:20)
J3 r1 tell · history · superseded by J8 r1
```

- **`subject`** belongs to the job. The last one written counts. Capitals and spaces at the ends make no difference.
- **`tell`** belongs to one result. The last one written counts. In a `tell` line, what follows the word is shown on the card.

| `tell` | On the card | Until |
|---|---|---|
| `decide` | Needs you | it is answered |
| `blocked` | Needs you: only the person can unblock it | it is answered |
| `issue` | Needs you: a significant problem | it is read, and answered if `needs you` asks something |
| `ready` | Ready to try | it is read, and answered if `needs you` asks something |
| `history` | In the card's history only. Never unread, and needs no `reported` line | |
| none, or another word | Needs you if `needs you` asks something. Else "Not sorted yet" | it is read, and answered if it asks something |

- **An answer** is a `decision` line after the result. `J3 decision · …` answers every result of J3 above it, and
  `J3 r2 decision · …` only that one. An answered result goes to history. Nothing is marked read by that.
- **Still open after an answer?** Write `J3 r1 tell · decide · P2 is still open`. A `tell` line after the answer opens it again.
- **A newer result never closes an older question.** The card shows both.
- **In progress** is a job with a `dispatched`, `queued` or `planned` line and nothing after it that ends it: a result,
  `no result`, `closed` or `cancelled`.

## In the dashboard file

Beside what `README.md` describes:

```json
{
  "views": [{ "name": "Nettle Rally" }, { "name": "Hivemind" }],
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
| `views` | The projects the panel can show, one at a time. The first opens, and gets every subject without a `view` and every job nobody has sorted |
| `subjects` | The cards, by name. `about`: a few words beside the name. `also`: other names for it in the log. `view`: the project it belongs to. `open`: links for the whole subject |
| `subject` in a job | The card it is on. It has to be one of `subjects` |
| `tell` in a job | **By revision**, one of the five words, then ` · ` and the words for the card if the log's are hard to read. It never counts for a later revision, so what is new always shows |

**The log wins:** a `subject` or `tell` in the log counts, whatever this file says. A job in neither is a card by itself in the
first view, and stays unread until it is read. Nothing is hidden because nobody sorted it.
