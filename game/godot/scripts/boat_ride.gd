class_name BoatRide
extends RefCounted
# 노를 저어 원해의 어장을 다니는 배 (#61, #77, Claude가 정한 결정). 선착장에서 배에 다가가면 "원해로 나가기"가 뜬다(interact.gd).
# - 화면이 어두워진 동안 어장으로 넘어간다(sea.gd). 노 젓는 소리가 두 곳을 잇고, 밝아지면 배가 이미 나아가고 있다.
# - 조이스틱을 민 쪽으로 뱃머리를 돌리며 나아간다(걷기와 같이 카메라가 보는 쪽이 앞이다). 몸과 노의 움직임은 rowing.gd가 정한다.
# - 배는 실제보다 빠르다. 힘과 저항은 실제의 배로 셈하고, 나아가는 빠르기만 boost배로 과장한다(사용자가 2026-12-28에 정함).
# - 당길 때마다 조금씩 빨라지고, 손을 놓으면 노를 물에 담가 몇 초 만에 선다. 옆으로는 잘 밀리지 않는다.
# - 물이 얕은 곳, 바위, 어장의 끝에서는 밀려나며 비켜 돈다.
# - 집 앞에서는 젓지 않는다. 사용자가 2026-12-28에 집 근처의 낚시는 넣지 않기로 했다. 배는 매여 있고, 낚은 고기는 덕장에 걸린다.

const FADE := 0.45  # 타고 내릴 때 어두워지는 시간(초)
const HOLD := 1.4    # 어두운 채로 노 젓는 소리만 들리는 시간(초). 조작 안내를 띄우면 늘어난다 (tips_ui.gd)
const SHADE := 12.0  # 배를 탄 동안 그림자를 그리는 거리(m). 배 끝까지 들어온다
const EYE := Vector3(0.0, 1.12, -0.35) # 카메라가 보는 곳 (배에서)
# 젓기
const PERIOD := Vector2(2.7, 1.75) # 한 번 젓는 시간(초): 살살 밀 때와 끝까지 밀 때
const HASTE := 1.40   # 달리기로 밀 때의 시간(초)
const PULL_ACC := 2.50 # 당기는 동안 배에 주는 가장 큰 가속(m/s², 과장하기 전)
const SURGE := 0.55   # 미는 힘에서 노의 박자를 따라 오르내리는 몫. 나머지는 고르게 민다. 과장한 빠르기에서 다 오르내리면 배가 화면에서 앞뒤로 튄다
const DRAG := Vector2(0.115, 0.096) # 물의 저항: 빠르기에 비례하는 몫과 제곱에 비례하는 몫 (과장하기 전)
const BRAKE := 0.16   # 손을 놓으면 노를 물에 담가 세우는 몫 (1/초)
const SHY := 1.3      # 이만큼의 시간(초) 앞이 막혀 있으면 미리 늦춘다. 빠른 배가 바위에 부딪혀 뚝 서지 않는다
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
var hold := HOLD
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
var auto := Autopilot.new() # 자동 항해
var crew: Crew # 노 젓는 사람들 (#64). 있으면 주인공은 고물에서 키를 잡고, 노는 이 사람들이 젓는다
var boost := 3.0 # 실제보다 몇 배 빠르게 나아가는가. 배마다 다르다
var need := NEED
var hull: Array = HULL
var _dipped := [false, false]
var blocked := false # 이번 프레임에 뭍이나 어장의 끝에 밀렸다
var jam := 0.0 # 뱃머리가 막힌 뒤로 물러날 수 있는 남은 시간(초). 없으면 바위 틈에 든 배가 빠져나오지 못한다. 고물이 닿으면 음수가 되어, 그동안은 물러나지 않는다
var _snag := 0.0 # 밀고 있는데도 막혀서 나아가지 못한 시간(초)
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
	auto.setup(self)
	main.interact.add({"id": "boat", "name": "낚싯배", "at": stand, "look": home * Vector3(0, 0.9, 0),
		"acts": [{"id": "sea", "text": "원해로 나가기"}], "run": func(_a): start()})

func busy() -> bool:
	return phase != ""

func labels() -> Array:
	if phase != "go": return ["", ""]
	if fish.busy(): return fish.labels()
	var l := []
	for a in _acts(): l.append({"fish": "줄 내리기", "sail": "돛 올리기", "row": "돛 내리기", "auto": "자동 항해 멈추기"}[a])
	l.append_array(["", ""])
	return l.slice(0, 2) # 집으로 돌아가는 것은 빠른 메뉴에 있다 (sea_menu.gd)

