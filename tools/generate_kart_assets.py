"""
Headless Blender generator for Indoor Karting POV (.glb assets).
Compatible with Blender 3.6, 4.x, and 5.x (incl. Blender 5.3.1).
Exports detailed, UV-mapped, packed-texture meshes into ./models/.
"""

import array
import math
import os
import tempfile
import bpy
import bmesh
from mathutils import Matrix, Vector

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT_DIR = os.path.join(PROJECT_ROOT, "models")
os.makedirs(OUT_DIR, exist_ok=True)
_TEMP_FILES = []


def cleanup_temp_files():
    for p in _TEMP_FILES:
        try:
            if os.path.exists(p):
                os.remove(p)
        except OSError:
            pass
    _TEMP_FILES.clear()


def clear_scene():
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for mesh in list(bpy.data.meshes):
        bpy.data.meshes.remove(mesh, do_unlink=True)
    for mat in list(bpy.data.materials):
        bpy.data.materials.remove(mat, do_unlink=True)
    for img in list(bpy.data.images):
        bpy.data.images.remove(img, do_unlink=True)


def set_bsdf_input(bsdf, names, value):
    for name in names:
        if name in bsdf.inputs:
            bsdf.inputs[name].default_value = value
            return


def create_packed_image(name, width, height, rgba_array, is_color=True):
    img = bpy.data.images.new(name=name, width=width, height=height, alpha=True, float_buffer=False)
    try:
        img.colorspace_settings.name = "sRGB" if is_color else "Non-Color"
    except TypeError:
        pass
    img.pixels.foreach_set(rgba_array)
    fd, tmp_path = tempfile.mkstemp(prefix=f"{name}_", suffix=".png")
    os.close(fd)
    img.filepath_raw = tmp_path
    img.file_format = "PNG"
    img.save()
    img.pack()
    _TEMP_FILES.append(tmp_path)
    return img


def make_suit_grid_texture(name="TexSuitGrid", size=512):
    buf = array.array("f", [0.0] * (size * size * 4))
    cell = 32
    for y in range(size):
        fy = y % cell
        for x in range(size):
            fx = x % cell
            twill = 0.016 if ((x + y) % 4 < 2) else -0.012
            noise = 0.008 * math.sin(x * 0.65) * math.cos(y * 0.45)
            r = 0.105 + twill + noise
            g = 0.112 + twill + noise
            b = 0.128 + twill + noise
            if fx == 0 or fy == 0:
                r, g, b = 0.56, 0.59, 0.64
            elif fx == 1 or fy == 1:
                r, g, b = 0.27, 0.29, 0.33
            idx = (y * size + x) * 4
            buf[idx] = max(0.0, min(1.0, r))
            buf[idx + 1] = max(0.0, min(1.0, g))
            buf[idx + 2] = max(0.0, min(1.0, b))
            buf[idx + 3] = 1.0
    return create_packed_image(name, size, size, buf, is_color=True)


