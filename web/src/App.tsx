import { Box, Ellipsis, FolderOpen, Layers, PanelLeftClose, PanelLeftOpen, PanelRightClose, PanelRightOpen, Upload, X } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { Button, Dialog, Family, IconButton, Note, Segmented, Shell, Tag, type NavItem } from './family';
import { connect, hide, post, set, start, use, type Dialogs, type Show } from './store';
import { Card } from './ui/Card';
import { Chat } from './ui/Chat';
import { Connect } from './ui/Connect';
import { Export, Numbers } from './ui/Export';
import { Files, Log } from './ui/Files';
import { cx } from './ui/kit';
import { Model } from './ui/Model';
import { More } from './ui/More';
import { Problems } from './ui/Problems';
import { Projects, Welcome } from './ui/Projects';
import { Start } from './ui/Start';
import type { Viewer } from './view/viewer';

const go = (dialog: Dialogs | null) => ({ dialog, onPress: () => set({ dialog, failed: null }) });
const NAV: (NavItem & { dialog: Dialogs | null })[] = [
  { id: 'problems', label: 'Problems', icon: Layers, ...go(null) }, { id: 'projects', label: 'Projects', icon: FolderOpen, ...go('projects') },
  { id: 'files', label: 'Files', icon: Box, ...go('files') }, { id: 'export', label: 'Export', icon: Upload, ...go('export') }, { id: 'more', label: 'More', icon: Ellipsis, ...go('more') }];
const HOME: Partial<Record<Dialogs, string>> = { new: 'projects', add: 'files', heights: 'problems', numbers: 'problems' };

export function App() {
  const st = use(s => s.state), base = use(s => s.base), error = use(s => s.error);
  useEffect(() => { start(); return connect(); }, []);
  useEffect(() => { if (error) { const t = setTimeout(() => set({ error: null }), 9000); return () => clearTimeout(t); } }, [error]);
  return <Family locale="en-GB">
    {st ? <Work key={st.project} /> : base ? <Welcome /> : <main className="grid h-dvh place-items-center p-6 text-center"><p role="status">{error ?? 'Opening the project'}</p></main>}
    {st && error && <div className="fixed inset-x-4 bottom-20 z-[80] mx-auto w-fit max-w-lg rounded-control shadow-float"><Note tone="late" action={<IconButton label="Close this message" icon={X} onClick={() => set({ error: null })} />}>{error}</Note></div>}
  </Family>;
}

