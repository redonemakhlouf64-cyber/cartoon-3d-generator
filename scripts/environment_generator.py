"""Procedural environments: terrain, grass, flowers, trees, villages, water.

Every environment is generated from a small preset table plus a deterministic
seeded RNG, and merged where possible (grass/flowers are single meshes) so
Cycles renders quickly on CPU-only CI runners.
"""
from __future__ import annotations

import math
import os
import random
import sys

import bpy
from mathutils import Matrix, Vector

_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)

import blender_utils as bu

PRESETS = {
    "forest": {"trees": 36, "style": "round", "grass": 6500, "flowers": 220,
               "rocks": 18, "mountains": 7, "river": False, "road": False,
               "houses": 0, "mountains_on": True},
    "meadow": {"trees": 11, "style": "round", "grass": 7500, "flowers": 520,
               "rocks": 10, "mountains": 5, "river": False, "road": False,
               "houses": 0, "mountains_on": True},
    "mountain": {"trees": 15, "style": "pine", "grass": 3200, "flowers": 90,
                 "rocks": 40, "mountains": 11, "river": False, "road": False,
                 "houses": 0, "mountains_on": True},
    "village": {"trees": 14, "style": "round", "grass": 4200, "flowers": 260,
                "rocks": 8, "mountains": 4, "river": False, "road": True,
                "houses": 5, "fence": True, "mountains_on": True},
    "desert": {"trees": 0, "style": "round", "grass": 900, "flowers": 0,
               "rocks": 32, "mountains": 6, "river": False, "road": False,
               "houses": 0, "dunes": True, "cactus": 8, "mountains_on": True,
               "dry": True},
    "river": {"trees": 20, "style": "round", "grass": 5200, "flowers": 220,
              "rocks": 26, "mountains": 5, "river": True, "road": False,
              "houses": 0, "mountains_on": True},
    "garden": {"trees": 8, "style": "round", "grass": 4200, "flowers": 680,
               "rocks": 6, "mountains": 3, "river": False, "road": False,
               "houses": 0, "fence": True, "mountains_on": True},
    "road": {"trees": 18, "style": "round", "grass": 4400, "flowers": 180,
             "rocks": 12, "mountains": 5, "river": False, "road": True,
             "houses": 0, "mountains_on": True},
}

GROUND_COLORS = {
    "forest": (0.29, 0.46, 0.20), "meadow": (0.44, 0.64, 0.28),
    "mountain": (0.36, 0.47, 0.30), "village": (0.48, 0.62, 0.32),
    "desert": (0.80, 0.64, 0.40), "river": (0.38, 0.58, 0.28),
    "garden": (0.42, 0.62, 0.30), "road": (0.42, 0.60, 0.30),
}

TERRAIN_SIZE = 220.0


def make_height(seed: int):
    phase = (seed % 1000) * 0.013

    def height(x: float, y: float) -> float:
        r = math.hypot(x, y)
        flat = max(0.0, min(1.0, (r - 4.0) / 11.0))
        rolling = (0.55 * math.sin(x * 0.042 + phase) * math.cos(y * 0.049 + phase * 1.7)
                   + 0.22 * math.sin(x * 0.11 + 1.2) * math.sin(y * 0.087 + 0.6)
                   + 0.08 * math.cos(x * 0.29 + 2.0) * math.sin(y * 0.24 + 1.4))
        outer = max(0.0, min(1.0, (r - 18.0) / 26.0))
        hills = outer * (2.6 * math.sin(x * 0.021 + 0.5) + 2.2 * math.cos(y * 0.019 + 1.1))
        return flat * (rolling + hills)

    return height


