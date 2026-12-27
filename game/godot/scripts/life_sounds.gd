extends Node
# 발소리와 새, 양, 돼지의 소리 (#42, Claude가 정한 결정). 소리는 pipeline/sound/make_life.py가 실제 녹음에서 하나씩 잘라 만든다.
#
# - 발소리: 발의 뼈에 붙인 발꿈치와 발끝의 점이 땅에 닿는 때에 낸다(hero.gd의 stepped). 밟은 자리의 땅으로 소리를 고른다.
# - 새: 한 마리가 한 나무에 앉아 같은 무리의 노래를 몇 번 부르고 쉰다. 아침에 가장 잦고, 밤에는 울지 않고, 겨울에는 드물다.
# - 양과 돼지: 실제로 있는 짐승의 자리에서 가끔 난다. 양은 다른 양이 대답하기도 한다.
# 고르게 되풀이되면 어색하므로, 때는 모두 고르지 않은 간격으로 뽑고 같은 파일을 잇달아 쓰지 않는다.
class_name LifeSounds

const DIR := "res://assets/sound/"
const COUNT := {"step_grass": 6, "step_path": 6, "step_gravel": 7, "step_wood": 6, "step_water": 5, "step_snow": 5, "bird": 14, "sheep": 6, "pig": 6}
const STEP_DB := {"grass": -14.0, "path": -13.0, "gravel": -11.5, "wood": -12.0, "water": -10.0, "snow": -12.0}
const SONGS := [[0, 5, 7, 9, 11, 13], [2, 8, 10], [3, 4], [1, 6, 12]] # 음높이가 비슷한 울음끼리 묶었다: 한 마리의 노래다
const BIRD_SEASON := {"summer": 1.0, "autumn": 0.55, "winter": 0.18, "spring": 1.7}

var sound: Soundscape
var world: World
var clips := {}
var last := {}
var feet: Array[AudioStreamPlayer] = [] # 자리가 있는 소리는 다음 물리 단계까지 기다렸다가 시작해서 한 프레임 늦는다. 발은 늘 화면의 가운데에 있어 자리가 필요 없다
var voices: Array[AudioStreamPlayer3D] = []
var near_feet: Array[AudioStreamPlayer3D] = []
var rng := RandomNumberGenerator.new()
var perches := PackedVector3Array()
var singer := {}       # {pos, song, left, next, pitch}
var singers: Array[Dictionary] = []
var bird_wait := 4.0
var wait := {"sheep": 9.0, "pig": 5.0}
var reply := {}
var sun := {}
var _slow := 0.0
var log_steps: Array = [] # 시험에서만 쓴다: 닿은 때와 땅
var log_calls: Array = [] # 시험: 새와 짐승이 운 때, 종류, 듣는 자리까지의 거리
var keep_log := false
var clock: AudioEffectCapture = null # 시험에서 소리의 시계를 읽는다
var quiet_animals := false # 시험에서 발소리만 잴 때

func setup(s: Soundscape) -> void:
	sound = s
	world = s.world
	rng.randomize()
	for n in COUNT:
		var a: Array[AudioStream] = []
		for i in COUNT[n]: a.append(load(DIR + "%s_%d.ogg" % [n, i]))
		clips[n] = a
		last[n] = -1
	for i in 6:
		var p := AudioStreamPlayer.new()
		p.bus = "World" # 발은 듣는 사람과 같은 쪽에 있어서 벽에 먹먹해지지 않는다
		add_child(p)
		feet.append(p)
	for i in 6: voices.append(sound._p3("", 6.0, 110.0))
	for t in world.terrain.get("trees", []): perches.append(Vector3(t[0], world.height(t[0], t[1]) + rng.randf_range(5.0, 8.0), t[1]))
	sound.main.hero.stepped.connect(_on_step)
	for i in 3: # 식구의 발소리는 그 자리에서 난다 (#46)
		var p := sound._p3("", 3.6, 32.0)
		p.name = "PersonStep%d" % i
		near_feet.append(p)
	if world.people:
		world.people.stepped.connect(_on_person)

func pick(n: String) -> AudioStream:
	var a: Array = clips[n]
	var i := rng.randi() % a.size()
	if i == last[n]: i = (i + 1 + rng.randi() % (a.size() - 1)) % a.size()
	last[n] = i
	return a[i]

func _free(pool: Array):
	for p in pool:
		if not p.playing: return p
	return null

const CHUNK := 1024.0 / 44100.0 # 소리를 섞는 묶음의 길이(초): 내라고 한 소리는 다음 묶음부터 난다

