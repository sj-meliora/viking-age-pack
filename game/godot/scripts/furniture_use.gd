class_name FurnitureUse
extends RefCounted
# 가구를 쓰기 (#47, Claude가 정한 결정): 긴 의자에 앉고, 침대에 눕고, 전리품을 가까이 본다.
# - 가구 가까이 가면 화면에 버튼이 하나 뜬다. 누르면 주인공이 그 자리로 걸어가 돌아서고(go, align), 동작을 튼다(in).
#   그 뒤에는 앉거나 누운 채로 숨 쉬는 동작을 되풀이하고(stay), 버튼을 누르거나 조이스틱을 밀면 일어난다(out).
# - 동작은 pipeline/humanoid/furniture_motion.py가 만든다. 원점은 서 있을 때의 두 발 사이이고, 가구는 등 뒤에 있다.
#   주인공의 자리(position)는 동작을 하는 동안 원점에 머물고, 몸은 뼈로만 움직인다. 그래서 디딘 발이 미끄러지지 않는다.
# - 침대에 오를 때에는 신을 벗어 침대 옆에 두고, 일어날 때 그 신을 다시 신는다 (사용자의 결정: 누울 때만 맨발).
# - 침대에서 자면 화면이 어두워졌다가 아침이 되고, 주인공이 일어난다.

const REACH := 1.7      # 설 자리까지 이만큼 안에 있어야 버튼이 뜬다(m)
const GO_STOP := 0.34   # 설 자리까지 이만큼 남으면 걷기를 멈추고, 남은 거리는 돌아서면서 마저 옮긴다
const GO_MAX := 5.0     # 이보다 오래 걸리면 그만둔다(초)
const CAM_S := 1.5      # 카메라가 가구를 쓰는 자리로 옮겨 가는 시간(초)
const FADE := 1.8       # 화면이 어두워지는 시간(초)
const DARK := 1.2       # 어두운 채로 있는 시간. 이동안 시각을 아침으로 바꾸고 실내의 빛을 다시 굽는다
const WAKE := 1.6       # 밝아진 뒤 일어나기까지의 시간

const TEXT := {"sit": "앉기", "lie": "눕기", "look": "보기"}
const STATE_TEXT := {"sit": "앉아 있기", "lie": "누워 있기", "look": "전리품 보기"}

var main
var world: World
var hero: Hero
var info := {}          # furniture-motion.json: 앉는 자리와 침대가 원점에서 떨어진 거리, 동작의 길이
var spots: Array = []   # {kind, slot, stand: Vector2, yaw, focus: Vector3}
var near = null         # 지금 쓸 수 있는 자리
var spot = null         # 쓰고 있는 자리
var phase := ""         # go, align, in, stay, out
var t := 0.0
var armed := false      # 조이스틱을 한 번 놓은 뒤부터 "밀면 일어난다"를 듣는다
var from := {}
var align_s := 0.4
var sleep_t := -1.0     # 0부터: 어두워지기, 아침으로 바꾸기, 밝아지기, 일어나기
var sleep_done := false
var dark := 0.0         # 화면을 덮는 검정의 짙기(0~1)
var cam_u := 0.0
var cam_k := 0.0        # 카메라가 가구를 쓰는 자리로 옮겨 간 정도(0~1)
var cam_turn := 0.0     # 카메라를 정해 둔 방향으로 돌리는 남은 시간(초)

