// Headless smoke-test handler for automated verification via tools/headless.sh.
//   +wolfmod_test smoke   map loaded + a census; FAILs when nothing spawned or
//                         a pickup/solid static has no sprite (a bad frame reference)
//   +wolfmod_test census  the same, plus a count of every spawned class
//   +wolfmod_test boss:<Class>  spawns the class in front of the player (who can't be hurt),
//                         logs the states it goes through and what it fires for 20 seconds,
//                         then kills it: the score it gives and what it drops
class WolfModSmokeTest : EventHandler
{
	bool reported;
	Actor boss;
	int bossstart, bossscore, see, missile, tired, shots;
	Array<String> fired;

	override void WorldLoaded(WorldEvent e)
	{
		reported = false;
		boss = null;
		coldstart = 0;
	}

	override void WorldThingDamaged(WorldEvent e)
	{
		CVar cv = CVar.FindCVar("wolfmod_test");
		if (!cv || cv.GetString() != "cold" || !e.thing || !e.thing.player) { return; }
		console.printf("WOLFMODTEST cold hurt %d by %s/%s type %s health=%d t=%d", e.damage,
			e.damagesource ? e.damagesource.GetClassName() : 'none', e.inflictor ? e.inflictor.GetClassName() : 'none',
			e.damagetype, e.thing.health, level.maptime - 35);
	}

	override void WorldThingSpawned(WorldEvent e)
	{
		if (!boss || !e.thing || e.thing.target != boss || !e.thing.bMISSILE) { return; }
		shots++;
		String cn = e.thing.GetClassName();
		if (fired.Find(cn) == fired.Size()) { fired.Push(cn); }
	}

	void BossTick(String cls)
	{
		PlayerPawn p = players[consoleplayer].mo;
		if (!p) { return; }
		if (!bossstart)
		{
			bossstart = level.maptime;
			p.player.cheats |= CF_GODMODE;
			Vector3 at = p.Vec3Angle(160, p.angle);
			boss = Actor.Spawn(cls, (at.xy, p.floorz));
			if (!boss) { console.printf("WOLFMODTEST boss FAIL no class %s", cls); bossstart = -1; return; }
			boss.A_Face(p);
			boss.target = p;
			boss.SetStateLabel("See");
			console.printf("WOLFMODTEST boss spawned %s health=%d", cls, boss.health);
			return;
		}
		if (bossstart < 0 || !boss) { return; }
		if (boss.health > 0)
		{
			if (boss.InStateSequence(boss.curstate, boss.ResolveState("See"))) { see++; }
			if (boss.InStateSequence(boss.curstate, boss.ResolveState("Missile"))) { missile++; }
			let t = boss.FindState("Tired");
			if (t && boss.InStateSequence(boss.curstate, t)) { tired++; }
			if (level.maptime - bossstart == 700)
			{
				String f;
				for (int i = 0; i < fired.Size(); i++) { f.AppendFormat(" %s", fired[i]); }
				console.printf("WOLFMODTEST boss tics see=%d missile=%d tired=%d shots=%d fired:%s", see, missile, tired, shots, f);
				bossscore = p.CountInv("Score");
				boss.DamageMobj(null, p, boss.health + 10000, 'None');
			}
			return;
		}
		if (level.maptime - bossstart == 760)
		{
			String drops;
			ThinkerIterator it = ThinkerIterator.Create("Inventory");
			Inventory inv;
			while (inv = Inventory(it.Next()))
			{
				if (!inv.owner && inv.Distance2D(boss) < 64) { drops.AppendFormat(" %s", inv.GetClassName()); }
			}
			console.printf("WOLFMODTEST boss dead score+%d drops:%s state=%s", p.CountInv("Score") - bossscore, drops,
				boss.curstate ? "ok" : "none");
			bossstart = -1;
		}
	}

