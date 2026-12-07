#!/usr/bin/env python3
"""Generate Operation Eisenfaust: Origins' map objects from its own Eisenfaust.exe.

    python3 -I tools/oeogen.py <path to Eisenfaust.exe>

Eisenfaust.exe (Wolf4SDL, MinGW, stripped) keeps Wolf4SDL's tables; the addresses below
were found by hand (see docs in the commit history):

  statinfo[]       .data 0x439960, 298 entries of 10 bytes: short picnum, int type, int flags
  ScanInfoPlane    switch on the plane-1 code at 0x420ebf: jump table 0x446dd0, 483 entries;
                   a case that calls SpawnStatic (0x40e1bc) passes the statinfo index as
                   "lea disp(%ebx),%eax" (plane-1 code + disp) or "movl $index,0x8(%esp)"
  SpawnStatic      type switch 0x4423fc: 0 nothing, 1 block, 50 breakable wall section,
                   47 TNT (counted as needed), 9-21/28 treasure, the rest bonuses (GetBonus,
                   0x415d96, switch 0x442e58), 23 a used clip lying there (not a bonus)
  flags            0x100 bright, 0x200 flat east-west, 0xa00 flat north-south, 0x4000 wall
                   section (drawn flat in the wall line; broken by TNT)

Writes:
  Scripts/Custom/OeoActors.zs   one class per statinfo entry the maps use
  Data/TileCodes/OEO.txt        the plane-1 static codes (between the generated markers)
  Textures.OEO.txt              Sprite declarations for the generic canvases they draw
"""
import re
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

STATINFO, NSTAT = 0x439960, 298
SCAN, NSCAN = 0x446dd0, 483
SPAWNSTATIC = 0x40E1BC

# GetBonus (Eisenfaust.exe 0x415d96): what each bonus type does, as OeoBonus.Apply() reads it
BONUS = {
    2: "gibs", 3: "health5", 4: "health25", 5: "key1", 6: "key2", 7: "key3", 8: "key4",
    9: "notebook", 10: "files", 11: "passwords", 12: "chalice",
    22: "clip8", 24: "chainbox", 25: "machinegun", 26: "chaingun", 27: "health10", 28: "oneup",
    29: "clipbox", 30: "ouch", 31: "rifle", 32: "backpack", 33: "rifleclip", 34: "disguise",
    35: "bread", 36: "wirecutters", 38: "landmine", 39: "chainammo", 40: "pistol", 41: "ouch",
    42: "medkit", 43: "rifle2", 44: "shotgun", 45: "rockets", 46: "coat", 47: "tnt",
    48: "onekey", 49: "threekey",
}


class Exe:
    def __init__(self, path):
        self.d = Path(path).read_bytes()
        d = self.d
        pe = struct.unpack_from("<I", d, 0x3C)[0]
        nsec = struct.unpack_from("<H", d, pe + 6)[0]
        opt = struct.unpack_from("<H", d, pe + 20)[0]
        base = struct.unpack_from("<I", d, pe + 52)[0]
        self.secs = []
        for i in range(nsec):
            o = pe + 24 + opt + 40 * i
            vs, va, rs, rp = struct.unpack_from("<IIII", d, o + 8)
            self.secs.append((base + va, max(vs, rs), rp))

    def off(self, va):
        for v, sz, rp in self.secs:
            if v <= va < v + sz:
                return rp + va - v
        raise ValueError(hex(va))

    def static_index(self, tile, case):
        """The statinfo index a ScanInfoPlane case spawns, or None if it is no SpawnStatic."""
        o = self.off(case)
        b = self.d[o:o + 40]
        m = re.match(rb"(\x8d\x43(.)|\x8d\x83(....)|\xc7\x44\x24\x08(....))\x89?", b, re.S)
        k = b.find(b"\xe8")
        while k >= 0 and k + 5 <= len(b):
            target = case + k + 5 + struct.unpack_from("<i", b, k + 1)[0]
            if target == SPAWNSTATIC:
                break
            k = b.find(b"\xe8", k + 1)
        else:
            return None
        if not m:
            return None
        if m.group(2) is not None:
            return tile + struct.unpack("<b", m.group(2))[0]
        if m.group(3) is not None:
            return tile + struct.unpack("<i", m.group(3))[0]
        return struct.unpack("<i", m.group(4))[0]


def sprite_names(ext="OEO"):
    """GraphicMaps OEO sprite list: one entry per VSWAP sprite (the position is the sprite
    number Eisenfaust.exe uses); an entry is "NAME"; or `label { "NAME"; "NAME2" ...; }`
    (several canvases for one sprite: the first name is used)."""
    text = (ROOT / f"Data/GraphicMaps/{ext}.txt").read_text()
    i = text.find("Sprites")
    body = text[text.find("{", i) + 1:]
    body = re.sub(r"//[^\n]*", "", body)
    toks = re.findall(r'"[^"]*"|\{|\}|;|[^\s{};"]+', body)
    names, k = [], 0
    while k < len(toks) and toks[k] != "}":
        tk = toks[k]
        if tk.startswith('"'):
            names.append(tk.strip('"'))
            k += 1
        elif tk == ";":
            k += 1
        else:
            k += 2  # label {
            depth, first = 1, None
            while depth:
                x = toks[k]
                if x == "{":
                    depth += 1
                elif x == "}":
                    depth -= 1
                elif x.startswith('"') and depth == 1 and first is None:
                    first = x.strip('"')
                k += 1
            names.append(first or "")
    return names



