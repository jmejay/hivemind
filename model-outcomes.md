# Model outcomes: shared evidence for choosing a launcher

Reviewed outcomes that hold beyond one project. The root reads this, after the project's own outcomes, when it chooses a model and effort for a dispatch (`routing.md`, section 5). It is curated by hand, like the lessons: nothing is collected automatically and nothing is sent anywhere.

## Format

One entry for each outcome, newest first, under the kind of task it is about:

    - **<kind of task>** · <difficulty and risk> · <role> · <launcher: model and effort> · gates: <what it had to pass> · retries <n> · <time or cost, if known> · **<verdict>**: <the reason>. *Evidence:* project, date, job, and the commit or handoff that shows it.

The verdict is one of `passed`, `insufficient`, `excessive` or `no result`, exactly as `routing.md` defines them:

- `passed` says it met its gates, and nothing about what a simpler launcher would have done.
- `insufficient` is a failure of quality. Name the gate.
- `excessive` needs a simpler launcher that passed the same gates on a comparable task. Name it.
- `no result` is a usage limit, a refused permission, a tool or launch failure, a wrong model in the session or a wrong brief. Name the cause. It is kept so that nobody mistakes it for a verdict on the model.

Launcher names are the profile's. Write the model and effort out as well (`opus-high: Opus 5.6, high`), because a name means only what one person's profile says, and an alias moves to a newer model over time.

## Life of an entry

A root writes an outcome line in its run log at each reviewed handoff. One that holds beyond its project is proposed as a shared entry and added here by a worker sent for that, reviewed and installed again: the same steps as a shared lesson (section 10 of `agent.md`), and with a go. An entry is removed the same way when the model it names is gone or a later outcome contradicts it.

## Vehicle paint and UV detail

**The person's view.** The Gorse is the example to aim for. The person thinks GPT can do interesting UV detail such as rust and Claude cannot. See Banger Rally, `worker-log-2026-12-29.md`, D52 and the art decision widening D37.

**What could be traced, 29 December 2026.** Count one finish per design, however many passes or views. Five baked body finishes below, two linked to Codex with ImageGen and three with the agent unknown, plus one unfinished Claude job. A tool that made a flat picture and the agent that fitted it to a model are separate credits.

| Finish | Who made it | What shows and where to check |
|---|---|---|
| Gorse | Codex ImageGen made four views. No session record found for the UV code or exact GPT model. | Fine broken arch rust, low splash and a green line on ivory. The first painted shape was rejected as boxy. The rounded revision was approved. `2f0f6ae`, `docs/car-design.md`, `art/gorse/views/side.png`, `art/gorse/gorse_paint.py` |
| Kestrel, later Piranha | Codex session and built-in ImageGen recorded. Exact GPT model unknown. | Gold with chips along the sill. Early seal and bumper faults. Pass 21 approved. `e3f8757`, `docs/kestrel-tier2.md`, `art/kestrel/views/prompts.md`, `docs/pictures/kestrel/road/side.jpg` |
| Nettle | Image model, Vercel credit. The guide assigns Opus or Fable but no run confirms which agent. | Broad red panels, a fine line on black trim, little visible rust. A stray plate needed painting out. `e4910bc`, `art/nettle/views/sources.json` and `side.png`, `9f05583`, `docs/car-remodel-workflow.md` |
| Kicker study | Image tool named in the source record. Agent unknown. | Black, a thin red lower line, little visible wear. `26820a9`, `art/teasel/views/sources.json` and `side.png` |
| Thistle | Agent unknown. Local procedural paint. The failed image request returned nothing. | Pale blue-green with small scattered sill spots. `c5f4714`, `art/thistle/views/sources.json`, `docs/pictures/thistle/side-thistle-19.png` |
| Mantis, unfinished | J152 dispatched to Claude, `opus-high`. Exact running version unverified. | Teal. First rust reported too solid and orange. A brown patch behind the front wheel gets paler in later trials. `worker-log-2026-12-29.md`, J152, working `art/mantis/paint.py` and `art/mantis/.godot/p3/side.png` through `p6/side.png`. Base `c0f9d1b` holds the unpainted shape only. |

The Burdock badge (`5738f34`, `art/burdock/badge_material.py`) is lettering. J106 (Astra high, 29 December log) reused the Kestrel views and corrected a doubled arch edge (`bc75bfc`, `docs/review/j106/handoff.md`). Neither adds a body paint job.

**No comparable pair.** No finished Claude job with confirmed attribution here, and no proof that a particular GPT model painted the Gorse's rust itself. Different briefs, tools and review stages give no launcher verdict under `routing.md` section 5.

## How to read an example

The lines below show the format. **They are made up, and they are not evidence.** They describe one imagined task: they would move the choice for comparable tasks in that project and for nothing else.

    - **engine loop set for one car** · medium, reversible · audio-engineer · sonnet-high: Sonnet, high · gates: revs within 1%, loudness target, part-by-part table · retries 1 · **insufficient**: the lift-off rose after two tries (gate: nothing rises after a lift-off). *Evidence:* example only.
    - **engine loop set for one car** · medium, reversible · audio-engineer · opus-high: Opus, high · same gates · retries 0 · 50 min · **passed**: every gate at the first handoff. *Evidence:* example only.
    - **engine loop set for one car** · medium, reversible · audio-engineer · fable-max: Fable, max · same gates · retries 0 · **excessive**: opus-high passed the same gates on the same brief in a trial. *Evidence:* example only.
    - **engine loop set for one car** · medium, reversible · audio-engineer · fable-max: Fable, max · same gates · **no result**: usage limit reached before the handoff. *Evidence:* example only.

## Entries

None yet. Until there are, the kind of job decides (`routing.md`, section 5, step 4).
