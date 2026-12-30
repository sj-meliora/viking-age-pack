class_name Crops
extends Node3D
# 개울 건너의 밭: 보리와 귀리 (#19). 자리는 pipeline/structures/farm_layout.py가 구운 farm_crops.png(R 보리, G 귀리,
# B 가장자리에서 안쪽으로의 거리 / 2 m)에서 읽고, 줄기와 윗면의 그림은 pipeline/structures/crops.py가 그린다.
#
# 5천 m²의 줄기를 모두 그릴 수 없어서 둘로 나눠 그린다. (Claude가 정한 결정)
# - 윗면(crop_field.gdshader): 밭 전체를 덮는 1 m 격자의 면. 멀리서는 이삭의 높이에 떠서 밭으로 보이고, 카메라 가까이에서는
#   낮게 내려앉아 줄기 사이의 어두운 속이 된다.
# - 줄기(crop.gdshader): 카메라에서 25 m 안에만 세우는 포기. 엇갈린 판 두 장에 줄기 열댓 개를 그린 그림을 붙인다.

const CHUNK := 8.0
const PER_M2 := 10.0
const FAR := 25.0
const SHELL := 24.0

var w: World
var _img: Image
var _rect := Vector4()
var _chunks: Array[MultiMesh] = []
var _nodes: Array[MultiMeshInstance3D] = []
var _centers := PackedVector2Array()
var _counts := PackedInt32Array()
var _cam := Vector2(INF, INF)
var mats := []
var _shells: Array[GeometryInstance3D] = [] # 멀리서 본 밭의 윗면
var _level := 1.0

func _at(x: float, z: float) -> Color:
	var i := int((x - _rect.x) / _rect.z * _img.get_width())
	var j := int((z - _rect.y) / _rect.w * _img.get_height())
	if i < 0 or j < 0 or i >= _img.get_width() or j >= _img.get_height(): return Color(0, 0, 0)
	return _img.get_pixel(i, j)

func _clump() -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for k in 2:
		var a := PI * 0.5 * k
		var s := Vector3(cos(a), 0, sin(a)) * 0.25
		var rows := [0.0, 0.5, 1.0]
		for i in 2:
			var q := [[-1.0, rows[i]], [1.0, rows[i]], [1.0, rows[i + 1]], [-1.0, rows[i + 1]]]
			for t in [0, 1, 2, 0, 2, 3]:
				st.set_normal(Vector3(-s.z, 0, s.x).normalized())
				st.set_uv(Vector2(q[t][0] * 0.5 + 0.5, 1.0 - q[t][1]))
				st.add_vertex(s * q[t][0] + Vector3(0, q[t][1], 0))
	return st.commit()

func build(world: World) -> void:
	w = world
	if not ResourceLoader.exists("res://assets/farm/farm_crops.png") or w.farm.info.is_empty(): return
	var sp: Dictionary = w.terrain.splat
	_rect = Vector4(sp.x0, sp.z0, sp.w, sp.h)
	_img = (load("res://assets/farm/farm_crops.png") as Texture2D).get_image()
	var lo := Vector2(INF, INF)
	var hi := -lo
	for f in w.farm.info.fields:
		for q in f.poly:
			lo = lo.min(Vector2(q[0], q[1]))
			hi = hi.max(Vector2(q[0], q[1]))
	lo = (lo - Vector2.ONE).floor()
	hi = (hi + Vector2.ONE).ceil()
	await _shell(lo, hi)
	await _stalks(lo, hi)
	await w.breathe()
	_edges(lo, hi)
	_lo = lo
	_hi = hi

