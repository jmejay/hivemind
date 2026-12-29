// The Catch Up panel, opened and pressed: `node --test integrations/herdr-catchup/tests/panel.test.mjs`. No window and no install.
// main.js runs in the stand-in engine beside this file. Its button really starts the helper, which really writes to a log
// in a throwaway project, and the catch-up command from the guide (agent.md, section 7.9) is then asked what it makes of it.

import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { appendFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, rmSync, statSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, describe, test } from "node:test";
import { fileURLToPath } from "node:url";

import { Engine, nodes, walk, words } from "./engine.mjs";

const GUIDE = readFileSync(fileURLToPath(new URL("../../../agent.md", import.meta.url)), "utf8");
const COMMAND = GUIDE.match(/```sh\n(awk [\s\S]+?)```/)[1];
const now = new Date();
const DAY = `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
const LOG = `worker-log-${DAY}.md`;
const READ = (key) => new RegExp(`^${key} read · "I read it" \\(the person, \\d{1,2} [A-Z][a-z]{2} \\d\\d:\\d\\d via Herdr panel\\)$`);

const open = [];
afterEach(() => { for (const thing of open.splice(0)) thing(); });

const result = (key, { stage = "branch", what = `what ${key} did`, see = "docs/a.png", needs = "nothing", next = "join it to main" } = {}) =>
  `${key} result · stage: ${stage} · what: ${what} · see: ${see} · needs you: ${needs} · next: ${next}`;
const posted = (key, more) => [result(key, more), `${key} reported · 28 Dec 09:12`];

class Project {
  constructor(name, lines = [], logs = "") {
    this.root = join(realpathSync(mkdtempSync(join(tmpdir(), "hm-project-"))), name);
    this.logs = join(this.root, logs);
    this.prefix = logs ? `${logs}/` : "";
    mkdirSync(this.logs, { recursive: true });
    this.log = join(this.logs, LOG);
    if (lines.length) this.add(...lines);
    open.push(() => rmSync(join(this.root, ".."), { recursive: true, force: true }));
  }
  add(...lines) { appendFileSync(this.log, lines.map((line) => `${line}\n`).join("")); }
  get text() { return readFileSync(this.log, "utf8"); }
  get reads() { return this.text.split("\n").filter((line) => / read · /.test(line)); }
  /** Name, bytes and time of every file, to show that nothing was touched. */
  get files() { return readdirSync(this.logs).map((name) => [name, readFileSync(join(this.logs, name), "utf8"), statSync(join(this.logs, name)).mtimeMs]); }
  /** What the guide's command says is owed: "UNREAD J3 r1", "PENDING J4 r1", "NO RESULT J5". */
  get guide() {
    const said = execFileSync("sh", ["-c", COMMAND.replace("docs/runs/", this.prefix)], { cwd: this.root, encoding: "utf8" });
    return said.split("\n").filter(Boolean).map((line) => line.replace(/^(PENDING|UNREAD|NO RESULT) \S+: (J\d+(?: r\d+)?).*/, "$1 $2")).sort();
  }
}

async function panel(project, options = {}) {
  const engine = new Engine({ focus: project && { terminal: "t7p", cwd: project.root }, ...options });
  open.push(() => engine.close());
  return engine.open();
}
const reads = (engine) => engine.buttons.filter((b) => String(b.props.id).startsWith("read-"));
const keys = (engine) => reads(engine).map((b) => b.props.id.slice(5).replace("-", " "));
const marks = (engine) => engine.execs.filter((call) => call.args.includes("mark"));
const row = (engine, key) => words(engine.find(`row-${key.replace(" ", "-")}`));
const order = (engine) => walk(engine.tree).map((el) => el.props.id).filter((id) => /^row-/.test(id)).map((id) => id.slice(4).replace("-", " "));

describe("looking", () => {
  test("it lists what the guide's command lists, and only a posted, unread result has the button", async () => {
    const project = new Project("nettle", [...posted("J3 r1"), ...posted("J3 r2"), result("J4 r1"), "J5 handoff · commit 1a2b3c4",
      ...posted("J6 r1"), 'J6 r1 read · "read J6" (the person, 28 Dec 10:20)'], "docs/runs");
    const engine = await panel(project);
    assert.deepEqual(project.guide, ["NO RESULT J5", "PENDING J4 r1", "UNREAD J3 r1", "UNREAD J3 r2"]);
    assert.deepEqual(keys(engine), ["J3 r1", "J3 r2"]);
    assert.ok(engine.find("row-J4-r1"));
    assert.match(engine.text, /J5 handoff · commit 1a2b3c4/);
    assert.equal(engine.find("row-J6-r1"), null);
    assert.match(words(engine.find("count")), /^2 unread · 1 pending$/);
  });

  test("a row says the job, revision, day, stage, summary, evidence, decision and next step, and the header says the project", async () => {
    const project = new Project("nettle", posted("J15 r1", { stage: "branch (j15 at ed92952)", what: "UI specialist and four skills", see: "ed92952 roles/ui.md",
      needs: "rollout approval", next: "verify after J25" }));
    const engine = await panel(project);
    const day = `${now.getDate()} ${["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][now.getMonth()]}`;
    for (const said of ["J15 r1", day, "UI specialist and four skills", "Stage\nbranch (j15 at ed92952)", "See\ned92952 roles/ui.md", "Needs you\nrollout approval", "Next\nverify after J25"]) {
      assert.ok(row(engine, "J15 r1").includes(said), `${said} is not in:\n${row(engine, "J15 r1")}`);
    }
    assert.match(words(engine.button("project")), /nettle/);
  });

  test("opening, refreshing, hovering, scrolling through by keyboard and changing terminal write nothing", async () => {
    const project = new Project("nettle", [...posted("J3 r1"), result("J4 r1")]), other = new Project("bramble", posted("J9 r1"));
    const before = [project.files, other.files];
    const engine = await panel(project);
    await engine.click("refresh");
    await engine.hover(true);
    await engine.command("focus");
    await engine.key("down");
    await engine.key("up");
    await engine.key("escape");
    await engine.hover(false);
    await engine.go({ terminal: "t9a", cwd: other.root });
    await engine.command("refresh");
    assert.deepEqual(marks(engine), []);
    assert.deepEqual([project.files, other.files], before);
  });

  test("what needs the person stands out, and nothing is made up for a part that is missing", async () => {
    const project = new Project("nettle", [...posted("J1 r1", { needs: "D6, which track" }), ...posted("J2 r1", { needs: "nothing" }), ...posted("J3 r1", { needs: "None." }),
      "J4 r1 result · the lamps are fixed", "J4 r1 reported · 28 Dec"]);
    const engine = await panel(project);
    const loud = (key) => walk(engine.find(`row-${key}`)).some((el) => el.props.text_color === "#blocked");
    assert.deepEqual(["J1-r1", "J2-r1", "J3-r1"].map(loud), [true, false, false]);
    assert.match(row(engine, "J4 r1"), /the lamps are fixed/);
    assert.match(row(engine, "J4 r1"), /Needs you\nnot written down/);
  });

  test("a result with no words in it still has a row and a button that make sense", async () => {
    const engine = await panel(new Project("nettle", ["J4 r1 result · ", "J4 r1 reported · 28 Dec"]));
    assert.match(row(engine, "J4 r1"), /No summary written down/);
    assert.equal(engine.button("read-J4-r1").props.accessibility_label, "I read it: J4 r1, No summary written down");
  });

  test("a very long list draws 50 results, unread ones first, and says how many more there are", async () => {
    const all = Array.from({ length: 53 }, (_, i) => `J${i + 1} r1`);
    const engine = await panel(new Project("nettle", [...all.flatMap((key) => posted(key)), ...Array.from({ length: 51 }, (_, i) => result(`J${i + 60} r1`))]));
    assert.deepEqual(keys(engine), all.slice(0, 50));
    assert.equal(order(engine).length, 50);
    assert.deepEqual(engine.text.match(/^\d+ (more|not).*$/gm), ["3 more, shown as you mark these read", "51 not shown here"]);
    assert.match(words(engine.find("count")), /^53 unread · 51 pending$/);
    assert.match(words(engine.find("pending")), /51/);
    assert.ok(engine.execs.every((call) => call.args.join(" ").includes("list --most 50 ")));  // a log of any length costs the same
    let let_go;
    engine.gate = (call) => (call.args.includes("list") ? new Promise((resolve) => { let_go = resolve; }) : null);
    engine.press(engine.button("read-J1-r1"));
    while (!let_go) await engine.settle({ held: true });
    assert.match(words(engine.find("count")), /^52 unread/);  // before the log has been read again, and after
    let_go();
    await engine.settle();
    assert.match(words(engine.find("count")), /^52 unread/);
    assert.equal(order(engine).length, 50);  // the one just read stays, and the next one waits
    await engine.hover(false);
    assert.deepEqual(keys(engine), all.slice(1, 51));
  });

  test("pending results get the room that unread ones leave, and every part says what is not shown", async () => {
    const many = (from, line) => Array.from({ length: 51 }, (_, i) => line(`J${from + i}`));
    const engine = await panel(new Project("nettle", [...posted("J1 r1"), ...posted("J2 r1"), ...many(60, (job) => result(`${job} r1`)), ...many(200, (job) => `${job} closed · t9a`)]));
    assert.equal(order(engine).length, 50);
    assert.deepEqual(engine.text.match(/^\d+ (more|not).*$/gm), ["3 not shown here", "1 not shown here"]);
  });

  test("nothing left to read is said, with what is still pending below it", async () => {
    const engine = await panel(new Project("nettle", [result("J4 r1")]));
    assert.match(engine.text, /Nothing unread/);
    assert.equal(reads(engine).length, 0);
    assert.ok(engine.find("row-J4-r1"));
  });
});

