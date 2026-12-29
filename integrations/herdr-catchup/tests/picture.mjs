// Pictures of the panel without a window (macOS): `node integrations/herdr-catchup/tests/picture.mjs <folder> [theme] [run-log folder] [dashboard file]`.
// They are close, and they are not screenshots of Herdr: `herdr-app check` builds the panel in Herdr's own engine and prints
// what it built, and Quick Look draws that as a web page with the same sizes and colors. Fonts and scrollbars differ.
// `theme` is the name of a theme in the person's Herdr folder, which is only read; without one, Herdr's default is used.

import { execFileSync, spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { chmodSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";

import { MOD, cardId, install } from "./engine.mjs";

const out = resolve(process.argv[2]), [theirs, map] = process.argv.slice(4).map((path) => resolve(path));
const chosen = process.argv[3] && JSON.parse(readFileSync(join(homedir(), ".config", "herdr-app", "themes", `${process.argv[3]}.json`), "utf8"));
const colors = chosen && { ...chosen.colors, background: chosen.background, foreground: chosen.foreground, ...Object.fromEntries(chosen.ansi.map((c, i) => [`ansi${i}`, c])) };
const scratch = realpathSync(mkdtempSync(join(tmpdir(), "hm-picture-")));
const now = new Date();
const LOG = `worker-log-${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}.md`;
const only = process.env.ONLY?.split(",");  // the names of the pictures to make, for a second look at one of them
let made = 0;

/** What a helper answers: catchup.py, or with a dashboard file subjects.py. */
function ask(folder, file) {
  const args = file ? [join(MOD, "subjects.py"), "show", "--file", file] : [join(MOD, "catchup.py"), "list"];
  try { return JSON.parse(execFileSync("python3", ["-I", ...args, "--project", folder], { encoding: "utf8", maxBuffer: 1 << 26, stdio: ["ignore", "pipe", "ignore"] })); }
  catch (refused) { return JSON.parse(refused.stdout); }
}
function log(project, ...lines) {
  const folder = join(scratch, `p${++made}`, project);
  mkdirSync(folder, { recursive: true });
  writeFileSync(join(folder, LOG), lines.map((line) => `${line}\n`).join(""));
  return folder;
}

/** The cards of a project with these jobs in its dashboard file. Everything that points to is made, except what has "gone" in its name. */
function declare(project, jobs, more = {}) {
  const folder = dirname(project), file = join(folder, "nettle.json");
  const made = (path, text = "x") => { mkdirSync(dirname(join(folder, path)), { recursive: true }); writeFileSync(join(folder, path), text); return join(folder, path); };
  for (const entry of [...Object.values(jobs), ...Object.values(more.subjects ?? {})]) {
    for (const { path } of entry.open ?? []) if (!path.includes("gone")) made(path);
    for (const one of entry.launch ?? []) {
      const script = made(one.run, "#!/bin/sh\necho the game would open now\n"), top = dirname(script);
      chmodSync(script, 0o755);
      const git = (...args) => execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@example.invalid", ...args], { cwd: top, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
      git("init", "-b", "main"); git("add", "."); git("commit", "-m", "start");
      Object.assign(one, { commit: git("rev-parse", "HEAD"), sha256: createHash("sha256").update(readFileSync(script)).digest("hex") });
    }
  }
  writeFileSync(file, JSON.stringify({ project, controller: "t7p", places: { gallery: join(folder, "gallery"), jobs: join(folder, "jobs") }, worktrees: "jobs", jobs, ...more }));
  return ask(project, file);
}

/** What Herdr's engine built for a state, as it prints it. A check always uses the default theme, so this copy brings its own. */
function spec(state) {
  const home = join(scratch, `h${++made}`), folder = join(home, "mods", "hm-catchup"), panel = join(folder, "panel.js");
  install(folder, state);
  if (colors) {
    writeFileSync(panel, `${readFileSync(panel, "utf8").replace(", theme,", ", theme as usual,")}\nconst theme = () => ({ ...usual(), ...${JSON.stringify(colors)} });\n`);
  }
  for (let tries = 1; ; tries++) {
    const { status, stdout, stderr } = spawnSync("herdr-app", ["check", folder, "--print-spec"], { encoding: "utf8", maxBuffer: 1 << 26,
      env: { PATH: process.env.PATH, HOME: scratch, TMPDIR: scratch, HERDR_APP_HOME: home } });
    if (status === 0) return stdout;
    console.error(`herdr-app check, try ${tries}: ${stderr}`);  // such as a drawing stopped on a busy computer
    if (tries === 5) throw new Error("Herdr did not draw it");
  }
}

const px = (v) => (typeof v === "number" ? `${v}px` : v);
const CSS = { flex: () => "display:flex", flex_1: () => "flex:1 1 0%", flex_none: () => "flex:none", flex_wrap: () => "flex-wrap:wrap", items_center: () => "align-items:center",
  items_start: () => "align-items:flex-start", justify_center: () => "justify-content:center", justify_start: () => "justify-content:flex-start",
  size_full: () => "width:100%;height:100%", relative: () => "position:relative", absolute: () => "position:absolute", inset_0: () => "inset:0",
  overflow_hidden: () => "overflow:hidden", truncate: () => "overflow:hidden;white-space:nowrap;text-overflow:ellipsis",
  font_semibold: () => "font-weight:600", w: (v) => `width:${px(v)}`, h: (v) => `height:${px(v)}`, min_w: (v) => `min-width:${px(v)}`, min_h: (v) => `min-height:${px(v)}`,
  gap: (v) => `gap:${px(v)}`, w_full: () => "width:100%", max_w_full: () => "max-width:100%", pl: (v) => `padding-left:${px(v)}`, pr: (v) => `padding-right:${px(v)}`, px: (v) => `padding-left:${px(v)};padding-right:${px(v)}`, py: (v) => `padding-top:${px(v)};padding-bottom:${px(v)}`, pt: (v) => `padding-top:${px(v)}`,
  pb: (v) => `padding-bottom:${px(v)}`, bg: (v) => `background:${v}`, text_color: (v) => `color:${v}`, text_size: (v) => `font-size:${px(v)}`, line_height: (v) => `line-height:${v}`,
  rounded: (v) => `border-radius:${px(v)}`, border: (v) => `border-width:${px(v)}`, border_t: (v) => `border-top-width:${px(v)}`, border_b: (v) => `border-bottom-width:${px(v)}`,
  border_color: (v) => `border-color:${v}`, opacity: (v) => `opacity:${v}`, cursor_pointer: () => "" };
let searched = "";  // what stands in the text field, which Herdr does not print
const escape = (text) => text.replace(/[&<>]/g, (c) => `&#${c.charCodeAt(0)};`);
const unquote = (text) => JSON.parse(`"${text.replace(/\\u\{([0-9a-f]+)\}/g, (_, hex) => `\\u${hex.padStart(4, "0")}`).replace(/\\'/g, "'")}"`);

/** The page for what Herdr printed. `from` is how far down its list is scrolled. */
function html(printed, { focused, hovered, from = 0 }) {
  const open = [], parts = [];
  for (const line of printed.split("\n")) {
    const [, indent, kind, rest] = line.match(/^( *)(v_flex|h_flex|div|Button|Scrollbar|Input|text)\b(.*)$/) ?? [];
    if (!kind || (open.length === 0 && parts.length)) continue;
    while (open.length > indent.length / 2) parts.push(open.pop());
    if (kind === "text") { parts.push(escape(unquote(rest.trim().slice(1, -1)))); continue; }
    const css = [kind === "v_flex" ? "display:flex;flex-direction:column" : kind === "h_flex" ? "display:flex" : kind === "Input" ? "display:flex;align-items:center" : ""];
    const styles = (text) => {
      for (const [, name, word, number] of text.matchAll(/\.([a-z_0-9]+)(?:\[(?:Str\("([^"]*)"\)|Number\(([^)]*)\))\])?/g)) {
        if (!CSS[name]) throw new Error(`no picture for .${name}`);
        css.push(CSS[name](word ?? Number(number)));
      }
    };
    styles(rest.replace(/:[a-z_]+(\[(?:"(?:[^"\\]|\\.)*"|[^\]"])*\]|\((?:"(?:[^"\\]|\\.)*"|\([^)]*\)|[^()"])*\))/g, "").replace(/^ "[^"]*"/, ""));
    if (focused && rest.startsWith(` "${focused}"`)) styles(rest.match(/:focus\((.*?)\) :/)[1]);
    if (hovered && rest.startsWith(` "${hovered}"`)) styles(rest.match(/:hover\((.*?)\) /)[1]);
    const scrolls = rest.includes(" :overflow_y_scroll[");
    if (scrolls) css.push("overflow:hidden");
    parts.push(`<div style="${css.filter(Boolean).join(";")}">`);
    if (kind === "Input") parts.push(searched ? escape(searched) : '<span style="opacity:.55">Search every result</span>');
    if (from && scrolls) parts.push(`<div style="flex:none;margin-top:${-from}px"></div>`);
    open.push("</div>");
  }
  return parts.concat(open.reverse()).join("");
}

