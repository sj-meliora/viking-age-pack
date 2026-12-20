class_name World
extends Node3D
# 주인공이 걷고 뛰는 공간: 울타리를 두른 풀밭과 둘레의 언덕, 자작나무, 바위, 먼 산.
# 바깥의 그림이나 에셋 없이 모두 코드와 셰이더로 만든다. (Claude가 정한 결정, game/README.md)

const FENCE_RADIUS := 19.2
const WALK_RADIUS := 18.2 # 주인공이 걸을 수 있는 둥근 땅의 반지름(m)
const FLAT_RADIUS := 21.0 # 이 안은 평평하다. 동작이 평평한 땅을 전제로 하기 때문이다.
# 롱하우스의 자리: 처음 카메라가 보는 쪽(-z)에 두고, 문이 있는 긴 벽이 풀밭의 가운데를 향하게 한다.
# 조금 돌려서 울타리의 둥근 선과 나란하지 않게 한다. (Claude가 정한 결정, game/README.md)
const HOUSE_POS := Vector3(0.5, 0.0, -10.0)
const HOUSE_YAW := -0.12

var obstacles := [] # 울타리 안의 바위({x, z, r}), 롱하우스의 벽과 문짝({seg, wall}), 버팀목과 안쪽 기둥({seg}), 화덕({box})
var house: Node3D
var house_tf := Transform3D()
var house_info := {}
var env: Environment
var sun: DirectionalLight3D
var grass_chunks: Array[MultiMeshInstance3D] = []
var grass_counts := [] # 덩어리마다 만든 풀 다발의 수
var grass_centers := [] # 덩어리의 가운데 (x, z)
var grass_level := 1.0 # 화질이 정한 풀의 비율
var noise_a: NoiseTexture2D # 큰 얼룩
var noise_b: NoiseTexture2D # 잔 얼룩
var detail_normal: NoiseTexture2D
var hnoise := FastNoiseLite.new() # 언덕
var mnoise := FastNoiseLite.new() # 먼 산
var rng := RandomNumberGenerator.new()
var perf_groups := {} # 시험(--test=perf)에서 하나씩 숨겨 보는 묶음: 이름 → 노드 목록

func build() -> void:
	rng.seed = 20261217
	hnoise.seed = 11
	hnoise.frequency = 0.018
	hnoise.fractal_octaves = 4
	mnoise.seed = 5
	mnoise.noise_type = FastNoiseLite.TYPE_PERLIN
	mnoise.frequency = 0.0026
	mnoise.fractal_type = FastNoiseLite.FRACTAL_RIDGED
	mnoise.fractal_octaves = 5
	_textures()
	_environment()
	_house_layout()
	_terrain()
	_house()
	_rocks()
	_fence()
	_trees()
	_grass()
	_flowers()

# ---------------------------------------------------------------- 노이즈 그림

func _noise_tex(seed: int, freq: float, size: int, normal := false, octaves := 5) -> NoiseTexture2D:
	var n := FastNoiseLite.new()
	n.seed = seed
	n.noise_type = FastNoiseLite.TYPE_SIMPLEX_SMOOTH
	n.frequency = freq
	n.fractal_octaves = octaves
	var t := NoiseTexture2D.new()
	t.width = size
	t.height = size
	t.seamless = true
	t.noise = n
	t.generate_mipmaps = true
	if normal:
		t.as_normal_map = true
		t.bump_strength = 6.0
	return t

func _textures() -> void:
	noise_a = _noise_tex(1, 0.006, 512)
	noise_b = _noise_tex(2, 0.03, 512)
	detail_normal = _noise_tex(3, 0.045, 512, true, 4)

func _shader_mat(path: String) -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.shader = load(path)
	m.set_shader_parameter("noise_a", noise_a)
	m.set_shader_parameter("noise_b", noise_b)
	m.set_shader_parameter("detail_normal", detail_normal)
	return m

# ---------------------------------------------------------------- 하늘, 해, 안개

func _environment() -> void:
	# 화풍의 기준(README.md): 구름 낀 북쪽 바닷가의 부드럽고 차가운 빛. 하늘을 잿빛 구름으로 덮고, 해는 약하고
	# 차갑게, 그림자는 옅게 두고, 하늘에서 오는 빛을 늘린다. 값은 참고 그림(references/farm-spring.jpg)의 하늘과
	# 땅, 롱하우스의 색에 견줘서 정했다. (Claude가 정한 결정, game/README.md)
	env = Environment.new()
	var sky := Sky.new()
	var sm := ProceduralSkyMaterial.new()
	sm.sky_top_color = Color(0.58, 0.64, 0.73)
	sm.sky_horizon_color = Color(0.80, 0.84, 0.89)
	sm.sky_curve = 0.18
	# 아래쪽 반구는 땅에서 되비치는 빛이다. 흙과 마른 풀빛으로 두어서, 벽처럼 옆을 향한 면이 하늘의 푸른빛만 받지 않게 한다.
	sm.ground_bottom_color = Color(0.30, 0.26, 0.17)
	sm.ground_horizon_color = Color(0.64, 0.62, 0.56)
	# 구름: 밝기가 다른 잿빛 구름이 하늘을 거의 다 덮는다
	var cn := FastNoiseLite.new()
	cn.seed = 9
	cn.frequency = 0.010
	cn.fractal_octaves = 6
	var ct := NoiseTexture2D.new()
	ct.width = 1024
	ct.height = 512
	ct.seamless = true
	ct.noise = cn
	var ramp := Gradient.new()
	ramp.set_color(0, Color(0.95, 0.97, 1.0, 0.55))
	ramp.set_color(1, Color(0.72, 0.76, 0.82, 1.0))
	ramp.set_offset(0, 0.30)
	ramp.set_offset(1, 0.80)
	ramp.add_point(0.55, Color(0.86, 0.89, 0.94, 0.9))
	ct.color_ramp = ramp
	sm.sky_cover = ct
	sm.sky_cover_modulate = Color(1, 1, 1, 1)
	sky.sky_material = sm
	sky.radiance_size = Sky.RADIANCE_SIZE_256
	env.background_mode = Environment.BG_SKY
	env.sky = sky
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	env.ambient_light_energy = 1.45
	env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	env.tonemap_mode = Environment.TONE_MAPPER_ACES
	env.tonemap_exposure = 1.15
	env.tonemap_white = 6.0
	# 빛이 닿지 않는 틈의 그늘. 해가 약하므로 흐린 날의 형태는 이 그늘이 많이 만든다.
	env.ssao_enabled = true
	env.ssao_radius = 1.2
	env.ssao_intensity = 1.8
	env.ssao_power = 1.4
	env.ssao_detail = 0.6
	env.ssao_light_affect = 0.25
	env.ssil_enabled = false
	env.ssil_radius = 4.0
	env.ssil_intensity = 0.8
	env.glow_enabled = true
	env.glow_intensity = 0.25
	env.glow_bloom = 0.02
	env.glow_hdr_threshold = 1.2
	env.glow_blend_mode = Environment.GLOW_BLEND_MODE_SOFTLIGHT
	# 멀리 있는 것일수록 잿빛 하늘에 묻힌다 (바닷가의 습한 공기)
	env.fog_enabled = true
	env.fog_mode = Environment.FOG_MODE_EXPONENTIAL
	env.fog_light_color = Color(0.70, 0.73, 0.76)
	env.fog_density = 0.0016
	env.fog_aerial_perspective = 0.55
	env.fog_sun_scatter = 0.0
	env.fog_sky_affect = 0.0
	env.adjustment_enabled = true
	env.adjustment_saturation = 1.08
	env.adjustment_contrast = 1.03
	var we := WorldEnvironment.new()
	we.environment = env
	add_child(we)

	# 구름 뒤의 해: 높고, 차갑고, 약하다. 하늘에 해의 원반을 그리지 않는다.
	sun = DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-50, 40, 0)
	sun.light_color = Color(1.0, 0.96, 0.90)
	sun.light_energy = 0.8
	sun.sky_mode = DirectionalLight3D.SKY_MODE_LIGHT_ONLY
	sun.light_angular_distance = 0.8
	sun.shadow_enabled = true
	sun.shadow_opacity = 0.75
	sun.shadow_bias = 0.03
	sun.shadow_normal_bias = 1.2
	sun.shadow_blur = 1.6
	sun.directional_shadow_mode = DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS
	sun.directional_shadow_split_1 = 0.22
	sun.directional_shadow_max_distance = 36.0
	sun.directional_shadow_blend_splits = true
	add_child(sun)

