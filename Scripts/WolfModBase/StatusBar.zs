// A game's own status bar from its VGAGRAPH pictures (as bjrowan-tc, orb-tc and
// areyep-tc do), for games keeping Wolf3D 1.4's picture layout: STATUSBARPIC 86,
// KNIFEPIC..GATLINGGUNPIC 91-94, NOKEYPIC 95, GOLDKEYPIC 96, SILVERKEYPIC 97,
// N_BLANKPIC 98, N_0PIC..N_9PIC 99-108, FACE1APIC..FACE7CPIC 109-129, FACE8APIC 130.
// Drawn at the DOS LatchNumber/StatusDrawPic spots (WL_AGENT.C) on the 320x200
// screen, bar top at y 160. A game's Extension.DrawStatusBar calls Draw with its
// picture prefix (e.g. "LETV"), the floor (mapon + 1) and any layout differences.
class WolfModStatusBar ui
{
	const BARTOP = 160;

	static void Pic(ClassicStatusBar sb, String prefix, int pic, int x, int y)
	{
		sb.DrawImage(String.Format("%s%04d", prefix, pic), (x, BARTOP + y), StatusBarCore.DI_SCREEN_CENTER_BOTTOM | StatusBarCore.DI_ITEM_LEFT_TOP);
	}

	// LatchNumber: right-aligned in a box of `width` digits, blanks on the left
	static void Number(ClassicStatusBar sb, String prefix, int col, int width, int value, int blank = 98, int zero = 99)
	{
		String s = value < 0 ? "" : String.Format("%d", value); // -1: an empty box
		while (int(s.Length()) > width) { s = s.Mid(1); }
		int c = col;
		for (int k = s.Length(); k < width; k++) { Pic(sb, prefix, blank, (c++) * 8, 16); }
		for (int k = 0; k < int(s.Length()); k++) { Pic(sb, prefix, zero + s.ByteAt(k) - 0x30, (c++) * 8, 16); }
	}

	// The weapon picture: the stock weapon's (91-94) by slot, unless the game passes one
	static int WeaponPic(Weapon w)
	{
		if (!w) { return 92; }
		if (w is "WolfKnife") { return 91; }
		if (w is "WolfChaingun") { return 94; }
		if (w is "WolfMachineGun") { return 93; }
		if (w is "WolfPistol") { return 92; }
		int slot = w.SlotNumber;
		return slot <= 1 ? 91 : slot == 2 ? 92 : slot == 3 ? 93 : 94;
	}

	static bool Draw(ClassicStatusBar sb, String prefix, int floor, int points, int lives,
		int scorecol = 6, int scorewidth = 6, int livescol = 14, int liveswidth = 1, int weaponpic = -1, int armor = -1, int ammowidth = 2)
	{
		PlayerInfo player = sb.CPlayer;
		if (!player || !player.mo) { return false; }
		Actor mo = player.mo;
		if (points < 0) { points = sb.GetAmount("Score"); }
		if (lives < 0)
		{
			lives = LifeHandler.GetLives(mo);
			if (!multiplayer && mo.health <= 0) { lives++; } // DOS takes the life after the fizzle
		}

		sb.DrawImage(String.Format("%s0086", prefix), (160, 200), StatusBarCore.DI_SCREEN_CENTER_BOTTOM | StatusBarCore.DI_ITEM_CENTER_BOTTOM);
		Number(sb, prefix, 2, 2, floor);
		Number(sb, prefix, scorecol, scorewidth, points);
		Number(sb, prefix, livescol, liveswidth, lives);
		Number(sb, prefix, 21, 3, mo.health);
		Weapon w = player.ReadyWeapon;
		Number(sb, prefix, 27, ammowidth, w && w.Ammo1 ? w.Ammo1.Amount : mo.CountInv("WolfClip"));

		// DrawFace: one row per 16 health lost, three looks that change now and then
		int face = mo.health <= 0 ? 130 : 109 + 3 * clamp((100 - mo.health) / 16, 0, 6) + (level.maptime / 70) % 3;
		// GetBonus on the chaingun (and the guns a game marks DOGRIN): GOTGATLINGPIC while
		// the pickup sound plays (the TC's own grin timer)
		if (mo.health > 0 && sb.staticmugshot == 1 && sb.staticmugshottimer > gametic) { face = 131; }
		Pic(sb, prefix, face, 136, 4);

		Pic(sb, prefix, mo.FindInventory("YellowKey", true) ? 96 : 95, 240, 4);
		Pic(sb, prefix, mo.FindInventory("BlueKey", true) ? 97 : 95, 240, 20);

		// Games whose bar has an ARMOR box there (HZL) show the armor instead of the weapon
		if (armor >= 0) { Number(sb, prefix, 33, 3, armor); }
		else { Pic(sb, prefix, weaponpic >= 0 ? weaponpic : WeaponPic(w), 256, 8); }
		return true;
	}
}
