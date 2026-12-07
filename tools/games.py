"""The games this repo stages (tools/stage.py). Extras: (glob inside the source, pk3 folder, exclude glob)."""
DATA_PK3 = "RaycastTc-data.pk3"
GAMES = [
    dict(title="Operation Eisenfaust: Origins", ext="OEO", source_ext="SOD", gamemaps_md5="d9e0ef93", palette="Spear.pal", pic_transparent=255, digisounds=True, adlibsfx=True, skies=(252, 315),
         extras=[("*HELPART.SOD", "Data/OEO", ""), ("*INTART??.SOD", "Data/OEO", "")],
         download="OEF_origins.2.rar (Wolf3D.net) — extract it into your downloads folder"),
    dict(title="Operation Eisenfaust: Origins Remastered", ext="OER", source_ext="SOD", gamemaps_md5="02aa1053", palette="Spear.pal", pic_transparent=255, digisounds=True, adlibsfx=True,skies=(252, 315),
         extras=[("*HELPART.SOD", "Data/OER", ""), ("*INTART??.SOD", "Data/OER", "")],
         download="Origins_Remastered.9.zip (ModDB, Origins Remastered Edition 2020)"),
    dict(title="Operation Eisenfaust: Legacy", ext="OEL", source_ext="WL6", gamemaps_md5="e3d18c42", palette="Wolf3D.pal", wallpatches=(228, 355), skies=(349, 428),
         download="Legacy_105f (ModDB / Archive.org) — install or extract the Legacy folder into your downloads folder",
         extras=[("Music/*.ogg", "Music/OEL", ""), ("Sounds/*.ogg", "Sounds/OEL", ""), ("*HELPART.WL6", "Data/OEL", ""), ("Logs/*.wl6", "Data/OEL/Logs", "")]),
]
