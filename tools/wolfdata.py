"""Readers for Wolf3D/Spear-engine data files: MAPHEAD/GAMEMAPS, VSWAP, AUDIOHED/AUDIOT.

Sources can be plain filesystem paths or ``archive.zip::member`` references.
"""

import struct
import zipfile
from dataclasses import dataclass
from pathlib import Path


def read(src: str | Path) -> bytes:
    """Read raw bytes from a file path or ``archive.zip::member`` string."""
    s = str(src)
    if "::" in s:
        archive, member = s.split("::", 1)
        with zipfile.ZipFile(archive) as z:
            names = {n.upper(): n for n in z.namelist()}
            return z.read(names[member.upper()])
    return Path(src).read_bytes()


def carmack_expand(src: bytes, length: int) -> list[int]:
    """Expand Carmack-compressed 16-bit word stream to ``length`` bytes."""
    out: list[int] = []
    i = 0
    words = length // 2
    while len(out) < words:
        ch = struct.unpack_from("<H", src, i)[0]
        i += 2
        hi = ch >> 8
        count = ch & 0xFF
        if hi == 0xA7:  # near pointer
            if count == 0:
                out.append((ch & 0xFF00) | src[i])
                i += 1
            else:
                off = src[i]
                i += 1
                base = len(out) - off
                for k in range(count):
                    out.append(out[base + k])
        elif hi == 0xA8:  # far pointer
            if count == 0:
                out.append((ch & 0xFF00) | src[i])
                i += 1
            else:
                off = struct.unpack_from("<H", src, i)[0]
                i += 2
                for k in range(count):
                    out.append(out[off + k])
        else:
            out.append(ch)
    return out


def rlew_expand(words: list[int], rlewtag: int) -> list[int]:
    """Expand RLEW-compressed word stream (skipping leading byte-length word)."""
    out: list[int] = []
    i = 1
    n = len(words)
    while i < n:
        w = words[i]
        if w == rlewtag and i + 2 < n:
            count, value = words[i + 1], words[i + 2]
            out.extend([value] * count)
            i += 3
        else:
            out.append(w)
            i += 1
    return out


@dataclass
class Map:
    index: int
    name: str
    width: int
    height: int
    planes: list[list[int]]

    def used_walls(self) -> set[int]:
        """Plane-0 tile codes in wall range (1..89)."""
        return {c for c in self.planes[0] if 0 < c < 90} if self.planes else set()

    def used_doors(self) -> set[int]:
        """Plane-0 tile codes in door range (90..105)."""
        return {c for c in self.planes[0] if 90 <= c <= 105} if self.planes else set()

    def used_objects(self) -> set[int]:
        """Non-zero plane-1 object codes."""
        return {c for c in self.planes[1] if c > 0} if len(self.planes) > 1 else set()


def read_maps(maphead: bytes, gamemaps: bytes, carmack: bool = True) -> list[Map]:
    """Decode all non-empty maps from a MAPHEAD + GAMEMAPS pair."""
    rlew = struct.unpack_from("<H", maphead, 0)[0]
    count = (len(maphead) - 2) // 4
    offsets = struct.unpack_from(f"<{count}I", maphead, 2)
    maps: list[Map] = []
    for idx, off in enumerate(offsets):
        if off in (0, 0xFFFFFFFF) or off + 38 > len(gamemaps):
            continue
        pofs = struct.unpack_from("<3I", gamemaps, off)
        plen = struct.unpack_from("<3H", gamemaps, off + 12)
        w, h = struct.unpack_from("<2H", gamemaps, off + 18)
        if w == 0 or h == 0:
            continue
        name = gamemaps[off + 22 : off + 38].split(b"\0", 1)[0].decode("latin1").strip()
        planes: list[list[int]] = []
        for p in range(3):
            if not plen[p] or pofs[p] + plen[p] > len(gamemaps):
                planes.append([])
                continue
            raw = gamemaps[pofs[p] : pofs[p] + plen[p]]
            # RLEW-only editors (MapEdit) store final byte size in word 0.
            if carmack and len(raw) >= 2 and struct.unpack_from("<H", raw, 0)[0] != w * h * 2:
                exp_len = struct.unpack_from("<H", raw, 0)[0]
                words = carmack_expand(raw[2:], exp_len)
            else:
                words = list(struct.unpack_from(f"<{len(raw) // 2}H", raw))
            planes.append(rlew_expand(words, rlew)[: w * h])
        maps.append(Map(idx, name, w, h, planes))
    return maps


