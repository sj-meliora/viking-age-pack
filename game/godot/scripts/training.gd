class_name Training
extends Node3D
# 무술 훈련 (#68). 사용자가 정했다: 말뚝에서는 검과 방패나 손도끼와 방패로, 활쏘기는 따로 한다. 방법과 수치는 Claude가 정한 결정이다.
# - 말뚝이나 과녁에 다가가 고르면 설 자리로 걸어가 돌아서고(go, align), 준비 자세를 잡는다(in). 조이스틱을 밀면 그만둔다(out).
# - 그 뒤의 조작은 전투에서도 쓸 것이다(fight_ui.gd). 막기를 누르고 있는 동안 방패를 들고(guard), 든 채로 베면 다시 방패로 돌아온다.
#   활은 화살을 메긴 채 기다리다가(ready) 누르고 있는 동안 당기고(act, hold), 떼면 쏜다. 당긴 만큼 세게 날아가고, 거의 당기지 않고 떼면 거둔다.
# - 동작은 pipeline/humanoid/training_motion.py와 fight_motion.py가 만든다(data/training-motion.bin). 닿는 때와 쥐는 자리는 training-motion.json에 있다.
# - 칼날이 말뚝에 닿는 거리에 정확히 세운다. 활은 화면의 가운데를 겨누고, 화살은 날아가 닿은 자리에 꽂힌다.

const GO_STOP := 0.34
const GO_MAX := 9.0
const NAME := {"sword": "검과 방패", "axe": "손도끼와 방패", "bow": "활쏘기"}
const SHOW := [0.36, 0.52]        # 들어가는 동작에서 물건이 나타나는 사이(초). 손은 이때 이미 쥔 자세로 올라와 있다
const BOW_AT := Vector2(23.4, -12.7) # 활을 쏘는 자리. 과녁까지 7.6 m이고, 화살의 길에 말뚝이 없다
const ARROW_V := 38.0             # 화살의 빠르기(m/s)
const SOUNDS := {"hit_wood": 5, "hit_axe": 4, "swing": 4, "bow_loose": 4, "arrow_hit": 4, "hit_shield": 3} # 가짓수 (pipeline/sound/make_training.py)
const KEEP := 14                  # 꽂아 두는 화살의 수
const CHAIN := 0.34               # 닿고 이만큼 뒤에 다음 베기로 잇는다 (fight_motion.py)
const WEAK := 0.18                # 이만큼은 당겨야 쏜다. 못 미치면 거둔다
const WEAK_V := 11.0              # 가장 약하게 쏜 화살의 빠르기(m/s)
const STOP := {"blade": 0.075, "shield": 0.045} # 부딪친 순간 몸이 멈추는 시간(초). 무게를 느끼게 한다
const LIMB := 0.86                # 활의 팔 길이(m)
const BENDS := 24                 # 활이 휜 모양을 이만큼으로 나눠 미리 만든다
const AIM_X := 0.30               # 겨눌 수 있는 폭(rad): 옆
const AIM_Y := Vector2(-0.16, 0.30)

var main
var world: World
var hero: Hero
var info := {}
var frames := {}                  # 동작의 이름 → [골반의 자리들, 뼈마다의 회전들]
var ok := false

var kind := ""                    # sword, axe, bow
var phase := ""                   # go, align, in, ready, act, guard, hold, out
var t := 0.0
var clip := ""
var stand := Vector2.ZERO
var face := 0.0
var armed := false
var from := {}
var align_s := 0.4
var combo := 0
var idle := 9.0                   # 마지막으로 친 뒤 쉰 시간
var queue := false                # 베기를 눌렀다. 하던 동작의 끝에 이어서 한다
var guard := false                # 막기를 누르고 있다
var draw := false                 # 활을 누르고 있다
var struck := false              # 날이 닿았다
var done := 0                     # 이 동작에서 이미 닿은 일의 수 (info.hit)
var stop := 0.0                   # 부딪쳐 멈춘 남은 시간
var kick := 0.0                   # 부딪친 뒤 카메라가 흔들리는 세기
var swung := false
var hits := 0                     # 시험이 읽는다
var shots := []                   # 꽂힌 화살: [노드, 무엇에 꽂혔나, 자리]
var notes := []

# 손에 쥔 것
var gear := {}                    # 이름 → 메시
var hold_rig = null               # 물건을 붙인 모델. 옷이나 모델을 바꾸면 다시 붙인다
var hand := {}                    # "R", "L", "hip" → BoneAttachment3D
var shown := 0.0
var bow_mesh: Array[ArrayMesh] = []
var bow_node: MeshInstance3D
var string_node: Array[MeshInstance3D] = []
var nock: MeshInstance3D          # 시위에 건 화살
var pull := 0.17                  # 주먹에서 시위까지(m)
var arrow_out := false            # 화살을 든 채 그만두었다
var shake_t := 0.0
var twang := 9.0                  # 놓은 뒤 지난 시간
var flying := []                  # [노드, 자리, 빠르기, 지난 시간]
var chips: CPUParticles3D
var dot: Control                 # 겨누는 점
var sounds: Array[AudioStreamPlayer3D] = []
var rng := RandomNumberGenerator.new()

# 겨누기와 카메라
var aim := Vector2.ZERO           # 과녁의 가운데에서 벗어난 각 (옆, 위)
var lean := Vector2.ZERO          # 몸이 실제로 돈 각
var cam_w := 0.0
var zoom := 0.0

