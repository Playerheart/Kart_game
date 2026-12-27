"""
Headless Blender generator for Indoor Karting POV (.glb assets).
Compatible with Blender 3.6, 4.x, and 5.x (verified for Blender 5.3.1).
Exports optimal-polygon smooth circular meshes into ./models/.

Coordinate convention (Blender -> glTF/Godot with export_yup=True):
  Blender +X -> Godot +X (Right)
  Blender +Y -> Godot -Z (Forward)
  Blender +Z -> Godot +Y (Up)
"""

import math
import os
import bpy
import bmesh
from mathutils import Matrix, Vector

OUT_DIR = os.path.abspath("models")
os.makedirs(OUT_DIR, exist_ok=True)


def clear_scene():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for mesh in list(bpy.data.meshes):
        bpy.data.meshes.remove(mesh, do_unlink=True)
    for mat in list(bpy.data.materials):
        bpy.data.materials.remove(mat, do_unlink=True)


def make_mat(name, color, metallic=0.0, roughness=0.5, emission=None, emission_strength=0.0):
    mat = bpy.data.materials.new(name=name)
    if getattr(mat, "node_tree", None) is None:
        mat.use_nodes = True
    bsdf = None
    for node in mat.node_tree.nodes:
        if node.type == "BSDF_PRINCIPLED":
            bsdf = node
            break
    if bsdf is None:
        return mat

    bsdf.inputs["Base Color"].default_value = (color[0], color[1], color[2], 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness

    if emission is not None and emission_strength > 0.0:
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (emission[0], emission[1], emission[2], 1.0)
        elif "Emission" in bsdf.inputs:
            bsdf.inputs["Emission"].default_value = (emission[0], emission[1], emission[2], 1.0)
        if "Emission Strength" in bsdf.inputs:
            bsdf.inputs["Emission Strength"].default_value = emission_strength
    return mat


def finalize_object(name, bm, material, smooth=True, edge_split_deg=42.0):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    if smooth:
        for poly in mesh.polygons:
            poly.use_smooth = True

    mesh.materials.append(material)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)

    if smooth and edge_split_deg > 0.0:
        mod = obj.modifiers.new(name="EdgeSplit", type="EDGE_SPLIT")
        mod.split_angle = math.radians(edge_split_deg)
    return obj


def apply_all_modifiers(obj):
    if not obj.modifiers:
        return
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    for mod in list(obj.modifiers):
        bpy.ops.object.modifier_apply(modifier=mod.name)


def export_selected_glb(filename, objects):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]

    out_path = os.path.join(OUT_DIR, filename)
    bpy.ops.export_scene.gltf(
        filepath=out_path,
        export_format="GLB",
        use_selection=True,
        export_apply=True,
        export_yup=True,
        export_materials="EXPORT",
    )
    tris = sum(sum(max(0, len(p.vertices) - 2) for p in o.data.polygons) for o in objects if o.type == "MESH")
    print(f"[ASSETS] Exported {filename} ({tris} base tris, {len(objects)} objs)")


def join_objects(objects, target_name):
    for obj in objects:
        apply_all_modifiers(obj)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    if len(objects) > 1:
        bpy.ops.object.join()
    joined = bpy.context.view_layer.objects.active
    joined.name = target_name
    return joined


def add_tube_between(bm, p0, p1, r0, r1, segments=16, cap=True):
    d = p1 - p0
    length = d.length
    if length < 1e-5:
        return
    z_axis = d.normalized()
    ref = Vector((0, 0, 1)) if abs(z_axis.z) < 0.92 else Vector((1, 0, 0))
    x_axis = ref.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()

    ring0 = []
    ring1 = []
    for i in range(segments):
        a = 2.0 * math.pi * i / segments
        ca, sa = math.cos(a), math.sin(a)
        dir_v = x_axis * ca + y_axis * sa
        ring0.append(bm.verts.new(p0 + dir_v * r0))
        ring1.append(bm.verts.new(p1 + dir_v * r1))

    for i in range(segments):
        ni = (i + 1) % segments
        bm.faces.new((ring0[i], ring0[ni], ring1[ni], ring1[i]))

    if cap:
        bm.faces.new(list(reversed(ring0)))
        bm.faces.new(ring1)


