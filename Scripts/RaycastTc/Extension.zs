// Team RayCast TC (Operation Eisenfaust: Origins & Legacy) GameExtension hooks.
class RaycastTcExtension : GameExtension
{
	override bool Handles(String ext) { return RaycastTcGame.IsGame(ext); }

	// The weapon cheats give each game its own weapons only (RaycastTcWeapons)
	// (not Legacy's pickup variants, OelBonus and OelStat, nor the mounted MG42 and the
	// mecha's guns, which are only held while using them)
	override bool CheatWeapon(String game, Class<Weapon> cls)
	{
		if (cls is "OelMG42Mounted" || cls is "OelMechaGuns") { return false; }
		String nm = cls.GetClassName();
		if (nm.Left(8) ~== "OelBonus" || nm.Left(7) ~== "OelStat") { return false; }
		return RaycastTcWeapons.Belongs(cls, ActiveExt(game));
	}

	override void ListGames(in out Array<String> exts)
	{
		exts.Push("OEO");
		exts.Push("OER");
		exts.Push("OEL");
	}

	override bool IsDefault() { return true; }
	override String DataSet(String ext) { return RaycastTcGame.Family(ext); }
	override String Title(String ext) { return RaycastTcGame.Title(ext); }

	override String ShortTitle(String title)
	{
		switch (Name(title))
		{
			case 'Operation Eisenfaust: Origins': return "OEO";
			case 'Operation Eisenfaust: Origins Remastered': return "OER";
			case 'Operation Eisenfaust: Legacy': return "OEL";
		}
		return "";
	}
	override String HighScorePrefix(String game) { return RaycastTcGame.IsGame(game) ? "raycast_highscore_" .. game.MakeLower() .. "_" : ""; }
	override int GameType(String ext) { return RaycastTcGame.GameType(ext); }
	override int MapNumber(String ext, int slot) { return RaycastTcGame.MapNumber(ext, slot); }

	// --- Menus & Presentation -----------------------------------------------

	override bool SkipIntro(String game) { return true; }
	override bool ReadThis(String game) { return true; }
	override int Episode(String game) { return RaycastTcGame.IsGame(game) ? 9 : -1; } // the TC's LEVEL episode; 0 is Wolf3D Episode 1

	static clearscope String ActiveExt(String game)
	{
		String fam = RaycastTcGame.Family(game);
		if (fam.Length()) { return fam; }
		fam = RaycastTcGame.CurrentFamily();
		if (fam.Length()) { return fam; }
		fam = RaycastTcGame.Family(g_modgame);
		return fam.Length() ? fam : "OEO";
	}

	override String IntroGraphic(String game, String which)
	{
		String ext = ActiveExt(game);
		if (ext == "OEL")
		{
			switch (Name(which))
			{
				case 'title': return "OELV0068";
				case 'credits': return "OELV0070";
			}
			return "";
		}
		// Eisenfaust.exe: Team RayCast's sign-on (81), its own PC-13 picture (PG13: chunk 95),
		// then the title loop: the split title (79/80) and the credits (82-84; the TC shows one
		// credits screen, the first). Never Spear's demo sign-on or id's credits (96).
		String v = ext == "OER" ? "OERV" : "OEOV";
		switch (Name(which))
		{
			case 'startup':
			case 'startup2': return v .. "0081";
			case 'warning': return v .. "0095";
			case 'title': return ext .. "TITLE";
			case 'credits': return ext .. "CREDS";
		}
		return "";
	}

	// Legacy's door sounds by door set (SndSeq.txt): wood for the 429 set, metal otherwise
	override int DoorSound(String game, PolyobjectHandle po, bool pushwall)
	{
		if (ActiveExt(game) != "OEL") { return -1; }
		if (pushwall) { return 23; }
		ParsedMap pm = RaycastTcGame.CurrentMap();
		let fd = pm ? RaycastFlatData(pm.extdata) : null;
		int base = fd && fd.doorbase ? fd.doorbase : 429;
		return base == 429 ? 21 : 22;
	}

