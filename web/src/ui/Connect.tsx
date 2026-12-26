import { Check, Copy } from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { Button, Dialog } from '../family';
import { set } from '../store';
import { Go } from './Export';

function Line({ text }: { text: string }) {
  const [done, setDone] = useState(false);
  const copy = async () => { try { await navigator.clipboard.writeText(text); setDone(true); setTimeout(() => setDone(false), 2000); } catch { set({ error: 'The browser did not allow copying. Select the text and copy it.' }); } };
  return <div className="flex items-start gap-2"><code className="min-w-0 flex-1 rounded-control bg-tint px-2.5 py-1.5 font-sans break-all select-all">{text}</code><Button icon={done ? Check : Copy} onClick={copy}>{done ? 'Copied' : 'Copy'}</Button></div>;
}
const Way = ({ title, children }: { title: string; children: ReactNode }) => <li className="space-y-2 py-3"><h3>{title}</h3>{children}</li>;

/** Three ways to add Unclash to an AI that the person already has. */
export function Connect({ open }: { open: boolean }) {
  const at = location.origin;
  return <Dialog open={open} onOpenChange={() => set({ dialog: null })} title="Connect your AI" wide><div className="fam-stack">
    <p>Use the AI app that you already have. It can look at problems, move the 3D view and suggest a solution. <b>Only you can approve.</b> Keep Unclash open while you work.</p>
    <ul className="fam-list">
      <Way title="Claude Desktop"><ol className="list-decimal space-y-1 ps-3.5"><li>Download the add-on.</li><li>Open the file. If nothing opens, go to Settings, Extensions, Advanced settings, Install Extension in Claude Desktop.</li><li>Select Install, then ask Claude: “Look at my Unclash project.”</li></ol>
        <Go href="/api/unclash.mcpb">Download the add-on</Go></Way>
      <Way title="Claude Code"><p>Run this in a terminal, one time.</p><Line text={`claude mcp add --transport http unclash ${at}/mcp`} /></Way>
      <Way title="Another AI app"><p>Add this address as an MCP server (streamable HTTP). The app must run on this computer or in your private network.</p><Line text={`${at}/mcp`} /></Way>
    </ul>
    <p className="fam-note text-small">Unclash does not send anything to an AI by itself. When you connect one, it receives the clash details that it asks for, such as part names, sizes and places. It does not receive the IFC files.</p>
  </div></Dialog>;
}