# 기기가 소리를 내보내는 데 걸리는 시간(초). 안드로이드의 Godot은 이 값을 알려 주지 않는다(0). 묶음 둘을 줄 세워 내보내므로
# (audio_driver_opensl.cpp) 46 ms에, 기기의 몫을 어림한 10 ms를 더한다
func out_delay() -> float:
	var l := AudioServer.get_output_latency()
	return CHUNK * 2.0 + 0.010 if l <= 0.0 and OS.has_feature("android") else l

# ---------------------------------------------------------------- 발
func _on_step(part: String, at: Vector3, run: float) -> void:
	var first := part == "heel"
	if keep_log: log_steps.append([Time.get_ticks_usec(), part, world.ground_kind(at), run, first, clock.get_pushed_frames() / AudioServer.get_mix_rate() if clock else 0.0, AudioServer.get_time_since_last_mix()])
	if sound.level <= 0.0: return
	var p: AudioStreamPlayer = _free(feet)
	if p == null: p = feet[0]
	var kind := world.ground_kind(at)
	p.stream = pick("step_" + kind)
	# 먼저 닿는 쪽이 무게를 받는다. 뒤이어 닿는 쪽은 작고 가볍다
	p.volume_db = float(STEP_DB[kind]) + 4.5 * run + (0.0 if first else (-9.0 if part == "settle" else lerpf(-14.0, -11.0, run))) + rng.randf_range(-1.6, 1.2)
	p.pitch_scale = (1.0 if first else 1.16) * lerpf(1.0, 0.95, run) * rng.randf_range(0.94, 1.06)
	p.play()

# 식구의 발소리. 주인공보다 가볍고 부드럽다. 멀어지면 작아지고, 벽을 사이에 두면 먹먹해진다 (#46)
func _on_person(p: Dictionary, part: String, at: Vector3) -> void:
	if keep_log: log_steps.append([Time.get_ticks_usec(), p.who + "-" + part, world.ground_kind(at), 0.0, part == "heel", 0.0, 0.0])
	if sound.level <= 0.0 or at.distance_to(sound.ear) > 30.0: return
	var v: AudioStreamPlayer3D = _free(near_feet)
	if v == null: v = near_feet[0]
	var kind := world.ground_kind(at)
	var near: bool = world.indoors(sound.ear.x, sound.ear.z) == bool(p.inside)
	v.bus = "World" if near else ("Hearth" if p.inside else "Outside")
	v.stream = pick("step_" + kind)
	v.position = at
	v.volume_db = float(STEP_DB[kind]) - 4.0 + (0.0 if part == "heel" else -12.0) + rng.randf_range(-1.6, 1.0)
	v.pitch_scale = (1.10 if part == "heel" else 1.24) * rng.randf_range(0.95, 1.05)
	v.play()

# 추나 물고기가 물을 치는 소리 (#62). 물가를 걷는 발소리의 녹음을 높이고 줄여서 쓴다. 배의 소리는 #63에서 따로 만든다
func plop(at: Vector3, k: float) -> void:
	if sound.level <= 0.0: return
	var v: AudioStreamPlayer3D = _free(near_feet)
	if v == null: return
	v.bus = "World"
	v.stream = pick("step_water")
	v.position = at
	v.volume_db = float(STEP_DB["water"]) + lerpf(-13.0, 1.0, clampf(k, 0.0, 1.2) / 1.2) + rng.randf_range(-1.5, 1.0)
	v.pitch_scale = lerpf(1.55, 0.95, clampf(k, 0.0, 1.2) / 1.2) * rng.randf_range(0.94, 1.06)
	v.play()

# ---------------------------------------------------------------- 새, 양, 돼지
func _gap(mean: float) -> float: # 고르지 않은 간격: 짧을 때도, 아주 길 때도 있다
	return mean * clampf(-log(maxf(rng.randf(), 1e-4)), 0.25, 3.0)

# 새가 우는 잦기 (낮은 1): 해가 뜰 무렵에 가장 잦고, 해가 지면 그친다
func bird_rate() -> float:
	if sun.is_empty(): return 0.0
	var p: float = sun.p
	var k := smoothstep(-0.55, -0.15, p) # 어스름에 시작하고 그친다
	if sun.am: k *= 1.0 + 2.6 * (1.0 - smoothstep(0.1, 0.9, p))
	return k * float(BIRD_SEASON[world.season]) * (1.0 if world.mood == "sun" else 0.7)

func _process(dt: float) -> void:
	if sound == null or sound.level <= 0.0: return
	_slow -= dt
	if _slow <= 0.0:
		_slow = 1.0
		sound.main.hero.lead = clampf(out_delay() + 0.5 * CHUNK, 0.0, 0.09) # 블루투스처럼 아주 늦으면 맞출 수 없으므로 90 ms까지만 앞선다
		if world.people: world.people.lead = sound.main.hero.lead
		sun = Daylight.sun_at(world.clock, world.season, world.mood_base(world.mood).sun_rot)
	if quiet_animals: return
	_birds(dt)
	_animals(dt)

