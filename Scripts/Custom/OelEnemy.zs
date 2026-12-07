// Operation Eisenfaust: Legacy's enemy features that its states only call by name
// (Legacy.exe wl_resurrect.cpp and friends); tools/oelgen.py fills in each enemy's data.
//
// Resurrection (feature 0): a corpse with an undead type rises as it when a summoner's
// ghost skull or a wandering skull reaches it (A_ResurrectBody): the undead plays its
// resurrect animation and sound, the corpse is left as its skin frame (or removed).
// Summoners (feature 7): while chasing, with their summon chance, when a corpse that can
// rise is in sight they play their summon animation, which fires a ghost skull at it
// (A_SummonGhostFromDead, OB_CheckSummonBodyInSight checks up to 15 bodies).
// Skulls (enter body): fly to a corpse in sight that can rise and enter it.
// Damage debris (feature 3): every `hitpoints` of damage throws a debris projectile.
class OelEnemy : ClassicNazi
{
	bool risen;        // this corpse already rose (or was skinned)
	int debrisdamage;
	Actor goalbody;
	int nextsummon;

	virtual String UndeadClass() { return ""; }   // resurrection.undeadName
	virtual Sound ResurrectSound() { return 0; }
	virtual int SummonChance() { return 0; }      // summoner.summonChance (of 255)
	virtual Sound SummonSound() { return 0; }
	virtual bool EntersBodies() { return false; } // resurrection.enterBodyState
	virtual Sound EnterSound() { return 0; }
	virtual String DebrisProj() { return ""; }
	virtual int DebrisHitpoints() { return 0; }

	bool CanRise()
	{
		return health <= 0 && !risen && tics == -1 && UndeadClass().Length() > 0;
	}

	static OelEnemy FindBody(Actor looker, double range)
	{
		ThinkerIterator it = ThinkerIterator.Create("OelEnemy");
		OelEnemy mo, best;
		double bestdist = range;
		int checked = 0;
		while ((mo = OelEnemy(it.Next())) && checked < 15)
		{
			if (mo == looker || !mo.CanRise()) { continue; }
			double d = looker.Distance2D(mo);
			if (d > range || !looker.CheckSight(mo, SF_IGNOREVISIBILITY)) { continue; }
			checked++;
			if (d < bestdist) { bestdist = d; best = mo; }
		}
		return best;
	}

	// The corpse rises as its undead type; the skin frame stays behind
	void Rise()
	{
		if (risen) { return; }
		risen = true;
		Class<Actor> cls = UndeadClass();
		if (!cls) { return; }
		Actor u = Spawn(cls, pos, ALLOW_REPLACE);
		if (u)
		{
			u.angle = angle;
			State res = u.FindState("Resurrect");
			if (res) { u.SetState(res); }
			u.A_StartSound(OelEnemy(u) ? OelEnemy(u).ResurrectSound() : Sound(0), CHAN_VOICE);
			u.target = target;
		}
		State skin = FindState("Skin");
		if (skin) { SetState(skin); } else { Destroy(); }
	}

	// summoners, from their chase
	void A_OelSummonCheck()
	{
		if (SummonChance() <= 0 || level.maptime < nextsummon) { return; }
		nextsummon = level.maptime + 35;
		if (random(0, 255) >= SummonChance()) { return; }
		goalbody = FindBody(self, 1024);
		if (!goalbody) { return; }
		State s = FindState("Summon");
		if (s) { SetState(s); }
	}

	void A_OelSummon()
	{
		if (!goalbody) { goalbody = FindBody(self, 1024); }
		if (!goalbody || OelEnemy(goalbody).risen) { return; }
		A_StartSound(SummonSound(), CHAN_VOICE);
		Actor skull = SpawnMissile(goalbody, "OelProjSummonskull");
		if (skull) { skull.tracer = goalbody; }
		goalbody = null;
	}

	// wandering skulls: fly to a corpse in sight and enter it
	void A_OelSeekBody()
	{
		if (!EntersBodies()) { return; }
		if (!goalbody || !OelEnemy(goalbody) || !OelEnemy(goalbody).CanRise())
		{
			goalbody = (level.maptime % 35 == 0) ? FindBody(self, 768) : null;
			if (!goalbody) { return; }
		}
		if (Distance2D(goalbody) < 40)
		{
			State s = FindState("EnterBody");
			if (s) { A_StartSound(EnterSound(), CHAN_VOICE); SetState(s); }
			return;
		}
		A_Face(goalbody);
		VelFromAngle(Speed);
	}

