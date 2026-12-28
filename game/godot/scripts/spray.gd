class_name Spray
extends Node3D
# 뱃머리의 물보라 (#78, Claude가 정한 결정)
# - 배가 빠르고, 이물이 물에 내리꽂힐 때에만 튄다. 고르게 계속 튀면 분수처럼 보인다.
# - 조각은 물선의 양옆에서 바깥 위로 튀었다가 떨어진다. 물에 닿으면 사라진다.
# - 모두 MultiMesh 하나로 그린다(그리기 1번). 한 조각도 없으면 그리지 않는다.
# - 큰 파도에 이물이 내리꽂히면 물의 막이 부채처럼 솟는다(sheet). 흩어진 조각만으로는 덩어리로 보이지 않는다.
# - 물보라의 크기는 배가 막 타고 넘은 너울의 높이(swell)에 비례한다 (사용자의 요청: 큰 너울일수록 큰 물보라). 들이받은 세기는 그 안에서만 바꾼다.
#   막은 삼각형 1,728개짜리 메시 하나이고, 점들의 포물선은 bowsheet.gdshader가 셈한다.
# - 배의 크기는 setup의 값으로 받는다. 레이드 배에는 값만 바꿔 쓴다.

const MAX := 420 # 여느 날에는 130개까지만 쓴다
const CALM := 130
const G := 9.8
var bang := Vector2(0.9, 2.4) # 이만큼 빠르게 잠겨 들 때 큰 물보라가 튀기 시작하고, 가장 크게 튄다 (m/s)

var burst := 1.0  # 들이받을 때의 물보라의 크기. 레이드 배는 더 크다

var mm := MultiMesh.new()
var inst := MultiMeshInstance3D.new()
var bits := [] # [자리, 빠르기, 나이, 수명, 크기, 저마다 다른 수, 세기, 어느 쪽]
var stem := 2.55  # 가운데에서 물선의 이물까지 (m)
var beam := 0.62  # 물선의 반폭
var rail := Vector2(0.80, 3.1) # 뱃전의 반폭과 반길이
var gun := 0.0
var slam := 0.0  # 이물이 내리꽂히는 세기 x 너울의 크기 (0~1)
var hit := 0.0   # 이물이 내리꽂히는 세기 (0~1)
var swell := 0.0 # 배가 막 타고 넘은 너울의 높이: 4초 동안의 마루와 골의 차이 (m)
var reach := 0.36 # 막이 솟는 높이가 너울의 몇 배인가. 작은 배는 물을 적게 밀어낸다
const SWELL := Vector2(0.8, 8.0) # 이 높이에서 물보라가 일기 시작하고, 가장 커진다 (m). 겨울의 너울은 7~8 m, 가을은 2 m다
const LEAST := 1.3 # 이보다 낮은 너울에서는 막이 솟지 않는다 (m)
var _past := []  # [지난 시간, 배가 선 물의 높이]
var _clock := 0.0
var dive := 0.0  # 이물이 잠겨 드는 빠르기 (m/s)
var slams := 0   # 내리꽂힌 횟수
var _rest := 0.0
static var MIST := 34.0 # 들이받을 때 1초에 피어오르는 물안개의 수. 물보라보다 크고 옅고, 바람에 실려 천천히 흩어진다 (사용자의 요청: 포말을 더 강조)
var _fog_debt := 0.0
var _lean := 0.0  # 들이받을 때마다 다른 좌우의 치우침. 고르면 두 날개처럼 보인다
var _gap := 0.0
var _debt := 0.0
var _fresh := true
var rng := RandomNumberGenerator.new()
var made := 0
const PLUME := 26  # 한 번 들이받을 때 막과 함께 솟는 물안개의 수
const SHEET := 2.4 # 막 하나의 수명 (초)
var sheet := MeshInstance3D.new()
var _sheet_age := 9.0
var _sheet_power := 0.0
var _sheet_vel := Vector3.ZERO
var _sheet_lean := 0.0

func setup(world: World) -> void:
	rng.seed = 79
	var q := QuadMesh.new()
	q.size = Vector2(2, 2)
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_custom_data = true
	mm.mesh = q
	mm.instance_count = MAX
	mm.visible_instance_count = 0
	inst.multimesh = mm
	inst.material_override = world._shader_mat("res://shaders/spray.gdshader")
	inst.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	inst.custom_aabb = AABB(Vector3(-18, -6, -18), Vector3(36, 18, 36))
	inst.visible = false
	add_child(inst)
	sheet.mesh = _fan()
	sheet.material_override = world._shader_mat("res://shaders/bowsheet.gdshader")
	sheet.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	sheet.custom_aabb = AABB(Vector3(-22, -6, -22), Vector3(44, 24, 44))
	sheet.visible = false
	add_child(sheet)

