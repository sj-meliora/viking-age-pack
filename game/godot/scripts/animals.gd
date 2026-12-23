class_name Animals
extends Node3D
# 우리의 돼지와 방목지의 양 (#23). 모델과 동작은 pipeline/animals/animals.py가 만든 assets/animals/<종류>.glb, 크기와 동작의
# 빠르기는 data/animals.json에서, 있는 자리는 farm_layout.py가 적은 data/farm.json의 herds에서 가져온다.
#
# 한 마리는 뜯기, 뜯으며 한두 걸음 옮기기, 걸어서 자리 옮기기, 고개 들고 둘러보기를 번갈아 한다. 제자리에서 돌지 않고, 걷는 동안에만
# 정해 둔 빠르기로 몸을 돌린다. 나아가는 빠르기를 동작의 빠르기에 맞추므로 발이 땅에서 미끄러지지 않는다. 양은 주인공이 다가오면
# 비켜 걷고, 돼지는 바로 앞에 와야 비킨다. 울타리, 움막, 여물통, 바위, 나무, 서로를 피하고, 주인공의 길은 막는다.
# 구석에 막히면 한두 걸음 뒷걸음한다. 걷는 방향은 0.2초마다 몇 갈래를 견줘 고른다. 멀거나 화면 밖이면 동작을 멈추고 자리만 옮긴다. (Claude가 정한 결정)

const TURN := {"walk": 0.95, "graze_walk": 0.45} # 걷는 동안 몸을 돌리는 빠르기 (rad/s)
const THINK := 0.2          # 방향을 다시 고르는 사이 (s)
const VIEW := 95.0          # 이보다 멀면 그리지 않는다 (m)
const SHADOW := 32.0        # 이보다 멀면 그림자를 드리우지 않는다 (m)
const LIVE := 60.0          # 이보다 멀면 동작을 멈춘다 (m)
const SHY := {"sheep": 2.9, "pig": 1.25} # 주인공이 이만큼 다가오면 비킨다 (m)

var w: World
var list := []
var info := {}
var rng := RandomNumberGenerator.new() # 나무와 풀의 난수를 건드리지 않게 따로 둔다

func build(world: World) -> void:
	w = world
	rng.seed = 2323
	if not w.farm.info.has("herds") or not ResourceLoader.exists("res://assets/animals/sheep.glb"): return
	info = JSON.parse_string(FileAccess.get_file_as_string("res://data/animals.json"))
	for hd in w.farm.info.herds:
		for it in hd.animals: _spawn(hd, it)
	for a in list: _think(a, Vector2.INF)

func _material(kind: String, tint: Color) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_texture = load("res://assets/animals/%s_col.png" % kind)
	m.albedo_color = tint
	m.normal_enabled = true
	m.normal_texture = load("res://assets/animals/%s_nrm.png" % kind)
	m.normal_scale = 1.0
	m.roughness = 0.92
	m.metallic_specular = 0.18 if kind == "sheep" else 0.28
	m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	if kind == "sheep": # 양털의 가장자리에 빛이 번진다
		m.rim_enabled = true
		m.rim = 0.22
		m.rim_tint = 0.7
	return m

func _spawn(hd: Dictionary, it: Dictionary) -> void:
	var kind := String(hd.kind)
	var n: Node3D = (load("res://assets/animals/%s.glb" % kind) as PackedScene).instantiate()
	var s := float(it.scale)
	n.scale = Vector3.ONE * s
	w._add("animals", n)
	var ap: AnimationPlayer = n.find_children("*", "AnimationPlayer", true, false)[0]
	for c in ap.get_animation_list(): ap.get_animation(c).loop_mode = Animation.LOOP_LINEAR
	ap.callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL
	var tint := Color(it.tint[0], it.tint[1], it.tint[2])
	var mat := _material(kind, tint)
	var meshes := n.find_children("*", "MeshInstance3D", true, false)
	for mi in meshes:
		for i in mi.mesh.get_surface_count(): mi.set_surface_override_material(i, mat)
		mi.visibility_range_end = VIEW
	var r := float(info[kind].radius)
	var a := {"kind": kind, "node": n, "ap": ap, "meshes": meshes, "scale": s, "pos": Vector2(it.x, it.z), "yaw": float(it.yaw),
		"rect": hd.rect, "keep": hd.get("keep", []), "clips": info[kind].clips, "len": r * s * 0.62, "r": 0.24 * s,
		"state": "graze", "left": rng.randf_range(2.0, 9.0), "goal": Vector2(it.x, it.z), "want": float(it.yaw), "next": rng.randf() * THINK,
		"rate": rng.randf_range(0.92, 1.08), "wait": 0.0, "stuck": 0.0, "speed": 0.0, "near": [], "close": [], "mother": list.size() - 1 if it.get("lamb", false) else -1}
	a.block = {"seg": true, "a": a.pos, "b": a.pos, "r": a.r, "animal": true}
	w.obstacles.append(a.block)
	list.append(a)
	ap.play("graze")
	ap.advance(rng.randf() * 9.0)
	_place(a)

