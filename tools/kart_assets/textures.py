"""
Procedural PBR texture generator for Indoor Karting POV (.glb assets).
Produces packed sRGB Albedo/Emission maps plus Non-Color OpenGL Tangent-Space
Normal maps (Y+) and glTF ORM maps (R=AO, G=Roughness, B=Metallic).
"""

import array
import math

from .scene_utils import create_packed_image

# Half-width of the slick tire tread band in V space (center is v = 0.5).
# Shared with geom_utils.py / build_kart.py so UV bands stay aligned with profile rings.
TIRE_V_TREAD_HALF = 0.24

_FONT_5X7 = {
    "0": (".###.", "#...#", "#..##", "#.#.#", "##..#", "#...#", ".###."),
    "1": ("..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "2": (".###.", "#...#", "....#", "..##.", ".#...", "#....", "#####"),
    "3": ("####.", "....#", "....#", ".###.", "....#", "....#", "####."),
    "4": ("...#.", "..##.", ".#.#.", "#..#.", "#####", "...#.", "...#."),
    "5": ("#####", "#....", "####.", "....#", "....#", "#...#", ".###."),
    "6": (".###.", "#....", "####.", "#...#", "#...#", "#...#", ".###."),
    "7": ("#####", "....#", "...#.", "..#..", ".#...", ".#...", ".#..."),
    "8": (".###.", "#...#", "#...#", ".###.", "#...#", "#...#", ".###."),
    "9": (".###.", "#...#", "#...#", ".####", "....#", "....#", ".###."),
    "A": (".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "B": ("####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."),
    "C": (".####", "#....", "#....", "#....", "#....", "#....", ".####"),
    "D": ("####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."),
    "E": ("#####", "#....", "#....", "####.", "#....", "#....", "#####"),
    "F": ("#####", "#....", "#....", "####.", "#....", "#....", "#...."),
    "G": (".####", "#....", "#....", "#..##", "#...#", "#...#", ".####"),
    "H": ("#...#", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "I": (".###.", "..#..", "..#..", "..#..", "..#..", "..#..", ".###."),
    "J": ("..###", "...#.", "...#.", "...#.", "#..#.", "#..#.", ".##.."),
    "K": ("#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"),
    "L": ("#....", "#....", "#....", "#....", "#....", "#....", "#####"),
    "M": ("#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"),
    "N": ("#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"),
    "O": (".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "P": ("####.", "#...#", "#...#", "####.", "#....", "#....", "#...."),
    "Q": (".###.", "#...#", "#...#", "#...#", "#.#.#", "#..#.", ".##.#"),
    "R": ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    "S": (".####", "#....", "#....", ".###.", "....#", "....#", "####."),
    "T": ("#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."),
    "U": ("#...#", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."),
    "V": ("#...#", "#...#", "#...#", "#...#", "#...#", ".#.#.", "..#.."),
    "W": ("#...#", "#...#", "#...#", "#.#.#", "#.#.#", "##.##", "#...#"),
    "X": ("#...#", "#...#", ".#.#.", "..#..", ".#.#.", "#...#", "#...#"),
    "Y": ("#...#", "#...#", ".#.#.", "..#..", "..#..", "..#..", "..#.."),
    "Z": ("#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"),
    ":": (".....", "..#..", "..#..", ".....", "..#..", "..#..", "....."),
    ".": (".....", ".....", ".....", ".....", ".....", ".##..", ".##.."),
    ",": (".....", ".....", ".....", ".....", "..##.", "..##.", ".#..."),
    "-": (".....", ".....", ".....", ".###.", ".....", ".....", "....."),
    "+": (".....", "..#..", "..#..", "#####", "..#..", "..#..", "....."),
    "/": ("....#", "...#.", "...#.", "..#..", ".#...", ".#...", "#...."),
    "%": ("##..#", "##.#.", "...#.", "..#..", ".#...", ".#.##", "#..##"),
    "!": ("..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."),
    "'": ("..#..", "..#..", ".#...", ".....", ".....", ".....", "....."),
    "°": (".##..", "#..#.", "#..#.", ".##..", ".....", ".....", "....."),
    " ": (".....", ".....", ".....", ".....", ".....", ".....", "....."),
}


def _clamp01(v):
    if v < 0.0:
        return 0.0
    if v > 1.0:
        return 1.0
    return v


def _alloc_rgba(width, height):
    return array.array("f", [0.0]) * (width * height * 4)


def _alloc_height(width, height):
    return array.array("f", [0.0]) * (width * height)


def _hash2d(ix, iy, seed=0):
    h = (ix * 374761393 + iy * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    h ^= h >> 16
    return h * (1.0 / 4294967295.0)


def _periodic_value_noise(x, y, width, height, freq_x, freq_y, seed=0):
    gx = (x / float(width)) * freq_x
    gy = (y / float(height)) * freq_y
    x0 = int(math.floor(gx))
    y0 = int(math.floor(gy))
    fx = gx - x0
    fy = gy - y0
    sx = fx * fx * (3.0 - 2.0 * fx)
    sy = fy * fy * (3.0 - 2.0 * fy)

    ix0 = x0 % freq_x
    ix1 = (ix0 + 1) % freq_x
    iy0 = y0 % freq_y
    iy1 = (iy0 + 1) % freq_y

    n00 = _hash2d(ix0, iy0, seed)
    n10 = _hash2d(ix1, iy0, seed)
    n01 = _hash2d(ix0, iy1, seed)
    n11 = _hash2d(ix1, iy1, seed)

    nx0 = n00 + (n10 - n00) * sx
    nx1 = n01 + (n11 - n01) * sx
    return nx0 + (nx1 - nx0) * sy


def _height_to_normal_rgba(heights, width, height, strength=2.0, wrap_x=True, wrap_y=True):
    """Converts scalar heightfield (bottom-to-top rows) to OpenGL tangent-space normal RGBA."""
    buf = _alloc_rgba(width, height)
    sqrt = math.sqrt
    wm1 = width - 1
    hm1 = height - 1

    for y in range(height):
        if wrap_y:
            ym = (y - 1) % height
            yp = (y + 1) % height
            sy_scale = strength
        else:
            ym = 0 if y == 0 else y - 1
            yp = hm1 if y == hm1 else y + 1
            sy_scale = strength * 2.0 if (y == 0 or y == hm1) else strength

        row_cur = y * width
        row_m = ym * width
        row_p = yp * width

        for x in range(width):
            if wrap_x:
                xm = (x - 1) % width
                xp = (x + 1) % width
                sx_scale = strength
            else:
                xm = 0 if x == 0 else x - 1
                xp = wm1 if x == wm1 else x + 1
                sx_scale = strength * 2.0 if (x == 0 or x == wm1) else strength

            nx = (heights[row_cur + xm] - heights[row_cur + xp]) * sx_scale
            ny = (heights[row_m + x] - heights[row_p + x]) * sy_scale
            inv_len = 1.0 / sqrt(nx * nx + ny * ny + 1.0)

            idx = (row_cur + x) * 4
            buf[idx] = nx * inv_len * 0.5 + 0.5
            buf[idx + 1] = ny * inv_len * 0.5 + 0.5
            buf[idx + 2] = inv_len * 0.5 + 0.5
            buf[idx + 3] = 1.0

    return buf


def _fill_rect(buf, width, height, x0, y0, x1, y1, rgb):
    ix0 = max(0, int(x0))
    iy0 = max(0, int(y0))
    ix1 = min(width, int(x1))
    iy1 = min(height, int(y1))
    r, g, b = _clamp01(rgb[0]), _clamp01(rgb[1]), _clamp01(rgb[2])
    for y in range(iy0, iy1):
        row_off = y * width
        for x in range(ix0, ix1):
            idx = (row_off + x) * 4
            buf[idx] = r
            buf[idx + 1] = g
            buf[idx + 2] = b
            buf[idx + 3] = 1.0


def _text_width(text, scale, bold=False):
    if not text:
        return 0
    extra = max(1, scale // 4) if bold else 0
    return (len(text) * 6 - 1) * scale + extra


def _draw_text(buf, width, height, text, x0, y0, scale, rgb, bold=False):
    cur_x = int(x0)
    base_y = int(y0)
    for ch in text.upper():
        glyph = _FONT_5X7.get(ch, _FONT_5X7[" "])
        for row_idx, row_str in enumerate(glyph):
            py = base_y + (6 - row_idx) * scale
            for col_idx, cell in enumerate(row_str):
                if cell == "#":
                    px = cur_x + col_idx * scale
                    extra = max(1, scale // 4) if bold else 0
                    _fill_rect(buf, width, height, px, py, px + scale + extra, py + scale, rgb)
        cur_x += 6 * scale


def make_suit_pbr_textures(name_prefix="TexSuit", size=512, base_rgb=(0.105, 0.112, 0.126)):
    """
    Seamless solid-color Nomex racing suit fabric PBR set (no contrast grid lines).
    Fine 2x2 diagonal twill weave + subtle fiber nap gives uniform cloth realism across joints.
    """
    albedo_buf = _alloc_rgba(size, size)
    orm_buf = _alloc_rgba(size, size)
    heights = _alloc_height(size, size)
    br, bg, bb = base_rgb

    for y in range(size):
        row_off = y * size
        for x in range(size):
            # 2x2 twill weave (4-pixel diagonal period, tiles cleanly on power-of-2 sizes)
            p_diag = (x + y) & 3
            p_cross = (x - y) & 3
            warp_wave = 0.5 + 0.5 * math.cos(((x & 3) - 1.5) * 1.15)
            weft_wave = 0.5 + 0.5 * math.cos(((y & 3) - 1.5) * 1.15)
            if p_diag < 2:
                weave_h = 0.62 + 0.28 * warp_wave
                sheen_delta = 0.008
            else:
                weave_h = 0.28 + 0.24 * weft_wave
                sheen_delta = -0.007

            # Very gentle micro-grain and broad cloth nap (stays visually uniform)
            fine = (_hash2d(x, y, 17) - 0.5) * 0.014
            nap = (_periodic_value_noise(x, y, size, size, 8, 8, 31) - 0.5) * 0.016
            cross_rib = 0.03 if p_cross == 0 else 0.0

            h = _clamp01(weave_h * 0.85 + cross_rib + fine * 0.8)
            heights[row_off + x] = h

            color_shift = sheen_delta + fine * 0.45 + nap * 0.55
            idx = (row_off + x) * 4
            albedo_buf[idx] = _clamp01(br + color_shift)
            albedo_buf[idx + 1] = _clamp01(bg + color_shift)
            albedo_buf[idx + 2] = _clamp01(bb + color_shift * 1.05)
            albedo_buf[idx + 3] = 1.0

            ao = 0.84 + 0.16 * h
            rough = _clamp01(0.84 + (0.5 - weave_h) * 0.08 + fine * 0.6)
            orm_buf[idx] = ao
            orm_buf[idx + 1] = rough
            orm_buf[idx + 2] = 0.0
            orm_buf[idx + 3] = 1.0

    normal_buf = _height_to_normal_rgba(heights, size, size, strength=1.75, wrap_x=True, wrap_y=True)
    return {
        "albedo": create_packed_image(f"{name_prefix}_Albedo", size, size, albedo_buf, is_color=True),
        "normal": create_packed_image(f"{name_prefix}_Normal", size, size, normal_buf, is_color=False),
        "orm": create_packed_image(f"{name_prefix}_ORM", size, size, orm_buf, is_color=False),
    }


def make_carbon_pbr_textures(name_prefix="TexCarbon", size=256):
    """2x2 diagonal twill carbon fiber with resin clearcoat roughness variation."""
    albedo_buf = _alloc_rgba(size, size)
    orm_buf = _alloc_rgba(size, size)
    heights = _alloc_height(size, size)

    cell = 4
    for y in range(size):
        row_off = y * size
        py = (y // cell) & 3
        fy = (y % cell) / float(cell)
        for x in range(size):
            px = (x // cell) & 3
            fx = (x % cell) / float(cell)
            phase = (px + py) & 3
            if phase < 2:
                ridge = math.sin(fx * math.pi)
                strand = 0.90 + 0.10 * math.sin((y % cell) * 1.57)
                h = 0.42 + 0.56 * ridge * strand
                v = 0.068 + 0.052 * ridge
                rough = 0.28 + 0.09 * (1.0 - ridge)
                metal = 0.07
            else:
                ridge = math.sin(fy * math.pi)
                strand = 0.90 + 0.10 * math.sin((x % cell) * 1.57)
                h = 0.16 + 0.48 * ridge * strand
                v = 0.028 + 0.026 * ridge
                rough = 0.34 + 0.11 * (1.0 - ridge)
                metal = 0.04

            heights[row_off + x] = _clamp01(h)
            idx = (row_off + x) * 4
            albedo_buf[idx] = _clamp01(v)
            albedo_buf[idx + 1] = _clamp01(v * 1.03)
            albedo_buf[idx + 2] = _clamp01(v * 1.12)
            albedo_buf[idx + 3] = 1.0

            orm_buf[idx] = 0.84 + 0.16 * h
            orm_buf[idx + 1] = _clamp01(rough)
            orm_buf[idx + 2] = metal
            orm_buf[idx + 3] = 1.0

    normal_buf = _height_to_normal_rgba(heights, size, size, strength=2.6, wrap_x=True, wrap_y=True)
    return {
        "albedo": create_packed_image(f"{name_prefix}_Albedo", size, size, albedo_buf, is_color=True),
        "normal": create_packed_image(f"{name_prefix}_Normal", size, size, normal_buf, is_color=False),
        "orm": create_packed_image(f"{name_prefix}_ORM", size, size, orm_buf, is_color=False),
    }


def make_slick_tire_pbr_textures(name_prefix="TexSlickTire", width=1024, height=512):
    """
    Karting slick tire PBR set.
    U = circumference (periodic), V = cross-section (0 = left bead, 0.5 = tread center, 1 = right bead).
    Tread spans |v - 0.5| < TIRE_V_TREAD_HALF.
    """
    albedo_buf = _alloc_rgba(width, height)
    orm_buf = _alloc_rgba(width, height)
    heights = _alloc_height(width, height)

    tread_h = TIRE_V_TREAD_HALF
    shoulder_end = tread_h + 0.06
    two_pi = 2.0 * math.pi
    dimp_v_list = (0.045, 0.145)
    dimp_u_list = (0.0, 0.125, 0.25, 0.375, 0.5, 0.625, 0.75, 0.875)
    dimp_v_r = 0.010
    dimp_u_r = 0.0050  # 1:1 circular ratio on 2:1 UV aspect (no overlap across 8 indicators)

    for y in range(height):
        v = y / float(max(1, height - 1))
        dist = abs(v - 0.5)
        row_off = y * width
        for x in range(width):
            u = x / float(width)
            ang = u * two_pi

            grain = (_periodic_value_noise(x, y, width, height, 64, 32, 43) - 0.5) * 0.025
            micro = (_hash2d(x, y, 71) - 0.5) * 0.018
            streak = math.sin(v * 140.0 + 0.6 * math.sin(ang * 5.0)) * 0.012
            is_paint = False

            if dist < tread_h:
                # Scrubbed racing slick tread with subtle wear crown and dimpled indicators
                wear = max(0.0, 1.0 - (dist / tread_h) ** 1.6)
                base = 0.064 + 0.056 * wear + streak * 0.65 + grain * 0.65 + micro * 0.45
                r, g, b = base * 1.03, base * 0.99, base * 0.94
                h = 0.54 + streak * 1.4 + grain * 2.2 + micro * 0.9
                ao = 0.90 + 0.10 * wear
                rough = 0.60 + 0.14 * (1.0 - wear) + grain * 0.8

                # Discrete circular wear indicator dimples around tread circumference
                dimp_hit = False
                for dimp_v in dimp_v_list:
                    dv = abs(dist - dimp_v)
                    if dv < dimp_v_r:
                        dv_n = dv / dimp_v_r
                        for dimp_u in dimp_u_list:
                            du_raw = abs(((u - dimp_u + 0.5) % 1.0) - 0.5)
                            if du_raw < dimp_u_r:
                                du_n = du_raw / dimp_u_r
                                rad_sq = du_n * du_n + dv_n * dv_n
                                if rad_sq < 1.0:
                                    depth = 1.0 - rad_sq
                                    h -= 0.42 * depth
                                    shade_d = 1.0 - 0.38 * depth
                                    r *= shade_d
                                    g *= shade_d
                                    b *= shade_d
                                    ao *= 1.0 - 0.28 * depth
                                    dimp_hit = True
                                    break
                        if dimp_hit:
                            break

                # Faint chalk alignment marks on outer tread edge
                if tread_h - 0.036 < dist < tread_h - 0.008:
                    for tick_u in (0.0, 0.5):
                        du = abs(((u - tick_u + 0.5) % 1.0) - 0.5)
                        if du < 0.013:
                            r, g, b = 0.72, 0.66, 0.36
                            rough = 0.72
                            ao = max(ao, 0.94)
                            break

                # Faint mold parting seam along exact centerline
                if dist < 0.003:
                    h -= 0.08
                    r *= 0.82
                    g *= 0.82
                    b *= 0.82
            elif dist < shoulder_end:
                t = (dist - tread_h) / (shoulder_end - tread_h)
                base = 0.062 - 0.010 * t + grain * 0.4 + micro * 0.3
                r, g, b = base, base * 1.01, base * 1.05
                h = 0.50 + grain * 1.2 + micro * 0.5
                ao = 0.88 - 0.05 * t
                rough = 0.62 + 0.16 * t
            else:
                sw = (dist - shoulder_end) / max(1e-5, 0.5 - shoulder_end)
                mold_rib = 0.0
                if abs(sw - 0.16) < 0.025 or abs(sw - 0.78) < 0.025:
                    mold_rib = 0.12
                radial_rib = math.sin(ang * 120.0) * 0.035 if 0.22 < sw < 0.72 else 0.0
                base = 0.048 + mold_rib * 0.03 + grain * 0.35 + micro * 0.25
                r, g, b = base, base * 1.02, base * 1.08
                h = 0.46 + mold_rib + radial_rib + grain * 1.1 + micro * 0.4
                ao = 0.86 + 0.08 * mold_rib
                rough = 0.78 + grain * 0.6

                # Clean molded motorsport sidewall arcs (no distorted text)
                if 0.30 < sw < 0.62:
                    for arc_c, col in ((0.20, (0.90, 0.91, 0.93)), (0.70, (0.95, 0.76, 0.12))):
                        du = abs(((u - arc_c + 0.5) % 1.0) - 0.5)
                        if du < 0.105:
                            seg_block = (int(u * 88.0) % 3) != 0
                            if seg_block or (0.43 < sw < 0.49):
                                r, g, b = col
                                h += 0.18
                                rough = 0.48
                                ao = 0.96
                                is_paint = True
                                break
                if not is_paint and 0.40 < sw < 0.52:
                    for bar_u in (0.45, 0.95):
                        du = abs(((u - bar_u + 0.5) % 1.0) - 0.5)
                        if du < 0.045:
                            r, g, b = 0.72, 0.14, 0.14
                            h += 0.14
                            rough = 0.46
                            ao = 0.95
                            break

            heights[row_off + x] = _clamp01(h)
            idx = (row_off + x) * 4
            albedo_buf[idx] = _clamp01(r)
            albedo_buf[idx + 1] = _clamp01(g)
            albedo_buf[idx + 2] = _clamp01(b)
            albedo_buf[idx + 3] = 1.0

            orm_buf[idx] = _clamp01(ao)
            orm_buf[idx + 1] = _clamp01(rough)
            orm_buf[idx + 2] = 0.0
            orm_buf[idx + 3] = 1.0

    normal_buf = _height_to_normal_rgba(heights, width, height, strength=2.4, wrap_x=True, wrap_y=False)
    return {
        "albedo": create_packed_image(f"{name_prefix}_Albedo", width, height, albedo_buf, is_color=True),
        "normal": create_packed_image(f"{name_prefix}_Normal", width, height, normal_buf, is_color=False),
        "orm": create_packed_image(f"{name_prefix}_ORM", width, height, orm_buf, is_color=False),
    }


def make_barrier_tire_pbr_textures(name_prefix="TexBarrierTire", width=512, height=256):
    """Molded block/chevron tread texture set for indoor track tire barriers (periodic in U and V)."""
    albedo_buf = _alloc_rgba(width, height)
    orm_buf = _alloc_rgba(width, height)
    heights = _alloc_height(width, height)

    for y in range(height):
        v = y / float(height)
        dist = abs(v - 0.5)
        row_off = y * width
        for x in range(width):
            u = x / float(width)
            noise = (_periodic_value_noise(x, y, width, height, 32, 16, 101) - 0.5) * 0.04
            micro = (_hash2d(x, y, 109) - 0.5) * 0.025

            if dist < 0.25:
                in_channel = (
                    abs(dist - 0.055) < 0.018
                    or abs(dist - 0.145) < 0.016
                    or abs(dist - 0.232) < 0.012
                )
                skew = dist * 0.42
                sipe_phase = (u * 26.0 + skew * 6.0) % 1.0
                in_sipe = sipe_phase < 0.16
                if in_channel or in_sipe:
                    h = 0.14 + micro * 0.5
                    base = 0.036 + noise * 0.25
                    ao = 0.58
                    rough = 0.88
                else:
                    h = 0.82 + noise * 1.4 + micro
                    base = 0.072 + noise * 0.45 + micro * 0.2
                    ao = 0.94
                    rough = 0.72 + noise * 0.6
            else:
                sw = (dist - 0.25) / 0.25
                rib = 0.10 if (abs(sw - 0.30) < 0.05 or abs(sw - 0.66) < 0.04) else 0.0
                h = 0.45 + rib + noise + micro * 0.6
                base = 0.054 + rib * 0.04 + noise * 0.3
                ao = 0.84 + 0.08 * rib
                rough = 0.80 + noise * 0.4

            heights[row_off + x] = _clamp01(h)
            idx = (row_off + x) * 4
            albedo_buf[idx] = _clamp01(base)
            albedo_buf[idx + 1] = _clamp01(base * 1.01)
            albedo_buf[idx + 2] = _clamp01(base * 1.04)
            albedo_buf[idx + 3] = 1.0

            orm_buf[idx] = _clamp01(ao)
            orm_buf[idx + 1] = _clamp01(rough)
            orm_buf[idx + 2] = 0.0
            orm_buf[idx + 3] = 1.0

    normal_buf = _height_to_normal_rgba(heights, width, height, strength=4.2, wrap_x=True, wrap_y=True)
    return {
        "albedo": create_packed_image(f"{name_prefix}_Albedo", width, height, albedo_buf, is_color=True),
        "normal": create_packed_image(f"{name_prefix}_Normal", width, height, normal_buf, is_color=False),
        "orm": create_packed_image(f"{name_prefix}_ORM", width, height, orm_buf, is_color=False),
    }


def make_leather_pbr_textures(
    name_prefix="TexLeather",
    size=256,
    base_rgb=(0.060, 0.064, 0.072),
    rough_base=0.56,
    perforated=False,
    suede=False,
):
    """Pebbled leather, perforated steering-wheel grip, or matte suede PBR set."""
    albedo_buf = _alloc_rgba(size, size)
    orm_buf = _alloc_rgba(size, size)
    heights = _alloc_height(size, size)
    br, bg, bb = base_rgb
    cell = 16 * max(1, size // 256)
    half_cell = cell * 0.5
    hole_r_sq = 6.2 * (cell / 16.0) ** 2

    for y in range(size):
        row_off = y * size
        row_idx = y // cell
        oy = (y % cell) - half_cell
        shift_x = (row_idx & 1) * (cell // 2)
        for x in range(size):
            n_coarse = _periodic_value_noise(x, y, size, size, 16, 16, 5)
            n_fine = _periodic_value_noise(x, y, size, size, 48, 48, 13)
            grain = _hash2d(x, y, 29) - 0.5

            if suede:
                h = 0.45 + (n_fine - 0.5) * 0.42 + grain * 0.30
                shade = (n_coarse - 0.5) * 0.018 + (n_fine - 0.5) * 0.020
                ao = 0.88 + 0.12 * n_fine
                rough = _clamp01(rough_base + (0.5 - n_fine) * 0.08)
            else:
                h = 0.52 + (n_coarse - 0.5) * 0.25 + (n_fine - 0.5) * 0.36
                shade = (n_fine - 0.5) * 0.022
                ao = 0.90 + 0.10 * n_fine
                rough = _clamp01(rough_base + (0.5 - n_fine) * 0.12)

            if perforated:
                ox = (x + shift_x) % cell - half_cell
                dist_sq = ox * ox + oy * oy
                if dist_sq < hole_r_sq:
                    t = 1.0 - dist_sq / hole_r_sq
                    h -= 0.72 * t
                    shade -= 0.048 * t
                    ao *= 1.0 - 0.55 * t
                    rough = max(rough, 0.82)

            heights[row_off + x] = _clamp01(h)
            idx = (row_off + x) * 4
            albedo_buf[idx] = _clamp01(br + shade)
            albedo_buf[idx + 1] = _clamp01(bg + shade)
            albedo_buf[idx + 2] = _clamp01(bb + shade * 1.04)
            albedo_buf[idx + 3] = 1.0

            orm_buf[idx] = _clamp01(ao)
            orm_buf[idx + 1] = _clamp01(rough)
            orm_buf[idx + 2] = 0.0
            orm_buf[idx + 3] = 1.0

    norm_strength = 2.8 if perforated else (1.9 if suede else 2.2)
    normal_buf = _height_to_normal_rgba(heights, size, size, strength=norm_strength, wrap_x=True, wrap_y=True)
    return {
        "albedo": create_packed_image(f"{name_prefix}_Albedo", size, size, albedo_buf, is_color=True),
        "normal": create_packed_image(f"{name_prefix}_Normal", size, size, normal_buf, is_color=False),
        "orm": create_packed_image(f"{name_prefix}_ORM", size, size, orm_buf, is_color=False),
    }


def make_brushed_metal_pbr_textures(
    name_prefix="TexMetal",
    size=256,
    base_rgb=(0.74, 0.77, 0.82),
    metallic=0.92,
    rough_base=0.24,
    radial=False,
):
    """Brushed or lathe-turned metal PBR texture set."""
    albedo_buf = _alloc_rgba(size, size)
    orm_buf = _alloc_rgba(size, size)
    heights = _alloc_height(size, size)
    br, bg, bb = base_rgb
    half = (size - 1) * 0.5
    inv_half = 2.0 / float(max(1, size - 1))

    for y in range(size):
        row_off = y * size
        dy = (y - half) * inv_half
        for x in range(size):
            if radial:
                dx = (x - half) * inv_half
                r = math.sqrt(dx * dx + dy * dy)
                band = 0.5 + 0.5 * math.sin(r * 165.0)
                noise = (_hash2d(int(r * 256.0), 0, 53) - 0.5) * 0.25
            else:
                band = _periodic_value_noise(x, y, size, size, 4, 64, 59)
                noise = (_periodic_value_noise(x, y, size, size, 8, 128, 67) - 0.5) * 0.35

            h = _clamp01(0.5 + (band - 0.5) * 0.45 + noise * 0.40)
            shade = (h - 0.5) * 0.08
            heights[row_off + x] = h

            idx = (row_off + x) * 4
            albedo_buf[idx] = _clamp01(br + shade)
            albedo_buf[idx + 1] = _clamp01(bg + shade)
            albedo_buf[idx + 2] = _clamp01(bb + shade)
            albedo_buf[idx + 3] = 1.0

            orm_buf[idx] = 0.92 + 0.08 * h
            orm_buf[idx + 1] = _clamp01(rough_base + (0.5 - h) * 0.14)
            orm_buf[idx + 2] = _clamp01(metallic)
            orm_buf[idx + 3] = 1.0

    normal_buf = _height_to_normal_rgba(heights, size, size, strength=1.25, wrap_x=True, wrap_y=True)
    return {
        "albedo": create_packed_image(f"{name_prefix}_Albedo", size, size, albedo_buf, is_color=True),
        "normal": create_packed_image(f"{name_prefix}_Normal", size, size, normal_buf, is_color=False),
        "orm": create_packed_image(f"{name_prefix}_ORM", size, size, orm_buf, is_color=False),
    }


def make_plastic_grain_pbr_textures(
    name_prefix="TexPlastic",
    size=256,
    base_rgb=(0.058, 0.062, 0.068),
    rough_base=0.52,
    grain_amp=0.025,
    normal_strength=1.4,
):
    """Stippled molded ABS/HDPE plastic PBR set for bumpers, seats, and guards."""
    albedo_buf = _alloc_rgba(size, size)
    orm_buf = _alloc_rgba(size, size)
    heights = _alloc_height(size, size)
    br, bg, bb = base_rgb

    for y in range(size):
        row_off = y * size
        for x in range(size):
            n1 = _periodic_value_noise(x, y, size, size, 32, 32, 79)
            n2 = _periodic_value_noise(x, y, size, size, 64, 64, 83)
            h = _clamp01(0.5 + (n1 - 0.5) * 0.45 + (n2 - 0.5) * 0.35)
            shade = (h - 0.5) * grain_amp * 2.0
            heights[row_off + x] = h

            idx = (row_off + x) * 4
            albedo_buf[idx] = _clamp01(br + shade)
            albedo_buf[idx + 1] = _clamp01(bg + shade)
            albedo_buf[idx + 2] = _clamp01(bb + shade)
            albedo_buf[idx + 3] = 1.0

            orm_buf[idx] = 0.90 + 0.10 * h
            orm_buf[idx + 1] = _clamp01(rough_base + (0.5 - h) * 0.10)
            orm_buf[idx + 2] = 0.0
            orm_buf[idx + 3] = 1.0

    normal_buf = _height_to_normal_rgba(heights, size, size, strength=normal_strength, wrap_x=True, wrap_y=True)
    return {
        "albedo": create_packed_image(f"{name_prefix}_Albedo", size, size, albedo_buf, is_color=True),
        "normal": create_packed_image(f"{name_prefix}_Normal", size, size, normal_buf, is_color=False),
        "orm": create_packed_image(f"{name_prefix}_ORM", size, size, orm_buf, is_color=False),
    }


def make_barrel_pbr_textures(
    name_prefix="TexBarrel",
    width=512,
    height=512,
    base_rgb=(0.48, 0.88, 0.12),
    stripe_rgb=(0.93, 0.95, 0.96),
):
    """HDPE indoor kart track barrier barrel with reflective bands and caution chevrons."""
    albedo_buf = _alloc_rgba(width, height)
    orm_buf = _alloc_rgba(width, height)
    heights = _alloc_height(width, height)
    br, bg, bb = base_rgb
    sr, sg, sb = stripe_rgb

    for y in range(height):
        v = y / float(max(1, height - 1))
        row_off = y * width
        for x in range(width):
            u = x / float(width)
            grain = (_periodic_value_noise(x, y, width, height, 32, 32, 131) - 0.5) * 0.04
            scuff = (_periodic_value_noise(x, y, width, height, 12, 6, 137) - 0.5) * 0.05
            r = br + grain + scuff * 0.3
            g = bg + grain + scuff * 0.3
            b = bb + grain * 0.6 + scuff * 0.3
            h = 0.5 + grain * 3.0
            rough = 0.40 + abs(scuff) * 1.4
            ao = 0.94

            # Subtle rubber scuff band near kart bumper height (v ~ 0.14..0.28)
            if 0.12 < v < 0.28:
                scuff_mask = max(0.0, 1.0 - abs(v - 0.20) / 0.08) * max(
                    0.0, _periodic_value_noise(x, y, width, height, 10, 4, 149) - 0.42
                )
                if scuff_mask > 0.0:
                    mix = min(0.55, scuff_mask * 1.2)
                    r = r * (1.0 - mix) + 0.10 * mix
                    g = g * (1.0 - mix) + 0.10 * mix
                    b = b * (1.0 - mix) + 0.11 * mix
                    rough = min(0.86, rough + 0.35 * mix)

            # Double reflective motorsport safety stripes
            in_band_low = 0.35 < v < 0.43
            in_band_high = 0.60 < v < 0.68
            if in_band_low or in_band_high:
                if abs(v - 0.35) < 0.010 or abs(v - 0.43) < 0.010 or abs(v - 0.60) < 0.010 or abs(v - 0.68) < 0.010:
                    r, g, b = 0.10, 0.12, 0.14
                    rough = 0.46
                elif in_band_low and (((u * 12.0 + (v - 0.35) * 6.0) % 1.0) < 0.42):
                    r, g, b = 0.10, 0.12, 0.14
                    rough = 0.36
                else:
                    r, g, b = sr, sg, sb
                    rough = 0.22
                    h += 0.06

            heights[row_off + x] = _clamp01(h)
            idx = (row_off + x) * 4
            albedo_buf[idx] = _clamp01(r)
            albedo_buf[idx + 1] = _clamp01(g)
            albedo_buf[idx + 2] = _clamp01(b)
            albedo_buf[idx + 3] = 1.0

            orm_buf[idx] = ao
            orm_buf[idx + 1] = _clamp01(rough)
            orm_buf[idx + 2] = 0.04
            orm_buf[idx + 3] = 1.0

    normal_buf = _height_to_normal_rgba(heights, width, height, strength=1.5, wrap_x=True, wrap_y=False)
    return {
        "albedo": create_packed_image(f"{name_prefix}_Albedo", width, height, albedo_buf, is_color=True),
        "normal": create_packed_image(f"{name_prefix}_Normal", width, height, normal_buf, is_color=False),
        "orm": create_packed_image(f"{name_prefix}_ORM", width, height, orm_buf, is_color=False),
    }


def make_brake_disc_pbr_textures(name_prefix="TexBrakeDisc", size=256):
    """Cross-drilled stainless brake rotor PBR texture set."""
    albedo_buf = _alloc_rgba(size, size)
    orm_buf = _alloc_rgba(size, size)
    heights = _alloc_height(size, size)
    half = (size - 1) * 0.5
    inv_half = 2.0 / float(max(1, size - 1))
    step = 2.0 * math.pi / 6.0
    bolts = [(math.cos(k * step) * 0.39, math.sin(k * step) * 0.39) for k in range(6)]
    holes = [
        (math.cos(k * step + hr_idx * 0.14) * hr, math.sin(k * step + hr_idx * 0.14) * hr)
        for k in range(6)
        for hr_idx, hr in enumerate((0.64, 0.77, 0.90))
    ]

    for y in range(size):
        dy = (y - half) * inv_half
        row_off = y * size
        for x in range(size):
            dx = (x - half) * inv_half
            r = math.sqrt(dx * dx + dy * dy)

            if r > 0.52:
                groove = math.sin(r * 210.0)
                col_r, col_g, col_b = 0.62, 0.64, 0.68
                h = 0.62 + 0.14 * groove
                ao = 0.96
                rough = 0.24 + 0.06 * groove
                metal = 0.96

                for hx, hy in holes:
                    ddx = dx - hx
                    ddy = dy - hy
                    if ddx * ddx + ddy * ddy < 0.0020:
                        col_r, col_g, col_b = 0.04, 0.04, 0.05
                        h = 0.02
                        ao = 0.20
                        rough = 0.85
                        metal = 0.20
                        break
            else:
                col_r, col_g, col_b = 0.22, 0.24, 0.28
                h = 0.52
                ao = 0.88
                rough = 0.36
                metal = 0.86
                for bx, by in bolts:
                    ddx = dx - bx
                    ddy = dy - by
                    if ddx * ddx + ddy * ddy < 0.0028:
                        col_r, col_g, col_b = 0.76, 0.78, 0.82
                        h = 0.88
                        ao = 0.98
                        rough = 0.20
                        metal = 0.96
                        break

            heights[row_off + x] = _clamp01(h)
            idx = (row_off + x) * 4
            albedo_buf[idx] = col_r
            albedo_buf[idx + 1] = col_g
            albedo_buf[idx + 2] = col_b
            albedo_buf[idx + 3] = 1.0

            orm_buf[idx] = ao
            orm_buf[idx + 1] = _clamp01(rough)
            orm_buf[idx + 2] = metal
            orm_buf[idx + 3] = 1.0

    normal_buf = _height_to_normal_rgba(heights, size, size, strength=3.4, wrap_x=False, wrap_y=False)
    return {
        "albedo": create_packed_image(f"{name_prefix}_Albedo", size, size, albedo_buf, is_color=True),
        "normal": create_packed_image(f"{name_prefix}_Normal", size, size, normal_buf, is_color=False),
        "orm": create_packed_image(f"{name_prefix}_ORM", size, size, orm_buf, is_color=False),
    }


def make_number_plate_texture(
    name="TexNumPlate",
    number_str="07",
    size=256,
    bg_rgb=(0.94, 0.95, 0.96),
    text_rgb=(0.07, 0.08, 0.10),
    accent_rgb=(0.82, 0.10, 0.11),
):
    """Crisp motorsport number plate texture intended for planar [0..1] UVs."""
    buf = _alloc_rgba(size, size)
    _fill_rect(buf, size, size, 0, 0, size, size, bg_rgb)

    border = max(6, size // 28)
    _fill_rect(buf, size, size, 0, 0, size, border, text_rgb)
    _fill_rect(buf, size, size, 0, size - border, size, size, text_rgb)
    _fill_rect(buf, size, size, 0, 0, border, size, text_rgb)
    _fill_rect(buf, size, size, size - border, 0, size, size, text_rgb)

    stripe_h = max(10, size // 16)
    _fill_rect(buf, size, size, border, border + 4, size - border, border + 4 + stripe_h, accent_rgb)
    _fill_rect(buf, size, size, border, size - border - 4 - stripe_h, size - border, size - border - 4, accent_rgb)

    clean = number_str.strip() or "1"
    total_cols = len(clean) * 6 - 1
    scale = min(16, max(1, (size - border * 4 - 20) // max(1, total_cols)))
    text_w = _text_width(clean, scale, bold=True)
    text_h = 7 * scale
    x0 = (size - text_w) // 2
    y0 = (size - text_h) // 2
    _draw_text(buf, size, size, clean, x0, y0, scale, text_rgb, bold=True)

    return create_packed_image(name, size, size, buf, is_color=True)


def make_dash_screen_textures(
    name_prefix="TexDash",
    width=512,
    height=256,
    speed_str="64",
    rpm_str="11240",
    lap_str="0:34.8",
    delta_str="-0.18",
    temp_str="64C",
    best_str="34.5",
):
    """MyChron-style karting telemetry display with Albedo + Emission maps."""
    albedo_buf = _alloc_rgba(width, height)
    emit_buf = _alloc_rgba(width, height)

    bg_alb = (0.024, 0.036, 0.054)
    bg_emit = (0.0, 0.0, 0.0)
    frame_col = (0.10, 0.62, 0.88)
    label_col = (0.58, 0.72, 0.84)
    white_col = (0.94, 0.97, 1.00)
    cyan_col = (0.18, 0.88, 1.00)
    green_col = (0.12, 0.94, 0.34)
    amber_col = (0.98, 0.80, 0.10)
    red_col = (0.98, 0.18, 0.16)
    dim_led = (0.10, 0.13, 0.18)

    _fill_rect(albedo_buf, width, height, 0, 0, width, height, bg_alb)
    _fill_rect(emit_buf, width, height, 0, 0, width, height, bg_emit)

    # Outer bezel border and section dividers
    for buf_dst in (albedo_buf, emit_buf):
        _fill_rect(buf_dst, width, height, 8, 8, width - 8, 11, frame_col)
        _fill_rect(buf_dst, width, height, 8, height - 11, width - 8, height - 8, frame_col)
        _fill_rect(buf_dst, width, height, 8, 8, 11, height - 8, frame_col)
        _fill_rect(buf_dst, width, height, width - 11, 8, width - 8, height - 8, frame_col)
        _fill_rect(buf_dst, width, height, 18, 194, width - 18, 196, (0.18, 0.34, 0.48))
        _fill_rect(buf_dst, width, height, 18, 86, width - 18, 88, (0.18, 0.34, 0.48))
        _fill_rect(buf_dst, width, height, 255, 20, 257, 190, (0.18, 0.34, 0.48))

    # Shift-light RPM LED bar (16 segments)
    for seg in range(16):
        sx = 22 + seg * 29
        if seg < 8:
            c = green_col
            lit = True
        elif seg < 12:
            c = amber_col
            lit = True
        elif seg < 15:
            c = red_col
            lit = True
        else:
            c = dim_led
            lit = False
        _fill_rect(albedo_buf, width, height, sx, 206, sx + 24, 234, c)
        if lit:
            _fill_rect(emit_buf, width, height, sx, 206, sx + 24, 234, c)

    speed_clean = speed_str.strip() or "0"
    speed_cols = len(speed_clean) * 6 - 1
    speed_scale = min(8, max(3, 153 // max(1, speed_cols)))
    speed_w = _text_width(speed_clean, speed_scale, bold=True)
    speed_y = 102 + (8 - speed_scale) * 3
    kmh_x = 30 + speed_w + 12

    rpm_clean = rpm_str.strip() or "0"
    rpm_cols = len(rpm_clean) * 6 - 1
    rpm_scale = min(5, max(2, 220 // max(1, rpm_cols)))

    delta_clean = delta_str.strip()
    delta_col = red_col if delta_clean.startswith("+") else green_col

    # Upper row: SPEED & RPM
    for buf_dst in (albedo_buf, emit_buf):
        _draw_text(buf_dst, width, height, "SPEED", 28, 166, 2, label_col)
        _draw_text(buf_dst, width, height, speed_clean, 30, speed_y, speed_scale, white_col, bold=True)
        _draw_text(buf_dst, width, height, "KMH", kmh_x, 108, 3, cyan_col)

        _draw_text(buf_dst, width, height, "RPM", 274, 166, 2, label_col)
        _draw_text(buf_dst, width, height, rpm_clean, 274, 114, rpm_scale, amber_col, bold=True)

        # Lower row: LAP, BEST, DELTA, TEMP
        _draw_text(buf_dst, width, height, "LAP", 28, 58, 2, label_col)
        _draw_text(buf_dst, width, height, lap_str, 28, 28, 3, white_col)
        _draw_text(buf_dst, width, height, "BEST", 168, 58, 2, label_col)
        _draw_text(buf_dst, width, height, best_str, 168, 28, 2, cyan_col)

        _draw_text(buf_dst, width, height, "DELTA", 274, 58, 2, label_col)
        _draw_text(buf_dst, width, height, delta_clean, 274, 28, 3, delta_col)
        _draw_text(buf_dst, width, height, "TEMP", 412, 58, 2, label_col)
        _draw_text(buf_dst, width, height, temp_str, 412, 28, 3, white_col)

    # Subtle horizontal LCD scanline contrast on albedo only
    for y in range(12, height - 12, 4):
        row_off = y * width
        for x in range(12, width - 12):
            idx = (row_off + x) * 4
            albedo_buf[idx] *= 0.90
            albedo_buf[idx + 1] *= 0.90
            albedo_buf[idx + 2] *= 0.90

    return {
        "albedo": create_packed_image(f"{name_prefix}_Albedo", width, height, albedo_buf, is_color=True),
        "emission": create_packed_image(f"{name_prefix}_Emission", width, height, emit_buf, is_color=True),
    }
