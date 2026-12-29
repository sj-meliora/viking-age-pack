class_name Sea
extends Node3D
# 원해 (#75, Claude가 정한 결정): 집에서 멀리 나온 바다. 물의 면이 실제로 솟고 꺼진다.
# - 물결: 먼바다에서 온 긴 너울 셋과 바람이 일으킨 물결 아홉을 더한다. 마루는 뾰족하고 골은 넓은 게르스트너 물결이다. 배와
#   카메라가 읽는 높이(height)와 셰이더(sea.gdshader)가 그리는 면이 같은 식을 쓴다.
# - 물결의 빠르기는 깊은 물의 식을 따른다: 각진동수 = sqrt(g × 2π / 길이).
# - 물의 판: 카메라를 가운데에 둔 둥근 그물이다. 멀수록 칸이 커지고, 칸보다 짧은 물결은 그물에서 빼고 화소마다의 기울기로만 그린다.
# - 비친 그림(평면 반사)을 쓰지 않고 하늘빛을 비춘다. 그래서 반사 카메라가 쉬고, 비친 모양이 떨릴 일도 없다.
# - 집의 땅과 물건은 숨긴다. 배와 사람만 옮겨 온다.

const G := 9.81
const WIND := Vector2(0.96, 0.28) # 먼바다에서 뭍으로 분다 (피요르드를 따라 동쪽으로)
# 길이(m), 바람에서 벗어난 각(도), 세기가 1일 때의 진폭(m). 앞의 셋은 너울이다. 세기 1이면 물결의 높이(유의파고)는 1.4 m쯤이다
const WAVES := [[96.0, -8.0, 0.34], [61.0, 12.0, 0.24], [47.0, -20.0, 0.15],
	[24.0, 15.0, 0.130], [17.5, -25.0, 0.100], [12.7, 32.0, 0.075], [9.1, -6.0, 0.055], [6.7, 24.0, 0.042],
	[4.9, -38.0, 0.030], [3.6, 10.0, 0.022], [2.6, 44.0, 0.016], [1.9, -19.0, 0.011]]
const SWELLS := 3
# 겨울의 큰 파도에서는 가장 긴 너울 하나가 이끈다. 셋이 비슷하면 서로 지워서, 배가 박자를 타지 못하고 들쭉날쭉 흔들린다 (Claude가 정한 결정)
static var LEADER := [2.4, 0.7, 0.8]
# 바람이 9 m/s보다 세질 때 물결마다 자라는 정도(지수). 긴 물결은 바람을 따라 계속 자라고, 짧은 물결은 부서져서 거의 자라지 않는다
const GROW := [1.0, 1.0, 1.0, 1.15, 1.05, 0.95, 0.75, 0.55, 0.40, 0.25, 0.15, 0.10]
const RINGS := 1.030 # 고리마다 반지름이 커지는 비율
const NEAR := 0.8    # 카메라 밑의 가장 안쪽 고리 (m)
const DENSE := 600.0 # 여기까지는 촘촘한 고리
const FAR := 9000.0
const TURNS := 256   # 한 바퀴를 나눈 수
# 카메라는 물이 오르내리는 만큼을 다 따라가지 않고, 배처럼 기울지도 않는다. 다 따라가면 어지럽다
static var EYE_K := 0.55 # 따라가는 몫
static var EYE_ROUGH := 0.88 # 풍랑이 가장 거셀 때 따라가는 몫
static var EYE_WILD := 0.82 # 겨울의 큰 파도에서 따라가는 몫. 배가 화면 안에서도 솟았다 꺼진다
static var EYE_T := 0.45 # 늦게 따라가는 시간 (초)
const PARTS := 8     # 화면 밖의 조각은 그리지 않게 나눈다

# 겨울의 노출은 눈 덮인 땅에 맞춰 낮다. 바다에는 흰 땅이 적어서 그대로 두면 물이 검게 보인다
const EXPOSURE := {"winter": 1.30}
# 산의 눈이 시작하는 높이 (m)
const SNOW_LINE := {"summer": 700.0, "autumn": 620.0, "winter": 700.0, "spring": 330.0}

