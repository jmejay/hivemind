// Catch Up: the results in a project's run log that were posted to the person and are not yet marked read, each with an
// "I read it" button. Under them, what is finished but was not posted, and what has no result line.
//
// The log is the only record, and this file does not read it: catchup.py does, by the rules of Hivemind's guide (agent.md,
// section 7.9). What is drawn is its last answer. A press asks it to add one line for one result, and it refuses when
// anything is uncertain. Opening, refreshing or scrolling writes nothing, and reading approves nothing.
//
// A block of the layout may name a dashboard file in its props. dashboard.js then draws the project of that block, as cards.
// The header, the keyboard and when to look again are the same, and every other block is as described here.
//
// Hide folds this block to one line, so that the others in its column get the height, and Show gives it back what it had.

import { View, div } from "gpui-kit";
import { v_flex, h_flex, Button, Scrollbar, ScrollHandle } from "gpui-base";
import { watchFolder, focused, terminals, spaces, props, theme, nextCommand, pickFolder, run, checking, closeOverlay, layout, shared, setShared } from "herdr";

import { baseName, day, helper, keyOf, needsNothing, plain, summary } from "./common.js";
import { Dashboard } from "./dashboard.js";

const LOG = /^worker-log-.*\.md$/;
const MOST = 50;              // results drawn, unread ones first; the headings count them all. Herdr stops a drawing after 50 ms
const LOOK_EVERY = 30000;     // only where the folder cannot be watched
const BAR = 32;               // the height of the line that stays of a folded panel: "min" of its block in the layout, as for Desk
const FOLDED = 60;            // up to this height it is that line. Dragged taller, it is a panel again

export default class CatchUp extends View {
  init(_props, cx) {
    this.at = null;       // the terminal the person was last in, and its folder
    this.asked = null;    // what drawing last asked for
    this.answered = null; // what the last answer was for
    this.board = null;    // catchup.py's last answer
    this.why = null;      // or why there is none
    this.rows = [];       // the unread results as they stand on screen: { key, root, item, state, note, handle }
    this.rest = 0;        // how many more are unread
    this.stops = [];      // what the keyboard can go to, in the order drawn
    this.cursor = null;   // the row last marked by keyboard
    this.hovered = this.menu = this.asking = this.again = this.fresh = false;
    this.watching = new Map(); // by folder being watched: { now }
    this.dash = props()?.dashboard ? new Dashboard(this, props().dashboard) : null;
    this.handle = cx.focus_handle();
    this.handles = Object.fromEntries(["project", "fold", "refresh", "choose", "follow"].map((id) => [id, cx.focus_handle()]));
    this.scroll = ScrollHandle.new();
    // A press here must not take the keyboard from the terminal. It also counts as the pointer being on the list.
    this.pressed = (_e, cx) => { this.hovered = true; cx.stop_propagation(); };
    if (checking()) return;
    if (props()?.overlay) this.handle.focus();
    cx.spawn(async (cx) => {
      for (;;) {
        const command = await nextCommand();
        if (command === "refresh") this.load(cx, true);
        if (command === "focus") this.enter(cx);
        if (command === "toggle") this.toggle(cx);
      }
    });
  }

  // --- which project

  /** The terminal the person is in, or was in last. */
  seen() {
    const now = focused();
    if (now?.terminal && now.cwd) this.at = { terminal: now.terminal, folder: now.cwd };
    return this.at;
  }

  /** What to ask for: the project named in the layout, else the one chosen here, else the one the person is working in. */
  where() {
    const named = props()?.project || localStorage.getItem("project");
    if (named) return { args: ["--project", named] };
    let at = this.seen();
    if (!at) {
      const space = spaces().find((s) => s.active && s.folder);
      if (space) at = { terminal: space.machine ? `${space.machine}/` : "", folder: space.folder };
    }
    if (!at) return { why: "Click a terminal to see the results of the project it is in." };
    const machine = at.terminal.includes("/") ? at.terminal.split("/")[0] : null;
    if (machine) return { why: `That terminal is on ${machine}. Catch Up only reads run logs on this computer.` };
    return { args: this.folders(at).flatMap((folder) => ["--from", folder]) };
  }

