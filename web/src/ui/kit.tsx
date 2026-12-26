// Parts that only Unclash has. Buttons, fields, dialogs and the rest come from ../family.
import { use } from '../store';
import { Bar } from '../family';
export { cx } from '../family';

export const n = (x: number) => x.toLocaleString('en');

/** A trade is always a colour and a two-letter code. */
export function Trade({ id, name }: { id: string; name?: boolean }) {
  const t = use(s => s.state?.trades.find(x => x.id === id));
  if (!t) return null;
  return <span className="inline-flex items-center gap-1 text-small font-medium text-ink"><i className="block h-3 w-1.5 rounded-[1px]" style={{ background: `var(--c-${id})` }} aria-hidden />{name ? t.name : <abbr title={t.name} className="no-underline">{t.code}</abbr>}</span>;
}

/** Filled bars, then the word. Severity has four steps, confidence has three. */
export function Level({ n, word, of = 4 }: { n: number; word?: string; of?: number }) {
  return <span className="inline-flex items-center gap-1.5 text-small text-soft"><span className="flex items-end gap-px" aria-hidden>{Array.from({ length: of }, (_, i) => i + 1).map(i => <i key={i} className={`block w-1 rounded-[1px] ${i <= n ? 'bg-ink' : 'bg-line'}`} style={{ height: 3 + i * 3 }} />)}</span>{word}</span>;
}

/** How many problems have a decision. */
export const Decided = ({ done, of }: { done: number; of: number }) => <div className="space-y-2"><p className="text-small text-soft"><b className="text-ink">{n(done)}</b> of <b className="text-ink">{n(of)}</b> problems decided</p><Bar value={of ? done / of * 100 : 100} label={`${done} of ${of} problems decided`} /></div>;
