class_name BoatRide
extends RefCounted
# 배에 앉아 농장 앞의 물을 한 바퀴 미끄러지는 시험 (#59, Claude가 정한 결정). 노 젓기와 조작은 아직 없다(#61).
# 비친 모양의 떨림과 폰의 시간을 먼저 재려고 만들었다. 선착장에서 배에 다가가면 버튼이 뜬다(interact.gd).
# - 배는 정해 둔 길(PATH)을 따라 가고, 흔들림은 yard.gd의 것을 그대로 쓴다. 카메라는 흔들림을 따라가지 않는다.
# - 앉은 자세는 긴 의자에 앉는 동작(furniture_motion.py)에서 다리를 낮은 널에 맞게 앞으로 뻗고, 손을 그 넓적다리에 얹은 것이다.

const TOP := 2.0    # m/s. 노 둘로 느긋하게 젓는 작은 배의 빠르기
const ACC := 0.35   # m/s². 떠나고 닿을 때
const STIFF := 2.2  # 뱃머리가 길을 따라 도는 세기(1/초)
const FADE := 0.45  # 타고 내릴 때 어두워지는 시간(초)
const SEAT := Vector3(0.22, 0.30, -1.50) # 배에서 앉는 자리: 고물 쪽 널의 위, 얹어 둔 노의 옆 (pipeline/structures/beach.py의 boat)
const FLOOR := 0.06 # 배 바닥의 널의 높이
const REACH := 0.60 # 엉덩이에서 발목까지 앞으로 뻗은 거리(m)
const TOES := 14.0  # 발끝을 든 각(도)
const HAND := Vector3(0.80, 0.070, 0.035) # 손목의 자리: 넓적다리를 따라간 몫, 넓적다리에서 위로와 바깥으로(m)
const SHADE := 12.0  # 배를 탄 동안 그림자를 그리는 거리(m). 배 끝까지 들어온다
const EYE := 0.86   # 카메라가 보는 곳: 앉는 자리에서 위로(m)
# 길 (게임의 x, z). 처음은 배가 매여 있는 자리이고, 끝은 선착장 옆이다
const PATH := [[9.15, 36.9], [16.0, 66.0], [14.0, 100.0], [-10.0, 122.0], [-40.0, 118.0], [-56.4, 96.4], [-47.4, 70.3], [-34.2, 62.7], [-9.2, 68.1], [6.5, 59.5], [9.4, 39.5]] # 가장 굽은 곳의 반지름 14 m

var main
var world: World
var hero: Hero
var yard
var curve := Curve2D.new()
var home := Transform3D() # 배가 매여 있는 자리
var stand := Vector2(7.6, 36.6) # 선착장에서 타고 내리는 자리
var phase := "" # "" | in(어두워진다) | go | out
var t := 0.0
var s := 0.0
var v := 0.0
var yaw := 0.0
var tilt_test := Vector3.ZERO # 시험용: 배를 이만큼 기운 채로 둔다 (testrun.gd의 --tilt=이물,옆,깊이)
var settle := 0.0 # 배에 탄 뒤로 흐른 시간(초)
var turn := 0.0 # 뱃머리가 도는 빠르기(rad/s)
var dark := 0.0
var eye := Vector3.ZERO

func setup(m) -> void:
	main = m
	world = m.world
	hero = m.hero
	yard = world.yard
	if yard == null or yard.boats.is_empty(): return
	home = yard.boats[0][1]
	curve.bake_interval = 0.1
	var n := PATH.size()
	for i in n: # 앞뒤 점을 잇는 방향으로 부드럽게 돈다
		var p := Vector2(PATH[i][0], PATH[i][1])
		var a := Vector2(PATH[maxi(i - 1, 0)][0], PATH[maxi(i - 1, 0)][1])
		var b := Vector2(PATH[mini(i + 1, n - 1)][0], PATH[mini(i + 1, n - 1)][1])
		var d := (b - a).normalized()
		if i == 0: d = Vector2(home.basis.z.x, home.basis.z.z).normalized()
		if i == n - 1: d = Vector2(0, -1)
		curve.add_point(p, -d * p.distance_to(a) / 3.0, d * p.distance_to(b) / 3.0)
	main.interact.add({"id": "boat", "name": "낚싯배", "at": stand, "look": home * Vector3(0, 0.9, 0), "acts": [{"id": "ride", "text": "배 타기 (시험)"}], "run": func(_a): start()})

