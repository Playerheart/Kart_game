extends CanvasLayer

# Современный полупрозрачный HUD в стиле Real Racing 3:
# - Полный multi-touch на ГАЗ, ТОРМОЗ и горизонтальный слайдер руления
# - Меню настроек (Гироскоп <-> Слайдер, чувствительность, размеры педалей)
# - Интерактивное перетаскивание кнопок пальцем с сохранением в SettingsManager

var kart: CharacterBody3D
var lap_timer: Node

var _safe_root: Control
var _edit_mode: bool = false

# Телеметрия сверху (RR3 dark-glass)
var _lap_lbl: Label
var _time_lbl: Label
var _best_lbl: Label
var _delta_lbl: Label
var _speed_lbl: Label
var _tilt_indicator_bar: ColorRect
var _tilt_puck: ColorRect

# Педали и слайдер (multi-touch!)
var _gas_pad: Control
var _brake_pad: Control
var _slider_pad: Control
var _slider_knob: ColorRect

# Панели меню
var _settings_overlay: Control
var _edit_banner_wrap: CenterContainer
var _gyro_btn: Button
var _slider_btn: Button
var _sens_slider: HSlider
var _sens_val_lbl: Label
var _gas_size_slider: HSlider
var _brake_size_slider: HSlider
var _slider_size_slider: HSlider
var _gyro_inv_btn: Button
var _sound_btn: Button
var _gyro_opts_box: VBoxContainer
var _finish_overlay: Control
var _finish_time_lbl: Label

# Активные пальцы
var _gas_touch_id: int = -1
var _brake_touch_id: int = -1
var _slider_touch_id: int = -1
var _drag_target: Control = null
var _drag_touch_id: int = -1
var _drag_offset: Vector2 = Vector2.ZERO

const BASE_PEDAL_SIZE := Vector2(146, 152)
const BASE_SLIDER_SIZE := Vector2(360, 72)


func _ready() -> void:
    layer = 5
    process_mode = Node.PROCESS_MODE_ALWAYS
    _safe_root = Control.new()
    _safe_root.set_anchors_preset(Control.PRESET_FULL_RECT)
    _safe_root.mouse_filter = Control.MOUSE_FILTER_IGNORE
    add_child(_safe_root)

    _build_top_hud()
    _build_touch_controls()
    _build_edit_banner()
    _build_settings_overlay()
    _build_finish_overlay()

    var sm = get_node_or_null("/root/SettingsManager")
    if sm != null:
        sm.settings_changed.connect(_apply_layout_and_mode)
    if lap_timer != null:
        lap_timer.race_finished.connect(_on_race_finished)

    get_viewport().size_changed.connect(_apply_safe_area)
    _apply_safe_area()
    call_deferred("_apply_layout_and_mode")


func _make_glass_style(bg: Color, border: Color, radius: int = 12, border_w: int = 2) -> StyleBoxFlat:
    var sb := StyleBoxFlat.new()
    sb.bg_color = bg
    sb.border_color = border
    sb.set_border_width_all(border_w)
    sb.set_corner_radius_all(radius)
    return sb


