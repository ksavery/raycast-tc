// Reusable dynamic-lighting & distance-shading handler for Wolf3D-TC mods.
// Subclass and override Active(), ShadeCVarName(), IsEmitter(), and ApplyLight().
//
// The TC's own lamps (FloorLamp, HangingChandelier, GreenCeilingLight and their
// Red/Lost subclasses) already light themselves through Game.AttachLight with a
// white spot pointing down. Those are handled here, not by subclasses: they keep
// the TC's light and only get a soft second "Boost" light (as AReyeP does), so
// the mod never replaces them with a big tinted point light. IsEmitter() and
// ApplyLight() are for the mod's own torches, lamps and fires.
class WolfModLighting : EventHandler
{
	const SHADEBASE = 24;
	const SHADEDARK = 64;
	const DIMFORLAMPS = 56;

	Array<Actor> emitters;
	bool scanned;
	int dimmed;
	bool lastLightsOn;

	override void OnRegister()
	{
		SetOrder(110);
	}

	virtual bool Active() { return true; }
	virtual String ShadeCVarName() { return "wolfmod_shadestrength"; }
	virtual bool IsEmitter(Actor mo) { return false; }
	virtual void ApplyLight(Actor mo) {}

	// Ceiling lamps whose sprite has the pool of light they cast drawn on the floor in
	// its bottom rows (59-63, nothing between the lamp and it): a dynamic light lights
	// the real floor, so with lights on rows POOLTOP-63 of these sprites are cleared, and
	// the game's art is redrawn when they go off (as areyep-tc and bjrowan-tc do).
	// Space-separated sprite names for the game being played, and its data set.
	virtual String PoolSprites() { return ""; }
	virtual String PoolDataSet() { return ""; }
	const POOLTOP = 40;
	bool poolsgone;

	void UpdatePools(bool want)
	{
		if (!want && !poolsgone) { return; }
		String names = PoolSprites();
		if (!names.Length()) { return; }
		poolsgone = want;
		if (want)
		{
			Array<String> list;
			names.Split(list, " ", TOK_SKIPEMPTY);
			for (int i = 0; i < list.Size(); i++)
			{
				Canvas cv = TexMan.GetCanvas(list[i], TexMan.Type_Any);
				if (cv) { cv.Dim(0x0, 0.0, 0, POOLTOP, 64, 64 - POOLTOP, overwritealpha:true); }
			}
			return;
		}
		GraphicsHandler graphics = GraphicsHandler.Get();
		String dataset = PoolDataSet();
		if (graphics && dataset.Length()) { graphics.ParseGraphics(dataset); }
	}

	override void WorldLoaded(WorldEvent e)
	{
		scanned = false;
		poolsgone = false; // a new level, or a load, draws the art afresh
		if (!e.IsSaveGame)
		{
			dimmed = 0;
			Scan();
		}
	}

	static bool IsTCLamp(Actor mo)
	{
		return mo is "FloorLamp" || mo is "HangingChandelier" || mo is "GreenCeilingLight";
	}

	bool Tracks(Actor mo) { return mo && (IsTCLamp(mo) || IsEmitter(mo)); }

	void Light(Actor mo)
	{
		if (IsTCLamp(mo) && !IsEmitter(mo)) { TCLampBoost(mo); }
		else { ApplyLight(mo); }
	}

	// A plain second light on the TC's lamps so a lit room reads as lit (their
	// own white spot light stays as the TC set it up)
	static void TCLampBoost(Actor mo)
	{
		bool red = mo is "RedCeilingLight" || mo is "RedCeilingLightLost";
		bool floor = mo is "FloorLamp";
		int clr = red ? 0xFF9080 : (mo is "GreenCeilingLight" ? 0xD0FFD0 : 0xFFF0C0);
		Boost(mo, floor ? 40 : 56, clr, floor ? 36 : 54);
	}

	override void WorldThingSpawned(WorldEvent e)
	{
		if (!Active() || !Tracks(e.Thing)) { return; }
		emitters.Push(e.Thing);
		Light(e.Thing);
	}

	override void WorldTick()
	{
		if (!Active()) { return; }
		if (!scanned) { Scan(); }

		UpdateSectorLighting();
		LightSpot();

		bool lightsOn = GameExtension.LightsOn();
		bool toggled = lightsOn != lastLightsOn;
		if (!toggled && level.maptime % GameTicRate) { return; }
		lastLightsOn = lightsOn;
		UpdatePools(lightsOn); // each second: the TC redraws a game's art when it activates it

		for (int i = emitters.Size() - 1; i >= 0; i--)
		{
			if (!emitters[i]) { emitters.Delete(i); continue; }
			Light(emitters[i]);
		}
	}

