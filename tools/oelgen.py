#!/usr/bin/env python3
"""Generate Operation Eisenfaust: Legacy's actors, sprite names and sounds from the game's
own definition file, Legacy/Editstate.wle (Team RayCast's editor state: every sprite name,
state, enemy, spawn code, static, bonus, projectile and sound of the game).

    tools/oelgen.py PATH/TO/Legacy/Editstate.wle

Writes (all committed; the repo still ships no game data):
  Data/GraphicMaps/OEL.txt   Sprites section: each VSWAP sprite's canvas names
  Textures.OEL.txt           Sprite declarations for those names
  AnimDefs.OEL.txt           canvases (walls kept, sprites regenerated)
  SNDINFO.OEL                every sound the game defines and ships a file for
  Scripts/Custom/OelActors.zs  enemies, statics, pickups, projectiles, weapons
  Data/TileCodes/OEL.txt     plane 1 (actor codes); planes 0 (walls/doors) kept

Enemies keep the TC's own stand, patrol, chase and pain logic (ClassicNazi): their frames
are named in the TC's letter layout (walk A-D, stand E, pain F/J, death K-N) and their
attack, melee and death sequences are generated state by state from the game's states,
with Legacy's 70 Hz tics halved. Behaviour Legacy hard-codes (MG42 nests, burrowing,
resurrection, villagers, mecha suits) is not modelled.
"""
import json
import re
import sys
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TC = ROOT.parent / "Wolf3D-TC-3.0"
WALLS = 525
SPRITES = 2390


# --- Editstate.wle -----------------------------------------------------------------------

def parse_wle(path):
    """Blocks open and close with a [tag] at the same indentation (the closing tag is not
    always spelled like the opening one); values read 'VALUE  name [comment]'."""
    root = {}
    stack = [(-1, root)]
    for raw in open(path, encoding="latin1"):
        s = raw.strip()
        if not s:
            continue
        ind = len(raw) - len(raw.lstrip(" "))
        m = re.fullmatch(r"\[(.+)\]", s)
        if m:
            if stack[-1][0] == ind:
                stack.pop()
            else:
                node = {}
                stack[-1][1][m.group(1).split(":")[-1]] = node
                stack.append((ind, node))
            continue
        if s.startswith('"'):
            j = s.index('"', 1)
            val, rest = s[1:j], s[j + 1:].split()
        else:
            parts = s.split()
            val, rest = parts[0], parts[1:]
            for conv in (lambda v: int(v, 0), float):
                try:
                    val = conv(val)
                    break
                except ValueError:
                    pass
        if rest:
            stack[-1][1][rest[0]] = val
    return root


def vec(node):
    return [node[k] for k in sorted((k for k in node if k.isdigit()), key=int)]


# --- names ---------------------------------------------------------------------------------

def ident(s):
    return re.sub(r"[^A-Za-z0-9]", "", s.title().replace("_", " ")).replace(" ", "")


