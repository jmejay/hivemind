// Pictures of the panel without a window (macOS): `node integrations/herdr-catchup/tests/picture.mjs <folder> [theme] [run-log folder]`.
// They are close, and they are not screenshots of Herdr: `herdr-app check` builds the panel in Herdr's own engine and prints
// what it built, and Quick Look draws that as a web page with the same sizes and colors. Fonts and scrollbars differ.
// `theme` is the name of a theme in the person's Herdr folder, which is only read; without one, Herdr's default is used.

import { execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join, resolve } from "node:path";

import { MOD, install } from "./engine.mjs";

const out = resolve(process.argv[2]), theirs = process.argv[4] && resolve(process.argv[4]);
const chosen = process.argv[3] && JSON.parse(readFileSync(join(homedir(), ".config", "herdr-app", "themes", `${process.argv[3]}.json`), "utf8"));
const colors = chosen && { ...chosen.colors, background: chosen.background, foreground: chosen.foreground, ...Object.fromEntries(chosen.ansi.map((c, i) => [`ansi${i}`, c])) };
const scratch = realpathSync(mkdtempSync(join(tmpdir(), "hm-picture-")));
const now = new Date();
const LOG = `worker-log-${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}.md`;
let made = 0;

function ask(folder) {
  try { return JSON.parse(execFileSync("python3", ["-I", join(MOD, "catchup.py"), "list", "--project", folder], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] })); }
  catch (refused) { return JSON.parse(refused.stdout); }
}
function log(project, ...lines) {
  const folder = join(scratch, `p${++made}`, project);
  mkdirSync(folder, { recursive: true });
  writeFileSync(join(folder, LOG), lines.map((line) => `${line}\n`).join(""));
  return folder;
}

/** What Herdr's engine built for a state, as it prints it. A check always uses the default theme, so this copy brings its own. */
function spec(state) {
  const home = join(scratch, `h${++made}`), folder = join(home, "mods", "hm-catchup"), panel = join(folder, "panel.js");
  install(folder, state);
  if (colors) {
    writeFileSync(panel, `${readFileSync(panel, "utf8").replace(", theme,", ", theme as usual,")}\nconst theme = () => ({ ...usual(), ...${JSON.stringify(colors)} });\n`);
  }
  return execFileSync("herdr-app", ["check", folder, "--print-spec"], { encoding: "utf8", stdio: ["ignore", "pipe", "ignore"],
    env: { PATH: process.env.PATH, HOME: scratch, TMPDIR: scratch, HERDR_APP_HOME: home } });
}

const px = (v) => (typeof v === "number" ? `${v}px` : v);
const CSS = { flex: () => "display:flex", flex_1: () => "flex:1 1 0%", flex_none: () => "flex:none", flex_wrap: () => "flex-wrap:wrap", items_center: () => "align-items:center",
  items_start: () => "align-items:flex-start", justify_center: () => "justify-content:center", justify_start: () => "justify-content:flex-start",
  size_full: () => "width:100%;height:100%", relative: () => "position:relative", absolute: () => "position:absolute", inset_0: () => "inset:0",
  overflow_hidden: () => "overflow:hidden", overflow_y_scroll: () => "overflow:hidden", truncate: () => "overflow:hidden;white-space:nowrap;text-overflow:ellipsis",
  font_semibold: () => "font-weight:600", w: (v) => `width:${px(v)}`, h: (v) => `height:${px(v)}`, min_w: (v) => `min-width:${px(v)}`, min_h: (v) => `min-height:${px(v)}`,
  gap: (v) => `gap:${px(v)}`, px: (v) => `padding-left:${px(v)};padding-right:${px(v)}`, py: (v) => `padding-top:${px(v)};padding-bottom:${px(v)}`, pt: (v) => `padding-top:${px(v)}`,
  pb: (v) => `padding-bottom:${px(v)}`, bg: (v) => `background:${v}`, text_color: (v) => `color:${v}`, text_size: (v) => `font-size:${px(v)}`, line_height: (v) => `line-height:${v}`,
  rounded: (v) => `border-radius:${px(v)}`, border: (v) => `border-width:${px(v)}`, border_t: (v) => `border-top-width:${px(v)}`, border_b: (v) => `border-bottom-width:${px(v)}`,
  border_color: (v) => `border-color:${v}`, opacity: (v) => `opacity:${v}`, cursor_pointer: () => "" };