def add_rounded_box(bm, center, size, bevel_width=0.008, bevel_segs=2):
    geom = bmesh.ops.create_cube(
        bm,
        size=1.0,
        matrix=Matrix.Translation(center) @ Matrix.Diagonal((size[0], size[1], size[2], 1.0)),
    )
    verts = geom["verts"]
    edges = list({e for v in verts for e in v.link_edges})
    if bevel_width > 0.0:
        bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=bevel_width,
            segments=bevel_segs,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )


def build_steering_wheel():
    """D-shaped flat-top/bottom motorsport wheel + yellow bands + aluminum spokes + MyChron dash housing."""
    clear_scene()
    mat_grip = make_mat("WheelGrip", (0.045, 0.048, 0.055), metallic=0.0, roughness=0.72)
    mat_yellow = make_mat("WheelYellow", (0.98, 0.80, 0.08), metallic=0.05, roughness=0.45)
    mat_alu = make_mat("WheelAlu", (0.72, 0.75, 0.79), metallic=0.90, roughness=0.28)
    mat_dash = make_mat("DashBody", (0.07, 0.075, 0.09), metallic=0.15, roughness=0.42)
    mat_red = make_mat("BtnRed", (0.85, 0.12, 0.12), metallic=0.1, roughness=0.38)
    mat_screen = make_mat(
        "DashScreen",
        (0.06, 0.62, 0.92),
        metallic=0.0,
        roughness=0.18,
        emission=(0.12, 0.78, 1.0),
        emission_strength=2.2,
    )

    major_segs = 64
    minor_segs = 20
    rx = 0.165
    rz = 0.158
    tube_r = 0.0175

    def rim_point(theta):
        x = rx * math.cos(theta)
        z = rz * math.sin(theta)
        if z > 0.112:
            z = 0.112 + (z - 0.112) * 0.38
        elif z < -0.108:
            z = -0.108 + (z + 0.108) * 0.38
        return Vector((x, 0.0, z))

    def tube_radius_at(theta):
        grip_boost = 0.0028 * (math.cos(theta) ** 4)
        return tube_r + grip_boost

    centers = [rim_point(2.0 * math.pi * i / major_segs) for i in range(major_segs)]
    bm_rim = bmesh.new()
    bm_yel = bmesh.new()

    rings_rim = []
    for i in range(major_segs):
        theta = 2.0 * math.pi * i / major_segs
        c = centers[i]
        nxt = centers[(i + 1) % major_segs]
        prv = centers[(i - 1) % major_segs]
        tangent = (nxt - prv).normalized()
        normal_y = Vector((0.0, 1.0, 0.0))
        binorm = tangent.cross(normal_y).normalized()
        r = tube_radius_at(theta)
        ring = []
        for j in range(minor_segs):
            phi = 2.0 * math.pi * j / minor_segs
            pt = c + binorm * (math.cos(phi) * r * 0.96) + normal_y * (math.sin(phi) * r * 1.08)
            ring.append(pt)
        rings_rim.append(ring)

    def is_yellow_seg(i):
        theta = (2.0 * math.pi * i / major_segs) % (2.0 * math.pi)
        deg = math.degrees(theta)
        if 82.0 <= deg <= 98.0:
            return True
        if 28.0 <= deg <= 36.0 or 144.0 <= deg <= 152.0:
            return True
        return False

    for target_bm, want_yellow in ((bm_rim, False), (bm_yel, True)):
        for i in range(major_segs):
            if is_yellow_seg(i) != want_yellow:
                continue
            ni = (i + 1) % major_segs
            r0 = rings_rim[i]
            r1 = rings_rim[ni]
            v0 = [target_bm.verts.new(p) for p in r0]
            v1 = [target_bm.verts.new(p) for p in r1]
            for j in range(minor_segs):
                nj = (j + 1) % minor_segs
                target_bm.faces.new((v0[j], v1[j], v1[nj], v0[nj]))

    bm_alu = bmesh.new()
    add_rounded_box(bm_alu, Vector((-0.092, 0.008, -0.012)), (0.125, 0.009, 0.028), 0.002, 2)
    add_rounded_box(bm_alu, Vector((0.092, 0.008, -0.012)), (0.125, 0.009, 0.028), 0.002, 2)
    add_tube_between(bm_alu, Vector((-0.032, 0.008, -0.024)), Vector((-0.055, 0.008, -0.118)), 0.011, 0.010, 12)
    add_tube_between(bm_alu, Vector((0.032, 0.008, -0.024)), Vector((0.055, 0.008, -0.118)), 0.011, 0.010, 12)
    add_tube_between(bm_alu, Vector((0.0, -0.004, -0.012)), Vector((0.0, 0.055, -0.012)), 0.038, 0.032, 28)
    for k in range(6):
        a = k * math.pi / 3.0
        bx, bz = 0.027 * math.cos(a), -0.012 + 0.027 * math.sin(a)
        add_tube_between(bm_alu, Vector((bx, -0.010, bz)), Vector((bx, -0.002, bz)), 0.0038, 0.0038, 10)

    bm_dash = bmesh.new()
    add_rounded_box(bm_dash, Vector((0.0, -0.020, 0.034)), (0.146, 0.024, 0.088), 0.006, 2)
    add_rounded_box(bm_dash, Vector((0.0, -0.033, 0.072)), (0.142, 0.006, 0.012), 0.002, 1)
    add_rounded_box(bm_dash, Vector((0.0, -0.033, -0.005)), (0.142, 0.006, 0.010), 0.002, 1)
    add_rounded_box(bm_dash, Vector((-0.065, -0.033, 0.034)), (0.012, 0.006, 0.082), 0.002, 1)
    add_rounded_box(bm_dash, Vector((0.065, -0.033, 0.034)), (0.012, 0.006, 0.082), 0.002, 1)

    bm_red = bmesh.new()
    add_tube_between(bm_red, Vector((-0.056, -0.038, 0.008)), Vector((-0.056, -0.030, 0.008)), 0.0055, 0.0055, 14)
    add_tube_between(bm_red, Vector((0.056, -0.038, 0.008)), Vector((0.056, -0.030, 0.008)), 0.0055, 0.0055, 14)

    bm_scr = bmesh.new()
    v0 = bm_scr.verts.new(Vector((-0.059, -0.0335, 0.000)))
    v1 = bm_scr.verts.new(Vector((0.059, -0.0335, 0.000)))
    v2 = bm_scr.verts.new(Vector((0.059, -0.0335, 0.066)))
    v3 = bm_scr.verts.new(Vector((-0.059, -0.0335, 0.066)))
    bm_scr.faces.new((v0, v1, v2, v3))

    objs = [
        finalize_object("RimGrip", bm_rim, mat_grip, smooth=True, edge_split_deg=65.0),
        finalize_object("RimYellow", bm_yel, mat_yellow, smooth=True, edge_split_deg=65.0),
        finalize_object("WheelAlu", bm_alu, mat_alu, smooth=True, edge_split_deg=38.0),
        finalize_object("DashBody", bm_dash, mat_dash, smooth=True, edge_split_deg=42.0),
        finalize_object("DashButtons", bm_red, mat_red, smooth=True, edge_split_deg=45.0),
        finalize_object("DashScreen", bm_scr, mat_screen, smooth=False, edge_split_deg=0.0),
    ]
    joined = join_objects(objs, "SteeringWheel")
    export_selected_glb("steering_wheel.glb", [joined])


