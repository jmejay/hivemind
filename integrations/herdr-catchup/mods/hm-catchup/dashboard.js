// The dashboard: how the Catch Up panel draws its results when the layout names a dashboard file. A result is a short row. A
// press on it shows the rest of it, with what that file declares for its job: pages, reports, a folder, and launchers that
// somebody reviewed. What still waits for an answer comes first.
//
// The list, the log and marking a result read are main.js's, and work as they do without this. Nothing here writes to a log,
// and opening, discussing or launching something never marks it read. dashboard.py is what opens things. It is told a job, a
// revision and which button was pressed, so no text from a log ever says what is opened.

import { div } from "gpui-kit";
import { v_flex, h_flex, Button } from "gpui-base";
import { agents, appHome, focused, run, terminals } from "herdr";

import { baseName, day, helper, keyOf, needsNothing, plain, summary } from "./common.js";

const AGAIN = 1500;  // ms until the same button can be pressed again: a double click is one press
const LOOK = 50;     // ms between looks at whether the controller has come to the front, and
const LOOKS = 40;    // how many before giving up
const NOTHING = { kind: null, decided: {}, open: [], launch: [], reveal: null, gone: [] };

const idOf = (item) => `${item.job}-${item.rev}`;

export class Dashboard {
  constructor(view, file) {
    this.view = view;          // the panel: its rows, its keyboard and its way of marking a result read
    this.file = /^[/~]/.test(file) ? file : `${appHome()}/${file}`;
    this.said = null;          // dashboard.py's last answer
    this.told = null;          // what is said to be the matter with the file
    this.opened = new Set();   // the results that show the rest of themselves, by key
    this.notes = new Map();    // what came of the last press, by key: { text, bad }
    this.busy = new Set();     // the buttons at work, by id
    this.handles = new Map();  // what the keyboard can hold on to, by id. The ticks have the rows' own
  }

  ask() { return helper("dashboard.py", ["show", "--file", this.file]); }

  // --- what is known about a result

  get usable() { return !!this.said?.ok && this.said.project === this.view.board?.project.root; }

  /** What the file declares for this revision, or else for the job. */
  declared(item) {
    const jobs = this.usable ? this.said.jobs : {};
    return jobs[keyOf(item)] ?? jobs[item.job] ?? NOTHING;
  }

  /** What the person answered: as the log has it, or else as the file says. */
  decided(item) { return item.decided ?? this.declared(item).decided[item.rev]; }

  waits(item) { return !!item.needs && !needsNothing(item.needs.replace(/ yet\b/i, "")) && !this.decided(item); }

  /** What is the matter with the file, if anything. */
  trouble() {
    const { said } = this;
    if (!said) return null;
    if (!said.ok) return `Nothing can be opened from here. ${said.why}`;
    if (!this.usable) return `Nothing can be opened from here: the dashboard file is for ${said.project}.`;
    return said.problems.length ? `${baseName(this.file)}: ${said.problems.join(" ")}` : null;
  }

  look() { return [this.said, this.told]; }

  /** Takes over an answer. While somebody is at the list it stays `held`: nothing on it changes places. */
  take(said, held, cx) {
    this.said = said ?? this.said;
    if (held) {
      for (const row of this.view.rows) row.asks ??= false;  // what is new goes below
      this.controls(cx);
    } else this.arrange(cx);
  }

  /** Puts every unread result where it belongs, and says whether that moves anything. */
  arrange(cx) {
    let moved = this.told !== this.trouble();
    this.told = this.trouble();
    for (const row of this.view.rows) {
      const asks = this.waits(row.item);
      moved ||= asks !== row.asks;
      row.asks = asks;
    }
    this.controls(cx);
    return moved;
  }

  // --- opening and closing a result

  toggle(item, place, cx) {
    const key = keyOf(item);
    if (this.opened.delete(key)) {
      this.notes.delete(key);
      this.view.cursor = key;
    } else {
      this.opened.add(key);
      this.view.scroll.scroll_to_item(place);
      this.view.load(cx);  // a file or a launcher may have changed since the log did
    }
    this.controls(cx);
    cx.notify();
  }

  /** What a press does, except the second one of a double click: what it lands on may have come under the pointer just then. */
  once(act) { return (event, cx) => { if (event.click_count < 2) act(cx); }; }

