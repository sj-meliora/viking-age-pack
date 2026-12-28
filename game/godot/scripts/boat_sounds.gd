class_name BoatSounds
extends Node
# 배의 소리 (#63, Claude가 정한 결정). 소리는 pipeline/sound/make_boat.py가 실제 녹음에서 하나씩 잘라 만든다.
# - 젓는 소리는 노의 날이 물에 드는 때에, 떨어지는 물은 날이 나오는 때에 그 자리에서 난다. 살살 저으면 작다.
# - 노걸이의 삐걱임은 당길 때마다 나지 않는다. 고르게 되풀이되면 녹음을 튼 것으로 들린다.
# - 뱃전의 잔물결은 가끔 하나씩 난다. 바람이 세면 잦고 크다. 매여 있는 배 곁에 서도 들린다.
# - 바람이 세면 둘레의 물결도 작게 들린다. 뱃전의 소리만 있으면 조용한 가운데 툭툭 치는 소리로 들렸다.
# - 돛은 바람을 잃거나 줄을 늦췄을 때, 올리고 내릴 때에만 펄럭인다 (#79). 바람을 잘 받은 돛은 조용하고, 가끔 줄이 삐걱인다.
# - 새 떼는 우는 자리에서 들린다 (#80). 350 m쯤부터 작게 들리기 시작해서, 귀로도 고기 떼가 있는 쪽을 안다. 밤에는 새가 쉬므로 조용하다.
# - 비는 굵은 방울과 쏟아지는 비를 세기에 따라 섞는다 (sea_weather.gd). 돌풍을 따라 조금씩 커지고 작아진다.
# - 이물이 물을 가르는 소리는 개울의 녹음을 높여 쓰고, 배가 빠를 때에만 들린다. 바탕의 잡음을 늘 깔지 않는다.

const DIR := "res://assets/sound/"
const COUNT := {"oar_stroke": 6, "oar_creak": 3, "oar_back": 1, "oar_drip": 4, "hull_lap": 6, "splash": 3, "swash": 7, "step_wood": 6, "step_water": 5, "sail_flap": 4, "gull": 6}
const STROKE_DB := -11.0
const CREAK_DB := -21.0
const DRIP_DB := -21.0
const LAP_DB := Vector2(-24.0, -15.0) # 잔잔할 때와 바람이 셀 때
const LAP_GAP := Vector2(3.6, 1.3)    # 잔물결 사이의 평균 시간(초)
const SEA_DB := -17.0  # 바람이 셀 때 둘레에서 이는 물결 하나
const BOW_DB := -19.0 # 2 m/s로 갈 때
const FLAP_DB := -13.0 # 돛이 다 펄럭일 때
const STRAIN_DB := -25.0 # 팽팽한 줄과 돛대
const GULL_DB := -16.0 # 60 m에서 집의 새소리보다 조금 크다
const RAIN_DB := Vector2(-13.0, -4.0) # 약한 비의 방울과 강한 비의 쏟아지는 소리
const GULL_UNIT := 70.0 # 이 거리까지는 크기가 거의 줄지 않는다(m). 떼가 36 m 안팎으로 흩어져 있어서 한 점에서 나는 소리와 다르다
const GULL_FAR := 700.0
const GULL_GAP := Vector2(2.6, 4.2) # 울음 사이의 평균 시간(초): 떼 곁에서와 400 m 밖에서
const NEAR := 13.0 # 매인 배의 잔물결이 들리는 거리(m)

var sound: Soundscape
var ride: BoatRide
var clips := {}
var last := {}
var pool: Array[AudioStreamPlayer3D] = []
var bow: AudioStreamPlayer3D
var gulls: Array[AudioStreamPlayer3D] = []
var rain: Array[AudioStreamPlayer] = [] # 방울, 쏟아지는 비
var cry := 1.0
var rng := RandomNumberGenerator.new()
var lap := 2.0
var sea := 1.0
var cloth := 0.5
var strain := 3.0
var _yard := 0.0
var notes := [] # 시험: [배를 탄 뒤의 시간, 종류, 크기]
var keep_log := false

func setup(s: Soundscape, r: BoatRide) -> void:
	sound = s
	ride = r
	rng.randomize()
	for n in COUNT:
		var a: Array[AudioStream] = []
		for i in COUNT[n]: a.append(load(DIR + ("%s%d.ogg" if n == "swash" else "%s_%d.ogg") % [n, i]))
		clips[n] = a
		last[n] = -1
	for i in 10: pool.append(sound._p3("", 3.2, 40.0))
	bow = sound._p3("brook", 3.0, 40.0)
	for i in 4:
		var g := sound._p3("", GULL_UNIT, GULL_FAR)
		g.attenuation_filter_cutoff_hz = 3500.0 # 멀수록 높은 소리부터 줄어든다
		g.attenuation_filter_db = -14.0
		gulls.append(g)
	for p in pool + gulls + [bow]: p.bus = "World"
	for n in ["rain_drops", "rain_pour"]:
		var w := AudioStreamPlayer.new()
		w.stream = sound._load(n, true)
		w.bus = "World"
		w.volume_db = -60.0
		add_child(w)
		rain.append(w)

