class_name Rowing
extends RefCounted
# 노 젓기: 노 둘의 움직임을 식으로 정하고, 앉은 사람의 몸과 팔, 손가락을 노의 손잡이에 맞춘다. (#61, Claude가 정한 결정)
# - 사람은 고물을 보고 앉아서 당긴다. 젓는 사람의 등이 나아가는 쪽이다.
# - 한 번 젓기(phase 0~1)는 당기기(0~PULL)와 되돌리기다. 당기는 동안 날이 물에 잠기고, 되돌릴 때에는 날을 눕혀 물 위로 가져간다.
# - amp는 노마다의 세기(-1~1)다. 음수면 거꾸로 밀어서 배를 돌린다. 자리는 beach.json의 locks(노가 닿는 곳), seats(널), oar(손잡이와 날의 길이)에서 읽는다.

const PULL := 0.42      # 한 번 젓기에서 당기는 몫
const MID := 8.0        # 노가 배와 직각에서 이물 쪽으로 돌아간 가운데 각 (도)
const SWEEP := 34.0     # 가운데에서 앞뒤로 도는 각 (도)
const BLADE := 1.92     # 뱃전에서 날의 가운데까지 (m)
const DEEP := -0.13     # 당길 때 날의 가운데의 높이 (물에서 m)
const CLEAR := 0.17     # 되돌릴 때 날의 가운데의 높이: 배의 물선에서 잰다. 물결이 솟으면 그 위로 비켜 든다
const SKIM := 0.08      # 되돌리는 날과 물결 사이의 가장 좁은 틈 (m)
const FEATHER := 72.0   # 되돌릴 때 날을 눕히는 각 (도)
const GRIP := 0.605     # 뱃전에서 손까지 (m)
const LEAN := Vector2(4.0, 25.0) # 윗몸이 고물 쪽으로 숙는 각: 가운데와 폭 (도)
const FEET := Vector3(0.70, 0.13, 24.0) # 발목까지 앞으로 뻗은 거리, 두 발이 가운데에서 벌어진 거리 (m), 발끝을 든 각 (도)
const CURL := [58.0, 78.0, 50.0] # 손가락 마디 셋의 굽힘 (도)

var hero: Hero
var boat: Node3D
var oars := [] # 노 둘: 오른쪽(+x), 왼쪽(-x)
var lay := []  # 얹어 둔 자리
var lock := Vector3()
var seat := Vector3()
var floor_y := 0.06
var phase := 0.0
var amp := Vector2.ZERO # 노마다의 세기: (+x 쪽, -x 쪽)
var blade := [Vector3.ZERO, Vector3.ZERO] # 날의 가운데 (월드)
var tide := [0.0, 0.0] # 날이 있는 자리의 물의 높이 (월드, m). 솟는 물에서는 배의 물선과 다르다 (#77)
var sea_y := Callable() # 자리(x, z) → 물의 높이. boat_ride.gd가 넣는다
var wet := [0.0, 0.0] # 날이 물에 잠긴 몫 (0~1)
var gap := [0.0, 0.0] # 손과 손잡이 사이 (m). 시험이 읽는다
var grip := [Vector3.ZERO, Vector3.ZERO] # 두 손이 실제로 쥔 자리 (월드): +x 쪽, -x 쪽. 낚싯줄이 여기에 붙는다 (#62)
var quick := 1.0 # 젓는 박자 (1이면 끝까지 밀 때). 소리가 읽는다 (#63)
var _hands := {}
var drips := [] # 노마다: 젖은 날에서 떨어지는 방울, 날이 물에 들 때 튀는 방울
var _dry := [1.0, 1.0] # 날이 물에서 나온 뒤로 지난 시간 (초)

# 노가 뱃전에 닿는 자리 (월드)
func lock_at(i: int) -> Vector3:
	return boat.global_transform * Vector3(lock.x * (1.0 if i == 0 else -1.0), lock.y, lock.z)

func setup(h: Hero, node: Node3D, boat_info: Dictionary, mesh: Mesh, mat: Material) -> void:
	hero = h
	boat = node
	var l: Array = boat_info.locks[1]
	lock = Vector3(l[0], l[1], l[2])
	var s: Array = boat_info.seats[1]
	seat = Vector3(s[0], s[1], s[2])
	floor_y = float(boat_info.floor)
	for p in boat_info.lay:
		var a := Vector3(p[0][0], p[0][1], p[0][2])
		var b := Vector3(p[1][0], p[1][1], p[1][2])
		var x := (b - a).normalized()
		var z := x.cross(Vector3.UP).normalized()
		var y := z.cross(x)
		lay.append(Transform3D(Basis(x, z, -y), a + x * 0.70)) # 날을 눕혀 얹는다
	for i in 2:
		var o := MeshInstance3D.new()
		o.mesh = mesh
		for k in mesh.get_surface_count(): o.set_surface_override_material(k, mat)
		o.transform = lay[i]
		o.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF # 노는 그림자 지도의 화소보다 가늘어서 물 위에 점선이 생긴다
		boat.add_child(o)
		oars.append(o)
		drips.append([_drops(22, 0.24, 0.30, 0.0), _drops(14, 0.42, 0.16, 1.25)])

