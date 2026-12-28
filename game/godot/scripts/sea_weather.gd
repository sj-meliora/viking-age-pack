class_name SeaWeather
extends Node3D
# 원해의 궂은 날 (Claude가 정한 결정): 계절마다 다른 비와 눈, 바람, 풍랑. 날씨 버튼의 "흐림"이 원해에서는 그 계절의 궂은 날이 된다.
# - 거친 정도는 어장이 있는 베스트피오르(북위 68.0도, 동경 14.25도)의 ERA5 자료 10년 치(2010~2019)를 따랐다. 물결의 높이(유의파고)의
#   평균은 겨울 1.45 m, 가을 1.12 m, 봄 1.06 m, 여름 0.69 m다. 궂은 날은 그 계절에서 센 날(위의 1~10%)에 맞춘다 (wiki/world/sea-weather.md)
# - 봄은 약한 비, 여름은 강한 비, 겨울은 강한 바람과 눈이다(사용자가 정함). 가을의 비바람은 자료를 보고 Claude가 정했다.
# - 버튼을 누르면 하늘이 먼저 덮이고, 바람과 너울이 뒤따라 커진다. 너울이 가장 늦게 일고 가장 늦게 잔다.

# 맑은 날의 너울에 곱하는 값
const FAIR := {"summer": 0.85, "autumn": 1.12, "winter": 1.25, "spring": 1.0}
# heave 너울, breeze 바람(1이면 9 m/s), gust 바람이 오르내리는 폭, rain과 snow 내리는 양(0~1), slant 빗방울이 바람을 타는 몫, veil 시야가 닫히는 정도가 오르내리는 폭
const FOUL := {
	"spring": {"name": "약한 비", "heave": 0.72, "breeze": 0.80, "gust": 0.12, "rain": 0.38, "snow": 0.0, "slant": 0.55, "veil": 0.20},
	"summer": {"name": "강한 비", "heave": 0.72, "breeze": 1.08, "gust": 0.26, "rain": 1.0, "snow": 0.0, "slant": 0.50, "veil": 0.35},
	"autumn": {"name": "비바람", "heave": 1.60, "breeze": 1.60, "gust": 0.24, "rain": 0.72, "snow": 0.0, "slant": 0.85, "veil": 0.35},
	"winter": {"name": "눈보라", "heave": WILD_SEA, "breeze": 1.85, "gust": 0.30, "rain": 0.0, "snow": 1.0, "slant": 0.90, "veil": 0.45},
}
# 겨울 눈보라의 너울 (사용자의 결정: 자료보다 과장해서, 뱃머리로 들이받으면 놀이기구처럼 타고 넘는다)
const WILD_SEA := 4.2
# 하늘과 공기: 흐린 날의 값(world.gd의 MOODS, SEASON_MOODS)에 덮어쓴다. haze는 물높이의 공기 1 m가 가리는 정도다
const SKY := {
	"spring": {
		"zenith": Color(0.48, 0.55, 0.63), "horizon": Color(0.69, 0.74, 0.78), "horizon_power": 1.6, "cloud_cover": 0.93, "cloud_soft": 0.34, "cloud_opacity": 0.95,
		"cloud_lit": Color(0.76, 0.79, 0.82), "cloud_shade": Color(0.50, 0.55, 0.61), "sun_energy": 0.55, "sun_glow": 0.12, "shadow_opacity": 0.35,
		"sky_light": 1.55, "haze": 0.0014, "haze_color": Color(0.67, 0.72, 0.76), "fog_color": Color(0.67, 0.72, 0.76), "wisps": 0.0,
	},
	"summer": {
		"zenith": Color(0.30, 0.36, 0.42), "horizon": Color(0.53, 0.60, 0.64), "horizon_power": 1.4, "cloud_cover": 0.94, "cloud_soft": 0.26, "cloud_opacity": 1.0,
		"cloud_lit": Color(0.55, 0.60, 0.63), "cloud_shade": Color(0.29, 0.34, 0.39), "sun_energy": 0.22, "sun_glow": 0.0, "shadow_opacity": 0.2,
		"sky_light": 1.75, "haze": 0.0085, "haze_color": Color(0.51, 0.58, 0.62), "fog_color": Color(0.51, 0.58, 0.62), "wisps": 0.0,
	},
	"autumn": {
		"zenith": Color(0.28, 0.32, 0.37), "horizon": Color(0.54, 0.57, 0.58), "horizon_power": 1.7, "cloud_cover": 0.90, "cloud_soft": 0.24, "cloud_opacity": 1.0,
		"cloud_lit": Color(0.56, 0.58, 0.60), "cloud_shade": Color(0.25, 0.28, 0.32), "sun_energy": 0.25, "sun_glow": 0.0, "shadow_opacity": 0.2,
		"sky_light": 1.75, "haze": 0.0048, "haze_color": Color(0.51, 0.54, 0.56), "fog_color": Color(0.51, 0.54, 0.56), "wisps": 0.0,
	},
	"winter": {
		"zenith": Color(0.36, 0.41, 0.48), "horizon": Color(0.60, 0.64, 0.69), "horizon_power": 1.3, "cloud_cover": 0.95, "cloud_soft": 0.30, "cloud_opacity": 1.0,
		"cloud_lit": Color(0.62, 0.66, 0.71), "cloud_shade": Color(0.36, 0.41, 0.47), "sun_energy": 0.20, "sun_glow": 0.0, "shadow_opacity": 0.2,
		"sky_light": 1.45, "haze": 0.0160, "haze_color": Color(0.58, 0.62, 0.67), "fog_color": Color(0.58, 0.62, 0.67), "wisps": 0.0,
	},
}
const SKY_TIME := 6.0  # 하늘이 덮이는 시간(s)
const AIR_TIME := 9.0  # 바람과 비가 따라가는 시간(s)
const SEA_TIME := 16.0 # 너울이 따라가는 시간(s). 실제로는 여러 시간이 걸린다