const escape = (text) => text.replace(/[&<>]/g, (c) => `&#${c.charCodeAt(0)};`);
const unquote = (text) => JSON.parse(`"${text.replace(/\\u\{([0-9a-f]+)\}/g, (_, hex) => `\\u${hex.padStart(4, "0")}`).replace(/\\'/g, "'")}"`);

function html(printed, focused) {
  const open = [], parts = [];
  for (const line of printed.split("\n")) {
    const [, indent, kind, rest] = line.match(/^( *)(v_flex|h_flex|div|Button|Scrollbar|text)\b(.*)$/) ?? [];
    if (!kind || (open.length === 0 && parts.length)) continue;
    while (open.length > indent.length / 2) parts.push(open.pop());
    if (kind === "text") { parts.push(escape(unquote(rest.trim().slice(1, -1)))); continue; }
    const css = [kind === "v_flex" ? "display:flex;flex-direction:column" : kind === "h_flex" ? "display:flex" : ""];
    const styles = (text) => {
      for (const [, name, word, number] of text.matchAll(/\.([a-z_0-9]+)(?:\[(?:Str\("([^"]*)"\)|Number\(([^)]*)\))\])?/g)) {
        if (!CSS[name]) throw new Error(`no picture for .${name}`);
        css.push(CSS[name](word ?? Number(number)));
      }
    };
    styles(rest.replace(/:[a-z_]+(\[(?:"(?:[^"\\]|\\.)*"|[^\]"])*\]|\((?:"(?:[^"\\]|\\.)*"|\([^)]*\)|[^()"])*\))/g, "").replace(/^ "[^"]*"/, ""));
    if (focused && rest.startsWith(` "${focused}"`)) styles(rest.match(/:focus\((.*?)\) :/)[1]);
    parts.push(`<div style="${css.filter(Boolean).join(";")}">`);
    open.push("</div>");
  }
  return parts.concat(open.reverse()).join("");
}

/** A square page: panels side by side, `width` and `height` in Herdr's own pixels. */
function picture(name, caption, panels, scale = 1) {
  const page = join(scratch, `${name}.html`);
  writeFileSync(page, `<!doctype html><meta charset="utf-8"><style>*{box-sizing:border-box;border:0 solid}body{margin:0;background:#000;font-family:Geist,-apple-system,sans-serif}
.gpui{line-height:1.618;overflow-wrap:anywhere;position:relative}</style>
<div style="zoom:${scale}"><div style="color:#b8b5c9;font-size:${11 / scale}px;padding:${8 / scale}px">${escape(caption)} Drawn by Quick Look from the elements Herdr built, not a screenshot of Herdr.</div>
<div style="display:flex;flex-wrap:wrap;gap:14px;padding:0 8px;align-items:flex-start">${panels.map(({ title, state, width = 402, height, focused }) =>
    `<div style="width:${width}px"><div style="color:#8a87a0;font-size:10px;padding:0 0 4px">${escape(title)} (${width} px wide)</div><div class="gpui" style="height:${height}px">${html(spec(state), focused)}</div></div>`).join("")}</div></div>`);
  execFileSync("qlmanage", ["-t", "-s", "2048", "-o", scratch, page], { stdio: "ignore", timeout: 60000 });
  mkdirSync(out, { recursive: true });
  execFileSync("sips", ["-Z", "1700", "-s", "format", "jpeg", "-s", "formatOptions", "60", `${page}.png`, "--out", join(out, `${name}.jpg`)], { stdio: "ignore" });
  console.log(join(out, `${name}.jpg`));
}

