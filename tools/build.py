#!/usr/bin/env python3
"""Build Wolf3D-TC.ipk3 and the mod pk3 into run/."""
import os
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TC = Path(os.environ.get("WOLF3D_TC", ROOT.parent / "Wolf3D-TC-3.0")).resolve()
SKIP = {".git", "run", "tools", "docs", "release", "dist", "__pycache__", ".venv"}


def pack_dir(src: Path, out: Path) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(src.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(src)
            if any(part in SKIP or part.startswith(".") for part in rel.parts):
                continue
            z.write(p, rel.as_posix())
            count += 1
    print(f"{out} ({count} files)")


def main() -> None:
    suffix = "-test" if "-test" in sys.argv else ""
    run = ROOT / "run"
    if TC.is_dir():
        pack_dir(TC, run / f"Wolf3D-TC{suffix}.ipk3")
    pack_dir(ROOT, run / f"RaycastTc{suffix}.pk3")


if __name__ == "__main__":
    main()
