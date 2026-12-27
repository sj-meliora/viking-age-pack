class_name Talk
extends RefCounted
# 사람에게 집중하기 (#67, #69). 사용자가 고른 방식 "바"다: "말 걸기"를 누르면 두 사람이 마주 서고 카메라가 어깨 너머로 가며,
# 고른 일에 따라 상대에게 더 다가간다(사용자의 말: "뭘 골랐느냐에 따라 상대방 클로즈업이 더 들어가면 어때?").
# 수치와 방법은 Claude가 정한 결정이다. 무엇을 할 수 있는지는 ACTS에 한 줄씩 적는다. 지금의 둘은 보기이고, 사용자가 정한다(#69).
# 사람은 people.gd가 움직인다. 여기서는 그 사전의 값(서 있을 시간, 바라보기)만 채워서, 하던 일을 멈추고 이쪽을 보게 한다.

# 카메라의 자리. over는 주인공의 등 뒤, 나머지는 상대의 얼굴에서 잰다
#   dist: 얼굴에서 떨어진 거리(m), side: 두 사람을 잇는 선에서 옆으로 벌린 각(도), up: 얼굴보다 높은 정도(m), fov: 화각(도)
#   low: 얼굴에서 이만큼 아래를 화면의 가운데에 둔다(m)
const SHOTS := {
	"over": {"back": 1.15, "side": 0.62, "up": 0.10, "low": 0.16, "fov": 46.0},
	"bust": {"dist": 1.20, "side": 32.0, "up": 0.03, "low": 0.13, "fov": 40.0},
	"face": {"dist": 0.95, "side": 30.0, "up": 0.0, "low": 0.035, "fov": 31.0},
}
# 할 수 있는 일. shot: 고르면 갈 자리, secs: 이만큼 뒤에 어깨 너머로 돌아온다(0이면 돌아가기를 누를 때까지), nod: 상대가 고개를 숙이는 정도(rad)
const ACTS := [
	{"id": "greet", "text": "인사하기", "shot": "bust", "secs": 3.2, "nod": 0.42},
	{"id": "chat", "text": "이야기하기", "shot": "face", "secs": 0.0, "nod": 0.0},
]
const NAME := {"wife": "아내", "lady": "영주의 아내"}
const NEAR := 1.15    # 마주 서는 거리(m). 이보다 가까우면 물러서고, FAR보다 멀면 다가선다
const FAR := 1.35
const EASE := 0.42    # 카메라가 새 자리로 옮겨 가는 시간(초)의 어림. 멈춰 있다가 천천히 떠나 천천히 선다
const BACK := 0.9     # 카메라가 평소의 자리로 돌아가는 시간(초)
const TURN := 1.9     # 상대가 몸을 돌리는 빠르기(rad/s)

var main
var world: World
var hero: Hero
var p = null          # 상대 (People.list의 하나)
var act = null        # 고른 일 (ACTS의 하나)
var t := 0.0
var act_t := 0.0
var armed := false    # 조이스틱을 한 번 놓은 뒤부터 "밀면 그만둔다"를 듣는다
var side := 1.0       # 카메라가 서는 쪽: 1이면 주인공의 오른쪽
var from := {}
var align_s := 0.4
var turning := false  # 상대가 몸을 돌리는 중
var home_yaw := 0.0   # 끝난 뒤에 돌아갈 평소 카메라의 방향
var orbit := Vector2.ZERO # 손가락으로 조금 돌려 본 각도

# 카메라: 자리, 보는 점, 화각과 그 빠르기
var cam_on := false
var pos := Vector3.ZERO
var pos_v := Vector3.ZERO
var eye := Vector3.ZERO
var eye_v := Vector3.ZERO
var fov := 48.0
var fov_v := 0.0
var face := Vector3.ZERO # 상대의 얼굴. 숨 쉬며 흔들리는 것을 고르게 한 값
var out_t := -1.0        # 0부터: 평소의 자리로 돌아가는 중
var off := []            # 돌아가기 시작할 때 평소의 자리에서 벗어난 만큼 [자리, 보는 점, 화각]

func setup(m) -> void:
	main = m
	world = m.world
	hero = m.hero
	for q in world.people.list:
		main.interact.add({"id": q.who, "name": NAME.get(q.who, ""), "follow": q, "r": People.RADIUS,
			"acts": [{"id": "talk", "text": "말 걸기"}], "run": func(_a): start(q)})

func busy() -> bool:
	return p != null

func title() -> String:
	return NAME.get(p.who, "") if p != null else ""

func labels() -> Array:
	if p == null or t < align_s: return ["", ""]
	if act != null: return ["돌아가기", ""] if act.secs <= 0.0 else ["", ""]
	return [ACTS[0].text, ACTS[1].text]

func press(i: int) -> void:
	if p == null or labels()[i] == "": return
	act = null if act != null else ACTS[i]
	act_t = 0.0
	orbit = Vector2.ZERO

