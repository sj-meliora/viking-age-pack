class_name Sailing
extends RefCounted
# 돛과 항해 (#79, Claude가 정한 결정). 원해에서만 돛대를 세운다. 집 앞의 배는 돛대를 눕혀 두고 매여 있다.
# - 치수: 길이 7.7 m의 기슬링에 배(1130년 무렵)를 복원한 돛이 천 다섯 폭, 10 m²다. 우리 배는 6 m라서 길이와 폭에 맞춰 줄였다.
#   폭 2.9 m, 높이 2.3 m, 6.7 m². 돛대는 바닥에서 4 m다. 출처와 셈은 wiki/game/sailing.md에 있다.
# - 돛을 올리면 고물에 앉아 이물을 보고, 오른손으로 키를, 왼손으로 아딧줄을 쥔다. 내리면 다시 가운데에 앉아 노를 잡는다.
# - 조작: 조이스틱의 좌우가 키다. 손을 놓으면 가던 쪽으로 계속 간다. 아래로 당기면 줄을 늦춰 천천히 간다.
# - 바람을 등지거나 옆으로 받으면 빠르고, 바람 쪽으로 50도 안으로 들면 돛이 펄럭이며 힘을 잃는다. 활대는 저절로 돌아간다.
# - 바람이 오는 쪽은 돛이 부푼 쪽, 돛대 끝의 긴 깃발, 물결이 가는 쪽으로 보인다.

static var MAST := Vector3(0.0, 0.06, 0.50) # 돛대의 밑 (배의 좌표: x, y 위, z 이물 쪽)
static var TOP := 4.02
static var SPAN := 2.90  # 돛의 폭 (m)
static var DROP := 2.30  # 돛의 높이
static var YARD := 1.55  # 활대의 반길이
static var HIGH := 3.72  # 올린 활대의 높이
static var RAKE := 0.07  # 활대가 돛대에서 이물 쪽으로 떨어진 거리
static var BELLY := 0.62 # 다 부푼 돛의 깊이 (m)
static var LAID := Vector3(-0.42, 0.335, 0.35) # 내린 활대의 가운데. 가로대 위에 길이로 눕힌다
const BRACE := 62.0 # 활대가 도는 가장 큰 각 (도)
static var VMAX := 4.2   # 보통 바람(breeze 0.72)에서 가장 빠른 빠르기 (m/s, 과장하기 전. 화면에서는 boat_ride.gd의 boost배)
static var GAIN := 0.28  # 돛이 배를 그 빠르기로 끌고 가는 세기 (1/초)
const AIR := 9.0    # breeze가 1일 때의 바람 (m/s)
const DRIVE := [[0.0, 0.84], [35.0, 0.95], [70.0, 1.0], [95.0, 0.86], [115.0, 0.52], [130.0, 0.12], [142.0, 0.0], [180.0, -0.06]] # 바람에서 벗어난 각(0은 등진 바람)과 배를 미는 몫
const HOIST := 2.8  # 올리는 데 걸리는 시간 (초)
const LOWER := 2.2
const DIP := 0.32   # 자리를 옮기는 동안 어두워지는 시간
const RUDDER := deg_to_rad(26.0)
static var TURN := 0.09  # 1 m/s마다 뱃머리가 도는 각 (rad/s)
static var HEEL := 6.5   # 옆바람에 기우는 각 (도)
static var EYE := Vector3(0.0, 1.72, -0.10) # 카메라가 보는 곳
static var DIST := 7.4
static var BACK := 0.0 # 겨울의 큰 파도에서 카메라를 더 물리는 거리 (m)
const SIDE := 0.46  # 카메라가 바람이 오는 쪽으로 비켜 서는 각 (rad). 바로 뒤에서는 돛이 가는 곳을 가린다
static var SHAFT := Vector3(-0.655, 0.76, -1.75) # 키의 축
const GRIP := Vector3(0.315, -0.07, 0.62)   # 축에서 키의 손잡이까지
const SEGS := 7     # 줄 하나의 마디
# 배마다 다른 값 (#64). 위의 치수와 아래의 값은 낚싯배의 것이고, 레이드 배는 raidship.gd가 바꿔 넣는다
static var SHIFT := Vector3.ZERO # 키잡이의 자리와 키를 낚싯배에서 옮긴 만큼
static var THICK := 1.0   # 나무와 줄의 굵기의 배율
static var CLOTHS := 5    # 돛의 천의 폭 수
static var DYE := []       # [빛깔 둘, 한 빛깔이 이어지는 폭 수]. 비우면 물들이지 않은 양털이다
static var OWN_MAST := true # 배의 모형에 돛대가 없으면 여기서 세운다
static var STAYS := {"fore": Vector3(0.0, 1.02, 2.90), "side": [Vector3(0.795, 0.43, 0.10), Vector3(0.770, 0.44, 0.78)],
	"halyard": Vector3(-0.60, 0.40, -0.02), "sheet": Vector3(0.735, 0.47, -0.98), "tack": Vector3(0.62, 0.50, 1.72), "brace": Vector3(0.60, 0.50, -1.78)}
