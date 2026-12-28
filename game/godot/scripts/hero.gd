class_name Hero
extends Node3D
# 주인공: 서 있기, 걷기, 뛰기를 섞고, 몸을 옮긴다.
# 수치와 방법은 game/web의 시제품에서 옮겨 온 것이다. (Claude가 정한 결정, game/README.md)
#
# - 걷기와 뛰기는 한 걸음의 박자(phase, 0~1, 0은 왼발이 가장 앞에 있을 때)를 함께 쓴다.
# - 서 있다가 출발할 때와 멈출 때는 두 발이 나란히 지나는 때를 쓴다.
# - 땅을 디딘 발이 있으면 그 발이 땅에서 움직이지 않도록 몸을 옮긴다(디딘 발 고정).
#   두 발이 모두 떠 있으면 모션 캡처의 빠르기로 옮긴다.

const BLEND_T := 0.18 # 서 있기, 걷기, 뛰기를 섞는 시간 상수(초)
const WADE_SLOW := 0.55 # 허리까지 잠기면 걸음이 이만큼 느려진다 (Claude가 정한 결정)
const WADE_WALK := 0.38 # 이보다 깊으면(무릎 위) 뛰지 않고 걷는다(m)
const TURN_RATE := 9.0 # 몸을 원하는 방향으로 돌리는 빠르기(1/초)
const MAX_TURN := 7.0 # 몸을 돌리는 가장 큰 각속도(rad/초)
const BODY_RADIUS := 0.3 # 바위를 비켜 갈 때 쓰는 몸의 반지름(m)
const HEEL_TOL := 0.025 # 발목 뼈가 가장 낮은 높이에서 이만큼 안에 있으면 디딘 것으로 본다(m)
const TOE_TOL := 0.012 # 발가락 뼈의 같은 값(m)
# 옷(outfit: 튜닉, 허리띠, 바지와 각반, 신발. bare: 맨몸)마다 원본과 가벼운 판이 있다. 모델은 tools/sync_assets.sh가 가져온다.
const MODELS := {
	"outfit": {"full": "res://assets/hero/hero-outfit.glb", "lod": "res://assets/hero/hero-outfit-lod.glb"},
	"bare": {"full": "res://assets/hero/hero.glb", "lod": "res://assets/hero/hero-8k.glb"},
}

var speeds := {"walk": 1.145, "run": 3.251} # 모션 캡처의 빠르기(m/s), scores.json에서 온다
# 동작을 트는 배율. 뛰기의 보폭은 동작에서 이미 늘렸고(pipeline/characters/hero.json의 stride), 여기서는 박자만 조금 올린다.
# 박자는 분당 164걸음에서 173걸음이 된다. 모션 캡처에서 4 m/s로 뛰는 사람들의 160~187걸음 안이다 (Claude가 정한 결정)
const RATE := {"walk": 1.0, "run": 1.06}

var yaw := 0.0
var target_yaw := 0.0
var speed := 0.0 # 화면에 보이는 빠르기(m/s)
var pace := 0.0 # 지금 섞인 걸음이 고르게 나아가는 빠르기(m/s). 카메라가 따라가는 자리에 쓴다 (main.gd의 _follow)
var state := "idle"
var w := {"idle": 1.0, "walk": 0.0, "run": 0.0}
var phase := 0.0
var moving := "" # 걷거나 뛰는 중이면 그 동작
var stop_wait := 0.0
# 디딘 발이 몸을 이끄는 빠르기가 고른 걸음(pace)에서 벗어나는 만큼(m/s, x와 z). 발꿈치가 닿는 순간의 발은 아직 앞으로 가고 있어서,
# 그대로 따르면 달릴 때 한 걸음마다 몸이 한 장 동안 9.9 cm에서 6.4 cm로 멈칫했다(40장 기준). 그래서 벗어나는 만큼이 갑자기 바뀌지 않게
# DEV_ACC(m/s², 걷기와 뛰기)로 묶는다. 걷는 발은 미끄러지지 않고, 달리는 발은 초속 3.9 m로 가는 동안 초속 0.14 m쯤 미끄러진다. 사용자가 본 "약간 버벅이는 느낌"의
# 한 원인으로 본다 (#26, Claude가 정한 결정)
const DEV_ACC := [16.0, 10.0]
var dev := Vector2.ZERO
var lock = null # {key, world}: 지난 프레임에 고정한 디딘 점
var outfit := "outfit"
var kind := "full"
var rig: Dictionary = {}
var rigs := {}
var bounced: Array[StandardMaterial3D] = [] # 땅에서 되비친 빛을 받는 옷의 재질
var skins: Array[ShaderMaterial] = []       # 살의 재질
var _bounce := -1.0

func set_bounce(v: float) -> void:
	if absf(v - _bounce) < 0.002: return
	_bounce = v
	for m in bounced: m.emission_energy_multiplier = v
	for k in skins: k.set_shader_parameter("fill", v)