func _build_top_hud() -> void:
    var left_panel := PanelContainer.new()
    left_panel.name = "LeftHUD"
    left_panel.position = Vector2(14, 14)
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
    _speed_lbl.add_theme_font_size_override("font_size", 24)
    sm.add_child(_speed_lbl)

    var pause_btn := Button.new()
    pause_btn.text = "II"
    pause_btn.custom_minimum_size = Vector2(54, 48)
    pause_btn.add_theme_font_size_override("font_size", 20)
    pause_btn.add_theme_stylebox_override("normal", _make_glass_style(Color(0.08, 0.10, 0.15, 0.78), Color(1, 1, 1, 0.24), 10, 1))
    pause_btn.add_theme_stylebox_override("pressed", _make_glass_style(Color(0.85, 0.14, 0.16, 0.85), Color(1, 1, 1, 0.5), 10, 1))
    pause_btn.pressed.connect(_open_settings)
    right_row.add_child(pause_btn)

    _tilt_indicator_bar = ColorRect.new()
    _tilt_indicator_bar.color = Color(0.08, 0.10, 0.14, 0.55)
    _tilt_indicator_bar.anchor_left = 0.5
    _tilt_indicator_bar.anchor_right = 0.5
    _tilt_indicator_bar.anchor_top = 0.0
    _tilt_indicator_bar.anchor_bottom = 0.0
    _tilt_indicator_bar.offset_left = -90.0
    _tilt_indicator_bar.offset_right = 90.0
    _tilt_indicator_bar.offset_top = 22.0
    _tilt_indicator_bar.offset_bottom = 28.0
    _tilt_indicator_bar.mouse_filter = Control.MOUSE_FILTER_IGNORE
    _safe_root.add_child(_tilt_indicator_bar)

    _tilt_puck = ColorRect.new()
    _tilt_puck.size = Vector2(16, 12)
    _tilt_puck.position = Vector2(82, -3)
    _tilt_puck.color = Color(0.18, 0.82, 1.0)
    _tilt_puck.mouse_filter = Control.MOUSE_FILTER_IGNORE
    _tilt_indicator_bar.add_child(_tilt_puck)


func _build_touch_controls() -> void:
    _brake_pad = _create_pedal_pad("ТОРМОЗ", Color(0.88, 0.18, 0.20, 0.30), Color(0.96, 0.28, 0.28, 0.72))
    _brake_pad.gui_input.connect(func(ev: InputEvent) -> void: _on_pedal_input(ev, false))
    _safe_root.add_child(_brake_pad)

    _gas_pad = _create_pedal_pad("ГАЗ", Color(0.10, 0.78, 0.36, 0.30), Color(0.22, 0.94, 0.52, 0.72))
    _gas_pad.gui_input.connect(func(ev: InputEvent) -> void: _on_pedal_input(ev, true))
    _safe_root.add_child(_gas_pad)

    _slider_pad = Panel.new()
    _slider_pad.size = BASE_SLIDER_SIZE
    _slider_pad.add_theme_stylebox_override("panel", _make_glass_style(Color(0.05, 0.08, 0.12, 0.54), Color(0.22, 0.82, 1.0, 0.55), 36, 2))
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

    _slider_knob = ColorRect.new()
    _slider_knob.size = Vector2(68, 52)
    _slider_knob.color = Color(0.18, 0.80, 1.0, 0.82)
    _slider_knob.mouse_filter = Control.MOUSE_FILTER_IGNORE
    _slider_pad.add_child(_slider_knob)
    _update_slider_knob_visual(0.0)