class VSwap:
    """Reader for Wolf3D-engine VSWAP.* page archives (walls, sprites, digi sounds)."""

    def __init__(self, data: bytes):
        self.data = data
        self.chunks, self.sprite_start, self.sound_start = struct.unpack_from("<3H", data, 0)
        self.offsets = struct.unpack_from(f"<{self.chunks}I", data, 6)
        self.lengths = struct.unpack_from(f"<{self.chunks}H", data, 6 + 4 * self.chunks)

    @property
    def wall_count(self) -> int:
        return self.sprite_start

    @property
    def sprite_count(self) -> int:
        return self.sound_start - self.sprite_start

    @property
    def sound_page_count(self) -> int:
        return self.chunks - self.sound_start

    def chunk(self, i: int) -> bytes:
        off, length = self.offsets[i], self.lengths[i]
        if not off or not length:
            return b""
        return self.data[off : off + length]

    def wall(self, i: int) -> bytes:
        """64x64 column-major palette indices."""
        return self.chunk(i)

    def sprite(self, i: int) -> list[list[int | None]] | None:
        """Return 64x64 row-major palette indices (or None for transparent)."""
        c = self.chunk(self.sprite_start + i)
        if len(c) < 4:
            return None
        px: list[list[int | None]] = [[None] * 64 for _ in range(64)]
        left, right = struct.unpack_from("<2H", c, 0)
        if left > right or right >= 64:
            return None
        cmds = struct.unpack_from(f"<{right - left + 1}H", c, 4)
        for col, cmd in zip(range(left, right + 1), cmds):
            p = cmd
            while p + 2 <= len(c):
                end = struct.unpack_from("<H", c, p)[0]
                if end == 0:
                    break
                src = struct.unpack_from("<h", c, p + 2)[0]
                start = struct.unpack_from("<H", c, p + 4)[0]
                for y in range(start // 2, end // 2):
                    if 0 <= y < 64 and 0 <= src + y < len(c):
                        px[y][col] = c[src + y]
                p += 6
        return px

    def sprite_bounds(self, i: int) -> tuple[int, int, int, int] | None:
        """Return (min_x, min_y, max_x, max_y) of non-transparent pixels, or None."""
        px = self.sprite(i)
        if not px:
            return None
        xs = [x for y in range(64) for x in range(64) if px[y][x] is not None]
        ys = [y for y in range(64) for x in range(64) if px[y][x] is not None]
        if not xs:
            return None
        return (min(xs), min(ys), max(xs), max(ys))


class AudioArchive:
    """Reader for Wolf3D AUDIOHED.* + AUDIOT.* archives."""

    def __init__(self, head: bytes, data: bytes):
        self.data = data
        n = len(head) // 4
        self.offsets = struct.unpack_from(f"<{n}I", head, 0)

    @property
    def chunk_count(self) -> int:
        return max(0, len(self.offsets) - 1)

    def chunk(self, i: int) -> bytes:
        if i < 0 or i + 1 >= len(self.offsets):
            return b""
        start, end = self.offsets[i], self.offsets[i + 1]
        if end <= start or end > len(self.data):
            return b""
        return self.data[start:end]

    def imf_tracks(self) -> list[tuple[int, bytes]]:
        """Return [(song_index, raw_imf_bytes)] for the trailing IMF music bank.

        song_index is the game's music enum value (chunk - STARTMUSIC). Wolf3D-style
        AUDIOT files mark the start of the music bank with a 4-byte ``!ID!`` chunk;
        when it is present it is authoritative (song headers may be edited/oversized,
        which broke the old backwards scan for Project Totengraeber). Otherwise fall
        back to scanning back from the last chunk. Length headers larger than the
        chunk are clamped so players never read past the song.
        """
        ids = [i for i in range(self.chunk_count) if self.chunk(i)[:4] == b"!ID!"]
        if ids:
            start = ids[-1] + 1
            end = self.chunk_count - 1
            while end >= start and len(self.chunk(end)) < 16:
                end -= 1
            out: list[tuple[int, bytes]] = []
            for chunk_i in range(start, end + 1):
                c = self.chunk(chunk_i)
                if len(c) >= 16:
                    out.append((chunk_i - start, self._clamp_imf(c)))
            if out:
                return out
        end = self.chunk_count - 1
        while end >= 0 and len(self.chunk(end)) < 64:
            end -= 1
        if end < 0:
            return []
        start = end + 1
        for i in range(end, -1, -1):
            c = self.chunk(i)
            if not c:
                continue  # allow empty placeholder slots inside the music bank
            if len(c) < 64:
                break
            sz = struct.unpack_from("<H", c, 0)[0]
            if sz == 0 or sz > len(c) or (sz % 4 != 0):
                break
            start = i
        tracks: list[tuple[int, bytes]] = []
        for idx, chunk_i in enumerate(range(start, end + 1)):
            c = self.chunk(chunk_i)
            if len(c) >= 64:
                tracks.append((idx, self._clamp_imf(c)))
        return tracks

    def adlib_chunks(self) -> list[tuple[int, bytes]]:
        """Return [(sound_index, raw_adlib_bytes)] for the AdLib sound effects bank."""
        # Primary detection: in Wolf3D/SoD AUDIOT, bank 0 (PC speaker) chunks have
        # overhead len(c) - hdr_len in 6..15, while bank 1 (AdLib) chunks include a
        # 16-byte OPL instrument + 1-byte octave (overhead >= 23).
        def is_adlib(c: bytes) -> bool:
            if len(c) < 24:
                return False
            hdr_len = struct.unpack_from("<I", c, 0)[0]
            return 23 <= (len(c) - hdr_len) <= 64

        def is_pc(c: bytes) -> bool:
            if len(c) < 6:
                return False
            hdr_len = struct.unpack_from("<I", c, 0)[0]
            return 6 <= (len(c) - hdr_len) < 23

        for i in range(1, self.chunk_count // 2):
            if is_adlib(self.chunk(i)) and is_pc(self.chunk(i - 1)):
                pc_hits = sum(1 for k in range(i) if is_pc(self.chunk(k)))
                ad_hits = sum(1 for k in range(i) if is_adlib(self.chunk(i + k)))
                if pc_hits >= i // 2 and ad_hits >= i // 2:
                    return [(k, self.chunk(i + k)) for k in range(i)]

        ids = [i for i in range(self.chunk_count) if self.chunk(i)[:4] == b"!ID!"]
        if len(ids) >= 2:
            # In Wolf3D AUDIOT, bank 2 (digi placeholders) is filled with !ID! chunks,
            # so ids[0] == 2 * bank_size and the AdLib bank is [bank_size .. 2*bank_size).
            bank = ids[0] // 2
            start = bank
            count = bank
        else:
            # Fallback: 3 equal sound banks before the music bank
            tracks = self.imf_tracks()
            music_start = self.chunk_count - (tracks[-1][0] + 1) if tracks else self.chunk_count
            count = music_start // 3
            start = count
        return [(i, self.chunk(start + i)) for i in range(max(0, count))]

    @staticmethod
    def _clamp_imf(c: bytes) -> bytes:
        """Normalize an IMF chunk to valid Type-1 WLF with uint16 length header."""
        if len(c) < 2:
            return c
        sz = struct.unpack_from("<H", c, 0)[0]
        # Detect Type-0 IMF stored without a 2-byte length header (first 4-byte OPL
        # event has delay 0, e.g. 08 00 00 00, so sz reads as < 64).
        if len(c) >= 64 and sz < 64 and c[2:4] == b"\x00\x00":
            end = len(c)
            for tag in (b"IMF\x00", b"WLF\x00"):
                pos = c.rfind(tag)
                if pos > 64:
                    m = c.rfind(b"\x01\x00", max(0, pos - 64), pos)
                    if m > 64:
                        end = m
                        break
            data_len = min(end & ~3, 65532)
            return struct.pack("<H", data_len) + c[:data_len]
        avail = (len(c) - 2) & ~3
        if sz > avail:
            return struct.pack("<H", avail) + c[2:]
        return c
