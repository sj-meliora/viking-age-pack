class_name World
extends Node3D
# 주인공이 걷고 뛰는 공간: 피요르드 북쪽 물가의 농장. 땅과 물, 건너편의 벽, 바위와 나무의 자리는
# pipeline/terrain/bake.py가 구운 data/terrain.json과 data/terrain.bin에서 읽고, 색과 물결은 셰이더로 그린다.
# 바깥의 그림이나 에셋은 쓰지 않는다. (Claude가 정한 결정, game/README.md)

# 롱하우스의 자리: 물가에서 45 m, 물보다 2.5 m 높은 집터. 긴 쪽이 등고선을 따르고 문은 물을 본다.
# 값은 terrain.json에서 읽는다 (배치 초안, 사용자가 판정함).
var house_pos := Vector3.ZERO
var house_yaw := 0.0

var obstacles := [] # 바위와 나무({x, z, r}), 롱하우스의 벽과 문짝({seg, wall}), 버팀목과 안쪽 기둥({seg}), 화덕({box})
var bounds := [] # 걸을 수 있는 범위의 테두리({seg, wall}). 물가, 곶의 벼랑, 개울 골짜기, 숲 비탈의 발치를 따른다.
var _bound_cells := {} # 4 m 칸 → 그 칸 가까이의 테두리 선. 프레임마다 모든 선을 보지 않으려고 쓴다.
var _late := [] # 개울 둘레의 바위와 나무: 덤불의 자리를 바꾸지 않게, 다 심은 뒤에 obstacles에 더한다
var _walk_cells := {} # 주인공을 막는 선: 갈 수 있는 범위의 테두리와 울타리, 물건의 벽
const BOUND_CELL := 4.0
var house: Node3D
var house_tf := Transform3D()
var house_info := {}
var env: Environment
var sun: DirectionalLight3D
var water_mat: ShaderMaterial
var grass_chunks: Array[MultiMeshInstance3D] = []
var grass_counts := [] # 덩어리마다 만든 풀 다발의 수
var grass_centers := [] # 덩어리의 가운데 (x, z)
var grass_level := 1.0 # 화질이 정한 풀의 비율
var noise_a: NoiseTexture2D # 큰 얼룩
var noise_b: NoiseTexture2D # 잔 얼룩
var detail_normal: NoiseTexture2D
var hnoise := FastNoiseLite.new() # 들꽃의 무리
var rng := RandomNumberGenerator.new()
# 땅 (data/terrain.json, data/terrain.bin)
var terrain := {}
var _tb := PackedByteArray()
var _near_h := PackedFloat32Array() # 가까운 격자(1 m)의 높이. 메시와 같은 삼각형으로 높이를 찾는다.
var _n0 := Vector2.ZERO
var _ns := 1.0
var _nn := Vector2i.ZERO
var _hill_h := PackedFloat32Array() # 집 쪽 비탈(4 m 격자)의 높이. 그려진 삼각형에서 잰 값이라 나무가 묻히거나 뜨지 않는다 (#30)
var _hill := Vector4.ZERO # x0, z0, 간격, 0
var _hn := Vector2i.ZERO
var _far_h := PackedFloat32Array() # 먼 땅(32 m 격자)의 높이
var _fine_h := PackedFloat32Array()
var _i0 := Vector2.ZERO
var _is := 1.0
var _in := Vector2i.ZERO
var _f0 := Vector2.ZERO
var _fs := 32.0
var _fn := Vector2i.ZERO
var _grass_d := PackedByteArray() # 풀의 밀도(0.5 m 격자, 0~255)
var _g0 := Vector2.ZERO
var _gs := 0.5
var _gn := Vector2i.ZERO
var farm: Farm # 울타리와 길 (scripts/farm.gd, #18)
var crops: Crops # 개울 건너의 밭 (scripts/crops.gd, #19)
var meadow: Meadow # 여름 풀밭의 이삭과 들꽃 (scripts/meadow.gd, #31)
var garden: Garden # 텃밭의 채소와 건초더미 (scripts/garden.gd, #19)
var yard: Yard # 우물, 장작더미, 창고, 돼지우리 (scripts/yard.gd, #20)
var stream_mat: ShaderMaterial
var decks := [] # 땅 대신 디디는 널(다리와 선착장): 한쪽 끝 a, 방향 d, 길이 len, 반폭 half, 바닥의 높이 prof [[a에서 잰 거리, 높이], …]
var animals: Animals # 우리의 돼지와 방목지의 양 (#23)
var people: People # 농장의 식구: 아내 (#46)
var perf_groups := {} # 시험(--test=perf)에서 하나씩 숨겨 보는 묶음: 이름 → 노드 목록

var bare := "--bare=1" in OS.get_cmdline_user_args() # 시험용: 바다(#75)만 볼 때 풀, 숲, 짐승, 식구를 만들지 않아 빨리 켠다
# 켤 때에는 사이사이 화면을 그려서 로딩 아이콘(boot_ui.gd)이 멈추지 않게 한다. slice가 0이면(시험) 쉬지 않고 한 번에 만든다.
# 만드는 차례는 같으므로 결과도 같다 (#100, Claude가 정한 결정)
var slice := 0 # 한 장에 만드는 데 쓰는 시간(ms)
var _drawn := 0
func breathe() -> void:
	if slice <= 0 or Time.get_ticks_msec() - _drawn < slice: return
	await get_tree().process_frame
	_drawn = Time.get_ticks_msec()

func build() -> void:
	_read_planted()
	await _fetch()
	if slice > 0: Spinner.mark("그림")
	rng.seed = 20261217
	hnoise.seed = 11
	hnoise.frequency = 0.018
	hnoise.fractal_octaves = 4
	_textures()
	await breathe()
	_load_terrain()
	await breathe()
	farm = Farm.new()
	add_child(farm)
	farm.load_data(self)
	await breathe()
	_environment()
	await breathe()
	_house_layout()
	await breathe()
	await _terrain()
	await breathe()
	_water()
	await breathe()
	_waterfall()
	await breathe()
	_wisps()
	await breathe()
	_water_reflection()
	await breathe()
	await _house()
	await breathe()
	farm.build()
	await breathe()
	_stream()
	await breathe()
	_bridge()
	await breathe()
	_jetty()
	await breathe()
	crops = Crops.new()
	add_child(crops)
	await crops.build(self)
	await breathe()
	garden = Garden.new()
	add_child(garden)
	garden.build(self)
	await breathe()
	crops.stooks()
	await breathe()
	yard = Yard.new()
	add_child(yard)
	yard.build(self)
	await breathe()
	dusk = DuskLights.new()
	add_child(dusk)
	dusk.build(self)
	await breathe()
	dusk.apply(day_k) # 하늘은 이보다 먼저 정해졌다. 부르지 않으면 시각을 바꿀 때까지 낮에도 횃불의 빛이 켜져 있다
	await breathe()
	if bare:
		people = People.new() # 사람 없이 켜도 말 걸기(talk.gd)가 빈 목록을 읽게 한다
		add_child(people)
		_apply_far_light()
		return
	await _rocks()
	await breathe()
	await _trees()
	await breathe()
	obstacles.append_array(_late)
	await _feet()
	await breathe()
	animals = Animals.new()
	add_child(animals)
	animals.build(self)
	await breathe()
	people = People.new()
	add_child(people)
	people.build(self)
	await breathe()
	if not "--footshade=0" in OS.get_cmdline_user_args(): # 시험용
		foot_shade = FootShade.new()
		_add("footshade", foot_shade)
		foot_shade.build(self)
	_apply_far_light()
	await breathe()
	_apply_hall_light(mood_values(mood).get("sky_light", 1.0))
	await breathe()
	await _grass()
	await breathe()
	_flowers()
	await breathe()
	_roof_grass()
	await breathe()
	_undergrowth()
	await breathe()
	_birds()
	await breathe()
	await _tall_tufts()
	await breathe()
	meadow = Meadow.new()
	add_child(meadow)
	await meadow.build(self)
	await breathe()
	if not "--wrack=0" in OS.get_cmdline_user_args(): # 시험용
		var wr := Wrack.build(self)
		if wr != null:
			_add("beach", wr)
			summer_only.append(wr)
			if terrain_mat != null: terrain_mat.set_shader_parameter("wrack_k", 0.30) # 해초 밑의 돌에 남은 부스러기와 물기
	made = _sum()

# ---------------------------------------------------------------- 노이즈 그림

func _noise_tex(seed: int, freq: float, size: int, normal := false, octaves := 5) -> NoiseTexture2D:
	var n := FastNoiseLite.new()
	n.seed = seed
	n.noise_type = FastNoiseLite.TYPE_SIMPLEX_SMOOTH
	n.frequency = freq
	n.fractal_octaves = octaves
	var t := NoiseTexture2D.new()
	t.width = size
	t.height = size
	t.seamless = true
	t.noise = n
	t.generate_mipmaps = true
	if normal:
		t.as_normal_map = true
		t.bump_strength = 6.0
	return t

func _textures() -> void:
	noise_a = _noise_tex(1, 0.006, 512)
	noise_b = _noise_tex(2, 0.03, 512)
	detail_normal = _noise_tex(3, 0.045, 512, true, 4)

func _shader_mat(path: String) -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.shader = load(path)
	m.set_shader_parameter("noise_a", noise_a)
	m.set_shader_parameter("noise_b", noise_b)
	m.set_shader_parameter("detail_normal", detail_normal)
	return m

# ---------------------------------------------------------------- 하늘, 해, 안개

func _environment() -> void:
	# 화풍의 기준(README.md): 구름 낀 북쪽 바닷가의 부드럽고 차가운 빛. 하늘을 잿빛 구름으로 덮고, 해는 약하고
	# 차갑게, 그림자는 옅게 두고, 하늘에서 오는 빛을 늘린다. 값은 참고 그림(references/farm-spring.jpg)의 하늘과
	# 땅, 롱하우스의 색에 견줘서 정했다. (Claude가 정한 결정, game/README.md)
	env = Environment.new()
	var sky := Sky.new()
	# 하늘: 하늘의 색, 해, 흘러가는 뭉게구름(shaders/sky.gdshader). 색과 구름의 양은 분위기(MOODS)가 정한다.
	var sm := ShaderMaterial.new()
	sm.shader = load("res://shaders/sky.gdshader")
	sm.set_shader_parameter("cloud_tex", load("res://assets/sky/clouds.png"))
	for t in [["star_tex", "stars"], ["mw_tex", "milkyway"], ["moon_tex", "moon"]]:
		sm.set_shader_parameter(t[0], load("res://assets/sky/%s.png" % t[1]))
	sky_mat = sm
	sky.sky_material = sm
	sky.radiance_size = Sky.RADIANCE_SIZE_256
	sky.process_mode = Sky.PROCESS_MODE_REALTIME # 큐브맵을 한 번에 굽는 방식. 굽는 때는 bake가 바뀔 때뿐이다 (#26)
	env.background_mode = Environment.BG_SKY
	env.sky = sky
	env.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	# (주변광을 하늘에서만 받으므로 이 엔진은 이 값을 쓰지 않는다. 밝기는 하늘의 색이 정한다.)
	env.ambient_light_energy = 1.45
	env.reflected_light_source = Environment.REFLECTION_SOURCE_SKY
	env.tonemap_mode = Environment.TONE_MAPPER_ACES
	env.tonemap_white = 6.0
	# 빛이 닿지 않는 틈의 그늘. 해가 약하므로 흐린 날의 형태는 이 그늘이 많이 만든다.
	env.ssao_enabled = true
	env.ssao_radius = 1.2
	env.ssao_intensity = 1.8
	env.ssao_power = 1.4
	env.ssao_detail = 0.6
	env.ssao_light_affect = 0.25
	env.ssil_enabled = false
	env.ssil_radius = 4.0
	env.ssil_intensity = 0.8
	env.glow_enabled = true
	env.glow_intensity = 0.25
	env.glow_bloom = 0.02
	env.glow_hdr_threshold = 1.2
	env.glow_blend_mode = Environment.GLOW_BLEND_MODE_SOFTLIGHT
	# 멀리 있는 것일수록 하늘의 빛에 묻힌다 (피요르드의 습한 공기). 짙기와 색은 분위기가 정한다.
	# 이 엔진의 안개는 짙기 1당 거리 1 m에 지수로 2.2쯤 쌓인다(이 환경에서 안개를 끈 그림과 견줘 잰 값).
	env.fog_enabled = true
	env.fog_mode = Environment.FOG_MODE_EXPONENTIAL
	env.fog_sky_affect = 0.0
	env.adjustment_enabled = true
	var we := WorldEnvironment.new()
	we.environment = env
	add_child(we)

	# 해. 방향, 색, 세기, 그림자의 짙기는 분위기가 정한다.
	sun = DirectionalLight3D.new()
	sun.sky_mode = DirectionalLight3D.SKY_MODE_LIGHT_ONLY
	sun.light_angular_distance = 0.8
	sun.shadow_enabled = true
	sun.shadow_bias = 0.03
	sun.shadow_normal_bias = 1.2
	sun.shadow_blur = 1.0
	sun.directional_shadow_split_1 = 0.22
	sun.directional_shadow_blend_splits = true
	shadow_reach()
	add_child(sun)
	apply_mood(mood)

# 해의 그림자가 닿는 거리(m). near를 주면 그 거리까지만 한 장에 촘촘하게 그린다: 배는 그림자의 격자 위를 늘 미끄러져서,
# 격자가 굵으면 배 안의 그림자 가장자리가 계단처럼 기어간다 (#59, Claude가 정한 결정)
func shadow_reach(near := 0.0) -> void:
	sun.directional_shadow_mode = DirectionalLight3D.SHADOW_ORTHOGONAL if near > 0.0 else DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS
	sun.directional_shadow_max_distance = near if near > 0.0 else 36.0

# 분위기: 하늘, 구름, 해, 안개, 노출을 한데 묶은 값이다. 계절이나 날씨를 더할 때 이 묶음을 늘린다.
# "sun"은 구름 사이로 해가 나는 늦여름 오후(참고 그림 farm-summer.jpg), "cloud"는 구름이 하늘을 거의 덮은 밝은
# 흐린 날(farm-spring.jpg)이다. 해는 오후의 서남서에 있어서 처음 화면을 오른쪽 옆에서 비춘다. (Claude가 정한 결정)
# 노출을 올려 화면 전체를 밝히면 하늘이 날아가고 산이 바랜다. 그래서 땅이 받는 하늘빛(sky_light)과 풀빛을 밝히고,
# 숲과 먼 산(far_light), 눈에 보이는 하늘과 안개(air)는 되돌린다. 채도와 밝기는 참고 그림에 맞췄다
# (#29, game/review/color_stats.py)
const MOODS := {
	"sun": {
		"zenith": Color(0.33, 0.52, 0.80), "horizon": Color(0.74, 0.82, 0.90), "horizon_power": 3.0,
		"ground_h": Color(0.52, 0.52, 0.45), "ground_b": Color(0.26, 0.24, 0.17),
		"cloud_cover": 0.42, "cloud_soft": 0.10, "cloud_opacity": 1.0,
		"cloud_lit": Color(1.0, 0.99, 0.97), "cloud_shade": Color(0.60, 0.65, 0.73),
		"sun_rot": Vector3(-36, -62, 0), "sun_color": Color(1.0, 0.94, 0.84), "sun_energy": 2.6, "sun_glow": 0.6,
		"sun_disc": 30.0, "shadow_opacity": 0.92, "cloud_shadow": 0.5,
		"fog_color": Color(0.70, 0.78, 0.86), "fog_density": 0.00010, "haze": 0.00022, "haze_color": Color(0.66, 0.75, 0.86), "aerial": 0.55, "sun_scatter": 0.08,
		"exposure": 1.05, "saturation": 0.95, "contrast": 1.08, "sky_light": 1.35, "far_light": 0.65, "air": 0.92, "rock_fill": 0.36, "wisps": 0.0,
	},
	"cloud": {
		"zenith": Color(0.56, 0.62, 0.70), "horizon": Color(0.80, 0.83, 0.87), "horizon_power": 2.0,
		"ground_h": Color(0.60, 0.59, 0.54), "ground_b": Color(0.30, 0.26, 0.17),
		"cloud_cover": 0.80, "cloud_soft": 0.30, "cloud_opacity": 0.92,
		"cloud_lit": Color(0.90, 0.91, 0.93), "cloud_shade": Color(0.62, 0.65, 0.70),
		"sun_rot": Vector3(-38, -65, 0), "sun_color": Color(1.0, 0.96, 0.90), "sun_energy": 1.1, "sun_glow": 0.25,
		"sun_disc": 0.0, "shadow_opacity": 0.7, "cloud_shadow": 0.0,
		"fog_color": Color(0.74, 0.77, 0.81), "fog_density": 0.00016, "haze": 0.0, "haze_color": Color(0.74, 0.77, 0.81), "aerial": 0.45, "sun_scatter": 0.0,
		"exposure": 1.35, "saturation": 0.95, "contrast": 1.08, "sky_light": 1.45, "far_light": 0.54, "air": 0.79, "rock_fill": 0.12, "wisps": 0.95,
	},
}
# 계절마다 날씨의 값을 덮어쓴다. 여름은 MOODS 그대로다 (#33, Claude가 정한 결정)
# 겨울: 해가 낮고(고도 16도) 하늘이 옅다. 눈이 빛을 되비쳐서 하늘 아래쪽(ground_h, ground_b)이 밝고 푸르스름하다.
const SEASON_MOODS := {
	# 가을(10월): 해가 낮고(고도 24도) 볕이 누렇다. 흐린 날에는 골짜기에 옅은 안개가 낀다
	"autumn": {
		"sun": {
			"zenith": Color(0.32, 0.48, 0.72), "horizon": Color(0.82, 0.83, 0.84), "ground_h": Color(0.56, 0.51, 0.42), "ground_b": Color(0.30, 0.24, 0.15),
			"cloud_cover": 0.46, "cloud_lit": Color(1.0, 0.97, 0.92), "cloud_shade": Color(0.60, 0.63, 0.69),
			"sun_rot": Vector3(-24, -62, 0), "sun_color": Color(1.0, 0.89, 0.73), "sun_energy": 2.5,
			"fog_color": Color(0.76, 0.78, 0.82), "haze": 0.00030, "haze_color": Color(0.72, 0.76, 0.82),
			"saturation": 0.84,
		},
		"cloud": {
			"zenith": Color(0.55, 0.59, 0.66), "horizon": Color(0.80, 0.82, 0.84), "ground_h": Color(0.60, 0.56, 0.49), "ground_b": Color(0.31, 0.25, 0.16),
			"cloud_cover": 0.86, "cloud_lit": Color(0.88, 0.89, 0.90),
			"sun_rot": Vector3(-28, -65, 0), "sun_color": Color(1.0, 0.95, 0.87), "sun_energy": 1.0,
			"fog_density": 0.00022, "haze": 0.00026, "haze_color": Color(0.74, 0.77, 0.80),
			"saturation": 0.86,
		},
	},
	# 봄(5월): 공기가 맑고 하늘이 새파랗다
	"spring": {
		"sun": {
			"zenith": Color(0.29, 0.50, 0.82), "horizon": Color(0.74, 0.84, 0.93), "cloud_cover": 0.44,
			"sun_rot": Vector3(-40, -62, 0), "sun_color": Color(1.0, 0.96, 0.88), "haze": 0.00016,
		},
		"cloud": {
			"zenith": Color(0.52, 0.62, 0.74), "cloud_cover": 0.72, "sun_energy": 1.25,
		},
	},
	"winter": {
		"sun": {
			"zenith": Color(0.36, 0.52, 0.74), "horizon": Color(0.84, 0.85, 0.87), "ground_h": Color(0.70, 0.73, 0.78), "ground_b": Color(0.52, 0.55, 0.60),
			"cloud_cover": 0.36, "cloud_lit": Color(1.0, 0.96, 0.92), "cloud_shade": Color(0.62, 0.66, 0.74),
			"sun_rot": Vector3(-16, -62, 0), "sun_color": Color(1.0, 0.91, 0.80), "sun_energy": 1.55,
			"fog_color": Color(0.76, 0.80, 0.86), "haze": 0.00034, "haze_color": Color(0.76, 0.80, 0.86),
			"exposure": 0.74, "sky_light": 1.2, "far_light": 0.80, "rock_fill": 0.26,
		},
		"cloud": {
			"zenith": Color(0.58, 0.63, 0.70), "horizon": Color(0.77, 0.80, 0.84), "ground_h": Color(0.68, 0.71, 0.75), "ground_b": Color(0.50, 0.53, 0.57),
			"cloud_cover": 0.86, "cloud_lit": Color(0.86, 0.88, 0.91), "cloud_shade": Color(0.60, 0.64, 0.70),
			"sun_rot": Vector3(-20, -65, 0), "sun_color": Color(0.94, 0.95, 1.0), "sun_energy": 0.7,
			"fog_color": Color(0.73, 0.77, 0.82), "fog_density": 0.00034, "haze": 0.00020, "haze_color": Color(0.73, 0.77, 0.82),
			"shadow_opacity": 0.45, "exposure": 0.86, "sky_light": 1.2, "far_light": 0.76, "rock_fill": 0.16,
		},
	},
}
const SEASONS := ["summer", "autumn", "winter", "spring"]
const SEASON_NAMES := {"summer": "늦여름", "autumn": "가을", "winter": "겨울", "spring": "봄"}
# 풀 다발을 그리는 비율: 겨울에는 눈 위로 마른 줄기만 드문드문 솟는다
const SEASON_GRASS := {"summer": 1.0, "autumn": 1.0, "winter": 0.45, "spring": 1.0}
# 산의 눈이 시작하는 높이(m): 봄에는 고원에 눈이 남고, 가을에는 봉우리에 첫눈이 온다
const SEASON_SNOW_LINE := {"summer": 1150.0, "autumn": 1040.0, "winter": 1150.0, "spring": 540.0}
# 뗏장 지붕의 그림에 곱하는 빛깔 (선형). 지붕에 심은 풀은 season.gdshaderinc가 물들인다
const SEASON_TURF := {"summer": Vector3(1, 1, 1), "autumn": Vector3(1.18, 0.84, 0.66), "winter": Vector3(1, 1, 1), "spring": Vector3(0.96, 1.06, 0.86)}
var season := "summer"
var season_grass := 1.0
var summer_only: Array[Node3D] = [] # 겨울에는 눈에 묻혀 보이지 않는 것 (고사리, 채소)
var blooms_only: Array[Node3D] = [] # 봄과 여름에만 피는 꽃
var turf_mats := [] # 뗏장의 재질과 원래의 바탕색 [재질, 색]
var snow_mat: ShaderMaterial
var snow_on := {} # 겨울에 눈을 겹쳐 그리는 재질 (바깥에 놓인 물체의 엔진 기본 재질). 바위의 셰이더는 스스로 눈을 얹는다

# 이 메시가 쓰는 엔진의 기본 재질마다 겨울에 눈을 겹쳐 그린다. 집 안의 메시에는 부르지 않는다
func snow_cover(mi: MeshInstance3D) -> void:
	for i in mi.mesh.get_surface_count():
		var m := mi.get_active_material(i)
		if m is BaseMaterial3D and not String(mi.mesh.surface_get_material(i).resource_name).begins_with("stone"): snow_on[m] = true # 디딤돌과 주춧돌의 눈은 발에 쓸린다

# 겨울의 흐린 날에 내리는 눈. 겨울을 처음 켤 때 만든다
const FLAKES := 4200
var snowfall: MultiMeshInstance3D
func _snowfall() -> void:
	var r := RandomNumberGenerator.new()
	r.seed = 1212
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_custom_data = true
	mm.mesh = QuadMesh.new()
	mm.instance_count = FLAKES
	for i in FLAKES:
		mm.set_instance_transform(i, Transform3D())
		mm.set_instance_custom_data(i, Color(r.randf(), r.randf(), r.randf(), r.randf()))
	snowfall = MultiMeshInstance3D.new()
	snowfall.multimesh = mm
	var m := ShaderMaterial.new()
	m.shader = load("res://shaders/snowfall.gdshader")
	snowfall.material_override = m
	snowfall.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	snowfall.custom_aabb = AABB(Vector3(-400, -50, -400), Vector3(800, 400, 800)) # 자리를 셰이더가 정한다
	_add("snowfall", snowfall)

# 갈매기 한 마리의 메시 (날개폭 1.3 m): 여섯모 몸통, 꼬리, 두 마디 날개. +z가 앞이다. UV의 뜻은 bird.gdshader에 적었다
func _bird_mesh() -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var tri := func(a: Vector3, b: Vector3, c: Vector3, ua: Vector2, ub: Vector2, uc: Vector2, n: Array) -> void:
		for e in [[a, ua, n[0]], [b, ub, n[1]], [c, uc, n[2]]]:
			st.set_normal(e[2])
			st.set_uv(e[1])
			st.add_vertex(e[0])
	var rings := [[-0.27, 0.018, 0.0], [-0.16, 0.055, -0.005], [0.0, 0.072, -0.01], [0.11, 0.055, 0.0], [0.17, 0.040, 0.012], [0.225, 0.034, 0.014], [0.24, 0.012, 0.008], [0.29, 0.003, 0.0]]
	var ring_pt := func(i: int, k: int) -> Array:
		var a := TAU * k / 6.0
		var n := Vector3(cos(a), sin(a), 0.0)
		return [Vector3(n.x * rings[i][1], n.y * rings[i][1] * 0.9 + rings[i][2], rings[i][0]), n]
	for i in rings.size() - 1:
		for k in 6:
			var a: Array = ring_pt.call(i, k)
			var b: Array = ring_pt.call(i, k + 1)
			var c: Array = ring_pt.call(i + 1, k + 1)
			var d: Array = ring_pt.call(i + 1, k)
			tri.call(a[0], b[0], c[0], Vector2.ZERO, Vector2.ZERO, Vector2.ZERO, [a[1], b[1], c[1]])
			tri.call(a[0], c[0], d[0], Vector2.ZERO, Vector2.ZERO, Vector2.ZERO, [a[1], c[1], d[1]])
	var up := [Vector3.UP, Vector3.UP, Vector3.UP]
	var ut := Vector2(0, 0.5)
	tri.call(Vector3(-0.018, 0, -0.22), Vector3(-0.075, 0, -0.40), Vector3(0.075, 0, -0.40), ut, ut, ut, up)
	tri.call(Vector3(-0.018, 0, -0.22), Vector3(0.075, 0, -0.40), Vector3(0.018, 0, -0.22), ut, ut, ut, up)
	# 날개의 앞전과 뒷전: [폭 방향, 앞, 뒤]
	var wing := [[0.05, 0.10, -0.10], [0.18, 0.125, -0.085], [0.30, 0.135, -0.06], [0.44, 0.095, -0.065], [0.56, 0.035, -0.075], [0.65, -0.045, -0.085]]
	for s in [-1.0, 1.0]:
		for i in wing.size() - 1:
			var w0: Array = wing[i]
			var w1: Array = wing[i + 1]
			var u0 := Vector2((w0[0] - 0.05) / 0.6, 1.0)
			var u1 := Vector2((w1[0] - 0.05) / 0.6, 1.0)
			var a := Vector3(w0[0] * s, 0, w0[1])
			var b := Vector3(w1[0] * s, 0, w1[1])
			var c := Vector3(w1[0] * s, 0, w1[2])
			var d := Vector3(w0[0] * s, 0, w0[2])
			tri.call(a, b, c, u0, u1, u1, up)
			tri.call(a, c, d, u0, u1, u0, up)
	return st.commit()

# 갈매기 일곱 마리와 까마귀 두 마리: 갈매기는 선착장과 덕장 위, 피요르드의 가운데를, 까마귀는 숲 비탈 위를 돈다 (#32)
var birds: MultiMeshInstance3D
var fog_k := 1.0 # 엔진의 안개에 곱하는 값. 원해에서는 산이 4~9 km 밖이라 줄인다 (sea.gd)
var birds_awake := 1.0 # 1 낮, 0 밤 (원해의 새 떼도 읽는다: flock.gd)
func _birds() -> void:
	var r := RandomNumberGenerator.new()
	r.seed = 3232
	var list := []
	for i in 4: list.append([Vector3(r.randf_range(8.0, 36.0), r.randf_range(8.0, 15.0), r.randf_range(46.0, 66.0)), r.randf_range(13.0, 22.0), r.randf_range(7.5, 9.5), 0.0, 1.0])
	for i in 3: list.append([Vector3(r.randf_range(-40.0, 90.0), r.randf_range(22.0, 38.0), r.randf_range(110.0, 170.0)), r.randf_range(26.0, 42.0), r.randf_range(8.5, 10.5), 0.0, 1.1])
	for i in 2: list.append([Vector3(-6.0 + 9.0 * i, 34.0 + 5.0 * i, -78.0 - 7.0 * i), 27.0 + 4.0 * i, 9.0, 1.0, 0.95])
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_custom_data = true
	mm.mesh = _bird_mesh()
	mm.instance_count = list.size()
	for i in list.size():
		var e: Array = list[i]
		mm.set_instance_transform(i, Transform3D(Basis.from_scale(Vector3.ONE * float(e[4])), e[0]))
		mm.set_instance_custom_data(i, Color(e[1], r.randf(), e[2] * (1.0 if r.randf() < 0.5 else -1.0), e[3]))
	var mi := MultiMeshInstance3D.new()
	mi.multimesh = mm
	mi.material_override = _shader_mat("res://shaders/bird.gdshader")
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.custom_aabb = AABB(Vector3(-200, 0, -200), Vector3(400, 90, 460)) # 자리를 셰이더가 정한다
	birds = mi
	_add("birds", mi)

# 가을의 자작나무 밑에 쌓인 잎과 떨어지는 잎 (shaders/leaf_fall.gdshader). 가을을 처음 켤 때 만든다
var leaf_fall: Node3D
func _leaf_fall() -> void:
	leaf_fall = Node3D.new()
	add_child(leaf_fall)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	# 잎 한 장: 끝이 뾰족한 마름모꼴 (길이 1, 폭 0.8). 크기는 인스턴스가 정한다
	var pts := [Vector3(0, 0, -0.5), Vector3(0.4, 0.06, 0.12), Vector3(0, 0, 0.5), Vector3(-0.4, 0.06, 0.12)]
	var uvs := [Vector2(0.5, 0), Vector2(1, 0.6), Vector2(0.5, 1), Vector2(0, 0.6)]
	for i in [0, 1, 2, 0, 2, 3]:
		st.set_normal(Vector3.UP)
		st.set_uv(uvs[i])
		st.add_vertex(pts[i])
	var mesh := st.commit()
	var m := _shader_mat("res://shaders/leaf_fall.gdshader")
	var r := RandomNumberGenerator.new()
	r.seed = 1010
	for t in stems:
		if t[1] != "birch": continue
		var p: Vector2 = t[0]
		var k: float = t[2]
		var near_walk := in_bounds(p.x, p.y)
		if not near_walk and _to_bounds(p) > 12.0: continue
		var list := []
		for i in 460:
			var falling := i < 12
			var a := r.randf() * TAU
			var rad := (0.3 + 3.9 * pow(r.randf(), 0.8)) * k
			var q := p + Vector2(cos(a), sin(a)) * rad + (Vector2(0.6, 0.35) if falling else Vector2(0.8, 0.45) * r.randf())
			var c := Color(r.randf(), (r.randf_range(3.2, 7.0) * k) if falling else 0.0, r.randf(), r.randf_range(0.055, 0.090))
			var b := Basis(Vector3.UP, r.randf() * TAU) * Basis(Vector3.RIGHT, r.randf_range(-0.35, 0.35))
			if height(q.x, q.y) < 0.5 or _under_roof(q): continue
			var lift := 0.02 if falling or grass_density(q.x, q.y) < 0.5 or farm.grass_keep(q.x, q.y) < 0.4 else r.randf_range(0.03, 0.15) # 풀밭에서는 풀잎에 얹힌다
			list.append([Transform3D(b, Vector3(q.x - p.x, height(q.x, q.y) + lift, q.y - p.y)), c])
		if list.is_empty(): continue
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.use_custom_data = true
		mm.mesh = mesh
		mm.instance_count = list.size()
		for i in list.size():
			mm.set_instance_transform(i, list[i][0])
			mm.set_instance_custom_data(i, list[i][1])
		var mi := MultiMeshInstance3D.new()
		mi.multimesh = mm
		mi.material_override = m
		mi.position = Vector3(p.x, 0, p.y)
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.custom_aabb = AABB(Vector3(-6, -2, -6), Vector3(12, 40, 12))
		mi.visibility_range_end = 36.0
		leaf_fall.add_child(mi)

func _under_roof(q: Vector2) -> bool:
	return yard_grass(q.x, q.y) <= 0.0 or farm._under_yard(q.x, q.y)

func _to_bounds(p: Vector2) -> float:
	var d := INF
	for o in bounds: d = minf(d, _seg_dist(p, o.a, o.b))
	return d

# 눈이 앉지 않는 집 안의 자리를 눈의 재질에 알려 준다 (snow_cap.gdshader)
func _snow_rooms() -> void:
	var rows := [PackedVector4Array(), PackedVector4Array(), PackedVector4Array()]
	var rooms := [[house_tf.affine_inverse(), house_info.roof.hw, house_info.rect[0] * 0.5 - 0.12, house_info.roof.zb, house_info.roof.slope, true]]
	if yard != null:
		for s in yard.solids:
			if s.room != null: rooms.append([s.tf, s.roof.half[0], s.roof.half[1], s.roof.eave, s.roof.slope, false])
	for e in rooms:
		var t: Transform3D = e[0]
		var rx := Vector4(t.basis.x.x, t.basis.y.x, t.basis.z.x, t.origin.x)
		var rz := Vector4(t.basis.x.z, t.basis.y.z, t.basis.z.z, t.origin.z)
		rows[0].append(rz if e[5] else rx) # 롱하우스는 용마루가 x축, 창고는 z축이다
		rows[1].append(rx if e[5] else rz)
		rows[2].append(Vector4(e[1], e[2], e[3] - t.origin.y, e[4]))
	snow_mat.set_shader_parameter("rooms", mini(rooms.size(), 4))
	while rows[0].size() < 4:
		for r in rows: r.append(Vector4())
	for i in 3: snow_mat.set_shader_parameter(["room_x", "room_z", "room_box"][i], rows[i])

# 지붕에 두껍게 쌓인 눈 (roof_snow.gd). 겨울을 처음 켤 때 만든다
func _roof_snow() -> void:
	var nz := FastNoiseLite.new()
	nz.seed = 31
	nz.frequency = 0.5
	nz.fractal_type = FastNoiseLite.FRACTAL_NONE # 잔 옥타브는 메시의 간격보다 촘촘해서 골함석 같은 골로 보인다
	var list := [[house_tf, RoofSnow.HOUSE]]
	if yard != null:
		for s in yard.solids: list.append([(s.tf as Transform3D).affine_inverse(), RoofSnow.STORE if s.room != null else RoofSnow.SMOKE])
	var mat := _shader_mat("res://shaders/snow_slab.gdshader")
	for e in list:
		var mi := MeshInstance3D.new()
		mi.mesh = RoofSnow.mesh(e[1], nz, e[0])
		mi.transform = e[0]
		mi.material_override = mat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF # 지붕이 이미 드리운다
		_add("snowroof", mi)
		winter_only.append(mi)