func _create_pedal_pad(title: String, bg: Color, border: Color) -> Panel:
    var p := Panel.new()
    p.size = BASE_PEDAL_SIZE
    p.add_theme_stylebox_override("panel", _make_glass_style(bg, border, 18, 2))
    p.mouse_filter = Control.MOUSE_FILTER_STOP

    var lbl := Label.new()
    lbl.text = title
    lbl.set_anchors_preset(Control.PRESET_FULL_RECT)
    lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    lbl.vertical_alignment = VERTICAL_ALIGNMENT_CENTER
    lbl.add_theme_font_size_override("font_size", 22)
    lbl.add_theme_color_override("font_color", Color(1, 1, 1, 0.92))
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
    rst.pressed.connect(func() -> void:
        var sm = get_node_or_null("/root/SettingsManager")
        if sm != null:
            sm.reset_layout()
    )
    h.add_child(rst)

    var done := Button.new()
    done.text = "ГОТОВО"
    done.add_theme_stylebox_override("normal", _make_glass_style(Color(0.12, 0.72, 0.34, 0.9), Color(1, 1, 1, 0.4), 8, 1))
    done.pressed.connect(func() -> void:
        _edit_mode = false
        _edit_banner_wrap.visible = false
        var sm = get_node_or_null("/root/SettingsManager")
        if sm != null:
            sm.save_settings()
        _open_settings()
    )
    h.add_child(done)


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
    card.custom_minimum_size = Vector2(560, 0)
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

    var title := Label.new()
    title.text = "ПАУЗА И НАСТРОЙКИ"
    title.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    title.add_theme_font_size_override("font_size", 24)
    vb.add_child(title)

    var mode_lbl := Label.new()
    mode_lbl.text = "РЕЖИМ РУЛЕНИЯ"
    mode_lbl.add_theme_font_size_override("font_size", 13)
    mode_lbl.add_theme_color_override("font_color", Color(0.22, 0.82, 1.0))
    vb.add_child(mode_lbl)

    var mode_row := HBoxContainer.new()
    mode_row.add_theme_constant_override("separation", 10)
    vb.add_child(mode_row)

    _gyro_btn = Button.new()
    _gyro_btn.text = "ГИРОСКОП"
    _gyro_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _gyro_btn.custom_minimum_size = Vector2(0, 44)
    _gyro_btn.pressed.connect(func() -> void: _set_steer_mode(0))
    mode_row.add_child(_gyro_btn)

    _slider_btn = Button.new()
    _slider_btn.text = "ГОРИЗ. СЛАЙДЕР"
    _slider_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _slider_btn.custom_minimum_size = Vector2(0, 44)
    _slider_btn.pressed.connect(func() -> void: _set_steer_mode(1))
    mode_row.add_child(_slider_btn)

    var sens_row := HBoxContainer.new()
    sens_row.add_theme_constant_override("separation", 12)
    vb.add_child(sens_row)
    var sens_t := Label.new()
    sens_t.text = "Чувствительность:"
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
            sm.save_settings()
        _sens_val_lbl.text = "%.1f" % v
    )
    sens_row.add_child(_sens_slider)
    _sens_val_lbl = Label.new()
    _sens_val_lbl.custom_minimum_size = Vector2(36, 0)
    sens_row.add_child(_sens_val_lbl)

    _gyro_opts_box = VBoxContainer.new()
    vb.add_child(_gyro_opts_box)
    var g_row := HBoxContainer.new()
    g_row.add_theme_constant_override("separation", 10)
    _gyro_opts_box.add_child(g_row)

    var cal_btn := Button.new()
    cal_btn.text = "КАЛИБРОВАТЬ ЦЕНТР"
    cal_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    cal_btn.pressed.connect(func() -> void:
        if kart != null:
            kart.call("calibrate_gyro")
    )
    g_row.add_child(cal_btn)

    _gyro_inv_btn = Button.new()
    _gyro_inv_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _gyro_inv_btn.pressed.connect(func() -> void:
        var sm = get_node_or_null("/root/SettingsManager")
        if sm != null:
            sm.gyro_invert = not sm.gyro_invert
            sm.save_settings()
            _refresh_settings_ui()
    )
    g_row.add_child(_gyro_inv_btn)

    _gas_size_slider = _add_scale_row(vb, "Размер ГАЗ:", 0.6, 1.6, func(v: float) -> void:
        var sm = get_node_or_null("/root/SettingsManager")
        if sm != null:
            sm.gas_scale = v
            sm.save_settings()
            _apply_layout_and_mode()
    )
    _brake_size_slider = _add_scale_row(vb, "Размер ТОРМОЗ:", 0.6, 1.6, func(v: float) -> void:
        var sm = get_node_or_null("/root/SettingsManager")
        if sm != null:
            sm.brake_scale = v
            sm.save_settings()
            _apply_layout_and_mode()
    )
    _slider_size_slider = _add_scale_row(vb, "Размер СЛАЙДЕР:", 0.7, 1.4, func(v: float) -> void:
        var sm = get_node_or_null("/root/SettingsManager")
        if sm != null:
            sm.slider_scale = v
            sm.save_settings()
            _apply_layout_and_mode()
    )

    var layout_row := HBoxContainer.new()
    layout_row.add_theme_constant_override("separation", 10)
    vb.add_child(layout_row)

    var drag_btn := Button.new()
    drag_btn.text = "НАСТРОИТЬ ПОЗИЦИИ"
    drag_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    drag_btn.custom_minimum_size = Vector2(0, 42)
    drag_btn.pressed.connect(_enter_layout_edit_mode)
    layout_row.add_child(drag_btn)

    var swap_btn := Button.new()
    swap_btn.text = "ПОМЕНЯТЬ L ↔ R"
    swap_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    swap_btn.custom_minimum_size = Vector2(0, 42)
    swap_btn.pressed.connect(func() -> void:
        var sm = get_node_or_null("/root/SettingsManager")
        if sm != null:
            sm.swap_pedals_lr()
    )
    layout_row.add_child(swap_btn)

    var bot_row := HBoxContainer.new()
    bot_row.add_theme_constant_override("separation", 10)
    vb.add_child(bot_row)

    _sound_btn = Button.new()
    _sound_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    _sound_btn.custom_minimum_size = Vector2(0, 44)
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
    restart_btn.custom_minimum_size = Vector2(0, 44)
    restart_btn.pressed.connect(_restart_race)
    bot_row.add_child(restart_btn)

    var resume_btn := Button.new()
    resume_btn.text = "ПРОДОЛЖИТЬ"
    resume_btn.size_flags_horizontal = Control.SIZE_EXPAND_FILL
    resume_btn.custom_minimum_size = Vector2(0, 44)
    resume_btn.add_theme_stylebox_override("normal", _make_glass_style(Color(0.10, 0.72, 0.34, 0.92), Color(1, 1, 1, 0.35), 10, 1))
    resume_btn.pressed.connect(_close_settings)
    bot_row.add_child(resume_btn)


