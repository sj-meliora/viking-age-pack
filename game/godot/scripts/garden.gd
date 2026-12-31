class_name Garden
extends Node3D
# 텃밭의 채소와 풀밭의 건초더미 (#19). 모양은 pipeline/structures/garden.py가 만든 assets/farm/garden.glb에서, 자리는
# pipeline/structures/farm_layout.py가 적은 data/farm.json에서 가져온다. (Claude가 정한 결정)

const SEEN := 55.0 # 텃밭의 가운데에서 이 거리(m)보다 멀면 채소를 그리지 않는다. 그 밖에서는 이랑의 흙만 보인다

var w: World
var _meshes := {}
var hay: ShaderMaterial # 건초의 재질 (돼지우리의 짚도 쓴다)

func build(world: World) -> void:
	w = world
	if not ResourceLoader.exists("res://assets/farm/garden.glb") or not w.farm.info.has("garden"): return
	var scn: Node = (load("res://assets/farm/garden.glb") as PackedScene).instantiate()
	for mi in scn.find_children("*", "MeshInstance3D", true, false): _meshes[String(mi.name)] = mi.mesh
	Spinner.toss(scn)
	_vegetables()
	_haystacks()

func _veg_mat(height: float, flex: float, solid: float) -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.shader = load("res://shaders/veg.gdshader")
	m.set_shader_parameter("tex", load("res://assets/farm/veg.png"))
	m.set_shader_parameter("noise_a", w.noise_a)
	m.set_shader_parameter("hgt", height)
	m.set_shader_parameter("flex", flex)
	m.set_shader_parameter("solid", solid)
	return m

func _vegetables() -> void:
	var r := RandomNumberGenerator.new()
	r.seed = 1907
	var lists := {"cabbage_a": [], "cabbage_b": [], "bean_a": [], "onion_a": []}
	for row in w.farm.info.garden:
		var kind := String(row.kind)
		var x := float(row.x0)
		while x <= float(row.x1):
			var px := x + r.randf_range(-0.16, 0.16) * float(row.step)
			var pz := float(row.z) + r.randf_range(-0.045, 0.045)
			var s := r.randf_range(0.82, 1.14)
			var yaw := r.randf() * TAU
			var pick := r.randf()
			var gap := r.randf() < 0.05 # 싹이 나지 않은 자리
			var cd := r.randf()
			x += float(row.step)
			if gap: continue
			var key := kind + ("_b" if kind == "cabbage" and pick < 0.5 else "_a")
			lists[key].append([Transform3D(Basis(Vector3.UP, yaw).scaled(Vector3(s, s, s)), Vector3(px, w.height(px, pz) + 0.02, pz)), cd])
	var mats := {"cabbage": _veg_mat(0.36, 0.12, 1.0), "bean": _veg_mat(0.84, 0.8, 0.0), "onion": _veg_mat(0.48, 0.9, 0.0)}
	for key in lists:
		if lists[key].is_empty(): continue
		var mesh: Mesh = _meshes[key]
		mesh.surface_set_material(0, mats[String(key).get_slice("_", 0)])
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.use_custom_data = true
		mm.mesh = mesh
		mm.instance_count = lists[key].size()
		for i in lists[key].size():
			mm.set_instance_transform(i, lists[key][i][0])
			mm.set_instance_custom_data(i, Color(lists[key][i][1], 0, 0))
		var mi := MultiMeshInstance3D.new()
		mi.multimesh = mm
		# 낮은 파는 그림자가 이랑에 묻혀서 드리우지 않는다
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF if key == "onion_a" else GeometryInstance3D.SHADOW_CASTING_SETTING_ON
		mi.visibility_range_end = SEEN
		w._add("garden", mi)
		w.summer_only.append(mi) # 거두어들인 뒤의 텃밭은 비어 있다 (#33)

func _hay_mat(card: bool, img := "hay_card") -> ShaderMaterial:
	var m := ShaderMaterial.new()
	var sh: Shader = load("res://shaders/wattle.gdshader")
	if card:
		var s := Shader.new()
		s.code = sh.code.replace("shader_type spatial;", "shader_type spatial;\n#define CARD").replace("cull_back", "cull_disabled")
		sh = s
		m.set_shader_parameter("color_tex", load("res://assets/farm/%s.png" % img))
	else:
		m.set_shader_parameter("color_tex", load("res://assets/farm/hay_col.png"))
		m.set_shader_parameter("normal_tex", load("res://assets/farm/hay_nrm.png"))
	m.shader = sh
	m.set_shader_parameter("grey", 0.0)
	w.farm.mats.append(m) # 날씨마다 풀밭에서 되비치는 빛을 울타리와 함께 받는다
	return m

func _haystacks() -> void:
	hay = _hay_mat(false)
	var by := {"hay": hay, "hay_card": _hay_mat(true), "withy": w.farm.withy}
	for k in ["haystack_a", "haystack_b"]:
		var mesh: Mesh = _meshes[k]
		for i in mesh.get_surface_count():
			var bm := mesh.surface_get_material(i)
			if bm != null and by.has(bm.resource_name): mesh.surface_set_material(i, by[bm.resource_name])
	for h in w.farm.info.haystacks:
		var mi := MeshInstance3D.new()
		mi.mesh = _meshes["haystack_" + String(h.kind)]
		var s := float(h.scale)
		var x := float(h.x)
		var z := float(h.z)
		# 비탈에서 뜨지 않게, 더미가 덮는 자리의 가장 낮은 땅에 맞춘다
		var y := w.height(x, z)
		for k in 8: y = minf(y, w.height(x + cos(TAU * k / 8.0) * s, z + sin(TAU * k / 8.0) * s))
		mi.transform = Transform3D(Basis(Vector3.UP, float(h.yaw)).scaled(Vector3(s, s, s)), Vector3(x, y, z))
		w._add("garden", mi)
		w.obstacles.append({"x": x, "z": z, "r": 1.15 * s})
