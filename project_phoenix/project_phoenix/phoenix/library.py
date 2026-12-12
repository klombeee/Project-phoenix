"""Game library and saved settings. Pure logic - no GUI imports, so it's testable."""
import copy
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .rom import Rom

CONFIG_PATH = Path.home() / ".project_phoenix" / "config.json"
DEFAULTS = {"roms": [], "folders": [], "hidden": [], "recent": [],
            "scale": 2, "speed": 20000, "last_dir": ""}

# "instructions per frame" presets: more = more game progress per frame, but lower FPS
SPEEDS = [("Light", 5000), ("Normal", 20000), ("Heavy", 50000), ("Max", 100000)]


def _key(path):
    return os.path.normcase(os.path.abspath(path))


class Config:
    def __init__(self, path=CONFIG_PATH):
        self.path = Path(path)
        self.data = copy.deepcopy(DEFAULTS)
        self.load()

    def load(self):
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if isinstance(loaded, dict):
            for k, default in DEFAULTS.items():
                if k in loaded and type(loaded[k]) is type(default):
                    self.data[k] = loaded[k]

    def save(self):
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, indent=2), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError:
            pass  # settings are a convenience; never crash over them

    def __getitem__(self, k):
        return self.data[k]

    def __setitem__(self, k, v):
        self.data[k] = v


@dataclass
class RomEntry:
    path: str
    title: str
    gamecode: str = ""
    maker: str = ""
    size: int = 0
    arm9_entry: int = 0
    arm7_entry: int = 0
    error: Optional[str] = None


def inspect(path) -> RomEntry:
    name = os.path.splitext(os.path.basename(path))[0]
    try:
        h, size = Rom.peek(path)
    except (OSError, ValueError) as e:
        return RomEntry(path, name, error=str(e))
    return RomEntry(path, h.title or name, h.gamecode, h.makercode, size, h.arm9_entry, h.arm7_entry)


def find_roms(folder, max_depth=2, limit=500):
    found, base_depth = [], os.path.abspath(folder).count(os.sep)
    for root, dirs, files in os.walk(folder):
        if os.path.abspath(root).count(os.sep) - base_depth >= max_depth:
            dirs[:] = []
        for f in files:
            if f.lower().endswith(".nds"):
                found.append(os.path.join(root, f))
                if len(found) >= limit:
                    return found
    return found


class Library:
    def __init__(self, config: Config, base_dirs=()):
        self.cfg = config
        self.base_dirs = list(base_dirs)
        self._cache = {}  # (path, mtime) -> RomEntry

    def _inspect_cached(self, path):
        try:
            k = (path, os.path.getmtime(path))
        except OSError:
            return None
        if k not in self._cache:
            self._cache[k] = inspect(path)
        return self._cache[k]

    def entries(self):
        """All known, valid games sorted by title."""
        paths, seen = [], set()
        def add(p):
            if _key(p) not in seen and _key(p) not in {_key(h) for h in self.cfg["hidden"]}:
                seen.add(_key(p))
                paths.append(p)
        for p in self.cfg["roms"]:
            add(p)
        for d in self.cfg["folders"]:
            for p in find_roms(d):
                add(p)
        for d in self.base_dirs:
            for p in find_roms(d, max_depth=1):
                add(p)
        out = [e for e in (self._inspect_cached(p) for p in paths) if e and not e.error]
        return sorted(out, key=lambda e: e.title.lower())

    def add_rom(self, path) -> RomEntry:
        path = os.path.abspath(path)
        entry = inspect(path)
        if entry.error:
            raise ValueError(entry.error)
        if _key(path) not in {_key(p) for p in self.cfg["roms"]}:
            self.cfg["roms"].append(path)
        self.cfg["hidden"] = [h for h in self.cfg["hidden"] if _key(h) != _key(path)]
        self.cfg["last_dir"] = os.path.dirname(path)
        self.touch_recent(path)
        return entry

    def add_folder(self, folder) -> int:
        folder = os.path.abspath(folder)
        if _key(folder) not in {_key(f) for f in self.cfg["folders"]}:
            self.cfg["folders"].append(folder)
        roms = {_key(p) for p in find_roms(folder)}
        self.cfg["hidden"] = [h for h in self.cfg["hidden"] if _key(h) not in roms]
        self.cfg["last_dir"] = folder
        self.cfg.save()
        return len(roms)

    def remove(self, path):
        self.cfg["roms"] = [p for p in self.cfg["roms"] if _key(p) != _key(path)]
        if _key(path) not in {_key(h) for h in self.cfg["hidden"]}:
            self.cfg["hidden"].append(path)
        self.cfg.save()

    def touch_recent(self, path):
        rec = [p for p in self.cfg["recent"] if _key(p) != _key(path)]
        self.cfg["recent"] = ([path] + rec)[:10]
        self.cfg.save()
