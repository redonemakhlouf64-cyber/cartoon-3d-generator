"""Headless Blender renderer for Cartoon 3D Generator.

Usage (inside Blender):
    blender -b --python scripts/render.py -- --plan output/plan.json \
        --start 1 --end 240 --out renders/shard_00

    blender -b --python scripts/render.py -- --idea "A boy meets a giraffe" --still

The renderer builds each shot as its own scene, renders the requested frame
range, and writes a JSON manifest so CI can detect partial failures.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
import traceback

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

import bpy  # noqa: E402

import blender_utils as bu  # noqa: E402
import camera_system  # noqa: E402
import character_generator  # noqa: E402
import environment_generator  # noqa: E402
import animation_engine  # noqa: E402
import lighting_system  # noqa: E402
import props as prop_generator  # noqa: E402
from c3d_config import (  # noqa: E402
    RENDERS_DIR, ensure_dirs, get_logger, load_config, load_json, save_json, setup_logging,
)

LOG = get_logger("render")

EXPRESSION_BY_SLUG = {
    "establishing": "joyful",
    "encounter": "curious",
    "play": "joyful",
    "wonder": "surprised",
    "resolution": "calm",
}


def _configure_scene(scene, plan: dict) -> None:
    render_cfg = plan.get("render", {})
    quality = plan.get("quality", {})
    width = int(plan.get("width", 480))
    height = int(plan.get("height", 854))

    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = int(render_cfg.get("resolution_percentage", 100))
    scene.render.fps = int(plan.get("fps", 24))
    scene.render.fps_base = 1.0
    scene.render.film_transparent = bool(quality.get("film_transparent", False))
    scene.render.use_compositing = False
    scene.render.use_sequencer = False
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.render.image_settings.color_depth = "8"
    scene.render.image_settings.compression = 20
    scene.render.use_file_extension = True
    scene.render.threads_mode = "AUTO"

    engine = str(render_cfg.get("engine", "CYCLES")).upper()
    if engine.startswith("EEVEE"):
        scene.render.engine = "BLENDER_EEVEE_NEXT" if bpy.app.version >= (4, 2, 0) else "BLENDER_EEVEE"
        if hasattr(scene, "eevee"):
            scene.eevee.taa_render_samples = int(render_cfg.get("samples", 32))
            for flag in ("use_shadows", "use_soft_shadows", "use_gtao"):
                if hasattr(scene.eevee, flag):
                    setattr(scene.eevee, flag, True)
    else:
        scene.render.engine = "CYCLES"
        scene.cycles.device = "CPU"
        scene.cycles.samples = int(render_cfg.get("samples", 16))
        scene.cycles.use_denoising = bool(render_cfg.get("denoise", True))
        try:
            scene.cycles.denoiser = "OPENIMAGEDENOISE"
        except TypeError:
            pass
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.02
        scene.cycles.max_bounces = 6
        scene.cycles.diffuse_bounces = 2
        scene.cycles.glossy_bounces = 3
        scene.cycles.transmission_bounces = 2
        scene.cycles.transparent_max_bounces = 4
        scene.cycles.caustics_reflective = False
        scene.cycles.caustics_refractive = False
        scene.render.use_persistent_data = True

    view_transform = quality.get("view_transform", "AgX")
    try:
        scene.view_settings.view_transform = view_transform
    except TypeError:
        scene.view_settings.view_transform = "Standard"
    look = quality.get("look")
    if look:
        try:
            scene.view_settings.look = look
        except TypeError:
            LOG.warning("Colour look %r is unavailable in this Blender build", look)
    # Exposure is set per shot from the lighting preset (see build_shot).


def _setup_atmosphere(scene, fog_color) -> None:
    """Distance haze from the Cycles mist pass, composited over the image.

    This softens the far terrain into the sky, which is what sells the sense of
    scale in a stylised outdoor scene.
    """
    try:
        world = scene.world
        if world is not None:
            world.mist_settings.start = 14.0
            world.mist_settings.depth = 52.0
            world.mist_settings.falloff = "LINEAR"
        view_layer = scene.view_layers[0]
        view_layer.use_pass_mist = True

        scene.use_nodes = True
        tree = scene.node_tree
        tree.nodes.clear()
        nodes, links = tree.nodes, tree.links
        rl = nodes.new("CompositorNodeRLayers")
        rl.location = (-500, 200)
        mix = None
        try:
            mix = nodes.new("CompositorNodeMixRGB")
            mix.blend_type = "MIX"
            factor_input = mix.inputs[0]
            color_a = mix.inputs[1]
            color_b = mix.inputs[2]
            out_socket = mix.outputs[0]
        except RuntimeError:
            mix = None
        if mix is None:
            scene.use_nodes = False
            view_layer.use_pass_mist = False
            return
        mix.location = (0, 200)
        color_b.default_value = (*bu.linear(fog_color), 1.0)

        expand = nodes.new("CompositorNodeMath")
        expand.operation = "MULTIPLY"
        expand.inputs[1].default_value = 1.15
        expand.location = (-250, -80)
        clamp = nodes.new("CompositorNodeMath")
        clamp.operation = "MINIMUM"
        clamp.inputs[1].default_value = 0.88
        clamp.location = (-100, -80)
        comp = nodes.new("CompositorNodeComposite")
        comp.location = (260, 200)

        links.new(rl.outputs["Mist"], expand.inputs[0])
        links.new(expand.outputs[0], clamp.inputs[0])
        links.new(clamp.outputs[0], factor_input)
        links.new(rl.outputs["Image"], color_a)
        links.new(out_socket, comp.inputs["Image"])
        scene.use_compositing = True
    except Exception:  # noqa: BLE001 - haze is decorative, never fail a render
        try:
            scene.use_nodes = False
            scene.use_compositing = False
        except Exception:  # noqa: BLE001
            pass


def build_shot(shot: dict, plan: dict, quality: float = 1.0):
    scene = bu.reset_scene()
    _configure_scene(scene, plan)
    coll = bu.get_collection("Shot")
    light_info = lighting_system.setup_lighting(scene, shot, quality=quality)
    scene.view_settings.exposure = float(light_info.get("exposure", 0.1))
    _setup_atmosphere(scene, light_info.get("fog_color", (0.86, 0.93, 1.0)))
    env_info = environment_generator.build_environment(scene, shot, quality=quality, collection=coll)

    characters = []
    default_expression = shot.get("expression") or EXPRESSION_BY_SLUG.get(shot.get("slug", ""), "joyful")
    for actor in shot["actors"]:
        char = character_generator.build_character(actor, coll, quality=quality)
        animation_engine.animate_actor(
            char, actor, shot, expression=actor.get("expression", default_expression))
        characters.append(char)

    if shot.get("props"):
        prop_generator.build_props(shot, characters, coll)

    # Companion looks at the hero during the encounter beat.
    if shot.get("slug") == "encounter" and len(shot["actors"]) > 1:
        hero = shot["actors"][0]
        hero_pos = hero["from"]
        companion_char = characters[1]
        animation_engine.head_turn_to(companion_char, hero_pos[0], hero_pos[1],
                                      shot["start"] + 10, shot["end"] - 10)

    camera_system.setup_camera(shot, [c.height for c in characters], collection=coll, quality=quality)
    scene.frame_start = int(shot["start"])
    scene.frame_end = int(shot["end"])
    scene.frame_set(int(shot["start"]))
    return scene, characters, env_info


def _write_manifest(path, payload):
    ensure_dirs()
    save_json(path, payload)


def render(plan: dict, start: int, end: int, out_dir: str, still: bool = False,
           still_frame: int | None = None, save_blend: bool = False,
           quality: float = 1.0, manifest_path: str | None = None) -> dict:
    ensure_dirs()
    os.makedirs(out_dir, exist_ok=True)
    t0 = time.time()
    rendered = 0
    shot_log = []
    saved_blend = False

    for shot in plan["shots"]:
        lo = max(int(shot["start"]), int(start))
        hi = min(int(shot["end"]), int(end))
        if lo > hi:
            continue
        scene, characters, env_info = build_shot(shot, plan, quality=quality)
        scene.frame_start = lo
        scene.frame_end = hi
        scene.frame_set(lo)
        scene.render.filepath = os.path.join(os.path.abspath(out_dir), "frame_")

        if save_blend and not saved_blend:
            blend_path = os.path.join(os.path.dirname(os.path.abspath(out_dir)), "scene_shot01.blend")
            try:
                bpy.ops.wm.save_as_mainfile(filepath=blend_path, check_existing=False)
                saved_blend = True
                LOG.info("Saved debug .blend to %s", blend_path)
            except RuntimeError as exc:
                LOG.warning("Could not save .blend: %s", exc)

        shot_start = time.time()
        if still:
            frame = int(still_frame if still_frame is not None else lo)
            scene.frame_set(frame)
            scene.render.filepath = os.path.join(os.path.abspath(out_dir), "still.png")
            bpy.ops.render.render(write_still=True)
            rendered += 1
            break
        else:
            bpy.ops.render.render(animation=True)
            rendered += hi - lo + 1
        elapsed = time.time() - shot_start
        LOG.info("Shot %s frames %d-%d rendered in %.1fs", shot["id"], lo, hi, elapsed)
        shot_log.append({"id": shot["id"], "start": lo, "end": hi, "seconds": round(elapsed, 2)})

    if rendered == 0:
        raise RuntimeError(f"No frames rendered for range {start}-{end}")

    payload = {
        "status": "ok",
        "start": start,
        "end": end,
        "frames_rendered": rendered,
        "out_dir": os.path.abspath(out_dir),
        "still": still,
        "shots": shot_log,
        "seconds": round(time.time() - t0, 2),
        "blender": bpy.app.version_string,
        "engine": plan.get("render", {}).get("engine"),
        "width": plan.get("width"),
        "height": plan.get("height"),
        "fps": plan.get("fps"),
        "preset": plan.get("preset"),
    }
    if manifest_path:
        _write_manifest(manifest_path, payload)
    return payload


def _build_plan_from_idea(args, config: dict) -> dict:
    from scene_planner import plan_story
    from story_generator import build_story

    video = config.get("video", {})
    idea = args.idea or os.environ.get("VIDEO_IDEA")
    if not idea:
        raise SystemExit("No --plan and no --idea/VIDEO_IDEA supplied.")
    story = build_story(idea, duration=args.duration or video.get("default_seconds", 40),
                        fps=int(video.get("fps", 24)),
                        min_seconds=float(video.get("min_seconds", 30)),
                        max_seconds=float(video.get("max_seconds", 60)))
    plan = plan_story(story, config, preset=args.preset, shards=args.shards)
    save_json(os.path.join(os.getcwd(), "output", "story.json"), story)
    save_json(os.path.join(os.getcwd(), "output", "plan.json"), plan)
    return plan


def parse_args(argv: list[str] | None = None):
    parser = argparse.ArgumentParser(description="Render a Cartoon 3D plan with Blender.")
    parser.add_argument("--plan", default=None)
    parser.add_argument("--idea", default=None)
    parser.add_argument("--duration", type=float, default=None)
    parser.add_argument("--preset", default="preview")
    parser.add_argument("--shards", type=int, default=None)
    parser.add_argument("--start", type=int, default=None)
    parser.add_argument("--end", type=int, default=None)
    parser.add_argument("--out", default=None)
    parser.add_argument("--still", action="store_true")
    parser.add_argument("--frame", type=int, default=None)
    parser.add_argument("--save-blend", action="store_true")
    parser.add_argument("--quality", type=float, default=1.0)
    parser.add_argument("--manifest", default=None)
    parser.add_argument("--config", default=None)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    setup_logging()
    if argv is None:
        argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    args = parse_args(argv)
    config = load_config(args.config)

    if args.plan:
        plan_path = args.plan if os.path.isabs(args.plan) else os.path.join(os.getcwd(), args.plan)
        plan = load_json(plan_path)
    else:
        plan = _build_plan_from_idea(args, config)

    start = args.start if args.start is not None else int(plan["frame_start"])
    end = args.end if args.end is not None else int(plan["frame_end"])
    out_dir = args.out or os.path.join(str(RENDERS_DIR), "frames")
    manifest = args.manifest or os.path.join(
        os.getcwd(), "output", f"render_{start:04d}_{end:04d}.json")

    LOG.info("Rendering %s: %dx%d, frames %d-%d, %d shots",
             plan.get("title"), plan["width"], plan["height"], start, end, len(plan["shots"]))
    try:
        result = render(plan, start, end, out_dir, still=args.still,
                        still_frame=args.frame, save_blend=args.save_blend,
                        quality=args.quality, manifest_path=manifest)
    except Exception as exc:  # noqa: BLE001
        LOG.error("Render failed: %s", exc)
        traceback.print_exc()
        _write_manifest(manifest, {"status": "failed", "error": str(exc),
                                   "traceback": traceback.format_exc(),
                                   "start": start, "end": end,
                                   "blender": bpy.app.version_string})
        return 1
    LOG.info("Render finished: %d frames in %.1fs", result["frames_rendered"], result["seconds"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