	void A_OelResurrectBody()
	{
		if (goalbody && OelEnemy(goalbody) && OelEnemy(goalbody).CanRise()) { OelEnemy(goalbody).Rise(); }
		Destroy();
	}

	// --- Burrowing (Legacy.exe T_StartDig / CheckGround / T_Underground) -------------------
	// Skeletons and zombie SS dig in on burrowable floors (Editstate.wle burrowFloorTiles:
	// flats 182 and 185), move unseen toward their target and dig out near it; mutants
	// drop into water (waterFloorTile 185), rise to shoot (waterMut shootState) and climb out
	// where the water ends (burrow digOutState).
	static int FloorFlat(Vector2 at)
	{
		ParsedMap pm = RaycastTcGame.CurrentMap();
		let fd = pm ? RaycastFlatData(pm.extdata) : null;
		if (!fd || fd.flats.Size() != pm.width * pm.height) { return 0; }
		Vector2 g = ParsedMap.CoordsToGrid(at);
		int gx = int(g.x), gy = int(g.y);
		if (gx < 0 || gy < 0 || gx >= pm.width || gy >= pm.height) { return 0; }
		return fd.flats[gy * pm.width + gx] & 0xFF;
	}

	bool underwater;

	void A_OelStartDig(bool water)
	{
		if (random(0, 1) || !target) { return; }
		int f = FloorFlat(pos.xy);
		if (water ? f != 185 : (f != 182 && f != 185)) { return; }
		State s = FindState("DigIn");
		if (!s) { return; }
		underwater = water;
		SetState(s);
	}

	void A_OelUnderground()
	{
		bShootable = false;
		bSolid = false;
		if (!target || target.health <= 0) { return; }
		int f = FloorFlat(pos.xy);
		double d = Distance2D(target);
		if (underwater)
		{
			if (f != 185) { underwater = false; State o = FindState("DigOut"); if (o) { SetState(o); } return; }
			if (d < 384 && random(0, 255) < 8 && CheckSight(target))
			{
				State r = FindState("WaterRise");
				if (r) { SetState(r); return; }
			}
		}
		else if (d < 160 && (f == 182 || f == 185))
		{
			State o = FindState("DigOut");
			if (o) { bShootable = true; bSolid = true; SetState(o); return; }
		}
		A_Face(target, 0, 0);
		Vector2 step = AngleToVector(angle, Speed * 0.5);
		if (CheckPosition(pos.xy + step)) { SetOrigin((pos.xy + step, pos.z), true); }
	}

	// --- Ambushes finishing, transformations, victory ---
	// OB_SpawnSurpriseEnemy: a caged/hanged/roped/ladder/knight/well/dome/table mutant that
	// has finished its entrance becomes its real enemy (surpriseAttack.spawnEnemyName),
	// fighting; the prop it came from stays, out of the fight.
	virtual String SurpriseClass() { return ""; }
	virtual String HalfHealthBecomes() { return ""; } // DamageActor: en_boss -> en_uberskel
	bool transformed;

	void A_OelSpawnSurprise()
	{
		bShootable = false;
		bSolid = false;
		Class<Actor> cls = SurpriseClass();
		if (!cls) { return; }
		Actor e = Spawn(cls, pos, ALLOW_REPLACE);
		if (!e) { return; }
		e.angle = angle;
		e.target = target ? target : Actor(players[consoleplayer].mo);
		if (e.SeeState) { e.SetState(e.SeeState); }
	}

	// end of a transformation: the new enemy takes over where this one stands
	void A_OelBecome(String clsname)
	{
		Class<Actor> cls = clsname;
		if (!cls) { return; }
		Actor e = Spawn(cls, pos, ALLOW_REPLACE);
		if (!e) { return; }
		e.angle = angle;
		e.target = target;
		e.health = max(1, health);
		if (e.SeeState) { e.SetState(e.SeeState); }
		bKilled = true;
		Destroy();
	}

	// A_Dead / VictoryTile: the final boss's death ends the game
	void A_OelVictory() { level.ExitLevel(0, false); }