func _add_scale_row(parent: Node, label_text: String, min_v: float, max_v: float, cb: Callable) -> HSlider:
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
    row.add_child(sld)
    return sld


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
    card.custom_minimum_size = Vector2(400, 0)
    center.add_child(card)

    var m := MarginContainer.new()
    m.add_theme_constant_override("margin_left", 28)
    m.add_theme_constant_override("margin_right", 28)
    m.add_theme_constant_override("margin_top", 24)
    m.add_theme_constant_override("margin_bottom", 24)
    card.add_child(m)

    var vb := VBoxContainer.new()
    vb.add_theme_constant_override("separation", 16)
    m.add_child(vb)

    var t := Label.new()
    t.text = "ФИНИШ!"
    t.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    t.add_theme_font_size_override("font_size", 32)
    vb.add_child(t)

    _finish_time_lbl = Label.new()
    _finish_time_lbl.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
    _finish_time_lbl.add_theme_font_size_override("font_size", 22)
    vb.add_child(_finish_time_lbl)

    var again := Button.new()
    again.text = "НОВЫЙ ЗАЕЗД"
    again.custom_minimum_size = Vector2(0, 48)
    again.add_theme_stylebox_override("normal", _make_glass_style(Color(0.12, 0.74, 0.36, 0.92), Color(1, 1, 1, 0.4), 10, 1))
    again.pressed.connect(_restart_race)
    vb.add_child(again)


func _on_race_finished(best_lap: float) -> void:
    if kart != null:
        kart.set("controls_paused", true)
    _finish_time_lbl.text = "ЛУЧШИЙ КРУГ: %s" % str(lap_timer.call("format_time", best_lap))
    _finish_overlay.visible = true


func _set_steer_mode(mode: int) -> void:
    var sm = get_node_or_null("/root/SettingsManager")
    if sm != null:
        sm.steer_mode = mode
        sm.save_settings()
    _refresh_settings_ui()
    _apply_layout_and_mode()


func _open_settings() -> void:
    if kart != null:
        kart.set("controls_paused", true)
        kart.set("touch_throttle", 0.0)
        kart.set("touch_brake", 0.0)
        kart.set("slider_steer_value", 0.0)
    _gas_touch_id = -1
    _brake_touch_id = -1
    _slider_touch_id = -1
    _refresh_settings_ui()
    _settings_overlay.visible = true


func _close_settings() -> void:
    _settings_overlay.visible = false
    if kart != null and not _finish_overlay.visible:
        kart.set("controls_paused", false)


func _enter_layout_edit_mode() -> void:
    _settings_overlay.visible = false
    _edit_mode = true
    _edit_banner_wrap.visible = true
    _slider_pad.visible = true


func _restart_race() -> void:
    _settings_overlay.visible = false
    _finish_overlay.visible = false
    if lap_timer != null:
        lap_timer.call("reset_session")
    if kart != null:
        kart.call("reset_to_start")
        kart.set("controls_paused", false)