func setup(m) -> void:
	main = m
	world = m.world
	hero = m.hero
	rng.seed = 68
	var p := "res://data/training-motion.json"
	if not FileAccess.file_exists(p) or not world.yard.spots.has("pell") or not ResourceLoader.exists("res://assets/farm/gear.glb"): return
	info = JSON.parse_string(FileAccess.get_file_as_string(p))
	_read("res://data/training-motion.bin")
	_load_gear()
	hero.use_loops.append_array(["train_guard", "train_shield", "bow_ready", "bow_hold"])
	hero.use_more.append(_add_clips)
	var pell: Transform3D = world.yard.spots.pell
	var pp := Vector2(pell.origin.x, pell.origin.z)
	for q in main.interact.list:
		if q.get("id", "") == "pell":
			q.acts = [{"id": "sword", "text": NAME.sword}, {"id": "axe", "text": NAME.axe}]
			q.run = func(a): start(a)
	for at in [[BOW_AT, 0.0, "과녁"], [Vector2(world.yard.spots.butt.origin.x, world.yard.spots.butt.origin.z), 0.6, "과녁"]]:
		main.interact.add({"id": "butt", "name": at[2], "at": at[0], "r": at[1], "top": 2.0, "acts": [{"id": "bow", "text": NAME.bow}], "run": func(a): start(a)})
	dot = Control.new()
	dot.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	dot.mouse_filter = Control.MOUSE_FILTER_IGNORE
	dot.draw.connect(_dot)
	dot.visible = false
	main.ui_root.add_child(dot)
	ok = true

# 겨누는 자리의 점과, 그 둘레의 게이지(3/4 고리와 색은 사용자가 정했다). 당길수록 좁아지며 차오르고, 초록에서 노랑, 주황으로 바뀐다. 화살이 실제로 닿을 자리는 작은 마름모로 보인다:
# 약하게 당기면 점의 아래로 처지고, 세게 당길수록 올라와 점에 겹친다
func _dot() -> void:
	var c := dot.size * 0.5
	var p := power()
	var a := zoom
	var full := p >= 0.99
	var tired := smoothstep(4.0, 8.0, t) if phase == "hold" else 0.0
	var r := lerpf(122.0, 92.0, p) + 16.0 * tired + (12.0 * exp(-t * 9.0) if phase == "hold" else 0.0)
	var on := draw or phase == "hold"
	dot.draw_circle(c, 3.8, Color(0, 0, 0, 0.45 * a), true, -1.0, true)
	dot.draw_circle(c, 2.5, Color(1, 1, 1, 0.95 * a), true, -1.0, true)
	if not on or not clip in ["bow_pull", "bow_hold"]: return
	var green := Color(0.36, 0.82, 0.30)
	var yellow := Color(1.0, 0.86, 0.18)
	var ink := green.lerp(yellow, smoothstep(0.30, 0.62, p)).lerp(Color(1.0, 0.42, 0.10), smoothstep(0.70, 0.98, p))
	const A0 := PI * 0.75 # 왼쪽 아래에서 시작해 시계 방향으로 3/4 바퀴. 아래는 비워서 처지는 화살의 자리가 가리지 않는다
	const TURN := PI * 1.5
	dot.draw_arc(c, r, A0 - 0.03, A0 + TURN + 0.03, 56, Color(0.05, 0.05, 0.05, 0.50 * a), 15.0, true)
	if p > 0.01: dot.draw_arc(c, r, A0, A0 + TURN * p, 56, Color(ink, (0.95 if p >= WEAK else 0.6) * a), 9.0 if not full else 12.0, true)
	var u := Vector2.RIGHT.rotated(A0 + TURN * WEAK) # 쏠 수 있는 세기의 눈금
	dot.draw_line(c + u * (r - 9.0), c + u * (r + 11.0), Color(1, 1, 1, 0.9 * a), 3.0, true)
	if p < WEAK or full: return
	var at: Vector3 = _landing()
	if main.camera.is_position_behind(at): return
	var q: Vector2 = main.camera.unproject_position(at) * dot.size / Vector2(main.get_viewport().get_visible_rect().size)
	q.y = minf(q.y, dot.size.y - 30.0)
	if q.distance_to(c) > 14.0: dot.draw_line(c + (q - c).normalized() * 6.0, q, Color(1, 1, 1, 0.8 * a), 2.5, true)
	for m in [[11.0, Color(0.05, 0.05, 0.05, 0.6 * a)], [7.5, Color(ink, a)]]:
		var w: float = m[0]
		dot.draw_colored_polygon(PackedVector2Array([q + Vector2(0, -w), q + Vector2(w, 0), q + Vector2(0, w), q + Vector2(-w, 0)]), m[1])

# ---------------------------------------------------------------- 동작
func _read(path: String) -> void:
	var f := FileAccess.open(path, FileAccess.READ)
	var nb: int = info.bones.size()
	for c in info.clips:
		var n := int(round(float(info.clips[c]) * info.fps)) + 1
		var hips := f.get_buffer(n * 12).to_float32_array()
		frames[c] = [n, hips, f.get_buffer(n * nb * 8)]

func _add_clips(r: Dictionary) -> void:
	var lib: AnimationLibrary = r.ap.get_animation_library("")
	var base := str(r.ap.get_animation("idle").track_get_path(0)).get_slice(":", 0)
	var nb: int = info.bones.size()
	for c in frames:
		var an := Animation.new()
		var n: int = frames[c][0]
		var h: PackedFloat32Array = frames[c][1]
		var q: PackedByteArray = frames[c][2]
		an.length = (n - 1) / float(info.fps)
		an.loop_mode = Animation.LOOP_LINEAR if c in hero.use_loops else Animation.LOOP_NONE
		for b in nb:
			if r.sk.find_bone(info.bones[b]) < 0: continue
			var tr := an.add_track(Animation.TYPE_ROTATION_3D)
			an.track_set_path(tr, NodePath(base + ":" + info.bones[b]))
			var same := true
			for i in range(1, n):
				if q.slice(b * 8, b * 8 + 8) != q.slice((i * nb + b) * 8, (i * nb + b) * 8 + 8):
					same = false
					break
			for i in (1 if same else n):
				var o := (i * nb + b) * 8
				an.rotation_track_insert_key(tr, i / float(info.fps), Quaternion(q.decode_s16(o), q.decode_s16(o + 2), q.decode_s16(o + 4), q.decode_s16(o + 6)).normalized())
			if info.bones[b] == "hips":
				var tp := an.add_track(Animation.TYPE_POSITION_3D)
				an.track_set_path(tp, NodePath(base + ":hips"))
				for i in n: an.position_track_insert_key(tp, i / float(info.fps), Vector3(h[i * 3], h[i * 3 + 1], h[i * 3 + 2]))
		if lib.has_animation(c): lib.remove_animation(c)
		lib.add_animation(c, an)
		r.use[c] = an.length