	override String Music(String game, String song)
	{
		String ext = ActiveExt(game);
		if (RaycastTcGame.IsOrigins(ext) && song.Length() && !(song.Left(6) ~== "Music/"))
		{
			// Eisenfaust.exe's StartCPMusic songs (Remastered's names them; 2012's are the
			// same numbers): title 19, menus and Read This 14, LevelCompleted 16, Victory 6,
			// high scores 20. The TC asks for them by Spear's/Wolf3D's song names.
			String s = song.MakeUpper();
			int n = -1;
			if (s == "XTOWER2" || s == "NAZI_NOR" || s == "INTRO" || s == "COPYPRO") { n = 19; }
			else if (s == "WONDERIN" || s == "CORNER") { n = 14; }
			else if (s == "ENDLEVEL") { n = 16; }
			else if (s == "URAHERO" || s == "VICTORS" || s == "VICMARCH") { n = 6; }
			else if (s == "XAWARD" || s == "ROSTER") { n = 20; }
			if (n >= 0) { return String.Format("Music/%sMUS%02d.wlf", ext, n); }
			return "";
		}
		if (ext != "OEL" || !song.Length() || song.Left(10) ~== "Music/OEL/") { return ""; }
		String s = song.MakeUpper();
		if (s == "NAZI_NOR" || s == "INTRO") { return "Music/OEL/Title.ogg"; }
		if (s == "WONDERIN" || s == "XTOWER2") { return "Music/OEL/Mainmenu.ogg"; }
		if (s == "ENDLEVEL") { return "Music/OEL/Interm.ogg"; }
		if (s == "CORNER") { return "Music/OEL/Readthis.ogg"; } // Read This!
		if (s == "URAHERO" || s == "VICTORS" || s == "VICMARCH") { return "Music/OEL/Endlevel.ogg"; }
		return "";
	}

	// Legacy.exe (Wine capture): its menus draw a backdrop picture (OELV0017), which the TC
	// can't put behind Wolf3D-style menus; BORDCOLOR's dark grey (0x2c2c2c) stands in for it
	override int FadeColor(String game) { return ActiveExt(game) == "OEL" ? 0x2C2C2C : 0x000000; }

	// Legacy.exe's windows: filled black, edged 0x555555 above and left (also the greyed-out
	// entries) and 0x383838 below and right. Origins keeps Spear's (the TC's) own.
	override bool, Color, Color, Color WindowColors(String game)
	{
		if (ActiveExt(game) != "OEL") { return false, 0, 0, 0; }
		return true, 0x000000, 0x555555, 0x383838;
	}

	override int DisabledColor(String game) { return ActiveExt(game) == "OEL" ? Font.FindFontColor("RaycastOelDisable") : -1; }
	// Origins: LevelCompleted's teal (palette 0x7f, 0,64,64), which its letters are drawn on
	override int IntermissionColor(String game) { return RaycastTcGame.IsOrigins(ActiveExt(game)) ? 0x004040 : Super.IntermissionColor(game); }

