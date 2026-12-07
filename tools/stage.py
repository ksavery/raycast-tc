#!/usr/bin/env python3
"""Stage the games' data from your own copies of the original downloads.

The repo never contains any game data. This script looks through the folders
you give it (and the zips inside them, and any already-extracted game folders)
for each game in tools/games.py, recognises it by its GAMEMAPS file, and writes:

  run/VSWAP.<EXT>, GAMEMAPS.<EXT>, MAPHEAD.<EXT>, ...   the game's data files,
                                                       renamed to the TC's extension
  run/<Mod>-data.pk3   the game's pictures (title, credits, menus...) as PNGs,
                       its Read This! articles, its AdLib music, and any loose
                       OGG music/sound files the game ships

usage: stage.py [--source DIR ...]     (default: ~/Downloads)

Needs Pillow for the pictures (`pip install pillow`); without it the pictures
are skipped and the TC's own are used.
"""
import argparse
import fnmatch
import hashlib
import io
import struct
import sys
import wave
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import adlibsfx
import games
import vgagraph
import wolfdata

ROOT = Path(__file__).resolve().parent.parent
DATAFILES = ("MAPHEAD", "GAMEMAPS", "MAPTEMP", "VSWAP", "VGAHEAD", "VGAGRAPH", "VGADICT", "AUDIOHED", "AUDIOT")


class Source:
    """A zip or a folder holding one game's files (looked up case-insensitively)."""

    def __init__(self, path, names):
        self.path = path
        self.names = names  # UPPER basename -> member name / file path

    def read(self, base):
        spec = self.names.get(base.upper())
        if spec is None:
            return None
        if self.path.suffix.lower() == ".zip":
            with zipfile.ZipFile(self.path) as z:
                return z.read(spec)
        return Path(spec).read_bytes()

    def entries(self):
        """(path inside the source, reader) for every file, for the extras globs."""
        if self.path.suffix.lower() == ".zip":
            z = zipfile.ZipFile(self.path)
            for name in z.namelist():
                if not name.endswith("/"):
                    yield name, (lambda n=name: z.read(n))
        else:
            for p in sorted(self.path.rglob("*")):
                if p.is_file():
                    yield p.relative_to(self.path).as_posix(), (lambda q=p: q.read_bytes())


def candidates(roots):
    """Every zip, and every folder that holds a GAMEMAPS file, under the roots."""
    for root in roots:
        root = Path(root).expanduser()
        if root.is_file() and root.suffix.lower() == ".zip":
            paths = [root]
        elif root.is_dir():
            paths = [root] + sorted(root.rglob("*"))
        else:
            continue
        for p in paths:
            if p.is_file() and p.suffix.lower() == ".zip":
                try:
                    with zipfile.ZipFile(p) as z:
                        names = {Path(n).name.upper(): n for n in z.namelist() if not n.endswith("/")}
                except zipfile.BadZipFile:
                    continue
                yield Source(p, names)
            elif p.is_dir():
                files = [f for f in p.iterdir() if f.is_file()]
                if any(f.name.upper().startswith("GAMEMAPS.") for f in files):
                    yield Source(p, {f.name.upper(): str(f) for f in files})


def find(game, sources):
    key = f"GAMEMAPS.{game['source_ext']}"
    for src in sources:
        if key in src.names:
            data = src.read(key)
            if hashlib.md5(data).hexdigest().startswith(game["gamemaps_md5"]):
                return src
    return None


def tc_palette(name):
    local = ROOT / "Data" / "Palettes" / name
    if local.is_file():
        return vgagraph.load_palette(local)
    tc = Path(__import__("os").environ.get("WOLF3D_TC", ROOT.parent / "Wolf3D-TC-3.0"))
    path = tc / "Data" / "Palettes" / name
    return vgagraph.load_palette(path) if path.is_file() else None