# ---------------------------------------------------------------- 땅과 먼 산

# 땅의 높이: 울타리 둘레까지는 평평하고, 그 밖으로 언덕이 솟고, 멀리 산이 둘러싼다.
func height(x: float, z: float) -> float:
	var r := sqrt(x * x + z * z)
	if r < FLAT_RADIUS: return 0.0
	var near := smoothstep(FLAT_RADIUS, 75.0, r)
	var hills := near * (2.0 + 7.0 * near) * (hnoise.get_noise_2d(x, z) * 0.5 + 0.5)
	var far := smoothstep(170.0, 560.0, r)
	var m := mnoise.get_noise_2d(x, z) * 0.5 + 0.5
	var mountains := far * (25.0 + 150.0 * m * m)
	return hills + mountains

func _terrain() -> void:
	# 둥근 격자: 가운데는 촘촘하고 멀어질수록 성기다. 이음매 없이 먼 산까지 한 장으로 잇는다.
	var radii := [0.0]
	var r := 0.0
	while r < 1400.0:
		var step: float = 0.9 if r < 30.0 else r * 0.045
		r += step
		radii.append(r)
	var seg := 320
	var verts := PackedVector3Array()
	var norms := PackedVector3Array()
	var idx := PackedInt32Array()
	var eps := 0.4
	for ri in radii.size():
		var rr: float = radii[ri]
		for s in seg:
			var a := TAU * s / seg
			var x := cos(a) * rr
			var z := sin(a) * rr
			var e := maxf(eps, rr * 0.01)
			var hx := height(x + e, z) - height(x - e, z)
			var hz := height(x, z + e) - height(x, z - e)
			verts.append(Vector3(x, height(x, z), z))
			norms.append(Vector3(-hx, 2.0 * e, -hz).normalized())
	for ri in radii.size() - 1:
		for s in seg:
			var a0 := ri * seg + s
			var a1 := ri * seg + (s + 1) % seg
			var b0 := (ri + 1) * seg + s
			var b1 := (ri + 1) * seg + (s + 1) % seg
			idx.append_array([a0, b0, a1, a1, b0, b1])
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = verts
	arr[Mesh.ARRAY_NORMAL] = norms
	arr[Mesh.ARRAY_INDEX] = idx
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	var tm := _shader_mat("res://shaders/terrain.gdshader")
	if not house_info.is_empty():
		tm.set_shader_parameter("house", Vector4(HOUSE_POS.x, HOUSE_POS.z, cos(HOUSE_YAW), sin(HOUSE_YAW)))
		tm.set_shader_parameter("house_half", house_half())
		var pth := house_path()
		tm.set_shader_parameter("path_a", pth[0])
		tm.set_shader_parameter("path_b", pth[1])
		tm.set_shader_parameter("path_c", pth[2])
	mi.material_override = tm
	# 땅은 그림자를 드리우지 않는다. 언덕은 그림자를 그리는 거리(36 m) 밖에 있는데, 한 덩어리의 메시라서
	# 그림자를 드리우게 하면 그림자를 그릴 때마다 땅 전체(삼각형 약 7만 7천 개)를 다시 그린다. 받는 그림자는 그대로다.
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_add("terrain", mi)

# ---------------------------------------------------------------- 롱하우스

# 집의 자리와 충돌 정보를 읽는다. 땅의 색, 풀, 바위가 이 정보로 집을 비키므로 가장 먼저 부른다.
# 충돌 정보(벽의 사각형, 버팀목이 땅에 닿는 자리)는 pipeline/structures/longhouse.py가 모델과 함께 적는다.
func _house_layout() -> void:
	house_tf = Transform3D(Basis(Vector3.UP, HOUSE_YAW), HOUSE_POS)
	var f := FileAccess.open("res://data/longhouse.json", FileAccess.READ)
	house_info = JSON.parse_string(f.get_as_text())
	var h := house_half()
	# 버팀목: 땅에 닿는 곳에서 벽에 기대는 곳까지의 선. 주인공의 키보다 낮은 곳이 대부분이라 선 전체를 막는다.
	for p in house_info.posts:
		var foot := Vector2(p[0], p[1])
		var wall := Vector2(p[0], signf(p[1]) * h.y) if absf(p[1]) > h.y else Vector2(signf(p[0]) * h.x, p[1])
		var out := (foot - wall).normalized()
		obstacles.append({"seg": true, "a": from_house(foot.x, foot.y), "b": from_house(wall.x, wall.y), "r": 0.13,
			"out": from_house(out.x, out.y) - from_house(0, 0)})
	# 안쪽 기둥: 길이가 0인 선으로 둔다. 바위({x, z, r})로 두면 풀과 꽃을 심을 때 바위로 센다.
	for p in house_info.inner_posts:
		var c := from_house(p[0], p[1])
		obstacles.append({"seg": true, "a": c, "b": c, "r": p[2]})
	# 화덕의 돌: 낮지만 밟고 지나가지 않게 막는다. 상자의 가운데와 반쪽 크기는 집의 좌표다.
	var hr: Array = house_info.hearth
	obstacles.append({"box": true, "c": Vector2(hr[0], hr[1]), "h": Vector2(hr[2], hr[3])})
	# 벽과 문짝은 맨 뒤에 둔다. 길 막기에서 버팀목과 기둥을 비킨 뒤에 벽을 따라 걷게 하기 위해서다.
	# 벽은 가운데 선과 두께의 반(wall_r)으로 적혀 있고, 앞벽은 문에서 끊긴다. 그래서 문으로 드나들 수 있다.
	for wl in house_info.walls:
		obstacles.append({"seg": true, "wall": true, "a": from_house(wl[0][0], wl[0][1]),
			"b": from_house(wl[1][0], wl[1][1]), "r": house_info.wall_r})
	var dl: Array = house_info.door_leaf # 안으로 열어 둔 문짝
	obstacles.append({"seg": true, "wall": true, "a": from_house(dl[0][0], dl[0][1]), "b": from_house(dl[1][0], dl[1][1]), "r": 0.05})

func house_half() -> Vector2:
	return Vector2(house_info.rect[0], house_info.rect[1]) / 2.0

# 세계의 (x, z)를 집의 좌표로: 원점이 집의 가운데이고, x가 용마루를 따르고, +z가 문이 있는 쪽이다.
func to_house(x: float, z: float) -> Vector2:
	var l := house_tf.affine_inverse() * Vector3(x, 0, z)
	return Vector2(l.x, l.z)

