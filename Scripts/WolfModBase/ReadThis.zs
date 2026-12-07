// Read This! (main menu and F1) for a game's own help text, drawn the way DOS WL_TEXT.C
// lays it out (bjrowan-tc's Bj3ReadThis, made generic): pages split at ^P, ^Cxx colours,
// ^Gy,x,pic pictures from the game's VGAGRAPH with the text kept beside them, words
// wrapped on the first row where they fit, page edges (H_TOP/LEFT/RIGHT/BOTTOMWINDOWPIC
// at 0,0 / 0,8 / 312,8 / 8,176) and "pg x of y" at 213,183.
//
// A game's reader is a subclass that sets the fields in Configure(). Its pack's HelpMenu
// (MenuDef "HelpMenu" Class) is a WolfModHelpMenu subclass naming the reader per game.
class WolfModReadThis : OldHelpMenu
{
	String helpfile;      // lump with the help text (HELPART.<ext> or a VGAGRAPH article)
	String prefix;        // the game's picture names, e.g. "EISV" (EISV0006 = picture 6)
	int edgepic;          // first of the four edge pictures (top, left, right, bottom); -1: none
	Color countercolor;   // "pg x of y" (white on WSJ's dark box, black on yellow plaques)
	Color pagecolor;      // the page (WL_TEXT BACKCOLOR)
	String music;
	TextureID edges[4];

	virtual void Configure()
	{
		edgepic = 6;
		countercolor = 0xFF000000;
		pagecolor = 0xFFDCDCDC;
		music = "CORNER";
	}

	override void Init(Menu parent)
	{
		InitCommon(parent);
		allowexit = true;
		Configure();
		graphicprefix = prefix;
		ParseFile(helpfile);
		for (int i = 0; i < 4; i++)
		{
			edges[i].SetInvalid();
			if (edgepic >= 0) { edges[i] = TexMan.CheckForTexture(String.Format("%s%04d", prefix, edgepic + i), TexMan.Type_Any); }
		}
		if (music.Length()) { GameHandler.ChangeMusic(music); }
	}

	override bool MenuEvent(int mkey, bool fromcontroller)
	{
		if (mkey == MKEY_PageDown || mkey == MKEY_Down) { mkey = MKEY_Right; }
		else if (mkey == MKEY_PageUp || mkey == MKEY_Up) { mkey = MKEY_Left; }
		return Super.MenuEvent(mkey, fromcontroller);
	}

	void LayoutPage(String input)
	{
		Array<String> lines;
		input.Split(lines, "\n");
		for (int i = 0; i < margins.Size(); i++) { margins[i][0] = 16; margins[i][1] = 16; }
		currentline = 0;
		for (int l = 1; l < lines.Size(); l++) // line 0 is the rest of the ^P line
		{
			if (currentline >= margins.Size()) { break; }
			currentline += LayoutLine(lines[l]);
		}
	}

	int LayoutLine(String input)
	{
		input.Replace("\r", "");
		String clr = "\c[Palette00]";
		int row = currentline;
		if (row >= margins.Size()) { return 0; }
		int px = margins[row][0];
		uint i = 0;
		while (i < input.Length())
		{
			int ch = input.ByteAt(i);
			if (ch == 0x5E) // ^
			{
				int cmd = input.ByteAt(i + 1) | 0x20;
				if (cmd == 0x63) // ^Cxx
				{
					clr = "\c[Palette" .. input.Mid(i + 2, 2) .. "]";
					i += 4;
					if (i < input.Length() && input.ByteAt(i) == 0x20) { i++; }
					continue;
				}
				if (cmd == 0x67) // ^Gy,x,pic
				{
					Array<String> f;
					input.Mid(i + 2).Split(f, ",");
					if (f.Size() >= 3) { Picture(f[0].ToInt(10), f[1].ToInt(10), f[2].ToInt(10)); }
					return 0;
				}
				i += 2;
				continue;
			}
			if (ch == 0x20 || ch == 0x09)
			{
				if (ch == 0x09) { px = (px + 8) & ~7; } else { px += 7; }
				i++;
				continue;
			}
			uint e = i;
			while (e < input.Length() && input.ByteAt(e) != 0x20 && input.ByteAt(e) != 0x09 && input.ByteAt(e) != 0x5E) { e++; }
			String word = input.Mid(i, e - i);
			int w = SmallFont.StringWidth(word);
			while (px + w > 320 - margins[row][1])
			{
				row++;
				if (row >= margins.Size()) { return row - currentline; }
				px = margins[row][0];
			}
			PrintText(clr .. word, px, 16 + row * fontheight);
			px += w;
			i = e;
		}
		return row - currentline + 1;
	}

	void Picture(int y, int x, int pic)
	{
		TextureID tex = TexMan.CheckForTexture(String.Format("%s%04i", graphicprefix, pic), TexMan.Type_Any);
		if (!tex.IsValid()) { return; }
		screen.DrawTexture(tex, false, x, y, DTA_320x200, true);
		Vector2 size = TexMan.GetScaledSize(tex);
		bool right = x + size.x / 2 > 160;
		int top = clamp((y - 16) / fontheight, 0, margins.Size() - 1);
		int bottom = clamp((y + int(size.y) - 16) / fontheight, 0, margins.Size() - 1);
		for (int r = top; r <= bottom; r++)
		{
			if (right) { margins[r][1] = 320 - x + 8; } else { margins[r][0] = x + int(size.x) + 8; }
		}
	}

	override void Drawer()
	{
		screen.Dim(0, 1.0, 0, 0, screen.GetWidth(), screen.GetHeight());
		screen.Dim(pagecolor & 0xFFFFFF, 1.0, int(dimcoords.x), int(dimcoords.y), int(dimsize.x), int(dimsize.y));
		if (mScreen < pages.Size()) { LayoutPage(pages[mScreen]); }

		static const int edgeX[] = { 0, 0, 312, 8 };
		static const int edgeY[] = { 0, 8, 8, 176 };
		for (int i = 0; i < 4; i++)
		{
			if (edges[i].IsValid()) { screen.DrawTexture(edges[i], false, edgeX[i], edgeY[i], DTA_320x200, true); }
		}
		screen.DrawText(SmallFont, Font.CR_UNTRANSLATED, 213, 183, String.Format("pg %d of %d", mScreen, pages.Size() - 1), DTA_320x200, true, DTA_FillColor, countercolor & 0xFFFFFF);
		Menu.Drawer();
	}
}

// The pack's HelpMenu: opens the reader ReaderFor() names for the current game, or the
// TC's own help when there is none.
class WolfModHelpMenu : HelpMenu
{
	Name reader;

	virtual Name ReaderFor() { return 'None'; }

	override void Init(Menu parent, OptionMenuDescriptor desc)
	{
		reader = ReaderFor();
		if (reader != 'None') { InitCommon(parent, desc); }
		else { Super.Init(parent, desc); }
	}

	override void Ticker()
	{
		if (reader != 'None')
		{
			Close();
			Menu.SetMenu(reader);
			return;
		}
		Super.Ticker();
	}

	override void Drawer()
	{
		if (reader == 'None') { Super.Drawer(); }
	}
}
