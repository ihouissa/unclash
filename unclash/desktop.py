"""Unclash as an app on one computer: start the service, open a window, stop when the window closes.

The window is Chrome, Edge or Chromium without its bars. If none is here, the page opens in the normal browser,
and the menu has "Quit Unclash". Nothing listens outside this computer.
"""
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser
from pathlib import Path

HOME = Path.home()
PLACE = {"win32": Path(os.environ.get("LOCALAPPDATA", HOME)) / "Unclash", "darwin": HOME / "Library" / "Application Support" / "Unclash"}
DATA = Path(os.environ.get("UNCLASH_DATA") or PLACE.get(sys.platform) or Path(os.environ.get("XDG_DATA_HOME") or HOME / ".local" / "share") / "unclash")
PORTS = range(4750, 4760)  # the first one is almost always free, so the address for an AI stays the same


def browsers():
    if sys.platform == "win32":
        for base in filter(None, (os.environ.get(k) for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"))):
            yield from (Path(base) / p for p in (r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe"))
    elif sys.platform == "darwin":
        for base in ("/Applications", HOME / "Applications"):
            yield from (Path(base) / f"{n}.app/Contents/MacOS/{n}" for n in ("Google Chrome", "Microsoft Edge", "Chromium", "Brave Browser"))
    else:  # a snap browser cannot use our folder, so it is left out
        for n in ("google-chrome-stable", "google-chrome", "microsoft-edge-stable", "microsoft-edge", "chromium", "chromium-browser", "brave-browser"):
            p = shutil.which(n)
            if p and not Path(p).resolve().is_relative_to("/snap") and "snap" not in Path(p).resolve().name:
                yield Path(p)


def window(url):
    """Open the app window. Returns its process, or None when the page went to the normal browser."""
    if os.environ.get("UNCLASH_WINDOW") != "browser":
        for exe in browsers():
            if exe.exists():
                try:
                    return subprocess.Popen([str(exe), f"--app={url}", f"--user-data-dir={DATA / 'window'}", "--no-first-run", "--no-default-browser-check",
                                             "--disable-background-mode", "--disable-sync", "--window-size=1440,900", "--class=Unclash"],
                                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                except OSError:
                    traceback.print_exc()
    webbrowser.open(url)
    return None


def already_open():
    """The address of an Unclash that runs from the same data folder, or None."""
    try:
        url = json.loads((DATA / "address.json").read_text(encoding='utf-8'))["url"]
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url + "/api/state", timeout=3) as r:
            return url if "projects" in json.load(r) else None
    except (OSError, ValueError, KeyError):
        return None


def free_port():
    for p in PORTS:
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    raise SystemExit("Unclash found no free port from 4750 to 4759")


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    if sys.stdout is None or not sys.stdout.isatty():  # started from an icon: keep what goes wrong in a file
        sys.stdout = sys.stderr = open(DATA / "unclash.log", "w", encoding="utf-8", buffering=1)
    os.environ["UNCLASH_DATA"] = str(DATA)
    url = already_open()
    if url:
        window(url)
        return
    import uvicorn

    from . import config, server
    config.WORK.mkdir(parents=True, exist_ok=True)
    port = free_port()
    url = f"http://127.0.0.1:{port}"
    app = server.create(None, [f"127.0.0.1:{port}", f"localhost:{port}"], config.WORK)
    st = app.state.unclash
    u = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", timeout_graceful_shutdown=1))
    st.desktop, st.quit = True, lambda: setattr(u, "should_exit", True)

    def show():
        while not u.started:
            time.sleep(0.05)
        (DATA / "address.json").write_text(json.dumps(dict(url=url)), encoding='utf-8')
        last = server.last_project(config.WORK)
        if last:
            st.begin("Opening the last project", lambda: st.swap(last, *st.build(last)))
        w = window(url)
        if w:
            t = time.time()
            w.wait()
            if time.time() - t > 3:
                return st.quit()
            webbrowser.open(url)  # the window did not start: use the normal browser and stay until "Quit"
    threading.Thread(target=show, daemon=True).start()
    try:
        u.run()
    finally:
        for p in st.running:
            if p.poll() is None:
                p.kill()
        (DATA / "address.json").unlink(missing_ok=True)


if __name__ == "__main__":
    main()
