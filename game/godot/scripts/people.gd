class_name People
extends Node3D
# 농장의 식구 (#46, #51). 지금은 아내 한 사람이다. 모델과 동작은 pipeline/people이 만든 assets/people/wife-day.glb, 걸음의 빠르기는
# data/wife.json에서 온다. 치마와 머리카락의 움직임은 동작에 이미 들어 있어서 게임에서는 따로 셈하지 않는다.
#
# 낮에는 마당의 몇 자리를 오가며 걷고 서 있고, 밤에는 집 안의 화덕 앞에 있는다. 나아가는 빠르기는 디딘 발이 땅에서 미끄러지지 않도록
# 걷는 동작에서 읽은 표(_gait)를 따른다. 주인공이 앞을 막으면 서서 기다리고, 가까이 오면 고개를 돌려 본다. 주인공의 길은 막는다.
# (Claude가 정한 결정)

const VIEW := 110.0         # 이보다 멀면 그리지 않는다 (m)
const LIVE := 70.0          # 이보다 멀면 동작을 멈추고 자리만 옮긴다 (m)
const SHADOW := 40.0
const RADIUS := 0.27
const TURN := 2.4           # 걸으면서 몸을 돌리는 빠르기 (rad/s)
const NIGHT := 0.30         # 하늘빛이 이보다 어두우면(world.day_k) 집 안에 있는다
const GAZE := 4.2           # 주인공이 이만큼 가까우면 바라본다 (m)

# 서 있을 자리와 길. inside는 집의 좌표, 나머지는 세계의 (x, z)다. 이어진 자리(link)끼리는 곧게 걸을 수 있다 (--test=people이 확인한다)
const NODES := {
	"hearth": {"in": Vector2(-1.45, 0.0), "face": 90.0, "link": ["aisle"]},
	"aisle": {"in": Vector2(-3.7, 0.35), "link": ["hearth", "door_in"]},
	"door_in": {"in": Vector2(-4.15, 1.9), "link": ["aisle", "door_out"]},
	"door_out": {"in": Vector2(-4.2, 4.6), "link": ["door_in", "yard"]},
	"yard": {"at": Vector2(-3.7, -6.9), "link": ["door_out", "path_w", "mid", "wood"]},
	"mid": {"at": Vector2(1.2, -5.6), "link": ["yard", "well", "wood"]},
	"well": {"at": Vector2(6.05, -5.35), "face": 78.0, "link": ["mid"]},
	"wood": {"at": Vector2(3.0, -8.6), "face": 134.0, "link": ["yard", "mid"]},
	"path_w": {"at": Vector2(-9.5, -8.0), "link": ["yard", "garden_n"]},
	"garden_n": {"at": Vector2(-12.6, -4.6), "link": ["path_w", "garden"]},
	"garden": {"at": Vector2(-16.3, -2.7), "face": -8.0, "link": ["garden_n"]},
}
const STOPS := ["garden", "well", "wood", "yard"] # 낮에 돌아가며 머무는 자리

var w: World
var list := []
var info := {}
var rng := RandomNumberGenerator.new()

func build(world: World) -> void:
	w = world
	rng.seed = 845
	if not ResourceLoader.exists("res://assets/people/wife-day.glb") or w.house_info.is_empty(): return
	info = JSON.parse_string(FileAccess.get_file_as_string("res://data/wife.json"))
	_spawn("wife", "garden")

func at(n: String) -> Vector2:
	var q: Dictionary = NODES[n]
	return w.from_house(q["in"].x, q["in"].y) if q.has("in") else q["at"]

func _tex(n: String) -> Texture2D:
	return load("res://assets/people/%s.png" % n)