# Player weapons (Eisenfaust.exe): weaponscale[] (.data 0x43e780) gives each weapon number's
# first sprite, attackinfo[] (.data 0x43cfe0, 13 entries of {tics, attack, frame} per weapon)
# its sequence. Weapons 7, 9, 11 are the MG, rifle and pistol reloads, 12-14 the shotgun's,
# 10 the rifle through its scope, 15 both shotgun barrels at once. GunAttack (0x4183b0)
# fires `pellets` rays up to `spread` degrees off, each doing rand % mod * mul + add.
WEAPONSCALE, ATTACKINFO = 0x43E780, 0x43CFE0
WEAPONS = [
    # class, weapon, slot, ammo, magazine, reload sequences, pellets, spread, (mod, mul, add), sound, tag
    ("OeoKnife", 0, 1, "", 0, (), 0, 0, None, "", "Knife"),
    ("OeoPistol", 1, 2, "OeoBullets", 8, (11,), 1, 5, (15, 1, 8), "weapons/wpistol", "Pistol"),
    ("OeoMachineGun", 2, 3, "OeoBullets", 32, (7,), 1, 5, (20, 1, 6), "weapons/wmachinegun", "Machine Gun"),
    ("OeoChaingun", 3, 4, "OeoBelt", 0, (), 1, 8, (12, 1, 4), "weapons/wchaingun", "Chaingun"),
    ("OeoRifle", 4, 5, "OeoRifleAmmo", 5, (9,), 1, 0, (8, 10, 50), "weapons/wpistol", "Rifle"),
    ("OeoShotgun", 5, 6, "OeoShells", 2, (12, 13, 14), 12, 5, (20, 1, 10), "weapons/wmachinegun", "Shotgun"),
    ("OeoWireCutters", 6, 7, "", 0, (), 0, 0, None, "", "Wire Cutters"),
]
EXTRA_SEQ = {"OeoRifle": (10, 1, 0, (8, 10, 50)), "OeoShotgun": (15, 14, 6, (24, 1, 12))}


def wtics(t):
    return max(1, round(t / 2))  # Wolf4SDL tics are 70 Hz


def weapon_states(exe, names, w, label, pellets, spread, dmg, ws=None, ai=None):
    """States for attackinfo sequence w: entry k shows its frame for the previous entry's
    tics (Wolf4SDL T_Attack) and runs the previous entry's attack first."""
    ws, ai = ws or WEAPONSCALE, ai or ATTACKINFO
    base = struct.unpack_from("<16i", exe.d, exe.off(ws))[w]
    seq = []
    for k in range(13):
        t, a, f = struct.unpack_from("<hhh", exe.d, exe.off(ai) + 78 * w + 6 * k)
        seq.append((t, a, f))
        if a in (-1, -2):
            break
    shoot = f"A_OeoShoot({pellets}, {spread}, {dmg[0]}, {dmg[1]}, {dmg[2]})" if dmg else ""
    L, used = [], set()
    for k, (t, a, f) in enumerate(seq):
        nm = names[base + f]
        used.add(nm)
        spr, fr = nm[:4], nm[4]
        dur = wtics(seq[k - 1][0] if k else t)
        prev = seq[k - 1][1] if k else 0
        code = {1: shoot, 2: 'A_WolfPunch(GameHandler.WolfRandom() >> 4, true, CPF_NOTURN, "WolfPuff", 64, meleesound:OriginsSounds.GameSound("weapons/wknife"), misssound:OriginsSounds.GameSound("weapons/wknife"))',
                4: shoot, 5: "A_OeoLoad()", 9: "A_OeoCutWire()"}.get(prev, "")
        if prev in (3, 4) and k >= 2:
            # T_Attack: attack 3 (machine gun) / 4 (chaingun: fire too) step back while the
            # trigger is held and there is ammo
            if code:
                L.append(f"\t\t\t{spr} {fr} 0 {{ {code}; }}")
            L.append(f'\t\t\t{spr} {fr} 0 A_OeoRefire("{label}{k - 1}");')
            code = ""
        L.append(f"\t\t{label}{k}:")
        L.append(f"\t\t\t{spr} {fr} {dur}" + (f" {{ {code}; }}" if code else ";"))
    L.append("\t\t\tGoto Ready;")
    return L, used, names[base]  # idle: weaponframe 0


