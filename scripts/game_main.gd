extends Node3D

const KartControllerScript := preload("res://scripts/kart_controller.gd")
const PovCameraScript := preload("res://scripts/pov_camera.gd")
const TrackBuilderScript := preload("res://scripts/track_builder.gd")
const HudControlsScript := preload("res://scripts/hud_controls.gd")
const LapTimerScript := preload("res://scripts/lap_timer.gd")
const EngineAudioScript := preload("res://scripts/engine_audio.gd")
const AiKartControllerScript := preload("res://scripts/ai_kart_controller.gd")

const AI_CONFIGS := [
	{"name": "AI #1", "offset_x": -1.65, "offset_z": 24.4, "pace": 0.92, "tint": Color(0.14, 0.46, 0.92, 1.0)},
	{"name": "AI #2", "offset_x": 1.65, "offset_z": 24.4, "pace": 0.96, "tint": Color(0.92, 0.68, 0.12, 1.0)},
	{"name": "AI #3", "offset_x": 0.0, "offset_z": 27.2, "pace": 0.99, "tint": Color(0.18, 0.72, 0.44, 1.0)},
]

var _kart: CharacterBody3D
var _camera: Camera3D
var _track: Node3D
var _hud: CanvasLayer
var _lap_timer: Node
var _audio: Node
var _ai_karts: Array[CharacterBody3D] = []
var _ai_grid_transforms: Array[Transform3D] = []
var _waypoints: PackedVector3Array = PackedVector3Array()


func _ready() -> void:
	_setup_environment_and_lighting()
	_setup_track()
	_waypoints = _build_track_waypoints()
	_setup_lap_timer()
	_setup_kart_and_camera()
	_setup_ai_karts()
	_setup_audio()
	_setup_hud()
	_lap_timer.call("start_race")


func _setup_environment_and_lighting() -> void:
	var env := Environment.new()
	env.background_mode = Environment.BG_SKY

	var sky := Sky.new()
	var sky_mat := ProceduralSkyMaterial.new()
	sky_mat.sky_top_color = Color(0.05, 0.08, 0.14, 1.0)
	sky_mat.sky_horizon_color = Color(0.16, 0.21, 0.29, 1.0)
	sky_mat.ground_bottom_color = Color(0.04, 0.04, 0.06, 1.0)
	sky_mat.ground_horizon_color = Color(0.10, 0.12, 0.16, 1.0)
	sky.sky_material = sky_mat
	env.sky = sky

	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	env.ambient_light_sky_contribution = 0.65
	env.ambient_light_energy = 0.72
	env.tonemap_mode = Environment.TONE_MAPPER_ACES
	env.tonemap_exposure = 1.04
	env.glow_enabled = true
	env.glow_intensity = 0.32
	env.glow_bloom = 0.08
	env.glow_hdr_threshold = 1.25
	env.fog_enabled = true
	env.fog_mode = Environment.FOG_MODE_DEPTH
	env.fog_light_color = Color(0.12, 0.15, 0.21, 1.0)
	env.fog_density = 0.0045

	var world_env := WorldEnvironment.new()
	world_env.environment = env
	add_child(world_env)

	var key_light := DirectionalLight3D.new()
	key_light.rotation_degrees = Vector3(-56.0, 28.0, 0.0)
	key_light.light_color = Color(0.98, 0.97, 1.0, 1.0)
	key_light.light_energy = 2.15
	key_light.shadow_enabled = true
	key_light.shadow_bias = 0.03
	key_light.shadow_normal_bias = 1.4
	add_child(key_light)

	var fill_light := DirectionalLight3D.new()
	fill_light.rotation_degrees = Vector3(-42.0, -148.0, 0.0)
	fill_light.light_color = Color(0.72, 0.84, 1.0, 1.0)
	fill_light.light_energy = 0.78
	fill_light.shadow_enabled = false
	add_child(fill_light)

	var refl := ReflectionProbe.new()
	refl.position = Vector3(0.0, 4.5, 0.0)
	refl.size = Vector3(110.0, 14.0, 110.0)
	refl.box_projection = true
	refl.update_mode = ReflectionProbe.UPDATE_ONCE
	add_child(refl)


func _setup_track() -> void:
	_track = Node3D.new()
	_track.set_script(TrackBuilderScript)
	add_child(_track)


