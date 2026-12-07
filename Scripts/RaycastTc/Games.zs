// Games: the games in this pack: extension, title, map numbers
class RaycastTcGame
{
	static clearscope bool, String, String, int, int Info(String ext)
	{
		ext = ext.MakeUpper();
		if (ext == "OEO") { return true, "OEO", "Operation Eisenfaust: Origins", 9000, 1; }
		if (ext == "OER") { return true, "OER", "Operation Eisenfaust: Origins Remastered", 9100, 1; }
		if (ext == "OEL") { return true, "OEL", "Operation Eisenfaust: Legacy", 2000, 0; }
		return false, "", "", -1, 0;
	}

	// Origins (2012) and its Remastered Edition (2020) share their engine's rules
	static clearscope bool IsOrigins(String fam) { return fam == "OEO" || fam == "OER"; }

	static clearscope bool IsGame(String ext) { return MapBase(ext) > -1; }

	static clearscope String Family(String ext)
	{
		bool found; String family;
		[found, family] = Info(ext);
		return family;
	}

	static clearscope String Title(String ext)
	{
		bool found; String family, title;
		[found, family, title] = Info(ext);
		return title;
	}

	static clearscope int MapBase(String ext)
	{
		bool found; String family, title; int base;
		[found, family, title, base] = Info(ext);
		return base;
	}

	static clearscope int GameType(String ext)
	{
		bool found; String family, title; int base, gtype;
		[found, family, title, base, gtype] = Info(ext);
		return gtype;
	}

	static clearscope int MapNumber(String ext, int slot)
	{
		int base = MapBase(ext);
		return base > -1 ? base + slot + 1 : -1;
	}

	static clearscope ParsedMap CurrentMap()
	{
		MapHandler h = MapHandler.Get();
		if (!h) { return null; }
		return h.curmap ? h.curmap : h.queuedmap;
	}

	static clearscope bool Playing()
	{
		ParsedMap pm = CurrentMap();
		return pm && IsGame(pm.extension);
	}

	static clearscope String CurrentFamily()
	{
		ParsedMap pm = CurrentMap();
		return pm ? Family(pm.extension) : "";
	}
}
