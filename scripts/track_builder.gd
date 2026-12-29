extends Node3D

# Замкнутая крытая трасса нового уровня (PBR нормали/шероховатость, бесшовные
# выпуклые коллайдеры барьеров, прорезиненная траектория, контактные тени AO,
# указатели поворотов, ореолы света и чёткая разметка).
const CONTROL_POINTS: Array[Vector2] = [
	Vector2(0.0, 22.0),
	Vector2(0.0, 0.0),
	Vector2(0.0, -22.0),
	Vector2(-8.0, -32.0),
	Vector2(-24.0, -30.0),
	Vector2(-36.0, -18.0),
	Vector2(-34.0, -4.0),
	Vector2(-20.0, 2.0),
	Vector2(-20.0, 14.0),
	Vector2(-34.0, 20.0),
	Vector2(-32.0, 33.0),
	Vector2(-12.0, 34.0),
	Vector2(-1.5, 30.0),
]

const GRID_SLOTS: Array[Vector3] = [
	Vector3(-1.3, 0.022, 18.2),
	Vector3(1.3, 0.022, 21.0),
	Vector3(-1.3, 0.022, 23.8),
]

const TRACK_WIDTH := 7.6
const HALF_W := TRACK_WIDTH * 0.5
const SAMPLES_PER_SEG := 14
const WALL_HEIGHT := 7.4
const REAR_HALF_TRACK := 0.550

var lap_timer: Node
var sampled_points: Array[Vector3] = []
var sampled_tangents: Array[Vector3] = []
var sampled_rights: Array[Vector3] = []
var sampled_curvatures: Array[float] = []

var _contact_shadow_tex: GradientTexture2D


func build_track(timer_node: Node) -> void:
	lap_timer = timer_node
	_contact_shadow_tex = _make_radial_gradient_tex(Color(0.0, 0.0, 0.0, 0.62), Color(0.0, 0.0, 0.0, 0.0), 128)
	_sample_closed_spline()
	_build_hall_shell()
	_build_track_surface_and_kerbs()
	_build_barriers_and_colliders()
	_build_corner_chevrons()
	_build_ceiling_lights()
	_build_columns_and_doors()
	_build_banners_and_flags()
	_build_start_gantry_and_triggers()
	_build_brake_markers()
	_build_props_multimesh()


func get_centerline_points() -> PackedVector3Array:
	var out := PackedVector3Array()
	out.resize(sampled_points.size())
	for i in range(sampled_points.size()):
		out[i] = sampled_points[i] + Vector3(0.0, 0.06, 0.0)
	return out


func get_nearest_waypoint_index(world_pos: Vector3) -> int:
	if sampled_points.is_empty():
		return 0
	var best_idx: int = 0
	var best_d2: float = INF
	for i in range(sampled_points.size()):
		var d2: float = world_pos.distance_squared_to(sampled_points[i])
		if d2 < best_d2:
			best_d2 = d2
			best_idx = i
	return best_idx


func get_grid_transform(slot_index: int) -> Transform3D:
	var idx: int = clampi(slot_index, 0, GRID_SLOTS.size() - 1)
	var sl: Vector3 = GRID_SLOTS[idx]
	return Transform3D(Basis.IDENTITY, Vector3(sl.x, 0.06, sl.z + 0.55))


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
	sampled_curvatures.clear()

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

	for i in range(total):
		var t_prv: Vector3 = sampled_tangents[(i - 3 + total) % total]
		var t_nxt: Vector3 = sampled_tangents[(i + 3) % total]
		sampled_curvatures.append(t_prv.cross(t_nxt).y)


func _make_noise_image(size: int, freq: float, octaves: int, seed_val: int, ntype: int = FastNoiseLite.TYPE_SIMPLEX_SMOOTH) -> Image:
	var fn := FastNoiseLite.new()
	fn.seed = seed_val
	fn.noise_type = ntype
	fn.fractal_type = FastNoiseLite.FRACTAL_FBM
	fn.fractal_octaves = octaves
	fn.frequency = freq
	return fn.get_seamless_image(size, size, false, false, 0.1, true)


func _make_radial_gradient_tex(c_inner: Color, c_outer: Color, res: int) -> GradientTexture2D:
	var g := Gradient.new()
	g.set_color(0, c_inner)
	g.set_color(1, c_outer)
	var gt := GradientTexture2D.new()
	gt.gradient = g
	gt.width = res
	gt.height = res
	gt.fill = GradientTexture2D.FILL_RADIAL
	gt.fill_from = Vector2(0.5, 0.5)
	gt.fill_to = Vector2(1.0, 0.5)
	return gt


func _make_linear_fade_tex(c_top: Color, c_bot: Color, res: int) -> GradientTexture2D:
	var g := Gradient.new()
	g.set_color(0, c_top)
	g.set_color(1, c_bot)
	var gt := GradientTexture2D.new()
	gt.gradient = g
	gt.width = res
	gt.height = res
	gt.fill = GradientTexture2D.FILL_LINEAR
	gt.fill_from = Vector2(0.5, 0.0)
	gt.fill_to = Vector2(0.5, 1.0)
	return gt


func _make_concrete_pbr() -> StandardMaterial3D:
	var noise := _make_noise_image(512, 0.032, 4, 42)
	var rough_noise := _make_noise_image(512, 0.018, 3, 99)

	var alb := noise.duplicate()
	alb.convert(Image.FORMAT_RGBA8)
	alb.adjust_bcs(1.22, 0.42, 1.0)
	var seam_col := Color(0.22, 0.23, 0.25, 1.0)
	alb.fill_rect(Rect2i(0, 0, 512, 3), seam_col)
	alb.fill_rect(Rect2i(0, 256, 512, 3), seam_col)
	alb.fill_rect(Rect2i(0, 0, 3, 512), seam_col)
	alb.fill_rect(Rect2i(256, 0, 3, 512), seam_col)
	alb.generate_mipmaps()

	var bump := noise.duplicate()
	bump.convert(Image.FORMAT_RGB8)
	bump.fill_rect(Rect2i(0, 0, 512, 3), Color(0.05, 0.05, 0.05))
	bump.fill_rect(Rect2i(0, 256, 512, 3), Color(0.05, 0.05, 0.05))
	bump.fill_rect(Rect2i(0, 0, 3, 512), Color(0.05, 0.05, 0.05))
	bump.fill_rect(Rect2i(256, 0, 3, 512), Color(0.05, 0.05, 0.05))
	bump.bump_map_to_normal_map(1.4)
	bump.generate_mipmaps()

	rough_noise.adjust_bcs(1.20, 0.35, 1.0)
	rough_noise.generate_mipmaps()

	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(0.46, 0.48, 0.52)
	mat.albedo_texture = ImageTexture.create_from_image(alb)
	mat.normal_enabled = true
	mat.normal_texture = ImageTexture.create_from_image(bump)
	mat.normal_scale = 0.42
	mat.roughness = 0.78
	mat.roughness_texture = ImageTexture.create_from_image(rough_noise)
	mat.roughness_texture_channel = BaseMaterial3D.TEXTURE_CHANNEL_RED
	mat.metallic = 0.02
	mat.uv1_scale = Vector3(12, 14, 1)
	mat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	return mat


