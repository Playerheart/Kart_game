"""
Scene lifecycle, cross-version PBR material wiring (Blender 3.6 / 4.x / 5.x),
mesh sanitization, and glTF 2.0 (.glb) export utilities.
"""

import math
import os
import tempfile

import bmesh
import bpy

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.abspath(os.path.join(_THIS_DIR, "..", ".."))
OUT_DIR = os.path.join(PROJECT_ROOT, "models")

_TEMP_FILES = []


def cleanup_temp_files():
    for path in _TEMP_FILES:
        try:
            if os.path.exists(path):
                os.remove(path)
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
    for ng in list(bpy.data.node_groups):
        bpy.data.node_groups.remove(ng, do_unlink=True)
    for tex in list(bpy.data.textures):
        bpy.data.textures.remove(tex, do_unlink=True)
    for img in list(bpy.data.images):
        bpy.data.images.remove(img, do_unlink=True)


def set_bsdf_input(bsdf, names, value):
    for name in names:
        if name in bsdf.inputs:
            bsdf.inputs[name].default_value = value
            return True
    return False


def _get_bsdf_input(bsdf, names):
    for name in names:
        if name in bsdf.inputs:
            return bsdf.inputs[name]
    return None


def create_packed_image(name, width, height, rgba_array, is_color=True, alpha=True):
    expected_len = width * height * 4
    if len(rgba_array) != expected_len:
        raise ValueError(
            f"Image '{name}' buffer size mismatch: got {len(rgba_array)}, expected {expected_len}"
        )

    existing = bpy.data.images.get(name)
    if existing is not None and existing.users == 0:
        bpy.data.images.remove(existing, do_unlink=True)

    img = bpy.data.images.new(
        name=name,
        width=width,
        height=height,
        alpha=alpha,
        float_buffer=False,
    )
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


def get_or_create_gltf_output_group():
    group_name = "glTF Material Output"
    ng = bpy.data.node_groups.get(group_name)
    if ng is None:
        ng = bpy.data.node_groups.new(name=group_name, type="ShaderNodeTree")

    if hasattr(ng, "interface"):
        has_occ = any(
            getattr(item, "in_out", None) == "INPUT"
            and getattr(item, "name", None) == "Occlusion"
            for item in ng.interface.items_tree
        )
        if not has_occ:
            ng.interface.new_socket(
                name="Occlusion",
                in_out="INPUT",
                socket_type="NodeSocketFloat",
            )
    else:
        if "Occlusion" not in ng.inputs:
            ng.inputs.new("NodeSocketFloat", "Occlusion")

    return ng


def _add_image_node(nt, image, location, extension="REPEAT"):
    tex_node = nt.nodes.new(type="ShaderNodeTexImage")
    tex_node.image = image
    tex_node.extension = extension
    tex_node.location = location
    return tex_node


def _get_or_create_principled_nodes(nt):
    bsdf = None
    output = None
    for node in nt.nodes:
        if node.type == "BSDF_PRINCIPLED" and bsdf is None:
            bsdf = node
        elif node.type == "OUTPUT_MATERIAL" and output is None:
            output = node

    if output is None:
        output = nt.nodes.new(type="ShaderNodeOutputMaterial")
        output.location = (300, 0)
    if bsdf is None:
        bsdf = nt.nodes.new(type="ShaderNodeBsdfPrincipled")
        bsdf.location = (0, 0)
        nt.links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])

    return bsdf, output


