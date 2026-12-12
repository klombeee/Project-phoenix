#!/usr/bin/env python3
"""Builds bounce.nds: a 16x16 square that bounces around the top screen and
cycles colour. Uses only things Phoenix supports today (VRAM display mode).

Usage: python tools/make_2d_demo.py [out.nds]
"""
import sys
from nds_asm import *

TST = 8
LDR = lambda rd, rn: 0xE5900000 | (rn << 16) | (rd << 12)   # ldr rd,[rn]

BG = 0x2400   # dark blue background (RGB555)

a = Asm()
a.ldr(0, 0x04000000); a.ldr(1, 0x00020000)
a.emit(str_w(1, 0))                              # DISPCNT = VRAM display mode, bank A
a.ldr(0, 0x06800000)                             # r0 = VRAM base
a.ldr(11, BG)                                    # r11 = background colour
a.ldr(12, 0x03E0)                                # r12 = square colour
a.ldr(6, 0x04000004)                             # r6 = &DISPSTAT (bit 0 = VBlank)
a.emit(dp_reg(MOV, 7, 0, 0))                     # r7 = r0
a.ldr(8, 256 * 192)
a.label("fill")                                  # paint the whole screen once
a.emit(strh_post(11, 7, 2))
a.emit(dp_imm(SUB, 8, 8, 1, s=1))
a.b("fill", NE)
a.emit(dp_imm(MOV, 1, 0, 20)); a.emit(dp_imm(MOV, 2, 0, 10))   # x=20 y=10
a.emit(dp_imm(MOV, 3, 0, 2));  a.emit(dp_imm(MOV, 4, 0, 1))    # dx=2 dy=1

a.label("main")
a.label("wait_active")                           # wait for VBlank to end = new frame
a.emit(LDR(7, 6)); a.emit(dp_imm(TST, 0, 7, 1, s=1)); a.b("wait_active", NE)
a.emit(dp_reg(MOV, 5, 0, 11)); a.b("draw", link=True)          # erase old square
a.emit(dp_reg(ADD, 1, 1, 3));  a.emit(dp_reg(ADD, 2, 2, 4))    # move
for reg, vel, edge in ((1, 3, 0), (1, 3, 240), (2, 4, 0), (2, 4, 176)):
    a.emit(dp_imm(CMP, 0, reg, edge, s=1))                     # at an edge?
    a.emit(dp_imm(RSB, vel, vel, 0, cond=EQ))                  #   velocity = -velocity
a.emit(dp_imm(ADD, 12, 12, 0x21))                              # cycle colour
a.emit(dp_imm(BIC, 12, 12, 0x80, 12))                          # keep it 15-bit
a.emit(dp_reg(MOV, 5, 0, 12)); a.b("draw", link=True)          # draw new square
a.label("wait_vblank")                           # idle until the frame is over
a.emit(LDR(7, 6)); a.emit(dp_imm(TST, 0, 7, 1, s=1)); a.b("wait_vblank", EQ)
a.b("main")

a.label("draw")                                  # draw 16x16 square, colour r5, at (r1,r2)
a.emit(dp_reg(MOV, 7, 0, 2, LSL, 8))             # r7 = y*256
a.emit(dp_reg(ADD, 7, 7, 1))                     # + x
a.emit(dp_reg(ADD, 7, 0, 7, LSL, 1))             # r7 = vram + r7*2
a.emit(dp_imm(MOV, 8, 0, 16))                    # rows
a.label("row")
a.emit(dp_imm(MOV, 9, 0, 16))                    # cols
a.emit(dp_reg(MOV, 10, 0, 7))
a.label("col")
a.emit(strh_post(5, 10, 2))
a.emit(dp_imm(SUB, 9, 9, 1, s=1)); a.b("col", NE)
a.emit(dp_imm(ADD, 7, 7, 2, 12))                 # next row (+512 bytes)
a.emit(dp_imm(SUB, 8, 8, 1, s=1)); a.b("row", NE)
a.emit(dp_reg(MOV, 15, 0, 14))                   # return (mov pc, lr)

out = sys.argv[1] if len(sys.argv) > 1 else "bounce.nds"
open(out, "wb").write(build_nds(a.assemble(), "PHX BOUNCE", "PHXB"))
print("wrote", out)