func busy() -> bool:
	return phase != ""

func labels() -> Array:
	return ["내리기" if phase == "go" else "", ""]

func start() -> void:
	phase = "in"
	t = 0.0

func press() -> void:
	if phase != "go": return
	phase = "out"
	t = 0.0

# 길의 s0 m 자리에서 바로 시작한다 (시험이 쓴다)
func begin(s0: float, v0: float) -> void:
	phase = "go"
	t = 0.0
	s = s0
	v = v0
	dark = 0.0
	yard.riding = true
	hero.afloat = true
	hero.mirror(true)
	yard.aboard = Vector3(SEAT.x, SEAT.z, 1.0)
	settle = 0.0
	hero.wade = 0.0
	hero.speed = 0.0
	hero.play_use("sit", 0.0)
	hero.use_w = 1.0
	yaw = _heading(s)
	turn = 0.0
	main.world.shadow_reach(maxf(SHADE, main.cam.dist + 7.0))
	_put(0.0)

# 배에서 내려 선착장에 선다
func cancel() -> void:
	if phase == "": return
	phase = ""
	dark = 0.0
	yard.riding = false
	hero.afloat = false
	hero.mirror(false)
	yard.aboard = Vector3.ZERO
	yard.heel = Vector3.ZERO
	yard.glide = 0.0
	main.world.shadow_reach()
	yard.moor(home)
	yard.rock(0.0)
	hero.stop_use(true)
	var to := Vector2(home.origin.x, home.origin.z) - stand
	hero.place(stand.x, stand.y, atan2(to.x, to.y))

# 뱃머리의 방향: 배 길이의 앞뒤 끝이 놓인 길의 두 점을 잇는다
func _heading(at: float) -> float:
	var a := curve.sample_baked(maxf(at - 2.5, 0.0), false)
	var b := curve.sample_baked(minf(at + 2.5, curve.get_baked_length()), false)
	return atan2(b.x - a.x, b.y - a.y)

func step(dt: float) -> bool:
	if phase == "": return false
	t += dt
	match phase:
		"in":
			dark = smoothstep(0.0, FADE, t)
			hero.glide(hero.position, hero.yaw, 0.0, dt)
			if t < FADE: return true
			begin(0.0, 0.0)
			main.cam.yaw = yaw + PI
			main.cam.pitch = 0.16
			main.cam.dist = maxf(main.cam.dist, 4.6)
			main._update_camera(0.0, false)
			dark = 1.0
			return true
		"out":
			dark = smoothstep(0.0, FADE, t)
			if t >= FADE:
				cancel()
				main.cam.yaw = hero.yaw + PI
				main._update_camera(0.0, false)
				return true
		"go":
			dark = 1.0 - smoothstep(0.0, FADE, t)
	var left := curve.get_baked_length() - s
	v = minf(minf(v + ACC * dt, TOP), sqrt(2.0 * ACC * maxf(left, 0.0)))
	if left < 0.01: v = 0.0
	s = minf(s + v * dt, curve.get_baked_length())
	# 배는 무거워서 뱃머리가 길을 조금 늦게 따라 돈다. 배가 돌면 화면도 함께 돈다
	turn += (wrapf(_heading(s) - yaw, -PI, PI) * STIFF * STIFF - turn * 2.0 * STIFF) * dt
	yaw += turn * dt
	main.cam.yaw += turn * dt
	_put(dt)
	return true

