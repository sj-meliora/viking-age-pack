class_name People
extends Node3D
# 농장의 사람들 (#45, #46, #51): 아내와, 손님으로 와 있는 영주의 아내(FOLK). 모델과 동작은 pipeline/people이 만든 assets/people/wife-day.glb(낮 옷)와
# wife-night.glb(밤 옷), 걸음의 빠르기는 data/wife.json에서 온다. 치마와 머리카락의 움직임은 동작에 이미 들어 있어서 게임에서는 따로 셈하지 않는다.
#
# 낮에는 마당의 몇 자리를 오가며 걷고 서 있고, 밤에는 집 안의 화덕 앞에 있는다. 나아가는 빠르기는 디딘 발이 땅에서 미끄러지지 않도록
# 걷는 동작에서 읽은 표(_gait)를 따른다. 주인공이 앞을 막으면 서서 기다리고, 가까이 오면 고개를 돌려 본다. 주인공의 길은 막는다.
# 밤에는 집 안에서 밤 옷으로 갈아입고, 아침에는 낮 옷으로 갈아입은 뒤에 나온다. 옷이 눈앞에서 바뀌지 않도록, 화면에 보이지 않을 때에만
# 갈아입는다. 영주의 아내는 낮 옷만 있어서 밤에도 그대로 입고 화덕 옆에 있는다. 밤 옷에는 낮은 신을 신기고, 신에 가리는 발은 따로 된 메시라서 숨겨 둔다. (Claude가 정한 결정)

const VIEW := 110.0         # 이보다 멀면 그리지 않는다 (m)
const LIVE := 70.0          # 이보다 멀면 동작을 멈추고 자리만 옮긴다 (m)
const SHADOW := 40.0
const RADIUS := 0.27
const TURN := 2.4           # 걸으면서 몸을 돌리는 빠르기 (rad/s)
const NIGHT := 0.30         # 하늘빛이 이보다 어두우면(world.day_k) 집 안에 있는다
const GAZE := 4.2           # 주인공이 이만큼 가까우면 바라본다 (m)
const FILL := 1.6           # 살과 머리카락이 되받는 빛의 몫
const LID_AXIS := Vector3.LEFT   # 뼈의 앞(+Y)이 아래로 도는 쪽
const LID := 0.62           # 눈을 감을 때 윗눈꺼풀이 도는 각도 (rad)

# 서 있을 자리와 길. inside는 집의 좌표, 나머지는 세계의 (x, z)다. 이어진 자리(link)끼리는 곧게 걸을 수 있다 (--test=people이 확인한다)
const NODES := {
	"hearth": {"in": Vector2(-1.45, 0.0), "face": 90.0, "link": ["aisle"]},
	"aisle": {"in": Vector2(-3.7, 0.35), "link": ["hearth", "door_in", "guest_by"]},
	"door_in": {"in": Vector2(-4.15, 1.9), "link": ["aisle", "door_out"]},
	"door_out": {"in": Vector2(-4.2, 4.6), "link": ["door_in", "yard", "guest"]},
	"yard": {"at": Vector2(-3.7, -6.9), "link": ["door_out", "path_w", "mid", "wood"]},
	"mid": {"at": Vector2(1.2, -5.6), "link": ["yard", "well", "wood"]},
	"well": {"at": Vector2(6.05, -5.35), "face": 78.0, "link": ["mid"]},
	"wood": {"at": Vector2(3.0, -8.6), "face": 134.0, "link": ["yard", "mid"]},
	"path_w": {"at": Vector2(-9.5, -8.0), "link": ["yard", "garden_n"]},
	"garden_n": {"at": Vector2(-12.6, -4.6), "link": ["path_w", "garden"]},
	"garden": {"at": Vector2(-16.3, -2.7), "face": -8.0, "link": ["garden_n"]},
	# 영주의 아내가 머무는 자리. 아내가 다니는 길과 겹치지 않게 처음 자리의 앞쪽 풀밭에 둔다
	"guest": {"at": Vector2(-6.1, -4.2), "face": -101.0, "link": ["door_out", "guest_e", "guest_s"]},
	"guest_e": {"at": Vector2(-3.4, -2.4), "face": 40.0, "link": ["guest", "guest_s"]},
	"guest_s": {"at": Vector2(-7.2, 0.4), "face": 15.0, "link": ["guest", "guest_e"]},
	"guest_by": {"in": Vector2(-2.75, -0.95), "link": ["aisle", "guest_in"]}, # 화덕 앞에 선 아내를 돌아서 간다
	"guest_in": {"in": Vector2(-1.2, -1.45), "face": 54.0, "link": ["guest_by"]},
}
# 사람마다: 처음 자리, 낮에 돌아가며 머무는 자리, 밤의 자리, 모델을 키우는 몫. 영주의 아내는 1.68 m의 틀에서 만들고 172 cm로 키운다.
# 목록의 뒤에 있는 사람은 앞사람에게 길을 비키고, 문은 앞사람이 지나간 뒤에 쓴다 (Claude가 정한 결정)
const FOLK := {
	"wife": {"start": "garden", "stops": ["garden", "well", "wood", "yard"], "night": "hearth", "size": 1.0},
	"lady": {"start": "guest", "stops": ["guest", "guest_e", "guest_s"], "night": "guest_in", "size": 172.0 / 168.0},
}

signal stepped(p: Dictionary, part: String, at: Vector3) # 발꿈치나 발끝이 땅에 닿을 때 (life_sounds.gd가 소리를 낸다)

var w: World
var lead := 0.0 # 소리가 늦게 들리는 만큼 앞서 알린다 (초)
const LASH_VIEW := 3.5                              # 속눈썹은 한 올이 0.4 mm라서 이보다 멀면 화소보다 가늘다. 멀리서는 눈꺼풀에 칠한 선이 대신한다 (#54)

var list := []
var info := {} # 사람마다의 설정 (data/<이름>.json)
var rng := RandomNumberGenerator.new()

func build(world: World) -> void:
	w = world
	rng.seed = 845
	if w.house_info.is_empty(): return
	for who in FOLK:
		if not ResourceLoader.exists("res://assets/people/%s-day.glb" % who): continue
		info[who] = JSON.parse_string(FileAccess.get_file_as_string("res://data/%s.json" % who))
		_spawn(who)

func at(n: String) -> Vector2:
	var q: Dictionary = NODES[n]
	return w.from_house(q["in"].x, q["in"].y) if q.has("in") else q["at"]

func _tex(n: String) -> Texture2D:
	return load("res://assets/people/%s.png" % n)

# 정사각형 다섯 장을 세로로 이은 그림을 층이 다섯인 그림으로 읽는다
func _turn_map(n: String) -> ImageTexture3D:
	var im := _tex(n).get_image()
	if im.is_compressed(): im.decompress()
	im.clear_mipmaps()
	im.convert(Image.FORMAT_RGBA8)
	var s := im.get_width()
	var a: Array[Image] = []
	for i in im.get_height() / s: a.append(im.get_region(Rect2i(0, i * s, s, s)))
	var t := ImageTexture3D.new()
	t.create(Image.FORMAT_RGBA8, s, s, a.size(), false, a)
	return t

# 살과 머리카락은 빛이 속으로 번지는 셈을 직접 하는 셰이더로 그린다 (skin.gdshader, hair.gdshader)
func _shaded(shader: String, tex: String) -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.shader = load("res://shaders/%s.gdshader" % shader)
	m.set_shader_parameter("tex", _tex(tex))
	return m

# 얼굴을 다시 깎은 모델인가. 그 모델만 눈의 자리(eye)와 빛의 원뿔을 품고 있어서 skin.gdshader와 hair.gdshader로 그릴 수 있다.
func _plain(tex: String, hair: bool) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.albedo_texture = _tex(tex)
	m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
	m.albedo_color = Color(0.87, 0.87, 0.87) if hair else Color(0.88, 0.88, 0.88)
	m.roughness = 0.62 if hair else 0.74
	m.metallic_specular = 0.16 if hair else 0.22
	if hair:
		m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
		m.alpha_scissor_threshold = 0.45
		m.cull_mode = BaseMaterial3D.CULL_DISABLED
	else:
		m.subsurf_scatter_enabled = Settings.sss
		m.subsurf_scatter_strength = 0.20
		m.subsurf_scatter_skin_mode = true
	return m

