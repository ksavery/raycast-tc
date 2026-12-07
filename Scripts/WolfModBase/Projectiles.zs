// Projectiles in flight are drawn centred on their path, as Wolf3D draws every sprite
// centred on the view's horizon. The packs' sprite art is anchored at its bottom edge
// (Offset 32, 64) so floor objects stand on the floor, which put a rocket fired at eye
// height a half-sprite above where it flies; the TC's own rocket (ROCKA1) is anchored at
// 32, 32. Any missile whose spawn frame is bottom-anchored is shifted down half its height.
class WolfModProjectiles : StaticEventHandler
{
	override void WorldThingSpawned(WorldEvent e)
	{
		let mo = e.Thing;
		if (!mo || !mo.bMISSILE || mo.SpriteOffset.Y != 0) { return; }
		TextureID tex = mo.CurState ? mo.CurState.GetSpriteTexture(0) : TexMan.CheckForTexture("TNT1A0");
		if (!tex.IsValid()) { return; }
		Vector2 ofs = TexMan.GetScaledOffset(tex);
		Vector2 size = TexMan.GetScaledSize(tex);
		if (size.Y <= 0 || ofs.Y < size.Y * 0.75) { return; }
		mo.SpriteOffset.Y = ofs.Y - size.Y / 2;
	}
}