func _make_asphalt_pbr() -> StandardMaterial3D:
	var grain := _make_noise_image(512, 0.22, 3, 108)
	var rough := _make_noise_image(512, 0.032, 3, 211)

	var alb := grain.duplicate()
	alb.convert(Image.FORMAT_RGBA8)
	alb.adjust_bcs(1.36, 0.30, 1.0)
	alb.generate_mipmaps()

	var bump := grain.duplicate()
	bump.convert(Image.FORMAT_RGB8)
	bump.bump_map_to_normal_map(1.35)
	bump.generate_mipmaps()

	rough.adjust_bcs(1.24, 0.36, 1.0)
	rough.generate_mipmaps()

	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(0.56, 0.58, 0.62)
	mat.vertex_color_use_as_albedo = true
	mat.albedo_texture = ImageTexture.create_from_image(alb)
	mat.normal_enabled = true
	mat.normal_texture = ImageTexture.create_from_image(bump)
	mat.normal_scale = 0.36
	mat.roughness = 0.74
	mat.roughness_texture = ImageTexture.create_from_image(rough)
	mat.roughness_texture_channel = BaseMaterial3D.TEXTURE_CHANNEL_RED
	mat.metallic = 0.02
	mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	mat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	return mat


func _make_corrugated_wall_pbr() -> StandardMaterial3D:
	var bump := Image.create(512, 512, false, Image.FORMAT_RGB8)
	bump.fill(Color(0.32, 0.32, 0.32))
	var alb := Image.create(512, 512, false, Image.FORMAT_RGBA8)
	alb.fill(Color(0.54, 0.55, 0.57, 1.0))

	for col in range(0, 512, 32):
		bump.fill_rect(Rect2i(col + 6, 0, 14, 512), Color(0.88, 0.88, 0.88))
		bump.fill_rect(Rect2i(col + 20, 0, 4, 512), Color(0.58, 0.58, 0.58))
		alb.fill_rect(Rect2i(col + 6, 0, 14, 512), Color(0.62, 0.63, 0.66, 1.0))
		alb.fill_rect(Rect2i(col + 24, 0, 5, 512), Color(0.44, 0.45, 0.47, 1.0))

	for row in range(0, 512, 256):
		alb.fill_rect(Rect2i(0, row, 512, 4), Color(0.32, 0.33, 0.35, 1.0))
		bump.fill_rect(Rect2i(0, row, 512, 4), Color(0.10, 0.10, 0.10))

	bump.bump_map_to_normal_map(3.0)
	bump.generate_mipmaps()
	alb.generate_mipmaps()

	var mat := StandardMaterial3D.new()
	mat.albedo_texture = ImageTexture.create_from_image(alb)
	mat.normal_enabled = true
	mat.normal_texture = ImageTexture.create_from_image(bump)
	mat.normal_scale = 0.68
	mat.metallic = 0.24
	mat.roughness = 0.58
	mat.uv1_scale = Vector3(12, 2, 1)
	mat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	return mat


func _make_barrier_pbr() -> StandardMaterial3D:
	var bump := Image.create(256, 256, false, Image.FORMAT_RGB8)
	bump.fill(Color(0.50, 0.50, 0.50))
	for col in range(0, 256, 32):
		bump.fill_rect(Rect2i(col, 0, 4, 256), Color(0.12, 0.12, 0.12))
		bump.fill_rect(Rect2i(col + 10, 28, 12, 200), Color(0.84, 0.84, 0.84))
	bump.fill_rect(Rect2i(0, 0, 256, 26), Color(0.92, 0.92, 0.92))
	bump.fill_rect(Rect2i(0, 224, 256, 32), Color(0.28, 0.28, 0.28))
	bump.bump_map_to_normal_map(2.2)
	bump.generate_mipmaps()

	var mat := StandardMaterial3D.new()
	mat.vertex_color_use_as_albedo = true
	mat.normal_enabled = true
	mat.normal_texture = ImageTexture.create_from_image(bump)
	mat.normal_scale = 0.58
	mat.roughness = 0.44
	mat.metallic = 0.02
	mat.clearcoat_enabled = true
	mat.clearcoat = 0.30
	mat.clearcoat_roughness = 0.26
	mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	mat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	return mat


func _make_checkered_texture() -> ImageTexture:
	var size := 256
	var img := Image.create(size, size, false, Image.FORMAT_RGBA8)
	for y in range(size):
		for x in range(size):
			var cell: int = ((x / 32) + (y / 32)) % 2
			img.set_pixel(x, y, Color(0.92, 0.93, 0.95) if cell == 0 else Color(0.05, 0.055, 0.07))
	img.generate_mipmaps()
	return ImageTexture.create_from_image(img)


func _make_flag_texture(c1: Color, c2: Color, c3: Color) -> ImageTexture:
	var img := Image.create(96, 64, false, Image.FORMAT_RGBA8)
	img.fill_rect(Rect2i(0, 0, 96, 22), c1)
	img.fill_rect(Rect2i(0, 22, 96, 21), c2)
	img.fill_rect(Rect2i(0, 43, 96, 21), c3)
	img.generate_mipmaps()
	return ImageTexture.create_from_image(img)


func _make_chevron_texture() -> ImageTexture:
	var img := Image.create(256, 256, false, Image.FORMAT_RGBA8)
	img.fill(Color(0, 0, 0, 0))
	for y in range(256):
		for x in range(256):
			var nx: float = absf(float(x) - 128.0) / 128.0
			var target_y: float = 52.0 + nx * 138.0
			var d: float = absf(float(y) - target_y)
			if d < 22.0:
				var alpha: float = clampf((22.0 - d) * 0.25, 0.0, 0.78)
				img.set_pixel(x, y, Color(0.95, 0.97, 1.0, alpha))
	img.generate_mipmaps()
	return ImageTexture.create_from_image(img)


func _make_turn_chevron_texture() -> ImageTexture:
	# Высококонтрастный знак направления поворота (<), разворачивается на 180° вокруг Z для правых поворотов
	var size := 128
	var img := Image.create(size, size, false, Image.FORMAT_RGBA8)
	var bg := Color(0.06, 0.065, 0.08, 1.0)
	var yel := Color(0.98, 0.80, 0.08, 1.0)
	img.fill(bg)
	img.fill_rect(Rect2i(0, 0, size, 6), yel)
	img.fill_rect(Rect2i(0, size - 6, size, 6), yel)
	for y in range(6, size - 6):
		var ny: float = absf(float(y) - 64.0) / 64.0
		var target_x: float = 26.0 + ny * 66.0
		for x in range(4, size - 4):
			if absf(float(x) - target_x) < 18.0:
				img.set_pixel(x, y, yel)
	img.generate_mipmaps()
	return ImageTexture.create_from_image(img)


func _make_sponsor_board_texture(bg: Color, accent: Color, trim: Color) -> ImageTexture:
	var w := 512
	var h := 160
	var img := Image.create(w, h, false, Image.FORMAT_RGBA8)
	img.fill(bg)
	img.fill_rect(Rect2i(0, 0, w, 12), accent)
	img.fill_rect(Rect2i(0, h - 12, w, 12), accent)
	img.fill_rect(Rect2i(0, 12, 22, h - 24), trim)
	img.fill_rect(Rect2i(w - 22, 12, 22, h - 24), trim)
	for k in range(3):
		img.fill_rect(Rect2i(40 + k * 22, 12, 10, h - 24), accent)
		img.fill_rect(Rect2i(w - 94 + k * 22, 12, 10, h - 24), accent)
	img.generate_mipmaps()
	return ImageTexture.create_from_image(img)


