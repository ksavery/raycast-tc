// Operation Eisenfaust: Origins' pickups and statics, from Eisenfaust.exe.
//
// Statics (generated per statinfo entry in OeoActors.zs by tools/oeogen.py) derive from the
// bases here. Bonuses run GetBonus (Eisenfaust.exe 0x415d96): each kind's condition, effect,
// message and sound. A bonus that does nothing (full health, ammo at its limit) stays put.
//
// Origins' ammunition: bullets for the pistol and machine gun (200, 400 with the backpack),
// the chaingun's belt (400 / 800), rifle rounds (50 / 100; the rocket box adds to them too)
// and shotgun shells (20 / 40). Weapon magazines: OeoWeapons.zs.

class OeoDecorStatic : Actor { Default { +NOINTERACTION; } }
class OeoSolidStatic : Actor { Default { Radius 32; Height 64; +SOLID; } }

// FL_DIR_HORIZ_MID / FL_DIR_VERT_MID: a flat picture across the middle of the tile
class OeoFlatStatic : Actor
{
	Default { Radius 32; Height 64; +WALLSPRITE; +NOGRAVITY; }
	override void PostBeginPlay() { Super.PostBeginPlay(); angle = 90; }
}

// Statinfo flag 0x4000: a section of wall (whole or broken) standing in a line of walls;
// it lies flat along that line
class OeoWallSection : Actor
{
	Default { Radius 32; Height 64; +WALLSPRITE; +NOGRAVITY; }

	override void PostBeginPlay()
	{
		Super.PostBeginPlay();
		angle = LineAngle(pos.xy);
	}

	static double LineAngle(Vector2 at)
	{
		ParsedMap pm = RaycastTcGame.CurrentMap();
		if (!pm || pm.planes[0].Size() != pm.width * pm.height) { return 90; }
		Vector2 g = ParsedMap.CoordsToGrid(at);
		int x = int(g.x), y = int(g.y);
		// walls east and west: the section runs east-west (faces north/south)
		if (IsWall(pm, x - 1, y) || IsWall(pm, x + 1, y)) { return 90; }
		if (IsWall(pm, x, y - 1) || IsWall(pm, x, y + 1)) { return 0; }
		return 90;
	}

	static bool IsWall(ParsedMap pm, int x, int y)
	{
		if (x < 0 || y < 0 || x >= pm.width || y >= pm.height) { return false; }
		int c = pm.planes[0][y * pm.width + x];
		return c >= 1 && c <= 0x59;
	}
}

// the class limits are the backpack's; GetBonus below keeps the smaller limits without one
class OeoBullets : Ammo { Default { Inventory.Amount 8; Inventory.MaxAmount 400; +INVENTORY.IGNORESKILL } }
class OeoBelt : Ammo { Default { Inventory.Amount 20; Inventory.MaxAmount 800; +INVENTORY.IGNORESKILL } }
class OeoRifleAmmo : Ammo { Default { Inventory.Amount 5; Inventory.MaxAmount 100; +INVENTORY.IGNORESKILL } }
class OeoShells : Ammo { Default { Inventory.Amount 10; Inventory.MaxAmount 40; +INVENTORY.IGNORESKILL } }

// what Origins counts: TNT carried (4 at most), portable medkits (5, 9 with the backpack),
// the backpack, the disguise (100 points of cover), the warm coat (600 tics of warmth),
// the level-unlocking items and the bonus score they give (the "U" screen)
class OeoCounter : Inventory { Default { Inventory.MaxAmount 0x7FFFFFFF; +INVENTORY.UNDROPPABLE; +INVENTORY.UNTOSSABLE; } }
class OeoTNT : OeoCounter { Default { Inventory.MaxAmount 4; } }
class OeoMedkit : OeoCounter { Default { Inventory.MaxAmount 9; } }
class OeoBackpack : OeoCounter { Default { Inventory.MaxAmount 1; } }
class OeoDisguise : OeoCounter { Default { Inventory.MaxAmount 100; } }
class OeoCoat : OeoCounter { Default { Inventory.MaxAmount 600; } }
class OeoBread : OeoCounter { }
class OeoThreeKeys : OeoCounter { Default { Inventory.MaxAmount 3; } }
class OeoBonusScore : OeoCounter { }
class OeoWireCuttersOwned : OeoCounter { Default { Inventory.MaxAmount 1; } }

