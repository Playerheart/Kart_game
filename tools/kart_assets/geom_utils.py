"""
Procedural bmesh geometry builders and distortion-free UV helpers
for Indoor Karting POV (.glb assets).
Compatible with Blender 3.6, 4.x, and 5.x (incl. Blender 5.3.1).
"""

import math

import bmesh
from mathutils import Matrix, Vector

from .scene_utils import get_uv_layer
from .textures import TIRE_V_TREAD_HALF


def _to_vec3(p):
    return p if isinstance(p, Vector) else Vector((float(p[0]), float(p[1]), float(p[2])))


def _to_mat4(rot_matrix):
    if rot_matrix is None:
        return Matrix.Identity(4)
    if len(rot_matrix) == 3:
        return rot_matrix.to_4x4()
    return rot_matrix


def make_frame(tangent, up_hint=None):
    """Returns an orthonormal right-handed frame (x_axis, y_axis, z_axis=tangent)."""
    z_axis = _to_vec3(tangent)
    if z_axis.length < 1e-6:
        return Vector((1.0, 0.0, 0.0)), Vector((0.0, 1.0, 0.0)), Vector((0.0, 0.0, 1.0))
    z_axis = z_axis.normalized()

    if up_hint is not None:
        ref = _to_vec3(up_hint)
        if ref.length < 1e-6 or abs(ref.normalized().dot(z_axis)) > 0.96:
            ref = Vector((0.0, 0.0, 1.0)) if abs(z_axis.z) < 0.92 else Vector((1.0, 0.0, 0.0))
    else:
        ref = Vector((0.0, 0.0, 1.0)) if abs(z_axis.z) < 0.92 else Vector((1.0, 0.0, 0.0))

    x_axis = ref.cross(z_axis).normalized()
    y_axis = z_axis.cross(x_axis).normalized()
    return x_axis, y_axis, z_axis


