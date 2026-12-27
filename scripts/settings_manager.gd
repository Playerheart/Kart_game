extends Node

signal settings_changed

const SAVE_PATH := "user://settings.cfg"

# Режим руления: 0 = Гироскоп, 1 = Горизонтальный слайдер
enum SteerMode { GYRO = 0, SLIDER = 1 }

var steer_mode: int = SteerMode.SLIDER
var steer_sensitivity: float = 1.65
var gyro_invert: bool = false
var sound_enabled: bool = true

# Размер кнопок педалей (множитель 0.6 .. 1.6)
var gas_scale: float = 1.0
var brake_scale: float = 1.0
var slider_scale: float = 1.0

# Нормализованные координаты центров элементов (0..1 от безопасной зоны экрана)
var gas_pos: Vector2 = Vector2(0.89, 0.77)
var brake_pos: Vector2 = Vector2(0.11, 0.77)
var slider_pos: Vector2 = Vector2(0.50, 0.86)


func _ready() -> void:
    load_settings()


func reset_layout() -> void:
    gas_scale = 1.0
    brake_scale = 1.0
    slider_scale = 1.0
    gas_pos = Vector2(0.89, 0.77)
    brake_pos = Vector2(0.11, 0.77)
    slider_pos = Vector2(0.50, 0.86)
    save_settings()
    settings_changed.emit()


func swap_pedals_lr() -> void:
    var gx: float = gas_pos.x
    gas_pos.x = brake_pos.x
    brake_pos.x = gx
    save_settings()
    settings_changed.emit()


func save_settings() -> void:
    var cfg := ConfigFile.new()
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
    cfg.save(SAVE_PATH)


func load_settings() -> void:
    var cfg := ConfigFile.new()
    if cfg.load(SAVE_PATH) != OK:
        return
    steer_mode = int(cfg.get_value("controls", "steer_mode", SteerMode.SLIDER))
    steer_sensitivity = float(cfg.get_value("controls", "steer_sensitivity", 1.65))
    gyro_invert = bool(cfg.get_value("controls", "gyro_invert", false))
    sound_enabled = bool(cfg.get_value("audio", "sound_enabled", true))
    gas_scale = clampf(float(cfg.get_value("layout", "gas_scale", 1.0)), 0.6, 1.6)
    brake_scale = clampf(float(cfg.get_value("layout", "brake_scale", 1.0)), 0.6, 1.6)
    slider_scale = clampf(float(cfg.get_value("layout", "slider_scale", 1.0)), 0.7, 1.4)
    gas_pos = Vector2(
        clampf(float(cfg.get_value("layout", "gas_pos_x", 0.89)), 0.06, 0.94),
        clampf(float(cfg.get_value("layout", "gas_pos_y", 0.77)), 0.16, 0.92)
    )
    brake_pos = Vector2(
        clampf(float(cfg.get_value("layout", "brake_pos_x", 0.11)), 0.06, 0.94),
        clampf(float(cfg.get_value("layout", "brake_pos_y", 0.77)), 0.16, 0.92)
    )
    slider_pos = Vector2(
        clampf(float(cfg.get_value("layout", "slider_pos_x", 0.50)), 0.18, 0.82),
        clampf(float(cfg.get_value("layout", "slider_pos_y", 0.86)), 0.22, 0.92)
    )
