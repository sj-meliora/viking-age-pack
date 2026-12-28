class_name Crew
extends Node3D
# 레이드 배의 노 젓는 사람들 (#64, Claude가 정한 결정). 스물여섯 사람이 한꺼번에 저으므로 사람마다 뼈대를 셈하지 않는다.
# - 낚싯배의 노 젓는 자세(rowing.gd)를 노 하나에 맞춰 잡고, 가벼운 모델의 꼭짓점이 간 자리를 그림에 구워 둔다(testrun.gd의 --test=bakecrew).
#   셰이더(crew.gdshader)가 사람마다 제 때를 읽는다. 오른쪽 뱃전의 사람을 구웠고, 왼쪽은 거울에 비춘 것이다.
# - 노의 날은 저마다 제 자리의 물결을 따라 오르내린다. 노를 낮게 든 벌과 높게 든 벌을 함께 구워서, 그 사이를 이으면 손이 노에서 떨어지지 않는다.
# - 돛으로 갈 때에는 노를 거두고 앉아서 쉰다.

const POSE := "res://data/crew.bin"
const INFO := "res://data/crew.json"
const COLOR := "res://assets/raid/rower-color.png"

const MID := 8.0     # 노가 배와 직각에서 이물 쪽으로 돌아간 가운데 각 (도)
const SWEEP := 22.0  # 가운데에서 앞뒤로 도는 각 (도)
const BLADE := 4.05  # 노 구멍에서 날의 가운데까지 (m)
const DEEP := -0.12  # 당길 때 날의 가운데의 높이 (물에서 m)
const CLEAR := 0.34  # 되돌릴 때 날의 높이
const LOCK := Vector3(0.721, 0.111, -0.49) # 앉은 자리에서 잰 노 구멍 (오른쪽 뱃전)
const LOCK_Y := 0.571 # 물에서 노 구멍까지
const HANDS := Vector2(0.60, 0.91) # 노 구멍에서 두 손까지 (m): 바깥 손, 안쪽 손
const HOLD := 0.755  # 두 손의 가운데까지
const DUCK := Vector2(0.17, 0.10) # 두 벌을 구운 노의 각 (rad): 잔잔한 물에서 날을 이만큼 내리고 올린다. 배가 좁은 이물에서는 손을 더 든다
const TOP := -0.035  # 날을 가장 높이 든 각. 이보다 들면 손이 허벅지에 묻힌다
const FEATHER := 60.0
const PERIOD := Vector2(2.9, 2.0) # 한 번 젓는 시간 (초): 살살, 힘껏

var info := {}
var men: Array[MultiMeshInstance3D] = [] # 오른쪽, 왼쪽
var oars: MultiMeshInstance3D
var list := [] # [뱃전(1이면 오른쪽), 앉은 자리, 배에 뚫린 노 구멍, 저마다 다른 수, 늦은 정도, 일하는 몫, 노의 각의 차이, 잠겼는가, 날의 자리(배에서)]
var phase := 0.70
var work := 0.0  # 노를 젓는 몫 (0이면 쉰다)
var pull := 0.0  # 노를 당기는 힘 (0~1)
var push := 0.0  # 배를 미는 힘. 스물여섯 노가 조금씩 어긋나고 배가 무거워서 박자를 거의 타지 않는다. boat_ride.gd가 읽는다
var wake: Wake
var sea
var voice: BoatSounds
var beat := 0    # 몇 번째 젓는가: 소리를 내는 노를 번마다 바꾼다

# 잔잔한 물에서 노를 눕힌 각 (rad): 물 밖에서는 날을 든다
static func level(p: float) -> float:
	return asin((lerpf(CLEAR, DEEP, Rowing.dip(p)) - LOCK_Y) / BLADE)

# 구운 두 벌의 각: [낮게, 높게]
static func span(p: float) -> Vector2:
	var e := level(p)
	return Vector2(e - DUCK.x, minf(e + DUCK.y, TOP))

static func sweep(p: float) -> float:
	return deg_to_rad(MID + SWEEP * Rowing.swing(p))

# 노의 자리: 배의 좌표. sd는 뱃전, e는 눕힌 각
static func oar(sd: float, lock: Vector3, p: float, e: float) -> Transform3D:
	var th := sweep(p)
	var x := Vector3(sd * cos(th) * cos(e), sin(e), sin(th) * cos(e))
	var z := x.cross(Vector3.UP).normalized() * sd
	var b := Basis(x, z.cross(x), z)
	return Transform3D(b * Basis(Vector3.RIGHT, deg_to_rad(FEATHER * (1.0 - Rowing.dip(p)) - 4.0) * sd), lock)

# 두 손이 쥔 자리 [오른손, 왼손]. 저마다 [자리, 새끼손가락 쪽]
static func hands(o: Transform3D) -> Array:
	var x := o.basis.x.normalized()
	return [[o.origin - x * HANDS.x, x], [o.origin - x * HANDS.y, -x]]