def _ensure_quad_winding_outward(verts_r0, verts_r1, c0, c1):
    """Checks outward normal orientation for a lofted/swept ring pair."""
    m = len(verts_r0)
    if m < 3:
        return False
    score = 0.0
    mid_c = (c0 + c1) * 0.5
    step = max(1, m // 8)
    for j in range(0, m, step):
        nj = (j + 1) % m
        a = verts_r0[j].co
        b = verts_r0[nj].co
        c = verts_r1[nj].co
        d = verts_r1[j].co
        n = (b - a).cross(d - a)
        f_mid = (a + b + c + d) * 0.25
        score += n.dot(f_mid - mid_c)
    return score < 0.0


def add_tube_between(bm, p0, p1, r0, r1, segments=24, cap=True, uv_scale_u=1.0, uv_scale_v=1.0):
    """Creates a tapered cylinder or cone between p0 and p1 with cylindrical UVs."""
    p0_v = _to_vec3(p0)
    p1_v = _to_vec3(p1)
    d = p1_v - p0_v
    length = d.length
    if length < 1e-6 or segments < 3:
        return

    r0_f = max(0.0, float(r0))
    r1_f = max(0.0, float(r1))
    if r0_f < 1e-5 and r1_f < 1e-5:
        return

    uv_layer = get_uv_layer(bm)
    x_axis, y_axis, _ = make_frame(d)
    v_top = length * uv_scale_v

    if r0_f < 1e-5:
        apex = bm.verts.new(p0_v)
        ring1 = []
        for i in range(segments):
            a = 2.0 * math.pi * i / segments
            ring1.append(bm.verts.new(p1_v + (x_axis * math.cos(a) + y_axis * math.sin(a)) * r1_f))
        for i in range(segments):
            ni = (i + 1) % segments
            u0 = (i / float(segments)) * uv_scale_u
            u1 = ((i + 1) / float(segments)) * uv_scale_u
            f = bm.faces.new((apex, ring1[ni], ring1[i]))
            f.loops[0][uv_layer].uv = (0.5 * (u0 + u1), 0.0)
            f.loops[1][uv_layer].uv = (u1, v_top)
            f.loops[2][uv_layer].uv = (u0, v_top)
        if cap:
            c1 = bm.verts.new(p1_v)
            for i in range(segments):
                ni = (i + 1) % segments
                a0 = 2.0 * math.pi * i / segments
                a1 = 2.0 * math.pi * ni / segments
                f1 = bm.faces.new((c1, ring1[i], ring1[ni]))
                f1.loops[0][uv_layer].uv = (0.5, 0.5)
                f1.loops[1][uv_layer].uv = (0.5 + 0.4 * math.cos(a0), 0.5 + 0.4 * math.sin(a0))
                f1.loops[2][uv_layer].uv = (0.5 + 0.4 * math.cos(a1), 0.5 + 0.4 * math.sin(a1))
        return

    if r1_f < 1e-5:
        ring0 = []
        for i in range(segments):
            a = 2.0 * math.pi * i / segments
            ring0.append(bm.verts.new(p0_v + (x_axis * math.cos(a) + y_axis * math.sin(a)) * r0_f))
        apex = bm.verts.new(p1_v)
        for i in range(segments):
            ni = (i + 1) % segments
            u0 = (i / float(segments)) * uv_scale_u
            u1 = ((i + 1) / float(segments)) * uv_scale_u
            f = bm.faces.new((ring0[i], ring0[ni], apex))
            f.loops[0][uv_layer].uv = (u0, 0.0)
            f.loops[1][uv_layer].uv = (u1, 0.0)
            f.loops[2][uv_layer].uv = (0.5 * (u0 + u1), v_top)
        if cap:
            c0 = bm.verts.new(p0_v)
            for i in range(segments):
                ni = (i + 1) % segments
                a0 = 2.0 * math.pi * i / segments
                a1 = 2.0 * math.pi * ni / segments
                f0 = bm.faces.new((c0, ring0[ni], ring0[i]))
                f0.loops[0][uv_layer].uv = (0.5, 0.5)
                f0.loops[1][uv_layer].uv = (0.5 + 0.4 * math.cos(a1), 0.5 + 0.4 * math.sin(a1))
                f0.loops[2][uv_layer].uv = (0.5 + 0.4 * math.cos(a0), 0.5 + 0.4 * math.sin(a0))
        return

    ring0 = []
    ring1 = []
    for i in range(segments):
        a = 2.0 * math.pi * i / segments
        dir_v = x_axis * math.cos(a) + y_axis * math.sin(a)
        ring0.append(bm.verts.new(p0_v + dir_v * r0_f))
        ring1.append(bm.verts.new(p1_v + dir_v * r1_f))

    for i in range(segments):
        ni = (i + 1) % segments
        u0 = (i / float(segments)) * uv_scale_u
        u1 = ((i + 1) / float(segments)) * uv_scale_u
        f = bm.faces.new((ring0[i], ring0[ni], ring1[ni], ring1[i]))
        f.loops[0][uv_layer].uv = (u0, 0.0)
        f.loops[1][uv_layer].uv = (u1, 0.0)
        f.loops[2][uv_layer].uv = (u1, v_top)
        f.loops[3][uv_layer].uv = (u0, v_top)

    if cap:
        c0 = bm.verts.new(p0_v)
        c1 = bm.verts.new(p1_v)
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


def add_swept_tube(
    bm,
    points,
    radii,
    segments=20,
    closed=False,
    cap=True,
    uv_scale_u=1.0,
    uv_scale_v=1.0,
    up_hint=None,
    aspect_xy=None,
):
    """Sweeps a smooth parallel-transport tube along a 3D polyline with arc-length UVs."""
    pts = [_to_vec3(p) for p in points]
    n = len(pts)
    if n < 2 or segments < 3:
        return
    if closed and n < 3:
        return

    if isinstance(radii, (int, float)):
        r_list = [max(1e-5, float(radii))] * n
    else:
        r_list = [max(1e-5, float(r)) for r in radii]
        if len(r_list) != n:
            raise ValueError(f"add_swept_tube radii length ({len(r_list)}) != points length ({n})")

    sx_def, sy_def = aspect_xy if aspect_xy is not None else (1.0, 1.0)

    tangents = []
    for i in range(n):
        if closed:
            t_vec = pts[(i + 1) % n] - pts[(i - 1) % n]
        elif i == 0:
            t_vec = pts[1] - pts[0]
        elif i == n - 1:
            t_vec = pts[-1] - pts[-2]
        else:
            t_vec = pts[i + 1] - pts[i - 1]
        if t_vec.length < 1e-6:
            t_vec = tangents[-1] if tangents else Vector((0.0, 1.0, 0.0))
        tangents.append(t_vec.normalized())

    frames = []
    n0, b0, t0 = make_frame(tangents[0], up_hint=up_hint)
    frames.append((n0, b0, t0))
    for i in range(1, n):
        prev_n, _, prev_t = frames[-1]
        cur_t = tangents[i]
        rot_q = prev_t.rotation_difference(cur_t)
        cur_n = rot_q @ prev_n
        cur_n = cur_n - cur_t * cur_n.dot(cur_t)
        if cur_n.length < 1e-6:
            cur_n, cur_b, _ = make_frame(cur_t, up_hint=up_hint)
        else:
            cur_n.normalize()
            cur_b = cur_t.cross(cur_n).normalized()
        frames.append((cur_n, cur_b, cur_t))

    if closed:
        end_n, _, end_t = frames[-1]
        rot_back = end_t.rotation_difference(frames[0][2])
        closed_n = (rot_back @ end_n)
        closed_n = closed_n - frames[0][2] * closed_n.dot(frames[0][2])
        if closed_n.length > 1e-6:
            closed_n.normalize()
            dot_val = max(-1.0, min(1.0, closed_n.dot(frames[0][0])))
            sign = 1.0 if closed_n.cross(frames[0][0]).dot(frames[0][2]) >= 0.0 else -1.0
            twist_err = sign * math.acos(dot_val)
            if abs(twist_err) > 1e-4:
                adjusted = []
                for i, (fn, fb, ft) in enumerate(frames):
                    ang = twist_err * (i / float(n))
                    ca, sa = math.cos(ang), math.sin(ang)
                    nn = fn * ca + fb * sa
                    nb = -fn * sa + fb * ca
                    adjusted.append((nn.normalized(), nb.normalized(), ft))
                frames = adjusted

    uv_layer = get_uv_layer(bm)
    rings = []
    arc_s = [0.0]
    for i in range(1, n):
        arc_s.append(arc_s[-1] + (pts[i] - pts[i - 1]).length)
    closed_total_len = arc_s[-1] + ((pts[0] - pts[-1]).length if closed else 0.0)

    for i in range(n):
        fn, fb, _ = frames[i]
        r = r_list[i]
        c = pts[i]
        ring = []
        for j in range(segments):
            a = 2.0 * math.pi * j / segments
            offset = fn * (math.cos(a) * r * sx_def) + fb * (math.sin(a) * r * sy_def)
            ring.append(bm.verts.new(c + offset))
        rings.append(ring)

    limit = n if closed else n - 1
    for i in range(limit):
        ni = (i + 1) % n
        v0 = arc_s[i] * uv_scale_v
        v1 = (closed_total_len if (closed and i == n - 1) else arc_s[ni]) * uv_scale_v
        r0 = rings[i]
        r1 = rings[ni]
        for j in range(segments):
            nj = (j + 1) % segments
            u0 = (j / float(segments)) * uv_scale_u
            u1 = ((j + 1) / float(segments)) * uv_scale_u
            f = bm.faces.new((r0[j], r0[nj], r1[nj], r1[j]))
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)

    if not closed and cap:
        c0 = bm.verts.new(pts[0])
        c1 = bm.verts.new(pts[-1])
        for j in range(segments):
            nj = (j + 1) % segments
            a0 = 2.0 * math.pi * j / segments
            a1 = 2.0 * math.pi * nj / segments
            f0 = bm.faces.new((c0, rings[0][nj], rings[0][j]))
            f0.loops[0][uv_layer].uv = (0.5, 0.5)
            f0.loops[1][uv_layer].uv = (0.5 + 0.4 * math.cos(a1), 0.5 + 0.4 * math.sin(a1))
            f0.loops[2][uv_layer].uv = (0.5 + 0.4 * math.cos(a0), 0.5 + 0.4 * math.sin(a0))
            f1 = bm.faces.new((c1, rings[-1][j], rings[-1][nj]))
            f1.loops[0][uv_layer].uv = (0.5, 0.5)
            f1.loops[1][uv_layer].uv = (0.5 + 0.4 * math.cos(a0), 0.5 + 0.4 * math.sin(a0))
            f1.loops[2][uv_layer].uv = (0.5 + 0.4 * math.cos(a1), 0.5 + 0.4 * math.sin(a1))