	// Both Origins editions keep Spear's VGAGRAPH layout (gfxv_sod.h), with their own menu
	// pictures in it: the TC's Spear menu graphics (WVGA1000 + chunk) become the game's own
	override TextureID MenuTexture(String game, String name, int usetype)
	{
		String ext = ActiveExt(game);
		int pic = 0;
		if (RaycastTcGame.IsOrigins(ext))
		{
			switch (Name(name))
			{
				case 'M_MENU': case 'M_SMENU': case 'M_OPTIONS': case 'M_SOPTIONS': pic = 16; break; // C_OPTIONSPIC
				case 'M_CNTRLS': case 'M_SCNTRL': pic = 4; break;   // C_MOUSELBACKPIC, the move/select/esc strip
				case 'M_SEL1': case 'M_SSEL1': pic = 5; break;      // C_CURSOR1PIC
				case 'M_SEL2': case 'M_SSEL2': pic = 6; break;      // C_CURSOR2PIC
				case 'M_SELCT0': case 'M_SSELC0': pic = 7; break;   // C_NOTSELECTEDPIC
				case 'M_SELCT1': case 'M_SSELC1': pic = 8; break;   // C_SELECTEDPIC
				case 'M_CUSTOM': case 'M_SCUSTO': pic = 9; break;   // C_CUSTOMIZEPIC
				case 'M_GCNTRLS': pic = 15; break;                  // C_CONTROLPIC
				case 'M_SKILL': pic = 20; break;                    // C_HOWTOUGHPIC
				case 'SKILL1': case 'SSKILL1': pic = 21; break; // C_BABYMODEPIC..
				case 'SKILL2': case 'SSKILL2': pic = 22; break;
				case 'SKILL3': case 'SSKILL3': pic = 23; break;
				case 'SKILL4': case 'SSKILL4': pic = 24; break;
				case 'M_LOADGM': case 'M_SLOADG': pic = 27; break;
				case 'M_SAVEGM': case 'M_SSAVEG': pic = 28; break;
				case 'SCORES': pic = 29; break;                     // HIGHSCORESPIC
			}
			if (pic > 0)
			{
				TextureID tex = TexMan.CheckForTexture(String.Format("%sV%04d", ext, pic), usetype);
				if (tex.IsValid()) { return tex; }
			}
		}
		else if (ext == "OEL")
		{
			// Legacy's VGAGRAPH keeps TotenkopfSDL's menu pictures (gfxv_wl6.h order)
			switch (Name(name))
			{
				case 'M_MENU': case 'M_OPTIONS': pic = 7; break; // C_OPTIONSPIC
				case 'M_SEL1': pic = 8; break;      // C_CURSOR1PIC
				case 'M_SEL2': pic = 9; break;      // C_CURSOR2PIC
				case 'M_SELCT0': pic = 10; break;   // C_NOTSELECTEDPIC
				case 'M_SELCT1': pic = 11; break;   // C_SELECTEDPIC
				case 'M_CNTRLS': pic = 12; break;   // C_MOUSELBACKPIC
				case 'SKILL1': pic = 13; break;     // C_BABYMODEPIC..
				case 'SKILL2': pic = 14; break;
				case 'SKILL3': pic = 15; break;
				case 'SKILL4': pic = 16; break;
				case 'M_GCNTRLS': pic = 20; break;  // C_CONTROLPIC
				case 'M_CUSTOM': pic = 21; break;   // C_CUSTOMIZEPIC
				case 'M_LOADGM': pic = 22; break;
				case 'M_SAVEGM': pic = 23; break;
				case 'M_BACKDROP': pic = 17; break; // C_MENUBACKDROPPIC, behind every menu (ClearMScreen)
			}
			if (pic > 0)
			{
				TextureID tex = TexMan.CheckForTexture(String.Format("OELV%04d", pic), usetype);
				if (tex.IsValid()) { return tex; }
			}
		}
		return Super.MenuTexture(game, name, usetype);
	}

	// --- Maps & Flats -------------------------------------------------------