var world # World: 바위와 울타리
var safe_pos := Vector3.ZERO # 갈 수 있는 범위 안에 있던 마지막 자리
var safe_t := 0.0
var afloat := false # 배에 타고 있으면 발밑에 땅의 그늘을 그리지 않는다 (boat_ride.gd)
var wade := 0.0 # 몸이 잠긴 깊이(m). 0이면 땅 위다
signal stepped(part: String, at: Vector3, run: float) # 발꿈치(heel)나 발끝(toe)이 닿거나, 서면서 발을 내려놓는(settle) 때 (발소리, #42)
var lead := 0.0 # 소리가 늦게 들리는 시간(초). life_sounds.gd가 넣는다
var heard := -1.0 # 발소리를 알린 데까지의 박자
var settle := -1.0 # 멈추면서 마지막 발을 내려놓을 때까지 남은 시간(초)
var inside := false # 집 안에 있으면 실내의 빛(층 2)을 받는다

func _ready() -> void:
	var f := FileAccess.open("res://data/hero.json", FileAccess.READ)
	if f:
		var info = JSON.parse_string(f.get_as_text())
		if info is Dictionary and info.has("speeds"):
			for k in info.speeds: speeds[k] = float(info.speeds[k])

func use_rig(o: String, k: String) -> void:
	var prev_idle := 0.0
	if not rig.is_empty():
		prev_idle = rig.idle_time
		rig.root.visible = false
	var key := o + "/" + k
	if not rigs.has(key):
		rigs[key] = _load_rig(MODELS[o][k])
		if k == "full" and light_shadow: _shadow_from(rigs[key], MODELS[o]["lod"])
	rig = rigs[key]
	outfit = o
	kind = k
	rig.root.visible = true
	rig.idle_time = prev_idle # 서 있기를 이어서 바꾼다
	lock = null
	if use_on: _use_ready(rig)
	set_barefoot(barefoot, true)
	_apply_layers()
	_apply_pose(0.0)

# 그림자는 가벼운 판의 모델로 드리운다. 그림자 지도는 두 겹이라, 원본(7만 3천 면)을 화면까지 세 번 그리게 된다.
# 두 판의 뼈대가 같아서, 가벼운 판의 메시를 원본의 뼈대에 붙이면 같은 동작을 한다. (Claude가 정한 결정)
var light_shadow := true

func _shadow_from(r: Dictionary, path: String) -> void:
	var sk: Skeleton3D = r.sk
	var root: Node3D = load(path).instantiate()
	var from: Skeleton3D = root.find_children("*", "Skeleton3D", true, false)[0]
	var same := from.get_bone_count() == sk.get_bone_count()
	for i in from.get_bone_count():
		if not same: break
		same = from.get_bone_name(i) == sk.get_bone_name(i) and from.get_bone_rest(i).is_equal_approx(sk.get_bone_rest(i))
	if not same:
		push_warning("그림자용 모델의 뼈대가 달라서 원본의 그림자를 쓴다: " + path)
		root.free()
		return
	for m in r.root.find_children("*", "MeshInstance3D", true, false):
		(m as MeshInstance3D).cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	for m in root.find_children("*", "MeshInstance3D", true, false):
		var mi: MeshInstance3D = m
		var tf := mi.transform
		mi.owner = null
		mi.get_parent().remove_child(mi)
		sk.add_child(mi)
		mi.transform = tf
		mi.skeleton = NodePath("..")
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY
		mi.extra_cull_margin = 1.5
	root.free()

func _load_rig(path: String) -> Dictionary:
	var root: Node3D = load(path).instantiate()
	# 애니메이션은 장면 트리 안에서만 뼈에 적용되므로 먼저 붙인다. 두 모델을 다 붙여 두고 보이는 것만 바꾼다.
	add_child(root)
	var saved_tf := transform
	transform = Transform3D.IDENTITY # 걸음은 주인공의 좌표에서 읽는다
	var ap: AnimationPlayer = root.find_children("*", "AnimationPlayer", true, false)[0]
	var sk: Skeleton3D = root.find_children("*", "Skeleton3D", true, false)[0]
	for m in root.find_children("*", "MeshInstance3D", true, false):
		var mi: MeshInstance3D = m
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
		# 뼈로 움직인 살은 처음의 경계 상자를 벗어나므로 넉넉히 잡는다
		mi.extra_cull_margin = 1.5
		_tune_materials(mi)
	var bones := {}
	for n in ["hips", "foot.L", "foot.R", "toe.L", "toe.R"]:
		bones[n] = sk.find_bone(n)
	var r := {"root": root, "ap": ap, "sk": sk, "bones": bones, "idle_time": 0.0, "dur": {}, "offs": {}, "pass": {}, "low": {}}
	for a in ["idle", "walk", "run"]:
		ap.get_animation(a).loop_mode = Animation.LOOP_LINEAR
		r.dur[a] = ap.get_animation(a).length
	# 걸음의 박자를 읽는다
	var low := {"L": 9.0, "R": 9.0, "toeL": 9.0, "toeR": 9.0}
	for a in ["walk", "run"]:
		var g := _read_gait(r, a)
		r.offs[a] = g.lead
		r.pass[a] = g.pass
		for key in low: low[key] = min(low[key], g.low[key])
	r.low = low
	r.sole = _read_soles(r)
	transform = saved_tf
	# 세 동작을 섞는 트리: idle과 walk를 섞고, 그것과 run을 섞는다. 걷기와 뛰기의 시간은 박자로 직접 정한다.
	var tree := AnimationTree.new()
	tree.name = "Mixer"
	var bt := AnimationNodeBlendTree.new()
	for a in ["idle", "walk", "run"]:
		var an := AnimationNodeAnimation.new()
		an.animation = a
		bt.add_node(a, an)
		var seek := AnimationNodeTimeSeek.new()
		bt.add_node(a + "_seek", seek)
		bt.connect_node(a + "_seek", 0, a)
	var b1 := AnimationNodeBlend2.new()
	var b2 := AnimationNodeBlend2.new()
	bt.add_node("iw", b1)
	bt.add_node("all", b2)
	bt.connect_node("iw", 0, "idle_seek")
	bt.connect_node("iw", 1, "walk_seek")
	bt.connect_node("all", 0, "iw")
	bt.connect_node("all", 1, "run_seek")
	# 가구를 쓰는 동작 (#47): 두 자리(ua, ub)를 번갈아 써서 앉기에서 앉아 있기로 이어 섞고, 그 결과를 걸음 위에 덮는다
	for a in ["ua", "ub"]:
		var an := AnimationNodeAnimation.new()
		an.animation = "idle"
		bt.add_node(a, an)
		var seek := AnimationNodeTimeSeek.new()
		bt.add_node(a + "_seek", seek)
		bt.connect_node(a + "_seek", 0, a)
	bt.add_node("uab", AnimationNodeBlend2.new())
	bt.add_node("use", AnimationNodeBlend2.new())
	bt.connect_node("uab", 0, "ua_seek")
	bt.connect_node("uab", 1, "ub_seek")
	bt.connect_node("use", 0, "all")
	bt.connect_node("use", 1, "uab")
	bt.connect_node("output", 0, "use")
	tree.tree_root = bt
	tree.callback_mode_process = AnimationMixer.ANIMATION_CALLBACK_MODE_PROCESS_MANUAL
	root.add_child(tree)
	tree.anim_player = tree.get_path_to(ap)
	tree.root_node = tree.get_path_to(root)
	tree.active = true
	r.tree = tree
	r.bt = bt
	return r

