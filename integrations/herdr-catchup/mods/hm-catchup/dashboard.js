// The dashboard: how the Catch Up panel draws a project when the layout names a dashboard file. There is one card for each
// subject, with everything on it that is still open. What is over is folded away: under its card, and in the history at the
// end, which can be searched. subjects.py says what is on which card.
//
// The header, the keyboard and when to look again are main.js's, and work as they do without this. A tick adds one line to the
// log for each unread result its card shows, by way of catchup.py. Nothing else here writes to a log: opening, discussing or
// launching something never marks it read, and a question stays until it is answered. dashboard.py is what opens things. It is
// told a job or a subject and which button was pressed, so no text from a log ever says what is opened.
//
// A view may be a project with a log and a file of its own. Its cards stand in that view with those this log has there, and
// every row knows which log it is from: that is where it is marked, and whose file says what can be opened.

import { div } from "gpui-kit";
import { v_flex, h_flex, Button, Input, InputState } from "gpui-base";
import { agents, appHome, focused, run, terminals } from "herdr";

import { baseName, day, helper, keyOf, plain } from "./common.js";

const ROOM = 80;     // how much is drawn, in buttons: each costs Herdr about 0.2 ms, and it stops a drawing after about 50
const LAST = 40;     // the same for the history at the end, so that a long list leaves room to search
const AGAIN = 1500;  // ms until the same button can be pressed again: a double click is one press
const LOOK = 50;     // ms between looks at whether the controller has come to the front, and
const LOOKS = 40;    // how many before giving up
const NOTHING = { kind: null, open: [], launch: [], reveal: null, gone: [] };
const TICK = "✓ marks what a card shows as read. It approves nothing: a question stays until you answer it.";
const PARTS = [["needs", "Needs you", ""], ["ready", "Ready to try", ""], ["unsorted", "Not sorted yet", "Nobody has said what these are for, so they stay until you read them."]];
const WORDS = { decide: "Decide", blocked: "Blocked", issue: "Problem", ready: "Ready to try" };
const STATES = { pending: "not posted yet", read: "✓ read, still open", settled: "now in its history" };
const SAYABLE = /^[\p{L}\p{N} .,'+-]{1,60}$/u;  // names that can do no harm in somebody's prompt

/** Names a result or an answer in the ids. The same job number in another log is another job. */
const idOf = (item) => `${item.from ? `${item.from}-` : ""}${item.kind === "answer" ? `answer-${item.at}` : `${item.job}-${item.rev}`}`;
const usable = ({ declared, project }) => !!declared?.ok && declared.project === project.root;
const results = (items) => items.filter((item) => item.kind === "result").length;
const counted = (n, one) => `${n} ${one}${n === 1 ? "" : "s"}`;
const listed = (names) => (names.length > 1 ? `${names.slice(0, -1).join(", ")} and ${names.at(-1)}` : names[0]);
/** The start of a text, up to the end of a word. */
const start = (text, most) => plain(text.length > most ? `${text.slice(0, most).replace(/\s+\S*$/, "")}…` : text);

export class Dashboard {
  constructor(view, file) {
    this.view = view;          // the panel: its header, its keyboard and its way of asking
    this.file = /^[/~]/.test(file) ? file : `${appHome()}/${file}`;
    this.now = null;           // the answer of subjects.py that is drawn
    this.next = null;          // a newer one, kept back while somebody is at the list
    this.news = 0;             // how many results that one has which are not drawn yet, or say something else by now
    this.tab = 0;              // the project shown, of those in the file: at every start the first
    this.opened = new Set();   // what is folded out, by the id of the result, the card's history or the part of the list
    this.notes = new Map();    // what came of the last press, by the id of the result or the card: { text, bad, brief }
    this.busy = new Set();     // the buttons at work, by id
    this.saving = new Set();   // the cards whose results are being marked, by id
    this.handles = new Map();  // what the keyboard can hold on to, by id
    this.list = [];            // what is drawn from top to bottom: a function for each piece
    this.query = InputState.new({ placeholder: "Search every result" });
    this.typing = false;
    this.field = { focus: () => this.query.focus(), is_focused: () => this.typing };
    this.query.on("change", (_e, cx) => { this.arrange(cx); cx.notify(); });
    this.query.on("focus", () => { this.typing = true; });
    this.query.on("blur", () => { this.typing = false; });
  }

  ask(args) { return helper("subjects.py", ["show", "--file", this.file, ...args]); }

  look() { return [this.now, this.news]; }

  held() { return this.typing || [...this.handles.values()].some((handle) => handle.is_focused()); }

  /** Takes over an answer. While somebody is at the list it stays `held`: nothing on it changes places, and what is new waits. */
  take(said, held, fresh, cx) {
    if (fresh) this.notes.clear();
    if (held && this.now && said) {
      const open = new Map(said.cards.flatMap((card) => card.items.map((item) => [idOf(item), item]))), here = new Map();
      for (const item of this.now.cards.flatMap((card) => card.items)) {
        const is = open.get(idOf(item));
        Object.assign(item, { state: is?.state ?? "settled", hold: is?.hold ?? null });
        here.set(idOf(item), item.seal);
      }
      Object.assign(this.now, { declared: said.declared, hold: said.hold, others: said.others });
      this.next = JSON.stringify(said) === JSON.stringify(this.now) ? null : said;
      this.news = [...open].filter(([key, item]) => here.get(key) !== item.seal).length;
    } else Object.assign(this, { now: said, next: null, news: 0 });
    this.arrange(cx);
  }

  /** Shows what waited, once nobody is at the list any more, and stops saying what a tick just did. Says whether that changed anything. */
  tidy(cx) {
    let changed = false;
    for (const [id, note] of this.notes) if (note.brief) changed = this.notes.delete(id);
    if (!this.next) return changed;
    this.take(this.next, false, false, cx);
    return true;
  }

  // --- what is known about a result

  /** The log a row is from: { project, hold, file, declared }. */
  source({ from }) { return from ? this.now.others[from - 1] : this.now; }

  /** What the file of its log declares for this revision, or else for the job. */
  declared(item) {
    const log = this.source(item), jobs = usable(log) ? log.declared.jobs : {};
    return jobs[keyOf(item)] ?? jobs[item.job] ?? NOTHING;
  }

  /** What is declared for the subject of a card. Where two logs have it, that is what both files say. */
  subject(card) {
    const all = [this.now, ...this.now.others.filter((log) => log.view === card.view)].filter(usable)
      .map((log) => [log, log.declared.subjects[card.name]]).filter(([log, is]) => is && (log !== this.now || is.view === card.view));
    return { also: all.flatMap(([, is]) => is.also), gone: all.flatMap(([, is]) => is.gone), open: all.flatMap(([log, is]) => is.open.map((link) => ({ ...link, file: log.file }))) };
  }

  /** What is the matter with the file of a log, if anything. */
  trouble({ file, project, declared }) {
    if (!declared.ok) return `Nothing can be opened from here. ${declared.why}`;
    if (declared.project !== project.root) return `Nothing can be opened from here: the dashboard file is for ${declared.project}.`;
    return declared.problems.length ? `${baseName(file)}: ${declared.problems.join(" ")}` : null;
  }

  /** What has to be said above a view: about this file in all of them, and about a view's own log and file in that one. */
  troubles(view) {
    const own = this.now.others.filter((log) => log.view === view).flatMap((log) => (log.why ? [`Only what is in the log of ${this.now.project.name} is shown here. ${log.why}`]
      : [log.hold && `Nothing in the log of ${log.project.name} can be marked read just now. ${log.hold}`, log.declared && this.trouble(log)]));
    return [this.trouble(this.now), ...own].filter(Boolean);
  }

  // --- what is on the list

  /** Decides what is drawn, and makes what the keyboard holds on to for it. Drawing may not, so whatever changes the list does. */
  arrange(cx) {
    const { now, opened } = this, list = [], wanted = new Set(), rows = new Set();
    const add = (draw, ...ids) => { list.push(draw); for (const id of ids) wanted.add(id); };
    let room = ROOM;
    /** What there is still room for, from the first on. The last may take more than is left: folding it out does not push it off. */
    const fits = (items, cost) => items.filter((item) => room > 0 && ((room -= cost(item)), true));
    const more = (n, say) => { if (n > 0) add((t) => div().flex_none().px(12).py(8).text_color(t.muted).child(`${n} ${say}`)); };
    /** Puts results on the list, of one card or `found` on several, and gives back those there was room for. */
    const put = (from, results) => {
      const all = results.map(([card, item]) => {
        const id = `${from === "found" ? "found-" : ""}${idOf(item)}`, it = { id, card, item, from, open: opened.has(id) };
        return Object.assign(it, { buttons: this.buttons(it) });
      });
      const kept = fits(all, (it) => 1 + it.buttons.length + (it.open ? 1 : 0));
      for (const it of kept) {
        rows.add(it.id);
        add((t, place) => this.row(t, place, it), `show-${it.id}`, ...it.buttons.map((button) => button.id));
      }
      return kept;
    };
    const past = (card) => more(card.past.length - put("past", card.past.map((item) => [card, item])).length, "older ones are not shown here. A search finds them");
    if (now) {
      if (this.tab >= now.views.length) this.tab = 0;
      now.views.forEach((_, i) => wanted.add(`tab-${i}`));
      const view = now.views[this.tab], cards = now.cards.filter((card) => card.view === view);
      const open = cards.filter((card) => card.place !== "past"), over = cards.filter((card) => card.place === "past");
      for (const trouble of this.troubles(view)) add((t) => this.view.notice(t, trouble));
      if (!open.length) add((t) => div().flex_none().px(12).py(10).text_size(12).text_color(t.muted).child("Nothing here waits for you."));
      let left = 0, hint = TICK;
      for (const [place, label, own] of PARTS) {
        const here = open.filter((card) => card.place === place), say = [hint, own].filter(Boolean).join(" ");
        if (!here.length) continue;
        add((t) => this.view.heading(t, place, label, here.length, say));
        hint = "";
        for (const card of here) {
          room -= 3 + this.subject(card).open.length;  // its tick, its history, Discuss and its pages
          const at = list.length, kept = put("open", card.items.map((item) => [card, item])), items = kept.map((it) => it.item), buttons = this.about(card, items);
          left += card.items.length - items.length;
          if (!items.length) continue;
          const own = items.length > 1 ? buttons : [];  // with one result they stand beside its own, which saves a row
          if (!own.length) kept[0].buttons.push(...buttons);
          rows.add(card.id);
          list.splice(at, 0, (t, place) => this.top(t, place, card, items));
          add((t, place) => this.foot(t, place, card, own, true), `read-${card.id}`, `past-${card.id}`, ...buttons.map((button) => button.id));
          if (opened.has(`past-${card.id}`)) past(card);
        }
      }
      more(left, "more, shown as you mark these read");
      this.work(view, add, (items) => fits(items, () => 1), more);
      if (cards.some((card) => card.past.length)) {
        const all = cards.reduce((n, card) => n + results(card.past), 0), names = over.map((card) => card.name).join(", ");
        add((t, place) => this.part(t, place, "past", "History", all, counted(all, "worker result"), names || "Search every result"), "past");
        if (opened.has("past")) {
          room = LAST;
          add((t, place) => this.search(t, place));
          const words = this.query.value().toLowerCase().split(/\s+/).filter(Boolean);
          if (words.length) {
            const found = this.find(cards, words);
            more(found.length - put("found", found).length, "more. Another word finds fewer");
            if (!found.length) add((t) => div().flex_none().px(12).py(8).text_color(t.muted).child("Nothing here has all of these words."));
          } else for (const card of fits(over, () => 1)) {
            const buttons = opened.has(`past-${card.id}`) ? this.about(card, []) : [];
            room -= buttons.length;
            rows.add(card.id);
            add((t, place) => this.line(t, place, card), `past-${card.id}`, ...buttons.map((button) => button.id));
            if (!buttons.length) continue;
            add((t, place) => this.foot(t, place, card, buttons, false));
            past(card);
          }
        }
      }
    }
    for (const id of this.opened) if (id !== "work" && id !== "past" && !wanted.has(id) && !rows.has(id)) this.opened.delete(id);
    for (const id of this.notes.keys()) if (!rows.has(id)) this.notes.delete(id);
    for (const [id, handle] of this.handles) {
      if (wanted.has(id)) continue;
      if (handle.is_focused()) this.view.handle.focus();
      handle.release();
      this.handles.delete(id);
    }
    for (const id of wanted) if (!this.handles.has(id)) this.handles.set(id, cx.focus_handle());
    this.list = list;
  }

  /** What is in progress, in one line until somebody asks. What ended and was not written down is for the root to be asked about. */
  work(view, add, some, more) {
    const jobs = this.now.work.filter((job) => job.view === view), gone = this.now.missing.filter((one) => one.view === view);
    if (!jobs.length && !gone.length) return;
    const names = [...new Set(jobs.map((job) => job.name))].join(", ");
    add((t, place) => this.part(t, place, "work", "In progress", jobs.length, counted(jobs.length, "job"), names || `${gone.length} ended without a result`), "work");
    if (!this.opened.has("work")) return;
    for (const job of some(jobs)) add((t) => this.job(t, job));
    if (gone.length) add((t) => div().flex_none().pl(27).pr(12).pt(6).text_color(t.muted).child("These ended, and nobody wrote down what came of it. Ask the root."));
    const shown = some(gone);
    for (const { line } of shown) add((t) => div().flex_none().pl(27).pr(12).py(4).child(plain(line)));
    more(gone.length - shown.length, "more");
  }

  /** Every result and answer that has all of these words somewhere, the newest first. */
  find(cards, words) {
    const found = [];
    for (const card of cards) {
      const names = [card.name, card.about, ...this.subject(card).also];
      for (const item of [...card.items, ...card.past]) {
        const { job, rev, title, what, stage, see, needs, next, why, told, answer } = item;
        const text = [...names, `${job} ${rev ?? ""}`, this.declared(item).kind, title, what, stage, see, needs, next, why, told, answer].join("\n").toLowerCase();
        if (words.every((word) => text.includes(word))) found.push([card, item]);
      }
    }
    return found.sort(([, a], [, b]) => b.at - a.at);
  }

  // --- folding out and in

  turn(id, key, place, cx) {
    if (this.opened.delete(id)) {
      this.notes.delete(id);
      this.view.cursor = key;
      if (id === "past") this.query.blur();  // not in a field that is not drawn any more
    } else {
      this.opened.add(id);
      this.view.scroll.scroll_to_item(place);
      this.view.load(cx);  // a file or a launcher may have changed since the log did
    }
    this.arrange(cx);
    cx.notify();
  }

  /** Shows another of the projects in the file. */
  go(tab, cx) {
    this.tab = tab;
    this.query.set_value("");
    this.view.scroll.scroll_to_item(0);
    this.arrange(cx);
    cx.notify();
  }

  /** What a press does, except the second one of a double click: what it lands on may have come under the pointer just then. */
  once(act) { return (event, cx) => { if (event.click_count < 2) act(cx); }; }

  // --- the tick

  /** Marks these results of a card read, each in the log it is from, and of one log all of them or none: what the card showed when
   *  it was pressed, and nothing that came since. */
  mark(card, items, cx) {
    const { view } = this, unread = items.filter((item) => item.state === "unread");
    if (this.saving.has(card.id) || !unread.length) return;
    this.saving.add(card.id);
    this.notes.delete(card.id);
    if (this.handles.get(`read-${card.id}`)?.is_focused()) {
      view.cursor = card.id;
      view.handle.focus();  // not on to the next card: Enter twice marks one
    }
    cx.notify();
    const from = new Map(unread.map((item) => [item, this.source(item).project.root]));
    cx.spawn(async (cx) => {
      const refused = [];
      for (const root of new Set(from.values())) {
        const items = unread.filter((item) => from.get(item) === root);
        const said = await helper("catchup.py", ["mark", "--project", root, ...items.flatMap(({ job, rev, seal }) => ["--job", job, "--rev", rev, "--seal", seal])]);
        if (said.ok) for (const item of items) item.state = item.asks ? "read" : "settled";
        else refused.push(said.why);
      }
      this.saving.delete(card.id);
      const stay = card.items.filter((item) => item.state === "read").map(keyOf);
      if (refused.length) this.notes.set(card.id, { text: refused.join(" "), bad: true });
      else if (stay.length) this.notes.set(card.id, { text: `Marked as read. ${listed(stay)} ${stay.length > 1 ? "stay here until you answer them" : "stays here until you answer it"}.`, bad: false, brief: true });
      cx.notify();
      view.load(cx);  // the log has the last word, also when there was no answer
    });
  }

  // --- what can be done

  /** The buttons of one result. `press` gives { ok, why, note, tab }: a tab is opened, and what went wrong or was done is said
   *  `at` the result or the card it belongs to, which `name` tells to somebody who does not see where it is.
   *  What is still open has the most important page and every launcher in sight, and the rest when it is folded out. */
  buttons(it) {
    const { id, card, item, from, open } = it;
    if (item.kind === "answer" || (!open && from !== "open")) return [];
    const { open: links, launch, reveal } = this.declared(item), { file } = this.source(item);
    const asks = (verb, one) => () => helper("dashboard.py", [verb, "--file", file, "--job", item.job, "--rev", item.rev, ...(one ? ["--id", one.id] : [])]);
    return [
      ...links.slice(0, open ? links.length : 1).map((link, i) => ({ id: `open-${id}-${i}`, label: plain(link.label, 60), look: i ? "other" : "main", press: asks("open", link) })),
      ...launch.map((one, i) => ({ id: `launch-${id}-${i}`, label: `Launch: ${plain(one.label, 60)}`, look: "launch",
        tooltip: "Starts it in a new tab, as it was reviewed", press: asks("launch", one) })),
      ...(from === "open" ? [] : [this.talk(id, card, [item])]),
      ...(open && reveal ? [{ id: `reveal-${id}`, label: "Reveal in Finder", look: "quiet", tooltip: plain(reveal, 60), press: asks("reveal") }] : []),
    ].map((button) => ({ ...button, at: id, name: this.named(it) }));
  }

  /** The buttons of a whole card: the pages of its subject, and Discuss for what is open on it or else for the newest there is. */
  about(card, items) {
    return [...this.subject(card).open.map((link, i) => ({ id: `open-${card.id}-${i}`, label: plain(link.label, 60), look: "other",
      press: () => helper("dashboard.py", ["open", "--file", link.file, "--subject", card.name, "--id", link.id]) })),
    this.talk(card.id, card, items.length ? items : card.past.slice(0, 1))].map((button) => ({ ...button, at: card.id, name: plain(card.name, 60) }));
  }

  talk(id, card, items) {
    const which = ({ from, project }) => (from ? ` in the log of ${SAYABLE.test(project) ? project : "another project"}` : "");
    const keys = items.slice(0, 5).map((item) => `${item.rev ? keyOf(item) : item.job}${which({ from: item.from, project: this.source(item).project.name })}`).join(", ")
      + (items.length > 5 ? ` and ${items.length - 5} more` : "");
    const words = card.alone || !SAYABLE.test(card.name) ? `About ${keys}: ` : `About ${card.name} (${keys}): `;
    return { id: `discuss-${id}`, label: "Discuss", look: "quiet", tooltip: "Puts the reference in the controller's prompt. You send it", press: (cx) => this.discuss(words, this.source(items[0]), cx) };
  }

  press(button, cx) {
    const { at } = button;
    if (this.busy.has(button.id)) return;
    this.busy.add(button.id);
    this.notes.delete(at);
    cx.notify();
    cx.spawn(async (cx) => {
      let said;
      try {
        said = await button.press(cx);
        if (said.tab) run("tab.new", said.tab);
      } catch (error) {
        said = { ok: false, why: `That did not work: ${error?.message ?? error}` };
      }
      if (!said.ok || said.note) this.notes.set(at, { text: said.ok ? said.note : said.why, bad: !said.ok });
      cx.notify();
      await cx.sleep(AGAIN);
      this.busy.delete(button.id);
      cx.notify();
    });
  }

  /** The controller this file declares, if there is still an agent in it, on this computer and at work on that project. */
  controller({ controller: to, project }) {
    const there = terminals().some((t) => t.address === to && t.state === "live" && (t.cwd === project || t.cwd?.startsWith(`${project}/`)));
    return there && !to.includes("/") ? agents().find((agent) => agent.address === to) : undefined;
  }

  /** Leaves a reference in the prompt of the controller of that log, or else of this dashboard's, for the person to go on from and
   *  send. Unless it is certain that it lands there and can do no harm, it is only copied. */
  async discuss(words, log, cx) {
    const at = [log, this.now].filter(usable).map((one) => one.declared).find((one) => one.controller), to = at?.controller, there = () => this.controller(at);
    const copied = (why) => ({ ok: true, note: `Copied “${words.trim()}”. ${why}` });
    cx.write_to_clipboard(words);
    if (!to) return copied("No terminal is declared to discuss it in, so paste it where you want it.");
    if (!there()) return copied(`${to} is not an agent at work on this project any more, so paste it where you want it.`);
    run("pane.focus", { terminal: to });
    for (let look = 0; look < LOOKS; look++) {
      if (there()?.status === "blocked") return copied(`${to} is waiting for an answer of its own, so nothing was put in its prompt.`);
      await cx.sleep(LOOK);
      const now = focused();
      if (now?.terminal !== to || now.shown || !there()) continue;
      if (cx.read_from_clipboard() !== words) return { ok: true, note: `Something else was copied meanwhile, so nothing was put in ${to}'s prompt.` };
      run("terminal.paste");  // one line, and pasting never presses Enter
      return { ok: true, note: `“${words.trim()}” is in ${to}'s prompt. It is not sent.` };
    }
    return copied(`${to} did not come to the front, so nothing was put in its prompt.`);
  }

  // --- drawing

  draw(t, list) { for (const draw of this.list) list.push(draw(t, list.length)); }

  /** Each project in the file, with how many of its cards are open. */
  counts() {
    return this.now.views.map((view) => {
      const open = this.now.cards.filter((card) => card.view === view && card.place !== "past").length;
      return { name: plain(view, 60), open, count: String(open), any: open > 0 };
    });
  }

  /** One button for each project in the file. */
  tabs(t) {
    return h_flex().id("tabs").flex_none().px(8).pb(6).gap(4).children(this.counts().map(({ name, open }, i) => {
      const id = `tab-${i}`, on = i === this.tab;
      return this.control(t, id, `${name}, ${open} open. ${on ? "Shown now" : "Show this project"}`, { act: (cx) => this.go(i, cx) })
        .h(24).min_w(0).px(8).gap(5).items_center().bg(on ? t.selected : t.chrome).text_color(on ? t.foreground : t.muted)
        .child(div().min_w(0).truncate().when(on, (el) => el.font_semibold()).child(name))
        .child(div().flex_none().text_color(open ? t.foreground : t.dim).child(String(open)));
    }));
  }

  /** A button that looks like what it is on, until it is pointed at. */
  control(t, id, name, { key, place, act }) {
    const handle = this.handles.get(id);
    this.view.stops.push({ handle, on: true, key, place });
    return Button.new(id).flex().rounded(6).border(1).border_color(t.chrome).cursor_pointer()
      .hover((s) => s.bg(t.hover)).focus((s) => s.bg(t.selected).border_color(t.foreground))
      .accessibility_label(name).track_focus(handle).on_mouse_down("left", this.view.pressed).on_click(this.once(act));
  }

  /** A line that folds something out and in. */
  fold(t, place, id, name, key) {
    const open = this.opened.has(id);
    return this.control(t, id, `${name}. ${open ? "Hide" : "Show"} them`, { key, place, act: (cx) => this.turn(id, key, place, cx) })
      .w_full().min_w(0).px(8).gap(6).items_center().justify_start()
      .child(div().flex_none().w(8).text_size(12).text_color(t.muted).child(open ? "▾" : "▸"));
  }

  /** A part of the list that is folded away: what it is, how much is in it, and a word about what. */
  part(t, place, id, label, count, name, hint) {
    return h_flex().flex_none().px(4).pt(8).pb(2).border_t(1).border_color(t.border)
      .child(this.fold(t, place, id, `${label}: ${name}`, id).h(28)
        .child(div().flex_none().font_semibold().child(label))
        .child(div().flex_none().text_color(t.muted).child(String(count)))
        .when(!this.opened.has(id), (el) => el.child(div().flex_1().min_w(0).truncate().text_color(t.dim).child(plain(hint, 160)))));
  }

  /** The first line of a card: its name, and one tick for all it shows that can be marked. */
  top(t, place, card, items) {
    const over = items.every((item) => item.state === "settled"), unread = items.filter((item) => item.state === "unread"), name = plain(card.name, 60);
    const read = !over && card.items.every((item) => item.state === "read" || item.state === "settled");
    return h_flex().id(`card-${card.id}`).flex_none().h(38).pl(12).pr(4).pt(4).gap(6).items_center().border_t(1).border_color(t.border)
      .when(over, (el) => el.opacity(0.7))
      .child(div().id(`name-${card.id}`).role("heading").min_w(0).truncate().text_size(13).font_semibold().child(name))
      .child(div().flex_1().min_w(0).truncate().text_color(t.muted).child(plain(card.about ?? "", 60)))
      .when(unread.length > 0, (el) => el.child(this.tick(t, place, card, unread)))
      .when(read, (el) => el.child(div().id(`seen-${card.id}`).role("status").accessibility_label(`${name}: ✓ Read. It stays here until you answer it`)
        .flex_none().px(8).text_color(t.done).child("✓ Read")))
      .when(over, (el) => el.child(div().id(`done-${card.id}`).role("status").accessibility_label(`${name}: nothing is open any more`)
        .flex_none().w(32).h(32).flex().items_center().justify_center().text_size(15).text_color(t.done).child("✓")));
  }

  tick(t, place, card, unread) {
    const { view } = this, id = `read-${card.id}`, handle = this.handles.get(id), saving = this.saving.has(card.id);
    const items = unread.filter((item) => !item.hold && !this.source(item).hold), on = items.length > 0 && !saving;
    view.stops.push({ handle, on, key: card.id, place, part: true });
    const names = [...(card.alone ? [] : [plain(card.name, 60)]), ...(items.length ? items : unread).map(keyOf)].join(", ");
    return Button.new(id).flex_none().w(32).h(32).flex().items_center().justify_center().rounded(6).border(1).border_color(t.chrome)
      .text_size(15).text_color(t.dim).when(!on, (el) => el.opacity(0.5))
      .when(on, (el) => el.cursor_pointer().tooltip(["Mark as read", "Mark both as read"][items.length - 1] ?? `Mark all ${items.length} as read`)
        .hover((s) => s.bg(t.hover).text_color(t.done).border_color(t.done)))
      .focus((s) => s.bg(t.selected).text_color(t.done).border_color(t.foreground))
      .disabled(!on).accessibility_label(`Mark as read: ${names}`).track_focus(handle)
      .on_mouse_down("left", view.pressed).on_click(this.once((cx) => { if (on) this.mark(card, items, cx); })).child(saving ? "…" : "✓");
  }

  /** One result or answer: on a card, in a history (`past`) or `found` by a search. */
  row(t, place, it) {
    const { id, item, from, open, buttons } = it, { gone, open: links, reveal } = this.declared(item), note = this.notes.get(id), say = (text, color = t.muted) => div().text_color(color).child(plain(text));
    const rest = from !== "open" && open && item.kind === "result", shown = from === "open" || rest;
    return v_flex().id(`row-${id}`).role("list_item").flex_none().px(4).pb(from === "open" ? 6 : 2).gap(2).when(item.state === "settled", (el) => el.opacity(0.7))
      .child(this.head(t, place, it))
      .child(v_flex().pl(23).pr(8).gap(4)
        .when(!!item.hold, (el) => el.child(say(item.hold ?? "", t.blocked)))
        .when(open && item.kind === "result", (el) => el.children(this.facts(t, it)))
        .when(buttons.length > 0, (el) => el.child(this.bar(t, place, buttons)))
        .children(shown ? gone.map((text) => say(text)) : [])
        .when(open && usable(this.source(item)) && item.kind === "result" && !links.length && !gone.length, (el) => el.child(say(`No page is declared for ${item.job}.${reveal ? "" : " Ask the root where to look."}`)))
        .when(!!note, (el) => el.child(say(note?.text ?? "", note?.bad ? t.blocked : t.foreground))));
  }

  /** What a result is called for somebody who does not see where it stands. */
  named({ card, item, from }) {
    const key = item.kind === "answer" ? `${from === "found" ? "your" : "Your"} answer to ${item.rev ? keyOf(item) : item.job}` : keyOf(item);
    return `${card.alone ? "" : from === "past" ? "" : `${plain(card.name, 60)}, `}${key}${card.alone || from !== "past" ? "" : `, ${plain(card.name, 60)}`}`;
  }

  /** What is always there of a result. All of it is one button. */
  head(t, place, it) {
    const { id, card, item, from, open } = it, answer = item.kind === "answer", here = from === "open";
    const word = here ? WORDS[item.word] ?? (item.asks ? "Question" : "Result") : null;
    const why = here ? "" : answer ? "" : card.items.includes(item) ? "still open" : item.why ?? (item.answer ? "answered" : item.read ? "you read it" : this.declared(item).kind ?? "");
    const key = answer ? `${from === "found" && !card.alone ? "your" : "Your"} answer to ${item.rev ? keyOf(item) : item.job}` : keyOf(item), asks = here && item.ask;
    const title = open ? plain(item.title) : start(item.title, 160);
    const name = `${word ? `${word}, ` : ""}${this.named(it)}${why ? `, ${plain(why, 160)}` : ""}: ${start(item.title, 160)}. ${asks ? `Needs you: ${start(item.ask, 160)}. ` : ""}${open ? "Hide" : "Show"} the rest${from === "found" ? ", in the search" : ""}`;
    return this.control(t, `show-${id}`, name, { key: id, place, act: (cx) => this.turn(id, id, place, cx) }).w_full().min_w(0).px(8).py(3)
      .child(v_flex().w_full().min_w(0).gap(1)
        .child(h_flex().w_full().gap(6).items_center()
          .child(div().flex_none().w(8).text_size(12).text_color(t.muted).child(open ? "▾" : "▸"))
          .when(here, (el) => el.child(div().flex_none().font_semibold().text_color(item.word === "ready" ? t.done : item.asks || item.word ? t.blocked : t.muted).child(word ?? "")))
          .when(from === "found" && !card.alone, (el) => el.child(div().min_w(0).truncate().font_semibold().child(plain(card.name, 60))))
          .child(div().flex_none().text_color(here ? t.muted : t.foreground).child(key))
          .child(div().flex_1().min_w(0).truncate().text_color(t.muted).child(plain(why, 160)))
          .child(div().flex_none().text_size(10).text_color(here && item.state === "read" ? t.done : t.dim).child(STATES[here ? item.state : ""] ?? day(item.posted ?? item.log))))
        .child(div().w_full().pl(14).when(here, (el) => el.text_size(12).line_height("17px")).when(!here && !open, (el) => el.truncate()).child(title || "No summary written down"))
        .when(!!asks, (el) => el.child(div().w_full().pl(14).text_color(t.blocked).child(open ? plain(item.ask ?? "") : start(item.ask ?? "", 160)))));
  }

  /** The rest of a result: what the log says about it that is not in sight already, and what became of it. */
  facts(t, { item, from }) {
    const { title, what, ask, stage, see, needs, told, answer, next, read } = item, here = from === "open";
    const talked = /^discussed · (.+)/.exec(item.why ?? "")?.[1];  // all of it: beside the job it is cut short
    return [["What", what !== title && what], ["Stage", stage], ["See", see], ["Needs you", !(here && ask) && (needs || " "), here && item.asks],
      ["Told you", told], ["Answer", answer], ["Talked through", talked], ["Next", next], ["Read", read]].filter(([, text]) => text).map(([label, text, loud]) => this.view.part(t, label, text.trim(), !!loud));
  }

  /** The end of a card: what can be done about the whole of it, and with `more` its history. */
  foot(t, place, card, buttons, more) {
    const note = this.notes.get(card.id), { gone } = this.subject(card), n = results(card.past), name = plain(card.name, 60);
    return v_flex().id(`foot-${card.id}`).flex_none().px(4).pb(8).gap(4)
      .when(buttons.length > 0 || gone.length > 0 || !!note, (el) => el.child(v_flex().pl(23).pr(8).gap(4)
        .when(buttons.length > 0, (el) => el.child(this.bar(t, place, buttons)))
        .children(gone.map((text) => div().text_color(t.muted).child(plain(text))))
        .when(!!note, (el) => el.child(div().text_color(note?.bad ? t.blocked : t.foreground).child(plain(note?.text ?? ""))))))
      .when(more && card.past.length > 0, (el) => el.child(this.fold(t, place, `past-${card.id}`, `History of ${name}: ${counted(n, "worker result")}`, card.id).h(24)
        .child(div().flex_none().text_color(t.muted).child("History")).child(div().flex_1().min_w(0).truncate().text_color(t.dim).child(counted(n, "worker result")))));
  }

  /** A subject with nothing open, in the history: one line, with its results under it when it is folded out. */
  line(t, place, card) {
    const n = counted(results(card.past), "worker result"), name = plain(card.name, 60);
    return h_flex().id(`card-${card.id}`).flex_none().px(4)
      .child(this.fold(t, place, `past-${card.id}`, `${name}: ${n}`, card.id).h(28)
        .child(div().id(`name-${card.id}`).min_w(0).truncate().text_size(12).font_semibold().child(name))
        .child(div().flex_1().min_w(0).truncate().text_color(t.muted).child(plain(card.about ?? "", 60)))
        .child(div().flex_none().text_color(t.dim).child(n)));
  }

  /** The field to search in. A press beside its text goes to it too. */
  search(t, place) {
    this.view.stops.push({ handle: this.field, on: true, place });
    return h_flex().id("search").flex_none().px(12).py(4).on_mouse_down("left", (_e, cx) => { this.query.focus(); cx.stop_propagation(); })
      .child(Input.new(this.query).flex_1().h(28).px(8).rounded(6).border(1).border_color(t.input).bg(t.background).text_size(12).text_color(t.foreground));
  }

  /** One job in progress. */
  job(t, { job, name, how, log, title }) {
    const alone = name === job;
    return v_flex().flex_none().pl(27).pr(12).pt(2).pb(8).gap(1)
      .child(h_flex().w_full().gap(6).child(div().min_w(0).truncate().font_semibold().child(plain(name, 60)))
        .child(div().flex_1().min_w(0).truncate().text_color(t.muted).child(`${alone ? "" : `${job} · `}${how} ${day(log)}`)))
      .child(div().text_color(t.muted).child(start(title, 160)));
  }

  /** Buttons side by side, with those for what there is to see before the others. */
  bar(t, place, buttons) {
    const quiet = ({ look }) => look === "quiet";
    return h_flex().flex_wrap().gap(6).children([...buttons.filter((one) => !quiet(one)), ...buttons.filter(quiet)].map((one) => this.button(t, place, one)));
  }

  button(t, place, one) {
    const { view } = this, { id, at, name, label, look, tooltip } = one, handle = this.handles.get(id), on = !this.busy.has(id);
    view.stops.push({ handle, on, key: at, place, part: true });
    const paint = { main: [t.solid, t.solid, t.solid_foreground], other: [t.chrome, t.accent, t.foreground], launch: [t.chrome, t.working, t.working], quiet: [t.chrome, t.border, t.muted] }[look];
    return Button.new(id).flex_none().max_w_full().min_w(0).h(26).px(10).flex().items_center().justify_center().rounded(5).border(1).text_size(11)
      .bg(paint[0]).border_color(paint[1]).text_color(paint[2]).when(look === "main", (el) => el.font_semibold())
      .when(!on, (el) => el.opacity(0.5))
      .when(on, (el) => el.cursor_pointer().hover((s) => (look === "main" ? s.border_color(t.foreground) : s.bg(t.hover).text_color(t.foreground))))
      .focus((s) => s.bg(t.accent).text_color(t.chrome).border_color(t.foreground))
      .when(!!tooltip, (el) => el.tooltip(tooltip))
      .disabled(!on).accessibility_label(`${label}, for ${name}${at.startsWith("found-") ? ", in the search" : ""}`).track_focus(handle)
      .on_mouse_down("left", view.pressed).on_click(this.once((cx) => this.press(one, cx)))
      .child(div().min_w(0).truncate().child(label));
  }
}
