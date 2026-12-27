extends CharacterBody3D

signal wall_hit(intensity: float)

# Характеристики (динамичный крытый карт ~68 км/ч, яркий контроль заноса)
@export var max_speed: float = 19.5
@export var acceleration: float = 13.5
@export var brake_force: float = 21.0
@export var steering_speed: float = 2.65
@export var lateral_grip: float = 7.4
@export var drag_coeff: float = 0.016
@export var max_wheel_angle_deg: float = 92.0

var throttle_input: float = 0.0
var brake_input: float = 0.0
var steer_input: float = 0.0
var slider_steer_value: float = 0.0
var touch_throttle: float = 0.0
var touch_brake: float = 0.0
var current_forward_speed: float = 0.0
var current_side_speed: float = 0.0
var current_rpm_ratio: float = 0.15
var longitudinal_g: float = 0.0
var lateral_g: float = 0.0
var controls_paused: bool = false

var _prev_forward_vel: float = 0.0
var _prev_side_vel: float = 0.0
var _gravity: float = 9.8
var _hit_cooldown: float = 0.0
var _gyro_zero: float = 0.0
var _gyro_ready: bool = false

var _steering_wheel: Node3D
var _front_pivot_l: Node3D
var _front_pivot_r: Node3D
var _front_spin_l: Node3D
var _front_spin_r: Node3D

var _left_wrist_marker: Node3D
var _right_wrist_marker: Node3D
var _l_upper_arm: MeshInstance3D
var _l_forearm: MeshInstance3D
var _l_cuff: MeshInstance3D
var _r_upper_arm: MeshInstance3D
var _r_forearm: MeshInstance3D
var _r_cuff: MeshInstance3D

var _dash_speed_label: Label3D
var _dash_lap_label: Label3D
var _dash_delta_label: Label3D
var _dash_delta_mat: StandardMaterial3D
var _rpm_led_mats: Array[StandardMaterial3D] = []
var _micro_normal_tex: ImageTexture
var _fabric_normal_tex: ImageTexture
var _spark_particles: CPUParticles3D
var lap_timer: Node


func _ready() -> void:
    add_to_group("player_kart")
    _build_micro_textures()
    _build_collider()
    _build_under_kart_shadow()
    _build_cockpit_from_blender()
    _build_racing_suit_arms()
    _build_steering_dash_telemetry()
    _build_spark_fx()


func _build_micro_textures() -> void:
    var fn_r := FastNoiseLite.new()
    fn_r.seed = 314
    fn_r.noise_type = FastNoiseLite.TYPE_SIMPLEX_SMOOTH
    fn_r.fractal_octaves = 3
    fn_r.frequency = 0.24
    var nr: Image = fn_r.get_seamless_image(256, 256, false, false, 0.1, true)
    nr.convert(Image.FORMAT_RGB8)
    nr.bump_map_to_normal_map(2.2)
    nr.generate_mipmaps()
    _micro_normal_tex = ImageTexture.create_from_image(nr)

    var fn_f := FastNoiseLite.new()
    fn_f.seed = 515
    fn_f.noise_type = FastNoiseLite.TYPE_CELLULAR
    fn_f.frequency = 0.32
    var nf: Image = fn_f.get_seamless_image(256, 256, false, false, 0.1, true)
    nf.convert(Image.FORMAT_RGB8)
    nf.bump_map_to_normal_map(1.8)
    nf.generate_mipmaps()
    _fabric_normal_tex = ImageTexture.create_from_image(nf)


func _build_collider() -> void:
    var col := CollisionShape3D.new()
    var shp := BoxShape3D.new()
    shp.size = Vector3(1.16, 0.56, 1.72)
    col.shape = shp
    col.position = Vector3(0.0, 0.30, -0.10)
    add_child(col)