# 재질을 손본다. 가져온 재질은 면마다(surface) 하나씩이고, 이름은 Blender의 재질 이름이다.
# - 살(hero-body): 가져온 재질은 거칠기 1이라 분필처럼 보인다. 피부답게 조금 윤이 나게 하고 빛 번짐(SSS)을 켠다. 아래를 보는 살은
#   되비친 빛을 받는다 (shaders/hero_skin.gdshaderinc).
# - 튜닉(tunic)과 바지(trousers): 축융한 양모라 반사를 약하게 둔다. 엔진의 기본 반사(0.5)는 어두운 천 위에 회색 막을
#   씌운다. 천의 잔털이 빛을 받는 모습은 가장자리 빛(rim)으로 흉내 낸다.
# - 신발(shoes): 거칠기는 가져온 그림(무광의 길든 가죽)을 쓰고, 반사는 Blender의 값(Specular IOR Level 0.3)에 맞춰 0.3으로
#   낮춘다. 엔진은 glTF의 반사 확장(KHR_materials_specular)을 읽지 않아서 기본값 0.5가 되고, 가죽이 번들거려 보였다.
# - 가죽(leather), 놋쇠(brass): 가져온 값(거칠기, 금속성, 반사)을 그대로 쓴다.
# (Claude가 정한 결정, game/README.md)
func _tune_materials(mi: MeshInstance3D) -> void:
	for i in mi.mesh.get_surface_count():
		var mat = mi.mesh.surface_get_material(i)
		if not (mat is StandardMaterial3D): continue
		var m: StandardMaterial3D = mat.duplicate()
		m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
		var n := m.resource_name
		if n.begins_with("hero-body"): # 턱 밑이 새까매지지 않게 따로 만든 재질로 그린다 (shaders/hero_skin.gdshaderinc)
			var k := ShaderMaterial.new()
			k.shader = _skin_shader(Settings.sss)
			k.set_shader_parameter("tex", m.albedo_texture)
			if m.normal_texture: k.set_shader_parameter("normal_tex", m.normal_texture)
			skins.append(k)
			mi.set_surface_override_material(i, k)
			continue
		if n.begins_with("tunic") or n.begins_with("trousers"):
			m.metallic_specular = 0.15
			m.rim_enabled = true
			m.rim = 0.25
			m.rim_tint = 0.5
		elif n.begins_with("shoes"):
			m.metallic_specular = 0.3
		if n.begins_with("tunic") or n.begins_with("trousers") or n.begins_with("shoes"):
			# 볕 든 풀밭과 모래에서 되비친 따뜻한 빛. 엔진은 이 빛을 셈하지 않아서, 해를 등진 푸른 천이 하늘빛만 받아 채도 높은
			# 군청색 판으로 보였다 (독립 평가). 세기는 world.gd의 bounce가 정한다
			m.emission_enabled = true
			m.emission_texture = m.albedo_texture
			if n.begins_with("tunic"): # 천의 빛깔에 잔털이 흩는 옅은 빛을 더한다: 대청으로 물들인 천은 빨강을 거의 되비추지 않아서, 곱하기만 하면 더 파래진다
				m.emission_operator = BaseMaterial3D.EMISSION_OP_ADD
				m.emission = Color(0.28, 0.25, 0.215)
			else:
				m.emission_operator = BaseMaterial3D.EMISSION_OP_MULTIPLY
				m.emission = Color(1.0, 0.86, 0.66)
			m.emission_energy_multiplier = 0.0
			bounced.append(m)
		mi.set_surface_override_material(i, m)

