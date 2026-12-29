extends CanvasLayer

signal restart_requested
signal pause_toggled(paused: bool)
signal countdown_finished

# Современный полупрозрачный HUD в стиле Real Racing 3:
# - Полный multi-touch на ГАЗ, ТОРМОЗ и горизонтальный слайдер руления
# - Страховка от залипания касаний (пауза, финиш, сворачивание, отмена жеста)
# - Меню настроек (Гироскоп <-> Слайдер, чувствительность, круги, размеры педалей)
# - Интерактивное перетаскивание кнопок пальцем с сохранением в SettingsManager
# - Стартовый светофор (3 секунды) и таблица результатов на финише

@export var open_settings_on_start: bool = true
@export var start_countdown_seconds: float = 3.0

var kart: CharacterBody3D
var lap_timer: Node:
	set(value):
		lap_timer = value
		_bind_lap_timer()

var _safe_root: Control
var _edit_mode: bool = false
var _race_has_started: bool = false

# Телеметрия сверху (RR3 dark-glass)
var _lap_lbl: Label
var _time_lbl: Label
var _best_lbl: Label
var _delta_lbl: Label
var _speed_lbl: Label
var _tilt_indicator_bar: Panel
var _tilt_puck: Panel
var _tilt_puck_sb: StyleBoxFlat

# Педали и слайдер (multi-touch!)
var _gas_pad: Panel
var _brake_pad: Panel
var _slider_pad: Panel
var _slider_knob: Panel

# Стили интерактивных контролов
var _gas_idle_sb: StyleBoxFlat
var _gas_active_sb: StyleBoxFlat
var _brake_idle_sb: StyleBoxFlat
var _brake_active_sb: StyleBoxFlat
var _edit_pad_sb: StyleBoxFlat
var _slider_idle_sb: StyleBoxFlat
var _slider_edit_sb: StyleBoxFlat
var _slider_knob_idle_sb: StyleBoxFlat
var _slider_knob_active_sb: StyleBoxFlat
var _empty_focus_sb: StyleBoxEmpty

# Панели меню
var _settings_overlay: Control
var _edit_banner_wrap: CenterContainer
var _gyro_btn: Button
var _slider_btn: Button
var _sens_slider: HSlider
var _sens_val_lbl: Label
var _laps_val_lbl: Label
var _gas_size_slider: HSlider
var _gas_size_val_lbl: Label
var _brake_size_slider: HSlider
var _brake_size_val_lbl: Label
var _slider_size_row: HBoxContainer
var _slider_size_slider: HSlider
var _slider_size_val_lbl: Label
var _gyro_inv_btn: Button
var _sound_btn: Button
var _gyro_opts_box: VBoxContainer
var _resume_btn: Button

# Светофор обратного отсчёта
var _countdown_overlay: CenterContainer
var _countdown_lamps: Array[Panel] = []
var _countdown_lamp_sbs: Array[StyleBoxFlat] = []
var _countdown_lbl: Label
var _countdown_active: bool = false
var _countdown_remaining: float = 0.0
var _go_flash_timer: float = 0.0

# Финишная таблица
var _finish_overlay: Control
var _finish_rows_box: VBoxContainer
var _pending_finish_rows: Array = []

# Активные пальцы и fallback мыши (ID -100)
const MOUSE_POINTER_ID: int = -100
var _gas_touch_id: int = -1
var _brake_touch_id: int = -1
var _slider_touch_id: int = -1
var _drag_target: Control = null
var _drag_touch_id: int = -1
var _drag_start_global: Vector2 = Vector2.ZERO
var _drag_start_center: Vector2 = Vector2.ZERO

const BASE_PEDAL_SIZE := Vector2(146, 152)
const BASE_SLIDER_SIZE := Vector2(360, 72)
const MIN_LAP_COUNT: int = 1
const MAX_LAP_COUNT: int = 50


func _ready() -> void:
	layer = 5
	process_mode = Node.PROCESS_MODE_ALWAYS
	_empty_focus_sb = StyleBoxEmpty.new()

	_safe_root = Control.new()
	_safe_root.set_anchors_preset(Control.PRESET_FULL_RECT)
	_safe_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_safe_root)

	_build_top_hud()
	_build_touch_controls()
	_build_edit_banner()
	_build_countdown_overlay()
	_build_settings_overlay()
	_build_finish_overlay()

	var sm = get_node_or_null("/root/SettingsManager")
	if sm != null and sm.has_signal("settings_changed"):
		if not sm.settings_changed.is_connected(_apply_layout_and_mode):
			sm.settings_changed.connect(_apply_layout_and_mode)
	_bind_lap_timer()

	get_viewport().size_changed.connect(_apply_safe_area)
	_apply_safe_area()
	call_deferred("_apply_safe_area")
	call_deferred("_apply_layout_and_mode")

	if open_settings_on_start:
		call_deferred("open_settings_menu")


func _process(delta: float) -> void:
	_update_countdown(delta)

	if lap_timer != null:
		var cur_lap_v: Variant = lap_timer.get("current_lap")
		var tot_laps_v: Variant = lap_timer.get("total_laps")
		if cur_lap_v != null and tot_laps_v != null:
			_lap_lbl.text = "КРУГ %d / %d" % [int(cur_lap_v), maxi(1, int(tot_laps_v))]

		if lap_timer.has_method("format_time"):
			var cur_t_v: Variant = lap_timer.get("current_lap_time")
			var cur_t: float = float(cur_t_v) if cur_t_v != null else 0.0
			_time_lbl.text = str(lap_timer.call("format_time", cur_t))

			var best_t_v: Variant = lap_timer.get("best_lap_time")
			var best_t: float = float(best_t_v) if best_t_v != null else 0.0
			if best_t > 0.0:
				_best_lbl.text = "ЛУЧШ. %s" % str(lap_timer.call("format_time", best_t))
			else:
				_best_lbl.text = "ЛУЧШ. --:--.--"

		var has_delta_v: Variant = lap_timer.get("has_delta_val")
		if has_delta_v != null and bool(has_delta_v):
			var d_v: Variant = lap_timer.get("last_delta")
			var d: float = float(d_v) if d_v != null else 0.0
			if absf(d) < 0.005:
				d = 0.0
			_delta_lbl.text = ("%.2f" % d) if d <= 0.0 else ("+%.2f" % d)
			var d_col := Color(0.24, 0.94, 0.48) if d <= 0.0 else Color(1.0, 0.36, 0.36)
			_delta_lbl.add_theme_color_override("font_color", d_col)
		else:
			_delta_lbl.text = ""

	if kart != null:
		_speed_lbl.text = "%02d KM/H" % roundi(float(kart.call("get_speed_kmh")))

	if _tilt_indicator_bar != null and _tilt_indicator_bar.visible and _tilt_puck != null:
		var steer_val: float = 0.0 if kart == null else clampf(float(kart.get("steer_input")), -1.0, 1.0)
		_tilt_puck.position = Vector2(lerpf(2.0, 162.0, steer_val * 0.5 + 0.5), -2.0)


func _update_countdown(delta: float) -> void:
	if _countdown_overlay == null:
		return

	if _go_flash_timer > 0.0:
		if _settings_overlay != null and _settings_overlay.visible:
			return
		_go_flash_timer -= minf(delta, 0.1)
		if _go_flash_timer <= 0.0:
			_go_flash_timer = 0.0
			_countdown_overlay.visible = false
		return

	if not _countdown_active:
		return
	if _settings_overlay != null and _settings_overlay.visible:
		return

	_countdown_remaining = maxf(0.0, _countdown_remaining - minf(delta, 0.1))
	var lit_count: int = clampi(ceili(maxf(0.0, start_countdown_seconds - _countdown_remaining)), 1, 3)
	var sec_left: int = maxi(1, ceili(_countdown_remaining))

	if _countdown_remaining > 0.0:
		_countdown_lbl.text = str(sec_left)
		_countdown_lbl.add_theme_color_override("font_color", Color(1.0, 0.90, 0.86))
		for i in range(_countdown_lamp_sbs.size()):
			var sb: StyleBoxFlat = _countdown_lamp_sbs[i]
			if i < lit_count:
				sb.bg_color = Color(0.98, 0.16, 0.16)
				sb.border_color = Color(1.0, 0.62, 0.62)
			else:
				sb.bg_color = Color(0.16, 0.08, 0.08, 0.92)
				sb.border_color = Color(0.35, 0.22, 0.22, 0.60)
	else:
		_countdown_active = false
		_race_has_started = true
		_go_flash_timer = 0.65
		_countdown_lbl.text = "СТАРТ!"
		_countdown_lbl.add_theme_color_override("font_color", Color(0.38, 1.0, 0.56))
		for sb in _countdown_lamp_sbs:
			sb.bg_color = Color(0.14, 0.94, 0.36)
			sb.border_color = Color(0.76, 1.0, 0.82)

		if lap_timer != null and lap_timer.has_method("set_countdown_active"):
			lap_timer.call("set_countdown_active", false)
		if kart != null:
			kart.set("controls_paused", false)
		pause_toggled.emit(false)
		countdown_finished.emit()