func play(n: String, at: Vector3, db: float, pitch := 1.0) -> void:
	if keep_log: notes.append([snappedf(ride.settle, 0.01), n, snappedf(db, 0.1)])
	if sound.level <= 0.0: return
	var v: AudioStreamPlayer3D = null
	for p in pool:
		if not p.playing: v = p
	if v == null: return # 모두 울리고 있으면 새로 내지 않는다. 끊고 새로 내면 툭 끊긴 자리가 들린다
	v.stream = _next(n)
	v.position = at
	v.volume_db = db + rng.randf_range(-1.5, 1.0)
	v.pitch_scale = pitch * rng.randf_range(0.95, 1.05)
	v.play()

# 바로 앞에 낸 것과 다른 파일을 고른다
func _next(n: String) -> AudioStream:
	var a: Array = clips[n]
	var i := rng.randi() % a.size()
	if i == last[n]: i = (i + 1) % a.size()
	last[n] = i
	return a[i]

# 날이 물에 들었다. k는 젓는 세기(0~1), quick은 젓는 박자(1이면 끝까지 밀 때)
func dip(i: int, blade: Vector3, k: float, quick: float) -> void:
	if k < 0.08: return
	play("oar_stroke", blade, STROKE_DB + linear_to_db(clampf(k, 0.15, 1.0)) * 0.8, lerpf(0.92, 1.08, clampf(quick, 0.0, 1.2)))
	if rng.randf() < 0.28 + 0.22 * k: # 노 하나마다 뽑으므로, 끝까지 저으면 세 번에 두 번쯤 어느 한쪽이 삐걱인다
		play("oar_creak", ride.row.lock_at(i), CREAK_DB + linear_to_db(clampf(k, 0.2, 1.0)) * 0.6)

# 날이 물에서 나왔다
func rise(i: int, blade: Vector3, k: float) -> void:
	if k < 0.08: return
	play("oar_drip", blade, DRIP_DB + linear_to_db(clampf(k, 0.2, 1.0)) * 0.6, 1.1)
	if rng.randf() < 0.18: play("oar_back", ride.row.lock_at(i), CREAK_DB - 3.0)

# 추나 물고기가 물을 친다 (#62). k는 0~1.2: 추는 작고 물고기는 크다
func plop(at: Vector3, k: float) -> void:
	k = clampf(k, 0.0, 1.2) / 1.2
	if k < 0.45: play("step_water", at, lerpf(-23.0, -13.0, k / 0.45), lerpf(1.55, 1.25, k / 0.45))
	else: play("splash", at, lerpf(-15.0, -8.0, (k - 0.45) / 0.55), lerpf(1.18, 0.96, (k - 0.45) / 0.55))

# 물고기가 널빤지에 놓인다
func thump(at: Vector3) -> void:
	play("step_wood", at, -15.0, 0.92)

# 큰 파도를 뱃머리로 들이받는다: 무겁게 낮춘 물소리와, 뒤따라 쏟아지는 물결. k는 0~1
func slam(at: Vector3, k: float) -> void:
	play("splash", at, lerpf(-12.0, -5.0, k), 0.62)
	play("hull_lap", at, lerpf(-14.0, -8.0, k), 0.60)
	play("swash", at, lerpf(-14.0, -8.0, k), 0.92)

func _rain(dt: float) -> void:
	var s: Sea = ride.main.sea
	var k: float = s.wx.rain if s != null and s.on and s.wx != null and sound.level > 0.0 else 0.0
	var sway := 2.5 * (s.breeze - s.wx.air) / maxf(s.wx.swing, 0.05) * smoothstep(0.4, 1.0, k) if k > 0.0 else 0.0
	for i in 2:
		var p := rain[i]
		var loud := smoothstep(0.0, 0.35, k) if i == 0 else smoothstep(0.35, 1.0, k)
		var want := (RAIN_DB.x + 3.0 * k if i == 0 else RAIN_DB.y) + sway + linear_to_db(maxf(loud, 0.001))
		if loud > 0.01 and not p.playing: p.play(rng.randf() * p.stream.get_length())
		p.volume_db = lerpf(p.volume_db, maxf(want, -60.0), 1.0 - exp(-dt * 1.6))
		if p.playing and loud <= 0.01 and p.volume_db < -50.0: p.stop()

