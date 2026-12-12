"""Animated "Welcome to Phoenix" intro for the launcher (tkinter canvas, standard library only).

A borderless window the size of the launcher: a fiery vignette with flames licking in from
the edges, the logo badge pops in, a flame-phoenix unfolds its wings behind it, then the
title rises. The launcher itself is built *while* the intro plays, so the game library is
already scanning when it ends. Click or press any key to skip.
"""
import math
import random
import time
import tkinter as tk
from tkinter import font as tkfont

from . import __version__
from . import ui_kit as K

W, H = 1120, 740         # design size in 96-dpi pixels (same as the launcher window)
BADGE = 118              # logo badge size in design pixels
EXIT_AT = 4.4            # seconds of animation before the fade-out starts
FADE_IN, FADE_OUT = 0.5, 0.55
N_EMBERS = 150
SCALES = [0.1 + i * 0.065 for i in range(17)]    # pre-rendered badge sizes (0.1 .. 1.14)

CORE = "#1b0505"                                  # colour of the dark middle of the screen
RAMP = [(0.00, (255, 238, 170)), (0.03, (255, 176, 48)), (0.09, (255, 96, 22)), (0.20, (220, 40, 14)),
        (0.40, (118, 16, 10)), (0.70, (48, 8, 8)), (1.00, (27, 5, 5))]

# phoenix feathers: (open angle, length, curl) for the right wing; the left one is mirrored
N_WING = 9
OPEN_ANG = [58 - i * 90 / (N_WING - 1) for i in range(N_WING)]
FOLD_ANG = [-72 - i * 3 for i in range(N_WING)]
WING_LEN = [0.62, 0.78, 0.92, 1.0, 0.98, 0.9, 0.78, 0.64, 0.5]
WING_BEND = [0.22, 0.20, 0.18, 0.15, 0.12, 0.09, 0.06, 0.04, 0.02]
# layers, back to front: (length factor, width factor)
LAYERS = [(1.0, 1.0), (0.88, 0.68), (0.72, 0.38)]
FLAME = [("#b3160c", "#ea3410"), ("#ff5a14", "#ff9028"), ("#ffc23a", "#fff1a8")]

# white flame glyph inside the badge (unit coordinates, y down)
GLYPH = [(0.10, -1.0), (0.30, -0.62), (0.55, -0.28), (0.66, 0.18), (0.50, 0.65), (0.0, 0.95),
         (-0.50, 0.65), (-0.66, 0.20), (-0.55, -0.20), (-0.34, -0.05), (-0.25, -0.40), (-0.05, -0.72)]
GLYPH_IN = [(0.0, -0.10), (0.22, 0.20), (0.30, 0.52), (0.0, 0.76), (-0.30, 0.52), (-0.22, 0.20)]


# --------------------------------------------------------------------- helpers
def _out_back(t):
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


def _span(t, a, b):
    """0..1 progress of t inside [a, b]."""
    return 0.0 if t <= a else 1.0 if t >= b else (t - a) / (b - a)


def _lerp(a, b, t):
    return a + (b - a) * t


_PROFILE = (0.0, 0.1, 0.22, 0.36, 0.52, 0.68, 0.84, 1.0)


def _blade(bx, by, ang, length, width, bend):
    """Flat [x, y, ...] polygon of a tapered, curling flame feather (ang in radians, y up)."""
    ux, uy = math.cos(ang), math.sin(ang)
    nx, ny = -uy, ux
    left, right = [], []
    for s in _PROFILE:
        hw = 0.5 * width * math.sin(math.pi * s ** 0.7)
        along, off = s * length, bend * s * s
        x = bx + ux * along + nx * off
        y = by - (uy * along + ny * off)
        left.append((x + nx * hw, y - ny * hw))
        right.append((x - nx * hw, y + ny * hw))
    flat = []
    for x, y in left + right[-2:0:-1]:
        flat += (x, y)
    return flat