def make_carbon_texture(name="TexCarbon", size=256):
    buf = array.array("f", [0.0] * (size * size * 4))
    for y in range(size):
        for x in range(size):
            px = (x // 4) % 4
            py = (y // 4) % 4
            phase = (px + py) % 4
            if phase < 2:
                v = 0.092 + 0.036 * math.sin((x % 4) * 0.8)
            else:
                v = 0.044 + 0.022 * math.sin((y % 4) * 0.8)
            idx = (y * size + x) * 4
            buf[idx] = v
            buf[idx + 1] = v * 1.03
            buf[idx + 2] = v * 1.10
            buf[idx + 3] = 1.0
    return create_packed_image(name, size, size, buf, is_color=True)


def make_slick_tire_texture(name="TexSlickTire", width=1024, height=512):
    buf = array.array("f", [0.0] * (width * height * 4))
    for y in range(height):
        v = y / float(height - 1)
        dist_center = abs(v - 0.5)
        for x in range(width):
            u = x / float(width)
            ang = u * 2.0 * math.pi
            micro = 0.012 * math.sin(ang * 32.0 + v * 22.0) + 0.008 * math.cos(ang * 64.0)
            streak = 0.018 * math.sin(v * 96.0 + 0.4 * math.sin(ang * 6.0))

            if dist_center < 0.25:
                wear = max(0.0, 1.0 - dist_center / 0.21)
                base = 0.072 + 0.068 * wear + streak + micro
                r = base * 1.02
                g = base * 0.99
                b = base * 0.95
                in_edge = 0.195 < dist_center < 0.238
                if in_edge:
                    for tick_u in (0.0, 0.25, 0.50, 0.75):
                        du = abs(((u - tick_u + 0.5) % 1.0) - 0.5)
                        if du < 0.014:
                            r, g, b = 0.74, 0.70, 0.44
                            break
                if abs(dist_center - 0.10) < 0.006 or abs(dist_center - 0.03) < 0.004:
                    r *= 0.72
                    g *= 0.72
                    b *= 0.72
            else:
                r = 0.054 + micro * 0.6
                g = 0.056 + micro * 0.6
                b = 0.062 + micro * 0.6
                sw = (dist_center - 0.25) / 0.25
                if 0.30 < sw < 0.62:
                    for arc_c, col in ((0.18, (0.92, 0.93, 0.95)), (0.68, (0.95, 0.78, 0.12))):
                        du = abs(((u - arc_c + 0.5) % 1.0) - 0.5)
                        if du < 0.095:
                            seg_block = int((u * 96.0)) % 3 != 0
                            if seg_block or 0.42 < sw < 0.50:
                                r, g, b = col
                                break

            idx = (y * width + x) * 4
            buf[idx] = max(0.0, min(1.0, r))
            buf[idx + 1] = max(0.0, min(1.0, g))
            buf[idx + 2] = max(0.0, min(1.0, b))
            buf[idx + 3] = 1.0
    return create_packed_image(name, width, height, buf, is_color=True)


def make_mat(
    name,
    color,
    metallic=0.0,
    roughness=0.5,
    coat=0.0,
    coat_roughness=0.15,
    emission=None,
    emission_strength=0.0,
    image=None,
):
    existing = bpy.data.materials.get(name)
    if existing is not None:
        try:
            bpy.data.materials.remove(existing, do_unlink=True)
        except ReferenceError:
            pass

    mat = bpy.data.materials.new(name=name)
    if bpy.app.version < (5, 0, 0):
        mat.use_nodes = True
    nt = mat.node_tree
    bsdf = None
    for node in nt.nodes:
        if node.type == "BSDF_PRINCIPLED":
            bsdf = node
            break
    if bsdf is None:
        return mat

    set_bsdf_input(bsdf, ("Base Color",), (color[0], color[1], color[2], 1.0))
    set_bsdf_input(bsdf, ("Metallic",), metallic)
    set_bsdf_input(bsdf, ("Roughness",), roughness)

    if coat > 0.0:
        set_bsdf_input(bsdf, ("Coat Weight", "Clearcoat"), coat)
        set_bsdf_input(bsdf, ("Coat Roughness", "Clearcoat Roughness"), coat_roughness)

    if emission is not None and emission_strength > 0.0:
        set_bsdf_input(bsdf, ("Emission Color", "Emission"), (emission[0], emission[1], emission[2], 1.0))
        set_bsdf_input(bsdf, ("Emission Strength",), emission_strength)

    if image is not None:
        tex_node = nt.nodes.new(type="ShaderNodeTexImage")
        tex_node.image = image
        tex_node.location = (-360, 260)
        nt.links.new(tex_node.outputs["Color"], bsdf.inputs["Base Color"])

    return mat


def _ensure_live_material(material, fallback_name="FallbackMat"):
    if material is not None:
        try:
            _ = material.name
            if material.name in bpy.data.materials:
                return material
        except ReferenceError:
            pass
    return make_mat(fallback_name, (0.5, 0.5, 0.5), metallic=0.0, roughness=0.5)


def get_uv_layer(bm):
    uv_layer = bm.loops.layers.uv.get("UVMap")
    if uv_layer is None:
        uv_layer = bm.loops.layers.uv.new("UVMap")
    return uv_layer


def apply_box_uvs(bm, scale=2.5):
    uv_layer = get_uv_layer(bm)
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                loop[uv_layer].uv = (co.x * scale, co.y * scale)
            elif ax >= ay and ax >= az:
                loop[uv_layer].uv = (co.y * scale, co.z * scale)
            else:
                loop[uv_layer].uv = (co.x * scale, co.z * scale)


def sanitize_bmesh(bm, weld_verts=True):
    if weld_verts and bm.verts:
        bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-5)
    if weld_verts and bm.edges:
        bmesh.ops.dissolve_degenerate(bm, dist=1e-5, edges=list(bm.edges))
    bm.normal_update()
    bm.faces.ensure_lookup_table()
    bad_faces = [
        f
        for f in bm.faces
        if (not f.is_valid)
        or f.calc_area() < 1e-8
        or (not all(math.isfinite(c) for c in f.normal))
        or f.normal.length < 1e-6
    ]
    if bad_faces:
        bmesh.ops.delete(bm, geom=bad_faces, context="FACES")
    bm.verts.ensure_lookup_table()
    loose_verts = [v for v in bm.verts if not v.is_valid or len(v.link_faces) == 0]
    if loose_verts:
        bmesh.ops.delete(bm, geom=loose_verts, context="VERTS")
    bm.normal_update()


def sanitize_mesh_polygons(mesh):
    bm = bmesh.new()
    bm.from_mesh(mesh)
    sanitize_bmesh(bm, weld_verts=False)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()


def finalize_object(
    name,
    bm,
    material,
    smooth=True,
    edge_split_deg=44.0,
    recalc_normals=True,
    auto_uv_scale=None,
):
    sanitize_bmesh(bm, weld_verts=True)
    if recalc_normals and bm.faces:
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    sanitize_bmesh(bm, weld_verts=False)

    if auto_uv_scale is not None:
        apply_box_uvs(bm, auto_uv_scale)
    else:
        get_uv_layer(bm)

    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm.to_mesh(mesh)
    bm.free()

    if smooth:
        for poly in mesh.polygons:
            poly.use_smooth = True

    live_mat = _ensure_live_material(material, name + "_FallbackMat")
    mesh.materials.append(live_mat)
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


def export_selected_glb(filename, objects):
    for o in objects:
        if o.type == "MESH":
            sanitize_mesh_polygons(o.data)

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
    print(f"[ASSETS] Exported {out_path} ({tris} base tris, {len(objects)} objs)")


def add_tube_between(bm, p0, p1, r0, r1, segments=24, cap=True, uv_scale_u=1.0, uv_scale_v=1.0):
    uv_layer = get_uv_layer(bm)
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

    v_top = length * uv_scale_v
    for i in range(segments):
        ni = (i + 1) % segments
        f = bm.faces.new((ring0[i], ring0[ni], ring1[ni], ring1[i]))
        u0 = (i / float(segments)) * uv_scale_u
        u1 = ((i + 1) / float(segments)) * uv_scale_u
        f.loops[0][uv_layer].uv = (u0, 0.0)
        f.loops[1][uv_layer].uv = (u1, 0.0)
        f.loops[2][uv_layer].uv = (u1, v_top)
        f.loops[3][uv_layer].uv = (u0, v_top)

    if cap:
        c0 = bm.verts.new(p0)
        c1 = bm.verts.new(p1)
        for i in range(segments):
            ni = (i + 1) % segments
            a0 = 2.0 * math.pi * i / segments
            a1 = 2.0 * math.pi * ni / segments
            f0 = bm.faces.new((c0, ring0[ni], ring0[i]))
            f0.loops[0][uv_layer].uv = (0.5, 0.5)
            f0.loops[1][uv_layer].uv = (0.5 + 0.4 * math.cos(a1), 0.5 + 0.4 * math.sin(a1))
            f0.loops[2][uv_layer].uv = (0.5 + 0.4 * math.cos(a0), 0.5 + 0.4 * math.sin(a0))
            f1 = bm.faces.new((c1, ring1[i], ring1[ni]))
            f1.loops[0][uv_layer].uv = (0.5, 0.5)
            f1.loops[1][uv_layer].uv = (0.5 + 0.4 * math.cos(a0), 0.5 + 0.4 * math.sin(a0))
            f1.loops[2][uv_layer].uv = (0.5 + 0.4 * math.cos(a1), 0.5 + 0.4 * math.sin(a1))


def add_rounded_box(bm, center, size, bevel_width=0.008, bevel_segs=3, rot_matrix=None):
    mat = Matrix.Translation(center)
    if rot_matrix is not None:
        mat = mat @ rot_matrix
    mat = mat @ Matrix.Diagonal((size[0], size[1], size[2], 1.0))
    geom = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
    verts = geom["verts"]
    edges = list({e for v in verts for e in v.link_edges})
    if bevel_width > 0.0:
        max_b = min(size[0], size[1], size[2]) * 0.42
        bw = min(bevel_width, max_b)
        bmesh.ops.bevel(
            bm,
            geom=edges,
            offset=bw,
            segments=bevel_segs,
            profile=0.5,
            affect="EDGES",
            clamp_overlap=True,
        )


def add_sphere(bm, center, radius, scale_xyz=(1.0, 1.0, 1.0), u_segs=24, v_segs=16):
    mat = Matrix.Translation(center) @ Matrix.Diagonal((scale_xyz[0], scale_xyz[1], scale_xyz[2], 1.0))
    bmesh.ops.create_uvsphere(bm, u_segments=u_segs, v_segments=v_segs, radius=radius, matrix=mat)


def add_lathe_profile(bm, profile, segs, axis="X", assign_tire_uv=False, symmetric_tire_uv=False):
    uv_layer = get_uv_layer(bm)
    rings = []
    for ax, r in profile:
        if r <= 1e-5:
            if axis == "X":
                rings.append([bm.verts.new(Vector((ax, 0.0, 0.0)))])
            else:
                rings.append([bm.verts.new(Vector((0.0, 0.0, ax)))])
        else:
            ring = []
            for i in range(segs):
                a = 2.0 * math.pi * i / segs
                ca, sa = math.cos(a), math.sin(a)
                if axis == "X":
                    ring.append(bm.verts.new(Vector((ax, r * ca, r * sa))))
                else:
                    ring.append(bm.verts.new(Vector((r * ca, r * sa, ax))))
            rings.append(ring)

    n = len(rings)
    outer_span = 11.0
    for p in range(n - 1 if not assign_tire_uv else n):
        np = (p + 1) % n
        r0 = rings[p]
        r1 = rings[np]
        if symmetric_tire_uv:
            if p < 11:
                v0 = p / outer_span
                v1 = (p + 1) / outer_span
            else:
                v0 = 0.02
                v1 = 0.02
        else:
            v0 = p / float(n)
            v1 = (p + 1) / float(n)
        if len(r0) == 1 and len(r1) > 1:
            for i in range(segs):
                ni = (i + 1) % segs
                f = bm.faces.new((r0[0], r1[ni], r1[i]))
                for lp in f.loops:
                    lp[uv_layer].uv = (i / float(segs), v0)
        elif len(r0) > 1 and len(r1) == 1:
            for i in range(segs):
                ni = (i + 1) % segs
                f = bm.faces.new((r0[i], r0[ni], r1[0]))
                for lp in f.loops:
                    lp[uv_layer].uv = (i / float(segs), v1)
        elif len(r0) > 1 and len(r1) > 1:
            for i in range(segs):
                ni = (i + 1) % segs
                f = bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
                u0 = i / float(segs)
                u1 = (i + 1) / float(segs)
                f.loops[0][uv_layer].uv = (u0, v0)
                f.loops[1][uv_layer].uv = (u1, v0)
                f.loops[2][uv_layer].uv = (u1, v1)
                f.loops[3][uv_layer].uv = (u0, v1)


def add_swept_band(bm, pts_xy, z_bot, z_top, thickness, closed=True):
    n = len(pts_xy)
    cx = sum(p[0] for p in pts_xy) / n
    cy = sum(p[1] for p in pts_xy) / n
    centroid = Vector((cx, cy, 0.0))

    rings = []
    half_t = thickness * 0.5
    cham = min(0.024, (z_top - z_bot) * 0.24)
    section = [
        (-half_t, z_bot + cham),
        (-half_t + 0.015, z_bot),
        (half_t - 0.015, z_bot),
        (half_t, z_bot + cham),
        (half_t, z_top - cham),
        (half_t - 0.018, z_top),
        (-half_t + 0.018, z_top),
        (-half_t, z_top - cham),
    ]
    for i in range(n):
        p_cur = Vector((pts_xy[i][0], pts_xy[i][1], 0.0))
        p_nxt = Vector((pts_xy[(i + 1) % n][0], pts_xy[(i + 1) % n][1], 0.0)) if (closed or i < n - 1) else p_cur
        p_prv = Vector((pts_xy[(i - 1) % n][0], pts_xy[(i - 1) % n][1], 0.0)) if (closed or i > 0) else p_cur
        tang = p_nxt - p_prv
        if tang.length < 1e-5:
            tang = Vector((1.0, 0.0, 0.0))
        else:
            tang.normalize()
        out_n = Vector((tang.y, -tang.x, 0.0))
        if out_n.dot(p_cur - centroid) < 0.0 and closed:
            out_n = -out_n
        ring = [bm.verts.new(Vector((p_cur.x + out_n.x * s_off, p_cur.y + out_n.y * s_off, s_z))) for s_off, s_z in section]
        rings.append(ring)

    m = len(section)
    limit = n if closed else n - 1
    for i in range(limit):
        ni = (i + 1) % n
        r0 = rings[i]
        r1 = rings[ni]
        for j in range(m):
            nj = (j + 1) % m
            bm.faces.new((r0[j], r1[j], r1[nj], r0[nj]))
    if not closed:
        c0 = bm.verts.new(sum((v.co for v in rings[0]), Vector()) / m)
        c1 = bm.verts.new(sum((v.co for v in rings[-1]), Vector()) / m)
        for j in range(m):
            nj = (j + 1) % m
            bm.faces.new((c0, rings[0][nj], rings[0][j]))
            bm.faces.new((c1, rings[-1][j], rings[-1][nj]))


def add_lofted_tube(bm, sections, uv_scale_u=1.0, uv_scale_v=1.0, cap_start=True, cap_end=True):
    uv_layer = get_uv_layer(bm)
    rings = []
    for sec in sections:
        rings.append([bm.verts.new(p) for p in sec])
    m = len(rings[0])
    n = len(rings)
    for i in range(n - 1):
        v0 = (i / float(max(1, n - 1))) * uv_scale_v
        v1 = ((i + 1) / float(max(1, n - 1))) * uv_scale_v
        r0 = rings[i]
        r1 = rings[i + 1]
        for j in range(m):
            nj = (j + 1) % m
            f = bm.faces.new((r0[j], r0[nj], r1[nj], r1[j]))
            u0 = (j / float(m)) * uv_scale_u
            u1 = ((j + 1) / float(m)) * uv_scale_u
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)
    if cap_start:
        c0 = bm.verts.new(sum((v.co for v in rings[0]), Vector()) / m)
        for j in range(m):
            nj = (j + 1) % m
            f = bm.faces.new((c0, rings[0][nj], rings[0][j]))
            for lp in f.loops:
                lp[uv_layer].uv = (0.5, 0.0)
    if cap_end:
        c1 = bm.verts.new(sum((v.co for v in rings[-1]), Vector()) / m)
        for j in range(m):
            nj = (j + 1) % m
            f = bm.faces.new((c1, rings[-1][j], rings[-1][nj]))
            for lp in f.loops:
                lp[uv_layer].uv = (0.5, uv_scale_v)


def _make_oval_ring(center, rx, rz, segs):
    ring = []
    for j in range(segs):
        a = 2.0 * math.pi * j / segs
        ring.append(Vector((center.x + math.cos(a) * rx, center.y, center.z + math.sin(a) * rz)))
    return ring