func _play(c: String, fade: float) -> void:
	clip = c
	t = 0.0
	struck = false
	swung = false
	done = 0
	hero.play_use(c, fade)

func _len() -> float:
	return float(info.clips[clip])

# ---------------------------------------------------------------- 하기
func busy() -> bool:
	return phase != ""

# 활을 당긴 세기 (0~1). 활을 든 뒤부터 고르게 차오른다
func power() -> float:
	if clip == "bow_hold": return 1.0
	if clip != "bow_pull": return 0.0
	return clampf((t - 0.30) / (_len() - 0.30), 0.0, 1.0)

func _speed() -> float:
	return lerpf(WEAK_V, ARROW_V, pow(power(), 1.3))

# 싸움의 버튼에 보일 것: "", pell, bow
func mode() -> String:
	if phase in ["", "go", "align", "in", "out"]: return ""
	return "bow" if kind == "bow" else "pell"

func press(id: String) -> void:
	if mode() == "": return
	if id == "cut": queue = true
	elif id == "guard": guard = true
	elif id == "bow": draw = true

func release(id: String, go := true) -> void:
	if id == "guard": guard = false
	elif id == "bow":
		draw = false
		if mode() != "bow": return
		if go and power() >= WEAK: _loose()
		elif clip in ["bow_pull", "bow_hold"]: _lower()

# 당긴 만큼만 거꾸로 되돌린다
func _lower() -> void:
	var at := _len() - t if clip == "bow_pull" else 0.0
	phase = "act"
	_play("bow_lower", 0.12)
	hero.use_slot[hero.use_cur].t = at
	t = at

func start(k: String) -> void:
	if not ok or busy(): return
	kind = k
	phase = "go"
	t = 0.0
	armed = false
	queue = false
	guard = false
	draw = false
	combo = 0
	stop = 0.0
	aim = Vector2.ZERO
	lean = Vector2.ZERO
	var h := Vector2(hero.position.x, hero.position.z)
	if k == "bow":
		stand = BOW_AT
		var d: Vector3 = _bull() - Vector3(stand.x, 0, stand.y)
		face = atan2(d.x, d.z)
	else:
		# 말뚝의 둘레에서 지금 서 있는 쪽에 가까운, 설 수 있는 자리
		var o: Vector3 = world.yard.spots.pell.origin
		var c := Vector2(o.x, o.z)
		var a0 := atan2(h.x - c.x, h.y - c.y)
		for i in 24:
			var a := a0 + TAU / 24.0 * ((i + 1) / 2) * (1 if i % 2 == 0 else -1)
			stand = c + Vector2(sin(a), cos(a)) * float(info.post[k])
			face = a + PI
			if world.can_be(stand) and _free(stand) and (i > 0 or main.interact.open_way(h, stand)): break
	from = {}

func _free(p: Vector2) -> bool:
	for o in world.obstacles + world.near_walk(p):
		var nr := world._nearest(o, p)
		if nr[2] or (nr[0] as Vector2).distance_to(p) < nr[1] + Hero.BODY_RADIUS: return false
	return true

func leave() -> void:
	if phase in ["", "out"]: return
	if phase in ["go", "align"]:
		_end()
		return
	arrow_out = nock != null and nock.visible
	phase = "out"
	_play("bow_out" if kind == "bow" else "train_out", 0.28)

func cancel() -> void:
	if phase == "": return
	hero.stop_use(true)
	_end()
	cam_w = 0.0
	dot.visible = false
	main.camera.fov = 48.0

func _end() -> void:
	phase = ""
	kind = ""
	hero.drive = null
	hero.use_lap = true
	shown = 0.0
	_show(0.0)

