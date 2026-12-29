extends Node3D

const TrackBuilderScript: GDScript = preload("res://scripts/track_builder.gd")
const KartControllerScript: GDScript = preload("res://scripts/kart_controller.gd")
const AIKartControllerScript: GDScript = preload("res://scripts/ai_kart_controller.gd")
const POVCameraScript: GDScript = preload("res://scripts/pov_camera.gd")
const EngineAudioScript: GDScript = preload("res://scripts/engine_audio.gd")
const LapTimerScript: GDScript = preload("res://scripts/lap_timer.gd")
const HUDControlsScript: GDScript = preload("res://scripts/hud_controls.gd")

const PLAYER_START_POS := Vector3(0.0, 0.06, 20.0)

const AI_GRID_CONFIGS := [
	{"name": "AI_Kart_1", "driver": "ИИ 1", "pos": Vector3(-1.65, 0.06, 24.4), "pace": 0.92, "tint": Color(0.14, 0.46, 0.92, 1.0)},
	{"name": "AI_Kart_2", "driver": "ИИ 2", "pos": Vector3(1.65, 0.06, 24.4), "pace": 0.96, "tint": Color(0.92, 0.68, 0.12, 1.0)},
	{"name": "AI_Kart_3", "driver": "ИИ 3", "pos": Vector3(0.0, 0.06, 27.2), "pace": 0.99, "tint": Color(0.18, 0.72, 0.44, 1.0)},
]

var _lap_timer: Node
var _track: Node3D
var _kart: CharacterBody3D
var _cam: Camera3D
var _audio: Node
var _hud: CanvasLayer
var _waypoints: PackedVector3Array = PackedVector3Array()
var _ai_karts: Array[CharacterBody3D] = []
var _ai_grid_transforms: Array[Transform3D] = []

var _race_tracking_active: bool = false
var _race_elapsed: float = 0.0
var _ai_stats: Array[Dictionary] = []


func _ready() -> void:
	_setup_environment()

	# 1. Таймер кругов (подключаем обработчик финиша до создания HUD)
	_lap_timer = LapTimerScript.new()
	_lap_timer.name = "LapTimer"
	_lap_timer.set("total_checkpoints", 3)
	_lap_timer.set("total_laps", _get_configured_lap_count())
	if _lap_timer.has_signal("race_finished") and not _lap_timer.is_connected("race_finished", _on_player_race_finished):
		_lap_timer.connect("race_finished", _on_player_race_finished)
	add_child(_lap_timer)

	# 2. Замкнутая крытая трасса с PBR-материалами, рельефом и контактными тенями
	_track = TrackBuilderScript.new()
	_track.name = "IndoorTrack"
	add_child(_track)
	if _track.has_method("build_track"):
		_track.call("build_track", _lap_timer)
	_waypoints = _collect_waypoints()

	# 3. Отражения зала (подгоняем объём по точкам трассы; UPDATE_ONCE запекается при первом рендере)
	var probe_bounds: Dictionary = _compute_hall_probe_bounds()
	var probe := ReflectionProbe.new()
	probe.name = "HallReflectionProbe"
	probe.position = probe_bounds["center"]
	probe.size = probe_bounds["size"]
	probe.box_projection = true
	probe.interior = true
	probe.enable_shadows = false
	probe.intensity = 0.72
	probe.max_distance = 120.0
	probe.ambient_mode = ReflectionProbe.AMBIENT_ENVIRONMENT
	probe.update_mode = ReflectionProbe.UPDATE_ONCE
	add_child(probe)

	# 4. Карт игрока (старт прямо перед воротами Старт/Финиш, взгляд в -Z)
	_kart = KartControllerScript.new()
	_kart.name = "PlayerKart"
	_kart.set("lap_timer", _lap_timer)
	_kart.position = PLAYER_START_POS
	_kart.set("controls_paused", true)
	add_child(_kart)

	# 5. Единственная POV-камера (на уровне шлема, согласована с base_fov = 74°)
	_cam = POVCameraScript.new()
	_cam.name = "POVCamera"
	_cam.set("kart", _kart)
	_cam.position = Vector3(0.0, 0.85, 0.10)
	_cam.rotation = Vector3(deg_to_rad(-14.5), 0.0, 0.0)
	_cam.current = true
	_kart.add_child(_cam)

	# 6. ИИ-соперники на стартовой решётке (на паузе до окончания светофора)
	_setup_ai_karts()
	_reset_ai_stats()

	# 7. Тёплый процедурный звук 4-тактного карта + эхо зала + визг резины
	_audio = EngineAudioScript.new()
	_audio.name = "EngineAudio"
	_audio.set("kart", _kart)
	add_child(_audio)

	# 8. Полупрозрачный HUD + настройки + светофор + финишная таблица
	_hud = HUDControlsScript.new()
	_hud.name = "HUD"
	_hud.set("kart", _kart)
	_hud.set("lap_timer", _lap_timer)
	add_child(_hud)

	if _hud.has_signal("restart_requested") and not _hud.is_connected("restart_requested", _on_restart_requested):
		_hud.connect("restart_requested", _on_restart_requested)
	if _hud.has_signal("pause_toggled") and not _hud.is_connected("pause_toggled", _on_pause_toggled):
		_hud.connect("pause_toggled", _on_pause_toggled)
	if _hud.has_signal("countdown_finished") and not _hud.is_connected("countdown_finished", _on_countdown_finished):
		_hud.connect("countdown_finished", _on_countdown_finished)

	if _lap_timer.has_method("set_paused"):
		_lap_timer.call("set_paused", true)