  /** The terminal's folder, then that of the terminal that started it, and so on: a worker's results are in its root's log. */
  folders({ terminal, folder }) {
    const all = new Map(terminals().map((t) => [t.address, t])), seen = new Set([terminal]), list = [folder];
    for (let up = all.get(all.get(terminal)?.parent); up && !seen.has(up.address); up = all.get(up.parent)) {
      seen.add(up.address);
      if (up.cwd && !up.address.includes("/")) list.push(up.cwd);
    }
    return [...new Set(list)];
  }

  choose(cx) {
    cx.spawn(async (cx) => {
      const folder = await pickFolder({ prompt: "Show results" });
      if (!folder) return;
      localStorage.setItem("project", folder);
      this.menu = false;
      cx.notify();  // drawing notices that the project changed
    });
  }

  follow(cx) {
    localStorage.removeItem("project");
    this.menu = false;
    cx.notify();
  }

  // --- folding the panel away

  /** The block of the layout this copy is drawn in, if that is certain and it is one of a column's. A dialog has none, and of
   *  two blocks for the same project nothing says from in here which is which. */
  block() {
    if (props()?.overlay) return null;
    const mine = ({ mod, props: its }) => mod === "hm-catchup" && ["project", "dashboard"].every((key) => its?.[key] === props()?.[key]);
    const found = [];
    const look = (node, column) => {
      if (node?.content && mine(node.content)) found.push(column ? node : null);
      for (const child of node?.children ?? []) look(child, node.type === "column");
    };
    look(layout(), false);
    return found.length === 1 ? found[0] : null;
  }

  /** The size in the layout is the only record of this, so it is the same after a restart and cannot disagree with the screen. */
  folded(block = this.block()) { return !!block && (block.size?.px ?? Infinity) <= FOLDED; }

  /** Folds this block, or gives it back the size it had. No other block's size is touched. */
  toggle(cx) {
    const block = this.block();
    if (!block) return;
    const key = `hm-catchup.size.${block.id}`;
    if (this.folded(block)) run("layout.resize", { id: block.id, ...(shared(key) ?? { weight: 1 }) });
    else {
      setShared(key, block.size ?? { weight: 1 });
      if (this.typing()) {
        this.dash?.query.blur();
        this.handles.fold.focus();  // not on something that is not drawn any more
      }
      run("layout.resize", { id: block.id, px: BAR });
      this.menu = this.hovered = false;
      this.tidy(cx);
    }
    cx.notify();
  }

  // --- the list

  /** Asks the log again, once more if something changed while it was answering. `fresh` also starts the list over. */
  load(cx, fresh = false) {
    this.fresh ||= fresh;
    this.again = true;
    if (this.asking) return;
    this.asking = true;
    cx.spawn(async (cx) => {
      let said, where;
      while (this.again) {
        this.again = false;
        where = this.where();
        said = await (!where.args ? { ok: false, why: where.why }
          : this.dash ? this.dash.ask(where.args) : helper("catchup.py", ["list", "--most", `${MOST}`, ...where.args]));
      }
      this.asking = false;
      if (this.show(said, cx)) cx.notify();
      // After a refusal the folder stays watched, unless the project changed: a log can be gone for just a moment.
      const answered = JSON.stringify(where);
      const logs = said.ok ? [said.project, ...(said.others ?? []).map((other) => other.project)] : [];
      if (said.ok || answered !== this.answered) this.watch(logs.filter(Boolean).map((project) => project.logs ?? project.root), cx);
      this.answered = answered;
    });
  }

  look() { return JSON.stringify([this.board, this.why, this.rows.map(({ key, state, note }) => [key, state, note]), this.dash?.look()]); }

  /** Takes over an answer and says whether that changes anything on screen. */
  show(said, cx) {
    const before = this.look(), fresh = this.fresh;
    const root = said.ok ? said.project.root : null, which = (board) => JSON.stringify([board?.project.root, board?.others?.map((other) => other.file)]);
    const same = said.ok && which(this.board) === which(said);
    if (this.dash) {
      const held = same && this.within() && !fresh;
      Object.assign(this, { board: said.ok ? said : null, why: said.ok ? null : said.why, fresh: false });
      this.dash.take(this.board, held, fresh, cx);
      return fresh || this.look() !== before;
    }
    const old = same ? this.rows : [];
    const unread = new Map((said.unread ?? []).map((item) => [keyOf(item), item]));
    const rows = [];
    const take = (key, item) => {
      const row = old.find((r) => r.key === key) ?? { key, root, state: "unread", note: null, handle: cx.focus_handle() };
      if (row.state !== "saving") row.state = "unread";
      if (fresh) row.note = null;
      row.item = item;
      rows.push(row);
      unread.delete(key);
    };
    // While somebody is at the list, rows keep their places and new ones go below.
    if (this.within() && !fresh) {
      for (const row of old) {
        if (unread.has(row.key)) take(row.key, unread.get(row.key));
        else if (said.read.includes(row.key)) rows.push(Object.assign(row, { state: "read", note: null }));
      }
    }
    for (const [key, item] of [...unread]) take(key, item);
    for (const row of this.rows) if (!rows.includes(row)) row.handle.release();
    Object.assign(this, { board: said.ok ? said : null, why: said.ok ? null : said.why, rows, fresh: false,
      rest: said.ok ? said.counts.unread - said.unread.length : 0 });
    return fresh || this.look() !== before;
  }