# 화질을 바꾸면 살의 빛 번짐을 켜거나 끈다
func set_sss(on: bool) -> void:
	for k in skins: k.shader = _skin_shader(on)

func _skin_shader(sss: bool) -> Shader:
	return load("res://shaders/hero_skin%s.gdshader" % ("_sss" if sss else ""))

# 한 주기를 고르게 나눠 두 발이 골반보다 얼마나 앞에 있는지 잰다.
# lead: 왼발이 가장 앞에 오는 때(0~1). pass: 두 발이 나란히 지나는 때(박자의 값).
func _read_gait(r: Dictionary, a: String) -> Dictionary:
	var ap: AnimationPlayer = r.ap
	var sk: Skeleton3D = r.sk
	var b: Dictionary = r.bones
	ap.play(a)
	var n := 120
	var zl := []
	var zr := []
	var low := {"L": 9.0, "R": 9.0, "toeL": 9.0, "toeR": 9.0}
	var dur: float = r.dur[a]
	for i in n:
		ap.seek(dur * i / n, true)
		var h := _bone_pos(sk, b["hips"])
		var l := _bone_pos(sk, b["foot.L"])
		var rr := _bone_pos(sk, b["foot.R"])
		zl.append(l.z - h.z)
		zr.append(rr.z - h.z)
		low.L = min(low.L, l.y)
		low.R = min(low.R, rr.y)
		low.toeL = min(low.toeL, _bone_pos(sk, b["toe.L"]).y)
		low.toeR = min(low.toeR, _bone_pos(sk, b["toe.R"]).y)
	ap.stop()
	var lead := float(zl.find(zl.max())) / n
	var passes := []
	for i in n:
		var d0: float = zl[i] - zr[i]
		var d1: float = zl[(i + 1) % n] - zr[(i + 1) % n]
		if d0 * d1 <= 0 and d0 != d1:
			passes.append(fposmod((i + d0 / (d0 - d1)) / n - lead, 1.0))
	return {"lead": lead, "pass": passes, "low": low}

# 발바닥의 두 점(발꿈치, 발끝)을 서 있는 자세에서 뼈에 붙여 둔다. 발목의 뼈는 땅에서 8 cm쯤 떠 있어서, 그 높이로는 닿는 때를 알 수 없다 (#42)
func _read_soles(r: Dictionary) -> Dictionary:
	var ap: AnimationPlayer = r.ap
	var sk: Skeleton3D = r.sk
	ap.play("idle")
	ap.seek(0.0, true)
	var out := {}
	for side in ["L", "R"]:
		var a := _bone_pos(sk, r.bones["foot." + side])
		var t := _bone_pos(sk, r.bones["toe." + side])
		var f := Vector3(t.x - a.x, 0, t.z - a.z).normalized()
		var y := minf(0.0, t.y)
		out[side + "heel"] = (sk.global_transform * sk.get_bone_global_pose(r.bones["foot." + side])).affine_inverse() * (Vector3(a.x, y, a.z) - f * 0.05)
		out[side + "toe"] = (sk.global_transform * sk.get_bone_global_pose(r.bones["toe." + side])).affine_inverse() * (Vector3(t.x, y, t.z) + f * 0.03)
	# 걷기와 뛰기의 한 바퀴에서 두 점이 땅에 닿는 때(동작의 0~1)
	r.sole = out
	r.touch = {}
	for g in ["walk", "run"]:
		ap.play(g)
		var up := {}
		var was := {}
		var list := []
		for i in 480: # 두 바퀴를 돌아서, 처음에 이미 닿아 있던 발도 다음 바퀴에서 잡는다
			ap.seek(float(r.dur[g]) * (i % 240) / 240.0, true)
			for k in out:
				var y := (sk.global_transform * sk.get_bone_global_pose(r.bones[("foot." if k.ends_with("heel") else "toe.") + k[0]]) * (out[k] as Vector3)).y
				if y > SOLE_OFF: up[k] = true
				elif y < SOLE_ON and up.get(k, false):
					up[k] = false
					if i >= 240: list.append([((i % 240) - (SOLE_ON - y) / maxf(float(was[k]) - y, 1e-4)) / 240.0, k])
				was[k] = y
		r.touch[g] = list
	ap.stop()
	return out

const SOLE_ON := 0.008  # 발바닥의 점이 이보다 낮으면 닿은 것으로 본다 (m)
const SOLE_OFF := 0.035 # 이보다 높이 들려야 뗀 것으로 본다

func sole_y(side: String, part: String) -> float:
	return _sole(side, part).y - position.y

func _sole(side: String, part: String) -> Vector3:
	var sk: Skeleton3D = rig.sk
	return sk.global_transform * sk.get_bone_global_pose(rig.bones[("foot." if part == "heel" else "toe.") + side]) * (rig.sole[side + part] as Vector3)