# 처마 끝의 고드름: 롱하우스와 창고의 처마를 따라 무리 지어 매달린다. 집은 불을 때서 눈이 녹아 길고, 창고는 짧다
var winter_only: Array[Node3D] = []
func _icicles() -> void:
	var r := RandomNumberGenerator.new()
	r.seed = 77
	var nz := FastNoiseLite.new()
	nz.seed = 9
	nz.frequency = 0.45
	var eaves := [] # [물체 → 세계, 처마의 반폭(x 또는 z), 반길이, 높이, 가장 긴 고드름, 용마루가 x축인지]
	var re: Array = house_info.roof_edge
	eaves.append([house_tf, re[1] * 0.5 + 0.02, re[0] * 0.5 - 0.1, re[2] + 0.03, 0.46, true])
	if yard != null:
		for s in yard.solids:
			var rf: Dictionary = s.roof
			eaves.append([(s.tf as Transform3D).affine_inverse(), rf.half[0] + rf.over[0], rf.half[1] + rf.over[1] - 0.1, rf.eave - rf.over[0] * rf.slope + 0.02, 0.24, false])
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for i in 5:
		var a := TAU * i / 5.0
		var b := TAU * (i + 1) / 5.0
		# 위가 굵고 아래로 뾰족하다
		for ang in [a, b]:
			st.set_normal(Vector3(cos(ang), 0.1, sin(ang)).normalized())
			st.add_vertex(Vector3(cos(ang) * 0.017, 0, sin(ang) * 0.017))
		st.set_normal(Vector3(cos((a + b) * 0.5), 0.1, sin((a + b) * 0.5)).normalized())
		st.add_vertex(Vector3(0, -1, 0))
	var mesh := st.commit()
	var xs := []
	for e in eaves:
		var tf: Transform3D = e[0]
		for side in [-1.0, 1.0]:
			var t: float = -e[2]
			while t < e[2]:
				t += r.randf_range(0.035, 0.13)
				var k := smoothstep(-0.12, 0.45, nz.get_noise_2d(t * 1.3 + side * 50.0, tf.origin.x))
				var l: float = e[4] * k * r.randf_range(0.25, 1.0)
				if l < 0.05: continue
				var at := Vector3(t, e[3], side * e[1]) if e[5] else Vector3(side * e[1], e[3], t)
				at += Vector3(r.randf_range(-0.02, 0.02), 0, r.randf_range(-0.02, 0.02))
				xs.append(tf * Transform3D(Basis(Vector3.UP, r.randf() * TAU).scaled(Vector3(0.6 + l * 1.6, l, 0.6 + l * 1.6)), at))
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.mesh = mesh
	mm.instance_count = xs.size()
	for i in xs.size(): mm.set_instance_transform(i, xs[i])
	var mi := MultiMeshInstance3D.new()
	mi.multimesh = mm
	var m := StandardMaterial3D.new()
	m.albedo_color = Color(0.80, 0.87, 0.92, 0.72)
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	m.roughness = 0.08
	m.metallic_specular = 0.7
	mi.material_override = m
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.visibility_range_end = 45.0
	_add("snowfall", mi)
	winter_only.append(mi)

# 이 날씨의 값: 여름의 값에 계절의 값을 덮어쓰고, 늦은 오후가 아니면 그 시각의 빛으로 바꾼다 (scripts/daylight.gd)
func mood_values(name: String) -> Dictionary:
	var m := mood_base(name)
	if time_name == "late": return m
	var s := Daylight.sun_at(clock, season, m.sun_rot)
	m = Daylight.apply(m, MOODS["sun"], s, lerpf(0.4, 1.0, clear_k() if name == mood else (1.0 if name == "sun" else 0.0)))
	m["sun_alt"] = s.alt
	m["sun_az"] = s.az
	return m

# ---------------------------------------------------------------- 시각 (#37)

var time_name := "late" # Daylight.ORDER 가운데 하나. "flow"는 시각이 흐른다
var clock := 15.0
var flow_speed := FLOW_HOURS # 시험에서는 0으로 멈춘다
const FLOW_HOURS := 1.0 / 60.0 # 흐를 때 1초에 지나는 시간: 하루가 24분이다 (Claude가 정한 결정)
var _flow_to := "" # 시각 버튼으로 고른 시각까지 빠르게 넘기는 중이면 그 이름
var _flow_left := 0.0
var _flow_rate := 0.0
const SKIP_TIME := 2.6 # 시각을 바꿀 때 하늘이 넘어가는 시간(s)

var wind := false # 빨리 감는 중: 시각은 calendar.gd가 정하고, 그늘과 하늘빛은 바로 따라간다
var _sky_left := 0.0
var _disc_left := 0.0
var _lum := 1.0 # 마지막으로 빛을 정했을 때의 밝기와 그 시각(초)
var _lum_t := -1.0
var _alt_now := 30.0 # 마지막으로 빛을 정했을 때의 해의 높이각

# 빛을 다시 정하는 간격(초)
func sky_step() -> float:
	return lerpf(0.5, 6.0, maxf(smoothstep(12.0, 24.0, _alt_now), smoothstep(-5.5, -7.0, _alt_now)))

# 해가 능선을 넘을 때와 달빛이 바뀔 때에는 밝기가 몇 초 만에 몇 배가 된다. 그때에는 한 번에 몇 %만 바뀌도록 간격을 스스로 줄인다
func _next_sky() -> float:
	var l := exposure_out * (sun.light_energy + 0.4 * day_k)
	var t := clock / FLOW_HOURS
	var gone := t - _lum_t
	var rate := absf(l / maxf(_lum, 0.001) - 1.0) / gone if gone > 0.01 and gone < 20.0 else 0.0
	_lum = l
	_lum_t = t
	return clampf(0.012 / maxf(rate, 0.0001), 0.2, sky_step())

# 하늘에 그린 해의 자리만 옮긴다. 값 하나라서 거의 들지 않고, 해를 바라볼 때 툭툭 건너뛰지 않는다
func _sun_disc() -> void:
	_disc_left = 0.2
	var s := Daylight.sun_at(clock, season, mood_base(mood).sun_rot)
	var d := Daylight.dir(s.alt, s.az)
	RenderingServer.global_shader_parameter_set("sky_sun", d)
	RenderingServer.global_shader_parameter_set("haze_dir", d)

func _fast() -> bool:
	return wind or _flow_to != ""

func late_rot(s: String) -> Vector3:
	return SEASON_MOODS.get(s, {}).get(mood, {}).get("sun_rot", MOODS[mood].sun_rot)

# 시각을 그 시각으로 맞추고 흐르게 한다
func set_clock(c: float) -> void:
	set_time("flow")
	clock = c
	_key_clock = c
	_bake_left = 0.0
	_sky_left = 0.0
	apply_mood(mood)

func _late_rot() -> Vector3:
	return SEASON_MOODS.get(season, {}).get(mood, {}).get("sun_rot", MOODS[mood].sun_rot)

# 시각을 바로 바꾼다
func set_time(name: String) -> void:
	_flow_to = ""
	_pass_t = -1.0
	_pass_wait = 30.0
	if time_name != "flow": clock = Daylight.clock_of(time_name, season, _late_rot())
	_key_clock = clock
	_key_night = false
	time_name = name
	apply_mood(mood)

# 시각을 앞으로 빠르게 넘겨서 바꾼다 (버튼)
func skip_to(name: String) -> void:
	if name == "flow":
		set_time(name)
		return
	var from := clock if time_name == "flow" else Daylight.clock_of(time_name, season, _late_rot())
	set_time("flow")
	clock = from
	_flow_left = fposmod(Daylight.clock_of(name, season, _late_rot()) - from, 24.0)
	_flow_rate = _flow_left / SKIP_TIME
	_flow_to = name

func _tick_time(dt: float) -> void:
	if time_name != "flow": return
	_bake_left -= dt
	if wind: pass
	elif _flow_to != "":
		# 처음과 끝을 천천히 넘긴다
		var k := clampf(1.0 - _flow_left / maxf(_flow_rate * SKIP_TIME, 1e-4), 0.0, 1.0)
		var step := _flow_rate * dt * lerpf(0.35, 1.7, sin(k * PI))
		if step >= _flow_left:
			set_time(_flow_to)
			return
		_flow_left -= step
		clock = fposmod(clock + step, 24.0)
	elif flow_speed == 0.0: return
	else:
		clock = fposmod(clock + flow_speed * dt, 24.0)
		_tick_pass(dt)
		# 빛은 띄엄띄엄 다시 정한다 (사용자가 정함, 2027-01-01: "너무 연속적으로 하는대신 적당히 그리게"). 낮과 밤에는 빛이 거의 그대로라
		# 6초에 한 번이면 되고, 해 뜰 녘과 해 질 녘에는 0.5초에 한 번 한다. 구름이 해를 지나는 동안에만 장마다 한다
		_sky_left -= dt
		if _sky_left > 0.0 and _pass_t < 0.0:
			_disc_left -= dt
			if _disc_left <= 0.0: _sun_disc()
			return
		apply_mood(mood)
		_sky_left = _next_sky()
		return
	apply_mood(mood)

func set_season(s: String) -> void:
	if not s in SEASONS: return
	season = s
	var w := s == "winter"
	RenderingServer.global_shader_parameter_set("snow_amount", 1.0 if w else 0.0)
	RenderingServer.global_shader_parameter_set("autumn_amount", 1.0 if s == "autumn" else 0.0)
	RenderingServer.global_shader_parameter_set("spring_amount", 1.0 if s == "spring" else 0.0)
	for tmat in [terrain_mat, terrain_far_mat, terrain_deep_mat, terrain_refl_mat]:
		if tmat != null: tmat.set_shader_parameter("snow_line", SEASON_SNOW_LINE[s])
	var tk: Vector3 = SEASON_TURF[s]
	for t in turf_mats:
		var lc := (t[1] as Color).srgb_to_linear()
		t[0].albedo_color = Color(lc.r * tk.x, lc.g * tk.y, lc.b * tk.z, lc.a).linear_to_srgb()
	season_grass = SEASON_GRASS[s]
	for n in summer_only: n.visible = not w
	for n in blooms_only: n.visible = s in ["summer", "spring"]
	if meadow != null:
		meadow.visible = meadow.ready_for(s)
		if meadow.visible or (s == "spring" and not meadow.mats.is_empty()): meadow_flowers.visible = false # 그림으로 심은 들꽃이 메시로 만든 꽃을 대신한다
	if snow_mat == null:
		snow_mat = _shader_mat("res://shaders/snow_cap.gdshader")
	for m in snow_on: m.next_pass = snow_mat if w else null
	if w and snowfall == null:
		_snowfall()
		_icicles()
		_roof_snow()
		_snow_rooms()
	for n in winter_only: n.visible = w
	if s == "spring" and spring_only.is_empty(): _spring_flowers()
	if s == "autumn" and leaf_fall == null: _leaf_fall()
	if leaf_fall != null: leaf_fall.visible = s == "autumn"
	for n in spring_only: n.visible = s == "spring"
	if crops != null: crops.set_season(s)
	if yard != null: yard.set_season("winter" if w else "summer")
	apply_mood(mood)
	if _grass_cam.x != INF: update_grass(_grass_cam3, true)

var mood := "sun"
var sky_mat: ShaderMaterial
const SKY_COLORS := {"zenith": "sky_zenith", "horizon": "sky_horizon", "ground_h": "sky_ground_h", "ground_b": "sky_ground_b",
	"sun_color": "sky_sun_col", "cloud_lit": "sky_cloud_lit", "cloud_shade": "sky_cloud_shade"}
const BAKE_EVERY := 1.2 # 시각이 흐를 때 하늘빛의 큐브맵을 다시 굽는 간격(s). 그 사이에 해는 0.3도 움직인다
var _bake_left := 0.0
var _bake_n := 0.0

static func _lin(c: Color) -> Vector3:
	var l := c.srgb_to_linear()
	return Vector3(l.r, l.g, l.b)
var terrain_mat: ShaderMaterial
var terrain_refl_mat: ShaderMaterial
var terrain_far_mat: ShaderMaterial # 먼 조각: 산의 그늘과 노을의 볕을 넣는다 (#39)
var terrain_deep_mat: ShaderMaterial # 물 밑의 깊은 바닥 (#26)
var forest_mat: ShaderMaterial
var grass_mat: ShaderMaterial
var leaf_mats: Array[ShaderMaterial] = [] # 가까운 나무의 잎
var tree_mats := [] # 가까운 나무의 재질과 원래의 바탕색 [재질, 색]
var exposure_out := 1.0
var saturation_out := 1.0
var contrast_out := 1.0

var hull_light := Vector3.ZERO # 배의 널이 만들어지기 전에 빛이 먼저 정해지므로 적어 두고 yard.gd가 읽는다
func apply_mood(name: String) -> void:
	mood = name
	if time_name != "flow": clock = Daylight.clock_of(time_name, season, _late_rot())
	var m := mood_values(name)
	sun.rotation_degrees = m.sun_rot
	sun.light_color = m.sun_color
	sun.shadow_opacity = m.shadow_opacity
	var sky_dir: Vector3 = sun.transform.basis.z.normalized() # 하늘에 그리는 해가 있는 쪽
	var tint: Vector3 = m.get("day_tint", Vector3.ONE) # 늦은 오후에 견준 하늘빛
	var day: float = m.get("day", 1.0)
	var key: float = m.get("key", 1.0) # 늦은 오후에 견준 직사광
	if m.has("sun_alt"):
		sky_dir = Daylight.dir(m.sun_alt, m.sun_az)
		_alt_now = m.sun_alt
		m["far_col"] = m.sun_color
		m["far_energy"] = m.sun_energy
		_night_lift(m)
		_key_light(m)
		key = float(m.sun_energy) / float(mood_base(name).sun_energy)
	var sd: Vector3 = sun.transform.basis.z.normalized()
	RenderingServer.global_shader_parameter_set("day_tint", tint)
	day_k = day
	# 새는 해가 지면 쉬러 간다. 어스름에 멀어지듯 작아지고 밤에는 그리지 않는다 (#41, Claude가 정한 결정)
	birds_awake = smoothstep(0.30, 0.45, day)
	if birds:
		birds.multimesh.visible_instance_count = -1 if day > 0.30 else 0
		(birds.material_override as ShaderMaterial).set_shader_parameter("awake", birds_awake)
	var sm := sky_mat
	for k in SKY_COLORS: RenderingServer.global_shader_parameter_set(SKY_COLORS[k], _lin(m[k]))
	RenderingServer.global_shader_parameter_set("sky_sun", sky_dir)
	RenderingServer.global_shader_parameter_set("haze_dir", sky_dir)
	RenderingServer.global_shader_parameter_set("sky_dusk", m.get("dusk", Vector3.ZERO))
	RenderingServer.global_shader_parameter_set("sky_under", m.get("under", Vector3.ZERO))
	var bl: Vector3 = m.get("belt", Vector3.ZERO)
	RenderingServer.global_shader_parameter_set("sky_belt", Vector4(bl.x, bl.y, bl.z, clampf(bl.x / 0.13, 0.0, 1.0)))
	_far_sun(m, sky_dir)
	_sky_misc(m)
	_night_sky(m)
	# 땅을 비추는 큐브맵: 시각이 흐르거나 날씨가 바뀌는 동안에는 가끔만 다시 굽는다. 하늘의 재질을 고치면 엔진이 다시 굽는다
	if (time_name != "flow" and _turn >= 1.0) or _bake_left <= 0.0:
		for k in ["horizon_power", "cloud_cover", "cloud_soft", "cloud_opacity"]:
			if sm.get_shader_parameter(k) != m[k]: sm.set_shader_parameter(k, m[k])
		_bake_left = 0.15 if _fast() or _turn < 1.0 else maxf(BAKE_EVERY, sky_step())
		_bake_n = fposmod(_bake_n + 1.0, 1000.0)
		sm.set_shader_parameter("bake", _bake_n)
	env.fog_light_color = m.fog_color
	env.fog_density = m.fog_density * fog_k * (1.0 + 1.6 * float(m.get("mist", 0.0)) * MIST_SEASON[season])
	env.fog_sun_scatter = m.sun_scatter
	if water_mat != null:
		var sh: Color = ((m.zenith as Color).srgb_to_linear() * 0.45 + (m.horizon as Color).srgb_to_linear() * 0.55) * float(m.air)
		water_mat.set_shader_parameter("sheen_col", Vector3(sh.r, sh.g, sh.b))
		# 해의 반짝임은 늦은 오후의 색에 직사광의 비율을 곱한다. 밤에는 달빛의 색이 된다
		var gl := Vector3(1.0, 0.94, 0.84)
		if m.has("sun_alt"):
			var lc := sun.light_color.srgb_to_linear()
			var l0 := (mood_base(name).sun_color as Color).srgb_to_linear()
			gl *= Vector3(lc.r / l0.r, lc.g / l0.g, lc.b / l0.b) * key
		water_mat.set_shader_parameter("sun_col", gl)
	var sky_mean: Color = ((m.zenith as Color).srgb_to_linear() * 0.45 + (m.horizon as Color).srgb_to_linear() * 0.55) * float(m.air)
	rain_light = Vector3(sky_mean.r, sky_mean.g, sky_mean.b)
	var hl := sky_mean * 0.65 # 물이 되비추는 하늘의 몫
	hull_light = Vector3(hl.r, hl.g, hl.b)
	if yard != null and yard.mats.has("hull"):
		for k in ["hull", "oar", "oars"]: if yard.mats.has(k): yard.mats[k].set_shader_parameter("sea_light", hull_light)
	for sm_ in smoke_mats:
		# 연기는 하늘빛을 받아 옅은 푸른 잿빛이다. 해가 나면 볕을 조금 더 받는다
		var sl := sky_mean.get_luminance()
		var sc := sky_mean.lerp(Color(sl, sl, sl), 0.45) * 1.15
		sm_.set_shader_parameter("smoke_col", Vector3(sc.r, sc.g, sc.b))
	if farm != null:
		var bk := clampf(float(m.sun_energy) / float(MOODS["sun"].sun_energy), 0.35 * minf(day, 1.0), 1.0)
		for fm in farm.mats: fm.set_shader_parameter("bounce", Vector3(0.30, 0.29, 0.17) * bk)
	if crops != null:
		for cm in crops.mats:
			cm.set_shader_parameter("cloud_shadow_k", m.cloud_shadow * minf(key, 1.0))
			cm.set_shader_parameter("night_tone", m.get("crop_tone", Vector3.ONE))
	if snowfall != null:
		snowfall.visible = season == "winter" and name == "cloud" and not _grass_inside and wx == null # 원해의 눈보라는 sea_weather.gd가 그린다
		snowfall.material_override.set_shader_parameter("flake_col", Vector3(sky_mean.r, sky_mean.g, sky_mean.b) * 1.25)
	if stream_mat != null:
		stream_mat.set_shader_parameter("sky_col", Vector3(sky_mean.r, sky_mean.g, sky_mean.b))
		# 비친 둑의 빛은 계절의 색을 띠고, 하늘이 어두워진 만큼 어두워진다. 고정해 두었을 때는 겨울 밤에 개울만 초록으로 빛났다 (#41)
		var bank: Vector3 = {"autumn": Vector3(0.080, 0.062, 0.030), "winter": Vector3(0.150, 0.165, 0.190)}.get(season, Vector3(0.055, 0.075, 0.040))
		if m.has("sun_alt"):
			var b0 := mood_base(name)
			var mean0: Color = ((b0.zenith as Color).srgb_to_linear() * 0.45 + (b0.horizon as Color).srgb_to_linear() * 0.55) * float(b0.air)
			bank *= clampf(sky_mean.get_luminance() / maxf(mean0.get_luminance(), 1e-4), 0.0, 1.2)
		stream_mat.set_shader_parameter("bank_col", bank)
	_apply_grade(m)
	redone += 1
	if dusk != null: dusk.apply(day)
	RenderingServer.global_shader_parameter_set("sun_dir", sd)
	# 땅과 물에 지는 구름의 그늘은 하늘과 같은 구름을 읽는다
	RenderingServer.global_shader_parameter_set("cloud_params", Vector4(m.cloud_cover, m.cloud_soft, 9000.0, 2200.0))
	RenderingServer.global_shader_parameter_set("cloud_wind", Vector2(9.0, 3.0))
	for tmat in [terrain_mat, terrain_far_mat, terrain_deep_mat, terrain_refl_mat, forest_mat]:
		if tmat != null: tmat.set_shader_parameter("cloud_shadow_k", m.cloud_shadow * minf(key, 1.0))
	if refl_env != null: _sync_refl_env()

# 시각을 셈하기 전의 값 (늦은 오후)
func mood_base(name: String) -> Dictionary:
	var m: Dictionary = MOODS[name].duplicate()
	m.merge(SEASON_MOODS.get(season, {}).get(name, {}), true)
	if wx != null and name == "cloud": m.merge(wx.sky(season), true)
	if _turn < 1.0 and name == mood: # 하늘이 덮이거나 개는 동안: 앞의 날씨와 섞는다
		var k := smoothstep(0.0, 1.0, _turn)
		for q in m: m[q] = lerp(_turn_from.get(q, m[q]), m[q], k)
	return m

# ---------------------------------------------------------------- 날씨가 바뀌는 동안 (sea_weather.gd)

var wx: SeaWeather # 원해에 나가 있는 동안만 있다. 흐린 날이 그 계절의 궂은 날이 된다
var rain_light := Vector3.ONE * 0.5 # 빗줄기와 눈발이 받는 하늘빛
var haze_now := Vector4.ZERO
var redone := 0 # 날씨, 시각, 계절을 새로 정한 횟수. 그때 집의 것이 다시 켜지므로, 원해에서는 sea.gd가 이 수를 보고 다시 숨긴다
var glint := 1.0 # 해와 달이 물과 물건에 반짝이는 세기. 궂은 날에는 sea_weather.gd가 끈다
var _turn := 1.0
var _turn_time := 1.0
var _turn_from := {}
var _turn_clear := 1.0

# 맑은 정도: 해가 나면 1, 흐리면 0
func clear_k() -> float:
	return lerpf(_turn_clear, 1.0 if mood == "sun" else 0.0, smoothstep(0.0, 1.0, _turn))

func turn_weather(name: String, time: float) -> void:
	_turn_clear = clear_k()
	_turn_from = mood_base(mood)
	_turn = 0.0
	_turn_time = time
	_bake_left = 0.0
	apply_mood(name)

func _tick_turn(dt: float) -> void:
	if _turn >= 1.0: return
	_turn = minf(_turn + dt / _turn_time, 1.0)
	if time_name != "flow": _bake_left -= dt
	apply_mood(mood)

var dusk: DuskLights # 저녁의 불빛 (#39)
var day_k := 1.0 # 늦은 오후에 견준 하늘빛의 밝기. 집 안에 드는 빛에 쓴다

# 해가 산 뒤로 지면 직사광을 끄고, 어두워지면 달빛으로 바꾼다. 직사광 하나로 두 빛을 이어 쓰되, 둘 다 꺼진 사이에 방향을 바꾼다.
# 달의 길은 Daylight.moon_at이 정하고, 하늘의 달과 별은 shaders/night_sky.gdshaderinc가 그린다 (#41)
func _key_light(m: Dictionary) -> void:
	var night := smoothstep(-3.4, -5.2, float(m.sun_alt)) # 봄의 한밤에도 해는 -5도까지만 내려간다. 그때에도 달빛이 다 차야 한다
	glint = lerpf(1.0, 0.25, night)
	sun.light_specular = glint # 달을 마주 보면 풀 밑의 땅이 잿빛으로 번들거렸다
	if night > 0.0:
		sun.light_color = Daylight.MOON_COLOR
		m.sun_energy = Daylight.MOON_ENERGY * NIGHT_MOON[season] * night * float(mood_base(mood).sun_energy) / float(MOODS["sun"].sun_energy)
	# 시각이 흐르는 동안 빛의 방향을 프레임마다 조금씩 돌리면 그림자를 매번 다시 그려서, 그림자의 가장자리와 풀밭이
	# 자글거렸다(멈췄을 때 3.1%, 흐를 때 10.3%). 그래서 방향은 멈춰 두고, 구름이 해를 가려 그림자가 사라진 동안에만 옮긴다.
	# 빛이 거의 없는 해질녘과, 버튼으로 빠르게 넘길 때에는 바로 따라간다 (Claude가 정한 결정)
	var u := {"alt": m.sun_alt, "az": m.sun_az}
	if time_name == "flow" and not _fast() and float(m.sun_energy) > 0.05 and (night > 0.0) == _key_night:
		if _pass_t >= PASS_OUT and not _pass_moved: # 구름이 해를 다 가렸다
			_pass_moved = true
			_key_clock = fposmod(clock + flow_speed * _pass_wait * 0.5, 24.0)
		u = Daylight.sun_at(_key_clock, season, mood_base(mood).sun_rot)
	else: _key_clock = clock
	_key_night = night > 0.0
	if _key_night:
		var mo := Daylight.moon_at(u)
		sun.rotation_degrees = Vector3(-maxf(mo.alt, 16.0), 180.0 - mo.az, 0)
	else: sun.rotation_degrees = Vector3(-maxf(u.alt, 3.0), 180.0 - float(u.az), 0)
	m.sun_energy = float(m.sun_energy) * _pass_k()

# 밤하늘 (#41, Claude가 정한 결정): 별과 오로라는 맑은 날에만 보인다. 여름과 봄의 밤은 이 위도에서 완전히 어두워지지 않으므로 별이 드물고
# 오로라가 없다. 오로라의 세기는 천천히 커졌다 작아진다.
const STARS := {"summer": 0.45, "autumn": 1.0, "winter": 1.0, "spring": 0.35}
const AURORA := {"summer": 0.0, "autumn": 0.75, "winter": 1.0, "spring": 0.0}
# 눈밭에 맞춘 노출로는 겨울밤의 눈이 아닌 것(사람, 배, 물)이 모두 까맣다. 땅이 받는 하늘빛을 올리고 달빛을 낮춰 차이를 줄인다
const NIGHT_AMB := {"summer": 1.35, "autumn": 2.1, "winter": 2.6, "spring": 1.2}
const NIGHT_MOON := {"summer": 1.0, "autumn": 1.0, "winter": 0.75, "spring": 1.0}

var crop_night := Vector3.ONE if OS.get_cmdline_user_args().has("--cropnight=0") else Vector3(0.56, 0.59, 0.66) # 시험용: --cropnight=0이면 전의 밤 밭
var tree_front_max := 0.0 if OS.get_cmdline_user_args().has("--moonfront=0") else 0.6 # 시험용: --moonfront=0이면 전의 달빛 숲

func _night_lift(m: Dictionary) -> void:
	var k := smoothstep(-1.0, -5.0, float(m.sun_alt))
	m["amb"] = float(m.get("amb", 1.0)) * lerpf(1.0, NIGHT_AMB[season], k)
	m["far_light"] = float(m.get("far_light", 1.0)) * lerpf(1.0, 1.5, k) # 건너편 벽이 까만 판이 되지 않게
	# 나무는 따로 낮춘다: 벽과 같은 값으로 밝히면 달밤의 자작나무 잎이 스스로 빛나는 종이처럼 보였다. 해가 낮을 때도 역광의 잎이
	# 바위보다 훨씬 밝아 떠 보였다 (독립 평가). 두 값을 곱해 밤에 0.26배로 낮춘 판은 나무가 까만 구멍이 되어, 다른 평가자가 밤의
	# 열한 쌍 가운데 열에서 낮추기 전의 판을 골랐다. 그래서 밤에는 하나의 값으로 두고, 벽을 밝히기 전의 밝기까지만 낮춘다
	m["tree_light"] = lerpf(lerpf(1.0, 0.82, smoothstep(9.0, 2.0, float(m.sun_alt))), 1.0 / 1.5, k)
	# 달을 등지고 보는 나무는 달빛을 정면으로 받는다. 위의 값만으로는 달빛을 받는 서쪽 숲이 그 뒤의 절벽보다 어두웠다. 그쪽을 볼 때만
	# 벽과 같은 값 가까이로 되돌린다. 먼 나무는 잎 하나하나가 보이지 않아 종이처럼 뜨지 않으므로 벽을 밝힌 만큼 함께 밝힌다:
	# 낮에는 먼 나무가 바위의 0.6배로 밝은데, 밤에는 0.18배여서 검은 구멍으로 보였다 (#41, Claude가 정한 결정)
	m["tree_front"] = tree_front_max * k
	m["tree_far"] = lerpf(1.0, 1.5 if tree_front_max > 0.0 else 1.0, k)
	# 익은 곡식은 풀보다 네 배쯤 밝은 물건이다. 낮에는 밝은 쪽을 누르는 화면의 곡선 때문에 1.6배로만 보이는데, 어두운 밤에는 눌리지 않아서
	# 5.1배로 벌어지고 밭만 홀로 빛나는 듯했다(독립 평가자 둘). 사람의 눈은 어두울 때 노란색을 더 어둡게 본다 (#41, Claude가 정한 결정)
	m["crop_tone"] = Vector3.ONE.lerp(crop_night, k)

var night_test := Vector3.ONE # 시험용: 별, 달, 오로라에 곱하는 값
var _night_k := 0.0

func _night_sky(m: Dictionary) -> void:
	var stars := 0.0
	var moon := Vector4(0, 1, 0, 0)
	_night_k = 0.0
	if m.has("sun_alt"):
		var alt: float = m.sun_alt
		var clear := clear_k()
		_night_k = smoothstep(-3.0, -6.0, alt) * clear * night_test.z
		stars = smoothstep(-2.0, -5.5, alt) * STARS[season] * clear * night_test.x
		var mo := Daylight.moon_at({"az": m.sun_az})
		var d := Daylight.dir(mo.alt, mo.az)
		moon = Vector4(d.x, d.y, d.z, smoothstep(3.0, -3.5, alt) * lerpf(0.25 if wx == null else 0.05, 1.0, clear) * night_test.y)
	RenderingServer.global_shader_parameter_set("sky_moon", moon)
	_night = Vector4(stars, Daylight.sidereal(clock, season, mood_base(mood).sun_rot), 0.0, 0.10 * smoothstep(-1.0, -5.0, float(m.get("sun_alt", 90.0))) * clear_k())
	_aurora_flow()

var _night := Vector4.ZERO
func _aurora_flow() -> void: # 프레임마다 (전역 값이라 큐브맵을 다시 굽지 않는다)
	var t := Time.get_ticks_msec() / 1000.0 if aurora_clock < 0.0 else aurora_clock
	_night.z = 0.16 * _night_k * AURORA[season] * (0.72 + 0.28 * sin(t * 0.071) * sin(t * 0.029 + 1.0))
	RenderingServer.global_shader_parameter_set("sky_night", _night)
var aurora_clock := -1.0

# 산의 그늘과 벽에 남는 볕 (#39, mountain_shade.gd): 해가 낮아질수록 먼 벽에 산의 그늘을 넣는다. 마당의 직사광은 해가 산등성이에
# 닿으면 꺼지지만 벽의 위쪽에는 해가 지평선에 닿을 때까지 볕이 남으므로, 마당에서 빠진 만큼의 볕을 먼 벽에 따로 더한다.
const SHADE_STEP := 0.20 # 해가 이만큼(도) 움직이면 그늘을 다시 셈한다
var shade_tex: ImageTexture
var _shade_dir := Vector3.ZERO
var _shade_job := -1
var _shade_out: Image
var sunset_test := 1.0 # 시험용: 0이면 산의 그늘과 노을의 공기를 넣지 않는다

func _far_sun(m: Dictionary, dir: Vector3) -> void:
	var k := 0.0
	var res := Vector3.ZERO
	var hs: Vector3 = m.get("haze_sun", Vector3.ZERO)
	var hb: Vector3 = m.get("haze_back", Vector3.ONE)
	if m.has("sun_alt") and sunset_test > 0.0:
		var alt: float = m.sun_alt
		var night := smoothstep(-3.4, -5.2, alt)
		k = (1.0 - smoothstep(0.5, 0.95, float(m.p))) * (1.0 - night)
		var base: float = mood_base(mood).sun_energy
		var full: float = maxf(m.far_energy, base * 0.95 * smoothstep(-1.5, 1.0, alt)) if m.p < 0.12 else float(m.far_energy)
		var left := maxf(full - (0.0 if _key_night else float(m.sun_energy)), 0.0)
		res = _lin(m.far_col).lerp(Vector3(1.0, 0.56, 0.26), 0.7) * left * 1.35 # 그대로 쓰면 바위벽이 벽돌색이 된다
		if k > 0.0: _shade(dir)
	else:
		hs = Vector3.ZERO
		hb = Vector3.ONE
	RenderingServer.global_shader_parameter_set("far_sun", Vector4(res.x, res.y, res.z, k))
	RenderingServer.global_shader_parameter_set("haze_sun", hs)
	RenderingServer.global_shader_parameter_set("haze_back", hb)
	var az := Vector2(dir.x, dir.z).normalized()
	RenderingServer.global_shader_parameter_set("haze_az", Vector4(az.x, az.y, k * lerpf(0.4, 1.0, clear_k()), 0.0))

func _shade(dir: Vector3) -> void:
	if _far_h.is_empty(): return
	if shade_tex == null or time_name != "flow": # 멈춘 시각은 바로 셈한다
		if shade_tex == null or not dir.is_equal_approx(_shade_dir):
			_shade_dir = dir
			_shade_set(MountainShade.image(MountainShade.sweep(_far_h, _fn.x, _fn.y, _fs, dir), _fn.x, _fn.y))
		return
	if _shade_job >= 0 or rad_to_deg(dir.angle_to(_shade_dir)) < SHADE_STEP: return
	_shade_dir = dir
	_shade_job = WorkerThreadPool.add_task(func() -> void:
		_shade_out = MountainShade.image(MountainShade.sweep(_far_h, _fn.x, _fn.y, _fs, dir), _fn.x, _fn.y))

func _tick_shade() -> void:
	if _shade_job < 0 or not WorkerThreadPool.is_task_completed(_shade_job): return
	WorkerThreadPool.wait_for_task_completion(_shade_job)
	_shade_job = -1
	if time_name == "flow": _shade_set(_shade_out)

func _shade_set(img: Image) -> void:
	if shade_tex != null:
		shade_tex.update(img)
		return
	shade_tex = ImageTexture.create_from_image(img)
	var r := Vector4(_f0.x - 0.5 * _fs, _f0.y - 0.5 * _fs, 1.0 / (_fn.x * _fs), 1.0 / (_fn.y * _fs))
	for mt in [terrain_far_mat, terrain_deep_mat, terrain_refl_mat, forest_mat, water_mat]:
		if mt == null: continue
		mt.set_shader_parameter("mtn_shade", shade_tex)
		mt.set_shader_parameter("mtn_rect", r)

func _exit_tree() -> void:
	if _shade_job >= 0: WorkerThreadPool.wait_for_task_completion(_shade_job)

# 시각이 흐를 때 해를 지나가는 구름: 2.6초 동안 가리고, 0.8초 머물고, 3.4초 동안 걷힌다. 그 사이의 간격은 24~40초다
const PASS_OUT := 2.6
const PASS_HOLD := 0.8
const PASS_IN := 3.4
const PASS_DIM := 0.06
var _pass_t := -1.0 # 0보다 작으면 구름이 없다
var _pass_wait := 30.0
var _pass_moved := false
var _key_clock := 15.0
var _key_night := false

