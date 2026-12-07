#!/usr/bin/env python3
"""Write SNDINFO.OEO and SNDINFO.OER: both Origins editions' own sounds under the TC's
sound names, prefixed per game (oeo/brown/sight, oer/brown/sight...). OriginsSounds
(Scripts/Custom/OeoRules.zs) swaps them in on that game's maps.

    tools/origsounds.py WOLF4SDL_SRC_DIR ORIGINS_2012_DIR_OR_ZIP REMASTERED_ZIP

How a TC sound is found: its lump (TC SndInfo.txt) names a Wolf3D digitized sound
(WSNDnnnn), a Spear one (SSNDnnnn) or an AdLib effect; that gives the game's sound name
(Wolf4SDL wl_main.cpp wolfdigimap, audiosod.h). Both Origins exes keep Spear's sound
numbers and digitized pages for Spear's sounds and add their own after them; each exe's
digimap (found by its first entries, HALTSND on page 0 and CLOSEDOORSND on page 2) says
which page a sound is on. Sounds without a page are the game's AdLib effect of that
number (tools/stage.py stages both: Sounds/<EXT>/digiNN.wav, adlibNNN.wav).
"""
import re
import struct
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TC = ROOT.parent / "Wolf3D-TC-3.0"

# TC lumps that are AdLib effects, by the game's sound name
ADLIB_LUMPS = {
    "P_AMMO": "GETAMMOSND", "P_AMMOB": "GETAMMOBOXSND", "P_CGUN": "GETGATLINGSND",
    "P_FOOD": "HEALTH1SND", "P_MEDKIT": "HEALTH2SND", "P_KEY": "GETKEYSND", "P_LIFE": "BONUS1UPSND",
    "P_MGUN": "GETMACHINESND", "T_CROSS": "BONUS1SND", "T_CUP": "BONUS2SND", "T_CHEST": "BONUS3SND",
    "T_CROWN": "BONUS4SND", "M_BACK": "ESCPRESSEDSND", "M_MOVE": "MOVEGUN2SND", "M_SELECT": "SHOOTSND",
    "S_100": "PERCENT100SND", "S_BONUSC": "ENDBONUS1SND", "S_BONUSD": "ENDBONUS2SND",
    "S_BONUSN": "NOBONUSSND", "DSNOWAY": "NOWAYSND", "DSWKNIF": "ATKKNIFESND",
    "DSMISSF": "MISSILEFIRESND", "DSMISSFS": "MISSILEFIRESND", "DSMISSX": "MISSILEHITSND",
    "DSGHOSIT": "GHOSTSIGHTSND", "DSAODFIR": "ANGELFIRESND", "DSBO3ATK": "KNIGHTMISSILESND",
    "WALL": "HITWALLSND",
}


def digimaps(src):
    """(wolf: digi page -> sound name, spear: digi page -> sound name, spear names -> number)"""
    text = (src / "wl_main.cpp").read_text(errors="replace")
    start = text.index("wolfdigimap")
    body = text[start:text.index("LASTSOUND", start)]
    spear_at = body.index("SPEAR OF DESTINY DIGISOUNDS")
    wolf, spear = {}, {}
    for part, table in ((body[:spear_at], wolf), (body[spear_at:], spear)):
        for name, page in re.findall(r"(\w+SND),\s*(\d+),\s*-?\d+", part):
            table.setdefault(int(page), name)
    numbers = {n: int(i) for n, i in re.findall(r"^\s*(\w+SND),\s*//\s*(\d+)", (src / "audiosod.h").read_text(), re.M)}
    return wolf, spear, numbers


def exe_digimap(exe):
    pat = struct.pack("<iii", 21, 0, -1) + struct.pack("<iii", 19, 2, -1)
    at = exe.find(pat)
    if at < 0:
        sys.exit("digimap not found")
    out = {}
    k = 0
    while True:
        a, b, c = struct.unpack_from("<iii", exe, at + 12 * k)
        if not (-2 <= c <= 8) or a in out or b > 400:
            break  # LASTSOUND, then other data
        out[a] = b
        k += 1
    return out


