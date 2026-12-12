# Project: Phoenix

A Nintendo DS emulator written in Python. This is **v0.1 - a foundation**, not a
game-playing emulator yet.

## Quick start

**Double-click `phoenix_launcher.pyw`** (Windows - it opens the window directly, no terminal) or
`Start Phoenix.vbs` / `Start Phoenix.bat`. From a terminal you can also run:

    python main.py

The launcher opens with an animated "Welcome to Phoenix" intro (click or press any key to skip it,
or start with `--no-intro`). Errors are shown in a dialog and saved to `~/.project_phoenix/error.log`.

That opens the Phoenix launcher: your game library on the left, a detail panel with
your settings on the right. Pick a game and press **Play** (or double-click it, or hit Enter).
The game runs inside the same window; **Esc** takes you back to the library.

- **Open ROM** (Ctrl+O) - pick any `.nds` file and play it immediately
- **Add folder** - scan a folder (2 levels deep) so all its games show up in the library
- **Search** (press `/` or Ctrl+F) filters instantly; **Recent** tab shows what you played last
- **Up / Down / PageUp / PageDown** move the selection, **Delete** removes a game from the list
  (the file is never touched)
- **Screen size** 1x-4x and **Emulation speed** presets are remembered between runs
- In a game: **P** pause, **R** reset, **Esc** back to the library, and the Emulation menu has the same options

The launcher is drawn entirely on one canvas with eased animations (hover, selection, smooth
scrolling, list reflow, detail panel cross-fade, ripple transition into/out of a game). It still
uses only the Python standard library, scales with Windows display scaling, and uses ~0% CPU
when nothing is moving. The drawing/animation helpers live in `phoenix/ui_kit.py`, the launcher
itself in `phoenix/launcher.py`.

Included demos (`bounce.nds`, `test.nds`) show up automatically. Rebuild them with:

    python tools/make_2d_demo.py bounce.nds
    python tools/make_test_rom.py test.nds

Settings are saved in `~/.project_phoenix/config.json`.
Command line extras: `python main.py game.nds` starts a game directly;
`python main.py game.nds --headless 60 --dump out.ppm` runs without a window.

## What works

- `.nds` header parsing and direct boot (no BIOS or firmware needed)
- Memory map: main RAM, shared/ARM7 WRAM, TCM, palette, VRAM bank A (LCDC), OAM, IO storage
- ARM-state interpreter: data processing, barrel shifter, MUL/MLA/long multiplies,
  LDR/STR, LDRH/STRH/LDRSB/LDRSH, LDM/STM, B/BL/BX/BLX, CLZ, MRS/MSR, SWI hook,
  CP15 accesses accepted and ignored
- Launcher + game window in one tkinter app (standard library only); top screen output in "VRAM display" mode

## Not done yet (suggested order)

1. **Thumb instruction set** (almost every real game needs it)
2. Banked registers, SPSR, exceptions and IRQs
3. Interrupt controller, timers, DMA, IPC FIFO/sync between the two CPUs
4. HLE BIOS routines (currently every SWI is logged and ignored)
5. VRAM bank mapping (VRAMCNT), 2D engines (backgrounds, sprites), the bottom screen
6. Keys + touchscreen, cart save types, audio
7. 3D engine
8. Retail ROMs: the first 2 KB of ARM9 code (secure area) can be KEY1-encrypted in dumps

## Performance reality check

A real DS executes ~100 million ARM instructions per second between its two CPUs.
Pure CPython manages roughly 1-2 million. That means commercial games will run
far below real time no matter how good the code is. Phoenix therefore runs a fixed
instruction budget per frame (`--arm9-ipf`, `--arm7-ipf`). To go faster later, move the
CPU core and renderer into a compiled extension (Cython, Rust via PyO3, or C)
and keep Python for the UI and glue.

## Legal

Write your own code; don't distribute commercial ROMs, BIOS or firmware.
