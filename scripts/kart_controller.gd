Внёс изменения в kart_controller.gd по параметрам со схемы:
 * Расстояние грудь–руль (300–350 мм) и угол в локтях (90°–110°): STEER_COL_TOP вынесен вперёд до (0.0, 0.455, -0.460), а базовая линия плеч сдвинута назад с учётом наклона спины ~28° (z = 0.055). Расстояние плечо–запястье выросло до ~0.41 м, что даёт естественный угол в локте ~94°–105° вместо острого сгиба.
 * Наклон руля: STEER_COL_PITCH_RAD изменён на -0.523599 (30° от вертикали — середина диапазона 25°–35° на схеме).
 * Вектор локтей (pole_hint): локти опущены ниже и ближе к корпусу (±0.55, -0.78, 0.28) для естественной посадки при виде сбоку.
 * Хват 9 и 3 часа и ноги: GRIP_OFFSET_L/R оставлены на (±0.165, 0.0, 0.008), дистанция H-point–педали (~0.855–0.905 м) уже попадает в диапазон 850–1000 мм.
extends CharacterBody3D

signal wall_hit(intensity: float)
signal kart_hit(intensity: float)

# --- Общие геометрические константы (совпадают с tools/kart_assets/ и схемой посадки) ---
const STEER_COL_TOP := Vector3(0.0, 0.455, -0.460)
const STEER_COL_PITCH_RAD: float = -0.523599 # -30.0 deg от вертикали (стандарт 25-35 deg)
const FRONT_WHEEL_RADIUS: float = 0.135
const REAR_WHEEL_RADIUS: float = 0.145
const KINGPIN_L := Vector3(-0.422, 0.135, -0.520)
const KINGPIN_R := Vector3(0.422, 0.135, -0.520)
const REAR_WHEEL_POS_L := Vector3(-0.550, 0.145, 0.520)
const REAR_WHEEL_POS_R := Vector3(0.550, 0.145, 0.520)
const WHEEL_OFFSET_FROM_KP: float = 0.068
const KNUCKLE_BJ_IN_PIVOT_L := Vector3(0.002, 0.017, 0.085)
const KNUCKLE_BJ_IN_PIVOT_R := Vector3(-0.002, 0.017, 0.085)
const PITMAN_EAR_L := Vector3(-0.030, -0.042, -0.455)
const PITMAN_EAR_R := Vector3(0.030, -0.042, -0.455)
const TIE_ROD_NOMINAL_LEN: float = 0.390

const GRIP_OFFSET_L := Vector3(-0.165, 0.000, 0.008) # Хват 9 часов
const GRIP_OFFSET_R := Vector3(0.165, 0.000, 0.008)  # Хват 3 часа
const GRIP_WRIST_DIST: float = 0.114
const WRIST_JOINT_RADIUS: float = 0.036

const GAS_HINGE := Vector3(0.165, 0.085, -0.845)
const BRAKE_HINGE := Vector3(-0.165, 0.085, -0.845)
const GAS_CONTACT_LOCAL := Vector3(0.0, 0.162, 0.012)
const BRAKE_CONTACT_LOCAL := Vector3(0.0, 0.150, 0.012)
const FOOT_BALL_LOCAL := Vector3(0.0, -0.075, -0.135)
const FOOT_HEEL_LOCAL := Vector3(0.0, -0.075, 0.045)
const FLOOR_TOP_Y: float = 0.084

const PEDAL_REST_DEG: float = 14.0
const PEDAL_PRESS_DEG: float = -24.0
const FOOT_REST_PITCH_DEG: float = 58.0
const FOOT_PRESS_PITCH_DEG: float = 42.0

const UPPER_ARM_LEN: float = 0.295
const FOREARM_LEN: float = 0.265
const THIGH_LEN: float = 0.435
const SHIN_LEN: float = 0.410

const TORSO_RECLINE_RAD: float = 0.488692 # ~28 deg назад (стандарт 25-35 deg)
const SHOULDER_BASE_L := Vector3(-0.185, 0.425, 0.055)
const SHOULDER_BASE_R := Vector3(0.185, 0.425, 0.055)

# --- Физика прокатного карта (Sodi RT10 / Honda GX270 + пилот 75 кг) ---
@export var total_mass_kg: float = 228.0
@export var max_speed: float = 18.8 # ~67.7 км/ч
@export var drivetrain_boost: float = 1.85 # 1.0 = чистая тяга 270cc; 1.85 = баланс для коротких крытых трасс
@export var engine_peak_torque_nm: float = 19.1 # GX270 пик при 2500 об/мин
@export var engine_idle_rpm: float = 1400.0
@export var engine_max_rpm: float = 3850.0
@export var clutch_engage_rpm: float = 1900.0
@export var clutch_lock_rpm: float = 2450.0
@export var wheelbase_m: float = 1.06
@export var cg_height_m: float = 0.26
@export var front_weight_fraction: float = 0.42
@export var tire_mu: float = 1.15 # Прогретый слик на прорезиненном полу
@export var rolling_resistance_coeff: float = 0.018
@export var aero_drag_factor: float = 0.31 # 0.5 * rho * CdA
@export var steering_speed: float = 2.55
@export var lateral_grip: float = 7.6
@export var max_wheel_angle_deg: float = 92.0
@export var max_inner_steer_deg: float = 27.5
@export var max_outer_steer_deg: float = 21.0

# --- Столкновения ---
@export var wall_restitution: float = 0.38
@export var wall_friction: float = 0.34
@export var wall_yaw_kick: float = 0.44
@export var kart_restitution: float = 0.52
@export var opponent_yaw_kick: float = 0.52

# --- Публичные состояния (совместимость с HUD, камерой, звуком) ---
var throttle_input: float = 0.0
var brake_input: float = 0.0
var steer_input: float = 0.0
var slider_steer_value: float = 0.0
var touch_throttle: float = 0.0
var touch_brake: float = 0.0
var current_forward_speed: float = 0.0
var current_side_speed: float = 0.0
var current_rpm_ratio: float = 0.10
var longitudinal_g: float = 0.0
var lateral_g: float = 0.0
var controls_paused: bool = false
var lap_timer: Node

# --- Внутренняя динамика ---
var _engine_rpm: float = 1400.0
var _clutch_lock: float = 0.0
var _throttle_smooth: float = 0.0
var _brake_smooth: float = 0.0
var _prev_forward_vel: float = 0.0
var _angular_vel: float = 0.0
var _rear_locked: bool = false
var _grip_loss_timer: float = 0.0
var _gravity: float = 9.81
var _hit_cooldown: float = 0.0
var _gyro_zero: float = 0.0
var _gyro_ready: bool = false
var _wheel_bump_phase: float = 0.0
var _l_pole_smooth := Vector3(-0.55, -0.78, 0.28)
var _r_pole_smooth := Vector3(0.55, -0.78, 0.28)

# --- Узлы рига ---
var _wheel_mount: Node3D
var _steering_wheel: Node3D
var _left_grip: Node3D
var _right_grip: Node3D
var _front_pivot_l: Node3D
var _front_pivot_r: Node3D
var _front_spin_l: Node3D
var _front_spin_r: Node3D
var _rear_spin_l: Node3D
var _rear_spin_r: Node3D
var _tie_rod_l: Node3D
var _tie_rod_r: Node3D
var _gas_pedal: Node3D
var _brake_pedal: Node3D

var _driver_torso: Node3D
var _l_upper_arm: Node3D
var _l_forearm: Node3D
var _l_wrist_joint: MeshInstance3D
var _r_upper_arm: Node3D
var _r_forearm: Node3D
var _r_wrist_joint: MeshInstance3D
var _l_thigh: Node3D
var _l_shin: Node3D
var _l_foot: Node3D
var _r_thigh: Node3D
var _r_shin: Node3D
var _r_foot: Node3D

# --- Телеметрия MyChron на руле ---
var _dash_speed_label: Label3D
var _dash_lap_label: Label3D
var _dash_delta_label: Label3D
var _dash_delta_mat: StandardMaterial3D
var _rpm_led_mats: Array[StandardMaterial3D] = []

