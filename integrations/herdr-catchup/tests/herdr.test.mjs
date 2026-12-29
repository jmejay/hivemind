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

import { Engine, MOD, install, walk } from "./engine.mjs";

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
    "text nobody vouches for": { said: ask(project([...posted("J1 r1", "\u202eevil\u0007 **x** <b>y</b> \u{1f469}\u200d\u{1f4bb} e\u0301", "z".repeat(5000))]).root) },
  };
  // What the dashboard's helper would say for that project, with everything a result can have.
  const all = { kind: "Car model", decided: {}, open: [{ id: "0123456789ab", label: "Compare 2 with 1" }, { id: "0123456789ac", label: "Report" }],
    launch: [{ id: "0123456789ad", label: "drive all four builds" }], reveal: "j2-lamps", gone: ["Old page: gallery/old.html is not there."] };
  const declared = (root, jobs, more = {}) => ({ ok: true, project: root, controller: "t7p", problems: [], jobs, ...more });
  Object.assign(states, {
    "a dashboard, as it opens": { said: ask(three.root), declared: declared(three.root, { J2: all }) },
    "a dashboard with results open, being saved, refused and read, and something to say": { said: ask(three.root), menu: true,
      declared: declared(three.root, { J2: all, J3: { ...all, open: [], launch: [], reveal: null, decided: { r1: "yes" } } }, { problems: ["J9: “opens” is not known here."] }),
      opened: ["J1 r1", "J2 r1", "J3 r1", "J4 r1"], rows: [{ state: "saving" }, { note: "The log is busy." }, { state: "read" }],
      notes: { "J1 r1": { text: "Copied “About J1 r1:”.", bad: false }, "J2 r1": { text: "It could not be opened.", bad: true } } },
    "a dashboard without a usable file": { said: ask(three.root), declared: { ok: false, why: "nettle.json is not there." }, opened: ["J2 r1"] },
    "a dashboard with nothing unread": { said: ask(project([]).root), declared: { ok: false, why: "nettle.json is not there." } },
  });
  for (const [name, state] of Object.entries(states)) {
    test(`it draws the same as in the click tests: ${name}`, async () => {
      const real = check(state), stand = await drawn(state);
      assert.deepEqual(real, stand);
      assert.ok(real.buttons.every((b) => b.works && b.stops));
    });
  }

  for (const dashboard of [false, true]) test(`the longest list, of long texts, ${dashboard ? "all of it open in a dashboard, " : ""}is not stopped by Herdr, which stops a drawing after about 50 ms`, () => {
    const long = (key) => posted(key, "w".repeat(500), "n".repeat(500)).map((line) => line.replace("docs/a.png", "s".repeat(500)));
    const keys = (from) => Array.from({ length: 60 }, (_, i) => `J${from + i} r1`);
    const said = ask(project([...keys(1).flatMap(long), ...keys(100).map((key) => long(key)[0]), ...keys(200).map((key) => `${key.slice(0, -3)} closed · t9a`)]).root);
    const jobs = Object.fromEntries(said.unread.map((item) => [item.job, all]));
    const state = dashboard ? { said, declared: declared(said.project.root, jobs), opened: said.unread.map((item) => `${item.job} ${item.rev}`) } : { said };
    for (let tries = 1; ; tries++) {
      try { return check(state); }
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

  test("it has everything the dashboard asks Herdr for", () => {
    // The states above press nothing, so a function that Herdr does not have would only show when somebody presses.
    const said = execFileSync("herdr-app", ["check", asking(["run", "focused", "terminals", "agents", "exec", "appHome"], ["write_to_clipboard", "read_from_clipboard", "focus_handle", "sleep", "spawn", "notify"])],
      { encoding: "utf8", env: { PATH: process.env.PATH, HOME: scratch, TMPDIR: scratch, HERDR_APP_HOME: join(scratch, "asking") } });
    assert.match(said, /check passed/);
  });
});
