"""Cinematic camera system: shot framing, moves, follow, handheld drift, DOF.

Framing is computed from the real height of the characters in the shot and a
fixed vertical sensor, so 9:16 framing is stable across resolutions.
"""
from __future__ import annotations

import math
import os
import sys

import bpy
from mathutils import Vector

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

import blender_utils as bu

SENSOR_HEIGHT_MM = 36.0
SIZE_MULT = {"wide": 1.50, "medium": 1.12, "close": 0.86}


def _lerp(a, b, t):
    return a + (b - a) * t


def _hero_path(shot: dict):
    for actor in shot["actors"]:
        if actor["id"] == "hero":
            return actor["from"], actor["to"]
    actor = shot["actors"][0]
    return actor["from"], actor["to"]


def setup_camera(shot: dict, actor_heights: list[float], collection=None,
                 quality: float = 1.0) -> bpy.types.Object:
    cfg = shot.get("camera", {})
    start, end = int(shot["start"]), int(shot["end"])
    duration = max(1, end - start)

    max_h = max(actor_heights) if actor_heights else 1.5
    size = SIZE_MULT.get(cfg.get("size", "wide"), 1.3)
    frame_h = max_h * size + 0.35
    lens = float(cfg.get("lens", 40.0))
    vfov = 2.0 * math.atan((SENSOR_HEIGHT_MM * 0.5) / lens)
    base_dist = (frame_h * 0.5) / math.tan(vfov * 0.5) * 1.06
    base_dist = max(base_dist, max_h * 0.9)

    hero_from, hero_to = _hero_path(shot)
    mid_xy = ((hero_from[0] + hero_to[0]) * 0.5, (hero_from[1] + hero_to[1]) * 0.5)
    look_z = max_h * 0.50

    az0 = math.radians(float(cfg.get("azimuth", 22.0)))
    el0 = math.radians(float(cfg.get("elevation", 12.0)))
    move = cfg.get("move", "crane_down")
    handheld = float(cfg.get("handheld", 0.06)) * (0.6 if quality < 0.8 else 1.0)

    # Camera + tracked target
    camera_data = bpy.data.cameras.new("Cartoon camera")
    camera = bpy.data.objects.new("Cartoon camera", camera_data)
    bu.link(camera, collection)
    camera_data.lens = lens
    camera_data.sensor_fit = "VERTICAL"
    camera_data.sensor_height = SENSOR_HEIGHT_MM
    camera_data.clip_start = 0.05
    camera_data.clip_end = 600.0
    camera_data.dof.use_dof = True
    camera_data.dof.aperture_fstop = float(cfg.get("fstop", 4.0))
    camera_data.dof.aperture_blades = 7

    target = bu.empty("Camera target", (mid_xy[0], mid_xy[1], look_z), collection, size=0.2)
    camera_data.dof.focus_object = target
    bu.aim_camera(camera, target)

    def sample(t: float):
        """Return (camera position, target position) at normalized shot time."""
        if move == "follow":
            hero_xy = (_lerp(hero_from[0], hero_to[0], t),
                       _lerp(hero_from[1], hero_to[1], t))
            tgt = (hero_xy[0], hero_xy[1], look_z)
            dist = base_dist * 1.10
            az, el = az0, el0
        elif move == "push_in":
            hero_xy = mid_xy
            tgt = (hero_xy[0], hero_xy[1], look_z)
            dist = base_dist * _lerp(1.32, 1.0, t)
            az, el = az0, el0 + math.radians(2.0) * t
        elif move == "crane_down":
            hero_xy = mid_xy
            tgt = (hero_xy[0], hero_xy[1], look_z)
            dist = base_dist
            az = az0 + math.radians(-8.0) * t
            el = el0 + math.radians(9.0) * (1.0 - t)
        elif move == "low_orbit":
            hero_xy = mid_xy
            tgt = (hero_xy[0], hero_xy[1], max(0.55, look_z * 0.82))
            dist = base_dist * 1.04
            az = az0 + math.radians(-16.0 + 34.0 * t)
            el = math.radians(-5.0 + 9.0 * t)
        elif move == "orbit_out":
            hero_xy = mid_xy
            tgt = (hero_xy[0], hero_xy[1], look_z)
            dist = base_dist * _lerp(1.0, 1.18, t)
            az = az0 + math.radians(12.0 - 22.0 * t)
            el = el0
        else:
            hero_xy = mid_xy
            tgt = (hero_xy[0], hero_xy[1], look_z)
            dist = base_dist
            az, el = az0, el0

        horiz = dist * math.cos(el)
        cam = Vector((tgt[0] + math.sin(az) * horiz,
                      tgt[1] - math.cos(az) * horiz,
                      tgt[2] + math.sin(el) * dist))
        cam.z = max(0.32, cam.z)
        # subtle handheld drift, deterministic
        phase = t * duration / 24.0
        cam.x += handheld * 0.035 * math.sin(phase * 2.1 + 0.7)
        cam.y += handheld * 0.02 * math.sin(phase * 1.3 + 2.1)
        cam.z += handheld * 0.025 * math.sin(phase * 1.7 + 4.0)
        tgt_vec = Vector(tgt)
        tgt_vec.z += handheld * 0.02 * math.sin(phase * 1.1)
        return cam, tgt_vec

    keys = [0.0, 0.25, 0.5, 0.75, 1.0]
    for t in keys:
        frame = int(round(start + duration * t))
        cam, tgt = sample(t)
        camera.location = cam
        camera.keyframe_insert("location", frame=frame)
        target.location = tgt
        target.keyframe_insert("location", frame=frame)
    bu.set_all_fcurves_smooth(camera)
    bu.set_all_fcurves_smooth(target)

    bpy.context.scene.camera = camera
    return camera