func _emit_quad(
	st: SurfaceTool,
	p0: Vector3, p1: Vector3, p2: Vector3, p3: Vector3,
	uv0: Vector2, uv1: Vector2, uv2: Vector2, uv3: Vector2,
	normal: Vector3, color: Color
) -> void:
	st.set_color(color)
	st.set_normal(normal)
	st.set_uv(uv0)
	st.add_vertex(p0)
	st.set_uv(uv1)
	st.add_vertex(p1)
	st.set_uv(uv2)
	st.add_vertex(p2)

	st.set_color(color)
	st.set_normal(normal)
	st.set_uv(uv0)
	st.add_vertex(p0)
	st.set_uv(uv2)
	st.add_vertex(p2)
	st.set_uv(uv3)
	st.add_vertex(p3)


func _emit_smooth_quad(
	st: SurfaceTool,
	p0: Vector3, p1: Vector3, p2: Vector3, p3: Vector3,
	uv0: Vector2, uv1: Vector2, uv2: Vector2, uv3: Vector2,
	n0: Vector3, n1: Vector3, c0: Color, c1: Color
) -> void:
	# p0/p3 лежат на узле i (n0, c0), p1/p2 — на узле i+1 (n1, c1)
	st.set_color(c0)
	st.set_normal(n0)
	st.set_uv(uv0)
	st.add_vertex(p0)
	st.set_color(c1)
	st.set_normal(n1)
	st.set_uv(uv1)
	st.add_vertex(p1)
	st.set_color(c1)
	st.set_normal(n1)
	st.set_uv(uv2)
	st.add_vertex(p2)

	st.set_color(c0)
	st.set_normal(n0)
	st.set_uv(uv0)
	st.add_vertex(p0)
	st.set_color(c1)
	st.set_normal(n1)
	st.set_uv(uv2)
	st.add_vertex(p2)
	st.set_color(c0)
	st.set_normal(n0)
	st.set_uv(uv3)
	st.add_vertex(p3)


func _build_hall_shell() -> void:
	var floor_body := StaticBody3D.new()
	floor_body.position = Vector3(-17.0, -0.5, 2.0)
	var floor_pm := PhysicsMaterial.new()
	floor_pm.friction = 0.85
	floor_pm.bounce = 0.0
	floor_body.physics_material_override = floor_pm

	var floor_mesh := MeshInstance3D.new()
	var box := BoxMesh.new()
	box.size = Vector3(84.0, 1.0, 96.0)
	box.material = _make_concrete_pbr()
	floor_mesh.mesh = box
	floor_mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	floor_body.add_child(floor_mesh)

	var floor_col := CollisionShape3D.new()
	var col_shape := BoxShape3D.new()
	col_shape.size = box.size
	floor_col.shape = col_shape
	floor_body.add_child(floor_col)
	add_child(floor_body)

	var wall_mat := _make_corrugated_wall_pbr()
	var dado_mat := StandardMaterial3D.new()
	dado_mat.albedo_color = Color(0.18, 0.20, 0.24)
	dado_mat.roughness = 0.68
	var stripe_mat := StandardMaterial3D.new()
	stripe_mat.albedo_color = Color(0.92, 0.72, 0.08)
	stripe_mat.roughness = 0.48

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
		wm.material = wall_mat
		wall.mesh = wm
		wall.position = wpos
		wall.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(wall)

		var dado := MeshInstance3D.new()
		var dm := BoxMesh.new()
		dm.size = Vector3(sz.x + 0.12, 1.45, sz.z + 0.12)
		dm.material = dado_mat
		dado.mesh = dm
		dado.position = Vector3(wpos.x, 0.725, wpos.z)
		dado.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(dado)

		var trim := MeshInstance3D.new()
		var tm := BoxMesh.new()
		tm.size = Vector3(sz.x + 0.16, 0.14, sz.z + 0.16)
		tm.material = stripe_mat
		trim.mesh = tm
		trim.position = Vector3(wpos.x, 1.48, wpos.z)
		trim.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(trim)

	# Потолок НЕ отбрасывает тень, чтобы DirectionalLight3D рисовал тени от карта и барьеров!
	var ceil_mat := StandardMaterial3D.new()
	ceil_mat.albedo_color = Color(0.14, 0.16, 0.20)
	ceil_mat.roughness = 0.88
	var ceil_mesh := MeshInstance3D.new()
	var cm := BoxMesh.new()
	cm.size = Vector3(72.0, 0.5, 96.0)
	cm.material = ceil_mat
	ceil_mesh.mesh = cm
	ceil_mesh.position = Vector3(-18.0, WALL_HEIGHT + 0.25, 2.0)
	ceil_mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(ceil_mesh)

	var truss_mat := StandardMaterial3D.new()
	truss_mat.albedo_color = Color(0.20, 0.22, 0.26)
	truss_mat.metallic = 0.65
	truss_mat.roughness = 0.42
	for zi in range(-36, 42, 10):
		var beam := MeshInstance3D.new()
		var bm := BoxMesh.new()
		bm.size = Vector3(64.0, 0.36, 0.28)
		bm.material = truss_mat
		beam.mesh = bm
		beam.position = Vector3(-18.0, WALL_HEIGHT - 0.32, float(zi))
		beam.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(beam)


