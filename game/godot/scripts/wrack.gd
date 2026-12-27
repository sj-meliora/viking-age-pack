class_name Wrack
# 밀려온 해초 (#32, Claude가 정한 결정): 물이 높을 때 닿는 줄(땅의 높이 0.42 m쯤)을 따라 마른 해초의 무더기를 띄엄띄엄 놓는다.
# 처음에는 자갈의 칠에 갈색 줄만 넣었는데, 가까이에서는 돌에 밴 얼룩으로 보였다. 위에서 본 그림(tools/make_wrack.py)을 땅의 굴곡에
# 맞춰 눕힌 판에 붙인다. 모두 한 메시라 한 번에 그린다. 겨울에는 눈과 얼음에 묻힌다.

const LINE := 0.42     # 물이 높을 때 닿는 줄의 높이 (terrain.gdshader의 wrack과 같다)
const STEP := 0.24     # 줄을 따라 살피는 간격(m)
const LIFT := 0.022    # 자갈의 칠 위로 띄우는 높이(m)

static func build(w) -> MeshInstance3D:
	if not ResourceLoader.exists("res://assets/ground/wrack.png"): return null
	var r := RandomNumberGenerator.new()
	r.seed = 9127
	var nz := FastNoiseLite.new()
	nz.seed = 77
	nz.frequency = 0.16
	var v := PackedVector3Array()
	var n := PackedVector3Array()
	var uv := PackedVector2Array()
	var idx := PackedInt32Array()
	var last := Vector2(INF, INF)
	var x := -62.0
	while x < 62.0:
		x += STEP
		var pick := r.randf()
		var side := r.randfn(0.0, 1.0)
		var turn := r.randfn(0.0, 0.35)
		var size := r.randf_range(0.62, 1.12)
		var kind := r.randi() % 8
		var flip := r.randf() < 0.5
		# 모인 자리와 빈 자리가 번갈아 나온다
		var m := smoothstep(-0.22, 0.22, nz.get_noise_1d(x))
		if pick > m * 0.85: continue
		var z := _line(w, x, LINE + 0.05 * nz.get_noise_1d(x * 2.3 + 90.0))
		if z == INF: continue
		var a := _line(w, x - 0.5, LINE)
		var b := _line(w, x + 0.5, LINE)
		if a == INF or b == INF or absf(a - b) > 3.0: continue
		var dir := Vector2(1.0, b - a).normalized()
		var p := Vector2(x, z) + Vector2(-dir.y, dir.x) * side * 0.16
		if p.distance_to(last) < 0.34: continue
		if w._splat_at(p.x, p.y).r < 0.25 or w._near_stream(p, 0.4): continue # 줄이 풀밭의 가장자리를 지나는 곳이 많다
		if w.farm != null and w.farm._at(p.x, p.y).r > 0.1: continue # 사람이 다니는 길에서는 밟혀서 남지 않는다
		if _blocked(w, p, size * 0.36): continue
		last = p
		if m < 0.45: kind = 4 + kind % 4 # 성긴 자리에는 부스러기만 남는다
		_patch(w, v, n, uv, idx, p, dir.angle() + turn, size, kind, flip)
	if "--wrack=list" in OS.get_cmdline_user_args(): # 시험용: 놓인 자리를 적는다
		for i in range(0, v.size(), 16): print("해초 ", (v[i] + v[i + 15]) * 0.5)
	if v.is_empty(): return null
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = v
	arr[Mesh.ARRAY_NORMAL] = n
	arr[Mesh.ARRAY_TEX_UV] = uv
	arr[Mesh.ARRAY_INDEX] = idx
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	var mat := StandardMaterial3D.new()
	mat.albedo_texture = load("res://assets/ground/wrack.png")
	mat.albedo_color = Color(1.42, 1.56, 1.80) # 마른 해초의 바랜 갈색. 그대로 두면 그늘에서 돌에 밴 검은 얼룩으로 보였다 (독립 평가)
	mat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA # 자갈 위에 섞어 그려서, 멀어져도 가지가 끊기거나 반짝이지 않는다
	mat.roughness = 0.82
	mat.metallic_specular = 0.25
	mat.texture_repeat = false
	mat.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	mat.cull_mode = BaseMaterial3D.CULL_DISABLED
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return mi

# 물 쪽에서 올라오며 땅의 높이가 h가 되는 z. 없으면 INF
static func _line(w, x: float, h: float) -> float:
	var z := 38.0
	var y0: float = w.height(x, z)
	while z > 6.0:
		z -= 0.4
		var y: float = w.height(x, z)
		if y0 < h and y >= h: return z + 0.4 * (y - h) / maxf(y - y0, 1e-4)
		y0 = y
	return INF

static func _blocked(w, p: Vector2, gap: float) -> bool:
	for o in w.obstacles:
		if o.has("x") and Vector2(o.x, o.z).distance_to(p) < float(o.r) * 0.85 + gap: return true
	return false

# 땅에 눕힌 판 하나: 세 칸씩 나눠 땅의 굴곡을 따른다
static func _patch(w, v: PackedVector3Array, n: PackedVector3Array, uv: PackedVector2Array, idx: PackedInt32Array, p: Vector2, yaw: float, size: float, kind: int, flip: bool) -> void:
	var base := v.size()
	var ax := Vector2(cos(yaw), sin(yaw))
	var az := Vector2(-ax.y, ax.x)
	for j in 4:
		for i in 4:
			var u := Vector2(i / 3.0, j / 3.0)
			var q := p + (ax * (u.x - 0.5) + az * (u.y - 0.5)) * size
			var h: float = w.height(q.x, q.y)
			v.append(Vector3(q.x, h + LIFT, q.y))
			n.append(Vector3(w.height(q.x - 0.3, q.y) - w.height(q.x + 0.3, q.y), 0.6, w.height(q.x, q.y - 0.3) - w.height(q.x, q.y + 0.3)).normalized())
			var t := Vector2(1.0 - u.x if flip else u.x, u.y).clampf(0.01, 0.99)
			uv.append(Vector2((kind % 4 + t.x) / 4.0, (kind / 4 + t.y) / 2.0))
	for j in 3:
		for i in 3:
			var a := base + j * 4 + i
			idx.append_array([a, a + 1, a + 4, a + 1, a + 5, a + 4])