func _refresh_settings_ui() -> void:
    var sm = get_node_or_null("/root/SettingsManager")
    if sm == null:
        return
    var active_sb := _make_glass_style(Color(0.14, 0.62, 0.88, 0.95), Color(0.5, 0.92, 1.0, 0.9), 10, 2)
    var idle_sb := _make_glass_style(Color(0.12, 0.15, 0.21, 0.85), Color(1, 1, 1, 0.18), 10, 1)
    _gyro_btn.add_theme_stylebox_override("normal", active_sb if int(sm.steer_mode) == 0 else idle_sb)
    _slider_btn.add_theme_stylebox_override("normal", active_sb if int(sm.steer_mode) == 1 else idle_sb)
    _gyro_opts_box.visible = (int(sm.steer_mode) == 0)
    _sens_slider.set_value_no_signal(float(sm.steer_sensitivity))
    _sens_val_lbl.text = "%.1f" % float(sm.steer_sensitivity)
    _gas_size_slider.set_value_no_signal(float(sm.gas_scale))
    _brake_size_slider.set_value_no_signal(float(sm.brake_scale))
    _slider_size_slider.set_value_no_signal(float(sm.slider_scale))
    _gyro_inv_btn.text = "ИНВЕРСИЯ: ВКЛ" if bool(sm.gyro_invert) else "ИНВЕРСИЯ: ВЫКЛ"
    _sound_btn.text = "ЗВУК: ВКЛ" if bool(sm.sound_enabled) else "ЗВУК: ВЫКЛ"


func _get_safe_area_size() -> Vector2:
    var vp: Vector2 = get_viewport().get_visible_rect().size
    var w: float = vp.x - _safe_root.offset_left + _safe_root.offset_right
    var h: float = vp.y - _safe_root.offset_top + _safe_root.offset_bottom
    if w < 10.0 or h < 10.0:
        return vp
    return Vector2(w, h)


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

    _gas_pad.size = BASE_PEDAL_SIZE * float(sm.gas_scale)
    _gas_pad.position = area * sm.gas_pos - _gas_pad.size * 0.5

    _brake_pad.size = BASE_PEDAL_SIZE * float(sm.brake_scale)
    _brake_pad.position = area * sm.brake_pos - _brake_pad.size * 0.5

    _slider_pad.size = BASE_SLIDER_SIZE * float(sm.slider_scale)
    _slider_pad.position = area * sm.slider_pos - _slider_pad.size * 0.5
    _slider_knob.size = Vector2(68.0 * float(sm.slider_scale), _slider_pad.size.y - 16.0)
    _update_slider_knob_visual(0.0 if kart == null else float(kart.get("slider_steer_value")))

    var show_slider: bool = (int(sm.steer_mode) == 1) or _edit_mode
    _slider_pad.visible = show_slider
    _tilt_indicator_bar.visible = (int(sm.steer_mode) == 0)


func _on_pedal_input(ev: InputEvent, is_gas: bool) -> void:
    var pad: Control = _gas_pad if is_gas else _brake_pad
    if _edit_mode:
        _handle_drag_edit(ev, pad)
        return
    if kart == null:
        return

    if ev is InputEventScreenTouch:
        var tid: int = _gas_touch_id if is_gas else _brake_touch_id
        if ev.pressed and tid == -1:
            if is_gas:
                _gas_touch_id = ev.index
                kart.set("touch_throttle", 1.0)
            else:
                _brake_touch_id = ev.index
                kart.set("touch_brake", 1.0)
            pad.modulate = Color(1.18, 1.18, 1.18, 1.0)
        elif not ev.pressed and ev.index == tid:
            if is_gas:
                _gas_touch_id = -1
                kart.set("touch_throttle", 0.0)
            else:
                _brake_touch_id = -1
                kart.set("touch_brake", 0.0)
            pad.modulate = Color.WHITE


