"""
AI opponent kart (complete assembled chassis + seated human pilot) and indoor trackside
prop asset builders for Indoor Karting POV (.glb assets).
Compatible with Blender 3.6, 4.x, and 5.x (incl. Blender 5.3.1).
"""

import math

import bmesh
from mathutils import Matrix, Vector

from .build_driver import (
    _build_helmet_stripe_ribbon,
    _build_visor_shell,
    _helmet_radius_at,
)
from .build_kart import (
    _build_engine_and_drivetrain,
    _build_floor_and_seat,
    _build_perimeter_bumper_xy,
    _build_rear_axle_and_brakes,
    _build_tubular_frame,
)
from .geom_utils import (
    add_bolt_ring,
    add_extruded_polygon,
    add_lathe_profile,
    add_lofted_tube,
    add_rounded_box,
    add_swept_band,
    add_swept_tube,
    add_torus,
    add_tube_between,
    add_uv_plate,
    build_slick_tire_profile_with_uv,
    make_oval_ring,
)
from .scene_utils import (
    clear_scene,
    export_selected_glb,
    finalize_object,
    join_objects,
    make_mat,
)
from .textures import (
    TIRE_V_TREAD_HALF,
    make_barrel_pbr_textures,
    make_barrier_tire_pbr_textures,
    make_brake_disc_pbr_textures,
    make_brushed_metal_pbr_textures,
    make_carbon_pbr_textures,
    make_leather_pbr_textures,
    make_number_plate_texture,
    make_plastic_grain_pbr_textures,
    make_slick_tire_pbr_textures,
    make_suit_pbr_textures,
)


def _make_pbr_metal(name, base_rgb, metallic, rough_base, size=256, radial=False):
    tex = make_brushed_metal_pbr_textures(
        f"Tex_{name}",
        size=size,
        base_rgb=base_rgb,
        metallic=metallic,
        rough_base=rough_base,
        radial=radial,
    )
    return make_mat(
        name,
        base_rgb,
        metallic=metallic,
        roughness=rough_base,
        image=tex["albedo"],
        normal_image=tex["normal"],
        normal_strength=0.85,
        orm_image=tex["orm"],
    )


def _make_pbr_plastic(name, base_rgb, rough_base, coat=0.0, coat_roughness=0.18, grain_amp=0.022):
    tex = make_plastic_grain_pbr_textures(
        f"Tex_{name}",
        size=256,
        base_rgb=base_rgb,
        rough_base=rough_base,
        grain_amp=grain_amp,
        normal_strength=1.35,
    )
    return make_mat(
        name,
        base_rgb,
        metallic=0.0,
        roughness=rough_base,
        coat=coat,
        coat_roughness=coat_roughness,
        image=tex["albedo"],
        normal_image=tex["normal"],
        normal_strength=1.0,
        orm_image=tex["orm"],
    )