	// Remap plane-1 codes 1..8 before Wolf3D-TC scans for player starts (orb-tc 8d30124),
	// and clear Wolf4SDL plane-2 raw flat codes so Wolf3D-TC doesn't paint missing-texture magenta.
	override void PrepareMap(ParsedMap pm)
	{
		String ext = RaycastTcGame.Family(pm.extension);
		if (!ext.Length()) { return; }
		if (ext == "OER" && pm.planes.Size() > 1 && pm.planes[0].Size() == pm.planes[1].Size())
		{
			// Remastered SetupGameLevel: plane-1 178 on a floor marks its area (floor code
			// - 0x6b, up to 0x2c) for SetAuxEnemyAreas; AuxEnemyRemap makes the mutants
			// standing in those areas scientists (en 20 -> 21). The marker spawns nothing.
			Array<int> areas;
			for (int i = 0; i < pm.planes[1].Size(); i++)
			{
				if (pm.planes[1][i] != 178) { continue; }
				int area = pm.planes[0][i] - 0x6b;
				if (area >= 0 && area <= 0x2c && areas.Find(area) == areas.Size()) { areas.Push(area); }
				pm.planes[1][i] = 0;
			}
			for (int i = 0; areas.Size() && i < pm.planes[1].Size(); i++)
			{
				int c = pm.planes[1][i];
				bool mutant = (c >= 216 && c <= 223) || (c >= 234 && c <= 241) || (c >= 252 && c <= 259);
				if (mutant && areas.Find(pm.planes[0][i] - 0x6b) < areas.Size()) { pm.planes[1][i] = 0x2000 + c; }
			}
		}
		if (RaycastTcGame.IsOrigins(ext))
		{
			for (int i = 0; i < pm.planes[1].Size(); i++)
			{
				int c = pm.planes[1][i];
				if (c >= 1 && c <= 8) { pm.planes[1][i] = 0x1000 + c - 1; }
			}
		}
		// Legacy.exe SetupGameLevel reads settings from two corner tiles and puts the
		// neighbouring walls there: tile 63,63 is the door set (see RaycastFlats), tile
		// 63,0 another setting (not used here).
		// Legacy.exe SetupGameLevel also reads the feature flags from tile 63,0 (0x01 star
		// sky, 0x02 parallax sky, 0x10 rain, 0x40 village, 0x80 thunder), the parallax sky's
		// first wall page from tile 0,63, and settings from tiles 0,1 0,2 0,3 1,63 (music,
		// ...), each replaced by its neighbour.
		int doorbase = 0, features = 0, skystart = 0, altsong = 0, shade = -1;
		if (ext == "OEL" && pm.planes[0].Size() == 4096)
		{
			doorbase = pm.planes[0][4095];
			if (!doorbase) { doorbase = 185; }
			features = pm.planes[0][63];
			skystart = pm.planes[0][4032];
			altsong = pm.planes[0][128]; // tile 0,2: the boss-fight song (ContinueMusic)
			static const int corner[] = { 4095, 63, 4032, 64, 128, 192, 4033 };
			static const int beside[] = { 4094, 127, 3968, 65, 129, 193, 3969 };
			for (int c = 0; c < 7; c++) { pm.planes[0][corner[c]] = pm.planes[0][beside[c]]; }
		}
		// Eisenfaust.exe (Wolf4SDL feature flags): the four corners hold the level's settings
		// and get the neighbouring wall: 0,0 shade, 63,0 feature flags (0x01 star sky, 0x02
		// parallax, 0x10 rain, 0x20 snow), 0,63 the parallax sky's first wall page (252, 268,
		// 284 or 300), 63,63 more flags
		if (RaycastTcGame.IsOrigins(ext) && pm.planes[0].Size() == 4096)
		{
			features = pm.planes[0][63];
			if (features & 0x02) { skystart = pm.planes[0][4032]; }
			shade = pm.planes[0][0] & 0xff;
			static const int ocorner[] = { 0, 63, 4095, 4032 };
			static const int obeside[] = { 1, 127, 4094, 3968 };
			for (int c = 0; c < 4; c++) { pm.planes[0][ocorner[c]] = pm.planes[0][obeside[c]]; }
		}
		if (pm.planes.Size() > 2)
		{
			let fd = new("RaycastFlatData");
			fd.ext = ext;
			fd.doorbase = doorbase;
			fd.features = features;
			fd.skystart = skystart;
			fd.altsong = altsong;
			fd.shade = shade + 1;
			for (int i = 0; i < pm.planes[2].Size(); i++)
			{
				fd.flats.Push(pm.planes[2][i]);
				pm.planes[2][i] = 0;
			}
			pm.extdata = fd;
		}
	}

