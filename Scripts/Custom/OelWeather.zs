// Operation Eisenfaust: Legacy's rain (map feature flag 0x10, Legacy.exe DrawRain) and
// thunder (0x80, DoThunder: one of THUNDER1-3 at random intervals of up to 860 Legacy tics,
// with a flash of the open sky). Rain falls as streaks around the player wherever the
// ceiling is sky.
class OelWeather : EventHandler
{
	int nextthunder;
	int flash;
	Array<Sector> skysectors;
	Array<int> skylight;

	int Features()
	{
		ParsedMap pm = RaycastTcGame.CurrentMap();
		if (!pm) { return 0; }
		String ext = pm.extension.MakeUpper();
		if (ext != "OEL" && !RaycastTcGame.IsOrigins(ext)) { return 0; }
		let data = RaycastFlatData(pm.extdata);
		return data ? data.features : 0;
	}

	override void WorldLoaded(WorldEvent e)
	{
		skysectors.Clear();
		skylight.Clear();
		nextthunder = 70 + random(0, 430);
		flash = 0;
	}

	void FindSky()
	{
		if (skysectors.Size()) { return; }
		for (int i = 0; i < level.sectors.Size(); i++)
		{
			Sector sec = level.sectors[i];
			if (sec.GetTexture(Sector.ceiling) == skyflatnum) { skysectors.Push(sec); skylight.Push(sec.lightlevel); }
		}
	}

	override void WorldTick()
	{
		int f = Features();
		if (!(f & 0xB0) || level.maptime < 2) { return; }
		FindSky();
		PlayerPawn p = players[consoleplayer].mo;
		if (!p) { return; }

		// Eisenfaust.exe FF_SNOW (0x20, Out in the snow, Cold Feet, Brain Freeze...): flakes
		// drifting down wherever the ceiling is sky
		if (f & 0x20)
		{
			for (int k = 0; k < 10; k++)
			{
				Vector2 at = p.pos.xy + (frandom(-640, 640), frandom(-640, 640));
				Sector s = level.PointInSector(at);
				if (!s || s.GetTexture(Sector.ceiling) != skyflatnum) { continue; }
				FSpawnParticleParams snow;
				snow.color1 = 0xF0F0F8;
				snow.style = STYLE_Normal;
				snow.flags = SPF_FULLBRIGHT;
				snow.lifetime = 70;
				snow.size = 2.5;
				snow.pos = (at, s.ceilingplane.ZAtPoint(at) - 2);
				snow.vel = (frandom(-0.4, 0.4), frandom(-0.4, 0.4), -1.2);
				snow.startalpha = 1.0;
				Level.SpawnParticle(snow);
			}
		}
		if (f & 0x10)
		{
			for (int k = 0; k < 24; k++)
			{
				Vector2 at = p.pos.xy + (frandom(-640, 640), frandom(-640, 640));
				Sector s = level.PointInSector(at);
				if (!s || s.GetTexture(Sector.ceiling) != skyflatnum) { continue; }
				FSpawnParticleParams rain;
				rain.color1 = 0xA0B0C0;
				rain.style = STYLE_Add;
				rain.flags = SPF_FULLBRIGHT;
				rain.lifetime = 12;
				rain.size = 1.5;
				rain.pos = (at, s.ceilingplane.ZAtPoint(at) - 2);
				rain.vel = (0, 0, -10);
				rain.startalpha = 0.6;
				rain.fadestep = -1;
				level.SpawnParticle(rain);
			}
		}

		if (f & 0x80)
		{
			if (flash > 0)
			{
				flash--;
				for (int i = 0; i < skysectors.Size(); i++) { skysectors[i].SetLightLevel(flash > 0 ? min(255, skylight[i] + 80) : skylight[i]); }
			}
			if (--nextthunder <= 0)
			{
				nextthunder = 35 + random(0, 430); // Legacy: up to 860 of its 70 Hz tics
				static const String thunder[] = { "oel/ambthunder1snd", "oel/ambthunder2snd", "oel/ambthunder3snd" };
				S_StartSound(thunder[random(0, 2)], CHAN_AUTO, CHANF_UI, 1.0, ATTN_NONE);
				flash = 6;
			}
		}
	}
}