def _tongue(x, hw, ht, sway, edge, d):
    """Flame tongue growing from a screen edge (d=-1: bottom edge, +1: top edge)."""
    return [x - hw, edge - d * 8, x - hw * 0.55, edge + d * ht * 0.5, x + sway, edge + d * ht,
            x + hw * 0.55, edge + d * ht * 0.5, x + hw, edge - d * 8]


def _vignette(w, h, f=4):
    """Dark red screen with a glowing, uneven orange/yellow rim (rendered at 1/f size, then zoomed)."""
    cw, ch = -(-w // f), -(-h // f)
    lut = []
    for i in range(256):
        e = i / 255
        for (a, ca), (b, cb) in zip(RAMP, RAMP[1:]):
            if e <= b:
                u = (e - a) / (b - a)
                lut.append(bytes([int(ca[j] + (cb[j] - ca[j]) * u) for j in range(3)] + [255]))
                break
    emax = 0.42 * min(w, h)
    sc = 255 / emax
    dxs = [min(x, cw - 1 - x) * f + f / 2 for x in range(cw)]
    dys = [min(y, ch - 1 - y) * f + f / 2 for y in range(ch)]
    amp = 0.022 * min(w, h)
    wx = [amp * (math.sin(x * f * 0.05 + 1.7) + math.sin(x * f * 0.021 + 0.4)) for x in range(cw)]
    wy = [amp * (math.sin(y * f * 0.047 + 2.2) + math.sin(y * f * 0.019 + 5.1)) for y in range(ch)]
    hyp = math.hypot
    rows = []
    for y in range(ch):
        dy, wyy = dys[y], wy[y]
        row = []
        for x in range(cw):
            a = dxs[x] + wyy
            b = dy + wx[x]
            if a < 0.5:
                a = 0.5
            if b < 0.5:
                b = 0.5
            i = int(a * b / hyp(a, b) * sc)
            row.append(lut[i if i < 255 else 255])
        rows.append(b"".join(row))
    return K.photo(cw, ch, rows).zoom(f, f)


# ----------------------------------------------------------------------- intro
class Intro:
    """Shows the splash on top of the (hidden) root window.

    build()  is called once, a moment after the first frames are on screen;
    shown()  is called when the root window should appear (the splash then fades away over it).
    """

    def __init__(self, root, build, shown):
        self.root, self.build, self.shown = root, build, shown
        self.t = 0.0
        self.built = False
        self.exiting = False
        self.exit_t = 0.0
        self.closed = False
        self._shown_called = False
        self._burst = False
        self._acc = 0.0
        self._job = None

        k = max(1.0, root.winfo_fpixels("1i") / 96.0)
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        w, h = int(W * k), int(H * k)
        shrink = min(1.0, sw * 0.96 / w, sh * 0.92 / h)   # small screens
        w, h = int(w * shrink), int(h * shrink)
        self.w, self.h, self.s = w, h, w / W
        self.pos = ((sw - w) // 2, (sh - h) // 2)

        top = self.top = tk.Toplevel(root, bg=CORE)
        top.withdraw()
        top.overrideredirect(True)
        try:
            top.attributes("-topmost", True)
        except tk.TclError:
            pass
        top.geometry(f"{w}x{h}+{self.pos[0]}+{self.pos[1]}")
        self.cv = tk.Canvas(top, width=w, height=h, bg=CORE, highlightthickness=0, bd=0)
        self.cv.pack()
        self._build_scene()
        for ev in ("<Button-1>", "<Key>"):
            top.bind(ev, self._skip)
        self._alpha(0.0)
        top.update_idletasks()
        top.deiconify()
        try:
            top.focus_force()
        except tk.TclError:
            pass
        self._last = time.perf_counter()
        self._job = top.after(16, self._tick)

    # ------------------------------------------------------------------ scene
    def _build_scene(self):
        s, cv, w, h = self.s, self.cv, self.w, self.h
        self.cx, self.cy = w / 2, h * 0.36
        self.bs = BADGE * s

        self.vig = _vignette(w, h)
        cv.create_image(0, 0, image=self.vig, anchor="nw")

        # flame tongues licking in from the bottom and top edges
        rnd = random.Random(7)
        self.tongues = []
        for edge, d, lo, hi, m in ((h, -1, 0.12, 0.22, 17), (0, 1, 0.06, 0.12, 15)):
            for i in range(m):
                self.tongues.append({"x": (i + 0.5) * w / m + rnd.uniform(-0.2, 0.2) * w / m,
                                     "hw": w / m * rnd.uniform(0.7, 1.0), "ht": h * rnd.uniform(lo, hi),
                                     "ph": rnd.uniform(0, 6.28), "sp": rnd.uniform(1.6, 3.2),
                                     "edge": edge, "d": d, "id": [], })
        for layer in range(2):
            for tg in self.tongues:
                tg["id"].append(cv.create_polygon(0, 0, 0, 0, 0, 0, fill=CORE, outline="", smooth=True))

        # glow behind the badge
        self.rings = [cv.create_oval(0, 0, 0, 0, fill="#260606", outline="") for _ in range(10)]

        # phoenix feathers: wings (both sides), head crest, tail
        bs = self.bs
        Lmax = 0.38 * w
        self.blades = []
        for i in range(N_WING):
            for mirror in (False, True):
                self.blades.append({"kind": "wing", "i": i, "mirror": mirror,
                                    "bx": 0.22 * bs, "by": (-0.06 + 0.012 * i) * bs,
                                    "open": math.radians(OPEN_ANG[i]), "fold": math.radians(FOLD_ANG[i]),
                                    "L": WING_LEN[i] * Lmax, "bend": WING_BEND[i], "delay": 0.95 + i * 0.035,
                                    "ph": random.uniform(0, 6.28)})
        for j, (a, L) in enumerate(((90, 0.30), (70, 0.22), (110, 0.22))):
            self.blades.append({"kind": "crest", "i": j, "mirror": False, "bx": 0.0, "by": -0.30 * bs,
                                "open": math.radians(a), "fold": math.radians(a), "L": L * Lmax,
                                "bend": (0.0, 0.14, -0.14)[j], "delay": 1.05 + j * 0.08,
                                "ph": random.uniform(0, 6.28)})
        for j, (a, L) in enumerate(((-90, 0.30), (-68, 0.23), (-112, 0.23))):
            self.blades.append({"kind": "tail", "i": j, "mirror": False, "bx": 0.0, "by": 0.30 * bs,
                                "open": math.radians(a), "fold": math.radians(a), "L": L * Lmax,
                                "bend": (0.0, -0.12, 0.12)[j], "delay": 1.2 + j * 0.08,
                                "ph": random.uniform(0, 6.28)})
        self.layer_ids = []
        for layer in range(3):
            self.layer_ids.append([cv.create_polygon(0, 0, 0, 0, 0, 0, fill=FLAME[layer][0], outline="",
                                                     smooth=True, state="hidden") for _ in self.blades])

        # embers
        self.embers = []
        for _ in range(N_EMBERS):
            self.embers.append({"id": cv.create_oval(0, 0, 0, 0, fill=CORE, outline="", state="hidden"),
                                "live": False, "x": 0.0, "y": 0.0, "vx": 0.0, "vy": 0.0, "dr": 0.0,
                                "life": 1.0, "left": 0.0, "size": 2.0, "ph": 0.0})

        # badge (pre-rendered at several sizes so it can "pop") + flame glyph
        self.badges = []
        for sc in SCALES:
            sz = max(6, int(round(bs * sc)))
            self.badges.append(K.rrect(sz, sz, max(2, int(sz * 0.27)), "#ff3f2e", "#ff9a3a", "#ffe6a8",
                                       max(1.0, 2 * s)))
        self.badge = cv.create_image(self.cx, self.cy, image=self.badges[0], state="hidden")
        self.glyph = cv.create_polygon([0] * 24, fill="#ffffff", outline="", smooth=True, state="hidden")
        self.glyph2 = cv.create_polygon([0] * 12, fill="#ff6a1f", outline="", smooth=True, state="hidden")

        # title
        fonts = K.Fonts(cv, s)
        have = set(tkfont.families(cv))
        fam = next((f for f in ("Arial Black", "Segoe UI Black", "Montserrat ExtraBold", "Impact") if f in have), None)
        weight = "normal"
        if fam is None:
            fam, weight = fonts.h1.actual("family"), "bold"
        self.f_title = tkfont.Font(root=cv, family=fam, size=-int(round(46 * s)), weight=weight)
        self.ty = h * 0.655
        self.ty2 = self.ty + 45 * s
        self.t_sh = [cv.create_text(self.cx + 2 * s, y + 3 * s, text=t, font=self.f_title, fill=CORE, state="hidden")
                     for t, y in (("WELCOME TO", self.ty), ("PHOENIX", self.ty2))]
        self.t_tx = [cv.create_text(self.cx, y, text=t, font=self.f_title, fill=CORE, state="hidden")
                     for t, y in (("WELCOME TO", self.ty), ("PHOENIX", self.ty2))]
        self.sub = cv.create_text(self.cx, self.ty2 + 52 * s, text=f"NINTENDO DS EMULATOR  ·  v{__version__}",
                                  font=fonts.cap, fill=CORE, state="hidden")

    # ------------------------------------------------------------------- loop
    def _tick(self):
        self._job = None
        if self.closed:
            return
        t0 = time.perf_counter()
        dt = min(0.05, max(0.001, t0 - self._last))   # a slow frame (e.g. the build) never skips ahead
        self._last = t0
        self.t += dt
        try:
            self._draw(dt)
        except tk.TclError:
            return self._finish()
        if not self.built and self.t > 0.1:           # first frames are on screen: build the launcher now
            self.built = True
            self.build()
            self._last = time.perf_counter()
        if self.exiting:
            self.exit_t += dt
            p = self.exit_t / FADE_OUT
            if p >= 1:
                return self._finish()
            self._alpha(1 - K.in_out_cubic(p))
        else:
            self._alpha(_span(self.t, 0.0, FADE_IN))
            if self.built and self.t >= EXIT_AT:
                self._begin_exit()
        work = int((time.perf_counter() - t0) * 1000)
        self._job = self.top.after(max(1, 15 - work), self._tick)

    def _draw(self, dt):
        t, cv, s, cx, cy, bs = self.t, self.cv, self.s, self.cx, self.cy, self.bs
        mix = K.mix
        g = K.out_cubic(_span(t, 0.0, 1.2))

        # edge flames
        for tg in self.tongues:
            fl = 0.55 + 0.45 * math.sin(t * tg["sp"] + tg["ph"])
            ht = tg["ht"] * g * (0.45 + 0.55 * fl)
            sway = math.sin(t * 2.1 + tg["ph"] * 2) * tg["hw"] * 0.35
            cv.coords(tg["id"][0], *_tongue(tg["x"], tg["hw"], ht, sway, tg["edge"], tg["d"]))
            cv.coords(tg["id"][1], *_tongue(tg["x"], tg["hw"] * 0.6, ht * 0.58, sway * 0.7, tg["edge"], tg["d"]))
            cv.itemconfigure(tg["id"][0], fill=mix("#a8160c", "#e0380f", fl))
            cv.itemconfigure(tg["id"][1], fill=mix("#ff6a1a", "#ffb030", fl))

        # glow behind the badge
        pulse = 1 + 0.04 * math.sin(t * 3.2)
        n = len(self.rings)
        for i, ring in enumerate(self.rings):
            r = (40 + i * 14) * s * pulse * (0.6 + 0.4 * g)
            a = g * 0.6 * (1 - i / n) ** 2
            cv.coords(ring, cx - r, cy - r, cx + r, cy + r)
            cv.itemconfigure(ring, fill=mix("#260606", "#ff5a14", a))

        # badge pop + gentle float
        by0 = cy + 3 * s * math.sin(t * 2.4) * _span(t, 1.2, 1.8)
        sp = 0.0
        if t >= 0.30:
            sp = max(SCALES[0], min(SCALES[-1], _out_back(_span(t, 0.30, 0.95))))
            idx = max(0, min(len(SCALES) - 1, int(round((sp - SCALES[0]) / (SCALES[1] - SCALES[0])))))
            cv.itemconfigure(self.badge, image=self.badges[idx], state="normal")
            cv.coords(self.badge, cx, by0)
            gs = bs * 0.34 * sp
            cv.coords(self.glyph, *[v for px, py in GLYPH for v in (cx + px * gs, by0 + py * gs)])
            cv.coords(self.glyph2, *[v for px, py in GLYPH_IN for v in (cx + px * gs, by0 + py * gs)])
            fl = 0.5 + 0.5 * math.sin(t * 7)
            cv.itemconfigure(self.glyph2, fill=mix("#ff5a1f", "#ff9a2a", fl))
            st = "normal" if _span(t, 0.45, 0.8) > 0 else "hidden"
            cv.itemconfigure(self.glyph, state=st)
            cv.itemconfigure(self.glyph2, state=st)

        # the phoenix: wings unfold, crest and tail flicker up
        ap = K.out_cubic(_span(t, 0.6, 1.1))
        for j, b in enumerate(self.blades):
            if ap <= 0:
                break
            ph = b["ph"]
            if b["kind"] == "wing":
                o = _out_back(_span(t, b["delay"], b["delay"] + 1.0))
                ang = _lerp(b["fold"], b["open"], o)
                length = b["L"] * (0.3 + 0.7 * min(max(o, 0.0), 1.08)) * ap
                if t > 2.3:   # slow flapping once open
                    ang += math.radians(4.5 * math.sin(t * 2.2 + b["i"] * 0.25) * min(1.0, (t - 2.3) / 0.6))
                bx, by = cx + b["bx"], by0 + b["by"]
            else:
                grow = K.out_cubic(_span(t, b["delay"], b["delay"] + 0.7))
                ang = b["open"] + 0.08 * math.sin(t * 4 + ph)
                length = b["L"] * grow * (1 + 0.08 * math.sin(t * 6 + ph))
                bx, by = cx + b["bx"], by0 + b["by"]
            if length < 2:
                continue
            width = 0.22 * length * (1 + 0.07 * math.sin(t * 8.3 + ph * 1.7))
            bend = b["bend"] * length * (1 + 0.25 * math.sin(t * 6 + ph))
            for layer, (lf, wf) in enumerate(LAYERS):
                pid = self.layer_ids[layer][j]
                pts = _blade(bx, by, ang, length * lf, width * wf, bend * lf)
                if b["mirror"]:
                    pts[0::2] = [2 * cx - x for x in pts[0::2]]
                cv.coords(pid, *pts)
                c0, c1 = FLAME[layer]
                cv.itemconfigure(pid, fill=mix(c0, c1, 0.5 + 0.5 * math.sin(t * 4 + ph + layer)), state="normal")

        # embers
        if t > 1.3 and not self._burst:
            self._burst = True
            for _ in range(46):
                self._spawn("burst")
        self._acc += 105 * g * (0.35 if self.exiting else 1.0) * dt
        while self._acc >= 1:
            self._acc -= 1
            self._spawn("bottom" if random.random() < 0.6 else "wing")
        for e in self.embers:
            if not e["live"]:
                continue
            e["left"] -= dt
            if e["left"] <= 0:
                e["live"] = False
                cv.itemconfigure(e["id"], state="hidden")
                continue
            e["x"] += (e["vx"] + math.sin(t * 3 + e["ph"]) * 14 * s) * dt
            e["y"] += e["vy"] * dt
            e["vx"] *= 1 - e["dr"] * dt
            f = 1 - e["left"] / e["life"]
            col = mix(mix("#ffd24a", "#ff5a1a", min(1.0, f * 1.5)), "#2a0707", f ** 1.3)
            r = e["size"] * (1 - 0.6 * f)
            cv.coords(e["id"], e["x"] - r, e["y"] - r, e["x"] + r, e["y"] + r)
            cv.itemconfigure(e["id"], fill=col)

        # title
        for i, (sh, tx) in enumerate(zip(self.t_sh, self.t_tx)):
            p = K.out_cubic(_span(t, 1.55 + i * 0.28, 2.15 + i * 0.28))
            if p <= 0:
                continue
            rise = (1 - p) * 20 * s
            y = (self.ty, self.ty2)[i] + rise
            cv.coords(tx, cx, y)
            cv.coords(sh, cx + 2 * s, y + 3 * s)
            cv.itemconfigure(tx, fill=mix(CORE, "#ffffff", p), state="normal")
            cv.itemconfigure(sh, fill=mix(CORE, "#150303", p), state="normal")
        a = K.out_cubic(_span(t, 2.5, 3.1))
        if a > 0:
            cv.itemconfigure(self.sub, fill=mix(CORE, "#ffb48a", a), state="normal")

    def _spawn(self, kind):
        e = next((e for e in self.embers if not e["live"]), None)
        if e is None:
            return
        s, w, h, cx, cy = self.s, self.w, self.h, self.cx, self.cy
        e["live"], e["dr"] = True, 0.0
        if kind == "bottom":
            e["x"], e["y"] = random.uniform(0, w), h + 4
            e["vx"], e["vy"] = random.gauss(0, 10) * s, -random.uniform(70, 190) * s
            e["life"] = random.uniform(1.6, 3.2)
        elif kind == "wing":
            e["x"] = cx + random.choice((-1, 1)) * random.uniform(0.12, 0.42) * w
            e["y"] = cy + random.uniform(-0.12, 0.14) * h
            e["vx"], e["vy"] = random.gauss(0, 14) * s, -random.uniform(30, 100) * s
            e["life"] = random.uniform(1.2, 2.4)
        else:  # burst of sparks when the wings open
            e["x"], e["y"] = cx + random.choice((-1, 1)) * 0.2 * self.bs, cy
            e["vx"] = random.choice((-1, 1)) * random.uniform(80, 360) * s
            e["vy"] = -random.uniform(-40, 170) * s
            e["dr"] = 1.2
            e["life"] = random.uniform(0.9, 1.8)
        e["left"] = e["life"]
        e["size"] = random.uniform(1.4, 3.4) * s
        e["ph"] = random.uniform(0, 6.28)
        self.cv.itemconfigure(e["id"], state="normal")

    # ------------------------------------------------------------- exit paths
    def _skip(self, _e=None):
        if not self.exiting:
            self.t = max(self.t, EXIT_AT)

    def _begin_exit(self):
        self.exiting = True
        self._call_shown()   # the launcher appears underneath while the splash fades away

    def _call_shown(self):
        if not self._shown_called:
            self._shown_called = True
            try:
                self.root.geometry(f"+{self.pos[0]}+{self.pos[1]}")   # open exactly where the intro was
            except tk.TclError:
                pass
            self.shown()

    def _alpha(self, a):
        try:
            self.top.attributes("-alpha", max(0.0, min(1.0, a)))
        except tk.TclError:
            pass

    def _finish(self):
        self.closed = True
        if self._job is not None:
            try:
                self.top.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None
        try:
            self.top.destroy()
        except tk.TclError:
            pass
        self._call_shown()