def is_article(text):
    return text.strip() and ("^P" in text or sum(32 <= ord(c) < 127 for c in text[:64]) > 20)


def stage(game, src, run, pk3):
    ext, sext = game["ext"], game["source_ext"]
    data = {}
    for prefix in DATAFILES:
        raw = src.read(f"{prefix}.{sext}")
        if raw is not None:
            (run / f"{prefix}.{ext}").write_bytes(raw)
            data[prefix] = raw
    counts = {"files": len(data), "pictures": 0, "articles": 0, "songs": 0, "extras": 0}

    if all(k in data for k in ("VGAHEAD", "VGAGRAPH", "VGADICT")):
        vg = vgagraph.VGAGraph(data["VGAHEAD"], data["VGAGRAPH"], data["VGADICT"])
        first_article = 3 + len(vg.picsizes)
        for n in range(first_article, vg.chunk_count):
            text = vg.article(n)
            if is_article(text):
                pk3.writestr(f"Data/{ext}/Articles/{n}.txt", text.encode("utf-8"))
                counts["articles"] += 1
        pal = tc_palette(game["palette"])
        try:
            import PIL  # noqa: F401
        except ImportError:
            pal = None
            print("  (Pillow not installed: pictures skipped)")
        if pal:
            for idx in range(len(vg.picsizes)):
                try:
                    im = vg.picture(idx + 3, pal)
                except Exception:
                    continue
                key = game.get("pic_transparent")
                if key is not None and im.width < 320:
                    # The game's DrawPic skips this colour (its status bar digits, weapon
                    # pictures and menu headers show what is under them); full-screen
                    # pictures use it as a real colour, so they stay opaque.
                    w, h, idxs = vg.picture_pixels(idx + 3)
                    im = im.convert("RGBA")
                    im.putdata([(0, 0, 0, 0) if c == key else (*pal[c], 255) for c in idxs])
                buf = io.BytesIO()
                im.save(buf, format="PNG")
                pk3.writestr(f"Graphics/{ext}V{idx + 3:04d}.png", buf.getvalue())
                counts["pictures"] += 1

    if "AUDIOHED" in data and "AUDIOT" in data:
        au = wolfdata.AudioArchive(data["AUDIOHED"], data["AUDIOT"])
        for idx, song in au.imf_tracks():
            # The engine plays IMF only wrapped as the TC's own songs are (as orb-tc
            # does): "ADLIB" header, 32-bit length, the IMF data. A bare IMF chunk is
            # "Unable to identify as music" and stays silent.
            length = struct.unpack_from("<H", song, 0)[0]
            body = bytearray(song[2:2 + length])
            if length >= 4:
                body[length - 2:length] = b"\x00\x00"  # last delay dropped: loops at once
            song = b"ADLIB\x01\x00\x00\x01" + struct.pack("<I", len(body)) + bytes(body)
            pk3.writestr(f"Music/{ext}MUS{idx:02d}.wlf", song)
            counts["songs"] += 1
        if game.get("adlibsfx"):
            for idx, raw_sfx in au.adlib_chunks():
                wav = adlibsfx.render_adlib_chunk(raw_sfx)
                if wav:
                    pk3.writestr(f"Sounds/{ext}/adlib{idx:03d}.wav", wav)
                    counts["extras"] += 1

    if "VSWAP" in data and game.get("skies"):
        # Parallax skies: 16 wall pages each, staged as pictures for the sky textures
        # (Textures.<EXT>.txt composes them); Graphics/<EXT>Sky/W####.png
        from PIL import Image
        pal = tc_palette(game["palette"])
        vs = wolfdata.VSwap(data["VSWAP"])
        first, last = game["skies"]
        for page in range(first, min(last, vs.wall_count - 1) + 1):
            px = vs.wall(page)
            if not px:
                continue
            im = Image.new("RGB", (64, 64))
            im.putdata([pal[px[x * 64 + y]] for y in range(64) for x in range(64)])
            buf = io.BytesIO()
            im.save(buf, format="PNG")
            pk3.writestr(f"Graphics/{ext}Sky/W{page:04d}.png", buf.getvalue())
            counts["extras"] += 1

    if "VSWAP" in data and game.get("wallpatches"):
        # Wall patches: wall pages drawn over a wall with colour 255 showing the wall under
        # them (Legacy's patch codes). The TC draws them as wall-aligned sprites, so stage
        # them as transparent pictures (Graphics/<EXT>Patch/W####.png).
        from PIL import Image
        pal = tc_palette(game["palette"])
        vs = wolfdata.VSwap(data["VSWAP"])
        first, last = game["wallpatches"]
        for page in range(first, min(last, vs.wall_count - 1) + 1):
            px = vs.wall(page)
            if not px:
                continue
            im = Image.new("RGBA", (64, 64))
            im.putdata([(0, 0, 0, 0) if px[x * 64 + y] == 255 else (*pal[px[x * 64 + y]], 255) for y in range(64) for x in range(64)])
            buf = io.BytesIO()
            im.save(buf, format="PNG")
            pk3.writestr(f"Graphics/{ext}Patch/W{page:04d}.png", buf.getvalue())
            counts["extras"] += 1

    if "VSWAP" in data and game.get("digisounds"):
        vs = wolfdata.VSwap(data["VSWAP"])
        if vs.sound_start < vs.chunks:
            info = vs.chunk(vs.chunks - 1)
            n_digis = len(info) // 4
            for i in range(n_digis):
                page, length = struct.unpack_from("<HH", info, i * 4)
                if length == 0 or page >= (vs.chunks - 1 - vs.sound_start):
                    continue
                pcm = bytearray()
                rem = length
                cur = vs.sound_start + page
                while rem > 0 and cur < vs.chunks - 1:
                    chunk = vs.chunk(cur)
                    take = min(rem, len(chunk))
                    pcm.extend(chunk[:take])
                    rem -= take
                    cur += 1
                if pcm:
                    buf = io.BytesIO()
                    with wave.open(buf, "wb") as wf:
                        wf.setnchannels(1)
                        wf.setsampwidth(1)
                        wf.setframerate(7042)
                        wf.writeframes(bytes(pcm))
                    pk3.writestr(f"Sounds/{ext}/digi{i:02d}.wav", buf.getvalue())
                    counts["extras"] += 1

    seen = set()
    for rel, read in src.entries():
        for pattern, dst, exclude in game.get("extras", ()):
            if fnmatch.fnmatch(rel.lower(), pattern.lower()) and not (exclude and fnmatch.fnmatch(rel.lower(), exclude.lower())):
                arc = f"{dst}/{Path(rel).name}"
                if arc not in seen:
                    pk3.writestr(arc, read())
                    seen.add(arc)
                    counts["extras"] += 1
                break
    return counts


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--source", action="append", help="folder (or zip) holding your downloads; repeatable")
    args = ap.parse_args()
    roots = args.source or [str(Path.home() / "Downloads")]

    run = ROOT / "run"
    run.mkdir(exist_ok=True)
    sources = list(candidates(roots))
    pk3_path = run / games.DATA_PK3
    missing = []
    with zipfile.ZipFile(pk3_path, "w", zipfile.ZIP_DEFLATED) as pk3:
        for game in games.GAMES:
            src = find(game, sources)
            if not src:
                missing.append(game)
                continue
            c = stage(game, src, run, pk3)
            print(f"{game['title']}: {src.path.name} -> {c['files']} data files, {c['pictures']} pictures, "
                  f"{c['articles']} articles, {c['songs']} songs, {c['extras']} extra files")
    print(f"wrote {pk3_path.relative_to(ROOT)}")
    for game in missing:
        print(f"NOT FOUND: {game['title']} — {game['download']}", file=sys.stderr)
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
