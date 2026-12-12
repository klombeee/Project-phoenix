"""Animation + drawing helpers for the Phoenix launcher (tkinter, standard library only).

Why this exists: stock ttk widgets can't animate and draw jagged corners. Here everything
is drawn on one Canvas, shapes are pre-rendered as anti-aliased RGBA images (PNG built in
pure Python), and every moving value is a `Smooth` that eases toward a target using
frame-rate independent exponential smoothing. The animation loop only runs while
something is actually moving, so the idle launcher uses ~0% CPU.
"""
import base64
import colorsys
import functools
import math
import struct
import time
import zlib
import tkinter as tk
from tkinter import font as tkfont

# ------------------------------------------------------------------ palette
BG, SURF, SURF_H, SURF_SEL = "#0b0c10", "#13151c", "#1b1e29", "#2b1f19"
PANEL, BORDER, BORDER_H = "#10121a", "#252836", "#3a3e52"
FG, MUTED, DIM = "#eef0f6", "#9296aa", "#5d6176"
ACCENT, ACCENT2, ERR = "#ff8a1f", "#ff4d2e", "#ff6b6b"
DARK, CURTAIN = "#1a0e05", "#050608"


# ------------------------------------------------------------------- colors
@functools.lru_cache(maxsize=1024)
def hex2rgb(c):
    c = c.lstrip("#")
    return int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16)


@functools.lru_cache(maxsize=16384)
def _mix(c1, c2, q):
    a, b, t = hex2rgb(c1), hex2rgb(c2), q / 64
    return "#%02x%02x%02x" % tuple(int(a[i] + (b[i] - a[i]) * t + 0.5) for i in range(3))


def mix(c1, c2, t):
    """Blend two #rrggbb colors; t=0 -> c1, t=1 -> c2 (quantised to 64 steps, cached)."""
    return _mix(c1, c2, max(0, min(64, int(t * 64 + 0.5))))


def palette(key):
    """Two stable, good-looking colors for a game (from its game code / title)."""
    h = (zlib.crc32(key.encode("utf-8", "replace")) % 360) / 360
    out = []
    for hue, s, v in ((h, 0.62, 0.86), ((h + 0.11) % 1, 0.78, 0.38)):
        r, g, b = colorsys.hsv_to_rgb(hue, s, v)
        out.append("#%02x%02x%02x" % (int(r * 255), int(g * 255), int(b * 255)))
    return tuple(out)


# ------------------------------------------------------------------- easing
def out_cubic(t):
    return 1 - (1 - t) ** 3


def in_out_cubic(t):
    return 4 * t * t * t if t < 0.5 else 1 - (-2 * t + 2) ** 3 / 2


# ------------------------------------------------------------ animation core
class Smooth:
    """A number that glides to its target. `k` = speed (higher = snappier)."""
    __slots__ = ("v", "t", "k", "eps")

    def __init__(self, v=0.0, k=14.0, eps=0.004):
        self.v = self.t = float(v)
        self.k, self.eps = k, eps

    def to(self, t):
        self.t = float(t)

    def snap(self, v):
        self.v = self.t = float(v)

    def step(self, dt):
        """Advance; returns True if the value changed."""
        d = self.t - self.v
        if d == 0:
            return False
        if abs(d) < self.eps:
            self.v = self.t
            return True
        self.v += d * (1 - math.exp(-self.k * dt))
        return True

    @property
    def moving(self):
        return self.v != self.t


class Animator:
    """Runs `step(dt) -> still_busy` ~60x/s, but only while busy. Also runs timed tweens."""

    def __init__(self, widget, step):
        self.w, self._step = widget, step
        self._job = None
        self._last = 0.0
        self._tweens = []

    def kick(self):
        if self._job is None:
            self._last = time.perf_counter()
            self._job = self.w.after(1, self._loop)

    def tween(self, dur, fn, ease=in_out_cubic, done=None):
        """Call fn(eased_progress 0..1) every frame for `dur` seconds."""
        self._tweens.append([time.perf_counter(), dur, fn, ease, done])
        self.kick()

    def cancel_tweens(self):
        self._tweens.clear()

    def _loop(self):
        self._job = None
        t0 = time.perf_counter()
        dt = min(0.05, max(0.001, t0 - self._last))
        self._last = t0
        busy = bool(self._step(dt))
        if self._tweens:
            finished = []
            for tw in list(self._tweens):
                start, dur, fn, ease, done = tw
                p = min(1.0, (t0 - start) / dur) if dur > 0 else 1.0
                fn(ease(p))
                if p >= 1.0:
                    finished.append(tw)
            if finished:
                self._tweens = [tw for tw in self._tweens if not any(tw is f for f in finished)]
                for tw in finished:
                    if tw[4]:
                        tw[4]()  # may start new tweens
            busy = busy or bool(self._tweens)
        if busy:
            work = int((time.perf_counter() - t0) * 1000)
            self._job = self.w.after(max(1, 13 - work), self._loop)


# -------------------------------------------------------------------- fonts
class Fonts:
    FAMILIES = ("Segoe UI Variable Display", "Segoe UI", "SF Pro Display", "Helvetica Neue",
                "Inter", "Ubuntu", "Cantarell", "DejaVu Sans")

    def __init__(self, widget, k):
        have = set(tkfont.families(widget))
        fam = next((f for f in self.FAMILIES if f in have), None) or \
            tkfont.nametofont("TkDefaultFont").actual("family")

        def mk(px, bold=False):
            return tkfont.Font(root=widget, family=fam, size=-max(1, int(round(px * k))),
                               weight="bold" if bold else "normal")
        self.logo, self.h1, self.glyph = mk(17, True), mk(19, True), mk(24, True)
        self.big_glyph = mk(34, True)
        self.ctitle, self.csub = mk(14, True), mk(11)
        self.body, self.small, self.cap = mk(12), mk(11), mk(10, True)
        self.btn, self.tab, self.val = mk(12, True), mk(13, True), mk(13, True)
        self.empty_h, self.play = mk(18, True), mk(13, True)