describe("pressing I read it", () => {
  test("one press writes one line for that job and revision, and the guide's command keeps the rest", async () => {
    const project = new Project("nettle", [...posted("J3 r1"), ...posted("J15 r1", { needs: "D6, which track" }), ...posted("J15 r2"), result("J15 r3"), "D6 asked · which track"]);
    const before = project.text;
    const engine = await panel(project);
    await engine.hover(true);
    await engine.click("read-J15-r1");
    const added = project.text.slice(before.length).split("\n");
    assert.ok(project.text.startsWith(before));
    assert.deepEqual([added.length, added[1]], [2, ""]);
    assert.match(added[0], READ("J15 r1"));
    assert.deepEqual(project.guide, ["PENDING J15 r3", "UNREAD J15 r2", "UNREAD J3 r1"]);
    assert.deepEqual(keys(engine), ["J3 r1", "J15 r2"]);
    assert.match(row(engine, "J15 r1"), /Read/);
    assert.match(words(engine.find("count")), /^2 unread · 1 pending$/);
    assert.deepEqual(marks(engine).map((call) => [call.command, call.args.slice(0, 3), call.args.slice(4, -1)]),
      [["python3", ["-I", "-X", "utf8"], ["mark", "--project", project.root, "--job", "J15", "--rev", "r1", "--seal"]]]);
  });

  test("a double click marks one result once, and the row under the pointer does not change places", async () => {
    const project = new Project("nettle", ["J3 r1", "J4 r1", "J5 r1"].flatMap((key) => posted(key)));
    const engine = await panel(project);
    await engine.hover(true);
    const kept = () => engine.handles.filter((handle) => !handle.released).length, handles = kept();
    const button = engine.button("read-J3-r1");
    engine.press(button);
    engine.press(button);  // before anything was drawn again
    engine.draw();
    assert.equal(engine.button("read-J3-r1").props.disabled, true);  // drawn as saving
    engine.press(engine.button("read-J3-r1"));
    await engine.settle();
    assert.equal(engine.find("read-J3-r1"), null);
    assert.deepEqual(order(engine), ["J3 r1", "J4 r1", "J5 r1"]);
    assert.equal(marks(engine).length, 1);
    assert.equal(project.reads.length, 1);
    assert.deepEqual(project.guide, ["UNREAD J4 r1", "UNREAD J5 r1"]);
    await engine.hover(false);
    assert.deepEqual([order(engine), kept()], [["J4 r1", "J5 r1"], handles - 1]);
  });

  test("a press holds the rows in place even when the pointer was already there and has not moved", async () => {
    const engine = await panel(new Project("nettle", ["J3 r1", "J4 r1"].flatMap((key) => posted(key))));
    await engine.click("read-J3-r1");
    assert.deepEqual(order(engine), ["J3 r1", "J4 r1"]);
  });

  test("a result being saved cannot be pressed again, also when the list is drawn again meanwhile", async () => {
    const project = new Project("nettle", posted("J3 r1"));
    const engine = await panel(project);
    await engine.hover(true);
    let let_go;
    engine.gate = (call) => (call.args.includes("mark") ? new Promise((resolve) => { let_go = resolve; }) : null);
    engine.press(engine.button("read-J3-r1"));
    await engine.settle({ held: true });
    project.add(...posted("J4 r1"));
    engine.watches.find((w) => w.open).end([project.log]);
    while (!engine.find("row-J4-r1")) await engine.settle({ held: true });
    assert.deepEqual([words(engine.button("read-J3-r1")), engine.button("read-J3-r1").props.disabled], ["Saving…", true]);
    let_go();
    await engine.settle();
    assert.deepEqual([marks(engine).length, project.guide], [1, ["UNREAD J4 r1"]]);
  });

  test("a refusal never looks like a result that was marked, not even until the log is read again", async () => {
    const project = new Project("nettle", posted("J3 r1", { stage: "branch" }));
    const engine = await panel(project);
    await engine.hover(true);
    writeFileSync(project.log, project.text.replace("stage: branch", "stage: live"));
    let let_go;
    engine.gate = (call) => (call.args.includes("list") ? new Promise((resolve) => { let_go = resolve; }) : null);
    engine.press(engine.button("read-J3-r1"));
    while (!let_go) await engine.settle({ held: true });
    assert.match(row(engine, "J3 r1"), /changed after you were shown it/);
    assert.doesNotMatch(row(engine, "J3 r1"), /✓/);
    assert.match(words(engine.find("count")), /^1 unread$/);
    let_go();
    await engine.settle();
  });

  test("several results marked quickly one after the other are each written once", async () => {
    const all = ["J1 r1", "J2 r1", "J2 r2", "J10 r1", "J11 r3"];
    const project = new Project("nettle", all.flatMap((key) => posted(key)));
    const engine = await panel(project);
    await engine.hover(true);
    for (const button of reads(engine)) engine.press(button);
    await engine.settle();
    assert.deepEqual(project.reads.map((line) => line.split(" read ")[0]).sort(), [...all].sort());
    assert.deepEqual([project.guide, keys(engine)], [[], []]);
    assert.match(words(engine.find("count")), /^0 unread$/);
  });

  test("a click leaves the keyboard in the terminal, on a button or beside it", async () => {
    const engine = await panel(new Project("nettle", ["J3 r1", "J4 r1"].flatMap((key) => posted(key))));
    engine.press(engine.button("read-J3-r1"));
    engine.press(engine.button("refresh"));
    engine.press(engine.button("project"));
    const plain = engine.find("row-J4-r1");
    plain.props.on_click = () => {};
    engine.press(plain);
    await engine.settle();
    assert.equal(engine.keyboard, null);
  });

  test("a result that changed since it was drawn is not marked, is drawn again, and can then be read", async () => {
    const project = new Project("nettle", posted("J3 r1", { stage: "branch" }));
    const engine = await panel(project);
    await engine.hover(true);
    writeFileSync(project.log, project.text.replace("stage: branch", "stage: live"));
    await engine.click("read-J3-r1");
    assert.deepEqual(project.reads, []);
    assert.match(row(engine, "J3 r1"), /changed after you were shown it/);
    assert.match(row(engine, "J3 r1"), /Stage\nlive/);
    await engine.click("read-J3-r1");
    assert.equal(project.reads.length, 1);
    assert.doesNotMatch(row(engine, "J3 r1"), /changed after/);
  });

  test("a press that lands just before a changed result is drawn again counts for the words that were on screen", async () => {
    const project = new Project("nettle", posted("J3 r1", { stage: "branch" }));
    const engine = await panel(project);
    await engine.hover(true);
    const shown = engine.button("read-J3-r1");
    writeFileSync(project.log, project.text.replace("stage: branch", "stage: live"));
    await engine.changed(project.log);
    engine.call(shown.props.on_click, { click_count: 1 });
    await engine.settle();
    assert.deepEqual(project.reads, []);
    assert.match(row(engine, "J3 r1"), /changed after you were shown it/);
  });

  test("a press that lands on a row that is already gone does nothing", async () => {
    const one = new Project("nettle", posted("J3 r1")), two = new Project("bramble", posted("J3 r1"));
    const engine = await panel(one);
    const shown = engine.button("read-J3-r1");
    await engine.go({ terminal: "t9a", cwd: two.root });
    engine.call(shown.props.on_click, { click_count: 1 });
    await engine.settle();
    assert.deepEqual([one.reads, two.reads, marks(engine)], [[], [], []]);
  });

  test("a later revision that arrives before the press stays unread", async () => {
    const project = new Project("nettle", posted("J3 r1"));
    const engine = await panel(project);
    project.add(...posted("J3 r2"));
    await engine.click("read-J3-r1");
    assert.deepEqual([project.guide, keys(engine)], [["UNREAD J3 r2"], ["J3 r2"]]);
  });

  test("a result marked somewhere else in the meantime is not marked twice", async () => {
    const project = new Project("nettle", posted("J3 r1"));
    const engine = await panel(project);
    await engine.hover(true);
    project.add('J3 r1 read · "read J3" (the person, 28 Dec 10:20)');
    await engine.click("read-J3-r1");
    assert.equal(project.reads.length, 1);
    assert.match(row(engine, "J3 r1"), /Read/);
    assert.equal(reads(engine).length, 0);
  });

  test("when the helper gives no answer the row says so and goes by the log", async () => {
    const project = new Project("nettle", ["J3 r1", "J4 r1"].flatMap((key) => posted(key)));
    const engine = await panel(project);
    await engine.hover(true);
    engine.gate = (call) => { if (call.args.includes("mark")) throw new Error("the program did not start"); };
    await engine.click("read-J3-r1");
    assert.deepEqual([project.reads, keys(engine)], [[], ["J3 r1", "J4 r1"]]);
    assert.match(row(engine, "J3 r1"), /the program did not start/);
    engine.gate = null;
    await engine.click("refresh");
    assert.doesNotMatch(row(engine, "J3 r1"), /did not start/);
    await engine.click("read-J3-r1");
    assert.deepEqual(project.guide, ["UNREAD J4 r1"]);
  });

  test("news about a result that was read brings it back, and says what is new", async () => {
    const project = new Project("nettle", [...posted("J3 r1"), ...posted("J4 r1")]);
    const engine = await panel(project);
    await engine.click("read-J3-r1");
    await engine.hover(false);
    assert.deepEqual(keys(engine), ["J4 r1"]);
    project.add("J3 r1 tell · issue · the lamps vanish in fog, found by J9", "J4 r1 tell · decide · which one");
    await engine.changed(project.log);
    assert.deepEqual([keys(engine), project.guide], [["J3 r1", "J4 r1"], ["UNREAD J3 r1", "UNREAD J4 r1"]]);
    assert.match(row(engine, "J3 r1"), /\nNew\nthe lamps vanish in fog, found by J9\n/);
    assert.doesNotMatch(row(engine, "J4 r1"), /\nNew\n/);  // nobody has read that one yet
    await engine.click("read-J3-r1");
    assert.deepEqual([project.reads.length, project.guide], [2, ["UNREAD J4 r1"]]);
  });

  test("a line that is lost from the log makes the result unread again", async () => {
    const project = new Project("nettle", posted("J3 r1"));
    const engine = await panel(project);
    await engine.hover(true);
    const before = project.text;
    await engine.click("read-J3-r1");
    assert.equal(reads(engine).length, 0);
    writeFileSync(project.log, before);  // an editor saves its older copy
    await engine.changed(project.log);
    assert.deepEqual(keys(engine), ["J3 r1"]);
  });
});