def add_rounded_box(bm, center, size, bevel_width=0.008, bevel_segs=3, rot_matrix=None):
    """Creates a beveled rectangular box centered at `center`."""
    mat = Matrix.Translation(_to_vec3(center)) @ _to_mat4(rot_matrix)
    mat = mat @ Matrix.Diagonal((float(size[0]), float(size[1]), float(size[2]), 1.0))
    geom = bmesh.ops.create_cube(bm, size=1.0, matrix=mat)
    verts = geom["verts"]
    edges = list({e for v in verts for e in v.link_edges})
    if bevel_width > 0.0 and bevel_segs > 0:
        max_b = min(float(size[0]), float(size[1]), float(size[2])) * 0.42
        bw = min(float(bevel_width), max_b)
        if bw > 1e-6:
            bmesh.ops.bevel(
                bm,
                geom=edges,
                offset=bw,
                segments=int(bevel_segs),
                profile=0.5,
                affect="EDGES",
                clamp_overlap=True,
            )


def add_sphere(bm, center, radius, scale_xyz=(1.0, 1.0, 1.0), u_segs=24, v_segs=16, rot_matrix=None):
    """Creates a scaled and optionally rotated UV sphere."""
    mat = Matrix.Translation(_to_vec3(center)) @ _to_mat4(rot_matrix)
    mat = mat @ Matrix.Diagonal((float(scale_xyz[0]), float(scale_xyz[1]), float(scale_xyz[2]), 1.0))
    bmesh.ops.create_uvsphere(
        bm,
        u_segments=int(u_segs),
        v_segments=int(v_segs),
        radius=float(radius),
        matrix=mat,
    )


def add_torus(
    bm,
    center,
    major_r,
    minor_r,
    major_segs=48,
    minor_segs=24,
    axis="Z",
    uv_scale_u=1.0,
    uv_scale_v=1.0,
    rot_matrix=None,
):
    """
    Creates a torus with seamless tread-aligned UVs:
    v = 0.5 lies on the outer crown (matches barrier tire PBR texture).
    """
    c = _to_vec3(center)
    rot4 = _to_mat4(rot_matrix)
    uv_layer = get_uv_layer(bm)

    rings = []
    for i in range(major_segs):
        th = 2.0 * math.pi * i / major_segs
        ct, st = math.cos(th), math.sin(th)
        ring = []
        for j in range(minor_segs):
            v = j / float(minor_segs)
            phi = (v - 0.5) * 2.0 * math.pi
            rr = major_r + minor_r * math.cos(phi)
            zz = minor_r * math.sin(phi)
            if axis == "X":
                local = Vector((zz, rr * ct, rr * st))
            elif axis == "Y":
                local = Vector((rr * st, zz, rr * ct))
            else:
                local = Vector((rr * ct, rr * st, zz))
            ring.append(bm.verts.new(c + (rot4 @ local)))
        rings.append(ring)

    for i in range(major_segs):
        ni = (i + 1) % major_segs
        u0 = (i / float(major_segs)) * uv_scale_u
        u1 = ((i + 1) / float(major_segs)) * uv_scale_u
        r0 = rings[i]
        r1 = rings[ni]
        for j in range(minor_segs):
            nj = (j + 1) % minor_segs
            v0 = (j / float(minor_segs)) * uv_scale_v
            v1 = ((j + 1) / float(minor_segs)) * uv_scale_v
            f = bm.faces.new((r0[j], r1[j], r1[nj], r0[nj]))
            f.loops[0][uv_layer].uv = (u0, v0)
            f.loops[1][uv_layer].uv = (u1, v0)
            f.loops[2][uv_layer].uv = (u1, v1)
            f.loops[3][uv_layer].uv = (u0, v1)