func step(dt: float, stick: Dictionary) -> bool:
	if not ok: return false
	_fly(dt)
	twang += dt
	if phase == "": return false
	var pushed: bool = stick.m > PlayerInput.DEAD
	if not pushed: armed = true
	t += dt
	var held := minf(stop, dt) # 닿은 다음 장부터 멈춘다
	stop -= held
	match phase:
		"go":
			var to := stand - Vector2(hero.position.x, hero.position.z)
			if (pushed and armed) or t > GO_MAX:
				_end()
				return false
			if to.length() > GO_STOP:
				hero.drive = to
				return false
			hero.drive = null
			phase = "align"
			t = 0.0
			from = {"pos": hero.position, "yaw": hero.yaw, "speed": hero.speed}
			align_s = clampf(maxf(absf(wrapf(face - hero.yaw, -PI, PI)) / 3.2, to.length() / 0.75), 0.3, 1.1)
			hero.glide(from.pos, from.yaw, 0.0, dt)
			return true
		"align":
			var k := clampf(t / align_s, 0.0, 1.0)
			var e := k * k * (3.0 - 2.0 * k)
			var at := Vector2(from.pos.x, from.pos.z).lerp(stand, 1.0 - (1.0 - k) * (1.0 - k) if from.speed > 0.5 else e)
			var dy := wrapf(face - from.yaw, -PI, PI)
			hero.glide(Vector3(at.x, from.pos.y, at.y), from.yaw + dy * e, minf(1.0, absf(dy) / 1.2) * 0.55 * sin(k * PI) if k < 1.0 else 0.0, dt)
			if kind != "bow": _side_cam(dt)
			if k >= 1.0:
				phase = "in"
				hero.use_lap = false
				_play("bow_in" if kind == "bow" else "train_in", 0.18)
			return true
		"in":
			if kind != "bow": _side_cam(dt)
			shown = clampf((t - SHOW[0]) / (SHOW[1] - SHOW[0]), 0.0, 1.0)
			if t >= _len(): _nock(0.0) if kind == "bow" else _ready_pose(0.0)
		"ready", "guard":
			idle += dt
			if kind == "bow":
				if draw:
					phase = "act"
					_play("bow_pull", 0.10)
			elif queue: _act()
			elif guard and phase == "ready": _shield("train_raise")
			elif not guard and phase == "guard": _shield("train_lower")
		"act":
			if kind == "bow":
				if clip == "bow_pull" and t >= _len():
					phase = "hold"
					_play("bow_hold", 0.12)
				elif clip == "bow_loose" and t >= (0.55 if draw else _len()): _nock(0.25 if draw else 0.0) # 누르고 있으면 서둘러 다음 화살을 메긴다
				elif clip in ["bow_nock", "bow_lower"] and t >= _len(): _ready_pose(0.0)
			elif clip in ["train_raise", "train_lower"]:
				if queue and t > 0.08: _act()
				elif t >= _len():
					if clip == "train_raise": _guard_pose(0.0)
					else: _ready_pose(0.0)
			else:
				var hits_at: Array = info.hit[clip]
				var last: Array = hits_at[-1] # [때, 높이, 무엇이(blade, shield), 말뚝의 어느 쪽]
				if not swung and t >= float(last[0]) - 0.13:
					swung = true
					_sound("swing", hero.position + Vector3.UP * 1.3, 2.0)
				if done < hits_at.size() and t >= float(hits_at[done][0]):
					hero.use_slot[hero.use_cur].t = float(hits_at[done][0]) - dt # 닿는 순간을 꼭 한 장 보인다. 초당 30장에서는 지나쳐서 날이 4 cm 떠 보였다
					_strike(hits_at[done])
					done += 1
				var after := t - float(last[0])
				if queue and after > CHAIN and (_next() != "" and after < CHAIN + 0.12 or t > _len() - 0.16): _act() # 내디딘 자리에서 잇거나, 발이 돌아온 뒤에 새로 친다
				elif guard and not _covered() and t > _len() - 0.30 and not queue: _guard_pose(0.20) # 베는 사이에 막기를 눌렀다
				elif t >= _len():
					if _covered(): _guard_pose(0.0)
					else: _ready_pose(0.0)
		"out":
			var left := _len() - t
			shown = clampf((left - SHOW[0]) / (SHOW[1] - SHOW[0]), 0.0, 1.0)
			if left <= 0.0:
				hero.stop_use(false)
				_end()
				return true
	if pushed and armed and not phase in ["out"]: leave()
	hero.hold_use(maxf(dt - held, 0.0001))
	t = hero.use_slot[hero.use_cur].t # 새 동작을 튼 프레임에는 몸이 한 장 앞서 있다
	_lean(dt)
	_hold(dt)
	return true

# 말뚝 앞에 설 때 카메라를 조금 당기고 왼쪽 뒤로 돌려, 날이 닿는 것이 보이게 한다. 준비가 끝나면 손을 뗀다
func _side_cam(dt: float) -> void:
	var k := 1.0 - exp(-dt * 2.6)
	var best := face + PI
	var near := INF
	for a in [-0.85, 0.85]: # 지금 있는 쪽에 가까운 옆
		var y: float = face + PI + a
		if absf(angle_difference(main.cam.yaw, y)) < near:
			near = absf(angle_difference(main.cam.yaw, y))
			best = y
	main.cam.yaw += angle_difference(main.cam.yaw, best) * k
	main.cam.dist = lerpf(main.cam.dist, 3.3, k)
	main.cam.pitch = lerpf(main.cam.pitch, 0.10, k)

func _ready_pose(fade: float) -> void:
	phase = "ready"
	_play("bow_ready" if kind == "bow" else "train_guard", fade)

func _guard_pose(fade: float) -> void:
	phase = "guard"
	_play("train_shield", fade)

func _shield(c: String) -> void:
	phase = "act"
	_play(c, 0.05)

func _nock(fade: float) -> void:
	phase = "act"
	_play("bow_nock", fade)

# 방패를 든 채로 치는 동작인가
func _covered() -> bool:
	return clip.get_slice("_", 1) in ["cut1s", "cut2s", "cut2sc"]

# 지금 동작에서 내디딘 자리에서 바로 이어지는 동작. 없으면 ""
func _next() -> String:
	if clip.get_slice("_", 0) != kind or guard != _covered(): return ""
	return {"cut1": "cut2c", "cut2": "cut3c", "cut2c": "cut3c", "cut1s": "cut2sc"}.get(clip.get_slice("_", 1), "")

func _act() -> void:
	var c := _next() if struck and t < float(info.hit[clip][-1][0]) + CHAIN + 0.13 else ""
	if c == "":
		var again: bool = phase == "act" or idle < 0.6 # 잠깐 쉬었다 누르면 다음 순서로, 오래 쉬면 첫 동작부터 친다
		combo = combo % (2 if guard else 3) + 1 if again else 1
		c = "cut%d%s" % [combo, "s" if guard else ""]
		_play(kind + "_" + c, 0.10 if phase == "act" else 0.07)
	else:
		combo = int(c.substr(3, 1))
		_play(kind + "_" + c, 0.05)
	phase = "act"
	queue = false