# --- Процедурные нормали и частицы ---
var _micro_normal_tex: ImageTexture
var _fabric_normal_tex: ImageTexture
var _spark_particles: CPUParticles3D


func _ready() -> void:
	add_to_group("player_kart")
	_build_micro_textures()
	_build_collider()
	_build_under_kart_shadow()
	_build_cockpit_from_blender()
	_build_driver_rig()
	_build_steering_dash_telemetry()
	_build_spark_fx()
	_update_visuals(0.0)


func _build_micro_textures() -> void:
	var fn_r := FastNoiseLite.new()
	fn_r.seed = 314
	fn_r.noise_type = FastNoiseLite.TYPE_SIMPLEX_SMOOTH
	fn_r.fractal_octaves = 3
	fn_r.frequency = 0.24
	var nr: Image = fn_r.get_seamless_image(256, 256, false, false, 0.1, true)
	nr.convert(Image.FORMAT_RGB8)
	nr.bump_map_to_normal_map(2.0)
	nr.generate_mipmaps()
	_micro_normal_tex = ImageTexture.create_from_image(nr)

	var fn_f := FastNoiseLite.new()
	fn_f.seed = 515
	fn_f.noise_type = FastNoiseLite.TYPE_CELLULAR
	fn_f.frequency = 0.34
	var nf: Image = fn_f.get_seamless_image(256, 256, false, false, 0.1, true)
	nf.convert(Image.FORMAT_RGB8)
	nf.bump_map_to_normal_map(1.6)
	nf.generate_mipmaps()
	_fabric_normal_tex = ImageTexture.create_from_image(nf)


func _build_collider() -> void:
	var col := CollisionShape3D.new()
	var shp := BoxShape3D.new()
	shp.size = Vector3(1.32, 0.56, 1.84)
	col.shape = shp
	col.position = Vector3(0.0, 0.268, -0.11)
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
	qm.size = Vector2(1.90, 2.50)
	qm.material = smat
	var sh := MeshInstance3D.new()
	sh.mesh = qm
	sh.position = Vector3(0.0, 0.018, -0.11)
	sh.rotation.x = -PI * 0.5
	sh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(sh)


func _apply_fallback_normal(mat: StandardMaterial3D, normal_tex: Texture2D, normal_scale_val: float) -> void:
	if mat.normal_texture == null and normal_tex != null:
		mat.normal_enabled = true
		mat.normal_texture = normal_tex
		mat.normal_scale = normal_scale_val


func _upgrade_glb_materials(root: Node) -> void:
	var stack: Array[Node] = [root]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D:
			var mi: MeshInstance3D = cur as MeshInstance3D
			if mi.mesh != null:
				var m: Mesh = mi.mesh
				var surf_count: int = m.get_surface_count()
				if surf_count > 0:
					for s in range(surf_count):
						var orig: Material = m.surface_get_material(s)
						if orig is StandardMaterial3D:
							var mat: StandardMaterial3D = (orig as StandardMaterial3D).duplicate() as StandardMaterial3D
							mat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
							var mname: String = orig.resource_name.to_lower()
							var has_rough_tex: bool = mat.roughness_texture != null
							var has_metal_tex: bool = mat.metallic_texture != null

							if mname.contains("chassisred") or mname.contains("chassiswhite") or mname.contains("wheelyellow"):
								mat.clearcoat_enabled = true
								mat.clearcoat = 0.90
								mat.clearcoat_roughness = 0.11
								if not has_rough_tex:
									mat.roughness = 0.24
								if not has_metal_tex:
									mat.metallic = 0.28 if mname.contains("chassisred") else 0.08
							elif mname.contains("btnred") or mname.contains("btnblue"):
								mat.clearcoat_enabled = true
								mat.clearcoat = 0.55
								mat.clearcoat_roughness = 0.18
								if not has_rough_tex:
									mat.roughness = 0.32
							elif mname.contains("wheelalu") or mname.contains("steelcol") or mname.contains("rodalu") or mname.contains("knucklesteel") or mname.contains("pedalalu") or mname.contains("wheelbolt"):
								if not has_metal_tex:
									mat.metallic = 0.94
								if not has_rough_tex:
									mat.roughness = 0.20
							elif mname.contains("brass"):
								if not has_metal_tex:
									mat.metallic = 0.90
								if not has_rough_tex:
									mat.roughness = 0.25
							elif mname.contains("wheelrim") or mname.contains("wheelhub") or mname.contains("chassisframe") or mname.contains("colanodized") or mname.contains("rodnut") or mname.contains("knuckledark") or mname.contains("pedalmount") or mname.contains("enginealu"):
								if not has_metal_tex:
									mat.metallic = 0.78
								if not has_rough_tex:
									mat.roughness = 0.32
							elif mname.contains("wheelgrip") or mname.contains("pedalgrip") or mname.contains("dashrubber"):
								if not has_rough_tex:
									mat.roughness = 0.84
								_apply_fallback_normal(mat, _micro_normal_tex, 0.50)
							elif mname.contains("bumper") or mname.contains("plastic"):
								if not has_rough_tex:
									mat.roughness = 0.54
								if not has_metal_tex:
									mat.metallic = 0.04
								_apply_fallback_normal(mat, _micro_normal_tex, 0.28)
							elif mname.contains("seat"):
								if not has_rough_tex:
									mat.roughness = 0.42
								mat.clearcoat_enabled = true
								mat.clearcoat = 0.25
								mat.clearcoat_roughness = 0.28
							elif mname.contains("tireslick") or mname.contains("tirebead"):
								if not has_rough_tex:
									mat.roughness = 0.58
								_apply_fallback_normal(mat, _micro_normal_tex, 0.25)
							elif mname.contains("flooralu"):
								if not has_rough_tex:
									mat.roughness = 0.46
								if not has_metal_tex:
									mat.metallic = 0.55
								_apply_fallback_normal(mat, _micro_normal_tex, 0.24)
							elif mname.contains("nomex") or mname.contains("suit") or mname.contains("balaclava"):
								if not has_rough_tex:
									mat.roughness = 0.86
								_apply_fallback_normal(mat, _fabric_normal_tex, 0.28)
								mat.rim_enabled = true
								mat.rim = 0.18
								mat.rim_tint = 0.20
							elif mname.contains("glove") or mname.contains("suede"):
								if not has_rough_tex:
									mat.roughness = 0.76
								_apply_fallback_normal(mat, _fabric_normal_tex, 0.34)
								mat.rim_enabled = true
								mat.rim = 0.22
								mat.rim_tint = 0.24
							elif mname.contains("boot"):
								if not has_rough_tex:
									mat.roughness = 0.74
								_apply_fallback_normal(mat, _fabric_normal_tex, 0.22)
							elif mname.contains("dashscreen"):
								mat.albedo_texture = null
								mat.emission_texture = null
								mat.roughness_texture = null
								mat.metallic_texture = null
								mat.ao_texture = null
								mat.normal_texture = null
								mat.normal_enabled = false
								mat.albedo_color = Color(0.14, 0.44, 0.56)
								mat.metallic = 0.0
								mat.roughness = 0.22
								mat.clearcoat_enabled = true
								mat.clearcoat = 0.45
								mat.clearcoat_roughness = 0.16
								mat.emission_enabled = true
								mat.emission = Color(0.14, 0.66, 0.84)
								mat.emission_energy_multiplier = 0.62
							elif mname.contains("dashbody") or mname.contains("carbon"):
								if not has_metal_tex:
									mat.metallic = 0.20
								if not has_rough_tex:
									mat.roughness = 0.32

							mi.set_surface_override_material(s, mat)
		for ch in cur.get_children():
			stack.append(ch)


func _load_glb(path: String) -> Node3D:
	if not ResourceLoader.exists(path):
		return null
	var packed: Resource = load(path)
	if packed == null or not (packed is PackedScene):
		return null
	var inst: Node = (packed as PackedScene).instantiate()
	if inst is Node3D:
		var node3d: Node3D = inst as Node3D
		_upgrade_glb_materials(node3d)
		return node3d
	return null


