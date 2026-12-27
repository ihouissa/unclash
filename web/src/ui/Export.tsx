import { FileSpreadsheet, FileText, Package, type LucideIcon } from 'lucide-react';
import type { ReactNode } from 'react';
import { Dialog, Note } from '../family';
import { pick, set, use } from '../store';
import { n as f } from './kit';

export const Go = (p: { href: string; children: ReactNode; main?: boolean; tab?: boolean }) => <a className="fam-btn" data-kind={p.main ? 'main' : 'plain'} href={p.href} {...(p.tab ? { target: '_blank' } : { download: true })}>{p.children}</a>;

export function Export({ open }: { open: boolean }) {
  const { ready, changed } = use(s => s.state)!.approved, one = changed.length === 1;
  const Way = ({ icon: I, title, text, children }: { icon: LucideIcon; title: string; text: string; children: ReactNode }) => <li className="grid grid-cols-[auto_1fr] gap-x-3 py-2.5"><I className="fam-icon mt-0.5 text-soft" aria-hidden /><div className="space-y-2"><div><h3>{title}</h3><p>{text}</p></div>{children}</div></li>;
  return <Dialog open={open} onOpenChange={() => set({ dialog: null })} title="Export"><ul className="fam-list">
    <Way icon={Package} title="Approved problems, for BIM tools (BCF)" text="A BCF file carries each approved problem with its place, its parts and a picture. The other trades open it in a BIM tool that reads BCF 2.1.">
      {changed.length > 0 && <Note tone="soon">The model changed at {one ? '1 approved problem' : `${f(changed.length)} approved problems`} after the approval. {one ? 'It is' : 'They are'} not in the file until you check {one ? 'it' : 'them'} again. <button className="font-medium underline phone:-my-3 phone:min-h-11" onClick={() => { set({ dialog: null }); pick(changed[0]); }}>Open {changed[0]}</button></Note>}
      {ready > 0 ? <Go main href="/api/export.bcf">Download the BCF file</Go> : changed.length === 0 && <p className="fam-note">Nothing is approved yet. Approve a problem first.</p>}</Way>
    <Way icon={FileText} title="Report" text="The totals and the approved problems, to print or save as PDF."><Go tab href="/report">Open the report</Go></Way>
    <Way icon={FileSpreadsheet} title="All clashes (CSV)" text="Every clash and every pair that could not be checked, for a spreadsheet."><Go href="/api/raw.csv">Download the CSV file</Go></Way></ul></Dialog>;
}

export function Numbers({ open }: { open: boolean }) {
  const st = use(s => s.state)!, list = use(s => s.list), c = st.counts[list];
  const items: [string, string][] = [
    [`${f(c.raw)} clashes`, 'One clash is two parts that take the same space.'],
    [`${f(c.problems)} problems`, 'Clashes that belong together are one problem. For example, one duct that hits two beams.'],
    ...(c.rows < c.problems ? [[`${f(c.rows)} rows`, 'Problems that are the same in many places share one row. The row shows how many, for example x3.'] as [string, string]] : []),
    ['mm deep', 'How far one part goes into the other at the worst place.'],
    ['Severity 1 to 4', 'Severity 1 is the most serious. Each problem shows the rule and its source.'],
    ...(st.unmeasured ? [[`${f(st.unmeasured)} pairs not checked`, `The shape of a part has a gap in the IFC file, so the code cannot measure it. ${f(st.unmeasured_main)} of these pairs are between services, or services and structure. They are not in any list. A person must look at them. The CSV file names them.`] as [string, string]] : [])];
  return <Dialog open={open} onOpenChange={() => set({ dialog: null })} title="What these numbers mean" text={`For the list: ${c.name}.`} foot={<Go href="/api/raw.csv">Download all clashes (CSV)</Go>}>
    <dl className="fam-list">{items.map(([a, b]) => <div key={a} className="grid gap-x-4 py-2.5 sm:grid-cols-[130px_1fr]"><dt className="font-medium">{a}</dt><dd>{b}</dd></div>)}</dl></Dialog>;
}
