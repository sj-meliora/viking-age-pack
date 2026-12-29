class_name Wake
extends Node
# 배의 항적과 노의 소용돌이 (#61, Claude가 정한 결정). 위에서 내려다본 작은 그림(SubViewport)에 자취의 높이와 거품을 그리고, 물의
# 셰이더가 읽어서 물결의 기울기와 거품에 더한다. 물의 판을 새로 만들지 않아서 비친 그림과 빛이 물과 똑같이 맞는다.
# - 자취는 배가 지나온 자리(점)를 이은 띠다. 배가 돌면 자취도 휘어 남는다. 점은 그 자리의 빠르기와 세기를 기억한다.
# - 그림은 배를 따라 옮기되 화소의 배수로만 옮긴다. 그러지 않으면 자취의 가장자리가 프레임마다 어른거린다.
# - 배의 크기와 힘은 setup의 값으로 받는다. 레이드 배에는 값만 바꿔 쓴다.
# - 자취가 다 사라지면 그리기를 멈춘다.

var size := 48.0    # 그림이 덮는 물의 폭 (m)
const PX := 640     # 그림의 화소
const STEP := 0.40  # 자취의 점 사이 (m)
const LIFE := 16.0  # 물결이 사라지는 시간 (초)
const RING := 4.2   # 소용돌이가 사라지는 시간
const TAN := 0.354  # 물결이 벌어지는 폭: 배에서 멀어진 거리의 몇 배 (19.5도, 켈빈의 항적)
const CREST := 35.3 # 물결의 등성이가 나아가는 쪽 (도)

var bow := 2.75     # 가운데에서 이물의 물선까지 (m)
var stern := 2.5
var beam := 0.6     # 물선의 반폭
var power := 1.0    # 물결의 높이의 배율
var longest := 4.0  # 가장 긴 물결 (m)
var crowd := 24     # 함께 남는 소용돌이의 수. 여러 사람이 젓는 배에는 늘린다
var feather := 0.0  # 등성이의 폭에 더하는 몫 (물결의 길이의 배). 긴 물결에 좁은 등성이를 주면 배에서 떨어진 띠로 보인다
var curl := 0.0     # 뱃머리에서 갈라진 물결의 마루가 하얗게 부서지는 몫. 빠르고 큰 배에만 넣는다
var trail := 5.0    # 휘저은 길의 거품이 사라지는 시간 (초)
var vp: SubViewport
var mesh := ArrayMesh.new()
var mat: ShaderMaterial
var water: ShaderMaterial
var pts := [] # [이물의 자리, 고물의 자리, 옆(왼쪽) 방향, 지나온 거리, 때, 빠르기, 천천히 따라가는 빠르기]
var rings := [] # [자리, 때, 세기, 반지름]
var went := 0.0
var slow := 0.0 # 천천히 따라가는 빠르기: 물결의 길이는 이것으로 정한다. 노의 박자마다 길이가 바뀌면 등성이가 구불거린다
var now := 0.0
var _last := Vector2(INF, INF)
var on := false

func setup(world: World) -> void:
	vp = SubViewport.new()
	vp.size = Vector2i(PX, PX)
	vp.use_hdr_2d = true # 높이를 8비트로 담으면 기울기가 계단이 된다
	vp.transparent_bg = true
	vp.disable_3d = true
	vp.world_2d = World2D.new()
	vp.render_target_update_mode = SubViewport.UPDATE_DISABLED
	vp.render_target_clear_mode = SubViewport.CLEAR_MODE_ALWAYS
	var mi := MeshInstance2D.new()
	mi.mesh = mesh
	mat = world._shader_mat("res://shaders/wake.gdshader")
	mi.material = mat
	vp.add_child(mi)
	add_child(vp)

func clear() -> void:
	pts.clear()
	rings.clear()
	_last = Vector2(INF, INF)
	_stop()

func _stop() -> void:
	if not on: return
	on = false
	vp.render_target_update_mode = SubViewport.UPDATE_DISABLED
	water.set_shader_parameter("wake_box", Vector4.ZERO)

# 노가 물에서 나온 자리에 소용돌이를 남긴다
func puddle(at: Vector2, k: float, radius := 0.85) -> void:
	if k < 0.05: return
	rings.append([at, now, clampf(k, 0.0, 1.0), radius])
	if rings.size() > crowd: rings.pop_front()

# 배의 자리(at), 뱃머리 방향(yaw), 빠르기(v)로 자취를 잇고 그림을 다시 그린다
func step(dt: float, at: Vector2, yaw: float, v: float) -> void:
	now += dt
	var f := Vector2(sin(yaw), cos(yaw))
	if _last.x == INF: _last = at
	slow = lerpf(slow, absf(v), 1.0 - exp(-dt / 2.5))
	var d := at.distance_to(_last)
	went += d
	_last = at
	if pts.is_empty() or went - float(pts[-1][3]) > STEP:
		pts.append([at + f * bow, at - f * stern, Vector2(f.y, -f.x), went, now, v, slow])
	while not pts.is_empty() and (now - float(pts[0][4]) > LIFE or went - float(pts[0][3]) > size * 0.52): pts.pop_front()
	while not rings.is_empty() and now - float(rings[0][1]) > RING: rings.pop_front()
	var alive := absf(v) > 0.05 or not rings.is_empty()
	for p in pts: if float(p[5]) > 0.25: alive = true
	if not alive:
		_stop()
		return
	if not on:
		on = true
		vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	var px := size / PX
	var c := (at / px).round() * px
	water.set_shader_parameter("wake_box", Vector4(c.x, c.y, 1.0 / size, 1.0))
	_build(c, at, f, v)