var sea: Sea
var world: World
var foul := 0.0     # 바람과 비의 자리 (0 맑음 ~ 1 궂음)
var swell := 0.62   # 지금의 너울
var air := 0.72     # 지금의 바람의 가운데
var swing := 0.20   # 바람이 오르내리는 폭
var rain := 0.0
var snow := 0.0
var rough := 0.0    # 거친 정도: 0은 여느 날, 1은 겨울의 눈보라
var wild := 0.0     # 큰 파도를 타는 정도: 가을의 비바람까지는 0, 겨울 눈보라의 너울이 다 일면 1
var clock := 0.0
var drops: MultiMeshInstance3D
var sheet: MultiMeshInstance3D # 멀리 겹쳐 보이는 빗줄기와 눈발
var splash: MultiMeshInstance3D
var _drift := [Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO]
var _far := [Vector3.ZERO, Vector3.ZERO, Vector3.ZERO, Vector3.ZERO]
var _eye := Vector3.INF
var _run := Vector3.ZERO
const PACE := [0.82, 0.94, 1.06, 1.18] # 조각의 네 무리의 빠르기의 비
const DROPS := 4200
const SPLASHES := 900
const BOX := Vector3(18.0, 10.0, 18.0)
const FAR_BOX := Vector3(70.0, 30.0, 70.0)

func setup(s: Sea) -> void:
	sea = s
	world = s.world
	var r := RandomNumberGenerator.new()
	r.seed = 194
	var mm := _cloud(DROPS, r)
	drops = _layer(mm, "res://shaders/precip.gdshader", {"box": BOX})
	sheet = _layer(_cloud(DROPS / 2, r), "res://shaders/precip.gdshader", {"box": FAR_BOX})
	splash = _layer(_cloud(SPLASHES, r), "res://shaders/splash.gdshader", {})