describe("what cannot be marked", () => {
  test("a result written twice with different words says why and has a button that does nothing", async () => {
    const project = new Project("nettle", [...posted("J3 r1"), result("J3 r1", { what: "something else" }), ...posted("J4 r1")]);
    const engine = await panel(project);
    assert.match(row(engine, "J3 r1"), /more than once/);
    assert.equal(engine.button("read-J3-r1").props.disabled, true);
    assert.notEqual(engine.button("read-J4-r1").props.disabled, true);
    engine.button("read-J3-r1").props.on_click({ click_count: 1 }, engine.context("a click that got through"));
    await engine.settle();
    assert.deepEqual(marks(engine), []);
  });

  test("when it is not certain which log comes last, every button is off and the reason stands above them", async () => {
    const project = new Project("nettle", ["J3 r1", "J4 r1"].flatMap((key) => posted(key)));
    writeFileSync(join(project.logs, "worker-log-old.md"), "J9 closed · t9a\n");
    const engine = await panel(project);
    assert.match(engine.text, /worker-log-old\.md has no date in its name/);
    assert.deepEqual(reads(engine).map((b) => b.props.disabled), [true, true]);
  });

  test("a project without a log, or with two, is explained and offers to choose a folder", async () => {
    const engine = await panel(new Project("nettle"));
    assert.match(engine.text, /No run log for nettle/);
    assert.ok(engine.button("choose"));
    const twice = new Project("bramble", posted("J3 r1"), "docs/runs");
    writeFileSync(join(twice.root, LOG), "J1 closed · t1a\n");
    await engine.go({ terminal: "t9a", cwd: twice.root });
    assert.match(engine.text, /two places/);
    assert.equal(reads(engine).length, 0);
  });
});

