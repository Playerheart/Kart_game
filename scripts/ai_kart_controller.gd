extends CharacterBody3D

signal kart_hit(intensity: float)

const FRONT_WHEEL_RADIUS: float = 0.135
const REAR_WHEEL_RADIUS: float = 0.145
const KINGPIN_L := Vector3(-0.422, 0.135, -0.520)
const KINGPIN_R := Vector3(0.422, 0.135, -0.520)
const REAR_WHEEL_POS_L := Vector3(-0.550, 0.145, 0.520)
const REAR_WHEEL_POS_R := Vector3(0.550, 0.145, 0.520)
const WHEEL_OFFSET_FROM_KP: float = 0.068
const MAX_INNER_STEER_DEG: float = 27.5
const MAX_OUTER_STEER_DEG: float = 21.0

@export var driver_name: String = "AI Kart"
@export var total_mass_kg: float = 228.0
@export var max_speed: float = 17.6
@export var accel_force: float = 14.5
@export var brake_force: float = 18.0
@export var steering_speed: float = 2.65
@export var lateral_grip: float = 7.4
@export var lookahead_distance: float = 6.2
@export var pace_multiplier: float = 0.96
@export var kart_restitution: float = 0.50
@export var collision_yaw_kick: float = 0.48
@export var body_tint: Color = Color(0.14, 0.46, 0.92, 1.0)
@export var model_path: String = "res://models/opponent_kart_blue.glb"
@export var fallback_model_path: String = "res://models/kart_chassis.glb"
@export var overtake_lateral_offset: float = 0.95

var waypoints: PackedVector3Array = PackedVector3Array()
var grid_transform: Transform3D = Transform3D.IDENTITY
var controls_paused: bool = false
var current_forward_speed: float = 0.0
var current_side_speed: float = 0.0
var current_rpm_ratio: float = 0.14
var throttle_input: float = 0.0
var brake_input: float = 0.0
var steer_input: float = 0.0

var _waypoint_idx: int = 0
var _angular_vel: float = 0.0
var _grip_loss_timer: float = 0.0
var _hit_cooldown: float = 0.0
var _gravity: float = 9.81
var _stuck_timer: float = 0.0
var _reverse_timer: float = 0.0

var _front_pivot_l: Node3D
var _front_pivot_r: Node3D
var _front_spin_l: Node3D
var _front_spin_r: Node3D
var _rear_spin_l: Node3D
var _rear_spin_r: Node3D
var _spark_particles: CPUParticles3D


func _ready() -> void:
	add_to_group("opponent_kart")
	_build_collider()
	_build_under_shadow()
	_build_visual_kart()
	_build_spark_fx()
	grid_transform = global_transform


func set_waypoints(points: PackedVector3Array, start_index: int = 0) -> void:
	waypoints = points
	if waypoints.is_empty():
		_waypoint_idx = 0
		return
	_waypoint_idx = posmod(start_index, waypoints.size())


func reset_to_grid(xform: Transform3D, start_waypoint_index: int = -1) -> void:
	grid_transform = xform
	global_transform = xform
	velocity = Vector3.ZERO
	current_forward_speed = 0.0
	current_side_speed = 0.0
	current_rpm_ratio = 0.14
	throttle_input = 0.0
	brake_input = 0.0
	steer_input = 0.0
	_angular_vel = 0.0
	_grip_loss_timer = 0.0
	_hit_cooldown = 0.0
	_stuck_timer = 0.0
	_reverse_timer = 0.0
	if not waypoints.is_empty():
		if start_waypoint_index >= 0:
			_waypoint_idx = posmod(start_waypoint_index, waypoints.size())
		else:
			_waypoint_idx = _find_nearest_waypoint_index(global_position)
	if _spark_particles != null:
		_spark_particles.emitting = false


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
		_angular_vel = clampf(_angular_vel + yaw_lever * dv_mag * collision_yaw_kick, -4.6, 4.6)
		_grip_loss_timer = maxf(_grip_loss_timer, clampf(dv_mag * 0.05, 0.08, 0.32))
		if _hit_cooldown <= 0.0:
			var intensity: float = clampf(dv_mag / maxf(1.0, max_speed * 0.65), 0.15, 1.0)
			kart_hit.emit(intensity)
			_hit_cooldown = 0.24