func _materials(who: String) -> Dictionary:
	var inf: Dictionary = info[who]
	var cloth := _cloth(who + "-cloth", inf)
	if not inf.has("eye"): return {"skin": _plain(who + "-skin", false), "hair": _plain(who + "-hair", true), "cloth": cloth}
	var skin := _shaded("skin", who + "-skin")
	var e: Array = inf.eye
	skin.set_shader_parameter("eye_rect", Vector4(e[0], e[1], e[2], e[3]))
	var look: Dictionary = inf.get("look", {}) # 인물마다의 눈매
	for k in look:
		var v: Variant = look[k]
		skin.set_shader_parameter(k, v if not (v is Array) else (Vector2(v[0], v[1]) if v.size() == 2 else (Vector3(v[0], v[1], v[2]) if v.size() == 3 else Vector4(v[0], v[1], v[2], v[3]))))
	var lash := StandardMaterial3D.new()
	lash.albedo_color = Color(0.13, 0.085, 0.065)
	lash.roughness = 1.0
	lash.metallic_specular = 0.0
	lash.cull_mode = BaseMaterial3D.CULL_DISABLED
	if look.has("lash"): # 가는 속눈썹이 검은 톱니로 보이지 않게 뒤의 살과 섞는다: 색과 짙은 정도
		lash.albedo_color = Color(look.lash[0], look.lash[1], look.lash[2], look.lash[3])
		lash.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	var hair := _shaded("hair", who + "-hair")
	var strand := _shaded("strand", who + "-hair") # 흘러내린 머리의 바깥 가장자리. 뒤의 그림과 섞어 그린다
	for k in ["portrait", "wide", "deep", "key", "key_view", "swing"]:
		for m in [hair, strand]:
			if look.has(k): m.set_shader_parameter(k, Vector3(look[k][0], look[k][1], look[k][2]) if look[k] is Array else look[k]) # 얼굴과 머리카락은 같은 앞빛을 받는다
	if look.has("hair_dim"): # 옆과 뒤에서 볼 때 머리카락이 받는 해의 빛을 줄이는 정도. 살과 따로 맞춘다
		for m in [hair, strand]: m.set_shader_parameter("side_dim", look.hair_dim)
	if look.has("hair_sun"): # 머리카락이 받는 해의 빛의 몫. 해가 난 한낮에만 머리카락이 영상보다 밝았다
		for m in [hair, strand]: m.set_shader_parameter("sun", look.hair_sun)
	if look.has("strand_fade"): strand.set_shader_parameter("fade", Vector2(look.strand_fade[0], look.strand_fade[1])) # 정면의 윤곽만 맡는 판을, 비스듬히 볼 때 없앤다
	if look.has("hair_inner"): hair.set_shader_parameter("inner_dim", look.hair_inner)
	if look.has("inner_color"): hair.set_shader_parameter("inner_color", Vector4(look.inner_color[0], look.inner_color[1], look.inner_color[2], look.inner_color[3]))
	if look.has("turn_at"): # 고개를 돌릴 때의 명암 (turn.gdshaderinc)
		var dark := _turn_map(who + "-turn-skin")
		var gold := _turn_map(who + "-turn-hair")
		skin.set_shader_parameter("turn_map", dark)
		for m in [hair, strand]:
			m.set_shader_parameter("turn_map", gold)
			m.set_shader_parameter("turn_at", Vector3(look.turn_at[0], look.turn_at[1], look.turn_at[2]))
	return {"skin": skin, "hair": hair, "cloth": cloth, "lash": lash, "strand": strand}

# 옷 밖으로 드러난 몸 전체의 그림(<이름>-swim-limb)을 그리는 재질. 목과 같은 빛을 받도록 얼굴의 빛 값을 옮기되,
# 머리의 그림에서 잰 자리(귀, 턱선, 목이 시작하는 가로 자리)와 고개 돌림의 명암(turn_at)은 옮기지 않고 목의 값으로 둔다
const HEAD_ONLY := ["turn_at", "ear", "ear_other", "ear_flat", "ear_satur", "under_from", "fall_neck"]
func _bare(who: String, mats: Dictionary) -> Dictionary:
	var inf: Dictionary = info[who]
	var limb: Material = _shaded("skin", who + "-swim-limb") if inf.has("eye") else _plain(who + "-swim-limb", false)
	if limb is ShaderMaterial:
		var m := limb as ShaderMaterial
		m.set_shader_parameter("marked", false)
		var look: Dictionary = inf.get("look", {})
		for k in look:
			if k in HEAD_ONLY: continue
			var v: Variant = look[k]
			m.set_shader_parameter(k, v if not (v is Array) else (Vector2(v[0], v[1]) if v.size() == 2 else (Vector3(v[0], v[1], v[2]) if v.size() == 3 else Vector4(v[0], v[1], v[2], v[3]))))
		m.set_shader_parameter("under_from", 0.0)
		if look.has("fall_neck"): m.set_shader_parameter("fall_neck", Vector2(-1.0, look.fall_neck[1]))
		if look.has("turn_at") and ResourceLoader.exists("res://assets/people/%s-swim-turn-neck.png" % who): # 목에도 얼굴과 같은 각도별 빛을 준다
			m.set_shader_parameter("turn_map", _turn_map(who + "-swim-turn-neck"))
			m.set_shader_parameter("turn_at", Vector3(look.turn_at[0], look.turn_at[1], look.get("neck_turn", 1.0)))
	return {"skin": mats.skin, "hair": mats.hair, "cloth": mats.cloth, "limb": limb, "feet": limb, "lash": mats.get("lash"), "strand": mats.get("strand")}

func _cloth(tex: String, inf: Dictionary) -> ShaderMaterial:
	var cloth := _shaded("cloth", tex)
	cloth.set_shader_parameter("normal_tex", _tex(tex + "-n"))
	cloth.set_shader_parameter("orm", _tex(tex + "-orm"))
	var gain: Variant = inf.get("look", {}).get("cloth_bounce") # 해를 등진 옷이 되받는 빛 [천의 색을 띠는 몫, 잔털이 흩는 몫]
	if gain is Array: cloth.set_shader_parameter("bounce", Vector2(gain[0], gain[1]))
	var away: Variant = inf.get("look", {}).get("cloth_away") # 해를 등진 면에서 위의 두 몫에 곱하는 값
	if away is Array: cloth.set_shader_parameter("away", Vector2(away[0], away[1]))
	if inf.has("weave") and not tex.contains("night"): # 가까이서 보이는 옷감의 올
		cloth.set_shader_parameter("weave", _tex(tex.replace("-cloth", "-weave")))
		cloth.set_shader_parameter("weave_amount", float(inf.weave))
	return cloth

# 옷차림 하나: 모델, 동작, 뼈대, 재질
func _wear(who: String, outfit: String, mats: Dictionary) -> Dictionary:
	var n: Node3D = (load("res://assets/people/%s-%s.glb" % [who, outfit]) as PackedScene).instantiate()
	w._add("people", n)
	var ap: AnimationPlayer = n.find_children("*", "AnimationPlayer", true, false)[0]
	var sk: Skeleton3D = n.find_children("*", "Skeleton3D", true, false)[0]
	for c in ap.get_animation_list(): ap.get_animation(c).loop_mode = Animation.LOOP_LINEAR
	ap.callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL
	var meshes := n.find_children("*", "MeshInstance3D", true, false)
	for mi in meshes:
		for i in mi.mesh.get_surface_count():
			mi.set_surface_override_material(i, mats[mi.mesh.surface_get_material(i).resource_name])
		mi.visibility_range_end = LASH_VIEW if mi.name.ends_with("_lash") else VIEW
		mi.extra_cull_margin = 1.0
		if mi.name.ends_with("_feet"): mi.visible = false # 신을 신고 있을 때에는 발을 그리지 않는다 (눕는 동작 #47에서 신과 바꾼다)
	n.visible = false
	var trunk: Array = [] # 고개를 많이 돌릴 때 함께 도는 몸통의 뼈와 몫 (data/<이름>.json의 gaze.trunk). 없으면 목과 머리만 돈다
	for b in info[who].get("gaze", {}).get("trunk", []): trunk.append([sk.find_bone(str(b[0])), float(b[1])])
	return {"node": n, "ap": ap, "sk": sk, "trunk": trunk, "meshes": meshes, "mats": mats, "hall_hair": float(info[who].get("look", {}).get("hall_hair", 0.012)), "hall_tint": info[who].get("look", {}).get("hall_tint", []), "head": sk.find_bone("head"), "neck": sk.find_bone("neck"),
		"lids": [sk.find_bone("lid.L"), sk.find_bone("lid.R")]}

