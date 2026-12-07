#!/usr/bin/env python3
"""Generate Operation Eisenfaust: Origins Remastered's map objects from its own Eisenfaust.exe.

    python3 -I tools/oergen.py <path to the Remastered Eisenfaust.exe>

The Remastered Edition (2020) keeps Origins' tables but its exe carries C++ symbols, read
here with binutils' nm/objdump: statinfo[] (10 bytes: short picnum, int type, int flags),
the plane-1 switch that SetupGameLevel inlines (its jump table is the first `jmp *TABLE(,%r,4)`
after `cmp $0x1e2`), SpawnStatic(x, y, index). Bonus kinds are Origins' (GetBonus keeps
the same types), so the classes derive from OeoRules.zs. Writes:
  Scripts/Custom/OerActors.zs, the plane-1 block of Data/TileCodes/OER.txt,
  Sprite declarations in Textures.OER.txt
"""
import re
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import oeogen  # noqa: E402

BONUS = oeogen.BONUS


class Exe(oeogen.Exe):
    def __init__(self, path):
        super().__init__(path)
        self.path = path
        out = subprocess.run(["nm", path], capture_output=True, text=True).stdout
        self.sym = {}
        for line in out.splitlines():
            p = line.split()
            if len(p) == 3:
                self.sym.setdefault(p[2], int(p[0], 16))

    def addr(self, *names):
        for n in names:
            if n in self.sym:
                return self.sym[n]
        raise KeyError(names)

    def disasm(self, start, stop):
        out = subprocess.run(["objdump", "-d", f"--start-address={start:#x}", f"--stop-address={stop:#x}", self.path],
                             capture_output=True, text=True).stdout
        rows = []
        for line in out.splitlines():
            m = re.match(r"\s*([0-9a-f]+):\s+(?:[0-9a-f]{2} )+\s*(.*)$", line)
            if m and m.group(2):
                rows.append((int(m.group(1), 16), m.group(2).strip()))
        return rows


def switch_cases(exe):
    """{plane-1 code: [(call, args)]} for SetupGameLevel's object switch."""
    start = exe.addr("__Z14SetupGameLevelv")
    rows = exe.disasm(start, start + 0x3000)
    k = next(i for i, (a, t) in enumerate(rows) if re.search(r"cmp\s+\$0x1e2,", t))
    j = next(i for i in range(k, k + 4) if rows[i][1].startswith("jmp") and "*" in rows[i][1])
    m = re.search(r"\*0x([0-9a-f]+)\(,%(\w+),4\)", rows[j][1])
    table, n = int(m.group(1), 16), 0x1E3
    targets = struct.unpack_from(f"<{n}I", exe.d, exe.off(table))
    loop_exit = rows[k + 1][1]  # "ja <default>"
    default = int(re.search(r"ja\s+([0-9a-f]+)", loop_exit).group(1), 16)
    index = {a: i for i, (a, t) in enumerate(rows)}
    names = {v: k for k, v in exe.sym.items()}
    cases = {}
    for code, tgt in enumerate(targets):
        if tgt == default or tgt not in index:
            continue
        i = index[tgt]
        calls, args, regs = [], {}, {}
        for a, t in rows[i:i + 80]:
            mm = re.match(r"mov\s+-0x98\(%ebp\),%(\w+)", t)  # the plane-1 code
            if mm:
                regs[mm.group(1)] = 0
            else:
                mm = re.match(r"mov[a-z]*\s+[^,]+,%(\w+)$", t)
                if mm:
                    regs.pop(mm.group(1), None)
            mm = re.match(r"(sub|add)\s+\$0x([0-9a-f]+),%(\w+)", t)
            if mm and mm.group(3) in regs:
                v = int(mm.group(2), 16)
                regs[mm.group(3)] += -v if mm.group(1) == "sub" else v
            mm = re.match(r"lea\s+(-?0x[0-9a-f]+)?\(%(\w+)\),%(\w+)", t)
            if mm and mm.group(2) in regs:
                regs[mm.group(3)] = regs[mm.group(2)] + (int(mm.group(1), 16) if mm.group(1) else 0)
            mm = re.match(r"mov\s+%(\w+),(0x[0-9a-f]+)?\(%esp\)", t)
            if mm:
                slot = int(mm.group(2), 16) if mm.group(2) else 0
                args[slot] = ("tile", regs[mm.group(1)]) if mm.group(1) in regs else ("reg", mm.group(1))
            mm = re.match(r"movl\s+\$0x([0-9a-f]+),(0x[0-9a-f]+)?\(%esp\)", t)
            if mm:
                slot = int(mm.group(2), 16) if mm.group(2) else 0
                args[slot] = ("imm", int(mm.group(1), 16))
            mm = re.match(r"call\s+([0-9a-f]+)", t)
            if mm:
                calls.append((names.get(int(mm.group(1), 16), mm.group(1)), dict(args)))
                args = {}
            if re.match(r"jmp\s+[0-9a-f]+", t):
                break
        cases[code] = calls
    return cases