static var RUDDER_MESH: Mesh = null # 배의 모형에 든 키의 날

var ride
var world: World
var root: Node3D
var yard: Node3D
var sail: MeshInstance3D
var roll: MeshInstance3D
var pennant: MeshInstance3D
var helm: Node3D
var lines: MeshInstance3D
var sail_mat: ShaderMaterial
var line_mat: ShaderMaterial
var phase := ""    # "" 노 | board 고물로 옮긴다 | up 돛을 올렸다 | lower 내린다 | leave 가운데로 옮긴다
var t := 0.0
var hoist := 0.0   # 올린 몫
var aft := false   # 고물에 앉아 있다
var dark := 0.0
var trim := 0.0    # 활대가 돌아간 각. 양수면 돛이 +x 쪽을 본다
var fill := 0.0    # 부푼 정도
var luff := 0.0    # 펄럭이는 정도
var rudder := 0.0
var ease_ := 0.0   # 줄을 늦춘 몫
var list_ := 0.0   # 옆으로 기운 각 (rad)
var course := 0.0  # 바람이 가는 쪽을 뱃머리에서 잰 각: 0이면 등진 바람, 양수면 +x 쪽으로 분다
var eye_k := 0.0   # 카메라가 돛에 맞춘 자리로 옮긴 몫
var clock := 0.0
var _side := 1.0
var _dist := 0.0
var _stall := 0.0
var _iron := false # 바람을 마주하고 멈췄다
var _said := 99.0
var ends := PackedVector4Array() # 줄마다 두 끝: xyz와 늘어진 정도(앞), 굵기(뒤)

func setup(r) -> void:
	ride = r
	world = r.world

# ---------------------------------------------------------------- 만들기