	// --- Legacy's enemy tuning (Editstate.wle enemyConfig; OB_ComputeChance) ---
	// Ambushers waiting (T_CageMutWait / T_RopeMutWait / T_LadderMutWait / T_KnightSkelWait)
	// wake by chance once a second when they see the player: certain within 2 tiles,
	// 50% falling to 15% from 2 to 7 tiles, never beyond (wakeCheck). Caged and hanged
	// mutants that are awake break out by chance every half second: 15% close rising to
	// 100% from 7 tiles (escapeCheck -> escapeState). Some enemies defend when hit
	// (defenseChance -> defenseState).
	virtual int DefenseChance() { return 0; }
	int nextwake, nextescape;

	static int RangeChance(double tiles, double d0, double d1, double c0, double c1)
	{
		if (tiles < d0) { return -1; }
		if (d1 >= 0 && tiles > d1) { return -2; }
		double f = d1 > d0 ? clamp((tiles - d0) / (d1 - d0), 0, 1) : 0;
		return int(c0 + (c1 - c0) * f);
	}

	void A_OelWakeCheck()
	{
		let p = players[consoleplayer].mo;
		if (!p || p.health <= 0 || level.maptime < nextwake) { return; }
		nextwake = level.maptime + 35;
		if (!CheckSight(p)) { return; }
		double tiles = Distance2D(p) / 64;
		int c = tiles < 2 ? 100 : tiles <= 7 ? RangeChance(tiles, 2, 7, 50, 15) : 0;
		if (random(0, 99) < c) { target = p; SetState(SeeState); }
	}

	void A_OelEscapeCheck()
	{
		State esc = FindState("Escape");
		if (!esc || !target || level.maptime < nextescape) { return; }
		nextescape = level.maptime + 17;
		double tiles = Distance2D(target) / 64;
		int c = tiles <= 7 ? RangeChance(tiles, 0, 7, 15, 100) : 100;
		if (random(0, 99) < c) { SetState(esc); }
	}

	// --- Death variants (Legacy.exe KillActor) ---
	// Fire kills play the burn death (Death.Fire); rocket kills gib (XDeath) only within two
	// tiles of the killer; a player's bullet kill is a headshot with a 30% chance within
	// three tiles, 45% within six.
	virtual Sound BurnScream() { return 0; }
	int burnrepeat;

	override void Die(Actor source, Actor inflictor, int dmgflags, Name mod)
	{
		if (musicon) { musicon = false; OelRules.BossMusic(self, false, 0); }
		Super.Die(source, inflictor, dmgflags, mod);
		if (bDestroyed) { return; }
		String m = String.Format("%s", mod);
		if (m ~== "Rocket" || m ~== "WolfNaziRocket" || m.IndexOf("Explo") >= 0)
		{
			bool near = source && Distance2D(source) <= 128;
			State x = FindState("XDeath");
			if (near && x) { SetState(x); }
			else if (!near && x && InStateSequence(curState, x)) { SetState(FindState("Death")); }
		}
		else if (source && source.player && !(m ~== "Fire") && !(m ~== "Melee"))
		{
			int rnd = random(0, 99);
			double tiles = Distance2D(source) / 64;
			State hs = FindState("HeadShot");
			if (hs && ((tiles <= 3 && rnd <= 29) || (tiles <= 6 && rnd > 29 && rnd <= 74))) { SetState(hs); }
		}
	}

	void A_OelFlameBurn() { A_Explode(random(1, 4), 64, 0); } // a burning body hurts what is next to it
	void A_OelFlameScream() { A_StartSound(BurnScream(), CHAN_VOICE); }
	void A_OelBossBurnRepeat() { if (++burnrepeat < 3) { SetStateLabel("Death.Fire"); } }

	// --- Bosses (feature 2 boss, 9 music, 8 guarded; Legacy.exe CheckPlaysMusic,
	// UpdateBossMusic, ContinueMusic, OB_CanDefendGuardedObj) ---
	// A boss that plays music on this map switches to its own track (feature 9) or the
	// map's boss song (tile 0,2) when first seen, and back to the map's song when the last
	// such boss dies. A boss that owns the music is the only one that changes it. Enemies
	// within two tiles of a guarded boss that can see it stay by it.
	virtual bool PlaysMusic(int mapon) { return false; }
	virtual int MusicTrack(int mapon) { return 0; }
	virtual bool OwnsMusic() { return false; }
	virtual bool Guarded() { return false; }
	bool musicon;
	double basespeed;

