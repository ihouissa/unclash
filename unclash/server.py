"""The local service: web page, commands, live events and MCP on one address.

    python -m unclash.server --host <private address> --port 4750
"""
import argparse
import asyncio
import contextlib
import csv
import io
import itertools
import json
import os
import re
import secrets
import shutil
import threading
import traceback
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import addon, bcf_export, config, report, setup_demo
from .commands import PERSON_ONLY, Commands, Refused, chat_command
from .intake import NotUsable, looks_like_ifc, scan
from .local_model import LocalModel
from .mcp_tools import make
from .project import Project, Stopped
from .propose import number
from .sort import KINDS
from .workspace import LISTS, Workspace

DIST = Path(os.environ.get("UNCLASH_DIST", config.ROOT / "web" / "dist"))
COOKIE = "unclash_person"
MAX_IFC = 1 << 30
NO_PROJECT = ("/api/state", "/api/events", "/api/drop", "/api/projects", "/api/example", "/api/open/", "/api/delete/", "/api/stop", "/api/quit", "/api/unclash.mcpb")  # these work with no project open


class App:
    def __init__(self, folder=None, work=None):
        self.work = Path(work or (Path(folder).parent if folder else config.WORK)).resolve()
        self.folder = self.ws = self.cmds = None
        self.packs = []
        self.queues, self.loop = set(), None
        self.person = secrets.token_urlsafe(24)
        self.model = LocalModel()
        self.job, self.running, self.stopping = None, [], False
        self.starting = threading.Lock()
        self.incoming = self.work.parent / "incoming"
        shutil.rmtree(self.incoming, ignore_errors=True)  # leftovers of a page that was closed
        if folder:
            self.swap(folder, *self.load(folder))

    # projects ----------------------------------------------------------------------
    def load(self, folder, project=None):
        ws = Workspace(folder, project)
        return ws, ws.packs()

    def swap(self, folder, ws, packs):
        """Put another project, or a new round of this one, on the screen."""
        same = self.folder == Path(folder).resolve()
        if same and self.cmds:
            with self.cmds.lock:
                self.ws, self.packs, self.cmds.ws = ws, packs, ws
                self.cmds.suggestions = {k: v for k, v in self.cmds.suggestions.items() if k in ws.problems}
                self.cmds.view["trades"] = {t: self.cmds.view["trades"].get(t, True) for t in ws.p.trades}
                if self.cmds.view["problem"] not in ws.problems:
                    self.cmds.view |= dict(problem=None, clash=None, change=None)
                if self.cmds.view["floor"] not in dict(ws.sorter.floors):
                    self.cmds.view["floor"] = None
        else:
            cmds = Commands(ws, self.publish)
            self.folder, self.ws, self.packs, self.cmds = Path(folder).resolve(), ws, packs, cmds
        self.snaps = self.folder / "snapshots"
        self.snaps.mkdir(exist_ok=True)
        (self.work / "last.txt").write_text(self.folder.name, encoding="utf-8")

    def projects(self):
        out = []
        for f in self.work.glob("*/project.json"):
            try:
                c = json.loads(f.read_text(encoding="utf-8"))
                out.append(dict(id=f.parent.name, name=c["info"]["name"], fictional=bool(c["info"].get("fictional")), trades=[t["name"] for t in c["trades"].values()],
                                used=max(x.stat().st_mtime for x in f.parent.iterdir()), open=f.parent == self.folder))
            except (ValueError, KeyError, OSError):
                continue
        return sorted(out, key=lambda x: -x["used"])

    def find(self, pid):
        folder = next((self.work / p["id"] for p in self.projects() if p["id"] == pid), None)
        if not folder:
            raise HTTPException(404, "There is no such project")
        return folder

    def free_folder(self, name):
        base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "project"
        return next(f for n in itertools.count(1) if not (f := self.work / (base if n == 1 else f"{base}-{n}")).exists())

    def dropped(self, fid):
        """The path of a file that the page sent earlier."""
        fs = list((self.incoming / fid).iterdir()) if re.fullmatch(r"[0-9a-f]{16}", str(fid)) and (self.incoming / fid).is_dir() else []
        if not fs:
            raise HTTPException(400, "A file is no longer here. Choose it again.")
        return fs[0]

    def keep(self, path, folder):
        """Put a dropped file into the project. The dropped one stays until the run is good, so a person can try again."""
        to = folder / "files" / secrets.token_hex(4) / path.name
        to.parent.mkdir(parents=True)
        try:
            os.link(path, to)  # the same file under a second name: no extra disk space
        except OSError:
            shutil.copyfile(path, to)
        return to

    def publish(self, kind, data):
        if self.loop:
            msg = json.dumps(dict(kind=kind, data=data))
            for q in list(self.queues):
                self.loop.call_soon_threadsafe(q.put_nowait, msg)

    def snapshots(self):
        return {f.stem: f.read_bytes() for f in self.snaps.glob("U-*.png")}

    def state(self):
        base = dict(projects=self.projects(), job=self.job, example=dict(mb=config.EXAMPLE["mb"], here=all((config.MODELS / f).exists() for f in config.EXAMPLE["sha"])),
                    all_trades=[dict(id=t, name=d["name"]) for t, d in config.TRADES.items()], desktop=self.desktop)
        ws = self.ws
        if not ws:
            return base | dict(project=None)
        return base | dict(
            project=self.folder.name, info=ws.p.cfg["info"], checks=ws.p.cfg["checks"], round=dict(n=ws.round["n"], created=ws.round["created"]),
            trades=[dict(id=t, name=d["name"], code=d["code"], file=d["file"], version=d["version"], split=d["split"], files=[s["file"] for s in d["sources"]],
                         dz_mm=round(ws.p.dz(t) * 1000, 1), parts=len(ws.p.model(t).parts),
                         pack=next(dict(key=k["key"], floors=k["floors"]) for k in self.packs if k["trade"] == t)) for t, d in ws.p.trades.items()],
            origin=ws.p.origin(), floors=[dict(name=n, z=z) for n, z in ws.sorter.floors], counts=ws.counts(),
            approved=dict(ready=len(bcf_export.approved(ws)), changed=[pid for pid, _ in bcf_export.approved(ws, changed=True)]),
            kinds={k: dict(list=v[0], title=v[1], why=v[2]) for k, v in KINDS.items()}, lists=LISTS, file_check=ws.file_check(),
            unmeasured=sum(len(ws.p.pair(a, b)["stats"]["unmeasured"]) for a, b in ws.p.combos()),
            unmeasured_main=sum(len(ws.p.pair(a, b)["stats"]["unmeasured"]) for a, b in ws.p.combos() if "arc" not in (a, b)),
            view=self.cmds.view, chat=self.cmds.chat, local_model=self.model.ready, compare=ws.compare(), log=ws.log[-100:])

    desktop, quit = False, None

    # long work ---------------------------------------------------------------------
    def say(self, text):
        if self.stopping:
            for p in self.running:
                p.asked_to_stop = True
            raise Stopped
        if text != self.job:
            self.job = text
            self.publish("job", text)

    def begin(self, label, work, failed=None):
        """One long job at a time, in the background. The project on the screen stays until the new one is ready."""
        with self.starting:
            if self.job:
                raise HTTPException(409, "Another run is in progress")
            self.job, self.running, self.stopping = label, [], False
        self.publish("job", label)

        def go():
            error = None
            try:
                work()
                shutil.rmtree(self.incoming, ignore_errors=True)
            except Stopped:
                error = "Stopped. Nothing changed."
            except NotUsable as e:
                error = str(e)
            except Exception:
                traceback.print_exc()
                error = "Something went wrong with these files. Nothing changed."
            if error and failed:
                failed(error)
            self.job = None
            self.publish("done", dict(error=error))
        threading.Thread(target=go, daemon=True).start()

    def build(self, folder):
        """Read, check and load a project. Raises before anything on the screen changes."""
        p = Project(folder)
        p.convert_all(self.say, self.running)
        p.run(say=self.say, running=self.running)
        self.say("Sorting the clashes into problems")
        return self.load(folder, p)

    def start_new(self, make, label):
        """`make(folder)` writes project.json. A project that fails is removed again."""
        name = {}

        def work():
            folder = name["folder"] = make()
            self.swap(folder, *self.build(folder))

        def failed(_):
            f = name.get("folder")
            if f and f != self.folder and f.parent == self.work:
                shutil.rmtree(f, ignore_errors=True)
        self.begin(label, work, failed)

    def start_job(self, label, change):
        """Change this project and build a new round. On an error the old round stays."""
        cfg, folder = (self.folder / "project.json").read_bytes(), self.folder

        def work():
            change(Project(folder))
            self.swap(folder, *self.build(folder))
            self.cmds.post("unclash", self.ws.compare()["text"], "built-in", compare=True)

        def failed(error):
            (folder / "project.json").write_bytes(cfg)
            self.cmds.post("unclash", f"{error} The last round is still in place.", "built-in")
        self.begin(label, work, failed)