describe("which project", () => {
  test("it follows the terminal, and stays when the panel is used", async () => {
    const one = new Project("nettle", posted("J3 r1")), two = new Project("bramble", posted("J9 r1"));
    const engine = await panel(one);
    assert.deepEqual(keys(engine), ["J3 r1"]);
    await engine.go({ terminal: "t9a", cwd: two.root });
    assert.deepEqual([keys(engine), /bramble/.test(words(engine.button("project")))], [["J9 r1"], true]);
    assert.equal(engine.button("project").props.tooltip, two.root);  // whole, where the name is cut short
    await engine.go({ terminal: null, cwd: null });  // the keyboard went to a panel
    assert.deepEqual(keys(engine), ["J9 r1"]);
  });

  test("a press on a row goes to the project the row came from, even as the terminal changes", async () => {
    const one = new Project("nettle", posted("J3 r1")), two = new Project("bramble", posted("J3 r1"));
    const engine = await panel(one);
    let let_go;
    engine.gate = (call) => (call.args.includes("--from") ? new Promise((resolve) => { let_go = resolve; }) : null);
    engine.focus = { terminal: "t9a", cwd: two.root };
    engine.draw();
    engine.press(engine.button("read-J3-r1"));  // nettle's rows are still the ones on screen
    engine.gate = null;
    await engine.settle({ held: true });
    let_go();
    await engine.settle();
    assert.deepEqual([one.reads.length, two.reads.length], [1, 0]);
    assert.deepEqual(two.guide, ["UNREAD J3 r1"]);
    assert.deepEqual(keys(engine), ["J3 r1"]);  // now bramble's, untouched
    assert.match(words(engine.button("project")), /bramble/);
  });

  test("a slow answer about the project before does not replace the one asked for since", async () => {
    const one = new Project("nettle", posted("J3 r1")), two = new Project("bramble", posted("J9 r1"));
    const engine = await panel(null, { focus: null });
    let let_go;
    engine.gate = (call) => (call.args.includes(one.root) ? new Promise((resolve) => { let_go = resolve; }) : null);
    engine.focus = { terminal: "t7p", cwd: one.root };
    engine.draw();
    await engine.settle({ held: true });
    engine.focus = { terminal: "t9a", cwd: two.root };
    engine.draw();
    await engine.settle({ held: true });
    let_go();
    await engine.settle();
    assert.deepEqual(keys(engine), ["J9 r1"]);
  });

  test("a terminal on another computer shows no results and says why", async () => {
    const project = new Project("nettle", posted("J3 r1"));
    const engine = await panel(project);
    await engine.go({ terminal: "shed/t2b", cwd: project.root });
    assert.match(engine.text, /on shed/);
    assert.equal(reads(engine).length, 0);
  });

  test("a worker's terminal in a project without a log shows the log of the terminal that started it", async () => {
    const root = new Project("nettle", posted("J3 r1")), other = new Project("bramble");
    const terminals = [{ address: "t9y", parent: "t9x", cwd: other.root }, { address: "t9x", parent: "t7p", cwd: other.root },
      { address: "t7p", parent: "t9y", cwd: root.root }, { address: "t1a", parent: "shed/t2b", cwd: other.root },
      { address: "shed/t2b", parent: null, cwd: root.root }];
    const engine = await panel(other, { focus: { terminal: "t9y", cwd: other.root }, terminals });
    assert.deepEqual([keys(engine), /nettle/.test(words(engine.button("project")))], [["J3 r1"], true]);
    await engine.click("read-J3-r1");
    assert.equal(root.reads.length, 1);
    await engine.go({ terminal: "t1a", cwd: other.root });  // started from another computer
    assert.match(engine.text, /No run log for bramble/);
  });

  test("before any terminal has been used it goes by the space that is showing", async () => {
    const project = new Project("nettle", posted("J3 r1"));
    const spaces = [{ id: "s0", active: false, folder: "/nowhere", machine: null }, { id: "s1", active: true, folder: project.root, machine: null }];
    assert.deepEqual(keys(await panel(null, { spaces })), ["J3 r1"]);
    assert.match((await panel(null)).text, /Click a terminal/);
  });

  test("a project named in the layout is kept to, whatever terminal is used", async () => {
    const one = new Project("nettle", posted("J3 r1")), two = new Project("bramble", posted("J9 r1"));
    const engine = await panel(two, { props: { project: one.root }, storage: { project: two.root } });
    assert.deepEqual(keys(engine), ["J3 r1"]);
    await engine.go({ terminal: "t9b", cwd: two.root });
    assert.deepEqual(keys(engine), ["J3 r1"]);
    await engine.click("project");
    assert.equal(engine.find("choose"), null);
  });

  test("a project chosen in the panel is kept, also the next time, until it follows the terminal again", async () => {
    const one = new Project("nettle", posted("J3 r1")), two = new Project("bramble", posted("J9 r1"));
    const engine = await panel(two);
    engine.picked = one.root;
    await engine.click("project");
    await engine.click("choose");
    assert.deepEqual(keys(engine), ["J3 r1"]);
    const again = await panel(two, { storage: Object.fromEntries(engine.storage) });
    assert.deepEqual(keys(again), ["J3 r1"]);
    await again.click("project");
    await again.click("follow");
    assert.deepEqual([keys(again), again.storage.size], [["J9 r1"], 0]);
  });

  test("closing the folder picker without choosing changes nothing", async () => {
    const engine = await panel(new Project("nettle", posted("J3 r1")));
    await engine.click("project");
    await engine.click("choose");
    assert.deepEqual([keys(engine), engine.storage.size], [["J3 r1"], 0]);
  });
});