func _create_wrist_joint_mesh() -> MeshInstance3D:
	var sphere := SphereMesh.new()
	sphere.radius = WRIST_JOINT_RADIUS
	sphere.height = WRIST_JOINT_RADIUS * 2.0
	sphere.radial_segments = 16
	sphere.rings = 10

	var mat := StandardMaterial3D.new()
	mat.albedo_color = Color(0.12, 0.13, 0.15)
	mat.roughness = 0.78
	mat.metallic = 0.02
	_apply_fallback_normal(mat, _fabric_normal_tex, 0.32)
	mat.rim_enabled = true
	mat.rim = 0.20
	mat.rim_tint = 0.22
	sphere.material = mat

	var joint := MeshInstance3D.new()
	joint.mesh = sphere
	joint.scale = Vector3(1.02, 0.88, 1.12)
	return joint


func _build_cockpit_from_blender() -> void:
	var chassis: Node3D = _load_glb("res://models/kart_chassis.glb")
	if chassis != null:
		add_child(chassis)

	_front_pivot_l = Node3D.new()
	_front_pivot_l.position = KINGPIN_L
	add_child(_front_pivot_l)

	var left_hub_offset := Node3D.new()
	left_hub_offset.position = Vector3(-WHEEL_OFFSET_FROM_KP, 0.0, 0.0)
	_front_pivot_l.add_child(left_hub_offset)
	var kn_l: Node3D = _load_glb("res://models/knuckle_left.glb")
	if kn_l != null:
		left_hub_offset.add_child(kn_l)
	_front_spin_l = Node3D.new()
	left_hub_offset.add_child(_front_spin_l)
	var wl_f: Node3D = _load_glb("res://models/kart_wheel.glb")
	if wl_f != null:
		wl_f.rotation.y = PI
		_front_spin_l.add_child(wl_f)

	_front_pivot_r = Node3D.new()
	_front_pivot_r.position = KINGPIN_R
	add_child(_front_pivot_r)

	var right_hub_offset := Node3D.new()
	right_hub_offset.position = Vector3(WHEEL_OFFSET_FROM_KP, 0.0, 0.0)
	_front_pivot_r.add_child(right_hub_offset)
	var kn_r: Node3D = _load_glb("res://models/knuckle_right.glb")
	if kn_r != null:
		right_hub_offset.add_child(kn_r)
	_front_spin_r = Node3D.new()
	right_hub_offset.add_child(_front_spin_r)
	var wr_f: Node3D = _load_glb("res://models/kart_wheel.glb")
	if wr_f != null:
		_front_spin_r.add_child(wr_f)

	_rear_spin_l = Node3D.new()
	_rear_spin_l.position = REAR_WHEEL_POS_L
	add_child(_rear_spin_l)
	var wl_r: Node3D = _load_glb("res://models/kart_rear_wheel.glb")
	if wl_r != null:
		wl_r.rotation.y = PI
		_rear_spin_l.add_child(wl_r)

	_rear_spin_r = Node3D.new()
	_rear_spin_r.position = REAR_WHEEL_POS_R
	add_child(_rear_spin_r)
	var wr_r: Node3D = _load_glb("res://models/kart_rear_wheel.glb")
	if wr_r != null:
		_rear_spin_r.add_child(wr_r)

	_wheel_mount = Node3D.new()
	_wheel_mount.position = STEER_COL_TOP
	_wheel_mount.rotation.x = STEER_COL_PITCH_RAD
	add_child(_wheel_mount)

	_steering_wheel = Node3D.new()
	_wheel_mount.add_child(_steering_wheel)

	var sw: Node3D = _load_glb("res://models/steering_wheel.glb")
	if sw != null:
		_steering_wheel.add_child(sw)

	var col: Node3D = _load_glb("res://models/steering_column.glb")
	if col != null:
		_steering_wheel.add_child(col)

	_left_grip = _load_glb("res://models/driver_glove_l.glb")
	_right_grip = _load_glb("res://models/driver_glove_r.glb")

	_tie_rod_l = _load_glb("res://models/tie_rod.glb")
	if _tie_rod_l != null:
		add_child(_tie_rod_l)
	_tie_rod_r = _load_glb("res://models/tie_rod.glb")
	if _tie_rod_r != null:
		add_child(_tie_rod_r)

	_gas_pedal = Node3D.new()
	_gas_pedal.position = GAS_HINGE
	_gas_pedal.rotation.x = deg_to_rad(PEDAL_REST_DEG)
	add_child(_gas_pedal)
	var pg: Node3D = _load_glb("res://models/pedal_gas.glb")
	if pg != null:
		_gas_pedal.add_child(pg)

	_brake_pedal = Node3D.new()
	_brake_pedal.position = BRAKE_HINGE
	_brake_pedal.rotation.x = deg_to_rad(PEDAL_REST_DEG)
	add_child(_brake_pedal)
	var pb: Node3D = _load_glb("res://models/pedal_brake.glb")
	if pb != null:
		_brake_pedal.add_child(pb)


func _build_driver_rig() -> void:
	_driver_torso = _load_glb("res://models/driver_torso.glb")
	if _driver_torso != null:
		_driver_torso.rotation.x = TORSO_RECLINE_RAD
		add_child(_driver_torso)

	_l_upper_arm = _load_glb("res://models/driver_upper_arm.glb")
	_l_forearm = _load_glb("res://models/driver_forearm.glb")
	_r_upper_arm = _load_glb("res://models/driver_upper_arm.glb")
	_r_forearm = _load_glb("res://models/driver_forearm.glb")

	_l_wrist_joint = _create_wrist_joint_mesh()
	_r_wrist_joint = _create_wrist_joint_mesh()

	_l_thigh = _load_glb("res://models/driver_thigh.glb")
	_l_shin = _load_glb("res://models/driver_calf.glb")
	_l_foot = _load_glb("res://models/driver_shoe_l.glb")
	_r_thigh = _load_glb("res://models/driver_thigh.glb")
	_r_shin = _load_glb("res://models/driver_calf.glb")
	_r_foot = _load_glb("res://models/driver_shoe_r.glb")

	for part in [
		_l_upper_arm, _l_forearm, _l_wrist_joint, _left_grip,
		_r_upper_arm, _r_forearm, _r_wrist_joint, _right_grip,
		_l_thigh, _l_shin, _l_foot, _r_thigh, _r_shin, _r_foot,
	]:
		if part != null:
			add_child(part)


func _solve_two_bone_ik(root: Vector3, target: Vector3, len_a: float, len_b: float, pole_hint: Vector3) -> Vector3:
	var to_target: Vector3 = target - root
	var raw_dist: float = to_target.length()
	var min_dist: float = maxf(0.025, absf(len_a - len_b) + 0.015)
	var max_dist: float = maxf(min_dist + 0.01, (len_a + len_b) - 0.006)
	var dist: float = clampf(raw_dist, min_dist, max_dist)
	var dir: Vector3 = to_target / maxf(0.0001, raw_dist)

	var bend_dir: Vector3 = pole_hint - dir * pole_hint.dot(dir)
	if bend_dir.length_squared() < 0.0001:
		bend_dir = Vector3.UP.cross(dir)
	if bend_dir.length_squared() < 0.0001:
		bend_dir = Vector3.RIGHT.cross(dir)
	bend_dir = bend_dir.normalized()

	var cos_angle: float = clampf((len_a * len_a + dist * dist - len_b * len_b) / (2.0 * len_a * dist), -1.0, 1.0)
	var along: float = len_a * cos_angle
	var perp: float = sqrt(maxf(0.0, len_a * len_a - along * along))
	return root + dir * along + bend_dir * perp


func _place_limb_segment(seg: Node3D, a: Vector3, b: Vector3, pole_up: Vector3, rest_len: float) -> void:
	if seg == null:
		return
	var diff: Vector3 = b - a
	var length: float = maxf(0.04, diff.length())
	var forward_dir: Vector3 = diff / length
	var z_axis: Vector3 = -forward_dir

	var ref_up: Vector3 = pole_up - z_axis * pole_up.dot(z_axis)
	if ref_up.length_squared() < 0.0025:
		ref_up = Vector3.FORWARD - z_axis * Vector3.FORWARD.dot(z_axis)
	if ref_up.length_squared() < 0.0001:
		ref_up = Vector3.RIGHT - z_axis * Vector3.RIGHT.dot(z_axis)
	ref_up = ref_up.normalized()

	var x_axis: Vector3 = ref_up.cross(z_axis).normalized()
	var y_axis: Vector3 = z_axis.cross(x_axis).normalized()
	seg.transform = Transform3D(
		Basis(x_axis, y_axis, z_axis * (length / rest_len)),
		a
	)