# 몸의 앞쪽과 뒤쪽 땅의 높이로 몸을 기울이고, 좌우는 반만 따른다
func _place(a: Dictionary) -> void:
	var f := Vector2(sin(a.yaw), cos(a.yaw))
	var p: Vector2 = a.pos
	var hl: float = 0.30 * a.scale
	var yf := w.height(p.x + f.x * hl, p.y + f.y * hl)
	var yb := w.height(p.x - f.x * hl, p.y - f.y * hl)
	var yl := w.height(p.x + f.y * 0.12, p.y - f.x * 0.12)
	var yr := w.height(p.x - f.y * 0.12, p.y + f.x * 0.12)
	var fwd := Vector3(f.x * 2.0 * hl, yf - yb, f.y * 2.0 * hl).normalized()
	var left := Vector3(f.y * 0.24, (yl - yr) * 0.5, -f.x * 0.24).normalized()
	var up := fwd.cross(left).normalized()
	left = up.cross(fwd).normalized()
	var node: Node3D = a.node
	node.transform = Transform3D(Basis(left, up, fwd).scaled_local(Vector3.ONE * a.scale), Vector3(p.x, (yf + yb) * 0.5, p.y))
	a.block.a = p + f * a.len * 0.9
	a.block.b = p - f * a.len * 0.9

# 이 점에 몸의 가운데를 둘 수 있는가: 가장 가까운 것까지 남는 거리 (m)
func _room(a: Dictionary, p: Vector2, wide := false) -> float:
	var rc: Array = a.rect
	var m := minf(minf(p.x - rc[0], rc[2] - p.x), minf(p.y - rc[1], rc[3] - p.y))
	for q in a.keep: m = minf(m, p.distance_to(Vector2(q[0], q[1])) - q[2])
	for o in w.near_bounds(p):
		var nr: Array = w._nearest(o, p)
		m = minf(m, p.distance_to(nr[0]) - nr[1])
	for o in (a.near if wide else a.close):
		var nr: Array = w._nearest(o, p)
		m = minf(m, p.distance_to(nr[0]) - nr[1])
	return m

# 몸(앞, 가운데, 뒤)이 이 자리와 방향에 있을 때 막는 것까지 남는 거리. 음수면 겹친다
func _body_room(a: Dictionary, p: Vector2, yaw: float) -> float:
	var f: Vector2 = Vector2(sin(yaw), cos(yaw)) * a.len
	return minf(minf(_room(a, p + f), _room(a, p)), _room(a, p - f)) - a.r

# 둘레의 바위와 나무, 다른 짐승. 자리를 옮길 때마다 한 번만 추린다
func _gather(a: Dictionary) -> void:
	var out := []
	for o in w.obstacles:
		if o == a.block or o.has("box"): continue
		var c: Vector2 = o.a if o.has("seg") else Vector2(o.x, o.z)
		if c.distance_to(a.pos) < 14.0: out.append(o)
	a.near = out
	_gather_close(a)

func _gather_close(a: Dictionary) -> void:
	var out := []
	for o in a.near:
		var c: Vector2 = o.a if o.has("seg") else Vector2(o.x, o.z)
		if c.distance_to(a.pos) < 2.8: out.append(o)
	a.close = out

