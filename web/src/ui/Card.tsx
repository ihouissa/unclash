import { Check, Sparkles, Undo2 } from 'lucide-react';
import { useEffect, useRef, useState, type ReactNode } from 'react';
import { Button, Checkbox, Note, Option as Tick, Radios } from '../family';
import { decide, get, post, run, set, step, use } from '../store';
import type { Change, Element, Option } from '../types';
import { Level, Trade } from './kit';
import { Steps } from './Problems';

const SURE = { high: ['High', 3], medium: ['Medium', 2], low: ['Low', 1] } as const;
const WAYS = ['up', 'down', 'north', 'south', 'east', 'west', 'north-east', 'north-west', 'south-east', 'south-west'];

export function Card({ picture, hide }: { picture: () => Promise<Blob | null>; hide: ReactNode }) {
  const d = use(s => s.detail), view = use(s => s.view), busy = use(s => s.busy);
  const [edit, setEdit] = useState(false), [note, setNote] = useState(''), [all, setAll] = useState(false), [change, setChange] = useState<Change>({}), [wait, setWait] = useState(false), [raw, setRaw] = useState(false), form = useRef<HTMLFieldSetElement>(null);
  useEffect(() => { if (edit) form.current?.scrollIntoView({ block: 'center' }); }, [edit]);
  useEffect(() => { setEdit(false); setNote(''); setAll(false); setRaw(false); }, [d?.id]);
  if (!d) return null;
  const opts = d.options, i = Math.min(view?.option ?? 0, Math.max(0, opts.length - 1)), o = opts[i];
  const open = d.status === 'open' || d.stale, series = d.alike.length;
  const ids = all ? [d.id, ...d.alike] : [d.id];
  const choose = (n: number) => { setEdit(false); run('show', { problem: d.id, option: n }); };
  const test = async () => {
    setWait(true); set({ error: null });
    try { const r = await post<Option[]>(`/api/options/${d.id}`, change); const s = get(); if (s.detail?.id === d.id) set({ detail: { ...s.detail, options: r, change } }); if (!r.length) set({ error: 'No tested option fits that change.' }); }
    catch (e) { set({ error: (e as Error).message }); }
    setWait(false);
  };
  const finish = async (a: 'approve' | 'reject') => { setWait(true); await decide(a, ids, i, d.change ?? null, note, picture); setWait(false); setEdit(false); };
  const startEdit = () => { setChange(o?.action === 'opening' ? { margin_mm: o.margin_mm } : { direction: o?.direction, distance_mm: o?.distance_mm }); setEdit(true); };
  const sg = d.suggestion, name = (guid: string) => d.parts.find(p => p.guid === guid)?.what ?? 'part';
  const sec = 'space-y-1', note_ = <input aria-label="Note for the log" placeholder="Note for the log (optional)" value={note} onChange={e => setNote(e.target.value)} className="fam-input" />;
  return <>
    <header className="flex items-start gap-1 border-b border-line py-1.5 ps-3.5 pe-1.5">
      <p className="flex min-h-8 min-w-0 flex-1 flex-wrap phone:min-h-11 items-center gap-x-3 text-small text-soft"><span className="font-medium text-ink">{d.id}</span><span>{d.floor}</span><Level n={d.priority} word={d.level === 'None' ? 'No action' : d.level} /></p>
      <Steps />{hide}
    </header>
    <div className="u-scroll space-y-4 px-3.5 py-2.5" tabIndex={0} role="region" aria-label="About this problem">
      <div className="space-y-2"><h2>{d.title}</h2>
        <p><span className="fam-figure text-clash">{d.depth_mm} mm</span> <span className="text-soft">deepest overlap</span></p></div>
      <section aria-label="What clashes" className={sec}><h3>What clashes</h3><ul className="fam-list">{d.elements.slice(0, 6).map((e, n) => <Row key={n} e={e} both={d.kind === 'services'} />)}</ul>
        {d.elements.length > 6 && <p className="text-small text-soft">And {d.elements.length - 6} more sorts of part. See the list of clashes below.</p>}</section>
      <section aria-label="Where" className={sec}><h3>Where</h3><p>{d.where}</p><p className="text-small text-soft">North is plan north, as in the drawing.</p></section>
      {d.check && <Note tone="soon">{d.check}</Note>}
      {sg && <div className="space-y-1 rounded-control bg-tint p-3"><p className="fam-by"><Sparkles className="fam-icon" aria-hidden />Suggested by AI: {sg.by}. Numbers checked by code.</p><p className="whitespace-pre-wrap">{sg.reason || 'It chose the option below.'}</p></div>}
      {d.decision && <div className="space-y-3 rounded-control bg-tint p-3">
        <p className="flex gap-2 font-medium"><Check className="fam-icon mt-0.5" aria-hidden />{d.decision.action === 'approve' ? `Approved: ${d.decision.option?.title ?? ''}` : 'Rejected'}</p>{d.decision.note && <p>{d.decision.note}</p>}
        {d.stale && <Note tone="soon">The model changed here after this decision. Look at it again.</Note>}
        <div className="flex flex-wrap gap-2"><Button kind={open ? 'plain' : 'main'} onClick={() => step()}>Next problem</Button><Button kind="quiet" icon={Undo2} onClick={() => run('undo', { entry: d.decision!.n })}>Undo</Button></div></div>}
      {opts.length > 0 ? <section aria-label="Proposal" className="space-y-2">
        {opts.length > 1 && <Radios label="Options" value={String(i)} onValueChange={v => choose(+v)} items={opts.map((x, n) => ({ value: String(n), label: `${x.title}${x.new ? ` (${x.new} new)` : x.left ? ` (${x.left} stay)` : ''}` }))} />}
        {o && <><h3>{head(o)}</h3><p>{o.text}</p>
          <dl className="grid grid-cols-[72px_1fr] gap-x-3 gap-y-1.5"><dt className="text-soft">How sure</dt><dd><Level of={3} n={SURE[o.sure][1]} word={SURE[o.sure][0]} /><span className="block">{o.why.join(' ')}</span></dd><dt className="text-soft">Who acts</dt><dd>{o.who.join(', ')}</dd><dt className="text-soft">Not known</dt><dd>{o.unknown.join('. ')}.</dd></dl></>}
      </section> : d.list !== 'aside' ? <p className="fam-note">The code found no move of less than 1 m that works. A person must look at this one.</p> : <p className="text-soft">Set aside by a rule. No action is proposed.</p>}
      {edit && o && <fieldset ref={form} className="space-y-3 rounded-control bg-tint p-3"><legend className="sr-only">Change the proposal</legend>
        {o.action === 'opening' ? <label className="fam-field"><span className="fam-label">Free space on each side, mm</span><input type="number" min={0} max={1000} step={5} className="fam-input" value={change.margin_mm ?? ''} onChange={e => setChange({ margin_mm: mm(e.target.value) })} /></label>
          : <div className="grid grid-cols-2 gap-2"><label className="fam-field"><span className="fam-label">Direction</span><select className="fam-input" value={change.direction} onChange={e => setChange({ ...change, direction: e.target.value })}>{WAYS.map(w => <option key={w}>{w}</option>)}</select></label>
            <label className="fam-field"><span className="fam-label">Distance, mm</span><input type="number" min={1} max={3000} step={10} className="fam-input" value={change.distance_mm ?? ''} onChange={e => setChange({ ...change, distance_mm: mm(e.target.value) })} /></label></div>}
        <div className="flex gap-2"><Button className="bg-raised!" disabled={wait} onClick={test}>{wait ? 'Testing' : 'Test this change'}</Button><Button kind="quiet" onClick={() => setEdit(false)}>Close</Button></div>
      </fieldset>}
      <section aria-label="The problem" className={sec}><h3>The problem</h3><p>{d.explain.filter(x => x !== d.check).join(' ')}</p></section>
      {d.basis.length > 0 && <details><summary className="cursor-pointer text-small font-medium underline phone:min-h-11 phone:content-center">Why {d.level.toLowerCase()}?</summary>
        <ul className="mt-2 space-y-3 border-s-2 border-line ps-3">{d.basis.map(b => <li key={b.text}>{b.text}<span className="block text-small text-soft">{b.url ? <a className="phone:inline-block phone:py-2.5" href={b.url} target="_blank" rel="noreferrer">{b.source}</a> : b.source}</span></li>)}</ul></details>}
      <div><button aria-expanded={raw} onClick={() => setRaw(!raw)} className="text-small font-medium underline phone:min-h-11">{raw ? 'Hide' : 'Show'} {d.clashes > 1 ? `the ${d.clashes} clashes` : 'the clash'}</button>
        {raw && <ul className="fam-list mt-2">{d.raw.map(c => <li key={c.id}><button onClick={() => run('show', { problem: d.id, clash: c.id, option: i })} aria-current={view?.clash === c.id} className="w-full px-2 py-1.5 text-start text-small hover:bg-tint aria-current:bg-tint">
          <span className="flex justify-between gap-3 font-medium"><span className="first-letter:uppercase">{name(c.a)} and {name(c.b)}</span><span className="shrink-0">{c.gap_mm === null ? `${c.depth_mm} mm deep` : `${c.gap_mm} mm gap`}</span></span><span className="block break-all text-soft">{c.id}. IFC IDs: {c.a}, {c.b}</span></button></li>)}
          {d.clashes > d.raw.length && <li className="py-1.5 text-small text-soft">The first {d.raw.length} are here. The CSV file has all of them.</li>}</ul>}</div>
      {open && d.list !== 'aside' && <div className="hidden [@media(height<500px)]:block">{note_}</div>}
    </div>
    {open && d.list !== 'aside' && <footer className="space-y-2.5 border-t border-line px-3.5 py-2.5">
      {series > 0 && <Tick control={<Checkbox checked={all} onCheckedChange={setAll} />}>Also decide the {series} place{series > 1 ? 's' : ''} like this one</Tick>}
      {series > 0 && d.alike_decided > 0 && <p className="text-small text-soft">{d.alike_decided === 1 ? '1 more has a decision already, and keeps it.' : `${d.alike_decided} more have a decision already, and keep it.`}</p>}
      {o && <p className="font-medium">{head(o)}</p>}
      <div className="[@media(height<500px)]:hidden">{note_}</div>
      <div className="fam-decide"><Button kind="main" icon={Check} disabled={wait || !!busy || !o} onClick={() => finish('approve')}>Approve{all && ` ${ids.length}`}</Button><Button disabled={wait || !o || o.action === 'web'} onClick={startEdit}>Change</Button><Button disabled={wait || !!busy} onClick={() => finish('reject')}>Reject</Button></div>
    </footer>}
  </>;
}

function Row({ e, both }: { e: Element; both: boolean }) {
  return <li className="flex items-baseline gap-2.5 py-1.5"><Trade id={e.trade} /><span className="min-w-0 flex-1 break-words"><span className="inline-block first-letter:uppercase">{e.what}</span> {e.size || e.type_from_file}{e.count > 1 && <span className="text-soft"> x{e.count}</span>}</span>
    {(both || e.side === 'b') && e.depth_mm > 0 && <span className="shrink-0 text-small text-soft">{e.through ? 'goes through' : `${e.depth_mm} mm in`}</span>}</li>;
}

const mm = (x: string) => x === '' ? null : +x;
const head = (o: Option) => o.new || o.left ? `No clean move found. Best try: ${o.title.replace('Move', 'move')}` : `Proposal: ${o.title}`;