func _shell(lo: Vector2, hi: Vector2) -> void:
	var mat := ShaderMaterial.new()
	mat.shader = load("res://shaders/crop_field.gdshader")
	mat.set_shader_parameter("noise_a", w.noise_a)
	mat.set_shader_parameter("noise_b", w.noise_b)
	mat.set_shader_parameter("top_b", load("res://assets/farm/crops_barley.png"))
	mat.set_shader_parameter("top_o", load("res://assets/farm/crops_oats.png"))
	mat.set_shader_parameter("mask_tex", load("res://assets/farm/farm_crops.png"))
	mat.set_shader_parameter("mask_rect", _rect)
	mats.append(mat)
	for cx in int(ceil((hi.x - lo.x) / SHELL)):
		for cz in int(ceil((hi.y - lo.y) / SHELL)):
			await w.breathe()
			var o := lo + Vector2(cx, cz) * SHELL
			var st := SurfaceTool.new()
			st.begin(Mesh.PRIMITIVE_TRIANGLES)
			var n := 0
			for i in int(SHELL):
				for j in int(SHELL):
					var q := []
					var any := false
					for d in [Vector2(0, 0), Vector2(1, 0), Vector2(1, 1), Vector2(0, 1)]:
						var p: Vector2 = o + Vector2(i, j) + d
						var c := _at(p.x, p.y)
						q.append([p, c])
						if c.b > 0.02: any = true
					if not any: continue
					# 가장자리의 꼭짓점은 땅에 붙고, 밭 안의 꼭짓점은 셰이더가 이삭의 높이로 올린다
					var tris := [0, 1, 2, 0, 2, 3]
					for t in tris:
						var p: Vector2 = q[t][0]
						var c: Color = q[t][1]
						var kind := c.g / maxf(c.r + c.g, 0.001) if c.r + c.g > 0.02 else _kind_near(q)
						st.set_normal(Vector3.UP)
						st.set_uv(Vector2(kind, smoothstep(0.02, 0.28, c.b)))
						st.add_vertex(Vector3(p.x, w.height(p.x, p.y) - 0.03, p.y))
						n += 1
			if n == 0: continue
			var mi := MeshInstance3D.new()
			mi.mesh = st.commit()
			mi.mesh.surface_set_material(0, mat)
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			mi.extra_cull_margin = 1.2
			w._add("crops", mi)
			_shells.append(mi)

# 먼 밭에 세우는 이삭의 띠 (crop_edge.gdshader). 2.4 m²에 하나를 고르게 흩고, 셰이더가 멀수록 성기게 줄인다. (#19)
var EDGE_M2 := 2.4
func _edges(lo: Vector2, hi: Vector2) -> void:
	if not ResourceLoader.exists("res://assets/farm/crops_edge.png"): return
	if OS.get_cmdline_user_args().has("--edges=0"): # 시험용
		mats[0].set_shader_parameter("edge_on", 0.0)
		return
	var mat := ShaderMaterial.new()
	mat.shader = load("res://shaders/crop_edge.gdshader")
	mat.set_shader_parameter("noise_a", w.noise_a)
	mat.set_shader_parameter("noise_b", w.noise_b)
	mat.set_shader_parameter("tex", load("res://assets/farm/crops_edge.png"))
	mat.set_shader_parameter("top_b", load("res://assets/farm/crops_barley.png"))
	mat.set_shader_parameter("top_o", load("res://assets/farm/crops_oats.png"))
	mats.append(mat)
	if OS.get_cmdline_user_args().has("--far_rows=0"): # 시험용
		for m in [mats[0], mat]: m.set_shader_parameter("far_rows", 0.0)
	var quad := QuadMesh.new()
	quad.size = Vector2.ONE
	quad.material = mat
	var r := RandomNumberGenerator.new()
	r.seed = 2607
	var step := sqrt(EDGE_M2)
	var tiles := {}
	for i in int((hi.x - lo.x) / step):
		for j in int((hi.y - lo.y) / step):
			var p := lo + Vector2(i + r.randf(), j + r.randf()) * step
			var cu := Color(r.randf(), 0.0, r.randf(), r.randf_range(0.85, 1.15))
			var c := _at(p.x, p.y)
			if c.r + c.g < 0.5 or c.b < 0.45: continue
			cu.g = 0.0 if c.r > c.g else 1.0
			var key := Vector2i((p - lo) / SHELL)
			if not tiles.has(key): tiles[key] = []
			tiles[key].append([Vector3(p.x, w.height(p.x, p.y), p.y), cu])
	for key in tiles:
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.use_custom_data = true
		mm.mesh = quad
		mm.instance_count = tiles[key].size()
		var at := Vector3(lo.x + (key.x + 0.5) * SHELL, 0.0, lo.y + (key.y + 0.5) * SHELL)
		for i in tiles[key].size():
			mm.set_instance_transform(i, Transform3D(Basis(), tiles[key][i][0] - at))
			mm.set_instance_custom_data(i, tiles[key][i][1])
		var mi := MultiMeshInstance3D.new()
		mi.multimesh = mm
		mi.position = at
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.extra_cull_margin = 2.0
		mi.visibility_range_end = 126.0 + SHELL * 0.75
		w._add("crops", mi)
		_shells.append(mi)

