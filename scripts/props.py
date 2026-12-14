"""Small hand-built props used by the demo short.

Everything is made from Blender primitives so the scene stays deterministic and
cheap to render on CPU.  ``build_props`` is called by ``render.build_shot`` when
a shot declares a ``props`` list.
"""
from __future__ import annotations

import math
import random

import bpy
from mathutils import Vector

import blender_utils as bu


def _materials():
    return {
        "wood": bu.material("Prop table wood", (0.42, 0.26, 0.13), roughness=0.75,
                            noise_scale=6.0, noise_strength=0.10),
        "ceramic": bu.material("Sugar bowl ceramic", (0.93, 0.94, 0.96), roughness=0.18,
                               noise_scale=2.0, noise_strength=0.02),
        "blue": bu.material("Sugar bowl stripe", (0.16, 0.42, 0.72), roughness=0.25),
        "sugar": bu.material("Sugar white", (0.98, 0.97, 0.94), roughness=0.55,
                             noise_scale=40.0, noise_strength=0.05),
        "metal": bu.material("Spoon metal", (0.78, 0.80, 0.84), roughness=0.20, metallic=0.9),
    }


def _sugar_table(anchor, coll, mats):
    x, y = anchor
    bu.cylinder("Prop table top", (x, y, 0.615), 0.40, 0.055, mats["wood"], coll, vertices=32)
    for i, (dx, dy) in enumerate(((-0.27, -0.27), (-0.27, 0.27), (0.27, -0.27), (0.27, 0.27))):
        bu.cylinder(f"Prop table leg {i}", (x + dx, y + dy, 0.30), 0.026, 0.60,
                    mats["wood"], coll, vertices=10)
    # Bowl and a little heap of sugar cubes.
    bx, by = x + 0.10, y - 0.06
    bu.cylinder("Prop sugar bowl", (bx, by, 0.695), 0.092, 0.10, mats["ceramic"], coll, vertices=28)
    bu.cylinder("Prop sugar bowl rim", (bx, by, 0.748), 0.102, 0.018, mats["blue"], coll, vertices=28)
    rng = random.Random(17)
    for i in range(8):
        loc = (bx + rng.uniform(-0.055, 0.055), by + rng.uniform(-0.045, 0.045),
               0.755 + rng.uniform(0.0, 0.018))
        bu.cube(f"Prop sugar cube {i}", loc, (0.023, 0.023, 0.021), mats["sugar"],
                coll, bevel=0.004, rotation_z=rng.uniform(0, math.pi))
    bu.cylinder("Prop spoon handle", (bx - 0.10, by + 0.05, 0.79), 0.008, 0.24,
                mats["metal"], coll, vertices=10,
                rotation=(math.radians(66), 0.0, math.radians(38)))


def _sugar_face(char, coll, mats):
    jaw = char.jaw
    if jaw is None:
        return
    h = float(char.height or 1.4)
    rng = random.Random(29 + len(char.parts))
    for i in range(11):
        local = Vector((rng.uniform(-0.024, 0.024) * h,
                        -0.076 * h,
                        -0.020 * h + rng.uniform(-0.012, 0.014) * h))
        world = jaw.matrix_world @ local
        grain = bu.sphere(f"Sugar grain {char.id} {i}", tuple(world),
                          (0.010 * h, 0.006 * h, 0.010 * h), mats["sugar"], coll,
                          segments=8, rings=6)
        bu.parent_keep(grain, jaw)


def _sugar_spill(anchor, coll, mats):
    x, y = anchor
    rng = random.Random(41)
    bu.cylinder("Prop tipped bowl", (x, y, 0.095), 0.092, 0.10, mats["ceramic"],
                coll, vertices=24, rotation=(math.radians(88), 0.0, math.radians(20)))
    for i in range(26):
        loc = (x + rng.uniform(-0.55, 0.55), y + rng.uniform(-0.42, 0.42),
               rng.uniform(0.012, 0.035))
        bu.cube(f"Prop spilled sugar {i}", loc, (0.022, 0.022, 0.020), mats["sugar"],
                coll, bevel=0.004, rotation_z=rng.uniform(0, math.pi))


def build_props(shot: dict, characters, coll) -> None:
    names = shot.get("props") or []
    if not names:
        return
    mats = _materials()
    anchor = shot.get("prop_anchor") or [0.0, 0.0]
    by_id = {c.id: c for c in characters}
    for name in names:
        if name == "sugar_table":
            _sugar_table(anchor, coll, mats)
        elif name == "sugar_face":
            for actor_id in shot.get("sugar_face_actors", ["hero"]):
                if actor_id in by_id:
                    _sugar_face(by_id[actor_id], coll, mats)
        elif name == "sugar_spill":
            _sugar_spill(anchor, coll, mats)