# 소리는 내라고 한 뒤 조금 늦게 들린다(lead). 걸음은 같은 동작이 되풀이되므로, 그 시간과 프레임의 절반만큼 앞선 박자로 닿을 때를 미리 안다.
func _tell_steps(dt: float, adv: float) -> void:
	if settle >= 0.0:
		settle -= dt
		if settle < 0.0: stepped.emit("settle", position, 0.0)
	var gait: float = w.walk + w.run
	if adv <= 0.0 or gait < 0.3:
		heard = -1.0
		return
	var g := "run" if w.run > w.walk else "walk"
	var to := phase + adv / dt * (lead + dt * 0.5)
	if heard < 0.0: heard = to - adv
	var span := wrapf(to - heard, -0.5, 0.5)
	if span <= 0.0: return # 걸음이 느려져 앞선 박자가 뒤로 물러나면 기다린다
	for t in rig.touch[g]:
		if fposmod(float(t[0]) - float(rig.offs[g]) - heard, 1.0) >= span: continue
		var q := _sole(t[1][0], t[1].substr(1))
		stepped.emit(t[1].substr(1), Vector3(q.x, position.y, q.z), w.run / gait)
	heard = fposmod(to, 1.0)

# 뼈의 자리(세계 좌표). 걸음을 읽을 때는 주인공을 원점에 두므로 주인공의 좌표와 같다.
static func _bone_pos(sk: Skeleton3D, i: int) -> Vector3:
	return sk.global_transform * sk.get_bone_global_pose(i).origin

# 뼈의 자리(세계 좌표)
func bone_world(n: String) -> Vector3:
	var sk: Skeleton3D = rig.sk
	return sk.global_transform * sk.get_bone_global_pose(rig.bones[n]).origin

func _apply_pose(dt: float) -> void:
	var tree: AnimationTree = rig.tree
	rig.idle_time = fmod(rig.idle_time + dt, rig.dur.idle)
	tree.set("parameters/idle_seek/seek_request", rig.idle_time)
	for a in ["walk", "run"]:
		tree.set("parameters/%s_seek/seek_request" % a, fmod(phase + rig.offs[a], 1.0) * rig.dur[a])
	var iw: float = w.idle + w.walk
	tree.set("parameters/iw/blend_amount", w.walk / iw if iw > 1e-6 else 0.0)
	tree.set("parameters/all/blend_amount", w.run)
	tree.set("parameters/use/blend_amount", use_w)
	if use_on and rig.has("use"):
		for i in 2:
			var c: Dictionary = use_slot[i]
			if c.name == "": continue
			var node: AnimationNodeAnimation = rig.bt.get_node(["ua", "ub"][i])
			if node.animation != StringName(c.name): node.animation = c.name
			var len: float = rig.use[c.name]
			tree.set("parameters/%s_seek/seek_request" % ["ua", "ub"][i], fmod(c.t, len) if c.name in use_loops else minf(c.t, len))
		tree.set("parameters/uab/blend_amount", use_mix)
	tree.advance(0.0)
	if use_on and use_lap: _lap()