func setup(world: World, ship: Dictionary, oar_mesh: Mesh, wood: Material) -> void:
	info = JSON.parse_string(FileAccess.get_file_as_string(INFO))
	var raw := FileAccess.get_file_as_bytes(POSE)
	var n := int(info.verts)
	var m := int(info.index)
	var w := int(info.size[0])
	var h := int(info.size[1])
	var at := [0, n * 8, n * 12, n * 12 + m * 4, n * 12 + m * 4 + w * h * 8]
	var uv := raw.slice(at[0], at[1]).to_float32_array()
	var col := raw.slice(at[1], at[2])
	var ix := raw.slice(at[2], at[3]).to_int32_array()
	var pose := ImageTexture.create_from_image(Image.create_from_data(w, h, false, Image.FORMAT_RGBAH, raw.slice(at[3], at[4])))
	var norm := ImageTexture.create_from_image(Image.create_from_data(w, h, false, Image.FORMAT_RGBA8, raw.slice(at[4], at[4] + w * h * 4)))
	var vs := PackedVector3Array()
	var ns := PackedVector3Array()
	var uvs := PackedVector2Array()
	var uv2 := PackedVector2Array()
	var cs := PackedColorArray()
	for i in n:
		vs.append(Vector3.ZERO)
		ns.append(Vector3.UP)
		uvs.append(Vector2(uv[i * 2], uv[i * 2 + 1]))
		uv2.append(Vector2((i + 1.5) / w, 0.0))
		cs.append(Color8(col[i * 4], col[i * 4 + 1], col[i * 4 + 2], col[i * 4 + 3]))
	list.clear()
	var rng := RandomNumberGenerator.new()
	rng.seed = 845
	for i in ship.seats.size():
		for sd in [1.0, -1.0]:
			var s := Vector3(float(ship.seats[i][0]) * sd, ship.seats[i][1], ship.seats[i][2])
			var l := Vector3(float(ship.locks[i + 1][0]) * sd, ship.locks[i + 1][1], ship.locks[i + 1][2]) # 첫 구멍에는 앉을 자리가 없다
			list.append([sd, s, l, rng.randf(), rng.randf_range(-0.012, 0.012), 0.0, 0.0, false, Vector3.ZERO])
	for sd in [1.0, -1.0]:
		var tri := ix.duplicate()
		if sd < 0.0: # 거울에 비추면 면이 뒤집힌다
			for i in range(0, m, 3):
				var t := tri[i]
				tri[i] = tri[i + 1]
				tri[i + 1] = t
		var arr := []
		arr.resize(Mesh.ARRAY_MAX)
		arr[Mesh.ARRAY_VERTEX] = vs
		arr[Mesh.ARRAY_NORMAL] = ns
		arr[Mesh.ARRAY_TEX_UV] = uvs
		arr[Mesh.ARRAY_TEX_UV2] = uv2
		arr[Mesh.ARRAY_COLOR] = cs
		arr[Mesh.ARRAY_INDEX] = tri
		var am := ArrayMesh.new()
		am.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
		var mat: ShaderMaterial = world._shader_mat("res://shaders/crew.gdshader")
		mat.set_shader_parameter("pose", pose)
		mat.set_shader_parameter("norm", norm)
		mat.set_shader_parameter("color_tex", load(COLOR))
		mat.set_shader_parameter("side", sd)
		mat.set_shader_parameter("rows", Vector3(info.frames, info.rest, h))
		var some := list.filter(func(q): return q[0] == sd)
		var mi := _many(am, some.size(), mat, true)
		for i in some.size(): mi.multimesh.set_instance_transform(i, Transform3D(Basis(), some[i][1]))
		men.append(mi)
	oars = _many(oar_mesh, list.size(), wood, false)
	oars.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF # 노는 그림자 지도의 화소보다 가늘어서, 드리우면 노마다 검은 점선이 생긴다
	step(0.0, Transform3D(), 0.0)

func _many(mesh: Mesh, n: int, mat: Material, custom: bool) -> MultiMeshInstance3D:
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_custom_data = custom
	mm.mesh = mesh
	mm.instance_count = n
	var mi := MultiMeshInstance3D.new()
	mi.multimesh = mm
	mi.material_override = mat
	mi.custom_aabb = AABB(Vector3(-7.5, -1.5, -8.5), Vector3(15.0, 4.0, 17.0))
	add_child(mi)
	return mi

