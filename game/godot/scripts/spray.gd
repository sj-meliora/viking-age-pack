class_name Spray
extends Node3D
# 뱃머리의 물보라 (#78, Claude가 정한 결정)
# - 배가 빠르고, 이물이 물에 내리꽂힐 때에만 튄다. 고르게 계속 튀면 분수처럼 보인다.
# - 조각은 물선의 양옆에서 바깥 위로 튀었다가 떨어진다. 물에 닿으면 사라진다.
# - 모두 MultiMesh 하나로 그린다(그리기 1번). 한 조각도 없으면 그리지 않는다.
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
var slam := 0.0  # 큰 파도에 이물이 내리꽂히는 세기 (0~1)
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

func clear() -> void:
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
	slam = sea.wx.wild * smoothstep(bang.x, bang.y, dive) * smoothstep(-0.05, 0.12, gap)
	_rest -= dt
	if slam > 0.35 and _rest <= 0.0: # 뱃머리가 물결을 들이받았다: 소리를 내고 양옆에 흰 거품을 남긴다
		_rest = 1.2
		_lean = rng.randf_range(-0.30, 0.30)
		slams += 1
		var ride: BoatRide = sea.main.ride
		if sea.main.sound != null and sea.main.sound.boat != null: sea.main.sound.boat.slam(tip, slam)
		for i in 6: # 이물에서 뱃전을 따라 뒤로, 양옆에 흰 거품을 넓게 남긴다
			var sd := -1.0 if i % 2 == 0 else 1.0
			var far := float(i / 2)
			var g := tf * Vector3(sd * beam * (1.3 + 0.9 * far + rng.randf_range(-0.2, 0.3)), 0.0, stem * (1.0 - 0.34 * far + rng.randf_range(-0.14, 0.14)))
			ride.wake.puddle(Vector2(g.x, g.z), 0.70 + 0.30 * slam, (1.5 + beam * 1.3) * rng.randf_range(0.8, 1.15))
	_debt += (gun * 170.0 + slam * 620.0) * dt
	while _debt >= 1.0:
		_debt -= 1.0
		if bits.size() >= int(lerpf(CALM, MAX, sea.wx.wild)): continue
		var sd := -1.0 if rng.randf() < 0.5 - _lean * slam else 1.0
		var z := stem + 0.10 - rng.randf() * rng.randf() * (1.0 + slam * stem * 0.60)
		# 물선의 바깥: 뱃전은 위로 갈수록 벌어지므로 그만큼 더 비켜야 배 안으로 튀지 않는다
		var wide := beam * pow(maxf(1.0 - pow(clampf(z / stem, 0.0, 1.0), 2.05), 0.0), 1.0)
		var at := tf * Vector3(sd * (wide + 0.12), 0.0, z)
		at.y = sea.height(Vector2(at.x, at.z)) + 0.02
		var low := rng.randf() # 들이받은 물은 낮고 넓은 막으로도, 높은 기둥으로도 튄다
		var out := tf.basis * Vector3(sd * lerpf(1.0, lerpf(1.90, 0.75, low), slam), 0, lerpf(0.25, rng.randf_range(-0.10, 0.80), slam))
		var k := rng.randf_range(0.55, 1.0) * (0.55 + 0.45 * gun) * (1.0 + (0.35 + 0.95 * burst) * slam) * (1.0 + sd * _lean * slam)
		var fling := Vector3(out.x, 0, out.z) * k * rng.randf_range(1.0, 2.2) + Vector3.UP * k * rng.randf_range(1.8, 3.8) * lerpf(1.0, lerpf(0.45, 1.35, low), slam)
		bits.append([at, fling + Vector3(vel.x, 0, vel.y) * 0.72, 0.0, rng.randf_range(0.45, 0.85) * (1.0 + 0.9 * burst * slam), rng.randf_range(0.10, 0.26) * (0.40 + 0.60 * gun) * (1.0 + 1.9 * burst * slam), rng.randf(), minf(k * (1.0 + 0.4 * slam), 1.25), sd]) # 약하게 튀면 작다. 크면 외따로 뜬 홀씨처럼 보인다
		made += 1
	_fog_debt += slam * MIST * dt
	while _fog_debt >= 1.0:
		_fog_debt -= 1.0
		if bits.size() >= MAX: continue
		var sd := -1.0 if rng.randf() < 0.5 - _lean else 1.0
		var at := tf * Vector3(sd * beam * rng.randf_range(0.8, 1.9), 0.0, stem * rng.randf_range(0.55, 1.05))
		at.y = sea.height(Vector2(at.x, at.z)) + 0.3 * burst
		var up := Vector3.UP * rng.randf_range(1.6, 3.4) * sqrt(burst) + tf.basis.x * sd * rng.randf_range(0.5, 2.0) * burst
		bits.append([at, up + Vector3(vel.x, 0, vel.y) * 0.5, 0.0, rng.randf_range(1.1, 2.0), rng.randf_range(0.55, 1.05) * burst, rng.randf(), rng.randf_range(0.55, 1.0) * slam, sd, true])
	var air := Sea.WIND.normalized() * Sailing.AIR * sea.breeze * 0.55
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
		var age: float = b[2] / b[3]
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