  /** Makes what the keyboard holds on to for every control, and lets go of the rest. Drawing may not, so whatever changes the controls does. */
  controls(cx) {
    const { view } = this, items = [...view.rows.map((row) => row.item), ...(view.board?.pending ?? [])];
    const keys = new Set(items.map(keyOf)), wanted = new Set();
    for (const key of this.opened) if (!keys.has(key)) this.opened.delete(key);
    for (const key of this.notes.keys()) if (!keys.has(key)) this.notes.delete(key);
    for (const item of items) {
      wanted.add(`show-${idOf(item)}`);
      if (this.opened.has(keyOf(item))) for (const { id } of this.buttons(item)) wanted.add(id);
    }
    for (const [id, handle] of this.handles) {
      if (wanted.has(id)) continue;
      if (handle.is_focused()) view.handle.focus();
      handle.release();
      this.handles.delete(id);
    }
    for (const id of wanted) if (!this.handles.has(id)) this.handles.set(id, cx.focus_handle());
  }

  // --- what can be done about a result

  /** Its buttons in the order drawn. `press` gives { ok, why, note, tab }: a tab is opened, and what went wrong or was done is said. */
  buttons(item) {
    const { open, launch, reveal } = this.declared(item), id = idOf(item);
    const asks = (verb, one) => () =>
      helper("dashboard.py", [verb, "--file", this.file, "--job", item.job, "--rev", item.rev, ...(one ? ["--id", one.id] : [])]);
    return [
      ...open.map((link, i) => ({ id: `open-${id}-${i}`, label: plain(link.label, 60), look: i ? "other" : "main", press: asks("open", link) })),
      ...launch.map((one, i) => ({ id: `launch-${id}-${i}`, label: `Launch: ${plain(one.label, 60)}`, look: "launch",
        tooltip: "Starts it in a new tab, as it was reviewed", press: asks("launch", one) })),
      { id: `discuss-${id}`, label: "Discuss", look: "quiet", tooltip: "Puts the reference in the controller's prompt. You send it",
        press: (cx) => this.discuss(item, cx) },
      ...(reveal ? [{ id: `reveal-${id}`, label: "Reveal in Finder", look: "quiet", tooltip: plain(reveal, 60), press: asks("reveal") }] : []),
    ];
  }

  press(item, button, cx) {
    const key = keyOf(item);
    if (this.busy.has(button.id)) return;
    this.busy.add(button.id);
    this.notes.delete(key);
    cx.notify();
    cx.spawn(async (cx) => {
      let said;
      try {
        said = await button.press(cx);
        if (said.tab) run("tab.new", said.tab);
      } catch (error) {
        said = { ok: false, why: `That did not work: ${error?.message ?? error}` };
      }
      if (!said.ok || said.note) this.notes.set(key, { text: said.ok ? said.note : said.why, bad: !said.ok });
      cx.notify();
      await cx.sleep(AGAIN);
      this.busy.delete(button.id);
      cx.notify();
    });
  }

  /** The declared controller, if there is still an agent in it, on this computer and at work on this project. */
  controller() {
    const { controller: to, project } = this.said;
    const there = terminals().some((t) => t.address === to && t.state === "live" && (t.cwd === project || t.cwd?.startsWith(`${project}/`)));
    return there && !to.includes("/") ? agents().find((agent) => agent.address === to) : undefined;
  }

  /** Leaves the result's reference in the controller's prompt, for the person to go on from and send. Unless it is certain that
   *  it lands there and can do no harm, it is only copied. */
  async discuss(item, cx) {
    const words = `About ${keyOf(item)}: `, to = this.usable ? this.said.controller : null;
    const copied = (why) => ({ ok: true, note: `Copied “${words.trim()}”. ${why}` });
    cx.write_to_clipboard(words);
    if (!to) return copied("No terminal is declared to discuss it in, so paste it where you want it.");
    if (!this.controller()) return copied(`${to} is not an agent at work on this project any more, so paste it where you want it.`);
    run("pane.focus", { terminal: to });
    for (let look = 0; look < LOOKS; look++) {
      if (this.controller()?.status === "blocked") return copied(`${to} is waiting for an answer of its own, so nothing was put in its prompt.`);
      await cx.sleep(LOOK);
      const now = focused();
      if (now?.terminal !== to || now.shown || !this.controller()) continue;
      if (cx.read_from_clipboard() !== words) return { ok: true, note: `Something else was copied meanwhile, so nothing was put in ${to}'s prompt.` };
      run("terminal.paste");  // one line, and pasting never presses Enter
      return { ok: true, note: `“${words.trim()}” is in ${to}'s prompt. It is not sent.` };
    }
    return copied(`${to} did not come to the front, so nothing was put in its prompt.`);
  }