class OeoBonus : Inventory
{
	Name kind;
	String msg;
	Property Kind: kind;

	Default
	{
		+INVENTORY.ALWAYSPICKUP
		Inventory.PickupSound "";
	}

	override String PickupMessage() { return msg; }

	override bool TryPickup(in out Actor toucher)
	{
		if (!toucher || !toucher.player) { return false; }
		if (!Apply(toucher)) { return false; }
		GoAwayAndDie();
		return true;
	}

	// Eisenfaust.exe's limits: the backpack doubles every ammo limit
	static int Limit(Actor p, int base) { return p.FindInventory("OeoBackpack") ? base * 2 : base; }

	bool GiveAmmo(Actor p, Class<Inventory> cls, int amount, int base)
	{
		int have = p.CountInv(cls);
		int lim = Limit(p, base);
		if (have >= lim) { return false; }
		p.SetInventory(cls, min(lim, have + amount));
		return true;
	}

	void Snd(Actor p, String s) { p.A_StartSound(OriginsSounds.GameSound(s), CHAN_ITEM); }

	// Origins prints "Already ..." on the spot and leaves the item lying
	void Refuse(Actor p, String text) { if (p.player == players[consoleplayer]) { Console.MidPrint(null, text); } }

	bool Apply(Actor p)
	{
		int hp = p.health;
		switch (kind)
		{
			case 'gibs': // health 10 or less: 1 point
				if (hp > 10) { return false; }
				p.GiveBody(1, 100); Snd(p, "pickups/food"); msg = "GIBS!!!!!!!!!!!!!"; return true;
			case 'health5':
				if (hp > 99) { return false; }
				p.GiveBody(5, 100); Snd(p, "pickups/food"); msg = "Small health kit (+5h)."; return true;
			case 'health10':
				if (hp > 99) { return false; }
				p.GiveBody(10, 100); Snd(p, "pickups/food"); msg = "Medium health kit (+10h)."; return true;
			case 'health25':
				if (hp > 99) { return false; }
				p.GiveBody(25, 100); Snd(p, "pickups/medkit"); msg = "Large health kit (+25h)."; return true;
			case 'bread':
				if (hp > 99) { return false; }
				p.GiveBody(2, 100); p.GiveInventory("OeoBread", 2); Snd(p, "pickups/ammobox"); msg = "Found some bread."; return true;
			case 'key1': p.GiveInventory("YellowKey", 1); Snd(p, "pickups/key"); msg = "Found the Blood Key."; return true;
			case 'key2': p.GiveInventory("BlueKey", 1); Snd(p, "pickups/key"); msg = "Found the Moss Key."; return true;
			case 'key3': p.GiveInventory("RedKey", 1); Snd(p, "pickups/key"); msg = "Found the Horror Key."; return true;
			case 'key4': p.GiveInventory("GreenKey", 1); Snd(p, "pickups/key"); msg = "Found the Mutant key."; return true;
			case 'notebook': return Treasure(p, 100, "pickups/cross", "Found a mutant-making notebook (+100p).");
			case 'files': return Treasure(p, 500, "pickups/cup", "Found a book of top secret files (+500p).");
			case 'passwords': return Treasure(p, 1000, "pickups/chest", "Found a book of passwords (+1000p).");
			case 'chalice': return Treasure(p, 2500, "pickups/crown", "Found a golden chalice (+2500p).");
			case 'clip8':
				if (!GiveAmmo(p, "OeoBullets", 8, 200)) { return false; }
				Snd(p, "pickups/ammo"); msg = "Unused clip: 8 bullets."; return true;
			case 'clipbox':
				if (!GiveAmmo(p, "OeoBullets", 25, 200)) { return false; }
				Snd(p, "pickups/ammobox"); msg = "Ammo Box: 25 bullets."; return true;
			case 'chainammo':
				if (!GiveAmmo(p, "OeoBelt", 20, 400)) { return false; }
				Snd(p, "pickups/key"); msg = "Found chaingun ammo."; return true;
			case 'chainbox':
				if (!GiveAmmo(p, "OeoBelt", 50, 400)) { return false; }
				Snd(p, "pickups/ammobox"); msg = "Chaingun box: 50 bullets."; return true;
			case 'rifleclip':
				if (!GiveAmmo(p, "OeoRifleAmmo", 5, 50)) { return false; }
				Snd(p, "pickups/ammo"); msg = "Rifle clip: 5 bullets."; return true;
			case 'rockets': // GetBonus adds the 4 to the rifle's rounds while they are 7 or fewer (14 with the backpack)
				if (p.CountInv("OeoRifleAmmo") > Limit(p, 7)) { return false; }
				p.SetInventory("OeoRifleAmmo", min(Limit(p, 50), p.CountInv("OeoRifleAmmo") + 4));
				Snd(p, "pickups/ammobox"); msg = "Found a box with 4 rockets."; return true;
			case 'pistol':
				GiveWeapon(p, W("Pistol")); Snd(p, "pickups/ammo"); msg = "Found a pistol."; return true;
			case 'machinegun':
				GiveWeapon(p, W("MachineGun")); Snd(p, "pickups/mgun"); msg = "Machine gun acquired."; return true;
			case 'chaingun':
				GiveWeapon(p, W("Chaingun"));
				p.SetInventory("OeoBelt", min(Limit(p, 400), p.CountInv("OeoBelt") + 75));
				Snd(p, "pickups/cgun"); msg = "NOW we're cookin'!"; return true;
			case 'rifle':
				GiveWeapon(p, W("Rifle")); Snd(p, "pickups/ammo"); msg = "Found a rifle."; return true;
			case 'rifle2':
				GiveWeapon(p, W("Rifle")); Snd(p, "pickups/ammo"); msg = "Rifle obtained!"; return true;
			case 'shotgun': // loaded (2) and the shells filled to the limit
				GiveWeapon(p, W("Shotgun"));
				p.SetInventory("OeoShells", Limit(p, 20));
				Snd(p, "pickups/mgun"); msg = "Shotgun, baby!!!!!"; return true;
			case 'oneup':
				p.GiveBody(100, 100);
				GiveAmmo(p, "OeoBullets", 25, 200);
				GiveAmmo(p, "OeoBelt", 50, 400);
				GiveAmmo(p, "OeoRifleAmmo", 10, 50);
				GiveAmmo(p, "OeoShells", 10, 20);
				LifeHandler.GiveLife(p);
				Snd(p, "pickups/life"); msg = "1-up obtained!"; return true;
			case 'ouch': // 20 damage (not in god mode)
				if (p.player.cheats & (CF_GODMODE | CF_GODMODE2)) { return false; }
				p.DamageMobj(self, null, 20, 'None');
				Snd(p, "player/pain"); msg = "Ouch!"; return true;
			case 'backpack':
				p.GiveInventory("OeoBackpack", 1); Snd(p, "pickups/ammobox"); msg = "Found a backpack."; return true;
			case 'disguise':
				if (p.CountInv("OeoDisguise") > 0) { return false; }
				p.SetInventory("OeoDisguise", 100); Snd(p, "pickups/key"); msg = "Found a disguise."; return true;
			case 'coat':
				if (p.CountInv("OeoCoat") > 599) { Refuse(p, "Already have the warm coat."); return false; }
				p.SetInventory("OeoCoat", 600); Snd(p, "pickups/ammo"); msg = "Got a warm coat.  Swingin'!"; return true;
			case 'wirecutters':
				if (p.FindInventory("OeoWireCuttersOwned")) { Refuse(p, "Got 'em already."); return false; }
				p.GiveInventory("OeoWireCuttersOwned", 1);
				GiveWeapon(p, W("WireCutters"));
				Snd(p, "pickups/ammobox"); msg = "Found the wire cutters."; return true;
			case 'medkit':
				if (p.CountInv("OeoMedkit") >= (p.FindInventory("OeoBackpack") ? 9 : 5))
				{
					Refuse(p, p.FindInventory("OeoBackpack") ? "Your limit is 9 portable medkits." : "Your current limit is 5 portable medkits.");
					return false;
				}
				p.GiveInventory("OeoMedkit", 1); Snd(p, "pickups/key"); msg = "Found a portable medkit!"; return true;
			case 'tnt':
				if (p.CountInv("OeoTNT") >= 4) { Refuse(p, "You can't carry any more TNT."); return false; }
				p.GiveInventory("OeoTNT", 1); Snd(p, "pickups/ammo"); msg = "Got some TNT!"; return true;
			case 'landmine': // an explosion where BJ stands
				Spawn("OeoLandmineBlast", p.pos);
				msg = "Argh!  Stepped on a landmine!"; return true;
			case 'onekey':
				p.GiveInventory("OeoBonusScore", 100); Snd(p, "pickups/key");
				msg = "Found a 1-key level unlocking item! (+100p)"; return true;
			case 'threekey':
			{
				if (p.CountInv("OeoThreeKeys") >= 3) { Refuse(p, "Got 'em already."); return false; }
				p.GiveInventory("OeoThreeKeys", 1);
				int n = p.CountInv("OeoThreeKeys");
				Snd(p, "pickups/key");
				if (n < 3) { msg = String.Format("Found a 3-key level unlocking item! (%d / 3)", n); }
				else { p.GiveInventory("OeoBonusScore", 300); msg = "Found all 3-key level unlocking items! (+300p)"; }
				return true;
			}
		}
		return false;
	}

