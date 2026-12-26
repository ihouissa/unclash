"""Make the desktop downloads. Runs on Linux and makes all of them; nothing is compiled.

    python packaging/build.py [linux] [windows] [mac-arm] [mac-intel]

Needs: node and npm, uv, makensis (Windows installer), dpkg-deb (Linux package), zig and
rcodesign (Mac start file, and a signature without a paid account). Set UV, MAKENSIS, NSISDIR, ZIG or RCODESIGN if they are not on the PATH. Each package holds its own Python, so a person installs nothing else.
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HERE, CACHE, OUT = ROOT / "packaging", ROOT / "build" / "cache", ROOT / "build" / "out"
VERSION = re.search(r'__version__ = "([^"]+)"', (ROOT / "unclash" / "__init__.py").read_text())[1]
PY, PY_RELEASE = "3.12.16", "20261215"
PY_URL = f"https://github.com/astral-sh/python-build-standalone/releases/download/{PY_RELEASE}/"
TARGETS = {  # name: (Python build, uv platform)
    "linux": ("x86_64-unknown-linux-gnu", "x86_64-manylinux_2_31"),
    "windows": ("x86_64-pc-windows-msvc", "x86_64-pc-windows-msvc"),
    "mac-arm": ("aarch64-apple-darwin", "aarch64-apple-darwin"),
    "mac-intel": ("x86_64-apple-darwin", "x86_64-apple-darwin"),
}
DROP = ("test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3", "turtle.py")  # parts of Python that the app does not use


def tool(name):
    t = os.environ.get(name.upper()) or shutil.which(name)
    if not t:
        sys.exit(f"{name} is missing")
    return t


def get(url, path):
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(f"{path.name}.{os.getpid()}")
        with urllib.request.urlopen(url) as r, open(part, "wb") as f:
            shutil.copyfileobj(r, f)
        part.replace(path)
    return path


def python(target, to):
    name = f"cpython-{PY}+{PY_RELEASE}-{TARGETS[target][0]}-install_only_stripped.tar.gz"
    sums = get(PY_URL + "SHA256SUMS", CACHE / f"SHA256SUMS-{PY_RELEASE}").read_text()
    path = get(PY_URL + name.replace("+", "%2B"), CACHE / name)
    want = next(line.split()[0] for line in sums.splitlines() if line.endswith(name))
    if hashlib.sha256(path.read_bytes()).hexdigest() != want:
        sys.exit(f"{name} has the wrong checksum")
    with tarfile.open(path) as t:
        t.extractall(to, filter="tar")
    lib = to / "python" / ("Lib" if target == "windows" else "lib/python3.12")
    for n in DROP:
        p = lib / n
        shutil.rmtree(p) if p.is_dir() else p.unlink(missing_ok=True)
    for p in [*lib.parent.glob("tcl*"), *lib.parent.glob("tk*"), *lib.parent.glob("itcl*"), *lib.parent.glob("thread*"), *(to / "python" / "tcl",)]:
        if p.is_dir():
            shutil.rmtree(p)
    for old in (lib / "site-packages").iterdir():
        shutil.rmtree(old) if old.is_dir() else old.unlink()
    return lib


def bundle(target, to):
    """python/ with every library, and app/ with Unclash."""
    lib = python(target, to)
    subprocess.run([tool("uv"), "pip", "install", "--quiet", "--target", lib / "site-packages", "--python-version", "3.12", "--python-platform", TARGETS[target][1],
                    "--only-binary", ":all:", "--require-hashes", "--no-compile", "-r", ROOT / ("requirements-mac-intel.lock" if target == "mac-intel" else "requirements.lock")], check=True)
    for p in list((lib / "site-packages").rglob("tests")) + list((lib / "site-packages").rglob("__pycache__")):
        shutil.rmtree(p, ignore_errors=True)
    shutil.rmtree(lib / "site-packages" / "bin", ignore_errors=True)
    app = to / "app"
    shutil.copytree(ROOT / "unclash", app / "unclash", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copytree(ROOT / "web" / "dist", app / "web" / "dist")
    shutil.copytree(ROOT / "web" / "public", app / "web" / "public")
    shutil.copy(HERE / "start.pyw", app)
    for n in ("LICENSE", "NOTICE"):
        shutil.copy(ROOT / n, app)
    (app / "THIRD-PARTY.txt").write_text(licences(lib), encoding="utf-8")
    # Prepared files start faster. The app never writes into its own folder: that would break the Mac signature.
    if sys.version_info[:2] != (3, 12):
        sys.exit("Use Python 3.12 to build, the same as in the packages")
    subprocess.run([sys.executable, "-m", "compileall", "-q", "-j", "4", "--invalidation-mode", "unchecked-hash", lib, app], stdout=subprocess.DEVNULL)
    return to


def licences(lib):
    """The licence text of everything inside the package."""
    out = ["Unclash contains the software below. Each part has its own licence.\n"]

    def add(name, version, kind, files):
        out.append(f"\n{'=' * 78}\n{name} {version}   {kind}\n{'=' * 78}\n")
        out.extend(f.read_text(encoding="utf-8", errors="replace") for f in files)
    add("Python", PY, "PSF-2.0 (from python-build-standalone)", [p for p in (lib / "LICENSE.txt", lib.parent / "LICENSE.txt") if p.exists()][:1])
    for d in sorted((lib / "site-packages").glob("*.dist-info"), key=lambda p: p.name.lower()):
        meta = (d / "METADATA").read_text(encoding="utf-8", errors="replace").split("\n\n")[0]
        field = lambda k: next(iter(re.findall(rf"^{k}: (.+)$", meta, re.M)), "")
        add(field("Name"), field("Version"), field("License-Expression") or "; ".join(x.split(" :: ")[-1] for x in re.findall(r"^Classifier: (License .+)$", meta, re.M)) or field("License")[:60],
            sorted(f for f in d.rglob("*") if f.is_file() and re.match(r"(?i)(licen[sc]e|copying|notice)", f.name)))
    lock = json.loads((ROOT / "web" / "package-lock.json").read_text())["packages"]
    for path, info in sorted(lock.items()):
        folder = ROOT / "web" / path
        if path and not info.get("dev") and not info.get("devOptional") and folder.exists():
            add(path.split("node_modules/")[-1], info["version"], info.get("license", ""), sorted(f for f in folder.iterdir() if f.is_file() and re.match(r"(?i)(licen[sc]e|copying|notice)", f.name)))
    return "\n".join(out)


def linux(b):
    work = b.parent / "deb"
    shutil.copytree(b, work / "opt" / "unclash", symlinks=True)
    (work / "opt/unclash/unclash").write_text('#!/bin/sh\nhere=$(dirname "$(readlink -f "$0")")\nexec "$here/python/bin/python3" -s "$here/app/start.pyw" "$@"\n')
    (work / "opt/unclash/unclash").chmod(0o755)
    name = f"Unclash-{VERSION}-linux-x64"
    shutil.move(work / "opt" / "unclash", work / "opt" / "Unclash")  # the plain folder, for other kinds of Linux
    with tarfile.open(OUT / f"{name}.tar.gz", "w:gz", compresslevel=6) as t:
        t.add(work / "opt" / "Unclash", "Unclash", filter=lambda i: i.replace(uid=0, gid=0, uname="root", gname="root", deep=False))
    shutil.move(work / "opt" / "Unclash", work / "opt" / "unclash")
    for p, text in {"usr/share/applications/unclash.desktop": (HERE / "unclash.desktop").read_text(), "DEBIAN/control": (HERE / "deb-control").read_text().replace("@VERSION@", VERSION)}.items():
        (work / p).parent.mkdir(parents=True, exist_ok=True)
        (work / p).write_text(text)
    for size, src in (("512x512", "assets/icon-512.png"), ("scalable", "logos/unclash/favicon.svg")):
        d = work / f"usr/share/icons/hicolor/{size}/apps"
        d.mkdir(parents=True)
        shutil.copy(ROOT / "web/public" / src, d / f"unclash{Path(src).suffix}")
    (work / "usr/bin").mkdir(parents=True)
    (work / "usr/bin/unclash").symlink_to("/opt/unclash/unclash")
    for p in work.rglob("*"):  # the same rights whatever this computer uses
        if not p.is_symlink():
            p.chmod(0o755 if p.is_dir() or p.stat().st_mode & 0o100 else 0o644)
    subprocess.run([tool("dpkg-deb"), "--root-owner-group", "-Zxz", "-z3", "--build", work, OUT / f"{name}.deb"], check=True, stdout=subprocess.DEVNULL)


def windows(b):
    shutil.copy(HERE / "unclash.ico", b / "app")
    subprocess.run([tool("makensis"), "-V2", f"-DVERSION={VERSION}", f"-DSOURCE={b}", f"-DOUT={OUT / f'Unclash-{VERSION}-windows-x64-setup.exe'}", HERE / "windows.nsi"], check=True)


def mac(b, kind):
    app = b.parent / "Unclash.app"
    c = app / "Contents"
    (c / "MacOS").mkdir(parents=True)
    (c / "Resources").mkdir()
    shutil.move(b / "python", c / "Resources" / "python")
    shutil.move(b / "app", c / "Resources" / "app")
    shutil.copy(HERE / "unclash.icns", c / "Resources")
    (c / "Info.plist").write_text((HERE / "Info.plist").read_text().replace("@VERSION@", VERSION))
    cpu = "aarch64" if kind.endswith("silicon") else "x86_64"
    subprocess.run([*os.environ.get("ZIG", "zig").split(), "cc", "-target", f"{cpu}-macos.12.0", "-Os", "-o", c / "MacOS" / "Unclash", HERE / "launcher.c"], check=True)
    subprocess.run([tool("rcodesign"), "sign", app], check=True, stdout=subprocess.DEVNULL)  # "ad hoc": no account, but complete
    out = OUT / f"Unclash-{VERSION}-{kind}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for p in sorted(app.rglob("*")):
            i = zipfile.ZipInfo(str(p.relative_to(app.parent)) + ("/" if p.is_dir() and not p.is_symlink() else ""), (2026, 1, 1, 0, 0, 0))
            i.create_system, i.external_attr, i.compress_type = 3, p.lstat().st_mode << 16, zipfile.ZIP_DEFLATED
            z.writestr(i, os.readlink(p) if p.is_symlink() else b"" if p.is_dir() else p.read_bytes())


def main():
    names = sys.argv[1:] or list(TARGETS)
    OUT.mkdir(parents=True, exist_ok=True)
    for n in names:
        work = ROOT / "build" / n
        shutil.rmtree(work, ignore_errors=True)
        b = bundle(n, work / "bundle")
        linux(b) if n == "linux" else windows(b) if n == "windows" else mac(b, "mac-apple-silicon" if n == "mac-arm" else "mac-intel")
        print("done", n)


if __name__ == "__main__":
    main()
