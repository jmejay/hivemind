# Catch Up: what finished, in a Herdr panel

A panel for the Herdr window that lists what your project's workers finished and you have not read yet, with
an **I read it** button for each result. It shows what the catch-up command in the guide prints
([`agent.md`](../../agent.md), section 7.9), from the same dated run logs. There is no second list.

![The panel as it opens, and with results marked, being saved and refused](tests/pictures/pass-2-list.jpg)

*Drawn from what Herdr's own engine built, on a made-up project. It is not a screenshot of Herdr.*

- **Unread** was posted to you, and you have not read it, answered it or talked it through. Only these have a button.
- **Pending** is finished, but the root has not posted it to you yet.
- **No result written** is a job that ended without a result line. Ask the root about it.

Each result shows the job and revision, the stage, what you can now do or see, the proof, what it needs from
you and the next step. The panel shows up to 50 results, unread ones first, and counts them all. The rest come
up as you mark these read. Opening, refreshing, scrolling or changing project never marks anything.

## What a press does

It adds one line to the end of the newest dated log, and nothing else:

    J15 r1 read · "I read it" (the person, 28 Dec 23:50 via Herdr panel)

- It counts for that job and that revision. Later ones stay unread.
- **It approves nothing.** Decisions and things to try stay open until you answer the root.
- The result stays where it is, marked "✓ Read", until the pointer leaves the panel. A double click can't hit
  the next one.
- There is no undo. If you pressed by mistake, take the line out of the log and the result is unread again.
- A result you read comes back if the root writes news about it, such as a fault that was found since. **New** says what.

When anything is uncertain, nothing is marked and the panel says why. That is the case when:

- what the log says about the result has changed since it was drawn, or its line is there twice with different words
- it is not clear which log comes last: one has no date in its name, or a date after today
- the project keeps logs in two places
- the newest log is a link, is not plain text, may not be changed, or stays locked for 3 seconds
- the line is not in the log afterwards, because an editor saved an older copy over it

## Install

Needs Herdr's app (made with 0.1.20), `git` and Python 3.9 or later as `python3`. The repository's
`install.py` does not install this. From the top of the repository, check a copy first, because the check
adds files to the folder it looks at:

```sh
home=$(mktemp -d) && mkdir "$home/mods" && cp -R integrations/herdr-catchup/mods/hm-catchup "$home/mods/"
HERDR_APP_HOME="$home" herdr-app check "$home/mods/hm-catchup"
```

It must end with `check passed`. Then copy the mod into place:

```sh
cp -R integrations/herdr-catchup/mods/hm-catchup ~/.config/herdr-app/mods/
```

Nothing shows yet. "Catch Up: open" in the command palette opens it over the window. Copy it again to update
it: Herdr reloads it by itself.

### Try it on a made-up project

A press in your own project is your word in its log, so try the button somewhere else first. This makes a
project with two unread results. It stops if the folder is already there.

```sh
mkdir ~/catch-up-trial && cat > ~/catch-up-trial/worker-log-$(date +%F).md <<'LOG'
J1 r1 result · stage: branch · what: a made-up result to press · see: this folder · needs you: nothing · next: look at the log
J1 r1 reported · today
J2 r1 result · stage: branch · what: another one, to leave alone · see: this folder · needs you: D1, a made-up decision · next: nothing
J2 r1 reported · today
LOG
```

Press the project's name in the panel, choose that folder, then press **I read it** on J1 r1. The log gets one
more line and J2 r1 stays unread. When you are done, choose "Follow the terminal" in the same place and throw
the folder away.

### Keep it in the window

Add this block to a column of your own layout in `~/.config/herdr-app/layouts/`. Herdr replaces its own
layouts at every start, so make a copy first if you use one of those ("Duplicate layout" in the palette).

```json
{ "id": "hm-catchup", "type": "block", "size": { "weight": 1 }, "min": 32, "content": { "mod": "hm-catchup" } }
```

