# How the work went

Run `bin/coordinator stats` for the last seven local calendar days including today.
Use `stats today`, `stats week`, `stats all` or `stats YYYY-MM-DD`. To see several
days together, use `stats YYYY-MM-DD --until YYYY-MM-DD` (inclusive).
The first screen includes a row per project. Add `--project DIR` for just one,
`--details` for role and launcher tables, individual jobs, decision waits and token counts.

## What each number means

**A job belongs to the span if its first dispatch or latest ending falls in it.**
Count each project and J number once. The total equals starts in the span plus
earlier starts with an ending in the span plus endings with no recorded start.
The outcomes include jobs without an ending in the span. For example, two starts and one result from an earlier start can yield three
completed jobs. Jobs open now are a separate snapshot across all dates.

**Success comes from the person's judgement.** Count only jobs marked done.
Use a dated personal decision about the latest result in the run log. A J decision,
a D or P answer naming a job, or a question linked to just that job can supply it.
An explicit acceptance on the first recorded round counts first time. An acceptance
after changes counts separately, with the number of rounds. An explicit rejection
counts as turned down. Divide first acceptances by all three judged groups together.
Show the number judged alongside all jobs done. Show a percentage from ten
judgements up, so a single judgement accounts for at most ten percentage points
at a fixed sample size. Even then a small or selective sample can mislead.
A later stage can have its own result
number even without changes. Round numbers are a proxy, so read this as an estimate.

Keep jobs with no personal verdict apart as never judged in the record.
A review pass, a root's settlement, a read, a choice between options, permission to
push and a replacement do not establish acceptance. Superseded results cannot earn
a success. A clear choice of a numbered design can be an approval. Ambiguous words
or an unclear link to a result leave the verdict unsure, listed by ID in `--details`.
An approval with notes stays under **changes asked** until a linked follow-up job
gets a personal verdict. Only an acceptance there moves the first job to **after
changes**. Each J still counts as its own job.

| Figure | Evidence and counting rule | Limits |
|---|---|---|
| Jobs started | First dispatch of a J number in a project's dated run logs. Group by worker role and launcher from dispatch or outcome. | A restart or a second pair of eyes on the same J adds no job. A terminal can carry several numbers. Missing assignments stay unknown. |
| Done, failed, dropped | Latest result per J, on the date of that result. A delivered result counts done. Explicit failure and abandonment count separately. | Partial or unclear endings stay separate. Closing a terminal, a handoff or an outcome alone cannot show delivery. A later correction can change a previous day's figures. |
| Time to result | From recorded go (authorisation, otherwise dispatch) to the first result. Median of timed pairs. Include jobs at four hours or more and explicit four-hour checks. | Times on the lines or matching writes in the root or coordinator session. Writes approximate the events. Date alone gives no elapsed minutes. A long gap can include a hold. |
| Jobs open now | Dispatched jobs with no ending or an outstanding partial result, excluding those closed or superseded. | Current log state even on a past day's report. A terminal can outlive the job. |
| Questions waiting | D and P questions first asked in the span that still await answers. | One job can prompt several questions. A question need not refer to any job. |
| Decisions asked | Distinct D decisions and P playtests by first ask date, shown separately. A repeated question counts once. Show time to a dated personal answer. Root settlements have their own count and contribute no personal wait. | An answer without a logged ask gives no start. Deferral is time waiting. A question logged may still be on its way to the person. |
| Coordinator turns | Requests received in identified coordinator sessions, including worker reports and notices. | A proxy for conversations. Queued messages can share a turn. Tool calls add none. |
| Sent to root | Messages delivered with the coordinator's hc sender tag in root sessions. Count a batch once. Flag questions for the person from decision, playtest, hold or explicit personal blocker evidence. | Missing sessions lose deliveries. A request that the root can settle does not establish a need for the person. |
| Your messages | Personal input history for identified roots. Exclude hc envelopes including nested pastes, launch briefs, control and system notices, accepted suggestions, tool replies and compaction summaries. Match by message ID where available, then by timestamp and text across continuations. | Estimate. Unmarked pasted prose can look typed. Replays with both time and identity changed can escape detection. A shared root counts at its home project. History entries without a matching transcript rely on the history alone. A long-running session can predate the first log. Direct messages in worker and coordinator sessions are outside this count. |
| Corrections | One dated mark for a message correcting earlier work. The root writes `Correction · 14:03:27 · wrong look · sure`, or delegates it to the coordinator once. Kinds are `misread`, `wrong look`, `noise`, `slow` and `wrong fact`. | Count `unsure` separately. A new idea or change of mind does not count. Never infer a correction from keywords. Earlier marks from a manual reading are labelled ESTIMATE. |
| Tokens | Fresh input, input written to cache, input read from cache and output by role. Claude reports these separately for each response. For Codex take changes in cumulative counters, subtract cached reads from input and count output once including reasoning. | Observed amounts only. Codex does not identify cache writes separately. Parts cover only records that report them. A worker with only a single-day indexed total contributes to the sum alone. A sum including cache reads counts repeated work. |

## Scope and privacy

Use the main checkout's dated `worker-log-YYYY-MM-DD.md` files. Ignore copies in
worktrees and loose files above them. The profile's `[settings]` names the folder
inside the home directory (`stats_projects`) and account suffix (`stats_account`).
For example, suffix `demo` selects only `.claude-demo` and `.codex-demo`. No suffix
means logs only. Session matching is restricted to those projects and identified
Hivemind roles in the personal Claude and Codex stores. The reader uses the personal
Claude history index and the read-only Codex thread index, checking hc senders and
logged worktrees before opening transcripts. A Claude project store may be shared.
Only its top-level link is allowed. Sessions absent from the personal index,
unrelated projects and links inside the store stay unseen. A missing source
means unknown. A count of zero describes only records actually observed.

No model call, network request or background collector. Only daily worker token
counts are cached under the user's temporary folder. A change of file identity,
size or modification time invalidates the entry. A cold read can take longer.
Message text is used in memory only. For a manual estimate use
`~/.local/state/hivemind/stats/<code>.tsv`, where the code is the six characters
after `coord-` in the project's coordinator name. Each line has just local ISO
timestamp, kind and certainty, separated by tabs. A logged mark takes precedence
for the same second. The report gives numbers
and record references without reproducing prompts, answers or work descriptions.