func _physics_process(delta: float) -> void:
	if not _race_tracking_active or delta <= 0.0 or get_tree().paused:
		return
	if is_instance_valid(_lap_timer):
		var paused_v: Variant = _lap_timer.get("paused")
		var cd_v: Variant = _lap_timer.get("countdown_active")
		if (typeof(paused_v) == TYPE_BOOL and bool(paused_v)) or (typeof(cd_v) == TYPE_BOOL and bool(cd_v)):
			return
	if is_instance_valid(_kart):
		var cp_v: Variant = _kart.get("controls_paused")
		if typeof(cp_v) == TYPE_BOOL and bool(cp_v):
			return

	_race_elapsed += minf(delta, 0.25)
	_update_ai_race_progress()


func _get_configured_lap_count() -> int:
	var sm: Node = get_node_or_null("/root/SettingsManager")
	if sm != null:
		if sm.has_method("get_lap_count"):
			return clampi(int(sm.call("get_lap_count")), 1, 50)
		var v: Variant = sm.get("lap_count")
		if v != null:
			return clampi(int(v), 1, 50)
	if is_instance_valid(_lap_timer):
		var tv: Variant = _lap_timer.get("total_laps")
		if tv != null:
			return clampi(int(tv), 1, 50)
	return 5


func _collect_waypoints() -> PackedVector3Array:
	if _track != null and _track.has_method("get_centerline_points"):
		var raw: Variant = _track.call("get_centerline_points")
		if typeof(raw) == TYPE_PACKED_VECTOR3_ARRAY and (raw as PackedVector3Array).size() >= 4:
			return raw as PackedVector3Array
	var pts := PackedVector3Array()
	var count: int = 36
	for i in range(count):
		var t: float = float(i) / float(count) * TAU
		pts.append(Vector3(sin(t) * 26.0 + sin(t * 2.0) * 4.5, 0.06, cos(t) * 24.0))
	return pts


func _compute_hall_probe_bounds() -> Dictionary:
	if _waypoints.size() < 4:
		return {
			"center": Vector3(-18.0, 2.8, 2.0),
			"size": Vector3(68.0, 8.6, 92.0),
		}
	var min_x: float = PLAYER_START_POS.x
	var max_x: float = PLAYER_START_POS.x
	var min_z: float = PLAYER_START_POS.z
	var max_z: float = PLAYER_START_POS.z
	for pt in _waypoints:
		min_x = minf(min_x, pt.x)
		max_x = maxf(max_x, pt.x)
		min_z = minf(min_z, pt.z)
		max_z = maxf(max_z, pt.z)
	for cfg in AI_GRID_CONFIGS:
		var p: Vector3 = cfg.get("pos", PLAYER_START_POS)
		min_x = minf(min_x, p.x)
		max_x = maxf(max_x, p.x)
		min_z = minf(min_z, p.z)
		max_z = maxf(max_z, p.z)
	var pad_xz: float = 14.0
	var size_x: float = maxf(32.0, (max_x - min_x) + pad_xz * 2.0)
	var size_z: float = maxf(32.0, (max_z - min_z) + pad_xz * 2.0)
	return {
		"center": Vector3((min_x + max_x) * 0.5, 2.8, (min_z + max_z) * 0.5),
		"size": Vector3(size_x, 8.6, size_z),
	}