def build_racing_glove(side_sign, filename):
    """Sculpted white/black padded motorsport glove gripping the steering wheel rim at origin."""
    clear_scene()
    mat_white = make_mat("GloveWhite", (0.93, 0.94, 0.96), metallic=0.0, roughness=0.58)
    mat_black = make_mat("GloveBlack", (0.07, 0.08, 0.10), metallic=0.0, roughness=0.68)
    mat_red = make_mat("GloveAccent", (0.86, 0.14, 0.14), metallic=0.0, roughness=0.48)

    s = side_sign
    bm_w = bmesh.new()
    bm_b = bmesh.new()
    bm_r = bmesh.new()

    add_rounded_box(bm_w, Vector((s * 0.012, 0.036, -0.002)), (0.038, 0.058, 0.084), 0.012, 2)
    add_tube_between(bm_w, Vector((s * 0.014, 0.048, -0.006)), Vector((s * 0.022, 0.125, -0.018)), 0.035, 0.038, 20)
    add_tube_between(bm_b, Vector((s * 0.017, 0.082, -0.011)), Vector((s * 0.019, 0.102, -0.014)), 0.0385, 0.039, 20)
    add_rounded_box(bm_b, Vector((-s * 0.006, 0.014, -0.002)), (0.016, 0.026, 0.072), 0.006, 2)
    add_rounded_box(bm_r, Vector((s * 0.028, 0.018, 0.002)), (0.012, 0.028, 0.068), 0.004, 2)

    finger_zs = [0.028, 0.009, -0.010, -0.028]
    finger_rads = [0.0095, 0.0100, 0.0094, 0.0082]
    for fz, fr in zip(finger_zs, finger_rads):
        p_knuckle = Vector((s * 0.015, 0.008, fz))
        p_top = Vector((s * 0.002, -0.024, fz))
        p_tip = Vector((-s * 0.022, -0.014, fz - 0.002))
        add_tube_between(bm_w, p_knuckle, p_top, fr, fr * 0.94, 14)
        add_tube_between(bm_b, p_top, p_tip, fr * 0.92, fr * 0.80, 14)

    t0 = Vector((s * 0.004, 0.026, 0.032))
    t1 = Vector((-s * 0.016, 0.008, 0.044))
    t2 = Vector((-s * 0.028, -0.006, 0.032))
    add_tube_between(bm_w, t0, t1, 0.0125, 0.011, 14)
    add_tube_between(bm_b, t1, t2, 0.011, 0.0092, 14)

    objs = [
        finalize_object("GloveWhite", bm_w, mat_white, smooth=True, edge_split_deg=55.0),
        finalize_object("GloveBlack", bm_b, mat_black, smooth=True, edge_split_deg=55.0),
        finalize_object("GloveRed", bm_r, mat_red, smooth=True, edge_split_deg=45.0),
    ]
    joined = join_objects(objs, "RacingGlove")
    export_selected_glb(filename, [joined])