func _materials(who: String) -> Dictionary:
	var skin := StandardMaterial3D.new()
	skin.albedo_texture = _tex(who + "-skin")
	# 주인공과 나란히 세워서 볕 아래의 밝기를 맞췄다. 살빛이 밝아서 가장자리 빛(rim)을 더하면 얼굴이 하얗게 날아간다
	skin.albedo_color = Color(0.88, 0.88, 0.88)
	skin.roughness = 0.74
	skin.metallic_specular = 0.22
	skin.subsurf_scatter_enabled = Settings.sss
	skin.subsurf_scatter_strength = 0.20
	skin.subsurf_scatter_skin_mode = true
	var hair := StandardMaterial3D.new()
	hair.albedo_texture = _tex(who + "-hair")
	hair.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
	hair.alpha_scissor_threshold = 0.45
	hair.cull_mode = BaseMaterial3D.CULL_DISABLED
	hair.albedo_color = Color(0.87, 0.87, 0.87)
	hair.roughness = 0.62
	hair.metallic_specular = 0.16
	var cloth := StandardMaterial3D.new()
	cloth.albedo_texture = _tex(who + "-cloth")
	cloth.normal_enabled = true
	cloth.normal_texture = _tex(who + "-cloth-n")
	var orm := _tex(who + "-cloth-orm")
	cloth.roughness_texture = orm
	cloth.roughness_texture_channel = BaseMaterial3D.TEXTURE_CHANNEL_GREEN
	cloth.metallic = 1.0
	cloth.metallic_texture = orm
	cloth.metallic_texture_channel = BaseMaterial3D.TEXTURE_CHANNEL_BLUE
	cloth.metallic_specular = 0.16
	cloth.cull_mode = BaseMaterial3D.CULL_DISABLED
	# 볕 든 땅에서 되비친 빛 (hero.gd의 _tune_materials와 같은 방법)
	cloth.emission_enabled = true
	cloth.emission_texture = cloth.albedo_texture
	cloth.emission_operator = BaseMaterial3D.EMISSION_OP_MULTIPLY
	cloth.emission = Color(1.0, 0.86, 0.66)
	cloth.emission_energy_multiplier = 0.0
	var out := {"skin": skin, "hair": hair, "cloth": cloth}
	for k in out: out[k].texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	return out

func _spawn(who: String, node: String) -> void:
	var n: Node3D = (load("res://assets/people/%s-day.glb" % who) as PackedScene).instantiate()
	w._add("people", n)
	var ap: AnimationPlayer = n.find_children("*", "AnimationPlayer", true, false)[0]
	var sk: Skeleton3D = n.find_children("*", "Skeleton3D", true, false)[0]
	for c in ap.get_animation_list(): ap.get_animation(c).loop_mode = Animation.LOOP_LINEAR
	ap.callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL
	var mats := _materials(who)
	var meshes := n.find_children("*", "MeshInstance3D", true, false)
	for mi in meshes:
		for i in mi.mesh.get_surface_count():
			mi.set_surface_override_material(i, mats[mi.mesh.surface_get_material(i).resource_name])
		mi.visibility_range_end = VIEW
		mi.extra_cull_margin = 1.0
	var p := {"who": who, "node": n, "ap": ap, "sk": sk, "meshes": meshes, "mats": mats, "head": sk.find_bone("head"), "neck": sk.find_bone("neck"),
		"pos": Vector2.ZERO, "yaw": 0.0, "y": 0.0, "state": "stand", "left": rng.randf_range(6.0, 12.0), "node_at": node, "stop": STOPS.find(node), "route": [], "goal": node,
		"phase": 0.0, "home": false, "inside": false, "gaze": 0.0, "nod": 0.0, "wait": 0.0, "speed": 0.0, "bounce": -1.0}
	p.block = {"seg": true, "a": Vector2.ZERO, "b": Vector2.ZERO, "r": RADIUS, "person": true}
	p.gait = _gait(p)
	w.obstacles.append(p.block)
	list.append(p)
	put(p, node)

# 이 자리에 바로 세운다
func put(p: Dictionary, node: String) -> void:
	p.node_at = node
	p.goal = node
	p.route = []
	p.state = "stand"
	p.pos = at(node)
	p.yaw = deg_to_rad(NODES[node].get("face", 0.0))
	p.y = w.floor_y(p.pos.x, p.pos.y)
	p.left = rng.randf_range(8.0, 16.0)
	(p.ap as AnimationPlayer).play("idle")
	(p.ap as AnimationPlayer).advance(rng.randf() * 3.0)
	_layers(p)
	_place(p)

# 걷는 한 바퀴에서 디딘 발이 뒤로 가는 빠르기(m/s)의 표와, 두 발이 나란히 지나는 때(0~1). 몸을 이 빠르기로 옮기면 발이 미끄러지지 않는다
func _gait(p: Dictionary) -> Dictionary:
	var ap: AnimationPlayer = p.ap
	var sk: Skeleton3D = p.sk
	var ids := []
	for b in ["foot.L", "toe.L", "foot.R", "toe.R"]: ids.append(sk.find_bone(b))
	var n := 64
	var dur := ap.get_animation("walk").length
	var z := []
	var y := []
	var low := [9.0, 9.0, 9.0, 9.0]
	ap.play("walk")
	for i in n:
		ap.seek(dur * i / n, true)
		var rz := []
		var ry := []
		for k in 4:
			var q := sk.get_bone_global_pose(ids[k]).origin
			rz.append(q.z)
			ry.append(q.y)
			low[k] = minf(low[k], q.y)
		z.append(rz)
		y.append(ry)
	ap.stop()
	var v := []
	for i in n:
		var a := 0.0
		var b := 0.0
		for k in 4:
			var h: float = (y[i][k] + y[(i + 1) % n][k]) * 0.5 - low[k]
			var wt := exp(-pow(h / 0.012, 2.0)) # 땅에 가까운 점일수록 크게 본다
			a += wt * (z[i][k] - z[(i + 1) % n][k]) / (dur / n)
			b += wt
		v.append(a / b if b > 0.05 else float(info.speeds.walk))
	var smooth := []
	for i in n: smooth.append((v[(i + n - 1) % n] + 2.0 * v[i] + v[(i + 1) % n]) * 0.25)
	var passes := []
	for i in n:
		var d0: float = z[i][0] - z[i][2]
		var d1: float = z[(i + 1) % n][0] - z[(i + 1) % n][2]
		if d0 * d1 <= 0.0 and d0 != d1: passes.append(fposmod((i + d0 / (d0 - d1)) / n, 1.0))
	return {"v": smooth, "pass": passes, "dur": dur}

