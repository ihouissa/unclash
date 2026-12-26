import { ArrowLeftRight, ChevronRight, HelpCircle, History, LogOut, Sparkles, type LucideIcon } from 'lucide-react';
import { useState } from 'react';
import { Dialog, Segmented } from '../family';
import { post, set, use, type Dialogs } from '../store';

const quit = () => post('/api/quit', {}).then(() => { document.body.textContent = 'Unclash is closed. You can close this page.'; window.close(); }).catch(e => set({ error: e.message }));

/** Everything that is not used all the time. */
export function More() {
  const open = use(s => s.dialog) === 'more', st = use(s => s.state)!, [theme, setTheme] = useState(document.documentElement.dataset.theme ?? 'auto');
  const pick = (t: string) => { setTheme(t); document.documentElement.dataset.theme = t; try { localStorage.setItem('unclash-theme', t); } catch { /* private window */ } };
  const to = (d: Dialogs) => () => set({ dialog: d });
  const rows: [string, string, LucideIcon, () => void][] = [
    ['Connect your AI', 'Claude Desktop, Claude Code or another app', Sparkles, to('connect')], ['Decision log', 'Each approval, rejection and undo', History, to('log')],
    ...(st.compare.ready ? [['Compare rounds', 'What is new, fixed and still open', ArrowLeftRight, to('compare')] as [string, string, LucideIcon, () => void]] : []),
    ['What the numbers mean', 'Clash, problem, severity', HelpCircle, to('numbers')], ...(st.desktop ? [['Quit Unclash', 'Close the app', LogOut, quit] as [string, string, LucideIcon, () => void]] : [])];
  return <Dialog open={open} onOpenChange={() => set({ dialog: null })} title="More">
    <ul className="fam-list" data-tight>{rows.map(([a, b, I, go]) => <li key={a}><button className="fam-row" onClick={go}><span className="flex items-center gap-3"><I className="fam-icon text-soft" aria-hidden /><span><b>{a}</b><span className="text-soft">{b}</span></span></span><ChevronRight className="fam-icon fam-flip text-soft" aria-hidden /></button></li>)}</ul>
    <div className="fam-field"><span className="fam-label">Colours</span><Segmented label="Colours" value={theme} onChange={pick} items={[{ value: 'auto', label: 'Like this device' }, { value: 'light', label: 'Light' }, { value: 'dark', label: 'Dark' }]} /></div>
  </Dialog>;
}