func start_countdown(seconds: float = -1.0) -> void:
	var dur: float = start_countdown_seconds if seconds <= 0.0 else seconds
	dur = maxf(0.5, dur)
	_reset_active_inputs()
	_countdown_active = true
	_countdown_remaining = dur
	_go_flash_timer = 0.0
	_race_has_started = false
	if _countdown_overlay != null:
		_countdown_overlay.visible = true
	if _countdown_lbl != null:
		_countdown_lbl.text = str(maxi(1, ceili(dur)))
		_countdown_lbl.add_theme_color_override("font_color", Color(1.0, 0.90, 0.86))
	for i in range(_countdown_lamp_sbs.size()):
		var sb: StyleBoxFlat = _countdown_lamp_sbs[i]
		sb.bg_color = Color(0.98, 0.16, 0.16) if i == 0 else Color(0.16, 0.08, 0.08, 0.92)
		sb.border_color = Color(1.0, 0.62, 0.62) if i == 0 else Color(0.35, 0.22, 0.22, 0.60)
	if lap_timer != null and lap_timer.has_method("set_countdown_active"):
		lap_timer.call("set_countdown_active", true)
	if kart != null:
		kart.set("controls_paused", true)
	pause_toggled.emit(true)


func cancel_countdown() -> void:
	_countdown_active = false
	_countdown_remaining = 0.0
	_go_flash_timer = 0.0
	if _countdown_overlay != null:
		_countdown_overlay.visible = false
	if lap_timer != null and lap_timer.has_method("set_countdown_active"):
		lap_timer.call("set_countdown_active", false)


func is_countdown_active() -> bool:
	return _countdown_active


func open_settings_menu() -> void:
	_open_settings()


func close_settings_menu() -> void:
	_close_settings()


func set_race_results(rows: Array) -> void:
	_pending_finish_rows = rows.duplicate(true)
	if _finish_rows_box != null:
		_populate_finish_table(_pending_finish_rows)


func _bind_lap_timer() -> void:
	if lap_timer != null and lap_timer.has_signal("race_finished"):
		if not lap_timer.race_finished.is_connected(_on_race_finished):
			lap_timer.race_finished.connect(_on_race_finished)


func _notification(what: int) -> void:
	if what == NOTIFICATION_APPLICATION_PAUSED or what == NOTIFICATION_APPLICATION_FOCUS_OUT or what == NOTIFICATION_WM_WINDOW_FOCUS_OUT:
		_reset_active_inputs()


func _input(ev: InputEvent) -> void:
	if ev is InputEventScreenTouch:
		var st := ev as InputEventScreenTouch
		if st.pressed and not st.canceled:
			return
		if st.index == _gas_touch_id:
			_release_pedal(true)
		if st.index == _brake_touch_id:
			_release_pedal(false)
		if st.index == _slider_touch_id:
			_release_slider()
		if st.index == _drag_touch_id:
			_drag_touch_id = -1
			_drag_target = null
		return

	if ev is InputEventScreenDrag:
		var sd := ev as InputEventScreenDrag
		if _edit_mode and sd.index == _drag_touch_id and _drag_target != null:
			_update_drag_from_global(sd.position)
			return
		if not _edit_mode and sd.index == _slider_touch_id and not _is_controls_blocked() and _slider_pad != null:
			var local_pt: Vector2 = _slider_pad.get_global_transform_with_canvas().affine_inverse() * sd.position
			_update_steer_from_local_x(local_pt.x)
			return

	if ev is InputEventMouseButton:
		var mb := ev as InputEventMouseButton
		if mb.button_index == MOUSE_BUTTON_LEFT and not mb.pressed:
			if _gas_touch_id == MOUSE_POINTER_ID:
				_release_pedal(true)
			if _brake_touch_id == MOUSE_POINTER_ID:
				_release_pedal(false)
			if _slider_touch_id == MOUSE_POINTER_ID:
				_release_slider()
			if _drag_touch_id == MOUSE_POINTER_ID:
				_drag_touch_id = -1
				_drag_target = null
			return

	if ev is InputEventMouseMotion:
		var mm := ev as InputEventMouseMotion
		if _edit_mode and _drag_touch_id == MOUSE_POINTER_ID and _drag_target != null:
			_update_drag_from_global(mm.position)
		elif not _edit_mode and _slider_touch_id == MOUSE_POINTER_ID and not _is_controls_blocked() and _slider_pad != null:
			var local_pt: Vector2 = _slider_pad.get_global_transform_with_canvas().affine_inverse() * mm.position
			_update_steer_from_local_x(local_pt.x)


func _make_glass_style(bg: Color, border: Color, radius: int = 12, border_w: int = 2) -> StyleBoxFlat:
	var sb := StyleBoxFlat.new()
	sb.bg_color = bg
	sb.border_color = border
	sb.set_border_width_all(border_w)
	sb.set_corner_radius_all(radius)
	return sb


func _style_button(btn: Button, normal_sb: StyleBox, pressed_sb: StyleBox) -> void:
	btn.focus_mode = Control.FOCUS_NONE
	btn.add_theme_stylebox_override("normal", normal_sb)
	btn.add_theme_stylebox_override("hover", normal_sb)
	btn.add_theme_stylebox_override("pressed", pressed_sb)
	btn.add_theme_stylebox_override("focus", _empty_focus_sb)


func _build_top_hud() -> void:
	var left_panel := PanelContainer.new()
	left_panel.name = "LeftHUD"
	left_panel.position = Vector2(14, 14)
	left_panel.custom_minimum_size = Vector2(216, 0)
	left_panel.add_theme_stylebox_override("panel", _make_glass_style(Color(0.05, 0.07, 0.11, 0.65), Color(1, 1, 1, 0.16), 10, 1))
	left_panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_safe_root.add_child(left_panel)

	var lv := VBoxContainer.new()
	lv.add_theme_constant_override("separation", 2)
	lv.mouse_filter = Control.MOUSE_FILTER_IGNORE
	var lm := MarginContainer.new()
	lm.add_theme_constant_override("margin_left", 14)
	lm.add_theme_constant_override("margin_right", 16)
	lm.add_theme_constant_override("margin_top", 8)
	lm.add_theme_constant_override("margin_bottom", 8)
	lm.mouse_filter = Control.MOUSE_FILTER_IGNORE
	lm.add_child(lv)
	left_panel.add_child(lm)

	_lap_lbl = Label.new()
	_lap_lbl.text = "КРУГ 1 / 5"
	_lap_lbl.add_theme_font_size_override("font_size", 14)
	_lap_lbl.add_theme_color_override("font_color", Color(0.22, 0.84, 1.0))
	lv.add_child(_lap_lbl)

	_time_lbl = Label.new()
	_time_lbl.text = "00:00.00"
	_time_lbl.add_theme_font_size_override("font_size", 28)
	lv.add_child(_time_lbl)

	var sub_row := HBoxContainer.new()
	sub_row.add_theme_constant_override("separation", 12)
	sub_row.mouse_filter = Control.MOUSE_FILTER_IGNORE
	lv.add_child(sub_row)

	_best_lbl = Label.new()
	_best_lbl.text = "ЛУЧШ. --:--.--"
	_best_lbl.add_theme_font_size_override("font_size", 13)
	_best_lbl.add_theme_color_override("font_color", Color(0.78, 0.82, 0.88))
	sub_row.add_child(_best_lbl)

	_delta_lbl = Label.new()
	_delta_lbl.text = ""
	_delta_lbl.add_theme_font_size_override("font_size", 13)
	sub_row.add_child(_delta_lbl)

	var right_row := HBoxContainer.new()
	right_row.name = "RightHUD"
	right_row.add_theme_constant_override("separation", 10)
	right_row.anchor_left = 1.0
	right_row.anchor_right = 1.0
	right_row.anchor_top = 0.0
	right_row.anchor_bottom = 0.0
	right_row.offset_left = -260.0
	right_row.offset_right = -14.0
	right_row.offset_top = 14.0
	right_row.offset_bottom = 66.0
	right_row.grow_horizontal = Control.GROW_DIRECTION_BEGIN
	right_row.alignment = BoxContainer.ALIGNMENT_END
	right_row.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_safe_root.add_child(right_row)

	var spd_panel := PanelContainer.new()
	spd_panel.custom_minimum_size = Vector2(138, 0)
	spd_panel.add_theme_stylebox_override("panel", _make_glass_style(Color(0.05, 0.07, 0.11, 0.65), Color(1, 1, 1, 0.16), 10, 1))
	spd_panel.mouse_filter = Control.MOUSE_FILTER_IGNORE
	right_row.add_child(spd_panel)

	var sm := MarginContainer.new()
	sm.add_theme_constant_override("margin_left", 14)
	sm.add_theme_constant_override("margin_right", 14)
	sm.add_theme_constant_override("margin_top", 6)
	sm.add_theme_constant_override("margin_bottom", 6)
	sm.mouse_filter = Control.MOUSE_FILTER_IGNORE
	spd_panel.add_child(sm)

	_speed_lbl = Label.new()
	_speed_lbl.text = "00 KM/H"
	_speed_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	_speed_lbl.add_theme_font_size_override("font_size", 24)
	sm.add_child(_speed_lbl)

	var pause_btn := Button.new()
	pause_btn.text = "II"
	pause_btn.custom_minimum_size = Vector2(54, 48)
	pause_btn.add_theme_font_size_override("font_size", 20)
	_style_button(
		pause_btn,
		_make_glass_style(Color(0.08, 0.10, 0.15, 0.78), Color(1, 1, 1, 0.24), 10, 1),
		_make_glass_style(Color(0.85, 0.14, 0.16, 0.85), Color(1, 1, 1, 0.50), 10, 1)
	)
	pause_btn.pressed.connect(_open_settings)
	right_row.add_child(pause_btn)

	_tilt_indicator_bar = Panel.new()
	_tilt_indicator_bar.add_theme_stylebox_override("panel", _make_glass_style(Color(0.06, 0.08, 0.12, 0.62), Color(1, 1, 1, 0.18), 5, 1))
	_tilt_indicator_bar.anchor_left = 0.5
	_tilt_indicator_bar.anchor_right = 0.5
	_tilt_indicator_bar.anchor_top = 0.0
	_tilt_indicator_bar.anchor_bottom = 0.0
	_tilt_indicator_bar.offset_left = -90.0
	_tilt_indicator_bar.offset_right = 90.0
	_tilt_indicator_bar.offset_top = 20.0
	_tilt_indicator_bar.offset_bottom = 30.0
	_tilt_indicator_bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_safe_root.add_child(_tilt_indicator_bar)

	var center_mark := ColorRect.new()
	center_mark.color = Color(1, 1, 1, 0.42)
	center_mark.size = Vector2(2, 14)
	center_mark.position = Vector2(89, -2)
	center_mark.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_tilt_indicator_bar.add_child(center_mark)

	_tilt_puck = Panel.new()
	_tilt_puck.size = Vector2(16, 14)
	_tilt_puck.position = Vector2(82, -2)
	_tilt_puck_sb = _make_glass_style(Color(0.18, 0.82, 1.0), Color(0.85, 0.96, 1.0, 0.85), 5, 1)
	_tilt_puck.add_theme_stylebox_override("panel", _tilt_puck_sb)
	_tilt_puck.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_tilt_indicator_bar.add_child(_tilt_puck)