def create(folder, hosts, work=None):
    st = App(folder, work)
    mcp, mcp_app = make(lambda: st.cmds, hosts)

    @asynccontextmanager
    async def life(_):
        st.loop = asyncio.get_running_loop()
        async with mcp_app.router.lifespan_context(mcp_app):
            yield

    app = FastAPI(lifespan=life, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def known_host(req: Request, call_next):
        if req.headers.get("host", "").lower() not in hosts:  # stops another web page from reaching in by DNS tricks
            return JSONResponse(dict(error="Unknown address"), 421)
        path = req.url.path
        if st.ws is None and (path == "/report" or path.startswith("/api/") and not path.startswith(NO_PROJECT)):
            return JSONResponse(dict(error="No project is open"), 409)
        r = await call_next(req)
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["Referrer-Policy"] = "no-referrer"
        r.headers.setdefault("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
                             "script-src 'self'; worker-src 'self' blob:; frame-ancestors 'none'")
        return r

    def person(req: Request):
        """True only for the web page: its private cookie, its header, and its own origin."""
        o = req.headers.get("origin")
        return (secrets.compare_digest(req.cookies.get(COOKIE, ""), st.person) and req.headers.get("x-unclash") == "page"
                and o is not None and o.split("://")[-1].lower() == req.headers["host"].lower())

    def need_person(req):
        if not person(req):
            raise HTTPException(403, "Only a person in the open page can do this")

    @app.exception_handler(HTTPException)
    async def err(_, e):
        return JSONResponse(dict(error=e.detail), e.status_code)

    @app.get("/api/state")
    def state():
        with st.cmds.lock if st.cmds else contextlib.nullcontext():
            return st.state()

    @app.get("/api/problems/{lst}")
    def problems(lst: str):
        if lst not in LISTS:
            raise HTTPException(404, "No such list")
        return st.cmds.do_list(list=lst, limit=5000)["problems"]

    @app.get("/api/problem/{pid}")
    def problem(pid: str):
        try:
            d = st.ws.detail(pid)
        except KeyError as e:
            raise HTTPException(404, e.args[0])
        return d | dict(options=st.ws.options(pid), suggestion=st.cmds.suggestions.get(pid))

    @app.get("/api/focus/{pid}")
    def focus(pid: str, clash: str | None = None):
        """Shapes for the close view: cut pieces of the parts, the measured overlap, and what a move would move."""
        try:
            return st.ws.focus(pid, clash)
        except KeyError as e:
            raise HTTPException(404, e.args[0])

    @app.post("/api/options/{pid}")
    async def options(pid: str, req: Request):
        need_person(req)
        change = await req.json()
        try:
            return await asyncio.to_thread(st.ws.options, pid, {k: change[k] for k in ("margin_mm", "direction", "distance_mm") if k in change})
        except (KeyError, ValueError) as e:
            raise HTTPException(400, str(e.args[0]))

    @app.get("/api/part/{trade}/{guid}")
    def part(trade: str, guid: str):
        if guid not in st.ws.sorter.part.get(trade, {}):
            raise HTTPException(404, "No such part")
        return st.ws.part(trade, guid) | dict(problems=[p for p, g in st.ws.problems.items() if g["list"] != "aside" and (guid in g["a"] or guid in g["b"])][:20])

    @app.post("/api/command")
    async def command(req: Request):
        need_person(req)
        b = await req.json()
        try:
            return await asyncio.to_thread(st.cmds.run, b["name"], b.get("args"), "person", "you")
        except Refused as e:
            raise HTTPException(400, str(e))

    @app.post("/api/chat")
    async def chat(req: Request):
        need_person(req)
        b = await req.json()
        text = str(b["text"])[:2000]
        st.cmds.post("person", text, "you")
        if b.get("model") and st.model.ready:
            try:
                return await asyncio.to_thread(st.model.reply, text, st.cmds)
            except Exception as e:
                return st.cmds.post("unclash", f"The local model did not answer ({type(e).__name__}). The commands still work without it.", "built-in")
        return await asyncio.to_thread(chat_command, text, st.cmds, b.get("next", ()))

    @app.get("/api/events")
    async def events(req: Request):
        q = asyncio.Queue()
        st.queues.add(q)

        async def stream():
            try:
                yield ": open\n\n"
                while True:
                    try:
                        yield f"data: {await asyncio.wait_for(q.get(), 15)}\n\n"
                    except asyncio.TimeoutError:
                        yield ": still here\n\n"
            finally:
                st.queues.discard(q)
        return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-store"})

    @app.get("/api/model/{trade}/{key}/{file}")
    def model(trade: str, key: str, file: str):
        p = next((p for p in st.packs if p["trade"] == trade and p["key"] == key), None)
        if not p or file not in {f["file"] for f in p["floors"]}:
            raise HTTPException(404, "No such model file")
        return FileResponse(Path(p["folder"]) / file, media_type="application/octet-stream", headers={
            "Content-Encoding": "gzip", "Cache-Control": "private, max-age=31536000, immutable"})

    async def receive(req, name, folder):
        """Write an IFC file from the page to disk, in pieces."""
        safe = re.sub(r"[^\w. ()-]", "_", Path(name.replace("\\", "/")).name)[-100:].strip(". ") or "model.ifc"
        folder.mkdir(parents=True)
        path, size = folder / safe, 0
        try:
            with open(path, "wb") as f:
                async for chunk in req.stream():
                    if size == 0 and chunk and not looks_like_ifc(chunk[:64]):
                        raise HTTPException(400, f"{safe} is not an IFC file" + (". Open the zip file and use the .ifc file inside it" if chunk[:2] == b"PK" else ""))
                    size += len(chunk)
                    if size > MAX_IFC:
                        raise HTTPException(413, "The file is larger than 1 GB")
                    f.write(chunk)
            if not size:
                raise HTTPException(400, f"{safe} is empty")
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        return path

    # projects ------------------------------------------------------------------------
    @app.post("/api/drop")
    async def drop(req: Request, name: str = "model.ifc"):
        """One file for a new project: keep it, look inside, and guess its trade."""
        need_person(req)
        fid = secrets.token_hex(8)
        path = await receive(req, name, st.incoming / fid)
        try:
            return dict(id=fid, name=path.name, mb=round(path.stat().st_size / 1e6, 1)) | await asyncio.to_thread(scan, path)
        except NotUsable as e:
            shutil.rmtree(path.parent, ignore_errors=True)
            raise HTTPException(400, f"{path.name}: {e}")

    @app.post("/api/projects")
    async def new_project(req: Request):
        need_person(req)
        b = await req.json()
        name = " ".join(str(b.get("name", "")).split())[:80]
        if not name:
            raise HTTPException(400, "Give the project a name")
        files = {}
        for x in b.get("files", []):
            if x["trade"] not in (*config.TRADES, "split"):
                raise HTTPException(400, "Choose a trade for each file")
            files.setdefault(x["trade"], []).append(st.dropped(x["id"]))
        if len(files) < 2 and "split" not in files:
            raise HTTPException(400, "Unclash compares trades with each other, so it needs files for two trades or more")

        def make():
            folder = st.free_folder(name)
            try:
                Project.create(folder, dict(name=name, notice="", credit=""), {t: [st.keep(p, folder) for p in ps] for t, ps in files.items()})
            except Exception:
                shutil.rmtree(folder, ignore_errors=True)
                raise
            return folder
        st.start_new(make, "Getting the files ready")
        return dict(text="Started")

    @app.post("/api/example")
    async def example(req: Request):
        need_person(req)
        folder = next((st.work / p["id"] for p in st.projects() if p["id"] == "hospital"), None)

        def make():
            if folder:
                return folder
            setup_demo.fetch(st.say, lambda: st.stopping)
            st.say("Getting the files ready")
            return setup_demo.create(st.work / "hospital").dir
        if folder:
            st.begin("Opening the example", lambda: st.swap(folder, *st.build(folder)))
        else:
            st.start_new(make, "Getting the example")
        return dict(text="Started")

    @app.post("/api/open/{pid}")
    async def open_project(pid: str, req: Request):
        need_person(req)
        folder = st.find(pid)
        if folder != st.folder:
            st.begin("Opening the project", lambda: st.swap(folder, *st.build(folder)))
        return dict(text="Started")

    @app.post("/api/delete/{pid}")
    async def delete_project(pid: str, req: Request):
        need_person(req)
        folder = st.find(pid)
        if st.job:
            raise HTTPException(409, "Another run is in progress")
        if folder == st.folder:
            raise HTTPException(400, "Open another project first. You cannot delete the project on the screen")
        await asyncio.to_thread(shutil.rmtree, folder)
        return dict(projects=st.projects())

    @app.post("/api/stop")
    async def stop(req: Request):
        need_person(req)
        st.stopping = True
        return dict(text="Stopping")

    @app.post("/api/quit")
    async def quit_app(req: Request):
        need_person(req)
        if not st.quit:
            raise HTTPException(400, "This Unclash runs as a service")
        st.quit()
        return dict(text="Unclash is closed")

    @app.post("/api/add")
    async def add(req: Request):
        """One more file for the open project."""
        need_person(req)
        b = await req.json()
        files = [(x["trade"], st.dropped(x["id"])) for x in b.get("files", [])]
        if not files or any(t not in (*config.TRADES, "split") for t, _ in files):
            raise HTTPException(400, "Choose a trade for each file")

        def change(p):
            for t, path in files:
                p.add(t, st.keep(path, p.dir))
        st.start_job("Adding the files", change)
        return dict(text="Started")

    @app.post("/api/upload/{trade}")
    async def upload(trade: str, req: Request, name: str = "model.ifc", index: int = 0):
        need_person(req)
        if trade not in st.ws.p.trades or not 0 <= index < len(st.ws.p.trades[trade]["sources"]):
            raise HTTPException(404, "No such trade")
        if st.job:
            raise HTTPException(409, "Another run is in progress")
        path = await receive(req, name, st.folder / "files" / secrets.token_hex(4))
        try:
            await asyncio.to_thread(st.ws.p.new_source, path)  # say it now, while the window with the files is open
        except NotUsable as e:
            shutil.rmtree(path.parent, ignore_errors=True)
            raise HTTPException(400, str(e))
        st.start_job(f"Reading the new {st.ws.p.trades[trade]['name'].lower()} file", lambda p: p.replace(trade, path, index))
        return dict(text="Started")

    @app.post("/api/line-up")
    async def line_up(req: Request):
        """Shift files so that every site has the height of the structure file, or put them back."""
        need_person(req)
        on = (await req.json()).get("on", True)
        off = st.ws.file_check()["off_mm"]

        def change(p):
            for t in p.trades:
                p.trades[t]["dz"] = p.dz(t) - off.get(t, 0) / 1000 if on else 0.0
            p.save()
        st.start_job("Lining up the file heights and running the checks" if on else "Putting the file heights back", change)
        return dict(text="Started")

    @app.post("/api/checks")
    async def checks(req: Request):
        need_person(req)
        b = await req.json()
        try:
            tol = number(b.get("tolerance_mm"), "a size for the overlaps to ignore", 0, 200)
            cl = number(b.get("clearance_mm"), "a clearance", 0, 300)
        except ValueError as e:
            raise HTTPException(400, str(e))

        def change(p):
            p.cfg["checks"] = dict(tolerance=tol / 1000, clearance=cl / 1000)
            p.save()
        st.start_job("Running the checks again", change)
        return dict(text="Started")

    @app.post("/api/snapshot/{pid}")
    async def snapshot(pid: str, req: Request):
        need_person(req)
        body = await req.body()
        if pid not in st.ws.problems or len(body) > 4_000_000 or not body.startswith(b"\x89PNG\r\n\x1a\n"):
            raise HTTPException(400, "Not a picture of a problem")
        (st.snaps / f"{pid}.png").write_bytes(body)
        return dict(text="Saved")

    @app.get("/api/export.bcf")
    def bcf():
        return Response(bcf_export.export(st.ws, st.snapshots()), media_type="application/octet-stream",
                        headers={"Content-Disposition": f'attachment; filename="unclash-round-{st.ws.round["n"]}.bcf"'})

    @app.get("/api/unclash.mcpb")
    async def claude_desktop(req: Request):
        """The add-on carries the address of this page, so that it finds this app."""
        return Response(addon.build(await mcp.list_tools(), f"{req.url.scheme}://{req.headers['host']}"), media_type="application/octet-stream",
                        headers={"Content-Disposition": 'attachment; filename="unclash.mcpb"'})

    @app.get("/api/raw.csv")
    def raw():
        """Every raw clash, with the rule that sorted it."""
        out = io.StringIO()
        w = csv.writer(out)
        w.writerow("clash,problem,list,kind,floor,trade_a,part_a,trade_b,part_b,depth_mm,gap_mm,volume_cm3,x_m,y_m,z_m".split(","))
        for c in st.ws.raw.values():
            mid = [round((c["lo"][i] + c["hi"][i]) / 2, 3) for i in range(3)]
            w.writerow([c["id"], st.ws.owner[c["id"]], LISTS[KINDS[c["kind2"]][0]], KINDS[c["kind2"]][1], c["floor"], c["ta"], c["a"], c["tb"], c["b"],
                        round(c["depth"] * 1000, 1), "" if c["gap"] is None else round(c["gap"] * 1000, 1), round(c["volume"] * 1e6, 2), *mid])
        for a, b in st.ws.p.combos():  # shapes that are not closed: a person must look
            for x, y in st.ws.p.pair(a, b)["stats"]["unmeasured"]:
                w.writerow(["", "", "Not measured: shape is not closed", "", "", a, x, b, y, "", "", "", "", "", ""])
        return Response(out.getvalue(), media_type="text/csv", headers={"Content-Disposition": 'attachment; filename="unclash-raw-clashes.csv"'})

    @app.get("/report")
    def rep():
        return HTMLResponse(report.html(st.ws, st.snapshots()), headers={
            "Content-Security-Policy": "default-src 'none'; img-src data:; font-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-ancestors 'none'"})

    @app.get("/")
    def index():
        r = FileResponse(DIST / "index.html", headers={"Cache-Control": "no-store"})
        r.set_cookie(COOKIE, st.person, httponly=True, samesite="strict")
        return r

    for part in ("assets", "logos"):
        if (DIST / part).exists():
            app.mount(f"/{part}", StaticFiles(directory=DIST / part))
    app.router.routes.extend(mcp_app.routes)
    app.state.unclash = st
    return app


def last_project(work=config.WORK):
    try:
        f = work / (work / "last.txt").read_text(encoding="utf-8").strip()
        return f if (f / "project.json").exists() and f.parent == work else None
    except OSError:
        return None


def main():
    import uvicorn
    a = argparse.ArgumentParser()
    a.add_argument("--host", default="127.0.0.1")
    a.add_argument("--port", type=int, default=4750)
    a.add_argument("--also", nargs="*", default=[], help="other host names that people use for this address")
    a.add_argument("--project", help="project folder to open; without it, the project of last time")
    o = a.parse_args()
    if o.host in ("0.0.0.0", "::"):
        a.error("Use one private address, not every network")
    hosts = [f"{h}:{o.port}".lower() for h in {o.host, "127.0.0.1", "localhost", *o.also}]
    uvicorn.run(create(o.project or last_project(), hosts, o.project and Path(o.project).parent), host=o.host, port=o.port, log_level="warning", timeout_graceful_shutdown=2)


if __name__ == "__main__":
    main()
