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

## How to read an example

The lines below show the format. **They are made up, and they are not evidence.** They describe one imagined task: they would move the choice for comparable tasks in that project and for nothing else.

    - **engine loop set for one car** · medium, reversible · audio-engineer · sonnet-high: Sonnet, high · gates: revs within 1%, loudness target, part-by-part table · retries 1 · **insufficient**: the lift-off rose after two tries (gate: nothing rises after a lift-off). *Evidence:* example only.
    - **engine loop set for one car** · medium, reversible · audio-engineer · opus-high: Opus, high · same gates · retries 0 · 50 min · **passed**: every gate at the first handoff. *Evidence:* example only.
    - **engine loop set for one car** · medium, reversible · audio-engineer · fable-max: Fable, max · same gates · retries 0 · **excessive**: opus-high passed the same gates on the same brief in a trial. *Evidence:* example only.
    - **engine loop set for one car** · medium, reversible · audio-engineer · fable-max: Fable, max · same gates · **no result**: usage limit reached before the handoff. *Evidence:* example only.

## Entries

None yet. Until there are, the role's usual launcher is the default (`routing.md`, section 5, step 4).
