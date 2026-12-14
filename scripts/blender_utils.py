"""Blender-side helpers: scene reset, materials, primitive builders, parenting.

Everything here is written for Blender 4.5 LTS in background mode.  Ops are
used only for primitives (stable API); transforms are applied to mesh data so
objects never rely on non-uniform object scale.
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


# ----------------------------------------------------------------------------- scene
def reset_scene() -> bpy.types.Scene:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    return scene


def get_collection(name: str) -> bpy.types.Collection:
    coll = bpy.data.collections.get(name)
    if coll is None:
        coll = bpy.data.collections.new(name)
        bpy.context.scene.collection.children.link(coll)
    return coll


def link(obj: bpy.types.Object, coll: bpy.types.Collection | None = None) -> bpy.types.Object:
    (coll or bpy.context.scene.collection).objects.link(obj)
    return obj


# ----------------------------------------------------------------------------- colour
def _srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def linear(rgb) -> tuple[float, float, float]:
    """Convert authored sRGB colours to linear for Blender node inputs."""
    return tuple(_srgb_to_linear(float(c)) for c in rgb)


def _principled(nodes):
    for node in nodes:
        if node.bl_idname == "ShaderNodeBsdfPrincipled":
            return node
    return None


def material(name: str, color, roughness: float = 0.8, metallic: float = 0.0,
             noise_scale: float | None = None, noise_strength: float = 0.10,
             emission=None, emission_strength: float = 0.0,
             ior: float | None = None, bump_strength: float = 0.12) -> bpy.types.Material:
    existing = bpy.data.materials.get(name)
    if existing:
        return existing
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.diffuse_color = (*linear(color), 1.0)
    nodes = mat.node_tree.nodes
    bsdf = _principled(nodes)
    if bsdf is None:
        return mat

    rgb = linear(color)
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if ior is not None and "IOR" in bsdf.inputs:
        bsdf.inputs["IOR"].default_value = ior
    if emission is not None:
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (*linear(emission), 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength

    if noise_scale:
        tex = nodes.new("ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = noise_scale
        tex.inputs["Detail"].default_value = 4.0
        tex.location = (-760, 240)
        ramp = nodes.new("ShaderNodeValToRGB")
        ramp.location = (-520, 240)
        ramp.color_ramp.elements[0].position = 0.30
        ramp.color_ramp.elements[0].color = (*[c * (1.0 - noise_strength) for c in rgb], 1.0)
        ramp.color_ramp.elements[1].position = 0.72
        ramp.color_ramp.elements[1].color = (*[min(1.0, c * (1.0 + noise_strength * 1.6)) for c in rgb], 1.0)
        mat.node_tree.links.new(tex.outputs["Fac"], ramp.inputs["Fac"])
        mat.node_tree.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = bump_strength
        bump.location = (-520, -40)
        mat.node_tree.links.new(tex.outputs["Fac"], bump.inputs["Height"])
        mat.node_tree.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


# ----------------------------------------------------------------------------- meshes
def _finish(obj, name, material_ref, coll, smooth=True):
    obj.name = name
    if obj.data is not None:
        obj.data.name = name
        if material_ref is not None:
            obj.data.materials.append(material_ref)
        if smooth and obj.type == "MESH":
            for poly in obj.data.polygons:
                poly.use_smooth = True
    # Objects created by ops land in the active collection; move them to the
    # requested collection when it differs.
    if coll is not None and obj.name not in coll.objects:
        for user in list(obj.users_collection):
            user.objects.unlink(obj)
        coll.objects.link(obj)
    return obj


def sphere(name, loc, radii, material_ref, coll=None, segments=24, rings=16,
           rotation=None, smooth=True):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings,
                                         radius=1.0, location=loc)
    obj = bpy.context.object
    obj.data.transform(Matrix.Diagonal((radii[0], radii[1], radii[2], 1.0)))
    if rotation:
        obj.data.transform(Matrix.Rotation(rotation[2], 4, "Z") @
                           Matrix.Rotation(rotation[1], 4, "Y") @
                           Matrix.Rotation(rotation[0], 4, "X"))
    return _finish(obj, name, material_ref, coll, smooth)


def cube(name, loc, dims, material_ref, coll=None, bevel=0.02, rotation_z=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
    obj = bpy.context.object
    obj.data.transform(Matrix.Diagonal((dims[0], dims[1], dims[2], 1.0)))
    if rotation_z:
        obj.data.transform(Matrix.Rotation(rotation_z, 4, "Z"))
    if bevel:
        mod = obj.modifiers.new("Soft edges", "BEVEL")
        mod.width = bevel
        mod.segments = 2
        mod.limit_method = "ANGLE"
    return _finish(obj, name, material_ref, coll, smooth=False)


def cylinder(name, loc, radius, depth, material_ref, coll=None, vertices=20,
             rotation=None, smooth=True):
    bpy.ops.mesh.primitive_cylinder_add(vertices=vertices, radius=radius, depth=depth,
                                        location=loc)
    obj = bpy.context.object
    if rotation:
        obj.rotation_euler = rotation
    return _finish(obj, name, material_ref, coll, smooth)


def cone(name, loc, r1, r2, depth, material_ref, coll=None, vertices=20,
         rotation=None, smooth=True):
    bpy.ops.mesh.primitive_cone_add(vertices=vertices, radius1=r1, radius2=r2,
                                    depth=depth, location=loc)
    obj = bpy.context.object
    if rotation:
        obj.rotation_euler = rotation
    return _finish(obj, name, material_ref, coll, smooth)


def ico(name, loc, radius, material_ref, coll=None, subdivisions=2, scale=(1, 1, 1),
        smooth=True):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdivisions, radius=radius,
                                          location=loc)
    obj = bpy.context.object
    if scale != (1, 1, 1):
        obj.data.transform(Matrix.Diagonal((scale[0], scale[1], scale[2], 1.0)))
    return _finish(obj, name, material_ref, coll, smooth)


def tube(name, points, radius, material_ref, coll=None, cyclic=False, resolution=8):
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = resolution
    curve.bevel_depth = radius
    curve.bevel_resolution = 3
    spline = curve.splines.new("BEZIER")
    spline.bezier_points.add(len(points) - 1)
    for point, co in zip(spline.bezier_points, points):
        point.co = co
        point.handle_left_type = "AUTO"
        point.handle_right_type = "AUTO"
    spline.use_cyclic_u = cyclic
    if material_ref is not None:
        curve.materials.append(material_ref)
    obj = bpy.data.objects.new(name, curve)
    link(obj, coll)
    return obj


def mesh_object(name, verts, faces, material_ref, coll=None, smooth=True):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    link(obj, coll)
    if material_ref is not None:
        mesh.materials.append(material_ref)
    if smooth:
        for poly in mesh.polygons:
            poly.use_smooth = True
    return obj


def ellipsoid_between(name, start, end, radii, material_ref, coll=None,
                      segments=20, rings=12, smooth=True):
    """Ellipsoid whose long axis spans start -> end (radii = x, y, half-length)."""
    start_v, end_v = Vector(start), Vector(end)
    delta = end_v - start_v
    length = delta.length
    if length < 1e-6:
        return None
    direction = delta.normalized()
    rot = Vector((0.0, 0.0, 1.0)).rotation_difference(direction).to_matrix().to_4x4()
    bpy.ops.mesh.primitive_uv_sphere_add(segments=segments, ring_count=rings,
                                         radius=1.0, location=(0, 0, 0))
    obj = bpy.context.object
    local = (Matrix.Diagonal((radii[0], radii[1], max(length * 0.5, radii[2] * 0.5), 1.0))
             @ Matrix.Translation((0.0, 0.0, 1.0)))
    obj.data.transform(Matrix.Translation(start_v) @ rot @ local)
    obj.location = (0, 0, 0)
    return _finish(obj, name, material_ref, coll, smooth)


# ----------------------------------------------------------------------------- rig
def empty(name, loc, coll=None, size=0.08, parent=None):
    obj = bpy.data.objects.new(name, None)
    obj.empty_display_type = "SPHERE"
    obj.empty_display_size = size
    obj.location = loc
    link(obj, coll)
    if parent is not None:
        parent_keep(obj, parent)
    return obj


def parent_keep(child: bpy.types.Object, parent: bpy.types.Object) -> None:
    """Parent while preserving the child's current world transform."""
    child.parent = parent
    bpy.context.view_layer.update()
    child.matrix_parent_inverse = parent.matrix_world.inverted()
    bpy.context.view_layer.update()