func from_house(x: float, z: float) -> Vector2:
	var w := house_tf * Vector3(x, 0, z)
	return Vector2(w.x, w.z)

# 문 앞에서 풀밭의 가운데로 나가는, 사람이 다녀서 풀이 닳은 길 (세계의 x, z)
func house_path() -> Array:
	var h := house_half()
	return [from_house(house_info.door[0], h.y + 0.1), from_house(house_info.door[0] - 0.4, h.y + 3.2), Vector2(-1.6, -1.2)]

# 벽의 사각형에서 margin 안쪽인가
func in_house(x: float, z: float, margin: float) -> bool:
	var l := to_house(x, z)
	var h := house_half()
	return absf(l.x) < h.x + margin and absf(l.y) < h.y + margin

func _seg_dist(p: Vector2, a: Vector2, b: Vector2) -> float:
	var ab := b - a
	var t := clampf((p - a).dot(ab) / maxf(ab.length_squared(), 1e-6), 0.0, 1.0)
	return (a + ab * t).distance_to(p)

# 풀이 날 확률(0~1): 집 밑에는 나지 않고, 처마 밑과 문 앞, 길에서는 성기다. 땅의 셰이더도 같은 자리를 흙으로 칠한다.
func yard_grass(x: float, z: float) -> float:
	if house_info.is_empty(): return 1.0
	var l := to_house(x, z)
	var h := house_half()
	var q := Vector2(maxf(absf(l.x) - h.x, 0.0), maxf(absf(l.y) - h.y, 0.0))
	var dh := q.length()
	if dh <= 0.0: return 0.0
	var pth := house_path()
	var p := Vector2(x, z)
	var dp := minf(_seg_dist(p, pth[0], pth[1]), _seg_dist(p, pth[1], pth[2]))
	var keep := smoothstep(0.5, 1.8, dh)
	keep *= lerpf(0.06, 1.0, smoothstep(0.4, 1.3, dp))
	keep *= lerpf(0.2, 1.0, smoothstep(1.4, 2.8, p.distance_to(pth[0])))
	return keep

func _house() -> void:
	house = load("res://assets/longhouse/longhouse.glb").instantiate()
	house.transform = house_tf
	_add("house", house)
	for mi in house.find_children("*", "MeshInstance3D", true, false):
		for i in mi.mesh.get_surface_count():
			var mat = mi.mesh.surface_get_material(i)
			if not (mat is StandardMaterial3D): continue
			var m: StandardMaterial3D = mat.duplicate()
			# 꼭짓점 색(판자마다의 밝기와, 벽 아래와 처마 밑의 그늘)을 텍스처의 색에 곱한다. glTF의 색은 선형이다.
			m.vertex_color_use_as_albedo = true
			m.vertex_color_is_srgb = false
			m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
			# Godot은 glTF의 반사(KHR_materials_specular)를 읽지 않는다. 마른 나무와 흙에 맞게 낮춘다.
			m.metallic_specular = 0.25
			mi.set_surface_override_material(i, m)
		# 지붕 위의 풀 카드는 그림자를 드리우지 않는다. 그림자가 지붕에 검은 줄을 긋는다.
		if mi.name.begins_with("grass"):
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		# 실내의 메시는 실내의 빛(층 2)만 받는다. 해의 빛은 모든 층에 닿으므로 문과 창으로 들어온 햇빛은 받는다.
		var nm := String(mi.name)
		if nm.begins_with("interior"):
			mi.layers = INTERIOR_LAYER
		for i in mi.get_surface_override_material_count():
			var m = mi.get_surface_override_material(i)
			if not (m is StandardMaterial3D): continue
			# 안 기둥과 열어 둔 문짝: 카메라에서 1.1 m 안으로 들어오면 점점 비쳐 보이고, 0.4 m 안에서는 보이지 않는다.
			# 카메라를 기둥 앞으로 당기면 주인공 바로 뒤로 튀므로, 기둥이 주인공을 가리지 않게 이렇게 한다.
			if nm == "interior_posts":
				m.distance_fade_mode = BaseMaterial3D.DISTANCE_FADE_PIXEL_DITHER
				m.distance_fade_min_distance = 0.4
				m.distance_fade_max_distance = 1.1
			# 숯불의 빛: 노출을 올린 실내에서 하얗게 번지지 않게 낮춘다
			if nm == "interior_ember":
				m.emission_energy_multiplier = 1.4
	_interior()
	_furniture()

# 카메라: 주인공에서 카메라로 가는 선이 집의 벽이나 지붕에 처음 닿는 곳의 비율(0~1). 닿지 않으면 1이다.
# 집 안에 있으면 카메라도 집 안에 머물고, 문을 지날 때는 문의 구멍으로 따라 나간다.
func camera_clear(target: Vector3, p: Vector3) -> float:
	if house == null: return 1.0
	var n := 36
	for i in range(1, n + 1):
		var t := float(i) / n
		if _house_solid(target.lerp(p, t)): return maxf(float(i - 1) / n - 0.02, 0.0)
	return 1.0

# 카메라가 들어가면 안 되는 곳: 벽(문의 구멍은 뺀다)과 지붕. 면에서 CAM_MARGIN만큼 떨어뜨린다.
# 문짝도 막는다. 창의 구멍과 안쪽 기둥, 들보는 막지 않는다. 작은 구멍으로 카메라를 내보내지 않고, 기둥이 지날
# 때마다 카메라가 주인공 바로 뒤로 튀지 않게 하기 위해서다. 대신 카메라 가까이 온 기둥은 비쳐 보이게 한다(_house).
const CAM_MARGIN := 0.22
func _house_solid(p: Vector3) -> bool:
	var l := to_house(p.x, p.z)
	var ax := absf(l.x)
	var ay := absf(l.y)
	var h := house_half() # 바깥 벽면의 반
	var inn: Array = house_info.inner # 안쪽 벽면의 반
	var rf: Dictionary = house_info.roof
	var edge: Array = house_info.roof_edge # 지붕의 길이, 폭, 처마 끝의 높이
	var m := CAM_MARGIN
	var under: float = rf.zb + (rf.hw - ay) * rf.slope # 이 자리의 지붕널 아랫면 높이
	# 지붕: 아랫면에서 m 아래부터 뗏장과 풀 위까지. 박공의 널과 짐승 머리, 처마 끝의 풀이 지붕 끝보다 더 나온다.
	if ax < edge[0] / 2.0 + 1.1 and ay < edge[1] / 2.0 + 0.6:
		if p.y > under - m and p.y < under + rf.thick + 0.7: return true
	if p.y > under: return false
	# 긴 벽 (앞벽의 문 구멍은 뺀다)
	if ax < h.x + m and ay > inn[1] - m and ay < h.y + m:
		var dg: Array = house_info.door_gap
		var in_door: bool = l.y > 0.0 and l.x > dg[0] + 0.12 and l.x < dg[1] - 0.12 and p.y < dg[2] - 0.12
		if not in_door: return true
	# 박공의 벽
	if ay < h.y + m and ax > inn[0] - m and ax < h.x + m: return true
	# 안으로 열어 둔 문짝 (벽에 수직인 판)
	var dl: Array = house_info.door_leaf
	if p.y < house_info.door_gap[2] + m and absf(l.x - dl[0][0]) < m and l.y < dl[0][1] + m and l.y > dl[1][1] - m: return true
	return false