func _build_under_kart_shadow() -> void:
    var g := Gradient.new()
    g.set_color(0, Color(0.0, 0.0, 0.0, 0.72))
    g.set_color(1, Color(0.0, 0.0, 0.0, 0.0))
    var gt := GradientTexture2D.new()
    gt.gradient = g
    gt.width = 128
    gt.height = 128
    gt.fill = GradientTexture2D.FILL_RADIAL
    gt.fill_from = Vector2(0.5, 0.5)
    gt.fill_to = Vector2(1.0, 0.5)

    var smat := StandardMaterial3D.new()
    smat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
    smat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
    smat.albedo_texture = gt

    var qm := QuadMesh.new()
    qm.size = Vector2(1.75, 2.35)
    qm.material = smat
    var sh := MeshInstance3D.new()
    sh.mesh = qm
    sh.position = Vector3(0.0, 0.018, -0.22)
    sh.rotation.x = -PI * 0.5
    sh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
    add_child(sh)


func _upgrade_glb_materials(root: Node) -> void:
    var stack: Array[Node] = [root]
    while not stack.is_empty():
        var cur: Node = stack.pop_back()
        if cur is MeshInstance3D and cur.mesh != null:
            var m: Mesh = cur.mesh
            for s in range(m.get_surface_count()):
                var orig := m.surface_get_material(s)
                if orig is StandardMaterial3D:
                    var mat := orig.duplicate() as StandardMaterial3D
                    mat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
                    var mname: String = orig.resource_name.to_lower()

                    if mname.contains("kartred") or mname.contains("platewhite") or mname.contains("wheelyellow"):
                        mat.clearcoat_enabled = true
                        mat.clearcoat = 0.92
                        mat.clearcoat_roughness = 0.11
                        mat.roughness = 0.24
                        mat.metallic = 0.34 if mname.contains("kartred") else 0.10
                    elif mname.contains("wheelalu") or mname.contains("steelcol") or mname.contains("rimlip"):
                        mat.metallic = 0.95
                        mat.roughness = 0.19
                    elif mname.contains("magrim") or mname.contains("kartframe"):
                        mat.metallic = 0.72
                        mat.roughness = 0.34
                    elif mname.contains("wheelgrip"):
                        mat.roughness = 0.86
                        mat.normal_enabled = true
                        mat.normal_texture = _micro_normal_tex
                        mat.normal_scale = 0.58
                    elif mname.contains("slickrubber"):
                        mat.roughness = 0.52
                        mat.normal_enabled = true
                        mat.normal_texture = _micro_normal_tex
                        mat.normal_scale = 0.38
                    elif mname.contains("glove"):
                        mat.roughness = 0.62
                        mat.normal_enabled = true
                        mat.normal_texture = _fabric_normal_tex
                        mat.normal_scale = 0.44
                        mat.rim_enabled = true
                        mat.rim = 0.26
                        mat.rim_tint = 0.2
                    elif mname.contains("dashscreen"):
                        mat.roughness = 0.14
                        mat.emission_enabled = true
                        mat.emission = Color(0.14, 0.76, 1.0)
                        mat.emission_energy_multiplier = 0.82
                    elif mname.contains("dashbody"):
                        mat.metallic = 0.25
                        mat.roughness = 0.36

                    cur.set_surface_override_material(s, mat)
        for ch in cur.get_children():
            stack.append(ch)


func _load_glb(path: String) -> Node3D:
    if not ResourceLoader.exists(path):
        return null
    var packed := load(path) as PackedScene
    if packed == null:
        return null
    var inst := packed.instantiate() as Node3D
    if inst != null:
        _upgrade_glb_materials(inst)
    return inst