def _compute_lathe_v_coords(profile, symmetric_tire_uv=False, arc_length_v=False, profile_v=None):
    n = len(profile)
    if profile_v is not None:
        if len(profile_v) != n:
            raise ValueError(f"profile_v length ({len(profile_v)}) != profile length ({n})")
        return [float(v) for v in profile_v]

    if n <= 1:
        return [0.0] * n

    if symmetric_tire_uv:
        # Auto-detect the outer bead-to-bead section (where axial coordinate increases monotonically).
        outer_end = n - 1
        for i in range(n - 1):
            if profile[i + 1][0] < profile[i][0] - 1e-6:
                outer_end = i
                break

        arc = [0.0]
        for i in range(outer_end):
            da = profile[i + 1][0] - profile[i][0]
            dr = profile[i + 1][1] - profile[i][1]
            arc.append(arc[-1] + math.hypot(da, dr))
        total = max(1e-6, arc[-1])
        v_list = [s / total for s in arc]

        # Inner rim-well return points map smoothly near the bead margin instead of collapsing to a constant.
        rem = (n - 1) - outer_end
        for k in range(1, rem + 1):
            t = k / float(rem + 1)
            v_list.append(0.03 * (1.0 - t))
        return v_list

    if arc_length_v:
        arc = [0.0]
        for i in range(n - 1):
            da = profile[i + 1][0] - profile[i][0]
            dr = profile[i + 1][1] - profile[i][1]
            arc.append(arc[-1] + math.hypot(da, dr))
        total = max(1e-6, arc[-1])
        return [s / total for s in arc]

    return [i / float(n - 1) for i in range(n)]


def add_lathe_profile(
    bm,
    profile,
    segs=48,
    axis="X",
    assign_tire_uv=False,
    symmetric_tire_uv=False,
    closed=None,
    arc_length_v=False,
    profile_v=None,
    uv_scale_u=1.0,
    uv_scale_v=1.0,
):
    """
    Revolves a 2D (axial, radius) profile around X, Y, or Z with continuous UVs.
    Set `profile_v` directly to lock tread bands to TIRE_V_TREAD_HALF without stretching.
    """
    n = len(profile)
    if n < 2 or segs < 3:
        return

    uv_layer = get_uv_layer(bm)
    v_coords = _compute_lathe_v_coords(
        profile,
        symmetric_tire_uv=symmetric_tire_uv,
        arc_length_v=arc_length_v,
        profile_v=profile_v,
    )

    rings = []
    for ax, r in profile:
        if r <= 1e-5:
            if axis == "X":
                rings.append([bm.verts.new(Vector((ax, 0.0, 0.0)))])
            elif axis == "Y":
                rings.append([bm.verts.new(Vector((0.0, ax, 0.0)))])
            else:
                rings.append([bm.verts.new(Vector((0.0, 0.0, ax)))])
        else:
            ring = []
            for i in range(segs):
                a = 2.0 * math.pi * i / segs
                ca, sa = math.cos(a), math.sin(a)
                if axis == "X":
                    ring.append(bm.verts.new(Vector((ax, r * ca, r * sa))))
                elif axis == "Y":
                    ring.append(bm.verts.new(Vector((r * sa, ax, r * ca))))
                else:
                    ring.append(bm.verts.new(Vector((r * ca, r * sa, ax))))
            rings.append(ring)

    is_closed = assign_tire_uv if closed is None else bool(closed)
    seg_count = n if is_closed else n - 1

    for p in range(seg_count):
        np = (p + 1) % n
        r0 = rings[p]
        r1 = rings[np]
        v0 = v_coords[p] * uv_scale_v
        v1 = (0.0 if (is_closed and p == n - 1 and symmetric_tire_uv) else v_coords[np]) * uv_scale_v
        if is_closed and p == n - 1 and not symmetric_tire_uv:
            v1 = uv_scale_v

        if len(r0) == 1 and len(r1) > 1:
            for i in range(segs):
                ni = (i + 1) % segs
                u0 = (i / float(segs)) * uv_scale_u
                u1 = ((i + 1) / float(segs)) * uv_scale_u
                f = bm.faces.new((r0[0], r1[ni], r1[i]))
                f.loops[0][uv_layer].uv = (0.5 * (u0 + u1), v0)
                f.loops[1][uv_layer].uv = (u1, v1)
                f.loops[2][uv_layer].uv = (u0, v1)
        elif len(r0) > 1 and len(r1) == 1:
            for i in range(segs):
                ni = (i + 1) % segs
                u0 = (i / float(segs)) * uv_scale_u
                u1 = ((i + 1) / float(segs)) * uv_scale_u
                f = bm.faces.new((r0[i], r0[ni], r1[0]))
                f.loops[0][uv_layer].uv = (u0, v0)
                f.loops[1][uv_layer].uv = (u1, v0)
                f.loops[2][uv_layer].uv = (0.5 * (u0 + u1), v1)
        elif len(r0) > 1 and len(r1) > 1:
            for i in range(segs):
                ni = (i + 1) % segs
                u0 = (i / float(segs)) * uv_scale_u
                u1 = ((i + 1) / float(segs)) * uv_scale_u
                f = bm.faces.new((r0[i], r0[ni], r1[ni], r1[i]))
                f.loops[0][uv_layer].uv = (u0, v0)
                f.loops[1][uv_layer].uv = (u1, v0)
                f.loops[2][uv_layer].uv = (u1, v1)
                f.loops[3][uv_layer].uv = (u0, v1)


