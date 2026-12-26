import { ChevronDown, ChevronUp, Send, ShieldAlert, Sparkles } from 'lucide-react';
import { useEffect, useRef, useState } from 'react';
import { Checkbox, IconButton, Note, Option } from '../family';
import { run, say, set, use } from '../store';
import type { Msg } from '../types';

const TRY = ['Severity 1 on Level 3', 'Group by type', 'Next', 'Compare'];
const TRY_ONE = ['Explain', 'Propose', 'Isolate', 'Next'];

/** On a computer the chat is one line under the card, until a person or an assistant uses it. */
export function Chat() {
  const chat = use(s => s.chat), sel = use(s => s.view?.problem), local = use(s => s.state?.local_model), rounds = use(s => s.state?.compare.ready), open = use(s => s.chatOpen);
  const [text, setText] = useState(''), [ai, setAi] = useState(false), [wait, setWait] = useState(false), end = useRef<HTMLDivElement>(null);
  useEffect(() => { const e = end.current; if (e) e.scrollTop = e.scrollHeight; }, [chat.length, sel, open]);
  const send = async (t: string) => { if (!t.trim() || wait) return; setText(''); setWait(true); await say(t, ai); setWait(false); };
  return <>
    <button aria-expanded={open} onClick={() => set({ chatOpen: !open })} className="flex min-h-9 shrink-0 items-center gap-2 px-3.5 text-start font-medium hover:bg-tint phone:hidden"><span className="flex-1">Chat{chat.length > 0 && <span className="font-normal text-soft"> ({chat.length})</span>}</span>{open ? <ChevronDown className="fam-icon" aria-hidden /> : <ChevronUp className="fam-icon" aria-hidden />}</button>
    <div className={`flex min-h-0 flex-1 flex-col ${open ? '' : 'wide:hidden'}`}><div ref={end} role="log" aria-label="Chat" aria-live="polite" className="fam-chat u-scroll px-3 py-2.5" tabIndex={0}>
      {chat.length === 0 && <p className="text-soft">Type what you want to see, for example: ducts on Level 5. This works without AI. You can also <button onClick={() => set({ dialog: 'connect' })} className="font-medium text-ink underline">connect your AI</button>.</p>}
      {chat.map(m => <Line key={m.id} m={m} />)}
      {wait && ai && <p className="text-soft">The local model is working</p>}
    </div>
    <div className="space-y-2 px-3 pb-3">
      <div className="flex flex-wrap gap-1.5">{(sel ? TRY_ONE : TRY).filter(t => t !== 'Compare' || rounds).map(t => <button key={t} onClick={() => send(t)} className="fam-tag min-h-6 hover:bg-tint-hover phone:min-h-11 phone:px-3">{t}</button>)}</div>
      <form onSubmit={e => { e.preventDefault(); send(text); }} className="fam-write">
        <input aria-label="Message" value={text} onChange={e => setText(e.target.value)} placeholder={sel ? `Ask about ${sel}` : 'Show, group, compare'} className="fam-input" />
        <IconButton label="Send" type="submit" icon={Send} kind="plain" disabled={!text.trim()} /></form>
      {local && <Option control={<Checkbox checked={ai} onCheckedChange={setAi} />}>Use the local AI model</Option>}
    </div></div>
  </>;
}

function Line({ m }: { m: Msg }) {
  if (m.who === 'guard') return <Note tone="soon" icon={ShieldAlert}>{m.text}</Note>;
  return <div className="fam-say" data-me={m.who === 'person' || undefined}>
    {m.who === 'ai' && <span className="fam-by"><Sparkles className="fam-icon" aria-hidden />{m.source}, AI</span>}
    <div><p className="whitespace-pre-wrap">{m.text}</p>
      {m.results && m.results.length > 0 && <ul className="mt-2 divide-y divide-line border-t border-line">{m.results.map(r => <li key={r.id}><button onClick={() => run('show', { problem: r.id })} className="flex w-full gap-2 py-1.5 text-start hover:underline phone:min-h-11"><span className="shrink-0 text-soft">{r.id}</span><span className="flex-1">{r.title}</span></button></li>)}</ul>}
      {m.links && <p className="mt-1 flex gap-3"><a className="font-medium" href="/api/export.bcf" download>BCF file</a><a className="font-medium" href="/report" target="_blank">Report</a></p>}</div>
  </div>;
}
