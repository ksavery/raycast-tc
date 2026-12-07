// The TC's game picker, listing only this pack's games (MenuDef GameMenu). With a
// single game it is picked at once, as if Enter were pressed on it, so the player
// goes straight to its intro and main menu; with several the list shows as usual.
// Escape never leaves the picker, which would drop into the TC's own Wolf3D: with a
// single game it starts that game, with several the list stays up.
class WolfModGameMenu : GameMenu
{
	bool picked;

	int OnlyGame()
	{
		int count = 0, first = -1;
		for (int i = 0; i < mDesc.mItems.Size(); i++)
		{
			if (mDesc.mItems[i] is "ListMenuItemGameSelection") { count++; if (first < 0) { first = i; } }
		}
		return count == 1 ? first : -1;
	}

	override void Ticker()
	{
		Super.Ticker();
		if (picked) { return; }
		picked = true;

		int only = OnlyGame();
		if (only < 0) { return; }
		mDesc.mSelectedItem = only;
		MenuEvent(MKEY_Enter, false);
	}

	override bool MenuEvent(int mkey, bool fromcontroller)
	{
		if (mkey == MKEY_Back)
		{
			int only = OnlyGame();
			if (only < 0) { return true; }
			picked = true;
			mDesc.mSelectedItem = only;
			return MenuEvent(MKEY_Enter, fromcontroller);
		}
		return Super.MenuEvent(mkey, fromcontroller);
	}

	override void Drawer()
	{
		if (picked) { Super.Drawer(); }
	}
}
