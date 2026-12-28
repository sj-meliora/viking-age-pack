class_name BoatRide
extends RefCounted
# 노를 저어 원해의 어장을 다니는 배 (#61, #77, Claude가 정한 결정). 선착장에서 배에 다가가면 "원해로 나가기"가 뜬다(interact.gd).
# - 화면이 어두워진 동안 어장으로 넘어간다(sea.gd). 노 젓는 소리가 두 곳을 잇고, 밝아지면 배가 이미 나아가고 있다.
# - 조이스틱을 민 쪽으로 뱃머리를 돌리며 나아간다(걷기와 같이 카메라가 보는 쪽이 앞이다). 몸과 노의 움직임은 rowing.gd가 정한다.
# - 배는 무겁다: 당길 때마다 조금씩 빨라지고, 손을 놓으면 십여 초를 미끄러지다 선다. 옆으로는 잘 밀리지 않는다.
# - 물이 얕은 곳, 바위, 어장의 끝에서는 밀려나며 비켜 돈다.
# - 집 앞에서는 젓지 않는다. 사용자가 2026-12-28에 집 근처의 낚시는 넣지 않기로 했다. 배는 매여 있고, 낚은 고기는 덕장에 걸린다.

const FADE := 0.45  # 타고 내릴 때 어두워지는 시간(초)
const HOLD := 1.4    # 어두운 채로 노 젓는 소리만 들리는 시간(초)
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

var main
var world: World
var hero: Hero
var yard
var home := Transform3D() # 배가 매여 있는 자리
var stand := Vector2(7.6, 36.6) # 선착장에서 타고 내리는 자리
var phase := "" # "" | in(어두워진다) | go | out
var t := 0.0
var at := Vector2.ZERO # 배의 가운데 (x, z)
var v := 0.0
var yaw := 0.0
var vel := Vector2.ZERO # 배가 미끄러지는 빠르기 (x, z, m/s)
var row := Rowing.new()
var wake: Wake
var spray: Spray
var going := false # 막 넘어와서 저절로 젓는 동안
var fish := Fishing.new() # 배를 세우고 손낚싯줄로 낚는다 (#62)
var rig := Sailing.new() # 돛 (#79)
var crew: Crew # 노 젓는 사람들 (#64). 있으면 주인공은 고물에서 키를 잡고, 노는 이 사람들이 젓는다
var need := NEED
var hull: Array = HULL
var _dipped := [false, false]
var blocked := false # 이번 프레임에 뭍이나 어장의 끝에 밀렸다
var _eye_v := Vector2.ZERO
var _eye_p := Vector2.ZERO
var _swing := 0.0 # 화면이 스스로 도는 빠르기 (rad/s)
var _calm := 9.0 # 손가락으로 화면을 돌린 뒤로 흐른 시간(초)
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
	row.setup(hero, yard.boats[0][0], yard.boat_info, yard.oar_mesh, yard.mats.get("oar", yard.mats.wood))
	row.sea_y = water
	wake = Wake.new()
	main.add_child(wake)
	wake.setup(world)
	spray = Spray.new()
	main.add_child(spray)
	spray.setup(world)
	fish.setup(self)
	rig.setup(self)
	main.interact.add({"id": "boat", "name": "낚싯배", "at": stand, "look": home * Vector3(0, 0.9, 0),
		"acts": [{"id": "sea", "text": "원해로 나가기"}], "run": func(_a): start()})

func busy() -> bool:
	return phase != ""

func labels() -> Array:
	if phase != "go": return ["", ""]
	if fish.busy(): return fish.labels()
	var l := []
	for a in _acts(): l.append({"fish": "줄 내리기", "sail": "돛 올리기", "row": "돛 내리기"}[a])
	l.append_array(["", ""])
	return l.slice(0, 2) # 집으로 돌아가는 것은 빠른 메뉴에 있다 (sea_menu.gd)

func _acts() -> Array:
	if rig.on(): return ["row"] if rig.phase == "up" and rig.hoist >= 1.0 else []
	var a := []
	if fish.can() and crew == null: a.append("fish")
	if rig.can(): a.append("sail")
	return a

# 원해로 나간다
func start() -> void:
	phase = "in"
	t = 0.0

func press(i := 0) -> void:
	if phase != "go": return
	if fish.busy():
		fish.press(i)
		return
	var a := _acts()
	if i >= a.size(): return
	match a[i]:
		"fish": fish.start()
		"sail": rig.start()
		"row": rig.stop()

# 화면이 어두워졌다 밝아지면 선착장에 서 있다
func go_home() -> void:
	if phase != "go": return
	phase = "out"
	t = 0.0