def gen_weapons(exe, names, prefix="Oeo", ws=None, ai=None):
    out = ["// Operation Eisenfaust: Origins weapons, generated by tools/oeogen.py from Eisenfaust.exe",
           "// (weaponscale[] 0x43e780, attackinfo[] 0x43cfe0, GunAttack 0x4183b0). Do not edit by hand.",
           ""]
    frames = set()
    for cls, w, slot, ammo, mag, reloads, pellets, spread, dmg, snd, tag in WEAPONS:
        fire, used, ready = weapon_states(exe, names, w, "A", pellets, spread, dmg, ws, ai)
        frames |= used | {ready}
        rspr, rfr = ready[:4], ready[4]
        D = [f"Weapon.SlotNumber {slot};", f'Tag "{tag}";', "Weapon.AmmoGive 0;"]
        if ammo:
            D += [f'Weapon.AmmoType "{ammo}";', f"Weapon.AmmoUse {0 if mag else 1};"]
            if mag:
                D.append("+WEAPON.AMMO_OPTIONAL")
        else:
            D += ["Weapon.AmmoUse 0;", "+WEAPON.NOALERT"]
        if snd:
            D.append(f'AttackSound "{snd}";')
        L = [f"class {cls} : OeoWeapon", "{", "\tDefault", "\t{"] + [f"\t\t{x}" for x in D] + ["\t}"]
        if mag:
            L.append(f"\toverride int Magazine() {{ return {mag}; }}")
        L += ["\tStates", "\t{",
              "\t\tSpawn:", f"\t\t\t{rspr} {rfr} -1;", "\t\t\tStop;",
              "\t\tSelect:", f"\t\t\t{rspr} {rfr} 1 A_Raise(12);", "\t\t\tLoop;",
              "\t\tDeselect:", f"\t\t\t{rspr} {rfr} 0 A_OeoUnscope();",
              "\t\tDeselectLoop:", f"\t\t\t{rspr} {rfr} 1 A_Lower(12);", "\t\t\tLoop;",
              "\t\tReady:"]
        if cls == "OeoRifle":
            L.append(f'\t\t\t{rspr} {rfr} 0 A_JumpIf(invoker.scoped, "ScopeReady");')
        L += [f"\t\t\t{rspr} {rfr} 1 A_WeaponReady({'WRF_ALLOWRELOAD' if mag else '0'});", "\t\t\tLoop;",
              "\t\tFire:"]
        if cls == "OeoRifle":
            L.append(f'\t\t\t{rspr} {rfr} 0 A_JumpIf(invoker.scoped, "ScopeFire");')
        L += [f"\t\t\t{rspr} {rfr} 0 A_OelLoadedCheck();"] + fire
        if mag:
            L += ["\t\tReload:", f"\t\t\t{rspr} {rfr} 0 A_OeoReloadSequence();"]
            for r in reloads:
                rs, used, _ = weapon_states(exe, names, r, f"R{r}_", 0, 0, None, ws, ai)
                frames |= used
                L += [f"\t\tR{r}:"] + rs
        if cls in EXTRA_SEQ:
            w2, p2, s2, d2 = EXTRA_SEQ[cls]
            es, used, eready = weapon_states(exe, names, w2, "X", p2, s2, d2, ws, ai)
            frames |= used
            if cls == "OeoRifle":
                # weapon 10: the rifle through its scope (Origins' zoom key; here alt-fire)
                er, ef = eready[:4], eready[4]
                frames.add(eready)
                L += ["\t\tAltFire:", f"\t\t\t{rspr} {rfr} 0 A_OelAltPressed();", f"\t\t\t{rspr} {rfr} 8 A_OelToggleScope();", "\t\t\tGoto Ready;",
                      "\t\tScopeReady:", f"\t\t\t{er} {ef} 1 A_WeaponReady(WRF_ALLOWRELOAD);",
                      f'\t\t\t{er} {ef} 0 A_JumpIf(!invoker.scoped, "Ready");', "\t\t\tLoop;",
                      "\t\tScopeFire:", f"\t\t\t{er} {ef} 0 A_OelLoadedCheck();"]
                L += [x.replace("Goto Ready", "Goto ScopeReady") for x in es]
            else:
                # weapon 15: both barrels (Cmd_AltFire with two shells loaded)
                L += ["\t\tAltFire:", f"\t\t\t{rspr} {rfr} 0 A_OelAltPressed();", f'\t\t\t{rspr} {rfr} 0 A_JumpIf(invoker.loaded < 2, "Fire");'] + es
        L += ["\t}", "}", ""]
        out += L
    text = "\n".join(out)
    if prefix != "Oeo":
        text = re.sub(r"^class Oeo", "class " + prefix, text, flags=re.M)
        text = text.replace("Origins weapons, generated by tools/oeogen.py", "Origins Remastered weapons, generated by tools/oergen.py")
    (ROOT / "Scripts/Custom" / (prefix + "Weapons.zs")).write_text(text)
    return frames