def build_steering_wheel():
    clear_scene()
    tex_carbon = make_carbon_texture("TexCarbonDash")
    mat_grip = make_mat("WheelGrip", (0.042, 0.045, 0.052), metallic=0.0, roughness=0.78)
    mat_stripe = make_mat("WheelYellow", (0.96, 0.78, 0.08), metallic=0.05, roughness=0.42)
    mat_hub = make_mat("WheelHubDark", (0.12, 0.13, 0.15), metallic=0.86, roughness=0.30)
    mat_alu = make_mat("WheelAlu", (0.76, 0.79, 0.83), metallic=0.94, roughness=0.22)
    mat_red = make_mat("BtnRed", (0.86, 0.12, 0.12), metallic=0.18, roughness=0.34, coat=0.4)
    mat_blue = make_mat("BtnBlue", (0.10, 0.44, 0.88), metallic=0.18, roughness=0.34, coat=0.4)
    mat_dash = make_mat("DashBody", (0.08, 0.09, 0.11), metallic=0.18, roughness=0.36, image=tex_carbon)
    mat_rubber = make_mat("DashRubber", (0.05, 0.055, 0.065), metallic=0.0, roughness=0.75)
    mat_screen = make_mat(
        "DashScreen",
        (0.06, 0.62, 0.92),
        metallic=0.0,
        roughness=0.12,
        coat=0.85,
        coat_roughness=0.06,
        emission=(0.12, 0.78, 1.0),
        emission_strength=1.8,
    )

    major_segs = 108
    minor_segs = 28
    rx = 0.165
    rz = 0.156
    tube_r = 0.0178

    def rim_point(theta):
        x = rx * math.cos(theta)
        z = rz * math.sin(theta)
        if z > 0.110:
            z = 0.110 + (z - 0.110) * 0.34
        elif z < -0.106:
            z = -0.106 + (z + 0.106) * 0.36
        y = -0.008 * (math.cos(theta) ** 2)
        return Vector((x, y, z))

    def tube_radius_at(theta):
        c = math.cos(theta)
        deg = math.degrees(theta % (2.0 * math.pi))
        bolster = 0.0032 * (c ** 4)
        thumb = 0.0028 * (math.exp(-((deg - 28.0) / 8.0) ** 2) + math.exp(-((deg - 152.0) / 8.0) ** 2))
        return tube_r + bolster + thumb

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
            pt = c + binorm * (math.cos(phi) * r * 0.94) + normal_y * (math.sin(phi) * r * 1.12)
            ring.append(pt)
        rings_rim.append(ring)

    def is_marker_seg(i):
        deg = math.degrees((2.0 * math.pi * i / major_segs) % (2.0 * math.pi))
        return (84.0 <= deg <= 96.0) or (26.0 <= deg <= 32.0) or (148.0 <= deg <= 154.0)

    for target_bm, want_stripe in ((bm_rim, False), (bm_yel, True)):
        for i in range(major_segs):
            if is_marker_seg(i) != want_stripe:
                continue
            ni = (i + 1) % major_segs
            v0 = [target_bm.verts.new(p) for p in rings_rim[i]]
            v1 = [target_bm.verts.new(p) for p in rings_rim[ni]]
            for j in range(minor_segs):
                nj = (j + 1) % minor_segs
                target_bm.faces.new((v0[j], v1[j], v1[nj], v0[nj]))

    bm_hub = bmesh.new()
    add_rounded_box(bm_hub, Vector((-0.092, 0.008, -0.022)), (0.128, 0.008, 0.032), 0.003, 3)
    add_rounded_box(bm_hub, Vector((0.092, 0.008, -0.022)), (0.128, 0.008, 0.032), 0.003, 3)
    add_tube_between(bm_hub, Vector((-0.032, 0.008, -0.030)), Vector((-0.044, 0.008, -0.116)), 0.013, 0.012, 16)
    add_tube_between(bm_hub, Vector((0.032, 0.008, -0.030)), Vector((0.044, 0.008, -0.116)), 0.013, 0.012, 16)
    add_rounded_box(bm_hub, Vector((0.0, 0.008, -0.068)), (0.068, 0.008, 0.022), 0.002, 2)
    add_tube_between(bm_hub, Vector((0.0, -0.002, -0.022)), Vector((0.0, 0.056, -0.022)), 0.040, 0.030, 36)

    bm_alu = bmesh.new()
    add_tube_between(bm_alu, Vector((0.0, -0.006, -0.022)), Vector((0.0, 0.003, -0.022)), 0.014, 0.014, 20)
    add_rounded_box(bm_alu, Vector((0.0, -0.008, 0.010)), (0.044, 0.006, 0.046), 0.002, 2)
    for lx in (-0.018, 0.0, 0.018):
        add_tube_between(bm_alu, Vector((lx, 0.002, -0.068)), Vector((lx, 0.014, -0.068)), 0.0055, 0.0055, 14)
    for bx in (-0.058, 0.058):
        for bz in (0.002, 0.064):
            add_tube_between(bm_alu, Vector((bx, -0.0355, bz)), Vector((bx, -0.0315, bz)), 0.003, 0.003, 12)

    bm_red = bmesh.new()
    bm_blue = bmesh.new()
    for k in range(6):
        a = k * math.pi / 3.0
        bx, bz = 0.028 * math.cos(a), -0.022 + 0.028 * math.sin(a)
        add_tube_between(bm_red, Vector((bx, -0.005, bz)), Vector((bx, 0.004, bz)), 0.0052, 0.0048, 16)
    add_tube_between(bm_red, Vector((-0.072, -0.002, -0.022)), Vector((-0.072, 0.010, -0.022)), 0.0068, 0.0068, 18)
    add_tube_between(bm_blue, Vector((0.072, -0.002, -0.022)), Vector((0.072, 0.010, -0.022)), 0.0068, 0.0068, 18)
    add_tube_between(bm_red, Vector((-0.056, -0.0385, 0.008)), Vector((-0.056, -0.030, 0.008)), 0.0052, 0.0052, 16)
    add_tube_between(bm_blue, Vector((0.056, -0.0385, 0.008)), Vector((0.056, -0.030, 0.008)), 0.0052, 0.0052, 16)

    bm_dash = bmesh.new()
    add_rounded_box(bm_dash, Vector((0.0, -0.019, 0.033)), (0.142, 0.024, 0.088), 0.006, 3)
    add_rounded_box(bm_dash, Vector((0.0, -0.036, 0.074)), (0.138, 0.014, 0.010), 0.003, 2)
    add_rounded_box(bm_dash, Vector((0.0, -0.0325, -0.004)), (0.138, 0.006, 0.011), 0.002, 2)
    add_rounded_box(bm_dash, Vector((-0.064, -0.0325, 0.033)), (0.013, 0.006, 0.080), 0.002, 2)
    add_rounded_box(bm_dash, Vector((0.064, -0.0325, 0.033)), (0.013, 0.006, 0.080), 0.002, 2)

    bm_rub = bmesh.new()
    for sx in (-0.068, 0.068):
        add_rounded_box(bm_rub, Vector((sx, -0.019, 0.033)), (0.009, 0.026, 0.068), 0.003, 2)
    cable_pts = [
        Vector((0.032, -0.006, 0.002)),
        Vector((0.042, 0.022, -0.018)),
        Vector((0.030, 0.038, -0.034)),
        Vector((0.012, 0.052, -0.038)),
    ]
    for i in range(len(cable_pts) - 1):
        add_tube_between(bm_rub, cable_pts[i], cable_pts[i + 1], 0.0032, 0.0032, 12)

    bm_scr = bmesh.new()
    uv_scr = get_uv_layer(bm_scr)
    v0 = bm_scr.verts.new(Vector((-0.056, -0.0335, 0.002)))
    v1 = bm_scr.verts.new(Vector((0.056, -0.0335, 0.002)))
    v2 = bm_scr.verts.new(Vector((0.056, -0.0335, 0.064)))
    v3 = bm_scr.verts.new(Vector((-0.056, -0.0335, 0.064)))
    f_scr = bm_scr.faces.new((v0, v1, v2, v3))
    f_scr.loops[0][uv_scr].uv = (0.0, 0.0)
    f_scr.loops[1][uv_scr].uv = (1.0, 0.0)
    f_scr.loops[2][uv_scr].uv = (1.0, 1.0)
    f_scr.loops[3][uv_scr].uv = (0.0, 1.0)

    objs = [
        finalize_object("RimGrip", bm_rim, mat_grip, smooth=True, edge_split_deg=65.0, auto_uv_scale=6.0),
        finalize_object("RimStripe", bm_yel, mat_stripe, smooth=True, edge_split_deg=65.0, auto_uv_scale=6.0),
        finalize_object("WheelHubDark", bm_hub, mat_hub, smooth=True, edge_split_deg=42.0, auto_uv_scale=5.0),
        finalize_object("WheelAlu", bm_alu, mat_alu, smooth=True, edge_split_deg=38.0, auto_uv_scale=5.0),
        finalize_object("BtnRed", bm_red, mat_red, smooth=True, edge_split_deg=45.0, auto_uv_scale=6.0),
        finalize_object("BtnBlue", bm_blue, mat_blue, smooth=True, edge_split_deg=45.0, auto_uv_scale=6.0),
        finalize_object("DashBody", bm_dash, mat_dash, smooth=True, edge_split_deg=42.0, auto_uv_scale=10.0),
        finalize_object("DashRubber", bm_rub, mat_rubber, smooth=True, edge_split_deg=50.0, auto_uv_scale=8.0),
        finalize_object("DashScreen", bm_scr, mat_screen, smooth=False, edge_split_deg=0.0, recalc_normals=False),
    ]
    joined = join_objects(objs, "SteeringWheel")
    export_selected_glb("steering_wheel.glb", [joined])


def build_steering_column():
    clear_scene()
    mat_steel = make_mat("SteelCol", (0.72, 0.75, 0.80), metallic=0.92, roughness=0.22)
    mat_dark = make_mat("ColAnodized", (0.14, 0.15, 0.18), metallic=0.72, roughness=0.36)
    mat_brass = make_mat("ColBrass", (0.78, 0.62, 0.24), metallic=0.88, roughness=0.28)

    bm_st = bmesh.new()
    bm_dk = bmesh.new()
    bm_br = bmesh.new()

    add_tube_between(bm_st, Vector((0.0, 0.010, 0.0)), Vector((0.0, 0.482, 0.0)), 0.0115, 0.0115, 28)
    add_tube_between(bm_dk, Vector((0.0, 0.028, 0.0)), Vector((0.0, 0.095, 0.0)), 0.017, 0.016, 24)
    add_tube_between(bm_dk, Vector((0.0, 0.215, 0.0)), Vector((0.0, 0.265, 0.0)), 0.0185, 0.0185, 24)
    add_tube_between(bm_st, Vector((0.0, 0.455, 0.0)), Vector((0.0, 0.492, 0.0)), 0.016, 0.014, 24)
    add_rounded_box(bm_st, Vector((0.0, 0.455, -0.024)), (0.074, 0.014, 0.048), 0.003, 3)
    add_tube_between(bm_br, Vector((-0.030, 0.455, -0.052)), Vector((-0.030, 0.455, -0.032)), 0.0072, 0.0072, 16)
    add_tube_between(bm_br, Vector((0.030, 0.455, -0.052)), Vector((0.030, 0.455, -0.032)), 0.0072, 0.0072, 16)
    add_tube_between(bm_dk, Vector((-0.030, 0.455, -0.058)), Vector((-0.030, 0.455, -0.026)), 0.0044, 0.0044, 12)
    add_tube_between(bm_dk, Vector((0.030, 0.455, -0.058)), Vector((0.030, 0.455, -0.026)), 0.0044, 0.0044, 12)

    objs = [
        finalize_object("ColSteel", bm_st, mat_steel, smooth=True, edge_split_deg=40.0, auto_uv_scale=4.0),
        finalize_object("ColDark", bm_dk, mat_dark, smooth=True, edge_split_deg=40.0, auto_uv_scale=4.0),
        finalize_object("ColBrass", bm_br, mat_brass, smooth=True, edge_split_deg=40.0, auto_uv_scale=4.0),
    ]
    joined = join_objects(objs, "SteeringColumn")
    export_selected_glb("steering_column.glb", [joined])


