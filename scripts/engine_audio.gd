extends Node

# Лёгкий процедурный звук карта (Godot 4.3):
# - 4-тактный мотор по оборотам и газу
# - Двухслойный удар при столкновении (если у карта есть сигнал wall_hit)
# - Безопасное затухание и очистка состояния при паузе/сворачивании

var kart: CharacterBody3D:
	set(value):
		_disconnect_kart_signals()
		kart = value
		_connect_kart_signals()

var _player: AudioStreamPlayer
var _playback: AudioStreamGeneratorPlayback
var _mix_rate: float = 24000.0
var _phase: float = 0.0
var _impact_phase: float = 0.0
var _impact_env: float = 0.0
var _impact_scrape_env: float = 0.0

var _smooth_rpm: float = 0.15
var _smooth_thr: float = 0.0
var _master_gain: float = 1.0
var _app_paused: bool = false
var _buffers_cleared: bool = true

var _lp1: float = 0.0
var _lp2: float = 0.0
var _noise_lp: float = 0.0
var _rng := RandomNumberGenerator.new()


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	_rng.seed = 77

	_player = AudioStreamPlayer.new()
	var gen := AudioStreamGenerator.new()
	gen.mix_rate = _mix_rate
	gen.buffer_length = 0.075
	_player.stream = gen
	_player.volume_db = -7.0
	add_child(_player)
	_player.play()
	_playback = _player.get_stream_playback() as AudioStreamGeneratorPlayback

	_connect_kart_signals()


func _connect_kart_signals() -> void:
	if kart != null and is_instance_valid(kart):
		if kart.has_signal("wall_hit") and not kart.is_connected("wall_hit", _on_wall_hit):
			kart.connect("wall_hit", _on_wall_hit)
		if kart.has_signal("kart_hit") and not kart.is_connected("kart_hit", _on_wall_hit):
			kart.connect("kart_hit", _on_wall_hit)


func _disconnect_kart_signals() -> void:
	if kart != null and is_instance_valid(kart):
		if kart.has_signal("wall_hit") and kart.is_connected("wall_hit", _on_wall_hit):
			kart.disconnect("wall_hit", _on_wall_hit)
		if kart.has_signal("kart_hit") and kart.is_connected("kart_hit", _on_wall_hit):
			kart.disconnect("kart_hit", _on_wall_hit)


func _notification(what: int) -> void:
	if what == NOTIFICATION_APPLICATION_PAUSED or what == NOTIFICATION_APPLICATION_FOCUS_OUT:
		_app_paused = true
	elif what == NOTIFICATION_APPLICATION_RESUMED or what == NOTIFICATION_APPLICATION_FOCUS_IN:
		_app_paused = false
		if _player != null and not _player.playing:
			_player.play()
			_playback = _player.get_stream_playback() as AudioStreamGeneratorPlayback


func _on_wall_hit(intensity: float) -> void:
	if not is_finite(intensity):
		return
	var clamped: float = clampf(intensity, 0.14, 1.0)
	if _impact_env < 0.02:
		_impact_phase = 0.0
	_impact_env = maxf(_impact_env, clamped)
	_impact_scrape_env = maxf(_impact_scrape_env, clamped * 0.72)


func _clear_dsp_state() -> void:
	_lp1 = 0.0
	_lp2 = 0.0
	_noise_lp = 0.0
	_impact_env = 0.0
	_impact_scrape_env = 0.0
	_buffers_cleared = true


