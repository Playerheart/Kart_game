extends Camera3D

var kart: CharacterBody3D

@export var base_fov: float = 64.0
@export var max_speed_fov: float = 71.0
@export var fov_smooth: float = 5.5
@export var tilt_multiplier: float = 3.2
@export var pitch_g_multiplier: float = 2.4
@export var look_ahead_yaw_deg: float = 4.5
@export var shake_intensity: float = 0.008
@export var slip_shake_intensity: float = 0.006
@export var max_roll_deg: float = 4.5
@export var max_pitch_delta_deg: float = 3.8

var _initial_pos: Vector3
var _initial_rot: Vector3
var _connected_kart: Node = null
var _time: float = 0.0
var _impact_shake: float = 0.0
var _impact_pitch_kick: float = 0.0
var _impact_roll_kick: float = 0.0
var _impact_z_kick: float = 0.0
var _impact_x_kick: float = 0.0
var _impact_fov_punch: float = 0.0


func _ready() -> void:
	_initial_pos = position
	_initial_rot = rotation
	fov = clampf(base_fov, 54.0, 84.0)
	near = 0.04
	far = 180.0
	_ensure_kart_signals()


func reset_camera() -> void:
	_impact_shake = 0.0
	_impact_pitch_kick = 0.0
	_impact_roll_kick = 0.0
	_impact_z_kick = 0.0
	_impact_x_kick = 0.0
	_impact_fov_punch = 0.0
	_time = 0.0
	position = _initial_pos
	rotation = _initial_rot
	fov = clampf(base_fov, 54.0, 84.0)


func _ensure_kart_signals() -> void:
	if _connected_kart == kart:
		return
	if is_instance_valid(_connected_kart):
		if _connected_kart.has_signal("wall_hit") and _connected_kart.is_connected("wall_hit", _on_wall_hit):
			_connected_kart.disconnect("wall_hit", _on_wall_hit)
		if _connected_kart.has_signal("kart_hit") and _connected_kart.is_connected("kart_hit", _on_kart_hit):
			_connected_kart.disconnect("kart_hit", _on_kart_hit)
	_connected_kart = kart
	if is_instance_valid(kart):
		if kart.has_signal("wall_hit") and not kart.is_connected("wall_hit", _on_wall_hit):
			kart.connect("wall_hit", _on_wall_hit)
		if kart.has_signal("kart_hit") and not kart.is_connected("kart_hit", _on_kart_hit):
			kart.connect("kart_hit", _on_kart_hit)


func _get_kart_float(prop: String, fallback: float) -> float:
	if not is_instance_valid(kart):
		return fallback
	var val: Variant = kart.get(prop)
	if typeof(val) != TYPE_FLOAT and typeof(val) != TYPE_INT:
		return fallback
	var f: float = float(val)
	return f if is_finite(f) else fallback


func _call_kart_float(method: String, fallback: float) -> float:
	if not is_instance_valid(kart) or not kart.has_method(method):
		return fallback
	var val: Variant = kart.call(method)
	if typeof(val) != TYPE_FLOAT and typeof(val) != TYPE_INT:
		return fallback
	var f: float = float(val)
	return f if is_finite(f) else fallback


func _on_wall_hit(intensity: float) -> void:
	if not is_finite(intensity):
		return
	var k: float = clampf(intensity, 0.15, 1.0)
	_impact_shake = maxf(_impact_shake, k * 0.036)
	_impact_pitch_kick = clampf(_impact_pitch_kick - k * 2.8, -4.5, 4.5)
	_impact_z_kick = clampf(_impact_z_kick - k * 0.028, -0.042, 0.042)
	_impact_fov_punch = maxf(_impact_fov_punch, k * 2.2)


func _on_kart_hit(intensity: float) -> void:
	if not is_finite(intensity):
		return
	var k: float = clampf(intensity, 0.15, 1.0)
	var lat_sign: float = 1.0
	var src: Node = _connected_kart if is_instance_valid(_connected_kart) else kart
	if is_instance_valid(src):
		var lat_v: Variant = src.get("lateral_g")
		var steer_v: Variant = src.get("steer_input")
		var lat_val: float = float(lat_v) if (typeof(lat_v) == TYPE_FLOAT or typeof(lat_v) == TYPE_INT) else 0.0
		var steer_val: float = float(steer_v) if (typeof(steer_v) == TYPE_FLOAT or typeof(steer_v) == TYPE_INT) else 0.0
		if absf(lat_val) > 0.05:
			lat_sign = 1.0 if lat_val >= 0.0 else -1.0
		elif absf(steer_val) > 0.05:
			lat_sign = -1.0 if steer_val >= 0.0 else 1.0
	_impact_shake = maxf(_impact_shake, k * 0.046)
	_impact_roll_kick = clampf(_impact_roll_kick + lat_sign * k * 3.4, -5.0, 5.0)
	_impact_x_kick = clampf(_impact_x_kick - lat_sign * k * 0.026, -0.038, 0.038)
	_impact_pitch_kick = clampf(_impact_pitch_kick - k * 1.4, -4.5, 4.5)
	_impact_fov_punch = maxf(_impact_fov_punch, k * 2.8)