def build_tie_rod():
    clear_scene()
    mat_alu = make_mat("RodAlu", (0.78, 0.81, 0.85), metallic=0.95, roughness=0.20)
    mat_dark = make_mat("RodJamNut", (0.16, 0.17, 0.20), metallic=0.78, roughness=0.32)
    mat_red = make_mat("RodCollar", (0.86, 0.14, 0.14), metallic=0.35, roughness=0.30)

    half_l = 0.195
    bm_alu = bmesh.new()
    bm_dk = bmesh.new()
    bm_rd = bmesh.new()

    add_tube_between(bm_alu, Vector((0.0, -half_l + 0.024, 0.0)), Vector((0.0, half_l - 0.024, 0.0)), 0.0068, 0.0068, 12)
    add_tube_between(bm_rd, Vector((0.0, -0.045, 0.0)), Vector((0.0, 0.045, 0.0)), 0.0080, 0.0080, 18)
    for s in (-1.0, 1.0):
        add_tube_between(bm_dk, Vector((0.0, s * (half_l - 0.032), 0.0)), Vector((0.0, s * (half_l - 0.020), 0.0)), 0.0092, 0.0092, 12)
        add_tube_between(bm_alu, Vector((0.0, s * (half_l - 0.020), 0.0)), Vector((0.0, s * (half_l - 0.006), 0.0)), 0.0052, 0.0052, 16)
        add_tube_between(bm_alu, Vector((0.0, s * half_l, -0.006)), Vector((0.0, s * half_l, 0.006)), 0.011, 0.011, 20)
        add_tube_between(bm_dk, Vector((0.0, s * half_l, -0.009)), Vector((0.0, s * half_l, 0.009)), 0.005, 0.005, 12)

    objs = [
        finalize_object("RodAlu", bm_alu, mat_alu, smooth=True, edge_split_deg=35.0, auto_uv_scale=6.0),
        finalize_object("RodNut", bm_dk, mat_dark, smooth=True, edge_split_deg=35.0, auto_uv_scale=6.0),
        finalize_object("RodAccent", bm_rd, mat_red, smooth=True, edge_split_deg=42.0, auto_uv_scale=6.0),
    ]
    joined = join_objects(objs, "TieRod")
    export_selected_glb("tie_rod.glb", [joined])


def build_steering_knuckle(side_sign, filename):
    clear_scene()
    mat_steel = make_mat("KnuckleSteel", (0.72, 0.75, 0.80), metallic=0.90, roughness=0.25)
    mat_dark = make_mat("KnuckleDark", (0.14, 0.15, 0.18), metallic=0.72, roughness=0.35)
    mat_brass = make_mat("KnuckleBrass", (0.78, 0.62, 0.24), metallic=0.88, roughness=0.28)

    inboard = -side_sign * 0.068
    bm_st = bmesh.new()
    bm_dk = bmesh.new()
    bm_br = bmesh.new()

    add_tube_between(bm_st, Vector((inboard, 0.0, 0.0)), Vector((side_sign * 0.032, 0.0, 0.0)), 0.013, 0.012, 22)
    add_tube_between(bm_st, Vector((inboard, 0.0, -0.044)), Vector((inboard, 0.0, 0.044)), 0.016, 0.016, 22)
    add_tube_between(bm_dk, Vector((inboard, 0.0, -0.056)), Vector((inboard, 0.0, 0.056)), 0.0085, 0.0085, 12)
    p_kp = Vector((inboard, 0.0, 0.014))
    p_bj = Vector((-side_sign * 0.070, -0.085, 0.017))
    add_tube_between(bm_st, p_kp, p_bj, 0.010, 0.0085, 16)
    add_tube_between(bm_br, p_bj + Vector((0.0, 0.0, -0.012)), p_bj + Vector((0.0, 0.0, 0.012)), 0.007, 0.007, 16)
    add_rounded_box(bm_dk, Vector((inboard + side_sign * 0.014, 0.0, -0.004)), (0.028, 0.028, 0.042), 0.004, 2)

    objs = [
        finalize_object("KnuckleSteel", bm_st, mat_steel, smooth=True, edge_split_deg=38.0, auto_uv_scale=5.0),
        finalize_object("KnuckleDark", bm_dk, mat_dark, smooth=True, edge_split_deg=38.0, auto_uv_scale=5.0),
        finalize_object("KnuckleBrass", bm_br, mat_brass, smooth=True, edge_split_deg=42.0, auto_uv_scale=5.0),
    ]
    joined = join_objects(objs, "SteeringKnuckle")
    export_selected_glb(filename, [joined])


def build_kart_wheel_generic(filename, obj_name, radius, half_width, is_rear=False):
    clear_scene()
    tex_tire = make_slick_tire_texture("TexSlickTire_" + ("R" if is_rear else "F"))
    mat_tire = make_mat("SlickRubber", (0.12, 0.12, 0.13), metallic=0.0, roughness=0.58, image=tex_tire)
    mat_rim = make_mat("MagRim", (0.15, 0.16, 0.19), metallic=0.84, roughness=0.28)
    mat_lip = make_mat("RimLip", (0.82, 0.84, 0.88), metallic=0.95, roughness=0.18)
    mat_brass = make_mat("ValveBrass", (0.84, 0.68, 0.24), metallic=0.90, roughness=0.24)

    segs = 72
    rim_r = radius * 0.54
    hw = half_width
    tire_profile = [
        (-hw * 0.92, rim_r), (-hw * 0.99, radius * 0.72), (-hw * 1.00, radius * 0.87),
        (-hw * 0.94, radius * 0.96), (-hw * 0.78, radius * 0.995), (-hw * 0.35, radius * 1.00),
        (hw * 0.35, radius * 1.00), (hw * 0.78, radius * 0.995), (hw * 0.94, radius * 0.96),
        (hw * 1.00, radius * 0.87), (hw * 0.99, radius * 0.72), (hw * 0.92, rim_r),
        (hw * 0.76, rim_r * 0.94), (-hw * 0.76, rim_r * 0.94),
    ]

    bm_tire = bmesh.new()
    add_lathe_profile(bm_tire, tire_profile, segs, axis="X", assign_tire_uv=True, symmetric_tire_uv=True)

    bm_lip = bmesh.new()
    lip_profile = [
        (-hw * 0.89, rim_r * 0.94), (-hw * 0.94, rim_r * 1.03),
        (-hw * 0.84, rim_r * 1.055), (-hw * 0.74, rim_r * 0.93),
    ]
    add_lathe_profile(bm_lip, lip_profile, segs, axis="X", assign_tire_uv=True, symmetric_tire_uv=False)
    add_lathe_profile(bm_lip, [(-x, r) for (x, r) in reversed(lip_profile)], segs, axis="X", assign_tire_uv=True, symmetric_tire_uv=False)

    bm_rim = bmesh.new()
    hub_w = hw * 0.52
    add_tube_between(bm_rim, Vector((-hub_w, 0.0, 0.0)), Vector((hub_w, 0.0, 0.0)), rim_r * 0.36, rim_r * 0.36, 32)
    for k in range(5):
        a = 2.0 * math.pi * k / 5.0
        for s_off in (-0.16, 0.16):
            ay = math.cos(a + s_off * 0.5)
            az = math.sin(a + s_off * 0.5)
            by = math.cos(a + s_off)
            bz = math.sin(a + s_off)
            add_tube_between(
                bm_rim,
                Vector((-hw * 0.24, ay * rim_r * 0.30, az * rim_r * 0.30)),
                Vector((-hw * 0.58 if is_rear else -hw * 0.42, by * rim_r * 0.94, bz * rim_r * 0.94)),
                0.0085, 0.0072, 14,
            )
            add_tube_between(
                bm_rim,
                Vector((hw * 0.24, ay * rim_r * 0.30, az * rim_r * 0.30)),
                Vector((hw * 0.58 if is_rear else hw * 0.42, by * rim_r * 0.94, bz * rim_r * 0.94)),
                0.0085, 0.0072, 14,
            )

    for sx in (-1.0, 1.0):
        add_tube_between(
            bm_lip,
            Vector((sx * hub_w * 0.85, 0.0, 0.0)),
            Vector((sx * (hub_w + 0.018), 0.0, 0.0)),
            0.0155, 0.0145, 12,
        )
        for k in range(5):
            a = 2.0 * math.pi * k / 5.0 + 0.314
            ly = math.cos(a) * rim_r * 0.44
            lz = math.sin(a) * rim_r * 0.44
            add_tube_between(
                bm_lip,
                Vector((sx * hub_w * 0.72, ly, lz)),
                Vector((sx * (hub_w + 0.008), ly, lz)),
                0.006, 0.006, 10,
            )
        add_rounded_box(bm_lip, Vector((sx * hw * 0.74, rim_r * 0.93, 0.0)), (0.012, 0.010, 0.036), 0.002, 2)

    bm_val = bmesh.new()
    for sx in (-1.0, 1.0):
        add_tube_between(
            bm_val,
            Vector((sx * hw * 0.65, 0.0, rim_r * 0.92)),
            Vector((sx * hw * 0.62, 0.0, rim_r * 0.68)),
            0.0042, 0.0036, 12,
        )

    objs = [
        finalize_object("Tire", bm_tire, mat_tire, smooth=True, edge_split_deg=55.0),
        finalize_object("Rim", bm_rim, mat_rim, smooth=True, edge_split_deg=42.0, auto_uv_scale=5.0),
        finalize_object("Lip", bm_lip, mat_lip, smooth=True, edge_split_deg=40.0, auto_uv_scale=5.0),
        finalize_object("Valve", bm_val, mat_brass, smooth=True, edge_split_deg=45.0, auto_uv_scale=6.0),
    ]
    joined = join_objects(objs, obj_name)
    export_selected_glb(filename, [joined])


