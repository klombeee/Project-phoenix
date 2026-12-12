"""Ties the CPUs, memory and ROM together. Handles direct boot and frame stepping."""
from .arm import ARM
from .memory import Memory, Bus
from .rom import Rom

# Python is far too slow to run the DS in real time, so each frame executes a
# fixed instruction budget instead of the real ~1.1M (ARM9) / ~0.56M (ARM7) cycles.
DEFAULT_ARM9_IPF = 20000
DEFAULT_ARM7_IPF = 10000


class System:
    def __init__(self, rom: Rom):
        self.rom = rom
        self.mem = Memory()
        self.arm9 = ARM(Bus(self.mem, True), True, "ARM9", self._swi)
        self.arm7 = ARM(Bus(self.mem, False), False, "ARM7", self._swi)
        self.frame = 0
        self._swi_seen = set()
        self.direct_boot()

    def direct_boot(self):
        """Skip firmware: copy both binaries into RAM and jump to their entry points."""
        h = self.rom.header
        self.arm9.bus.load(0x027FFE00, self.rom.data[:0x170])  # cart header copy
        self.arm9.bus.load(h.arm9_ram, self.rom.arm9_bin)
        self.arm7.bus.load(h.arm7_ram, self.rom.arm7_bin)
        self.arm9.r[15], self.arm9.r[13] = h.arm9_entry, 0x00803EC0
        self.arm7.r[15], self.arm7.r[13] = h.arm7_entry, 0x0380FD80

    def _swi(self, cpu, num):
        """HLE BIOS stub: log unknown calls once, treat them as no-ops."""
        if num == 0x03:  # WaitByLoop
            return
        key = (cpu.name, num)
        if key not in self._swi_seen:
            self._swi_seen.add(key)
            print(f"[{cpu.name}] unimplemented BIOS call SWI {num:#04x} (ignored)")

    def _set_vblank(self, on):
        """Drive DISPSTAT bit 0 and VCOUNT so games can wait for the next frame."""
        for cpu in (self.arm9, self.arm7):
            io = cpu.bus.io
            if on:
                io[4] |= 1
                io[6], io[7] = 192, 0
            else:
                io[4] &= 0xFE
                io[6] = io[7] = 0

    CHUNK = 128

    def _run(self, cpu, count):
        if cpu.dead:
            return
        # A CPU parked on `b .` can't do anything until interrupts exist, so don't
        # burn Python time on it. (Revisit once IRQs are implemented.)
        if not cpu.thumb and cpu.bus.read32(cpu.r[15]) == 0xEAFFFFFE:
            return
        bus, step, left = cpu.bus, cpu.step, count
        bus.polls = 0
        try:
            while left > 0:
                n = min(self.CHUNK, left)
                for _ in range(n):
                    step()
                left -= n
                # Frame-sync idle detection: if the CPU is hammering DISPSTAT/VCOUNT it is
                # waiting for the next display phase, and nothing changes until then.
                if bus.polls >= 8:
                    break
                bus.polls = 0
        except NotImplementedError as e:
            cpu.dead, cpu.error = True, str(e)
            print(f"[{cpu.name}] stopped at PC={cpu._ipc:#010x}: {e}")

    def run_frame(self, arm9_ipf=DEFAULT_ARM9_IPF, arm7_ipf=DEFAULT_ARM7_IPF):
        """One frame: ~80% of the budget in the visible period, then VBlank."""
        for vblank, share in ((False, 0.8), (True, 0.2)):
            self._set_vblank(vblank)
            self._run(self.arm9, int(arm9_ipf * share))
            self._run(self.arm7, int(arm7_ipf * share))
        self.frame += 1