# 집 안(안쪽 벽면의 안과 문의 두께)인가. 주인공이 실내의 빛을 받을지와 바닥의 높이를 정한다.
func indoors(x: float, z: float) -> bool:
	if house_info.is_empty(): return false
	var l := to_house(x, z)
	var inn: Array = house_info.inner
	if absf(l.x) < inn[0] and absf(l.y) < inn[1]: return true
	var dg: Array = house_info.door_gap
	return l.y > 0.0 and l.y < house_half().y + 0.02 and l.x > dg[0] and l.x < dg[1]

# 주인공이 디디는 높이: 집 안은 흙바닥(pipeline/structures/longhouse.py, 높이 0.012 m 둘레)의 위다
func floor_y(x: float, z: float) -> float:
	return 0.012 if indoors(x, z) else 0.0

# 카메라가 집 안에 있는가 (0 또는 1). 노출을 올리는 데 쓴다.
func camera_inside(p: Vector3) -> bool:
	if house_info.is_empty(): return false
	var l := to_house(p.x, p.z)
	var inn: Array = house_info.inner
	var rf: Dictionary = house_info.roof
	return absf(l.x) < inn[0] and absf(l.y) < inn[1] and p.y < rf.zb + (rf.hw - absf(l.y)) * rf.slope

# ---------------------------------------------------------------- 실내의 빛

# 집 안은 하늘의 빛을 받지 않는다. 반사 프로브가 실내의 주변광을 어둡고 따뜻한 색으로 바꾸고, 화덕의 불이
# 실내를 비춘다. 둘 다 실내의 메시(이름이 interior_로 시작한다)와 집 안에 들어온 주인공에만 닿는다(빛의 층 2).
# 그래서 화덕의 빛이 그림자 없이도 벽을 뚫고 바깥을 비추지 않는다. (Claude가 정한 결정, game/README.md)
const INTERIOR_LAYER := 2
var hearth_light: OmniLight3D
var hearth_base := 0.0
var fire_t := 0.0
var fire_noise := FastNoiseLite.new()

func _interior() -> void:
	var inn: Array = house_info.inner
	var hr: Array = house_info.hearth
	var top: float = house_info.ridge
	# 상자는 벽과 바닥, 지붕보다 PAD만큼 넓다. 상자의 가장자리(blend_distance)에서는 프로브가 옅어지므로, 안쪽 벽면이
	# 가장자리에 놓이면 벽이 하늘의 주변광을 그대로 받는다. 상자가 덮는 바깥의 메시는 층 1이라 프로브를 받지 않는다.
	var pad := 0.6
	var cy := (top - 0.6) / 2.0
	var probe := ReflectionProbe.new()
	probe.size = Vector3(inn[0] * 2.0 + pad * 2.0, top + 0.6 + 0.4, inn[1] * 2.0 + pad * 2.0)
	probe.transform = house_tf * Transform3D(Basis(), Vector3(0, cy + 0.2, 0))
	probe.origin_offset = Vector3(hr[0], 1.4 - cy - 0.2, 0)
	probe.interior = true
	probe.box_projection = true
	probe.ambient_mode = ReflectionProbe.AMBIENT_COLOR
	probe.ambient_color = Color(0.40, 0.40, 0.41)
	probe.ambient_color_energy = 0.38
	probe.intensity = 0.35
	probe.blend_distance = 0.4
	probe.max_distance = 20.0
	probe.update_mode = ReflectionProbe.UPDATE_ONCE
	probe.reflection_mask = INTERIOR_LAYER
	_add("interior", probe)
	# 화덕의 불: 숯불 위 0.5 m. 그림자를 그리지 않는다.
	hearth_light = OmniLight3D.new()
	hearth_light.position = house_tf * Vector3(hr[0], 0.55, hr[1])
	hearth_light.light_color = Color(1.0, 0.62, 0.34)
	hearth_base = 1.7
	hearth_light.light_energy = hearth_base
	hearth_light.light_specular = 0.25
	hearth_light.omni_range = 9.0
	hearth_light.omni_attenuation = 1.15
	hearth_light.shadow_enabled = false
	hearth_light.light_cull_mask = INTERIOR_LAYER
	_add("interior", hearth_light)
	# 문으로 들어오는 하늘빛
	var dg: Array = house_info.door_gap
	var door := OmniLight3D.new()
	door.position = house_tf * Vector3((dg[0] + dg[1]) / 2.0, 1.0, inn[1] - 0.45)
	door.light_color = Color(0.72, 0.80, 0.92)
	door.light_energy = 0.9
	door.light_specular = 0.1
	door.omni_range = 4.5
	door.omni_attenuation = 1.4
	door.shadow_enabled = false
	door.light_cull_mask = INTERIOR_LAYER
	_add("interior", door)
	# 불꽃: 셰이더로 그리는 판 세 장을 60도씩 돌려 세운다
	fire_noise.seed = 3
	fire_noise.frequency = 1.0
	var fm := _shader_mat("res://shaders/flame.gdshader")
	var q := QuadMesh.new()
	q.size = Vector2(0.62, 0.78)
	for k in 3:
		var mi := MeshInstance3D.new()
		mi.mesh = q
		mi.material_override = fm
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.transform = house_tf * Transform3D(Basis(Vector3.UP, PI * k / 3.0), Vector3(hr[0], 0.05 + 0.39, hr[1]))
		_add("interior", mi)

# ---------------------------------------------------------------- 가구

# 침대, 식탁, 긴 의자, 전리품 거치대와 거치대에 건 방패와 검. 가구는 따로 된 에셋이다(pipeline/structures/furniture.py).
# 놓는 자리는 data/longhouse.json의 slots에, 물체마다의 충돌 상자와 쓰는 자리, 거는 점은 data/furniture.json에 있다.
# 가구는 실내의 메시처럼 층 2에 두어 화덕의 빛과 실내의 프로브를 받는다.
var furniture := {} # 자리 이름 → {node, asset, use: 세계의 (x, z), yaw: 쓰는 사람이 보는 방향(세계)}
var furniture_info := {}

func _furniture() -> void:
	if not FileAccess.file_exists("res://data/furniture.json"): return
	furniture_info = JSON.parse_string(FileAccess.get_file_as_string("res://data/furniture.json"))
	var slots: Dictionary = house_info.get("slots", {})
	for slot in slots:
		var s: Dictionary = slots[slot]
		var asset: String = s.get("asset", "")
		if asset == "" or not furniture_info.has(asset): continue
		var a: Dictionary = furniture_info[asset]
		var yaw := deg_to_rad(float(s.get("yaw", 0)))
		# 집의 좌표에서의 자리. 흙바닥(0.012 m) 위에 놓는다.
		var local := Transform3D(Basis(Vector3.UP, yaw), Vector3(s.pos[0], 0.008, s.pos[1]))
		var node := _furniture_node(asset, house_tf * local)
		if node == null: continue
		# 거치대의 거는 점에 방패와 검을 건다. 거는 점은 (x, 높이, 벽에서 나온 거리)다.
		for mk in a.get("mounts", {}):
			var m: Dictionary = a.mounts[mk]
			if m.get("item") == null: continue
			_furniture_node(m.item, house_tf * local * Transform3D(Basis(), Vector3(m.pos[0], m.pos[1], m.pos[2])))
		# 충돌 상자: 집의 좌표에 축을 맞춘 상자다. yaw가 90도의 배수가 아니면 감싸는 상자로 넓힌다.
		if a.has("collide"):
			var c := Vector2(a.collide.c[0], a.collide.c[1]).rotated(-yaw) + Vector2(s.pos[0], s.pos[1])
			var h := Vector2(a.collide.h[0], a.collide.h[1])
			var cs := absf(cos(yaw))
			var sn := absf(sin(yaw))
			h = Vector2(h.x * cs + h.y * sn, h.x * sn + h.y * cs)
			obstacles.insert(0, {"box": true, "c": c, "h": h, "furniture": slot})
		var use := Vector3.ZERO
		var use_yaw := 0.0
		if a.has("use"):
			var u3 := house_tf * local * Vector3(a.use.pos[0], 0, a.use.pos[1])
			use = u3
			use_yaw = HOUSE_YAW + yaw + deg_to_rad(float(a.use.get("yaw", 180)))
		furniture[slot] = {"node": node, "asset": asset, "use": Vector2(use.x, use.z), "yaw": use_yaw}