def build_kart_chassis():
    clear_scene()
    tex_carbon = make_carbon_texture("TexCarbonChassis")
    mat_bumper = make_mat("BumperBlack", (0.055, 0.058, 0.064), metallic=0.04, roughness=0.52)
    mat_red = make_mat("KartRed", (0.84, 0.10, 0.11), metallic=0.22, roughness=0.24, coat=0.88, coat_roughness=0.10)
    mat_white = make_mat("PlateWhite", (0.94, 0.95, 0.97), metallic=0.04, roughness=0.28, coat=0.72, coat_roughness=0.14)
    mat_frame = make_mat("KartFrame", (0.10, 0.11, 0.13), metallic=0.68, roughness=0.38)
    mat_floor = make_mat("FloorRibbed", (0.075, 0.080, 0.090), metallic=0.18, roughness=0.56, image=tex_carbon)
    mat_steel = make_mat("SteelCol", (0.74, 0.77, 0.82), metallic=0.92, roughness=0.22)
    mat_green = make_mat("CapGreen", (0.10, 0.68, 0.34), metallic=0.06, roughness=0.36, coat=0.5)
    mat_seat = make_mat("SeatBlack", (0.05, 0.052, 0.060), metallic=0.02, roughness=0.40, coat=0.35)
    mat_eng = make_mat("EngineAlu", (0.58, 0.61, 0.65), metallic=0.86, roughness=0.34)

    bm_bmp = bmesh.new()
    bm_red = bmesh.new()
    bm_wht = bmesh.new()
    bm_frm = bmesh.new()
    bm_flr = bmesh.new()
    bm_stl = bmesh.new()
    bm_grn = bmesh.new()
    bm_seat = bmesh.new()
    bm_eng = bmesh.new()

    bumper_poly = [
        (0.0, 1.00), (0.20, 0.995), (0.38, 0.970), (0.55, 0.915), (0.645, 0.785),
        (0.645, 0.560), (0.605, 0.440), (0.625, 0.250), (0.645, -0.180),
        (0.660, -0.460), (0.625, -0.685), (0.460, -0.765), (0.0, -0.785),
        (-0.460, -0.765), (-0.625, -0.685), (-0.660, -0.460), (-0.645, -0.180),
        (-0.625, 0.250), (-0.605, 0.440), (-0.645, 0.560), (-0.645, 0.785),
        (-0.55, 0.915), (-0.38, 0.970), (-0.20, 0.995),
    ]
    add_swept_band(bm_bmp, bumper_poly, 0.055, 0.225, 0.088, closed=True)
    for sx in (-0.38, -0.18, 0.18, 0.38):
        add_rounded_box(bm_bmp, Vector((sx, 0.92, 0.145)), (0.048, 0.12, 0.09), 0.008, 2)
    add_rounded_box(bm_bmp, Vector((0.0, 0.935, 0.15)), (0.76, 0.08, 0.12), 0.014, 3)

    add_rounded_box(bm_flr, Vector((0.0, 0.26, 0.068)), (0.74, 1.32, 0.028), 0.008, 3)
    add_rounded_box(bm_flr, Vector((0.0, 0.85, 0.125)), (0.52, 0.028, 0.12), 0.006, 2)
    for rx in (-0.24, -0.12, 0.0, 0.12, 0.24):
        add_rounded_box(bm_bmp, Vector((rx, 0.56, 0.086)), (0.022, 0.56, 0.008), 0.002, 2)

    for sx in (-1.0, 1.0):
        add_tube_between(bm_frm, Vector((sx * 0.31, -0.42, 0.11)), Vector((sx * 0.26, 0.82, 0.11)), 0.018, 0.018, 16)
        add_tube_between(bm_frm, Vector((sx * 0.31, -0.42, 0.11)), Vector((sx * 0.54, -0.42, 0.11)), 0.016, 0.016, 16)
        add_tube_between(bm_frm, Vector((sx * 0.26, 0.70, 0.11)), Vector((sx * 0.42, 0.70, 0.135)), 0.018, 0.018, 16)
        add_rounded_box(bm_stl, Vector((sx * 0.422, 0.70, 0.184)), (0.042, 0.036, 0.010), 0.002, 2)
        add_rounded_box(bm_stl, Vector((sx * 0.422, 0.70, 0.086)), (0.042, 0.036, 0.010), 0.002, 2)
        # Передние болты поворотного кулака (C-bracket)
        add_tube_between(bm_stl, Vector((sx * 0.422, 0.70, 0.080)), Vector((sx * 0.422, 0.70, 0.194)), 0.008, 0.008, 12)

    add_tube_between(bm_frm, Vector((-0.26, 0.65, 0.12)), Vector((0.0, 0.65, 0.162)), 0.014, 0.014, 16)
    add_tube_between(bm_frm, Vector((0.26, 0.65, 0.12)), Vector((0.0, 0.65, 0.162)), 0.014, 0.014, 16)
    add_tube_between(bm_stl, Vector((0.0, 0.635, 0.155)), Vector((0.0, 0.665, 0.185)), 0.025, 0.025, 20)
    add_tube_between(bm_frm, Vector((-0.18, 0.46, 0.10)), Vector((-0.03, 0.45, 0.36)), 0.010, 0.010, 14)
    add_tube_between(bm_frm, Vector((0.18, 0.46, 0.10)), Vector((0.03, 0.45, 0.36)), 0.010, 0.010, 14)
    add_tube_between(bm_stl, Vector((-0.04, 0.45, 0.36)), Vector((0.04, 0.45, 0.36)), 0.012, 0.012, 16)

    nose_rot = Matrix.Rotation(math.radians(-18.0), 4, "X")
    add_rounded_box(bm_red, Vector((0.0, 0.90, 0.255)), (0.52, 0.22, 0.078), 0.024, 4, nose_rot)
    add_rounded_box(bm_red, Vector((0.0, 0.80, 0.295)), (0.34, 0.16, 0.068), 0.022, 3, nose_rot)
    add_rounded_box(bm_wht, Vector((0.0, 0.87, 0.298)), (0.28, 0.14, 0.012), 0.004, 2, nose_rot)
    for bx in (-0.11, 0.11):
        add_tube_between(bm_stl, Vector((bx, 0.86, 0.302)), Vector((bx, 0.86, 0.312)), 0.0055, 0.0055, 10)
    for sx in (-1.0, 1.0):
        rot_f = Matrix.Rotation(math.radians(-sx * 24.0), 4, "Z") @ Matrix.Rotation(math.radians(-14.0), 4, "X")
        add_rounded_box(bm_red, Vector((sx * 0.38, 0.895, 0.242)), (0.32, 0.14, 0.056), 0.018, 3, rot_f)
        add_rounded_box(bm_red, Vector((sx * 0.495, 0.02, 0.225)), (0.22, 0.86, 0.145), 0.036, 4)
        add_rounded_box(bm_wht, Vector((sx * 0.545, 0.10, 0.292)), (0.10, 0.36, 0.016), 0.005, 2)
        add_rounded_box(bm_red, Vector((sx * 0.50, -0.44, 0.295)), (0.24, 0.42, 0.088), 0.026, 3)
        # Жабры / вентиляционные рёбра боковых понтонов
        for k in range(4):
            ry = -0.14 + k * 0.085
            add_rounded_box(bm_bmp, Vector((sx * 0.555, ry, 0.245)), (0.04, 0.028, 0.055), 0.004, 2)

    add_rounded_box(bm_bmp, Vector((0.325, 0.05, 0.185)), (0.17, 0.58, 0.15), 0.026, 3)
    for k in range(6):
        ry = -0.14 + k * 0.055
        add_rounded_box(bm_flr, Vector((0.325, ry, 0.260)), (0.115, 0.022, 0.014), 0.003, 2)
    add_tube_between(bm_stl, Vector((0.325, 0.24, 0.256)), Vector((0.325, 0.24, 0.278)), 0.034, 0.032, 24)
    add_tube_between(bm_grn, Vector((0.325, 0.24, 0.274)), Vector((0.325, 0.24, 0.288)), 0.026, 0.025, 22)
    add_tube_between(bm_red, Vector((0.38, 0.30, 0.238)), Vector((0.38, 0.30, 0.250)), 0.026, 0.026, 20)

    add_rounded_box(bm_seat, Vector((0.0, -0.02, 0.12)), (0.36, 0.36, 0.036), 0.012, 3)
    add_rounded_box(bm_seat, Vector((0.0, -0.20, 0.31)), (0.38, 0.048, 0.36), 0.016, 3, Matrix.Rotation(math.radians(-18.0), 4, "X"))
    for sx in (-1.0, 1.0):
        add_rounded_box(bm_seat, Vector((sx * 0.195, -0.05, 0.22)), (0.042, 0.30, 0.18), 0.014, 3)
        add_tube_between(bm_stl, Vector((sx * 0.20, -0.14, 0.14)), Vector((sx * 0.28, -0.22, 0.12)), 0.008, 0.008, 12)
        add_tube_between(bm_stl, Vector((sx * 0.16, -0.22, 0.44)), Vector((sx * 0.22, -0.44, 0.20)), 0.008, 0.008, 12)

    add_tube_between(bm_stl, Vector((-0.53, -0.36, 0.145)), Vector((0.53, -0.36, 0.145)), 0.020, 0.020, 24)
    add_tube_between(bm_stl, Vector((-0.14, -0.36, 0.145)), Vector((-0.125, -0.36, 0.145)), 0.092, 0.092, 32)
    add_rounded_box(bm_red, Vector((-0.132, -0.27, 0.17)), (0.046, 0.072, 0.064), 0.008, 2)
    add_tube_between(bm_frm, Vector((0.18, -0.36, 0.145)), Vector((0.195, -0.36, 0.145)), 0.088, 0.088, 28)
    add_rounded_box(bm_eng, Vector((0.28, -0.28, 0.26)), (0.28, 0.28, 0.24), 0.024, 3)
    add_rounded_box(bm_bmp, Vector((0.28, -0.30, 0.34)), (0.24, 0.22, 0.14), 0.020, 3)
    add_tube_between(bm_stl, Vector((0.26, -0.40, 0.28)), Vector((0.22, -0.56, 0.26)), 0.020, 0.020, 16)
    add_tube_between(bm_frm, Vector((0.10, -0.58, 0.25)), Vector((0.36, -0.58, 0.25)), 0.056, 0.056, 24)
    add_rounded_box(bm_wht, Vector((0.0, -0.68, 0.32)), (0.28, 0.022, 0.18), 0.006, 2)

    objs = [
        finalize_object("BumperBlack", bm_bmp, mat_bumper, smooth=True, edge_split_deg=44.0, auto_uv_scale=2.5),
        finalize_object("KartRed", bm_red, mat_red, smooth=True, edge_split_deg=50.0, auto_uv_scale=2.5),
        finalize_object("PlateWhite", bm_wht, mat_white, smooth=True, edge_split_deg=45.0, auto_uv_scale=3.0),
        finalize_object("KartFrame", bm_frm, mat_frame, smooth=True, edge_split_deg=40.0, auto_uv_scale=3.0),
        finalize_object("FloorPan", bm_flr, mat_floor, smooth=True, edge_split_deg=42.0, auto_uv_scale=6.0),
        finalize_object("SteelParts", bm_stl, mat_steel, smooth=True, edge_split_deg=38.0, auto_uv_scale=4.0),
        finalize_object("CapGreen", bm_grn, mat_green, smooth=True, edge_split_deg=45.0, auto_uv_scale=5.0),
        finalize_object("SeatBlack", bm_seat, mat_seat, smooth=True, edge_split_deg=50.0, auto_uv_scale=3.0),
        finalize_object("EngineAlu", bm_eng, mat_eng, smooth=True, edge_split_deg=42.0, auto_uv_scale=4.0),
    ]
    joined = join_objects(objs, "KartChassis")
    export_selected_glb("kart_chassis.glb", [joined])