def build_terrain(scene, env: str, seed: int, quality: float, coll, height) -> None:
    res = 96 if quality >= 0.85 else 72
    half = TERRAIN_SIZE * 0.5
    verts, faces = [], []
    for iy in range(res + 1):
        y = -half + TERRAIN_SIZE * iy / res
        for ix in range(res + 1):
            x = -half + TERRAIN_SIZE * ix / res
            verts.append((x, y, height(x, y)))
    for iy in range(res):
        for ix in range(res):
            a = iy * (res + 1) + ix
            faces.append((a, a + 1, a + res + 2, a + res + 1))
    color = GROUND_COLORS.get(env, GROUND_COLORS["meadow"])
    mat = bu.material(f"Terrain {env}", color, roughness=0.95, noise_scale=7.0,
                      noise_strength=0.20, bump_strength=0.32)
    bu.mesh_object("Terrain", verts, faces, mat, coll, smooth=True)


def _tuft(verts, faces, rng, x, y, z, scale):
    """A small clump of tapered, leaning grass blades (two triangles each)."""
    for blade in range(4):
        ang = blade * math.pi / 2.0 + rng.uniform(-0.45, 0.45)
        dx, dy = math.cos(ang), math.sin(ang)
        px, py = -dy, dx
        width = rng.uniform(0.030, 0.046) * scale
        h = rng.uniform(0.26, 0.58) * scale
        lean = rng.uniform(0.08, 0.28) * scale
        base = len(verts)
        verts.extend([
            (x - px * width, y - py * width, z - 0.02),
            (x + px * width, y + py * width, z - 0.02),
            (x + dx * lean + px * width * 0.35, y + dy * lean + py * width * 0.35, z + h * 0.62),
            (x + dx * lean * 1.8 - px * width * 0.35, y + dy * lean * 1.8 - py * width * 0.35, z + h * 0.62),
            (x + dx * lean * 3.0, y + dy * lean * 3.0, z + h),
        ])
        faces.append((base, base + 1, base + 2, base + 3))
        faces.append((base + 3, base + 2, base + 4))


def build_grass(env: str, seed: int, quality: float, coll, height, count: int,
                dry: bool = False) -> None:
    rng = random.Random(seed + 11)
    verts, faces = [], []
    attempts = 0
    made = 0
    limit = int(count * (0.45 if quality < 0.8 else 1.0))
    while made < limit and attempts < limit * 8:
        attempts += 1
        # Concentrate tufts around the action area; sparse toward the horizon.
        radius = 2.4 + 27.0 * (rng.random() ** 1.45)
        theta = rng.uniform(0.0, math.tau)
        x = math.cos(theta) * radius
        y = math.sin(theta) * radius
        if radius < 2.4:
            continue
        z = height(x, y)
        _tuft(verts, faces, rng, x, y, z, rng.uniform(0.75, 1.55) * (1.0 if quality >= 0.8 else 1.15))
        made += 1
    color = (0.72, 0.62, 0.32) if dry else (0.34, 0.58, 0.22)
    mat = bu.material(f"Grass {env}", color, roughness=0.9, noise_scale=9.0,
                      noise_strength=0.16, bump_strength=0.05)
    bu.mesh_object("Grass tufts", verts, faces, mat, coll, smooth=False)


def _flower_vertices(x, y, z, size):
    verts, faces = [], []
    petals = 5
    center_top = len(verts)
    verts.append((x, y, z + 0.16))
    for i in range(petals * 2):
        ang = math.tau * i / (petals * 2)
        radius = size if i % 2 == 0 else size * 0.42
        verts.append((x + math.cos(ang) * radius, y + math.sin(ang) * radius, z + 0.13))
    for i in range(petals * 2):
        faces.append((center_top, center_top + 1 + i, center_top + 1 + ((i + 1) % (petals * 2))))
    return verts, faces


