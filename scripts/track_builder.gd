extends Node3D

# Замкнутая крытая трасса, повторяющая динамику видео:
# длинная стартовая прямая с зелёными бочками -> скоростной Т1 -> зал с баннером ->
# внутренняя шикана -> шпилька с покрышками -> выход на старт/финиш.
const CONTROL_POINTS: Array[Vector2] = [
    Vector2(0.0, 22.0),    # Главная прямая старт (движение в -Z)
    Vector2(0.0, 0.0),     # Середина главной прямой
    Vector2(0.0, -22.0),   # Торможение перед Т1
    Vector2(-8.0, -32.0),  # Скоростной поворот Т1
    Vector2(-24.0, -30.0), # Дальний зал (большой баннер)
    Vector2(-36.0, -18.0), # Т2 затяжной левый
    Vector2(-34.0, -4.0),  # Вход в S-шикану
    Vector2(-20.0, 2.0),   # Апекс внутренней шиканы
    Vector2(-20.0, 14.0),  # Коридор мимо синих колонн
    Vector2(-34.0, 20.0),  # Вход в нижнюю шпильку
    Vector2(-32.0, 33.0),  # Апекс шпильки
    Vector2(-12.0, 34.0),  # Разгон перед финальным поворотом
    Vector2(-1.5, 30.0),   # Выход на главную прямую
]

const TRACK_WIDTH := 7.6
const HALF_W := TRACK_WIDTH * 0.5
const SAMPLES_PER_SEG := 8
const WALL_HEIGHT := 7.4

var lap_timer: Node
var sampled_points: Array[Vector3] = []
var sampled_tangents: Array[Vector3] = []
var sampled_rights: Array[Vector3] = []


func build_track(timer_node: Node) -> void:
    lap_timer = timer_node
    _sample_closed_spline()
    _build_hall_shell()
    _build_track_surface_and_kerbs()
    _build_barriers_and_colliders()
    _build_ceiling_lights()
    _build_columns_and_doors()
    _build_banners_and_flags()
    _build_start_gantry_and_triggers()
    _build_props_multimesh()