def build_pedal(filename, is_gas=True):
    clear_scene()
    mat_alu = make_mat("PedalAlu", (0.76, 0.79, 0.83), metallic=0.92, roughness=0.24)
    mat_rub = make_mat("PedalGrip", (0.06, 0.062, 0.070), metallic=0.0, roughness=0.80)
    mat_dark = make_mat("PedalMount", (0.14, 0.15, 0.18), metallic=0.72, roughness=0.38)

    bm_alu = bmesh.new()
    bm_rub = bmesh.new()
    bm_dk = bmesh.new()

    pw = 0.064 if is_gas else 0.082
    ph = 0.205 if is_gas else 0.175
    add_tube_between(bm_dk, Vector((-pw * 0.52, 0.0, 0.0)), Vector((pw * 0.52, 0.0, 0.0)), 0.011, 0.011, 18)
    add_rounded_box(bm_alu, Vector((0.0, 0.0, ph * 0.5)), (pw, 0.010, ph), 0.003, 3)
    add_rounded_box(bm_alu, Vector((0.0, -0.012, 0.018)), (pw * 1.05, 0.022, 0.014), 0.002, 2)
    add_rounded_box(bm_dk, Vector((0.0, 0.022, ph * 0.42)), (0.014, 0.036, 0.022), 0.002, 2)
    add_tube_between(bm_alu, Vector((0.0, 0.036, ph * 0.42)), Vector((0.0, 0.082, ph * 0.36)), 0.0035, 0.0035, 12)
    n_ribs = 4 if is_gas else 3
    for i in range(n_ribs):
        rz = 0.048 + i * ((ph - 0.072) / max(1, n_ribs - 1))
        add_rounded_box(bm_rub, Vector((0.0, -0.0065, rz)), (pw * 0.78, 0.005, 0.018), 0.002, 2)

    objs = [
        finalize_object("PedalAlu", bm_alu, mat_alu, smooth=True, edge_split_deg=38.0, auto_uv_scale=6.0),
        finalize_object("PedalGrip", bm_rub, mat_rub, smooth=True, edge_split_deg=45.0, auto_uv_scale=8.0),
        finalize_object("PedalMount", bm_dk, mat_dark, smooth=True, edge_split_deg=40.0, auto_uv_scale=6.0),
    ]
    joined = join_objects(objs, "KartPedal")
    export_selected_glb(filename, [joined])


def build_racing_glove(side_sign, filename):
    clear_scene()
    mat_leather = make_mat("GloveBlack", (0.058, 0.062, 0.070), metallic=0.04, roughness=0.56)
    mat_suede = make_mat("GloveSuede", (0.092, 0.094, 0.102), metallic=0.0, roughness=0.86)
    # Единый тёмно-угольный цвет с SuitCuffDark для бесшовного шарового шарнира запястья
    mat_cuff = make_mat("GloveCuffDark", (0.072, 0.076, 0.086), metallic=0.0, roughness=0.78)
    mat_strap = make_mat("WristStrapBlue", (0.12, 0.42, 0.68), metallic=0.05, roughness=0.45)
    mat_metal = make_mat("WatchSteel", (0.78, 0.80, 0.84), metallic=0.95, roughness=0.16)
    mat_dial = make_mat("WatchDial", (0.05, 0.07, 0.10), metallic=0.35, roughness=0.14, coat=0.9)

    s = side_sign
    wrist_center = Vector((s * 0.018, -0.082, -0.004))

    bm_lth = bmesh.new()
    bm_sde = bmesh.new()
    bm_cuf = bmesh.new()
    bm_str = bmesh.new()
    bm_mtl = bmesh.new()
    bm_dil = bmesh.new()

    # Ладонь и тыльная часть кисти
    add_rounded_box(bm_lth, Vector((s * 0.017, -0.036, 0.000)), (0.034, 0.064, 0.086), 0.012, 3)
    add_rounded_box(bm_sde, Vector((s * 0.003, -0.022, 0.000)), (0.014, 0.036, 0.072), 0.006, 3)
    add_rounded_box(bm_lth, Vector((s * 0.024, -0.008, 0.000)), (0.016, 0.020, 0.080), 0.006, 3)

    # Плавный анатомический переход от плоской ладони к запястью
    wrist_lth_secs = [
        _make_oval_ring(Vector((s * 0.0170, -0.048, -0.0010)), 0.0210, 0.0400, 32),
        _make_oval_ring(Vector((s * 0.0175, -0.058, -0.0020)), 0.0270, 0.0370, 32),
        _make_oval_ring(Vector((s * 0.0178, -0.066, -0.0028)), 0.0315, 0.0352, 32),
    ]
    add_lofted_tube(bm_lth, wrist_lth_secs, uv_scale_u=1.0, uv_scale_v=0.4, cap_start=True, cap_end=False)

    # Овальная манжета и шаровой шарнир точно в wrist_center (без плоского среза!)
    cuff_secs = [
        _make_oval_ring(Vector((s * 0.0178, -0.064, -0.0026)), 0.0324, 0.0355, 36),
        _make_oval_ring(Vector((s * 0.0180, -0.074, -0.0034)), 0.0334, 0.0342, 36),
        _make_oval_ring(wrist_center, 0.0336, 0.0336, 36),
    ]
    add_lofted_tube(bm_cuf, cuff_secs, uv_scale_u=1.0, uv_scale_v=0.4, cap_start=True, cap_end=False)
    add_sphere(bm_cuf, wrist_center, 0.0336, (1.0, 1.0, 1.0), 36, 24)

    # Овальный ремешок запястья смещён ближе к кисти, чтобы не пересекать шарнир
    strap_secs = [
        _make_oval_ring(Vector((s * 0.0174, -0.055, -0.0018)), 0.0285, 0.0388, 32),
        _make_oval_ring(Vector((s * 0.0176, -0.062, -0.0024)), 0.0312, 0.0372, 32),
    ]
    add_lofted_tube(bm_str, strap_secs, uv_scale_u=1.0, uv_scale_v=0.2, cap_start=True, cap_end=True)

    # Часы на левой руке, смещены дистальнее шарнира запястья
    if side_sign < 0.0:
        band_secs = [
            _make_oval_ring(Vector((-0.0176, -0.059, -0.0022)), 0.0326, 0.0380, 32),
            _make_oval_ring(Vector((-0.0179, -0.072, -0.0033)), 0.0346, 0.0365, 32),
        ]
        add_lofted_tube(bm_mtl, band_secs, uv_scale_u=1.0, uv_scale_v=0.2, cap_start=True, cap_end=True)
        add_tube_between(bm_mtl, Vector((-0.022, -0.0655, 0.028)), Vector((-0.022, -0.0655, 0.040)), 0.0175, 0.0170, 28)
        add_tube_between(bm_dil, Vector((-0.022, -0.0655, 0.0385)), Vector((-0.022, -0.0655, 0.0408)), 0.0142, 0.0142, 28)

    finger_zs = [0.030, 0.010, -0.010, -0.029]
    finger_rads = [0.0098, 0.0102, 0.0095, 0.0083]
    for fz, fr in zip(finger_zs, finger_rads):
        p_knuckle = Vector((s * 0.020, -0.006, fz))
        p_front = Vector((s * 0.008, 0.026, fz))
        p_curl = Vector((-s * 0.020, 0.019, fz - 0.001))
        p_tip = Vector((-s * 0.026, 0.003, fz - 0.002))
        add_sphere(bm_lth, p_knuckle, fr * 1.02, (1.0, 1.0, 1.0), 16, 12)
        add_tube_between(bm_lth, p_knuckle, p_front, fr, fr * 0.94, 18, cap=False)
        add_sphere(bm_sde, p_front, fr * 0.94, (1.0, 1.0, 1.0), 16, 12)
        add_tube_between(bm_sde, p_front, p_curl, fr * 0.92, fr * 0.86, 18, cap=False)
        add_sphere(bm_sde, p_curl, fr * 0.87, (1.0, 1.0, 1.0), 16, 12)
        add_tube_between(bm_sde, p_curl, p_tip, fr * 0.85, fr * 0.74, 16, cap=False)
        add_sphere(bm_sde, p_tip, fr * 0.74, (1.0, 1.0, 1.0), 14, 10)

    t0 = Vector((s * 0.002, -0.028, 0.034))
    t1 = Vector((-s * 0.019, -0.008, 0.038))
    t2 = Vector((-s * 0.028, 0.012, 0.022))
    add_sphere(bm_lth, t0, 0.0122, (1.0, 1.0, 1.0), 16, 12)
    add_tube_between(bm_lth, t0, t1, 0.0122, 0.0112, 18, cap=False)
    add_sphere(bm_sde, t1, 0.0110, (1.0, 1.0, 1.0), 16, 12)
    add_tube_between(bm_sde, t1, t2, 0.0108, 0.0092, 16, cap=False)
    add_sphere(bm_sde, t2, 0.0092, (1.0, 1.0, 1.0), 14, 10)

    objs = [
        finalize_object("GloveBlack", bm_lth, mat_leather, smooth=True, edge_split_deg=55.0, auto_uv_scale=6.0),
        finalize_object("GloveSuede", bm_sde, mat_suede, smooth=True, edge_split_deg=55.0, auto_uv_scale=6.0),
        finalize_object("GloveCuffDark", bm_cuf, mat_cuff, smooth=True, edge_split_deg=60.0, auto_uv_scale=6.0),
        finalize_object("WristStrapBlue", bm_str, mat_strap, smooth=True, edge_split_deg=55.0, auto_uv_scale=6.0),
    ]
    if side_sign < 0.0:
        objs.append(finalize_object("WatchSteel", bm_mtl, mat_metal, smooth=True, edge_split_deg=35.0, auto_uv_scale=6.0))
        objs.append(finalize_object("WatchDial", bm_dil, mat_dial, smooth=True, edge_split_deg=35.0, auto_uv_scale=6.0))
    joined = join_objects(objs, "RacingGlove")
    export_selected_glb(filename, [joined])


