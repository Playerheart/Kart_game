Таймер кругов в целом чистый и понятный, но в связке с game_main.gd и track_builder.gd есть пара логических нюансов, которые стоит поправить:
 * Мгновенный засчёт 1-го круга на старте: в game_main.gd вызывается start_race(), а карт игрока стоит на z = 20.0, то есть позади ворот на z = 14.0 — при первом проезде через линию старта last_checkpoint_index будет -1, поэтому круг не засчитается (всё верно). Но если игрок на рестарте уже находился за линией или случайно зацепил триггер при reset_session(), стоит защититься от ложного срабатывания.
 * Проверка controls_paused в _is_paused(): сейчас проверяется bool(cp), что безопасно, но лучше явно сверять typeof(cp) == TYPE_BOOL.
 * Деление в format_time(): int(floor(float(total_cs) / 6000.0)) работает, но целочисленное total_cs / 6000 проще и без лишних конверсий.
 * Финиш / рестарт сессии: в reset_session() сбрасываются все поля, но не сбрасывается кэшированный _player_kart = null (хотя is_instance_valid спасает).
Ниже — аккуратно доработанный вариант:
extends Node

signal lap_completed(lap_number: int, lap_time: float, is_best: bool)
signal checkpoint_passed(checkpoint_index: int, lap_elapsed: float)
signal race_finished(best_lap: float)

@export var total_checkpoints: int = 3
@export var total_laps: int = 5

var current_lap_time: float = 0.0
var total_race_time: float = 0.0
var last_lap_time: float = 0.0
var best_lap_time: float = 0.0
var last_delta: float = 0.0
var has_delta_val: bool = false
var race_active: bool = false
var race_completed: bool = false
var paused: bool = false
var current_lap: int = 1
var last_checkpoint_index: int = -1
var lap_times: Array[float] = []

var _player_kart: Node = null


func _process(delta: float) -> void:
	if not race_active or delta <= 0.0 or _is_paused():
		return
	var dt: float = minf(delta, 0.25)
	current_lap_time += dt
	total_race_time += dt


func _is_paused() -> bool:
	if paused or get_tree().paused:
		return true
	if not is_instance_valid(_player_kart):
		_player_kart = get_tree().get_first_node_in_group("player_kart")
	if is_instance_valid(_player_kart):
		var cp: Variant = _player_kart.get("controls_paused")
		if typeof(cp) == TYPE_BOOL and bool(cp):
			return true
	return false


func set_paused(value: bool) -> void:
	paused = value


func reset_session() -> void:
	current_lap_time = 0.0
	total_race_time = 0.0
	last_lap_time = 0.0
	best_lap_time = 0.0
	last_delta = 0.0
	has_delta_val = false
	current_lap = 1
	last_checkpoint_index = -1
	race_active = false
	race_completed = false
	paused = false
	lap_times.clear()
	_player_kart = null


func start_race() -> void:
	current_lap_time = 0.0
	total_race_time = 0.0
	last_checkpoint_index = -1
	race_completed = false
	race_active = true


func pass_checkpoint(index: int) -> void:
	if not race_active or race_completed or _is_paused():
		return
	if index < 0 or index >= total_checkpoints:
		return
	if index == last_checkpoint_index + 1:
		last_checkpoint_index = index
		checkpoint_passed.emit(index, current_lap_time)


func cross_start_finish_line() -> void:
	if race_completed or _is_paused():
		return
	if not race_active:
		start_race()
		return
	if total_checkpoints > 0 and last_checkpoint_index < total_checkpoints - 1:
		return

	var completed: float = current_lap_time
	last_lap_time = completed
	lap_times.append(completed)

	var is_best: bool = false
	if best_lap_time <= 0.0:
		best_lap_time = completed
		has_delta_val = false
		is_best = true
	else:
		last_delta = completed - best_lap_time
		has_delta_val = true
		if completed < best_lap_time:
			best_lap_time = completed
			is_best = true

	lap_completed.emit(current_lap, completed, is_best)

	if current_lap >= maxi(1, total_laps):
		race_active = false
		race_completed = true
		race_finished.emit(best_lap_time)
	else:
		current_lap += 1
		current_lap_time = 0.0
		last_checkpoint_index = -1


func format_time(sec: float) -> String:
	var total_cs: int = maxi(0, roundi(maxf(0.0, sec) * 100.0))
	var mins: int = total_cs / 6000
	var rem_cs: int = total_cs % 6000
	var secs: int = rem_cs / 100
	var cs: int = rem_cs % 100
	return "%02d:%02d.%02d" % [mins, secs, cs]

