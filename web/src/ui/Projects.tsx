import { FileBox, Plus, Trash2, Upload, X } from 'lucide-react';
import { useRef, useState, type ReactNode } from 'react';
import { Button, Dialog, IconButton, Logo, Note, Tag } from '../family';
import { drop, post, set, use } from '../store';
import type { ProjectRow } from '../types';
import { cx, n } from './kit';

const go = (url: string, body: unknown = {}) => { set({ failed: null }); return post(url, body).catch(e => set({ failed: (e as Error).message })); };

/** The first screen when no project is open. */
export function Welcome() {
  const making = use(s => s.dialog) === 'new';
  return <main className="h-dvh overflow-y-auto p-3"><div className="mx-auto max-w-2xl py-6 wide:py-14">
    <Logo app="unclash" name="Unclash" size={28} />
    <h1 className="mt-6">Find where the trades of a building clash, and decide what to do.</h1>
    <p className="mt-1 text-soft">You need one IFC file for each trade. The files stay on this computer.</p>
    <div className="fam-card mt-5">{making ? <><h2>New project</h2><Picker onBack={() => set({ dialog: null, failed: null })} /></> : <List />}</div>
  </div></main>;
}

export function Projects() {
  const dialog = use(s => s.dialog), shut = () => set({ dialog: null, failed: null });
  return <><Dialog open={dialog === 'projects'} onOpenChange={shut} title="Projects" wide><List /></Dialog>
    <Dialog open={dialog === 'new'} onOpenChange={shut} title="New project" wide><Picker onBack={() => set({ dialog: 'projects', failed: null })} /></Dialog>
    <Dialog open={dialog === 'add'} onOpenChange={shut} title="Add a file" wide><Picker add onBack={() => set({ dialog: 'files', failed: null })} /></Dialog></>;
}

/** Progress of a long run, or what went wrong. */
function Work({ children }: { children: ReactNode }) {
  const busy = use(s => s.busy), failed = use(s => s.failed);
  return <div className="space-y-3">{failed && <Note tone="late">{failed}</Note>}
    {busy ? <div role="status" className="space-y-3 rounded-panel bg-tint p-4"><div><b>{busy}</b><p className="mt-1 text-soft">Large files can take some minutes. You can leave this page open and do other work.</p></div><Button className="" onClick={() => go('/api/stop')}>Stop</Button></div> : children}</div>;
}

function List() {
  const base = use(s => s.base)!, [ask, setAsk] = useState<ProjectRow | null>(null);
  const date = (t: number) => new Date(t * 1000).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' });
  const remove = async (p: ProjectRow) => { setAsk(null); const r = await go(`/api/delete/${p.id}`) as { projects?: ProjectRow[] } | undefined; if (r?.projects) set({ base: { ...base, projects: r.projects } }); };
  const demo = base.projects.some(p => p.id === 'hospital');
  return <Work>
    <Button kind="main" icon={Plus} onClick={() => set({ dialog: 'new', failed: null })}>New project</Button>
    {base.projects.length > 0 && <ul className="fam-list">{base.projects.map(p => <li key={p.id} className="flex items-center gap-3 py-2">
      <span className="min-w-0 flex-1"><b className="block truncate">{p.name}</b><span className="block text-small text-soft">{p.fictional && 'Example. '}{p.trades.join(', ')}. Last used {date(p.used)}</span></span>
      {ask?.id === p.id ? <span className="flex flex-wrap items-center justify-end gap-2"><span className="text-small">Delete its files and decisions?</span><Button kind="danger" onClick={() => remove(p)}>Delete</Button><Button kind="quiet" onClick={() => setAsk(null)}>Keep</Button></span>
        : p.open ? <Tag>Open now</Tag>
          : <><IconButton label={`Delete ${p.name}`} icon={Trash2} onClick={() => setAsk(p)} /><Button onClick={() => go(`/api/open/${p.id}`)}>Open</Button></>}</li>)}</ul>}
    {!demo && <div className="space-y-3"><p className="text-soft">No files yet? Try the example, a hospital with seven trades.{!base.example.here && ` It is a download of ${base.example.mb} MB, and the first run takes some minutes.`}</p><Button onClick={() => go('/api/example')}>Try the example</Button></div>}
  </Work>;
}

