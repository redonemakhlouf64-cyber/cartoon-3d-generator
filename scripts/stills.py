"""Render review stills: one per shot, a cast lineup and face portraits.

Run inside Blender:
    blender -b --python scripts/stills.py -- --plan output/demo_plan.json --out stills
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
from mathutils import Vector  # noqa: E402

import blender_utils as bu  # noqa: E402
import character_generator  # noqa: E402
import lighting_system  # noqa: E402
import render as renderer  # noqa: E402
from c3d_config import ensure_dirs, get_logger, load_json, setup_logging  # noqa: E402

LOG = get_logger("stills")


def _set_output(scene, width: int, height: int, samples: int) -> None:
    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    if hasattr(scene, "cycles"):
        scene.cycles.samples = samples
        scene.cycles.use_denoising = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"


def _render(scene, path: str) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    scene.render.filepath = os.path.abspath(path)
    bpy.ops.render.render(write_still=True)
    LOG.info("Wrote %s", path)


def _studio(plan: dict, width: int, height: int, samples: int):
    scene = bu.reset_scene()
    renderer._configure_scene(scene, plan)
    _set_output(scene, width, height, samples)
    scene.world = bpy.data.worlds.new("Studio world")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.78, 0.84, 0.90, 1.0)
        bg.inputs[1].default_value = 0.8
    lighting_system.setup_lighting(scene, {"time_of_day": "day", "seed": 3}, quality=0.8)
    coll = bu.get_collection("Studio")
    floor_mat = bu.material("Studio floor", (0.80, 0.83, 0.86), roughness=0.85)
    bu.cube("Studio floor", (0.0, 0.0, -0.06), (14.0, 14.0, 0.12), floor_mat, coll)
    backdrop_mat = bu.material("Studio backdrop", (0.62, 0.72, 0.82), roughness=0.95)
    bu.cube("Studio backdrop", (0.0, 4.0, 2.6), (14.0, 0.2, 5.2), backdrop_mat, coll)
    return scene, coll


def _camera(scene, coll, loc, target, lens=80.0):
    data = bpy.data.cameras.new("Still camera")
    data.lens = lens
    data.sensor_fit = "VERTICAL"
    data.sensor_height = 36.0
    data.dof.use_dof = True
    data.dof.aperture_fstop = 4.0
    cam = bpy.data.objects.new("Still camera", data)
    bu.link(cam, coll)
    cam.location = loc
    tgt = bu.empty("Still target", target, coll, size=0.1)
    data.dof.focus_object = tgt
    bu.aim_camera(cam, tgt)
    scene.camera = cam
    return cam


def _build_character(actor: dict, coll, xy, yaw_deg, expression="joyful"):
    copy = dict(actor)
    copy["from"] = [xy[0], xy[1]]
    copy["to"] = [xy[0], xy[1]]
    copy["yaw"] = yaw_deg
    copy["palette_seed"] = actor.get("palette_seed", 1)
    char = character_generator.build_character(copy, coll, quality=1.0)
    char.root.location = (xy[0], xy[1], 0.0)
    char.root.rotation_euler = (0.0, 0.0, __import__("math").radians(yaw_deg))
    char.set_expression(expression, 1)
    bpy.context.view_layer.update()
    return char


def render_shot_stills(plan: dict, out_dir: str, width: int, height: int, samples: int) -> list[str]:
    paths = []
    for shot in plan["shots"]:
        scene, characters, _ = renderer.build_shot(shot, plan, quality=0.82)
        _set_output(scene, width, height, samples)
        frame = int(shot["start"] + (shot["end"] - shot["start"]) * 0.58)
        scene.frame_set(frame)
        path = os.path.join(out_dir, f"{shot['id']}_{shot['slug']}.png")
        _render(scene, path)
        paths.append(path)
    return paths


def render_lineup(plan: dict, out_dir: str, width: int, height: int, samples: int) -> list[str]:
    paths = []
    cast = {c["id"]: c for c in plan["cast"]}
    hero = cast["hero"]
    dad = cast["companion"]

    scene, coll = _studio(plan, width, height, samples)
    _build_character(hero, coll, (-0.52, 0.0), 0, "joyful")
    _build_character(dad, coll, (0.52, 0.0), 0, "calm")
    _camera(scene, coll, (0.0, -4.6, 1.05), (0.0, 0.0, 1.02), lens=82)
    path = os.path.join(out_dir, "00_cast_lineup.png")
    _render(scene, path)
    paths.append(path)

    # Boy turnaround: three copies facing camera, 3/4 and profile.
    scene, coll = _studio(plan, width, 1080, samples)
    _build_character(hero, coll, (-0.78, 0.0), 0, "joyful")
    _build_character(hero, coll, (0.0, 0.0), 32, "curious")
    _build_character(hero, coll, (0.78, 0.0), 90, "calm")
    _camera(scene, coll, (0.0, -4.4, 0.78), (0.0, 0.0, 0.76), lens=85)
    path = os.path.join(out_dir, "01_boy_turnaround.png")
    _render(scene, path)
    paths.append(path)

    # Face portrait of the boy: the key expression in the short.
    scene, coll = _studio(plan, width, height, samples)
    _build_character(hero, coll, (0.0, 0.0), 0, "guilty")
    _camera(scene, coll, (0.0, -1.65, 1.18), (0.0, 0.0, 1.15), lens=72)
    path = os.path.join(out_dir, "02_boy_portrait.png")
    _render(scene, path)
    paths.append(path)

    scene, coll = _studio(plan, width, height, samples)
    _build_character(dad, coll, (0.0, 0.0), 0, "angry")
    _camera(scene, coll, (0.0, -2.0, 1.55), (0.0, 0.0, 1.52), lens=72)
    path = os.path.join(out_dir, "03_dad_portrait.png")
    _render(scene, path)
    paths.append(path)
    return paths


def main(argv: list[str] | None = None) -> int:
    setup_logging()
    if argv is None:
        argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", default="output/demo_plan.json")
    parser.add_argument("--out", default="stills")
    parser.add_argument("--width", type=int, default=720)
    parser.add_argument("--height", type=int, default=1280)
    parser.add_argument("--samples", type=int, default=24)
    args = parser.parse_args(argv)

    config = renderer.load_config()
    ensure_dirs()
    plan_path = args.plan if os.path.isabs(args.plan) else os.path.join(os.getcwd(), args.plan)
    plan = load_json(plan_path)
    try:
        paths = render_shot_stills(plan, args.out, args.width, args.height, args.samples)
        paths += render_lineup(plan, args.out, args.width, args.height, args.samples)
        print(f"STILLS OK: {len(paths)} images")
        for path in paths:
            print(path)
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"STILLS FAILED: {exc}")
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
