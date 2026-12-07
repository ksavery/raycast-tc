// Read This! (main menu and F1) for both Team RayCast games' own help text, staged from
// their downloads (tools/games.py): Origins' HELPART.SOD (13 pages; page edges VGAGRAPH
// 172-175: brick frame, yellow plaques, black counter, as Eisenfaust.exe draws it) and
// Legacy's Helpart.wl6 (page edges VGAGRAPH 3-6, its Readthis.ogg music via Music()).
class OeoReadThis : WolfModReadThis
{
	override void Configure() { Super.Configure(); helpfile = "Data/OEO/HELPART.SOD"; prefix = "OEOV"; edgepic = 172; }
}

class OerReadThis : WolfModReadThis
{
	override void Configure() { Super.Configure(); helpfile = "Data/OER/HELPART.SOD"; prefix = "OERV"; edgepic = 172; }
}

class OelReadThis : WolfModReadThis
{
	override void Configure() { Super.Configure(); helpfile = "Data/OEL/Helpart.wl6"; prefix = "OELV"; edgepic = 3; }
}

class RaycastHelpMenu : WolfModHelpMenu
{
	override Name ReaderFor()
	{
		String ext = RaycastTcExtension.ActiveExt("");
		if (ext == "OEO") { return 'OeoReadThis'; }
		if (ext == "OER") { return 'OerReadThis'; }
		if (ext == "OEL") { return 'OelReadThis'; }
		return 'None';
	}
}

// Origins' story texts (Eisenfaust.exe, as Wolf4SDL's IntermissionScreens): entering level
// N shows INTART<N>.SOD when the game has one (levels 1, 9, 20, 22-25)
class OeoIntermission : OeoReadThis
{
	override void Configure()
	{
		Super.Configure();
		if (RaycastTcGame.CurrentFamily() == "OER") { prefix = "OERV"; }
		let h = OeoStory(EventHandler.Find("OeoStory"));
		helpfile = h ? h.pendingart : "";
		music = "";
	}
}

class OeoStory : EventHandler
{
	String pendingart;
	int artserial;
	ui int shownserial;

	override void WorldLoaded(WorldEvent e)
	{
		if (e.IsSaveGame || !RaycastTcGame.Playing() || !RaycastTcGame.IsOrigins(RaycastTcGame.CurrentFamily())) { return; }
		CVar test = CVar.FindCVar("wolfmod_test");
		if (test && test.GetString().Length()) { return; } // headless runs: no menu to dismiss
		ParsedMap pm = RaycastTcGame.CurrentMap();
		if (!pm) { return; }
		String fam = RaycastTcGame.Family(pm.extension);
		String path = String.Format("Data/%s/INTART%02d.SOD", fam, pm.mapnum - RaycastTcGame.MapBase(fam));
		if (Wads.CheckNumForFullName(path) < 0) { return; }
		pendingart = path;
		artserial++;
	}

	override void UiTick()
	{
		if (artserial != shownserial && gamestate == GS_LEVEL)
		{
			shownserial = artserial;
			Menu.SetMenu("OeoIntermission");
		}
	}
}