# 스물여섯 노의 소리를 다 내면 한 덩어리의 소음이 된다. 번마다 다른 노 다섯만 소리를 내고, 노마다 조금씩 늦은 때가 달라서 여럿이 젓는 소리로 들린다
func _splash(i: int, blade: Vector3, hole: Vector3, deep: bool, want: float) -> void:
	if deep and (i + beat) % 5 == 0: voice.play("oar_stroke", blade, BoatSounds.STROKE_DB - 4.0 + 4.0 * want, 0.86)
	elif deep and (i * 7 + beat) % 13 == 1: voice.play("oar_creak", hole, BoatSounds.CREAK_DB, 0.88)
	elif not deep and (i + beat) % 9 == 0: voice.play("oar_drip", blade, BoatSounds.DRIP_DB, 1.0)

# 거두어 둔 노: 두 줄로 앉은 사람들의 사이에 나란히 눕힌다
static func _stowed(i: int, sd: float) -> Transform3D:
	var k := i / 2
	var x := sd * (0.34 + 0.085 * (k % 5))
	return Transform3D(Basis(Vector3.UP, -PI * 0.5 + 0.012 * sd * (k % 3)), Vector3(x, 0.17 + 0.07 * (k / 5), -2.4 + 0.33 * (k % 4) + 0.9 * (k / 5)))

# tf는 흔들린 배의 자리, want는 저으려는 세기 (0~1)
func step(dt: float, tf: Transform3D, want: float) -> void:
	work = move_toward(work, 1.0 if want > 0.05 else 0.0, dt / 1.2)
	var go := work > 0.9
	var was := phase
	phase = fposmod(phase + (dt / lerpf(PERIOD.x, PERIOD.y, want) if go else 0.0), 1.0)
	if phase < was: beat += 1
	pull = sin(PI * phase / Rowing.PULL) * want if phase < Rowing.PULL and go else 0.0
	push = lerpf(Rowing.PULL * 2.0 / PI * want, pull, 0.30) if go else 0.0
	var inv := tf.affine_inverse()
	var n := [0, 0]
	for i in list.size():
		var q: Array = list[i]
		var sd: float = q[0]
		var hole: Vector3 = q[2]
		var p := fposmod(phase + float(q[4]), 1.0)
		var k := Rowing.dip(p)
		var pin: Vector3 = q[1] + LOCK * Vector3(sd, 1, 1) # 구운 자세의 노 구멍. 이물 쪽에서는 배가 좁아 실제 구멍보다 안쪽이다
		var e := level(p)
		q[5] = smoothstep(0.0, 1.0, clampf(work * 1.5 - float(q[3]) * 0.5, 0.0, 1.0)) # 사람마다 조금씩 늦게 노를 잡는다
		var hand := pin - oar(sd, pin, p, e).basis.x * HOLD
		var reach := hole.distance_to(hand) # 손에서 구멍까지
		var out := BLADE - (reach - HOLD)
		var tip := hole + (hole - hand).normalized() * out
		var y := lerpf(CLEAR, DEEP, k)
		if sea != null and q[5] > 0.0:
			var w := tf * tip
			var water := (inv * Vector3(w.x, sea.height(Vector2(w.x, w.z)), w.z)).y # 배에서 잰 물의 높이
			y = lerpf(maxf(CLEAR, water + 0.16), water + DEEP, k) # 되돌릴 때에는 물결을 비켜 든다
		# 손에서 구멍을 지나 날이 그 높이에 닿게 하는 손의 높이를, 구운 자세의 각으로 바꾼다
		var high := hole.y - (y - hole.y) / out * reach
		var lim := span(p)
		var duck := clampf(asin(clampf((pin.y - high) / HOLD, -0.9, 0.9)), lim.x, lim.y) - e
		q[6] = lerpf(q[6], duck, 1.0 - exp(-dt / 0.10)) if dt > 0.0 else duck
		hand = pin - oar(sd, pin, p, e + q[6]).basis.x * HOLD
		var x := (hole - hand).normalized()
		var z := x.cross(Vector3.UP).normalized() * sd
		var o := Transform3D(Basis(x, z.cross(x), z) * Basis(Vector3.RIGHT, deg_to_rad(FEATHER * (1.0 - k) - 4.0) * sd), hand + x * HOLD)
		q[8] = hole + x * out
		var deep := k > 0.5
		if voice != null and q[7] != deep and q[5] > 0.95: _splash(i, tf * (q[8] as Vector3), tf * hole, deep, want)
		if wake != null and q[7] and not deep and q[5] > 0.95:
			tip = tf * (q[8] as Vector3)
			wake.puddle(Vector2(tip.x, tip.z), 0.20 + 0.18 * want, 0.80) # 여러 노의 자국이 겹치므로 하나하나는 약하게 남긴다
		q[7] = deep
		var side := 0 if sd > 0.0 else 1
		men[side].multimesh.set_instance_custom_data(n[side], Color(p, clampf((e + float(q[6]) - lim.x) / (lim.y - lim.x), 0.0, 1.0), q[5], q[3]))
		n[side] += 1
		oars.multimesh.set_instance_transform(i, _stowed(i, sd).interpolate_with(o, q[5]) if q[5] < 1.0 else o)
