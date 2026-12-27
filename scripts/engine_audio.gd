extends Node

# Тёплый процедурный звук 4-тактного карта (Sodi RT10 / Honda GX270):
# - Полный 720° цикл с 0.5× вспышкой и полупорядковыми гармониками (1.5×, 2.5×)
# - 2-полюсный фильтр глушителя + цикл-вариация + редкие прострелы на сбросе газа
# - Полосовой SVF-визг сликов с модуляцией срыва + двухслойный удар о Tecpro
# - Стерео-эхо закрытого зала с поглощением ВЧ + плавное затухание на паузе

var kart: CharacterBody3D

var _player: AudioStreamPlayer
var _playback: AudioStreamGeneratorPlayback
var _mix_rate: float = 32000.0
var _phase: float = 0.0
var _cycle_gain: float = 1.0
var _screech_lfo_phase: float = 0.0
var _impact_phase: float = 0.0
var _impact_env: float = 0.0
var _impact_scrape_env: float = 0.0

var _smooth_rpm: float = 0.15
var _smooth_thr: float = 0.0
var _smooth_slip: float = 0.0
var _master_gain: float = 1.0
var _app_paused: bool = false
var _buffers_cleared: bool = true

var _lp1: float = 0.0
var _lp2: float = 0.0
var _noise_lp: float = 0.0
var _screech_lp: float = 0.0
var _screech_bp: float = 0.0
var _burble_env: float = 0.0

var _echo_buf_l := PackedFloat32Array()
var _echo_buf_r := PackedFloat32Array()
var _echo_len_l: int = 2816
var _echo_len_r: int = 3296
var _echo_idx_l: int = 0
var _echo_idx_r: int = 0
var _echo_lp_l: float = 0.0
var _echo_lp_r: float = 0.0

var _rng := RandomNumberGenerator.new()


func _ready() -> void:
	process_mode = Node.PROCESS_MODE_ALWAYS
	_rng.seed = 77

	_echo_len_l = maxi(1, roundi(_mix_rate * 0.088))
	_echo_len_r = maxi(1, roundi(_mix_rate * 0.103))
	_echo_buf_l.resize(_echo_len_l)
	_echo_buf_l.fill(0.0)
	_echo_buf_r.resize(_echo_len_r)
	_echo_buf_r.fill(0.0)

	_player = AudioStreamPlayer.new()
	var gen := AudioStreamGenerator.new()
	gen.mix_rate = _mix_rate
	gen.buffer_length = 0.075
	_player.stream = gen
	_player.volume_db = -7.0
	add_child(_player)
	_player.play()
	_playback = _player.get_stream_playback() as AudioStreamGeneratorPlayback

	if kart != null and kart.has_signal("wall_hit"):
		if not kart.wall_hit.is_connected(_on_wall_hit):
			kart.wall_hit.connect(_on_wall_hit)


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
	_screech_lp = 0.0
	_screech_bp = 0.0
	_burble_env = 0.0
	_impact_env = 0.0
	_impact_scrape_env = 0.0
	_echo_lp_l = 0.0
	_echo_lp_r = 0.0
	_echo_buf_l.fill(0.0)
	_echo_buf_r.fill(0.0)
	_echo_idx_l = 0
	_echo_idx_r = 0
	_buffers_cleared = true