func _pass_k() -> float:
	if _pass_t < 0.0: return 1.0
	var k := smoothstep(0.0, PASS_OUT, _pass_t) - smoothstep(PASS_OUT + PASS_HOLD, PASS_OUT + PASS_HOLD + PASS_IN, _pass_t)
	return lerpf(1.0, PASS_DIM, k)

func start_pass() -> void:
	_pass_t = 0.0
	_pass_moved = false
	_pass_wait = randf_range(24.0, 40.0)

func _tick_pass(dt: float) -> void:
	if _pass_t < 0.0:
		_pass_wait -= dt
		if _pass_wait <= 0.0: start_pass()
	else:
		_pass_t += dt
		if _pass_t > PASS_OUT + PASS_HOLD + PASS_IN: _pass_t = -1.0

# 화면의 색 보정: 톤 매핑, 노출, 채도, 대비. grade_test는 시험(--test=tones)에서 값을 덮어쓸 때만 쓴다.
var grade_test := {}

func _apply_grade(m: Dictionary) -> void:
	var g := m.duplicate()
	g.merge(grade_test, true)
	env.tonemap_mode = int(g.get("tonemap", Environment.TONE_MAPPER_ACES)) as Environment.ToneMapper
	env.tonemap_white = g.get("white", 6.0)
	env.adjustment_saturation = g.saturation
	env.adjustment_contrast = g.contrast
	exposure_out = g.exposure
	saturation_out = g.saturation
	contrast_out = g.contrast
	env.tonemap_exposure = exposure_out
	# 볕 든 풀밭과 자갈에서 되비친 빛이 그늘진 바위를 밝힌다. 엔진은 이 빛을 셈하지 않아서 해가 나는 날의 바위 그늘이 거의 검었다 (#30)
	RenderingServer.global_shader_parameter_set("rock_fill", g.get("rock_fill", 0.0) * minf(float(g.get("day", 1.0)), 1.0))
	sun.light_energy = g.sun_energy
	bounce = 0.11 * clampf(float(g.get("day", 1.0)), 0.12, 1.0) * bounce_test
	if sky_mat.get_shader_parameter("sky_light") != g.get("sky_light", 1.0): sky_mat.set_shader_parameter("sky_light", g.get("sky_light", 1.0))
	# 하늘빛을 올리면 숲과 먼 산까지 밝아져 바랜다. 숲(가까운 나무와 먼 그림)과 먼 산은 따로 되돌린다
	far_light = g.get("far_light", 1.0)
	tree_light = far_light * float(g.get("tree_light", 1.0))
	tree_front = float(g.get("tree_front", 0.0))
	tree_far = float(g.get("tree_far", 1.0))
	_apply_far_light()
	_apply_hall_light(g.get("sky_light", 1.0) * float(g.get("amb", 1.0)))
	# 노출을 올린 만큼 눈에 보이는 하늘과 안개를 낮춰서(air), 구름의 층과 산의 윤곽을 전과 같게 남긴다.
	# 안개의 대기 원근은 땅을 비추는 큐브맵(sky_light를 곱한 것)에서 색을 읽는다. 그대로 두면 하늘빛을 올린 만큼 안개도
	# 밝아져 먼 산이 하얗게 바랜다. 그래서 큐브맵에서 읽는 몫을 줄이고, 안개의 두 몫이 똑같이 air배가 되게 한다 (#29)
	var air: float = g.get("air", 1.0)
	var amb: float = g.get("amb", 1.0)
	var aerial: float = m.aerial * air / (g.get("sky_light", 1.0) * amb)
	_sky_misc(g)
	env.fog_aerial_perspective = aerial
	env.fog_light_energy = air * (1.0 - m.aerial) / (1.0 - aerial)
	# 낮은 곳에 짙은 공기 (shaders/haze.gdshaderinc)
	var hc: Color = (m.haze_color as Color).srgb_to_linear() * air
	haze_now = Vector4(hc.r, hc.g, hc.b, m.haze)
	RenderingServer.global_shader_parameter_set("haze", haze_now)
	_apply_mist(g, hc)
	_apply_wisps(m)

var far_light := 1.0
var bounce := 0.0 # 주인공의 옷이 땅에서 되받는 빛 (hero.gd의 set_bounce)
var bounce_test := 1.0
var tree_far := 1.0 # 먼 나무에 더 곱하는 값 (_night_lift)
var tree_front := 0.0 # 달을 등지고 보는 나무를 더 밝히는 정도 (_night_lift)
var tree_light := 1.0 # 숲과 가까운 나무 (_night_lift)
var hall_probe: ReflectionProbe
var hall_door: OmniLight3D
var flame_mat: ShaderMaterial
var hall_k := 1.0

# 집 안의 빛은 대부분 하늘의 주변광에서 온다: 프로브의 주변광을 0으로 꺼도 화면의 평균 밝기가 41.1에서 40.3으로만 바뀐다.
# 그래서 바깥의 하늘빛(sky_light)을 1.35배로 올리면 집 안도 함께 밝아진다. 집 안의 다른 빛(화덕, 문, 프로브, 불꽃)도 같은
# 배율로 올리고 집 안의 노출을 그만큼 낮추면(main.gd), 사용자가 좋다고 한 집 안의 화면이 그대로 남는다 (#29)
const HALL_AMBIENT := 0.38
const HALL_HEARTH := 1.7
const HALL_DOOR := 0.9
const HALL_PROBE := 0.35

const HALL_POW := 0.7 # 하늘빛이 실내의 모든 빛을 똑같이 올리지는 않아서, 그대로 나누면 집 안이 전보다 어두워진다

# 해의 원반은 마당의 직사광이 꺼지면 함께 사라진다. 원반만 남으면 해가 보이는데 볕이 없는 그림이 된다 (#39)
func _sky_misc(m: Dictionary) -> void:
	var disc: float = float(m.sun_disc) * (smoothstep(0.0, 0.5, float(m.key)) if m.has("key") else 1.0)
	RenderingServer.global_shader_parameter_set("sky_misc", Vector4(m.sun_glow, m.get("air", 1.0), disc, m.get("amb", 1.0)))

func _apply_hall_light(sky_light: float) -> void:
	var k := pow(sky_light, HALL_POW)
	hall_k = k
	if hall_probe == null: return
	hall_probe.ambient_color_energy = HALL_AMBIENT * k
	hearth_base = HALL_HEARTH * k
	hall_door.light_energy = HALL_DOOR * k * day_k
	hall_probe.intensity = HALL_PROBE * day_k
	for r in room_lights: r[0].set(r[1], r[2] * (1.0 if r.size() > 3 else k) * day_k)
	flame_mat.set_shader_parameter("gain", k)

# 창고 안의 빛 (#20): 하늘의 주변광을 프로브로 덮고, 문으로 드는 하늘빛과 안쪽까지 번진 옅은 빛을 둔다. half는 안의 반폭과 반깊이다.
const ROOM_AMBIENT := 0.34
const ROOM_DOOR := 2.0
const ROOM_FILL := 0.40
var room_lights := [] # [노드, 속성, 기준 값]

func room_light(tf: Transform3D, half: Vector2, floor_h: float, top: float) -> void:
	var pad := 0.5
	var probe := ReflectionProbe.new()
	probe.size = Vector3(half.x * 2.0 + pad * 2.0, top - floor_h + 1.0, half.y * 2.0 + pad * 2.0)
	probe.transform = tf * Transform3D(Basis(), Vector3(0, (top + floor_h) * 0.5, 0))
	probe.origin_offset = Vector3(0, -0.4, 0)
	probe.interior = true
	probe.box_projection = true
	probe.ambient_mode = ReflectionProbe.AMBIENT_COLOR
	probe.ambient_color = Color(0.44, 0.43, 0.41)
	probe.intensity = 0.35
	probe.blend_distance = 0.35
	probe.max_distance = 14.0
	probe.update_mode = ReflectionProbe.UPDATE_ONCE
	probe.reflection_mask = INTERIOR_LAYER
	probe.cull_mask = 0xFFFFF & ~REFLECT_LAYER
	_add("interior", probe)
	room_lights.append([probe, "ambient_color_energy", ROOM_AMBIENT])
	for q in [[Vector3(0, floor_h + 1.35, half.y - 0.35), ROOM_DOOR, 6.0, Color(0.80, 0.86, 0.95)], [Vector3(0, floor_h + 1.9, -half.y * 0.35), ROOM_FILL, 5.5, Color(0.95, 0.90, 0.82)]]:
		var l := OmniLight3D.new()
		l.position = tf * q[0]
		l.light_color = q[3]
		l.light_specular = 0.15
		l.omni_range = q[2]
		l.omni_attenuation = 1.2
		l.shadow_enabled = false
		l.light_cull_mask = INTERIOR_LAYER
		_add("interior", l)
		room_lights.append([l, "light_energy", q[1]])
	room_lights.append([probe, "intensity", 0.35, true])

func _apply_far_light() -> void:
	for tmat in [terrain_mat, terrain_far_mat, terrain_deep_mat, terrain_refl_mat]:
		if tmat != null: tmat.set_shader_parameter("far_light", far_light)
	var toward: Vector3 = sun.transform.basis.z.normalized()
	var front := Vector4(toward.x, toward.y, toward.z, tree_front)
	if forest_mat != null:
		forest_mat.set_shader_parameter("tone", tree_light)
		forest_mat.set_shader_parameter("tone_far", tree_light * tree_far)
		forest_mat.set_shader_parameter("moon_front", front)
	for l in leaf_mats:
		l.set_shader_parameter("tone", tree_light)
		l.set_shader_parameter("moon_front", front)
	for t in tree_mats:
		# 재질의 색은 sRGB로 적으므로 선형으로 바꿔 곱해야 셰이더의 tone과 같은 만큼 어두워진다
		var c: Color = (t[1] as Color).srgb_to_linear()
		t[0].albedo_color = Color(c.r * tree_light, c.g * tree_light, c.b * tree_light, c.a).linear_to_srgb()

# ---------------------------------------------------------------- 땅과 피요르드


func _load_terrain() -> void:
	terrain = JSON.parse_string(FileAccess.get_file_as_string("res://data/terrain.json"))
	_tb = FileAccess.get_file_as_bytes("res://data/terrain.bin")
	var n: Dictionary = terrain.near
	_n0 = Vector2(n.x0, n.z0)
	_ns = n.step
	_nn = Vector2i(int(n.nx), int(n.nz))
	_near_h = _bytes(int(n.off), _nn.x * _nn.y * 4).to_float32_array()
	var f: Dictionary = terrain.far
	_f0 = Vector2(f.x0, f.z0)
	_fs = f.step
	_fn = Vector2i(int(f.nx), int(f.nz))
	_far_h = _bytes(int(f.off), _fn.x * _fn.y * 4).to_float32_array()
	if terrain.has("hill"):
		var hl: Dictionary = terrain.hill
		_hill = Vector4(hl.x0, hl.z0, hl.step, 0.0)
		_hn = Vector2i(int(hl.nx), int(hl.nz))
		_hill_h = _bytes(int(hl.off), _hn.x * _hn.y * 4).to_float32_array()
	if terrain.has("fine"):
		var fi: Dictionary = terrain.fine
		_i0 = Vector2(fi.x0, fi.z0)
		_is = fi.step
		_in = Vector2i(int(fi.nx), int(fi.nz))
		_fine_h = _bytes(int(fi.off), _in.x * _in.y * 4).to_float32_array()
	var g: Dictionary = terrain.grass
	_g0 = Vector2(g.x0, g.z0)
	_gs = g.step
	_gn = Vector2i(int(g.nx), int(g.nz))
	_grass_d = _bytes(int(g.off), _gn.x * _gn.y)
	var hp: Array = terrain.house.pos
	house_pos = Vector3(hp[0], hp[1], hp[2])
	house_yaw = terrain.house.yaw
	# 걸을 수 있는 범위의 테두리: 벽처럼 막는다. 거의 정면으로 가면 서고, 비스듬히 가면 따라 걷는다.
	var loop: Array = terrain.boundary
	for i in loop.size():
		var a := Vector2(loop[i][0], loop[i][1])
		var b := Vector2(loop[(i + 1) % loop.size()][0], loop[(i + 1) % loop.size()][1])
		var o := {"seg": true, "wall": true, "a": a, "b": b, "r": 0.0}
		bounds.append(o)
		_add_cells(_bound_cells, o)
	# 주인공이 갈 수 있는 범위: 걸을 수 있는 땅에 허리 깊이까지의 물가를 더한 것 (bake.py의 wade_mask). 풀과 나무의 자리와
	# 짐승은 위의 테두리를 쓴다
	loop = terrain.walk
	for i in loop.size():
		var a := Vector2(loop[i][0], loop[i][1])
		var b := Vector2(loop[(i + 1) % loop.size()][0], loop[(i + 1) % loop.size()][1])
		_add_cells(_walk_cells, {"seg": true, "wall": true, "a": a, "b": b, "r": 0.0})

# 막는 선을 4 m 칸에 나눠 담는다. 테두리와 울타리(farm.gd)처럼 선이 많은 것은 여기에 담아서, 프레임마다 주인공이 있는
# 칸의 선만 본다.
func add_wall(o: Dictionary) -> void:
	_add_cells(_bound_cells, o)
	_add_cells(_walk_cells, o)

func _add_cells(cells: Dictionary, o: Dictionary) -> void:
	var lo := Vector2(minf(o.a.x, o.b.x), minf(o.a.y, o.b.y)) - Vector2.ONE * 1.5
	var hi := Vector2(maxf(o.a.x, o.b.x), maxf(o.a.y, o.b.y)) + Vector2.ONE * 1.5
	for cx in range(floori(lo.x / BOUND_CELL), floori(hi.x / BOUND_CELL) + 1):
		for cz in range(floori(lo.y / BOUND_CELL), floori(hi.y / BOUND_CELL) + 1):
			var key := Vector2i(cx, cz)
			if not cells.has(key): cells[key] = []
			cells[key].append(o)

func _bytes(off: int, n: int) -> PackedByteArray:
	return _tb.slice(off, off + n)

# 땅의 높이. 걸을 수 있는 곳과 그 둘레(가까운 격자)는 그려진 메시와 같은 삼각형으로 찾는다. 그래서 발이 그려진
# 땅에 맞는다. 집 쪽 비탈은 그려진 삼각형에서 잰 4 m 격자(pipeline/terrain/hill.py), 그 밖은 32 m 격자에서 겹선형으로 찾는다
# (32 m 격자는 그려진 메시와 가운데 값으로 1.5 m, 가장 크게는 13 m 다르다).
func height(x: float, z: float) -> float:
	# 갈라진 바위 자리(#30)는 촘촘한 격자에서 찾는다. 걸을 수 있는 땅은 여기에 들지 않는다.
	if _in.x > 0:
		var gx := (x - _i0.x) / _is
		var gz := (z - _i0.y) / _is
		if gx >= 0.0 and gz >= 0.0 and gx < _in.x - 1 and gz < _in.y - 1:
			var ii := int(gx)
			var ij := int(gz)
			var iq := ij * _in.x + ii
			return lerpf(lerpf(_fine_h[iq], _fine_h[iq + 1], gx - ii), lerpf(_fine_h[iq + _in.x], _fine_h[iq + _in.x + 1], gx - ii), gz - ij)
	var fx := (x - _n0.x) / _ns
	var fz := (z - _n0.y) / _ns
	if fx >= 0.0 and fz >= 0.0 and fx <= _nn.x - 1 and fz <= _nn.y - 1:
		var i := mini(int(fx), _nn.x - 2)
		var j := mini(int(fz), _nn.y - 2)
		var u := fx - i
		var v := fz - j
		var k := j * _nn.x + i
		var h00 := _near_h[k]
		var h10 := _near_h[k + 1]
		var h01 := _near_h[k + _nn.x]
		var h11 := _near_h[k + _nn.x + 1]
		if u >= v: return h00 + u * (h10 - h00) + v * (h11 - h10)
		return h00 + v * (h01 - h00) + u * (h11 - h01)
	if _hn.x > 0:
		fx = (x - _hill.x) / _hill.z
		fz = (z - _hill.y) / _hill.z
		if fx >= 0.0 and fz >= 0.0 and fx < _hn.x - 1 and fz < _hn.y - 1:
			var hi := int(fx)
			var hq := int(fz) * _hn.x + hi
			return lerpf(lerpf(_hill_h[hq], _hill_h[hq + 1], fx - hi), lerpf(_hill_h[hq + _hn.x], _hill_h[hq + _hn.x + 1], fx - hi), fz - int(fz))
	fx = clampf((x - _f0.x) / _fs, 0.0, _fn.x - 1.001)
	fz = clampf((z - _f0.y) / _fs, 0.0, _fn.y - 1.001)
	var fi := int(fx)
	var fj := int(fz)
	var fu := fx - fi
	var fv := fz - fj
	var q := fj * _fn.x + fi
	var top := lerpf(_far_h[q], _far_h[q + 1], fu)
	var bot := lerpf(_far_h[q + _fn.x], _far_h[q + _fn.x + 1], fu)
	return lerpf(top, bot, fv)

# 풀이 날 확률(0~1): 뭍이고, 자갈과 바위, 흙, 숲의 바닥이 아니고, 바위와 나무 밑이 아닌 곳 (bake.py가 굽는다)
func grass_density(x: float, z: float) -> float:
	var i := int((x - _g0.x) / _gs)
	var j := int((z - _g0.y) / _gs)
	if i < 0 or j < 0 or i >= _gn.x or j >= _gn.y: return 0.0
	return _grass_d[j * _gn.x + i] / 255.0

func _tex_from(info: Dictionary, format: int, bpp: int) -> ImageTexture:
	var w := int(info.px[0])
	var h := int(info.px[1])
	var img := Image.create_from_data(w, h, false, format, _bytes(int(info.off), w * h * bpp))
	img.generate_mipmaps()
	return ImageTexture.create_from_image(img)

func _terrain() -> void:
	# 땅의 메시: 가까운 격자(1 m) 4조각과, 그 둘레에서 3 km 밖까지 퍼지는 고리 12조각. 카메라 뒤의 조각은 그리지 않는다.
	var tm := _shader_mat("res://shaders/terrain.gdshader")
	var sp: Dictionary = terrain.splat
	tm.set_shader_parameter("splat", _tex_from(sp, Image.FORMAT_RGBA8, 4))
	tm.set_shader_parameter("splat_rect", Vector4(sp.x0, sp.z0, sp.w, sp.h))
	if terrain.has("far_map") and ResourceLoader.exists("res://assets/terrain/far.png"):
		var fm: Dictionary = terrain.far_map
		tm.set_shader_parameter("far_map", load("res://assets/terrain/far.png"))
		tm.set_shader_parameter("far_rect", Vector4(fm.x0, fm.z0, fm.size, fm.size))
	# 물가의 자갈 (tools/make_pebbles.py, #31)
	tm.set_shader_parameter("peb_col", load("res://assets/ground/pebbles_col.png"))
	tm.set_shader_parameter("peb_nrm", load("res://assets/ground/pebbles_nrm.png"))
	# 길바닥의 흙 (tools/make_dirt.py, #31)
	tm.set_shader_parameter("dirt_col", load("res://assets/ground/dirt_col.png"))
	tm.set_shader_parameter("dirt_nrm", load("res://assets/ground/dirt_nrm.png"))
	tm.set_shader_parameter("turf_col", load("res://assets/ground/turf_col.png"))
	tm.set_shader_parameter("turf_nrm", load("res://assets/ground/turf_nrm.png"))
	tm.set_shader_parameter("cliff_map", load("res://assets/ground/cliff.png"))
	tm.set_shader_parameter("joint_map", load("res://assets/ground/cliff.png"))
	var lt := _ledge_edge_tex()
	if lt != null:
		tm.set_shader_parameter("ledge_edge", lt)
		tm.set_shader_parameter("ledge_rect", Vector4(_i0.x - 0.5 * _is, _i0.y - 0.5 * _is, _in.x * _is, _in.y * _is))
	terrain_mat = tm
	if not farm.info.is_empty():
		tm.set_shader_parameter("farm_tex", farm.ground_tex())
		for pl in farm.info.plots:
			if farm.info.has("wallow"): tm.set_shader_parameter("wallow", Vector3(farm.info.wallow[0], farm.info.wallow[1], farm.info.wallow[2]))
			if pl.name == "pigsty": tm.set_shader_parameter("pen", Vector4(pl.rect[0], pl.rect[1], pl.rect[2], pl.rect[3]))
	if not house_info.is_empty():
		tm.set_shader_parameter("house", Vector4(house_pos.x, house_pos.z, cos(house_yaw), sin(house_yaw)))
		tm.set_shader_parameter("house_half", house_half())
		var pth := house_path()
		tm.set_shader_parameter("path_a", pth[0])
	terrain_refl_mat = tm.duplicate()
	var rs := Shader.new()
	rs.code = (tm.shader as Shader).code.replace("shader_type spatial;", "shader_type spatial;\n#define REFLECT_PASS\n#define FAR_SUN")
	terrain_refl_mat.shader = rs
	terrain_far_mat = tm.duplicate()
	var fs := Shader.new()
	fs.code = (tm.shader as Shader).code.replace("shader_type spatial;", "shader_type spatial;\n#define FAR_SUN")
	terrain_far_mat.shader = fs
	# 물에 가려 거의 보이지 않는 깊은 바닥 (pipeline/terrain/deep.py가 삼각형의 차례를 나눠 둔다): 진흙색만 셈한다 (#26, Claude가 정한 결정)
	terrain_deep_mat = tm.duplicate()
	var ds := Shader.new()
	ds.code = (tm.shader as Shader).code.replace("shader_type spatial;", "shader_type spatial;\n#define DEEP_PASS\n#define FAR_SUN")
	terrain_deep_mat.shader = ds
	for c in terrain.chunks:
		await breathe()
		var arr := []
		arr.resize(Mesh.ARRAY_MAX)
		arr[Mesh.ARRAY_VERTEX] = _bytes(int(c.pos[0]), int(c.pos[1])).to_vector3_array()
		arr[Mesh.ARRAY_NORMAL] = _bytes(int(c.nrm[0]), int(c.nrm[1])).to_vector3_array()
		var n := int(c.idx[1]) / 12 # 삼각형의 수
		var cut: Array = c.cut if c.has("cut") and not "--deep=0" in OS.get_cmdline_user_args() else [n, n] # --deep=0: 시험용으로 모두 땅의 셰이더로 그린다
		var mesh := _part_mesh(arr, c, 0, int(cut[0]))
		var far := String(c.name).begins_with("far")
		if mesh != null:
			var mi := MeshInstance3D.new()
			mi.mesh = mesh
			mi.material_override = terrain_far_mat if far else tm
			# 땅은 그림자를 드리우지 않는다. 한 조각이 넓어서, 그림자를 그릴 때마다 조각 전체를 다시 그리기 때문이다.
			# 받는 그림자는 그대로다.
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			if far: mi.layers = 1 | FAR_LAYER
			_add("terrain", mi)
		var low := _part_mesh(arr, c, int(cut[0]), n)
		if low != null:
			var mi := MeshInstance3D.new()
			mi.mesh = low
			mi.material_override = terrain_deep_mat
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			mi.layers = 1 | FAR_LAYER
			_add("terrain", mi)
		# 물에 비친 그림을 그리는 판: 같은 메시를 물 밑을 잘라내는 셰이더로 그린다 (반사 카메라만 본다)
		var refl := mesh if int(cut[1]) == int(cut[0]) else _part_mesh(arr, c, 0, int(cut[1]))
		if refl == null: continue
		var mr := MeshInstance3D.new()
		mr.mesh = refl
		mr.material_override = terrain_refl_mat
		mr.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mr.layers = REFLECT_LAYER
		_add("water", mr)

# 땅의 조각에서 삼각형 from번부터 to번 앞까지의 메시. 쓰지 않는 꼭짓점은 뺀다
func _part_mesh(arr: Array, c: Dictionary, from: int, to: int) -> ArrayMesh:
	if to <= from: return null
	var idx := _bytes(int(c.idx[0]) + from * 12, (to - from) * 12).to_int32_array()
	var part := arr.duplicate()
	if (to - from) * 12 < int(c.idx[1]):
		var vs: PackedVector3Array = arr[Mesh.ARRAY_VERTEX]
		var ns: PackedVector3Array = arr[Mesh.ARRAY_NORMAL]
		var at := PackedInt32Array()
		at.resize(vs.size())
		at.fill(-1)
		var pv := PackedVector3Array()
		var pn := PackedVector3Array()
		for i in idx.size():
			var k := idx[i]
			if at[k] < 0:
				at[k] = pv.size()
				pv.append(vs[k])
				pn.append(ns[k])
			idx[i] = at[k]
		part[Mesh.ARRAY_VERTEX] = pv
		part[Mesh.ARRAY_NORMAL] = pn
	part[Mesh.ARRAY_INDEX] = idx
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, part)
	return mesh

# 물체가 땅에 닿는 자리 (#21, #30, Claude가 정한 결정): 바위, 기둥, 벽, 울타리의 밑동에 가까운 정도를 그림 한 장(한 칸 12.5 cm)에 적고,
# 땅의 셰이더가 그 자리를 어둡게 칠한다. 화면에서 계산하는 그늘(SSAO)만으로는 옅어서, 물체가 땅에 얹힌 듯 떠 보였다(독립 평가자들의
# 지적). 바위와 마당의 물건은 메시의 삼각형이 땅의 면을 지나는 선을 찾아 적고(_contact_lines), 벽과 울타리, 나무는 길을 막는 자료
# (obstacles, add_wall)를 쓴다. 바위도 길을 막는 원으로 칠해 보았지만, 바위의 실제 테두리와 어긋나 그늘이 바위 밑에 숨었다.
# 밑동의 둘레에는 밟히지 않고 베이지 않은 키 큰 풀도 심는다(_foot_tufts).
const FEET_RECT := Rect2(-72.0, -66.0, 224.0, 104.0)
const FEET_STEP := 0.125
var feet := [] # [a, b, r, 닿는 그늘의 폭, 풀을 심는가, (바위의 가운데)]

func _collect_feet() -> void:
	for o in obstacles:
		if o.has("box") or o.has("inside"): continue
		if o.has("seg"):
			var post: bool = (o.a as Vector2).is_equal_approx(o.b)
			if indoors(o.a.x, o.a.y) and indoors(o.b.x, o.b.y): continue
			feet.append([o.a, o.b, maxf(0.05, o.r - (0.08 if post else 0.0)), 0.40 if post else 0.55, post])
	var seen := {}
	for key in _bound_cells:
		for o in _bound_cells[key]:
			if not o.has("fence"): continue
			var id := [o.a, o.b]
			if seen.has(id): continue
			seen[id] = true
			var thin: bool = o.r <= Farm.WALL_R
			feet.append([o.a, o.b, 0.04 if thin else o.r, 0.32 if thin else 0.5, not thin])

# 메시가 땅의 면(3 cm 위)을 지나는 선분을 feet에 더한다. 메시의 높이가 땅에서 먼 삼각형은 땅의 높이를 찾지 않고 넘긴다
func _contact_lines(mi: MeshInstance3D, tufts: bool) -> void:
	if mi.mesh == null or mi.layers & 1 == 0: return
	var tf := mi.global_transform
	var bb := tf * mi.mesh.get_aabb()
	var lo := INF
	var hi := -INF
	for i in 4:
		for j in 4:
			var g := height(bb.position.x + bb.size.x * i / 3.0, bb.position.z + bb.size.z * j / 3.0)
			lo = minf(lo, g)
			hi = maxf(hi, g)
	lo -= 0.15
	hi += 0.25
	if bb.position.y > hi or bb.end.y < lo: return
	var mid := Vector2(bb.get_center().x, bb.get_center().z)
	var reach := clampf(minf(bb.size.x, bb.size.z) * 0.30, 0.24, 0.55)
	for si in mi.mesh.get_surface_count():
		var arr := mi.mesh.surface_get_arrays(si)
		if arr.is_empty() or arr[Mesh.ARRAY_VERTEX] == null: continue
		var vs: PackedVector3Array = tf * (arr[Mesh.ARRAY_VERTEX] as PackedVector3Array)
		var idx := PackedInt32Array()
		if arr[Mesh.ARRAY_INDEX] != null: idx = arr[Mesh.ARRAY_INDEX]
		var n := idx.size() if not idx.is_empty() else vs.size()
		for t in range(0, n - 2, 3):
			var a := vs[idx[t] if not idx.is_empty() else t]
			var b := vs[idx[t + 1] if not idx.is_empty() else t + 1]
			var c := vs[idx[t + 2] if not idx.is_empty() else t + 2]
			if minf(a.y, minf(b.y, c.y)) > hi or maxf(a.y, maxf(b.y, c.y)) < lo: continue
			var da := a.y - height(a.x, a.z) - 0.03
			var db := b.y - height(b.x, b.z) - 0.03
			var dc := c.y - height(c.x, c.z) - 0.03
			if (da > 0.0) == (db > 0.0) and (db > 0.0) == (dc > 0.0): continue
			var q := []
			if (da > 0.0) != (db > 0.0): q.append(a.lerp(b, da / (da - db)))
			if (db > 0.0) != (dc > 0.0): q.append(b.lerp(c, db / (db - dc)))
			if (dc > 0.0) != (da > 0.0): q.append(c.lerp(a, dc / (dc - da)))
			if q.size() == 2: feet.append([Vector2(q[0].x, q[0].z), Vector2(q[1].x, q[1].z), 0.0, reach, tufts, mid])

var feet_hash := 0
# 돌과 기둥, 벽이 땅에 닿는 자리의 그늘. feet(닿는 선)는 풀을 심는 셈만 쓰므로, 미리 심은 것을 읽으면 비어 있다
func _feet_px(w: int, h: int) -> PackedByteArray:
	var px := PackedByteArray()
	_collect_feet()
	for g in perf_groups:
		var rock: bool = g == "rocks"
		if not rock and not g in ["yard", "beach", "training", "bridge"]: continue
		for nd in perf_groups[g]:
			var list: Array = nd.find_children("*", "MeshInstance3D", true, false)
			if nd is MeshInstance3D: list.append(nd)
			for mi in list:
				_contact_lines(mi, rock)
				await breathe()
	px.resize(w * h)
	for f in feet:
		await breathe()
		var a: Vector2 = f[0]
		var b: Vector2 = f[1]
		var reach: float = f[2] + f[3]
		var lo := ((a.min(b) - Vector2.ONE * reach - FEET_RECT.position) / FEET_STEP).floor()
		var hi := ((a.max(b) + Vector2.ONE * reach - FEET_RECT.position) / FEET_STEP).ceil()
		var ab := b - a
		var l2 := ab.length_squared()
		for j in range(maxi(int(lo.y), 0), mini(int(hi.y) + 1, h)):
			for i in range(maxi(int(lo.x), 0), mini(int(hi.x) + 1, w)):
				var q := FEET_RECT.position + Vector2(i + 0.5, j + 0.5) * FEET_STEP
				var t := clampf((q - a).dot(ab) / l2, 0.0, 1.0) if l2 > 1e-9 else 0.0
				var d := q.distance_to(a + ab * t) - float(f[2])
				if d >= f[3]: continue
				var v := int(255.0 * (1.0 - maxf(d, 0.0) / float(f[3])))
				if v > px[j * w + i]: px[j * w + i] = v
	return px

func _feet() -> void:
	var w := int(FEET_RECT.size.x / FEET_STEP)
	var h := int(FEET_RECT.size.y / FEET_STEP)
	var px := PackedByteArray()
	if planted.has("feet") and not planting: px = planted.feet
	else: px = await _feet_px(w, h)
	if planting: planted["feet"] = px
	feet_hash = hash(px)
	var img := Image.create_from_data(w, h, false, Image.FORMAT_L8, px)
	img.generate_mipmaps()
	var tex := ImageTexture.create_from_image(img)
	for m in [terrain_mat, terrain_far_mat, terrain_deep_mat, terrain_refl_mat]:
		m.set_shader_parameter("feet_tex", tex)
		m.set_shader_parameter("feet_rect", Vector4(FEET_RECT.position.x, FEET_RECT.position.y, FEET_RECT.size.x, FEET_RECT.size.y))

# 밑동의 풀: 낫과 짐승의 입이 닿지 않는 돌과 기둥, 벽의 밑에는 풀이 길게 남는다. farm.edge_tufts(울타리)와 같은 모양으로 edge에 더한다
func _foot_tufts(edge: Dictionary, size: float, x0: float, z0: float) -> void:
	var r := RandomNumberGenerator.new()
	r.seed = 2127
	for f in feet:
		if not f[4]: continue
		var a: Vector2 = f[0]
		var b: Vector2 = f[1]
		var len_ := a.distance_to(b)
		if f.size() > 5: # 바위의 테두리: 선분에서 바깥쪽으로만 심는다
			if r.randf() > len_ * 4.0: continue
			var at := a.lerp(b, r.randf())
			var o: Vector2 = (at - (f[5] as Vector2)).normalized()
			_foot_tuft(edge, size, x0, z0, at + o * r.randf_range(0.0, 0.24), at + o * 1.0, r)
			continue
		var round_: float = TAU * f[2]
		for i in maxi(2, int((2.0 * len_ + round_) * 4.5)):
			var u := r.randf() * (2.0 * len_ + round_)
			var out_ := r.randf_range(0.0, 0.26)
			var q := a
			var n := Vector2.RIGHT
			if u < 2.0 * len_:
				n = (b - a).orthogonal().normalized() * (1.0 if u < len_ else -1.0)
				q = a.lerp(b, fmod(u, len_) / len_)
			else:
				n = Vector2.from_angle((u - 2.0 * len_) / maxf(f[2], 0.01))
				q = a if n.dot(a - b) >= 0.0 else b
			q += n * (float(f[2]) + out_)
			_foot_tuft(edge, size, x0, z0, q, q + n * 0.8, r)

# far: 바위 밑은 풀의 밀도가 0이라 조금 바깥의 밀도를 본다
func _foot_tuft(edge: Dictionary, size: float, x0: float, z0: float, q: Vector2, far: Vector2, r: RandomNumberGenerator) -> void:
	var yaw := r.randf() * TAU
	var s := r.randf_range(0.8, 1.35)
	var hk := r.randf_range(0.8, 1.6)
	var cd := r.randf()
	if grass_density(far.x, far.y) < 0.4 or farm.grass_keep(far.x, far.y) < 0.7 or indoors(q.x, q.y): return
	if r.randf() > yard_grass(far.x, far.y): return
	var key := Vector2i(floori((q.x - x0) / size), floori((q.y - z0) / size))
	if not edge.has(key): edge[key] = []
	edge[key].append([Transform3D(Basis(Vector3.UP, yaw).scaled(Vector3(s, s * hk, s)), Vector3(q.x, height(q.x, q.y) - 0.02, q.y)), cd])