var main
var world: World
var on := false
var heave := 0.62    # 너울의 세기
var breeze := 0.62   # 바람 물결의 세기. 바람을 따라 천천히 달라진다
var _air := 0.0      # 바람의 시계 (초)
var fixed := false   # 시험에서 바람의 세기를 정해 두면 달라지지 않는다
const BREEZE := Vector2(0.72, 0.20) # 가운데와 폭: 0.52~0.92
var packed := PackedVector4Array() # 셰이더에 넘기는 값: 파수 x, z, 위상, 진폭
var mat: ShaderMaterial
var coast_mat: ShaderMaterial
static var GLEAM := Vector2(3.2, 1.1) # 이 노출을 넘으면 물에 비친 하늘을 줄인다: (노출, 지수) (Claude가 정한 결정)
static var NET := 1.0 # 얕은 물의 바닥에 맺히는 빛그물의 세기 (#78, Claude가 정한 결정)
# 겨울의 큰 파도는 섬 가까이에서 이만큼으로 낮아진다. 그대로 두면 골이 섬의 메시가 끝나는 5 m보다 깊이 꺼져서, 잘린 밑동이 검은 조각으로 드러난다.
# 실제 바다의 파도도 얕은 곳에서 부서지고 낮아진다 (#78, Claude가 정한 결정)
static var SHORE := 0.35
static var NIGHT_LAND := 0.4 # 밤에 섬과 산, 물거품의 밝기에 곱하는 값 (Claude가 정한 결정)
var parts: Array[MeshInstance3D] = []
var lands: Array[MeshInstance3D] = []
var hidden := []
var _redone := -1
var _home: Array[Node3D] = []
var _listed := ""
var _season := ""
var menu: SeaMenu
var flock: Flock # 오늘의 어장과 그 위의 새 떼 (#80)
var wx: SeaWeather # 계절마다 다른 궂은 날
var _shown := false # 원해의 조작을 한 번 알렸다
var _told := 9.0 # 어장의 끝을 알린 뒤로 흐른 시간(초)
var _k := []
var _w := []
var _ph := []
var _dir := []

func setup(m) -> void:
	main = m
	world = m.world
	for i in WAVES.size():
		var k: float = TAU / WAVES[i][0]
		var d := WIND.normalized().rotated(deg_to_rad(WAVES[i][1]))
		_dir.append(d)
		_k.append(d * k)
		_w.append(sqrt(G * k))
		_ph.append(fposmod(2.4 * i * i + 0.7, TAU))
		packed.append(Vector4.ZERO)
	tick(0.0)

var _dt := 0.0 # 이번 장의 걸음. 카메라가 자리를 잡은 뒤에 빗줄기를 옮긴다
func tick(dt: float) -> void:
	_dt += dt
	_waves(dt)
	if not on: return
	if _redone != world.redone: # 계절이나 시각을 바꾸면 집의 밭, 눈, 횃불이 다시 켜져서 수평선에 떠 보인다
		_redone = world.redone
		_put_all_away(world.season != _listed)
	menu.step(dt)
	flock.step(dt, main.ride.at)
	coast_mat.set_shader_parameter("snow_line", SNOW_LINE[world.season])
	var dim := lerpf(NIGHT_LAND, 1.0, smoothstep(0.08, 0.45, world.day_k))
	coast_mat.set_shader_parameter("moonlit", dim)
	mat.set_shader_parameter("froth", dim)
	(main.ride.spray.inst.material_override as ShaderMaterial).set_shader_parameter("froth", dim)
	(main.ride.spray.sheet.material_override as ShaderMaterial).set_shader_parameter("froth", dim)
	mat.set_shader_parameter("net_k", NET * clampf(world.sun.light_energy / 1.2, 0.0, 1.0) * smoothstep(0.02, 0.35, world.sun.global_basis.z.y) * smoothstep(0.3, 0.9, world.day_k) * (1.0 - wx.foul))
	mat.set_shader_parameter("gleam", minf(1.0, pow(GLEAM.x / maxf(world.exposure_out, 0.1), GLEAM.y)))
	_told += dt
	if main.ride.blocked and _told > 6.0 and outside(main.ride.at) > -8.0:
		_told = 0.0
		main.show_toast("어장의 끝")