func _setup_ai_karts() -> void:
	_ai_karts.clear()
	_ai_grid_transforms.clear()
	for cfg in AI_GRID_CONFIGS:
		var ai := CharacterBody3D.new()
		ai.set_script(AIKartControllerScript)
		ai.name = str(cfg.get("name", "AIKart"))
		ai.set("driver_name", str(cfg.get("driver", "ИИ")))
		ai.set("pace_multiplier", float(cfg.get("pace", 0.95)))
		ai.set("body_tint", cfg.get("tint", Color(0.14, 0.46, 0.92, 1.0)))
		ai.set("controls_paused", true)

		var xform := Transform3D.IDENTITY
		xform.origin = cfg.get("pos", Vector3(0.0, 0.06, 25.0))
		ai.transform = xform
		add_child(ai)

		if ai.has_method("set_waypoints"):
			ai.call("set_waypoints", _waypoints, 0)
		if ai.has_method("reset_to_grid"):
			ai.call("reset_to_grid", xform, -1)

		_ai_karts.append(ai)
		_ai_grid_transforms.append(xform)


func _reset_ai_stats() -> void:
	_race_elapsed = 0.0
	_ai_stats.clear()
	var wp_count: int = _waypoints.size()
	for i in range(_ai_karts.size()):
		var ai: CharacterBody3D = _ai_karts[i]
		var drv_name: String = str(AI_GRID_CONFIGS[i].get("driver", "ИИ %d" % (i + 1))) if i < AI_GRID_CONFIGS.size() else ("ИИ %d" % (i + 1))
		var start_idx: int = _find_nearest_wp_index(ai.global_position) if is_instance_valid(ai) else 0
		var start_prog: float = float(start_idx) / float(maxi(1, wp_count))
		_ai_stats.append({
			"name": drv_name,
			"last_wp": start_idx,
			"passed_mid": false,
			"completed_laps": 0,
			"progress": start_prog,
			"lap_start_time": 0.0,
			"best_lap": 0.0,
			"total_time": 0.0,
			"finished": false,
		})


func _find_nearest_wp_index(pos: Vector3) -> int:
	if _waypoints.is_empty():
		return 0
	var best_idx: int = 0
	var best_d2: float = INF
	for i in range(_waypoints.size()):
		var wp: Vector3 = _waypoints[i]
		var dx: float = wp.x - pos.x
		var dz: float = wp.z - pos.z
		var d2: float = dx * dx + dz * dz
		if d2 < best_d2:
			best_d2 = d2
			best_idx = i
	return best_idx


func _update_ai_race_progress() -> void:
	var wp_count: int = _waypoints.size()
	if wp_count < 4:
		return
	var target_laps: int = _get_configured_lap_count()
	if is_instance_valid(_lap_timer) and _lap_timer.has_method("get_total_laps"):
		target_laps = maxi(1, int(_lap_timer.call("get_total_laps")))

	var low_thresh: int = int(floor(float(wp_count) * 0.25))
	var high_thresh: int = int(floor(float(wp_count) * 0.75))
	var mid_low: int = int(floor(float(wp_count) * 0.35))
	var mid_high: int = int(floor(float(wp_count) * 0.65))

	for i in range(_ai_karts.size()):
		if i >= _ai_stats.size():
			break
		var st: Dictionary = _ai_stats[i]
		if bool(st.get("finished", false)):
			continue
		var ai: CharacterBody3D = _ai_karts[i]
		if not is_instance_valid(ai):
			continue

		var cur_wp: int = _find_nearest_wp_index(ai.global_position)
		var last_wp: int = int(st.get("last_wp", 0))
		if cur_wp >= mid_low and cur_wp <= mid_high:
			st["passed_mid"] = true

		if bool(st.get("passed_mid", false)) and last_wp >= high_thresh and cur_wp <= low_thresh:
			var lap_t: float = maxf(0.01, _race_elapsed - float(st.get("lap_start_time", 0.0)))
			st["lap_start_time"] = _race_elapsed
			st["passed_mid"] = false
			var prev_best: float = float(st.get("best_lap", 0.0))
			if prev_best <= 0.0 or lap_t < prev_best:
				st["best_lap"] = lap_t
			var done_laps: int = int(st.get("completed_laps", 0)) + 1
			st["completed_laps"] = done_laps
			if done_laps >= target_laps:
				st["finished"] = true
				st["total_time"] = _race_elapsed

		st["last_wp"] = cur_wp
		st["progress"] = float(cur_wp) / float(wp_count)


