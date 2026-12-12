"""Nintendo DS ROM (.nds) loading and header parsing."""
import os
import struct
from dataclasses import dataclass


@dataclass
class Header:
    title: str
    gamecode: str
    makercode: str
    arm9_offset: int
    arm9_entry: int
    arm9_ram: int
    arm9_size: int
    arm7_offset: int
    arm7_entry: int
    arm7_ram: int
    arm7_size: int


def parse_header(data: bytes, file_size: int) -> Header:
    """Parse and sanity-check a ROM header. `data` needs at least the first 0x200 bytes."""
    if file_size < 0x200 or len(data) < 0x40:
        raise ValueError("File too small to be a DS ROM")
    u32 = lambda off: struct.unpack_from("<I", data, off)[0]
    h = Header(
        title=data[0:12].split(b"\0")[0].decode("ascii", "replace").strip(),
        gamecode=data[0x0C:0x10].decode("ascii", "replace"),
        makercode=data[0x10:0x12].decode("ascii", "replace"),
        arm9_offset=u32(0x20), arm9_entry=u32(0x24), arm9_ram=u32(0x28), arm9_size=u32(0x2C),
        arm7_offset=u32(0x30), arm7_entry=u32(0x34), arm7_ram=u32(0x38), arm7_size=u32(0x3C),
    )
    if h.arm9_size == 0 or h.arm9_offset < 0x200:
        raise ValueError("Doesn't look like a Nintendo DS ROM")
    for name, off, size in (("ARM9", h.arm9_offset, h.arm9_size), ("ARM7", h.arm7_offset, h.arm7_size)):
        if off + size > file_size:
            raise ValueError(f"{name} binary extends past the end of the file (truncated ROM?)")
    return h


class Rom:
    def __init__(self, data: bytes):
        self.data = data
        self.header = parse_header(data, len(data))

    @classmethod
    def from_file(cls, path):
        with open(path, "rb") as f:
            return cls(f.read())

    @staticmethod
    def peek(path):
        """Read only the header. Returns (Header, file_size)."""
        size = os.path.getsize(path)
        with open(path, "rb") as f:
            head = f.read(0x200)
        return parse_header(head, size), size

    @property
    def arm9_bin(self):
        h = self.header
        return self.data[h.arm9_offset:h.arm9_offset + h.arm9_size]

    @property
    def arm7_bin(self):
        h = self.header
        return self.data[h.arm7_offset:h.arm7_offset + h.arm7_size]
