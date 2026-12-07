// Operation Eisenfaust: Legacy starts you with its own knife and Luger (Legacy.exe weapon
// table entries 1 and 2; tools/oelgen.py makes their classes from Editstate.wle sprites).
class OelRules : EventHandler
{
	String pendinglog; // a log page to show (read by OelLogReader)
	int logserial;
	ui int shownserial;

	// --- boss music (Legacy.exe UpdateBossMusic / ContinueMusic) ---
	int bosscount;
	Actor musicowner;
	Actor guarded;

	static void SetMusicOwner(Actor boss)
	{
		let h = OelRules(EventHandler.Find("OelRules"));
		if (h) { h.musicowner = boss; }
	}

	static Actor GuardedBoss()
	{
		let h = OelRules(EventHandler.Find("OelRules"));
		if (!h || !h.guarded || h.guarded.health <= 0) { return null; }
		return h.guarded;
	}

	static String SongFile(int n)
	{
		String f = String.Format("Music/OEL/Track%02d.ogg", n);
		return (n >= 7 && Wads.CheckNumForFullName(f) >= 0) ? f : "Music/OEL/Silence";
	}

	static void BossMusic(Actor boss, bool on, int track)
	{
		let h = OelRules(EventHandler.Find("OelRules"));
		ParsedMap pm = RaycastTcGame.CurrentMap();
		if (!h || !pm) { return; }
		if (h.musicowner && h.musicowner != boss) { return; }
		if (on)
		{
			if (++h.bosscount == 1)
			{
				let fd = RaycastFlatData(pm.extdata);
				S_ChangeMusic(SongFile(track > 0 ? track : (fd ? fd.altsong : 0)));
			}
		}
		else if (h.bosscount > 0 && --h.bosscount == 0)
		{
			S_ChangeMusic(pm.info ? pm.info.music : level.music);
		}
	}

	override void WorldThingDamaged(WorldEvent e)
	{
		if (!e.Thing || !e.Thing.player || e.Damage <= 0) { return; }
		let st = OelPlayerState.Get(e.Thing);
		if (!st) { return; }
		if (e.DamageType == 'OelMutagen') { st.TryInfect(); }
		if (e.Thing.health <= 0) { st.mutantdeath = e.DamageType == 'OelMutagen' || e.DamageType == 'OelInfection'; }
	}

	override void WorldLoaded(WorldEvent e)
	{
		if (RaycastTcGame.CurrentFamily() == "OEL") { Actor.Spawn("OelPlayerAmbience", (0, 0, 0)); }
		bosscount = 0;
		musicowner = null;
		guarded = null;
	}

	override void WorldThingSpawned(WorldEvent e)
	{
		let b = OelEnemy(e.Thing);
		if (b && b.Guarded()) { guarded = b; }
	}

	// Legacy: logs/log<episode><floor><name>.wl6; nothing happens when the floor has none
	static void ShowLog(String name)
	{
		let h = OelRules(EventHandler.Find("OelRules"));
		ParsedMap pm = RaycastTcGame.CurrentMap();
		if (!h || !pm) { return; }
		int floor = pm.mapnum - RaycastTcGame.MapBase("OEL");
		String path = String.Format("Data/OEL/Logs/Log1%d%s.wl6", floor, name);
		if (Wads.CheckNumForFullName(path) < 0) { return; }
		h.pendinglog = path;
		h.logserial++;
	}

	override void UiTick()
	{
		if (logserial != shownserial && gamestate == GS_LEVEL)
		{
			shownserial = logserial;
			Menu.SetMenu("OelLogReader");
		}
	}

	override void PlayerRespawned(PlayerEvent e) { PlayerEntered(e); }

	override void PlayerEntered(PlayerEvent e)
	{
		if (RaycastTcGame.Playing() && RaycastTcGame.IsOrigins(RaycastTcGame.CurrentFamily()))
		{
			// Eisenfaust.exe NewGame: BJ starts captured, with the knife only and no ammo;
			// the token goes with the inventory when he dies
			let p = players[e.PlayerNumber].mo;
			if (p && !p.FindInventory("OeoFreshLife"))
			{
				p.GiveInventory("OeoFreshLife", 1);
				static const Name stock[] = { 'WolfPistol', 'WolfKnife', 'WolfMachineGun', 'WolfChaingun' };
				for (int i = 0; i < stock.Size(); i++)
				{
					let w = p.FindInventory(stock[i]);
					if (w) { p.RemoveInventory(w); w.Destroy(); }
				}
				p.SetInventory("WolfClip", 0);
				p.GiveInventory(OeoBonus.W("Knife"), 1);
				let k = Weapon(p.FindInventory(OeoBonus.W("Knife")));
				if (k) { p.player.ReadyWeapon = k; p.player.PendingWeapon = WP_NOCHANGE; p.player.SetPSprite(PSP_WEAPON, k.GetReadyState()); }
			}
			return;
		}
		if (!RaycastTcGame.Playing() || RaycastTcGame.CurrentFamily() != "OEL") { return; }
		let p = players[e.PlayerNumber].mo;
		if (!p) { return; }
		SwapWeapon(p, "WolfKnife", "OelKnife");
		if (p.FindInventory("WolfPistol"))
		{
			// Legacy starts with the Luger loaded (8) and no rounds carried (AMMO "8 0")
			SwapWeapon(p, "WolfPistol", "OelPistol");
			p.SetInventory("WolfClip", 0);
		}
	}

