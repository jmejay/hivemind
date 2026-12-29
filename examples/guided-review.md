# "What do I still have to decide?" (a worked example)

How a root takes the person through everything that waits, with the `guided-review` skill (`skills/guided-review/SKILL.md`, one folder up). The project and its jobs are made up. This project keeps its numbers in the run log. The conversation is shortened, and the lines and lists are complete.

## 1. The records

`docs/runs/worker-log-2026-12-28.md`:

```text
D1 asked · Music · which of the two tracks plays in the menu · from: J5 r1
D2 asked · Stages · the name of the second stage · from: J16
D2 waits · J16's three names
J5 r1 result · stage: branch (j5-music at 5e6f7a8, research only) · what: two menu tracks found that are free to use · see: docs/research/music.md · needs you: D1, which track · next: put the chosen one in on a branch · subject: Music · tell: decide
J5 r1 reported · 28 Dec 09:12
J5 r1 read · "read Music" (the person, 28 Dec 09:20)
J11 r1 result · stage: built (local candidate from 3e2d1c0) · what: the Nettle can be driven in rain with its new lamps · see: build/nettle-rain · needs you: drive the forest stage in rain · next: join the lamps to main if they read well · subject: Nettle · tell: ready
J11 r1 reported · 28 Dec 17:40
J13 handoff · commit 8a9b0c1 · docs/handoffs/j13-pause-menu.md
J13 r1 result · stage: branch (j13-pause-menu at 8a9b0c1) · what: the pause menu works with a gamepad · see: docs/pictures/menu/pause_2.png · needs you: nothing · next: join it to main · subject: Menus · tell: history
```

The end of `docs/handoffs/j13-pause-menu.md`:

```text
# J13 handoff

**Know**
1. The pause menu works with a gamepad.

**Play/test**
Nothing yet.

**Decide**
2. Should Quit ask first? It ends the run at once. I recommend yes.
3. Which track plays behind the pause menu? The one from the main menu would do.

**Pending/excluded**
4. The keyboard, which is another job.
```

## 2. What is open, and what was never written down

The person says: "What do I still have to decide?" The root runs the skill's script:

```sh
python3 ~/.local/share/hivemind/skills/guided-review/outstanding.py --logs docs/runs --handoffs docs/handoffs
```

It prints:

```text
NOT LISTED J13 handoff 2 [Menus] Should Quit ask first? It ends the run at once. I recommend yes. · Decide · J13 r1 logged as history · docs/handoffs/j13-pause-menu.md:10
NOT LISTED J13 handoff 3 [Menus] Which track plays behind the pause menu? The one from the main menu would do. · Decide · J13 r1 logged as history · docs/handoffs/j13-pause-menu.md:11
OPEN D1 [Music] which of the two tracks plays in the menu · from J5 r1 (read, not answered) · see: docs/research/music.md
NOT LISTED J11 r1 [Nettle] drive the forest stage in rain · posted, not read · see: build/nettle-rain · docs/runs/worker-log-2026-12-28.md:7
LATER D2 [Stages] the name of the second stage · from J16 (no result yet) · waits · J16's three names

1 open, 1 for later, 3 not in the list, 0 to check.
Read 1 log (2026-12-28) and 1 handoff.
```

Three questions had no number. J13's result was logged as history, so nobody would have heard of the two in its handoff. The root opens both records. One question is the same as D1. The other two get the next free numbers.

`docs/runs/worker-log-2026-12-29.md`:

```text
P1 asked · Nettle · drive the forest stage in rain · from: J11 r1
D3 asked · Menus · should Quit in the pause menu ask first · from: J13 handoff 2 · see: docs/pictures/menu/pause_2.png · recommend: yes
D1 also · from: J13 handoff 3
```

It prints now:

```text
OPEN D3 [Menus] should Quit in the pause menu ask first · from J13 handoff 2 · see: docs/pictures/menu/pause_2.png
OPEN D1 [Music] which of the two tracks plays in the menu · from J5 r1 (read, not answered), J13 handoff 3 · see: docs/research/music.md
OPEN P1 [Nettle] drive the forest stage in rain · from J11 r1 (posted, not read) · see: build/nettle-rain
LATER D2 [Stages] the name of the second stage · from J16 (no result yet) · waits · J16's three names

3 open, 1 for later, 0 not in the list, 0 to check.
Read 2 logs (2026-12-28 to 2026-12-29) and 1 handoff.
```

