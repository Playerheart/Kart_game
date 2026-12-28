"""
High-detail cockpit asset builders for Indoor Karting POV (.glb assets):
steering wheel with recessed MyChron-style telemetry display, steering column,
hex tie rod, gusseted steering knuckles, and racing pedals.
Compatible with Blender 3.6, 4.x, and 5.x (incl. Blender 5.3.1).
"""

import math

import bmesh
from mathutils import Matrix, Vector

from .geom_utils import (
    add_bolt_ring,
    add_extruded_polygon,
    add_hex_bolt,
    add_rounded_box,
    add_sphere,
    add_swept_tube,
    add_tube_between,
    add_uv_plate,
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
    make_carbon_pbr_textures,
    make_dash_screen_textures,
    make_leather_pbr_textures,
    make_plastic_grain_pbr_textures,
)


def _add_thread_grooves(bm, p0, p1, outer_r, groove_r, count=5, segments=18):
    """Adds subtle machined thread ridges between p0 and p1."""
    d = p1 - p0
    length = d.length
    if length < 1e-5 or count < 1:
        return
    step = length / float(count)
    axis = d / length
    for i in range(count):
        a = p0 + axis * (i * step)
        b = a + axis * (step * 0.52)
        c = a + axis * step
        add_tube_between(bm, a, b, groove_r, outer_r, segments=segments, cap=False)
        add_tube_between(bm, b, c, outer_r, groove_r, segments=segments, cap=False)


def _append_closed_torus_arc(
    bm,
    rings,
    centers,
    arc_lengths,
    start_idx,
    end_idx,
    major_segs,
    minor_segs,
    uv_u_tiles=2.0,
    uv_v_per_meter=16.8,
):
    """
    Appends a watertight capped torus slice spanning [start_idx .. end_idx] (modulo major_segs)
    with uniform physical-scale toroidal UVs so perforated leather never stretches.
    """
    uv_layer = get_uv_layer(bm)
    steps = (end_idx - start_idx) % major_segs
    if steps <= 0:
        return

    vert_rings = []
    v_coords = []
    total_len = arc_lengths[-1]
    prev_len = arc_lengths[start_idx]
    accum = prev_len

    for s in range(steps + 1):
        idx = (start_idx + s) % major_segs
        if s > 0:
            prev_idx = (idx - 1) % major_segs
            delta = (centers[idx] - centers[prev_idx]).length
            accum += delta
        vert_rings.append([bm.verts.new(p) for p in rings[idx]])
        v_coords.append(accum * uv_v_per_meter)

    for s in range(steps):
        r0 = vert_rings[s]
        r1 = vert_rings[s + 1]
        v0 = v_coords[s]
        v1 = v_coords[s + 1]
        for j in range(minor_segs):
            nj = (j + 1) % minor_segs
            u0 = (j / float(minor_segs)) * uv_u_tiles
            u1 = ((j + 1) / float(minor_segs)) * uv_u_tiles
            f = bm.faces.new((r0[j], r1[j], r1[nj], r0[nj]))
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u0, v1)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u1, v0)

    c_start = bm.verts.new(centers[start_idx])
    r_start = vert_rings[0]
    for j in range(minor_segs):
        nj = (j + 1) % minor_segs
        f = bm.faces.new((c_start, r_start[nj], r_start[j]))
        for lp in f.loops:
            lp[uv_layer].uv = (0.5, v_coords[0] % 1.0)

    c_end = bm.verts.new(centers[end_idx % major_segs])
    r_end = vert_rings[-1]
    for j in range(minor_segs):
        nj = (j + 1) % minor_segs
        f = bm.faces.new((c_end, r_end[j], r_end[nj]))
        for lp in f.loops:
            lp[uv_layer].uv = (0.5, v_coords[-1] % 1.0)

    _ = total_len


def _add_rim_seam_collar(bm, ring_pts, center_pt, tangent_vec, half_width=0.0024, radial_scale=1.045):
    """Wraps a raised stitched collar ring seamlessly around the elliptical wheel rim cross-section."""
    t_dir = tangent_vec.normalized()
    r_lo = [bm.verts.new(center_pt + (p - center_pt) * radial_scale - t_dir * half_width) for p in ring_pts]
    r_hi = [bm.verts.new(center_pt + (p - center_pt) * radial_scale + t_dir * half_width) for p in ring_pts]
    r_lo_in = [bm.verts.new(center_pt + (p - center_pt) * 0.96 - t_dir * half_width) for p in ring_pts]
    r_hi_in = [bm.verts.new(center_pt + (p - center_pt) * 0.96 + t_dir * half_width) for p in ring_pts]
    m = len(ring_pts)
    for j in range(m):
        nj = (j + 1) % m
        bm.faces.new((r_lo[j], r_hi[j], r_hi[nj], r_lo[nj]))
        bm.faces.new((r_lo_in[j], r_lo[j], r_lo[nj], r_lo_in[nj]))
        bm.faces.new((r_hi[j], r_hi_in[j], r_hi_in[nj], r_hi[nj]))


def _make_pbr_metal_mat(name, base_rgb, metallic, rough_base, size=256, radial=False):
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


