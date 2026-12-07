// Dynamic lighting & sector shading for Team RayCast TC (OEO, OEL). The TC's own
// lamps (Origins uses Spear's) are handled by WolfModLighting; Legacy's are its
// statics flagged as lights in Editstate.wle (OelCeilingLight / OelFloorLight).
class RaycastTcLights : WolfModLighting
{
	override bool Active() { return RaycastTcGame.Playing(); }
	override String ShadeCVarName() { return "raycast_tc_shadestrength"; }

	// Ceiling lamps with a floor pool drawn in (found by their sprite rows): OEO's only
	override String PoolSprites() { return RaycastTcGame.CurrentFamily() == "OEO" ? "O016X0" : ""; }
	override String PoolDataSet()
	{
		ParsedMap pm = RaycastTcGame.CurrentMap();
		return pm ? GameExtension.GetDataSet(pm.extension) : "";
	}

	override bool IsEmitter(Actor mo)
	{
		return mo is "OelCeilingLight" || mo is "OelFloorLight" || OerHalos.Kind(mo.GetClassName()) > 0;
	}

	override void ApplyLight(Actor mo)
	{
		if (!GameExtension.LightsOn()) { Dark(mo); return; }

		// Origins Remastered's halos (Shading::PopulateHalos): around each lamp two, out to
		// 0.63 and 0.89 tiles (radius^2 0.4, 0.8), around each fire two out to 0.71 and 1
		// tile whose strength flickers (8 random steps of -4..4)
		int halo = OerHalos.Kind(mo.GetClassName());
		if (halo == 1)
		{
			Game.AttachLight(mo, 57, 0xFFF0D0, (0, 0, 40));
			Boost(mo, 40, 0xFFF0D0, 40);
			return;
		}
		if (halo == 2)
		{
			mo.A_AttachLight("Light", DynamicLight.RandomFlickerLight, 0xFF9030, 52, 64, DynamicLight.LF_ATTENUATE | DynamicLight.LF_DONTLIGHTSELF, (0, 0, 24));
			Boost(mo, 45, 0xFF9030, 24);
			return;
		}

		if (mo is "OelCeilingLight") // hanging lamps: a downward spot
		{
			Game.AttachLight(mo, 64, 0xFFE0A0, (0, 0, 56), DynamicLight.LF_SPOT, 20, 55, 90);
			Boost(mo, 48, 0xFFE0A0, 48);
		}
		else // torches, candles, fires
		{
			Game.AttachLight(mo, 80, 0xFF9030, (0, 0, 48));
			Boost(mo, 56, 0xFF9030, 48);
		}
	}
}