func _furniture_node(asset: String, tf: Transform3D) -> Node3D:
	var path := "res://assets/furniture/%s.glb" % asset
	if not ResourceLoader.exists(path): return null
	var node: Node3D = load(path).instantiate()
	node.transform = tf
	_add("furniture", node)
	for mi in node.find_children("*", "MeshInstance3D", true, false):
		mi.layers = INTERIOR_LAYER
		# 집 안에는 햇빛이 거의 들지 않는다. 해의 그림자 지도에 가구를 그리지 않아 그리는 횟수를 아낀다.
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		for i in mi.mesh.get_surface_count():
			var mat = mi.mesh.surface_get_material(i)
			if not (mat is StandardMaterial3D): continue
			var m: StandardMaterial3D = mat.duplicate()
			# 꼭짓점 색(판자마다의 밝기, 담요와 양털의 그늘)을 텍스처의 색에 곱한다. glTF의 색은 선형이다.
			m.vertex_color_use_as_albedo = true
			m.vertex_color_is_srgb = false
			m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
			# Godot은 glTF의 반사(KHR_materials_specular)를 읽지 않는다. 쇠가 아닌 것은 낮춘다.
			if m.metallic < 0.5: m.metallic_specular = 0.25
			mi.set_surface_override_material(i, m)
	return node

# 화덕의 불이 흔들린다
func tick(dt: float) -> void:
	if hearth_light == null: return
	fire_t += dt
	var f := 0.82 + 0.12 * fire_noise.get_noise_1d(fire_t * 7.0) + 0.06 * fire_noise.get_noise_1d(fire_t * 23.0 + 40.0)
	hearth_light.light_energy = hearth_base * f

# ---------------------------------------------------------------- 바위

# 바위의 메시: 이십면체를 세 번 쪼개고, 노이즈로 울퉁불퉁하게 만들고, 바닥을 깎는다.
func _rock_mesh(seed: int) -> ArrayMesh:
	var t := (1.0 + sqrt(5.0)) / 2.0
	var v := [Vector3(-1, t, 0), Vector3(1, t, 0), Vector3(-1, -t, 0), Vector3(1, -t, 0),
		Vector3(0, -1, t), Vector3(0, 1, t), Vector3(0, -1, -t), Vector3(0, 1, -t),
		Vector3(t, 0, -1), Vector3(t, 0, 1), Vector3(-t, 0, -1), Vector3(-t, 0, 1)]
	for i in v.size(): v[i] = v[i].normalized()
	var f := [[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4], [11, 10, 2],
		[10, 7, 6], [7, 1, 8], [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11],
		[6, 2, 10], [8, 6, 7], [9, 8, 1]]
	for _k in 3:
		var cache := {}
		var nf := []
		for tri in f:
			var m := []
			for e in 3:
				var a: int = tri[e]
				var b: int = tri[(e + 1) % 3]
				var key := Vector2i(mini(a, b), maxi(a, b))
				if not cache.has(key):
					v.append(((v[a] + v[b]) * 0.5).normalized())
					cache[key] = v.size() - 1
				m.append(cache[key])
			nf.append([tri[0], m[0], m[2]])
			nf.append([tri[1], m[1], m[0]])
			nf.append([tri[2], m[2], m[1]])
			nf.append([m[0], m[1], m[2]])
		f = nf
	var n := FastNoiseLite.new()
	n.seed = seed
	n.frequency = 0.9
	n.fractal_octaves = 4
	var sq := rng.randf_range(0.55, 0.8)
	var pts := PackedVector3Array()
	for p in v:
		var d: float = 1.0 + 0.32 * n.get_noise_3dv(p * 1.0) + 0.1 * n.get_noise_3dv(p * 3.3 + Vector3(5, 5, 5))
		var q: Vector3 = p * d
		q.y *= sq
		q.x *= rng.randf_range(0.98, 1.02)
		if q.y < -0.18: q.y = -0.18 + (q.y + 0.18) * 0.25
		pts.append(q)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for p in pts: st.add_vertex(p)
	for tri in f:
		st.add_index(tri[0])
		st.add_index(tri[2])
		st.add_index(tri[1])
	st.generate_normals()
	return st.commit()

func _rocks() -> void:
	var meshes := []
	for i in 5: meshes.append(_rock_mesh(100 + i))
	var mat := _shader_mat("res://shaders/rock.gdshader")
	# 울타리 안의 바위는 주인공이 비켜 간다
	var inside := [[6.5, 3.0, 0.75], [-5.0, 8.5, 0.55], [-11.0, -4.0, 0.9], [3.0, -12.5, 0.6], [12.5, -7.0, 0.45],
		[-3.5, -6.5, 0.38], [10.0, 9.5, 0.7], [-14.5, 6.0, 0.5]]
	for it in inside:
		if in_house(it[0], it[1], it[2] + 1.5): continue
		_place_rock(meshes, mat, it[0], it[1], it[2], true)
	# 울타리 밖의 바위와 큰 바위
	var placed := 0
	while placed < 46:
		var a := rng.randf() * TAU
		var r := rng.randf_range(FENCE_RADIUS + 2.0, 120.0)
		var s := rng.randf_range(0.5, 1.6) * (1.0 + r / 40.0)
		if rng.randf() < 0.12: s *= 2.2
		_place_rock(meshes, mat, cos(a) * r, sin(a) * r, s, false)
		placed += 1

func _place_rock(meshes: Array, mat: Material, x: float, z: float, s: float, obstacle: bool) -> void:
	var mi := MeshInstance3D.new()
	mi.mesh = meshes[rng.randi() % meshes.size()]
	mi.material_override = mat
	mi.scale = Vector3.ONE * s
	mi.rotation = Vector3(rng.randf_range(-0.12, 0.12), rng.randf() * TAU, rng.randf_range(-0.12, 0.12))
	# 비탈에서도 바위가 뜨지 않게, 바위가 덮는 자리의 가장 낮은 땅에 맞춰 묻는다
	var ground := height(x, z)
	for k in 8:
		var a := TAU * k / 8.0
		ground = minf(ground, height(x + cos(a) * s * 0.9, z + sin(a) * s * 0.9))
	mi.position = Vector3(x, ground - 0.06 * s, z)
	_add("rocks", mi)
	if obstacle:
		obstacles.append({"x": x, "z": z, "r": s * 0.95})

# ---------------------------------------------------------------- 울타리

