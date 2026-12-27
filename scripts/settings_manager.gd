extends Node

signal settings_changed

const SAVE_PATH := "user://settings.cfg"
const SAVE_VERSION: int = 1

# Режим руления: 0 = Гироскоп, 1 = Горизонтальный слайдер
enum SteerMode { GYRO = 0, SLIDER = 1 }

const DEFAULT_STEER_MODE: int = SteerMode.SLIDER
const DEFAULT_STEER_SENSITIVITY: float = 1.65
const DEFAULT_GYRO_INVERT: bool = false
const DEFAULT_SOUND_ENABLED: bool = true
const DEFAULT_GAS_SCALE: float = 1.0
const DEFAULT_BRAKE_SCALE: float = 1.0
const DEFAULT_SLIDER_SCALE: float = 1.0
const DEFAULT_GAS_POS := Vector2(0.89, 0.77)
const DEFAULT_BRAKE_POS := Vector2(0.11, 0.77)
const DEFAULT_SLIDER_POS := Vector2(0.50, 0.86)

const MIN_STEER_SENS: float = 0.6
const MAX_STEER_SENS: float = 3.0
const MIN_PEDAL_SCALE: float = 0.6
const MAX_PEDAL_SCALE: float = 1.6
const MIN_SLIDER_SCALE: float = 0.7
const MAX_SLIDER_SCALE: float = 1.4

# Защитные нормализованные границы (совпадают с минимальным масштабом кнопок в HUD)
const MIN_PAD_X: float = 0.04
const MAX_PAD_X: float = 0.96
const MIN_PAD_Y: float = 0.12
const MAX_PAD_Y: float = 0.94
const MIN_SLIDER_X: float = 0.08
const MAX_SLIDER_X: float = 0.92
const MIN_SLIDER_Y: float = 0.12
const MAX_SLIDER_Y: float = 0.96

var steer_mode: int = DEFAULT_STEER_MODE
var steer_sensitivity: float = DEFAULT_STEER_SENSITIVITY
var gyro_invert: bool = DEFAULT_GYRO_INVERT
var sound_enabled: bool = DEFAULT_SOUND_ENABLED

# Размер кнопок педалей (множитель 0.6 .. 1.6; слайдера 0.7 .. 1.4)
var gas_scale: float = DEFAULT_GAS_SCALE
var brake_scale: float = DEFAULT_BRAKE_SCALE
var slider_scale: float = DEFAULT_SLIDER_SCALE

# Нормализованные координаты центров элементов (0..1 от безопасной зоны экрана)
var gas_pos: Vector2 = DEFAULT_GAS_POS
var brake_pos: Vector2 = DEFAULT_BRAKE_POS
var slider_pos: Vector2 = DEFAULT_SLIDER_POS


func _ready() -> void:
	load_settings()


func reset_layout() -> void:
	gas_scale = DEFAULT_GAS_SCALE
	brake_scale = DEFAULT_BRAKE_SCALE
	slider_scale = DEFAULT_SLIDER_SCALE
	gas_pos = DEFAULT_GAS_POS
	brake_pos = DEFAULT_BRAKE_POS
	slider_pos = DEFAULT_SLIDER_POS
	save_settings()
	settings_changed.emit()


func swap_pedals_lr() -> void:
	var gx: float = gas_pos.x
	gas_pos.x = brake_pos.x
	brake_pos.x = gx
	_clamp_all()
	save_settings()
	settings_changed.emit()


func save_settings() -> Error:
	_clamp_all()
	var cfg := ConfigFile.new()
	cfg.set_value("meta", "version", SAVE_VERSION)
	cfg.set_value("controls", "steer_mode", steer_mode)
	cfg.set_value("controls", "steer_sensitivity", steer_sensitivity)
	cfg.set_value("controls", "gyro_invert", gyro_invert)
	cfg.set_value("audio", "sound_enabled", sound_enabled)
	cfg.set_value("layout", "gas_scale", gas_scale)
	cfg.set_value("layout", "brake_scale", brake_scale)
	cfg.set_value("layout", "slider_scale", slider_scale)
	cfg.set_value("layout", "gas_pos_x", gas_pos.x)
	cfg.set_value("layout", "gas_pos_y", gas_pos.y)
	cfg.set_value("layout", "brake_pos_x", brake_pos.x)
	cfg.set_value("layout", "brake_pos_y", brake_pos.y)
	cfg.set_value("layout", "slider_pos_x", slider_pos.x)
	cfg.set_value("layout", "slider_pos_y", slider_pos.y)
	var err: Error = cfg.save(SAVE_PATH)
	if err != OK:
		push_warning("SettingsManager: не удалось сохранить %s (код %d)" % [SAVE_PATH, err])
	return err


