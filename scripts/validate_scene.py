"""Fast CI smoke test: build the first shot, verify the rig, render one still.

Run inside Blender:
    blender -b --python scripts/validate_scene.py -- --plan output/plan.json
Exit code 0 means the scene graph is sound and the still is not blank.
"""
from __future__ import annotations

import argparse
import os
import sys
import traceback

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

import bpy  # noqa: E402

import render as renderer  # noqa: E402
from c3d_config import ensure_dirs, load_config, load_json, setup_logging  # noqa: E402


def _check_still(path: str) -> tuple[float, float]:
    image = bpy.data.images.load(path, check_existing=False)
    pixels = list(image.pixels[:])
    rgb = [pixels[i] for i in range(0, len(pixels), 4)]
    n = max(1, len(rgb))
    mean = sum(rgb) / n
    variance = sum((v - mean) ** 2 for v in rgb) / n
    return mean, variance ** 0.5


def main(argv: list[str] | None = None) -> int:
    setup_logging()
    if argv is None:
        argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", default="output/plan.json")
    parser.add_argument("--idea", default=os.environ.get(
        "VIDEO_IDEA", "A little boy runs through a green forest while a friendly giraffe follows him."))
    parser.add_argument("--out", default="output/validate.png")
    args = parser.parse_args(argv)

    config = load_config()
    plan_path = args.plan if os.path.isabs(args.plan) else os.path.join(os.getcwd(), args.plan)
    if os.path.exists(plan_path):
        plan = load_json(plan_path)
    else:
        plan = renderer._build_plan_from_idea(
            argparse.Namespace(idea=args.idea, duration=None, preset="preview", shards=1), config)

    try:
        shot = plan["shots"][0]
        scene, characters, env_info = renderer.build_shot(shot, plan, quality=0.55)
        scene.render.resolution_percentage = 40
        if hasattr(scene, "cycles"):
            scene.cycles.samples = 8
        scene.frame_set(int(shot["start"]))
        ensure_dirs()
        out = os.path.abspath(args.out)
        scene.render.filepath = out
        bpy.ops.render.render(write_still=True)

        meshes = [o for o in bpy.data.objects if o.type == "MESH"]
        lights = [o for o in bpy.data.objects if o.type == "LIGHT"]
        cameras = [o for o in bpy.data.objects if o.type == "CAMERA"]
        assert len(meshes) >= 60, f"Only {len(meshes)} meshes built"
        assert len(lights) >= 2, f"Only {len(lights)} lights built"
        assert len(cameras) == 1, f"Expected 1 camera, found {len(cameras)}"
        assert scene.camera is not None, "Scene has no active camera"
        for char in characters:
            assert len(char.joints) >= 8, f"{char.id} rig has too few joints"
            assert char.parts, f"{char.id} has no mesh parts"
            assert char.eyelids, f"{char.id} has no eyelids"

        mean, stddev = _check_still(out)
        assert 0.01 < mean < 0.99, f"Still looks blank (mean={mean:.4f})"
        assert stddev > 0.01, f"Still has no contrast (std={stddev:.4f})"
        print(f"VALIDATION OK objects={len(bpy.data.objects)} meshes={len(meshes)} "
              f"brightness={mean:.3f} contrast={stddev:.3f} still={out}")
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"VALIDATION FAILED: {exc}")
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
