# Project: Phoenix

A Nintendo DS emulator written in Python, with its own game launcher.

> **Status: v0.1, a foundation.** It runs the included demo ROMs and simple ARM programs. Commercial games don't run yet (see [Roadmap](#roadmap)).

## Features

- Game launcher with a library, search, recent games and a detail panel
- Animated "Welcome to Phoenix" intro (click or press any key to skip)
- Opens straight into a window, with no terminal
- `.nds` header parsing and direct boot (no BIOS or firmware needed)
- ARM interpreter, memory map and top-screen output
- Pure Python, standard library only (no extra packages to install)

## Requirements

- [Python 3.8 or newer](https://www.python.org/downloads/)
- tkinter (included with Python on Windows and macOS)
  - On Linux: `sudo apt install python3-tk`

## Installation

1. Click the green **Code** button on this page, then **Download ZIP**.
2. Unzip it anywhere.

## How to run

**Windows:** double-click `phoenix_launcher.pyw`. It opens the launcher directly, with no terminal.
You can also use `Start Phoenix.vbs` for a shortcut-friendly launcher.

**Any system:**

```
python main.py
```

Start a game directly:

```
python main.py game.nds
```

Skip the intro:

```
python main.py --no-intro
```

## Using the launcher

| Action | How |
| --- | --- |
| Play the selected game | Press **Play**, double-click it, or hit **Enter** |
| Open a ROM file | **Open ROM** or **Ctrl+O** |
| Add a folder of games | **Add folder** |
| Search | **/** or **Ctrl+F** |
| Move the selection | **Up / Down / PageUp / PageDown** |
| Remove a game from the list | **Delete** (the file is never touched) |
| Back to the library | **Esc** |
| In a game: pause / reset | **P** / **R** |

Screen size (1x to 4x) and emulation speed are remembered between runs.

Two demo ROMs (`bounce.nds` and `test.nds`) are included and show up automatically.

## Settings and errors

- Settings are saved in `~/.project_phoenix/config.json`
- If something goes wrong, an error dialog appears and the details are saved to `~/.project_phoenix/error.log`

## Roadmap

What works now: header parsing, direct boot, the ARM instruction set, main memory, and VRAM bank A.

Still to do, roughly in this order:

1. Thumb instruction set (almost every real game needs it)
2. Banked registers, exceptions and IRQs
3. Interrupt controller, timers, DMA and communication between the two CPUs
4. BIOS routines
5. VRAM banks, 2D graphics (backgrounds and sprites), and the bottom screen
6. Buttons, touchscreen, save data and audio
7. 3D graphics

## Performance note

A real DS runs about 100 million ARM instructions per second across its two CPUs. Plain Python manages roughly 1 to 2 million, so commercial games will run well below real speed. Phoenix runs a fixed number of instructions per frame to stay responsive. Making it much faster would mean moving the CPU and graphics code into a compiled language.

## Legal

Phoenix contains no Nintendo code, BIOS or firmware. Only use ROMs you own or made yourself, and don't share commercial ROMs, BIOS or firmware files.