	bool Treasure(Actor p, int points, Sound s, String text)
	{
		p.GiveInventory("Score", points);
		Snd(p, s);
		msg = text;
		return true;
	}

	// each edition's own weapon classes (OeoWeapons.zs / OerWeapons.zs)
	static Class<Weapon> W(String name)
	{
		String fam = RaycastTcGame.CurrentFamily();
		return (Class<Weapon>)((fam == "OER" ? "Oer" : "Oeo") .. name);
	}

	void GiveWeapon(Actor p, Class<Weapon> cls)
	{
		bool had = p.FindInventory(cls) != null;
		p.GiveInventory(cls, 1);
		let w = Weapon(p.FindInventory(cls));
		if (w && !had && p.player) { p.player.PendingWeapon = w; }
	}
}

// A landmine going off under BJ (GetBonus type 38 plays sound 13, then spawns the explosion
// actor, Eisenfaust.exe 0x41151a type 0x3e: the barrel's blast, A_BarrelAttack)
class OeoLandmineBlast : Actor
{
	Default { +NOBLOCKMAP; +NOGRAVITY; RenderStyle "Add"; }
	States
	{
		Spawn:
			TNT1 A 0 NoDelay { A_StartSound(OriginsSounds.GameSound("world/landmine"), CHAN_AUTO); A_Explode(40, 96, XF_HURTSOURCE); }
			Stop;
	}
}

