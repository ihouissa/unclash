"""A short report to print or save as PDF."""
import base64
from html import escape

from . import config
from .bcf_export import approved
from .workspace import LISTS

LOGO = (config.ROOT / "web" / "public" / "logos" / "unclash" / "wordmark.svg").read_text(encoding="utf-8").replace("<svg ", "<svg role=img aria-label=Unclash style='height:7mm;display:block;margin-bottom:8mm' ", 1)
LIMITS = ["Code found and measured the clashes. It does not know loads, fire rating, insulation, hangers, access space or site conditions.",
          "Parts of one trade are not checked against each other.",
          "This is coordination advice. It is not engineering approval."]

CSS = """@font-face{font-family:Inter;font-weight:100 900;src:url(/assets/inter-latin.woff2)}@page{size:A4;margin:16mm 15mm}*{box-sizing:border-box}body{font:9.5pt/1.45 Inter,system-ui,sans-serif;color:#18181b;max-width:180mm;margin:10mm auto;padding:0 5mm}
h1{font-size:16pt;font-weight:600;margin:0 0 1mm;letter-spacing:-.01em}h2{font-size:11pt;margin:8mm 0 2mm}p{margin:0 0 2mm}.sub{color:#5d5d67}
table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:1.3mm 2mm 1.3mm 0;border-bottom:.2mm solid #e4e4e8;vertical-align:top}th{font-weight:500;color:#5d5d67}td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
article{break-inside:avoid;border-top:.3mm solid #18181b;padding:3mm 0 5mm;margin-top:4mm;display:grid;grid-template-columns:1fr 62mm;gap:0 6mm}article h3{font-size:10.5pt;margin:0 0 1.5mm}article img{width:62mm;border:.2mm solid #e4e4e8}
dl{display:grid;grid-template-columns:24mm 1fr;gap:1mm 2mm;margin:2mm 0 0}dt{color:#5d5d67}dd{margin:0}button{font:inherit;font-weight:500;padding:6px 12px;margin-bottom:6mm;border:0;border-radius:6px;background:#18181b;color:#fff;cursor:pointer}@media print{button{display:none}body{margin:0;padding:0}}
@media(max-width:700px){article{grid-template-columns:1fr}article img{width:100%}}"""


def html(ws, snapshots):
    e = lambda x: escape(str(x))
    info, c, ap = ws.p.cfg["info"], ws.counts(), approved(ws)
    out = [f"<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content='width=device-width'><title>Coordination report</title><style>{CSS}</style>",
           "<button onclick=print()>Print or save as PDF</button>", LOGO,
           f"<h1>Coordination report</h1><p class=sub>{e(info['name'])}. {e(info.get('notice', ''))} Round {ws.round['n']}, {e(ws.round['created'][:10])}.</p>",
           "<h2>What was checked</h2><table><tr><th>Trade<th>File<th class=n>Version<th class=n>Parts</tr>"]
    for t, d in ws.p.trades.items():
        out.append(f"<tr><td>{e(d['name'])}<td>{e(d['file'])}<td class=n>{d['version']}<td class=n>{len(ws.p.model(t).parts):,}</tr>")
    k = ws.p.cfg["checks"]
    out.append(f"</table><p class=sub>Overlaps under {k['tolerance'] * 1000:g} mm are ignored. Required clearance: {k['clearance'] * 1000:g} mm.</p>")
    off = ws.file_check()["off_mm"]
    if off:
        names = ", ".join(f"{ws.p.trades[t]['name']} {v:+g} mm" for t, v in off.items())
        out.append(f"<p><b>File heights differ from structure:</b> {e(names)}. Settle this before you act on small overlaps.</p>")
    out.append("<h2>Result</h2><table><tr><th>List<th class=n>Clashes<th class=n>Problems<th class=n>Open</tr>")
    for key in LISTS:
        x = c[key]
        out.append(f"<tr><td>{e(x['name'])}<td class=n>{x['raw']:,}<td class=n>{x['problems']:,}<td class=n>{'' if key == 'aside' else format(x['open'], ',')}</tr>")
    out.append(f"</table><h2>Approved: {len(ap)}</h2>")
    if not ap:
        out.append("<p>Nothing is approved yet.</p>")
    for pid, ev in ap:
        d, o = ws.detail(pid), ev["options"][pid]
        img = f"<img alt='3D view of {pid}' src='data:image/png;base64,{base64.b64encode(snapshots[pid]).decode()}'>" if pid in snapshots else ""
        note = f"<dt>Note<dd>{e(ev['note'])}" if ev["note"] else ""
        out.append(f"<article><div><h3>{pid} {e(d['title'])}</h3><p>{e(' '.join(d['explain'][1:3]))}</p><dl><dt>Where<dd>{e(d['where'])}"
                   f"<dt>Proposal<dd>{e(o['text'])}<dt>Who acts<dd>{e(', '.join(o['who']))}<dt>Not known<dd>{e('; '.join(o['unknown']))}{note}</dl></div><div>{img}</div></article>")
    again = approved(ws, changed=True)
    if again:
        out.append(f"<h2>Check again: {len(again)}</h2><p>The model changed at these places after the approval, so the approved proposal is not in this report.</p><table><tr><th>Problem<th>What<th>Floor</tr>"
                   + "".join(f"<tr><td>{pid}<td>{e(ws.problems[pid]['title'])}<td>{e(ws.problems[pid]['floor'])}</tr>" for pid, _ in again) + "</table>")
    out.append("<h2>Limits</h2>" + "".join(f"<p>{e(x)}</p>" for x in LIMITS) + f"<p class=sub>{e(info.get('credit', ''))}</p></html>")
    return "".join(out)