	static int MapOn()
	{
		ParsedMap pm = RaycastTcGame.CurrentMap();
		return pm ? pm.mapnum - RaycastTcGame.MapBase("OEL") - 1 : -1;
	}

	override void BeginPlay()
	{
		Super.BeginPlay();
		basespeed = Speed;
	}

	override void PostBeginPlay()
	{
		Super.PostBeginPlay();
		if (OwnsMusic() && PlaysMusic(MapOn())) { OelRules.SetMusicOwner(self); }
	}

	override void Tick()
	{
		Super.Tick();
		if (bDestroyed) { return; }
		if (!musicon && health > 0 && target && SeeState && InStateSequence(curState, SeeState) && PlaysMusic(MapOn()))
		{
			musicon = true;
			OelRules.BossMusic(self, true, MusicTrack(MapOn()));
		}
		// defend a guarded boss in sight within two tiles
		if (health > 0 && !Guarded())
		{
			Actor g = OelRules.GuardedBoss();
			Speed = (g && Distance2D(g) <= 128 + 32 && CheckSight(g)) ? 0 : basespeed;
		}
	}

	// --- Mutants climbing into empty mecha suits (goalEnemyNames en_mechasuit /
	// en_mechasuit2gempty, reachedGoalThink T_MechaSuitEnemyEnter): the suit becomes the
	// piloted mech (one-armed mech mutant 4 / the 2G suit) ---
	virtual bool EntersSuits() { return false; }
	Actor goalsuit;

	void A_OelSeekSuit()
	{
		if (!EntersSuits()) { return; }
		if (!goalsuit || goalsuit.bDestroyed || goalsuit.health <= 0)
		{
			goalsuit = null;
			if (level.maptime % 35) { return; }
			ThinkerIterator it = ThinkerIterator.Create("OelMechaSuitBase");
			Actor g;
			while (g = Actor(it.Next())) { if (g.health > 0 && Distance2D(g) < 320 && CheckSight(g)) { goalsuit = g; break; } }
			if (!goalsuit) { return; }
		}
		if (Distance2D(goalsuit) < radius + goalsuit.radius + 12)
		{
			String piloted = goalsuit.GetClassName() == "OelEMechasuit2Gempty" ? "OelEMechasuit2G" : "OelEMechmut4";
			Actor m = Spawn(piloted, goalsuit.pos);
			if (m)
			{
				m.angle = goalsuit.angle;
				m.target = target;
				State one = m.FindState("S_s_mechmut4onearmchase1");
				m.SetState(one ? one : m.SeeState);
			}
			goalsuit.Destroy();
			Destroy();
			return;
		}
		A_Face(goalsuit, 0, 0);
		Vector2 step = AngleToVector(angle, Speed);
		if (CheckPosition(pos.xy + step)) { SetOrigin((pos.xy + step, pos.z), true); }
	}

	// --- Manning mounted guns (mg42.canUse) ---
	virtual bool UsesMG42() { return false; }
	OelMountedGun goalgun;

	void A_OelSeekMG42()
	{
		if (!UsesMG42() || !FindState("MG42Wait")) { return; }
		if (!goalgun || goalgun.gunner)
		{
			goalgun = null;
			if (level.maptime % 35) { return; }
			ThinkerIterator it = ThinkerIterator.Create("OelMountedGun");
			OelMountedGun g;
			while (g = OelMountedGun(it.Next()))
			{
				if (!g.gunner && Distance2D(g) < 320 && CheckSight(g)) { goalgun = g; break; }
			}
			if (!goalgun) { return; }
		}
		if (Distance2D(goalgun) < radius + goalgun.radius + 12)
		{
			goalgun.gunner = self;
			SetOrigin((goalgun.pos.xy, pos.z), true);
			vel.xy = (0, 0);
			A_StartSound("oel/usemg42snd", CHAN_ITEM);
			SetStateLabel("MG42Wait");
			return;
		}
		A_Face(goalgun, 0, 0);
		Vector2 step = AngleToVector(angle, Speed);
		if (CheckPosition(pos.xy + step)) { SetOrigin((pos.xy + step, pos.z), true); }
	}