func _spawn(who: String) -> void:
	var f: Dictionary = FOLK[who]
	var node: String = f.start
	var carved: bool = info[who].has("eye")
	var mats := _materials(who)
	# 수영복 차림의 체형 참고 모델(<이름>-swim.glb, pipeline/people/bare.py)이 있으면 낮 옷 대신 쓴다. 사전 릴리즈에서 시험하는 파일이라 main에는 넣지 않는다
	var swim := ResourceLoader.exists("res://assets/people/%s-swim.glb" % who)
	var wear := {"day": _wear(who, "swim", _bare(who, mats)) if swim else _wear(who, "day", mats)}
	if ResourceLoader.exists("res://assets/people/%s-night.glb" % who): # 살과 머리카락의 재질은 두 옷차림이 함께 쓴다
		var cloth := _cloth(who + "-night-cloth", info[who])
		var limb: Material = _shaded("skin", who + "-night-limb") if carved else _plain(who + "-night-limb", false)
		if carved: limb.set_shader_parameter("marked", false)
		wear.night = _wear(who, "night", {"skin": mats.skin, "hair": mats.hair, "cloth": cloth, "limb": limb, "feet": limb, "shoes": cloth, "lash": mats.get("lash"), "strand": mats.get("strand")})
	var p := {"who": who, "idx": list.size(), "stops": f.stops, "nook": f.night, "size": f.size, "step": info[who].get("step", {}), "carved": carved, "wear": wear, "outfit": "day", "unseen": 0.0, "fresh": true,
		"pos": Vector2.ZERO, "yaw": 0.0, "y": 0.0, "state": "stand", "left": rng.randf_range(6.0, 12.0), "node_at": node, "stop": f.stops.find(node), "route": [], "goal": node,
		"phase": 0.0, "home": false, "inside": false, "gaze": 0.0, "nod": 0.0, "eyes": Vector2.ZERO, "glance": Vector2.ZERO, "dart": 0.0, "held": 0.0, "meet": 0.0, "met": false, "lid": 0.0, "blink": 2.0, "wait": 0.0, "speed": 0.0, "bounce": -1.0}
	p.merge(wear.day)
	p.node.visible = true
	p.block = {"seg": true, "a": Vector2.ZERO, "b": Vector2.ZERO, "r": RADIUS, "person": true}
	p.gait = _gait(p)
	w.obstacles.append(p.block)
	list.append(p)
	put(p, node)

# 옷을 갈아입힌다. 자리와 상태는 그대로이고, 그리는 모델만 바뀐다
func dress(p: Dictionary, outfit: String) -> void:
	if p.outfit == outfit or not p.wear.has(outfit): return
	p.node.visible = false
	p.merge(p.wear[outfit], true)
	p.outfit = outfit
	p.node.visible = true
	p.bounce = -1.0
	(p.ap as AnimationPlayer).play("walk" if p.state == "walk" else "idle")
	if p.state == "walk": (p.ap as AnimationPlayer).seek(p.phase * p.gait.dur, true)
	else: (p.ap as AnimationPlayer).advance(rng.randf() * 3.0)
	_layers(p)
	_place(p)

# 화면에 보이는가. 카메라가 집 밖에 있으면 앞벽의 열린 문으로만 보인다
func seen(p: Dictionary) -> bool:
	var c := get_viewport().get_camera_3d()
	if c == null: return false
	if p.inside and not w.in_hall(c.global_position.x, c.global_position.z):
		var a := w.to_house(c.global_position.x, c.global_position.z)
		var b := w.to_house(p.pos.x, p.pos.y)
		var wall: float = w.house_half().y
		if a.y <= wall or b.y >= wall: return false
		if absf(lerpf(a.x, b.x, (a.y - wall) / (a.y - b.y)) - w.house_info.door[0]) > 1.1: return false
	for h in [0.1, 0.9, 1.6]:
		for sx in [-0.5, 0.5]:
			if c.is_position_in_frustum(p.node.position + Vector3(0, h, 0) + c.global_basis.x * sx): return true
	return false

# 이 자리에 바로 세운다
func put(p: Dictionary, node: String) -> void:
	p.node_at = node
	p.goal = node
	p.route = []
	p.state = "stand"
	p.pos = at(node)
	p.yaw = deg_to_rad(NODES[node].get("face", 0.0))
	p.y = w.floor_y(p.pos.x, p.pos.y)
	p.left = rng.randf_range(8.0, 16.0)
	(p.ap as AnimationPlayer).play("idle")
	(p.ap as AnimationPlayer).advance(rng.randf() * 3.0)
	_layers(p)
	_place(p)

# 걷는 한 바퀴에서 디딘 발이 뒤로 가는 빠르기(m/s)의 표와, 두 발이 나란히 지나는 때(0~1). 몸을 이 빠르기로 옮기면 발이 미끄러지지 않는다
func _gait(p: Dictionary) -> Dictionary:
	var ap: AnimationPlayer = p.ap
	var sk: Skeleton3D = p.sk
	var ids := []
	for b in ["foot.L", "toe.L", "foot.R", "toe.R"]: ids.append(sk.find_bone(b))
	var n := 64
	var dur := ap.get_animation("walk").length
	var z := []
	var y := []
	var low := [9.0, 9.0, 9.0, 9.0]
	ap.play("walk")
	for i in n:
		ap.seek(dur * i / n, true)
		var rz := []
		var ry := []
		for k in 4:
			var q := sk.get_bone_global_pose(ids[k]).origin
			rz.append(q.z)
			ry.append(q.y)
			low[k] = minf(low[k], q.y)
		z.append(rz)
		y.append(ry)
	ap.stop()
	var rise := [[], []]
	for i in n:
		for k in 2: rise[k].append(minf(y[i][k * 2] - low[k * 2], y[i][k * 2 + 1] - low[k * 2 + 1]))
	var v := []
	for i in n:
		var a := 0.0
		var b := 0.0
		for k in 4:
			var h: float = (y[i][k] + y[(i + 1) % n][k]) * 0.5 - low[k]
			var wt := exp(-pow(h / 0.012, 2.0)) # 땅에 가까운 점일수록 크게 본다
			a += wt * (z[i][k] - z[(i + 1) % n][k]) / (dur / n)
			b += wt
		v.append(p.size * (a / b if b > 0.05 else float(info[p.who].speeds.walk)))
	var smooth := []
	for i in n: smooth.append((v[(i + n - 1) % n] + 2.0 * v[i] + v[(i + 1) % n]) * 0.25)
	var passes := []
	for i in n:
		var d0: float = z[i][0] - z[i][2]
		var d1: float = z[(i + 1) % n][0] - z[(i + 1) % n][2]
		if d0 * d1 <= 0.0 and d0 != d1: passes.append(fposmod((i + d0 / (d0 - d1)) / n, 1.0))
	# 발꿈치는 발이 가장 앞으로 나간 뒤에 발목이 내려오기를 멈추는 때에, 발끝은 그 뒤에 발끝의 뼈가 내려오기를 멈추는 때에 닿는다
	var touch := []
	for k in [0, 2]:
		var j := 0
		for i in n:
			if z[i][k] > z[j][k]: j = i
		while y[(j + 1) % n][k] < y[j][k]: j = (j + 1) % n
		touch.append([float(j) / n, "heel", k])
		for i in n / 4: # 발끝이 내려오기 시작할 때까지 기다렸다가, 낮은 곳에서 멈추는 때를 찾는다
			j = (j + 1) % n
			if y[j][k + 1] - low[k + 1] < 0.030 and y[(j + 1) % n][k + 1] >= y[j][k + 1]: break
		touch.append([float(j) / n, "toe", k + 1])
	# 서 있는 자세에서 두 발의 자리와 방향: 멈출 때 디딜 자리다
	var still := []
	if not p.step.is_empty():
		ap.play("idle")
		ap.seek(0.0, true)
		for k in [0, 2]: still.append([sk.get_bone_global_pose(ids[k]).origin, sk.get_bone_global_pose(ids[k]).basis.get_rotation_quaternion(), sk.get_bone_pose_rotation(ids[k + 1])])
		ap.stop()
	return {"still": still, "v": smooth, "pass": passes, "dur": dur, "touch": touch, "ids": ids, "low": low, "rise": rise}

func _speed(p: Dictionary) -> float:
	var v: Array = p.gait.v
	var f: float = p.phase * v.size()
	var i := int(f) % v.size()
	return lerpf(v[i], v[(i + 1) % v.size()], f - floorf(f))

func _layers(p: Dictionary) -> void:
	p.inside = w.indoors(p.pos.x, p.pos.y)
	for mi in p.meshes: mi.layers = 1 | (World.INTERIOR_LAYER if p.inside else 0)

func _place(p: Dictionary) -> void:
	p.node.transform = Transform3D(Basis(Vector3.UP, p.yaw).scaled(Vector3.ONE * float(p.size)), Vector3(p.pos.x, p.y, p.pos.y))
	p.block.a = p.pos
	p.block.b = p.pos