func _build_touch_controls() -> void:
	_brake_idle_sb = _make_glass_style(Color(0.88, 0.18, 0.20, 0.28), Color(0.96, 0.28, 0.28, 0.72), 18, 2)
	_brake_active_sb = _make_glass_style(Color(0.94, 0.22, 0.24, 0.56), Color(1.0, 0.62, 0.62, 0.96), 18, 3)
	_gas_idle_sb = _make_glass_style(Color(0.10, 0.78, 0.36, 0.28), Color(0.22, 0.94, 0.52, 0.72), 18, 2)
	_gas_active_sb = _make_glass_style(Color(0.14, 0.86, 0.42, 0.56), Color(0.68, 1.0, 0.80, 0.96), 18, 3)
	_edit_pad_sb = _make_glass_style(Color(0.08, 0.24, 0.34, 0.55), Color(0.32, 0.88, 1.0, 0.95), 18, 3)

	_slider_idle_sb = _make_glass_style(Color(0.05, 0.08, 0.12, 0.56), Color(0.22, 0.82, 1.0, 0.55), 36, 2)
	_slider_edit_sb = _make_glass_style(Color(0.08, 0.24, 0.34, 0.58), Color(0.32, 0.88, 1.0, 0.95), 36, 3)
	_slider_knob_idle_sb = _make_glass_style(Color(0.18, 0.76, 0.98, 0.76), Color(0.80, 0.95, 1.0, 0.82), 28, 2)
	_slider_knob_active_sb = _make_glass_style(Color(0.26, 0.88, 1.0, 0.94), Color(1.0, 1.0, 1.0, 0.95), 28, 2)

	_brake_pad = _create_pedal_pad("ТОРМОЗ", _brake_idle_sb, Color(1.0, 0.42, 0.42, 0.78), false)
	_brake_pad.gui_input.connect(func(ev: InputEvent) -> void: _on_pedal_input(ev, false))
	_safe_root.add_child(_brake_pad)

	_gas_pad = _create_pedal_pad("ГАЗ", _gas_idle_sb, Color(0.42, 1.0, 0.65, 0.78), true)
	_gas_pad.gui_input.connect(func(ev: InputEvent) -> void: _on_pedal_input(ev, true))
	_safe_root.add_child(_gas_pad)

	_slider_pad = Panel.new()
	_slider_pad.size = BASE_SLIDER_SIZE
	_slider_pad.add_theme_stylebox_override("panel", _slider_idle_sb)
	_slider_pad.mouse_filter = Control.MOUSE_FILTER_STOP
	_slider_pad.gui_input.connect(_on_slider_input)
	_safe_root.add_child(_slider_pad)

	var center_tick := ColorRect.new()
	center_tick.color = Color(1, 1, 1, 0.45)
	center_tick.anchor_left = 0.5
	center_tick.anchor_right = 0.5
	center_tick.anchor_top = 0.5
	center_tick.anchor_bottom = 0.5
	center_tick.offset_left = -1.5
	center_tick.offset_right = 1.5
	center_tick.offset_top = -14.0
	center_tick.offset_bottom = 14.0
	center_tick.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_slider_pad.add_child(center_tick)

	var hint_l := Label.new()
	hint_l.text = "◀"
	hint_l.add_theme_font_size_override("font_size", 22)
	hint_l.add_theme_color_override("font_color", Color(1, 1, 1, 0.42))
	hint_l.anchor_left = 0.0
	hint_l.anchor_right = 0.0
	hint_l.anchor_top = 0.5
	hint_l.anchor_bottom = 0.5
	hint_l.offset_left = 18.0
	hint_l.offset_right = 46.0
	hint_l.offset_top = -16.0
	hint_l.offset_bottom = 16.0
	hint_l.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	hint_l.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_slider_pad.add_child(hint_l)

	var hint_r := Label.new()
	hint_r.text = "▶"
	hint_r.add_theme_font_size_override("font_size", 22)
	hint_r.add_theme_color_override("font_color", Color(1, 1, 1, 0.42))
	hint_r.anchor_left = 1.0
	hint_r.anchor_right = 1.0
	hint_r.anchor_top = 0.5
	hint_r.anchor_bottom = 0.5
	hint_r.offset_left = -46.0
	hint_r.offset_right = -18.0
	hint_r.offset_top = -16.0
	hint_r.offset_bottom = 16.0
	hint_r.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	hint_r.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	hint_r.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_slider_pad.add_child(hint_r)

	_slider_knob = Panel.new()
	_slider_knob.size = Vector2(68, 56)
	_slider_knob.add_theme_stylebox_override("panel", _slider_knob_idle_sb)
	_slider_knob.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_slider_pad.add_child(_slider_knob)

	var knob_grip := ColorRect.new()
	knob_grip.color = Color(1, 1, 1, 0.72)
	knob_grip.anchor_left = 0.5
	knob_grip.anchor_right = 0.5
	knob_grip.anchor_top = 0.28
	knob_grip.anchor_bottom = 0.72
	knob_grip.offset_left = -1.5
	knob_grip.offset_right = 1.5
	knob_grip.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_slider_knob.add_child(knob_grip)

	_update_slider_knob_visual(0.0)


func _create_pedal_pad(title: String, style_box: StyleBoxFlat, accent: Color, is_top_accent: bool) -> Panel:
	var p := Panel.new()
	p.size = BASE_PEDAL_SIZE
	p.add_theme_stylebox_override("panel", style_box)
	p.mouse_filter = Control.MOUSE_FILTER_STOP

	var bar := ColorRect.new()
	bar.color = accent
	bar.anchor_left = 0.25
	bar.anchor_right = 0.75
	bar.anchor_top = 0.0 if is_top_accent else 1.0
	bar.anchor_bottom = 0.0 if is_top_accent else 1.0
	bar.offset_top = 12.0 if is_top_accent else -15.0
	bar.offset_bottom = 15.0 if is_top_accent else -12.0
	bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
	p.add_child(bar)

	var lbl := Label.new()
	lbl.text = title
	lbl.set_anchors_preset(Control.PRESET_FULL_RECT)
	lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	lbl.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
	lbl.add_theme_font_size_override("font_size", 22)
	lbl.add_theme_color_override("font_color", Color(1, 1, 1, 0.94))
	lbl.mouse_filter = Control.MOUSE_FILTER_IGNORE
	p.add_child(lbl)
	return p