func _acts() -> Array:
	if auto.on: return ["auto"]
	if rig.on(): return ["row"] if rig.phase == "up" and rig.hoist >= rig._full() - 0.02 else []
	var a := []
	if fish.can() and crew == null: a.append("fish")
	if rig.can(): a.append("sail")
	return a

# 원해로 나간다
func start() -> void:
	hold = main.tips.begin("sea")
	phase = "in"
	t = 0.0

# 안내를 다 읽었다: 남은 어두운 시간을 줄인다. 글이 사라질 틈(0.3초)은 남긴다
func hurry() -> void:
	hold = minf(hold, maxf(HOLD, (t - FADE if phase == "out" else t) + 0.3))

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
		"auto": auto.stop()

# 화면이 어두워졌다 밝아지면 선착장에 서 있다
func go_home() -> void:
	if phase != "go": return
	auto.stop()
	hold = main.tips.begin("home")
	phase = "out"
	t = 0.0

# 원해에서 배를 바꾼다 (#64): 어두워졌다 밝아지면 들어온 자리에서 다른 배에 타고 있다
func swap() -> void:
	if phase != "go" or going: return
	auto.stop()
	hold = main.tips.begin("boat" if RaidShip.on() else "ship")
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
# 큰 파도에서의 카메라 (Claude가 정한 결정): 배의 앞뒤 기울기를 조금 나눠 받아 물마루에서는 하늘을, 내리막에서는 물골을 본다.
# 카메라의 자리로 다음 물결이 솟으면 미리 천천히 올라간다. 닿을 때 갑자기 밀려 올라가면 화면이 튄다
static var SLOPE := 0.35 # 물의 기울기가 배를 미는 몫
static var NOD := 0.24
static var CLEAR := 1.7  # 물과 카메라 사이에 두는 틈 (m)
var nod := 0.0  # 고개를 드는 각
var rise := 0.0 # 카메라의 자리만 더 올린 높이 (m). 보는 곳은 그대로여서 배가 화면의 가운데에 남는다
static var BACK := 3.5
var back := 0.0 # 카메라를 더 뒤로 물린 거리 (m). 낚싯배의 카메라는 가까워서, 큰 파도에서는 물러나야 물마루와 수평선이 보인다
var _nod := 0.0
var _rise := 0.0
func _brace(dt: float, wild: float, y: float) -> void:
	var cam: Dictionary = main.cam
	back = lerpf(BACK, Sailing.BACK, rig.eye_k) * wild * (1.0 - fish.w)
	var far: float = float(cam.dist) + back
	var c := cos(cam.pitch) * far
	var need := 0.0
	if wild > 0.0:
		for i in 6:
			var ahead := 0.3 * i
			var q := _eye_p + _eye_v * ahead + Vector2(sin(cam.yaw), cos(cam.yaw)) * c
			need = maxf(need, main.sea.height(q, ahead) + CLEAR - (y + sin(cam.pitch) * far))
	var k := 1.0 - exp(-dt / 0.40) if dt > 0.0 else 1.0
	_rise = lerpf(_rise, need * wild, k)
	rise = lerpf(rise, _rise, k)
	k = 1.0 - exp(-dt / 0.22) if dt > 0.0 else 1.0
	_nod = lerpf(_nod, -NOD * wild * float(main.sea._at.x) * cos(cam.yaw - PI - yaw), k)
	nod = lerpf(nod, _nod, k)