def _add_wheel_at(bm_tire, bm_rim, bm_hub, bm_bolt, center, outer_r, half_w, is_rear=False, side_sign=1.0):
    """Appends a slick kart wheel positioned at `center` with outer dish facing `side_sign * X`."""
    cx, cy, cz = center.x, center.y, center.z
    r_rim = 0.068 if is_rear else 0.065

    bm_t_loc = bmesh.new()
    full_prof, full_v = build_slick_tire_profile_with_uv(half_w, outer_r, r_rim, tread_v_half=TIRE_V_TREAD_HALF)
    add_lathe_profile(
        bm_t_loc,
        full_prof[:17],
        segs=40,
        axis="X",
        symmetric_tire_uv=True,
        closed=False,
        profile_v=full_v[:17],
    )
    bmesh.ops.translate(bm_t_loc, verts=bm_t_loc.verts, vec=center)
    tmp_mesh = None
    try:
        import bpy
        tmp_mesh = bpy.data.meshes.new("_tmp_opp_tire")
        bm_t_loc.to_mesh(tmp_mesh)
        bm_tire.from_mesh(tmp_mesh)
    finally:
        bm_t_loc.free()
        if tmp_mesh is not None:
            import bpy
            bpy.data.meshes.remove(tmp_mesh, do_unlink=True)

    # Rim barrel
    rim_prof = [
        (-half_w * 0.90, r_rim * 1.04),
        (-half_w * 0.94, r_rim * 0.94),
        (-half_w * 0.25, r_rim * 0.88),
        (half_w * 0.35, r_rim * 0.86),
        (half_w * 0.90, r_rim * 0.96),
        (half_w * 0.94, r_rim * 1.05),
        (half_w * 0.82, r_rim * 1.03),
        (half_w * 0.32, r_rim * 0.92),
        (-half_w * 0.30, r_rim * 0.92),
        (-half_w * 0.82, r_rim * 1.02),
    ]
    bm_r_loc = bmesh.new()
    add_lathe_profile(bm_r_loc, rim_prof, segs=32, axis="X", closed=True, arc_length_v=True)
    if side_sign < 0.0:
        bmesh.ops.rotate(bm_r_loc, verts=bm_r_loc.verts, cent=(0.0, 0.0, 0.0), matrix=Matrix.Rotation(math.pi, 3, "Z"))
    bmesh.ops.translate(bm_r_loc, verts=bm_r_loc.verts, vec=center)
    try:
        import bpy
        tmp_mesh = bpy.data.meshes.new("_tmp_opp_rim")
        bm_r_loc.to_mesh(tmp_mesh)
        bm_rim.from_mesh(tmp_mesh)
    finally:
        bm_r_loc.free()
        if tmp_mesh is not None:
            import bpy
            bpy.data.meshes.remove(tmp_mesh, do_unlink=True)

    dish_x = cx + side_sign * (half_w * 0.20 if is_rear else half_w * 0.12)
    hub_r = 0.030 if is_rear else 0.026
    add_tube_between(bm_rim, Vector((dish_x - side_sign * 0.012, cy, cz)), Vector((dish_x + side_sign * 0.012, cy, cz)), hub_r, hub_r * 0.92, 20)
    for k in range(5):
        ang = k * (2.0 * math.pi / 5.0)
        rot_x = Matrix.Rotation(ang, 4, "X")
        p0 = Vector((dish_x, cy, cz)) + (rot_x @ Vector((0.0, 0.0, hub_r * 0.7)))
        p1 = Vector((dish_x, cy, cz)) + (rot_x @ Vector((0.0, 0.0, r_rim * 0.88)))
        add_tube_between(bm_rim, p0, p1, 0.010, 0.012, 8)
    add_tube_between(bm_hub, Vector((dish_x + side_sign * 0.010, cy, cz)), Vector((dish_x + side_sign * 0.018, cy, cz)), hub_r * 0.84, hub_r * 0.78, 18)
    add_bolt_ring(bm_bolt, Vector((dish_x + side_sign * 0.017, cy, cz)), hub_r * 0.60, 3, 0.0038, side_sign * 0.0045, axis="X", phase=0.2)


def _add_opponent_bodywork(bm_bumper, bm_livery, bm_white, bm_carbon, bm_tank, bm_rubber, bm_num, bm_steel, bm_led):
    """Builds bumper, Nassau fairing, side pods, number plates, fuel tank, and rain light."""
    bumper_xy = _build_perimeter_bumper_xy()
    add_swept_band(bm_bumper, bumper_xy, z_bot=0.070, z_top=0.214, thickness=0.044, closed=True, uv_scale_u=1.6, uv_scale_v=2.2)

    for sx in (-1.0, 1.0):
        add_rounded_box(bm_bumper, Vector((sx * 0.56, -0.82, 0.142)), (0.22, 0.072, 0.148), 0.022, 2)

    nose_rot = Matrix.Rotation(math.radians(-16.0), 4, "X")
    add_rounded_box(bm_livery, Vector((0.0, 0.72, 0.168)), (0.46, 0.24, 0.110), 0.028, 3, nose_rot)
    add_rounded_box(bm_white, Vector((0.0, 0.735, 0.226)), (0.12, 0.19, 0.014), 0.004, 2, nose_rot)

    nassau_tilt = Matrix.Rotation(math.radians(32.0), 4, "X")
    add_extruded_polygon(
        bm_livery,
        [(-0.155, 0.00), (0.155, 0.00), (0.118, 0.34), (-0.118, 0.34)],
        depth_min=-0.028,
        depth_max=0.018,
        axis="Y",
        bevel_width=0.010,
        bevel_segs=2,
        rot_matrix=nassau_tilt,
        offset=(0.0, 0.565, 0.215),
    )
    add_rounded_box(bm_carbon, Vector((0.0, 0.445, 0.515)), (0.22, 0.12, 0.018), 0.005, 2, Matrix.Rotation(math.radians(24.0), 4, "X"))

    add_uv_plate(bm_num, Vector((0.0, 0.525, 0.365)), 0.195, 0.195, normal_axis="+Y", rot_matrix=nassau_tilt)

    for sx in (-1.0, 1.0):
        pod_pts = [
            (sx * 0.45, 0.30),
            (sx * 0.61, 0.26),
            (sx * 0.67, 0.16),
            (sx * 0.67, -0.22),
            (sx * 0.61, -0.32),
            (sx * 0.45, -0.32),
        ]
        add_extruded_polygon(bm_livery, pod_pts, depth_min=0.088, depth_max=0.252, axis="Z", bevel_width=0.022, bevel_segs=2)
        add_rounded_box(bm_bumper, Vector((sx * 0.555, 0.275, 0.165)), (0.11, 0.055, 0.072), 0.010, 2)
        add_rounded_box(bm_white, Vector((sx * 0.565, -0.02, 0.254)), (0.15, 0.40, 0.010), 0.003, 1)
        add_uv_plate(bm_num, Vector((sx * 0.673, -0.02, 0.172)), 0.140, 0.140, normal_axis="+X" if sx > 0.0 else "-X")

    add_rounded_box(bm_tank, Vector((0.0, 0.24, 0.142)), (0.155, 0.22, 0.155), 0.024, 2)
    add_tube_between(bm_bumper, Vector((0.0, 0.22, 0.222)), Vector((0.0, 0.22, 0.256)), 0.026, 0.024, 16)
    add_rounded_box(bm_steel, Vector((0.0, 0.24, 0.190)), (0.162, 0.018, 0.088), 0.003, 1)

    add_rounded_box(bm_bumper, Vector((0.0, -0.946, 0.168)), (0.168, 0.028, 0.056), 0.006, 2)
    add_rounded_box(bm_led, Vector((0.0, -0.961, 0.168)), (0.142, 0.010, 0.034), 0.003, 2)