def build_anatomical_limb(
    filename,
    obj_name,
    length,
    radii_profile,
    tex_name,
    add_knee_pad=False,
    add_wrist_cuff=False,
    start_joint_r=0.0,
    end_joint_r=0.0,
):
    clear_scene()
    tex_suit = make_suit_grid_texture(tex_name)
    mat_suit = make_mat("SuitGrid", (0.14, 0.15, 0.17), metallic=0.0, roughness=0.78, image=tex_suit)
    mat_cuff = make_mat("SuitCuffDark", (0.072, 0.076, 0.086), metallic=0.0, roughness=0.78)

    bm_suit = bmesh.new()
    segs = 36
    sections = []
    for y_pos, rx, rz in radii_profile:
        fold = 1.0 + 0.020 * math.sin(y_pos * 34.0)
        sec = []
        for j in range(segs):
            a = 2.0 * math.pi * j / segs
            sec.append(Vector((math.cos(a) * rx * fold, y_pos, math.sin(a) * rz * fold)))
        sections.append(sec)
    add_lofted_tube(bm_suit, sections, uv_scale_u=1.0, uv_scale_v=length * 2.4, cap_start=False, cap_end=False)

    objs = [finalize_object(obj_name + "_Suit", bm_suit, mat_suit, smooth=True, edge_split_deg=60.0)]

    bm_c = bmesh.new()
    has_cuff_geom = False

    if start_joint_r > 0.0:
        add_sphere(bm_c, Vector((0.0, 0.0, 0.0)), start_joint_r, (1.0, 1.0, 1.0), 32, 20)
        has_cuff_geom = True
    if end_joint_r > 0.0:
        add_sphere(bm_c, Vector((0.0, length, 0.0)), end_joint_r, (1.0, 1.0, 1.0), 36, 24)
        has_cuff_geom = True

    if add_wrist_cuff:
        cuff_secs = [
            _make_oval_ring(Vector((0.0, length - 0.042, 0.0)), 0.0385, 0.0390, 36),
            _make_oval_ring(Vector((0.0, length - 0.022, 0.0)), 0.0360, 0.0364, 36),
            _make_oval_ring(Vector((0.0, length - 0.006, 0.0)), 0.0332, 0.0334, 36),
            _make_oval_ring(Vector((0.0, length, 0.0)), 0.0322, 0.0322, 36),
        ]
        add_lofted_tube(bm_c, cuff_secs, uv_scale_u=1.0, uv_scale_v=0.4, cap_start=True, cap_end=False)
        has_cuff_geom = True

    if has_cuff_geom:
        objs.append(finalize_object(obj_name + "_JointCuff", bm_c, mat_cuff, smooth=True, edge_split_deg=60.0, auto_uv_scale=5.0))
    else:
        bm_c.free()

    if add_knee_pad:
        mat_pad = make_mat("KneeArmor", (0.06, 0.065, 0.078), metallic=0.04, roughness=0.72)
        bm_pad = bmesh.new()
        add_sphere(bm_pad, Vector((0.0, 0.008, 0.036)), 0.056, (1.02, 1.32, 0.68), 24, 16)
        objs.append(finalize_object(obj_name + "_Pad", bm_pad, mat_pad, smooth=True, edge_split_deg=55.0, auto_uv_scale=4.0))

    joined = join_objects(objs, obj_name)
    export_selected_glb(filename, [joined])


def build_driver_limbs_and_torso():
    # Длины строго совпадают с константами в scripts/kart_controller.gd
    ua_prof = [
        (0.00, 0.056, 0.058), (0.04, 0.062, 0.064), (0.11, 0.057, 0.059),
        (0.18, 0.052, 0.054), (0.24, 0.048, 0.050), (0.27, 0.046, 0.047),
    ]
    build_anatomical_limb(
        "driver_upper_arm.glb", "DriverUpperArm", 0.27, ua_prof, "TexSuitUA",
        add_knee_pad=False, add_wrist_cuff=False, start_joint_r=0.057, end_joint_r=0.047,
    )

    fa_prof = [
        (0.00, 0.044, 0.045), (0.05, 0.049, 0.050), (0.12, 0.045, 0.046),
        (0.18, 0.040, 0.041), (0.215, 0.0365, 0.0375),
    ]
    build_anatomical_limb(
        "driver_forearm.glb", "DriverForearm", 0.25, fa_prof, "TexSuitFA",
        add_knee_pad=False, add_wrist_cuff=True, start_joint_r=0.044, end_joint_r=0.0322,
    )

    th_prof = [
        (0.00, 0.086, 0.082), (0.08, 0.092, 0.086), (0.18, 0.084, 0.080),
        (0.30, 0.072, 0.070), (0.39, 0.064, 0.064), (0.43, 0.060, 0.060),
    ]
    build_anatomical_limb(
        "driver_thigh.glb", "DriverThigh", 0.43, th_prof, "TexSuitTH",
        add_knee_pad=False, add_wrist_cuff=False, start_joint_r=0.085, end_joint_r=0.062,
    )

    sh_prof = [
        (0.00, 0.059, 0.059), (0.07, 0.064, 0.066), (0.17, 0.061, 0.063),
        (0.29, 0.052, 0.054), (0.37, 0.046, 0.048), (0.41, 0.043, 0.044),
    ]
    build_anatomical_limb(
        "driver_shin.glb", "DriverShin", 0.41, sh_prof, "TexSuitSH",
        add_knee_pad=True, add_wrist_cuff=False, start_joint_r=0.060, end_joint_r=0.043,
    )

    clear_scene()
    tex_suit = make_suit_grid_texture("TexSuitTorso")
    mat_suit = make_mat("SuitGrid", (0.14, 0.15, 0.17), metallic=0.0, roughness=0.78, image=tex_suit)
    mat_belt = make_mat("SuitBelt", (0.06, 0.42, 0.34), metallic=0.0, roughness=0.72)
    bm_t = bmesh.new()
    bm_b = bmesh.new()
    add_rounded_box(bm_t, Vector((0.0, -0.02, 0.21)), (0.31, 0.24, 0.15), 0.045, 4)
    add_rounded_box(bm_t, Vector((0.0, -0.10, 0.38)), (0.32, 0.18, 0.28), 0.045, 4, Matrix.Rotation(math.radians(-18.0), 4, "X"))
    # Плечи совмещены с kart_controller.gd (±0.225, 0.520, 0.115 в Godot)
    add_sphere(bm_t, Vector((-0.215, -0.115, 0.515)), 0.080, (1.08, 1.0, 0.88), 24, 16)
    add_sphere(bm_t, Vector((0.215, -0.115, 0.515)), 0.080, (1.08, 1.0, 0.88), 24, 16)
    add_rounded_box(bm_b, Vector((0.0, -0.04, 0.295)), (0.33, 0.21, 0.036), 0.010, 3)
    objs = [
        finalize_object("TorsoSuit", bm_t, mat_suit, smooth=True, edge_split_deg=60.0, auto_uv_scale=2.2),
        finalize_object("TorsoBelt", bm_b, mat_belt, smooth=True, edge_split_deg=55.0, auto_uv_scale=4.0),
    ]
    joined = join_objects(objs, "DriverTorso")
    export_selected_glb("driver_torso.glb", [joined])


def build_driver_foot(side_sign, filename):
    clear_scene()
    mat_upper = make_mat("ShoeWhite", (0.91, 0.90, 0.86), metallic=0.0, roughness=0.58)
    mat_sole = make_mat("ShoeSole", (0.82, 0.78, 0.66), metallic=0.0, roughness=0.72)
    mat_dark = make_mat("ShoeAccent", (0.14, 0.15, 0.18), metallic=0.0, roughness=0.68)

    bm_up = bmesh.new()
    bm_sl = bmesh.new()
    bm_dk = bmesh.new()
    s = side_sign

    add_rounded_box(bm_sl, Vector((0.0, 0.068, -0.063)), (0.092, 0.232, 0.025), 0.010, 3)
    add_rounded_box(bm_up, Vector((0.0, 0.062, -0.028)), (0.088, 0.214, 0.056), 0.020, 4)
    add_sphere(bm_up, Vector((0.0, 0.146, -0.036)), 0.044, (0.98, 1.24, 0.66), 24, 16)
    add_tube_between(bm_up, Vector((0.0, -0.004, -0.032)), Vector((0.0, -0.006, 0.028)), 0.044, 0.041, 24)
    add_sphere(bm_dk, Vector((0.0, -0.005, 0.020)), 0.0415, (1.0, 1.0, 1.0), 22, 16)
    add_rounded_box(bm_dk, Vector((0.0, -0.036, -0.024)), (0.078, 0.028, 0.064), 0.010, 3)
    add_rounded_box(bm_up, Vector((0.0, 0.036, 0.006)), (0.048, 0.056, 0.026), 0.008, 3, Matrix.Rotation(math.radians(-26.0), 4, "X"))
    for k in range(4):
        ly = 0.048 + k * 0.019
        lz = 0.006 - k * 0.007
        add_tube_between(bm_dk, Vector((-0.022, ly, lz)), Vector((0.022, ly + 0.006, lz - 0.001)), 0.0032, 0.0032, 12)
    add_rounded_box(bm_dk, Vector((s * 0.043, 0.055, -0.030)), (0.006, 0.095, 0.012), 0.002, 2)

    objs = [
        finalize_object("ShoeWhite", bm_up, mat_upper, smooth=True, edge_split_deg=55.0, auto_uv_scale=6.0),
        finalize_object("ShoeSole", bm_sl, mat_sole, smooth=True, edge_split_deg=48.0, auto_uv_scale=6.0),
        finalize_object("ShoeAccent", bm_dk, mat_dark, smooth=True, edge_split_deg=52.0, auto_uv_scale=6.0),
    ]
    joined = join_objects(objs, "DriverFoot")
    export_selected_glb(filename, [joined])


