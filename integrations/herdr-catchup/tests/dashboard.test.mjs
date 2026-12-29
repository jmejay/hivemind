// The dashboard, opened and pressed: `node --test integrations/herdr-catchup/tests/dashboard.test.mjs`. No window and no install.
// It is the Catch Up panel for a block of the layout that names a dashboard file. main.js, dashboard.js and both helpers run for
// real on projects made for a test. `open` and `glow` are stand-ins that only write down how they were called.

import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { appendFileSync, chmodSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { afterEach, describe, test } from "node:test";

import { Engine, walk, words } from "./engine.mjs";

const now = new Date();
const LOG = `worker-log-${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}.md`;
const READ = (key) => new RegExp(`^${key} read · "I read it" \\(the person, \\d{1,2} [A-Z][a-z]{2} \\d\\d:\\d\\d via Herdr panel\\)$`);

const closers = [];
afterEach(() => { for (const close of closers.splice(0)) close(); });

const result = (key, { what = `what ${key} did`, see = "docs/a.png", needs = "nothing", next = "join it to main" } = {}) =>
  `${key} result · stage: branch · what: ${what} · see: ${see} · needs you: ${needs} · next: ${next}`;
const posted = (key, more) => [result(key, more), `${key} reported · 28 Dec 09:12`];

/** A project with a log, a gallery, a worktree per job, and a dashboard file that says which belongs to which. */
class Project {
  constructor(lines, jobs = {}, more = {}) {
    this.dir = realpathSync(mkdtempSync(join(tmpdir(), "hm-dash-")));
    closers.push(() => rmSync(this.dir, { recursive: true, force: true }));
    this.root = join(this.dir, "nettle");
    this.log = join(this.root, LOG);
    this.file = join(this.dir, "nettle.json");
    for (const folder of ["nettle", "gallery", "jobs"]) mkdirSync(join(this.dir, folder));
    this.add(...lines);
    this.declare(jobs, more);
  }
  add(...lines) { appendFileSync(this.log, lines.map((line) => `${line}\n`).join("")); }
  put(at, text = "x") { const path = join(this.dir, at); mkdirSync(dirname(path), { recursive: true }); writeFileSync(path, text); return path; }
  declare(jobs, more = {}) {
    writeFileSync(this.file, JSON.stringify({ project: this.root, controller: "t7p", worktrees: "jobs",
      places: { gallery: join(this.dir, "gallery"), jobs: join(this.dir, "jobs") }, jobs, ...more }));
  }
  /** A launcher in a repository of its own, and its entry as somebody would write it down after a review. */
  launcher(folder) {
    const script = this.put(`${folder}/try.sh`, "#!/bin/sh\necho the game would open now\n"), top = join(this.dir, folder);
    chmodSync(script, 0o755);
    const git = (...args) => execFileSync("git", ["-c", "user.name=t", "-c", "user.email=t@example.invalid", ...args], { cwd: top, encoding: "utf8", stdio: ["ignore", "pipe", "ignore"] }).trim();
    git("init", "-b", "main"); git("add", "."); git("commit", "-m", "start");
    return { label: "drive all four builds", run: `${folder}/try.sh`, with: ["stock"], commit: git("rev-parse", "HEAD"), sha256: createHash("sha256").update(readFileSync(script)).digest("hex") };
  }
  get text() { return readFileSync(this.log, "utf8"); }
  get reads() { return this.text.split("\n").filter((line) => / read · /.test(line)); }
}

const PAGE = { label: "Compare 2 with 1", path: "gallery/lamps/2--vs-1.html" };
const REPORT = { label: "Report", path: "jobs/j3-lamps/docs/report.md" };

/** One result that has everything: a page, a report and a folder. */
function lamps(...more) {
  const project = new Project([...posted("J3 r1", { what: "the lamps match your sheet, in rain too", needs: "D4, shape 1 or 2", next: "paint it" }), ...more],
    { J3: { kind: "Car model", open: [PAGE, REPORT] } });
  project.put(PAGE.path); project.put(REPORT.path);
  return project;
}

const CONTROLLER = (project, more = {}) => ({ address: "t7p", state: "live", cwd: project.root, ...more });

async function dashboard(project, options = {}) {
  const engine = new Engine({ focus: { terminal: "t1a", cwd: "/elsewhere" }, terminals: [CONTROLLER(project)], agents: [{ address: "t7p", status: "idle", app: "codex" }],
    props: { project: project.root, dashboard: project.file }, ...options });
  closers.push(() => engine.close());
  return engine.open();
}

const ids = (engine, start) => engine.buttons.map((b) => String(b.props.id)).filter((id) => id.startsWith(start));
const order = (engine) => walk(engine.tree).map((el) => el.props.id).filter((id) => /^row-/.test(id)).map((id) => id.slice(4).replace("-", " "));
const row = (engine, key) => words(engine.find(`row-${key.replace(" ", "-")}`));
const labels = (engine, key) => walk(engine.find(`row-${key.replace(" ", "-")}`)).filter((el) => el.kind === "Button").map((b) => words(b).split("\n").at(-1));
/** The button of a row with these words on it. */
const by = (engine, key, label) => {
  const found = walk(engine.find(`row-${key.replace(" ", "-")}`)).filter((el) => el.kind === "Button" && words(el) === label);
  assert.equal(found.length, 1, `${found.length} buttons say “${label}” in:\n${labels(engine, key).join("\n")}`);
  return found[0];
};
const press = async (engine, key, label) => { engine.press(by(engine, key, label)); await engine.settle(); };
const helpers = (engine) => engine.execs.map((call) => call.args[3].split("/").at(-1) + " " + call.args[4]);
const on = (engine) => walk(engine.tree).find((el) => el.props.track_focus?.is_focused())?.props.id;
const style = (el, name) => { const seen = {}; const note = new Proxy({}, { get: (_, prop) => (...args) => { seen[prop] = args[0] ?? true; return note; } }); el.props[name]?.(note); return seen; };

describe("the list", () => {
  test("without a dashboard file in the layout nothing is different", async () => {
    const project = lamps();
    const engine = await dashboard(project, { props: { project: project.root } });
    assert.deepEqual(ids(engine, "read-").map((id) => words(engine.button(id))), ["I read it"]);
    assert.deepEqual([ids(engine, "show-"), helpers(engine).every((call) => call === "catchup.py list")], [[], true]);
    assert.match(row(engine, "J3 r1"), /Stage\nbranch/);
  });

  test("a result is a short row at first: which one, what kind, what it is and what it asks, and a tick", async () => {
    const engine = await dashboard(lamps());
    assert.match(row(engine, "J3 r1"), /J3 r1\nCar model\n.*\nthe lamps match your sheet, in rain too\nD4, shape 1 or 2\n✓$/);
    assert.doesNotMatch(row(engine, "J3 r1"), /Next|paint it|docs\/a\.png/);
    assert.deepEqual(labels(engine, "J3 r1"), ["D4, shape 1 or 2", "✓"]);
    assert.deepEqual([...new Set(helpers(engine))].sort(), ["catchup.py list", "dashboard.py show"]);
    assert.match(words(engine.find("count")), /^1 unread$/);
  });

  test("what still needs an answer comes first, and what was answered goes with the rest", async () => {
    const project = new Project([...posted("J1 r1"), ...posted("J2 r1", { needs: "B1 or B2" }), ...posted("J3 r1", { needs: "drive it" }), ...posted("J4 r1", { needs: "which nose" }),
      ...posted("J5 r1", { needs: "None." }), "J2 decision · B2, as drawn", result("J6 r1", { needs: "a look" })], { J4: { decided: { r1: "the long nose went forward" } } });
    const engine = await dashboard(project);
    assert.deepEqual(order(engine), ["J3 r1", "J1 r1", "J2 r1", "J4 r1", "J5 r1", "J6 r1"]);
    assert.deepEqual(["waiting", "unread", "pending"].map((id) => words(engine.find(id)).split("\n").at(-1)), ["1", "4", "1"]);
    await engine.click("show-J2-r1");
    assert.match(row(engine, "J2 r1"), /Needs you\nB1 or B2\nDecided\nB2, as drawn/);
    await engine.click("show-J4-r1");
    assert.match(row(engine, "J4 r1"), /Decided\nthe long nose went forward/);
  });

  test("an answer to one revision is no answer to the next one, whether the log has it or the dashboard file", async () => {
    const project = new Project([...posted("J2 r1", { needs: "B1 or B2" }), "J2 decision · B2", ...posted("J2 r2", { needs: "red or blue" }),
      ...posted("J4 r1", { needs: "which nose" }), ...posted("J4 r2", { needs: "which tail" })], { J4: { decided: { r1: "the long nose went forward" } } });
    const engine = await dashboard(project);
    assert.deepEqual(order(engine), ["J2 r2", "J4 r2", "J2 r1", "J4 r1"]);
    await engine.click("show-J4-r2");
    assert.doesNotMatch(row(engine, "J4 r2"), /Decided|long nose/);
  });

  test("“nothing yet” asks nothing either", async () => {
    const project = new Project([...posted("J1 r1", { needs: "none yet" }), ...posted("J2 r1", { needs: "Nothing yet." }), ...posted("J3 r1", { needs: "nothing but your eyes" })]);
    const engine = await dashboard(project);
    assert.deepEqual(order(engine), ["J3 r1", "J1 r1", "J2 r1"]);
    assert.doesNotMatch(row(engine, "J1 r1"), /none yet/);
  });

  test("while the pointer is on the list no result changes places: not one that is answered, and not for a new question", async () => {
    const project = new Project([...posted("J1 r1"), ...posted("J2 r1", { needs: "B1 or B2" }), ...posted("J3 r1", { needs: "drive it" })]);
    const engine = await dashboard(project);
    await engine.hover(true);
    project.add("J2 decision · B2", ...posted("J4 r1", { needs: "which nose" }));
    await engine.changed(project.log);
    assert.deepEqual(order(engine), ["J2 r1", "J3 r1", "J1 r1", "J4 r1"]);
    assert.match(row(engine, "J4 r1"), /which nose/);
    await engine.hover(false);
    assert.deepEqual(order(engine), ["J3 r1", "J4 r1", "J1 r1", "J2 r1"]);
  });

  test("a refresh puts them in order at once", async () => {
    const project = new Project([...posted("J1 r1"), ...posted("J2 r1", { needs: "B1 or B2" })]);
    const engine = await dashboard(project);
    await engine.hover(true);
    project.add(...posted("J4 r1", { needs: "which nose" }));
    await engine.click("refresh");
    assert.deepEqual(order(engine), ["J2 r1", "J4 r1", "J1 r1"]);
  });

  test("a question at the end of a very long log is still among the 50 that are drawn, at the top", async () => {
    const project = new Project([...Array.from({ length: 70 }, (_, i) => posted(`J${i + 1} r1`)).flat(), ...posted("J99 r1", { needs: "which one" })]);
    const engine = await dashboard(project);
    assert.equal(order(engine).length, 50);
    assert.equal(order(engine)[0], "J99 r1");
    assert.match(engine.text, /21 more, shown as you mark these read/);
    assert.match(words(engine.find("count")), /^71 unread$/);
  });

  test("nothing left to read is said", async () => {
    const engine = await dashboard(new Project([result("J4 r1")]));
    assert.match(engine.text, /Nothing unread/);
    assert.deepEqual(order(engine), ["J4 r1"]);
  });
});

describe("opening a result", () => {
  test("a press on it shows all of it and what can be done, another press puts it away, and neither writes or opens anything", async () => {
    const project = lamps(...posted("J4 r1")), before = project.text;
    const engine = await dashboard(project);
    await engine.click("show-J3-r1");
    assert.match(row(engine, "J3 r1"), /the lamps match your sheet, in rain too[\s\S]*Stage\nbranch[\s\S]*See\ndocs\/a\.png[\s\S]*Needs you\nD4, shape 1 or 2[\s\S]*Next\npaint it/);
    assert.deepEqual(labels(engine, "J3 r1").slice(2), ["Compare 2 with 1", "Report", "Discuss", "Reveal in Finder"]);
    assert.doesNotMatch(row(engine, "J4 r1"), /Next/);  // the others stay as they are
    await engine.click("show-J3-r1");
    assert.doesNotMatch(row(engine, "J3 r1"), /Next/);
    assert.deepEqual([project.text, engine.opened, engine.ran, engine.clipboard], [before, [], [], null]);
    assert.deepEqual([...new Set(helpers(engine))].sort(), ["catchup.py list", "dashboard.py show"]);
  });

  test("the first page declared stands out from the other buttons", async () => {
    const engine = await dashboard(lamps());
    await engine.click("show-J3-r1");
    assert.deepEqual(["Compare 2 with 1", "Report", "Discuss"].map((label) => by(engine, "J3 r1", label).props.bg === "#solid"), [true, false, false]);
  });

  test("the second click of a double click presses nothing, whatever the list has moved under the pointer by then", async () => {
    const project = new Project([...posted("J3 r1"), ...posted("J4 r1")]);
    project.declare({ J3: { open: [PAGE], launch: [project.launcher("jobs/j3-lamps")] } });
    project.put(PAGE.path);
    const engine = await dashboard(project);
    engine.press(engine.button("show-J3-r1"));
    await engine.settle();
    engine.press(engine.button("show-J3-r1"), 2);
    await engine.settle();
    assert.match(row(engine, "J3 r1"), /Next/);  // open, and not put away again
    for (const label of labels(engine, "J3 r1").slice(1)) { engine.press(by(engine, "J3 r1", label), 2); await engine.settle(); }
    engine.press(engine.button("read-J4-r1"), 2);
    await engine.settle();
    assert.deepEqual([project.reads, engine.opened, engine.ran, engine.clipboard], [[], [], [], null]);
  });

  test("it asks again what is declared, so that what is offered is so now", async () => {
    const project = new Project(posted("J3 r1"));
    project.declare({ J3: { launch: [project.launcher("jobs/j3-lamps")] } });
    const engine = await dashboard(project);
    project.put("jobs/j3-lamps/try.sh", "#!/bin/sh\necho something else\n");  // and nothing was written in the log
    await engine.click("show-J3-r1");
    assert.deepEqual(ids(engine, "launch-"), []);
    assert.match(row(engine, "J3 r1"), /changed since it was reviewed/);
  });

  test("it is scrolled to, so that none of it stays below the edge", async () => {
    const engine = await dashboard(lamps(...posted("J4 r1")));
    await engine.click("show-J4-r1");
    assert.equal(engine.find("results").kids[engine.view.scroll.to], engine.find("row-J4-r1"));
  });

  test("results that are not posted yet open too, and have no tick", async () => {
    const engine = await dashboard(new Project([result("J4 r1", { next: "post it" })]));
    assert.deepEqual(ids(engine, "read-"), []);
    await engine.click("show-J4-r1");
    assert.match(row(engine, "J4 r1"), /Next\npost it/);
  });

  test("it stays open while the log grows, and is forgotten once the result is gone", async () => {
    const project = lamps();
    const engine = await dashboard(project);
    await engine.hover(true);
    await engine.click("show-J3-r1");
    project.add(...posted("J4 r1"));
    await engine.changed(project.log);
    assert.match(row(engine, "J3 r1"), /Next\npaint it/);
    assert.doesNotMatch(row(engine, "J4 r1"), /Next/);
    await engine.click("read-J3-r1");
    assert.match(row(engine, "J3 r1"), /Next\npaint it/);  // not away from under the pointer
    await engine.hover(false);
    assert.equal(engine.find("row-J3-r1"), null);
    assert.equal(engine.view.dash.opened.size, 0);
  });

  test("a click leaves the keyboard in the terminal", async () => {
    const engine = await dashboard(lamps());
    await engine.click("show-J3-r1");
    await press(engine, "J3 r1", "Report");
    await engine.click("read-J3-r1");
    assert.equal(engine.keyboard, null);
  });
});

describe("the tick", () => {
  test("every unread result has one, small, always there, clear when pointed at, and named", async () => {
    const engine = await dashboard(lamps(...posted("J4 r1", { what: "horn" }), result("J5 r1")));
    assert.deepEqual(ids(engine, "read-"), ["read-J3-r1", "read-J4-r1"]);
    for (const id of ids(engine, "read-")) {
      const tick = engine.button(id), { props } = tick;
      assert.equal(words(tick), "✓");
      assert.ok(props.w >= 28 && props.w <= 36 && props.h >= 28, `${props.w} by ${props.h}`);  // small to look at, not to hit
      assert.equal(props.text_color, "#dim");  // quieter than any text
      const hover = style(tick, "hover");
      assert.ok(hover.bg && hover.text_color && hover.text_color !== props.text_color, JSON.stringify(hover));
      assert.equal(props.tooltip, "Mark as read");
    }
    assert.equal(engine.button("read-J4-r1").props.accessibility_label, "Mark as read: J4 r1, horn");
    assert.doesNotMatch(engine.text, /I read it/);
    assert.match(engine.text, /approves nothing/);
  });

  test("one press writes the one line, without asking, and does not open the row", async () => {
    const project = lamps(...posted("J3 r2"), "D4 asked · shape 1 or 2"), before = project.text;
    const engine = await dashboard(project);
    await engine.hover(true);
    await engine.click("read-J3-r1");
    const added = project.text.slice(before.length).split("\n");
    assert.ok(project.text.startsWith(before));
    assert.deepEqual([added.length, added[1]], [2, ""]);
    assert.match(added[0], READ("J3 r1"));
    assert.doesNotMatch(row(engine, "J3 r1"), /Next/);
    assert.match(words(engine.find("count")), /^1 unread$/);
    assert.deepEqual([engine.opened, engine.ran, engine.clipboard], [[], [], null]);
  });

  test("a double press marks one result once, and no row changes places", async () => {
    const project = new Project(["J3 r1", "J4 r1", "J5 r1"].flatMap((key) => posted(key)));
    const engine = await dashboard(project);
    await engine.hover(true);
    const tick = engine.button("read-J3-r1");
    engine.press(tick);
    engine.press(tick);
    engine.draw();
    assert.equal(engine.button("read-J3-r1").props.disabled, true);
    engine.press(engine.button("read-J3-r1"));
    await engine.settle();
    assert.equal(engine.find("read-J3-r1"), null);
    assert.match(row(engine, "J3 r1"), /✓/);
    assert.deepEqual([order(engine), project.reads.length], [["J3 r1", "J4 r1", "J5 r1"], 1]);
    await engine.hover(false);
    assert.deepEqual(order(engine), ["J4 r1", "J5 r1"]);
  });

  test("a question that is marked read stays where it is too, and stays a question", async () => {
    const project = new Project([...posted("J1 r1"), ...posted("J2 r1", { needs: "B1 or B2" }), ...posted("J3 r1", { needs: "drive it" })]);
    const engine = await dashboard(project);
    await engine.hover(true);
    await engine.click("read-J2-r1");
    assert.deepEqual(order(engine), ["J2 r1", "J3 r1", "J1 r1"]);
    assert.doesNotMatch(project.text, /decision|decided|approved/);
  });

  test("a result that cannot be marked says why and has a tick that does nothing", async () => {
    const project = lamps(result("J3 r1", { what: "something else" }));
    const engine = await dashboard(project);
    assert.match(row(engine, "J3 r1"), /more than once/);
    assert.equal(engine.button("read-J3-r1").props.disabled, true);
    engine.button("read-J3-r1").props.on_click({ click_count: 1 }, engine.context("a click that got through"));
    await engine.settle();
    assert.deepEqual(project.reads, []);
  });

  test("a result that changed since it was drawn is not marked, and says so", async () => {
    const project = lamps();
    const engine = await dashboard(project);
    writeFileSync(project.log, project.text.replace("stage: branch", "stage: live"));
    await engine.click("read-J3-r1");
    assert.deepEqual(project.reads, []);
    assert.match(row(engine, "J3 r1"), /changed after you were shown it/);
  });
});

describe("what a button does", () => {
  test("a page is opened by the helper, which is told a job, a revision and a button and never a path", async () => {
    const project = lamps(), before = project.text;
    const engine = await dashboard(project);
    await engine.click("show-J3-r1");
    await press(engine, "J3 r1", "Compare 2 with 1");
    assert.deepEqual(engine.opened, [["open", join(project.dir, PAGE.path)]]);
    const { command, args } = engine.execs.at(-1);
    assert.deepEqual([command, args.slice(0, 3), args.slice(4, -1)], ["python3", ["-I", "-X", "utf8"], ["open", "--file", project.file, "--job", "J3", "--rev", "r1", "--id"]]);
    assert.match(args.at(-1), /^[0-9a-f]{12}$/);
    assert.equal(project.text, before);
    assert.deepEqual(ids(engine, "read-"), ["read-J3-r1"]);  // opening it is not reading it
  });

  test("a double press opens it once, and a moment later it can be opened again", async () => {
    const engine = await dashboard(lamps());
    await engine.click("show-J3-r1");
    const button = by(engine, "J3 r1", "Compare 2 with 1");
    engine.press(button);
    engine.press(button);
    await engine.settle();
    assert.equal(by(engine, "J3 r1", "Compare 2 with 1").props.disabled, true);
    engine.press(by(engine, "J3 r1", "Compare 2 with 1"));
    await engine.settle();
    assert.equal(engine.opened.length, 1);
    await engine.elapse(1500);
    await press(engine, "J3 r1", "Compare 2 with 1");
    assert.equal(engine.opened.length, 2);
  });

  test("a written report is read in a new tab", async () => {
    const project = lamps();
    const engine = await dashboard(project);
    await engine.click("show-J3-r1");
    await press(engine, "J3 r1", "Report");
    const path = join(project.dir, REPORT.path);
    assert.deepEqual(engine.ran, [["tab.new", { name: "J3 Report", folder: dirname(path), argv: ["glow", "-p", path] }]]);
    assert.deepEqual(engine.opened, []);
  });

  test("a long label stays inside a narrow panel, and shows that it goes on", async () => {
    const project = lamps();
    project.declare({ J3: { open: [{ ...PAGE, label: "Compare the final comparison sheet with the one before it" }] } });
    const engine = await dashboard(project);
    await engine.click("show-J3-r1");
    for (const button of walk(engine.find("row-J3-r1")).filter((el) => el.kind === "Button" && /^(open|discuss|reveal)-/.test(el.props.id))) {
      assert.ok(button.props.max_w_full && button.props.min_w === 0, button.props.id);
      assert.ok(button.kids[0].props.truncate, button.props.id);
    }
  });

  test("the folder is shown in Finder", async () => {
    const project = lamps();
    const engine = await dashboard(project);
    await engine.click("show-J3-r1");
    await press(engine, "J3 r1", "Reveal in Finder");
    assert.deepEqual(engine.opened, [["open", join(project.dir, "jobs/j3-lamps")]]);
  });

  test("what did not work is said under the result, until the next press", async () => {
    const project = lamps();
    const engine = await dashboard(project);
    await engine.click("show-J3-r1");
    rmSync(join(project.dir, PAGE.path));
    await press(engine, "J3 r1", "Compare 2 with 1");
    assert.match(row(engine, "J3 r1"), /2--vs-1\.html is not there/);
    engine.refuses = "tab.new";
    await press(engine, "J3 r1", "Report");
    assert.match(row(engine, "J3 r1"), /tab\.new is not possible just now/);
    assert.doesNotMatch(row(engine, "J3 r1"), /is not there/);
    engine.gate = () => { throw new Error("the program did not start"); };
    await press(engine, "J3 r1", "Reveal in Finder");
    assert.match(row(engine, "J3 r1"), /the program did not start/);
  });

  test("a reviewed launcher has its own button, and a press starts it once, in a tab of its own", async () => {
    const project = new Project(posted("J3 r1", { needs: "drive it" }));
    project.declare({ J3: { kind: "Playable trial", launch: [project.launcher("jobs/j3-lamps")] } });
    const engine = await dashboard(project);
    assert.doesNotMatch(row(engine, "J3 r1"), /Launch/);
    await engine.click("show-J3-r1");
    const button = by(engine, "J3 r1", "Launch: drive all four builds");
    assert.notEqual(button.props.bg, "#solid");
    engine.press(button);
    engine.press(button);
    await engine.settle();
    assert.equal(engine.ran.length, 1);
    const [name, tab] = engine.ran[0];
    assert.deepEqual([name, tab.name, tab.folder], ["tab.new", "J3 drive all four builds", join(project.dir, "jobs/j3-lamps")]);
    assert.deepEqual([tab.argv[0], tab.argv[4].split("/").at(-1), tab.argv[5]], ["python3", "dashboard.py", "run"]);
    assert.match(execFileSync(tab.argv[0], tab.argv.slice(1), { encoding: "utf8" }), /the game would open now/);
    assert.deepEqual([engine.opened, project.reads], [[], []]);
  });

  test("a launcher that is not as it was reviewed has no button, says why, and its folder can still be shown", async () => {
    const project = new Project(posted("J3 r1"));
    project.declare({ J3: { launch: [project.launcher("jobs/j3-lamps")] } });
    project.put("jobs/j3-lamps/try.sh", "#!/bin/sh\necho something else\n");
    const engine = await dashboard(project);
    await engine.click("show-J3-r1");
    assert.deepEqual(labels(engine, "J3 r1").slice(2), ["Discuss", "Reveal in Finder"]);
    assert.match(row(engine, "J3 r1"), /drive all four builds: try\.sh changed since it was reviewed/);
  });

  test("a result with nothing declared can be discussed, and says that there is no page", async () => {
    const engine = await dashboard(new Project(posted("J9 r1")));
    await engine.click("show-J9-r1");
    assert.deepEqual(labels(engine, "J9 r1").slice(2), ["Discuss"]);
    assert.match(row(engine, "J9 r1"), /No page is declared for J9/);
  });

  test("nothing in a log becomes a link, a path or a command", async () => {
    const trap = join(tmpdir(), `hm-trap-${process.pid}`);
    const project = lamps(...posted("J4 r1", { what: `https://evil.invalid/a.html file:///etc/passwd $(touch ${trap})`, see: `gallery/lamps/2--vs-1.html; touch ${trap}`, needs: "http://evil.invalid", next: `\`touch ${trap}\`` }),
      `J4 decision · open ${trap}`);
    const engine = await dashboard(project);
    await engine.click("show-J4-r1");
    assert.deepEqual(labels(engine, "J4 r1").slice(2), ["Discuss"]);
    await press(engine, "J4 r1", "Discuss");
    assert.equal(engine.clipboard, "About J4 r1: ");
    assert.ok(engine.execs.every((call) => call.command === "python3" && !call.args.some((arg) => /evil|trap|passwd/.test(arg))));
    assert.deepEqual(engine.opened, []);
  });
});

describe("Discuss", () => {
  const discuss = async (project, options) => {
    const engine = await dashboard(project, options);
    await engine.click("show-J3-r1");
    await press(engine, "J3 r1", "Discuss");
    await engine.elapse(200);
    return engine;
  };

  test("it goes to the controller and leaves the reference in its prompt, in one line and not sent", async () => {
    const project = lamps(), before = project.text;
    const engine = await discuss(project);
    assert.deepEqual(engine.ran, [["pane.focus", { terminal: "t7p" }], ["terminal.paste", {}]]);
    assert.deepEqual(engine.pasted, [{ into: "t7p", text: "About J3 r1: " }]);
    assert.doesNotMatch(engine.clipboard, /[\n\r]/);  // nothing in it could send it
    assert.match(row(engine, "J3 r1"), /in t7p's prompt[\s\S]*not sent/i);
    assert.ok(helpers(engine).every((call) => ["catchup.py list", "dashboard.py show"].includes(call)));  // no `hc send`
    assert.equal(project.text, before);
  });

  test("a double press leaves it there once", async () => {
    const engine = await dashboard(lamps());
    await engine.click("show-J3-r1");
    const button = by(engine, "J3 r1", "Discuss");
    engine.press(button);
    engine.press(button);
    await engine.settle();
    await engine.elapse(200);
    assert.equal(engine.pasted.length, 1);
  });

  for (const [name, change] of Object.entries({
    "is gone": (engine) => { engine.terminals = []; engine.agents = []; },
    "is a shell by now, with no agent in it": (engine) => { engine.agents = []; },
    "is at work on another project by now": (engine) => { engine.terminals[0].cwd = "/elsewhere"; },
    "has ended": (engine) => { engine.terminals[0].state = "finished"; },
    "is not named in the dashboard file": (engine) => { engine.view.dash.said.controller = null; },
    "is on another computer": (engine) => { engine.view.dash.said.controller = "shed/t7p"; engine.terminals[0].address = engine.agents[0].address = "shed/t7p"; },
  })) {
    test(`when the controller ${name} the reference is copied, and nothing else happens`, async () => {
      const engine = await dashboard(lamps());
      await engine.click("show-J3-r1");
      change(engine);
      await press(engine, "J3 r1", "Discuss");
      await engine.elapse(200);
      assert.deepEqual([engine.clipboard, engine.ran, engine.pasted], ["About J3 r1: ", [], []]);
      assert.match(row(engine, "J3 r1"), /Copied/);
    });
  }

  test("when the controller waits for an answer of its own it is shown, and nothing is put where it could be the answer", async () => {
    const engine = await discuss(lamps(), { agents: [{ address: "t7p", status: "blocked", app: "codex" }] });
    assert.deepEqual([engine.ran, engine.pasted, engine.clipboard], [[["pane.focus", { terminal: "t7p" }]], [], "About J3 r1: "]);
    assert.match(row(engine, "J3 r1"), /Copied[\s\S]*waiting for an answer/);
  });

  test("it is only put in once the controller has the keyboard, and never into another terminal", async () => {
    const engine = await dashboard(lamps());
    engine.comesUp = false;
    await engine.click("show-J3-r1");
    await press(engine, "J3 r1", "Discuss");
    for (let i = 0; i < 5; i++) await engine.elapse(200);
    assert.deepEqual(engine.pasted, []);
    engine.focus = { terminal: "t7p", cwd: "/" };
    for (let i = 0; i < 5; i++) await engine.elapse(200);
    assert.deepEqual(engine.pasted, [{ into: "t7p", text: "About J3 r1: " }]);
  });

  test("what else is copied while the controller comes to the front is not pasted there", async () => {
    const engine = await dashboard(lamps());
    engine.comesUp = false;
    await engine.click("show-J3-r1");
    await press(engine, "J3 r1", "Discuss");
    engine.clipboard = "rm -rf something\n";
    engine.focus = { terminal: "t7p", cwd: "/" };
    for (let i = 0; i < 5; i++) await engine.elapse(200);
    assert.deepEqual([engine.pasted, engine.clipboard], [[], "rm -rf something\n"]);
    assert.match(row(engine, "J3 r1"), /Something else was copied/);
  });

  test("when the controller never comes up the reference stays copied, and that is said", async () => {
    const engine = await dashboard(lamps());
    engine.comesUp = false;
    await engine.click("show-J3-r1");
    await press(engine, "J3 r1", "Discuss");
    for (let i = 0; i < 60; i++) await engine.elapse(200);
    assert.deepEqual([engine.pasted, engine.clipboard], [[], "About J3 r1: "]);
    assert.match(row(engine, "J3 r1"), /Copied/);
  });

  test("a pane that shows another terminal in the controller's place gets nothing", async () => {
    const engine = await dashboard(lamps(), { focus: { terminal: "t1a", cwd: "/elsewhere", shown: "t9z" } });
    await engine.click("show-J3-r1");
    await press(engine, "J3 r1", "Discuss");
    for (let i = 0; i < 60; i++) await engine.elapse(200);
    assert.deepEqual(engine.pasted, []);
  });
});

describe("the dashboard file", () => {
  test("without a usable one the results are still there to be read and marked, and the reason is said once", async () => {
    const project = lamps();
    writeFileSync(project.file, "{");
    const engine = await dashboard(project);
    assert.match(engine.text, /nettle\.json is not JSON/);
    await engine.click("show-J3-r1");
    assert.match(row(engine, "J3 r1"), /Next\npaint it/);
    assert.doesNotMatch(row(engine, "J3 r1"), /No page is declared/);  // nobody can know that
    await engine.click("read-J3-r1");
    assert.equal(project.reads.length, 1);
  });

  test("a path that does not start at the top is looked for in Herdr's own folder", async () => {
    const project = lamps();
    const engine = new Engine({ focus: { terminal: "t1a", cwd: "/elsewhere" }, props: { project: project.root, dashboard: "catchup/nettle.json" } });
    closers.push(() => engine.close());
    mkdirSync(join(engine.dir, "app/catchup"));
    writeFileSync(join(engine.dir, "app/catchup/nettle.json"), readFileSync(project.file));
    await engine.open();
    assert.match(row(engine, "J3 r1"), /Car model/);
  });

  test("one that was written for another project is not used, and that is said", async () => {
    const project = lamps();
    project.declare({ J3: { kind: "Car model", open: [PAGE] } }, { project: join(project.dir, "bramble") });
    const engine = await dashboard(project);
    assert.match(engine.text, /is for .*bramble/);
    assert.doesNotMatch(row(engine, "J3 r1"), /Car model/);
    await engine.click("show-J3-r1");
    assert.deepEqual(labels(engine, "J3 r1").slice(2), ["Discuss"]);
    await press(engine, "J3 r1", "Discuss");
    assert.deepEqual([engine.ran, engine.clipboard], [[], "About J3 r1: "]);
  });

  test("a mistake in an entry is named, and a refresh takes up the corrected file", async () => {
    const project = lamps();
    project.declare({ J3: { kind: "Car model", opens: [PAGE] } });
    const engine = await dashboard(project);
    assert.match(engine.text, /nettle\.json: J3: “opens” is not known here/);
    project.declare({ J3: { kind: "Car model", open: [PAGE] } });
    await engine.click("refresh");
    assert.doesNotMatch(engine.text, /not known here/);
    assert.match(row(engine, "J3 r1"), /Car model/);
  });

  test("what changed in it shows at the next look at the log, also when the log says the same", async () => {
    const project = lamps();
    const engine = await dashboard(project);
    project.declare({ J3: { kind: "Concept art", open: [PAGE] } });
    await engine.changed(project.log);
    assert.match(row(engine, "J3 r1"), /Concept art/);
  });

  test("what is declared and not there any more is named under the result", async () => {
    const project = lamps();
    rmSync(join(project.dir, PAGE.path));
    const engine = await dashboard(project);
    await engine.click("show-J3-r1");
    assert.deepEqual(labels(engine, "J3 r1").slice(2), ["Report", "Discuss", "Reveal in Finder"]);
    assert.match(row(engine, "J3 r1"), /Compare 2 with 1: gallery\/lamps\/2--vs-1\.html is not there/);
    rmSync(join(project.dir, REPORT.path));
    await engine.click("refresh");
    assert.match(row(engine, "J3 r1"), /report\.md is not there/);
    assert.doesNotMatch(row(engine, "J3 r1"), /No page is declared/);
  });
});

describe("by keyboard and by screen reader", () => {
  test("arrows go from result to result, Tab goes to every button, Enter presses", async () => {
    const project = lamps(...posted("J4 r1"), ...posted("J5 r1"));
    const engine = await dashboard(project);
    await engine.command("focus");
    assert.equal(on(engine), "show-J3-r1");
    await engine.key("down");
    assert.equal(on(engine), "show-J4-r1");
    await engine.key("up");
    await engine.key("enter");
    assert.match(row(engine, "J3 r1"), /Next\npaint it/);
    const seen = [];
    for (let i = 0; i < 6; i++) { await engine.key("tab"); seen.push(words(engine.find(on(engine))).split("\n").at(-1)); }
    assert.deepEqual(seen, ["✓", "Compare 2 with 1", "Report", "Discuss", "Reveal in Finder", "what J4 r1 did"]);
    await engine.key("tab");
    assert.equal(on(engine), "read-J4-r1");
    await engine.key("enter");
    assert.deepEqual(project.reads.map((line) => line.split(" read ")[0]), ["J4 r1"]);
    assert.equal(on(engine), "hm-catchup");  // not on the next one, so Enter twice marks one
    await engine.key("enter");
    assert.equal(project.reads.length, 1);
    await engine.key("down");
    assert.equal(on(engine), "show-J5-r1");
    await engine.key("escape");
    assert.deepEqual(engine.ran.at(-1), ["pane.focus", { terminal: "t1a" }]);
  });

  test("putting a result away does not leave the keyboard on a button that is gone", async () => {
    const engine = await dashboard(lamps());
    await engine.command("focus");
    await engine.key("enter");
    await engine.key("tab");
    await engine.key("tab");
    await engine.click("show-J3-r1");
    assert.equal(on(engine), "hm-catchup");
  });

  test("every control has a name that starts with the words on it, and shows that it has the keyboard", async () => {
    const project = lamps(...posted("J4 r1"));
    project.declare({ J3: { kind: "Car model", open: [PAGE, REPORT], launch: [project.launcher("jobs/j3-lamps")] } });
    const engine = await dashboard(project);
    await engine.click("show-J3-r1");
    assert.equal(ids(engine, "launch-").length, 1);
    for (const button of engine.buttons) {
      const { id, accessibility_label: name } = button.props, first = words(button).split("\n").find((line) => /[a-z]/i.test(line));
      assert.ok(name, `${id} has no name`);
      if (first) assert.ok(name.startsWith(first), `${name} / ${first}`);
      assert.ok(button.props.focus, `${id} does not show that it has the keyboard`);
    }
    const names = engine.buttons.map((b) => b.props.accessibility_label);
    assert.equal(new Set(names).size, names.length);
    assert.equal(engine.button("show-J3-r1").props.accessibility_label, "J3 r1, Car model: the lamps match your sheet, in rain too. Needs you: D4, shape 1 or 2. Hide the rest");
    assert.equal(engine.button("show-J4-r1").props.accessibility_label, "J4 r1, what J4 r1 did. Show the rest");
  });

  test("what the keyboard held on to is let go of with the row", async () => {
    const engine = await dashboard(lamps(...posted("J4 r1")));
    const kept = () => engine.handles.filter((handle) => !handle.released).length, closed = kept();
    await engine.click("show-J3-r1");
    assert.ok(kept() > closed);
    await engine.click("show-J3-r1");
    assert.equal(kept(), closed);
    await engine.click("show-J3-r1");
    await engine.hover(true);
    await engine.click("read-J3-r1");
    await engine.hover(false);
    assert.equal(kept(), closed - 2);  // its row and its tick
  });
});

describe("how much it asks of the window", () => {
  test("a quiet dashboard draws nothing, and drawing it does not listen to other terminals", async () => {
    const project = lamps();
    const engine = await dashboard(project);
    await engine.click("show-J3-r1");
    const drawn = engine.draws;
    await engine.hover(true);
    await engine.hover(false);
    await engine.changed(project.log);  // touched, with nothing new in it
    assert.equal(engine.draws, drawn);
    assert.deepEqual(engine.askedWhileDrawing, []);
  });

  test("being checked by herdr-app starts nothing", async () => {
    const engine = await dashboard(lamps(), { checking: true });
    assert.deepEqual([engine.execs, engine.watches, engine.timers], [[], [], []]);
  });
});

describe("text nobody vouches for", () => {
  test("it is drawn as plain text, whether a result is open or not", async () => {
    const nasty = `\u202egnp.exe\u202c \u001b[31mred\u0007 \u200b**bold** ${"x".repeat(60000)}`, all = { what: nasty, see: nasty, needs: nasty, next: nasty };
    const engine = await dashboard(new Project([...posted("J3 r1", all), `J3 decision · ${nasty}`, ...posted("J4 r1", all)]));
    const plainly = () => {
      const texts = walk(engine.tree).flatMap((el) => el.kids.filter((kid) => typeof kid === "string"));
      for (const text of texts) {
        assert.doesNotMatch(text, /[\p{Cc}\p{Bidi_Control}\u200b\u2028\u2029]/u);
        assert.ok([...text].length < 450, `${[...text].length} characters in one piece`);
      }
      assert.ok(texts.some((text) => /\*\*bold\*\*/.test(text)));
      for (const button of engine.buttons) assert.doesNotMatch(button.props.accessibility_label, /[\p{Cc}\p{Bidi_Control}\u200b]/u);
    };
    plainly();
    for (const id of ["show-J3-r1", "show-J4-r1"]) await engine.click(id);
    plainly();
  });
});
