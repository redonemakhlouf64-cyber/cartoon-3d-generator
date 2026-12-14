"""Convert a story into a concrete, renderable shot plan.

The plan is pure data (JSON) so the Blender renderer, the GitHub Actions
sharding logic, and the tests all agree on exactly what will be rendered.
"""
from __future__ import annotations

import argparse
import math
import os
import sys
from pathlib import Path

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from c3d_config import ensure_dirs, get_logger, load_config, load_json, preset_config, save_json, setup_logging
from shards import compute_shards
from species_catalog import species_height

LOG = get_logger("planner")

# How far each action travels in a shot (metres) and how the camera behaves.
ACTION_TRAVEL = {
    "run": 5.2, "walk": 2.2, "jump": 0.7, "play": 2.6, "dance": 1.2,
    "sleep": 0.0, "explore": 2.8, "graze": 0.4, "talk": 0.5,
    "look": 0.3, "fly": 3.0, "swim": 1.6, "idle": 0.2,
}

CAMERA_MOVES = {
    "crane_wide": {"move": "crane_down", "size": "wide", "lens": 38, "fstop": 5.6},
    "push_in": {"move": "push_in", "size": "medium", "lens": 45, "fstop": 4.0},
    "follow": {"move": "follow", "size": "wide", "lens": 40, "fstop": 5.0},
    "low_angle": {"move": "low_orbit", "size": "medium", "lens": 35, "fstop": 4.0},
    "orbit_out": {"move": "orbit_out", "size": "wide", "lens": 42, "fstop": 5.6},
}

# Per-scene path direction (degrees, 0 = screen right) and framing choices.
SCENE_STAGING = [
    {"path_deg": 0, "side": 1.0, "azimuth": 26, "elevation": 18},
    {"path_deg": 8, "side": 1.2, "azimuth": 34, "elevation": 6},
    {"path_deg": -6, "side": 1.0, "azimuth": 20, "elevation": 10},
    {"path_deg": 18, "side": 0.9, "azimuth": 48, "elevation": 7},
    {"path_deg": 0, "side": 1.1, "azimuth": 8, "elevation": 12},
]


def _direction(deg: float) -> tuple[float, float]:
    rad = math.radians(deg)
    return math.cos(rad), math.sin(rad)


def _yaw_for(dx: float, dy: float) -> float:
    """Character local forward is -Y, so yaw = atan2(dx, -dy)."""
    return math.degrees(math.atan2(dx, -dy))


def _offset(xy: tuple[float, float], dx: float, dy: float) -> list[float]:
    return [round(xy[0] + dx, 3), round(xy[1] + dy, 3)]


def plan_story(story: dict, config: dict, preset: str = "preview",
               shards: int | None = None) -> dict:
    video = config.get("video", {})
    render_cfg = config.get("render", {})
    preset_cfg = preset_config(config, preset)
    fps = int(story.get("fps") or video.get("fps", 24))

    cast_by_id = {c["id"]: dict(c) for c in story["cast"]}
    for character in cast_by_id.values():
        character["height"] = float(character.get("height") or species_height(character["kind"]))

    shots: list[dict] = []
    cursor = 1
    for scene in story["scenes"]:
        staging = SCENE_STAGING[min(scene["index"] - 1, len(SCENE_STAGING) - 1)]
        camera = dict(CAMERA_MOVES.get(scene["camera_intent"], CAMERA_MOVES["crane_wide"]))
        camera["azimuth"] = staging["azimuth"]
        camera["elevation"] = staging["elevation"]
        action = scene["action"]
        travel = ACTION_TRAVEL.get(action, 1.5)
        if action in {"sleep", "talk", "look", "graze", "dance", "idle"}:
            travel *= 0.35
        dx, dy = _direction(staging["path_deg"])
        length = int(scene["duration_frames"])
        hero = cast_by_id["hero"]
        companion = cast_by_id.get("companion")

        hero_from = _offset((0.0, 0.0), -dx * travel / 2, -dy * travel / 2)
        hero_to = _offset((0.0, 0.0), dx * travel / 2, dy * travel / 2)
        hero_yaw = _yaw_for(dx, dy) if travel > 0.05 else 0.0
        actors = [{
            "id": "hero", "kind": hero["kind"], "role": "hero", "height": hero["height"],
            "palette_seed": hero.get("palette_seed", story["seed"]),
            "from": hero_from, "to": hero_to, "yaw": round(hero_yaw, 2),
            "action": action, "focus": True,
        }]

        if "companion" in scene["actors"] and companion:
            # Companion follows slightly behind and beside the hero.  The
            # lateral offset uses the camera azimuth so the two characters are
            # separated on screen instead of overlapping in depth.
            az = math.radians(float(camera.get("azimuth", 22.0)))
            side_vec = (math.cos(az), math.sin(az))
            back = travel * 0.22 + 0.55
            lateral = 0.75 + companion["height"] * 0.30 * staging["side"]
            comp_from = _offset((hero_from[0] - dx * back + side_vec[0] * lateral,
                                 hero_from[1] - dy * back + side_vec[1] * lateral), 0, 0)
            comp_to = _offset((hero_to[0] - dx * back + side_vec[0] * lateral,
                               hero_to[1] - dy * back + side_vec[1] * lateral), 0, 0)
            companions = [{
                "id": "companion", "kind": companion["kind"], "role": "companion",
                "height": companion["height"],
                "palette_seed": companion.get("palette_seed", story["seed"] + 7),
                "from": comp_from, "to": comp_to, "yaw": round(hero_yaw, 2),
                "action": action if action in {"run", "walk", "play", "jump", "fly", "swim"} else "idle",
                "focus": False,
            }]
            actors.extend(companions)

        shot = {
            "id": f"shot{scene['index']:02d}",
            "scene": scene["index"],
            "slug": scene["slug"],
            "start": cursor,
            "end": cursor + length - 1,
            "duration_frames": length,
            "environment": scene["environment"],
            "time_of_day": scene["time_of_day"],
            "mood": story.get("mood", "joyful"),
            "action": action,
            "description": scene["description"],
            "camera": {
                **camera,
                "target_height_frac": 0.55,
                "handheld": 0.15 if camera["move"] in {"follow", "low_orbit"} else 0.06,
            },
            "actors": actors,
            "seed": (story["seed"] + scene["index"] * 977) % 99991,
        }
        shots.append(shot)
        cursor = shot["end"] + 1

    frame_start = 1
    frame_end = cursor - 1
    plan = {
        "schema": 1,
        "idea": story["idea"],
        "title": story["title"],
        "language": story.get("language", "en"),
        "seed": story["seed"],
        "fps": fps,
        "preset": preset,
        "width": int(preset_cfg["width"]),
        "height": int(preset_cfg["height"]),
        "render": {
            "engine": preset_cfg.get("engine", "CYCLES"),
            "samples": int(preset_cfg.get("samples", 16)),
            "denoise": bool(preset_cfg.get("denoise", True)),
            "resolution_percentage": int(preset_cfg.get("resolution_percentage", 100)),
        },
        "quality": dict(config.get("quality", {})),
        "frame_start": frame_start,
        "frame_end": frame_end,
        "frame_count": frame_end - frame_start + 1,
        "duration_seconds": round((frame_end - frame_start + 1) / fps, 2),
        "shots": shots,
        "cast": list(cast_by_id.values()),
        "shard_count": int(shards or render_cfg.get("default_shards", 4)),
    }
    plan["shards"] = compute_shards(frame_start, frame_end, plan["shard_count"])
    validate_plan(plan)
    return plan