// Origins' guns (OeoWeapons.zs, generated): magazines and the reload sequences from
// Eisenfaust.exe's T_Attack (attack 5 loads: pistol 8, machine gun 32, rifle 5 or 4 with
// the chamber empty, shotgun up to 2 shells or 1)
class OeoWeapon : OelWeapon
{
	int reloadseq;
	bool both; // the shotgun's last shot was both barrels (Eisenfaust.exe 0x6369f6)

	// by magazine, as both editions' guns share these rules (OeoWeapons.zs, OerWeapons.zs)
	clearscope bool IsShotgun() { return Magazine() == 2; }
	clearscope bool IsRifle() { return Magazine() == 5; }

	// GunAttack: `pellets` rays up to `spread` degrees off, each rand % mod * mul + add
	action void A_OeoShoot(int pellets, double spread, int mod, int mul, int add)
	{
		if (invoker.Magazine() > 0) { invoker.loaded = max(0, invoker.loaded - (pellets > 12 ? 2 : 1)); }
		else if (invoker.Ammo1) { invoker.Ammo1.Amount = max(0, invoker.Ammo1.Amount - 1); }
		invoker.both = pellets > 12;
		A_StartSound(invoker.AttackSound, CHAN_WEAPON);
		for (int i = 0; i < pellets; i++)
		{
			int dmg = (GameHandler.WolfRandom() % mod) * mul + add;
			A_FireBullets(spread > 0 ? frandom(-spread, spread) : 0, 0, 1, dmg, "WolfPuff", FBF_NORANDOM | FBF_EXPLICITANGLE);
		}
		if (player && !(player.cheats & CF_NOTARGET)) { A_AlertMonsters(); }
	}

	action state A_OeoRefire(StateLabel to)
	{
		if (!player || !(player.cmd.buttons & BT_ATTACK)) { return null; }
		if (invoker.Magazine() > 0 ? invoker.loaded <= 0 : !(invoker.Ammo1 && invoker.Ammo1.Amount > 0)) { return null; }
		return ResolveState(to);
	}