func _build() -> void:
	var boat: Node3D = world.yard.boats[0][0]
	root = Node3D.new()
	boat.add_child(root)
	var wood: Material = world.yard.mats.get("fresh", world.yard.mats.wood)
	# 사람이 탄 배의 활대에서는 겨울의 눈을 털어 낸다 (boat_ride.gd의 _sweep과 같이). 배를 만든 뒤에 계절을 바꿔도 눈이 앉지 않게 늘 따로 둔다
	wood = wood.duplicate()
	wood.next_pass = null
	# 돛대: 위로 갈수록 가늘다
	if OWN_MAST: _spar(root, [[0.0, 0.052], [1.2, 0.050], [2.8, 0.043], [TOP - MAST.y - 0.12, 0.032], [TOP - MAST.y, 0.036]], wood, MAST, Basis())
	# 활대와 돛
	yard = Node3D.new()
	root.add_child(yard)
	_spar(yard, [[-YARD, 0.020 * THICK], [-YARD * 0.5, 0.032 * THICK], [0.0, 0.037 * THICK], [YARD * 0.5, 0.032 * THICK], [YARD, 0.020 * THICK]], wood, Vector3.ZERO, Basis(Vector3.BACK, -PI / 2.0))
	sail_mat = world._shader_mat("res://shaders/sail.gdshader")
	sail_mat.set_shader_parameter("size", Vector2(SPAN, DROP))
	sail_mat.set_shader_parameter("cloths", float(CLOTHS))
	if not DYE.is_empty():
		sail_mat.set_shader_parameter("wool_a", DYE[0])
		sail_mat.set_shader_parameter("wool_b", DYE[1])
		sail_mat.set_shader_parameter("band", float(DYE[2]))
	sail = _sheet(yard, 36, 26, sail_mat)
	sail.custom_aabb = AABB(Vector3(-SPAN * 0.6, -DROP * 1.18, -BELLY * 1.5), Vector3(SPAN * 1.2, DROP * 1.32, BELLY * 3.2))
	roll = _spar(yard, [[-SPAN * 0.5, 0.030 * THICK], [-SPAN * 0.46, 0.070 * THICK], [-SPAN * 0.17, 0.082 * THICK], [SPAN * 0.02, 0.074 * THICK], [SPAN * 0.21, 0.084 * THICK], [SPAN * 0.46, 0.068 * THICK], [SPAN * 0.5, 0.030 * THICK]], _wool(), Vector3(0, -0.055, 0.0), Basis(Vector3.BACK, -PI / 2.0))
	# 깃발: 돛대 끝에서 바람을 따라 흐른다
	var pm: ShaderMaterial = world._shader_mat("res://shaders/pennant.gdshader")
	pennant = _sheet(root, 18, 2, pm)
	pennant.position = Vector3(MAST.x, TOP - 0.06, MAST.z)
	pennant.custom_aabb = AABB(Vector3(-1, -0.6, -1), Vector3(2, 1.2, 2))
	# 키: 오른쪽 뱃전의 뒤에 단다
	helm = Node3D.new()
	root.add_child(helm)
	helm.position = SHAFT + SHIFT
	if RUDDER_MESH == null: _spar(helm, [[-1.02, 0.018], [-0.60, 0.030], [0.0, 0.028], [0.05, 0.024]], wood, Vector3.ZERO, Basis())
	var tiller := GRIP * 1.08
	var ty := tiller.normalized()
	var tx := ty.cross(Vector3.UP).normalized()
	_spar(helm, [[0.0, 0.017], [tiller.length() * 0.6, 0.015], [tiller.length(), 0.018]], wood, Vector3.ZERO, Basis(tx, ty, tx.cross(ty)))
	var blade := MeshInstance3D.new()
	blade.mesh = _blade() if RUDDER_MESH == null else RUDDER_MESH
	blade.material_override = wood if RUDDER_MESH == null else world.yard.mats.get("hull", wood)
	helm.add_child(blade)
	# 줄
	line_mat = world._shader_mat("res://shaders/rigging.gdshader")
	ends.resize(32)
	var vs := PackedVector3Array()
	var uv := PackedVector2Array()
	var uv2 := PackedVector2Array()
	var ix := PackedInt32Array()
	for i in 16:
		for j in SEGS + 1:
			for e in [-1.0, 1.0]:
				vs.append(Vector3(i, j, e))
				uv.append(Vector2(float(j) / SEGS, e))
				uv2.append(Vector2(i, 0))
			if j > 0:
				var n := vs.size()
				ix.append_array([n - 4, n - 3, n - 2, n - 3, n - 1, n - 2])
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = vs
	arr[Mesh.ARRAY_TEX_UV] = uv
	arr[Mesh.ARRAY_TEX_UV2] = uv2
	arr[Mesh.ARRAY_INDEX] = ix
	var am := ArrayMesh.new()
	am.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	lines = MeshInstance3D.new()
	lines.mesh = am
	lines.material_override = line_mat
	lines.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	lines.custom_aabb = AABB(Vector3(-SPAN, -0.5, -TOP * 1.2), Vector3(SPAN * 2.0, TOP + 1.5, TOP * 2.4))
	root.add_child(lines)

func _wool() -> Material:
	var m := StandardMaterial3D.new()
	m.albedo_color = Color(0.44, 0.375, 0.285)
	m.roughness = 0.95
	m.metallic_specular = 0.12
	return m