def build_slick_tire_profile_with_uv(half_width, outer_radius, rim_radius, tread_v_half=TIRE_V_TREAD_HALF):
    """
    Returns (profile, profile_v) for a kart slick tire whose tread band maps
    accurately onto |v - 0.5| <= tread_v_half for make_slick_tire_pbr_textures.
    """
    hw = float(half_width)
    r_out = float(outer_radius)
    r_rim = float(rim_radius)
    sh_margin = 0.06
    v_tr_lo = 0.5 - tread_v_half
    v_tr_hi = 0.5 + tread_v_half
    v_sh_lo = v_tr_lo - sh_margin
    v_sh_hi = v_tr_hi + sh_margin

    profile = [
        (-hw * 0.92, r_rim),
        (-hw * 0.97, r_rim + (r_out - r_rim) * 0.30),
        (-hw * 1.00, r_rim + (r_out - r_rim) * 0.58),
        (-hw * 0.99, r_out * 0.87),
        (-hw * 0.94, r_out * 0.95),
        (-hw * 0.85, r_out * 0.985),
        (-hw * 0.72, r_out * 0.997),
        (-hw * 0.36, r_out * 1.000),
        (0.0, r_out * 1.001),
        (hw * 0.36, r_out * 1.000),
        (hw * 0.72, r_out * 0.997),
        (hw * 0.85, r_out * 0.985),
        (hw * 0.94, r_out * 0.95),
        (hw * 0.99, r_out * 0.87),
        (hw * 1.00, r_rim + (r_out - r_rim) * 0.58),
        (hw * 0.97, r_rim + (r_out - r_rim) * 0.30),
        (hw * 0.92, r_rim),
        (hw * 0.76, r_rim * 0.94),
        (-hw * 0.76, r_rim * 0.94),
    ]
    profile_v = [
        0.00,
        v_sh_lo * 0.36,
        v_sh_lo * 0.70,
        v_sh_lo,
        v_tr_lo,
        v_tr_lo + tread_v_half * 0.14,
        v_tr_lo + tread_v_half * 0.30,
        v_tr_lo + tread_v_half * 0.65,
        0.50,
        v_tr_hi - tread_v_half * 0.65,
        v_tr_hi - tread_v_half * 0.30,
        v_tr_hi - tread_v_half * 0.14,
        v_tr_hi,
        v_sh_hi,
        1.0 - v_sh_lo * 0.70,
        1.0 - v_sh_lo * 0.36,
        1.00,
        0.025,
        0.008,
    ]
    return profile, profile_v