func _build_edit_banner() -> void:
	_edit_banner_wrap = CenterContainer.new()
	_edit_banner_wrap.visible = false
	_edit_banner_wrap.anchor_left = 0.0
	_edit_banner_wrap.anchor_right = 1.0
	_edit_banner_wrap.anchor_top = 0.0
	_edit_banner_wrap.anchor_bottom = 0.0
	_edit_banner_wrap.offset_top = 14.0
	_edit_banner_wrap.offset_bottom = 76.0
	_edit_banner_wrap.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_safe_root.add_child(_edit_banner_wrap)

	var banner := PanelContainer.new()
	banner.add_theme_stylebox_override("panel", _make_glass_style(Color(0.05, 0.08, 0.12, 0.88), Color(0.22, 0.82, 1.0, 0.85), 14, 2))
	_edit_banner_wrap.add_child(banner)

	var m := MarginContainer.new()
	m.add_theme_constant_override("margin_left", 18)
	m.add_theme_constant_override("margin_right", 18)
	m.add_theme_constant_override("margin_top", 10)
	m.add_theme_constant_override("margin_bottom", 10)
	banner.add_child(m)

	var h := HBoxContainer.new()
	h.add_theme_constant_override("separation", 14)
	m.add_child(h)

	var t := Label.new()
	t.text = "ПЕРЕТАЩИ ГАЗ, ТОРМОЗ И СЛАЙДЕР"
	t.add_theme_font_size_override("font_size", 15)
	h.add_child(t)

	var rst := Button.new()
	rst.text = "СБРОС"
	_style_button(
		rst,
		_make_glass_style(Color(0.16, 0.20, 0.27, 0.90), Color(1, 1, 1, 0.24), 8, 1),
		_make_glass_style(Color(0.26, 0.30, 0.38, 0.95), Color(1, 1, 1, 0.45), 8, 1)
	)
	rst.pressed.connect(func() -> void:
		var sm = get_node_or_null("/root/SettingsManager")
		if sm != null:
			if sm.has_method("reset_layout"):
				sm.reset_layout()
			elif sm.has_method("reset_layout_defaults"):
				sm.reset_layout_defaults()
	)
	h.add_child(rst)

	var done := Button.new()
	done.text = "ГОТОВО"
	_style_button(
		done,
		_make_glass_style(Color(0.12, 0.72, 0.34, 0.92), Color(1, 1, 1, 0.40), 8, 1),
		_make_glass_style(Color(0.18, 0.84, 0.42, 0.96), Color(1, 1, 1, 0.65), 8, 1)
	)
	done.pressed.connect(func() -> void:
		_edit_mode = false
		_drag_touch_id = -1
		_drag_target = null
		_edit_banner_wrap.visible = false
		_save_settings()
		_apply_layout_and_mode()
		_open_settings()
	)
	h.add_child(done)


func _build_countdown_overlay() -> void:
	_countdown_overlay = CenterContainer.new()
	_countdown_overlay.visible = false
	_countdown_overlay.set_anchors_preset(Control.PRESET_FULL_RECT)
	_countdown_overlay.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(_countdown_overlay)

	var gantry := PanelContainer.new()
	gantry.add_theme_stylebox_override("panel", _make_glass_style(Color(0.05, 0.07, 0.11, 0.86), Color(1.0, 1.0, 1.0, 0.22), 18, 2))
	gantry.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_countdown_overlay.add_child(gantry)

	var m := MarginContainer.new()
	m.add_theme_constant_override("margin_left", 26)
	m.add_theme_constant_override("margin_right", 26)
	m.add_theme_constant_override("margin_top", 18)
	m.add_theme_constant_override("margin_bottom", 18)
	m.mouse_filter = Control.MOUSE_FILTER_IGNORE
	gantry.add_child(m)

	var vb := VBoxContainer.new()
	vb.add_theme_constant_override("separation", 12)
	vb.alignment = BoxContainer.ALIGNMENT_CENTER
	vb.mouse_filter = Control.MOUSE_FILTER_IGNORE
	m.add_child(vb)

	var lamps_row := HBoxContainer.new()
	lamps_row.add_theme_constant_override("separation", 18)
	lamps_row.alignment = BoxContainer.ALIGNMENT_CENTER
	lamps_row.mouse_filter = Control.MOUSE_FILTER_IGNORE
	vb.add_child(lamps_row)

	_countdown_lamps.clear()
	_countdown_lamp_sbs.clear()
	for i in range(3):
		var lamp := Panel.new()
		lamp.custom_minimum_size = Vector2(54, 54)
		var lsb := _make_glass_style(Color(0.16, 0.08, 0.08, 0.92), Color(0.35, 0.22, 0.22, 0.60), 27, 3)
		lamp.add_theme_stylebox_override("panel", lsb)
		lamp.mouse_filter = Control.MOUSE_FILTER_IGNORE
		lamps_row.add_child(lamp)
		_countdown_lamps.append(lamp)
		_countdown_lamp_sbs.append(lsb)

	_countdown_lbl = Label.new()
	_countdown_lbl.text = "3"
	_countdown_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_countdown_lbl.add_theme_font_size_override("font_size", 32)
	_countdown_lbl.add_theme_color_override("font_color", Color(1.0, 0.90, 0.86))
	_countdown_lbl.mouse_filter = Control.MOUSE_FILTER_IGNORE
	vb.add_child(_countdown_lbl)