func _compute_glove_basis(forearm_dir: Vector3, wheel_up: Vector3, is_left: bool, turn_amount: float) -> Basis:
	var z_axis: Vector3 = -forearm_dir.normalized()
	var y_ref: Vector3 = wheel_up - z_axis * wheel_up.dot(z_axis)
	if y_ref.length_squared() < 0.0025:
		y_ref = Vector3.UP - z_axis * Vector3.UP.dot(z_axis)
	if y_ref.length_squared() < 0.0001:
		y_ref = Vector3.RIGHT - z_axis * Vector3.RIGHT.dot(z_axis)
	y_ref = y_ref.normalized()

	var x_axis: Vector3 = y_ref.cross(z_axis).normalized()
	var y_axis: Vector3 = z_axis.cross(x_axis).normalized()
	var b := Basis(x_axis, y_axis, z_axis)

	var flex_pitch: float = deg_to_rad(turn_amount * 8.0)
	var deviation_yaw: float = deg_to_rad(turn_amount * (-5.0 if is_left else 5.0))
	return (b * Basis.from_euler(Vector3(flex_pitch, deviation_yaw, 0.0))).orthonormalized()


func _place_wrist_joint(joint: MeshInstance3D, wrist_pos: Vector3, forearm_node: Node3D, glove_basis: Basis) -> void:
	if joint == null:
		return
	var wrist_basis: Basis = glove_basis.orthonormalized()
	if forearm_node != null:
		var forearm_ortho: Basis = forearm_node.transform.basis.orthonormalized()
		wrist_basis = forearm_ortho.slerp(wrist_basis, 0.50)
	joint.transform = Transform3D(wrist_basis.scaled(Vector3(1.02, 0.88, 1.12)), wrist_pos)


func _place_tie_rod(rod: Node3D, p_a: Vector3, p_b: Vector3) -> void:
	if rod == null:
		return
	var diff: Vector3 = p_b - p_a
	var length: float = maxf(0.05, diff.length())
	var y_axis: Vector3 = diff / length
	var up_ref: Vector3 = Vector3.UP if absf(y_axis.dot(Vector3.UP)) < 0.96 else Vector3.RIGHT
	var x_axis: Vector3 = up_ref.cross(y_axis).normalized()
	var z_axis: Vector3 = y_axis.cross(x_axis).normalized()
	rod.transform = Transform3D(
		Basis(x_axis, y_axis * (length / TIE_ROD_NOMINAL_LEN), z_axis),
		(p_a + p_b) * 0.5
	)


func _update_steering_linkage() -> void:
	if _wheel_mount == null or _steering_wheel == null or _front_pivot_l == null or _front_pivot_r == null:
		return
	var col_xform: Transform3D = _wheel_mount.transform * _steering_wheel.transform
	var pitman_l: Vector3 = col_xform * PITMAN_EAR_L
	var pitman_r: Vector3 = col_xform * PITMAN_EAR_R
	var knuckle_l: Vector3 = _front_pivot_l.transform * KNUCKLE_BJ_IN_PIVOT_L
	var knuckle_r: Vector3 = _front_pivot_r.transform * KNUCKLE_BJ_IN_PIVOT_R
	_place_tie_rod(_tie_rod_l, pitman_l, knuckle_l)
	_place_tie_rod(_tie_rod_r, pitman_r, knuckle_r)


func _update_driver_ik(delta: float) -> void:
	if _wheel_mount == null or _steering_wheel == null:
		return

	var sway_x: float = clampf(-lateral_g * 0.014, -0.018, 0.018)
	var sway_z: float = clampf(-longitudinal_g * 0.018, -0.016, 0.018)
	if _driver_torso != null:
		_driver_torso.position = Vector3(sway_x, 0.0, sway_z)
		_driver_torso.rotation.x = TORSO_RECLINE_RAD + clampf(longitudinal_g * 0.025, -0.04, 0.04)
		_driver_torso.rotation.z = clampf(lateral_g * 0.045, -0.06, 0.06)

	var col_xform: Transform3D = _wheel_mount.transform * _steering_wheel.transform
	var l_rim: Vector3 = col_xform * GRIP_OFFSET_L
	var r_rim: Vector3 = col_xform * GRIP_OFFSET_R
	var wheel_up: Vector3 = col_xform.basis.y.normalized()

	var l_turn: float = clampf(steer_input, -1.0, 1.0)
	var r_turn: float = clampf(-steer_input, -1.0, 1.0)
	var l_push: float = maxf(0.0, l_turn)
	var l_pull: float = maxf(0.0, -l_turn)
	var r_push: float = maxf(0.0, r_turn)
	var r_pull: float = maxf(0.0, -r_turn)

	# Протракция и ретракция плечевого пояса от базовой посадки с наклоном спины ~28 deg
	var reach_l: float = clampf(-l_rim.z - 0.36, 0.0, 0.08)
	var reach_r: float = clampf(-r_rim.z - 0.36, 0.0, 0.08)
	var l_shoulder := Vector3(
		SHOULDER_BASE_L.x + sway_x + l_push * 0.018 - l_pull * 0.010,
		SHOULDER_BASE_L.y + l_push * 0.012 - l_pull * 0.012,
		SHOULDER_BASE_L.z + sway_z - reach_l * 0.42 - l_push * 0.026 + l_pull * 0.020
	)
	var r_shoulder := Vector3(
		SHOULDER_BASE_R.x + sway_x - r_push * 0.018 + r_pull * 0.010,
		SHOULDER_BASE_R.y + r_push * 0.012 - r_pull * 0.012,
		SHOULDER_BASE_R.z + sway_z - reach_r * 0.42 - r_push * 0.026 + r_pull * 0.020
	)

	# Локти слегка опущены и отведены в стороны (угол в локтях ~90-110 deg)
	var l_pole_target := Vector3(
		-0.55 - l_push * 0.14 + l_pull * 0.12,
		-0.78 + l_push * 0.36 - l_pull * 0.20,
		0.28 - l_push * 0.14 + l_pull * 0.16
	)
	var r_pole_target := Vector3(
		0.55 + r_push * 0.14 - r_pull * 0.12,
		-0.78 + r_push * 0.36 - r_pull * 0.20,
		0.28 - r_push * 0.14 + r_pull * 0.16
	)

	var pole_alpha: float = 1.0 if delta <= 0.0 else clampf(delta * 18.0, 0.0, 1.0)
	_l_pole_smooth = _l_pole_smooth.lerp(l_pole_target, pole_alpha)
	_r_pole_smooth = _r_pole_smooth.lerp(r_pole_target, pole_alpha)

	# Двухпроходный расчёт: сначала точка запястья по предварительному локтю, затем точное выравнивание предплечья и кисти
	var l_elbow_est: Vector3 = _solve_two_bone_ik(l_shoulder, l_rim, UPPER_ARM_LEN, FOREARM_LEN + GRIP_WRIST_DIST, _l_pole_smooth)
	var r_elbow_est: Vector3 = _solve_two_bone_ik(r_shoulder, r_rim, UPPER_ARM_LEN, FOREARM_LEN + GRIP_WRIST_DIST, _r_pole_smooth)

	var l_dir_est: Vector3 = (l_rim - l_elbow_est).normalized()
	var r_dir_est: Vector3 = (r_rim - r_elbow_est).normalized()

	var l_wrist: Vector3 = l_rim - l_dir_est * GRIP_WRIST_DIST
	var r_wrist: Vector3 = r_rim - r_dir_est * GRIP_WRIST_DIST

	var l_elbow: Vector3 = _solve_two_bone_ik(l_shoulder, l_wrist, UPPER_ARM_LEN, FOREARM_LEN, _l_pole_smooth)
	var r_elbow: Vector3 = _solve_two_bone_ik(r_shoulder, r_wrist, UPPER_ARM_LEN, FOREARM_LEN, _r_pole_smooth)

	var l_forearm_dir: Vector3 = (l_rim - l_wrist).normalized()
	var r_forearm_dir: Vector3 = (r_rim - r_wrist).normalized()

	var l_pronate_bias: float = clampf(0.60 + l_pull * 0.16 - l_push * 0.12, 0.35, 0.85)
	var r_pronate_bias: float = clampf(0.60 + r_pull * 0.16 - r_push * 0.12, 0.35, 0.85)
	var l_forearm_up: Vector3 = Vector3.UP.lerp(wheel_up, l_pronate_bias)
	l_forearm_up = l_forearm_up.normalized() if l_forearm_up.length_squared() > 0.001 else Vector3.UP
	var r_forearm_up: Vector3 = Vector3.UP.lerp(wheel_up, r_pronate_bias)
	r_forearm_up = r_forearm_up.normalized() if r_forearm_up.length_squared() > 0.001 else Vector3.UP
	var l_upper_up: Vector3 = Vector3.UP.lerp(l_forearm_up, 0.35).normalized()
	var r_upper_up: Vector3 = Vector3.UP.lerp(r_forearm_up, 0.35).normalized()

	_place_limb_segment(_l_upper_arm, l_shoulder, l_elbow, l_upper_up, UPPER_ARM_LEN)
	_place_limb_segment(_l_forearm, l_elbow, l_wrist, l_forearm_up, FOREARM_LEN)
	_place_limb_segment(_r_upper_arm, r_shoulder, r_elbow, r_upper_up, UPPER_ARM_LEN)
	_place_limb_segment(_r_forearm, r_elbow, r_wrist, r_forearm_up, FOREARM_LEN)

	var l_glove_basis: Basis = _compute_glove_basis(l_forearm_dir, wheel_up, true, l_turn)
	var r_glove_basis: Basis = _compute_glove_basis(r_forearm_dir, wheel_up, false, r_turn)

	if _left_grip != null:
		_left_grip.transform = Transform3D(l_glove_basis, l_wrist)
	if _right_grip != null:
		_right_grip.transform = Transform3D(r_glove_basis, r_wrist)

	_place_wrist_joint(_l_wrist_joint, l_wrist, _l_forearm, l_glove_basis)
	_place_wrist_joint(_r_wrist_joint, r_wrist, _r_forearm, r_glove_basis)

	if _gas_pedal != null:
		_gas_pedal.rotation.x = deg_to_rad(lerpf(PEDAL_REST_DEG, PEDAL_PRESS_DEG, _throttle_smooth))
	if _brake_pedal != null:
		_brake_pedal.rotation.x = deg_to_rad(lerpf(PEDAL_REST_DEG, PEDAL_PRESS_DEG, _brake_smooth))

	var l_hip: Vector3 = Vector3(-0.105 + sway_x * 0.5, 0.035, 0.010 + sway_z * 0.4)
	var r_hip: Vector3 = Vector3(0.105 + sway_x * 0.5, 0.035, 0.010 + sway_z * 0.4)

	var l_ankle: Vector3 = _place_foot_on_pedal(_l_foot, _brake_pedal, BRAKE_CONTACT_LOCAL, _brake_smooth, deg_to_rad(6.0))
	var r_ankle: Vector3 = _place_foot_on_pedal(_r_foot, _gas_pedal, GAS_CONTACT_LOCAL, _throttle_smooth, deg_to_rad(-6.0))

	var l_knee: Vector3 = _solve_two_bone_ik(l_hip, l_ankle, THIGH_LEN, SHIN_LEN, Vector3(-0.28, 0.96, 0.08))
	var r_knee: Vector3 = _solve_two_bone_ik(r_hip, r_ankle, THIGH_LEN, SHIN_LEN, Vector3(0.28, 0.96, 0.08))

	_place_limb_segment(_l_thigh, l_hip, l_knee, Vector3.UP, THIGH_LEN)
	_place_limb_segment(_l_shin, l_knee, l_ankle, Vector3.UP, SHIN_LEN)
	_place_limb_segment(_r_thigh, r_hip, r_knee, Vector3.UP, THIGH_LEN)
	_place_limb_segment(_r_shin, r_knee, r_ankle, Vector3.UP, SHIN_LEN)


