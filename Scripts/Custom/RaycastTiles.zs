// Plane-1 markers both Eisenfaust games use (Legacy.exe Thrust; Eisenfaust.exe the same
// WSJ-style scheme): 99 VictoryTile ends the game, 100 CheckExitType ends the level (to the
// secret level when the floor there is ALTELEVATORTILE 107), 102 alerts the player's area.
// Neither game has elevator switches: these tiles are how their levels end.
class RcPlayerTile : Actor
{
	Default { +NOINTERACTION; +NOBLOCKMAP; }
	bool PlayerHere()
	{
		let p = players[consoleplayer].mo;
		if (!p || p.health <= 0) { return false; }
		Vector2 a = ParsedMap.CoordsToGrid(p.pos.xy), b = ParsedMap.CoordsToGrid(pos.xy);
		return int(a.x) == int(b.x) && int(a.y) == int(b.y);
	}
	States { Spawn: TNT1 A -1; Stop; }
}
class RcExitTile : RcPlayerTile
{
	override void Tick() { Super.Tick(); if (PlayerHere()) { level.ExitLevel(0, false); Destroy(); } }
}
class RcEndLevelTile : RcPlayerTile
{
	override void Tick()
	{
		Super.Tick();
		if (!PlayerHere()) { return; }
		ParsedMap pm = RaycastTcGame.CurrentMap();
		Vector2 g = ParsedMap.CoordsToGrid(pos.xy);
		int code = pm ? pm.planes[0][int(g.y) * pm.width + int(g.x)] : 0;
		if (code == 107) { level.SecretExitLevel(0); } else { level.ExitLevel(0, false); }
		Destroy();
	}
}
class RcAlertTile : RcPlayerTile
{
	override void Tick()
	{
		Super.Tick();
		if (!PlayerHere() || level.maptime % 4) { return; }
		let p = players[consoleplayer].mo;
		MapHandler.ActivateFloorCode(p.pos.xy, p);
	}
}