func _fence() -> void:
	var mat := ShaderMaterial.new()
	mat.shader = load("res://shaders/wood.gdshader")
	mat.set_shader_parameter("noise_b", noise_b)
	var n := int(round(TAU * FENCE_RADIUS / 2.6))
	var post := BoxMesh.new()
	post.size = Vector3(0.13, 1.25, 0.13)
	var rail := BoxMesh.new()
	rail.size = Vector3(0.07, 0.09, 1.0)
	var mm_post := MultiMesh.new()
	mm_post.transform_format = MultiMesh.TRANSFORM_3D
	mm_post.mesh = post
	mm_post.instance_count = n
	var mm_rail := MultiMesh.new()
	mm_rail.transform_format = MultiMesh.TRANSFORM_3D
	mm_rail.mesh = rail
	mm_rail.instance_count = n * 2
	var tops := []
	for i in n:
		var a := TAU * (i + rng.randf_range(-0.12, 0.12)) / n
		var p := Vector3(cos(a) * FENCE_RADIUS, 0.55, sin(a) * FENCE_RADIUS)
		var b := Basis(Vector3.UP, -a + rng.randf_range(-0.3, 0.3))
		b = Basis(Vector3(1, 0, 0), rng.randf_range(-0.04, 0.04)) * b
		mm_post.set_instance_transform(i, Transform3D(b, p))
		tops.append(p)
	for i in n:
		var p0: Vector3 = tops[i]
		var p1: Vector3 = tops[(i + 1) % n]
		for j in 2:
			var y := 0.38 + 0.42 * j + rng.randf_range(-0.03, 0.03)
			var a0 := Vector3(p0.x, y, p0.z)
			var a1 := Vector3(p1.x, y + rng.randf_range(-0.04, 0.04), p1.z)
			var mid := (a0 + a1) * 0.5
			var dirv := a1 - a0
			var b := Basis.looking_at(dirv.normalized(), Vector3.UP)
			b = b * Basis.from_scale(Vector3(1, 1, dirv.length() + 0.12))
			mm_rail.set_instance_transform(i * 2 + j, Transform3D(b, mid))
	for mm in [mm_post, mm_rail]:
		var mi := MultiMeshInstance3D.new()
		mi.multimesh = mm
		mi.material_override = mat
		_add("fence", mi)

# ---------------------------------------------------------------- 자작나무

# 잎 그림: 작은 잎을 여러 장 그려 넣는다.
func _leaf_texture() -> ImageTexture:
	var size := 256
	var img := Image.create(size, size, false, Image.FORMAT_RGBA8)
	img.fill(Color(0.2, 0.3, 0.1, 0.0))
	var lr := RandomNumberGenerator.new()
	lr.seed = 4
	for k in 150:
		var cx := lr.randf_range(18, size - 18)
		var cy := lr.randf_range(18, size - 18)
		# 가운데에 잎이 몰려 있고 가장자리는 성기다
		var dc := Vector2(cx - size / 2.0, cy - size / 2.0).length() / (size / 2.0)
		if lr.randf() < dc * dc: continue
		var a := lr.randf_range(8.0, 15.0)
		var b := a * lr.randf_range(0.55, 0.7)
		var ang := lr.randf() * TAU
		var ca := cos(ang)
		var sa := sin(ang)
		var col := Color(0.28, 0.42, 0.10).lerp(Color(0.52, 0.62, 0.20), lr.randf())
		col = col.lerp(Color(0.62, 0.58, 0.22), lr.randf() * 0.25)
		var lit := lr.randf_range(0.8, 1.1)
		for py in range(int(cy - a - 1), int(cy + a + 2)):
			for px in range(int(cx - a - 1), int(cx + a + 2)):
				if px < 0 or py < 0 or px >= size or py >= size: continue
				var dx := px - cx
				var dy := py - cy
				var u := dx * ca + dy * sa
				var v := -dx * sa + dy * ca
				var bb := b * (1.0 - 0.55 * maxf(0.0, u / a)) # 끝이 뾰족한 잎
				if (u / a) * (u / a) + (v / bb) * (v / bb) < 1.0:
					var vein := 1.0 - 0.18 * exp(-v * v * 1.5)
					var shade := lit * (0.85 + 0.15 * (u / a)) * vein
					img.set_pixel(px, py, Color(col.r * shade, col.g * shade, col.b * shade, 1.0))
	img.generate_mipmaps()
	return ImageTexture.create_from_image(img)

func _crown_mesh(seed: int) -> ArrayMesh:
	var cr := RandomNumberGenerator.new()
	cr.seed = seed
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var center := Vector3(0, 6.2, 0)
	var rad := Vector3(2.3, 3.2, 2.3)
	for k in 130:
		var d := Vector3(cr.randf_range(-1, 1), cr.randf_range(-1, 1), cr.randf_range(-1, 1))
		if d.length() > 1.0: d = d.normalized() * cr.randf()
		var c := center + d * rad
		var nrm := ((c - center) / rad + Vector3(0, 0.35, 0)).normalized()
		var s := cr.randf_range(1.1, 1.7)
		var ax := Vector3(cr.randf_range(-1, 1), cr.randf_range(-0.4, 0.4), cr.randf_range(-1, 1)).normalized()
		var up := ax.cross(Vector3(cr.randf_range(-1, 1), 1.0, cr.randf_range(-1, 1))).normalized()
		var right := ax.cross(up).normalized()
		# 안쪽과 아래쪽의 잎은 그늘이 진다
		var shade := clampf(0.35 + 0.5 * d.length() + 0.25 * d.y, 0.0, 1.0)
		var corners := [c - right * s * 0.5 - up * s * 0.5, c + right * s * 0.5 - up * s * 0.5,
			c + right * s * 0.5 + up * s * 0.5, c - right * s * 0.5 + up * s * 0.5]
		var uvs := [Vector2(0, 1), Vector2(1, 1), Vector2(1, 0), Vector2(0, 0)]
		for tri in [[0, 1, 2], [0, 2, 3]]:
			for q in tri:
				st.set_normal(nrm)
				st.set_color(Color(shade, 0, 0))
				st.set_uv(uvs[q])
				st.add_vertex(corners[q])
	return st.commit()

func _trees() -> void:
	var leaf_mat := ShaderMaterial.new()
	leaf_mat.shader = load("res://shaders/leaves.gdshader")
	leaf_mat.set_shader_parameter("leaf_tex", _leaf_texture())
	var bark := ShaderMaterial.new()
	bark.shader = load("res://shaders/bark.gdshader")
	bark.set_shader_parameter("noise_a", noise_a)
	bark.set_shader_parameter("noise_b", noise_b)
	var crowns := [_crown_mesh(1), _crown_mesh(2), _crown_mesh(3)]
	var trunk := CylinderMesh.new()
	trunk.top_radius = 0.05
	trunk.bottom_radius = 0.17
	trunk.height = 8.5
	trunk.radial_segments = 10
	trunk.rings = 6
	# 자작나무 숲: 몇 무리로 모여 난다
	var groves := [[-28.0, 14.0, 7], [31.0, -6.0, 6], [6.0, 36.0, 8], [-18.0, -34.0, 6], [44.0, 30.0, 5], [-52.0, -8.0, 7], [22.0, -52.0, 6]]
	for g in groves:
		for k in int(g[2]):
			var x: float = g[0] + rng.randf_range(-7, 7)
			var z: float = g[1] + rng.randf_range(-7, 7)
			if sqrt(x * x + z * z) < FENCE_RADIUS + 3.5: continue
			var s := rng.randf_range(0.75, 1.2)
			var root := Node3D.new()
			root.position = Vector3(x, height(x, z) - 0.35, z)
			root.rotation = Vector3(rng.randf_range(-0.06, 0.06), rng.randf() * TAU, rng.randf_range(-0.06, 0.06))
			root.scale = Vector3.ONE * s
			_add("trees", root)
			var tm := MeshInstance3D.new()
			tm.mesh = trunk
			tm.position.y = trunk.height / 2.0
			var bm: ShaderMaterial = bark.duplicate()
			bm.set_shader_parameter("seed", rng.randf())
			tm.material_override = bm
			root.add_child(tm)
			var cm := MeshInstance3D.new()
			cm.mesh = crowns[rng.randi() % crowns.size()]
			cm.material_override = leaf_mat
			root.add_child(cm)