func _on_slider_input(ev: InputEvent) -> void:
    if _edit_mode:
        _handle_drag_edit(ev, _slider_pad)
        return
    if kart == null:
        return

    if ev is InputEventScreenTouch:
        if ev.pressed and _slider_touch_id == -1:
            _slider_touch_id = ev.index
            _update_steer_from_local_x(ev.position.x)
        elif not ev.pressed and ev.index == _slider_touch_id:
            _slider_touch_id = -1
            kart.set("slider_steer_value", 0.0)
            _update_slider_knob_visual(0.0)
    elif ev is InputEventScreenDrag and ev.index == _slider_touch_id:
        _update_steer_from_local_x(ev.position.x)


func _update_steer_from_local_x(local_x: float) -> void:
    var half_usable: float = maxf(10.0, (_slider_pad.size.x - _slider_knob.size.x) * 0.5)
    var centered: float = local_x - _slider_pad.size.x * 0.5
    var norm: float = clampf(centered / half_usable, -1.0, 1.0)
    kart.set("slider_steer_value", norm)
    _update_slider_knob_visual(norm)


func _update_slider_knob_visual(norm: float) -> void:
    if _slider_knob == null or _slider_pad == null:
        return
    var half_usable: float = maxf(10.0, (_slider_pad.size.x - _slider_knob.size.x) * 0.5)
    _slider_knob.position.x = _slider_pad.size.x * 0.5 - _slider_knob.size.x * 0.5 + norm * half_usable
    _slider_knob.position.y = (_slider_pad.size.y - _slider_knob.size.y) * 0.5


func _handle_drag_edit(ev: InputEvent, pad: Control) -> void:
    var sm = get_node_or_null("/root/SettingsManager")
    if sm == null:
        return
    var area: Vector2 = _get_safe_area_size()
    if ev is InputEventScreenTouch:
        if ev.pressed and _drag_touch_id == -1:
            _drag_touch_id = ev.index
            _drag_target = pad
            _drag_offset = ev.position
        elif not ev.pressed and ev.index == _drag_touch_id:
            _drag_touch_id = -1
            _drag_target = null
    elif ev is InputEventScreenDrag and ev.index == _drag_touch_id and _drag_target == pad:
        var new_center: Vector2 = pad.position + ev.position - _drag_offset + pad.size * 0.5
        var norm := Vector2(
            clampf(new_center.x / maxf(1.0, area.x), 0.06, 0.94),
            clampf(new_center.y / maxf(1.0, area.y), 0.16, 0.92)
        )
        if pad == _gas_pad:
            sm.gas_pos = norm
        elif pad == _brake_pad:
            sm.brake_pos = norm
        elif pad == _slider_pad:
            sm.slider_pos = Vector2(clampf(norm.x, 0.18, 0.82), clampf(norm.y, 0.22, 0.92))
        pad.position = area * (
            sm.gas_pos if pad == _gas_pad else (sm.brake_pos if pad == _brake_pad else sm.slider_pos)
        ) - pad.size * 0.5


func _process(_delta: float) -> void:
    if kart != null:
        _speed_lbl.text = "%02d KM/H" % roundi(float(kart.call("get_speed_kmh")))
        if _tilt_indicator_bar.visible:
            var s: float = float(kart.get("steer_input"))
            _tilt_puck.position.x = 82.0 + s * 80.0

    if lap_timer != null:
        _lap_lbl.text = "КРУГ %d / %d" % [int(lap_timer.current_lap), int(lap_timer.total_laps)]
        _time_lbl.text = str(lap_timer.call("format_time", lap_timer.current_lap_time))
        if float(lap_timer.best_lap_time) > 0.0:
            _best_lbl.text = "ЛУЧШ. %s" % str(lap_timer.call("format_time", lap_timer.best_lap_time))
        else:
            _best_lbl.text = "ЛУЧШ. --:--.--"
        if bool(lap_timer.has_delta_val):
            var d: float = float(lap_timer.last_delta)
            _delta_lbl.text = ("%.2f" % d) if d <= 0.0 else ("+%.2f" % d)
            _delta_lbl.add_theme_color_override("font_color", Color(0.18, 0.94, 0.42) if d <= 0.0 else Color(0.96, 0.28, 0.28))
        else:
            _delta_lbl.text = ""