def add_swept_band(bm, pts_xy, z_bot, z_top, thickness, closed=True, uv_scale_u=1.0, uv_scale_v=1.0):
    """Sweeps a chamfered bumper/rail band along an XY contour with outward normals and arc-length UVs."""
    n = len(pts_xy)
    if n < 2:
        return

    cx = sum(p[0] for p in pts_xy) / n
    cy = sum(p[1] for p in pts_xy) / n
    centroid = Vector((cx, cy, 0.0))

    half_t = thickness * 0.5
    cham_z = min(0.024, (z_top - z_bot) * 0.24)
    cham_x = min(0.015, half_t * 0.45)
    section = [
        (-half_t, z_bot + cham_z),
        (-half_t + cham_x, z_bot),
        (half_t - cham_x, z_bot),
        (half_t, z_bot + cham_z),
        (half_t, z_top - cham_z),
        (half_t - cham_x, z_top),
        (-half_t + cham_x, z_top),
        (-half_t, z_top - cham_z),
    ]
    m = len(section)
    sec_v = [0.0]
    for j in range(1, m + 1):
        p_a = section[j - 1]
        p_b = section[j % m]
        sec_v.append(sec_v[-1] + math.hypot(p_b[0] - p_a[0], p_b[1] - p_a[1]))

    rings = []
    centers = []
    arc_u = [0.0]
    for i in range(n):
        p_cur = Vector((pts_xy[i][0], pts_xy[i][1], 0.0))
        if i > 0:
            arc_u.append(arc_u[-1] + (p_cur - centers[-1]).length)
        centers.append(p_cur)
        p_nxt = Vector((pts_xy[(i + 1) % n][0], pts_xy[(i + 1) % n][1], 0.0)) if (closed or i < n - 1) else p_cur
        p_prv = Vector((pts_xy[(i - 1) % n][0], pts_xy[(i - 1) % n][1], 0.0)) if (closed or i > 0) else p_cur
        tang = p_nxt - p_prv
        if tang.length < 1e-6:
            tang = Vector((1.0, 0.0, 0.0))
        else:
            tang.normalize()
        out_n = Vector((tang.y, -tang.x, 0.0))
        if closed and out_n.dot(p_cur - centroid) < 0.0:
            out_n = -out_n
        ring = [
            bm.verts.new(Vector((p_cur.x + out_n.x * s_off, p_cur.y + out_n.y * s_off, s_z)))
            for s_off, s_z in section
        ]
        rings.append(ring)

    z_mid = (z_bot + z_top) * 0.5
    flip = _ensure_quad_winding_outward(
        rings[0],
        rings[1 % n],
        Vector((centers[0].x, centers[0].y, z_mid)),
        Vector((centers[1 % n].x, centers[1 % n].y, z_mid)),
    )

    uv_layer = get_uv_layer(bm)
    total_closed_u = arc_u[-1] + ((centers[0] - centers[-1]).length if closed else 0.0)
    limit = n if closed else n - 1
    for i in range(limit):
        ni = (i + 1) % n
        r0 = rings[i]
        r1 = rings[ni]
        u0 = arc_u[i] * uv_scale_u
        u1 = (total_closed_u if (closed and i == n - 1) else arc_u[ni]) * uv_scale_u
        for j in range(m):
            nj = (j + 1) % m
            v0 = sec_v[j] * uv_scale_v
            v1 = sec_v[j + 1] * uv_scale_v
            if flip:
                f = bm.faces.new((r0[j], r0[nj], r1[nj], r1[j]))
                f.loops[0][uv_layer].uv = (u0, v0)
                f.loops[1][uv_layer].uv = (u0, v1)
                f.loops[2][uv_layer].uv = (u1, v1)
                f.loops[3][uv_layer].uv = (u1, v0)
            else:
                f = bm.faces.new((r0[j], r1[j], r1[nj], r0[nj]))
                f.loops[0][uv_layer].uv = (u0, v0)
                f.loops[1][uv_layer].uv = (u1, v0)
                f.loops[2][uv_layer].uv = (u1, v1)
                f.loops[3][uv_layer].uv = (u0, v1)

    if not closed:
        c0 = bm.verts.new(sum((v.co for v in rings[0]), Vector()) / m)
        c1 = bm.verts.new(sum((v.co for v in rings[-1]), Vector()) / m)
        for j in range(m):
            nj = (j + 1) % m
            if flip:
                bm.faces.new((c0, rings[0][j], rings[0][nj]))
                bm.faces.new((c1, rings[-1][nj], rings[-1][j]))
            else:
                bm.faces.new((c0, rings[0][nj], rings[0][j]))
                bm.faces.new((c1, rings[-1][j], rings[-1][nj]))


def add_lofted_tube(
    bm,
    sections,
    uv_scale_u=1.0,
    uv_scale_v=1.0,
    cap_start=True,
    cap_end=True,
    arc_length_v=True,
    v_coords=None,
):
    """Lofts a sequence of matched closed rings with outward winding and arc-length V coordinates."""
    n = len(sections)
    if n < 2:
        return
    m = len(sections[0])
    if m < 3:
        return

    for idx, sec in enumerate(sections):
        if len(sec) != m:
            raise ValueError(f"add_lofted_tube section {idx} has {len(sec)} verts, expected {m}")

    uv_layer = get_uv_layer(bm)
    rings = [[bm.verts.new(_to_vec3(p)) for p in sec] for sec in sections]
    centroids = [sum((v.co for v in ring), Vector()) / float(m) for ring in rings]

    if v_coords is not None:
        if len(v_coords) != n:
            raise ValueError(f"v_coords length ({len(v_coords)}) != sections length ({n})")
        vs = [float(v) * uv_scale_v for v in v_coords]
    elif arc_length_v:
        arc = [0.0]
        for i in range(1, n):
            arc.append(arc[-1] + (centroids[i] - centroids[i - 1]).length)
        vs = [s * uv_scale_v for s in arc]
    else:
        vs = [(i / float(n - 1)) * uv_scale_v for i in range(n)]

    flip = _ensure_quad_winding_outward(rings[0], rings[1], centroids[0], centroids[1])

    for i in range(n - 1):
        v0, v1 = vs[i], vs[i + 1]
        r0, r1 = rings[i], rings[i + 1]
        for j in range(m):
            nj = (j + 1) % m
            u0 = (j / float(m)) * uv_scale_u
            u1 = ((j + 1) / float(m)) * uv_scale_u
            if flip:
                f = bm.faces.new((r0[j], r1[j], r1[nj], r0[nj]))
                f.loops[0][uv_layer].uv = (u0, v0)
                f.loops[1][uv_layer].uv = (u0, v1)
                f.loops[2][uv_layer].uv = (u1, v1)
                f.loops[3][uv_layer].uv = (u1, v0)
            else:
                f = bm.faces.new((r0[j], r0[nj], r1[nj], r1[j]))
                f.loops[0][uv_layer].uv = (u0, v0)
                f.loops[1][uv_layer].uv = (u1, v0)
                f.loops[2][uv_layer].uv = (u1, v1)
                f.loops[3][uv_layer].uv = (u0, v1)

    if cap_start:
        c0 = bm.verts.new(centroids[0])
        for j in range(m):
            nj = (j + 1) % m
            verts = (c0, rings[0][j], rings[0][nj]) if flip else (c0, rings[0][nj], rings[0][j])
            f = bm.faces.new(verts)
            for lp in f.loops:
                lp[uv_layer].uv = (0.5, vs[0])

    if cap_end:
        c1 = bm.verts.new(centroids[-1])
        for j in range(m):
            nj = (j + 1) % m
            verts = (c1, rings[-1][nj], rings[-1][j]) if flip else (c1, rings[-1][j], rings[-1][nj])
            f = bm.faces.new(verts)
            for lp in f.loops:
                lp[uv_layer].uv = (0.5, vs[-1])