func _build_track_surface_and_kerbs() -> void:
	var n: int = sampled_points.size()
	var us: Array[float] = [0.0, 0.12, 0.28, 0.44, 0.56, 0.72, 0.88, 1.0]

	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)

	var v_accum: float = 0.0
	var seg_vs: Array[float] = []
	for i in range(n):
		seg_vs.append(v_accum)
		v_accum += sampled_points[i].distance_to(sampled_points[(i + 1) % n])

	for i in range(n):
		var ni: int = (i + 1) % n
		var p0: Vector3 = sampled_points[i]
		var p1: Vector3 = sampled_points[ni]
		var r0: Vector3 = sampled_rights[i]
		var r1: Vector3 = sampled_rights[ni]
		var v0: float = seg_vs[i] / 2.8
		var v1: float = (v_accum if ni == 0 else seg_vs[ni]) / 2.8

		# Смещение прорезиненной траектории внутрь апекса на поворотах
		var shift0: float = clampf(-sampled_curvatures[i] * 0.75, -0.24, 0.24)
		var shift1: float = clampf(-sampled_curvatures[ni] * 0.75, -0.24, 0.24)

		for k in range(us.size() - 1):
			var u_a: float = us[k]
			var u_b: float = us[k + 1]
			var oa: float = (u_a - 0.5) * TRACK_WIDTH
			var ob: float = (u_b - 0.5) * TRACK_WIDTH

			var q0 := p0 + r0 * oa + Vector3(0.0, 0.012, 0.0)
			var q1 := p0 + r0 * ob + Vector3(0.0, 0.012, 0.0)
			var q2 := p1 + r1 * ob + Vector3(0.0, 0.012, 0.0)
			var q3 := p1 + r1 * oa + Vector3(0.0, 0.012, 0.0)

			var c_a0: Color = _asphalt_vertex_color(u_a, shift0)
			var c_b0: Color = _asphalt_vertex_color(u_b, shift0)
			var c_b1: Color = _asphalt_vertex_color(u_b, shift1)
			var c_a1: Color = _asphalt_vertex_color(u_a, shift1)

			st.set_color(c_a0)
			st.set_normal(Vector3.UP)
			st.set_uv(Vector2(u_a * 2.5, v0))
			st.add_vertex(q0)
			st.set_color(c_b0)
			st.set_uv(Vector2(u_b * 2.5, v0))
			st.add_vertex(q1)
			st.set_color(c_b1)
			st.set_uv(Vector2(u_b * 2.5, v1))
			st.add_vertex(q2)

			st.set_color(c_a0)
			st.set_normal(Vector3.UP)
			st.set_uv(Vector2(u_a * 2.5, v0))
			st.add_vertex(q0)
			st.set_color(c_b1)
			st.set_uv(Vector2(u_b * 2.5, v1))
			st.add_vertex(q2)
			st.set_color(c_a1)
			st.set_uv(Vector2(u_a * 2.5, v1))
			st.add_vertex(q3)

	var track_mesh := MeshInstance3D.new()
	track_mesh.mesh = st.commit()
	track_mesh.material_override = _make_asphalt_pbr()
	track_mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(track_mesh)

	# Мягкие следы торможения перед первым поворотом (по ширине задней колеи карта ±0.520 м)
	var skid_st := SurfaceTool.new()
	skid_st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var has_skid: bool = false
	for i in range(n):
		var ni: int = (i + 1) % n
		var p0: Vector3 = sampled_points[i]
		var p1: Vector3 = sampled_points[ni]
		if p0.x > -2.5 and p0.z < -8.0 and p0.z > -21.5:
			var t_fade: float = clampf((absf(p0.z) - 8.0) / 4.0, 0.0, 1.0)
			var c_skid := Color(0.04, 0.045, 0.055, 0.34 * t_fade)
			for w_sign in [-1.0, 1.0]:
				var center_off: float = 0.45 + w_sign * REAR_HALF_TRACK
				var s0 := p0 + sampled_rights[i] * (center_off - 0.11) + Vector3(0.0, 0.017, 0.0)
				var s1 := p0 + sampled_rights[i] * (center_off + 0.11) + Vector3(0.0, 0.017, 0.0)
				var s2 := p1 + sampled_rights[ni] * (center_off + 0.11) + Vector3(0.0, 0.017, 0.0)
				var s3 := p1 + sampled_rights[ni] * (center_off - 0.11) + Vector3(0.0, 0.017, 0.0)
				_emit_quad(skid_st, s0, s1, s2, s3, Vector2.ZERO, Vector2.RIGHT, Vector2.ONE, Vector2.DOWN, Vector3.UP, c_skid)
				has_skid = true
	if has_skid:
		var skid_mat := StandardMaterial3D.new()
		skid_mat.vertex_color_use_as_albedo = true
		skid_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
		skid_mat.roughness = 0.34
		skid_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
		var skid_mesh := MeshInstance3D.new()
		skid_mesh.mesh = skid_st.commit()
		skid_mesh.material_override = skid_mat
		skid_mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(skid_mesh)

	# Чёткие белые нарисованные линии по краям полотна
	var line_st := SurfaceTool.new()
	line_st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var sides: Array[float] = [-1.0, 1.0]
	for side in sides:
		for i in range(n):
			var ni: int = (i + 1) % n
			var a0: Vector3 = sampled_points[i] + sampled_rights[i] * side * (HALF_W - 0.34) + Vector3(0.0, 0.019, 0.0)
			var b0: Vector3 = sampled_points[i] + sampled_rights[i] * side * (HALF_W - 0.20) + Vector3(0.0, 0.019, 0.0)
			var b1: Vector3 = sampled_points[ni] + sampled_rights[ni] * side * (HALF_W - 0.20) + Vector3(0.0, 0.019, 0.0)
			var a1: Vector3 = sampled_points[ni] + sampled_rights[ni] * side * (HALF_W - 0.34) + Vector3(0.0, 0.019, 0.0)
			_emit_quad(line_st, a0, b0, b1, a1, Vector2.ZERO, Vector2.RIGHT, Vector2.ONE, Vector2.DOWN, Vector3.UP, Color.WHITE)

	var line_mat := StandardMaterial3D.new()
	line_mat.albedo_color = Color(0.92, 0.94, 0.96)
	line_mat.roughness = 0.45
	line_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	var lines_mesh := MeshInstance3D.new()
	lines_mesh.mesh = line_st.commit()
	lines_mesh.material_override = line_mat
	lines_mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(lines_mesh)

	# Плавные скошенные красно-белые поребрики на всех апексах
	var kerb_st := SurfaceTool.new()
	kerb_st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for i in range(n):
		if absf(sampled_curvatures[i]) < 0.11:
			continue
		var ni: int = (i + 1) % n
		var side: float = -1.0 if sampled_curvatures[i] > 0.0 else 1.0
		var c_kerb := Color(0.86, 0.11, 0.13) if ((i / 2) % 2 == 0) else Color(0.94, 0.95, 0.97)
		var in0 := sampled_points[i] + sampled_rights[i] * side * (HALF_W - 0.44) + Vector3(0.0, 0.015, 0.0)
		var out0 := sampled_points[i] + sampled_rights[i] * side * (HALF_W + 0.18) + Vector3(0.0, 0.088, 0.0)
		var out1 := sampled_points[ni] + sampled_rights[ni] * side * (HALF_W + 0.18) + Vector3(0.0, 0.088, 0.0)
		var in1 := sampled_points[ni] + sampled_rights[ni] * side * (HALF_W - 0.44) + Vector3(0.0, 0.015, 0.0)
		var slope_n0 := (Vector3.UP - sampled_rights[i] * side * 0.14).normalized()
		var slope_n1 := (Vector3.UP - sampled_rights[ni] * side * 0.14).normalized()
		_emit_smooth_quad(kerb_st, in0, in1, out1, out0, Vector2.ZERO, Vector2.RIGHT, Vector2.ONE, Vector2.DOWN, slope_n0, slope_n1, c_kerb, c_kerb)

	var kerb_mat := StandardMaterial3D.new()
	kerb_mat.vertex_color_use_as_albedo = true
	kerb_mat.roughness = 0.42
	kerb_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	var kerb_mesh := MeshInstance3D.new()
	kerb_mesh.mesh = kerb_st.commit()
	kerb_mesh.material_override = kerb_mat
	add_child(kerb_mesh)

	# Шевроны направления трассы
	var chev_mat := StandardMaterial3D.new()
	chev_mat.albedo_texture = _make_chevron_texture()
	chev_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	chev_mat.roughness = 0.42
	chev_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	for i in range(6, n, 22):
		var qm := QuadMesh.new()
		qm.size = Vector2(2.4, 2.4)
		qm.material = chev_mat
		var chev := MeshInstance3D.new()
		chev.mesh = qm
		chev.position = sampled_points[i] + Vector3(0.0, 0.024, 0.0)
		var yaw: float = atan2(sampled_tangents[i].x, sampled_tangents[i].z)
		chev.rotation = Vector3(-PI * 0.5, yaw + PI, 0.0)
		chev.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(chev)