# 갈라진 바위의 벼랑 가장자리에 가까운 정도 (#33, #30, Claude가 정한 결정): 한 칸(0.33 m) 옆과 0.4 m 넘게 차이 나는 점의 비율을
# 둘레 다섯 칸에서 평균한다. 겨울에 턱의 눈이 메시의 삼각형 모양 그대로 하얗게 덮여 종잇조각처럼 보여서, 땅의 셰이더가
# 이 값으로 가장자리의 눈을 들쭉날쭉하게 벗긴다.
func _ledge_edge_tex() -> ImageTexture:
	if _in.x == 0: return null
	var w := _in.x
	var n := _in.y
	var b := PackedByteArray()
	b.resize(w * n)
	for j in range(1, n - 1):
		for i in range(1, w - 1):
			var k := j * w + i
			var h := _fine_h[k]
			if absf(_fine_h[k + 1] - h) > 0.4 or absf(_fine_h[k - 1] - h) > 0.4 or absf(_fine_h[k + w] - h) > 0.4 or absf(_fine_h[k - w] - h) > 0.4:
				b[k] = 255
	var im := Image.create_from_data(w, n, false, Image.FORMAT_L8, b)
	im.resize(w / 2, n / 2, Image.INTERPOLATE_BILINEAR)
	im.resize(w / 3, n / 3, Image.INTERPOLATE_BILINEAR)
	im.resize(w, n, Image.INTERPOLATE_CUBIC)
	return ImageTexture.create_from_image(im)

# 물의 판(한 변 7,000 m)을 농장 둘레는 25 m, 멀리는 250 m의 칸으로 나눈다 (#27 넷째 판, Claude가 정한 결정). 삼각형 둘로
# 두면 폰의 GPU가 그 안의 자리를 거칠게 보간한다. 물의 셰이더는 자리를 직접 구하지만, 엔진이 그림자와 안개에 쓰는 자리는
# 여전히 보간한 값이다.
func _water_mesh() -> ArrayMesh:
	var ln := PackedFloat32Array()
	var at := -3500.0
	while at < 3500.0:
		ln.append(at)
		at += 25.0 if at >= -100.0 and at < 100.0 else (50.0 if at >= -250.0 and at < 250.0 else 250.0)
	ln.append(3500.0)
	var n := ln.size()
	var vs := PackedVector3Array()
	var ns := PackedVector3Array()
	var ix := PackedInt32Array()
	for j in n:
		for i in n:
			vs.append(Vector3(ln[i], 0.0, ln[j]))
			ns.append(Vector3.UP)
	for j in n - 1:
		for i in n - 1:
			var k := j * n + i
			ix.append_array([k, k + 1, k + n, k + 1, k + n + 1, k + n])
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = vs
	arr[Mesh.ARRAY_NORMAL] = ns
	arr[Mesh.ARRAY_INDEX] = ix
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	return mesh

# 물: 피요르드 전체를 덮는 판 하나. 흐린 하늘과 건너편의 산을 비추고, 물가에서는 얕아져 자갈이 비친다.
func _water() -> void:
	var mi := MeshInstance3D.new()
	mi.mesh = _water_mesh()
	var m := ShaderMaterial.new()
	m.shader = load("res://shaders/water.gdshader")
	water_mat = m
	var wa: Dictionary = terrain.water
	m.set_shader_parameter("depth_tex", _tex_from(wa, Image.FORMAT_L8, 1))
	m.set_shader_parameter("depth_rect", Vector4(wa.x0, wa.z0, wa.w, wa.h))
	m.set_shader_parameter("depth_max", wa.depth_m)
	m.set_shader_parameter("waves", load("res://assets/water/waves.png")) # tools/make_waves.py가 만든 물결의 기울기
	m.set_shader_parameter("noise_a", noise_a)
	m.set_shader_parameter("noise_b", noise_b)
	mi.material_override = m
	mi.layers = 1 | WATER_LAYER
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_add("water", mi)

# 물에 비치는 산과 하늘: 물의 면(높이 0)에 대칭인 자리에 반사 카메라를 두고, 땅과 폭포, 하늘을 화면의 절반
# 크기로 매 프레임 따로 그린다(평면 반사). 물의 셰이더가 물의 한 점을 이 카메라에 투영한 자리를 읽으면, 그 점에서
# 비친 산과 하늘이 된다. 반사 카메라는 물 밑을 잘라낸 땅만 본다(REFLECT_LAYER). 사람과 집, 풀은 비치지 않는다.
# 집 안에 있으면 그리지 않는다. (Claude가 정한 결정, game/README.md)
const FAR_LAYER := 4 # 층 3: 먼 땅과 폭포
const WATER_LAYER := 8 # 층 4: 물
const REFLECT_LAYER := 16 # 층 5: 반사 카메라만 보는 것 (물 밑을 잘라낸 땅, 폭포)
var refl_vp: SubViewport
var refl_cam: Camera3D
var refl_env: Environment
var refl_scale := 0.5
# 비친 그림을 네 단계로 미리 흐려 한 장에 모은 판 (shaders/refl_soft.gdshader). 물의 셰이더가 흩어지는 폭에 맞춰 읽는다 (#27, #29)
var refl_soft_vp: SubViewport
var refl_soft_rect: ColorRect
var refl_soft_mat: ShaderMaterial

func _water_reflection() -> void:
	refl_vp = SubViewport.new()
	refl_vp.size = Vector2i(640, 288)
	refl_vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	refl_vp.msaa_3d = Viewport.MSAA_DISABLED
	refl_vp.screen_space_aa = Viewport.SCREEN_SPACE_AA_DISABLED
	refl_vp.positional_shadow_atlas_size = 0
	RenderingServer.viewport_set_measure_render_time(refl_vp.get_viewport_rid(), true)
	refl_vp.use_hdr_2d = true # 빛의 세기를 그대로 담아, 물의 셰이더가 내는 빛(EMISSION)으로 쓴다
	add_child(refl_vp)
	refl_cam = Camera3D.new()
	refl_cam.cull_mask = REFLECT_LAYER
	refl_cam.near = 0.5
	refl_cam.far = 8000.0
	refl_env = env.duplicate()
	_sync_refl_env()
	refl_cam.environment = refl_env
	refl_vp.add_child(refl_cam)
	water_mat.set_shader_parameter("refl_tex", refl_vp.get_texture())
	water_mat.set_shader_parameter("refl_on", 1.0)
	refl_soft_vp = SubViewport.new()
	refl_soft_vp.size = Vector2i(80, 36)
	refl_soft_vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	refl_soft_vp.disable_3d = true
	refl_soft_vp.use_hdr_2d = true
	add_child(refl_soft_vp)
	refl_soft_mat = ShaderMaterial.new()
	refl_soft_mat.shader = load("res://shaders/refl_soft.gdshader")
	refl_soft_mat.set_shader_parameter("src", refl_vp.get_texture())
	refl_soft_rect = ColorRect.new()
	refl_soft_rect.material = refl_soft_mat
	refl_soft_rect.size = Vector2(refl_soft_vp.size)
	refl_soft_vp.add_child(refl_soft_rect)
	water_mat.set_shader_parameter("refl_soft", refl_soft_vp.get_texture())
	_refl_resize(refl_vp.size)

func _refl_resize(want: Vector2i) -> void:
	refl_vp.size = want
	var ws := Vector2i(9 * maxi(8, roundi(want.x / 16.0)), 15 * maxi(4, roundi(want.y / 16.0)))
	refl_soft_vp.size = ws
	refl_soft_rect.size = Vector2(ws)
	refl_soft_mat.set_shader_parameter("src_px", Vector2(1.0 / want.x, 1.0 / want.y))
	water_mat.set_shader_parameter("soft_px", Vector2(1.0 / ws.x, 1.0 / ws.y))
	# 옆으로 넓게 흐린 판을 섞기 시작하는 폭: 반사 그림의 화소 6개
	water_mat.set_shader_parameter("soft_w", 6.0 / float(want.x))

func _sync_refl_env() -> void:
	# 반사에는 빛을 그대로 담는다: 노출과 색 보정, 번짐은 물을 그릴 때 화면 전체와 함께 한 번만 한다
	refl_env.fog_light_color = env.fog_light_color
	refl_env.fog_light_energy = env.fog_light_energy
	refl_env.fog_density = env.fog_density
	refl_env.fog_aerial_perspective = env.fog_aerial_perspective
	refl_env.fog_sun_scatter = env.fog_sun_scatter
	refl_env.tonemap_mode = Environment.TONE_MAPPER_LINEAR
	refl_env.tonemap_exposure = 1.0
	refl_env.adjustment_enabled = false
	refl_env.glow_enabled = false
	refl_env.ssao_enabled = false
	refl_env.ssil_enabled = false

var refl_wanted := true # 재기에서 비친 그림의 몫을 잴 때 끈다 (bench.gd)

# 물이 화면에 들어올 수 있는가. 비친 그림은 삼각형 20만 개를 한 번 더 그리는 것이라, 물이 보이지 않을 때에는 그리지 않는다.
# 화면을 세로줄 17개로 나눠, 줄마다 물의 높이(0 m)에서 가장 가까이 닿는 자리와 가장 멀리 닿는 자리 사이에 물이 있는지 본다.
# 언덕과 집에 가리는 것은 따지지 않으므로, 보이지 않는데 그리는 때는 있어도 보이는데 그리지 않는 때는 없어야 한다
# (--test=waterview가 시선을 쏘아 확인한다). (Claude가 정한 결정)
var _coast := PackedFloat32Array() # 동서로 25 m마다, 물이 북쪽으로 어디까지 들어오는지(z). 이웃까지 보고 6 m의 여유를 둔다

func _coast_z(x: float) -> float:
	if _coast.is_empty():
		var raw := PackedFloat32Array()
		for i in 281:
			var z := -130.0
			while z < 120.0 and height(-3500.0 + i * 25.0, z) >= 0.0: z += 3.0
			raw.append(z)
		for i in 281:
			_coast.append(minf(raw[i], minf(raw[maxi(i - 1, 0)], raw[mini(i + 1, 280)])) - 6.0)
	return _coast[clampi(roundi((x + 3500.0) / 25.0), 0, 280)]

func water_in_view(c: Camera3D) -> bool:
	var t := c.global_transform
	var o := t.origin
	if o.y < 0.4: return true
	var vs := get_viewport().get_visible_rect().size
	var tv := tan(deg_to_rad(c.fov) * 0.5) * 1.08
	var th := tv * vs.x / maxf(vs.y, 1.0)
	for i in 17:
		var side := -t.basis.z + t.basis.x * th * (i / 8.0 - 1.0)
		var up := side + t.basis.y * tv
		var dn := side - t.basis.y * tv
		if dn.y > -0.001: continue # 줄 전체가 수평선보다 위를 본다
		var near := o + dn * (o.y / -dn.y)
		var far: Vector3
		if up.y < -0.002: far = o + up * (o.y / -up.y)
		else:
			var h := dn.lerp(up, dn.y / (dn.y - up.y))
			far = near + Vector3(h.x, 0.0, h.z).normalized() * 3500.0
		var k := 0.0
		var span := near.distance_to(far)
		while true:
			var p := near.lerp(far, k)
			if p.z > _coast_z(p.x): return true
			if k >= 1.0: break
			k = minf(1.0, k + maxf(6.0, k * span * 0.35) / maxf(span, 1.0))
	return false

func update_reflection(c: Camera3D) -> void:
	RenderingServer.global_shader_parameter_set("sky_eye", c.global_position)
	if refl_vp == null: return
	var on := not _grass_inside and refl_wanted and water_in_view(c)
	refl_vp.render_target_update_mode = SubViewport.UPDATE_ALWAYS if on else SubViewport.UPDATE_DISABLED
	refl_soft_vp.render_target_update_mode = refl_vp.render_target_update_mode
	if not on: return
	var vs := get_viewport().get_visible_rect().size
	var want := Vector2i(maxi(64, int(vs.x * refl_scale)), maxi(32, int(vs.y * refl_scale)))
	if refl_vp.size != want: _refl_resize(want)
	var t := c.global_transform
	var p := t.origin
	p.y = -p.y
	var f := -t.basis.z
	f.y = -f.y
	refl_cam.fov = c.fov + 6.0 # 잔물결로 흔든 자리도 그림 안에 들도록 조금 넓게 본다
	refl_cam.global_transform = Transform3D(Basis.looking_at(f, Vector3.UP), p)
	var vpm := refl_cam.get_camera_projection() * Projection(refl_cam.global_transform.affine_inverse())
	water_mat.set_shader_parameter("refl_vp", vpm)
	# 흐린 판이 읽지 않을 줄: 500 m 밖의 물에서 거의 수평하게 반사된 방향이 비치는 자리 (water.gdshader의 hy와 같은 셈)
	var fh := Vector3(f.x, 0.0, f.z).normalized()
	var hc := vpm * Vector4(p.x + fh.x * 950.0, 4.5, p.z + fh.z * 950.0, 1.0)
	refl_soft_mat.set_shader_parameter("hy", 0.5 - 0.5 * hc.y / hc.w if hc.w > 0.0 else 2.0)

# 폭포: 물줄기는 땅의 셰이더가 건너편 벽의 겉면에 그린다(terrain.gdshader의 wf). 여기서는 그 자리를 넘기고,
# 물에 떨어지는 바닥에 물보라(빛을 받는 흰 안개)를 세운다. (Claude가 정한 결정)
var waterfall_base := Vector3.ZERO

func _waterfall() -> void:
	var pts: Array = terrain.waterfall
	var top: Array = pts[0]
	var bot: Array = pts[pts.size() - 1]
	var wfv := Vector4(top[0], bot[2], top[2], top[1])
	terrain_mat.set_shader_parameter("wf", wfv)
	terrain_refl_mat.set_shader_parameter("wf", wfv)
	terrain_far_mat.set_shader_parameter("wf", wfv)
	waterfall_base = Vector3(bot[0], 0.0, bot[2])
	if water_mat != null: water_mat.set_shader_parameter("wf_base", waterfall_base)
	var q := QuadMesh.new()
	q.size = Vector2(120, 56) # 바람에 밀려 가는 안개 덩이까지 담는다 (#32)
	var mi := MeshInstance3D.new()
	mi.mesh = q
	var m := ShaderMaterial.new()
	m.shader = load("res://shaders/mist.gdshader")
	m.set_shader_parameter("noise_b", noise_b)
	mi.material_override = m
	mi.position = waterfall_base + Vector3(0, 20, 4)
	mi.layers = 1 | FAR_LAYER | REFLECT_LAYER
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_add("water", mi)

# 아침의 물안개 (#40, Claude가 정한 결정): 멀수록 물과 벽의 밑동이 잠기는 얇은 층(haze.gdshaderinc)과, 물 위를 흐르는 덩이
# (mist_bank.gdshader)로 나눈다. 찬 계절일수록 물과 공기의 온도 차가 커서 짙다.
const MIST := 0.0032
const MIST_SEASON := {"summer": 0.85, "autumn": 1.2, "winter": 1.15, "spring": 0.95}
var mist_mat: ShaderMaterial
var mist_banks: MultiMeshInstance3D

func _apply_mist(m: Dictionary, hc: Color) -> void:
	var k: float = float(m.get("mist", 0.0)) * MIST_SEASON[season] * (1.0 if mood == "sun" else 0.8)
	RenderingServer.global_shader_parameter_set("mist", Vector4(hc.r, hc.g, hc.b, MIST * k))
	var c := (m.sun_color as Color).srgb_to_linear()
	var e: float = clampf(float(m.sun_energy) / 2.6, 0.0, 1.0) * float(m.get("air", 1.0)) * k
	RenderingServer.global_shader_parameter_set("mist_sun", Vector4(c.r * e, c.g * e, c.b * e, 0.13 if e > 0.01 and mood == "sun" else 0.0))
	if k > 0.0 and mist_banks == null and water_mat != null: _mist_banks()
	if mist_banks != null:
		mist_banks.visible = k > 0.01
		mist_mat.set_shader_parameter("strength", minf(k, 1.0))

func _mist_banks() -> void:
	mist_mat = ShaderMaterial.new()
	mist_mat.shader = load("res://shaders/mist_bank.gdshader")
	mist_mat.set_shader_parameter("noise_b", noise_b)
	mist_mat.render_priority = 1 # 물 위에 그린다
	var q := QuadMesh.new()
	q.size = Vector2.ONE
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_custom_data = true
	mm.mesh = q
	var rng := RandomNumberGenerator.new()
	rng.seed = 40
	var at := []
	for i in 400: # 물 위에만, 서로 너무 가깝지 않게
		if at.size() >= 54: break
		var p := Vector2(rng.randf_range(-1300.0, 1300.0), rng.randf_range(62.0, 520.0))
		if height(p.x, p.y) > -2.0: continue
		var ok := true
		for o in at: ok = ok and Vector2(o.x - p.x, (o.y - p.y) * 2.0).length() > 85.0
		if ok: at.append(p)
	# 풀밭과 밭의 낮은 덩이: 땅이 고른 자리에만 놓는다. 비탈에 놓으면 카드가 땅에 잘려 곧은 선이 보인다
	var low := []
	for i in 900:
		if low.size() >= 22: break
		var p := Vector2(rng.randf_range(-36.0, 40.0), rng.randf_range(-64.0, -34.0)) if low.size() < 10 else Vector2(rng.randf_range(48.0, 150.0), rng.randf_range(-48.0, 14.0))
		var y := height(p.x, p.y)
		if y < 0.4: continue
		var ok := true
		for a in 8: ok = ok and absf(height(p.x + cos(a * PI / 4.0) * 9.0, p.y + sin(a * PI / 4.0) * 9.0) - y) < 0.7
		for o in low: ok = ok and Vector2(o.x - p.x, o.z - p.y).length() > 11.0
		if ok: low.append(Vector3(p.x, y - 0.1, p.y))
	mm.instance_count = at.size() + low.size()
	for i in low.size():
		mm.set_instance_transform(at.size() + i, Transform3D(Basis(), low[i]))
		mm.set_instance_custom_data(at.size() + i, Color(rng.randf(), rng.randf_range(16.0, 24.0), rng.randf_range(1.6, 2.8), rng.randf_range(0.30, 0.55)))
	for i in at.size():
		mm.set_instance_transform(i, Transform3D(Basis(), Vector3(at[i].x, 0.0, at[i].y)))
		mm.set_instance_custom_data(i, Color(rng.randf(), rng.randf_range(120.0, 260.0), rng.randf_range(9.0, 20.0), rng.randf_range(0.35, 0.75)))
	mist_banks = MultiMeshInstance3D.new()
	mist_banks.multimesh = mm
	mist_banks.material_override = mist_mat
	mist_banks.layers = 1 | FAR_LAYER
	mist_banks.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mist_banks.custom_aabb = AABB(Vector3(-1500, -5, -100), Vector3(3000, 60, 800))
	_add("water", mist_banks)

# 산허리에 걸린 옅은 구름 (#29, Claude가 정한 결정): 양안의 벽을 45 m 앞에서 따라가는 띠에 shaders/wisp.gdshader가 그린다.
# [가운데의 x, 띠의 가운데 높이, 길이, 두께, 벽(1 건너편, -1 집 쪽)] (m)
const WISPS := [
	[-1250.0, 420.0, 900.0, 240.0, 1.0], [-560.0, 350.0, 700.0, 200.0, 1.0], [250.0, 290.0, 720.0, 190.0, 1.0],
	[1000.0, 400.0, 950.0, 240.0, 1.0], [-430.0, 360.0, 620.0, 180.0, -1.0], [380.0, 400.0, 700.0, 200.0, -1.0],
]
var wisp_mat: ShaderMaterial
var wisp_nodes := []

func _wisps() -> void:
	wisp_mat = ShaderMaterial.new()
	wisp_mat.shader = load("res://shaders/wisp.gdshader")
	wisp_mat.set_shader_parameter("noise_a", noise_a)
	wisp_mat.set_shader_parameter("noise_b", noise_b)
	const ROWS := 5
	for w in WISPS:
		var cols := int(w[2] / 45.0) + 1
		var st := SurfaceTool.new()
		st.begin(Mesh.PRIMITIVE_TRIANGLES)
		var pts := []
		for j in ROWS:
			var y: float = w[1] + (j / float(ROWS - 1) - 0.5) * w[3]
			# 이 높이에서 벽이 처음 나오는 곳. 버팀벽이 튀어나온 자리를 비키게 둘레 가운데 가장 앞을 고르고 고르게 편다
			var raw := PackedFloat32Array()
			for i in cols + 6:
				raw.append(_wall_front(w[0] + ((i - 3) / float(cols - 1) - 0.5) * w[2], y - 12.0, w[4]))
			var row := []
			for i in cols:
				var near := PackedFloat32Array()
				for k in 5: near.append(minf(raw[i + k], minf(raw[i + k + 1], raw[mini(i + k + 2, raw.size() - 1)])))
				var d := (near[0] + near[1] * 2.0 + near[2] * 3.0 + near[3] * 2.0 + near[4]) / 9.0
				row.append(Vector3(w[0] + (i / float(cols - 1) - 0.5) * w[2], y, (d - 45.0) * w[4]))
			pts.append(row)
		var sd := fposmod(w[0] * 0.137 + w[1] * 0.31, 1.0)
		for j in ROWS - 1:
			for i in cols - 1:
				for c in [[0, 0], [1, 0], [1, 1], [0, 0], [1, 1], [0, 1]]:
					st.set_color(Color(sd, 0, 0))
					st.set_uv(Vector2((i + c[0]) / float(cols - 1) * w[2], (j + c[1]) / float(ROWS - 1)))
					st.set_uv2(Vector2(w[2], w[3]))
					st.add_vertex(pts[j + c[1]][i + c[0]])
		var mi := MeshInstance3D.new()
		mi.mesh = st.commit()
		mi.material_override = wisp_mat
		mi.layers = 1 | FAR_LAYER | REFLECT_LAYER
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		_add("sky", mi)
		wisp_nodes.append(mi)
	_apply_wisps(mood_values(mood))

func _apply_wisps(m: Dictionary) -> void:
	if wisp_mat == null: return
	var air: float = m.get("air", 1.0)
	for n in wisp_nodes: n.visible = m.wisps > 0.0 # 해가 나는 날에는 벽에 남은 눈처럼 보여서 흐린 날에만 띄운다
	wisp_mat.set_shader_parameter("strength", m.wisps)
	wisp_mat.set_shader_parameter("lit", (m.cloud_lit as Color).srgb_to_linear() * air)
	wisp_mat.set_shader_parameter("shade", (m.cloud_shade as Color).srgb_to_linear() * air)

# 농장에서 벽 쪽으로 나아가며 땅의 높이가 처음 y를 넘는 곳까지의 거리 (m)
func _wall_front(x: float, y: float, side: float) -> float:
	var d := 120.0 if side < 0.0 else 540.0
	while d < 2600.0 and height(x, d * side) < y: d += 12.0
	return d

# ---------------------------------------------------------------- 롱하우스

# 집의 자리와 충돌 정보를 읽는다. 땅의 색, 풀, 바위가 이 정보로 집을 비키므로 가장 먼저 부른다.
# 충돌 정보(벽의 사각형, 버팀목이 땅에 닿는 자리)는 pipeline/structures/longhouse.py가 모델과 함께 적는다.
func _house_layout() -> void:
	house_tf = Transform3D(Basis(Vector3.UP, house_yaw), house_pos)
	var f := FileAccess.open("res://data/longhouse.json", FileAccess.READ)
	house_info = JSON.parse_string(f.get_as_text())
	var h := house_half()
	# 버팀목: 땅에 닿는 곳에서 벽에 기대는 곳까지의 선. 주인공의 키보다 낮은 곳이 대부분이라 선 전체를 막는다.
	for p in house_info.posts:
		var foot := Vector2(p[0], p[1])
		var wall := Vector2(p[0], signf(p[1]) * h.y) if absf(p[1]) > h.y else Vector2(signf(p[0]) * h.x, p[1])
		var out := (foot - wall).normalized()
		obstacles.append({"seg": true, "a": from_house(foot.x, foot.y), "b": from_house(wall.x, wall.y), "r": 0.13,
			"out": from_house(out.x, out.y) - from_house(0, 0)})
	# 안쪽 기둥: 길이가 0인 선으로 둔다. 바위({x, z, r})로 두면 풀과 꽃을 심을 때 바위로 센다.
	for p in house_info.inner_posts:
		var c := from_house(p[0], p[1])
		obstacles.append({"seg": true, "a": c, "b": c, "r": p[2]})
	# 화덕의 돌: 낮지만 밟고 지나가지 않게 막는다. 상자의 가운데와 반쪽 크기는 집의 좌표다.
	var hr: Array = house_info.hearth
	obstacles.append({"box": true, "c": Vector2(hr[0], hr[1]), "h": Vector2(hr[2], hr[3])})
	# 벽과 문짝은 맨 뒤에 둔다. 길 막기에서 버팀목과 기둥을 비킨 뒤에 벽을 따라 걷게 하기 위해서다.
	# 벽은 가운데 선과 두께의 반(wall_r)으로 적혀 있고, 앞벽은 문에서 끊긴다. 그래서 문으로 드나들 수 있다.
	for wl in house_info.walls:
		obstacles.append({"seg": true, "wall": true, "a": from_house(wl[0][0], wl[0][1]),
			"b": from_house(wl[1][0], wl[1][1]), "r": house_info.wall_r})
	var dl: Array = house_info.door_leaf # 안으로 열어 둔 문짝
	obstacles.append({"seg": true, "wall": true, "a": from_house(dl[0][0], dl[0][1]), "b": from_house(dl[1][0], dl[1][1]), "r": 0.05})

func house_half() -> Vector2:
	return Vector2(house_info.rect[0], house_info.rect[1]) / 2.0

# 세계의 (x, z)를 집의 좌표로: 원점이 집의 가운데이고, x가 용마루를 따르고, +z가 문이 있는 쪽이다.
func to_house(x: float, z: float) -> Vector2:
	var l := house_tf.affine_inverse() * Vector3(x, 0, z)
	return Vector2(l.x, l.z)

func from_house(x: float, z: float) -> Vector2:
	var w := house_tf * Vector3(x, 0, z)
	return Vector2(w.x, w.z)

# 문 앞에서 마당으로 나가는, 사람이 다녀서 풀이 닳은 길 (세계의 x, z). 땅의 칠은 farm_ground.png가 맡고(#18), 이 세 점은 풀을 성기게 할 때 쓴다.
func house_path() -> Array:
	var h := house_half()
	return [from_house(house_info.door[0], h.y + 0.1), from_house(house_info.door[0] + 0.6, h.y + 4.0),
		from_house(house_info.door[0] + 4.6, h.y + 9.5)]

# 벽의 사각형에서 margin 안쪽인가
func in_house(x: float, z: float, margin: float) -> bool:
	var l := to_house(x, z)
	var h := house_half()
	return absf(l.x) < h.x + margin and absf(l.y) < h.y + margin

func _seg_dist(p: Vector2, a: Vector2, b: Vector2) -> float:
	var ab := b - a
	var t := clampf((p - a).dot(ab) / maxf(ab.length_squared(), 1e-6), 0.0, 1.0)
	return (a + ab * t).distance_to(p)

# 풀이 날 확률(0~1): 집 밑에는 나지 않고, 처마 밑과 문 앞, 길에서는 성기다. 땅의 셰이더도 같은 자리를 흙으로 칠한다.
func yard_grass(x: float, z: float) -> float:
	if house_info.is_empty(): return 1.0
	var l := to_house(x, z)
	var h := house_half()
	var q := Vector2(maxf(absf(l.x) - h.x, 0.0), maxf(absf(l.y) - h.y, 0.0))
	var dh := q.length()
	if dh <= 0.0: return 0.0
	var pth := house_path()
	var p := Vector2(x, z)
	var dp := minf(_seg_dist(p, pth[0], pth[1]), _seg_dist(p, pth[1], pth[2]))
	var keep := smoothstep(0.5, 1.8, dh)
	keep *= lerpf(0.06, 1.0, smoothstep(0.4, 1.3, dp))
	keep *= lerpf(0.2, 1.0, smoothstep(1.4, 2.8, p.distance_to(pth[0])))
	return keep

const ROOF_LIGHT := 0.58 # 지붕의 밝기를 참고 그림(봄)의 뗏장에 맞춘 배율 (선형)

func _house() -> void:
	house = load("res://assets/longhouse/longhouse.glb").instantiate()
	house.transform = house_tf
	_add("house", house)
	for mi in house.find_children("*", "MeshInstance3D", true, false):
		for i in mi.mesh.get_surface_count():
			var mat = mi.mesh.surface_get_material(i)
			if not (mat is StandardMaterial3D): continue
			var m: StandardMaterial3D = mat.duplicate()
			# 꼭짓점 색(판자마다의 밝기와, 벽 아래와 처마 밑의 그늘)을 텍스처의 색에 곱한다. glTF의 색은 선형이다.
			m.vertex_color_use_as_albedo = true
			m.vertex_color_is_srgb = false
			m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
			# Godot은 glTF의 반사(KHR_materials_specular)를 읽지 않는다. 마른 나무와 흙에 맞게 낮춘다.
			m.metallic_specular = 0.25
			# 지붕의 뗏장과 풀 카드는 참고 그림보다 밝아서 마당과 따로 놀았다. 빛깔은 맞아서 밝기만 낮춘다 (#29)
			if mat.resource_name in ["turf", "grass"]:
				var rl := Color(ROOF_LIGHT, ROOF_LIGHT, ROOF_LIGHT).linear_to_srgb()
				m.albedo_color = Color(m.albedo_color.r * rl.r, m.albedo_color.g * rl.g, m.albedo_color.b * rl.b, m.albedo_color.a)
				turf_mats.append([m, m.albedo_color])
			mi.set_surface_override_material(i, m)
		# 지붕 위의 풀 카드는 그림자를 드리우지 않는다. 그림자가 지붕에 검은 줄을 긋는다.
		if mi.name.begins_with("grass"):
			mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		# 실내의 메시는 실내의 빛(층 2)만 받는다. 해의 빛은 모든 층에 닿으므로 문과 창으로 들어온 햇빛은 받는다.
		var nm := String(mi.name)
		if nm.begins_with("interior"):
			mi.layers = INTERIOR_LAYER
		else:
			snow_cover(mi)
		for i in mi.get_surface_override_material_count():
			var m = mi.get_surface_override_material(i)
			if not (m is StandardMaterial3D): continue
			# 안 기둥과 열어 둔 문짝: 카메라에서 1.1 m 안으로 들어오면 점점 비쳐 보이고, 0.4 m 안에서는 보이지 않는다.
			# 카메라를 기둥 앞으로 당기면 주인공 바로 뒤로 튀므로, 기둥이 주인공을 가리지 않게 이렇게 한다.
			if nm == "interior_posts":
				m.distance_fade_mode = BaseMaterial3D.DISTANCE_FADE_PIXEL_DITHER
				m.distance_fade_min_distance = 0.4
				m.distance_fade_max_distance = 1.1
			# 숯불의 빛: 노출을 올린 실내에서 하얗게 번지지 않게 낮춘다
			if nm == "interior_ember":
				m.emission_energy_multiplier = 1.4
	await breathe()
	_interior()
	await breathe()
	_furniture()
	await breathe()
	_smoke()

# 연기 구멍에서 오르는 연기 (#32). 덩이의 자리와 짙기는 셰이더가 정한다. 여기서는 덩이마다 나이의 차이와 난수만 준다.
const SMOKE_PUFFS := 26
var smoke_mats: Array[ShaderMaterial] = []

func _smoke() -> void:
	var lv: Array = house_info.louver # 연기 구멍의 (x, z). 높이는 용마루(6.24 m)와 덮개(7.33 m) 사이
	add_smoke(house_tf * Vector3(lv[0], 6.95, lv[1]), 1.0, 0.34, SMOKE_PUFFS)

# 한 자리에서 오르는 연기. k는 크기와 오르는 빠르기의 배율, amount는 짙기 (훈제막은 yard.gd가 부른다)
func add_smoke(at: Vector3, k: float, amount: float, puffs: int) -> void:
	var smoke_mat := _shader_mat("res://shaders/smoke.gdshader")
	smoke_mat.set_shader_parameter("noise_a", noise_a)
	smoke_mat.set_shader_parameter("k", k)
	smoke_mat.set_shader_parameter("amount", amount)
	smoke_mats.append(smoke_mat)
	var q := QuadMesh.new()
	q.size = Vector2(2, 2)
	q.material = smoke_mat
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_custom_data = true
	mm.mesh = q
	mm.instance_count = puffs
	var r := RandomNumberGenerator.new()
	r.seed = 3232
	for i in puffs:
		mm.set_instance_transform(i, Transform3D())
		mm.set_instance_custom_data(i, Color((i + r.randf() * 0.5) / puffs, r.randf(), 0, 0))
	var mi := MultiMeshInstance3D.new()
	mi.multimesh = mm
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.position = at
	mi.custom_aabb = AABB(Vector3(-4, -1, -5), Vector3(24, 9, 14))
	_add("smoke", mi)

# 카메라: 주인공에서 카메라로 가는 선이 집의 벽이나 지붕에 처음 닿는 곳의 비율(0~1). 닿지 않으면 1이다.
# 집 안에 있으면 카메라도 집 안에 머물고, 문을 지날 때는 문의 구멍으로 따라 나간다.
func camera_clear(target: Vector3, p: Vector3) -> float:
	if house == null: return 1.0
	var n := 36
	for i in range(1, n + 1):
		var t := float(i) / n
		var q := target.lerp(p, t)
		if _house_solid(q) or yard.solid(q):
			# 막힌 자리를 반씩 좁혀 찾는다. 36칸으로만 끊으면 카메라가 움직일 때 한 칸(9 cm)씩 튀었다
			var lo := float(i - 1) / n
			var hi := t
			for j in 5:
				var m := (lo + hi) * 0.5
				var qm := target.lerp(p, m)
				if _house_solid(qm) or yard.solid(qm): hi = m
				else: lo = m
			return maxf(lo - 0.02, 0.0)
	return 1.0

# 카메라가 들어가면 안 되는 곳: 벽(문의 구멍은 뺀다)과 지붕. 면에서 CAM_MARGIN만큼 떨어뜨린다.
# 문짝도 막는다. 창의 구멍과 안쪽 기둥, 들보는 막지 않는다. 작은 구멍으로 카메라를 내보내지 않고, 기둥이 지날
# 때마다 카메라가 주인공 바로 뒤로 튀지 않게 하기 위해서다. 대신 카메라 가까이 온 기둥은 비쳐 보이게 한다(_house).
const CAM_MARGIN := 0.22
func _house_solid(pw: Vector3) -> bool:
	var p := Vector3(pw.x, pw.y - house_pos.y, pw.z) # 높이는 집터에서 잰다
	var l := to_house(p.x, p.z)
	var ax := absf(l.x)
	var ay := absf(l.y)
	var h := house_half() # 바깥 벽면의 반
	var inn: Array = house_info.inner # 안쪽 벽면의 반
	var rf: Dictionary = house_info.roof
	var edge: Array = house_info.roof_edge # 지붕의 길이, 폭, 처마 끝의 높이
	var m := CAM_MARGIN
	var under: float = rf.zb + (rf.hw - ay) * rf.slope # 이 자리의 지붕널 아랫면 높이
	# 지붕: 아랫면에서 m 아래부터 뗏장과 풀 위까지. 박공의 널과 짐승 머리, 처마 끝의 풀이 지붕 끝보다 더 나온다.
	if ax < edge[0] / 2.0 + 1.1 and ay < edge[1] / 2.0 + 0.6:
		if p.y > under - m and p.y < under + rf.thick + 0.7: return true
	if p.y > under: return false
	# 긴 벽 (앞벽의 문 구멍은 뺀다)
	if ax < h.x + m and ay > inn[1] - m and ay < h.y + m:
		var dg: Array = house_info.door_gap
		var in_door: bool = l.y > 0.0 and l.x > dg[0] + 0.12 and l.x < dg[1] - 0.12 and p.y < dg[2] - 0.12
		if not in_door: return true
	# 박공의 벽
	if ay < h.y + m and ax > inn[0] - m and ax < h.x + m: return true
	# 안으로 열어 둔 문짝 (벽에 수직인 판)
	var dl: Array = house_info.door_leaf
	if p.y < house_info.door_gap[2] + m and absf(l.x - dl[0][0]) < m and l.y < dl[0][1] + m and l.y > dl[1][1] - m: return true
	return false