## 3. The whole list, once

> Two things to decide and one to try. One more waits for a job.
>
> **Know**
> - The pause menu works with a gamepad. It is on a branch, not in the game (J13).
> - J13 also asked which track plays behind the pause menu. I put that with D1.
>
> **Play/test**
> - **P1**, Nettle: drive the forest stage in rain (J11). Posted yesterday, not read yet.
>
> **Decide**
> - **D1**, Music: which of the two tracks plays in the menu (J5, J13). You read it yesterday and have not answered.
> - **D3**, Menus: should Quit in the pause menu ask first (J13).
>
> **Pending/excluded**
> - **D2**, Stages: the name of the second stage. J16 is still looking for three to choose from.

## 4. One question at a time

> **D1 · Music · Which of the two tracks?** 1 of 3. Asked by J5 and J13. You read it on 28 December and have not answered.
> - **What there is:** two tracks, both free to use. Clips and licences: `docs/research/music.md`.
> - **Choices:** the first, which is faster. The second, which has no drums. Or no music in the menu, as it is today.
> - **I recommend** the second, because the menu's own sounds stay clear over it.
> - **A yes covers** putting it in both menus, on a branch. **It does not cover** a release.

The person: "The second, but quieter."

`docs/runs/worker-log-2026-12-29.md`:

```text
D1 decided · "The second, but quieter." (the person, 29 Dec 10:15) · covers: the second track in both menus, on a branch · not: a release
J5 r1 decision · "The second, but quieter." (the person, 29 Dec 10:15)
```

> **P1 · Nettle · Drive it in rain.** 2 of 3. Asked by J11.
> - **Where to go:** open `build/nettle-rain`, then the forest stage, then Rain.
> - **What to try:** one run at your own speed, and one stop in the dark part to look at the lamps.
> - **What success feels like:** you find the corners by your own light, and nothing flickers.
> - **A yes covers** joining the lamps to main. **It does not cover** a release.

The person: "I saw the picture and the lamps look good. Skip the drive for now."

That is about a picture. Nobody has driven it, so P1 is not tried and the lamps are not joined.

`docs/runs/worker-log-2026-12-29.md`:

```text
P1 skipped · "I saw the picture and the lamps look good. Skip the drive for now." (the person, 29 Dec 10:20)
```

> **D3 · Menus · Should Quit ask first?** 3 of 3. Asked by J13, in its handoff.
> - **What there is:** Quit is beside Restart and ends the run at once: `docs/pictures/menu/pause_2.png`.
> - **Choices:** always ask, which is one more press each time. Ask only when a run would be lost. Or leave it as it is.
> - **I recommend** asking only when a run would be lost.
> - **A yes covers** the change on J13's branch. **It does not cover** joining that branch to main.

The person: "Not before I have tried that menu myself. Let's stop here."

`docs/runs/worker-log-2026-12-29.md`:

```text
D3 deferred · "Not before I have tried that menu myself. Let's stop here." (the person, 29 Dec 10:30) · back: when the person has tried the pause menu
Guided review · stopped 29 Dec 10:30 · decided D1 · skipped P1 · deferred D3 · next: P1
```

> **Decided:** D1, the second track, quieter. **Still open:** P1, the drive in rain. **For later:** D3, once you have tried the pause menu, and D2, once J16 is done.
>
> **I propose one job:** put the second track in both menus, quieter, on a branch. It starts when you say so.

The person: "Tomorrow."

So nothing is started.

## 5. The next day, in a new session

J16 finished in the night. `docs/runs/worker-log-2026-12-30.md`:

```text
J16 r1 result · stage: branch (j16-names at 4d5e6f7) · what: three names for the second stage, none used by another game · see: docs/research/stage-names.md · needs you: D2, which name · next: put it in the stage list · subject: Stages · tell: decide
```