def build_flowers(seed: int, quality: float, coll, height, count: int) -> None:
    rng = random.Random(seed + 23)
    palettes = [(0.95, 0.42, 0.52), (0.98, 0.86, 0.30), (0.66, 0.52, 0.94), (0.98, 0.98, 0.95)]
    buckets = [([], []) for _ in palettes]
    made = 0
    limit = int(count * (0.4 if quality < 0.8 else 1.0))
    while made < limit:
        x = rng.uniform(-26, 26)
        y = rng.uniform(-26, 26)
        if math.hypot(x, y) < 3.0:
            continue
        z = height(x, y)
        bucket = buckets[rng.randrange(len(buckets))]
        v, f = _flower_vertices(x, y, z, rng.uniform(0.07, 0.15))
        offset = len(bucket[0])
        bucket[0].extend(v)
        bucket[1].extend(tuple(i + offset for i in face) for face in f)
        made += 1
    for index, (color, (verts, faces)) in enumerate(zip(palettes, buckets)):
        if not verts:
            continue
        mat = bu.material(f"Flower {index} {seed % 89}", color, roughness=0.7)
        bu.mesh_object(f"Flowers {index}", verts, faces, mat, coll, smooth=False)


def round_tree(name, x, y, z, scale, seed):
    rng = random.Random(seed)
    trunk_mat = bu.material("Tree bark", (0.28, 0.16, 0.09), roughness=0.95, noise_scale=5.0, noise_strength=0.2)
    leaf_a = bu.material("Foliage light", (0.31, 0.57, 0.21), roughness=0.9, noise_scale=6.0,
                         noise_strength=0.22, bump_strength=0.25)
    leaf_b = bu.material("Foliage deep", (0.15, 0.37, 0.16), roughness=0.9, noise_scale=5.0,
                         noise_strength=0.24, bump_strength=0.25)
    trunk_h = 3.2 * scale
    bu.cone(f"{name} trunk", (x, y, z + trunk_h * 0.5), 0.26 * scale, 0.16 * scale,
            trunk_h, trunk_mat, vertices=12)
    canopy_z = z + trunk_h + 0.5 * scale
    for i in range(6):
        ang = math.tau * i / 6 + rng.uniform(-0.3, 0.3)
        rad = rng.uniform(0.25, 1.25) * scale
        cx = x + math.cos(ang) * rad
        cy = y + math.sin(ang) * rad
        cz = canopy_z + rng.uniform(-0.55, 0.75) * scale
        size = rng.uniform(1.0, 1.7) * scale
        bu.ico(f"{name} leaf {i}", (cx, cy, cz), size,
               leaf_a if i % 2 == 0 else leaf_b, subdivisions=2,
               scale=(1.0, 1.0, rng.uniform(0.78, 1.0)))


def pine_tree(name, x, y, z, scale, seed):
    trunk_mat = bu.material("Pine bark", (0.24, 0.15, 0.10), roughness=0.95)
    needle = bu.material("Pine needles", (0.16, 0.36, 0.22), roughness=0.9, noise_scale=4.0, noise_strength=0.15)
    trunk_h = 2.4 * scale
    bu.cylinder(f"{name} trunk", (x, y, z + trunk_h * 0.5), 0.16 * scale, trunk_h,
                trunk_mat, vertices=10)
    base = z + trunk_h * 0.55
    for i in range(4):
        radius = (1.55 - i * 0.32) * scale
        depth = 1.15 * scale
        bu.cone(f"{name} tier {i}", (x, y, base + i * 0.78 * scale + depth * 0.5),
                radius, 0.02, depth, needle, vertices=12)


def cactus(name, x, y, z, scale, seed):
    mat = bu.material("Cactus", (0.30, 0.48, 0.26), roughness=0.85, noise_scale=4.0, noise_strength=0.12)
    h = 2.0 * scale
    bu.cylinder(f"{name} body", (x, y, z + h * 0.5), 0.22 * scale, h, mat, vertices=12)
    for side, sign in (("L", 1.0), ("R", -1.0)):
        if (seed + (1 if sign > 0 else 0)) % 3 == 0:
            continue
        arm_h = 0.55 * scale
        bu.cylinder(f"{name} arm {side}",
                    (x + sign * 0.42 * scale, y, z + h * 0.55),
                    0.13 * scale, 0.6 * scale, mat, vertices=10,
                    rotation=(0, math.radians(sign * 90), 0))
        bu.cylinder(f"{name} arm up {side}",
                    (x + sign * 0.72 * scale, y, z + h * 0.55 + arm_h * 0.5),
                    0.13 * scale, arm_h, mat, vertices=10)


