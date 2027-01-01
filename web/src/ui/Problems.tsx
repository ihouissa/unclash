import { ArrowLeftRight, Check, ChevronDown, ChevronLeft, ChevronRight, ChevronsUpDown, CircleSlash, Loader, Search, TriangleAlert, X } from 'lucide-react';
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { Button, IconButton, Note, Select, Tag } from '../family';
import { following, loadList, matches, pick, set, step, undecided, use } from '../store';
import type { ListId, Problem } from '../types';
import { Decided, Level, n as num, Trade } from './kit';

const GROUPS = [['level', 'Severity'], ['kind', 'Type'], ['floor', 'Floor'], ['trades', 'Trades']].map(([value, label]) => ({ value, label }));

type Row = { key: string; head: Problem; all: Problem[] };

export function Problems({ hide }: { hide: ReactNode }) {
  const st = use(s => s.state)!, busy = use(s => s.busy), list = use(s => s.list), xs = use(s => s.lists[s.list]), group = use(s => s.group), filter = use(s => s.filter), sel = use(s => s.view?.problem), next = use(() => following());
  const [shut, setShut] = useState<Record<string, boolean>>({}), [wide, setWide] = useState<Record<string, boolean>>({}), [more, setMore] = useState<Record<string, number>>({});
  const box = useRef<HTMLDivElement>(null);
  const floors = st.floors.map(f => f.name);
  const sections = useMemo(() => {
    const ok = (xs ?? []).filter(matches(filter));
    const rows = new Map<string, Row>();
    for (const p of ok) { const k = p.series ?? p.id, r = rows.get(k); if (r) r.all.push(p); else rows.set(k, { key: k, head: p, all: [p] }); }
    const by = new Map<string, Row[]>();
    for (const r of rows.values()) {
      const p = r.head;
      const k = group === 'level' ? (p.level === 'None' ? 'No action' : p.level) : group === 'kind' ? st.kinds[p.kind].title : group === 'floor' ? p.floor : p.trades.map(x => st.trades.find(q => q.id === x)?.name).join(' and ');
      by.set(k, [...(by.get(k) ?? []), r]);
    }
    const out = [...by.entries()];
    if (group === 'floor') out.sort((a, b) => floors.indexOf(a[0]) - floors.indexOf(b[0]));
    return { out, n: ok.length };
  }, [xs, filter, group, st]);
  useEffect(() => { box.current?.querySelector('[aria-current=true]')?.scrollIntoView({ block: 'nearest' }); }, [sel, xs]);
  const names = (Object.keys(st.counts) as ListId[]).map(l => ({ value: l, label: `${st.counts[l].name} (${num(st.counts[l].problems)})` }));
  const c = st.counts[list], off = Object.keys(st.file_check.off_mm).length;
  const chips = Object.entries(filter).filter(([k, v]) => k !== 'text' && v);
  return <>
    <div className="space-y-2 border-b border-line px-3 pt-2 pb-2.5">
      <div className="flex items-start gap-1"><button onClick={() => set({ dialog: 'projects' })} aria-label={`Projects. Open now: ${st.info.name}`} className="-mx-2 min-w-0 flex-1 rounded-control px-2 py-1 text-start hover:bg-tint"><span className="flex items-center gap-2"><span className="min-w-0 truncate text-large font-semibold">{st.info.name}</span><ChevronsUpDown className="fam-icon text-soft" aria-hidden /></span><span className="block text-small text-soft">{st.info.fictional && 'Fictional project, '}{st.info.fictional ? 'round' : 'Round'} {st.round.n}</span></button>{hide}</div>
      {busy ? <Note icon={Loader}>{busy}</Note> : <>
        {off > 0 && <button onClick={() => set({ dialog: 'heights' })} className="fam-state min-h-7 items-center! text-start text-small font-medium underline phone:min-h-11" data-tone="soon"><TriangleAlert className="fam-icon" aria-hidden />Heights differ in {off} files</button>}
        {st.file_check.lined_up && <button onClick={() => set({ dialog: 'heights' })} className="fam-state min-h-7 items-center! text-start text-small underline phone:min-h-11" data-tone="done"><Check className="fam-icon" aria-hidden />Heights lined up</button>}
        {st.compare.ready && <Button wide icon={ArrowLeftRight} onClick={() => set({ dialog: 'compare' })}>Compare rounds</Button>}</>}
      {list === 'aside' ? <p className="text-small text-soft">These need no decision. A rule set them aside.</p> : <Decided done={c.problems - c.open} of={c.problems} />}
      {!sel && list !== 'aside' && next && <Button kind="main" wide className="wide:hidden!" onClick={() => step()}>{c.open === c.problems ? 'Start with the first problem' : 'Open the next problem'}</Button>}
      <Select label="List" value={list} items={names} onValueChange={l => { if (l) { set({ list: l as ListId, filter: {} }); loadList(l as ListId); } }} />
      <div className="grid grid-cols-[1fr_104px] phone:grid-cols-[1fr_124px] gap-2">
        <label className="relative"><span className="sr-only">Find</span><Search className="fam-icon absolute start-2 top-1/2 -translate-y-1/2 text-soft" aria-hidden />
          <input value={filter.text ?? ''} onChange={e => set({ filter: { ...filter, text: e.target.value } })} placeholder="Find" className="fam-input ps-7.5!" /></label>
        <Select label="Group by" value={group} items={GROUPS} onValueChange={g => g && set({ group: g as typeof group })} />
      </div>
      {chips.length > 0 && <div className="flex flex-wrap gap-1">{chips.map(([k, v]) => <button key={k} onClick={() => set({ filter: { ...filter, [k]: undefined } })} className="fam-tag hover:bg-tint-hover phone:min-h-11">{k === 'kind' ? st.kinds[v!].title : k === 'trade' ? st.trades.find(t => t.id === v)?.name : v}<X size={12} aria-label="Remove filter" /></button>)}</div>}
    </div>
    <div ref={box} className="u-scroll" tabIndex={0} aria-label="List of problems" role="region">
      {!xs && <p className="p-3 text-soft">Loading the list</p>}
      {xs && sections.n === 0 && <p className="p-3 text-soft">{xs.length ? 'No problem matches. Remove a filter to see more.' : 'No problems in this list. Choose another list above.'}</p>}
      {sections.out.map(([name, rows]) => {
        const open = !shut[`${list}${name}`], n = rows.reduce((s, r) => s + r.all.length, 0), cap = more[name] ?? 60;
        return <div key={name}>
          <button aria-expanded={open} onClick={() => setShut({ ...shut, [`${list}${name}`]: open })} className="sticky top-0 z-10 flex min-h-7 w-full items-center gap-1.5 border-b border-line bg-raised px-3 text-small font-medium text-soft hover:text-ink phone:min-h-11">
            {open ? <ChevronDown size={14} /> : <ChevronRight size={14} className="rtl:rotate-180" />}<span className="flex-1 text-start">{name}</span><span>{num(n)}</span></button>
          {open && <ul>{rows.slice(0, cap).map(r => <li key={r.key}>
            <Line p={r.head} alike={r.all.length} on={r.all.some(p => p.id === sel)} open={wide[r.key]} toggle={() => setWide({ ...wide, [r.key]: !wide[r.key] })} done={r.all.filter(p => !undecided(p)).length} />
            {r.all.length > 1 && wide[r.key] && <ul className="border-b border-line py-1">{r.all.map(p => <li key={p.id}><button onClick={() => pick(p.id)} aria-current={p.id === sel} className="flex min-h-7 w-full items-center gap-2 ps-7 pe-3 text-small hover:bg-tint aria-current:bg-tint aria-current:font-medium phone:min-h-11"><span className="tabular-nums">{p.id}</span><span className="flex-1 text-start text-soft">{p.floor}, {p.zone}</span><Status p={p} /></button></li>)}</ul>}
          </li>)}
            {rows.length > cap && <li><button onClick={() => setMore({ ...more, [name]: cap + 200 })} className="min-h-7 w-full text-small font-medium underline phone:min-h-11">Show {Math.min(200, rows.length - cap)} more</button></li>}
          </ul>}
        </div>;
      })}
    </div>
    <div className="border-t border-line px-3 py-1"><button className="min-h-7 text-small text-soft underline hover:text-ink phone:min-h-11" onClick={() => set({ dialog: 'numbers' })}>What these numbers mean</button></div>
  </>;
}

