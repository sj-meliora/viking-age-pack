class_name BoatRide
extends RefCounted
# 노를 저어 농장 앞의 물을 다니는 배 (#61, Claude가 정한 결정). 선착장에서 배에 다가가면 버튼이 뜬다(interact.gd).
# - 조이스틱을 민 쪽으로 뱃머리를 돌리며 나아간다(걷기와 같이 카메라가 보는 쪽이 앞이다). 몸과 노의 움직임은 rowing.gd가 정한다.
# - 배는 무겁다: 당길 때마다 조금씩 빨라지고, 손을 놓으면 십여 초를 미끄러지다 선다. 옆으로는 잘 밀리지 않는다.
# - 물이 얕은 곳, 선착장, 바위, 범위의 끝에서는 밀려나며 비켜 돈다.
# - 시험과 "재기"는 정해 둔 길(PATH)을 같은 빠르기로 가는 begin(거리, 빠르기)을 쓴다 (#59). 앞의 판과 같은 자리를 견주기 위해서다.

const TOP := 2.0    # m/s. 길을 따라갈 때의 빠르기
const ACC := 0.35   # m/s². 길에서 떠나고 닿을 때
const STIFF := 2.2  # 뱃머리가 길을 따라 도는 세기(1/초)
const FADE := 0.45  # 타고 내릴 때 어두워지는 시간(초)
const SHADE := 12.0  # 배를 탄 동안 그림자를 그리는 거리(m). 배 끝까지 들어온다
const EYE := Vector3(0.0, 1.12, -0.35) # 카메라가 보는 곳 (배에서)
# 젓기
const PERIOD := Vector2(3.0, 2.15) # 한 번 젓는 시간(초): 살살 밀 때와 끝까지 밀 때
const HASTE := 1.75   # 달리기로 밀 때의 시간(초)
const PULL_ACC := 1.25 # 당기는 동안 배에 주는 가장 큰 가속(m/s²)
const DRAG := Vector2(0.06, 0.05) # 물의 저항: 빠르기에 비례하는 몫과 제곱에 비례하는 몫
const SLIDE := 1.6    # 옆으로 밀리는 빠르기가 줄어드는 세기(1/초)
const SPIN := 0.55    # 뱃머리가 도는 가장 빠른 각(rad/s)
const REST := 0.74    # 손을 놓으면 노를 물 위에 들고 멈추는 때 (rowing.gd의 phase)
# 다닐 수 있는 물
const NEED := 0.48    # 배에 필요한 물의 깊이(m). 배는 0.31 m 잠긴다
const HULL := [Vector2(0, 2.95), Vector2(0, -2.95), Vector2(0.55, 1.9), Vector2(-0.55, 1.9), Vector2(0.55, -1.9), Vector2(-0.55, -1.9), Vector2(0.85, 0.6), Vector2(-0.85, 0.6), Vector2(0.85, -0.6), Vector2(-0.85, -0.6)]
const AREA := {"c": Vector2(-5.0, 20.0), "x": 120.0, "z": 140.0} # 범위: 물가에서 140 m까지, 좌우로 120 m (game/design/boat_range.py의 안)
const NEAR := 7.0     # 선착장의 제자리에서 이만큼 안이면 내릴 수 있다(m)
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
var at := Vector2.ZERO # 배의 가운데 (x, z)
var v := 0.0
var yaw := 0.0
var vel := Vector2.ZERO # 배가 미끄러지는 빠르기 (x, z, m/s)
var auto := false # 정해 둔 길을 간다 (시험과 "재기")
var row := Rowing.new()
var wake: Wake
var fish := Fishing.new() # 배를 세우고 손낚싯줄로 낚는다 (#62)
var _dipped := [false, false]
var rocks := [] # 물에 잠긴 바위: [자리, 반지름]
var blocked := false # 이번 프레임에 뭍이나 선착장에 밀렸다
var _eye_v := Vector2.ZERO
var _eye_p := Vector2.ZERO
var _swing := 0.0 # 화면이 스스로 도는 빠르기 (rad/s)
var _calm := 9.0 # 손가락으로 화면을 돌린 뒤로 흐른 시간(초)
# 집 앞에서 노를 젓고 낚시하는 것을 게임에서 보일지. 사용자가 2026-12-28에 집 앞에는 넣지 않기로 했다. 원해(#77)가 될 때까지, 원해를 만드는
# 브랜치의 사전 릴리즈에서만 켜서 조작을 해 보는 자리로 쓴다. main에 병합하는 판에서는 끈다
const AT_HOME := false
var offered := false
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
	for r in world.terrain.rocks:
		if world.height(r[0], r[1]) < 0.3 and r[1] > 20.0: rocks.append([Vector2(r[0], r[1]), float(r[2]) * 0.95])
	row.setup(hero, yard.boats[0][0], yard.boat_info, yard.oar_mesh, yard.mats.get("oar", yard.mats.wood))
	wake = Wake.new()
	main.add_child(wake)
	wake.setup(world)
	fish.setup(self)
	if AT_HOME: offer()