  // --- drawing

  /** The unread results, those that wait for an answer first, `most` of them in all. */
  unread(t, list, most) {
    const { view } = this, groups = { waiting: [], unread: [] };
    if (this.told) list.push(view.notice(t, this.told));
    for (const row of view.rows) groups[row.asks ? "waiting" : "unread"].push(row);
    const count = (rows) => rows.filter((row) => row.state !== "read").length;
    const hint = "Press a result for the rest. ✓ marks it read, and approves nothing.";
    if (!view.rows.length) list.push(view.heading(t, "unread", "Unread", view.rest, "Nothing unread: every result posted to you is marked read."));
    for (const [id, label, rows, more, say] of [["waiting", "Needs you", groups.waiting, 0, hint],
      ["unread", "To read", groups.unread, view.rest, groups.waiting.length ? "Nothing to answer here." : hint]]) {
      if (!rows.length) continue;
      list.push(view.heading(t, id, label, count(rows) + more, say));
      for (const row of rows.slice(0, most)) list.push(this.row(t, row, list.length));
      most = Math.max(0, most - rows.length);
    }
  }

  row(t, row, place) {
    const { item, state } = row, read = state === "read";
    const tick = () => (read
      ? div().id(`done-${idOf(item)}`).role("status").accessibility_label(`${row.key} is marked read`).flex_none().w(32).h(32).flex().items_center().justify_center()
        .text_size(15).text_color(t.done).child("✓")
      : this.tick(t, row, place));
    return this.result(t, item, place, tick, item.hold ?? row.note).when(read, (el) => el.opacity(0.7));
  }

  /** Marks one result read, as “I read it” does without a dashboard. It is no part of the row's own button. */
  tick(t, row, place) {
    const { view } = this, { item, key, state } = row, on = state === "unread" && !view.holdOn(row);
    view.stops.push({ handle: row.handle, on, key, place, part: true });
    return Button.new(`read-${idOf(item)}`).flex_none().w(32).h(32).flex().items_center().justify_center().rounded(6).border(1).border_color(t.chrome)
      .text_size(15).text_color(t.dim).when(!on, (el) => el.opacity(0.5))
      .when(on, (el) => el.cursor_pointer().tooltip("Mark as read").hover((s) => s.bg(t.hover).text_color(t.done).border_color(t.done)))
      .focus((s) => s.bg(t.selected).text_color(t.done).border_color(t.foreground))
      .disabled(!on).accessibility_label(`Mark as read: ${key}, ${summary(item, 160)}`).track_focus(row.handle)
      .on_mouse_down("left", view.pressed).on_click(this.once((cx) => view.read(row, item, cx))).child(state === "saving" ? "…" : "✓");
  }

  /** One result. `tick` draws what stands at its right edge, `below` is why it cannot be or was not marked. */
  result(t, item, place, tick = null, below = null) {
    const open = this.opened.has(keyOf(item)), head = this.head(t, item, place, open);  // before the tick: the keyboard goes in this order
    return v_flex().id(`row-${idOf(item)}`).role("list_item").flex_none().border_t(1).border_color(t.border)
      .child(h_flex().px(4).py(3).gap(2).items_start().child(head).when(!!tick, (el) => el.child(tick())))
      .when(!!below, (el) => el.child(div().px(12).pb(8).text_color(t.blocked).child(plain(below ?? ""))))
      .when(open, (el) => el.child(this.rest(t, item, place)));
  }

