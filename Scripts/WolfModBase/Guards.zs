// Battle-tested Wolf3D-TC compatibility guards shared across ported mods.

// Enemy base that prevents Wolf3D-TC's LifeHandler.WorldThingDied() from calling
// A_TakeFromTarget("Score", 0) (which wipes all Score) when a 0-score enemy dies.
class WolfModEnemy : ClassicNazi
{
	override void Die(Actor source, Actor inflictor, int dmgflags, Name MeansOfDeath)
	{
		if (scoreamt == 0)
		{
			Actor prev = target;
			target = null;
			Super.Die(null, inflictor, dmgflags, MeansOfDeath);
			target = prev;
			return;
		}
		Super.Die(source, inflictor, dmgflags, MeansOfDeath);
	}
}

// Pickup base that clears stale bAlwaysPickup flags serialized in older saves.
class WolfModItem : Inventory
{
	override bool CanPickup(Actor toucher)
	{
		if (bAlwaysPickup) { bAlwaysPickup = false; }
		return Super.CanPickup(toucher);
	}
}

// Enemy-only blocker tile: sets Line.ML_BLOCKMONSTERS on its sector lines and
// removes itself so the player and projectiles pass freely while monsters stop.
class WolfModBlocker : Actor
{
	Default
	{
		+NOBLOCKMAP
		+NOGRAVITY
		+DONTSPLASH
		+NOTONAUTOMAP
	}

	void ApplyBlocker()
	{
		Sector sec = level.PointInSector(pos.xy);
		if (sec)
		{
			for (int l = 0; l < sec.lines.Size(); l++) { sec.lines[l].flags |= Line.ML_BLOCKMONSTERS; }
		}
		Destroy();
	}

	override void PostBeginPlay()
	{
		Super.PostBeginPlay();
		ApplyBlocker();
	}

	override void Tick()
	{
		ApplyBlocker();
	}
}