func _on_pause_toggled(paused: bool) -> void:
	if is_instance_valid(_lap_timer) and _lap_timer.has_method("set_paused"):
		_lap_timer.call("set_paused", paused)
	for ai in _ai_karts:
		if is_instance_valid(ai):
			ai.set("controls_paused", paused)


func _on_countdown_finished() -> void:
	if is_instance_valid(_lap_timer):
		var target_laps: int = _get_configured_lap_count()
		if _lap_timer.has_method("set_total_laps"):
			_lap_timer.call("set_total_laps", target_laps)
		else:
			_lap_timer.set("total_laps", target_laps)
		if _lap_timer.has_method("set_countdown_active"):
			_lap_timer.call("set_countdown_active", false)
		if _lap_timer.has_method("set_paused"):
			_lap_timer.call("set_paused", false)
		if _lap_timer.has_method("start_race"):
			_lap_timer.call("start_race")
	if is_instance_valid(_kart):
		_kart.set("controls_paused", false)
	for ai in _ai_karts:
		if is_instance_valid(ai):
			ai.set("controls_paused", false)
	_race_tracking_active = true


func _on_player_race_finished(best_lap: float) -> void:
	_race_tracking_active = false
	var target_laps: int = _get_configured_lap_count()
	var player_total: float = _race_elapsed
	var player_best: float = best_lap
	if is_instance_valid(_lap_timer) and _lap_timer.has_method("get_race_summary"):
		var summary: Dictionary = _lap_timer.call("get_race_summary")
		player_total = float(summary.get("total_time", player_total))
		var sb: float = float(summary.get("best_lap", player_best))
		if sb > 0.0:
			player_best = sb
		target_laps = maxi(1, int(summary.get("total_laps", target_laps)))

	var entries: Array[Dictionary] = []
	entries.append({
		"name": "ВЫ",
		"is_player": true,
		"finished": true,
		"completed_laps": target_laps,
		"progress": 1.0,
		"total_time": player_total,
		"best_lap": player_best,
	})

	for st in _ai_stats:
		entries.append({
			"name": str(st.get("name", "ИИ")),
			"is_player": false,
			"finished": bool(st.get("finished", false)),
			"completed_laps": int(st.get("completed_laps", 0)),
			"progress": float(st.get("progress", 0.0)),
			"total_time": float(st.get("total_time", 0.0)) if bool(st.get("finished", false)) else 0.0,
			"best_lap": float(st.get("best_lap", 0.0)),
		})

	entries.sort_custom(func(a: Dictionary, b: Dictionary) -> bool:
		var fa: bool = bool(a.get("finished", false))
		var fb: bool = bool(b.get("finished", false))
		if fa != fb:
			return fa
		if fa and fb:
			return float(a.get("total_time", 999999.0)) < float(b.get("total_time", 999999.0))
		var pa: float = float(a.get("completed_laps", 0)) + float(a.get("progress", 0.0))
		var pb: float = float(b.get("completed_laps", 0)) + float(b.get("progress", 0.0))
		return pa > pb
	)

	var rows: Array[Dictionary] = []
	for i in range(entries.size()):
		var e: Dictionary = entries[i]
		rows.append({
			"pos": i + 1,
			"name": str(e.get("name", "ИИ")),
			"total_time": float(e.get("total_time", 0.0)),
			"best_lap": float(e.get("best_lap", 0.0)),
			"is_player": bool(e.get("is_player", false)),
		})

	if is_instance_valid(_hud) and _hud.has_method("set_race_results"):
		_hud.call("set_race_results", rows)


func _on_restart_requested() -> void:
	_race_tracking_active = false
	if is_instance_valid(_kart):
		if _kart.has_method("reset_to_start"):
			_kart.call("reset_to_start")
		_kart.global_position = PLAYER_START_POS
		_kart.set("controls_paused", true)
	if is_instance_valid(_cam) and _cam.has_method("reset_camera"):
		_cam.call("reset_camera")
	for i in range(_ai_karts.size()):
		var ai: CharacterBody3D = _ai_karts[i]
		if is_instance_valid(ai) and ai.has_method("reset_to_grid"):
			ai.call("reset_to_grid", _ai_grid_transforms[i], -1)
		if is_instance_valid(ai):
			ai.set("controls_paused", true)
	_reset_ai_stats()
	if is_instance_valid(_lap_timer):
		if _lap_timer.has_method("reset_session"):
			_lap_timer.call("reset_session")
		var target_laps: int = _get_configured_lap_count()
		if _lap_timer.has_method("set_total_laps"):
			_lap_timer.call("set_total_laps", target_laps)
		else:
			_lap_timer.set("total_laps", target_laps)
		if _lap_timer.has_method("set_paused"):
			_lap_timer.call("set_paused", true)