	// Legacy.exe CheckKeys: with a medkit and under 100 health, use one: heal 25,
	// "Used a portable medkit.", HEALTH2SND
	override void NetworkProcess(ConsoleEvent e)
	{
		if (e.Name == "oel_medkit" && RaycastTcGame.IsOrigins(RaycastTcGame.CurrentFamily()))
		{
			// Eisenfaust.exe (0x42e945): a medkit heals 25 below 100 health, else it shows the count
			let p = players[e.Player].mo;
			if (!p || p.health <= 0) { return; }
			if (p.CountInv("OeoMedkit") <= 0 || p.health > 99)
			{
				if (e.Player == consoleplayer) { Console.MidPrint(null, String.Format("Portable Medkits: %d", p.CountInv("OeoMedkit"))); }
				return;
			}
			p.TakeInventory("OeoMedkit", 1);
			p.GiveBody(25, 100);
			p.A_StartSound("pickups/medkit", CHAN_ITEM);
			if (e.Player == consoleplayer) { Console.MidPrint(null, "Used a portable medkit."); }
			return;
		}
		if (e.Name != "oel_medkit" || RaycastTcGame.CurrentFamily() != "OEL") { return; }
		let p = players[e.Player].mo;
		if (!p || p.health <= 0 || p.health >= 100 || p.CountInv("OelMedkit") <= 0) { return; }
		p.TakeInventory("OelMedkit", 1);
		p.GiveBody(25, 100);
		p.A_StartSound("oel/health2snd", CHAN_ITEM);
		if (e.Player == consoleplayer) { Console.MidPrint(null, "Used a portable medkit."); }
	}

	private void SwapWeapon(Actor p, Class<Weapon> oldCls, Class<Weapon> newCls)
	{
		let oldW = p.FindInventory(oldCls);
		if (!oldW || p.FindInventory(newCls)) { return; }
		bool wasReady = p.player && (p.player.ReadyWeapon == oldW || p.player.PendingWeapon == oldW);
		p.GiveInventory(newCls, 1);
		p.RemoveInventory(oldW);
		oldW.Destroy();
		if (wasReady && p.player)
		{
			let nw = Weapon(p.FindInventory(newCls));
			if (nw) { p.player.ReadyWeapon = nw; p.player.PendingWeapon = WP_NOCHANGE; p.player.SetPSprite(PSP_WEAPON, nw.GetReadyState()); }
		}
	}
}

// --- Villagers, tome pedestals and their log pages -------------------------------------
// Legacy.exe A_VillagerStart: a villager's type is the floor code under it minus 107:
// 0 arms crossed slouch, 1 arms crossed shrug, 2 arms down unsure, 3 arms down answering,
// 4 arms down refusing, 5 grey. Using one (OB_CheckUsed in its Think) plays its response
// (types 2-4) and then A_VillagerFinishResponse opens the log page
// logs/log<episode><floor><name>.wl6 (LogDiscScreens), staged as Data/OEL/Logs.
class OelVillagerBase : Actor
{
	int vtype;
	bool busy;
	static const String logs[] = { "villager_armscrossed_slouch", "villager_armscrossed_shrug", "villager_armsdown_unsure", "villager_armsdown_answering", "villager_armsdown_refusing", "villager_grey" };

	Default { Radius 24; Height 56; +SOLID; +USESPECIAL; }

	override void PostBeginPlay()
	{
		Super.PostBeginPlay();
		int t;
		TileInfo tile;
		[t, tile] = MapHandler.TileAt(pos.xy);
		vtype = (t >= 107 && t <= 112) ? t - 107 : 0;
		if (vtype == 0) { SetStateLabel("Idle0"); }
		else if (vtype == 1) { SetStateLabel("Idle1"); }
		else if (vtype == 5) { SetStateLabel("Grey"); }
		else { SetStateLabel("Stand"); }
	}

	override bool Used(Actor user)
	{
		if (busy || !user || !user.player) { return false; }
		if (vtype >= 2 && vtype <= 4)
		{
			busy = true;
			if (vtype == 2) { SetStateLabel("Resp2"); }
			else if (vtype == 3) { SetStateLabel("Resp3"); }
			else { SetStateLabel("Resp4"); }
		}
		else { OelRules.ShowLog(logs[vtype]); }
		return true;
	}

	void A_OelVillagerLog()
	{
		OelRules.ShowLog(logs[vtype]);
		busy = false;
	}
}

