"""Render a small contact sheet of key frames so framing can be reviewed fast.

Usage (inside Blender):
    blender -b --python scripts/preview_sheet.py -- --plan output/plan.json \
        --out output/preview --scale 0.5 --samples 12

For every shot it renders three frames (early / middle / late), which makes
camera framing, character placement and lighting problems obvious without
rendering the full animation.
"""
from __future__ import annotations

import argparse
import os
import sys
import time

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

import bpy  # noqa: E402

import render as renderer  # noqa: E402
from c3d_config import ensure_dirs, load_config, load_json, setup_logging  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    setup_logging()
    if argv is None:
        argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", default="output/plan.json")
    parser.add_argument("--out", default="output/preview")
    parser.add_argument("--scale", type=float, default=0.5)
    parser.add_argument("--samples", type=int, default=12)
    parser.add_argument("--quality", type=float, default=0.55)
    args = parser.parse_args(argv)

    load_config()
    plan = load_json(args.plan)
    out_dir = os.path.abspath(args.out)
    os.makedirs(out_dir, exist_ok=True)

    t0 = time.time()
    for index, shot in enumerate(plan["shots"], start=1):
        scene, _characters, _env = renderer.build_shot(shot, plan, quality=args.quality)
        scene.render.resolution_percentage = max(10, int(round(args.scale * 100)))
        if hasattr(scene, "cycles"):
            scene.cycles.samples = args.samples
            scene.cycles.use_denoising = True
        lo, hi = int(shot["start"]), int(shot["end"])
        frames = [int(lo + (hi - lo) * f) for f in (0.15, 0.5, 0.85)]
        for frame in frames:
            scene.frame_set(frame)
            path = os.path.join(out_dir, f"preview_shot{index:02d}_{frame:04d}.png")
            scene.render.filepath = path
            bpy.ops.render.render(write_still=True)
            print(f"PREVIEW {shot['id']} frame {frame} -> {path}")
    print(f"PREVIEW DONE shots={len(plan['shots'])} seconds={time.time() - t0:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
