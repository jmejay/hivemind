// A stand-in for Herdr's mod engine, just big enough to draw the Catch Up panel and press its buttons without a window.
// It keeps the rules the real one has (never keep a `cx`, never notify while drawing, a click on a focusable control takes
// the keyboard unless the mouse press is stopped), and `exec` really runs the panel's helper, on projects made for a test.
// It cannot tell whether a style exists or how the panel looks: `herdr-app check` and a person do that.

import { execFile } from "node:child_process";
import { createHash } from "node:crypto";
import { chmodSync, cpSync, existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, realpathSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { extname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

export const MOD = fileURLToPath(new URL("../mods/hm-catchup", import.meta.url));

/** What a card is called in the ids of its controls, as subjects.py says it. */
export const cardId = (name) => createHash("sha256").update(name.trim().toLowerCase()).digest("hex").slice(0, 8);

/** Copies the mod to a folder. With `state`, the copy opens in that state: `said` is an answer of the helper, `rows` what to
 *  set on its rows, `menu` whether the menu is open, `press` a result whose button's action runs at once. With `dash`, `said` is
 *  an answer of subjects.py and is drawn as a dashboard: `opened` and `saving` have ids, `notes` what is said under a row or a
 *  card, `states` how a result stands by now, `query` what is searched for, `tab` which project is shown, and `next` a newer
 *  answer that waits. `size` is that of a block of its own in a column, which a check does not have. */
export function install(folder, state) {
  mkdirSync(folder, { recursive: true });
  for (const name of readdirSync(MOD)) if ([".js", ".json", ".py"].includes(extname(name))) cpSync(join(MOD, name), join(folder, name));
  if (!state) return;
  renameSync(join(folder, "main.js"), join(folder, "panel.js"));
  writeFileSync(join(folder, "main.js"), `import CatchUp from "./panel.js";
${state.dash ? 'import { Dashboard } from "./dashboard.js";' : ""}
const STATE = ${JSON.stringify(state)};
export default class extends CatchUp {
  init(props, cx) {
    super.init(props, cx);
    this.hovered = true;
    if (STATE.dash) this.dash = new Dashboard(this, "nettle.json");
    if (STATE.said) this.show(STATE.said, cx);
    if (STATE.dash) {
      const { dash } = this, { opened = [], saving = [], notes = {}, states = {}, query = "", tab = 0, next } = STATE.dash;
      Object.assign(dash, { opened: new Set(opened), saving: new Set(saving), notes: new Map(Object.entries(notes)), tab });
      for (const card of dash.now?.cards ?? []) for (const item of card.items) item.state = states[item.job + " " + item.rev] ?? item.state;
      if (query) dash.query.set_value(query);
      if (next) this.show(next, cx);
      dash.arrange(cx);
    }
    (STATE.rows ?? []).forEach((set, i) => Object.assign(this.rows[i], set));
    this.menu = STATE.menu ?? false;
    if (STATE.size) this.block = () => ({ id: "hm-catchup", size: STATE.size });
    if (STATE.press) for (const row of this.rows) if (row.key === STATE.press) this.read(row, row.item, cx);
  }
}
`);
}

const COLORS = ("background foreground surface canvas chrome popover raised hover selected border input muted dim accent accent_foreground "
  + "solid solid_foreground selection working blocked done idle unknown").split(" ").concat(Array.from({ length: 16 }, (_, i) => `ansi${i}`));

class Element {
  constructor(kind, id) { this.kind = kind; this.kids = []; this.props = id === undefined ? {} : { id }; }
}
const isElement = (x) => x?.[Symbol.for("element")] === true;

function element(kind, id) {
  const el = new Element(kind, id);
  const self = new Proxy(el, {
    get(_, name) {
      if (name === Symbol.for("element")) return true;
      if (typeof name === "symbol" || name in el) return el[name];
      if (name === "child") return (kid) => {
        if (!isElement(kid) && typeof kid !== "string") throw new TypeError(`child() was given ${typeof kid}, not an element or text`);
        el.kids.push(kid);
        return self;
      };
      if (name === "children") return (kids) => { kids.forEach((kid) => self.child(kid)); return self; };
      if (name === "when") return (yes, then) => {
        if (typeof yes !== "boolean") throw new TypeError(`when() was given ${typeof yes}, not true or false`);
        if (yes) then(self);
        return self;
      };
      return (...args) => {
        if (args.includes(undefined)) throw new TypeError(`${name}() was given undefined`);
        if (name === "hover" || name === "focus") args[0](element("style"));  // the declaration has to run
        el.props[name] = args.length > 1 ? args : args[0] ?? true;
        return self;
      };
    },
  });
  return self;
}

/** Every node of a layout, parents first. */
export const nodes = (node) => (node ? [node, ...(node.children ?? []).flatMap(nodes)] : []);

/** Every element of a tree, parents first. */
export const walk = (el) => (isElement(el) ? [el, ...el.kids.flatMap(walk)] : []);
/** The words of a tree, in reading order, one element's text per line. */
export const words = (el) => (isElement(el) ? el.kids.map(words).filter(Boolean).join("\n") : el);

export class Engine {
  constructor({ focus = null, spaces = [], terminals = [], agents = [], props = {}, storage = {}, state = null, checking = false, layout = null, shared = {} } = {}) {
    this.dir = realpathSync(mkdtempSync(join(tmpdir(), "hm-panel-")));
    Object.assign(this, { focus, props, layout, shared: new Map(Object.entries(shared)), storage: new Map(Object.entries(storage)), spaces, terminals, agents, execs: [], running: new Set(), ran: [], watches: [],
      clipboard: null, pasted: [], refuses: null, comesUp: true, askedWhileDrawing: [],  // `comesUp`: whether a terminal that is asked for gets the focus
      asked: [], waiting: [], picked: null, keyboard: null, drawing: false, dirty: false, draws: 0, failed: [], timers: [], checking,
      gate: null, late: null, canWatch: true, handles: [] });  // `gate` holds a program back, `late` holds its answer
    const app = join(this.dir, "app");
    install(join(app, "mods", "hm-catchup"), state);
    mkdirSync(join(this.dir, "home"));
    mkdirSync(join(this.dir, "bin"));
    for (const name of ["open", "glow"]) {  // first on the path, so that no test can open anything for real
      writeFileSync(join(this.dir, "bin", name), `#!/bin/sh\nfor word in ${name} "$@"; do printf '%s\\0' "$word" >> "${this.dir}/opened"; done\nprintf '\\n' >> "${this.dir}/opened"\n`);
      chmodSync(join(this.dir, "bin", name), 0o755);
    }
    writeFileSync(join(app, "package.json"), '{ "type": "module" }');
    const stub = (name, code) => {
      mkdirSync(join(app, "node_modules", name), { recursive: true });
      writeFileSync(join(app, "node_modules", name, "package.json"), `{ "name": "${name}", "type": "module", "exports": "./index.js" }`);
      writeFileSync(join(app, "node_modules", name, "index.js"), `const e = globalThis[Symbol.for("engine ${this.dir}")];\n${code}`);
    };
    globalThis[Symbol.for(`engine ${this.dir}`)] = this;
    stub("gpui-kit", "export class View {}\nexport const div = () => e.element('div');\n");
    stub("gpui-base", ["export const v_flex = () => e.element('v_flex');", "export const h_flex = () => e.element('h_flex');",
      "export const Button = { new: (id) => e.element('Button', id) };",
      "export const Scrollbar = { vertical: () => e.element('Scrollbar') };",
      "export const InputState = { new: (options) => e.input(options) };",
      "export const Input = { new: (state) => e.field(state) };",
      "export const ScrollHandle = { new: () => ({ to: null, scroll_to_item(i) { this.to = i; } }) };"].join("\n"));
    stub("herdr", ["exec", "watchFolder", "focused", "spaces", "terminals", "agents", "props", "appHome", "home", "theme", "nextCommand", "pickFolder", "run", "checking", "closeOverlay",
      "layout", "shared", "setShared"]
      .map((name) => `export const ${name} = (...args) => e.${name}_(...args);`).join("\n"));
  }

  element(kind, id) { return element(kind, id); }

  // --- what the `herdr` module offers

  exec_(command, args = [], options = {}) {
    const call = { command, args };
    this.execs.push(call);
    const done = Promise.resolve(this.gate?.(call)).then(() => new Promise((resolve, reject) => {
      execFile(command, args, { env: { PATH: `${this.dir}/bin:${process.env.PATH}`, HOME: join(this.dir, "home"), TMPDIR: this.dir }, timeout: options.timeout ?? 30000,
        maxBuffer: 8 << 20 }, (error, stdout, stderr) => (error && typeof error.code !== "number" ? reject(error) : resolve({ code: error?.code ?? 0, stdout, stderr })));
    })).then(async (answer) => { await this.late?.(call); return answer; });
    this.running.add(done);
    const over = () => this.running.delete(done);
    done.then(over, over);
    return done;
  }
  watchFolder_(dir) {
    if (!this.canWatch) return Object.assign(Promise.reject(new Error("too many folders")), { cancel() {} });
    let settle;
    const watch = Object.assign(new Promise((resolve) => { settle = resolve; }), { dir, open: true, cancel: () => watch.end([]) });
    watch.end = (paths) => { watch.open = false; settle(paths); };
    this.watches.push(watch);
    return watch;
  }
  focused_() { return this.focus && { space: "s1", tab: "t1", pane: "p1", agent: null, shown: null, selection: null, ...this.focus, ...(this.keyboard && { terminal: null, cwd: null }) }; }
  spaces_() { return this.spaces; }
  terminals_() { if (this.drawing) this.askedWhileDrawing.push("terminals"); return this.terminals; }
  agents_() { if (this.drawing) this.askedWhileDrawing.push("agents"); return this.agents; }
  props_() { return this.props; }
  appHome_() { return join(this.dir, "app"); }
  home_() { return join(this.dir, "home"); }
  theme_() { return new Proxy({}, { get(_, name) { if (!COLORS.includes(name)) throw new Error(`theme() has no color ${String(name)}`); return `#${name}`; } }); }
  nextCommand_() { return this.asked.length ? Promise.resolve(this.asked.shift()) : new Promise((resolve) => this.waiting.push(resolve)); }
  pickFolder_() { return Promise.resolve(this.picked); }
  checking_() { return this.checking; }
  layout_() { return structuredClone(this.layout); }
  shared_(key) { return structuredClone(this.shared.get(key)); }
  setShared_(key, value) { this.shared.set(key, structuredClone(value)); this.dirty = true; return null; }
  closeOverlay_(id) { this.ran.push(["overlay.close", { id }]); return null; }
  run_(name, args = {}) {
    if (this.refuses === name) throw new Error(`${name} is not possible just now`);
    this.ran.push([name, args]);
    if (name === "pane.focus") {
      this.keyboard?.blur?.();
      this.keyboard = null;
      if (this.comesUp) this.focus = { ...this.focus, terminal: args.terminal, cwd: this.terminals.find((t) => t.address === args.terminal)?.cwd ?? this.focus?.cwd };
      this.dirty = true;
    }
    if (name === "layout.resize") {
      const node = nodes(this.layout).find((node) => node.id === args.id);
      if (!node) throw new Error(`no block ${args.id} in the layout`);
      node.size = args.px === undefined ? { weight: args.weight } : { px: Math.max(args.px, node.min ?? 0) };
      this.dirty = true;
    }
    if (name === "terminal.paste") this.pasted.push({ into: this.focused_()?.shown ?? this.focused_()?.terminal, text: this.clipboard });
    return null;
  }
  /** What was opened, as [program, ...arguments]. */
  get opened() {
    const file = join(this.dir, "opened");
    return existsSync(file) ? readFileSync(file, "utf8").split("\n").filter(Boolean).map((line) => line.split("\0").slice(0, -1)) : [];
  }

  // --- contexts: each is good for its own callback only

  context(what) {
    const cx = { live: true, stopped: false };
    const use = (name) => { if (!cx.live) throw new Error(`cx.${name} after ${what} was over`); };
    const later = (repeat) => (ms, run) => { use("timer"); const timer = { ms, run, repeat, live: true }; this.timers.push(timer); return { cancel() { timer.live = false; } }; };
    return Object.assign(cx, {
      notify: () => { use("notify"); if (this.drawing) throw new Error("cx.notify while drawing"); this.dirty = true; },
      spawn: (body) => { use("spawn"); this.task(body); },
      sleep: (ms) => { use("sleep"); return new Promise((resolve) => this.timers.push({ ms, run: resolve, live: true })); },
      stop_propagation: () => { use("stop_propagation"); cx.stopped = true; },
      write_to_clipboard: (text) => { use("write_to_clipboard"); this.clipboard = text; },
      read_from_clipboard: () => { use("read_from_clipboard"); return this.clipboard ?? undefined; },
      focus_handle: () => { use("focus_handle"); if (this.drawing) throw new Error("cx.focus_handle while drawing"); return this.handle(); },
      timer: { after: later(false), every: later(true) },
    });
  }
  handle() {
    const engine = this;
    const handle = { released: false, focus() { if (this.released) throw new Error("a released focus handle"); engine.keyboard?.blur?.(); engine.keyboard = this; engine.dirty = true; },
      is_focused() { if (this.released) throw new Error("a released focus handle"); return engine.keyboard === this; }, release() { this.released = true; return true; } };
    this.handles.push(handle);
    return handle;
  }
  /** The state of a text field. It has the keyboard for itself, and says so with events, as Herdr's does. */
  input({ placeholder = "", value = "" } = {}) {
    if (this.drawing) throw new Error("InputState.new while drawing");
    const engine = this, heard = {};
    const state = { placeholder, text: value, value: () => state.text, set_value(text) { state.text = text; }, release: () => true,
      on(event, run) { heard[event] = run; return true; }, say(event) { if (heard[event]) engine.call(heard[event], {}); },
      focus() { if (engine.keyboard !== state) { engine.keyboard = state; engine.dirty = true; state.say("focus"); } },
      blur() { if (engine.keyboard === state) { engine.keyboard = null; engine.dirty = true; state.say("blur"); } }, is_focused: () => engine.keyboard === state };
    return state;
  }
  field(state) {
    const el = element("Input");
    el.props.state = el.props.track_focus = state;  // the keyboard finds it the way it finds a control
    return el;
  }
  /** What somebody types in the field on screen, in the place of what is there. */
  async type(text) {
    const { state } = walk(this.tree).find((el) => el.kind === "Input").props;
    state.focus();
    state.set_value(text);
    state.say("change");
    await this.settle();
  }
  task(body) {
    const cx = this.context("its task");
    (async () => { try { await body(cx); } catch (error) { this.failed.push(error); } finally { cx.live = false; } })();
  }
  call(handler, ...args) {
    const cx = this.context("its event");
    try { handler(...args, cx); } finally { cx.live = false; }
    return cx;
  }

  // --- the window, as a test uses it

  async open() {
    Object.defineProperty(globalThis, "localStorage", { configurable: true, value: { getItem: (k) => this.storage.get(k) ?? null,
      setItem: (k, v) => { this.storage.set(k, String(v)); }, removeItem: (k) => { this.storage.delete(k); } } });
    const { default: Mod } = await import(pathToFileURL(join(this.dir, "app", "mods", "hm-catchup", "main.js")));
    this.view = new Mod(this.props);
    const cx = this.context("init");
    this.view.init(this.props, cx);
    this.draw();
    await this.settle();
    return this;
  }
  close() { delete globalThis[Symbol.for(`engine ${this.dir}`)]; rmSync(this.dir, { recursive: true, force: true }); }

  draw() {
    this.drawing = true;
    this.dirty = false;
    const cx = this.context("render");
    try { this.tree = this.view.render(cx); } finally { this.drawing = false; cx.live = false; }
    this.draws += 1;
    const ids = walk(this.tree).filter((el) => el.props.id !== undefined).map((el) => String(el.props.id));
    if (new Set(ids).size !== ids.length) throw new Error(`two elements have the same id: ${ids}`);
  }
  /** Runs until nothing is in flight and nothing is waiting to be drawn. A watch, a command or a timer may still be pending. */
  async settle({ held = false } = {}) {
    for (let quiet = 0; quiet < 3;) {
      if (this.running.size && !held) { await Promise.allSettled(this.running); quiet = 0; }
      await new Promise((resolve) => setImmediate(resolve));
      if (this.dirty) { this.draw(); quiet = 0; } else quiet += 1;
    }
    if (this.failed.length) throw this.failed[0];
  }
  async elapse(ms) {
    const due = this.timers.filter((t) => t.live && t.ms <= ms);
    for (const timer of due) { if (!timer.repeat) timer.live = false; this.task((cx) => timer.run(cx)); }
    await this.settle();
  }

  get text() { return words(this.tree); }
  get buttons() { return walk(this.tree).filter((el) => el.kind === "Button"); }
  find(id) { return walk(this.tree).find((el) => el.props.id === id) ?? null; }
  button(id) {
    const el = this.find(id);
    if (el?.kind !== "Button") throw new Error(`no button ${id} on screen; there are ${this.buttons.map((b) => b.props.id)}`);
    return el;
  }
  path(target, el = this.tree) {
    if (el === target) return [el];
    for (const kid of isElement(el) ? el.kids : []) { const below = this.path(target, kid); if (below) return [...below, el]; }
    return null;
  }
  /** One click of the mouse on a control as it is drawn now: down (which may take the keyboard, as in GPUI), then up. `count` is
   *  2 for the second click of a double click, also when something else is under the pointer by then. */
  press(el, count = 1) {
    const path = this.path(el);
    if (!path) throw new Error("that control is not on screen");
    for (const at of path) {
      if (at.props.on_mouse_down?.[0] === "left" && this.call(at.props.on_mouse_down[1], { button: "left", click_count: count }).stopped) break;
      if (at.props.track_focus) { at.props.track_focus.focus(); break; }
    }
    if (el.props.disabled !== true) this.call(el.props.on_click, { click_count: count, modifiers: {} });
  }
  async click(id) { this.press(this.button(id)); await this.settle(); }
  /** One key, sent along the path from whatever has the keyboard. Enter and Space work a focused button, as in GPUI. */
  async key(keystroke) {
    const at = walk(this.tree).find((el) => el.props.track_focus?.is_focused());
    if (!at) throw new Error(this.keyboard ? "the keyboard is on something that is not drawn" : "the panel does not have the keyboard");
    for (const el of this.path(at)) if (el.props.on_key_down && this.call(el.props.on_key_down, { key: keystroke.split("-").pop(), keystroke, modifiers: {} }).stopped) break;
    if (["enter", "space"].includes(keystroke) && at.kind === "Button" && at.props.disabled !== true) this.call(at.props.on_click, { click_count: 1, modifiers: {} });
    await this.settle();
  }
  async hover(on) { this.call(this.tree.props.on_hover, on); await this.settle(); }
  async go(focus) { this.focus = focus; this.keyboard?.blur?.(); this.keyboard = null; this.dirty = true; await this.settle(); }
  async command(name) { const next = this.waiting.shift(); if (next) next(name); else this.asked.push(name); await this.settle(); }
  /** Files changed: whoever waits for a folder above them hears of it. */
  async changed(...paths) {
    for (const watch of this.watches.filter((w) => w.open && paths.some((p) => p.startsWith(w.dir)))) watch.end(paths);
    await this.settle();
  }
}
