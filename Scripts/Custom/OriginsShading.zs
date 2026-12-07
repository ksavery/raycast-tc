// Both Origins editions' fog and shading (Wolf4SDL wl_shade.cpp, USE_FEATUREFLAGS): the
// low byte of the map's top left wall tile picks a shade definition, the colour walls fade
// to with distance and how soon (fogStrength: Wolf4SDL's GetShade divides by
// 3 * viewwidth / 256 + 1 + fogStrength, so at 320 wide 5 brings it on about twice as
// soon, 15 four times). Origins 2012's table is 5 bytes an entry at file offset 0x3e950
// (r, g, b, fogStrength, sky shaded); Remastered's shadeDefs (0x50cba0, 28 bytes) has
// the same first 11 and adds 11 (white) and 12. 0xff is no shading at all.
//
// In UZDoom: the colour is the sectors' fade colour (black: the TC's own darkening), and
// the strength lowers their light, which brings both the darkening and the fog on sooner.
// Remastered's own lighting (Shading::LightingScheme) is approximated: the open sky
// areas of maps with outside light are brighter (below), its halos around lamps and fires
// are dynamic lights (RaycastTcLights); its light presets' per-wall offsets aren't
// followed.
class OriginsShading : EventHandler
{
	const PERSTRENGTH = 6; // light levels per fogStrength step
	const OUTSIDELIGHT = 32; // how much brighter the open sky areas are with outside light

	static const int DEFS[] = {
		// r, g, b, fogStrength
		0, 0, 0, 255,
		0, 0, 0, 0,
		0, 0, 0, 5,
		40, 40, 40, 0,
		0, 0, 0, 5,
		40, 40, 40, 0,
		60, 60, 60, 5,
		160, 160, 160, 7,
		0, 0, 0, 15,
		80, 0, 0, 7,
		80, 0, 0, 7,
		255, 255, 255, 0, // Remastered only
		0, 0, 0, 0
	};

	override void WorldLoaded(WorldEvent e)
	{
		if (e.IsSaveGame) { return; } // the sectors keep it
		String fam = RaycastTcGame.CurrentFamily();
		if (!RaycastTcGame.IsOrigins(fam)) { return; }
		ParsedMap pm = RaycastTcGame.CurrentMap();
		let fd = pm ? RaycastFlatData(pm.extdata) : null; // PrepareMap kept tile 0,0 there
		if (!fd || fd.shade <= 0) { return; }
		int id = fd.shade - 1;
		if (id >= DEFS.Size() / 4 || (fam == "OEO" && id > 10)) { return; }
		int r = DEFS[4 * id], g = DEFS[4 * id + 1], b = DEFS[4 * id + 2], fog = DEFS[4 * id + 3];
		if (fog == 255)
		{
			for (int s = 0; s < level.sectors.Size(); s++) { level.sectors[s].SetLightLevel(255); }
			return;
		}
		CVar cv = CVar.GetCVar("raycast_tc_shadestrength", players[consoleplayer]);
		double strength = cv ? clamp(cv.GetFloat(), 0.0, 1.0) : 1.0;
		int darker = int(PERSTRENGTH * fog * strength);
		bool tint = r || g || b;
		// Remastered's shadeDefs[12] has outside light (ShadeHasOutsideLight, +8): its
		// OutsideMap (the open tiles with no ceiling, under the sky) is shaded through the
		// light table (LightValues bank 3), so those areas are brighter
		bool outside = fam == "OER" && id == 12;
		for (int s = 0; s < level.sectors.Size(); s++)
		{
			Sector sec = level.sectors[s];
			if (tint) { sec.SetFade(Color(255, r, g, b)); }
			int light = sec.lightlevel - darker;
			if (outside && sec.GetTexture(Sector.ceiling) == skyflatnum) { light += OUTSIDELIGHT; }
			if (light != sec.lightlevel) { sec.SetLightLevel(clamp(light, 0, 255)); }
		}
	}
}
