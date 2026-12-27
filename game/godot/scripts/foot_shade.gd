class_name FootShade
extends Node3D
# 사람과 짐승의 발밑 그늘 (Claude가 정한 결정, shaders/foot_shade.gdshader): 몸과 신발이 하늘을 가려서 생기는 옅은 그늘이다.
# 해의 그림자는 엔진이 만들지만, 흐린 날과 밤, 집 안에서는 그것이 거의 없어서 사람이 땅에 오려 붙인 것처럼 보였다 (독립 평가).
# 판 몇 장을 돌려 쓴다: 주인공이 하나, 나머지는 카메라에서 가까운 식구와 짐승이 차지한다.

const HALF := 0.95     # 판의 반폭(m)
const POOL := 7
const NEAR := 15.0     # 이보다 먼 식구와 짐승에는 깔지 않는다 (폰의 화면에서 몇 화소뿐이다)
const LIFT := 0.008
const SOLE := 0.075    # 걸을 때 발목뼈가 이만큼 더 들리면 땅에서 떨어진 것으로 본다

var w: World
var pads: Array[MeshInstance3D] = []
var _low := {"L": 0.09, "R": 0.09} # 서 있을 때 발목뼈의 높이

func build(world: World) -> void:
	w = world
	var mesh := _grid()
	var sh: Shader = load("res://shaders/foot_shade.gdshader")
	for i in POOL:
		var mi := MeshInstance3D.new()
		mi.mesh = mesh
		var m := ShaderMaterial.new()
		m.shader = sh
		mi.material_override = m
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.custom_aabb = AABB(Vector3(-HALF, -0.6, -HALF), Vector3(2.0 * HALF, 1.2, 2.0 * HALF))
		mi.visible = false
		mi.position = Vector3(0, -99, 0)
		add_child(mi)
		pads.append(mi)

static func _grid() -> ArrayMesh:
	var v := PackedVector3Array()
	var idx := PackedInt32Array()
	for j in 5:
		for i in 5: v.append(Vector3((i * 0.5 - 1.0) * HALF, 0.0, (j * 0.5 - 1.0) * HALF))
	for j in 4:
		for i in 4:
			var a := j * 5 + i
			idx.append_array([a, a + 1, a + 5, a + 1, a + 6, a + 5])
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = v
	arr[Mesh.ARRAY_INDEX] = idx
	var m := ArrayMesh.new()
	m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	return m

# 땅이 받는 빛 가운데 하늘빛의 몫. 볕이 세면 작고, 흐리거나 밤이면 거의 전부다
func _share(x: float, z: float) -> float:
	if w.indoors(x, z): return 0.80
	return lerpf(0.92, 0.55, smoothstep(0.8, 2.4, w.sun.light_energy))

func step(hero: Hero, cam: Vector3) -> void:
	var n := 0
	if hero.visible and not hero.afloat and hero.rig.has("sk"):
		_put(pads[n], hero.position)
		var m: ShaderMaterial = pads[n].material_override
		var f := hero.global_basis.z
		var c := hero.bone_world("hips") - hero.position
		m.set_shader_parameter("body_seg", Vector4(c.x, c.z, c.x, c.z))
		# 의자에 앉거나 누우면 몸이 땅에서 멀어진 것이 아니라 가구 위에 있으므로 몸의 그늘은 가구에 맡긴다
		m.set_shader_parameter("body", Vector2(0.20, 0.40 * smoothstep(0.62, 0.85, c.y)))
		var press := Vector2.ZERO
		for s in ["L", "R"]:
			var a := hero.bone_world("foot." + s) - hero.position
			var b := hero.bone_world("toe." + s) - hero.position
			var d := Vector2(b.x - a.x, b.z - a.z)
			d = d.normalized() if d.length() > 0.02 else Vector2(f.x, f.z)
			var heel := Vector2(a.x, a.z) - d * 0.03
			var toe := Vector2(b.x, b.z) + d * 0.05
			m.set_shader_parameter("foot_a" if s == "L" else "foot_b", Vector4(heel.x, heel.y, toe.x, toe.y))
			_low[s] = minf(_low[s], a.y)
			var up := maxf(minf(a.y - _low[s], b.y), 0.0)
			press["x" if s == "L" else "y"] = 1.0 - smoothstep(0.0, SOLE, up - 0.02)
		m.set_shader_parameter("press", press)
		n += 1
	var near := []
	for p in (w.people.list if w.people != null else []):
		if p.node.visible: near.append([p.node.position.distance_to(cam), p.node.position, null])
	for a in (w.animals.list if w.animals != null else []):
		if a.node.visible: near.append([a.node.position.distance_to(cam), a.node.position, a])
	near.sort_custom(func(a, b): return a[0] < b[0])
	for q in near:
		if n >= POOL or q[0] > NEAR: break
		var at: Vector3 = q[1]
		_put(pads[n], at)
		var m: ShaderMaterial = pads[n].material_override
		m.set_shader_parameter("press", Vector2.ZERO)
		if q[2] == null:
			m.set_shader_parameter("body_seg", Vector4.ZERO)
			m.set_shader_parameter("body", Vector2(0.27, 0.55)) # 발등까지 오는 치마
		else:
			var a: Dictionary = q[2]
			var d := Vector2(sin(a.yaw), cos(a.yaw)) * minf(a.len, 0.5)
			m.set_shader_parameter("body_seg", Vector4(d.x, d.y, -d.x, -d.y))
			m.set_shader_parameter("body", Vector2(0.26 * a.scale, 0.50))
		# 먼 것은 서서히 사라진다
		m.set_shader_parameter("strength", _share(at.x, at.z) * (1.0 - smoothstep(NEAR * 0.75, NEAR, q[0])))
		n += 1
	while n < POOL:
		pads[n].visible = false
		n += 1

func _put(mi: MeshInstance3D, at: Vector3) -> void:
	var m: ShaderMaterial = mi.material_override
	if mi.position.distance_squared_to(at) > 1e-6: # 서 있는 동안에는 땅의 높이를 다시 읽지 않는다
		var h := PackedFloat32Array()
		h.resize(25)
		for j in 5:
			for i in 5: h[j * 5 + i] = clampf(w.floor_y(at.x + (i * 0.5 - 1.0) * HALF, at.z + (j * 0.5 - 1.0) * HALF) - at.y, -0.5, 0.5) + LIFT
		m.set_shader_parameter("h", h)
		mi.position = at
	# 물에 들어가면 물의 겉면이 가린다
	m.set_shader_parameter("strength", _share(at.x, at.z) * smoothstep(-0.06, 0.04, at.y))
	mi.visible = at.y > -0.06