def build_kart_wheel():
    """Smooth 48-segment slick kart tire with recessed 5-spoke magnesium rim & stripe."""
    clear_scene()
    mat_tire = make_mat("SlickRubber", (0.055, 0.058, 0.064), metallic=0.0, roughness=0.62)
    mat_rim = make_mat("MagRim", (0.14, 0.15, 0.18), metallic=0.82, roughness=0.30)
    mat_lip = make_mat("RimLip", (0.78, 0.80, 0.84), metallic=0.92, roughness=0.20)
    mat_accent = make_mat("RimStripe", (0.95, 0.78, 0.10), metallic=0.1, roughness=0.38)

    segs = 48
    tire_profile = [
        (-0.062, 0.072),
        (-0.066, 0.092),
        (-0.067, 0.114),
        (-0.062, 0.129),
        (-0.052, 0.134),
        (0.0, 0.1355),
        (0.052, 0.134),
        (0.062, 0.129),
        (0.067, 0.114),
        (0.066, 0.092),
        (0.062, 0.072),
        (0.054, 0.068),
        (-0.054, 0.068),
    ]

    def lathe_profile(bm, profile, seg_count):
        rings = []
        for x, r in profile:
            ring = []
            for i in range(seg_count):
                a = 2.0 * math.pi * i / seg_count
                ring.append(bm.verts.new(Vector((x, r * math.cos(a), r * math.sin(a)))))
            rings.append(ring)
        n = len(rings)
        for p in range(n):
            np = (p + 1) % n
            for i in range(seg_count):
                ni = (i + 1) % seg_count
                bm.faces.new((rings[p][i], rings[p][ni], rings[np][ni], rings[np][i]))

    bm_tire = bmesh.new()
    lathe_profile(bm_tire, tire_profile, segs)

    bm_lip = bmesh.new()
    lip_profile = [
        (-0.060, 0.068),
        (-0.063, 0.074),
        (-0.058, 0.076),
        (-0.052, 0.068),
    ]
    lathe_profile(bm_lip, lip_profile, segs)
    lathe_profile(bm_lip, [(-x, r) for (x, r) in reversed(lip_profile)], segs)

    bm_accent = bmesh.new()
    stripe_prof = [(-0.0655, 0.104), (-0.0665, 0.109), (-0.0645, 0.109), (-0.0635, 0.104)]
    lathe_profile(bm_accent, stripe_prof, segs)
    lathe_profile(bm_accent, [(-x, r) for (x, r) in reversed(stripe_prof)], segs)

    bm_rim = bmesh.new()
    add_tube_between(bm_rim, Vector((-0.032, 0.0, 0.0)), Vector((0.032, 0.0, 0.0)), 0.024, 0.024, 24)
    for k in range(5):
        a = 2.0 * math.pi * k / 5.0
        dy, dz = math.cos(a), math.sin(a)
        add_tube_between(
            bm_rim,
            Vector((-0.014, dy * 0.020, dz * 0.020)),
            Vector((-0.026, dy * 0.069, dz * 0.069)),
            0.0095,
            0.008,
            12,
        )
        add_tube_between(
            bm_rim,
            Vector((0.014, dy * 0.020, dz * 0.020)),
            Vector((0.026, dy * 0.069, dz * 0.069)),
            0.0095,
            0.008,
            12,
        )
    add_tube_between(bm_lip, Vector((-0.045, 0.0, 0.0)), Vector((0.045, 0.0, 0.0)), 0.014, 0.014, 6)

    objs = [
        finalize_object("Tire", bm_tire, mat_tire, smooth=True, edge_split_deg=55.0),
        finalize_object("Rim", bm_rim, mat_rim, smooth=True, edge_split_deg=42.0),
        finalize_object("Lip", bm_lip, mat_lip, smooth=True, edge_split_deg=42.0),
        finalize_object("Stripe", bm_accent, mat_accent, smooth=True, edge_split_deg=60.0),
    ]
    joined = join_objects(objs, "KartWheel")
    export_selected_glb("kart_wheel.glb", [joined])