/** The model fills the screen. The list and the card float on it, and a person can hide each of them. */
function Work() {
  const st = use(s => s.state)!, detail = use(s => s.detail), dialog = use(s => s.dialog), want = use(s => s.show), off = use(s => s.hide), chatOpen = use(s => s.chatOpen), said = use(s => s.chat.length), [seen, setSeen] = useState(said);
  const v = useRef<Viewer | null>(null), asked = useRef<'list' | 'card' | null>(null);
  const show: Show = want === 'card' && !detail ? 'none' : want;
  const now = dialog === null ? 'problems' : HOME[dialog] ?? NAV.find(x => x.dialog === dialog)?.id ?? 'more';
  const shut = () => set({ dialog: null }), off_mm = Object.entries(st.file_check.off_mm), name = (t: string) => st.trades.find(x => x.id === t)?.name ?? t, ref = name(st.file_check.reference).toLowerCase();
  const put = (p: 'list' | 'card', hidden: boolean) => { asked.current = p; setSeen(said); hide({ [p]: hidden }); };
  // A button that a person has just made appear gets the focus, so that the keyboard does not lose its place.
  const land = (p: 'list' | 'card') => (e: HTMLButtonElement | null) => { if (e?.getClientRects().length && asked.current === p) { asked.current = null; e.focus(); } };
  const lineUp = (on: boolean) => { post('/api/line-up', { on }).catch(e => set({ error: e.message })); shut(); };
  return <>
    <Shell app="unclash" name="Unclash" nav={NAV} current={now} full>
      <div className="fam-stage u-stage" data-show={show} data-hide={[off.list && 'start', off.card && 'end'].filter(Boolean).join(' ') || undefined}>
        <h1 className="fam-hide">{st.info.name}</h1>
        <div className="fam-stage-switch" data-cover="top"><Segmented label="Show" value={show} onChange={x => set({ show: x as Show })} items={[{ value: 'list', label: 'List' }, { value: 'none', label: 'Model' }, ...(detail ? [{ value: 'card', label: 'Problem' }] : []), { value: 'chat', label: 'Chat' }]} /></div>
        <Model bind={x => { v.current = x; }} layout={`${show}${off.list}${off.card}${!!detail}`} />
        <section aria-label="Problems" className="fam-float fam-stage-start u-panel" data-cover="start">
          <Problems hide={<span className="phone:hidden"><IconButton ref={land('list')} label="Hide the list" icon={PanelLeftClose} onClick={() => put('list', true)} /></span>} /></section>
        {off.list && <div className="fam-float fam-stage-open" data-side="start" data-cover="top"><Button ref={land('list')} icon={PanelLeftOpen} aria-label="Show the list" onClick={() => put('list', false)}>List</Button></div>}
        <div className="fam-stage-end" data-cover="end">
          <section aria-label={detail ? `Problem ${detail.id}` : 'Start'} className={cx('fam-float u-panel', detail && 'wide:flex-1', show !== 'card' && 'phone:hidden')}>
            {detail ? <Card picture={async () => await v.current?.picture() ?? null} hide={<span className="phone:hidden"><IconButton ref={land('card')} label="Hide the problem" icon={PanelRightClose} onClick={() => put('card', true)} /></span>} />
              : <Start hide={<IconButton ref={land('card')} label="Hide this panel" icon={PanelRightClose} onClick={() => put('card', true)} />} />}</section>
          <section aria-label="Chat" className={cx('fam-float u-panel wide:mt-auto wide:shrink-0', chatOpen && 'wide:h-[42%]', show !== 'chat' && 'phone:hidden')}><Chat /></section>
        </div>
        {off.card && <div className="fam-float fam-stage-open" data-side="end" data-cover="top"><Button ref={land('card')} icon={PanelRightOpen} aria-label={`${detail ? `Show problem ${detail.id}` : 'Show the side panel'}${said > seen ? `, ${said - seen} new messages` : ''}`} onClick={() => put('card', false)}>{detail ? detail.id : 'Panel'}{said > seen && <Tag tone="new">{said - seen}<span className="sr-only"> new messages</span></Tag>}</Button></div>}
      </div>
    </Shell>
    <More /><Projects /><Connect open={dialog === 'connect'} /><Files open={dialog === 'files'} onClose={shut} /><Log open={dialog === 'log'} onClose={shut} /><Export open={dialog === 'export'} /><Numbers open={dialog === 'numbers'} />
    <Dialog open={dialog === 'heights'} onOpenChange={shut} title="File heights" foot={off_mm.length > 0 ? <Button kind="main" onClick={() => lineUp(true)}>Line up the files</Button> : <Button onClick={() => lineUp(false)}>Use the heights from the files</Button>}>
      {off_mm.length > 0 ? <><p>The ground level in these files is not the same as in the {ref} file. The difference is:</p><ul className="fam-list">{off_mm.map(([t, mm]) => <li key={t} className="flex justify-between py-1.5"><span>{name(t)}</span><span>{mm > 0 ? '+' : ''}{mm} mm</span></li>)}</ul>
        <p>This can make false clashes and hide real ones. Ask the trades which height is right. You can line the files up here to see the difference. The IFC files do not change.</p></>
        : <p>Unclash shifted some files so that every file has the same ground level as the {ref} file. The IFC files did not change.</p>}
    </Dialog>
    <Dialog open={dialog === 'compare'} onOpenChange={shut} title="Compare rounds"><Compare close={shut} /></Dialog>
  </>;
}

function Compare({ close }: { close: () => void }) {
  const c = use(s => s.state!.compare), list = use(s => s.lists.fix) ?? [];
  const show = (id: string) => { post('/api/command', { name: 'show', args: { problem: id } }).catch(() => {}); close(); };
  return <><p>{c.text}</p>
    <h3>New ({c.new?.length})</h3><ul>{c.new?.slice(0, 30).map(id => { const p = list.find(x => x.id === id); return <li key={id}><button onClick={() => show(id)} className="min-h-7 text-start underline phone:min-h-11">{id} {p?.title}</button></li>; })}</ul>
    <h3>Fixed ({c.fixed?.length})</h3><ul className="text-soft">{c.fixed?.slice(0, 30).map(p => <li key={p.id} className="py-0.5">{p.id} {p.title}, {p.floor}</li>)}</ul></>;
}
