// The dashboard, opened and pressed: `node --test integrations/herdr-catchup/tests/dashboard.test.mjs`. No window and no install.
// It is the Catch Up panel for a block of the layout that names a dashboard file: one card for each subject. main.js, dashboard.js
// and the three helpers run for real on projects made for a test. `open` and `glow` are stand-ins that only write down how they
// were called.

import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import { appendFileSync, chmodSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { afterEach, describe, test } from "node:test";

import { Engine, cardId, walk, words } from "./engine.mjs";

const now = new Date();
const dated = (date) => `worker-log-${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}.md`;
const LOG = dated(now), EARLIER = dated(new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1));
const READ = (key) => new RegExp(`^${key} read · "I read it" \\(the person, \\d{1,2} [A-Z][a-z]{2} \\d\\d:\\d\\d via Herdr panel\\)$`);

const closers = [];
afterEach(() => { for (const close of closers.splice(0)) close(); });

const result = (key, { what = `what ${key} did`, see = "docs/a.png", needs = "nothing", next = "join it to main", subject, tell } = {}) =>
  `${key} result · stage: branch · what: ${what} · see: ${see} · needs you: ${needs} · next: ${next}${subject ? ` · subject: ${subject}` : ""}${tell ? ` · tell: ${tell}` : ""}`;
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
  get marked() { return this.reads.map((line) => line.split(" read ")[0]); }
}

const PAGE = { label: "Compare 2 with 1", path: "gallery/lamps/2--vs-1.html" };
const REPORT = { label: "Report", path: "jobs/j3-lamps/docs/report.md" };
const GALLERY = { label: "Gallery", path: "gallery/nettle.html" };
const NETTLE = { subjects: { Nettle: { about: "Small rally car", also: ["Thornback"], open: [GALLERY] } } };

