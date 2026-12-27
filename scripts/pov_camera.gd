extends Camera3D

var kart: CharacterBody3D

@export var base_fov: float = 86.0
@export var max_speed_fov: float = 108.0
@export var fov_smooth: float = 6.5
@export var tilt_multiplier: float = 4.6
@export var pitch_g_multiplier: float = 2.6
@export var shake_intensity: float = 0.011

var _initial_pos: Vector3
var _initial_rot: Vector3
var _time: float = 0.0
var _impact_shake: float = 0.0


func _ready() -> void:
    _initial_pos = position
    _initial_rot = rotation
    fov = base_fov
    near = 0.08
    far = 180.0
    if kart != null and kart.has_signal("wall_hit"):
        kart.wall_hit.connect(_on_wall_hit)


func _on_wall_hit(intensity: float) -> void:
    _impact_shake = maxf(_impact_shake, intensity * 0.055)


func _process(delta: float) -> void:
    if kart == null or bool(kart.get("controls_paused")):
        return

    _time += delta
    _impact_shake = move_toward(_impact_shake, 0.0, delta * 0.18)

    var speed_kmh: float = float(kart.call("get_speed_kmh"))
    var max_kmh: float = maxf(1.0, float(kart.get("max_speed")) * 3.6)
    var speed_ratio: float = clampf(speed_kmh / max_kmh, 0.0, 1.0)
    var rpm_ratio: float = float(kart.get("current_rpm_ratio"))
    var long_g: float = float(kart.get("longitudinal_g"))
    var steer: float = float(kart.get("steer_input"))

    var target_fov: float = lerpf(base_fov, max_speed_fov, speed_ratio)
    fov = lerpf(fov, target_fov, clampf(delta * fov_smooth, 0.0, 1.0))

    var engine_shake: float = shake_intensity * 0.35 * rpm_ratio
    var road_shake: float = shake_intensity * speed_ratio
    var amp: float = engine_shake + road_shake + _impact_shake
    var shake_x: float = sin(_time * 47.0) * amp
    var shake_y: float = cos(_time * 59.0) * amp * 1.25

    var target_pos_x: float = _initial_pos.x + steer * 0.032 * speed_ratio + shake_x
    var target_pos_y: float = _initial_pos.y + shake_y
    position.x = lerpf(position.x, target_pos_x, clampf(delta * 10.0, 0.0, 1.0))
    position.y = lerpf(position.y, target_pos_y, clampf(delta * 16.0, 0.0, 1.0))

    var target_roll: float = deg_to_rad(clampf(-steer * tilt_multiplier * (0.35 + speed_ratio), -7.5, 7.5))
    var target_pitch: float = _initial_rot.x + deg_to_rad(clampf(long_g * pitch_g_multiplier, -4.0, 4.0))
    rotation.z = lerpf(rotation.z, target_roll, clampf(delta * 8.0, 0.0, 1.0))
    rotation.x = lerpf(rotation.x, target_pitch, clampf(delta * 6.0, 0.0, 1.0))