func _speed(p: Dictionary) -> float:
	var v: Array = p.gait.v
	var f: float = p.phase * v.size()
	var i := int(f) % v.size()
	return lerpf(v[i], v[(i + 1) % v.size()], f - floorf(f))

func set_sss(on: bool) -> void:
	for p in list: p.mats.skin.subsurf_scatter_enabled = on

func _layers(p: Dictionary) -> void:
	p.inside = w.indoors(p.pos.x, p.pos.y)
	for mi in p.meshes: mi.layers = 1 | (World.INTERIOR_LAYER if p.inside else 0)

func _place(p: Dictionary) -> void:
	p.node.transform = Transform3D(Basis(Vector3.UP, p.yaw), Vector3(p.pos.x, p.y, p.pos.y))
	p.block.a = p.pos
	p.block.b = p.pos

# 자리의 그물에서 가장 짧은 길을 찾는다
func route(from: String, to: String) -> Array:
	var best := {from: 0.0}
	var prev := {}
	var open := [from]
	while not open.is_empty():
		open.sort_custom(func(a, b): return best[a] < best[b])
		var n: String = open.pop_front()
		if n == to: break
		for m in NODES[n].link:
			var c: float = best[n] + at(n).distance_to(at(m))
			if c < best.get(m, INF):
				best[m] = c
				prev[m] = n
				if not m in open: open.append(m)
	var out := [to]
	while out[0] != from: out.push_front(prev[out[0]])
	return out

func go(p: Dictionary, to: String) -> void:
	if to == p.node_at and p.route.is_empty(): return
	var r := route(p.node_at, to)
	p.route = r.slice(1)
	p.goal = to
	if p.state != "walk":
		p.state = "walk"
		var ps: Array = p.gait.pass
		p.phase = ps[0] if ps.size() > 0 else 0.0
		(p.ap as AnimationPlayer).play("walk", 0.32)
		(p.ap as AnimationPlayer).seek(p.phase * p.gait.dur, false)

func _stand(p: Dictionary, secs: float) -> void:
	p.state = "stand"
	p.left = secs
	(p.ap as AnimationPlayer).play("idle", 0.35)

func step(dt: float, hero: Vector3, cam: Vector3) -> void:
	if dt <= 0.0: return
	var night: bool = w.day_k < NIGHT
	for p in list:
		var h := Vector2(hero.x, hero.z)
		# 밤이 되면 집으로 들어가고, 날이 밝으면 다시 나온다. 시각을 버튼으로 바꾸면 하늘이 넘어가는 사이에 걸어서 들어간다
		if night != p.home:
			p.home = night
			if p.route.is_empty(): go(p, "hearth" if night else STOPS[p.stop])
			else: p.goal = ""       # 다음 자리에 닿으면 새로 고른다
		if p.state == "walk": _walk(p, dt, h)
		else:
			p.left -= dt
			if not p.route.is_empty(): # 주인공이 길을 막아서 서 있다
				if p.left <= 0.0 and not _blocked(p, h):
					var to: String = p.goal if p.goal != "" else ("hearth" if p.home else STOPS[p.stop])
					var rest: Array = p.route
					p.state = "walk"
					p.phase = p.gait.pass[0]
					(p.ap as AnimationPlayer).play("walk", 0.32)
					(p.ap as AnimationPlayer).seek(p.phase * p.gait.dur, false)
					p.route = rest
					p.goal = to
			elif not p.home and h.distance_to(p.pos) < 0.68: # 주인공이 바짝 붙어 밀면 자리를 비켜 준다
				p.wait += dt
				if p.wait > 0.5:
					p.wait = 0.0
					p.left = 0.0
			elif p.left <= 0.0:
				if p.home: p.left = 20.0
				else:
					p.stop = (p.stop + 1 + rng.randi() % 2) % STOPS.size()
					go(p, STOPS[p.stop])
		var cd: float = cam.distance_to(p.node.position)
		if cd < LIVE:
			p.ap.advance(dt)
			_look(p, dt, hero)
		var sh := GeometryInstance3D.SHADOW_CASTING_SETTING_ON if cd < SHADOW else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		for mi in p.meshes:
			if mi.cast_shadow != sh: mi.cast_shadow = sh
		var b: float = 0.012 if p.inside else w.bounce
		if absf(b - p.bounce) > 0.002:
			p.bounce = b
			p.mats.cloth.emission_energy_multiplier = b * 0.4

