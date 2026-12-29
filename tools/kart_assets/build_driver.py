"""
Realistic seated human pilot & motorsport gear asset builders for Indoor Karting POV (.glb assets).
Features a high-contrast FIA-style racing suit livery (rich matte anthracite Nomex twill,
conformal crimson-red racing panels, crisp white seam piping, sculpted fabric compression folds,
ribbed accordion knee/elbow flex zones, multi-dome red knuckle armor gloves, and aero racing helmet).
Compatible with Blender 3.6, 4.x, and 5.x (incl. Blender 5.3.1).

Axis convention (Blender -> glTF export_yup=True -> Godot):
  - Torso / helmet / boot: +Y forward, +Z up, +X right.
  - Limbs (upper arm, forearm, thigh, calf): proximal joint pivot at (0, 0, 0),
    extending along +Y (maps to -Z forward in Godot for look_at / joint rigging).
"""

import math

import bmesh
from mathutils import Matrix, Vector

from .geom_utils import (
    add_extruded_polygon,
    add_hex_bolt,
    add_lofted_tube,
    add_rounded_box,
    add_swept_tube,
    add_tube_between,
    make_oval_ring,
)
from .scene_utils import (
    clear_scene,
    export_selected_glb,
    finalize_object,
    get_uv_layer,
    join_objects,
    make_mat,
)
from .textures import (
    make_brushed_metal_pbr_textures,
    make_leather_pbr_textures,
    make_plastic_grain_pbr_textures,
    make_suit_pbr_textures,
)

# Shared rich matte anthracite Nomex colorway (kept as module constant for compatibility).
_NOMEX_BASE_RGB = (0.088, 0.092, 0.104)
_SUIT_RED_RGB = (0.76, 0.085, 0.095)
_SUIT_WHITE_RGB = (0.88, 0.89, 0.91)
_SUIT_GRAPHITE_RGB = (0.044, 0.046, 0.052)


def _make_nomex_suit_mat(name="DriverNomexSuit", base_rgb=_NOMEX_BASE_RGB, size=512, roughness=0.82, sheen=0.34):
    tex = make_suit_pbr_textures(f"Tex_{name}", size=size, base_rgb=base_rgb)
    return make_mat(
        name,
        base_rgb,
        metallic=0.0,
        roughness=roughness,
        sheen=sheen,
        sheen_roughness=0.68,
        image=tex["albedo"],
        normal_image=tex["normal"],
        normal_strength=0.78,
        orm_image=tex["orm"],
        image_extension="REPEAT",
    )


def _make_leather_mat(name, base_rgb=(0.056, 0.060, 0.068), rough_base=0.62, perforated=False, suede=False, coat=0.0):
    tex = make_leather_pbr_textures(
        f"Tex_{name}",
        size=512,
        base_rgb=base_rgb,
        rough_base=rough_base,
        perforated=perforated,
        suede=suede,
    )
    return make_mat(
        name,
        base_rgb,
        metallic=0.0,
        roughness=rough_base,
        sheen=0.22 if suede else 0.10,
        sheen_roughness=0.66,
        coat=coat,
        coat_roughness=0.22,
        image=tex["albedo"],
        normal_image=tex["normal"],
        normal_strength=1.05,
        orm_image=tex["orm"],
        image_extension="REPEAT",
    )


def _make_suede_mat(name, base_rgb=(0.056, 0.060, 0.068), rough_base=0.80, perforated=False):
    return _make_leather_mat(
        name,
        base_rgb=base_rgb,
        rough_base=rough_base,
        perforated=perforated,
        suede=not perforated,
    )


def _make_plastic_mat(name, base_rgb=(0.048, 0.051, 0.058), rough_base=0.72, coat=0.0):
    tex = make_plastic_grain_pbr_textures(
        f"Tex_{name}",
        size=256,
        base_rgb=base_rgb,
        rough_base=rough_base,
        grain_amp=0.018,
        normal_strength=1.18,
    )
    return make_mat(
        name,
        base_rgb,
        metallic=0.0,
        roughness=rough_base,
        coat=coat,
        coat_roughness=0.18,
        image=tex["albedo"],
        normal_image=tex["normal"],
        normal_strength=0.95,
        orm_image=tex["orm"],
        image_extension="REPEAT",
    )


def _make_metal_mat(name, base_rgb=(0.24, 0.26, 0.30), metallic=0.88, rough_base=0.30):
    tex = make_brushed_metal_pbr_textures(
        f"Tex_{name}",
        size=256,
        base_rgb=base_rgb,
        metallic=metallic,
        rough_base=rough_base,
        radial=True,
    )
    return make_mat(
        name,
        base_rgb,
        metallic=metallic,
        roughness=rough_base,
        image=tex["albedo"],
        normal_image=tex["normal"],
        normal_strength=0.75,
        orm_image=tex["orm"],
        image_extension="REPEAT",
    )


def _interp_limb_station(shaft_stations, t_val):
    """Linearly interpolates (rx, rz, z_off) at normalized shaft parameter t_val in [0..1]."""
    if t_val <= shaft_stations[0][0]:
        return shaft_stations[0][1], shaft_stations[0][2], shaft_stations[0][3]
    if t_val >= shaft_stations[-1][0]:
        return shaft_stations[-1][1], shaft_stations[-1][2], shaft_stations[-1][3]
    for i in range(len(shaft_stations) - 1):
        t0, rx0, rz0, z0 = shaft_stations[i]
        t1, rx1, rz1, z1 = shaft_stations[i + 1]
        if t0 <= t_val <= t1:
            u = (t_val - t0) / max(1e-6, t1 - t0)
            return (
                rx0 + (rx1 - rx0) * u,
                rz0 + (rz1 - rz0) * u,
                z0 + (z1 - z0) * u,
            )
    return shaft_stations[-1][1], shaft_stations[-1][2], shaft_stations[-1][3]


def _eval_limb_surface(angle, t_val, length, shaft_stations, harmonic_fn=None, radial_offset=0.0):
    """Evaluates an exact limb surface point matching make_oval_ring(..., axis='Y') + radial offset."""
    rx, rz, z_off = _interp_limb_station(shaft_stations, t_val)
    h = harmonic_fn(angle, t_val) if harmonic_fn is not None else 1.0
    ca = math.cos(angle)
    sa = math.sin(angle)
    px = ca * rx * h
    py = t_val * length
    pz = z_off + sa * rz * h
    if radial_offset != 0.0:
        nrm = Vector((ca / max(rx, 1e-4), 0.0, sa / max(rz, 1e-4))).normalized()
        return Vector((px, py, pz)) + nrm * radial_offset
    return Vector((px, py, pz))


