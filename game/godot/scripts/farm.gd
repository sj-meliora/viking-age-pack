class_name Farm
extends Node3D
# 농장의 울타리와 길 (#18). 자리는 pipeline/structures/farm_layout.py가 정해서 data/farm.json과
# assets/farm/farm_ground.png에 적고, 모양은 pipeline/structures/wattle.py가 만든 assets/farm/wattle.glb에서 가져온다.
#
# 울타리는 2.4 m 칸을 이어 세운다. 카메라 가까이의 칸은 가지 하나하나의 메시(928 삼각형)로, 먼 칸은 옆에서 구운 그림
# 한 장(44 삼각형)으로 그린다. 그림자는 거리와 상관없이 늘 그림 한 장으로 드리워서, 칸이 바뀔 때 그림자가 튀지 않는다.
# (Claude가 정한 결정)

const NEAR := 13.0 # 카메라에서 이 거리(m) 안의 칸은 메시로 그린다
const WALL_R := 0.07 # 울타리의 두께의 반 (길 막기)
const VARIANTS := ["a", "b", "c", "d"]
const GROUPS := 2 # 마당의 울타리와 밭의 울타리를 따로 묶어서, 화면 밖의 묶음을 그리지 않는다
const SPLIT_X := 56.0

var w: World
var info := {}
var withy: ShaderMaterial # 껍질이 붙은 가지의 재질 (건초더미의 장대도 쓴다)
var mats := [] # 울타리의 재질 (시험용 값과 밝기를 바꿀 때 쓴다)
var _img: Image # 땅에 칠하는 그림: R 길, G 갈아엎은 흙, B 울타리 밑
var _rect := Vector4()
var _meshes := {}
var _items := [] # 칸마다 [Transform3D, Color, 변형, 가운데 (x, z)]
var _near: Array[MultiMesh] = []
var _far: Array[MultiMesh] = []
var _cam := Vector2(INF, INF)
var near_count := 0

func load_data(world: World) -> bool:
	w = world
	if not FileAccess.file_exists("res://data/farm.json"): return false
	info = JSON.parse_string(FileAccess.get_file_as_string("res://data/farm.json"))
	var sp: Dictionary = w.terrain.splat
	_rect = Vector4(sp.x0, sp.z0, sp.w, sp.h)
	_img = (ground_tex() as Texture2D).get_image()
	return true

func ground_tex() -> Texture2D:
	return load("res://assets/farm/farm_ground.png")

func _at(x: float, z: float) -> Color:
	if _img == null: return Color(0, 0, 0)
	var i := int((x - _rect.x) / _rect.z * _img.get_width())
	var j := int((z - _rect.y) / _rect.w * _img.get_height())
	if i < 0 or j < 0 or i >= _img.get_width() or j >= _img.get_height(): return Color(0, 0, 0)
	return _img.get_pixel(i, j)

# 풀이 남는 비율(0~1). 길에서는 밟혀서 거의 없고, 갈아엎은 흙에는 없다.
func grass_keep(x: float, z: float) -> float:
	if _under_yard(x, z): return 0.0
	for pl in info.get("plots", []): # 돼지가 파헤친 우리 안에는 싹이 남지 않는다
		if pl.name == "pigsty" and x > pl.rect[0] + 0.4 and z > pl.rect[1] + 0.4 and x < pl.rect[2] - 0.4 and z < pl.rect[3] - 0.4: return 0.0
	var c := _at(x, z)
	var u := (1.0 - c.r) * 3.0 # 길 가운데 0, 가장자리 1
	return lerpf(0.05, 1.0, smoothstep(0.62, 1.2, u)) * (1.0 - smoothstep(0.1, 0.6, c.g) * 0.98)

# 우물의 속과 창고, 움막의 밑, 장작더미 밑에는 풀이 나지 않는다 (scripts/yard.gd, #20)
func _under_yard(x: float, z: float) -> bool:
	for o in w.yard.footprints:
		var l: Vector2 = (Vector2(x, z) - o[0]).rotated(o[1])
		if absf(l.x) < o[2].x and absf(l.y) < o[2].y: return true
	return false

# 길의 가운데에 밟히지 않은 풀이 남는 구간 (terrain.gdshader의 path_strip과 같은 식, #31)
func path_grass(x: float, z: float) -> float:
	var u := (1.0 - _at(x, z).r) * 3.0
	if u > 0.34: return 0.0
	var s := smoothstep(0.0, 0.55, sin(x * 0.23 + 1.3) * sin(z * 0.19 + 0.4) + 0.35 * sin((x + z) * 0.41))
	return 0.6 * s * (1.0 - smoothstep(0.10, 0.34, u))

# 풀의 키의 배율: 길가의 풀은 밟혀서 짧다
func grass_height(x: float, z: float) -> float:
	return lerpf(0.5, 1.0, smoothstep(1.0, 2.4, (1.0 - _at(x, z).r) * 3.0)) * lerpf(1.0, 0.42, mown(x, z))