func _build_collider() -> void:
	var col := CollisionShape3D.new()
	var shp := BoxShape3D.new()
	shp.size = Vector3(1.48, 0.56, 1.86)
	col.shape = shp
	col.position = Vector3(0.0, 0.28, 0.015)
	add_child(col)


func _build_under_shadow() -> void:
	var grad := Gradient.new()
	grad.set_color(0, Color(0.0, 0.0, 0.0, 0.65))
	grad.set_color(1, Color(0.0, 0.0, 0.0, 0.0))
	var tex := GradientTexture2D.new()
	tex.gradient = grad
	tex.width = 64
	tex.height = 64
	tex.fill = GradientTexture2D.FILL_RADIAL
	tex.fill_from = Vector2(0.5, 0.5)
	tex.fill_to = Vector2(1.0, 0.5)

	var mat := StandardMaterial3D.new()
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	mat.albedo_texture = tex

	var qm := QuadMesh.new()
	qm.size = Vector2(1.90, 2.50)
	qm.material = mat
	var sh := MeshInstance3D.new()
	sh.mesh = qm
	sh.position = Vector3(0.0, 0.018, 0.015)
	sh.rotation.x = -PI * 0.5
	sh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(sh)


func _load_glb_tinted(path: String, tint: Color, apply_tint: bool = true) -> Node3D:
	if not ResourceLoader.exists(path):
		return null
	var packed: Resource = load(path)
	if not (packed is PackedScene):
		return null
	var inst: Node = (packed as PackedScene).instantiate()
	if not (inst is Node3D):
		return null
	var root := inst as Node3D
	var stack: Array[Node] = [root]
	while not stack.is_empty():
		var cur: Node = stack.pop_back()
		if cur is MeshInstance3D:
			var mi := cur as MeshInstance3D
			if mi.mesh != null:
				var mesh: Mesh = mi.mesh
				for s in range(mesh.get_surface_count()):
					var orig: Material = mesh.surface_get_material(s)
					if orig is StandardMaterial3D:
						var mat := (orig as StandardMaterial3D).duplicate() as StandardMaterial3D
						mat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
						var mname: String = orig.resource_name.to_lower()
						if apply_tint and (mname.contains("kartred") or mname.contains("chassisred") or mname.contains("opplivery")):
							mat.albedo_color = tint
							mat.clearcoat_enabled = true
							mat.clearcoat = 0.85
							mat.clearcoat_roughness = 0.14
							mat.roughness = 0.25
							mat.metallic = 0.26
						mi.set_surface_override_material(s, mat)
		for ch in cur.get_children():
			stack.append(ch)
	return root


func _build_visual_kart() -> void:
	var body: Node3D = _load_glb_tinted(model_path, body_tint, true)
	if body == null:
		body = _load_glb_tinted(fallback_model_path, body_tint, true)
	if body != null:
		add_child(body)

	_front_pivot_l = Node3D.new()
	_front_pivot_l.position = KINGPIN_L
	add_child(_front_pivot_l)
	var hub_l := Node3D.new()
	hub_l.position = Vector3(-WHEEL_OFFSET_FROM_KP, 0.0, 0.0)
	_front_pivot_l.add_child(hub_l)
	var kn_l: Node3D = _load_glb_tinted("res://models/knuckle_left.glb", body_tint, false)
	if kn_l != null:
		hub_l.add_child(kn_l)
	_front_spin_l = Node3D.new()
	hub_l.add_child(_front_spin_l)
	var wf_l: Node3D = _load_glb_tinted("res://models/kart_wheel.glb", body_tint, false)
	if wf_l != null:
		wf_l.rotation.y = PI
		_front_spin_l.add_child(wf_l)

	_front_pivot_r = Node3D.new()
	_front_pivot_r.position = KINGPIN_R
	add_child(_front_pivot_r)
	var hub_r := Node3D.new()
	hub_r.position = Vector3(WHEEL_OFFSET_FROM_KP, 0.0, 0.0)
	_front_pivot_r.add_child(hub_r)
	var kn_r: Node3D = _load_glb_tinted("res://models/knuckle_right.glb", body_tint, false)
	if kn_r != null:
		hub_r.add_child(kn_r)
	_front_spin_r = Node3D.new()
	hub_r.add_child(_front_spin_r)
	var wf_r: Node3D = _load_glb_tinted("res://models/kart_wheel.glb", body_tint, false)
	if wf_r != null:
		_front_spin_r.add_child(wf_r)

	_rear_spin_l = Node3D.new()
	_rear_spin_l.position = REAR_WHEEL_POS_L
	add_child(_rear_spin_l)
	var wr_l: Node3D = _load_glb_tinted("res://models/kart_rear_wheel.glb", body_tint, false)
	if wr_l != null:
		wr_l.rotation.y = PI
		_rear_spin_l.add_child(wr_l)

	_rear_spin_r = Node3D.new()
	_rear_spin_r.position = REAR_WHEEL_POS_R
	add_child(_rear_spin_r)
	var wr_r: Node3D = _load_glb_tinted("res://models/kart_rear_wheel.glb", body_tint, false)
	if wr_r != null:
		_rear_spin_r.add_child(wr_r)