# 배와 사람을 길의 자리에 놓는다. 흔들림은 배와 사람에게만 주고, 카메라가 보는 곳(eye)에는 주지 않는다
func _put(dt: float) -> void:
	var p := curve.sample_baked(s, false)
	var base := Transform3D(Basis(Vector3.UP, yaw), Vector3(p.x, home.origin.y, p.y))
	# 사람이 앉은 뒤쪽 왼편이 조금 잠기고, 막 탔을 때 두세 번 갸우뚱하다 가라앉는다. 돌 때에는 바깥으로 기운다
	settle += dt
	var sway := deg_to_rad(2.4) * exp(-settle / 1.7) * cos(settle * 3.3)
	yard.heel = Vector3(-deg_to_rad(0.7), -deg_to_rad(1.1) - sway + turn * v * 0.10, 0.012)
	if tilt_test != Vector3.ZERO: yard.heel = tilt_test
	yard.glide = v
	yard.moor(base)
	yard.rock(dt)
	var tf: Transform3D = yard.boats[0][0].transform
	var d: Array = main.use.info.seat.center
	var root := tf * SEAT - Basis(Vector3.UP, yaw) * Vector3(d[0], float(main.use.info.seat.height), -d[1])
	hero.position = root
	hero.yaw = wrapf(yaw, -PI, PI)
	hero.target_yaw = hero.yaw
	hero.rotation.y = hero.yaw
	hero.hold_use(dt)
	_pose(tf)
	eye = base * (SEAT + Vector3(0, EYE, 0))

# 낮은 널에 앉은 다리: 발을 배 바닥의 앞쪽에 두고, 손은 넓적다리에 얹은 채로 따라 옮긴다
func _pose(tf: Transform3D) -> void:
	var sk: Skeleton3D = hero.rig.sk
	var inv := sk.global_transform.affine_inverse()
	var fwd := (inv.basis * tf.basis.z).normalized()
	var up := (inv.basis * Vector3.UP).normalized()
	var side := up.cross(fwd).normalized() # 사람의 왼쪽
	var ground: Vector3 = inv * hero.position
	for q in [["L", 1.0], ["R", -1.0]]:
		var n: String = q[0]
		var ids := [sk.find_bone("thigh." + n), sk.find_bone("shin." + n), sk.find_bone("foot." + n)]
		var a := sk.get_bone_global_pose(ids[0])
		var foot := sk.get_bone_global_pose(ids[2])
		var ankle := (foot.origin - ground).dot(up)
		var floor_at: Vector3 = inv * (tf * Vector3(SEAT.x, FLOOR, SEAT.z))
		var goal := floor_at + fwd * REACH + side * (0.12 * float(q[1])) + up * (ankle + 0.015)
		var hand := sk.get_bone_global_pose(sk.find_bone("hand." + n))
		_two(sk, ids, goal, up + side * (0.10 * float(q[1])), Basis(side, -deg_to_rad(TOES)) * foot.basis)
		var swing := sk.get_bone_global_pose(ids[0]).basis * a.basis.inverse()
		var arm := [sk.find_bone("upper_arm." + n), sk.find_bone("forearm." + n), sk.find_bone("hand." + n)]
		var pole := sk.get_bone_global_pose(arm[1]).origin - (sk.get_bone_global_pose(arm[0]).origin + hand.origin) * 0.5
		var knee := sk.get_bone_global_pose(ids[1]).origin - a.origin
		var over := (up - knee.normalized() * up.dot(knee.normalized())).normalized() # 넓적다리에서 위로
		_two(sk, arm, a.origin + knee * HAND.x + over * HAND.y + side * (HAND.z * float(q[1])), pole, swing * hand.basis)

# 뼈 둘(a → b → c)을 굽혀 끝(c)을 goal에 놓고, 끝의 방향을 last로 둔다. 모두 뼈대의 좌표다
func _two(sk: Skeleton3D, ids: Array, goal: Vector3, pole: Vector3, last: Basis) -> void:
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