func _process(delta: float) -> void:
	_ensure_kart_signals()
	if not is_instance_valid(kart) or delta <= 0.0 or get_tree().paused:
		return
	var paused_v: Variant = kart.get("controls_paused")
	if typeof(paused_v) == TYPE_BOOL and bool(paused_v):
		return

	var dt: float = minf(delta, 0.1)
	_time += dt
	if _time > 6283.185:
		_time = fmod(_time, 6283.185)

	var decay_fast: float = exp(-dt * 10.5)
	var decay_med: float = exp(-dt * 6.8)
	_impact_shake *= decay_med
	_impact_pitch_kick *= decay_fast
	_impact_roll_kick *= decay_fast
	_impact_z_kick *= decay_fast
	_impact_x_kick *= decay_fast
	_impact_fov_punch *= decay_fast

	if _impact_shake < 0.0002:
		_impact_shake = 0.0
	if absf(_impact_pitch_kick) < 0.01:
		_impact_pitch_kick = 0.0
	if absf(_impact_roll_kick) < 0.01:
		_impact_roll_kick = 0.0
	if absf(_impact_z_kick) < 0.0002:
		_impact_z_kick = 0.0
	if absf(_impact_x_kick) < 0.0002:
		_impact_x_kick = 0.0
	if _impact_fov_punch < 0.01:
		_impact_fov_punch = 0.0

	var speed_kmh: float = _call_kart_float("get_speed_kmh", 0.0)
	var max_kmh: float = maxf(1.0, _get_kart_float("max_speed", 18.8) * 3.6)
	var speed_ratio: float = clampf(speed_kmh / max_kmh, 0.0, 1.0)

	var side_slip: float = _call_kart_float("get_side_slip", 0.0)
	var slip_ratio: float = clampf(side_slip / 5.5, 0.0, 1.0)

	var rpm_ratio: float = clampf(_get_kart_float("current_rpm_ratio", 0.15), 0.0, 1.0)
	var long_g: float = _get_kart_float("longitudinal_g", 0.0)
	var lat_g: float = _get_kart_float("lateral_g", 0.0)
	var steer: float = clampf(_get_kart_float("steer_input", 0.0), -1.0, 1.0)

	var smooth_fov: float = 1.0 - exp(-maxf(0.5, fov_smooth) * dt)
	var target_fov: float = lerpf(base_fov, max_speed_fov, speed_ratio * speed_ratio * 0.65 + speed_ratio * 0.35) + _impact_fov_punch
	fov = lerpf(fov, clampf(target_fov, 54.0, 84.0), smooth_fov)

	var engine_buzz: float = shake_intensity * 0.30 * rpm_ratio
	var road_shake: float = shake_intensity * speed_ratio
	var slip_shake: float = slip_shake_intensity * slip_ratio
	var amp: float = engine_buzz + road_shake + slip_shake + _impact_shake

	var shake_x: float = sin(_time * 47.0) * amp * 0.85
	var shake_y: float = cos(_time * 59.0) * amp * 1.15
	var shake_z: float = sin(_time * 37.0) * (slip_shake * 0.40 + _impact_shake * 0.50)

	var smooth_pos: float = 1.0 - exp(-12.0 * dt)
	var smooth_pos_y: float = 1.0 - exp(-18.0 * dt)
	var target_pos_x: float = _initial_pos.x + steer * 0.024 * speed_ratio - clampf(lat_g * 0.010, -0.020, 0.020) + _impact_x_kick + shake_x
	var target_pos_y: float = _initial_pos.y + shake_y
	var target_pos_z: float = _initial_pos.z + clampf(-long_g * 0.016, -0.024, 0.024) + _impact_z_kick + shake_z
	position.x = lerpf(position.x, target_pos_x, smooth_pos)
	position.y = lerpf(position.y, target_pos_y, smooth_pos_y)
	position.z = lerpf(position.z, target_pos_z, smooth_pos)

	var roll_lim: float = absf(max_roll_deg)
	var pitch_lim: float = absf(max_pitch_delta_deg)
	var base_roll_deg: float = clampf(-steer * tilt_multiplier * (0.35 + speed_ratio * 0.65), -roll_lim, roll_lim)
	var base_pitch_deg: float = clampf(long_g * pitch_g_multiplier, -pitch_lim, pitch_lim)
	var target_roll_deg: float = base_roll_deg + _impact_roll_kick
	var target_pitch_deg: float = base_pitch_deg + _impact_pitch_kick
	var target_yaw_deg: float = clampf(-steer * look_ahead_yaw_deg * (0.30 + speed_ratio * 0.70), -6.5, 6.5)

	var smooth_rot: float = 1.0 - exp(-8.5 * dt)
	var smooth_pitch: float = 1.0 - exp(-7.5 * dt)
	rotation.z = lerpf(rotation.z, _initial_rot.z + deg_to_rad(target_roll_deg), smooth_rot)
	rotation.x = lerpf(rotation.x, _initial_rot.x + deg_to_rad(target_pitch_deg), smooth_pitch)
	rotation.y = lerpf(rotation.y, _initial_rot.y + deg_to_rad(target_yaw_deg), smooth_rot)