# 땅에 닿은 발을 붙잡는다: 두 동작이 섞이거나 몸이 도는 동안 닿은 발이 옮겨 간 만큼을 되돌린 자리로 다리를 다시 접는다(허벅지, 정강이, 발).
# 발이 뜨면 그 사이에 원래 자리로 돌아간다. data/<이름>.json에 step이 있는 사람만 쓴다: 값은 그 사람의 몸(다리의 길이, 선 자세의 폭)에 맞춘 것이라
# 다른 사람에게 옮겨 쓰지 않는다 (12-28, 사용자: "모델링과 리깅이 달라지면 공용화가 안될 것 같은 코드인데"). step이 없으면 동작 파일의 걸음 그대로 걷는다.
# step: turn 도는 빠르기(rad/s), ramp와 warm 출발할 때 나아가는 빠르기와 걸음이 다 붙는 시간(초), pivot 제자리에서 돌 때 나아가는 몫, arrive 다 왔다고 보는 거리(m),
#       fade 서는 동작으로 넘어가는 시간(초), stop 멈추는 시간(초), hold와 hold_yaw 발을 붙잡는 거리(m)와 각(rad)의 끝, apart 두 발목의 가장 좁은 폭(m), lift 골반을 올리는 한계(m)
func _plant(p: Dictionary, dt: float) -> void:
	var sk: Skeleton3D = p.sk
	p.node.position.y = p.y      # 지난 장면에서 낮춘 골반을 되돌리고 다시 잰다
	var gt: Transform3D = sk.global_transform
	var feet: Array = p.get("feet", [])
	if feet.is_empty() or p.pos.distance_to(p.get("trod", p.pos)) > 0.3:
		feet = []
		for i in 2: feet.append({"off": Vector2.ZERO, "yaw": 0.0, "a": null, "t": null, "h": 0.0, "body": p.yaw, "lift": 0.0})
		p.feet = feet
		p.drop = 0.0
	p.went = (p.pos as Vector2).distance_to(p.get("trod", p.pos))      # 이 장면에 나아간 거리
	p.trod = p.pos
	# 출발하는 첫걸음과 멈추는 마지막 걸음: 공중에 있어야 할 발을 정해서, 두 동작이 섞이는 동안 바닥을 쓸지 않게 든다
	var walking: bool = p.state == "walk"
	if not walking:
		_halt(p, dt)
		p.walked = false
		return
	p.erase("halt")
	if walking != p.get("walked", walking) or not p.has("walked"):
		p.step_t = 0.0 if p.has("walked") else 9.0
		var hl: float = p.gait.rise[0][int(float(p.get("phase", 0.0)) * 64.0) % 64]
		var hr: float = p.gait.rise[1][int(float(p.get("phase", 0.0)) * 64.0) % 64]
		p.step_foot = 0 if hl > hr else 1
	p.walked = walking
	p.step_t += dt
	var u: float = clampf(p.step_t / 0.36, 0.0, 1.0)
	var goals := []
	var legs := []
	var need := 0.0
	var rise: float = p.step.get("lift", 0.0)     # 걸음이 원래 동작보다 짧으면 다리가 접히지 않게 골반을 그만큼까지 올린다 (data/<이름>.json의 step.lift)
	for i in 2:
		var f: Dictionary = feet[i]
		var a: Vector3 = gt * sk.get_bone_global_pose(p.gait.ids[i * 2]).origin
		var t: Vector3 = gt * sk.get_bone_global_pose(p.gait.ids[i * 2 + 1]).origin
		var ha: float = a.y - p.y - p.gait.low[i * 2] * p.size
		var ht: float = t.y - p.y - p.gait.low[i * 2 + 1] * p.size
		var turned: float = angle_difference(f.body, p.yaw)
		f.body = p.yaw
		var h: float = minf(ha, ht)
		var on := 1.0 - smoothstep(0.008, 0.022, h)      # 닿은 몫
		var air := 0.0
		if u < 1.0 and i == p.step_foot:
			on *= smoothstep(0.80, 1.0, u)
			air = maxf(0.0, 0.035 * sin(PI * u) - maxf(h, 0.0))
		f.yaw = clampf(f.yaw - turned * on, -float(p.step.hold_yaw), float(p.step.hold_yaw))
		f.yaw *= exp(-dt * 9.0 * (1.0 - on))
		f.off *= exp(-dt * 9.0 * (1.0 - on))
		var r: Vector3 = (t - a).rotated(Vector3.UP, f.yaw)
		var a1: Vector2 = Vector2(a.x, a.z) + f.off
		var t1: Vector2 = a1 + Vector2(r.x, r.z)
		if f.a != null and on > 0.0:
			var wa := exp(-pow(maxf(ha, 0.0) / 0.012, 2.0)) + 1e-4
			var wt := exp(-pow(maxf(ht, 0.0) / 0.012, 2.0)) + 1e-4
			var back: Vector2 = ((f.a - a1) * wa + (f.t - t1) * wt) / (wa + wt)
			f.off = (f.off + back * on).limit_length(float(p.step.hold))
			a1 = Vector2(a.x, a.z) + f.off
			t1 = a1 + Vector2(r.x, r.z)
		# 뜬 발이 디딘 발 앞을 가로지르지 않게 옆으로 벌린다
		var o = feet[1 - i].a
		if o != null and on < 1.0:
			var left := Vector2(cos(p.yaw), -sin(p.yaw)) * (1.0 if i == 0 else -1.0)
			var lack: float = maxf(0.0, float(p.step.apart) - (a1 - o).dot(left)) * (1.0 - on)
			f.off += left * lack
			a1 += left * lack
			t1 += left * lack
		f.a = a1
		f.t = t1
		var up := maxf(0.0, -h)
		goals.append(Vector3(a1.x, a.y + up + air, a1.y))
		var hip: Vector3 = gt * sk.get_bone_global_pose(sk.get_bone_parent(sk.get_bone_parent(p.gait.ids[i * 2]))).origin
		var knee: Vector3 = gt * sk.get_bone_global_pose(sk.get_bone_parent(p.gait.ids[i * 2])).origin
		var own := hip.distance_to(a)      # 원래 동작에서 이 다리의 길이. 이만큼은 늘 닿는다
		var reach := maxf((hip.distance_to(knee) + knee.distance_to(a)) * 0.998, own)
		var flat := Vector2(goals[i].x - hip.x, goals[i].z - hip.z).length()
		var tall := sqrt(maxf(reach * reach - flat * flat, 0.0))
		need = maxf(need, (hip.y - goals[i].y - tall) * on)
		rise = minf(rise, maxf(sqrt(maxf(own * own - flat * flat, 0.0)) - (hip.y - goals[i].y), 0.0) + (1.0 - on) * 0.2)
		legs.append([hip, reach, t.y + up + air])
	_sink(p, clampf(need, 0.0, 0.035) if need > 0.0 else -rise, dt)
	gt = sk.global_transform
	for i in 2:
		# 다리가 닿지 않는 자리: 발끝을 붙인 채 뒤꿈치를 들고, 그래도 모자라면 발을 몸 쪽으로 놓아준다
		var hip: Vector3 = legs[i][0] - Vector3(0, p.drop, 0)
		var toe := Vector3(feet[i].t.x, legs[i][2], feet[i].t.y)
		var heel: Vector3 = goals[i] - toe
		var side := Vector3(heel.z, 0, -heel.x).normalized()
		var pitch := 0.0
		if goals[i].distance_to(hip) > legs[i][1]:
			pitch = _tiptoe(toe, heel, side, hip, legs[i][1])
			goals[i] = toe + heel.rotated(side, -pitch)
		var far: float = sqrt(maxf(pow(legs[i][1], 2.0) - pow(hip.y - goals[i].y, 2.0), 0.0))
		var out := Vector2(goals[i].x - hip.x, goals[i].z - hip.z)
		if out.length() > far + 0.0005:
			var pull := out.limit_length(far) - out
			goals[i] += Vector3(pull.x, 0, pull.y)
			feet[i].off += pull
			feet[i].a += pull
			feet[i].t += pull
		_leg(sk, gt, p.gait.ids[i * 2], p.gait.ids[i * 2 + 1], goals[i], feet[i].yaw, side, pitch)
		_keep(p, i, goals[i], dt)

# 골반을 want만큼 낮춘다(음수면 올린다). 용수철처럼 따라가게 해서 속도가 끊기지 않는다
func _sink(p: Dictionary, want: float, dt: float) -> void:
	var h := minf(dt, 0.034)
	p.sink = float(p.get("sink", 0.0)) + ((want - p.drop) * 13.0 * 13.0 - 2.0 * 13.0 * float(p.get("sink", 0.0))) * h
	p.drop += p.sink * h
	p.node.position.y = p.y - p.drop

# 발끝을 붙인 채 다리가 딱 닿을 만큼만 뒤꿈치를 드는 각
func _tiptoe(toe: Vector3, heel: Vector3, side: Vector3, hip: Vector3, reach: float) -> float:
	var lo := 0.0
	var hi := 0.84
	for k in 12:
		var mid := (lo + hi) * 0.5
		if (toe + heel.rotated(side, -mid)).distance_to(hip) <= reach: hi = mid
		else: lo = mid
	return hi

