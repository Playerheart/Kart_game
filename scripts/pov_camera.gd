extends Camera3D

var kart: CharacterBody3D

@export var base_fov: float = 74.0
@export var max_speed_fov: float = 82.0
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
	fov = base_fov
	near = 0.04
	far = 180.0
	if kart != null:
		if kart.has_signal("wall_hit") and not kart.is_connected("wall_hit", _on_wall_hit):
			kart.connect("wall_hit", _on_wall_hit)
		if kart.has_signal("kart_hit") and not kart.is_connected("kart_hit", _on_kart_hit):
			kart.connect("kart_hit", _on_kart_hit)


func _on_wall_hit(intensity: float) -> void:
	var k: float = clampf(intensity, 0.15, 1.0)
	_impact_shake = maxf(_impact_shake, k * 0.036)
	_impact_pitch_kick = clampf(_impact_pitch_kick - k * 2.8, -4.5, 4.5)
	_impact_z_kick = clampf(_impact_z_kick - k * 0.028, -0.042, 0.042)
	_impact_fov_punch = maxf(_impact_fov_punch, k * 2.2)


func _on_kart_hit(intensity: float) -> void:
	var k: float = clampf(intensity, 0.15, 1.0)
	var lat_sign: float = 1.0
	if kart != null:
		var lat_raw: Variant = kart.get("lateral_g")
		var steer_raw: Variant = kart.get("steer_input")
		var lat_val: float = float(lat_raw) if lat_raw != null else 0.0
		var steer_val: float = float(steer_raw) if steer_raw != null else 0.0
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
	if kart == null or bool(kart.get("controls_paused")) or delta <= 0.0:
		return

	_time += delta

	var decay_fast: float = exp(-delta * 10.5)
	var decay_med: float = exp(-delta * 6.8)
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

	var speed_kmh: float = float(kart.call("get_speed_kmh"))
	var max_speed_raw: Variant = kart.get("max_speed")
	var max_kmh: float = maxf(1.0, (float(max_speed_raw) if max_speed_raw != null else 18.8) * 3.6)
	var speed_ratio: float = clampf(speed_kmh / max_kmh, 0.0, 1.0)

	var side_slip: float = float(kart.call("get_side_slip"))
	var slip_ratio: float = clampf(side_slip / 5.5, 0.0, 1.0)

	var rpm_raw: Variant = kart.get("current_rpm_ratio")
	var rpm_ratio: float = float(rpm_raw) if rpm_raw != null else 0.15
	var long_raw: Variant = kart.get("longitudinal_g")
	var long_g: float = float(long_raw) if long_raw != null else 0.0
	var lat_raw: Variant = kart.get("lateral_g")
	var lat_g: float = float(lat_raw) if lat_raw != null else 0.0
	var steer_raw: Variant = kart.get("steer_input")
	var steer: float = float(steer_raw) if steer_raw != null else 0.0

	var smooth_fov: float = 1.0 - exp(-fov_smooth * delta)
	var target_fov: float = lerpf(base_fov, max_speed_fov, speed_ratio * speed_ratio * 0.65 + speed_ratio * 0.35) + _impact_fov_punch
	fov = lerpf(fov, clampf(target_fov, 60.0, 92.0), smooth_fov)

	var engine_buzz: float = shake_intensity * 0.30 * rpm_ratio
	var road_shake: float = shake_intensity * speed_ratio
	var slip_shake: float = slip_shake_intensity * slip_ratio
	var amp: float = engine_buzz + road_shake + slip_shake + _impact_shake

	var shake_x: float = sin(_time * 47.0) * amp * 0.85
	var shake_y: float = cos(_time * 59.0) * amp * 1.15
	var shake_z: float = sin(_time * 37.0) * (slip_shake * 0.40 + _impact_shake * 0.50)

	var smooth_pos: float = 1.0 - exp(-12.0 * delta)
	var smooth_pos_y: float = 1.0 - exp(-18.0 * delta)
	var target_pos_x: float = _initial_pos.x + steer * 0.024 * speed_ratio - clampf(lat_g * 0.010, -0.020, 0.020) + _impact_x_kick + shake_x
	var target_pos_y: float = _initial_pos.y + shake_y
	var target_pos_z: float = _initial_pos.z + clampf(-long_g * 0.016, -0.024, 0.024) + _impact_z_kick + shake_z
	position.x = lerpf(position.x, target_pos_x, smooth_pos)
	position.y = lerpf(position.y, target_pos_y, smooth_pos_y)
	position.z = lerpf(position.z, target_pos_z, smooth_pos)

	var base_roll_deg: float = clampf(-steer * tilt_multiplier * (0.35 + speed_ratio * 0.65), -max_roll_deg, max_roll_deg)
	var base_pitch_deg: float = clampf(long_g * pitch_g_multiplier, -max_pitch_delta_deg, max_pitch_delta_deg)
	var target_roll_deg: float = base_roll_deg + _impact_roll_kick
	var target_pitch_deg: float = base_pitch_deg + _impact_pitch_kick
	var target_yaw_deg: float = clampf(-steer * look_ahead_yaw_deg * (0.30 + speed_ratio * 0.70), -6.5, 6.5)

	var smooth_rot: float = 1.0 - exp(-8.5 * delta)
	var smooth_pitch: float = 1.0 - exp(-7.5 * delta)
	rotation.z = lerpf(rotation.z, _initial_rot.z + deg_to_rad(target_roll_deg), smooth_rot)
	rotation.x = lerpf(rotation.x, _initial_rot.x + deg_to_rad(target_pitch_deg), smooth_pitch)
	rotation.y = lerpf(rotation.y, _initial_rot.y + deg_to_rad(target_yaw_deg), smooth_rot)
