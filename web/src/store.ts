import { useSyncExternalStore } from 'react';
import type { Base, Change, Detail, Dropped, Focus, ListId, LogEntry, Msg, Problem, State, ViewState } from './types';

type Filter = { kind?: string; floor?: string; trade?: string; level?: string; status?: string; text?: string };
export type Dialogs = 'files' | 'log' | 'heights' | 'compare' | 'export' | 'numbers' | 'projects' | 'new' | 'add' | 'connect' | 'more';
/** On a phone one panel shows at a time; 'none' is the model alone. */
export type Show = 'list' | 'none' | 'card' | 'chat';
/** On a computer each floating panel can be hidden. This browser remembers it. */
export type Hide = { list: boolean; card: boolean };
function remembered(): Hide { try { return { list: false, card: false, ...JSON.parse(localStorage.getItem('unclash-hide') ?? '{}') }; } catch { return { list: false, card: false }; } }
export function hide(p: Partial<Hide>) { const h = { ...s.hide, ...p }; set({ hide: h }); try { localStorage.setItem('unclash-hide', JSON.stringify(h)); } catch { /* private window */ } }
type S = {
  state: State | null; base: Base | null; draft: { name: string; files: Dropped[] }; failed: string | null; lists: Partial<Record<ListId, Problem[]>>; list: ListId; group: 'level' | 'kind' | 'floor' | 'trades'; filter: Filter;
  view: ViewState | null; detail: Detail | null; focus: Focus | null; chat: Msg[]; log: LogEntry[]; busy: string | null; error: string | null; offline: boolean;
  show: Show; hide: Hide; loading: [number, number]; chatOpen: boolean; dialog: Dialogs | null;
};
let s: S = { state: null, base: null, draft: { name: '', files: [] }, failed: null, lists: {}, list: 'fix', group: 'level', filter: {}, view: null, detail: null, focus: null, chat: [], log: [], busy: null, error: null, offline: false, show: 'list', hide: remembered(), loading: [0, 0], chatOpen: false, dialog: null };
export const compact = () => matchMedia('(width < 900px)').matches;
const subs = new Set<() => void>();
export const get = () => s;
export const set = (p: Partial<S>) => { s = { ...s, ...p }; subs.forEach(f => f()); };
export const use = <T,>(f: (s: S) => T): T => useSyncExternalStore(c => { subs.add(c); return () => subs.delete(c); }, () => f(s));

