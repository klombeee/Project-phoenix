#!/usr/bin/env python3
"""Project: Phoenix - Nintendo DS emulator in Python.

    python main.py                 open the launcher (game library)
    python main.py game.nds        open the launcher and start a game right away
    python main.py game.nds --headless 60 --dump out.ppm    no window (testing)
"""
import argparse
import sys

from phoenix import __version__
from phoenix.system import DEFAULT_ARM7_IPF, DEFAULT_ARM9_IPF


def run_headless(args):
    from phoenix.display import render_top
    from phoenix.rom import Rom
    from phoenix.system import System
    rom = Rom.from_file(args.rom)
    h = rom.header
    print(f"Project: Phoenix v{__version__} | {h.title!r} [{h.gamecode}]")
    print(f"  ARM9 entry {h.arm9_entry:#010x}   ARM7 entry {h.arm7_entry:#010x}")
    system = System(rom)
    for _ in range(args.headless):
        system.run_frame(args.arm9_ipf, args.arm9_ipf // 2)
    print(f"ran {system.frame} frames | ARM9 {system.arm9.icount} instr, ARM7 {system.arm7.icount} instr")
    print("ARM9 PC =", hex(system.arm9.r[15]), "| ARM7 PC =", hex(system.arm7.r[15]))
    if args.dump:
        with open(args.dump, "wb") as f:
            f.write(b"P6\n256 192\n255\n" + render_top(system))
        print("saved", args.dump)
    return 0


def main():
    ap = argparse.ArgumentParser(description=f"Project: Phoenix v{__version__}")
    ap.add_argument("rom", nargs="?", help="optional .nds file to start immediately")
    ap.add_argument("--scale", type=int, help="screen size 1-4 (default: saved setting)")
    ap.add_argument("--arm9-ipf", type=int, default=DEFAULT_ARM9_IPF, help="ARM9 instructions per frame")
    ap.add_argument("--no-intro", action="store_true", help="skip the animated intro")
    ap.add_argument("--headless", type=int, metavar="FRAMES", help="run N frames with no window")
    ap.add_argument("--dump", metavar="FILE.ppm", help="(headless) save the top screen as a PPM image")
    args = ap.parse_args()

    if args.headless:
        if not args.rom:
            ap.error("--headless needs a ROM")
        return run_headless(args)

    try:
        from phoenix.gui import run
    except ImportError as e:
        print(f"Can't open the window: {e}\n"
              "tkinter is missing from this Python install. On Debian/Ubuntu: sudo apt install python3-tk\n"
              "(On Windows/macOS, reinstall Python from python.org.) You can still use --headless.",
              file=sys.stderr)
        return 1
    speed = args.arm9_ipf if args.arm9_ipf != DEFAULT_ARM9_IPF else None
    run(start=args.rom, scale=args.scale, speed=speed, intro=not (args.no_intro or args.rom))
    return 0


if __name__ == "__main__":
    sys.exit(main())