func _build_spark_fx() -> void:
	_spark_particles = CPUParticles3D.new()
	_spark_particles.emitting = false
	_spark_particles.one_shot = true
	_spark_particles.explosiveness = 0.90
	_spark_particles.amount = 10
	_spark_particles.lifetime = 0.28
	_spark_particles.direction = Vector3(0.0, 0.5, 1.0)
	_spark_particles.spread = 60.0
	_spark_particles.initial_velocity_min = 2.5
	_spark_particles.initial_velocity_max = 6.0
	_spark_particles.gravity = Vector3(0.0, -9.8, 0.0)
	_spark_particles.position = Vector3(0.0, 0.24, -0.94)

	var mat := StandardMaterial3D.new()
	mat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	mat.albedo_color = Color(1.0, 0.76, 0.24)
	mat.emission_enabled = true
	mat.emission = Color(1.0, 0.62, 0.14)
	mat.emission_energy_multiplier = 2.6
	var bm := BoxMesh.new()
	bm.size = Vector3(0.02, 0.02, 0.08)
	bm.material = mat
	_spark_particles.mesh = bm
	add_child(_spark_particles)


func _find_nearest_waypoint_index(pos: Vector3) -> int:
	var best_idx: int = 0
	var best_d2: float = INF
	for i in range(waypoints.size()):
		var d2: float = pos.distance_squared_to(waypoints[i])
		if d2 < best_d2:
			best_d2 = d2
			best_idx = i
	return best_idx


func _pick_lookahead_target(fwd_dir: Vector3) -> Vector3:
	var count: int = waypoints.size()
	var current: Vector3 = waypoints[_waypoint_idx]
	if global_position.distance_to(current) < 4.5:
		_waypoint_idx = (_waypoint_idx + 1) % count

	var target: Vector3 = waypoints[_waypoint_idx]
	var accum_dist: float = global_position.distance_to(target)
	var idx: int = _waypoint_idx
	var steps: int = 0
	while accum_dist < lookahead_distance and steps < count:
		var next_idx: int = (idx + 1) % count
		var seg: float = waypoints[idx].distance_to(waypoints[next_idx])
		accum_dist += seg
		idx = next_idx
		target = waypoints[idx]
		steps += 1

	# Мягкое боковое смещение при обгоне игрока впереди
	var player: Node3D = get_tree().get_first_node_in_group("player_kart") as Node3D
	if player != null and is_instance_valid(player):
		var to_player: Vector3 = player.global_position - global_position
		to_player.y = 0.0
		var dist_p: float = to_player.length()
		if dist_p > 0.8 and dist_p < 5.0 and to_player.normalized().dot(fwd_dir) > 0.86:
			var right_dir: Vector3 = global_transform.basis.x
			var side_offset: float = -overtake_lateral_offset if to_player.dot(right_dir) >= 0.0 else overtake_lateral_offset
			target += right_dir * side_offset

	return target


func _extract_safe_mass(node: Node, fallback: float) -> float:
	var val: Variant = node.get("total_mass_kg")
	if typeof(val) == TYPE_FLOAT or typeof(val) == TYPE_INT:
		var f: float = float(val)
		if is_finite(f):
			return maxf(60.0, f)
	return maxf(60.0, fallback)