def aim_camera(camera: bpy.types.Object, target: bpy.types.Object) -> None:
    constraint = camera.constraints.new("TRACK_TO")
    constraint.target = target
    constraint.track_axis = "TRACK_NEGATIVE_Z"
    constraint.up_axis = "UP_Y"


def look_at_rotation(loc, target) -> tuple[float, float, float]:
    direction = Vector(target) - Vector(loc)
    return direction.to_track_quat("-Z", "Y").to_euler()


# ----------------------------------------------------------------------------- misc
def keyframe(objects, data_path: str, frame: int, interpolation: str = "BEZIER") -> None:
    for obj in objects:
        obj.keyframe_insert(data_path=data_path, frame=frame)
    for obj in objects:
        if obj.animation_data and obj.animation_data.action:
            for fc in _action_fcurves(obj):
                for kp in fc.keyframe_points:
                    if abs(kp.co[0] - frame) < 0.01:
                        kp.interpolation = interpolation


def _action_fcurves(obj):
    action = obj.animation_data.action if obj.animation_data else None
    if not action:
        return []
    if hasattr(action, "fcurves") and len(action.fcurves):
        return action.fcurves
    curves = []
    # Blender 4.4+ slotted actions
    for layer in getattr(action, "layers", []):
        for strip in getattr(layer, "strips", []):
            for bag in getattr(strip, "channelbags", []):
                curves.extend(bag.fcurves)
    return curves


def set_all_fcurves_smooth(obj: bpy.types.Object, handle: str = "AUTO_CLAMPED") -> None:
    for fc in _action_fcurves(obj):
        for kp in fc.keyframe_points:
            kp.interpolation = "BEZIER"
            kp.handle_left_type = handle
            kp.handle_right_type = handle
        fc.update()


def purge_orphans() -> None:
    for _ in range(3):
        bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True,
                                       do_recursive=True)


def seeded_random(seed: int) -> random.Random:
    return random.Random(int(seed) & 0x7FFFFFFF)