# 둥근 나무: 축을 따라 [자리, 반지름]. 로컬 y가 축이다
func _spar(to: Node3D, prof: Array, mat: Material, at: Vector3, b: Basis) -> MeshInstance3D:
	const K := 10
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for i in prof.size():
		for k in K + 1:
			var a := TAU * k / K
			st.set_uv(Vector2(0.37 + 0.045 * k, float(prof[i][0]) / 4.0))
			st.set_color(Color(0.50, 0.50, 0.50))
			st.set_normal(Vector3(cos(a), 0, sin(a)))
			st.set_tangent(Plane(Vector3(-sin(a), 0, cos(a)), 1.0))
			st.add_vertex(Vector3(cos(a) * float(prof[i][1]), prof[i][0], sin(a) * float(prof[i][1])))
	for i in prof.size() - 1:
		for k in K:
			var o := i * (K + 1) + k
			for q in [o, o + 1, o + K + 1, o + 1, o + K + 2, o + K + 1]: st.add_index(q)
	for end in [0, prof.size() - 1]: # 두 끝을 막는다
		var o: int = end * (K + 1)
		for k in range(1, K - 1):
			for q in ([o, o + k + 1, o + k] if end == 0 else [o, o + k, o + k + 1]): st.add_index(q)
	var mi := MeshInstance3D.new()
	mi.mesh = st.commit()
	mi.material_override = mat
	mi.transform = Transform3D(b, at)
	to.add_child(mi)
	return mi

# 셰이더가 모양을 정하는 천: UV로만 이루어진 그물
func _sheet(to: Node3D, nu: int, nv: int, mat: Material) -> MeshInstance3D:
	var vs := PackedVector3Array()
	var uv := PackedVector2Array()
	var ns := PackedVector3Array()
	var ix := PackedInt32Array()
	for j in nv + 1:
		for i in nu + 1:
			uv.append(Vector2(float(i) / nu, float(j) / nv))
			vs.append(Vector3(float(i) / nu, float(j) / nv, 0))
			ns.append(Vector3.BACK)
			if i > 0 and j > 0:
				var n := j * (nu + 1) + i
				ix.append_array([n - nu - 2, n - nu - 1, n - 1, n - nu - 1, n, n - 1])
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = vs
	arr[Mesh.ARRAY_NORMAL] = ns
	arr[Mesh.ARRAY_TEX_UV] = uv
	arr[Mesh.ARRAY_INDEX] = ix
	var am := ArrayMesh.new()
	am.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	var mi := MeshInstance3D.new()
	mi.mesh = am
	mi.material_override = mat
	to.add_child(mi)
	return mi

# 키의 날: 뒤로 넓고 아래가 둥글다. 로컬 y가 축이고 -z가 고물 쪽이다
func _blade() -> Mesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var prof := [[-0.52, 0.03], [-0.66, 0.11], [-0.86, 0.185], [-1.06, 0.215], [-1.18, 0.19], [-1.25, 0.10]] # 높이, 뒤로 나온 폭
	for sd in [1.0, -1.0]:
		for i in prof.size() - 1:
			var a := Vector3(0.017 * sd, prof[i][0], 0.045)
			var b := Vector3(0.017 * sd, prof[i + 1][0], 0.045)
			var c := Vector3(0.008 * sd, prof[i + 1][0], -float(prof[i + 1][1]))
			var d := Vector3(0.008 * sd, prof[i][0], -float(prof[i][1]))
			for q in ([a, b, c, a, c, d] if sd < 0.0 else [a, c, b, a, d, c]):
				st.set_normal(Vector3(sd, 0, 0))
				st.set_tangent(Plane(Vector3(0, 0, 1), 1.0))
				st.set_color(Color(0.52, 0.52, 0.52))
				st.set_uv(Vector2(0.2 + q.z / 1.6, q.y / 4.0))
				st.add_vertex(q)
	return st.commit()

# ---------------------------------------------------------------- 조작

func on() -> bool:
	return phase != ""

func can() -> bool:
	return phase == "" and not ride.going and not ride.fish.busy()

# 원해에 들어오면 돛대가 서 있고 돛은 내려져 있다
func rig() -> void:
	if root == null: _build()
	root.visible = true
	_reset()

func strike() -> void:
	_reset()
	if root != null: root.visible = false

# 돛대와 돛을 허문다. 배를 바꾸면 치수가 달라지므로 다음에 탈 때 새로 만든다 (#64)
func scrap() -> void:
	strike()
	if root != null: root.queue_free()
	root = null

func _reset() -> void:
	phase = ""
	t = 0.0
	hoist = 0.0
	aft = false
	dark = 0.0
	fill = 0.0
	luff = 0.0
	rudder = 0.0
	list_ = 0.0
	eye_k = 0.0
	trim = 0.0
	_dist = 0.0
	_iron = false