# "배 타기" 버튼을 상호 작용에 넣는다. 시험은 늘 넣는다 (testrun.gd)
func offer() -> void:
	if offered: return
	offered = true
	main.interact.add({"id": "boat", "name": "낚싯배", "at": stand, "look": home * Vector3(0, 0.9, 0),
		"acts": [{"id": "sea", "text": "원해로 나가기"}, {"id": "ride", "text": "배 타기"}], "run": func(a): start(a == "sea")})

func busy() -> bool:
	return phase != ""

func labels() -> Array:
	if phase != "go": return ["", ""]
	if fish.busy(): return fish.labels()
	if yard.sea != null: return ["줄 내리기" if fish.can() else "", ""] # 집으로 돌아가는 것은 빠른 메뉴에 있다 (sea_menu.gd)
	return ["내리기" if _by_jetty() else "선착장으로 돌아가기", "줄 내리기" if fish.can() else ""]

func _by_jetty() -> bool:
	var p: Vector3 = yard.boats[0][1].origin
	return Vector2(p.x - home.origin.x, p.z - home.origin.z).length() < NEAR

var away := false # 원해로 나간다
func start(far := false) -> void:
	away = far
	phase = "in"
	t = 0.0

func press(i := 0) -> void:
	if phase != "go": return
	if fish.busy():
		fish.press(i)
		return
	if i == 1 or yard.sea != null:
		if fish.can(): fish.start()
		return
	go_home()

# 화면이 어두워졌다 밝아지면 선착장에 서 있다
func go_home() -> void:
	if phase != "go": return
	phase = "out"
	t = 0.0

# 길의 s0 m 자리에서 바로 시작한다 (시험이 쓴다)
func begin(s0: float, v0: float) -> void:
	auto = true
	s = s0
	v = v0
	var p := curve.sample_baked(s, false)
	_board(p, _heading(s))
	vel = Vector2(sin(yaw), cos(yaw)) * v

# 매인 배에 앉는다. 이제부터 조이스틱으로 젓는다
func embark() -> void:
	auto = false
	v = 0.0
	vel = Vector2.ZERO
	_board(Vector2(home.origin.x, home.origin.z), home.basis.get_euler().y)

func _board(p: Vector2, y: float) -> void:
	phase = "go"
	t = 0.0
	dark = 0.0
	yaw = y
	turn = 0.0
	at = p
	settle = 0.0
	_swing = 0.0
	row.phase = REST
	row.amp = Vector2.ZERO
	wake.clear()
	_eye_p = p
	_eye_v = Vector2(sin(yaw), cos(yaw)) * v
	yard.riding = true
	_sweep(1.0)
	hero.afloat = true
	hero.mirror(true)
	for o in row.oars: o.layers |= World.REFLECT_LAYER
	yard.aboard = Vector3(row.seat.x, row.seat.z, 1.0)
	hero.wade = 0.0
	hero.speed = 0.0
	hero.play_use("sit", 0.0)
	hero.use_w = 1.0
	main.world.shadow_reach(maxf(SHADE, main.cam.dist + 7.0))
	_put(0.0)

# 원해의 p에서 노를 잡는다 (#75). 뱃머리는 y를 본다
var lift := 0.0 # 카메라가 따라 오르내리는 물의 높이 (m)
func sail(p: Vector2, y: float) -> void:
	auto = false
	v = 0.0
	vel = Vector2.ZERO
	_board(p, y)