# 양옆에 두 겹씩, 이물에서 뒤로 24칸, 솟은 차례로 9칸. 자리는 셰이더가 정하고, 여기에서는 표만 붙인다
func _fan() -> ArrayMesh:
	const U := 24
	const V := 9
	var uv := PackedVector2Array()
	var uv2 := PackedVector2Array()
	var at := PackedVector3Array()
	var tri := PackedInt32Array()
	for layer in 2:
		for side in [-1.0, 1.0]:
			var base := at.size()
			for j in V + 1:
				for i in U + 1:
					at.append(Vector3.ZERO)
					uv.append(Vector2(float(i) / U, float(j) / V))
					uv2.append(Vector2(side, layer))
			for j in V:
				for i in U:
					var k := base + j * (U + 1) + i
					tri.append_array([k, k + 1, k + U + 1, k + 1, k + U + 2, k + U + 1])
	var a := []
	a.resize(Mesh.ARRAY_MAX)
	a[Mesh.ARRAY_VERTEX] = at
	a[Mesh.ARRAY_TEX_UV] = uv
	a[Mesh.ARRAY_TEX_UV2] = uv2
	a[Mesh.ARRAY_INDEX] = tri
	var m := ArrayMesh.new()
	m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, a)
	return m

# 물의 막을 이물의 자리에서 솟게 하고, 그 뒤로는 배보다 조금 느리게 앞으로 흘린다
func _gush(dt: float, sea: Sea, tf: Transform3D, vel: Vector2, fire: bool, air: Vector3) -> void:
	var mat: ShaderMaterial = sheet.material_override
	if fire:
		_sheet_age = 0.0
		_sheet_power = 0.0
		_sheet_lean = _lean
		_sheet_vel = Vector3(vel.x, 0, vel.y) * 0.72
		var ahead := Vector3(tf.basis.z.x, 0, tf.basis.z.z).normalized()
		sheet.transform = Transform3D(Basis(Vector3.UP.cross(ahead), Vector3.UP, ahead), tf.origin)
		var push: Vector3 = sheet.basis.inverse() * air * 0.45
		mat.set_shader_parameter("seed", rng.randf())
		mat.set_shader_parameter("lean", _lean * 0.45)
		mat.set_shader_parameter("speed", gush())
		mat.set_shader_parameter("hull", Vector2(stem, beam))
		mat.set_shader_parameter("rail", rail)
		mat.set_shader_parameter("drift", push.limit_length(5.0))
		mat.set_shader_parameter("slip", vel.length() * 0.28)
		# 막의 뿌리에서 피어오르는 큰 물안개. 막이 찢어진 뒤에도 남아서 덩어리로 보이게 한다
		var top := gush()
		for i in int(PLUME * smoke()): # 막에 붙어서 솟게 한다. 옆으로 멀리 던지면 연기 덩이가 따로 뜬 것처럼 보인다
			if bits.size() >= MAX: break
			var sd := -1.0 if rng.randf() < 0.5 - _lean else 1.0
			var u := rng.randf()
			var at := tf * Vector3(sd * beam * (0.5 + 0.9 * u), 0.0, stem * (1.02 - 0.50 * u))
			at.y = sea.height(Vector2(at.x, at.z)) + 0.2 * burst
			var up := top * rng.randf_range(0.28, 0.72) * (1.0 - 0.45 * u)
			var go := Vector3.UP * up + tf.basis.x * sd * top * rng.randf_range(0.04, 0.24) * (0.4 + 0.8 * u) + _sheet_vel
			bits.append([at, go, -rng.randf() * 0.12, rng.randf_range(1.3, 2.3), top * rng.randf_range(0.085, 0.15), rng.randf(), rng.randf_range(0.50, 0.80), sd, true])
	else: _sheet_age += dt
	if _sheet_age >= SHEET:
		sheet.visible = false
		return
	if _sheet_age < 0.30: _sheet_power = maxf(_sheet_power, hit)
	sheet.visible = true
	sheet.position += _sheet_vel * dt * (0.0 if fire else 1.0)
	var tip := sheet.position + sheet.basis.z * stem * 0.7
	var y := sea.height(Vector2(tip.x, tip.z)) - 0.10
	sheet.position.y = y if fire else lerpf(sheet.position.y, y, 1.0 - exp(-dt * 8.0))
	mat.set_shader_parameter("age", _sheet_age)
	mat.set_shader_parameter("power", _sheet_power)