def _add_conformal_limb_panel(
    bm,
    length,
    shaft_stations,
    harmonic_fn,
    t_start,
    t_end,
    ang_center,
    half_width_fn,
    thickness=0.0022,
    sink=0.0010,
    segs_u=6,
    segs_v=20,
):
    """
    Builds a watertight curved racing fabric panel hugging the exact anatomical limb profile
    (including muscle contours & compression folds) with zero floating edges or z-fighting.
    """
    uv_layer = get_uv_layer(bm)
    out_grid = []
    in_grid = []
    for j in range(segs_v + 1):
        tv = j / float(segs_v)
        t_val = t_start + (t_end - t_start) * tv
        hw = max(0.015, half_width_fn(tv))
        out_row = []
        in_row = []
        for i in range(segs_u + 1):
            tu = i / float(segs_u)
            ang = ang_center + (tu * 2.0 - 1.0) * hw
            edge_soft = math.sin(tu * math.pi)
            thick_here = thickness * (0.55 + 0.45 * edge_soft)
            out_row.append(
                bm.verts.new(_eval_limb_surface(ang, t_val, length, shaft_stations, harmonic_fn, thick_here))
            )
            in_row.append(
                bm.verts.new(_eval_limb_surface(ang, t_val, length, shaft_stations, harmonic_fn, -sink))
            )
        out_grid.append(out_row)
        in_grid.append(in_row)

    v_scale = (t_end - t_start) * length * 5.0
    for j in range(segs_v):
        v0 = (j / float(segs_v)) * v_scale
        v1 = ((j + 1) / float(segs_v)) * v_scale
        for i in range(segs_u):
            u0 = i / float(segs_u)
            u1 = (i + 1) / float(segs_u)
            fo = bm.faces.new((out_grid[j][i], out_grid[j][i + 1], out_grid[j + 1][i + 1], out_grid[j + 1][i]))
            for lp, uv in zip(fo.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                lp[uv_layer].uv = uv
            fi = bm.faces.new((in_grid[j][i], in_grid[j + 1][i], in_grid[j + 1][i + 1], in_grid[j][i + 1]))
            for lp, uv in zip(fi.loops, ((u0, v0), (u0, v1), (u1, v1), (u1, v0))):
                lp[uv_layer].uv = uv

    for i in range(segs_u):
        fb = bm.faces.new((in_grid[0][i], in_grid[0][i + 1], out_grid[0][i + 1], out_grid[0][i]))
        for lp in fb.loops:
            lp[uv_layer].uv = (i / float(segs_u), 0.0)
        ft = bm.faces.new((out_grid[-1][i], out_grid[-1][i + 1], in_grid[-1][i + 1], in_grid[-1][i]))
        for lp in ft.loops:
            lp[uv_layer].uv = (i / float(segs_u), v_scale)

    for j in range(segs_v):
        v0 = (j / float(segs_v)) * v_scale
        fl = bm.faces.new((in_grid[j][0], out_grid[j][0], out_grid[j + 1][0], in_grid[j + 1][0]))
        for lp in fl.loops:
            lp[uv_layer].uv = (0.0, v0)
        fr = bm.faces.new((out_grid[j][-1], in_grid[j][-1], in_grid[j + 1][-1], out_grid[j + 1][-1]))
        for lp in fr.loops:
            lp[uv_layer].uv = (1.0, v0)


def _add_conformal_limb_piping(
    bm,
    length,
    shaft_stations,
    harmonic_fn,
    t_start,
    t_end,
    angle_fn,
    radius=0.0022,
    radial_offset=0.0014,
    steps=24,
):
    """Adds a crisp raised seam piping cord following the exact limb contour."""
    pts = []
    for k in range(steps + 1):
        tv = k / float(steps)
        t_val = t_start + (t_end - t_start) * tv
        ang = angle_fn(tv)
        pts.append(_eval_limb_surface(ang, t_val, length, shaft_stations, harmonic_fn, radial_offset))
    add_swept_tube(bm, pts, radius, segments=8, cap=True, uv_scale_u=1.0, uv_scale_v=10.0)


def _add_conformal_limb_rib_patch(
    bm,
    length,
    shaft_stations,
    harmonic_fn,
    t_start,
    t_end,
    ang_center,
    half_ang,
    rib_count=5,
    rib_radius=0.0028,
    arc_steps=10,
):
    """Adds sculpted accordion stretch ribs (elbow / knee / shin flex panels)."""
    for r in range(rib_count):
        t_val = t_start + (t_end - t_start) * ((r + 0.5) / float(rib_count))
        pts = []
        for k in range(arc_steps + 1):
            u = (k / float(arc_steps)) * 2.0 - 1.0
            ang = ang_center + u * half_ang
            taper_off = 0.0014 + 0.0010 * (1.0 - u * u)
            pts.append(_eval_limb_surface(ang, t_val, length, shaft_stations, harmonic_fn, taper_off))
        radii = [rib_radius * (0.58 + 0.42 * math.sin(math.pi * k / float(arc_steps))) for k in range(arc_steps + 1)]
        add_swept_tube(bm, pts, radii, segments=8, cap=True, uv_scale_u=1.0, uv_scale_v=8.0)


def _add_anatomical_limb(
    bm,
    length,
    shaft_stations,
    proximal_dome_len,
    distal_dome_len,
    segs=36,
    dome_steps=6,
    uv_scale_u=2.0,
    uv_scale_v=5.8,
    cap_distal=True,
    distal_open_flare=0.0,
    harmonic_fn=None,
):
    """
    Lofts an anatomical limb along +Y with seamless cosine-tapered Nomex joint domes
    sharing continuous arc-length UVs and identical surface tangent at y=0 and y=length.
    Each entry in `shaft_stations` is (t, rx, rz, z_offset).
    """
    sections = []
    _, rx0, rz0, z0 = shaft_stations[0]

    for k in range(dome_steps, -1, -1):
        phi = (math.pi * 0.5) * (k / float(dome_steps))
        scale = max(0.18, math.cos(phi))
        y = -proximal_dome_len * math.sin(phi)
        h_fn = (lambda a, t_val=0.0: harmonic_fn(a, t_val)) if harmonic_fn is not None else None
        sections.append(
            make_oval_ring(
                Vector((0.0, y, z0)),
                rx0 * scale,
                rz0 * scale,
                segs=segs,
                axis="Y",
                harmonic_fn=h_fn,
            )
        )

    for t_val, rx, rz, z_off in shaft_stations[1:-1]:
        y = t_val * length
        h_fn = (lambda a, tv=t_val: harmonic_fn(a, tv)) if harmonic_fn is not None else None
        sections.append(
            make_oval_ring(
                Vector((0.0, y, z_off)),
                rx,
                rz,
                segs=segs,
                axis="Y",
                harmonic_fn=h_fn,
            )
        )

    _, rx1, rz1, z1 = shaft_stations[-1]
    if cap_distal:
        for k in range(0, dome_steps + 1):
            phi = (math.pi * 0.5) * (k / float(dome_steps))
            scale = max(0.18, math.cos(phi))
            y = length + distal_dome_len * math.sin(phi)
            h_fn = (lambda a, tv=1.0: harmonic_fn(a, tv)) if harmonic_fn is not None else None
            sections.append(
                make_oval_ring(
                    Vector((0.0, y, z1)),
                    rx1 * scale,
                    rz1 * scale,
                    segs=segs,
                    axis="Y",
                    harmonic_fn=h_fn,
                )
            )
    else:
        h_end = (lambda a, tv=1.0: harmonic_fn(a, tv)) if harmonic_fn is not None else None
        sections.append(
            make_oval_ring(Vector((0.0, length, z1)), rx1 + distal_open_flare, rz1 + distal_open_flare, segs=segs, axis="Y", harmonic_fn=h_end)
        )
        sections.append(
            make_oval_ring(Vector((0.0, length + 0.012, z1)), rx1 + distal_open_flare * 0.45, rz1 + distal_open_flare * 0.45, segs=segs, axis="Y", harmonic_fn=h_end)
        )
        sections.append(
            make_oval_ring(Vector((0.0, length + 0.008, z1)), rx1 * 0.86, rz1 * 0.86, segs=segs, axis="Y", harmonic_fn=h_end)
        )
        sections.append(
            make_oval_ring(Vector((0.0, length - 0.024, z1)), rx1 * 0.82, rz1 * 0.82, segs=segs, axis="Y", harmonic_fn=h_end)
        )

    add_lofted_tube(
        bm,
        sections,
        uv_scale_u=uv_scale_u,
        uv_scale_v=uv_scale_v,
        cap_start=True,
        cap_end=cap_distal,
        arc_length_v=True,
    )


def _torso_shape_fn(a, c_flat, sh_sq, bk_hol, zv):
    sa = math.sin(a)
    ca = math.cos(a)
    front = max(0.0, sa)
    back = max(0.0, -sa)
    pect = c_flat * (front ** 2) * (0.4 + 0.6 * (ca ** 2))
    delt = sh_sq * (abs(ca) ** 4)
    spine = -bk_hol * (back ** 3) * (1.0 - abs(ca))
    crease = 0.009 * (math.sin(2.0 * a) ** 2) * math.exp(-((zv - 0.06) / 0.14) ** 2)
    rib_fold = 0.006 * math.sin(zv * 52.0 + 1.4 * abs(ca)) * (abs(ca) ** 2) * math.exp(-((zv - 0.16) / 0.11) ** 2)
    return 1.0 + pect + delt + spine - crease + rib_fold


def _eval_torso_point(torso_stations, t_idx, angle, radial_offset=0.0):
    z, rx, ry, yc, c_flat, sh_sq, bk_hol = torso_stations[t_idx]
    h = _torso_shape_fn(angle, c_flat, sh_sq, bk_hol, z)
    ca = math.cos(angle)
    sa = math.sin(angle)
    pt = Vector((ca * rx * h, yc + sa * ry * h, z))
    if radial_offset != 0.0:
        nrm = Vector((ca / max(rx, 1e-4), sa / max(ry, 1e-4), 0.0)).normalized()
        return pt + nrm * radial_offset
    return pt


def _add_torso_conformal_band(bm, torso_stations, idx_start, idx_end, ang_center_fn, half_ang_fn, thick=0.0020, segs_u=6):
    uv_layer = get_uv_layer(bm)
    out_grid = []
    in_grid = []
    for k in range(idx_start, idx_end + 1):
        t = (k - idx_start) / float(max(1, idx_end - idx_start))
        ac = ang_center_fn(t)
        hw = max(0.02, half_ang_fn(t))
        out_r = []
        in_r = []
        for i in range(segs_u + 1):
            tu = i / float(segs_u)
            ang = ac + (tu * 2.0 - 1.0) * hw
            soft = 0.6 + 0.4 * math.sin(tu * math.pi)
            out_r.append(bm.verts.new(_eval_torso_point(torso_stations, k, ang, thick * soft)))
            in_r.append(bm.verts.new(_eval_torso_point(torso_stations, k, ang, -0.0010)))
        out_grid.append(out_r)
        in_grid.append(in_r)

    rows = len(out_grid) - 1
    for j in range(rows):
        v0 = j / float(max(1, rows))
        v1 = (j + 1) / float(max(1, rows))
        for i in range(segs_u):
            u0 = i / float(segs_u)
            u1 = (i + 1) / float(segs_u)
            fo = bm.faces.new((out_grid[j][i], out_grid[j][i + 1], out_grid[j + 1][i + 1], out_grid[j + 1][i]))
            for lp, uv in zip(fo.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                lp[uv_layer].uv = uv
            fi = bm.faces.new((in_grid[j][i], in_grid[j + 1][i], in_grid[j + 1][i + 1], in_grid[j][i + 1]))
            for lp, uv in zip(fi.loops, ((u0, v0), (u0, v1), (u1, v1), (u1, v0))):
                lp[uv_layer].uv = uv

    for i in range(segs_u):
        bm.faces.new((in_grid[0][i], in_grid[0][i + 1], out_grid[0][i + 1], out_grid[0][i]))
        bm.faces.new((out_grid[-1][i], out_grid[-1][i + 1], in_grid[-1][i + 1], in_grid[-1][i]))
    for j in range(rows):
        bm.faces.new((in_grid[j][0], out_grid[j][0], out_grid[j + 1][0], in_grid[j + 1][0]))
        bm.faces.new((out_grid[j][-1], in_grid[j][-1], in_grid[j + 1][-1], out_grid[j + 1][-1]))


def build_driver_torso():
    """
    Seated/slightly forward-leaning torso & pelvis in anthracite Nomex with crimson-red
    shoulder/side racing panels, white piping, horizontal waist belt, and padded collar.
    Pivot at pelvis/hip centerline (0, 0, 0); fits inside the 0.298 m kart seat bolsters.
    """
    clear_scene()
    mat_suit = _make_nomex_suit_mat("DriverNomexSuit", base_rgb=_NOMEX_BASE_RGB)
    mat_red = _make_leather_mat("DriverSuitRed", base_rgb=_SUIT_RED_RGB, rough_base=0.60, suede=False, coat=0.14)
    mat_white = _make_leather_mat("DriverSuitWhite", base_rgb=_SUIT_WHITE_RGB, rough_base=0.68, suede=False, coat=0.06)
    mat_dark = _make_plastic_mat("DriverSuitBelt", base_rgb=_SUIT_GRAPHITE_RGB, rough_base=0.66, coat=0.10)
    mat_bala = _make_suede_mat("DriverBalaclava", base_rgb=(0.042, 0.044, 0.050), rough_base=0.88)
    mat_metal = _make_metal_mat("DriverZipPull", base_rgb=(0.70, 0.73, 0.78), metallic=0.92, rough_base=0.24)

    bm_suit = bmesh.new()
    bm_red = bmesh.new()
    bm_white = bmesh.new()
    bm_dark = bmesh.new()
    bm_bala = bmesh.new()
    bm_metal = bmesh.new()

    segs = 44
    # (z, rx_width, ry_depth, y_center_shift, chest_flat, shoulder_sq, back_hollow)
    torso_stations = [
        (-0.078, 0.086, 0.074, -0.012, 0.00, 0.00, 0.00),
        (-0.062, 0.124, 0.096, -0.008, 0.02, 0.00, 0.01),
        (-0.028, 0.139, 0.107, -0.004, 0.04, 0.00, 0.02),
        (0.018, 0.140, 0.108, 0.000, 0.04, 0.00, 0.02),
        (0.065, 0.137, 0.105, 0.003, 0.04, 0.00, 0.03),
        (0.108, 0.134, 0.103, 0.005, 0.03, 0.00, 0.04),
        (0.148, 0.132, 0.102, 0.006, 0.03, 0.00, 0.04),
        (0.215, 0.140, 0.108, 0.008, 0.04, 0.01, 0.04),
        (0.295, 0.156, 0.118, 0.012, 0.05, 0.02, 0.03),
        (0.365, 0.172, 0.122, 0.016, 0.06, 0.04, 0.02),
        (0.422, 0.190, 0.116, 0.018, 0.06, 0.07, 0.01),
        (0.462, 0.184, 0.102, 0.016, 0.04, 0.07, 0.00),
        (0.492, 0.142, 0.088, 0.012, 0.02, 0.04, 0.00),
        (0.514, 0.088, 0.078, 0.008, 0.00, 0.00, 0.00),
    ]

    sections = []
    for z, rx, ry, yc, c_flat, sh_sq, bk_hol in torso_stations:
        def _shape(a, cf=c_flat, ss=sh_sq, bh=bk_hol, zv=z):
            return _torso_shape_fn(a, cf, ss, bh, zv)

        sections.append(make_oval_ring(Vector((0.0, yc, z)), rx, ry, segs=segs, axis="Z", harmonic_fn=_shape))

    add_lofted_tube(bm_suit, sections, uv_scale_u=4.0, uv_scale_v=4.4, cap_start=True, cap_end=True, arc_length_v=True)

    # Bilateral crimson side torso panels & shoulder yokes + crisp white seam piping.
    for sx in (-1.0, 1.0):
        base_ang = 0.0 if sx > 0.0 else math.pi
        _add_torso_conformal_band(
            bm_red,
            torso_stations,
            idx_start=3,
            idx_end=11,
            ang_center_fn=lambda t, s=sx, ba=base_ang: ba + s * (-0.06 * (1.0 - t)),
            half_ang_fn=lambda t: 0.28 + 0.16 * (t ** 1.4),
            thick=0.0020,
            segs_u=6,
        )
        for edge_sign in (-1.0, 1.0):
            pipe_pts = []
            for k in range(3, 12):
                t = (k - 3) / 8.0
                ac = base_ang + sx * (-0.06 * (1.0 - t))
                hw = 0.28 + 0.16 * (t ** 1.4)
                pipe_pts.append(_eval_torso_point(torso_stations, k, ac + edge_sign * hw, 0.0018))
            add_swept_tube(bm_white, pipe_pts, 0.0021, segments=8, cap=True)

    # Rear horizontal shoulder/back racing stripe (clearly visible on opponent riders ahead).
    _add_torso_conformal_band(
        bm_red,
        torso_stations,
        idx_start=8,
        idx_end=10,
        ang_center_fn=lambda t: -math.pi * 0.5,
        half_ang_fn=lambda t: 0.92 - 0.12 * t,
        thick=0.0022,
        segs_u=14,
    )
    for idx_edge in (8, 10):
        pts_w = [
            _eval_torso_point(torso_stations, idx_edge, -math.pi * 0.5 + ((i / 14.0) * 2.0 - 1.0) * 0.88, 0.0020)
            for i in range(15)
        ]
        add_swept_tube(bm_white, pts_w, 0.0020, segments=8, cap=True)

    # Horizontal waist/lumbar racing belt (echoes opponent silhouette in reference).
    belt_pts = [
        _eval_torso_point(torso_stations, 5, 2.0 * math.pi * i / 36.0, 0.0028)
        for i in range(36)
    ]
    add_swept_tube(bm_dark, belt_pts, 0.0115, segments=10, closed=True, cap=False)
    belt_red_pts = [
        _eval_torso_point(torso_stations, 5, math.pi * 1.15 + math.pi * 0.70 * (i / 18.0), 0.0115)
        for i in range(19)
    ]
    add_swept_tube(bm_red, belt_red_pts, 0.0052, segments=8, cap=True)
    add_rounded_box(bm_dark, Vector((0.0, 0.112, 0.108)), (0.068, 0.010, 0.030), 0.003, 2)
    add_rounded_box(bm_metal, Vector((0.014, 0.117, 0.108)), (0.022, 0.004, 0.022), 0.001, 1)

    # Integrated rounded deltoid shoulder sockets with crimson shoulder cap bands.
    for sx in (-1.0, 1.0):
        sh_secs = []
        for k in range(8):
            t = k / 7.0
            x_pos = sx * (0.150 + t * 0.056)
            r_yz = 0.076 * math.cos(t * math.pi * 0.36)
            r_x_z = 0.068 * math.cos(t * math.pi * 0.36)
            z_pos = 0.432 - t * 0.014
            sh_secs.append(make_oval_ring(Vector((x_pos, 0.016, z_pos)), r_x_z, r_yz, segs=28, axis="X"))
        add_lofted_tube(bm_suit, sh_secs, uv_scale_u=2.0, uv_scale_v=5.8, cap_start=False, cap_end=True, arc_length_v=True)

        sh_ep = [
            Vector((sx * 0.130, 0.016, 0.504)),
            Vector((sx * 0.154, 0.016, 0.509)),
            Vector((sx * 0.178, 0.016, 0.494)),
            Vector((sx * 0.198, 0.016, 0.468)),
            Vector((sx * 0.210, 0.016, 0.448)),
        ]
        add_swept_tube(bm_red, sh_ep, [0.011, 0.013, 0.013, 0.011, 0.008], segments=10, cap=True)
        for dy in (-0.014, 0.014):
            w_ep = [p + Vector((0.0, dy, 0.002)) for p in sh_ep]
            add_swept_tube(bm_white, w_ep, 0.0020, segments=6, cap=True)

    # Low-profile padded racing suit collar with crimson outer stripe & white lip piping.
    col_secs = [
        make_oval_ring(Vector((0.0, 0.008, 0.502)), 0.088, 0.082, segs=32, axis="Z"),
        make_oval_ring(Vector((0.0, 0.008, 0.518)), 0.086, 0.081, segs=32, axis="Z"),
        make_oval_ring(Vector((0.0, 0.009, 0.538)), 0.081, 0.078, segs=32, axis="Z"),
        make_oval_ring(Vector((0.0, 0.009, 0.542)), 0.071, 0.070, segs=32, axis="Z"),
        make_oval_ring(Vector((0.0, 0.009, 0.514)), 0.068, 0.068, segs=32, axis="Z"),
    ]
    add_lofted_tube(bm_suit, col_secs, uv_scale_u=2.0, uv_scale_v=5.8, cap_start=False, cap_end=False, arc_length_v=True)

    col_red = [Vector((math.cos(2.0 * math.pi * k / 28.0) * 0.084, 0.009 + math.sin(2.0 * math.pi * k / 28.0) * 0.080, 0.528)) for k in range(28)]
    add_swept_tube(bm_red, col_red, 0.0050, segments=8, closed=True, cap=False)
    col_wh = [Vector((math.cos(2.0 * math.pi * k / 28.0) * 0.082, 0.009 + math.sin(2.0 * math.pi * k / 28.0) * 0.078, 0.538)) for k in range(28)]
    add_swept_tube(bm_white, col_wh, 0.0020, segments=6, closed=True, cap=False)

    # Dark Nomex balaclava neck shaft extending up inside helmet base.
    bala_secs = [
        make_oval_ring(Vector((0.0, 0.008, 0.488)), 0.065, 0.065, segs=28, axis="Z"),
        make_oval_ring(Vector((0.0, 0.010, 0.542)), 0.059, 0.061, segs=28, axis="Z"),
        make_oval_ring(Vector((0.0, 0.012, 0.596)), 0.057, 0.060, segs=28, axis="Z"),
        make_oval_ring(Vector((0.0, 0.012, 0.618)), 0.044, 0.048, segs=28, axis="Z"),
    ]
    add_lofted_tube(bm_bala, bala_secs, uv_scale_u=2.0, uv_scale_v=6.0, cap_start=False, cap_end=True, arc_length_v=True)

    # Front storm flap zipper placket + twin white piping stitch rails + collar Velcro strap.
    for z0, z1, y0, y1 in (
        (0.065, 0.215, 0.106, 0.112),
        (0.215, 0.365, 0.112, 0.128),
        (0.365, 0.488, 0.128, 0.108),
    ):
        zm = 0.5 * (z0 + z1)
        ym = 0.5 * (y0 + y1)
        dz = z1 - z0
        dy = y1 - y0
        tilt = math.atan2(-dy, dz)
        add_rounded_box(
            bm_dark,
            Vector((0.0, ym, zm)),
            (0.024, 0.007, math.hypot(dy, dz) + 0.004),
            0.0022,
            2,
            Matrix.Rotation(tilt, 4, "X"),
        )
        for sx in (-1.0, 1.0):
            add_swept_tube(
                bm_white,
                [Vector((sx * 0.013, y0 + 0.002, z0)), Vector((sx * 0.013, y1 + 0.002, z1))],
                0.0016,
                segments=6,
                cap=True,
            )

    add_rounded_box(bm_dark, Vector((0.016, 0.088, 0.522)), (0.046, 0.009, 0.026), 0.003, 2)
    add_rounded_box(bm_red, Vector((0.022, 0.092, 0.522)), (0.022, 0.004, 0.016), 0.002, 1)
    add_rounded_box(bm_metal, Vector((0.0, 0.104, 0.488)), (0.009, 0.004, 0.018), 0.0012, 1)

    objs = [
        finalize_object("DriverTorsoSuit", bm_suit, mat_suit, smooth=True, edge_split_deg=72.0, auto_uv_scale=None),
        finalize_object("DriverTorsoRed", bm_red, mat_red, smooth=True, edge_split_deg=58.0, auto_uv_scale=None),
        finalize_object("DriverTorsoWhite", bm_white, mat_white, smooth=True, edge_split_deg=56.0, auto_uv_scale=6.0),
        finalize_object("DriverTorsoBelt", bm_dark, mat_dark, smooth=True, edge_split_deg=54.0, auto_uv_scale=6.0),
        finalize_object("DriverBalaclava", bm_bala, mat_bala, smooth=True, edge_split_deg=70.0, auto_uv_scale=None),
        finalize_object("DriverZipPull", bm_metal, mat_metal, smooth=True, edge_split_deg=42.0, auto_uv_scale=8.0),
    ]
    joined = join_objects(objs, "DriverTorso")
    export_selected_glb("driver_torso.glb", [joined])


def build_driver_upper_arm():
    """
    Anthracite Nomex upper arm with sculpted fabric compression folds, bilateral crimson
    racing panels, crisp white piping, and ribbed elbow flex zone.
    Shoulder pivot (0, 0, 0) to elbow (0, 0.295, 0). Symmetric across X for L/R reuse.
    """
    clear_scene()
    mat_suit = _make_nomex_suit_mat("DriverNomexSuit", base_rgb=_NOMEX_BASE_RGB)
    mat_red = _make_leather_mat("DriverSuitRed", base_rgb=_SUIT_RED_RGB, rough_base=0.60, coat=0.14)
    mat_white = _make_leather_mat("DriverSuitWhite", base_rgb=_SUIT_WHITE_RGB, rough_base=0.68, coat=0.06)
    mat_rib = _make_plastic_mat("DriverFlexRib", base_rgb=_SUIT_GRAPHITE_RGB, rough_base=0.70, coat=0.08)

    length = 0.295
    stations = [
        (0.00, 0.056, 0.056, 0.000),
        (0.08, 0.057, 0.058, 0.001),
        (0.18, 0.056, 0.058, 0.002),
        (0.28, 0.054, 0.057, 0.002),
        (0.38, 0.052, 0.057, 0.003),
        (0.48, 0.051, 0.056, 0.003),
        (0.58, 0.049, 0.054, 0.002),
        (0.68, 0.048, 0.052, 0.002),
        (0.78, 0.046, 0.049, 0.001),
        (0.88, 0.044, 0.046, 0.000),
        (0.95, 0.043, 0.045, 0.000),
        (1.00, 0.043, 0.044, 0.000),
    ]

    def _arm_harm(a, t_val):
        bicep = 0.055 * math.exp(-((t_val - 0.42) / 0.24) ** 2) * (max(0.0, math.sin(a)) ** 2)
        fold_elbow = -0.032 * math.exp(-((t_val - 0.88) / 0.08) ** 2) * (max(0.0, math.sin(a)) ** 2)
        wrinkle = 0.022 * math.sin(t_val * 38.0 + 1.5 * math.sin(a)) * math.exp(-((t_val - 0.56) / 0.28) ** 2)
        return 1.0 + bicep + fold_elbow + wrinkle

    bm_suit = bmesh.new()
    bm_red = bmesh.new()
    bm_white = bmesh.new()
    bm_rib = bmesh.new()

    _add_anatomical_limb(
        bm_suit,
        length=length,
        shaft_stations=stations,
        proximal_dome_len=0.052,
        distal_dome_len=0.042,
        segs=40,
        dome_steps=6,
        uv_scale_u=2.0,
        uv_scale_v=6.2,
        cap_distal=True,
        harmonic_fn=_arm_harm,
    )

    for sx in (-1.0, 1.0):
        ang_c = 0.40 if sx > 0.0 else (math.pi - 0.40)
        _add_conformal_limb_panel(
            bm_red,
            length,
            stations,
            _arm_harm,
            t_start=0.08,
            t_end=0.88,
            ang_center=ang_c,
            half_width_fn=lambda tv: 0.26 - 0.05 * tv,
            thickness=0.0022,
            segs_u=6,
            segs_v=20,
        )
        for edge in (-1.0, 1.0):
            _add_conformal_limb_piping(
                bm_white,
                length,
                stations,
                _arm_harm,
                t_start=0.08,
                t_end=0.88,
                angle_fn=lambda tv, ac=ang_c, e=edge: ac + e * (0.26 - 0.05 * tv),
                radius=0.0022,
                radial_offset=0.0014,
                steps=22,
            )

    _add_conformal_limb_rib_patch(
        bm_rib,
        length,
        stations,
        _arm_harm,
        t_start=0.72,
        t_end=0.90,
        ang_center=-math.pi * 0.5,
        half_ang=0.58,
        rib_count=4,
        rib_radius=0.0026,
        arc_steps=10,
    )

    objs = [
        finalize_object("DriverUpperArmSuit", bm_suit, mat_suit, smooth=True, edge_split_deg=72.0, auto_uv_scale=None),
        finalize_object("DriverUpperArmRed", bm_red, mat_red, smooth=True, edge_split_deg=58.0, auto_uv_scale=None),
        finalize_object("DriverUpperArmWhite", bm_white, mat_white, smooth=True, edge_split_deg=56.0, auto_uv_scale=None),
        finalize_object("DriverUpperArmRib", bm_rib, mat_rib, smooth=True, edge_split_deg=60.0, auto_uv_scale=6.0),
    ]
    joined = join_objects(objs, "DriverUpperArm")
    export_selected_glb("driver_upper_arm.glb", [joined])


def build_driver_forearm():
    """
    Anthracite Nomex forearm with sculpted sleeve compression creases, bilateral crimson
    racing panels, white piping, and red/white bordered wrist hem cuff meeting the glove.
    Elbow pivot (0, 0, 0) to wrist cuff (0, 0.265, 0). Symmetric across X for L/R reuse.
    """
    clear_scene()
    mat_suit = _make_nomex_suit_mat("DriverNomexSuit", base_rgb=_NOMEX_BASE_RGB)
    mat_red = _make_leather_mat("DriverSuitRed", base_rgb=_SUIT_RED_RGB, rough_base=0.60, coat=0.14)
    mat_white = _make_leather_mat("DriverSuitWhite", base_rgb=_SUIT_WHITE_RGB, rough_base=0.68, coat=0.06)
    mat_rib = _make_plastic_mat("DriverFlexRib", base_rgb=_SUIT_GRAPHITE_RGB, rough_base=0.70, coat=0.08)

    length = 0.265
    stations = [
        (0.00, 0.044, 0.044, 0.000),
        (0.08, 0.046, 0.047, 0.001),
        (0.16, 0.047, 0.048, 0.001),
        (0.26, 0.046, 0.047, 0.001),
        (0.36, 0.044, 0.044, 0.000),
        (0.46, 0.042, 0.041, 0.000),
        (0.56, 0.039, 0.038, 0.000),
        (0.68, 0.037, 0.035, 0.000),
        (0.78, 0.035, 0.033, 0.000),
        (0.88, 0.034, 0.032, 0.000),
        (0.95, 0.033, 0.031, 0.000),
        (1.00, 0.033, 0.031, 0.000),
    ]

    def _forearm_harm(a, t_val):
        muscle = 0.048 * math.exp(-((t_val - 0.22) / 0.16) ** 2) * (math.sin(a) ** 2)
        flat_wrist = -0.045 * t_val * (math.cos(a) ** 2)
        wrinkle = 0.025 * math.sin(t_val * 42.0 - 1.2 * abs(math.cos(a))) * math.exp(-((t_val - 0.48) / 0.30) ** 2)
        return 1.0 + muscle + flat_wrist + wrinkle

    bm_suit = bmesh.new()
    bm_red = bmesh.new()
    bm_white = bmesh.new()
    bm_rib = bmesh.new()

    _add_anatomical_limb(
        bm_suit,
        length=length,
        shaft_stations=stations,
        proximal_dome_len=0.040,
        distal_dome_len=0.018,
        segs=40,
        dome_steps=6,
        uv_scale_u=1.0,
        uv_scale_v=4.6,
        cap_distal=False,
        distal_open_flare=0.0022,
        harmonic_fn=_forearm_harm,
    )

    for sx in (-1.0, 1.0):
        ang_c = 0.40 if sx > 0.0 else (math.pi - 0.40)
        _add_conformal_limb_panel(
            bm_red,
            length,
            stations,
            _forearm_harm,
            t_start=0.06,
            t_end=0.96,
            ang_center=ang_c,
            half_width_fn=lambda tv: 0.26 - 0.04 * tv,
            thickness=0.0022,
            segs_u=6,
            segs_v=20,
        )
        for edge in (-1.0, 1.0):
            _add_conformal_limb_piping(
                bm_white,
                length,
                stations,
                _forearm_harm,
                t_start=0.06,
                t_end=0.96,
                angle_fn=lambda tv, ac=ang_c, e=edge: ac + e * (0.26 - 0.04 * tv),
                radius=0.0021,
                radial_offset=0.0014,
                steps=22,
            )

    cuff_red_pts = [_eval_limb_surface(2.0 * math.pi * k / 28.0, 0.965, length, stations, _forearm_harm, 0.0024) for k in range(28)]
    add_swept_tube(bm_red, cuff_red_pts, 0.0044, segments=8, closed=True, cap=False)
    cuff_wh_pts = [_eval_limb_surface(2.0 * math.pi * k / 28.0, 0.935, length, stations, _forearm_harm, 0.0020) for k in range(28)]
    add_swept_tube(bm_white, cuff_wh_pts, 0.0018, segments=6, closed=True, cap=False)

    _add_conformal_limb_rib_patch(
        bm_rib,
        length,
        stations,
        _forearm_harm,
        t_start=0.06,
        t_end=0.22,
        ang_center=-math.pi * 0.5,
        half_ang=0.50,
        rib_count=3,
        rib_radius=0.0026,
        arc_steps=10,
    )

    objs = [
        finalize_object("DriverForearmSuit", bm_suit, mat_suit, smooth=True, edge_split_deg=72.0, auto_uv_scale=None),
        finalize_object("DriverForearmRed", bm_red, mat_red, smooth=True, edge_split_deg=58.0, auto_uv_scale=None),
        finalize_object("DriverForearmWhite", bm_white, mat_white, smooth=True, edge_split_deg=56.0, auto_uv_scale=None),
        finalize_object("DriverForearmRib", bm_rib, mat_rib, smooth=True, edge_split_deg=60.0, auto_uv_scale=6.0),
    ]
    joined = join_objects(objs, "DriverForearm")
    export_selected_glb("driver_forearm.glb", [joined])


def build_driver_glove(side_sign=1.0, filename="driver_glove_r.glb"):
    """
    FIA-style racing karting glove with perforated dark leather backhand, matte suede grip palm,
    individual sculpted crimson knuckle armor domes, white seam piping, and red/white wrist cuff.
    Wrist pivot at (0, 0, 0), extending +Y; back of hand faces +side_sign * X.
    """
    clear_scene()
    s = 1.0 if side_sign >= 0.0 else -1.0

    mat_cuff = _make_nomex_suit_mat("DriverNomexSuit", base_rgb=_NOMEX_BASE_RGB)
    mat_glove = _make_leather_mat("GloveBackLeather", base_rgb=(0.052, 0.055, 0.062), rough_base=0.64, perforated=True)
    mat_palm = _make_suede_mat("GlovePalmSuede", base_rgb=(0.044, 0.046, 0.052), rough_base=0.86, perforated=False)
    mat_red = _make_leather_mat("GloveArmorRed", base_rgb=_SUIT_RED_RGB, rough_base=0.52, coat=0.22)
    mat_white = _make_leather_mat("GlovePipingWhite", base_rgb=_SUIT_WHITE_RGB, rough_base=0.62, coat=0.10)
    mat_pad = _make_plastic_mat("GloveKnucklePad", base_rgb=_SUIT_GRAPHITE_RGB, rough_base=0.58, coat=0.14)

    bm_cuff = bmesh.new()
    bm_glove = bmesh.new()
    bm_palm = bmesh.new()
    bm_red = bmesh.new()
    bm_white = bmesh.new()
    bm_pad = bmesh.new()

    cuff_secs = [
        make_oval_ring(Vector((0.0, -0.042, 0.0)), 0.029, 0.028, segs=24, axis="Y"),
        make_oval_ring(Vector((0.0, -0.018, 0.0)), 0.030, 0.029, segs=24, axis="Y"),
        make_oval_ring(Vector((0.0, 0.004, 0.0)), 0.030, 0.030, segs=24, axis="Y"),
        make_oval_ring(Vector((0.0, 0.016, 0.0)), 0.027, 0.028, segs=24, axis="Y"),
    ]
    add_lofted_tube(bm_cuff, cuff_secs, uv_scale_u=1.0, uv_scale_v=4.6, cap_start=True, cap_end=True, arc_length_v=True)

    palm_stations = [
        (-0.002, 0.027, 0.029, 0.000),
        (0.018, 0.024, 0.034, 0.000),
        (0.044, 0.020, 0.040, 0.001),
        (0.072, 0.018, 0.044, 0.002),
        (0.095, 0.016, 0.044, 0.001),
        (0.106, 0.012, 0.039, 0.000),
    ]
    palm_secs = []
    for yp, rx, rz, zc in palm_stations:
        x_shift = s * (0.002 + 0.003 * max(0.0, (yp - 0.03) / 0.07))
        palm_secs.append(make_oval_ring(Vector((x_shift, yp, zc)), rx, rz, segs=28, axis="Y"))
    add_lofted_tube(bm_glove, palm_secs, uv_scale_u=2.0, uv_scale_v=6.0, cap_start=True, cap_end=True, arc_length_v=True)

    add_rounded_box(bm_palm, Vector((-s * 0.0155, 0.064, 0.001)), (0.006, 0.058, 0.066), 0.0022, 2)

    # Sculpted crimson-red backhand motorsport panel & crisp white seam piping frame.
    add_rounded_box(bm_red, Vector((s * 0.0228, 0.054, 0.001)), (0.0064, 0.048, 0.056), 0.0028, 2)
    add_swept_tube(
        bm_white,
        [
            Vector((s * 0.0252, 0.030, -0.0285)),
            Vector((s * 0.0235, 0.078, -0.0315)),
            Vector((s * 0.0235, 0.078, 0.0315)),
            Vector((s * 0.0252, 0.030, 0.0285)),
        ],
        0.0018,
        segments=8,
        closed=True,
        cap=False,
    )

    # Contoured graphite knuckle guard bridge + 4 individual crimson knuckle armor domes.
    add_rounded_box(bm_pad, Vector((s * 0.0218, 0.088, 0.001)), (0.0088, 0.024, 0.076), 0.0040, 2)
    for kz, kr in ((0.0305, 0.0078), (0.0105, 0.0082), (-0.0100, 0.0078), (-0.0290, 0.0068)):
        add_rounded_box(
            bm_red,
            Vector((s * 0.0262, 0.088, kz)),
            (0.0052, kr * 1.9, kr * 1.9),
            kr * 0.6,
            2,
        )

    # Prominent crimson wrist gauntlet strap + white piping cuff border.
    add_rounded_box(bm_pad, Vector((s * 0.0258, 0.014, 0.000)), (0.0076, 0.022, 0.054), 0.0028, 2)
    add_rounded_box(bm_red, Vector((s * 0.0296, 0.014, 0.000)), (0.0040, 0.015, 0.044), 0.0020, 2)
    add_swept_tube(
        bm_white,
        [
            Vector((s * 0.0295, 0.002, -0.026)),
            Vector((s * 0.0295, 0.002, 0.026)),
            Vector((s * 0.002, 0.002, 0.032)),
            Vector((-s * 0.024, 0.002, 0.026)),
        ],
        0.0019,
        segments=8,
        cap=True,
    )

    finger_specs = [
        (0.0315, 0.094, 0.0092, 0.96),
        (0.0110, 0.099, 0.0095, 1.04),
        (-0.0100, 0.095, 0.0090, 0.99),
        (-0.0300, 0.088, 0.0078, 0.85),
    ]
    for fz, ky, fr, c_sc in finger_specs:
        pts = [
            Vector((s * 0.002, ky - 0.008, fz)),
            Vector((s * 0.000, ky + 0.020 * c_sc, fz)),
            Vector((-s * 0.014, ky + 0.044 * c_sc, fz - 0.001)),
            Vector((-s * 0.035 * c_sc, ky + 0.045 * c_sc, fz - 0.002)),
            Vector((-s * 0.047 * c_sc, ky + 0.028 * c_sc, fz - 0.002)),
            Vector((-s * 0.044 * c_sc, ky + 0.014 * c_sc, fz - 0.002)),
        ]
        radii = [fr, fr * 0.98, fr * 0.90, fr * 0.84, fr * 0.76, fr * 0.50]
        add_swept_tube(bm_glove, pts, radii, segments=16, cap=True, uv_scale_u=1.0, uv_scale_v=10.0)
        add_rounded_box(
            bm_red,
            Vector((s * (fr * 0.92), ky + 0.016 * c_sc, fz)),
            (0.0042, 0.014 * c_sc, fr * 1.35),
            0.0018,
            1,
        )

    thumb_pts = [
        Vector((-s * 0.004, 0.034, 0.032)),
        Vector((-s * 0.012, 0.060, 0.046)),
        Vector((-s * 0.026, 0.084, 0.052)),
        Vector((-s * 0.038, 0.104, 0.046)),
        Vector((-s * 0.043, 0.114, 0.038)),
    ]
    thumb_r = [0.0125, 0.0112, 0.0102, 0.0092, 0.0064]
    add_swept_tube(bm_glove, thumb_pts, thumb_r, segments=16, cap=True, uv_scale_u=1.0, uv_scale_v=9.0)
    add_swept_tube(
        bm_red,
        [p + Vector((s * 0.006, 0.0, 0.005)) for p in thumb_pts[1:4]],
        [0.0038, 0.0042, 0.0034],
        segments=8,
        cap=True,
    )

    objs = [
        finalize_object("GloveNomexCuff", bm_cuff, mat_cuff, smooth=True, edge_split_deg=72.0, auto_uv_scale=None),
        finalize_object("GloveBody", bm_glove, mat_glove, smooth=True, edge_split_deg=66.0, auto_uv_scale=None),
        finalize_object("GlovePalm", bm_palm, mat_palm, smooth=True, edge_split_deg=60.0, auto_uv_scale=7.0),
        finalize_object("GloveRed", bm_red, mat_red, smooth=True, edge_split_deg=54.0, auto_uv_scale=7.0),
        finalize_object("GloveWhite", bm_white, mat_white, smooth=True, edge_split_deg=54.0, auto_uv_scale=7.0),
        finalize_object("GlovePads", bm_pad, mat_pad, smooth=True, edge_split_deg=50.0, auto_uv_scale=7.5),
    ]
    joined = join_objects(objs, f"DriverGlove_{'R' if s > 0 else 'L'}")
    export_selected_glb(filename, [joined])


def build_driver_thigh():
    """
    Anthracite Nomex thigh with compression folds, bilateral crimson racing side panels,
    crisp white piping, and ribbed accordion knee flex zone.
    Hip pivot (0, 0, 0) to knee (0, 0.435, 0). Symmetric across X for L/R reuse.
    """
    clear_scene()
    mat_suit = _make_nomex_suit_mat("DriverNomexSuit", base_rgb=_NOMEX_BASE_RGB)
    mat_red = _make_leather_mat("DriverSuitRed", base_rgb=_SUIT_RED_RGB, rough_base=0.60, coat=0.14)
    mat_white = _make_leather_mat("DriverSuitWhite", base_rgb=_SUIT_WHITE_RGB, rough_base=0.68, coat=0.06)
    mat_rib = _make_plastic_mat("DriverFlexRib", base_rgb=_SUIT_GRAPHITE_RGB, rough_base=0.70, coat=0.08)

    length = 0.435
    stations = [
        (0.00, 0.066, 0.072, 0.000),
        (0.10, 0.068, 0.074, 0.002),
        (0.20, 0.068, 0.074, 0.003),
        (0.32, 0.067, 0.072, 0.004),
        (0.44, 0.065, 0.069, 0.004),
        (0.56, 0.063, 0.066, 0.003),
        (0.68, 0.061, 0.063, 0.002),
        (0.80, 0.058, 0.060, 0.001),
        (0.90, 0.056, 0.058, 0.001),
        (1.00, 0.055, 0.056, 0.000),
    ]

    def _thigh_harm(a, t_val):
        quad = 0.045 * math.exp(-((t_val - 0.36) / 0.25) ** 2) * (max(0.0, math.sin(a)) ** 2)
        ham = 0.030 * math.exp(-((t_val - 0.32) / 0.24) ** 2) * (max(0.0, -math.sin(a)) ** 2)
        wrinkle = 0.018 * math.sin(t_val * 34.0 + 1.2 * abs(math.cos(a))) * math.exp(-((t_val - 0.62) / 0.26) ** 2)
        return 1.0 + quad + ham + wrinkle

    bm_suit = bmesh.new()
    bm_red = bmesh.new()
    bm_white = bmesh.new()
    bm_rib = bmesh.new()

    _add_anatomical_limb(
        bm_suit,
        length=length,
        shaft_stations=stations,
        proximal_dome_len=0.066,
        distal_dome_len=0.052,
        segs=40,
        dome_steps=6,
        uv_scale_u=2.0,
        uv_scale_v=4.4,
        cap_distal=True,
        harmonic_fn=_thigh_harm,
    )

    for sx in (-1.0, 1.0):
        ang_c = 0.42 if sx > 0.0 else (math.pi - 0.42)
        _add_conformal_limb_panel(
            bm_red,
            length,
            stations,
            _thigh_harm,
            t_start=0.08,
            t_end=0.90,
            ang_center=ang_c,
            half_width_fn=lambda tv: 0.23 - 0.04 * tv,
            thickness=0.0022,
            segs_u=6,
            segs_v=22,
        )
        for edge in (-1.0, 1.0):
            _add_conformal_limb_piping(
                bm_white,
                length,
                stations,
                _thigh_harm,
                t_start=0.08,
                t_end=0.90,
                angle_fn=lambda tv, ac=ang_c, e=edge: ac + e * (0.23 - 0.04 * tv),
                radius=0.0022,
                radial_offset=0.0014,
                steps=24,
            )

    _add_conformal_limb_rib_patch(
        bm_rib,
        length,
        stations,
        _thigh_harm,
        t_start=0.76,
        t_end=0.95,
        ang_center=math.pi * 0.5,
        half_ang=0.58,
        rib_count=5,
        rib_radius=0.0030,
        arc_steps=12,
    )

    objs = [
        finalize_object("DriverThighSuit", bm_suit, mat_suit, smooth=True, edge_split_deg=72.0, auto_uv_scale=None),
        finalize_object("DriverThighRed", bm_red, mat_red, smooth=True, edge_split_deg=58.0, auto_uv_scale=None),
        finalize_object("DriverThighWhite", bm_white, mat_white, smooth=True, edge_split_deg=56.0, auto_uv_scale=None),
        finalize_object("DriverThighRib", bm_rib, mat_rib, smooth=True, edge_split_deg=60.0, auto_uv_scale=6.0),
    ]
    joined = join_objects(objs, "DriverThigh")
    export_selected_glb("driver_thigh.glb", [joined])


def build_driver_calf():
    """
    Anthracite Nomex lower leg with bilateral crimson stripes, white piping, ribbed shin
    panel, and red-trimmed ankle cuff. Knee pivot (0, 0, 0) to ankle cuff (0, 0.410, 0).
    """
    clear_scene()
    mat_suit = _make_nomex_suit_mat("DriverNomexSuit", base_rgb=_NOMEX_BASE_RGB)
    mat_red = _make_leather_mat("DriverSuitRed", base_rgb=_SUIT_RED_RGB, rough_base=0.60, coat=0.14)
    mat_white = _make_leather_mat("DriverSuitWhite", base_rgb=_SUIT_WHITE_RGB, rough_base=0.68, coat=0.06)
    mat_rib = _make_plastic_mat("DriverFlexRib", base_rgb=_SUIT_GRAPHITE_RGB, rough_base=0.70, coat=0.08)

    length = 0.410
    stations = [
        (0.00, 0.055, 0.056, 0.000),
        (0.12, 0.057, 0.059, -0.002),
        (0.26, 0.059, 0.062, -0.004),
        (0.42, 0.055, 0.058, -0.003),
        (0.58, 0.049, 0.051, -0.001),
        (0.72, 0.044, 0.045, 0.000),
        (0.84, 0.041, 0.042, 0.000),
        (0.94, 0.039, 0.040, 0.000),
        (1.00, 0.039, 0.040, 0.000),
    ]

    def _calf_harm(a, t_val):
        gastroc = 0.068 * math.exp(-((t_val - 0.28) / 0.17) ** 2) * (max(0.0, -math.sin(a)) ** 2)
        shin = -0.025 * (math.sin(a) ** 2) * max(0.0, t_val - 0.2)
        wrinkle = 0.015 * math.sin(t_val * 38.0 + math.sin(a)) * math.exp(-((t_val - 0.72) / 0.22) ** 2)
        return 1.0 + gastroc + shin + wrinkle

    bm_suit = bmesh.new()
    bm_red = bmesh.new()
    bm_white = bmesh.new()
    bm_rib = bmesh.new()

    _add_anatomical_limb(
        bm_suit,
        length=length,
        shaft_stations=stations,
        proximal_dome_len=0.052,
        distal_dome_len=0.022,
        segs=40,
        dome_steps=6,
        uv_scale_u=2.0,
        uv_scale_v=6.2,
        cap_distal=False,
        distal_open_flare=0.0032,
        harmonic_fn=_calf_harm,
    )

    for sx in (-1.0, 1.0):
        ang_c = 0.36 if sx > 0.0 else (math.pi - 0.36)
        _add_conformal_limb_panel(
            bm_red,
            length,
            stations,
            _calf_harm,
            t_start=0.08,
            t_end=0.95,
            ang_center=ang_c,
            half_width_fn=lambda tv: 0.22 - 0.03 * tv,
            thickness=0.0020,
            segs_u=5,
            segs_v=20,
        )
        for edge in (-1.0, 1.0):
            _add_conformal_limb_piping(
                bm_white,
                length,
                stations,
                _calf_harm,
                t_start=0.08,
                t_end=0.95,
                angle_fn=lambda tv, ac=ang_c, e=edge: ac + e * (0.22 - 0.03 * tv),
                radius=0.0020,
                radial_offset=0.0014,
                steps=22,
            )

    _add_conformal_limb_rib_patch(
        bm_rib,
        length,
        stations,
        _calf_harm,
        t_start=0.06,
        t_end=0.22,
        ang_center=math.pi * 0.5,
        half_ang=0.52,
        rib_count=4,
        rib_radius=0.0028,
        arc_steps=10,
    )

    hem_red = [_eval_limb_surface(2.0 * math.pi * k / 28.0, 0.96, length, stations, _calf_harm, 0.0026) for k in range(28)]
    add_swept_tube(bm_red, hem_red, 0.0044, segments=8, closed=True, cap=False)

    objs = [
        finalize_object("DriverCalfSuit", bm_suit, mat_suit, smooth=True, edge_split_deg=72.0, auto_uv_scale=None),
        finalize_object("DriverCalfRed", bm_red, mat_red, smooth=True, edge_split_deg=58.0, auto_uv_scale=None),
        finalize_object("DriverCalfWhite", bm_white, mat_white, smooth=True, edge_split_deg=56.0, auto_uv_scale=None),
        finalize_object("DriverCalfRib", bm_rib, mat_rib, smooth=True, edge_split_deg=60.0, auto_uv_scale=6.0),
    ]
    joined = join_objects(objs, "DriverCalf")
    export_selected_glb("driver_calf.glb", [joined])


def build_driver_shoe(side_sign=1.0, filename="driver_shoe_r.glb"):
    """
    Low-profile FIA-style karting boot with crimson heel/collar accents and white side slashes.
    Standing orientation (+Y forward toe, +Z up, ankle pivot at (0, 0, 0), sole contact z = -0.082 m).
    """
    clear_scene()
    s = 1.0 if side_sign >= 0.0 else -1.0

    mat_upper = _make_suede_mat("BootSuede", base_rgb=(0.052, 0.055, 0.062), rough_base=0.78)
    mat_sole = _make_plastic_mat("BootRubberSole", base_rgb=(0.040, 0.042, 0.046), rough_base=0.88)
    mat_red = _make_leather_mat("BootAccentRed", base_rgb=_SUIT_RED_RGB, rough_base=0.56, coat=0.18)
    mat_white = _make_leather_mat("BootTrimWhite", base_rgb=_SUIT_WHITE_RGB, rough_base=0.66, coat=0.08)
    mat_cuff = _make_nomex_suit_mat("DriverNomexSuit", base_rgb=_NOMEX_BASE_RGB)

    bm_upper = bmesh.new()
    bm_sole = bmesh.new()
    bm_red = bmesh.new()
    bm_white = bmesh.new()
    bm_laces = bmesh.new()
    bm_cuff = bmesh.new()

    sole_pts = [
        (-0.036, -0.066),
        (0.036, -0.066),
        (0.044, -0.025),
        (0.048 + s * 0.002, 0.055),
        (0.049 - s * 0.001, 0.130),
        (0.042, 0.184),
        (0.022, 0.205),
        (-0.022, 0.205),
        (-0.042, 0.184),
        (-0.049 + s * 0.001, 0.130),
        (-0.048 - s * 0.002, 0.055),
        (-0.044, -0.025),
    ]
    add_extruded_polygon(bm_sole, sole_pts, depth_min=-0.082, depth_max=-0.068, axis="Z", bevel_width=0.0032, bevel_segs=2)
    add_rounded_box(bm_sole, Vector((0.0, -0.068, -0.054)), (0.066, 0.018, 0.042), 0.007, 2)

    boot_stations = [
        (-0.070, 0.024, -0.064, -0.020),
        (-0.052, 0.038, -0.070, 0.004),
        (-0.016, 0.043, -0.070, 0.016),
        (0.026, 0.045, -0.070, 0.012),
        (0.068, 0.047, -0.070, -0.008),
        (0.118, 0.048, -0.070, -0.024),
        (0.162, 0.044, -0.070, -0.034),
        (0.192, 0.034, -0.068, -0.044),
        (0.204, 0.020, -0.066, -0.052),
    ]
    segs = 28
    upper_secs = []
    for yb, rx, z_bot, z_top in boot_stations:
        zc = 0.5 * (z_bot + z_top)
        rz = 0.5 * (z_top - z_bot)
        ring = []
        for j in range(segs):
            a = 2.0 * math.pi * j / segs
            ca = math.cos(a)
            sa = math.sin(a)
            z_off = sa * rz * (0.88 if sa < 0.0 else 1.0)
            if sa < -0.25:
                z_off = max(-rz, z_off * 1.12)
            ring.append(Vector((ca * rx, yb, zc + z_off)))
        upper_secs.append(ring)
    add_lofted_tube(bm_upper, upper_secs, uv_scale_u=2.0, uv_scale_v=6.0, cap_start=True, cap_end=True, arc_length_v=True)

    ankle_secs = [
        make_oval_ring(Vector((0.0, -0.012, -0.024)), 0.044, 0.050, segs=28, axis="Z"),
        make_oval_ring(Vector((0.0, -0.014, 0.018)), 0.043, 0.048, segs=28, axis="Z"),
        make_oval_ring(Vector((0.0, -0.016, 0.048)), 0.041, 0.046, segs=28, axis="Z"),
        make_oval_ring(Vector((0.0, -0.016, 0.054)), 0.036, 0.040, segs=28, axis="Z"),
    ]
    add_lofted_tube(bm_upper, ankle_secs, uv_scale_u=2.0, uv_scale_v=6.0, cap_start=False, cap_end=True, arc_length_v=True)

    cuff_secs = [
        make_oval_ring(Vector((0.0, -0.015, 0.038)), 0.036, 0.039, segs=24, axis="Z"),
        make_oval_ring(Vector((0.0, -0.015, 0.072)), 0.035, 0.037, segs=24, axis="Z"),
    ]
    add_lofted_tube(bm_cuff, cuff_secs, uv_scale_u=2.0, uv_scale_v=6.2, cap_start=False, cap_end=True, arc_length_v=True)

    add_rounded_box(
        bm_red,
        Vector((0.0, 0.024, 0.015)),
        (0.090, 0.026, 0.013),
        0.004,
        2,
        Matrix.Rotation(math.radians(24.0), 4, "X"),
    )
    add_rounded_box(
        bm_white,
        Vector((s * 0.022, 0.028, 0.021)),
        (0.042, 0.012, 0.008),
        0.0025,
        1,
        Matrix.Rotation(math.radians(24.0), 4, "X"),
    )
    col_pts = [Vector((math.cos(2.0 * math.pi * k / 24.0) * 0.042, -0.016 + math.sin(2.0 * math.pi * k / 24.0) * 0.046, 0.044)) for k in range(24)]
    add_swept_tube(bm_red, col_pts, 0.0046, segments=8, closed=True, cap=False)

    for sx_side in (-1.0, 1.0):
        add_rounded_box(bm_white, Vector((sx_side * 0.0462, 0.125, -0.048)), (0.007, 0.090, 0.018), 0.0028, 2)
        add_swept_tube(
            bm_red,
            [
                Vector((sx_side * 0.0420, -0.036, -0.050)),
                Vector((sx_side * 0.0480, 0.042, -0.034)),
                Vector((sx_side * 0.0495, 0.118, -0.036)),
            ],
            0.0048,
            segments=8,
            cap=True,
        )

    for ly, lz, lw in ((0.062, -0.004, 0.026), (0.086, -0.014, 0.028), (0.110, -0.022, 0.026)):
        pts = [
            Vector((-lw, ly, lz - 0.005)),
            Vector((0.0, ly + 0.004, lz + 0.002)),
            Vector((lw, ly, lz - 0.005)),
        ]
        add_swept_tube(bm_laces, pts, 0.0032, segments=8, cap=True)

    objs = [
        finalize_object("BootUpper", bm_upper, mat_upper, smooth=True, edge_split_deg=66.0, auto_uv_scale=None),
        finalize_object("BootSole", bm_sole, mat_sole, smooth=True, edge_split_deg=48.0, auto_uv_scale=6.5),
        finalize_object("BootRed", bm_red, mat_red, smooth=True, edge_split_deg=54.0, auto_uv_scale=7.0),
        finalize_object("BootWhite", bm_white, mat_white, smooth=True, edge_split_deg=54.0, auto_uv_scale=7.0),
        finalize_object("BootLaces", bm_laces, mat_white, smooth=True, edge_split_deg=62.0, auto_uv_scale=None),
        finalize_object("BootNomexCuff", bm_cuff, mat_cuff, smooth=True, edge_split_deg=72.0, auto_uv_scale=None),
    ]
    joined = join_objects(objs, f"DriverShoe_{'R' if s > 0 else 'L'}")
    export_selected_glb(filename, [joined])


def _helmet_radius_at(z):
    """Returns (rx, ry, y_center) for the aerodynamic full-face karting helmet shell."""
    if z <= 0.025:
        u = (z - 0.025) / 0.130
        base = math.sqrt(max(0.06, 1.0 - 0.72 * (u ** 2)))
        rx = 0.116 * base
        ry = 0.138 * base + 0.012 * max(0.0, -u)
        yc = -0.006 + 0.020 * max(0.0, -u)
    else:
        u = (z - 0.025) / 0.132
        base = math.sqrt(max(0.03, 1.0 - 0.96 * (u ** 2)))
        rx = 0.116 * base
        ry = 0.138 * base
        yc = -0.006 - 0.014 * (u ** 1.3)
    return rx, ry, yc


def _build_visor_shell(bm, z_bot=0.006, z_top=0.082, segs_u=28, segs_v=8, thickness=0.0032):
    """Builds a watertight curved solid wrap-around visor shield with clean [0..1] UVs."""
    uv_layer = get_uv_layer(bm)
    span = 1.12
    ang0 = math.pi * 0.5 - span
    ang1 = math.pi * 0.5 + span

    out_grid = []
    in_grid = []
    for j in range(segs_v + 1):
        tv = j / float(segs_v)
        z = z_bot + (z_top - z_bot) * tv
        rx, ry, yc = _helmet_radius_at(z)
        out_row = []
        in_row = []
        for i in range(segs_u + 1):
            tu = i / float(segs_u)
            ang = ang0 + (ang1 - ang0) * tu
            ca, sa = math.cos(ang), math.sin(ang)
            xo = (rx + 0.0036) * ca
            yo = yc + (ry + 0.0036) * sa
            xi = (rx + 0.0036 - thickness) * ca
            yi = yc + (ry + 0.0036 - thickness) * sa
            out_row.append(bm.verts.new(Vector((xo, yo, z))))
            in_row.append(bm.verts.new(Vector((xi, yi, z))))
        out_grid.append(out_row)
        in_grid.append(in_row)

    for j in range(segs_v):
        v0, v1 = j / float(segs_v), (j + 1) / float(segs_v)
        for i in range(segs_u):
            u0, u1 = i / float(segs_u), (i + 1) / float(segs_u)
            fo = bm.faces.new((out_grid[j][i], out_grid[j][i + 1], out_grid[j + 1][i + 1], out_grid[j + 1][i]))
            for lp, uv in zip(fo.loops, ((u0, v0), (u1, v0), (u1, v1), (u0, v1))):
                lp[uv_layer].uv = uv
            fi = bm.faces.new((in_grid[j][i], in_grid[j + 1][i], in_grid[j + 1][i + 1], in_grid[j][i + 1]))
            for lp, uv in zip(fi.loops, ((u0, v0), (u0, v1), (u1, v1), (u1, v0))):
                lp[uv_layer].uv = uv

    for i in range(segs_u):
        u0 = i / float(segs_u)
        u1 = (i + 1) / float(segs_u)
        fb = bm.faces.new((in_grid[0][i], in_grid[0][i + 1], out_grid[0][i + 1], out_grid[0][i]))
        for lp in fb.loops:
            lp[uv_layer].uv = (u0, 0.0)
        ft = bm.faces.new((out_grid[-1][i], out_grid[-1][i + 1], in_grid[-1][i + 1], in_grid[-1][i]))
        for lp in ft.loops:
            lp[uv_layer].uv = (u1, 1.0)

    for j in range(segs_v):
        v0 = j / float(segs_v)
        v1 = (j + 1) / float(segs_v)
        fr = bm.faces.new((in_grid[j][0], out_grid[j][0], out_grid[j + 1][0], in_grid[j + 1][0]))
        for lp in fr.loops:
            lp[uv_layer].uv = (0.0, v0)
        fl = bm.faces.new((out_grid[j][-1], in_grid[j][-1], in_grid[j + 1][-1], out_grid[j + 1][-1]))
        for lp in fl.loops:
            lp[uv_layer].uv = (1.0, v1)


def _build_helmet_stripe_ribbon(bm, z_start=0.088, z_end=0.155, half_width=0.022, thick=0.0018, steps=28):
    """Builds a sleek raised paint stripe running from the brow over the crown to the rear tail."""
    pts = []
    span_h = max(0.01, z_end - 0.086)
    for k in range(steps + 1):
        t = k / float(steps)
        phi = t * math.pi
        z = 0.086 + span_h * math.sin(phi)
        rx, ry, yc = _helmet_radius_at(min(0.154, z))
        side_y = yc + (ry + 0.0016) * math.cos(phi)
        if z < z_start and phi < math.pi * 0.5:
            z = z_start
        pts.append((side_y, z))

    uv_layer = get_uv_layer(bm)
    out_l, out_r, in_l, in_r = [], [], [], []
    for k, (yp, zp) in enumerate(pts):
        if k == 0:
            dy, dz = pts[1][0] - yp, pts[1][1] - zp
        elif k == len(pts) - 1:
            dy, dz = yp - pts[-2][0], zp - pts[-2][1]
        else:
            dy, dz = pts[k + 1][0] - pts[k - 1][0], pts[k + 1][1] - pts[k - 1][1]
        inv_l = 1.0 / max(1e-6, math.hypot(dy, dz))
        ny, nz = dz * inv_l, -dy * inv_l
        if ny * yp + nz * (zp - 0.03) < 0.0:
            ny, nz = -ny, -nz
        in_l.append(bm.verts.new(Vector((-half_width, yp - ny * 0.0005, zp - nz * 0.0005))))
        in_r.append(bm.verts.new(Vector((half_width, yp - ny * 0.0005, zp - nz * 0.0005))))
        out_l.append(bm.verts.new(Vector((-half_width, yp + ny * thick, zp + nz * thick))))
        out_r.append(bm.verts.new(Vector((half_width, yp + ny * thick, zp + nz * thick))))

    for k in range(len(pts) - 1):
        v0 = k / float(len(pts) - 1)
        v1 = (k + 1) / float(len(pts) - 1)
        fo = bm.faces.new((out_l[k], out_r[k], out_r[k + 1], out_l[k + 1]))
        for lp, uv in zip(fo.loops, ((0.0, v0), (1.0, v0), (1.0, v1), (0.0, v1))):
            lp[uv_layer].uv = uv
        bm.faces.new((in_r[k], out_r[k], out_r[k + 1], in_r[k + 1]))
        bm.faces.new((out_l[k], in_l[k], in_l[k + 1], out_l[k + 1]))
        bm.faces.new((in_r[k], in_r[k + 1], in_l[k + 1], in_l[k]))

    bm.faces.new((in_l[0], out_l[0], out_r[0], in_r[0]))
    bm.faces.new((out_l[-1], in_l[-1], in_r[-1], out_r[-1]))


def _add_helmet_side_graphic(bm, sx, z_pts, ang_fn, radius_fn, thick=0.0022):
    """Adds a swept aerodynamic livery blade conforming tightly to the curved helmet shell."""
    pts = []
    radii = []
    for k, z in enumerate(z_pts):
        t = k / float(max(1, len(z_pts) - 1))
        rx, ry, yc = _helmet_radius_at(z)
        ang = ang_fn(t, sx)
        px = (rx + thick) * math.cos(ang)
        py = yc + (ry + thick) * math.sin(ang)
        pts.append(Vector((px, py, z)))
        radii.append(radius_fn(t))
    add_swept_tube(bm, pts, radii, segments=8, cap=True)


def build_driver_helmet(
    filename="driver_helmet.glb",
    shell_rgb=(0.91, 0.93, 0.95),
    accent_rgb=(0.78, 0.09, 0.10),
    visor_tint=(0.04, 0.06, 0.09),
    obj_name="DriverHelmet",
):
    """
    Full-face aerodynamic motorsport karting helmet with layered livery side blades,
    visor brow sunstrip, chin aero spoiler, and twin-winglet rear ducktail spoiler.
    Pivot at skull/neck joint (0, 0, 0), facing +Y forward, +Z up.
    """
    clear_scene()

    mat_shell = make_mat("HelmetShell", shell_rgb, metallic=0.16, roughness=0.16, coat=0.95, coat_roughness=0.04)
    mat_accent = make_mat("HelmetAccent", accent_rgb, metallic=0.24, roughness=0.18, coat=0.92, coat_roughness=0.05)
    mat_dark_livery = make_mat("HelmetDarkTrim", (0.06, 0.065, 0.075), metallic=0.28, roughness=0.22, coat=0.86, coat_roughness=0.06)
    mat_visor = make_mat("HelmetVisor", visor_tint, metallic=0.52, roughness=0.04, coat=1.0, coat_roughness=0.02)
    mat_rubber = _make_plastic_mat("HelmetRubberTrim", base_rgb=(0.042, 0.044, 0.050), rough_base=0.76)
    mat_liner = _make_suede_mat("HelmetInnerLiner", base_rgb=(0.040, 0.042, 0.048), rough_base=0.90)
    mat_metal = _make_metal_mat("HelmetPivotMetal", base_rgb=(0.76, 0.79, 0.84), metallic=0.94, rough_base=0.20)

    bm_shell = bmesh.new()
    bm_accent = bmesh.new()
    bm_dark = bmesh.new()
    bm_liner = bmesh.new()
    bm_gasket = bmesh.new()
    bm_vents = bmesh.new()
    bm_visor = bmesh.new()
    bm_metal = bmesh.new()

    segs = 48
    z_levels = [
        -0.102, -0.090, -0.072, -0.048, -0.020, 0.004,
        0.012, 0.042, 0.074, 0.088, 0.108, 0.128, 0.144, 0.155,
    ]
    shell_secs = []
    for z in z_levels:
        rx, ry, yc = _helmet_radius_at(z)
        in_port = 0.006 <= z <= 0.082

        def _h_shape(a, port=in_port, zv=z):
            sa = math.sin(a)
            rear_ext = 0.105 * (max(0.0, -sa) ** 3) * math.exp(-((zv - 0.012) / 0.075) ** 2)
            recess = -0.075 * max(0.0, sa - 0.25) / 0.75 if (port and sa > 0.25) else 0.0
            return 1.0 + rear_ext + recess

        shell_secs.append(make_oval_ring(Vector((0.0, yc, z)), rx, ry, segs=segs, axis="Z", harmonic_fn=_h_shape))

    add_lofted_tube(bm_shell, shell_secs, uv_scale_u=1.0, uv_scale_v=1.0, cap_start=True, cap_end=True, arc_length_v=True)

    liner_secs = []
    for z in (-0.096, -0.078, -0.032, 0.028, 0.086, 0.124):
        rx, ry, yc = _helmet_radius_at(z)
        liner_secs.append(make_oval_ring(Vector((0.0, yc, z)), rx * 0.88, ry * 0.88, segs=32, axis="Z"))
    add_lofted_tube(bm_liner, liner_secs, uv_scale_u=2.0, uv_scale_v=4.0, cap_start=True, cap_end=True, arc_length_v=True)

    neck_pts = [Vector((math.cos(2.0 * math.pi * k / 28) * 0.076, -0.002 + math.sin(2.0 * math.pi * k / 28) * 0.094, -0.098)) for k in range(28)]
    add_swept_tube(bm_gasket, neck_pts, 0.015, segments=12, closed=True, cap=False)

    for z_lip in (0.006, 0.082):
        rx, ry, yc = _helmet_radius_at(z_lip)
        lip_pts = [
            Vector(((rx + 0.0018) * math.cos((math.pi * 0.5 - 1.06) + (2.12 * k / 20.0)), yc + (ry + 0.0018) * math.sin((math.pi * 0.5 - 1.06) + (2.12 * k / 20.0)), z_lip))
            for k in range(21)
        ]
        add_swept_tube(bm_gasket, lip_pts, 0.0044, segments=10, cap=True)

    _build_visor_shell(bm_visor, z_bot=0.006, z_top=0.082, segs_u=28, segs_v=8, thickness=0.0032)
    _build_visor_shell(bm_dark, z_bot=0.068, z_top=0.083, segs_u=28, segs_v=2, thickness=0.0042)

    rx_p, ry_p, yc_p = _helmet_radius_at(0.044)
    for sx in (-1.0, 1.0):
        ang = math.pi * 0.5 - sx * 1.12
        nx, ny = math.cos(ang), math.sin(ang)
        p_in = Vector(((rx_p - 0.001) * nx, yc_p + (ry_p - 0.001) * ny, 0.044))
        p_out = Vector(((rx_p + 0.0090) * nx, yc_p + (ry_p + 0.0090) * ny, 0.044))
        add_tube_between(bm_metal, p_in, p_out, 0.0170, 0.0155, 22)
        add_hex_bolt(bm_gasket, p_out - Vector((nx, ny, 0.0)) * 0.001, p_out + Vector((nx, ny, 0.0)) * 0.0028, 0.0072, segments=6)
        ang_t = math.pi * 0.5 - sx * 0.80
        tp0 = Vector(((rx_p + 0.003) * math.cos(ang_t), yc_p + (ry_p + 0.003) * math.sin(ang_t), 0.056))
        tp1 = tp0 + Vector((math.cos(ang_t) * 0.0055, math.sin(ang_t) * 0.0055, 0.0))
        add_tube_between(bm_metal, tp0, tp1, 0.0026, 0.0022, 10)

    _build_helmet_stripe_ribbon(bm_accent, z_start=0.088, z_end=0.155, half_width=0.024, thick=0.0018, steps=28)
    _build_helmet_stripe_ribbon(bm_dark, z_start=0.088, z_end=0.153, half_width=0.032, thick=0.0009, steps=28)

    z_blade = [-0.050, -0.024, 0.004, 0.032, 0.062, 0.088]
    for sx in (-1.0, 1.0):
        _add_helmet_side_graphic(
            bm_accent,
            sx,
            z_blade,
            ang_fn=lambda t, s: math.pi * 0.5 - s * (1.24 + 1.26 * t),
            radius_fn=lambda t: 0.008 + 0.006 * math.sin(t * math.pi),
            thick=0.0016,
        )
        _add_helmet_side_graphic(
            bm_dark,
            sx,
            [-0.062, -0.036, -0.008, 0.018, 0.044],
            ang_fn=lambda t, s: math.pi * 0.5 - s * (1.12 + 1.38 * t),
            radius_fn=lambda t: 0.0065 + 0.004 * math.sin(t * math.pi),
            thick=0.0014,
        )

    add_rounded_box(bm_dark, Vector((0.0, 0.132, -0.058)), (0.094, 0.020, 0.024), 0.005, 2)
    add_rounded_box(
        bm_accent,
        Vector((0.0, -0.134, 0.092)),
        (0.128, 0.052, 0.016),
        0.005,
        2,
        Matrix.Rotation(math.radians(28.0), 4, "X"),
    )
    for sx in (-1.0, 1.0):
        add_rounded_box(
            bm_dark,
            Vector((sx * 0.062, -0.132, 0.098)),
            (0.010, 0.054, 0.026),
            0.003,
            2,
            Matrix.Rotation(math.radians(26.0), 4, "X"),
        )

    add_rounded_box(bm_vents, Vector((0.0, 0.131, -0.042)), (0.066, 0.016, 0.018), 0.004, 2)
    add_rounded_box(bm_metal, Vector((0.0, 0.139, -0.042)), (0.052, 0.004, 0.003), 0.001, 1)
    for sx in (-1.0, 1.0):
        add_rounded_box(
            bm_vents,
            Vector((sx * 0.036, 0.072, 0.126)),
            (0.028, 0.044, 0.015),
            0.004,
            2,
            Matrix.Rotation(math.radians(-38.0), 4, "X"),
        )

    objs = [
        finalize_object("HelmetShell", bm_shell, mat_shell, smooth=True, edge_split_deg=68.0, auto_uv_scale=None),
        finalize_object("HelmetAccent", bm_accent, mat_accent, smooth=True, edge_split_deg=52.0, auto_uv_scale=4.0),
        finalize_object("HelmetDarkTrim", bm_dark, mat_dark_livery, smooth=True, edge_split_deg=52.0, auto_uv_scale=4.0),
        finalize_object("HelmetLiner", bm_liner, mat_liner, smooth=True, edge_split_deg=68.0, auto_uv_scale=None),
        finalize_object("HelmetGasket", bm_gasket, mat_rubber, smooth=True, edge_split_deg=60.0, auto_uv_scale=None),
        finalize_object("HelmetVents", bm_vents, mat_rubber, smooth=True, edge_split_deg=44.0, auto_uv_scale=8.0),
        finalize_object("HelmetVisor", bm_visor, mat_visor, smooth=True, edge_split_deg=68.0, auto_uv_scale=None),
        finalize_object("HelmetHardware", bm_metal, mat_metal, smooth=True, edge_split_deg=38.0, auto_uv_scale=6.0),
    ]
    joined = join_objects(objs, obj_name)
    export_selected_glb(filename, [joined])
