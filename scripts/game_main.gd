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

	# 2. Замкнутая крытая трасса с PBR-материалами, рельефом и контактными тенями
	var track := TrackBuilderScript.new()
	track.name = "IndoorTrack"
	add_child(track)
	track.build_track(lap_timer)

	# 3. Запечённые отражения зала (ставится ДО карта, чтобы карт не отражал сам себя)
	var probe := ReflectionProbe.new()
	probe.name = "HallReflectionProbe"
	probe.position = Vector3(-18.0, 2.8, 2.0)
	probe.size = Vector3(68.0, 8.6, 92.0)
	probe.box_projection = true
	probe.interior = true
	probe.enable_shadows = false
	probe.intensity = 1.35
	probe.max_distance = 120.0
	probe.ambient_mode = ReflectionProbe.AMBIENT_ENVIRONMENT
	probe.update_mode = ReflectionProbe.UPDATE_ONCE
	add_child(probe)

	# 4. Карт игрока (старт прямо перед воротами Старт/Финиш, взгляд в -Z)
	var kart := KartControllerScript.new()
	kart.name = "PlayerKart"
	kart.lap_timer = lap_timer
	kart.position = Vector3(0.0, 0.06, 20.0)
	add_child(kart)

	# 5. Единственная POV-камера (на уровне шлема, согласована с base_fov = 74°)
	var cam := POVCameraScript.new()
	cam.name = "POVCamera"
	cam.kart = kart
	cam.position = Vector3(0.0, 0.88, 0.22)
	cam.rotation = Vector3(deg_to_rad(-16.5), 0.0, 0.0)
	cam.current = true
	kart.add_child(cam)

	# 6. Тёплый процедурный звук 4-тактного карта + эхо зала + визг резины
	var audio := EngineAudioScript.new()
	audio.name = "EngineAudio"
	audio.kart = kart
	add_child(audio)

	# 7. Полупрозрачный HUD + настройки + перетаскивание кнопок
	var hud := HUDControlsScript.new()
	hud.name = "HUD"
	hud.kart = kart
	hud.lap_timer = lap_timer
	add_child(hud)


func _build_hall_hdr_sky() -> Sky:
	# Процедурная HDR-панорама крытого картинг-холла с яркими потолочными LED-лентами
	var w := 256
	var h := 128
	var img := Image.create(w, h, false, Image.FORMAT_RGBAF)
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
				var br: float = lerpf(0.38, 0.24, wall_mix)
				col = Color(br, br * 0.99, br * 0.97, 1.0)
			elif v < 0.62:
				col = Color(0.14, 0.15, 0.18, 1.0)
			else:
				col = Color(0.08, 0.085, 0.10, 1.0)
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
	env.ambient_light_sky_contribution = 0.80
	env.ambient_light_energy = 0.68
	env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY

	env.tonemap_mode = Environment.TONE_MAPPER_ACES
	env.tonemap_exposure = 1.18
	env.tonemap_white = 1.45

	env.glow_enabled = true
	env.glow_intensity = 0.36
	env.glow_bloom = 0.10
	env.glow_hdr_threshold = 1.25

	env.fog_enabled = true
	env.fog_light_color = Color(0.16, 0.175, 0.20)
	env.fog_density = 0.0046

	var we := WorldEnvironment.new()
	we.name = "WorldEnvironment"
	we.environment = env
	add_child(we)

	# Основной направленный свет с мягкими тенями (крыша и стены не отбрасывают тень)
	var overhead := DirectionalLight3D.new()
	overhead.name = "HallKeyLight"
	overhead.rotation = Vector3(deg_to_rad(-62.0), deg_to_rad(28.0), 0.0)
	overhead.light_color = Color(0.98, 0.97, 0.95)
	overhead.light_energy = 1.32
	overhead.shadow_enabled = true
	overhead.shadow_opacity = 0.50
	overhead.shadow_bias = 0.04
	overhead.shadow_normal_bias = 1.2
	overhead.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS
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