func _kind_near(q: Array) -> float:
	var r := 0.0
	var g := 0.0
	for it in q:
		r += it[1].r
		g += it[1].g
	return g / maxf(r + g, 0.001)

func _stalks(lo: Vector2, hi: Vector2) -> void:
	var mesh := _clump()
	var mat := ShaderMaterial.new()
	mat.shader = load("res://shaders/crop.gdshader")
	mat.set_shader_parameter("tex", load("res://assets/farm/crops.png"))
	mat.set_shader_parameter("noise_a", w.noise_a)
	mats.append(mat)
	mesh.surface_set_material(0, mat)
	_stalk = mesh
	var r := RandomNumberGenerator.new()
	for cx in int(ceil((hi.x - lo.x) / CHUNK)):
		for cz in int(ceil((hi.y - lo.y) / CHUNK)):
			await w.breathe()
			var o := lo + Vector2(cx, cz) * CHUNK
			r.seed = 1900 + cx * 100 + cz
			var it := []
			for k in int(CHUNK * CHUNK * PER_M2):
				var p := o + Vector2(r.randf(), r.randf()) * CHUNK
				var yaw := r.randf() * TAU
				var s := r.randf_range(0.88, 1.10)
				var hk := r.randf_range(0.90, 1.08)
				var c1 := r.randf()
				var c2 := r.randf()
				var c := _at(p.x, p.y)
				if c.r + c.g < 0.5: continue
				# 가장자리의 포기는 빛과 양분이 달라 조금 낮다
				hk *= lerpf(0.84, 1.0, smoothstep(0.0, 0.35, c.b))
				var kind := 0.0 if c.r > c.g else 1.0
				it.append([Transform3D(Basis(Vector3.UP, yaw).scaled(Vector3(s, s * hk, s)), Vector3(p.x, w.height(p.x, p.y) - 0.02, p.y)),
					Color(c1, (kind * 2.0 + (0.0 if c2 < 0.5 else 1.0)) / 4.0 + 0.01, 0, 0)])
			if it.is_empty(): continue
			var mm := MultiMesh.new()
			mm.transform_format = MultiMesh.TRANSFORM_3D
			mm.use_custom_data = true
			mm.mesh = mesh
			mm.instance_count = it.size()
			for i in it.size():
				mm.set_instance_transform(i, it[i][0])
				mm.set_instance_custom_data(i, it[i][1])
			mm.visible_instance_count = 0
			var mi := MultiMeshInstance3D.new()
			mi.multimesh = mm
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			mi.extra_cull_margin = 0.6
			w._add("crops", mi)
			_chunks.append(mm)
			_nodes.append(mi)
			_centers.append(o + Vector2.ONE * CHUNK * 0.5)
			_counts.append(it.size())

