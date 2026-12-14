"""Lighting presets for a soft, stylised 3D cartoon look.

Each preset builds a vertical sky gradient, a soft key sun, a large fill and a
warm rim light.  Shadows stay soft (sun angular size ~4 degrees), which reads as
premium stylised animation rather than harsh game-engine lighting.
"""
from __future__ import annotations

import math
import os
import random
import sys

import bpy

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

import blender_utils as bu

PRESETS = {
    "morning": {
        "sky_top": (0.30, 0.50, 0.85), "sky_mid": (0.68, 0.80, 0.95),
        "sky_horizon": (0.98, 0.84, 0.66), "sky_strength": 0.95,
        "sun_color": (1.0, 0.84, 0.64), "sun_energy": 3.6, "sun_elev": 16.0, "sun_az": -42.0,
        "fill_color": (0.60, 0.74, 0.98), "fill_energy": 260.0,
        "rim_color": (1.0, 0.78, 0.58), "rim_energy": 380.0,
        "exposure": 0.20, "night": False,
    },
    "day": {
        "sky_top": (0.22, 0.47, 0.90), "sky_mid": (0.50, 0.72, 0.97),
        "sky_horizon": (0.86, 0.93, 1.0), "sky_strength": 1.0,
        "sun_color": (1.0, 0.96, 0.88), "sun_energy": 4.2, "sun_elev": 48.0, "sun_az": -28.0,
        "fill_color": (0.62, 0.76, 0.98), "fill_energy": 200.0,
        "rim_color": (1.0, 0.94, 0.82), "rim_energy": 260.0,
        "exposure": 0.10, "night": False,
    },
    "sunset": {
        "sky_top": (0.28, 0.40, 0.68), "sky_mid": (0.72, 0.58, 0.60),
        "sky_horizon": (1.0, 0.74, 0.50), "sky_strength": 1.15,
        "sun_color": (1.0, 0.66, 0.42), "sun_energy": 4.2, "sun_elev": 10.0, "sun_az": 152.0,
        "fill_color": (0.62, 0.66, 0.90), "fill_energy": 300.0,
        "rim_color": (1.0, 0.74, 0.46), "rim_energy": 500.0,
        "exposure": 0.80, "night": False,
    },
    "night": {
        "sky_top": (0.012, 0.02, 0.07), "sky_mid": (0.04, 0.07, 0.18),
        "sky_horizon": (0.10, 0.15, 0.30), "sky_strength": 0.35,
        "sun_color": (0.62, 0.75, 1.0), "sun_energy": 0.85, "sun_elev": 38.0, "sun_az": -36.0,
        "fill_color": (0.28, 0.38, 0.66), "fill_energy": 70.0,
        "rim_color": (0.55, 0.68, 1.0), "rim_energy": 130.0,
        "exposure": 0.55, "night": True,
    },
}


def _add_sun(name, color, energy, elev, az, angle_deg=4.0):
    data = bpy.data.lights.new(name, "SUN")
    data.color = bu.linear(color)
    data.energy = energy
    data.angle = math.radians(angle_deg)
    obj = bpy.data.objects.new(name, data)
    obj.rotation_euler = (math.radians(90.0 - elev), 0.0, math.radians(az))
    bu.link(obj)
    return obj


def _add_area(name, color, energy, loc, size, target=(0, 0, 1.2), shape="DISK"):
    data = bpy.data.lights.new(name, "AREA")
    data.color = bu.linear(color)
    data.energy = energy
    data.shape = shape
    data.size = size
    obj = bpy.data.objects.new(name, data)
    obj.location = loc
    obj.rotation_euler = bu.look_at_rotation(loc, target)
    bu.link(obj)
    return obj