func _build_settings_overlay() -> void:
	_settings_overlay = ColorRect.new()
	_settings_overlay.visible = false
	_settings_overlay.set_anchors_preset(Control.PRESET_FULL_RECT)
	_settings_overlay.color = Color(0.02, 0.04, 0.07, 0.72)
	_settings_overlay.mouse_filter = Control.MOUSE_FILTER_STOP
	add_child(_settings_overlay)

	var center := CenterContainer.new()
	center.set_anchors_preset(Control.PRESET_FULL_RECT)
	center.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_settings_overlay.add_child(center)

	var card := PanelContainer.new()
	card.add_theme_stylebox_override("panel", _make_glass_style(Color(0.08, 0.11, 0.16, 0.96), Color(0.22, 0.80, 1.0, 0.50), 16, 2))
	card.custom_minimum_size = Vector2(540, 0)
	center.add_child(card)

	var m := MarginContainer.new()
	m.add_theme_constant_override("margin_left", 22)
	m.add_theme_constant_override("margin_right", 22)
	m.add_theme_constant_override("margin_top", 14)
	m.add_theme_constant_override("margin_bottom", 14)
	card.add_child(m)

	var vb := VBoxContainer.new()
	vb.add_theme_constant_override("separation", 8)
	m.add_child(vb)

	var title := Label.new()
	title.text = "ПАУЗА И НАСТРОЙКИ"
	title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	title.add_theme_font_size_override("font_size", 20)
	vb.add_child(title)

	var mode_lbl := Label.new()
	mode_lbl.text = "РЕЖИМ РУЛЕНИЯ"
	mode_lbl.add_theme_font_size_override("font_size", 12)
	mode_lbl.add_theme_color_override("font_color", Color(0.22, 0.82, 1.0))
	vb.add_child(mode_lbl)

	var mode_row := HBoxContainer.new()
	mode_row.add_theme_constant_override("separation", 10)
	vb.add_child(mode_row)

	_gyro_btn = Button.new()
	_gyro_btn.text = "ГИРОСКОП"
	_gyro_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_gyro_btn.custom_minimum_size = Vector2(0, 40)
	_gyro_btn.pressed.connect(func() -> void: _set_steer_mode(0))
	mode_row.add_child(_gyro_btn)

	_slider_btn = Button.new()
	_slider_btn.text = "ГОРИЗ. СЛАЙДЕР"
	_slider_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_slider_btn.custom_minimum_size = Vector2(0, 40)
	_slider_btn.pressed.connect(func() -> void: _set_steer_mode(1))
	mode_row.add_child(_slider_btn)

	var btn_idle_sb := _make_glass_style(Color(0.13, 0.17, 0.24, 0.90), Color(1, 1, 1, 0.20), 10, 1)
	var btn_press_sb := _make_glass_style(Color(0.22, 0.28, 0.38, 0.96), Color(0.65, 0.90, 1.0, 0.65), 10, 1)

	# --- Выбор количества кругов ---
	var laps_row := HBoxContainer.new()
	laps_row.add_theme_constant_override("separation", 10)
	vb.add_child(laps_row)

	var laps_t := Label.new()
	laps_t.text = "Количество кругов:"
	laps_t.custom_minimum_size = Vector2(180, 0)
	laps_row.add_child(laps_t)

	var laps_minus_btn := Button.new()
	laps_minus_btn.text = "−"
	laps_minus_btn.custom_minimum_size = Vector2(46, 36)
	laps_minus_btn.add_theme_font_size_override("font_size", 20)
	_style_button(laps_minus_btn, btn_idle_sb, btn_press_sb)
	laps_minus_btn.pressed.connect(func() -> void: _change_lap_count(-1))
	laps_row.add_child(laps_minus_btn)

	_laps_val_lbl = Label.new()
	_laps_val_lbl.text = "5"
	_laps_val_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	_laps_val_lbl.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_laps_val_lbl.add_theme_font_size_override("font_size", 18)
	laps_row.add_child(_laps_val_lbl)

	var laps_plus_btn := Button.new()
	laps_plus_btn.text = "+"
	laps_plus_btn.custom_minimum_size = Vector2(46, 36)
	laps_plus_btn.add_theme_font_size_override("font_size", 20)
	_style_button(laps_plus_btn, btn_idle_sb, btn_press_sb)
	laps_plus_btn.pressed.connect(func() -> void: _change_lap_count(1))
	laps_row.add_child(laps_plus_btn)

	_gyro_opts_box = VBoxContainer.new()
	_gyro_opts_box.add_theme_constant_override("separation", 8)
	vb.add_child(_gyro_opts_box)

	var sens_row := HBoxContainer.new()
	sens_row.add_theme_constant_override("separation", 12)
	_gyro_opts_box.add_child(sens_row)
	var sens_t := Label.new()
	sens_t.text = "Чувств. наклона:"
	sens_t.custom_minimum_size = Vector2(150, 0)
	sens_row.add_child(sens_t)
	_sens_slider = HSlider.new()
	_sens_slider.min_value = 0.6
	_sens_slider.max_value = 3.0
	_sens_slider.step = 0.1
	_sens_slider.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_sens_slider.value_changed.connect(func(v: float) -> void:
		var sm = get_node_or_null("/root/SettingsManager")
		if sm != null:
			sm.steer_sensitivity = v
		_sens_val_lbl.text = "%.1f" % v
	)
	_sens_slider.drag_ended.connect(func(changed: bool) -> void:
		if changed:
			_save_settings()
	)
	sens_row.add_child(_sens_slider)
	_sens_val_lbl = Label.new()
	_sens_val_lbl.custom_minimum_size = Vector2(46, 0)
	_sens_val_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	sens_row.add_child(_sens_val_lbl)

	var g_row := HBoxContainer.new()
	g_row.add_theme_constant_override("separation", 10)
	_gyro_opts_box.add_child(g_row)

	var cal_btn := Button.new()
	cal_btn.text = "КАЛИБРОВАТЬ ЦЕНТР"
	cal_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	cal_btn.custom_minimum_size = Vector2(0, 36)
	_style_button(cal_btn, btn_idle_sb, btn_press_sb)
	cal_btn.pressed.connect(func() -> void:
		if kart != null:
			kart.call("calibrate_gyro")
	)
	g_row.add_child(cal_btn)

	_gyro_inv_btn = Button.new()
	_gyro_inv_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_gyro_inv_btn.custom_minimum_size = Vector2(0, 36)
	_style_button(_gyro_inv_btn, btn_idle_sb, btn_press_sb)
	_gyro_inv_btn.pressed.connect(func() -> void:
		var sm = get_node_or_null("/root/SettingsManager")
		if sm != null:
			sm.gyro_invert = not sm.gyro_invert
			sm.save_settings()
		_refresh_settings_ui()
	)
	g_row.add_child(_gyro_inv_btn)

	var gas_row: Dictionary = _add_scale_row(vb, "Размер ГАЗ:", 0.6, 1.6, func(v: float) -> void:
		var sm = get_node_or_null("/root/SettingsManager")
		if sm != null:
			sm.gas_scale = v
		_gas_size_val_lbl.text = "%.2f×" % v
		_apply_layout_and_mode()
	)
	_gas_size_slider = gas_row["slider"] as HSlider
	_gas_size_val_lbl = gas_row["val_lbl"] as Label

	var brake_row: Dictionary = _add_scale_row(vb, "Размер ТОРМОЗ:", 0.6, 1.6, func(v: float) -> void:
		var sm = get_node_or_null("/root/SettingsManager")
		if sm != null:
			sm.brake_scale = v
		_brake_size_val_lbl.text = "%.2f×" % v
		_apply_layout_and_mode()
	)
	_brake_size_slider = brake_row["slider"] as HSlider
	_brake_size_val_lbl = brake_row["val_lbl"] as Label

	var sld_row: Dictionary = _add_scale_row(vb, "Размер СЛАЙДЕР:", 0.7, 1.4, func(v: float) -> void:
		var sm = get_node_or_null("/root/SettingsManager")
		if sm != null:
			sm.slider_scale = v
		_slider_size_val_lbl.text = "%.2f×" % v
		_apply_layout_and_mode()
	)
	_slider_size_row = sld_row["row"] as HBoxContainer
	_slider_size_slider = sld_row["slider"] as HSlider
	_slider_size_val_lbl = sld_row["val_lbl"] as Label

	var layout_row := HBoxContainer.new()
	layout_row.add_theme_constant_override("separation", 10)
	vb.add_child(layout_row)

	var drag_btn := Button.new()
	drag_btn.text = "НАСТРОИТЬ ПОЗИЦИИ"
	drag_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	drag_btn.custom_minimum_size = Vector2(0, 38)
	_style_button(drag_btn, btn_idle_sb, btn_press_sb)
	drag_btn.pressed.connect(_enter_layout_edit_mode)
	layout_row.add_child(drag_btn)

	var swap_btn := Button.new()
	swap_btn.text = "ПОМЕНЯТЬ L ↔ R"
	swap_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	swap_btn.custom_minimum_size = Vector2(0, 38)
	_style_button(swap_btn, btn_idle_sb, btn_press_sb)
	swap_btn.pressed.connect(func() -> void:
		var sm = get_node_or_null("/root/SettingsManager")
		if sm != null and sm.has_method("swap_pedals_lr"):
			sm.swap_pedals_lr()
	)
	layout_row.add_child(swap_btn)

	var bot_row := HBoxContainer.new()
	bot_row.add_theme_constant_override("separation", 10)
	vb.add_child(bot_row)

	_sound_btn = Button.new()
	_sound_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_sound_btn.custom_minimum_size = Vector2(0, 40)
	_style_button(_sound_btn, btn_idle_sb, btn_press_sb)
	_sound_btn.pressed.connect(func() -> void:
		var sm = get_node_or_null("/root/SettingsManager")
		if sm != null:
			sm.sound_enabled = not sm.sound_enabled
			sm.save_settings()
		_refresh_settings_ui()
	)
	bot_row.add_child(_sound_btn)

	var restart_btn := Button.new()
	restart_btn.text = "ЗАНОВО"
	restart_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	restart_btn.custom_minimum_size = Vector2(0, 40)
	_style_button(restart_btn, btn_idle_sb, btn_press_sb)
	restart_btn.pressed.connect(_restart_race)
	bot_row.add_child(restart_btn)

	_resume_btn = Button.new()
	_resume_btn.text = "СТАРТ" if not _race_has_started else "ПРОДОЛЖИТЬ"
	_resume_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	_resume_btn.custom_minimum_size = Vector2(0, 40)
	_style_button(
		_resume_btn,
		_make_glass_style(Color(0.10, 0.72, 0.34, 0.92), Color(1, 1, 1, 0.35), 10, 1),
		_make_glass_style(Color(0.16, 0.84, 0.42, 0.96), Color(1, 1, 1, 0.65), 10, 1)
	)
	_resume_btn.pressed.connect(_close_settings)
	bot_row.add_child(_resume_btn)


func _change_lap_count(delta_laps: int) -> void:
	var cur: int = _get_configured_lap_count()
	var next_val: int = clampi(cur + delta_laps, MIN_LAP_COUNT, MAX_LAP_COUNT)
	var sm = get_node_or_null("/root/SettingsManager")
	if sm != null:
		if sm.has_method("set_lap_count"):
			sm.call("set_lap_count", next_val, true)
		else:
			sm.set("lap_count", next_val)
			if sm.has_method("save_settings"):
				sm.save_settings()
	if lap_timer != null:
		if lap_timer.has_method("set_total_laps"):
			lap_timer.call("set_total_laps", next_val)
		else:
			lap_timer.set("total_laps", next_val)
	if _laps_val_lbl != null:
		_laps_val_lbl.text = str(next_val)


func _get_configured_lap_count() -> int:
	var sm = get_node_or_null("/root/SettingsManager")
	if sm != null:
		if sm.has_method("get_lap_count"):
			return clampi(int(sm.call("get_lap_count")), MIN_LAP_COUNT, MAX_LAP_COUNT)
		var v: Variant = sm.get("lap_count")
		if v != null:
			return clampi(int(v), MIN_LAP_COUNT, MAX_LAP_COUNT)
	if lap_timer != null:
		var tv: Variant = lap_timer.get("total_laps")
		if tv != null:
			return clampi(int(tv), MIN_LAP_COUNT, MAX_LAP_COUNT)
	return 5