func _waves(dt: float) -> void:
	_air += dt
	if on: wx.step(dt)
	if not fixed:
		breeze = wx.breeze(_air) if on else BREEZE.x + BREEZE.y * (0.6 * sin(_air * TAU / 97.0 - 0.6) + 0.4 * sin(_air * TAU / 41.0))
		if on: heave = wx.swell
	for i in _k.size():
		_ph[i] = fposmod(_ph[i] - _w[i] * dt, TAU)
		packed[i] = Vector4(_k[i].x, _k[i].y, _ph[i], WAVES[i][2] * (heave * lerpf(1.0, LEADER[i], wx.wild if on else 0.0) if i < SWELLS else (breeze if breeze <= 1.0 else pow(breeze, GROW[i]))))
	if mat != null: mat.set_shader_parameter("wave", packed)
	_calm_k = (1.0 - SHORE) * wx.wild if on else 0.0
	_even = _calm_k <= 0.0 or _open(main.ride.at)
	if mat != null: mat.set_shader_parameter("calm_k", _calm_k)
	if coast_mat != null: coast_mat.set_shader_parameter("swell", Vector4(packed[0].x, packed[0].y, packed[0].z, packed[0].w * (1.0 - _calm_k)))

# ---- 섬 가까이에서 파도가 낮아지는 정도 (pipeline/terrain/offshore_calm.py). 셰이더의 calm()과 같은 셈이다
var _calm := PackedByteArray() # 0 섬, 255 먼바다
var _calm_k := 0.0
var _even := true # 배 둘레가 모두 먼바다다. 그러면 표를 읽지 않는다
var _even_at := Vector2.ZERO
func _open(at: Vector2) -> bool:
	_even_at = at
	var c: Dictionary = info.calm
	var i := int((at.x - c.x0) / c.step)
	var j := int((at.y - c.z0) / c.step)
	for b in range(j - 4, j + 6):
		for a in range(i - 4, i + 6):
			if _calm[clampi(b, 0, int(c.nz) - 1) * int(c.nx) + clampi(a, 0, int(c.nx) - 1)] < 255: return false
	return true

func calm(p: Vector2) -> float:
	if _calm_k <= 0.0 or (_even and p.distance_squared_to(_even_at) < 3600.0): return 1.0
	var c: Dictionary = info.calm
	var nx := int(c.nx)
	var u := clampf((p.x - c.x0) / c.step, 0.0, nx - 1.001)
	var v := clampf((p.y - c.z0) / c.step, 0.0, c.nz - 1.001)
	var i := int(u)
	var j := int(v)
	var o := j * nx + i
	var q := lerpf(lerpf(_calm[o], _calm[o + 1], u - i), lerpf(_calm[o + nx], _calm[o + nx + 1], u - i), v - j) / 255.0
	return lerpf(1.0, q, _calm_k)

# 가장 긴 너울의 빠르기에 견준, 그 너울을 따라가는 빠르기
func chase(v: Vector2) -> float:
	return v.dot(_dir[0]) * (_k[0] as Vector2).length() / float(_w[0])

# 그 자리의 물의 높이(m). 물의 알갱이가 옆으로도 움직이므로, 이 자리로 온 알갱이의 처음 자리를 세 번 되짚어 찾는다.
# 물결의 식을 알므로 ahead초 뒤의 높이도 셈할 수 있다
func height(p: Vector2, ahead := 0.0) -> float:
	var q := p
	for n in 3:
		var o := Vector2.ZERO
		for i in packed.size():
			var w: Vector4 = packed[i]
			o += _dir[i] * (w.w * cos(w.x * q.x + w.y * q.y + w.z - _w[i] * ahead))
		q = p - o * calm(q)
	var h := 0.0
	for i in packed.size():
		var w: Vector4 = packed[i]
		h += w.w * sin(w.x * q.x + w.y * q.y + w.z - _w[i] * ahead)
	return h * calm(q)