# Origins' own actors (ScanInfoPlane's spawn functions): state chains from the exe. A state
# is 17 bytes: rotate, shape, tics, think, action, next. Per object class (obclass):
# FirstSighting's chase state (0x4494a0), T_Chase's attack state (0x442818), KillActor's
# death state (0x449334), starthitpoints[4][70] (0x43a580).
FIRSTSIGHT, CHASEATK, KILLACTOR, HITPOINTS = 0x4494A0, 0x442818, 0x449334, 0x43A580
T_STAND, T_CHASE, T_PATH, T_PRISONER = 0x411BE0, 0x411BF4, 0x412258, 0x412392
A_SHOOT, A_SCREAM, A_BLAST, A_HAZARD = 0x4125AE, 0x410944, 0x40F356, 0x40F4AA
# Sounds (sound numbers: audiosod.h soundnames; SNDINFO.OEO oeo/snd/NNN): FirstSighting's
# case (FIRSTSIGHT) and A_DeathScream's (jump table 0x442668, 61 cases) play theirs with
# SD_PlaySound (0x40a212) or PlaySoundLocActor (0x420db8); T_Shoot (0x4125ae) plays
# SSFIRESND for object classes 0x12, 0x19 and 0x28 (mask 0x400081 from 0x12), NAZIFIRESND
# for the rest; 0x41291c plays 0x44, T_FatShoot 0x3c.
SD_PLAY, LOC_ACTOR, DEATHSCREAM_JT = 0x40A212, 0x420DB8, 0x442668
SHOOT_SOUND = {0x41291C: 0x44, 0x4127DE: 0x3C}
SSFIRE_CLASSES = (0x12, 0x19, 0x28)
SHOOTS = (0x4125AE, 0x41291C, 0x4127DE)  # T_Shoot and kin; 0x4127de T_FatShoot (0x411250: A_Breathing)
# The bosses' routines, as Remastered's named ones (their state chains line up one for one):
# T_Will (Wilhelm, the Angel, the Death Knight) and T_Fat chase; T_Launch fires a rocket
# (the Death Knight, obclass 0x22, s_hrocket); T_SchabbThrow the Angel's syringe;
# A_StartAttack / A_Relaunch its three throws, then tired (s_angeltired 0x43cbd0); A_Slurpie
# a sound
T_WILL, T_FAT, T_LAUNCH, T_THROW = 0x410E42, 0x4117E6, 0x411098, 0x4116D0
A_STARTATTACK, A_RELAUNCH, ANGELTIRED = 0x41130E, 0x41131C, 0x43CBD0
CHASES = (T_CHASE, T_WILL, T_FAT)
GIVEPOINTS, PLACEITEM = 0x414318, 0x40E32A
# ScanInfoPlane's boss cases: code -> spawn function (state, obclass, starthitpoints index);
# Fettgesicht's attack is not in T_Chase's table (s_fatshoot1 0x43ce89)
BOSSES = {106: 0x411366, 107: 0x411264, 125: 0x410C0C, 142: 0x410CA6, 143: 0x410DA8,
          160: 0x40F722, 161: 0x410FFE, 179: 0x411646}
BOSS_NAMES = {106: "Spectre", 107: "Angel", 125: "Trans", 142: "Uber", 143: "Will", 160: "Gatler",
              161: "Death", 179: "Fat"}
FATSHOOT = 0x43CE89
# code(s), object class, spawn state, kind, note
ACTORS = [
    ((16,), 0x2B, 0x43BF76, "object", "barrel (half the time leaves burning ground, bonus type 30)"),
    ((75,), 0x30, 0x43BE44, "object", "barrel"),
    ((3,), 0x2A, 0x43BE44, "object", "barrel"),
    ((322,), 0x3B, 0x43B56F, "object", "street lamp"),
    ((358,), 0x3A, 0x43B54D, "object", "street lamp"),
    ((444,), 0x11, 0x43B4F8, "object", "snowman"),
    ((124,), 0x46, 0x43AA25, "decor", "dead guard"),
    ((36,), 0x38, 0x43C1C9, "object", "prisoner"),
    ((45,), 0x39, 0x43C21E, "object", "prisoner"),
    ((60,), 0x37, 0x43C174, "object", "prisoner"),
    ((59,), 0x35, 0x43C0CA, "object", "prisoner"),
    ((265,), 0x36, 0x43C11F, "object", "prisoner"),
    ((275,), 0x34, 0x43C075, "object", "prisoner"),
    ((362,), 0x32, 0x43BFCB, "object", "prisoners on a bench"),
    ((363,), 0x33, 0x43C020, "object", "prisoners on a bench"),
    ((134, 135, 342), 0x3D, 0x43AA47, "hazard", "invisible hazard"),
    ((482,), 0x3D, 0x43AA47, "hazard", "invisible hazard"),
    ((351,), 0x15, 0x43C273, "enemy", "machine gun nest"),
    ((352,), 0x19, 0x43C3C7, "enemy", "soldier"),
    ((408,), 0x23, 0x43B7F5, "enemy", "officer at an execution"),
    ((411,), 0x24, 0x43B8C1, "enemy", "officer at an execution"),
    ((414,), 0x25, 0x43B938, "enemy", "officers at an execution"),
    ((423,), 0x28, 0x43BCCE, "enemy", "guard"),
    ((422,), 0x3B, 0x43B690, "enemy", "guard"),
]
# SpawnStand / SpawnPatrol type 2 / 3: prisoners standing (384-387) and walking (388-391),
# direction = code - first
PRISONERS = [(384, 0x02, 0x43B10D), (388, 0x03, 0x43B2E9)]
# 0x41027c(type): prisoners and workers in place (type -> object class, state)
POSED = {4: 1, 87: 7, 268: 5, 281: 6, 292: 3, 300: 4, 309: 10, 315: 2, 317: 11, 343: 12, 359: 13, 442: 8, 443: 9}
POSED_TABLE = 0x4425DC