func _place_foot_on_pedal(foot_node: Node3D, pedal_node: Node3D, contact_local: Vector3, press_amount: float, splay_yaw: float) -> Vector3:
	if pedal_node == null:
		return Vector3.ZERO
	var contact_kart: Vector3 = pedal_node.transform * contact_local
	var pitch_rad: float = deg_to_rad(lerpf(FOOT_REST_PITCH_DEG, FOOT_PRESS_PITCH_DEG, press_amount))
	var foot_basis: Basis = Basis.from_euler(Vector3(pitch_rad, splay_yaw, 0.0))
	var ankle: Vector3 = contact_kart - (foot_basis * FOOT_BALL_LOCAL)
	var heel_y: float = ankle.y + (foot_basis * FOOT_HEEL_LOCAL).y
	if heel_y < FLOOR_TOP_Y:
		ankle.y += (FLOOR_TOP_Y - heel_y)
	if foot_node != null:
		foot_node.transform = Transform3D(foot_basis, ankle)
	return ankle


func _build_steering_dash_telemetry() -> void:
	if _steering_wheel == null:
		return
	var dash_root := Node3D.new()
	dash_root.position = Vector3(0.0, 0.038, 0.0345)
	_steering_wheel.add_child(dash_root)

	_rpm_led_mats.clear()
	for i in range(10):
		var led := MeshInstance3D.new()
		var qm := QuadMesh.new()
		qm.size = Vector2(0.0076, 0.0046)
		var lm := StandardMaterial3D.new()
		lm.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		lm.albedo_color = Color(0.06, 0.12, 0.18)
		lm.emission_enabled = false
		lm.emission_energy_multiplier = 2.6
		qm.material = lm
		led.mesh = qm
		led.position = Vector3(-0.045 + float(i) * 0.010, 0.0305, 0.0045)
		dash_root.add_child(led)
		_rpm_led_mats.append(lm)

	_dash_speed_label = Label3D.new()
	_dash_speed_label.position = Vector3(0.0, 0.006, 0.001)
	_dash_speed_label.text = "00"
	_dash_speed_label.font_size = 74
	_dash_speed_label.pixel_size = 0.00040
	_dash_speed_label.modulate = Color(0.03, 0.08, 0.13)
	_dash_speed_label.outline_size = 0
	_dash_speed_label.double_sided = false
	dash_root.add_child(_dash_speed_label)

	var kmh_sub := Label3D.new()
	kmh_sub.position = Vector3(0.0, -0.009, 0.001)
	kmh_sub.text = "KM/H"
	kmh_sub.font_size = 22
	kmh_sub.pixel_size = 0.00030
	kmh_sub.modulate = Color(0.04, 0.14, 0.21)
	kmh_sub.outline_size = 0
	kmh_sub.double_sided = false
	dash_root.add_child(kmh_sub)

	_dash_lap_label = Label3D.new()
	_dash_lap_label.position = Vector3(-0.028, -0.0185, 0.001)
	_dash_lap_label.text = "00:00.00"
	_dash_lap_label.font_size = 26
	_dash_lap_label.pixel_size = 0.00026
	_dash_lap_label.modulate = Color(0.03, 0.09, 0.14)
	_dash_lap_label.outline_size = 0
	_dash_lap_label.double_sided = false
	dash_root.add_child(_dash_lap_label)

	_dash_delta_mat = StandardMaterial3D.new()
	_dash_delta_mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	_dash_delta_mat.albedo_color = Color(0.08, 0.18, 0.25)
	var d_bg := MeshInstance3D.new()
	var dq := QuadMesh.new()
	dq.size = Vector2(0.034, 0.011)
	dq.material = _dash_delta_mat
	d_bg.mesh = dq
	d_bg.position = Vector3(0.032, -0.0185, 0.0005)
	dash_root.add_child(d_bg)

	_dash_delta_label = Label3D.new()
	_dash_delta_label.position = Vector3(0.032, -0.0185, 0.0015)
	_dash_delta_label.text = "0.00"
	_dash_delta_label.font_size = 24
	_dash_delta_label.pixel_size = 0.00026
	_dash_delta_label.modulate = Color(0.95, 0.98, 1.0)
	_dash_delta_label.outline_size = 0
	_dash_delta_label.double_sided = false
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
	_spark_particles.position = Vector3(0.0, 0.24, -0.94)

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


