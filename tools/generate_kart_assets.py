"""
Headless Blender generator for Indoor Karting POV (.glb assets).
Compatible with Blender 3.6, 4.x, and 5.x.
Exports high-detail smooth PBR meshes into ./models/.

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


def finalize_object(name, bm, material, smooth=True, edge_split_deg=42.0, recalc_normals=True):
    if recalc_normals:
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
    ref = Vector((0.0, 0.0, 1.0)) if abs(z_axis.z) < 0.92 else Vector((1.0, 0.0, 0.0))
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


def add_tube_chain(bm, points, radii, segments=16, cap=True):
    n = len(points)
    if n < 2:
        return
    rings = []
    prev_x = None
    for i in range(n):
        if i == 0:
            tang = (points[1] - points[0]).normalized()
        elif i == n - 1:
            tang = (points[-1] - points[-2]).normalized()
        else:
            t0 = (points[i] - points[i - 1]).normalized()
            t1 = (points[i + 1] - points[i]).normalized()
            tang = (t0 + t1).normalized()
            if tang.length < 1e-5:
                tang = t0
        if prev_x is None:
            ref = Vector((0.0, 0.0, 1.0)) if abs(tang.z) < 0.9 else Vector((1.0, 0.0, 0.0))
            x_axis = ref.cross(tang).normalized()
        else:
            x_axis = (prev_x - tang * prev_x.dot(tang))
            if x_axis.length < 1e-5:
                ref = Vector((0.0, 0.0, 1.0)) if abs(tang.z) < 0.9 else Vector((1.0, 0.0, 0.0))
                x_axis = ref.cross(tang).normalized()
            else:
                x_axis.normalize()
        y_axis = tang.cross(x_axis).normalized()
        prev_x = x_axis
        r = radii[i]
        ring = []
        for s in range(segments):
            a = 2.0 * math.pi * s / segments
            ring.append(bm.verts.new(points[i] + (x_axis * math.cos(a) + y_axis * math.sin(a)) * r))
        rings.append(ring)

    for i in range(n - 1):
        r0, r1 = rings[i], rings[i + 1]
        for s in range(segments):
            ns = (s + 1) % segments
            bm.faces.new((r0[s], r0[ns], r1[ns], r1[s]))

    if cap:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])


def add_swept_profile(bm, path_pts, profile_2d, closed_path=False, cap_ends=True):
    """Sweeps a closed 2D cross-section [(outward, z_offset), ...] along an XY polyline."""
    up = Vector((0.0, 0.0, 1.0))
    n = len(path_pts)
    m = len(profile_2d)
    rings = []
    for i in range(n):
        if closed_path:
            p_prev = path_pts[(i - 1) % n]
            p_next = path_pts[(i + 1) % n]
            tang = (p_next - p_prev).normalized()
        elif i == 0:
            tang = (path_pts[1] - path_pts[0]).normalized()
        elif i == n - 1:
            tang = (path_pts[-1] - path_pts[-2]).normalized()
        else:
            t0 = (path_pts[i] - path_pts[i - 1]).normalized()
            t1 = (path_pts[i + 1] - path_pts[i]).normalized()
            tang = (t0 + t1).normalized()
            if tang.length < 1e-5:
                tang = t0
        outward = up.cross(tang).normalized()
        center = path_pts[i]
        ring = []
        for out_off, z_off in profile_2d:
            ring.append(bm.verts.new(center + outward * out_off + up * z_off))
        rings.append(ring)

    seg_count = n if closed_path else n - 1
    for i in range(seg_count):
        r0 = rings[i]
        r1 = rings[(i + 1) % n]
        for j in range(m):
            nj = (j + 1) % m
            bm.faces.new((r0[j], r1[j], r1[nj], r0[nj]))

    if cap_ends and not closed_path:
        bm.faces.new(list(reversed(rings[0])))
        bm.faces.new(rings[-1])


def add_rounded_box(bm, center, size, bevel_width=0.008, bevel_segs=2, rot_matrix=None):
    mat = Matrix.Translation(center)
    if rot_matrix is not None:
        mat = mat @ rot_matrix
    mat = mat @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    geom = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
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
    """D-shaped sculpted motorsport wheel + triangular CNC hub + buttons + sleek MyChron dash."""
    clear_scene()
    mat_grip = make_mat("WheelGrip", (0.048, 0.050, 0.056), metallic=0.0, roughness=0.78)
    mat_yellow = make_mat("WheelYellow", (0.98, 0.80, 0.08), metallic=0.06, roughness=0.42)
    mat_alu = make_mat("WheelAlu", (0.26, 0.28, 0.31), metallic=0.88, roughness=0.30)
    mat_bolt = make_mat("BoltChrome", (0.82, 0.84, 0.88), metallic=0.95, roughness=0.18)
    mat_dash = make_mat("DashBody", (0.065, 0.070, 0.082), metallic=0.18, roughness=0.38)
    mat_red = make_mat("AnodizedRed", (0.88, 0.13, 0.13), metallic=0.35, roughness=0.30)
    mat_blue = make_mat("AnodizedBlue", (0.12, 0.44, 0.90), metallic=0.35, roughness=0.30)
    mat_screen = make_mat(
        "DashScreen",
        (0.06, 0.62, 0.92),
        metallic=0.0,
        roughness=0.16,
        emission=(0.12, 0.78, 1.0),
        emission_strength=2.0,
    )

    major_segs = 72
    minor_segs = 22
    rx = 0.166
    rz = 0.156
    tube_r = 0.0178

    def rim_point(theta):
        x = rx * math.cos(theta)
        z = rz * math.sin(theta)
        if z > 0.114:
            z = 0.114 + (z - 0.114) * 0.34
        elif z < -0.108:
            z = -0.108 + (z + 0.108) * 0.34
        return Vector((x, 0.0, z))

    def tube_radius_at(theta):
        grip_boost = 0.0036 * (math.cos(theta) ** 4)
        thumb_swell = 0.0024 * math.exp(-((abs(math.sin(theta)) - 0.24) ** 2) / 0.014) * (math.cos(theta) ** 2)
        return tube_r + grip_boost + thumb_swell

    centers = [rim_point(2.0 * math.pi * i / major_segs) for i in range(major_segs)]
    bm_rim = bmesh.new()
    bm_yel = bmesh.new()
    uv_rim = bm_rim.loops.layers.uv.verify()
    uv_yel = bm_yel.loops.layers.uv.verify()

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
            pt = c + binorm * (math.cos(phi) * r * 0.94) + normal_y * (math.sin(phi) * r * 1.12)
            ring.append(pt)
        rings_rim.append(ring)

    def is_yellow_seg(i):
        theta = (2.0 * math.pi * i / major_segs) % (2.0 * math.pi)
        deg = math.degrees(theta)
        if 83.0 <= deg <= 97.0:
            return True
        if 29.0 <= deg <= 35.0 or 145.0 <= deg <= 151.0:
            return True
        return False

    for target_bm, uv_layer, want_yellow in ((bm_rim, uv_rim, False), (bm_yel, uv_yel, True)):
        for i in range(major_segs):
            if is_yellow_seg(i) != want_yellow:
                continue
            ni = (i + 1) % major_segs
            r0 = rings_rim[i]
            r1 = rings_rim[ni]
            v0 = [target_bm.verts.new(p) for p in r0]
            v1 = [target_bm.verts.new(p) for p in r1]
            u0 = (i / major_segs) * 6.0
            u1 = ((i + 1) / major_segs) * 6.0
            for j in range(minor_segs):
                nj = (j + 1) % minor_segs
                w0 = (j / minor_segs) * 2.0
                w1 = ((j + 1) / minor_segs) * 2.0
                face = target_bm.faces.new((v0[j], v1[j], v1[nj], v0[nj]))
                face.loops[0][uv_layer].uv = (u0, w0)
                face.loops[1][uv_layer].uv = (u1, w0)
                face.loops[2][uv_layer].uv = (u1, w1)
                face.loops[3][uv_layer].uv = (u0, w1)

    bm_alu = bmesh.new()
    # Lateral spokes
    add_rounded_box(bm_alu, Vector((-0.095, 0.008, -0.012)), (0.128, 0.009, 0.029), 0.0025, 2)
    add_rounded_box(bm_alu, Vector((0.095, 0.008, -0.012)), (0.128, 0.009, 0.029), 0.0025, 2)
    # Sculpted lower V-spokes leaving central steering shaft visible underneath
    add_tube_between(bm_alu, Vector((-0.036, 0.008, -0.028)), Vector((-0.068, 0.008, -0.118)), 0.013, 0.011, 14)
    add_tube_between(bm_alu, Vector((0.036, 0.008, -0.028)), Vector((0.068, 0.008, -0.118)), 0.013, 0.011, 14)
    add_rounded_box(bm_alu, Vector((0.0, 0.008, -0.036)), (0.096, 0.009, 0.044), 0.006, 2)
    # Central anodized hub collar & boss
    add_tube_between(bm_alu, Vector((0.0, -0.005, -0.020)), Vector((0.0, 0.056, -0.020)), 0.038, 0.032, 32)
    add_tube_between(bm_alu, Vector((0.0, 0.044, -0.020)), Vector((0.0, 0.064, -0.020)), 0.026, 0.024, 24)

    # Chrome hex bolts around hub and lower spoke tabs
    bm_bolt = bmesh.new()
    for k in range(6):
        a = k * math.pi / 3.0
        bx, bz = 0.027 * math.cos(a), -0.020 + 0.027 * math.sin(a)
        add_tube_between(bm_bolt, Vector((bx, -0.011, bz)), Vector((bx, -0.002, bz)), 0.0040, 0.0040, 10)
    for bx in (-0.060, 0.060):
        add_tube_between(bm_bolt, Vector((bx, 0.000, -0.012)), Vector((bx, 0.008, -0.012)), 0.0038, 0.0038, 10)
    add_tube_between(bm_bolt, Vector((0.0, -0.002, -0.048)), Vector((0.0, 0.006, -0.048)), 0.0055, 0.0055, 6)

    # Anodized buttons around lower hub plate
    bm_red = bmesh.new()
    bm_blue = bmesh.new()
    add_tube_between(bm_red, Vector((-0.052, -0.037, 0.012)), Vector((-0.052, -0.028, 0.012)), 0.0054, 0.0054, 14)
    add_tube_between(bm_red, Vector((0.052, -0.037, 0.012)), Vector((0.052, -0.028, 0.012)), 0.0054, 0.0054, 14)
    add_tube_between(bm_red, Vector((-0.088, 0.001, -0.012)), Vector((-0.088, 0.009, -0.012)), 0.0068, 0.0068, 16)
    add_tube_between(bm_blue, Vector((0.088, 0.001, -0.012)), Vector((0.088, 0.009, -0.012)), 0.0068, 0.0068, 16)

    # Sleek recessed MyChron-style digital dash housing
    # Screen face sits at Blender Y = -0.032 (Godot Z = +0.032), Z = 0.008..0.068 (center Z = 0.038 -> Godot Y = 0.038)
    bm_dash = bmesh.new()
    add_rounded_box(bm_dash, Vector((0.0, -0.018, 0.038)), (0.138, 0.025, 0.078), 0.006, 2)
    # Recessed sun-hood bezel around screen
    add_rounded_box(bm_dash, Vector((0.0, -0.0335, 0.073)), (0.136, 0.010, 0.010), 0.0025, 1)
    add_rounded_box(bm_dash, Vector((0.0, -0.0325, 0.003)), (0.136, 0.006, 0.010), 0.002, 1)
    add_rounded_box(bm_dash, Vector((-0.062, -0.0330, 0.038)), (0.012, 0.008, 0.072), 0.002, 1)
    add_rounded_box(bm_dash, Vector((0.062, -0.0330, 0.038)), (0.012, 0.008, 0.072), 0.002, 1)
    # Rear mounting clamp tying dash to wheel plate
    add_rounded_box(bm_dash, Vector((0.0, 0.002, 0.026)), (0.072, 0.018, 0.032), 0.004, 1)

    bm_scr = bmesh.new()
    v0 = bm_scr.verts.new(Vector((-0.056, -0.032, 0.008)))
    v1 = bm_scr.verts.new(Vector((0.056, -0.032, 0.008)))
    v2 = bm_scr.verts.new(Vector((0.056, -0.032, 0.068)))
    v3 = bm_scr.verts.new(Vector((-0.056, -0.032, 0.068)))
    bm_scr.faces.new((v0, v1, v2, v3))

    objs = [
        finalize_object("RimGrip", bm_rim, mat_grip, smooth=True, edge_split_deg=65.0),
        finalize_object("RimYellow", bm_yel, mat_yellow, smooth=True, edge_split_deg=65.0),
        finalize_object("WheelAlu", bm_alu, mat_alu, smooth=True, edge_split_deg=38.0),
        finalize_object("WheelBolts", bm_bolt, mat_bolt, smooth=True, edge_split_deg=38.0),
        finalize_object("DashBody", bm_dash, mat_dash, smooth=True, edge_split_deg=42.0),
        finalize_object("DashRedBtns", bm_red, mat_red, smooth=True, edge_split_deg=45.0),
        finalize_object("DashBlueBtn", bm_blue, mat_blue, smooth=True, edge_split_deg=45.0),
        finalize_object("DashScreen", bm_scr, mat_screen, smooth=False, edge_split_deg=0.0, recalc_normals=False),
    ]
    joined = join_objects(objs, "SteeringWheel")
    export_selected_glb("steering_wheel.glb", [joined])


def build_racing_glove(side_sign, filename):
    """
    Sculpted high-detail padded motorsport glove gripping the steering wheel rim at origin.
    ORIENTATION FIXED:
      Blender -Y = toward driver (wrist / cuff -> Godot +Z)
      Blender +Y = away from driver (fingers wrap across front -> Godot -Z)
    """
    clear_scene()
    mat_dark = make_mat("GloveBlack", (0.062, 0.066, 0.075), metallic=0.0, roughness=0.66)
    mat_pad = make_mat("GlovePad", (0.14, 0.15, 0.17), metallic=0.05, roughness=0.52)
    mat_accent = make_mat("GloveAccent", (0.86, 0.15, 0.14), metallic=0.05, roughness=0.44)
    mat_cuff = make_mat("GloveCuff", (0.08, 0.42, 0.36), metallic=0.0, roughness=0.72)

    s = side_sign
    bm_d = bmesh.new()
    bm_p = bmesh.new()
    bm_r = bmesh.new()
    bm_c = bmesh.new()

    # Main palm and metacarpal back facing driver (-Y)
    add_rounded_box(bm_d, Vector((s * 0.015, -0.042, -0.002)), (0.036, 0.062, 0.088), 0.013, 2)
    # Padded leather palm grip patch contacting rim
    add_rounded_box(bm_p, Vector((-s * 0.003, -0.015, -0.002)), (0.018, 0.026, 0.078), 0.007, 2)
    # Sculpted knuckle armor shell across back of hand
    add_rounded_box(bm_p, Vector((s * 0.026, -0.016, 0.000)), (0.014, 0.024, 0.078), 0.006, 2)
    for k in range(4):
        fz = 0.029 - k * 0.0195
        add_rounded_box(bm_r, Vector((s * 0.032, -0.015, fz)), (0.008, 0.015, 0.012), 0.003, 1)

    # Wrist body extending back toward driver (Blender -Y -> Godot +Z)
    add_tube_between(bm_d, Vector((s * 0.016, -0.056, -0.006)), Vector((s * 0.020, -0.118, -0.014)), 0.035, 0.038, 22)
    # Stitched wrist strap & Velcro lock
    add_tube_between(bm_p, Vector((s * 0.018, -0.082, -0.009)), Vector((s * 0.019, -0.098, -0.012)), 0.039, 0.0395, 22)
    add_rounded_box(bm_r, Vector((s * 0.034, -0.090, -0.004)), (0.016, 0.016, 0.022), 0.004, 1)
    # Contrasting knit cuff ring meeting suit forearm
    add_tube_between(bm_c, Vector((s * 0.020, -0.114, -0.013)), Vector((s * 0.022, -0.132, -0.016)), 0.038, 0.041, 22)

    # 4 segmented fingers wrapping from driver side (-Y), around outside (+X*s), across front (+Y), tucked inside (-X*s)
    finger_zs = [0.029, 0.010, -0.010, -0.028]
    finger_rads = [0.0096, 0.0102, 0.0095, 0.0084]
    for fz, fr in zip(finger_zs, finger_rads):
        p0 = Vector((s * 0.020, -0.018, fz))
        p1 = Vector((s * 0.027, 0.010, fz))
        p2 = Vector((s * 0.004, 0.027, fz))
        p3 = Vector((-s * 0.021, 0.013, fz - 0.002))
        add_tube_between(bm_d, p0, p1, fr, fr * 0.96, 14)
        add_tube_between(bm_p, p1, p2, fr * 0.94, fr * 0.88, 14)
        add_tube_between(bm_d, p2, p3, fr * 0.86, fr * 0.78, 14)
        # Micro knuckle seam ring
        add_tube_between(bm_r, p0 + (p1 - p0) * 0.42, p0 + (p1 - p0) * 0.56, fr * 1.03, fr * 1.03, 12)

    # Wrapped thumb resting along inner/upper driver side of wheel rim
    t0 = Vector((s * 0.006, -0.034, 0.030))
    t1 = Vector((-s * 0.014, -0.014, 0.045))
    t2 = Vector((-s * 0.027, 0.005, 0.032))
    t3 = Vector((-s * 0.022, 0.018, 0.016))
    add_tube_between(bm_d, t0, t1, 0.0128, 0.0114, 14)
    add_tube_between(bm_p, t1, t2, 0.0112, 0.0098, 14)
    add_tube_between(bm_d, t2, t3, 0.0096, 0.0082, 12)

    objs = [
        finalize_object("GloveBlack", bm_d, mat_dark, smooth=True, edge_split_deg=55.0),
        finalize_object("GlovePad", bm_p, mat_pad, smooth=True, edge_split_deg=50.0),
        finalize_object("GloveAccent", bm_r, mat_accent, smooth=True, edge_split_deg=45.0),
        finalize_object("GloveCuff", bm_c, mat_cuff, smooth=True, edge_split_deg=52.0),
    ]
    joined = join_objects(objs, "RacingGlove")
    export_selected_glb(filename, [joined])


def build_kart_wheel():
    """Smooth 48-seg slick kart tire with UVs, sidewall stencil arcs, twin-spoke rim, lugs & valve stem."""
    clear_scene()
    mat_tire = make_mat("SlickRubber", (0.072, 0.074, 0.080), metallic=0.0, roughness=0.58)
    mat_stencil = make_mat("TireStencil", (0.92, 0.90, 0.78), metallic=0.0, roughness=0.56)
    mat_rim = make_mat("MagRim", (0.14, 0.15, 0.18), metallic=0.84, roughness=0.28)
    mat_lip = make_mat("RimLip", (0.82, 0.84, 0.88), metallic=0.94, roughness=0.18)
    mat_accent = make_mat("RimStripe", (0.96, 0.78, 0.10), metallic=0.12, roughness=0.35)
    mat_valve = make_mat("BoltChrome", (0.90, 0.74, 0.24), metallic=0.92, roughness=0.22)

    segs = 48
    # Half-width 0.062 -> total 0.124 m (tucks cleanly inside wrap bumper at full lock!)
    tire_profile = [
        (-0.056, 0.072),
        (-0.061, 0.090),
        (-0.062, 0.114),
        (-0.058, 0.128),
        (-0.048, 0.1335),
        (-0.022, 0.1350),
        (0.0, 0.1354),
        (0.022, 0.1350),
        (0.048, 0.1335),
        (0.058, 0.128),
        (0.062, 0.114),
        (0.061, 0.090),
        (0.056, 0.072),
        (0.048, 0.068),
        (-0.048, 0.068),
    ]

    def lathe_profile_uv(bm, profile, seg_count, uv_layer=None):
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
            v0 = p / n
            v1 = (p + 1) / n
            for i in range(seg_count):
                ni = (i + 1) % seg_count
                u0 = i / seg_count
                u1 = (i + 1) / seg_count
                f = bm.faces.new((rings[p][i], rings[p][ni], rings[np][ni], rings[np][i]))
                if uv_layer is not None:
                    f.loops[0][uv_layer].uv = (u0, v0)
                    f.loops[1][uv_layer].uv = (u1, v0)
                    f.loops[2][uv_layer].uv = (u1, v1)
                    f.loops[3][uv_layer].uv = (u0, v1)

    bm_tire = bmesh.new()
    uv_tire = bm_tire.loops.layers.uv.verify()
    lathe_profile_uv(bm_tire, tire_profile, segs, uv_tire)

    # High-contrast sidewall stencil arcs & tread wear tick marks so rotation is instantly unmistakable
    bm_stencil = bmesh.new()
    for side_x in (-0.0625, 0.0625):
        out_x = side_x + (-0.0018 if side_x < 0 else 0.0018)
        for arc_deg in (0, 90, 180, 270):
            arc_len = 36 if (arc_deg in (0, 180)) else 16
            r_in, r_out = 0.095, 0.112
            prev_in = None
            prev_out = None
            for step in range(arc_len // 4 + 1):
                a = math.radians(arc_deg + step * 4)
                vi = bm_stencil.verts.new(Vector((out_x, r_in * math.cos(a), r_in * math.sin(a))))
                vo = bm_stencil.verts.new(Vector((out_x, r_out * math.cos(a), r_out * math.sin(a))))
                if prev_in is not None:
                    if side_x > 0:
                        bm_stencil.faces.new((prev_in, prev_out, vo, vi))
                    else:
                        bm_stencil.faces.new((prev_out, prev_in, vi, vo))
                prev_in, prev_out = vi, vo
    # Small outer shoulder marker blocks around tread edge (4x per side)
    for k in range(4):
        a = k * (math.pi * 0.5) + 0.35
        cy, cz = math.cos(a) * 0.1325, math.sin(a) * 0.1325
        for sx in (-0.044, 0.044):
            add_rounded_box(
                bm_stencil,
                Vector((sx, cy, cz)),
                (0.012, 0.008, 0.020),
                0.001,
                1,
                rot_matrix=Matrix.Rotation(a, 4, "X"),
            )

    bm_lip = bmesh.new()
    lip_profile = [
        (-0.056, 0.068),
        (-0.059, 0.074),
        (-0.054, 0.076),
        (-0.048, 0.068),
    ]
    lathe_profile_uv(bm_lip, lip_profile, segs)
    lathe_profile_uv(bm_lip, [(-x, r) for (x, r) in reversed(lip_profile)], segs)

    # Interrupted yellow rim stripe segments (easier to read rotation than a solid ring!)
    bm_accent = bmesh.new()
    for side_x in (-0.058, 0.058):
        for seg_idx in range(3):
            base_i = seg_idx * 16
            r_in, r_out = 0.075, 0.083
            x_a = side_x - 0.0012
            x_b = side_x + 0.0012
            for k in range(6):
                a0 = 2.0 * math.pi * (base_i + k) / segs
                a1 = 2.0 * math.pi * (base_i + k + 1) / segs
                p0 = Vector((x_a if side_x < 0 else x_b, r_in * math.cos(a0), r_in * math.sin(a0)))
                p1 = Vector((x_a if side_x < 0 else x_b, r_out * math.cos(a0), r_out * math.sin(a0)))
                p2 = Vector((x_a if side_x < 0 else x_b, r_out * math.cos(a1), r_out * math.sin(a1)))
                p3 = Vector((x_a if side_x < 0 else x_b, r_in * math.cos(a1), r_in * math.sin(a1)))
                v0, v1, v2, v3 = [bm_accent.verts.new(p) for p in (p0, p1, p2, p3)]
                if side_x > 0:
                    bm_accent.faces.new((v0, v1, v2, v3))
                else:
                    bm_accent.faces.new((v3, v2, v1, v0))

    bm_rim = bmesh.new()
    add_tube_between(bm_rim, Vector((-0.036, 0.0, 0.0)), Vector((0.036, 0.0, 0.0)), 0.025, 0.025, 28)
    for k in range(5):
        a = 2.0 * math.pi * k / 5.0
        dy, dz = math.cos(a), math.sin(a)
        for sx, sx_out in ((-0.015, -0.034), (0.015, 0.034)):
            add_tube_between(
                bm_rim,
                Vector((sx, dy * 0.021, dz * 0.021)),
                Vector((sx_out, dy * 0.068, dz * 0.068)),
                0.0092,
                0.0076,
                12,
            )

    bm_valve = bmesh.new()
    # Brass valve stem on outer rim + 3 hub lug bolts on each side + center axle nut
    for sx in (-1.0, 1.0):
        add_tube_between(bm_valve, Vector((sx * 0.034, 0.056, 0.0)), Vector((sx * 0.052, 0.052, 0.0)), 0.0042, 0.0036, 10)
        for k in range(3):
            a = k * (2.0 * math.pi / 3.0) + 0.52
            add_tube_between(
                bm_valve,
                Vector((sx * 0.030, math.cos(a) * 0.018, math.sin(a) * 0.018)),
                Vector((sx * 0.044, math.cos(a) * 0.018, math.sin(a) * 0.018)),
                0.0052,
                0.0052,
                6,
            )
    add_tube_between(bm_lip, Vector((-0.052, 0.0, 0.0)), Vector((0.052, 0.0, 0.0)), 0.014, 0.014, 6)

    objs = [
        finalize_object("Tire", bm_tire, mat_tire, smooth=True, edge_split_deg=55.0),
        finalize_object("TireStencil", bm_stencil, mat_stencil, smooth=False, edge_split_deg=0.0, recalc_normals=False),
        finalize_object("Rim", bm_rim, mat_rim, smooth=True, edge_split_deg=42.0),
        finalize_object("Lip", bm_lip, mat_lip, smooth=True, edge_split_deg=42.0),
        finalize_object("RimStripe", bm_accent, mat_accent, smooth=False, edge_split_deg=0.0, recalc_normals=False),
        finalize_object("Hardware", bm_valve, mat_valve, smooth=True, edge_split_deg=35.0),
    ]
    joined = join_objects(objs, "KartWheel")
    export_selected_glb("kart_wheel.glb", [joined])


def build_kart_chassis():
    """
    Sodi/rental-style open-cockpit indoor kart chassis visible from POV:
      - Full wrap-around molded black rubber bumper (wide flat rounded profile)
      - Forward-shifted low red nose fairing (keeps footwell, pedals & tie rods completely open!)
      - Red side pods with vents, bolt bosses & black rub rails
      - Ribbed right-side fuel/battery shroud with cap collar & green breather cap
      - Left brake cable conduit & master cylinder reservoir
      - Tubular steel frame, heel-rest tray, steering column pillow-block clamp
    (Rotating steering shaft, tie rods, front knuckles & pedals are animated live in Godot!)
    """
    clear_scene()
    mat_red = make_mat("KartRed", (0.84, 0.11, 0.12), metallic=0.28, roughness=0.26)
    mat_bumper = make_mat("BumperRubber", (0.068, 0.070, 0.076), metallic=0.0, roughness=0.72)
    mat_shroud = make_mat("ShroudMatte", (0.088, 0.092, 0.102), metallic=0.08, roughness=0.58)
    mat_dark = make_mat("KartFrame", (0.11, 0.12, 0.14), metallic=0.55, roughness=0.38)
    mat_white = make_mat("PlateWhite", (0.94, 0.95, 0.97), metallic=0.05, roughness=0.34)
    mat_steel = make_mat("SteelCol", (0.72, 0.75, 0.80), metallic=0.90, roughness=0.22)
    mat_cap = make_mat("CapGreen", (0.08, 0.68, 0.34), metallic=0.10, roughness=0.38)

    bm_red = bmesh.new()
    bm_bump = bmesh.new()
    bm_shroud = bmesh.new()
    bm_dark = bmesh.new()
    bm_white = bmesh.new()
    bm_steel = bmesh.new()
    bm_cap = bmesh.new()

    # --- Floorpan & ribbed aluminum heel tray ---
    add_rounded_box(bm_dark, Vector((0.0, 0.34, 0.072)), (0.66, 1.18, 0.024), 0.008, 2)
    add_rounded_box(bm_steel, Vector((0.0, 0.60, 0.090)), (0.48, 0.24, 0.012), 0.004, 1)
    for rx_i in range(-4, 5):
        add_rounded_box(bm_dark, Vector((rx_i * 0.05, 0.60, 0.098)), (0.016, 0.21, 0.008), 0.002, 1)

    # --- Tubular frame rails & dipped front axle crossmember ---
    for sx in (-1.0, 1.0):
        add_tube_between(bm_dark, Vector((sx * 0.30, -0.22, 0.115)), Vector((sx * 0.27, 0.84, 0.115)), 0.017, 0.017, 14)
        add_tube_between(bm_dark, Vector((sx * 0.27, 0.73, 0.115)), Vector((sx * 0.44, 0.73, 0.125)), 0.016, 0.016, 14)
        add_tube_between(bm_dark, Vector((sx * 0.26, 0.84, 0.115)), Vector((sx * 0.24, 0.99, 0.145)), 0.016, 0.016, 14)
        # Upper steering brace struts holding pillow-block bearing
        add_tube_between(bm_dark, Vector((sx * 0.26, 0.73, 0.115)), Vector((sx * 0.055, 0.54, 0.310)), 0.011, 0.011, 12)
        add_tube_between(bm_dark, Vector((sx * 0.27, 0.44, 0.115)), Vector((sx * 0.055, 0.54, 0.310)), 0.010, 0.010, 12)
        # Side bumper mount struts
        add_tube_between(bm_steel, Vector((sx * 0.30, 0.16, 0.135)), Vector((sx * 0.58, 0.16, 0.155)), 0.011, 0.011, 10)
        add_tube_between(bm_steel, Vector((sx * 0.28, 0.52, 0.135)), Vector((sx * 0.58, 0.52, 0.155)), 0.011, 0.011, 10)
        # Front kingpin C-yoke mount
        add_tube_between(bm_steel, Vector((sx * 0.47, 0.73, 0.100)), Vector((sx * 0.47, 0.73, 0.175)), 0.016, 0.016, 14)

    # Lower steering column cross-bridge & pillow-block clamp (matches shaft from (0,0.355,0.495) to (0,0.740,0.175))
    add_tube_between(bm_dark, Vector((-0.27, 0.73, 0.105)), Vector((0.27, 0.73, 0.105)), 0.015, 0.015, 14)
    add_rounded_box(bm_steel, Vector((0.0, 0.740, 0.152)), (0.092, 0.044, 0.044), 0.008, 2)
    add_rounded_box(bm_dark, Vector((0.0, 0.542, 0.310)), (0.128, 0.050, 0.048), 0.008, 2)
    add_tube_between(bm_steel, Vector((0.0, 0.525, 0.324)), Vector((0.0, 0.558, 0.296)), 0.022, 0.022, 20)

    # --- Full wrap-around black molded rubber bumper (swept rounded-rect profile) ---
    bumper_path = [
        Vector((-0.605, -0.26, 0.160)),
        Vector((-0.625, 0.08, 0.160)),
        Vector((-0.628, 0.44, 0.160)),
        Vector((-0.630, 0.70, 0.160)),
        Vector((-0.618, 0.85, 0.160)),
        Vector((-0.555, 0.96, 0.162)),
        Vector((-0.410, 1.032, 0.164)),
        Vector((-0.200, 1.062, 0.166)),
        Vector((0.000, 1.070, 0.166)),
        Vector((0.200, 1.062, 0.166)),
        Vector((0.410, 1.032, 0.164)),
        Vector((0.555, 0.96, 0.162)),
        Vector((0.618, 0.85, 0.160)),
        Vector((0.630, 0.70, 0.160)),
        Vector((0.628, 0.44, 0.160)),
        Vector((0.625, 0.08, 0.160)),
        Vector((0.605, -0.26, 0.160)),
    ]
    # Rounded wide flat bumper cross-section
    bumper_prof = [
        (-0.026, -0.058),
        (0.012, -0.064),
        (0.028, -0.044),
        (0.032, 0.0),
        (0.028, 0.044),
        (0.012, 0.064),
        (-0.026, 0.058),
        (-0.030, 0.0),
    ]
    add_swept_profile(bm_bump, bumper_path, bumper_prof, closed_path=False, cap_ends=True)

    # Molded rubber shock dampers on front nose bar
    for dx in (-0.28, -0.09, 0.09, 0.28):
        add_rounded_box(bm_bump, Vector((dx, 0.99, 0.162)), (0.048, 0.095, 0.068), 0.010, 2)

    # --- Forward-shifted low red nose fairing (keeps pedals & tie rods completely open!) ---
    add_rounded_box(
        bm_red,
        Vector((0.0, 0.94, 0.255)),
        (0.68, 0.22, 0.115),
        0.032,
        3,
        rot_matrix=Matrix.Rotation(math.radians(-16.0), 4, "X"),
    )
    add_rounded_box(
        bm_red,
        Vector((0.0, 0.86, 0.305)),
        (0.36, 0.14, 0.075),
        0.022,
        2,
        rot_matrix=Matrix.Rotation(math.radians(-26.0), 4, "X"),
    )
    # Winglet cheeks curving slightly toward front bumper corners
    for sx in (-1.0, 1.0):
        add_rounded_box(
            bm_red,
            Vector((sx * 0.38, 0.92, 0.232)),
            (0.26, 0.17, 0.085),
            0.024,
            2,
            rot_matrix=Matrix.Rotation(math.radians(sx * -18.0), 4, "Z") @ Matrix.Rotation(math.radians(-14.0), 4, "X"),
        )
    # White front racing number plate & hex bolts on nose spoiler
    add_rounded_box(
        bm_white,
        Vector((0.0, 0.895, 0.330)),
        (0.24, 0.145, 0.014),
        0.005,
        1,
        rot_matrix=Matrix.Rotation(math.radians(-24.0), 4, "X"),
    )
    for bx in (-0.095, 0.095):
        for by in (0.855, 0.935):
            add_tube_between(bm_steel, Vector((bx, by, 0.332)), Vector((bx, by, 0.344)), 0.0055, 0.0055, 8)
    # Black air intake vents recessed across front fairing
    for vx in (-0.22, -0.14, 0.14, 0.22):
        add_rounded_box(bm_shroud, Vector((vx, 0.96, 0.295)), (0.048, 0.072, 0.018), 0.004, 1)

    # --- Sculpted red side pods flanking driver thighs + rub strips + louver vents ---
    for sx in (-1.0, 1.0):
        add_rounded_box(bm_red, Vector((sx * 0.505, 0.10, 0.215)), (0.195, 0.78, 0.165), 0.036, 3)
        # Sloped front nose of side pod
        add_rounded_box(
            bm_red,
            Vector((sx * 0.505, 0.48, 0.192)),
            (0.185, 0.20, 0.135),
            0.030,
            2,
            rot_matrix=Matrix.Rotation(math.radians(-18.0), 4, "X"),
        )
        # White racing graphic strip on top of pod
        add_rounded_box(bm_white, Vector((sx * 0.505, 0.16, 0.298)), (0.088, 0.46, 0.010), 0.004, 1)
        # Outer black rubber trim ledge
        add_rounded_box(bm_bump, Vector((sx * 0.595, 0.12, 0.185)), (0.032, 0.74, 0.072), 0.008, 2)
        # Cooling louver slots
        for k in range(4):
            add_rounded_box(bm_shroud, Vector((sx * 0.495, -0.06 + k * 0.065, 0.298)), (0.125, 0.022, 0.012), 0.003, 1)

    # --- Right-side ribbed fuel/battery shroud (matches reference photos!) ---
    add_rounded_box(bm_shroud, Vector((0.355, 0.12, 0.215)), (0.148, 0.62, 0.205), 0.026, 2)
    for k in range(5):
        ry = -0.02 + k * 0.068
        add_rounded_box(bm_dark, Vector((0.355, ry, 0.318)), (0.132, 0.026, 0.022), 0.005, 1)
    # Recessed filler cap collar + green breather cap + latch strap
    add_tube_between(bm_steel, Vector((0.355, 0.335, 0.295)), Vector((0.355, 0.335, 0.332)), 0.044, 0.042, 24)
    add_tube_between(bm_cap, Vector((0.355, 0.335, 0.326)), Vector((0.355, 0.335, 0.356)), 0.032, 0.029, 20)
    add_rounded_box(bm_red, Vector((0.355, 0.415, 0.312)), (0.112, 0.058, 0.016), 0.004, 1)
    # Curved braided fuel breather hose
    hose_pts = [
        Vector((0.355, 0.335, 0.356)),
        Vector((0.330, 0.380, 0.365)),
        Vector((0.300, 0.435, 0.330)),
        Vector((0.285, 0.475, 0.240)),
    ]
    add_tube_chain(bm_cap, hose_pts, [0.006, 0.006, 0.006, 0.006], segments=10, cap=True)

    # --- Left-side cable guard rail + brake master cylinder + braided brake line ---
    add_rounded_box(bm_shroud, Vector((-0.345, 0.08, 0.165)), (0.095, 0.54, 0.115), 0.020, 2)
    add_rounded_box(bm_steel, Vector((-0.265, 0.62, 0.145)), (0.054, 0.115, 0.058), 0.008, 2)
    add_tube_between(bm_dark, Vector((-0.265, 0.65, 0.172)), Vector((-0.265, 0.65, 0.205)), 0.020, 0.020, 16)
    brake_line = [
        Vector((-0.265, 0.57, 0.148)),
        Vector((-0.285, 0.38, 0.125)),
        Vector((-0.300, 0.12, 0.122)),
        Vector((-0.300, -0.18, 0.125)),
    ]
    add_tube_chain(bm_dark, brake_line, [0.007, 0.007, 0.007, 0.007], segments=10, cap=True)

    # --- Front seat bucket edge & ribbed thigh bolster (subtle anchor at bottom of frame) ---
    add_rounded_box(bm_shroud, Vector((0.0, -0.18, 0.125)), (0.40, 0.34, 0.045), 0.018, 2)
    for sx in (-1.0, 1.0):
        add_rounded_box(bm_shroud, Vector((sx * 0.22, -0.18, 0.235)), (0.055, 0.38, 0.225), 0.020, 2)

    objs = [
        finalize_object("BodyRed", bm_red, mat_red, smooth=True, edge_split_deg=48.0),
        finalize_object("WrapBumper", bm_bump, mat_bumper, smooth=True, edge_split_deg=52.0),
        finalize_object("ShroudMatte", bm_shroud, mat_shroud, smooth=True, edge_split_deg=46.0),
        finalize_object("FrameDark", bm_dark, mat_dark, smooth=True, edge_split_deg=40.0),
        finalize_object("PlateWhite", bm_white, mat_white, smooth=True, edge_split_deg=45.0),
        finalize_object("SteelParts", bm_steel, mat_steel, smooth=True, edge_split_deg=40.0),
        finalize_object("CapGreen", bm_cap, mat_cap, smooth=True, edge_split_deg=45.0),
    ]
    joined = join_objects(objs, "KartChassis")
    export_selected_glb("kart_chassis.glb", [joined])


def build_tire_barrier():
    """Stack of 3 realistic smooth rubber barrier tires for MultiMesh instancing."""
    clear_scene()
    mat_rubber = make_mat("BarrierRubber", (0.072, 0.074, 0.080), metallic=0.0, roughness=0.78)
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
    """Bright lime-green safety drum with 3 embossed horizontal ribs."""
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