def build_steering_wheel():
    clear_scene()

    tex_grip = make_leather_pbr_textures(
        "TexWheelGrip",
        size=256,
        base_rgb=(0.046, 0.049, 0.056),
        rough_base=0.68,
        perforated=True,
    )
    tex_stripe = make_leather_pbr_textures(
        "TexWheelYellow",
        size=256,
        base_rgb=(0.95, 0.76, 0.08),
        rough_base=0.46,
        perforated=False,
    )
    tex_carbon = make_carbon_pbr_textures("TexCarbonDash", size=256)
    tex_rubber = make_plastic_grain_pbr_textures(
        "TexDashRubber",
        size=256,
        base_rgb=(0.050, 0.054, 0.062),
        rough_base=0.78,
        grain_amp=0.020,
        normal_strength=1.5,
    )
    tex_dash = make_dash_screen_textures(
        "TexDashScreen",
        width=512,
        height=256,
        speed_str="64",
        rpm_str="11240",
        lap_str="0:34.8",
        delta_str="-0.18",
        temp_str="64C",
    )

    mat_grip = make_mat(
        "WheelGrip",
        (0.046, 0.049, 0.056),
        metallic=0.0,
        roughness=0.68,
        image=tex_grip["albedo"],
        normal_image=tex_grip["normal"],
        normal_strength=1.15,
        orm_image=tex_grip["orm"],
    )
    mat_stripe = make_mat(
        "WheelYellow",
        (0.95, 0.76, 0.08),
        metallic=0.0,
        roughness=0.46,
        image=tex_stripe["albedo"],
        normal_image=tex_stripe["normal"],
        normal_strength=0.65,
        orm_image=tex_stripe["orm"],
    )
    mat_hub = _make_pbr_metal_mat("WheelHubDark", (0.12, 0.13, 0.15), metallic=0.86, rough_base=0.30)
    mat_alu = _make_pbr_metal_mat("WheelAlu", (0.78, 0.81, 0.85), metallic=0.95, rough_base=0.20, radial=True)
    mat_red = make_mat("BtnRed", (0.86, 0.12, 0.12), metallic=0.14, roughness=0.30, coat=0.55, coat_roughness=0.10)
    mat_blue = make_mat("BtnBlue", (0.10, 0.44, 0.88), metallic=0.14, roughness=0.30, coat=0.55, coat_roughness=0.10)
    mat_dash = make_mat(
        "DashBody",
        (0.08, 0.09, 0.11),
        metallic=0.18,
        roughness=0.28,
        coat=0.72,
        coat_roughness=0.10,
        image=tex_carbon["albedo"],
        normal_image=tex_carbon["normal"],
        normal_strength=1.0,
        orm_image=tex_carbon["orm"],
    )
    mat_rubber = make_mat(
        "DashRubber",
        (0.050, 0.054, 0.062),
        metallic=0.0,
        roughness=0.78,
        image=tex_rubber["albedo"],
        normal_image=tex_rubber["normal"],
        normal_strength=1.1,
        orm_image=tex_rubber["orm"],
    )
    mat_screen = make_mat(
        "DashScreen",
        (0.04, 0.06, 0.08),
        metallic=0.0,
        roughness=0.10,
        coat=0.95,
        coat_roughness=0.04,
        emission_strength=1.65,
        image=tex_dash["albedo"],
        emission_image=tex_dash["emission"],
        image_extension="EXTEND",
        emission_extension="EXTEND",
        backface_culling=True,
    )
    mat_shift_led = make_mat(
        "DashShiftLed",
        (0.95, 0.24, 0.08),
        metallic=0.0,
        roughness=0.14,
        coat=0.90,
        coat_roughness=0.06,
        emission=(1.0, 0.30, 0.08),
        emission_strength=2.2,
    )

    major_segs = 120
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
        bolster = 0.0034 * (c ** 4)
        thumb = 0.0030 * (
            math.exp(-((deg - 28.0) / 8.0) ** 2)
            + math.exp(-((deg - 152.0) / 8.0) ** 2)
        )
        return tube_r + bolster + thumb

    centers = [rim_point(2.0 * math.pi * i / major_segs) for i in range(major_segs)]
    arc_lengths = [0.0]
    for i in range(1, major_segs):
        arc_lengths.append(arc_lengths[-1] + (centers[i] - centers[i - 1]).length)

    tangents = []
    rings_rim = []
    normal_y = Vector((0.0, 1.0, 0.0))
    for i in range(major_segs):
        theta = 2.0 * math.pi * i / major_segs
        c = centers[i]
        nxt = centers[(i + 1) % major_segs]
        prv = centers[(i - 1) % major_segs]
        tangent = (nxt - prv).normalized()
        tangents.append(tangent)
        binorm = tangent.cross(normal_y).normalized()
        r = tube_radius_at(theta)
        ring = []
        for j in range(minor_segs):
            phi = 2.0 * math.pi * j / minor_segs
            # Subtle inner-back palm contour ridge for racing grip realism
            grip_flat = 1.0 - 0.05 * max(0.0, math.sin(phi))
            pt = (
                c
                + binorm * (math.cos(phi) * r * 0.94 * grip_flat)
                + normal_y * (math.sin(phi) * r * 1.12)
            )
            ring.append(pt)
        rings_rim.append(ring)

    def is_marker_seg(i):
        deg = math.degrees((2.0 * math.pi * i / major_segs) % (2.0 * math.pi))
        return (84.0 <= deg <= 96.0) or (26.0 <= deg <= 32.0) or (148.0 <= deg <= 154.0)

    bm_rim = bmesh.new()
    bm_yel = bmesh.new()
    bm_rub = bmesh.new()

    # Group contiguous arc runs so each slice is watertight and receives continuous toroidal UVs
    flags = [is_marker_seg(i) for i in range(major_segs)]
    start = 0
    while start < major_segs:
        cur_flag = flags[start]
        end = start
        while end < major_segs and flags[end] == cur_flag:
            end += 1
        target_bm = bm_yel if cur_flag else bm_rim
        _append_closed_torus_arc(
            target_bm,
            rings_rim,
            centers,
            arc_lengths,
            start,
            end % major_segs,
            major_segs,
            minor_segs,
            uv_u_tiles=2.0,
            uv_v_per_meter=16.8,
        )
        # Raised rubberized seam collars where yellow leather bands meet perforated grip
        if cur_flag:
            for boundary_idx in (start, end % major_segs):
                _add_rim_seam_collar(
                    bm_rub,
                    rings_rim[boundary_idx],
                    centers[boundary_idx],
                    tangents[boundary_idx],
                    half_width=0.0022,
                    radial_scale=1.045,
                )
        start = end

    # Sculpted anodized CNC spokes & center hub
    bm_hub = bmesh.new()
    bm_alu = bmesh.new()

    # Central horizontal hub mounting plate
    add_extruded_polygon(
        bm_hub,
        [
            (-0.044, -0.056),
            (0.044, -0.056),
            (0.052, -0.022),
            (0.042, 0.012),
            (-0.042, 0.012),
            (-0.052, -0.022),
        ],
        depth_min=0.003,
        depth_max=0.012,
        axis="Y",
        bevel_width=0.0018,
        bevel_segs=2,
    )

    # Left & right split motorsport spokes with weight-relief slots
    for sx in (-1.0, 1.0):
        # Upper rail
        add_extruded_polygon(
            bm_hub,
            [
                (sx * 0.042, -0.016),
                (sx * 0.156, -0.010),
                (sx * 0.156, -0.002),
                (sx * 0.042, -0.004),
            ],
            depth_min=0.004,
            depth_max=0.012,
            axis="Y",
            bevel_width=0.0014,
            bevel_segs=2,
        )
        # Lower rail
        add_extruded_polygon(
            bm_hub,
            [
                (sx * 0.042, -0.040),
                (sx * 0.156, -0.036),
                (sx * 0.156, -0.027),
                (sx * 0.042, -0.028),
            ],
            depth_min=0.004,
            depth_max=0.012,
            axis="Y",
            bevel_width=0.0014,
            bevel_segs=2,
        )
        # Outer rim flare gusset and inner button bridge
        add_rounded_box(bm_hub, Vector((sx * 0.146, 0.008, -0.020)), (0.022, 0.009, 0.032), 0.002, 2)
        add_rounded_box(bm_hub, Vector((sx * 0.072, 0.008, -0.022)), (0.026, 0.009, 0.034), 0.002, 2)
        # Lower angled spokes embedding cleanly inside the flat-bottom rim (z ~ -0.120)
        add_extruded_polygon(
            bm_hub,
            [
                (sx * 0.020, -0.044),
                (sx * 0.044, -0.044),
                (sx * 0.056, -0.120),
                (sx * 0.030, -0.120),
            ],
            depth_min=0.004,
            depth_max=0.012,
            axis="Y",
            bevel_width=0.0014,
            bevel_segs=2,
        )
        # Machined brushed aluminum trim strips recessed along the front of the lower spokes
        add_rounded_box(
            bm_alu,
            Vector((sx * 0.038, 0.0032, -0.082)),
            (0.008, 0.0024, 0.052),
            0.0008,
            1,
            Matrix.Rotation(math.radians(-sx * 8.5), 4, "Y"),
        )

    # Cross brace connecting lower spokes
    add_rounded_box(bm_hub, Vector((0.0, 0.008, -0.074)), (0.084, 0.008, 0.020), 0.002, 2)
    # Rear splined hub boss & quick-release flange
    add_tube_between(bm_hub, Vector((0.0, -0.002, -0.022)), Vector((0.0, 0.048, -0.022)), 0.042, 0.036, 36)
    add_tube_between(bm_alu, Vector((0.0, 0.046, -0.022)), Vector((0.0, 0.056, -0.022)), 0.039, 0.037, 36)
    add_tube_between(bm_hub, Vector((0.0, 0.055, -0.022)), Vector((0.0, 0.068, -0.022)), 0.031, 0.028, 28)

    # Rear CNC bracket supporting the MyChron dash housing (eliminates floating dash)
    add_rounded_box(bm_alu, Vector((0.0, -0.003, 0.010)), (0.056, 0.008, 0.058), 0.002, 2)
    add_rounded_box(bm_hub, Vector((0.0, -0.010, -0.008)), (0.062, 0.010, 0.014), 0.002, 2)

    # Center hub cap, bolt ring, and decorative rivets
    add_tube_between(bm_alu, Vector((0.0, -0.005, -0.022)), Vector((0.0, 0.003, -0.022)), 0.016, 0.015, 24)
    add_tube_between(bm_hub, Vector((0.0, -0.0065, -0.022)), Vector((0.0, -0.003, -0.022)), 0.008, 0.008, 18)
    for lx in (-0.020, 0.0, 0.020):
        add_hex_bolt(bm_alu, Vector((lx, 0.004, -0.074)), Vector((lx, 0.000, -0.074)), 0.0038, segments=6)

    bm_red = bmesh.new()
    bm_blue = bmesh.new()

    # Hub 6-bolt steering-wheel mounting circle (recessed red anodized washers + silver hex heads)
    for k in range(6):
        a = k * math.pi / 3.0 + math.pi / 6.0
        bx, bz = 0.029 * math.cos(a), -0.022 + 0.029 * math.sin(a)
        add_tube_between(bm_red, Vector((bx, -0.001, bz)), Vector((bx, 0.004, bz)), 0.0054, 0.0054, 16)
        add_hex_bolt(bm_alu, Vector((bx, 0.000, bz)), Vector((bx, -0.0045, bz)), 0.0034, segments=6)

    # Spoke thumb-accessible pit-limiter / radio pushbuttons with raised bezels
    for sx, target_bm in ((-1.0, bm_red), (1.0, bm_blue)):
        add_tube_between(bm_hub, Vector((sx * 0.072, 0.004, -0.022)), Vector((sx * 0.072, -0.002, -0.022)), 0.0092, 0.0088, 20)
        add_tube_between(target_bm, Vector((sx * 0.072, 0.001, -0.022)), Vector((sx * 0.072, -0.007, -0.022)), 0.0068, 0.0064, 20)

    # MyChron-style carbon dash housing widened so buttons & bolts NEVER overlap DashScreen
    # Screen: x in [-0.052, 0.052], z in [0.012, 0.064] (exact 2:1 aspect for 512x256 texture)
    bm_dash = bmesh.new()
    bm_scr = bmesh.new()
    bm_led = bmesh.new()

    # Main housing body (front face y = -0.032)
    add_rounded_box(bm_dash, Vector((0.0, -0.020, 0.036)), (0.156, 0.024, 0.086), 0.006, 3)
    # Recessed bezel frame (front face y = -0.0372 -> 4.2 mm real depth over screen at y = -0.0330)
    add_rounded_box(bm_dash, Vector((0.0, -0.0342, 0.0685)), (0.154, 0.006, 0.009), 0.002, 2)
    add_rounded_box(bm_dash, Vector((0.0, -0.0342, 0.0025)), (0.154, 0.006, 0.019), 0.002, 2)
    add_rounded_box(bm_dash, Vector((-0.065, -0.0342, 0.038)), (0.026, 0.006, 0.056), 0.002, 2)
    add_rounded_box(bm_dash, Vector((0.065, -0.0342, 0.038)), (0.026, 0.006, 0.056), 0.002, 2)
    # Anti-glare upper sun hood
    add_rounded_box(bm_dash, Vector((0.0, -0.0390, 0.0755)), (0.152, 0.016, 0.009), 0.0025, 2)

    # Side elastomeric bumper guards + bottom connector grommets
    for sx in (-1.0, 1.0):
        add_rounded_box(bm_rub, Vector((sx * 0.080, -0.020, 0.036)), (0.008, 0.026, 0.066), 0.003, 2)
        add_tube_between(
            bm_rub,
            Vector((sx * 0.032, -0.009, 0.004)),
            Vector((sx * 0.032, -0.004, -0.008)),
            0.0055,
            0.0046,
            14,
        )

    # Twin braided rear sensor cables (RPM/temp + magnetic lap beacon)
    right_cable = [
        Vector((0.032, -0.006, -0.006)),
        Vector((0.044, 0.018, -0.020)),
        Vector((0.034, 0.040, -0.034)),
        Vector((0.014, 0.056, -0.038)),
    ]
    left_cable = [
        Vector((-0.032, -0.006, -0.006)),
        Vector((-0.042, 0.018, -0.022)),
        Vector((-0.032, 0.038, -0.036)),
        Vector((-0.016, 0.054, -0.038)),
    ]
    add_swept_tube(bm_rub, right_cable, 0.0032, segments=12, cap=True)
    add_swept_tube(bm_rub, left_cable, 0.0028, segments=12, cap=True)

    # Side bezel buttons strictly outside DashScreen bounds (|x| = 0.065 vs screen edge 0.052)
    for sx in (-1.0, 1.0):
        # Upper blue button (menu/view)
        add_tube_between(bm_rub, Vector((sx * 0.065, -0.0368, 0.049)), Vector((sx * 0.065, -0.0390, 0.049)), 0.0066, 0.0064, 18)
        add_tube_between(bm_blue, Vector((sx * 0.065, -0.0372, 0.049)), Vector((sx * 0.065, -0.0422, 0.049)), 0.0050, 0.0046, 18)
        # Lower red button (OK/power)
        add_tube_between(bm_rub, Vector((sx * 0.065, -0.0368, 0.027)), Vector((sx * 0.065, -0.0390, 0.027)), 0.0066, 0.0064, 18)
        add_tube_between(bm_red, Vector((sx * 0.065, -0.0372, 0.027)), Vector((sx * 0.065, -0.0422, 0.027)), 0.0050, 0.0046, 18)

    # Corner bezel hex fasteners (well clear of both screen and side buttons)
    for bx in (-0.0715, 0.0715):
        for bz in (0.0020, 0.0700):
            add_hex_bolt(bm_alu, Vector((bx, -0.0368, bz)), Vector((bx, -0.0396, bz)), 0.0027, segments=6)

    # Upper bezel shift-light LED array (5 glowing lenses inside dark rubber bezels)
    for lx in (-0.036, -0.018, 0.0, 0.018, 0.036):
        add_tube_between(bm_rub, Vector((lx, -0.0368, 0.0685)), Vector((lx, -0.0388, 0.0685)), 0.0034, 0.0032, 14)
        add_sphere(bm_led, Vector((lx, -0.0386, 0.0685)), 0.0023, (1.0, 0.72, 1.0), u_segs=14, v_segs=10)

    # Recessed high-resolution LCD telemetry plate facing -Y (toward driver)
    add_uv_plate(bm_scr, Vector((0.0, -0.0330, 0.038)), 0.104, 0.052, normal_axis="-Y")

    objs = [
        finalize_object("RimGrip", bm_rim, mat_grip, smooth=True, edge_split_deg=65.0, recalc_normals=True),
        finalize_object("RimStripe", bm_yel, mat_stripe, smooth=True, edge_split_deg=65.0, recalc_normals=True),
        finalize_object("WheelHubDark", bm_hub, mat_hub, smooth=True, edge_split_deg=40.0, auto_uv_scale=5.0),
        finalize_object("WheelAlu", bm_alu, mat_alu, smooth=True, edge_split_deg=36.0, auto_uv_scale=5.0),
        finalize_object("BtnRed", bm_red, mat_red, smooth=True, edge_split_deg=45.0, auto_uv_scale=6.0),
        finalize_object("BtnBlue", bm_blue, mat_blue, smooth=True, edge_split_deg=45.0, auto_uv_scale=6.0),
        finalize_object("DashBody", bm_dash, mat_dash, smooth=True, edge_split_deg=40.0, auto_uv_scale=9.0),
        finalize_object("DashRubber", bm_rub, mat_rubber, smooth=True, edge_split_deg=50.0, auto_uv_scale=8.0),
        finalize_object("DashScreen", bm_scr, mat_screen, smooth=False, edge_split_deg=0.0, recalc_normals=False),
        finalize_object("DashShiftLed", bm_led, mat_shift_led, smooth=True, edge_split_deg=60.0, auto_uv_scale=8.0),
    ]
    joined = join_objects(objs, "SteeringWheel")
    export_selected_glb("steering_wheel.glb", [joined])