func apply_collision_impulse(impulse_world: Vector3, hit_pos_world: Vector3) -> void:
	if not impulse_world.is_finite() or not hit_pos_world.is_finite():
		return
	var mass_safe: float = maxf(60.0, total_mass_kg)
	var dv_x: float = impulse_world.x / mass_safe
	var dv_z: float = impulse_world.z / mass_safe
	velocity.x += dv_x
	velocity.z += dv_z
	var imp_h := Vector3(impulse_world.x, 0.0, impulse_world.z)
	var imp_len: float = imp_h.length()
	if imp_len > 1.0:
		var n: Vector3 = imp_h / imp_len
		var r_vec: Vector3 = hit_pos_world - global_position
		var yaw_lever: float = r_vec.z * n.x - r_vec.x * n.z
		var dv_mag: float = sqrt(dv_x * dv_x + dv_z * dv_z)
		_angular_vel = clampf(_angular_vel + yaw_lever * dv_mag * opponent_yaw_kick, -4.8, 4.8)
		_grip_loss_timer = maxf(_grip_loss_timer, clampf(dv_mag * 0.055, 0.08, 0.34))
		if _hit_cooldown <= 0.0:
			var intensity: float = clampf(dv_mag / maxf(1.0, max_speed * 0.65), 0.15, 1.0)
			wall_hit.emit(intensity)
			kart_hit.emit(intensity)
			_hit_cooldown = 0.24


func reset_to_start() -> void:
	global_position = Vector3(0.0, 0.06, 20.0)
	rotation = Vector3.ZERO
	velocity = Vector3.ZERO
	throttle_input = 0.0
	brake_input = 0.0
	steer_input = 0.0
	slider_steer_value = 0.0
	touch_throttle = 0.0
	touch_brake = 0.0
	current_forward_speed = 0.0
	current_side_speed = 0.0
	_prev_forward_vel = 0.0
	longitudinal_g = 0.0
	lateral_g = 0.0
	_angular_vel = 0.0
	_rear_locked = false
	_grip_loss_timer = 0.0
	_hit_cooldown = 0.0
	_throttle_smooth = 0.0
	_brake_smooth = 0.0
	_wheel_bump_phase = 0.0
	_l_pole_smooth = Vector3(-0.55, -0.78, 0.28)
	_r_pole_smooth = Vector3(0.55, -0.78, 0.28)
	_engine_rpm = engine_idle_rpm
	_clutch_lock = 0.0
	current_rpm_ratio = 0.10
	for w in [_front_spin_l, _front_spin_r, _rear_spin_l, _rear_spin_r]:
		if w != null:
			w.rotation = Vector3.ZERO
	if _spark_particles != null:
		_spark_particles.emitting = false
	_update_visuals(0.0)


func _physics_process(delta: float) -> void:
	if _hit_cooldown > 0.0:
		_hit_cooldown = maxf(0.0, _hit_cooldown - delta)
	if _grip_loss_timer > 0.0:
		_grip_loss_timer = maxf(0.0, _grip_loss_timer - delta)

	if controls_paused:
		return

	_read_inputs(delta)
	_apply_physics(delta)
	_update_visuals(delta)


func _read_inputs(delta: float) -> void:
	var sm: Node = get_node_or_null("/root/SettingsManager")
	var steer_mode: int = 1
	var sens: float = 1.65
	var inv: float = 1.0
	if sm != null:
		var sm_v: Variant = sm.get("steer_mode")
		if sm_v != null:
			steer_mode = int(sm_v)
		var sens_v: Variant = sm.get("steer_sensitivity")
		if sens_v != null and is_finite(float(sens_v)):
			sens = float(sens_v)
		var inv_v: Variant = sm.get("gyro_invert")
		if inv_v != null and bool(inv_v):
			inv = -1.0

	var target_steer: float = 0.0
	if steer_mode == 0 and OS.has_feature("mobile"):
		var raw: Vector3 = _read_tilt_axis()
		if not _gyro_ready:
			_gyro_zero = raw.y
			_gyro_ready = true
		var orient: int = DisplayServer.screen_get_orientation()
		var orient_sign: float = -1.0 if orient == DisplayServer.SCREEN_REVERSE_LANDSCAPE else 1.0
		var tilt_val: float = (raw.y - _gyro_zero) / 9.81 * 2.4 * sens * inv * orient_sign
		var deadzone: float = 0.04
		if absf(tilt_val) < deadzone:
			tilt_val = 0.0
		else:
			tilt_val = signf(tilt_val) * (absf(tilt_val) - deadzone) / (1.0 - deadzone)
		target_steer = clampf(tilt_val, -1.0, 1.0)
	else:
		target_steer = slider_steer_value
		var kb_steer: float = Input.get_axis("ui_left", "ui_right")
		if absf(kb_steer) > 0.01:
			target_steer = kb_steer

	steer_input = lerpf(steer_input, target_steer, clampf(delta * 15.0, 0.0, 1.0))

	var kb_gas: float = 1.0 if (Input.is_key_pressed(KEY_W) or Input.is_key_pressed(KEY_UP)) else 0.0
	var kb_brk: float = 1.0 if (Input.is_key_pressed(KEY_S) or Input.is_key_pressed(KEY_DOWN)) else 0.0
	throttle_input = maxf(touch_throttle, kb_gas)
	brake_input = maxf(touch_brake, kb_brk)

	_throttle_smooth = lerpf(_throttle_smooth, throttle_input, clampf(delta * 12.0, 0.0, 1.0))
	_brake_smooth = lerpf(_brake_smooth, brake_input, clampf(delta * 14.0, 0.0, 1.0))


func _gx270_torque_curve(rpm: float) -> float:
	if rpm <= 2500.0:
		var t_low: float = clampf((rpm - engine_idle_rpm) / maxf(1.0, 2500.0 - engine_idle_rpm), 0.0, 1.0)
		return engine_peak_torque_nm * lerpf(0.76, 1.0, t_low)
	if rpm <= 3600.0:
		var t_mid: float = (rpm - 2500.0) / (3600.0 - 2500.0)
		return engine_peak_torque_nm * lerpf(1.0, 0.874, t_mid)
	var t_gov: float = clampf((rpm - 3600.0) / maxf(1.0, engine_max_rpm + 90.0 - 3600.0), 0.0, 1.0)
	return engine_peak_torque_nm * 0.874 * (1.0 - t_gov)


