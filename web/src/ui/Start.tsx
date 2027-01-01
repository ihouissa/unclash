import type { ReactNode } from 'react';
import { Button, Note } from '../family';
import { following, set, use } from '../store';
import { Decided } from './kit';
import { Next } from './Problems';

/** What a person sees before a problem is open: where to begin, and how far they are. */
export function Start({ hide }: { hide: ReactNode }) {
  const st = use(s => s.state)!, list = use(s => s.list), xs = use(s => s.lists[s.list]);
  const c = st.counts[list], off = Object.keys(st.file_check.off_mm).length, begun = c.open < c.problems, id = use(() => following()), first = xs?.find(p => p.id === id);
  const away = Object.keys(st.file_check.apart).map(t => st.trades.find(x => x.id === t)?.name);
  const warn = away.length > 0 && <Note tone="late"><b>These files do not meet.</b> {away.join(' and ')} {away.length > 1 ? 'are' : 'is'} not at the same place as the rest of the building, so Unclash cannot find clashes there. Export the files again with the same coordinates.</Note>;
  const page = (title: string, body: ReactNode) => <><div className="flex items-start justify-between gap-2 py-2 ps-3.5 pe-2"><h2 className="pt-1.5">{title}</h2>{hide}</div><div className="u-scroll space-y-4 px-3.5 pb-3.5">{body}</div></>;
  if (list === 'aside') return page('No decision needed here', <p>These clashes are normal by design, for example a pipe inside a wall. A rule set them aside. You can still look at them.</p>);
  if (c.problems === 0) return page('No problems in this list', <>{warn}<p>Unclash found no clash of this type. Open another list at the start of the page to see the rest.</p></>);
  return page(c.open === 0 ? 'All problems have a decision' : begun ? 'Carry on' : 'Start here', <>
    <p>{c.open === 0 ? 'Export the result for the other trades.' : 'The list starts with the most serious problems. Open one, look at the proposal, then decide.'}</p>
    {warn}
    <Decided done={c.problems - c.open} of={c.problems} />
    {c.open === 0 ? <Button kind="main" wide onClick={() => set({ dialog: 'export' })}>Export</Button>
      : <div className="space-y-1.5"><Next kind="main" wide>{begun ? 'Open the next problem' : 'Open the first problem'}</Next>{first && <p className="text-small text-soft">{first.title}, {first.floor}</p>}</div>}
    <dl className="space-y-2">{[['Approve', 'You agree with the proposal.'], ['Change', 'You try another distance or direction. The code tests it.'], ['Reject', 'You do not want this proposal.']].map(([a, b]) => <div key={a} className="grid grid-cols-[64px_1fr]"><dt className="font-medium">{a}</dt><dd className="text-soft">{b}</dd></div>)}</dl>
    <p className="text-soft">You can undo each decision. The IFC files never change.</p>
    {off > 0 && <Note tone="soon"><b>Check this first.</b> {off} files do not have the same height as the {st.trades.find(t => t.id === st.file_check.reference)?.name.toLowerCase()} file. This can make false clashes. <button className="font-medium underline" onClick={() => set({ dialog: 'heights' })}>See the heights</button></Note>}
  </>);
}