	// T_MG42Wait: fire once the target is in sight
	void A_OelMG42Wait()
	{
		if (target && target.health > 0 && CheckSight(target) && random(0, 255) < 64)
		{
			A_FaceTarget();
			SetStateLabel("MG42Shoot");
		}
		else if (!target || target.health <= 0) { A_LookEx(0, 0, 0, 2048, 0, "MG42Wait"); }
	}

	override int DamageMobj(Actor inflictor, Actor source, int damage, Name mod, int flags, double angle)
	{
		int dealt = Super.DamageMobj(inflictor, source, damage, mod, flags, angle);
		if (health > 0 && DefenseChance() > 0 && !bInvulnerable && random(0, 99) < DefenseChance())
		{
			State def = FindState("Defense");
			if (def) { bInvulnerable = true; SetState(def); } // A_BecomeVulnerable ends it
		}
		if (!transformed && health > 0 && HalfHealthBecomes().Length() && health < GetSpawnHealth() / 2)
		{
			transformed = true;
			State t = FindState("Transform");
			if (t) { SetState(t); }
		}
		int hp = DebrisHitpoints();
		if (hp > 0 && DebrisProj().Length())
		{
			debrisdamage += dealt;
			while (debrisdamage >= hp)
			{
				debrisdamage -= hp;
				A_SpawnProjectile(DebrisProj(), 40, 0, frandom(0, 360), CMF_AIMDIRECTION | CMF_ABSOLUTEANGLE, frandom(-30, 10));
			}
		}
		return dealt;
	}
}

// The summoners' ghost skull: flies to its corpse (tracer) and raises it there
class OelSummonSkullBase : WolfProjectile
{
	override void Tick()
	{
		Super.Tick();
		if (bDestroyed || !tracer) { return; }
		let body = OelEnemy(tracer);
		if (!body || !body.CanRise()) { return; }
		if (Distance2D(body) < 32) { body.Rise(); Destroy(); }
		else { A_Face(body, 0, 0); VelFromAngle(Speed); }
	}
}

// --- Mounted MG42 (Legacy.exe Cmd_Use / EnterMountedWeapon / CheckMG42Goal / T_MG42Wait) ---
// A mounted gun (static type 2) can be manned by an enemy whose mg42.canUse is set (it
// walks to a free gun in sight while chasing, takes it with USEMG42SND and fires from it
// with its own gunner frames) or by the player: Use on it puts you on the gun with the
// MG42 (unlimited ammo, "You now control the MG42!"); Use again leaves ("You stopped using
// the MG42", or "Not enough room to leave!").
class OelMountedGun : Actor
{
	Actor gunner;
	Default { Radius 24; Height 56; +SOLID; +USESPECIAL; }

	override bool Used(Actor user)
	{
		if (!user || !user.player || (gunner && gunner != user)) { return false; }
		if (!gunner) { OelMountedGun.Mount(PlayerPawn(user), self); }
		return true;
	}

	override void Tick()
	{
		Super.Tick();
		if (gunner && (gunner.bDestroyed || gunner.health <= 0 || (gunner.player == null && !gunner.InStateSequence(gunner.curState, gunner.FindState("MG42Wait")) && !gunner.InStateSequence(gunner.curState, gunner.FindState("MG42Shoot")))))
		{
			gunner = null;
		}
		bInvisible = gunner && !gunner.player; // an enemy gunner's frames include the gun
		bSolid = !gunner;
	}

	static void Mount(PlayerPawn p, OelMountedGun gun)
	{
		if (!p || !gun) { return; }
		let m = OelMountState(p.FindInventory("OelMountState"));
		if (!m) { p.GiveInventory("OelMountState", 1); m = OelMountState(p.FindInventory("OelMountState")); }
		if (!m || m.gun) { return; }
		m.gun = gun;
		m.backpos = p.pos;
		m.prevweapon = p.player.ReadyWeapon;
		m.prevspeed = p.Speed;
		m.mounttime = level.maptime;
		gun.gunner = p;
		gun.bSolid = false;
		p.SetOrigin(gun.pos, false);
		p.Speed = 0;
		p.GiveInventory("OelMG42Mounted", 1);
		let w = Weapon(p.FindInventory("OelMG42Mounted"));
		if (w) { p.player.ReadyWeapon = w; p.player.PendingWeapon = WP_NOCHANGE; p.player.SetPSprite(PSP_WEAPON, w.GetReadyState()); }
		p.A_StartSound("oel/usemg42snd", CHAN_ITEM);
		if (p.player == players[consoleplayer]) { Console.MidPrint(null, "You now control the MG42!"); }
	}