/** A square page: panels side by side, `width` and `height` in Herdr's own pixels. `share` of it is kept, from the top. */
function picture(name, caption, panels, scale = 1, share = 1) {
  if (only && !only.includes(name)) return;
  const page = join(scratch, `${name}.html`);
  writeFileSync(page, `<!doctype html><meta charset="utf-8"><style>*{box-sizing:border-box;border:0 solid}body{margin:0;background:#000;font-family:Geist,-apple-system,sans-serif}
.gpui{line-height:1.618;overflow-wrap:anywhere;position:relative}</style>
<div style="zoom:${scale}"><div style="color:#b8b5c9;font-size:${11 / scale}px;padding:${8 / scale}px">${escape(caption)} Drawn by Quick Look from the elements Herdr built, not a screenshot of Herdr.</div>
<div style="display:flex;flex-wrap:wrap;gap:14px;padding:0 8px;align-items:flex-start">${panels.map(({ title, state, width = 402, height, ...look }) => {
    searched = state.dash?.query ?? "";
    return `<div style="width:${width}px"><div style="color:#8a87a0;font-size:10px;padding:0 0 4px">${escape(title)} (${width} px wide)</div><div class="gpui" style="height:${height}px">${html(spec(state), look)}</div></div>`;
  }).join("")}</div></div>`);
  execFileSync("qlmanage", ["-t", "-s", "2048", "-o", scratch, page], { stdio: "ignore", timeout: 60000 });
  mkdirSync(out, { recursive: true });
  // One pixel down, because sips takes an offset of 0 0 for the middle of the picture.
  if (share < 1) execFileSync("sips", ["-c", `${Math.round(2048 * share)}`, "2048", "--cropOffset", "1", "0", `${page}.png`], { stdio: "ignore" });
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
const said = ask(lamps);
try {
  if (map) {
    const real = ask(theirs, map);
    picture("theirs", "A copy of a real run log and its dashboard file.", [{ title: "As it opens", state: { said: real, dash: {} }, width: 340, height: 980 },
      { title: "The end of the list, folded out", state: { said: real, dash: { opened: ["work", "past"] } }, width: 340, height: 980, from: 740 },
      { title: "The second project", state: { said: real, dash: { tab: 1, opened: ["work", "past"] } }, width: 340, height: 980 }], 0.95);
  } else if (theirs) picture("theirs", "A copy of a real run log.", [{ title: "As it opens", state: { said: ask(theirs) }, height: 980 }, { title: "Narrow", state: { said: ask(theirs) }, width: 300, height: 980 }]);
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

    // The dashboard, on a project like the one above: a card in every part of the list.
    const line = (key, what, needs, { see = "docs/audit/03-front.png", stage = "branch (not merged)", next = "the root joins it to main", on, tell } = {}) =>
      `${key} result · stage: ${stage} · what: ${what} · see: ${see} · needs you: ${needs} · next: ${next}${on ? ` · subject: ${on}` : ""}${tell ? ` · tell: ${tell}` : ""}`;
    const post = (key, ...more) => [line(key, ...more), `${key} reported · 28 Dec 13:20`];
    const rally = log("nettle",
      ...post("J3 r1", "the lamps match your sheet in dry weather", "P4, take it for a drive", { on: "Nettle", tell: "ready" }), 'J3 r1 decision · "fine as driven, go on to the rain" (the person, 28 Dec 10:02)',
      ...post("J4 r1", "a reviewer who saw neither name took it for a small rally car of 1974", "nothing", { stage: "blind review", on: "Nettle", tell: "history" }),
      ...post("J5 r1", "three of the four tyre sounds loop with a click", "D6, record new ones or buy a set", { stage: "finding", see: "docs/audit/j5-sound.md", next: "waits for D6", on: "Sound", tell: "decide" }),
      ...post("J6 r1", "the first shape, with the long nose", "D2, the nose", { on: "Bramble", tell: "history" }), "J6 r1 tell · history · superseded by J12 r1",
      ...post("J12 r1", "the nose is 40 mm shorter and the arches are flat now", "D9, the shape", { on: "Bramble", tell: "decide" }), "J12 r1 tell · decide · Approve the shape",
      ...post("J14 r1", "four turbo builds to compare in the game itself, two with a longer top gear", "KT11, drive all four and say which one", { on: "Nettle", see: "docs/research/turbo.md", next: "the chosen one goes into the car file" }),
      "J14 r1 tell · decide · Choose one of the four engines", ...post("J3 r2", "the lamps match in rain too, and the glow no longer spills on the bonnet", "nothing", { on: "Nettle", tell: "ready" }),
      ...post("J8 r1", "the pause menu opens with the controller", "nothing", { stage: "integrated, in main at 5d6e7f8", next: "goes out with the next build", on: "Release 0.9.4", tell: "ready" }), "J8 r1 tell · ready · Try the pause menu with the controller",
      ...post("J9 r1", "tyre load is computed per wheel", "nothing", { on: "Handling", tell: "history" }), ...post("J15 r1", "the panel groups results by subject", "the rollout", { on: "Panel", tell: "decide" }),
      "J16 dispatched · j16-gorse-shape (t4d) · x", "J16 subject · Gorse", "J17 queued · after J16", "J17 subject · Nettle", "J18 dispatched · j18-wet-road (t5a) · x");
    const more = { views: [{ name: "Nettle Rally" }, { name: "Tools" }], subjects: { Nettle: { about: "small rally car", open: [{ label: "Gallery", path: "gallery/nettle.html" }] },
      Bramble: { about: "provisional name", open: [{ label: "Gallery", path: "gallery/bramble.html" }] }, Panel: { view: "Tools" } } };
    const jobs = {
      J3: { kind: "Car model", open: [{ label: "Compare rain with dry", path: "gallery/lamps/2--vs-1.html" }, { label: "Turn it round", path: "jobs/viewer/lamps.html" }, { label: "Before", path: "gallery/lamps/gone.html" }], reveal: "jobs" },
      J5: { kind: "Research", open: [{ label: "Report", path: "jobs/j5-sound/docs/sound.md" }] }, J6: { kind: "Car model", open: [{ label: "Turn it round", path: "jobs/viewer/bramble.html" }] },
      J12: { kind: "Car model", open: [{ label: "Compare 2 with 1", path: "gallery/bramble/2--vs-1.html" }, { label: "Turn it round", path: "jobs/viewer/bramble-2.html" }] },
      J14: { kind: "Playable trial", open: [{ label: "Report", path: "jobs/j14-turbo/docs/turbo.md" }], launch: [{ label: "drive all four builds", run: "jobs/j14-trial/turbo.sh", with: ["stock"] }] } };
    const drawn = declare(rally, jobs, more), board = () => structuredClone(drawn), [nettle, bramble, sound] = ["Nettle", "Bramble", "Sound"].map(cardId);
    const wide = { width: 340 }, hide = { size: { weight: 1 } }, folded = { size: { px: 32 } }, newer = board();
    newer.cards[0].items.push({ ...newer.cards[0].items[0], job: "J20" });
    newer.cards.find((card) => card.name === "Sound").items[0].state = "read";
    picture("cards", "The dashboard on a made-up project.", [
      { ...wide, title: "As it opens, the pointer on the tick of Nettle", state: { said: board(), ...hide, dash: {} }, height: 800, hovered: `read-${nettle}` },
      { ...wide, title: "A result, a history and the work folded out", state: { said: board(), ...hide, dash: { opened: ["J14-r1", `past-${nettle}`, "work"] } }, height: 800 }], 1.25);
    // The second project with a log of its own, in which the numbers go on.
    const tools = log("tools", ...post("J19 r1", "the panel shows the log of the tools beside this one", "nothing", { on: "Panel", tell: "ready" }), "J19 r1 tell · ready · See both logs in one place",
      ...post("J20 r1", "the guide has a page about reviews", "D12, one page or two", { on: "Guide", tell: "decide" }), "J21 dispatched · j21-map (t6b) · x", "J21 subject · Guide"), own = join(dirname(tools), "tools.json");
    writeFileSync(own, JSON.stringify({ project: tools, places: {}, jobs: {}, subjects: { Guide: { about: "how we work" } } }));
    const beside = (file = own) => declare(rally, {}, { ...more, views: [{ name: "Nettle Rally" }, { name: "Tools", file }] });
    const spoiled = structuredClone(beside());
    Object.assign(spoiled.others[0], { hold: "worker-log-old.md has no date in its name, so it is not certain which log comes last." });
    const shown = beside();
    shown.project.logs = "/games/nettle/docs/runs";
    shown.others[0].project.logs = "/games/tools";
    picture("logs", "A project with a log of its own.", [
      { ...wide, title: "One card for the panel, with a result from each log", state: { said: beside(), ...hide, dash: { tab: 1, opened: ["1-J19-r1", "work"] } }, height: 520 },
      { ...wide, title: "The menu says where both are", state: { said: shown, ...hide, menu: true, dash: { tab: 1 } }, height: 520 },
      { ...wide, title: "One of them can't be written to", state: { said: spoiled, ...hide, dash: { tab: 1 } }, height: 520 },
      { ...wide, title: "Its file is not there", state: { said: beside("/games/tools.json"), ...hide, dash: { tab: 1 } }, height: 520 }], 1.2);
    const states = Object.fromEntries(drawn.cards.find((card) => card.name === "Nettle").items.map((item) => [`${item.job} ${item.rev}`, item.asks ? "read" : "settled"]));
    const stay = Object.keys(states).filter((key) => states[key] === "read");
    const later = board(), card = later.cards.find((card) => card.name === "Nettle"), news = card.items.filter((item) => !item.asks);  // what the next look at the log says
    Object.assign(card, { items: card.items.filter((item) => item.asks), past: [...news.map((item) => ({ ...item, state: "past" })), ...card.past] });
    picture("folded", "Hide and Show, and what a tick says.", [
      { ...wide, title: "Hide in the header, the pointer on it. Nettle was just ticked", hovered: "fold", height: 520,
        state: { said: board(), ...hide, dash: { states, notes: { [nettle]: { text: `Marked as read. ${stay.join(" and ")} ${stay.length > 1 ? "stay here until you answer them" : "stays here until you answer it"}.`, bad: false, brief: true } } } } },
      { ...wide, title: "The same card later, also after a restart", height: 520, state: { said: later, ...hide, dash: { states } } },
      { ...wide, title: "Folded", height: 32, state: { said: board(), ...folded, dash: {} } },
      { ...wide, title: "Folded, the pointer on it", height: 32, hovered: "fold", state: { said: board(), ...folded, dash: {} } },
      { ...wide, title: "Folded, with the keyboard on it", height: 32, focused: "fold", state: { said: board(), ...folded, dash: {} } },
      { ...wide, title: "Folded, without a dashboard file", height: 32, state: { said, ...folded } },
      { width: 240, title: "The hard case: long names", height: 32, state: { said: ask(long), ...folded } },
      { width: 240, title: "No run log", height: 32, state: { said: { ok: false, why: "No run log for bramble: there is no worker-log-….md in /projects/bramble or in its docs/runs folder." }, ...folded } }], 1.25);
    picture("cards-end", "The end of the list, and what a press does.", [
      { ...wide, title: "A search, with one result open", state: { said: board(), dash: { opened: ["past", "found-J6-r1"], query: "nose" } }, height: 800, from: 420 },
      { ...wide, title: "Nettle being marked, Bramble refused, Sound read, one new", height: 800, focused: "show-J5-r1",
        state: { said: board(), dash: { saving: [nettle], notes: { [bramble]: { text: "The log is busy: another program has it locked. Nothing was written, so try again.", bad: true }, [sound]: { text: "“About Sound (J5 r1):” is in t7p's prompt. It is not sent.", bad: false } },
          next: newer } } }], 1.25);
    const hard = declare(long, { J128: { subject: "The wet road and everything that is in it", tell: { r12: "decide" }, open: [{ label: "Compare the final comparison sheet with the one before", path: "gallery/a.html" }, { label: "Turn it round", path: "gallery/b.html" }],
      launch: [{ label: "drive the long way round the whole island", run: "jobs/j128-wet/try.sh" }] } }, { subjects: { "The wet road and everything that is in it": { about: "surface, ruts and rain", open: [{ label: "Gallery", path: "gallery/c.html" }] } } });
    const none = log("nettle", line("J9 r1", "tyre load per wheel", "nothing", { tell: "history" }));
    picture("cards-states", "The dashboard, other states.", [
      { title: "The hard case: narrow, with long names, and jobs nobody sorted", width: 280, height: 560, state: { said: hard, dash: { opened: ["J128-r12"] } } },
      { title: "The same, wide", width: 520, height: 560, state: { said: hard, dash: { opened: ["J128-r12"] } } },
      { title: "Without a usable file", width: 340, height: 300, state: { said: ask(rally, join(scratch, "nowhere.json")), dash: {} } },
      { title: "Nothing open", width: 340, height: 300, state: { said: ask(none, join(scratch, "nowhere.json")), dash: { opened: ["past"] } } }], 1.15);
  }
} finally { rmSync(scratch, { recursive: true, force: true }); }
