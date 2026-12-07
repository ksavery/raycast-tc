// The level-end screen for this pack's games (MapInfo StatScreen_*): both Origins editions
// breathe with their own BJ (Eisenfaust.exe BJ_Breathe: chunks 36 and 77, L_GUYPIC/L_GUY2PIC
// in Spear's layout) instead of the TC's Wolf3D one. Origins' L_ letters carry the teal of
// LevelCompleted's background (VWB_Bar colour 0x7f), so its IntermissionColor is that teal.
class RaycastTcStats : WolfModStats
{
	override void Start(wbstartstruct wbstartstruct)
	{
		Super.Start(wbstartstruct);
		String ext = RaycastTcGame.CurrentFamily();
		if (!RaycastTcGame.IsOrigins(ext)) { return; }
		TextureID a = TexMan.CheckForTexture(ext .. "V0036", TexMan.Type_Any);
		TextureID b = TexMan.CheckForTexture(ext .. "V0077", TexMan.Type_Any);
		if (a.IsValid() && b.IsValid()) { Breathe[0] = a; Breathe[1] = b; BJFinal = a; }
	}
}