def static_index(code, calls):
    for name, args in calls:
        if "SpawnStatic" in name and 8 in args:
            kind, v = args[8]
            if kind == "tile":
                return code + v
            if kind == "imm":
                return v
    return None


# SpawnStatic's picture cases that spawn an animated actor (s_stat0, obclass 0x4A-0x4E)
# and whose next two pictures are its other frames (the timing is not decoded: 10 tics)
ANIMATED = {445: "_s_hang0die1", 470: "_s_anim0die1", 531: "_s_dogexplo2die1"}


def main():
    exe = Exe(sys.argv[1])
    names = oeogen.sprite_names("OER")
    st_addr = exe.addr("_statinfo")
    nstat = 300
    stat = [struct.unpack_from("<hII", exe.d, exe.off(st_addr) + 10 * i) for i in range(nstat)]
    cases = switch_cases(exe)
    tiles = {}
    for code, calls in cases.items():
        idx = static_index(code, calls)
        if idx is not None and 0 <= idx < nstat:
            tiles[code] = idx
    extra = {i for i, (pic, typ, fl) in enumerate(stat) if typ == 30}
    # breakable scenery (the "DJ scenery"): a constant table the static initializer copies
    # into dj_scenery (.rdata 0x510960, 22 entries of 12 bytes: intact picture, broken
    # picture, sound kind); a bullet that hits one kills it (CheckBreakableScenery /
    # BreakScenery -> KillActor), leaving the broken picture
    DJ, NDJ = 0x510960, 22
    broken = {}
    for k in range(NDJ):
        whole, _, smashed, _, kind, _ = struct.unpack_from("<HHHHHH", exe.d, exe.off(DJ) + 12 * k)
        broken[whole] = (smashed, kind)
    out = ["// Operation Eisenfaust: Origins Remastered statics, generated by tools/oergen.py from the",
           "// game's own Eisenfaust.exe (statinfo[], SetupGameLevel's plane-1 switch). Do not edit by",
           "// hand; change the generator and run it again. Behaviour: OeoRules.zs (Origins' rules).", ""]
    used = set()
    flagset = set()
    halos = {}
    made = set()
    for idx in sorted(set(tiles.values()) | extra):
        pic, typ, flags = stat[idx]
        flagset.add(flags)
        name = names[pic] if pic < len(names) else ""
        if len(name) < 5:
            continue
        used.add(name)
        cls = f"OerStat{idx:03d}"
        # Shading::PopulateHalos: statics flagged 0x100000 are fires (two flickering
        # halos), others flagged 0x20100 lamps (two halos, radius^2 0.4 and 0.8 tiles)
        if flags & 0x100000:
            halos[cls] = 2
        elif flags & 0x20100:
            halos[cls] = 1
        D, extra_l = [], []
        if typ in BONUS:
            parent = "OeoBonus"
            D = [f'OeoBonus.Kind "{BONUS[typ]}";'] + (["+COUNTITEM"] if 9 <= typ <= 21 or typ == 28 else [])
        elif pic in broken:
            parent = "OeoBreakable"
            flat = 3 if flags & 0x4000 else (2 if (flags & 0xE00) == 0xA00 else 1) if flags & 0x200 else 0
            D = [f"OeoBreakable.Kind {broken[pic][1]};"] + ([f"OeoBreakable.Flat {flat};"] if flat else []) + (["+SOLID"] if typ == 1 else [])
        elif flags & 0x4000:
            parent = "OeoWallSection"
            D = ["+SOLID"] if typ in (1, 50) else []
        elif flags & 0x200:
            parent = "OeoFlatStatic"
            D = ["+SOLID"] if typ == 1 else []
            if (flags & 0xE00) == 0xA00:
                extra_l = ["\toverride void PostBeginPlay() { Super.PostBeginPlay(); angle = 0; }"]
        elif typ == 1:
            parent = "OeoSolidStatic"
        else:
            parent = "OeoDecorStatic"
        bright = " Bright" if flags & 0x100 else ""
        if pic in ANIMATED and parent in ("OeoSolidStatic", "OeoDecorStatic"):
            parent = "OeoObjectActor"  # shootable, see below
        made.add(cls)
        out += [f"class {cls} : {parent} // statinfo {idx}: picture {pic}, type {typ}, flags {flags:#x}", "{"]
        if D:
            out += ["\tDefault", "\t{"] + [f"\t\t{x}" for x in D] + ["\t}"]
        out += extra_l
        if pic in ANIMATED and all(len(names[pic + k]) >= 5 for k in range(3)):
            # SpawnStatic turns these pictures into actors (s_stat0, their own classes) that
            # show three frames in turn: the dogs eating, the caged prisoner
            fr = [names[pic + k] for k in range(3)]
            used.update(fr)
            out += ["\tStates", "\t{", "\t\tSpawn:"] + [f"\t\t\t{f[:4]} {f[4]} 10{bright};" for f in fr] + ["\t\t\tLoop;"]
            # they can be shot: KillActor runs their class's death (hang0 / anim0 /
            # dogexplo2 for the classes SpawnStatic gives pictures 445 / 470 / 531)
            die = exe.sym.get(ANIMATED[pic])
            if die:
                c, _ = chain(exe, die)
                out += ["\t\tDeath:"]
                for k, (a, sh, t, th, ac) in enumerate(c):
                    nm = names[sh] if 0 <= sh < len(names) else ""
                    if len(nm) < 5:
                        continue
                    used.add(nm)
                    last = k == len(c) - 1
                    out.append(f"\t\t\t{nm[:4]} {nm[4]} {-1 if last else max(1, round(t / 2))};")
                out.append("\t\t\tStop;")
        else:
            out += ["\tStates", "\t{", "\t\tSpawn:", f"\t\t\t{name[:4]} {name[4]} -1{bright};", "\t\t\tStop;"]
        if pic in broken:
            bn = names[broken[pic][0]]
            used.add(bn)
            out += ["\t\tDeath:", f"\t\t\t{bn[:4]} {bn[4]} -1;", "\t\t\tStop;"]
        out += ["\t}", "}", ""]
    out += ["// The statics Shading::PopulateHalos lights: 1 a lamp, 2 a fire (RaycastTcLights)",
            "class OerHalos", "{", "\tstatic clearscope int Kind(Name cls)", "\t{", "\t\tswitch (cls)", "\t\t{"]
    for kind in (1, 2):
        out += [f"\t\t\tcase '{c}':" for c in sorted(k for k, v in halos.items() if v == kind)] + [f"\t\t\t\treturn {kind};"]
    out += ["\t\t}", "\t\treturn 0;", "\t}", "}", ""]
    (ROOT / "Scripts/Custom/OerActors.zs").write_text("\n".join(out))

    tc_path = ROOT / "Data/TileCodes/OER.txt"
    tc = tc_path.read_text()
    begin, end = "\t\t// BEGIN oergen statics", "\t\t// END oergen statics"
    lines = [begin, "\t\t// SetupGameLevel: plane-1 code -> SpawnStatic(statinfo index)"]
    for t in sorted(tiles):
        pic = stat[tiles[t]][0]
        if pic < len(names) and len(names[pic]) >= 5:
            code = 0x1000 + t - 1 if 1 <= t <= 8 else t
            lines.append(f'\t\t{code} = "OerStat{tiles[t]:03d}";')
    acodes, aused, notes = gen_actors(exe, names, cases, stat, made)
    used |= aused
    lines.append("\t\t// Remastered's own actors (OerEnemies.zs)")
    for t in sorted(acodes):
        lines.append(f'\t\t{0x1000 + t - 1 if 1 <= t <= 8 else t} = "{acodes[t]}";')
    lines.append(end)
    block = "\n".join(lines)
    if begin in tc:
        tc = re.sub(re.escape(begin) + r".*?" + re.escape(end), lambda m: block, tc, flags=re.S)
    else:
        sec = re.search(r"\n\t1\s*\n\t\{\n", tc)
        tc = tc[:sec.end()] + block + "\n" + tc[sec.end():]
    tc_path.write_text(tc)

    tex_path = ROOT / "Textures.OER.txt"
    tex = tex_path.read_text() if tex_path.exists() else ""
    tbegin, tend = "// BEGIN oergen sprites", "// END oergen sprites"
    generic = sorted(n for n in used if re.match(r"R\d{3}[A-Z]0$", n))
    tblock = "\n".join([tbegin] + [f"Sprite {n}, 64, 64 {{ }}" for n in generic] + [tend])
    if tbegin in tex:
        tex = re.sub(re.escape(tbegin) + r".*?" + re.escape(tend), lambda m: tblock, tex, flags=re.S)
    else:
        tex = tblock + "\n" + tex
    tex_path.write_text(tex)
    # weapons: Origins' generator on the Remastered tables (weaponscale[], attackinfo[])
    wframes = oeogen.gen_weapons(exe, names, "Oer", exe.addr("_weaponscale"), exe.addr("_attackinfo"))
    ad_path = ROOT / "AnimDefs.OER.txt"
    ad = ad_path.read_text().splitlines()
    have = set()
    for i, line in enumerate(ad):
        m = re.match(r'canvastexture "(R\d{3}[A-Z]0)" ', line)
        if m:
            have.add(m.group(1))
            off = "-128 -97" if m.group(1) in wframes else "32 64"
            ad[i] = 'canvastexture "' + m.group(1) + '" 64 64 translucent offset ' + off
    for n in sorted(n for n in wframes - have if re.match(r"R\d{3}[A-Z]0$", n)):
        ad.append('canvastexture "' + n + '" 64 64 translucent offset -128 -97')
    ad_path.write_text("\n".join(ad) + "\n")
    generic = sorted(set(generic) | {n for n in wframes if re.match(r"R\d{3}[A-Z]0$", n)})
    tex = tex_path.read_text()
    sprites_block = "\n".join([tbegin] + ["Sprite " + n + ", 64, 64 { }" for n in generic] + [tend])
    tex = re.sub(re.escape(tbegin) + r".*?" + re.escape(tend), lambda m: sprites_block, tex, flags=re.S)
    tex_path.write_text(tex)
    if wframes & used:
        print("warning: weapon frames also drawn as statics:", sorted(wframes & used))
    other = {c: [n for n, a in calls] for c, calls in cases.items() if c not in tiles}
    print(f"{len(tiles)} static codes, {len(set(tiles.values()))} statinfo entries, {len(generic)} canvas sprites")
    print("flags seen:", sorted(hex(f) for f in flagset))
    print("other codes:", len(other), "actors:", len(acodes), "classes:", len(set(acodes.values())))
    for n in notes:
        print(" ", n)