def make_oval_ring(
    center,
    rx,
    rz,
    segs=32,
    axis="Y",
    rot_matrix=None,
    twist=0.0,
    harmonic_fn=None,
):
    """Generates a closed elliptical (optionally anatomically shaped) vertex ring."""
    c = _to_vec3(center)
    rot4 = _to_mat4(rot_matrix)
    ring = []
    for j in range(segs):
        a = 2.0 * math.pi * j / segs + twist
        mod = float(harmonic_fn(a)) if harmonic_fn is not None else 1.0
        ca = math.cos(a) * rx * mod
        sa = math.sin(a) * rz * mod
        if axis == "X":
            local = Vector((0.0, ca, sa))
        elif axis == "Z":
            local = Vector((ca, sa, 0.0))
        else:
            local = Vector((ca, 0.0, sa))
        ring.append(c + (rot4 @ local))
    return ring


_make_oval_ring = make_oval_ring


def add_disc_with_planar_uv(bm, center, radius, thickness=0.006, segs=36, axis="X"):
    """Creates a thin disc/rotor whose flat caps receive centered [0..1] planar UVs."""
    c = _to_vec3(center)
    half_t = thickness * 0.5
    uv_layer = get_uv_layer(bm)

    ring_neg = []
    ring_pos = []
    uv_pts = []
    for i in range(segs):
        a = 2.0 * math.pi * i / segs
        ca, sa = math.cos(a), math.sin(a)
        uv_pts.append((0.5 + 0.49 * ca, 0.5 + 0.49 * sa))
        if axis == "X":
            ring_neg.append(bm.verts.new(c + Vector((-half_t, radius * ca, radius * sa))))
            ring_pos.append(bm.verts.new(c + Vector((half_t, radius * ca, radius * sa))))
        elif axis == "Y":
            ring_neg.append(bm.verts.new(c + Vector((radius * sa, -half_t, radius * ca))))
            ring_pos.append(bm.verts.new(c + Vector((radius * sa, half_t, radius * ca))))
        else:
            ring_neg.append(bm.verts.new(c + Vector((radius * ca, radius * sa, -half_t))))
            ring_pos.append(bm.verts.new(c + Vector((radius * ca, radius * sa, half_t))))

    for i in range(segs):
        ni = (i + 1) % segs
        f = bm.faces.new((ring_neg[i], ring_neg[ni], ring_pos[ni], ring_pos[i]))
        u0 = i / float(segs)
        u1 = (i + 1) / float(segs)
        f.loops[0][uv_layer].uv = (u0, 0.0)
        f.loops[1][uv_layer].uv = (u1, 0.0)
        f.loops[2][uv_layer].uv = (u1, 0.08)
        f.loops[3][uv_layer].uv = (u0, 0.08)

    if axis == "X":
        c_neg = bm.verts.new(c + Vector((-half_t, 0.0, 0.0)))
        c_pos = bm.verts.new(c + Vector((half_t, 0.0, 0.0)))
    elif axis == "Y":
        c_neg = bm.verts.new(c + Vector((0.0, -half_t, 0.0)))
        c_pos = bm.verts.new(c + Vector((0.0, half_t, 0.0)))
    else:
        c_neg = bm.verts.new(c + Vector((0.0, 0.0, -half_t)))
        c_pos = bm.verts.new(c + Vector((0.0, 0.0, half_t)))

    for i in range(segs):
        ni = (i + 1) % segs
        f0 = bm.faces.new((c_neg, ring_neg[ni], ring_neg[i]))
        f0.loops[0][uv_layer].uv = (0.5, 0.5)
        f0.loops[1][uv_layer].uv = uv_pts[ni]
        f0.loops[2][uv_layer].uv = uv_pts[i]

        f1 = bm.faces.new((c_pos, ring_pos[i], ring_pos[ni]))
        f1.loops[0][uv_layer].uv = (0.5, 0.5)
        f1.loops[1][uv_layer].uv = uv_pts[i]
        f1.loops[2][uv_layer].uv = uv_pts[ni]


def add_uv_quad(bm, v0, v1, v2, v3, uv0=(0.0, 0.0), uv1=(1.0, 0.0), uv2=(1.0, 1.0), uv3=(0.0, 1.0)):
    """Adds a single oriented quad with explicit UV coordinates."""
    uv_layer = get_uv_layer(bm)
    verts = [bm.verts.new(_to_vec3(p)) for p in (v0, v1, v2, v3)]
    f = bm.faces.new(verts)
    for lp, uv in zip(f.loops, (uv0, uv1, uv2, uv3)):
        lp[uv_layer].uv = uv
    return f