func _sweep(k: float) -> void:
	for m in ["hull", "oar"]:
		if yard.mats.has(m): yard.mats[m].set_shader_parameter("swept", k)

# 배에서 내려 선착장에 선다
func cancel() -> void:
	if phase == "": return
	phase = ""
	dark = 0.0
	fish.stop()
	if yard.sea != null: main.sea.leave()
	yard.riding = false
	_sweep(0.0)
	hero.afloat = false
	hero.mirror(false)
	for o in row.oars: o.layers &= ~World.REFLECT_LAYER
	row.stow()
	wake.clear()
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

func step(dt: float, stick := {}) -> bool:
	if phase == "": return false
	t += dt
	match phase:
		"in":
			dark = smoothstep(0.0, FADE, t)
			hero.glide(hero.position, hero.yaw, 0.0, dt)
			if t < FADE: return true
			if away: main.sea.enter()
			else: embark()
			main.cam.yaw = yaw + PI
			main.cam.pitch = 0.20
			main.cam.dist = maxf(main.cam.dist, 5.4)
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
	if auto: _follow_path(dt)
	else: _steer(dt, stick if phase == "go" and not fish.busy() else {})
	fish.step(dt, stick)
	_put(dt)
	return true

# 정해 둔 길을 간다. 노는 그 빠르기에 맞는 박자로 젓는다
func _follow_path(dt: float) -> void:
	var left := curve.get_baked_length() - s
	v = minf(minf(v + ACC * dt, TOP), sqrt(2.0 * ACC * maxf(left, 0.0)))
	if left < 0.01: v = 0.0
	s = minf(s + v * dt, curve.get_baked_length())
	# 배는 무거워서 뱃머리가 길을 조금 늦게 따라 돈다. 배가 돌면 화면도 함께 돈다
	turn += (wrapf(_heading(s) - yaw, -PI, PI) * STIFF * STIFF - turn * 2.0 * STIFF) * dt
	yaw += turn * dt
	main.cam.yaw += turn * dt
	at = curve.sample_baked(s, false)
	vel = Vector2(sin(yaw), cos(yaw)) * v
	_stroke(dt, 0.8 if left > 6.0 else 0.0, 0.0, false)

# 조이스틱으로 젓는다
func _steer(dt: float, stick: Dictionary) -> void:
	var m := clampf(float(stick.get("m", 0.0)), 0.0, 1.0)
	var fwd := Vector2(sin(yaw), cos(yaw))
	v = vel.dot(fwd)
	var pull := 0.0 # 두 노를 함께 당기는 몫
	var veer := 0.0 # 두 노의 차이. 양수면 뱃머리가 +yaw로 돈다
	if m > 0.05:
		var want: float = main.cam.yaw + PI + atan2(-float(stick.x), -float(stick.y))
		var e := wrapf(want - yaw, -PI, PI)
		pull = clampf(cos(e) * 1.25, -0.55 if v > 0.25 else 0.0, 1.0) * m
		veer = clampf(e / 0.7, -1.0, 1.0) * lerpf(0.55, 1.0, m)
	var done := _stroke(dt, pull, veer, bool(stick.get("run", false)) and m > 0.8)
	# 힘: 당기는 동안만 민다
	vel += fwd * done.x * PULL_ACC * dt
	turn += (done.y * SPIN * 1.9 - turn * 1.1) * dt
	turn = clampf(turn, -SPIN, SPIN)
	fwd = Vector2(sin(yaw), cos(yaw))
	v = vel.dot(fwd)
	var side := vel - fwd * v
	v -= (DRAG.x * v + DRAG.y * v * absf(v)) * dt
	vel = fwd * v + side * exp(-SLIDE * dt)
	_move(dt)
	# 화면: 손가락으로 돌리지 않는 동안 천천히 배의 뒤로 돌아온다
	_calm += dt
	if main.cam_look > 0.001: _calm = 0.0
	# 스틱을 아래로 당겨 카메라 쪽으로 올 때에는 돌아가지 않는다. 돌아가면 가려는 쪽도 함께 돌아서 끝없이 맴돈다
	var back := smoothstep(-0.75, 0.6, -float(stick.get("y", 0.0)) / maxf(m, 0.05)) if m > 0.05 else 0.0
	var w := clampf(wrapf(yaw + PI - main.cam.yaw, -PI, PI) * 0.55, -0.8, 0.8) * back * smoothstep(0.1, 0.5, absf(v)) * smoothstep(1.5, 3.5, _calm)
	_swing = 0.0 if _calm == 0.0 else lerpf(_swing, w, 1.0 - exp(-dt / 0.4))
	main.cam.yaw += _swing * dt