func _strike(h: Array) -> void:
	var o: Vector3 = world.yard.spots.pell.origin
	var f := Vector3(sin(face), 0, cos(face))
	stop = STOP[h[2]] * (1.4 if clip.ends_with("cut3") else 1.0)
	kick = 0.6 if h[2] == "shield" else 1.5 if clip.ends_with("cut3") else 1.0
	if h[2] == "shield":
		_sound("hit_shield", Vector3(o.x, hero.position.y + float(h[1]), o.z) - f * 0.12, 1.0)
		return
	struck = true
	idle = 0.0
	hits += 1
	var side := Vector3(f.z, 0, -f.x) * float(h[3]) # +는 주인공의 왼쪽
	var at := Vector3(o.x, hero.position.y + float(h[1]), o.z) + side * 0.115 - f * 0.04
	chips.position = at
	chips.direction = (side - f * 0.6 + Vector3.UP * 0.5).normalized()
	chips.restart()
	chips.emitting = true
	_sound("hit_wood" if kind == "sword" else "hit_axe", at, 2.0)

# 부딪친 뒤 카메라가 짧게 흔들린다. 평소의 카메라를 놓은 뒤에 부른다
func shake(dt: float) -> void:
	if kick < 0.02: return
	kick *= exp(-dt * 13.0)
	shake_t += dt
	var cam: Camera3D = main.camera
	cam.position += (cam.global_basis.y * -sin(shake_t * 55.0) + cam.global_basis.x * 0.5 * sin(shake_t * 71.0)) * 0.012 * kick

# ---------------------------------------------------------------- 물건
func _load_gear() -> void:
	var scn: Node = load("res://assets/farm/gear.glb").instantiate()
	var steel := StandardMaterial3D.new()
	steel.vertex_color_use_as_albedo = true
	steel.albedo_color = Color(0.72, 0.74, 0.77)
	steel.metallic = 0.55
	steel.roughness = 0.42
	var pale: BaseMaterial3D = world.yard.mats.fresh.duplicate() # 깎은 나무: 그림의 나뭇결만 옅게 남긴다
	pale.albedo_color = Color(1.75, 1.65, 1.42)
	for mi in scn.find_children("*", "MeshInstance3D", true, false):
		var m: Mesh = mi.mesh.duplicate()
		for i in m.get_surface_count():
			var k: String = mi.mesh.surface_get_material(i).resource_name
			m.surface_set_material(i, steel if k == "steel" else pale if k == "wood" and String(mi.name) in ["sword", "arrow"] else world.yard.mats.get(k))
		gear[String(mi.name)] = m
	scn.free()
	var sh: Node = load("res://assets/furniture/shield.glb").instantiate()
	var whole := ArrayMesh.new() # 널, 테두리, 쇠, 손잡이를 한 메시로 모은다
	for mi in sh.find_children("*", "MeshInstance3D", true, false):
		var m: Mesh = world.yard._outdoor_shield(mi.mesh)
		for i in m.get_surface_count():
			whole.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, m.surface_get_arrays(i))
			whole.surface_set_material(whole.get_surface_count() - 1, m.surface_get_material(i))
	gear["shield"] = whole
	sh.free()
	for i in BENDS: bow_mesh.append(_bow(lerpf(float(info.brace), float(info.draw), i / float(BENDS - 1))))
	chips = CPUParticles3D.new()
	chips.one_shot = true
	chips.emitting = false
	chips.amount = 9
	chips.lifetime = 0.7
	chips.explosiveness = 1.0
	chips.spread = 38.0
	chips.initial_velocity_min = 1.0
	chips.initial_velocity_max = 2.6
	chips.scale_amount_min = 0.5
	chips.scale_amount_max = 1.3
	chips.angular_velocity_max = 600.0
	var cm := BoxMesh.new()
	cm.size = Vector3(0.016, 0.005, 0.007)
	var wood := StandardMaterial3D.new()
	wood.albedo_color = Color(0.62, 0.48, 0.31)
	cm.material = wood
	chips.mesh = cm
	add_child(chips)
	for i in 4:
		var a := AudioStreamPlayer3D.new()
		a.unit_size = 4.0
		a.max_distance = 45.0
		add_child(a)
		sounds.append(a)

# 휜 정도(rad)를 구한다: 시위의 길이는 그대로이고, 가운데가 주먹에서 d만큼 뒤에 있다. 팔은 둥글게 휜다
func _bend(d: float) -> float:
	var brace: float = info.brace
	var tip := func(a: float) -> Vector2: return Vector2(LIMB * sin(a) / a, LIMB * (1.0 - cos(a)) / a) # (위, 뒤)
	var a0 := 0.05
	var b0 := 1.4
	for i in 24: # 당기지 않았을 때: 팔 끝이 시위와 같은 만큼 뒤에 있다
		var m := (a0 + b0) * 0.5
		if tip.call(m).y < brace: a0 = m
		else: b0 = m
	var half: float = tip.call(a0).x
	if d <= brace + 0.001: return a0
	var lo := a0
	var hi := 1.6
	for i in 24:
		var m := (lo + hi) * 0.5
		var q: Vector2 = tip.call(m)
		if Vector2(q.x, d - q.y).length() > half: lo = m
		else: hi = m
	return lo