func _apply_physics(delta: float) -> void:
	if not is_on_floor():
		velocity.y -= _gravity * delta
	else:
		velocity.y = 0.0

	var mass_safe: float = maxf(60.0, total_mass_kg)
	var prev_fwd_dir: Vector3 = -global_transform.basis.z
	var prev_right_dir: Vector3 = global_transform.basis.x
	var world_h_vel := Vector3(velocity.x, 0.0, velocity.z)

	var forward_vel: float = world_h_vel.dot(prev_fwd_dir)
	var side_vel: float = world_h_vel.dot(prev_right_dir)

	var long_accel_est: float = clampf(longitudinal_g * _gravity, -7.5, 7.5)
	var weight_transfer_n: float = mass_safe * (-long_accel_est) * cg_height_m / maxf(0.4, wheelbase_m)
	var rear_load_n: float = clampf(
		mass_safe * _gravity * (1.0 - front_weight_fraction) - weight_transfer_n,
		mass_safe * _gravity * 0.25,
		mass_safe * _gravity * 0.82
	)
	var front_load_ratio: float = clampf(1.0 - (rear_load_n / (mass_safe * _gravity)), 0.26, 0.72)

	var final_ratio: float = 3.11
	var wheel_rpm: float = 0.0 if _rear_locked else (absf(forward_vel) / (TAU * REAR_WHEEL_RADIUS) * 60.0)
	var driven_rpm: float = wheel_rpm * final_ratio
	var eff_throttle: float = _throttle_smooth
	if _brake_smooth > 0.25 and forward_vel > -0.15:
		eff_throttle *= clampf(1.0 - (_brake_smooth - 0.25) * 1.4, 0.0, 1.0)

	var target_rpm: float = maxf(engine_idle_rpm, driven_rpm)
	if eff_throttle > 0.02:
		target_rpm = maxf(target_rpm, lerpf(engine_idle_rpm, clutch_lock_rpm + 220.0, eff_throttle))
	_engine_rpm = lerpf(_engine_rpm, clampf(target_rpm, engine_idle_rpm, engine_max_rpm + 90.0), clampf(delta * 8.5, 0.0, 1.0))
	_clutch_lock = clampf((_engine_rpm - clutch_engage_rpm) / maxf(1.0, clutch_lock_rpm - clutch_engage_rpm), 0.0, 1.0)

	if eff_throttle > 0.01:
		var eng_tq: float = _gx270_torque_curve(_engine_rpm)
		var wheel_force: float = (eng_tq * final_ratio / REAR_WHEEL_RADIUS) * eff_throttle * lerpf(0.55, 1.0, _clutch_lock) * drivetrain_boost
		var gov_fade: float = clampf(1.0 - pow(clampf(forward_vel / maxf(1.0, max_speed), 0.0, 1.0), 4.0), 0.0, 1.0)
		var thrust_accel: float = (wheel_force * gov_fade / mass_safe) * delta
		if forward_vel < -0.05:
			var rollback_catch_accel: float = maxf(thrust_accel * 1.65, 11.5 * eff_throttle * delta)
			forward_vel = minf(forward_vel + rollback_catch_accel, 0.35)
		else:
			forward_vel += thrust_accel

	_rear_locked = false
	if _brake_smooth > 0.01:
		if forward_vel > 0.35:
			var max_rear_brake_n: float = rear_load_n * tire_mu
			var req_brake_n: float = max_rear_brake_n * 1.18 * _brake_smooth
			if req_brake_n > max_rear_brake_n * 0.96 and forward_vel > 3.2 and (absf(steer_input) > 0.22 or _brake_smooth > 0.92):
				_rear_locked = true
			var applied_brake_n: float = minf(req_brake_n, max_rear_brake_n)
			if _rear_locked:
				applied_brake_n *= 0.84
			forward_vel -= (applied_brake_n / mass_safe) * delta
			if forward_vel < 0.0:
				forward_vel = 0.0
		elif forward_vel > 0.05:
			forward_vel = move_toward(forward_vel, 0.0, 7.5 * _brake_smooth * delta)
		elif throttle_input <= 0.05:
			forward_vel = maxf(forward_vel - 2.8 * _brake_smooth * delta, -3.5)
		elif forward_vel < -0.05:
			forward_vel = move_toward(forward_vel, 0.0, 9.5 * _brake_smooth * delta)

	var roll_n: float = mass_safe * _gravity * rolling_resistance_coeff
	var engine_drag_n: float = 28.0 * _clutch_lock if eff_throttle <= 0.02 else 0.0
	var aero_n: float = aero_drag_factor * forward_vel * absf(forward_vel)
	if absf(forward_vel) > 0.05:
		var sign_v: float = 1.0 if forward_vel > 0.0 else -1.0
		var drag_decel: float = (roll_n + engine_drag_n + absf(aero_n)) / mass_safe
		forward_vel = move_toward(forward_vel, 0.0, drag_decel * delta)
		if sign_v < 0.0 and forward_vel > 0.0:
			forward_vel = 0.0
	elif eff_throttle <= 0.02 and _brake_smooth <= 0.02:
		forward_vel = 0.0

	var v_abs: float = absf(forward_vel)
	var front_bite_mult: float = clampf(lerpf(0.84, 1.24, (front_load_ratio - 0.34) / 0.24), 0.84, 1.24)
	var speed_factor: float = clampf(v_abs / 2.2, 0.0, 1.0)
	var turn_dir: float = 1.0 if forward_vel >= -0.1 else -1.0
	var geo_max_yaw: float = v_abs / 2.95
	var grip_max_yaw: float = (tire_mu * _gravity * 1.22 * front_bite_mult) / maxf(v_abs, 2.8)
	var eff_max_yaw: float = minf(steering_speed, minf(geo_max_yaw, grip_max_yaw))
	var steer_yaw_rate: float = -steer_input * eff_max_yaw * speed_factor * turn_dir

	var impact_damp: float = 5.4 if _grip_loss_timer > 0.0 else 8.8
	_angular_vel = move_toward(_angular_vel, 0.0, impact_damp * delta)
	var lock_oversteer: float = -steer_input * 0.55 * clampf(v_abs / 10.0, 0.0, 1.0) if _rear_locked else 0.0
	rotate_y((steer_yaw_rate + _angular_vel + lock_oversteer) * delta)

	var forward_dir: Vector3 = -global_transform.basis.z
	var right_dir: Vector3 = global_transform.basis.x
	var post_rot_vel: Vector3 = prev_fwd_dir * forward_vel + prev_right_dir * side_vel
	var fwd_after_rot: float = post_rot_vel.dot(forward_dir)
	var side_before_tire: float = post_rot_vel.dot(right_dir)

	var impact_grip_mult: float = 0.58 if _grip_loss_timer > 0.0 else 1.0
	var lock_grip_mult: float = 0.48 if _rear_locked else 1.0
	var max_lat_accel: float = tire_mu * _gravity * 1.22 * impact_grip_mult * lock_grip_mult
	var applied_lat_accel: float = minf(absf(side_before_tire) * lateral_grip, max_lat_accel)
	var side_vel_new: float = move_toward(side_before_tire, 0.0, applied_lat_accel * delta)

	var fwd_new: float = fwd_after_rot
	var scrub_loss: float = absf(side_vel_new) * clampf(absf(side_vel_new) * 0.24, 0.0, 2.2)
	if absf(fwd_new) > 0.2:
		fwd_new = move_toward(fwd_new, 0.0, scrub_loss * delta)
	elif eff_throttle <= 0.02 and _brake_smooth <= 0.02 and absf(fwd_new) < 0.03 and absf(side_vel_new) < 0.03:
		fwd_new = 0.0
		side_vel_new = 0.0

	if delta > 0.0001:
		var inst_long_g: float = clampf((fwd_new - _prev_forward_vel) / delta / _gravity, -2.5, 2.5)
		var inst_lat_g: float = clampf((side_vel_new - side_before_tire) / delta / _gravity, -2.5, 2.5)
		var g_alpha: float = clampf(delta * 10.8, 0.0, 1.0)
		longitudinal_g = lerpf(longitudinal_g, inst_long_g, g_alpha)
		lateral_g = lerpf(lateral_g, inst_lat_g, g_alpha)

	var pre_h_vel: Vector3 = forward_dir * fwd_new + right_dir * side_vel_new
	velocity.x = pre_h_vel.x
	velocity.z = pre_h_vel.z

	move_and_slide()

	var col_count: int = get_slide_collision_count()
	if col_count > 0:
		var cur_vel: Vector3 = Vector3(pre_h_vel.x, 0.0, pre_h_vel.z)
		var resolved_any: bool = false
		var best_impact: float = 0.0
		var hit_is_opponent: bool = false
		var hit_world_pos: Vector3 = global_position
		var seen_ids: Array[int] = []

		for i in range(col_count):
			var col: KinematicCollision3D = get_slide_collision(i)
			if col == null:
				continue
			var raw_n: Vector3 = col.get_normal()
			if not raw_n.is_finite() or absf(raw_n.y) >= 0.45:
				continue
			var cid: int = col.get_collider_id()
			if seen_ids.has(cid):
				continue
			seen_ids.append(cid)

			var n_flat := Vector3(raw_n.x, 0.0, raw_n.z)
			if n_flat.length_squared() < 0.01:
				continue
			var n: Vector3 = n_flat.normalized()
			var hit_pos: Vector3 = col.get_position()
			var r_vec: Vector3 = hit_pos - global_position
			var yaw_lever: float = r_vec.z * n.x - r_vec.x * n.z

			var collider_obj: Object = col.get_collider()
			var is_opp: bool = false
			if collider_obj is Node:
				var cnode: Node = collider_obj as Node
				is_opp = cnode.is_in_group("opponent_kart") or (collider_obj is CharacterBody3D and cnode != self)

			if is_opp:
				var opp_body: Node = collider_obj as Node
				var opp_mass: float = mass_safe
				var opp_mass_var: Variant = opp_body.get("total_mass_kg")
				if opp_mass_var != null:
					var om: float = float(opp_mass_var)
					if is_finite(om):
						opp_mass = maxf(60.0, om)
				var opp_vel_raw: Variant = opp_body.get("velocity")
				var opp_vel := Vector3.ZERO
				if opp_vel_raw is Vector3:
					var ov: Vector3 = opp_vel_raw
					if ov.is_finite():
						opp_vel = Vector3(ov.x, 0.0, ov.z)
				var v_rel: Vector3 = cur_vel - opp_vel
				var v_rel_n: float = v_rel.dot(n)
				if v_rel_n < -0.25:
					var inv_mass_sum: float = (1.0 / mass_safe) + (1.0 / opp_mass)
					var j_imp: float = -(1.0 + kart_restitution) * v_rel_n / inv_mass_sum
					var dv_player: Vector3 = n * (j_imp / mass_safe)
					var v_rel_t: Vector3 = v_rel - n * v_rel_n
					cur_vel = cur_vel + dv_player - v_rel_t * 0.16

					if opp_body.has_method("apply_collision_impulse"):
						opp_body.call("apply_collision_impulse", -n * j_imp, hit_pos)
					elif opp_body is CharacterBody3D:
						var cb: CharacterBody3D = opp_body as CharacterBody3D
						cb.velocity.x -= n.x * (j_imp / opp_mass)
						cb.velocity.z -= n.z * (j_imp / opp_mass)

					var dv_mag: float = dv_player.length()
					_angular_vel = clampf(_angular_vel + yaw_lever * dv_mag * opponent_yaw_kick, -4.8, 4.8)
					_grip_loss_timer = maxf(_grip_loss_timer, clampf(dv_mag * 0.055, 0.08, 0.34))
					_engine_rpm = maxf(engine_idle_rpm, _engine_rpm - dv_mag * 45.0)
					var imp_norm: float = clampf(absf(v_rel_n) / maxf(1.0, max_speed * 0.85), 0.15, 1.0)
					if imp_norm > best_impact:
						best_impact = imp_norm
						hit_world_pos = hit_pos
						hit_is_opponent = true
					resolved_any = true
			else:
				var v_n: float = cur_vel.dot(n)
				if v_n < -0.25:
					var approach: float = -v_n
					var v_t: Vector3 = cur_vel - n * v_n
					var eff_rest: float = lerpf(wall_restitution, wall_restitution * 0.65, clampf(approach / 16.0, 0.0, 1.0))
					var scrub: float = clampf(wall_friction * (approach / 8.0), 0.06, 0.48)
					cur_vel = v_t * (1.0 - scrub) + n * (approach * eff_rest)
					global_position += n * 0.006

					_angular_vel = clampf(_angular_vel + yaw_lever * approach * wall_yaw_kick, -4.8, 4.8)
					_grip_loss_timer = maxf(_grip_loss_timer, clampf(approach * 0.045, 0.08, 0.36))
					_engine_rpm = maxf(engine_idle_rpm, _engine_rpm - approach * 65.0)

					var imp_norm: float = clampf(approach / maxf(1.0, max_speed * 0.80), 0.15, 1.0)
					if imp_norm > best_impact:
						best_impact = imp_norm
						hit_world_pos = hit_pos
						hit_is_opponent = false
					resolved_any = true
				elif v_n < 0.0:
					var v_t_scrape: Vector3 = cur_vel - n * v_n
					cur_vel = v_t_scrape * 0.985
					resolved_any = true

		if resolved_any:
			velocity.x = cur_vel.x
			velocity.z = cur_vel.z
			if best_impact > 0.14 and _hit_cooldown <= 0.0:
				wall_hit.emit(best_impact)
				if hit_is_opponent:
					kart_hit.emit(best_impact)
				if _spark_particles != null and not hit_is_opponent and best_impact > 0.25:
					_spark_particles.global_position = hit_world_pos + Vector3(0.0, 0.15, 0.0)
					_spark_particles.restart()
				_hit_cooldown = 0.24

	forward_vel = velocity.dot(forward_dir)
	side_vel = velocity.dot(right_dir)
	_prev_forward_vel = forward_vel
	current_forward_speed = forward_vel
	current_side_speed = side_vel
	current_rpm_ratio = clampf((_engine_rpm - engine_idle_rpm) / maxf(1.0, engine_max_rpm - engine_idle_rpm), 0.10, 1.0)