	// which reload: the shotgun loads two shells (12), tops up one already loaded (13) or
	// loads its last shell (14)
	action state A_OeoReloadSequence()
	{
		if (invoker.loaded >= invoker.Magazine() || !invoker.Ammo1 || invoker.Ammo1.Amount <= 0) { return ResolveState("Ready"); }
		if (invoker.IsShotgun())
		{
			invoker.reloadseq = invoker.loaded == 1 ? 13 : invoker.Ammo1.Amount >= 2 ? 12 : 14;
			if (invoker.reloadseq == 13) { return ResolveState("R13"); }
			if (invoker.reloadseq == 12) { return ResolveState("R12"); }
			return ResolveState("R14");
		}
		return null;
	}

	action void A_OeoLoad()
	{
		if (!invoker.Ammo1) { return; }
		int cap = invoker.Magazine();
		if (invoker.IsRifle() && invoker.loaded < 1) { cap = 4; }
		if (invoker.IsShotgun() && invoker.reloadseq == 14) { cap = min(2, invoker.loaded + 1); }
		int n = min(cap - invoker.loaded, invoker.Ammo1.Amount);
		if (n <= 0) { return; }
		invoker.both = false;
		invoker.loaded += n;
		invoker.Ammo1.Amount -= n;
	}

	action void A_OeoUnscope()
	{
		if (invoker.scoped) { invoker.scoped = false; A_ZoomFactor(1.0, ZOOM_INSTANT); }
	}

	// attack 9 (0x41808c): a wire fence straight ahead opens, else a stab for rand / 10
	action void A_OeoCutWire()
	{
		let m = OeoMission.Get();
		if (m && m.CutComm(self)) { A_StartSound(OriginsSounds.GameSound("door/classic/open"), CHAN_WEAPON); return; }
		Vector2 ahead = pos.xy + AngleToVector(angle, 48);
		BlockThingsIterator it = BlockThingsIterator.CreateFromPos(ahead.x, ahead.y, pos.z, height, 40, false);
		while (it.Next())
		{
			Actor mo = it.thing;
			if (!(mo is "OeoFlatStatic") || !mo.FindState("Cut") || !mo.bSOLID) { continue; }
			if ((mo.pos.xy - ahead).Length() > 48) { continue; }
			mo.SetStateLabel("Cut");
			mo.bSOLID = false;
			A_StartSound(OriginsSounds.GameSound("door/classic/open"), CHAN_WEAPON);
			return;
		}
		A_WolfPunch(GameHandler.WolfRandom() / 10, true, CPF_NOTURN, "WolfPuff", 64);
	}
}

// Origins' own actors (OeoEnemies.zs, generated from Eisenfaust.exe's state chains)
class OeoDecorActor : Actor { Default { Radius 24; Height 64; +SOLID; } }

// barrels, lamps, the snowman, prisoners and workers: they stand (or wander) and can be
// shot; KillActor runs their death frames
class OeoObjectActor : Actor
{
	Class<Actor> leaves;
	Property Leaves: leaves;
	Default { Radius 24; Height 64; +SOLID; +SHOOTABLE; +NOBLOOD; Mass 10000; }

	// KillActor for the barrel (0x2b): above 0x81 on US_RndT nothing, else the burning
	// ground (bonus type 30) where it stood
	override void Die(Actor source, Actor inflictor, int dmgflags, Name meansofdeath)
	{
		if (leaves && GameHandler.WolfRandom() <= 0x81) { Spawn(leaves, pos); }
		bSOLID = false;
		Super.Die(source, inflictor, dmgflags, meansofdeath);
	}

	// 0x40f356: the barrel's blast (Eisenfaust.exe hurts what is within about 2.4 tiles)
	void A_OeoBlast() { A_Explode(100, 152, XF_HURTSOURCE); }
}

