// The panel in Herdr's own engine: `node --test integrations/herdr-catchup/tests/herdr.test.mjs`. Needs `herdr-app` on the path.
// `herdr-app check` loads a mod for real and builds its native controls without showing a window. It does not click, and it
// does not wait for programs, so each state is set by hand here and the click tests are in panel.test.mjs. The app's home is
// a throwaway folder: nothing is installed and the person's Herdr is not touched.

import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, describe, test } from "node:test";

import { Engine, MOD, cardId, install, walk } from "./engine.mjs";

const missing = spawnSync("herdr-app", ["--version"]).error ? "herdr-app is not installed" : false;
const now = new Date();
const LOG = `worker-log-${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}.md`;
const scratch = realpathSync(mkdtempSync(join(tmpdir(), "hm-herdr-")));
after(() => rmSync(scratch, { recursive: true, force: true }));
let made = 0;

const posted = (key, what = `what ${key} did`, needs = "nothing") =>
  [`${key} result · stage: branch · what: ${what} · see: docs/a.png · needs you: ${needs} · next: join it`, `${key} reported · 28 Dec`];

function project(lines, extra = {}) {
  const root = join(scratch, `p${++made}`, "nettle");
  mkdirSync(root, { recursive: true });
  for (const [name, text] of Object.entries({ [LOG]: lines.map((line) => `${line}\n`).join(""), ...extra })) writeFileSync(join(root, name), text);
  return { root, log: join(root, LOG) };
}
function ask(root) {
  const done = spawnSync("python3", ["-I", "-X", "utf8", join(MOD, "catchup.py"), "list", "--project", root], { encoding: "utf8" });
  return JSON.parse(done.stdout);
}

/** What subjects.py says about a project, with this dashboard file. */
function cards(root, file) {
  const path = join(root, "..", "nettle.json");
  if (file) writeFileSync(path, JSON.stringify({ project: root, controller: "t7p", places: {}, jobs: {}, ...file }));
  return JSON.parse(spawnSync("python3", ["-I", "-X", "utf8", join(MOD, "subjects.py"), "show", "--project", root, "--file", path], { encoding: "utf8" }).stdout);
}