func _bow(d: float) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var a := _bend(d)
	const N := 14
	const S := 7
	for sg in [1.0, -1.0]:
		var rings := []
		for i in N + 1:
			var s := i / float(N)
			var c := Vector3(0, sg * LIMB * sin(a * s) / a, -LIMB * (1.0 - cos(a * s)) / a)
			var up := Vector3(0, sg * cos(a * s), -sin(a * s))
			var back := Vector3(1, 0, 0).cross(up).normalized()
			var r := lerpf(0.0150, 0.0062, pow(s, 1.25)) if s > 0.07 else 0.0165
			var ring := []
			for k in S:
				var b := TAU * k / S
				var n := (Vector3(1, 0, 0) * cos(b) + back * sin(b)).normalized()
				ring.append([c + n * r * (1.0 if absf(sin(b)) < 0.5 else 0.85), n, Vector2(k / float(S) * 0.09 + 0.31, s * 0.43)])
			rings.append(ring)
		for i in N:
			for k in S:
				var k2 := (k + 1) % S
				var q := [rings[i][k], rings[i][k2], rings[i + 1][k2], rings[i + 1][k]]
				var shade := 0.36 if i == 0 else 0.62 + 0.10 * sin(i * 1.9 + k)
				for j in ([0, 2, 1, 0, 3, 2] if sg > 0.0 else [0, 1, 2, 0, 2, 3]):
					st.set_color(Color(shade, shade * 0.80, shade * 0.55))
					st.set_normal(q[j][1])
					st.set_uv(q[j][2])
					st.add_vertex(q[j][0])
	st.generate_tangents()
	var m := st.commit()
	m.surface_set_material(0, world.yard.mats.wood)
	return m

func _attach() -> void:
	if hold_rig == hero.rig.sk: return
	for k in hand: hand[k].queue_free()
	hand.clear()
	hold_rig = hero.rig.sk
	for k in [["R", "hand.R"], ["L", "hand.L"], ["hip", "hips"]]:
		var b := BoneAttachment3D.new()
		b.bone_name = k[1]
		hold_rig.add_child(b)
		hand[k[0]] = b
	var v := func(a) -> Vector3: return Vector3(a[0], a[1], a[2])
	var g: Array = info.grip.R
	var basis := Basis((v.call(g[1]) as Vector3).cross(v.call(g[2])), v.call(g[1]), v.call(g[2])).orthonormalized()
	for k in ["sword", "axe"]: _put("R", k, Transform3D(basis, v.call(g[0])))
	g = info.grip.L
	basis = Basis((v.call(g[2]) as Vector3).cross(v.call(g[1])), v.call(g[2]), v.call(g[1])).orthonormalized()
	# 방패의 손잡이는 가로대라서, 쥔 손을 따라 세운다. 주먹은 쇠 꼭지의 안에 든다
	_put("L", "shield", Transform3D(basis * Basis(Vector3.BACK, PI / 2.0), v.call(g[0]) + v.call(g[1]) * 0.016))
	bow_node = _put("L", "bow", Transform3D(basis, v.call(g[0])))
	string_node.clear()
	var line := CylinderMesh.new()
	line.top_radius = 0.0030
	line.bottom_radius = 0.0030
	line.height = 1.0
	line.radial_segments = 4
	line.rings = 0
	var lm := StandardMaterial3D.new()
	lm.albedo_color = Color(0.80, 0.75, 0.62)
	line.material = lm
	for i in 2:
		var s := MeshInstance3D.new()
		s.mesh = line
		bow_node.add_child(s)
		string_node.append(s)
	nock = MeshInstance3D.new()
	nock.mesh = gear.arrow
	nock.visible = false
	hold_rig.add_child(nock)
	# 화살통: 오른쪽 허리의 뒤. 입이 앞으로 조금 기운다
	var rest: Transform3D = hold_rig.get_bone_global_rest(hold_rig.find_bone("hips"))
	var at := Transform3D(Basis(Vector3.RIGHT, 0.34) * Basis(Vector3.BACK, 0.10), Vector3(-0.215, 1.02, -0.095))
	_put("hip", "quiver", rest.affine_inverse() * at)

func _put(h: String, k: String, tf: Transform3D) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	mi.name = k
	mi.mesh = gear.get(k)
	mi.transform = tf
	mi.visible = false
	hand[h].add_child(mi)
	return mi

func _show(k: float) -> void:
	if hold_rig == null or not is_instance_valid(hold_rig): return
	var on := {"sword": ["R/sword", "L/shield"], "axe": ["R/axe", "L/shield"], "bow": ["L/bow", "hip/quiver"], "": []}
	for h in hand:
		for c in hand[h].get_children():
			c.visible = k > 0.0 and "%s/%s" % [h, c.name] in on[kind]
			(c as MeshInstance3D).transparency = 1.0 - k
	if k <= 0.0: nock.visible = false

# 물건을 손에 맞춘다. 활은 시위를 당긴 만큼 휜다
func _hold(_dt: float) -> void:
	_attach()
	_show(shown)
	if kind != "bow" or shown <= 0.0: return
	var sk: Skeleton3D = hold_rig
	var bw: Transform3D = sk.get_bone_global_pose(sk.find_bone("hand.L")) * bow_node.transform
	var hr: Transform3D = sk.get_bone_global_pose(sk.find_bone("hand.R"))
	var n: Array = info.grip.nock
	var finger: Vector3 = hr * Vector3(n[0], n[1], n[2])
	var on_string := (clip == "bow_nock" and t > 1.22) or clip in ["bow_ready", "bow_pull", "bow_lower", "bow_hold"]
	var local := bw.affine_inverse() * finger
	var mid := Vector3(0, 0, -float(info.brace))
	if on_string:
		mid = local
		pull = clampf(Vector2(local.x, local.z).length(), info.brace, info.draw + 0.03)
	else:
		pull = info.brace
		if twang < 0.5: mid += Vector3(0, 0, 0.022 * exp(-twang * 11.0) * sin(twang * 160.0))
	bow_node.mesh = bow_mesh[clampi(roundi((pull - float(info.brace)) / (float(info.draw) - float(info.brace)) * (BENDS - 1)), 0, BENDS - 1)]
	var a := _bend(pull)
	for i in 2:
		var tip := Vector3(0, (1.0 if i == 0 else -1.0) * LIMB * sin(a) / a, -LIMB * (1.0 - cos(a)) / a)
		var d := mid - tip
		var x := d.cross(Vector3.RIGHT if absf(d.normalized().x) < 0.9 else Vector3.UP).normalized()
		string_node[i].transform = Transform3D(Basis(x, d, x.cross(d).normalized()), (mid + tip) * 0.5)
	# 화살: 화살통에서 꺼낼 때에는 촉이 아래를 보고, 메기면 주먹 위에 얹힌다
	nock.visible = on_string or clip == "bow_nock" and t > 0.5 or clip == "bow_out" and arrow_out
	nock.transparency = 1.0 - shown if clip == "bow_out" else 0.0
	if nock.visible:
		var rest_at := bw * Vector3(0.020, 0.040, 0.0) # 활의 왼쪽(주인공이 보기에), 주먹의 바로 위
		var at := finger
		var dir := (rest_at - at).normalized()
		if clip == "bow_out": # 화살을 쥔 채 손을 내린다
			dir = dir.slerp(Vector3(-0.05, -1.0, 0.25).normalized(), smoothstep(0.0, 0.35, t))
		elif not on_string:
			dir = Vector3(-0.05, -1.0, 0.25).normalized().slerp(dir, smoothstep(0.62, 1.20, t))
		var up := Vector3.UP if absf(dir.y) < 0.95 else Vector3.BACK
		nock.transform = Transform3D(Basis.looking_at(-dir, up), at)