// Remastered's mutant prisoners (SpawnPr): shootable (flags 0x41), and shooting one is
// DeadPrisoner: "Don't shoot mutants!  Minus 1000 points!", 1000 points off, then KillActor
// runs the prisoners' death (s_grd2die)
class OeoPrisonerActor : OeoObjectActor
{
	override void Die(Actor source, Actor inflictor, int dmgflags, Name meansofdeath)
	{
		let p = source ? source.player : null;
		if (p && p.mo)
		{
			p.mo.TakeInventory("Score", 1000);
			p.mo.A_Print("Don't shoot mutants!  Minus 1000 points!");
		}
		Super.Die(source, inflictor, dmgflags, meansofdeath);
	}
}

class OeoEnemyActor : ClassicNazi
{
	Default { +SOLID; +SHOOTABLE; }
	void A_OeoBlast() { A_Explode(100, 152, XF_HURTSOURCE); }

	// KillActor places what it drops (PlaceItemType) as it dies
	override void Die(Actor source, Actor inflictor, int dmgflags, Name meansofdeath)
	{
		Super.Die(source, inflictor, dmgflags, meansofdeath);
		A_DeathDrop();
	}

	// The Angel's attack (Eisenfaust.exe A_StartAttack / A_Relaunch, as Spear's): the third
	// throw tires it out; before that, half the time it goes back to chasing
	int relaunch;
	void A_OerStartAttack() { relaunch = 0; }
	state A_OerRelaunch()
	{
		if (++relaunch == 3) { return ResolveState("Tired"); }
		if (GameHandler.WolfRandom() & 1) { return ResolveState("See"); }
		return null;
	}
}

// object class 0x3d (0x41151a types 0x3c / 0x3f), action 0x40f4aa every 12 tics: within a
// tile of BJ while he is not running (his move this frame at most 0x176f), TakeDamage of
// rand % 8
class OeoHazardActor : Actor
{
	Default { +NOBLOCKMAP; +NOGRAVITY; +NOINTERACTION; RenderStyle "None"; }

	void A_OeoHazard()
	{
		for (int i = 0; i < MAXPLAYERS; i++)
		{
			if (!playeringame[i] || !players[i].mo || players[i].mo.health <= 0) { continue; }
			let p = players[i].mo;
			if (abs(p.pos.x - pos.x) > 59.9 || abs(p.pos.y - pos.y) > 59.9) { continue; }
			if (p.vel.xy.Length() > 11.7) { continue; }
			if (p.player.cheats & (CF_GODMODE | CF_GODMODE2)) { continue; }
			p.DamageMobj(self, self, GameHandler.WolfRandom() % 8, 'None');
		}
	}
}

// Origins' missions (Eisenfaust.exe): Cmd_Use on a wall in front of BJ
// - wall 11 seen facing north/south, 19 facing east/west (both become wall 0x4a) and 80
//   (wall 0x53): with TNT carried,
//   PlantTNT, "Planted TNT! (%d / %d)"; the level counts the TNT lying in it (bonus type 47)
// - (facing north/south) wall 79, the ammo locker: 16 bullets, 30 belt, 10 rifle rounds (to 200 / 400 / 50),
//   "Got some ammo." or "Don't need ammo."; wall 81, the health locker: 50 health below 100,
//   "Got 50 health."; both become wall 0x24
// - the wire cutters on a comm matrix (wall 0x4b, counted at SetupGameLevel) leave wall
//   0x4c: "%d comm matrixes remaining"
// - plane-1 509 ends the level only with all TNT placed and all comm matrices cut
class OeoMission : EventHandler
{
	int tntneeded, tntplaced, commneeded, commcut;

	static OeoMission Get() { return OeoMission(EventHandler.Find("OeoMission")); }

	override void WorldLoaded(WorldEvent e)
	{
		if (e.IsSaveGame || !RaycastTcGame.IsOrigins(RaycastTcGame.CurrentFamily())) { return; }
		tntneeded = tntplaced = commneeded = commcut = 0;
		ParsedMap pm = RaycastTcGame.CurrentMap();
		if (pm) { for (int i = 0; i < pm.planes[0].Size(); i++) { if (pm.planes[0][i] == 0x4b) { commneeded++; } } }
		// leaving a level (Eisenfaust.exe 0x416fb5) takes the wire cutters and the coat's warmth
		for (int i = 0; i < MAXPLAYERS; i++)
		{
			if (!playeringame[i] || !players[i].mo) { continue; }
			let p = players[i].mo;
			static const Name gone[] = { 'OeoWireCutters', 'OerWireCutters', 'OeoWireCuttersOwned', 'OeoCoat' };
			for (int g = 0; g < gone.Size(); g++)
			{
				let it = p.FindInventory(gone[g]);
				if (!it) { continue; }
				if (p.player.ReadyWeapon == it) { p.player.PendingWeapon = Weapon(p.FindInventory(OeoBonus.W("Knife"))); }
				p.RemoveInventory(it);
				it.Destroy();
			}
		}
	}

