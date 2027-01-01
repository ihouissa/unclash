"""The built page in a real browser. It needs `npm --prefix web run build` and Chrome or Edge."""
import subprocess

import pytest
from conftest import serve

from unclash import server
from unclash.desktop import browsers

BROWSER = next((b for b in browsers() if b.exists()), None)


def page(script=""):
    """Wraps the service for a browser that only loads the page. `script` then works on the page like a person.

    The live connection never ends, and the browser would wait for it before it gives us the page, so it is off."""
    html = (server.DIST / "index.html").read_text(encoding="utf-8").replace("</body>", '<script src="/person.js"></script></body>')

    def wrap(app):
        async def go(scope, receive, send):
            path = scope["path"] if scope["type"] == "http" else None
            if path == "/api/events":
                await send(dict(type="http.response.start", status=204, headers=[]))
                return await send(dict(type="http.response.body"))
            if path == "/person.js":
                await send(dict(type="http.response.start", status=200, headers=[(b"content-type", b"text/javascript")]))
                return await send(dict(type="http.response.body", body=(HAND + script).encode()))

            async def put_script(m):
                if m["type"] == "http.response.start":
                    m["headers"] = [(k, v) for k, v in m["headers"] if k.lower() != b"content-length"]
                elif m["type"] == "http.response.body":
                    m = dict(type="http.response.body", body=b"" if m.get("more_body") else html.encode(), more_body=m.get("more_body", False))
                await send(m)
            await app(scope, receive, put_script if path == "/" and script else send)
        return go
    return wrap


# Waits for a thing on the page, then uses it.
HAND = """
const see = async f => { for (let i = 0; i < 200; i++) { const x = f(); if (x) return x; await new Promise(r => setTimeout(r, 20)); } throw new Error('not on the page: ' + f); };
const button = name => see(() => [...document.querySelectorAll('button')].find(b => !b.disabled && (b.getAttribute('aria-label') ?? b.textContent) === name));
const write = async (selector, text) => { const e = await see(() => document.querySelector(selector)); Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(e, text); e.dispatchEvent(new Event('input', { bubbles: true })); };
"""


def visit(url, tmp_path):
    """Opens the page in a browser without 3D graphics and gives its final HTML."""
    r = subprocess.run([str(BROWSER), "--headless=new", "--disable-3d-apis", "--no-first-run", "--password-store=basic", f"--user-data-dir={tmp_path / 'browser'}",
                        "--virtual-time-budget=5000", "--dump-dom", url], capture_output=True, timeout=90)
    return r.stdout.decode("utf-8", "replace")


pytestmark = [pytest.mark.skipif(not BROWSER, reason="no Chrome or Edge here"),
              pytest.mark.skipif(not (server.DIST / "index.html").exists(), reason="the page is not built")]


def test_the_page_works_without_3d_graphics(make, tmp_path):
    """Remote desktops and old computers often have no WebGL. A person must still see the problem and decide."""
    ws = make()
    with serve(ws.p.dir, page()) as (url, st):
        pid = next(iter(ws.problems))
        st.cmds.run("show", dict(problem=pid), actor="person")
        html = visit(url, tmp_path)
    assert "This browser cannot show the 3D model" in html, html[-2000:]
    assert ws.problems[pid]["title"] in html  # the list and the card
    assert "Approve" in html


@pytest.mark.parametrize("act, expected", [
    ("await write('[placeholder=Find]', 'slab'); (await button('Open the first problem')).click();", 2),
    ("await write('[placeholder=Find]', 'beam'); (await button('Next open problem')).click();", 0),
    ("await write('[placeholder=Find]', 'slab'); await write('[aria-label=Message]', 'next'); (await button('Send')).click();", 2),
], ids=["first", "arrow", "chat"])
def test_next_stays_in_the_list_that_a_person_sees(make, tmp_path, act, expected):
    """With words in Find, "next" opened a problem that the list did not show."""
    ws = make(extra=[(3, -3, 2), (-3, 2, 2.5)])
    ids = list(ws.problems)
    assert [("beam" in ws.problems[i]["title"]) for i in ids] == [True, True, False, False, False]
    with serve(ws.p.dir, page(f"(async () => {{ {act} }})();")) as (url, st):
        if "Next open" in act:
            st.cmds.run("show", dict(problem=ids[1]), actor="person")
        visit(url, tmp_path)
        assert st.cmds.view["problem"] == ids[expected]


def test_the_last_problem_of_a_filter_is_not_a_dead_end(make, tmp_path):
    ws = make()
    beam = next(i for i, g in ws.problems.items() if "beam" in g["title"])
    with serve(ws.p.dir, page("write('[placeholder=Find]', 'beam');")) as (url, st):
        st.cmds.run("show", dict(problem=beam), actor="person")
        st.cmds.run("reject", dict(problems=[beam]), actor="person")
        html = visit(url, tmp_path)
    assert "No other open problem matches the filter." in html
    assert "Remove the filter</" in html