# ---------------------------------------------------------------- 활
func _bull() -> Vector3:
	return world.yard.spots.butt * Vector3(0, 1.12, 0.10)

# 화면의 가운데가 가리키는 쪽 (겨누는 방향)
func _aim_dir() -> Vector3:
	var o := Vector3(hero.position.x, hero.position.y + 1.62, hero.position.z)
	var d := _bull() - o
	var y := atan2(d.x, d.z) + aim.x
	var p := atan2(d.y, Vector2(d.x, d.z).length()) + aim.y
	return Vector3(sin(y) * cos(p), sin(p), cos(y) * cos(p))

# 겨누는 만큼 허리에서 몸을 돌린다. 두 발은 그대로다
func _lean(dt: float) -> void:
	if kind != "bow": return
	var on := phase == "hold" or clip in ["bow_loose", "bow_pull"]
	lean = lean.lerp(Vector2(aim.x, asin(_aim_dir().y) - 0.035) if on else Vector2.ZERO, 1.0 - exp(-dt * 7.0))
	if lean.length() < 0.0005: return
	var sk: Skeleton3D = hero.rig.sk
	for q in [["spine", 0.4], ["chest", 0.6]]:
		var i := sk.find_bone(q[0])
		var g := sk.get_bone_global_pose(i).basis
		var pg := sk.get_bone_global_pose(sk.get_bone_parent(i)).basis
		sk.set_bone_pose_rotation(i, (pg.inverse() * Basis(Vector3.UP, lean.x * q[1]) * Basis(Vector3.RIGHT, -lean.y * q[1]) * g).orthonormalized().get_rotation_quaternion())

func _loose() -> void:
	# 오래 들고 있으면 팔이 떨린다. 당기자마자 놓아도 자리를 덜 잡았다
	var p := power()
	var shake := 0.004 + 0.010 * (smoothstep(0.7, 0.0, t) if clip == "bow_hold" else 1.0) + 0.012 * (smoothstep(4.0, 8.0, t) if clip == "bow_hold" else 0.0)
	var from_at: Vector3 = hero.rig.sk.global_transform * nock.position
	var v := _launch(from_at)
	v = v.rotated(Vector3.UP, rng.randfn(0.0, shake)).rotated(v.cross(Vector3.UP).normalized(), rng.randfn(0.0, shake))
	var a := MeshInstance3D.new()
	a.mesh = gear.arrow
	add_child(a)
	flying.append([a, from_at, v, 0.0, p])
	_pose_arrow(a, from_at, v)
	twang = 0.0
	phase = "act"
	_play("bow_loose", 0.03)
	_sound("bow_loose", from_at, lerpf(-8.0, 1.0, p), lerpf(0.86, 1.0, p))
	kick = 0.5 * p * p

# 화면의 가운데가 가리키는 곳. 끝까지 당겼을 때 거기에 닿도록 떨어지는 만큼 위로 겨눈다. 덜 당기면 같은 쪽으로 느리게 나가 처진다
func _goal() -> Vector3:
	var o: Vector3 = main.camera.position if cam_w > 0.5 else Vector3(hero.position.x, hero.position.y + 1.62, hero.position.z)
	var to: Vector3 = -main.camera.global_basis.z if cam_w > 0.5 else _aim_dir()
	var hit := _butt_hit(o, o + to * 40.0, 1.6)
	return hit.at if not hit.is_empty() else o + to * 30.0

func _launch(from_at: Vector3) -> Vector3:
	var to := _goal() - from_at
	var fly := to.length() / ARROW_V
	return (to / fly + Vector3.UP * 4.9 * fly).normalized() * _speed()

# 지금 놓으면 화살이 겨눈 곳의 거리에서 지나는 자리. 그 전에 땅에 닿으면 땅의 자리다
func _landing() -> Vector3:
	var p: Vector3 = hero.rig.sk.global_transform * nock.position
	var v := _launch(p)
	p += v.normalized() * 0.74
	var goal := _goal()
	var far := Vector2(goal.x - p.x, goal.z - p.z).length()
	var tt := far / maxf(Vector2(v.x, v.z).length(), 0.1)
	var last := p
	for i in 25:
		var u := tt * i / 24.0
		var q := p + v * u + Vector3.DOWN * 4.9 * u * u
		if q.y < world.height(q.x, q.z): return last
		last = q
	return last

func _pose_arrow(a: Node3D, at: Vector3, v: Vector3) -> void:
	a.transform = Transform3D(Basis.looking_at(-v.normalized(), Vector3.UP), at)