# 한 프레임을 넘긴다. stick: {x, y, m, run} (화면 기준: x는 오른쪽, y는 아래), cam_yaw: 카메라의 방향
func step(dt: float, stick: Dictionary, cam_yaw: float) -> void:
	var want := "idle"
	if drive != null: # 쓸 가구의 앞까지 스스로 걸어간다 (furniture_use.gd)
		var d = world.steer(Vector2(position.x, position.z), drive, BODY_RADIUS)
		if d != null:
			want = "walk"
			target_yaw = atan2(d.x, d.y)
	elif stick.m > PlayerInput.DEAD:
		want = "run" if stick.run and wade < WADE_WALK else "walk"
		# 조이스틱의 위는 카메라가 보는 쪽이다
		var fwd := Vector2(-sin(cam_yaw), -cos(cam_yaw))
		var right := Vector2(cos(cam_yaw), -sin(cam_yaw))
		var mv: Vector2 = fwd * -stick.y + right * stick.x
		# 울타리나 바위에 닿은 채 그쪽으로 밀면, 막힌 쪽을 빼고 남은 방향으로 비켜 걷는다. 거의 정면이면 선다.
		var d = world.steer(Vector2(position.x, position.z), mv, BODY_RADIUS) if world else mv.normalized()
		if d == null: want = "idle"
		else: target_yaw = atan2(d.x, d.y)

	var gait: float = w.walk + w.run
	if want != "idle":
		if moving == "" and gait < 0.05:
			var p: Array = rig.pass[want]
			phase = p[0] if p.size() > 0 else 0.0
		moving = want
		stop_wait = 0.0

	var dy := wrapf(target_yaw - yaw, -PI, PI)
	var turn := clampf(dy * (1.0 - exp(-TURN_RATE * dt)), -MAX_TURN * dt, MAX_TURN * dt)
	yaw = wrapf(yaw + turn, -PI, PI)

	# 물속에서는 물을 밀며 걷는다: 박자를 늦추면 디딘 발에 맞춰 나아가는 빠르기도 함께 준다
	var drag := 1.0 - WADE_SLOW * smoothstep(0.08, 0.85, wade)
	var adv := 0.0
	if gait > 1e-4:
		adv = (w.walk * RATE.walk / rig.dur.walk + w.run * RATE.run / rig.dur.run) / gait * dt * drag
		phase = fmod(phase + adv, 1.0)

	# 멈출 때는 하던 걸음을 이어 가다가 두 발이 나란히 지나는 때에 선다
	if want == "idle" and moving != "":
		stop_wait += dt
		var passes: Array = rig.pass["run" if w.run > w.walk else "walk"]
		var prev := phase - adv
		var crossed := false
		for q in passes:
			if fposmod(q - prev, 1.0) <= adv: crossed = true
		if crossed or gait < 0.05 or stop_wait > 0.8:
			moving = ""
			if gait > 0.3: settle = BLEND_T
	var target := moving if moving != "" else "idle"
	state = target

	var k := 1.0 - exp(-dt / BLEND_T)
	for n in ["idle", "walk", "run"]:
		w[n] += ((1.0 if n == target else 0.0) - w[n]) * k

	# 이 프레임의 자세를 만든다. 몸의 자리는 아직 지난 프레임의 것이고, 방향만 새것이다.
	rotation.y = yaw
	_apply_pose(dt)

	pace = (w.walk * speeds.walk * RATE.walk + w.run * speeds.run * RATE.run) * drag
	var before := position
	var plant = _planted_point("")
	var even := Vector2(sin(yaw), cos(yaw)) * pace
	var acc := lerpf(DEV_ACC[0], DEV_ACC[1], clampf(w.run, 0.0, 1.0)) * dt
	if plant != null and lock != null and lock.key[0] == plant.key[0]: # 같은 발을 디디고 있다. 발꿈치에서 발끝으로 옮겨 간 장에서도 그 점의 앞 장 자리에 맞춘다
		var was: Vector3 = lock.all[plant.key]
		dev = dev.move_toward(Vector2(was.x - plant.world.x, was.z - plant.world.z) / maxf(dt, 1e-6) - even, acc)
	elif plant == null: # 두 발이 다 떴을 때. 발이 막 닿은 장에서는 앞 장의 값을 그대로 쓴다
		dev = dev.move_toward(Vector2.ZERO, acc * 0.3)
	position.x += (even.x + dev.x) * dt
	position.z += (even.y + dev.y) * dt
	if world:
		var p2: Vector2 = world.move(Vector2(before.x, before.z), Vector2(position.x, position.z), BODY_RADIUS)
		position.x = p2.x
		position.z = p2.y
		_update_indoors()
	lock = null
	if plant != null:
		var all := {}
		for q in ["Lheel", "Ltoe", "Rheel", "Rtoe"]: all[q] = _planted_point(q).world
		lock = {"key": plant.key, "world": all[plant.key], "all": all}
	var moved := Vector2(position.x - before.x, position.z - before.z).length() / maxf(dt, 1e-6)
	speed += (moved - speed) * (1.0 - exp(-dt / 0.25))
	_tell_steps(dt, adv)

# ---------------------------------------------------------------- 가구를 쓰는 동작 (#47, scripts/furniture_use.gd)
# 동작과 맨발은 따로 된 GLB(hero-use.glb)에 있다. 주인공과 뼈대가 같아서, 동작을 주인공의 AnimationPlayer에 넣어 쓴다.
# 맨몸 모델에는 허리띠의 뼈가 없으므로 그 뼈의 트랙은 뺀다.

var use_loops := ["sit", "lie"] # 되풀이하는 동작. 다른 스크립트가 더 넣는다
var use_more: Array[Callable] = [] # 모델에 동작을 더 붙이는 것 (training.gd). 모델을 처음 쓸 때 한 번씩 부른다
var use_lap := true # 넓적다리를 들면 튜닉을 앉은 모양으로 바꾸는가
const LAP := [35.0, 85.0] # 넓적다리를 이만큼(도) 들면 튜닉의 뒷자락이 의자 위에 깔린다 (pipeline/humanoid/lap.py)
var drive = null # Vector2: 이 방향으로 스스로 걷는다
var use_src: Node3D
var use_on := false
var use_w := 0.0 # 걸음 위에 덮는 정도(0~1)
var use_want := 0.0
var use_rate := 8.0
var use_slot: Array = [{"name": "", "t": 0.0}, {"name": "", "t": 0.0}]
var use_mix := 0.0 # 두 자리를 섞는 정도. 0이면 첫 자리, 1이면 둘째 자리
var use_cur := 0
var use_fade := 0.0
var barefoot := false
var left_shoes: Skeleton3D # 침대 옆에 벗어 둔 신

func load_use(path: String) -> bool:
	if not ResourceLoader.exists(path): return false
	use_src = load(path).instantiate()
	return true

# 동작을 꺼내 쓰려고 연 모델은 장면에 넣지 않아서 저절로 지워지지 않는다. 남겨 두면 그 메시의 인스턴스가 엔진이 꺼질 때까지 남고,
# 안드로이드의 OpenGL에서 엔진이 이미 지운 메시를 건드리다 죽었다 (기기 시험, 0.1.145와 0.1.149)
func _exit_tree() -> void:
	if use_src != null: use_src.free()
	use_src = null

