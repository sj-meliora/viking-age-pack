class_name Yard
extends Node3D
# 마당 둘레의 우물, 장작더미, 창고, 돼지우리의 움막과 여물통 (#20). 모양은 pipeline/structures/yard.py가 만든
# assets/farm/yard.glb에서, 자리는 pipeline/structures/farm_layout.py가 적은 data/farm.json에서 가져온다.
# 해변의 선착장, 배, 덕장, 통, 훈제막(#21, beach.py의 beach.glb)도 같은 방법으로 놓는다.
# 나무, 뗏장, 풀, 돌은 롱하우스의 재질을, 짚은 건초더미의 재질을 함께 쓴다. 그래서 텍스처가 늘지 않는다. (Claude가 정한 결정)

const CAM_MARGIN := 0.22 # 카메라를 벽에서 떼어 놓는 거리 (m)

var w: World
var spots := {} # 놓은 물체의 자리: 이름 → 변환 (training.gd가 말뚝과 과녁을 찾는다)
var footprints := [] # 풀이 나지 않는 밑자리: [가운데 (x, z), 돌린 각도, 반폭]
var oar_mesh: Mesh
var boat_info := {}
var boats := [] # 물에 떠서 흔들리는 것: [노드, 놓은 자리]
var _shields := {} # 바깥용으로 고친 방패의 메시. 두 방패가 나눠 쓴다
# 방패의 색은 어두운 집 안에 맞춘 것이라 햇빛 아래에서는 앞면이 새하얗다. 볕에 바래고 흙이 묻은 만큼 낮춘다.
# 뒷면은 앞면과 재질을 나눠 쓰는 어두운 참나무인데, 기대 놓으면 아래를 보아 빛도 적게 받아서 까맣게 보인다.
# 그래서 재질을 밝히고, 앞을 보는 꼭짓점의 색만 그만큼 낮춘다
func _outdoor_shield(m: Mesh) -> Mesh:
	if _shields.has(m): return _shields[m]
	var back := Color(1.6, 1.6, 1.6) # 재질의 색은 sRGB로, 꼭짓점의 색은 선형으로 곱해진다
	var front := Color(0.62, 0.57, 0.48).srgb_to_linear() * (1.0 / back.srgb_to_linear().r)
	var out := ArrayMesh.new()
	for i in m.get_surface_count():
		var ar := m.surface_get_arrays(i)
		var nn: PackedVector3Array = ar[Mesh.ARRAY_NORMAL]
		var cc: PackedColorArray = ar[Mesh.ARRAY_COLOR]
		for k in cc.size():
			if nn[k].z > -0.5: cc[k] = Color(cc[k].r * front.r, cc[k].g * front.g, cc[k].b * front.b, 1.0)
		ar[Mesh.ARRAY_COLOR] = cc
		out.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, ar)
		var pm: BaseMaterial3D = m.surface_get_material(i).duplicate()
		pm.albedo_color = pm.albedo_color * back
		out.surface_set_material(i, pm)
	_shields[m] = out
	return out

var solids := [] # 카메라가 들어가면 안 되는 건물: {tf(세계 → 물체), roof, room}
# 들어갈 수 있는 창고 (#20): {tf(물체 → 세계), inv, room, roof, seasons: 계절 이름 → 메시}. 안의 모양은 pipeline/structures/larder.py가 만든다
var rooms := []
var season := "summer" # 천장에 걸린 것: summer(늦여름) 또는 winter(겨울). 세계의 계절(world.gd의 set_season)을 따른다

var mats := {}

func build(world: World) -> void:
	w = world
	if not w.farm.info.has("yard"): return
	_materials()
	_place("yard", w.farm.info.yard)
	_place("beach", w.farm.info.get("beach", []))
	_place("training", w.farm.info.get("training", [])) # 수련장 (#22, training.py)

# 식료품 창고의 천장에 걸린 것을 계절에 맞춘다. world.gd의 set_season이 부른다 (#33)
func set_season(s: String) -> void:
	season = s
	for r in rooms:
		for k in r.seasons: r.seasons[k].visible = k == s