def house(name, x, y, z, scale, seed, time_of_day):
    rng = random.Random(seed)
    wall_colors = [(0.95, 0.87, 0.72), (0.92, 0.78, 0.62), (0.88, 0.90, 0.86), (0.96, 0.81, 0.70)]
    roof_colors = [(0.66, 0.26, 0.20), (0.36, 0.30, 0.42), (0.56, 0.34, 0.22)]
    wall = bu.material(f"House wall {seed % 31}", rng.choice(wall_colors), roughness=0.9, noise_scale=6.0, noise_strength=0.08)
    roof = bu.material(f"House roof {seed % 17}", rng.choice(roof_colors), roughness=0.85)
    w, d, hgt = 3.4 * scale, 2.8 * scale, 2.3 * scale
    bu.cube(f"{name} walls", (x, y, z + hgt * 0.5), (w, d, hgt), wall, bevel=0.03)
    roof_z = z + hgt
    bu.cone(f"{name} roof", (x, y, roof_z + 0.72 * scale), w * 0.78, 0.02,
            1.45 * scale, roof, vertices=4, rotation=(0, 0, math.radians(45)))
    bu.cube(f"{name} door", (x, y - d * 0.5 - 0.01, z + 0.55 * scale),
            (0.62 * scale, 0.08, 1.1 * scale), bu.material("Door wood", (0.30, 0.18, 0.11), roughness=0.8), bevel=0.01)
    window_mat = bu.material("Warm window", (0.98, 0.86, 0.55), roughness=0.35,
                             emission=(1.0, 0.80, 0.44), emission_strength=(2.6 if time_of_day == "night" else 0.0))
    for side in (-1, 1):
        bu.cube(f"{name} window {side}", (x + side * w * 0.28, y - d * 0.5 - 0.02, z + 1.45 * scale),
                (0.52 * scale, 0.06, 0.52 * scale), window_mat, bevel=0.01)
    bu.cylinder(f"{name} chimney", (x + w * 0.28, y + d * 0.18, roof_z + 1.05 * scale),
                0.18 * scale, 0.9 * scale, bu.material("Chimney", (0.55, 0.35, 0.28), roughness=0.9), vertices=10)


def fence(name, xs, y, z_fn, mat):
    for i, x in enumerate(xs):
        z = z_fn(x, y)
        bu.cube(f"{name} post {i}", (x, y, z + 0.45), (0.09, 0.09, 0.9), mat, bevel=0.0)
        if i:
            prev_x = xs[i - 1]
            mid = (x + prev_x) * 0.5
            bu.cube(f"{name} rail {i}", (mid, y, z + 0.62), (x - prev_x, 0.05, 0.08), mat, bevel=0.0)
            bu.cube(f"{name} rail low {i}", (mid, y, z + 0.34), (x - prev_x, 0.05, 0.07), mat, bevel=0.0)


def river_strip(name, y_center, coll, mat, height):
    verts, faces = [], []
    steps = 40
    for i in range(steps + 1):
        x = -34 + 68 * i / steps
        y = y_center + 2.2 * math.sin(x * 0.09)
        z = 0.10 + 0.02 * math.sin(x * 0.4)
        for side in (-1, 1):
            verts.append((x, y + side * 2.1, z))
    for i in range(steps):
        a = i * 2
        faces.append((a, a + 1, a + 3, a + 2))
    bu.mesh_object(name, verts, faces, mat, coll, smooth=True)