# 원해에서 배를 바꾼다 (#64): 어두워졌다 밝아지면 들어온 자리에서 다른 배에 타고 있다
func swap() -> void:
	if phase != "go" or going: return
	phase = "swap"
	t = 0.0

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
	spray.clear()
	rig.rig()
	if crew != null:
		rig.man()
		main.cam.dist = Sailing.DIST
	_eye_p = p
	going = false
	_eye_v = Vector2(sin(yaw), cos(yaw)) * v
	yard.riding = true
	_sweep(1.0)
	hero.afloat = true
	yard.aboard = Vector3(row.seat.x, row.seat.z, 1.0)
	hero.wade = 0.0
	hero.speed = 0.0
	hero.play_use("sit", 0.0)
	hero.use_w = 1.0
	main.world.shadow_reach(maxf(SHADE, main.cam.dist + 7.0))
	_put(0.0)

# 원해의 p에서 노를 잡는다 (#75). 뱃머리는 y를 본다. sea.gd의 enter가 부른다
var lift := 0.0 # 카메라가 따라 오르내리는 물의 높이 (m)
func sail(p: Vector2, y: float) -> void:
	v = 0.0
	vel = Vector2.ZERO
	_board(p, y)

func _sweep(k: float) -> void:
	for m in ["hull", "oar", "rope"]:
		if yard.mats.has(m): yard.mats[m].set_shader_parameter("swept", k)

# 배에서 내려 선착장에 선다
func cancel() -> void:
	if phase == "": return
	phase = ""
	dark = 0.0
	fish.stop()
	main.sea.leave()
	rig.strike()
	RaidShip.unfit(main) # 집 앞에는 낚싯배가 매여 있다
	yard.riding = false
	_sweep(0.0)
	hero.afloat = false
	row.stow()
	wake.clear()
	spray.clear()
	yard.aboard = Vector3.ZERO
	yard.heel = Vector3.ZERO
	yard.glide = 0.0
	main.world.shadow_reach()
	yard.moor(home)
	yard.rock(0.0)
	hero.stop_use(true)
	var to := Vector2(home.origin.x, home.origin.z) - stand
	hero.place(stand.x, stand.y, atan2(to.x, to.y))

const AHEAD := {"x": 0.0, "y": -1.0, "m": 1.0, "run": false}
func step(dt: float, stick := {}) -> bool:
	if phase == "":
		dark = maxf(dark - dt / FADE, 0.0) # 선착장에 돌아와 밝아진다
		return false
	t += dt
	match phase:
		"in":
			dark = smoothstep(0.0, FADE, t)
			hero.glide(hero.position, hero.yaw, 0.0, dt)
			if t < FADE: return true
			if main.talk.cam_on: main.talk.cancel() # 말을 걸고 돌아오던 카메라가 바다까지 따라오지 않게 한다
			main.sea.enter()
			main.cam.yaw = yaw + PI
			main.cam.pitch = 0.20
			main.cam.dist = maxf(main.cam.dist, 5.4)
			main._update_camera(0.0, false)
			going = true
			dark = 1.0
			return true
		"out":
			dark = smoothstep(0.0, FADE, t)
			if t >= FADE and fish.busy(): fish.stop()
			if t >= FADE + HOLD:
				cancel()
				dark = 1.0
				main.cam.yaw = hero.yaw + PI
				main._update_camera(0.0, false)
				return true
		"swap":
			dark = smoothstep(0.0, FADE, t)
			stick = {}
			if t >= FADE:
				if fish.busy(): fish.stop()
				if RaidShip.on(): RaidShip.unfit(main)
				else: RaidShip.fit(main)
				main.sea.board()
				main.cam.yaw = yaw + PI
				main._update_camera(0.0, false)
				going = true
				dark = 1.0
				return true
		"go":
			if going: # 넘어온 뒤 어두운 동안은 저절로 젓는다
				dark = 1.0 - smoothstep(HOLD, HOLD + FADE, t)
				if t < HOLD: stick = AHEAD
				else: going = dark > 0.0
	if phase == "out": stick = AHEAD if t > FADE else {}
	if rig.on(): rig.step(dt, stick)
	if phase == "go": dark = maxf(dark if going else 0.0, rig.dark)
	_steer(dt, {} if fish.busy() else stick)
	fish.step(dt, stick)
	_put(dt)
	return true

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
	if rig.on():
		rig.sail_on(dt, stick)
		_move(dt)
		_look_back(dt, 0.0, stick)
		return
	if crew != null:
		_command(dt, pull, veer)
		_move(dt)
		_look_back(dt, m, stick)
		return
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
	_look_back(dt, m, stick)

