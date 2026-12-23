extends Node
# 소리의 풍경 (#38, Claude가 정한 결정): 바람, 물가, 개울, 폭포, 화덕. 소리는 pipeline/sound/make_sounds.py가 실제 녹음을 다듬어 만든다.
#
# - 눈에 보이는 것과 같은 때에 들린다. 센 바람은 앞머리가 있는 자리에서 다가와 귓가를 지나가고(wind.gdshaderinc와 같은 식),
#   물결은 땅의 셰이더가 그 자리에 물을 밀어 올리는 때에 맞춰 하나씩 친다(terrain.gdshader의 swash와 같은 식).
# - 듣는 자리는 카메라다. 카메라를 돌리면 들리는 쪽이 바뀐다.
# - 집 안에서는 바깥의 소리가 먹먹해지고, 밖에서는 화덕의 소리가 벽 너머로 먹먹하게 들린다.
class_name Soundscape

const DIR := "res://assets/sound/"
const SWASH_T := 5.6 # terrain.gdshader의 swash_t
const STATION := 8.0 # 물결이 치는 자리의 간격 (m)
const HEAR := 20.0 # 물결을 하나하나 들려주는 거리 (m)
const FALLS := Vector3(231, 60, 555) # 폭포의 아래쪽

var main: Node3D
var world: World
var on := true
var level := 0.0 # 켜고 끌 때의 크기 (0~1)
var clock := 0.0 # 셰이더의 TIME과 같이 가는 시계
var shore_line := PackedVector2Array() # 물가의 선 (x, z). 2 m 간격
var stations: Array[Dictionary] = []
var stream_pts := PackedVector3Array()
var p_wind: AudioStreamPlayer
var p_gust: Array[AudioStreamPlayer3D] = []
var p_shore: AudioStreamPlayer3D
var p_brook: AudioStreamPlayer3D
var p_falls: AudioStreamPlayer3D
var p_fire: AudioStreamPlayer3D
var p_torch: AudioStreamPlayer3D # 가장 가까운 횃불 (#39)
var voices: Array[AudioStreamPlayer3D] = []
var swashes: Array[AudioStream] = []
var _noise: Image
var _scan := 0.0
var rng := RandomNumberGenerator.new()
var bus_world := 0
var life: LifeSounds # 발소리와 새, 짐승 (#42)
var bus_out := 0
var bus_in := 0
var lp_out: AudioEffectLowPassFilter
var lp_in: AudioEffectLowPassFilter

func setup(m: Node3D) -> void:
	main = m
	world = m.world
	rng.randomize()
	bus_world = _bus("World", "Master")
	bus_out = _bus("Outside", "World")
	bus_in = _bus("Hearth", "World")
	lp_out = AudioEffectLowPassFilter.new()
	lp_in = AudioEffectLowPassFilter.new()
	for l in [lp_out, lp_in]: l.resonance = 0.4
	AudioServer.add_bus_effect(bus_out, lp_out)
	AudioServer.add_bus_effect(bus_in, lp_in)
	_find_shore()
	for q in world.terrain.get("stream", []): stream_pts.append(Vector3(q[0], q[2], q[1]))
	p_wind = AudioStreamPlayer.new()
	p_wind.stream = _load("wind", true)
	p_wind.bus = "Outside"
	add_child(p_wind)
	for i in 2: p_gust.append(_p3("gust", 9.0, 90.0))
	p_shore = _p3("shore", 9.0, 130.0)
	p_brook = _p3("brook", 4.5, 60.0)
	p_brook.attenuation_filter_cutoff_hz = 12000.0
	p_falls = _p3("falls", 1.0, 0.0)
	p_falls.attenuation_model = AudioStreamPlayer3D.ATTENUATION_DISABLED
	p_falls.attenuation_filter_cutoff_hz = 1800.0
	p_falls.attenuation_filter_db = -9.0
	p_falls.position = FALLS
	p_fire = _p3("fire", 3.2, 34.0)
	p_fire.bus = "Hearth"
	p_fire.attenuation_filter_cutoff_hz = 20500.0
	var hr: Array = world.house_info.get("hearth", [])
	if hr.size() >= 2: p_fire.position = world.house_tf * Vector3(hr[0], 0.5, hr[1])
	p_torch = _p3("fire", 1.3, 16.0)
	p_torch.pitch_scale = 1.18
	for i in 7: swashes.append(_load("swash%d" % i, false))
	for i in 10: voices.append(_p3("", 4.0, 60.0))
	life = LifeSounds.new()
	add_child(life)
	life.setup(self)
	set_on(on, true)