# 이번 장면에서 발이 놓인 자리, 빠르기, 방향을 적어 둔다: 멈추기 시작할 때 여기서 이어받는다
func _keep(p: Dictionary, i: int, goal: Vector3, dt: float) -> void:
	var f: Dictionary = p.feet[i]
	var sk: Skeleton3D = p.sk
	f.vel = ((goal - f.at) / dt).limit_length(3.0) if f.has("at") else Vector3.ZERO
	f.at = goal
	f.face = (sk.global_transform.basis.orthonormalized() * sk.get_bone_global_pose(p.gait.ids[i * 2]).basis.orthonormalized()).get_rotation_quaternion()
	f.curl = sk.get_bone_pose_rotation(p.gait.ids[i * 2 + 1])

# 멈추기: 설 자리를 먼저 정하고 두 걸음에 나눠 디딘다. 떠 있던 발이 앞에 내려앉고, 뒤에 남은 발이 그 옆으로 모인다. 몸은 그동안 고르게 느려진다.
# 두 동작을 섞기만 했을 때는 앞으로 디딘 발을 다시 뒤로 끌고 왔다(12-28, 사용자: "걷던 자세에서 서는 자세로 돌아오는 과정이 부자연스러워").
# 다 서면 아무것도 고치지 않는다: 거의 편 다리는 발목의 1 mm가 무릎의 20 mm가 되어서, 서 있는 동안 계산을 켜 두면 떨린다
func _halt(p: Dictionary, dt: float) -> void:
	if not p.has("halt"):
		p.halt = {}
		if not p.get("walked", false) or not p.feet[0].has("at"): return
		var v: float = float(p.get("coast", 0.0))
		var T: float = float(p.step.stop)
		var spin: float = float(p.get("spin", 0.0)) * T      # 돌던 빠르기도 이어받아 천천히 멎는다
		var fw := Vector2(sin(p.yaw), cos(p.yaw))
		var far: float = v * T * 0.45
		var end: Vector2 = p.pos + fw * far
		var turn := Quaternion(Vector3.UP, p.yaw + spin * 0.4)
		# 이 장면에 이미 나아갔으면 그 자리에서 시작하고, 밖에서(talk.gd) 먼저 세워 나아가지 않았으면 그만큼 앞서 시작한다. 그러지 않으면 한 장면 얼었다가 미끄러진다
		var moved: bool = float(p.get("went", 0.0)) > v * dt * 0.5
		var hl := {"t": -dt if moved else 0.0, "T": T, "yaw": p.yaw, "spin": spin, "v": v, "far": far, "from": p.pos, "fw": fw, "feet": []}
		for i in 2:
			var f: Dictionary = p.feet[i]
			var o: Vector3 = turn * (p.gait.still[i][0] * float(p.size))
			hl.feet.append({"p0": f.at, "v0": f.vel, "q0": f.face, "c0": f.curl, "p1": Vector3(end.x + o.x, p.y + o.y, end.y + o.z), "q1": turn * p.gait.still[i][1], "c1": p.gait.still[i][2]})
		var up0: float = hl.feet[0].p0.y - hl.feet[0].p1.y
		var up1: float = hl.feet[1].p0.y - hl.feet[1].p1.y
		var back0: float = (hl.feet[0].p1 - hl.feet[0].p0).dot(Vector3(fw.x, 0, fw.y))
		var back1: float = (hl.feet[1].p1 - hl.feet[1].p0).dot(Vector3(fw.x, 0, fw.y))
		var one: int = (0 if up0 > up1 else 1) if absf(up0 - up1) > 0.03 else (0 if back0 > back1 else 1)
		hl.one = one
		var a: Dictionary = hl.feet[one]
		var b: Dictionary = hl.feet[1 - one]
		var go1: float = Vector2(a.p1.x - a.p0.x, a.p1.z - a.p0.z).length()
		a.t0 = 0.0
		a.T = clampf(2.4 * go1 / maxf(Vector2(a.v0.x, a.v0.z).length(), 0.5), 0.26, 0.44)
		b.t0 = a.T - 0.05
		b.T = 0.50
		b.v0 = Vector3.ZERO
		hl.end = maxf(b.t0 + b.T, T)
		p.halt = hl
	var hl: Dictionary = p.halt
	if hl.is_empty():
		if absf(p.drop) > 0.00005: _sink(p, 0.0, dt)
		return
	hl.t += dt
	# 멈추는 동안 밖에서(말을 거는 talk.gd) 몸을 돌리면 그만큼을 지우지 않고 이어받는다. 발은 몸과 함께 돌리며, 0.4초에 걸쳐 원래 동작으로 넘긴다
	if hl.has("last"):
		var by: float = angle_difference(hl.last, p.yaw)
		if absf(by) > 0.0002:
			hl.by = float(hl.get("by", 0.0)) + by
			hl.out = float(hl.get("out", 0.0))
	if hl.has("out"): hl.out = minf(float(hl.out) + dt / 0.4, 1.0)
	var given := Quaternion(Vector3.UP, float(hl.get("by", 0.0)))
	var sk: Skeleton3D = p.sk
	# 몸: 처음 빠르기에서 시작해 정한 거리에서 멈춘다
	var u: float = clampf(hl.t / hl.T, 0.0, 1.0)
	p.pos = hl.from + hl.fw * _ease(0.0, hl.v * hl.T, hl.far, u)
	p.yaw = wrapf(hl.yaw + _ease(0.0, hl.spin, hl.spin * 0.4, u) + float(hl.get("by", 0.0)), -PI, PI)
	hl.last = p.yaw
	_place(p)
	var gt: Transform3D = sk.global_transform
	var fade := 1.0 - smoothstep(hl.end + 0.6, hl.end + 1.1, hl.t)      # 다 선 뒤에는 원래 동작으로 넘긴다
	fade *= 1.0 - smoothstep(0.0, 1.0, float(hl.get("out", 0.0)))
	var mid := Vector3(p.pos.x, 0.0, p.pos.y)
	var set := []
	var need := 0.0
	var rise: float = p.step.get("lift", 0.0)
	for i in 2:
		var f: Dictionary = hl.feet[i]
		var x: float = clampf((hl.t - f.t0) / f.T, 0.0, 1.0)
		var g := Vector3(_ease(f.p0.x, f.v0.x * f.T, f.p1.x, x), _ease(f.p0.y, f.v0.y * f.T, f.p1.y, x), _ease(f.p0.z, f.v0.z * f.T, f.p1.z, x))
		g.y = maxf(g.y, f.p1.y)
		g = mid + given * (g - mid)
		var s := smoothstep(0.0, 1.0, x)
		var q: Quaternion = given * (f.q0 as Quaternion).slerp(f.q1, s)
		var tip := 0.0
		if i != hl.one: # 모으는 발: 뒤꿈치부터 들려서 낮게 지나와 평평하게 놓인다
			var gap: float = Vector2(f.p1.x - f.p0.x, f.p1.z - f.p0.z).length()
			tip = 0.42 * minf(gap / 0.25, 1.0) * pow(sin(PI * pow(x, 0.75)), 2.0)
			g.y += 0.10 * sin(tip) + 0.012 * minf(gap / 0.10, 1.0) * pow(sin(PI * x), 2.0)
		# 발끝이 땅을 스치지 않게, 떠 있는 동안 발끝의 높이를 지킨다
		var ids: Array = p.gait.ids
		var ball: Vector3 = sk.get_bone_pose_position(ids[i * 2 + 1]) * float(p.size)
		var low: Vector3 = q * ball
		var ax := Vector3(-low.z, 0, low.x).normalized()
		var toe_y: float = g.y + low.rotated(ax, -tip).y
		var keep: float = f.p1.y + (f.q1 * ball).y + 0.026 * pow(sin(PI * pow(x, 0.7)), 2.0)
		g.y += maxf(keep - toe_y, 0.0)
		var a: Vector3 = gt * sk.get_bone_global_pose(ids[i * 2]).origin
		var shin := sk.get_bone_parent(ids[i * 2])
		var hip: Vector3 = gt * sk.get_bone_global_pose(sk.get_bone_parent(shin)).origin
		var knee: Vector3 = gt * sk.get_bone_global_pose(shin).origin
		var own := hip.distance_to(a)
		var full := hip.distance_to(knee) + knee.distance_to(a)
		var flat := Vector2(g.x - hip.x, g.z - hip.z).length()
		var tall := sqrt(maxf(pow(full * lerpf(0.997, 0.994, smoothstep(0.5, 1.0, x)), 2.0) - flat * flat, 0.0))
		need = maxf(need, (hip.y - g.y - tall) * (0.35 if x <= 0.0 else smoothstep(0.5, 1.0, x)))      # 뒤에 남은 다리는 골반을 낮추기보다 뒤꿈치를 든다
		var free: float = smoothstep(0.0, 0.35, x) * (1.0 - smoothstep(0.65, 1.0, x))      # 뜬 발은 골반의 높이를 정하지 않는다
		rise = minf(rise, maxf(sqrt(maxf(pow(minf(own, full * 0.997), 2.0) - flat * flat, 0.0)) - (hip.y - g.y), 0.0) + 0.2 * free)
		set.append([g, q, tip, hip, maxf(full * 0.9985, own), a, (f.c0 as Quaternion).slerp(f.c1, s)])
	_sink(p, (clampf(need, 0.0, 0.03) if need > 0.0 else -rise) * fade, dt)
	gt = sk.global_transform
	for i in 2:
		var c: Array = set[i]
		var hip: Vector3 = c[3] - Vector3(0, p.drop, 0)
		var q: Quaternion = c[1]
		var toe_o: Vector3 = sk.get_bone_pose_position(p.gait.ids[i * 2 + 1]) * float(p.size)
		var heel: Vector3 = -(q * toe_o)
		var side := Vector3(heel.z, 0, -heel.x).normalized()
		var goal: Vector3 = c[0]
		var pitch: float = c[2]
		if goal.distance_to(hip) > c[4]:
			var more := _tiptoe(goal - heel, heel, side, hip, c[4])
			goal = goal - heel + heel.rotated(side, -more)
			pitch += more
		if fade > 0.0: _leg(sk, gt, p.gait.ids[i * 2], p.gait.ids[i * 2 + 1], goal, 0.0, side, pitch, q, c[6], fade)
		var f: Dictionary = p.feet[i]
		f.at = goal
		f.vel = Vector3.ZERO
		f.a = Vector2(goal.x, goal.z)
		var t: Vector3 = gt * sk.get_bone_global_pose(p.gait.ids[i * 2 + 1]).origin
		f.t = Vector2(t.x, t.z)
		f.off = Vector2(goal.x - c[5].x, goal.z - c[5].z)
		f.yaw = 0.0
		f.body = p.yaw
	p.trod = p.pos
	if fade <= 0.0: p.halt = {}