# 여럿이 젓는 긴 배 (#64): 주인공은 키로 돌리고, 조이스틱을 민 만큼 사람들이 젓는다. 무거워서 천천히 빨라지고 오래 미끄러진다
const HEAVY := Vector2(0.012, 0.014) # 물의 저항
const HEAVE := 0.60 # 당기는 동안의 가속 (m/s²)
func _command(dt: float, pull: float, veer: float) -> void:
	oarsmen = maxf(pull, absf(veer) * 0.45)
	var fwd := Vector2(sin(yaw), cos(yaw))
	v = vel.dot(fwd)
	var side := vel - fwd * v
	v += crew.pull * HEAVE * dt
	v -= (HEAVY.x * v + HEAVY.y * v * absf(v)) * dt
	rig.rudder = lerpf(rig.rudder, -veer, 1.0 - exp(-dt / 0.5))
	turn += (-rig.rudder * (Sailing.TURN * minf(absf(v), 3.2) + 0.05) - turn) * (1.0 - exp(-dt / 1.2))
	vel = fwd * v + side * exp(-SLIDE * dt)

var oarsmen := 0.0 # 사람들이 젓는 세기 (0~1)
func _look_back(dt: float, m: float, stick: Dictionary) -> void:
	# 화면: 손가락으로 돌리지 않는 동안 천천히 배의 뒤로 돌아온다
	_calm += dt
	if main.cam_look > 0.001: _calm = 0.0
	# 스틱을 아래로 당겨 카메라 쪽으로 올 때에는 돌아가지 않는다. 돌아가면 가려는 쪽도 함께 돌아서 끝없이 맴돈다
	var back := smoothstep(-0.75, 0.6, -float(stick.get("y", 0.0)) / maxf(m, 0.05)) if m > 0.05 else rig.eye_k # 돛을 달면 손을 놓아도 배를 따라 돈다
	var w := clampf(wrapf(yaw + PI + rig.cam_off() - main.cam.yaw, -PI, PI) * 0.55, -0.8, 0.8) * back * maxf(smoothstep(0.1, 0.5, absf(v)), rig.eye_k) * smoothstep(1.5, 3.5, _calm)
	_swing = 0.0 if _calm == 0.0 else lerpf(_swing, w * lerpf(1.0, 0.75, rig.eye_k), 1.0 - exp(-dt / lerpf(0.4, 1.0, rig.eye_k))) # 돛을 달면 카메라가 멀어서 천천히 돈다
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

# 그 자리의 땅의 높이(m). 물 밑은 음수다
func ground(p: Vector2) -> float:
	return main.sea.ground(p)

# 그 자리의 물의 높이(m)
func water(p: Vector2) -> float:
	return main.sea.height(p)

# 막힌 정도(m): 0보다 크면 배가 있을 수 없는 자리다
func block(p: Vector2) -> float:
	return maxf(main.sea.ground(p) + need, main.sea.outside(p))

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
		for h in hull:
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
	yard.heel = Vector3(deg_to_rad(-0.45 * mean * Rowing.body(row.phase)), -sway + turn * v * lerpf(0.10, 0.045, rig.eye_k), 0.012)
	yard.heel.y += fish.heel() - rig.list_
	yard.glide = v
	yard.moor(base)
	yard.rock(dt)
	var tf: Transform3D = yard.boats[0][0].transform
	var back := yaw + (0.0 if rig.aft else PI) # 노를 저을 때에는 고물을, 돛을 달면 이물을 보고 앉는다
	var st := tf * rig.seat() if rig.aft else tf
	var d: Array = main.use.info.seat.center
	hero.position = st * (row.seat + Vector3(fish.shift(), 0, 0)) - Basis(Vector3.UP, back) * Vector3(d[0], float(main.use.info.seat.height), -d[1])
	hero.yaw = wrapf(back, -PI, PI)
	hero.target_yaw = hero.yaw
	hero.rotation.y = hero.yaw
	hero.hold_use(dt)
	yard.aboard.x = row.seat.x + fish.shift()
	if rig.aft: row.helm(tf, st, rig.pose(tf))
	else: row.pose(tf, fish.pose(tf, dt))
	rig.draw(dt, tf)
	if crew != null: crew.step(dt, tf, 0.0 if rig.on() else oarsmen)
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
	if dt > 0.0: spray.step(dt, main.sea, tf, vel, v, main.camera.global_position)
	# 당길 때마다 배가 울컥 나아가는 것을 카메라가 다 따라가면 화면이 출렁인다. 카메라는 고른 빠르기로 따라간다
	_eye_v = _eye_v.lerp(vel, 1.0 - exp(-dt / 1.2))
	_eye_p += (_eye_v + (at - _eye_p) * 1.3) * dt
	var up := water(_eye_p) * Sea.EYE_K
	lift = lerpf(lift, up, 1.0 - exp(-dt / Sea.EYE_T)) if dt > 0.0 else up
	eye = Vector3(_eye_p.x, home.origin.y + lift, _eye_p.y) + Basis(Vector3.UP, yaw) * EYE.lerp(Fishing.EYE, smoothstep(0.0, 1.0, fish.w)).lerp(Sailing.EYE, smoothstep(0.0, 1.0, rig.eye_k))
