class_name Yard
extends Node3D
# 마당 둘레의 우물, 장작더미, 창고, 돼지우리의 움막과 여물통 (#20). 모양은 pipeline/structures/yard.py가 만든
# assets/farm/yard.glb에서, 자리는 pipeline/structures/farm_layout.py가 적은 data/farm.json에서 가져온다.
# 해변의 선착장, 배, 덕장, 통, 훈제막(#21, beach.py의 beach.glb)도 같은 방법으로 놓는다.
# 나무, 뗏장, 풀, 돌은 롱하우스의 재질을, 짚은 건초더미의 재질을 함께 쓴다. 그래서 텍스처가 늘지 않는다. (Claude가 정한 결정)

const CAM_MARGIN := 0.22 # 카메라를 벽에서 떼어 놓는 거리 (m)

var w: World
var footprints := [] # 풀이 나지 않는 밑자리: [가운데 (x, z), 돌린 각도, 반폭]
var boats := [] # 물에 떠서 흔들리는 것: [노드, 놓은 자리]
var solids := [] # 카메라가 들어가면 안 되는 건물: {tf(세계 → 물체), roof}

var mats := {}

func build(world: World) -> void:
	w = world
	if not w.farm.info.has("yard"): return
	_materials()
	_place("yard", w.farm.info.yard)
	_place("beach", w.farm.info.get("beach", []))
	_place("training", w.farm.info.get("training", [])) # 수련장 (#22, training.py)

func _materials() -> void:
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
	# 덕장의 말린 대구: 바람에 조금 흔들린다. 함지에 담긴 것(cod)은 흔들리지 않는다
	if ResourceLoader.exists("res://assets/farm/fish.png"):
		for k in ["fish", "cod"]:
			var fm: ShaderMaterial = w._shader_mat("res://shaders/fish.gdshader")
			fm.set_shader_parameter("tex", load("res://assets/farm/fish.png"))
			fm.set_shader_parameter("sway", 0.05 if k == "fish" else 0.0)
			mats[k] = fm