describe("keeping up", () => {
  test("a line added to the log is shown, and other files in the project start nothing", async () => {
    const project = new Project("nettle", posted("J3 r1"));
    const engine = await panel(project);
    const asked = engine.execs.length;
    await engine.changed(join(project.root, "src", "main.gd"), join(project.root, "notes-worker-log.txt"));
    assert.equal(engine.execs.length, asked);
    project.add(...posted("J4 r1"));
    await engine.changed(project.log);
    assert.deepEqual(keys(engine), ["J3 r1", "J4 r1"]);
    assert.equal(engine.execs.length, asked + 1);
    await engine.changed(project.root);  // "refresh everything"
    assert.equal(engine.execs.length, asked + 2);
  });

  test("a line written after the log was read and before the watch began is shown too", async () => {
    const project = new Project("nettle", posted("J3 r1"));
    const engine = new Engine({ focus: { terminal: "t7p", cwd: project.root } });
    open.push(() => engine.close());
    engine.watchFolder_ = function (dir) {
      if (!this.watches.length) project.add(...posted("J4 r1"));
      return Engine.prototype.watchFolder_.call(this, dir);
    };
    await engine.open();
    assert.deepEqual(keys(engine), ["J3 r1", "J4 r1"]);
  });

  test("a line written while an answer is on its way is shown too", async () => {
    const project = new Project("nettle", posted("J3 r1"));
    const engine = await panel(project);
    let let_go;
    engine.late = () => new Promise((resolve) => { let_go = resolve; });
    for (const key of ["J4 r1", "J5 r1"]) {
      project.add(...posted(key));
      engine.watches.find((watch) => watch.open).end([project.log]);
      while (!let_go) await engine.settle({ held: true });
      engine.late = null;
      await engine.settle({ held: true });
    }
    let_go();
    await engine.settle();
    assert.deepEqual(keys(engine), ["J3 r1", "J4 r1", "J5 r1"]);
  });

  test("a result that arrives while the pointer is on the list goes below the others", async () => {
    const project = new Project("nettle", [result("J2 r1"), ...posted("J3 r1")]);
    const engine = await panel(project);
    await engine.hover(true);
    project.add("J2 r1 reported · 28 Dec");
    await engine.changed(project.log);
    assert.deepEqual(keys(engine), ["J3 r1", "J2 r1"]);
    await engine.hover(false);
    await engine.command("refresh");
    assert.deepEqual(keys(engine), ["J2 r1", "J3 r1"]);
  });

  test("it watches one folder at a time, and looks by itself when it cannot watch", async () => {
    const one = new Project("nettle", posted("J3 r1")), two = new Project("bramble", posted("J9 r1"));
    const engine = await panel(one);
    await engine.go({ terminal: "t9a", cwd: two.root });
    assert.deepEqual(engine.watches.filter((w) => w.open).map((w) => w.dir), [two.root]);
    const blind = new Engine({ focus: { terminal: "t7p", cwd: one.root } });
    open.push(() => blind.close());
    blind.canWatch = false;
    await blind.open();
    await blind.go({ terminal: "t9a", cwd: two.root });
    await blind.go({ terminal: "t7p", cwd: one.root });  // back before it was time to look again
    one.add(...posted("J4 r1"));
    const asked = blind.execs.length;
    await blind.elapse(60000);
    assert.deepEqual([keys(blind), blind.execs.length], [["J3 r1", "J4 r1"], asked + 1]);
  });

  test("a log that is gone for a moment, as when an editor replaces it, comes back by itself", async () => {
    const project = new Project("nettle", posted("J3 r1"));
    const engine = await panel(project);
    const before = project.text;
    rmSync(project.log);
    await engine.changed(project.log);
    assert.match(engine.text, /No run log for nettle/);
    writeFileSync(project.log, before);
    await engine.changed(project.log);
    assert.deepEqual(keys(engine), ["J3 r1"]);
    assert.equal(engine.watches.filter((w) => w.open).length, 1);
  });

  test("a quiet panel draws nothing, because every redraw is of the whole window", async () => {
    const project = new Project("nettle", posted("J3 r1"));
    const engine = await panel(project);
    const drawn = engine.draws;
    await engine.changed(join(project.root, "src", "main.gd"));
    await engine.hover(true);
    await engine.hover(false);
    await engine.changed(project.log);  // touched, with nothing new in it
    assert.equal(engine.draws, drawn);
  });

  test("being checked by herdr-app starts nothing", async () => {
    const project = new Project("nettle", posted("J3 r1"));
    const engine = await panel(project, { checking: true });
    assert.deepEqual([engine.execs, engine.watches, engine.timers], [[], [], []]);
  });
});