func _materials() -> void:
	for k in ["wood", "turf", "grass", "stone"]:
		for mi in w.house.find_children(k, "MeshInstance3D", true, false): mats[k] = mi.get_surface_override_material(0)
	if w.garden != null and w.garden.hay != null: mats["hay"] = w.garden.hay
	# 갓 쪼갠 장작의 속살: 롱하우스의 널과 같은 그림을 누렇고 밝게 칠한다
	if mats.get("wood") is BaseMaterial3D:
		var fresh: BaseMaterial3D = mats.wood.duplicate()
		fresh.albedo_color = Color(1.30, 1.16, 0.92)
		mats["fresh"] = fresh
	# 물에 뜬 배의 널: 같은 그림에 젖은 띠와 물에서 되비친 빛을 더한다 (#60)
	if mats.get("wood") is BaseMaterial3D:
		var hm: ShaderMaterial = w._shader_mat("res://shaders/hull.gdshader")
		var wm: BaseMaterial3D = mats.wood
		hm.set_shader_parameter("color_tex", wm.albedo_texture)
		hm.set_shader_parameter("normal_tex", wm.normal_texture)
		hm.set_shader_parameter("nrm", wm.normal_scale)
		hm.set_shader_parameter("rough", wm.roughness)
		hm.set_shader_parameter("tint", Vector3(wm.albedo_color.srgb_to_linear().r, wm.albedo_color.srgb_to_linear().g, wm.albedo_color.srgb_to_linear().b))
		hm.set_shader_parameter("sea_light", w.hull_light)
		mats["hull"] = hm
		var om: ShaderMaterial = hm.duplicate()
		om.set_shader_parameter("oar", 1.0)
		mats["oar"] = om
	# 감긴 밧줄: 줄과 꼬임을 그림에 둔다 (rope.py). 줄을 하나씩 모형으로 만들면 멀리서 화소보다 가늘어져 일렁인다 (#22)
	if ResourceLoader.exists("res://assets/farm/rope.png"):
		var rp: ShaderMaterial = w._shader_mat("res://shaders/rope.gdshader")
		rp.set_shader_parameter("color_tex", load("res://assets/farm/rope.png"))
		rp.set_shader_parameter("normal_tex", load("res://assets/farm/rope_nrm.png"))
		mats["rope"] = rp
	# 창고 안의 고기, 치즈, 자루, 낟알 (larder.png의 칸). 카메라 가까이 온 것은 비쳐 보이게 한다. 천장에 걸린 고기가
	# 주인공을 가리지 않게 하기 위해서다 (롱하우스의 안 기둥과 같은 방법)
	if ResourceLoader.exists("res://assets/farm/larder.png"):
		var lm := StandardMaterial3D.new()
		lm.albedo_texture = load("res://assets/farm/larder.png")
		lm.vertex_color_use_as_albedo = true
		lm.roughness = 0.72
		lm.metallic_specular = 0.3
		lm.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
		_near_fade(lm)
		mats["larder"] = lm
		if mats.get("wood") is BaseMaterial3D:
			mats["wood_in"] = mats.wood.duplicate()
			_near_fade(mats.wood_in)
	# 우물의 돌: 해변과 풀밭의 바위와 같은 칠. 판과 틈의 그림은 큰 벽에 쓰는 것이라 끈다
	var field: ShaderMaterial = w._shader_mat("res://shaders/rock.gdshader")
	field.set_shader_parameter("merged", true)
	field.set_shader_parameter("joint_on", 0.0)
	field.set_shader_parameter("moss_amount", 0.5)
	field.set_shader_parameter("snow_k", 0.45) # 우물과 디딤돌의 눈은 사람 손과 발에 쓸린다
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

func _near_fade(m: BaseMaterial3D) -> void:
	m.distance_fade_mode = BaseMaterial3D.DISTANCE_FADE_PIXEL_DITHER
	m.distance_fade_min_distance = 0.35
	m.distance_fade_max_distance = 0.9

