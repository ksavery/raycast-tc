// Both Origins editions' cold (Eisenfaust.exe UpdateFace; Remastered's names it, 2012's
// does the same at 0x413968): Wolf3D tics are 70 a second, two to each of ours.
//
// - Out in the cold, where the floor/ceiling code under the player (plane 2) has ceiling
//   0xaf over another floor, or is 0xfafa: every 14 tics a count goes up. With the warm
//   coat on, each count takes 3 tics of its warmth; without, every fifth count is "Brrr!"
//   and Hurt1: rand & 7 health (none in god mode).
// - The freezing blasts (tile 341, plane 1: statinfo 148, a pipe's cold vapour): standing
//   in one costs 3 health a tic (TakeDamage), or 3 tics of the coat's warmth.
// - The coat (600 tics) is lost leaving a level (OeoRules). The disguise does nothing in
//   either game (Eisenfaust.exe never reads what its pickup sets), and nothing here.
class OriginsCold : EventHandler
{
	int acc, count;

	override void WorldLoaded(WorldEvent e) { acc = 0; count = 0; }

	override void WorldTick()
	{
		if (!RaycastTcGame.IsOrigins(RaycastTcGame.CurrentFamily())) { return; }
		ParsedMap pm = RaycastTcGame.CurrentMap();
		let fd = pm ? RaycastFlatData(pm.extdata) : null;
		if (!pm || pm.planes[1].Size() < 4096) { return; }
		PlayerPawn p = players[consoleplayer].mo;
		if (!p || p.health <= 0) { return; }
		Vector2 g = ParsedMap.CoordsToGrid(p.pos.xy);
		int gx = int(g.x), gy = int(g.y);
		if (gx < 0 || gy < 0 || gx >= 64 || gy >= 64) { return; }
		int at = gy * pm.width + gx;
		bool god = (p.player.cheats & CF_GODMODE) || (p.player.cheats & CF_GODMODE2);

		// the freezing blasts: every Wolf3D tic
		if (pm.planes[1][at] == 341)
		{
			int coat = p.CountInv("OeoCoat");
			if (coat > 0) { if (!god) { p.SetInventory("OeoCoat", max(0, coat - 6)); } }
			else { p.DamageMobj(null, null, 6, 'Cold'); }
		}

		acc += 2;
		if (acc <= 13) { return; }
		acc = 0;
		count++;
		int code = fd && at < fd.flats.Size() ? fd.flats[at] : 0;
		bool cold = ((code >> 8) == 0xaf && (code & 0xff) != 0xaf) || code == 0xfafa;
		if (!cold) { return; }
		int coat = p.CountInv("OeoCoat");
		if (coat > 0)
		{
			if (!god) { p.SetInventory("OeoCoat", max(0, coat - 3)); }
			return;
		}
		if (count <= 4) { return; }
		count = 0;
		if (!god)
		{
			int hurt = GameHandler.WolfRandom() & 7;
			if (hurt) { p.DamageMobj(null, null, hurt, 'Cold', DMG_NO_ARMOR); }
		}
		if (p.player == players[consoleplayer]) { Console.MidPrint(null, "Brrr!"); }
	}
}