// A tome pedestal (bonus usePickup): using it gives its points and opens its log page once
class OelLogPedestal : Actor
{
	String logname;
	int points;
	bool consumed;
	Default { Radius 24; Height 56; +SOLID; +USESPECIAL; }
	override bool Used(Actor user)
	{
		if (consumed || !user || !user.player) { return false; }
		consumed = true;
		if (points > 0) { user.GiveInventory("Score", points); }
		A_StartSound("oel/bonus4snd", CHAN_ITEM);
		OelRules.ShowLog(logname);
		return true;
	}
}

class OelLogReader : WolfModReadThis
{
	override void Configure()
	{
		Super.Configure();
		let h = OelRules(EventHandler.Find("OelRules"));
		helpfile = h ? h.pendinglog : "";
		prefix = "OELV";
		edgepic = 3;
		music = "";
	}
}

// --- Wire fences: Legacy.exe Player_UseWireCutters swaps the fence you face for the open one
class OelWireCutterBase : OelWeapon
{
	action void A_OelCutWire()
	{
		FTranslatedLineTarget t;
		Vector2 ahead = pos.xy + AngleToVector(angle, 48);
		BlockThingsIterator it = BlockThingsIterator.CreateFromPos(ahead.x, ahead.y, pos.z, height, 40, false);
		while (it.Next())
		{
			Actor mo = it.thing;
			String cn = mo.GetClassName();
			if (cn != "OelStat358" && cn != "OelStat359") { continue; }
			if ((mo.pos.xy - ahead).Length() > 48) { continue; }
			Actor open = Spawn(cn == "OelStat358" ? "OelStat356" : "OelStat357", mo.pos);
			if (open) { open.angle = mo.angle; }
			mo.Destroy();
			A_StartSound("oel/cutfencingsnd", CHAN_WEAPON);
			A_StartSound("oel/usewirecutterssnd", CHAN_AUTO);
			return;
		}
		A_WolfPunch(GameHandler.WolfRandom() >> 4, true, CPF_NOTURN, "WolfPuff", 64);
	}
}

// Legacy.exe infection (TakeSpecialDamage, Player_UpdateInfection, Player_UseCyringe):
// a mutagen hit (needles, mutant bites: damage type 3) infects half the time unless the
// player is infected already or still immune; the infection takes 1 health every 60
// Legacy tics until the syringe cures it. Injecting (cured or not) gives 60 s of
// immunity. Dying of mutagen or the infection shows the mutated dead face (110), the
// gatling pickup the grin (109, while GETGATLINGSND plays).
class OelPlayerState : Inventory
{
	bool infected;
	int immune, ticker, grin;
	bool mutantdeath;

	Default { +INVENTORY.UNDROPPABLE; +INVENTORY.UNTOSSABLE; Inventory.MaxAmount 1; }

	static OelPlayerState Get(Actor mo)
	{
		if (!mo) { return null; }
		let st = OelPlayerState(mo.FindInventory("OelPlayerState"));
		if (!st) { st = OelPlayerState(mo.GiveInventoryType("OelPlayerState")); }
		return st;
	}

	void TryInfect()
	{
		if (infected || immune > 0 || random(0, 255) > 127) { return; }
		infected = true;
		ticker = 0;
		let syr = OelWeapon(owner.FindInventory("OelSyringeGun"));
		bool cure = syr && owner.CountInv("OelAntidote") > 0;
		owner.A_Print(cure ? "You are infected! Use the syringe!" : "You are infected! Find the antidote!");
		owner.A_StartSound("oel/infectedsnd", CHAN_AUTO, CHANF_UI | CHANF_LOCAL);
	}

	void Inject()
	{
		if (infected)
		{
			owner.A_Print("You are cured of the infection!");
			owner.A_StartSound("oel/injectcuresnd", CHAN_AUTO, CHANF_LOCAL);
			infected = false;
		}
		else { owner.A_StartSound("oel/injectsnd", CHAN_AUTO, CHANF_LOCAL); }
		immune = 4200 / 2; // 0x1068 Legacy tics (70 Hz)
	}

	override void DoEffect()
	{
		Super.DoEffect();
		if (!owner || owner.health <= 0) { infected = false; immune = 0; return; }
		if (immune > 0) { immune--; }
		if (infected && ++ticker >= 30) // 60 Legacy tics
		{
			ticker = 0;
			owner.DamageMobj(null, null, 1, 'OelInfection', DMG_NO_ARMOR | DMG_THRUSTLESS | DMG_NO_PAIN);
		}
	}
}

class OelSyringeBase : OelWeapon
{
	action void A_OelInject()
	{
		let st = OelPlayerState.Get(self);
		if (st) { st.Inject(); }
		if (invoker.Ammo1) { invoker.Ammo1.Amount = max(0, invoker.Ammo1.Amount - 1); }
	}
}

// what a used bonus leaves behind (Legacy.exe GetBonus usedSprite: the picture's B frame)
class OelUsedStatic : Actor
{
	Default { +NOINTERACTION; }
	States { Spawn: TNT1 A -1; Stop; }
}

class OeoFreshLife : Inventory { Default { +Inventory.UNTOSSABLE; Inventory.MaxAmount 1; } }