func setup(m) -> void:
	main = m
	world = m.world
	hero = m.hero
	var p := "res://data/furniture-motion.json"
	if not FileAccess.file_exists(p) or not hero.load_use("res://assets/hero/hero-use.glb"): return
	info = JSON.parse_string(FileAccess.get_file_as_string(p))
	for slot in world.furniture:
		var f: Dictionary = world.furniture[slot]
		var tf: Transform3D = f.node.global_transform
		var a: Dictionary = world.furniture_info[f.asset]
		if a.has("seats") and slot != "bench-wall": # 식탁 뒤의 긴 의자는 식탁과 4 cm밖에 떨어지지 않아서 다리가 들어가지 않는다 (#48)
			for s in a.seats:
				_seat(slot, tf * Vector3(s[0], 0, s[2]), tf.basis.get_euler().y + (PI if f.asset == "bench" else 0.0))
		elif a.has("sleep") and f.asset == "bed-double":
			var yaw := tf.basis.get_euler().y
			var c: Array = info.bed.center
			var st := tf.origin - Basis(Vector3.UP, yaw) * Vector3(c[0], 0, -c[1])
			var lie := Vector3(st.x, 0, st.z) + Basis(Vector3.UP, yaw) * Vector3(info.bed.lie[0], 0, -info.bed.lie[1])
			spots.append({"kind": "lie", "slot": slot, "stand": Vector2(st.x, st.z), "yaw": yaw, "focus": Vector3(lie.x, world.house_pos.y + 0.75, lie.z)})
		elif f.asset == "loot-rack":
			# 거치대의 앞에서 옆으로 비켜 선다: 카메라가 주인공의 어깨 옆으로 지나가 검과 방패를 본다
			var side := tf * Vector3(-0.95, 0, 1.05)
			var c3 := tf * Vector3(0, 0, 0)
			spots.append({"kind": "look", "slot": slot, "stand": Vector2(side.x, side.z), "yaw": atan2(c3.x - side.x, c3.z - side.z),
				"focus": tf * Vector3(-0.06, 1.42, 0.42), "cam_yaw": atan2(tf.basis.z.x, tf.basis.z.z), "dist": 1.45, "pitch": 0.02})

# 바깥의 앉는 자리도 넣을 수 있다: c는 앉는 자리의 가운데(세계), yaw는 앉아서 보는 방향
func _seat(slot: String, c: Vector3, yaw: float) -> void:
	var d: Array = info.seat.center
	var st := c - Basis(Vector3.UP, yaw) * Vector3(d[0], 0, -d[1])
	spots.append({"kind": "sit", "slot": slot, "stand": Vector2(st.x, st.z), "yaw": yaw, "focus": Vector3(c.x, c.y + 0.92, c.z)})

func busy() -> bool:
	return phase != ""

func sleeping() -> bool:
	return sleep_t >= 0.0

# 설 자리까지 곧게 걸어갈 수 있는가
func _open(a: Vector2, b: Vector2) -> bool:
	var n := int(a.distance_to(b) / 0.1) + 1
	for i in range(1, n + 1):
		var q := a.lerp(b, float(i) / n)
		for o in world.obstacles + world.near_walk(q):
			if o.has("person") or o.has("animal"): continue
			var nr := world._nearest(o, q)
			if nr[2] or (nr[0] as Vector2).distance_to(q) < nr[1] + Hero.BODY_RADIUS * 0.55: return false # 모서리를 스치는 만큼은 걸으면서 비켜 간다
	return true

func _find() -> void:
	near = null
	var h := Vector2(hero.position.x, hero.position.z)
	var best := REACH
	for s in spots:
		var d: float = h.distance_to(s.stand)
		if d < best and _open(h, s.stand):
			best = d
			near = s

# 버튼을 눌렀을 때
func press() -> void:
	if phase == "":
		if near != null: start(near)
	elif phase == "stay" and not sleeping(): leave()

func start(s: Dictionary) -> void:
	spot = s
	phase = "go"
	t = 0.0
	armed = false
	sleep_t = -1.0

func leave() -> void:
	if phase != "stay": return
	t = 0.0
	cam_turn = 0.0
	if spot.kind == "look":
		_end()
		return
	phase = "out"
	hero.play_use("sit_up" if spot.kind == "sit" else "bed_up", 0.22)

func press_sleep() -> void:
	if phase == "stay" and spot.kind == "lie" and not sleeping():
		sleep_t = 0.0
		sleep_done = false

# 시험이나 다른 버튼이 주인공을 옮길 때 바로 그만둔다
func cancel() -> void:
	if phase == "": return
	hero.stop_use(true)
	_end()

func _end() -> void:
	phase = ""
	spot = null
	near = null
	sleep_t = -1.0
	dark = 0.0
	hero.drive = null