func _catmull_rom(p0: Vector2, p1: Vector2, p2: Vector2, p3: Vector2, t: float) -> Vector2:
    var t2: float = t * t
    var t3: float = t2 * t
    return 0.5 * (
        (2.0 * p1) +
        (-p0 + p2) * t +
        (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2 +
        (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
    )


func _sample_closed_spline() -> void:
    sampled_points.clear()
    sampled_tangents.clear()
    sampled_rights.clear()

    var n: int = CONTROL_POINTS.size()
    for i in range(n):
        var p0: Vector2 = CONTROL_POINTS[(i - 1 + n) % n]
        var p1: Vector2 = CONTROL_POINTS[i]
        var p2: Vector2 = CONTROL_POINTS[(i + 1) % n]
        var p3: Vector2 = CONTROL_POINTS[(i + 2) % n]
        for s in range(SAMPLES_PER_SEG):
            var t: float = float(s) / float(SAMPLES_PER_SEG)
            var pt: Vector2 = _catmull_rom(p0, p1, p2, p3, t)
            sampled_points.append(Vector3(pt.x, 0.0, pt.y))

    var total: int = sampled_points.size()
    for i in range(total):
        var prv: Vector3 = sampled_points[(i - 1 + total) % total]
        var nxt: Vector3 = sampled_points[(i + 1) % total]
        var tang: Vector3 = (nxt - prv).normalized()
        var right: Vector3 = tang.cross(Vector3.UP).normalized()
        sampled_tangents.append(tang)
        sampled_rights.append(right)


func _make_concrete_floor_texture() -> ImageTexture:
    var size := 256
    var img := Image.create(size, size, false, Image.FORMAT_RGBA8)
    var rng := RandomNumberGenerator.new()
    rng.seed = 42
    for y in range(size):
        for x in range(size):
            var base: float = 0.34 + rng.randf_range(-0.022, 0.022)
            if x % 128 < 2 or y % 128 < 2:
                base *= 0.62
            base += 0.02 * sin(float(x) * 0.049) * cos(float(y) * 0.049)
            img.set_pixel(x, y, Color(base * 0.98, base, base * 1.03, 1.0))
    img.generate_mipmaps()
    return ImageTexture.create_from_image(img)


func _make_track_asphalt_texture() -> ImageTexture:
    var w := 256
    var h := 256
    var img := Image.create(w, h, false, Image.FORMAT_RGBA8)
    var rng := RandomNumberGenerator.new()
    rng.seed = 108
    for y in range(h):
        for x in range(w):
            var u: float = float(x) / float(w)
            var base: float = 0.27 + rng.randf_range(-0.018, 0.018)
            var dist_center: float = absf(u - 0.5)
            if dist_center < 0.24:
                base -= (0.24 - dist_center) * 0.22
            if y % 128 < 2:
                base *= 0.72
            var col := Color(base, base * 1.01, base * 1.04, 1.0)
            if (u > 0.028 and u < 0.056) or (u > 0.944 and u < 0.972):
                col = Color(0.92, 0.94, 0.96, 1.0)
            img.set_pixel(x, y, col)
    img.generate_mipmaps()
    return ImageTexture.create_from_image(img)


func _make_banner_texture(bg: Color, accent: Color, stripes: bool) -> ImageTexture:
    var w := 512
    var h := 160
    var img := Image.create(w, h, false, Image.FORMAT_RGBA8)
    for y in range(h):
        for x in range(w):
            var col: Color = bg
            if y < 14 or y > h - 14:
                col = accent
            elif stripes:
                var band: int = ((x + y * 2) / 56) % 2
                if x > 32 and x < 128 and band == 0:
                    col = accent
                elif x > w - 128 and x < w - 32 and band == 0:
                    col = accent
            var dx: float = float(x - w / 2)
            var dy: float = float(y - h / 2)
            if absf(dx) < 128.0 and absf(dy) < 28.0:
                var block: int = int((x - (w / 2 - 128)) / 36)
                if block % 2 == 0 and absf(dy) < 20.0:
                    col = Color(0.96, 0.97, 0.98)
                elif absf(dy) < 8.0:
                    col = accent
            img.set_pixel(x, y, col)
    img.generate_mipmaps()
    return ImageTexture.create_from_image(img)


func _make_checkered_texture() -> ImageTexture:
    var size := 128
    var img := Image.create(size, size, false, Image.FORMAT_RGBA8)
    for y in range(size):
        for x in range(size):
            var cell: int = ((x / 16) + (y / 16)) % 2
            img.set_pixel(x, y, Color(0.95, 0.95, 0.96) if cell == 0 else Color(0.06, 0.06, 0.08))
    img.generate_mipmaps()
    return ImageTexture.create_from_image(img)


func _make_flag_texture(c1: Color, c2: Color, c3: Color) -> ImageTexture:
    var img := Image.create(96, 64, false, Image.FORMAT_RGBA8)
    for y in range(64):
        var col: Color = c1 if y < 21 else (c2 if y < 43 else c3)
        for x in range(96):
            img.set_pixel(x, y, col)
    return ImageTexture.create_from_image(img)


func _make_chevron_texture() -> ImageTexture:
    var img := Image.create(128, 128, false, Image.FORMAT_RGBA8)
    img.fill(Color(0, 0, 0, 0))
    for y in range(128):
        for x in range(128):
            var nx: float = absf(float(x) - 64.0) / 64.0
            var target_y: float = 28.0 + nx * 70.0
            if absf(float(y) - target_y) < 12.0:
                img.set_pixel(x, y, Color(0.94, 0.96, 0.98, 0.85))
    img.generate_mipmaps()
    return ImageTexture.create_from_image(img)


func _build_hall_shell() -> void:
    var floor_body := StaticBody3D.new()
    floor_body.position = Vector3(-17.0, -0.5, 2.0)
    var floor_mat := StandardMaterial3D.new()
    floor_mat.albedo_texture = _make_concrete_floor_texture()
    floor_mat.uv1_scale = Vector3(14, 16, 1)
    floor_mat.roughness = 0.26
    floor_mat.metallic = 0.12

    var floor_mesh := MeshInstance3D.new()
    var box := BoxMesh.new()
    box.size = Vector3(84.0, 1.0, 96.0)
    box.material = floor_mat
    floor_mesh.mesh = box
    floor_body.add_child(floor_mesh)

    var floor_col := CollisionShape3D.new()
    var col_shape := BoxShape3D.new()
    col_shape.size = box.size
    floor_col.shape = col_shape
    floor_body.add_child(floor_col)
    add_child(floor_body)

    var wall_upper_mat := StandardMaterial3D.new()
    wall_upper_mat.albedo_color = Color(0.68, 0.67, 0.63)
    wall_upper_mat.roughness = 0.85

    var wall_lower_mat := StandardMaterial3D.new()
    wall_lower_mat.albedo_color = Color(0.28, 0.30, 0.33)
    wall_lower_mat.roughness = 0.72

    var wall_defs: Array[Dictionary] = [
        {"pos": Vector3(-50.0, WALL_HEIGHT * 0.5, 2.0), "size": Vector3(1.2, WALL_HEIGHT, 92.0)},
        {"pos": Vector3(14.0, WALL_HEIGHT * 0.5, 2.0), "size": Vector3(1.2, WALL_HEIGHT, 92.0)},
        {"pos": Vector3(-18.0, WALL_HEIGHT * 0.5, -43.0), "size": Vector3(66.0, WALL_HEIGHT, 1.2)},
        {"pos": Vector3(-18.0, WALL_HEIGHT * 0.5, 45.0), "size": Vector3(66.0, WALL_HEIGHT, 1.2)},
    ]
    for wd in wall_defs:
        var wpos: Vector3 = wd["pos"]
        var sz: Vector3 = wd["size"]

        var wall := MeshInstance3D.new()
        var wm := BoxMesh.new()
        wm.size = sz
        wm.material = wall_upper_mat
        wall.mesh = wm
        wall.position = wpos
        add_child(wall)

        var dado := MeshInstance3D.new()
        var dm := BoxMesh.new()
        dm.size = Vector3(sz.x + 0.08, 1.4, sz.z + 0.08)
        dm.material = wall_lower_mat
        dado.mesh = dm
        dado.position = Vector3(wpos.x, 0.7, wpos.z)
        add_child(dado)

    var ceil_mat := StandardMaterial3D.new()
    ceil_mat.albedo_color = Color(0.32, 0.34, 0.38)
    ceil_mat.roughness = 0.85
    var ceil_mesh := MeshInstance3D.new()
    var cm := BoxMesh.new()
    cm.size = Vector3(72.0, 0.5, 96.0)
    cm.material = ceil_mat
    ceil_mesh.mesh = cm
    ceil_mesh.position = Vector3(-18.0, WALL_HEIGHT + 0.25, 2.0)
    add_child(ceil_mesh)

    var truss_mat := StandardMaterial3D.new()
    truss_mat.albedo_color = Color(0.22, 0.24, 0.28)
    truss_mat.metallic = 0.55
    truss_mat.roughness = 0.55
    for zi in range(-36, 42, 12):
        var beam := MeshInstance3D.new()
        var bm := BoxMesh.new()
        bm.size = Vector3(64.0, 0.45, 0.35)
        bm.material = truss_mat
        beam.mesh = bm
        beam.position = Vector3(-18.0, WALL_HEIGHT - 0.35, float(zi))
        add_child(beam)


func _build_track_surface_and_kerbs() -> void:
    var n: int = sampled_points.size()
    var st := SurfaceTool.new()
    st.begin(Mesh.PRIMITIVE_TRIANGLES)

    var v_accum: float = 0.0
    for i in range(n):
        var ni: int = (i + 1) % n
        var p0: Vector3 = sampled_points[i]
        var p1: Vector3 = sampled_points[ni]
        var r0: Vector3 = sampled_rights[i]
        var r1: Vector3 = sampled_rights[ni]
        var seg_len: float = p0.distance_to(p1)
        var v0: float = v_accum / 6.0
        var v1: float = (v_accum + seg_len) / 6.0
        v_accum += seg_len

        var l0 := p0 - r0 * HALF_W + Vector3(0, 0.012, 0)
        var rt0 := p0 + r0 * HALF_W + Vector3(0, 0.012, 0)
        var l1 := p1 - r1 * HALF_W + Vector3(0, 0.012, 0)
        var rt1 := p1 + r1 * HALF_W + Vector3(0, 0.012, 0)

        st.set_normal(Vector3.UP)
        st.set_uv(Vector2(0.0, v0))
        st.add_vertex(l0)
        st.set_uv(Vector2(0.0, v1))
        st.add_vertex(l1)
        st.set_uv(Vector2(1.0, v0))
        st.add_vertex(rt0)

        st.set_uv(Vector2(1.0, v0))
        st.add_vertex(rt0)
        st.set_uv(Vector2(0.0, v1))
        st.add_vertex(l1)
        st.set_uv(Vector2(1.0, v1))
        st.add_vertex(rt1)

    var mat_track := StandardMaterial3D.new()
    mat_track.albedo_texture = _make_track_asphalt_texture()
    mat_track.roughness = 0.24
    mat_track.metallic = 0.14
    mat_track.cull_mode = BaseMaterial3D.CULL_DISABLED

    var track_mesh := MeshInstance3D.new()
    track_mesh.mesh = st.commit()
    track_mesh.material_override = mat_track
    add_child(track_mesh)

    var kerb_red := StandardMaterial3D.new()
    kerb_red.albedo_color = Color(0.84, 0.12, 0.14)
    kerb_red.roughness = 0.55
    var kerb_white := StandardMaterial3D.new()
    kerb_white.albedo_color = Color(0.94, 0.95, 0.96)
    kerb_white.roughness = 0.55

    for i in range(n):
        var prv: Vector3 = sampled_tangents[(i - 2 + n) % n]
        var nxt: Vector3 = sampled_tangents[(i + 2) % n]
        var turn_cross: float = prv.cross(nxt).y
        if absf(turn_cross) < 0.14:
            continue
        var side: float = -1.0 if turn_cross > 0.0 else 1.0
        var pos: Vector3 = sampled_points[i] + sampled_rights[i] * side * (HALF_W - 0.16)
        var kerb := MeshInstance3D.new()
        var km := BoxMesh.new()
        km.size = Vector3(0.52, 0.055, sampled_points[i].distance_to(sampled_points[(i + 1) % n]) + 0.1)
        km.material = kerb_red if (i % 2 == 0) else kerb_white
        kerb.mesh = km
        kerb.transform = Transform3D(Basis.looking_at(sampled_tangents[i], Vector3.UP), Vector3(pos.x, 0.032, pos.z))
        add_child(kerb)

    var chev_mat := StandardMaterial3D.new()
    chev_mat.albedo_texture = _make_chevron_texture()
    chev_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
    chev_mat.roughness = 0.45
    chev_mat.cull_mode = BaseMaterial3D.CULL_DISABLED

    for i in range(4, n, 14):
        var qm := QuadMesh.new()
        qm.size = Vector2(2.6, 2.6)
        qm.material = chev_mat
        var chev := MeshInstance3D.new()
        chev.mesh = qm
        chev.position = sampled_points[i] + Vector3(0, 0.025, 0)
        var yaw: float = atan2(sampled_tangents[i].x, sampled_tangents[i].z)
        chev.rotation = Vector3(-PI * 0.5, yaw + PI, 0.0)
        add_child(chev)


func _build_barriers_and_colliders() -> void:
    var n: int = sampled_points.size()
    var barrier_mat := StandardMaterial3D.new()
    barrier_mat.albedo_color = Color(0.14, 0.15, 0.17)
    barrier_mat.roughness = 0.72

    var rail_white := StandardMaterial3D.new()
    rail_white.albedo_color = Color(0.88, 0.90, 0.92)
    rail_white.roughness = 0.52

    var rail_red := StandardMaterial3D.new()
    rail_red.albedo_color = Color(0.84, 0.14, 0.15)
    rail_red.roughness = 0.52

    var barriers_body := StaticBody3D.new()
    barriers_body.name = "TrackBarriers"
    add_child(barriers_body)

    for side in [-1.0, 1.0]:
        for i in range(n):
            var ni: int = (i + 1) % n
            var p0: Vector3 = sampled_points[i] + sampled_rights[i] * side * (HALF_W + 0.42)
            var p1: Vector3 = sampled_points[ni] + sampled_rights[ni] * side * (HALF_W + 0.42)
            var mid: Vector3 = (p0 + p1) * 0.5
            var seg_vec: Vector3 = p1 - p0
            var seg_len: float = seg_vec.length() + 0.36
            var dir: Vector3 = seg_vec.normalized()
            var b := Basis.looking_at(dir, Vector3.UP)

            var col := CollisionShape3D.new()
            var shp := BoxShape3D.new()
            shp.size = Vector3(0.55, 1.8, seg_len)
            col.shape = shp
            col.transform = Transform3D(b, Vector3(mid.x, 0.9, mid.z))
            barriers_body.add_child(col)

            var bm := BoxMesh.new()
            bm.size = Vector3(0.46, 0.56, seg_len)
            var vis := MeshInstance3D.new()
            vis.mesh = bm
            var in_curve: bool = absf(sampled_tangents[(i - 1 + n) % n].cross(sampled_tangents[(i + 1) % n]).y) > 0.08
            if in_curve:
                vis.material_override = rail_red if (i % 2 == 0) else rail_white
            else:
                vis.material_override = barrier_mat
            vis.transform = Transform3D(b, Vector3(mid.x, 0.28, mid.z))
            add_child(vis)


func _build_ceiling_lights() -> void:
    var led_mat := StandardMaterial3D.new()
    led_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
    led_mat.albedo_color = Color(1.0, 0.99, 0.95)
    led_mat.emission_enabled = true
    led_mat.emission = Color(0.95, 0.97, 1.0)
    led_mat.emission_energy_multiplier = 2.8

    var housing_mat := StandardMaterial3D.new()
    housing_mat.albedo_color = Color(0.18, 0.20, 0.23)
    housing_mat.roughness = 0.6

    var strip_xs: Array[float] = [-38.0, -24.0, -10.0, 0.0, 8.0]
    for x in strip_xs:
        var tube := MeshInstance3D.new()
        var tm := BoxMesh.new()
        tm.size = Vector3(0.32, 0.08, 76.0)
        tm.material = led_mat
        tube.mesh = tm
        tube.position = Vector3(x, WALL_HEIGHT - 0.55, 2.0)
        add_child(tube)

        var housing := MeshInstance3D.new()
        var hm := BoxMesh.new()
        hm.size = Vector3(0.50, 0.14, 76.0)
        hm.material = housing_mat
        housing.mesh = hm
        housing.position = Vector3(x, WALL_HEIGHT - 0.45, 2.0)
        add_child(housing)

    var light_positions: Array[Vector3] = [
        Vector3(0.0, 5.8, 18.0),
        Vector3(0.0, 5.8, -4.0),
        Vector3(0.0, 5.8, -24.0),
        Vector3(-22.0, 5.8, -28.0),
        Vector3(-34.0, 5.8, -8.0),
        Vector3(-22.0, 5.8, 8.0),
        Vector3(-30.0, 5.8, 28.0),
        Vector3(-12.0, 5.8, 32.0),
    ]
    for lp in light_positions:
        var ol := OmniLight3D.new()
        ol.position = lp
        ol.light_color = Color(0.95, 0.97, 1.0)
        ol.light_energy = 3.2
        ol.omni_range = 30.0
        ol.omni_attenuation = 1.2
        add_child(ol)


func _build_columns_and_doors() -> void:
    var blue_col_mat := StandardMaterial3D.new()
    blue_col_mat.albedo_color = Color(0.11, 0.34, 0.68)
    blue_col_mat.metallic = 0.55
    blue_col_mat.roughness = 0.42

    var pad_mat := StandardMaterial3D.new()
    pad_mat.albedo_color = Color(0.95, 0.78, 0.08)
    pad_mat.roughness = 0.65

    var pillar_coords: Array[Vector3] = [
        Vector3(-9.5, 0.0, 8.0),
        Vector3(-9.5, 0.0, -10.0),
        Vector3(-28.0, 0.0, 10.0),
        Vector3(-28.0, 0.0, -16.0),
        Vector3(-14.0, 0.0, -18.0),
        Vector3(8.5, 0.0, 0.0),
        Vector3(8.5, 0.0, -18.0),
    ]
    for pc in pillar_coords:
        var col := MeshInstance3D.new()
        var cm := BoxMesh.new()
        cm.size = Vector3(0.68, WALL_HEIGHT, 0.68)
        cm.material = blue_col_mat
        col.mesh = cm
        col.position = Vector3(pc.x, WALL_HEIGHT * 0.5, pc.z)
        add_child(col)

        var pad := MeshInstance3D.new()
        var pm := BoxMesh.new()
        pm.size = Vector3(0.92, 1.4, 0.92)
        pm.material = pad_mat
        pad.mesh = pm
        pad.position = Vector3(pc.x, 0.7, pc.z)
        add_child(pad)

    var door_mat := StandardMaterial3D.new()
    door_mat.albedo_color = Color(0.12, 0.33, 0.62)
    door_mat.metallic = 0.45
    door_mat.roughness = 0.48
    var doors: Array[Dictionary] = [
        {"pos": Vector3(0.0, 2.2, -42.2), "rot_y": 0.0},
        {"pos": Vector3(-32.0, 2.2, 44.2), "rot_y": 0.0},
        {"pos": Vector3(-18.0, 2.2, 44.2), "rot_y": 0.0},
        {"pos": Vector3(-49.2, 2.2, -8.0), "rot_y": PI * 0.5},
    ]
    for d in doors:
        var dpos: Vector3 = d["pos"]
        var drot: float = float(d["rot_y"])
        var door := MeshInstance3D.new()
        var dm := BoxMesh.new()
        dm.size = Vector3(5.6, 4.4, 0.25)
        dm.material = door_mat
        door.mesh = dm
        door.position = dpos
        door.rotation.y = drot
        add_child(door)


func _build_banners_and_flags() -> void:
    var banner_defs: Array[Dictionary] = [
        {
            "pos": Vector3(-18.0, 3.8, -42.1),
            "rot_y": 0.0,
            "size": Vector2(22.0, 4.4),
            "tex": _make_banner_texture(Color(0.94, 0.95, 0.96), Color(0.86, 0.12, 0.14), true),
        },
        {
            "pos": Vector3(-49.1, 3.6, -24.0),
            "rot_y": PI * 0.5,
            "size": Vector2(18.0, 4.0),
            "tex": _make_banner_texture(Color(0.09, 0.11, 0.16), Color(0.95, 0.78, 0.08), true),
        },
        {
            "pos": Vector3(13.1, 3.4, -10.0),
            "rot_y": -PI * 0.5,
            "size": Vector2(20.0, 4.0),
            "tex": _make_banner_texture(Color(0.08, 0.22, 0.45), Color(0.15, 0.78, 0.98), true),
        },
        {
            "pos": Vector3(-18.0, 3.6, 44.1),
            "rot_y": PI,
            "size": Vector2(18.0, 3.8),
            "tex": _make_banner_texture(Color(0.82, 0.12, 0.15), Color(0.96, 0.96, 0.98), true),
        },
    ]
    for bd in banner_defs:
        var bpos: Vector3 = bd["pos"]
        var brot: float = float(bd["rot_y"])
        var bsize: Vector2 = bd["size"]
        var btex: Texture2D = bd["tex"]
        var mat := StandardMaterial3D.new()
        mat.albedo_texture = btex
        mat.roughness = 0.65
        mat.cull_mode = BaseMaterial3D.CULL_DISABLED
        var qm := QuadMesh.new()
        qm.size = bsize
        qm.material = mat
        var mi := MeshInstance3D.new()
        mi.mesh = qm
        mi.position = bpos
        mi.rotation.y = brot
        add_child(mi)

    var flag_texs: Array[ImageTexture] = [
        _make_flag_texture(Color(0.05, 0.05, 0.06), Color(0.82, 0.10, 0.12), Color(0.96, 0.80, 0.08)),
        _make_flag_texture(Color(0.08, 0.34, 0.72), Color(0.96, 0.82, 0.12), Color(0.08, 0.34, 0.72)),
        _make_flag_texture(Color(0.06, 0.48, 0.24), Color(0.96, 0.96, 0.96), Color(0.82, 0.12, 0.14)),
        _make_flag_texture(Color(0.82, 0.12, 0.14), Color(0.96, 0.96, 0.96), Color(0.08, 0.28, 0.65)),
    ]
    for i in range(4):
        var fm := StandardMaterial3D.new()
        fm.albedo_texture = flag_texs[i]
        fm.cull_mode = BaseMaterial3D.CULL_DISABLED
        var fq := QuadMesh.new()
        fq.size = Vector2(3.2, 2.0)
        fq.material = fm
        var fmi := MeshInstance3D.new()
        fmi.mesh = fq
        fmi.position = Vector3(13.0, 4.6, 16.0 - float(i) * 4.4)
        fmi.rotation.y = -PI * 0.5
        add_child(fmi)


func _build_start_gantry_and_triggers() -> void:
    var chk_mat := StandardMaterial3D.new()
    chk_mat.albedo_texture = _make_checkered_texture()
    chk_mat.roughness = 0.28
    chk_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
    var sf_strip := MeshInstance3D.new()
    var sq := QuadMesh.new()
    sq.size = Vector2(TRACK_WIDTH, 1.8)
    sq.material = chk_mat
    sf_strip.mesh = sq
    sf_strip.position = Vector3(0.0, 0.028, 14.0)
    sf_strip.rotation.x = -PI * 0.5
    add_child(sf_strip)

    var arch_mat := StandardMaterial3D.new()
    arch_mat.albedo_color = Color(0.10, 0.12, 0.15)
    arch_mat.metallic = 0.6
    arch_mat.roughness = 0.35
    var cyan_mat := StandardMaterial3D.new()
    cyan_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
    cyan_mat.albedo_color = Color(0.12, 0.80, 1.0)

    for sx in [-HALF_W - 0.5, HALF_W + 0.5]:
        var leg := MeshInstance3D.new()
        var lm := BoxMesh.new()
        lm.size = Vector3(0.32, 4.8, 0.32)
        lm.material = arch_mat
        leg.mesh = lm
        leg.position = Vector3(sx, 2.4, 14.0)
        add_child(leg)

    var top_bar := MeshInstance3D.new()
    var tbm := BoxMesh.new()
    tbm.size = Vector3(TRACK_WIDTH + 1.4, 0.68, 0.42)
    tbm.material = arch_mat
    top_bar.mesh = tbm
    top_bar.position = Vector3(0.0, 4.6, 14.0)
    add_child(top_bar)

    var led_strip := MeshInstance3D.new()
    var lsm := BoxMesh.new()
    lsm.size = Vector3(TRACK_WIDTH + 0.6, 0.12, 0.48)
    lsm.material = cyan_mat
    led_strip.mesh = lsm
    led_strip.position = Vector3(0.0, 4.22, 14.0)
    add_child(led_strip)

    _create_trigger(Vector3(0.0, 1.2, 14.0), 0.0, true, 0)
    _create_trigger(Vector3(-24.0, 1.2, -30.0), PI * 0.5, false, 0)
    _create_trigger(Vector3(-20.0, 1.2, 8.0), 0.0, false, 1)
    _create_trigger(Vector3(-22.0, 1.2, 34.0), PI * 0.5, false, 2)


func _create_trigger(pos: Vector3, rot_y: float, is_sf: bool, idx: int) -> void:
    var area := Area3D.new()
    area.position = pos
    area.rotation.y = rot_y
    var col := CollisionShape3D.new()
    var box := BoxShape3D.new()
    box.size = Vector3(TRACK_WIDTH + 2.5, 3.0, 1.8)
    col.shape = box
    area.add_child(col)
    area.body_entered.connect(func(body: Node3D) -> void:
        if lap_timer == null or not body.is_in_group("player_kart"):
            return
        if is_sf:
            lap_timer.call("cross_start_finish_line")
        else:
            lap_timer.call("pass_checkpoint", idx)
    )
    add_child(area)


func _extract_glb_mesh(path: String) -> Mesh:
    if not ResourceLoader.exists(path):
        return null
    var packed := load(path) as PackedScene
    if packed == null:
        return null
    var inst := packed.instantiate()
    var found: Mesh = null
    var stack: Array[Node] = [inst]
    while not stack.is_empty():
        var cur: Node = stack.pop_back()
        if cur is MeshInstance3D and cur.mesh != null:
            found = cur.mesh
            break
        for ch in cur.get_children():
            stack.append(ch)
    inst.free()
    return found


func _build_props_multimesh() -> void:
    var barrel_mesh: Mesh = _extract_glb_mesh("res://models/track_barrel.glb")
    if barrel_mesh != null:
        var barrel_transforms: Array[Transform3D] = []
        for z in range(18, -22, -2):
            barrel_transforms.append(Transform3D(Basis.IDENTITY, Vector3(HALF_W + 1.35, 0.0, float(z))))
        for x in range(-12, -28, -2):
            barrel_transforms.append(Transform3D(Basis.IDENTITY, Vector3(float(x), 0.0, -35.8)))
        for z in range(24, 34, 2):
            barrel_transforms.append(Transform3D(Basis.IDENTITY, Vector3(5.6, 0.0, float(z))))

        var mm_b := MultiMesh.new()
        mm_b.transform_format = MultiMesh.TRANSFORM_3D
        mm_b.mesh = barrel_mesh
        mm_b.instance_count = barrel_transforms.size()
        for i in range(barrel_transforms.size()):
            mm_b.set_instance_transform(i, barrel_transforms[i])
        var mmi_b := MultiMeshInstance3D.new()
        mmi_b.multimesh = mm_b
        add_child(mmi_b)

    var tire_mesh: Mesh = _extract_glb_mesh("res://models/tire_barrier.glb")
    if tire_mesh != null:
        var n: int = sampled_points.size()
        var tire_xforms: Array[Transform3D] = []
        for i in range(0, n, 2):
            var turn: float = sampled_tangents[(i - 2 + n) % n].cross(sampled_tangents[(i + 2) % n]).y
            if absf(turn) < 0.16:
                continue
            var outer_side: float = 1.0 if turn > 0.0 else -1.0
            var pos_out: Vector3 = sampled_points[i] + sampled_rights[i] * outer_side * (HALF_W + 1.15)
            var rot := Basis(Vector3.UP, float(i) * 0.9)
            tire_xforms.append(Transform3D(rot, Vector3(pos_out.x, 0.0, pos_out.z)))

            if i % 4 == 0:
                var pos_in: Vector3 = sampled_points[i] - sampled_rights[i] * outer_side * (HALF_W + 1.15)
                tire_xforms.append(Transform3D(Basis(Vector3.UP, float(i) * 1.4), Vector3(pos_in.x, 0.0, pos_in.z)))

        if not tire_xforms.is_empty():
            var mm_t := MultiMesh.new()
            mm_t.transform_format = MultiMesh.TRANSFORM_3D
            mm_t.mesh = tire_mesh
            mm_t.instance_count = tire_xforms.size()
            for i in range(tire_xforms.size()):
                mm_t.set_instance_transform(i, tire_xforms[i])
            var mmi_t := MultiMeshInstance3D.new()
            mmi_t.multimesh = mm_t
            add_child(mmi_t)