# 과녁의 면을 지나는 자리. room은 반지름(m)
func _butt_hit(a: Vector3, b: Vector3, room := 0.585) -> Dictionary:
	var tf: Transform3D = world.yard.spots.butt
	const TILT := 0.19199 # 11도 (training.py)
	var n := (tf.basis * Vector3(0, sin(TILT), cos(TILT))).normalized()
	var c := _bull()
	var da := (a - c).dot(n)
	var db := (b - c).dot(n)
	if da <= 0.0 or db > 0.0: return {}
	var q := a.lerp(b, da / (da - db))
	return {"at": q, "off": q.distance_to(c)} if q.distance_to(c) < room else {}

func _fly(dt: float) -> void:
	for f in flying.duplicate():
		var left := dt
		while left > 0.0 and f in flying:
			var h := minf(left, 0.008)
			left -= h
			f[3] += h
			var tip: Vector3 = f[1] + f[2].normalized() * 0.74
			f[2] += Vector3.DOWN * 9.8 * h
			var step_v: Vector3 = f[2] * h
			var hit := _butt_hit(tip, tip + step_v)
			if not hit.is_empty():
				_stick(f, hit.at + f[2].normalized() * lerpf(0.03, 0.13, f[4]), "과녁", hit.off)
				_sound("arrow_hit", hit.at, lerpf(-3.0, 6.0, f[4]))
			elif tip.y + step_v.y < world.height(tip.x + step_v.x, tip.z + step_v.z):
				_stick(f, tip + step_v + f[2].normalized() * lerpf(0.02, 0.08, f[4]), "땅", 0.0)
				_sound("arrow_hit", tip, 2.0, 0.85)
			elif f[3] > 3.0:
				flying.erase(f)
				f[0].queue_free()
			else:
				f[1] += step_v
				_pose_arrow(f[0], f[1], f[2])

func _stick(f: Array, tip: Vector3, what: String, off: float) -> void:
	f[1] = tip - f[2].normalized() * 0.74
	_pose_arrow(f[0], f[1], f[2])
	flying.erase(f)
	shots.append([f[0], what, off])
	if shots.size() > KEEP: shots.pop_front()[0].queue_free()

func _sound(what: String, at: Vector3, db: float, pitch := 1.0) -> void:
	notes.append([snappedf(t, 0.01), what, at.snapped(Vector3.ONE * 0.01)])
	if main.sound == null or main.sound.level <= 0.0: return
	for a in sounds:
		if a.playing: continue
		a.bus = "World"
		a.stream = load("res://assets/sound/%s_%d.ogg" % [what, rng.randi() % int(SOUNDS[what])])
		a.position = at
		a.volume_db = db + rng.randf_range(-1.0, 1.0)
		a.pitch_scale = pitch * rng.randf_range(0.95, 1.05)
		a.play()
		return

# ---------------------------------------------------------------- 카메라
# 끌어서 겨눈다. 당기는 동안에는 느리게 돌아 세밀하게 맞춘다
func look(d: Dictionary) -> void:
	var px := 720.0 / maxf(main.get_viewport().get_visible_rect().size.y, 1.0)
	var k := lerpf(0.0030, 0.0016, zoom) * px
	aim.x = clampf(aim.x - d.x * k, -AIM_X, AIM_X)
	aim.y = clampf(aim.y - d.y * k, AIM_Y.x, AIM_Y.y)

func has_view() -> bool:
	return cam_w > 0.0 or (kind == "bow" and phase in ["align", "in", "ready", "act", "hold"])

# 평소의 카메라를 놓은 뒤에 부른다. 활을 들면 오른쪽 어깨 뒤에서 과녁을 본다
func view(dt: float) -> void:
	var on := kind == "bow" and phase in ["align", "in", "ready", "act", "hold"]
	cam_w = move_toward(cam_w, 1.0 if on else 0.0, dt / 0.9)
	zoom = lerpf(zoom, 1.0 if phase == "hold" or (clip == "bow_pull" and t > 0.15) or (clip == "bow_loose" and t < 0.6) else 0.0, 1.0 - exp(-dt * 3.0))
	var cam: Camera3D = main.camera
	dot.visible = on and zoom > 0.03
	dot.queue_redraw()
	if cam_w <= 0.0:
		cam.fov = 48.0
		return
	var w := smoothstep(0.0, 1.0, cam_w)
	var d := _aim_dir()
	var right := d.cross(Vector3.UP).normalized()
	var o := Vector3(hero.position.x, hero.position.y + 1.66, hero.position.z)
	var p := o + right * lerpf(0.55, 0.40, zoom) - d * lerpf(1.75, 1.15, zoom) + Vector3.UP * 0.06
	p.y = maxf(p.y, main._cam_floor(p))
	# 어깨 옆에서 보아도 화면의 가운데가 겨눈 곳에 오게 한다
	var goal := o + d * o.distance_to(_bull())
	var q0 := cam.global_basis.get_rotation_quaternion()
	var q1 := Basis.looking_at(goal - p, Vector3.UP).get_rotation_quaternion()
	cam.global_transform = Transform3D(Basis(q0.slerp(q1, w)), cam.position.lerp(p, w))
	cam.fov = lerpf(48.0, lerpf(46.0, 38.0 - 5.0 * power() if clip in ["bow_pull", "bow_hold"] else 35.0, zoom), w) # 세게 당길수록 조금 더 다가간다
	if on: # 끝났을 때 조금만 물러나면 되게 평소의 카메라도 뒤에 둔다
		main.cam.yaw += angle_difference(main.cam.yaw, atan2(d.x, d.z) + PI) * (1.0 - exp(-dt * 3.0))
		main.cam.pitch = lerpf(main.cam.pitch, 0.12, 1.0 - exp(-dt * 3.0))