func start(q: Dictionary) -> void:
	if p != null: return
	p = q
	act = null
	t = 0.0
	armed = false
	orbit = Vector2.ZERO
	var h := Vector2(hero.position.x, hero.position.z)
	var d: Vector2 = q.pos - h
	var u := d.normalized() if d.length() > 0.05 else Vector2(sin(hero.yaw), cos(hero.yaw))
	var stand: Vector2 = q.pos - u * clampf(d.length(), NEAR, FAR)
	if stand.distance_to(h) > 0.02 and not (world.can_be(stand) and main.interact.open_way(h, stand)): stand = h
	from = {"pos": hero.position, "yaw": hero.yaw, "to": stand, "face": atan2(u.x, u.y)}
	align_s = clampf(maxf(absf(wrapf(from.face - hero.yaw, -PI, PI)) / 3.2, stand.distance_to(h) / 0.75), 0.3, 1.1)
	if q.state == "walk": _halt()
	turning = absf(_off_yaw()) > 0.6
	if turning: (q.ap as AnimationPlayer).play("walk", 0.25)
	# 카메라가 지금 있는 쪽의 어깨를 고른다. 두 사람을 잇는 선을 넘어가지 않아서 좌우가 뒤집히지 않는다
	var c: Vector3 = main.camera.position
	var right := Vector2(-u.y, u.x)
	side = 1.0 if (Vector2(c.x, c.z) - h).dot(right) >= 0.0 else -1.0
	home_yaw = _open_yaw(stand)
	if not cam_on:
		pos = c
		eye = c - main.camera.global_basis.z * 3.0
		fov = main.camera.fov
	pos_v = Vector3.ZERO
	eye_v = Vector3.ZERO
	fov_v = 0.0
	face = _face()
	cam_on = true
	out_t = -1.0

# 주인공의 등 뒤에서 카메라가 물러날 자리가 있는 방향. 집을 등지고 서면 바로 뒤는 벽이라서, 같은 쪽으로 더 돌아 트인 곳을 찾는다
func _open_yaw(stand: Vector2) -> float:
	var o := Vector3(stand.x, hero.position.y + 1.1, stand.y)
	var best := -1.0
	var out := 0.0
	for a in [0.32, 0.6, 0.9, 1.2, 1.5, -0.32, -0.6, -0.9, -1.2, 1.9, -1.6]:
		var y: float = float(from.face) + PI + side * a
		var clear := world.camera_clear(o, o + Vector3(sin(y) * cos(0.14), sin(0.14), cos(y) * cos(0.14)) * float(main.cam.dist))
		if clear > best + 0.03:
			best = clear
			out = y
		if clear > 0.97: break
	return out

func leave() -> void:
	if p == null: return
	if turning: _settle()
	p.held = 0.0
	p.wait = 0.0
	p.left = maxf(p.left, 1.5) # 헤어지자마자 돌아서지 않는다
	p = null
	act = null
	out_t = 0.0
	off = []

# 시험이 주인공을 옮길 때 바로 그만둔다
func cancel() -> void:
	leave()
	cam_on = false
	main.camera.fov = 48.0

func _off_yaw() -> float:
	var d := Vector2(from.to) - (p.pos as Vector2)
	return angle_difference(p.yaw, atan2(d.x, d.y))

# 걷던 사람을 세운다. 가던 길은 그대로 두어서, 끝나면 people.gd가 이어서 걷게 한다
func _halt() -> void:
	(p.ap as AnimationPlayer).speed_scale = 1.0
	world.people._stand(p, 2.0)

func _settle() -> void:
	turning = false
	(p.ap as AnimationPlayer).speed_scale = 1.0
	(p.ap as AnimationPlayer).play("idle", 0.35)

func _face() -> Vector3:
	return (p.sk as Skeleton3D).global_transform * (p.sk as Skeleton3D).get_bone_global_pose(p.head).origin + Vector3(0, 0.07, 0)

