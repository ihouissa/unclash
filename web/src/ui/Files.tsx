import { Plus } from 'lucide-react';
import { useRef, useState } from 'react';
import { Button, Dialog, State } from '../family';
import { post, set, use } from '../store';
import { n, Trade } from './kit';

export function Files({ open, onClose }: { open: boolean; onClose: () => void }) {
  const st = use(s => s.state)!, busy = use(s => s.busy), input = useRef<HTMLInputElement>(null), [at, setAt] = useState({ trade: '', index: 0 });
  const [sending, setSending] = useState(false);
  const send = async (f: File) => {
    setSending(true);
    const r = await fetch(`/api/upload/${at.trade}?name=${encodeURIComponent(f.name)}&index=${at.index}`, { method: 'POST', headers: { 'X-Unclash': 'page' }, body: f }).catch(() => null);
    setSending(false);
    if (r?.ok) onClose(); else set({ error: (await r?.json().catch(() => null))?.error ?? 'The file did not arrive.' });
  };
  return <Dialog open={open} onOpenChange={onClose} title="Files" wide><div className="space-y-5">
    <input ref={input} type="file" accept=".ifc" hidden onChange={e => { const f = e.target.files?.[0]; e.target.value = ''; if (f) send(f); }} />
    <section className="space-y-2"><h3>IFC files</h3><p className="text-soft">Load a new version of a trade. Unclash runs the checks again and shows what is new, fixed and still open.</p>
      <ul className="fam-list">{st.trades.flatMap(t => t.files.map((f, i) => <li key={`${t.id}${i}`} className="grid grid-cols-[1fr_auto] items-center gap-x-3 py-1.5"><span className="min-w-0"><Trade id={t.id} name /><span className="block truncate">{f}{t.split && <span className="text-soft"> (part of it)</span>}</span><span className="block text-small text-soft">Version {t.version}, {n(t.parts)} parts</span></span><Button disabled={!!busy || sending} onClick={() => { setAt({ trade: t.id, index: i }); input.current!.click(); }}>{sending && at.trade === t.id && at.index === i ? 'Sending' : 'New version'}</Button></li>))}</ul>
      <Button icon={Plus} disabled={!!busy} onClick={() => set({ dialog: 'add', failed: null, draft: { name: '', files: [] } })}>Add a file</Button></section>
    <Checks onRun={onClose} />
    {st.info.credit && <section className="space-y-1"><h3>Credit</h3><p className="text-soft">{st.info.notice} {st.info.credit}</p></section>}
  </div></Dialog>;
}

/** It lives only while the window is open, so the fields always start with the settings that are in use. */
function Checks({ onRun }: { onRun: () => void }) {
  const checks = use(s => s.state)!.checks, busy = use(s => s.busy), [tol, setTol] = useState(String(checks.tolerance * 1000)), [cl, setCl] = useState(String(checks.clearance * 1000));
  const run = async () => { try { await post('/api/checks', { tolerance_mm: tol, clearance_mm: cl }); onRun(); } catch (e) { set({ error: (e as Error).message }); } };
  return <section className="space-y-2"><h3>Checks</h3>
    <form className="grid grid-cols-2 items-end gap-3 sm:grid-cols-[160px_160px_auto]" onSubmit={e => { e.preventDefault(); run(); }}>
      <label className="fam-field"><span className="fam-help">Ignore overlaps under, mm</span><input type="number" required min={0} max={200} value={tol} onChange={e => setTol(e.target.value)} className="fam-input" /></label>
      <label className="fam-field"><span className="fam-help">Clearance to keep, mm</span><input type="number" required min={0} max={300} value={cl} onChange={e => setCl(e.target.value)} className="fam-input" /></label>
      <Button type="submit" className="phone:col-span-2" disabled={!!busy}>Run the checks again</Button></form></section>;
}

export function Log({ open, onClose }: { open: boolean; onClose: () => void }) {
  const log = use(s => s.log), undone = new Set(log.filter(e => e.action === 'undo').map(e => e.target));
  const word: Record<string, string> = { approve: 'Approved', reject: 'Rejected', undo: 'Undone' };
  return <Dialog open={open} onOpenChange={onClose} title="Decision log">
    {log.length === 0 && <p className="text-soft">No decisions yet. Each approval, rejection and undo is written here.</p>}
    {log.length > 0 && <ol className="fam-list">{[...log].reverse().map(e => <li key={e.n} className="flex items-center gap-3 py-2"><span className="w-7 shrink-0 text-soft">{e.n}</span><span className="min-w-0 flex-1"><span className="font-medium">{word[e.action]}</span> {e.problems.slice(0, 4).join(', ')}{e.problems.length > 4 && ` and ${e.problems.length - 4} more`}{e.action === 'undo' && ` (entry ${e.target})`}<span className="block text-small text-soft">{new Date(e.time).toLocaleString('en-GB')}{e.note && `. ${e.note}`}</span></span>
      {e.action !== 'undo' && (undone.has(e.n) ? <State tone="wait">Undone</State> : <Button onClick={() => post('/api/command', { name: 'undo', args: { entry: e.n } }).catch(x => set({ error: x.message }))}>Undo</Button>)}</li>)}</ol>}
  </Dialog>;
}