func _asphalt_vertex_color(u: float, apex_shift: float) -> Color:
	var dist_groove: float = absf((u - 0.5) - apex_shift)
	var rubber: float = clampf(1.0 - dist_groove / 0.28, 0.0, 1.0)
	var dust: float = clampf((absf(u - 0.5) - 0.36) / 0.14, 0.0, 1.0)
	var base: float = lerpf(0.46, 0.21, rubber * 0.88)
	base = lerpf(base, 0.56, dust * 0.35)
	return Color(base * 0.96, base * 0.98, base * 1.04)


func _build_barriers_and_colliders() -> void:
	var n: int = sampled_points.size()
	var barriers_body := StaticBody3D.new()
	barriers_body.name = "TrackBarriers"
	barriers_body.add_to_group("track_barrier")
	var barrier_pm := PhysicsMaterial.new()
	barrier_pm.friction = 0.42
	barrier_pm.bounce = 0.35
	barriers_body.physics_material_override = barrier_pm
	add_child(barriers_body)

	var vis_st := SurfaceTool.new()
	vis_st.begin(Mesh.PRIMITIVE_TRIANGLES)

	var ao_st := SurfaceTool.new()
	ao_st.begin(Mesh.PRIMITIVE_TRIANGLES)

	var inner_col_off: float = HALF_W + 0.18
	var outer_col_off: float = HALF_W + 0.74
	var sides: Array[float] = [-1.0, 1.0]
	for side in sides:
		var v_accum: float = 0.0
		for i in range(n):
			var ni: int = (i + 1) % n
			var p0: Vector3 = sampled_points[i]
			var p1: Vector3 = sampled_points[ni]
			var r0: Vector3 = sampled_rights[i] * side
			var r1: Vector3 = sampled_rights[ni] * side
			var seg_vec: Vector3 = p1 - p0
			var seg_len: float = seg_vec.length()
			var seg_dir: Vector3 = seg_vec / maxf(0.001, seg_len)

			# Бесшовная выпуклая клиновидная призма по точным узлам кривой (без торчащих углов!)
			var col_in0: Vector3 = p0 + r0 * inner_col_off
			var col_in1: Vector3 = p1 + r1 * inner_col_off
			var col_out0: Vector3 = p0 + r0 * outer_col_off
			var col_out1: Vector3 = p1 + r1 * outer_col_off

			var col := CollisionShape3D.new()
			if (col_in1 - col_in0).dot(seg_dir) > 0.05 and (col_out1 - col_out0).dot(seg_dir) > 0.05:
				var cshape := ConvexPolygonShape3D.new()
				cshape.points = PackedVector3Array([
					Vector3(col_in0.x, 0.0, col_in0.z),
					Vector3(col_in1.x, 0.0, col_in1.z),
					Vector3(col_out0.x, 0.0, col_out0.z),
					Vector3(col_out1.x, 0.0, col_out1.z),
					Vector3(col_in0.x, 1.65, col_in0.z),
					Vector3(col_in1.x, 1.65, col_in1.z),
					Vector3(col_out0.x, 1.65, col_out0.z),
					Vector3(col_out1.x, 1.65, col_out1.z),
				])
				col.shape = cshape
			else:
				var mid: Vector3 = (col_in0 + col_in1 + col_out0 + col_out1) * 0.25
				var fb_vec: Vector3 = col_in1 - col_in0
				var b := Basis.looking_at(fb_vec.normalized(), Vector3.UP)
				var shp := BoxShape3D.new()
				shp.size = Vector3(outer_col_off - inner_col_off, 1.65, maxf(0.1, fb_vec.length()))
				col.shape = shp
				col.transform = Transform3D(b, Vector3(mid.x, 0.825, mid.z))
			barriers_body.add_child(col)

			# Гладкий скошенный профиль Tecpro-барьера с плавными нормалями между сегментами
			var v0: float = v_accum / 2.2
			var v1: float = (v_accum + seg_len) / 2.2
			v_accum += seg_len

			var in_curve: bool = absf(sampled_curvatures[i]) > 0.09
			var c_mid: Color
			if in_curve:
				c_mid = Color(0.86, 0.11, 0.13) if ((i / 3) % 2 == 0) else Color(0.93, 0.94, 0.96)
			else:
				c_mid = Color(0.20, 0.22, 0.26)
			var c_skirt := Color(0.08, 0.085, 0.10)
			var c_top := Color(0.95, 0.78, 0.10) if not in_curve else c_mid

			var b_in0 := p0 + r0 * (HALF_W + 0.19)
			var b_in1 := p1 + r1 * (HALF_W + 0.19)
			var m0 := p0 + r0 * (HALF_W + 0.19) + Vector3(0.0, 0.15, 0.0)
			var m1 := p1 + r1 * (HALF_W + 0.19) + Vector3(0.0, 0.15, 0.0)
			var t_in0 := p0 + r0 * (HALF_W + 0.21) + Vector3(0.0, 0.56, 0.0)
			var t_in1 := p1 + r1 * (HALF_W + 0.21) + Vector3(0.0, 0.56, 0.0)
			var t_bev0 := p0 + r0 * (HALF_W + 0.31) + Vector3(0.0, 0.64, 0.0)
			var t_bev1 := p1 + r1 * (HALF_W + 0.31) + Vector3(0.0, 0.64, 0.0)
			var t_out0 := p0 + r0 * (HALF_W + 0.64) + Vector3(0.0, 0.64, 0.0)
			var t_out1 := p1 + r1 * (HALF_W + 0.64) + Vector3(0.0, 0.64, 0.0)

			var n0 := -r0.normalized()
			var n1 := -r1.normalized()
			var bev_n0 := (Vector3.UP + n0).normalized()
			var bev_n1 := (Vector3.UP + n1).normalized()
			_emit_smooth_quad(vis_st, b_in0, b_in1, m1, m0, Vector2(v0, 0.0), Vector2(v1, 0.0), Vector2(v1, 0.22), Vector2(v0, 0.22), n0, n1, c_skirt, c_skirt)
			_emit_smooth_quad(vis_st, m0, m1, t_in1, t_in0, Vector2(v0, 0.22), Vector2(v1, 0.22), Vector2(v1, 0.86), Vector2(v0, 0.86), n0, n1, c_mid, c_mid)
			_emit_smooth_quad(vis_st, t_in0, t_in1, t_bev1, t_bev0, Vector2(v0, 0.86), Vector2(v1, 0.86), Vector2(v1, 1.0), Vector2(v0, 1.0), bev_n0, bev_n1, c_top, c_top)
			_emit_quad(vis_st, t_bev0, t_bev1, t_out1, t_out0, Vector2(v0, 0.0), Vector2(v1, 0.0), Vector2(v1, 0.35), Vector2(v0, 0.35), Vector3.UP, c_mid)

			# Узкая полоса контактного AO у основания барьера (не перекрывает белые линии разметки)
			var ao_in0 := p0 + r0 * (HALF_W - 0.14) + Vector3(0.0, 0.016, 0.0)
			var ao_in1 := p1 + r1 * (HALF_W - 0.14) + Vector3(0.0, 0.016, 0.0)
			var ao_out0 := p0 + r0 * (HALF_W + 0.20) + Vector3(0.0, 0.016, 0.0)
			var ao_out1 := p1 + r1 * (HALF_W + 0.20) + Vector3(0.0, 0.016, 0.0)
			_emit_smooth_quad(ao_st, ao_in0, ao_in1, ao_out1, ao_out0, Vector2.ZERO, Vector2.RIGHT, Vector2.ONE, Vector2.DOWN, Vector3.UP, Vector3.UP, Color(0.0, 0.0, 0.0, 0.0), Color(0.0, 0.0, 0.0, 0.52))

	var vis_mesh := MeshInstance3D.new()
	vis_mesh.mesh = vis_st.commit()
	vis_mesh.material_override = _make_barrier_pbr()
	add_child(vis_mesh)

	var ao_mat := StandardMaterial3D.new()
	ao_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	ao_mat.vertex_color_use_as_albedo = true
	ao_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	ao_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	var ao_mesh := MeshInstance3D.new()
	ao_mesh.mesh = ao_st.commit()
	ao_mesh.material_override = ao_mat
	ao_mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(ao_mesh)