	static void Dismount(PlayerPawn p)
	{
		let m = OelMountState(p ? p.FindInventory("OelMountState") : null);
		if (!m || !m.gun) { return; }
		if (!p.CheckPosition(m.backpos.xy))
		{
			if (p.player == players[consoleplayer]) { Console.MidPrint(null, "Not enough room to leave!"); }
			return;
		}
		p.SetOrigin(m.backpos, false);
		p.Speed = m.prevspeed;
		OelMountedGun(m.gun).gunner = null;
		m.gun = null;
		p.TakeInventory("OelMG42Mounted", 1);
		if (m.prevweapon && m.prevweapon.Owner == p) { p.player.PendingWeapon = m.prevweapon; }
		if (p.player == players[consoleplayer]) { Console.MidPrint(null, "You stopped using the MG42"); }
	}
}

class OelMountState : Inventory
{
	Actor gun;
	Vector3 backpos;
	Weapon prevweapon;
	double prevspeed;
	int mounttime;
	Default { +INVENTORY.UNDROPPABLE; +INVENTORY.UNTOSSABLE; }

	override void DoEffect()
	{
		Super.DoEffect();
		let p = PlayerPawn(Owner);
		if (!gun || !p || !p.player) { return; }
		if (gun.bDestroyed) { gun = null; p.Speed = prevspeed; return; }
		p.SetOrigin((gun.pos.xy, p.pos.z), true);
		p.vel.xy = (0, 0);
		// Use again (a new press) leaves the gun
		if ((p.player.cmd.buttons & BT_USE) && !(p.player.oldbuttons & BT_USE) && level.maptime > mounttime + 5) { OelMountedGun.Dismount(p); }
	}
}

// --- Mecha suits (Legacy.exe T_MechaSuitCheckEnter / EnterMountedWeapon(wp_mecha) /
// T_MechaExit / T_MechaEject / Mecha_StartRunningCharge) ---------------------------------
// Use on an empty suit with fuel to climb in (USEMECHASND): the mecha guns (fuel), the
// suit's health takes the damage, the status bar is VGAGRAPH 141 (Mecha_GetStatusBarPic),
// mech footsteps as you walk; alt-fire is the running charge (35 fuel,
// MECHARUNNINGCHARGESND: a rush that rams what it hits). Use again to climb out (the suit
// stays with its health, EXITMECHASND); a destroyed suit ejects you ("Your Mecha was
// destroyed!").
class OelMechaSuitBase : Actor
{
	Default { +USESPECIAL; }
	int stage;

	// an empty suit shows the same damage: one arm below 5/6 of its health, none below 1/4
	override void Tick()
	{
		Super.Tick();
		if (bDestroyed || health <= 0) { return; }
		int full = GetSpawnHealth();
		int st = health * 4 < full ? 2 : health * 6 < full * 5 ? 1 : 0;
		if (st != stage)
		{
			stage = st;
			State s;
			if (st == 2) { s = FindState("NoArms"); } else if (st == 1) { s = FindState("OneArm"); } else { s = SpawnState; }
			if (s) { SetState(s); }
		}
	}