/** Choose IFC files and give each one a trade. */
function Picker({ add, onBack }: { add?: boolean; onBack: () => void }) {
  const base = use(s => s.base)!, draft = use(s => s.draft), st = use(s => s.state), input = useRef<HTMLInputElement>(null), [over, setOver] = useState(false);
  const files = draft.files, put = (key: string, trade: string) => set({ draft: { ...draft, files: files.map(f => f.key === key ? { ...f, trade } : f) } });
  const good = files.filter(f => f.id), reading = files.some(f => !f.id && !f.error), kinds = new Set(good.map(f => f.trade)), here = new Set(add ? st?.trades.map(t => t.id) : []);
  const twice = [...kinds].filter(t => t !== 'split' && (here.has(t) || good.filter(f => f.trade === t).length > 1)), name = (t: string) => base.all_trades.find(x => x.id === t)?.name ?? t;
  const need = good.length === 0 ? 'Choose the IFC files first.' : !add && kinds.size < 2 && !kinds.has('split') ? 'Add a file of another trade. Unclash compares trades with each other.' : !add && !draft.name.trim() ? 'Give the project a name.' : null;
  const send = () => go(add ? '/api/add' : '/api/projects', { name: draft.name, files: good.map(f => ({ id: f.id, trade: f.trade })) });
  return <Work>
    {!add && <label className="fam-field"><span className="fam-label">Project name</span><input value={draft.name} maxLength={80} onChange={e => set({ draft: { ...draft, name: e.target.value } })} className="fam-input" /></label>}
    <input ref={input} type="file" accept=".ifc" multiple hidden onChange={e => { const f = [...e.target.files ?? []]; e.target.value = ''; if (f.length) drop(f); }} />
    <button onClick={() => input.current!.click()} onDragOver={e => { e.preventDefault(); setOver(true); }} onDragLeave={() => setOver(false)} onDrop={e => { e.preventDefault(); setOver(false); drop([...e.dataTransfer.files]); }}
      className={cx('flex w-full flex-col items-center gap-1 rounded-panel border border-dashed border-edge p-4 hover:bg-tint', over && 'border-ink bg-tint')}><Upload className="fam-icon" aria-hidden /><span className="font-medium">Choose IFC files</span><span className="text-soft phone:hidden">or drop them here</span></button>
    {files.length > 0 && <ul className="fam-list">{files.map(f => <li key={f.key} className="grid grid-cols-[1fr_auto] items-center gap-x-3 gap-y-2 py-2 sm:grid-cols-[1fr_180px_auto]">
      <span className="flex min-w-0 gap-3"><FileBox className="fam-icon mt-0.5 text-soft" aria-hidden /><span className="min-w-0"><b className="block truncate">{f.name}</b>
        {f.error ? <span className="block text-small text-danger">{f.error}</span> : <span className="block text-small text-soft">{f.id ? `${n(f.parts!)} parts, ${f.mb} MB. ${f.trade === f.guess ? `Trade guessed ${f.why!.startsWith('from') ? f.why : `because ${f.why}`}.` : 'Trade chosen by you.'}` : 'Reading the file'}</span>}</span></span>
      {f.id ? <select aria-label={`Trade of ${f.name}`} value={f.trade} onChange={e => put(f.key, e.target.value)} className="fam-input max-sm:col-span-2 max-sm:row-start-2">{base.all_trades.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}<option value="split">Several trades in one</option></select> : <span />}
      <IconButton label={`Remove ${f.name}`} icon={X} className="max-sm:col-start-2 max-sm:row-start-1" onClick={() => set({ draft: { ...draft, files: files.filter(x => x.key !== f.key) } })} /></li>)}</ul>}
    {kinds.has('split') && <p className="text-small text-soft">Unclash sorts the parts of that file into trades by itself. If a trade also has its own file, its own file counts.</p>}
    {twice.length > 0 && <p className="text-small text-soft">{twice.map(name).join(' and ')} will have more than one file. Unclash does not check files of the same trade against each other.</p>}
    <div className="flex flex-wrap items-center gap-3"><Button kind="main" disabled={!!need || reading} onClick={send}>{add ? 'Add and check again' : 'Find the clashes'}</Button><Button kind="quiet" onClick={onBack}>Back</Button>{(need || reading) && files.length > 0 && <span className="text-small text-soft">{reading ? 'Wait until each file is read.' : need}</span>}</div>
  </Work>;
}