# 가을에 베어 말리는 단: 여덟 단씩 기대 세운 무더기를 밭마다 줄지어 놓는다 (pipeline/structures/sheaves.py, #33)
var _stalk: Mesh
var _sprout: Mesh
var _stook_nodes: Array[MultiMeshInstance3D] = []
var _stook_blocks := []
var _lo := Vector2()
var _hi := Vector2()
# 건초의 재질을 나눠 쓰므로 garden.gd를 만든 뒤에 world.gd가 부른다
func stooks() -> void:
	if _img == null or w.garden.hay == null or not ResourceLoader.exists("res://assets/farm/sheaves.glb"): return
	var lo := _lo
	var hi := _hi
	var by := {"hay": w.garden.hay, "ears": w.garden._hay_mat(true, "crops")}
	var scn: Node = (load("res://assets/farm/sheaves.glb") as PackedScene).instantiate()
	var meshes: Array[Mesh] = []
	for mi in scn.find_children("*", "MeshInstance3D", true, false):
		for i in mi.mesh.get_surface_count():
			var bm: Material = mi.mesh.surface_get_material(i)
			if bm != null and by.has(bm.resource_name): mi.mesh.surface_set_material(i, by[bm.resource_name])
		meshes.append(mi.mesh)
	Spinner.toss(scn)
	var r := RandomNumberGenerator.new()
	r.seed = 1933
	var lists := {}
	var x := lo.x + 4.0
	while x < hi.x:
		var z := lo.y + 3.5
		while z < hi.y:
			var p := Vector2(x + r.randf_range(-0.7, 0.7), z + r.randf_range(-0.9, 0.9))
			var pick := r.randi() % meshes.size()
			var s := r.randf_range(0.90, 1.08)
			var yaw := r.randf() * TAU
			z += 7.6
			var c := _at(p.x, p.y)
			if c.r + c.g < 0.5 or c.b < 0.7: continue
			var key := "%d_%d" % [pick, int((p.x - lo.x) / 40.0)]
			if not lists.has(key): lists[key] = [pick, []]
			lists[key][1].append(Transform3D(Basis(Vector3.UP, yaw).scaled(Vector3(s, s, s)), Vector3(p.x, w.height(p.x, p.y) - 0.02, p.y)))
			_stook_blocks.append({"x": p.x, "z": p.y, "r": 0.72 * s})
		x += 8.6
	for key in lists:
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.mesh = meshes[lists[key][0]]
		mm.instance_count = lists[key][1].size()
		for i in lists[key][1].size(): mm.set_instance_transform(i, lists[key][1][i])
		var mi := MultiMeshInstance3D.new()
		mi.multimesh = mm
		mi.visible = false
		w._add("garden", mi)
		_stook_nodes.append(mi)

# 카메라가 1 m 넘게 움직이면 덩어리마다 세우는 포기의 수를 바꾼다. 셰이더가 17~25 m에서 포기를 줄여 윗면 속으로 숨긴다.
# 계절 (#33): 늦여름에만 익은 이삭이 선다. 가을과 겨울에는 그루터기, 봄에는 한 뼘 남짓한 싹이라 멀리서 보는 윗면이 없다
func set_season(s: String) -> void:
	for n in _shells: n.visible = s == "summer"
	# 봄에는 포기의 메시를 풀 다발로 바꿔서, 이랑을 따라 돋은 싹으로 쓴다
	if s == "spring" and _sprout == null:
		_sprout = w._clump_mesh(5, 4)
		var sm: ShaderMaterial = w._shader_mat("res://shaders/sprout.gdshader")
		sm.set_shader_parameter("noise_a", w.noise_a)
		_sprout.surface_set_material(0, sm)
	for mm in _chunks: mm.mesh = _sprout if s == "spring" else _stalk
	for n in _stook_nodes: n.visible = s == "autumn"
	for o in _stook_blocks:
		w.obstacles.erase(o)
		if s == "autumn": w.obstacles.append(o)
	if _cam.x != INF: update(Vector3(_cam.x, 0, _cam.y), _level, true)

func update(cam: Vector3, level: float, force := false) -> void:
	_level = level
	var c := Vector2(cam.x, cam.z)
	if _chunks.is_empty() or (not force and c.distance_to(_cam) < 1.0): return
	_cam = c
	for i in _chunks.size():
		var d := c.distance_to(_centers[i])
		var f := lerpf(1.0, 0.34, smoothstep(8.0, 22.0, d)) if d < FAR + CHUNK * 0.7 else 0.0
		var n := int(_counts[i] * f * level)
		_chunks[i].visible_instance_count = n
		_nodes[i].visible = n > 0 # 비어 있어도 보이면 그리기 호출이 나간다