# 5차 곡선: 처음의 빠르기(vT = 빠르기 x 시간)에서 시작해 b에서 빠르기 0으로 멈춘다
func _ease(a: float, vT: float, b: float, u: float) -> float:
	var u3 := u * u * u
	return a + (b - a) * u3 * (10.0 - 15.0 * u + 6.0 * u * u) + vT * (u - 6.0 * u3 + 8.0 * u3 * u - 3.0 * u3 * u * u)

# 허벅지와 정강이를 접어 발목을 goal(세계 좌표)에 놓는다. 무릎은 지금 굽은 쪽을 지키고, 발은 원래의 방향에서 yaw만큼만 돈다
func _leg(sk: Skeleton3D, gt: Transform3D, foot: int, toe: int, goal: Vector3, yaw: float, side: Vector3, pitch: float, face = null, curl = null, part := 1.0) -> void:
	var shin := sk.get_bone_parent(foot)
	var thigh := sk.get_bone_parent(shin)
	var A := sk.get_bone_global_pose(thigh)
	var B := sk.get_bone_global_pose(shin)
	var C := sk.get_bone_global_pose(foot)
	var g: Vector3 = gt.affine_inverse() * goal
	if face == null and g.distance_to(C.origin) < 0.0003 and absf(yaw) < 0.001 and pitch == 0.0: return
	var T := sk.get_bone_global_pose(toe)
	var la := A.origin.distance_to(B.origin)
	var lb := B.origin.distance_to(C.origin)
	var d := clampf(A.origin.distance_to(g), 0.2, maxf((la + lb) * 0.9995, A.origin.distance_to(C.origin)))
	var u := (B.origin - A.origin).normalized()
	var v := (C.origin - B.origin).normalized()
	var axis := u.cross(v)
	axis = axis.normalized() if axis.length() > 0.004 else A.basis.x.normalized()
	# 무릎: 두 뼈 사이의 각을 발목까지의 거리에 맞춘다
	var bend0 := u.signed_angle_to(v, axis)
	var bend1 := PI - acos(clampf((la * la + lb * lb - d * d) / (2.0 * la * lb), -1.0, 1.0))
	var kn := Quaternion(axis, bend1 - bend0)
	var c1 := B.origin + kn * (C.origin - B.origin)
	# 허벅지: 발목이 goal을 향하게 다리 전체를 돌린다
	var sw := Quaternion((c1 - A.origin).normalized(), (g - A.origin).normalized())
	var qa := sw * A.basis.get_rotation_quaternion()
	var qb := sw * kn * B.basis.get_rotation_quaternion()
	var tilt := Quaternion((gt.basis.inverse() * side).normalized(), -pitch)
	var was := C.basis.get_rotation_quaternion()
	var qc := tilt * Quaternion(Vector3.UP, yaw) * was
	if face != null: qc = was.slerp(tilt * gt.basis.orthonormalized().get_rotation_quaternion().inverse() * (face as Quaternion), 1.0)      # 발의 방향을 정해 준 대로 놓는다
	var par := sk.get_bone_global_pose(sk.get_bone_parent(thigh)).basis.get_rotation_quaternion()
	# part: 원래 동작으로 넘기는 몫. 발목의 자리로 섞으면 거의 편 다리의 무릎이 튀므로(1 mm가 20 mm) 뼈의 각으로 섞는다
	sk.set_bone_pose_rotation(thigh, sk.get_bone_pose_rotation(thigh).slerp(par.inverse() * qa, part))
	sk.set_bone_pose_rotation(shin, sk.get_bone_pose_rotation(shin).slerp(qa.inverse() * qb, part))
	sk.set_bone_pose_rotation(foot, sk.get_bone_pose_rotation(foot).slerp(qb.inverse() * qc, part))
	if curl != null: sk.set_bone_pose_rotation(toe, sk.get_bone_pose_rotation(toe).slerp(curl, part))
	elif pitch != 0.0: sk.set_bone_pose_rotation(toe, qc.inverse() * Quaternion(Vector3.UP, yaw) * T.basis.get_rotation_quaternion())

# 자리의 그물에서 가장 짧은 길을 찾는다
func route(from: String, to: String) -> Array:
	var best := {from: 0.0}
	var prev := {}
	var open := [from]
	while not open.is_empty():
		open.sort_custom(func(a, b): return best[a] < best[b])
		var n: String = open.pop_front()
		if n == to: break
		for m in NODES[n].link:
			var c: float = best[n] + at(n).distance_to(at(m))
			if c < best.get(m, INF):
				best[m] = c
				prev[m] = n
				if not m in open: open.append(m)
	var out := [to]
	while out[0] != from: out.push_front(prev[out[0]])
	return out

func go(p: Dictionary, to: String) -> void:
	if to == p.node_at and p.route.is_empty(): return
	var r := route(p.node_at, to)
	p.route = r.slice(1)
	p.goal = to
	if p.state != "walk":
		p.state = "walk"
		p.phase = _lead(p)
		(p.ap as AnimationPlayer).play("walk", 0.32)
		(p.ap as AnimationPlayer).seek(p.phase * p.gait.dur, false)

# 첫걸음을 떼는 자리: 도는 쪽의 발이 먼저 나가야 두 다리가 엇갈리지 않는다
func _lead(p: Dictionary) -> float:
	var ps: Array = p.gait.pass
	if ps.is_empty(): return 0.0
	if p.step.is_empty() or p.route.is_empty(): return ps[0]
	var d: Vector2 = at(p.route[0]) - p.pos
	var k := 0 if angle_difference(p.yaw, atan2(d.x, d.y)) > 0.0 else 1      # 0: 왼발, 1: 오른발
	var best: float = ps[0]
	var most := -INF
	for f in ps:
		var i := int(float(f) * 64.0) % 64
		var m: float = p.gait.rise[k][i] - p.gait.rise[1 - k][i]
		if m > most:
			most = m
			best = f
	return best

func _stand(p: Dictionary, secs: float) -> void:
	p.state = "stand"
	p.left = secs
	p.rest = 0.0
	(p.ap as AnimationPlayer).play("idle", float(p.step.get("fade", 0.35)))

# 지금 가 있어야 할 자리
func _want(p: Dictionary) -> String:
	return p.nook if p.home else p.stops[p.stop]

# 밤낮이 바뀌어 집에 드나들 차례인가. 앞사람이 다 들어가거나 다 나온 뒤에 움직여서, 좁은 문에서 겹치지 않는다
func _my_turn(p: Dictionary, night: bool) -> bool:
	for q in list:
		if q.idx >= p.idx: break
		if night and not (q.home and q.inside and q.state != "walk"): return false
		if not night and (q.inside or q.pos.distance_to(at("door_out")) < 2.5): return false
	return true