# 한 프레임. 주인공을 움직였으면 참을 돌려준다
func step(dt: float, stick: Dictionary) -> bool:
	if p == null: return false
	var pushed: bool = stick.m > PlayerInput.DEAD
	if not pushed: armed = true
	elif armed:
		leave()
		return false
	t += dt
	var k := clampf(t / align_s, 0.0, 1.0)
	var e := k * k * (3.0 - 2.0 * k)
	var at := Vector2(from.pos.x, from.pos.z).lerp(from.to, e)
	var dy := wrapf(from.face - from.yaw, -PI, PI)
	var steps := clampf(maxf(absf(dy) / 1.2, Vector2(from.pos.x, from.pos.z).distance_to(from.to) / 0.5), 0.0, 1.0) * 0.55
	hero.glide(Vector3(at.x, hero.position.y, at.y), from.yaw + dy * e, steps * sin(k * PI) if k < 1.0 else 0.0, dt)
	# 상대: 서서 이쪽을 본다. 밤이 되어 집으로 가려 해도 말이 끝날 때까지 기다린다
	if p.state == "walk": _halt()
	p.left = maxf(p.left, 1.0)
	p.wait = 0.0
	if turning:
		var a := _off_yaw()
		p.yaw = wrapf(p.yaw + clampf(a * 4.0, -TURN, TURN) * dt, -PI, PI)
		(p.ap as AnimationPlayer).speed_scale = 0.8
		world.people._place(p)
		if absf(a) < 0.12: _settle()
	if act != null:
		act_t += dt
		if act.nod > 0.0: p.nod -= act.nod * sin(PI * clampf((act_t - 0.55) / 1.0, 0.0, 1.0)) * dt * 4.0 # 카메라가 다가간 뒤에 고개를 숙인다
		if act.secs > 0.0 and act_t > act.secs: act = null
	# 이쪽을 본다. 쉬지 않고 쳐다보면 섬뜩하므로(#44) 눈을 돌리는 것은 그대로 두고, 그 시간만 줄인다
	if p.met or t > 0.4:
		if not p.met: p.meet = minf(p.meet, 0.8)
	else:
		p.met = false
		p.meet = 0.0
	return true

# 고른 자리의 카메라 [자리, 보는 점, 화각]
func _shot() -> Array:
	var s: Dictionary = SHOTS[act.shot if act != null else "over"]
	var h := Vector2(from.to)
	var u: Vector2 = ((p.pos as Vector2) - h).normalized()
	var right := Vector2(-u.y, u.x) * side
	var c: Vector3
	if s.has("back"):
		var q: Vector2 = h - u * float(s.back) + right * float(s.side)
		c = Vector3(q.x, maxf(face.y, hero.position.y + 1.62) + float(s.up), q.y)
	else:
		var b := deg_to_rad(float(s.side))
		var q: Vector2 = Vector2(face.x, face.z) + (-u * cos(b) + right * sin(b)) * float(s.dist)
		c = Vector3(q.x, face.y + float(s.up), q.y)
	var look := face - Vector3(0, float(s.low), 0)
	if s.has("back"): look += Vector3(right.x, 0, right.y) * 0.12
	# 손가락으로 끌면 보는 점을 축으로 조금 돌아 본다
	var arm := (c - look).rotated(Vector3.UP, orbit.x)
	arm = arm.rotated(arm.cross(Vector3.UP).normalized(), orbit.y)
	c = look + arm * world.camera_clear(look, look + arm)
	c.y = maxf(c.y, main._cam_floor(c))
	return [c, look, float(s.fov)]

# 멈춰 있다가 떠나 멈추며 닿는 움직임(임계 감쇠). [새 값, 새 빠르기]
static func _glide(x, v, to, dt: float) -> Array:
	var w := 2.0 / EASE
	var e := exp(-w * dt)
	var d = x - to
	var n = (v + d * w) * dt
	return [to + (d + n) * e, (v - n * w) * e]

# 평소의 카메라를 놓은 뒤에 부른다. 집중하는 동안과 돌아가는 동안에는 카메라를 이쪽에서 정한다
func aim(dt: float, look: Dictionary) -> void:
	if not cam_on: return
	var cam: Camera3D = main.camera
	var base := [cam.position, cam.position - cam.global_basis.z * 3.0, 48.0]
	if p != null:
		orbit = Vector2(clampf(orbit.x - look.x * 0.004, -0.35, 0.35), clampf(orbit.y + look.y * 0.003, -0.12, 0.2))
		face = face.lerp(_face(), 1.0 - exp(-dt * 3.0))
		var s := _shot()
		var a := _glide(pos, pos_v, s[0], dt)
		pos = a[0]
		pos_v = a[1]
		a = _glide(eye, eye_v, s[1], dt)
		eye = a[0]
		eye_v = a[1]
		a = _glide(fov, fov_v, s[2], dt)
		fov = a[0]
		fov_v = a[1]
		# 평소의 카메라도 같은 쪽 뒤에 두어, 끝났을 때 조금만 물러나면 되게 한다
		main.cam.yaw += angle_difference(main.cam.yaw, home_yaw) * (1.0 - exp(-dt * 3.0))
		main.cam.pitch = lerpf(main.cam.pitch, 0.14, 1.0 - exp(-dt * 3.0))
	else:
		if off.is_empty(): off = [pos - base[0], eye - base[1], fov - 48.0]
		out_t += dt
		var k := smoothstep(0.0, 1.0, out_t / BACK)
		pos = base[0] + off[0] * (1.0 - k)
		eye = base[1] + off[1] * (1.0 - k)
		fov = 48.0 + off[2] * (1.0 - k)
		pos.y = maxf(pos.y, main._cam_floor(pos))
		if out_t >= BACK: cam_on = false
	cam.fov = fov if cam_on else 48.0
	cam.look_at_from_position(pos, eye)