func _add_scale_row(parent: Node, label_text: String, min_v: float, max_v: float, cb: Callable) -> Dictionary:
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 12)
	parent.add_child(row)
	var lbl := Label.new()
	lbl.text = label_text
	lbl.custom_minimum_size = Vector2(150, 0)
	row.add_child(lbl)
	var sld := HSlider.new()
	sld.min_value = min_v
	sld.max_value = max_v
	sld.step = 0.05
	sld.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	sld.value_changed.connect(cb)
	sld.drag_ended.connect(func(changed: bool) -> void:
		if changed:
			_save_settings()
	)
	row.add_child(sld)
	var val_lbl := Label.new()
	val_lbl.custom_minimum_size = Vector2(46, 0)
	val_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
	row.add_child(val_lbl)
	return {"row": row, "slider": sld, "val_lbl": val_lbl}


func _build_finish_overlay() -> void:
	_finish_overlay = ColorRect.new()
	_finish_overlay.visible = false
	_finish_overlay.set_anchors_preset(Control.PRESET_FULL_RECT)
	_finish_overlay.color = Color(0.02, 0.04, 0.07, 0.78)
	_finish_overlay.mouse_filter = Control.MOUSE_FILTER_STOP
	add_child(_finish_overlay)

	var center := CenterContainer.new()
	center.set_anchors_preset(Control.PRESET_FULL_RECT)
	center.mouse_filter = Control.MOUSE_FILTER_IGNORE
	_finish_overlay.add_child(center)

	var card := PanelContainer.new()
	card.add_theme_stylebox_override("panel", _make_glass_style(Color(0.08, 0.11, 0.16, 0.96), Color(0.18, 0.88, 0.42, 0.7), 16, 2))
	card.custom_minimum_size = Vector2(600, 0)
	center.add_child(card)

	var m := MarginContainer.new()
	m.add_theme_constant_override("margin_left", 24)
	m.add_theme_constant_override("margin_right", 24)
	m.add_theme_constant_override("margin_top", 20)
	m.add_theme_constant_override("margin_bottom", 20)
	card.add_child(m)

	var vb := VBoxContainer.new()
	vb.add_theme_constant_override("separation", 12)
	m.add_child(vb)

	var t := Label.new()
	t.text = "ФИНИШ!"
	t.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	t.add_theme_font_size_override("font_size", 30)
	vb.add_child(t)

	# Заголовок таблицы
	var hdr_panel := PanelContainer.new()
	hdr_panel.add_theme_stylebox_override("panel", _make_glass_style(Color(0.12, 0.16, 0.23, 0.92), Color(1, 1, 1, 0.12), 8, 1))
	vb.add_child(hdr_panel)

	var hdr_m := MarginContainer.new()
	hdr_m.add_theme_constant_override("margin_left", 14)
	hdr_m.add_theme_constant_override("margin_right", 14)
	hdr_m.add_theme_constant_override("margin_top", 7)
	hdr_m.add_theme_constant_override("margin_bottom", 7)
	hdr_panel.add_child(hdr_m)

	var hdr := HBoxContainer.new()
	hdr.add_theme_constant_override("separation", 8)
	hdr_m.add_child(hdr)

	hdr.add_child(_make_table_cell("ПОЗ.", 56.0, HORIZONTAL_ALIGNMENT_CENTER, 13, Color(0.55, 0.78, 0.96)))
	hdr.add_child(_make_table_cell("ПИЛОТ", 120.0, HORIZONTAL_ALIGNMENT_LEFT, 13, Color(0.55, 0.78, 0.96)))
	hdr.add_child(_make_table_cell("ОБЩЕЕ ВРЕМЯ", 160.0, HORIZONTAL_ALIGNMENT_RIGHT, 13, Color(0.55, 0.78, 0.96)))
	hdr.add_child(_make_table_cell("ЛУЧШ. КРУГ", 160.0, HORIZONTAL_ALIGNMENT_RIGHT, 13, Color(0.55, 0.78, 0.96)))

	_finish_rows_box = VBoxContainer.new()
	_finish_rows_box.add_theme_constant_override("separation", 6)
	vb.add_child(_finish_rows_box)

	var again := Button.new()
	again.text = "НОВЫЙ ЗАЕЗД"
	again.custom_minimum_size = Vector2(0, 46)
	_style_button(
		again,
		_make_glass_style(Color(0.12, 0.74, 0.36, 0.92), Color(1, 1, 1, 0.40), 10, 1),
		_make_glass_style(Color(0.18, 0.86, 0.44, 0.96), Color(1, 1, 1, 0.65), 10, 1)
	)
	again.pressed.connect(_restart_race)
	vb.add_child(again)


func _make_table_cell(text: String, min_w: float, align: HorizontalAlignment, font_sz: int, col: Color) -> Label:
	var l := Label.new()
	l.text = text
	l.custom_minimum_size = Vector2(min_w, 0)
	l.horizontal_alignment = align
	l.add_theme_font_size_override("font_size", font_sz)
	l.add_theme_color_override("font_color", col)
	if min_w <= 0.0:
		l.size_flags_horizontal = Control.SIZE_EXPAND_FILL
	return l


func _format_table_time(sec: float) -> String:
	if sec <= 0.0 or not is_finite(sec):
		return "--:--.--"
	if lap_timer != null and lap_timer.has_method("format_time"):
		return str(lap_timer.call("format_time", sec))
	var total_cs: int = maxi(0, roundi(sec * 100.0))
	var mins: int = total_cs / 6000
	var rem_cs: int = total_cs % 6000
	var secs: int = rem_cs / 100
	var cs: int = rem_cs % 100
	return "%02d:%02d.%02d" % [mins, secs, cs]


func _populate_finish_table(rows: Array) -> void:
	for ch in _finish_rows_box.get_children():
		ch.queue_free()

	var sorted_rows: Array = rows.duplicate()
	sorted_rows.sort_custom(func(a: Variant, b: Variant) -> bool:
		var da: Dictionary = a if a is Dictionary else {}
		var db: Dictionary = b if b is Dictionary else {}
		var pa: int = int(da.get("pos", 99))
		var pb: int = int(db.get("pos", 99))
		if pa != pb:
			return pa < pb
		return float(da.get("total_time", 999999.0)) < float(db.get("total_time", 999999.0))
	)

	for i in range(sorted_rows.size()):
		var r: Dictionary = sorted_rows[i] if sorted_rows[i] is Dictionary else {}
		var is_player: bool = bool(r.get("is_player", false))
		var pos_val: int = int(r.get("pos", i + 1))
		var pilot_name: String = str(r.get("name", "ИИ"))
		var total_t: float = float(r.get("total_time", 0.0))
		var best_t: float = float(r.get("best_lap", 0.0))

		var row_panel := PanelContainer.new()
		var bg := Color(0.10, 0.34, 0.24, 0.88) if is_player else Color(0.11, 0.14, 0.20, 0.78)
		var border := Color(0.28, 0.92, 0.56, 0.72) if is_player else Color(1, 1, 1, 0.10)
		row_panel.add_theme_stylebox_override("panel", _make_glass_style(bg, border, 8, 1))
		_finish_rows_box.add_child(row_panel)

		var rm := MarginContainer.new()
		rm.add_theme_constant_override("margin_left", 14)
		rm.add_theme_constant_override("margin_right", 14)
		rm.add_theme_constant_override("margin_top", 8)
		rm.add_theme_constant_override("margin_bottom", 8)
		row_panel.add_child(rm)

		var rh := HBoxContainer.new()
		rh.add_theme_constant_override("separation", 8)
		rm.add_child(rh)

		var txt_col := Color(0.86, 1.0, 0.90) if is_player else Color(0.92, 0.94, 0.98)
		var pos_col := Color(1.0, 0.84, 0.26) if pos_val == 1 else txt_col
		rh.add_child(_make_table_cell(str(pos_val), 56.0, HORIZONTAL_ALIGNMENT_CENTER, 17, pos_col))
		rh.add_child(_make_table_cell(pilot_name, 120.0, HORIZONTAL_ALIGNMENT_LEFT, 17, txt_col))
		rh.add_child(_make_table_cell(_format_table_time(total_t), 160.0, HORIZONTAL_ALIGNMENT_RIGHT, 17, txt_col))
		rh.add_child(_make_table_cell(_format_table_time(best_t), 160.0, HORIZONTAL_ALIGNMENT_RIGHT, 17, txt_col))


func _build_fallback_finish_rows(best_lap: float) -> Array:
	var total_t: float = 0.0
	if lap_timer != null:
		var tv: Variant = lap_timer.get("total_race_time")
		if tv != null:
			total_t = float(tv)
	return [
		{"pos": 1, "name": "ВЫ", "total_time": total_t, "best_lap": best_lap, "is_player": true},
		{"pos": 2, "name": "ИИ 1", "total_time": 0.0, "best_lap": 0.0, "is_player": false},
		{"pos": 3, "name": "ИИ 2", "total_time": 0.0, "best_lap": 0.0, "is_player": false},
		{"pos": 4, "name": "ИИ 3", "total_time": 0.0, "best_lap": 0.0, "is_player": false},
	]


