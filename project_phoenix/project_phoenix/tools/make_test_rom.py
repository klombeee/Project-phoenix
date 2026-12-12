#!/usr/bin/env python3
"""Builds a tiny homebrew-style .nds that paints a colour gradient on the top
screen using VRAM display mode. Useful for testing Phoenix without game ROMs.

Usage: python tools/make_test_rom.py [out.nds]
"""
import struct
import sys

AL = 0xE0000000


def dp_imm(opc, rd, rn, imm, rot=0, s=0):
    return AL | 0x02000000 | (opc << 21) | (s << 20) | (rn << 16) | (rd << 12) | (rot << 8) | imm


def dp_reg(opc, rd, rn, rm, typ=0, amt=0, s=0):
    return AL | (opc << 21) | (s << 20) | (rn << 16) | (rd << 12) | (amt << 7) | (typ << 5) | rm


def branch(cond, here, target):
    off = ((target - (here + 8)) >> 2) & 0xFFFFFF
    return (cond << 28) | 0x0A000000 | off


MOV, CMP, ADD, ORR = 13, 10, 4, 12
LSL, LSR = 0, 1

BASE = 0x02000000
code, lits = [], []


def ldr_lit(rd, value):
    lits.append(value)
    code.append(("lit", rd, len(lits) - 1))


def emit(w):
    code.append(w)


ldr_lit(0, 0x04000000)           # DISPCNT_A
ldr_lit(1, 0x00020000)           # display mode 2 = VRAM display, bank A
emit(AL | 0x05800000 | (0 << 16) | (1 << 12))   # str r1,[r0]
ldr_lit(2, 0x06800000)           # VRAM bank A (LCDC)
emit(dp_imm(MOV, 6, 0, 0))                      # y = 0
yloop = len(code)
emit(dp_imm(MOV, 5, 0, 0))                      # x = 0
xloop = len(code)
emit(dp_reg(MOV, 4, 0, 5, LSR, 3))              # r4 = x >> 3        (red)
emit(dp_reg(MOV, 7, 0, 6, LSR, 3))              # r7 = y >> 3
emit(dp_reg(ORR, 4, 4, 7, LSL, 5))              # r4 |= r7 << 5      (green)
emit(dp_imm(ORR, 4, 4, 0x40, 12))               # r4 |= 0x4000       (blue = 16)
emit(0xE0C240B2)                                # strh r4,[r2],#2
emit(dp_imm(ADD, 5, 5, 1))                      # x++
emit(dp_imm(CMP, 0, 5, 1, 12, 1))               # cmp x,#256
code.append(("b", 1, xloop))                    # bne xloop
emit(dp_imm(ADD, 6, 6, 1))                      # y++
emit(dp_imm(CMP, 0, 6, 192, 0, 1))              # cmp y,#192
code.append(("b", 1, yloop))                    # bne yloop
code.append(("b", 14, None))                    # b .  (spin forever)

# resolve labels / literal pool
n = len(code)
words = []
for i, c in enumerate(code):
    here = BASE + 4 * i
    if isinstance(c, int):
        words.append(c)
    elif c[0] == "lit":
        lit_addr = BASE + 4 * (n + c[2])
        words.append(0xE59F0000 | (c[1] << 12) | (lit_addr - (here + 8)))
    else:
        target = here if c[2] is None else BASE + 4 * c[2]
        words.append(branch(0xE if c[1] == 14 else c[1], here, target))
words += lits
arm9 = struct.pack(f"<{len(words)}I", *words)
arm7 = struct.pack("<I", branch(0xE, 0x02380000, 0x02380000))  # ARM7: b .

hdr = bytearray(0x4000)
hdr[0:12] = b"PHOENIXTEST\0"
hdr[0x0C:0x10] = b"PHXT"
struct.pack_into("<8I", hdr, 0x20, 0x4000, BASE, BASE, len(arm9),
                 0x5000, 0x02380000, 0x02380000, len(arm7))
rom = bytes(hdr) + arm9 + bytes(0x5000 - 0x4000 - len(arm9)) + arm7

out = sys.argv[1] if len(sys.argv) > 1 else "test.nds"
with open(out, "wb") as f:
    f.write(rom)
print(f"wrote {out} ({len(rom)} bytes)")