func step(dt: float) -> void:
	_rain(dt)
	if ride.yard == null or ride.yard.boats.is_empty(): return
	var tf: Transform3D = ride.yard.boats[0][0].transform
	var on := ride.phase == "go" or ride.phase == "out"
	var pace: float = absf(ride.v) / sqrt(ride.boost) # 과장한 빠르기를 다 따르면 노를 살살 저어도 물소리가 가장 크다
	var wash := smoothstep(0.35, 2.0, pace) * lerpf(1.0, 1.35, smoothstep(2.0, 4.2, pace)) if on else 0.0
	if wash > 0.01 and sound.level > 0.0:
		if not bow.playing: bow.play(rng.randf() * bow.stream.get_length())
		bow.position = tf * Vector3(0, 0.1, 2.2 * signf(ride.v))
		bow.pitch_scale = 1.22
		bow.volume_db = lerpf(bow.volume_db, BOW_DB + linear_to_db(wash), 1.0 - exp(-dt * 3.0))
	elif bow.playing:
		bow.volume_db = move_toward(bow.volume_db, -60.0, dt * 24.0)
		if bow.volume_db <= -59.0: bow.stop()
	else: bow.volume_db = -50.0
	if not on and sound.ear.distance_to(tf.origin) > NEAR: return
	var c: float = minf(ride.main.sea.breeze, 1.3) if ride.main.sea.on else 0.0
	sea -= dt * smoothstep(0.1, 0.5, c)
	if on and sea <= 0.0:
		sea = rng.randf_range(1.6, 3.4)
		var a := rng.randf() * TAU
		play("swash", tf.origin + Vector3(cos(a), 0, sin(a)) * rng.randf_range(4.0, 9.0), SEA_DB - 9.0 * (1.0 - c), rng.randf_range(1.10, 1.30))
	_gulls(dt)
	_sail(dt, tf)
	lap -= dt
	if lap > 0.0: return
	lap = lerpf(LAP_GAP.x, LAP_GAP.y, c) * clampf(-log(maxf(rng.randf(), 1e-4)), 0.35, 2.4)
	var z := rng.randf_range(-2.2, 2.4)
	var side := -1.0 if rng.randf() < 0.62 else 1.0 # 바람이 오는 쪽의 뱃전에 더 자주 친다
	if tf.basis.x.dot(Vector3(World.WIND_DIR.x, 0, World.WIND_DIR.y)) < 0.0: side = -side
	play("hull_lap", tf * Vector3(side * 0.8 * (1.0 - absf(z) / 4.0), 0.05, z), lerpf(LAP_DB.x, LAP_DB.y, c) + rng.randf_range(-2.0, 2.0), rng.randf_range(0.88, 1.08))

# 새 떼의 울음 (#80). 가장 가까운 떼에서 난다. 새가 높낮이와 자리를 달리해 돌므로, 울 때마다 떼 안의 다른 자리를 고른다
func _gulls(dt: float) -> void:
	if ride.main.sea == null or not ride.main.sea.on or ride.main.sea.flock == null: return
	var f: Flock = ride.main.sea.flock
	cry -= dt
	if cry > 0.0 or f.sites.is_empty(): return
	var best := Vector2.ZERO
	var d := INF
	for b in f.sites:
		var c := Vector2(b[0], b[1])
		if c.distance_to(ride.at) < d:
			d = c.distance_to(ride.at)
			best = c
	cry = lerpf(GULL_GAP.x, GULL_GAP.y, smoothstep(80.0, 400.0, d)) * clampf(-log(maxf(rng.randf(), 1e-4)), 0.25, 2.6)
	if d > GULL_FAR * 0.85 or rng.randf() > sound.world.birds_awake: return
	var o := Vector2.from_angle(rng.randf() * TAU) * Flock.SPREAD * sqrt(rng.randf())
	var at := Vector3(best.x + o.x, rng.randf_range(7.0, 32.0), best.y + o.y)
	if keep_log: notes.append([snappedf(ride.settle, 0.01), "gull", snappedf(d, 1.0)])
	if sound.level <= 0.0: return
	for p in gulls:
		if p.playing: continue
		p.stream = _next("gull")
		p.position = at
		p.volume_db = GULL_DB + rng.randf_range(-3.0, 1.0)
		p.pitch_scale = rng.randf_range(0.94, 1.08)
		p.play()
		return

# 돛과 줄 (#79). 펄럭이는 정도(luff)를 따라 하나씩 울리고, 올리고 내리는 동안에는 활대의 줄이 삐걱인다
func _sail(dt: float, tf: Transform3D) -> void:
	var r: Sailing = ride.rig
	if r == null or not r.on(): return
	var at: Vector3 = tf * (Sailing.MAST + Vector3(0, 2.3, 0.2))
	var moving := r.hoist > 0.02 and r.hoist < r._full() - 0.05 # 센 바람에서는 돛을 줄여 올린다
	var k := clampf(maxf(r.luff, 0.75 if moving else 0.0), 0.0, 1.0) * r.spread()
	cloth -= dt * smoothstep(0.15, 0.5, k)
	if cloth <= 0.0:
		cloth = rng.randf_range(0.75, 1.7)
		play("sail_flap", at, FLAP_DB + linear_to_db(clampf(k, 0.3, 1.0)), rng.randf_range(0.86, 1.06))
	strain -= dt
	if strain <= 0.0:
		strain = rng.randf_range(0.5, 0.9) if moving else rng.randf_range(4.0, 9.0)
		play("oar_creak", tf * (Sailing.MAST + Vector3(0, 0.6, 0)), STRAIN_DB + (5.0 if moving else 4.0 * absf(r.fill) - 2.0), rng.randf_range(0.68, 0.80))
	if r.phase == "leave" and _yard > 0.0: play("step_wood", tf * Sailing.LAID, -17.0, 0.72) # 활대가 가로대에 놓인다
	_yard = r.hoist