func step(dt: float, hero: Vector3, cam: Vector3) -> void:
	if dt <= 0.0: return
	var night: bool = w.day_k < NIGHT
	for p in list:
		var h := Vector2(hero.x, hero.z)
		# 밤이 되면 집으로 들어가고, 날이 밝으면 다시 나온다. 시각을 버튼으로 바꾸면 하늘이 넘어가는 사이에 걸어서 들어간다
		if p.fresh:                 # 밤에 시작하면 처음부터 밤 옷을 입고 집 안에 있다
			p.fresh = false
			if night and not p.home:
				p.home = true
				put(p, p.nook)
				dress(p, "night")
		# 집 안에 서 있고 화면에 보이지 않을 때에만 갈아입는다
		var outfit := "night" if night else "day"
		if p.outfit != outfit and p.wear.has(outfit) and p.inside and p.state != "walk" and not seen(p):
			p.unseen += dt
			if p.unseen > 0.6: dress(p, outfit)
		else: p.unseen = 0.0
		if night != p.home and (night or p.outfit == "day") and _my_turn(p, night): # 아침에는 낮 옷으로 갈아입은 뒤에 나온다
			p.home = night
			if p.route.is_empty(): go(p, _want(p))
			else: p.goal = ""       # 다음 자리에 닿으면 새로 고른다
		if p.state == "walk": _walk(p, dt, h)
		else:
			p.going = 0.0
			p.warm = 0.0
			# 멈추는 동안 걷기 동작도 느려지며 사라진다(팔이 갑자기 서지 않게)
			p.rest = minf(float(p.get("rest", 9.0)) + dt, 9.0)
			if not p.step.is_empty(): (p.ap as AnimationPlayer).speed_scale = lerpf(float(p.get("pace", 1.0)), 0.3, smoothstep(0.0, 0.6, p.rest)) if p.rest < 0.8 else lerpf(0.3, 1.0, smoothstep(0.8, 1.8, p.rest))
			p.left -= dt
			if not p.route.is_empty(): # 주인공이 길을 막아서 서 있다
				p.held += dt
				if not p.step.is_empty() and p.route.size() == 1 and p.pos.distance_to(at(p.route[0])) < float(p.step.arrive):      # 막힌 자리가 이미 다 온 곳이면 걷지 않고 그대로 선다. 한 장면만 걷고 서면 몸이 튄다
					p.node_at = p.route[0]
					p.route = []
					p.left = 0.6 if p.goal == "" else rng.randf_range(9.0, 22.0)
				elif p.left <= 0.0 and not _blocked(p, h, 0.0 if p.step.is_empty() else 0.15):      # 막혔던 거리보다 조금 더 비켜야 다시 걷는다. 같은 거리로 보면 한 장면만 걷고 다시 선다
					var to: String = p.goal if p.goal != "" else _want(p)
					var rest: Array = p.route
					p.state = "walk"
					p.phase = _lead(p)
					(p.ap as AnimationPlayer).play("walk", 0.32)
					(p.ap as AnimationPlayer).seek(p.phase * p.gait.dur, false)
					p.route = rest
					p.goal = to
			elif not p.home and h.distance_to(p.pos) < 0.68: # 주인공이 바짝 붙어 밀면 자리를 비켜 준다
				p.wait += dt
				if p.wait > 0.5:
					p.wait = 0.0
					p.left = 0.0
			elif p.left <= 0.0:
				if p.home and p.node_at != p.nook: go(p, p.nook)
				elif p.home: p.left = 20.0
				else:
					p.stop = (p.stop + 1 + rng.randi() % 2) % p.stops.size()
					go(p, _want(p))
		var cd: float = cam.distance_to(p.node.position)
		if cd < LIVE:
			p.ap.advance(dt)
			if not p.step.is_empty(): _plant(p, dt)
			_look(p, dt, hero)
		var sh := GeometryInstance3D.SHADOW_CASTING_SETTING_ON if cd < SHADOW else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		for mi in p.meshes:
			if mi.cast_shadow != sh: mi.cast_shadow = sh
		var b: float = 0.012 if p.inside else w.bounce
		if absf(b - p.bounce) > 0.002:
			p.bounce = b
			for k in p.mats: # 살과 머리카락, 옷이 땅과 옷에서 되받는 빛. 눈구멍과 옆머리의 그늘이 새까매지지 않게 한다
				if p.mats[k] is ShaderMaterial: p.mats[k].set_shader_parameter("fill", (p.hall_hair if p.inside and k in ["hair", "strand"] else b) * FILL) # 집 안에서 불을 등진 금발이 잿빛이 되지 않게 한다
			if p.hall_tint: # 집 안에서 머리카락이 되받는 빛은 하늘이 아니라 불빛의 색이다 (data/<이름>.json의 look.hall_tint)
				var t: Vector3 = Vector3(p.hall_tint[0], p.hall_tint[1], p.hall_tint[2]) if p.inside else Vector3(1.0, 0.86, 0.68)
				for k in ["hair", "strand"]:
					if p.mats.get(k) is ShaderMaterial: p.mats[k].set_shader_parameter("fill_color", t)
		if cd < LIVE: _lit(p, dt)

# 얼굴에 드는 볕의 몫과, 고개를 돌린 만큼. 살과 머리카락은 그림자 지도 대신 이 둘을 쓴다 (skin.gdshader, #55)
func _lit(p: Dictionary, dt: float) -> void:
	var sk: Skeleton3D = p.sk
	var now: Transform3D = sk.global_transform * sk.get_bone_global_pose(p.head)
	p.probe = p.get("probe", 0.0) - dt
	if p.probe <= 0.0: # 볕의 몫은 0.1초마다 셈하고 부드럽게 따라간다
		p.probe = 0.1
		p.sunlit = w.sun_open(now.origin + Vector3(0, 0.08, 0))
	var want: float = 1.0 - (1.0 - float(p.sunlit)) * w.sun.shadow_opacity
	p.shade = want if p.get("fresh_light", true) else lerpf(p.shade, want, 1.0 - exp(-dt * 6.0))
	p.fresh_light = false
	var turn := (now.basis * sk.get_bone_global_rest(p.head).basis.inverse()).orthonormalized().inverse()
	for k in p.mats:
		var m: Material = p.mats[k]
		if not (m is ShaderMaterial): continue
		m.set_shader_parameter("shade", p.shade)
		m.set_shader_parameter("to_rest", turn)
		if k == "cloth": m.set_shader_parameter("sunward", w.sun.global_basis.z)

# 가려는 쪽을 주인공이나 먼저 온 사람이 막고 있는가
func _blocked(p: Dictionary, h: Vector2, more := 0.0) -> bool:
	for q in list: # 5초를 기다려도 비키지 않으면 그냥 지나간다. 서로 끝없이 기다리지 않게 한다
		if q.idx < p.idx and p.held < 5.0 and _in_way(p, q.pos, more): return true
	return _in_way(p, h, more)

func _in_way(p: Dictionary, h: Vector2, more := 0.0) -> bool:
	var to: Vector2 = h - p.pos
	var d: Vector2 = at(p.route[0]) - p.pos if not p.route.is_empty() else Vector2(sin(p.yaw), cos(p.yaw))
	return to.length() < 0.95 + more and d.normalized().dot(to.normalized()) > 0.45