def build_steering_column():
    clear_scene()
    mat_steel = _make_pbr_metal_mat("SteelCol", (0.74, 0.77, 0.82), metallic=0.93, rough_base=0.22)
    mat_dark = _make_pbr_metal_mat("ColAnodized", (0.14, 0.15, 0.18), metallic=0.78, rough_base=0.34)
    mat_brass = _make_pbr_metal_mat("ColBrass", (0.80, 0.64, 0.25), metallic=0.90, rough_base=0.26)

    bm_st = bmesh.new()
    bm_dk = bmesh.new()
    bm_br = bmesh.new()

    # Main chromoly steering shaft
    add_tube_between(bm_st, Vector((0.0, 0.010, 0.0)), Vector((0.0, 0.482, 0.0)), 0.0115, 0.0115, 32)
    # Upper hub splined receiver collar + flange + radial set bolts
    add_tube_between(bm_dk, Vector((0.0, 0.022, 0.0)), Vector((0.0, 0.095, 0.0)), 0.0175, 0.0165, 28)
    add_tube_between(bm_st, Vector((0.0, 0.020, 0.0)), Vector((0.0, 0.026, 0.0)), 0.0205, 0.0195, 28)
    add_tube_between(bm_st, Vector((0.0, 0.092, 0.0)), Vector((0.0, 0.098, 0.0)), 0.0155, 0.0155, 24)
    add_bolt_ring(bm_st, Vector((0.0, 0.048, 0.0)), 0.0180, 4, 0.0030, 0.0055, axis="Y", phase=0.785)
    for k in range(4):
        a = k * math.pi * 0.5 + math.pi * 0.25
        p_in = Vector((math.cos(a) * 0.0165, 0.056, math.sin(a) * 0.0165))
        p_out = Vector((math.cos(a) * 0.0222, 0.056, math.sin(a) * 0.0222))
        add_hex_bolt(bm_st, p_in, p_out, 0.0032, segments=6)

    # Mid-column pillow bearing housing with bronze seals & pinch bolts
    add_tube_between(bm_dk, Vector((0.0, 0.212, 0.0)), Vector((0.0, 0.268, 0.0)), 0.0192, 0.0192, 28)
    add_rounded_box(bm_dk, Vector((0.020, 0.240, 0.0)), (0.014, 0.050, 0.022), 0.002, 2)
    for py in (0.226, 0.254):
        add_hex_bolt(bm_st, Vector((0.025, py, -0.010)), Vector((0.025, py, 0.012)), 0.0036, segments=6)
    add_tube_between(bm_br, Vector((0.0, 0.209, 0.0)), Vector((0.0, 0.214, 0.0)), 0.0158, 0.0158, 24)
    add_tube_between(bm_br, Vector((0.0, 0.266, 0.0)), Vector((0.0, 0.271, 0.0)), 0.0158, 0.0158, 24)

    # Lower bearing seat, circlip collar, and brass end cap
    add_tube_between(bm_st, Vector((0.0, 0.452, 0.0)), Vector((0.0, 0.492, 0.0)), 0.0165, 0.0142, 28)
    add_tube_between(bm_br, Vector((0.0, 0.489, 0.0)), Vector((0.0, 0.495, 0.0)), 0.0138, 0.0122, 24)

    # Sculpted pitman arm with gusset rib & dual tie-rod clevis bolts (preserves ±0.030, 0.455, -0.052..-0.032)
    add_extruded_polygon(
        bm_st,
        [
            (-0.022, 0.016),
            (0.022, 0.016),
            (0.044, -0.028),
            (0.042, -0.048),
            (-0.042, -0.048),
            (-0.044, -0.028),
        ],
        depth_min=0.448,
        depth_max=0.462,
        axis="Y",
        bevel_width=0.0020,
        bevel_segs=2,
    )
    add_rounded_box(bm_st, Vector((0.0, 0.455, -0.022)), (0.010, 0.024, 0.034), 0.002, 2)

    for sx in (-1.0, 1.0):
        bx = sx * 0.030
        add_tube_between(bm_br, Vector((bx, 0.455, -0.052)), Vector((bx, 0.455, -0.032)), 0.0076, 0.0076, 20)
        add_tube_between(bm_dk, Vector((bx, 0.455, -0.059)), Vector((bx, 0.455, -0.025)), 0.0044, 0.0044, 14)
        add_hex_bolt(bm_st, Vector((bx, 0.455, -0.059)), Vector((bx, 0.455, -0.064)), 0.0068, segments=6)
        add_hex_bolt(bm_st, Vector((bx, 0.455, -0.025)), Vector((bx, 0.455, -0.020)), 0.0068, segments=6)

    objs = [
        finalize_object("ColSteel", bm_st, mat_steel, smooth=True, edge_split_deg=38.0, auto_uv_scale=4.5),
        finalize_object("ColDark", bm_dk, mat_dark, smooth=True, edge_split_deg=38.0, auto_uv_scale=4.5),
        finalize_object("ColBrass", bm_br, mat_brass, smooth=True, edge_split_deg=42.0, auto_uv_scale=5.0),
    ]
    joined = join_objects(objs, "SteeringColumn")
    export_selected_glb("steering_column.glb", [joined])