func _build_cockpit_from_blender() -> void:
    var chassis := _load_glb("res://models/kart_chassis.glb")
    if chassis != null:
        add_child(chassis)

    _front_pivot_l = Node3D.new()
    _front_pivot_l.position = Vector3(-0.46, 0.135, -0.68)
    add_child(_front_pivot_l)
    _front_spin_l = Node3D.new()
    _front_pivot_l.add_child(_front_spin_l)

    _front_pivot_r = Node3D.new()
    _front_pivot_r.position = Vector3(0.46, 0.135, -0.68)
    add_child(_front_pivot_r)
    _front_spin_r = Node3D.new()
    _front_pivot_r.add_child(_front_spin_r)

    for spin_node in [_front_spin_l, _front_spin_r]:
        var wl := _load_glb("res://models/kart_wheel.glb")
        if wl != null:
            spin_node.add_child(wl)

    var wheel_mount := Node3D.new()
    wheel_mount.position = Vector3(0.0, 0.50, -0.34)
    wheel_mount.rotation.x = deg_to_rad(-28.0)
    add_child(wheel_mount)

    _steering_wheel = Node3D.new()
    wheel_mount.add_child(_steering_wheel)

    var sw := _load_glb("res://models/steering_wheel.glb")
    if sw != null:
        _steering_wheel.add_child(sw)

    var left_grip := Node3D.new()
    left_grip.position = Vector3(-0.164, 0.005, 0.0)
    _steering_wheel.add_child(left_grip)
    var lg := _load_glb("res://models/racing_glove_left.glb")
    if lg != null:
        left_grip.add_child(lg)
    _left_wrist_marker = Node3D.new()
    _left_wrist_marker.position = Vector3(-0.022, -0.018, 0.118)
    left_grip.add_child(_left_wrist_marker)

    var right_grip := Node3D.new()
    right_grip.position = Vector3(0.164, 0.005, 0.0)
    _steering_wheel.add_child(right_grip)
    var rg := _load_glb("res://models/racing_glove_right.glb")
    if rg != null:
        right_grip.add_child(rg)
    _right_wrist_marker = Node3D.new()
    _right_wrist_marker.position = Vector3(0.022, -0.018, 0.118)
    right_grip.add_child(_right_wrist_marker)


func _build_racing_suit_arms() -> void:
    # Гладкие скульптурные рукава гоночного комбинезона с текстурой Nomex и контровым светом
    var suit_red := StandardMaterial3D.new()
    suit_red.albedo_color = Color(0.82, 0.11, 0.13)
    suit_red.roughness = 0.72
    suit_red.normal_enabled = true
    suit_red.normal_texture = _fabric_normal_tex
    suit_red.normal_scale = 0.45
    suit_red.rim_enabled = true
    suit_red.rim = 0.28
    suit_red.rim_tint = 0.25

    var suit_navy := StandardMaterial3D.new()
    suit_navy.albedo_color = Color(0.09, 0.13, 0.21)
    suit_navy.roughness = 0.74
    suit_navy.normal_enabled = true
    suit_navy.normal_texture = _fabric_normal_tex
    suit_navy.normal_scale = 0.45
    suit_navy.rim_enabled = true
    suit_navy.rim = 0.24

    var cuff_dark := StandardMaterial3D.new()
    cuff_dark.albedo_color = Color(0.07, 0.08, 0.10)
    cuff_dark.roughness = 0.80
    cuff_dark.normal_enabled = true
    cuff_dark.normal_texture = _fabric_normal_tex
    cuff_dark.normal_scale = 0.55

    var stripe_white := StandardMaterial3D.new()
    stripe_white.albedo_color = Color(0.92, 0.94, 0.96)
    stripe_white.roughness = 0.65
    stripe_white.normal_enabled = true
    stripe_white.normal_texture = _fabric_normal_tex
    stripe_white.normal_scale = 0.35

    for side in [-1, 1]:
        var upper := _make_capsule_segment(0.056, suit_navy)
        var fore := _make_capsule_segment(0.044, suit_red)

        var stripe := MeshInstance3D.new()
        var stm := CylinderMesh.new()
        stm.top_radius = 0.0455
        stm.bottom_radius = 0.0455
        stm.height = 0.16
        stm.radial_segments = 24
        stm.material = stripe_white
        stripe.mesh = stm
        stripe.position = Vector3(0.0, 0.06, 0.0)
        fore.add_child(stripe)

        var cuff := MeshInstance3D.new()
        var cm := CylinderMesh.new()
        cm.top_radius = 0.040
        cm.bottom_radius = 0.043
        cm.height = 0.055
        cm.radial_segments = 24
        cm.material = cuff_dark
        cuff.mesh = cm

        add_child(upper)
        add_child(fore)
        add_child(cuff)

        if side < 0:
            _l_upper_arm = upper
            _l_forearm = fore
            _l_cuff = cuff
        else:
            _r_upper_arm = upper
            _r_forearm = fore
            _r_cuff = cuff


