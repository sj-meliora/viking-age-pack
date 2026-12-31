class_name Flock
extends Node3D
# 고기 떼 위에 모인 새 떼 (#80, Claude가 정한 결정)
# - 어장은 나갈 때마다 자리가 바뀐다. 물 위를 도는 갈매기를 보고 찾아가거나, 지도의 아이콘을 골라 자동 항해로 간다(사용자의 요청).
# - 새는 세가락갈매기다. 물 위쪽에 올라온 물고기만 먹으므로, 모여 있으면 그 밑에 고기가 있다. 북방가넷은 노르웨이에서 1946년
#   무렵부터 새끼를 쳤다고 하므로 넣지 않는다. 근거는 wiki/world/open-sea.md에 있다.
# - 나는 길은 셰이더가 정한다(flock.gdshaderinc). 여기서는 자리를 고르고 시계, 바람, 배의 자리만 넣는다.

const FLY := 80       # 한 떼에서 나는 새
const SIT := 8        # 물에 앉은 새
const SPREAD := 36.0  # 고리의 가운데가 흩어진 정도 (m)
const RADIUS := 150.0 # 고기가 모인 범위의 반지름 (m)
const SITES := 2
const DEEP := 14.0    # 이보다 깊은 물에서만 모인다 (m)
const FIRST := Vector2(260.0, 430.0) # 첫째 떼까지의 거리 (m): 들어선 자리에서 바로 보인다
const VIEW := 38.0    # 첫째 떼는 처음 뱃머리에서 이 각(도) 안에 있다

var sea
var world: World
var sites := []       # [x, z, 반지름]
var found := []       # 찾았는가
var now := 0.0
var mats: Array[ShaderMaterial] = []
var groups: Array[Node3D] = []
var rng := RandomNumberGenerator.new()

func setup(s) -> void:
	sea = s
	world = s.world
	rng.randomize()
	var r := RandomNumberGenerator.new()
	r.seed = 80
	var quad := QuadMesh.new()
	var bird: ArrayMesh = world._bird_mesh()
	for g in SITES:
		var top := Node3D.new()
		add_child(top)
		groups.append(top)
		var at := []
		var own := []
		for i in FLY + SIT:
			var a := r.randf() * TAU
			var d := SPREAD * sqrt(-0.8 * log(1.0 - 0.92 * r.randf()))
			var y := 6.5 + 40.0 * pow(r.randf(), 1.6) # 높이 도는 새가 있어야 멀리서 기둥처럼 보인다
			at.append(Transform3D(Basis.from_scale(Vector3.ONE * r.randf_range(0.95, 1.12)), Vector3(cos(a) * d, y, sin(a) * d)))
			own.append(Color(r.randf(), r.randf_range(9.5, 13.5), r.randf_range(15.0, 25.0) * (1.0 if r.randf() < 0.5 else -1.0), 0.0 if i < FLY else 1.0))
		for k in [[bird, "res://shaders/flock.gdshader", FLY + SIT], [quad, "res://shaders/flock_splash.gdshader", FLY]]:
			var mm := MultiMesh.new()
			mm.transform_format = MultiMesh.TRANSFORM_3D
			mm.use_custom_data = true
			mm.mesh = k[0]
			mm.instance_count = k[2]
			for i in int(k[2]):
				mm.set_instance_transform(i, at[i])
				mm.set_instance_custom_data(i, own[i])
			var mi := MultiMeshInstance3D.new()
			mi.multimesh = mm
			var m: ShaderMaterial = world._shader_mat(k[1])
			m.set_shader_parameter("wind", Sea.WIND.normalized())
			mats.append(m)
			mi.material_override = m
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			mi.custom_aabb = AABB(Vector3(-170, -4, -170), Vector3(340, 80, 340)) # 자리를 셰이더가 정한다
			top.add_child(mi)

# 오늘의 어장을 고른다. from: 들어선 자리, head: 뱃머리의 방향(각)
func pick(from: Vector2, head: float) -> void:
	sites.clear()
	found.clear()
	for n in SITES:
		var best := Vector2.ZERO
		var score := -INF
		for tries in 400:
			var p: Vector2
			if n == 0:
				var a := head + deg_to_rad(rng.randf_range(-VIEW, VIEW))
				p = from + Vector2(sin(a), cos(a)) * rng.randf_range(FIRST.x, FIRST.y)
			else:
				var e: Array = sea.info.range
				p = Vector2(float(e[0]) + float(e[2]) * rng.randf_range(-0.9, 0.9), float(e[1]) + float(e[3]) * rng.randf_range(-0.9, 0.9))
				if p.distance_to(from) < 380.0 or p.distance_to(Vector2(sites[0][0], sites[0][1])) < 520.0: continue
			var s := fit(p)
			if s > score:
				score = s
				best = p
			if s >= 0.0: break
		sites.append([best.x, best.y, RADIUS])
		found.append(false)
		groups[n].position = Vector3(best.x, 0.0, best.y)

# 새가 모일 만한 자리인가: 0이면 알맞고, 모자라면 음수다
func fit(p: Vector2) -> float:
	var worst := minf(-sea.outside(p) - 130.0, 0.0)
	for i in 9:
		var o := Vector2.ZERO if i == 0 else Vector2(cos(i * TAU / 8.0), sin(i * TAU / 8.0)) * RADIUS * 0.8
		worst = minf(worst, -sea.ground(p + o) - DEEP)
	return minf(worst, 0.0)

# 고기가 모인 정도 (0~1)
func bank(p: Vector2) -> float:
	var k := 0.0
	for b in sites: k = maxf(k, 1.0 - smoothstep(0.85, 1.25, p.distance_to(Vector2(b[0], b[1])) / float(b[2])))
	return k

func step(dt: float, at: Vector2) -> void:
	now += dt
	for m in mats:
		m.set_shader_parameter("now", now)
		m.set_shader_parameter("wave", sea.packed)
		m.set_shader_parameter("boat", Vector3(at.x, at.y, 14.0))
		m.set_shader_parameter("awake", world.birds_awake)
	for n in sites.size():
		if not found[n] and at.distance_to(Vector2(sites[n][0], sites[n][1])) < float(sites[n][2]) * 0.8:
			found[n] = true
			sea.main.show_toast("고기 떼를 찾았습니다.")