# 배와 함께 가는 물결의 길이 (m): 빠를수록 길다. 양옆으로 벌어지는 물결은 뒤따르는 물결의 2/3이다
func _long(p: Array) -> float:
	return clampf(0.427 * float(p[6]) * float(p[6]), 0.45, longest)

func _build(c: Vector2, at: Vector2, f: Vector2, v: float) -> void:
	var vs := PackedVector2Array()
	var uv := PackedVector2Array()
	var co := PackedFloat32Array() # 점마다 넷: 값 둘, 종류(0 물결, 1 휘저은 길, 2 소용돌이), 저마다 다른 수
	var ix := PackedInt32Array()
	var k := PX / size
	var half := Vector2.ONE * PX * 0.5
	var ca := cos(deg_to_rad(CREST))
	var sa := sin(deg_to_rad(CREST))
	var line := pts.duplicate()
	line.append([at + f * bow, at - f * stern, Vector2(f.y, -f.x), went, now, v, slow]) # 지금의 이물까지 잇는다
	# 이물에서부터 물결의 위상을 쌓는다: 지난 물결은 그때의 길이를 지킨다
	var turns := PackedFloat32Array()
	turns.resize(line.size())
	for i in range(line.size() - 2, -1, -1):
		turns[i] = turns[i + 1] + (float(line[i + 1][3]) - float(line[i][3])) * ca / _long(line[i])
	# 양옆으로 벌어지는 물결
	for sd in [1.0, -1.0]:
		var base := vs.size()
		for i in line.size():
			var p: Array = line[i]
			var back := went - float(p[3])
			var age := now - float(p[4])
			var sp := clampf(float(p[5]), 0.0, 3.0)
			var o := 0.06 + back * TAN # 이물에서 벌어진 거리
			var w := 0.20 + 0.085 * back + feather * _long(p) * minf(back / bow, 1.0)
			# 짧은 물결은 그만큼 낮다. 높이를 그대로 두면 막 출발한 배의 자취가 촘촘한 빗살로 보인다
			var steep := clampf(_long(p) / 1.3, 0.0, 1.0)
			var amp := power * steep * steep * smoothstep(0.35, 1.8, sp) * pow(1.0 + back * 0.55, -0.45) * (1.0 - smoothstep(LIFE * 0.45, LIFE, age)) * (1.0 - smoothstep(size * 0.34, size * 0.48, back)) 
			var white := curl * smoothstep(1.4, 3.6, sp) * exp(-back / (bow * 0.9))
			for e in [-1.0, 1.0]:
				var y: float = o + e * w
				vs.append(((p[0] as Vector2) + (p[2] as Vector2) * (sd * y) - c) * k + half)
				uv.append(Vector2(e, turns[i] - y * sa / _long(p)))
				co.append_array([amp, white, 0.0, fposmod(float(p[3]), 400.0)])
			if i > 0:
				var q := base + i * 2
				ix.append_array([q - 2, q - 1, q, q - 1, q + 1, q])
	# 휘저은 가운데 길
	var base := vs.size()
	for i in line.size():
		var p: Array = line[i]
		var age := now - float(p[4])
		var sp := clampf(float(p[5]), 0.0, 3.0)
		var g := smoothstep(0.3, 1.8, sp)
		var w := 0.22 + beam * 0.35 + 0.07 * minf(age, 9.0)
		var end := 1.0 - smoothstep(size * 0.30, size * 0.46, went - float(p[3])) # 빠른 배의 거품은 그림의 끝까지 남아서, 거리로도 옅어지지 않으면 네모난 끝이 보인다
		var foam := g * exp(-age / (trail * 0.45)) * 0.6 * end
		var slick := g * (1.0 - smoothstep(LIFE * 0.35, LIFE * 0.95, age)) * 0.9 * end
		for e in [-1.0, 1.0]:
			vs.append(((p[1] as Vector2) + (p[2] as Vector2) * (float(e) * w) - c) * k + half)
			uv.append(Vector2(e, fposmod(float(p[3]), 400.0)))
			co.append_array([foam, slick, 1.0, w])
		if i > 0:
			var q := base + i * 2
			ix.append_array([q - 2, q - 1, q, q - 1, q + 1, q])
	# 노의 소용돌이
	for r in rings:
		var a := (now - float(r[1])) / RING
		var h := Vector2.ONE * float(r[3]) * k
		var m := ((r[0] as Vector2) - c) * k + half
		var q := vs.size()
		for e in [Vector2(-1, -1), Vector2(1, -1), Vector2(1, 1), Vector2(-1, 1)]:
			vs.append(m + (e as Vector2) * h)
			uv.append(e)
			co.append_array([a, float(r[2]), 2.0, fposmod(float(r[1]) * 3.71 + float(r[3]), 1.0)])
		ix.append_array([q, q + 1, q + 2, q, q + 2, q + 3])
	mesh.clear_surfaces()
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = vs
	arr[Mesh.ARRAY_TEX_UV] = uv
	arr[Mesh.ARRAY_CUSTOM0] = co # 색으로 넘기면 HDR 그림에서 감마가 풀려 값이 달라진다
	arr[Mesh.ARRAY_INDEX] = ix
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr, [], {}, Mesh.ARRAY_CUSTOM_RGBA_FLOAT << Mesh.ARRAY_FORMAT_CUSTOM0_SHIFT)