func _cloud(n: int, r: RandomNumberGenerator) -> MultiMesh:
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_custom_data = true
	mm.mesh = QuadMesh.new()
	mm.instance_count = n
	for i in n:
		mm.set_instance_transform(i, Transform3D())
		mm.set_instance_custom_data(i, Color(r.randf(), r.randf(), r.randf(), r.randf()))
	return mm

func _layer(mm: MultiMesh, path: String, vals: Dictionary) -> MultiMeshInstance3D:
	var n := MultiMeshInstance3D.new()
	n.multimesh = mm
	var m := ShaderMaterial.new()
	m.shader = load(path)
	for k in vals: m.set_shader_parameter(k, vals[k])
	n.material_override = m
	n.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	n.custom_aabb = AABB(Vector3(-20000, -200, -20000), Vector3(40000, 600, 40000)) # 자리를 셰이더가 정한다
	n.visible = false
	add_child(n)
	return n

# 이 계절의 궂은 날의 이름 (버튼과 알림)
func title() -> String:
	return FOUL[world.season].name

func news() -> String:
	if not bad(): return "하늘이 개고 있어요. 너울은 천천히 잦아들어요."
	return {"spring": "약한 비가 내려요.", "summer": "강한 비가 쏟아져요.", "autumn": "비바람이 몰려와요. 물결이 점점 거세져요.",
		"winter": "눈보라가 몰려와요. 큰 파도는 뱃머리로 맞받아 타고 넘어요."}[world.season]

func bad() -> bool:
	return world.mood == "cloud"

# 하늘에 덮어쓰는 값 (world.gd의 mood_base가 부른다)
func sky(season: String) -> Dictionary:
	return SKY[season]

# 기다리지 않고 지금의 날씨로 맞춘다 (원해에 들어올 때, 시험)
func settle() -> void:
	step(1000.0)

# 바람의 세기. 여느 날의 오르내림(sea.gd의 BREEZE)과 같은 식에 가운데와 폭만 바꾼다
func breeze(t: float) -> float:
	var s := 0.6 * sin(t * TAU / 97.0 - 0.6) + 0.4 * sin(t * TAU / 41.0)
	return air + swing * lerpf(s, 0.55 * s + 0.45 * sin(t * TAU / 11.0 + 2.0 * sin(t * TAU / 29.0)), foul) # 궂은 날에는 돌풍이 잦다

func step(dt: float) -> void:
	var f: Dictionary = FOUL[world.season]
	var on := bad()
	foul = move_toward(foul, 1.0 if on else 0.0, dt / AIR_TIME)
	var a := 1.0 - exp(-dt / (AIR_TIME * 0.45))
	air = lerpf(air, float(f.breeze) if on else Sea.BREEZE.x, a)
	swing = lerpf(swing, float(f.gust) if on else Sea.BREEZE.y, a)
	rain = lerpf(rain, float(f.rain) if on else 0.0, a)
	snow = lerpf(snow, float(f.snow) if on else 0.0, a)
	swell = lerpf(swell, float(f.heave) if on else 0.62 * float(FAIR[world.season]), 1.0 - exp(-dt / (SEA_TIME * 0.5)))
	rough = clampf(((sea.heave if sea.fixed else swell) - 0.75) / 1.2, 0.0, 1.0)
	wild = smoothstep(2.0, WILD_SEA * 0.95, sea.heave if sea.fixed else swell)
	clock += minf(dt, 1.0)

