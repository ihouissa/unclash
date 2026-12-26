// The Claude Desktop add-on. Claude Desktop talks to it over stdio; it passes each tool call to the Unclash app
// on this computer. It opens no other connection. Node.js comes with Claude Desktop, so there is nothing to install.
import { readFileSync } from 'node:fs';
import { createInterface } from 'node:readline';

const about = JSON.parse(readFileSync(new URL('./tools.json', import.meta.url), 'utf8')); // { instructions, tools, version }
const url = `${(process.env.UNCLASH_ADDRESS || 'http://127.0.0.1:4750').replace(/\/+$/, '')}/mcp`;
const VERSIONS = ['2025-11-25', '2025-06-18', '2025-03-26', '2024-11-05'];
const send = m => process.stdout.write(`${JSON.stringify({ jsonrpc: '2.0', ...m })}\n`);
let session = null, count = 0;

async function post(body, headers = {}) {
  const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/json, text/event-stream', ...headers }, body: JSON.stringify({ jsonrpc: '2.0', ...body }) });
  if (!r.ok) throw Object.assign(new Error(`Unclash answered ${r.status}`), { status: r.status });
  const text = await r.text();
  const all = (r.headers.get('content-type') ?? '').includes('event-stream') ? text.split(/\r?\n\r?\n/).map(e => e.split(/\r?\n/).filter(l => l.startsWith('data:')).map(l => l.slice(5).trim()).join('\n')).filter(Boolean) : text ? [text] : [];
  return { headers: r.headers, answer: all.map(x => JSON.parse(x)).find(m => m.id === body.id) };
}

async function connect() {
  const id = `open-${++count}`;
  const { headers, answer } = await post({ id, method: 'initialize', params: { protocolVersion: '2025-06-18', capabilities: {}, clientInfo: { name: 'unclash-add-on', version: about.version } } });
  const h = { 'Mcp-Protocol-Version': answer.result.protocolVersion };
  if (headers.get('mcp-session-id')) h['Mcp-Session-Id'] = headers.get('mcp-session-id');
  await post({ method: 'notifications/initialized' }, h);
  return h;
}

async function call(params) {
  for (let again = 0; ; again++) {
    try {
      const mine = session ??= connect();
      const { answer } = await post({ id: `call-${++count}`, method: 'tools/call', params: { name: params.name, arguments: params.arguments ?? {} } }, await mine);
      if (answer?.error) return { content: [{ type: 'text', text: answer.error.message }], isError: true };
      return answer.result;
    } catch (e) {
      session = null; // Unclash was closed or started again
      if (e.status && again === 0) continue;
      return { content: [{ type: 'text', text: e.status ? e.message : `Unclash is not open. Ask the person to start the Unclash app, then try again. (Address: ${url})` }], isError: true };
    }
  }
}

const answers = {
  initialize: p => ({ protocolVersion: VERSIONS.includes(p?.protocolVersion) ? p.protocolVersion : VERSIONS[1], capabilities: { tools: {} }, serverInfo: { name: 'unclash', version: about.version }, instructions: about.instructions }),
  ping: () => ({}),
  'tools/list': () => ({ tools: about.tools }),
  'tools/call': call,
};

createInterface({ input: process.stdin }).on('line', async line => {
  let m;
  try { m = JSON.parse(line); } catch { return; }
  if (m.id === undefined || !m.method) return; // a notification needs no answer
  const f = answers[m.method];
  if (!f) return send({ id: m.id, error: { code: -32601, message: `Unknown method ${m.method}` } });
  try { send({ id: m.id, result: await f(m.params) }); } catch (e) { send({ id: m.id, error: { code: -32603, message: String(e.message ?? e) } }); }
});
