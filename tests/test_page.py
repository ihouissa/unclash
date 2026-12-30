"""The built page in a real browser. It needs `npm --prefix web run build` and Chrome or Edge."""
import subprocess

import pytest
from conftest import serve

from unclash import server
from unclash.desktop import browsers

BROWSER = next((b for b in browsers() if b.exists()), None)


def no_events(app):
    """The live connection never ends, and the browser would wait for it before it gives us the page."""
    async def go(scope, receive, send):
        if scope["type"] == "http" and scope["path"] == "/api/events":
            await send(dict(type="http.response.start", status=204, headers=[]))
            return await send(dict(type="http.response.body"))
        await app(scope, receive, send)
    return go


@pytest.mark.skipif(not BROWSER, reason="no Chrome or Edge here")
@pytest.mark.skipif(not (server.DIST / "index.html").exists(), reason="the page is not built")
def test_the_page_works_without_3d_graphics(make, tmp_path):
    """Remote desktops and old computers often have no WebGL. A person must still see the problem and decide."""
    ws = make()
    with serve(ws.p.dir, no_events) as (url, st):
        pid = next(iter(ws.problems))
        st.cmds.run("show", dict(problem=pid), actor="person")
        r = subprocess.run([str(BROWSER), "--headless=new", "--disable-3d-apis", "--no-first-run", "--password-store=basic", f"--user-data-dir={tmp_path / 'browser'}",
                            "--virtual-time-budget=5000", "--dump-dom", url], capture_output=True, timeout=90)
        html = r.stdout.decode("utf-8", "replace")
    assert "This browser cannot show the 3D model" in html, html[-2000:]
    assert ws.problems[pid]["title"] in html  # the list and the card
    assert "Approve" in html