describe("by keyboard and by screen reader", () => {
  test("the focus command goes to the first result; arrows and Tab move, Enter marks, Escape goes back to the terminal", async () => {
    const project = new Project("nettle", ["J3 r1", "J4 r1", "J5 r1"].flatMap((key) => posted(key)));
    const engine = await panel(project);
    const on = () => walk(engine.tree).find((el) => el.props.track_focus?.is_focused())?.props.id;
    await engine.command("focus");
    assert.equal(on(), "read-J3-r1");
    await engine.key("down");
    assert.equal(on(), "read-J4-r1");
    assert.equal(engine.find("results").kids[engine.view.scroll.to], engine.find("row-J4-r1"));  // scrolled to
    await engine.key("enter");
    assert.deepEqual(project.guide, ["UNREAD J3 r1", "UNREAD J5 r1"]);
    assert.equal(on(), "hm-catchup");  // not on the next result, so Enter twice marks one
    await engine.key("enter");
    assert.equal(project.reads.length, 1);
    await engine.key("tab");
    assert.equal(on(), "read-J5-r1");
    await engine.key("up");
    assert.equal(on(), "read-J3-r1");
    await engine.key("shift-tab");
    assert.equal(on(), "refresh");
    await engine.key("escape");
    assert.deepEqual(engine.ran.at(-1), ["pane.focus", { terminal: "t7p" }]);
    assert.deepEqual(order(engine), ["J3 r1", "J5 r1"]);
  });

  test("every control has a name that starts with the words on it, and each I read it names its own result", async () => {
    const engine = await panel(new Project("nettle", [...posted("J3 r1", { what: "lamps" }), ...posted("J3 r2", { what: "lamps in rain" })]));
    await engine.click("project");
    assert.deepEqual(reads(engine).map((b) => b.props.accessibility_label), ["I read it: J3 r1, lamps", "I read it: J3 r2, lamps in rain"]);
    for (const button of engine.buttons) {
      assert.ok(button.props.accessibility_label, `${button.props.id} has no name`);
      const first = words(button).split("\n")[0];
      if (/[a-z]/i.test(first)) assert.ok(button.props.accessibility_label.startsWith(first), `${button.props.accessibility_label} / ${first}`);
      assert.ok(button.props.focus, `${button.props.id} does not show that it has the keyboard`);
    }
  });

  test("opened over the window, it takes the keyboard and Escape closes it", async () => {
    const engine = await panel(new Project("nettle", posted("J3 r1")), { props: { overlay: "o1" } });
    assert.ok(engine.keyboard);
    await engine.key("escape");
    assert.deepEqual(engine.ran.at(-1), ["overlay.close", { id: "o1" }]);
  });
});