func _save_settings() -> void:
	var sm = get_node_or_null("/root/SettingsManager")
	if sm != null:
		sm.save_settings()


func _is_controls_blocked() -> bool:
	return (
		kart == null
		or _countdown_active
		or bool(kart.get("controls_paused"))
		or (_settings_overlay != null and _settings_overlay.visible)
		or (_finish_overlay != null and _finish_overlay.visible)
	)


func _release_pedal(is_gas: bool) -> void:
	if is_gas:
		_gas_touch_id = -1
		if kart != null:
			kart.set("touch_throttle", 0.0)
		if _gas_pad != null:
			_gas_pad.add_theme_stylebox_override("panel", _edit_pad_sb if _edit_mode else _gas_idle_sb)
	else:
		_brake_touch_id = -1
		if kart != null:
			kart.set("touch_brake", 0.0)
		if _brake_pad != null:
			_brake_pad.add_theme_stylebox_override("panel", _edit_pad_sb if _edit_mode else _brake_idle_sb)


func _release_slider() -> void:
	_slider_touch_id = -1
	if kart != null:
		kart.set("slider_steer_value", 0.0)
	if _slider_knob != null and _slider_knob_idle_sb != null:
		_slider_knob.add_theme_stylebox_override("panel", _slider_knob_idle_sb)
	_update_slider_knob_visual(0.0)


func _reset_active_inputs() -> void:
	_drag_touch_id = -1
	_drag_target = null
	_release_pedal(true)
	_release_pedal(false)
	_release_slider()


func _on_race_finished(best_lap: float) -> void:
	cancel_countdown()
	_reset_active_inputs()
	if kart != null:
		kart.set("controls_paused", true)
	pause_toggled.emit(true)
	if _pending_finish_rows.is_empty():
		_populate_finish_table(_build_fallback_finish_rows(best_lap))
	else:
		_populate_finish_table(_pending_finish_rows)
	_finish_overlay.visible = true


func _set_steer_mode(mode: int) -> void:
	var sm = get_node_or_null("/root/SettingsManager")
	if sm != null:
		sm.steer_mode = mode
		sm.save_settings()
	_refresh_settings_ui()
	_apply_layout_and_mode()


func _open_settings() -> void:
	_reset_active_inputs()
	if kart != null:
		kart.set("controls_paused", true)
	pause_toggled.emit(true)
	_refresh_settings_ui()
	_settings_overlay.visible = true


func _close_settings() -> void:
	_save_settings()
	_settings_overlay.visible = false
	if not _finish_overlay.visible:
		if _countdown_active:
			return
		if not _race_has_started:
			start_countdown(start_countdown_seconds)
		else:
			if kart != null:
				kart.set("controls_paused", false)
			pause_toggled.emit(false)


func _enter_layout_edit_mode() -> void:
	_save_settings()
	_reset_active_inputs()
	_settings_overlay.visible = false
	_edit_mode = true
	_edit_banner_wrap.visible = true
	_apply_layout_and_mode()


func _restart_race() -> void:
	_reset_active_inputs()
	_pending_finish_rows.clear()
	_settings_overlay.visible = false
	_finish_overlay.visible = false
	if not restart_requested.get_connections().is_empty():
		restart_requested.emit()
	else:
		if lap_timer != null:
			lap_timer.call("reset_session")
		if kart != null:
			kart.call("reset_to_start")
	start_countdown(start_countdown_seconds)


func _refresh_settings_ui() -> void:
	var sm = get_node_or_null("/root/SettingsManager")
	if sm == null:
		return
	var active_sb := _make_glass_style(Color(0.14, 0.62, 0.88, 0.95), Color(0.50, 0.92, 1.0, 0.90), 10, 2)
	var active_press_sb := _make_glass_style(Color(0.22, 0.72, 0.96, 0.98), Color(0.85, 0.98, 1.0, 0.95), 10, 2)
	var idle_sb := _make_glass_style(Color(0.12, 0.15, 0.21, 0.85), Color(1, 1, 1, 0.18), 10, 1)
	var idle_press_sb := _make_glass_style(Color(0.20, 0.26, 0.34, 0.94), Color(0.65, 0.90, 1.0, 0.60), 10, 1)

	var mode: int = int(sm.steer_mode)
	_style_button(_gyro_btn, active_sb if mode == 0 else idle_sb, active_press_sb if mode == 0 else idle_press_sb)
	_style_button(_slider_btn, active_sb if mode == 1 else idle_sb, active_press_sb if mode == 1 else idle_press_sb)

	_gyro_opts_box.visible = (mode == 0)
	_slider_size_row.visible = (mode == 1)

	if _laps_val_lbl != null:
		_laps_val_lbl.text = str(_get_configured_lap_count())

	var sens: float = float(sm.steer_sensitivity)
	var gas_s: float = float(sm.gas_scale)
	var brake_s: float = float(sm.brake_scale)
	var sld_s: float = float(sm.slider_scale)

	_sens_slider.set_value_no_signal(sens)
	_sens_val_lbl.text = "%.1f" % sens
	_gas_size_slider.set_value_no_signal(gas_s)
	_gas_size_val_lbl.text = "%.2f×" % gas_s
	_brake_size_slider.set_value_no_signal(brake_s)
	_brake_size_val_lbl.text = "%.2f×" % brake_s
	_slider_size_slider.set_value_no_signal(sld_s)
	_slider_size_val_lbl.text = "%.2f×" % sld_s

	_gyro_inv_btn.text = "ИНВЕРСИЯ: ВКЛ" if bool(sm.gyro_invert) else "ИНВЕРСИЯ: ВЫКЛ"
	_sound_btn.text = "ЗВУК: ВКЛ" if bool(sm.sound_enabled) else "ЗВУК: ВЫКЛ"
	if _resume_btn != null:
		_resume_btn.text = "СТАРТ" if (not _race_has_started and not _countdown_active) else "ПРОДОЛЖИТЬ"


func _get_safe_area_size() -> Vector2:
	var vp: Vector2 = get_viewport().get_visible_rect().size
	var w: float = vp.x - _safe_root.offset_left + _safe_root.offset_right
	var h: float = vp.y - _safe_root.offset_top + _safe_root.offset_bottom
	if w < 10.0 or h < 10.0:
		return vp
	return Vector2(w, h)


func _clamp_pad_center(center: Vector2, pad_size: Vector2, area: Vector2, top_pad: float = 12.0) -> Vector2:
	var half: Vector2 = pad_size * 0.5
	var margin := 6.0
	var min_x: float = half.x + margin
	var max_x: float = area.x - half.x - margin
	var min_y: float = half.y + top_pad
	var max_y: float = area.y - half.y - margin
	var cx: float = area.x * 0.5 if min_x > max_x else clampf(center.x, min_x, max_x)
	var cy: float = area.y * 0.5 if min_y > max_y else clampf(center.y, min_y, max_y)
	return Vector2(cx, cy)


func _apply_safe_area() -> void:
	var vp: Vector2 = get_viewport().get_visible_rect().size
	var sa: Rect2i = DisplayServer.get_display_safe_area()
	var win_sz: Vector2i = DisplayServer.window_get_size()
	if win_sz.x > 0 and win_sz.y > 0 and sa.size.x > 0:
		var sx: float = vp.x / float(win_sz.x)
		var sy: float = vp.y / float(win_sz.y)
		_safe_root.offset_left = sa.position.x * sx
		_safe_root.offset_top = sa.position.y * sy
		_safe_root.offset_right = -maxf(0.0, float(win_sz.x - (sa.position.x + sa.size.x)) * sx)
		_safe_root.offset_bottom = -maxf(0.0, float(win_sz.y - (sa.position.y + sa.size.y)) * sy)
	_apply_layout_and_mode()