  unreadCount() { return this.rows.filter((row) => row.state !== "read").length + this.rest; }

  /** Whether the keyboard is somewhere in the panel. */
  typing() { return !!this.dash?.held() || [this.handle, ...Object.values(this.handles), ...this.rows.map((row) => row.handle)].some((h) => h.is_focused()); }

  /** Whether somebody is at the list, so that nothing on it may move. Nobody is at one that is folded away. */
  within() { return !this.folded() && (this.hovered || this.typing()); }

  /** Rows that were read go when nobody is at the list any more, so that nothing moves under the pointer. */
  tidy(cx) {
    const read = this.rows.filter((row) => row.state === "read");
    this.rows = this.rows.filter((row) => row.state !== "read");
    for (const row of read) row.handle.release();
    if (read.length || this.dash?.tidy(cx)) cx.notify();
  }

  /** Watches these folders, and no other any more. */
  watch(folders, cx) {
    for (const [folder, { now }] of this.watching) {
      if (folders.includes(folder)) continue;
      this.watching.delete(folder);
      now?.cancel();
    }
    for (const folder of folders) if (!this.watching.has(folder)) this.watchOne(folder, cx);
  }

  watchOne(folder, cx) {
    const mine = { now: null };
    this.watching.set(folder, mine);
    cx.spawn(async (cx) => {
      while (this.watching.get(folder) === mine) {
        const first = !mine.now;
        let paths = [];
        try {
          mine.now = watchFolder(folder);
          if (first) this.load(cx);  // for what was written since the log was read
          paths = await mine.now;
        } catch { /* It cannot be watched: look now and then instead. */ }
        if (this.watching.get(folder) === mine && !paths.length) await cx.sleep(LOOK_EVERY);
        if (this.watching.get(folder) !== mine) return;
        // The folder itself in the batch means that anything may have changed.
        if (!paths.length || paths.some((path) => LOG.test(baseName(path)) || baseName(path) === baseName(folder))) this.load(cx);
      }
    });
  }

  // --- marking one result read

  holdOn(row) { return this.board?.hold ?? row.item.hold; }

  /** `item` is the result as it was drawn: if the log has other words for it by now, the helper refuses. */
  read(row, item, cx) {
    if (!this.rows.includes(row) || row.state !== "unread" || this.holdOn(row)) return;
    row.state = "saving";
    row.note = null;
    if (row.handle.is_focused()) {
      this.cursor = row.key;
      this.handle.focus();  // not on to the next result: Enter twice marks one
    }
    cx.notify();
    const { job, rev, seal } = item;
    cx.spawn(async (cx) => {
      const said = await helper("catchup.py", ["mark", "--project", row.root, "--job", job, "--rev", rev, "--seal", seal]);
      row.state = said.ok ? "read" : "unread";
      row.note = said.ok ? null : said.why;
      cx.notify();
      this.load(cx);  // the log has the last word, also when there was no answer
    });
  }

  // --- the keyboard

  enter(cx) {
    this.seen();  // to go back there, also where the layout says which project to show
    this.go(this.stops.find((stop) => stop.on && stop.key && !stop.part) ?? this.stops.find((stop) => stop.on));
    cx.notify();
  }

  go(stop) {
    stop?.handle.focus();
    if (stop?.place !== undefined) this.scroll.scroll_to_item(stop.place);
  }