# 가려는 쪽을 주인공이 막고 있는가
func _blocked(p: Dictionary, h: Vector2) -> bool:
	var to: Vector2 = h - p.pos
	var d: Vector2 = at(p.route[0]) - p.pos if not p.route.is_empty() else Vector2(sin(p.yaw), cos(p.yaw))
	return to.length() < 0.95 and d.normalized().dot(to.normalized()) > 0.45

func _walk(p: Dictionary, dt: float, h: Vector2) -> void:
	if _blocked(p, h):
		_stand(p, 0.8)
		return
	var last: bool = p.route.size() == 1
	var to: Vector2 = at(p.route[0])
	var d: Vector2 = to - p.pos
	# 모퉁이는 조금 앞에서부터 돈다
	if not last and d.length() < 0.7:
		p.node_at = p.route.pop_front()
		if p.goal == "":
			p.goal = "hearth" if p.home else STOPS[p.stop]
			p.route = route(p.node_at, p.goal).slice(1)
			if p.route.is_empty(): p.route = [p.node_at]
		return
	var want := atan2(d.x, d.y)
	if last and NODES[p.route[0]].has("face"): # 마지막 걸음에서는 보고 설 쪽으로 몸을 돌리기 시작한다
		want = lerp_angle(want, deg_to_rad(NODES[p.route[0]].face), smoothstep(0.7, 0.25, d.length()))
	var off := angle_difference(p.yaw, want)
	# 크게 돌아설 때는 제자리에서 잔걸음으로 돈다
	var ahead := smoothstep(1.9, 0.6, absf(off))
	p.yaw = wrapf(p.yaw + clampf(off * 6.0, -TURN, TURN) * dt, -PI, PI)
	var adv: float = dt / p.gait.dur * lerpf(0.85, 1.0, ahead)
	var was: float = p.phase
	p.speed = _speed(p) * lerpf(0.12, 1.0, ahead) * (adv * p.gait.dur / dt)
	(p.ap as AnimationPlayer).speed_scale = adv * p.gait.dur / dt
	p.phase = fposmod(p.phase + adv, 1.0)
	p.pos += Vector2(sin(p.yaw), cos(p.yaw)) * p.speed * dt
	p.y = lerpf(p.y, w.floor_y(p.pos.x, p.pos.y), 1.0 - exp(-dt * 14.0))
	if w.indoors(p.pos.x, p.pos.y) != p.inside: _layers(p)
	_place(p)
	if last and (d.length() < 0.30 or (d.length() < 0.8 and Vector2(sin(p.yaw), cos(p.yaw)).dot(d) < 0.0)):
		for q in p.gait.pass:
			if fposmod(q - was, 1.0) <= adv:
				p.node_at = p.route[0]
				p.route = []
				(p.ap as AnimationPlayer).speed_scale = 1.0
				_stand(p, rng.randf_range(9.0, 22.0))
				return

# 주인공이 가까이 앞쪽에 있으면 고개를 돌려 본다. 목과 머리가 나눠 돌고, 머리카락은 머리의 뼈를 따라간다
func _look(p: Dictionary, dt: float, hero: Vector3) -> void:
	var d: Vector3 = hero - p.node.position
	var a := angle_difference(p.yaw, atan2(d.x, d.z))
	var r := Vector2(d.x, d.z).length()
	var yaw := 0.0
	var nod := 0.0
	if r < GAZE and r > 0.4 and absf(a) < 1.75:
		yaw = clampf(a, -0.72, 0.72)
		nod = clampf(atan2(d.y + 0.12, r), -0.25, 0.25)
	p.gaze = lerpf(p.gaze, yaw, 1.0 - exp(-dt * 3.2))
	p.nod = lerpf(p.nod, nod, 1.0 - exp(-dt * 3.2))
	if absf(p.gaze) < 0.004 and absf(p.nod) < 0.004: return
	var sk: Skeleton3D = p.sk
	for q in [["neck", 0.4], ["head", 0.6]]:
		var i: int = p[q[0]]
		var g := sk.get_bone_global_pose(i)
		var turn := Basis(Vector3.UP, p.gaze * q[1]) * Basis(Vector3.RIGHT, -p.nod * q[1])
		var pg := sk.get_bone_global_pose(sk.get_bone_parent(i)).basis
		sk.set_bone_pose_rotation(i, (pg.inverse() * turn * g.basis).orthonormalized().get_rotation_quaternion())