	override bool Used(Actor user)
	{
		let p = PlayerPawn(user);
		if (!p || health <= 0 || p.FindInventory("OelMechaState")) { return false; }
		if (p.CountInv("OelFuel") <= 0)
		{
			if (p.player == players[consoleplayer]) { Console.MidPrint(null, "Not enough fuel to control Mecha!"); }
			return true;
		}
		p.GiveInventory("OelMechaState", 1);
		let m = OelMechaState(p.FindInventory("OelMechaState"));
		if (!m) { return false; }
		m.suitclass = GetClass();
		m.suithealth = health;
		m.suitmax = max(health, GetSpawnHealth());
		m.prevweapon = p.player.ReadyWeapon;
		p.SetOrigin((pos.xy, p.pos.z), false);
		p.angle = angle;
		p.GiveInventory("OelMechaGuns", 1);
		let w = Weapon(p.FindInventory("OelMechaGuns"));
		if (w) { p.player.ReadyWeapon = w; p.player.PendingWeapon = WP_NOCHANGE; p.player.SetPSprite(PSP_WEAPON, w.GetReadyState()); }
		p.A_StartSound("oel/usemechasnd", CHAN_ITEM);
		if (p.player == players[consoleplayer]) { Console.MidPrint(null, "You now control the Mecha!"); }
		m.entered = level.maptime;
		Destroy();
		return true;
	}
}

class OelMechaState : Inventory
{
	Class<Actor> suitclass;
	int suithealth, suitmax;
	Weapon prevweapon;
	int entered, charge, steptime;
	double prevspeed, targetangle;
	bool turning, started;
	Default { +INVENTORY.UNDROPPABLE; +INVENTORY.UNTOSSABLE; }

	// Legacy.exe GetPlayerWeaponShapeNum / Mecha_HasNoArms: below 5/6 of the suit's health
	// it has one arm (D1 guns), below 1/4 none (D2 guns, can't fire)
	int Stage() { return suithealth * 4 < suitmax ? 2 : suithealth * 6 < suitmax * 5 ? 1 : 0; }
	bool FuelLow() { return Owner && Owner.CountInv("OelFuel") <= 47; } // Mecha_FuelLow

	// the suit takes the hits
	override void AbsorbDamage(int damage, Name damageType, out int newdamage, Actor inflictor, Actor source, int flags)
	{
		suithealth -= damage;
		newdamage = 0;
		if (suithealth <= 0) { Eject(); }
	}

	void Leave(bool destroyed)
	{
		let p = PlayerPawn(Owner);
		if (!p) { return; }
		Vector2 back = p.pos.xy - p.AngleToVector(p.angle, 64);
		if (!destroyed && !p.CheckPosition(back))
		{
			if (p.player == players[consoleplayer]) { Console.MidPrint(null, "Not enough room to leave!"); }
			return;
		}
		Actor suit = Spawn(suitclass, (p.pos.xy, p.floorz));
		if (suit)
		{
			suit.angle = p.angle;
			if (destroyed) { suit.DamageMobj(null, null, suit.health + 1, 'None'); }
			else { suit.health = max(1, suithealth); }
		}
		p.SetOrigin((back, p.pos.z), false);
		p.A_StopSound(CHAN_7);
		p.TakeInventory("OelMechaGuns", 1);
		if (prevweapon && prevweapon.Owner == p) { p.player.PendingWeapon = prevweapon; }
		if (destroyed) { if (p.player == players[consoleplayer]) { Console.MidPrint(null, "Your Mecha was destroyed!"); } }
		else
		{
			p.A_StartSound("oel/exitmechasnd", CHAN_ITEM);
			if (p.player == players[consoleplayer]) { Console.MidPrint(null, "You stopped using the Mecha"); }
		}
		Destroy();
	}

	void Eject() { Leave(true); }