  /** To the next control, or with `part` false to the next one that is not just a part of a result. */
  move(step, part = true) {
    const { stops } = this;
    let i = stops.findIndex((stop) => stop.handle?.is_focused());
    if (i < 0) i = stops.findLastIndex((stop) => stop.key && stop.key === this.cursor);
    if (i < 0 && step < 0) i = 0;
    for (let left = stops.length; left > 0; left--) {
      i = (i + step + stops.length) % stops.length;
      if (stops[i].on && (part || !stops[i].part)) return this.go(stops[i]);
    }
  }

  leave(cx) {
    if (this.menu) this.menu = false;
    else if (props()?.overlay) closeOverlay(props().overlay);
    else if (this.at) run("pane.focus", { terminal: this.at.terminal });
    if (!this.hovered) this.tidy(cx);
  }

  key(event, cx) {
    const step = { down: 1, tab: 1, up: -1, "shift-tab": -1 }[event.keystroke];
    if (step) this.move(step, event.keystroke.endsWith("tab"));
    else if (event.keystroke === "escape") this.leave(cx);
    else return;
    cx.stop_propagation();
    cx.notify();
  }

  // --- drawing

  button(t, id, name, handle, { on = true, quiet = false, key, place, click }) {
    this.stops.push({ handle, on, key, place });
    return Button.new(id).flex_none().h(24).px(quiet ? 4 : 10).flex().items_center().justify_center().rounded(5).border(1)
      .border_color(quiet ? t.chrome : on ? t.accent : t.border).text_size(11).text_color(on ? t.foreground : t.muted)
      .when(on, (el) => el.cursor_pointer().hover((s) => s.bg(t.hover)))
      .focus((s) => (quiet ? s.bg(t.selected).border_color(t.foreground) : s.bg(t.accent).text_color(t.chrome).border_color(t.foreground)))
      .disabled(!on).accessibility_label(name).track_focus(handle)
      .on_mouse_down("left", this.pressed).on_click(click);
  }

  counted() {
    const pending = this.board?.counts?.pending;
    return `${this.unreadCount()} unread${pending ? ` · ${pending} pending` : ""}`;
  }

  /** What Hide and Show do. The second click of a double click does not undo the first. */
  folding(cx, event) { if (event.click_count < 2) this.toggle(cx); }

  /** All that is drawn of a folded panel: how much is in it, and a press anywhere on it opens it again. */
  line(t) {
    const { board, dash } = this;
    const about = !board ? [] : dash ? dash.counts() : [{ name: plain(board.project.name, 60), count: this.counted(), any: this.unreadCount() > 0 }];
    const said = about.map(({ name, count, open }) => `${name}: ${count}${open === undefined ? "" : " open"}`).join(", ") || plain(this.why ?? "Reading the run log…", 160);
    return this.button(t, "fold", `Catch Up is folded. ${said.replace(/\.$/, "")}. Show it`, this.handles.fold, { quiet: true, click: (event, cx) => this.folding(cx, event) })
      .size_full().px(11).gap(10).justify_start().rounded(0)
      .child(h_flex().flex_none().gap(5).items_center().child(div().text_size(10).text_color(t.dim).child("▸"))
        .child(div().text_size(12).font_semibold().text_color(t.muted).child("Catch Up")))
      // Where it is too narrow for all of it this is cut off, and Show never is.
      .child(h_flex().flex_1().min_w(0).overflow_hidden().gap(10).items_center()
        .when(!about.length, (el) => el.child(div().min_w(0).truncate().text_color(t.muted).child(said)))
        .children(about.map(({ name, count, any }) => h_flex().min_w(0).gap(5).items_center().child(div().min_w(0).truncate().text_color(t.muted).child(name))
          .child(div().flex_none().text_color(any ? t.foreground : t.dim).child(count)))))
      .child(div().flex_none().text_color(t.muted).child("Show"));
  }