func _physics_process(delta: float) -> void:
	if _hit_cooldown > 0.0:
		_hit_cooldown = maxf(0.0, _hit_cooldown - delta)
	if _grip_loss_timer > 0.0:
		_grip_loss_timer = maxf(0.0, _grip_loss_timer - delta)

	if controls_paused or waypoints.size() < 2:
		throttle_input = 0.0
		brake_input = 0.0
		steer_input = 0.0
		return

	if not is_on_floor():
		velocity.y -= _gravity * delta
	else:
		velocity.y = 0.0

	var prev_fwd: Vector3 = -global_transform.basis.z
	var prev_right: Vector3 = global_transform.basis.x
	var world_h := Vector3(velocity.x, 0.0, velocity.z)
	var fwd_vel: float = world_h.dot(prev_fwd)
	var side_vel: float = world_h.dot(prev_right)

	var target_pos: Vector3 = _pick_lookahead_target(prev_fwd)
	var to_target := Vector3(target_pos.x - global_position.x, 0.0, target_pos.z - global_position.z)
	var dist_to_target: float = maxf(0.01, to_target.length())
	var dir_to_target: Vector3 = to_target / dist_to_target

	var heading_err: float = atan2(prev_right.dot(dir_to_target), prev_fwd.dot(dir_to_target))
	var target_steer: float = clampf(heading_err * 1.65, -1.0, 1.0)
	steer_input = lerpf(steer_input, target_steer, clampf(delta * 11.0, 0.0, 1.0))

	var corner_factor: float = clampf(1.0 - absf(heading_err) * 0.85, 0.42, 1.0)
	var desired_speed: float = max_speed * pace_multiplier * corner_factor

	if _reverse_timer > 0.0:
		_reverse_timer = maxf(0.0, _reverse_timer - delta)
		throttle_input = 0.0
		brake_input = 0.85
		fwd_vel = maxf(fwd_vel - 4.0 * delta, -3.0)
	else:
		if fwd_vel < 0.8 and _stuck_timer > 1.35:
			_reverse_timer = 0.65
			_stuck_timer = 0.0
		elif absf(fwd_vel) < 0.7:
			_stuck_timer += delta
		else:
			_stuck_timer = 0.0

		if fwd_vel < desired_speed:
			throttle_input = clampf((desired_speed - fwd_vel) / 4.5, 0.25, 1.0)
			brake_input = 0.0
			fwd_vel = minf(desired_speed, fwd_vel + accel_force * throttle_input * delta)
		else:
			throttle_input = 0.0
			var excess: float = fwd_vel - desired_speed
			brake_input = clampf(excess / 5.0, 0.0, 0.9)
			fwd_vel = maxf(desired_speed, fwd_vel - brake_force * brake_input * delta)

	var v_abs: float = absf(fwd_vel)
	var speed_factor: float = clampf(v_abs / 2.2, 0.0, 1.0)
	var turn_dir: float = 1.0 if fwd_vel >= -0.1 else -1.0
	var max_yaw: float = minf(steering_speed, v_abs / 2.95)
	var yaw_rate: float = -steer_input * max_yaw * speed_factor * turn_dir

	var damp: float = 5.4 if _grip_loss_timer > 0.0 else 8.8
	_angular_vel = move_toward(_angular_vel, 0.0, damp * delta)
	rotate_y((yaw_rate + _angular_vel) * delta)

	var fwd_dir: Vector3 = -global_transform.basis.z
	var right_dir: Vector3 = global_transform.basis.x
	var post_rot: Vector3 = prev_fwd * fwd_vel + prev_right * side_vel
	var fwd_new: float = post_rot.dot(fwd_dir)
	var side_before: float = post_rot.dot(right_dir)

	var grip_mult: float = 0.58 if _grip_loss_timer > 0.0 else 1.0
	var side_new: float = move_toward(side_before, 0.0, lateral_grip * grip_mult * maxf(1.0, absf(side_before) * 0.35) * delta)

	var pre_vel: Vector3 = fwd_dir * fwd_new + right_dir * side_new
	velocity.x = pre_vel.x
	velocity.z = pre_vel.z

	move_and_slide()
	_resolve_collisions(pre_vel)

	current_forward_speed = velocity.dot(fwd_dir)
	current_side_speed = velocity.dot(right_dir)
	var speed_ratio: float = clampf(absf(current_forward_speed) / maxf(1.0, max_speed), 0.0, 1.0)
	current_rpm_ratio = lerpf(0.14, 0.96, clampf(speed_ratio * 0.8 + throttle_input * 0.2, 0.0, 1.0))

	_update_visuals(delta)