func _make_capsule_segment(radius: float, mat: StandardMaterial3D) -> MeshInstance3D:
    var mi := MeshInstance3D.new()
    var cap := CapsuleMesh.new()
    cap.radius = radius
    cap.height = 1.0
    cap.radial_segments = 24
    cap.rings = 10
    cap.material = mat
    mi.mesh = cap
    return mi


func _place_segment(seg: MeshInstance3D, a: Vector3, b: Vector3, pad: float = 0.04) -> void:
    var diff: Vector3 = b - a
    var length: float = maxf(0.02, diff.length())
    var dir: Vector3 = diff / length
    var up_ref: Vector3 = Vector3.FORWARD if absf(dir.dot(Vector3.UP)) > 0.96 else Vector3.UP
    var x_axis: Vector3 = up_ref.cross(dir).normalized()
    var z_axis: Vector3 = x_axis.cross(dir).normalized()
    seg.transform = Transform3D(
        Basis(x_axis, dir * (length + pad), z_axis),
        (a + b) * 0.5
    )


func _update_arms() -> void:
    if _left_wrist_marker == null or _right_wrist_marker == null:
        return
    var l_shoulder := Vector3(-0.27, 0.56, 0.36)
    var r_shoulder := Vector3(0.27, 0.56, 0.36)

    var l_wrist: Vector3 = to_local(_left_wrist_marker.global_position)
    var r_wrist: Vector3 = to_local(_right_wrist_marker.global_position)

    var l_elbow: Vector3 = (l_shoulder + l_wrist) * 0.5 + Vector3(-0.085, -0.095, 0.03)
    var r_elbow: Vector3 = (r_shoulder + r_wrist) * 0.5 + Vector3(0.085, -0.095, 0.03)

    _place_segment(_l_upper_arm, l_shoulder, l_elbow, 0.08)
    _place_segment(_l_forearm, l_elbow, l_wrist, 0.06)
    _l_cuff.position = l_wrist
    _l_cuff.basis = _l_forearm.basis.orthonormalized()

    _place_segment(_r_upper_arm, r_shoulder, r_elbow, 0.08)
    _place_segment(_r_forearm, r_elbow, r_wrist, 0.06)
    _r_cuff.position = r_wrist
    _r_cuff.basis = _r_forearm.basis.orthonormalized()