var lift := 0.0 # 카메라가 따라 오르내리는 물의 높이 (m)
var _lift := 0.0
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
	hold = HOLD
	dark = 0.0
	fish.stop()
	auto.drop()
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
			if t >= FADE + hold:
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
				dark = 1.0 - smoothstep(hold, hold + FADE, t)
				if t < hold: stick = AHEAD
				else: going = dark > 0.0
	if phase == "out": stick = AHEAD if t > FADE else {}
	if auto.on and phase == "go" and not going: stick = auto.drive(dt, stick)
	if rig.on(): rig.step(dt, stick)
	if phase == "go": dark = maxf(dark if going else 0.0, rig.dark)
	_steer(dt, {} if fish.busy() else stick)
	var wild: float = main.sea.wx.wild
	if wild > 0.0: # 물마루를 오를 때 느려지고 내려갈 때 미끄러진다
		var push: float = Sea.G * sin(main.sea._at.x) * SLOPE * wild
		if push > 0.0: push *= 1.0 - smoothstep(0.62, 0.86, main.sea.chase(vel)) # 뒤에서 오는 물결만큼 빨라지면 그 앞면에 붙어서 끝없이 코를 박고 간다
		vel += Vector2(sin(yaw), cos(yaw)) * push * dt
	_free(dt, float(stick.get("m", 0.0)) if not fish.busy() else 0.0)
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
		pull = clampf(cos(e) * 1.25, -0.55 if v > 0.25 or jam > 0.0 else 0.0, 1.0) * m
		if jam > 0.0 and absf(e) > 0.6 and v < 1.0: pull = minf(pull, -0.55 * m) # 바위에 닿은 채 다른 쪽으로 가려면 물러나며 돈다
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
	vel += fwd * done.x * PULL_ACC * boost * dt
	turn += (done.y * SPIN * 1.9 - turn * 1.1) * dt
	turn = clampf(turn, -SPIN, SPIN)
	fwd = Vector2(sin(yaw), cos(yaw))
	v = vel.dot(fwd)
	var side := vel - fwd * v
	v = resist(v, DRAG, dt, BRAKE if m <= 0.05 else 0.0)
	vel = fwd * v + side * exp(-SLIDE * dt)
	_move(dt)
	_look_back(dt, m, stick)

# 여럿이 젓는 긴 배 (#64): 주인공은 키로 돌리고, 조이스틱을 민 만큼 사람들이 젓는다. 무거워서 노의 박자를 거의 타지 않는다
const HEAVY := Vector2(0.030, 0.034) # 물의 저항
const HEAVE := 1.45 # 당기는 동안의 가속 (m/s²)
func _command(dt: float, pull: float, veer: float) -> void:
	var astern := pull < -0.05 and jam > 0.0
	oarsmen = 0.45 if astern else maxf(pull, absf(veer) * 0.45)
	var fwd := Vector2(sin(yaw), cos(yaw))
	v = vel.dot(fwd)
	var side := vel - fwd * v
	v += crew.push * HEAVE * boost * dt * (-1.0 if astern else 1.0)
	v = resist(v, HEAVY, dt, BRAKE * 0.6 if oarsmen <= 0.02 else 0.0)
	rig.rudder = lerpf(rig.rudder, -veer, 1.0 - exp(-dt / 0.5))
	turn += (-rig.rudder * (Sailing.TURN * minf(absf(v) / boost, 3.2) + 0.05) - turn) * (1.0 - exp(-dt / 1.0))
	vel = fwd * v + side * exp(-SLIDE * dt)

var oarsmen := 0.0 # 사람들이 젓는 세기 (0~1)

func drag() -> Vector2:
	return HEAVY if crew != null else DRAG

# 물의 저항을 한 프레임만큼 받은 빠르기. 저항은 과장하기 전의 빠르기로 셈하므로, 빨라지고 느려지는 시간은 boost와 상관이 없다
func resist(u: float, d: Vector2, dt: float, more := 0.0) -> float:
	return u - ((d.x + more) * u + d.y * u * absf(u) / boost) * dt

func _look_back(dt: float, m: float, stick: Dictionary) -> void:
	# 화면: 손가락으로 돌리지 않는 동안 천천히 배의 뒤로 돌아온다
	_calm += dt
	if auto.on: # 조이스틱의 값은 자동 항해가 만든 것이라 카메라가 따라가지 않는다. 둘러보느라 돌린 화면은 더 오래 둔다
		stick = AHEAD
		m = 1.0
	if main.cam_look > 0.001: _calm = 0.0
	# 스틱을 아래로 당겨 카메라 쪽으로 올 때에는 돌아가지 않는다. 돌아가면 가려는 쪽도 함께 돌아서 끝없이 맴돈다
	var back := smoothstep(-0.75, 0.6, -float(stick.get("y", 0.0)) / maxf(m, 0.05)) if m > 0.05 else rig.eye_k # 돛을 달면 손을 놓아도 배를 따라 돈다
	var w := clampf(wrapf(yaw + PI + rig.cam_off() - main.cam.yaw, -PI, PI) * 0.55, -0.8, 0.8) * back * maxf(smoothstep(0.1, 0.5, absf(v)), rig.eye_k) * (smoothstep(6.0, 10.0, _calm) if auto.on else smoothstep(1.5, 3.5, _calm))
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
	var push := lerpf(Rowing.PULL * 2.0 / PI, sin(PI * row.phase / Rowing.PULL) if row.phase < Rowing.PULL else 0.0, SURGE)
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

