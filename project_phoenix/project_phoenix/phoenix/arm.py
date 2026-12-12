"""ARM interpreter shared by the ARM9 (ARMv5TE) and ARM7 (ARMv4T).

Status: ARM state only. Thumb, banked registers, exceptions/IRQs and
SPSR handling are not implemented yet (see README roadmap).
"""

M = 0xFFFFFFFF


def s32(v):
    return v - 0x100000000 if v & 0x80000000 else v


def add_with_carry(a, b, cin):
    t = a + b + cin
    r = t & M
    return r, t >> 32, ((~(a ^ b) & (a ^ r)) >> 31) & 1


class ARM:
    def __init__(self, bus, is_arm9, name, swi_handler=None):
        self.bus = bus
        self.arm9 = is_arm9
        self.name = name
        self.swi_handler = swi_handler
        self.r = [0] * 16
        self.N = self.Z = self.C = self.V = 0
        self.irq_off = self.fiq_off = 1
        self.thumb = 0
        self.mode = 0x1F  # System mode
        self.branched = False
        self._ipc = 0
        self.icount = 0
        self.dead = False
        self.error = None

    # ---- CPSR ----
    @property
    def cpsr(self):
        return ((self.N << 31) | (self.Z << 30) | (self.C << 29) | (self.V << 28)
                | (self.irq_off << 7) | (self.fiq_off << 6) | (self.thumb << 5) | self.mode)

    def _write_cpsr(self, v, flags, control):
        if flags:
            self.N, self.Z = (v >> 31) & 1, (v >> 30) & 1
            self.C, self.V = (v >> 29) & 1, (v >> 28) & 1
        if control:
            self.irq_off, self.fiq_off = (v >> 7) & 1, (v >> 6) & 1
            self.mode = v & 0x1F

    def _cond(self, c):
        n, z, cf, v = self.N, self.Z, self.C, self.V
        if c == 0: return z == 1
        if c == 1: return z == 0
        if c == 2: return cf == 1
        if c == 3: return cf == 0
        if c == 4: return n == 1
        if c == 5: return n == 0
        if c == 6: return v == 1
        if c == 7: return v == 0
        if c == 8: return cf == 1 and z == 0
        if c == 9: return cf == 0 or z == 1
        if c == 10: return n == v
        if c == 11: return n != v
        if c == 12: return z == 0 and n == v
        if c == 13: return z == 1 or n != v
        return True

    # ---- helpers ----
    def _wr(self, rd, val, interwork=False):
        if rd == 15:
            if interwork and val & 1:
                self.thumb = 1
                self.r[15] = val & ~1 & M
            else:
                self.r[15] = val & ~3 & M
            self.branched = True
        else:
            self.r[rd] = val

    def _setnz(self, v):
        self.N = v >> 31
        self.Z = 1 if v == 0 else 0

    @staticmethod
    def _shift(typ, val, amt, cin, imm_form):
        """Barrel shifter. Returns (result, carry_out)."""
        if typ == 0:  # LSL
            if amt == 0: return val, cin
            if amt < 32: return (val << amt) & M, (val >> (32 - amt)) & 1
            if amt == 32: return 0, val & 1
            return 0, 0
        if typ == 1:  # LSR
            if imm_form and amt == 0: amt = 32
            if amt == 0: return val, cin
            if amt < 32: return val >> amt, (val >> (amt - 1)) & 1
            if amt == 32: return 0, val >> 31
            return 0, 0
        if typ == 2:  # ASR
            if imm_form and amt == 0: amt = 32
            if amt == 0: return val, cin
            if amt >= 32:
                s = val >> 31
                return (M if s else 0), s
            return (s32(val) >> amt) & M, (val >> (amt - 1)) & 1
        # ROR / RRX
        if imm_form and amt == 0:
            return (cin << 31) | (val >> 1), val & 1
        if amt == 0: return val, cin
        amt &= 31
        if amt == 0: return val, val >> 31
        return ((val >> amt) | (val << (32 - amt))) & M, (val >> (amt - 1)) & 1

    # ---- execution ----
    def step(self):
        if self.thumb:
            raise NotImplementedError("Thumb state is not implemented yet")
        pc = self.r[15]
        op = self.bus.read32(pc)
        self._ipc = pc
        self.icount += 1
        self.r[15] = (pc + 8) & M  # PC reads as address + 8 during execution
        self.branched = False
        cond = op >> 28
        if cond == 0xF:
            self._exec_uncond(op)
        elif cond == 14 or self._cond(cond):
            self._exec(op)
        if not self.branched:
            self.r[15] = (pc + 4) & M

    def _exec_uncond(self, op):
        if self.arm9 and (op >> 25) & 7 == 5:  # BLX <imm>
            off = op & 0xFFFFFF
            if off & 0x800000: off -= 0x1000000
            self.r[14] = (self._ipc + 4) & M
            self.r[15] = (self.r[15] + (off << 2) + (((op >> 24) & 1) << 1)) & M
            self.thumb = 1
            self.branched = True
        elif not self.arm9:
            pass  # NV condition on ARMv4: never executes
        else:
            raise NotImplementedError(f"unconditional-space opcode {op:08X}")

    def _exec(self, op):
        t = (op >> 25) & 7
        if t == 0:
            if (op & 0x0FFFFFF0) == 0x012FFF10: return self._bx(self.r[op & 15], False)
            if self.arm9 and (op & 0x0FFFFFF0) == 0x012FFF30: return self._bx(self.r[op & 15], True)
            if self.arm9 and (op & 0x0FFF0FF0) == 0x016F0F10:  # CLZ
                self.r[(op >> 12) & 15] = 32 - self.r[op & 15].bit_length()
                return
            if (op & 0x0FC000F0) == 0x00000090: return self._mul(op)
            if (op & 0x0F8000F0) == 0x00800090: return self._mull(op)
            if (op & 0x90) == 0x90 and (op & 0x60): return self._halfword(op)
        if t in (0, 1):
            if (op & 0x01900000) == 0x01000000: return self._misc(op)
            return self._dataproc(op)
        if t in (2, 3):
            if t == 3 and op & 0x10:
                raise NotImplementedError(f"undefined instruction {op:08X}")
            return self._single(op)
        if t == 4: return self._block(op)
        if t == 5: return self._branch(op)
        if t == 7:
            if op & 0x01000000:  # SWI
                if self.swi_handler:
                    self.swi_handler(self, (op >> 16) & 0xFF)
                return
            if (op & 0x0F000010) == 0x0E000010 and ((op >> 8) & 15) == 15 and self.arm9:
                # CP15 (cache / TCM / control): accepted and ignored for now
                if (op >> 20) & 1:  # MRC
                    rd = (op >> 12) & 15
                    if rd != 15: self.r[rd] = 0
                return
        raise NotImplementedError(f"opcode {op:08X}")

    def _bx(self, target, link):
        if link: self.r[14] = (self._ipc + 4) & M
        if target & 1:
            self.thumb = 1
            self.r[15] = target & ~1 & M
        else:
            self.r[15] = target & ~3 & M
        self.branched = True

    def _branch(self, op):
        off = op & 0xFFFFFF
        if off & 0x800000: off -= 0x1000000
        if op & 0x01000000: self.r[14] = (self._ipc + 4) & M
        self.r[15] = (self.r[15] + (off << 2)) & M
        self.branched = True

    def _misc(self, op):
        if (op & 0x0FBF0FFF) == 0x010F0000:  # MRS (SPSR not modelled)
            self.r[(op >> 12) & 15] = self.cpsr
            return
        if (op & 0x0DB0F000) == 0x0120F000:  # MSR
            if op & 0x02000000:
                rot = ((op >> 8) & 15) * 2
                v = op & 0xFF
                if rot: v = ((v >> rot) | (v << (32 - rot))) & M
            else:
                v = self.r[op & 15]
            if not (op & 0x00400000):  # CPSR only
                self._write_cpsr(v, bool(op & 0x80000), bool(op & 0x10000) and self.mode != 0x10)
            return
        raise NotImplementedError(f"misc opcode {op:08X}")

    def _dataproc(self, op):
        opc = (op >> 21) & 15
        S = (op >> 20) & 1
        rn, rd = (op >> 16) & 15, (op >> 12) & 15
        if 8 <= opc <= 11: S = 1
        c = self.C
        if op & 0x02000000:
            imm, rot = op & 0xFF, ((op >> 8) & 15) * 2
            if rot:
                b = ((imm >> rot) | (imm << (32 - rot))) & M
                sc = b >> 31
            else:
                b, sc = imm, c
        else:
            if op & 0x10:
                b, sc = self._shift((op >> 5) & 3, self.r[op & 15], self.r[(op >> 8) & 15] & 0xFF, c, False)
            else:
                b, sc = self._shift((op >> 5) & 3, self.r[op & 15], (op >> 7) & 31, c, True)
        a = self.r[rn]
        if opc in (0, 8): res = a & b
        elif opc in (1, 9): res = a ^ b
        elif opc == 12: res = a | b
        elif opc == 13: res = b
        elif opc == 14: res = a & ~b & M
        elif opc == 15: res = ~b & M
        else:
            if opc in (2, 10): res, cf, vf = add_with_carry(a, ~b & M, 1)
            elif opc == 3: res, cf, vf = add_with_carry(b, ~a & M, 1)
            elif opc in (4, 11): res, cf, vf = add_with_carry(a, b, 0)
            elif opc == 5: res, cf, vf = add_with_carry(a, b, c)
            elif opc == 6: res, cf, vf = add_with_carry(a, ~b & M, c)
            else: res, cf, vf = add_with_carry(b, ~a & M, c)  # RSC
            if S:
                self._setnz(res); self.C = cf; self.V = vf
            if not 8 <= opc <= 11: self._wr(rd, res)
            return
        if S:
            self._setnz(res); self.C = sc
        if not 8 <= opc <= 11: self._wr(rd, res)

    def _mul(self, op):
        rd, rn, rs, rm = (op >> 16) & 15, (op >> 12) & 15, (op >> 8) & 15, op & 15
        res = self.r[rm] * self.r[rs]
        if op & 0x00200000: res += self.r[rn]
        res &= M
        self.r[rd] = res
        if op & 0x00100000: self._setnz(res)

    def _mull(self, op):
        hi, lo, rs, rm = (op >> 16) & 15, (op >> 12) & 15, (op >> 8) & 15, op & 15
        a, b = self.r[rm], self.r[rs]
        if op & 0x00400000: a, b = s32(a), s32(b)
        res = a * b
        if op & 0x00200000: res += (self.r[hi] << 32) | self.r[lo]
        res &= 0xFFFFFFFFFFFFFFFF
        self.r[lo], self.r[hi] = res & M, res >> 32
        if op & 0x00100000:
            self.N = res >> 63
            self.Z = 1 if res == 0 else 0

    def _single(self, op):
        P, U, B, W, L = (op >> 24) & 1, (op >> 23) & 1, (op >> 22) & 1, (op >> 21) & 1, (op >> 20) & 1
        rn, rd = (op >> 16) & 15, (op >> 12) & 15
        if op & 0x02000000:
            off, _ = self._shift((op >> 5) & 3, self.r[op & 15], (op >> 7) & 31, self.C, True)
        else:
            off = op & 0xFFF
        base = self.r[rn]
        new = (base + off if U else base - off) & M
        addr = new if P else base
        bus = self.bus
        if L:
            if B:
                val = bus.read8(addr)
            else:
                val = bus.read32(addr)
                rot = (addr & 3) * 8
                if rot: val = ((val >> rot) | (val << (32 - rot))) & M
            if (not P) or W: self.r[rn] = new
            self._wr(rd, val, self.arm9)
        else:
            val = self.r[rd]
            if rd == 15: val = (val + 4) & M
            if B: bus.write8(addr, val & 0xFF)
            else: bus.write32(addr, val)
            if (not P) or W: self.r[rn] = new

    def _halfword(self, op):
        P, U, I, W, L = (op >> 24) & 1, (op >> 23) & 1, (op >> 22) & 1, (op >> 21) & 1, (op >> 20) & 1
        rn, rd = (op >> 16) & 15, (op >> 12) & 15
        S, H = (op >> 6) & 1, (op >> 5) & 1
        off = ((((op >> 8) & 15) << 4) | (op & 15)) if I else self.r[op & 15]
        base = self.r[rn]
        new = (base + off if U else base - off) & M
        addr = new if P else base
        if L:
            if H and not S: val = self.bus.read16(addr)
            elif S and not H:
                val = self.bus.read8(addr)
                if val & 0x80: val |= 0xFFFFFF00
            else:
                val = self.bus.read16(addr)
                if val & 0x8000: val |= 0xFFFF0000
            if (not P) or W: self.r[rn] = new
            self._wr(rd, val)
        else:
            if S: raise NotImplementedError(f"LDRD/STRD {op:08X}")
            self.bus.write16(addr, self.r[rd] & 0xFFFF)
            if (not P) or W: self.r[rn] = new

    def _block(self, op):
        P, U, S, W, L = (op >> 24) & 1, (op >> 23) & 1, (op >> 22) & 1, (op >> 21) & 1, (op >> 20) & 1
        rn, rl = (op >> 16) & 15, op & 0xFFFF
        if S: raise NotImplementedError(f"LDM/STM with S bit {op:08X}")
        n = bin(rl).count("1")
        if n == 0: raise NotImplementedError("LDM/STM with empty register list")
        base = self.r[rn]
        if U:
            start, final = base + (4 if P else 0), base + 4 * n
        else:
            start, final = base - 4 * n + (0 if P else 4), base - 4 * n
        addr, final = start & M, final & M
        bus = self.bus
        if L:
            if W: self.r[rn] = final
            for i in range(16):
                if rl >> i & 1:
                    self._wr(i, bus.read32(addr), self.arm9)
                    addr = (addr + 4) & M
        else:
            for i in range(16):
                if rl >> i & 1:
                    v = self.r[i]
                    if i == 15: v = (v + 4) & M
                    bus.write32(addr, v)
                    addr = (addr + 4) & M
            if W: self.r[rn] = final
