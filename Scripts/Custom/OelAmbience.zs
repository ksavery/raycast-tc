// Operation Eisenfaust: Legacy's ambient sound (Editstate.wle ambients, ambientSettings;
// Legacy.exe ComputeAmbientVol / AmbientDoorConnected):
// - placed emitters (type 0) and sounds attached to objects (type 4: torches, stoves,
//   drips, toilets, seagull posts, hums) fade out over 8 tiles and drop to 0.4 when no
//   line of sight reaches them (doorVisFactor); some play now and then (cemetery: every
//   10-20 s) instead of looping;
// - map-wide sounds follow the player: rain under open sky (type 1), muffled rain under a
//   roof near open sky (type 2), water near water floors (type 3, flat 185);
// - footsteps by the floor's flat (footSteps), played as the player walks.
class OelAmbientSource : Actor
{
	Sound snd;
	bool looped;
	int minperiod, maxperiod, nextplay;

	Default { +NOINTERACTION; +NOBLOCKMAP; RenderStyle "None"; }

	static OelAmbientSource Attach(Actor at, Sound s, bool loop = true, int minp = 0, int maxp = 0)
	{
		let a = OelAmbientSource(Actor.Spawn("OelAmbientSource", at.pos));
		if (!a) { return null; }
		a.snd = s;
		a.looped = loop;
		a.minperiod = minp;
		a.maxperiod = maxp;
		a.Start();
		return a;
	}

	void Start()
	{
		if (looped) { A_StartSound(snd, CHAN_BODY, CHANF_LOOPING, 1.0, 2.0); }
		else { nextplay = level.maptime + random(minperiod, maxperiod); }
	}

	double Audible()
	{
		let p = players[consoleplayer].mo;
		return (p && CheckSight(p, SF_IGNOREVISIBILITY)) ? 1.0 : 0.4;
	}

	override void Tick()
	{
		Super.Tick();
		if (!looped && maxperiod > 0 && level.maptime >= nextplay)
		{
			A_StartSound(snd, CHAN_BODY, 0, Audible(), 2.0);
			nextplay = level.maptime + random(minperiod, maxperiod);
		}
		else if (looped && level.maptime % 10 == 0) { A_SoundVolume(CHAN_BODY, Audible()); }
	}

	States { Spawn: TNT1 A -1; Stop; }
}

class OelPlayerAmbience : Actor
{
	int nextstep;
	bool rainon, coveron, wateron;
	Default { +NOINTERACTION; +NOBLOCKMAP; RenderStyle "None"; }

	// distance (map units) to the nearest tile matching, within 8 tiles; -1 if none
	double Nearest(Actor p, bool sky)
	{
		double best = -1;
		for (int dy = -8; dy <= 8; dy++)
		{
			for (int dx = -8; dx <= 8; dx++)
			{
				Vector2 at = p.pos.xy + (dx * 64, dy * 64);
				bool hit;
				if (sky) { Sector s = level.PointInSector(at); hit = s && s.GetTexture(Sector.ceiling) == skyflatnum; }
				else { hit = OelEnemy.FloorFlat(at) == 185; }
				if (!hit) { continue; }
				double d = (dx * dx + dy * dy) ** 0.5 * 64;
				if (best < 0 || d < best) { best = d; }
			}
		}
		return best;
	}

	void Loop(int chan, bool on, out bool playing, Sound s, double vol)
	{
		if (on && !playing) { A_StartSound(s, chan, CHANF_LOOPING, vol, ATTN_NONE); playing = true; }
		else if (!on && playing) { A_StopSound(chan); playing = false; }
		else if (on) { A_SoundVolume(chan, vol); }
	}

	override void Tick()
	{
		Super.Tick();
		let p = players[consoleplayer].mo;
		if (!p) { return; }
		SetOrigin(p.pos, false);
		ParsedMap pm = RaycastTcGame.CurrentMap();
		let fd = pm ? RaycastFlatData(pm.extdata) : null;
		if (!fd || fd.ext != "OEL") { return; }

		if (level.maptime % 10 == 0)
		{
			if (fd.features & 0x10)
			{
				bool under = p.CurSector && p.CurSector.GetTexture(Sector.ceiling) == skyflatnum;
				double d = under ? 0 : Nearest(p, true);
				Loop(CHAN_5, under, rainon, "oel/ambrainsnd", 1.0);
				Loop(CHAN_6, !under && d >= 0, coveron, "oel/ambraincoversnd", d >= 0 ? max(0.1, 1 - d / 512) : 0);
			}
			double w = Nearest(p, false);
			Loop(CHAN_7, w >= 0, wateron, "oel/ambwatersnd", w >= 0 ? max(0.1, 1 - w / 512) : 0);
		}

		// footsteps (not in a mecha suit, which has its own)
		if (p.vel.xy.Length() > 2 && p.pos.z <= p.floorz && level.maptime >= nextstep && !p.FindInventory("OelMechaState"))
		{
			nextstep = level.maptime + 14;
			Sound st = OelFootsteps.ForFlat(OelEnemy.FloorFlat(p.pos.xy));
			if (st) { A_StartSound(st, CHAN_BODY, 0, 0.5, ATTN_NONE); }
		}
	}

	States { Spawn: TNT1 A -1; Stop; }
}