# 물방울을 뿌리는 것 하나. n 방울의 수, life 사라지는 시간, wide 날을 따라 퍼진 반폭(m), up 위로 튀는 빠르기(m/s)
func _drops(n: int, life: float, wide: float, up: float) -> CPUParticles3D:
	var c := CPUParticles3D.new()
	var m := SphereMesh.new()
	m.radius = 0.0075
	m.height = 0.030 if up == 0.0 else 0.018
	m.radial_segments = 5
	m.rings = 2
	var mt := StandardMaterial3D.new()
	mt.albedo_color = Color(0.52, 0.60, 0.64)
	mt.roughness = 0.25
	m.material = mt
	c.mesh = m
	c.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	c.amount = n
	c.lifetime = life
	c.local_coords = false
	c.emission_shape = CPUParticles3D.EMISSION_SHAPE_BOX
	c.emission_box_extents = Vector3(wide, 0.01, 0.01)
	c.gravity = Vector3(0.0, -9.8, 0.0)
	c.direction = Vector3.UP
	c.spread = 38.0 if up > 0.0 else 8.0
	c.initial_velocity_min = up * 0.5
	c.initial_velocity_max = up
	c.scale_amount_min = 0.5
	c.scale_amount_max = 1.0
	c.emitting = false
	c.one_shot = up > 0.0
	c.explosiveness = 0.85 if up > 0.0 else 0.0
	c.top_level = true
	boat.add_child(c)
	return c

# 젖은 날에서 방울이 떨어지다가 줄어든다. 날이 물에 들어갈 때에는 조금 튄다
func water(dt: float) -> void:
	for i in 2:
		var x := (oars[i] as Node3D).global_basis.x.normalized()
		var flat := Vector3(x.x, 0.0, x.z).normalized()
		var b := Basis(flat, Vector3.UP, flat.cross(Vector3.UP))
		var was: float = _dry[i]
		_dry[i] = 0.0 if wet[i] > 0.3 else was + dt
		var drip: CPUParticles3D = drips[i][0]
		drip.global_transform = Transform3D(b, blade[i] - Vector3(0.0, 0.02, 0.0))
		drip.emitting = _dry[i] > 0.0 and _dry[i] < 0.75 and absf(amp[i]) > 0.1
		if _dry[i] == 0.0 and was > 0.15 and absf(amp[i]) > 0.3:
			var splash: CPUParticles3D = drips[i][1]
			splash.global_transform = Transform3D(b, Vector3(blade[i].x, tide[i] + 0.02, blade[i].z))
			splash.restart()

func stow() -> void:
	for i in 2:
		oars[i].transform = lay[i]
		for c in drips[i]: (c as CPUParticles3D).emitting = false
	_dry = [1.0, 1.0]
	wet = [0.0, 0.0]

# 한 번 젓기 안의 앞뒤 자리: 1이면 이물 쪽 끝(잡는 때), -1이면 고물 쪽 끝
static func swing(p: float) -> float:
	return cos(PI * p / PULL) if p < PULL else -cos(PI * (p - PULL) / (1.0 - PULL))

# 윗몸은 당길 때 팔보다 먼저 젖혀지고, 되돌릴 때에는 팔이 먼저 나간다
static func body(p: float) -> float:
	if p < PULL: return cos(PI * (1.0 - pow(1.0 - p / PULL, 1.5)))
	return -cos(PI * pow((p - PULL) / (1.0 - PULL), 1.45))

# 날이 물에 잠긴 몫: 잡기 조금 앞에서 들어가고, 다 당기기 조금 앞에서 나온다
static func dip(p: float) -> float:
	var q := p - 1.0 if p > 0.7 else p
	return smoothstep(-0.055, 0.035, q) * (1.0 - smoothstep(PULL - 0.055, PULL + 0.03, q))