	override int, int, String, String, bool LevelFlats(String game, ParsedMap map)
	{
		String ext = RaycastTcGame.Family(game);
		if (!ext.Length()) { return -1, -1, "", "", false; }
		if (RaycastTcGame.IsOrigins(ext))
		{
			// Eisenfaust.exe (both editions) keeps Spear's vgaCeiling[] (0x43e7f0), 21 entries; later levels 0
			static const int oeoCeil[] = { 0x6F, 0x4F, 0x1D, 0xDE, 0xDF, 0x2E, 0x7F, 0x9E, 0xAE, 0x7F, 0x1D, 0xDE, 0xDF, 0xDE, 0xDF, 0xDE, 0xE1, 0xDC, 0x2E, 0x1D, 0xDC };
			int slot = map.mapnum - RaycastTcGame.MapBase(ext) - 1;
			return (slot >= 0 && slot < oeoCeil.Size()) ? oeoCeil[slot] : 0, 0x19, "", "", false;
		}
		return 0x1F, 0x19, "", "", false;
	}

	// Supports "+raycast_tc_startmap EXT:slot" (e.g. "OEO:0", "OEL:0").
	override ParsedMap StartingMap(MapHandler handler)
	{
		CVar cv = CVar.FindCVar("raycast_tc_startmap");
		String target = cv ? cv.GetString() : "";
		if (!target.Length())
		{
			String ext = RaycastTcGame.Family(g_modgame);
			if (!ext.Length()) { ext = "OEO"; }
			int want = RaycastTcGame.MapNumber(ext, 0);
			for (int m = 0; m < handler.parsedmaps.maps.Size(); m++)
			{
				ParsedMap pm = handler.parsedmaps.maps[m];
				if (pm.extension.MakeUpper() == ext && pm.mapnum == want) { return pm; }
			}
			return null;
		}

		Array<String> parts;
		target.Split(parts, ":");
		String ext = parts.Size() > 1 ? parts[0].MakeUpper() : ActiveExt("");
		int slot = parts.Size() > 1 ? parts[1].ToInt() : target.ToInt();
		int want = RaycastTcGame.MapNumber(ext, slot);

		ParsedMap start;
		for (int m = 0; m < handler.parsedmaps.maps.Size(); m++)
		{
			ParsedMap pm = handler.parsedmaps.maps[m];
			if (pm.extension.MakeUpper() == ext && pm.mapnum == want) { start = pm; break; }
		}
		if (cv) { cv.SetString(""); }
		return start;
	}

