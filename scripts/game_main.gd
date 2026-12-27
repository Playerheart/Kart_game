extends Node3D
const TrackBuilderScript := preload("res://scripts/track_builder.gd")
const KartControllerScript := preload("res://scripts/kart_controller.gd")
const POVCameraScript := preload("res://scripts/pov_camera.gd")
const EngineAudioScript := preload("res://scripts/engine_audio.gd")
const LapTimerScript := preload("res://scripts/lap_timer.gd")
const HUDControlsScript := preload("res://scripts/hud_controls.gd")
func _ready() -> void:
_setup_environment()
# 1. Таймер кругов
var lap_timer := LapTimerScript.new()
lap_timer.name = "LapTimer"
lap_timer.total_checkpoints = 3
lap_timer.total_laps = 5
add_child(lap_timer)
# 2. Замкнутая крытая трасса, свет, колонны, баннеры, бочки и покрышки
var track := TrackBuilderScript.new()
track.name = "IndoorTrack"
add_child(track)
track.build_track(lap_timer)
# 3. Карт игрока (старт прямо перед воротами Старт/Финиш, взгляд в -Z)
var kart := KartControllerScript.new()
kart.name = "PlayerKart"
kart.lap_timer = lap_timer
kart.position = Vector3(0.0, 0.06, 20.0)
add_child(kart)
# 4. POV-камера (широкоугольная экшн-камера на уровне шлема)
var cam := POVCameraScript.new()
cam.name = "POVCamera"
cam.kart = kart
cam.position = Vector3(0.0, 0.84, 0.14)
cam.rotation = Vector3(deg_to_rad(-11.0), 0.0, 0.0)
cam.current = true
kart.add_child(cam)
# 5. Процедурный звук двигателя, заноса и ударов о барьеры
var audio := EngineAudioScript.new()
audio.name = "EngineAudio"
audio.kart = kart
add_child(audio)
# 6. Полупрозрачный HUD + настройки + перетаскивание кнопок (RR3-стиль)
var hud := HUDControlsScript.new()
hud.name = "HUD"
hud.kart = kart
hud.lap_timer = lap_timer
add_child(hud)