func _build_track_waypoints() -> PackedVector3Array:
	var pts := PackedVector3Array()
	if _track != null and _track.has_method("get_centerline_points"):
		var raw: Variant = _track.call("get_centerline_points")
		if raw is PackedVector3Array and (raw as PackedVector3Array).size() >= 4:
			return raw as PackedVector3Array
	# Замкнутый базовый контур под стартовую позицию (0, 0.012, 20)
	var samples: int = 36
	for i in range(samples):
		var t: float = float(i) / float(samples) * TAU
		var x: float = sin(t) * 26.0 + sin(t * 2.0) * 4.5
		var z: float = cos(t) * 24.0
		pts.append(Vector3(x, 0.012, z))
	return pts


func _setup_lap_timer() -> void:
	_lap_timer = Node.new()
	_lap_timer.set_script(LapTimerScript)
	_lap_timer.name = "LapTimer"
	add_child(_lap_timer)


func _setup_kart_and_camera() -> void:
	_kart = CharacterBody3D.new()
	_kart.set_script(KartControllerScript)
	_kart.name = "PlayerKart"
	_kart.global_position = Vector3(0.0, 0.012, 20.0)
	_kart.set("lap_timer", _lap_timer)
	add_child(_kart)

	_camera = Camera3D.new()
	_camera.set_script(PovCameraScript)
	_camera.name = "PovCamera"
	_camera.position = Vector3(0.0, 0.87, 0.14)
	_camera.rotation_degrees = Vector3(-9.0, 0.0, 0.0)
	_camera.set("kart", _kart)
	_kart.add_child(_camera)
	_camera.current = true


func _setup_ai_karts() -> void:
	_ai_karts.clear()
	_ai_grid_transforms.clear()

	for cfg in AI_CONFIGS:
		var ai := CharacterBody3D.new()
		ai.set_script(AiKartControllerScript)
		ai.name = str(cfg.get("name", "AIKart"))
		ai.set("driver_name", str(cfg.get("name", "AIKart")))
		ai.set("pace_multiplier", float(cfg.get("pace", 0.95)))
		ai.set("body_tint", cfg.get("tint", Color(0.14, 0.46, 0.92, 1.0)))

		var xform := Transform3D.IDENTITY
		xform.origin = Vector3(float(cfg.get("offset_x", 0.0)), 0.012, float(cfg.get("offset_z", 24.5)))
		ai.global_transform = xform
		add_child(ai)

		ai.call("set_waypoints", _waypoints, 0)
		ai.call("reset_to_grid", xform, 0)

		_ai_karts.append(ai)
		_ai_grid_transforms.append(xform)


func _setup_audio() -> void:
	_audio = Node.new()
	_audio.set_script(EngineAudioScript)
	_audio.name = "EngineAudio"
	_audio.set("kart", _kart)
	add_child(_audio)


func _setup_hud() -> void:
	_hud = CanvasLayer.new()
	_hud.set_script(HudControlsScript)
	_hud.name = "HudControls"
	_hud.set("kart", _kart)
	_hud.set("lap_timer", _lap_timer)
	add_child(_hud)

	if _hud.has_signal("restart_requested") and not _hud.is_connected("restart_requested", _on_restart_requested):
		_hud.connect("restart_requested", _on_restart_requested)
	if _hud.has_signal("pause_toggled") and not _hud.is_connected("pause_toggled", _on_pause_toggled):
		_hud.connect("pause_toggled", _on_pause_toggled)


func _on_pause_toggled(paused: bool) -> void:
	if _lap_timer != null and _lap_timer.has_method("set_paused"):
		_lap_timer.call("set_paused", paused)
	for ai in _ai_karts:
		if is_instance_valid(ai):
			ai.set("controls_paused", paused)


func _on_restart_requested() -> void:
	if _kart != null and _kart.has_method("reset_to_start"):
		_kart.call("reset_to_start")
		_kart.global_position = Vector3(0.0, 0.012, 20.0)
	if _camera != null and _camera.has_method("reset_camera"):
		_camera.call("reset_camera")
	for i in range(_ai_karts.size()):
		var ai: CharacterBody3D = _ai_karts[i]
		if is_instance_valid(ai) and ai.has_method("reset_to_grid"):
			ai.call("reset_to_grid", _ai_grid_transforms[i], 0)
			ai.set("controls_paused", false)
	if _lap_timer != null:
		if _lap_timer.has_method("reset_session"):
			_lap_timer.call("reset_session")
		if _lap_timer.has_method("start_race"):
			_lap_timer.call("start_race")