# 노와 몸을 지금의 phase, amp에 맞춘다. tf는 흔들린 배의 자리다. other는 다른 일(낚시)의 자세이고, other.w만큼 그쪽으로 옮긴다:
# hold(두 손의 자리와 쥔 것의 방향), lean, twist, tilt(윗몸을 숙이고 돌리고 오른쪽으로 기울인 각), look(머리의 좌우, 위아래 각), feet(옆으로 옮긴 거리)
func pose(tf: Transform3D, other := {}) -> void:
	var up := Vector3.UP
	var bow := (tf.basis.z - up * tf.basis.z.y).normalized()
	var right := up.cross(bow).normalized() # 배의 +x
	var c := swing(phase)
	var hold := []
	for i in 2:
		var sd := 1.0 if i == 0 else -1.0
		var a := float(amp[i])
		var th := deg_to_rad(MID + SWEEP * a * c)
		var k := dip(phase) * smoothstep(0.05, 0.35, absf(a))
		var at := tf * Vector3(lock.x * sd, lock.y, lock.z)
		var flat := right * sd * cos(th) + bow * sin(th)
		var tip := at + flat * (BLADE * 0.97)
		tide[i] = sea_y.call(Vector2(tip.x, tip.z))
		var over := (tf * Vector3(lock.x * sd + BLADE * sd * cos(th), 0.0, lock.z + BLADE * sin(th))).y + CLEAR
		var top: float = tide[i] + SKIM
		var h := lerpf(0.5 * (over + top + sqrt((over - top) * (over - top) + 0.0016)), tide[i] + DEEP, k)
		var e := asin(clampf((h - at.y) / BLADE, -0.9, 0.9))
		var x := (flat * cos(e) + up * sin(e)).normalized()
		var z := x.cross(up).normalized() * sd # 날의 넓은 면이 보는 쪽 (이물이나 고물)
		var y := z.cross(x)
		var b := Basis(x, y, z) * Basis(Vector3.RIGHT, deg_to_rad(FEATHER * (1.0 - k) * smoothstep(0.05, 0.35, absf(a)) - 4.0) * sd)
		oars[i].global_transform = Transform3D(b, at)
		blade[i] = at + x * BLADE
		wet[i] = clampf((0.05 + tide[i] - blade[i].y) / 0.15, 0.0, 1.0)
		hold.append([at - x * GRIP, x])
	var mean := (amp.x + amp.y) * 0.5
	var body_to := {"lean": deg_to_rad(LEAN.x + LEAN.y * mean * body(phase)), "twist": deg_to_rad(13.0) * (amp.y - amp.x) * 0.5 * swing(phase), "tilt": 0.0, "feet": 0.0} # 두 노가 다르게 움직이면 어깨가 돈다
	body_to["look"] = Vector2(0.0, body_to.lean * 0.2) # 눈은 멀리 둔다
	var w := float(other.get("w", 0.0))
	if w > 0.0:
		var put := smoothstep(0.0, 0.75, w) # 노를 먼저 내려놓고 줄을 쥔다
		for i in 2:
			var to: Transform3D = tf * (lay[i] as Transform3D)
			to.origin.y += 0.12 * sin(PI * put) # 뱃전과 무릎을 넘긴다
			oars[i].global_transform = (oars[i].global_transform as Transform3D).interpolate_with(to, put)
			hold[i][0] = (hold[i][0] as Vector3).lerp(other.hold[i][0], w)
			hold[i][1] = (hold[i][1] as Vector3).slerp((other.hold[i][1] as Vector3).normalized(), w).normalized()
		for k in ["lean", "twist", "tilt", "feet", "look"]: body_to[k] = lerp(body_to[k], other[k], w)
	_sit(tf, hold, body_to)

# 고물에 앉아 키를 잡는다 (#79). 노는 앞으로 밀어 얹어 둔다. st는 앉은 자리의 좌표다 (sailing.gd의 seat)
const STOWED := Vector3(0.0, 0.0, 0.75)
func helm(tf: Transform3D, st: Transform3D, to: Dictionary) -> void:
	for i in 2:
		var l: Transform3D = lay[i]
		oars[i].transform = Transform3D(l.basis, l.origin + STOWED)
		blade[i] = tf * (l.origin + STOWED + l.basis.x * BLADE)
		wet[i] = 0.0
	_sit(st, to.hold, to)