class Names:
    """Canvas names per VSWAP sprite. A frame is (base, letter): 8 rotations or rotation 0."""

    def __init__(self, taken):
        self.canvases = [[] for _ in range(SPRITES)]
        self.frames = {}          # (base, letter) -> (start, rotated)
        self.taken = set(taken)
        self.counter = 0
        self.generic = {}         # (start, rotated) -> (base, letter)
        self.gbase = None
        self.gletter = 26

    def newbase(self):
        alnum = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
        while True:
            n = self.counter
            self.counter += 1
            b = "L" + alnum[n // 1296 % 36] + alnum[n // 36 % 36] + alnum[n % 36]
            if b not in self.taken:
                self.taken.add(b)
                return b

    def put(self, base, letter, start, rotated):
        key = (base, letter)
        if key in self.frames:
            assert self.frames[key] == (start, rotated), (key, self.frames[key], start, rotated)
            return
        self.frames[key] = (start, rotated)
        if rotated:
            for r in range(8):
                if 0 <= start + r < SPRITES:
                    self.canvases[start + r].append(f"{base}{letter}{r + 1}")
        elif 0 <= start < SPRITES:
            self.canvases[start].append(f"{base}{letter}0")

    def any(self, start, rotated):
        """A shared name for a frame that needs no particular letter."""
        key = (start, rotated)
        if key not in self.generic:
            if self.gletter >= 26:
                self.gbase, self.gletter = self.newbase(), 0
            letter = chr(65 + self.gletter)
            self.gletter += 1
            self.put(self.gbase, letter, start, rotated)
            self.generic[key] = (self.gbase, letter)
        return self.generic[key]


class Frames:
    """Letters for one actor: reserved role letters on a primary base, the rest anywhere."""

    def __init__(self, names):
        self.names = names
        self.bases = [names.newbase()]
        self.used = {}            # (start, rotated) -> (base, letter)
        self.free = {self.bases[0]: list("ABCDEFGHIJKLMNOPQRSTUVWXYZ")}

    def role(self, letter, start, rotated):
        base = self.bases[0]
        if letter in self.free[base]:
            self.free[base].remove(letter)
        self.names.put(base, letter, start, rotated)
        self.used.setdefault((start, rotated), (base, letter))

    def get(self, start, rotated):
        key = (start, rotated)
        if key in self.used:
            return self.used[key]
        for base in self.bases:
            # a letter on a base holds either rotations or rotation 0, never both
            if self.free[base]:
                letter = self.free[base].pop(0)
                self.names.put(base, letter, start, rotated)
                self.used[key] = (base, letter)
                return self.used[key]
        base = self.names.newbase()
        self.bases.append(base)
        self.free[base] = list("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
        return self.get(start, rotated)


# --- generator -----------------------------------------------------------------------------

class Gen:
    def __init__(self, wle):
        self.d = wle
        self.spr = [s["name"] for s in vec(wle["sprites"])]
        self.sidx = {n: i for i, n in enumerate(self.spr)}
        self.states = {s["name"]: s for s in vec(wle["states"])}
        self.enemies = {e["name"]: e for e in vec(wle["enemies"])}
        self.spawns = vec(wle["spawns"])
        self.stats = vec(wle["statInfos"])
        self.bonuses = {b["name"]: b for b in vec(wle["bonuses"])}
        self.projs = {p["name"]: p for p in vec(wle["projs"])}
        self.sounds = {s["name"]: s["soundFileName"] for s in vec(wle["sounds"])}
        self.ambients = [a for a in vec(wle["ambients"]) if a.get("actor")]
        taken = set()
        for line in open(TC / "Textures.txt", encoding="latin1"):
            m = re.match(r"\s*Sprite\s+([A-Z0-9]{4})", line)
            if m:
                taken.add(m.group(1))
        self.names = Names(taken)
        self.out = []
        self.sndfiles = {}
        self.sound_names()

    # sounds
    def sound_names(self):
        folder = SOUNDDIR
        files = {p.name.lower(): p.name for p in folder.glob("*.ogg")} if folder else {}
        for name, fn in self.sounds.items():
            real = files.get(fn.lower())
            if real and fn != "BLANK.ogg":
                self.sndfiles[name] = real
        # randomSounds: a name standing for one of several sounds (death screams, explosions,
        # ricochets, footsteps...), used when the name has no file of its own
        self.randoms = {}
        for r in vec(self.d.get("randomSounds", {})):
            members = [x["str"] for x in vec(r.get("soundDefs", {})) if x.get("str") in self.sndfiles]
            if members and r["name"] not in self.sndfiles:
                self.randoms[r["name"]] = members

    def snd(self, name):
        if name and (name in self.sndfiles or name in self.randoms):
            return f"oel/{name.lower()}"
        return ""

    # sprites
    def shape(self, name, remap=None):
        i = self.sidx.get(name)
        if i is None:
            return None
        return remap(i) if remap else i

    def remapper(self, e):
        repls = []
        for r in vec(e.get("spriteRepls", {})):
            o = self.sidx.get(r["oldSprite"])
            n = self.sidx.get(r["newSprite"])
            if o is None or n is None:
                continue
            last = self.sidx.get(r["lastOldSprite"], o) if r["lastOldSprite"] else o
            repls.append((o, last, n))
        off = e.get("spriteOffset", {})
        so, sn = self.sidx.get(off.get("oldStart") or ""), self.sidx.get(off.get("newStart") or "")

        def f(i):
            for o, last, n in repls:
                if o <= i <= last:
                    return n + i - o
            if so is not None and sn is not None and i >= so:
                return i - so + sn
            return i
        return f

    def chain(self, start, limit=200):
        out, seen = [], set()
        n = start
        while n and n in self.states and n not in seen and len(out) < limit:
            seen.add(n)
            out.append(n)
            n = self.states[n]["next"]
        return out

    # state emission
    THINK = {
        "T_Stand": 'A_LookEx(0, 0, 0, 2048, 0, "See")',
        "T_Path": 'A_LookEx(0, 0, 0, 2048, 0, "See")',
        "T_CageMutWait": "A_OelWakeCheck()",
        "T_RopeMutWait": "A_OelWakeCheck()",
        "T_LadderMutWait": "A_OelWakeCheck()",
        "T_KnightSkelWait": "A_OelWakeCheck()",
        "T_SkelBuried": 'A_LookEx(0, 0, 0, 512, 0, "See")',
        "T_ZSSBuried": 'A_LookEx(0, 0, 0, 512, 0, "See")',
        "T_Chase": "A_NaziChase()",
        "T_DogChase": "A_NaziChase()",
        "T_MechMut4Chase": "A_NaziChase()",
        "T_MechMut4OneArmChase": "A_NaziChase()",
        "T_CageMutAwake": "A_NaziChase(); A_OelEscapeCheck()",
        "T_Aim": "A_FaceTarget()",
        "T_Aim2": "A_FaceTarget()",
        "T_Underground": "A_OelUnderground()",
        "T_MG42Wait": "A_OelMG42Wait()",
        "T_BarrelDebrisHurt": "OelDebrisHelper.Hurt(self)",
    }
    SHOTS = {
        "T_PistolShoot": "ATKPISTOLSND", "T_MP40Shoot": "ATKMP40SND", "T_RifleShoot": "ATKKAR98SND",
        "T_STG44Shoot": "ATKSTG44SND", "T_FireShotgun": "ATKSHOTGUNSND", "T_BossShoot": "",
        "T_BossShootS": "ATKCHAINGUNSND", "T_MG42Shoot": "ATKMG42SND", "T_MG42ShootS": "ATKMG42SND",
        "T_ZSSAttack": "ATKMP40SND",
    }
    PROJ = {"T_FireProj", "T_BossShootFireProj", "A_SewerBossShoot", "T_SciThrow", "T_BoneShrapnel"}
    MELEE = {"T_Melee", "T_SciMelee", "T_DogBite", "T_SkelAttack"}
    REFIRE = {"T_SSRefire", "T_OfcRefire", "T_ZSSRefire", "T_SSOfcRefire", "T_SkelMeleeLoop",
              "T_MG42GrdLoop", "T_MG42OfcLoop", "T_MG42SSLoop", "T_MG42MutLoop", "T_MG42SkelLoop", "T_MG42ZSSLoop"}
    BLAST = {"A_BarrelSplashDamage", "A_BJRocketBlast", "A_RocketBlast"}
    # Legacy.exe DamageActor: below half health en_boss turns into the uber skeleton
    TRANSFORMS = {"en_boss": ("s_bosstoskel1", "en_uberskel", "HANS2UBERSKELSND")}

    def action(self, e, act, refire_label):
        if not act:
            return []
        if act in self.SHOTS:
            snd = self.snd(self.SHOTS[act])
            return ([f'A_StartSound("{snd}", CHAN_WEAPON)'] if snd else []) + ['A_NaziShoot(1.0, "OelPuff")']
        if act in self.PROJ:
            p = e.get("projName") if e else ""
            if p and p in self.projs:
                return [f'A_SpawnProjectile("OelProj{ident(p)}", 32, 0, 0, CMF_AIMDIRECTION, pitch)']
            return []
        if act in self.MELEE:
            snd = self.snd("DOGATTACKSND") if act == "T_DogBite" else ""
            dmg = "(GameHandler.WolfRandom() >> 4)"
            if e and e.get("meleeDamageBase"):
                dmg = f'({e["meleeDamageBase"]} + random(0, {max(1, e.get("meleeDamageDivisor") or 8)}))'
            m = getattr(self, "cur_melee", {}) or {}
            hit = self.snd(m.get("hitSound")) or snd
            miss = self.snd(m.get("missSound"))
            return [f'A_CustomMeleeAttack({dmg}, "{hit}", "{miss}")']
        if act in self.REFIRE and refire_label:
            return [f'@A_JumpIf(target && CheckSight(target) && random(0, 255) < 160, "{refire_label}")']
        if act == "A_DeathScream":
            return ["A_DeathScream()"]
        if act == "A_RemoveBlocking":
            return ["A_NoBlocking(false)"]
        if act in self.BLAST:
            return ["A_Explode(64, 128)", 'A_QuakeEx(2, 2, 0, 12, 0, 640, "", QF_SCALEDOWN)']  # Tremor_ObjStart
        if act == "A_GreenToxBarrelHurt":
            return ["A_Explode(4, 64, XF_NOTMISSILE)"]
        if act == "T_StartDig":
            return ["A_OelStartDig(false)"]
        if act == "T_StartDigInChase":
            return ["A_OelStartDig(true)"]
        if act == "A_BecomeBlocking":
            return ["bSolid = true"]
        if act == "A_WaterMutEnter":
            return ["bShootable = false; bSolid = false"]
        if act == "A_WaterMutExit":
            return ["bShootable = true; bSolid = true"]
        if act in ("A_MechMut1SpawnSuit", "A_MechMut2Evacuate", "A_MechMut4Evacuate"):
            spawn = ((e or {}).get("surpriseAttack") or {}).get("spawnEnemyName") or ""
            if spawn in self.enemies:  # OB_SpawnSurpriseEnemy: the suit, or the mutant climbing out
                return [f'A_SpawnItemEx("OelE{ident(spawn[3:])}", 0, 0, 0, 0, 0, 0, 0, SXF_NOCHECKPOSITION | SXF_TRANSFERPOINTERS)']
            return []
        if act in ("A_CageMutFinishEscape", "A_HangedMutFinishDrop", "A_KnightSkelFinishDrop",
                   "T_RopeMutFinishSlide", "A_SpawnSurpriseEnemy"):
            return ["A_OelSpawnSurprise()"]
        if act == "A_BarrelDebrisFall":
            return ["A_NoBlocking(false)"]
        if act == "A_MechMut4Explode":
            return [f'A_StartSound("{self.snd("EXPLOSIONSND")}", CHAN_VOICE)']
        if act == "A_MechMut4NoArms":
            return ['A_SpawnProjectile("OelProjMechmut4noarms", 40, 0, 0, CMF_AIMDIRECTION, pitch)'] if "mechmut4noarms" in self.projs else []
        if act == "A_Smoke":
            return ['A_SpawnItemEx("WolfRocketSmoke", -8, 0, 0)']
        if act == "A_PlayMechBoomSound":
            return [f'A_StartSound("{self.snd("MECHAARMBOOMSND")}", CHAN_AUTO)']
        if act == "A_Dead":
            return ["A_OelVictory()"]
        if act == "A_BecomeVulnerable":
            return ["bInvulnerable = false"]
        if act == "A_FlameBurn":
            return ["A_OelFlameBurn()"]
        if act in ("A_FlameScream", "A_BossBurnStart"):
            return ["A_OelFlameScream()"]
        if act == "A_BossBurnRepeat":
            return ["A_OelBossBurnRepeat()"]
        if act == "A_SummonGhostFromDead":
            return ["A_OelSummon()"]
        if act == "A_ResurrectBody":
            return ["A_OelResurrectBody()"]
        if act == "A_RemoveShootable":
            return ["bShootable = false"]
        if act == "A_BecomeShootable":
            return ["bShootable = true"]
        if act == "A_VillagerFinishResponse":
            return ["A_OelVillagerLog()"]
        if act in ("A_VillagerRandomDelay", "A_BrownHorseRandomDelay"):
            return ["A_SetTics(random(100, 400))"]  # US_RndT_Range(200, 800) Legacy tics
        if act == "A_Slurpie":
            snd = self.snd("SLURPIESND")
            return [f'A_StartSound("{snd}", CHAN_VOICE)'] if snd else []
        if act == "A_MechaSound":  # the suit's steps shake the view nearby (Tremor_ObjStart)
            return ["A_StartSound(SeeSound, CHAN_VOICE)", 'A_QuakeEx(1, 1, 0, 6, 0, 384, "", QF_SCALEDOWN)']
        if act in ("A_BrownHorsePlaySound", "A_BlackCatPlaySound", "A_CageMutEscapeSound"):
            return ["A_StartSound(SeeSound, CHAN_VOICE)"]
        return []

    def emit_chain(self, lines, e, frames, start, label, remap, emitted, refire_label=None, deathdrop=False):
        """Emit the states reachable from `start` under `label`; jumps go to state labels."""
        names = self.chain(start)
        if not names:
            return
        lines.append(f"\t\t{label}:")
        if deathdrop:
            lines.append("\t\t\tTNT1 A 0 A_DeathDrop();")
        for idx, n in enumerate(names):
            if n in emitted:
                lines.append(f"\t\t\tGoto {emitted[n]};")
                return
            st = self.states[n]
            lab = "S_" + n
            emitted[n] = lab
            lines.append(f"\t\t{lab}:")
            i = self.shape(st["shapenum"], remap)
            if i is None:
                spr, let = "TNT1", "A"
            else:
                spr, let = frames.get(i, bool(st["rotate"]))
            think = self.THINK.get(st.get("think", ""), "")
            jumps = []
            if think == "A_NaziChase()" and e is not None:
                if getattr(self, "cur_summoner", False):
                    think = "A_NaziChase(); A_OelSummonCheck()"
                elif getattr(self, "cur_skull", False):
                    think = "A_OelSeekBody(); A_NaziChase()"
                elif getattr(self, "cur_mg42", False) and getattr(self, "cur_suit", False):
                    think = "A_NaziChase(); A_OelSeekMG42(); A_OelSeekSuit()"
                elif getattr(self, "cur_mg42", False):
                    think = "A_NaziChase(); A_OelSeekMG42()"
                elif getattr(self, "cur_suit", False):
                    think = "A_NaziChase(); A_OelSeekSuit()"
            acts = self.action(e, st.get("action", ""), refire_label)
            jumps = [a[1:] for a in acts if a.startswith("@")]
            acts = [a for a in acts if not a.startswith("@")]
            bright = " Bright" if st.get("fullbright") == "true" else ""
            t = st["tictime"]
            if t <= 0 and st.get("think") in ("T_DamageMut", "T_TableMutDamage"):
                # one wound per hit (OelDamageMut steps to the next state when shot)
                lines.append(f"\t\t\t{spr} {let} -1{bright};")
                continue
            if t <= 0:
                if think:
                    lines.append(f"\t\t\t{spr} {let} 1{bright} {{ {'; '.join(acts + [think])}; }}")
                    lines.append(f"\t\t\tGoto {lab};")
                else:
                    body = f" {{ {'; '.join(acts)}; }}" if acts else ";"
                    lines.append(f"\t\t\t{spr} {let} -1{bright}{body}")
                    lines.append("\t\t\tStop;")
                return
            tics = max(1, round(t / 2))
            if think:
                first = acts + [think]
                lines.append(f"\t\t\t{spr} {let} 1{bright} {{ {'; '.join(first)}; }}")
                if tics > 1:
                    body = f" {{ {think}; }}" if (";" in think or not think.startswith("A_")) else f" {think};"
                    lines.append(f"\t\t\t{spr} {let * (tics - 1)} 1{bright}{body}")
            else:
                if len(acts) == 1 and acts[0].startswith("@"):
                    body = f" {acts[0][1:]};"
                else:
                    body = f" {{ {'; '.join(a.lstrip('@') for a in acts)}; }}" if acts else ";"
                lines.append(f"\t\t\t{spr} {let} {tics}{bright}{body}")
            for j in jumps:
                lines.append(f"\t\t\t{spr} {let} 0 {j};")
            nxt = st["next"]
            if idx == len(names) - 1:
                if nxt in emitted:
                    lines.append(f"\t\t\tGoto {emitted[nxt]};")
                else:
                    lines.append("\t\t\tStop;")

    # enemies
    def enemy_roles(self, e, remap, frames, starts):
        def first_shape(state, rotated=None):
            for n in self.chain(state):
                st = self.states[n]
                if rotated is None or bool(st["rotate"]) == rotated:
                    i = self.shape(st["shapenum"], remap)
                    if i is not None:
                        return i, bool(st["rotate"])
            return None
        walk = []
        for n in self.chain(e.get("chaseState", "")):
            st = self.states[n]
            i = self.shape(st["shapenum"], remap)
            if i is not None and (i, bool(st["rotate"])) not in walk:
                walk.append((i, bool(st["rotate"])))
        stand = None
        for s in starts:
            stand = first_shape(s)
            if stand:
                break
        if not walk and stand:
            walk = [stand]
        if not walk:
            return False
        for k, letter in enumerate("ABCD"):
            frames.role(letter, *walk[k % len(walk)])
        frames.role("E", *(stand or walk[0]))
        pain_o = first_shape(e.get("painStateOdd", "")) or stand or walk[0]
        pain_e = first_shape(e.get("painStateEven", "")) or pain_o
        frames.role("F", *pain_o)
        frames.role("J", *pain_e)
        die = [self.shape(self.states[n]["shapenum"], remap) for n in self.chain(e["death"].get("dieState", ""))]
        die = [i for i in die if i is not None] or [walk[0][0]]
        for k, letter in enumerate("KLMN"):
            frames.role(letter, die[min(k, len(die) - 1)], False)
        return True

    def gen_villager(self, e):
        """en_villager's fields are its moods (Legacy.exe A_VillagerStart table): escape =
        slouch idle, burn = shrug idle, melee = stand, chase/gib/headshot = the unsure,
        answering and refusing responses, die = the grey villager."""
        frames = Frames(self.names)
        L = ["class OelEVillager : OelVillagerBase", "{", "\tStates", "\t{", "\t\tSpawn:", "\t\t\tTNT1 A 1;", "\t\t\tLoop;"]
        d = e["death"]
        em = {}
        for label, st in (("Idle0", e["escapeState"]), ("Idle1", d["burnState"]), ("Stand", e["meleeState"]),
                          ("Resp2", e["chaseState"]), ("Resp3", d["gibState"]), ("Resp4", d["headShotState"]),
                          ("Grey", d["dieState"])):
            self.emit_chain(L, e, frames, st, label, lambda i: i, em)
        L += ["\t}", "}", ""]
        self.out += L

    def gen_enemy(self, ename, starts, cls_for_start):
        e = self.enemies[ename]
        self.cur_melee, self.cur_summoner, self.cur_skull, self.cur_mg42, self.cur_suit = {}, False, False, False, False
        if ename == "en_villager":
            return self.gen_villager(e)
        remap = self.remapper(e)
        frames = Frames(self.names)
        hostile = bool(e.get("chaseState")) and self.enemy_roles(e, remap, frames, starts)
        base = f"OelE{ident(ename[3:])}"
        L = []
        shoot_snd = ""
        for root in (e.get("shootState"), e.get("meleeState")):
            for n in self.chain(root or ""):
                a = self.states[n].get("action", "")
                if a in self.SHOTS and self.SHOTS[a] and not shoot_snd:
                    shoot_snd = self.snd(self.SHOTS[a])
        d = e["death"]
        drops = [x["bonusDef"] for x in vec(d.get("dropItems", {})) if x.get("bonusDef") in self.bonuses]
        if hostile:
            L.append(f"class {base} : OelEnemy")
            L.append("{")
            L.append("\tDefault")
            L.append("\t{")
            L.append(f"\t\tHealth {max(1, e['health'])};")
            L.append(f"\t\tSpeed {round((e.get('chaseSpeed') or 0) / 512)};")
            if e.get("meleeState") and not e.get("shootState"):
                L.append("\t\tMeleeRange 64;")
            for prop, snd in (("SeeSound", e.get("alertSound")), ("DeathSound", d.get("screamSound"))):
                s = self.snd(snd)
                L.append(f'\t\t{prop} "{s}";')
            L.append(f'\t\tAttackSound "{shoot_snd}";')
            if drops:
                L.append(f'\t\tDropItem "OelBonus{ident(drops[0][3:])}";')
            L.append("\t\tClassicNazi.DeathTics 1;")
            rt = e.get("reactionTime") or {}
            if rt.get("baseTics"):
                L.append(f"\t\tReactionTime {max(1, rt['baseTics'])};")  # Legacy's quick reactors (officer, scientists)
            bp = e.get("bloodPuff") or {}
            if bp.get("state") in self.states:
                L.append(f'\t\tBloodType "{self.blood_class(bp, remap)}";')
            L.append(f"\t\tClassicBase.ScoreAmount {e.get('killpoints', 0)};")
            L.append(f'\t\tClassicBase.BaseSprite "{frames.bases[0]}";')
            if e.get("cannotOpenDoors") == "true":
                L.append("\t\t-CANUSEWALLS")
            L.append("\t}")
            feats = {f.get("type"): f for f in vec(e.get("features", {}))}
            res = (feats.get(0) or {}).get("resurrection") or {}
            summ = (feats.get(7) or {}).get("summoner") or {}
            debris = (feats.get(3) or {}).get("damageDebris") or {}
            self.cur_melee = (feats.get(6) or {}).get("melee") or {}
            self.cur_summoner = bool(summ)
            self.cur_skull = bool(res.get("enterBodyState"))
            self.cur_suit = e.get("reachedGoalThink") == "T_MechaSuitEnemyEnter"
            if self.cur_suit:
                L.append("\toverride bool EntersSuits() { return true; }")
            mg = e.get("mg42") or {}
            self.cur_mg42 = mg.get("canUse") == "true" and mg.get("waitState") in self.states
            if self.cur_mg42:
                L.append("\toverride bool UsesMG42() { return true; }")
            undead = res.get("undeadName") or ""
            if undead in self.enemies:
                L.append(f'\toverride String UndeadClass() {{ return "OelE{ident(undead[3:])}"; }}')
            if res.get("resurrectSound") and self.snd(res["resurrectSound"]):
                L.append(f'\toverride Sound ResurrectSound() {{ return "{self.snd(res["resurrectSound"])}"; }}')
            if summ:
                L.append(f"\toverride int SummonChance() {{ return {summ.get('summonChance', 0)}; }}")
                if self.snd(summ.get("summonSound")):
                    L.append(f'\toverride Sound SummonSound() {{ return "{self.snd(summ["summonSound"])}"; }}')
            if res.get("enterBodyState"):
                L.append("\toverride bool EntersBodies() { return true; }")
                if self.snd(res.get("enterBodySound")):
                    L.append(f'\toverride Sound EnterSound() {{ return "{self.snd(res["enterBodySound"])}"; }}')
            sur = ((e.get("surpriseAttack") or {}).get("spawnEnemyName")) or ""
            if sur in self.enemies and ename not in ("en_mechmut1", "en_mechmut2", "en_mechmut3", "en_mechmut4"):
                L.append(f'\toverride String SurpriseClass() {{ return "OelE{ident(sur[3:])}"; }}')
            if e.get("defenseChance") and e.get("defenseState") in self.states:
                L.append(f"\toverride int DefenseChance() {{ return {e['defenseChance']}; }}")
            becomes = self.TRANSFORMS.get(ename)
            if becomes:
                L.append(f'\toverride String HalfHealthBecomes() {{ return "OelE{ident(becomes[1][3:])}"; }}')
            if self.snd(d.get("burnScreamSound")):
                L.append(f'\toverride Sound BurnScream() {{ return "{self.snd(d["burnScreamSound"])}"; }}')
            boss = (feats.get(2) or {}).get("boss")
            music = (feats.get(9) or {}).get("music") or {}
            if boss is not None or music:
                conds = []
                if boss is not None:
                    maps = [m["num"] for m in vec(boss.get("musicMaps", {}))]
                    if maps:
                        conds.append(" || ".join(f"mapon == {m}" for m in maps))
                    elif boss.get("lastMusicMap", 0):
                        conds.append(f"mapon <= {boss['lastMusicMap']}")
                    else:
                        conds.append("true")
                if music:
                    conds.append(f"mapon == {music.get('mapNum', -1)}")
                L.append(f"\toverride bool PlaysMusic(int mapon) {{ return {' || '.join('(' + c + ')' for c in conds)}; }}")
                if music:
                    L.append(f"\toverride int MusicTrack(int mapon) {{ return mapon == {music.get('mapNum', -1)} ? {music.get('trackNum', 0)} : 0; }}")
                if boss is not None and boss.get("ownsMusic") == "true":
                    L.append("\toverride bool OwnsMusic() { return true; }")
            if 8 in feats:
                L.append("\toverride bool Guarded() { return true; }")
            if debris.get("projName") in self.projs:
                L.append(f'\toverride String DebrisProj() {{ return "OelProj{ident(debris["projName"])}"; }}')
                L.append(f"\toverride int DebrisHitpoints() {{ return {debris.get('hitpoints', 0)}; }}")
            L.append("\tStates")
            L.append("\t{")
            emitted = {}
            burrow = e.get("burrow") or {}
            water = (feats.get(1) or {}).get("waterMut") or {}
            mg = e.get("mg42") or {}
            if self.cur_mg42:
                mgchain = self.chain(mg.get("shootState") or "")
                mgref = next(("S_" + n for n in mgchain if self.states[n].get("action", "") in self.SHOTS), None)
                self.emit_chain(L, e, frames, mg["waitState"], "MG42Wait", remap, emitted)
                if mg.get("shootState") in self.states:
                    self.emit_chain(L, e, frames, mg["shootState"], "MG42Shoot", remap, emitted, mgref)
            if becomes and becomes[0] in self.states:
                # play the transformation frames, then the new enemy takes over
                L.append("\t\tTransform:")
                snd = self.snd(becomes[2])
                L.append(f'\t\t\tTNT1 A 0 A_StartSound("{snd}", CHAN_VOICE);' if snd else "\t\t\tTNT1 A 0;")
                c = becomes[0]
                for _ in range(8):
                    stt = self.states.get(c)
                    if not stt or stt["shapenum"].startswith("SPR_UBERSKEL"):
                        break
                    i = self.shape(stt["shapenum"], remap)
                    spr, let = frames.get(i, False) if i is not None else ("TNT1", "A")
                    L.append(f"\t\t\t{spr} {let} {max(1, round(stt['tictime'] / 2))};")
                    c = stt["next"]
                L.append(f'\t\t\tTNT1 A 0 A_OelBecome("OelE{ident(becomes[1][3:])}");')
                L.append("\t\t\tStop;")
            for label, st in (("Escape", e.get("escapeState")), ("Defense", e.get("defenseState"))):
                if st and st in self.states and ename != "en_villager":
                    self.emit_chain(L, e, frames, st, label, remap, emitted)
            for label, st in (("DigIn", burrow.get("digInState")), ("DigOut", burrow.get("digOutState")),
                              ("WaterRise", water.get("shootState")),
                              ("Resurrect", res.get("resurrectState")), ("Skin", res.get("skinState")),
                              ("Summon", summ.get("summonState")), ("EnterBody", res.get("enterBodyState"))):
                if st and st in self.states:
                    self.emit_chain(L, e, frames, st, label, remap, emitted)
            shoot_chain = self.chain(e.get("shootState") or "")
            refire = None
            for n in shoot_chain:
                a = self.states[n].get("action", "")
                if a in self.SHOTS or a in self.PROJ:
                    refire = "S_" + n
                    break
            if e.get("shootState"):
                self.emit_chain(L, e, frames, e["shootState"], "Missile", remap, emitted, refire)
            if e.get("meleeState"):
                mchain = self.chain(e["meleeState"])
                mref = next(("S_" + n for n in mchain if self.states[n].get("action", "") in self.MELEE), None)
                self.emit_chain(L, e, frames, e["meleeState"], "Melee", remap, emitted, mref)
            if d.get("dieState"):
                self.emit_chain(L, e, frames, d["dieState"], "Death", remap, emitted, deathdrop=True)
            if d.get("gibState"):
                self.emit_chain(L, e, frames, d["gibState"], "XDeath", remap, emitted, deathdrop=True)
            if d.get("burnState") in self.states:
                self.emit_chain(L, e, frames, d["burnState"], "Death.Fire", remap, emitted, deathdrop=True)
            if d.get("headShotState") in self.states:
                self.emit_chain(L, e, frames, d["headShotState"], "HeadShot", remap, emitted, deathdrop=True)
            # Legacy's own chase (its frames and tics; A_NaziChase decides when to attack)
            if e.get("chaseState"):
                self.emit_chain(L, e, frames, e["chaseState"], "See", remap, emitted)
            L.append("\t}")
            L.append("}")
            self.out += L + [""]
            # one subclass per start state that is not the TC's own stand/patrol
            for s in starts:
                cls = cls_for_start(ename, s)
                if cls == base:
                    continue
                sub = [f"class {cls} : {base}", "{", "\tStates", "\t{"]
                em = {}
                dig = (e.get("burrow") or {}).get("digOutState")
                if self.states.get(s, {}).get("think") in ("T_SkelBuried", "T_ZSSBuried") and dig in self.states:
                    # buried: unseen and untouchable until it sees you, then digs out (burrow digOutState)
                    sub += ["\t\tSpawn.Stand:",
                            "\t\t\tTNT1 A 1 { bSolid = false; bShootable = false; A_LookEx(0, 0, 0, 512, 0, \"DigOut\"); }",
                            "\t\t\tLoop;",
                            "\t\tDigOut:",
                            "\t\t\tTNT1 A 0 { bSolid = true; bShootable = true; }"]
                    self.emit_chain(sub, e, frames, dig, "DigOut.Anim", remap, em)
                else:
                    self.emit_chain(sub, e, frames, s, "Spawn.Stand", remap, em)
                sub += ["\t}", "}", ""]
                self.out += sub
            return
        # objects, animals, barrels: their own animation, no AI
        enterable = ename in ("en_mechasuit", "en_mechasuit2gempty")  # T_MechaSuit: suits you can climb into
        damagemut = any(self.states.get(n, {}).get("think") in ("T_DamageMut", "T_TableMutDamage")
                        for st0 in starts for n in self.chain(st0))
        self.cur_damagemut = damagemut
        L.append(f"class {base} : {'OelMechaSuitBase' if enterable else 'OelDamageMut' if damagemut else 'Actor'}")
        L.append("{")
        L.append("\tDefault")
        L.append("\t{")
        L.append("\t\tRadius 24;")
        L.append("\t\tHeight 64;")
        L.append("\t\t+SOLID")
        if e.get("health", 0) > 0:
            L.append("\t\t+SHOOTABLE")
            L.append("\t\t+NOBLOOD")
            L.append(f"\t\tHealth {e['health']};")
        s = self.snd(e.get("alertSound"))
        L.append(f'\t\tSeeSound "{s}";')
        s = self.snd(d.get("screamSound"))
        L.append(f'\t\tDeathSound "{s}";')
        if drops:
            L.append(f'\t\tDropItem "OelBonus{ident(drops[0][3:])}";')
        L.append("\t}")
        L.append("\t// stand-ins for ClassicBase's drop and scream, which these do not derive from")
        L.append("\tvoid A_DeathDrop() { A_NoBlocking(true); }")
        L.append("\tvoid A_DeathScream() { A_StartSound(DeathSound, CHAN_VOICE); }")
        L.append("\tStates")
        L.append("\t{")
        emitted = {}
        for k, st in enumerate(starts):
            self.emit_chain(L, e, frames, st, "Spawn" if k == 0 else "Start" + str(k), remap, emitted)
        if enterable:
            for label, st in (("OneArm", "s_mechasuitonearm"), ("NoArms", "s_mechasuitnoarms")):
                if st in self.states:
                    self.emit_chain(L, e, frames, st, label, remap, emitted)
        if d.get("dieState") and e.get("health", 0) > 0:
            self.emit_chain(L, e, frames, d["dieState"], "Death", remap, emitted, deathdrop=True)
        L.append("\t}")
        L.append("}")
        self.out += L + [""]

    # blood puffs (enemy bloodPuff: a state and a sound), one class per state and sound
    def blood_class(self, bp, remap):
        key = (bp["state"], bp.get("soundDef") or "")
        if not hasattr(self, "bloods"):
            self.bloods, self.blood_out = {}, []
        if key in self.bloods:
            return self.bloods[key]
        cls = f"OelBlood{ident(bp['state'][2:])}{len(self.bloods)}"
        self.bloods[key] = cls
        frames = Frames(self.names)
        snd = self.snd(bp.get("soundDef"))
        L = [f"class {cls} : Blood", "{", "\tDefault { +NOBLOCKMAP; +NOGRAVITY; +PUFFGETSOWNER; }"]
        if snd:
            L.append(f'\toverride void PostBeginPlay() {{ Super.PostBeginPlay(); A_StartSound("{snd}", CHAN_AUTO); }}')
        L += ["\tStates", "\t{"]
        self.emit_chain(L, None, frames, bp["state"], "Spawn", remap, {})
        L += ["\t}", "}", ""]
        self.blood_out += L
        return cls

    # projectiles
    # Editstate.wle damage types: 1 melee, 3 mutagen (infects), 5 fire, 7 rocket/explosive
    DAMAGETYPE = {1: "Melee", 3: "OelMutagen", 5: "Fire", 7: "Rocket"}

    def gen_proj(self, p):
        remap = self.remapper(p)
        frames = Frames(self.names)
        cls = f"OelProj{ident(p['name'])}"
        dmg = p.get("baseDamage", 0)
        parent = "OelSummonSkullBase" if p["name"] == "summonskull" else "OelProjectile"
        phys = {x["name"]: x for x in vec(self.d.get("projPhysSeq", {}))}.get(p.get("physName") or "")
        L = [f"class {cls} : {parent}", "{", "\tDefault", "\t{",
             f"\t\tSpeed {phys['speed']['max'] if phys else 16};",
             f"\t\tDamageFunction ({dmg} + (GameHandler.WolfRandom() >> 3));",
             f'\t\tDamageType "{self.DAMAGETYPE.get(p.get("damageType"), "Normal")}";']
        if p.get("hitsEnemies") != "true":
            L.append("\t\t+THRUSPECIES")
        s = self.snd(p.get("shootSound"))
        L.append(f'\t\tSeeSound "{s}";')
        s = self.snd(p.get("hitSound"))
        L.append(f'\t\tDeathSound "{s}";')
        if phys and phys["gravity"] > 0:
            # projPhysSeq: arcs, bounces and a fuse
            L += ["\t\t-NOGRAVITY", f"\t\tGravity {phys['gravity'] / 32:.3f};", "\t\t+BOUNCEONWALLS", "\t\t+BOUNCEONFLOORS",
                  "\t\t+BOUNCEONCEILINGS", "\t\t+ALLOWBOUNCEONACTORS", "\t\t+CANBOUNCEWATER",
                  f"\t\tBounceFactor {phys['bounceDamping']};", f"\t\tWallBounceFactor {phys['bounceDamping']};"]
            if phys.get("bounceLimit"):
                L.append(f"\t\tBounceCount {phys['bounceLimit'] + 1};")
            bs = self.snd(phys.get("bounceSound"))
            if bs:
                L.append(f'\t\tBounceSound "{bs}";')
        L.append("\t}")
        if phys:
            sp, pi, an = phys["speed"], phys["pitch"], phys["angleOffset"]
            fuse = round(phys.get("explodeTime", 0) * 35)
            L.append(f"\toverride void PostBeginPlay() {{ Super.PostBeginPlay(); Launch({sp['min']}, {sp['max']}, {pi['min']}, {pi['max']}, {an['min']}, {an['max']}, {fuse}, {'true' if phys['gravity'] > 0 else 'false'}); }}")
        explode = p.get("damageType") == 7 and phys and phys["gravity"] > 0
        L += ["\tvoid A_DeathDrop() {}", "\tvoid A_DeathScream() { A_StartSound(DeathSound, CHAN_VOICE); }",
              "\tStates", "\t{"]
        emitted = {}
        self.emit_chain(L, None, frames, p["startState"], "Spawn", remap, emitted)
        if p.get("explState"):
            if explode:
                L.append("\t\tDeath:")
                L.append(f"\t\t\tTNT1 A 0 A_Explode({max(dmg, 30)} + random(0, 31), 128);")
                L.append('\t\t\tTNT1 A 0 A_QuakeEx(2, 2, 0, 12, 0, 640, "", QF_SCALEDOWN);')
                self.emit_chain(L, None, frames, p["explState"], "Death.Anim", remap, emitted)
            else:
                self.emit_chain(L, None, frames, p["explState"], "Death", remap, emitted)
        L += ["\t}", "}", ""]
        self.out += L

    # bonuses and statics
    AMMO = {0: "WolfClip", 1: "OelRifleAmmo", 2: "OelRifleAmmo", 3: "WolfGas", 4: "OelBeltAmmo",
            5: "WolfRocketPickup", 6: "OelShells", 7: "OelFuel", 8: "OelAntidote"}
    WEAPON = {0: "OelSyringe", 3: "OelKar98k", 4: "OelSniper", 5: "OelMP40", 6: "OelStg44",
              7: "OelShotgun", 8: "OelFlamethrower", 9: "OelChaingun", 10: "OelPanzerschreck",
              11: "OelWireCutters"}

    def bonus_class(self, b, sprite):
        """(parent, defaults) for a bonus."""
        cls = f"OelBonus{ident(b['name'][3:])}"
        snd = self.snd(b.get("sound"))
        ammo = [(v["ammoType"], v["ammo"]) for k, v in b.items() if k.startswith("ammoBonus") and isinstance(v, dict) and v.get("ammo")]
        D = [f'Inventory.PickupSound "{snd}";', f'Inventory.PickupMessage "{b.get("message", "")}";']
        if b.get("medkits"):
            parent = "OelMedkitPickup"
            D.append(f"Inventory.Amount {b['medkits']};")
        elif b.get("increaseMedkitLimit") == "true":
            parent = "OelHealthBackpack"
            D.append(f"Inventory.Amount {b.get('healthPoints', 0)};")
            D.append("Inventory.MaxAmount 100;")
        elif b.get("giveBackpackAmmo") == "true":
            parent = "WolfBackpack"
        elif b["isKey"] == "true":
            parent = ("YellowKey", "BlueKey", "OelKeyBronze", "OelKeyTurquoise")[b["key"]]
            if b["key"] < 2:
                D.append(f'Species "{parent}";')
        elif b.get("weapon", -1) >= 0 and b["weapon"] in self.WEAPON:
            parent = self.WEAPON[b["weapon"]]
            if ammo and parent not in ("OelSyringe", "OelWireCutters"):
                D.append(f"Weapon.AmmoGive {ammo[0][1]};")
        elif ammo:
            parent = self.AMMO.get(ammo[0][0], "WolfClip")
            D.append(f"Inventory.Amount {ammo[0][1]};")
        elif b.get("lives"):
            parent = "Life"
        elif b.get("scorePoints") and not b.get("healthPoints"):
            parent = "Score"
            D.append(f"Inventory.Amount {b['scorePoints']};")
            D.append("+COUNTITEM")
        elif b.get("healthPoints"):
            parent = "Health"
            D.append(f"Inventory.Amount {b['healthPoints']};")
            D.append("Inventory.MaxAmount 100;")
        elif b.get("armorPoints"):
            parent = "OelArmor"
            D.append(f"Armor.SaveAmount {b['armorPoints']};")
        else:
            parent = "OelToken"
        return cls, parent, D

    def gen_bonuses(self):
        first_sprite = {}
        for s in self.stats:
            if s.get("bonus") and s["bonus"] not in first_sprite:
                first_sprite[s["bonus"]] = s["picnum"]
        for b in self.bonuses.values():
            cls, parent, D = self.bonus_class(b, None)
            pic = first_sprite.get(b["name"])
            i = self.shape(pic) if pic else None
            L = [f"class {cls} : {parent}", "{", "\tDefault", "\t{"] + [f"\t\t{x}" for x in D] + ["\t}"]
            if i is not None:
                base, let = self.names.any(i, False)
                L += ["\tStates", "\t{", "\t\tSpawn:", f"\t\t\t{base} {let} -1;", "\t\t\tStop;", "\t}"]
            L += ["}", ""]
            self.out += L

    def gen_static(self, s):
        extra = []
        used_state = []
        cls = f"OelStat{s['actor']}"
        for a in vec(self.d.get("ambients", {})):
            if a.get("type") == 4 and s["actor"] in [x["actor"] for x in vec(a.get("actors", {}))] and self.snd(a["soundDef"]):
                extra.append(f'\toverride void PostBeginPlay() {{ Super.PostBeginPlay(); OelAmbientSource.Attach(self, "{self.snd(a["soundDef"])}"); }}')
        i = self.shape(s["picnum"])
        frames = s.get("animframes", 0) or 1
        bright = " Bright" if s.get("specialFlags", 0) & 256 else ""
        flags = s.get("specialFlags", 0)
        b = self.bonuses.get(s.get("bonus") or "")
        if b and b.get("usePickup") == "true":
            # used, not picked up (tome pedestals): points and the bonus's log page
            parent, D = "OelLogPedestal", []
            extra = [f'\toverride void BeginPlay() {{ Super.BeginPlay(); logname = "{b.get("logChoice", "")}"; points = {b.get("scorePoints", 0)}; }}']
        elif b:
            parent = f"OelBonus{ident(s['bonus'][3:])}"
            D = []
            # GetBonus: usedSprite leaves the picture's B frame (an empty plate, an opened kit)
            used = (b.get("usedSpriteDef") or s["picnum"] + "B") if b.get("usedSprite") == "true" else None
            ui = self.shape(used) if used else None
            if ui is not None:
                ub, ul = self.names.any(ui, False)
                extra = ["\toverride bool TryPickup(in out Actor toucher)",
                         "\t{",
                         "\t\tVector3 at = pos;",
                         "\t\tbool got = Super.TryPickup(toucher);",
                         "\t\tif (got) { let u = Spawn(\"OelUsedStatic\", at); if (u) { u.SetState(FindState(\"Used\")); } }",
                         "\t\treturn got;",
                         "\t}"]
                used_state = [f"\t\tUsed:", f"\t\t\t{ub} {ul} -1;", "\t\t\tStop;"]
        elif s["type"] == 2:
            parent, D = "OelMountedGun", []  # Legacy: type 2 statics are mounted weapons (Cmd_Use)
        elif flags & 0x200:
            # FL_DIR_*_MID: a flat sprite across the middle of the tile, east-west (HORIZ) or
            # north-south (VERT, 0x800)
            parent = "Actor"
            D = ["+WALLSPRITE", "+NOGRAVITY"] + (["Radius 32;", "Height 64;", "+SOLID"] if s["type"] in (1, 2) else ["+NOINTERACTION"])
            ang = 0 if flags & 0x800 else 90
            extra = [f"\toverride void PostBeginPlay() {{ Super.PostBeginPlay(); angle = {ang}; }}"]
        elif flags & 256:
            parent, D = ("OelFloorLight" if s["type"] in (1, 2) else "OelCeilingLight"), []
        elif s["type"] in (1, 2):
            parent, D = "Actor", ["Radius 24;", "Height 64;", "+SOLID"]
        else:
            parent, D = "Actor", ["+NOINTERACTION"]
        L = [f"class {cls} : {parent} // {s['name']}", "{"]
        if D:
            L += ["\tDefault", "\t{"] + [f"\t\t{x}" for x in D] + ["\t}"]
        L += extra
        if i is not None:
            L += ["\tStates", "\t{", "\t\tSpawn:"]
            if frames > 1:
                for k in range(frames):
                    base, let = self.names.any(i + k, False)
                    L.append(f"\t\t\t{base} {let} 5{bright};")
                L.append("\t\t\tLoop;")
            else:
                base, let = self.names.any(i, False)
                L += [f"\t\t\t{base} {let} -1{bright};", "\t\t\tStop;"]
            L += used_state
            L.append("\t}")
        L += ["}", ""]
        self.out += L
        return cls

    # player weapons
    # Legacy.exe weapon table (.data 0x4942f0, 164 bytes per weapon: ammo type first; the
    # word before each entry is the magazine size) and frame table (.data 0x494c80, per
    # weapon an attack and a reload sequence of 15 (tics, action, frame) bytes; frame 0 is
    # READY, then the ATK frames, then the RELOAD frames). Actions: 1 fire, 2 knife, 3/5
    # fire again while held, 6 last shot, 8 reload, 9 load one shell, -1/-4 end.
    WEAPONS = [
        # class, weapon index, sprite stem, parent, slot, ammo class, shot, attack sound
        ("OelSyringeGun", 0, "INJECTION_", "OelSyringeBase", 1, "OelAntidote", "A_OelInject()", ""),
        ("OelKnife", 1, "KNIFE", "WolfKnife", 1, "", "", "ATKKNIFESND"),
        ("OelPistol", 2, "PISTOL", "WolfPistol", 2, "WolfClip", "A_OelBullets(1.0, 1, 2)", "ATKPISTOLSND"),
        ("OelKar98k", 3, "KAR98K", "WolfPistol", 3, "OelRifleAmmo", "A_OelBullets(0.3, 1, 5)", "ATKKAR98SND"),
        ("OelSniper", 4, "SNIPER", "WolfPistol", 3, "OelRifleAmmo", "A_OelBullets(0.0, 1, 8)", "ATKSNIPERSND"),
        ("OelMP40", 5, "MP40", "WolfMachineGun", 4, "WolfClip", "A_OelBullets(1.5, 1, 2)", "ATKMP40SND"),
        ("OelStg44", 6, "STG44", "WolfMachineGun", 4, "OelRifleAmmo", "A_OelBullets(1.2, 1, 3)", "ATKSTG44SND"),
        ("OelShotgun", 7, "SHOTGUN", "WolfPistol", 5, "OelShells", "A_OelBullets(6.0, 7, 1)", "ATKSHOTGUNSND"),
        ("OelFlamethrower", 8, "FLAMETHROWER", "WolfFlameThrower", 6, "WolfGas", 'A_FireProjectile("OelProjBjfire", 0, 1, 0, -8)', ""),
        ("OelChaingun", 9, "CHAINGUN", "WolfChaingun", 7, "OelBeltAmmo", "A_FireGun(4.0)", "ATKCHAINGUNSND"),
        ("OelPanzerschreck", 10, "PANZERSCHRECK", "WolfRocketLauncher", 8, "WolfRocketPickup", 'A_FireProjectile("OelProjBjrocket", 0, 1, 0, -8)', ""),
        ("OelWireCutters", 11, "WIRECUTTER", "OelWireCutterBase", 1, "", "A_OelCutWire()", ""),
        ("OelMG42Mounted", 12, "MOUNTEDMG42", "OelWeapon", 0, "", "A_OelBullets(2.5, 1, 2)", "ATKMG42SND"),
        ("OelMechaGuns", 13, "MECHAGUNS_", "OelMechaGunsBase", 0, "OelFuel", "A_OelBullets(3.0, 2, 2)", "ATKMECHASND"),
    ]

    def exe_tables(self):
        import struct
        exe = (WLE.parent / "Legacy.exe").read_bytes()
        off = lambda va: va - 0x484000 + 0x82800
        mags = {w: struct.unpack_from("<H", exe, off(0x4942ee) + w * 164)[0] for w in range(14)}
        seqs = {}
        for w in range(14):
            for r in (0, 1):
                fr = [struct.unpack_from("bbb", exe, off(0x494c80) + w * 90 + r * 45 + f * 3) for f in range(15)]
                seqs[(w, r)] = fr
        return mags, seqs

    def gen_weapons(self):
        mags, seqs = self.exe_tables()
        hud = {}
        self.out += [
            "// Legacy's weapons keep a magazine: shots come out of it, reloading (the Reload key,",
            "// or firing empty) moves rounds from the carried ammo. Damage is Wolf3D-style: the",
            "// given number of WolfRandom rolls of 0-63 per bullet, divided by 4 (a base of 1-2",
            "// rolls matches the stock pistol and machine gun).",
            "class OelWeapon : ClassicWeapon",
            "{",
            "\tint loaded;",
            "\tvirtual clearscope int Magazine() { return 0; }",
            "\toverride void AttachToOwner(Actor other)",
            "\t{",
            "\t\tSuper.AttachToOwner(other);",
            "\t\tloaded = Magazine(); // Legacy.exe GiveWeapon: a new weapon comes loaded",
            "\t\tif (self is \"OelChaingun\") { let st = OelPlayerState.Get(other); if (st) { st.grin = level.maptime + 70; } } // DrawFace: grin while GETGATLINGSND plays",
            "\t}",
            "\taction void A_OelBullets(double spread, int count, int rolls)",
            "\t{",
            "\t\tif (invoker.Magazine() > 0) { invoker.loaded = max(0, invoker.loaded - 1); }",
            "\t\tA_StartSound(invoker.AttackSound, CHAN_WEAPON);",
            "\t\tfor (int i = 0; i < count; i++)",
            "\t\t{",
            "\t\t\tint dmg = 0;",
            "\t\t\tfor (int r = 0; r < rolls; r++) { dmg += GameHandler.WolfRandom() >> 2; }",
            "\t\t\tA_FireBullets(spread, spread / 2, -1, max(1, dmg), \"OelPuff\", FBF_NORANDOM);",
            "\t\t}",
            "\t\tif (player && !(player.cheats & CF_NOTARGET)) { A_AlertMonsters(); }",
            "\t}",
            "\t// Legacy.exe Cmd_AltFire on the sniper rifle: the scope (zoomed view, scope picture)",
            "\tbool scoped;",
            "\t// Alt-fire (the scope, both barrels) acts once a press, as Cmd_AltFire does on the key",
            "\t// going down: held over from the last tic, it goes back to Ready until released",
            "\taction state A_OelAltPressed()",
            "\t{",
            "\t\tif (player && (player.oldbuttons & BT_ALTATTACK)) { return ResolveState(\"Ready\"); }",
            "\t\treturn null;",
            "\t}",
            "\taction void A_OelToggleScope()",
            "\t{",
            "\t\tinvoker.scoped = !invoker.scoped;",
            "\t\tA_ZoomFactor(invoker.scoped ? 3.0 : 1.0, ZOOM_INSTANT);",
            "\t}",
            "\toverride void DetachFromOwner() { scoped = false; Super.DetachFromOwner(); }",
            "\t// firing empty reloads when there is ammo to load, else just clicks back",
            "\taction state A_OelLoadedCheck()",
            "\t{",
            "\t\tif (invoker.Magazine() <= 0 || invoker.loaded > 0) { return null; }",
            "\t\tif (invoker.Ammo1 && invoker.Ammo1.Amount > 0) { return ResolveState(\"Reload\"); }",
            "\t\treturn ResolveState(\"Ready\");",
            "\t}",
            "\taction state A_OelCanReload()",
            "\t{",
            "\t\tif (invoker.loaded >= invoker.Magazine() || !invoker.Ammo1 || invoker.Ammo1.Amount <= 0) { return ResolveState(\"Ready\"); }",
            "\t\treturn null;",
            "\t}",
            "\taction void A_OelReload(bool oneshell = false)",
            "\t{",
            "\t\tif (!invoker.Ammo1) { return; }",
            "\t\tint n = min(oneshell ? 1 : invoker.Magazine() - invoker.loaded, invoker.Ammo1.Amount);",
            "\t\tif (n <= 0) { return; }",
            "\t\tinvoker.loaded += n;",
            "\t\tinvoker.Ammo1.Amount -= n;",
            "\t}",
            "\t// Legacy.exe WeaponVillageFriendly: on village maps (feature flag 0x40) only the",
            "\t// wirecutters (weapon table byte 7) can be raised and used",
            "\tstatic bool VillageMap()",
            "\t{",
            "\t\tParsedMap pm = RaycastTcGame.CurrentMap();",
            "\t\tlet fd = pm ? RaycastFlatData(pm.extdata) : null;",
            "\t\treturn fd && (fd.features & 0x40);",
            "\t}",
            "\taction void A_OelReady(int flags)",
            "\t{",
            "\t\tbool held = VillageMap() && !(invoker is \"OelWireCutters\");",
            "\t\tlet psp = player ? player.GetPSprite(PSP_WEAPON) : null;",
            "\t\tif (psp) { psp.alpha = held ? 0.0 : 1.0; }",
            "\t\tA_WeaponReady(held ? (flags | WRF_NOFIRE) & ~WRF_ALLOWRELOAD : flags);",
            "\t}",
            "\taction state A_OelRefire(StateLabel to)",
            "\t{",
            "\t\tif (!player || !(player.cmd.buttons & BT_ATTACK)) { return null; }",
            "\t\tif (invoker.Magazine() > 0 ? invoker.loaded <= 0 : !invoker.CheckAmmo(PrimaryFire, false)) { return null; }",
            "\t\treturn ResolveState(to);",
            "\t}",
            "\t// Legacy.exe WeaponAnimation action 3: with the trigger held the shot repeats from",
            "\t// step 0, counted; past 10 repeats the run goes on (2 steps on) into the sustained,",
            "\t// climbing shots. The count starts again when the attack ends (action -1).",
            "\tint holdcount;",
            "\taction state A_OelHold(StateLabel again, StateLabel sustained)",
            "\t{",
            "\t\tif (invoker.holdcount > 10) { invoker.holdcount = 0; return ResolveState(sustained); }",
            "\t\tif (!player || !(player.cmd.buttons & BT_ATTACK)) { return null; }",
            "\t\tif (invoker.Magazine() > 0 ? invoker.loaded <= 0 : !invoker.CheckAmmo(PrimaryFire, false)) { return null; }",
            "\t\tinvoker.holdcount++;",
            "\t\treturn ResolveState(again);",
            "\t}",
            "}",
            "",
        ]
        for cls, w, stem, parent, slot, ammo, shot, snd in self.WEAPONS:
            ready = self.sidx.get(f"SPR_{stem}READY", self.sidx.get(f"SPR_{stem}ATK1"))  # wirecutters: no READY frame
            if stem == "INJECTION_":  # the syringe: arm out, sleeve up, needle in, blood
                ready = self.sidx.get("SPR_INJECTION_ARM_OUT")
            if ready is None:
                continue
            frames = [("READY", ready)]
            if stem == "INJECTION_":
                frames += [(n, self.sidx[f"SPR_INJECTION_{n}"]) for n in ("SLEEVE1", "SLEEVE2", "WAITING", "NEEDLE1", "NEEDLE2", "NEEDLE3", "BLOOD")]
            for kind in ("ATK", "SHOOT", "RELOAD"):
                k = 1
                while f"SPR_{stem}{kind}{k}" in self.sidx:
                    frames.append((f"{kind}{k}", self.sidx[f"SPR_{stem}{kind}{k}"]))
                    k += 1
            scope_letter = None
            if f"SPR_{stem}SCOPE" in self.sidx:
                frames.append(("SCOPE", self.sidx[f"SPR_{stem}SCOPE"]))
                scope_letter = chr(64 + len(frames))
            base = self.names.newbase()
            hud[base] = True
            for j, (_, i) in enumerate(frames):
                self.names.put(base, chr(65 + j), i, False)
            if stem == "MECHAGUNS_":
                # damaged guns (one arm / no arms): READY + SHOOT1-3 again on E-H and I-L
                for d, first in (("D1", 4), ("D2", 8)):
                    for j, n in enumerate(("READY", "SHOOT1", "SHOOT2", "SHOOT3")):
                        i = self.sidx.get(f"SPR_MECHAGUNS_{d}{n}")
                        if i is not None:
                            self.names.put(base, chr(65 + first + j), i, False)
            mag = mags.get(w, 0)
            s = self.snd(snd)
            # mixins: the TC parent keeps icon, pickup and slot behaviour; magazines come from OelWeapon
            L = [f"class {cls} : {parent if parent.startswith('Oel') else 'OelWeapon'}", "{", "\tDefault", "\t{",
                 f"\t\tWeapon.SlotNumber {slot};",
                 f'\t\tAttackSound "{s}";',
                 f'\t\tTag "{"Syringe" if stem == "INJECTION_" else stem.title()}";']
            if ammo:
                L.append(f'\t\tWeapon.AmmoType "{ammo}";')
                L.append(f"\t\tWeapon.AmmoUse {0 if mag else 1};")
                L.append("\t\tWeapon.AmmoGive 0;")
                if mag:
                    L.append("\t\t+WEAPON.AMMO_OPTIONAL")
            else:
                L.append("\t\tWeapon.AmmoUse 0;")
            L += ["\t}", f"\toverride int Magazine() {{ return {mag}; }}", "\tStates", "\t{",
                  "\t\tSpawn:", f"\t\t\t{base} A -1;", "\t\t\tStop;",
                  "\t\tSelect:", f"\t\t\t{base} A 1 A_Raise(12);", "\t\t\tLoop;",
                  "\t\tDeselect:", f"\t\t\t{base} A 0 {{ if (invoker.scoped) {{ invoker.scoped = false; A_ZoomFactor(1.0, ZOOM_INSTANT); }} }}",
                  "\t\tDeselectLoop:", f"\t\t\t{base} A 1 A_Lower(12);", "\t\t\tLoop;",
                  "\t\tReady:"]
            if scope_letter:
                L += [f'\t\t\t{base} A 0 A_JumpIf(invoker.scoped, "ReadyScoped");']
            L += [f"\t\t\t{base} A 1 " + ("A_OelMechaReady();" if stem == "MECHAGUNS_" else f"A_OelReady({'WRF_ALLOWRELOAD' if mag else '0'});"), "\t\t\tLoop;"]
            if scope_letter:
                L += ["\t\tReadyScoped:", f"\t\t\t{base} {scope_letter} 1 A_OelReady({'WRF_ALLOWRELOAD' if mag else '0'});",
                      f'\t\t\t{base} {scope_letter} 0 A_JumpIf(!invoker.scoped, "Ready");', "\t\t\tLoop;"]

            # Legacy.exe Cmd_Fire / Cmd_AltFire / GunAttack: a weapon's attack sequence has
            # entry points (step 0; the shotgun's second barrel at step 4 and both barrels at
            # step 8; the scoped sniper at step 3); action -1/-4 ends a run, 3 carries on into
            # sustained fire at step 4 while the trigger is held, 21-24 are sustained shots
            # whose spread grows (5 per step), 7 fires both barrels.
            def emit(seq, label, reload):
                last = max([n for n, x in enumerate(seq) if x != (0, 0, 0)] or [0])
                out = [f"\t\t{label}:"]
                if label == "Fire":
                    out.append(f"\t\t\t{base} A 0 A_OelLoadedCheck();")
                    if w == 7:
                        out.append(f'\t\t\t{base} A 0 A_JumpIf(invoker.loaded == 1, "Fire4");')
                    if w == 4:
                        out.append(f'\t\t\t{base} A 0 A_JumpIf(invoker.scoped, "Fire3");')
                else:
                    out.append(f"\t\t\t{base} A 0 A_OelCanReload();")
                firestep = None
                sustain = any(21 <= x[1] <= 24 for x in seq)
                for n, (t, act, fr) in enumerate(seq[:last + 1]):
                    if fr < 0 or fr >= len(frames):
                        fr = 0
                    letter = chr(65 + fr)
                    if w == 4 and label == "Fire" and 3 <= n <= 5 and scope_letter:
                        letter = scope_letter  # scoped shots: the scope stays up
                    tics = max(1, round(t / 2))
                    fs = self.snd(f"SPR{stem}{frames[fr][0]}SND")
                    calls = [f'A_StartSound("{fs}", CHAN_AUTO)'] if fs else []
                    lab = f"{label}{n}"
                    bright = False
                    if act in (1, 5, 6) and shot:
                        calls.append(shot)
                        bright = stem != "INJECTION_"
                        if w in (6, 7):  # GunAttack: the StG44 and the shotgun kick (Tremor_WeaponStart)
                            calls.append('A_QuakeEx(1, 1, 0, 4, 0, 64, "", QF_SCALEDOWN)')
                        if firestep is None:
                            firestep = lab
                    elif act == 7 and shot:
                        calls += [shot, shot, 'A_QuakeEx(2, 2, 0, 6, 0, 64, "", QF_SCALEDOWN)']
                        bright = True
                    elif 21 <= act <= 24 and shot:
                        calls.append(shot.replace("A_OelBullets(", f"A_OelBullets({act - 20} * 0.75 + ", 1))
                        bright = True
                    elif act == 2:
                        ks = s or self.snd("SPRKNIFEATK2SND")
                        calls.append(f'A_WolfPunch(GameHandler.WolfRandom() >> 4, true, CPF_NOTURN, "WolfPuff", 64, meleesound: "{ks}", misssound: "{ks}")')
                    elif act == 8:
                        calls.append("A_OelReload()")
                    elif act == 9:
                        calls.append("A_OelReload(true)")
                    body = f" {{ {'; '.join(calls)}; }}" if calls else ";"
                    out.append(f"\t\t{lab}:")
                    out.append(f"\t\t\t{base} {letter} {tics}{' Bright' if bright else ''}{body}")
                    if act == 3 and sustain:
                        out.append(f'\t\t\t{base} {letter} 0 A_OelHold("{label}0", "{label}{n + 2}");')
                    elif act in (3, 5) and firestep:
                        out.append(f'\t\t\t{base} {letter} 0 A_OelRefire("{firestep}");')
                    if act in (-1, -4) and sustain:
                        out.append(f"\t\t\t{base} {letter} 0 {{ invoker.holdcount = 0; }}")
                    if act in (-1, -4) and n < last:
                        if label == "Fire":
                            out.append(f"\t\t\t{base} A 0 A_ReFire();")
                        out.append("\t\t\tGoto Ready;")
                if label == "Fire":
                    out.append(f"\t\t\t{base} A 0 A_ReFire();")
                out.append("\t\t\tGoto Ready;")
                return out

            L += emit(seqs[(w, 0)], "Fire", False)
            if w == 7:  # Cmd_AltFire: both barrels when loaded, else the one left
                L += ["\t\tAltFire:", f"\t\t\t{base} A 0 A_OelAltPressed();", f"\t\t\t{base} A 0 A_OelLoadedCheck();",
                      f'\t\t\t{base} A 0 A_JumpIf(invoker.loaded >= 2, "Fire8");', "\t\t\tGoto Fire4;"]
            if w == 4:  # Cmd_AltFire: the scope, up or down
                L += ["\t\tAltFire:", f"\t\t\t{base} A 0 A_OelAltPressed();", f"\t\t\t{base} A 0 A_OelToggleScope();", "\t\t\tGoto Ready;"]
            if mag:
                L += emit(seqs[(w, 1)], "Reload", True)
            L += ["\t}", "}", ""]
            self.out += L
        self.hud_bases = set(hud)

    # tile codes
    def tilecodes(self, codes):
        L = ["\t1", "\t{"]
        for code in sorted(codes):
            L.append(f"\t\t{code} = {codes[code]};")
        L.append("\t}")
        return L


SOUNDDIR = None
WLE = None


def main():
    global SOUNDDIR, WLE
    wle_path = Path(sys.argv[1])
    WLE = wle_path
    SOUNDDIR = wle_path.parent / "Sounds"
    g = Gen(parse_wle(wle_path))
    g.out = ["// Operation Eisenfaust: Legacy - generated by tools/oelgen.py from the game's own",
             "// Legacy/Editstate.wle. Do not edit by hand; change the generator and run it again.",
             ""]
    # support classes
    g.out += [
        "class OelRifleAmmo : Ammo { Default { Inventory.Amount 5; Inventory.MaxAmount 99; Ammo.BackpackAmount 5; Ammo.BackpackMaxAmount 99; +INVENTORY.IGNORESKILL } }",
        "class OelBeltAmmo : Ammo { Default { Inventory.Amount 80; Inventory.MaxAmount 300; Ammo.BackpackAmount 40; Ammo.BackpackMaxAmount 300; +INVENTORY.IGNORESKILL } }",
        "class OelShells : Ammo { Default { Inventory.Amount 6; Inventory.MaxAmount 50; Ammo.BackpackAmount 6; Ammo.BackpackMaxAmount 50; +INVENTORY.IGNORESKILL } }",
        "class OelFuel : Ammo { Default { Inventory.Amount 100; Inventory.MaxAmount 300; +INVENTORY.IGNORESKILL } }",
        "class OelAntidote : Ammo { Default { Inventory.Amount 1; Inventory.MaxAmount 9; +INVENTORY.IGNORESKILL } }",
        "class OelArmor : BasicArmorBonus { Default { Armor.SavePercent 50; Armor.MaxSaveAmount 200; } }",
        "class OelToken : Inventory { Default { Inventory.MaxAmount 99; +INVENTORY.UNDROPPABLE } }",
        'class OelKeyBronze : YellowKey { Default { Species "OelKeyBronze"; } }',
        'class OelKeyTurquoise : BlueKey { Default { Species "OelKeyTurquoise"; } }',
        "class OelSyringe : OelToken { override bool TryPickup(in out Actor toucher) { if (toucher) { toucher.A_GiveInventory(\"OelSyringeGun\"); } return Super.TryPickup(toucher); } }",
        "// Portable medkits (Legacy.exe GetBonus/CheckKeys): carried up to a limit of 5, each",
        "// health backpack raises it by 1 up to 10; the Use Medkit key heals 25 below 100 health.",
        "class OelMedkit : Inventory { Default { Inventory.MaxAmount 10; +INVENTORY.UNDROPPABLE; +INVENTORY.UNTOSSABLE } }",
        "class OelMedkitLimit : Inventory { Default { Inventory.MaxAmount 5; +INVENTORY.UNDROPPABLE; +INVENTORY.UNTOSSABLE } }",
        "class OelMedkitPickup : Inventory",
        "{",
        "\tstatic int Limit(Actor mo) { return 5 + mo.CountInv(\"OelMedkitLimit\"); }",
        "\toverride bool TryPickup(in out Actor toucher)",
        "\t{",
        "\t\tif (!toucher || toucher.CountInv(\"OelMedkit\") >= Limit(toucher)) { return false; }",
        "\t\ttoucher.GiveInventory(\"OelMedkit\", min(Amount, Limit(toucher) - toucher.CountInv(\"OelMedkit\")));",
        "\t\tGoAwayAndDie();",
        "\t\treturn true;",
        "\t}",
        "}",
        "class OelHealthBackpack : Health",
        "{",
        "\toverride bool TryPickup(in out Actor toucher)",
        "\t{",
        "\t\tif (toucher) { toucher.GiveInventory(\"OelMedkitLimit\", 1); }",
        "\t\tSuper.TryPickup(toucher);",
        "\t\treturn true; // taken even at full health, for the limit",
        "\t}",
        "}",
        "// Legacy's light-giving statics (statInfo specialFlags 0x100): ceiling lamps and floor fires",
        "class OelCeilingLight : Actor { Default { +NOINTERACTION; } }",
        "class OelFloorLight : Actor { Default { Radius 24; Height 64; +SOLID; } }",
        "",
    ]
    g.gen_weapons()
    g.gen_bonuses()
    codes = OrderedDict()
    # statics
    for s in g.stats:
        if s.get("actor") is None:
            continue
        cls = g.gen_static(s)
        codes[s["actor"]] = f'"{cls}"'
    # enemies: one class per enemy, a subclass per extra start state
    by_enemy = OrderedDict()
    for sp in g.spawns:
        if sp["enemyName"] in g.enemies:
            by_enemy.setdefault(sp["enemyName"], []).append(sp)
    std_start = {}

    def cls_for_start(ename, start):
        e = g.enemies[ename]
        base = f"OelE{ident(ename[3:])}"
        if not e.get("chaseState") or ename == "en_villager":
            return base
        st = g.states.get(start, {})
        if st.get("think") in ("T_Stand", "T_Path"):
            return base
        return f"{base}{ident(start[2:])}"

    for ename, sps in by_enemy.items():
        starts = list(OrderedDict.fromkeys(sp["startState"] for sp in sps))
        g.gen_enemy(ename, starts, cls_for_start)
        for sp in sps:
            cls = cls_for_start(ename, sp["startState"])
            angle = (0, 90, 180, 270)[sp["dir"] % 4] if isinstance(sp["dir"], int) else 0
            patrol = 1 if sp["patrol"] == "true" else 0
            codes[sp["actor"]] = f'"{cls}", 1, {angle}, {patrol}'
    # enemies only reached through others (the suit a mech mutant leaves, undead types)
    referenced = set()
    for ename in list(by_enemy):
        e = g.enemies[ename]
        referenced.add(((e.get("surpriseAttack") or {}).get("spawnEnemyName")) or "")
        for f in vec(e.get("features", {})):
            referenced.add(((f.get("resurrection") or {}).get("undeadName")) or "")
    for ename in sorted(r for r in referenced if r in g.enemies and r not in by_enemy):
        e = g.enemies[ename]
        start = e.get("chaseState") or e["death"].get("dieState")
        if start in g.states:
            g.gen_enemy(ename, [start], lambda n, st: f"OelE{ident(n[3:])}")
    for p in g.projs.values():
        if p.get("startState") in g.states:
            g.gen_proj(p)
    g.out += getattr(g, "blood_out", [])
    # bullet puffs: the ricochet sound of the wall's material (wallAttrs, by wall tile)
    rics = {r["name"]: r for r in vec(g.d.get("ricochets", {}))}
    walls = vec(g.d.get("wallAttrs", {}))
    mats = [g.snd(rics.get(w.get("ricochetName"), {}).get("soundDef")) or g.snd("RICOCHETSND") for w in walls]
    g.out += ["// Legacy.exe SpawnRicochet: a bullet hitting a wall plays the ricochet of the wall's",
              "// material (Editstate.wle wallAttrs per wall tile: wood, rock, metal, tin, tiles...)",
              "class OelPuff : WolfPuff",
              "{",
              "\tstatic const String wallsound[] = { " + ", ".join(f'"{m}"' for m in mats) + " };",
              "\toverride void PostBeginPlay()",
              "\t{",
              "\t\tSuper.PostBeginPlay();",
              "\t\tif (tracer) { return; } // hit an actor: its blood puff plays",
              "\t\tfor (int d = 0; d < 4; d++)",
              "\t\t{",
              "\t\t\tVector2 at = pos.xy + (d == 0 ? (2, 0) : d == 1 ? (-2, 0) : d == 2 ? (0, 2) : (0, -2));",
              "\t\t\tint t; TileInfo tile;",
              "\t\t\t[t, tile] = MapHandler.TileAt(at);",
              "\t\t\tif (t >= 1 && t < 90 && t < wallsound.Size()) { A_StartSound(wallsound[t], CHAN_AUTO, 0, 0.8); return; }",
              "\t\t}",
              f'\t\tA_StartSound("{g.snd("RICOCHETSND")}", CHAN_AUTO, 0, 0.8);',
              "\t}",
              "}", ""]
    # ambients: placed emitters (type 0 and 4 with an actor code), and the footstep table
    for a in g.ambients:
        snd = g.snd(a["soundDef"])
        if not snd or a["actor"] < 0 or a["actor"] >= 1000:
            continue
        cls = f"OelAmbient{a['actor']}"
        loop = "true" if a.get("looped") == "true" else "false"
        lo, hi = round(a.get("minTimePeriod", 0) * 35 / 1000), round(a.get("maxTimePeriod", 0) * 35 / 1000)
        g.out += [f"class {cls} : Actor", "{", "\tDefault { +NOINTERACTION; +NOBLOCKMAP; RenderStyle \"None\"; }",
                  f'\toverride void PostBeginPlay() {{ Super.PostBeginPlay(); OelAmbientSource.Attach(self, "{snd}", {loop}, {lo}, {hi}); }}',
                  "\tStates { Spawn: TNT1 A -1; Stop; }", "}", ""]
        codes[a["actor"]] = f'"{cls}"'
    steps = []
    for f in vec(g.d.get("footSteps", {})):
        snd = g.snd(f.get("soundDef"))
        for t in vec(f.get("floorTiles", {})):
            if snd and t["floorTile"] not in [x[0] for x in steps]:
                steps.append((t["floorTile"], snd))
    default = dict(steps).get(0, "")
    g.out += ["class OelFootsteps play", "{", "\tstatic Sound ForFlat(int flat)", "\t{", "\t\tswitch (flat)", "\t\t{"]
    g.out += [f'\t\t\tcase {t}: return "{snd}";' for t, snd in steps if t]
    g.out += [f'\t\t\tdefault: return "{default}";', "\t\t}", "\t}", "}", ""]
    # wall patches: Legacy draws wall page (firstPatchTile + code - firstWallPatchActor) * 2
    # (+1 on east/west faces) over the wall at the code's tile, colour 255 showing the wall
    # (SetupGameLevel, ED_ActorToWallPatch). Staged as transparent pictures (stage.py
    # wallpatches), drawn as wall-aligned sprites on every face that borders open floor.
    ti = g.d["tileInfo"]
    first_actor, last_actor = ti["firstWallPatchActor"], ti["lastWallPatchActor"]
    first_tile = g.d["vswapInfo"]["wallPatchStart"] // 2
    patch_sprites = []
    pbase, pletter = None, 26
    g.out += [
        "// Legacy's wall patches: decals over the wall tile they are placed on, on every face",
        "// that borders open floor (lit page on north/south faces, dark on east/west).",
        "class OelWallPatch : Actor",
        "{",
        "\tDefault { +NOINTERACTION; +NOBLOCKMAP; RenderStyle \"None\"; }",
        "\tvirtual String LitFrame() { return \"\"; }",
        "\tvirtual String DarkFrame() { return \"\"; }",
        "\toverride void PostBeginPlay()",
        "\t{",
        "\t\tSuper.PostBeginPlay();",
        "\t\tVector2 c = ParsedMap.GridToCoords(ParsedMap.CoordsToGrid(pos.xy));",
        "\t\tstatic const int dx[] = { 0, 0, 1, -1 };",
        "\t\tstatic const int dy[] = { 1, -1, 0, 0 };",
        "\t\tfor (int d = 0; d < 4; d++)",
        "\t\t{",
        "\t\t\tVector2 at = c + (dx[d] * 64, dy[d] * 64);",
        "\t\t\tint t;",
        "\t\t\tTileInfo tile;",
        "\t\t\t[t, tile] = MapHandler.TileAt(at);",
        "\t\t\tif (t < 106) { continue; } // walls and doors; floor codes start at 106",
        "\t\t\tString f = dx[d] == 0 ? LitFrame() : DarkFrame();",
        "\t\t\tif (f.Length() < 5) { continue; }",
        "\t\t\tlet face = Spawn(\"OelWallPatchFace\", (c + (dx[d], dy[d]) * 32.25, 0));",
        "\t\t\tif (!face) { continue; }",
        "\t\t\tface.SetZ(face.floorz);",
        "\t\t\tface.angle = atan2(dy[d], dx[d]);",
        "\t\t\tface.sprite = GetSpriteIndex(f.Left(4));",
        "\t\t\tface.frame = f.ByteAt(4) - 65;",
        "\t\t}",
        "\t\tDestroy();",
        "\t}",
        "\tStates { Spawn: TNT1 A -1; Stop; }",
        "}",
        "",
        "class OelWallPatchFace : Actor",
        "{",
        "\tDefault { +NOINTERACTION; +NOBLOCKMAP; +NOGRAVITY; +WALLSPRITE; }",
        "\tStates { Spawn: TNT1 A -1; Stop; }",
        "}",
        "",
    ]
    for code in range(first_actor, last_actor + 1):
        page = (first_tile + code - first_actor) * 2
        if page + 1 >= WALLS:
            break
        fr = []
        for pg in (page, page + 1):
            if pletter >= 26:
                pbase, pletter = g.names.newbase(), 0
            letter = chr(65 + pletter)
            pletter += 1
            patch_sprites.append((f"{pbase}{letter}0", pg))
            fr.append(f"{pbase}{letter}")
        cls = f"OelWallPatch{code}"
        g.out += [f"class {cls} : OelWallPatch {{ override String LitFrame() {{ return \"{fr[0]}\"; }} override String DarkFrame() {{ return \"{fr[1]}\"; }} }}"]
        codes[code] = f'"{cls}"'
    # sprites set only at run time must appear in some state to be registered
    reg = sorted({n[:4] for n, _ in patch_sprites})
    g.out += ["class OelWallPatchSprites : Actor", "{", "\tStates", "\t{", "\t\tSpawn:"]
    g.out += [f"\t\t\t{b} " + "".join(sorted({n[4] for n, _ in patch_sprites if n[:4] == b})) + " 0;" for b in reg]
    g.out += ["\t\t\tStop;", "\t}", "}", ""]
    codes[124] = '"OelStatDeadGuard"'
    i = g.sidx["SPR_GRD_DEAD"]
    base, let = g.names.any(i, False)
    g.out += ["class OelStatDeadGuard : Actor { Default { +NOINTERACTION; } States { Spawn: "
              f"{base} {let} -1; Stop; }} }}", ""]
    (ROOT / "Scripts/Custom/OelActors.zs").write_text("\n".join(g.out) + "\n")

    # sounds
    snd = ["// Operation Eisenfaust: Legacy sounds (tools/oelgen.py from Legacy/Editstate.wle [sounds]).",
           "// Sounds whose file the game does not ship are silent in Legacy too and are left out.", ""]
    for name, fn in sorted(g.sndfiles.items()):
        snd.append(f'oel/{name.lower()} "Sounds/OEL/{fn}"')
    snd += ["", "// randomSounds groups"]
    for name, members in sorted(g.randoms.items()):
        snd.append(f"$random oel/{name.lower()} {{ " + " ".join(f"oel/{m.lower()}" for m in members) + " }")
    (ROOT / "SNDINFO.OEL").write_text("\n".join(snd) + "\n")

    # sprite names
    def generic(k):
        return f"A{k // 26:03d}{chr(65 + k % 26)}0"
    gm = (ROOT / "Data/GraphicMaps/OEL.txt").read_text()
    a = gm.index("\tSprites")
    b = gm.index("{", a)
    depth, p = 0, b
    while True:
        depth += (gm[p] == "{") - (gm[p] == "}")
        p += 1
        if depth == 0:
            break
    S = ["\tSprites", "\t{"]
    for k in range(SPRITES):
        extra = g.names.canvases[k]
        if extra:
            S.append(f'\t\t"{generic(k)}" {{ "{generic(k)}"; ' + " ".join(f'"{n}";' for n in extra) + " }")
        else:
            S.append(f'\t\t"{generic(k)}";')
    S.append("\t}")
    (ROOT / "Data/GraphicMaps/OEL.txt").write_text(gm[:a] + "\n".join(S) + gm[p:])

    allnames = [n for k in range(SPRITES) for n in g.names.canvases[k]]
    tex = ["// OEL sprite declarations (tools/oelgen.py); AnimDefs.OEL.txt holds the canvases.", ""]
    tex += [f"Sprite {n}, 64, 64 {{ }}" for n in allnames]
    # parallax skies: 16 wall pages from each map's sky start (Legacy.exe GetParallaxStartTexture,
    # map tile 0,63), left to right; 64 rows stretched from the top of the view to the horizon
    tex += ["", "// parallax skies (staged pictures, tools/stage.py skies) and the star sky (Graphics/OELStars.png)"]
    sky0 = g.d["vswapInfo"]["skyStart"]
    for k in range(5):
        start = sky0 + 16 * k
        tex.append(f'Texture "OELSKY{start}", 1024, 64 {{ YScale 0.5')
        tex += [f'\tPatch "Graphics/OELSky/W{start + i:04d}.png", {64 * i}, 0' for i in range(16)]
        tex.append("}")
    tex.append('Texture "OELSTARS", 1024, 64 { YScale 0.5 Patch "Graphics/OELStars.png", 0, 0 }')
    tex += ["", "// wall patches: staged transparent pictures (tools/stage.py wallpatches)"]
    tex += [f'Sprite {n}, 64, 64 {{ Offset 32, 64 Patch "Graphics/OELPatch/W{pg:04d}.png", 0, 0 }}' for n, pg in patch_sprites]
    (ROOT / "Textures.OEL.txt").write_text("\n".join(tex) + "\n")

    ad = (ROOT / "AnimDefs.OEL.txt").read_text().splitlines()
    walls = [l for l in ad if l.startswith('canvastexture "OEL/')]
    A = ["// AnimDefs.OEL: VSWAP textures and sprite canvases (sprites: tools/oelgen.py)",
         f"// {WALLS} walls, {SPRITES} sprites"] + walls
    A += [f'canvastexture "{generic(k)}" 64 64 translucent offset 32 64' for k in range(SPRITES)]
    for n in allnames:
        off = "-128 -97" if n[:4] in g.hud_bases else "32 64"
        A.append(f'canvastexture "{n}" 64 64 translucent offset {off}')
    # animated walls (Editstate.wle vswapInfo animatedWallTiles: tile N uses pages
    # 2(N-1) and 2(N-1)+1; Legacy's 70 Hz tics halved)
    A += ["", "// animated walls (Editstate.wle vswapInfo animatedWallTiles)"]
    for an in vec(g.d["vswapInfo"]["animatedWallTiles"]):
        t0, n, tics = an["animStartTile"], an["animNumTiles"], max(1, round(an["animTics"] / 2))
        for side in (0, 1):
            pages = [2 * (t0 - 1 + k) + side for k in range(n)]
            for k, pg in enumerate(pages):
                seq = pages[k:] + pages[:k]
                A.append(f'texture "OEL/Wall{pg:04d}" ' + " ".join(f'pic "OEL/Wall{q:04d}" tics {tics}' for q in seq))
                break
    (ROOT / "AnimDefs.OEL.txt").write_text("\n".join(A) + "\n")

    # tile codes: plane 1
    tc = (ROOT / "Data/TileCodes/OEL.txt").read_text()
    a = tc.index("\n\t1\n")
    b = tc.index("{", a)
    depth, p = 0, b
    while True:
        depth += (tc[p] == "{") - (tc[p] == "}")
        p += 1
        if depth == 0:
            break
    # Legacy.exe Thrust: plane-1 99 VictoryTile, 100 CheckExitType (how levels end), 102 alert
    codes[99] = '"RcExitTile"'
    codes[100] = '"RcEndLevelTile"'
    codes[102] = '"RcAlertTile"'
    (ROOT / "Data/TileCodes/OEL.txt").write_text(tc[:a + 1] + "\n".join(g.tilecodes(codes)) + tc[p:])
    print(f"{len(codes)} actor codes, {len(allnames)} sprite names, {len(g.sndfiles)} sounds")


if __name__ == "__main__":
    main()