- **Hide** in the header folds the panel to one line of 32 px, and the other panels in the column get the height. The
  line says how much is in it. Press it anywhere and the panel is back at the size it had, also after a restart.
  "Catch Up: hide or show" in the palette does the same. Hiding marks nothing and writes nothing to a log.
- **Where there is no Hide:** in a dialog, in a row or a stack, and where two blocks show the same project, because
  a panel then can't tell which block is its own.
- **Sharing a column with another panel:** it changes only its own size and needs nothing from the others. With
  `weight` 1 it takes the height they leave, so a panel above that folds to a 32 px bar gives it the rest. When both
  are folded, both lines stay, one under the other.
- **Width:** made for about 400 px. It still works at 280, where a long project name is cut short (point at it
  to see the whole folder).
- **Order:** copy the mod before you add the block. To take it out, remove the block before the folder.

![Hide in the header and the line it leaves, and what a card says after a tick](tests/pictures/pass-6-folded.jpg)

*Drawn from what Herdr's own engine built, on a made-up project. It is not a screenshot of Herdr.*

## Which project it shows

The first of these that applies:

1. The folder named in the layout: `"content": { "mod": "hm-catchup", "props": { "project": "~/games/nettle" } }`.
   Give the whole path, or one that starts with `~`.
2. The folder you chose in the panel. Press the project's name to choose one, or to follow the terminal again.
3. The project of the terminal you are in. In a worktree that is the main checkout, because the worktree's own
   copy of a log goes out of date. If that project has no log, it is the project of the terminal that started
   this one, so a worker in another repository still leads to its root's log.

Logs are looked for in the project's folder and in its `docs/runs`. The panel only reads logs on this computer.

## A dashboard for one project

![The dashboard as it opens, and with a result, a history and the work folded out](tests/pictures/pass-6-cards.jpg)

*Drawn from what Herdr's own engine built, on a made-up project. It is not a screenshot of Herdr.*

You follow a car, the sound or a release, and not twenty jobs. A dashboard shows **one card for each subject**, with everything
about it that is still open for you, the newest first. The block in your layout names a dashboard file for that. The file says
which jobs belong to a subject, and which pages, reports and folders to a job. Only that block changes: without a file, the panel
is as described above.

```json
"content": { "mod": "hm-catchup", "props": { "project": "~/games/nettle", "dashboard": "catchup/nettle.json" } }
```

The path counts from Herdr's folder, `~/.config/herdr-app`. A whole path, or one that starts with `~`, works too. Keep the
file there and not in this repository: it holds the places on your computer.

| Part of the list | What is in it |
|---|---|
| **Needs you** | A question you have not answered, something only you can unblock, or a significant problem |
| **Ready to try** | Something new to drive, look at or listen to |
| **Not sorted yet** | Results that nobody has said anything about. They stay until you read them |
| **In progress** | The jobs at work. One line until you press it |
| **History** | All the rest: what you read, answered or talked through, reviews, checks and older versions. One line until you press it. Its search looks through every result of the project, also the open ones |

- **✓ on a card** marks what the card shows as read. It adds the same line as "I read it" for each unread result on it, all of them
  or none, with the same refusals. Nothing else marks a result: not opening it, and none of the buttons.
- **You see that it worked.** Where the ✓ was the card says "✓ Read", and below it which questions still wait for you.
- **It approves nothing.** A question stays on its card, as "✓ read, still open", until your answer is in the log.
- **What is new comes back.** It puts its card on top of that part of the list, unread. While you are at the list nothing on it
  moves: the header says "2 new, press ↻", and they are there when you leave. ✓ counts only for what you were shown.