# 너울의 크기 (0~1)
func heft() -> float: return clampf((swell - SWELL.x) / (SWELL.y - SWELL.x), 0.0, 1.0)

# 물안개의 양 (0~1): 큰 너울에서만 피어오른다. 작은 너울에서는 물보다 안개가 커서 김이 나는 것처럼 보인다
func smoke() -> float: return smoothstep(0.25, 0.75, heft())

# 막 타고 넘은 너울의 높이. 들이받는 때에는 앞의 마루와 지금의 골이 4초 안에 들어 있다 (물결 하나를 넘는 시간은 3~4초)
func _heave(dt: float, h: float) -> float:
	_clock += dt
	_past.append(Vector2(_clock, h))
	while _past[0].x < _clock - 4.0: _past.pop_front()
	var a := h
	var b := h
	for q in _past:
		a = minf(a, q.y)
		b = maxf(b, q.y)
	return b - a

# 너울에 맞는 가장 빠른 물의 빠르기 (m/s): 그 높이까지 솟을 만큼. 1.1은 공기에 느려지는 몫이다
func gush() -> float: return 1.1 * sqrt(2.0 * G * reach * swell)

func clear() -> void:
	_past.clear()
	_sheet_age = 9.0
	sheet.visible = false
	bits.clear()
	_fresh = true
	_debt = 0.0
	inst.visible = false