def road_strip(name, coll, mat):
    verts, faces = [], []
    steps = 34
    for i in range(steps + 1):
        x = -30 + 60 * i / steps
        y = 1.4 * math.sin(x * 0.07)
        for side in (-1, 1):
            verts.append((x, y + side * 1.9, 0.015))
    for i in range(steps):
        a = i * 2
        faces.append((a, a + 1, a + 3, a + 2))
    bu.mesh_object(name, verts, faces, mat, coll, smooth=True)


def build_clouds(seed, coll, count=7):
    rng = random.Random(seed + 5)
    mat = bu.material("Cloud puff", (0.98, 0.98, 0.99), roughness=0.95,
                      emission=(0.85, 0.90, 1.0), emission_strength=0.25)
    for i in range(count):
        x = rng.uniform(-38, 38)
        y = rng.uniform(26, 48)
        z = rng.uniform(15, 24)
        scale = rng.uniform(1.6, 3.2)
        for j in range(3):
            bu.ico(f"Cloud {i}.{j}", (x + j * scale * 1.1, y, z + rng.uniform(-0.3, 0.4)),
                   scale * rng.uniform(0.8, 1.2), mat, subdivisions=2,
                   scale=(1.25, 0.9, 0.55))


def build_mountains(seed, coll, count, dry=False):
    rng = random.Random(seed + 31)
    rock = bu.material("Mountain rock", (0.42, 0.46, 0.52), roughness=0.95, noise_scale=2.0, noise_strength=0.15)
    sand = bu.material("Mountain sand", (0.74, 0.60, 0.42), roughness=0.95)
    snow = bu.material("Snow cap", (0.96, 0.97, 1.0), roughness=0.8)
    for i in range(count):
        ang = -1.5 + 3.0 * (i / max(1, count - 1))
        radius = rng.uniform(52, 78)
        x = math.cos(ang) * radius
        y = abs(math.sin(ang)) * radius * 0.85 + 8
        height = rng.uniform(14, 30)
        width = rng.uniform(15, 28)
        bu.cone(f"Mountain {i}", (x, y, height * 0.5), width, width * 0.06, height,
                sand if dry else rock, vertices=7,
                rotation=(0, 0, rng.uniform(0, math.tau)))
        if height > 20:
            bu.cone(f"Snow {i}", (x, y, height * 0.92), width * 0.26, 0.02, height * 0.18,
                    snow, vertices=7)


def build_treeline(seed, coll, height, count=30):
    """A soft ring of distant tree crowns that closes the horizon."""
    rng = random.Random(seed + 71)
    near = bu.material("Treeline near", (0.20, 0.36, 0.20), roughness=0.95)
    far = bu.material("Treeline far", (0.24, 0.40, 0.30), roughness=0.95)
    for i in range(count):
        ang = -1.35 + 2.7 * i / max(1, count - 1)
        radius = rng.uniform(34.0, 46.0)
        x = math.sin(ang) * radius
        y = math.cos(ang) * radius
        z = height(x, y)
        for j in range(2):
            bu.ico(f"Distant tree {i}.{j}",
                   (x + rng.uniform(-1.4, 1.4), y + rng.uniform(-1.4, 1.4),
                    z + rng.uniform(3.2, 5.4)),
                   rng.uniform(2.6, 4.4), near if j == 0 else far,
                   subdivisions=2, scale=(1.25, 1.0, rng.uniform(0.9, 1.2)))


