"""
High-detail kart chassis and racing wheel asset builders for Indoor Karting POV (.glb assets):
front/rear slick wheels with sculpted 5-spoke magnesium rims, beadlocks, and valve stems;
tubular chromoly frame, contoured bucket seat, Nassau/side pod bodywork with number plates,
perimeter HDPE bumper, cross-drilled brake assembly, fuel tank, chain drive, and 4-stroke engine.
Compatible with Blender 3.6, 4.x, and 5.x (incl. Blender 5.3.1).
"""

import math

import bmesh
from mathutils import Matrix, Vector

from .geom_utils import (
    add_bolt_ring,
    add_cooling_fins,
    add_disc_with_planar_uv,
    add_extruded_polygon,
    add_hex_bolt,
    add_lathe_profile,
    add_rounded_box,
    add_sphere,
    add_swept_band,
    add_swept_tube,
    add_tube_between,
    add_uv_plate,
    build_slick_tire_profile_with_uv,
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
    make_brake_disc_pbr_textures,
    make_brushed_metal_pbr_textures,
    make_carbon_pbr_textures,
    make_number_plate_texture,
    make_plastic_grain_pbr_textures,
    make_slick_tire_pbr_textures,
)


def _make_pbr_metal(name, base_rgb, metallic, rough_base, size=256, radial=False, normal_strength=0.90):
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
        normal_strength=normal_strength,
        orm_image=tex["orm"],
    )