func start() -> void:
	if phase != "": return
	_to("board")
	if ride.crew == null: return
	_take() # 키잡이는 처음부터 고물에 있다
	t = DIP

# 여럿이 젓는 배에 오르면 고물에 앉는다 (#64)
func man() -> void:
	aft = true
	eye_k = 1.0

func stop() -> void:
	if phase == "up": _to("lower")

func _to(p: String) -> void:
	phase = p
	t = 0.0

# ---------------------------------------------------------------- 바람

# 배에서 본 바람: 가는 쪽(x, z)과 빠르기
func wind() -> Vector2:
	return Sea.WIND.normalized() * AIR * ride.main.sea.breeze

func _local(w: Vector2) -> Vector2:
	var c := cos(ride.yaw)
	var s := sin(ride.yaw)
	return Vector2(w.x * c - w.y * s, w.x * s + w.y * c)

static func drive(deg: float) -> float:
	for i in range(1, DRIVE.size()):
		if deg <= float(DRIVE[i][0]):
			var a: Array = DRIVE[i - 1]
			var b: Array = DRIVE[i]
			var k := (deg - float(a[0])) / (float(b[0]) - float(a[0]))
			return lerpf(a[1], b[1], smoothstep(0.0, 1.0, k))
	return float(DRIVE[-1][1])

# 돛을 단 동안의 한 걸음. 배의 빠르기와 도는 각을 바꾼다
func step(dt: float, stick: Dictionary) -> void:
	clock += dt
	_said += dt
	var w := _local(wind())
	course = atan2(w.x, w.y)
	t += dt
	dark = 0.0
	match phase:
		"board":
			dark = smoothstep(0.0, DIP, t)
			if t >= DIP:
				_take()
				dark = 1.0
		"up":
			dark = 1.0 - smoothstep(0.0, DIP, t)
			hoist = move_toward(hoist, _full(), dt / HOIST)
		"lower":
			hoist = move_toward(hoist, 0.0, dt / LOWER)
			if hoist <= 0.0: _to("leave" if ride.crew == null else "")
		"leave":
			dark = smoothstep(0.0, DIP, t) if aft else 1.0 - smoothstep(0.0, DIP, t)
			if aft and t >= DIP:
				aft = false
				t = 0.0
			elif not aft and t >= DIP: phase = ""
	eye_k = move_toward(eye_k, 1.0 if phase in ["up", "lower"] or ride.crew != null else 0.0, dt / (0.05 if dark > 0.9 else 1.6))
	if _dist > 0.0 and phase == "up" and t < 1.0: ride.main.cam.dist = maxf(ride.main.cam.dist, lerpf(_dist, DIST, eye_k))
	if _dist > 0.0 and not aft and phase == "leave" and t == 0.0: ride.main.cam.dist = _dist

func _take() -> void:
	aft = true
	trim = clampf(course * 0.55, -deg_to_rad(BRACE), deg_to_rad(BRACE))
	_side = 1.0 if course >= 0.0 else -1.0
	_dist = ride.main.cam.dist
	_to("up")

# 센 바람에서는 활대를 낮춰 돛을 줄인다 (Claude가 정한 결정). 올릴 높이의 몫을 돌려준다
var reef := 0.0
const GALE := 1.30
func _full() -> float:
	return lerpf(1.0, 0.78, reef)