func _bus(name: String, to: String) -> int:
	var i := AudioServer.get_bus_index(name)
	if i < 0:
		i = AudioServer.bus_count
		AudioServer.add_bus(i)
		AudioServer.set_bus_name(i, name)
	AudioServer.set_bus_send(i, to)
	return i

func _load(name: String, loop: bool) -> AudioStream:
	var s: AudioStream = load(DIR + name + ".ogg")
	if s is AudioStreamOggVorbis: s.loop = loop
	return s

func _p3(name: String, unit: float, far: float) -> AudioStreamPlayer3D:
	var p := AudioStreamPlayer3D.new()
	if name != "": p.stream = _load(name, true)
	p.unit_size = unit
	p.max_distance = far
	p.max_db = 0.0
	p.bus = "Outside"
	add_child(p)
	return p

# 물가의 선: x마다 땅이 물 아래로 내려가는 첫 자리를 찾는다 (농장은 북쪽 물가에 있어서 남쪽이 물이다)
func _find_shore() -> void:
	var z0 := -20.0
	for i in 140:
		var x := -90.0 + i * 2.0
		var z := z0
		if world.height(x, z) < 0.0:
			while z > -66.0 and world.height(x, z) < 0.0: z -= 1.0
		else:
			while z < 56.0 and world.height(x, z) >= 0.0: z += 1.0
		if z <= -66.0 or z >= 56.0: continue
		shore_line.append(Vector2(x, z))
		z0 = z - 3.0
	var run := STATION
	for i in shore_line.size():
		if i > 0: run += shore_line[i].distance_to(shore_line[i - 1])
		if run >= STATION:
			run = 0.0
			stations.append({"p": shore_line[i], "ph": -1.0})

func set_on(v: bool, snap := false) -> void:
	on = v
	if snap: level = 1.0 if on else 0.0
	if on and not p_wind.playing:
		for p in [p_wind, p_shore, p_brook, p_falls, p_fire, p_torch] + p_gust: p.play(rng.randf() * p.stream.get_length())

func _stop() -> void:
	for p in [p_wind, p_shore, p_brook, p_falls, p_fire, p_torch] + p_gust + voices: p.stop()
	life.stop()

static func db(k: float) -> float:
	return linear_to_db(maxf(k, 0.0001))

func _na(u: float, v: float) -> float: # noise_a를 셰이더처럼 읽는다 (r)
	if _noise == null:
		_noise = world.noise_a.get_image()
		if _noise == null: return 0.5
	var n := _noise.get_width()
	return _noise.get_pixel(posmod(int(floor(u * n)), n), posmod(int(floor(v * n)), n)).r

# 앞머리가 듣는 자리를 지나간 뒤의 거리 (m). 다가오는 동안은 0보다 작다
func gust_passed(g: Dictionary, at: Vector2) -> float:
	var wd := World.WIND_DIR
	var q := Vector2(at.dot(wd), at.dot(Vector2(-wd.y, wd.x)))
	return float(g.s) + (_na(q.y * 0.0075 + g.seed, 0.31 + g.seed) - 0.5) * 26.0 - q.x

