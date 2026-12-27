extends Node

# Процедурный звук 4-тактного карта + визг резины + удар о барьер (не требует внешних .wav!)
var kart: CharacterBody3D

var _player: AudioStreamPlayer
var _playback: AudioStreamGeneratorPlayback
var _mix_rate: float = 22050.0
var _phase: float = 0.0
var _sub_phase: float = 0.0
var _impact_env: float = 0.0
var _rng := RandomNumberGenerator.new()


func _ready() -> void:
    _rng.seed = 77
    _player = AudioStreamPlayer.new()
    var gen := AudioStreamGenerator.new()
    gen.mix_rate = _mix_rate
    gen.buffer_length = 0.08
    _player.stream = gen
    _player.volume_db = -10.0
    add_child(_player)
    _player.play()
    _playback = _player.get_stream_playback() as AudioStreamGeneratorPlayback

    if kart != null and kart.has_signal("wall_hit"):
        kart.wall_hit.connect(_on_wall_hit)


func _on_wall_hit(intensity: float) -> void:
    _impact_env = maxf(_impact_env, clampf(intensity, 0.2, 1.0))


func _process(_delta: float) -> void:
    if _playback == null and _player != null and _player.playing:
        _playback = _player.get_stream_playback() as AudioStreamGeneratorPlayback
    if _playback == null or kart == null:
        return

    var sm = get_node_or_null("/root/SettingsManager")
    var enabled: bool = (sm == null or bool(sm.sound_enabled)) and not bool(kart.get("controls_paused"))

    var frames: int = _playback.get_frames_available()
    if frames <= 0:
        return

    var rpm: float = float(kart.get("current_rpm_ratio"))
    var throttle: float = float(kart.get("throttle_input"))
    var side_slip: float = float(kart.call("get_side_slip"))

    var freq: float = lerpf(58.0, 215.0, rpm) + throttle * 14.0
    var screech_gain: float = clampf((side_slip - 1.6) / 5.0, 0.0, 0.35)
    var eng_gain: float = lerpf(0.18, 0.42, rpm * 0.65 + throttle * 0.35)

    for _i in range(frames):
        if not enabled:
            _playback.push_frame(Vector2.ZERO)
            continue

        _phase = fmod(_phase + freq / _mix_rate, 1.0)
        _sub_phase = fmod(_sub_phase + (freq * 0.5) / _mix_rate, 1.0)

        var saw: float = (_phase * 2.0 - 1.0) * 0.55
        var pulse: float = 0.45 if _sub_phase < 0.36 else -0.25
        var rumble: float = sin(_phase * TAU * 2.0) * 0.25
        var sample: float = (saw + pulse + rumble) * eng_gain

        if screech_gain > 0.01:
            sample += _rng.randf_range(-1.0, 1.0) * screech_gain * sin(_phase * TAU * 5.0)

        if _impact_env > 0.005:
            sample += _rng.randf_range(-1.0, 1.0) * _impact_env * 0.7
            _impact_env *= 0.9992

        sample = clampf(sample, -0.88, 0.88)
        _playback.push_frame(Vector2(sample, sample))
