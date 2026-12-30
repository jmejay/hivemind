# How the work went

Run `bin/coordinator stats` for the last seven local calendar days including today.
Use `stats today`, `stats week`, `stats all` or `stats YYYY-MM-DD`. To see several
days together, use `stats YYYY-MM-DD --until YYYY-MM-DD` (inclusive).
The first screen includes a row per project. Add `--project DIR` for just one,
`--details` for role and launcher tables, individual jobs, decision waits and token counts.

## What each number means

**Success comes from the person's judgement.** Count one job once, on its result day.
Use a dated personal decision about the latest result in the run log. A J decision,
a D or P answer naming a job, or a question linked to just that job can supply it.
An explicit acceptance on the first recorded round counts first time. An acceptance
after changes counts separately, with the number of rounds. An explicit rejection
counts as turned down. Divide first acceptances by all three judged groups together.
With no judgements the share is unknown. A later stage can have its own result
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
| Open now | Dispatched jobs with no ending or an outstanding partial result, excluding those closed or superseded. | Current log state even on a past day's report. A terminal can outlive the job. |
| Decisions asked | Distinct D decisions and P playtests by first ask date, shown separately. A repeated question counts once. Show time to a dated personal answer. Root settlements have their own count and contribute no personal wait. | An answer without a logged ask gives no start. Deferral is time waiting. A question logged may still be on its way to the person. |
| Coordinator turns | Requests received in identified coordinator sessions, including worker reports and notices. | A proxy for conversations. Queued messages can share a turn. Tool calls add none. |
| Sent to root | Messages delivered with the coordinator's hc sender tag in root sessions. Count a batch once. Flag questions for the person from decision, playtest, hold or explicit personal blocker evidence. | Missing sessions lose deliveries. A request that the root can settle does not establish a need for the person. |
| Your messages | User inputs in identified root sessions. Exclude hc envelopes, pasted records, control and system notices, tool replies and compaction summaries. | Estimate. Unmarked pasted prose can look typed. Replays are collapsed by message identity. A root serving several projects counts at its home project. |
| Corrections | One dated mark for a message correcting earlier work. The root writes `Correction · 14:03:27 · wrong look · sure`, or delegates it to the coordinator once. Kinds are `misread`, `wrong look`, `noise`, `slow` and `wrong fact`. | Count `unsure` separately. A new idea or change of mind does not count. Never infer a correction from keywords. Earlier marks from a manual reading are labelled ESTIMATE. |
| Tokens | Recorded usage by session role. Claude input, cache reads, cache creation and output once per response. Codex changes in cumulative totals, or the indexed total for single-day worker sessions. | Observed totals only. Missing sessions, missing usage and unknown roles leave gaps. These are tokens, not prices. |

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