  header(t) {
    const unread = this.unreadCount(), news = this.dash?.news;
    const name = this.board ? plain(this.board.project.name, 60) : "";
    const count = !this.dash ? this.counted() : news ? `${news} new, press ↻` : "";
    return h_flex().flex_none().h(32).px(8).gap(6).items_center()
      .child(this.button(t, "project", `Catch Up${name && `: ${name}`}. Which project to show`, this.handles.project,
        { quiet: true, click: (_e, cx) => { this.menu = !this.menu; cx.notify(); } })
        .flex_1().min_w(0).gap(6).justify_start()
        .when(!!this.board, (el) => el.tooltip(plain(this.board.project.root)))
        .child(div().flex_none().text_size(12).font_semibold().text_color(t.muted).child("Catch Up"))
        .when(!!name, (el) => el.child(div().min_w(0).truncate().text_size(12).child(name)))
        .child(div().flex_none().text_size(10).text_color(t.muted).child(this.menu ? "▴" : "▾")))
      .when(!!this.board && !!count, (el) => el.child(div().id("count").role("status").flex_none().text_color(unread || news ? t.foreground : t.muted).child(count)))
      .when(!!this.block(), (el) => el.child(this.button(t, "fold", "Hide Catch Up", this.handles.fold, { quiet: true, click: (event, cx) => this.folding(cx, event) })
        .px(6).text_color(t.muted).tooltip("Fold this panel to one line").child("Hide")))
      .child(this.button(t, "refresh", "Refresh", this.handles.refresh, { quiet: true, click: (_e, cx) => this.load(cx, true) })
        .w(24).text_size(13).tooltip("Read the log again").child("↻"));
  }

  chooseButton(t) {
    return this.button(t, "choose", "Choose a project folder…", this.handles.choose, { click: (_e, cx) => this.choose(cx) }).child("Choose a project folder…");
  }

  chooser(t) {
    const fixed = props()?.project, chosen = localStorage.getItem("project");
    const say = (text) => div().text_color(t.muted).child(text);
    return v_flex().flex_none().px(12).pt(4).pb(10).gap(8).border_b(1).border_color(t.border)
      .child(say(fixed ? "The layout names this project." : chosen ? "You chose this project." : "This follows the terminal you are in."))
      .when(!!this.board, (el) => el.child(say(`Log folder: ${plain(this.board.project.logs)}`)))
      .children((this.board?.others ?? []).filter((other) => other.project).map(({ view, project }) => say(plain(`Log folder of ${view}: ${project.logs ?? `none yet, in ${project.root}`}`))))
      .when(!fixed, (el) => el.child(h_flex().flex_wrap().gap(6).child(this.chooseButton(t))
        .when(!!chosen, (el) => el.child(this.button(t, "follow", "Follow the terminal", this.handles.follow, { click: (_e, cx) => this.follow(cx) })
          .child("Follow the terminal")))));
  }

  heading(t, id, label, count, hint) {
    return v_flex().flex_none().px(12).pt(10).pb(6).gap(2)
      .child(h_flex().id(id).role("heading").gap(6).items_center()
        .child(div().font_semibold().text_color(t.foreground).child(label))
        .child(div().text_color(t.muted).child(String(count))))
      .when(!!hint, (el) => el.child(div().text_color(t.muted).child(hint)));
  }

  notice(t, text) { return div().flex_none().px(12).py(8).text_color(t.blocked).child(plain(text)); }

  /** One part of a result: what it is called, and what the log says there. */
  part(t, label, text, loud = false) {
    return h_flex().items_start().gap(8)
      .child(div().flex_none().w(60).text_color(loud ? t.blocked : t.muted).when(loud, (el) => el.font_semibold()).child(label))
      .child(div().flex_1().min_w(0).text_color(text ? t.foreground : t.muted).when(loud, (el) => el.font_semibold()).child(plain(text || "not written down")));
  }

  /** One result. `end` is what stands on the right of its first line, `below` what is said under it. */
  result(t, item, when, end, below) {
    return v_flex().id(`row-${item.job}-${item.rev}`).role("list_item").flex_none().px(12).pt(6).pb(10).gap(4).border_t(1).border_color(t.border)
      .child(h_flex().h(24).gap(8).items_center()
        .child(div().flex_none().text_size(12).font_semibold().child(`${item.job} ${item.rev}`))
        .child(div().flex_1().min_w(0).truncate().text_color(t.muted).child(when))
        .when(!!end, (el) => el.child(end)))
      .child(div().pb(2).text_size(12).line_height("17px").child(summary(item)))
      .when(!!item.news, (el) => el.child(this.part(t, "New", item.news, true)))  // told after it was read, so it is back
      .when(!!item.stage, (el) => el.child(this.part(t, "Stage", item.stage)))
      .when(!!item.see, (el) => el.child(this.part(t, "See", item.see)))
      .child(this.part(t, "Needs you", item.needs, !!item.needs && !needsNothing(item.needs)))
      .when(!!item.next, (el) => el.child(this.part(t, "Next", item.next)))
      .when(!!below, (el) => el.child(div().pt(2).text_color(t.blocked).child(plain(below ?? ""))));
  }