func _build_corner_chevrons() -> void:
	var n: int = sampled_points.size()
	var chev_tex: ImageTexture = _make_turn_chevron_texture()
	var board_mat := StandardMaterial3D.new()
	board_mat.albedo_texture = chev_tex
	board_mat.roughness = 0.34
	board_mat.emission_enabled = true
	board_mat.emission_texture = chev_tex
	board_mat.emission_energy_multiplier = 0.25

	var post_mat := StandardMaterial3D.new()
	post_mat.albedo_color = Color(0.14, 0.16, 0.19)
	post_mat.metallic = 0.65
	post_mat.roughness = 0.42

	var qm := QuadMesh.new()
	qm.size = Vector2(1.10, 0.72)
	qm.material = board_mat
	var post_mesh := BoxMesh.new()
	post_mesh.size = Vector3(0.06, 1.04, 0.06)
	post_mesh.material = post_mat

	for i in range(0, n, 4):
		var turn: float = sampled_curvatures[i]
		if absf(turn) < 0.17:
			continue
		var outer_side: float = 1.0 if turn > 0.0 else -1.0
		var b_pos: Vector3 = sampled_points[i] + sampled_rights[i] * outer_side * (HALF_W + 0.66) + Vector3(0.0, 1.04, 0.0)
		var look_dir: Vector3 = (-sampled_tangents[i] - sampled_rights[i] * outer_side * 0.35).normalized()
		var basis_b: Basis = Basis.looking_at(-look_dir, Vector3.UP)
		if turn < 0.0:
			basis_b = basis_b.rotated(basis_b.z, PI)

		var board := MeshInstance3D.new()
		board.mesh = qm
		board.transform = Transform3D(basis_b, b_pos)
		board.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(board)

		var post := MeshInstance3D.new()
		post.mesh = post_mesh
		post.position = Vector3(b_pos.x, 0.52, b_pos.z) + sampled_rights[i] * outer_side * 0.04
		post.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(post)


func _build_ceiling_lights() -> void:
	var led_mat := StandardMaterial3D.new()
	led_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	led_mat.albedo_color = Color(1.0, 0.99, 0.96)
	led_mat.emission_enabled = true
	led_mat.emission = Color(0.95, 0.98, 1.0)
	led_mat.emission_energy_multiplier = 3.4

	var housing_mat := StandardMaterial3D.new()
	housing_mat.albedo_color = Color(0.14, 0.16, 0.19)
	housing_mat.metallic = 0.55
	housing_mat.roughness = 0.45

	# Мягкий атмосферный ореол света под каждой LED-лентой
	var halo_mat := StandardMaterial3D.new()
	halo_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	halo_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	halo_mat.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	halo_mat.albedo_texture = _make_linear_fade_tex(Color(0.55, 0.72, 1.0, 0.16), Color(0.55, 0.72, 1.0, 0.0), 64)
	halo_mat.cull_mode = BaseMaterial3D.CULL_DISABLED

	var strip_xs: Array[float] = [-38.0, -24.0, -10.0, 0.0, 8.0]
	for x in strip_xs:
		var tube := MeshInstance3D.new()
		var tm := BoxMesh.new()
		tm.size = Vector3(0.30, 0.08, 76.0)
		tm.material = led_mat
		tube.mesh = tm
		tube.position = Vector3(x, WALL_HEIGHT - 0.56, 2.0)
		tube.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(tube)

		var housing := MeshInstance3D.new()
		var hm := BoxMesh.new()
		hm.size = Vector3(0.54, 0.14, 76.0)
		hm.material = housing_mat
		housing.mesh = hm
		housing.position = Vector3(x, WALL_HEIGHT - 0.46, 2.0)
		housing.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(housing)

		var halo := MeshInstance3D.new()
		var qm := QuadMesh.new()
		qm.size = Vector2(76.0, 2.6)
		qm.material = halo_mat
		halo.mesh = qm
		halo.position = Vector3(x, WALL_HEIGHT - 1.88, 2.0)
		halo.rotation.y = PI * 0.5
		halo.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(halo)

	# 7 источников OmniLight3D (меньше лимита 8 на меш в Mobile renderer)
	var light_defs: Array[Dictionary] = [
		{"pos": Vector3(0.0, 5.6, 16.0), "col": Color(0.95, 0.98, 1.0), "en": 3.4},
		{"pos": Vector3(0.0, 5.6, -12.0), "col": Color(0.96, 0.98, 1.0), "en": 3.2},
		{"pos": Vector3(-22.0, 5.6, -28.0), "col": Color(1.0, 0.93, 0.84), "en": 3.4},
		{"pos": Vector3(-34.0, 5.6, -8.0), "col": Color(0.92, 0.96, 1.0), "en": 3.0},
		{"pos": Vector3(-22.0, 5.6, 8.0), "col": Color(0.95, 0.98, 1.0), "en": 3.1},
		{"pos": Vector3(-30.0, 5.6, 28.0), "col": Color(1.0, 0.93, 0.84), "en": 3.2},
		{"pos": Vector3(-11.0, 5.6, 32.0), "col": Color(0.94, 0.97, 1.0), "en": 2.9},
	]
	for ld in light_defs:
		var ol := OmniLight3D.new()
		ol.position = ld["pos"]
		ol.light_color = ld["col"]
		ol.light_energy = float(ld["en"])
		ol.omni_range = 32.0
		ol.omni_attenuation = 1.55
		add_child(ol)