# 좁은 틈에 걸려 1.5초 넘게 나아가지 못하면, 물결이 배를 트인 물로 밀어 준다. 둘레 열여섯 쪽에서 가장 깊은 쪽을 고른다
func _free(dt: float, m: float) -> void:
	_snag = _snag + dt if m > 0.05 and jam != 0.0 and vel.length() < 0.8 else maxf(_snag - dt * 0.5, 0.0)
	if _snag < 1.5: return
	var r := float(hull[0].y)
	var best := INF
	var to := Vector2.ZERO
	for i in 16:
		var d := Vector2.from_angle(TAU * i / 16.0)
		var b := maxf(block(at + d * r * 0.8), maxf(block(at + d * r * 1.7), block(at + d * r * 2.8)))
		if b < best:
			best = b
			to = d
	vel = vel.lerp(to * 1.6, 1.0 - exp(-dt / 0.4))

# 배를 옮긴다. 막히면 막은 것에서 밀려나며 돌고, 그래도 막히면 그 자리에 둔다
func _move(dt: float) -> void:
	var way := vel.length()
	if way > 1.0:
		var far: Vector2 = at + vel / way * (float(hull[0].y) + way * SHY)
		vel *= exp(-dt * 1.1 * smoothstep(-0.2, 0.6, block(far)) * smoothstep(1.0, 3.0, way))
	var p := at + vel * dt
	var y := yaw + turn * dt
	blocked = false
	jam = move_toward(jam, 0.0, dt)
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
		if arm.dot(Vector2(sn, c)) < 0.0: jam = -2.0
		elif jam >= 0.0: jam = 2.5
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
	yard.heel = Vector3(deg_to_rad(-0.45 * mean * Rowing.body(row.phase)), -sway + turn * v / boost * lerpf(0.10, 0.045, rig.eye_k), 0.012)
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
	if dt > 0.0: spray.step(dt, main.sea, tf, vel, v / boost, main.camera.global_position)
	# 당길 때마다 배가 울컥 나아가는 것을 카메라가 다 따라가면 화면이 출렁인다. 카메라는 고른 빠르기로 따라간다
	_eye_v = _eye_v.lerp(vel, 1.0 - exp(-dt / 1.2))
	_eye_p += (_eye_v + (at - _eye_p) * 1.3) * dt
	# 풍랑이 거세면 물을 더 많이 따라간다. 조금만 따라가면 배가 화면의 위아래로 크게 오르내린다. 늦추는 만큼은 물결의 식으로 앞을 내다보아
	# 메운다. 그러면 긴 너울은 배와 함께 오르내리고 짧은 물결만 걸러진다
	var wait := Sea.EYE_T * (1.0 + 0.05 * absf(v))
	var up: float = main.sea.height(_eye_p + _eye_v * wait * 2.0, wait * 2.0) * lerpf(lerpf(Sea.EYE_K, Sea.EYE_ROUGH, main.sea.wx.rough), Sea.EYE_WILD, main.sea.wx.wild)
	# 두 번 늦춘다. 빠르게 달리면 짧은 물결을 1초에 한두 번씩 만나서, 한 번만 늦추면 화면 전체가 잘게 떤다
	var ek := 1.0 - exp(-dt / wait) if dt > 0.0 else 1.0
	_lift = lerpf(_lift, up, ek)
	lift = lerpf(lift, _lift, ek)
	var wild: float = main.sea.wx.wild
	var seat := Basis(Vector3.UP, yaw) * EYE.lerp(Fishing.EYE, smoothstep(0.0, 1.0, fish.w)).lerp(Sailing.EYE, smoothstep(0.0, 1.0, rig.eye_k))
	if wild > 0.0 or rise > 0.001 or back > 0.001 or absf(nod) > 1e-4: _brace(dt, wild, home.origin.y + lift + seat.y)
	eye = Vector3(_eye_p.x, home.origin.y + lift, _eye_p.y) + seat