/** Ink, not colour: a decision is not a warning. Only "check again" asks a person to look. */
function Status({ p }: { p: Problem }) {
  if (p.status === 'open') return p.new ? <Tag tone="new">New</Tag> : null;
  if (p.stale) return <Tag tone="soon"><TriangleAlert className="size-3.5" aria-hidden />Check again</Tag>;
  return <span className="inline-flex items-center gap-1 text-small font-medium text-ink">{p.status === 'approved' ? <Check className="size-3.5" aria-hidden /> : <CircleSlash className="size-3" aria-hidden />}{p.status === 'approved' ? 'Approved' : 'Rejected'}</span>;
}

function Line({ p, alike, on, open, toggle, done }: { p: Problem; alike: number; on: boolean; open?: boolean; toggle: () => void; done: number }) {
  return <div className={`relative flex border-b border-line ${on ? 'bg-tint' : 'hover:bg-tint'}`}>
    {on && <i className="absolute inset-y-0 start-0 w-[2px] bg-ink" aria-hidden />}
    <button onClick={() => pick(p.id)} aria-current={on} className="min-w-0 flex-1 px-3 py-2 text-start">
      <span className="flex items-start gap-2"><span className="flex-1 font-medium leading-snug">{p.title}</span><Level n={p.priority} /></span>
      <span className="mt-1 flex flex-wrap items-center gap-x-2 text-small text-soft"><span className="flex gap-1.5">{p.trades.map(t => <Trade key={t} id={t} />)}</span><span>{p.floor}, {p.zone}</span><span className="ms-auto shrink-0 whitespace-nowrap">{alike > 1 && done ? `${done} of ${alike} done` : alike === 1 && (p.status !== 'open' || p.new) ? <Status p={p} /> : `${p.depth_mm} mm`}<span className="sr-only"> deep</span></span></span>
    </button>
    {alike > 1 && <button onClick={toggle} aria-expanded={!!open} className="flex w-11 shrink-0 items-center justify-center gap-0.5 border-s border-line text-small font-medium hover:bg-tint-hover"><span className="sr-only">Places alike: </span>x{alike}{open ? <ChevronDown size={13} aria-hidden /> : <ChevronRight size={13} className="rtl:rotate-180" aria-hidden />}</button>}
  </div>;
}

export function Steps() {
  const none = !use(() => following());
  return <><IconButton label="Previous open problem" icon={ChevronLeft} disabled={none} onClick={() => step(-1)} /><IconButton label="Next open problem" icon={ChevronRight} disabled={none} onClick={() => step(1)} /></>;
}

/** Goes on inside the filter. When nothing there is open, it says so and offers the way out. */
export function Next({ children, kind, wide }: { children: ReactNode; kind: 'main' | 'plain'; wide?: boolean }) {
  const next = use(() => following()), rest = use(() => following(1, {})), ready = use(s => !!s.lists[s.list]);
  if (next || !ready) return <Button kind={kind} wide={wide} disabled={!next} onClick={() => step()}>{children}</Button>;
  return <><p className="w-full">{rest ? 'No other open problem matches the filter.' : 'No other open problem is left in this list.'}</p>{rest && <Button kind={kind} wide={wide} onClick={() => set({ filter: {} })}>Remove the filter</Button>}</>;
}