# 배를 끌고 돌린다. boat_ride.gd의 _steer 대신 부른다
func sail_on(dt: float, stick: Dictionary) -> void:
	var m := clampf(float(stick.get("m", 0.0)), 0.0, 1.0)
	var sx := clampf(float(stick.get("x", 0.0)), -1.0, 1.0) if m > 0.05 else 0.0
	var sy := clampf(float(stick.get("y", 0.0)), 0.0, 1.0) if m > 0.05 else 0.0
	sx = signf(sx) * smoothstep(0.08, 1.0, absf(sx)) # 위아래로 밀 때 손가락이 조금 기울어도 키가 움직이지 않는다
	var held := phase in ["up", "lower"]
	rudder = lerpf(rudder, sx if held else 0.0, 1.0 - exp(-dt / 0.35))
	ease_ = lerpf(ease_, smoothstep(0.35, 0.95, sy), 1.0 - exp(-dt / 0.5))
	var deg := rad_to_deg(absf(course))
	var gale := minf(ride.main.sea.breeze / 0.72, GALE) # 더 센 바람에서는 돛을 줄이므로 더 빨라지지 않는다
	reef = lerpf(reef, smoothstep(1.15, 1.65, ride.main.sea.breeze), 1.0 - exp(-dt / 5.0))
	var set_ := smoothstep(0.55, 1.0, hoist / _full())
	var push := drive(deg) * (1.0 - 0.85 * ease_) * set_
	var fwd := Vector2(sin(ride.yaw), cos(ride.yaw))
	var v: float = ride.vel.dot(fwd)
	var side: Vector2 = ride.vel - fwd * v
	var want: float = VMAX * push * gale * ride.boost
	# 돛은 배를 그 빠르기까지 끌고, 물은 노를 저을 때와 같이 막는다
	if set_ > 0.0 and absf(want) > absf(v) * 0.2: v += (want - v) * GAIN * (1.0 if want > v else 0.55) * dt
	else: v = ride.resist(v, ride.drag(), dt)
	var lee := Vector2(cos(ride.yaw), -sin(ride.yaw)) * signf(course) * 0.05 * absf(v) * absf(sin(course)) # 바람에 옆으로 조금 밀린다
	side = side.lerp(lee, 1.0 - exp(-ride.SLIDE * dt))
	ride.vel = fwd * v + side
	ride.v = v
	# 키는 물이 흘러야 듣는다. 멈춘 배도 키를 노처럼 저어 조금은 돌린다
	var bite := TURN * minf(absf(v) / ride.boost, 3.2) + 0.06
	var spin := -rudder * bite
	# 바람을 마주한 배는 이물이 바람에 밀려, 돛이 다시 힘을 받을 때까지 돌아간다
	if absf(sx) > 0.1 or deg < 98.0: _iron = false
	elif push < 0.04 and ease_ < 0.3 and set_ > 0.5 and absf(v) < 0.8 * ride.boost: _iron = true
	if _iron: spin += signf(course) * 0.12
	ride.turn += (spin - ride.turn) * (1.0 - exp(-dt / 0.7))
	list_ = lerpf(list_, deg_to_rad(HEEL) * gale * sin(course) * clampf(fill, 0.0, 1.0) * set_, 1.0 - exp(-dt / 0.9))
	# 돛의 모양
	var ap: Vector2 = _local(wind() - ride.vel * 0.6 / ride.boost) # 과장한 빠르기를 그대로 빼면 배가 바람보다 빨라서 돛이 뒤집힌다
	var blow := atan2(ap.x, ap.y)
	var to := clampf(blow * 0.55, -deg_to_rad(BRACE), deg_to_rad(BRACE))
	trim = lerpf(trim, to, 1.0 - exp(-dt / 0.8))
	var face := cos(blow - trim) # 바람이 돛의 뒤에서 드는 몫
	fill = lerpf(fill, clampf(smoothstep(0.02, 0.45, face) * (1.0 - 0.55 * ease_) * lerpf(0.72, 1.06, clampf(gale - 0.5, 0.0, 1.0)), 0.0, 1.1), 1.0 - exp(-dt / 0.5))
	luff = lerpf(luff, maxf(1.0 - smoothstep(0.05, 0.42, face), ease_ * 0.55), 1.0 - exp(-dt / 0.4))
	# 바람을 거스르면 한 번 알린다
	_stall = _stall + dt if push < 0.08 and ease_ < 0.3 and set_ > 0.9 else 0.0
	if _stall > 3.0 and _said > 60.0:
		_said = 0.0
		ride.main.show_toast("맞바람에는 돛이 힘을 잃습니다. 뱃머리를 돌리거나 돛을 내려야 합니다.")
	# 화면은 바람이 오는 쪽으로 조금 비켜 선다. 돛에 가리지 않고 가는 곳이 보인다
	if signf(course) != _side and absf(course) > 0.35 and absf(course) < 2.8: _side = signf(course)