def _add_opponent_steering_assembly(bm_frame, bm_steel, bm_rubber, bm_white):
    """Adds angled steering shaft and flat-bottomed steering wheel for the opponent kart."""
    p_bot = Vector((0.0, 0.44, 0.14))
    p_top = Vector((0.0, 0.26, 0.56))
    add_tube_between(bm_steel, p_bot, p_top, 0.011, 0.011, 14)

    tilt = Matrix.Rotation(math.radians(-62.0), 4, "X")
    rim_pts = []
    segs = 32
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        x = 0.158 * math.cos(a)
        z = 0.148 * math.sin(a)
        if z > 0.106:
            z = 0.106 + (z - 0.106) * 0.36
        elif z < -0.102:
            z = -0.102 + (z + 0.102) * 0.36
        rim_pts.append(p_top + (tilt @ Vector((x, 0.0, z))))
    add_swept_tube(bm_rubber, rim_pts, 0.016, segments=12, closed=True, cap=False)
    add_tube_between(bm_white, rim_pts[segs // 4 - 1], rim_pts[segs // 4 + 1], 0.0175, 0.0175, 10)
    add_tube_between(bm_frame, p_top + (tilt @ Vector((-0.145, 0.0, -0.01))), p_top + (tilt @ Vector((0.145, 0.0, -0.01))), 0.010, 0.010, 10)
    add_tube_between(bm_frame, p_top, p_top + (tilt @ Vector((0.0, 0.0, -0.105))), 0.010, 0.010, 10)
    return p_top, tilt


def _add_seated_opponent_driver(bm_suit, bm_glove, bm_boot, bm_shell, bm_accent, bm_visor, bm_rubber, wheel_center, wheel_tilt):
    """
    Adds a seated pilot in uniform matte Nomex (continuous swept arms/legs with no ball-joint
    collars or contrast grid lines), gripping the steering wheel and resting boots on pedals.
    """
    hip = Vector((0.0, -0.145, 0.152))
    recline = Matrix.Rotation(math.radians(24.0), 4, "X")

    torso_levels = [
        (-0.04, 0.118, 0.092),
        (0.06, 0.132, 0.102),
        (0.18, 0.138, 0.106),
        (0.32, 0.162, 0.118),
        (0.42, 0.182, 0.112),
        (0.49, 0.130, 0.084),
        (0.52, 0.072, 0.068),
    ]
    torso_secs = [
        make_oval_ring(hip + (recline @ Vector((0.0, 0.0, z))), rx, ry, segs=28, axis="Z", rot_matrix=recline)
        for z, rx, ry in torso_levels
    ]
    add_lofted_tube(bm_suit, torso_secs, uv_scale_u=3.0, uv_scale_v=4.0, cap_start=True, cap_end=True, arc_length_v=True)

    # Continuous matte Nomex arms from shoulder straight through rounded elbow to glove wrist
    for sx in (-1.0, 1.0):
        sh_pos = hip + (recline @ Vector((sx * 0.165, 0.015, 0.415)))
        hand_pos = wheel_center + (wheel_tilt @ Vector((sx * 0.152, 0.008, 0.022)))
        elbow_pos = Vector((sx * 0.245, 0.055, 0.365))
        arm_pts = [
            sh_pos - Vector((sx * 0.025, 0.0, 0.0)),
            sh_pos,
            sh_pos.lerp(elbow_pos, 0.52) + Vector((sx * 0.008, 0.0, 0.008)),
            elbow_pos,
            elbow_pos.lerp(hand_pos, 0.50) + Vector((sx * 0.006, 0.0, 0.004)),
            hand_pos,
        ]
        arm_r = [0.056, 0.056, 0.050, 0.044, 0.039, 0.032]
        add_swept_tube(bm_suit, arm_pts, arm_r, segments=20, cap=True, uv_scale_u=2.0, uv_scale_v=5.5)

        # Compact gloved fist wrapping the steering wheel rim
        add_rounded_box(bm_glove, hand_pos, (0.042, 0.052, 0.048), 0.016, 2)

        # Continuous matte Nomex leg from hip through knee down to racing boot heel
        hip_l = hip + Vector((sx * 0.088, 0.030, 0.010))
        knee_l = Vector((sx * 0.118, 0.255, 0.215))
        ankle_l = Vector((sx * 0.105, 0.485, 0.102))
        leg_pts = [
            hip_l,
            hip_l.lerp(knee_l, 0.50) + Vector((0.0, 0.0, 0.010)),
            knee_l,
            knee_l.lerp(ankle_l, 0.50) + Vector((0.0, 0.0, -0.008)),
            ankle_l,
        ]
        leg_r = [0.068, 0.064, 0.056, 0.048, 0.038]
        add_swept_tube(bm_suit, leg_pts, leg_r, segments=20, cap=True, uv_scale_u=2.0, uv_scale_v=4.8)

        # Low-profile racing boot resting against pedal box
        add_rounded_box(
            bm_boot,
            ankle_l + Vector((0.0, 0.055, 0.025)),
            (0.084, 0.175, 0.072),
            0.020,
            2,
            Matrix.Rotation(math.radians(-68.0), 4, "X"),
        )

    # Full-face helmet mounted directly on the reclined neck socket
    h_origin = hip + (recline @ Vector((0.0, 0.012, 0.625)))
    bm_h_sh = bmesh.new()
    bm_h_ac = bmesh.new()
    bm_h_vs = bmesh.new()
    bm_h_rb = bmesh.new()

    z_levels = [-0.102, -0.085, -0.055, -0.018, 0.012, 0.048, 0.082, 0.112, 0.140, 0.155]
    h_secs = []
    for z in z_levels:
        rx, ry, yc = _helmet_radius_at(z)
        in_port = 0.006 <= z <= 0.082

        def _h_shape(a, port=in_port, zv=z):
            sa = math.sin(a)
            rear_ext = 0.095 * max(0.0, -sa) ** 3 * math.exp(-((zv - 0.010) / 0.075) ** 2)
            recess = -0.070 * max(0.0, sa - 0.25) / 0.75 if (port and sa > 0.25) else 0.0
            return 1.0 + rear_ext + recess

        h_secs.append(make_oval_ring(Vector((0.0, yc, z)), rx, ry, segs=32, axis="Z", harmonic_fn=_h_shape))

    add_lofted_tube(bm_h_sh, h_secs, uv_scale_u=1.0, uv_scale_v=1.0, cap_start=True, cap_end=True, arc_length_v=True)
    _build_visor_shell(bm_h_vs, z_bot=0.006, z_top=0.082, segs_u=20, segs_v=5, thickness=0.0032)
    _build_helmet_stripe_ribbon(bm_h_ac, z_start=0.088, z_end=0.155, half_width=0.020, thick=0.0018, steps=18)
    add_rounded_box(bm_h_ac, Vector((0.0, -0.130, 0.090)), (0.112, 0.042, 0.014), 0.004, 2, Matrix.Rotation(math.radians(28.0), 4, "X"))
    add_rounded_box(bm_h_rb, Vector((0.0, 0.126, -0.044)), (0.064, 0.016, 0.018), 0.004, 1)

    neck_pts = [
        Vector((math.cos(2.0 * math.pi * k / 20) * 0.074, -0.002 + math.sin(2.0 * math.pi * k / 20) * 0.092, -0.098))
        for k in range(20)
    ]
    add_swept_tube(bm_h_rb, neck_pts, 0.014, segments=10, closed=True, cap=False)

    h_rot = Matrix.Rotation(math.radians(8.0), 4, "X")
    import bpy
    for src_bm, dst_bm, tag in (
        (bm_h_sh, bm_shell, "sh"),
        (bm_h_ac, bm_accent, "ac"),
        (bm_h_vs, bm_visor, "vs"),
        (bm_h_rb, bm_rubber, "rb"),
    ):
        bmesh.ops.transform(src_bm, matrix=Matrix.Translation(h_origin) @ h_rot, verts=src_bm.verts)
        tmp = bpy.data.meshes.new(f"_tmp_opp_h_{tag}")
        src_bm.to_mesh(tmp)
        dst_bm.from_mesh(tmp)
        src_bm.free()
        bpy.data.meshes.remove(tmp, do_unlink=True)


def build_opponent_kart(
    filename="opponent_kart_blue.glb",
    livery_rgb=(0.08, 0.34, 0.82),
    suit_rgb=(0.105, 0.112, 0.126),
    helmet_rgb=(0.90, 0.92, 0.94),
    helmet_accent_rgb=(0.08, 0.34, 0.82),
    number_str="14",
    obj_name="OpponentKart",
):
    """Builds a complete AI opponent kart with slick wheels, engine, and seated driver."""
    clear_scene()

    tex_carbon = make_carbon_pbr_textures("TexOppCarbon", size=256)
    tex_disc = make_brake_disc_pbr_textures("TexOppBrakeDisc", size=256)
    tex_tire = make_slick_tire_pbr_textures("TexOppSlickTire", width=512, height=256)
    tex_suit = make_suit_pbr_textures("TexOppSuit", size=512, base_rgb=suit_rgb)
    tex_suede = make_leather_pbr_textures("TexOppSuede", size=256, base_rgb=(0.052, 0.055, 0.062), rough_base=0.80, suede=True)
    tex_num = make_number_plate_texture(
        f"TexOppNum_{number_str}",
        number_str=number_str,
        size=256,
        bg_rgb=(0.94, 0.95, 0.96),
        text_rgb=(0.06, 0.07, 0.09),
        accent_rgb=livery_rgb,
    )

    mat_frame = _make_pbr_metal("OppFrame", (0.14, 0.15, 0.17), metallic=0.84, rough_base=0.30)
    mat_steel = _make_pbr_metal("OppSteel", (0.76, 0.79, 0.84), metallic=0.94, rough_base=0.22)
    mat_alu = _make_pbr_metal("OppAlu", (0.70, 0.73, 0.78), metallic=0.92, rough_base=0.28)
    mat_eng = _make_pbr_metal("OppEngine", (0.60, 0.63, 0.67), metallic=0.86, rough_base=0.36)
    mat_exhaust = _make_pbr_metal("OppExhaust", (0.18, 0.16, 0.15), metallic=0.82, rough_base=0.38)
    mat_gold = _make_pbr_metal("OppGold", (0.84, 0.66, 0.22), metallic=0.92, rough_base=0.24)
    mat_rim = _make_pbr_metal("OppRim", (0.20, 0.22, 0.25), metallic=0.90, rough_base=0.25, radial=True)

    mat_livery = make_mat("OppLivery", livery_rgb, metallic=0.18, roughness=0.24, coat=0.82, coat_roughness=0.07)
    mat_white = make_mat("OppWhite", (0.92, 0.93, 0.94), metallic=0.08, roughness=0.26, coat=0.62, coat_roughness=0.09)
    mat_bumper = _make_pbr_plastic("OppBumper", (0.052, 0.055, 0.062), rough_base=0.58)
    mat_seat = _make_pbr_plastic("OppSeat", (0.060, 0.064, 0.072), rough_base=0.54, coat=0.10)
    mat_rubber = _make_pbr_plastic("OppRubber", (0.045, 0.047, 0.052), rough_base=0.82, grain_amp=0.018)
    mat_tank = _make_pbr_plastic("OppTank", (0.82, 0.80, 0.72), rough_base=0.44, grain_amp=0.014)

    mat_carbon = make_mat(
        "OppCarbon",
        (0.08, 0.09, 0.11),
        metallic=0.18,
        roughness=0.28,
        coat=0.70,
        coat_roughness=0.10,
        image=tex_carbon["albedo"],
        normal_image=tex_carbon["normal"],
        normal_strength=1.0,
        orm_image=tex_carbon["orm"],
    )
    mat_disc = make_mat(
        "OppBrakeDisc",
        (0.60, 0.62, 0.66),
        metallic=0.94,
        roughness=0.26,
        image=tex_disc["albedo"],
        normal_image=tex_disc["normal"],
        normal_strength=1.1,
        orm_image=tex_disc["orm"],
        image_extension="EXTEND",
    )
    mat_tire = make_mat(
        "OppTireSlick",
        (0.06, 0.06, 0.065),
        metallic=0.0,
        roughness=0.58,
        image=tex_tire["albedo"],
        normal_image=tex_tire["normal"],
        normal_strength=1.1,
        orm_image=tex_tire["orm"],
        image_extension="REPEAT",
    )
    mat_num = make_mat(
        "OppNumPlate",
        (0.94, 0.95, 0.96),
        metallic=0.0,
        roughness=0.26,
        coat=0.65,
        coat_roughness=0.08,
        image=tex_num,
        image_extension="EXTEND",
        backface_culling=True,
    )
    mat_led = make_mat(
        "OppRainLight",
        (0.92, 0.10, 0.08),
        metallic=0.0,
        roughness=0.18,
        emission=(1.0, 0.08, 0.06),
        emission_strength=2.8,
    )
    mat_suit = make_mat(
        "OppDriverSuit",
        suit_rgb,
        metallic=0.0,
        roughness=0.86,
        sheen=0.28,
        sheen_roughness=0.72,
        image=tex_suit["albedo"],
        normal_image=tex_suit["normal"],
        normal_strength=0.65,
        orm_image=tex_suit["orm"],
        image_extension="REPEAT",
    )
    mat_suede = make_mat(
        "OppDriverGear",
        (0.052, 0.055, 0.062),
        metallic=0.0,
        roughness=0.80,
        sheen=0.16,
        image=tex_suede["albedo"],
        normal_image=tex_suede["normal"],
        normal_strength=1.0,
        orm_image=tex_suede["orm"],
    )
    mat_shell = make_mat("OppHelmetShell", helmet_rgb, metallic=0.14, roughness=0.18, coat=0.92, coat_roughness=0.05)
    mat_h_acc = make_mat("OppHelmetAccent", helmet_accent_rgb, metallic=0.22, roughness=0.20, coat=0.88, coat_roughness=0.06)
    mat_visor = make_mat("OppHelmetVisor", (0.05, 0.07, 0.10), metallic=0.45, roughness=0.05, coat=1.0, coat_roughness=0.02)

    bm_frame = bmesh.new()
    bm_steel = bmesh.new()
    bm_alu = bmesh.new()
    bm_eng = bmesh.new()
    bm_exhaust = bmesh.new()
    bm_gold = bmesh.new()
    bm_livery = bmesh.new()
    bm_white = bmesh.new()
    bm_bumper = bmesh.new()
    bm_seat = bmesh.new()
    bm_rubber = bmesh.new()
    bm_carbon = bmesh.new()
    bm_disc = bmesh.new()
    bm_tank = bmesh.new()
    bm_num = bmesh.new()
    bm_led = bmesh.new()
    bm_tire = bmesh.new()
    bm_rim = bmesh.new()
    bm_suit = bmesh.new()
    bm_gear = bmesh.new()
    bm_shell = bmesh.new()
    bm_h_acc = bmesh.new()
    bm_visor = bmesh.new()

    _build_tubular_frame(bm_frame, bm_steel, bm_livery)
    _build_floor_and_seat(bm_alu, bm_carbon, bm_seat, bm_rubber, bm_steel)
    _add_opponent_bodywork(bm_bumper, bm_livery, bm_white, bm_carbon, bm_tank, bm_rubber, bm_num, bm_steel, bm_led)
    _build_rear_axle_and_brakes(bm_steel, bm_frame, bm_livery, bm_gold, bm_disc, bm_rubber)
    _build_engine_and_drivetrain(bm_eng, bm_frame, bm_livery, bm_gold, bm_exhaust, bm_steel, bm_bumper, bm_rubber)

    wheel_c, wheel_tilt = _add_opponent_steering_assembly(bm_frame, bm_steel, bm_rubber, bm_white)
    _add_seated_opponent_driver(bm_suit, bm_gear, bm_gear, bm_shell, bm_h_acc, bm_visor, bm_rubber, wheel_c, wheel_tilt)

    # All four racing slick wheels
    for sx in (-1.0, 1.0):
        _add_wheel_at(bm_tire, bm_rim, bm_livery, bm_steel, Vector((sx * 0.495, 0.52, 0.135)), 0.135, 0.068, is_rear=False, side_sign=sx)
        _add_wheel_at(bm_tire, bm_rim, bm_livery, bm_steel, Vector((sx * 0.550, -0.52, 0.145)), 0.145, 0.105, is_rear=True, side_sign=sx)

    objs = [
        finalize_object("OppFrame", bm_frame, mat_frame, smooth=True, edge_split_deg=40.0, auto_uv_scale=3.5),
        finalize_object("OppSteel", bm_steel, mat_steel, smooth=True, edge_split_deg=38.0, auto_uv_scale=4.5),
        finalize_object("OppAlu", bm_alu, mat_alu, smooth=True, edge_split_deg=38.0, auto_uv_scale=3.0),
        finalize_object("OppEngine", bm_eng, mat_eng, smooth=True, edge_split_deg=38.0, auto_uv_scale=5.0),
        finalize_object("OppExhaust", bm_exhaust, mat_exhaust, smooth=True, edge_split_deg=42.0, auto_uv_scale=4.5),
        finalize_object("OppGold", bm_gold, mat_gold, smooth=True, edge_split_deg=40.0, auto_uv_scale=5.0),
        finalize_object("OppLivery", bm_livery, mat_livery, smooth=True, edge_split_deg=46.0, auto_uv_scale=2.5),
        finalize_object("OppWhite", bm_white, mat_white, smooth=True, edge_split_deg=46.0, auto_uv_scale=2.5),
        finalize_object("OppBumper", bm_bumper, mat_bumper, smooth=True, edge_split_deg=46.0, auto_uv_scale=None),
        finalize_object("OppSeat", bm_seat, mat_seat, smooth=True, edge_split_deg=50.0, auto_uv_scale=3.0),
        finalize_object("OppRubber", bm_rubber, mat_rubber, smooth=True, edge_split_deg=52.0, auto_uv_scale=6.0),
        finalize_object("OppCarbon", bm_carbon, mat_carbon, smooth=True, edge_split_deg=44.0, auto_uv_scale=7.0),
        finalize_object("OppBrakeDisc", bm_disc, mat_disc, smooth=True, edge_split_deg=36.0, auto_uv_scale=None),
        finalize_object("OppTank", bm_tank, mat_tank, smooth=True, edge_split_deg=48.0, auto_uv_scale=4.0),
        finalize_object("OppNumPlate", bm_num, mat_num, smooth=False, edge_split_deg=0.0, recalc_normals=False, auto_uv_scale=None),
        finalize_object("OppRainLight", bm_led, mat_led, smooth=True, edge_split_deg=55.0, auto_uv_scale=6.0),
        finalize_object("OppTire", bm_tire, mat_tire, smooth=True, edge_split_deg=65.0, recalc_normals=False, auto_uv_scale=None),
        finalize_object("OppRim", bm_rim, mat_rim, smooth=True, edge_split_deg=42.0, auto_uv_scale=5.0),
        finalize_object("OppDriverSuit", bm_suit, mat_suit, smooth=True, edge_split_deg=72.0, auto_uv_scale=None),
        finalize_object("OppDriverGear", bm_gear, mat_suede, smooth=True, edge_split_deg=62.0, auto_uv_scale=6.5),
        finalize_object("OppHelmetShell", bm_shell, mat_shell, smooth=True, edge_split_deg=68.0, auto_uv_scale=None),
        finalize_object("OppHelmetAccent", bm_h_acc, mat_h_acc, smooth=True, edge_split_deg=52.0, auto_uv_scale=4.0),
        finalize_object("OppHelmetVisor", bm_visor, mat_visor, smooth=True, edge_split_deg=68.0, auto_uv_scale=None),
    ]
    joined = join_objects(objs, obj_name)
    export_selected_glb(filename, [joined])


def build_tire_barrier(filename="tire_barrier.glb"):
    """Single molded rubber barrier tire resting flat on Z = 0."""
    clear_scene()
    tex_tire = make_barrier_tire_pbr_textures("TexBarrierTireSingle", width=512, height=256)
    mat_tire = make_mat(
        "BarrierTireMat",
        (0.06, 0.06, 0.065),
        metallic=0.0,
        roughness=0.80,
        image=tex_tire["albedo"],
        normal_image=tex_tire["normal"],
        normal_strength=1.4,
        orm_image=tex_tire["orm"],
        image_extension="REPEAT",
    )
    bm = bmesh.new()
    add_torus(bm, Vector((0.0, 0.0, 0.112)), major_r=0.220, minor_r=0.112, major_segs=44, minor_segs=22, axis="Z", uv_scale_u=1.0, uv_scale_v=1.0)
    obj = finalize_object("TireBarrier", bm, mat_tire, smooth=True, edge_split_deg=65.0, auto_uv_scale=None)
    export_selected_glb(filename, [obj])


def build_tire_stack(filename="tire_stack.glb", count=3):
    """Stacked trackside tire barrier with subtle alternating offsets and steel banding strap."""
    clear_scene()
    tex_tire = make_barrier_tire_pbr_textures("TexBarrierTireStack", width=512, height=256)
    mat_tire = make_mat(
        "BarrierTireStackMat",
        (0.06, 0.06, 0.065),
        metallic=0.0,
        roughness=0.80,
        image=tex_tire["albedo"],
        normal_image=tex_tire["normal"],
        normal_strength=1.4,
        orm_image=tex_tire["orm"],
        image_extension="REPEAT",
    )
    mat_strap = _make_pbr_metal("TireStrapSteel", (0.58, 0.60, 0.64), metallic=0.88, rough_base=0.34)

    bm_t = bmesh.new()
    bm_s = bmesh.new()
    minor_r = 0.110
    major_r = 0.220
    step_z = minor_r * 1.92
    for i in range(max(1, int(count))):
        ox = 0.012 * math.sin(i * 2.1)
        oy = 0.010 * math.cos(i * 1.7)
        rot_z = Matrix.Rotation(math.radians(i * 37.0), 4, "Z")
        add_torus(
            bm_t,
            Vector((ox, oy, minor_r + i * step_z)),
            major_r=major_r,
            minor_r=minor_r,
            major_segs=40,
            minor_segs=20,
            axis="Z",
            rot_matrix=rot_z,
        )
    if count >= 2:
        top_z = minor_r + (count - 1) * step_z + minor_r * 0.90
        for sx in (-1.0, 1.0):
            add_rounded_box(bm_s, Vector((sx * (major_r + minor_r + 0.008), 0.0, top_z * 0.5)), (0.006, 0.024, top_z), 0.001, 1)

    objs = [
        finalize_object("TireStackRubber", bm_t, mat_tire, smooth=True, edge_split_deg=65.0, auto_uv_scale=None),
    ]
    if bm_s.verts:
        objs.append(finalize_object("TireStackStrap", bm_s, mat_strap, smooth=True, edge_split_deg=40.0, auto_uv_scale=4.0))
    else:
        bm_s.free()
    joined = join_objects(objs, "TireStack")
    export_selected_glb(filename, [joined])


def build_barrier_barrel(
    filename="barrier_barrel.glb",
    base_rgb=(0.48, 0.88, 0.12),
    stripe_rgb=(0.93, 0.95, 0.96),
):
    """HDPE indoor kart track safety barrel with molded ribs and reflective stripes."""
    clear_scene()
    tex_b = make_barrel_pbr_textures("TexSafetyBarrel", width=512, height=512, base_rgb=base_rgb, stripe_rgb=stripe_rgb)
    mat_barrel = make_mat(
        "SafetyBarrelMat",
        base_rgb,
        metallic=0.0,
        roughness=0.42,
        coat=0.30,
        coat_roughness=0.22,
        image=tex_b["albedo"],
        normal_image=tex_b["normal"],
        normal_strength=1.15,
        orm_image=tex_b["orm"],
        image_extension="REPEAT",
    )

    bm = bmesh.new()
    prof = [
        (0.00, 0.00),
        (0.00, 0.285),
        (0.03, 0.292),
        (0.24, 0.292),
        (0.26, 0.308),
        (0.29, 0.308),
        (0.31, 0.292),
        (0.56, 0.292),
        (0.58, 0.308),
        (0.61, 0.308),
        (0.63, 0.292),
        (0.84, 0.292),
        (0.87, 0.278),
        (0.88, 0.245),
        (0.86, 0.235),
        (0.86, 0.00),
    ]
    add_lathe_profile(bm, prof, segs=40, axis="Z", closed=False, arc_length_v=True)
    obj = finalize_object("BarrierBarrel", bm, mat_barrel, smooth=True, edge_split_deg=55.0, auto_uv_scale=None)
    export_selected_glb(filename, [obj])


def build_track_cone(filename="track_cone.glb"):
    """Weighted black rubber base PVC apex cone with reflective collar band."""
    clear_scene()
    mat_orange = _make_pbr_plastic("ConeOrange", (0.94, 0.30, 0.04), rough_base=0.42, coat=0.22, grain_amp=0.014)
    mat_white = make_mat("ConeReflective", (0.94, 0.95, 0.96), metallic=0.05, roughness=0.24, coat=0.60, emission=(0.95, 0.96, 1.0), emission_strength=0.18)
    mat_base = _make_pbr_plastic("ConeBaseRubber", (0.05, 0.052, 0.058), rough_base=0.84, grain_amp=0.020)

    bm_o = bmesh.new()
    bm_w = bmesh.new()
    bm_b = bmesh.new()

    add_rounded_box(bm_b, Vector((0.0, 0.0, 0.018)), (0.285, 0.285, 0.036), 0.010, 2)
    add_tube_between(bm_o, Vector((0.0, 0.0, 0.036)), Vector((0.0, 0.0, 0.280)), 0.112, 0.062, 28, cap=False)
    add_tube_between(bm_w, Vector((0.0, 0.0, 0.280)), Vector((0.0, 0.0, 0.365)), 0.0625, 0.045, 28, cap=False)
    add_tube_between(bm_o, Vector((0.0, 0.0, 0.365)), Vector((0.0, 0.0, 0.450)), 0.0445, 0.026, 28, cap=True)

    objs = [
        finalize_object("ConeBase", bm_b, mat_base, smooth=True, edge_split_deg=48.0, auto_uv_scale=4.0),
        finalize_object("ConeBody", bm_o, mat_orange, smooth=True, edge_split_deg=60.0, auto_uv_scale=3.0),
        finalize_object("ConeStripe", bm_w, mat_white, smooth=True, edge_split_deg=60.0, auto_uv_scale=3.0),
    ]
    joined = join_objects(objs, "TrackCone")
    export_selected_glb(filename, [joined])