func _build_steering_dash_telemetry() -> void:
    var dash_root := Node3D.new()
    dash_root.position = Vector3(0.0, 0.033, 0.0365)
    _steering_wheel.add_child(dash_root)

    _rpm_led_mats.clear()
    for i in range(10):
        var led := MeshInstance3D.new()
        var qm := QuadMesh.new()
        qm.size = Vector2(0.0086, 0.0056)
        var lm := StandardMaterial3D.new()
        lm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
        lm.albedo_color = Color(0.06, 0.12, 0.18)
        lm.emission_enabled = false
        lm.emission_energy_multiplier = 2.6
        qm.material = lm
        led.mesh = qm
        led.position = Vector3(-0.049 + float(i) * 0.0109, 0.0255, 0.0)
        dash_root.add_child(led)
        _rpm_led_mats.append(lm)

    _dash_speed_label = Label3D.new()
    _dash_speed_label.position = Vector3(0.0, 0.004, 0.001)
    _dash_speed_label.text = "00"
    _dash_speed_label.font_size = 78
    _dash_speed_label.pixel_size = 0.00042
    _dash_speed_label.modulate = Color(0.03, 0.08, 0.13)
    _dash_speed_label.outline_size = 0
    dash_root.add_child(_dash_speed_label)

    var kmh_sub := Label3D.new()
    kmh_sub.position = Vector3(0.0, -0.012, 0.001)
    kmh_sub.text = "KM/H"
    kmh_sub.font_size = 24
    kmh_sub.pixel_size = 0.00032
    kmh_sub.modulate = Color(0.04, 0.14, 0.21)
    kmh_sub.outline_size = 0
    dash_root.add_child(kmh_sub)

    _dash_lap_label = Label3D.new()
    _dash_lap_label.position = Vector3(-0.032, -0.024, 0.001)
    _dash_lap_label.text = "00:00.00"
    _dash_lap_label.font_size = 28
    _dash_lap_label.pixel_size = 0.00028
    _dash_lap_label.modulate = Color(0.03, 0.09, 0.14)
    _dash_lap_label.outline_size = 0
    dash_root.add_child(_dash_lap_label)

    _dash_delta_mat = StandardMaterial3D.new()
    _dash_delta_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
    _dash_delta_mat.albedo_color = Color(0.08, 0.18, 0.25)
    var d_bg := MeshInstance3D.new()
    var dq := QuadMesh.new()
    dq.size = Vector2(0.038, 0.014)
    dq.material = _dash_delta_mat
    d_bg.mesh = dq
    d_bg.position = Vector3(0.036, -0.024, 0.0005)
    dash_root.add_child(d_bg)

    _dash_delta_label = Label3D.new()
    _dash_delta_label.position = Vector3(0.036, -0.024, 0.0015)
    _dash_delta_label.text = "0.00"
    _dash_delta_label.font_size = 26
    _dash_delta_label.pixel_size = 0.00028
    _dash_delta_label.modulate = Color(0.95, 0.98, 1.0)
    _dash_delta_label.outline_size = 0
    dash_root.add_child(_dash_delta_label)


func _build_spark_fx() -> void:
    _spark_particles = CPUParticles3D.new()
    _spark_particles.emitting = false
    _spark_particles.one_shot = true
    _spark_particles.explosiveness = 0.92
    _spark_particles.amount = 18
    _spark_particles.lifetime = 0.35
    _spark_particles.direction = Vector3(0.0, 0.6, 1.0)
    _spark_particles.spread = 65.0
    _spark_particles.initial_velocity_min = 3.0
    _spark_particles.initial_velocity_max = 7.5
    _spark_particles.gravity = Vector3(0.0, -9.8, 0.0)
    _spark_particles.position = Vector3(0.0, 0.24, -0.82)

    var smat := StandardMaterial3D.new()
    smat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
    smat.albedo_color = Color(1.0, 0.78, 0.24)
    smat.emission_enabled = true
    smat.emission = Color(1.0, 0.65, 0.16)
    smat.emission_energy_multiplier = 3.4
    var qm := BoxMesh.new()
    qm.size = Vector3(0.02, 0.02, 0.09)
    qm.material = smat
    _spark_particles.mesh = qm
    add_child(_spark_particles)


func calibrate_gyro() -> void:
    var g: Vector3 = _read_tilt_axis()
    _gyro_zero = g.y
    _gyro_ready = true


func _read_tilt_axis() -> Vector3:
    var g: Vector3 = Input.get_gravity()
    if g.length_squared() < 0.01:
        g = Input.get_accelerometer()
    return g


func reset_to_start() -> void:
    global_position = Vector3(0.0, 0.06, 20.0)
    rotation = Vector3.ZERO
    velocity = Vector3.ZERO
    current_forward_speed = 0.0
    current_side_speed = 0.0
    _prev_forward_vel = 0.0
    _prev_side_vel = 0.0
    longitudinal_g = 0.0
    lateral_g = 0.0


func _physics_process(delta: float) -> void:
    if _hit_cooldown > 0.0:
        _hit_cooldown -= delta

    if controls_paused:
        return

    _read_inputs(delta)
    _apply_physics(delta)
    _update_visuals(delta)