	// +wolfmod_test cold (an Origins map with cold and a freezing blast): the player stands on
	// a cold tile 10 seconds without the coat, 10 with it, then 10 tics in a blast
	int coldstart, coldhealth;
	void Put(PlayerPawn p, int at)
	{
		Vector2 c = ParsedMap.GridToCoords((at % 64, at / 64)); // the tile centre
		p.SetOrigin((c, 0), false);
		p.SetOrigin((c, p.floorz), false);
		p.vel = (0, 0, 0);
	}
	void ColdTick()
	{
		PlayerPawn p = players[consoleplayer].mo;
		ParsedMap pm = RaycastTcGame.CurrentMap();
		let fd = pm ? RaycastFlatData(pm.extdata) : null;
		if (!p || !fd || coldstart < 0) { return; }
		int cold = -1, blast = -1;
		for (int i = 0; i < fd.flats.Size() && i < 4096; i++)
		{
			int code = fd.flats[i];
			if (cold < 0 && (((code >> 8) == 0xaf && (code & 0xff) != 0xaf) || code == 0xfafa) && pm.planes[0][i] >= 106 && pm.planes[1][i] != 341) { cold = i; }
			if (blast < 0 && pm.planes[1][i] == 341) { blast = i; }
		}
		int t = level.maptime - 35;
		if (t == 0)
		{
			if (cold < 0) { console.printf("WOLFMODTEST cold FAIL no cold tile"); coldstart = -1; return; }
			p.TakeInventory("OeoCoat", 0x7FFFFFFF);
			p.player.cheats &= ~(CF_GODMODE | CF_GODMODE2);
			p.A_SetHealth(100);
			// the map's enemies would shoot the player: only the cold may hurt them here
			ThinkerIterator it = ThinkerIterator.Create("Actor");
			Actor mo;
			while (mo = Actor(it.Next())) { if (mo.bISMONSTER) { mo.Destroy(); } }
			Put(p, cold);
		}
		else if (t < 700 && t % 35 == 0) { Put(p, cold); }
		if (t > 0 && t < 700 && t % 70 == 0) { console.printf("WOLFMODTEST cold t=%d health=%d coat=%d", t, p.health, p.CountInv("OeoCoat")); }
		if (t == 350)
		{
			console.printf("WOLFMODTEST cold nocoat health=%d", p.health);
			p.A_SetHealth(100);
			p.GiveInventory("OeoCoat", 600);
		}
		else if (t == 700)
		{
			console.printf("WOLFMODTEST cold coat health=%d coat=%d", p.health, p.CountInv("OeoCoat"));
			p.TakeInventory("OeoCoat", 0x7FFFFFFF);
			p.A_SetHealth(100);
			if (blast < 0) { console.printf("WOLFMODTEST cold no blast tile"); coldstart = -1; return; }
			Put(p, blast);
		}
		else if (t == 710)
		{
			console.printf("WOLFMODTEST cold blast health=%d", p.health);
			coldstart = -1;
		}
	}

	override void WorldTick()
	{
		CVar cv = CVar.FindCVar("wolfmod_test");
		if (cv && cv.GetString().Left(5) == "boss:" && level.maptime >= 35) { BossTick(cv.GetString().Mid(5)); return; }
		if (cv && cv.GetString() == "cold" && level.maptime >= 35) { ColdTick(); return; }
		// +wolfmod_test exit: finish the map a second in, to look at the level-end screen
		if (cv && cv.GetString() == "exit" && level.maptime == 35) { level.ExitLevel(0, false); return; }
		if (!cv || !cv.GetString().Length() || reported || level.maptime < 15) { return; }

		reported = true;
		String mode = cv.GetString();
		if (mode != "smoke" && mode != "census") { return; }

		MapHandler h = MapHandler.Get();
		String name = h && h.curmap ? h.curmap.mapname : level.MapName;
		int light = level.sectors.Size() > 0 ? level.sectors[0].lightlevel : -1;

		Array<String> classes;
		Array<int> counts;
		int total, enemies, items, broken;
		String brokenlist;
		ThinkerIterator it = ThinkerIterator.Create("Actor");
		Actor mo;
		while (mo = Actor(it.Next()))
		{
			if (mo.player || mo.bNOSECTOR) { continue; }
			total++;
			if (mo.bISMONSTER) { enemies++; }
			if (mo is "Inventory") { items++; }
			// sprite 0 is TNT1 (invisible): fine for markers, wrong for pickups and statics
			if (mo.sprite == 0 && (mo is "Inventory" || mo.bSOLID))
			{
				broken++;
				if (broken <= 8) { brokenlist.AppendFormat(" %s", mo.GetClassName()); }
			}
			String cn = mo.GetClassName();
			int k = classes.Find(cn);
			if (k == classes.Size()) { classes.Push(cn); counts.Push(1); }
			else { counts[k]++; }
		}

		bool ok = total > 0 && broken == 0;
		console.printf("WOLFMODTEST %s %s map=%s sectors=%d light=%d actors=%d enemies=%d items=%d broken=%d%s",
			mode, ok ? "PASS" : "FAIL", name, level.sectors.Size(), light, total, enemies, items, broken, brokenlist);

		if (mode == "census")
		{
			for (int i = 0; i < classes.Size(); i++) { console.printf("WOLFMODCENSUS %s %d", classes[i], counts[i]); }
		}
	}
}