func _walk(p: Dictionary, dt: float, h: Vector2) -> void:
	if _blocked(p, h):
		if float(p.get("going", 0.0)) > 0.0: p.pos += Vector2(sin(p.yaw), cos(p.yaw)) * float(p.get("coast", 0.0)) * dt      # 이 장면의 몫은 마저 나아가고 멈춘다. 빼먹으면 몸이 한 장면 멎었다가 다시 나아간다
		_stand(p, 0.8)
		return
	var last: bool = p.route.size() == 1
	var to: Vector2 = at(p.route[0])
	var d: Vector2 = to - p.pos
	# 모퉁이는 조금 앞에서부터 돈다
	if not last and d.length() < 0.7:
		p.held = 0.0
		p.node_at = p.route.pop_front()
		if p.goal == "":
			p.goal = _want(p)
			p.route = route(p.node_at, p.goal).slice(1)
			if p.route.is_empty(): p.route = [p.node_at]
		return
	var want := atan2(d.x, d.y)
	if last and NODES[p.route[0]].has("face"): # 마지막 걸음에서는 보고 설 쪽으로 몸을 돌리기 시작한다
		want = lerp_angle(want, deg_to_rad(NODES[p.route[0]].face), smoothstep(0.7, 0.25, d.length()))
	var off := angle_difference(p.yaw, want)
	# 크게 돌아설 때는 제자리에서 잔걸음으로 돈다
	var ahead := smoothstep(1.9, 0.6, absf(off))
	var own: Dictionary = p.step
	var was: float = p.phase
	var adv: float = dt / p.gait.dur * lerpf(0.85, 1.0, ahead)
	if own.is_empty():
		p.yaw = wrapf(p.yaw + clampf(off * 6.0, -TURN, TURN) * dt, -PI, PI)
		p.speed = _speed(p) * lerpf(0.12, 1.0, ahead) * (adv * p.gait.dur / dt)
	else:
		p.warm = minf(float(p.get("warm", 0.0)) + dt / float(own.warm), 1.0)
		var warm: float = lerpf(0.6, 1.0, smoothstep(0.0, 1.0, p.warm))
		var near: float = smoothstep(0.2, 1.2, d.length()) if last else 1.0
		p.spin = clampf(off * 6.0, -float(own.turn), float(own.turn)) * lerpf(1.0, warm, ahead)      # 크게 돌아설 때까지 느리게 돌면 호가 커져서 옆의 물체를 밟는다
		p.yaw = wrapf(p.yaw + p.spin * dt, -PI, PI)
		adv = dt / p.gait.dur * lerpf(0.85, 1.0, ahead) * warm * lerpf(0.80, 1.0, near)
		p.going = minf(float(p.get("going", 0.0)) + dt / float(own.ramp), 1.0)
		p.speed = _speed(p) * lerpf(float(own.pivot), 1.0, ahead) * (adv * p.gait.dur / dt) * smoothstep(0.0, 1.0, p.going) * lerpf(0.85, 1.0, near)
		p.coast = p.speed
	(p.ap as AnimationPlayer).speed_scale = adv * p.gait.dur / dt
	p.phase = fposmod(p.phase + adv, 1.0)
	p.pos += Vector2(sin(p.yaw), cos(p.yaw)) * p.speed * dt
	p.y = lerpf(p.y, w.floor_y(p.pos.x, p.pos.y), 1.0 - exp(-dt * 14.0))
	if w.indoors(p.pos.x, p.pos.y) != p.inside: _layers(p)
	_place(p)
	if ahead > 0.3: # 제자리에서 도는 잔걸음은 소리를 내지 않는다
		for t in p.gait.touch:
			if fposmod(float(t[0]) - was - lead / p.gait.dur, 1.0) <= adv:
				var f: Vector3 = p.sk.global_transform * (p.sk as Skeleton3D).get_bone_global_pose(p.gait.ids[t[2]]).origin
				stepped.emit(p, t[1], Vector3(f.x, p.y, f.z))
	if last and (d.length() < float(own.get("arrive", 0.30)) or (d.length() < 0.8 and Vector2(sin(p.yaw), cos(p.yaw)).dot(d) < 0.0)):
		for q in p.gait.pass:
			if fposmod(q - was, 1.0) <= adv:
				p.node_at = p.route[0]
				p.route = []
				p.pace = (p.ap as AnimationPlayer).speed_scale
				if own.is_empty(): (p.ap as AnimationPlayer).speed_scale = 1.0
				_stand(p, 0.6 if p.goal == "" else rng.randf_range(9.0, 22.0)) # 걷는 사이에 밤낮이 바뀌었으면 곧 다시 간다
				return

# 주인공이 가까이 앞쪽에 있으면 바라본다. 눈동자가 먼저 가고 고개는 그 일부만 뒤따른다. 몇 초 바라보다가 다른 데를 보고, 가끔 눈을
# 깜박인다. 쉬지 않고 뚫어지게 쳐다보게 두었더니 사용자가 섬뜩하다고 했다 (#44)
func _look(p: Dictionary, dt: float, hero: Vector3) -> void:
	var d: Vector3 = hero - p.node.position
	var a := angle_difference(p.yaw, atan2(d.x, d.z))
	var r := Vector2(d.x, d.z).length()
	p.meet -= dt
	if r < GAZE and r > 0.4 and absf(a) < 1.75:
		if p.meet <= 0.0:
			p.met = not p.met
			p.meet = rng.randf_range(2.6, 5.0) if p.met else rng.randf_range(1.8, 4.0)
	else:
		p.met = false
		p.meet = minf(p.meet, 0.3)
	if p.get("calm", false): p.met = false # 시험: 앞만 본다
	var aim := Vector2.ZERO            # 바라볼 쪽 (rad, 왼쪽과 위가 +)
	if p.met: aim = Vector2(clampf(a, -1.05, 1.05), clampf(atan2(d.y + 0.10, r), -0.3, 0.3))
	# 눈동자는 가만히 있지 않고 조금씩 옮겨 다닌다
	p.dart -= dt
	if p.dart <= 0.0:
		p.dart = rng.randf_range(0.5, 1.6) if p.met else rng.randf_range(0.8, 2.6)
		p.glance = Vector2(rng.randf_range(-0.03, 0.03), rng.randf_range(-0.02, 0.02)) if p.met else Vector2(rng.randf_range(-0.22, 0.22), rng.randf_range(-0.12, 0.04))
	# 고개는 처음에 바라볼 쪽의 3분의 2만 돌고, 눈이 먼저 가 있는 동안 천천히 마저 따라간다. 고개를 덜 돌린 채로 두면 몇 초씩 곁눈으로 보게 된다 (#56)
	p.follow = move_toward(float(p.get("follow", 0.0)), 1.0 if p.met else 0.0, dt / 0.9)
	var part := lerpf(0.66, 0.93, smoothstep(0.0, 1.0, p.follow))
	var head := Vector2(clampf(aim.x * part, -0.92, 0.92), clampf(aim.y * part, -0.25, 0.25))
	p.gaze = lerpf(p.gaze, head.x, 1.0 - exp(-dt * 3.2))
	p.nod = lerpf(p.nod, head.y, 1.0 - exp(-dt * 3.2))
	var want: Vector2 = aim + p.glance - Vector2(p.gaze, p.nod)
	want = Vector2(clampf(want.x, -0.42, 0.42), clampf(want.y, -0.26, 0.2))
	p.eyes = p.eyes.lerp(want, 1.0 - exp(-dt * 26.0))
	if p.carved: p.mats.skin.set_shader_parameter("gaze", Vector2(p.eyes.x, -p.eyes.y) * 0.95)
	# 깜박임: 0.09초에 감고 0.16초에 뜬다. 눈을 내리깔면 눈꺼풀도 조금 따라 내려온다
	p.blink -= dt
	if p.blink < -0.25: p.blink = rng.randf_range(1.8, 5.2) if rng.randf() > 0.12 else 0.12
	var shut := 0.0
	if p.blink < 0.0: shut = smoothstep(0.0, 0.09, -p.blink) * (1.0 - smoothstep(0.09, 0.25, -p.blink))
	var lid: float = LID * maxf(shut, clampf(-p.eyes.y, 0.0, 0.26) * 0.9)
	var sk: Skeleton3D = p.sk
	for i in p.lids:
		if i >= 0 and p.carved: sk.set_bone_pose_rotation(i, sk.get_bone_rest(i).basis.get_rotation_quaternion() * Quaternion(LID_AXIS, lid))
	# 고개를 많이 돌리면 몸통도 따라 돈다. 사람은 30~40도를 넘게 돌아볼 때 가슴도 함께 돌린다. 몸통은 고개보다 늦게 따라가고,
	# 목과 머리는 몸통이 맡지 않은 나머지만 돈다 (data/<이름>.json의 gaze. 사용자가 12-28에 가슴도 같이 돌게 고치라고 함)
	var gz: Dictionary = info[p.who].get("gaze", {})
	var twist := 0.0
	if not p.trunk.is_empty():
		var over: float = maxf(absf(p.gaze) - float(gz.get("trunk_from", 0.52)), 0.0) * float(gz.get("trunk_share", 0.6))
		p.twist = lerpf(float(p.get("twist", 0.0)), signf(p.gaze) * over, 1.0 - exp(-dt * float(gz.get("trunk_rate", 1.6))))
		twist = p.twist
	if absf(p.gaze) < 0.004 and absf(p.nod) < 0.004 and absf(twist) < 0.004: return
	var bones: Array = []
	for t in p.trunk: bones.append([t[0], twist * t[1], 0.0])
	for q in [["neck", 0.4], ["head", 0.6]]: bones.append([p[q[0]], (p.gaze - twist) * q[1], p.nod * q[1]])
	for b in bones:
		var i: int = b[0]
		if i < 0: continue
		var g := sk.get_bone_global_pose(i)
		var turn := Basis(Vector3.UP, b[1]) * Basis(Vector3.RIGHT, -b[2])
		var pg := sk.get_bone_global_pose(sk.get_bone_parent(i)).basis
		sk.set_bone_pose_rotation(i, (pg.inverse() * turn * g.basis).orthonormalized().get_rotation_quaternion())