  unread(t, row, place) {
    const { item, key, state } = row;
    if (state === "read") {
      this.stops.push({ key, on: false });
      return this.result(t, item, `posted ${day(item.posted)}`, div().flex_none().px(10).text_color(t.done).child("✓ Read")).opacity(0.7);
    }
    const on = state === "unread" && !this.holdOn(row);
    const button = this.button(t, `read-${item.job}-${item.rev}`, `I read it: ${key}, ${summary(item, 160)}`, row.handle,
      { on, key, place, click: (_e, cx) => this.read(row, item, cx) }).child(state === "saving" ? "Saving…" : "I read it");
    return this.result(t, item, `posted ${day(item.posted)}`, button, item.hold ?? row.note);
  }

  render(cx) {
    const t = theme(), where = JSON.stringify(this.where());
    if (where !== this.asked && !checking()) {
      this.asked = where;
      this.load(cx);
    }
    // Whoever was at the list may have left without the pointer having been on it.
    if (this.dash?.next && !this.within()) cx.spawn(async (cx) => { await cx.sleep(0); if (!this.within()) this.tidy(cx); });
    this.stops = [];
    const frame = v_flex().id("hm-catchup").role("region").accessibility_label("Catch Up").size_full().min_h(0).overflow_hidden()
      .bg(t.chrome).text_color(t.foreground).text_size(11).line_height("15px").border_t(1).border_color(t.border)
      .track_focus(this.handle).on_key_down((e, cx) => this.key(e, cx))
      .on_hover((on, cx) => { this.hovered = on; if (!on && !this.within()) this.tidy(cx); })
      .on_mouse_down("left", this.pressed);
    if (this.folded()) return frame.child(this.line(t));
    const { board, rows } = this;
    const header = this.header(t), menu = this.menu ? this.chooser(t) : null, tabs = board && this.dash && board.views.length > 1 ? this.dash.tabs(t) : null;
    const list = [];
    const more = (n, say) => { if (n > 0) list.push(div().flex_none().px(12).py(8).text_color(t.muted).child(`${n} ${say}`)); };
    const section = (id, label, hint, room, draw) => {
      const all = board.counts[id], drawn = board[id].slice(0, room);
      if (!all) return;
      list.push(this.heading(t, id, label, all, hint));
      for (const item of drawn) list.push(draw(item, list.length));
      more(all - drawn.length, "not shown here");
    };
    if (!board) {
      list.push(div().flex_none().px(12).py(10).text_size(12).line_height("17px").text_color(t.muted).child(plain(this.why ?? "Reading the run log…")));
      if (this.why && !menu && !props()?.project) list.push(h_flex().flex_none().px(12).child(this.chooseButton(t)));
    } else {
      if (board.hold) list.push(this.notice(t, `Nothing can be marked read just now. ${board.hold}`));
      if (this.dash) this.dash.draw(t, list);
      else {
        list.push(this.heading(t, "unread", "Unread", this.unreadCount(),
          rows.length ? "“I read it” adds a line to the run log. It approves nothing." : "Nothing unread: every result posted to you is marked read."));
        for (const row of rows.slice(0, MOST)) list.push(this.unread(t, row, list.length));
        more(Math.max(0, rows.length - MOST) + this.rest, "more, shown as you mark these read");
        section("pending", "Pending", "Finished, but the root has not posted these to you yet.", Math.max(0, MOST - rows.length), (item) => this.result(t, item, `finished ${day(item.log)}`));
        section("missing", "No result written", "Finished, and nobody wrote down what came of it. Ask the root.", MOST,
          (item) => div().flex_none().px(12).py(6).border_t(1).border_color(t.border).child(plain(item.line)));
      }
    }
    return frame.child(header).when(!!menu, (el) => el.child(menu)).when(!!tabs, (el) => el.child(tabs))
      // Scrolls the way Herdr's own Changes panel does: overflow_y_scrollbar() wraps the list and loses its share of the height.
      .child(div().flex_1().min_h(0).relative()
        .child(v_flex().id("results").role("list").absolute().inset_0().overflow_y_scroll().track_scroll(this.scroll).children(list))
        .child(Scrollbar.vertical("results").absolute().inset_0()));
  }
}