	override void WorldThingSpawned(WorldEvent e)
	{
		let b = OeoBonus(e.Thing);
		if (b && b.kind == 'tnt' && level.maptime < 2) { tntneeded++; }
	}

	override void WorldTick()
	{
		if (!RaycastTcGame.IsOrigins(RaycastTcGame.CurrentFamily())) { return; }
		for (int i = 0; i < MAXPLAYERS; i++)
		{
			if (!playeringame[i] || !players[i].mo || players[i].mo.health <= 0) { continue; }
			if ((players[i].cmd.buttons & BT_USE) && !(players[i].oldbuttons & BT_USE)) { Use(players[i].mo); }
		}
	}

	// Cmd_Use's elevatorok: BJ faces east or west
	static bool FacingEastWest(Actor p) { double a = abs(Actor.Normalize180(p.angle)); return a < 45 || a >= 135; }

	static Vector2, int WallAhead(Actor p)
	{
		ParsedMap pm = RaycastTcGame.CurrentMap();
		if (!pm) { return (0, 0), -1; }
		double a = Actor.Normalize180(p.angle);
		double snapped = a >= -45 && a < 45 ? 0 : a >= 45 && a < 135 ? 90 : a >= -135 && a < -45 ? -90 : 180;
		Vector2 g = ParsedMap.CoordsToGrid(p.pos.xy + Actor.AngleToVector(snapped, 64));
		int x = int(g.x), y = int(g.y);
		if (x < 0 || y < 0 || x >= pm.width || y >= pm.height) { return (0, 0), -1; }
		return (x, y), pm.planes[0][y * pm.width + x];
	}

	// a wall tile takes another wall's pictures: the sides facing open tiles
	static void SetWall(Vector2 g, int code)
	{
		ParsedMap pm = RaycastTcGame.CurrentMap();
		if (!pm) { return; }
		pm.planes[0][int(g.y) * pm.width + int(g.x)] = code;
		Sector sec = level.PointInSector(ParsedMap.GridToCoords(g + (0.5, 0.5)));
		if (!sec) { return; }
		for (int l = 0; l < sec.lines.Size(); l++)
		{
			Line ln = sec.lines[l];
			TextureID tex = pm.GetTexture(g, ln);
			if (!tex.IsValid()) { continue; }
			for (int s = 0; s < 2; s++)
			{
				if (ln.sidedef[s] && ln.sidedef[s].sector != sec)
				{
					ln.sidedef[s].SetTexture(Side.mid, tex);
					ln.sidedef[s].SetTexture(Side.bottom, tex);
					ln.sidedef[s].SetTexture(Side.top, tex);
				}
			}
		}
	}

	static void Say(Actor p, String text) { if (p.player == players[consoleplayer]) { Console.MidPrint(null, text); } }

	void Use(Actor p)
	{
		Vector2 g; int code;
		[g, code] = WallAhead(p);
		bool ew = FacingEastWest(p);
		// TNT goes on wall 11 facing north/south, wall 19 facing east/west, wall 80 any way
		if ((code == 11 && !ew) || (code == 19 && ew) || code == 80)
		{
			if (p.CountInv("OeoTNT") <= 0 || tntplaced > 23) { return; }
			p.TakeInventory("OeoTNT", 1);
			tntplaced++;
			SetWall(g, code == 80 ? 0x53 : 0x4a);
			p.A_StartSound(OriginsSounds.GameSound("pickups/ammo"), CHAN_ITEM);
			Say(p, String.Format("Planted TNT! (%d / %d)", tntplaced, tntneeded));
		}
		else if (code == 79 && !ew)
		{
			bool got = false;
			static const Name ammo[] = { 'OeoBullets', 'OeoBelt', 'OeoRifleAmmo' };
			static const int add[] = { 16, 30, 10 };
			static const int cap[] = { 200, 400, 50 };
			for (int i = 0; i < 3; i++)
			{
				int have = p.CountInv(ammo[i]);
				int lim = OeoBonus.Limit(p, cap[i]);
				if (have < lim) { p.SetInventory(ammo[i], min(lim, have + add[i])); got = true; }
			}
			if (!got) { Say(p, "Don't need ammo."); return; }
			SetWall(g, 0x24);
			p.A_StartSound(OriginsSounds.GameSound("pickups/ammobox"), CHAN_ITEM);
			Say(p, "Got some ammo.");
		}
		else if (code == 81 && !ew)
		{
			if (p.health > 99) { return; }
			p.GiveBody(50, 100);
			SetWall(g, 0x24);
			p.A_StartSound(OriginsSounds.GameSound("pickups/medkit"), CHAN_ITEM);
			Say(p, "Got 50 health.");
		}
	}