func _enter(a: Dictionary, state: String, secs: float) -> void:
	a.state = state
	a.left = secs
	a.stuck = 0.0
	var clip: String = {"graze": "graze", "look": "idle", "walk": "walk", "flee": "walk", "step": "graze_walk", "back": "graze_walk"}[state]
	var hurry: float = 1.35 if state == "flee" else 1.0
	if state == "back": hurry = -0.8 # 동작을 거꾸로 틀어서 뒷걸음한다
	(a.ap as AnimationPlayer).play(clip, 0.55 if clip != "walk" else 0.4, a.rate * hurry / sqrt(a.scale))
	# 작은 짐승은 걸음이 짧고 잦다. 나아가는 빠르기는 (동작의 빠르기) x (크기) x (재생 빠르기)라서 발이 미끄러지지 않는다
	a.speed = float(a.clips[clip].speed) * a.scale * a.rate * hurry / sqrt(a.scale)

func _pick_goal(a: Dictionary, near: float, far: float) -> bool:
	_gather(a)
	# 새끼는 어미를 따라다니고, 무리에서 멀어진 어른은 무리 쪽으로 돌아간다
	var mid := Vector2.INF
	var span := 0.0
	if a.mother >= 0:
		mid = list[a.mother].pos
		span = 3.5
	elif a.kind == "sheep":
		mid = Vector2.ZERO
		var n := 0
		for o in list:
			if o.kind == "sheep" and o.mother < 0:
				mid += o.pos
				n += 1
		mid /= maxf(n, 1.0)
		span = 12.0
	if mid != Vector2.INF and a.pos.distance_to(mid) > span:
		for k in 10:
			var g: Vector2 = a.pos.move_toward(mid, minf(far, a.pos.distance_to(mid) - span * 0.4)) + Vector2(rng.randf_range(-1.6, 1.6), rng.randf_range(-1.6, 1.6))
			if _room(a, g, true) > 0.75 * a.scale + 0.25 and w.in_bounds(g.x, g.y):
				a.goal = g
				return true
	for k in 14:
		var ang: float = a.yaw + rng.randf_range(-1.0, 1.0) * lerpf(0.6, PI, k / 13.0)
		var g: Vector2 = a.pos + Vector2(sin(ang), cos(ang)) * rng.randf_range(near, far)
		if _room(a, g, true) > 0.75 * a.scale + 0.25 and (a.kind == "pig" or w.in_bounds(g.x, g.y)):
			a.goal = g
			return true
	return false

# 다음에 할 일을 고른다
func _think(a: Dictionary, _hero: Vector2) -> void:
	var p := rng.randf()
	var pig: bool = a.kind == "pig"
	match a.state:
		"graze":
			if a.mother >= 0 and a.pos.distance_to(list[a.mother].pos) > 4.5 and _pick_goal(a, 2.0, 9.0): _enter(a, "walk", 24.0)
			elif p < 0.62 and _pick_goal(a, 0.5, 1.6): _enter(a, "step", 9.0)
			elif p < 0.78 and _pick_goal(a, 2.5, 4.5 if pig else 8.0): _enter(a, "walk", 24.0)
			else: _enter(a, "look", rng.randf_range(3.0, 8.0))
		"look":
			if p < 0.35 and _pick_goal(a, 2.0, 4.5 if pig else 9.0): _enter(a, "walk", 24.0)
			else: _enter(a, "graze", rng.randf_range(6.0, 20.0))
		_:
			_enter(a, "graze" if p < 0.85 else "look", rng.randf_range(5.0, 18.0))

# 목표로 가는 방향과 둘레의 막힘을 견줘 나아갈 방향을 고른다. 갈 곳이 없으면 INF
func _heading(a: Dictionary) -> float:
	var to: Vector2 = a.goal - a.pos
	var base := atan2(to.x, to.y)
	var best := INF
	var out := INF
	for k in [0.0, 0.4, -0.4, 0.85, -0.85, 1.35, -1.35, 2.0, -2.0]:
		var ang: float = base + k
		var d := Vector2(sin(ang), cos(ang))
		var turn: float = absf(angle_difference(a.yaw, ang))
		var cost: float = absf(k) + 0.22 * turn
		for q in [0.45, 0.95]:
			var room: float = _room(a, a.pos + d * q * a.scale) - a.r
			if room < 0.30: cost += (0.30 - room) * 6.0
		if cost < best:
			best = cost
			out = ang
	return out if best < 3.6 else INF