func _build_columns_and_doors() -> void:
	var blue_col_mat := StandardMaterial3D.new()
	blue_col_mat.albedo_color = Color(0.10, 0.30, 0.62)
	blue_col_mat.metallic = 0.65
	blue_col_mat.roughness = 0.36

	var pad_mat := StandardMaterial3D.new()
	pad_mat.albedo_color = Color(0.95, 0.78, 0.08)
	pad_mat.roughness = 0.48
	pad_mat.clearcoat_enabled = true
	pad_mat.clearcoat = 0.3

	var ao_mat := StandardMaterial3D.new()
	ao_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	ao_mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	ao_mat.albedo_texture = _contact_shadow_tex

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
		pm.size = Vector3(0.96, 1.45, 0.96)
		pm.material = pad_mat
		pad.mesh = pm
		pad.position = Vector3(pc.x, 0.725, pc.z)
		add_child(pad)

		var ao := MeshInstance3D.new()
		var aq := QuadMesh.new()
		aq.size = Vector2(2.6, 2.6)
		aq.material = ao_mat
		ao.mesh = aq
		ao.position = Vector3(pc.x, 0.015, pc.z)
		ao.rotation.x = -PI * 0.5
		ao.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(ao)

	var shutter_bump := Image.create(256, 256, false, Image.FORMAT_RGB8)
	shutter_bump.fill(Color(0.5, 0.5, 0.5))
	for row in range(0, 256, 16):
		shutter_bump.fill_rect(Rect2i(0, row, 256, 3), Color(0.12, 0.12, 0.12))
		shutter_bump.fill_rect(Rect2i(0, row + 4, 256, 9), Color(0.86, 0.86, 0.86))
	shutter_bump.bump_map_to_normal_map(3.5)
	shutter_bump.generate_mipmaps()

	var door_mat := StandardMaterial3D.new()
	door_mat.albedo_color = Color(0.12, 0.28, 0.52)
	door_mat.normal_enabled = true
	door_mat.normal_texture = ImageTexture.create_from_image(shutter_bump)
	door_mat.metallic = 0.58
	door_mat.roughness = 0.42

	var doors: Array[Dictionary] = [
		{"pos": Vector3(0.0, 2.2, -42.15), "rot_y": 0.0},
		{"pos": Vector3(-32.0, 2.2, 44.15), "rot_y": 0.0},
		{"pos": Vector3(-18.0, 2.2, 44.15), "rot_y": 0.0},
		{"pos": Vector3(-49.15, 2.2, -8.0), "rot_y": PI * 0.5},
	]
	for d in doors:
		var door := MeshInstance3D.new()
		var dm := BoxMesh.new()
		dm.size = Vector3(5.6, 4.4, 0.22)
		dm.material = door_mat
		door.mesh = dm
		door.position = d["pos"]
		door.rotation.y = float(d["rot_y"])
		door.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(door)


func _build_banners_and_flags() -> void:
	var frame_mat := StandardMaterial3D.new()
	frame_mat.albedo_color = Color(0.08, 0.09, 0.11)
	frame_mat.metallic = 0.6
	frame_mat.roughness = 0.4

	var banner_defs: Array[Dictionary] = [
		{
			"pos": Vector3(-18.0, 3.85, -42.0),
			"rot_y": 0.0,
			"size": Vector2(22.0, 4.2),
			"tex": _make_sponsor_board_texture(Color(0.09, 0.11, 0.15), Color(0.88, 0.12, 0.14), Color(0.95, 0.96, 0.98)),
			"title": "APEX KARTING",
			"title_col": Color(0.98, 0.99, 1.0),
		},
		{
			"pos": Vector3(-49.0, 3.65, -24.0),
			"rot_y": PI * 0.5,
			"size": Vector2(18.0, 3.8),
			"tex": _make_sponsor_board_texture(Color(0.08, 0.10, 0.15), Color(0.96, 0.78, 0.08), Color(0.18, 0.22, 0.30)),
			"title": "INDOOR GP ARENA",
			"title_col": Color(0.98, 0.84, 0.16),
		},
		{
			"pos": Vector3(13.0, 3.5, -10.0),
			"rot_y": -PI * 0.5,
			"size": Vector2(20.0, 3.8),
			"tex": _make_sponsor_board_texture(Color(0.06, 0.18, 0.36), Color(0.14, 0.78, 1.0), Color(0.94, 0.96, 0.99)),
			"title": "TURBO PRO SERIES",
			"title_col": Color(0.95, 0.98, 1.0),
		},
		{
			"pos": Vector3(-18.0, 3.65, 44.0),
			"rot_y": PI,
			"size": Vector2(18.0, 3.6),
			"tex": _make_sponsor_board_texture(Color(0.68, 0.09, 0.12), Color(0.95, 0.96, 0.98), Color(0.10, 0.12, 0.16)),
			"title": "FULL THROTTLE",
			"title_col": Color(0.98, 0.99, 1.0),
		},
	]
	for bd in banner_defs:
		var holder := Node3D.new()
		holder.position = bd["pos"]
		holder.rotation.y = float(bd["rot_y"])
		add_child(holder)

		var bsize: Vector2 = bd["size"]
		var bezel := MeshInstance3D.new()
		var bm := BoxMesh.new()
		bm.size = Vector3(bsize.x + 0.4, bsize.y + 0.4, 0.14)
		bm.material = frame_mat
		bezel.mesh = bm
		bezel.position = Vector3(0.0, 0.0, -0.08)
		bezel.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		holder.add_child(bezel)

		var mat := StandardMaterial3D.new()
		mat.albedo_texture = bd["tex"]
		mat.roughness = 0.42
		var qm := QuadMesh.new()
		qm.size = bsize
		qm.material = mat
		var mi := MeshInstance3D.new()
		mi.mesh = qm
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		holder.add_child(mi)

		var lbl := Label3D.new()
		lbl.text = str(bd["title"])
		lbl.position = Vector3(0.0, 0.0, 0.05)
		lbl.font_size = 128
		lbl.pixel_size = 0.0115
		lbl.modulate = bd["title_col"]
		lbl.outline_size = 8
		lbl.outline_modulate = Color(0.04, 0.05, 0.07)
		holder.add_child(lbl)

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
		fmi.position = Vector3(13.0, 4.8, 16.0 - float(i) * 4.4)
		fmi.rotation.y = -PI * 0.5
		fmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(fmi)