# ---------------------------------------------------------------- 풀

# 풀 다발의 메시: 가는 잎 여덟 장이 뿌리에서 조금씩 벌어져 휘어 오른다. UV.y는 잎의 높이(0~1)다.
# 풀은 짧게 둔다(8~24 cm). 사람이 걷고 뛰는 것을 보려면 발이 보여야 하기 때문이다. (Claude가 정한 결정)
func _clump_mesh() -> ArrayMesh:
	var cr := RandomNumberGenerator.new()
	cr.seed = 77
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var segs := 2
	for b in 10:
		var ang := cr.randf() * TAU
		var dir := Vector3(cos(ang), 0, sin(ang))
		var side := Vector3(-dir.z, 0, dir.x)
		var base := Vector3(cr.randf_range(-0.2, 0.2), 0, cr.randf_range(-0.2, 0.2))
		var h := cr.randf_range(0.08, 0.24)
		var lean := h * cr.randf_range(0.2, 0.6)
		var wb := cr.randf_range(0.008, 0.014)
		var col := []
		for i in segs + 1:
			var t := float(i) / segs
			var c := base + dir * lean * t * t + Vector3(0, h * t, 0)
			var hw := wb * (1.0 - t * 0.6) if i < segs else 0.0
			col.append([c - side * hw, c + side * hw, t])
		for i in segs:
			var a0: Array = col[i]
			var a1: Array = col[i + 1]
			var quad := [[a0[0], a0[2]], [a0[1], a0[2]], [a1[1], a1[2]], [a1[0], a1[2]]]
			var tris := [[0, 1, 2], [0, 2, 3]] if i < segs - 1 else [[0, 1, 2]]
			for tri in tris:
				for q in tri:
					st.set_normal(-dir)
					st.set_uv(Vector2(0.5, quad[q][1]))
					st.add_vertex(quad[q][0])
	return st.commit()

func _grass() -> void:
	var mat := ShaderMaterial.new()
	mat.shader = load("res://shaders/grass.gdshader")
	mat.set_shader_parameter("patch_noise", noise_a)
	var mesh := _clump_mesh()
	var chunk := 8.0
	var half := 4 # 가운데에서 네 칸씩, 8 m 덩어리 8 × 8개 (64 × 64 m)
	for cx in range(-half, half):
		for cz in range(-half, half):
			var x0 := cx * chunk
			var z0 := cz * chunk
			var pts := []
			var tries := int(chunk * chunk * 18.0)
			for k in tries:
				var x := x0 + rng.randf() * chunk
				var z := z0 + rng.randf() * chunk
				var r := sqrt(x * x + z * z)
				var keep := 1.0 if r < FENCE_RADIUS + 1.0 else clampf(1.0 - (r - FENCE_RADIUS) / 12.0, 0.0, 1.0) * 0.6 + 0.1
				if r > 30.0 or rng.randf() > keep: continue
				if _in_rock(x, z, 0.0): continue
				if rng.randf() > yard_grass(x, z): continue
				pts.append(Vector3(x, height(x, z), z))
			if pts.is_empty(): continue
			pts.shuffle() # 화질을 낮출 때 앞쪽 일부만 그려도 고르게 성기도록
			var mm := MultiMesh.new()
			mm.transform_format = MultiMesh.TRANSFORM_3D
			mm.use_custom_data = true
			mm.mesh = mesh
			mm.instance_count = pts.size()
			for i in pts.size():
				var s := rng.randf_range(0.7, 1.25)
				var b := Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3(s, s * rng.randf_range(0.8, 1.2), s))
				mm.set_instance_transform(i, Transform3D(b, pts[i]))
				mm.set_instance_custom_data(i, Color(rng.randf(), 0, 0, 0))
			var mi := MultiMeshInstance3D.new()
			mi.multimesh = mm
			mi.material_override = mat
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			add_child(mi)
			grass_chunks.append(mi)
			grass_counts.append(pts.size())
			grass_centers.append(Vector2(x0 + chunk / 2.0, z0 + chunk / 2.0))

func _in_rock(x: float, z: float, margin: float) -> bool:
	for o in obstacles:
		if not o.has("x"): continue
		if Vector2(x - o.x, z - o.z).length() < o.r * 0.8 + margin: return true
	return false

# 들꽃: 흰 꽃과 노란 꽃이 풀 사이에 드문드문 핀다
func _flowers() -> void:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var petals := 6
	var hgt := 0.34
	for i in petals:
		var a0 := TAU * i / petals
		var a1 := TAU * (i + 0.5) / petals
		var a2 := TAU * (i + 1) / petals
		var c := Vector3(0, hgt, 0)
		for p in [c, Vector3(cos(a1) * 0.035, hgt + 0.004, sin(a1) * 0.035), Vector3(cos(a2) * 0.012, hgt, sin(a2) * 0.012)]:
			st.set_normal(Vector3.UP)
			st.set_uv(Vector2(1, 1))
			st.add_vertex(p)
		for p in [c, Vector3(cos(a0) * 0.012, hgt, sin(a0) * 0.012), Vector3(cos(a1) * 0.035, hgt + 0.004, sin(a1) * 0.035)]:
			st.set_normal(Vector3.UP)
			st.set_uv(Vector2(1, 1))
			st.add_vertex(p)
	# 줄기
	for p in [Vector3(-0.004, 0, 0), Vector3(0.004, 0, 0), Vector3(0.0, hgt, 0)]:
		st.set_normal(Vector3(0, 0, 1))
		st.set_uv(Vector2(0, 0))
		st.add_vertex(p)
	var mesh := st.commit()
	var mat := ShaderMaterial.new()
	var sh := Shader.new()
	sh.code = """
shader_type spatial;
render_mode cull_disabled, world_vertex_coords;
global uniform float wind_strength;
global uniform vec3 hero_pos;
varying vec3 col;
varying float petal;
void vertex() {
	vec3 root = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	float h = clamp((VERTEX.y - root.y) / 0.34, 0.0, 1.0);
	VERTEX.x += sin(TIME * 2.1 + root.x * 0.4 + INSTANCE_CUSTOM.r * 6.0) * 0.03 * h * wind_strength;
	vec2 away = root.xz - hero_pos.xz;
	float push = 1.0 - smoothstep(0.15, 0.6, length(away));
	VERTEX.xz += normalize(away + vec2(1e-4)) * push * 0.2 * h;
	VERTEX.y -= push * 0.12 * h;
	col = INSTANCE_CUSTOM.g > 0.5 ? vec3(0.95, 0.93, 0.86) : vec3(0.95, 0.78, 0.18);
	petal = UV.x;
}
void fragment() {
	ALBEDO = mix(vec3(0.16, 0.24, 0.07), col, petal);
	ROUGHNESS = 0.6;
	BACKLIGHT = col * 0.3 * petal;
}
"""
	mat.shader = sh
	var pts := []
	for k in 1400:
		var a := rng.randf() * TAU
		var r := sqrt(rng.randf()) * 30.0
		var x := cos(a) * r
		var z := sin(a) * r
		if _in_rock(x, z, 0.1): continue
		if yard_grass(x, z) < 0.9: continue
		# 꽃은 무리를 지어 핀다
		if noise_hint(x, z) < 0.0: continue
		pts.append(Vector3(x, height(x, z), z))
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_custom_data = true
	mm.mesh = mesh
	mm.instance_count = pts.size()
	for i in pts.size():
		var s := rng.randf_range(0.7, 1.3)
		mm.set_instance_transform(i, Transform3D(Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3.ONE * s), pts[i]))
		mm.set_instance_custom_data(i, Color(rng.randf(), 1.0 if rng.randf() < 0.6 else 0.0, 0, 0))
	var mi := MultiMeshInstance3D.new()
	mi.multimesh = mm
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_add("flowers", mi)