# 롱하우스의 안(안쪽 벽면의 안과 문의 두께)인가. 바닥의 높이를 정한다.
func in_hall(x: float, z: float) -> bool:
	if house_info.is_empty(): return false
	var l := to_house(x, z)
	var inn: Array = house_info.inner
	if absf(l.x) < inn[0] and absf(l.y) < inn[1]: return true
	var dg: Array = house_info.door_gap
	return l.y > 0.0 and l.y < house_half().y + 0.02 and l.x > dg[0] and l.x < dg[1]

# 실내(롱하우스나 식료품 창고)인가. 주인공이 실내의 빛을 받을지를 정한다
func indoors(x: float, z: float) -> bool:
	return in_hall(x, z) or (yard != null and yard.in_room(x, z))

# 주인공이 디디는 높이: 집 안은 흙바닥(pipeline/structures/longhouse.py, 집터에서 0.012 m 둘레)의 위이고,
# 바깥은 땅이다
func floor_y(x: float, z: float) -> float:
	return house_pos.y + 0.012 if in_hall(x, z) else maxf(height(x, z), deck_y(x, z))

# 카메라가 집 안에 있는가 (0 또는 1). 노출을 올리는 데 쓴다.
func camera_inside(p: Vector3) -> bool:
	if house_info.is_empty(): return false
	var l := to_house(p.x, p.z)
	var inn: Array = house_info.inner
	var rf: Dictionary = house_info.roof
	return absf(l.x) < inn[0] and absf(l.y) < inn[1] and p.y - house_pos.y < rf.zb + (rf.hw - absf(l.y)) * rf.slope

# ---------------------------------------------------------------- 실내의 빛

# 집 안은 하늘의 빛을 받지 않는다. 반사 프로브가 실내의 주변광을 어둡고 따뜻한 색으로 바꾸고, 화덕의 불이
# 실내를 비춘다. 둘 다 실내의 메시(이름이 interior_로 시작한다)와 집 안에 들어온 주인공에만 닿는다(빛의 층 2).
# 그래서 화덕의 빛이 그림자 없이도 벽을 뚫고 바깥을 비추지 않는다. (Claude가 정한 결정, game/README.md)
const INTERIOR_LAYER := 2
var hearth_light: OmniLight3D
var hearth_base := 0.0
var fire_t := 0.0
var fire_noise := FastNoiseLite.new()

func _interior() -> void:
	var inn: Array = house_info.inner
	var hr: Array = house_info.hearth
	var top: float = house_info.ridge
	# 상자는 벽과 바닥, 지붕보다 PAD만큼 넓다. 상자의 가장자리(blend_distance)에서는 프로브가 옅어지므로, 안쪽 벽면이
	# 가장자리에 놓이면 벽이 하늘의 주변광을 그대로 받는다. 상자가 덮는 바깥의 메시는 층 1이라 프로브를 받지 않는다.
	var pad := 0.6
	var cy := (top - 0.6) / 2.0
	var probe := ReflectionProbe.new()
	probe.size = Vector3(inn[0] * 2.0 + pad * 2.0, top + 0.6 + 0.4, inn[1] * 2.0 + pad * 2.0)
	probe.transform = house_tf * Transform3D(Basis(), Vector3(0, cy + 0.2, 0))
	probe.origin_offset = Vector3(hr[0], 1.4 - cy - 0.2, 0)
	probe.interior = true
	probe.box_projection = true
	probe.ambient_mode = ReflectionProbe.AMBIENT_COLOR
	probe.ambient_color = Color(0.40, 0.40, 0.41)
	probe.ambient_color_energy = HALL_AMBIENT
	hall_probe = probe
	probe.intensity = HALL_PROBE
	probe.blend_distance = 0.4
	probe.max_distance = 20.0
	probe.update_mode = ReflectionProbe.UPDATE_ONCE
	probe.reflection_mask = INTERIOR_LAYER
	probe.cull_mask = 0xFFFFF & ~REFLECT_LAYER
	_add("interior", probe)
	# 화덕의 불: 숯불 위 0.5 m. 그림자를 그리지 않는다.
	hearth_light = OmniLight3D.new()
	hearth_light.position = house_tf * Vector3(hr[0], 0.55, hr[1])
	hearth_light.light_color = Color(1.0, 0.62, 0.34)
	hearth_base = HALL_HEARTH
	hearth_light.light_energy = hearth_base
	hearth_light.light_specular = 0.25
	hearth_light.omni_range = 9.0
	hearth_light.omni_attenuation = 1.15
	hearth_light.shadow_enabled = false
	hearth_light.light_cull_mask = INTERIOR_LAYER
	_add("interior", hearth_light)
	# 문으로 들어오는 하늘빛
	var dg: Array = house_info.door_gap
	var door := OmniLight3D.new()
	door.position = house_tf * Vector3((dg[0] + dg[1]) / 2.0, 1.0, inn[1] - 0.45)
	door.light_color = Color(0.72, 0.80, 0.92)
	door.light_energy = HALL_DOOR
	hall_door = door
	door.light_specular = 0.1
	door.omni_range = 4.5
	door.omni_attenuation = 1.4
	door.shadow_enabled = false
	door.light_cull_mask = INTERIOR_LAYER
	_add("interior", door)
	# 불꽃: 셰이더로 그리는 판 세 장을 60도씩 돌려 세운다
	fire_noise.seed = 3
	fire_noise.frequency = 1.0
	var fm := _shader_mat("res://shaders/flame.gdshader")
	flame_mat = fm
	var q := QuadMesh.new()
	q.size = Vector2(0.62, 0.78)
	for k in 3:
		var mi := MeshInstance3D.new()
		mi.mesh = q
		mi.material_override = fm
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.transform = house_tf * Transform3D(Basis(Vector3.UP, PI * k / 3.0), Vector3(hr[0], 0.05 + 0.39, hr[1]))
		_add("interior", mi)

# ---------------------------------------------------------------- 가구

# 침대, 식탁, 긴 의자, 전리품 거치대와 거치대에 건 방패와 검. 가구는 따로 된 에셋이다(pipeline/structures/furniture.py).
# 놓는 자리는 data/longhouse.json의 slots에, 물체마다의 충돌 상자와 쓰는 자리, 거는 점은 data/furniture.json에 있다.
# 가구는 실내의 메시처럼 층 2에 두어 화덕의 빛과 실내의 프로브를 받는다.
var furniture := {} # 자리 이름 → {node, asset, use: 세계의 (x, z), yaw: 쓰는 사람이 보는 방향(세계)}
var furniture_info := {}

func _furniture() -> void:
	if not FileAccess.file_exists("res://data/furniture.json"): return
	furniture_info = JSON.parse_string(FileAccess.get_file_as_string("res://data/furniture.json"))
	var slots: Dictionary = house_info.get("slots", {})
	for slot in slots:
		var s: Dictionary = slots[slot]
		var asset: String = s.get("asset", "")
		if asset == "" or not furniture_info.has(asset): continue
		var a: Dictionary = furniture_info[asset]
		var yaw := deg_to_rad(float(s.get("yaw", 0)))
		# 집의 좌표에서의 자리. 흙바닥(0.012 m) 위에 놓는다.
		var local := Transform3D(Basis(Vector3.UP, yaw), Vector3(s.pos[0], 0.008, s.pos[1]))
		var node := _furniture_node(asset, house_tf * local)
		if node == null: continue
		# 거치대의 거는 점에 방패와 검을 건다. 거는 점은 (x, 높이, 벽에서 나온 거리)다.
		for mk in a.get("mounts", {}):
			var m: Dictionary = a.mounts[mk]
			if m.get("item") == null: continue
			_furniture_node(m.item, house_tf * local * Transform3D(Basis(), Vector3(m.pos[0], m.pos[1], m.pos[2])))
		# 충돌 상자: 집의 좌표에 축을 맞춘 상자다. yaw가 90도의 배수가 아니면 감싸는 상자로 넓힌다.
		if a.has("collide"):
			var c := Vector2(a.collide.c[0], a.collide.c[1]).rotated(-yaw) + Vector2(s.pos[0], s.pos[1])
			var h := Vector2(a.collide.h[0], a.collide.h[1])
			var cs := absf(cos(yaw))
			var sn := absf(sin(yaw))
			h = Vector2(h.x * cs + h.y * sn, h.x * sn + h.y * cs)
			obstacles.insert(0, {"box": true, "c": c, "h": h, "furniture": slot})
		var use := Vector3.ZERO
		var use_yaw := 0.0
		if a.has("use"):
			var u3 := house_tf * local * Vector3(a.use.pos[0], 0, a.use.pos[1])
			use = u3
			use_yaw = house_yaw + yaw + deg_to_rad(float(a.use.get("yaw", 180)))
		furniture[slot] = {"node": node, "asset": asset, "use": Vector2(use.x, use.z), "yaw": use_yaw}

func _furniture_node(asset: String, tf: Transform3D) -> Node3D:
	var path := "res://assets/furniture/%s.glb" % asset
	if not ResourceLoader.exists(path): return null
	var node: Node3D = load(path).instantiate()
	node.transform = tf
	_add("furniture", node)
	for mi in node.find_children("*", "MeshInstance3D", true, false):
		mi.layers = INTERIOR_LAYER
		# 집 안에는 햇빛이 거의 들지 않는다. 해의 그림자 지도에 가구를 그리지 않아 그리는 횟수를 아낀다.
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		for i in mi.mesh.get_surface_count():
			var mat = mi.mesh.surface_get_material(i)
			if not (mat is StandardMaterial3D): continue
			var m: StandardMaterial3D = mat.duplicate()
			# 꼭짓점 색(판자마다의 밝기, 담요와 양털의 그늘)을 텍스처의 색에 곱한다. glTF의 색은 선형이다.
			m.vertex_color_use_as_albedo = true
			m.vertex_color_is_srgb = false
			m.texture_filter = BaseMaterial3D.TEXTURE_FILTER_LINEAR_WITH_MIPMAPS_ANISOTROPIC
			# Godot은 glTF의 반사(KHR_materials_specular)를 읽지 않는다. 쇠가 아닌 것은 낮춘다.
			if m.metallic < 0.5: m.metallic_specular = 0.25
			mi.set_surface_override_material(i, m)
	return node

# 화덕의 불이 흔들린다
# 가끔 부는 센 바람 (#32): 잔잔한 때가 18~40초 이어지다가, 앞머리 하나나 둘이 주인공의 둘레를 쓸고 지나간다.
# 사용자가 "가끔씩 한두번 정도 불고, 그 불때 눈에 띄는게 더 인상적일것 같아"라고 했다. 빠르기와 간격은 Claude가 정한 결정이다.
const GUST_SPEED := 8.0  # 앞머리가 나아가는 빠르기(m/s)
const GUST_FROM := 58.0  # 주인공보다 이만큼(m) 바람이 오는 쪽에서 일어난다
const GUST_LIFE := 23.0  # 일어나서 잦아들 때까지(초). 주인공을 지나 약 120 m를 더 간다
const WIND_DIR := Vector2(0.872, 0.490) # wind.gdshaderinc와 같다
var wind_at := Vector2.ZERO # 바람이 쓸고 지나갈 가운데: 주인공의 자리 (main.gd가 넣는다)
var gusts: Array[Dictionary] = [{}, {}]
var gust_wait := 6.0 # 다음 바람까지 남은 시간(초)
var gust_rng := RandomNumberGenerator.new()

# 바람을 일으킨다. n은 앞머리의 수(1이나 2), power는 세기다
func blow(n: int, power: float) -> void:
	for i in 2:
		if i >= n:
			gusts[i] = {}
			continue
		# 둘째는 3~5초 뒤에 따라오고, 첫째보다 약하거나 비슷하다
		var late := 0.0 if i == 0 else gust_rng.randf_range(3.0, 5.0)
		gusts[i] = {"s": wind_at.dot(WIND_DIR) - GUST_FROM - late * GUST_SPEED, "t": -late, "k": power * (1.0 if i == 0 else gust_rng.randf_range(0.6, 0.95)), "seed": gust_rng.randf()}

func _tick_wind(dt: float) -> void:
	var on := false
	for i in 2:
		var g := gusts[i]
		var v := Vector4.ZERO
		if not g.is_empty():
			g.t += dt
			g.s += GUST_SPEED * dt
			if g.t > GUST_LIFE: gusts[i] = {}
			else:
				on = true
				# 멀리서 차츰 세어지고, 지나간 뒤 차츰 잦아든다
				v = Vector4(g.s, g.k * smoothstep(0.0, 2.5, g.t) * (1.0 - smoothstep(GUST_LIFE - 6.0, GUST_LIFE, g.t)), g.seed, 0.0)
		RenderingServer.global_shader_parameter_set("gust_a" if i == 0 else "gust_b", v)
	if on: return
	gust_wait -= dt
	if gust_wait <= 0.0:
		gust_wait = gust_rng.randf_range(18.0, 40.0)
		blow(1 if gust_rng.randf() < 0.6 else 2, gust_rng.randf_range(0.75, 1.0))

var cloud_t := 0.0

func tick(dt: float) -> void:
	_tick_time(dt)
	_tick_turn(dt)
	_tick_shade()
	cloud_t += dt
	RenderingServer.global_shader_parameter_set("cloud_time", cloud_t)
	RenderingServer.global_shader_parameter_set("haze_time", cloud_t)
	if _night_k > 0.0: _aurora_flow()
	_tick_wind(dt)
	if hearth_light == null: return
	fire_t += dt
	var f := 0.82 + 0.12 * fire_noise.get_noise_1d(fire_t * 7.0) + 0.06 * fire_noise.get_noise_1d(fire_t * 23.0 + 40.0)
	hearth_light.light_energy = hearth_base * f
	if dusk != null: dusk.tick(fire_t, fire_noise, f)

# ---------------------------------------------------------------- 바위

# 바위의 메시: 이십면체를 세 번 쪼개고, 노이즈로 울퉁불퉁하게 만들고, 바닥을 깎는다.
# 바위는 갈라진 틈을 따라 쪼개지므로, 무작위 평면 몇 장(cuts)으로 잘라 평평한 면과 모서리를 낸다. 처음에는 노이즈만
# 써서 둥근 반죽 덩어리처럼 보였다. 평면은 따로 둔 난수로 정해서, 다른 것의 자리를 정하는 난수의 순서를 바꾸지 않는다.
# r을 주면 납작한 정도와 잔 떨림도 r로 정한다(곶의 바위 덩어리). (#30, Claude가 정한 결정)
func _rock_mesh(seed: int, cuts: int = 3, cut_d: Vector2 = Vector2(0.78, 0.92), r: RandomNumberGenerator = null, subdiv: int = 3) -> ArrayMesh:
	var rr: RandomNumberGenerator = rng if r == null else r
	var pr := RandomNumberGenerator.new()
	pr.seed = seed * 7919 + 11
	var planes := []
	for _c in cuts:
		var pn := Vector3(pr.randf_range(-1.0, 1.0), pr.randf_range(-0.35, 1.0), pr.randf_range(-1.0, 1.0)).normalized()
		planes.append([pn, pr.randf_range(cut_d.x, cut_d.y)])
	var t := (1.0 + sqrt(5.0)) / 2.0
	var v := [Vector3(-1, t, 0), Vector3(1, t, 0), Vector3(-1, -t, 0), Vector3(1, -t, 0),
		Vector3(0, -1, t), Vector3(0, 1, t), Vector3(0, -1, -t), Vector3(0, 1, -t),
		Vector3(t, 0, -1), Vector3(t, 0, 1), Vector3(-t, 0, -1), Vector3(-t, 0, 1)]
	for i in v.size(): v[i] = v[i].normalized()
	var f := [[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4], [11, 10, 2],
		[10, 7, 6], [7, 1, 8], [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11],
		[6, 2, 10], [8, 6, 7], [9, 8, 1]]
	for _k in subdiv:
		var cache := {}
		var nf := []
		for tri in f:
			var m := []
			for e in 3:
				var a: int = tri[e]
				var b: int = tri[(e + 1) % 3]
				var key := Vector2i(mini(a, b), maxi(a, b))
				if not cache.has(key):
					v.append(((v[a] + v[b]) * 0.5).normalized())
					cache[key] = v.size() - 1
				m.append(cache[key])
			nf.append([tri[0], m[0], m[2]])
			nf.append([tri[1], m[1], m[0]])
			nf.append([tri[2], m[2], m[1]])
			nf.append([m[0], m[1], m[2]])
		f = nf
	var n := FastNoiseLite.new()
	n.seed = seed
	n.frequency = 0.9
	n.fractal_octaves = 4
	var sq := rr.randf_range(0.55, 0.8)
	var pts := PackedVector3Array()
	for p in v:
		var d: float = 1.0 + 0.32 * n.get_noise_3dv(p * 1.0) + 0.1 * n.get_noise_3dv(p * 3.3 + Vector3(5, 5, 5))
		var q: Vector3 = p * d
		for pl in planes:
			var e: float = q.dot(pl[0]) - pl[1]
			if e > 0.0: q -= pl[0] * e * 0.94
		q.y *= sq
		q.x *= rr.randf_range(0.98, 1.02)
		if q.y < -0.18: q.y = -0.18 + (q.y + 0.18) * 0.25
		pts.append(q)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for p in pts: st.add_vertex(p)
	for tri in f:
		st.add_index(tri[0])
		st.add_index(tri[2])
		st.add_index(tri[1])
	st.generate_normals()
	return st.commit()

func _rocks() -> void:
	var meshes := []
	for i in 5:
		meshes.append(_rock_mesh(100 + i))
		await breathe()
	var mat := _shader_mat("res://shaders/rock.gdshader")
	mat.set_shader_parameter("joint_map", load("res://assets/ground/cliff.png"))
	# 바위의 자리는 pipeline/terrain/bake.py가 정한다: 해변의 돌, 곶의 발치, 개울 골짜기, 풀밭에 박힌 바위.
	# 걸을 수 있는 범위에 걸친 바위는 주인공이 비켜 간다. 자리는 #17에서 다시 놓는다.
	for it in terrain.rocks:
		if in_house(it[0], it[1], it[2] + 1.5): continue
		await breathe()
		_place_rock(meshes, mat, it[0], it[1], it[2], it[4])
		if not it[4] and can_be(Vector2(it[0], it[1])): _late.append({"x": it[0], "z": it[1], "r": it[2] * 0.95}) # 개울가의 바위도 막는다
	await _outcrops(mat)

# 곶과 서쪽 등성이의 바위 덩어리: 높이 지형만으로는 바위가 매끈한 언덕(반죽 덩어리)이 되어서, 가파른 곳에 크게 깎인 바위를
# 반쯤 묻어 바위의 면과 턱을 만든다. 걸을 수 있는 범위에는 들어오지 않게 놓는다. 메시마다 MultiMesh 한 덩어리로 그린다.
# 자리는 따로 둔 난수로 정해서 다른 것의 자리를 바꾸지 않는다. (#30, Claude가 정한 결정)
const OUTCROP_RECT := Rect2(-84.0, -60.0, 40.0, 112.0) # x, z, 폭, 깊이
const WALL_SLABS := false
const OUTCROP_STEP := 2.9
const OUTCROP_CELL := 14.0
var outcrop_count := 0
## 벽에서 떨어진 돌: 가파른 벽의 발치에 크고 작은 돌이 쌓인다. 벽에 가까울수록 많다 (#30, Claude가 정한 결정)
func _talus(r: RandomNumberGenerator, xf: Array) -> void:
	# 메시의 번호: 큰 돌은 0~3, 잔돌(0.6 m보다 작은 것)은 4~6
	var kind := func(sz: float) -> int: return 4 + r.randi() % 3 if sz < 0.6 else r.randi() % 4
	var x := OUTCROP_RECT.position.x
	while x < OUTCROP_RECT.end.x:
		await breathe()
		var z := OUTCROP_RECT.position.y
		while z < OUTCROP_RECT.end.y:
			var px := x + r.randf_range(-0.8, 0.8)
			var pz := z + r.randf_range(-0.8, 0.8)
			var big := pow(r.randf(), 3.0)
			var size := lerpf(0.2, 1.3, big)
			var yaw := r.randf() * TAU
			var keep := r.randf()
			var sq := r.randf_range(0.6, 1.0)
			z += 1.15
			var h := height(px, pz)
			if h < -0.3: continue
			if _slope(px, pz) > 0.5:
				# 벽의 발치: 바로 아래에 평평한 땅이 있는 자리에는 벽에 기댄 돌을 둔다. 풀보다 커서 벽과 풀밭이 만나는
				# 곧은 선을 끊는다 (평가자가 "벽이 풀밭에 칼로 자른 듯 꽂혀 있다"고 했다)
				var low := h
				for k in 8:
					var a := TAU * k / 8.0
					var qx := px + cos(a) * 1.7
					var qz := pz + sin(a) * 1.7
					if _slope(qx, qz) < 0.45: low = minf(low, height(qx, qz))
				if low > h - 0.35 or keep > 0.92: continue
				size = lerpf(0.4, 1.25, r.randf() * r.randf() + 0.1)
				var out := true
				for k in 8:
					var a := TAU * k / 8.0
					if in_bounds(px + cos(a) * size * 0.8, pz + sin(a) * size * 0.8): out = false
				if not out: size *= 0.55
				if in_bounds(px, pz): continue
				xf[kind.call(size)].append(Transform3D(Basis(Vector3.UP, yaw).scaled(Vector3(size, size * sq, size * r.randf_range(0.7, 1.1))), Vector3(px, lerpf(low, h, 0.15) - size * sq * 0.05, pz)))
				# 큰 돌 둘레에 부서진 잔돌이 모인다
				for k in r.randi_range(2, 5):
					var a := r.randf() * TAU
					var q := Vector2(px, pz) + Vector2(cos(a), sin(a)) * (size * 0.9 + r.randf_range(0.1, 0.9))
					var ss := r.randf_range(0.15, 0.42)
					if _slope(q.x, q.y) > 0.7: continue
					if in_bounds(q.x, q.y): ss = minf(ss, 0.26)
					xf[kind.call(ss)].append(Transform3D(Basis(Vector3.UP, r.randf() * TAU).scaled(Vector3(ss, ss * 0.8, ss)), Vector3(q.x, height(q.x, q.y) - ss * 0.16, q.y)))
				continue
			# 벽까지의 거리: 네 방향에서 가파른 곳을 찾는다
			var near := 9.0
			for k in 8:
				var a := TAU * k / 8.0
				for d in [1.2, 2.4, 3.8]:
					var qx: float = px + cos(a) * d
					var qz: float = pz + sin(a) * d
					if _slope(qx, qz) > 0.7 and height(qx, qz) > h + 0.3: near = minf(near, d)
			if near > 5.0 or keep > 1.05 - near * 0.24: continue
			# 높은 턱에는 비바람에 쓸려 남은 돌이 드물다. 턱마다 고르게 놓으면 납작한 돌을 뿌려 놓은 듯 보였다 (#30)
			if h > 3.2 and keep > 0.22: continue
			# 걸을 수 있는 땅에는 큰 돌을 두지 않는다. 벽에 바로 붙은 자리에는 발목보다 낮은 잔돌만 둔다
			var fit := true
			for k in 8:
				var a := TAU * k / 8.0
				if in_bounds(px + cos(a) * size * 1.3, pz + sin(a) * size * 1.3): fit = false
			if not fit:
				if near > 2.5: continue
				size = 0.12 + 0.2 * big
			var b := Basis(Vector3.UP, yaw).scaled(Vector3(size, size * sq, size * r.randf_range(0.7, 1.1)))
			xf[kind.call(size)].append(Transform3D(b, Vector3(px, h - size * sq * 0.42, pz)))
		x += 1.15


func _slope(px: float, pz: float) -> float:
	return Vector2(height(px + 0.8, pz) - height(px - 0.8, pz), height(px, pz + 0.8) - height(px, pz - 0.8)).length() / 1.6


func _outcrops(base_mat: ShaderMaterial) -> void:
	# 곶의 바위 판은 그 밑의 바탕 바위(지형의 바위 칠)와 같은 밝기와 빛깔로 칠한다. 바닷가의 둥근 돌 색을 그대로 쓰면
	# 그늘에서 바탕 바위보다 20~30% 어둡고 덜 푸르러서, 따로 붙인 돌로 읽혔다.
	var mat: ShaderMaterial = base_mat.duplicate()
	mat.set_shader_parameter("stone_a", Color(0.50, 0.48, 0.44))
	mat.set_shader_parameter("stone_b", Color(0.31, 0.30, 0.275))
	mat.set_shader_parameter("merged", true)
	if planted.has("outcrops") and not planting:
		for arr in planted.outcrops: _outcrop(arr, mat)
		outcrop_count = planted.outcrop_count
		return
	var r := RandomNumberGenerator.new()
	r.seed = 3030
	var meshes := []
	for i in 4:
		meshes.append(_rock_mesh(300 + i, 7, Vector2(0.5, 0.78), r, 2))
		await breathe()
	var xf := []
	for i in meshes.size(): xf.append([])
	var x := OUTCROP_RECT.position.x
	while x < OUTCROP_RECT.end.x:
		await breathe()
		var z := OUTCROP_RECT.position.y
		while z < OUTCROP_RECT.end.y:
			var px := x + r.randf_range(-1.4, 1.4)
			var pz := z + r.randf_range(-1.4, 1.4)
			var size := r.randf_range(1.8, 4.2)
			var yaw := r.randf() * TAU
			var mi := r.randi() % meshes.size()
			var tilt := r.randf_range(0.75, 1.0)
			var squash := r.randf_range(0.75, 1.15)
			z += OUTCROP_STEP
			# 곶의 북쪽, 마당 서쪽의 바위 비탈에서는 작은 돌만 깊이 묻는다. 큰 바위는 골에 걸려 떠 보였다 (#30)
			var inland := pz < 14.0
			if inland: size *= 0.42
			var h := height(px, pz)
			if h < -1.5: continue
			var gx := (height(px + 1.5, pz) - height(px - 1.5, pz)) / 3.0
			var gz := (height(px, pz + 1.5) - height(px, pz - 1.5)) / 3.0
			var sl := Vector2(gx, gz).length()
			if sl < 0.38 or in_bounds(px, pz): continue
			# 가파른 벽(40도 넘게)에는 둥근 바위를 붙이지 않고, 벽에서 비어져 나온 넓고 얇은 바위 판(턱)을 둔다. 둥근 바위는
			# 덜 가파른 밑동과 곶에 모인다. (처음에는 벽에 둥근 바위를 고르게 붙여서 스티커처럼 보였다.)
			var slab := sl > 0.62
			if slab:
				if r.randf() > 0.55: continue
				size = r.randf_range(3.2, 5.6)
				squash = r.randf_range(0.3, 0.45)
				tilt = 1.0
				# 벽에 판과 틈의 그림을 넣은 뒤로는 벽에 붙인 판이 스티커처럼 떠 보여서, 가파른 벽은 비워 둔다 (#30)
				if not WALL_SLABS: continue
			# 걸을 수 있는 범위에 닿으면 줄인다 (경계 가까이는 작은 바위)
			var fit := false
			while size >= 0.9:
				fit = true
				for k in 8:
					var a := TAU * k / 8.0
					if in_bounds(px + cos(a) * size * 1.5, pz + sin(a) * size * 1.5): fit = false
				if fit: break
				size *= 0.8
			if not fit: continue
			# 비탈의 기울기만큼 눕혀서 아래쪽이 뜨지 않게 하고, 납작한 몸의 아래를 비탈 속에 묻는다
			var up := Vector3(-gx, 1.0, -gz).normalized().lerp(Vector3.UP, 1.0 - tilt).normalized()
			var b := Basis(Vector3.UP, yaw)
			var axis := Vector3.UP.cross(up)
			if axis.length() > 1e-4: b = Basis(axis.normalized(), Vector3.UP.angle_to(up)) * b
			b = b.scaled(Vector3(size, size * squash, size * r.randf_range(0.8, 1.2)))
			var lowest := h
			for k in 8:
				var a := TAU * k / 8.0
				lowest = minf(lowest, height(px + cos(a) * size * 0.95, pz + sin(a) * size * 0.95))
			# 돌의 둘레에서 가장 낮은 땅까지 묻는다. 능선처럼 땅이 빨리 떨어지는 자리에서는 돌이 거의 다 묻히거나 밑면이
			# 허공에 드러나므로 놓지 않는다 (평가자 넷이 모두 "공중에 뜬 돌"이라고 했다, #30)
			var drop := (h - lowest) * (1.0 - tilt * 0.5) + (0.3 if slab else (0.34 if inland else 0.12)) * size
			if drop > size * squash * 0.8: continue
			xf[mi].append(Transform3D(b, Vector3(px, h - drop, pz)))
		x += OUTCROP_STEP
	# 벽 밑의 잔돌은 면이 적은 메시로 그린다(320 → 80 삼각형). 큰 메시로 그리면 숲 장면의 삼각형이 11% 늘었다
	var lr := RandomNumberGenerator.new()
	lr.seed = 3131
	for i in 3:
		meshes.append(_rock_mesh(320 + i, 7, Vector2(0.5, 0.78), lr, 1))
		xf.append([])
	await _talus(r, xf)
	await breathe()
	# 구역(OUTCROP_CELL 사방)마다 바위를 한 메시로 합쳐 그린다. MultiMesh 하나로 그리면 곶 전체가 한 덩어리라서,
	# 곶이 화면이나 그림자의 끝에 조금만 걸려도 모든 바위를 그렸다 (집 안에서도 삼각형이 15만 개 늘었다).
	var arrays := []
	for m in meshes: arrays.append((m as ArrayMesh).surface_get_arrays(0))
	var cells := {}
	for i in meshes.size():
		for t in xf[i]:
			var key := Vector2i(floori((t.origin.x - OUTCROP_RECT.position.x) / OUTCROP_CELL), floori((t.origin.z - OUTCROP_RECT.position.y) / OUTCROP_CELL))
			if not cells.has(key): cells[key] = []
			cells[key].append([arrays[i], t])
	if planting: planted["outcrops"] = []
	for key in cells:
		var arr := _merge_rocks(cells[key])
		_outcrop(arr, mat)
		if planting: planted.outcrops.append(arr)
	outcrop_count = 0
	for i in meshes.size(): outcrop_count += xf[i].size()
	if planting: planted["outcrop_count"] = outcrop_count

func _outcrop(arr: Array, mat: Material) -> void:
	var m := ArrayMesh.new()
	m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	var mi := MeshInstance3D.new()
	mi.mesh = m
	mi.material_override = mat
	# 물에 닿은 바위는 물에도 비친다. 빠뜨리면 바위에 가려야 할 먼 벽이 비친 그림에 네모난 구멍으로 드러난다 (#29)
	if m.get_aabb().position.y < 0.3: mi.layers = 1 | REFLECT_LAYER
	_add("outcrops", mi)

# 바위 여럿을 한 메시로 합친다. 바위의 칠(rock.gdshader)이 쓰는 바위 안의 높이(아래쪽을 어둡게 하는 데 쓴다)는
# 합치면 잃으므로, 꼭짓점 색의 R에 (y + 1) / 2로 담는다. 노멀은 MultiMesh로 그릴 때와 같게 바위의 기저로 돌린다.
func _merge_rocks(items: Array) -> Array:
	var vv := PackedVector3Array()
	var nn := PackedVector3Array()
	var cc := PackedColorArray()
	var ii := PackedInt32Array()
	for it in items:
		var a: Array = it[0]
		var t: Transform3D = it[1]
		var base := vv.size()
		var va: PackedVector3Array = a[Mesh.ARRAY_VERTEX]
		var na: PackedVector3Array = a[Mesh.ARRAY_NORMAL]
		for k in va.size():
			vv.append(t * va[k])
			nn.append((t.basis * na[k]).normalized())
			cc.append(Color(clampf((va[k].y + 1.0) * 0.5, 0.0, 1.0), 0.0, 0.0))
		for idx in (a[Mesh.ARRAY_INDEX] as PackedInt32Array): ii.append(base + idx)
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = vv
	arr[Mesh.ARRAY_NORMAL] = nn
	arr[Mesh.ARRAY_COLOR] = cc
	arr[Mesh.ARRAY_INDEX] = ii
	return arr

func _place_rock(meshes: Array, mat: Material, x: float, z: float, s: float, obstacle: bool) -> void:
	var mi := MeshInstance3D.new()
	mi.mesh = meshes[rng.randi() % meshes.size()]
	mi.material_override = mat
	mi.scale = Vector3.ONE * s
	mi.rotation = Vector3(rng.randf_range(-0.12, 0.12), rng.randf() * TAU, rng.randf_range(-0.12, 0.12))
	# 비탈에서도 바위가 뜨지 않게, 바위가 덮는 자리의 가장 낮은 땅에 맞춰 묻는다
	var ground := height(x, z)
	for k in 8:
		var a := TAU * k / 8.0
		ground = minf(ground, height(x + cos(a) * s * 0.9, z + sin(a) * s * 0.9))
	mi.position = Vector3(x, ground - 0.06 * s, z)
	if ground < 0.35: mi.layers = 1 | REFLECT_LAYER # 물가의 바위는 물에도 비친다
	_add("rocks", mi)
	if obstacle:
		obstacles.append({"x": x, "z": z, "r": s * 0.95})

# ---------------------------------------------------------------- 나무

# 나무는 pipeline/vegetation이 만든다(소나무, 가문비나무, 자작나무 각 세 가지 모델과, 여섯 가지씩 옆에서 구운 그림).
# - 가까운 나무(terrain.trees: 마당의 자작나무, 개울가, 숲 비탈의 아래 끝)는 모델(GLB)로 심는다. 그림자를 드리운다.
# - 숲의 나무(terrain.forest, bake.py가 땅의 메시 위에 심는다)는 카메라를 향해 서는 판에 구운 그림을 붙여서
#   MultiMesh 한 덩어리(450 m 칸)씩 그린다. 판은 해와 하늘의 빛을 구운 노멀로 받는다. 칸을 150 m로 잡으면 처음
#   화면에서 그리기 호출이 86번(물에 비친 그림 포함) 들어서 크게 잡았다. (Claude가 정한 결정)
const TREE_SPECIES := ["pine", "spruce", "birch"]
const FOREST_TILE := 450.0
var tree_meshes := {} # "pine-a" -> Mesh

