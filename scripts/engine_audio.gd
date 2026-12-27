extends Node

# Тёплый процедурный звук 4-тактного карта: гармоники выхлопа + 2-полюсный фильтр глушителя +
# прострелы на сбросе газа + фильтрованный визг резины + короткое эхо закрытого зала.
const ECHO_LEN := 2880

var kart: CharacterBody3D

var _player: AudioStreamPlayer
var _playback: AudioStreamGeneratorPlayback
var _mix_rate: float = 32000.0
var _phase: float = 0.0
var _screech_phase: float = 0.0
var _impact_env: float = 0.0
var _impact_phase: float = 0.0

var _smooth_rpm: float = 0.15
var _smooth_thr: float = 0.0
var _lp1: float = 0.0
var _lp2: float = 0.0
var _noise_lp: float = 0.0
var _noise_prev: float = 0.0
var _burble_env: float = 0.0
var _echo_buf := PackedFloat32Array()
var _echo_idx: int = 0
var _rng := RandomNumberGenerator.new()


func _ready() -> void:
    _rng.seed = 77
    _echo_buf.resize(ECHO_LEN)
    _echo_buf.fill(0.0)

    _player = AudioStreamPlayer.new()
    var gen := AudioStreamGenerator.new()
    gen.mix_rate = _mix_rate
    gen.buffer_length = 0.075
    _player.stream = gen
    _player.volume_db = -7.5
    add_child(_player)
    _player.play()
    _playback = _player.get_stream_playback() as AudioStreamGeneratorPlayback

    if kart != null and kart.has_signal("wall_hit"):
        kart.wall_hit.connect(_on_wall_hit)


func _on_wall_hit(intensity: float) -> void:
    _impact_env = maxf(_impact_env, clampf(intensity, 0.25, 1.0))
    _impact_phase = 0.0


func _process(delta: float) -> void:
    if _playback == null and _player != null and _player.playing:
        _playback = _player.get_stream_playback() as AudioStreamGeneratorPlayback
    if _playback == null or kart == null:
        return

    var sm = get_node_or_null("/root/SettingsManager")
    var enabled: bool = (sm == null or bool(sm.sound_enabled)) and not bool(kart.get("controls_paused"))

    var frames: int = _playback.get_frames_available()
    if frames <= 0:
        return

    var target_rpm: float = float(kart.get("current_rpm_ratio"))
    var target_thr: float = float(kart.get("throttle_input"))
    var side_slip: float = float(kart.call("get_side_slip"))

    _smooth_rpm = lerpf(_smooth_rpm, target_rpm, clampf(delta * 12.0, 0.0, 1.0))
    _smooth_thr = lerpf(_smooth_thr, target_thr, clampf(delta * 18.0, 0.0, 1.0))

    # Частота вспышек 4-тактного одноцилиндрового мотора карта
    var freq: float = lerpf(28.0, 92.0, _smooth_rpm) + _smooth_thr * 7.5
    var cutoff_hz: float = lerpf(260.0, 1680.0, clampf(_smooth_rpm * 0.72 + _smooth_thr * 0.34, 0.0, 1.0))
    var lp_a: float = clampf(TAU * cutoff_hz / _mix_rate, 0.02, 0.62)

    var eng_gain: float = lerpf(0.28, 0.62, _smooth_rpm * 0.55 + _smooth_thr * 0.45)
    var screech_gain: float = clampf((side_slip - 1.5) / 4.8, 0.0, 0.28)
    var overrun: bool = (_smooth_thr < 0.14 and _smooth_rpm > 0.42)

    for _i in range(frames):
        if not enabled:
            _playback.push_frame(Vector2.ZERO)
            continue

        _phase = fmod(_phase + freq / _mix_rate, 1.0)
        var p: float = _phase * TAU

        # Мягкий многогармонический «выхлоп» вместо сырой 8-битной пилы
        var comb: float = (
            sin(p) * 0.62 +
            sin(p * 2.0 + 0.4) * 0.48 +
            sin(p * 3.0) * 0.26 +
            sin(p * 4.0) * 0.14 +
            sin(p * 0.5) * 0.22
        )
        # Механика впуска (лёгкое мягкое дыхание шума)
        var rnd: float = _rng.randf_range(-1.0, 1.0)
        _noise_lp = _noise_lp + 0.18 * (rnd - _noise_lp)
        var intake: float = _noise_lp * lerpf(0.08, 0.22, _smooth_thr)

        # Редкие тёплые прострелы глушителя при сбросе газа
        if overrun and _rng.randf() < 0.0012:
            _burble_env = 0.85
        var burble: float = _burble_env * (_noise_lp * 1.4 + sin(p * 2.0) * 0.4)
        _burble_env *= 0.9965

        var raw: float = (comb + intake + burble) * eng_gain
        # Мягкое аналоговое насыщение (быстрый tanh-подобный шейпер)
        raw = raw / (1.0 + absf(raw) * 0.9)

        # 2-полюсный фильтр глушителя
        _lp1 += lp_a * (raw - _lp1)
        _lp2 += lp_a * (_lp1 - _lp2)
        var sample: float = _lp2

        # Полосовой визг сликов при боковом скольжении
        if screech_gain > 0.01:
            _screech_phase = fmod(_screech_phase + (690.0 + _smooth_rpm * 360.0) / _mix_rate, 1.0)
            var hp_noise: float = rnd - _noise_prev
            _noise_prev = rnd * 0.6 + _noise_prev * 0.4
            sample += (hp_noise * 0.25 + sin(_screech_phase * TAU) * 0.22) * screech_gain

        # Глухой удар о пластиковый барьер
        if _impact_env > 0.004:
            var thud_freq: float = lerpf(42.0, 115.0, _impact_env)
            _impact_phase = fmod(_impact_phase + thud_freq / _mix_rate, 1.0)
            sample += (sin(_impact_phase * TAU) * 0.72 + _noise_lp * 0.65) * _impact_env
            _impact_env *= 0.9990

        # Короткое эхо бетонного ангара (90 мс)
        var delayed: float = _echo_buf[_echo_idx]
        var out_sample: float = clampf(sample + delayed * 0.16, -0.92, 0.92)
        _echo_buf[_echo_idx] = sample * 0.75 + delayed * 0.22
        _echo_idx = (_echo_idx + 1) % ECHO_LEN

        _playback.push_frame(Vector2(out_sample, out_sample))