/** What Herdr's engine built for a state: its pieces of text, and its buttons. */
function check(state) {
  const home = join(scratch, `h${++made}`), folder = join(home, "mods", "hm-catchup");
  install(folder, state);
  const said = execFileSync("herdr-app", ["check", folder, "--print-spec"], { encoding: "utf8", env: { PATH: process.env.PATH, HOME: scratch, TMPDIR: scratch, HERDR_APP_HOME: home } });
  assert.match(said, /check passed/);
  const plain = (text) => JSON.parse(`"${text.replace(/\\u\{([0-9a-f]+)\}/g, (_, hex) => String.fromCodePoint(parseInt(hex, 16)).replace(/["\\]/g, "\\$&")).replace(/\\'/g, "'")}"`);
  return {
    texts: [...said.matchAll(/^ *text "(.*)"$/gm)].map((m) => plain(m[1])),
    buttons: [...said.matchAll(/^ *Button "([^"]+)" (.*)$/gm)].map((m) => ({ id: m[1], off: m[2].includes(":disabled[Bool(true)]"),
      name: plain(m[2].match(/:accessibility_label\[Str\("((?:[^"\\]|\\.)*)"\)\]/)[1]), works: m[2].includes(":on_click(fn)"), stops: m[2].includes(":on_mouse_down_left(fn)") })),
  };
}

/** A mod that fails to open unless Herdr has these functions, and its contexts those. */
function asking(names, onContext) {
  const folder = join(scratch, "asking", "mods", "asking");
  mkdirSync(folder, { recursive: true });
  writeFileSync(join(folder, "mod.json"), readFileSync(join(MOD, "mod.json")));
  writeFileSync(join(folder, "main.js"), `import { View, div } from "gpui-kit";
import * as herdr from "herdr";
export default class extends View {
  init(_props, cx) {
    for (const name of ${JSON.stringify(names)}) if (typeof herdr[name] !== "function") throw new Error("no " + name);
    for (const name of ${JSON.stringify(onContext)}) if (typeof cx[name] !== "function") throw new Error("no cx." + name);
  }
  render() { return div(); }
}
`);
  return folder;
}

/** The same state in the stand-in engine the click tests use. */
async function drawn(state) {
  const engine = await new Engine({ state, checking: true }).open();
  const found = {
    texts: walk(engine.tree).flatMap((el) => el.kids.filter((kid) => typeof kid === "string")),
    buttons: engine.buttons.map((b) => ({ id: b.props.id, off: b.props.disabled === true, name: b.props.accessibility_label, works: !!b.props.on_click, stops: !!b.props.on_mouse_down })),
  };
  engine.close();
  return found;
}

describe("in Herdr's own engine", { skip: missing }, () => {
  const three = project([...posted("J1 r1"), ...posted("J2 r1", "a \"quoted\" \\ thing", "D6, which track"), ...posted("J3 r1"), posted("J4 r1")[0], "J5 closed · t9a"]);
  const states = {
    "before the first answer": {},
    "a refusal, with the button to choose a folder": { said: { ok: false, why: "No run log for nettle." } },
    "results unread, saving, refused, read, pending and missing, with the menu open": { said: ask(three.root), menu: true,
      rows: [{ state: "saving" }, { note: "The log is busy." }, { state: "read" }] },
    "nothing unread": { said: ask(project([]).root) },
    "nothing can be marked": { said: ask(project(posted("J1 r1"), { "worker-log-old.md": "J9 closed · t9a\n" }).root) },
    "one result cannot be marked": { said: ask(project([...posted("J1 r1"), posted("J1 r1", "other words")[0], ...posted("J2 r1")]).root) },
    "more results than are drawn": { said: ask(project(Array.from({ length: 60 }, (_, i) => posted(`J${i + 1} r1`)).flat()).root) },
    "a block of its own, which can be folded": { said: ask(three.root), size: { weight: 1 } },
    "folded to its line": { said: ask(three.root), size: { px: 32 } },
    "folded to its line, with a refusal": { said: { ok: false, why: "No run log for nettle." }, size: { px: 32 } },
    "folded to its line, before the first answer": { size: { px: 32 } },
    "text nobody vouches for": { said: ask(project([...posted("J1 r1", "\u202eevil\u0007 **x** <b>y</b> \u{1f469}\u200d\u{1f4bb} e\u0301", "z".repeat(5000))]).root) },
  };
  // The dashboard of a project with a card in every part of the list, and with everything a card can have.
  const all = { kind: "Car model", decided: {}, open: [{ id: "0123456789ab", label: "Compare 2 with 1" }, { id: "0123456789ac", label: "Report" }],
    launch: [{ id: "0123456789ad", label: "drive all four builds" }], reveal: "j2-lamps", gone: ["Old page: gallery/old.html is not there."], subject: null, tell: {} };
  const links = { open: [{ id: "0123456789ae", label: "Gallery" }], gone: ["Old gallery: gallery/older.html is not there."] };
  const rally = project([...posted("J1 r1", "the \"lamps\" match", "D1, which"), ...posted("J2 r1"), ...posted("J3 r1"), ...posted("J3 r2"), posted("J4 r1")[0], ...posted("J5 r1"), ...posted("J6 r1"), ...posted("J11 r1"),
    "J3 r1 decision · the long one", "J1 r1 tell · decide · Approve the lamps", "J7 dispatched · j7-wet-road (t7)", "J8 closed · t8"]).root;
  const file = { views: [{ name: "Rally" }, { name: "Tools" }], subjects: { Nettle: { about: "Small rally car", also: ["Thornback"] }, Gorse: { about: "provisional name" }, Panel: { view: "Tools" } },
    jobs: { J1: { subject: "Nettle" }, J2: { subject: "Nettle", tell: { r1: "ready" } }, J3: { subject: "Nettle", tell: { r1: "history · older" } }, J4: { subject: "Gorse", tell: { r1: "ready · Drive it" } },
      J5: { subject: "Panel", tell: { r1: "issue" } }, J11: { subject: "Sloe", tell: { r1: "history" } } } };
  file.subjects.Sloe = {};
  const full = () => {
    const said = cards(rally, file);
    for (const job of ["J1", "J2", "J3"]) said.declared.jobs[job] = { ...all, subject: "Nettle" };
    Object.assign(said.declared.subjects.Nettle, links);
    said.declared.problems.push("J9: “opens” is not known here.");
    return said;
  };
  const nettle = cardId("Nettle"), answer = full().cards.flatMap((card) => card.past).find((item) => item.kind === "answer").at;
  const newer = full(), read = Object.fromEntries(newer.cards[0].items.map((item) => [`${item.job} ${item.rev}`, item.asks ? "read" : "settled"]));
  newer.cards[0].items = [{ ...newer.cards[0].items[0], job: "J20" }, ...newer.cards[0].items];
  Object.assign(states, {
    "a dashboard, as it opens": { said: full(), dash: {} },
    "a dashboard with everything folded out, and something to say": { said: full(), menu: true, dash: {
      opened: ["J1-r1", "J2-r1", "J3-r1", "J3-r2", "J4-r1", "J6-r1", `answer-${answer}`, `past-${nettle}`, "work", "past", `past-${cardId("Sloe")}`, "J11-r1"],
      notes: { [nettle]: { text: "The log is busy.", bad: true }, "J1-r1": { text: "It could not be opened.", bad: true }, "J2-r1": { text: "Copied “About J2 r1:”.", bad: false } } } },
    "a dashboard with a card being marked, one that was marked, and something new that waits": { said: full(), dash: { saving: [nettle], states: { "J2 r1": "read", "J4 r1": "settled" }, next: newer } },
    "a dashboard with a card that was marked and still waits for an answer": { said: full(), dash: { states: read, notes: { [nettle]: { text: "Marked as read. J1 r1 stays here until you answer it.", bad: false, brief: true } } } },
    "a dashboard folded to its line": { said: full(), dash: {}, size: { px: 32 } },
    "a dashboard in which somebody searches": { said: full(), dash: { opened: ["past", "found-J3-r1", "found-J1-r1"], query: "older" } },
    "a dashboard in which nothing is found": { said: full(), dash: { opened: ["past"], query: "bonnet" } },
    "the other project of a dashboard": { said: full(), dash: { tab: 1 } },
    "a dashboard without a usable file": { said: cards(three.root), dash: { opened: ["J2-r1"] } },
    "a dashboard with nothing open": { said: cards(project([]).root), dash: {} },
    "a dashboard in which nothing can be marked": { said: cards(project(posted("J1 r1"), { "worker-log-old.md": "J9 closed · t9a\n" }).root), dash: {} },
    "a dashboard of text nobody vouches for": { said: cards(project([...posted("J1 r1", "\u202eevil\u0007 **x** <b>y</b> \u{1f469}\u200d\u{1f4bb} e\u0301", "z".repeat(5000)), `J1 subject · ${"n".repeat(300)}`,
      `J2 dispatched · ${"d".repeat(3000)}`]).root), dash: { opened: ["J1-r1", "work"] } },
  });
  // A view with a log of its own: the same job number in both logs, and a card with results from both.
  const both = (extra = {}, text) => {
    const tools = project([...posted("J1 r1", "the guide has pictures"), ...posted("J5 r1", "it shows both logs", "D4, which"), "J1 subject · Guide", "J5 subject · Panel", "J7 dispatched · j7-text (t9)", "J8 closed · t8"], extra);
    const own = join(tools.root, "..", "tools.json");
    writeFileSync(own, text ?? JSON.stringify({ project: tools.root, places: {}, jobs: { J1: { kind: "Text" }, J2: { subject: "Nowhere" } }, subjects: { PANEL: { about: "its colours" } } }));
    return cards(rally, { ...file, views: [{ name: "Rally" }, { name: "Tools", file: own }] });
  };
  Object.assign(states, {
    "a view with a log of its own too, with everything folded out": { said: both(), menu: true, dash: { tab: 1, opened: ["J5-r1", "1-J5-r1", "1-J1-r1", "work"] } },
    "a view with a log of its own in which nothing can be marked": { said: both({ "worker-log-old.md": "J9 closed · t9a\n" }), dash: { tab: 1 } },
    "a view with a log of its own that cannot be shown": { said: both({}, "{"), dash: { tab: 1 } },
  });
  for (const [name, state] of Object.entries(states)) {
    test(`it draws the same as in the click tests: ${name}`, async () => {
      const real = check(state), stand = await drawn(state);
      assert.deepEqual(real, stand);
      assert.ok(real.buttons.every((b) => b.works && b.stops));
    });
  }

  const long = (key) => posted(key, "w".repeat(500), "n".repeat(500)).map((line) => line.replace("docs/a.png", "s".repeat(500)));
  const keys = (from) => Array.from({ length: 60 }, (_, i) => `J${from + i} r1`);
  const lines = [...keys(1).flatMap(long), ...keys(100).map((key) => long(key)[0]), ...keys(200).map((key) => `${key.slice(0, -3)} closed · t9a`)];
  const everything = (jobs) => {
    const said = cards(project(lines).root, { jobs });
    for (const { items, past } of said.cards) for (const { job } of [...items, ...past]) said.declared.jobs[job] = { ...all, gone: [], tell: {} };
    return said;
  };
  const ids = (said, before = "") => said.cards.flatMap((card) => [...card.items, ...card.past]).map((item) => `${before}${item.job}-${item.rev}`);
  const one = Object.fromEntries(keys(1).map((key) => [key.slice(0, -3), { subject: "Nettle", tell: { r1: "history" } }]));
  const longest = {
    "the longest list": () => ({ said: ask(project(lines).root) }),
    "the longest list of cards, with every result folded out": () => { const said = everything({}); return { said, dash: { opened: ids(said) } }; },
    "the longest history of one card, with every result folded out": () => {
      const said = everything({ ...one, ...Object.fromEntries(keys(100).map((key) => [key.slice(0, -3), { subject: "Nettle", tell: { r1: "history" } }])) });
      return { said, dash: { opened: ["past", `past-${cardId("Nettle")}`, ...ids(said)] } };
    },
    "the longest search, with every result folded out": () => { const said = everything({}); return { said, dash: { query: "w", opened: ["past", ...ids(said, "found-")] } }; },
  };
  for (const [name, state] of Object.entries(longest)) test(`${name}, of long texts, is not stopped by Herdr, which stops a drawing after about 50 ms`, () => {
    const made = state();
    for (let tries = 1; ; tries++) {
      try { return assert.ok(check(made).texts.length > 150); }
      catch (error) { if (tries === 5) throw error; }  // the computer may be busy with something else
    }
  });

  test("the button's action, run there, writes the one line to the log", async () => {
    const { root, log } = project([...posted("J15 r1"), ...posted("J15 r2")]);
    const before = readFileSync(log, "utf8");
    check({ said: ask(root), press: "J15 r1" });
    for (let tries = 0; tries < 600 && readFileSync(log, "utf8") === before; tries++) await new Promise((resolve) => setTimeout(resolve, 50));
    assert.match(readFileSync(log, "utf8").slice(before.length), /^J15 r1 read · "I read it" \(the person, \d{1,2} [A-Z][a-z]{2} \d\d:\d\d via Herdr panel\)\n$/);
    assert.deepEqual(ask(root).unread.map((item) => `${item.job} ${item.rev}`), ["J15 r2"]);
  });

  test("it has everything the panel asks Herdr for when something is pressed", () => {
    // The states above press nothing, so a function that Herdr does not have would only show when somebody presses.
    const said = execFileSync("herdr-app", ["check", asking(["run", "focused", "terminals", "agents", "exec", "appHome", "layout", "shared", "setShared"], ["write_to_clipboard", "read_from_clipboard", "focus_handle", "sleep", "spawn", "notify"])],
      { encoding: "utf8", env: { PATH: process.env.PATH, HOME: scratch, TMPDIR: scratch, HERDR_APP_HOME: join(scratch, "asking") } });
    assert.match(said, /check passed/);
  });
});
