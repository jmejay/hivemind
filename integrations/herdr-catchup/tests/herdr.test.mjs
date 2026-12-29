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
  for (const [name, state] of Object.entries(states)) {
    test(`it draws the same as in the click tests: ${name}`, async () => {
      const real = check(state), stand = await drawn(state);
      assert.deepEqual(real, stand);
      assert.ok(real.buttons.every((b) => b.works && b.stops));
    });
  }

  test("the longest list, of long texts, is drawn well within the 50 ms after which Herdr stops a drawing", () => {
    const long = (key) => posted(key, "w".repeat(500), "n".repeat(500)).map((line) => line.replace("docs/a.png", "s".repeat(500)));
    const keys = (from) => Array.from({ length: 60 }, (_, i) => `J${from + i} r1`);
    const said = ask(project([...keys(1).flatMap(long), ...keys(100).map((key) => long(key)[0]), ...keys(200).map((key) => `${key.slice(0, -3)} closed · t9a`)]).root);
    for (let tries = 1; ; tries++) {
      try { return check({ said, times: 2 }); }  // twice over in one go
      catch (error) { if (tries === 3) throw error; }  // the computer may be busy with something else
    }
  });

  test("the button's action, run there, writes the one line to the log", async () => {
    const { root, log } = project([...posted("J15 r1"), ...posted("J15 r2")]);
    const before = readFileSync(log, "utf8");
    check({ said: ask(root), press: "J15 r1" });
    for (let tries = 0; tries < 100 && readFileSync(log, "utf8") === before; tries++) await new Promise((resolve) => setTimeout(resolve, 50));
    assert.match(readFileSync(log, "utf8").slice(before.length), /^J15 r1 read · "I read it" \(the person, \d{1,2} [A-Z][a-z]{2} \d\d:\d\d via Herdr panel\)\n$/);
    assert.deepEqual(ask(root).unread.map((item) => `${item.job} ${item.rev}`), ["J15 r2"]);
  });
});
