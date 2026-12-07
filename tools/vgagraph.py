"""Reader for Wolf3D-engine VGAGRAPH files (VGAHEAD offsets + VGADICT Huffman tree).

Chunk 0 is the picture size table, chunks 1-2 are fonts (STARTFONT), and
pictures start at chunk 3 (STARTPICS) stored as four interleaved VGA planes.
"""

import struct
from pathlib import Path


def huff_expand(src: bytes, length: int, tree: list[tuple[int, int]]) -> bytes:
    """Expand Wolf3D Huffman stream (node 254 is root; <256 is leaf, else node-256)."""
    out = bytearray()
    node = 254
    pos, bit = 0, 0
    src_len = len(src)
    while len(out) < length and pos < src_len:
        b = src[pos]
        val = tree[node][(b >> bit) & 1]
        bit += 1
        if bit == 8:
            bit, pos = 0, pos + 1
        if val < 256:
            out.append(val)
            node = 254
        else:
            node = val - 256
    return bytes(out)


class VGAGraph:
    """Decode pictures, fonts, and text chunks from VGAHEAD/VGAGRAPH/VGADICT."""

    def __init__(self, head: bytes, graph: bytes, dictionary: bytes):
        self.graph = graph
        self.offsets = [
            int.from_bytes(head[i : i + 3], "little")
            for i in range(0, len(head) - 2, 3)
        ]
        words = struct.unpack("<510H", dictionary[:1020])
        self.tree = [(words[2 * i], words[2 * i + 1]) for i in range(255)]
        self.picsizes: list[tuple[int, int]] = []
        if len(self.offsets) > 1 and self.offsets[0] != 0xFFFFFF:
            end0 = next((o for o in self.offsets[1:] if o != 0xFFFFFF), len(graph))
            raw = graph[self.offsets[0] + 4 : end0] + b"\0" * 4096
            # The DOS games expand the size table to NUMPICS entries whatever its stored
            # length says (some editors wrote a short one: Project Totengraeber's says 367
            # bytes, 91 pictures, but its status bar digits, faces and keys follow). Read
            # it in full and keep each size whose picture chunk holds exactly w*h pixels.
            sizes = huff_expand(raw, (len(self.offsets) - 1) * 4, self.tree)
            for i in range(0, len(sizes) - 3, 4):
                w, h = struct.unpack_from("<2H", sizes, i)
                n = i // 4 + 3
                start = self.offsets[n] if n < len(self.offsets) else 0xFFFFFF
                if not w or not h or start == 0xFFFFFF or start + 4 > len(graph):
                    break
                if struct.unpack_from("<I", graph, start)[0] != w * h:
                    break
                self.picsizes.append((w, h))

    @property
    def chunk_count(self) -> int:
        return max(0, len(self.offsets) - 1)

    def chunk(self, n: int) -> bytes:
        if n < 0 or n >= len(self.offsets):
            return b""
        start = self.offsets[n]
        if start == 0xFFFFFF or start + 4 > len(self.graph):
            return b""
        end = next((o for o in self.offsets[n + 1 :] if o != 0xFFFFFF), len(self.graph))
        data = self.graph[start:end]
        length = struct.unpack_from("<I", data, 0)[0]
        return huff_expand(data[4:], length, self.tree)

    def article(self, n: int) -> str:
        """Decode a text/help/end article chunk as Latin-1 text."""
        raw = self.chunk(n)
        return raw.split(b"\x1a", 1)[0].decode("latin1", errors="replace").replace("\r\n", "\n")

    def picture_pixels(self, n: int, first: int = 3) -> tuple[int, int, bytes]:
        """Return (width, height, linear_palette_indices) for picture chunk ``n``."""
        w, h = self.picsizes[n - first]
        data = self.chunk(n)
        quarter = (w // 4) * h
        out = bytearray(w * h)
        for y in range(h):
            row = y * w
            for x in range(w):
                out[row + x] = data[(y * (w // 4) + x // 4) + (x % 4) * quarter]
        return w, h, bytes(out)

    def picture(self, n: int, palette: list[tuple[int, int, int]], first: int = 3):
        """Return a Pillow RGB Image for picture chunk ``n`` (requires Pillow)."""
        from PIL import Image

        w, h, indices = self.picture_pixels(n, first=first)
        im = Image.new("RGB", (w, h))
        im.putdata([palette[idx] for idx in indices])
        return im


def load_palette(path: str | Path) -> list[tuple[int, int, int]]:
    """Load a JASC-PAL 256-color palette file."""
    vals = list(map(int, Path(path).read_text().split()[3:]))
    return [(vals[i], vals[i + 1], vals[i + 2]) for i in range(0, 768, 3)]