func _read_inputs(delta: float) -> void:
    var sm = get_node_or_null("/root/SettingsManager")
    var steer_mode: int = int(sm.steer_mode) if sm != null else 1
    var sens: float = float(sm.steer_sensitivity) if sm != null else 1.65
    var inv: float = -1.0 if (sm != null and bool(sm.gyro_invert)) else 1.0

    var target_steer: float = 0.0
    if steer_mode == 0 and OS.has_feature("mobile"):
        var raw: Vector3 = _read_tilt_axis()
        if not _gyro_ready:
            _gyro_zero = raw.y
            _gyro_ready = true
        var orient: int = DisplayServer.screen_get_orientation()
        var orient_sign: float = -1.0 if orient == DisplayServer.SCREEN_REVERSE_LANDSCAPE else 1.0
        var tilt_val: float = (raw.y - _gyro_zero) / 9.81 * 2.4 * sens * inv * orient_sign
        if absf(tilt_val) < 0.04:
            tilt_val = 0.0
        target_steer = clampf(tilt_val, -1.0, 1.0)
    else:
        target_steer = slider_steer_value
        var kb_steer: float = Input.get_axis("ui_left", "ui_right")
        if absf(kb_steer) > 0.01:
            target_steer = kb_steer

    steer_input = lerpf(steer_input, target_steer, clampf(delta * 16.0, 0.0, 1.0))

    var kb_gas: float = 1.0 if (Input.is_key_pressed(KEY_W) or Input.is_key_pressed(KEY_UP)) else 0.0
    var kb_brk: float = 1.0 if (Input.is_key_pressed(KEY_S) or Input.is_key_pressed(KEY_DOWN)) else 0.0
    throttle_input = maxf(touch_throttle, kb_gas)
    brake_input = maxf(touch_brake, kb_brk)


func _apply_physics(delta: float) -> void:
    if not is_on_floor():
        velocity.y -= _gravity * delta
    else:
        velocity.y = 0.0

    var forward_dir: Vector3 = -global_transform.basis.z
    var right_dir: Vector3 = global_transform.basis.x

    var forward_vel: float = velocity.dot(forward_dir)
    var side_vel: float = velocity.dot(right_dir)

    var weight_transfer: float = clampf(brake_input - throttle_input * 0.45, -0.45, 1.0)
    var dynamic_turn_mult: float = 1.0 + weight_transfer * 0.24
    var dynamic_grip: float = lateral_grip * (1.0 - weight_transfer * 0.22)

    if throttle_input > 0.0:
        var spd_ratio: float = clampf(absf(forward_vel) / max_speed, 0.0, 1.0)
        var torque_curve: float = 1.0 - pow(spd_ratio, 2.1) * 0.68
        forward_vel += acceleration * torque_curve * throttle_input * delta

    if brake_input > 0.0:
        if forward_vel > 0.45:
            forward_vel -= brake_force * brake_input * delta
        else:
            forward_vel = maxf(forward_vel - brake_force * 0.35 * brake_input * delta, -4.5)
    elif throttle_input <= 0.0:
        forward_vel = move_toward(forward_vel, 0.0, 3.0 * delta)

    forward_vel -= forward_vel * absf(forward_vel) * drag_coeff * delta

    var speed_factor: float = clampf(absf(forward_vel) / 2.8, 0.0, 1.0)
    var turn_dir: float = 1.0 if forward_vel >= -0.1 else -1.0
    rotate_y(-steer_input * steering_speed * speed_factor * dynamic_turn_mult * turn_dir * delta)

    var slip_factor: float = clampf(absf(side_vel) * 0.42, 0.0, 1.0)
    var grip_force: float = lerpf(dynamic_grip * 1.35, dynamic_grip * 0.72, slip_factor)
    side_vel = move_toward(side_vel, 0.0, grip_force * delta * maxf(1.0, absf(side_vel) * 0.42))

    if delta > 0.0:
        longitudinal_g = lerpf(longitudinal_g, (forward_vel - _prev_forward_vel) / delta / _gravity, 0.16)
        lateral_g = lerpf(lateral_g, (side_vel - _prev_side_vel) / delta / _gravity, 0.16)
    _prev_forward_vel = forward_vel
    _prev_side_vel = side_vel

    forward_dir = -global_transform.basis.z
    right_dir = global_transform.basis.x
    var h_vel: Vector3 = forward_dir * forward_vel + right_dir * side_vel
    velocity.x = h_vel.x
    velocity.z = h_vel.z

    var prev_speed: float = h_vel.length()
    move_and_slide()

    for i in range(get_slide_collision_count()):
        var col := get_slide_collision(i)
        if absf(col.get_normal().y) < 0.45 and _hit_cooldown <= 0.0:
            var impact: float = clampf(prev_speed / max_speed, 0.15, 1.0)
            if prev_speed > 2.5:
                wall_hit.emit(impact)
                if _spark_particles != null:
                    _spark_particles.global_position = col.get_position() + Vector3(0.0, 0.15, 0.0)
                    _spark_particles.restart()
                _hit_cooldown = 0.28

    forward_vel = velocity.dot(forward_dir)
    side_vel = velocity.dot(right_dir)
    current_forward_speed = forward_vel
    current_side_speed = side_vel
    current_rpm_ratio = clampf(absf(forward_vel) / maxf(1.0, max_speed), 0.12, 1.0)