# 배가 물결을 탄다: 배 밑의 물이 이루는 평면을 무거운 배가 조금 늦게 따라간다.
# 돌려주는 값: 이물이 숙는 각, 옆으로 기우는 각, 떠오르는 높이(m)
var _at := Vector3.ZERO
var _v := Vector3.ZERO
var stiff := 6.0            # 물을 따라가는 세기. 무거운 배일수록 작다 (#64)
var buoy := Vector2(1.0, 0.05) # 풍랑이 가장 거셀 때: 물을 따라가는 세기의 비, 더 떠오르는 높이(m). 뱃전으로 물이 넘지 않게 한다 (Claude가 정한 결정)
var look := {}              # 배마다 다른 물의 값 (sea.gdshader의 이름): 뱃전의 거품의 폭과 세기
var arms := Vector2(1.9, 0.6) # 물의 높이를 재는 자리: 가운데에서 앞뒤와 옆으로 (m)
const DAMP := 0.75
# 큰 파도를 탈 때(wx.wild)의 값. 이물은 물의 기울기보다 더 들렸다가 더 깊이 내리꽂히고, 배는 물결을 조금 덜 늦게 따라간다 (Claude가 정한 결정)
var nod := 1.30
static var LEAD := 0.60 # 늦는 시간 가운데 물결의 식으로 앞을 내다보아 메우는 몫. 다 메우면 이물이 물마루를 파고들지 않는다
func ride(tf: Transform3D, dt: float) -> Vector3:
	var c := Vector2(tf.origin.x, tf.origin.z)
	var tight := stiff * lerpf(1.0, buoy.x, wx.rough)
	var early := 2.0 * DAMP / tight * LEAD * wx.wild
	if early > 0.0: c += main.ride.vel * early
	var f := Vector2(tf.basis.z.x, tf.basis.z.z).normalized()
	var r := Vector2(tf.basis.x.x, tf.basis.x.z).normalized()
	var bow := height(c + f * arms.x, early)
	var stern := height(c - f * arms.x, early)
	var one := height(c + r * arms.y, early)
	var two := height(c - r * arms.y, early)
	var want := Vector3(-atan2(bow - stern, arms.x * 2.0) * lerpf(1.0, nod, wx.wild), atan2(one - two, arms.y * 2.0) * 0.85, (bow + stern + one + two) * 0.25 + buoy.y * wx.rough)
	if dt <= 0.0:
		_at = want
		_v = Vector3.ZERO
		return _at
	var left := dt
	while left > 0.0: # 큰 걸음에서도 튀지 않게 나눠 센다
		var h := minf(left, 1.0 / 60.0)
		_v += ((want - _at) * tight * tight - _v * 2.0 * DAMP * tight) * h
		_at += _v * h
		left -= h
	return _at

# ---------------------------------------------------------------- 오가기

# 엔진의 안개는 1 km 앞의 벽에 맞춘 값이라, 4~9 km 밖의 산을 절반이나 덮어 석고처럼 만든다 (#78, Claude가 정한 결정)
static var FOG := 0.3
func _fog(k: float) -> void:
	world.env.fog_density *= k / world.fog_k
	world.fog_k = k

var _far := 2500.0
func enter() -> void:
	if on: return
	if not _built: _build()
	on = true
	flock.pick(Vector2(info.enter[0], info.enter[1]), PI - deg_to_rad(info.enter[2]))
	_put_all_away(true)
	_season = world.season
	world.wx = wx
	wx.settle()
	_waves(0.0)
	world.apply_mood(world.mood)
	main._mood_label()
	world.refl_wanted = false
	world.update_reflection(main.camera)
	world.yard.sea = self
	visible = true
	_far = main.camera.far
	main.camera.far = 14000.0
	_fog(FOG)
	var w: Wake = main.ride.wake
	w.water = mat
	mat.set_shader_parameter("wake_tex", w.vp.get_texture())
	for k in look: mat.set_shader_parameter(k, look[k])
	board()
	if menu == null:
		menu = SeaMenu.new()
		menu.setup(main, self)
	menu.open()
	main.place_pace()
	main.ride.auto.prepare(self)
	main._hide_hint()
	if not _shown: main.show_toast("조이스틱을 밀면 노를 젓습니다. " + ("새가 모여 도는 곳에 고기가 있습니다." if world.birds_awake > 0.5 else "밤에는 새가 날지 않습니다. 줄은 어디서나 내릴 수 있습니다."))
	_shown = true
	follow(main.camera)