func _process(dt: float) -> void:
	clock = fmod(clock + dt, 3600.0)
	if main == null: return
	level = move_toward(level, 1.0 if on else 0.0, dt * 2.2)
	AudioServer.set_bus_volume_db(bus_world, db(level * level))
	if level <= 0.0:
		if p_wind.playing: _stop()
		return
	var ear := main.camera.global_position as Vector3
	var at := Vector2(ear.x, ear.z)
	var inside: float = main.indoor_k
	var winter: bool = world.season == "winter"
	# 벽: 집 안에서는 바깥이, 밖에서는 화덕이 먹먹하다
	AudioServer.set_bus_effect_enabled(bus_out, 0, inside > 0.01)
	lp_out.cutoff_hz = lerpf(20000.0, 620.0, pow(inside, 0.35))
	AudioServer.set_bus_volume_db(bus_out, -14.0 * inside)
	AudioServer.set_bus_effect_enabled(bus_in, 0, inside < 0.99)
	lp_in.cutoff_hz = lerpf(900.0, 20000.0, pow(inside, 3.0))
	AudioServer.set_bus_volume_db(bus_in, lerpf(-9.0, 0.0, inside))
	# 바람
	var here := 0.0
	for i in 2:
		var g: Dictionary = world.gusts[i]
		var k := 0.0
		if not g.is_empty():
			var d := gust_passed(g, at)
			k = float(g.k) * smoothstep(0.0, 2.5, float(g.t)) * (1.0 - smoothstep(World.GUST_LIFE - 6.0, World.GUST_LIFE, float(g.t)))
			if d > 0.0: here = maxf(here, k * smoothstep(0.0, 4.5, d) * exp(-maxf(d - 5.0, 0.0) / 11.0))
			# 소리는 앞머리의 바로 뒤, 풀이 가장 눕는 자리에서 난다. 머리 위로 조금 띄워서 지나갈 때 좌우가 확 바뀌지 않는다
			var o := World.WIND_DIR * (d - 5.0)
			p_gust[i].position = ear + Vector3(o.x, 5.0, o.y)
		p_gust[i].volume_db = lerpf(p_gust[i].volume_db, db(k * k * 1.25), 1.0 - exp(-dt * 6.0)) if k > 0.0 else move_toward(p_gust[i].volume_db, -80.0, dt * 40.0)
	p_wind.volume_db = -18.0 + 15.0 * here # 잔잔할 때에는 거의 들리지 않는다
	# 물
	_scan -= dt
	if _scan <= 0.0:
		_scan = 0.12
		var a := _nearest2(at)
		var y := clampf(1.0 - exp(-0.12 * 3.0), 0.0, 1.0)
		p_shore.position = p_shore.position.lerp(Vector3(a.x, 0.1, a.y), y) if p_shore.position != Vector3.ZERO else Vector3(a.x, 0.1, a.y)
		var b := _nearest3(ear)
		p_brook.position = p_brook.position.lerp(b, y) if p_brook.position != Vector3.ZERO else b
		_swash(at, winter)
	p_shore.volume_db = -16.0 if winter else -12.0 # 물결 사이의 조용함이 살아 있게, 바닥 소리는 아주 작게
	p_brook.volume_db = -5.0 if winter else 1.5
	# 폭포는 물가로 나가야 물 위로 건너온다. 마당에서는 비탈과 나무에 가려 들리지 않는다
	var near := 1.0 - smoothstep(6.0, 48.0, at.distance_to(Vector2(p_shore.position.x, p_shore.position.z)))
	p_falls.volume_db = (-24.0 if winter else -19.0) + db(near)
	p_fire.volume_db = 1.0
	var tl: float = world.dusk.lit if world.dusk != null else 0.0
	if tl > 0.0:
		for l in world.dusk.torches:
			if l.position.distance_squared_to(ear) < p_torch.position.distance_squared_to(ear): p_torch.position = l.position
	p_torch.volume_db = db(tl) - 3.0

func _nearest2(p: Vector2) -> Vector2:
	var best := Vector2.ZERO
	var bd := INF
	for q in shore_line:
		var d := p.distance_squared_to(q)
		if d < bd:
			bd = d
			best = q
	return best

func _nearest3(p: Vector3) -> Vector3:
	var best := Vector3.ZERO
	var bd := INF
	for q in stream_pts:
		var d := p.distance_squared_to(q)
		if d < bd:
			bd = d
			best = q
	return best

# 자리마다 물결이 밀려오기 시작하는 때에 소리 하나를 낸다
func _swash(at: Vector2, winter: bool) -> void:
	for s in stations:
		var p: Vector2 = s.p
		if p.distance_to(at) > HEAR:
			s.ph = -1.0
			continue
		var ph := fposmod(clock / SWASH_T + p.x * 0.021 + _na(p.x * 0.012, p.y * 0.012) * 1.3, 1.0)
		if s.ph > 0.6 and ph < 0.4 and not winter:
			# 아직 울리는 소리를 끊으면 뚝 끊긴 자리가 들린다. 쉬는 목소리를 찾고, 없으면 이 물결은 바닥 소리에 맡긴다
			var v: AudioStreamPlayer3D = null
			for q in voices:
				if not q.playing: v = q
			if v == null: continue
			v.stream = swashes[rng.randi() % swashes.size()]
			v.position = Vector3(p.x, 0.1, p.y)
			var amp := 0.35 + 1.3 * _na(p.x * 0.045 + 0.3, p.y * 0.045 + 0.3)
			v.volume_db = -3.0 + 20.0 * log(amp) / log(10.0) + rng.randf_range(-1.5, 1.5)
			v.pitch_scale = rng.randf_range(0.93, 1.07)
			v.play(ph * SWASH_T)
		s.ph = ph