def build_kart_chassis():
    """Front kart cockpit geometry visible from POV."""
    clear_scene()
    mat_red = make_mat("KartRed", (0.84, 0.11, 0.12), metallic=0.25, roughness=0.28)
    mat_dark = make_mat("KartFrame", (0.09, 0.10, 0.12), metallic=0.45, roughness=0.42)
    mat_white = make_mat("PlateWhite", (0.94, 0.95, 0.97), metallic=0.05, roughness=0.35)
    mat_steel = make_mat("SteelCol", (0.68, 0.71, 0.76), metallic=0.88, roughness=0.25)

    bm_red = bmesh.new()
    bm_dark = bmesh.new()
    bm_white = bmesh.new()
    bm_steel = bmesh.new()

    add_rounded_box(bm_dark, Vector((0.0, 0.40, 0.08)), (0.62, 1.05, 0.028), 0.008, 2)
    add_tube_between(bm_red, Vector((-0.31, -0.10, 0.13)), Vector((-0.26, 0.78, 0.13)), 0.020, 0.020, 14)
    add_tube_between(bm_red, Vector((0.31, -0.10, 0.13)), Vector((0.26, 0.78, 0.13)), 0.020, 0.020, 14)
    add_tube_between(bm_red, Vector((-0.44, 0.94, 0.14)), Vector((0.44, 0.94, 0.14)), 0.032, 0.032, 16)
    add_tube_between(bm_red, Vector((-0.44, 0.94, 0.14)), Vector((-0.28, 0.78, 0.13)), 0.028, 0.022, 14)
    add_tube_between(bm_red, Vector((0.44, 0.94, 0.14)), Vector((0.28, 0.78, 0.13)), 0.028, 0.022, 14)

    add_rounded_box(bm_red, Vector((0.0, 0.62, 0.30)), (0.34, 0.34, 0.16), 0.035, 3)
    add_rounded_box(bm_white, Vector((0.0, 0.60, 0.382)), (0.21, 0.18, 0.014), 0.005, 1)
    add_rounded_box(bm_red, Vector((0.0, 0.88, 0.18)), (0.64, 0.20, 0.13), 0.035, 2)
    add_rounded_box(bm_red, Vector((-0.48, 0.05, 0.19)), (0.18, 0.72, 0.18), 0.032, 2)
    add_rounded_box(bm_red, Vector((0.48, 0.05, 0.19)), (0.18, 0.72, 0.18), 0.032, 2)

    add_tube_between(bm_steel, Vector((0.0, 0.34, 0.50)), Vector((0.0, 0.68, 0.16)), 0.014, 0.014, 16)
    add_tube_between(bm_dark, Vector((-0.42, 0.68, 0.135)), Vector((0.42, 0.68, 0.135)), 0.018, 0.018, 16)
    add_tube_between(bm_steel, Vector((-0.38, 0.63, 0.155)), Vector((0.0, 0.66, 0.165)), 0.007, 0.007, 10)
    add_tube_between(bm_steel, Vector((0.38, 0.63, 0.155)), Vector((0.0, 0.66, 0.165)), 0.007, 0.007, 10)

    add_rounded_box(bm_steel, Vector((-0.14, 0.76, 0.18)), (0.045, 0.012, 0.095), 0.003, 1)
    add_rounded_box(bm_steel, Vector((0.14, 0.76, 0.18)), (0.045, 0.012, 0.095), 0.003, 1)

    objs = [
        finalize_object("BodyRed", bm_red, mat_red, smooth=True, edge_split_deg=48.0),
        finalize_object("FrameDark", bm_dark, mat_dark, smooth=True, edge_split_deg=40.0),
        finalize_object("PlateWhite", bm_white, mat_white, smooth=True, edge_split_deg=45.0),
        finalize_object("SteelParts", bm_steel, mat_steel, smooth=True, edge_split_deg=40.0),
    ]
    joined = join_objects(objs, "KartChassis")
    export_selected_glb("kart_chassis.glb", [joined])