func _build_start_gantry_and_triggers() -> void:
	var chk_mat := StandardMaterial3D.new()
	chk_mat.albedo_texture = _make_checkered_texture()
	chk_mat.roughness = 0.28
	chk_mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	var sf_strip := MeshInstance3D.new()
	var sq := QuadMesh.new()
	sq.size = Vector2(TRACK_WIDTH - 0.6, 1.8)
	sq.material = chk_mat
	sf_strip.mesh = sq
	sf_strip.position = Vector3(0.0, 0.025, 14.0)
	sf_strip.rotation.x = -PI * 0.5
	sf_strip.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(sf_strip)

	# Нарисованные стартовые позиции P1–P3 позади линии старта
	var grid_mat := StandardMaterial3D.new()
	grid_mat.albedo_color = Color(0.94, 0.96, 0.98)
	grid_mat.roughness = 0.42
	for sl in GRID_SLOTS:
		var front_bar := MeshInstance3D.new()
		var fb := BoxMesh.new()
		fb.size = Vector3(1.65, 0.008, 0.14)
		fb.material = grid_mat
		front_bar.mesh = fb
		front_bar.position = sl
		front_bar.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(front_bar)
		for sx in [-0.76, 0.76]:
			var side_bar := MeshInstance3D.new()
			var sb := BoxMesh.new()
			sb.size = Vector3(0.14, 0.008, 1.1)
			sb.material = grid_mat
			side_bar.mesh = sb
			side_bar.position = sl + Vector3(sx, 0.0, 0.55)
			side_bar.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			add_child(side_bar)

	var arch_mat := StandardMaterial3D.new()
	arch_mat.albedo_color = Color(0.09, 0.10, 0.13)
	arch_mat.metallic = 0.72
	arch_mat.roughness = 0.32
	var cyan_mat := StandardMaterial3D.new()
	cyan_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	cyan_mat.albedo_color = Color(0.16, 0.84, 1.0)
	cyan_mat.emission_enabled = true
	cyan_mat.emission = Color(0.14, 0.82, 1.0)
	cyan_mat.emission_energy_multiplier = 2.6

	for sx in [-HALF_W - 0.55, HALF_W + 0.55]:
		var leg := MeshInstance3D.new()
		var lm := BoxMesh.new()
		lm.size = Vector3(0.36, 4.9, 0.36)
		lm.material = arch_mat
		leg.mesh = lm
		leg.position = Vector3(sx, 2.45, 14.0)
		add_child(leg)

	var top_bar := MeshInstance3D.new()
	var tbm := BoxMesh.new()
	tbm.size = Vector3(TRACK_WIDTH + 1.5, 0.78, 0.44)
	tbm.material = arch_mat
	top_bar.mesh = tbm
	top_bar.position = Vector3(0.0, 4.55, 14.0)
	add_child(top_bar)

	var led_strip := MeshInstance3D.new()
	var lsm := BoxMesh.new()
	lsm.size = Vector3(TRACK_WIDTH + 0.8, 0.10, 0.48)
	lsm.material = cyan_mat
	led_strip.mesh = lsm
	led_strip.position = Vector3(0.0, 4.14, 14.0)
	add_child(led_strip)

	var sf_lbl := Label3D.new()
	sf_lbl.text = "START / FINISH"
	sf_lbl.position = Vector3(0.0, 4.58, 14.24)
	sf_lbl.font_size = 68
	sf_lbl.pixel_size = 0.0068
	sf_lbl.modulate = Color(0.96, 0.98, 1.0)
	sf_lbl.outline_size = 4
	add_child(sf_lbl)

	# 5 гоночных стартовых огней (зелёные = заезд открыт!)
	var green_pod := StandardMaterial3D.new()
	green_pod.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	green_pod.albedo_color = Color(0.18, 0.96, 0.42)
	green_pod.emission_enabled = true
	green_pod.emission = Color(0.18, 0.96, 0.42)
	green_pod.emission_energy_multiplier = 3.0
	for i in range(5):
		var pod := MeshInstance3D.new()
		var sm := SphereMesh.new()
		sm.radius = 0.10
		sm.height = 0.20
		sm.material = green_pod
		pod.mesh = sm
		pod.position = Vector3(-1.1 + float(i) * 0.55, 3.85, 14.18)
		pod.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		add_child(pod)

	_create_trigger(Vector3(0.0, 1.2, 14.0), 0.0, true, 0)
	_create_trigger(Vector3(-24.0, 1.2, -30.0), PI * 0.5, false, 0)
	_create_trigger(Vector3(-20.0, 1.2, 8.0), 0.0, false, 1)
	_create_trigger(Vector3(-22.0, 1.2, 34.0), PI * 0.5, false, 2)


func _build_brake_markers() -> void:
	# Щиты дистанции перед первым скоростным поворотом
	var board_mat := StandardMaterial3D.new()
	board_mat.albedo_color = Color(0.84, 0.12, 0.14)
	board_mat.roughness = 0.4
	var post_mat := StandardMaterial3D.new()
	post_mat.albedo_color = Color(0.14, 0.16, 0.19)
	post_mat.metallic = 0.65

	var markers: Array[Dictionary] = [
		{"z": -10.5, "txt": "50"},
		{"z": -17.5, "txt": "25"},
	]
	for mk in markers:
		var zpos: float = float(mk["z"])
		var post := MeshInstance3D.new()
		var pm := BoxMesh.new()
		pm.size = Vector3(0.08, 1.5, 0.08)
		pm.material = post_mat
		post.mesh = pm
		post.position = Vector3(HALF_W + 0.85, 0.75, zpos)
		add_child(post)

		var board := MeshInstance3D.new()
		var bm := BoxMesh.new()
		bm.size = Vector3(0.95, 0.65, 0.08)
		bm.material = board_mat
		board.mesh = bm
		board.position = Vector3(HALF_W + 0.85, 1.48, zpos)
		add_child(board)

		var lbl := Label3D.new()
		lbl.text = str(mk["txt"])
		lbl.position = Vector3(HALF_W + 0.85, 1.48, zpos + 0.055)
		lbl.font_size = 64
		lbl.pixel_size = 0.0065
		lbl.modulate = Color(0.98, 0.99, 1.0)
		lbl.outline_size = 3
		add_child(lbl)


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
		if cur is MeshInstance3D:
			var mi: MeshInstance3D = cur as MeshInstance3D
			if mi.mesh != null:
				found = mi.mesh
				break
		for ch in cur.get_children():
			stack.append(ch)
	inst.free()
	return found


func _add_contact_shadows(transforms: Array[Transform3D], radius: float) -> void:
	if transforms.is_empty():
		return
	var qm := QuadMesh.new()
	qm.size = Vector2(radius * 2.0, radius * 2.0)
	var mat := StandardMaterial3D.new()
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.albedo_texture = _contact_shadow_tex
	qm.material = mat

	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.mesh = qm
	mm.instance_count = transforms.size()
	var flat_basis := Basis(Vector3.RIGHT, -PI * 0.5)
	for i in range(transforms.size()):
		var p: Vector3 = transforms[i].origin
		mm.set_instance_transform(i, Transform3D(flat_basis, Vector3(p.x, 0.015, p.z)))
	var mmi := MultiMeshInstance3D.new()
	mmi.multimesh = mm
	mmi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(mmi)


func _build_props_multimesh() -> void:
	var barrel_mesh: Mesh = _extract_glb_mesh("res://models/barrier_barrel.glb")
	if barrel_mesh != null:
		var barrel_transforms: Array[Transform3D] = []
		for z in range(18, -22, -2):
			barrel_transforms.append(Transform3D(Basis.IDENTITY, Vector3(HALF_W + 1.35, 0.0, float(z))))
		for x in range(-12, -28, -2):
			barrel_transforms.append(Transform3D(Basis.IDENTITY, Vector3(float(x), 0.0, -36.8)))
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
		_add_contact_shadows(barrel_transforms, 0.52)

	var tire_mesh: Mesh = _extract_glb_mesh("res://models/tire_barrier.glb")
	if tire_mesh != null:
		var n: int = sampled_points.size()
		var tire_xforms: Array[Transform3D] = []
		for i in range(0, n, 3):
			var turn: float = sampled_curvatures[i]
			if absf(turn) < 0.16:
				continue
			var outer_side: float = 1.0 if turn > 0.0 else -1.0
			var pos_out: Vector3 = sampled_points[i] + sampled_rights[i] * outer_side * (HALF_W + 1.15)
			tire_xforms.append(Transform3D(Basis(Vector3.UP, float(i) * 0.9), Vector3(pos_out.x, 0.0, pos_out.z)))

			if i % 6 == 0:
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
			_add_contact_shadows(tire_xforms, 0.62)