def fit(font, text, maxw):
    """Shorten `text` with an ellipsis so it fits in `maxw` pixels."""
    if maxw <= 0 or font.measure(text) <= maxw:
        return text
    lo, hi = 0, len(text)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if font.measure(text[:mid].rstrip() + "…") <= maxw:
            lo = mid
        else:
            hi = mid - 1
    return text[:lo].rstrip() + "…"


# ------------------------------------------------- anti-aliased image drawing
def _png(w, h, rows):
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + \
            struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = b"".join(b"\0" + r for r in rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 1)) + chunk(b"IEND", b""))


def photo(w, h, rows):
    return tk.PhotoImage(data=base64.b64encode(_png(w, h, rows)), format="png")


def _edge(x, y, w, h, r, bw):
    """Coverage of a rounded rect at a point: (outer 0..1, inner 0..1) via signed distance."""
    qx = abs(x - w / 2) - (w / 2 - r)
    qy = abs(y - h / 2) - (h / 2 - r)
    d = math.hypot(max(qx, 0.0), max(qy, 0.0)) + min(max(qx, qy), 0.0) - r
    outer = min(1.0, max(0.0, 0.5 - d))
    inner = min(1.0, max(0.0, 0.5 - d - bw)) if bw else 1.0
    return outer, inner


@functools.lru_cache(maxsize=1024)
def rrect(w, h, r, top, bot=None, border=None, bw=0.0, top_only=False):
    """Anti-aliased rounded rectangle (optional vertical gradient + border) as a PhotoImage."""
    w, h = max(2, int(w)), max(2, int(h))
    bot = bot or top
    ta, ba = hex2rgb(top), hex2rgb(bot)
    bc = hex2rgb(border) if border else None
    r = min(r, w / 2, (h if top_only else h / 2))
    sdf_h = h * 2 if top_only else h  # top_only: evaluate the top half of a taller shape
    E = min(int(math.ceil(r)) + 2, w // 2)
    rows = []
    for y in range(h):
        f = y / (h - 1) if h > 1 else 0.0
        fill = [ta[i] + (ba[i] - ta[i]) * f for i in range(3)]

        def px(x, y=y, fill=fill):
            outer, inner = _edge(x, y + 0.5, w, sdf_h, r, bw)
            if bc is not None:
                col = [bc[i] + (fill[i] - bc[i]) * inner for i in range(3)]
            else:
                col = fill
            return bytes((int(col[0] + .5), int(col[1] + .5), int(col[2] + .5), int(outer * 255 + .5)))
        left = [px(x + 0.5) for x in range(E)]
        rows.append(b"".join(left) + px(w / 2) * (w - 2 * E) + b"".join(reversed(left)))
    return photo(w, h, rows)


@functools.lru_cache(maxsize=1024)
def cover(size, r, c1, c2):
    """Rounded square with a diagonal two-color gradient (game cover placeholder)."""
    a, b = hex2rgb(c1), hex2rgb(c2)
    n = 2 * size
    tab = [bytes(int(a[i] + (b[i] - a[i]) * (s / n)) for i in range(3)) for s in range(n + 1)]
    rows = []
    for y in range(size):
        row = bytearray()
        for x in range(size):
            al = 255
            if (x < r or x >= size - r) and (y < r or y >= size - r):
                al = int(_edge(x + .5, y + .5, size, size, r, 0)[0] * 255 + .5)
            row += tab[x + y] + bytes((al,))
        rows.append(bytes(row))
    return photo(size, size, rows)


@functools.lru_cache(maxsize=256)
def hero(w, h, r, c1, c2, bg):
    """Panel banner: color gradient that melts into the panel color at the bottom."""
    a, b, bgc = hex2rgb(c1), hex2rgb(c2), hex2rgb(bg)
    span = w + h // 2
    gr = [bytes(int(a[i] + (b[i] - a[i]) * (x / span)) for x in range(span)) for i in range(3)]
    tables = {}
    E = min(int(math.ceil(r)) + 2, w // 2)
    rows = []
    for y in range(h):
        p = max(0.0, (y / h - 0.18) / 0.82)
        q = int((p * p * (3 - 2 * p)) * 32)  # smoothstep, 33 levels
        if q not in tables:
            f = q / 32
            tables[q] = [bytes(int(v * (1 - f) + bgc[i] * f + .5) for v in range(256)) for i in range(3)]
        t = tables[q]
        off = int(y * 0.5)
        row = bytearray(w * 4)
        for i in range(3):
            row[i::4] = gr[i][off:off + w].translate(t[i])
        al = bytearray(b"\xff" * w)
        if y < E:
            for x in range(E):
                v = int(_edge(x + .5, y + .5, w, h * 2, r, 0)[0] * 255 + .5)
                al[x] = al[w - 1 - x] = v
        row[3::4] = bytes(al)
        rows.append(bytes(row))
    return photo(w, h, rows)


@functools.lru_cache(maxsize=32)
def fade(n, color, top):
    """1 x n strip: solid `color` fading to transparent (stretched across a list's width)."""
    c = hex2rgb(color)
    rows = []
    for y in range(n):
        f = 1 - y / (n - 1)
        a = int((f * f) * 255) if top else int(((1 - f) ** 2) * 255)
        rows.append(bytes(c) + bytes((a,)))
    return photo(1, n, rows)