def build_tire_barrier():
    """Stack of 3 realistic smooth rubber barrier tires for MultiMesh instancing."""
    clear_scene()
    mat_rubber = make_mat("BarrierRubber", (0.07, 0.072, 0.078), metallic=0.0, roughness=0.78)
    bm = bmesh.new()

    major_segs = 32
    minor_segs = 14
    major_r = 0.23
    minor_r = 0.105

    offsets = [(0.0, 0.0, 0.105), (0.018, -0.012, 0.31), (-0.014, 0.015, 0.515)]
    for ox, oy, oz in offsets:
        rings = []
        for i in range(major_segs):
            th = 2.0 * math.pi * i / major_segs
            ct, st = math.cos(th), math.sin(th)
            ring = []
            for j in range(minor_segs):
                ph = 2.0 * math.pi * j / minor_segs
                cp, sp = math.cos(ph), math.sin(ph)
                rr = major_r + minor_r * cp
                ring.append(bm.verts.new(Vector((ox + rr * ct, oy + rr * st, oz + minor_r * sp))))
            rings.append(ring)
        for i in range(major_segs):
            ni = (i + 1) % major_segs
            for j in range(minor_segs):
                nj = (j + 1) % minor_segs
                bm.faces.new((rings[i][j], rings[ni][j], rings[ni][nj], rings[i][nj]))

    obj = finalize_object("TireBarrierStack", bm, mat_rubber, smooth=True, edge_split_deg=65.0)
    export_selected_glb("tire_barrier.glb", [obj])


def build_track_barrel():
    """Iconic bright lime-green safety drum with 3 embossed horizontal ribs."""
    clear_scene()
    mat_lime = make_mat("LimeBarrel", (0.48, 0.88, 0.12), metallic=0.05, roughness=0.38)
    bm = bmesh.new()

    segs = 36
    profile = [
        (0.0, 0.0),
        (0.28, 0.0),
        (0.285, 0.04),
        (0.28, 0.25),
        (0.305, 0.275),
        (0.28, 0.30),
        (0.28, 0.44),
        (0.305, 0.465),
        (0.28, 0.49),
        (0.28, 0.63),
        (0.305, 0.655),
        (0.28, 0.68),
        (0.285, 0.85),
        (0.30, 0.875),
        (0.27, 0.88),
        (0.26, 0.85),
        (0.0, 0.85),
    ]

    rings = []
    for r, z in profile:
        if r == 0.0:
            v = bm.verts.new(Vector((0.0, 0.0, z)))
            rings.append([v])
        else:
            ring = []
            for i in range(segs):
                a = 2.0 * math.pi * i / segs
                ring.append(bm.verts.new(Vector((r * math.cos(a), r * math.sin(a), z))))
            rings.append(ring)

    for p in range(len(rings) - 1):
        r0 = rings[p]
        r1 = rings[p + 1]
        if len(r0) == 1 and len(r1) > 1:
            for i in range(segs):
                ni = (i + 1) % segs
                bm.faces.new((r0[0], r1[ni], r1[i]))
        elif len(r0) > 1 and len(r1) == 1:
            for i in range(segs):
                ni = (i + 1) % segs
                bm.faces.new((r0[i], r0[ni], r1[0]))
        elif len(r0) > 1 and len(r1) > 1:
            for i in range(segs):
                ni = (i + 1) % segs
                bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))

    obj = finalize_object("TrackBarrel", bm, mat_lime, smooth=True, edge_split_deg=48.0)
    export_selected_glb("track_barrel.glb", [obj])


if __name__ == "__main__":
    print("=== Generating Indoor Karting POV assets in Blender ===")
    build_steering_wheel()
    build_racing_glove(-1.0, "racing_glove_left.glb")
    build_racing_glove(1.0, "racing_glove_right.glb")
    build_kart_wheel()
    build_kart_chassis()
    build_tire_barrier()
    build_track_barrel()
    print("=== All assets exported successfully ===")
