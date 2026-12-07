// ClassicStats subclass that prevents boss and secret completion screens
// (which start at sp_state == 10) from auto-advancing on lingering fire/use input.
class WolfModStats : ClassicStats
{
	override void updateStats()
	{
		if (sp_state == 10 || sp_state == 11)
		{
			acceleratestage = 0;
		}
		Super.updateStats();
	}
}