	// +wolfmod_test lightspot: for README before/after shots. Removes the enemies,
	// then stands the player a few tiles from the densest visible cluster of
	// lamps, facing it, so g_dynamiclights 0/1 captures show the lighting.
	bool spotdone;

	override void WorldUnloaded(WorldEvent e) { spotdone = false; }

	void LightSpot()
	{
		CVar cv = CVar.FindCVar("wolfmod_test");
		if (spotdone || !cv || cv.GetString().Left(9) != "lightspot" || level.maptime < 20) { return; }
		spotdone = true;
		// "lightspot:Prefix" only considers emitters whose class name starts with Prefix
		String want = cv.GetString().Mid(10);

		let p = players[consoleplayer].mo;
		if (!p) { return; }

		ThinkerIterator it = ThinkerIterator.Create("Actor");
		Actor mo;
		while (mo = Actor(it.Next())) { if (mo.bISMONSTER) { mo.Destroy(); } }

		Actor best;
		int bestscore = -1;
		for (int i = 0; i < emitters.Size(); i++)
		{
			Actor e = emitters[i];
			if (!e) { continue; }
			String ecn = e.GetClassName();
			if (want.Length() && !(ecn.Left(want.Length()) ~== want)) { continue; }
			int score = 0;
			for (int j = 0; j < emitters.Size(); j++)
			{
				Actor o = emitters[j];
				if (o && o != e && e.Distance2D(o) < 384 && e.CheckSight(o, SF_IGNOREVISIBILITY)) { score++; }
			}
			if (score > bestscore) { bestscore = score; best = e; }
		}
		if (!best) { console.printf("WOLFMODTEST lightspot FAIL no lamps"); return; }

		// Stand about two and a half tiles from the lamp, in whichever of eight
		// directions has room and a clear view of it
		static const double dists[] = { 160, 192, 128, 224, 96, 256 };
		Vector3 home = p.Pos;
		double bestang = 0, bestdist = 0;
		int bestrank = 99;
		for (int a = 0; a < 360; a += 45)
		{
			for (int k = 0; k < dists.Size() && k < bestrank; k++)
			{
				Vector3 at = (best.Pos.XY + (cos(a), sin(a)) * dists[k], best.floorz);
				p.SetOrigin(at, false);
				if (p.CheckPosition(at.XY) && p.CheckSight(best, SF_IGNOREVISIBILITY))
				{
					bestrank = k; bestdist = dists[k]; bestang = a;
					break;
				}
			}
		}
		if (bestdist <= 0) { p.SetOrigin(home, false); console.printf("WOLFMODTEST lightspot FAIL no room"); return; }

		Vector3 at = (best.Pos.XY + (cos(bestang), sin(bestang)) * bestdist, best.floorz);
		p.SetOrigin(at, false);
		p.Angle = bestang + 180;
		p.Pitch = 0;
		p.Vel = (0, 0, 0);
		console.printf("WOLFMODTEST lightspot PASS %s cluster=%d at %d,%d lights=%d", best.GetClassName(), bestscore, int(at.x), int(at.y), GameExtension.LightsOn());
	}

	double ShadingSlider()
	{
		CVar cv = CVar.GetCVar(ShadeCVarName(), players[consoleplayer]);
		return cv ? cv.GetFloat() : 1.0;
	}

	int TargetDim()
	{
		double strength = clamp(ShadingSlider(), 0.0, 2.0);
		int shade = int(SHADEBASE * min(strength, 1.0) + max(strength - 1.0, 0.0) * SHADEDARK);
		return shade + (GameExtension.LightsOn() ? DIMFORLAMPS : 0);
	}

	void UpdateSectorLighting()
	{
		int target = TargetDim();
		if (target == dimmed) { return; }
		int delta = target - dimmed;
		for (int s = 0; s < level.sectors.Size(); s++)
		{
			Sector sec = level.sectors[s];
			sec.SetLightLevel(clamp(sec.lightlevel - delta, 0, 255));
		}
		dimmed = target;
	}

	void Scan()
	{
		scanned = true;
		emitters.Clear();
		if (!Active()) { return; }

		UpdateSectorLighting();
		lastLightsOn = GameExtension.LightsOn();

		ThinkerIterator it = ThinkerIterator.Create("Actor");
		Actor mo;
		while (mo = Actor(it.Next()))
		{
			if (!Tracks(mo)) { continue; }
			emitters.Push(mo);
			Light(mo);
		}
	}

	static void Boost(Actor mo, int radius, Color clr, double z)
	{
		if (GameExtension.LightsOn()) { mo.A_AttachLight("Boost", DynamicLight.PointLight, clr, radius, 0, 0, (0, 0, z)); }
		else { mo.A_RemoveLight("Boost"); }
	}

	static void Dark(Actor mo)
	{
		mo.A_RemoveLight("Light");
		mo.A_RemoveLight("DownLight");
		mo.A_RemoveLight("Boost");
	}
}
