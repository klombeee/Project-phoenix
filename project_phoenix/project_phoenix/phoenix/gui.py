"""Project: Phoenix - game library launcher and game window (tkinter, standard library only).

One window does everything: pick a game from the library, press Play, and the
game runs in the same window. Esc returns to the library.
"""
import base64
import os
import sys
import time
import tkinter as tk
from tkinter import filedialog, messagebox

from . import __version__
from .display import BLACK_SCREEN, SCREEN_H, SCREEN_W, Renderer, encode_png
from . import ui_kit as K
from .launcher import MIN_H, MIN_W, Launcher
from .library import SPEEDS, Config, Library
from .rom import Rom
from .system import System

BG, ERR = K.BG, K.ERR
FRAME_TIME = 1 / 60
HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def make_image(rgb, scale):
    """RGB bytes -> Tk image, enlarged by an integer factor (crisp pixels)."""
    try:
        img = tk.PhotoImage(width=SCREEN_W, height=SCREEN_H, format="PPM",
                            data=b"P6\n256 192\n255\n" + rgb)
    except tk.TclError:  # very old Tk: fall back to PNG
        img = tk.PhotoImage(data=base64.b64encode(encode_png(rgb)))
    return img.zoom(scale, scale) if scale > 1 else img


class App:
    def __init__(self, root, start=None, scale=None, speed=None):
        self.root = root
        self.cfg = Config()
        self.cfg["scale"] = min(4, max(1, scale or self.cfg["scale"]))
        if speed:
            self.cfg["speed"] = speed
        self.library = Library(self.cfg, [HERE])
        self.renderer = Renderer()

        # game state
        self.system = None
        self.rom_path = None
        self.running = False
        self.paused = False
        self._job = None
        self._force = True
        self._err_text = None
        self._status_text = ""

        self.scale_var = tk.IntVar(value=self.cfg["scale"])
        self.speed_var = tk.IntVar(value=self.cfg["speed"])
        self.pause_var = tk.BooleanVar(value=False)

        root.title("Project: Phoenix")
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.quit)
        self._build_menu()
        self.lib = Launcher(root, self)
        k = self.lib.k
        self._lib_geometry = f"{int(1120 * k)}x{int(740 * k)}"
        self._build_game()
        for key, fn in (("<Escape>", self._on_escape), ("<KeyPress-p>", self._on_pause_key),
                        ("<KeyPress-P>", self._on_pause_key), ("<KeyPress-r>", self._on_reset_key),
                        ("<KeyPress-R>", self._on_reset_key), ("<Control-o>", lambda e: self.open_rom())):
            root.bind(key, fn)
        for key, name in (("<Up>", "Up"), ("<Down>", "Down"), ("<Prior>", "Prior"), ("<Next>", "Next"),
                          ("<Return>", "Return"), ("<Delete>", "Delete"), ("<slash>", "slash"),
                          ("<Control-f>", "find")):
            root.bind(key, lambda e, n=name: self._lib_key(n))
        self.show_library()
        self.lib.rescan(select=self.cfg["recent"][0] if self.cfg["recent"] else None, first=True)
        if start:
            root.after(80, lambda: self.play(start))

    def _lib_key(self, name):
        if not self.running:
            return self.lib.key_nav(name)

    # ------------------------------------------------------------------- menu
    def _build_menu(self):
        mb = self.menu = tk.Menu(self.root)
        f = tk.Menu(mb, tearoff=0)
        f.add_command(label="Open ROM…", accelerator="Ctrl+O", command=self.open_rom)
        f.add_command(label="Add game folder…", command=self.add_folder)
        f.add_separator()
        f.add_command(label="Back to library", accelerator="Esc", command=self.show_library)
        f.add_command(label="Quit", command=self.quit)
        mb.add_cascade(label="File", menu=f)

        e = tk.Menu(mb, tearoff=0)
        e.add_checkbutton(label="Pause", accelerator="P", variable=self.pause_var, command=self._toggle_pause)
        e.add_command(label="Reset game", accelerator="R", command=self.reset)
        e.add_separator()
        sc = tk.Menu(e, tearoff=0)
        for s in (1, 2, 3, 4):
            sc.add_radiobutton(label=f"{s}x", value=s, variable=self.scale_var, command=self._scale_menu)
        e.add_cascade(label="Screen size", menu=sc)
        sp = tk.Menu(e, tearoff=0)
        for (name, ipf) in SPEEDS:
            sp.add_radiobutton(label=f"{name} ({ipf:,} instr/frame)", value=ipf,
                               variable=self.speed_var, command=self._speed_menu)
        e.add_cascade(label="Emulation speed", menu=sp)
        mb.add_cascade(label="Emulation", menu=e)

        h = tk.Menu(mb, tearoff=0)
        h.add_command(label="About Project: Phoenix", command=self._about)
        mb.add_cascade(label="Help", menu=h)
        # (the menu bar is only attached while a game runs; the launcher has its own UI)

    # ---------------------------------------------------------- library actions
    def open_rom(self):
        was_running = self.running
        if self.lib.transitioning:
            return
        path = filedialog.askopenfilename(
            title="Choose a Nintendo DS game", initialdir=self.cfg["last_dir"] or HERE,
            filetypes=[("Nintendo DS ROM", "*.nds"), ("All files", "*.*")])
        if not path:
            return
        try:
            self.library.add_rom(path)
        except ValueError as e:
            messagebox.showerror("Can't open that file", f"{os.path.basename(path)}\n\n{e}")
            return
        if not was_running:
            self.lib.rescan(select=os.path.abspath(path))
        self.play(path)

    def add_folder(self):
        if self.lib.transitioning:
            return
        folder = filedialog.askdirectory(title="Choose a folder with .nds games",
                                         initialdir=self.cfg["last_dir"] or HERE)
        if not folder:
            return
        n = self.library.add_folder(folder)
        if self.running:
            self.show_library()
        self.lib.rescan()
        self.lib.toast(f"Added a folder with {n} game{'s' if n != 1 else ''}." if n else
                       "No .nds files found in that folder (looked 2 levels deep).")

    def set_scale(self, n):
        self.scale_var.set(n)
        self.cfg["scale"] = n
        self.cfg.save()

    def set_speed(self, ipf):
        self.speed_var.set(ipf)
        self.cfg["speed"] = ipf
        self.cfg.save()

    def _scale_menu(self):
        self.set_scale(self.scale_var.get())
        if self.running:
            self._apply_scale()
        self.lib.sync_settings()

    def _speed_menu(self):
        self.set_speed(self.speed_var.get())
        self.lib.sync_settings()

    # --------------------------------------------------------------- game view
    def _build_game(self):
        f = self.game_frame = tk.Frame(self.root, bg=BG)
        self.canvas = tk.Canvas(f, bg="black", highlightthickness=0, bd=0)
        self.canvas.pack()
        bar = tk.Frame(f, bg=K.SURF, padx=12, pady=6)
        bar.pack(fill="x")
        self.game_status = tk.Label(bar, text="", bg=K.SURF, fg=K.MUTED)
        self.game_status.pack(side="left")
        tk.Label(bar, text="Esc: library   P: pause   R: reset", bg=K.SURF, fg=K.DIM).pack(side="right")
        self._items = []
        self._imgs = [None, None]

    def _apply_scale(self):
        s = self.scale_var.get()
        self.canvas.configure(width=SCREEN_W * s, height=SCREEN_H * 2 * s)
        self.canvas.delete("all")
        self._items = [self.canvas.create_image(0, i * SCREEN_H * s, anchor="nw") for i in range(2)]
        self._force = True
        self._err_text = None
        self.root.geometry("")  # shrink/grow the window to fit

    def _center(self):
        return (self.lib.winfo_width() / 2, self.lib.winfo_height() / 2)

    def play(self, path, origin=None):
        if self.lib.transitioning:
            return
        if self.running:  # already in a game: just swap to the new one
            self._stop_loop()
            if not self._start_system(path):
                self.show_library()
                return
            self.library.touch_recent(path)
            self._set_title(path)
            self._apply_scale()
            self._begin_loop()
            return
        if not self._start_system(path):
            return
        self.library.touch_recent(path)
        self.lib.curtain_out(origin or self._center(), lambda: self._enter_game(path))

    def _set_title(self, path):
        self.root.title(f"Project: Phoenix - {self.system.rom.header.title or os.path.basename(path)}")

    def _enter_game(self, path):
        self._lib_geometry = self.root.geometry()
        self.lib.pack_forget()
        self.game_frame.pack()
        self.root.minsize(1, 1)
        self.root.resizable(False, False)
        self.root.config(menu=self.menu)
        self.running = True
        self._set_title(path)
        self._apply_scale()
        self.root.focus_set()
        self._begin_loop()

    def _start_system(self, path):
        try:
            self.system = System(Rom.from_file(path))
        except Exception as e:  # bad ROM, unreadable file, impossible load address...
            messagebox.showerror("Can't start that game", f"{os.path.basename(path)}\n\n{e}")
            return False
        self.rom_path = path
        self.renderer = Renderer()
        self.paused = False
        self.pause_var.set(False)
        return True

    def reset(self):
        if self.running and self.rom_path and self._start_system(self.rom_path):
            self._force = True
            self._err_text = None
            self.canvas.delete("err")

    def show_library(self):
        self._stop_loop()
        k = self.lib.k
        if self.running:
            self.running = False
            self.game_frame.pack_forget()
            self.root.config(menu="")
            self.lib.pack(fill="both", expand=True)
            self.root.resizable(True, True)
            self.root.minsize(int(MIN_W * k), int(MIN_H * k))
            self.root.geometry(self._lib_geometry)
            self.root.update_idletasks()
            self.lib.curtain_in(self._center())
            self.lib.rescan(select=self.rom_path)
        elif not self.lib.winfo_ismapped():
            self.lib.pack(fill="both", expand=True)
            self.root.minsize(int(MIN_W * k), int(MIN_H * k))
            self.root.geometry(self._lib_geometry)
        self.root.title("Project: Phoenix")

    def _begin_loop(self):
        self._stop_loop()
        now = time.perf_counter()
        self._next = now
        self._stat_t, self._stat_frames = now, 0
        self._stat_instr = self.system.arm9.icount + self.system.arm7.icount
        self._status_text = ""
        self._job = self.root.after(1, self._tick)

    def _stop_loop(self):
        if self._job is not None:
            self.root.after_cancel(self._job)
            self._job = None

    def _tick(self):
        self._job = None
        if not self.running:
            return
        if not self.paused:
            ipf = self.speed_var.get()
            self.system.run_frame(ipf, ipf // 2)
            self._stat_frames += 1
        self._draw()
        self._update_status()
        # fixed 60 Hz schedule; if we fall behind, resync instead of racing to catch up
        self._next += FRAME_TIME
        now = time.perf_counter()
        if self._next < now - 0.1:
            self._next = now
        self._job = self.root.after(max(1, int((self._next - now) * 1000)), self._tick)

    def _set_screen(self, i, rgb):
        self._imgs[i] = make_image(rgb, self.scale_var.get())
        self.canvas.itemconfigure(self._items[i], image=self._imgs[i])

    def _draw(self):
        top, changed = self.renderer.top(self.system)
        if changed or self._force:
            self._set_screen(0, top)
        if self._force:
            self._set_screen(1, self.renderer.bottom(self.system))
            self._force = False
        # explain it on screen if a CPU stopped (usually an instruction we don't support yet)
        parts = [f"{c.name} stopped at {c._ipc:#010x}: {c.error}" for c in (self.system.arm9, self.system.arm7) if c.dead]
        text = "\n".join(parts)
        if text != self._err_text:
            self._err_text = text
            self.canvas.delete("err")
            if text:
                s = self.scale_var.get()
                self.canvas.create_text(SCREEN_W * s // 2, SCREEN_H * s * 3 // 2, text=text, fill=ERR,
                                        width=SCREEN_W * s - 24, justify="center", tags="err")

    def _update_status(self):
        now = time.perf_counter()
        if now - self._stat_t >= 0.5:
            dt = now - self._stat_t
            instr = self.system.arm9.icount + self.system.arm7.icount
            fps = self._stat_frames / dt
            mips = (instr - self._stat_instr) / dt / 1e6
            self._status_text = f"{fps:.0f} FPS   ·   {mips:.2f} M instr/s   ·   frame {self.system.frame}"
            self._stat_t, self._stat_frames, self._stat_instr = now, 0, instr
        self.game_status.configure(text=("PAUSED   ·   " if self.paused else "") + self._status_text)

    # ------------------------------------------------------------ key handlers
    def _toggle_pause(self):
        if self.running:
            self.paused = self.pause_var.get()

    def _on_escape(self, e=None):
        if self.running:
            self.show_library()

    def _on_pause_key(self, e=None):
        if self.running:
            self.pause_var.set(not self.pause_var.get())
            self._toggle_pause()

    def _on_reset_key(self, e=None):
        self.reset()

    def _about(self):
        messagebox.showinfo("About", f"Project: Phoenix v{__version__}\nA Nintendo DS emulator written in Python.\n\n"
                                     "Early foundation build: ARM instruction set, VRAM display mode, no Thumb yet.")

    def quit(self):
        self._stop_loop()
        self.running = False
        self.cfg.save()
        self.root.destroy()


def run(start=None, scale=None, speed=None, intro=True):
    if sys.platform == "win32":  # crisp, un-blurred window on high-DPI screens
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    root = tk.Tk()
    if not intro:
        App(root, start, scale, speed)
        root.mainloop()
        return

    # Intro: the main window stays hidden while the splash plays. The launcher is built
    # during the splash (so the library is ready) and the window appears as it fades out.
    from .intro import Intro
    root.withdraw()
    state = {}

    def build():
        try:
            state["app"] = App(root, start, scale, speed)
        except BaseException as e:  # callbacks swallow errors, so hand it back to the caller
            state["err"] = e
            root.after(0, root.quit)

    def shown():
        if "err" not in state:
            root.deiconify()

    try:
        Intro(root, build, shown)
    except tk.TclError:  # splash couldn't be created: just open the launcher
        build()
        shown()
    root.mainloop()
    if "err" in state:
        try:
            root.destroy()
        except tk.TclError:
            pass
        raise state["err"]
