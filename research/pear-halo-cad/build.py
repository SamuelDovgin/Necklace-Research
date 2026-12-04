"""Build the pendants listed in pendant.json.

    python build.py                      every variant
    python build.py 104-29 151-29        the named ones
    python build.py --preview 104-29     quick renders into cad/build/previews; no .blend, GLB or sheets
    python build.py --no-render          layout and solids only: DXF, CSV, STL and measurements

Steps, each of which can also be run on its own:

    gallery_layout.py   plan layout, DXFs and the melee and bead table
    build_solids.py     solids, fit checks, STL and measurements
    build_blender.py    Blender file, four renders and GLB (run inside Blender)
    make_plates.py      WebP views, plates, comparison sheets and variants.js for the page

Blender is found from the BLENDER environment variable, the PATH, or the usual macOS locations.
"""
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import build_solids
import gallery_layout
import make_plates

ROOT = Path(__file__).resolve().parent
BLENDER_PLACES = ("~/Applications/Blender.app/Contents/MacOS/Blender",
                  "/Applications/Blender.app/Contents/MacOS/Blender")


def blender():
    places = [os.environ.get("BLENDER"), shutil.which("blender"), shutil.which("Blender"),
              *(str(Path(p).expanduser()) for p in BLENDER_PLACES)]
    found = next((p for p in places if p and Path(p).exists()), None)
    assert found, "Blender not found: set the BLENDER environment variable to its executable"
    return found


def main(args):
    flags = {a for a in args if a.startswith("--")}
    unknown = flags - {"--preview", "--no-render"}
    assert not unknown, f"unknown option {sorted(unknown)}"
    only = [a for a in args if not a.startswith("--")]
    names = [v["id"] for v in gallery_layout.variants(only)]
    started = time.time()

    print(f"Layout and solids for {', '.join(names)}", flush=True)
    gallery_layout.main(only)
    build_solids.main(only)
    if "--no-render" in flags:
        return

    preview = "--preview" in flags
    print(f"Blender: {'previews' if preview else 'files and renders'}", flush=True)
    command = [blender(), "--background", "--python-exit-code", "2", "--python", str(ROOT / "build_blender.py"),
               "--", *names, *(["--preview"] if preview else [])]
    log = ROOT / "cad" / "build" / "blender.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("w") as out:
        result = subprocess.run(command, stdout=out, stderr=subprocess.STDOUT, cwd=ROOT)
    assert result.returncode == 0, f"Blender failed; see {log}"
    if preview:
        print(f"Previews are in {ROOT / 'cad' / 'build' / 'previews'}")
    else:
        make_plates.main(only)
    print(f"Done in {time.time() - started:.0f} s")


if __name__ == "__main__":
    main(sys.argv[1:])