describe("folded away", () => {
  /** A column like the person's: Desk, which folds by itself, over Catch Up, and two panels of a fixed height below them. */
  const column = ({ size = { weight: 1 }, desk = { weight: 1 }, props = {}, type = "column", more = [] } = {}) => ({ id: "root", type: "row", children: [
    { id: "main", type: "block", content: { tab: "active" }, size: { weight: 1 } },
    { id: "right", type, size: { px: 402 }, children: [
      { id: "desk", type: "block", content: { mod: "desk" }, size: desk, min: 32 }, { id: "catch-up", type: "block", content: { mod: "hm-catchup", props }, size, min: 32 }, ...more,
      { id: "usage", type: "block", content: { mod: "usage" }, size: { px: 174 } }, { id: "macros", type: "block", content: { mod: "macros" }, size: { px: 146 } }] }] });
  const sizes = (engine) => Object.fromEntries(nodes(engine.layout).filter((node) => node.content).map((node) => [node.id, node.size]));
  /** How high each block of the column is, by Herdr's rule: what the fixed ones leave is shared by weight. */
  const heights = (engine, all = 1209) => {
    const blocks = nodes(engine.layout).find((node) => node.id === "right").children, sum = (list, of) => list.reduce((n, { size }) => n + (size[of] ?? 0), 0);
    return Object.fromEntries(blocks.map(({ id, size }) => [id, size.px ?? (all - sum(blocks, "px")) * size.weight / sum(blocks, "weight")]));
  };
  const resized = (engine) => engine.ran.filter(([name]) => name === "layout.resize").map(([, args]) => args);
  const fold = (engine) => engine.button("fold");
  const on = (engine) => walk(engine.tree).find((el) => el.props.track_focus?.is_focused())?.props.id;

  test("Hide leaves one line of the panel, Show brings it back with the share it had, and nothing else changes", async () => {
    const project = new Project("nettle", [...posted("J3 r1"), result("J4 r1")]), before = project.files;
    const engine = await panel(project, { layout: column({ size: { weight: 1.4 }, desk: { weight: 0.6 } }) }), was = sizes(engine);
    assert.equal(words(fold(engine)), "Hide");
    await engine.click("fold");
    assert.deepEqual(sizes(engine), { ...was, "catch-up": { px: 32 } });
    assert.deepEqual([engine.find("results"), engine.buttons.map((b) => b.props.id)], [null, ["fold"]]);
    assert.match(engine.text, /^▸\nCatch Up\nnettle\n1 unread · 1 pending\nShow$/);
    assert.equal(fold(engine).props.size_full, true);  // a press anywhere on the line opens it
    await engine.click("fold");
    assert.deepEqual(sizes(engine), was);
    assert.deepEqual([keys(engine), words(fold(engine))], [["J3 r1"], "Hide"]);
    assert.deepEqual(resized(engine), [{ id: "catch-up", px: 32 }, { id: "catch-up", weight: 1.4 }]);
    assert.deepEqual(project.files, before);
  });

  test("Show is there whether Desk is open or folded, and what is open gets the height that is left", async () => {
    const line = { px: 32 }, share = { weight: 1 };
    for (const [desk, size, high] of [[share, share, [444.5, 444.5]], [line, share, [32, 857]], [share, line, [857, 32]], [line, line, [32, 32]]]) {
      const engine = await panel(new Project("nettle", posted("J3 r1")), { layout: column({ desk, size }) });
      const { desk: above, "catch-up": mine, usage, macros } = heights(engine);
      assert.deepEqual([[above, mine], usage, macros], [high, 174, 146]);
      assert.equal(words(fold(engine)).split("\n").at(-1), size === line ? "Show" : "Hide");
      if (size !== line) await engine.click("fold");
      await engine.click("fold");
      assert.deepEqual(sizes(engine), { ...sizes(engine), desk, "catch-up": share });  // Desk keeps the size it had
      assert.ok(engine.find("results"));
    }
  });

  test("a height that somebody dragged is given back as it was, and one nobody remembers is a full share", async () => {
    const project = new Project("nettle", posted("J3 r1"));
    const dragged = await panel(project, { layout: column({ size: { px: 300 } }) });
    await dragged.click("fold");
    await dragged.click("fold");
    assert.deepEqual(sizes(dragged)["catch-up"], { px: 300 });
    const forgotten = await panel(project, { layout: column({ size: { px: 32 } }) });
    await forgotten.click("fold");
    assert.deepEqual(sizes(forgotten)["catch-up"], { weight: 1 });
  });

  test("the size is all that says it is folded: it is after a restart, and dragged open it is a panel again", async () => {
    const project = new Project("nettle", posted("J3 r1")), first = await panel(project, { layout: column({ size: { weight: 2 } }) });
    await first.click("fold");
    const again = await panel(project, { layout: first.layout, shared: Object.fromEntries(first.shared) });
    assert.equal(again.find("results"), null);
    await again.click("fold");
    assert.deepEqual(sizes(again)["catch-up"], { weight: 2 });
    const open = await panel(project, { layout: column({ size: { px: 200 } }) });
    assert.deepEqual([keys(open), words(fold(open))], [["J3 r1"], "Hide"]);
  });

  test("while it is folded it still counts what is new, also under the pointer", async () => {
    const project = new Project("nettle", posted("J3 r1"));
    const engine = await panel(project, { layout: column() });
    await engine.hover(true);
    await engine.click("fold");
    assert.match(engine.text, /\n1 unread\n/);
    project.add(...posted("J5 r1"));
    await engine.changed(project.log);
    assert.match(engine.text, /\n2 unread\n/);
    assert.match(fold(engine).props.accessibility_label, /2 unread/);
    await engine.click("fold");
    assert.deepEqual(keys(engine), ["J3 r1", "J5 r1"]);
  });

  test("the second click of a double click does not undo the first", async () => {
    const engine = await panel(new Project("nettle", posted("J3 r1")), { layout: column() });
    engine.press(fold(engine));
    engine.draw();
    engine.press(fold(engine), 2);
    await engine.settle();
    assert.deepEqual([resized(engine).length, engine.find("results")], [1, null]);
  });

  test("a click leaves the keyboard in the terminal", async () => {
    const engine = await panel(new Project("nettle", posted("J3 r1")), { layout: column() });
    for (let i = 0; i < 2; i++) {
      await engine.click("fold");
      assert.equal(engine.keyboard, null);
    }
  });

  test("by keyboard it folds and opens in the same place, and Escape goes back to the terminal", async () => {
    const engine = await panel(new Project("nettle", posted("J3 r1")), { layout: column() });
    await engine.command("focus");
    await engine.key("shift-tab");
    await engine.key("shift-tab");
    assert.equal(on(engine), "fold");
    await engine.key("enter");
    assert.deepEqual([on(engine), engine.find("results")], ["fold", null]);
    await engine.key("down");
    await engine.key("space");
    assert.deepEqual([on(engine), keys(engine)], ["fold", ["J3 r1"]]);
    await engine.command("toggle");
    await engine.key("escape");
    assert.deepEqual(engine.ran.at(-1), ["pane.focus", { terminal: "t7p" }]);
  });

  test("the command folds and opens it too, and does not leave the keyboard on something that is gone", async () => {
    const engine = await panel(new Project("nettle", posted("J3 r1")), { layout: column() });
    await engine.command("focus");
    assert.equal(on(engine), "read-J3-r1");
    await engine.command("toggle");
    assert.deepEqual([on(engine), engine.find("results")], ["fold", null]);
    await engine.command("toggle");
    assert.deepEqual([keys(engine), sizes(engine)["catch-up"]], [["J3 r1"], { weight: 1 }]);
    await engine.command("toggle");
    await engine.command("focus");  // there is one thing to go to
    assert.equal(on(engine), "fold");
  });

  test("a reason why nothing is shown is not hidden by folding", async () => {
    const engine = await panel(new Project("bramble"), { layout: column({ size: { px: 32 } }) });
    assert.match(engine.text, /^▸\nCatch Up\nNo run log for bramble/);
  });

  test("only a copy with a block of its own in a column can be folded", async () => {
    const project = new Project("nettle", posted("J3 r1")), other = { id: "other", type: "block", size: { weight: 1 }, content: { mod: "hm-catchup", props: {} } };
    for (const [why, options] of Object.entries({
      "it is a dialog": { layout: column(), props: { overlay: "o1" } },
      "there is no block": { layout: column({ props: { project: "/elsewhere" } }) },
      "a column would be a line": { layout: column({ type: "row" }) },
      "a stack has no heights": { layout: column({ type: "stack" }) },
      "two blocks look the same from in here": { layout: column({ more: [other] }) },
      "Herdr has no layout to show": {},
    })) {
      const engine = await panel(project, { spaces: [{ active: true, folder: project.root }], ...options });  // a dialog has the keyboard, so it goes by the space
      assert.equal(engine.find("fold"), null, why);
      await engine.command("toggle");
      assert.deepEqual([keys(engine), resized(engine)], [["J3 r1"], []], why);
    }
  });

  test("of two blocks for different projects each folds its own", async () => {
    const nettle = new Project("nettle", posted("J3 r1")), bramble = new Project("bramble", posted("J9 r1")), props = { project: bramble.root };
    const more = [{ id: "other", type: "block", size: { weight: 1 }, min: 32, content: { mod: "hm-catchup", props } }];
    const engine = await panel(nettle, { props, layout: column({ props: { project: nettle.root }, more }) });
    assert.deepEqual(keys(engine), ["J9 r1"]);
    await engine.click("fold");
    assert.deepEqual([sizes(engine)["catch-up"], sizes(engine).other], [{ weight: 1 }, { px: 32 }]);
  });
});