func cam_off() -> float:
	return SIDE * _side * eye_k * smoothstep(0.0, 0.5, hoist) # 돛을 내리고 노를 저을 때에는 바로 뒤에 선다. 비켜 서면 스틱을 곧게 밀어도 배가 그쪽으로 끝없이 돈다

# ---------------------------------------------------------------- 자세와 그리기

# 고물에 앉은 자리: 배의 좌표를 돌려, 노 젓는 자리와 같은 식을 쓴다
func seat() -> Transform3D:
	var s: Array = world.yard.boat_info.seats[2]
	var r: Vector3 = ride.row.seat
	return Transform3D(Basis(Vector3.UP, PI), Vector3(0.0, float(s[1]) - r.y, float(s[2]) + r.z) + SHIFT)

# 두 손이 갈 자리(월드)와 윗몸. rowing.gd의 _sit이 읽는다
func pose(tf: Transform3D) -> Dictionary:
	var g := _tiller()
	var s: Array = world.yard.boat_info.seats[2]
	var lead := SHIFT + Vector3(0.235, 0.62, -1.02) + Vector3(0, 0.02 * sin(clock * 1.3), -0.05 * ease_)
	var lee := 1.0 if course >= 0.0 else -1.0
	var cleat := _cleat(lee)
	return {"hold": [[tf * g, tf.basis * (SHAFT + SHIFT - g).normalized()], [tf * lead, tf.basis * (cleat - lead).normalized()]],
		"lean": deg_to_rad(7.0), "twist": -rudder * 0.10, "tilt": -list_ * 0.8, "feet": 0.0, "floor": ride.row.seat.y - float(s[1]),
		"look": Vector2(clampf(-rudder * 0.35, -0.4, 0.4), -0.10)}

func _tiller() -> Vector3:
	return SHAFT + SHIFT + Basis(Vector3.UP, rudder * RUDDER) * GRIP

func _cleat(sd: float) -> Vector3:
	return Vector3(STAYS.sheet.x * sd, STAYS.sheet.y, STAYS.sheet.z)

# 활대의 자리: 올렸을 때(1)는 돛대 앞에 가로로, 내렸을 때(0)는 왼쪽에 길이로 눕는다. 돛대를 지나지 않게 옆으로 비키며 돈다
func _yard_at(k: float) -> Transform3D:
	var up := smoothstep(0.0, 1.0, clampf((k - 0.34) / 0.66, 0.0, 1.0))
	var q := smoothstep(0.0, 1.0, clampf(k / 0.40, 0.0, 1.0)) # 눕힌 데서 가로로 도는 몫
	var a := lerpf(-PI / 2.0, trim * up, q)
	var n := Vector3(sin(a), 0, cos(a))
	var along := Vector3(cos(a), 0, -sin(a))
	var gap := lerpf(absf(LAID.x), RAKE, q)
	var y := lerpf(lerpf(LAID.y, TOP * 0.353, q), HIGH, up)
	var c := Vector3(MAST.x, y, MAST.z) + n * gap + along * (LAID.z - MAST.z) * (1.0 - q)
	return Transform3D(Basis(along, Vector3.UP, n), c)

# 펼친 몫: 활대가 가로로 선 뒤에 아래로 풀린다
func spread() -> float:
	return smoothstep(0.42, 1.0, hoist)

# 돛의 겉면의 한 점 (활대의 좌표). sail.gdshader의 place와 같은 식이다. 시험과 줄의 끝이 읽는다
func surface(uv: Vector2) -> Vector3:
	var u := uv.x * 2.0 - 1.0
	var v := uv.y
	var p := 1.0 - u * u
	var q := 2.0 * v * (1.0 - 0.55 * v)
	var b := BELLY * fill
	var z := b * (p * q + 0.24 * (1.0 - p) * sin(PI * v))
	var shake := 0.16 * luff + 0.006
	z += shake * smoothstep(0.0, 0.35, v) * (0.35 + 0.65 * absf(u)) * (sin(clock * 9.0 + u * 5.0 + v * 6.5) * 0.6 + sin(clock * 14.3 - u * 7.0 + v * 4.0) * 0.4)
	return Vector3(u * 0.5 * SPAN * lerpf(1.0, 1.03, v) * (1.0 - 0.035 * fill * sin(PI * v)), -v * DROP * spread() + 0.20 * p * v * v * v * fill, z)