# 이 모델에 동작과 맨발을 붙인다. 처음 쓸 때 한 번만 한다
func _use_ready(r: Dictionary) -> void:
	if r.has("use") or use_src == null: return
	var from: AnimationPlayer = use_src.find_children("*", "AnimationPlayer", true, false)[0]
	var sk: Skeleton3D = r.sk
	var lib: AnimationLibrary = r.ap.get_animation_library("")
	var base := str(r.ap.get_animation("idle").track_get_path(0)).get_slice(":", 0)
	r.use = {}
	for a in from.get_animation_list():
		var an: Animation = from.get_animation(a).duplicate(true)
		for i in range(an.get_track_count() - 1, -1, -1):
			var bone := str(an.track_get_path(i)).get_slice(":", 1)
			if sk.find_bone(bone) < 0: an.remove_track(i)
			else: an.track_set_path(i, NodePath(base + ":" + bone))
		an.loop_mode = Animation.LOOP_LINEAR if a in use_loops else Animation.LOOP_NONE
		if lib.has_animation(a): lib.remove_animation(a)
		lib.add_animation(a, an)
		r.use[a] = an.length
	r.lap = []
	r.shoes = []
	for m in sk.find_children("*", "MeshInstance3D", true, false):
		var mi: MeshInstance3D = m
		if mi.find_blend_shape_by_name("lap.L") >= 0: r.lap.append(mi)
		if String(mi.name).begins_with("shoes"): r.shoes.append(mi)
	if not r.shoes.is_empty():
		var f: MeshInstance3D = use_src.find_children("feet*", "MeshInstance3D", true, false)[0].duplicate()
		sk.add_child(f)
		f.skeleton = NodePath("..")
		f.extra_cull_margin = 1.5
		f.layers = (r.shoes[0] as MeshInstance3D).layers
		f.visible = false
		_tune_materials(f)
		r.feet = f
	r.flex = {"hips": sk.find_bone("hips"), "L": sk.find_bone("thigh.L"), "R": sk.find_bone("thigh.R")}
	for f in use_more: f.call(r)

func play_use(clip: String, fade: float) -> void:
	_use_ready(rig)
	if not use_on:
		use_on = true
		use_w = 0.0
		use_slot[0].name = ""
		use_slot[1].name = ""
		use_cur = 1
		use_mix = 0.0
		use_rate = 1.0 / maxf(fade, 0.02)
		fade = 0.0
	use_want = 1.0
	use_cur = 1 - use_cur
	use_slot[use_cur] = {"name": clip, "t": 0.0}
	use_fade = fade
	if fade <= 0.0: use_mix = float(use_cur)

# 가구를 쓰는 동안의 한 프레임: 몸의 자리는 그대로 두고 동작만 넘긴다
func hold_use(dt: float) -> void:
	for c in use_slot:
		if c.name != "": c.t += dt
	use_mix = move_toward(use_mix, float(use_cur), dt / use_fade) if use_fade > 0.0 else float(use_cur)
	use_w = move_toward(use_w, use_want, dt * use_rate)
	speed += (0.0 - speed) * (1.0 - exp(-dt / 0.25))
	pace = 0.0
	_apply_pose(dt)

# 일어선 뒤 걸음의 동작으로 돌아간다. 일어선 자세가 서 있기의 첫 프레임이므로 짧게 섞는다
func stop_use(now: bool) -> void:
	use_want = 0.0
	use_rate = 5.0
	rig.idle_time = 0.0
	if now: _use_off()

func blend_use(dt: float) -> void:
	if not use_on: return
	use_w = move_toward(use_w, 0.0, dt * use_rate)
	if use_w <= 0.0: _use_off()

func _use_off() -> void:
	use_on = false
	use_w = 0.0
	set_barefoot(false)
	for k in rigs:
		if rigs[k].has("lap"):
			for mi in rigs[k].lap:
				for n in ["lap.L", "lap.R"]: mi.set_blend_shape_value(mi.find_blend_shape_by_name(n), 0.0)

# 넓적다리를 든 만큼 튜닉의 뒷자락을 의자 위에 깔린 모양으로 바꾼다
func _lap() -> void:
	if not rig.has("lap") or rig.lap.is_empty(): return
	var sk: Skeleton3D = rig.sk
	var down := func(i: int) -> Vector3: return ((sk.get_bone_global_pose(i).basis * sk.get_bone_global_rest(i).basis.inverse()) * Vector3.DOWN).normalized()
	var h: Vector3 = down.call(rig.flex.hips)
	for s in ["L", "R"]:
		var a: float = rad_to_deg(h.angle_to(down.call(rig.flex[s])))
		var v := smoothstep(LAP[0], LAP[1], a) * use_w
		for mi in rig.lap: mi.set_blend_shape_value(mi.find_blend_shape_by_name("lap." + s), v)

# 신을 벗어 그 자리에 두거나, 다시 신는다
func set_barefoot(on: bool, force := false) -> void:
	if on == barefoot and not force: return
	barefoot = on
	if not on and left_shoes != null:
		left_shoes.queue_free()
		left_shoes = null
	if rig.is_empty() or not rig.has("shoes") or rig.shoes.is_empty(): return
	if on and left_shoes == null:
		# 뼈대를 지금 자세로 멈춘 채 하나 더 만들고, 신을 그 뼈대에 붙인다
		var sk: Skeleton3D = rig.sk
		left_shoes = Skeleton3D.new()
		for i in sk.get_bone_count(): left_shoes.add_bone(sk.get_bone_name(i))
		for i in sk.get_bone_count():
			left_shoes.set_bone_parent(i, sk.get_bone_parent(i))
			left_shoes.set_bone_rest(i, sk.get_bone_rest(i))
			left_shoes.set_bone_pose(i, sk.get_bone_pose(i))
		get_parent().add_child(left_shoes)
		left_shoes.global_transform = sk.global_transform
		for mi in rig.shoes:
			var c: MeshInstance3D = mi.duplicate()
			c.visible = true
			left_shoes.add_child(c)
			c.skeleton = NodePath("..")
	for mi in rig.shoes: mi.visible = not on
	rig.feet.visible = on

