// Per-tile textured floors and ceilings for Operation Eisenfaust: Origins (OEO)
// and Operation Eisenfaust: Legacy (OEL), read from GAMEMAPS plane 2 before
// Wolf3D-TC clears it. Low byte = floor wall tile, high byte = ceiling wall tile.

class RaycastFlatData
{
	Array<int> flats;
	String ext;
	int doorbase; // OEL: first page of the map's door set (tile 63,63), 0 = the default set
	int features; // OEL: the map's feature flags (tile 63,0)
	int skystart; // OEL: the parallax sky's first wall page (tile 0,63)
	int altsong;  // OEL: the song while a boss is fought (tile 0,2)
	int shade; // Origins: the shade definition + 1 (tile 0,0 low byte; 0 = none, OriginsShading)
}

class RaycastFlats : EventHandler
{
	// OEL draws doors from one of three 32-page sets (Legacy.exe HitHorizDoor: the map's
	// tile 63,63, 429 wood, 461 lab, 493 bunker; 185 if 0). Data/TileCodes/OEL.txt gives
	// the 429 set; move door faces and sides to the map's own. Once moved they are out
	// of 429-460, so running again (a loaded save) changes nothing.
	const OEL_DOORS = 429;

	void ApplyDoorSet(RaycastFlatData data)
	{
		if (data.ext != "OEL" || !data.doorbase || data.doorbase == OEL_DOORS) { return; }
		int delta = data.doorbase - OEL_DOORS;
		for (int i = 0; i < level.sides.Size(); i++)
		{
			Side sd = level.sides[i];
			for (int part = 0; part < 3; part++)
			{
				String name = TexMan.GetName(sd.GetTexture(part));
				if (name.Left(8) != "OEL/Wall") { continue; }
				int n = name.Mid(8).ToInt(10);
				if (n < OEL_DOORS || n >= OEL_DOORS + 32) { continue; }
				TextureID tex = TexMan.CheckForTexture(String.Format("OEL/Wall%04d", n + delta), TexMan.Type_Any);
				if (tex.IsValid()) { sd.SetTexture(part, tex); }
			}
		}
	}

	bool painted;

	override void OnRegister()
	{
		SetOrder(100);
	}

	override void WorldLoaded(WorldEvent e)
	{
		painted = false;
		ApplyFlats();
	}

	override void WorldTick()
	{
		if (!painted && level.maptime >= 1) { ApplyFlats(); }
	}

	void ApplyFlats()
	{
		ParsedMap pm = RaycastTcGame.CurrentMap();
		if (!pm) { return; }
		let data = RaycastFlatData(pm.extdata);
		if (!data || data.flats.Size() != pm.width * pm.height) { return; }

		painted = true;
		ApplyDoorSet(data);
		// Legacy draws its parallax (0x02) or star (0x01) sky first and textured ceilings
		// over it, so tiles with no ceiling code show the sky
		TextureID sky;
		if ((data.ext == "OEL" || RaycastTcGame.IsOrigins(data.ext)) && (data.features & 0x02) && data.skystart > 0)
		{
			sky = TexMan.CheckForTexture(String.Format("%sSKY%d", data.ext, data.skystart), TexMan.Type_Any);
		}
		else if ((data.ext == "OEL" || RaycastTcGame.IsOrigins(data.ext)) && (data.features & 0x01)) { sky = TexMan.CheckForTexture("OELSTARS", TexMan.Type_Any); }
		if (sky.IsValid()) { level.ChangeSky(sky, sky); }
		for (int i = 0; i < level.sectors.Size(); i++)
		{
			Sector sec = level.sectors[i];
			Vector2 grid = ParsedMap.CoordsToGrid(sec.centerspot);
			int gx = int(grid.x);
			int gy = int(grid.y);
			if (gx < 0 || gx >= pm.width || gy < 0 || gy >= pm.height) { continue; }

			int word = data.flats[gy * pm.width + gx];
			if (sky.IsValid() && !((word >> 8) & 0xFF) && pm.planes[0][gy * pm.width + gx] >= 90)
			{
				sec.SetTexture(Sector.ceiling, skyflatnum);
			}
			if (!word) { continue; }

			int fTile = word & 0xFF;
			int cTile = (word >> 8) & 0xFF;
			if (fTile > 0)
			{
				TextureID ftex = TexMan.CheckForTexture(String.Format("%s/Wall%04d", data.ext, fTile), TexMan.Type_Any);
				if (ftex.IsValid()) { sec.SetTexture(Sector.floor, ftex); }
			}
			if (cTile > 0 && cTile < 0xFF)
			{
				TextureID ctex = TexMan.CheckForTexture(String.Format("%s/Wall%04d", data.ext, cTile), TexMan.Type_Any);
				if (ctex.IsValid()) { sec.SetTexture(Sector.ceiling, ctex); }
			}
		}
	}
}
