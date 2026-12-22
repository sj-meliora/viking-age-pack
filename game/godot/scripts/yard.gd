class_name Yard
extends Node3D
# 마당 둘레의 우물, 장작더미, 창고, 돼지우리의 움막과 여물통 (#20). 모양은 pipeline/structures/yard.py가 만든
# assets/farm/yard.glb에서, 자리는 pipeline/structures/farm_layout.py가 적은 data/farm.json에서 가져온다.
# 나무, 뗏장, 풀, 돌은 롱하우스의 재질을, 짚은 건초더미의 재질을 함께 쓴다. 그래서 텍스처가 늘지 않는다. (Claude가 정한 결정)

const CAM_MARGIN := 0.22 # 카메라를 벽에서 떼어 놓는 거리 (m)

var w: World
var footprints := [] # 풀이 나지 않는 밑자리: [가운데 (x, z), 돌린 각도, 반폭]
var solids := [] # 카메라가 들어가면 안 되는 건물: {tf(세계 → 물체), roof}

func build(world: World) -> void:
	w = world
	if not ResourceLoader.exists("res://assets/farm/yard.glb") or not w.farm.info.has("yard"): return
	var shape: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://data/yard.json"))
	var scn: Node = (load("res://assets/farm/yard.glb") as PackedScene).instantiate()
	var meshes := {}
	for mi in scn.find_children("*", "MeshInstance3D", true, false): meshes[String(mi.name)] = mi.mesh
	scn.free()
	var mats := {}
	for k in ["wood", "turf", "grass", "stone"]:
		for mi in w.house.find_children(k, "MeshInstance3D", true, false): mats[k] = mi.get_surface_override_material(0)
	if w.garden != null and w.garden.hay != null: mats["hay"] = w.garden.hay
	# 갓 쪼갠 장작의 속살: 롱하우스의 널과 같은 그림을 누렇고 밝게 칠한다
	if mats.get("wood") is BaseMaterial3D:
		var fresh: BaseMaterial3D = mats.wood.duplicate()
		fresh.albedo_color = Color(1.30, 1.16, 0.92)
		mats["fresh"] = fresh
	# 우물의 돌: 해변과 풀밭의 바위와 같은 칠. 판과 틈의 그림은 큰 벽에 쓰는 것이라 끈다
	var field: ShaderMaterial = w._shader_mat("res://shaders/rock.gdshader")
	field.set_shader_parameter("merged", true)
	field.set_shader_parameter("joint_on", 0.0)
	field.set_shader_parameter("moss_amount", 0.5)
	field.set_shader_parameter("stone_a", Color(0.43, 0.415, 0.385))
	field.set_shader_parameter("stone_b", Color(0.28, 0.27, 0.25))
	mats["field"] = field
	for it in w.farm.info.yard:
		var nm := String(it.name)
		var inf: Dictionary = shape[nm]
		var c := Vector2(it.x, it.z)
		var basis := Basis(Vector3.UP, float(it.yaw))
		var tf := Transform3D(basis, Vector3(c.x, 0, c.y))
		# 길을 막는 선. 물체의 좌표(x 오른쪽, y 뒤쪽)를 게임의 (x, z)로 옮긴다
		var lo := Vector2(INF, INF)
		var hi := Vector2(-INF, -INF)
		var r := float(inf.get("r", 0.05))
		for wl in inf.walls:
			var a := tf * Vector3(wl[0], 0, -wl[1])
			var b := tf * Vector3(wl[2], 0, -wl[3])
			var o := {"seg": true, "a": Vector2(a.x, a.z), "b": Vector2(b.x, b.z), "r": r, "fence": true}
			if a.distance_to(b) > 1.6: o["wall"] = true
			w.add_wall(o)
			for q in [Vector2(wl[0], -wl[1]), Vector2(wl[2], -wl[3])]:
				lo = lo.min(q - Vector2(r, r))
				hi = hi.max(q + Vector2(r, r))
		if inf.has("block"):
			var bp := tf * Vector3(inf.block[0], 0, -inf.block[1])
			w.add_wall({"seg": true, "a": Vector2(bp.x, bp.z), "b": Vector2(bp.x, bp.z), "r": float(inf.block[2]), "fence": true})
		var mid := tf * Vector3((lo.x + hi.x) * 0.5, 0, (lo.y + hi.y) * 0.5)
		footprints.append([Vector2(mid.x, mid.z), float(it.yaw), (hi - lo) * 0.5])
		# 높이: 밑자리의 네 귀와 가운데에서 가장 낮은 땅에 맞춘다
		var y := w.height(c.x, c.y)
		for q in [lo, hi, Vector2(lo.x, hi.y), Vector2(hi.x, lo.y)]:
			var g := tf * Vector3(q.x, 0, q.y)
			y = minf(y, w.height(g.x, g.z))
		tf.origin.y = y
		for key in [nm, nm + "_grass"]:
			if not meshes.has(key): continue
			var mi := MeshInstance3D.new()
			mi.mesh = meshes[key]
			mi.transform = tf
			for i in mi.mesh.get_surface_count():
				var bm: Material = mi.mesh.surface_get_material(i)
				if bm != null and mats.has(bm.resource_name): mi.set_surface_override_material(i, mats[bm.resource_name])
			# 지붕의 풀 카드는 그림자를 드리우지 않는다 (롱하우스와 같다)
			if key.ends_with("_grass"): mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			w._add("yard", mi)
		if inf.has("roof"): solids.append({"tf": tf.affine_inverse(), "roof": inf.roof})

# 카메라가 들어가면 안 되는 곳인가: 창고의 벽과 지붕
func solid(p: Vector3) -> bool:
	for s in solids:
		var l: Vector3 = s.tf * p
		var rf: Dictionary = s.roof
		var ax := absf(l.x)
		var az := absf(l.z)
		if ax > float(rf.half[0]) + float(rf.over[0]) + CAM_MARGIN or az > float(rf.half[1]) + float(rf.over[1]) + CAM_MARGIN: continue
		var under: float = rf.eave + (rf.half[0] - ax) * rf.slope # 이 자리의 지붕널 아랫면
		if l.y > under - CAM_MARGIN and l.y < under + rf.thick + 0.4: return true
		if l.y < under and l.y > rf.floor - CAM_MARGIN and ax < rf.half[0] + CAM_MARGIN and az < rf.half[1] + CAM_MARGIN: return true
	return false
