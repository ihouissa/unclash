import { Menu } from '@base-ui/react/menu';
import { Box, Check, Focus as FocusIcon, Home, Layers, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { Button, Dialog, IconButton, Note, Tip } from '../family';
import { compact, run, set, undecided, use } from '../store';
import type { Part } from '../types';
import { Viewer, type Label } from '../view/viewer';
import { cx, Trade } from './kit';

/** The 3D model with its tools. `layout` changes when a panel over the model comes or goes. */
export function Model({ bind, layout }: { bind: (v: Viewer) => void; layout: string }) {
  const el = useRef<HTMLDivElement>(null), [flat, setFlat] = useState(false), v = useRef<Viewer | null>(null), tags = useRef<Record<string, HTMLElement | null>>({});
  const st = use(s => s.state)!, view = use(s => s.view)!, focus = use(s => s.focus), detail = use(s => s.detail), loading = use(s => s.loading), offline = use(s => s.offline);
  const [labels, setLabels] = useState<Label[]>([]), [hit, setHit] = useState<(Part & { x: number; y: number }) | null>(null), [legend, setLegend] = useState(false), cover = useRef([0, 0, 0, 0]);
  const key = st.trades.map(t => t.pack.key).join(), first = useRef(true);

  useEffect(() => {
    let x: Viewer;
    // No 3D graphics, for example on a remote desktop. The list, the decisions and the export must still work.
    try { x = v.current = new Viewer(el.current!, compact()); } catch (e) { console.warn(e); return setFlat(true); }
    x.origin = st.origin;
    x.onLabels = ls => { for (const l of ls) { const t = tags.current[l.key]; if (t) { const [from, end] = cover.current, w = el.current!.clientWidth - end, half = (t.firstElementChild as HTMLElement).offsetWidth; t.style.transform = `translate(${Math.round(l.key === 'ghost' ? Math.min(l.x, w - half - 12) : Math.max(from + half / 2 + 8, Math.min(l.x, w - half / 2 - 8)))}px, ${Math.round(l.y)}px)`; t.style.visibility = l.show ? 'visible' : 'hidden'; } } };
    x.onProgress = (a, b) => set({ loading: [a, b] });
    x.onPick = async p => { if (!p) return setHit(null); const r = await fetch(`/api/part/${p.trade}/${encodeURIComponent(p.guid)}`); if (r.ok) setHit({ ...(await r.json()), x: p.x, y: p.y }); };
    x.onMark = id => run('show', { problem: id });
    bind(x);
    const theme = () => x.theme();
    const mq = matchMedia('(prefers-color-scheme: dark)');
    mq.addEventListener('change', theme);
    const mo = new MutationObserver(theme);
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
    return () => { mq.removeEventListener('change', theme); mo.disconnect(); x.dispose(); };
  }, []);
  // What do the floating panels cover? The model keeps its middle in the part that is free.
  useEffect(() => {
    const look = () => {
      const stage = el.current!.closest('.fam-stage')!, b = el.current!.getBoundingClientRect(), c = [0, 0, 0, 0];
      for (const p of stage.querySelectorAll<HTMLElement>('[data-cover]')) {
        const r = p.getBoundingClientRect();
        if (!r.width || r.top >= b.bottom || r.bottom <= b.top) continue;
        const k = p.dataset.cover, below = r.left <= b.left + 1 && r.right >= b.right - 1; // on a phone the panel is under the picture
        if (below && k !== 'top') c[3] = Math.max(c[3], b.bottom - r.top);
        else if (k === 'start') c[0] = Math.max(c[0], r.right - b.left);
        else if (k === 'end') c[1] = Math.max(c[1], b.right - r.left);
        else if (k === 'top') c[2] = Math.max(c[2], r.bottom - b.top);
        else c[3] = Math.max(c[3], b.bottom - r.top);
      }
      cover.current = c;
      v.current?.cover(c);
    };
    look();
    const o = new ResizeObserver(look);
    o.observe(el.current!);
    return () => o.disconnect();
  }, [layout]);
  useEffect(() => { v.current?.setModel(st.trades); }, [key]);
  useEffect(() => {
    v.current?.setView(view.trades, view.floor, !!view.problem && !!focus, view.mode === 'isolate', detail?.floor ?? null);
    if (first.current) { first.current = false; if (!view.problem) v.current?.home(true); }
  }, [key, view.trades, view.floor, view.problem, view.mode, focus, detail?.floor]);
  useEffect(() => { if (!view.problem && !first.current) v.current?.home(); }, [view.problem, view.floor]);
  const marked = use(s => s.lists[s.list]), list = use(s => s.list), filter = use(s => s.filter);
  // Hundreds of dots say nothing. Without a floor or a filter, only the most serious open problems have one.
  const narrowed = !!view.floor || Object.values(filter).some(Boolean), top = Math.max(0, ...(marked ?? []).filter(undecided).map(p => p.priority)), topN = (marked ?? []).filter(p => undecided(p) && p.priority === top).length;
  useEffect(() => {
    const xs = list === 'aside' || list === 'walls' ? [] : (marked ?? []).filter(p => undecided(p) && (p.priority === top || narrowed) && (!view.floor || p.floor === view.floor) && (!filter.kind || p.kind === filter.kind) && (!filter.floor || p.floor === filter.floor) && (!filter.trade || p.trades.includes(filter.trade)) && (!filter.level || p.level === filter.level));
    v.current?.setMarks(xs.map(p => ({ id: p.id, n: p.priority, at: [0, 1, 2].map(i => (p.lo[i] + p.hi[i]) / 2 - st.origin[i]) })));
  }, [marked, list, filter, view.floor, top]);
  const last = useRef(''), drawn = useRef<unknown[]>([]);
  useEffect(() => {
    const f = focus && view.problem === focus.problem ? focus : null, id = f ? `${f.problem}${view.clash}` : '';
    const option = detail && f ? detail.options[Math.min(view.option, detail.options.length - 1)] ?? null : null, now = [f, option?.title, detail?.floor];
    if (f && now.every((x, i) => x === drawn.current[i])) return; // a decision changes the card, not the 3D view
    drawn.current = now;
    v.current?.focus(f, option, id !== last.current);
    last.current = id;
    setLabels(v.current?.labels ?? []);
    setHit(null);
    v.current?.setView(view.trades, view.floor, !!f, view.mode === 'isolate', detail?.floor ?? null);
  }, [focus, detail, view.option, view.problem]);

  const [done, total] = loading, open = (st.trades.length && detail) || null;
  const per = use(s => s.lists.fix);
  const count = (f: string) => (per ?? []).filter(p => p.floor === f && undecided(p)).length, most = Math.max(1, ...st.floors.map(f => count(f.name)));
  const floorRows = [{ name: '', text: 'All floors', n: 0 }, ...[...st.floors].reverse().map(f => ({ name: f.name, text: f.name, n: count(f.name) }))];
  const trades = (names: boolean) => st.trades.map(t => { const on = view.trades[t.id], b = <Button key={t.id} kind="quiet" aria-pressed={on} aria-label={`${t.name}, ${on ? 'visible' : 'hidden'}`} className={names ? 'justify-start! px-3! aria-pressed:bg-main! aria-pressed:text-on-main!' : 'px-2!'} onClick={() => run('trades', on ? { off: [t.id] } : { on: [t.id] })}>
    <i aria-hidden className="size-3 shrink-0 rounded-[2px] border-[1.5px]" style={{ boxShadow: on ? '0 0 0 1.5px var(--fam-on-main)' : undefined, borderColor: `var(--c-${t.id})`, background: on ? `var(--c-${t.id})` : 'transparent' }} />{names ? <span className="truncate">{t.name}</span> : t.code}</Button>; return names ? b : <Tip key={t.id} text={`${on ? 'Hide' : 'Show'} ${t.name.toLowerCase()}`}>{b}</Tip>; });
  return <><div className="fam-stage-view">
    <div ref={el} className="absolute inset-0 touch-none bg-scene [&_canvas]:block [&_canvas:focus-visible]:-outline-offset-4!" />
    <div className="pointer-events-none absolute inset-0 overflow-hidden" aria-hidden>
      {labels.map(l => <div key={`${focus?.problem}${l.key}${l.text}`} ref={e => { tags.current[l.key] = e; if (e) v.current?.draw(); }} className="absolute start-0 top-0" style={{ visibility: 'hidden' }}>
        <span className={cx('u-label', l.kind === 'clash' ? 'bottom-7 -translate-x-1/2 border-2 border-clash after:absolute after:start-1/2 after:top-full after:h-7 after:w-px after:bg-clash' : l.kind === 'ghost' ? 'top-2 start-2 border border-dashed border-ghost shadow-none' : '-translate-x-1/2 -translate-y-1/2')}>
          {l.trade ? <span className="flex items-center gap-1.5"><Trade id={l.trade} />{l.text}</span> : l.text}</span></div>)}
    </div>
    {flat && <div className="u-flat"><Note icon={Box}><b>This browser cannot show the 3D model.</b> You can still use the list, decide and export, but without pictures. To see the model, turn on graphics acceleration in the browser settings, or open Unclash in another browser.</Note></div>}
    <div className="u-news" role="status">
      {flat ? null : total > done ? <span className="fam-tag bg-raised! shadow-float">Loading the model: {Math.round(done / 1e6)} of {Math.round(total / 1e6)} MB</span>
        : !detail && top > 0 && (list === 'fix' || list === 'arch') && <span className="fam-tag bg-raised! shadow-float"><i aria-hidden className="size-2.5 shrink-0 rounded-full bg-clash" />{narrowed ? 'Each dot is an open problem' : `${topN} open problems at Severity ${5 - top}`}</span>}
      {offline && <Note tone="late">Connection to the local service is lost. Trying again.</Note>}
    </div>
    {hit && <div className="fam-float absolute z-20 w-64 p-3 text-small" style={{ left: Math.max(cover.current[0] + 8, Math.min(hit.x + 12, (el.current?.clientWidth ?? 400) - cover.current[1] - 300)), top: Math.max(8, Math.min(hit.y + 12, (el.current?.clientHeight ?? 400) - 240)) }}>
      <p className="flex items-center justify-between"><Trade id={hit.trade} name /><IconButton label="Close" icon={X} onClick={() => setHit(null)} /></p>
      <p className="text-body font-medium first-letter:uppercase">{hit.what}</p><p className="break-words text-soft">{hit.name_from_file}</p>{hit.system_from_file && <p className="text-soft">System: {hit.system_from_file}</p>}<p className="break-all text-soft">{hit.guid}</p>
      {hit.problems!.length ? <p className="mt-2 flex flex-wrap gap-2">{hit.problems!.slice(0, 8).map(p => <button key={p} onClick={() => run('show', { problem: p })} className="font-medium underline phone:min-h-11">{p}</button>)}</p> : <p className="mt-2">No problem on this part.</p>}</div>}
  </div>
    {!flat && <><div className="fam-stage-tools" data-top data-cover="top"><div className="fam-float" role="toolbar" aria-label="View">
      <IconButton label="Whole building" icon={Home} onClick={() => { run('reset'); }} />
      <IconButton label="Go back to the problem" icon={FocusIcon} disabled={!focus} onClick={() => focus && v.current?.flyTo(focus.lo, focus.hi)} />
      <IconButton label="Only the parts of this problem" icon={Box} disabled={!open} aria-pressed={view.mode === 'isolate'} onClick={() => run('isolate', { on: view.mode !== 'isolate' })} />
      <Button kind="quiet" icon={Layers} className="wide:hidden!" onClick={() => setLegend(true)}><span className="max-w-32 truncate">{view.floor ?? 'Floors and trades'}</span></Button>
    </div></div>
    <div className="fam-stage-tools phone:hidden!" data-cover="bottom"><div className="fam-float" role="toolbar" aria-label="Floors and trades">
      <Menu.Root><Menu.Trigger className="fam-btn" data-kind="quiet"><Layers className="fam-icon" aria-hidden /><span className="max-w-28 truncate">{view.floor ?? 'All floors'}</span></Menu.Trigger>
        <Menu.Portal><Menu.Positioner side="top" sideOffset={10} style={{ zIndex: 60 }}><Menu.Popup className="fam-popup"><Menu.RadioGroup value={view.floor ?? ''} onValueChange={f => run('floor', f ? { floor: f } : {})}>
          {floorRows.map(f => <Menu.RadioItem key={f.name} value={f.name} closeOnClick className="fam-item"><span className="w-24 truncate">{f.text}</span><span className="flex h-2 w-16" aria-hidden><i className="h-full rounded-[2px] bg-edge" style={{ width: `${f.n / most * 100}%` }} /></span><span className="w-8 text-end">{f.n || ''}{f.n > 0 && <span className="sr-only"> open problems</span>}</span><span className="w-5"><Menu.RadioItemIndicator><Check className="fam-icon" aria-hidden /></Menu.RadioItemIndicator></span></Menu.RadioItem>)}
        </Menu.RadioGroup></Menu.Popup></Menu.Positioner></Menu.Portal></Menu.Root>
      <span className="my-1.5 w-px shrink-0 bg-line" aria-hidden />{trades(false)}
    </div></div></>}
    <Dialog open={legend} onOpenChange={setLegend} title="Floors and trades">
      <label className="fam-field"><span className="fam-label">Floor</span><select value={view.floor ?? ''} onChange={e => run('floor', e.target.value ? { floor: e.target.value } : {})} className="fam-input">{floorRows.map(f => <option key={f.name} value={f.name}>{f.text}{f.name && ` (${f.n} open)`}</option>)}</select></label>
      <div className="fam-field"><span className="fam-label">Trades in the model</span><div className="grid grid-cols-2 gap-2">{trades(true)}</div></div>
    </Dialog>
  </>;
}