# tf 배의 자리, vel 배의 빠르기(물 위), v 앞으로 가는 빠르기 (과장하기 전)
func step(dt: float, sea: Sea, tf: Transform3D, vel: Vector2, v: float, eye: Vector3) -> void:
	var tip := tf * Vector3(0, -0.05, stem)
	var gap := sea.height(Vector2(tip.x, tip.z)) - tip.y # 이물이 물에 잠긴 깊이
	dive = 0.0 if _fresh else maxf((gap - _gap) / dt, 0.0) # 잠겨 드는 빠르기 (m/s)
	_gap = gap
	_fresh = false
	gun = smoothstep(1.5, 3.8, v + 1.6 * sea.wx.rough) * smoothstep(0.10, 0.60, dive) * smoothstep(-0.05, 0.12, gap)
	swell = _heave(dt, sea.height(Vector2(tf.origin.x, tf.origin.z)))
	hit = smoothstep(bang.x, bang.y, dive) * smoothstep(-0.05, 0.12, gap)
	slam = hit * heft()
	_rest -= dt
	var fire := hit > 0.35 and swell > LEAST and _rest <= 0.0
	if fire: # 뱃머리가 물결을 들이받았다: 소리를 내고 양옆에 흰 거품을 남긴다
		_rest = 1.2
		_lean = rng.randf_range(-0.30, 0.30)
		slams += 1
		var ride: BoatRide = sea.main.ride
		if sea.main.sound != null and sea.main.sound.boat != null: sea.main.sound.boat.slam(tip, slam)
		for i in 6: # 이물에서 뱃전을 따라 뒤로, 양옆에 흰 거품을 넓게 남긴다
			var sd := -1.0 if i % 2 == 0 else 1.0
			var far := float(i / 2)
			var g := tf * Vector3(sd * beam * (1.3 + 0.9 * far + rng.randf_range(-0.2, 0.3)), 0.0, stem * (1.0 - 0.34 * far + rng.randf_range(-0.14, 0.14)))
			ride.wake.puddle(Vector2(g.x, g.z), lerpf(0.35, 1.0, heft()), (1.5 + beam * 1.3) * lerpf(0.55, 1.0, heft()) * rng.randf_range(0.8, 1.15))
	_debt += (gun * 170.0 + slam * 620.0) * dt
	while _debt >= 1.0:
		_debt -= 1.0
		if bits.size() >= int(lerpf(CALM, MAX, heft())): continue
		var sd := -1.0 if rng.randf() < 0.5 - _lean * slam else 1.0
		var z := stem + 0.10 - rng.randf() * rng.randf() * (1.0 + slam * stem * 0.60)
		# 물선의 바깥: 뱃전은 위로 갈수록 벌어지므로 그만큼 더 비켜야 배 안으로 튀지 않는다
		var wide := beam * pow(maxf(1.0 - pow(clampf(z / stem, 0.0, 1.0), 2.05), 0.0), 1.0)
		var at := tf * Vector3(sd * (wide + 0.12), 0.0, z)
		at.y = sea.height(Vector2(at.x, at.z)) + 0.02
		var low := rng.randf() # 들이받은 물은 낮고 넓은 막으로도, 높은 기둥으로도 튄다
		var out := tf.basis * Vector3(sd * lerpf(1.0, lerpf(1.90, 0.75, low), slam), 0, lerpf(0.25, rng.randf_range(-0.10, 0.80), slam))
		var k := rng.randf_range(0.55, 1.0) * (0.55 + 0.45 * gun) * (1.0 + maxf(gush() * 0.17 - 1.0, 0.0) * slam) * (1.0 + sd * _lean * slam)
		var fling := Vector3(out.x, 0, out.z) * k * rng.randf_range(1.0, 2.2) + Vector3.UP * k * rng.randf_range(1.8, 3.8) * lerpf(1.0, lerpf(0.45, 1.35, low), slam)
		bits.append([at, fling + Vector3(vel.x, 0, vel.y) * 0.72, 0.0, rng.randf_range(0.45, 0.85) * (1.0 + 0.9 * burst * slam), rng.randf_range(0.10, 0.26) * (0.40 + 0.60 * gun) * (1.0 + 1.9 * burst * slam), rng.randf(), minf(k * (1.0 + 0.4 * slam), 1.25), sd]) # 약하게 튀면 작다. 크면 외따로 뜬 홀씨처럼 보인다
		made += 1
	_fog_debt += slam * smoke() * MIST * dt
	while _fog_debt >= 1.0:
		_fog_debt -= 1.0
		if bits.size() >= MAX: continue
		var sd := -1.0 if rng.randf() < 0.5 - _lean else 1.0
		var at := tf * Vector3(sd * beam * rng.randf_range(0.8, 1.9), 0.0, stem * rng.randf_range(0.55, 1.05))
		at.y = sea.height(Vector2(at.x, at.z)) + 0.3 * burst
		var up := (Vector3.UP * rng.randf_range(0.15, 0.38) + tf.basis.x * sd * rng.randf_range(0.03, 0.14)) * gush()
		bits.append([at, up + Vector3(vel.x, 0, vel.y) * 0.5, 0.0, rng.randf_range(1.1, 2.0), rng.randf_range(0.55, 1.05) * burst, rng.randf(), rng.randf_range(0.45, 0.80) * slam, sd, true])
	var air := Sea.WIND.normalized() * Sailing.AIR * sea.breeze * 0.55
	_gush(dt, sea, tf, vel, fire, Vector3(air.x, 0, air.y))
	var n := 0
	var keep := []
	var inv := tf.affine_inverse()
	for b in bits:
		b[2] += dt
		var mist: bool = b.size() > 8
		if mist: # 물안개는 거의 떨어지지 않고 곧 바람의 빠르기가 된다
			b[1] = (b[1] as Vector3).lerp(Vector3(air.x, -0.25, air.y), 1.0 - exp(-dt * 1.7))
		else:
			b[1].y -= G * dt
			b[1] *= exp(-dt * 0.9)
		b[0] += b[1] * dt
		# 뱃전 안으로 들지 않게 바깥으로 민다. 안에 든 조각은 배의 바닥에서 물이 솟는 것으로 보인다
		var q: Vector3 = inv * (b[0] as Vector3)
		var lim: float = rail.x * pow(maxf(1.0 - pow(absf(q.z) / rail.y, 2.3), 0.0), 0.8) + b[4] * 0.9
		if absf(q.x) < lim and absf(q.z) < rail.y: b[0] = tf * Vector3(lim * (1.0 if b[7] > 0.0 else -1.0), q.y, q.z)
		if b[2] >= b[3] or b[0].y < sea.height(Vector2(b[0].x, b[0].z)) - (0.8 if mist else 0.06): continue
		keep.append(b)
		var age: float = maxf(b[2], 0.0) / b[3]
		var go: Vector3 = b[1] - Vector3(vel.x, 0, vel.y) * 0.6
		var y := go.normalized()
		var x := y.cross((eye - b[0]).normalized())
		x = x.normalized() if x.length() > 0.05 else Vector3.RIGHT
		var s: float = b[4] * (0.7 + 1.3 * sqrt(age))
		mm.set_instance_transform(n, Transform3D(Basis(x * s, y * s * (1.25 if mist else 1.15 + 0.22 * go.length()), x.cross(y) * s), b[0] - tf.origin))
		mm.set_instance_custom_data(n, Color(age, b[5], b[6], 1.0 if mist else 0.0))
		n += 1
	bits = keep
	mm.visible_instance_count = n
	inst.visible = n > 0
	inst.position = tf.origin