func _birds(dt: float) -> void:
	var rate := bird_rate()
	bird_wait -= dt * rate
	if bird_wait <= 0.0:
		bird_wait = _gap(13.0)
		if singers.size() < 3: _sit()
	for s in singers.duplicate():
		s.next -= dt
		if s.next > 0.0: continue
		var v: AudioStreamPlayer3D = _free(voices)
		if v != null:
			var song: Array = SONGS[s.song]
			v.stream = clips["bird"][song[rng.randi() % song.size()]]
			v.position = s.pos
			v.unit_size = 7.0
			v.volume_db = -8.0 + rng.randf_range(-2.0, 1.0)
			v.pitch_scale = float(s.pitch) * rng.randf_range(0.985, 1.015)
			v.play()
			if keep_log: log_calls.append([Time.get_ticks_usec(), "bird", (s.pos as Vector3).distance_to(sound.ear)])
		s.left -= 1
		s.next = rng.randf_range(4.5, 11.0)
		if s.left <= 0: singers.erase(s)

# 주인공에게서 12~60 m 떨어진 나무에 한 마리가 앉는다
func _sit() -> void:
	var ear: Vector3 = sound.ear
	var near := []
	for q in perches:
		var d := q.distance_to(ear)
		if d > 12.0 and d < 60.0: near.append(q)
	var at: Vector3
	if near.is_empty():
		var a := rng.randf() * TAU
		at = ear + Vector3(cos(a) * 38.0, 6.0, sin(a) * 38.0)
		if world.height(at.x, at.z) < 0.0: at.z -= 60.0 # 물 위에는 앉을 나무가 없다
	else: at = near[rng.randi() % near.size()]
	singers.append({"pos": at, "song": rng.randi() % SONGS.size(), "left": rng.randi_range(2, 5), "next": 0.1, "pitch": rng.randf_range(0.96, 1.05)})

func _animals(dt: float) -> void:
	var ear: Vector3 = sound.ear
	var night := 1.0 if sun.is_empty() else smoothstep(-0.7, -0.1, float(sun.p))
	for kind in wait:
		# 가까이 있으면 자주, 멀면 드물게 들린다: 방목지에서는 평균 13초, 마당에서는 1분쯤에 한 번 운다
		wait[kind] -= dt * lerpf(0.12, 1.0, night) * lerpf(2.0, 0.25, smoothstep(8.0, 45.0 if kind == "sheep" else 28.0, _nearest(kind, ear)))
		if wait[kind] > 0.0: continue
		wait[kind] = _gap(26.0 if kind == "sheep" else 20.0)
		var a := _someone(kind, ear, 75.0 if kind == "sheep" else 32.0, null)
		if a.is_empty(): continue
		_call(kind, a)
		if kind == "sheep" and rng.randf() < 0.45: reply = {"t": rng.randf_range(1.4, 3.4), "from": a}
		if kind == "pig" and rng.randf() < 0.5: wait[kind] = rng.randf_range(0.7, 1.6)
	if not reply.is_empty():
		reply.t -= dt
		if reply.t <= 0.0:
			var b := _someone("sheep", ear, 80.0, reply.from)
			reply = {}
			if not b.is_empty(): _call("sheep", b)

func _nearest(kind: String, ear: Vector3) -> float:
	var d := 1e4
	for a in world.animals.list:
		if a.kind == kind: d = minf(d, (a.node as Node3D).position.distance_to(ear))
	return d

func _someone(kind: String, ear: Vector3, far: float, but) -> Dictionary:
	var c := []
	for a in world.animals.list:
		if a.kind == kind and a != but and (a.node as Node3D).position.distance_to(ear) < far: c.append(a)
	return c[rng.randi() % c.size()] if not c.is_empty() else {}

func _call(kind: String, a: Dictionary) -> void:
	var v: AudioStreamPlayer3D = _free(voices)
	if v == null: return
	v.stream = pick(kind)
	v.position = (a.node as Node3D).position + Vector3(0, 0.6, 0)
	v.unit_size = 6.5 if kind == "sheep" else 3.0
	v.volume_db = (-9.0 if kind == "sheep" else -5.0) + rng.randf_range(-2.0, 1.0)
	# 작은 짐승일수록 목소리가 높다. 새끼 양은 확실히 높다
	v.pitch_scale = (1.32 if a.mother >= 0 else clampf(1.0 + (1.0 - float(a.scale)) * 0.5, 0.9, 1.12)) * rng.randf_range(0.97, 1.03)
	v.play()
	if keep_log: log_calls.append([Time.get_ticks_usec(), kind, v.position.distance_to(sound.ear)])

func stop() -> void:
	for p in feet: p.stop()
	for p in voices + near_feet: p.stop()
	singers.clear()
	reply = {}