	// the wire cutters' attack on a comm matrix (Eisenfaust.exe 0x4181ec)
	bool CutComm(Actor p)
	{
		Vector2 g; int code;
		[g, code] = WallAhead(p);
		if (code != 0x4b) { return false; }
		SetWall(g, 0x4c);
		commcut++;
		int left = commneeded - commcut;
		if (left > 1) { Say(p, String.Format("%d comm matrixes remaining", left)); }
		else if (left == 1) { Say(p, String.Format("%d comm matrix remaining", left)); }
		return true;
	}
}

class OeoObjectiveExit : RcPlayerTile
{
	bool told;
	override void Tick()
	{
		Super.Tick();
		if (!PlayerHere()) { told = false; return; }
		let m = OeoMission.Get();
		String why;
		if (m && m.tntplaced < m.tntneeded) { why = String.Format("You need to place all of the TNT! (%d / %d)", m.tntplaced, m.tntneeded); }
		else if (m && m.commcut < m.commneeded) { why = String.Format("You must cut all of the comm matrixes! (%d / %d)", m.commcut, m.commneeded); }
		if (why.Length())
		{
			if (!told) { OeoMission.Say(players[consoleplayer].mo, why); told = true; }
			return;
		}
		level.ExitLevel(0, false);
		Destroy();
	}
}

// Origins Remastered's breakable scenery (dj_scenery): one bullet breaks it, leaving the
// broken picture (Death state); Kind is the exe's sound kind (0, 1, 2)
class OeoBreakable : Actor
{
	int kind, flat;
	Property Kind: kind;
	// the statinfo flags as for the other statics: 1 flat east-west (0x200), 2 flat
	// north-south (0xa00), 3 a section of wall (0x4000, in the line of walls); 0 a sprite
	Property Flat: flat;
	Default { Radius 32; Height 64; Health 1; +SHOOTABLE; +NOBLOOD; +DONTTHRUST; Mass 10000; }
	override void PostBeginPlay()
	{
		Super.PostBeginPlay();
		if (!flat) { return; }
		bWALLSPRITE = true;
		bNOGRAVITY = true;
		angle = flat == 2 ? 0 : 90;
		if (flat == 3) { angle = OeoWallSection.LineAngle(pos.xy); }
	}
	override void Die(Actor source, Actor inflictor, int dmgflags, Name meansofdeath)
	{
		bSOLID = false;
		// PlayDjSceneryDieSound: the sound of its kind (SNDINFO.OER oer/scenery/<kind>)
		A_StartSound(OriginsSounds.GameSound(String.Format("scenery/%d", kind)), CHAN_BODY);
		Super.Die(source, inflictor, dmgflags, meansofdeath);
	}
}

// Origins Remastered's scientist (s_sci*: the stock enemy states; hit points
// starthitpoints[] type 21: 45 / 55 / 55 / 65): stands, patrols, chases and dies as the
// TC's guards; fires once (s_scishoot1-3: T_Shoot on the second frame)
class OerScientist : WolfModEnemy
{
	Default
	{
		Health 55;
		ClassicBase.SkillHealth 45, 55, 55, 65;
		ClassicBase.ScoreAmount 100;
		ClassicBase.BaseSprite "RSCI";
		Speed 3;
	}
	States
	{
		Missile:
			RSCI G 10 A_FaceTarget();
			RSCI H 10 Bright A_NaziShoot();
			RSCI I 10 A_FaceTarget();
			Goto Chase;
	}
}