func _update_visuals(delta: float) -> void:
    if _steering_wheel != null:
        var target_z: float = deg_to_rad(-steer_input * max_wheel_angle_deg)
        _steering_wheel.rotation.z = lerpf(_steering_wheel.rotation.z, target_z, clampf(delta * 18.0, 0.0, 1.0))

    var wheel_yaw: float = deg_to_rad(-steer_input * 26.0)
    if _front_pivot_l != null:
        _front_pivot_l.rotation.y = wheel_yaw
    if _front_pivot_r != null:
        _front_pivot_r.rotation.y = wheel_yaw
    var spin_delta: float = -current_forward_speed / 0.135 * delta
    if _front_spin_l != null:
        _front_spin_l.rotate_x(spin_delta)
    if _front_spin_r != null:
        _front_spin_r.rotate_x(spin_delta)

    _update_arms()

    if _dash_speed_label != null:
        _dash_speed_label.text = "%02d" % roundi(get_speed_kmh())

    var lit_count: int = roundi(current_rpm_ratio * 10.0)
    for i in range(_rpm_led_mats.size()):
        if i < lit_count:
            var c: Color
            if i < 4:
                c = Color(0.14, 0.94, 0.34)
            elif i < 7:
                c = Color(0.98, 0.84, 0.10)
            else:
                c = Color(0.98, 0.16, 0.16)
            _rpm_led_mats[i].albedo_color = c
            _rpm_led_mats[i].emission_enabled = true
            _rpm_led_mats[i].emission = c
        else:
            _rpm_led_mats[i].albedo_color = Color(0.06, 0.12, 0.18)
            _rpm_led_mats[i].emission_enabled = false

    if lap_timer != null:
        if _dash_lap_label != null:
            _dash_lap_label.text = str(lap_timer.call("format_time", lap_timer.current_lap_time))
        if _dash_delta_label != null and _dash_delta_mat != null:
            if bool(lap_timer.has_delta_val):
                var d: float = float(lap_timer.last_delta)
                _dash_delta_label.text = ("%.2f" % d) if d <= 0.0 else ("+%.2f" % d)
                _dash_delta_mat.albedo_color = Color(0.08, 0.72, 0.24) if d <= 0.0 else Color(0.84, 0.16, 0.16)
            else:
                _dash_delta_label.text = "0.00"
                _dash_delta_mat.albedo_color = Color(0.08, 0.18, 0.25)


func get_speed_kmh() -> float:
    return absf(current_forward_speed) * 3.6


func get_side_slip() -> float:
    return absf(current_side_speed)