def _sky_world(scene, preset: dict) -> None:
    world = bpy.data.worlds.get("Cartoon sky") or bpy.data.worlds.new("Cartoon sky")
    world.use_nodes = True
    nodes = world.node_tree.nodes
    links = world.node_tree.links
    nodes.clear()

    out = nodes.new("ShaderNodeOutputWorld")
    out.location = (420, 0)
    bg = nodes.new("ShaderNodeBackground")
    bg.location = (200, 0)
    bg.inputs["Strength"].default_value = float(preset["sky_strength"])

    geometry = nodes.new("ShaderNodeNewGeometry")
    geometry.location = (-900, 0)
    sep = nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-700, 0)
    mapr = nodes.new("ShaderNodeMapRange")
    mapr.location = (-520, 0)
    mapr.inputs["From Min"].default_value = -1.0
    mapr.inputs["From Max"].default_value = 1.0
    mapr.inputs["To Min"].default_value = 0.0
    mapr.inputs["To Max"].default_value = 1.0
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.location = (-300, 0)
    stops = ramp.color_ramp.elements
    stops[0].position = 0.0
    stops[0].color = (*bu.linear(preset["sky_horizon"]), 1.0)
    stops[1].position = 0.30
    stops[1].color = (*bu.linear(preset["sky_mid"]), 1.0)
    mid = ramp.color_ramp.elements.new(0.62)
    mid.color = (*bu.linear(preset["sky_top"]), 1.0)
    top = ramp.color_ramp.elements.new(1.0)
    top.color = (*bu.linear(tuple(c * 0.9 for c in preset["sky_top"])), 1.0)

    links.new(geometry.outputs["Incoming"], sep.inputs["Vector"])
    links.new(sep.outputs["Z"], mapr.inputs["Value"])
    links.new(mapr.outputs["Result"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bg.inputs["Color"])
    links.new(bg.outputs["Background"], out.inputs["Surface"])
    scene.world = world


def add_stars(seed: int, count: int = 110) -> None:
    rng = random.Random(seed)
    data_mat = bu.material("Star glow", (1.0, 0.98, 0.92), roughness=1.0,
                           emission=(1.0, 0.96, 0.86), emission_strength=4.0)
    for i in range(count):
        az = rng.uniform(-math.pi, math.pi)
        el = rng.uniform(0.12, 1.35)
        radius = 95.0
        loc = (math.cos(az) * math.cos(el) * radius,
               math.sin(az) * math.cos(el) * radius,
               math.sin(el) * radius)
        size = rng.uniform(0.10, 0.30)
        bu.ico(f"Star {i:03d}", loc, size, data_mat, subdivisions=1, smooth=False)


def setup_lighting(scene, shot: dict, quality: float = 1.0) -> dict:
    preset = PRESETS.get(shot.get("time_of_day", "day"), PRESETS["day"])
    _sky_world(scene, preset)

    key = _add_sun("Key sun", preset["sun_color"], preset["sun_energy"],
                   preset["sun_elev"], preset["sun_az"], angle_deg=6.5)
    key.data.use_shadow = True
    if hasattr(key.data, "shadow_cascade_max_distance"):
        key.data.shadow_cascade_max_distance = 120.0

    fill = _add_area("Sky fill", preset["fill_color"], preset["fill_energy"],
                     (-7.0, -5.0, 6.5), size=8.0, target=(0, 0, 1.3), shape="DISK")
    rim = _add_area("Rim light", preset["rim_color"], preset["rim_energy"],
                    (4.5, 7.0, 5.0), size=5.0, target=(0, 0, 1.6), shape="DISK")

    if preset["night"]:
        moon_mat = bu.material("Moon", (0.95, 0.96, 1.0), roughness=1.0,
                               emission=(0.82, 0.90, 1.0), emission_strength=6.0)
        bu.sphere("Moon disc", (22.0, 52.0, 30.0), (2.6, 2.6, 2.6), moon_mat,
                  segments=20, rings=14)
        add_stars(seed=int(shot.get("seed", 1)), count=110 if quality >= 0.8 else 70)

    return {"preset": shot.get("time_of_day", "day"), "exposure": preset["exposure"],
            "fog_color": preset["sky_horizon"]}