# ---- Remastered's own actors (named states) -------------------------------------------
# statestruct is 20 bytes: rotate, shape, tics, think, action, next (+3 bytes)
def state(exe, a):
    rot, shape, tics, think, act, nxt = struct.unpack_from("<BhhIII", exe.d, exe.off(a))
    return rot, shape, tics, think, act, nxt


def chain(exe, a):
    out, seen = [], {}
    while a and a not in seen and exe.off(a) is not None:
        seen[a] = len(out)
        r, sh, t, th, ac, nx = state(exe, a)
        out.append((a, sh, t, th, ac))
        a = nx
    return out, (seen.get(a) if a else None)


def first_state(exe, fn, typ=None):
    """the state a spawn function gives (through its type switch when it has one)"""
    a = exe.sym[fn]
    rows = exe.disasm(a, a + 0x400)
    start = 0
    if typ is not None:
        for i, (ad, t) in enumerate(rows[:20]):
            m = re.search(r"jmp\s+\*0x([0-9a-f]+)\(,%(\w+),4\)", t)
            if m:
                bias = 0
                for _, u in rows[:i]:
                    mm = re.match(r"lea\s+-0x([0-9a-f]+)\(%\w+\),%\w+", u) or re.match(r"sub\s+\$0x([0-9a-f]+),%e(?:ax|bx|cx|dx|si|di)$", u)
                    if mm:
                        bias = int(mm.group(1), 16)
                tgt = struct.unpack_from("<I", exe.d, exe.off(int(m.group(1), 16)) + 4 * (typ - bias))[0]
                start = next((k for k, (x, _) in enumerate(rows) if x == tgt), 0)
                break
    states = {v for k, v in exe.sym.items() if k.startswith("_s_")}
    for ad, t in rows[start:]:
        for x in re.findall(r"\$0x([0-9a-f]+)", t):
            if int(x, 16) in states:
                return int(x, 16)
        if t.startswith("ret"):
            break
    return None