const lamps = log("nettle",
  "J3 r1 result · stage: branch (j3-lamps at 9f8e7d6, not merged) · what: the lamps match your sheet in dry weather · see: docs/audit/j3-lamps/03-front.png · needs you: P4, take it for a drive · next: the root joins it to main",
  "J3 r1 reported · 28 Dec 09:12",
  "J3 r2 result · stage: branch (j3-lamps at 1a2b3c4, not merged) · what: the lamps match in rain too, and the glow no longer spills on the bonnet · see: docs/audit/j3-lamps/05-rain.png · needs you: nothing · next: the root joins it to main",
  "J3 r2 reported · 28 Dec 11:40",
  "J5 r1 result · stage: finding · what: three of the four tyre sounds loop with a click · see: docs/audit/j5-sound.md · needs you: D6, record new ones or buy a set · next: waits for D6",
  "J5 r1 reported · 28 Dec 12:05",
  "J8 r1 result · stage: integrated, in main at 5d6e7f8 · what: the pause menu opens with the controller · see: docs/runs/handoff-j8.md · needs you: nothing · next: goes out with the next build",
  "J8 r1 reported · 28 Dec 13:20",
  "J9 r1 result · stage: branch (j9-wet at 77aa001) · what: tyre load is computed per wheel · see: docs/audit/j9.md · needs you: nothing · next: tune with it",
  "J11 closed · t9d removed");
const long = log("the-nettle-and-bramble-rally-game",
  "J128 r12 result · stage: built (local candidate 0.9.4-dev.128, not verified) · what: the wet road shines only where the rain has settled, and the ruts stay dark · "
  + "see: docs/audit/j128-wet-road-surface-and-ruts/comparison_sheet_final_v2.png · needs you: D41, whether the ruts should dry before the crown of the road does · next: join it to main once D41 is answered",
  "J128 r12 reported · 28 Dec 09:12", ...Array.from({ length: 119 }, (_, i) => [`J${i + 1} r1 result · what: x`, `J${i + 1} r1 reported · x`]).flat(), "J200 r1 result · what: x");
const said = ask(theirs ?? lamps);
try {
  if (theirs) picture("theirs", "A copy of a real run log.", [{ title: "As it opens", state: { said }, height: 980 }, { title: "Narrow", state: { said }, width: 300, height: 980 }]);
  else {
    picture("list", "Catch Up on a made-up project.", [
      { title: "As it opens", state: { said }, height: 960 },
      { title: "J3 r1 marked read, J3 r2 being saved, J5 r1 refused, J8 r1 with the keyboard", height: 960, focused: "read-J8-r1",
        state: { said, rows: [{ state: "read" }, { state: "saving" }, { note: "The log is busy: another program has it locked. Nothing was written, so try again." }] } }], 1.2);
    picture("states", "The other states.", [
      { title: "Choosing a project", state: { said: { ...said, project: { ...said.project, logs: "/projects/nettle/docs/runs" } }, menu: true }, height: 330 },
      { title: "The hard case: narrow, long names, a long path", state: { said: ask(long) }, width: 280, height: 330 },
      { title: "Nothing unread", state: { said: ask(log("nettle", "J9 r1 result · stage: branch · what: tyre load per wheel · see: docs/audit/j9.md · needs you: nothing · next: tune with it")) }, height: 230 },
      { title: "No run log", state: { said: { ok: false, why: "No run log for bramble: there is no worker-log-….md in /projects/bramble or in its docs/runs folder." } }, width: 280, height: 230 },
      { title: "Nothing can be marked", state: { said: { ...said, hold: "worker-log-old.md has no date in its name, so it is not certain which log comes last." } }, height: 230 },
      { title: "A terminal on another computer", state: { said: { ok: false, why: "That terminal is on shed. Catch Up only reads run logs on this computer." } }, width: 280, height: 230 }], 1.35);
  }
} finally { rmSync(scratch, { recursive: true, force: true }); }
