"""Turns emulated video memory into RGB pixels (no GUI code in here)."""
import struct
import zlib

SCREEN_W, SCREEN_H = 256, 192
BLACK_SCREEN = bytes(SCREEN_W * SCREEN_H * 3)

# Lookup tables used with bytes.translate(), so the conversion runs at C speed.
# A pixel is 16 bits: lo = GGGRRRRR, hi = xBBBBBGG.
_R = bytes((v & 31) * 255 // 31 for v in range(256))
_B = bytes(((v >> 2) & 31) * 255 // 31 for v in range(256))
_G_LO = bytes((v >> 5) & 7 for v in range(256))          # low 3 bits of green
_G_HI = bytes((v & 3) << 3 for v in range(256))          # high 2 bits of green
_G_EXPAND = bytes((g * 255 // 31) if g < 32 else 0 for g in range(256))


def convert_rgb555(buf) -> bytes:
    """RGB555 (little-endian 16-bit) -> packed RGB888."""
    lo, hi = bytes(buf[0::2]), bytes(buf[1::2])
    n = len(lo)
    # the two green parts never overlap in bits, so one big-int add merges them
    g = (int.from_bytes(lo.translate(_G_LO), "little") +
         int.from_bytes(hi.translate(_G_HI), "little")).to_bytes(n, "little").translate(_G_EXPAND)
    out = bytearray(n * 3)
    out[0::3] = lo.translate(_R)
    out[1::3] = g
    out[2::3] = hi.translate(_B)
    return bytes(out)


def _top_source(system):
    """VRAM bytes for the top screen, or None if it shows nothing we support yet.

    Only "VRAM display" mode (DISPCNT bits 16-17 == 2) from bank A so far.
    Tiled backgrounds, sprites and 3D come later.
    """
    dispcnt = int.from_bytes(system.arm9.bus.io[0:4], "little")
    if (dispcnt >> 16) & 3 == 2 and (dispcnt >> 18) & 3 == 0:
        return bytes(system.mem.vram_a[:SCREEN_W * SCREEN_H * 2])
    return None


def render_top(system) -> bytes:
    src = _top_source(system)
    return convert_rgb555(src) if src is not None else BLACK_SCREEN


class Renderer:
    """Re-converts the screen only when its source memory actually changed."""

    def __init__(self):
        self._src = False  # sentinel: nothing rendered yet
        self._top = BLACK_SCREEN

    def top(self, system):
        """Returns (rgb_bytes, changed_since_last_call)."""
        src = _top_source(system)
        if src == self._src:
            return self._top, False
        self._src = src
        self._top = convert_rgb555(src) if src is not None else BLACK_SCREEN
        return self._top, True

    def bottom(self, system):
        return BLACK_SCREEN  # Engine B not implemented yet


def encode_png(rgb: bytes, w=SCREEN_W, h=SCREEN_H) -> bytes:
    """Minimal PNG writer (fallback image format for old Tk versions)."""
    raw = b"".join(b"\0" + rgb[y * w * 3:(y + 1) * w * 3] for y in range(h))
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