# 한 프레임. 주인공을 움직였으면 참을 돌려준다 (main.gd는 거짓일 때만 hero.step을 부른다)
func step(dt: float, stick: Dictionary) -> bool:
	if spots.is_empty(): return false
	var pushed: bool = stick.m > PlayerInput.DEAD
	if not pushed: armed = true
	cam_u = move_toward(cam_u, 1.0 if phase in ["in", "stay"] else 0.0, dt / CAM_S)
	cam_k = smoothstep(0.0, 1.0, cam_u)
	cam_turn = maxf(cam_turn - dt, 0.0)
	if phase == "":
		_find()
		hero.blend_use(dt)
		return false
	t += dt
	match phase:
		"go":
			var to: Vector2 = spot.stand - Vector2(hero.position.x, hero.position.z)
			if (pushed and armed) or t > GO_MAX:
				_end()
				return false
			if to.length() > GO_STOP:
				hero.drive = to
				return false # hero.step이 그 방향으로 걷는다
			hero.drive = null
			phase = "align"
			t = 0.0
			from = {"pos": hero.position, "yaw": hero.yaw, "speed": hero.speed}
			var turn := absf(wrapf(spot.yaw - hero.yaw, -PI, PI))
			align_s = clampf(maxf(turn / 3.2, to.length() / 0.75), 0.3, 1.1)
			hero.glide(from.pos, from.yaw, 0.0, dt)
		"align":
			var k := clampf(t / align_s, 0.0, 1.0)
			var e := k * k * (3.0 - 2.0 * k)
			# 걷던 빠르기를 이어받아 천천히 선다
			var at := Vector2(from.pos.x, from.pos.z).lerp(spot.stand, 1.0 - (1.0 - k) * (1.0 - k) if from.speed > 0.5 else e)
			var yaw: float = from.yaw + wrapf(spot.yaw - from.yaw, -PI, PI) * e
			var steps := minf(1.0, absf(wrapf(spot.yaw - from.yaw, -PI, PI)) / 1.2) * 0.55 # 많이 돌아설수록 제자리걸음을 크게 한다
			hero.glide(Vector3(at.x, from.pos.y, at.y), yaw, steps * sin(k * PI) if k < 1.0 else 0.0, dt)
			if k >= 1.0:
				t = 0.0
				if spot.kind == "look":
					phase = "stay"
					cam_turn = 1.6
				else:
					phase = "in"
					hero.play_use("sit_down" if spot.kind == "sit" else "bed_down", 0.18)
		"in":
			hero.hold_use(dt)
			if spot.kind == "lie" and t > float(info.bed.sit_s) + 0.10: hero.set_barefoot(true)
			if t >= float(info.clips["sit_down" if spot.kind == "sit" else "bed_down"]):
				phase = "stay"
				t = 0.0
				hero.play_use("sit" if spot.kind == "sit" else "lie", 0.0)
		"stay":
			hero.hold_use(dt)
			if sleeping(): _sleep(dt)
			elif pushed and armed: leave()
		"out":
			hero.hold_use(dt)
			if spot.kind == "lie" and t > float(info.bed.wake_s): hero.set_barefoot(false)
			if t >= float(info.clips["sit_up" if spot.kind == "sit" else "bed_up"]):
				hero.stop_use(false)
				_end()
	return true

func _sleep(dt: float) -> void:
	sleep_t += dt
	if sleep_t < FADE:
		dark = smoothstep(0.0, FADE, sleep_t)
		return
	dark = 1.0
	if not sleep_done:
		sleep_done = true
		_to_morning()
	var u := sleep_t - FADE - DARK
	if u > 0.0: dark = 1.0 - smoothstep(0.0, FADE, u)
	if u > FADE + WAKE:
		sleep_t = -1.0
		dark = 0.0
		leave()

# 아침으로 바꾼다. "흐름"이면 시계만 아침으로 옮기고 계속 흐르게 둔다
func _to_morning() -> void:
	var flow := world.time_name == "flow" and world._flow_to == ""
	world.set_time("morning")
	if flow:
		world.set_time("flow")
	else:
		main.time_pick = "morning"
		main._time_label()

# 버튼에 적을 글: [첫 버튼, 둘째 버튼]. 빈 글이면 숨긴다
func labels() -> Array:
	if sleeping(): return ["", ""]
	if phase == "" and near != null: return [TEXT[near.kind], ""]
	if phase == "stay":
		if spot.kind == "look": return ["돌아가기", ""]
		return ["일어나기", "아침까지 자기" if spot.kind == "lie" else ""]
	return ["", ""]

func state_text() -> String:
	return STATE_TEXT[spot.kind] if spot != null and phase in ["in", "stay", "out"] else ""