  /** What is always there of a result. All of it is one button. */
  head(t, item, place, open) {
    const id = `show-${idOf(item)}`, key = keyOf(item), handle = this.handles.get(id), kind = this.declared(item).kind, waits = this.waits(item);
    this.view.stops.push({ handle, on: true, key, place });
    return Button.new(id).flex_1().min_w(0).px(8).py(4).rounded(6).border(1).border_color(t.chrome).cursor_pointer()
      .hover((s) => s.bg(t.hover)).focus((s) => s.bg(t.selected).border_color(t.foreground))
      .accessibility_label(`${key}, ${kind ? `${plain(kind, 60)}: ` : ""}${summary(item, 160)}. ${waits ? `Needs you: ${plain(item.needs, 160)}. ` : ""}${open ? "Hide" : "Show"} the rest`)
      .track_focus(handle).on_mouse_down("left", this.view.pressed).on_click(this.once((cx) => this.toggle(item, place, cx)))
      .child(v_flex().w_full().min_w(0).gap(1)
        .child(h_flex().w_full().gap(6).items_center()
          .child(div().flex_none().w(8).text_size(12).text_color(t.muted).child(open ? "▾" : "▸"))
          .child(div().flex_none().text_size(12).font_semibold().child(key))
          .child(div().flex_1().min_w(0).truncate().text_color(t.muted).child(kind ? plain(kind, 60) : ""))
          .child(div().flex_none().text_size(10).text_color(t.dim).child(day(item.posted ?? item.log))))
        .child(div().w_full().pl(14).text_size(12).line_height("17px").when(!open, (el) => el.truncate()).child(summary(item)))
        .when(!open && waits, (el) => el.child(div().w_full().pl(14).truncate().text_color(t.blocked).child(plain(item.needs)))));
  }

  /** The rest of an open result: what it asks, what comes next, and what can be done. */
  rest(t, item, place) {
    const { view } = this, key = keyOf(item), { open, reveal, gone } = this.declared(item), decided = this.decided(item), note = this.notes.get(key);
    const buttons = this.buttons(item).map((button) => [button.look, this.button(t, item, place, button)]);
    const say = (text, color = t.muted) => div().text_color(color).child(plain(text));
    return v_flex().pl(27).pr(12).pb(12).gap(4)
      .when(!!item.stage, (el) => el.child(view.part(t, "Stage", item.stage)))
      .when(!!item.see, (el) => el.child(view.part(t, "See", item.see)))
      .child(view.part(t, "Needs you", item.needs, this.waits(item)))
      .when(!!decided, (el) => el.child(view.part(t, "Decided", decided)))
      .when(!!item.next, (el) => el.child(view.part(t, "Next", item.next)))
      .child(h_flex().flex_wrap().gap(6).pt(6).children(buttons.filter(([look]) => look !== "quiet").map(([, el]) => el)))
      .child(h_flex().flex_wrap().gap(6).children(buttons.filter(([look]) => look === "quiet").map(([, el]) => el)))
      .when(this.usable && !open.length && !gone.length, (el) => el.child(say(`No page is declared for ${item.job}.${reveal ? "" : " Ask the root where to look."}`)))
      .children(gone.map((text) => say(text)))
      .when(!!note, (el) => el.child(say(note?.text ?? "", note?.bad ? t.blocked : t.foreground)));
  }

  button(t, item, place, { id, label, look, tooltip, press }) {
    const { view } = this, handle = this.handles.get(id), on = !this.busy.has(id), key = keyOf(item);
    view.stops.push({ handle, on, key, place, part: true });
    const paint = { main: [t.solid, t.solid, t.solid_foreground], other: [t.chrome, t.accent, t.foreground], launch: [t.chrome, t.working, t.working], quiet: [t.chrome, t.border, t.muted] }[look];
    return Button.new(id).flex_none().max_w_full().min_w(0).h(26).px(10).flex().items_center().justify_center().rounded(5).border(1).text_size(11)
      .bg(paint[0]).border_color(paint[1]).text_color(paint[2]).when(look === "main", (el) => el.font_semibold())
      .when(!on, (el) => el.opacity(0.5))
      .when(on, (el) => el.cursor_pointer().hover((s) => (look === "main" ? s.border_color(t.foreground) : s.bg(t.hover).text_color(t.foreground))))
      .focus((s) => s.bg(t.accent).text_color(t.chrome).border_color(t.foreground))
      .when(!!tooltip, (el) => el.tooltip(tooltip))
      .disabled(!on).accessibility_label(`${label}, for ${key}`).track_focus(handle)
      .on_mouse_down("left", view.pressed).on_click(this.once((cx) => this.press(item, { id, press }, cx)))
      .child(div().min_w(0).truncate().child(label));
  }
}