func _sit(tf: Transform3D, hold: Array, to: Dictionary) -> void:
	var sk: Skeleton3D = hero.rig.sk
	if _hands.is_empty(): _learn(sk)
	var inv := sk.global_transform.affine_inverse()
	var fwd := (inv.basis * -tf.basis.z).normalized() # 고물 쪽
	var up := (inv.basis * Vector3.UP).normalized()
	var side := up.cross(fwd).normalized() # 사람의 왼쪽. 고물을 보므로 배의 -x다
	var lean: float = to.lean
	var twist: float = to.twist
	var tilt: float = to.tilt
	for q in [["spine", 0.32], ["chest", 0.34], ["upper_chest", 0.34]]:
		_turn(sk, q[0], Basis(fwd, tilt * q[1]) * Basis(up, twist * q[1]) * Basis(side, lean * q[1]))
	# 팔이 모자라면 윗몸을 더 숙이고, 한쪽만 모자라면 그쪽 어깨를 내민다
	for r in 3:
		var short := [0.0, 0.0] # 왼손, 오른손
		for i in 2:
			var n: String = ["L", "R"][i]
			var sh := sk.get_bone_global_pose(sk.find_bone("upper_arm." + n)).origin
			var elbow := sk.get_bone_global_pose(sk.find_bone("forearm." + n)).origin
			var wrist := sk.get_bone_global_pose(sk.find_bone("hand." + n)).origin
			var at: Vector3 = inv * (hold[1 - i][0] as Vector3)
			short[i] = maxf(sh.distance_to(at) - float(_hands[n].reach) * 0.93 - (sh.distance_to(elbow) + elbow.distance_to(wrist)) * 0.985, 0.0)
		if short[0] + short[1] < 0.001: break
		var more := minf((short[0] + short[1]) * 0.5 / 0.50, 0.25)
		var turn := clampf((short[1] - short[0]) * 0.5 / 0.20, -0.25, 0.25) # 오른쪽 어깨를 앞으로
		for q in [["spine", 0.32], ["chest", 0.34], ["upper_chest", 0.34]]:
			_turn(sk, q[0], Basis(up, turn * q[1]) * Basis(side, more * q[1]))
		lean += more
		twist += turn
	for q in [["neck", 0.4375], ["head", 0.5625]]:
		_turn(sk, q[0], Basis(fwd, -tilt * 0.7 * q[1]) * Basis(side, (to.look.y - lean) * q[1]) * Basis(up, (to.look.x - twist * 0.8) * q[1]))
	var foot_at: Vector3 = inv * (tf * Vector3(seat.x + to.feet, floor_y + float(to.get("floor", 0.0)), seat.z))
	var ground: Vector3 = inv * hero.position
	var deck := (inv.basis * tf.basis.y).normalized() # 발은 기운 배의 바닥을 따라간다. 윗몸처럼 곧추세우면 바닥에서 미끄러진다
	var abeam := deck.cross(fwd).normalized()
	for q in [["L", 1.0, 1], ["R", -1.0, 0]]:
		var n: String = q[0]
		var s := float(q[1])
		# 다리: 두 발로 바닥을 버틴다
		var ids := [sk.find_bone("thigh." + n), sk.find_bone("shin." + n), sk.find_bone("foot." + n)]
		var foot := sk.get_bone_global_pose(ids[2])
		var ankle := (foot.origin - ground).dot(up)
		two(sk, ids, foot_at + fwd * FEET.x + abeam * (FEET.y * s) + deck * (ankle + 0.035), up + side * (0.16 * s), Basis(abeam, -deg_to_rad(FEET.z)) * foot.basis)
		# 팔: 손목을 손잡이에 맞춘다. 손의 방향은 아래팔을 따르므로 두 번 되풀이한다
		var arm := [sk.find_bone("upper_arm." + n), sk.find_bone("forearm." + n), sk.find_bone("hand." + n)]
		var at: Vector3 = inv * (hold[q[2]][0] as Vector3)
		var ax: Vector3 = -(inv.basis * (hold[q[2]][1] as Vector3)).normalized() # 새끼손가락에서 집게손가락으로: 노의 안쪽 끝을 향한다
		var hd: Dictionary = _hands[n]
		for r in 2:
			var fore := (sk.get_bone_global_pose(arm[2]).origin - sk.get_bone_global_pose(arm[1]).origin)
			if r == 0: fore = at - sk.get_bone_global_pose(arm[0]).origin
			var f := (fore - ax * fore.dot(ax)).normalized()
			var p := f.cross(ax) * float(hd.turn) # 손바닥이 보는 쪽
			f = (f * cos(0.22) - p * sin(0.22)).normalized() # 손목을 조금 젖힌다
			p = f.cross(ax) * float(hd.turn)
			var want := Basis(f, ax, f.cross(ax)) * (hd.frame as Basis).inverse()
			var wrist := at - f * float(hd.reach) - p * 0.030
			two(sk, arm, wrist, -up + side * (0.55 * s) - fwd * 0.25, want)
			var got := sk.get_bone_global_pose(arm[2]).origin
			gap[q[2]] = (got - wrist).length()
			grip[q[2]] = sk.global_transform * (got + at - wrist)
		for g in hd.fingers: sk.set_bone_pose_rotation(g[0], g[1])