# 꼴을 벤 풀밭(1)인지: 건초더미 둘레는 낫으로 베어서 풀이 짧다. 가장자리는 낫질이 끊긴 자리라 들쭉날쭉하다 (#19)
func mown(x: float, z: float) -> float:
	var m: Array = info.get("meadow", [])
	if m.is_empty(): return 0.0
	var d := Vector2((x - float(m[0])) / float(m[2]), (z - float(m[1])) / float(m[3]))
	var a := d.angle()
	return 1.0 - smoothstep(0.90, 1.0, d.length() + 0.07 * sin(a * 5.0 + 1.0) + 0.04 * sin(a * 11.0))

# 울타리 밑의 풀: 낫도 짐승의 입도 닿지 않아서 무성하다 (references/work-livestock.jpg). 풀 덩어리(size m)마다 나눠 준다.
func edge_tufts(size: float, x0: float, z0: float) -> Dictionary:
	var out := {}
	var r := RandomNumberGenerator.new()
	r.seed = 1805
	for p in info.get("panels", []):
		var a := Vector2(p[0], p[1])
		var b := Vector2(p[2], p[3])
		var n := Vector2(-(b - a).y, (b - a).x).normalized()
		for i in int(a.distance_to(b) * 5.0):
			var q := a.lerp(b, r.randf()) + n * r.randf_range(0.06, 0.34) * (1.0 if r.randf() < 0.5 else -1.0)
			var s := r.randf_range(0.8, 1.3)
			var hk := r.randf_range(0.8, 1.7)
			var yaw := r.randf() * TAU
			var cd := r.randf()
			if grass_keep(q.x, q.y) < 0.7 or w.grass_density(q.x, q.y) < 0.4: continue
			var key := Vector2i(floori((q.x - x0) / size), floori((q.y - z0) / size))
			if not out.has(key): out[key] = []
			out[key].append([Transform3D(Basis(Vector3.UP, yaw).scaled(Vector3(s, s * hk, s)), Vector3(q.x, w.height(q.x, q.y), q.y)), cd])
	return out

func _material(tex_from: Mesh, surface: int, card: bool) -> ShaderMaterial:
	var src := tex_from.surface_get_material(surface) as BaseMaterial3D
	var m := ShaderMaterial.new()
	var sh: Shader = load("res://shaders/wattle.gdshader")
	if card:
		var s := Shader.new()
		s.code = sh.code.replace("shader_type spatial;", "shader_type spatial;\n#define CARD")
		sh = s
	m.shader = sh
	m.set_shader_parameter("color_tex", src.albedo_texture)
	m.set_shader_parameter("normal_tex", src.normal_texture)
	mats.append(m)
	return m

# 두 끝 a, b를 잇는 칸의 자리. 칸은 땅의 비탈을 따라 평행사변형으로 기울고, 말뚝은 곧게 선다.
func _panel_tf(a: Vector2, b: Vector2) -> Transform3D:
	var pa := Vector3(a.x, w.height(a.x, a.y), a.y)
	var pb := Vector3(b.x, w.height(b.x, b.y), b.y)
	var d := Vector3(b.x - a.x, 0, b.y - a.y).normalized()
	return Transform3D(Basis((pb - pa) / float(info.panel), Vector3.UP, d.cross(Vector3.UP)), (pa + pb) * 0.5)