def build_tie_rod():
    clear_scene()
    mat_alu = _make_pbr_metal_mat("RodAlu", (0.79, 0.82, 0.86), metallic=0.95, rough_base=0.20)
    mat_dark = _make_pbr_metal_mat("RodJamNut", (0.16, 0.17, 0.20), metallic=0.80, rough_base=0.32)
    mat_red = _make_pbr_metal_mat("RodCollar", (0.86, 0.14, 0.14), metallic=0.62, rough_base=0.26)
    mat_brass = _make_pbr_metal_mat("RodBrass", (0.80, 0.64, 0.25), metallic=0.90, rough_base=0.26)

    half_l = 0.195
    bm_alu = bmesh.new()
    bm_dk = bmesh.new()
    bm_rd = bmesh.new()
    bm_br = bmesh.new()

    # Hexagonal wrench-profile central billet shaft
    add_tube_between(bm_alu, Vector((0.0, -half_l + 0.032, 0.0)), Vector((0.0, half_l - 0.032, 0.0)), 0.0070, 0.0070, 6)
    # Central anodized red turnbuckle sleeve with machined grip rings & center hex boss
    add_tube_between(bm_rd, Vector((0.0, -0.046, 0.0)), Vector((0.0, 0.046, 0.0)), 0.0086, 0.0086, 20)
    add_tube_between(bm_rd, Vector((0.0, -0.011, 0.0)), Vector((0.0, 0.011, 0.0)), 0.0098, 0.0098, 6)
    for ry in (-0.045, -0.034, -0.023, 0.023, 0.034, 0.045):
        add_tube_between(bm_alu, Vector((0.0, ry - 0.0018, 0.0)), Vector((0.0, ry + 0.0018, 0.0)), 0.0092, 0.0092, 20)

    for s in (-1.0, 1.0):
        # Jam nut & threaded rod-end shank
        add_hex_bolt(
            bm_dk,
            Vector((0.0, s * (half_l - 0.035), 0.0)),
            Vector((0.0, s * (half_l - 0.022), 0.0)),
            0.0096,
            segments=6,
        )
        p_t0 = Vector((0.0, s * (half_l - 0.022), 0.0))
        p_t1 = Vector((0.0, s * (half_l - 0.008), 0.0))
        _add_thread_grooves(bm_alu, p_t0, p_t1, 0.0056, 0.0046, count=5, segments=16)

        # Forged heim joint eye, bronze spherical race, dust seals, and through bolt sleeve
        eye_c = Vector((0.0, s * half_l, 0.0))
        add_tube_between(bm_alu, eye_c + Vector((0.0, 0.0, -0.0062)), eye_c + Vector((0.0, 0.0, 0.0062)), 0.0118, 0.0118, 24)
        add_tube_between(bm_br, eye_c + Vector((0.0, 0.0, -0.0074)), eye_c + Vector((0.0, 0.0, 0.0074)), 0.0082, 0.0082, 22)
        add_tube_between(bm_dk, eye_c + Vector((0.0, 0.0, -0.0084)), eye_c + Vector((0.0, 0.0, -0.0068)), 0.0096, 0.0096, 20)
        add_tube_between(bm_dk, eye_c + Vector((0.0, 0.0, 0.0068)), eye_c + Vector((0.0, 0.0, 0.0084)), 0.0096, 0.0096, 20)
        add_tube_between(bm_dk, eye_c + Vector((0.0, 0.0, -0.0102)), eye_c + Vector((0.0, 0.0, 0.0102)), 0.0050, 0.0050, 14)

    objs = [
        finalize_object("RodAlu", bm_alu, mat_alu, smooth=True, edge_split_deg=34.0, auto_uv_scale=6.0),
        finalize_object("RodNut", bm_dk, mat_dark, smooth=True, edge_split_deg=34.0, auto_uv_scale=6.0),
        finalize_object("RodAccent", bm_rd, mat_red, smooth=True, edge_split_deg=40.0, auto_uv_scale=6.0),
        finalize_object("RodBrass", bm_br, mat_brass, smooth=True, edge_split_deg=42.0, auto_uv_scale=6.0),
    ]
    joined = join_objects(objs, "TieRod")
    export_selected_glb("tie_rod.glb", [joined])