	// Operation Eisenfaust: Origins' own status bar (VGAGRAPH 94; Wolf3D boxes, its own
	// pictures: weapons 105-112 by slot (with the magazine gauges, DrawOriginsWeapon), key slots 113 with keys 114/115 at x 240, blank
	// digit 116, digits 117-126, faces 127-147, dead face 148). AREA is the floor, Spear
	// style (slot + 1; the secret floor 21 shows 18).
	override bool DrawStatusBar(String game, ClassicStatusBar sb, int points, int lives)
	{
		ParsedMap pm = MapHandler.GetCurrentMap();
		if (pm && pm.extension.MakeUpper() == "OEL") { return DrawOelBar(pm, sb, points, lives); }
		String ext = pm ? RaycastTcGame.Family(pm.extension) : "";
		if (!RaycastTcGame.IsOrigins(ext)) { return false; }
		PlayerInfo player = sb.CPlayer;
		if (!player || !player.mo) { return false; }
		Actor mo = player.mo;
		if (points < 0) { points = sb.GetAmount("Score"); }
		if (lives < 0) { lives = LifeHandler.GetLives(mo); if (!multiplayer && mo.health <= 0) { lives++; } }
		int slot = pm.mapnum - RaycastTcGame.MapBase(ext) - 1;
		String p = ext .. "V";
		sb.DrawImage(p .. "0094", (160, 200), StatusBarCore.DI_SCREEN_CENTER_BOTTOM | StatusBarCore.DI_ITEM_CENTER_BOTTOM);
		WolfModStatusBar.Number(sb, p, 2, 2, slot == 20 ? 18 : slot + 1, 116, 117);
		WolfModStatusBar.Number(sb, p, 6, 6, points, 116, 117);
		WolfModStatusBar.Number(sb, p, 14, 1, lives, 116, 117);
		WolfModStatusBar.Number(sb, p, 21, 3, mo.health, 116, 117);
		Weapon w = player.ReadyWeapon;
		WolfModStatusBar.Number(sb, p, 26, 3, w && w.Ammo1 ? w.Ammo1.Amount : -1, 116, 117); // DrawAmmo: the rounds carried at x 208, 3 digits; empty with the knife and wire cutters
		int face = mo.health <= 0 ? 148 : 127 + 3 * clamp((100 - mo.health) / 16, 0, 6) + (level.maptime / 70) % 3;
		WolfModStatusBar.Pic(sb, p, face, 136, 4);
		WolfModStatusBar.Pic(sb, p, mo.FindInventory("YellowKey", true) ? 114 : 113, 240, 0);
		WolfModStatusBar.Pic(sb, p, mo.FindInventory("BlueKey", true) ? 115 : 113, 240, 8);
		DrawOriginsWeapon(sb, p, w);
		DrawOriginsCoat(sb, p, mo.CountInv("OeoCoat"));
		return true;
	}

	// DrawGas (Eisenfaust.exe, both editions): with the warm coat on, picture 165 at 264,191
	// and the warmth left as a bar from x 272, coat / 15.79 wide (38 when full): palette
	// 0x48 rows 194-196 and 0x4a row 196, and a mark at x 309 while it is full (> 596.8)
	ui void DrawOriginsCoat(ClassicStatusBar sb, String p, int coat)
	{
		if (coat <= 0) { return; }
		WolfModStatusBar.Pic(sb, p, 165, 264, 31);
		int w = int(coat / 15.789473684210526);
		int flags = StatusBarCore.DI_SCREEN_CENTER_BOTTOM;
		int top = WolfModStatusBar.BARTOP;
		if (w > 0)
		{
			sb.Fill(Color(255, 228, 216, 0), 272, top + 34, w, 3, flags);
			sb.Fill(Color(255, 180, 172, 0), 272, top + 36, w, 1, flags);
		}
		if (coat > 596.8421052631578) { sb.Fill(Color(255, 180, 172, 0), 309, top + 34, 1, 3, flags); }
	}

