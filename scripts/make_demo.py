"""Build the hand-authored 'Johny and the Sugar' demo plan.

The generic story grammar is great for open-ended ideas, but this short needs
exact beats, exact dialogue timing and props.  The plan it writes is the same
schema the renderer and the GitHub Actions sharding already use.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

from c3d_config import ensure_dirs, load_config, preset_config, save_json  # noqa: E402
from scene_planner import validate_plan  # noqa: E402
from shards import compute_shards  # noqa: E402

ROOT = Path(_SCRIPT_DIR).resolve().parent
SPEC_PATH = ROOT / "demo" / "johny.json"

SHOT_ORDER = [
    # slug, frames, environment, action, camera overrides, prop list, anchor
    ("establishing", "establishing", 44, "garden", "day", "look", {
        "move": "crane_down", "size": "wide", "lens": 34, "fstop": 5.6,
        "azimuth": 12, "elevation": 12, "handheld": 0.05,
        "frame_height": 2.55, "look_z_frac": 0.56, "target_xy": [0.12, 0.12],
    }, ["sugar_table"], [-0.08, 0.52]),
    ("hiding", "encounter", 43, "garden", "day", "talk", {
        "move": "push_in", "size": "medium", "lens": 58, "fstop": 2.6,
        "azimuth": 7, "elevation": 4, "handheld": 0.04,
        "frame_height": 1.30, "look_z_frac": 0.66,
    }, ["sugar_face"], [0.0, 0.0]),
    ("caught", "play", 43, "garden", "day", "talk", {
        "move": "push_in", "size": "medium", "lens": 40, "fstop": 3.2,
        "azimuth": 15, "elevation": 5, "handheld": 0.05,
        "frame_height": 2.05, "look_z_frac": 0.58, "target_xy": [0.05, 0.06],
    }, ["sugar_table"], [-0.15, 0.55]),
    ("denial", "wonder", 43, "garden", "day", "talk", {
        "move": "push_in", "size": "close", "lens": 62, "fstop": 2.0,
        "azimuth": 18, "elevation": 2, "handheld": 0.04,
        "frame_height": 0.98, "look_z_frac": 0.78,
    }, ["sugar_face"], [0.0, 0.0]),
    ("chase", "resolution", 43, "garden", "sunset", "run", {
        "move": "follow", "size": "wide", "lens": 31, "fstop": 4.2,
        "azimuth": -8, "elevation": 8, "handheld": 0.13,
        "frame_height": 2.35, "look_z_frac": 0.55, "follow_hero": True,
    }, ["sugar_spill"], [-1.05, 0.55]),
]


def _actor(cast, actor_id, action, expression, xy_from, xy_to, yaw):
    person = next(c for c in cast if c["id"] == actor_id)
    return {
        "id": actor_id, "kind": person["kind"], "role": person["role"],
        "height": person["height"], "palette_seed": person["palette_seed"],
        "from": [round(xy_from[0], 3), round(xy_from[1], 3)],
        "to": [round(xy_to[0], 3), round(xy_to[1], 3)],
        "yaw": round(yaw, 2), "action": action,
        "focus": actor_id == "hero", "expression": expression,
    }


def build_plan(preset: str = "preview", shards: int | None = None) -> tuple[dict, dict]:
    config = load_config()
    spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
    preset_cfg = preset_config(config, preset)
    cast = [dict(c) for c in spec["cast"]]
    fps = int(spec.get("fps", 24))

    shots = []
    cursor = 1
    for scene_index, (slug, _beat, frames, env, tod, action, camera, props, anchor) in enumerate(
            SHOT_ORDER, start=1):
        start = cursor
        end = cursor + frames - 1
        if slug == "establishing":
            actors = [
                _actor(cast, "hero", "look", "guilty", (-0.32, 0.0), (-0.32, 0.0), 82),
                _actor(cast, "companion", "talk", "angry", (0.82, 0.34), (0.82, 0.34), -104),
            ]
        elif slug == "hiding":
            actors = [
                _actor(cast, "hero", "talk", "guilty", (-0.32, 0.0), (-0.32, 0.0), 78),
            ]
        elif slug == "caught":
            actors = [
                _actor(cast, "hero", "idle", "surprised", (-0.42, 0.0), (-0.42, 0.0), 84),
                _actor(cast, "companion", "talk", "angry", (0.56, 0.16), (0.56, 0.16), -104),
            ]
        elif slug == "denial":
            actors = [
                _actor(cast, "hero", "talk", "guilty", (-0.32, 0.0), (-0.32, 0.0), 80),
            ]
        else:
            actors = [
                _actor(cast, "hero", "run", "surprised", (-1.05, 0.18), (1.35, 0.18), 90),
                _actor(cast, "companion", "run", "angry", (-1.65, 0.55), (0.75, 0.55), 90),
            ]

        shots.append({
            "id": f"shot{scene_index:02d}",
            "scene": scene_index,
            "slug": slug,
            "start": start,
            "end": end,
            "duration_frames": frames,
            "environment": env,
            "time_of_day": tod,
            "mood": "playful",
            "action": action,
            "description": spec["shot_descriptions"][slug],
            "camera": {**camera, "target_height_frac": camera.get("look_z_frac", 0.55)},
            "actors": actors,
            "props": props,
            "prop_anchor": anchor,
            "seed": (int(spec["seed"]) + scene_index * 977) % 99991,
        })
        cursor = end + 1

    frame_end = cursor - 1
    plan = {
        "schema": 1,
        "idea": spec["idea"],
        "title": spec["title_ar"],
        "title_en": spec["title_en"],
        "language": "ar",
        "seed": int(spec["seed"]),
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
        "frame_start": 1,
        "frame_end": frame_end,
        "frame_count": frame_end,
        "duration_seconds": round(frame_end / fps, 3),
        "shots": shots,
        "cast": cast,
        "shard_count": int(shards or config.get("render", {}).get("default_shards", 4)),
        "dialogue": spec["dialogue"],
        "source_note": spec["source_note"],
    }
    plan["shards"] = compute_shards(1, frame_end, plan["shard_count"])
    validate_plan(plan)

    story = {
        "schema": 1,
        "idea": spec["idea"],
        "language": "ar",
        "title": spec["title_ar"],
        "title_en": spec["title_en"],
        "logline": spec["logline_ar"],
        "source_note": spec["source_note"],
        "duration_seconds": plan["duration_seconds"],
        "fps": fps,
        "frame_count": frame_end,
        "cast": cast,
        "scenes": [
            {
                "index": shot["scene"], "slug": shot["slug"],
                "description": shot["description"],
                "environment": shot["environment"], "time_of_day": shot["time_of_day"],
                "action": shot["action"], "actors": [a["id"] for a in shot["actors"]],
                "frame_start": shot["start"], "frame_end": shot["end"],
                "duration_frames": shot["duration_frames"],
            }
            for shot in shots
        ],
        "dialogue": spec["dialogue"],
    }
    return story, plan


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the demo short plan.")
    parser.add_argument("--preset", default="preview", choices=["preview", "standard", "final"])
    parser.add_argument("--shards", type=int, default=None)
    args = parser.parse_args(argv)
    ensure_dirs()
    story, plan = build_plan(args.preset, args.shards)
    save_json(ROOT / "output" / "demo_story.json", story)
    save_json(ROOT / "output" / "demo_plan.json", plan)
    print(f"{plan['title']} ({plan['title_en']})")
    print(f"  {plan['width']}x{plan['height']} @ {plan['fps']} fps, "
          f"{plan['duration_seconds']}s / {plan['frame_count']} frames")
    for shot in plan["shots"]:
        print(f"  {shot['id']} [{shot['start']:>3}-{shot['end']:>3}] {shot['slug']:<12} "
              f"{shot['environment']:<7} {shot['action']:<6} props={shot['props']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
