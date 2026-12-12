"""The Phoenix launcher: an animated, canvas-drawn game library (tkinter only).

Everything here is drawn on a single Canvas. Hover, selection, scrolling, list reflow,
the detail panel and the play transition all glide with eased motion (see ui_kit.Smooth).
"""
import itertools
import math
import os
import queue
import threading
import time
import tkinter as tk

from . import __version__
from . import ui_kit as K
from .library import SPEEDS

PAD, HDR, ROWH, PANEL_W, GAP, CH, CG, FOOT = 30, 78, 54, 356, 24, 72, 10, 36
COVER = 52
MIN_W, MIN_H = 1000, 700


def human_size(n):
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{max(1, n // 1024)} KB"


# ============================================================ small widgets
class Widget:
    cursor = "hand2"

    def __init__(self, ui):
        self.ui = ui
        self.hover, self.press = K.Smooth(0, 18), K.Smooth(0, 30)
        self.rect = (0, 0, 0, 0)
        self.enabled = True

    def contains(self, x, y):
        x1, y1, x2, y2 = self.rect
        return self.enabled and x1 <= x < x2 and y1 <= y < y2

    def step(self, dt):
        a = self.hover.step(dt)
        b = self.press.step(dt)
        if a or b:
            self.redraw()
        return self.hover.moving or self.press.moving

    def redraw(self):
        pass

    def click(self, x, y):
        pass


class Btn(Widget):
    def __init__(self, ui, text, style, cb, font=None):
        super().__init__(ui)
        self.style, self.cb = style, cb
        self.img = ui.create_image(0, 0, anchor="nw", tags=("chrome",))
        self.lbl = ui.create_text(0, 0, text=text, font=font or ui.f.btn, fill=K.FG, tags=("chrome",))
        self.w = self.h = 0
        self._last = None

    def place(self, x, y, w, h):
        self.rect, self.w, self.h = (x, y, x + w, y + h), w, h
        self.ui.coords(self.img, x, y)
        self.ui.coords(self.lbl, x + w / 2, y + h / 2)
        self._last = None
        self.redraw()

    def set_enabled(self, on):
        if on != self.enabled:
            self.enabled = on
            self.redraw()

    def redraw(self):
        ui = self.ui
        lvl = "off" if not self.enabled else (11 if self.press.v > .5 else int(self.hover.v * 10 + .5))
        if lvl != self._last:
            ui.itemconfigure(self.img, image=ui.btn_img(self.style, self.w, self.h, lvl))
            self._last = lvl
        if self.style == "accent":
            col = K.DARK if self.enabled else K.DIM
        else:
            col = K.mix(K.MUTED, K.FG, self.hover.v)
        ui.itemconfigure(self.lbl, fill=col)

    def click(self, x, y):
        self.cb()


class Seg(Widget):
    """Segmented control with a thumb that slides between options."""

    def __init__(self, ui, labels, on_pick):
        super().__init__(ui)
        self.labels, self.on_pick, self.n = labels, on_pick, len(labels)
        self.track = ui.create_image(0, 0, anchor="nw", tags=("chrome",))
        self.thumb = ui.create_image(0, 0, anchor="nw", tags=("chrome",))
        self.txt = [ui.create_text(0, 0, text=t, font=ui.f.btn, fill=K.MUTED, tags=("chrome",)) for t in labels]
        self.pos = K.Smooth(0, 17, eps=0.002)

    def place(self, x, y, w, h):
        ui, S = self.ui, self.ui.S
        self.rect, self.pad = (x, y, x + w, y + h), S(3)
        self.sw = (w - 2 * self.pad) / self.n
        ui.itemconfigure(self.track, image=ui.rr(w, h, S(11), "#0d0f15", border=K.BORDER, bw=1.2))
        ui.itemconfigure(self.thumb, image=ui.rr(int(self.sw), h - 2 * self.pad, S(9), K.ACCENT, K.ACCENT2))
        ui.coords(self.track, x, y)
        self.redraw()

    def select(self, idx, animate=True):
        self.pos.to(idx)
        if not animate:
            self.pos.snap(idx)
        self.redraw()
        self.ui.kick()

    def step(self, dt):
        if self.pos.step(dt):
            self.redraw()
        return self.pos.moving

    def redraw(self):
        x1, y1, x2, y2 = self.rect
        ui = self.ui
        ui.coords(self.thumb, x1 + self.pad + self.pos.v * self.sw, y1 + self.pad)
        for i, t in enumerate(self.txt):
            ui.coords(t, x1 + self.pad + (i + .5) * self.sw, (y1 + y2) / 2)
            ui.itemconfigure(t, fill=K.mix(K.MUTED, K.DARK, max(0.0, 1 - abs(self.pos.v - i) * 1.4)))

    def click(self, x, y):
        i = int((x - self.rect[0] - self.pad) / self.sw)
        i = max(0, min(self.n - 1, i))
        self.select(i)
        self.on_pick(i)


class Tab(Widget):
    def __init__(self, ui, label, key):
        super().__init__(ui)
        self.key, self.active = key, K.Smooth(0, 16)
        self.txt = ui.create_text(0, 0, text=label, anchor="w", font=ui.f.tab, fill=K.MUTED, tags=("chrome",))
        self.tw = ui.f.tab.measure(label)

    def place(self, x, y, h):
        S = self.ui.S
        self.x, self.tx2 = x, x + self.tw
        self.rect = (x - S(8), y, x + self.tw + S(8), y + h)
        self.ui.coords(self.txt, x, y + h / 2 - S(2))
        self.redraw()

    def step(self, dt):
        a, b = self.hover.step(dt), self.active.step(dt)
        if a or b:
            self.redraw()
        return self.hover.moving or self.active.moving

    def redraw(self):
        self.ui.itemconfigure(self.txt, fill=K.mix(K.mix(K.MUTED, K.FG, self.hover.v * .6), K.FG, self.active.v))

    def click(self, x, y):
        self.ui.set_tab(self.key)


class Link(Widget):
    def __init__(self, ui, text, cb):
        super().__init__(ui)
        self.cb = cb
        self.txt = ui.create_text(0, 0, text=text, font=ui.f.small, fill=K.MUTED, tags=("chrome",))
        self.tw = ui.f.small.measure(text)

    def place(self, cx, cy):
        S = self.ui.S
        self.rect = (cx - self.tw / 2 - S(10), cy - S(12), cx + self.tw / 2 + S(10), cy + S(12))
        self.ui.coords(self.txt, cx, cy)

    def redraw(self):
        self.ui.itemconfigure(self.txt, fill=K.mix(K.MUTED, K.ERR, self.hover.v) if self.enabled else K.DIM)

    def click(self, x, y):
        self.cb()


# ================================================================ game card
class Card:
    def __init__(self, ui, entry):
        self.ui, self.e = ui, entry
        self.tag = f"card{next(ui._ids)}"
        self.made = self.shown = False
        self.y, self.x = K.Smooth(0, 13, eps=0.05), K.Smooth(0, 15, eps=0.05)
        self.hover, self.sel, self.press = K.Smooth(0, 18), K.Smooth(0, 14), K.Smooth(0, 30)
        self.delay = 0.0
        self.slot = 0.0
        self._sig = None
        self._fitw = None
        self.last_click = 0.0

    # ---- geometry
    def top(self):
        return self.y.v - self.ui.scroll.v

    def contains(self, x, y):
        if not self.shown:
            return False
        ui, yy = self.ui, self.top()
        x1 = ui.list_x1 + self.x.v
        return x1 <= x < x1 + ui.cw and yy <= y < yy + ui.S(CH)

    def heat(self):
        s = self.sel.v
        h = self.hover.v
        return 2.0 * s + (1 - s) * h * 1.0 if s > 0.001 else h

    def fill_color(self):
        h = self.heat()
        return K.mix(K.SURF, K.SURF_H, h) if h <= 1 else K.mix(K.SURF_H, K.SURF_SEL, h - 1)

    # ---- items
    def make(self):
        ui = self.ui
        t = (self.tag, "card")
        self.bg = ui.create_image(0, 0, anchor="nw", tags=t)
        self.cv = ui.create_image(0, 0, anchor="nw", tags=t)
        self.gl = ui.create_text(0, 0, text=self._glyph(), font=ui.f.glyph, fill="#ffffff", tags=t)
        self.ti = ui.create_text(0, 0, anchor="w", font=ui.f.ctitle, fill=K.FG, tags=t)
        self.su = ui.create_text(0, 0, anchor="w", font=ui.f.csub, fill=K.MUTED, tags=t)
        self.pl = ui.create_text(0, 0, anchor="e", text="PLAY  ▶", font=ui.f.cap, fill=K.SURF, tags=t)
        ui.itemconfigure(self.cv, image=ui.cover_img(self.e, ui.S(COVER)))
        ui.tag_lower(self.tag, "mask")
        self.made = True
        self._sig = None
        self._fitw = None

    def _glyph(self):
        for ch in self.e.title:
            if ch.isalnum():
                return ch.upper()
        return "?"

    def destroy(self):
        if self.made:
            self.ui.delete(self.tag)
        self.made = self.shown = False

    def hide(self):
        if self.shown:
            self.ui.itemconfigure(self.tag, state="hidden")
            self.shown = False

    def step(self, dt, scrolled):
        if self.delay > 0:
            self.delay -= dt
            return True
        moved = False
        for s in (self.y, self.x, self.hover, self.sel, self.press):
            moved |= s.step(dt)
        if moved or scrolled or not self.shown:
            self.draw()
        return any(s.moving for s in (self.y, self.x, self.hover, self.sel, self.press))

    def draw(self):
        ui, S = self.ui, self.ui.S
        if self.delay > 0:
            return
        yy, ch = self.top(), S(CH)
        if yy + ch < ui.list_y1 - S(6) or yy > ui.list_y2 + S(6):
            self.hide()
            return
        if not self.made:
            self.make()
        if not self.shown:
            ui.itemconfigure(self.tag, state="normal")
            self.shown = True
        h = self.heat()
        lvl = int(h * 10 + .5)
        if self.press.v > .5:
            lvl = max(lvl, 3)
        xx = ui.list_x1 + self.x.v
        sig = (round(yy, 1), round(xx, 1), lvl, round(self.hover.v * 24), ui.cw)
        if sig == self._sig:
            return
        self._sig = sig
        if self._fitw != ui.cw:
            self._refit()
        ui.itemconfigure(self.bg, image=ui.card_img(lvl))
        ui.coords(self.bg, xx, yy)
        pad = S(10)
        ui.coords(self.cv, xx + pad + S(4), yy + (ch - S(COVER)) / 2)
        cx, cy = xx + pad + S(4) + S(COVER) / 2, yy + ch / 2
        ui.coords(self.gl, cx, cy)
        tx = xx + pad + S(4) + S(COVER) + S(16)
        ui.coords(self.ti, tx, yy + ch / 2 - S(10))
        ui.coords(self.su, tx, yy + ch / 2 + S(11))
        ui.coords(self.pl, xx + ui.cw - S(22), yy + ch / 2)
        ui.itemconfigure(self.pl, fill=K.mix(self.fill_color(), K.ACCENT, max(0.0, self.hover.v * 1.0)))

    def _refit(self):
        ui, S = self.ui, self.ui.S
        self._fitw = ui.cw
        avail = ui.cw - (S(14) + S(COVER) + S(16)) - S(110)
        ui.itemconfigure(self.ti, text=K.fit(ui.f.ctitle, self.e.title, avail))
        meta = " · ".join(x for x in (self.e.gamecode, human_size(self.e.size)) if x)
        ui.itemconfigure(self.su, text=K.fit(ui.f.csub, meta or os.path.basename(self.e.path), avail))

    def click(self, x, y):
        ui = self.ui
        now = time.perf_counter()
        ui.select(self.e.path)
        if now - self.last_click < 0.38:
            ui.play_selected(origin=(x, y))
        self.last_click = now


# ================================================================== launcher
class Launcher(tk.Canvas):
    def __init__(self, master, app):
        super().__init__(master, bg=K.BG, highlightthickness=0, bd=0, takefocus=0)
        self.app = app
        self.k = max(1.0, master.winfo_fpixels("1i") / 96.0)
        self.f = K.Fonts(self, self.k)
        self.anim = K.Animator(self, self._step)
        self._ids = itertools.count()
        self._img = {}
        self.W = self.H = 0
        self._laid = False
        self._cfg_job = None

        self.entries, self.cards, self.view = [], {}, []
        self.sel_path = None
        self.tab = "all"
        self.query = tk.StringVar()
        self.scroll, self.maxs = K.Smooth(0, 13, eps=0.1), 0.0
        self.hovered = self.pressed = None
        self.loading, self._scan_id, self._load_t0 = False, 0, 0.0
        self.transitioning = False
        self._sb_hold = 0.0
        self.sb_a = K.Smooth(0, 10)
        self._toast_job = None
        self.list_x1 = self.list_x2 = self.list_y1 = self.list_y2 = self.cw = 0
        self.d_entry, self.d_want, self.d_fade = None, None, K.Smooth(1, 20)
        self._detail_started = False
        self.focus_a = K.Smooth(0, 16)
        self.empty_a = K.Smooth(0, 10)
        self.widgets = []

        self._build()
        self.bind("<Configure>", self._on_configure)
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", lambda e: self._set_hover(None))
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<MouseWheel>", lambda e: self._wheel(-e.delta / (120.0 if abs(e.delta) >= 120 else 3.0)))
        self.bind("<Button-4>", lambda e: self._wheel(-1))
        self.bind("<Button-5>", lambda e: self._wheel(1))
        self.query.trace_add("write", lambda *a: self.apply_view())

    # ---------------------------------------------------------------- helpers
    def S(self, n):
        return int(round(n * self.k))

    def kick(self):
        self.anim.kick()

    def rr(self, w, h, r, top, bot=None, border=None, bw=0.0, top_only=False):
        return K.rrect(int(w), int(h), r, top, bot, border, bw, top_only)

    def card_img(self, lvl):
        h = lvl / 10
        if h <= 1:
            fill, border = K.mix(K.SURF, K.SURF_H, h), K.mix(K.SURF, K.BORDER, h * .9)
            bw = 1.0
        else:
            u = h - 1
            fill, border = K.mix(K.SURF_H, K.SURF_SEL, u), K.mix(K.BORDER, K.ACCENT, u)
            bw = 1.2 + 0.9 * u
        return self.rr(self.cw, self.S(CH), self.S(14), fill, border=border, bw=bw)

    def btn_img(self, style, w, h, lvl):
        S = self.S
        if style == "accent":
            if lvl == "off":
                return self.rr(w, h, S(13), K.SURF_H)
            if lvl == 11:
                return self.rr(w, h, S(13), K.mix(K.ACCENT, "#000000", .16), K.mix(K.ACCENT2, "#000000", .16))
            t = lvl / 10
            return self.rr(w, h, S(13), K.mix(K.ACCENT, "#ffffff", .22 * t), K.mix(K.ACCENT2, "#ffffff", .14 * t))
        if lvl == "off":
            return self.rr(w, h, S(11), K.SURF, border=K.BORDER, bw=1.2)
        if lvl == 11:
            return self.rr(w, h, S(11), K.mix(K.SURF, K.BG, .5), border=K.BORDER_H, bw=1.2)
        t = lvl / 10
        return self.rr(w, h, S(11), K.mix(K.SURF, K.SURF_H, t), border=K.mix(K.BORDER, K.BORDER_H, t), bw=1.2)

    def cover_img(self, entry, size):
        c1, c2 = K.palette(entry.gamecode or entry.title)
        return K.cover(size, self.S(13) if size < self.S(70) else self.S(16), c1, c2)

    # ------------------------------------------------------------------ build
    def _build(self):
        S, f = self.S, self.f
        T = ("mask",)
        self.mask_top = self.create_rectangle(0, 0, 0, 0, fill=K.BG, outline="", tags=T)
        self.mask_bot = self.create_rectangle(0, 0, 0, 0, fill=K.BG, outline="", tags=T)
        self.fade_top = self.create_image(0, 0, anchor="nw", tags=T)
        self.fade_bot = self.create_image(0, 0, anchor="nw", tags=T)
        self.sbar = self.create_line(0, 0, 0, 0, width=S(5), capstyle="round", fill=K.BG, tags=T)
        # skeleton rows shown while the library is scanning
        self.skel = [self.create_image(0, 0, anchor="nw", state="hidden") for _ in range(6)]
        for s in self.skel:
            self.tag_lower(s, "mask")
        # empty-state text
        self.empty_t = self.create_text(0, 0, text="", font=f.empty_h, fill=K.BG, justify="center", state="hidden")
        self.empty_s = self.create_text(0, 0, text="", font=f.body, fill=K.BG, justify="center", state="hidden")

        # header
        C = ("chrome",)
        self.logo_img = self.create_image(0, 0, anchor="nw", tags=C,
                                          image=self.rr(S(38), S(38), S(11), K.ACCENT, K.ACCENT2))
        self.logo_p = self.create_text(0, 0, text="P", font=f.logo, fill=K.DARK, tags=C)
        self.logo_t = self.create_text(0, 0, text="PROJECT PHOENIX", anchor="w", font=f.logo, fill=K.FG, tags=C)
        self.logo_s = self.create_text(0, 0, text=f"NINTENDO DS EMULATOR  ·  v{__version__}", anchor="w",
                                       font=f.cap, fill=K.DIM, tags=C)
        self.b_open = Btn(self, "Open ROM", "ghost", self.app.open_rom)
        self.b_add = Btn(self, "＋  Add folder", "ghost", self.app.add_folder)
        # tabs
        self.tabs = [Tab(self, "All games", "all"), Tab(self, "Recent", "recent")]
        self.tabs[0].active.snap(1)
        self.t_line = self.create_line(0, 0, 0, 0, width=S(3), capstyle="round", fill=K.ACCENT, tags=C)
        self.ul_x, self.ul_w = K.Smooth(0, 16, eps=0.05), K.Smooth(0, 16, eps=0.05)
        # search pill
        self.s_img = self.create_image(0, 0, anchor="nw", tags=C)
        self.s_c1 = self.create_oval(0, 0, 0, 0, outline=K.DIM, width=S(2), tags=C)
        self.s_c2 = self.create_line(0, 0, 0, 0, fill=K.DIM, width=S(2), capstyle="round", tags=C)
        self.entry = tk.Entry(self, textvariable=self.query, relief="flat", bd=0, bg=K.SURF, fg=K.FG,
                              insertbackground=K.ACCENT, highlightthickness=0, font=f.body,
                              selectbackground=K.ACCENT, selectforeground=K.DARK)
        self.s_win = self.create_window(0, 0, window=self.entry, anchor="w", tags=C)
        self._ph = False
        self.entry.bind("<FocusIn>", self._entry_in)
        self.entry.bind("<FocusOut>", self._entry_out)
        self._entry_out()
        self.entry.bind("<Escape>", self._entry_escape)

        self._build_panel()
        # footer
        self.foot_l = self.create_text(0, 0, anchor="w", font=f.small, fill=K.DIM, tags=C, text=(
            "Runs simple ARM demos — commercial games need Thumb + IRQs (not built yet)."))
        self.foot_r = self.create_text(0, 0, anchor="e", font=f.small, fill=K.MUTED, tags=C)
        # toast
        self.t_img = self.create_image(0, 0, anchor="nw", state="hidden")
        self.t_txt = self.create_text(0, 0, font=f.body, fill=K.FG, state="hidden")
        self.t_y = K.Smooth(99999, 15, eps=0.1)
        self.t_h = S(40)

        self.widgets = [self.b_open, self.b_add] + self.tabs + [self.b_play, self.seg_scale,
                                                                self.seg_speed, self.lnk_remove]

    def _build_panel(self):
        S, f = self.S, self.f
        C = ("chrome",)
        self.p_bg = self.create_image(0, 0, anchor="nw", tags=C)
        self.p_hero = self.create_image(0, 0, anchor="nw", tags=C)
        self.p_cover = self.create_image(0, 0, anchor="nw", tags=C)
        self.p_glyph = self.create_text(0, 0, text="", font=f.big_glyph, fill="#ffffff", tags=C)
        self.p_title = self.create_text(0, 0, anchor="sw", font=f.h1, fill=K.FG, tags=C)
        self.p_sub = self.create_text(0, 0, anchor="nw", font=f.small, fill=K.MUTED, tags=C)
        self.p_lab = [self.create_text(0, 0, anchor="nw", font=f.cap, fill=K.DIM, tags=C) for _ in range(4)]
        self.p_val = [self.create_text(0, 0, anchor="nw", font=f.val, fill=K.FG, tags=C) for _ in range(4)]
        self.p_none = self.create_text(0, 0, text="Select a game", font=f.empty_h, fill=K.DIM, tags=C)
        self.b_play = Btn(self, "▶   PLAY", "accent", lambda: self.play_selected(), font=f.play)
        self.lab_scale = self.create_text(0, 0, anchor="nw", text="SCREEN SIZE", font=f.cap, fill=K.DIM, tags=C)
        self.lab_speed = self.create_text(0, 0, anchor="nw", text="EMULATION SPEED", font=f.cap, fill=K.DIM, tags=C)
        self.speed_hint = self.create_text(0, 0, anchor="nw", font=f.small, fill=K.DIM, tags=C)
        self.seg_scale = Seg(self, [f"{s}x" for s in (1, 2, 3, 4)], lambda i: self.app.set_scale(i + 1))
        self.seg_speed = Seg(self, [n for n, _ in SPEEDS], lambda i: (self.app.set_speed(SPEEDS[i][1]), self._speed_hint(i)))
        self.lnk_remove = Link(self, "Remove from library", self.remove_selected)
        self.d_items = ([self.p_title, self.p_sub] + self.p_lab + self.p_val)

    # ----------------------------------------------------------------- layout
    def _on_configure(self, e):
        if e.width < 100 or (e.width, e.height) == (self.W, self.H):
            return
        self.W, self.H = e.width, e.height
        if not self._laid:
            self._laid = True
            self.layout()
        else:
            if self._cfg_job:
                self.after_cancel(self._cfg_job)
            self._cfg_job = self.after(45, self.layout)

    def layout(self):
        self._cfg_job = None
        S, W, H = self.S, self.W, self.H
        pad, hdr, rowh, foot, pw, gap = S(PAD), S(HDR), S(ROWH), S(FOOT), S(PANEL_W), S(GAP)
        self.list_x1, self.list_x2 = pad, W - pad - pw - gap
        self.list_y1, self.list_y2 = hdr + rowh, H - foot
        self.cw = self.list_x2 - self.list_x1 - S(16)
        lw = self.list_x2 - self.list_x1
        # masks and fades
        self.coords(self.mask_top, 0, 0, W, self.list_y1 - 1)
        self.coords(self.mask_bot, 0, self.list_y2, W, H)
        fh = S(16)
        self._fade_keep = (K.fade(fh, K.BG, True).zoom(lw, 1), K.fade(fh, K.BG, False).zoom(lw, 1))
        self.itemconfigure(self.fade_top, image=self._fade_keep[0])
        self.itemconfigure(self.fade_bot, image=self._fade_keep[1])
        self.coords(self.fade_top, self.list_x1, self.list_y1 - 1)
        self.coords(self.fade_bot, self.list_x1, self.list_y2 - fh)
        # header
        ly = (hdr - S(38)) // 2
        self.coords(self.logo_img, pad, ly)
        self.coords(self.logo_p, pad + S(19), ly + S(19))
        self.coords(self.logo_t, pad + S(52), ly + S(11))
        self.coords(self.logo_s, pad + S(52), ly + S(30))
        bh, by = S(40), (hdr - S(40)) // 2
        wa, wo = S(138), S(118)
        self.b_add.place(W - pad - wa, by, wa, bh)
        self.b_open.place(W - pad - wa - S(10) - wo, by, wo, bh)
        # tabs + search
        x = pad
        for t in self.tabs:
            t.place(x + S(8), hdr, rowh)
            x += t.tw + S(34)
        self._move_underline(animate=False)
        sw_, sh_ = S(290), S(40)
        sx, sy = self.list_x2 - sw_, hdr + (rowh - sh_) // 2 - S(2)
        self.s_rect = (sx, sy, sx + sw_, sy + sh_)
        self.coords(self.s_img, sx, sy)
        self.coords(self.s_win, sx + S(40), sy + sh_ / 2)
        self.itemconfigure(self.s_win, width=sw_ - S(54), height=sh_ - S(14))
        cx, cy, rr_ = sx + S(21), sy + sh_ / 2 - S(1), S(5)
        self.coords(self.s_c1, cx - rr_, cy - rr_, cx + rr_, cy + rr_)
        self.coords(self.s_c2, cx + rr_ * .7, cy + rr_ * .7, cx + rr_ * 1.7, cy + rr_ * 1.7)
        self._draw_search()
        self._layout_panel()
        # footer
        self.coords(self.foot_l, pad, H - foot / 2)
        self.coords(self.foot_r, self.list_x2, H - foot / 2)
        self.itemconfigure(self.foot_l, text=K.fit(self.f.small, self._foot_text(), self.list_x2 - pad - S(120)))
        self.coords(self.empty_t, (self.list_x1 + self.list_x2) / 2, (self.list_y1 + self.list_y2) / 2 - S(14))
        self.coords(self.empty_s, (self.list_x1 + self.list_x2) / 2, (self.list_y1 + self.list_y2) / 2 + S(22))
        if getattr(self, '_t_w', None):
            self._draw_toast()
        for i, s in enumerate(self.skel):
            self.coords(s, self.list_x1, self.list_y1 + S(6) + i * (S(CH) + S(CG)))
        # cards
        for c in self.cards.values():
            c._sig = None
            c._fitw = None
        self._reslot(snap=True)
        self._update_scroll_range()
        self._update_footer_count()
        for c in self.view:
            c.draw()
        self._draw_scrollbar()
        self.kick()

    def _foot_text(self):
        return "Runs simple ARM demos — commercial games need Thumb + IRQs (not built yet)."

    def _layout_panel(self):
        S = self.S
        W, H = self.W, self.H
        pw = S(PANEL_W)
        px, py = W - S(PAD) - pw, S(HDR)
        ph = H - S(FOOT) - S(10) - py
        self.pr = (px, py, pw, ph)
        self.itemconfigure(self.p_bg, image=self.rr(pw, ph, S(18), K.PANEL, border=K.BORDER, bw=1.2))
        self.coords(self.p_bg, px, py)
        self.coords(self.p_hero, px + 1, py + 1)
        cs = S(84)
        self.coords(self.p_cover, px + S(20), py + S(54))
        self.coords(self.p_glyph, px + S(20) + cs / 2, py + S(54) + cs / 2)
        tx = px + S(20) + cs + S(16)
        self.t_x = tx
        self.coords(self.p_title, tx, py + S(112))
        self.itemconfigure(self.p_title, width=px + pw - S(20) - tx)
        self.coords(self.p_sub, tx, py + S(116))
        self.coords(self.p_none, px + pw / 2, py + S(80))
        colw = (pw - S(40)) // 2
        for i in range(4):
            cx = px + S(20) + (i % 2) * colw
            cy = py + S(176) + (i // 2) * S(50)
            self.coords(self.p_lab[i], cx, cy)
            self.coords(self.p_val[i], cx, cy + S(15))
        self._info_base = {it: self.coords(it) for it in self.d_items}
        bw_ = pw - S(40)
        self.b_play.place(px + S(20), py + S(284), bw_, S(54))
        self.coords(self.lab_scale, px + S(20), py + S(360))
        self.seg_scale.place(px + S(20), py + S(378), bw_, S(38))
        self.coords(self.lab_speed, px + S(20), py + S(430))
        self.seg_speed.place(px + S(20), py + S(448), bw_, S(38))
        self.coords(self.speed_hint, px + S(20), py + S(494))
        self.lnk_remove.place(px + pw / 2, py + ph - S(24))
        # keep the hero for the shown game in sync with the new panel size
        if self.d_entry:
            self._apply_detail(self.d_entry)
        else:
            self._apply_detail(None)
        self.sync_settings()

    def _draw_search(self):
        sx, sy, sx2, sy2 = self.s_rect
        t = self.focus_a.v
        self.itemconfigure(self.s_img, image=self.rr(sx2 - sx, sy2 - sy, self.S(13), K.SURF,
                                                     border=K.mix(K.BORDER, K.ACCENT, t), bw=1.2 + t * .8))
        col = K.mix(K.DIM, K.ACCENT, t)
        for it in (self.s_c1, self.s_c2):
            self.itemconfigure(it, outline=col) if it == self.s_c1 else self.itemconfigure(it, fill=col)

    PLACEHOLDER = "Search games"

    def _q(self):
        return "" if self._ph else self.query.get().strip().lower()

    def _entry_in(self, e=None):
        if self._ph:
            self._ph = False
            self.query.set("")
            self.entry.configure(fg=K.FG)
        self.focus_a.to(1)
        self.kick()

    def _entry_out(self, e=None):
        if not self.query.get() and not self._ph:
            self._ph = True
            self.query.set(self.PLACEHOLDER)
            self.entry.configure(fg=K.DIM)
        self.focus_a.to(0)
        self.kick()

    def _entry_escape(self, e=None):
        self._ph = False
        self.query.set("")
        self.focus_set()  # triggers FocusOut, which restores the placeholder
        return "break"

    # --------------------------------------------------------- tabs & filter
    def set_tab(self, key):
        if key == self.tab:
            return
        self.tab = key
        for t in self.tabs:
            t.active.to(1 if t.key == key else 0)
        self._move_underline(animate=True)
        self.scroll.snap(0)
        self.scroll.to(0)
        self.apply_view(retarget=True)
        self.kick()

    def _move_underline(self, animate):
        t = next(t for t in self.tabs if t.key == self.tab)
        self.ul_x.to(t.x)
        self.ul_w.to(t.tw)
        if not animate:
            self.ul_x.snap(t.x)
            self.ul_w.snap(t.tw)
        self._draw_underline()

    def _draw_underline(self):
        y = self.S(HDR) + self.S(ROWH) - self.S(6)
        self.coords(self.t_line, self.ul_x.v + self.S(2), y, self.ul_x.v + self.ul_w.v - self.S(2), y)

    # ----------------------------------------------------------- library data
    def rescan(self, select=None, first=False):
        self._scan_id += 1
        sid = self._scan_id
        self.loading, self._load_t0 = True, time.perf_counter()
        q = queue.Queue()

        def work():
            try:
                q.put(self.app.library.entries())
            except Exception:
                q.put([])
        threading.Thread(target=work, daemon=True).start()
        self._poll(q, sid, select, first)
        self.kick()

    def _poll(self, q, sid, select, first):
        try:
            res = q.get_nowait()
        except queue.Empty:
            self.after(20, lambda: self._poll(q, sid, select, first))
            return
        if sid != self._scan_id:
            return
        if not self._laid:  # window not on screen yet (the intro is playing): wait for the first layout
            q.put(res)
            self.after(30, lambda: self._poll(q, sid, select, first))
            return
        self.loading = False
        for s in self.skel:
            self.itemconfigure(s, state="hidden")
        self.set_entries(res, select, first)

    def set_entries(self, entries, select=None, first=False):
        self.entries = entries
        paths = {e.path for e in entries}
        for p in [p for p in self.cards if p not in paths]:
            self.cards.pop(p).destroy()
        for e in entries:
            if e.path in self.cards:
                self.cards[e.path].e = e
            else:
                self.cards[e.path] = Card(self, e)
        want = select or self.sel_path
        if want not in paths:
            recent = [p for p in self.app.cfg["recent"] if p in paths]
            want = recent[0] if recent else (entries[0].path if entries else None)
        self.sel_path = want
        self._first_fill = first
        self.apply_view(intro=first)
        self.select(want, scroll=True, snap=first)

    def _matches(self, e, q):
        return (not q) or q in e.title.lower() or q in e.gamecode.lower() or q in os.path.basename(e.path).lower()

    def apply_view(self, intro=False, retarget=False):
        q = self._q()
        ents = [e for e in self.entries if self._matches(e, q)]
        if self.tab == "recent":
            order = {os.path.normcase(p): i for i, p in enumerate(self.app.cfg["recent"])}
            ents = sorted((e for e in ents if os.path.normcase(e.path) in order),
                          key=lambda e: order[os.path.normcase(e.path)])
        old = set(self.view)
        self.view = [self.cards[e.path] for e in ents]
        new = set(self.view)
        for c in old - new:
            c.hide()
        S = self.S
        for i, c in enumerate(self.view):
            c.slot = self._slot(i)
            if c not in old or retarget:
                c._sig = None
                if intro or retarget:
                    c.y.snap(c.slot + S(44))
                    c.y.to(c.slot)
                    c.delay = min(i, 11) * 0.04
                    c.x.snap(0)
                else:
                    c.y.snap(c.slot)
                    c.x.snap(S(28))
                    c.x.to(0)
                    c.delay = 0.0
                if intro or retarget:
                    c.hide()
            else:
                c.y.to(c.slot)
        self._update_scroll_range()
        self.scroll.to(min(self.scroll.t, self.maxs))
        if not self.view:
            self.select(None)
        elif self.sel_path not in {c.e.path for c in self.view}:
            self.select(self.view[0].e.path)
        self._update_empty()
        self._update_footer_count()
        self.kick()

    def _slot(self, i):
        return self.list_y1 + self.S(6) + i * (self.S(CH) + self.S(CG))

    def _reslot(self, snap=False):
        for i, c in enumerate(self.view):
            c.slot = self._slot(i)
            if snap:
                c.y.snap(c.slot)
            else:
                c.y.to(c.slot)

    def _update_scroll_range(self):
        S = self.S
        total = len(self.view) * (S(CH) + S(CG)) + S(12)
        self.maxs = max(0.0, total - (self.list_y2 - self.list_y1))
        self.scroll.t = max(0.0, min(self.scroll.t, self.maxs))

    def _update_footer_count(self):
        n = len(self.view)
        if self.loading and not self.entries:
            txt = "Scanning…"
        else:
            txt = f"{n} game{'s' if n != 1 else ''}"
        self.itemconfigure(self.foot_r, text=txt)

    def _update_empty(self):
        if self.loading and not self.entries:
            self.empty_a.to(0)
            return
        if self.view:
            self.empty_a.to(0)
            return
        q = "" if self._ph else self.query.get().strip()
        if q:
            t, s = "No matches", f"Nothing found for “{q}”."
        elif self.tab == "recent":
            t, s = "Nothing played yet", "Games you play will show up here."
        else:
            t, s = "No games yet", "Click “Open ROM” to pick a .nds file,\nor “Add folder” to scan a folder."
        self.itemconfigure(self.empty_t, text=t)
        self.itemconfigure(self.empty_s, text=s)
        self.empty_a.to(1)

    # -------------------------------------------------------------- selection
    def select(self, path, scroll=True, snap=False):
        self.sel_path = path
        for c in self.cards.values():
            c.sel.to(1 if c.e.path == path else 0)
            if snap:
                c.sel.snap(1 if c.e.path == path else 0)
            c._sig = None
        card = self.cards.get(path)
        self._detail_to(card.e if card and card in self.view else None, snap=snap)
        if scroll and card in self.view:
            self.ensure_visible(card)
        self.kick()

    def ensure_visible(self, card):
        S = self.S
        top = card.slot - self.list_y1 - S(6)
        bottom = card.slot + S(CH) - self.list_y2 + S(8)
        if top < self.scroll.t:
            self.scroll.to(max(0.0, top))
        elif bottom > self.scroll.t:
            self.scroll.to(min(self.maxs, bottom))
        self._sb_hold = 0.9

    def move_selection(self, delta):
        if not self.view:
            return
        idx = next((i for i, c in enumerate(self.view) if c.e.path == self.sel_path), -1)
        idx = max(0, min(len(self.view) - 1, idx + delta)) if idx >= 0 else 0
        self.select(self.view[idx].e.path)

    def selected_entry(self):
        c = self.cards.get(self.sel_path)
        return c.e if c and c in self.view else None

    def play_selected(self, origin=None):
        e = self.selected_entry()
        if not e or self.transitioning:
            return
        if origin is None:
            r = self.b_play.rect
            origin = ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
        self.app.play(e.path, origin)

    def remove_selected(self):
        e = self.selected_entry()
        if e:
            self.app.library.remove(e.path)
            self.entries = [x for x in self.entries if x.path != e.path]
            c = self.cards.pop(e.path, None)
            if c:
                c.destroy()
            idx = next((i for i, x in enumerate(self.view) if x.e.path == e.path), 0)
            self.apply_view()
            self._reslot()
            if self.view:
                self.select(self.view[min(idx, len(self.view) - 1)].e.path)
            else:
                self.select(None)
            self.toast("Removed from the library. The file itself was not deleted.")

    # ------------------------------------------------------------ detail panel
    def _detail_to(self, entry, snap=False):
        self.d_want = entry
        if snap or not self._detail_started:
            self._detail_started = True
            self._apply_detail(entry)
            self.d_fade.snap(1)
            self._fade_detail()
        else:
            self.d_fade.to(0 if entry is not self.d_entry else 1)
        self.kick()

    def _apply_detail(self, e):
        S = self.S
        self.d_entry = e
        px, py, pw, ph = self.pr
        has = e is not None
        for it in [self.p_hero, self.p_cover, self.p_glyph, self.lnk_remove.txt, self.lab_scale, self.lab_speed,
                   self.speed_hint] + self.d_items:
            self.itemconfigure(it, state="normal" if has else "hidden")
        self.itemconfigure(self.p_none, state="hidden" if has else "normal")
        self.seg_scale.enabled = self.seg_speed.enabled = self.lnk_remove.enabled = has
        for w in (self.seg_scale, self.seg_speed):
            for it in (w.track, w.thumb, *w.txt):
                self.itemconfigure(it, state="normal" if has else "hidden")
        self.b_play.set_enabled(has)
        self.b_play.redraw()
        if not has:
            self.itemconfigure(self.p_title, text="")
            return
        c1, c2 = K.palette(e.gamecode or e.title)
        self.itemconfigure(self.p_hero, image=K.hero(pw - 2, S(128), S(17), c1, c2, K.PANEL))
        self.itemconfigure(self.p_cover, image=K.cover(S(84), S(18), c1, c2))
        self.itemconfigure(self.p_glyph, text=next((ch.upper() for ch in e.title if ch.isalnum()), "?"))
        self.itemconfigure(self.p_title, text=e.title)
        self.itemconfigure(self.p_sub, text=K.fit(self.f.small, os.path.basename(e.path), px + pw - S(20) - self.t_x))
        for i, (lab, val) in enumerate((("GAME CODE", e.gamecode.strip() or "—"), ("MAKER", e.maker.strip() or "—"),
                                        ("SIZE", human_size(e.size)), ("ARM9 ENTRY", f"{e.arm9_entry:#010x}"))):
            self.itemconfigure(self.p_lab[i], text=lab)
            self.itemconfigure(self.p_val[i], text=val)
        self.sync_settings()
        self._fade_detail()

    def _fade_detail(self):
        a = self.d_fade.v
        dx = (1 - a) * self.S(14)
        for it in self.d_items:
            x, y = self._info_base[it]
            self.coords(it, x + dx, y)
        for it in (self.p_title,):
            self.itemconfigure(it, fill=K.mix(K.PANEL, K.FG, a))
        self.itemconfigure(self.p_sub, fill=K.mix(K.PANEL, K.MUTED, a))
        for it in self.p_lab:
            self.itemconfigure(it, fill=K.mix(K.PANEL, K.DIM, a))
        for it in self.p_val:
            self.itemconfigure(it, fill=K.mix(K.PANEL, K.FG, a))

    def sync_settings(self):
        self.seg_scale.select(self.app.scale_var.get() - 1, animate=False)
        values = [ipf for _, ipf in SPEEDS]
        cur = self.app.speed_var.get()
        idx = values.index(cur) if cur in values else 1
        self.seg_speed.select(idx, animate=False)
        self._speed_hint(idx)

    def speed_changed(self, idx):
        self._speed_hint(idx)

    def _speed_hint(self, idx):
        name, ipf = SPEEDS[idx]
        self.itemconfigure(self.speed_hint, text=f"{ipf:,} instructions per frame")

    # ------------------------------------------------------------------ toast
    def toast(self, text, ms=2800):
        S = self.S
        w = self.f.body.measure(text) + S(44)
        self.itemconfigure(self.t_img, image=self.rr(w, self.t_h, self.t_h // 2, "#1c1f2c",
                                                     border=K.BORDER_H, bw=1.2), state="normal")
        self.itemconfigure(self.t_txt, text=text, state="normal")
        self._t_w = w
        shown = self.list_y2 - self.t_h - S(14)
        hidden = self.H + S(10)
        if self.t_y.v >= self.H:
            self.t_y.snap(hidden)
        self.t_y.to(shown)
        if self._toast_job:
            self.after_cancel(self._toast_job)
        self._toast_job = self.after(ms, lambda: (self.t_y.to(hidden), self.kick()))
        self._draw_toast()
        self.kick()

    def _draw_toast(self):
        cx = (self.list_x1 + self.list_x2) / 2
        x = cx - self._t_w / 2
        self.coords(self.t_img, x, self.t_y.v)
        self.coords(self.t_txt, cx, self.t_y.v + self.t_h / 2)

    # --------------------------------------------------------------- the loop
    def _step(self, dt):
        busy = False
        for w in self.widgets:
            if w.step(dt):
                busy = True
        if self.ul_x.step(dt) | self.ul_w.step(dt):
            self._draw_underline()
        busy |= self.ul_x.moving or self.ul_w.moving
        scrolled = self.scroll.step(dt)
        if scrolled or self.scroll.moving:
            self._sb_hold = 0.9
        for c in self.view:
            if c.step(dt, scrolled):
                busy = True
        if self.scroll.moving:
            busy = True
        # scrollbar
        if self._sb_hold > 0:
            self._sb_hold -= dt
            self.sb_a.to(1)
            busy = True
        else:
            self.sb_a.to(0)
        if self.sb_a.step(dt) or scrolled:
            self._draw_scrollbar()
        busy |= self.sb_a.moving
        # detail panel cross-fade
        if self.d_fade.step(dt):
            self._fade_detail()
        if self.d_want is not self.d_entry and self.d_fade.v < 0.12:
            self._apply_detail(self.d_want)
            self.d_fade.to(1)
        busy |= self.d_fade.moving or (self.d_want is not self.d_entry)
        # search pill focus + empty state
        if self.focus_a.step(dt):
            self._draw_search()
        busy |= self.focus_a.moving
        if self.empty_a.step(dt):
            a = self.empty_a.v
            st = "normal" if a > 0.01 else "hidden"
            self.itemconfigure(self.empty_t, fill=K.mix(K.SURF, K.FG, a), state=st)
            self.itemconfigure(self.empty_s, fill=K.mix(K.SURF, K.MUTED, a), state=st)
        busy |= self.empty_a.moving
        # toast
        if self.t_y.step(dt):
            self._draw_toast()
            if not self.t_y.moving and self.t_y.v >= self.H:
                self.itemconfigure(self.t_img, state="hidden")
                self.itemconfigure(self.t_txt, state="hidden")
        busy |= self.t_y.moving
        # skeleton rows while scanning (only if it takes a noticeable moment)
        if self.loading and not self.entries and time.perf_counter() - self._load_t0 > 0.15:
            ph = time.perf_counter() * 3.2
            for i, s in enumerate(self.skel):
                self.itemconfigure(s, state="normal",
                                   image=self.card_img(int(2 + 2 * math.sin(ph - i * .6))))
            busy = True
        elif self.loading:
            busy = True
        return busy

    def _draw_scrollbar(self):
        S = self.S
        if self.maxs <= 0:
            self.itemconfigure(self.sbar, state="hidden")
            return
        top, bot = self.list_y1 + S(10), self.list_y2 - S(10)
        track = bot - top
        total = track + self.maxs
        size = max(S(36), track * track / total)
        pos = top + (track - size) * (self.scroll.v / self.maxs if self.maxs else 0)
        pos = max(top, min(bot - size, pos))
        x = self.list_x2 - S(3)
        self.coords(self.sbar, x, pos, x, pos + size)
        self.itemconfigure(self.sbar, state="normal" if self.sb_a.v > .01 else "hidden",
                           fill=K.mix(K.BG, K.BORDER_H, self.sb_a.v))

    # ------------------------------------------------------------ mouse input
    def _hit(self, x, y):
        for w in self.widgets:
            if w.contains(x, y):
                return w
        if self.list_x1 <= x < self.list_x2 and self.list_y1 <= y < self.list_y2:
            for c in self.view:
                if c.contains(x, y):
                    return c
        return None

    def _set_hover(self, w):
        if w is self.hovered:
            return
        if self.hovered:
            self.hovered.hover.to(0)
        if w:
            w.hover.to(1)
        self.hovered = w
        self.configure(cursor="hand2" if w else "")
        self.kick()

    def _on_motion(self, e):
        if not self.transitioning:
            self._set_hover(self._hit(e.x, e.y))

    def _on_press(self, e):
        if self.transitioning:
            return
        sx, sy, sx2, sy2 = self.s_rect
        if sx <= e.x < sx2 and sy <= e.y < sy2:
            self.entry.focus_set()
            return
        self.focus_set()  # click anywhere else leaves the search box
        w = self._hit(e.x, e.y)
        self.pressed = w
        if w:
            w.press.to(1)
            self.kick()

    def _on_release(self, e):
        w, self.pressed = self.pressed, None
        if not w:
            return
        w.press.to(0)
        self.kick()
        if not self.transitioning and self._hit(e.x, e.y) is w:
            w.click(e.x, e.y)

    def _wheel(self, notches):
        if self.transitioning or self.maxs <= 0:
            return
        step = (self.S(CH) + self.S(CG)) * 1.15
        self.scroll.to(max(0.0, min(self.maxs, self.scroll.t + notches * step)))
        self.kick()

    # --------------------------------------------------------------- keyboard
    def key_nav(self, name):
        if self.transitioning:
            return
        in_entry = self.focus_get() is self.entry
        if name == "Up":
            self.move_selection(-1)
        elif name == "Down":
            self.move_selection(1)
        elif name == "Prior":
            self.move_selection(-5)
        elif name == "Next":
            self.move_selection(5)
        elif name == "Return":
            self.play_selected()
        elif name == "Delete" and not in_entry:
            self.remove_selected()
        elif name == "slash" and not in_entry:
            self.entry.focus_set()
            return "break"
        elif name == "find":
            self.entry.focus_set()
            self.entry.select_range(0, "end")

    # ------------------------------------------------------------ transitions
    def _curtain(self, origin, reverse, done):
        ox, oy = origin
        W, H = self.winfo_width() or self.W, self.winfo_height() or self.H
        R = math.hypot(max(ox, W - ox), max(oy, H - oy)) + 6
        self.delete("curtain")
        self.itemconfigure(self.s_win, state="hidden")
        a = self.create_oval(0, 0, 0, 0, fill=K.ACCENT, outline="", tags=("curtain",))
        b = self.create_oval(0, 0, 0, 0, fill=K.CURTAIN, outline="", tags=("curtain",))
        self.transitioning = True

        def frame(p):
            q = 1 - p if reverse else p
            ra = R * K.in_out_cubic(min(1.0, q * 1.035))
            rb = R * K.in_out_cubic(max(0.0, (q - 0.035) / 0.965))
            self.coords(a, ox - ra, oy - ra, ox + ra, oy + ra)
            self.coords(b, ox - rb, oy - rb, ox + rb, oy + rb)

        def finish():
            if reverse:
                self.delete("curtain")
                self.itemconfigure(self.s_win, state="normal")
            self.transitioning = False
            if done:
                done()
        self.anim.tween(0.5, frame, ease=lambda p: p, done=finish)

    def curtain_out(self, origin, done):
        self._curtain(origin, False, done)

    def curtain_in(self, origin):
        self._curtain(origin, True, None)

    def hide_curtain_now(self):
        self.delete("curtain")
        self.itemconfigure(self.s_win, state="normal")
        self.transitioning = False