# kind: assets/farm/<kind>.glb와 data/<kind>.json. 성능을 잴 때 쓰는 무리의 이름이기도 하다
func _place(kind: String, items: Array) -> void:
	if items.is_empty() or not ResourceLoader.exists("res://assets/farm/%s.glb" % kind): return
	var shape: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://data/%s.json" % kind))
	var scn: Node = (load("res://assets/farm/%s.glb" % kind) as PackedScene).instantiate()
	var meshes := {}
	for mi in scn.find_children("*", "MeshInstance3D", true, false): meshes[String(mi.name)] = mi.mesh
	scn.free()
	if meshes.has("oar"): # 배와 노 (#61). 노는 boat_ride.gd가 배에 얹는다
		oar_mesh = meshes.oar
		boat_info = shape.boat
		rack_gaps = shape.rack3.get("gaps", [])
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
		if nm == "rack3": rack_at = tf
		spots[nm] = tf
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
				if bm == null: continue
				var bn := "hull" if bm.resource_name == "wood" and inf.get("bob", false) and not key.ends_with("_refl") and mats.has("hull") else bm.resource_name
				if mats.has(bn): mi.set_surface_override_material(i, mats[bn])
			# 지붕의 풀 카드는 그림자를 드리우지 않는다 (롱하우스와 같다)
			if key.ends_with("_grass"): mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			# 물 밑을 뺀 판은 물에 비치는 그림에만 그린다
			if key.ends_with("_refl"):
				mi.layers = World.REFLECT_LAYER
				mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			w._add(kind, mi)
			if not key.ends_with("_refl"): w.snow_cover(mi)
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
				sm.mesh = _outdoor_shield(sm.mesh)
		if inf.has("smoke"): w.add_smoke(tf * Vector3(inf.smoke[0], inf.smoke[2], -inf.smoke[1]), 0.42, 0.24, 20)
		if inf.has("roof"): solids.append({"tf": tf.affine_inverse(), "roof": inf.roof, "room": inf.get("room")})
		if inf.has("room"): _room(kind, nm, inf, tf, meshes)
	for group in batch:
		var am := ArrayMesh.new()
		for mn in batch[group]:
			batch[group][mn].commit(am)
			if mats.has(mn): am.surface_set_material(am.get_surface_count() - 1, mats[mn])
		var bi := MeshInstance3D.new()
		bi.mesh = am
		w._add(kind, bi)
		w.snow_cover(bi)

# 들어갈 수 있는 창고의 안 (#20, Claude가 정한 결정). 안의 메시는 롱하우스의 실내처럼 층 2에 두어 하늘의 주변광 대신 실내의 프로브와
# 문으로 드는 빛만 받는다. 불을 피우지 않는 곳이라 빛은 열린 문과 널 사이의 틈에서만 온다.
const ROOM_RANGE := 60.0 # 이보다 멀면 안을 그리지 않고 문을 검게 막는다