async function call<T>(url: string, body?: unknown): Promise<T> {
  const r = await fetch(url, body === undefined ? undefined : { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Unclash': 'page' }, body: JSON.stringify(body) });
  const j = await r.json().catch(() => ({ error: 'The local service did not answer.' }));
  if (!r.ok) throw new Error(j.error ?? 'Something went wrong.');
  return j as T;
}
export const post = call;
const fail = (e: unknown) => set({ error: e instanceof Error ? e.message : String(e) });

export async function run(name: string, args: Record<string, unknown> = {}) {
  try { return await call<{ text: string }>('/api/command', { name, args }); } catch (e) { fail(e); return null; }
}

/** No decision yet, or the model changed there after the decision. */
export const undecided = (p: Problem) => p.status === 'open' || p.stale;

/** The problems that the person chose to see: with a filter or words in Find, only those. */
export const matches = (f: Filter) => {
  const t = (f.text ?? '').toLowerCase();
  return (p: Problem) => (!f.kind || p.kind === f.kind) && (!f.floor || p.floor === f.floor) && (!f.trade || p.trades.includes(f.trade)) && (!f.level || p.level === f.level)
    && (!f.status || p.status === f.status) && (!t || `${p.id} ${p.title} ${p.floor} ${p.zone}`.toLowerCase().includes(t));
};

/** The next problem to decide, in the order of the list: the most serious first. It stays inside the filter. */
export function following(d = 1, filter = s.filter) {
  const all = s.lists[s.list] ?? [], at = all.findIndex(p => p.id === s.view?.problem), ok = matches(filter);
  const open = all.map((p, i) => ({ p, i })).filter(({ p, i }) => i !== at && undecided(p) && ok(p));
  return (d > 0 ? open.find(x => x.i > at) ?? open[0] : open.findLast(x => x.i < at) ?? open.at(-1))?.p.id;
}
export function step(d = 1) { const id = following(d); if (id) pick(id); }
export const pick = (id: string) => { run('show', { problem: id }); if (compact()) set({ show: 'card' }); };

export async function loadList(list: ListId, force = false) {
  if (s.lists[list] && !force) return;
  try { const xs = await call<Problem[]>(`/api/problems/${list}`); set({ lists: { ...s.lists, [list]: xs } }); } catch (e) { fail(e); }
}

export async function start() {
  try {
    const state = await call<State>('/api/state');
    set({ base: state, busy: state.job, offline: false });
    if (!state.project) return set({ state: null });
    const other = s.state?.project !== state.project, order: ListId[] = ['fix', 'arch', 'walls'];
    const list = other ? order.find(l => state.counts[l].problems) ?? 'fix' : s.list; // some buildings have no structure file
    set({ state, chat: state.chat, log: state.log, view: state.view, lists: {}, list, ...(other && { filter: {}, detail: null, focus: null, chatOpen: false, show: 'list' }) });
    await loadList(list, true);
    if (state.view.problem) await open(state.view.problem, state.view.clash); else set({ detail: null, focus: null });
  } catch (e) { fail(e); }
}

let token = 0;
async function open(id: string, clash: string | null, shapes = true) {
  const t = ++token;
  try {
    const [detail, focus] = await Promise.all([call<Detail>(`/api/problem/${id}`), shapes || s.focus?.problem !== id ? call<Focus>(`/api/focus/${id}${clash ? `?clash=${clash}` : ''}`) : s.focus]);
    if (t !== token) return;
    const change = s.view?.change;
    if (change) { detail.options = await call<Detail['options']>(`/api/options/${id}`, change); detail.change = change; }
    if (detail.status === 'approved' && !detail.stale && detail.decision?.option) detail.options = [detail.decision.option];
    set({ detail, focus });
    if (detail.list !== s.list) { set({ list: detail.list }); await loadList(detail.list); }
  } catch (e) { fail(e); }
}

export async function decide(action: 'approve' | 'reject', problems: string[], option: number, change: Change | null, note: string, picture: () => Promise<Blob | null>) {
  const done = await run(action, action === 'approve' ? { problems, option, change, note } : { problems, note });
  // The picture for the report can be slow on a phone, so it never holds up the decision.
  if (done && action === 'approve') setTimeout(async () => {
    if (s.view?.problem !== problems[0]) return;
    const body = await picture();
    if (body) fetch(`/api/snapshot/${problems[0]}`, { method: 'POST', headers: { 'X-Unclash': 'page' }, body }).catch(() => {});
  }, 400);
  return done;
}

export function connect() {
  const es = new EventSource('/api/events');
  let lost = false;
  es.onerror = () => { lost = true; set({ offline: true }); };
  es.onopen = () => { if (lost) { lost = false; start(); } };
  es.onmessage = async m => {
    const { kind, data } = JSON.parse(m.data);
    if (kind === 'view') {
      const old = s.view;
      set({ view: data });
      if (!data.problem) { token++; set({ detail: null, focus: null }); }
      else if (old?.problem !== data.problem || old?.clash !== data.clash || JSON.stringify(old?.change) !== JSON.stringify(data.change)) open(data.problem, data.clash);
    } else if (kind === 'chat') set({ chatOpen: true, chat: [...s.chat.filter(c => c.id !== data.id), data].slice(-200) });
    else if (kind === 'decision') {
      set({ log: [...s.log, data].slice(-100) });
      const lists = { ...s.lists };
      await Promise.all((Object.keys(lists) as ListId[]).map(l => loadList(l, true)));
      if (s.view?.problem) open(s.view.problem, s.view.clash, false); // the shapes did not change
      call<State>('/api/state').then(state => set({ state })).catch(() => {});
    } else if (kind === 'suggestion') { if (s.view?.problem === data.problem) open(data.problem, s.view!.clash); }
    else if (kind === 'group') set({ group: data.by === 'status' ? 'level' : data.by, list: data.list });
    else if (kind === 'job') set({ busy: data, failed: null });
    else if (kind === 'done') {
      if (data.error) { set({ busy: null, failed: data.error, ...(!s.dialog && { error: data.error }) }); start(); return; }
      await start();
      set({ busy: null, failed: null, ...(['new', 'add', 'projects'].includes(s.dialog ?? '') && { dialog: null, draft: { name: '', files: [] } }) });
    }
  };
  return () => es.close();
}

export async function say(text: string, model: boolean) {
  try {
    const m = await call<Msg>('/api/chat', { text, model, next: s.lists[s.list] ? following() ?? null : undefined });
    if (m.filter) { const { list, limit: _, offset: __, ...f } = m.filter; set({ filter: f, list: (list as ListId) ?? 'fix' }); loadList(s.list); }
  } catch (e) { fail(e); }
}

/** Send files one by one. Each gets a guess of its trade, that the person can change. */
export async function drop(files: File[]) {
  const rows = files.map(f => ({ key: `${f.name}${f.size}${Math.random()}`, name: f.name, trade: '' }));
  const put = (key: string, p: Partial<Dropped>) => set({ draft: { ...s.draft, files: s.draft.files.map(x => x.key === key ? { ...x, ...p } : x) } });
  set({ failed: null, draft: { ...s.draft, files: [...s.draft.files, ...rows] } });
  for (const [i, f] of files.entries()) {
    const r = await fetch(`/api/drop?name=${encodeURIComponent(f.name)}`, { method: 'POST', headers: { 'X-Unclash': 'page' }, body: f }).catch(() => null), j = await r?.json().catch(() => null);
    put(rows[i].key, r?.ok ? { ...j, trade: j.guess } : { error: j?.error ?? 'The file did not arrive.' });
  }
}
