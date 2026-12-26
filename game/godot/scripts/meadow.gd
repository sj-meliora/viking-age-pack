class_name Meadow
extends Node3D
# 여름 풀밭의 식물 (#31, Claude가 정한 결정). 풀밭이 한 가지 풀잎으로만 되어 있고, 풀잎이 끝나는 16~26 m 너머는 매끈한 초록
# 면이어서 독립 평가자 둘이 가장 큰 흠으로 꼽았다. 그림(tools/make_meadow.py) 한 장으로 두 가지를 심는다.
# - 가까운 포기: 이삭이 팬 풀과 들꽃. 카메라를 향해 서는 판 하나(삼각형 2개)라서, 메시로 만든 꽃(삼각형 13개)보다 가볍다.
# - 먼 띠: 풀잎이 옅어지는 14 m부터 62 m까지 낮은 풀의 띠를 세운다. 여름에는 키 큰 다발(world.gd의 _tall_tufts, 삼각형 15개)을 대신한다.
# 다른 계절에는 예전의 꽃과 다발을 쓴다.

const TILE := 24.0
const NEAR_FAR := 34.0  # 가까운 포기가 보이는 거리 (m)
const BAND_FAR := 62.0  # 먼 띠가 보이는 거리 (m)
const BAND_M2 := 1.6    # 먼 띠 하나가 맡는 넓이 (m²)
const TRIES := 2.2      # 1 m²마다 심어 보는 포기의 수

var w: World
var mats: Array[ShaderMaterial] = []

func build(world: World) -> void:
	w = world
	if not ResourceLoader.exists("res://assets/ground/meadow_plants.png"): return
	var args := OS.get_cmdline_user_args()
	if args.has("--meadow=0"): return # 시험용: 전의 풀밭
	_plants()
	_bands()

func ready_for(season: String) -> bool:
	return season == "summer" and not mats.is_empty()

func _mat(band: float) -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.shader = load("res://shaders/meadow_plant.gdshader")
	m.set_shader_parameter("noise_a", w.noise_a)
	m.set_shader_parameter("tex", load("res://assets/ground/meadow_plants.png"))
	m.set_shader_parameter("band", band)
	mats.append(m)
	return m

# 풀밭인지: 길, 마당, 밭, 자갈에는 심지 않는다
func _meadow(x: float, z: float, low: float) -> bool:
	return w.grass_density(x, z) >= low and w.farm.grass_keep(x, z) >= 0.95 and w.yard_grass(x, z) >= 0.85

func _noise(seed: int, size: float) -> FastNoiseLite:
	var n := FastNoiseLite.new()
	n.seed = seed
	n.frequency = 1.0 / size
	return n

func _plants() -> void:
	var r := RandomNumberGenerator.new()
	r.seed = 8451
	var yellow := _noise(61, 15.0)
	var white := _noise(62, 17.0)
	var violet := _noise(63, 13.0)
	var tall := _noise(64, 8.0)
	var tiles := {}
	for k in int(242.0 * 94.0 * TRIES):
		var x := r.randf_range(-92.0, 150.0)
		var z := r.randf_range(-60.0, 34.0)
		var u := r.randf()
		var v := r.randf()
		var c := Color(r.randf(), 0.0, r.randf(), r.randf_range(0.80, 1.15))
		var side := r.randf()
		var ny := yellow.get_noise_2d(x, z)
		var nw := white.get_noise_2d(x, z)
		var nv := violet.get_noise_2d(x, z)
		var nt := tall.get_noise_2d(x, z)
		var kind := 0
		var p := 0.0
		if ny > 0.16 and v < 0.62:
			kind = 2
			p = smoothstep(0.16, 0.42, ny) * 0.9
		elif nw > 0.18 and v < 0.62:
			kind = 3 if v < 0.42 else 6
			p = smoothstep(0.18, 0.42, nw) * 0.85
		elif nv > 0.24 and v < 0.55:
			kind = 5
			p = smoothstep(0.24, 0.46, nv) * 0.8
		else:
			kind = 0 if side < 0.52 else (1 if side < 0.80 else (4 if side < 0.86 else 7))
			p = 0.10 + 0.75 * smoothstep(0.0, 0.40, nt)
		if u > p or not _meadow(x, z, 0.8): continue
		c.g = (kind + 0.5) / 8.0
		c.a *= clampf(w.farm.grass_height(x, z), 0.6, 1.1)
		_put(tiles, Vector3(x, w.height(x, z) - 0.01, z), Vector2.ZERO, c)
	_tiles(tiles, _mat(0.0), NEAR_FAR, "flowers")

func _bands() -> void:
	var r := RandomNumberGenerator.new()
	r.seed = 8452
	var patch := _noise(65, 9.0)
	var bloom := _noise(61, 15.0) # 가까운 노란 꽃과 같은 자리에 꽃이 섞인 띠가 선다
	var step := sqrt(BAND_M2)
	var tiles := {}
	for i in int(242.0 / step):
		for j in int(94.0 / step):
			var x := -92.0 + (i + r.randf()) * step
			var z := -60.0 + (j + r.randf()) * step
			var u := r.randf()
			var c := Color(r.randf(), 0.0, r.randf(), r.randf_range(0.7, 1.15))
			var n := patch.get_noise_2d(x, z)
			if u > 0.62 + 0.8 * n or not _meadow(x, z, 0.6): continue
			c.g = 1.0 if bloom.get_noise_2d(x, z) > 0.10 else 0.0
			c.a *= clampf(w.farm.grass_height(x, z), 0.5, 1.1) * (0.85 + 0.5 * n)
			var g := Vector2(w.height(x + 0.6, z) - w.height(x - 0.6, z), w.height(x, z + 0.6) - w.height(x, z - 0.6)) / 1.2
			_put(tiles, Vector3(x, w.height(x, z), z), g, c)
	_tiles(tiles, _mat(1.0), BAND_FAR, "talltufts")

func _put(tiles: Dictionary, p: Vector3, grad: Vector2, c: Color) -> void:
	var key := Vector2i(floori(p.x / TILE), floori(p.z / TILE))
	if not tiles.has(key): tiles[key] = []
	tiles[key].append([p, grad, c])

func _tiles(tiles: Dictionary, mat: ShaderMaterial, far: float, group: String) -> void:
	var quad := QuadMesh.new()
	quad.size = Vector2.ONE
	quad.material = mat
	for key in tiles:
		var at := Vector3((key.x + 0.5) * TILE, 0.0, (key.y + 0.5) * TILE)
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.use_custom_data = true
		mm.mesh = quad
		mm.instance_count = tiles[key].size()
		for i in tiles[key].size():
			var q: Array = tiles[key][i]
			# 땅의 기울기를 기저의 y에 실어 보낸다: 셰이더가 띠의 두 끝을 땅에 붙인다
			mm.set_instance_transform(i, Transform3D(Basis(Vector3(1, q[1].x, 0), Vector3.UP, Vector3(0, q[1].y, 1)), q[0] - at))
			mm.set_instance_custom_data(i, q[2])
		var mi := MultiMeshInstance3D.new()
		mi.multimesh = mm
		mi.position = at
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.extra_cull_margin = 1.0
		mi.visibility_range_end = far + TILE * 0.75
		add_child(mi)
		if not w.perf_groups.has(group): w.perf_groups[group] = []
		w.perf_groups[group].append(mi)
