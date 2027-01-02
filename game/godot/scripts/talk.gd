class_name Talk
extends RefCounted
# 사람에게 집중하기 (#67, #69). 사용자가 고른 방식 "바"다: "말 걸기"를 누르면 두 사람이 마주 서고 카메라가 어깨 너머로 가며,
# 고른 일에 따라 상대에게 더 다가간다(사용자의 말: "뭘 골랐느냐에 따라 상대방 클로즈업이 더 들어가면 어때?").
# 수치와 방법은 Claude가 정한 결정이다. 무엇을 할 수 있는지는 ACTS에 한 줄씩 적는다. 지금의 둘은 보기이고, 사용자가 정한다(#69).
# 주고받는 말은 talk_lines.gd가 표(data/talk.json)에서 골라 넘기고, 자막은 subtitle.gd가 보인다 (#84).
# 사람은 people.gd가 움직인다. 여기서는 그 사전의 값(서 있을 시간, 바라보기)만 채워서, 하던 일을 멈추고 이쪽을 보게 한다.

# 카메라의 자리. over는 주인공의 등 뒤, 나머지는 상대의 얼굴에서 잰다
#   dist: 얼굴에서 떨어진 거리(m), side: 두 사람을 잇는 선에서 옆으로 벌린 각(도), up: 얼굴보다 높은 정도(m), fov: 화각(도)
#   low: 얼굴에서 이만큼 아래를 화면의 가운데에 둔다(m)
const SHOTS := {
	"over": {"back": 1.15, "side": 0.62, "up": 0.10, "low": 0.16, "fov": 46.0},
	"bust": {"dist": 1.20, "side": 32.0, "up": 0.03, "low": 0.13, "fov": 40.0},
	"face": {"dist": 1.10, "side": 18.0, "up": 0.0, "low": 0.035, "fov": 31.0, "aside": 0.05, "roam": true},
}
# 이야기하는 동안의 카메라 워킹(roam): 처음 9초 동안 천천히 다가가고, 그 뒤로도 얼굴을 축으로 느리게 돌며 조금씩 멀어졌다 다가온다.
# 주기를 서로 다르게 두어서 되풀이가 눈에 띄지 않는다
const PUSH := 0.24     # 다가가는 거리(m)
const PUSH_S := 9.0
const ARC := 15.0      # 옆으로 도는 폭(도)
const ARC_S := 24.0
const HERO_GAP := 0.36 # 카메라가 주인공의 몸의 가운데에 이보다 가까워지지 않는다(m)
# 할 수 있는 일. shot: 고르면 갈 자리, secs: 이만큼 지나고 말도 끝나면 어깨 너머로 돌아온다(0이면 돌아가기를 누를 때까지), nod: 상대가 고개를 숙이는 정도(rad)
const ACTS := [
	{"id": "greet", "text": "인사하기", "shot": "bust", "secs": 3.2, "nod": 0.30},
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
var lines: TalkLines
var voice: Voice
var sub: Subtitle      # 처음 말을 걸 때 만든다
var push_t := 0.0      # 조이스틱을 민 시간. 화면을 눌러 넘기는 짧은 손짓을 민 것으로 보지 않는다
const PUSH_HOLD := 0.1
var armed := false    # 조이스틱을 한 번 놓은 뒤부터 "밀면 그만둔다"를 듣는다
var side := 1.0       # 카메라가 서는 쪽: 1이면 주인공의 오른쪽
var from := {}
var align_s := 0.4
var turning := false  # 상대가 몸을 돌리는 중
var home_yaw := 0.0   # 끝난 뒤에 돌아갈 평소 카메라의 방향
var orbit := Vector2.ZERO # 손가락으로 돌려 본 각도. 옆으로는 끝없이 돈다
var zoom := 1.0           # 두 손가락으로 당기고 민 비율
var roam := 0.0           # 카메라 워킹의 시계(초). 손가락으로 돌리는 동안에는 멈춘다
var roam_k := 1.0
# 상대의 주목
var head := Vector2.ZERO   # 고개에 더하는 각도 (옆, 위아래)
var lens := 0.0            # 주인공의 눈(0)과 카메라(1) 사이의 어디를 보는지
var flick := Vector2.ZERO  # 눈과 입 사이를 옮겨 다니는 작은 눈짓
var flick_t := 0.0
var hum_t := 0.0           # 다음에 고개를 끄덕일 때까지의 시간
var hum := 0.0             # 끄덕이는 크기
var line := {}             # 지금 들리는 줄
var beat := 9.0            # 상대가 말을 시작한 뒤 지난 시간
const HEAR := 0.35         # 주인공의 말이 끝나기 이만큼 앞에서 상대가 끄덕이기 시작한다(초)

# 카메라: 자리, 보는 점, 화각과 그 빠르기
var cam_on := false
var gap := HERO_GAP    # 지금 지키는 간격. 등 뒤가 막혀 주인공에게 붙어 있던 카메라가 첫 장면에 튀지 않게, 있던 간격에서 HERO_GAP까지 천천히 벌린다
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
	lines = TalkLines.new()
	voice = Voice.new()
	main.add_child(voice)
	voice.setup(main)
	lines.voice = voice
	for q in world.people.list:
		main.interact.add({"id": q.who, "name": NAME.get(q.who, ""), "follow": q, "r": People.RADIUS,
			"acts": [{"id": "talk", "text": "말 걸기"}], "run": func(_a): start(q)})

func busy() -> bool:
	return p != null

func title() -> String:
	return NAME.get(p.who, "") if p != null and act == null else "" # 이야기 중에는 자막에 이름이 있다

# 지금이 언제이고 어디인지. 대사의 조건(when)과 견준다
func now() -> Dictionary:
	var s := world.time_name
	if s == "flow":
		s = "night" if world.day_k < People.NIGHT else ("morning" if world.clock < 10.0 else ("noon" if world.clock < 14.0 else ("late" if world.clock < 18.0 else "evening")))
	return {"time": s, "season": world.season, "in": p.inside}

func labels() -> Array:
	if p == null or t < align_s: return ["", ""]
	if act == null: return [ACTS[0].text, ACTS[1].text]
	if lines.waiting():
		var a := lines.answers()
		return [a[0].text if a.size() > 0 else "", a[1].text if a.size() > 1 else ""]
	if act.secs > 0.0: return ["", ""]
	return ["돌아가기", "" if lines.on or lines.talk.is_empty() else "더 이야기하기"]

func press(i: int) -> void:
	if p == null or labels()[i] == "": return
	if act != null and lines.waiting():
		lines.answer(i)
		return
	if act != null and i == 1: # 더 이야기하기: 카메라는 하던 대로 둔다
		lines.begin(p.who, act.id, now())
		return
	lines.cut()
	act = null if act != null else ACTS[i]
	if act != null: lines.begin(p.who, act.id, now())
	act_t = 0.0
	roam = 0.0
	orbit = Vector2.ZERO
	zoom = 1.0

func _show(dt: float) -> void:
	if sub == null:
		if p == null: return
		sub = Subtitle.new()
		main.ui_root.add_child(sub)
		main.ui_root.move_child(sub, main.act_ui.get_index()) # 버튼의 아래에 그린다
		sub.setup(main.input, main.act_ui)
		sub.tapped.connect(func(): if p != null: lines.skip())
	var l := lines.line() if p != null else {}
	voice.follow(l, p != null and lines.on)
	if not l.is_empty(): l = {"name": "나" if l.by == "hero" else NAME.get(l.by, ""), "text": l.text, "hero": l.by == "hero"}
	sub.update(dt, l, p != null and lines.on)

func start(q: Dictionary) -> void:
	if p != null: return
	p = q
	act = null
	push_t = 0.0
	t = 0.0
	armed = false
	orbit = Vector2.ZERO
	zoom = 1.0
	head = Vector2(q.gaze, q.nod)
	lens = 0.0
	hum_t = 4.0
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
		gap = minf(HERO_GAP, (Vector2(c.x, c.z) - h).length())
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
	lines.cut()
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

func hero_face() -> Vector3:
	var sk: Skeleton3D = hero.rig.sk
	return sk.global_transform * sk.get_bone_global_pose(sk.find_bone("head")).origin + Vector3(0, 0.07, 0)

# 한 프레임. 주인공을 움직였으면 참을 돌려준다
func step(dt: float, stick: Dictionary) -> bool:
	if p != null: _follow_line(dt)
	else: lines.clock += dt
	_show(dt)
	if p == null: return false
	push_t = push_t + dt if stick.m > PlayerInput.DEAD else 0.0
	if push_t <= 0.0: armed = true
	elif armed and push_t > PUSH_HOLD:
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
	# 걷던 사람은 말을 건 뒤에도 반걸음쯤 나아가며 멈춘다. 그동안 방향이 어긋나면 그때부터 돌아선다
	if not turning and absf(_off_yaw()) > 0.6:
		turning = true
		(p.ap as AnimationPlayer).play("walk", 0.25)
	if turning:
		var a := _off_yaw()
		p.yaw = wrapf(p.yaw + clampf(a * 4.0, -TURN, TURN) * dt, -PI, PI)
		(p.ap as AnimationPlayer).speed_scale = 0.8
		world.people._place(p)
		if absf(a) < 0.12: _settle()
	if act != null:
		act_t += dt
		if act.secs > 0.0 and act_t > act.secs and not lines.on: act = null
	_attend(dt)
	return true

# 대사에 맞춘 몸짓과 카메라의 때 (#85). 주인공의 말이 끝날 무렵 상대가 끄덕이고, 상대는 말을 시작하며 고개를 조금 움직인다.
# 인사할 때 주인공이 말하는 동안에는 어깨 너머에 있다가, 상대가 대답할 때 다가가고 상대가 고개를 숙인다
func _follow_line(dt: float) -> void:
	lines.step(dt)
	beat += dt
	var l := lines.line()
	if act != null and l.get("by", "") == "hero":
		if act.secs > 0.0: act_t = 0.0
		var left := lines.secs(l) - lines.t
		if act.secs <= 0.0 and hum_t > 0.0 and left < HEAR:
			hum_t = 0.0
			hum = randf_range(0.09, 0.13)
	if l != line:
		line = l
		if not l.is_empty() and l.by != "hero": beat = 0.0
	if act != null and lines.on and hum_t > 0.0: hum_t = maxf(hum_t, 1.0) # 말이 오가는 동안에는 아무 때나 끄덕이지 않는다

func _hero_says() -> bool:
	return act != null and lines.on and lines.lines[lines.i].by == "hero"

# 상대가 이쪽에 주목한다. 처음 판은 눈을 자주 돌리게 두었는데, 사용자가 이야기 중에 시선이 다른 데로 간다고 했다.
# people.gd는 서 있는 동작에 고개를 더 돌리기만 하므로, 동작이 고개를 돌린 만큼 시선이 빗나간다. 그래서 지난 프레임의 고개를 재서
# 그만큼 되돌리고, 남는 것은 눈동자가 메운다. 굳은 얼굴로 쏘아보지 않도록(#44) 눈과 입 사이의 작은 눈짓과 끄덕임을 넣는다.
# 카메라가 두 사람 사이로 들어오면 주인공과 카메라의 사이를 봐서, 화면을 보는 사람과 눈이 맞는다
func _attend(dt: float) -> void:
	var sk: Skeleton3D = p.sk
	var f := ((sk.global_transform.basis * sk.get_bone_global_pose(p.head).basis).orthonormalized() * sk.get_bone_global_rest(p.head).basis.orthonormalized().inverse()) * Vector3.BACK
	var sway := Vector2(angle_difference(p.yaw, atan2(f.x, f.z)) - p.gaze, asin(clampf(f.y, -1.0, 1.0)) - p.nod) # 동작이 돌린 고개
	var e := _face()
	var him := hero_face() - e
	var cam: Vector3 = main.camera.position - e
	var near := 0.0
	if act != null: near = 0.7 * (1.0 - smoothstep(0.45, 0.95, him.angle_to(cam)))
	lens = lerpf(lens, near, 1.0 - exp(-dt * 2.5))
	var d := him.normalized().slerp(cam.normalized(), lens) if him.angle_to(cam) < 3.0 else him.normalized()
	var to := Vector2(angle_difference(p.yaw, atan2(d.x, d.z)), asin(clampf(d.y, -1.0, 1.0)))
	flick_t -= dt
	if flick_t <= 0.0:
		flick_t = randf_range(0.5, 1.6)
		flick = [Vector2(0.017, 0.0), Vector2(-0.017, 0.0), Vector2(0.0, -0.03)][randi() % 3]
	# 듣는 동안 가끔 고개를 작게 끄덕인다. 인사할 때는 카메라가 다가간 뒤에 깊이 숙인다
	hum_t -= dt
	if hum_t < -0.8:
		hum_t = randf_range(3.0, 6.5)
		hum = randf_range(0.06, 0.11)
	var bow := hum * sin(PI * clampf(-hum_t / 0.8, 0.0, 1.0)) if act != null and act.nod <= 0.0 else 0.0
	if act != null and act.nod > 0.0: bow = act.nod * sin(PI * clampf((act_t - 0.55) / 1.1, 0.0, 1.0))
	if act != null and act.nod <= 0.0 and beat < 1.0: bow -= 0.035 * sin(TAU * beat) * (1.0 - beat) # 말을 꺼내며 고개를 살짝 들었다 내린다
	var want := to * 0.9 - sway * 0.85
	head = head.lerp(Vector2(clampf(want.x, -0.92, 0.92), clampf(want.y, -0.3, 0.3)), 1.0 - exp(-dt * 3.5))
	p.gaze = head.x
	p.nod = head.y - bow
	# people.gd는 눈동자를 "바라볼 쪽 + 눈짓 - 고개"로 돌린다. 눈짓의 자리에 모자란 만큼을 넣는다
	var o: Vector3 = hero.position - p.node.position
	var aim_at := Vector2(clampf(angle_difference(p.yaw, atan2(o.x, o.z)), -1.05, 1.05), clampf(atan2(o.y + 0.10, Vector2(o.x, o.z).length()), -0.3, 0.3))
	p.met = true
	p.meet = 1.0
	p.dart = 1.0
	p.glance = to + flick - sway - aim_at

# 고른 자리의 카메라 [자리, 보는 점, 화각]
func _shot() -> Array:
	var s: Dictionary = SHOTS[act.shot if act != null and not (act.secs > 0.0 and _hero_says()) else "over"]
	var h := Vector2(from.to)
	var u: Vector2 = ((p.pos as Vector2) - h).normalized()
	var right := Vector2(-u.y, u.x) * side
	var c: Vector3
	if s.has("back"):
		var q: Vector2 = h - u * float(s.back) + right * float(s.side)
		c = Vector3(q.x, maxf(face.y, hero.position.y + 1.62) + float(s.up), q.y)
	else:
		var b := deg_to_rad(float(s.side))
		var far := float(s.dist)
		var up := float(s.up)
		if s.has("roam"):
			var k := smoothstep(0.0, PUSH_S, roam)
			far += -PUSH * k + 0.06 * sin(TAU * roam / 31.0) * k
			b += deg_to_rad(ARC) * sin(TAU * roam / ARC_S)
			up += 0.02 * sin(TAU * roam / 17.0)
		var q: Vector2 = Vector2(face.x, face.z) + (-u * cos(b) + right * sin(b)) * far
		c = Vector3(q.x, face.y + up, q.y)
	var look := face - Vector3(0, float(s.low), 0)
	if s.has("back"): look += Vector3(right.x, 0, right.y) * 0.12
	# 손가락으로 끌면 보는 점을 축으로 돈다
	var arm := (c - look).rotated(Vector3.UP, orbit.x) * zoom
	arm = arm.rotated(arm.cross(Vector3.UP).normalized(), orbit.y)
	c = look + arm * world.camera_clear(look, look + arm)
	c.y = maxf(c.y, main._cam_floor(c))
	if s.has("aside"): look += (look - c).cross(Vector3.UP).normalized() * float(s.aside) # 오른쪽의 버튼을 비켜, 얼굴을 조금 왼쪽에 둔다
	return [c, look, float(s.fov)]

# 멈춰 있다가 떠나 멈추며 닿는 움직임(임계 감쇠). [새 값, 새 빠르기]
static func _glide(x, v, to, dt: float) -> Array:
	var w := 2.0 / EASE
	var e := exp(-w * dt)
	var d = x - to
	var n = (v + d * w) * dt
	return [to + (d + n) * e, (v - n * w) * e]

# 손가락으로 돌리고 당긴다. 가려는 자리와 지금의 자리를 함께 돌려서, 손가락을 바로 따라온다
func _drag(look: Dictionary) -> void:
	var px := 720.0 / maxf(main.get_viewport().get_visible_rect().size.y, 1.0)
	var was := orbit
	orbit.x -= look.x * 0.0065 * px
	orbit.y = clampf(orbit.y + look.y * 0.004 * px, -0.35, 0.8)
	zoom = clampf(zoom * look.zoom, 0.75, 2.2)
	if orbit == was: return
	var arm := (pos - eye).rotated(Vector3.UP, orbit.x - was.x)
	pos = eye + arm.rotated(arm.cross(Vector3.UP).normalized(), orbit.y - was.y)

# 카메라가 주인공의 몸을 지나가지 않게 옆으로 비킨다
func _clear_hero() -> void:
	if pos.y > hero.position.y + 2.05: return
	var h := Vector2(hero.position.x, hero.position.z)
	var d := Vector2(pos.x, pos.z) - h
	if d.length() >= gap: return
	d = (d.normalized() if d.length() > 0.01 else Vector2(1, 0)) * gap + h
	pos.x = d.x
	pos.z = d.y

# 평소의 카메라를 놓은 뒤에 부른다. 집중하는 동안과 돌아가는 동안에는 카메라를 이쪽에서 정한다
func aim(dt: float, look: Dictionary) -> void:
	if not cam_on: return
	var cam: Camera3D = main.camera
	var base := [cam.position, cam.position - cam.global_basis.z * 3.0, 48.0]
	if p != null:
		_drag(look)
		roam_k = 0.0 if look.x != 0.0 or look.y != 0.0 else move_toward(roam_k, 1.0, dt / 2.5) # 손가락으로 돌리면 멈췄다가 천천히 잇는다
		roam += dt * roam_k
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
		gap = move_toward(gap, HERO_GAP, dt * 0.6)
		_clear_hero()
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