func _room(kind: String, nm: String, inf: Dictionary, tf: Transform3D, meshes: Dictionary) -> void:
	var rm: Dictionary = inf.room
	var hd := float(inf.roof.half[1])
	var fl := float(rm.floor)
	var r := {"tf": tf, "inv": tf.affine_inverse(), "room": rm, "roof": inf.roof, "seasons": {}}
	for key in ["in", "summer", "winter"]:
		if not meshes.has(nm + "_" + key): continue
		var mi := MeshInstance3D.new()
		mi.mesh = meshes[nm + "_" + key]
		mi.transform = tf
		mi.layers = World.INTERIOR_LAYER
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.visibility_range_end = ROOM_RANGE
		for i in mi.mesh.get_surface_count():
			var mn: String = mi.mesh.surface_get_material(i).resource_name
			if mn == "wood": mn = "wood_in"
			if mats.has(mn): mi.set_surface_override_material(i, mats[mn])
		w._add(kind, mi)
		if key != "in": r.seasons[key] = mi
	var dark := MeshInstance3D.new()
	var q := QuadMesh.new()
	q.size = Vector2(rm.door[0] * 2.0, rm.door[1] - fl)
	var dm := StandardMaterial3D.new()
	dm.albedo_color = Color(0.05, 0.045, 0.04)
	dm.metallic_specular = 0.0
	q.material = dm
	dark.mesh = q
	dark.transform = tf * Transform3D(Basis(), Vector3(0, (rm.door[1] + fl) * 0.5, hd - 0.01))
	dark.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	dark.visibility_range_begin = ROOM_RANGE
	w._add(kind, dark)
	# 디디는 높이: 디딤돌을 오르는 길과 마루
	var st: Dictionary = rm.steps
	var out := tf.basis * Vector3(0, 0, 1) # 문이 보는 쪽
	var d := Vector2(-out.x, -out.z).normalized()
	var a := tf * Vector3(0, 0, hd + float(st.run))
	var prof := []
	for p in st.prof: prof.append([p[0], tf.origin.y + p[1]])
	w.decks.append({"a": Vector2(a.x, a.z), "d": d, "len": float(st.run) + 0.1, "half": st.half, "prof": prof})
	var b := tf * Vector3(0, 0, hd + 0.03)
	w.decks.append({"a": Vector2(b.x, b.z), "d": d, "len": hd * 2.0, "half": rm.inner[0], "prof": [[0.0, tf.origin.y + fl]]})
	# 저장한 것은 지나가지 못한다. 줄지어 있어서 벽처럼 따라 걷는다
	for bl in rm.block:
		var p0 := tf * Vector3(bl[0], 0, -bl[1])
		var p1 := tf * Vector3(bl[2], 0, -bl[3])
		w.add_wall({"seg": true, "a": Vector2(p0.x, p0.z), "b": Vector2(p1.x, p1.z), "r": bl[4], "wall": true, "fence": true})
	w.room_light(tf, Vector2(rm.inner[0], rm.inner[1]), fl, float(inf.roof.eave) + float(inf.roof.half[0]) * float(inf.roof.slope))
	rooms.append(r)
	set_season(season)

# 창고의 안(문의 두께를 넣는다)인가
func in_room(x: float, z: float) -> bool:
	for r in rooms:
		var l: Vector3 = r.inv * Vector3(x, 0, z)
		var rm: Dictionary = r.room
		if absf(l.x) < rm.inner[0] and absf(l.z) < rm.inner[1]: return true
		if absf(l.x) < rm.door[0] and l.z > 0.0 and l.z < float(r.roof.half[1]) + 0.05: return true
	return false

# 카메라가 창고 안에 있으면 그 창고, 아니면 null
func room_of(p: Vector3):
	for r in rooms:
		var l: Vector3 = r.inv * p
		if absf(l.x) < r.room.inner[0] and absf(l.z) < r.room.inner[1] and l.y > 0.0 and l.y < float(r.roof.eave) + (float(r.roof.half[0]) - absf(l.x)) * float(r.roof.slope): return r
	return null

# 배는 잔물결을 타고 느리게 흔들린다: 위아래 1.5 cm, 좌우로 기울기 1도, 앞뒤로 0.4도. 여러 주기를 섞어서 되풀이가 드러나지 않는다
var _bob_t := 0.0
var riding := false # 배를 타는 동안에는 boat_ride.gd가 사람과 같은 때에 흔든다
func _process(dt: float) -> void:
	if not boats.is_empty() and not riding: rock(dt)

# 배를 그 자리로 옮긴다 (물에 비치는 판도 함께)
func moor(tf: Transform3D) -> void:
	for b in boats: b[1] = tf

# 배가 기운 몫 (이물이 숙은 각, 옆으로 기운 각, 잠긴 깊이 m): 사람의 무게와 도는 힘. boat_ride.gd가 넣는다 (#60)
var heel := Vector3.ZERO
var rack_at := Transform3D() # 덕장의 자리와, 장대에서 빈 곳 [장대를 따라 잰 자리, 높이]. 낚아 온 것을 여기에 건다 (#62)
var rack_gaps := []
var glide := 0.0 # 배의 빠르기 (m/s)
var _drift := 0.0 # 뱃전의 거품이 배에 대해 뒤로 흐른 거리 (m)
var aboard := Vector3.ZERO # 배에 앉은 사람의 자리(배의 x, z)와 1. 아무도 없으면 0
var waterline := Vector2(2.665, 0.665) # 물선의 반길이와 반폭 (m). 배의 모형에서 물의 높이를 잘라 쟀다

