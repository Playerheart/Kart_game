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


func _setup_environment() -> void:
    var env := Environment.new()
    env.background_mode = Environment.BG_COLOR
    env.background_color = Color(0.22, 0.24, 0.28)
    env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
    env.ambient_light_color = Color(0.86, 0.89, 0.94)
    env.ambient_light_energy = 1.05
    env.tonemap_mode = Environment.TONE_MAPPER_ACES
    env.tonemap_exposure = 1.05
    env.glow_enabled = true
    env.glow_intensity = 0.35
    env.glow_bloom = 0.12
    env.glow_hdr_threshold = 1.15
    env.fog_enabled = true
    env.fog_light_color = Color(0.32, 0.35, 0.39)
    env.fog_density = 0.008

    var we := WorldEnvironment.new()
    we.name = "WorldEnvironment"
    we.environment = env
    add_child(we)

    # Мягкий верхний направленный свет для бликов на бетонном полу, руле и обтекателе
    var overhead := DirectionalLight3D.new()
    overhead.name = "HallFillLight"
    overhead.rotation = Vector3(deg_to_rad(-72.0), deg_to_rad(18.0), 0.0)
    overhead.light_color = Color(0.97, 0.98, 1.0)
    overhead.light_energy = 0.65
    overhead.shadow_enabled = false
    add_child(overhead)