# 쉬는 자세에서 손의 축과 손가락을 굽힌 각을 한 번 셈해 둔다
func _learn(sk: Skeleton3D) -> void:
	for n in ["L", "R"]:
		var hand := sk.get_bone_global_rest(sk.find_bone("hand." + n))
		var at := func(b: String) -> Vector3: return sk.get_bone_global_rest(sk.find_bone(b + "." + n)).origin
		var f: Vector3 = (at.call("middle.01") - hand.origin).normalized()
		var a: Vector3 = at.call("index.01") - at.call("pinky.01")
		a = (a - f * a.dot(f)).normalized()
		var nrm := f.cross(a)
		var thumb: Vector3 = at.call("thumb.03") - at.call("index.01") # 엄지는 손바닥 쪽으로 처져 있다
		var turn := signf(nrm.dot(thumb))
		var palm := nrm * turn
		var axis := f.cross(palm).normalized()
		var fg := []
		for finger in ["index", "middle", "ring", "pinky"]:
			for j in 3:
				var id := sk.find_bone("%s.%02d.%s" % [finger, j + 1, n])
				fg.append([id, _bent(sk, id, axis, float(CURL[j]))])
		for j in 3: # 엄지는 손잡이 밑으로 감는다
			var id := sk.find_bone("thumb.%02d.%s" % [j + 1, n])
			var ax2: Vector3 = f if j == 0 else axis.lerp(f * turn, 0.4).normalized()
			fg.append([id, _bent(sk, id, ax2 * (1.0 if j > 0 else turn), [18.0, 24.0, 34.0][j])])
		_hands[n] = {"frame": hand.basis.inverse() * Basis(f, a, f.cross(a)), "turn": turn, "reach": (at.call("middle.01") - hand.origin).length() * 0.98, "fingers": fg}

func _bent(sk: Skeleton3D, id: int, axis: Vector3, deg: float) -> Quaternion:
	var rest := sk.get_bone_rest(id).basis.get_rotation_quaternion()
	var own := (sk.get_bone_global_rest(id).basis.orthonormalized().inverse() * axis).normalized()
	return rest * Quaternion(own, deg_to_rad(deg))

func _turn(sk: Skeleton3D, bone: String, r: Basis) -> void:
	var id := sk.find_bone(bone)
	var g := sk.get_bone_global_pose(id).basis
	var up := sk.get_bone_parent(id)
	var gp := sk.get_bone_global_pose(up).basis if up >= 0 else Basis()
	sk.set_bone_pose_rotation(id, (gp.inverse() * (r * g)).get_rotation_quaternion())

# 뼈 둘(a → b → c)을 굽혀 끝(c)을 goal에 놓고, 끝의 방향을 last로 둔다. 모두 뼈대의 좌표다
static func two(sk: Skeleton3D, ids: Array, goal: Vector3, pole: Vector3, last: Basis) -> void:
	var a := sk.get_bone_global_pose(ids[0])
	var b := sk.get_bone_global_pose(ids[1])
	var c := sk.get_bone_global_pose(ids[2])
	var l1 := a.origin.distance_to(b.origin)
	var l2 := b.origin.distance_to(c.origin)
	var d := goal - a.origin
	var len := clampf(d.length(), absf(l1 - l2) + 0.01, l1 + l2 - 0.005)
	var dir := d.normalized()
	var k := (l1 * l1 + len * len - l2 * l2) / (2.0 * l1 * len)
	var n := (pole - dir * pole.dot(dir)).normalized()
	var knee := a.origin + dir * l1 * k + n * l1 * sqrt(maxf(1.0 - k * k, 0.0))
	var r1 := Basis(Quaternion((b.origin - a.origin).normalized(), (knee - a.origin).normalized()))
	var ga := r1 * a.basis
	var c1 := knee + r1 * (c.origin - b.origin)
	var r2 := Basis(Quaternion((c1 - knee).normalized(), (a.origin + dir * len - knee).normalized()))
	var gb := r2 * r1 * b.basis
	var up: int = sk.get_bone_parent(ids[0])
	var gp := sk.get_bone_global_pose(up).basis if up >= 0 else Basis()
	sk.set_bone_pose_rotation(ids[0], (gp.inverse() * ga).get_rotation_quaternion())
	sk.set_bone_pose_rotation(ids[1], (ga.inverse() * gb).get_rotation_quaternion())
	sk.set_bone_pose_rotation(ids[2], (gb.inverse() * last).get_rotation_quaternion())
