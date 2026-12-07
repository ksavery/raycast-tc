// Origins doors on their own locks (LockDefs 160-163): the TC builds key doors on locks 60-63,
// which this pack shares with Legacy's gold/silver/bronze/turquoise keys. Once the map is
// built, Origins' are moved up by 100, so the automap colours them like their keys. The move
// is saved with the level (moved), so a loaded game is not moved again. The TC's key list
// (GameHandler.WorldLoaded: the keys for the locks in the map, which "give all" / IDKFA hands
// out) is made from the lock numbers, so after a move, and after loading a game, the Origins
// keys of the locks 160-163 in the map are added to it.
class OriginsKeyLocks : EventHandler
{
	bool moved;
	transient bool listed;

	override void WorldTick()
	{
		if (listed) { return; }
		listed = true;
		if (!RaycastTcGame.IsOrigins(RaycastTcGame.CurrentFamily())) { return; }
		Array<int> locks;
		for (int i = 0; i < level.lines.Size(); i++)
		{
			let ln = level.lines[i];
			if (!moved && ln.locknumber >= 60 && ln.locknumber <= 63) { ln.locknumber += 100; }
			// games saved while every load moved them again (260-263, 360-363...): put them back
			if (ln.locknumber >= 260 && ln.locknumber % 100 >= 60 && ln.locknumber % 100 <= 63) { ln.locknumber = 100 + ln.locknumber % 100; }
			if (ln.locknumber >= 160 && ln.locknumber <= 163 && locks.Find(ln.locknumber) == locks.Size()) { locks.Push(ln.locknumber); }
		}
		moved = true;
		let gh = GameHandler(StaticEventHandler.Find("GameHandler"));
		if (!gh) { return; }
		static const Class<Key> keyof[] = { "YellowKey", "BlueKey", "RedKey", "GreenKey" };
		for (int l = 0; l < locks.Size(); l++)
		{
			Class<Key> k = keyof[locks[l] - 160];
			if (gh.keys.Find(k) == gh.keys.Size()) { gh.keys.Push(k); }
		}
	}
}