def hitpoints(exe, fn, typ):
    base = exe.addr("_starthitpoints")
    a = exe.sym[fn]
    if typ is None:
        for ad, t in exe.disasm(a, a + 0x200):
            # base + 2 * type, indexed by difficulty * 146: (%reg,%reg,1) or, for the
            # bosses (SpawnTrans: movzwl 0x509542(%edx)), one register
            m = (re.search(r"0x([0-9a-f]+)\(%\w+,%\w+,1\)", t) or re.search(r"movzwl\s+0x([0-9a-f]+),", t)
                 or re.search(r"movzwl\s+0x([0-9a-f]+)\(%\w+\),", t))
            if m and base <= int(m.group(1), 16) < base + 2 * 73:
                typ = (int(m.group(1), 16) - base) // 2
                break
            if t.startswith("ret"):
                break
    if typ is None:
        return None
    return [struct.unpack_from("<h", exe.d, exe.off(base) + 2 * (73 * k + typ))[0] for k in range(4)]


# the chase thinks: T_Chase, and the bosses' T_Will (Wilhelm, the Angel, the Death Knight)
# and T_Fat (Fettgesicht); in the TC all chase and attack as A_NaziChase does
CHASES = ("__Z7T_ChaseP9objstruct", "__Z6T_WillP9objstruct", "__Z5T_FatP9objstruct")
THINK = {"__Z7T_StandP9objstruct": 'A_LookEx(0, 0, 0, 2048, 0, "See")', "__Z6T_PathP9objstruct": "A_Wander()"}
THINK.update({c: "A_NaziChase(null, \"Missile\")" for c in CHASES})
# T_Launch: a rocket (s_rocket), the Death Knight's (obclass 0x25) s_hrocket; T_SchabbThrow
# the Angel's syringe; T_FatShoot Fettgesicht's gun (T_Shoot's hit, its own sound);
# A_StartAttack / A_Relaunch the Angel's three throws, then tired (OeoEnemyActor)
ACTION = {"__Z7T_ShootP9objstruct": "A_FaceTarget(); A_NaziShoot()", "__Z13A_DeathScreamP9objstruct": "A_Scream()",
          "__Z10T_FatShootP9objstruct": "A_FaceTarget(); A_NaziShoot()",
          "__Z8T_LaunchP9objstruct": "A_FaceTarget(); A_SpawnProjectile(\"{rocket}\", 30, 0, 0)",
          "__Z13T_SchabbThrowP9objstruct": "A_FaceTarget(); A_SpawnProjectile(\"Syringe\", 30, 0, 0)",
          "__Z13A_StartAttackP9objstruct": "A_OerStartAttack()"}
