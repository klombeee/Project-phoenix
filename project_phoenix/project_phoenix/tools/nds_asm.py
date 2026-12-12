"""Tiny ARM assembler + .nds builder used by Phoenix's test ROM generators."""
import struct

AL, EQ, NE = 0xE, 0x0, 0x1
AND, EOR, SUB, RSB, ADD, CMP, ORR, MOV, BIC = 0, 1, 2, 3, 4, 10, 12, 13, 14
LSL, LSR = 0, 1


def dp_imm(op, rd, rn, imm, rot=0, s=0, cond=AL):
    """Data-processing with an immediate: value = imm ROR (2*rot)."""
    return (cond << 28) | 0x02000000 | (op << 21) | (s << 20) | (rn << 16) | (rd << 12) | (rot << 8) | imm


def dp_reg(op, rd, rn, rm, typ=0, amt=0, s=0, cond=AL):
    return (cond << 28) | (op << 21) | (s << 20) | (rn << 16) | (rd << 12) | (amt << 7) | (typ << 5) | rm


def str_w(rd, rn):            # str rd,[rn]
    return 0xE5800000 | (rn << 16) | (rd << 12)


def strh_post(rd, rn, imm):   # strh rd,[rn],#imm
    return 0xE0C000B0 | (rn << 16) | (rd << 12) | ((imm >> 4) << 8) | (imm & 15)


class Asm:
    def __init__(self, base=0x02000000):
        self.base, self.items, self.labels, self.lits = base, [], {}, []

    def emit(self, word):
        self.items.append(word)

    def label(self, name):
        self.labels[name] = len(self.items)

    def ldr(self, rd, value):             # ldr rd,=value (literal pool)
        self.lits.append(value)
        self.items.append(("lit", rd, len(self.lits) - 1))

    def b(self, target, cond=AL, link=False):
        self.items.append(("b", cond, target, link))

    def assemble(self):
        n, words = len(self.items), []
        for i, it in enumerate(self.items):
            here = self.base + 4 * i
            if isinstance(it, int):
                words.append(it)
            elif it[0] == "lit":
                words.append(0xE59F0000 | (it[1] << 12) | (self.base + 4 * (n + it[2]) - (here + 8)))
            else:
                _, cond, target, link = it
                off = ((self.base + 4 * self.labels[target] - (here + 8)) >> 2) & 0xFFFFFF
                words.append((cond << 28) | (0x0B000000 if link else 0x0A000000) | off)
        words += self.lits
        return struct.pack(f"<{len(words)}I", *words)


def build_nds(arm9, title, gamecode, base=0x02000000):
    arm7 = struct.pack("<I", 0xEAFFFFFE)   # b .   (ARM7 just spins)
    hdr = bytearray(0x4000)
    hdr[0:12] = title.encode()[:11].ljust(12, b"\0")
    hdr[0x0C:0x10] = gamecode.encode()[:4]
    struct.pack_into("<8I", hdr, 0x20, 0x4000, base, base, len(arm9),
                     0x5000, 0x02380000, 0x02380000, len(arm7))
    return bytes(hdr) + arm9 + bytes(0x5000 - 0x4000 - len(arm9)) + arm7