func _add(group: String, n: Node) -> void:
	add_child(n)
	if not perf_groups.has(group): perf_groups[group] = []
	perf_groups[group].append(n)

func noise_hint(x: float, z: float) -> float:
	return hnoise.get_noise_2d(x * 3.0 + 100.0, z * 3.0)

# ---------------------------------------------------------------- 화질

func apply_quality(q: Dictionary) -> void:
	grass_level = q.grass
	update_grass(Vector3.ZERO, true)
	env.ssao_enabled = q.ssao
	env.ssil_enabled = q.ssil
	env.glow_enabled = q.glow
	sun.shadow_blur = 1.6 if q.soft_shadow else 0.8
	RenderingServer.directional_shadow_atlas_set_size(q.shadow_size, true)

# 먼 풀은 성기게 그린다: 카메라에서 14 m까지는 모두, 32 m에서는 30%만 그린다. 먼 풀 다발은 화면에서 몇 픽셀이고,
# 땅의 색이 풀빛이라 빈 곳이 드러나지 않는다. 덩어리마다 그리는 수만 바꾸므로 거의 비용이 없다. (Claude가 정한 결정)
var _grass_cam := Vector2(INF, INF)

# 카메라가 집 안에 있으면 벽 너머의 풀은 그리지 않는다. 문과 앞벽의 창으로 보이는 앞마당(문에서 13 m 안)과,
# 뒷벽의 창으로 보이는 집 뒤(뒷벽에서 6 m 안)만 남긴다. 풀은 장면에서 가장 많은 삼각형이다. (Claude가 정한 결정)
var _grass_inside := false

func update_grass(cam_pos: Vector3, force := false) -> void:
	var c := Vector2(cam_pos.x, cam_pos.z)
	var inside := camera_inside(cam_pos)
	if not force and inside == _grass_inside and c.distance_to(_grass_cam) < 1.0: return
	_grass_cam = c
	_grass_inside = inside
	var door := Vector2.ZERO
	if inside: door = from_house(house_info.door[0], house_info.door[1])
	for i in grass_chunks.size():
		var gc: Vector2 = grass_centers[i]
		var d: float = c.distance_to(gc)
		var f := lerpf(1.0, 0.3, smoothstep(14.0, 32.0, d))
		if inside:
			var l := to_house(gc.x, gc.y)
			var front: bool = l.y > 0.0 and gc.distance_to(door) < 13.0
			var back: bool = l.y < 0.0 and l.y > -house_half().y - 6.0 and absf(l.x) < house_half().x + 3.0
			if not (front or back): f = 0.0
		grass_chunks[i].multimesh.visible_instance_count = int(grass_counts[i] * grass_level * f)

# ---------------------------------------------------------------- 길 막기

# 울타리와 집의 벽은 거의 정면으로 막히면 서고, 비스듬히 막히면 따라 걷는다. 바위와 버팀목은 옆으로 비켜 돈다.
# 반환값: 걸을 방향(Vector2, x와 z), 또는 서야 하면 null
func steer(pos: Vector2, mv: Vector2, body_r: float):
	var d := mv.normalized()
	for o in obstacles:
		var nr := _nearest(o, pos)
		if nr[2]: continue # 벽 속에 들어간 경우는 push_out이 내보낸다
		var to: Vector2 = nr[0] - pos
		var dist := to.length()
		if dist > nr[1] + body_r + 0.05 or dist < 1e-6: continue
		var n := to / dist
		var dot := d.dot(n)
		if dot <= 0: continue
		if o.has("box") or o.has("wall"):
			if dot > 0.9: return null
			d -= dot * n
			continue
		# 비켜 도는 두 방향 가운데 원하는 쪽에 가까운 쪽 (정면이면 왼쪽). 버팀목의 옆면에 닿으면 늘 벽에서 멀어지는
		# 쪽으로 돈다. 반대쪽은 벽과 버팀목 사이의 구석으로 들어가서 막히기 때문이다.
		var cross := d.x * n.y - d.y * n.x
		var side := 1.0 if cross >= 0 else -1.0
		if o.has("out") and (nr[0] as Vector2).distance_to(o.a) > 0.02:
			side = 1.0 if Vector2(n.y, -n.x).dot(o.out) >= 0 else -1.0
		d = Vector2(n.y * side, -n.x * side)
	var r := pos.length()
	if r > WALK_RADIUS - 0.05:
		var n := pos / r
		var dot := d.dot(n)
		if dot > 0.9: return null
		if dot > 0: d -= dot * n
	if d.length() < 1e-3: return null
	return d.normalized()

func push_out(pos: Vector2, body_r: float) -> Vector2:
	for o in obstacles:
		var nr := _nearest(o, pos)
		var c: Vector2 = nr[0]
		if nr[2]:
			pos = c + (c - pos).normalized() * body_r
			continue
		var dv := pos - c
		var d := dv.length()
		var m: float = nr[1] + body_r
		if d < m and d > 1e-6: pos = c + dv / d * m
	var r := pos.length()
	if r > WALK_RADIUS: pos *= WALK_RADIUS / r
	return pos

# 장애물에서 pos에 가장 가까운 점, 그 점에서 몸의 가운데가 떨어져야 하는 거리(몸의 반지름은 빼고),
# pos가 장애물 속에 있는지
func _nearest(o: Dictionary, pos: Vector2) -> Array:
	if o.has("box"):
		var l := to_house(pos.x, pos.y) - (o.c as Vector2)
		var h: Vector2 = o.h
		var q := Vector2(clampf(l.x, -h.x, h.x), clampf(l.y, -h.y, h.y))
		var inside := absf(l.x) < h.x and absf(l.y) < h.y
		if inside: # 가장 가까운 벽으로
			if h.x - absf(l.x) < h.y - absf(l.y): q.x = signf(l.x) * h.x
			else: q.y = signf(l.y) * h.y
		q += o.c
		return [from_house(q.x, q.y), 0.0, inside]
	if o.has("seg"):
		var a: Vector2 = o.a
		var ab: Vector2 = o.b - a
		var l2 := ab.length_squared()
		var t := clampf((pos - a).dot(ab) / l2, 0.0, 1.0) if l2 > 1e-9 else 0.0
		return [a + ab * t, o.r, false]
	return [Vector2(o.x, o.z), o.r, false]