func _tree_library() -> void:
	var seen := {}
	for sp in TREE_SPECIES:
		await breathe()
		var path := "res://assets/vegetation/%s.glb" % sp
		if not ResourceLoader.exists(path): continue
		var scn: Node = (load(path) as PackedScene).instantiate()
		# a~c는 큰 나무, s1~s3은 덤불과 어린 나무(_shrubs)다
		for v in ["a", "b", "c", "s1", "s2", "s3"]:
			var mi := scn.find_child("%s-%s" % [sp, v], true, false) as MeshInstance3D
			if mi == null: continue
			var mesh: Mesh = mi.mesh
			for si in mesh.get_surface_count():
				var m := mesh.surface_get_material(si) as BaseMaterial3D
				if m == null: continue
				# 꼭짓점 색(수관 안쪽의 그늘과 잎마다의 빛깔)을 바탕색에 곱한다
				m.vertex_color_use_as_albedo = true
				if m.transparency != BaseMaterial3D.TRANSPARENCY_DISABLED:
					mesh.surface_set_material(si, _leaf_material(m))
					# 가문비나무의 바늘잎은 구운 색이 거의 검다. 먼 나무의 그림(impostor.gdshader의 spruce_near)과 같이 밝힌다 (#28)
					# 가지의 층 사이의 틈이 이미 잎 뭉치를 가르므로, 문턱을 흩뜨려 틈을 되살리는 처리는 쓰지 않는다. 쓰면 층이 메워진다
					if sp == "spruce":
						_leaf_of[m].set_shader_parameter("tint", Vector3(1.9, 1.85, 1.25))
						for q in ["crumb", "crumb_low", "fleck"]: _leaf_of[m].set_shader_parameter(q, 0.0)
					if sp == "birch" and ResourceLoader.exists("res://assets/vegetation/birch-winter-color.png"):
						_leaf_of[m].set_shader_parameter("deciduous", 1.0)
						_leaf_of[m].set_shader_parameter("winter_tex", load("res://assets/vegetation/birch-winter-color.png"))
					continue
				if seen.has(m): continue # 한 GLB의 나무들은 껍질의 재질을 나눠 쓴다
				seen[m] = true
				m.metallic_specular = 0.2
				m.roughness = 0.9
				tree_mats.append([m, m.albedo_color])
			tree_meshes["%s-%s" % [sp, v]] = mesh
			mesh.set_meta("sp", sp)
		Spinner.toss(scn)

# 잎의 재질: 엔진의 기본 재질에서 그림만 옮겨 받아 leaves.gdshader로 바꾼다. 세 모델이 같은 재질을 나눠 쓰므로 한 번만 만든다
var _leaf_of := {}
func _leaf_material(m: BaseMaterial3D) -> ShaderMaterial:
	if _leaf_of.has(m): return _leaf_of[m]
	var l := ShaderMaterial.new()
	l.shader = load("res://shaders/leaves.gdshader")
	l.set_shader_parameter("color_tex", m.albedo_texture)
	l.set_shader_parameter("normal_tex", m.normal_texture)
	l.set_shader_parameter("noise_a", noise_a)
	_leaf_of[m] = l
	leaf_mats.append(l)
	return l

func _trees() -> void:
	await _tree_library()
	if tree_meshes.is_empty(): return
	# 가까운 나무: 자리의 숲의 바닥이 짙으면 가문비나무와 소나무, 풀밭과 마당에서는 자작나무를 많이 둔다
	for it in terrain.trees:
		await breathe()
		var x: float = it[0]
		var z: float = it[1]
		var forest := _splat_at(x, z).a
		var r := rng.randf()
		var sp := "birch"
		if forest > 0.4:
			sp = "spruce" if r < 0.55 else ("pine" if r < 0.9 else "birch")
		elif r > 0.72:
			sp = "pine"
		var key := "%s-%s" % [sp, ["a", "b", "c"][rng.randi() % 3]]
		if not tree_meshes.has(key): continue
		var s := rng.randf_range(0.78, 1.05)
		var rot := Vector3(rng.randf_range(-0.03, 0.03), rng.randf() * TAU, rng.randf_range(-0.03, 0.03))
		if it.size() > 3: continue # 밭과 다리 때문에 뺀 나무. 뒤의 나무가 바뀌지 않게 난수만 쓴다 (#19)
		var mi := MeshInstance3D.new()
		mi.mesh = tree_meshes[key]
		mi.position = Vector3(x, height(x, z) - _sink(x, z, s), z)
		mi.rotation = rot
		mi.scale = Vector3.ONE * s
		_add("trees", mi)
		if it[2] or can_be(Vector2(x, z)):
			var tr := (0.16 if sp == "birch" else 0.24) * s
			(obstacles if it[2] else _late).append({"seg": true, "a": Vector2(x, z), "b": Vector2(x, z), "r": tr + 0.08})
		stems.append([Vector2(x, z), sp, s])
	await breathe()
	await _shrubs()
	await breathe()
	await _forest()

# 나무를 묻는 깊이: 비탈에서는 줄기의 아래쪽 절반이 드러나 허공에서 끊긴 것처럼 보였다(독립 평가자 둘). 줄기의 굵기에 기울기를 곱한 만큼 더 묻는다 (#28)
func _sink(x: float, z: float, s: float) -> float:
	return 0.15 + 0.42 * s * minf(_slope(x, z), 1.4)

var stems := [] # 가까운 나무: [자리 (x, z), 종, 크기]

# 이 자리에 볕이 드는 몫(0~1). 사람의 얼굴은 그림자 지도를 읽지 않고 이 값 하나를 쓴다. 그림자 지도로는 나뭇잎 그림자의 흐린 가장자리가
# 살에 반점으로 찍혀서 사용자가 "더 심해졌네"라고 했다. 가까운 나무의 갓은 볕이 새어 드는 타원체로, 집과 창고는 지붕 아래의 덩어리로 본다.
# 얼굴 전체가 고르게 어두워지는 대신, 나무 밑에서도 얼굴에 잎 그림자가 지지 않는다 (#55, Claude가 정한 결정)
var crowns := [] # 갓: [가운데, 반지름(가로, 세로), 빽빽함]
func sun_open(at: Vector3) -> float:
	if in_hall(at.x, at.z): return 0.0
	if crowns.is_empty() and perf_groups.has("trees"):
		for n in perf_groups.trees:
			if not (n is MeshInstance3D) or n.cast_shadow == GeometryInstance3D.SHADOW_CASTING_SETTING_OFF: continue
			var b: AABB = n.global_transform * n.get_aabb()
			if b.size.y < 2.0 or b.size.x > 16.0: continue
			var birch: bool = n.mesh.has_meta("sp") and n.mesh.get_meta("sp") == "birch"
			crowns.append([b.get_center() + Vector3(0, b.size.y * 0.10, 0), Vector2(maxf(b.size.x, b.size.z) * 0.40, b.size.y * 0.40), 1.5 if birch else 2.4])
	var d := sun.global_basis.z
	var t := 1.0
	for c in crowns:
		var o: Vector3 = at - c[0]
		if absf(o.x) > 42.0 or absf(o.z) > 42.0: continue
		var k := Vector3(1.0 / c[1].x, 1.0 / c[1].y, 1.0 / c[1].x)
		o *= k
		var e := d * k
		var a := e.dot(e)
		var b := o.dot(e)
		var q := b * b - a * (o.dot(o) - 1.0)
		if q <= 0.0 or -b + sqrt(q) <= 0.0: continue
		var far := (-b + sqrt(q)) / a
		var near := maxf((-b - sqrt(q)) / a, 0.0)
		t *= exp(-float(c[2]) * (far - near) * sqrt(a) * 0.5)
	# 지붕 아래의 덩어리를 얼마나 비켜 가는지. 가장자리에서는 반그늘이 된다
	var rooms := [[house_tf, Vector2(house_info.rect[0] * 0.5, house_info.rect[1] * 0.5), house_info.roof.zb, house_info.roof.slope, house_info.roof.hw]]
	if yard != null:
		for s in yard.solids:
			rooms.append([(s.tf as Transform3D).affine_inverse() * Transform3D(Basis(Vector3.UP, PI / 2.0), Vector3.ZERO), Vector2(s.roof.half[1], s.roof.half[0]), s.roof.eave, s.roof.slope, s.roof.half[0]])
	for r in rooms:
		var inv: Transform3D = (r[0] as Transform3D).affine_inverse()
		var o := inv * at
		var e := inv.basis * d
		if Vector2(o.x, o.z).length() > 45.0: continue
		var deep := -9.0
		for i in 90:
			var p := o + e * (0.4 * i)
			deep = maxf(deep, minf(minf(r[1].x - absf(p.x), r[1].y - absf(p.z)), minf(r[2] + (r[4] - absf(p.z)) * r[3] - p.y, 2.0)))
		t *= 1.0 - smoothstep(-0.25, 0.25, deep)
	return t
const SHRUB_TILE := 90.0
const SHRUB_FAR := 130.0 # 이보다 먼 덤불은 그리지 않는다 (m)

# 덤불과 어린 나무: 가까운 나무 41그루는 고른 간격으로 서 있고 그 밑이 비어 있어서, 심어 놓은 가로수처럼 보였다.
# 숲의 가장자리에 어린 나무와 덤불을 무리 지어 두고, 바깥의 큰 나무에는 작은 나무를 붙여 무리로 만든다.
# 자리는 따로 둔 난수로 뽑아서 다른 것의 자리를 바꾸지 않는다. (#28, Claude가 정한 결정)
func _shrubs() -> void:
	var r := RandomNumberGenerator.new()
	r.seed = 28281
	var clump := FastNoiseLite.new()
	clump.seed = 63
	clump.frequency = 1.0 / 13.0
	var put := [] # [종류, 자리, 돌린 각도, 크기]
	var spots := []
	# 큰 나무의 둘레
	for t in stems.duplicate():
		var p: Vector2 = t[0]
		var out := not in_bounds(p.x, p.y)
		if out and t[1] != "birch" and r.randf() < 0.6:
			var a := r.randf() * TAU
			var q := p + Vector2(cos(a), sin(a)) * r.randf_range(2.2, 4.0)
			if _shrub_free(q, 1.0, p) and not in_bounds(q.x, q.y):
				var mi := MeshInstance3D.new()
				mi.mesh = tree_meshes["%s-%s" % [t[1], ["a", "b", "c"][r.randi() % 3]]]
				mi.position = Vector3(q.x, height(q.x, q.y) - _sink(q.x, q.y, float(t[2]) * 0.6), q.y)
				mi.rotation = Vector3(r.randf_range(-0.05, 0.05), r.randf() * TAU, r.randf_range(-0.05, 0.05))
				mi.scale = Vector3.ONE * float(t[2]) * r.randf_range(0.42, 0.72)
				_add("trees", mi)
				spots.append([q, 0.4])
		for k in r.randi_range(2, 4) if out else r.randi_range(0, 2):
			var a := r.randf() * TAU
			spots.append([p + Vector2(cos(a), sin(a)) * r.randf_range(1.1, 3.4), 1.0])
	# 걸을 수 있는 땅의 바깥 테두리를 따라: 노이즈가 높은 자리에만 무리로 난다
	for o in bounds:
		var a: Vector2 = o.a
		var b: Vector2 = o.b
		for k in int(ceil(a.distance_to(b) / 1.4)):
			var p := a.lerp(b, r.randf()) + Vector2(r.randf_range(-9.0, 9.0), r.randf_range(-9.0, 9.0))
			if in_bounds(p.x, p.y): continue
			if clump.get_noise_2d(p.x, p.y) < 0.12: continue
			spots.append([p, 1.0])
	# 마당 서쪽의 바위 등성이 뒤와 골: 마당에서 올려다보면 매끈한 맨땅이 바위 위로 드러나서, 무리를 더 촘촘히 심는다 (#30)
	for k in 420:
		var p := Vector2(r.randf_range(-93.0, -57.0), r.randf_range(-66.0, 14.0))
		if in_bounds(p.x, p.y) or clump.get_noise_2d(p.x, p.y) < -0.12: continue
		spots.append([p, 1.0])
	for it in spots:
		await breathe()
		if it[1] < 1.0: continue
		var p: Vector2 = it[0]
		if not _shrub_free(p, 0.75): continue
		var crowd := false
		for q in put:
			if (q[1] as Vector2).distance_to(p) < 1.1: crowd = true
		if crowd: continue
		var forest := _splat_at(p.x, p.y).a
		var u := r.randf()
		var kind: String
		if forest > 0.35: kind = "spruce-s1" if u < 0.5 else (["pine-s1", "pine-s2"][r.randi() % 2] if u < 0.7 else ["birch-s1", "birch-s2", "birch-s3"][r.randi() % 3])
		else: kind = ["pine-s1", "pine-s2"][r.randi() % 2] if u < 0.4 else (["birch-s1", "birch-s2"][r.randi() % 2] if u < 0.85 else "birch-s3")
		if not tree_meshes.has(kind): continue
		var s := r.randf_range(0.6, 1.15)
		put.append([kind, p, r.randf() * TAU, s])
		if can_be(p): (obstacles if in_bounds(p.x, p.y) else _late).append({"seg": true, "a": p, "b": p, "r": 0.32 * s})
	# 개울 서쪽의 둔덕: 비탈의 숲이 여기까지 내려오지 않아서, 매끈한 풀 비탈의 가장자리가 하늘과 숲을 자로 그은 사선으로 갈랐다(독립 평가자 둘).
	# 어린 나무를 무리로 심고, 개울로 떨어지는 가장자리에는 더 심어서 윤곽을 깬다. 따로 뽑은 난수라 다른 덤불의 자리는 그대로다 (#30)
	var r2 := RandomNumberGenerator.new()
	r2.seed = 5731
	var mound := not OS.get_cmdline_user_args().has("--mound=0") # 시험용
	# 가파른 비탈에 선 나무의 밑동 곁: 매끈한 풀 비탈에 줄기만 서면 밑동이 허공에서 끊긴 것처럼 보인다. 내려다보이는 쪽에 붙여 심는다 (#28)
	for t in stems.duplicate() if mound else []:
		var p: Vector2 = t[0]
		if in_bounds(p.x, p.y) or _slope(p.x, p.y) < 0.55: continue
		var dn := Vector2(height(p.x - 1.0, p.y) - height(p.x + 1.0, p.y), height(p.x, p.y - 1.0) - height(p.x, p.y + 1.0)).normalized()
		for k in 3:
			var q := p + dn.rotated(r2.randf_range(-1.3, 1.3)) * r2.randf_range(0.7, 1.5)
			var u := r2.randi() % 5
			if in_bounds(q.x, q.y): continue
			_sapling(put, ["pine-s1", "birch-s3", "pine-s2", "spruce-s1", "spruce-s1"][u], q, r2.randf() * TAU, r2.randf_range(0.45, 0.8))
	for k in 620 if mound else 0:
		var p := Vector2(r2.randf_range(12.0, 58.0), r2.randf_range(-77.0, -55.0))
		var u := r2.randf()
		var s := r2.randf_range(0.65, 1.45)
		var yaw := r2.randf() * TAU
		var rim := smoothstep(6.0, 1.5, absf(p.x - 50.5)) # 비탈이 개울 쪽으로 꺾이는 자리
		if in_bounds(p.x, p.y) or _slope(p.x, p.y) > 1.5: continue
		if clump.get_noise_2d(p.x, p.y) < 0.10 - 0.42 * rim: continue
		if _near_stream(p, 1.2): continue
		var crowd := false
		for q in put:
			if (q[1] as Vector2).distance_to(p) < 1.5: crowd = true
		if crowd: continue
		var kind: String = "spruce-s1" if u < 0.42 else (["pine-s1", "pine-s2"][int(u * 100.0) % 2] if u < 0.70 else ["birch-s1", "birch-s2", "birch-s3"][int(u * 100.0) % 3])
		_sapling(put, kind, p, yaw, s)
		if can_be(p): _late.append({"seg": true, "a": p, "b": p, "r": 0.32 * s})
	var tiles := {}
	for q in put:
		if not tree_meshes.has(q[0]) or (q.size() > 4 and not q[4]): continue
		var key := [q[0], floori(q[1].x / SHRUB_TILE), floori(q[1].y / SHRUB_TILE)]
		if not tiles.has(key): tiles[key] = []
		tiles[key].append(q)
	for key in tiles:
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.mesh = tree_meshes[key[0]]
		mm.instance_count = tiles[key].size()
		# 무리의 가운데를 노드의 자리로 둔다. 그래야 엔진이 그 자리에서 거리를 재어 먼 것을 뺀다
		var c := Vector3((key[1] + 0.5) * SHRUB_TILE, 0.0, (key[2] + 0.5) * SHRUB_TILE)
		for i in tiles[key].size():
			var q: Array = tiles[key][i]
			var y := height(q[1].x, q[1].y) - 0.06 - 0.14 * float(q[3]) * _slope(q[1].x, q[1].y)
			mm.set_instance_transform(i, Transform3D(Basis(Vector3.UP, q[2]).scaled(Vector3.ONE * float(q[3])), Vector3(q[1].x, y, q[1].y) - c))
		var mi := MultiMeshInstance3D.new()
		mi.multimesh = mm
		mi.position = c
		mi.visibility_range_end = SHRUB_FAR
		_add("shrubs", mi)

# 갈 수 있는 땅에서 떨어진 어린 나무는 메시(그루마다 삼각형 350개) 대신 먼 나무의 그림(2개)을 작게 줄여 심는다 (#26)
var _mini := PackedFloat32Array() # 숲의 자료와 같은 차례(x, y, z, 칸, 크기)
func _sapling(put: Array, kind: String, p: Vector2, yaw: float, s: float) -> void:
	var near := can_be(p)
	for k in 8:
		if near: break
		var q := p + Vector2.from_angle(k * TAU / 8.0) * 7.0
		near = in_bounds(q.x, q.y)
	put.append([kind, p, yaw, s, near])
	if near: return
	var v := int(yaw / TAU * 6.0) % 6
	var y := height(p.x, p.y)
	if kind == "spruce-s1": _mini.append_array(PackedFloat32Array([p.x, y - 0.1, p.y, 6 + v, 0.155 * s]))
	elif kind.begins_with("pine"): _mini.append_array(PackedFloat32Array([p.x, y - 0.1, p.y, 6 + v, 0.10 * s])) # 키 작은 노간주나무
	elif kind == "birch-s3": _mini.append_array(PackedFloat32Array([p.x, y - 0.3, p.y, 12 + v, 0.33 * s]))
	else: _mini.append_array(PackedFloat32Array([p.x, y - 1.15 * s, p.y, 12 + v, 0.27 * s])) # 줄기는 땅에 묻고 잎만 남긴다

func _near_stream(p: Vector2, gap: float) -> bool:
	for q in terrain.stream:
		if absf(q[0] - p.x) < 5.0 and Vector2(q[0], q[1]).distance_to(p) < float(q[3]) + gap: return true
	return false

# 덤불을 놓을 수 있는 자리인가: 울타리와 물건에서 떨어지고, 길과 밭과 우리가 아니고, 물가와 바위 벼랑이 아닌 곳
func _shrub_free(p: Vector2, gap: float, but := Vector2(INF, INF)) -> bool:
	if farm.grass_keep(p.x, p.y) < 0.95 or height(p.x, p.y) < 0.9: return false
	var sp := _splat_at(p.x, p.y)
	if grass_density(p.x, p.y) < 0.25 and sp.a < 0.3: return false
	if _slope(p.x, p.y) > 0.8: return false
	if Vector2(house_pos.x, house_pos.z).distance_to(p) < 13.0: return false
	for o in near_bounds(p):
		var n := _nearest(o, p)
		if (n[0] as Vector2).distance_to(p) < gap + 0.3: return false
	for o in obstacles:
		var n := _nearest(o, p)
		if (n[0] as Vector2).distance_to(but) < 0.01: continue
		if n[2] or (n[0] as Vector2).distance_to(p) < float(n[1]) + gap: return false
	for q in terrain.stream:
		if absf(q[0] - p.x) < 4.0 and Vector2(q[0], q[1]).distance_to(p) < float(q[3]) + 0.9: return false
	return true

func _splat_at(x: float, z: float) -> Color:
	var sp: Dictionary = terrain.splat
	var w := int(sp.px[0])
	var h := int(sp.px[1])
	var i := int((x - sp.x0) / sp.w * w)
	var j := int((z - sp.z0) / sp.h * h)
	if i < 0 or j < 0 or i >= w or j >= h: return Color(0, 0, 0, 0)
	var o := int(sp.off) + (j * w + i) * 4
	return Color(_tb[o] / 255.0, _tb[o + 1] / 255.0, _tb[o + 2] / 255.0, _tb[o + 3] / 255.0)

# 숲의 무리: bake.py는 종과 크기를 나무마다 따로 뽑아서, 밝은 자작나무와 소나무가 어두운 가문비나무 사이에 고르게 섞인다.
# 멀리서는 그것이 고른 간격의 밝은 점으로 보인다. 실제의 숲은 같은 종이 무리를 짓고, 큰 나무와 작은 나무도 무리를 이룬다.
# 그래서 나무의 자리는 그대로 두고, 느리게 바뀌는 노이즈로 종과 크기를 다시 정한다. 돌려주는 값은 (칸의 번호, 크기의 배율
# 절반)이고, 배율이 0이면 심지 않는다. (#28, Claude가 정한 결정)
func _forest_stands(data: PackedFloat32Array, n: int) -> PackedVector2Array:
	var out := PackedVector2Array()
	out.resize(n)
	var fa := FastNoiseLite.new()
	fa.seed = 41
	fa.frequency = 1.0 / 95.0
	fa.fractal_octaves = 3
	var fb := FastNoiseLite.new()
	fb.seed = 87
	fb.frequency = 1.0 / 42.0
	fb.fractal_octaves = 2
	var sr := RandomNumberGenerator.new()
	sr.seed = 5150
	var fall: Array = terrain.get("waterfall", [])
	var fall_x := 0.0
	var fall_y := 0.0
	var fall_z0 := 0.0
	var fall_z1 := 0.0
	if fall.size() > 1:
		fall_x = fall[-1][0]
		fall_y = fall[0][1]
		fall_z0 = minf(fall[0][2], fall[-1][2])
		fall_z1 = maxf(fall[0][2], fall[-1][2])
	for t in n:
		var x := data[t * 5]
		var y := data[t * 5 + 1]
		var z := data[t * 5 + 2]
		# 폭포를 칠한 자리(terrain.gdshader의 wf)와 같은 띠에는 나무가 서지 못한다: 물길 앞의 나무가 폭포를 조각내 보였다
		if fall_y > 0.0 and z > fall_z0 - 30.0 and z < fall_z1 + 30.0 and y < fall_y:
			if absf(x - fall_x) < lerpf(24.0, 11.0, sqrt(clampf(y / fall_y, 0.0, 1.0))): continue
		# 농장에서 가까운 숲은 나무가 한 그루씩 보이므로, 종과 크기를 섞인 채로 둔다. 무리로 묶으면 같은 가문비나무의 벽이 된다
		if Vector2(x, z).length() < sr.randf_range(210.0, 330.0):
			out[t] = Vector2(data[t * 5 + 3], 0.5)
			continue
		var v := int(data[t * 5 + 3]) % 6
		var a := fa.get_noise_2d(x, z + y * 0.6) + sr.randf_range(-0.07, 0.07)
		var b := fb.get_noise_2d(x, z + y * 0.6)
		# 자작나무는 낮은 곳의 무리에만, 소나무는 높고 마른 곳의 무리에 둔다
		var sp := 1
		if a > 0.24 + clampf((y - 20.0) / 160.0, 0.0, 1.0) * 0.5: sp = 2
		elif a < -0.10 - clampf((300.0 - y) / 300.0, 0.0, 1.0) * 0.12: sp = 0
		# 크기의 배율(0.5가 1배): 무리의 가운데는 크고, 무리 사이에는 어린 나무가 많다
		var k := clampf(1.0 + b * 0.9, 0.45, 1.4) * sr.randf_range(0.82, 1.12)
		if sr.randf() < 0.16: k *= 0.55
		out[t] = Vector2(sp * 6 + v, clampf(k * 0.5, 0.0, 1.0))
	return out

# 집 쪽 벽의 숲이 끊긴 자리는 가까이(100~400 m)에서 비껴 보이는 매끈한 바위 면이라, 어떤 무늬를 입혀도 붓 자국으로 눌려 보인다.
# 실제의 피요르드 벽에서는 바위의 턱과 틈마다 키 작은 자작나무와 덤불이 붙어 자란다. 숲이 빈 비탈에 2~5 m의 자작나무를 무리
# 지어 심어 면을 끊는다. 돌려주는 값은 숲의 자료와 같은 차례(x, y, z, 칸, 크기)다. (#30, Claude가 정한 결정)
var woods_on := not OS.get_cmdline_user_args().has("--woods=0") # 시험용: --woods=0이면 눕혀져 보이는 비탈에 나무를 심지 않는다
var WALL_SHRUBS := 45000 # 심어 보는 수
func _wall_shrubs(data: PackedFloat32Array, n: int) -> PackedFloat32Array:
	var out := PackedFloat32Array()
	var r := RandomNumberGenerator.new()
	r.seed = 3077
	var f1 := FastNoiseLite.new()
	f1.seed = 19
	f1.frequency = 1.0 / 60.0
	f1.fractal_octaves = 3
	var occ := {}
	for t in n:
		if data[t * 5 + 2] < -60.0: occ[Vector2i(floori(data[t * 5] / 9.0), floori(data[t * 5 + 2] / 9.0))] = true
	for k in WALL_SHRUBS:
		var x := r.randf_range(-260.0, 520.0)
		var z := r.randf_range(-480.0, -72.0)
		var u := r.randf()
		var s := r.randf_range(0.20, 0.42)
		var big := r.randf()
		var v := r.randi() % 6
		if occ.has(Vector2i(floori(x / 9.0), floori(z / 9.0))): continue
		# 무리는 비탈을 따라 위아래로 길다 (물이 흐르는 틈을 따라 자란다)
		var m := f1.get_noise_2d(x * 1.6, z * 0.55)
		if u > 0.16 + 1.1 * m: continue
		var sl := _slope(x, z)
		if sl < 0.45 or sl > 2.4: continue
		if big < 0.12: s *= 1.5
		out.append_array(PackedFloat32Array([x, height(x, z) - 0.3, z, 12 + v, s]))
	return out

# 농장에서 거의 눕혀져 보이는 비탈(시선과 이루는 각이 25도 아래)에는 어떤 무늬를 칠해도 한쪽으로 눌려 붓 자국이 된다. 칠은 겉면에
# 붙어 있지만 나무는 서 있어서 눌리지 않는다. 그런 비탈을 골라 자작나무와 가문비나무의 숲을 심고, 숲 사이로만 바위를 남긴다.
# 돌려주는 값은 숲의 자료와 같은 차례(x, y, z, 칸, 크기)다. (#30, Claude가 정한 결정)
const GRAZE_FROM := [Vector3(8, 3, 30), Vector3(-10, 4, -5), Vector3(-45, 3, 24), Vector3(60, 3, 2), Vector3(110, 3, 4)] # 주인공이 서는 자리
var SLOPE_WOODS := 34000 # 심어 보는 수
func _slope_woods(data: PackedFloat32Array, n: int) -> PackedFloat32Array:
	var out := _mini.duplicate()
	var r := RandomNumberGenerator.new()
	r.seed = 9021
	var f1 := FastNoiseLite.new()
	f1.seed = 63
	f1.frequency = 1.0 / 46.0
	f1.fractal_octaves = 3
	var rb := RandomNumberGenerator.new()
	rb.seed = 9022
	var bush := not OS.get_cmdline_user_args().has("--mound=0") # 시험용
	var occ := {}
	for t in n:
		if data[t * 5 + 2] < -55.0: occ[Vector2i(floori(data[t * 5] / 5.0), floori(data[t * 5 + 2] / 5.0))] = true
	for k in SLOPE_WOODS:
		var x := r.randf_range(-170.0, 380.0)
		var z := r.randf_range(-330.0, -61.0)
		var u := r.randf()
		var s := r.randf_range(0.42, 0.78)
		var pick := r.randf()
		var v := r.randi() % 6
		var key := Vector2i(floori(x / 5.0), floori(z / 5.0))
		if occ.has(key): continue
		if z > -72.0 and (x < 45.0 or _in_loop(terrain.walk, x, z + 5.0) or _in_loop(terrain.walk, x, z)): continue # 밭과 방목지에서는 5 m 떨어진다
		var y := height(x, z)
		if y > 150.0: continue
		var e := 4.0
		var nn := Vector3(height(x - e, z) - height(x + e, z), 2.0 * e, height(x, z - e) - height(x, z + e)).normalized()
		var sl := sqrt(1.0 - nn.y * nn.y) / nn.y
		if sl < lerpf(0.22, 0.32, smoothstep(12.0, 30.0, y)) or sl > 1.75: continue
		var graze := 0.0
		for g: Vector3 in GRAZE_FROM:
			var c: float = (g - Vector3(x, y, z)).normalized().dot(nn)
			if c > 0.0: graze = maxf(graze, smoothstep(0.48, 0.34, c))
		if graze <= 0.0: continue
		# 숲의 빈자리는 비탈을 따라 위아래로 길다 (눈과 돌이 미끄러지는 길)
		var m := f1.get_noise_2d(x * 1.7, z * 0.6)
		var low := 1.0 - smoothstep(28.0, 60.0, y) # 비탈의 밑자락은 흙이 깊어 숲이 빽빽하다
		if u > graze * smoothstep(-0.38 - 0.4 * low, -0.10 - 0.3 * low, m) * (1.0 - smoothstep(110.0, 150.0, y)): continue
		occ[key] = true
		var sp := 2 if pick < 0.58 - m * 0.5 else (1 if pick < 0.94 else 0)
		if sp == 2: s *= 0.85
		if fmod(pick * 97.0, 1.0) < 0.28: s *= 0.55 # 어린 나무와 덤불
		out.append_array(PackedFloat32Array([x, y - 0.4, z, sp * 6 + v, s]))
		# 줄기가 드러난 나무의 밑동 곁에는 키 작은 덤불을 붙인다. 매끈한 비탈에 줄기만 서면 밑동이 허공에서 끊긴 것처럼 보였다(독립 평가자 둘).
		# 나무의 그림을 작게 줄여서 줄기를 땅에 묻는다. 난수를 따로 뽑아서 나무의 자리는 그대로다 (#28)
		if bush and sp != 1 and y < 90.0: _undergrow(out, rb, x, z)
	# 처음부터 있던 숲의 나무도 농장에서 가까운 비탈에서는 밑동이 보인다
	for t in n if bush else 0:
		var fx := data[t * 5]
		var fz := data[t * 5 + 2]
		if fx < -100.0 or fx > 200.0 or fz < -130.0 or fz > -50.0 or int(data[t * 5 + 3]) / 6 == 1: continue
		if _slope(fx, fz) > 0.45: _undergrow(out, rb, fx, fz)
	if not OS.get_cmdline_user_args().has("--ledge=0"): _ledge_woods(out, occ)
	return out

# 농장에서 마주 보이는 가까운 벼랑(밭의 뒤, 방목지의 위)의 틈과 턱에 뿌리내린 작은 나무와 덤불. 벼랑은 칠만 있고 서 있는 것이 없어서
# 흙벽처럼 보였다. 밑자락에는 덤불이 이어지고, 위로는 무리 지어 드문드문 난다 (#30, Claude가 정한 결정)
func _ledge_woods(out: PackedFloat32Array, occ: Dictionary) -> void:
	var r := RandomNumberGenerator.new()
	r.seed = 9023
	var f := FastNoiseLite.new()
	f.seed = 64
	f.frequency = 1.0 / 9.0
	f.fractal_octaves = 2
	var n0 := out.size()
	for k in 16000:
		var x := r.randf_range(-60.0, 200.0)
		var z := r.randf_range(-130.0, -61.0)
		var u := r.randf()
		var s := r.randf_range(0.16, 0.42)
		var pick := r.randf()
		var v := r.randi() % 6
		var key := Vector2i(floori(x / 5.0), floori(z / 5.0))
		if occ.has(key) and u > 0.35: continue
		if z > -72.0 and (_in_loop(terrain.walk, x, z + 3.0) or _in_loop(terrain.walk, x, z)): continue
		var y := height(x, z)
		if y > 62.0: continue
		var sl := _slope(x, z)
		if sl < 0.80 or sl > 2.2: continue
		var base := 1.0 if _slope(x, z + 5.0) < 0.6 else 0.0 # 벼랑이 시작되는 밑자락
		var m := f.get_noise_2d(x + y * 0.5, y * 1.6) # 턱은 옆으로 길다
		if u > maxf(smoothstep(-0.10, 0.22, m) * 0.75, base * 0.9): continue
		var sp := 2 if pick < 0.52 else (0 if pick < 0.86 else 1)
		if base > 0.5 and pick < 0.8:
			sp = 2
			s *= 0.7
		out.append_array(PackedFloat32Array([x, y - (3.6 * s if sp == 2 and s < 0.24 else 0.35), z, sp * 6 + v, s]))
	if OS.get_cmdline_user_args().has("--rays"): print("벼랑의 나무 ", (out.size() - n0) / 5)

func _undergrow(out: PackedFloat32Array, rb: RandomNumberGenerator, x: float, z: float) -> void:
	var dn := Vector2(height(x - 1.0, z) - height(x + 1.0, z), height(x, z - 1.0) - height(x, z + 1.0)).normalized() # 비탈의 아래쪽
	for b in 1 + rb.randi() % 2:
		var bp := Vector2(x, z) + dn.rotated(rb.randf_range(-1.2, 1.2)) * rb.randf_range(0.3, 1.3)
		var bs := rb.randf_range(0.15, 0.27)
		var leaf := rb.randf() < 0.72
		out.append_array(PackedFloat32Array([bp.x, height(bp.x, bp.y) - (4.2 * bs if leaf else 0.25), bp.y, (12 if leaf else 6) + rb.randi() % 6, bs]))