# 노를 한 프레임만큼 젓고, 물을 민 몫을 돌려준다: (앞으로, 도는 쪽)
func _stroke(dt: float, pull: float, veer: float, haste: bool) -> Vector2:
	var want := Vector2(clampf(pull - veer * 0.75, -0.65, 1.0), clampf(pull + veer * 0.75, -0.65, 1.0)) # (+x 노, -x 노)
	var k := maxf(absf(want.x), absf(want.y))
	var wet: float = Rowing.dip(row.phase)
	# 물을 밀던 노는 그대로 두고, 물 밖에서 세기를 바꾼다
	row.amp = row.amp.lerp(want, 1.0 - exp(-dt * lerpf(5.0, 1.4, wet)))
	var rate := 1.0 / (HASTE if haste else lerpf(PERIOD.x, PERIOD.y, k))
	if k < 0.03: # 손을 놓으면 노를 물 위로 들어 올린 채 멈춘다
		var left := fposmod(REST - row.phase, 1.0)
		rate = minf(rate, left / 0.25) if left < 0.5 else rate
		if left < 0.004: rate = 0.0
	row.phase = fposmod(row.phase + rate * dt, 1.0)
	row.quick = rate * PERIOD.y
	var push := sin(PI * row.phase / Rowing.PULL) if row.phase < Rowing.PULL else 0.0
	push *= PERIOD.y * rate # 빨리 저으면 더 세게 민다
	return Vector2(row.amp.x + row.amp.y, (row.amp.y - row.amp.x) * 1.2) * 0.5 * push

# 그 자리의 땅의 높이(m). 물 밑은 음수다. 집 앞과 원해가 다른 땅을 읽는다
func ground(p: Vector2) -> float:
	return yard.sea.ground(p) if yard.sea != null else world.height(p.x, p.y)

# 막힌 정도(m): 0보다 크면 배가 있을 수 없는 자리다
func block(p: Vector2) -> float:
	if yard.sea != null: return maxf(yard.sea.ground(p) + NEED, yard.sea.outside(p))
	var b := world.height(p.x, p.y) + NEED
	for k in world.decks: # 선착장
		var l: Vector2 = p - k.a
		var q := Vector2(l.dot(k.d), l.cross(k.d))
		var d := Vector2(maxf(maxf(-q.x, q.x - k.len), 0.0), maxf(absf(q.y) - k.half, 0.0)).length()
		b = maxf(b, 0.22 - d)
	for r in rocks: b = maxf(b, r[1] + 0.2 - p.distance_to(r[0]))
	var a: Vector2 = (p - AREA.c) / Vector2(AREA.x, AREA.z)
	return maxf(b, (pow(absf(a.x), 4.0) + pow(maxf(a.y, 0.0), 4.0) - 1.0) * 30.0)

# 배를 옮긴다. 막히면 막은 것에서 밀려나며 돌고, 그래도 막히면 그 자리에 둔다
func _move(dt: float) -> void:
	var p := at + vel * dt
	var y := yaw + turn * dt
	blocked = false
	for i in 5:
		var c := cos(y)
		var sn := sin(y)
		var worst := 0.0
		var hit := Vector2.ZERO
		var arm := Vector2.ZERO
		for h in HULL:
			var r := Vector2(h.x * c + h.y * sn, -h.x * sn + h.y * c)
			var b := block(p + r)
			if b > worst:
				worst = b
				hit = p + r
				arm = r
		if worst <= 0.0:
			at = p
			yaw = y
			return
		blocked = true
		var g := Vector2(block(hit + Vector2(0.25, 0)) - block(hit - Vector2(0.25, 0)), block(hit + Vector2(0, 0.25)) - block(hit - Vector2(0, 0.25)))
		if g.length() < 1e-5: break
		var n := -g.normalized() # 막히지 않은 쪽
		var steep := maxf(g.length() / 0.5, 0.15)
		p += n * minf(worst / steep + 0.002, 0.10)
		y += clampf((arm.y * n.x - arm.x * n.y) * 0.004, -0.006, 0.006)
		var into := vel.dot(n)
		if into < 0.0: vel -= n * into
		turn *= 0.9
	vel *= 0.5
	turn = 0.0