func draw(dt: float, tf: Transform3D) -> void:
	if root == null or not root.visible: return
	if phase == "": clock += dt
	var yt := _yard_at(hoist)
	yard.transform = yt
	var s := spread()
	sail.visible = s > 0.02
	for q in [["fill", fill], ["luff", luff], ["clock", clock], ["spread", s], ["belly", BELLY]]: sail_mat.set_shader_parameter(q[0], q[1])
	var fat := sqrt(clampf(1.0 - s, 0.0, 1.0))
	roll.visible = fat > 0.08
	roll.scale = Vector3(fat, 1.0, fat)
	helm.visible = aft
	helm.basis = Basis(Vector3.UP, rudder * RUDDER)
	# 깃발은 배에서 본 바람을 따라 흐르고, 바람이 약하면 처진다
	var ap: Vector2 = _local(wind() - ride.vel)
	var a := atan2(ap.x, ap.y) + 0.10 * sin(clock * 1.9) + 0.06 * sin(clock * 4.3)
	pennant.basis = Basis(Vector3(sin(a), 0, cos(a)), Vector3.UP, Vector3(-cos(a), 0, sin(a)))
	pennant.material_override.set_shader_parameter("clock", clock)
	pennant.material_override.set_shader_parameter("blow", clampf(ap.length() / 7.0, 0.15, 1.2))
	_ropes(yt, s)

func _rope(i: int, a: Vector3, b: Vector3, sag: float, r: float) -> void:
	ends[i * 2] = Vector4(a.x, a.y, a.z, sag)
	ends[i * 2 + 1] = Vector4(b.x, b.y, b.z, r * sqrt(THICK))

func _ropes(yt: Transform3D, s: float) -> void:
	for i in ends.size(): ends[i] = Vector4.ZERO
	var top := Vector3(MAST.x, TOP - 0.13, MAST.z)
	_rope(0, top, STAYS.fore, 0.03, 0.0085)            # 앞을 당기는 줄
	for sd in [-1.0, 1.0]:                                           # 돛대를 옆에서 잡는 줄
		var i := 1 if sd < 0.0 else 3
		_rope(i, top + Vector3(0.02 * sd, 0, 0), STAYS.side[0] * Vector3(sd, 1, 1), 0.01, 0.0085)
		_rope(i + 1, top + Vector3(0.02 * sd, 0, 0), STAYS.side[1] * Vector3(sd, 1, 1), 0.01, 0.0085)
	_rope(5, top + Vector3(0, 0.02, -0.03), STAYS.halyard, 0.02, 0.0075) # 활대를 올리는 줄
	_rope(6, top + Vector3(0, 0.02, 0.03), yt.origin + Vector3(0, 0.03, 0), 0.0, 0.0085)
	if s > 0.05:
		for sd in [-1.0, 1.0]:
			var i := 7 if sd < 0.0 else 10
			var c := yt * surface(Vector2(0.5 + 0.5 * sd, 1.0)) # 돛의 아래 모서리
			var back := _cleat(sd)
			var fore: Vector3 = STAYS.tack * Vector3(sd, 1, 1)
			var slack := smoothstep(-0.1, 0.5, trim * -sd) # 바람이 오는 쪽의 모서리는 앞으로 당기고, 반대쪽은 뒤로 당긴다
			_rope(i, c, back, lerpf(0.02, 0.32, maxf(slack, luff * 0.6)), 0.0070)
			_rope(i + 1, c, fore, lerpf(0.30, 0.02, slack * (1.0 - luff * 0.5)), 0.0065)
			var arm := yt * Vector3(YARD * 0.97 * sd, 0, 0)
			_rope(i + 2, arm, STAYS.brace * Vector3(sd, 1, 1), 0.07, 0.0060)
	if aft: # 왼손에 쥔 아딧줄
		var lee := 1.0 if course >= 0.0 else -1.0
		var h: Vector3 = root.global_transform.affine_inverse() * (ride.row.grip[1] as Vector3)
		_rope(13, _cleat(lee), h, 0.05, 0.0070)
		_rope(14, h, SHIFT + Vector3(0.20, 0.075, -1.02), 0.06, 0.0070)
	line_mat.set_shader_parameter("ends", ends)