func _apply_layout_and_mode() -> void:
	var sm = get_node_or_null("/root/SettingsManager")
	if sm == null:
		return
	var area: Vector2 = _get_safe_area_size()
	var top_pad: float = 82.0 if _edit_mode else 12.0

	_gas_pad.size = BASE_PEDAL_SIZE * float(sm.gas_scale)
	_gas_pad.position = _clamp_pad_center(area * sm.gas_pos, _gas_pad.size, area, top_pad) - _gas_pad.size * 0.5

	_brake_pad.size = BASE_PEDAL_SIZE * float(sm.brake_scale)
	_brake_pad.position = _clamp_pad_center(area * sm.brake_pos, _brake_pad.size, area, top_pad) - _brake_pad.size * 0.5

	var sld_scale: float = float(sm.slider_scale)
	_slider_pad.size = BASE_SLIDER_SIZE * sld_scale
	_slider_pad.position = _clamp_pad_center(area * sm.slider_pos, _slider_pad.size, area, top_pad) - _slider_pad.size * 0.5
	var sld_rad: int = int(roundf(_slider_pad.size.y * 0.5))
	_slider_idle_sb.set_corner_radius_all(sld_rad)
	_slider_edit_sb.set_corner_radius_all(sld_rad)

	_slider_knob.size = Vector2(68.0 * sld_scale, maxf(24.0, _slider_pad.size.y - 16.0))
	var knob_rad: int = int(roundf(_slider_knob.size.y * 0.5))
	_slider_knob_idle_sb.set_corner_radius_all(knob_rad)
	_slider_knob_active_sb.set_corner_radius_all(knob_rad)
	_slider_knob.add_theme_stylebox_override("panel", _slider_knob_active_sb if _slider_touch_id != -1 else _slider_knob_idle_sb)
	_update_slider_knob_visual(0.0 if kart == null else float(kart.get("slider_steer_value")))

	if _edit_mode:
		_gas_pad.add_theme_stylebox_override("panel", _edit_pad_sb)
		_brake_pad.add_theme_stylebox_override("panel", _edit_pad_sb)
		_slider_pad.add_theme_stylebox_override("panel", _slider_edit_sb)
	else:
		_gas_pad.add_theme_stylebox_override("panel", _gas_active_sb if _gas_touch_id != -1 else _gas_idle_sb)
		_brake_pad.add_theme_stylebox_override("panel", _brake_active_sb if _brake_touch_id != -1 else _brake_idle_sb)
		_slider_pad.add_theme_stylebox_override("panel", _slider_idle_sb)

	var mode: int = int(sm.steer_mode)
	_slider_pad.visible = (mode == 1) or _edit_mode
	_tilt_indicator_bar.visible = (mode == 0)


func _on_pedal_input(ev: InputEvent, is_gas: bool) -> void:
	var pad: Panel = _gas_pad if is_gas else _brake_pad
	var prop: String = "touch_throttle" if is_gas else "touch_brake"
	var active_sb: StyleBoxFlat = _gas_active_sb if is_gas else _brake_active_sb

	if ev is InputEventScreenTouch:
		var st := ev as InputEventScreenTouch
		if st.pressed and not st.canceled:
			if _edit_mode:
				if _drag_touch_id == -1 or _drag_touch_id == MOUSE_POINTER_ID:
					_drag_touch_id = st.index
					_drag_target = pad
					_drag_start_global = pad.get_global_transform_with_canvas() * st.position
					_drag_start_center = pad.position + pad.size * 0.5
				return
			if _is_controls_blocked():
				return
			if is_gas:
				if _gas_touch_id == -1 or _gas_touch_id == MOUSE_POINTER_ID:
					_gas_touch_id = st.index
				else:
					return
			else:
				if _brake_touch_id == -1 or _brake_touch_id == MOUSE_POINTER_ID:
					_brake_touch_id = st.index
				else:
					return
			if kart != null:
				kart.set(prop, 1.0)
			pad.add_theme_stylebox_override("panel", active_sb)
		else:
			if _edit_mode and st.index == _drag_touch_id:
				_drag_touch_id = -1
				_drag_target = null
			elif is_gas and st.index == _gas_touch_id:
				_release_pedal(true)
			elif not is_gas and st.index == _brake_touch_id:
				_release_pedal(false)
		return

	if ev is InputEventMouseButton:
		var mb := ev as InputEventMouseButton
		if mb.button_index != MOUSE_BUTTON_LEFT:
			return
		if mb.pressed:
			if _edit_mode:
				if _drag_touch_id == -1:
					_drag_touch_id = MOUSE_POINTER_ID
					_drag_target = pad
					_drag_start_global = pad.get_global_transform_with_canvas() * mb.position
					_drag_start_center = pad.position + pad.size * 0.5
				return
			if _is_controls_blocked():
				return
			if is_gas:
				if _gas_touch_id == -1:
					_gas_touch_id = MOUSE_POINTER_ID
				else:
					return
			else:
				if _brake_touch_id == -1:
					_brake_touch_id = MOUSE_POINTER_ID
				else:
					return
			if kart != null:
				kart.set(prop, 1.0)
			pad.add_theme_stylebox_override("panel", active_sb)
		else:
			if _edit_mode and _drag_touch_id == MOUSE_POINTER_ID:
				_drag_touch_id = -1
				_drag_target = null
			elif is_gas and _gas_touch_id == MOUSE_POINTER_ID:
				_release_pedal(true)
			elif not is_gas and _brake_touch_id == MOUSE_POINTER_ID:
				_release_pedal(false)


func _on_slider_input(ev: InputEvent) -> void:
	if ev is InputEventScreenTouch:
		var st := ev as InputEventScreenTouch
		if st.pressed and not st.canceled:
			if _edit_mode:
				if _drag_touch_id == -1 or _drag_touch_id == MOUSE_POINTER_ID:
					_drag_touch_id = st.index
					_drag_target = _slider_pad
					_drag_start_global = _slider_pad.get_global_transform_with_canvas() * st.position
					_drag_start_center = _slider_pad.position + _slider_pad.size * 0.5
				return
			if _is_controls_blocked():
				return
			if _slider_touch_id == -1 or _slider_touch_id == MOUSE_POINTER_ID:
				_slider_touch_id = st.index
				if _slider_knob != null and _slider_knob_active_sb != null:
					_slider_knob.add_theme_stylebox_override("panel", _slider_knob_active_sb)
				_update_steer_from_local_x(st.position.x)
		else:
			if _edit_mode and st.index == _drag_touch_id:
				_drag_touch_id = -1
				_drag_target = null
			elif st.index == _slider_touch_id:
				_release_slider()
		return

	if ev is InputEventMouseButton:
		var mb := ev as InputEventMouseButton
		if mb.button_index != MOUSE_BUTTON_LEFT:
			return
		if mb.pressed:
			if _edit_mode:
				if _drag_touch_id == -1:
					_drag_touch_id = MOUSE_POINTER_ID
					_drag_target = _slider_pad
					_drag_start_global = _slider_pad.get_global_transform_with_canvas() * mb.position
					_drag_start_center = _slider_pad.position + _slider_pad.size * 0.5
				return
			if _is_controls_blocked():
				return
			if _slider_touch_id == -1:
				_slider_touch_id = MOUSE_POINTER_ID
				if _slider_knob != null and _slider_knob_active_sb != null:
					_slider_knob.add_theme_stylebox_override("panel", _slider_knob_active_sb)
				_update_steer_from_local_x(mb.position.x)
		else:
			if _edit_mode and _drag_touch_id == MOUSE_POINTER_ID:
				_drag_touch_id = -1
				_drag_target = null
			elif _slider_touch_id == MOUSE_POINTER_ID:
				_release_slider()


func _update_drag_from_global(global_pos: Vector2) -> void:
	if _drag_target == null:
		return
	var area: Vector2 = _get_safe_area_size()
	var delta_g: Vector2 = global_pos - _drag_start_global
	var new_center: Vector2 = _clamp_pad_center(_drag_start_center + delta_g, _drag_target.size, area, 82.0)
	_drag_target.position = new_center - _drag_target.size * 0.5

	var sm = get_node_or_null("/root/SettingsManager")
	if sm != null:
		var norm := Vector2(
			clampf(new_center.x / maxf(1.0, area.x), 0.0, 1.0),
			clampf(new_center.y / maxf(1.0, area.y), 0.0, 1.0)
		)
		if _drag_target == _gas_pad:
			sm.gas_pos = norm
		elif _drag_target == _brake_pad:
			sm.brake_pos = norm
		elif _drag_target == _slider_pad:
			sm.slider_pos = norm


func _update_steer_from_local_x(local_x: float) -> void:
	if _slider_pad == null:
		return
	var pad_w: float = _slider_pad.size.x
	var knob_w: float = _slider_knob.size.x if _slider_knob != null else 0.0
	var min_x: float = 8.0 + knob_w * 0.5
	var max_x: float = pad_w - 8.0 - knob_w * 0.5
	var raw: float = 0.0
	if max_x > min_x:
		raw = clampf(((local_x - min_x) / (max_x - min_x)) * 2.0 - 1.0, -1.0, 1.0)
	if absf(raw) < 0.04:
		raw = 0.0
	if kart != null:
		kart.set("slider_steer_value", raw)
	_update_slider_knob_visual(raw)


func _update_slider_knob_visual(steer_val: float) -> void:
	if _slider_pad == null or _slider_knob == null:
		return
	var pad_w: float = _slider_pad.size.x
	var pad_h: float = _slider_pad.size.y
	var knob_w: float = _slider_knob.size.x
	var knob_h: float = _slider_knob.size.y
	var t: float = clampf(steer_val, -1.0, 1.0) * 0.5 + 0.5
	var max_left: float = maxf(8.0, pad_w - knob_w - 8.0)
	_slider_knob.position = Vector2(
		lerpf(8.0, max_left, t),
		(pad_h - knob_h) * 0.5
	)