# 들어오는 자리에서 배에 탄다. 뱃머리는 북쪽, 바위섬 뒤의 산을 본다
func board() -> void:
	_v = Vector3.ZERO
	main.ride.sail(Vector2(info.enter[0], info.enter[1]), PI - deg_to_rad(info.enter[2]))

func leave() -> void:
	if not on: return
	on = false
	visible = false
	menu.hide()
	for n in hidden: if is_instance_valid(n): n.visible = true
	hidden.clear()
	world.wx = null
	wx.clear()
	if world.season != _season: world.set_season(world.season) # 나가 있는 동안 계절이 바뀌었으면 보일 것과 숨을 것을 새 계절로 다시 정한다
	else: world.apply_mood(world.mood)
	main._mood_label()
	world.refl_wanted = true
	world.yard.sea = null
	world.yard._water(Vector3.ZERO, Vector2.ZERO, 1.0)
	main.camera.far = _far
	_fog(1.0)
	main.place_pace()

# 배와 해만 남기고 집의 것을 모두 숨긴다. 시각이 흐르는 동안에는 장마다 부르므로, 목록은 새 마디가 생길 수 있는 계절의 바뀜에만 다시 만든다
func _put_all_away(anew: bool) -> void:
	if anew:
		_listed = world.season
		_home.clear()
		_list(world)
	for n in _home:
		if not is_instance_valid(n) or not n.visible: continue
		n.visible = false
		hidden.append(n)

# 배를 품은 마디는 그 안을 다시 고른다
func _list(top: Node) -> void:
	var boat: Node3D = world.yard.boats[0][0]
	for n in top.get_children():
		if n == boat or n is Light3D: continue
		if n.is_ancestor_of(boat): _list(n)
		elif n is Node3D: _home.append(n)

# 물의 판을 카메라 밑으로 옮긴다
func follow(cam: Camera3D) -> void:
	for p in parts: p.position = Vector3(cam.position.x, 0.0, cam.position.z)
	wx.draw(_dt, cam)
	_dt = 0.0

# ---------------------------------------------------------------- 물의 판

# 처음 나갈 때 한꺼번에 만들면 화면이 2~3초 멈춘다. 그래서 셋으로 나눈다 (#100, Claude가 정한 결정).
# 셈과 파일 읽기는 다른 일꾼이 하고(_gather), 물의 판과 뭍은 하나씩 붙인다(_todo). 메인 화면이 떠 있는 동안 title_ui.gd가 prepare와
# prep_step으로 미리 해 두고, 다 하지 못한 채로 나가면 _build가 남은 것을 마저 한다
const LOADS := ["res://shaders/sea.gdshader", "res://shaders/coast.gdshader", "res://assets/water/waves.png", "res://assets/terrain/offshore-map.png", "res://assets/ground/cliff.png"]
var _built := false
var _task := -1
var _made := {}
var _todo: Array[Callable] = []
var _all := 0 # 붙일 것의 처음 수

func prepare() -> void:
	if _built or _task >= 0 or not _todo.is_empty(): return
	_made = {}
	for f in LOADS: ResourceLoader.load_threaded_request(f)
	_task = WorkerThreadPool.add_task(_gather.bind(_made))

# 셈이 끝났으면 하나를 붙인다. 얼마나 했는지(0~1)를 돌려준다
func prep_step() -> float:
	if _built: return 1.0
	if _task >= 0:
		if not WorkerThreadPool.is_task_completed(_task): return 0.0
		for f in LOADS: if ResourceLoader.load_threaded_get_status(f) == ResourceLoader.THREAD_LOAD_IN_PROGRESS: return 0.0
		_unpack()
		return 0.1
	if _todo.is_empty(): return 0.0
	_todo.pop_front().call()
	if _todo.is_empty(): _built = true
	return 1.0 if _built else 0.1 + 0.9 * (1.0 - float(_todo.size()) / _all)