def build_steering_knuckle(side_sign, filename):
    clear_scene()
    mat_steel = _make_pbr_metal_mat("KnuckleSteel", (0.74, 0.77, 0.82), metallic=0.92, rough_base=0.24)
    mat_dark = _make_pbr_metal_mat("KnuckleDark", (0.14, 0.15, 0.18), metallic=0.78, rough_base=0.34)
    mat_brass = _make_pbr_metal_mat("KnuckleBrass", (0.80, 0.64, 0.25), metallic=0.90, rough_base=0.26)

    s = side_sign
    inboard = -s * 0.068
    bm_st = bmesh.new()
    bm_dk = bmesh.new()
    bm_br = bmesh.new()

    # Stepped stub axle spindle + bearing shoulder + threads + hex locknut
    add_tube_between(bm_st, Vector((inboard, 0.0, 0.0)), Vector((inboard + s * 0.024, 0.0, 0.0)), 0.0155, 0.0145, 24)
    add_tube_between(bm_st, Vector((inboard + s * 0.024, 0.0, 0.0)), Vector((s * 0.018, 0.0, 0.0)), 0.0132, 0.0124, 24)
    _add_thread_grooves(bm_st, Vector((s * 0.018, 0.0, 0.0)), Vector((s * 0.032, 0.0, 0.0)), 0.0118, 0.0102, count=5, segments=20)
    add_hex_bolt(bm_dk, Vector((s * 0.024, 0.0, 0.0)), Vector((s * 0.035, 0.0, 0.0)), 0.0142, segments=6)

    # Kingpin barrel, bronze thrust washers, and hex bolt/nyloc nut
    add_tube_between(bm_st, Vector((inboard, 0.0, -0.044)), Vector((inboard, 0.0, 0.044)), 0.0168, 0.0168, 26)
    add_tube_between(bm_br, Vector((inboard, 0.0, 0.043)), Vector((inboard, 0.0, 0.047)), 0.0152, 0.0152, 22)
    add_tube_between(bm_br, Vector((inboard, 0.0, -0.047)), Vector((inboard, 0.0, -0.043)), 0.0152, 0.0152, 22)
    add_tube_between(bm_dk, Vector((inboard, 0.0, -0.056)), Vector((inboard, 0.0, 0.056)), 0.0086, 0.0086, 16)
    add_hex_bolt(bm_dk, Vector((inboard, 0.0, 0.054)), Vector((inboard, 0.0, 0.063)), 0.0118, segments=6)
    add_hex_bolt(bm_dk, Vector((inboard, 0.0, -0.054)), Vector((inboard, 0.0, -0.063)), 0.0118, segments=6)

    # Machined knuckle block & forged Ackerman steering arm with secondary adjustment boss
    add_rounded_box(bm_dk, Vector((inboard + s * 0.015, 0.0, -0.003)), (0.030, 0.030, 0.044), 0.004, 2)
    p_kp = Vector((inboard, 0.0, 0.014))
    p_bj = Vector((-s * 0.070, -0.085, 0.017))
    p_ack2 = p_kp.lerp(p_bj, 0.72)

    arm_dir = Vector((p_bj.x - p_kp.x, p_bj.y - p_kp.y, 0.0)).normalized()
    arm_nrm = Vector((-arm_dir.y, arm_dir.x, 0.0))
    pts_arm = [
        (p_kp.x + arm_nrm.x * 0.014, p_kp.y + arm_nrm.y * 0.014),
        (p_bj.x + arm_nrm.x * 0.011, p_bj.y + arm_nrm.y * 0.011),
        (p_bj.x + arm_dir.x * 0.011, p_bj.y + arm_dir.y * 0.011),
        (p_bj.x - arm_nrm.x * 0.011, p_bj.y - arm_nrm.y * 0.011),
        (p_kp.x - arm_nrm.x * 0.014, p_kp.y - arm_nrm.y * 0.014),
    ]
    add_extruded_polygon(bm_st, pts_arm, depth_min=0.010, depth_max=0.022, axis="Z", bevel_width=0.0018, bevel_segs=2)

    # Dual Ackerman hole collars + brass pivot bushing + bolt
    add_tube_between(bm_br, p_bj + Vector((0.0, 0.0, -0.012)), p_bj + Vector((0.0, 0.0, 0.012)), 0.0076, 0.0076, 18)
    add_hex_bolt(bm_dk, p_bj + Vector((0.0, 0.0, 0.010)), p_bj + Vector((0.0, 0.0, 0.016)), 0.0068, segments=6)
    add_tube_between(bm_dk, p_ack2 + Vector((0.0, 0.0, -0.0075)), p_ack2 + Vector((0.0, 0.0, 0.0075)), 0.0046, 0.0046, 14)

    objs = [
        finalize_object("KnuckleSteel", bm_st, mat_steel, smooth=True, edge_split_deg=36.0, auto_uv_scale=5.0),
        finalize_object("KnuckleDark", bm_dk, mat_dark, smooth=True, edge_split_deg=36.0, auto_uv_scale=5.0),
        finalize_object("KnuckleBrass", bm_br, mat_brass, smooth=True, edge_split_deg=42.0, auto_uv_scale=5.0),
    ]
    joined = join_objects(objs, "SteeringKnuckle")
    export_selected_glb(filename, [joined])