func build() -> void:
	if info.is_empty(): return
	var scn: Node = (load("res://assets/farm/wattle.glb") as PackedScene).instantiate()
	for mi in scn.find_children("*", "MeshInstance3D", true, false): _meshes[String(mi.name)] = mi.mesh
	Spinner.toss(scn)
	withy = _material(_meshes["panel_a"], 0, false)
	var card: ShaderMaterial = null
	for v in VARIANTS:
		(_meshes["panel_" + v] as Mesh).surface_set_material(0, withy)
		var fm: Mesh = _meshes["far_" + v]
		for i in fm.get_surface_count():
			var bm := fm.surface_get_material(i) as BaseMaterial3D
			if bm != null and bm.resource_name == "wattle_far":
				if card == null: card = _material(fm, i, true)
				fm.surface_set_material(i, card)
			else:
				fm.surface_set_material(i, withy)
	for k in ["post_end", "gate_leaf"]: (_meshes[k] as Mesh).surface_set_material(0, withy)

	var tone := FastNoiseLite.new()
	tone.seed = 77
	tone.frequency = 0.07
	var count := []
	count.resize(4 * GROUPS)
	count.fill(0)
	for p in info.panels:
		var a := Vector2(p[0], p[1])
		var b := Vector2(p[2], p[3])
		var tf := _panel_tf(b, a) if int(p[5]) == 1 else _panel_tf(a, b)
		var mid := (a + b) * 0.5
		# 오래된 칸과 새로 손본 칸의 빛깔이 울타리를 따라 느리게 바뀐다
		var k := 1.0 + 0.28 * tone.get_noise_2d(mid.x, mid.y)
		var v := int(p[4]) + (4 if mid.x > SPLIT_X else 0)
		_items.append([tf, Color(k, k, k), v, mid])
		count[v] += 1
		w.add_wall({"seg": true, "wall": true, "a": a, "b": b, "r": WALL_R, "fence": true})
	for v in 4 * GROUPS:
		var g := v / 4
		_near.append(_multi(_meshes["panel_" + VARIANTS[v % 4]], count[v], GeometryInstance3D.SHADOW_CASTING_SETTING_OFF, g))
		_far.append(_multi(_meshes["far_" + VARIANTS[v % 4]], count[v], GeometryInstance3D.SHADOW_CASTING_SETTING_OFF, g))
	# 그림자는 네 가지 칸의 차이가 보이지 않으므로 묶음마다 한 가지로 드리운다. 그리기 호출이 줄어든다.
	for g in GROUPS:
		var sm := _multi(_meshes["far_a"], _items.size(), GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY, g)
		var i := 0
		for it in _items:
			if int(it[2]) / 4 != g: continue
			sm.set_instance_transform(i, it[0])
			sm.set_instance_color(i, it[1])
			i += 1
		sm.visible_instance_count = i

	var r := RandomNumberGenerator.new()
	r.seed = 1806
	var pm := _multi(_meshes["post_end"], info.posts.size(), GeometryInstance3D.SHADOW_CASTING_SETTING_ON, -1)
	for i in info.posts.size():
		var q: Array = info.posts[i]
		var s := r.randf_range(0.92, 1.08) * (1.12 if q[2] == "gate" else 1.0)
		pm.set_instance_transform(i, Transform3D(Basis(Vector3.UP, r.randf() * TAU).scaled(Vector3(s, s * r.randf_range(0.94, 1.06), s)),
			Vector3(q[0], w.height(q[0], q[1]), q[1])))
		var k := r.randf_range(0.85, 1.1)
		pm.set_instance_color(i, Color(k, k, k))
		w.add_wall({"seg": true, "a": Vector2(q[0], q[1]), "b": Vector2(q[0], q[1]), "r": 0.09, "fence": true})
	pm.visible_instance_count = info.posts.size()
	for g in info.gates:
		var h := Vector2(g.hinge[0], g.hinge[1])
		var d := Vector2(g.leaf[0], g.leaf[1])
		var mi := MeshInstance3D.new()
		mi.mesh = _meshes["gate_leaf"]
		var dx := Vector3(d.x, 0, d.y)
		var at := h + d * 0.09
		var y := maxf(w.height(at.x, at.y), w.height(at.x + d.x * 1.7, at.y + d.y * 1.7))
		mi.transform = Transform3D(Basis(dx, Vector3.UP, dx.cross(Vector3.UP)), Vector3(at.x, y, at.y))
		w._add("fence", mi)
		w.add_wall({"seg": true, "wall": true, "a": at, "b": h + d * 1.8, "r": 0.05, "fence": true})

func _multi(mesh: Mesh, n: int, shadow: int, group: int) -> MultiMesh:
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_colors = true
	mm.mesh = mesh
	mm.instance_count = n
	mm.visible_instance_count = 0
	var mi := MultiMeshInstance3D.new()
	mi.multimesh = mm
	mi.cast_shadow = shadow
	# 칸은 카메라를 따라 바뀐다. 그려도 될 자리를 처음부터 묶음(마당, 밭, 둘 다)의 범위로 잡는다.
	mi.custom_aabb = [AABB(Vector3(-55, -2, -45), Vector3(245, 20, 75)), AABB(Vector3(-55, -2, -45), Vector3(110, 14, 75)),
		AABB(Vector3(60, -2, -70), Vector3(130, 20, 75))][group + 1]
	w._add("fence", mi)
	return mm

# 카메라가 1 m 넘게 움직이면 가까운 칸과 먼 칸을 다시 나눈다
func update(cam: Vector3, force := false) -> void:
	var c := Vector2(cam.x, cam.z)
	if _items.is_empty() or (not force and c.distance_to(_cam) < 1.0): return
	_cam = c
	var ni := []
	ni.resize(4 * GROUPS)
	ni.fill(0)
	var fi := ni.duplicate()
	for it in _items:
		var v: int = it[2]
		var close: bool = (it[3] as Vector2).distance_to(c) < NEAR
		var mm: MultiMesh = _near[v] if close else _far[v]
		var i: int = ni[v] if close else fi[v]
		mm.set_instance_transform(i, it[0])
		mm.set_instance_color(i, it[1])
		if close: ni[v] += 1
		else: fi[v] += 1
	near_count = 0
	for v in 4 * GROUPS:
		_near[v].visible_instance_count = ni[v]
		_far[v].visible_instance_count = fi[v]
		near_count += ni[v]