def _make_pbr_plastic(name, base_rgb, rough_base, coat=0.0, coat_roughness=0.18, grain_amp=0.024, normal_strength=1.45):
    tex = make_plastic_grain_pbr_textures(
        f"Tex_{name}",
        size=256,
        base_rgb=base_rgb,
        rough_base=rough_base,
        grain_amp=grain_amp,
        normal_strength=normal_strength,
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


def _build_perimeter_bumper_xy():
    """CCW rounded indoor-kart perimeter bumper centerline (clears 28 deg front lock & rear slicks)."""
    right_side = [
        (0.00, 0.89),
        (0.24, 0.88),
        (0.44, 0.85),
        (0.58, 0.80),
        (0.68, 0.72),
        (0.72, 0.58),
        (0.72, 0.42),
        (0.70, 0.24),
        (0.69, 0.00),
        (0.70, -0.26),
        (0.72, -0.44),
        (0.72, -0.64),
        (0.69, -0.77),
        (0.61, -0.86),
        (0.47, -0.91),
        (0.26, -0.92),
        (0.00, -0.92),
    ]
    left_side = [(-x, y) for (x, y) in reversed(right_side[1:-1])]
    return right_side + left_side


def build_kart_wheel_generic(filename, obj_name, outer_radius, half_width, is_rear=False):
    clear_scene()

    hw = float(half_width)
    r_out = float(outer_radius)
    r_rim = 0.068 if is_rear else 0.065

    tex_tire = make_slick_tire_pbr_textures(
        f"TexSlickTire_{'Rear' if is_rear else 'Front'}",
        width=1024,
        height=512,
    )
    mat_tire = make_mat(
        "TireSlick",
        (0.06, 0.06, 0.065),
        metallic=0.0,
        roughness=0.58,
        image=tex_tire["albedo"],
        normal_image=tex_tire["normal"],
        normal_strength=1.15,
        orm_image=tex_tire["orm"],
        image_extension="REPEAT",
    )
    mat_bead = _make_pbr_plastic(
        "TireBeadRubber",
        (0.046, 0.048, 0.054),
        rough_base=0.78,
        grain_amp=0.018,
        normal_strength=1.1,
    )
    mat_rim = _make_pbr_metal(
        "WheelRimMag",
        (0.16, 0.17, 0.19) if is_rear else (0.74, 0.77, 0.82),
        metallic=0.90,
        rough_base=0.25 if is_rear else 0.22,
        radial=True,
    )
    mat_hub_red = _make_pbr_metal("WheelHubRed", (0.80, 0.10, 0.11), metallic=0.68, rough_base=0.26)
    mat_bolt = _make_pbr_metal("WheelBolt", (0.84, 0.86, 0.90), metallic=0.96, rough_base=0.18)
    mat_brass = _make_pbr_metal("WheelValveBrass", (0.82, 0.66, 0.26), metallic=0.90, rough_base=0.24)

    bm_tire = bmesh.new()
    bm_bead = bmesh.new()
    bm_rim = bmesh.new()
    bm_red = bmesh.new()
    bm_bolt = bmesh.new()
    bm_brass = bmesh.new()

    # Keep outer slick tire strictly bead-to-bead (closed=False) so UVs span [0..1] with zero seam wrap.
    full_prof, full_v = build_slick_tire_profile_with_uv(hw, r_out, r_rim, tread_v_half=TIRE_V_TREAD_HALF)
    outer_prof = full_prof[:17]
    outer_v = full_v[:17]
    add_lathe_profile(
        bm_tire,
        outer_prof,
        segs=64,
        axis="X",
        symmetric_tire_uv=True,
        closed=False,
        profile_v=outer_v,
    )

    # Inner bead seats tuck behind the rim flanges so the wheel cavity is watertight from all angles.
    for sx in (-1.0, 1.0):
        bead_prof = [
            (sx * hw * 0.92, r_rim * 1.005),
            (sx * hw * 0.84, r_rim * 0.93),
            (sx * hw * 0.72, r_rim * 0.915),
        ]
        if sx < 0.0:
            bead_prof.reverse()
        add_lathe_profile(bm_bead, bead_prof, segs=48, axis="X", closed=False)

    # Stepped spun magnesium/aluminum 5-inch rim barrel (outer dish faces +X).
    rim_prof = [
        (-hw * 0.94, r_rim * 1.055),
        (-hw * 0.98, r_rim * 1.020),
        (-hw * 0.96, r_rim * 0.955),
        (-hw * 0.84, r_rim * 0.905),
        (-hw * 0.30, r_rim * 0.875),
        (hw * 0.08, r_rim * 0.885),
        (hw * 0.42, r_rim * 0.845),
        (hw * 0.78, r_rim * 0.915),
        (hw * 0.94, r_rim * 0.960),
        (hw * 0.98, r_rim * 1.025),
        (hw * 0.93, r_rim * 1.062),
        (hw * 0.85, r_rim * 1.055),
        (hw * 0.78, r_rim * 0.975),
        (hw * 0.38, r_rim * 0.915),
        (-hw * 0.35, r_rim * 0.925),
        (-hw * 0.84, r_rim * 0.960),
        (-hw * 0.89, r_rim * 1.045),
    ]
    add_lathe_profile(bm_rim, rim_prof, segs=56, axis="X", closed=True, arc_length_v=True)

    # Recessed central wheel face with 5 sculpted motorsport spokes
    dish_x = hw * 0.24 if is_rear else hw * 0.14
    hub_r = 0.032 if is_rear else 0.028
    add_tube_between(bm_rim, Vector((dish_x - 0.012, 0.0, 0.0)), Vector((dish_x + 0.014, 0.0, 0.0)), hub_r, hub_r * 0.94, 32)
    add_tube_between(bm_rim, Vector((-hw * 0.62, 0.0, 0.0)), Vector((dish_x - 0.010, 0.0, 0.0)), 0.020, 0.024, 24)

    for k in range(5):
        ang = k * (2.0 * math.pi / 5.0)
        rot_x = Matrix.Rotation(ang, 4, "X")
        spoke_pts = [
            (-0.0095, hub_r * 0.72),
            (0.0095, hub_r * 0.72),
            (0.0145, r_rim * 0.90),
            (-0.0145, r_rim * 0.90),
        ]
        add_extruded_polygon(
            bm_rim,
            spoke_pts,
            depth_min=dish_x - 0.009,
            depth_max=dish_x + 0.009,
            axis="X",
            bevel_width=0.0018,
            bevel_segs=2,
            rot_matrix=rot_x,
        )
        # Lightweight reinforcing rib running outward along each spoke face
        add_rounded_box(
            bm_bolt if is_rear else bm_rim,
            rot_x @ Vector((dish_x + 0.0085, 0.0, hub_r * 0.5 + r_rim * 0.39)),
            (0.004, 0.006, (r_rim * 0.84 - hub_r) * 0.78),
            0.0012,
            1,
            rot_x,
        )

    # Anodized red center flange, 3-bolt kart lug ring, center bore & beadlock lip fasteners
    add_tube_between(bm_red, Vector((dish_x + 0.012, 0.0, 0.0)), Vector((dish_x + 0.020, 0.0, 0.0)), hub_r * 0.90, hub_r * 0.84, 28)
    add_tube_between(bm_bolt, Vector((dish_x + 0.018, 0.0, 0.0)), Vector((dish_x + 0.024, 0.0, 0.0)), 0.013, 0.012, 20)
    add_bolt_ring(bm_bolt, Vector((dish_x + 0.019, 0.0, 0.0)), hub_r * 0.64, 3, 0.0042, 0.0055, axis="X", phase=0.2)

    # Outer beadlock screws around rim lip
    add_bolt_ring(bm_bolt, Vector((hw * 0.92, 0.0, 0.0)), r_rim * 0.995, 10, 0.0024, 0.0040, axis="X", phase=0.314)
    # Subtle anodized stripe ring recessed inside outer rim barrel for high-speed spin read
    add_tube_between(
        bm_red,
        Vector((hw * 0.64, 0.0, 0.0)),
        Vector((hw * 0.69, 0.0, 0.0)),
        r_rim * 0.915,
        r_rim * 0.915,
        48,
        cap=False,
    )

    # Inflation valve stem & black rubber dust cap protruding into outer dish
    v_ang = math.radians(36.0)
    vr = r_rim * 0.84
    vy, vz = math.cos(v_ang) * vr, math.sin(v_ang) * vr
    p_v0 = Vector((dish_x + 0.006, vy, vz))
    p_v1 = Vector((hw * 0.66, vy * 0.90, vz * 0.90))
    add_tube_between(bm_brass, p_v0, p_v1, 0.0036, 0.0030, 12)
    add_tube_between(bm_bead, p_v1, p_v1 + Vector((0.007, -math.cos(v_ang) * 0.002, -math.sin(v_ang) * 0.002)), 0.0039, 0.0037, 12)

    objs = [
        finalize_object("TireSlick", bm_tire, mat_tire, smooth=True, edge_split_deg=65.0, recalc_normals=False, auto_uv_scale=None),
        finalize_object("TireBead", bm_bead, mat_bead, smooth=True, edge_split_deg=55.0, recalc_normals=True, auto_uv_scale=4.0),
        finalize_object("WheelRim", bm_rim, mat_rim, smooth=True, edge_split_deg=42.0, recalc_normals=True, auto_uv_scale=5.0),
        finalize_object("WheelHubRed", bm_red, mat_hub_red, smooth=True, edge_split_deg=45.0, recalc_normals=True, auto_uv_scale=6.0),
        finalize_object("WheelBolts", bm_bolt, mat_bolt, smooth=True, edge_split_deg=34.0, recalc_normals=True, auto_uv_scale=8.0),
        finalize_object("WheelValve", bm_brass, mat_brass, smooth=True, edge_split_deg=42.0, recalc_normals=True, auto_uv_scale=8.0),
    ]
    joined = join_objects(objs, obj_name)
    export_selected_glb(filename, [joined])


def _build_tubular_frame(bm_frame, bm_steel, bm_red):
    r_main = 0.0155
    r_brace = 0.0125

    for sx in (-1.0, 1.0):
        # Primary chromoly longitudinal frame rail sweeping from rear axle hanger to front kingpin yoke
        rail_pts = [
            Vector((sx * 0.34, -0.78, 0.064)),
            Vector((sx * 0.34, -0.52, 0.064)),
            Vector((sx * 0.31, -0.26, 0.060)),
            Vector((sx * 0.25, 0.08, 0.060)),
            Vector((sx * 0.26, 0.36, 0.064)),
            Vector((sx * 0.36, 0.50, 0.072)),
            Vector((sx * 0.422, 0.52, 0.082)),
        ]
        add_swept_tube(bm_frame, rail_pts, r_main, segments=16, cap=True)

        # Secondary outer nerf-bar rail supporting side pod & impact bumper
        nerf_pts = [
            Vector((sx * 0.31, -0.28, 0.064)),
            Vector((sx * 0.46, -0.28, 0.078)),
            Vector((sx * 0.61, -0.24, 0.112)),
            Vector((sx * 0.61, 0.22, 0.112)),
            Vector((sx * 0.46, 0.28, 0.078)),
            Vector((sx * 0.26, 0.30, 0.066)),
        ]
        add_swept_tube(bm_frame, nerf_pts, r_brace, segments=14, cap=True)

        # Front kingpin C-bracket yoke (inboard kingpin centerline x = ±0.422, y = 0.52, z = 0.135)
        add_tube_between(bm_steel, Vector((sx * 0.422, 0.52, 0.072)), Vector((sx * 0.422, 0.52, 0.092)), 0.019, 0.019, 20)
        add_tube_between(bm_steel, Vector((sx * 0.422, 0.52, 0.178)), Vector((sx * 0.422, 0.52, 0.198)), 0.019, 0.019, 20)
        add_rounded_box(bm_red, Vector((sx * 0.398, 0.52, 0.135)), (0.042, 0.032, 0.106), 0.004, 2)

        # Steering hoop leg rising from front crossbeam to upper steering shaft bushing bridge
        # Synchronized with kart_controller.gd STEER_COL_TOP = (0.0, 0.455, -0.460) -> Blender (0.0, 0.460, 0.455)
        hoop_pts = [
            Vector((sx * 0.26, 0.40, 0.068)),
            Vector((sx * 0.23, 0.48, 0.220)),
            Vector((sx * 0.15, 0.475, 0.365)),
            Vector((sx * 0.055, 0.460, 0.455)),
        ]
        add_swept_tube(bm_frame, hoop_pts, 0.0128, segments=14, cap=True)

        # Forward diagonal crash-frame legs tying into front bumper beam
        add_tube_between(bm_frame, Vector((sx * 0.26, 0.36, 0.064)), Vector((sx * 0.20, 0.78, 0.122)), 0.0135, 0.0135, 14)
        add_tube_between(bm_frame, Vector((sx * 0.36, 0.50, 0.072)), Vector((sx * 0.42, 0.78, 0.128)), 0.0125, 0.0125, 14)
        # Side corner bumper mounts
        add_tube_between(bm_frame, Vector((sx * 0.61, 0.22, 0.112)), Vector((sx * 0.69, 0.24, 0.132)), 0.0115, 0.0115, 12)
        add_tube_between(bm_frame, Vector((sx * 0.61, -0.24, 0.112)), Vector((sx * 0.69, -0.26, 0.132)), 0.0115, 0.0115, 12)
        # Rear corner bumper struts
        add_tube_between(bm_frame, Vector((sx * 0.34, -0.78, 0.064)), Vector((sx * 0.36, -0.89, 0.130)), 0.013, 0.013, 12)
        add_tube_between(bm_frame, Vector((sx * 0.34, -0.66, 0.064)), Vector((sx * 0.58, -0.81, 0.132)), 0.012, 0.012, 12)

        # Seat side stay struts bolted to upper side bolster
        add_tube_between(bm_steel, Vector((sx * 0.31, -0.26, 0.064)), Vector((sx * 0.20, -0.18, 0.24)), 0.0082, 0.0082, 12)
        add_tube_between(bm_steel, Vector((sx * 0.34, -0.44, 0.068)), Vector((sx * 0.18, -0.31, 0.30)), 0.0082, 0.0082, 12)

    # Transverse frame crossbars
    for cy, hx, cz, rad in (
        (-0.78, 0.34, 0.064, r_main),
        (-0.36, 0.33, 0.062, r_brace),
        (0.06, 0.25, 0.060, r_brace),
        (0.36, 0.26, 0.064, r_main),
        (0.58, 0.36, 0.088, r_brace),
    ):
        add_tube_between(bm_frame, Vector((-hx, cy, cz)), Vector((hx, cy, cz)), rad, rad, 14)

    # Front bumper mount bar + upper steering bushing bridge (30 deg pitch from vertical)
    add_tube_between(bm_frame, Vector((-0.44, 0.78, 0.128)), Vector((0.44, 0.78, 0.128)), 0.014, 0.014, 14)
    add_tube_between(bm_frame, Vector((-0.065, 0.460, 0.455)), Vector((0.065, 0.460, 0.455)), 0.0128, 0.0128, 14)
    add_rounded_box(bm_red, Vector((0.0, 0.460, 0.455)), (0.068, 0.030, 0.028), 0.004, 2)
    add_tube_between(bm_steel, Vector((0.0, 0.478, 0.445)), Vector((0.0, 0.442, 0.465)), 0.0185, 0.0185, 20)


def _build_floor_and_seat(bm_alu, bm_carbon, bm_seat, bm_rubber, bm_steel):
    # Brushed aluminum floor pan + front footrest box
    floor_pts = [
        (-0.24, 0.44),
        (0.24, 0.44),
        (0.25, 0.14),
        (0.29, -0.18),
        (0.22, -0.32),
        (-0.22, -0.32),
        (-0.29, -0.18),
        (-0.25, 0.14),
    ]
    add_extruded_polygon(bm_alu, floor_pts, depth_min=0.044, depth_max=0.050, axis="Z", bevel_width=0.002, bevel_segs=1)
    # Carbon heel-zone overlay & anti-slip rubber grip strips
    add_rounded_box(bm_carbon, Vector((0.0, 0.24, 0.0518)), (0.34, 0.32, 0.003), 0.001, 1)
    for gx in (-0.11, 0.11):
        add_rounded_box(bm_rubber, Vector((gx, 0.34, 0.0542)), (0.10, 0.12, 0.0028), 0.0008, 1)
    # Floor pan stainless mounting rivets
    for rx in (-0.21, 0.21):
        for ry in (-0.16, 0.06, 0.28, 0.40):
            add_hex_bolt(bm_steel, Vector((rx, ry, 0.050)), Vector((rx, ry, 0.0545)), 0.0042, segments=6)

    # Raised pedal heel-stop rail
    add_tube_between(bm_steel, Vector((-0.23, 0.56, 0.095)), Vector((0.23, 0.56, 0.095)), 0.009, 0.009, 14)

    # Ergonomic wrap-around racing kart bucket seat (double-walled solid thickness)
    seat_recline = Matrix.Rotation(math.radians(28.0), 4, "X")
    # Bottom pan with upward lip supporting knees
    add_rounded_box(bm_seat, Vector((0.0, -0.09, 0.094)), (0.32, 0.34, 0.024), 0.010, 3)
    add_rounded_box(
        bm_seat,
        Vector((0.0, 0.078, 0.114)),
        (0.32, 0.064, 0.026),
        0.010,
        3,
        Matrix.Rotation(math.radians(-26.0), 4, "X"),
    )
    # Reclined lumbar & upper shoulder backrest shell
    add_rounded_box(bm_seat, Vector((0.0, -0.275, 0.245)), (0.32, 0.028, 0.325), 0.012, 3, seat_recline)
    add_rounded_box(
        bm_seat,
        Vector((0.0, -0.340, 0.398)),
        (0.24, 0.028, 0.090),
        0.012,
        3,
        Matrix.Rotation(math.radians(20.0), 4, "X"),
    )
    # Left & right contoured thigh/rib bolsters
    for sx in (-1.0, 1.0):
        bolster_pts = [
            (-0.26, 0.082),
            (0.08, 0.082),
            (0.11, 0.185),
            (-0.08, 0.228),
            (-0.24, 0.345),
            (-0.34, 0.352),
            (-0.36, 0.215),
        ]
        add_extruded_polygon(
            bm_seat,
            bolster_pts,
            depth_min=sx * 0.165 - 0.016,
            depth_max=sx * 0.165 + 0.016,
            axis="X",
            bevel_width=0.008,
            bevel_segs=2,
        )
        # Rolled upper seat edge trim
        lip_pts = [
            Vector((sx * 0.165, 0.095, 0.165)),
            Vector((sx * 0.165, -0.08, 0.228)),
            Vector((sx * 0.165, -0.24, 0.342)),
            Vector((sx * 0.125, -0.345, 0.425)),
        ]
        add_swept_tube(bm_rubber, lip_pts, 0.011, segments=10, cap=True)

    # Matte rubber cushion pads inside seat bottom & lumbar
    add_rounded_box(bm_rubber, Vector((0.0, -0.095, 0.112)), (0.26, 0.28, 0.016), 0.006, 2)
    add_rounded_box(bm_rubber, Vector((0.0, -0.258, 0.238)), (0.24, 0.016, 0.24), 0.006, 2, seat_recline)


def _build_bodywork_and_fuel_tank(bm_bumper, bm_red, bm_white, bm_carbon, bm_tank, bm_rubber, bm_num, bm_steel, bm_led):
    # Perimeter HDPE bumper band + mounting bolt caps
    bumper_xy = _build_perimeter_bumper_xy()
    add_swept_band(bm_bumper, bumper_xy, z_bot=0.070, z_top=0.214, thickness=0.044, closed=True, uv_scale_u=1.6, uv_scale_v=2.2)

    # Sculpted rear wheel-guard corner pods hugging outside bumper
    for sx in (-1.0, 1.0):
        add_rounded_box(bm_bumper, Vector((sx * 0.56, -0.82, 0.142)), (0.22, 0.072, 0.148), 0.022, 3)

    # Front nose fairing & sloped Nassau panel (clear of driver POV over steering wheel)
    nose_rot = Matrix.Rotation(math.radians(-16.0), 4, "X")
    add_rounded_box(bm_red, Vector((0.0, 0.72, 0.168)), (0.46, 0.24, 0.110), 0.030, 3, nose_rot)
    add_rounded_box(bm_white, Vector((0.0, 0.735, 0.226)), (0.12, 0.19, 0.014), 0.004, 2, nose_rot)

    # Nassau upper cowl sweeping cleanly from front nose toward steering column bracket
    nassau_tilt = Matrix.Rotation(math.radians(32.0), 4, "X")
    add_extruded_polygon(
        bm_red,
        [
            (-0.155, 0.00),
            (0.155, 0.00),
            (0.118, 0.34),
            (-0.118, 0.34),
        ],
        depth_min=-0.028,
        depth_max=0.018,
        axis="Y",
        bevel_width=0.010,
        bevel_segs=2,
        rot_matrix=nassau_tilt,
        offset=(0.0, 0.565, 0.215),
    )
    add_rounded_box(
        bm_carbon,
        Vector((0.0, 0.505, 0.422)),
        (0.22, 0.12, 0.018),
        0.005,
        2,
        Matrix.Rotation(math.radians(24.0), 4, "X"),
    )

    # Front motorsport number plate ("07") mounted cleanly on sloped Nassau face (+Y facing)
    add_uv_plate(
        bm_num,
        Vector((0.0, 0.525, 0.365)),
        0.195,
        0.195,
        normal_axis="+Y",
        rot_matrix=nassau_tilt,
    )

    # Sculpted left & right aerodynamic side pods (clear of front/rear wheel sweeps)
    for sx in (-1.0, 1.0):
        pod_pts = [
            (sx * 0.45, 0.30),
            (sx * 0.61, 0.26),
            (sx * 0.67, 0.16),
            (sx * 0.67, -0.22),
            (sx * 0.61, -0.32),
            (sx * 0.45, -0.32),
        ]
        add_extruded_polygon(bm_red, pod_pts, depth_min=0.088, depth_max=0.252, axis="Z", bevel_width=0.022, bevel_segs=3)
        # Matte intake vent recess + carbon upper step strip
        add_rounded_box(bm_bumper, Vector((sx * 0.555, 0.275, 0.165)), (0.11, 0.055, 0.072), 0.010, 2)
        add_rounded_box(bm_white, Vector((sx * 0.565, -0.02, 0.254)), (0.15, 0.40, 0.010), 0.003, 1)
        # Side pod number plates facing outward (-X / +X)
        add_uv_plate(
            bm_num,
            Vector((sx * 0.673, -0.02, 0.172)),
            0.140,
            0.140,
            normal_axis="+X" if sx > 0.0 else "-X",
        )

    # Center front HDPE fuel tank (low & narrow so driver thighs clear comfortably)
    add_rounded_box(bm_tank, Vector((0.0, 0.24, 0.142)), (0.155, 0.22, 0.155), 0.026, 3)
    add_rounded_box(bm_tank, Vector((0.0, 0.24, 0.222)), (0.125, 0.18, 0.032), 0.012, 2)
    # Knurled fuel cap, breather hose & steel hold-down strap
    add_tube_between(bm_bumper, Vector((0.0, 0.22, 0.236)), Vector((0.0, 0.22, 0.264)), 0.026, 0.025, 20)
    add_rounded_box(bm_steel, Vector((0.0, 0.24, 0.190)), (0.162, 0.018, 0.088), 0.003, 1)
    breather = [
        Vector((0.0, 0.22, 0.264)),
        Vector((0.025, 0.23, 0.305)),
        Vector((0.045, 0.29, 0.302)),
        Vector((0.048, 0.34, 0.248)),
    ]
    add_swept_tube(bm_rubber, breather, 0.0042, segments=10, cap=True)

    # Rear safety LED rain/brake light housing centered on rear bumper beam
    add_rounded_box(bm_bumper, Vector((0.0, -0.946, 0.168)), (0.168, 0.028, 0.056), 0.006, 2)
    add_rounded_box(bm_led, Vector((0.0, -0.961, 0.168)), (0.142, 0.010, 0.034), 0.003, 2)
    add_tube_between(bm_steel, Vector((-0.056, -0.935, 0.130)), Vector((-0.056, -0.935, 0.162)), 0.006, 0.006, 10)
    add_tube_between(bm_steel, Vector((0.056, -0.935, 0.130)), Vector((0.056, -0.935, 0.162)), 0.006, 0.006, 10)


def _build_rear_axle_and_brakes(bm_steel, bm_frame, bm_red, bm_gold, bm_disc, bm_rubber):
    y_ax = -0.52
    z_ax = 0.145

    # Solid 50 mm chromoly rear axle spanning wheel hubs
    add_tube_between(bm_steel, Vector((-0.62, y_ax, z_ax)), Vector((0.62, y_ax, z_ax)), 0.025, 0.025, 32)
    # Billet axle bearing cassettes & frame hangers (left, center, right)
    for bx in (-0.34, 0.00, 0.34):
        add_tube_between(bm_frame, Vector((bx - 0.026, y_ax, z_ax)), Vector((bx + 0.026, y_ax, z_ax)), 0.044, 0.044, 24)
        add_tube_between(bm_gold, Vector((bx - 0.030, y_ax, z_ax)), Vector((bx - 0.024, y_ax, z_ax)), 0.034, 0.034, 20)
        add_tube_between(bm_gold, Vector((bx + 0.024, y_ax, z_ax)), Vector((bx + 0.030, y_ax, z_ax)), 0.034, 0.034, 20)
        add_rounded_box(bm_frame, Vector((bx, y_ax, 0.104)), (0.026, 0.068, 0.088), 0.004, 2)
        add_hex_bolt(bm_steel, Vector((bx + 0.014, y_ax - 0.024, 0.095)), Vector((bx - 0.018, y_ax - 0.024, 0.095)), 0.0055, 6)
        add_hex_bolt(bm_steel, Vector((bx + 0.014, y_ax + 0.024, 0.095)), Vector((bx - 0.018, y_ax + 0.024, 0.095)), 0.0055, 6)

    # Rear hub flanges ready for kart_rear_wheel.glb at x = ±0.55
    for sx in (-1.0, 1.0):
        add_tube_between(bm_gold, Vector((sx * 0.435, y_ax, z_ax)), Vector((sx * 0.478, y_ax, z_ax)), 0.040, 0.046, 24)

    # Cross-drilled stainless brake rotor on left side of seat (x = -0.22)
    x_disc = -0.22
    add_disc_with_planar_uv(bm_disc, Vector((x_disc, y_ax, z_ax)), radius=0.096, thickness=0.007, segs=44, axis="X")
    add_tube_between(bm_frame, Vector((x_disc - 0.018, y_ax, z_ax)), Vector((x_disc + 0.018, y_ax, z_ax)), 0.039, 0.039, 24)
    add_bolt_ring(bm_gold, Vector((x_disc - 0.009, y_ax, z_ax)), 0.038, 6, 0.0036, 0.0055, axis="X")
    add_bolt_ring(bm_gold, Vector((x_disc + 0.009, y_ax, z_ax)), 0.038, 6, 0.0036, 0.0055, axis="X")

    # Anodized red 4-piston billet brake caliper clamping front-upper sector of rotor
    cal_rot = Matrix.Rotation(math.radians(-38.0), 4, "X")
    add_rounded_box(bm_red, Vector((x_disc, y_ax + 0.072, z_ax + 0.056)), (0.048, 0.068, 0.078), 0.008, 3, cal_rot)
    for sx in (-0.014, 0.014):
        add_hex_bolt(bm_steel, Vector((x_disc + sx, y_ax + 0.095, z_ax + 0.088)), Vector((x_disc + sx, y_ax + 0.106, z_ax + 0.094)), 0.0046, 6)
    # Caliper support arm to chassis rail
    add_rounded_box(bm_frame, Vector((x_disc - 0.036, y_ax + 0.060, 0.118)), (0.038, 0.034, 0.112), 0.004, 2)

    # Hydraulic brake line running along left rail to master cylinder
    brake_line = [
        Vector((x_disc, y_ax + 0.095, z_ax + 0.090)),
        Vector((-0.26, -0.34, 0.125)),
        Vector((-0.28, -0.10, 0.074)),
        Vector((-0.24, 0.24, 0.074)),
        Vector((-0.14, 0.42, 0.108)),
    ]
    add_swept_tube(bm_rubber, brake_line, 0.0044, segments=10, cap=True)
    # Brake master cylinder reservoir
    add_tube_between(bm_frame, Vector((-0.14, 0.40, 0.105)), Vector((-0.14, 0.49, 0.105)), 0.016, 0.015, 18)
    add_rounded_box(bm_steel, Vector((-0.14, 0.45, 0.128)), (0.026, 0.038, 0.026), 0.004, 2)


def _build_engine_and_drivetrain(bm_eng, bm_frame, bm_red, bm_gold, bm_exhaust, bm_steel, bm_bumper, bm_rubber):
    # Right-side 4-stroke air-cooled rental kart engine (positioned clear of seat, side pod & rear tire)
    ex, ey = 0.320, -0.245

    # Slotted billet engine mount plate on right frame rail
    add_rounded_box(bm_gold, Vector((ex, ey, 0.078)), (0.165, 0.215, 0.014), 0.003, 2)
    for bx in (ex - 0.068, ex + 0.068):
        for by in (ey - 0.088, ey + 0.088):
            add_hex_bolt(bm_steel, Vector((bx, by, 0.084)), Vector((bx, by, 0.092)), 0.0055, 6)

    # Cast aluminum crankcase block with oil filler cap
    add_rounded_box(bm_eng, Vector((ex, ey, 0.150)), (0.142, 0.175, 0.132), 0.016, 3)
    add_tube_between(bm_bumper, Vector((ex + 0.055, ey + 0.072, 0.142)), Vector((ex + 0.078, ey + 0.102, 0.165)), 0.014, 0.012, 16)

    # Inclined cylinder barrel & cylinder head with stacked cooling fins
    cyl_rot = Matrix.Rotation(math.radians(-26.0), 4, "X")
    cyl_c = Vector((ex, ey - 0.035, 0.258))
    add_rounded_box(bm_eng, cyl_c, (0.118, 0.112, 0.110), 0.010, 2, cyl_rot)
    add_cooling_fins(bm_eng, cyl_c, count=7, pitch=0.0145, fin_size=(0.138, 0.132, 0.0055), axis="Z", rot_matrix=cyl_rot)

    # Cast overhead valve cover + spark plug boot + ignition lead
    vc_c = cyl_c + (cyl_rot @ Vector((0.0, 0.0, 0.076)))
    add_rounded_box(bm_steel, vc_c, (0.096, 0.088, 0.036), 0.010, 3, cyl_rot)
    for sx in (-0.032, 0.032):
        p0 = vc_c + (cyl_rot @ Vector((sx, 0.0, 0.018)))
        p1 = vc_c + (cyl_rot @ Vector((sx, 0.0, 0.028)))
        add_hex_bolt(bm_eng, p0, p1, 0.0046, 6)

    sp_base = cyl_c + (cyl_rot @ Vector((0.056, 0.010, 0.044)))
    sp_tip = sp_base + Vector((0.026, 0.005, 0.014))
    add_tube_between(bm_steel, sp_base, sp_base.lerp(sp_tip, 0.55), 0.0082, 0.0072, 12)
    add_tube_between(bm_rubber, sp_base.lerp(sp_tip, 0.45), sp_tip, 0.0102, 0.0086, 12)

    # Powder-coated red recoil pull-start shroud housing (right face) + handle
    shroud_c = Vector((ex + 0.078, ey + 0.008, 0.198))
    add_tube_between(bm_red, shroud_c + Vector((-0.018, 0.0, 0.0)), shroud_c + Vector((0.028, 0.0, 0.0)), 0.094, 0.084, 28)
    add_tube_between(bm_bumper, shroud_c + Vector((0.024, 0.0, 0.0)), shroud_c + Vector((0.034, 0.0, 0.0)), 0.064, 0.060, 24)
    add_rounded_box(bm_bumper, Vector((ex + 0.096, ey + 0.072, 0.278)), (0.026, 0.062, 0.018), 0.006, 2)

    # Intake carburetor + cylindrical pleated air filter box (forward side of engine)
    add_rounded_box(bm_eng, Vector((ex + 0.018, ey + 0.105, 0.232)), (0.056, 0.056, 0.068), 0.008, 2)
    add_tube_between(bm_bumper, Vector((ex + 0.022, ey + 0.145, 0.242)), Vector((ex + 0.022, ey + 0.220, 0.258)), 0.044, 0.042, 24)
    add_tube_between(bm_steel, Vector((ex + 0.022, ey + 0.218, 0.258)), Vector((ex + 0.022, ey + 0.228, 0.258)), 0.046, 0.044, 24)

    # Curved exhaust header pipe + perforated heat-shielded rear muffler above rear axle
    header_pts = [
        Vector((ex - 0.024, ey - 0.082, 0.258)),
        Vector((ex - 0.016, ey - 0.145, 0.295)),
        Vector((ex + 0.025, ey - 0.225, 0.340)),
        Vector((ex + 0.062, ey - 0.320, 0.352)),
    ]
    add_swept_tube(bm_steel, header_pts, 0.0175, segments=16, cap=True)
    muf_p0 = Vector((ex + 0.065, ey - 0.320, 0.352))
    muf_p1 = Vector((ex + 0.065, ey - 0.510, 0.356))
    add_tube_between(bm_exhaust, muf_p0, muf_p1, 0.048, 0.048, 24)
    add_tube_between(bm_steel, muf_p1, muf_p1 + Vector((0.0, -0.022, -0.006)), 0.021, 0.019, 18)
    # Muffler support strap & frame stay
    add_tube_between(bm_steel, Vector((ex + 0.065, ey - 0.42, 0.305)), Vector((ex + 0.02, -0.52, 0.185)), 0.007, 0.007, 10)

    # Drivetrain: centrifugal clutch drum, rear anodized gold sprocket, chain run & guard
    x_ch = 0.232
    y_cl, z_cl = ey - 0.032, 0.150
    y_ax, z_ax = -0.52, 0.145
    add_tube_between(bm_frame, Vector((x_ch - 0.018, y_cl, z_cl)), Vector((x_ch + 0.022, y_cl, z_cl)), 0.052, 0.052, 24)
    add_tube_between(bm_gold, Vector((x_ch - 0.006, y_ax, z_ax)), Vector((x_ch + 0.006, y_ax, z_ax)), 0.092, 0.092, 36)
    add_tube_between(bm_frame, Vector((x_ch - 0.018, y_ax, z_ax)), Vector((x_ch + 0.018, y_ax, z_ax)), 0.038, 0.038, 20)
    # Upper and lower chain runs
    add_tube_between(bm_exhaust, Vector((x_ch, y_cl, z_cl + 0.046)), Vector((x_ch, y_ax, z_ax + 0.088)), 0.009, 0.009, 10)
    add_tube_between(bm_exhaust, Vector((x_ch, y_cl, z_cl - 0.046)), Vector((x_ch, y_ax, z_ax - 0.088)), 0.009, 0.009, 10)
    # Sculpted molded chain guard covering clutch and top sprocket run
    guard_pts = [
        (y_cl + 0.058, z_cl - 0.010),
        (y_cl + 0.042, z_cl + 0.068),
        (y_ax - 0.022, z_ax + 0.106),
        (y_ax - 0.106, z_ax + 0.025),
        (y_ax - 0.098, z_ax - 0.055),
        (y_cl - 0.040, z_cl - 0.060),
    ]
    add_extruded_polygon(bm_bumper, guard_pts, depth_min=x_ch - 0.024, depth_max=x_ch + 0.024, axis="X", bevel_width=0.006, bevel_segs=2)

    # Fuel feed hose from center tank rearward to carburetor
    fuel_hose = [
        Vector((0.02, 0.14, 0.125)),
        Vector((0.18, 0.02, 0.112)),
        Vector((ex - 0.02, ey + 0.125, 0.185)),
        Vector((ex + 0.012, ey + 0.105, 0.215)),
    ]
    add_swept_tube(bm_rubber, fuel_hose, 0.0046, segments=10, cap=True)


def build_kart_chassis():
    clear_scene()

    tex_carbon = make_carbon_pbr_textures("TexKartCarbon", size=512)
    tex_disc = make_brake_disc_pbr_textures("TexKartBrakeDisc", size=256)
    tex_num = make_number_plate_texture(
        "TexKartNumPlate",
        number_str="07",
        size=256,
        bg_rgb=(0.94, 0.95, 0.96),
        text_rgb=(0.06, 0.07, 0.09),
        accent_rgb=(0.82, 0.10, 0.11),
    )

    mat_frame = _make_pbr_metal("ChassisFrame", (0.14, 0.15, 0.17), metallic=0.84, rough_base=0.30)
    mat_steel = _make_pbr_metal("KartSteel", (0.78, 0.80, 0.84), metallic=0.94, rough_base=0.22)
    mat_alu = _make_pbr_metal("KartFloorAlu", (0.70, 0.73, 0.78), metallic=0.92, rough_base=0.28)
    mat_eng = _make_pbr_metal("KartEngineAlu", (0.62, 0.64, 0.68), metallic=0.86, rough_base=0.36)
    mat_exhaust = _make_pbr_metal("KartExhaustDark", (0.18, 0.16, 0.15), metallic=0.82, rough_base=0.38)
    mat_gold = _make_pbr_metal("KartGoldAnodized", (0.84, 0.66, 0.22), metallic=0.92, rough_base=0.24)
    mat_red = make_mat(
        "ChassisRed",
        (0.78, 0.08, 0.09),
        metallic=0.18,
        roughness=0.24,
        coat=0.80,
        coat_roughness=0.08,
    )
    mat_white = make_mat(
        "ChassisWhite",
        (0.92, 0.93, 0.94),
        metallic=0.08,
        roughness=0.28,
        coat=0.60,
        coat_roughness=0.10,
    )
    mat_bumper = _make_pbr_plastic("KartPlasticBlack", (0.052, 0.055, 0.062), rough_base=0.58)
    mat_seat = _make_pbr_plastic("KartSeat", (0.062, 0.065, 0.072), rough_base=0.54, coat=0.12, coat_roughness=0.28)
    mat_rubber = _make_pbr_plastic("KartRubber", (0.045, 0.047, 0.052), rough_base=0.82, grain_amp=0.018, normal_strength=1.2)
    mat_carbon = make_mat(
        "KartCarbon",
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
        "KartBrakeDisc",
        (0.60, 0.62, 0.66),
        metallic=0.94,
        roughness=0.26,
        image=tex_disc["albedo"],
        normal_image=tex_disc["normal"],
        normal_strength=1.2,
        orm_image=tex_disc["orm"],
        image_extension="EXTEND",
    )
    mat_tank = _make_pbr_plastic("KartFuelTank", (0.82, 0.80, 0.72), rough_base=0.44, grain_amp=0.014, normal_strength=0.8)
    mat_num = make_mat(
        "KartNumPlate",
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
        "KartRainLight",
        (0.92, 0.10, 0.08),
        metallic=0.0,
        roughness=0.18,
        coat=0.90,
        coat_roughness=0.06,
        emission=(1.0, 0.08, 0.06),
        emission_strength=3.0,
    )

    bm_frame = bmesh.new()
    bm_steel = bmesh.new()
    bm_alu = bmesh.new()
    bm_eng = bmesh.new()
    bm_exhaust = bmesh.new()
    bm_gold = bmesh.new()
    bm_red = bmesh.new()
    bm_white = bmesh.new()
    bm_bumper = bmesh.new()
    bm_seat = bmesh.new()
    bm_rubber = bmesh.new()
    bm_carbon = bmesh.new()
    bm_disc = bmesh.new()
    bm_tank = bmesh.new()
    bm_num = bmesh.new()
    bm_led = bmesh.new()

    _build_tubular_frame(bm_frame, bm_steel, bm_red)
    _build_floor_and_seat(bm_alu, bm_carbon, bm_seat, bm_rubber, bm_steel)
    _build_bodywork_and_fuel_tank(bm_bumper, bm_red, bm_white, bm_carbon, bm_tank, bm_rubber, bm_num, bm_steel, bm_led)
    _build_rear_axle_and_brakes(bm_steel, bm_frame, bm_red, bm_gold, bm_disc, bm_rubber)
    _build_engine_and_drivetrain(bm_eng, bm_frame, bm_red, bm_gold, bm_exhaust, bm_steel, bm_bumper, bm_rubber)

    objs = [
        finalize_object("ChassisFrame", bm_frame, mat_frame, smooth=True, edge_split_deg=40.0, auto_uv_scale=3.5),
        finalize_object("KartSteel", bm_steel, mat_steel, smooth=True, edge_split_deg=38.0, auto_uv_scale=4.5),
        finalize_object("KartFloorAlu", bm_alu, mat_alu, smooth=True, edge_split_deg=38.0, auto_uv_scale=3.0),
        finalize_object("KartEngineAlu", bm_eng, mat_eng, smooth=True, edge_split_deg=38.0, auto_uv_scale=5.0),
        finalize_object("KartExhaustDark", bm_exhaust, mat_exhaust, smooth=True, edge_split_deg=42.0, auto_uv_scale=4.5),
        finalize_object("KartGoldAnodized", bm_gold, mat_gold, smooth=True, edge_split_deg=40.0, auto_uv_scale=5.0),
        finalize_object("ChassisRed", bm_red, mat_red, smooth=True, edge_split_deg=46.0, auto_uv_scale=2.5),
        finalize_object("ChassisWhite", bm_white, mat_white, smooth=True, edge_split_deg=46.0, auto_uv_scale=2.5),
        finalize_object("KartBumper", bm_bumper, mat_bumper, smooth=True, edge_split_deg=46.0, auto_uv_scale=None),
        finalize_object("KartSeat", bm_seat, mat_seat, smooth=True, edge_split_deg=50.0, auto_uv_scale=3.0),
        finalize_object("KartRubber", bm_rubber, mat_rubber, smooth=True, edge_split_deg=52.0, auto_uv_scale=6.0),
        finalize_object("KartCarbon", bm_carbon, mat_carbon, smooth=True, edge_split_deg=44.0, auto_uv_scale=7.0),
        finalize_object("KartBrakeDisc", bm_disc, mat_disc, smooth=True, edge_split_deg=36.0, auto_uv_scale=None),
        finalize_object("KartFuelTank", bm_tank, mat_tank, smooth=True, edge_split_deg=48.0, auto_uv_scale=4.0),
        finalize_object("KartNumPlate", bm_num, mat_num, smooth=False, edge_split_deg=0.0, recalc_normals=False, auto_uv_scale=None),
        finalize_object("KartRainLight", bm_led, mat_led, smooth=True, edge_split_deg=55.0, auto_uv_scale=6.0),
    ]
    joined = join_objects(objs, "KartChassis")
    export_selected_glb("kart_chassis.glb", [joined])