# 그리는 값: 물의 셰이더, 빗줄기와 눈발
func draw(dt: float, cam: Camera3D) -> void:
	var gale := smoothstep(1.10, 1.75, sea.breeze)
	sea.mat.set_shader_parameter("rain", rain)
	sea.mat.set_shader_parameter("wild", wild)
	(sea.main.ride.spray.inst.material_override as ShaderMaterial).set_shader_parameter("wild", wild)
	sea.mat.set_shader_parameter("gale", gale)
	sea.mat.set_shader_parameter("murk", foul * lerpf(0.35, 1.0, rough))
	var wet := maxf(rain, snow)
	drops.visible = wet > 0.02
	sheet.visible = wet > 0.02
	splash.visible = rain > 0.02
	var p := cam.global_position
	if dt > 0.0 and _eye != Vector3.INF:
		var u := (p - _eye) / dt
		_run = _run.lerp(u, 1.0 - exp(-dt / 0.15)) if u.length() < 60.0 else Vector3.ZERO
	_eye = p
	if foul > 0.0: # 비구름이 지나는 대로 시야가 닫혔다 열린다
		var h := world.haze_now
		var a := h.w * veil()
		RenderingServer.global_shader_parameter_set("haze", Vector4(h.x, h.y, h.z, a))
		RenderingServer.global_shader_parameter_set("sky_veil", Vector4(h.x, h.y, h.z, a * SEA_AIR * foul))
		world.sun.light_specular = world.glint * (1.0 - 0.97 * smoothstep(0.0, 0.6, foul)) # 두꺼운 구름 밑의 물에는 해의 길이 없다
	elif _veiled: clear()
	_veiled = foul > 0.0
	if not drops.visible: return
	var f: Dictionary = FOUL[world.season]
	var icy := snow > rain
	# 빗방울은 5.5~8 m/s로, 눈송이는 1.1 m/s로 떨어지면서 바람에 실린다
	var w := Sea.WIND.normalized() * Sailing.AIR * sea.breeze * float(f.slant)
	var fall := Vector3(w.x, -1.1 if icy else -lerpf(5.5, 8.0, rain), w.y)
	var way := []
	for i in 4:
		var one: Vector3 = fall * PACE[i]
		_drift[i] = _wrap(_drift[i] + one * dt, BOX)
		_far[i] = _wrap(_far[i] + one * dt, FAR_BOX)
		way.append(one - _run)
	var sky: Vector3 = world.rain_light
	for q in [[drops, _drift, 0.0], [sheet, _far, 1.0]]:
		var m: ShaderMaterial = q[0].material_override
		m.set_shader_parameter("drift", PackedVector3Array(q[1]))
		m.set_shader_parameter("way", PackedVector3Array(way))
		m.set_shader_parameter("icy", 1.0 if icy else 0.0)
		m.set_shader_parameter("far", q[2])
		m.set_shader_parameter("tint", sky)
		var mm: MultiMesh = q[0].multimesh
		mm.visible_instance_count = int(mm.instance_count * clampf(wet, 0.0, 1.0))
	if splash.visible:
		var m: ShaderMaterial = splash.material_override
		m.set_shader_parameter("wave", sea.packed)
		m.set_shader_parameter("clock", clock)
		m.set_shader_parameter("tint", sky)
		splash.multimesh.visible_instance_count = int(SPLASHES * clampf(rain, 0.0, 1.0))

var _veiled := false
const SEA_AIR := 0.42 # haze.gdshaderinc의 값
func clear() -> void:
	RenderingServer.global_shader_parameter_set("sky_veil", Vector4.ZERO)
	RenderingServer.global_shader_parameter_set("haze", world.haze_now)
	world.sun.light_specular = world.glint
	_veiled = false

func _wrap(v: Vector3, b: Vector3) -> Vector3:
	return Vector3(fposmod(v.x, b.x), fposmod(v.y, b.y), fposmod(v.z, b.z))

# 시야: 궂은 날의 공기는 비구름이 지나는 대로 짙어졌다 옅어진다
func veil() -> float:
	var f: Dictionary = FOUL[world.season]
	return 1.0 + foul * float(f.veil) * (0.6 * sin(clock * TAU / 53.0) + 0.4 * sin(clock * TAU / 23.0 + 1.0))