- **Press a result** for all of it, and again to close it. **History** on a card has its older results and your answers.
- **Several projects** in one file have a tab each. The first one is shown at every start. One of them can have a log of its own, such
  as the tools you work with: [its results join those that were in this log](SUBJECTS.md#a-view-with-a-log-of-its-own).

[SUBJECTS.md](SUBJECTS.md) says which line in the log or the file puts a result where.

| Button | What it does |
|---|---|
| The solid one | Opens the most important thing the file declares for the result: a page, picture, film or folder in its usual app, a report in a new Herdr tab |
| Those with a frame | The same for a page of the whole subject, like **Gallery**, and for the other things of a result once you pressed it |
| **Launch: …** | Starts a launcher that somebody reviewed, in a new Herdr tab. It is only there while everything is as it was reviewed |
| **Discuss** | Goes to the controller's terminal and leaves `About Nettle (J3 r2, J14 r1): ` in its prompt. You finish it and send it |
| **Reveal in Finder** | Shows the job's folder. It is there once you pressed the result |

Discuss goes by way of the clipboard, so it replaces what you had copied. If the controller is gone, is at work on another
project, waits for an answer of its own or does not come to the front, the words are only copied and the panel says why. Herdr
can't tell whether a message is half written there. If one is, the words are added to it.

### The dashboard file

```json
{
  "project": "~/games/nettle",
  "controller": "t7p",
  "places": { "gallery": "~/games/gallery", "jobs": "~/games/worktrees" },
  "worktrees": "jobs",
  "views": [{ "name": "Nettle Rally" }, { "name": "Tools" }],
  "subjects": {
    "Nettle": { "about": "small rally car", "open": [{ "label": "Gallery", "path": "gallery/nettle/index.html" }] },
    "Stage editor": { "view": "Tools" }
  },
  "jobs": {
    "J3": {
      "subject": "Nettle",
      "kind": "Car model",
      "open": [
        { "label": "Compare 2 with 1", "path": "gallery/lamps/2--vs-1.html" },
        { "label": "Report", "path": "jobs/j3-lamps/docs/report.md" }
      ],
      "decided": { "r1": "the long nose" }
    }
  }
}
```

`places` gives folders a name, and every path starts with one. `controller` is the terminal for Discuss. `worktrees` names the
place with a folder per job, like `j3-lamps`: a job with just one gets "Reveal in Finder" without an entry. An entry for `J3`
counts for all its revisions. One for `J3 r2` counts for that revision only, and then nothing of `J3` does but its `subject` and
`tell`. [SUBJECTS.md](SUBJECTS.md) describes `views`, `subjects`, and `subject` and `tell` in a job. The file works without them:
the log alone then says what belongs together, and a job without a subject has a card by itself.

| In an entry | |
|---|---|
| `kind` | A few words beside the job, like `Car model`, `Concept art`, `Track`, `Playable trial` or `Report` |
| `open` | What there is to look at, the most important one first. A path that leads out of its place, or to something that would run, is not opened |
| `reveal` | What "Reveal in Finder" shows, if it is not the job's folder |
| `decided` | What you answered, by revision, where the log has no decision line. It does not count for later revisions |
| `launch` | See below |

**For the root, or the project's coordinator (guide, section 7.17), with every new result:** say in the log which subject it is
about and what it is for, and add the job to this file before you post the result, with what the person should look at first. Then
check both. Neither command opens or writes anything:

```sh
python3 integrations/herdr-catchup/mods/hm-catchup/subjects.py words --file ~/.config/herdr-app/catchup/nettle.json --project ~/games/nettle
python3 integrations/herdr-catchup/mods/hm-catchup/dashboard.py show --file ~/.config/herdr-app/catchup/nettle.json
```

The first prints the cards as the person sees them, and at the end what nobody has sorted and what is wrong with the file. In the
second, `gone` says what is not offered and why. The panel reads the file again when the log changes, when something is folded out
and on ↻. If the file can't be read, every result is still there and can be marked.

### Launch

```json
"launch": [{ "label": "drive all four builds", "run": "jobs/j14-turbo/art/turbo.sh", "with": ["stock"],
             "commit": "<git rev-parse HEAD>", "sha256": "<shasum -a 256 art/turbo.sh>", "uses": ["art", "game"] }]
```

Only for a script that somebody has read from top to bottom, with everything it uses committed. `with` is what it is started with.
`uses` names the files and folders of its repository that it uses, so that notes beside them may change. Without `uses`, nothing in
the repository may. The button goes away, and the reason is shown, as soon as the script, the commit or one of those files is
another one. The same is checked again in the tab, just before it starts. Whoever changes the launcher reviews it again and
writes down the new commit and hash.

## By keyboard

A click never takes the keyboard from your terminal. To use the keys instead, choose "Catch Up: use the
keyboard" in the palette, or give `hm-catchup.focus` a key in `keys.json`. The arrows and Tab move, Enter
presses, and Escape goes back to the terminal. In a dashboard the arrows go from result to result, and Tab to every button and the
search.

## What it runs, reads and writes

- **Runs** `python3` with [`catchup.py`](mods/hm-catchup/catchup.py), which runs `git worktree list`. Both are
  started directly, without a shell, and no text from a log is ever part of a command.
- **Reads** the `worker-log-*.md` files. Their text is drawn as plain text. A character that would not show, or
  would turn the text around, is replaced by a visible mark, and a very long part is cut short and says so.
- **Writes** the one line above, and the folder you chose, in Herdr's own storage. It uses no network.
- **With a dashboard file** it also runs [`subjects.py`](mods/hm-catchup/subjects.py), which puts the log and that file together, and
  [`dashboard.py`](mods/hm-catchup/dashboard.py), which reads the file and looks whether things are there. For a launcher it asks
  `git` whether anything changed, and git writes nothing for that. A press runs `open`, or `glow` or `less` in a new tab for a
  report, or the launcher. What is opened never comes from a log, which only gives the job and the revision: what it says under
  "See" is text to read. Discuss also uses the subject's name, if it has nothing in it but letters, digits and simple signs.
- **It draws only so much.** Herdr stops a drawing that takes about 50 ms, and buttons cost the most. A dashboard therefore stops at
  about 80 buttons and at 40 more in the history, and says how much is left. The search finds what is not drawn.

It keeps up by watching the folder of each log. Where Herdr can't watch one, the panel looks every 30 seconds.

**For the root:** a read line with `via Herdr panel` in it is the person's own press. Treat it like "read J15 r1".
Never write one or press the button yourself: use the made-up project to try it. Add to the log with `>>`, or with
`coordinator log`, which waits while the panel writes. If you write the whole file again at the same moment as a
press, the press can be lost: the panel then shows that result as unread again.

## Tests

None of them opens a window or touches an installed Herdr. Every log they write to is made for the test.

```sh
python3 integrations/herdr-catchup/tests/test_catchup.py         # the lines, against the guide's own command
python3 integrations/herdr-catchup/tests/test_dashboard.py       # what may be opened and started, and what not
python3 integrations/herdr-catchup/tests/test_subjects.py        # which card a result is on, and that none is lost
node --test integrations/herdr-catchup/tests/panel.test.mjs      # pressing the buttons, in a stand-in for Herdr's engine
node --test integrations/herdr-catchup/tests/dashboard.test.mjs  # the same for the dashboard
node --test integrations/herdr-catchup/tests/herdr.test.mjs      # the same drawing in Herdr's own engine (needs herdr-app)
node integrations/herdr-catchup/tests/picture.mjs /tmp/catchup   # pictures like those above (needs a Mac and herdr-app)
```

`HM_GUIDE=<another agent.md>` before the first and the third runs them against that copy of the guide.

Compare a real project by hand: copy its logs somewhere, then run the guide's command and
`python3 integrations/herdr-catchup/mods/hm-catchup/catchup.py list --project <the copy>`. `list` only reads.