def make_mat(
    name,
    color,
    metallic=0.0,
    roughness=0.5,
    specular=None,
    coat=0.0,
    coat_roughness=0.15,
    sheen=0.0,
    sheen_roughness=0.5,
    emission=None,
    emission_strength=0.0,
    image=None,
    normal_image=None,
    normal_strength=1.0,
    orm_image=None,
    emission_image=None,
    image_extension="REPEAT",
    emission_extension="EXTEND",
    backface_culling=True,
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
    mat.use_backface_culling = backface_culling

    nt = mat.node_tree
    bsdf, _ = _get_or_create_principled_nodes(nt)

    set_bsdf_input(bsdf, ("Base Color",), (color[0], color[1], color[2], 1.0))
    set_bsdf_input(bsdf, ("Metallic",), metallic)
    set_bsdf_input(bsdf, ("Roughness",), roughness)

    if specular is not None:
        set_bsdf_input(bsdf, ("Specular IOR Level", "Specular"), specular)

    if coat > 0.0:
        set_bsdf_input(bsdf, ("Coat Weight", "Clearcoat"), coat)
        set_bsdf_input(bsdf, ("Coat Roughness", "Clearcoat Roughness"), coat_roughness)

    if sheen > 0.0:
        set_bsdf_input(bsdf, ("Sheen Weight", "Sheen"), sheen)
        set_bsdf_input(bsdf, ("Sheen Roughness",), sheen_roughness)

    if image is not None:
        tex_node = _add_image_node(nt, image, (-420, 320), extension=image_extension)
        base_sock = _get_bsdf_input(bsdf, ("Base Color",))
        if base_sock is not None:
            nt.links.new(tex_node.outputs["Color"], base_sock)

    if orm_image is not None:
        # glTF ORM layout: R = Ambient Occlusion, G = Roughness, B = Metallic
        orm_node = _add_image_node(nt, orm_image, (-680, 40), extension=image_extension)
        sep_node = nt.nodes.new(type="ShaderNodeSeparateColor")
        sep_node.mode = "RGB"
        sep_node.location = (-380, 40)
        nt.links.new(orm_node.outputs["Color"], sep_node.inputs["Color"])

        rough_sock = _get_bsdf_input(bsdf, ("Roughness",))
        metal_sock = _get_bsdf_input(bsdf, ("Metallic",))
        if rough_sock is not None:
            rough_sock.default_value = 1.0
            nt.links.new(sep_node.outputs["Green"], rough_sock)
        if metal_sock is not None:
            metal_sock.default_value = 1.0
            nt.links.new(sep_node.outputs["Blue"], metal_sock)

        gltf_out_node = nt.nodes.new(type="ShaderNodeGroup")
        gltf_out_node.node_tree = get_or_create_gltf_output_group()
        gltf_out_node.location = (60, -260)
        if "Occlusion" in gltf_out_node.inputs:
            nt.links.new(sep_node.outputs["Red"], gltf_out_node.inputs["Occlusion"])

    if normal_image is not None:
        norm_tex = _add_image_node(nt, normal_image, (-680, -260), extension=image_extension)
        norm_map = nt.nodes.new(type="ShaderNodeNormalMap")
        norm_map.space = "TANGENT"
        norm_map.inputs["Strength"].default_value = normal_strength
        norm_map.location = (-340, -260)
        nt.links.new(norm_tex.outputs["Color"], norm_map.inputs["Color"])
        norm_sock = _get_bsdf_input(bsdf, ("Normal",))
        if norm_sock is not None:
            nt.links.new(norm_map.outputs["Normal"], norm_sock)

    em_sock = _get_bsdf_input(bsdf, ("Emission Color", "Emission"))
    if emission_image is not None and em_sock is not None:
        em_tex = _add_image_node(nt, emission_image, (-420, 60), extension=emission_extension)
        nt.links.new(em_tex.outputs["Color"], em_sock)
        set_bsdf_input(
            bsdf,
            ("Emission Strength",),
            emission_strength if emission_strength > 0.0 else 1.0,
        )
    elif emission is not None and emission_strength > 0.0:
        set_bsdf_input(
            bsdf,
            ("Emission Color", "Emission"),
            (emission[0], emission[1], emission[2], 1.0),
        )
        set_bsdf_input(bsdf, ("Emission Strength",), emission_strength)

    return mat


def _ensure_live_material(material, fallback_name="FallbackMat"):
    if material is not None:
        try:
            mat_name = material.name
            if mat_name in bpy.data.materials:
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
    bm.normal_update()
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


def sanitize_bmesh(bm, weld_verts=True, triangulate_ngons=False):
    if weld_verts and bm.verts:
        bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=1e-5)
    if weld_verts and bm.edges:
        bmesh.ops.dissolve_degenerate(bm, dist=1e-5, edges=list(bm.edges))
    if triangulate_ngons and bm.faces:
        ngons = [f for f in bm.faces if f.is_valid and len(f.verts) > 4]
        if ngons:
            bmesh.ops.triangulate(bm, faces=ngons)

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


def sanitize_mesh_polygons(mesh, triangulate_ngons=False):
    bm = bmesh.new()
    bm.from_mesh(mesh)
    sanitize_bmesh(bm, weld_verts=False, triangulate_ngons=triangulate_ngons)
    if not bm.loops.layers.uv:
        apply_box_uvs(bm, 2.0)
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
    if not objects:
        raise RuntimeError(f"join_objects called with empty list for '{target_name}'")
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


def export_selected_glb(filename, objects, export_tangents=True):
    if not objects:
        raise RuntimeError(f"No objects provided for export: {filename}")

    os.makedirs(OUT_DIR, exist_ok=True)
    for o in objects:
        if o.type == "MESH":
            sanitize_mesh_polygons(o.data, triangulate_ngons=export_tangents)

    tris = sum(
        sum(max(0, len(p.vertices) - 2) for p in o.data.polygons)
        for o in objects
        if o.type == "MESH"
    )
    if tris <= 0:
        raise RuntimeError(f"Refusing to export empty geometry for '{filename}'")

    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]

    out_path = os.path.join(OUT_DIR, filename)
    desired_kwargs = {
        "filepath": out_path,
        "export_format": "GLB",
        "use_selection": True,
        "export_apply": True,
        "export_yup": True,
        "export_materials": "EXPORT",
        "export_texcoords": True,
        "export_normals": True,
        "export_tangents": export_tangents,
        "export_image_format": "AUTO",
        "export_cameras": False,
        "export_lights": False,
        "export_animations": False,
    }
    supported_props = set(bpy.ops.export_scene.gltf.get_rna_type().properties.keys())
    export_kwargs = {k: v for k, v in desired_kwargs.items() if k in supported_props}

    bpy.ops.export_scene.gltf(**export_kwargs)

    if not os.path.isfile(out_path) or os.path.getsize(out_path) <= 0:
        raise RuntimeError(f"glTF export failed or produced empty file: {out_path}")

    print(f"[ASSETS] Exported {out_path} ({tris} base tris, {len(objects)} objs)")
