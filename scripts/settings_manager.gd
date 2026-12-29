extends Node

signal settings_changed

const SETTINGS_PATH := "user://settings.cfg"
const SETTINGS_VERSION := 1

const STEER_MODE_TILT := 0
const STEER_MODE_SLIDER := 1
const STEER_MODE_BUTTONS := 2

const DEFAULT_GAS_POS := Vector2(0.89, 0.77)
const DEFAULT_BRAKE_POS := Vector2(0.11, 0.77)
const DEFAULT_SLIDER_POS := Vector2(0.50, 0.86)
const DEFAULT_LAP_COUNT := 5
const MIN_LAP_COUNT := 1
const MAX_LAP_COUNT := 50

var steer_mode: int = STEER_MODE_SLIDER
var steer_sensitivity: float = 1.65
var sound_enabled: bool = true
var hud_scale: float = 1.0
var pedal_scale: float = 1.0
var slider_scale: float = 1.0
var gas_pos: Vector2 = DEFAULT_GAS_POS
var brake_pos: Vector2 = DEFAULT_BRAKE_POS
var slider_pos: Vector2 = DEFAULT_SLIDER_POS
var lap_count: int = DEFAULT_LAP_COUNT


func _ready() -> void:
	load_settings()


func set_lap_count(value: int, save_immediately: bool = true) -> void:
	var clamped: int = clampi(value, MIN_LAP_COUNT, MAX_LAP_COUNT)
	if lap_count == clamped:
		return
	lap_count = clamped
	settings_changed.emit()
	if save_immediately:
		save_settings()


func get_lap_count() -> int:
	return clampi(lap_count, MIN_LAP_COUNT, MAX_LAP_COUNT)


func load_settings() -> void:
	var cfg := ConfigFile.new()
	var err: Error = cfg.load(SETTINGS_PATH)
	if err != OK:
		reset_to_defaults(false)
		return

	var version: int = int(cfg.get_value("meta", "version", SETTINGS_VERSION))
	if version < 1:
		version = SETTINGS_VERSION

	var mode_val: int = int(cfg.get_value("controls", "steer_mode", STEER_MODE_SLIDER))
	if mode_val < STEER_MODE_TILT or mode_val > STEER_MODE_BUTTONS:
		mode_val = STEER_MODE_SLIDER
	steer_mode = mode_val

	var sens_val: float = float(cfg.get_value("controls", "steer_sensitivity", 1.65))
	steer_sensitivity = clampf(sens_val if is_finite(sens_val) else 1.65, 0.4, 3.0)

	sound_enabled = bool(cfg.get_value("audio", "sound_enabled", true))

	var hud_val: float = float(cfg.get_value("hud", "hud_scale", 1.0))
	hud_scale = clampf(hud_val if is_finite(hud_val) else 1.0, 0.75, 1.35)

	var pedal_val: float = float(cfg.get_value("hud", "pedal_scale", 1.0))
	pedal_scale = clampf(pedal_val if is_finite(pedal_val) else 1.0, 0.75, 1.40)

	var slider_val: float = float(cfg.get_value("hud", "slider_scale", 1.0))
	slider_scale = clampf(slider_val if is_finite(slider_val) else 1.0, 0.75, 1.35)

	gas_pos = _sanitize_norm_pos(cfg.get_value("hud", "gas_pos", DEFAULT_GAS_POS), DEFAULT_GAS_POS)
	brake_pos = _sanitize_norm_pos(cfg.get_value("hud", "brake_pos", DEFAULT_BRAKE_POS), DEFAULT_BRAKE_POS)
	slider_pos = _sanitize_norm_pos(cfg.get_value("hud", "slider_pos", DEFAULT_SLIDER_POS), DEFAULT_SLIDER_POS)

	var laps_val: int = int(cfg.get_value("gameplay", "lap_count", DEFAULT_LAP_COUNT))
	lap_count = clampi(laps_val, MIN_LAP_COUNT, MAX_LAP_COUNT)


func save_settings() -> void:
	var cfg := ConfigFile.new()
	cfg.set_value("meta", "version", SETTINGS_VERSION)
	cfg.set_value("controls", "steer_mode", steer_mode)
	cfg.set_value("controls", "steer_sensitivity", steer_sensitivity)
	cfg.set_value("audio", "sound_enabled", sound_enabled)
	cfg.set_value("hud", "hud_scale", hud_scale)
	cfg.set_value("hud", "pedal_scale", pedal_scale)
	cfg.set_value("hud", "slider_scale", slider_scale)
	cfg.set_value("hud", "gas_pos", gas_pos)
	cfg.set_value("hud", "brake_pos", brake_pos)
	cfg.set_value("hud", "slider_pos", slider_pos)
	cfg.set_value("gameplay", "lap_count", get_lap_count())
	cfg.save(SETTINGS_PATH)


func reset_layout_defaults() -> void:
	hud_scale = 1.0
	pedal_scale = 1.0
	slider_scale = 1.0
	gas_pos = DEFAULT_GAS_POS
	brake_pos = DEFAULT_BRAKE_POS
	slider_pos = DEFAULT_SLIDER_POS
	save_settings()
	settings_changed.emit()


func reset_to_defaults(save_after: bool = true) -> void:
	steer_mode = STEER_MODE_SLIDER
	steer_sensitivity = 1.65
	sound_enabled = true
	hud_scale = 1.0
	pedal_scale = 1.0
	slider_scale = 1.0
	gas_pos = DEFAULT_GAS_POS
	brake_pos = DEFAULT_BRAKE_POS
	slider_pos = DEFAULT_SLIDER_POS
	lap_count = DEFAULT_LAP_COUNT
	if save_after:
		save_settings()
	settings_changed.emit()


func _sanitize_norm_pos(value: Variant, fallback: Vector2) -> Vector2:
	if typeof(value) != TYPE_VECTOR2:
		return fallback
	var v: Vector2 = value
	if not is_finite(v.x) or not is_finite(v.y):
		return fallback
	return Vector2(clampf(v.x, 0.05, 0.95), clampf(v.y, 0.15, 0.95))