func _process(delta: float) -> void:
	if _player == null:
		return
	if not _player.playing and not _app_paused:
		_player.play()
		_playback = _player.get_stream_playback() as AudioStreamGeneratorPlayback
	if _playback == null and _player.playing:
		_playback = _player.get_stream_playback() as AudioStreamGeneratorPlayback
	if _playback == null or kart == null or not is_instance_valid(kart):
		return

	var frames: int = _playback.get_frames_available()
	if frames <= 0:
		return

	var sm := get_node_or_null("/root/SettingsManager")
	var paused_v: Variant = kart.get("controls_paused")
	var is_paused: bool = _app_paused or get_tree().paused or (typeof(paused_v) == TYPE_BOOL and bool(paused_v))
	var sound_on: bool = true
	if sm != null:
		var se_v: Variant = sm.get("sound_enabled")
		if typeof(se_v) == TYPE_BOOL:
			sound_on = bool(se_v)
	var enabled: bool = sound_on and not is_paused

	if not enabled and _master_gain <= 0.0005:
		_master_gain = 0.0
		if not _buffers_cleared:
			_clear_dsp_state()
		for _i in range(frames):
			_playback.push_frame(Vector2.ZERO)
		return

	_buffers_cleared = false

	var rpm_v: Variant = kart.get("current_rpm_ratio")
	var target_rpm: float = _smooth_rpm
	if typeof(rpm_v) == TYPE_FLOAT or typeof(rpm_v) == TYPE_INT:
		target_rpm = clampf(float(rpm_v), 0.0, 1.2)
	if not is_finite(target_rpm):
		target_rpm = 0.15

	var thr_v: Variant = kart.get("throttle_input")
	var target_thr: float = 0.0
	if typeof(thr_v) == TYPE_FLOAT or typeof(thr_v) == TYPE_INT:
		target_thr = clampf(float(thr_v), 0.0, 1.0)
	if not is_finite(target_thr):
		target_thr = 0.0

	var dt: float = clampf(delta, 0.0, 0.1)
	_smooth_rpm = lerpf(_smooth_rpm, target_rpm, clampf(dt * 12.0, 0.0, 1.0))
	_smooth_thr = lerpf(_smooth_thr, target_thr, clampf(dt * 18.0, 0.0, 1.0))

	var freq: float = lerpf(24.0, 82.0, _smooth_rpm) + _smooth_thr * 5.0
	var phase_inc: float = freq / _mix_rate

	var cutoff_hz: float = lerpf(240.0, 1550.0, clampf(_smooth_rpm * 0.72 + _smooth_thr * 0.34, 0.0, 1.0))
	var lp_a: float = 1.0 - exp(-TAU * cutoff_hz / _mix_rate)
	var noise_a: float = 1.0 - exp(-TAU * 920.0 / _mix_rate)

	var impact_decay: float = exp(-1.0 / (_mix_rate * 0.042))
	var scrape_decay: float = exp(-1.0 / (_mix_rate * 0.022))

	var target_master: float = 1.0 if enabled else 0.0
	var master_step: float = 1.0 / (_mix_rate * 0.015)

	var eng_gain: float = lerpf(0.28, 0.60, clampf(_smooth_rpm * 0.55 + _smooth_thr * 0.45, 0.0, 1.0))
	var thr_load: float = lerpf(0.45, 1.0, _smooth_thr)
	var intake_gain: float = lerpf(0.08, 0.20, _smooth_thr)

	for _i in range(frames):
		_master_gain = move_toward(_master_gain, target_master, master_step)

		_phase += phase_inc
		if _phase >= 2.0:
			_phase -= 2.0
		var p: float = _phase * TAU

		var comb: float = (
			sin(p * 0.5) * 0.44 +
			sin(p) * 0.56 +
			sin(p * 1.5 + 0.25) * (0.32 * thr_load) +
			sin(p * 2.0 + 0.40) * 0.40 +
			sin(p * 3.0) * (0.20 * thr_load)
		)

		var rnd: float = _rng.randf_range(-1.0, 1.0)
		_noise_lp += noise_a * (rnd - _noise_lp)

		var raw: float = (comb + _noise_lp * intake_gain) * eng_gain
		raw = raw / (1.0 + absf(raw) * 0.85)

		_lp1 += lp_a * (raw - _lp1)
		_lp2 += lp_a * (_lp1 - _lp2)
		var sample: float = _lp2

		if _impact_env > 0.003:
			var thud_freq: float = lerpf(44.0, 125.0, _impact_env)
			_impact_phase += thud_freq / _mix_rate
			if _impact_phase >= 1.0:
				_impact_phase -= 1.0
			sample += sin(_impact_phase * TAU) * 0.68 * _impact_env
			_impact_env *= impact_decay
		if _impact_scrape_env > 0.003:
			sample += _noise_lp * 0.62 * _impact_scrape_env
			_impact_scrape_env *= scrape_decay

		var out: float = sample * _master_gain
		out = out / (1.0 + absf(out) * 0.22)
		var clamped_out: float = clampf(out, -0.95, 0.95)
		_playback.push_frame(Vector2(clamped_out, clamped_out))

	if not enabled and _master_gain <= 0.0005:
		_master_gain = 0.0
		_clear_dsp_state()