RELAUNCH = "__Z10A_RelaunchP9objstruct"


def kill_info(exe):
    """KillActor<TNormalKillStates>: {death state: (GivePoints, PlaceItemType's type)} on
    the path it takes by default (the Angel's key: the one it drops without flag 0x636a05)"""
    a = exe.addr("__Z9KillActorI17TNormalKillStatesEvP9objstruct")
    end = min(v for v in exe.sym.values() if v > a)
    rows = exe.disasm(a, end)
    index = {ad: i for i, (ad, t) in enumerate(rows)}
    give, place = exe.addr("__Z10GivePointsi"), exe.addr("__Z13PlaceItemTypeiii")

    def arg(i):
        for _, t in reversed(rows[max(0, i - 6):i]):
            m = re.match(r"movl\s+\$0x([0-9a-f]+),\(%esp\)$", t)
            if m:
                return int(m.group(1), 16)
        return None

    def item(i, follow=True):
        while i < len(rows):
            t = rows[i][1]
            if t.startswith("call") and int(t.split()[1], 16) == place:
                return arg(i)
            m = re.match(r"jmp\s+([0-9a-f]+)", t)
            if m:
                tgt = int(m.group(1), 16)
                if follow and tgt in index:
                    # a shared tail: only as far as its first branch
                    j = index[tgt]
                    while j < len(rows) and not re.match(r"j[a-z]+\s", rows[j][1]):
                        if rows[j][1].startswith("call") and int(rows[j][1].split()[1], 16) == place:
                            return arg(j)
                        j += 1
                return None
            if t.startswith("ret"):
                return None
            i += 1
        return None

    out = {}
    for i, (ad, t) in enumerate(rows):
        m = re.match(r"movl\s+\$0x([0-9a-f]+),0xa\(%e[a-z]{2}\)", t)
        if not m:
            continue
        pts, before = None, None
        for j in range(i - 1, max(-1, i - 5), -1):
            u = rows[j][1]
            if u.startswith("call") and int(u.split()[1], 16) == give:
                pts = arg(j)
                # the Spectre places its key first (PlaceItemType, then GivePoints)
                for k in range(j - 1, max(-1, j - 8), -1):
                    v = rows[k][1]
                    if re.match(r"(jmp|ret)", v):
                        break
                    if v.startswith("call") and int(v.split()[1], 16) == place:
                        before = arg(k)
                        break
                break
        after = item(i + 1)
        out.setdefault(int(m.group(1), 16), (pts, after if after is not None else before))
    return out