	// DrawWeapon / DrawAmmo (Eisenfaust.exe, both editions; named in Remastered's): the gun
	// at 264,8 (StatusDrawPic 0x108) and, for the guns with a magazine, what is loaded drawn
	// over it. Each gauge as it stands between shots: their firing and reload frames
	// (gamestate 0x636a45) aren't followed.
	ui void DrawOriginsWeapon(ClassicStatusBar sb, String p, Weapon w)
	{
		int slot = w ? clamp(w.SlotNumber, 1, 8) : 2;
		// the shotgun's picture is 112 (DrawShotgunGauge); 110 is the bread gauge's
		WolfModStatusBar.Pic(sb, p, slot == 6 ? 112 : 104 + slot, 264, 8);
		let ow = OeoWeapon(w);
		if (!ow || ow.Magazine() <= 0) { return; }
		int n = ow.loaded, x0 = 264, y0 = 8;
		bool odd = n & 1;
		if (slot == 2)
		{
			// DrawPistolGauge: rounds 4 apart ending at x0+38; the last one raised to y0+4,
			// the others at y0+8 (161) when the count is odd, y0+6 (158) when even
			for (int k = 0; k < n; k++)
			{
				int x = x0 + 42 - 4 * n + 4 * k;
				if (k == n - 1) { WolfModStatusBar.Pic(sb, p, odd ? 158 : 161, x, y0 + 4); }
				else { WolfModStatusBar.Pic(sb, p, odd ? 161 : 158, x, odd ? y0 + 8 : y0 + 6); }
			}
		}
		else if (slot == 3)
		{
			// DrawAmmoGauge (width 32): a column per round ending at x0+39, VWB_Vlin in
			// palette 0x48/0x4b (bright) or 0x4a/0x4d (dim) by the count's parity; the last
			// round 2 pixels higher in the other pair
			for (int k = 0; k < n; k++)
			{
				int x = x0 + 40 - n + k;
				bool last = k == n - 1;
				bool bright = last ? !odd : odd;
				int top = last ? y0 + 6 : (odd ? y0 + 7 : y0 + 8);
				GaugeLine(sb, x, top, 2, bright ? Color(255, 156, 156, 0) : Color(255, 112, 108, 0));
				GaugeLine(sb, x, top + 2, 8, bright ? Color(255, 228, 216, 0) : Color(255, 180, 172, 0));
			}
		}
		else if (slot == 5 && ow.IsRifle())
		{
			// DrawSniperGauge: the chambered round (154) at x0+8,y0+2, the rest stacked
			// 4 apart from y0+7 at x0+10
			for (int k = 0; k < n; k++)
			{
				WolfModStatusBar.Pic(sb, p, 154, k ? x0 + 10 : x0 + 8, k ? y0 + 3 + 4 * k : y0 + 2);
			}
		}
		else if (ow.IsShotgun())
		{
			// DrawShotgunGauge: shells (159) or spent cases (160) in the lower barrel at
			// x0+6,y0+11 and the upper at x0+10,y0+2; the upper case is gone after a shot
			// with both barrels
			if (n >= 2) { WolfModStatusBar.Pic(sb, p, 159, x0 + 10, y0 + 2); }
			WolfModStatusBar.Pic(sb, p, n >= 1 ? 159 : 160, x0 + 6, y0 + 11);
			if (n < 2 && !ow.both) { WolfModStatusBar.Pic(sb, p, 160, x0 + 10, y0 + 2); }
		}
	}

	ui void GaugeLine(ClassicStatusBar sb, int x, int y, int h, Color c)
	{
		sb.Fill(c, x, WolfModStatusBar.BARTOP + y, 1, h, StatusBarCore.DI_SCREEN_CENTER_BOTTOM);
	}

