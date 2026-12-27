extends Node

signal lap_completed(lap_number: int, lap_time: float, is_best: bool)
signal race_finished(best_lap: float)

@export var total_checkpoints: int = 3
@export var total_laps: int = 5

var current_lap_time: float = 0.0
var best_lap_time: float = 0.0
var last_delta: float = 0.0
var has_delta_val: bool = false
var race_active: bool = false
var current_lap: int = 1
var last_checkpoint_index: int = -1


func _process(delta: float) -> void:
    if race_active:
        current_lap_time += delta


func reset_session() -> void:
    current_lap_time = 0.0
    best_lap_time = 0.0
    last_delta = 0.0
    has_delta_val = false
    current_lap = 1
    last_checkpoint_index = -1
    race_active = false


func start_race() -> void:
    current_lap_time = 0.0
    last_checkpoint_index = -1
    race_active = true


func pass_checkpoint(index: int) -> void:
    if not race_active:
        return
    if index == last_checkpoint_index + 1:
        last_checkpoint_index = index


func cross_start_finish_line() -> void:
    if not race_active:
        start_race()
        return
    if last_checkpoint_index < total_checkpoints - 1:
        return

    var completed: float = current_lap_time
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

    if current_lap >= total_laps:
        race_active = false
        race_finished.emit(best_lap_time)
    else:
        current_lap += 1
        current_lap_time = 0.0
        last_checkpoint_index = -1


func format_time(sec: float) -> String:
    var mins: int = int(floor(sec / 60.0))
    var rem: float = fmod(sec, 60.0)
    return "%02d:%05.2f" % [mins, rem]