# 돌아서며 제자리를 맞춘다: 몸을 정해 준 자리와 방향에 두고, steps만큼 걷는 동작을 섞는다
func glide(at: Vector3, y: float, steps: float, dt: float) -> void:
	yaw = wrapf(y, -PI, PI)
	target_yaw = yaw
	rotation.y = yaw
	position.x = at.x
	position.z = at.z
	moving = ""
	state = "idle"
	lock = null
	var k := 1.0 - exp(-dt / 0.12)
	for n in ["idle", "walk", "run"]:
		w[n] += ((steps if n == "walk" else (1.0 - steps if n == "idle" else 0.0)) - w[n]) * k
	phase = fmod(phase + dt * RATE.walk / rig.dur.walk, 1.0)
	speed += (0.0 - speed) * (1.0 - exp(-dt / 0.25))
	pace = 0.0
	_apply_pose(dt)
	_update_indoors()

# 땅을 디딘 점: 발목(발꿈치 쪽)이나 발가락 뼈가 걷기와 뛰기에서의 가장 낮은 높이 가까이에 있으면 디딘 것으로 본다.
# 지난 프레임에 고정한 점이 아직 디뎌 있으면 그 점을 계속 쓴다.
func _planted_point(only: String):
	if only != "":
		var side := only.substr(0, 1)
		var part := only.substr(1)
		return {"key": only, "world": bone_world(("foot." if part == "heel" else "toe.") + side)}
	var cands := []
	for side in ["L", "R"]:
		var heel := bone_world("foot." + side)
		var toe := bone_world("toe." + side)
		var lh: float = rig.low[side] + position.y # 집 안에서는 흙바닥 위를 디딘다
		var lt: float = rig.low["toe" + side] + position.y
		if heel.y < lh + HEEL_TOL: cands.append({"key": side + "heel", "world": heel, "h": heel.y - lh})
		elif toe.y < lt + TOE_TOL: cands.append({"key": side + "toe", "world": toe, "h": toe.y - lt})
	if cands.is_empty(): return null
	if lock != null:
		for c in cands:
			if c.key == lock.key: return c
	cands.sort_custom(func(a, b): return a.h < b.h)
	return cands[0]

func place(x: float, z: float, y: float) -> void:
	if use_on: stop_use(true)
	position = Vector3(x, 0, z)
	yaw = y
	target_yaw = y
	rotation.y = y
	lock = null
	dev = Vector2.ZERO
	safe_t = 0.0
	if world: _update_indoors()

# 집 안에 들어오면 바닥의 높이에 서고, 실내의 빛을 받는다. 바깥에서는 화덕의 빛이 벽을 뚫고 닿지 않게 끈다.
func _update_indoors() -> void:
	# 그래도 범위 밖으로 나갔다면 마지막으로 안에 있던 자리로 돌려놓는다: 어떤 경우에도 갇히지 않게 하는 안전장치다
	safe_t -= 1.0
	if safe_t <= 0.0:
		safe_t = 15.0
		if world.can_be(Vector2(position.x, position.z)): safe_pos = position
		elif world.can_be(Vector2(safe_pos.x, safe_pos.z)) and safe_pos != Vector3.ZERO:
			position = safe_pos
			lock = null
	position.y = world.floor_y(position.x, position.z)
	wade = world.wade_depth(position)
	var now: bool = world.indoors(position.x, position.z)
	if now == inside: return
	inside = now
	_apply_layers()

func _apply_layers() -> void:
	var mask := 1 | (2 if inside else 0) # 2: world.INTERIOR_LAYER
	for k in rigs:
		for m in rigs[k].root.find_children("*", "MeshInstance3D", true, false):
			if not m.has_meta("mirror"): (m as MeshInstance3D).layers = mask

# 물에 비치는 몸 (#60): 가벼운 판의 메시를 반사 카메라만 보는 층에 하나 더 둔다. 배에 탄 동안에만 그린다
func mirror(on: bool) -> void:
	var sk: Skeleton3D = rig.sk
	var made := false
	for m in sk.get_children():
		if m.has_meta("mirror"):
			(m as MeshInstance3D).visible = on
			made = true
	if made or not on: return
	var from := sk.get_children().filter(func(m): return m is MeshInstance3D)
	var light := from.filter(func(m): return m.cast_shadow == GeometryInstance3D.SHADOW_CASTING_SETTING_SHADOWS_ONLY)
	for m in (from if light.is_empty() else light):
		var c: MeshInstance3D = m.duplicate()
		c.set_meta("mirror", true)
		sk.add_child(c)
		c.skeleton = NodePath("..")
		c.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		c.layers = 1 << 19 if world == null else world.REFLECT_LAYER

func feet() -> Dictionary:
	var out := {}
	for n in ["foot.L", "foot.R", "toe.L", "toe.R"]:
		var p := bone_world(n)
		out[n] = [p.x, p.y - position.y, p.z] # 높이는 디딘 바닥에서 잰다
	return out