SKIP_FNS = ("SpawnPlayer", "SpawnStand", "SpawnPatrol", "FindVariantAt", "SpawnDeadGuard", "SpawnGhosts")


def jump_table(exe, fn):
    """(table, cases) of a function's switch on obclass (cmp $n / jmp *table(,%reg,4))"""
    rows = exe.disasm(exe.addr(fn), exe.addr(fn) + 0x80)
    n = next(int(m.group(1), 16) for _, t in rows for m in [re.match(r"cmpl?\s+\$0x([0-9a-f]+),", t)] if m)
    table = next(int(m.group(1), 16) for _, t in rows for m in [re.search(r"jmp\s+\*0x([0-9a-f]+)\(,%\w+,4\)", t)] if m)
    return struct.unpack_from(f"<{n + 1}I", exe.d, exe.off(table))


def played(exe, case):
    """the first sound a switch case plays (movl $n,(%esp) then a call to a PlaySound)"""
    names = {v: k for k, v in exe.sym.items()}
    last = None
    for _, t in exe.disasm(case, case + 0x80):
        m = re.match(r"movl\s+\$0x([0-9a-f]+),\(%esp\)$", t)
        if m:
            last = int(m.group(1), 16)
        m = re.match(r"call\s+([0-9a-f]+)", t)
        if m:
            if "PlaySound" in names.get(int(m.group(1), 16), "") and last is not None:
                return last
            last = None
        if t.startswith("jmp") or t.startswith("ret"):
            break
    return None


# Sounds (audiosod.h numbers; SNDINFO.OER oer/snd/NNN): FirstSighting's and A_DeathScream's
# case for the obclass; T_Shoot plays SSFIRESND for obclasses 0x12, 0x1c and 0x2b (its mask
# 0x2000401 from 0x12), NAZIFIRESND for the rest; T_FatShoot 0x3c
SSFIRE_CLASSES = (0x12, 0x1C, 0x2B)