def validate_plan(plan: dict) -> None:
    shots = plan.get("shots") or []
    if not shots:
        raise ValueError("Plan has no shots")
    if shots[0]["start"] != 1:
        raise ValueError("First shot must start at frame 1")
    for prev, nxt in zip(shots, shots[1:]):
        if nxt["start"] != prev["end"] + 1:
            raise ValueError(f"Gap between {prev['id']} and {nxt['id']}")
        if nxt["duration_frames"] <= 0:
            raise ValueError(f"Shot {nxt['id']} has non-positive duration")
    if shots[-1]["end"] != plan["frame_end"]:
        raise ValueError("Last shot does not end at frame_end")
    for shot in shots:
        if not shot["actors"]:
            raise ValueError(f"Shot {shot['id']} has no actors")
        for actor in shot["actors"]:
            if len(actor["from"]) != 2 or len(actor["to"]) != 2:
                raise ValueError(f"Bad path on {shot['id']}/{actor['id']}")
    ranges = plan.get("shards") or []
    if ranges:
        if ranges[0]["start"] != 1 or ranges[-1]["end"] != plan["frame_end"]:
            raise ValueError("Shards do not cover the frame range")
        for prev, nxt in zip(ranges, ranges[1:]):
            if nxt["start"] != prev["end"] + 1:
                raise ValueError("Shards are not contiguous")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Plan shots from a story JSON file.")
    parser.add_argument("--story", default="output/story.json")
    parser.add_argument("--out", default="output/plan.json")
    parser.add_argument("--preset", default=None)
    parser.add_argument("--shards", type=int, default=None)
    parser.add_argument("--config", default=None)
    args = parser.parse_args(argv)

    setup_logging()
    config = load_config(args.config)
    preset = args.preset or config.get("render", {}).get("default_preset", "preview")
    story_path = Path(args.story)
    if not story_path.is_absolute():
        story_path = Path.cwd() / story_path
    story = load_json(story_path)
    plan = plan_story(story, config, preset=preset, shards=args.shards)
    ensure_dirs()
    out = Path(args.out)
    if not out.is_absolute():
        out = Path.cwd() / out
    save_json(out, plan)
    print(f"Plan: {plan['title']}")
    print(f"  {plan['width']}x{plan['height']} @ {plan['fps']}fps, {plan['duration_seconds']}s "
          f"({plan['frame_count']} frames, {len(plan['shots'])} shots, {len(plan['shards'])} shards)")
    for shot in plan["shots"]:
        print(f"  {shot['id']} [{shot['start']:>4}-{shot['end']:>4}] {shot['environment']:<8} "
              f"{shot['action']:<8} cam={shot['camera']['move']}")
    LOG.info("Plan written to %s", out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