def tc_sounds():
    out = []
    for line in (TC / "SndInfo.txt").read_text(errors="replace").splitlines():
        line = line.split("//")[0].strip()
        m = re.match(r'([A-Za-z][\w/\\.-]*)\s+"?([^"\s]+)"?$', line)
        if m and not line.startswith("$"):
            out.append((m.group(1).lower(), m.group(2)))
    return out


def read(source, name):
    p = Path(source)
    if p.suffix.lower() == ".zip":
        with zipfile.ZipFile(p) as z:
            n = next(x for x in z.namelist() if x.lower().endswith(name.lower()))
            return z.read(n)
    return next(q for q in p.iterdir() if q.name.lower() == name.lower()).read_bytes()


def main():
    src, oeo_src, oer_src = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
    wolf, spear, numbers = digimaps(src)
    tc = tc_sounds()
    for ext, source in (("OEO", oeo_src), ("OER", oer_src)):
        dm = exe_digimap(read(source, "Eisenfaust.exe"))
        low = ext.lower()
        lines = [f"// Operation Eisenfaust: {'Origins (2012)' if ext == 'OEO' else 'Origins Remastered'}: the game's own sounds under",
                 "// the TC's names (tools/origsounds.py from Eisenfaust.exe's digimap; Sounds/"
                 f"{ext}/ staged by tools/stage.py). OriginsSounds uses them on {ext} maps.", ""]
        files, aliases = {}, []
        for name, lump in tc:
            sound = None
            m = re.fullmatch(r"([WS])SND(\d{4})", lump)
            if m:
                sound = (wolf if m.group(1) == "W" else spear).get(int(m.group(2)))
            else:
                sound = ADLIB_LUMPS.get(lump)
            if not sound or sound not in numbers:
                continue
            n = numbers[sound]
            if n in dm:
                key = f"{low}/digi{dm[n]:03d}"
                files[key] = f"Sounds/{ext}/digi{dm[n]:02d}.wav"
            else:
                key = f"{low}/adlib{n:03d}"
                files[key] = f"Sounds/{ext}/adlib{n:03d}.wav"
            aliases.append(f"$alias {low}/{name} {key}  // {sound}")
        # GetBonus type 38, a landmine under BJ: SD_PlaySound(13) before the blast (both exes)
        for n, name in ((13, "world/landmine"),):
            key = f"{low}/digi{dm[n]:03d}" if n in dm else f"{low}/adlib{n:03d}"
            files[key] = f"Sounds/{ext}/digi{dm[n]:02d}.wav" if n in dm else f"Sounds/{ext}/adlib{n:03d}.wav"
            aliases.append(f"$alias {low}/{name} {key}  // sound {n}")
        # every sound by its number (oeo/snd/058...): the actors tools/oeogen.py and
        # tools/oergen.py write play the exe's own sound numbers (AdLib effects 0-159 staged)
        for n in range(max(160, max(dm) + 1)):
            if n in dm:
                key = f"{low}/digi{dm[n]:03d}"
                files[key] = f"Sounds/{ext}/digi{dm[n]:02d}.wav"
            elif n < 160:
                key = f"{low}/adlib{n:03d}"
                files[key] = f"Sounds/{ext}/adlib{n:03d}.wav"
            else:
                continue
            aliases.append(f"$alias {low}/snd/{n:03d} {key}")
        if ext == "OER":
            # Remastered's breakable scenery (PlayDjSceneryDieSound): its static map, built
            # from the pairs at .rdata 0x510848, gives the sound of each scenery kind
            for kind, n in ((0, 163), (1, 161), (2, 162)):
                key = f"{low}/digi{dm[n]:03d}" if n in dm else f"{low}/adlib{n:03d}"
                files[key] = f"Sounds/{ext}/digi{dm[n]:02d}.wav" if n in dm else f"Sounds/{ext}/adlib{n:03d}.wav"
                aliases.append(f"$alias {low}/scenery/{kind} {key}  // sound {n}")
        lines += [f'{k} "{v}"' for k, v in sorted(files.items())] + [""] + aliases
        (ROOT / f"SNDINFO.{ext}").write_text("\n".join(lines) + "\n")
        print(f"SNDINFO.{ext}: {len(aliases)} TC sounds, {len(files)} files, digimap {len(dm)} entries")


if __name__ == "__main__":
    main()
