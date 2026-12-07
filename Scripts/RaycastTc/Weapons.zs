// Each game keeps to its own weapons. The engine's "give all" (and the Wolf3D cheats that
// call it) hands out every weapon class loaded, so Origins would get Legacy's flamethrower,
// Remastered's guns and the stock Wolf3D ones, drawn with the wrong graphics. Weapons of the
// other games (and the stock ones, which the games swap for their own on entry) are taken
// away as soon as they turn up, which also cleans up saves that already carry them.
class RaycastTcWeapons : EventHandler
{
	static clearscope bool Belongs(Class<Weapon> cls, String fam)
	{
		String pre = fam == "OEO" ? "Oeo" : fam == "OER" ? "Oer" : fam == "OEL" ? "Oel" : "";
		if (!pre.Length()) { return true; } // not one of this pack's games
		String nm = cls.GetClassName();
		return nm.Left(3) ~== pre;
	}

	// The stock guards and SS (the TC's) drop the stock pistol, machine gun and clip; in the
	// Origins games those are the game's own pickups instead (OeoStat/OerStat: statinfo 26
	// clip, 27 machine gun, 28 chaingun, 55 pistol), and as in KillActor the SS leaves a clip
	// when the machine gun is already carried
	override void CheckReplacement(ReplaceEvent e)
	{
		if (e.IsFinal || !RaycastTcGame.Playing()) { return; }
		String fam = RaycastTcGame.CurrentFamily();
		if (fam != "OEO" && fam != "OER") { return; }
		String pre = fam == "OER" ? "OerStat" : "OeoStat";
		Name rep = e.Replacee.GetClassName();
		int stat = -1;
		if (rep == 'WolfClip') { stat = 26; }
		else if (rep == 'WolfMachineGun') { stat = HasOwn(fam == "OER" ? "OerMachineGun" : "OeoMachineGun") ? 26 : 27; }
		else if (rep == 'WolfChaingun') { stat = 28; }
		else if (rep == 'WolfPistol') { stat = 55; }
		if (stat < 0) { return; }
		Class<Actor> cls = String.Format("%s%03d", pre, stat);
		if (cls) { e.Replacement = cls; }
	}

	static bool HasOwn(Class<Inventory> cls)
	{
		for (int i = 0; i < MAXPLAYERS; i++)
		{
			if (playeringame[i] && players[i].mo && players[i].mo.FindInventory(cls)) { return true; }
		}
		return false;
	}

	override void WorldTick()
	{
		if (!RaycastTcGame.Playing()) { return; }
		String fam = RaycastTcGame.CurrentFamily();
		for (int i = 0; i < MAXPLAYERS; i++)
		{
			if (!playeringame[i] || !players[i].mo) { continue; }
			let p = players[i].mo;
			bool lostready = false;
			Inventory next;
			for (Inventory it = p.Inv; it; it = next)
			{
				next = it.Inv;
				let w = Weapon(it);
				if (!w || Belongs(w.GetClass(), fam)) { continue; }
				if (players[i].ReadyWeapon == w) { players[i].ReadyWeapon = null; lostready = true; }
				if (players[i].PendingWeapon == w) { players[i].PendingWeapon = WP_NOCHANGE; }
				p.RemoveInventory(w);
				w.Destroy();
			}
			if (lostready) { p.PickNewWeapon(null); }
		}
	}
}