/** A card that has everything: a question with a page, a report and a folder, and a page of its own. */
function lamps(...more) {
  const project = new Project([...posted("J3 r1", { what: "the lamps match your sheet, in rain too", needs: "D4, shape 1 or 2", next: "paint it", tell: "decide" }), ...more],
    { J3: { subject: "Nettle", kind: "Car model", open: [PAGE, REPORT] } }, NETTLE);
  for (const { path } of [PAGE, REPORT, GALLERY]) project.put(path);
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
const list = (engine) => engine.find("results").kids;
const nameOf = (kid) => words(walk(kid).find((el) => el.props.id === kid.props.id.replace("card", "name")));
/** The names of the cards in each part of the list that is there, in the order drawn. */
function board(engine) {
  const found = {};
  let at;
  for (const kid of list(engine)) {
    const part = walk(kid).map((el) => el.props.id).find((id) => ["needs", "ready", "unsorted", "work", "past"].includes(id));
    if (part) found[at = part] = [];
    else if (/^card-/.test(kid.props.id)) found[at].push(nameOf(kid));
  }
  return found;
}
/** Everything of one card, as if it were one element. The list has its rows one below the other. */
function card(engine, name) {
  const kids = list(engine), from = kids.findIndex((kid) => kid.props.id === `card-${cardId(name)}`), group = engine.element("card");
  assert.ok(from >= 0, `no card “${name}” in:\n${engine.text}`);
  for (const kid of [kids[from], ...kids.slice(from + 1, kids.findIndex((kid, i) => i > from && !/^(row|foot)-/.test(kid.props.id)) >>> 0)]) group.child(kid);
  return group;
}
const say = (engine, name) => words(card(engine, name));
const open = (engine, name) => walk(card(engine, name)).map((el) => el.props.id).filter((id) => /^row-/.test(id)).map((id) => id.slice(4).replace("-", " "));
const row = (engine, key) => words(engine.find(`row-${key.replaceAll(" ", "-")}`));
const under = (engine, at) => (/^(found )?J\d+ r\d+$/.test(at) ? engine.find(`row-${at.replaceAll(" ", "-")}`) : card(engine, at));
const labels = (engine, at) => walk(under(engine, at)).filter((el) => el.kind === "Button" && !/^(show|past)-/.test(el.props.id)).map(words);
/** The button of a row, or of a card, with these words on it. */
const by = (engine, at, label) => {
  const found = walk(under(engine, at)).filter((el) => el.kind === "Button" && words(el) === label);
  assert.equal(found.length, 1, `${found.length} buttons say “${label}” in:\n${labels(engine, at).join("\n")}`);
  return found[0];
};
const press = async (engine, at, label) => { engine.press(by(engine, at, label)); await engine.settle(); };
const unfold = (engine, key) => engine.click(`show-${key.replaceAll(" ", "-")}`);
const history = (engine, name) => engine.click(`past-${cardId(name)}`);
const tick = (engine, name) => engine.button(`read-${cardId(name)}`);
const helpers = (engine) => engine.execs.map((call) => call.args[3].split("/").at(-1) + " " + call.args[4]);
const on = (engine) => walk(engine.tree).find((el) => el.props.track_focus?.is_focused())?.props.id;
const style = (el, name) => { const seen = {}; const note = new Proxy({}, { get: (_, prop) => (...args) => { seen[prop] = args[0] ?? true; return note; } }); el.props[name]?.(note); return seen; };

describe("the cards", () => {
  test("without a dashboard file in the layout nothing is different", async () => {
    const project = lamps();
    const engine = await dashboard(project, { props: { project: project.root } });
    assert.deepEqual(ids(engine, "read-").map((id) => words(engine.button(id))), ["I read it"]);
    assert.deepEqual([ids(engine, "show-"), helpers(engine).every((call) => call === "catchup.py list")], [[], true]);
    assert.match(row(engine, "J3 r1"), /Stage\nbranch/);
  });

  test("everything about one subject is on one card, with what is open on it, the newest first", async () => {
    const project = lamps(...posted("J5 r1", { what: "two horns to try", subject: "nettle", tell: "ready" }), ...posted("J6 r1", { subject: "Nettle", tell: "history" }),
      ...posted("J7 r1", { subject: "Gorse", tell: "ready" }));
    const engine = await dashboard(project);
    assert.deepEqual(board(engine), { needs: ["Nettle"], ready: ["Gorse"], past: [] });
    assert.deepEqual(open(engine, "Nettle"), ["J5 r1", "J3 r1"]);
    assert.match(say(engine, "Nettle"), /^Nettle\nSmall rally car\n✓\n▸\nReady to try\nJ5 r1\n.*\ntwo horns to try\n▸\nDecide\nJ3 r1\n.*\nthe lamps match your sheet, in rain too\nD4, shape 1 or 2\nCompare 2 with 1\nGallery\nDiscuss\n▸\nHistory\n1 worker result$/);
    assert.doesNotMatch(say(engine, "Nettle"), /J6|paint it|docs\/a\.png/);
    assert.deepEqual([...new Set(helpers(engine))], ["subjects.py show"]);
  });

  test("what the root wrote for the card is what it says, with the log's own words one press away", async () => {
    const project = lamps("J3 r1 tell · decide · Approve the lamps");
    const engine = await dashboard(project);
    assert.match(row(engine, "J3 r1"), /\nApprove the lamps\nCompare 2 with 1\nGallery\nDiscuss$/);
    await unfold(engine, "J3 r1");
    assert.match(row(engine, "J3 r1"), /\nApprove the lamps\n[\s\S]*What\nthe lamps match your sheet, in rain too[\s\S]*Needs you\nD4, shape 1 or 2/);
  });

  test("a card is where its most pressing result belongs, and a job that nobody sorted is a card by itself", async () => {
    const project = new Project([...posted("J1 r1", { subject: "Bramble", tell: "issue" }), ...posted("J2 r1", { subject: "Gorse", tell: "ready" }), ...posted("J4 r1"),
      ...posted("J5 r1", { needs: "D5" }), ...posted("J6 r1", { subject: "Heather", tell: "blocked" }), ...posted("J7 r1", { subject: "Sloe", tell: "history" })], { J4: { kind: "Horn" } });
    const engine = await dashboard(project);
    assert.deepEqual(board(engine), { needs: ["Heather", "J5", "Bramble"], ready: ["Gorse"], unsorted: ["J4"], past: [] });
    assert.deepEqual(["needs", "ready", "unsorted"].map((id) => words(engine.find(id))), ["Needs you\n3", "Ready to try\n1", "Not sorted yet\n1"]);
    assert.deepEqual(["Heather", "J5", "Bramble", "J4"].map((name) => say(engine, name).split("▸\n")[1].split("\n")[0]), ["Blocked", "Question", "Problem", "Result"]);
    assert.match(say(engine, "J4"), /^J4\nHorn\n/);
  });

  test("a result that is not posted yet says so and cannot be ticked", async () => {
    const engine = await dashboard(new Project([result("J4 r1", { subject: "Nettle", tell: "ready", next: "post it" })]));
    assert.match(row(engine, "J4 r1"), /not posted yet/);
    assert.deepEqual(ids(engine, "read-"), []);
    await unfold(engine, "J4 r1");
    assert.match(row(engine, "J4 r1"), /Next\npost it/);
  });

  test("when nothing is open that is said", async () => {
    const engine = await dashboard(new Project([result("J4 r1", { subject: "Nettle", tell: "history" })]));
    assert.match(engine.text, /Nothing here waits for you/);
    assert.deepEqual(board(engine), { past: [] });
  });

  // A button costs Herdr about a fifth of a millisecond, and it stops a drawing after about 50.
  const few = (engine) => assert.ok(engine.buttons.length <= 135, `${engine.buttons.length} buttons`);
  const many = (n, more) => Array.from({ length: n }, (_, i) => posted(`J${i + 1} r1`, more)).flat();

  test("a very long list stops where a drawing would take too long, says how much is left, and has the questions at the top", async () => {
    const engine = await dashboard(new Project([...many(70), ...posted("J99 r1", { needs: "which one" })]));
    few(engine);
    const drawn = list(engine).filter((kid) => /^row-/.test(kid.props.id)).length;
    assert.ok(drawn >= 20, `${drawn} results`);
    assert.deepEqual([board(engine).needs, board(engine).unsorted.length], [["J99"], drawn - 1]);
    assert.match(engine.text, new RegExp(`${71 - drawn} more, shown as you mark these read`));
  });

  test("a card with more than fits ticks only what it shows", async () => {
    const project = new Project(many(130, { subject: "Nettle", tell: "ready" })), engine = await dashboard(project);
    few(engine);
    const drawn = open(engine, "Nettle");
    assert.ok(drawn.length >= 60 && drawn.length < 130, `${drawn.length} results`);
    await engine.click(`read-${cardId("Nettle")}`);
    assert.deepEqual(project.marked, drawn);
    await engine.hover(false);
    assert.equal(open(engine, "Nettle")[0], `J${130 - drawn.length} r1`);
  });

  test("however long the list is, there is room to search below it", async () => {
    const engine = await dashboard(new Project([...many(70), ...posted("J80 r1", { subject: "Nettle", tell: "history" })]));
    await engine.click("past");
    assert.deepEqual(board(engine).past, ["Nettle"]);
    await engine.type("did");
    const found = ids(engine, "show-found-").length;
    assert.ok(found >= 30, `${found} found`);
    few(engine);
  });

  test("a long history and a search that finds a lot stop there too, whatever is folded out", async () => {
    const project = new Project(many(130, { subject: "Nettle", tell: "history" }), { J130: { open: [PAGE, REPORT] } }), engine = await dashboard(project);
    project.put(PAGE.path); project.put(REPORT.path);
    await engine.click("past");
    await history(engine, "Nettle");
    few(engine);
    assert.match(engine.text, /\d+ older ones are not shown here\. A search finds them/);
    for (let n = 130; n > 120; n--) await engine.click(`show-J${n}-r1`);
    few(engine);
    const last = open(engine, "Nettle").at(-1);
    await unfold(engine, last);  // it is not pushed off the list by what it shows now
    assert.match(row(engine, last), /Next\njoin it to main/);
    few(engine);
    await engine.type("did");
    few(engine);
    assert.match(engine.text, /\d+ more\. Another word finds fewer/);
  });
});

describe("the projects", () => {
  const two = (...more) => new Project([...posted("J1 r1", { subject: "Nettle", tell: "decide" }), ...posted("J2 r1", { subject: "Panel", tell: "ready" }), ...posted("J4 r1", { subject: "Guide", tell: "decide" }), ...more],
    {}, { views: [{ name: "Rally" }, { name: "Tools" }], subjects: { Panel: { view: "Tools" }, Guide: { view: "Tools" } } });

  test("each has a tab with the number of its open cards, and the first one opens at every start", async () => {
    for (let start = 0; start < 2; start++) {
      const engine = await dashboard(two());
      assert.deepEqual(ids(engine, "tab-").map((id) => words(engine.button(id))), ["Rally\n1", "Tools\n2"]);
      assert.deepEqual(board(engine), { needs: ["Nettle"] });
      await engine.click("tab-1");
    }
  });

  test("a press on a tab shows that project and nothing of the others, and writes nothing", async () => {
    const project = two("J5 dispatched · t5", "J5 subject · Panel", "J6 dispatched · t6", result("J7 r1", { subject: "Guide", tell: "history" })), before = project.text;
    const engine = await dashboard(project);
    await engine.click("work");
    assert.match(engine.text, /J6/);
    assert.doesNotMatch(engine.text, /Panel|Guide|J5/);
    await engine.click("tab-1");
    assert.deepEqual(board(engine), { needs: ["Guide"], ready: ["Panel"], work: [], past: [] });
    assert.match(engine.text, /J5/);
    assert.doesNotMatch(engine.text, /Nettle|J6/);
    assert.deepEqual(["tab-0", "tab-1"].map((id) => engine.button(id).props.accessibility_label), ["Rally, 1 open. Show this project", "Tools, 2 open. Shown now"]);
    assert.equal(project.text, before);
  });

  test("a project that has just one has no tabs", async () => {
    const engine = await dashboard(lamps());
    assert.deepEqual(ids(engine, "tab-"), []);
  });
});

describe("a project with a log of its own in one of the views", () => {
  const SORTED = { views: [{ name: "Rally" }, { name: "Tools", file: "tools.json" }], subjects: { Nettle: {}, Panel: { view: "Tools" } } };
  /** The log and the dashboard file of the tools, beside a project that has some older results about them in its own log. */
  function tools(project, lines = [], jobs = {}, more = {}) {
    const root = join(project.dir, "tools"), other = Object.assign(Object.create(Project.prototype), { dir: project.dir, root, log: join(root, LOG), file: join(project.dir, "tools.json") });
    mkdirSync(root, { recursive: true });
    if (lines.length) other.add(...lines);
    other.declare(jobs, { controller: undefined, ...more });
    return other;
  }
  const panel = (...lines) => new Project([...posted("J3 r1", { what: "the panel folds away", subject: "Panel", tell: "ready" }), ...lines], {}, SORTED);
  const other = (name) => `1 ${name}`;  // its cards are called that in the ids, unless they are also this project's

  test("its cards stand beside those that were there, and a tick is written in the log the result is from", async () => {
    const project = panel(...posted("J5 r1", { subject: "Nettle", tell: "ready" })), own = tools(project, posted("J3 r1", { what: "the guide has pictures", subject: "Guide", tell: "ready" }));
    const engine = await dashboard(project), text = project.text;
    assert.deepEqual([board(engine), words(engine.find("tabs"))], [{ ready: ["Nettle"] }, "Rally\n1\nTools\n2"]);
    await engine.click("tab-1");
    assert.deepEqual(board(engine).ready.sort(), ["Guide", "Panel"]);
    await engine.click("show-1-J3-r1");  // and not the other J3 r1
    assert.match(say(engine, other("Guide")), /the guide has pictures[\s\S]*Stage\nbranch/);
    assert.doesNotMatch(say(engine, "Panel"), /Stage/);
    await engine.click(`read-${cardId(other("Guide"))}`);
    assert.deepEqual([own.marked, project.text], [["J3 r1"], text]);
    assert.match(own.reads[0], READ("J3 r1"));
    await engine.click(`read-${cardId("Panel")}`);
    assert.deepEqual([own.marked, project.marked], [["J3 r1"], ["J3 r1"]]);
  });

  test("a card with results from both is marked in both, and what one of them refuses is not marked and is said", async () => {
    const project = panel(), own = tools(project, posted("J3 r1", { what: "it shows both logs", needs: "D4, which one", subject: "panel", tell: "decide" }));
    const engine = await dashboard(project);
    await engine.click("tab-1");
    assert.deepEqual([board(engine), open(engine, "Panel").sort()], [{ needs: ["Panel"] }, ["1 J3-r1", "J3 r1"]]);
    await engine.hover(true);
    own.add("J3 r1 tell · decide · which of three");  // since it was drawn
    await engine.click(`read-${cardId("Panel")}`);
    assert.deepEqual([own.marked, project.marked], [[], ["J3 r1"]]);
    assert.match(say(engine, "Panel"), /changed after you were shown it/);
    assert.deepEqual(ids(engine, "read-"), [`read-${cardId("Panel")}`]);  // for the one that is still unread
    await engine.hover(false);
    await engine.click(`read-${cardId("Panel")}`);
    assert.deepEqual([own.marked, project.marked, open(engine, "Panel")], [["J3 r1"], ["J3 r1"], ["1 J3-r1"]]);
    assert.match(say(engine, "Panel"), /J3 r1 stays here until you answer it/);
  });

  test("what can be opened and started is what its own file says", async () => {
    const project = panel(), launch = project.launcher("jobs/tools-try"), of = (path) => ({ label: "Page", path });
    for (const path of ["gallery/old.html", "gallery/new.html", "gallery/panel.html", "gallery/pictures.html"]) project.put(path);
    project.declare({ J3: { open: [of("gallery/old.html")] } }, { ...SORTED, subjects: { ...SORTED.subjects, Panel: { view: "Tools", open: [{ label: "Panel", path: "gallery/panel.html" }] } } });
    tools(project, [...posted("J3 r1", { subject: "Guide", tell: "ready" }), ...posted("J4 r1", { subject: "Panel", tell: "ready" })],
      { J3: { open: [of("gallery/new.html")], launch: [launch] } }, { subjects: { PANEL: { open: [{ label: "Pictures", path: "gallery/pictures.html" }] } } });
    const engine = await dashboard(project);
    await engine.click("tab-1");
    await press(engine, other("Guide"), "Page");
    await press(engine, "Panel", "Page");
    await press(engine, "Panel", "Panel");
    await press(engine, "Panel", "Pictures");
    assert.deepEqual(engine.opened, ["new", "old", "panel", "pictures"].map((name) => ["open", join(project.dir, `gallery/${name}.html`)]));
    await press(engine, other("Guide"), "Launch: drive all four builds");
    const [[, tab]] = engine.ran;
    assert.equal(tab.argv[tab.argv.indexOf("--file") + 1], join(project.dir, "tools.json"));
  });

  test("Discuss says which log a number is from, and goes to the controller its file names, or else to this one's", async () => {
    const project = panel(), own = tools(project, [...posted("J3 r1", { subject: "Panel", tell: "decide" }), ...posted("J9 r1")]);
    const engine = await dashboard(project, { terminals: [CONTROLLER(project), { address: "t9x", state: "live", cwd: own.root }], agents: [{ address: "t7p", status: "idle" }, { address: "t9x", status: "idle" }] });
    await engine.click("tab-1");
    await press(engine, "Panel", "Discuss");
    assert.match(engine.clipboard, /^About Panel \((J3 r1, J3 r1 in the log of tools|J3 r1 in the log of tools, J3 r1)\): $/);
    await press(engine, other("J9"), "Discuss");
    assert.equal(engine.clipboard, "About J9 r1 in the log of tools: ");
    await engine.elapse(200);
    assert.equal(engine.pasted.at(-1).into, "t7p");
    own.declare({}, { controller: "t9x" });
    await engine.click("refresh");
    await engine.elapse(5000);
    await press(engine, other("J9"), "Discuss");
    await engine.elapse(200);
    assert.equal(engine.pasted.at(-1).into, "t9x");
  });

  test("it looks again when either log changes, and a log that is begun later shows up by itself", async () => {
    const project = panel(), own = tools(project), runs = join(own.root, "docs", "runs");
    const engine = await dashboard(project), dirs = () => engine.watches.filter((watch) => watch.open).map((watch) => watch.dir).sort();
    await engine.click("tab-1");
    await engine.hover(false);
    assert.deepEqual([board(engine), dirs()], [{ ready: ["Panel"] }, [project.root, own.root]]);
    assert.doesNotMatch(engine.text, /No run log|not there|just now/);  // which is no trouble
    mkdirSync(runs, { recursive: true });
    own.log = join(runs, LOG);
    own.add(...posted("J1 r1", { subject: "Guide", tell: "decide" }));
    await engine.changed(own.log);
    assert.deepEqual([board(engine), dirs()], [{ needs: ["Guide"], ready: ["Panel"] }, [project.root, runs]]);
    own.add(...posted("J2 r1", { subject: "Guide", tell: "decide" }));
    await engine.changed(own.log);
    assert.deepEqual(open(engine, other("Guide")), ["1 J2-r1", "1 J1-r1"]);
    project.add(...posted("J8 r1", { subject: "Panel", tell: "ready" }));
    await engine.changed(project.log);
    assert.deepEqual(open(engine, "Panel"), ["J8 r1", "J3 r1"]);
    project.declare({}, { ...SORTED, views: [{ name: "Rally" }, { name: "Tools" }] });
    await engine.click("refresh");
    assert.deepEqual([board(engine), dirs()], [{ ready: ["Panel"] }, [project.root]]);
  });

  test("while somebody is at the list, news in either waits and is announced", async () => {
    const project = panel(), own = tools(project, posted("J3 r1", { subject: "Guide", tell: "decide" }));
    const engine = await dashboard(project);
    await engine.click("tab-1");
    await engine.hover(true);
    own.add('J3 r1 read · "read J3" (the person, 28 Dec 18:20)', ...posted("J4 r1", { subject: "Guide", tell: "ready" }));
    await engine.changed(own.log);
    assert.deepEqual([open(engine, other("Guide")), words(engine.find("count"))], [["1 J3-r1"], "1 new, press ↻"]);
    assert.match(say(engine, other("Guide")), /✓ Read/);
    assert.doesNotMatch(say(engine, "Panel"), /✓ Read/);
    project.declare({}, { ...SORTED, views: [{ name: "Rally" }, { name: "Tools" }] });  // another set of logs is another list
    await engine.changed(project.log);
    assert.deepEqual(board(engine), { ready: ["Panel"] });
  });

  test("where nothing can be added to one of the logs, only its own results wait, and its view says why", async () => {
    const project = panel(...posted("J5 r1", { subject: "Nettle", tell: "ready" })), own = tools(project, posted("J1 r1", { subject: "Guide", tell: "decide" }));
    writeFileSync(join(own.root, "worker-log-old.md"), "J9 no result · x\n");
    const engine = await dashboard(project), why = /Nothing in the log of tools can be marked read just now\. worker-log-old\.md has no date/;
    assert.doesNotMatch(engine.text, why);
    await engine.click("tab-1");
    assert.match(engine.text, why);
    assert.deepEqual([tick(engine, other("Guide")).props.disabled, tick(engine, "Panel").props.disabled], [true, false]);
    writeFileSync(join(project.root, "worker-log-old.md"), "J9 no result · x\n");
    rmSync(join(own.root, "worker-log-old.md"));
    await engine.click("refresh");
    assert.deepEqual([tick(engine, other("Guide")).props.disabled, tick(engine, "Panel").props.disabled], [false, true]);
    writeFileSync(join(own.root, "worker-log-old.md"), "J9 no result · x\n");
    rmSync(join(project.root, "worker-log-old.md"));
    await engine.changed(own.log);  // with the pointer on the list, where nothing moves
    assert.deepEqual([tick(engine, other("Guide")).props.disabled, tick(engine, "Panel").props.disabled], [true, false]);
  });

  test("a subject of another view with the same name lends it no pages", async () => {
    const project = panel(...posted("J5 r1", { subject: "Nettle", tell: "ready" }));
    project.put(GALLERY.path);
    project.declare({}, { ...SORTED, subjects: { ...SORTED.subjects, ...NETTLE.subjects } });
    tools(project, posted("J1 r1", { subject: "Nettle", tell: "ready" }));
    const engine = await dashboard(project);
    assert.deepEqual(labels(engine, "Nettle"), ["✓", "Gallery", "Discuss"]);
    await engine.click("tab-1");
    assert.deepEqual(labels(engine, other("Nettle")), ["✓", "Discuss"]);
  });

  test("whatever is the matter with its file or its log is said in its view, and the older results stay there", async () => {
    const project = panel(...posted("J5 r1", { subject: "Nettle", tell: "ready" })), own = tools(project, posted("J1 r1", { subject: "Guide", tell: "decide" }), { J1: { subject: "Lost" } });
    const engine = await dashboard(project), named = /tools\.json: J1: its subject “Lost”/, gone = /Only what is in the log of nettle is shown here\. tools\.json is not there/;
    assert.doesNotMatch(engine.text, named);
    await engine.click("tab-1");
    assert.match(engine.text, named);
    rmSync(own.file);
    await engine.click("refresh");
    assert.match(engine.text, gone);
    assert.deepEqual(board(engine), { ready: ["Panel"] });
    await engine.click("tab-0");
    assert.doesNotMatch(engine.text, gone);
  });

  test("a search finds what is in either, the newest day first, and the menu says where both logs are", async () => {
    const project = panel(), own = tools(project);
    writeFileSync(join(project.root, EARLIER), Array.from({ length: 9 }, (_, i) => result(`J2${i} r1`, { what: "an old horn", subject: "Panel", tell: "history" })).join("\n") + "\n");
    own.add(result("J1 r1", { what: "a new horn", subject: "Guide", tell: "history" }));
    const engine = await dashboard(project);
    await engine.click("tab-1");
    await engine.click("past");
    await engine.type("horn");
    assert.match(ids(engine, "show-found-")[0], /^show-found-1-J1-r1$/);
    assert.equal(ids(engine, "show-found-").length, 10);
    await engine.click("project");
    assert.match(engine.text, new RegExp(`Log folder: ${project.root}\nLog folder of Tools: ${own.root}`));
  });
});

describe("in progress", () => {
  const busy = () => lamps("J8 dispatched · j8-wet-road (t8) · x", "J9 queued · after J8", "J9 subject · Nettle", "J10 dispatched · t10", "J10 closed · t10");

  test("it is one line at first, with the names, and a press shows each job and how far it is", async () => {
    const engine = await dashboard(busy());
    assert.equal(words(engine.button("work")), "▸\nIn progress\n2\nNettle, J8");
    assert.doesNotMatch(engine.text, /wet road/);
    await engine.click("work");
    assert.match(engine.text, /▾\nIn progress\n2\nNettle\nJ9 · queued .*\nafter J8\nJ8\nstarted .*\nwet road\n/);
    await engine.click("work");
    assert.doesNotMatch(engine.text, /wet road/);
  });

  test("what ended and was never written down is named there, for the root to be asked", async () => {
    const engine = await dashboard(busy());
    await engine.click("work");
    assert.match(engine.text, /nobody wrote down what came of it[\s\S]*J10 closed · t10/);
  });
});

describe("the history", () => {
  const long = () => lamps(...posted("J5 r1", { what: "low lamps", subject: "Nettle", tell: "history" }), "J5 r1 tell · history · superseded by J3 r1",
    ...posted("J6 r1", { what: "blue lamps or red", needs: "D6", subject: "Nettle", tell: "decide" }), 'J6 r1 decision · "red" (the person, 28 Dec)',
    ...posted("J7 r1", { what: "horn", subject: "Gorse" }), 'J7 r1 read · "read J7" (the person, 28 Dec 18:20)', ...posted("J8 r1", { what: "wipers", subject: "Gorse", tell: "history" }));

  test("a card keeps its own, out of the way until it is asked for, the newest first and with the reason", async () => {
    const project = long(), before = project.text;
    const engine = await dashboard(project);
    assert.equal(words(engine.button(`past-${cardId("Nettle")}`)), "▸\nHistory\n2 worker results");
    assert.deepEqual(open(engine, "Nettle"), ["J3 r1"]);
    await history(engine, "Nettle");
    const rows = open(engine, "Nettle");
    assert.deepEqual([rows.length, rows[0], rows[1].split(" ")[0], ...rows.slice(2)], [4, "J3 r1", "answer", "J6 r1", "J5 r1"]);
    assert.match(row(engine, "J5 r1"), /J5 r1\nsuperseded by J3 r1\n.*\nlow lamps/);
    assert.match(row(engine, "J6 r1"), /J6 r1\nanswered\n.*\nblue lamps or red/);
    assert.match(say(engine, "Nettle"), /Your answer to J6 r1\n.*\n"red"/);
    await history(engine, "Nettle");
    assert.deepEqual(open(engine, "Nettle"), ["J3 r1"]);
    assert.deepEqual([project.text, engine.opened, engine.ran], [before, [], []]);
  });

  test("an old result opens like any other, with what was answered, when it was read, and what there is to see", async () => {
    const project = long();
    project.declare({ J3: { subject: "Nettle" }, J6: { open: [PAGE] } }, NETTLE);
    const engine = await dashboard(project);
    await history(engine, "Nettle");
    await unfold(engine, "J6 r1");
    assert.match(row(engine, "J6 r1"), /Needs you\nD6\nAnswer\n"red"[\s\S]*Next\njoin it to main/);
    await press(engine, "J6 r1", "Compare 2 with 1");
    assert.deepEqual(engine.opened, [["open", join(project.dir, PAGE.path)]]);
    await engine.click("past");
    await history(engine, "Gorse");
    await unfold(engine, "J7 r1");
    assert.match(row(engine, "J7 r1"), /Read\n28 Dec 18:20/);
  });

  test("a result that was talked through says so there, with all of the words once it is opened, and not that it was read", async () => {
    const words = `"${"they are fine as they are, ".repeat(9)}leave them" (the person, 28 Dec 18:20)`;
    const project = lamps(...posted("J5 r1", { what: "low lamps", subject: "Nettle", tell: "ready" }), `J5 r1 tell · history · discussed · ${words}`);
    const engine = await dashboard(project);
    assert.deepEqual(open(engine, "Nettle"), ["J3 r1"]);
    await history(engine, "Nettle");
    assert.match(row(engine, "J5 r1"), /J5 r1\ndiscussed · "they are fine/);
    assert.ok(!row(engine, "J5 r1").includes(words));
    await unfold(engine, "J5 r1");
    assert.ok(row(engine, "J5 r1").includes(`Talked through\n${words}`));
    assert.doesNotMatch(row(engine, "J5 r1"), /\bRead\b|you read it/);
  });

  test("a subject with nothing open is one line in the history at the end", async () => {
    const engine = await dashboard(long());
    assert.deepEqual(board(engine), { needs: ["Nettle"], past: [] });
    assert.equal(words(engine.button("past")), "▸\nHistory\n4\nGorse");
    await engine.click("past");
    assert.deepEqual(board(engine), { needs: ["Nettle"], past: ["Gorse"] });
    assert.match(say(engine, "Gorse"), /^▸\nGorse\n2 worker results$/);
    await history(engine, "Gorse");
    assert.deepEqual(open(engine, "Gorse"), ["J8 r1", "J7 r1"]);
  });

  test("where a name and what it is about do not both fit, the name is what stays", async () => {
    const project = new Project([...posted("J6 r1", { subject: "Nettle", tell: "history" }), ...posted("J7 r1", { subject: "Gorse", tell: "ready" })],
      {}, { subjects: { Nettle: { about: "Small rally car" }, Gorse: { about: "Big rally car" } } });
    const engine = await dashboard(project);
    await engine.click("past");
    for (const [name, about] of [["Nettle", "Small rally car"], ["Gorse", "Big rally car"]]) {
      const said = walk(engine.find(`card-${cardId(name)}`)), is = (text) => said.filter((el) => el.kids?.length === 1 && el.kids[0] === text)[0].props;
      assert.deepEqual([is(about).flex_1, is(about).min_w, is(about).truncate, is(name).flex_1, is(name).truncate], [true, 0, true, undefined, true], name);
    }
  });

  test("a search looks through all of it, wherever it is, and every word has to be there", async () => {
    const engine = await dashboard(long());
    await engine.click("past");
    const search = async (text) => { await engine.type(text); return list(engine).map((kid) => kid.props.id).filter((id) => /^row-found-/.test(id)).map((id) => id.replace("row-found-", "").replace("-", " ")); };
    assert.deepEqual(await search("LAMPS "), ["J6 r1", "J5 r1", "J3 r1"]);
    assert.deepEqual(await search("lamps low"), ["J5 r1"]);
    assert.deepEqual(await search("thornback superseded"), ["J5 r1"]);  // a name it had before
    assert.deepEqual((await search("red")).map((id) => id.split(" ")[0]), ["answer", "J6"]);
    assert.deepEqual(await search("j8 r1"), ["J8 r1"]);
    assert.match(engine.text, /Gorse\nJ8 r1/);
    assert.deepEqual(await search("bonnet"), []);
    assert.match(engine.text, /Nothing here has all of these words/);
    await search("low");
    await unfold(engine, "found J5 r1");
    assert.match(row(engine, "found J5 r1"), /Next\njoin it to main/);
    await search("");
    assert.deepEqual(board(engine), { needs: ["Nettle"], past: ["Gorse"] });
  });

  test("a press beside the words of the search goes to it too, and not to the list around it", async () => {
    const engine = await dashboard(lamps(...posted("J6 r1", { subject: "Nettle", tell: "history" })));
    await engine.click("past");
    const [button, press] = engine.find("search").props.on_mouse_down;
    assert.equal(button, "left");
    assert.notEqual(engine.keyboard?.constructor, engine.find("search").kids[0].props.state.constructor);
    assert.ok(engine.call(press, { button: "left", click_count: 1 }).stopped);
    assert.equal(engine.keyboard, engine.find("search").kids[0].props.state);
  });

  test("a result can be open on its card and in the search at once", async () => {
    const engine = await dashboard(long());
    await engine.click("past");
    await engine.type("low");
    await history(engine, "Nettle");
    await unfold(engine, "J5 r1");
    assert.deepEqual([/Next/.test(row(engine, "J5 r1")), /Next/.test(row(engine, "found J5 r1"))], [true, false]);
  });

  test("putting the history away does not leave the keyboard in a field that is gone", async () => {
    const engine = await dashboard(long());
    await engine.click("past");
    await engine.type("low");
    await engine.click("past");
    assert.equal(engine.keyboard, null);
    await engine.click("tab-0").catch(() => {});  // there is no tab, and nothing to break
    assert.equal(walk(engine.tree).some((el) => el.kind === "Input"), false);
  });
});

describe("opening a result", () => {
  test("a press on it shows all of it and what can be done, another press puts it away, and neither writes or opens anything", async () => {
    const project = lamps(...posted("J4 r1", { subject: "Gorse", tell: "ready" })), before = project.text;
    const engine = await dashboard(project);
    assert.deepEqual(labels(engine, "J3 r1"), ["Compare 2 with 1", "Gallery", "Discuss"]);  // the most important one is there at once
    await unfold(engine, "J3 r1");
    assert.match(row(engine, "J3 r1"), /the lamps match your sheet, in rain too\nD4, shape 1 or 2\nStage\nbranch[\s\S]*See\ndocs\/a\.png\nNext\npaint it/);
    assert.deepEqual(labels(engine, "J3 r1"), ["Compare 2 with 1", "Report", "Gallery", "Reveal in Finder", "Discuss"]);
    assert.doesNotMatch(row(engine, "J4 r1"), /Next/);  // the others stay as they are
    await unfold(engine, "J3 r1");
    assert.doesNotMatch(row(engine, "J3 r1"), /Next/);
    assert.deepEqual([project.text, engine.opened, engine.ran, engine.clipboard], [before, [], [], null]);
    assert.deepEqual([...new Set(helpers(engine))], ["subjects.py show"]);
  });

  test("a question that stands in sight is not said again, and one behind the root's own words is there", async () => {
    const project = lamps(...posted("J5 r1", { subject: "Sound", needs: "D6, record or buy", tell: "decide" }), "J5 r1 tell · decide · Choose the tyre sounds"), engine = await dashboard(project);
    await unfold(engine, "J3 r1");
    await unfold(engine, "J5 r1");
    assert.equal(row(engine, "J3 r1").split("D4, shape 1 or 2").length, 2);
    assert.match(row(engine, "J5 r1"), /Choose the tyre sounds\n[\s\S]*Needs you\nD6, record or buy/);
    project.add('J3 r1 decision · "shape 2" (the person, 28 Dec 10:00)');
    await engine.click("refresh");
    await history(engine, "Nettle").catch(() => engine.click("past").then(() => history(engine, "Nettle")));
    await unfold(engine, "J3 r1");
    assert.match(row(engine, "J3 r1"), /Needs you\nD4, shape 1 or 2\nAnswer\n"shape 2"/);  // nor is it lost with the answer
  });

  test("a card with one open result has its buttons together, and one with more has those of the whole card below them", async () => {
    const project = lamps(), engine = await dashboard(project);
    assert.deepEqual([labels(engine, "J3 r1"), labels(engine, "Nettle")], [["Compare 2 with 1", "Gallery", "Discuss"], ["✓", "Compare 2 with 1", "Gallery", "Discuss"]]);
    project.add(...posted("J4 r1", { subject: "Nettle", tell: "ready" }));
    await engine.click("refresh");
    assert.deepEqual([labels(engine, "J4 r1"), labels(engine, "J3 r1"), labels(engine, "Nettle")], [[], ["Compare 2 with 1"], ["✓", "Compare 2 with 1", "Gallery", "Discuss"]]);
  });

  test("the most important page stands out from the other buttons", async () => {
    const engine = await dashboard(lamps());
    await unfold(engine, "J3 r1");
    assert.deepEqual(["Compare 2 with 1", "Report", "Gallery", "Discuss"].map((label) => by(engine, "Nettle", label).props.bg === "#solid"), [true, false, false, false]);
  });

  test("the second click of a double click presses nothing, whatever the list has moved under the pointer by then", async () => {
    const project = new Project([...posted("J3 r1", { subject: "Nettle", tell: "ready" }), ...posted("J4 r1", { subject: "Gorse", tell: "ready" })]);
    project.declare({ J3: { open: [PAGE], launch: [project.launcher("jobs/j3-lamps")] } }, NETTLE);
    project.put(PAGE.path); project.put(GALLERY.path);
    const engine = await dashboard(project);
    engine.press(engine.button("show-J3-r1"));
    await engine.settle();
    engine.press(engine.button("show-J3-r1"), 2);
    await engine.settle();
    assert.match(row(engine, "J3 r1"), /Next/);  // open, and not put away again
    assert.equal(labels(engine, "Nettle").length, 6);
    for (const label of labels(engine, "Nettle")) { engine.press(by(engine, "Nettle", label), 2); await engine.settle(); }
    engine.press(tick(engine, "Gorse"), 2);
    await engine.settle();
    assert.deepEqual([project.reads, engine.opened, engine.ran, engine.clipboard], [[], [], [], null]);
  });

  test("it asks again what is declared, so that what is offered is so now, also with the pointer on it", async () => {
    const project = new Project(posted("J3 r1", { tell: "ready" }));
    project.declare({ J3: { launch: [project.launcher("jobs/j3-lamps")] } });
    const engine = await dashboard(project);
    await engine.hover(true);
    assert.deepEqual(labels(engine, "J3 r1"), ["Launch: drive all four builds", "Discuss"]);
    project.put("jobs/j3-lamps/try.sh", "#!/bin/sh\necho something else\n");  // and nothing was written in the log
    await unfold(engine, "J3 r1");
    assert.deepEqual(ids(engine, "launch-"), []);
    assert.match(row(engine, "J3 r1"), /changed since it was reviewed/);
  });

  test("it is scrolled to, so that none of it stays below the edge", async () => {
    const engine = await dashboard(lamps(...posted("J4 r1", { subject: "Gorse", tell: "ready" })));
    await unfold(engine, "J4 r1");
    assert.equal(list(engine)[engine.view.scroll.to], engine.find("row-J4-r1"));
    await history(engine, "Nettle").catch(() => {});  // it has none
    await engine.command("focus");
    assert.equal(list(engine)[engine.view.scroll.to], engine.find("row-J3-r1"));
  });

  test("it stays open while the log grows, and is forgotten once the result is gone", async () => {
    const project = new Project([...posted("J3 r1", { next: "paint it", subject: "Nettle", tell: "ready" })]);
    const engine = await dashboard(project);
    await engine.hover(true);
    await unfold(engine, "J3 r1");
    project.add(...posted("J4 r1", { subject: "Gorse", tell: "ready" }));
    await engine.changed(project.log);
    assert.match(row(engine, "J3 r1"), /Next\npaint it/);
    await engine.click(`read-${cardId("Nettle")}`);
    assert.match(row(engine, "J3 r1"), /Next\npaint it/);  // not away from under the pointer
    await engine.hover(false);
    assert.deepEqual([engine.find("row-J3-r1"), engine.view.dash.opened.size], [null, 0]);
  });

  test("a click leaves the keyboard in the terminal", async () => {
    const engine = await dashboard(lamps(...posted("J6 r1", { subject: "Nettle", tell: "history" })));
    await unfold(engine, "J3 r1");
    await press(engine, "J3 r1", "Report");
    await history(engine, "Nettle");
    await engine.click(`read-${cardId("Nettle")}`);
    assert.equal(engine.keyboard, null);
  });
});

describe("the tick", () => {
  test("every card with something unread has one, small, always there, clear when pointed at, and named", async () => {
    const engine = await dashboard(lamps(...posted("J4 r1", { subject: "Gorse", tell: "ready" }), ...posted("J5 r1", { subject: "Gorse", tell: "issue" })));
    assert.deepEqual(ids(engine, "read-").sort(), ["Nettle", "Gorse"].map((name) => `read-${cardId(name)}`).sort());
    for (const id of ids(engine, "read-")) {
      const { props } = engine.button(id);
      assert.equal(words(engine.button(id)), "✓");
      assert.ok(props.w >= 28 && props.w <= 36 && props.h >= 28, `${props.w} by ${props.h}`);  // small to look at, not to hit
      assert.equal(props.text_color, "#dim");  // quieter than any text
      const hover = style(engine.button(id), "hover");
      assert.ok(hover.bg && hover.text_color && hover.text_color !== props.text_color, JSON.stringify(hover));
    }
    assert.deepEqual(["Nettle", "Gorse"].map((name) => [tick(engine, name).props.tooltip, tick(engine, name).props.accessibility_label]),
      [["Mark as read", "Mark as read: Nettle, J3 r1"], ["Mark both as read", "Mark as read: Gorse, J5 r1, J4 r1"]]);
    assert.doesNotMatch(engine.text, /I read it/);
    assert.match(engine.text, /approves nothing/);
  });

  test("one press writes one line for each result the card shows as unread, and none for anything else", async () => {
    const project = lamps(...posted("J5 r1", { subject: "Nettle", tell: "ready" }), result("J6 r1", { subject: "Nettle", tell: "ready" }), ...posted("J7 r1", { subject: "Nettle", tell: "history" }),
      ...posted("J8 r1", { subject: "Gorse", tell: "ready" })), before = project.text;
    const engine = await dashboard(project);
    await engine.click(`read-${cardId("Nettle")}`);
    const added = project.text.slice(before.length).split("\n");
    assert.ok(project.text.startsWith(before));
    assert.deepEqual([added.length, added[2]], [3, ""]);
    assert.match(added[0], READ("J5 r1"));
    assert.match(added[1], READ("J3 r1"));
    assert.deepEqual([engine.opened, engine.ran, engine.clipboard], [[], [], null]);
  });

  test("a question that was read stays where it is until it is answered, and what was only news goes to the history", async () => {
    const project = lamps(...posted("J5 r1", { subject: "Nettle", tell: "ready" }));
    const engine = await dashboard(project);
    await engine.click(`read-${cardId("Nettle")}`);
    await engine.hover(false);
    assert.deepEqual([board(engine), open(engine, "Nettle"), ids(engine, "read-")], [{ needs: ["Nettle"], past: [] }, ["J3 r1"], []]);
    assert.match(row(engine, "J3 r1"), /read, still open/);
    assert.doesNotMatch(project.text, /decision|decided|approved/);
    project.add("J3 decision · D4, shape 2");
    await engine.changed(project.log);
    assert.deepEqual(board(engine), { past: [] });
    project.add(...posted("J3 r2", { tell: "ready" }));
    await engine.changed(project.log);
    assert.deepEqual([board(engine), open(engine, "Nettle"), ids(engine, "read-").length], [{ ready: ["Nettle"], past: [] }, ["J3 r2"], 1]);
  });

  const seen = (engine, name) => engine.find(`seen-${cardId(name)}`);
  test("a press is answered where it was made, and says which questions still wait for an answer", async () => {
    const project = lamps(...posted("J5 r1", { subject: "Nettle", tell: "ready" }), ...posted("J8 r1", { subject: "Nettle", tell: "decide", needs: "D5, the horn" }), ...posted("J9 r1", { subject: "Gorse", tell: "decide", needs: "D6" }));
    const engine = await dashboard(project);
    assert.deepEqual([seen(engine, "Nettle"), seen(engine, "Gorse")], [null, null]);
    await engine.click(`read-${cardId("Nettle")}`);
    const { props } = seen(engine, "Nettle");
    assert.deepEqual([words(seen(engine, "Nettle")), props.text_color, props.role], ["✓ Read", "#done", "status"]);
    assert.match(props.accessibility_label, /^Nettle: ✓ Read\. .*answer/);
    for (const key of ["J8 r1", "J3 r1"]) {
      const said = walk(engine.find(`row-${key.replace(" ", "-")}`)).find((el) => words(el) === "✓ read, still open" && el.props.text_color);
      assert.equal(said?.props.text_color, "#done", key);
    }
    assert.match(say(engine, "Nettle"), /\nMarked as read\. J8 r1 and J3 r1 stay here until you answer them\.$/);
    assert.equal(seen(engine, "Gorse"), null);
    assert.deepEqual([project.marked, project.text.match(/ (decision|tell) · /g)], [["J8 r1", "J5 r1", "J3 r1"], null]);
  });

  test("what it says about the press goes with the pointer, and that it was read stays, also after a restart", async () => {
    const project = lamps();
    const engine = await dashboard(project);
    await engine.click(`read-${cardId("Nettle")}`);
    assert.match(say(engine, "Nettle"), /Marked as read\. J3 r1 stays here until you answer it\./);
    await engine.hover(false);
    assert.doesNotMatch(say(engine, "Nettle"), /Marked as read/);
    for (const one of [engine, await dashboard(project)]) {
      assert.deepEqual([board(one), words(seen(one, "Nettle"))], [{ needs: ["Nettle"] }, "✓ Read"]);
      assert.match(row(one, "J3 r1"), /D4, shape 1 or 2/);  // the question is as it was
    }
  });

  test("a card says it was read only when all of it was", async () => {
    const project = lamps();
    const engine = await dashboard(project);
    await engine.click(`read-${cardId("Nettle")}`);
    await engine.hover(false);
    project.add(result("J5 r1", { subject: "Nettle", tell: "ready" }));
    await engine.changed(project.log);
    assert.deepEqual([open(engine, "Nettle"), seen(engine, "Nettle"), ids(engine, "read-")], [["J5 r1", "J3 r1"], null, []]);  // one of them is not posted yet
    project.add("J5 r1 reported · 28 Dec");
    await engine.changed(project.log);
    assert.deepEqual([seen(engine, "Nettle"), tick(engine, "Nettle").props.accessibility_label], [null, "Mark as read: Nettle, J5 r1"]);
  });

  test("a press that marked nothing never looks as if it did", async () => {
    const project = lamps();
    const engine = await dashboard(project);
    engine.gate = (call) => { if (call.args.includes("mark")) project.add("J3 r1 tell · decide · other words"); };
    await engine.click(`read-${cardId("Nettle")}`);
    assert.deepEqual([seen(engine, "Nettle"), project.marked], [null, []]);
    assert.doesNotMatch(say(engine, "Nettle"), /Marked as read|✓ read/);
    assert.match(say(engine, "Nettle"), /changed after you were shown it/);
  });

  test("while somebody is at the list nothing on it moves: what is new waits, is announced, and is there when they leave", async () => {
    const project = lamps(...posted("J4 r1", { subject: "Gorse", tell: "ready" }));
    const engine = await dashboard(project);
    await engine.hover(true);
    const before = engine.find("results"), said = words(before);
    project.add(...posted("J5 r1", { subject: "Bramble", tell: "issue" }), ...posted("J3 r2", { tell: "decide" }), ...posted("J6 r1", { tell: "history" }));
    await engine.changed(project.log);
    assert.equal(words(engine.find("results")), said);
    assert.equal(words(engine.find("count")), "2 new, press ↻");
    await engine.click(`read-${cardId("Nettle")}`);
    assert.deepEqual(project.marked, ["J3 r1"]);  // not the one that came since
    await engine.hover(false);
    assert.deepEqual([board(engine), open(engine, "Nettle")], [{ needs: ["Nettle", "Bramble"], ready: ["Gorse"], past: [] }, ["J3 r2", "J3 r1"]]);
    assert.equal(engine.find("count"), null);
  });

  test("what waited is there too when somebody leaves the list by keyboard, or for a terminal", async () => {
    for (const leave of [(engine) => engine.key("escape"), (engine) => engine.go({ terminal: "t1a", cwd: "/elsewhere" })]) {
      const project = lamps(), engine = await dashboard(project);
      await engine.command("focus");
      project.add(...posted("J5 r1", { subject: "Bramble", tell: "issue" }));
      await engine.changed(project.log);
      assert.deepEqual(board(engine), { needs: ["Nettle"] });
      await leave(engine);
      await engine.elapse(0);
      assert.deepEqual(board(engine), { needs: ["Bramble", "Nettle"] });
    }
  });

  test("a refresh shows what is new at once", async () => {
    const project = lamps();
    const engine = await dashboard(project);
    await engine.hover(true);
    project.add(...posted("J5 r1", { subject: "Bramble", tell: "issue" }));
    await engine.click("refresh");
    assert.deepEqual(board(engine), { needs: ["Bramble", "Nettle"] });
  });

  test("a card that was ticked stays under the pointer, and a double press marks it once", async () => {
    const project = new Project([...posted("J3 r1", { subject: "Nettle", tell: "ready" }), ...posted("J4 r1", { subject: "Gorse", tell: "ready" })]);
    const engine = await dashboard(project);
    await engine.hover(true);
    const button = tick(engine, "Gorse");
    engine.press(button);
    engine.press(button);
    engine.draw();
    assert.equal(tick(engine, "Gorse").props.disabled, true);
    engine.press(tick(engine, "Gorse"));
    await engine.settle();
    engine.press.call({ ...engine, path: () => [button], call: engine.call.bind(engine) }, button);  // one that is not on screen any more
    await engine.settle();
    assert.deepEqual(board(engine), { ready: ["Gorse", "Nettle"] });
    assert.deepEqual([ids(engine, "read-"), project.marked], [[`read-${cardId("Nettle")}`], ["J4 r1"]]);
    assert.match(say(engine, "Gorse"), /✓/);
    await engine.hover(false);
    assert.deepEqual(board(engine), { ready: ["Nettle"], past: [] });
  });

  test("a result that cannot be marked says why, and the others on its card still can", async () => {
    const project = lamps(result("J3 r1", { what: "something else", tell: "decide" }));
    const engine = await dashboard(project);
    assert.match(row(engine, "J3 r1"), /more than once/);
    assert.equal(tick(engine, "Nettle").props.disabled, true);
    tick(engine, "Nettle").props.on_click({ click_count: 1 }, engine.context("a click that got through"));
    await engine.settle();
    assert.deepEqual(project.reads, []);
    project.add(...posted("J5 r1", { subject: "Nettle", tell: "ready" }));
    await engine.changed(project.log);
    await engine.click(`read-${cardId("Nettle")}`);
    assert.deepEqual(project.marked, ["J5 r1"]);
  });

  test("when no line can be added with certainty no card can be ticked, and that is said once", async () => {
    const project = lamps();
    writeFileSync(join(project.root, "worker-log-old.md"), "J9 closed · t9a\n");
    const engine = await dashboard(project);
    assert.match(engine.text, /Nothing can be marked read just now\. worker-log-old\.md has no date/);
    assert.equal(tick(engine, "Nettle").props.disabled, true);
  });

  test("a problem that is found after a result was read brings it back, and what was said about it stays to be found", async () => {
    const project = new Project([...posted("J6 r1", { what: "the lamps shine on wet roads", subject: "Nettle", tell: "ready" }), 'J6 r1 read · "read J6" (the person, 28 Dec 18:20)'], {}, NETTLE);
    const engine = await dashboard(project);
    assert.deepEqual(board(engine), { past: [] });
    project.add("J6 r1 tell · issue · the lamps vanish in fog, found by J9");
    await engine.changed(project.log);
    assert.deepEqual(board(engine), { needs: ["Nettle"] });
    assert.match(row(engine, "J6 r1"), /Problem\nJ6 r1\n.*\nthe lamps vanish in fog, found by J9/);
    await engine.click(`read-${cardId("Nettle")}`);
    await engine.hover(false);
    assert.deepEqual([project.marked, board(engine)], [["J6 r1", "J6 r1"], { past: [] }]);
    await engine.click("past");
    await engine.type("fog");
    await unfold(engine, "found J6 r1");
    assert.match(row(engine, "found J6 r1"), /the lamps shine on wet roads[\s\S]*Told you\nthe lamps vanish in fog, found by J9/);
  });

  test("what is told about a result while somebody is at the list is announced, and not marked with the words they see", async () => {
    const project = lamps(), engine = await dashboard(project);
    await engine.hover(true);
    project.add("J3 r1 tell · issue · the lamps vanish in fog, found by J9");
    await engine.changed(project.log);
    assert.equal(words(engine.find("count")), "1 new, press ↻");
    assert.doesNotMatch(engine.text, /fog/);
    await engine.click(`read-${cardId("Nettle")}`);
    assert.deepEqual(project.reads, []);
    assert.match(say(engine, "Nettle"), /changed after you were shown it/);
    await engine.click("refresh");
    assert.match(row(engine, "J3 r1"), /Problem[\s\S]*fog/);
    await engine.click(`read-${cardId("Nettle")}`);
    assert.deepEqual(project.marked, ["J3 r1"]);
  });

  test("a result that changed since it was drawn is not marked, nothing else of the card is either, and that is said", async () => {
    const project = lamps(...posted("J5 r1", { subject: "Nettle", tell: "ready" }));
    const engine = await dashboard(project);
    await engine.hover(true);
    writeFileSync(project.log, project.text.replace("stage: branch", "stage: live"));
    await engine.click(`read-${cardId("Nettle")}`);
    assert.deepEqual(project.reads, []);
    assert.match(say(engine, "Nettle"), /changed after you were shown it/);
    assert.equal(tick(engine, "Nettle").props.disabled, false);
    await engine.click("refresh");
    assert.doesNotMatch(say(engine, "Nettle"), /changed after/);
    await engine.click(`read-${cardId("Nettle")}`);
    assert.deepEqual(project.marked, ["J5 r1", "J3 r1"]);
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
    assert.equal(ids(engine, "read-").length, 1);  // opening it is not reading it
  });

  test("a page of the whole subject is on its card, and the helper is told which subject and which button", async () => {
    const project = lamps(...posted("J6 r1", { subject: "Nettle", tell: "history" }));
    const engine = await dashboard(project);
    await press(engine, "Nettle", "Gallery");
    assert.deepEqual(engine.opened, [["open", join(project.dir, GALLERY.path)]]);
    assert.deepEqual(engine.execs.at(-1).args.slice(4, -1), ["open", "--file", project.file, "--subject", "Nettle", "--id"]);
    rmSync(join(project.dir, GALLERY.path));
    await engine.elapse(1500);
    await press(engine, "Nettle", "Gallery");
    assert.match(say(engine, "Nettle"), /gallery\/nettle\.html is not there/);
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
    project.declare({ J3: { subject: "Nettle", open: [{ ...PAGE, label: "Compare the final comparison sheet with the one before it" }] } }, NETTLE);
    const engine = await dashboard(project);
    await engine.click("show-J3-r1");
    const buttons = walk(card(engine, "Nettle")).filter((el) => el.kind === "Button" && /^(open|discuss|reveal)-/.test(el.props.id));
    assert.equal(buttons.length, 4);
    for (const button of buttons) {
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

  test("a reviewed launcher has its own button on the card at once, and a press starts it once, in a tab of its own", async () => {
    const project = new Project(posted("J3 r1", { needs: "drive it", tell: "ready" }));
    project.declare({ J3: { kind: "Playable trial", launch: [project.launcher("jobs/j3-lamps")] } });
    const engine = await dashboard(project);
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

  test("a launcher that is not as it was reviewed has no button, the card says why at once, and its folder can still be shown", async () => {
    const project = new Project(posted("J3 r1", { tell: "ready" }));
    project.declare({ J3: { launch: [project.launcher("jobs/j3-lamps")] } });
    project.put("jobs/j3-lamps/try.sh", "#!/bin/sh\necho something else\n");
    const engine = await dashboard(project);
    assert.match(row(engine, "J3 r1"), /drive all four builds: try\.sh changed since it was reviewed/);
    await engine.click("show-J3-r1");
    assert.deepEqual(labels(engine, "J3 r1"), ["Reveal in Finder", "Discuss"]);
  });

  test("a result with nothing declared can be discussed, and says that there is no page", async () => {
    const engine = await dashboard(new Project(posted("J9 r1")));
    await engine.click("show-J9-r1");
    assert.deepEqual([labels(engine, "J9 r1"), labels(engine, "J9")], [["Discuss"], ["✓", "Discuss"]]);
    assert.match(row(engine, "J9 r1"), /No page is declared for J9/);
  });

  test("nothing in a log becomes a link, a path or a command", async () => {
    const trap = join(tmpdir(), `hm-trap-${process.pid}`);
    const project = lamps(...posted("J4 r1", { what: `https://evil.invalid/a.html file:///etc/passwd $(touch ${trap})`, see: `gallery/lamps/2--vs-1.html; touch ${trap}`, needs: "http://evil.invalid", next: `\`touch ${trap}\`` }),
      `J4 r1 tell · decide · $(touch ${trap})`, `J4 subject · x$(touch ${trap})`, `J5 decision · open ${trap}`);
    const name = `x$(touch ${trap})`, engine = await dashboard(project);
    await engine.click("show-J4-r1");
    assert.deepEqual(labels(engine, name), ["✓", "Discuss"]);
    await press(engine, name, "Discuss");
    assert.equal(engine.clipboard, "About J4 r1: ");  // a name like that stays out of a prompt
    await engine.click("past");
    await engine.type(trap);
    assert.ok(engine.execs.every((call) => call.command === "python3" && !call.args.some((arg) => /evil|trap|passwd/.test(arg))));
    assert.deepEqual(engine.opened, []);
  });
});

describe("Discuss", () => {
  const discuss = async (project, options) => {
    const engine = await dashboard(project, options);
    await press(engine, "Nettle", "Discuss");
    await engine.elapse(200);
    return engine;
  };

  test("it goes to the controller and leaves the reference in its prompt, in one line and not sent", async () => {
    const project = lamps(), before = project.text;
    const engine = await discuss(project);
    assert.deepEqual(engine.ran, [["pane.focus", { terminal: "t7p" }], ["terminal.paste", {}]]);
    assert.deepEqual(engine.pasted, [{ into: "t7p", text: "About Nettle (J3 r1): " }]);
    assert.doesNotMatch(engine.clipboard, /[\n\r]/);  // nothing in it could send it
    assert.match(say(engine, "Nettle"), /in t7p's prompt[\s\S]*not sent/i);
    assert.ok(helpers(engine).every((call) => call === "subjects.py show"));  // no `hc send`
    assert.equal(project.text, before);
  });

  test("it names what is open on the card, and an old result names itself", async () => {
    const project = lamps(...posted("J5 r1", { subject: "Nettle", tell: "ready" }), ...posted("J6 r1", { subject: "Nettle", tell: "history" }), ...posted("J7 r1", { subject: "Gorse", tell: "history" }));
    const engine = await dashboard(project);
    await press(engine, "Nettle", "Discuss");
    assert.equal(engine.clipboard, "About Nettle (J5 r1, J3 r1): ");
    await history(engine, "Nettle");
    await engine.click("show-J6-r1");
    await press(engine, "J6 r1", "Discuss");
    assert.equal(engine.clipboard, "About Nettle (J6 r1): ");
    await engine.click("past");
    await history(engine, "Gorse");
    await press(engine, "Gorse", "Discuss");
    assert.equal(engine.clipboard, "About Gorse (J7 r1): ");
  });

  test("a double press leaves it there once", async () => {
    const engine = await dashboard(lamps());
    const button = by(engine, "Nettle", "Discuss");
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
    "is not named in the dashboard file": (engine) => { engine.view.dash.now.declared.controller = null; },
    "is on another computer": (engine) => { engine.view.dash.now.declared.controller = "shed/t7p"; engine.terminals[0].address = engine.agents[0].address = "shed/t7p"; },
  })) {
    test(`when the controller ${name} the reference is copied, and nothing else happens`, async () => {
      const engine = await dashboard(lamps());
        change(engine);
      await press(engine, "Nettle", "Discuss");
      await engine.elapse(200);
      assert.deepEqual([engine.clipboard, engine.ran, engine.pasted], ["About Nettle (J3 r1): ", [], []]);
      assert.match(say(engine, "Nettle"), /Copied/);
    });
  }

  test("when the controller waits for an answer of its own it is shown, and nothing is put where it could be the answer", async () => {
    const engine = await discuss(lamps(), { agents: [{ address: "t7p", status: "blocked", app: "codex" }] });
    assert.deepEqual([engine.ran, engine.pasted, engine.clipboard], [[["pane.focus", { terminal: "t7p" }]], [], "About Nettle (J3 r1): "]);
    assert.match(say(engine, "Nettle"), /Copied[\s\S]*waiting for an answer/);
  });

  test("it is only put in once the controller has the keyboard, and never into another terminal", async () => {
    const engine = await dashboard(lamps());
    engine.comesUp = false;
    await press(engine, "Nettle", "Discuss");
    for (let i = 0; i < 5; i++) await engine.elapse(200);
    assert.deepEqual(engine.pasted, []);
    engine.focus = { terminal: "t7p", cwd: "/" };
    for (let i = 0; i < 5; i++) await engine.elapse(200);
    assert.deepEqual(engine.pasted, [{ into: "t7p", text: "About Nettle (J3 r1): " }]);
  });

  test("what else is copied while the controller comes to the front is not pasted there", async () => {
    const engine = await dashboard(lamps());
    engine.comesUp = false;
    await press(engine, "Nettle", "Discuss");
    engine.clipboard = "rm -rf something\n";
    engine.focus = { terminal: "t7p", cwd: "/" };
    for (let i = 0; i < 5; i++) await engine.elapse(200);
    assert.deepEqual([engine.pasted, engine.clipboard], [[], "rm -rf something\n"]);
    assert.match(say(engine, "Nettle"), /Something else was copied/);
  });

  test("when the controller never comes up the reference stays copied, and that is said", async () => {
    const engine = await dashboard(lamps());
    engine.comesUp = false;
    await press(engine, "Nettle", "Discuss");
    for (let i = 0; i < 60; i++) await engine.elapse(200);
    assert.deepEqual([engine.pasted, engine.clipboard], [[], "About Nettle (J3 r1): "]);
    assert.match(say(engine, "Nettle"), /Copied/);
  });

  test("a pane that shows another terminal in the controller's place gets nothing", async () => {
    const engine = await dashboard(lamps(), { focus: { terminal: "t1a", cwd: "/elsewhere", shown: "t9z" } });
    await press(engine, "Nettle", "Discuss");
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
    assert.deepEqual(board(engine), { needs: ["J3"] });
    await engine.click("show-J3-r1");
    assert.match(row(engine, "J3 r1"), /Next\npaint it/);
    assert.doesNotMatch(row(engine, "J3 r1"), /No page is declared/);  // nobody can know that
    await engine.click(`read-${cardId("J3")}`);
    assert.equal(project.reads.length, 1);
  });

  test("a path that does not start at the top is looked for in Herdr's own folder", async () => {
    const project = lamps();
    const engine = new Engine({ focus: { terminal: "t1a", cwd: "/elsewhere" }, props: { project: project.root, dashboard: "catchup/nettle.json" } });
    closers.push(() => engine.close());
    mkdirSync(join(engine.dir, "app/catchup"));
    writeFileSync(join(engine.dir, "app/catchup/nettle.json"), readFileSync(project.file));
    await engine.open();
    assert.match(say(engine, "Nettle"), /Small rally car/);
  });

  test("one that was written for another project is not used, and that is said", async () => {
    const project = lamps();
    project.declare({ J3: { kind: "Car model", open: [PAGE], tell: { r1: "history" } } }, { project: join(project.dir, "bramble") });
    const engine = await dashboard(project);
    assert.match(engine.text, /is for .*bramble/);
    assert.deepEqual(board(engine), { needs: ["J3"] });
    assert.doesNotMatch(say(engine, "J3"), /Car model/);
    await engine.click("show-J3-r1");
    assert.deepEqual(labels(engine, "J3"), ["✓", "Discuss"]);
    await press(engine, "J3", "Discuss");
    assert.deepEqual([engine.ran, engine.clipboard], [[], "About J3 r1: "]);
  });

  test("a mistake in an entry is named, and a refresh takes up the corrected file", async () => {
    const project = lamps();
    project.declare({ J3: { kind: "Car model", opens: [PAGE] }, J4: { subject: "Nettel" } }, NETTLE);
    const engine = await dashboard(project);
    assert.match(engine.text, /nettle\.json: .*J3: “opens” is not known here/);
    assert.match(engine.text, /J4: its subject “Nettel” is not one of the subjects/);
    project.declare({ J3: { kind: "Car model", open: [PAGE] } });
    await engine.click("refresh");
    assert.doesNotMatch(engine.text, /not known here|not one of/);
    assert.match(say(engine, "J3"), /Car model/);
  });

  test("what changed in it shows at the next look at the log, also when the log says the same", async () => {
    const project = lamps();
    const engine = await dashboard(project);
    project.declare({ J3: { subject: "Gorse", open: [PAGE] } }, { subjects: { Gorse: { about: "Concept art" } } });
    await engine.changed(project.log);
    assert.match(say(engine, "Gorse"), /Concept art/);
  });

  test("what is declared and not there any more is named under the result", async () => {
    const project = lamps();
    rmSync(join(project.dir, PAGE.path));
    const engine = await dashboard(project);
    await engine.click("show-J3-r1");
    assert.deepEqual(labels(engine, "J3 r1"), ["Report", "Gallery", "Reveal in Finder", "Discuss"]);
    assert.match(row(engine, "J3 r1"), /Compare 2 with 1: gallery\/lamps\/2--vs-1\.html is not there/);
    rmSync(join(project.dir, REPORT.path));
    await engine.click("refresh");
    assert.match(row(engine, "J3 r1"), /report\.md is not there/);
    assert.doesNotMatch(row(engine, "J3 r1"), /No page is declared/);
  });
});

describe("folded away", () => {
  const block = (project, size) => ({ id: "root", type: "column", children: [{ id: "catch-up", type: "block", size, min: 32, content: { mod: "hm-catchup", props: { project: project.root, dashboard: project.file } } }] });
  const two = () => {
    const project = lamps(...posted("J5 r1", { subject: "Panel", tell: "ready" }), ...posted("J7 r1", { subject: "Gorse", tell: "ready" }));
    project.declare({ J3: { subject: "Nettle", open: [PAGE] } }, { subjects: { ...NETTLE.subjects, Panel: { view: "Tools" } }, views: [{ name: "Rally" }, { name: "Tools" }] });
    return project;
  };

  test("the line it leaves has each project with its open cards, as the tabs do", async () => {
    const project = two(), engine = await dashboard(project, { layout: block(project, { weight: 1 }) });
    const tabs = [0, 1].map((i) => words(engine.button(`tab-${i}`)));
    await engine.click("fold");
    assert.equal(engine.text, `▸\nCatch Up\n${tabs.join("\n")}\nShow`);
    assert.deepEqual(tabs, ["Rally\n2", "Tools\n1"]);
    assert.equal(engine.button("fold").props.accessibility_label, "Catch Up is folded. Rally: 2 open, Tools: 1 open. Show it");
    await engine.click("fold");
    assert.deepEqual(board(engine), { needs: ["Nettle"], ready: ["Gorse"] });
  });

  test("a project that has just one is counted without its name in a tab", async () => {
    const project = lamps(), engine = await dashboard(project, { layout: block(project, { px: 32 }) });
    assert.equal(engine.text, "▸\nCatch Up\nnettle\n1\nShow");
  });

  test("what waited while somebody was at the list is counted once it is folded, and is there when it opens", async () => {
    const project = two(), engine = await dashboard(project, { layout: block(project, { weight: 1 }) });
    await engine.hover(true);
    project.add(...posted("J8 r1", { subject: "Sloe", tell: "ready" }));
    await engine.changed(project.log);
    assert.match(words(engine.find("count")), /1 new/);
    await engine.click("fold");
    assert.match(engine.text, /Rally\n3\n/);
    await engine.click("fold");
    assert.deepEqual([board(engine), engine.find("count")], [{ needs: ["Nettle"], ready: ["Sloe", "Gorse"] }, null]);
  });

  test("the line counts what is new at once, also under the pointer and with the keyboard on it", async () => {
    const project = two(), engine = await dashboard(project, { layout: block(project, { px: 32 }) });
    await engine.hover(true);
    project.add(...posted("J8 r1", { subject: "Sloe", tell: "ready" }));
    await engine.changed(project.log);
    assert.match(engine.text, /Rally\n3\n/);
    await engine.hover(false);
    await engine.command("focus");
    assert.equal(on(engine), "fold");
    project.add(...posted("J9 r1", { subject: "Thorn", tell: "ready" }));
    await engine.changed(project.log);
    assert.match(engine.text, /Rally\n4\n/);
  });

  test("it does not leave the keyboard in a field that is not drawn, and opens with what was folded out before", async () => {
    const project = lamps(...posted("J6 r1", { subject: "Nettle", tell: "history" })), engine = await dashboard(project, { layout: block(project, { weight: 1 }) });
    await engine.click("show-J3-r1");
    await engine.click("past");
    await engine.type("j6");
    await engine.click("fold");
    assert.equal(on(engine), "fold");
    await engine.click("fold");
    assert.match(row(engine, "J3 r1"), /Next\npaint it/);
    assert.ok(engine.find("row-found-J6-r1"));
  });
});

describe("by keyboard and by screen reader", () => {
  test("arrows go from result to result, Tab goes to every button, Enter presses", async () => {
    const project = lamps(...posted("J4 r1", { subject: "Gorse", tell: "ready" }), ...posted("J5 r1", { subject: "Bramble", tell: "ready" }));
    const engine = await dashboard(project);
    await engine.command("focus");
    assert.equal(on(engine), "show-J3-r1");
    await engine.key("down");
    assert.equal(on(engine), "show-J5-r1");
    await engine.key("up");
    await engine.key("enter");
    assert.match(row(engine, "J3 r1"), /Next\npaint it/);
    const seen = [];
    for (let i = 0; i < 7; i++) { await engine.key("tab"); seen.push(words(engine.find(on(engine))).split("\n").at(-1)); }
    assert.deepEqual(seen, ["Compare 2 with 1", "Report", "Gallery", "Reveal in Finder", "Discuss", "✓", "what J5 r1 did"]);
    await engine.key("shift-tab");
    assert.equal(on(engine), `read-${cardId("Bramble")}`);
    await engine.key("enter");
    assert.deepEqual(project.marked, ["J5 r1"]);
    assert.equal(on(engine), "hm-catchup");  // not on the next one, so Enter twice marks one
    await engine.key("enter");
    assert.equal(project.reads.length, 1);
    await engine.key("down");
    assert.equal(on(engine), "show-J4-r1");  // past the card that was ticked
    await engine.key("escape");
    assert.deepEqual(engine.ran.at(-1), ["pane.focus", { terminal: "t1a" }]);
  });

  test("the keyboard reaches the tabs, the parts that fold and the search, and comes out again", async () => {
    const project = lamps(...posted("J6 r1", { subject: "Nettle", tell: "history" }), "J7 dispatched · t7");
    project.declare({ J3: { subject: "Nettle" } }, { ...NETTLE, views: [{ name: "Rally" }, { name: "Tools" }] });
    const engine = await dashboard(project);
    await engine.command("focus");
    const seen = [];
    for (let i = 0; i < 4; i++) { await engine.key("down"); seen.push(on(engine)); }
    assert.deepEqual(seen, [`past-${cardId("Nettle")}`, "work", "past", "project"]);
    await engine.key("up");
    await engine.key("enter");
    await engine.key("down");
    assert.equal(walk(engine.tree).find((el) => el.kind === "Input").props.state, engine.keyboard);
    await engine.hover(true);
    await engine.hover(false);  // still at the list
    await engine.key("up");
    assert.equal(on(engine), "past");
    for (let i = 0; i < 3; i++) await engine.key("up");
    await engine.key("up");
    assert.equal(on(engine), "tab-1");
    await engine.key("enter");
    assert.match(engine.text, /Nothing here waits for you/);
  });

  test("putting a result away does not leave the keyboard on a button that is gone", async () => {
    const engine = await dashboard(lamps(...posted("J4 r1", { subject: "Gorse", tell: "ready" })));
    await engine.command("focus");
    await engine.key("enter");
    await engine.key("tab");
    await engine.key("tab");
    assert.equal(on(engine), "open-J3-r1-1");
    await engine.click("show-J3-r1");
    assert.equal(on(engine), "hm-catchup");
    await engine.key("down");
    assert.equal(on(engine), "show-J4-r1");  // on from there
  });

  test("every control has a name that starts with the words on it, and shows that it has the keyboard", async () => {
    const project = lamps(...posted("J4 r1"), ...posted("J6 r1", { subject: "Nettle", tell: "history" }), "J6 decision · fine", "J7 dispatched · t7", ...posted("J8 r1", { subject: "Sloe", tell: "history" }));
    project.declare({ J3: { subject: "Nettle", kind: "Car model", open: [PAGE, REPORT], launch: [project.launcher("jobs/j3-lamps")] } }, { ...NETTLE, views: [{ name: "Rally" }, { name: "Tools" }] });
    const engine = await dashboard(project);
    for (const id of ["show-J3-r1", `past-${cardId("Nettle")}`, "show-J6-r1", "work", "past", `past-${cardId("Sloe")}`]) await engine.click(id);
    await engine.type("j8");
    assert.equal(ids(engine, "launch-").length, 1);
    for (const button of engine.buttons) {
      const { id, accessibility_label: name } = button.props, first = words(button).split("\n").find((line) => /[a-z]/i.test(line));
      assert.ok(name, `${id} has no name`);
      if (first) assert.ok(name.startsWith(first), `${name} / ${first}`);
      assert.ok(button.props.focus, `${id} does not show that it has the keyboard`);
    }
    const names = engine.buttons.map((b) => b.props.accessibility_label);
    assert.equal(new Set(names).size, names.length, names.join("\n"));
    assert.equal(engine.button("show-J3-r1").props.accessibility_label, "Decide, Nettle, J3 r1: the lamps match your sheet, in rain too. Needs you: D4, shape 1 or 2. Hide the rest");
    assert.equal(engine.button("show-J4-r1").props.accessibility_label, "Result, J4 r1: what J4 r1 did. Show the rest");
    assert.equal(engine.button("tab-1").props.accessibility_label, "Tools, 0 open. Show this project");
  });

  test("what the keyboard held on to is let go of with the row", async () => {
    const engine = await dashboard(lamps(...posted("J4 r1", { subject: "Gorse", tell: "ready" }), ...posted("J6 r1", { subject: "Gorse", tell: "history" })));
    const kept = () => engine.handles.filter((handle) => !handle.released).length, closed = kept();
    for (let i = 0; i < 2; i++) {
      await engine.click("show-J4-r1");
      await history(engine, "Gorse");
      assert.equal(kept() > closed, i === 0);
    }
    assert.equal(kept(), closed);
    await engine.click(`read-${cardId("Gorse")}`);
    await engine.hover(false);
    assert.equal(kept(), closed - 4);  // its result, its tick, its Discuss and its history, which is in the one at the end now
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

  test("the list is not worked out again while it is drawn", async () => {
    const engine = await dashboard(lamps(...posted("J6 r1", { subject: "Nettle", tell: "history" })));
    const rows = engine.view.dash.list;
    engine.draw();
    assert.equal(engine.view.dash.list, rows);
  });

  test("being checked by herdr-app starts nothing", async () => {
    const engine = await dashboard(lamps(), { checking: true });
    assert.deepEqual([engine.execs, engine.watches, engine.timers], [[], [], []]);
  });
});

describe("text nobody vouches for", () => {
  test("it is drawn as plain text, wherever it is", async () => {
    const nasty = `\u202egnp.exe\u202c \u001b[31mred\u0007 \u200b**bold** ${"x".repeat(60000)}`, all = { what: nasty, see: nasty, needs: nasty, next: nasty };
    const project = new Project([...posted("J3 r1", all), ...posted("J4 r1", { ...all, tell: `decide · ${nasty}`, subject: `a${nasty}` }), ...posted("J5 r1", { ...all, tell: `history · ${nasty}` }), `J5 r1 tell · history · ${nasty}`,
      `J5 decision · ${nasty}`, `J6 dispatched · ${nasty}`, `J7 closed · ${nasty}`]);
    const engine = await dashboard(project);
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
    for (const id of ["show-J3-r1", "show-J4-r1", "work", "past", `past-${cardId("J5")}`, "show-J5-r1"]) await engine.click(id);
    plainly();
    await engine.type("red");
    for (const id of ids(engine, "show-found-")) await engine.click(id);
    assert.equal(ids(engine, "show-found-").length, 4);
    plainly();
  });
});
