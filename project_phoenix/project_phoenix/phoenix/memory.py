"""Memory and bus model. ARM9 and ARM7 each see their own address map."""

M32 = 0xFFFFFFFF


class Memory:
    """Physical memories shared between the two CPUs."""
    def __init__(self):
        self.main_ram = bytearray(4 * 1024 * 1024)   # 0x02000000, mirrored
        self.shared_wram = bytearray(32 * 1024)      # 0x03000000 (fixed 32K for now)
        self.arm7_wram = bytearray(64 * 1024)        # 0x03800000 (ARM7 only)
        self.palette = bytearray(2 * 1024)           # 0x05000000 (ARM9)
        self.vram_a = bytearray(128 * 1024)          # LCDC map @ 0x06800000
        self.oam = bytearray(2 * 1024)               # 0x07000000 (ARM9)
        self.itcm = bytearray(32 * 1024)             # ARM9 ITCM
        self.dtcm = bytearray(16 * 1024)             # ARM9 DTCM (fixed @ 0x00800000)


class Bus:
    """One CPU's view of memory."""
    def __init__(self, mem: Memory, is_arm9: bool):
        self.mem = mem
        self.arm9 = is_arm9
        self.io = bytearray(0x1000)  # 0x04000000-0x04000FFF, plain storage for now
        self.polls = 0               # reads of DISPSTAT/VCOUNT (frame-sync idle detection)

    def _region(self, addr):
        m = self.mem
        top = addr >> 24
        if top == 2:
            return m.main_ram, addr & 0x3FFFFF
        if top == 4:
            off = addr & 0xFFFFFF
            return (self.io, off) if off < 0x1000 else None
        if top == 3:
            if self.arm9:
                return m.shared_wram, addr & 0x7FFF
            return m.arm7_wram, addr & 0xFFFF  # ARM7 WRAM (also mirrored below 0x03800000)
        if self.arm9:
            if top == 0:
                if addr < 0x00800000:
                    return m.itcm, addr & 0x7FFF
                return m.dtcm, addr & 0x3FFF
            if top == 1:
                return m.itcm, addr & 0x7FFF
            if top == 5:
                return m.palette, addr & 0x7FF
            if top == 6 and 0x06800000 <= addr < 0x06820000:
                return m.vram_a, addr - 0x06800000
            if top == 7:
                return m.oam, addr & 0x7FF
        return None  # unmapped: reads 0, writes ignored

    # ---- reads ----
    def read8(self, addr):
        r = self._region(addr & M32)
        return r[0][r[1]] if r else 0

    def read16(self, addr):
        addr &= M32 & ~1
        if addr == 0x04000004 or addr == 0x04000006:
            self.polls += 1
        r = self._region(addr)
        if not r:
            return 0
        b, o = r
        return b[o] | (b[o + 1] << 8)

    def read32(self, addr):
        addr &= M32 & ~3
        if addr == 0x04000004:
            self.polls += 1
        r = self._region(addr)
        if not r:
            return 0
        b, o = r
        return b[o] | (b[o + 1] << 8) | (b[o + 2] << 16) | (b[o + 3] << 24)

    # ---- writes ----
    def write8(self, addr, v):
        r = self._region(addr & M32)
        if r:
            r[0][r[1]] = v & 0xFF

    def write16(self, addr, v):
        r = self._region(addr & M32 & ~1)
        if r:
            b, o = r
            b[o] = v & 0xFF
            b[o + 1] = (v >> 8) & 0xFF

    def write32(self, addr, v):
        r = self._region(addr & M32 & ~3)
        if r:
            b, o = r
            b[o] = v & 0xFF
            b[o + 1] = (v >> 8) & 0xFF
            b[o + 2] = (v >> 16) & 0xFF
            b[o + 3] = (v >> 24) & 0xFF

    def load(self, addr, data):
        """Bulk copy into a contiguous region (used by the boot loader)."""
        r = self._region(addr)
        if r is None or r[1] + len(data) > len(r[0]):
            raise ValueError(f"Cannot load {len(data):#x} bytes at {addr:#010x}")
        r[0][r[1]:r[1] + len(data)] = data