def gen_actors(exe, names):
    d = exe.d

    def st(a):
        r, shape, tic, think, act, nxt = struct.unpack_from("<BhhIII", d, exe.off(a))
        return shape, tic, think, act, nxt

    def chain(a):
        out, seen = [], {}
        while a and a not in seen:
            seen[a] = len(out)
            sh, t, th, ac, nx = st(a)
            out.append((sh, t, th, ac))
            a = nx
        return out, (seen.get(a) if a else None)

    def table_state(tbl, n, obc):
        """the state a jump-table case for obclass sets (movl $state,0x4(%esp))"""
        jt = struct.unpack_from(f"<{n}I", d, exe.off(tbl))
        if obc >= n:
            return None
        o = exe.off(jt[obc])
        m = re.search(rb"\xc7\x44\x24\x04(....)", d[o:o + 48], re.S)
        return struct.unpack("<I", m.group(1))[0] if m else None

    def hp(obc):
        return [struct.unpack_from("<h", d, exe.off(HITPOINTS) + 2 * (k * 70 + obc))[0] for k in range(4)]

    used = set()
    shot = set()  # the shoot actions of the class being written
    rocket = ["WolfRocket"]
    first_of_type = {}
    for i in range(NSTAT):  # PlaceItemType: the first statinfo of the type
        first_of_type.setdefault(struct.unpack_from("<hII", d, exe.off(STATINFO) + 10 * i)[1], i)

    def frames(c, loopto, label, mode, after):
        L = [f"\t\t{label}:"]
        for k, (sh, t, th, ac) in enumerate(c):
            nm = names[sh] if 0 <= sh < len(names) and names[sh] else ""
            if sh == 0 or len(nm) < 5:
                spr, fr = "TNT1", "A"
            else:
                used.add(nm)
                spr, fr = nm[:4], nm[4]
            if loopto is not None and k == loopto and k:
                L.append(f"\t\t{label}Loop:")
            code = []
            if th == T_STAND:
                code.append('A_LookEx(0, 0, 0, 2048, 0, "See")')
            elif th in CHASES and mode == "chase":
                code.append('A_NaziChase(null, "Missile")')
            elif th in (T_PATH, T_PRISONER):
                code.append("A_Wander()")
            if ac in SHOOTS:
                shot.add(ac)
                code.append("A_FaceTarget()")
                code.append("A_NaziShoot()")
            elif ac == A_SCREAM:
                code.append("A_Scream()")
            elif ac == A_BLAST:
                code.append("A_OeoBlast()")
            elif ac == A_HAZARD:
                code.append("A_OeoHazard()")
            elif ac == T_LAUNCH:
                code += ["A_FaceTarget()", f'A_SpawnProjectile("{rocket[0]}", 30, 0, 0)']
            elif ac == T_THROW:
                code += ["A_FaceTarget()", 'A_SpawnProjectile("Syringe", 30, 0, 0)']
            elif ac == A_STARTATTACK:
                code.append("A_OerStartAttack()")
            elif ac == A_RELAUNCH:
                code.append("return A_OerRelaunch()")
            if t:
                tics = max(1, round(t / 2))
            elif th:
                tics = 4  # a 0-tic state with a think runs it every frame: look/chase every 4
            else:
                tics = -1 if k == len(c) - 1 and loopto == k else 1
            body = " { " + "; ".join(code) + "; }" if code else ";"
            L.append(f"\t\t\t{spr} {fr} {tics}{body}")
        if after:
            L.append(f"\t\t\t{after};")
        elif loopto is not None and not (c[loopto][1] == 0 and not c[loopto][2] and loopto == len(c) - 1):
            L.append(f"\t\t\tGoto {label}{'Loop' if loopto else ''};")
        else:
            L.append("\t\t\tStop;")
        return L

    out = ["// Operation Eisenfaust: Origins' own actors, generated by tools/oeogen.py from the state",
           "// chains in Eisenfaust.exe (spawn functions of ScanInfoPlane, FirstSighting, T_Chase,",
           "// KillActor, starthitpoints[]). Do not edit by hand. Bases: OeoRules.zs.", ""]
    codes = {}

    def calls(a, n=200):
        """[(last movl $imm,(%esp), call target)] up to the first jmp"""
        o, b, k, last, res = exe.off(a), d[exe.off(a):exe.off(a) + n], 0, None, []
        while k < len(b):
            if b[k:k + 3] == b"\xc7\x04\x24":
                last = struct.unpack_from("<I", b, k + 3)[0]
                k += 7
                continue
            if b[k] == 0xE8:
                res.append((last, a + k + 5 + struct.unpack_from("<i", b, k + 1)[0]))
                k += 5
                continue
            if b[k] in (0xE9, 0xEB) and res:
                break
            k += 1
        return res

    death_jt = struct.unpack_from("<61I", d, exe.off(DEATHSCREAM_JT))

    def played(a):
        """the first sound a case plays"""
        return next((arg for arg, tgt in calls(a) if tgt in (SD_PLAY, LOC_ACTOR) and arg is not None), None)

    def add_sounds(L, obc):
        """SeeSound / AttackSound / DeathSound into the Default block (the first \t} line)"""
        jt = struct.unpack_from("<62I", d, exe.off(FIRSTSIGHT))
        see = played(jt[obc]) if obc < 62 else None
        death = played(death_jt[obc]) if obc < 61 else None
        attack = None
        for fn in sorted(shot):
            attack = SHOOT_SOUND.get(fn, 0x3C if obc in SSFIRE_CLASSES else 0x3A)
        S = [f'\t\t{prop} "oeo/snd/{n:03d}";' for prop, n in (("SeeSound", see), ("AttackSound", attack), ("DeathSound", death)) if n is not None]
        k = L.index("\t}")
        L[k:k] = S

    def emit(cls, obc, spawn, kind, note, angle=None):
        shot.clear()
        h = hp(obc)
        c, lp = chain(spawn)
        L = [f"class {cls} : Oeo{kind.capitalize()}Actor // {note}: object class {obc:#x}", "{", "\tDefault", "\t{"]
        if kind == "enemy":
            L += [f"\t\tHealth {h[2]};", f"\t\tClassicBase.SkillHealth {h[0]}, {h[1]}, {h[2]}, {h[3]};"]
        elif kind == "object":
            L += [f"\t\tHealth {max(1, h[2])};"]
        if obc == 0x2B:
            L += ['\t\tOeoObjectActor.Leaves "OeoStat250";']
        L += ["\t}"]
        if angle is not None:
            L.append(f"\toverride void PostBeginPlay() {{ Super.PostBeginPlay(); angle = {angle}; }}")
        L += ["\tStates", "\t{"]
        L += frames(c, lp, "Spawn", "stand", None)
        if kind == "enemy":
            cs = table_state(FIRSTSIGHT, 62, obc)
            if cs:
                cc, cl = chain(cs)
                L += frames(cc, cl, "See", "chase", None)
            ats = table_state(CHASEATK, 61, obc)
            if ats:
                ac_, al = chain(ats)
                # the attack runs into the chase loop: stop at the first chase frame
                cut = next((k for k, x in enumerate(ac_) if x[2] in CHASES), len(ac_))
                L += frames(ac_[:cut], None, "Missile", "attack", "Goto See")
        if kind in ("object", "enemy"):
            ds = table_state(KILLACTOR, 62, obc)
            if ds:
                dc, dl = chain(ds)
                L += frames(dc, dl, "Death", "death", None)
        if kind == "enemy":
            add_sounds(L, obc)
        L += ["\t}", "}", ""]
        out.extend(L)

    for cl, obc, spawn, kind, note in ACTORS:
        cls = f"OeoActor{cl[0]}"
        emit(cls, obc, spawn, kind, note)
        for c in cl:
            codes[c] = cls
    for first, obc, spawn in PRISONERS:
        for dr in range(4):
            cls = f"OeoActor{first + dr}"
            emit(cls, obc, spawn, "object", "prisoner", angle=90 * dr)
            codes[first + dr] = cls
    jt = struct.unpack_from("<14I", d, exe.off(POSED_TABLE))
    for code, typ in sorted(POSED.items()):
        o = exe.off(jt[typ])
        blk = d[o:o + 40]
        m = re.search(rb"\xc7\x44\x24\x08(....)", blk, re.S)
        k = re.search(rb"\xc7\x40\x06(....)", d[o:o + 60], re.S)
        state = struct.unpack("<I", m.group(1))[0]
        obc = struct.unpack("<I", k.group(1))[0] if k else 4
        cls = f"OeoActor{code}"
        emit(cls, obc, state, "object", f"prisoners/workers (0x41027c type {typ})")
        codes[code] = cls
    # the bosses: their spawn functions (movl $state,0x8(%esp); movl $obclass,0x6(%eax);
    # movzwl starthitpoints+2*n(%eax)) and KillActor's case (GivePoints, PlaceItemType,
    # the death state); points and drops as Remastered's (tools/oergen.py)
    kill_jt = struct.unpack_from("<62I", d, exe.off(KILLACTOR))
    for code, fn in sorted(BOSSES.items()):
        shot.clear()
        blk = d[exe.off(fn):exe.off(fn) + 120]
        spawn = struct.unpack("<I", re.search(rb"\xc7\x44\x24\x08(....)", blk, re.S).group(1))[0]
        obc = struct.unpack("<I", re.search(rb"\xc7\x40\x06(....)", blk, re.S).group(1))[0]
        hidx = next(((v - HITPOINTS) // 2 for m in re.finditer(rb"\x0f\xb7[\x80-\xbf](....)", blk, re.S)
                     for v in [struct.unpack("<I", m.group(1))[0]] if HITPOINTS <= v < HITPOINTS + 140), None)
        h = [struct.unpack_from("<h", d, exe.off(HITPOINTS) + 2 * (k * 70 + hidx))[0] for k in range(4)]
        pts = drop = None
        for arg, tgt in calls(kill_jt[obc]):
            if tgt == GIVEPOINTS:
                pts = arg
            elif tgt == PLACEITEM:
                drop = arg
        rocket[0] = "WolfRocketSoD" if obc == 0x22 else "WolfRocket"
        cls = f"Oeo{BOSS_NAMES[code]}"
        L = [f"class {cls} : OeoEnemyActor // ScanInfoPlane {code}: spawn 0x{fn:x}, object class {obc:#x}", "{", "\tDefault", "\t{",
             f"\t\tHealth {h[2]};", f"\t\tClassicBase.SkillHealth {h[0]}, {h[1]}, {h[2]}, {h[3]};"]
        if pts:
            L.append(f"\t\tClassicBase.ScoreAmount {pts};")
        if drop is not None and drop in first_of_type:
            L.append(f'\t\tDropItem "OeoStat{first_of_type[drop]:03d}"; // bonus type {drop}')
        L += ["\t}", "\tStates", "\t{"]
        c, lp = chain(spawn)
        L += frames(c, lp, "Spawn", "stand", None)
        cc, cl = chain(table_state(FIRSTSIGHT, 62, obc))
        L += frames(cc, cl, "See", "chase", None)
        ats = FATSHOOT if code == 179 else table_state(CHASEATK, 61, obc)
        ac_, al = chain(ats)
        cut = next((k for k, x in enumerate(ac_) if x[2] in CHASES), len(ac_))
        L += frames(ac_[:cut], al if cut == len(ac_) else None, "Missile", "attack", None if cut == len(ac_) else "Goto See")
        if code == 107:
            tc_, tl = chain(ANGELTIRED)
            cut = next((k for k, x in enumerate(tc_) if x[2] in CHASES), len(tc_))
            L += frames(tc_[:cut], None, "Tired", "attack", "Goto See")
        dc, dl = chain(table_state(KILLACTOR, 62, obc))
        L += frames(dc, dl, "Death", "death", None)
        add_sounds(L, obc)
        L += ["\t}", "}", ""]
        out.extend(L)
        codes[code] = cls
    (ROOT / "Scripts/Custom/OeoEnemies.zs").write_text("\n".join(out))
    return codes, used

