"""The example project: the hospital, from files that are here already or from a download."""
import hashlib
import urllib.request

from . import config
from .intake import NotUsable
from .project import Project

DEMO = config.WORK / "hospital"


def fetch(say=print, stopped=lambda: False):
    """Download the seven files, once. Each file must have the known checksum."""
    config.MODELS.mkdir(parents=True, exist_ok=True)
    got = 0
    for name, sha in config.EXAMPLE["sha"].items():
        path = config.MODELS / name
        if path.exists():
            got += path.stat().st_size
            continue
        h, part = hashlib.sha256(), path.with_suffix(".part")
        try:
            with urllib.request.urlopen(config.EXAMPLE["url"] + name, timeout=30) as r, open(part, "wb") as f:
                while b := r.read(1 << 18):
                    if stopped():
                        return False
                    f.write(b)
                    h.update(b)
                    got += len(b)
                    say(f"Getting the example: {got // 1_000_000} of {config.EXAMPLE['mb']} MB")
        except OSError as e:
            raise NotUsable("The example could not be downloaded. Check the internet connection and try again.") from e
        if h.hexdigest() != sha:
            part.unlink()
            raise NotUsable("The example arrived damaged. Try again.")
        part.replace(path)
    return True


def create(folder=DEMO):
    return Project.create(folder, config.PROJECT, {t: config.MODELS / d["file"] for t, d in config.TRADES.items()})


def main():
    fetch()
    p = Project(DEMO) if (DEMO / "project.json").exists() else create()
    p.convert_all(print)
    p.run(say=print)
    return p


if __name__ == "__main__":
    main()