# kind: assets/farm/<kind>.glb와 data/<kind>.json. 성능을 잴 때 쓰는 무리의 이름이기도 하다
func _place(kind: String, items: Array) -> void:
	if items.is_empty() or not ResourceLoader.exists("res://assets/farm/%s.glb" % kind): return
	var shape: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://data/%s.json" % kind))
	var scn: Node = (load("res://assets/farm/%s.glb" % kind) as PackedScene).instantiate()
	var meshes := {}
	for mi in scn.find_children("*", "MeshInstance3D", true, false): meshes[String(mi.name)] = mi.mesh
	scn.free()
	var batch := {} # 묶음 이름 → {재질 이름 → SurfaceTool}
	for it in items:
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
			if inf.walls.is_empty(): # 말뚝처럼 둥근 것 하나뿐이면 그 둘레가 밑자리다
				lo = Vector2(inf.block[0], -inf.block[1]) - Vector2.ONE * float(inf.block[2])
				hi = Vector2(inf.block[0], -inf.block[1]) + Vector2.ONE * float(inf.block[2])
		if lo.x < hi.x:
			var mid := tf * Vector3((lo.x + hi.x) * 0.5, 0, (lo.y + hi.y) * 0.5)
			footprints.append([Vector2(mid.x, mid.z), float(it.yaw), (hi - lo) * 0.5])
		# 높이: 밑자리의 네 귀와 가운데에서 가장 낮은 땅에 맞춘다. 선착장과 배는 물의 높이(0)에 맞춘다
		var y := 0.0
		if not inf.get("level", false):
			y = w.height(c.x, c.y)
			for q in [lo, hi, Vector2(lo.x, hi.y), Vector2(hi.x, lo.y)]:
				var g := tf * Vector3(q.x, 0, q.y)
				y = minf(y, w.height(g.x, g.z))
		tf.origin.y = y
		for key in [nm, nm + "_grass", nm + "_refl"]:
			if not meshes.has(key): continue
			# 뗏장 지붕의 풀 카드 대신 마당의 풀 다발을 심는다 (world.gd의 _roof_grass, #32)
			if key.ends_with("_grass") and meshes[key].get_surface_count() == 1 and nm in ["storehouse", "smokehouse"]: continue
			# 가까이 모여 있는 것은 재질마다 한 메시로 합쳐 그리는 횟수를 줄인다: 수련장 전체, 덕장 셋과 함지
			var group := "all" if kind == "training" else ("racks" if nm.begins_with("rack") or nm == "tubs" else "")
			if group != "":
				if not batch.has(group): batch[group] = {}
				for i in meshes[key].get_surface_count():
					var mn: String = meshes[key].surface_get_material(i).resource_name
					if not batch[group].has(mn): batch[group][mn] = SurfaceTool.new()
					batch[group][mn].append_from(meshes[key], i, tf)
				continue
			var mi := MeshInstance3D.new()
			mi.mesh = meshes[key]
			mi.transform = tf
			for i in mi.mesh.get_surface_count():
				var bm: Material = mi.mesh.surface_get_material(i)
				if bm != null and mats.has(bm.resource_name): mi.set_surface_override_material(i, mats[bm.resource_name])
			# 지붕의 풀 카드는 그림자를 드리우지 않는다 (롱하우스와 같다)
			if key.ends_with("_grass"): mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			# 물 밑을 뺀 판은 물에 비치는 그림에만 그린다
			if key.ends_with("_refl"):
				mi.layers = World.REFLECT_LAYER
				mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			w._add(kind, mi)
			if inf.get("bob", false): boats.append([mi, tf])
		# 기대 놓은 방패: 전리품 거치대의 방패와 같은 메시다. 26 m 안에서만 그리고, 그림자는 걸상의 것으로 충분하다
		for p in inf.get("props", []):
			var path := "res://assets/furniture/%s.glb" % p[0]
			if not ResourceLoader.exists(path): continue
			var node: Node3D = load(path).instantiate()
			node.transform = tf * Transform3D(Basis(Vector3.RIGHT, -deg_to_rad(p[4])) * Basis(Vector3.BACK, deg_to_rad(p[5])), Vector3(p[1], p[2], p[3]))
			w._add(kind, node)
			for sm in node.find_children("*", "MeshInstance3D", true, false):
				sm.visibility_range_end = 26.0
				sm.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
				# 방패의 색은 어두운 집 안에 맞춘 것이라 햇빛 아래에서는 새하얗다. 볕에 바래고 흙이 묻은 만큼 낮춘다
				for i in sm.mesh.get_surface_count():
					var pm: Material = sm.mesh.surface_get_material(i)
					if pm is BaseMaterial3D:
						if not mats.has(pm): # 두 방패가 같은 재질을 나눠 쓴다
							mats[pm] = pm.duplicate()
							mats[pm].albedo_color = pm.albedo_color * Color(0.62, 0.57, 0.48)
						sm.set_surface_override_material(i, mats[pm])
		if inf.has("smoke"): w.add_smoke(tf * Vector3(inf.smoke[0], inf.smoke[2], -inf.smoke[1]), 0.42, 0.24, 20)
		if inf.has("roof"): solids.append({"tf": tf.affine_inverse(), "roof": inf.roof})
	for group in batch:
		var am := ArrayMesh.new()
		for mn in batch[group]:
			batch[group][mn].commit(am)
			if mats.has(mn): am.surface_set_material(am.get_surface_count() - 1, mats[mn])
		var bi := MeshInstance3D.new()
		bi.mesh = am
		w._add(kind, bi)

# 배는 잔물결을 타고 느리게 흔들린다: 위아래 1.5 cm, 좌우로 기울기 1도, 앞뒤로 0.4도. 여러 주기를 섞어서 되풀이가 드러나지 않는다
var _bob_t := 0.0
func _process(dt: float) -> void:
	if boats.is_empty(): return
	_bob_t += dt
	var t := _bob_t
	var y := 0.010 * sin(t * 1.05) + 0.005 * sin(t * 1.73 + 1.1)
	var roll := deg_to_rad(0.7 * sin(t * 0.83 + 0.4) + 0.3 * sin(t * 1.51))
	var pitch := deg_to_rad(0.4 * sin(t * 0.61 + 2.0))
	for b in boats:
		var tf: Transform3D = b[1]
		b[0].transform = Transform3D(tf.basis * Basis.from_euler(Vector3(pitch, 0, roll)), tf.origin + Vector3(0, y, 0))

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