func _resolve_collisions(pre_vel: Vector3) -> void:
	var count: int = get_slide_collision_count()
	if count <= 0:
		return

	var cur_vel := Vector3(pre_vel.x, 0.0, pre_vel.z)
	var best_impact: float = 0.0
	var hit_pos_best: Vector3 = global_position
	var hit_wall: bool = false
	var seen_ids: Array[int] = []
	var self_mass: float = maxf(60.0, total_mass_kg)

	for i in range(count):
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
		var is_kart: bool = collider_obj is Node and ((collider_obj as Node).is_in_group("player_kart") or (collider_obj as Node).is_in_group("opponent_kart"))

		if is_kart:
			var other: Node = collider_obj as Node
			var other_mass: float = _extract_safe_mass(other, self_mass)
			var other_vel := Vector3.ZERO
			var ov_v: Variant = other.get("velocity")
			if typeof(ov_v) == TYPE_VECTOR3 and (ov_v as Vector3).is_finite():
				var ov: Vector3 = ov_v
				other_vel = Vector3(ov.x, 0.0, ov.z)
			var v_rel: Vector3 = cur_vel - other_vel
			var v_rel_n: float = v_rel.dot(n)
			if v_rel_n < -0.25:
				var inv_sum: float = (1.0 / self_mass) + (1.0 / other_mass)
				var j_imp: float = -(1.0 + kart_restitution) * v_rel_n / inv_sum
				var dv_self: Vector3 = n * (j_imp / self_mass)
				cur_vel += dv_self - (v_rel - n * v_rel_n) * 0.14
				if other.has_method("apply_collision_impulse"):
					other.call("apply_collision_impulse", -n * j_imp, hit_pos)
				_angular_vel = clampf(_angular_vel + yaw_lever * dv_self.length() * collision_yaw_kick, -4.6, 4.6)
				_grip_loss_timer = maxf(_grip_loss_timer, 0.14)
				best_impact = maxf(best_impact, clampf(absf(v_rel_n) / maxf(1.0, max_speed * 0.8), 0.15, 1.0))
				hit_pos_best = hit_pos
		else:
			var v_n: float = cur_vel.dot(n)
			if v_n < -0.25:
				var approach: float = -v_n
				var v_t: Vector3 = cur_vel - n * v_n
				cur_vel = v_t * 0.78 + n * (approach * 0.35)
				global_position += n * 0.005
				_angular_vel = clampf(_angular_vel + yaw_lever * approach * 0.36, -4.6, 4.6)
				best_impact = maxf(best_impact, clampf(approach / maxf(1.0, max_speed * 0.8), 0.15, 1.0))
				hit_pos_best = hit_pos
				hit_wall = true

	velocity.x = cur_vel.x
	velocity.z = cur_vel.z
	if best_impact > 0.15 and _hit_cooldown <= 0.0:
		kart_hit.emit(best_impact)
		if hit_wall and _spark_particles != null and best_impact > 0.25:
			_spark_particles.global_position = hit_pos_best + Vector3(0.0, 0.15, 0.0)
			_spark_particles.restart()
		_hit_cooldown = 0.24


func _update_visuals(delta: float) -> void:
	var yaw_l: float
	var yaw_r: float
	if steer_input >= 0.0:
		yaw_r = -deg_to_rad(steer_input * MAX_INNER_STEER_DEG)
		yaw_l = -deg_to_rad(steer_input * MAX_OUTER_STEER_DEG)
	else:
		yaw_l = -deg_to_rad(steer_input * MAX_INNER_STEER_DEG)
		yaw_r = -deg_to_rad(steer_input * MAX_OUTER_STEER_DEG)
	if _front_pivot_l != null:
		_front_pivot_l.rotation.y = yaw_l
	if _front_pivot_r != null:
		_front_pivot_r.rotation.y = yaw_r

	if delta > 0.0:
		var df: float = -current_forward_speed / FRONT_WHEEL_RADIUS * delta
		var dr: float = -current_forward_speed / REAR_WHEEL_RADIUS * delta
		if _front_spin_l != null:
			_front_spin_l.rotate_x(df)
		if _front_spin_r != null:
			_front_spin_r.rotate_x(df)
		if _rear_spin_l != null:
			_rear_spin_l.rotate_x(dr)
		if _rear_spin_r != null:
			_rear_spin_r.rotate_x(dr)