func _build_hall_hdr_sky() -> Sky:
	# Процедурная HDR-панорама крытого картинг-холла с яркими потолочными LED-лентами
	var w := 256
	var h := 128
	var img := Image.create_empty(w, h, false, Image.FORMAT_RGBAF)
	for y in range(h):
		var v: float = float(y) / float(h - 1)
		for x in range(w):
			var u: float = float(x) / float(w)
			var col: Color
			if v < 0.36:
				var ceil_fade: float = 1.0 - (v / 0.36)
				var strip: float = absf(sin(u * TAU * 4.0))
				if strip > 0.86 and v > 0.04 and v < 0.33:
					var boost: float = lerpf(3.2, 5.6, ceil_fade)
					col = Color(boost * 0.94, boost * 0.97, boost, 1.0)
				elif strip > 0.78 and v > 0.03 and v < 0.34:
					col = Color(0.68, 0.71, 0.78, 1.0)
				else:
					col = Color(0.11, 0.125, 0.155, 1.0)
			elif v < 0.50:
				var wall_mix: float = (v - 0.36) / 0.14
				var br: float = lerpf(0.42, 0.27, wall_mix)
				col = Color(br, br * 0.99, br * 0.97, 1.0)
			elif v < 0.62:
				col = Color(0.16, 0.17, 0.20, 1.0)
			else:
				col = Color(0.11, 0.115, 0.13, 1.0)
			img.set_pixel(x, y, col)

	var tex := ImageTexture.create_from_image(img)
	var pmat := PanoramaSkyMaterial.new()
	pmat.panorama = tex
	pmat.energy_multiplier = 1.05
	var sky := Sky.new()
	sky.sky_material = pmat
	sky.radiance_size = Sky.RADIANCE_SIZE_256
	return sky


func _setup_environment() -> void:
	var env := Environment.new()
	env.background_mode = Environment.BG_SKY
	env.sky = _build_hall_hdr_sky()
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	env.ambient_light_sky_contribution = 0.68
	env.ambient_light_energy = 0.58
	env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY

	env.tonemap_mode = Environment.TONE_MAPPER_ACES
	env.tonemap_exposure = 1.08
	env.tonemap_white = 2.0

	env.glow_enabled = true
	env.glow_intensity = 0.24
	env.glow_bloom = 0.05
	env.glow_hdr_threshold = 1.45

	env.adjustment_enabled = true
	env.adjustment_brightness = 1.02
	env.adjustment_contrast = 1.08
	env.adjustment_saturation = 1.08

	env.fog_enabled = true
	env.fog_light_color = Color(0.12, 0.14, 0.17)
	env.fog_density = 0.0028

	var we := WorldEnvironment.new()
	we.name = "WorldEnvironment"
	we.environment = env
	add_child(we)

	# Основной направленный свет с мягкими тенями (крыша и стены не отбрасывают тень)
	var overhead := DirectionalLight3D.new()
	overhead.name = "HallKeyLight"
	overhead.rotation = Vector3(deg_to_rad(-62.0), deg_to_rad(28.0), 0.0)
	overhead.light_color = Color(0.99, 0.98, 0.96)
	overhead.light_energy = 1.45
	overhead.shadow_enabled = true
	overhead.shadow_opacity = 0.65
	overhead.shadow_bias = 0.02
	overhead.shadow_normal_bias = 0.75
	overhead.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS
	overhead.directional_shadow_split_1 = 0.14
	overhead.directional_shadow_max_distance = 56.0
	overhead.directional_shadow_blend_splits = true
	add_child(overhead)

	# Мягкий заполняющий свет без теней (спереди-слева-сверху, без блика в экран MyChron)
	var fill := DirectionalLight3D.new()
	fill.name = "HallFillLight"
	fill.rotation = Vector3(deg_to_rad(-42.0), deg_to_rad(-148.0), 0.0)
	fill.light_color = Color(0.84, 0.89, 0.98)
	fill.light_energy = 0.30
	fill.shadow_enabled = false
	add_child(fill)