var sea: Sea # 원해에 나가 있으면 그 바다 (#75)
func rock(dt: float) -> void:
	_bob_t += dt
	_drift = fposmod(_drift + glide * 0.25 * dt, 200.0) # 노이즈 그림이 되풀이되는 거리(0.45와 1.2의 배수)에서 처음으로 돌아간다
	var t := _bob_t
	var y := 0.010 * sin(t * 1.05) + 0.005 * sin(t * 1.73 + 1.1)
	var roll := deg_to_rad(0.7 * sin(t * 0.83 + 0.4) + 0.3 * sin(t * 1.51))
	var pitch := deg_to_rad(0.4 * sin(t * 0.61 + 2.0))
	for b in boats:
		var tf: Transform3D = b[1]
		var s := sea.ride(tf, dt) if sea != null else Vector3.ZERO
		b[0].transform = Transform3D(tf.basis * Basis.from_euler(Vector3(pitch + heel.x + s.x, 0, roll + heel.y + s.y)), tf.origin + Vector3(0, y - heel.z + s.z, 0))
	if sea != null:
		sea.mat.set_shader_parameter("hull_inv", boats[0][0].global_transform.affine_inverse())
		sea.mat.set_shader_parameter("hull_dim", Vector4(waterline.x, waterline.y, maxf(glide, 0.0), _drift))
		# 배 둘레의 물낯을 평면으로 본다: 젖은 띠와 되비친 빛이 이 면에서 잰 높이를 쓴다
		var o: Vector3 = boats[0][0].global_position
		var c := Vector2(o.x, o.z)
		_water(Vector3(o.x, sea.height(c), o.z), Vector2(sea.height(c + Vector2(1.5, 0.0)) - sea.height(c - Vector2(1.5, 0.0)),
			sea.height(c + Vector2(0.0, 1.5)) - sea.height(c - Vector2(0.0, 1.5))) / 3.0, SEA_LIGHT)
	elif w.water_mat != null and not boats.is_empty():
		var at: Transform3D = boats[0][1]
		w.water_mat.set_shader_parameter("hull_pos", Vector4(at.origin.x, at.origin.z, at.basis.z.x, at.basis.z.z))
		var now: Transform3D = boats[0][0].transform
		w.water_mat.set_shader_parameter("hull_tilt", Vector3(-now.basis.x.y, -now.basis.z.y, at.origin.y - now.origin.y))
		w.water_mat.set_shader_parameter("hull_man", aboard)
		w.water_mat.set_shader_parameter("hull_dim", Vector4(waterline.x, waterline.y, maxf(glide, 0.0), _drift))

const SEA_LIGHT := 1.6 # 원해에서 물이 뱃전에 되비추는 빛의 세기 (집 앞은 1)
func _water(at: Vector3, sl: Vector2, k: float) -> void:
	for n in ["hull", "oar", "oars"]:
		if not mats.has(n): continue
		mats[n].set_shader_parameter("water_at", at)
		mats[n].set_shader_parameter("water_sl", sl)
		mats[n].set_shader_parameter("sea_k", k)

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
		if l.y < under and l.y > rf.floor - CAM_MARGIN and ax < rf.half[0] + CAM_MARGIN and az < rf.half[1] + CAM_MARGIN:
			var rm = s.room
			if rm == null: return true
			# 들어갈 수 있는 창고: 안과 문의 구멍은 비었다. 천장과 마루에서는 떨어진다
			if ax < rm.inner[0] - CAM_MARGIN and az < rm.inner[1] - CAM_MARGIN:
				if l.y < rf.floor + 0.12: return true
			elif not (l.z > 0.0 and ax < rm.door[0] - 0.12 and l.y > rf.floor and l.y < rm.door[1] - 0.12): return true
	return false