def main():
    exe = Exe(sys.argv[1])
    names = sprite_names()
    stat = []
    for i in range(NSTAT):
        stat.append(struct.unpack_from("<hII", exe.d, exe.off(STATINFO) + 10 * i))
    jt = struct.unpack_from(f"<{NSCAN}I", exe.d, exe.off(SCAN))
    tiles = {}
    for t, case in enumerate(jt):
        idx = exe.static_index(t, case)
        if idx is not None and 0 <= idx < NSTAT:
            tiles[t] = idx

    out = ["// Operation Eisenfaust: Origins statics, generated by tools/oeogen.py from the game's",
           "// own Eisenfaust.exe (statinfo[] at 0x439960, ScanInfoPlane's jump table at 0x446dd0).",
           "// Do not edit by hand; change the generator and run it again. Behaviour: OeoRules.zs.",
           ""]
    used_names = set()
    # plus the burning ground a barrel leaves (bonus type 30, KillActor 0x2b)
    extra = {i for i, (pic, typ, fl) in enumerate(stat) if typ == 30}
    for idx in sorted(set(tiles.values()) | extra):
        pic, typ, flags = stat[idx]
        name = names[pic] if pic < len(names) else ""
        if not name or len(name) < 5:
            continue
        used_names.add(name)
        spr, frame = name[:4], name[4]
        bright = " Bright" if flags & 0x100 else ""
        cls = f"OeoStat{idx:03d}"
        D, extra = [], []
        if typ in BONUS:
            parent = "OeoBonus"
            D = [f'OeoBonus.Kind "{BONUS[typ]}";'] + (["+COUNTITEM"] if 9 <= typ <= 21 or typ == 28 else [])
        elif flags & 0x4000:
            # a section of wall: flat in the wall line (OeoWallSection finds it), solid while whole
            parent = "OeoWallSection"
            if typ in (1, 50):
                D = ["+SOLID"]
        elif flags & 0x200:
            parent = "OeoFlatStatic"
            D = ["+SOLID"] if typ == 1 else []
            if (flags & 0xE00) == 0xA00:
                extra = ["\toverride void PostBeginPlay() { Super.PostBeginPlay(); angle = 0; }"]
        elif typ == 1:
            parent = "OeoSolidStatic"
        else:
            parent = "OeoDecorStatic"
        out.append(f"class {cls} : {parent} // statinfo {idx}: picture {pic}, type {typ}, flags {flags:#x}")
        out.append("{")
        if D:
            out += ["\tDefault", "\t{"] + [f"\t\t{x}" for x in D] + ["\t}"]
        out += extra
        out += ["\tStates", "\t{", "\t\tSpawn:", f"\t\t\t{spr} {frame} -1{bright};", "\t\t\tStop;"]
        if pic == 493:
            # the wire fence the wire cutters open: Eisenfaust.exe sets its picture to 504
            # (0x1f8) and clears the block
            cut = names[504]
            used_names.add(cut)
            out += ["\t\tCut:", f"\t\t\t{cut[:4]} {cut[4]} -1;", "\t\t\tStop;"]
        out += ["\t}", "}", ""]
    (ROOT / "Scripts/Custom/OeoActors.zs").write_text("\n".join(out))

    # tile codes: the generated block replaces the previous one
    tc_path = ROOT / "Data/TileCodes/OEO.txt"
    tc = tc_path.read_text()
    begin, end = "\t\t// BEGIN oeogen statics", "\t\t// END oeogen statics"
    lines = [begin, "\t\t// ScanInfoPlane: plane-1 code -> SpawnStatic(statinfo index)"]
    for t in sorted(tiles):
        idx = tiles[t]
        pic = stat[idx][0]
        if pic < len(names) and len(names[pic]) >= 5:
            lines.append(f'\t\t{t} = "OeoStat{idx:03d}";')
    acodes, aused = gen_actors(exe, names)
    used_names |= aused
    lines.append("\t\t// Origins' own actors (OeoEnemies.zs)")
    for t in sorted(acodes):
        lines.append(f'\t\t{t} = "{acodes[t]}";')
    lines.append(end)
    block = "\n".join(lines)
    if begin in tc:
        tc = re.sub(re.escape(begin) + r".*?" + re.escape(end), lambda m: block, tc, flags=re.S)
    else:
        # drop the old hand-guessed static entries and insert the block after the plane-1 brace
        sec = re.search(r"\n\t1\s*\n\t\{\n", tc)
        head, rest = tc[:sec.end()], tc[sec.end():]
        rest = re.sub(r'^\t\t(\d+|0x[0-9a-fA-F]+) = "OeoStat\d+";\n', "", rest, flags=re.M)
        tc = head + block + "\n" + rest
    tc_path.write_text(tc)

    # Sprite declarations for the generic canvases (AnimDefs.OEO.txt holds the canvases)
    tex_path = ROOT / "Textures.OEO.txt"
    tex = tex_path.read_text() if tex_path.exists() else ""
    tbegin, tend = "// BEGIN oeogen sprites", "// END oeogen sprites"
    generic = sorted(n for n in used_names if re.match(r"O\d{3}[A-Z]0$", n))
    tblock = "\n".join([tbegin] + [f"Sprite {n}, 64, 64 {{ }}" for n in generic] + [tend])
    if tbegin in tex:
        tex = re.sub(re.escape(tbegin) + r".*?" + re.escape(tend), lambda m: tblock, tex, flags=re.S)
    else:
        tex = tblock + "\n" + tex
    tex_path.write_text(tex)
    # weapon frames past the TC-named ones (knife, Luger, MP40, chaingun) are generic
    # canvases; theirs get the weapon offset
    wframes = gen_weapons(exe, names)
    clash = wframes & used_names
    if clash:
        print("warning: weapon frames also drawn as statics:", sorted(clash))
    ad_path = ROOT / "AnimDefs.OEO.txt"
    ad = ad_path.read_text().splitlines()
    have = set()
    for i, line in enumerate(ad):
        m = re.match(r'canvastexture "(O\d{3}[A-Z]0)" ', line)
        if m:
            have.add(m.group(1))
            off = "-128 -97" if m.group(1) in wframes else "32 64"
            ad[i] = f'canvastexture "{m.group(1)}" 64 64 translucent offset {off}'
    # only the generic names: TC-named frames (CKNI, CLUG...) keep the TC's own sprites
    ad = [l for l in ad if not re.match(r'canvastexture "(CKNI|CLUG|CMGU|CCGU)[A-Z]0" ', l)]
    for n in sorted(n for n in wframes - have if re.match(r"O\d{3}[A-Z]0$", n)):
        ad.append(f'canvastexture "{n}" 64 64 translucent offset -128 -97')
    ad_path.write_text("\n".join(ad) + "\n")
    generic = sorted(set(generic) | {n for n in wframes if re.match(r"O\d{3}[A-Z]0$", n)})
    tblock = "\n".join([tbegin] + [f"Sprite {n}, 64, 64 {{ }}" for n in generic] + [tend])
    tex = tex_path.read_text()
    tex = re.sub(re.escape(tbegin) + r".*?" + re.escape(tend), lambda m: tblock, tex, flags=re.S)
    tex_path.write_text(tex)
    print(f"{len(tiles)} static codes, {len(set(tiles.values()))} statinfo entries, {len(generic)} canvas sprites")


if __name__ == "__main__":
    main()