def build_pedal(filename, is_gas=True):
    clear_scene()
    tex_grip = make_plastic_grain_pbr_textures(
        "TexPedalGrip",
        size=256,
        base_rgb=(0.056, 0.060, 0.068),
        rough_base=0.82,
        grain_amp=0.025,
        normal_strength=1.8,
    )
    mat_alu = _make_pbr_metal_mat("PedalAlu", (0.78, 0.81, 0.85), metallic=0.94, rough_base=0.22)
    mat_rub = make_mat(
        "PedalGrip",
        (0.056, 0.060, 0.068),
        metallic=0.0,
        roughness=0.82,
        image=tex_grip["albedo"],
        normal_image=tex_grip["normal"],
        normal_strength=1.35,
        orm_image=tex_grip["orm"],
    )
    mat_dark = _make_pbr_metal_mat("PedalMount", (0.14, 0.15, 0.18), metallic=0.78, rough_base=0.35)
    mat_brass = _make_pbr_metal_mat("PedalBrass", (0.80, 0.64, 0.25), metallic=0.90, rough_base=0.26)

    bm_alu = bmesh.new()
    bm_rub = bmesh.new()
    bm_dk = bmesh.new()
    bm_br = bmesh.new()

    pw = 0.064 if is_gas else 0.082
    ph = 0.205 if is_gas else 0.175
    hw_bot = pw * 0.42
    hw_top = pw * 0.52

    # Trapezoidal billet racing pedal blade (normal facing -Y toward driver's shoe)
    blade_pts = [
        (-hw_bot, 0.008),
        (hw_bot, 0.008),
        (hw_top, ph - 0.018),
        (hw_top * 0.84, ph),
        (-hw_top * 0.84, ph),
        (-hw_top, ph - 0.018),
    ]
    add_extruded_polygon(bm_alu, blade_pts, depth_min=-0.0045, depth_max=0.0055, axis="Y", bevel_width=0.0018, bevel_segs=2)

    # Folded heel-rest stop lip with triangular side gussets
    lip_len = 0.024 if is_gas else 0.028
    add_rounded_box(bm_alu, Vector((0.0, -lip_len * 0.5, 0.018)), (pw * 1.04, lip_len, 0.012), 0.0022, 2)
    for sx in (-1.0, 1.0):
        add_extruded_polygon(
            bm_alu,
            [(-0.004, 0.022), (-lip_len + 0.002, 0.022), (-0.004, 0.044)],
            depth_min=sx * (hw_bot * 0.88) - 0.003,
            depth_max=sx * (hw_bot * 0.88) + 0.003,
            axis="X",
            bevel_width=0.0008,
            bevel_segs=1,
        )

    # Pivot sleeve, bronze end bushings, hex pivot bolts, and return-spring coils
    add_tube_between(bm_dk, Vector((-pw * 0.52, 0.0, 0.0)), Vector((pw * 0.52, 0.0, 0.0)), 0.0115, 0.0115, 22)
    for sx in (-1.0, 1.0):
        add_tube_between(
            bm_br,
            Vector((sx * pw * 0.50, 0.0, 0.0)),
            Vector((sx * pw * 0.56, 0.0, 0.0)),
            0.0128,
            0.0122,
            18,
        )
        add_hex_bolt(
            bm_alu,
            Vector((sx * pw * 0.55, 0.0, 0.0)),
            Vector((sx * pw * 0.61, 0.0, 0.0)),
            0.0072,
            segments=6,
        )
    # Coiled torsion spring visual wraps on pivot barrel
    for k in range(4):
        sx = -0.018 + k * 0.0052
        add_tube_between(
            bm_alu,
            Vector((sx, 0.0, 0.0)),
            Vector((sx + 0.0028, 0.0008, 0.0)),
            0.0148,
            0.0148,
            20,
            cap=False,
        )

    # Rear clevis bracket, cross-pin, jam nut, and throttle/brake rod
    rod_z = ph * 0.42
    for sx in (-0.0085, 0.0085):
        add_rounded_box(bm_dk, Vector((sx, 0.022, rod_z)), (0.005, 0.036, 0.022), 0.0012, 1)
    add_tube_between(bm_alu, Vector((-0.013, 0.034, rod_z)), Vector((0.013, 0.034, rod_z)), 0.0040, 0.0040, 14)
    add_hex_bolt(bm_dk, Vector((0.0, 0.040, rod_z - 0.001)), Vector((0.0, 0.048, rod_z - 0.002)), 0.0060, segments=6)
    p_rod0 = Vector((0.0, 0.034, rod_z))
    p_rod1 = Vector((0.0, 0.092, ph * 0.35))
    add_tube_between(bm_alu, p_rod0, p_rod0.lerp(p_rod1, 0.72), 0.0038, 0.0038, 14)
    _add_thread_grooves(bm_alu, p_rod0.lerp(p_rod1, 0.72), p_rod1, 0.0040, 0.0031, count=5, segments=14)

    # Anti-slip rubber grip pads with recessed channels and countersunk mounting bolts
    n_ribs = 5 if is_gas else 4
    z_start = 0.048
    z_span = ph - 0.072
    for i in range(n_ribs):
        rz = z_start + i * (z_span / max(1, n_ribs - 1))
        t_h = rz / ph
        rib_w = (hw_bot + (hw_top - hw_bot) * t_h) * 1.56
        add_rounded_box(bm_rub, Vector((0.0, -0.0068, rz)), (rib_w, 0.0058, 0.0165), 0.0018, 2)
        for bx in (-rib_w * 0.36, rib_w * 0.36):
            add_hex_bolt(bm_alu, Vector((bx, -0.0090, rz)), Vector((bx, -0.0108, rz)), 0.0024, segments=6)

    objs = [
        finalize_object("PedalAlu", bm_alu, mat_alu, smooth=True, edge_split_deg=36.0, auto_uv_scale=6.0),
        finalize_object("PedalGrip", bm_rub, mat_rub, smooth=True, edge_split_deg=44.0, auto_uv_scale=8.0),
        finalize_object("PedalMount", bm_dk, mat_dark, smooth=True, edge_split_deg=38.0, auto_uv_scale=6.0),
        finalize_object("PedalBrass", bm_br, mat_brass, smooth=True, edge_split_deg=42.0, auto_uv_scale=6.0),
    ]
    joined = join_objects(objs, "KartPedal")
    export_selected_glb(filename, [joined])