	// Operation Eisenfaust: Legacy's status bar, from Legacy.exe's named functions: bar
	// VGAGRAPH 67 (AREA, SCORE, INV, face, HEALTH, AMMO, ARMOR, keys); LatchNumber blank 76,
	// digits 77-86. DrawLevel col 3 width 2, DrawScore col 6 width 7, DrawHealth col 21
	// width 3, DrawAmmo col 26 width 2 (rounds in the magazine)
	// and col 29 width 3 (rounds carried), empty box with no ammo weapon, DrawWeapon armor
	// col 33 width 3. DrawLives (despite its name, the portable medkits): picture 114 per
	// medkit, packed in rows in the INV box
	// (23x13 at 110,176, black). DrawFace: 87 + 3 * ((100 - health) / 16) + the look, dead
	// 108. DrawKeys: slot 71 at 296,4; keys 72-75 at 296, y 4/12/20/28.
	ui bool DrawOelBar(ParsedMap pm, ClassicStatusBar sb, int points, int lives)
	{
		PlayerInfo player = sb.CPlayer;
		if (!player || !player.mo) { return false; }
		Actor mo = player.mo;
		if (points < 0) { points = sb.GetAmount("Score"); }
		if (lives < 0) { lives = LifeHandler.GetLives(mo); if (!multiplayer && mo.health <= 0) { lives++; } }
		int slot = pm.mapnum - RaycastTcGame.MapBase("OEL") - 1;
		String p = "OELV";
		// Mecha_GetStatusBarPic: 141 in a mecha suit, else 67
		sb.DrawImage(mo.FindInventory("OelMechaState") ? "OELV0141" : "OELV0067", (160, 200), StatusBarCore.DI_SCREEN_CENTER_BOTTOM | StatusBarCore.DI_ITEM_CENTER_BOTTOM);
		WolfModStatusBar.Number(sb, p, 3, 2, slot + 1, 76, 77);
		WolfModStatusBar.Number(sb, p, 6, 7, points, 76, 77);
		WolfModStatusBar.Number(sb, p, 21, 3, max(0, mo.health), 76, 77);
		Weapon w = player.ReadyWeapon;
		if (w && w.Ammo1)
		{
			let ow = OelWeapon(w);
			WolfModStatusBar.Number(sb, p, 26, 2, ow && ow.Magazine() > 0 ? ow.loaded : -1, 76, 77);
			WolfModStatusBar.Number(sb, p, 29, 3, w.Ammo1.Amount, 76, 77);
		}
		else { WolfModStatusBar.Number(sb, p, 26, 6, -1, 76, 77); }
		let mecha = OelMechaState(mo.FindInventory("OelMechaState"));
		WolfModStatusBar.Number(sb, p, 33, 3, mecha ? max(0, mecha.suithealth) : mo.CountInv("BasicArmor"), 76, 77); // in a suit, its health (Legacy keeps it as armor)

		sb.Fill(0xFF000000, 110, 176, 23, 13, StatusBarCore.DI_SCREEN_CENTER_BOTTOM);
		int lx = 2, ly = 2;
		int medkits = mo.CountInv("OelMedkit"); // the INV box holds portable medkits (DrawLives counts them)
		for (int i = 0; i < medkits; i++)
		{
			if (lx + 4 > 23) { lx = 2; ly += 2 + 3; }
			if (ly + 3 > 13) { break; }
			WolfModStatusBar.Pic(sb, p, 114, 110 + lx, 16 + ly);
			lx += 4;
		}

		// Legacy.exe DrawFace: grin (109) while GETGATLINGSND plays, mutated dead face (110)
		// after dying of mutagen or the infection
		let st = OelPlayerState(mo.FindInventory("OelPlayerState"));
		int face = mo.health <= 0 ? ((st && st.mutantdeath) ? 110 : 108)
			: (st && st.grin > level.maptime) ? 109
			: 87 + 3 * clamp((100 - mo.health) / 16, 0, 6) + (level.maptime / 70) % 3;
		WolfModStatusBar.Pic(sb, p, face, 136, 4);

		WolfModStatusBar.Pic(sb, p, 71, 296, 4);
		static const Class<Inventory> keys[] = { "YellowKey", "BlueKey", "OelKeyBronze", "OelKeyTurquoise" };
		for (int k = 0; k < 4; k++)
		{
			if (HasOelKey(mo, k)) { WolfModStatusBar.Pic(sb, p, 72 + k, 296, 4 + 8 * k); }
		}
		return true;
	}

	// Gold and silver are the TC's YellowKey/BlueKey (species); bronze and turquoise derive
	// from them with their own species, so match those first.
	static clearscope bool HasOelKey(Actor mo, int k)
	{
		for (Inventory i = mo.Inv; i; i = i.Inv)
		{
			if (!(i is "Key")) { continue; }
			bool bronze = i is "OelKeyBronze", turq = i is "OelKeyTurquoise";
			if (k == 2 && bronze) { return true; }
			if (k == 3 && turq) { return true; }
			if (k == 0 && i is "YellowKey" && !bronze) { return true; }
			if (k == 1 && i is "BlueKey" && !turq) { return true; }
		}
		return false;
	}

}