def build_environment(scene, shot: dict, quality: float = 1.0, collection=None) -> dict:
    env = shot.get("environment", "meadow")
    preset = dict(PRESETS.get(env, PRESETS["meadow"]))
    seed = int(shot.get("seed", 1))
    tod = shot.get("time_of_day", "day")
    rng = random.Random(seed)
    height = make_height(seed)

    build_terrain(scene, env, seed, quality, collection, height)
    build_grass(env, seed, quality, collection, height,
                int(preset["grass"]), dry=bool(preset.get("dry")))
    if preset.get("flowers"):
        build_flowers(seed, quality, collection, height, int(preset["flowers"]))
    if preset.get("mountains_on"):
        build_mountains(seed, collection, int(preset["mountains"]), dry=bool(preset.get("dry")))
    build_treeline(seed, collection, height, count=34 if quality < 0.8 else 52)
    build_clouds(seed, collection, count=6 if quality < 0.8 else 8)

    # Trees: keep a clear central stage, cluster toward the background.
    tree_count = int(preset["trees"] * (0.75 if quality < 0.8 else 1.0))
    for i in range(tree_count):
        for _ in range(80):
            if i < tree_count * 0.7:
                x = rng.uniform(-28, 28)
                y = rng.uniform(4.0, 32)
            else:
                x = rng.uniform(-34, 34)
                y = rng.uniform(-24, 34)
            if math.hypot(x, y) < 6.0:
                continue
            if abs(x) < 6.5 and -7.0 < y < 6.0:
                continue
            break
        z = height(x, y)
        scale = rng.uniform(0.75, 1.35)
        if preset["style"] == "pine":
            pine_tree(f"Tree {i}", x, y, z, scale, seed + i)
        else:
            round_tree(f"Tree {i}", x, y, z, scale, seed + i)

    for i in range(int(preset.get("rocks", 0) * (0.6 if quality < 0.8 else 1.0))):
        x = rng.uniform(-26, 26)
        y = rng.uniform(-20, 26)
        if math.hypot(x, y) < 5.0:
            continue
        scale = rng.uniform(0.35, 1.1)
        rock_mat = bu.material("Rock grey", (0.44, 0.44, 0.44), roughness=0.95,
                               noise_scale=3.0, noise_strength=0.25)
        bu.ico(f"Rock {i}", (x, y, height(x, y) + scale * 0.3), scale, rock_mat,
               subdivisions=2, scale=(1.2, 0.9, 0.72))

    for i in range(int(preset.get("cactus", 0))):
        x = rng.uniform(-22, 22)
        y = rng.uniform(2, 24)
        cactus(f"Cactus {i}", x, y, height(x, y), rng.uniform(0.7, 1.2), seed + i)

    if preset.get("dunes"):
        sand = bu.material("Dune sand", (0.86, 0.70, 0.45), roughness=0.98, noise_scale=1.4, noise_strength=0.06)
        for i in range(5):
            x = rng.uniform(-38, 38)
            y = rng.uniform(18, 40)
            bu.sphere(f"Dune {i}", (x, y, height(x, y) - 1.0), (12.0, 7.0, 2.6), sand,
                      segments=24, rings=12)

    if preset.get("houses"):
        for i in range(int(preset["houses"])):
            x = -11 + 5.6 * i + rng.uniform(-0.6, 0.6)
            y = rng.uniform(12, 17)
            house(f"House {i}", x, y, height(x, y), rng.uniform(0.9, 1.15), seed + i * 13, tod)
        fm = bu.material("Fence wood", (0.62, 0.46, 0.28), roughness=0.9)
        fence("Village fence", [(-14 + i * 1.6) for i in range(19)], 8.5, height, fm)

    if preset.get("fence") and env == "garden":
        fm = bu.material("Garden fence", (0.92, 0.90, 0.86), roughness=0.8)
        fence("Garden fence", [(-9 + i * 1.5) for i in range(13)], 7.5, height, fm)

    if preset.get("river"):
        water = bu.material("River water", (0.10, 0.36, 0.52), roughness=0.12,
                            metallic=0.0, noise_scale=14.0, noise_strength=0.10, ior=1.33)
        river_strip("River", 9.5, collection, water, height)

    if preset.get("road"):
        dirt = bu.material("Road dirt", (0.60, 0.47, 0.33), roughness=0.95,
                           noise_scale=7.0, noise_strength=0.12)
        road_strip("Road", collection, dirt)

    return {"height": height, "preset": env, "ground": GROUND_COLORS.get(env)}
