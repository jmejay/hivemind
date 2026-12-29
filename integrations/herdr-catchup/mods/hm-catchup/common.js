// What both drawings of the Catch Up panel share: how text from a log is shown, and how the two helpers are asked.

import { appHome, exec } from "herdr";

const SAFE = /^[ -~]*$/;       // most texts, and quicker to see than to clean
const HIDDEN = /[\p{Cc}\p{Cf}\p{Zl}\p{Zp}]/gu;
const MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");

export const keyOf = (item) => `${item.job} ${item.rev}`;
export const baseName = (path) => path.slice(path.lastIndexOf("/") + 1);

// Log text is data. It is only ever drawn as plain text, with a mark where a character would not show, and not endlessly.
// This runs for every text at every drawing, and Herdr draws whenever any terminal changes, so it has to be quick.
export function plain(text, most = 400) {
  const cut = text.length > most;
  const kept = cut ? text.slice(0, most).replace(/[\ud800-\udbff]$/, "") : text;  // not through the middle of a character
  const clean = SAFE.test(kept) ? kept : kept.replaceAll("\t", " ").replace(HIDDEN, (c) => (c === "\u200d" ? c : "\ufffd"));
  return cut ? `${clean}… (cut short here, not in the log)` : clean;
}

export function day(log) {
  const [, month, date] = log.match(/-(\d\d)-(\d\d)\.md$/) ?? [];
  return month ? `${Number(date)} ${MONTHS[month - 1]}` : "";
}

export const summary = (item, most) => plain(item.what || item.line.replace(/^J\d+ r\d+ result\s*(· )?/, ""), most) || "No summary written down";
export const needsNothing = (text) => /^(nothing|none|no)\.?$/i.test(text);

// Arguments go to the program as they are, with no shell in between, and none of them is text from a log.
export async function helper(script, args) {
  try {
    const done = await exec("python3", ["-I", "-X", "utf8", `${appHome()}/mods/hm-catchup/${script}`, ...args]);
    try {
      return JSON.parse(done.stdout);
    } catch {
      throw new Error(done.stderr.trim().split("\n").at(-1) || `it ended with code ${done.code}`);
    }
  } catch (error) {
    return { ok: false, why: `Catch Up's helper gave no answer: ${error?.message ?? error}` };
  }
}