func _forest() -> void:
	if not terrain.has("forest") or not FileAccess.file_exists("res://data/impostor.json"): return
	var im: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://data/impostor.json"))
	var mat := ShaderMaterial.new()
	mat.shader = load("res://shaders/impostor.gdshader")
	mat.set_shader_parameter("color_tex", load("res://assets/vegetation/impostor-color.png"))
	mat.set_shader_parameter("normal_tex", load("res://assets/vegetation/impostor-normal.png"))
	if im.has("birch_winter"):
		var bu: Array = im.birch_winter.uv
		mat.set_shader_parameter("bare_tex", load("res://assets/vegetation/impostor-birch-winter.png"))
		mat.set_shader_parameter("bare_rect", Vector4(bu[0], bu[1], bu[2], bu[3]))
	mat.set_shader_parameter("cloud_shadow_k", mood_values(mood).cloud_shadow)
	forest_mat = mat
	# 칸의 번호: 종 × 6 + 변형(a~f). 아틀라스의 칸을 이름으로 찾는다.
	var uvs := PackedVector4Array()
	var geos := PackedVector4Array()
	uvs.resize(24)
	geos.resize(24)
	for c in im.cells:
		var k: int = TREE_SPECIES.find(String(c.species)) * 6 + "abcdef".find(String(c.variant))
		if k < 0 or k >= 24: continue
		uvs[k] = Vector4(c.uv[0], c.uv[1], c.uv[2], c.uv[3])
		geos[k] = Vector4(c.size_m[0], c.size_m[1], c.pivot[0], c.pivot[1])
	mat.set_shader_parameter("cell_uv", uvs)
	mat.set_shader_parameter("cell_geo", geos)
	# 판: 너비 1, 높이 1인 네모. UV는 칸 안의 자리(위가 0)다.
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var corners := [Vector2(0, 1), Vector2(1, 1), Vector2(1, 0), Vector2(0, 0)]
	for q in [0, 1, 2, 0, 2, 3]:
		st.set_normal(Vector3(0, 0, 1))
		st.set_uv(corners[q])
		st.add_vertex(Vector3(corners[q].x, 1.0 - corners[q].y, 0))
	var quad := st.commit()
	var f: Dictionary = terrain.forest
	var n := int(f.n)
	var data := _bytes(int(f.off), n * 5 * 4).to_float32_array()
	var stand: PackedVector2Array
	var shade := PackedFloat32Array()
	if planted.has("rng"): # 미리 셈한 숲 (PLANTED)
		data = planted.forest[0]
		stand = planted.forest[1]
		shade = planted.forest[2]
		n = planted.forest[3]
		rng.state = planted.forest[4]
	else:
		stand = _forest_stands(data, n)
		await breathe()
		# 심지 않는 나무의 몫까지 난수를 뽑아 둔다. 난수의 차례를 뒤의 풀과 돌이 함께 쓰므로, 뽑는 수가 바뀌면 풀밭의 자리가 모두
		# 바뀐다. 그러면 나무만 고친 판에서 풀 덩어리 하나가 화면의 끝에 걸려 삼각형이 5만 개 늘어난 것으로 재진다.
		for t in n: shade.append(rng.randf())
		# 집 쪽 벽의 맨바위에 붙어 자라는 키 작은 자작나무 (#30)
		var extra := _wall_shrubs(data, n)
		await breathe()
		data.append_array(extra)
		for t in extra.size() / 5:
			stand.append(Vector2(extra[t * 5 + 3], 0.5))
			shade.append(2.0 + fmod(t * 0.6180339, 1.0)) # 1.5보다 크면 셰이더가 덤불로 그린다
		n += extra.size() / 5
		var woods := _slope_woods(data, n) if woods_on else PackedFloat32Array()
		data.append_array(woods)
		for t in woods.size() / 5:
			stand.append(Vector2(woods[t * 5 + 3], 0.5))
			shade.append(fmod(t * 0.7548777, 1.0))
		n += woods.size() / 5
		await breathe()
		if woods_on: _unlike(data, stand, geos, n)
		if planting: planted["forest"] = [data, stand, shade, n, rng.state]
	var tiles := {}
	for t in n:
		if stand[t].y <= 0.0: continue
		var x := data[t * 5]
		var z := data[t * 5 + 2]
		var key := Vector2i(floori(x / FOREST_TILE), floori(z / FOREST_TILE))
		if not tiles.has(key): tiles[key] = []
		tiles[key].append(t)
	for key in tiles:
		await breathe()
		var ids: Array = tiles[key]
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.use_custom_data = true
		mm.mesh = quad
		mm.instance_count = ids.size()
		for i in ids.size():
			var t: int = ids[i]
			var s := data[t * 5 + 4]
			# 어린 가문비나무와 노간주나무는 다 자란 나무를 줄인 그림이라 가는 뿔처럼 보였다. 키는 두고 폭만 넓힌다
			var wide := 1.75 if s < 0.2 and stand[t].x >= 6.0 and stand[t].x < 12.0 else 1.0
			var b := Basis().scaled(Vector3(s * wide, s, s))
			mm.set_instance_transform(i, Transform3D(b, Vector3(data[t * 5], data[t * 5 + 1], data[t * 5 + 2])))
			mm.set_instance_custom_data(i, Color(data[t * 5 + 3] / 255.0, shade[t], stand[t].x / 255.0, stand[t].y))
		var mi := MultiMeshInstance3D.new()
		mi.multimesh = mm
		mi.material_override = mat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		# 판은 카메라를 향해 돌므로, 엔진이 칸의 크기를 알 수 있게 넉넉한 상자를 준다
		mi.custom_aabb = AABB(Vector3(key.x * FOREST_TILE - 20, -50, key.y * FOREST_TILE - 20), Vector3(FOREST_TILE + 40, 1300, FOREST_TILE + 40))
		mi.layers = 1 | FAR_LAYER | REFLECT_LAYER
		_add("forest", mi)

# 이웃한(18 m 안) 같은 종의 나무가 같은 그림을 쓰지 않게, 둘레에서 가장 덜 쓴 그림으로 바꾼다. 종마다 그림이 여섯 장뿐이라
# 밭 가에 늘어선 자작나무 셋 가운데 둘이 똑같았다. 그림마다 키가 달라서, 나무의 키는 그대로 두도록 크기를 고친다 (#28)
func _unlike(data: PackedFloat32Array, stand: PackedVector2Array, geos: PackedVector4Array, n: int) -> void:
	const R := 18.0
	var grid := {}
	for t in n:
		if stand[t].y <= 0.0: continue
		var x := data[t * 5]
		var z := data[t * 5 + 2]
		var kx := floori(x / R)
		var kz := floori(z / R)
		var c := int(stand[t].x + 0.5)
		var sp := c / 6
		var used := [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
		for dx in 3:
			for dz in 3:
				for o in grid.get(Vector2i(kx + dx - 1, kz + dz - 1), []):
					if o[2] / 6 != sp: continue
					var d2: float = (o[0] - x) * (o[0] - x) + (o[1] - z) * (o[1] - z)
					if d2 < R * R: used[o[2] % 6] += 1.0 / (d2 + 4.0) # 가까울수록 무겁게 친다
		var best := c % 6
		for v in 6:
			if used[v] < used[best] and geos[sp * 6 + v].y > 0.0: best = v
		var b := sp * 6 + best
		if b != c: stand[t] = Vector2(b, stand[t].y * geos[c].y / geos[b].y)
		var key := Vector2i(kx, kz)
		if not grid.has(key): grid[key] = []
		grid[key].append([x, z, b])

# ---------------------------------------------------------------- 풀

# 풀 다발의 메시: 가는 잎 여덟 장이 뿌리에서 조금씩 벌어져 휘어 오른다. UV.y는 잎의 높이(0~1)다.
# 풀은 짧게 둔다(8~24 cm). 사람이 걷고 뛰는 것을 보려면 발이 보여야 하기 때문이다. (Claude가 정한 결정)
func _clump_mesh(n_tall := 6, n_short := 12) -> ArrayMesh:
	var cr := RandomNumberGenerator.new()
	cr.seed = 77
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	# 휘는 긴 잎 여섯 장과 곧은 짧은 잎 열두 장. 삼각형은 다발마다 30개로, 굵은 잎 열 장이던 때와 같다. (#31)
	# UV.x는 잎의 왼쪽(0)과 오른쪽(1), UV.y는 다발에서의 높이다. 셰이더가 멀리 있는 잎을 화소보다 가늘지 않게 넓힌다.
	for b in n_tall + n_short:
		var tall := b < n_tall
		var segs := 2 if tall else 1
		var ang := cr.randf() * TAU
		var dir := Vector3(cos(ang), 0, sin(ang))
		var side := Vector3(-dir.z, 0, dir.x)
		var rad := sqrt(cr.randf()) * (0.13 if tall else 0.24)
		var ra := cr.randf() * TAU
		var base := Vector3(cos(ra) * rad, 0, sin(ra) * rad)
		var h := cr.randf_range(0.13, 0.25) if tall else cr.randf_range(0.05, 0.12)
		var lean := h * (cr.randf_range(0.3, 0.8) if tall else cr.randf_range(0.2, 0.9))
		var wb := cr.randf_range(0.0045, 0.0075) if tall else cr.randf_range(0.005, 0.008)
		var col := []
		for i in segs + 1:
			var t := float(i) / segs
			var c := base + dir * lean * t * t + Vector3(0, h * t, 0)
			var hw := wb * (1.0 - t * 0.35) if i < segs else 0.0
			col.append([c - side * hw, c + side * hw, h * t / 0.25])
		for i in segs:
			var a0: Array = col[i]
			var a1: Array = col[i + 1]
			var quad := [[a0[0], 0.0, a0[2]], [a0[1], 1.0, a0[2]], [a1[1], 1.0, a1[2]], [a1[0], 0.0, a1[2]]]
			if i == segs - 1:
				quad[2][1] = 0.5
			var tris := [[0, 1, 2], [0, 2, 3]] if i < segs - 1 else [[0, 1, 2]]
			for tri in tris:
				for q in tri:
					st.set_normal(-dir)
					st.set_uv(Vector2(quad[q][1], quad[q][2]))
					st.add_vertex(quad[q][0])
	st.index() # 같은 점을 한 번만 셈한다: 다발마다 꼭짓점이 90개에서 66개가 된다. 그림은 그대로다 (#26)
	return st.commit()

var grass_clump := FastNoiseLite.new()
var under_rng := RandomNumberGenerator.new()
var grass_base := []       # 덩어리마다 밑풀을 뺀 다발의 수
var GRASS_UNDER := 0.55    # 밑풀을 다발의 몇 배까지 더 심는지

func _grass() -> void:
	grass_clump.seed = 31
	under_rng.seed = 3131
	grass_clump.frequency = 0.26
	var mat := ShaderMaterial.new()
	mat.shader = load("res://shaders/grass.gdshader")
	grass_mat = mat
	mat.set_shader_parameter("patch_noise", noise_a)
	var mesh := _clump_mesh()
	if planted.has("rng"):
		for q in planted.grass:
			_grass_chunk(mesh, q)
			await breathe()
		rng.state = planted.rng
		return
	# 풀은 땅의 풀 밀도(bake.py가 굽는다: 자갈, 바위, 흙, 물 밑에는 나지 않고 숲의 바닥에서는 성기다)를 따라
	# 8 m 덩어리로 심는다. 집 둘레에서는 처마 밑과 문 앞의 길이 성기다.
	var chunk := 8.0
	var g: Dictionary = terrain.grass
	var gx0: float = g.x0
	var gz0: float = g.z0
	var nx := int(ceil(g.nx * g.step / chunk))
	var nz := int(ceil(g.nz * g.step / chunk))
	var hp := Vector2(house_pos.x, house_pos.z)
	var edge := farm.edge_tufts(chunk, gx0, gz0)
	_foot_tufts(edge, chunk, gx0, gz0)
	var farm_rng := RandomNumberGenerator.new() # 길과 밭의 풀을 뺄 때 쓴다. 다른 것의 자리를 정하는 난수의 순서를 바꾸지 않는다
	# 밭 때문에 동쪽으로 넓힌 칸(18번째 줄부터)은 난수를 쓰고 나서 되돌린다. 그 뒤에 놓는 것의 자리가 바뀌지 않는다 (#19)
	var old_state := rng.state
	for cx in nx:
		if cx == 18: old_state = rng.state
		for cz in nz:
			var x0 := gx0 + cx * chunk
			var z0 := gz0 + cz * chunk
			farm_rng.seed = 1000 + cx * 100 + cz
			under_rng.seed = 3131 + cx * 100 + cz
			var pts := []
			var tries := int(chunk * chunk * 18.0)
			for k in tries:
				var x := x0 + rng.randf() * chunk
				var z := z0 + rng.randf() * chunk
				if rng.randf() >= grass_density(x, z): continue
				if hp.distance_to(Vector2(x, z)) < 22.0 and rng.randf() > yard_grass(x, z): continue
				pts.append(Vector3(x, height(x, z), z))
			if pts.is_empty(): continue
			# 화질을 낮출 때 앞쪽 일부만 그려도 고르게 성기도록 섞는다. 전역 난수(시드를 정하지 않는다)로 섞으면 실행할 때마다
			# 낮은 화질에서 보이는 풀이 달라져서, 덩어리의 난수로 섞는다 (#27)
			for i in range(pts.size() - 1, 0, -1):
				var j := rng.randi() % (i + 1)
				var t = pts[i]
				pts[i] = pts[j]
				pts[j] = t
			# 풀이 성긴 곳(자갈밭과 숲의 바닥의 가장자리)에서는 풀이 한 포기씩 흩어지지 않고 무리 지어 난다: 3~4 m 얼룩의
			# 노이즈가 밀도보다 높은 자리의 포기를 뺀다. 난수는 빼기 전과 같은 순서로 써서 다른 것의 자리를 바꾸지 않는다.
			# (처음에는 자갈 해변의 위쪽에 풀이 한 포기씩 고르게 흩어져서, 자갈 사이로 풀이 솟은 것처럼 보였다.) (#31, Claude가 정한 결정)
			var keep := []
			for i in pts.size():
				var s := rng.randf_range(0.7, 1.25)
				# 자리마다 풀의 키가 다르다: 뜯어 먹힌 짧은 풀밭 사이에 키 큰 무더기가 난다. 노이즈만 써서 난수의 순서는 그대로다 (#31)
				var tall := smoothstep(0.42, 0.78, grass_clump.get_noise_2d(pts[i].x * 0.55 + 71.0, pts[i].z * 0.55 - 33.0) * 0.5 + 0.5)
				var b := Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3(s, s * rng.randf_range(0.8, 1.2) * lerpf(0.78, 1.45, tall), s))
				var cd := rng.randf()
				var dn := grass_density(pts[i].x, pts[i].z)
				if dn < 0.9 and grass_clump.get_noise_2d(pts[i].x, pts[i].z) * 0.5 + 0.5 > dn * 1.4 - 0.05: continue
				if farm_rng.randf() > maxf(farm.grass_keep(pts[i].x, pts[i].z), farm.path_grass(pts[i].x, pts[i].z)): continue
				b.y *= farm.grass_height(pts[i].x, pts[i].z)
				keep.append([Transform3D(b, pts[i]), cd])
			for it in edge.get(Vector2i(cx, cz), []): keep.append(it)
			if keep.is_empty(): continue
			# 밑풀: 카메라 가까이에서는 다발 사이로 땅의 그림이 비쳐 보여서, 키 작은 다발을 더 심는다. 덩어리의 뒤쪽에 두어
			# 가까운 덩어리에서만 그린다(update_grass). 난수를 따로 써서 다른 것의 자리를 바꾸지 않는다 (#31, Claude가 정한 결정)
			var nbase := keep.size()
			for i in int(nbase * GRASS_UNDER):
				var q: Vector3 = keep[under_rng.randi() % nbase][0].origin
				var ux := clampf(q.x + under_rng.randf_range(-0.5, 0.5), x0, x0 + chunk)
				var uz := clampf(q.z + under_rng.randf_range(-0.5, 0.5), z0, z0 + chunk)
				if under_rng.randf() >= grass_density(ux, uz): continue
				if hp.distance_to(Vector2(ux, uz)) < 22.0 and under_rng.randf() > yard_grass(ux, uz): continue
				if under_rng.randf() > farm.grass_keep(ux, uz): continue
				var us := under_rng.randf_range(0.9, 1.3)
				var ub := Basis(Vector3.UP, under_rng.randf() * TAU).scaled(Vector3(us, us * under_rng.randf_range(0.4, 0.75), us))
				keep.append([Transform3D(ub, Vector3(ux, height(ux, uz), uz)), under_rng.randf()])
			# 평평한 덩어리에서는 기울기를 재지 않는다. 풀을 심는 시간이 늘어나지 않게 한다
			var steep := false
			for a in 9: steep = steep or _slope(x0 + chunk * 0.5 * (a % 3), z0 + chunk * 0.5 * (a / 3)) > 0.12
			var buf := PackedFloat32Array()
			buf.resize(keep.size() * 16)
			for i in keep.size(): _stick_in(buf, i, lay(keep[i][0]) if steep else keep[i][0], keep[i][1])
			_grass_chunk(mesh, [nbase, Vector2(x0 + chunk / 2.0, z0 + chunk / 2.0), buf])
			await breathe()
	if nx > 18: rng.state = old_state
	if planting: planted["rng"] = rng.state

# 풀 덩어리 하나를 붙인다. q는 [밑풀을 뺀 수, 가운데, MultiMesh의 숫자들]
func _grass_chunk(mesh: Mesh, q: Array) -> void:
	var mi := _tufts(mesh, q[2], grass_mat)
	add_child(mi)
	grass_base.append(q[0])
	grass_chunks.append(mi)
	grass_counts.append(mi.multimesh.instance_count)
	grass_centers.append(q[1])
	if planting: planted.grass.append(q)

# 풀을 심는 셈은 켜는 시간의 3분의 2를 차지했다. 폰용 판을 만들 때 미리 셈해서 data/planted.bin에 넣고(--test=plant), 켤 때는 읽기만
# 한다. 판 번호가 맞지 않으면(이 저장소에서 바로 켤 때) 전처럼 그 자리에서 셈한다. 자리와 난수의 차례는 둘이 같다 (#100, Claude가 정한 결정)
# 만든 농장을 견줄 숫자들. 난수의 상태가 같으면 그 앞의 자리도 모두 같다 (--test=boot)
var made := {}
func _sum() -> Dictionary:
	var h := 0
	for i in grass_chunks.size(): h = hash([h, grass_base[i], grass_counts[i], grass_centers[i]])
	for t in tall_tiles: h = hash([h, t[1], t[2], t[3]])
	return {"rng": rng.state, "obstacles": obstacles.size(), "feet": feet_hash, "outcrops": outcrop_count, "meadow": perf_groups.get("flowers", []).size(), "stems": stems.size(), "grass": grass_chunks.size(), "tall": tall_tiles.size(), "sum": h, "children": get_child_count()}

# 켤 때 쓰는 그림과 모델을 여러 일꾼이 한꺼번에 미리 읽는다. 하나씩 읽으면 그때마다 로딩 아이콘이 멈춘다. 목록은 --test=plant가 적는다
var _held := [] # 다 만들 때까지 쥐고 있는다
func _fetch() -> void:
	if slice <= 0: return
	var l: Array = planted.get("loads", []).filter(func(f): return ResourceLoader.exists(f))
	for f in l: ResourceLoader.load_threaded_request(f)
	for f in l:
		while ResourceLoader.load_threaded_get_status(f) == ResourceLoader.THREAD_LOAD_IN_PROGRESS:
			await get_tree().process_frame
			_drawn = Time.get_ticks_msec()
		_held.append(ResourceLoader.load_threaded_get(f))
		await breathe()

const PLANTED := "res://data/planted.bin"
var planted := {}
var planting := false # 셈한 것을 planted에 모은다 (--test=plant)
var planted_from := PLANTED # 시험이 다른 파일을 읽힌다

func _read_planted() -> void:
	if planting:
		planted = {"key": ProjectSettings.get_setting("application/config/version"), "grass": [], "tall": []}
		return
	planted = {}
	if not FileAccess.file_exists(planted_from): return
	var f := FileAccess.open_compressed(planted_from, FileAccess.READ, FileAccess.COMPRESSION_ZSTD)
	var d = f.get_var() if f != null else null
	if d is Dictionary and d.get("key", "") == ProjectSettings.get_setting("application/config/version"): planted = d

func save_planted(path: String) -> bool:
	var f := FileAccess.open_compressed(path, FileAccess.WRITE, FileAccess.COMPRESSION_ZSTD)
	return f != null and f.store_var(planted)

# MultiMesh의 숫자: 하나에 16개(자리와 방향 12, 색으로 쓰는 난수 4)
func _stick_in(buf: PackedFloat32Array, i: int, t: Transform3D, c: float) -> void:
	var o := i * 16
	for r in 3:
		buf[o + r * 4] = t.basis.x[r]
		buf[o + r * 4 + 1] = t.basis.y[r]
		buf[o + r * 4 + 2] = t.basis.z[r]
		buf[o + r * 4 + 3] = t.origin[r]
	buf[o + 12] = c

func _tufts(mesh: Mesh, buf: PackedFloat32Array, m: Material) -> MultiMeshInstance3D:
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_custom_data = true
	mm.mesh = mesh
	mm.instance_count = buf.size() / 16
	mm.buffer = buf
	var mi := MultiMeshInstance3D.new()
	mi.multimesh = mm
	mi.material_override = m
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	return mi

# 다발을 땅의 기울기에 맞춰 눕힌다: 수평으로 심으면 비탈 아래쪽 잎의 밑동이 허공에 떠서, 어두운 밑동이 매달린 뭉치로 보였다.
# 줄기는 그대로 곧게 서고 밑면만 기운다. 평평한 땅의 다발은 바뀌지 않는다 (#31, Claude가 정한 결정)
var lay_on := not OS.get_cmdline_user_args().has("--lay=0") # 시험용
func lay(t: Transform3D, k := 1.0) -> Transform3D:
	if not lay_on: return t
	var o := t.origin
	var y := height(o.x, o.z)
	# 앞뒤의 기울기 가운데 완만한 쪽을 쓴다. 벼랑 끝의 턱에 선 풀은 한쪽만 가파르므로 눕히지 않는다. 가파른 쪽을 쓰면 잎이 절벽을
	# 따라 별 모양과 검은 줄로 늘어났다 (독립 평가자 둘이 짚었다)
	var gx := _mild(height(o.x + 0.5, o.z) - y, y - height(o.x - 0.5, o.z)) * 2.0 * k
	var gz := _mild(height(o.x, o.z + 0.5) - y, y - height(o.x, o.z - 0.5)) * 2.0 * k
	var m := sqrt(gx * gx + gz * gz)
	if m < 0.1: return t
	var f := 1.0 - smoothstep(1.0, 1.6, m)
	gx *= f
	gz *= f
	var b := t.basis
	b.x.y += gx * b.x.x + gz * b.x.z
	b.z.y += gx * b.z.x + gz * b.z.z
	return Transform3D(b, o)

func _mild(a: float, b: float) -> float:
	if a * b <= 0.0: return 0.0
	return a if absf(a) < absf(b) else b

# 숲 비탈의 고사리 (undergrowth.gdshader): 비탈을 덮은 이끼와 덤불은 칠이라서 윤곽이 없다. 잎 일곱에서 아홉 장(삼각형 14~18개)의
# 고사리를 무리 지어 심어서 윤곽을 세운다. (히스의 둔덕도 메시로 만들어 보았지만, 멀리서 접시처럼 떠 보여서 칠에 맡겼다.) (#28, Claude가 정한 결정)
const UNDER_TILE := 16.0
const UNDER_FAR := 85.0 # 125 m면 선착장에서 볼 때 삼각형이 5.6% 늘었다. 그 거리의 고사리는 화면에서 몇 화소다

func _fern_mesh(seed: int, fronds: int) -> ArrayMesh:
	var r := RandomNumberGenerator.new()
	r.seed = seed
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var add := func(p: Array, n: Vector3, h: Array):
		for i in 3:
			st.set_normal(n)
			st.set_uv(Vector2(0.5, h[i]))
			st.add_vertex(p[i])
	for k in fronds: # 휘어 늘어진 잎. 끝으로 갈수록 가늘다
		var a := TAU * (k + r.randf_range(-0.3, 0.3)) / fronds
		var d := Vector3(cos(a), 0, sin(a))
		var side := Vector3(-d.z, 0, d.x) * r.randf_range(0.075, 0.11)
		var top := r.randf_range(0.34, 0.58)
		var mid := d * 0.24 + Vector3(0, top, 0)
		var tip := d * r.randf_range(0.58, 0.80) + Vector3(0, top * r.randf_range(0.35, 0.65), 0)
		add.call([d * 0.03, mid - side, mid + side], -d * 0.6 + Vector3.UP, [0.0, 0.9, 0.9])
		add.call([mid - side, tip, mid + side], d * 0.5 + Vector3.UP, [0.9, 0.7, 0.9])
	return st.commit()

func _undergrowth() -> void:
	var r := RandomNumberGenerator.new()
	r.seed = 28333
	var n1 := FastNoiseLite.new()
	n1.seed = 91
	n1.frequency = 1.0 / 9.0
	var meshes := [_fern_mesh(5, 7), _fern_mesh(6, 8), _fern_mesh(7, 9)]
	var mat := ShaderMaterial.new()
	mat.shader = load("res://shaders/undergrowth.gdshader")
	var tiles := {}
	for k in UNDER_TRIES:
		var x := r.randf_range(-92.0, 150.0)
		var z := r.randf_range(-104.0, -28.0)
		var u := r.randf()
		var v := r.randf()
		var s := r.randf_range(0.7, 1.35)
		var ang := r.randf() * TAU
		var c := r.randf()
		var sp := _splat_at(x, z)
		var wood := sp.a if z > -69.5 else 1.0
		if wood < 0.45 or sp.g > 0.35 or u > wood: continue
		var m := n1.get_noise_2d(x, z)
		if m < 0.02 or _slope(x, z) > 1.15 or in_bounds(x, z): continue
		var kind := int(v * 2.999)
		var key := [kind, floori(x / UNDER_TILE), floori(z / UNDER_TILE)]
		if not tiles.has(key): tiles[key] = []
		s *= lerpf(0.75, 1.2, smoothstep(0.02, 0.35, m))
		tiles[key].append([Vector3(x, height(x, z) - 0.04, z), ang, s, c, r.randf_range(0.75, 1.25)])
	for q in _ledge_spots(4021, 0.16):
		var key := [int(q[4] * 2.999), floori(q[0].x / UNDER_TILE), floori(q[0].z / UNDER_TILE)]
		if not tiles.has(key): tiles[key] = []
		tiles[key].append([q[0], q[1] * TAU, lerpf(0.55, 1.0, q[2]), q[3], lerpf(0.75, 1.15, q[1])])
	for key in tiles:
		var at := Vector3((key[1] + 0.5) * UNDER_TILE, 0.0, (key[2] + 0.5) * UNDER_TILE)
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.use_custom_data = true
		mm.mesh = meshes[key[0]]
		mm.instance_count = tiles[key].size()
		for i in tiles[key].size():
			var q: Array = tiles[key][i]
			var ft := lay(Transform3D(Basis(Vector3.UP, q[1]).scaled(Vector3(q[2], q[2] * q[4], q[2])), q[0]), 0.7)
			mm.set_instance_transform(i, Transform3D(ft.basis, ft.origin - at))
			mm.set_instance_custom_data(i, Color(q[3], 0, 0, 0))
		var mi := MultiMeshInstance3D.new()
		mi.multimesh = mm
		mi.material_override = mat
		mi.position = at
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.visibility_range_end = UNDER_FAR
		_add("undergrowth", mi)
		summer_only.append(mi)

var UNDER_TRIES := 13000

# 키 큰 풀 다발 (#31, Claude가 정한 결정). 마당의 풀잎은 26 m에서 끝나서, 그 너머의 풀밭은 납작한 초록 면이 되고 숲 비탈은 흐릿한
# 칠로만 보였다. 멀리서 윤곽을 세우는 성긴 다발을 두 가지로 심는다.
# - 숲 비탈: 이끼와 덤불 사이의 키 큰 풀. 주인공이 갈 수 없는 곳이라 가까이에서도 그대로 둔다.
# - 풀밭: 카메라에서 20 m 안에서는 땅속으로 줄어들고(가까운 풀잎이 대신한다), 26 m부터 60 m까지 선다.
var tall_tiles := [] # [MultiMeshInstance3D, 가운데, 수, 비탈인지]
var TALL_SLOPE := 4.2  # 1 m²마다 심어 보는 수
var TALL_MEADOW := 0.7

func _tall_tufts() -> void:
	var r := RandomNumberGenerator.new()
	r.seed = 5519
	var mesh := _clump_mesh(5, 0) # 멀리서만 서므로 긴 잎 다섯 장이면 된다 (삼각형 15개, 마당의 다발은 30개)
	var nz := FastNoiseLite.new()
	nz.seed = 57
	nz.frequency = 1.0 / 7.0
	var ms := grass_mat.duplicate() as ShaderMaterial
	ms.set_shader_parameter("roof", 0.0)
	ms.set_shader_parameter("fade_start", 55.0)
	ms.set_shader_parameter("fade_end", 80.0)
	ms.set_shader_parameter("base_color", Color(0.16, 0.18, 0.09))
	ms.set_shader_parameter("tip_a", Color(0.36, 0.41, 0.18))
	ms.set_shader_parameter("tip_b", Color(0.50, 0.49, 0.25))
	var mm_ := grass_mat.duplicate() as ShaderMaterial
	mm_.set_shader_parameter("fade_start", 42.0)
	mm_.set_shader_parameter("fade_end", 62.0)
	mm_.set_shader_parameter("near_start", 15.0)
	mm_.set_shader_parameter("near_end", 25.0)
	if planted.has("rng") and not planting:
		for q in planted.tall:
			_tall_tile(mesh, ms if q[0] else mm_, q)
			await breathe()
		return
	var tiles := {}
	var hp := Vector2(house_pos.x, house_pos.z)
	for slope in [true, false]:
		var x0 := -92.0
		var x1 := 150.0
		var z0 := -104.0 if slope else -60.0
		var z1 := -26.0 if slope else 34.0
		for k in int((x1 - x0) * (z1 - z0) * (TALL_SLOPE if slope else TALL_MEADOW)):
			if k % 500 == 0: await breathe()
			var x := r.randf_range(x0, x1)
			var z := r.randf_range(z0, z1)
			var u := r.randf()
			var s := r.randf_range(1.7, 3.0) if slope else r.randf_range(1.3, 2.1)
			var hk := r.randf_range(0.7, 1.1)
			var ang := r.randf() * TAU
			var c := r.randf()
			var m := nz.get_noise_2d(x, z)
			if slope:
				var sp := _splat_at(x, z)
				var wood := sp.a if z > -69.5 else 1.0
				var sl := _slope(x, z)
				# 숲의 바닥이 시작되기 전의 비탈 아래쪽도 심는다. 비워 두면 번진 칠만 남은 띠가 된다
				if (wood < 0.35 and sl < 0.10) or sp.g > 0.35 or sp.r > 0.2 or sl > 1.25 or in_bounds(x, z): continue
				if u > 0.55 + 1.4 * m: continue
			else:
				if u > grass_density(x, z) * (0.75 + 0.9 * m): continue
				if hp.distance_to(Vector2(x, z)) < 22.0 and r.randf() > yard_grass(x, z): continue
				if farm.grass_keep(x, z) < 0.95: continue
				s *= clampf(farm.grass_height(x, z), 0.5, 1.2)
			var key := [slope, floori(x / UNDER_TILE), floori(z / UNDER_TILE)]
			if not tiles.has(key): tiles[key] = []
			tiles[key].append([Vector3(x, height(x, z) - 0.03, z), ang, s, hk, c])
	for q in _ledge_spots(7713, 0.8):
		var key := [true, floori(q[0].x / UNDER_TILE), floori(q[0].z / UNDER_TILE)]
		if not tiles.has(key): tiles[key] = []
		tiles[key].append([q[0], q[1] * TAU, lerpf(1.1, 2.3, q[2]), lerpf(0.6, 1.0, q[3]), q[4]])
	for key in tiles:
		var at := Vector3((key[1] + 0.5) * UNDER_TILE, 0.0, (key[2] + 0.5) * UNDER_TILE)
		var buf := PackedFloat32Array()
		buf.resize(tiles[key].size() * 16)
		for i in tiles[key].size():
			var q: Array = tiles[key][i]
			var bt := lay(Transform3D(Basis(Vector3.UP, q[1]).scaled(Vector3(q[2], q[2] * q[3], q[2])), q[0]))
			_stick_in(buf, i, Transform3D(bt.basis, bt.origin - at), q[4])
		_tall_tile(mesh, ms if key[0] else mm_, [key[0], at, buf])
		await breathe()

# q는 [비탈인지, 가운데, MultiMesh의 숫자들]
func _tall_tile(mesh: Mesh, m: Material, q: Array) -> void:
	var mi := _tufts(mesh, q[2], m)
	mi.position = q[1]
	_add("talltufts", mi)
	tall_tiles.append([mi, Vector2(q[1].x, q[1].z), mi.multimesh.instance_count, q[0]])
	if planting: planted.tall.append(q)

# 갈라진 바위의 턱 (#30, Claude가 정한 결정): 벼랑의 그늘에서 턱의 윗면만 해를 받으면 얇은 종잇조각처럼 튀어나와 보였다(독립 평가자
# 둘의 지적). 실제 벼랑의 턱에는 흙이 모여 풀과 고사리가 난다. 1 m 안에서 1 m 넘게 떨어지는 자리의 완만한 윗면을 찾아
# 무리 지어 심는다. [자리, 난수 넷]을 돌려준다. dens는 칸(0.33 m)마다 심을 확률의 위 끝이다.
func _ledge_spots(sd: int, dens: float) -> Array:
	var out := []
	if _in.x == 0: return out
	var r := RandomNumberGenerator.new()
	r.seed = sd
	var nz := FastNoiseLite.new()
	nz.seed = 23
	nz.frequency = 1.0 / 5.0
	for j in range(3, _in.y - 3):
		for i in range(3, _in.x - 3):
			var k := j * _in.x + i
			var h := _fine_h[k]
			if h < 0.7: continue
			var gx := (_fine_h[k + 1] - _fine_h[k - 1]) / (2.0 * _is)
			var gz := (_fine_h[k + _in.x] - _fine_h[k - _in.x]) / (2.0 * _is)
			if gx * gx + gz * gz > 0.80: continue
			var lo := minf(minf(_fine_h[k + 3], _fine_h[k - 3]), minf(_fine_h[k + 3 * _in.x], _fine_h[k - 3 * _in.x]))
			if h - lo < 1.0: continue
			var x := _i0.x + (i + r.randf_range(-0.5, 0.5)) * _is
			var z := _i0.y + (j + r.randf_range(-0.5, 0.5)) * _is
			if r.randf() > dens * smoothstep(-0.25, 0.10, nz.get_noise_2d(x, z)): continue
			out.append([Vector3(x, height(x, z) - 0.04, z), r.randf(), r.randf(), r.randf(), r.randf()])
	return out

func _update_tall_tufts(c: Vector2, inside: bool) -> void:
	var half := UNDER_TILE * 0.71
	var mead := meadow != null and meadow.ready_for(season) # 여름에는 그림으로 심은 띠가 풀밭의 다발을 대신한다
	if meadow != null: meadow.visible = mead and not inside
	for t in tall_tiles:
		var d: float = c.distance_to(t[1])
		var far := 80.0 if t[3] else 62.0
		var on: bool = not inside and d - half < far and (t[3] or (d + half > 15.0 and not mead))
		t[0].visible = on
		if on: t[0].multimesh.visible_instance_count = int(t[2] * lerpf(1.0, 0.35, smoothstep(26.0, far, d)) * lerpf(0.6, 1.0, grass_level) * season_grass)

# 들꽃: 흰 꽃과 노란 꽃이 풀 사이에 드문드문 핀다
var flower_mesh: Mesh
var meadow_flowers: MultiMeshInstance3D # 풀밭에 메시로 만든 꽃
var flower_mat: ShaderMaterial