func step(dt: float, hero: Vector3, cam: Vector3) -> void:
	if dt <= 0.0: return
	var h := Vector2(hero.x, hero.z)
	for a in list:
		a.left -= dt
		a.next -= dt
		var walking: bool = a.state in ["walk", "flee", "step", "back"]
		var hd: float = h.distance_to(a.pos)
		# 주인공이 다가오면 반대쪽으로 비켜 걷는다
		if hd < SHY[a.kind] and a.state != "flee":
			a.wait += dt
			if a.wait > 0.35:
				a.wait = 0.0
				_gather(a)
				var away: Vector2 = (a.pos - h).normalized()
				for k in 9:
					var g: Vector2 = a.pos + away.rotated([0.0, 0.5, -0.5, 1.0, -1.0, 1.5, -1.5, 2.1, -2.1][k]) * (3.4 if a.kind == "sheep" else 2.0)
					if _room(a, g, true) > 0.6 * a.scale + 0.2 and (a.kind == "pig" or w.in_bounds(g.x, g.y)):
						a.goal = g
						_enter(a, "flee", 6.0)
						break
		elif hd >= SHY[a.kind]: a.wait = 0.0
		if walking:
			if a.next <= 0.0 and a.state != "back":
				a.next = THINK
				_gather_close(a)
				var want := _heading(a)
				if want == INF: a.stuck += THINK * 2.0
				else: a.want = want
			var turn: float = TURN["graze_walk" if a.state in ["step", "back"] else "walk"] * (1.5 if a.state == "flee" else 1.0)
			var yaw: float = rotate_toward(a.yaw, a.want, turn * dt)
			var d := Vector2(sin(yaw), cos(yaw))
			var q: Vector2 = a.pos + d * a.speed * dt
			# 막는 것(울타리, 다른 짐승, 주인공)에 닿으면 나아가지 않는다. 이미 닿아 있으면 멀어지는 쪽으로만 움직인다.
			# 잠깐 넘게 막히면 하던 걸음을 그만두고 풀을 뜯다가 다른 쪽으로 간다
			var room: float = _body_room(a, q, yaw)
			if hd < 1.6 and (q + d * a.len).distance_to(h) < 0.55 and d.dot(h - a.pos) > 0.0: room = -1.0
			if room > 0.05 or room > _body_room(a, a.pos, a.yaw):
				a.pos = q
				a.yaw = yaw
			else: a.stuck += dt * 2.0
			if a.state == "back":
				if a.stuck > 0.5 or a.left <= 0.0:
					if _pick_goal(a, 1.5, 3.5): _enter(a, "walk", 16.0)
					else: _enter(a, "graze", rng.randf_range(4.0, 9.0))
			elif a.stuck > 0.7: # 구석에 막히면 한두 걸음 물러나며 트인 쪽으로 몸을 돌린다
				_enter(a, "back", rng.randf_range(1.6, 3.0))
				a.want = a.yaw + (1.6 if _room(a, a.pos + Vector2(sin(a.yaw + 1.2), cos(a.yaw + 1.2)) * a.len * 1.6) \
					> _room(a, a.pos + Vector2(sin(a.yaw - 1.2), cos(a.yaw - 1.2)) * a.len * 1.6) else -1.6)
			elif a.pos.distance_to(a.goal) < 0.35 or a.left <= 0.0: _think(a, h)
		elif a.left <= 0.0: _think(a, h)
		# 그리는 양: 멀면 동작을 멈추고, 그림자는 가까울 때만 드리운다
		var cd: float = cam.distance_to(a.node.position)
		if cd < LIVE: a.ap.advance(dt)
		var sh := GeometryInstance3D.SHADOW_CASTING_SETTING_ON if cd < SHADOW else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		for mi in a.meshes:
			if mi.cast_shadow != sh: mi.cast_shadow = sh
		if walking: _place(a)