func load_settings() -> void:
	var cfg := ConfigFile.new()
	if cfg.load(SAVE_PATH) != OK:
		_clamp_all()
		return
	steer_mode = _get_int(cfg, "controls", "steer_mode", DEFAULT_STEER_MODE)
	steer_sensitivity = _get_float(cfg, "controls", "steer_sensitivity", DEFAULT_STEER_SENSITIVITY)
	gyro_invert = _get_bool(cfg, "controls", "gyro_invert", DEFAULT_GYRO_INVERT)
	sound_enabled = _get_bool(cfg, "audio", "sound_enabled", DEFAULT_SOUND_ENABLED)
	gas_scale = _get_float(cfg, "layout", "gas_scale", DEFAULT_GAS_SCALE)
	brake_scale = _get_float(cfg, "layout", "brake_scale", DEFAULT_BRAKE_SCALE)
	slider_scale = _get_float(cfg, "layout", "slider_scale", DEFAULT_SLIDER_SCALE)
	gas_pos = Vector2(
		_get_float(cfg, "layout", "gas_pos_x", DEFAULT_GAS_POS.x),
		_get_float(cfg, "layout", "gas_pos_y", DEFAULT_GAS_POS.y)
	)
	brake_pos = Vector2(
		_get_float(cfg, "layout", "brake_pos_x", DEFAULT_BRAKE_POS.x),
		_get_float(cfg, "layout", "brake_pos_y", DEFAULT_BRAKE_POS.y)
	)
	slider_pos = Vector2(
		_get_float(cfg, "layout", "slider_pos_x", DEFAULT_SLIDER_POS.x),
		_get_float(cfg, "layout", "slider_pos_y", DEFAULT_SLIDER_POS.y)
	)
	_clamp_all()


func _clamp_all() -> void:
	if steer_mode != SteerMode.GYRO and steer_mode != SteerMode.SLIDER:
		steer_mode = DEFAULT_STEER_MODE
	steer_sensitivity = _sanitize_float(steer_sensitivity, DEFAULT_STEER_SENSITIVITY, MIN_STEER_SENS, MAX_STEER_SENS)
	gas_scale = _sanitize_float(gas_scale, DEFAULT_GAS_SCALE, MIN_PEDAL_SCALE, MAX_PEDAL_SCALE)
	brake_scale = _sanitize_float(brake_scale, DEFAULT_BRAKE_SCALE, MIN_PEDAL_SCALE, MAX_PEDAL_SCALE)
	slider_scale = _sanitize_float(slider_scale, DEFAULT_SLIDER_SCALE, MIN_SLIDER_SCALE, MAX_SLIDER_SCALE)
	gas_pos = Vector2(
		_sanitize_float(gas_pos.x, DEFAULT_GAS_POS.x, MIN_PAD_X, MAX_PAD_X),
		_sanitize_float(gas_pos.y, DEFAULT_GAS_POS.y, MIN_PAD_Y, MAX_PAD_Y)
	)
	brake_pos = Vector2(
		_sanitize_float(brake_pos.x, DEFAULT_BRAKE_POS.x, MIN_PAD_X, MAX_PAD_X),
		_sanitize_float(brake_pos.y, DEFAULT_BRAKE_POS.y, MIN_PAD_Y, MAX_PAD_Y)
	)
	slider_pos = Vector2(
		_sanitize_float(slider_pos.x, DEFAULT_SLIDER_POS.x, MIN_SLIDER_X, MAX_SLIDER_X),
		_sanitize_float(slider_pos.y, DEFAULT_SLIDER_POS.y, MIN_SLIDER_Y, MAX_SLIDER_Y)
	)


func _sanitize_float(val: float, fallback: float, min_v: float, max_v: float) -> float:
	if not is_finite(val):
		return fallback
	return clampf(val, min_v, max_v)


func _get_bool(cfg: ConfigFile, section: String, key: String, fallback: bool) -> bool:
	var val: Variant = cfg.get_value(section, key, fallback)
	return val if typeof(val) == TYPE_BOOL else fallback


func _get_int(cfg: ConfigFile, section: String, key: String, fallback: int) -> int:
	var val: Variant = cfg.get_value(section, key, fallback)
	var t: int = typeof(val)
	if t == TYPE_INT:
		return int(val)
	if t == TYPE_FLOAT:
		var f: float = float(val)
		if is_finite(f):
			return roundi(f)
	return fallback


func _get_float(cfg: ConfigFile, section: String, key: String, fallback: float) -> float:
	var val: Variant = cfg.get_value(section, key, fallback)
	var t: int = typeof(val)
	if t == TYPE_FLOAT or t == TYPE_INT:
		var f: float = float(val)
		if is_finite(f):
			return f
	return fallback