func _process(delta: float) -> void:
	if _player != null and not _player.playing and not _app_paused:
		_player.play()
		_playback = _player.get_stream_playback() as AudioStreamGeneratorPlayback
	if _playback == null and _player != null and _player.playing:
		_playback = _player.get_stream_playback() as AudioStreamGeneratorPlayback
	if _playback == null or kart == null:
		return

	var frames: int = _playback.get_frames_available()
	if frames <= 0:
		return

	var sm = get_node_or_null("/root/SettingsManager")
	var paused_v: Variant = kart.get("controls_paused")
	var is_paused: bool = _app_paused or get_tree().paused or (paused_v != null and bool(paused_v))
	var enabled: bool = (sm == null or bool(sm.sound_enabled)) and not is_paused

	if not enabled and _master_gain <= 0.0005:
		_master_gain = 0.0
		if not _buffers_cleared:
			_clear_dsp_state()
		for _i in range(frames):
			_playback.push_frame(Vector2.ZERO)
		return

	_buffers_cleared = false

	var rpm_v: Variant = kart.get("current_rpm_ratio")
	var target_rpm: float = clampf(float(rpm_v), 0.0, 1.2) if rpm_v != null else _smooth_rpm
	if not is_finite(target_rpm):
		target_rpm = 0.15

	var thr_v: Variant = kart.get("throttle_input")
	var target_thr: float = clampf(float(thr_v), 0.0, 1.0) if thr_v != null else 0.0
	if not is_finite(target_thr):
		target_thr = 0.0

	var target_slip: float = 0.0
	if kart.has_method("get_side_slip"):
		var slip_v: Variant = kart.call("get_side_slip")
		if slip_v != null:
			var sf: float = float(slip_v)
			if is_finite(sf):
				target_slip = maxf(0.0, sf)

	var dt: float = clampf(delta, 0.0, 0.1)
	_smooth_rpm = lerpf(_smooth_rpm, target_rpm, clampf(dt * 12.0, 0.0, 1.0))
	_smooth_thr = lerpf(_smooth_thr, target_thr, clampf(dt * 18.0, 0.0, 1.0))
	_smooth_slip = lerpf(_smooth_slip, target_slip, clampf(dt * 14.0, 0.0, 1.0))

	# Частота вращения коленвала (0.5× = вспышки 4-тактного одноцилиндрового мотора)
	var freq: float = lerpf(24.0, 82.0, _smooth_rpm) + _smooth_thr * 5.0
	var phase_inc: float = freq / _mix_rate

	var cutoff_hz: float = lerpf(240.0, 1650.0, clampf(_smooth_rpm * 0.72 + _smooth_thr * 0.34, 0.0, 1.0))
	var lp_a: float = 1.0 - exp(-TAU * cutoff_hz / _mix_rate)
	var noise_a: float = 1.0 - exp(-TAU * 980.0 / _mix_rate)
	var echo_damp: float = 1.0 - exp(-TAU * 1800.0 / _mix_rate)

	var burble_decay: float = exp(-1.0 / (_mix_rate * 0.014))
	var burble_prob: float = 6.5 / _mix_rate
	var impact_decay: float = exp(-1.0 / (_mix_rate * 0.042))
	var scrape_decay: float = exp(-1.0 / (_mix_rate * 0.022))

	var target_master: float = 1.0 if enabled else 0.0
	var master_step: float = 1.0 / (_mix_rate * 0.015)

	var eng_gain: float = lerpf(0.28, 0.60, clampf(_smooth_rpm * 0.55 + _smooth_thr * 0.45, 0.0, 1.0))
	var thr_load: float = lerpf(0.45, 1.0, _smooth_thr)
	var intake_gain: float = lerpf(0.08, 0.22, _smooth_thr)
	var overrun: bool = (_smooth_thr < 0.14 and _smooth_rpm > 0.38)

	var screech_gain: float = clampf((_smooth_slip - 1.4) / 4.8, 0.0, 0.30)
	var screech_hz: float = clampf(780.0 + _smooth_rpm * 340.0 + _smooth_slip * 28.0, 620.0, 1480.0)
	var svf_f: float = 2.0 * sin(PI * screech_hz / _mix_rate)
	var svf_q: float = 0.22
	var screech_lfo_inc: float = (22.0 + clampf(_smooth_slip * 1.4, 0.0, 14.0)) / _mix_rate

	for _i in range(frames):
		_master_gain = move_toward(_master_gain, target_master, master_step)

		_phase += phase_inc
		if _phase >= 2.0:
			_phase -= 2.0
			_cycle_gain = _rng.randf_range(0.90, 1.10)
		var p: float = _phase * TAU

		# Полные 720° без DC-смещения: 0.5× вспышка, 1×/2×/3×/4× + 1.5×/2.5× тембр выхлопа
		var comb: float = (
			sin(p * 0.5) * 0.44 +
			sin(p) * 0.56 +
			sin(p * 1.5 + 0.25) * (0.34 * thr_load) +
			sin(p * 2.0 + 0.40) * 0.40 +
			sin(p * 2.5 + 0.15) * (0.20 * thr_load) +
			sin(p * 3.0) * (0.22 * thr_load) +
			sin(p * 4.0) * (0.12 * thr_load)
		) * _cycle_gain

		var rnd: float = _rng.randf_range(-1.0, 1.0)
		_noise_lp += noise_a * (rnd - _noise_lp)
		var intake: float = _noise_lp * intake_gain

		# Редкие тёплые прострелы глушителя при сбросе газа
		if overrun and _burble_env < 0.22 and _rng.randf() < burble_prob:
			_burble_env = _rng.randf_range(0.55, 0.90)
		var burble: float = _burble_env * (_noise_lp * 1.35 + sin(p * 1.5) * 0.35)
		_burble_env *= burble_decay

		var raw: float = (comb + intake + burble) * eng_gain
		raw = raw / (1.0 + absf(raw) * 0.85)

		# 2-полюсный фильтр глушителя
		_lp1 += lp_a * (raw - _lp1)
		_lp2 += lp_a * (_lp1 - _lp2)
		var sample: float = _lp2

		# Полосовой резонансный визг сликов (Chamberlin SVF, пик усиления нормирован svf_q)
		if screech_gain > 0.005:
			_screech_lp += svf_f * _screech_bp
			var screech_hp: float = rnd - _screech_lp - svf_q * _screech_bp
			_screech_bp += svf_f * screech_hp
			_screech_lfo_phase += screech_lfo_inc
			if _screech_lfo_phase >= 1.0:
				_screech_lfo_phase -= 1.0
			var flutter: float = 0.78 + 0.22 * sin(_screech_lfo_phase * TAU)
			sample += (_screech_bp * svf_q) * screech_gain * flutter
		else:
			_screech_lp *= 0.95
			_screech_bp *= 0.95

		# Двухслойный удар о пластиковый барьер (низкий хлопок + короткий скрежет)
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

		# Стерео-эхо бетонного ангара (88 мс / 103 мс) с поглощением высоких частот
		var del_l: float = _echo_buf_l[_echo_idx_l]
		var del_r: float = _echo_buf_r[_echo_idx_r]
		_echo_lp_l += echo_damp * (del_l - _echo_lp_l)
		_echo_lp_r += echo_damp * (del_r - _echo_lp_r)
		_echo_buf_l[_echo_idx_l] = sample * 0.68 + _echo_lp_r * 0.24
		_echo_buf_r[_echo_idx_r] = sample * 0.68 + _echo_lp_l * 0.24
		_echo_idx_l += 1
		if _echo_idx_l >= _echo_len_l:
			_echo_idx_l = 0
		_echo_idx_r += 1
		if _echo_idx_r >= _echo_len_r:
			_echo_idx_r = 0

		var out_l: float = (sample + _echo_lp_l * 0.15) * _master_gain
		var out_r: float = (sample + _echo_lp_r * 0.15) * _master_gain
		out_l = out_l / (1.0 + absf(out_l) * 0.22)
		out_r = out_r / (1.0 + absf(out_r) * 0.22)
		_playback.push_frame(Vector2(clampf(out_l, -0.95, 0.95), clampf(out_r, -0.95, 0.95)))

	if not enabled and _master_gain <= 0.0005:
		_master_gain = 0.0
		_clear_dsp_state()