# 배와 사람을 놓는다. 흔들림은 배와 사람에게만 주고, 카메라가 보는 곳(eye)에는 주지 않는다
func _put(dt: float) -> void:
	var base := Transform3D(Basis(Vector3.UP, yaw), Vector3(at.x, home.origin.y, at.y))
	# 막 탔을 때 두세 번 갸우뚱하다 가라앉는다. 돌 때에는 바깥으로 기울고, 윗몸이 앞뒤로 움직이면 이물이 조금 들린다
	settle += dt
	var sway := deg_to_rad(2.4) * exp(-settle / 1.7) * cos(settle * 3.3)
	var mean := (row.amp.x + row.amp.y) * 0.5
	yard.heel = Vector3(deg_to_rad(-0.45 * mean * Rowing.body(row.phase)), -sway + turn * v * 0.10, 0.012)
	yard.heel.y += fish.heel()
	if tilt_test != Vector3.ZERO: yard.heel = tilt_test
	yard.glide = v
	yard.moor(base)
	yard.rock(dt)
	var tf: Transform3D = yard.boats[0][0].transform
	var back := yaw + PI # 고물을 보고 앉는다
	var d: Array = main.use.info.seat.center
	hero.position = tf * (row.seat + Vector3(fish.shift(), 0, 0)) - Basis(Vector3.UP, back) * Vector3(d[0], float(main.use.info.seat.height), -d[1])
	hero.yaw = wrapf(back, -PI, PI)
	hero.target_yaw = hero.yaw
	hero.rotation.y = hero.yaw
	hero.hold_use(dt)
	yard.aboard.x = row.seat.x + fish.shift()
	row.pose(tf, fish.pose(tf, dt))
	row.water(dt)
	fish.draw(dt, tf)
	if yard.mats.has("oar"): yard.mats.oar.set_shader_parameter("soak", 1.0)
	# 노가 물에서 나올 때 그 자리에 소용돌이가 남는다
	for i in 2:
		var deep: bool = row.wet[i] > 0.5
		if _dipped[i] != deep and main.sound != null and main.sound.boat != null:
			if deep: main.sound.boat.dip(i, row.blade[i], absf(row.amp[i]), row.quick)
			else: main.sound.boat.rise(i, row.blade[i], absf(row.amp[i]))
		if _dipped[i] and not deep: wake.puddle(Vector2(row.blade[i].x, row.blade[i].z), absf(row.amp[i]))
		elif deep and not _dipped[i]: wake.puddle(Vector2(row.blade[i].x, row.blade[i].z), absf(row.amp[i]) * 0.35, 0.55)
		_dipped[i] = deep
	wake.step(dt, at, yaw, v)
	# 당길 때마다 배가 울컥 나아가는 것을 카메라가 다 따라가면 화면이 출렁인다. 카메라는 고른 빠르기로 따라간다
	_eye_v = _eye_v.lerp(vel, 1.0 - exp(-dt / 1.2))
	_eye_p += (_eye_v + (at - _eye_p) * 1.3) * dt
	if auto: _eye_p = at
	if yard.sea != null: lift = lerpf(lift, yard.sea.height(_eye_p) * Sea.EYE_K, 1.0 - exp(-dt / Sea.EYE_T)) if dt > 0.0 else yard.sea.height(_eye_p) * Sea.EYE_K
	else: lift = 0.0
	eye = Vector3(_eye_p.x, home.origin.y + lift, _eye_p.y) + Basis(Vector3.UP, yaw) * EYE.lerp(Fishing.EYE, smoothstep(0.0, 1.0, fish.w))