func _flowers() -> void:
	# 꽃을 놓을 자리는 밭을 더하기 전의 범위(개울까지)에서 뽑는다 (#19)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var petals := 6
	var hgt := 0.34
	for i in petals:
		var a0 := TAU * i / petals
		var a1 := TAU * (i + 0.5) / petals
		var a2 := TAU * (i + 1) / petals
		var c := Vector3(0, hgt, 0)
		for p in [c, Vector3(cos(a1) * 0.035, hgt + 0.004, sin(a1) * 0.035), Vector3(cos(a2) * 0.012, hgt, sin(a2) * 0.012)]:
			st.set_normal(Vector3.UP)
			st.set_uv(Vector2(1, 1))
			st.add_vertex(p)
		for p in [c, Vector3(cos(a0) * 0.012, hgt, sin(a0) * 0.012), Vector3(cos(a1) * 0.035, hgt + 0.004, sin(a1) * 0.035)]:
			st.set_normal(Vector3.UP)
			st.set_uv(Vector2(1, 1))
			st.add_vertex(p)
	# 줄기
	for p in [Vector3(-0.004, 0, 0), Vector3(0.004, 0, 0), Vector3(0.0, hgt, 0)]:
		st.set_normal(Vector3(0, 0, 1))
		st.set_uv(Vector2(0, 0))
		st.add_vertex(p)
	var mesh := st.commit()
	flower_mesh = mesh
	var mat := ShaderMaterial.new()
	flower_mat = mat
	mat.set_shader_parameter("noise_a", noise_a)
	var sh := Shader.new()
	sh.code = """
shader_type spatial;
render_mode cull_disabled, world_vertex_coords;
global uniform float wind_strength;
global uniform vec3 hero_pos;
uniform sampler2D noise_a : repeat_enable, filter_linear_mipmap;
#include "res://shaders/wind.gdshaderinc"
varying vec3 col;
varying float petal;
void vertex() {
	vec3 root = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	float h = clamp((VERTEX.y - root.y) / 0.34, 0.0, 1.0);
	VERTEX.x += sin(TIME * 2.1 + root.x * 0.4 + INSTANCE_CUSTOM.r * 6.0) * 0.03 * h * wind_strength;
	VERTEX.xz += WIND_DIR * gust_wave(noise_a, root.xz) * 0.14 * h * wind_strength;
	vec2 away = root.xz - hero_pos.xz;
	float push = 1.0 - smoothstep(0.15, 0.6, length(away));
	VERTEX.xz += normalize(away + vec2(1e-4)) * push * 0.2 * h;
	VERTEX.y -= push * 0.12 * h;
	col = INSTANCE_CUSTOM.g > 0.5 ? vec3(0.95, 0.93, 0.86) : vec3(0.95, 0.78, 0.18);
	petal = UV.x;
}
void fragment() {
	ALBEDO = mix(vec3(0.16, 0.24, 0.07), col, petal);
	ROUGHNESS = 0.6;
	SPECULAR = 0.08; // 기본값(0.5)이면 줄기가 하늘빛을 비춰 푸른 실처럼 보였다
	BACKLIGHT = col * 0.3 * petal;
}
"""
	mat.shader = sh
	var pts := []
	# 걸을 수 있는 범위의 풀밭에 무리 지어 핀다
	var lo := Vector2(INF, INF)
	var hi := -lo
	for q in terrain.boundary:
		lo = Vector2(minf(lo.x, q[0]), minf(lo.y, q[1]))
		hi = Vector2(maxf(hi.x, minf(q[0], 54.0)), maxf(hi.y, q[1]))
	for k in 2600:
		var x := rng.randf_range(lo.x, hi.x)
		var z := rng.randf_range(lo.y, hi.y)
		if grass_density(x, z) < 0.9: continue
		if yard_grass(x, z) < 0.9: continue
		if farm.grass_keep(x, z) < 0.95: continue
		if noise_hint(x, z) < 0.0: continue
		pts.append(Vector3(x, height(x, z), z))
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_custom_data = true
	mm.mesh = mesh
	mm.instance_count = pts.size()
	for i in pts.size():
		var s := rng.randf_range(0.7, 1.3)
		mm.set_instance_transform(i, Transform3D(Basis(Vector3.UP, rng.randf() * TAU).scaled(Vector3.ONE * s), pts[i]))
		mm.set_instance_custom_data(i, Color(rng.randf(), 1.0 if rng.randf() < 0.6 else 0.0, 0, 0))
	var mi := MultiMeshInstance3D.new()
	mi.multimesh = mm
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_add("flowers", mi)
	blooms_only.append(mi)
	meadow_flowers = mi

func _add(group: String, n: Node) -> void:
	add_child(n)
	if not perf_groups.has(group): perf_groups[group] = []
	perf_groups[group].append(n)

# 봄에만 피는 낮은 꽃: 풀밭에 흰 바람꽃과 노란 민들레가 무리 지어 핀다 (#33). 봄을 처음 켤 때 만든다
var spring_only: Array[Node3D] = []
var foot_shade: FootShade # 발밑의 그늘
func _spring_flowers() -> void:
	if meadow != null:
		var pic := meadow.spring() # 그림으로 심은 봄꽃. 없으면(--meadow=0) 전의 메시 꽃을 심는다
		if pic != null:
			spring_only.append(pic)
			return
	var r := RandomNumberGenerator.new()
	r.seed = 505
	var nz := FastNoiseLite.new()
	nz.seed = 31
	nz.frequency = 0.09
	var tiles := {}
	var lo := Vector2(-62, -46)
	var hi := Vector2(54, 34)
	for k in 16000:
		var x := r.randf_range(lo.x, hi.x)
		var z := r.randf_range(lo.y, hi.y)
		var u := r.randf()
		var s := r.randf_range(0.42, 0.72)
		var c := Color(r.randf(), 0, 0, 0)
		var white := nz.get_noise_2d(x, z)
		var yellow := nz.get_noise_2d(x + 300.0, z)
		var p := maxf(smoothstep(-0.02, 0.22, white), smoothstep(0.02, 0.26, yellow))
		if u > p * 0.9 + 0.03: continue
		c.g = 1.0 if white > yellow else 0.0
		if grass_density(x, z) < 0.8 or yard_grass(x, z) < 0.8 or farm.grass_keep(x, z) < 0.9: continue
		var key := Vector2i(floori(x / 18.0), floori(z / 18.0))
		if not tiles.has(key): tiles[key] = []
		tiles[key].append([Transform3D(Basis(Vector3.UP, r.randf() * TAU).scaled(Vector3(s * 1.8, s, s * 1.8)), Vector3(x, height(x, z), z)), c])
	for key in tiles:
		var at := Vector3((key.x + 0.5) * 18.0, 0, (key.y + 0.5) * 18.0)
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.use_custom_data = true
		mm.mesh = flower_mesh
		mm.instance_count = tiles[key].size()
		for i in tiles[key].size():
			var t: Transform3D = tiles[key][i][0]
			t.origin -= at
			mm.set_instance_transform(i, t)
			mm.set_instance_custom_data(i, tiles[key][i][1])
		var mi := MultiMeshInstance3D.new()
		mi.multimesh = mm
		mi.material_override = flower_mat
		mi.position = at
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.visibility_range_end = 46.0
		_add("flowers", mi)
		spring_only.append(mi)

func noise_hint(x: float, z: float) -> float:
	return hnoise.get_noise_2d(x * 3.0 + 100.0, z * 3.0)

# ---------------------------------------------------------------- 화질

func apply_quality(q: Dictionary) -> void:
	grass_level = q.grass
	update_grass(_grass_cam3, true)
	refl_scale = q.reflect
	sky_mat.set_shader_parameter("cloud_steps", 8 if q.glow else 5)
	env.ssao_enabled = q.ssao
	env.ssil_enabled = q.ssil
	env.glow_enabled = q.glow
	# 그림자 흐림이 1.6이면 FXAA만으로는 부드러운 그림자의 잡음이 풀리지 않아서, 주인공의 그림자 속에 그물 무늬가 보였다.
	# 1.0이면 잡음이 보이지 않고 가장자리는 여전히 부드럽다. (Claude가 정한 결정)
	sun.shadow_blur = 1.0 if q.soft_shadow else 0.8
	RenderingServer.directional_shadow_atlas_set_size(q.shadow_size, true)

# 먼 풀은 성기게 그린다: 카메라에서 14 m까지는 모두, 그 밖은 점점 줄여 그린다. 먼 풀 다발은 화면에서 몇 픽셀이고,
# 땅의 색이 풀빛이라 빈 곳이 드러나지 않는다. 풀의 셰이더가 26 m 밖의 잎을 0으로 줄이므로, 덩어리의 가운데가
# 32 m보다 멀면 그리지 않는다. 덩어리마다 그리는 수만 바꾸므로 거의 비용이 없다. (Claude가 정한 결정)
var _grass_cam := Vector2(INF, INF)
var _grass_cam3 := Vector3.ZERO

# 카메라가 집 안에 있으면 벽 너머의 풀은 그리지 않는다. 문과 앞벽의 창으로 보이는 앞마당(문에서 13 m 안)과,
# 뒷벽의 창으로 보이는 집 뒤(뒷벽에서 6 m 안)만 남긴다. 풀은 장면에서 가장 많은 삼각형이다. (Claude가 정한 결정)
var _grass_inside := false

# 덩어리의 가운데까지의 거리로 풀을 성기게 한다. 풀잎은 셰이더에서 16~26 m에 희미해지므로, 그 구간에 맞춰
# 10 m부터 26 m까지 20%로 줄인다. 처음에는 14~32 m에서 30%로 줄였는데, 피요르드의 넓은 풀밭에서 처음 화면의
# 삼각형이 main보다 22% 많았다. (Claude가 정한 결정)
var GRASS_LOD0 := 10.0
var GRASS_LOD1 := 26.0
var GRASS_FAR_K := 0.17

# 뗏장 지붕의 풀 (#32, Claude가 정한 결정): 롱하우스, 창고, 훈제막의 뗏장에서 위를 보는 면에 마당의 풀과 같은 다발을 심는다.
# 전에는 텍스처를 오린 카드를 눕혀 두었는데, 되풀이되는 크림색 종잇조각으로 보였다. 비탈마다 한 무리로 묶어, 카메라를 등진 비탈은
# 그리지 않는다. 풀은 비탈에 조금 기대어 위로 자라고, 용마루와 처마 끝에는 더 촘촘하다.
const ROOF_GRASS := 9.0 # 다발의 수(1 m²마다)
# 지붕의 흰 꽃: 평가자 두 사람이 꽃이 있던 전의 훈제막 지붕을 골랐다. 무리 지은 자리에 작은 꽃을 심는다 (Claude가 정한 결정)
const ROOF_FLOWERS := 5.0 # 꽃 무리의 가운데에서 1 m²마다
var roof_tufts := []    # [MultiMeshInstance3D, 가운데, 비탈의 법선, 수]

func _roof_grass() -> void:
	var mat := grass_mat.duplicate() as ShaderMaterial
	mat.set_shader_parameter("fade_start", 34.0)
	mat.set_shader_parameter("fade_end", 50.0)
	mat.set_shader_parameter("roof", 1.0)
	var mesh := _clump_mesh()
	var r := RandomNumberGenerator.new()
	r.seed = 4401
	var rf := RandomNumberGenerator.new() # 꽃은 따로 뽑아서 풀의 자리가 바뀌지 않게 한다
	rf.seed = 4402
	var blooms := []
	for mi in find_children("*", "MeshInstance3D", true, false):
		if mi.mesh == null: continue
		for si in mi.mesh.get_surface_count():
			var sm: Material = mi.mesh.surface_get_material(si)
			if sm == null or sm.resource_name != "turf": continue
			var tf: Transform3D = house_tf * mi.transform if house.is_ancestor_of(mi) else mi.transform
			var arr: Array = mi.mesh.surface_get_arrays(si)
			var vs: PackedVector3Array = arr[Mesh.ARRAY_VERTEX]
			var idx: PackedInt32Array = arr[Mesh.ARRAY_INDEX]
			# 위를 보는 삼각형을 비탈의 방향(앞, 뒤, 왼쪽, 오른쪽)마다 모은다
			var slopes := {}
			var top := -INF
			for k in range(0, idx.size(), 3):
				var p := [tf * vs[idx[k]], tf * vs[idx[k + 1]], tf * vs[idx[k + 2]]]
				var n: Vector3 = (p[2] - p[0]).cross(p[1] - p[0])
				var area := n.length() * 0.5
				if area < 1e-5: continue
				n = n.normalized()
				if absf(n.y) < 0.12: continue # 처마 끝의 둥근 면까지 심는다. 박공 쪽의 곧은 면만 뺀다
				if n.y < 0.0: n = -n
				var key := 0
				var ln: Vector3 = tf.basis.inverse() * n
				if absf(ln.z) >= absf(ln.x): key = 1 if ln.z > 0.0 else 2
				else: key = 3 if ln.x > 0.0 else 4
				if not slopes.has(key): slopes[key] = {"tri": [], "area": 0.0, "n": Vector3.ZERO, "lo": INF}
				slopes[key].tri.append([p, area, n])
				slopes[key].area += area
				slopes[key].n += n * area
				for q in p:
					top = maxf(top, q.y)
					slopes[key].lo = minf(slopes[key].lo, q.y)
			for key in slopes:
				var sl: Dictionary = slopes[key]
				if sl.area < 2.0: continue
				var want := int(sl.area * ROOF_GRASS)
				var pts := []
				for pass_i in 2: # 두 번째에는 용마루와 처마 끝에만 더 심는다
					for t in sl.tri:
						var cnt: float = t[1] * ROOF_GRASS * (1.0 if pass_i == 0 else 1.6)
						var c := int(cnt) + (1 if r.randf() < cnt - floorf(cnt) else 0)
						for _j in c:
							var u := r.randf()
							var v := r.randf()
							if u + v > 1.0:
								u = 1.0 - u
								v = 1.0 - v
							var q: Vector3 = t[0][0] + (t[0][1] - t[0][0]) * u + (t[0][2] - t[0][0]) * v
							var edge: bool = q.y > top - 0.22 or q.y < sl.lo + 0.20
							if pass_i == 1 and not edge: continue
							pts.append([q, t[2], edge])
				for q in pts:
					if q[2]: continue # 용마루와 처마 끝의 꽃은 하늘 앞에 뜬 점으로 보인다
					var pat := grass_clump.get_noise_2d(q[0].x * 2.3 - 40.0, q[0].z * 2.3 + 23.0) * 0.5 + 0.5
					if rf.randf() < smoothstep(0.44, 0.62, pat) * ROOF_FLOWERS / ROOF_GRASS: blooms.append(q)
				for j in range(pts.size() - 1, 0, -1):
					var k := r.randi() % (j + 1)
					var x = pts[j]
					pts[j] = pts[k]
					pts[k] = x
				var mm := MultiMesh.new()
				mm.transform_format = MultiMesh.TRANSFORM_3D
				mm.use_custom_data = true
				mm.mesh = mesh
				mm.instance_count = pts.size()
				var mid := Vector3.ZERO
				for j in pts.size():
					var n: Vector3 = pts[j][1]
					var up := (Vector3.UP * 0.75 + n * 0.35 + Vector3(n.x, 0, n.z) * 0.15).normalized()
					var tall := smoothstep(0.40, 0.75, grass_clump.get_noise_2d(pts[j][0].x * 0.9 + 11.0, pts[j][0].z * 0.9 + 7.0) * 0.5 + 0.5)
					var s := r.randf_range(0.9, 1.4)
					var hs := s * r.randf_range(0.65, 1.0) * lerpf(0.7, 1.35, tall)
					var side := up.cross(Vector3.FORWARD if absf(up.z) < 0.9 else Vector3.RIGHT).normalized()
					var b := Basis(side * s, up * hs, side.cross(up) * s) * Basis(Vector3.UP, r.randf() * TAU)
					mm.set_instance_transform(j, Transform3D(b, pts[j][0] - n * 0.02))
					mm.set_instance_custom_data(j, Color(r.randf(), 0, 0, 0))
					mid += pts[j][0]
				var g := MultiMeshInstance3D.new()
				g.multimesh = mm
				g.material_override = mat
				g.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
				g.visibility_range_end = 60.0
				_add("roofgrass", g)
				roof_tufts.append([g, mid / maxf(pts.size(), 1.0), (sl.n as Vector3).normalized(), pts.size()])
	var fm := MultiMesh.new()
	fm.transform_format = MultiMesh.TRANSFORM_3D
	fm.use_custom_data = true
	fm.mesh = flower_mesh
	fm.instance_count = blooms.size()
	for j in blooms.size():
		var fs := rf.randf_range(0.7, 1.0)
		# 꽃은 비탈의 바깥쪽을 본다. 곧게 세우면 밑에서 올려볼 때 납작한 꽃잎의 옆만 보여서 줄기만 남는다
		var fu := ((blooms[j][1] as Vector3) * 0.8 + Vector3.UP * 0.3 + Vector3(rf.randf_range(-0.3, 0.3), 0, rf.randf_range(-0.3, 0.3))).normalized()
		var fx := fu.cross(Vector3.FORWARD if absf(fu.z) < 0.9 else Vector3.RIGHT).normalized()
		var fb := Basis(fx * fs * 1.25, fu * fs * rf.randf_range(0.42, 0.62), fx.cross(fu) * fs * 1.25) * Basis(Vector3.UP, rf.randf() * TAU)
		fm.set_instance_transform(j, Transform3D(fb, blooms[j][0] - (blooms[j][1] as Vector3) * 0.02))
		fm.set_instance_custom_data(j, Color(rf.randf(), 1.0 if rf.randf() < 0.85 else 0.0, 0, 0))
	var fi := MultiMeshInstance3D.new()
	fi.multimesh = fm
	fi.material_override = flower_mat
	fi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	fi.visibility_range_end = 60.0
	_add("roofgrass", fi)
	blooms_only.append(fi)
	# 오린 풀 카드는 그리지 않는다
	for mi in find_children("*grass*", "MeshInstance3D", true, false):
		if house.is_ancestor_of(mi) or String(mi.name).ends_with("_grass"): mi.visible = false

func _update_roof_grass(cam_pos: Vector3, inside: bool) -> void:
	for t in roof_tufts:
		var to_cam: Vector3 = cam_pos - t[1]
		var d := to_cam.length()
		t[0].visible = not inside and d < 58.0 and to_cam.dot(t[2]) > -1.5
		t[0].multimesh.visible_instance_count = int(t[3] * lerpf(1.0, 0.45, smoothstep(14.0, 40.0, d)) * grass_level * season_grass)

func update_grass(cam_pos: Vector3, force := false) -> void:
	var c := Vector2(cam_pos.x, cam_pos.z)
	var rm = yard.room_of(cam_pos) if yard != null else null # 식료품 창고의 안이면 그 창고
	var inside: bool = camera_inside(cam_pos) or rm != null
	if not force and inside == _grass_inside and c.distance_to(_grass_cam) < 1.0: return
	_grass_cam = c
	_grass_cam3 = cam_pos
	_grass_inside = inside
	var door := Vector2.ZERO
	var door_out := Vector2.ZERO
	if rm != null:
		var dp: Vector3 = rm.tf * Vector3(0, 0, rm.roof.half[1])
		var dv: Vector3 = rm.tf.basis * Vector3(0, 0, 1)
		door = Vector2(dp.x, dp.z)
		door_out = Vector2(dv.x, dv.z)
	elif inside: door = from_house(house_info.door[0], house_info.door[1])
	if snowfall != null: snowfall.visible = season == "winter" and mood == "cloud" and not inside # 집 안에는 눈이 내리지 않는다
	_update_roof_grass(cam_pos, inside)
	_update_tall_tufts(c, inside)
	for i in grass_chunks.size():
		var gc: Vector2 = grass_centers[i]
		var d: float = c.distance_to(gc)
		var f := lerpf(1.0, GRASS_FAR_K, smoothstep(GRASS_LOD0, GRASS_LOD1, d)) if d < 32.0 else 0.0
		if rm != null: # 창고 안에서는 문 밖의 풀만 그린다
			if (gc - door).dot(door_out) < -1.0 or gc.distance_to(door) > 13.0: f = 0.0
		elif inside:
			var l := to_house(gc.x, gc.y)
			var front: bool = l.y > 0.0 and gc.distance_to(door) < 13.0
			var back: bool = l.y < 0.0 and l.y > -house_half().y - 6.0 and absf(l.x) < house_half().x + 3.0
			if not (front or back): f = 0.0
		var u := 1.0 - smoothstep(6.0, 13.0, d) if f > 0.0 else 0.0
		var n := int((grass_base[i] * f + (grass_counts[i] - grass_base[i]) * u) * grass_level * season_grass)
		grass_chunks[i].multimesh.visible_instance_count = n
		grass_chunks[i].visible = n > 0 # 빈 덩어리도 보이면 그리기 호출이 나간다. 처음 화면에서 406개 가운데 355개가 비어 있다

# ---------------------------------------------------------------- 개울과 다리 (#19)

# 개울: bake.py가 1 m마다 적은 [x, z, 물의 높이, 반폭]을 잇는 띠. 색의 R에 흐르는 비탈, UV에 (가로 -1~1, 흐른 거리)를 넣는다.
func _stream() -> void:
	var pts: Array = terrain.get("stream", [])
	if pts.size() < 3: return
	var mat := _shader_mat("res://shaders/stream.gdshader")
	stream_mat = mat
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var across := [-1.0, -0.5, 0.5, 1.0]
	var run := 0.0
	for i in pts.size():
		var p: Array = pts[i]
		var a: Array = pts[maxi(i - 1, 0)]
		var b: Array = pts[mini(i + 1, pts.size() - 1)]
		var d := Vector2(b[0] - a[0], b[1] - a[1])
		var grade := (float(a[2]) - float(b[2])) / maxf(d.length(), 0.01)
		d = d.normalized()
		var sd := Vector2(-d.y, d.x)
		if i > 0: run += Vector2(p[0] - pts[i - 1][0], p[1] - pts[i - 1][1]).length()
		for u in across:
			var q: Vector2 = Vector2(p[0], p[1]) + sd * float(p[3]) * u * 1.25
			st.set_uv(Vector2(u, run))
			st.set_color(Color(clampf(grade, 0.0, 1.0), smoothstep(0.0, 5.0, float(pts.size() - 1 - i)) * smoothstep(0.0, 9.0, float(i)), 0, 1))
			st.set_normal(Vector3(-d.x * -grade, 1.0, -d.y * -grade).normalized())
			st.set_tangent(Plane(sd.x, 0, sd.y, 1.0))
			st.add_vertex(Vector3(q.x, float(p[2]), q.y))
	for i in pts.size() - 1:
		for k in 3:
			var v0 := i * 4 + k
			for v in [v0, v0 + 5, v0 + 1, v0, v0 + 4, v0 + 5]: st.add_index(v)
	var mi := MeshInstance3D.new()
	mi.mesh = st.commit()
	mi.mesh.surface_set_material(0, mat)
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	_add("stream", mi)
	# 물가의 돌: 물에 반쯤 잠긴 돌과 둑의 자갈. 다리 밑과 다리로 가는 길은 비운다. 난수는 따로 쓴다
	var r := RandomNumberGenerator.new()
	r.seed = 1903
	var rm := _shader_mat("res://shaders/rock.gdshader")
	rm.set_shader_parameter("joint_map", load("res://assets/ground/cliff.png"))
	var bi: Dictionary = terrain.get("bridge", {})
	var meshes := []
	for v in 3:
		meshes.append(_rock_mesh(320 + v, 2, Vector2(0.80, 0.94), r, 1))
		meshes[v].surface_set_material(0, rm)
	# 물줄기를 17 m씩 끊고 큰 돌과 잔돌로 나눠서, 잔돌은 35 m, 큰 돌은 75 m까지만 그린다
	const STEP := 17
	for v in ceili((pts.size() - 1) / float(STEP)):
		var tfs := [[], []]
		for i in range(v * STEP, mini((v + 1) * STEP, pts.size() - 1)):
			for k in 6:
				var p: Array = pts[i]
				var q: Array = pts[i + 1]
				var t := r.randf()
				var d := Vector2(q[0] - p[0], q[1] - p[1])
				var sd := Vector2(-d.y, d.x).normalized()
				var side := 1.0 if r.randf() < 0.5 else -1.0
				var u := side * float(p[3]) * (r.randf_range(0.55, 1.45) if r.randf() < 0.85 else r.randf_range(0.0, 0.5))
				var c: Vector2 = Vector2(p[0], p[1]) + d * t + sd * u
				var s: float = 0.07 + 0.26 * pow(r.randf(), 2.2)
				var rot := Basis.from_euler(Vector3(r.randf_range(-0.4, 0.4), r.randf() * TAU, r.randf_range(-0.4, 0.4)))
				var sc := Vector3(s * r.randf_range(0.8, 1.3), s * r.randf_range(0.55, 0.85), s * r.randf_range(0.8, 1.3))
				if not bi.is_empty():
					var ab := Geometry2D.get_closest_point_to_segment(c, Vector2(bi.a[0], bi.a[1]), Vector2(bi.b[0], bi.b[1]))
					if ab.distance_to(c) < 1.5: s = 0.0
				if s > 0.24: _late.append({"x": c.x, "z": c.y, "r": s * 0.95}) # 발이 걸릴 만큼 큰 돌은 비켜 간다
				if s > 0.0: tfs[0 if s > 0.17 else 1].append(Transform3D(rot.scaled_local(sc), Vector3(c.x, height(c.x, c.y) + sc.y * 0.25, c.y)))
		for big in 2:
			var tf: Array = tfs[big]
			if tf.is_empty(): continue
			var mm := MultiMesh.new()
			mm.transform_format = MultiMesh.TRANSFORM_3D
			mm.mesh = meshes[(v + big) % 3]
			mm.instance_count = tf.size()
			for i in tf.size(): mm.set_instance_transform(i, tf[i])
			var rn := MultiMeshInstance3D.new()
			rn.multimesh = mm
			rn.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			rn.visibility_range_end = 75.0 if big == 0 else 35.0
			_add("stream", rn)

# 통나무 다리: 메시는 pipeline/structures/bridge.py가 만들고, 재질은 롱하우스의 나무를 함께 쓴다
func _bridge() -> void:
	if not terrain.has("bridge"): return
	var bi: Dictionary = terrain.bridge
	var a := Vector2(bi.a[0], bi.a[1])
	var b := Vector2(bi.b[0], bi.b[1])
	var d := (b - a).normalized()
	decks.append({"a": a, "d": d, "len": a.distance_to(b), "half": 1.15, "prof": [[0.0, float(bi.deck)]]})
	# 다리의 옆은 난간이 막는다: 널에서 개울로 떨어지지 않고, 개울에서 널 위로 솟아오르지 않는다 (개울은 걸어서 건넌다)
	var side := Vector2(-d.y, d.x) * (float(bi.half) + 0.06)
	for s in [-1.0, 1.0]:
		add_wall({"seg": true, "wall": true, "a": a - d * 0.12 + side * s, "b": b + d * 0.12 + side * s, "r": 0.04})
	var n: Node3D = load("res://assets/farm/bridge.glb").instantiate()
	var x := Vector3(d.x, 0, d.y)
	n.transform = Transform3D(Basis(x, Vector3.UP, x.cross(Vector3.UP)), Vector3(a.x, bi.deck, a.y))
	_add("bridge", n)
	var wood: StandardMaterial3D = null
	for mi in house.find_children("wood", "MeshInstance3D", true, false): wood = mi.get_surface_override_material(0)
	for mi in n.find_children("*", "MeshInstance3D", true, false):
		if wood != null: mi.set_surface_override_material(0, wood)
		snow_cover(mi)

# 선착장 (#21): 디디는 높이만 여기서 넣는다. 메시는 해변의 물체와 함께 yard.gd가 놓는다
func _jetty() -> void:
	if not terrain.has("jetty"): return
	var ji: Dictionary = terrain.jetty
	var a := Vector2(ji.a[0], ji.a[1])
	var b := Vector2(ji.b[0], ji.b[1])
	decks.append({"a": a, "d": (b - a).normalized(), "len": a.distance_to(b) + 0.4, "half": 1.02, "prof": ji.deck})

# 다리나 선착장의 위이면 바닥의 높이, 아니면 -INF
func deck_y(x: float, z: float) -> float:
	for k in decks:
		var l: Vector2 = Vector2(x, z) - k.a
		var t: float = l.dot(k.d)
		if t < -0.12 or t > k.len + 0.12 or absf(l.cross(k.d)) > k.half: continue
		var p: Array = k.prof
		var y: float = p[0][1]
		for i in range(1, p.size()):
			if t > p[i - 1][0]: y = lerpf(p[i - 1][1], p[i][1], clampf((t - p[i - 1][0]) / (p[i][0] - p[i - 1][0]), 0.0, 1.0))
		return y
	return -INF

# ---------------------------------------------------------------- 길 막기

# 걸을 수 있는 범위의 테두리와 집의 벽은 거의 정면으로 막히면 서고, 비스듬히 막히면 따라 걷는다.
# 바위와 나무, 버팀목은 옆으로 비켜 돈다.
# 반환값: 걸을 방향(Vector2, x와 z), 또는 서야 하면 null
func steer(pos: Vector2, mv: Vector2, body_r: float):
	var d := mv.normalized()
	for o in obstacles + near_walk(pos):
		var nr := _nearest(o, pos)
		if nr[2]: continue # 벽 속에 들어간 경우는 push_out이 내보낸다
		var to: Vector2 = nr[0] - pos
		var dist := to.length()
		if dist > nr[1] + body_r + 0.05 or dist < 1e-6: continue
		var n := to / dist
		var dot := d.dot(n)
		if dot <= 0: continue
		if o.has("box") or o.has("wall"):
			if dot > 0.9: return null
			d -= dot * n
			continue
		# 비켜 도는 두 방향 가운데 원하는 쪽에 가까운 쪽 (정면이면 왼쪽). 버팀목의 옆면에 닿으면 늘 벽에서 멀어지는
		# 쪽으로 돈다. 반대쪽은 벽과 버팀목 사이의 구석으로 들어가서 막히기 때문이다.
		var cross := d.x * n.y - d.y * n.x
		var side := 1.0 if cross >= 0 else -1.0
		if o.has("out") and (nr[0] as Vector2).distance_to(o.a) > 0.02:
			side = 1.0 if Vector2(n.y, -n.x).dot(o.out) >= 0 else -1.0
		d = Vector2(n.y * side, -n.x * side)
	if d.length() < 1e-3: return null
	return d.normalized()

func push_out(pos: Vector2, body_r: float) -> Vector2:
	for o in obstacles + near_walk(pos):
		var nr := _nearest(o, pos)
		var c: Vector2 = nr[0]
		if nr[2]:
			pos = c + (c - pos).normalized() * body_r
			continue
		var dv := pos - c
		var d := dv.length()
		var m: float = nr[1] + body_r
		if d < m and d > 1e-6: pos = c + dv / d * m
	return pos

# 몸을 from에서 to로 옮긴다. 짧은 걸음으로 나눠서 막는 것마다 밀어내고, 그래도 막는 선을 넘게 되면 그 걸음을 물린다.
# 전에는 한 번에 옮기고 밀어내기만 했다. 물가의 바위가 몸을 옆으로 0.6 m까지 밀어서 물가의 선을 넘겼고, 넘어간 뒤에는 같은
# 선이 바깥에서 벽이 되어 땅으로 돌아오지 못했다 (사용자가 0.1.75에서 찾았다. Claude가 정한 결정)
const MOVE_STEP := 0.08
func move(from: Vector2, to: Vector2, body_r: float) -> Vector2:
	var p := from
	var n := maxi(1, ceili(from.distance_to(to) / MOVE_STEP))
	for i in n:
		var q := push_out(p + (to - from) / n, body_r)
		if _crosses(p, q):
			q = p + (to - from) / n # 밀려나지 않은 걸음이라도 괜찮으면 그대로 간다
			if _crosses(p, q): break
		p = q
	return p

func _crosses(a: Vector2, b: Vector2) -> bool:
	for o in near_walk(a):
		if Geometry2D.segment_intersects_segment(a, b, o.a, o.b) != null: return true
	return false

func near_walk(pos: Vector2) -> Array:
	return _walk_cells.get(Vector2i(floori(pos.x / BOUND_CELL), floori(pos.y / BOUND_CELL)), [])

# 주인공이 갈 수 있는 범위 안인가 (경계선은 보지 않고 자리만 본다)
func can_be(p: Vector2) -> bool:
	return _in_loop(terrain.walk, p.x, p.y)

# 발밑의 땅 (#42): 발소리를 고를 때 쓴다. 땅의 셰이더가 칠하는 것과 같은 그림을 읽는다
func ground_kind(p: Vector3) -> String:
	if in_hall(p.x, p.z): return "path"
	if deck_y(p.x, p.z) > height(p.x, p.z): return "wood"
	if wade_depth(p) > 0.03: return "water"
	if indoors(p.x, p.z): return "path"
	if season == "winter": return "snow"
	var sp := _splat_at(p.x, p.z)
	if maxf(sp.r, sp.b) > 0.4: return "gravel"
	var g := farm._at(p.x, p.z)
	if maxf(g.r, g.g) > 0.6 or yard_grass(p.x, p.z) < 0.35: return "path"
	return "grass"

# 몸이 잠긴 깊이(m). 널 위와 땅에서는 0이다
func wade_depth(p: Vector3) -> float:
	return maxf(maxf(-p.y, 0.0), brook_y(p.x, p.z) - p.y)

# 개울의 물의 높이. 물줄기 밖이면 -INF다. 물줄기의 점은 z를 따라 1 m마다 있다 (bake.py)
func brook_y(x: float, z: float) -> float:
	var pts: Array = terrain.get("stream", [])
	if pts.size() < 2: return -INF
	var t := z - float(pts[0][1])
	if t < 0.0 or t > pts.size() - 1.001: return -INF
	var i := int(t)
	var a: Array = pts[i]
	var b: Array = pts[i + 1]
	var k := t - i
	if absf(x - lerpf(a[0], b[0], k)) > lerpf(a[3], b[3], k) * 1.25: return -INF
	return lerpf(a[2], b[2], k)

# pos 가까이(1.5 m 안)의 테두리 선
func near_bounds(pos: Vector2) -> Array:
	return _bound_cells.get(Vector2i(floori(pos.x / BOUND_CELL), floori(pos.y / BOUND_CELL)), [])

# 걸을 수 있는 범위 안인가 (테두리의 다각형 안)
func in_bounds(x: float, z: float) -> bool:
	return _in_loop(terrain.boundary, x, z)

func _in_loop(loop: Array, x: float, z: float) -> bool:
	var inside := false
	var j := loop.size() - 1
	for i in loop.size():
		var a: Array = loop[i]
		var b: Array = loop[j]
		if (a[1] > z) != (b[1] > z) and x < (b[0] - a[0]) * (z - a[1]) / (b[1] - a[1]) + a[0]:
			inside = not inside
		j = i
	return inside

# 몸의 가운데가 p에 있어도 되는가: 범위 안이고, 막는 선에서 r 넘게 떨어져 있다
func can_stand(p: Vector2, r: float) -> bool:
	if not _in_loop(terrain.walk, p.x, p.y): return false
	if r <= 0.0: return true
	for o in obstacles + near_walk(p):
		var nr := _nearest(o, p)
		if nr[2] or (nr[0] as Vector2).distance_to(p) < nr[1] + r: return false
	return true

# 장애물에서 pos에 가장 가까운 점, 그 점에서 몸의 가운데가 떨어져야 하는 거리(몸의 반지름은 빼고),
# pos가 장애물 속에 있는지
func _nearest(o: Dictionary, pos: Vector2) -> Array:
	if o.has("box"):
		var l := to_house(pos.x, pos.y) - (o.c as Vector2)
		var h: Vector2 = o.h
		var q := Vector2(clampf(l.x, -h.x, h.x), clampf(l.y, -h.y, h.y))
		var inside := absf(l.x) < h.x and absf(l.y) < h.y
		if inside: # 가장 가까운 벽으로
			if h.x - absf(l.x) < h.y - absf(l.y): q.x = signf(l.x) * h.x
			else: q.y = signf(l.y) * h.y
		q += o.c
		return [from_house(q.x, q.y), 0.0, inside]
	if o.has("seg"):
		var a: Vector2 = o.a
		var ab: Vector2 = o.b - a
		var l2 := ab.length_squared()
		var t := clampf((pos - a).dot(ab) / l2, 0.0, 1.0) if l2 > 1e-9 else 0.0
		return [a + ab * t, o.r, false]
	return [Vector2(o.x, o.z), o.r, false]
