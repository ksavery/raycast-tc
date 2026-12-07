// Both Origins editions play their own sounds (SNDINFO.OEO / SNDINFO.OER, staged from each
// game's VSWAP and AUDIOT by tools/stage.py, mapped by tools/origsounds.py from
// Eisenfaust.exe's digimap). The TC's actors keep the TC's sound names; on an Origins map
// every spawned thing's sounds are swapped for the game's own (oeo/<name>, oer/<name>)
// where the game has one. Scripts that play a sound by name use OriginsSounds.GameSound().
class OriginsSounds : EventHandler
{
	String ext;

	override void OnRegister() { SetOrder(-10); } // before other handlers see the things

	override void WorldLoaded(WorldEvent e)
	{
		ext = "";
		String fam = RaycastTcGame.CurrentFamily();
		if (RaycastTcGame.IsOrigins(fam)) { ext = fam.MakeLower(); }
		// things already in the world (a loaded save keeps the swapped sounds)
		if (!ext.Length() || e.IsSaveGame) { return; }
		ThinkerIterator it = ThinkerIterator.Create("Actor");
		Actor mo;
		while (mo = Actor(it.Next())) { Swap(mo); }
	}

	override void WorldThingSpawned(WorldEvent e)
	{
		if (ext.Length() && e.Thing) { Swap(e.Thing); }
	}

	// The game's own sound for a TC sound, or the TC's when the game has none
	static Sound GameSound(String name) // a name, not a Sound: names only Origins defines are none as a Sound
	{
		String fam = RaycastTcGame.CurrentFamily();
		if (!RaycastTcGame.IsOrigins(fam) || !name.Length()) { return name; }
		Sound own = fam.MakeLower() .. "/" .. name;
		return S_GetLength(own) > 0 ? own : Sound(name);
	}

	Sound Own(Sound s)
	{
		String name = s;
		if (!name.Length() || name.IndexOf("/") < 0 || name.Left(4) ~== "oeo/" || name.Left(4) ~== "oer/") { return s; }
		Sound own = ext .. "/" .. name;
		return S_GetLength(own) > 0 ? own : s;
	}

	void Swap(Actor mo)
	{
		mo.SeeSound = Own(mo.SeeSound);
		mo.AttackSound = Own(mo.AttackSound);
		mo.PainSound = Own(mo.PainSound);
		mo.DeathSound = Own(mo.DeathSound);
		mo.ActiveSound = Own(mo.ActiveSound);
		let inv = Inventory(mo);
		if (inv) { inv.PickupSound = Own(inv.PickupSound); }
	}
}