func _build() -> void:
	prepare()
	if _task >= 0: _unpack()
	while not _built: prep_step()

func _exit_tree() -> void:
	if _task >= 0: WorkerThreadPool.wait_for_task_completion(_task)

func _unpack() -> void:
	WorkerThreadPool.wait_for_task_completion(_task)
	_task = -1
	info = _made.info
	_calm = _made.calm
	_deep = _made.deep
	_todo.append(_materials)
	for a in _made.sea: _todo.append(_plate.bind(a))
	for a in _made.land: _todo.append(_land.bind(a))
	_todo.append(func():
		wx = SeaWeather.new()
		add_child(wx)
		wx.setup(self))
	_todo.append(func():
		flock = Flock.new()
		add_child(flock)
		flock.setup(self))
	_all = _todo.size()

func _materials() -> void:
	mat = world._shader_mat("res://shaders/sea.gdshader")
	mat.set_shader_parameter("waves", load("res://assets/water/waves.png"))
	mat.set_shader_parameter("wave", packed)
	coast_mat = world._shader_mat("res://shaders/coast.gdshader")
	var map: Texture2D = load("res://assets/terrain/offshore-map.png")
	var rect := Vector4(info.map.x0, info.map.z0, 1.0 / float(info.map.w), 1.0 / float(info.map.h))
	coast_mat.set_shader_parameter("cliff_map", load("res://assets/ground/cliff.png"))
	for m in [coast_mat, mat]:
		m.set_shader_parameter("land_map", map)
		m.set_shader_parameter("land_rect", rect)
	var c: Dictionary = info.calm
	mat.set_shader_parameter("calm_map", ImageTexture.create_from_image(Image.create_from_data(int(c.nx), int(c.nz), false, Image.FORMAT_R8, _calm)))
	mat.set_shader_parameter("calm_rect", Vector4(c.x0 - c.step * 0.5, c.z0 - c.step * 0.5, 1.0 / (c.nx * c.step), 1.0 / (c.nz * c.step)))
	var g: Dictionary = info.depth
	mat.set_shader_parameter("floor_map", ImageTexture.create_from_image(_made.floor))
	mat.set_shader_parameter("floor_rect", Vector4(float(g.x0) - 0.5 * float(g.step), float(g.z0) - 0.5 * float(g.step), 1.0 / (float(g.nx) * float(g.step)), 1.0 / (float(g.nz) * float(g.step))))
	_made = {}
	for f in LOADS: ResourceLoader.load_threaded_get(f) # 맡겨 둔 것을 돌려받는다. 받지 않으면 엔진이 계속 쥐고 있다

func _plate(arr: Array) -> void:
	var mi := _mesh(arr, mat)
	mi.extra_cull_margin = 4.0
	parts.append(mi)

func _land(arr: Array) -> void:
	lands.append(_mesh(arr, coast_mat))

func _mesh(arr: Array, m: Material) -> MeshInstance3D:
	var am := ArrayMesh.new()
	am.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	var mi := MeshInstance3D.new()
	mi.mesh = am
	mi.material_override = m
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(mi)
	return mi

# 다른 일꾼에서 돈다: 마디와 재질을 만지지 않고 파일과 숫자만 다룬다
static func _gather(out: Dictionary) -> void:
	var plates := []
	var radii := PackedFloat32Array([0.0])
	var r := NEAR
	while r < DENSE:
		radii.append(r)
		r *= RINGS
	while r < FAR:
		radii.append(r)
		r *= 1.2
	radii.append(FAR)
	var per := TURNS / PARTS
	for s in PARTS:
		var vs := PackedVector3Array()
		var ix := PackedInt32Array()
		for j in per + 1:
			var a := TAU * (s * per + j) / TURNS
			for q in radii: vs.append(Vector3(sin(a) * q, 0.0, cos(a) * q))
		var n := radii.size()
		for j in per:
			for i in n - 1:
				var o := j * n + i
				if i > 0: ix.append_array([o, o + n, o + 1])
				ix.append_array([o + 1, o + n, o + n + 1])
		var arr := []
		arr.resize(Mesh.ARRAY_MAX)
		arr[Mesh.ARRAY_VERTEX] = vs
		arr[Mesh.ARRAY_INDEX] = ix
		plates.append(arr)
	out["sea"] = plates
	_gather_coast(out)