	override void DoEffect()
	{
		Super.DoEffect();
		let p = PlayerPawn(Owner);
		if (!p || !p.player) { return; }
		if (!started)
		{
			started = true;
			prevspeed = p.Speed;
			targetangle = round(p.angle / 90) * 90;
			p.A_StartSound("oel/mechaenginesnd", CHAN_7, CHANF_LOOPING, 0.6);
		}
		if ((p.player.cmd.buttons & BT_USE) && !(p.player.oldbuttons & BT_USE) && level.maptime > entered + 5) { Leave(false); return; }

		// ControlMovement: the suit walks at 3000 a tic and runs at 4500 (Legacy's on-foot
		// 5250 / 10500), half that when the fuel is low; it turns in 90-degree steps that
		// the view follows (Mecha_GetViewingFineAngle), with MECHAROTATESND
		// (the TC resets PlayerPawn.Speed in MovePlayer every tic, so scale the movement)
		if (charge <= 0) { p.vel.xy *= 0.5 * (FuelLow() ? 0.5 : 1.0); }
		int yaw = p.player.cmd.yaw;
		if (!turning && yaw != 0)
		{
			targetangle += yaw > 0 ? 90 : -90;
			turning = true;
			p.A_StartSound("oel/mecharotatesnd", CHAN_6);
		}
		double diff = Actor.DeltaAngle(p.angle, targetangle);
		if (abs(diff) <= 6) { if (turning) { p.A_StartSound("oel/mecharotatestopsnd", CHAN_6); } p.angle = targetangle; turning = false; }
		else { p.angle += clamp(diff, -6, 6); }
		p.pitch = 0;

		// damaged guns
		let psp = p.player.GetPSprite(PSP_WEAPON);
		if (psp && p.player.ReadyWeapon is "OelMechaGuns") { psp.frame = psp.frame % 4 + 4 * Stage(); }
		if (p.vel.xy.Length() > 1 && level.maptime >= steptime)
		{
			steptime = level.maptime + 12;
			p.A_StartSound(String.Format("oel/fstep_mecha_%dsnd", random(1, 4)), CHAN_BODY);
		}
		if (charge > 0)
		{
			charge--;
			p.Thrust(4, p.angle);
			BlockThingsIterator it = BlockThingsIterator.Create(p, 48);
			while (it.Next())
			{
				Actor mo = it.thing;
				if (mo == p || !mo.bShootable || mo.health <= 0 || p.Distance2D(mo) > p.radius + mo.radius + 8) { continue; }
				mo.DamageMobj(p, p, 40 + random(0, 40), 'Melee');
				mo.Thrust(12, p.angle);
			}
		}
	}

	void StartCharge()
	{
		let p = Owner;
		if (!p || charge > 0 || p.CountInv("OelFuel") < 35) { return; }
		p.TakeInventory("OelFuel", 35);
		p.A_StartSound("oel/mecharunningchargesnd", CHAN_ITEM);
		charge = 35;
	}
}

class OelMechaGunsBase : OelWeapon
{
	action void A_OelMechaReady()
	{
		let m = OelMechaState(FindInventory("OelMechaState"));
		A_OelReady(m && m.Stage() == 2 ? WRF_NOFIRE : 0); // Mecha_HasNoArms
	}
	action void A_OelMechaCharge()
	{
		let m = OelMechaState(FindInventory("OelMechaState"));
		if (m) { m.StartCharge(); }
	}
	States
	{
		AltFire:
			TNT1 A 0 A_OelMechaCharge();
			Goto Ready;
	}
}

// Legacy's damage mutants (T_DamageMut / T_TableMutDamage): bodies that show the next
// wound with every hit until they hang limp
class OelDamageMut : Actor
{
	override int DamageMobj(Actor inflictor, Actor source, int damage, Name mod, int flags, double angle)
	{
		if (curState && curState.NextState && curState.tics == -1) { SetState(curState.NextState); }
		return 0;
	}
}

// Barrel debris (T_BarrelDebrisHurt): hurts whoever stands on it
class OelDebrisHelper play
{
	static void Hurt(Actor debris)
	{
		BlockThingsIterator it = BlockThingsIterator.Create(debris, 32);
		while (it.Next())
		{
			Actor mo = it.thing;
			if (mo == debris || !mo.player || mo.health <= 0 || debris.Distance2D(mo) > 32) { continue; }
			if (level.maptime % 10 == 0) { mo.DamageMobj(debris, debris, 2, 'None'); }
		}
	}
}

// Legacy's projectiles (projPhysSeq): random speed, pitch and aim spread at launch,
// gravity and bounces for thrown ones, and a fuse that sets them off
class OelProjectile : WolfProjectile
{
	int fuse;

	void Launch(double smin, double smax, double pmin, double pmax, double amin, double amax, int fusetics, bool arc)
	{
		double sp = frandom(smin, smax);
		angle += frandom(amin, amax);
		double pt = arc ? -frandom(pmin, pmax) : pitch + frandom(-pmax, pmax) * 0.25;
		Vel3DFromAngle(sp, angle, pt);
		fuse = fusetics;
	}

	override void Tick()
	{
		Super.Tick();
		if (bDestroyed || fuse <= 0) { return; }
		if (--fuse == 0 && !InStateSequence(curState, FindState("Death"))) { ExplodeMissile(); }
	}
}
