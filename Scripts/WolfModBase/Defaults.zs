// The mod's own defaults for some of the TC's options, set once (like AReyeP's
// AReyePDefaults): dynamic lights on. After that the player's own choices stand.
// wolfmod_defaults (CVarInfo) records which set was applied.
class WolfModDefaults : StaticEventHandler
{
	const DEFAULTSSET = 1;

	override void UiTick()
	{
		CVar applied = CVar.FindCVar("wolfmod_defaults");
		if (!applied || applied.GetInt() >= DEFAULTSSET) { return; }

		CVar lights = CVar.FindCVar("g_dynamiclights");
		if (lights) { lights.SetBool(true); }
		applied.SetInt(DEFAULTSSET);
	}
}