# ---------------------------------------------------------------- 뭍과 섬 (pipeline/terrain/bake_offshore.py)

var info := {}        # data/offshore.json
var _deep := PackedFloat32Array() # 다닐 범위의 땅의 높이. 물 밑은 음수다

static func _gather_coast(out: Dictionary) -> void:
	var inf: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://data/offshore.json"))
	var raw := FileAccess.get_file_as_bytes("res://data/offshore.bin")
	out["info"] = inf
	out["calm"] = FileAccess.get_file_as_bytes("res://data/offshore-calm.bin")
	var coast := []
	for p in inf.parts:
		var nv := int(p.verts)
		var at := int(p.off)
		var arr := []
		arr.resize(Mesh.ARRAY_MAX)
		var f := raw.slice(at, at + nv * 20).to_float32_array()
		var vs := PackedVector3Array()
		var ns := PackedVector3Array()
		vs.resize(nv)
		ns.resize(nv)
		for i in nv:
			var o := i * 5
			vs[i] = Vector3(f[o], f[o + 1], f[o + 2])
			ns[i] = Vector3(f[o + 3], sqrt(maxf(1.0 - f[o + 3] * f[o + 3] - f[o + 4] * f[o + 4], 0.0)), f[o + 4])
		arr[Mesh.ARRAY_VERTEX] = vs
		arr[Mesh.ARRAY_NORMAL] = ns
		arr[Mesh.ARRAY_INDEX] = raw.slice(at + nv * 20, at + nv * 20 + int(p.tris) * 12).to_int32_array()
		coast.append(arr)
	out["land"] = coast
	var g: Dictionary = inf.depth
	var deep := raw.slice(int(g.off), int(g.off) + int(g.nx) * int(g.nz) * 4)
	out["deep"] = deep.to_float32_array()
	# 얕은 물의 바닥: 같은 높이 자료를 그림으로도 넘긴다. 폰이 32비트 그림을 부드럽게 읽지 못할 수 있어 16비트로 바꾼다
	var im := Image.create_from_data(int(g.nx), int(g.nz), false, Image.FORMAT_RF, deep)
	im.convert(Image.FORMAT_RH)
	out["floor"] = im

# 어장의 밖으로 나간 거리(m쯤). 안이면 음수다. 모서리가 둥근 네모다 (offshore.py의 outside와 같은 식)
func outside(p: Vector2) -> float:
	var r: Array = info.range
	var a := Vector2((p.x - float(r[0])) / float(r[2]), (p.y - float(r[1])) / float(r[3]))
	return (pow(pow(absf(a.x), 4.0) + pow(absf(a.y), 4.0), 0.25) - 1.0) * minf(float(r[2]), float(r[3]))

# 고기가 모인 곳인가 (0~1). 새 떼가 도는 자리다
func bank(p: Vector2) -> float:
	return flock.bank(p)

# 어장의 가장자리 (지도에 그린다)
func rim(a: float) -> Vector2:
	var r: Array = info.range
	var c := Vector2(cos(a), sin(a))
	return Vector2(float(r[0]) + float(r[2]) * signf(c.x) * sqrt(absf(c.x)), float(r[1]) + float(r[3]) * signf(c.y) * sqrt(absf(c.y)))

# 원해의 땅의 높이 (m). 다닐 범위 밖은 깊은 바다로 본다
func ground(p: Vector2) -> float:
	if _deep.is_empty(): return -60.0
	var g: Dictionary = info.depth
	var u := (p.x - float(g.x0)) / float(g.step)
	var v := (p.y - float(g.z0)) / float(g.step)
	var nx := int(g.nx)
	if u < 0.0 or v < 0.0 or u >= nx - 1 or v >= int(g.nz) - 1: return -60.0
	var i := int(u)
	var j := int(v)
	var a := u - i
	var b := v - j
	var k := j * nx + i
	return lerpf(lerpf(_deep[k], _deep[k + 1], a), lerpf(_deep[k + nx], _deep[k + nx + 1], a), b)