def add_uv_plate(bm, center, width, height, normal_axis="-Y", rot_matrix=None):
    """
    Creates a flat rectangular display/decal quad with un-mirrored [0..1] UVs
    facing the requested kart-space axis (-Y, +Y, -X, +X, or +Z).
    """
    c = _to_vec3(center)
    rot4 = _to_mat4(rot_matrix)
    hw = float(width) * 0.5
    hh = float(height) * 0.5

    if normal_axis == "-Y":
        corners = (Vector((-hw, 0.0, -hh)), Vector((hw, 0.0, -hh)), Vector((hw, 0.0, hh)), Vector((-hw, 0.0, hh)))
    elif normal_axis == "+Y":
        corners = (Vector((hw, 0.0, -hh)), Vector((-hw, 0.0, -hh)), Vector((-hw, 0.0, hh)), Vector((hw, 0.0, hh)))
    elif normal_axis == "-X":
        corners = (Vector((0.0, hw, -hh)), Vector((0.0, -hw, -hh)), Vector((0.0, -hw, hh)), Vector((0.0, hw, hh)))
    elif normal_axis == "+X":
        corners = (Vector((0.0, -hw, -hh)), Vector((0.0, hw, -hh)), Vector((0.0, hw, hh)), Vector((0.0, -hw, hh)))
    else:
        corners = (Vector((-hw, -hh, 0.0)), Vector((hw, -hh, 0.0)), Vector((hw, hh, 0.0)), Vector((-hw, hh, 0.0)))

    world_pts = [c + (rot4 @ pt) for pt in corners]
    return add_uv_quad(bm, world_pts[0], world_pts[1], world_pts[2], world_pts[3])


def add_hex_bolt(bm, p_base, p_tip, radius, segments=6):
    """Adds a crisp low-profile hexagonal bolt head or nut."""
    add_tube_between(bm, p_base, p_tip, radius, radius * 0.96, segments=segments, cap=True)


def add_bolt_ring(bm, center, ring_radius, count, bolt_radius, bolt_height, axis="X", phase=0.0, segments=6):
    """Places a circular ring of hex bolts oriented along X, Y, or Z."""
    c = _to_vec3(center)
    for k in range(count):
        a = phase + 2.0 * math.pi * k / count
        ca, sa = math.cos(a), math.sin(a)
        if axis == "X":
            p0 = c + Vector((0.0, ca * ring_radius, sa * ring_radius))
            p1 = p0 + Vector((bolt_height, 0.0, 0.0))
        elif axis == "Y":
            p0 = c + Vector((ca * ring_radius, 0.0, sa * ring_radius))
            p1 = p0 + Vector((0.0, bolt_height, 0.0))
        else:
            p0 = c + Vector((ca * ring_radius, sa * ring_radius, 0.0))
            p1 = p0 + Vector((0.0, 0.0, bolt_height))
        add_hex_bolt(bm, p0, p1, bolt_radius, segments=segments)


def add_cooling_fins(bm, center, count, pitch, fin_size, axis="Z", rot_matrix=None, bevel_width=0.0012):
    """Builds stacked cooling fins (e.g., for air-cooled 4-stroke kart engine cylinder heads)."""
    c = _to_vec3(center)
    rot4 = _to_mat4(rot_matrix)
    start_off = -0.5 * (count - 1) * pitch
    for i in range(count):
        off = start_off + i * pitch
        if axis == "X":
            local = Vector((off, 0.0, 0.0))
        elif axis == "Y":
            local = Vector((0.0, off, 0.0))
        else:
            local = Vector((0.0, 0.0, off))
        add_rounded_box(bm, c + (rot4 @ local), fin_size, bevel_width=bevel_width, bevel_segs=1, rot_matrix=rot4)


def add_extruded_polygon(
    bm,
    pts_2d,
    depth_min,
    depth_max,
    axis="Z",
    bevel_width=0.0,
    bevel_segs=2,
    rot_matrix=None,
    offset=(0.0, 0.0, 0.0),
):
    """Extrudes a 2D polygon along X, Y, or Z with consistent outward winding."""
    n = len(pts_2d)
    if n < 3:
        return

    # Enforce CCW 2D winding via signed shoelace area.
    area2 = 0.0
    for i in range(n):
        x0, y0 = pts_2d[i]
        x1, y1 = pts_2d[(i + 1) % n]
        area2 += x0 * y1 - x1 * y0
    ordered = list(pts_2d) if area2 >= 0.0 else list(reversed(pts_2d))

    off_v = _to_vec3(offset)
    rot4 = _to_mat4(rot_matrix)

    def _to_world(u, v, d):
        if axis == "X":
            local = Vector((d, u, v))
        elif axis == "Y":
            local = Vector((u, d, v))
        else:
            local = Vector((u, v, d))
        return off_v + (rot4 @ local)

    ring_lo = [bm.verts.new(_to_world(u, v, depth_min)) for u, v in ordered]
    ring_hi = [bm.verts.new(_to_world(u, v, depth_max)) for u, v in ordered]

    for i in range(n):
        ni = (i + 1) % n
        bm.faces.new((ring_lo[i], ring_lo[ni], ring_hi[ni], ring_hi[i]))

    bm.faces.new(tuple(reversed(ring_lo)))
    bm.faces.new(tuple(ring_hi))

    if bevel_width > 0.0 and bevel_segs > 0:
        edges = list({e for v in (ring_lo + ring_hi) for e in v.link_edges})
        bw = min(float(bevel_width), abs(depth_max - depth_min) * 0.42)
        if bw > 1e-6:
            bmesh.ops.bevel(
                bm,
                geom=edges,
                offset=bw,
                segments=int(bevel_segs),
                profile=0.5,
                affect="EDGES",
                clamp_overlap=True,
            )