describe("text nobody vouches for", () => {
  test("it is drawn as plain text: no hidden characters, no endless lines, nothing carried out", async () => {
    const trap = join(tmpdir(), `hm-trap-${process.pid}`);
    const project = new Project("nettle", [
      ...posted("J3 r1", { what: `\u202egnp.exe\u202c \u001b[31mred\u0007 \u200b**bold** <img src=x> [a](http://x.invalid) $(touch ${trap}) \`touch ${trap}\`; touch ${trap}`,
        see: "x".repeat(60000), needs: `"; touch ${trap} #`, next: `${"n".repeat(399)}\u{1f469}${"n".repeat(50)}` }),
      `J5 closed · \u2066${"y".repeat(60000)}`]);
    const engine = await panel(project);
    for (const text of walk(engine.tree).flatMap((el) => el.kids.filter((kid) => typeof kid === "string"))) {
      assert.doesNotMatch(text, /[\p{Cc}\p{Bidi_Control}\u200b\u2028\u2029]/u);
      assert.ok([...text].length < 450, `${[...text].length} characters in one piece`);
      assert.ok(text.isWellFormed(), "a character was cut in half");
    }
    assert.match(row(engine, "J3 r1"), /x{400}… \(cut short here, not in the log\)/);
    assert.match(row(engine, "J3 r1"), /\*\*bold\*\* <img src=x>/);
    assert.ok(!engine.button("read-J3-r1").props.accessibility_label.includes("\u202e"));
    await engine.click("read-J3-r1");
    assert.equal(project.reads.length, 1);
    assert.equal(existsSync(trap), false);
    assert.ok(engine.execs.every((call) => call.command === "python3" && !call.args.some((arg) => arg.includes("trap"))));
  });
});
