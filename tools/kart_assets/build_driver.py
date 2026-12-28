"""
Realistic seated human pilot & motorsport gear asset builders for Indoor Karting POV (.glb assets).
All limb segments use a uniform, seamless matte Nomex twill fabric with integrated rounded
joint domes (zero exposed mechanical cuffs, ball-joint collars, or contrast grid lines).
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

# Shared solid matte Nomex colorway (matches textures.make_suit_pbr_textures default).
_NOMEX_BASE_RGB = (0.105, 0.112, 0.126)


def _make_nomex_suit_mat(name="DriverNomexSuit", base_rgb=_NOMEX_BASE_RGB, size=512):
    tex = make_suit_pbr_textures(f"Tex_{name}", size=size, base_rgb=base_rgb)
    return make_mat(
        name,
        base_rgb,
        metallic=0.0,
        roughness=0.86,
        sheen=0.28,
        sheen_roughness=0.72,
        image=tex["albedo"],
        normal_image=tex["normal"],
        normal_strength=0.68,
        orm_image=tex["orm"],
        image_extension="REPEAT",
    )


def _make_suede_mat(name, base_rgb=(0.056, 0.060, 0.068), rough_base=0.80, perforated=False):
    tex = make_leather_pbr_textures(
        f"Tex_{name}",
        size=256,
        base_rgb=base_rgb,
        rough_base=rough_base,
        perforated=perforated,
        suede=not perforated,
    )
    return make_mat(
        name,
        base_rgb,
        metallic=0.0,
        roughness=rough_base,
        sheen=0.18 if not perforated else 0.0,
        sheen_roughness=0.68,
        image=tex["albedo"],
        normal_image=tex["normal"],
        normal_strength=1.05,
        orm_image=tex["orm"],
        image_extension="REPEAT",
    )


def _make_plastic_mat(name, base_rgb=(0.048, 0.051, 0.058), rough_base=0.74, coat=0.0):
    tex = make_plastic_grain_pbr_textures(
        f"Tex_{name}",
        size=256,
        base_rgb=base_rgb,
        rough_base=rough_base,
        grain_amp=0.018,
        normal_strength=1.15,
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


def _make_metal_mat(name, base_rgb=(0.24, 0.26, 0.30), metallic=0.86, rough_base=0.34):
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

    # Proximal hemispherical dome (y < 0), smoothly tangent to the shaft at y = 0.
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

    # Interior anatomical shaft rings (skip exact endpoints to avoid welded duplicates).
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
        # Distal hemispherical dome (y > length) nests smoothly inside the child/parent socket.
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
        # Soft folded cloth hem cuff (receives glove wrist or karting boot collar cleanly).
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


def build_driver_torso():
    """
    Seated/slightly forward-leaning torso & pelvis in uniform matte Nomex.
    Pivot at pelvis/hip centerline (0, 0, 0); fits inside the 0.298 m kart seat bolsters.
    """
    clear_scene()
    mat_suit = _make_nomex_suit_mat("DriverNomexSuit", base_rgb=_NOMEX_BASE_RGB)
    mat_trim = _make_nomex_suit_mat("DriverSuitPlacket", base_rgb=(0.088, 0.094, 0.106), size=256)
    mat_bala = _make_suede_mat("DriverBalaclava", base_rgb=(0.044, 0.046, 0.052), rough_base=0.88)
    mat_metal = _make_metal_mat("DriverZipPull", base_rgb=(0.20, 0.22, 0.25), metallic=0.84, rough_base=0.38)

    bm_suit = bmesh.new()
    bm_seam = bmesh.new()
    bm_bala = bmesh.new()
    bm_metal = bmesh.new()

    segs = 40
    # Cross-section stations: (z, rx_width, ry_depth, y_center_shift, chest_flat, shoulder_sq, back_hollow)
    torso_stations = [
        (-0.078, 0.086, 0.074, -0.012, 0.00, 0.00, 0.00),
        (-0.062, 0.124, 0.096, -0.008, 0.02, 0.00, 0.01),
        (-0.028, 0.140, 0.108, -0.004, 0.04, 0.00, 0.02),
        (0.018, 0.142, 0.109, 0.000, 0.04, 0.00, 0.02),
        (0.082, 0.136, 0.104, 0.004, 0.04, 0.00, 0.03),
        (0.145, 0.132, 0.102, 0.006, 0.03, 0.00, 0.04),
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
        # Slight natural ergonomic forward lean above lumbar
        def _shape(a, cf=c_flat, ss=sh_sq, bh=bk_hol):
            sa = math.sin(a)
            ca = math.cos(a)
            front = max(0.0, sa)
            back = max(0.0, -sa)
            # Subtle pectoral/rib front contour, deltoid broadening, and lumbar hollow
            pect = cf * (front ** 2) * (0.4 + 0.6 * (ca ** 2))
            delt = ss * (abs(ca) ** 4)
            spine = -bh * (back ** 3) * (1.0 - abs(ca))
            crease = 0.006 * math.sin(2.0 * a) ** 2 if z < 0.22 else 0.0
            return 1.0 + pect + delt + spine - crease

        sections.append(
            make_oval_ring(
                Vector((0.0, yc, z)),
                rx,
                ry,
                segs=segs,
                axis="Z",
                harmonic_fn=_shape,
            )
        )

    add_lofted_tube(
        bm_suit,
        sections,
        uv_scale_u=4.0,
        uv_scale_v=4.4,
        cap_start=True,
        cap_end=True,
        arc_length_v=True,
    )

    # Integrated rounded deltoid shoulder sockets in identical matte Nomex (eliminates gaps).
    for sx in (-1.0, 1.0):
        sh_secs = []
        for k in range(8):
            t = k / 7.0
            x_pos = sx * (0.150 + t * 0.056)
            r_yz = 0.076 * math.cos(t * math.pi * 0.36)
            r_x_z = 0.068 * math.cos(t * math.pi * 0.36)
            z_pos = 0.432 - t * 0.014
            sh_secs.append(
                make_oval_ring(
                    Vector((x_pos, 0.016, z_pos)),
                    r_x_z,
                    r_yz,
                    segs=28,
                    axis="X",
                )
            )
        add_lofted_tube(
            bm_suit,
            sh_secs,
            uv_scale_u=2.0,
            uv_scale_v=5.8,
            cap_start=False,
            cap_end=True,
            arc_length_v=True,
        )

    # Low-profile padded matte racing suit collar wrapped cleanly around neck base.
    col_secs = [
        make_oval_ring(Vector((0.0, 0.008, 0.502)), 0.088, 0.082, segs=32, axis="Z"),
        make_oval_ring(Vector((0.0, 0.008, 0.518)), 0.086, 0.081, segs=32, axis="Z"),
        make_oval_ring(Vector((0.0, 0.009, 0.538)), 0.081, 0.078, segs=32, axis="Z"),
        make_oval_ring(Vector((0.0, 0.009, 0.542)), 0.071, 0.070, segs=32, axis="Z"),
        make_oval_ring(Vector((0.0, 0.009, 0.514)), 0.068, 0.068, segs=32, axis="Z"),
    ]
    add_lofted_tube(
        bm_suit,
        col_secs,
        uv_scale_u=2.0,
        uv_scale_v=5.8,
        cap_start=False,
        cap_end=False,
        arc_length_v=True,
    )

    # Breathable dark Nomex balaclava neck shaft extending up inside the helmet base.
    bala_secs = [
        make_oval_ring(Vector((0.0, 0.008, 0.488)), 0.065, 0.065, segs=28, axis="Z"),
        make_oval_ring(Vector((0.0, 0.010, 0.542)), 0.059, 0.061, segs=28, axis="Z"),
        make_oval_ring(Vector((0.0, 0.012, 0.596)), 0.057, 0.060, segs=28, axis="Z"),
        make_oval_ring(Vector((0.0, 0.012, 0.618)), 0.044, 0.048, segs=28, axis="Z"),
    ]
    add_lofted_tube(
        bm_bala,
        bala_secs,
        uv_scale_u=2.0,
        uv_scale_v=6.0,
        cap_start=False,
        cap_end=True,
        arc_length_v=True,
    )

    # Same-tone concealed front zipper storm flap + soft belt tab + matte collar strap.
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
            bm_seam,
            Vector((0.0, ym, zm)),
            (0.022, 0.007, math.hypot(dy, dz) + 0.004),
            0.0022,
            2,
            Matrix.Rotation(tilt, 4, "X"),
        )
    # Soft matte collar Velcro tab (low profile, monochrome).
    add_rounded_box(bm_seam, Vector((0.016, 0.088, 0.522)), (0.044, 0.008, 0.026), 0.003, 2)
    # Subtle matte zipper pull tab just below collar.
    add_rounded_box(bm_metal, Vector((0.0, 0.102, 0.488)), (0.009, 0.004, 0.018), 0.0012, 1)

    objs = [
        finalize_object("DriverTorsoSuit", bm_suit, mat_suit, smooth=True, edge_split_deg=72.0, auto_uv_scale=None),
        finalize_object("DriverTorsoPlacket", bm_seam, mat_trim, smooth=True, edge_split_deg=60.0, auto_uv_scale=6.0),
        finalize_object("DriverBalaclava", bm_bala, mat_bala, smooth=True, edge_split_deg=70.0, auto_uv_scale=None),
        finalize_object("DriverZipPull", bm_metal, mat_metal, smooth=True, edge_split_deg=42.0, auto_uv_scale=8.0),
    ]
    joined = join_objects(objs, "DriverTorso")
    export_selected_glb("driver_torso.glb", [joined])


def build_driver_upper_arm():
    """Uniform matte Nomex upper arm: shoulder pivot (0, 0, 0) to elbow (0, 0.295, 0)."""
    clear_scene()
    mat_suit = _make_nomex_suit_mat("DriverNomexSuit", base_rgb=_NOMEX_BASE_RGB)

    length = 0.295
    stations = [
        (0.00, 0.056, 0.056, 0.000),
        (0.10, 0.057, 0.058, 0.001),
        (0.24, 0.054, 0.057, 0.002),
        (0.42, 0.051, 0.056, 0.003),
        (0.58, 0.049, 0.054, 0.002),
        (0.76, 0.046, 0.049, 0.001),
        (0.90, 0.044, 0.046, 0.000),
        (1.00, 0.043, 0.044, 0.000),
    ]

    def _arm_harm(a, t_val):
        # Gentle bicep anterior fullness and subtle triceps flattening
        bicep = 0.055 * math.exp(-((t_val - 0.42) / 0.24) ** 2) * max(0.0, math.sin(a)) ** 2
        fold = -0.025 * math.exp(-((t_val - 0.88) / 0.08) ** 2) * max(0.0, math.sin(a)) ** 2
        return 1.0 + bicep + fold

    bm_suit = bmesh.new()
    _add_anatomical_limb(
        bm_suit,
        length=length,
        shaft_stations=stations,
        proximal_dome_len=0.052,
        distal_dome_len=0.042,
        segs=36,
        dome_steps=6,
        uv_scale_u=2.0,
        uv_scale_v=6.2,
        cap_distal=True,
        harmonic_fn=_arm_harm,
    )
    obj = finalize_object("DriverUpperArm", bm_suit, mat_suit, smooth=True, edge_split_deg=72.0, auto_uv_scale=None)
    export_selected_glb("driver_upper_arm.glb", [obj])


def build_driver_forearm():
    """Uniform matte Nomex forearm: elbow pivot (0, 0, 0) to wrist cuff (0, 0.265, 0)."""
    clear_scene()
    mat_suit = _make_nomex_suit_mat("DriverNomexSuit", base_rgb=_NOMEX_BASE_RGB)

    length = 0.265
    stations = [
        (0.00, 0.044, 0.044, 0.000),
        (0.14, 0.047, 0.048, 0.001),
        (0.28, 0.046, 0.046, 0.001),
        (0.46, 0.042, 0.041, 0.000),
        (0.66, 0.037, 0.035, 0.000),
        (0.84, 0.034, 0.032, 0.000),
        (1.00, 0.033, 0.031, 0.000),
    ]

    def _forearm_harm(a, t_val):
        muscle = 0.045 * math.exp(-((t_val - 0.22) / 0.16) ** 2) * (math.sin(a) ** 2)
        flat_wrist = -0.045 * t_val * (math.cos(a) ** 2)
        return 1.0 + muscle + flat_wrist

    bm_suit = bmesh.new()
    _add_anatomical_limb(
        bm_suit,
        length=length,
        shaft_stations=stations,
        proximal_dome_len=0.040,
        distal_dome_len=0.018,
        segs=36,
        dome_steps=6,
        uv_scale_u=1.0,
        uv_scale_v=4.6,
        cap_distal=False,
        distal_open_flare=0.0022,
        harmonic_fn=_forearm_harm,
    )
    obj = finalize_object("DriverForearm", bm_suit, mat_suit, smooth=True, edge_split_deg=72.0, auto_uv_scale=None)
    export_selected_glb("driver_forearm.glb", [obj])


def build_driver_glove(side_sign=1.0, filename="driver_glove_r.glb"):
    """
    Ergonomic steering-wheel gripping karting glove (wrist pivot at 0,0,0, extending +Y).
    `side_sign = -1.0` for left hand, `+1.0` for right hand (back of hand faces +side_sign*X).
    """
    clear_scene()
    s = 1.0 if side_sign >= 0.0 else -1.0

    mat_cuff = _make_nomex_suit_mat("DriverNomexSuit", base_rgb=_NOMEX_BASE_RGB)
    mat_glove = _make_suede_mat("GloveBackLeather", base_rgb=(0.060, 0.064, 0.072), rough_base=0.66, perforated=True)
    mat_palm = _make_suede_mat("GlovePalmSuede", base_rgb=(0.048, 0.050, 0.056), rough_base=0.84, perforated=False)
    mat_pad = _make_plastic_mat("GloveKnucklePad", base_rgb=(0.054, 0.056, 0.064), rough_base=0.62, coat=0.08)

    bm_cuff = bmesh.new()
    bm_glove = bmesh.new()
    bm_palm = bmesh.new()
    bm_pad = bmesh.new()

    # Concealed Nomex wrist transition cuff (tucks smoothly inside forearm sleeve, no dark ring).
    cuff_secs = [
        make_oval_ring(Vector((0.0, -0.042, 0.0)), 0.029, 0.028, segs=24, axis="Y"),
        make_oval_ring(Vector((0.0, -0.018, 0.0)), 0.030, 0.029, segs=24, axis="Y"),
        make_oval_ring(Vector((0.0, 0.004, 0.0)), 0.030, 0.030, segs=24, axis="Y"),
        make_oval_ring(Vector((0.0, 0.016, 0.0)), 0.027, 0.028, segs=24, axis="Y"),
    ]
    add_lofted_tube(bm_cuff, cuff_secs, uv_scale_u=1.0, uv_scale_v=4.6, cap_start=True, cap_end=True, arc_length_v=True)

    # Metacarpal palm body widening from wrist toward steering-wheel knuckles.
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
        # Subtle outward backhand curve away from rim center.
        x_shift = s * (0.002 + 0.003 * max(0.0, (yp - 0.03) / 0.07))
        palm_secs.append(make_oval_ring(Vector((x_shift, yp, zc)), rx, rz, segs=28, axis="Y"))
    add_lofted_tube(bm_glove, palm_secs, uv_scale_u=2.0, uv_scale_v=6.0, cap_start=True, cap_end=True, arc_length_v=True)

    # Inner high-grip matte suede palm reinforcement wrapping the wheel contact arc.
    add_rounded_box(
        bm_palm,
        Vector((-s * 0.0155, 0.064, 0.001)),
        (0.006, 0.058, 0.066),
        0.0022,
        2,
    )

    # Four anatomically spaced curled fingers wrapped cleanly around a ~0.020 m wheel rim.
    # (z_offset, knuckle_y, base_radius, curl_scale)
    finger_specs = [
        (0.0315, 0.094, 0.0092, 0.96),   # Index
        (0.0110, 0.099, 0.0095, 1.04),   # Middle
        (-0.0100, 0.095, 0.0090, 0.99),  # Ring
        (-0.0300, 0.088, 0.0078, 0.85),  # Pinky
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

    # Opposing thumb resting naturally across top-inner rim contour.
    thumb_pts = [
        Vector((-s * 0.004, 0.034, 0.032)),
        Vector((-s * 0.012, 0.060, 0.046)),
        Vector((-s * 0.026, 0.084, 0.052)),
        Vector((-s * 0.038, 0.104, 0.046)),
        Vector((-s * 0.043, 0.114, 0.038)),
    ]
    thumb_r = [0.0125, 0.0112, 0.0102, 0.0092, 0.0064]
    add_swept_tube(bm_glove, thumb_pts, thumb_r, segments=16, cap=True, uv_scale_u=1.0, uv_scale_v=9.0)

    # Low-profile matte molded backhand knuckle protection & subtle wrist strap tab.
    add_rounded_box(
        bm_pad,
        Vector((s * 0.019, 0.086, 0.002)),
        (0.0085, 0.024, 0.074),
        0.0038,
        2,
    )
    add_rounded_box(
        bm_pad,
        Vector((s * 0.020, 0.014, 0.000)),
        (0.007, 0.020, 0.048),
        0.0025,
        2,
    )

    objs = [
        finalize_object("GloveNomexCuff", bm_cuff, mat_cuff, smooth=True, edge_split_deg=72.0, auto_uv_scale=None),
        finalize_object("GloveBody", bm_glove, mat_glove, smooth=True, edge_split_deg=66.0, auto_uv_scale=None),
        finalize_object("GlovePalm", bm_palm, mat_palm, smooth=True, edge_split_deg=60.0, auto_uv_scale=7.0),
        finalize_object("GlovePads", bm_pad, mat_pad, smooth=True, edge_split_deg=50.0, auto_uv_scale=7.5),
    ]
    joined = join_objects(objs, f"DriverGlove_{'R' if s > 0 else 'L'}")
    export_selected_glb(filename, [joined])


def build_driver_thigh():
    """Uniform matte Nomex thigh: hip pivot (0, 0, 0) to knee (0, 0.435, 0)."""
    clear_scene()
    mat_suit = _make_nomex_suit_mat("DriverNomexSuit", base_rgb=_NOMEX_BASE_RGB)

    length = 0.435
    # Sized so dual thighs fit inside the 0.298 m seat bolsters & clear the center fuel tank.
    stations = [
        (0.00, 0.066, 0.072, 0.000),
        (0.10, 0.068, 0.074, 0.002),
        (0.24, 0.068, 0.074, 0.004),
        (0.40, 0.066, 0.070, 0.004),
        (0.58, 0.063, 0.066, 0.003),
        (0.76, 0.059, 0.061, 0.002),
        (0.90, 0.056, 0.058, 0.001),
        (1.00, 0.055, 0.056, 0.000),
    ]

    def _thigh_harm(a, t_val):
        quad = 0.045 * math.exp(-((t_val - 0.36) / 0.25) ** 2) * max(0.0, math.sin(a)) ** 2
        ham = 0.030 * math.exp(-((t_val - 0.32) / 0.24) ** 2) * max(0.0, -math.sin(a)) ** 2
        return 1.0 + quad + ham

    bm_suit = bmesh.new()
    _add_anatomical_limb(
        bm_suit,
        length=length,
        shaft_stations=stations,
        proximal_dome_len=0.066,
        distal_dome_len=0.052,
        segs=36,
        dome_steps=6,
        uv_scale_u=2.0,
        uv_scale_v=4.4,
        cap_distal=True,
        harmonic_fn=_thigh_harm,
    )
    obj = finalize_object("DriverThigh", bm_suit, mat_suit, smooth=True, edge_split_deg=72.0, auto_uv_scale=None)
    export_selected_glb("driver_thigh.glb", [obj])


def build_driver_calf():
    """Uniform matte Nomex lower leg: knee pivot (0, 0, 0) to ankle cuff (0, 0.410, 0)."""
    clear_scene()
    mat_suit = _make_nomex_suit_mat("DriverNomexSuit", base_rgb=_NOMEX_BASE_RGB)

    length = 0.410
    stations = [
        (0.00, 0.055, 0.056, 0.000),
        (0.12, 0.057, 0.059, -0.002),
        (0.26, 0.059, 0.062, -0.004),
        (0.42, 0.055, 0.058, -0.003),
        (0.60, 0.048, 0.050, -0.001),
        (0.78, 0.042, 0.043, 0.000),
        (0.92, 0.039, 0.040, 0.000),
        (1.00, 0.039, 0.040, 0.000),
    ]

    def _calf_harm(a, t_val):
        gastroc = 0.068 * math.exp(-((t_val - 0.28) / 0.17) ** 2) * max(0.0, -math.sin(a)) ** 2
        shin = -0.025 * (math.sin(a) ** 2) * max(0.0, t_val - 0.2)
        return 1.0 + gastroc + shin

    bm_suit = bmesh.new()
    _add_anatomical_limb(
        bm_suit,
        length=length,
        shaft_stations=stations,
        proximal_dome_len=0.052,
        distal_dome_len=0.022,
        segs=36,
        dome_steps=6,
        uv_scale_u=2.0,
        uv_scale_v=6.2,
        cap_distal=False,
        distal_open_flare=0.0032,
        harmonic_fn=_calf_harm,
    )
    obj = finalize_object("DriverCalf", bm_suit, mat_suit, smooth=True, edge_split_deg=72.0, auto_uv_scale=None)
    export_selected_glb("driver_calf.glb", [obj])


def build_driver_shoe(side_sign=1.0, filename="driver_shoe_r.glb"):
    """
    Low-profile FIA-style karting boot. Standing orientation (+Y forward toe, +Z up,
    ankle pivot at (0, 0, 0), sole contact at z = -0.082 m).
    """
    clear_scene()
    s = 1.0 if side_sign >= 0.0 else -1.0

    mat_upper = _make_suede_mat("BootSuede", base_rgb=(0.056, 0.060, 0.068), rough_base=0.78)
    mat_sole = _make_plastic_mat("BootRubberSole", base_rgb=(0.042, 0.044, 0.048), rough_base=0.86)
    mat_trim = _make_suede_mat("BootStrapTrim", base_rgb=(0.095, 0.100, 0.112), rough_base=0.70)
    mat_cuff = _make_nomex_suit_mat("DriverNomexSuit", base_rgb=_NOMEX_BASE_RGB)

    bm_upper = bmesh.new()
    bm_sole = bmesh.new()
    bm_trim = bmesh.new()
    bm_laces = bmesh.new()
    bm_cuff = bmesh.new()

    # Contoured racing outsole footprint (slight natural forefoot asymmetry).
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
    # Rounded karting heel rocker cup wrapping up the back of the heel for pedal pivot wear.
    add_rounded_box(
        bm_sole,
        Vector((0.0, -0.068, -0.054)),
        (0.066, 0.018, 0.042),
        0.007,
        2,
    )

    # Lofted boot upper from heel (-0.068) to rounded toe box (+0.204).
    # (y, half_width, z_bottom, z_top)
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
            # Flatten bottom slightly to seat solidly into outsole while keeping rounded instep.
            z_off = sa * rz * (0.88 if sa < 0.0 else 1.0)
            if sa < -0.25:
                z_off = max(-rz, z_off * 1.12)
            ring.append(Vector((ca * rx, yb, zc + z_off)))
        upper_secs.append(ring)
    add_lofted_tube(bm_upper, upper_secs, uv_scale_u=2.0, uv_scale_v=6.0, cap_start=True, cap_end=True, arc_length_v=True)

    # Raised padded ankle collar shaft + soft matte Nomex inner sock cuff.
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

    # Diagonal Velcro ankle strap, suede side abrasion guard, and toe bumper trim.
    add_rounded_box(
        bm_trim,
        Vector((0.0, 0.024, 0.015)),
        (0.088, 0.026, 0.012),
        0.004,
        2,
        Matrix.Rotation(math.radians(24.0), 4, "X"),
    )
    add_rounded_box(bm_trim, Vector((s * 0.044, 0.125, -0.048)), (0.008, 0.088, 0.024), 0.003, 2)
    add_rounded_box(bm_trim, Vector((-s * 0.044, 0.125, -0.048)), (0.008, 0.088, 0.024), 0.003, 2)

    # Low-profile cross-lacing ridges across instep tongue.
    for ly, lz, lw in ((0.062, -0.004, 0.026), (0.086, -0.014, 0.028), (0.110, -0.022, 0.026)):
        pts = [
            Vector((-lw, ly, lz - 0.005)),
            Vector((0.0, ly + 0.004, lz + 0.002)),
            Vector((lw, ly, lz - 0.005)),
        ]
        add_swept_tube(bm_laces, pts, 0.0030, segments=8, cap=True)

    objs = [
        finalize_object("BootUpper", bm_upper, mat_upper, smooth=True, edge_split_deg=66.0, auto_uv_scale=None),
        finalize_object("BootSole", bm_sole, mat_sole, smooth=True, edge_split_deg=48.0, auto_uv_scale=6.5),
        finalize_object("BootTrim", bm_trim, mat_trim, smooth=True, edge_split_deg=56.0, auto_uv_scale=7.0),
        finalize_object("BootLaces", bm_laces, mat_trim, smooth=True, edge_split_deg=62.0, auto_uv_scale=None),
        finalize_object("BootNomexCuff", bm_cuff, mat_cuff, smooth=True, edge_split_deg=72.0, auto_uv_scale=None),
    ]
    joined = join_objects(objs, f"DriverShoe_{'R' if s > 0 else 'L'}")
    export_selected_glb(filename, [joined])


def _helmet_radius_at(z):
    """Returns (rx, ry, y_center) for the aerodynamic full-face karting helmet shell."""
    # z spans [-0.104, +0.156].
    if z <= 0.025:
        u = (z - 0.025) / 0.130  # [-1 .. 0]
        base = math.sqrt(max(0.06, 1.0 - 0.72 * (u ** 2)))
        rx = 0.116 * base
        ry = 0.138 * base + 0.012 * max(0.0, -u)
        yc = -0.006 + 0.020 * max(0.0, -u)  # Chin bar juts forward smoothly.
    else:
        u = (z - 0.025) / 0.132  # [0 .. 1]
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
        u0, u1 = i / float(segs_u), (i + 1) / float(segs_u)
        fb = bm.faces.new((in_grid[0][i], in_grid[0][i + 1], out_grid[0][i + 1], out_grid[0][i]))
        for lp in fb.loops:
            lp[uv_layer].uv = (u0, 0.0)
        ft = bm.faces.new((out_grid[-1][i], out_grid[-1][i + 1], in_grid[-1][i + 1], in_grid[-1][i]))
        for lp in ft.loops:
            lp[uv_layer].uv = (u1, 1.0)

    for j in range(segs_v):
        v0, v1 = j / float(segs_v), (j + 1) / float(segs_v)
        fr = bm.faces.new((in_grid[j][0], out_grid[j][0], out_grid[j + 1][0], in_grid[j + 1][0]))
        for lp in fr.loops:
            lp[uv_layer].uv = (0.0, v0)
        fl = bm.faces.new((out_grid[j][-1], in_grid[j][-1], in_grid[j + 1][-1], out_grid[j + 1][-1]))
        for lp in fl.loops:
            lp[uv_layer].uv = (1.0, v1)


def _build_helmet_stripe_ribbon(bm, z_start=0.088, z_end=0.155, half_width=0.022, thick=0.0018, steps=26):
    """Builds a sleek raised paint stripe running from the brow over the crown to the rear tail."""
    pts = []
    # Front brow upward over crown apex and back down rear shell
    for k in range(steps + 1):
        t = k / float(steps)
        phi = t * math.pi  # 0 = front (+Y), pi/2 = top (+Z), pi = rear (-Y)
        z = 0.086 + 0.071 * math.sin(phi)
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


def build_driver_helmet(
    filename="driver_helmet.glb",
    shell_rgb=(0.90, 0.92, 0.94),
    accent_rgb=(0.78, 0.10, 0.11),
    visor_tint=(0.05, 0.07, 0.10),
    obj_name="DriverHelmet",
):
    """
    Full-face aerodynamic motorsport karting helmet (reusable for player replay & AI opponents).
    Pivot at skull/neck joint (0, 0, 0), facing +Y forward, +Z up.
    """
    clear_scene()

    mat_shell = make_mat(
        "HelmetShell",
        shell_rgb,
        metallic=0.14,
        roughness=0.18,
        coat=0.92,
        coat_roughness=0.05,
    )
    mat_accent = make_mat(
        "HelmetAccent",
        accent_rgb,
        metallic=0.22,
        roughness=0.20,
        coat=0.88,
        coat_roughness=0.06,
    )
    mat_visor = make_mat(
        "HelmetVisor",
        visor_tint,
        metallic=0.45,
        roughness=0.05,
        coat=1.0,
        coat_roughness=0.02,
    )
    mat_rubber = _make_plastic_mat("HelmetRubberTrim", base_rgb=(0.044, 0.046, 0.052), rough_base=0.76)
    mat_liner = _make_suede_mat("HelmetInnerLiner", base_rgb=(0.042, 0.044, 0.050), rough_base=0.90)
    mat_metal = _make_metal_mat("HelmetPivotMetal", base_rgb=(0.72, 0.75, 0.80), metallic=0.92, rough_base=0.22)

    bm_shell = bmesh.new()
    bm_stripe = bmesh.new()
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
            # Subtle aerodynamic rear tail extension
            rear_ext = 0.095 * max(0.0, -sa) ** 3 * math.exp(-((zv - 0.010) / 0.075) ** 2)
            # Recessed eye-port backing so separate curved visor sits proud cleanly
            recess = -0.075 * max(0.0, sa - 0.25) / 0.75 if (port and sa > 0.25) else 0.0
            return 1.0 + rear_ext + recess

        shell_secs.append(make_oval_ring(Vector((0.0, yc, z)), rx, ry, segs=segs, axis="Z", harmonic_fn=_h_shape))

    add_lofted_tube(bm_shell, shell_secs, uv_scale_u=1.0, uv_scale_v=1.0, cap_start=True, cap_end=True, arc_length_v=True)

    # Dark inner padded EPS/Nomex shell + contoured neck roll at helmet base.
    liner_secs = []
    for z in (-0.096, -0.078, -0.032, 0.028, 0.086, 0.124):
        rx, ry, yc = _helmet_radius_at(z)
        liner_secs.append(make_oval_ring(Vector((0.0, yc, z)), rx * 0.88, ry * 0.88, segs=32, axis="Z"))
    add_lofted_tube(bm_liner, liner_secs, uv_scale_u=2.0, uv_scale_v=4.0, cap_start=True, cap_end=True, arc_length_v=True)

    neck_pts = []
    for k in range(28):
        a = 2.0 * math.pi * k / 28
        neck_pts.append(Vector((math.cos(a) * 0.076, -0.002 + math.sin(a) * 0.094, -0.098)))
    add_swept_tube(bm_gasket, neck_pts, 0.015, segments=12, closed=True, cap=False)

    # Curved rubber eye-port seal surround tracing top and bottom lips of visor opening.
    for z_lip in (0.006, 0.082):
        rx, ry, yc = _helmet_radius_at(z_lip)
        lip_pts = []
        for k in range(21):
            ang = (math.pi * 0.5 - 1.06) + (2.12 * k / 20.0)
            lip_pts.append(Vector(((rx + 0.0018) * math.cos(ang), yc + (ry + 0.0018) * math.sin(ang), z_lip)))
        add_swept_tube(bm_gasket, lip_pts, 0.0044, segments=10, cap=True)

    # Curved tinted polycarbonate visor shield.
    _build_visor_shell(bm_visor, z_bot=0.006, z_top=0.082, segs_u=28, segs_v=8, thickness=0.0032)

    # Anodized circular visor side pivot hinges & tear-off posts.
    rx_p, ry_p, yc_p = _helmet_radius_at(0.044)
    for sx in (-1.0, 1.0):
        ang = math.pi * 0.5 - sx * 1.12
        nx, ny = math.cos(ang), math.sin(ang)
        p_in = Vector(((rx_p - 0.001) * nx, yc_p + (ry_p - 0.001) * ny, 0.044))
        p_out = Vector(((rx_p + 0.0085) * nx, yc_p + (ry_p + 0.0085) * ny, 0.044))
        add_tube_between(bm_metal, p_in, p_out, 0.0165, 0.0152, 22)
        add_tube_between(bm_gasket, p_out - Vector((nx, ny, 0.0)) * 0.002, p_out + Vector((nx, ny, 0.0)) * 0.0018, 0.0085, 0.0080, 16)
        # Tear-off mounting pin near outer front edge of visor
        ang_t = math.pi * 0.5 - sx * 0.80
        tp0 = Vector(((rx_p + 0.003) * math.cos(ang_t), yc_p + (ry_p + 0.003) * math.sin(ang_t), 0.056))
        tp1 = tp0 + Vector((math.cos(ang_t) * 0.0055, math.sin(ang_t) * 0.0055, 0.0))
        add_tube_between(bm_metal, tp0, tp1, 0.0026, 0.0022, 10)

    # Painted center aero racing stripe + low-profile rear ducktail spoiler.
    _build_helmet_stripe_ribbon(bm_stripe, z_start=0.088, z_end=0.155, half_width=0.022, thick=0.0018, steps=28)
    add_rounded_box(
        bm_stripe,
        Vector((0.0, -0.132, 0.092)),
        (0.118, 0.046, 0.016),
        0.005,
        2,
        Matrix.Rotation(math.radians(28.0), 4, "X"),
    )

    # Chin intake vent slot & dual brow air scoops.
    add_rounded_box(bm_vents, Vector((0.0, 0.128, -0.044)), (0.068, 0.018, 0.020), 0.004, 2)
    for sx in (-1.0, 1.0):
        add_rounded_box(
            bm_vents,
            Vector((sx * 0.036, 0.072, 0.126)),
            (0.026, 0.040, 0.014),
            0.004,
            2,
            Matrix.Rotation(math.radians(-38.0), 4, "X"),
        )

    objs = [
        finalize_object("HelmetShell", bm_shell, mat_shell, smooth=True, edge_split_deg=68.0, auto_uv_scale=None),
        finalize_object("HelmetAccent", bm_stripe, mat_accent, smooth=True, edge_split_deg=52.0, auto_uv_scale=4.0),
        finalize_object("HelmetLiner", bm_liner, mat_liner, smooth=True, edge_split_deg=68.0, auto_uv_scale=None),
        finalize_object("HelmetGasket", bm_gasket, mat_rubber, smooth=True, edge_split_deg=60.0, auto_uv_scale=None),
        finalize_object("HelmetVents", bm_vents, mat_rubber, smooth=True, edge_split_deg=44.0, auto_uv_scale=8.0),
        finalize_object("HelmetVisor", bm_visor, mat_visor, smooth=True, edge_split_deg=68.0, auto_uv_scale=None),
        finalize_object("HelmetHardware", bm_metal, mat_metal, smooth=True, edge_split_deg=38.0, auto_uv_scale=6.0),
    ]
    joined = join_objects(objs, obj_name)
    export_selected_glb(filename, [joined])