This root was not there yesterday. The same command prints:

```text
LAST REVIEW docs/runs/worker-log-2026-12-29.md: Guided review · stopped 29 Dec 10:30 · decided D1 · skipped P1 · deferred D3 · next: P1
LATER D3 [Menus] should Quit in the pause menu ask first · from J13 handoff 2 · deferred · "Not before I have tried that menu myself. Let's stop here." (the person, 29 Dec 10:30) · back: when the person has tried the pause menu · see: docs/pictures/menu/pause_2.png
OPEN P1 [Nettle] drive the forest stage in rain · from J11 r1 (posted, not read) · skipped · "I saw the picture and the lamps look good. Skip the drive for now." (the person, 29 Dec 10:20) · see: build/nettle-rain
LATER D2 [Stages] the name of the second stage · from J16 r1 (not posted yet) · waits · J16's three names · see: docs/research/stage-names.md

1 open, 2 for later, 0 not in the list, 0 to check.
Read 3 logs (2026-12-28 to 2026-12-30) and 1 handoff.
```

What D2 waited for has come. The root posts J16's result, and then writes in `docs/runs/worker-log-2026-12-30.md`:

```text
J16 r1 reported · 30 Dec 09:05
D2 open · J16's three names are there
```

> Yesterday you chose the second track, quieter (D1). That job waits for your word. Two are open today: P1, which you skipped, and D2, the stage's name, now that J16 has three. D3 waits until you have tried the pause menu.

> **P1 · Nettle · Drive it in rain.** 1 of 2. Asked by J11. You skipped it yesterday, and said that the lamps look good in the picture.
> - **Where to go:** open `build/nettle-rain`, then the forest stage, then Rain.
> - **What to try:** one run at your own speed, and one stop in the dark part to look at the lamps.
> - **What success feels like:** you find the corners by your own light, and nothing flickers.
> - **A yes covers** joining the lamps to main. **It does not cover** a release.

The person: "Drove it twice, they read well."

The person: "And go back to D1."

`docs/runs/worker-log-2026-12-30.md`:

```text
P1 tried · "Drove it twice, they read well." (the person, 30 Dec 09:20) · covers: joining the lamps to main · not: a release
J11 r1 decision · "Drove it twice, they read well." (the person, 30 Dec 09:20)
D1 reopened · "And go back to D1." (the person, 30 Dec 09:20)
```

> **D1 · Music · Which of the two tracks?** 2 of 3. Asked by J5 and J13. On 29 December you said: "The second, but quieter." Nothing has been built on it.
> - **What there is:** the same two tracks: `docs/research/music.md`.
> - **Choices:** the second and quieter, as you said. The second as loud as it is. The first. Or no music in the menu.
> - **I recommend** the second as loud as it is, because the menu has a volume of its own.
> - **A yes covers** putting it in both menus, on a branch. **It does not cover** a release.

The person: "Fine, as loud as it is."

`docs/runs/worker-log-2026-12-30.md`:

```text
D1 decided · "Fine, as loud as it is." (the person, 30 Dec 09:25) · covers: the second track in both menus, on a branch, at its own loudness · not: a release
J5 r1 decision · "Fine, as loud as it is." (the person, 30 Dec 09:25)
```

It prints now:

```text
LAST REVIEW docs/runs/worker-log-2026-12-29.md: Guided review · stopped 29 Dec 10:30 · decided D1 · skipped P1 · deferred D3 · next: P1
LATER D3 [Menus] should Quit in the pause menu ask first · from J13 handoff 2 · deferred · "Not before I have tried that menu myself. Let's stop here." (the person, 29 Dec 10:30) · back: when the person has tried the pause menu · see: docs/pictures/menu/pause_2.png
OPEN D2 [Stages] the name of the second stage · from J16 r1 (posted, not read) · open · J16's three names are there · see: docs/research/stage-names.md

1 open, 1 for later, 0 not in the list, 0 to check.
Read 3 logs (2026-12-28 to 2026-12-30) and 1 handoff.
```

The last question is D2. Then the root closes the review with its line, and proposes the two jobs that the answers allow: the lamps to main, and the track in both menus.