func _update_visuals(delta: float) -> void:
	if _steering_wheel != null:
		_wheel_bump_phase += delta * 28.0
		var road_kick: float = sin(_wheel_bump_phase) * clampf(absf(current_forward_speed) / maxf(1.0, max_speed), 0.0, 1.0) * 0.008
		if _grip_loss_timer > 0.0:
			road_kick += sin(_wheel_bump_phase * 2.1) * 0.032
		var target_z: float = deg_to_rad(-steer_input * max_wheel_angle_deg) + road_kick
		_steering_wheel.rotation.z = lerpf(_steering_wheel.rotation.z, target_z, clampf(delta * 18.0, 0.0, 1.0) if delta > 0.0 else 1.0)

	var yaw_l: float
	var yaw_r: float
	if steer_input >= 0.0:
		yaw_r = -deg_to_rad(steer_input * max_inner_steer_deg)
		yaw_l = -deg_to_rad(steer_input * max_outer_steer_deg)
	else:
		yaw_l = -deg_to_rad(steer_input * max_inner_steer_deg)
		yaw_r = -deg_to_rad(steer_input * max_outer_steer_deg)

	if _front_pivot_l != null:
		_front_pivot_l.rotation.y = yaw_l
	if _front_pivot_r != null:
		_front_pivot_r.rotation.y = yaw_r

	if delta > 0.0:
		var front_spin_delta: float = -current_forward_speed / FRONT_WHEEL_RADIUS * delta
		if _front_spin_l != null:
			_front_spin_l.rotate_x(front_spin_delta)
		if _front_spin_r != null:
			_front_spin_r.rotate_x(front_spin_delta)

		if not _rear_locked:
			var rear_spin_delta: float = -current_forward_speed / REAR_WHEEL_RADIUS * delta
			if _rear_spin_l != null:
				_rear_spin_l.rotate_x(rear_spin_delta)
			if _rear_spin_r != null:
				_rear_spin_r.rotate_x(rear_spin_delta)

	_update_steering_linkage()
	_update_driver_ik(delta)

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
		if _dash_lap_label != null and lap_timer.has_method("format_time"):
			var cur_t_v: Variant = lap_timer.get("current_lap_time")
			var cur_t: float = float(cur_t_v) if cur_t_v != null else 0.0
			_dash_lap_label.text = str(lap_timer.call("format_time", cur_t))
		if _dash_delta_label != null and _dash_delta_mat != null:
			var has_delta_v: Variant = lap_timer.get("has_delta_val")
			var d_v: Variant = lap_timer.get("last_delta")
			if has_delta_v != null and bool(has_delta_v) and d_v != null:
				var d: float = float(d_v)
				if absf(d) < 0.005:
					d = 0.0
				_dash_delta_label.text = ("%.2f" % d) if d <= 0.0 else ("+%.2f" % d)
				_dash_delta_mat.albedo_color = Color(0.05, 0.44, 0.15) if d <= 0.0 else Color(0.84, 0.16, 0.16)
			else:
				_dash_delta_label.text = "0.00"
				_dash_delta_mat.albedo_color = Color(0.08, 0.18, 0.25)


func get_speed_kmh() -> float:
	return absf(current_forward_speed) * 3.6


func get_side_slip() -> float:
	return absf(current_side_speed)

Если нужно синхронизировать и верхнюю опору рулевой колонки в build_kart.py — напиши «далее».