def build_opponent_kart():
    clear_scene()
    mat_bmp = make_mat("OppBumper", (0.055, 0.058, 0.065), metallic=0.04, roughness=0.52)
    mat_red = make_mat("OppRed", (0.82, 0.11, 0.13), metallic=0.22, roughness=0.26, coat=0.85, coat_roughness=0.12)
    mat_wht = make_mat("OppWhite", (0.95, 0.96, 0.97), metallic=0.04, roughness=0.30, coat=0.65)
    mat_tire = make_mat("OppTire", (0.065, 0.068, 0.075), metallic=0.0, roughness=0.66)
    mat_rim = make_mat("OppRim", (0.62, 0.65, 0.70), metallic=0.86, roughness=0.28)
    mat_suit = make_mat("OppSuit", (0.10, 0.14, 0.22), metallic=0.0, roughness=0.78)
    mat_helm = make_mat("OppHelmet", (0.92, 0.93, 0.96), metallic=0.15, roughness=0.18, coat=0.95, coat_roughness=0.06)
    mat_visor = make_mat("OppVisor", (0.04, 0.05, 0.08), metallic=0.72, roughness=0.10, coat=0.95)
    mat_accent = make_mat("OppStripe", (0.90, 0.14, 0.14), metallic=0.12, roughness=0.24, coat=0.8)

    bm_bmp = bmesh.new()
    bm_red = bmesh.new()
    bm_wht = bmesh.new()
    bm_tir = bmesh.new()
    bm_rim = bmesh.new()
    bm_sut = bmesh.new()
    bm_hlm = bmesh.new()
    bm_vis = bmesh.new()
    bm_acc = bmesh.new()

    bumper_poly = [
        (0.0, 0.98), (0.28, 0.96), (0.50, 0.92), (0.64, 0.76), (0.64, -0.68),
        (0.46, -0.77), (0.0, -0.78), (-0.46, -0.77), (-0.64, -0.68),
        (-0.64, 0.76), (-0.50, 0.92), (-0.28, 0.96),
    ]
    add_swept_band(bm_bmp, bumper_poly, 0.055, 0.23, 0.088, closed=True)
    add_rounded_box(bm_bmp, Vector((0.0, 0.10, 0.075)), (0.76, 1.48, 0.036), 0.008, 2)
    add_rounded_box(bm_red, Vector((0.0, 0.86, 0.25)), (0.58, 0.26, 0.095), 0.025, 3)
    add_rounded_box(bm_red, Vector((0.0, -0.50, 0.28)), (0.76, 0.42, 0.16), 0.028, 3)
    add_rounded_box(bm_wht, Vector((0.0, -0.72, 0.31)), (0.28, 0.024, 0.18), 0.006, 2)
    # Задняя ось, тормозной диск, звезда и выхлоп (видны в POV позади соперника)
    add_tube_between(bm_rim, Vector((-0.52, -0.36, 0.145)), Vector((0.52, -0.36, 0.145)), 0.018, 0.018, 20)
    add_tube_between(bm_rim, Vector((-0.14, -0.36, 0.145)), Vector((-0.125, -0.36, 0.145)), 0.092, 0.092, 28)
    add_tube_between(bm_bmp, Vector((0.18, -0.36, 0.145)), Vector((0.195, -0.36, 0.145)), 0.088, 0.088, 24)
    add_tube_between(bm_bmp, Vector((0.12, -0.58, 0.24)), Vector((0.36, -0.58, 0.24)), 0.052, 0.052, 20)

    for sx in (-1.0, 1.0):
        add_rounded_box(bm_red, Vector((sx * 0.48, 0.06, 0.22)), (0.24, 0.86, 0.15), 0.030, 4)
        add_rounded_box(bm_bmp, Vector((sx * 0.19, -0.02, 0.24)), (0.045, 0.30, 0.20), 0.012, 2)
        add_rounded_box(bm_wht, Vector((sx * 0.535, 0.06, 0.288)), (0.08, 0.34, 0.014), 0.004, 2)
        for k in range(3):
            add_rounded_box(bm_bmp, Vector((sx * 0.54, -0.10 + k * 0.09, 0.23)), (0.035, 0.026, 0.052), 0.004, 2)

    for sx in (-1.0, 1.0):
        for wy, rad, hw in ((0.70, 0.135, 0.065), (-0.36, 0.145, 0.095)):
            cx = sx * (0.49 if wy > 0 else 0.52)
            add_tube_between(bm_tir, Vector((cx - hw, wy, rad)), Vector((cx + hw, wy, rad)), rad, rad, 36)
            add_tube_between(bm_rim, Vector((cx - hw * 1.02, wy, rad)), Vector((cx + hw * 1.02, wy, rad)), rad * 0.52, rad * 0.52, 24)
            add_tube_between(bm_bmp, Vector((cx - hw * 1.04, wy, rad)), Vector((cx + hw * 1.04, wy, rad)), rad * 0.18, rad * 0.18, 16)

    # Кокпит, руль, подголовник и пилот с гладкими суставами
    add_tube_between(bm_bmp, Vector((0.0, 0.65, 0.17)), Vector((0.0, 0.31, 0.48)), 0.012, 0.012, 12)
    add_tube_between(bm_bmp, Vector((0.0, 0.295, 0.49)), Vector((0.0, 0.325, 0.47)), 0.145, 0.145, 24)
    add_rounded_box(bm_bmp, Vector((0.0, -0.22, 0.40)), (0.28, 0.055, 0.26), 0.016, 3, Matrix.Rotation(math.radians(-16.0), 4, "X"))
    add_rounded_box(bm_sut, Vector((0.0, -0.08, 0.39)), (0.34, 0.22, 0.42), 0.055, 4, Matrix.Rotation(math.radians(-16.0), 4, "X"))
    add_sphere(bm_sut, Vector((0.0, -0.11, 0.58)), 0.16, (1.28, 0.85, 0.72), 24, 16)
    for sx in (-1.0, 1.0):
        sh = Vector((sx * 0.20, -0.10, 0.54))
        el = Vector((sx * 0.24, 0.09, 0.48))
        wr = Vector((sx * 0.16, 0.29, 0.48))
        add_sphere(bm_sut, sh, 0.055, (1.0, 1.0, 1.0), 16, 12)
        add_tube_between(bm_sut, sh, el, 0.048, 0.042, 16, cap=False)
        add_sphere(bm_sut, el, 0.042, (1.0, 1.0, 1.0), 16, 12)
        add_tube_between(bm_sut, el, wr, 0.040, 0.032, 16, cap=False)
        add_sphere(bm_bmp, wr, 0.034, (1.0, 1.0, 1.0), 14, 10)
        add_tube_between(bm_sut, Vector((sx * 0.11, 0.04, 0.19)), Vector((sx * 0.14, 0.66, 0.16)), 0.072, 0.048, 16)
    add_sphere(bm_hlm, Vector((0.0, -0.09, 0.74)), 0.145, (0.94, 1.08, 1.00), 36, 24)
    add_rounded_box(bm_acc, Vector((0.0, -0.10, 0.865)), (0.072, 0.21, 0.045), 0.014, 3)
    add_sphere(bm_vis, Vector((0.0, -0.01, 0.735)), 0.118, (0.96, 0.76, 0.46), 28, 16)

    objs = [
        finalize_object("OppBumper", bm_bmp, mat_bmp, smooth=True, edge_split_deg=44.0, auto_uv_scale=2.5),
        finalize_object("OppRed", bm_red, mat_red, smooth=True, edge_split_deg=48.0, auto_uv_scale=2.5),
        finalize_object("OppWhite", bm_wht, mat_wht, smooth=True, edge_split_deg=45.0, auto_uv_scale=3.0),
        finalize_object("OppTire", bm_tir, mat_tire, smooth=True, edge_split_deg=55.0, auto_uv_scale=3.0),
        finalize_object("OppRim", bm_rim, mat_rim, smooth=True, edge_split_deg=40.0, auto_uv_scale=3.0),
        finalize_object("OppSuit", bm_sut, mat_suit, smooth=True, edge_split_deg=60.0, auto_uv_scale=3.0),
        finalize_object("OppHelmet", bm_hlm, mat_helm, smooth=True, edge_split_deg=65.0, auto_uv_scale=3.0),
        finalize_object("OppVisor", bm_vis, mat_visor, smooth=True, edge_split_deg=65.0, auto_uv_scale=3.0),
        finalize_object("OppStripe", bm_acc, mat_accent, smooth=True, edge_split_deg=55.0, auto_uv_scale=3.0),
    ]
    joined = join_objects(objs, "OpponentKart")
    export_selected_glb("opponent_kart.glb", [joined])


def build_tire_barrier():
    clear_scene()
    mat_rubber = make_mat("BarrierRubber", (0.068, 0.070, 0.076), metallic=0.0, roughness=0.78)
    bm = bmesh.new()

    major_segs = 48
    minor_segs = 20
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

    obj = finalize_object("TireBarrierStack", bm, mat_rubber, smooth=True, edge_split_deg=65.0, auto_uv_scale=2.0)
    export_selected_glb("tire_barrier.glb", [obj])


def build_track_barrel():
    clear_scene()
    mat_lime = make_mat("LimeBarrel", (0.48, 0.88, 0.12), metallic=0.05, roughness=0.38, coat=0.35)
    bm = bmesh.new()

    segs = 52
    profile = [
        (0.0, 0.0), (0.28, 0.0), (0.285, 0.04), (0.28, 0.25),
        (0.305, 0.275), (0.28, 0.30), (0.28, 0.44), (0.305, 0.465),
        (0.28, 0.49), (0.28, 0.63), (0.305, 0.655), (0.28, 0.68),
        (0.285, 0.85), (0.30, 0.875), (0.27, 0.88), (0.26, 0.85), (0.0, 0.85),
    ]

    rings = []
    for r, z in profile:
        if r == 0.0:
            rings.append([bm.verts.new(Vector((0.0, 0.0, z)))])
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

    obj = finalize_object("TrackBarrel", bm, mat_lime, smooth=True, edge_split_deg=48.0, auto_uv_scale=2.0)
    export_selected_glb("track_barrel.glb", [obj])


if __name__ == "__main__":
    print("=== Generating Indoor Karting POV assets in Blender ===")
    try:
        build_steering_wheel()
        build_steering_column()
        build_tie_rod()
        build_steering_knuckle(-1.0, "knuckle_left.glb")
        build_steering_knuckle(1.0, "knuckle_right.glb")
        build_kart_wheel_generic("kart_wheel.glb", "KartFrontWheel", 0.135, 0.067, is_rear=False)
        build_kart_wheel_generic("kart_rear_wheel.glb", "KartRearWheel", 0.145, 0.096, is_rear=True)
        build_kart_chassis()
        build_pedal("pedal_gas.glb", is_gas=True)
        build_pedal("pedal_brake.glb", is_gas=False)
        build_racing_glove(-1.0, "racing_glove_left.glb")
        build_racing_glove(1.0, "racing_glove_right.glb")
        build_driver_limbs_and_torso()
        build_driver_foot(-1.0, "driver_foot_left.glb")
        build_driver_foot(1.0, "driver_foot_right.glb")
        build_opponent_kart()
        build_tire_barrier()
        build_track_barrel()
    finally:
        cleanup_temp_files()
    print("=== All assets exported successfully ===")