def actor_sounds(exe, obc, shoots):
    sight, death = jump_table(exe, "__Z13FirstSightingP9objstruct"), jump_table(exe, "__Z13A_DeathScreamP9objstruct")
    see = played(exe, sight[obc]) if obc is not None and obc < len(sight) else None
    die = played(exe, death[obc]) if obc is not None and obc < len(death) else None
    attack = None
    if "__Z10T_FatShootP9objstruct" in shoots:
        attack = 0x3C
    elif "__Z7T_ShootP9objstruct" in shoots:
        attack = 0x3C if obc in SSFIRE_CLASSES else 0x3A
    return [f'\t\t{prop} "oer/snd/{n:03d}";' for prop, n in (("SeeSound", see), ("AttackSound", attack), ("DeathSound", die)) if n is not None]


def gen_actors(exe, names, cases, stat=(), statics=()):
    byaddr = {v: k for k, v in exe.sym.items()}
    kills = kill_info(exe)
    first_of_type = {}
    for i, (pic, typ, fl) in enumerate(stat):
        first_of_type.setdefault(typ, i)  # PlaceItemType: the first statinfo of the type
    rocket = "WolfRocket"
    out = ["// Operation Eisenfaust: Origins Remastered's own actors, generated by tools/oergen.py from",
           "// the named states in its Eisenfaust.exe. Do not edit by hand. Bases: OeoRules.zs.", ""]
    codes, used, notes = {}, set(), []

    def frames(c, loop, label, chase):
        L = [f"\t\t{label}:"]
        for k, (a, sh, t, th, ac) in enumerate(c):
            nm = names[sh] if 0 <= sh < len(names) else ""
            spr, fr = (nm[:4], nm[4]) if len(nm) >= 5 and sh else ("TNT1", "A")
            if len(nm) >= 5 and sh:
                used.add(nm)
            if loop is not None and k == loop and k:
                L.append(f"\t\t{label}Loop:")
            code = []
            thn, acn = byaddr.get(th, ""), byaddr.get(ac, "")
            if thn in THINK and (chase or thn not in CHASES):
                code.append(THINK[thn])
            if acn in ACTION:
                code.append(ACTION[acn].replace("{rocket}", rocket))
            if acn == RELAUNCH:
                code.append("return A_OerRelaunch()")
            tics = max(1, round(t / 2)) if t else (4 if th else (-1 if k == len(c) - 1 and loop == k else 1))
            L.append(f"\t\t\t{spr} {fr} {tics}" + (" { " + "; ".join(code) + "; }" if code else ";"))
        if loop is not None and not (tics == -1):
            L.append(f"\t\t\tGoto {label}{'Loop' if loop else ''};")
        elif loop is None:
            L.append("\t\t\tGoto See;" if label in ("Missile", "Tired") else "\t\t\tStop;")
        else:
            L.append("\t\t\tStop;")
        return L

    done = {}
    for code, calls in sorted(cases.items()):
        if static_index(code, calls) is not None:
            continue
        sp = [(n, a) for n, a in calls if "Spawn" in n or "Variant" in n]
        if not sp or any(s in sp[0][0] for s in SKIP_FNS):
            continue
        fn, args = sp[0]
        typ = args.get(0, ("", None))[1] if args.get(0, ("",))[0] == "imm" else None
        key = (fn, typ)
        if key in done:
            codes[code] = done[key]
            continue
        st0 = first_state(exe, fn, typ)
        sname = byaddr.get(st0, "")
        if not sname.startswith("_s_"):
            notes.append(f"{code}: {fn} type {typ}: no state")
            continue
        prefix = re.sub(r"(stand\d*|stan\d|path1|wait1|chase1)$", "", sname[3:])
        cls = "Oer" + prefix[:1].upper() + prefix[1:]
        if cls in done.values():
            codes[code] = cls  # another spawn function giving the same states
            done[key] = cls
            continue
        hp = hitpoints(exe, fn, typ)
        find = lambda suffix: exe.sym.get(f"_s_{prefix}{suffix}")
        see, shoot, die = find("chase1"), find("shoot1"), find("die1")
        kind = "Enemy" if see and shoot else ("Object" if die else "Decor")
        if "SpawnPr" in fn and kind != "Enemy":
            # SpawnPr: every prisoner is shootable (flags 0x41) and DeadPrisoner's KillActor
            # gives the single prisoners (classes 4-12, 15, 16) the s_grd2die death
            die = die or exe.sym.get("_s_grd2die1")
            kind = "Prisoner"
            hp = hp or [8, 8, 8, 8]
        L = [f"class {cls} : Oeo{kind}Actor // {fn.replace('__Z', '')}{'' if typ is None else f' type {typ}'}: s_{prefix}*", "{"]
        # the spawn function's obclass (movl $n,0x6(%eax)): the Death Knight's (0x25) T_Launch
        # fires s_hrocket
        obc = next((int(m.group(1), 16) for _, t in exe.disasm(exe.sym[fn], exe.sym[fn] + 0x80)
                    for m in [re.match(r"movl\s+\$0x([0-9a-f]+),0x6\(%eax\)", t)] if m), None)
        rocket = "WolfRocketSoD" if obc == 0x25 else "WolfRocket"
        dflt = []
        if hp and kind != "Decor":
            dflt += [f"\t\tHealth {max(1, hp[2])};"] + ([f"\t\tClassicBase.SkillHealth {hp[0]}, {hp[1]}, {hp[2]}, {hp[3]};"] if kind == "Enemy" else [])
        dk = next((x for x in (find("die0"), die) if x in kills), None)  # Trans, Uber: die0
        if kind == "Enemy" and dk:
            pts, drop = kills[dk]  # KillActor: GivePoints, PlaceItemType
            if pts:
                dflt.append(f"\t\tClassicBase.ScoreAmount {pts};")
            if drop is not None and drop in first_of_type and f"OerStat{first_of_type[drop]:03d}" in statics:
                dflt.append(f'\t\tDropItem "OerStat{first_of_type[drop]:03d}"; // bonus type {drop}')
        if kind == "Enemy":
            c, _ = chain(exe, shoot)
            dflt += actor_sounds(exe, obc, {byaddr.get(x[4], "") for x in c})
        if dflt:
            L += ["\tDefault", "\t{"] + dflt + ["\t}"]
        L += ["\tStates", "\t{"]
        c, lp = chain(exe, st0)
        L += frames(c, lp, "Spawn", False)
        if kind == "Enemy":
            c, lp = chain(exe, see)
            L += frames(c, lp, "See", True)
            c, lp = chain(exe, shoot)
            cut = next((k for k, x in enumerate(c) if byaddr.get(x[3], "") in CHASES), len(c))
            # an attack that loops (the Angel's throws) keeps its loop
            L += frames(c[:cut], lp if cut == len(c) else None, "Missile", False)
            tired = find("tired")
            if tired:
                c, lp = chain(exe, tired)
                cut = next((k for k, x in enumerate(c) if byaddr.get(x[3], "") in CHASES), len(c))
                L += frames(c[:cut], None, "Tired", False)
        if die and kind != "Decor":
            c, lp = chain(exe, find("die0") or die)
            L += frames(c, lp, "Death", False)
        L += ["\t}", "}", ""]
        out += L
        done[key] = cls
        codes[code] = cls
    # SpawnStand / SpawnPatrol type 2 / 3 (codes 384-387 standing, 388-391 walking, the
    # direction is code - first): the grd2 states
    for first, sname, label in ((384, "_s_grd2stand", "Stand"), (388, "_s_grd2path1", "Path")):
        st0 = exe.sym.get(sname)
        if not st0:
            continue
        die = exe.sym.get("_s_grd2die1")
        for dr in range(4):
            cls = f"OerGrd2{label}{dr}"
            L = [f"class {cls} : OeoObjectActor // SpawnStand/SpawnPatrol type {2 if label == 'Stand' else 3}: s_grd2*", "{",
                 f"\toverride void PostBeginPlay() {{ Super.PostBeginPlay(); angle = {90 * dr}; }}", "\tStates", "\t{"]
            c, lp = chain(exe, st0)
            L += frames(c, lp, "Spawn", False)
            if die:
                c, lp = chain(exe, die)
                L += frames(c, lp, "Death", False)
            L += ["\t}", "}", ""]
            out += L
            codes[first + dr] = cls
    (ROOT / "Scripts/Custom/OerEnemies.zs").write_text("\n".join(out))
    return codes, used, notes


if __name__ == "__main__":
    main()
