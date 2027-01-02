extends Node
# 시험용 실행기 (game/tests/). 명령줄에 --test=... 가 있을 때만 붙는다. 게임에는 영향이 없다.
#   --test=shots  --out=폴더        정해 둔 장면의 그림을 저장한다
#   --test=frames --out=폴더 --clip=walk|run  움직이는 그림의 프레임을 저장한다
#   --test=motion --out=파일.json   그리지 않고 고정된 시간 간격으로 걷고 뛰어서 발 미끄러짐 등을 잰다
#   --test=touch  --out=폴더        화면 터치를 흉내 내서 조작이 되는지 본다
#   --test=perf   --out=파일.json   장면마다 그리는 물체, draw call, 삼각형의 수를 잰다 (무엇이 무거운지 찾는다)
#   --test=shore-run --out=폴더     게임처럼 물가를 향해 뛰면서 프레임과 카메라의 자리를 저장한다 (물에 비친 그림의 떨림을 본다)
#                                   엔진에 --fixed-fps 30을 주면 물결의 시간(TIME)도 프레임마다 1/30초씩 흐른다
#   --test=review --out=폴더        점검 구조(tools/review.py)의 그림: 엽서 장면과 움직이는 구간을, 화질과 날씨마다
#                                   그림과 가림 그림(겉면의 종류를 색으로 칠한 그림)으로 저장한다. --fixed-fps 30과 함께 쓴다
#   --test=bench --out=폴더 [--seg=1.0]  폰의 "재기"(scripts/bench.gd)를 자리마다 seg초씩 돌리고, 결과 창과 "사진" 버튼으로
#                                   저장한 그림을 확인한다
#   --ui=0                          조작 버튼과 글자를 숨기고 그린다

var main
var args := {}

# 원해의 시험이 시작하는 트인 바다: 어느 쪽으로도 550 m쯤은 섬과 어장의 끝에 닿지 않는다
const OPEN_SEA := Vector2(420.0, -330.0)

func _ready() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--") and a.contains("="):
			var kv := a.substr(2).split("=", true, 1)
			args[kv[0]] = kv[1]
	Engine.max_fps = 0
	main.pace_fps = 0 # 1초마다 30 fps 제한을 다시 거는 처리(main._reapply_pace)를 끈다
	main.paused = true
	# 가끔 부는 바람은 시험에서 저절로 불지 않는다: 그림이 돌릴 때마다 달라지지 않게, 바람을 보는 구간에서만 일으킨다
	main.world.gust_wait = INF
	main.world.gust_rng.seed = 32

	if args.has("quality"):
		while Settings.level != args.quality: Settings.next_level()
		main._apply_quality()
	if args.has("model") and args.model == "lod": main._on_model()
	# --ssao=0, --glow=0, --fxaa=0: 화면 효과를 하나씩 끄고 무엇이 깜박이는지 본다
	if args.get("ui", "") == "0" or args.get("test", "") == "review": _hide_ui()
	if args.has("ssao"): main.world.env.ssao_enabled = args.ssao == "1"
	# --ssaoq=품질,흐림: 구석 그늘을 셈하는 촘촘함(0~4, 처음 값 2)과 흐리는 횟수(처음 값 2)를 바꿔 견준다 (#26)
	if args.has("ssaoq"):
		var sq: PackedStringArray = str(args["ssaoq"]).split(",")
		RenderingServer.environment_set_ssao_quality(int(sq[0]) as RenderingServer.EnvironmentSSAOQuality, true, 0.5, int(sq[1]), 50.0, 300.0)
	if args.get("sss", "") == "0": # 살의 빛 번짐을 끈다 (#26)
		main.hero.set_sss(false)
		for mi in main.world.people.find_children("*", "MeshInstance3D", true, false):
			for k in mi.get_surface_override_material_count():
				for m in [mi.get_active_material(k), mi.material_override]:
					if m is BaseMaterial3D: m.subsurf_scatter_enabled = false
	if args.get("glow", "") == "0": main.world.env.glow_enabled = false
	# --aniso=0~4: 비스듬히 본 텍스처를 몇 번까지 더 읽는지 (0은 1번, 처음 값 2는 4번) (#26)
	if args.has("aniso"): get_viewport().anisotropic_filtering_level = int(args.aniso) as Viewport.AnisotropicFiltering
	if args.get("fxaa", "") == "0": get_viewport().screen_space_aa = Viewport.SCREEN_SPACE_AA_DISABLED
	if args.get("fxaa", "") == "smaa": get_viewport().screen_space_aa = Viewport.SCREEN_SPACE_AA_SMAA
	if args.has("near"): main.camera.near = float(args.near)
	# --hoff=m, --voff=m: 카메라를 옆과 위로 비켜서, 주인공을 화면의 한쪽에 두고 글이 놓일 자리를 비운다 (화면의 시안, #98)
	if args.has("hoff"): main.camera.h_offset = float(args.hoff)
	if args.has("voff"): main.camera.v_offset = float(args.voff)
	if args.has("follow"): main.follow_rate = float(args.follow) # 카메라가 몸을 메우는 빠르기, -1이면 몸을 그대로 따라간다 (#27)
	# --scale=0.6: 3D를 그리는 해상도의 비율을 정한다 (폰의 자동 화질이 낮춘 해상도를 흉내 낸다)
	if args.has("scale"):
		main.render_scale = float(args.scale)
		main._set_scale(main.render_scale)
	if args.has("outfit") and args.outfit == "bare": main._on_outfit()
	# --hide=묶음,묶음: world.perf_groups의 묶음을 숨긴다 (예: interior로 실내의 빛을 끈 그림과 견준다)
	for g in String(args.get("hide", "")).split(",", false):
		for n in main.world.perf_groups.get(g, []): n.visible = false
	# --fog=0: 안개를 끄고 먼 산의 색을 본다. --fog=값: 안개의 짙기를 바꿔 본다.
	if args.has("softq"): RenderingServer.directional_soft_shadow_filter_set_quality(int(args.softq)) # 해의 그림자를 거르는 표본의 수 (0이면 거르지 않음)
	if args.get("fog", "") == "0": main.world.env.fog_enabled = false
	elif args.has("fog"): main.world.env.fog_density = float(args.fog)
	if args.has("aerial"): main.world.env.fog_aerial_perspective = float(args.aerial)
	# --mood=분위기 (world.gd의 MOODS: sun, cloud)
	# --season=winter: 계절 (#33)
	if args.has("season"): main.world.set_season(args.season)
	if args.has("mood"):
		main.world.apply_mood(str(args.mood))
		main._mood_label()
	# --time=evening: 시각 (#37, Daylight.ORDER). --clock=21.5: 시각을 그 시로 멈춘다
	if args.has("time"): _set_time(str(args.time))
	if args.get("torch", "1") == "0": # 횃불이 없는 마당과 견준다 (#39)
		for l in main.world.dusk.torches + main.world.dusk.flames: l.layers = 0
		for l in main.world.dusk.torches: l.light_cull_mask = 0
	if args.has("clock"): _set_clock(float(args.clock))
	# --mirror=1: 물을 거울로 그린다(비친 그림만 본다).
	if args.get("mirror", "") == "1": main.world.water_mat.set_shader_parameter("debug_mirror", 1.0)
	# --wparam=이름:값,이름:값: 물의 셰이더 값을 바꿔서 무엇이 깜박이는지 하나씩 끄고 잰다 (#27)
	for kv in String(args.get("wparam", "")).split(",", false):
		var pv: PackedStringArray = kv.split(":")
		main.world.water_mat.set_shader_parameter(pv[0], float(pv[1]))
	# --rfor=0: 숲을 물에 비치지 않게 한다. --rscale=값: 반사 그림의 해상도 비율 (#27에서 깜박임의 원인을 가른다)
	if args.get("rfor", "") == "0":
		for n in main.world.perf_groups.get("forest", []): n.layers &= ~main.world.REFLECT_LAYER
	if args.has("heavyshadow"): # 시험용: 주인공의 그림자를 원본으로 드리운다
		main.hero.light_shadow = false
		main.hero.rigs.clear()
		main.hero.use_rig("outfit", "full")
	if args.has("rscale"): main.world.refl_scale = float(args.rscale)
	# --rwf=0: 폭포와 물보라를 물에 비치지 않게 한다 (#27에서 깜박임의 원인을 가른다)
	if args.get("rwf", "") == "0":
		main.world.terrain_refl_mat.set_shader_parameter("wf", Vector4(0.0, 0.0, 0.0, -1.0))
		for n in main.world.perf_groups.get("water", []):
			if n is MeshInstance3D and (n as MeshInstance3D).mesh is QuadMesh: n.layers &= ~main.world.REFLECT_LAYER
	# --tparam=이름:값,이름:값: 땅의 셰이더 값을 바꾼다 (#31)
	for kv in String(args.get("tparam", "")).split(",", false):
		var tv: PackedStringArray = kv.split(":")
		for m: ShaderMaterial in [main.world.terrain_mat, main.world.terrain_far_mat]: m.set_shader_parameter(tv[0], float(tv[1]))
	# --night=별:달:오로라: 밤하늘의 세 가지에 곱하는 값 (#41)
	if args.has("night"):
		var nv := str(args.night).split(":")
		main.world.night_test = Vector3(float(nv[0]), float(nv[1]), float(nv[2]))
	# --sparam=이름:값,이름:값: 하늘의 셰이더 값을 바꾼다 (#29)
	for kv in String(args.get("sparam", "")).split(",", false):
		var sv: PackedStringArray = kv.split(":")
		main.world.sky_mat.set_shader_parameter(sv[0], float(sv[1]))
	# --leaf=이름:값,이름:값: 가까운 나무의 잎의 셰이더 값을 바꾼다 (#28)
	for kv in String(args.get("leaf", "")).split(",", false):
		var lv: PackedStringArray = kv.split(":")
		for m: ShaderMaterial in main.world.leaf_mats: m.set_shader_parameter(lv[0], float(lv[1]))
	# --fparam=이름:값,이름:값: 숲(멀리서 쓰는 그림)의 셰이더 값을 바꾼다 (#27, #28)
	for kv in String(args.get("fparam", "")).split(",", false):
		var fv: PackedStringArray = kv.split(":")
		main.world.forest_mat.set_shader_parameter(fv[0], float(fv[1]))
	if args.has("glod"):
		var g: PackedStringArray = str(args.glod).split(",")
		main.world.GRASS_LOD0 = float(g[0])
		main.world.GRASS_LOD1 = float(g[1])
		main.world.GRASS_FAR_K = float(g[2])
	if args.has("fogc"):
		var c: PackedStringArray = str(args.fogc).split(",")
		main.world.env.fog_light_color = Color(float(c[0]), float(c[1]), float(c[2]))
	# --grass=0: 풀을 숨겨서 신발처럼 풀에 가려지는 곳의 재질을 본다
	if args.get("grass", "") == "0":
		main.world.grass_base.fill(0) # 카메라가 움직여 풀을 다시 고를 때에도 돌아오지 않게 한다
		main.world.grass_counts.fill(0)
		for c in main.world.grass_chunks: c.visible = false
	# 없는 시험의 이름이면 바로 끝낸다. 화면 없이 돌면 아래에서 그려지기를 기다리다가 끝나지 않는다: 없앤 시험(ride)을 부르던 APK 빌드가
	# 40분의 한도까지 붙잡혀 있었다
	var test := String(args.get("test", ""))
	if test != "camera" and not has_method("_" + test.replace("-", "_")):
		print("::error::'%s'라는 시험이 없음" % test)
		get_tree().quit(2)
		return
	# 노이즈 그림이 다 만들어질 때까지 기다린다 (화면 없이 도는 동작 시험은 그리지 않으므로 기다리지 않는다)
	if not (args.get("test", "") == "bench" and args.has("pace")) and not args.get("test", "") in ["title", "ring", "pause", "calendar", "tips", "boot", "plant", "keep", "motion", "camera", "animals", "people", "use", "interact", "talk", "lines", "voice", "pads", "row", "fish", "sail", "flock", "seaboat", "seapace", "ram", "auto", "seatrip", "weather", "bakecrew", "crew", "escape", "sound", "soles", "waterview", "hitch", "pace", "minimap", "mapui", "walkto", "debugui"]:
		for i in 30: await RenderingServer.frame_post_draw
	match args.get("test", ""):
		"shots": await _shots()
		"day": await _day()
		"tones": await _tones()
		"frames": await _frames()
		"motion": _motion()
		"escape": _escape()
		"animals": _animals()
		"people": _people()
		"use": _use()
		"interact": _interact()
		"talk": _talk()
		"lines": _lines()
		"voice": await _voice()
		"pads": _pads()
		"talkfilm": await _talkfilm()
		"row": _row()
		"fish": _fish()
		"usefilm": await _usefilm()
		"rowfilm": await _rowfilm()
		"fishfilm": await _fishfilm()
		"seafilm": await _seafilm()
		"seaboat": _seaboat()
		"seapace": _seapace()
		"auto": await _auto()
		"ram": _ram()
		"sail": _sail()
		"flock": _flock()
		"seamem": await _seamem()
		"bakecrew": _bakecrew()
		"crew": _crew()
		"seatrip": await _seatrip()
		"weather": _weather()
		"film": await _film()
		"face": await _face()
		"camera": _camera_sway()
		"touch": await _touch()
		"perf": await _perf()
		"cost": await _cost()
		"shore-run": await _shore_run()
		"review": await _review()
		"bench": await _bench()
		"hitch": _hitch()
		"pace": _pace()
		"sound": await _sound()
		"soles": _soles()
		"waterview": _waterview()
		"minimap": _minimap()
		"mapui": await _mapui()
		"walkto": await _walkto()
		"mapfilm": await _mapfilm()
		"debugui": await _debugui()
		"uifilm": await _uifilm()
		"title": await _title()
		"ring": _ring()
		"pause": await _pause()
		"calendar": await _calendar()
		"datefilm": await _datefilm()
		"tips": _tips()
		"tipsfilm": await _tipsfilm()
		"pausefilm": await _pausefilm()
		"firsttime": await _firsttime()
		"titlefilm": await _titlefilm()
		"boot": _boot()
		"plant": _plant()
		"keep": _keep()
		"runin": await _runin()
	get_tree().quit()

func _stick(x: float, y: float, m: float) -> Dictionary:
	return {"x": x, "y": y, "m": m, "run": m > PlayerInput.RUN_AT}

const IDLE := {"x": 0.0, "y": 0.0, "m": 0.0, "run": false}

# --sub=2이면 한 걸음을 둘로 쪼개서, 같은 시간을 두 배의 장수(60장)로 돈다: 원해는 60장으로 그린다 (main.gd의 PACE_SEA)
func _step(dt: float, stick: Dictionary) -> void:
	main.input.override = stick
	var sub := int(args.get("sub", "1"))
	for i in sub: main.step(dt / sub)
	main.input.override = null

func _draw_frame(dt: float, stick: Dictionary) -> void:
	_step(dt, stick)
	await RenderingServer.frame_post_draw

func _save(path: String) -> void:
	get_viewport().get_texture().get_image().save_png(path)
	# --refl=1: 물의 셰이더가 읽는 비친 그림도 함께 저장한다 (비친 모양의 구멍이나 빠진 물체를 찾을 때)
	if args.get("refl", "") == "1":
		var ri: Image = main.world.refl_vp.get_texture().get_image()
		ri.convert(Image.FORMAT_RGBAF)
		ri.linear_to_srgb()
		ri.save_png(path.replace(".png", "-refl.png"))
	print("saved ", path)

func _set_cam(yaw: float, pitch: float, dist: float) -> void:
	main.cam.yaw = yaw
	main.cam.pitch = pitch
	main.cam.dist = dist
	main._update_camera(0.0, true)

# 정해 둔 장면의 목록: 이름, 주인공의 자리와 방향, 카메라(yaw, pitch, 거리), 조이스틱, 미리 움직이는 시간,
# (발을 겨누는 카메라). _shots와 점검 구조(_review)가 함께 쓴다.
func _view_list() -> Array:
	# 처음 자리(마당)와 처음 화면의 방향 (pipeline/terrain/bake.py가 정한다)
	var st: Dictionary = main.world.terrain.start
	var S := Vector3(st.pos[0], 0, st.pos[1])
	var hy: float = st.hero_yaw
	var cy: float = st.cam_yaw
	var views := [
		# 이름, 주인공의 자리와 방향, 카메라(yaw, pitch, 거리), 조이스틱, 미리 움직이는 시간
		# 처음 화면: 마당에서 피요르드를 따라 동남동을 본다. wall은 건너편 벽과 폭포를 정면으로 본다(옛 처음 화면).
		["play", S, hy, [cy, 0.14, 4.2], IDLE, 1.0],
		["wall", S, hy - 0.54, [cy - 0.54, 0.22, 4.2], IDLE, 1.0],
		["close", S, 0.4, [0.3, 0.12, 2.6], IDLE, 1.0],
		["back", S, 0.4, [0.3 + PI, 0.12, 2.6], IDLE, 1.0],
		["wide", S, hy, [cy, 0.32, 9.0], IDLE, 1.0],
		["walk", Vector3(-20, 0, -6), 1.2, [2.4, 0.2, 4.2], _stick(0, -1, 0.5), 2.0],
		["run", Vector3(-12, 0, -8), 0.6, [3.6, 0.18, 4.6], _stick(0, -1, 1.0), 2.0],
		["low", S, -2.4, [0.7, 0.04, 5.0], IDLE, 1.0],
		# 옷의 결과 재질을 보는 가까운 그림 (게임에서 카메라를 가장 당긴 거리)
		["near", S, 0.4, [0.2, 0.1, 2.0], IDLE, 1.0],
		["near-back", S, 0.4, [0.2 + PI, 0.1, 2.0], IDLE, 1.0],
		["near-run", Vector3(-12, 0, -8), 0.6, [3.6, 0.1, 2.0], _stick(0, -1, 1.0), 2.0],
		# 신발을 보는 시험용 그림. 게임의 카메라는 발까지 내려다보지 않으므로, 마지막 칸(몸의 방향에 더한 yaw, pitch,
		# 거리)으로 발목 높이를 겨눈다. 풀에 가려지므로 --grass=0과 함께 쓴다.
		["feet", S, 0.4, [0.3, 0.12, 2.6], IDLE, 1.0, [0.5, 0.3, 0.9]],
		["feet-side", S, 0.4, [0.3, 0.12, 2.6], IDLE, 1.0, [1.57, 0.15, 0.9]],
		["feet-run", Vector3(-12, 0, -8), 0.6, [3.6, 0.1, 2.0], _stick(0, -1, 1.0), 2.0, [1.3, 0.2, 1.2]],
		# 피요르드: 물가에서 건너편 벽, 자갈 해변을 따라, 비탈을 오르는 발, 동쪽의 개울 골짜기, 서쪽의 곶,
		# 집 뒤의 숲 비탈, 위에서 내려다본 마당, 집 쪽
		["fjord", Vector3(-3, 0, 24), 0.0, [PI, 0.12, 5.0], IDLE, 1.0],
		["waterline", Vector3(-3, 0, 28), 0.0, [PI, 0.42, 4.5], IDLE, 1.0], # 물가에서 내려다본 얕은 물과 잔물결
		["waterline-side", Vector3(-3, 0, 28), 0.9, [PI + 0.9, 0.3, 4.5], IDLE, 1.0],
		["shore", Vector3(10, 0, 26), 1.3, [1.3 + PI + 0.9, 0.16, 5.0], IDLE, 1.0],
		["slope", Vector3(33.5, 0, 7.7), -2.618, [-2.618 + PI / 2.0, 0.1, 3.0], IDLE, 1.0],
		["slope-feet", Vector3(33.5, 0, 7.7), -2.618, [-2.618 + PI / 2.0, 0.1, 3.0], IDLE, 1.0, [PI / 2.0, 0.12, 1.1]],
		# 비탈을 오르고 내리며 걷는 발 (동작 시험의 slope-up, slope-down과 같은 길). --grass=0과 함께 쓴다.
		["slope-up-feet", Vector3(36.5, 0, 12.9), -2.618, [-2.618 + PI, 0.12, 4.2], _stick(0, -1, 0.5), 1.6, [PI / 2.0, 0.1, 1.6]],
		["slope-down-feet", Vector3(30.6, 0, 2.6), 0.5236, [0.5236 + PI, 0.12, 4.2], _stick(0, -1, 0.5), 1.6, [PI / 2.0, 0.1, 1.6]],
		["east", Vector3(34, 0, 2), PI / 2.0, [-PI / 2.0, 0.16, 5.0], IDLE, 1.0],
		["west", Vector3(-36, 0, 12), -0.93, [-0.93 + PI, 0.16, 5.0], IDLE, 1.0],
		["cape", Vector3(-50, 0, 24), -1.0, [-1.0 + PI, 0.12, 5.0], IDLE, 1.0], # 서쪽 곶의 바위 덩어리를 가까이서 (#30)
		["ridge", Vector3(-44, 0, -2), -1.5708, [-1.5708 + PI, 0.1, 5.0], IDLE, 1.0], # 마당 서쪽의 바위 등성이, 가파른 벽의 바위 판 (#30)
		["forest", Vector3(6, 0, -26), PI, [0.0, 0.2, 5.0], IDLE, 1.0],
		# 울타리와 길 (#18): 물가의 문으로 내려가는 길, 울타리를 가까이에서 옆으로, 텃밭의 모서리, 위에서 본 마당, 풀밭의 문
		["gate", Vector3(5.6, 0, 11.5), 0.12, [PI + 0.12, 0.16, 4.2], IDLE, 1.0],
		["fence-close", Vector3(-6, 0, 15.2), 1.35, [1.35 + PI + 0.75, 0.10, 2.8], IDLE, 1.0],
		["fence-side", Vector3(22, 0, 12), 0.6, [0.6 + PI, 0.14, 4.2], IDLE, 1.0],
		["garden", Vector3(-8.5, 0, -3.5), -1.1, [-1.1 + PI, 0.2, 4.2], IDLE, 1.0],
		["path-yard", Vector3(-3.2, 0, -5.5), 0.55, [0.55 + PI, 0.24, 5.0], IDLE, 1.0],
		["pasture-gate", Vector3(-9.6, 0, -23), PI - 0.35, [-0.35, 0.16, 4.2], IDLE, 1.0],
		# 개울과 다리, 밭 (#19)
		["stream-gate", Vector3(37.0, 0, -6.6), 1.75, [1.75 + PI + 0.12, 0.14, 4.6], IDLE, 1.0],
		["bridge", Vector3(50.5, 0, -9.6), 1.78, [1.78 + PI - 0.35, 0.18, 4.6], IDLE, 1.0],
		["bridge-side", Vector3(59.0, 0, -11.4), 0.3, [0.3 + PI - 0.9, 0.22, 4.6], IDLE, 1.0],
		["field-in", Vector3(71.5, 0, -15.6), 2.3, [2.3 + PI, 0.16, 4.6], IDLE, 1.0],
		["barley", Vector3(104.0, 0, -27.0), 1.2, [1.2 + PI + 0.3, 0.12, 3.8], IDLE, 1.0],
		["oats", Vector3(150.0, 0, -40.0), -1.45, [-1.45 + PI, 0.14, 4.2], IDLE, 1.0],
		["field-home", Vector3(120.0, 0, -32.0), -1.60, [-1.60 + PI - 0.1, 0.10, 4.6], _stick(0, -1, 0.5), 1.0],
		["garden", Vector3(-11.6, 0, -4.2), -0.70, [-0.70 + PI, 0.24, 4.4], IDLE, 1.0],
		["garden-in", Vector3(-14.0, 0, 0.9), -1.35, [-1.35 + PI, 0.20, 3.4], IDLE, 1.0],
		["hay", Vector3(-31.5, 0, -19.6), -2.0, [-2.0 + PI, 0.12, 4.6], IDLE, 1.0],
		["well", Vector3(5.4, 0, -3.2), 2.0, [2.0 + PI - 0.45, 0.24, 3.4], IDLE, 1.0],
		["woodpile", Vector3(12.6, 0, -12.0), -2.0, [-2.0 + PI + 0.25, 0.16, 2.8], IDLE, 1.0],
		["storehouse", Vector3(10.6, 0, -21.8), 1.3, [1.3 + PI + 0.12, 0.12, 4.6], IDLE, 1.0],
		# 식료품 창고의 안 (#20): 문으로 들어서며, 안에서 뒤벽 쪽으로, 천장을 올려다보며, 안에서 문 쪽으로
		["larder-door", Vector3(11.4, 0, -19.0), PI / 2.0, [-PI / 2.0 + 0.10, 0.10, 3.6], IDLE, 1.0],
		["larder-in", Vector3(15.6, 0, -19.0), PI / 2.0, [-PI / 2.0 + 0.06, 0.05, 3.2], IDLE, 1.0],
		["larder-hams", Vector3(16.6, 0, -18.7), PI / 2.0 + 0.5, [-PI / 2.0 + 0.55, -0.18, 2.6], IDLE, 1.0],
		["larder-out", Vector3(17.6, 0, -19.0), -PI / 2.0, [PI / 2.0 + 0.1, 0.10, 3.0], IDLE, 1.0],
		["store-back", Vector3(22.5, 0, -12.8), -2.6, [-2.6 + PI, 0.12, 5.0], IDLE, 1.0],
		["pigsty", Vector3(-18.6, 0, -11.2), -1.9, [-1.9 + PI, 0.20, 4.6], IDLE, 1.0],
		["pigsty-in", Vector3(-21.4, 0, -11.6), -2.2, [-2.2 + PI - 0.2, 0.18, 3.6], IDLE, 1.0],
		# 해변 (#21): 선착장으로 내려가는 길, 선착장 위에서 본 피요르드, 옆에서 본 배, 덕장, 훈제막, 물 위에서 본 농장
		["jetty", Vector3(6.6, 0, 24.2), 0.03, [PI + 0.03 - 0.22, 0.16, 4.6], IDLE, 1.0],
		["jetty-end", Vector3(6.9, 0, 37.6), 0.35, [0.35 + PI, 0.12, 4.2], IDLE, 1.0],
		["jetty-side", Vector3(13.5, 0, 28.6), -0.75, [-0.75 + PI + 0.1, 0.18, 4.2], IDLE, 1.0],
		["boat", Vector3(7.2, 0, 33.6), 0.95, [0.95 + PI - 0.35, 0.30, 3.6], IDLE, 1.0],
		["racks", Vector3(-7.4, 0, 21.6), -0.95, [-0.95 + PI, 0.12, 4.4], IDLE, 1.0],
		["racks-close", Vector3(-3.0, 0, 25.0), -2.6, [-2.6 + PI + 0.4, 0.08, 2.6], IDLE, 1.0],
		["barrels", Vector3(5.9, 0, 23.6), -0.55, [-0.55 + PI - 0.2, 0.22, 3.2], IDLE, 1.0],
		["smokehouse", Vector3(15.4, 0, 3.6), 0.42, [0.42 + PI, 0.14, 4.4], IDLE, 1.0],
		["beach-wide", Vector3(-17.0, 0, 27.4), 1.42, [1.42 + PI, 0.18, 6.0], IDLE, 1.0],
		["boat-low", Vector3(12.6, 0, 29.2), -0.55, [-0.55 + PI + 0.35, 0.05, 3.0], IDLE, 1.0],
		["jetty-back", Vector3(7.0, 0, 37.8), PI, [0.0, 0.14, 5.0], IDLE, 1.0],
		# 수련장 (#22): 길에서 본 모습, 활을 쏘는 자리, 말뚝 앞
		["training", Vector3(17.6, 0, -4.6), 2.35, [2.35 + PI, 0.16, 5.0], IDLE, 1.0],
		["archery", Vector3(21.0, 0, -8.6), 1.72, [1.72 + PI - 0.12, 0.10, 3.6], IDLE, 1.0],
		["pell", Vector3(23.6, 0, -8.2), 2.75, [2.75 + PI - 0.35, 0.16, 3.2], IDLE, 1.0],
		["yard-wide", Vector3(16.0, 0, 4.0), 2.6, [2.6 + PI, 0.20, 8.0], IDLE, 1.0],
		# 돼지우리와 방목지 (#23): 우리의 문 앞, 우리 옆, 방목지의 문 안쪽, 양 가까이, 문 밖에서 본 방목지
		["sty", Vector3(-18.6, 0, -13.2), -PI / 2.0, [PI / 2.0 - 0.1, 0.24, 4.2], IDLE, 1.0],
		["sty-near", Vector3(-24.8, 0, -9.0), PI, [0.15, 0.30, 3.0], IDLE, 1.0],
		["pasture", Vector3(-2.6, 0, -33.4), 2.0, [2.0 + PI, 0.12, 5.0], IDLE, 1.0],
		["sheep", Vector3(4.4, 0, -33.6), 2.7, [2.7 + PI - 0.35, 0.16, 3.4], IDLE, 1.0],
		["pasture-far", Vector3(-7.0, 0, -28.0), 2.5, [2.5 + PI, 0.16, 6.0], IDLE, 1.0],
		["gate-back", Vector3(7.0, 0, 22.5), PI, [0.0, 0.14, 4.6], IDLE, 1.0],
		["overview", S, hy, [cy, 0.95, 9.0], IDLE, 1.0],
		# 올려다보기: 처음 자리에서 고개를 들어 건너편 벽의 꼭대기와 하늘을 본다. 피요르드를 따라 동쪽과 서쪽을 본다.
		["sky-up", S, hy, [cy - 0.54, -0.55, 4.2], IDLE, 1.0],
		["sky-up-max", S, hy, [cy - 0.54, -0.78, 4.2], IDLE, 1.0],
		["along-east", S, hy, [cy, 0.05, 4.2], IDLE, 1.0],
		["along-west", S, hy, [cy - 1.44, 0.05, 4.2], IDLE, 1.0],
		["level", S, hy, [cy - 0.54, 0.04, 4.2], IDLE, 1.0],
		["toward-house", S, 2.48, [2.48 + PI, 0.2, 5.0], IDLE, 1.0],
		["smoke", Vector3(3.6, 0, 4.0), PI + 0.15, [0.15, -0.16, 5.0], IDLE, 1.0], # 지붕의 연기 (#32)
		# 집 쪽의 벽: 마당에서 북쪽으로 고개를 들어 개울의 골과 걸린 골짜기의 입구를 본다
		["north-up", S, 0.0, [0.0, -0.6, 4.2], IDLE, 1.0],
	]
	views.append_array(_house_views())
	# --at=이름:x:z:몸의 방향:카메라 yaw:pitch:거리,...: 폰의 사진과 같은 자리를 그때그때 만들어 굽는다 (--views에 이름을 적는다)
	for a in str(args.get("at", "")).split(",", false):
		var f: PackedStringArray = a.split(":")
		if f.size() < 7: continue
		views.append([f[0], Vector3(float(f[1]), 0, float(f[2])), float(f[3]), [float(f[4]), float(f[5]), float(f[6])], IDLE, 1.0])
	return views

func _tvar(tv: String, base: String) -> void:
	var f := tv.split(";", false)
	var old := {}
	var mats: Array = [main.world.terrain_mat, main.world.terrain_far_mat]
	for kv in f.slice(1):
		var x := kv.split("=")
		for i in mats.size():
			old[[i, x[0]]] = mats[i].get_shader_parameter(x[0])
			mats[i].set_shader_parameter(x[0], float(x[1]))
	for i in 2:
		_step(0.0001, IDLE)
		await RenderingServer.frame_post_draw
	_save(base + "-" + f[0] + ".png")
	for k in old: mats[k[0]].set_shader_parameter(k[1], old[k])

# 장면의 자리에 주인공과 카메라를 놓고, 정한 시간만큼 움직인 뒤 그림이 자리를 잡을 때까지 그린다
# 주인공을 서 있는 처음 상태로 되돌린다. place()는 자리와 방향만 옮기고 빠르기와 걸음의 상태는 남겨서,
# 앞에 어떤 장면이나 구간을 구웠는지에 따라 주인공과 카메라의 자리가 달라졌다 (#27에서 찾음: 0.44 m).
func _reset_hero() -> void:
	var h = main.hero
	h.speed = 0.0
	h.state = "idle"
	h.w = {"idle": 1.0, "walk": 0.0, "run": 0.0}
	h.phase = 0.0
	h.moving = ""
	h.stop_wait = 0.0
	h.lock = null
	for k in h.rigs: h.rigs[k].idle_time = 0.0

func _pose_view(v: Array) -> void:
	_reset_hero()
	main.hero.place(v[1].x, v[1].z, v[2])
	_set_cam(v[3][0], v[3][1], v[3][2])
	var t := 0.0
	while t < v[5]:
		# 카메라가 주인공의 뒤를 따라가도록 조이스틱의 위를 몸의 방향으로 둔다
		# 집의 장면에서 움직일 때는 카메라를 몸 바로 뒤에 두어서 곧게 걷게 하고, 찍을 때 정한 방향으로 돌린다
		if v.size() > 7: main.cam.yaw = v[3][0] if v[4].m == 0.0 else main.hero.yaw + PI
		else: main.cam.yaw = v[3][0] if v[4].m == 0.0 else main.hero.yaw + PI + 0.9
		_step(1.0 / 30.0, v[4])
		t += 1.0 / 30.0
	if v.size() > 7 and v[4].m != 0.0: main.cam.yaw = main.hero.yaw + v[3][0] - v[2]
	for i in 3:
		_step(0.0001, v[4])
		if v.size() > 6 and v[6] != null: _feet_cam(v[6])
		await RenderingServer.frame_post_draw

func _shots() -> void:
	var out: String = args.get("out", "user://shots")
	DirAccess.make_dir_recursive_absolute(out)
	var st: Dictionary = main.world.terrain.start
	var S := Vector3(st.pos[0], 0, st.pos[1])
	var hy: float = st.hero_yaw
	var cy: float = st.cam_yaw
	var only: String = args.get("only", "")
	for v in _view_list():
		if only != "" and not only.split(",").has(v[0]): continue
		await _pose_view(v)
		_save(out.path_join(v[0] + ".png"))
		# --tvars=이름;값이름=값;…|이름2;…: 같은 장면을 땅의 셰이더 값만 바꿔 가며 굽는다 (<장면>-<이름>.png)
		for tv in String(args.get("tvars", "")).split("|", false):
			await _tvar(tv, out.path_join(v[0]))
		# --ray=x:y,…(0~1): 화면의 그 점에서 시선이 땅에 닿는 자리를 적는다
		for r in String(args.get("ray", "")).split(",", false):
			var f := r.split_floats(":")
			var px := Vector2(f[0], f[1]) * Vector2(main.get_viewport().get_visible_rect().size)
			var o: Vector3 = main.camera.project_ray_origin(px)
			var d: Vector3 = main.camera.project_ray_normal(px)
			var t := 1.0
			while t < 3000.0 and (o + d * t).y > main.world.height((o + d * t).x, (o + d * t).z): t += maxf(0.25, t * 0.004)
			var hit := o + d * t
			var e := 3.0
			var nn := Vector3(main.world.height(hit.x - e, hit.z) - main.world.height(hit.x + e, hit.z), 2.0 * e, main.world.height(hit.x, hit.z - e) - main.world.height(hit.x, hit.z + e)).normalized()
			print("ray ", v[0], " ", r, " 자리 ", hit.snapped(Vector3.ONE * 0.1), " 거리 ", snappedf(t, 0.1), " 기울기 ", snappedf(rad_to_deg(acos(nn.y)), 0.1), "도, 시선과 면의 각 ", snappedf(90.0 - rad_to_deg(acos(clampf(absf(nn.dot(d)), 0.0, 1.0))), 0.1), "도")
		if args.has("campos"): # 카메라의 자리와 화각: 화면 밖에서 같은 장면을 셈할 때 쓴다 (#26)
			var ct: Transform3D = main.camera.global_transform
			print("campos ", v[0], " ", [ct.origin.x, ct.origin.y, ct.origin.z, ct.basis.x.x, ct.basis.x.y, ct.basis.x.z, ct.basis.y.x, ct.basis.y.y, ct.basis.y.z, ct.basis.z.x, ct.basis.z.y, ct.basis.z.z, main.camera.fov])
		if args.get("mask", "") == "1" and v[0].begins_with("house"):
			await _house_mask(out.path_join(v[0] + "-mask.png"))
	# 물 위에서 본 양안: 주인공은 마당에 두고, 카메라만 피요르드의 물 위(높이 8 m)에 띄운다. 게임에서는 갈 수 없는
	# 자리지만, 벽의 모양을 배에서 보듯 한눈에 보려고 쓴다. 이름, 카메라의 자리(지도의 x, y, 높이), 보는 곳(같은 꼴)
	var boats := [
		["boat-north", [0, -300, 8], [0, 400, 300]],
		["boat-nw", [350, -330, 8], [-450, 250, 260]],
		["boat-ne", [-350, -330, 8], [450, 250, 260]],
		["boat-south", [0, -200, 8], [0, -900, 320]],
	]
	for b in boats:
		if only != "" and not only.split(",").has(b[0]): continue
		main.hero.place(S.x, S.z, hy)
		_set_cam(cy, 0.14, 4.2)
		var p := Vector3(b[1][0], b[1][2], -b[1][1])
		var t := Vector3(b[2][0], b[2][2], -b[2][1])
		var far0: float = main.camera.far
		main.camera.far = 4000
		for i in 3:
			_step(0.0001, IDLE)
			main.camera.look_at_from_position(p, t)
			await RenderingServer.frame_post_draw
		_save(out.path_join(b[0] + ".png"))
		main.camera.far = far0

# 롱하우스의 장면. 자리와 방향을 집의 좌표(world.gd의 to_house)로 적고 세계의 좌표로 바꾼다.
# 이름, 주인공의 자리(x, y)와 방향, 카메라(집의 좌표에서의 yaw, pitch, 거리), 조이스틱, 미리 움직이는 시간
func _house_views() -> Array:
	var w = main.world
	var hv := [
		# 바깥: 앞에서 본 집과 마당, 문 앞, 박공, 앞벽을 따라 걷기, 집 뒤에서 카메라가 벽에 막히는 자리
		["house", Vector2(1.2, 9.0), 0.2, [0.25, 0.16, 9.0], IDLE, 1.0],
		["house-door", Vector2(-4.2, 5.0), PI + 0.4, [0.55, 0.12, 4.2], IDLE, 1.0],
		["house-gable", Vector2(9.9, -0.4), 1.3, [1.45, 0.14, 5.0], IDLE, 1.0],
		["house-walk", Vector2(-1.0, 4.6), PI / 2.0, [0.2, 0.18, 4.4], _stick(0, -1, 0.5), 2.0],
		["house-clip", Vector2(1.0, -5.6), PI, [0.0, 0.22, 4.2], IDLE, 1.0],
		# 드나들기: 문으로 걸어 들어가는 도중(문턱)과 들어간 뒤. 카메라가 몸 뒤를 따른다.
		["house-enter", Vector2(-4.2, 5.6), PI, [0.25, 0.18, 4.2], _stick(0, -1, 0.5), 1.9],
		["house-enter2", Vector2(-4.2, 5.6), PI, [0.25, 0.18, 4.2], _stick(0, -1, 0.5), 3.6],
		# 집 안: 화덕 쪽을 보는 넓은 칸, 문을 보는 쪽, 박공 벽에 몰린 카메라, 지붕의 뼈대, 뛰기
		["in-hall", Vector2(-2.4, 0.6), PI / 2.0, [-PI / 2.0 + 0.25, 0.18, 4.2], IDLE, 1.0],
		["in-door", Vector2(-4.0, 1.5), 0.2, [PI + 0.35, 0.16, 4.2], IDLE, 1.0],
		["in-east", Vector2(4.6, 0.2), -PI / 2.0, [PI / 2.0 - 0.2, 0.16, 4.2], IDLE, 1.0],
		["in-roof", Vector2(1.6, 1.0), PI / 2.0, [-PI / 2.0 + 0.7, 0.85, 3.6], IDLE, 1.0],
		["in-run", Vector2(-6.4, -0.95), PI / 2.0, [0.5, 0.16, 4.2], _stick(0, -1, 1.0), 1.3],
		# 가구: 뒤 벽의 두 침대(아이 침대, 부부 침대), 식탁과 긴 의자 둘, 동쪽 박공의 전리품 거치대
		["in-bed", Vector2(3.0, -0.45), PI, [0.32, 0.3, 3.2], IDLE, 1.0],
		["in-table", Vector2(4.5, 0.6), 0.0, [PI + 0.3, 0.3, 3.2], IDLE, 1.0],
		["in-loot", Vector2(5.0, -1.1), PI / 2.0, [-PI / 2.0 - 0.05, 0.1, 3.2], IDLE, 1.0],
	]
	var out := []
	for v in hv:
		var p: Vector2 = w.from_house(v[1].x, v[1].y)
		var c: Array = v[3]
		out.append([v[0], Vector3(p.x, 0, p.y), v[2] + w.house_yaw, [c[0] + w.house_yaw, c[1], c[2]], v[4], v[5], null, true])
	return out

func _feet_cam(c: Array) -> void:
	var t: Vector3 = main.hero.position + Vector3(0, 0.1, 0)
	var yaw: float = main.hero.yaw + c[0]
	var p: Vector3 = t + Vector3(sin(yaw) * cos(c[1]), sin(c[1]), cos(yaw) * cos(c[1])) * c[2]
	main.camera.look_at_from_position(p, t)

func _frames() -> void:
	var out: String = args.get("out", "user://frames")
	DirAccess.make_dir_recursive_absolute(out)
	var clip: String = args.get("clip", "walk")
	var m := 1.0 if clip == "run" else 0.5
	var n := int(args.get("n", "48"))
	# --x0, --z0: 시작 자리. 울타리와 건물이 몸을 가리지 않는 곳을 고른다
	main.hero.place(float(args.get("x0", "-35")), float(args.get("z0", "2")), PI / 2.0)
	_set_cam(1.2, 0.16, 4.4)
	var stick := _stick(0, -1, m)
	for i in 60: _step(1.0 / 30.0, stick) # 걸음이 자리를 잡을 때까지
	for i in n:
		main.cam.yaw = main.hero.yaw + PI - 1.2
		await _draw_frame(1.0 / 30.0, stick)
		_save(out.path_join("%03d.png" % i))

# 물가를 향해 뛴다: 게임과 같이 main.step으로 몸과 카메라를 움직인다. 카메라는 몸 뒤(북쪽)에서 물을 본다.
#   --n=프레임 수, --dt=한 프레임의 시간, --uneven=1: 1/30초와 1/24초를 번갈아 (폰의 24~30 fps)
#   --z0=시작 자리(게임의 z), --pitch=카메라의 높이각, --mirror=1과 함께 쓰면 비친 그림만 본다
func _shore_run() -> void:
	var out: String = args.get("out", "user://shore")
	DirAccess.make_dir_recursive_absolute(out)
	var n := int(args.get("n", "72"))
	var dt := float(args.get("dt", str(1.0 / 30.0)))
	var stick := IDLE if args.get("still", "") == "1" else _stick(0, -1, 1.0)
	if args.get("from", "") == "start":
		# --from=start: 게임을 켠 처음 자리와 처음 화면에서 서 있다가 곧바로 물가(화면 앞쪽)로 뛴다.
		# 사용자가 "시작하자마자 물가를 향해 달려가면 떨린다"고 한 장면이다 (#27)
		var st: Dictionary = main.world.terrain.start
		main.hero.place(st.pos[0], st.pos[1], st.hero_yaw)
		_set_cam(st.cam_yaw, 0.14, 4.2)
		for i in int(args.get("warm", "0")): _step(dt, stick)
	else:
		main.hero.place(float(args.get("x0", "0")), float(args.get("z0", "17.6")), 0.0)
		_set_cam(PI, float(args.get("pitch", "0.14")), float(args.get("dist", "4.2")))
		for i in int(args.get("warm", "20")): _step(dt, stick)
	# --scalewalk=1: 예전의 자동 화질처럼 1.0배에서 시작해 1초(30프레임)마다 0.05씩 0.5배까지 낮춘다
	var walk: bool = args.get("scalewalk", "") == "1"
	var rec := []
	for i in n:
		var d := dt
		if walk:
			var sc := maxf(0.5, 1.0 - 0.05 * floorf(i / 30.0))
			if absf(sc - main.render_scale) > 0.001:
				main.render_scale = sc
				main._set_scale(sc)
		if args.get("uneven", "") == "1" and i % 2 == 1: d = 1.0 / 24.0
		# --camstep=값: 주인공은 세우고 카메라만 프레임마다 그만큼(m) 주인공 쪽으로 다가가게 한다
		if args.has("camstep"): main.cam.dist -= float(args.camstep)
		# --aba=값: 카메라를 그만큼(m) 다가갔다가 되돌아오기를 되풀이한다 (같은 자리에서 그림이 같은지 본다)
		if args.has("aba"): main.cam.dist = 6.0 - (float(args.aba) if i % 2 == 1 else 0.0)
		await _draw_frame(d, stick)
		_save(out.path_join("%03d.png" % i))
		var c: Camera3D = main.camera
		var f := -c.global_transform.basis.z
		var h: Vector3 = main.hero.position
		rec.append({"i": i, "dt": d, "cam": [c.global_position.x, c.global_position.y, c.global_position.z],
			"fwd": [f.x, f.y, f.z], "hero": [h.x, h.y, h.z], "state": main.hero.state, "speed": main.hero.speed,
			"scale": main.render_scale})
	var fa := FileAccess.open(out.path_join("cams.json"), FileAccess.WRITE)
	fa.store_string(JSON.stringify(rec))
	fa.close()

# 그리지 않고 1/60초씩 넘긴다. 구간마다 걷는 빠르기와 디딘 발의 미끄러짐을 잰다.
func _motion() -> void:
	var dt := 1.0 / 60.0
	var h: Hero = main.hero
	var segs := [
		["idle", IDLE, 1.0, null], ["walk-start", _stick(0, -1, 0.5), 0.8, [0.0, 0.0, PI]],
		["walk", _stick(0, -1, 0.5), 3.0, null], ["run-start", _stick(0, -1, 1.0), 0.8, null],
		["run", _stick(0, -1, 1.0), 3.0, [0.0, 8.0, PI]], ["walk-again", _stick(0, -1, 0.5), 1.5, null],
		["stop", IDLE, 1.5, null], ["run-start2", _stick(0, -1, 1.0), 0.8, [0.0, 9.0, PI]],
		["run2", _stick(0, -1, 1.0), 2.0, null], ["run-stop", IDLE, 1.5, null],
		["circle", _stick(0.6, -0.8, 0.5), 6.0, [0.0, 0.0, 0.0]],
		# 물가: 물을 향해 뛰면 물에 들어가면서 느려지고, 무릎 위부터는 걷다가, 허리 깊이에서 선다. 물에서 다시 뭍으로 걸어 나온다
		["shore", _stick(0, -1, 1.0), 14.0, [0.0, 20.0, 0.0]],
		["shore-out", _stick(0, -1, 0.5), 9.0, [0.0, 34.5, PI]],
		# 비탈: 걸을 수 있는 곳에서 가장 가파른 줄(5.7도, 10 m)을 걸어 오르고 내린다
		["slope-start", _stick(0, -1, 0.5), 0.8, [36.5, 12.9, -2.618]], ["slope-up", _stick(0, -1, 0.5), 6.0, null],
		["slope-start2", _stick(0, -1, 0.5), 0.8, [30.6, 2.6, 0.5236]], ["slope-down", _stick(0, -1, 0.5), 6.0, null],
	]
	# 롱하우스: 박공의 벽에 비스듬히 뛰어들어 벽을 따라 미끄러지고 버팀목을 비켜 도는지, 문을 향해 걸으면 벽 앞에서
	# 서는지 본다. 몸이 벽과 버팀목에 파고든 깊이도 잰다.
	var w = main.world
	var gs: Vector2 = w.from_house(10.0, -3.4)
	var gd: Vector2 = w.from_house(-1.0, 1.0) - w.from_house(0, 0)
	var ws: Vector2 = w.from_house(-1.6, 6.0)
	var dn: Vector2 = w.from_house(0.0, -1.0) - w.from_house(0, 0) # 집의 -y (문에서 안쪽으로)
	var es: Vector2 = w.from_house(-4.2, 6.0)
	var rs: Vector2 = w.from_house(-6.5, 0.9)
	var ex: Vector2 = w.from_house(1.0, 0.0) - w.from_house(0, 0)
	segs.append(["house-slide", _stick(0, -1, 1.0), 4.0, [gs.x, gs.y, atan2(gd.x, gd.y)]])
	# 문 옆의 앞벽을 향해 걸으면 벽 앞에서 선다
	segs.append(["house-wall", _stick(0, -1, 0.5), 5.0, [ws.x, ws.y, atan2(dn.x, dn.y)]])
	# 문을 향해 걸으면 문으로 들어가서 집 안까지 걷는다
	segs.append(["house-enter", _stick(0, -1, 0.5), 6.0, [es.x, es.y, atan2(dn.x, dn.y)]])
	# 집 안에서 용마루를 따라 뛰면 화덕의 돌을 따라 비켜 가고, 박공 벽 앞에서 선다
	segs.append(["house-inside", _stick(0, -1, 1.0), 5.0, [rs.x, rs.y, atan2(ex.x, ex.y)]])
	# 침대를 향해 걸으면 침대 앞에서 서고, 식탁을 비스듬히 향해 걸으면 식탁의 가장자리를 따라 비켜 간다
	var bs: Vector2 = w.from_house(4.5, -0.2)
	var tsd: Vector2 = w.from_house(4.0, 0.5)
	var td: Vector2 = w.from_house(1.0, 1.5) - w.from_house(0, 0)
	segs.append(["house-bed", _stick(0, -1, 0.5), 3.0, [bs.x, bs.y, atan2(dn.x, dn.y)]])
	segs.append(["house-table", _stick(0, -1, 0.5), 3.0, [tsd.x, tsd.y, atan2(td.x, td.y)]])
	# 화덕과 아이 침대 사이의 통로를 따라 걸으면 막히지 않고 아이 침대 옆까지 간다
	var ks: Vector2 = w.from_house(-1.5, -1.0)
	segs.append(["house-kids", _stick(0, -1, 0.5), 3.0, [ks.x, ks.y, atan2(ex.x, ex.y)]])
	# 바자울 (#18): 물가의 문과 풀밭의 문으로 지나가고, 울타리를 정면으로 만나면 서고, 비스듬히 만나면 따라 걷는다
	segs.append(["fence-gate", _stick(0, -1, 0.5), 6.0, [6.2, 13.2, 0.04]])
	segs.append(["fence-gate-north", _stick(0, -1, 1.0), 4.0, [-7.6, -26.5, 2.84]])
	segs.append(["fence-stop", _stick(0, -1, 1.0), 3.0, [20.0, 12.0, 0.0]])
	segs.append(["fence-slide", _stick(0, -1, 1.0), 4.0, [-20.0, 13.0, 0.85]])
	# 개울 건너의 밭 (#19): 다리를 달려서 건너 밭의 문으로 들어가고, 귀리밭을 가로질러 뛰어가면 울타리 앞에서 선다
	segs.append(["fence-bridge", _stick(0, -1, 1.0), 8.5, [49.0, -9.35, 1.7815]])
	segs.append(["fence-field", _stick(0, -1, 1.0), 5.0, [155.0, -51.0, PI]])
	# 개울: 서쪽 둑에서 물을 건너 동쪽 둑으로 뛰어 올라가고, 깎인 둑(약 0.5 m)도 걸어서 오르내린다. 다리의 옆에서는 난간 앞에서 선다
	segs.append(["brook-cross", _stick(0, -1, 1.0), 4.5, [50.5, 7.0, PI / 2.0]])
	segs.append(["brook-bank", _stick(0, -1, 0.5), 9.0, [56.5, -20.0, PI / 2.0]])
	segs.append(["brook-rail", _stick(0, -1, 1.0), 2.5, [59.2, -11.4, 0.2]])
	# 텃밭의 문으로 걸어 들어가고, 건초더미로 비스듬히 뛰어가면 옆으로 비켜 지나간다 (#19)
	segs.append(["fence-garden", _stick(0, -1, 0.5), 5.0, [-13.4, -5.0, 0.0]])
	# 선착장: 자갈밭에서 널 위로 올라 끝까지 걸어가면 물 앞에서 서고, 옆으로 뛰어도 떨어지지 않는다 (#21)
	segs.append(["yard-jetty", _stick(0, -1, 0.5), 16.0, [6.8, 24.6, 0.02]])
	segs.append(["yard-jetty-edge", _stick(0, -1, 1.0), 2.5, [7.0, 34.0, 1.2]])
	segs.append(["yard-pell", _stick(0, -1, 1.0), 3.0, [18.6, -11.2, PI / 2.0]]) # 말뚝을 비켜 지나간다 (#22)
	segs.append(["yard-butt", _stick(0, -1, 1.0), 3.0, [26.0, -10.5, PI / 2.0]]) # 과녁을 뚫지 않고 옆으로 비켜 간다 (#22)
	segs.append(["yard-rack", _stick(0, -1, 1.0), 3.0, [-3.4, 19.4, 0.0]])
	# 창고의 벽으로 뛰어가면 앞에서 서고, 우물은 옆으로 비켜 지나간다 (#20)
	segs.append(["yard-store", _stick(0, -1, 1.0), 3.5, [9.0, -20.9, PI / 2.0]])
	# 식료품 창고의 문으로 걸어 들어가 뒤의 자루 앞까지, 안에서 옆의 궤로 비스듬히, 안에서 돌아 나온다
	segs.append(["store-enter", _stick(0, -1, 0.5), 7.0, [9.5, -19.0, PI / 2.0]])
	segs.append(["store-side", _stick(0, -1, 0.5), 2.5, [15.6, -19.0, PI / 2.0 + 0.7]])
	segs.append(["store-leave", _stick(0, -1, 0.5), 5.0, [17.6, -18.9, -PI / 2.0]])
	segs.append(["yard-well", _stick(0, -1, 1.0), 3.5, [3.2, -4.4, PI / 2.0]])
	segs.append(["fence-hay", _stick(0, -1, 1.0), 4.0, [-28.6, -21.6, -PI / 2.0]])
	var report := {}
	for s in segs:
		if s[3] != null:
			h.place(s[3][0], s[3][1], s[3][2])
			main.cam.yaw = s[3][2] + PI
		var frames := []
		var t := 0.0
		var prev = h.feet()
		var p0 := h.position
		var min_clear := INF
		while t < s[2] - 1e-9:
			# 조이스틱의 위가 늘 몸의 앞이 되도록 카메라를 몸 뒤에 둔다 (circle은 카메라를 고정)
			if s[0] != "circle": main.cam.yaw = h.yaw + PI
			h.step(dt, s[1], main.cam.yaw)
			var f = h.feet()
			frames.append({"state": h.state, "speed": h.speed, "feet": f, "prev": prev, "y": h.position.y, "xz": Vector2(h.position.x, h.position.z)})
			if (s[0].begins_with("fence") or s[0].begins_with("yard") or s[0].begins_with("store")): min_clear = minf(min_clear, _fence_clear(Vector2(h.position.x, h.position.z)))
			if s[0].begins_with("house"): min_clear = minf(min_clear, _house_clear(Vector2(h.position.x, h.position.z)))
			if args.get("trace", "") == s[0] and frames.size() % 10 == 0:
				var l: Vector2 = main.world.to_house(h.position.x, h.position.z)
				print("trace %.2f local (%.2f, %.2f) %s speed %.2f" % [t, l.x, l.y, h.state, h.speed])
			prev = f
			t += dt
		# 디딘 발의 미끄러짐: 땅에 닿은 뼈(가장 낮은 높이 가까이)의 수평 빠르기
		var slips := []
		for fr in frames:
			for n in ["foot.L", "foot.R", "toe.L", "toe.R"]:
				var key: String = ("" if n.begins_with("foot") else "toe") + n.substr(n.length() - 1)
				var lowv: float = h.rig.low[key]
				var tol := Hero.HEEL_TOL if n.begins_with("foot") else Hero.TOE_TOL
				if fr.feet[n][1] < lowv + tol and fr.prev[n][1] < lowv + tol:
					slips.append(Vector2(fr.feet[n][0] - fr.prev[n][0], fr.feet[n][2] - fr.prev[n][2]).length() / dt)
		slips.sort()
		# 디딘 발이 땅에서 뜨거나(+) 묻힌(-) 높이(cm): 주인공은 몸의 가운데 밑의 땅 높이에 서므로, 디딘 발 밑의 땅이
		# 그보다 낮으면 발이 뜨고 높으면 묻힌다. 평평한 땅에서는 0이다. 집 안은 흙바닥이 평평하므로 재지 않는다.
		var gerr := []
		for fr in frames:
			for n in ["foot.L", "foot.R"]:
				var lowv: float = h.rig.low[n.substr(n.length() - 1)]
				if fr.feet[n][1] < lowv + Hero.HEEL_TOL and fr.prev[n][1] < lowv + Hero.HEEL_TOL:
					if w.indoors(fr.feet[n][0], fr.feet[n][2]): continue
					gerr.append((fr.y - maxf(w.height(fr.feet[n][0], fr.feet[n][2]), w.deck_y(fr.feet[n][0], fr.feet[n][2]))) * 100.0)
		var gabs := []
		for e in gerr: gabs.append(absf(e))
		gabs.sort()
		# 몸이 나아가는 빠르기가 한 장 사이에 바뀐 가장 큰 폭(m/s). 크면 걸음마다 몸이 멈칫하는 것으로 보인다 (#26). 떠날 때와 멈출 때는 뺀다
		var jolt := 0.0
		for i in range(int(1.0 / dt) + 2, frames.size()):
			jolt = maxf(jolt, absf(frames[i].xz.distance_to(frames[i - 1].xz) - frames[i - 1].xz.distance_to(frames[i - 2].xz)) / dt)
		var states := {}
		for fr in frames: states[fr.state] = states.get(fr.state, 0) + 1
		report[s[0]] = {
			"travel_m_s": snappedf(Vector2(h.position.x - p0.x, h.position.z - p0.z).length() / s[2], 0.001),
			"states": states,
			"slip_median": snappedf(slips[slips.size() / 2], 0.001) if slips.size() > 0 else 0.0,
			"slip_p90": snappedf(slips[int(slips.size() * 0.9)], 0.001) if slips.size() > 0 else 0.0,
			"planted_frames": slips.size(),
			"jolt_m_s": snappedf(jolt, 0.001),
			"ground_err_p95_cm": snappedf(gabs[int(gabs.size() * 0.95)], 0.01) if gabs.size() > 0 else 0.0,
			"ground_err_max_cm": snappedf(gabs[-1], 0.01) if gabs.size() > 0 else 0.0,
		}
		if s[0].begins_with("shore") or s[0].begins_with("brook"):
			report[s[0]]["y_end"] = snappedf(h.position.y, 0.01)
			report[s[0]]["end"] = [snappedf(h.position.x, 0.01), snappedf(h.position.z, 0.01)]
		if (s[0].begins_with("fence") or s[0].begins_with("yard") or s[0].begins_with("store")):
			report[s[0]]["min_clear_m"] = snappedf(min_clear, 0.001)
			report[s[0]]["end"] = [snappedf(h.position.x, 0.01), snappedf(h.position.z, 0.01)]
			report[s[0]]["end_inside"] = w.indoors(h.position.x, h.position.z)
		if s[0].begins_with("house"):
			report[s[0]]["min_clear_m"] = snappedf(min_clear, 0.001)
			var el: Vector2 = w.to_house(h.position.x, h.position.z)
			report[s[0]]["end_local"] = [snappedf(el.x, 0.01), snappedf(el.y, 0.01)]
			report[s[0]]["end_inside"] = w.indoors(h.position.x, h.position.z)
	report["animals"] = _herd_run(600.0) # 돼지와 양이 10분 동안 돌아다닌다 (#23)
	var er := RandomNumberGenerator.new()
	er.seed = 5
	report["escape"] = _escape_run(er, 60, 6.0) # 물가와 테두리에서 아무렇게나 움직여도 막는 선을 넘지 않는다
	report["model"] = h.kind
	report["outfit"] = h.outfit
	var out: String = args.get("out", "user://motion.json")
	var f := FileAccess.open(out, FileAccess.WRITE)
	f.store_string(JSON.stringify(report, "  "))
	f.close()
	print(JSON.stringify(report))

# 그리지 않고, 짐승을 secs초 동안 돌아다니게 해서 울타리를 넘거나 서로 겹치거나 한자리에 갇히는지 잰다 (#23). 뒤 절반에는
# 주인공이 방목지를 가로질러 다닌다.
# 새는 곳 찾기: 주인공을 이곳저곳에 놓고 마구 뛰게 해서, 막는 선(물가의 테두리, 울타리, 벽)을 건너뛰거나 걸을 수 있는
# 범위 밖으로 나가는 자리를 센다. 사용자가 0.1.75에서 선착장 옆의 바다에 갇힌 뒤로 넣었다 (#21, Claude가 정한 결정)
func _escape() -> void:
	var r := RandomNumberGenerator.new()
	r.seed = int(args.get("seed", "1"))
	var out := _escape_run(r, int(args.get("runs", "400")), float(args.get("secs", "6")))
	print(JSON.stringify(out))
	if args.has("out"):
		var f := FileAccess.open(args.out, FileAccess.WRITE)
		f.store_string(JSON.stringify(out, "  "))

func _escape_run(r: RandomNumberGenerator, runs: int, secs: float) -> Dictionary:
	var h: Hero = main.hero
	var w = main.world
	var loop: Array = w.terrain.walk
	var leaks := []
	var steps := 0
	for k in runs:
		# 여섯에 셋은 물가와 선착장 둘레, 하나는 개울 둘레, 둘은 테두리 전체에서 시작한다
		var p := Vector2.ZERO
		for tries in 200:
			if k % 6 == 3: p = Vector2(r.randf_range(50.0, 68.0), r.randf_range(-40.0, 25.0)) # 개울과 다리 둘레
			elif k % 3 < 2:
				p = Vector2(r.randf_range(-50.0, 46.0), r.randf_range(22.0, 38.0))
				if k % 3 == 1: p = Vector2(r.randf_range(0.0, 16.0), r.randf_range(24.0, 38.0))
			else:
				var b: Array = loop[r.randi() % loop.size()]
				p = Vector2(b[0], b[1]) + Vector2(r.randf_range(-3, 3), r.randf_range(-3, 3))
			if w.can_stand(p, 0.35): break
		if not w.can_stand(p, 0.35): continue
		h.place(p.x, p.y, r.randf() * TAU)
		var t := 0.0
		var hold := 0.0
		var stick := IDLE
		var dt: float = [1.0 / 60.0, 1.0 / 30.0, 0.05][r.randi() % 3]
		while t < secs:
			if hold <= 0.0:
				hold = r.randf_range(0.2, 1.6)
				var a := r.randf() * TAU
				stick = _stick(cos(a), sin(a), 1.0 if r.randf() < 0.75 else 0.5)
			hold -= dt
			t += dt
			steps += 1
			var a0 := Vector2(h.position.x, h.position.z)
			h.step(dt, stick, 0.0)
			var a1 := Vector2(h.position.x, h.position.z)
			var why := ""
			for o in w.near_walk(a0):
				if Geometry2D.segment_intersects_segment(a0, a1, o.a, o.b) != null: why = "선을 건넘"
			if not w.can_stand(a1, 0.0): why = "범위 밖"
			if why != "":
				leaks.append({"why": why, "from": [snappedf(a0.x, 0.01), snappedf(a0.y, 0.01)], "to": [snappedf(a1.x, 0.01), snappedf(a1.y, 0.01)], "dt": snappedf(dt, 0.001)})
				break
	return {"runs": runs, "steps": steps, "leaks": leaks.size(), "where": leaks.slice(0, 40)}

func _animals() -> void:
	var out := _herd_run(float(args.get("secs", "1200")))
	var fa := FileAccess.open(args.get("out", "user://animals.json"), FileAccess.WRITE)
	fa.store_string(JSON.stringify(out, "  "))
	fa.close()
	for q in out.animals: print(JSON.stringify(q))

# 가구 쓰기 (#47): 자리마다 둘레의 여러 곳에서 버튼을 눌러 앉고, 눕고, 일어난다. 설 자리에 정확히 서는지, 디딘 발이 미끄러지지
# 않는지, 카메라가 막히지 않는지, 일어난 뒤 다시 걸을 수 있는지를 잰다. 침대에서는 아침까지 잔다
func _use() -> void:
	var w: World = main.world
	var u: FurnitureUse = main.use
	var h: Hero = main.hero
	var dt := 1.0 / 30.0
	var out := {"spots": [], "fail": []}
	var rest := {"x": 0.0, "y": 0.0, "m": 0.0, "run": false}
	for i in u.spots.size():
		var s: Dictionary = u.spots[i]
		var r := {"kind": s.kind, "slot": s.slot, "stand": [snappedf(s.stand.x, 0.01), snappedf(s.stand.y, 0.01)], "tries": 0, "reach_s": 0.0, "miss_mm": 0.0,
			"slide_mm": 0.0, "speed": 0.0, "hips_y": 0.0, "clear": 1.0, "jump_mm": 0.0, "cam_step_mm": 0.0}
		for k in 8:
			var a := TAU * k / 8.0
			var p: Vector2 = s.stand + Vector2(cos(a), sin(a)) * 1.2
			if not w.can_be(p) or not w.indoors(p.x, p.y) or not main.interact.open_way(p, s.stand): continue
			w.set_time("night" if s.kind == "lie" else "late")
			h.place(p.x, p.y, a)
			main._update_camera(0.0, true)
			main.input.override = rest
			for j in 6: main.step(dt)
			if main.interact.pick == null:
				out.fail.append([i, k, "버튼이 뜨지 않음", snappedf(h.position.x - p.x, 0.01), snappedf(h.position.z - p.y, 0.01)])
				continue
			r.tries += 1
			u.start(s)
			var n := 0
			var prev := h.position
			var feet := {}
			var hip := h.bone_world("hips")
			var cam: Vector3 = main.camera.position
			while u.phase != "stay" and n < 400:
				main.step(dt)
				n += 1
				if u.phase == "align": r.speed = maxf(r.speed, snappedf(h.position.distance_to(prev) / dt, 0.01))
				prev = h.position
				var hp := h.bone_world("hips")
				if u.phase != "go": r.jump_mm = maxf(r.jump_mm, snappedf(hip.distance_to(hp) * 1000.0, 0.1))
				if args.has("trace") and hip.distance_to(hp) > 0.045: print("튐 ", s.kind, " ", k, " ", u.phase, " t=%.2f %.0f mm" % [u.t, hip.distance_to(hp) * 1000.0], " w=", h.w, " yaw=%.2f" % h.yaw)
				hip = hp
				if u.phase != "go": r.cam_step_mm = maxf(r.cam_step_mm, snappedf(cam.distance_to(main.camera.position) * 1000.0, 0.1))
				if args.has("trace") and cam.distance_to(main.camera.position) > 0.05: print("카메라 ", s.kind, " ", k, " ", u.phase, " t=%.2f %.0f mm clear %.2f k %.2f" % [u.t, cam.distance_to(main.camera.position) * 1000.0, main.cam_clear, u.cam_k])
				cam = main.camera.position
				var planted: bool = u.phase == "in" and u.t > 0.25 and (s.kind == "sit" or u.t < float(u.info.bed.sit_s))
				if planted:
					for f in ["foot.L", "foot.R"]:
						if not feet.has(f): feet[f] = h.bone_world(f)
						r.slide_mm = maxf(r.slide_mm, snappedf((feet[f] as Vector3).distance_to(h.bone_world(f)) * 1000.0, 0.1))
			if u.phase != "stay":
				out.fail.append([i, k, "자리에 닿지 못함: " + u.phase, snappedf(h.position.x, 0.01), snappedf(h.position.z, 0.01)])
				u.cancel()
				continue
			r.reach_s = maxf(r.reach_s, snappedf(n * dt, 0.1))
			r.miss_mm = maxf(r.miss_mm, snappedf(Vector2(h.position.x, h.position.z).distance_to(s.stand) * 1000.0, 0.1))
			for j in 60: main.step(dt)
			r.hips_y = snappedf(h.bone_world("hips").y - w.house_pos.y, 0.001)
			r.clear = minf(r.clear, snappedf(main.cam_clear, 0.01))
			if s.kind == "lie" and k % 2 == 0:
				u.press_sleep()
				n = 0
				while u.sleeping() and n < 600:
					main.step(dt)
					n += 1
				r["sleep_s"] = snappedf(n * dt, 0.1)
				r["time"] = w.time_name
				r["dark"] = u.dark
			else: u.press()
			n = 0
			while u.busy() and n < 400:
				main.step(dt)
				n += 1
				var hp2 := h.bone_world("hips")
				r.jump_mm = maxf(r.jump_mm, snappedf(hip.distance_to(hp2) * 1000.0, 0.1) if n > 1 else 0.0)
				hip = hp2
			r["up_s"] = snappedf(n * dt, 0.1)
			if u.busy() or h.barefoot: out.fail.append([i, k, "일어나지 못함"])
			# 다시 걷는다
			var p0 := h.position
			main.input.override = {"x": 0.0, "y": -1.0, "m": 0.5, "run": false}
			for j in 45: main.step(dt)
			main.input.override = {"x": 0.0, "y": 1.0, "m": 0.5, "run": false}
			for j in 45: main.step(dt)
			if h.use_on: out.fail.append([i, k, "동작이 남아 있음"])
			r["walk_m"] = snappedf(maxf(float(r.get("walk_m", 0.0)), p0.distance_to(h.position)), 0.01)
		out.spots.append(r)
		print(JSON.stringify(r))
	print("fail ", JSON.stringify(out.fail))
	var fa := FileAccess.open(args.get("out", "user://use.json"), FileAccess.WRITE)
	fa.store_string(JSON.stringify(out, "  "))

# 가까이 간 것을 고르는 구조 (#66): 나란히 있는 것들 옆을 지나갈 때 고른 것이 되돌아가지 않는지, 둘 사이에 서 있을 때
# 바뀌지 않는지, 벽 너머의 것을 고르지 않는지, 움직이는 대상과 조건(밤, 계절, 든 것)이 맞는지를 본다
func _interact() -> void:
	var w: World = main.world
	var it: Interact = main.interact
	var h: Hero = main.hero
	var dt := 1.0 / 30.0
	var bad := []
	main.input.override = {"x": 0.0, "y": 0.0, "m": 0.0, "run": false}
	for t in it.list:
		if t.acts.is_empty(): t.acts = [{"id": "try", "text": "시험"}]
	var to := func(p: Vector2, yaw: float) -> void:
		h.place(p.x, p.y, yaw)
		main.cam.yaw = yaw + PI
		main._update_camera(0.0, true)
		it.step(dt, true)
	# 곧은 길을 초속 1.4 m로 지나가며 고른 것의 차례를 적는다. 놓았던 것을 다시 고르면 떨린 것이다
	var walk := func(name: String, a: Vector2, b: Vector2, turn: float) -> void:
		var n := int(a.distance_to(b) / (1.4 * dt))
		var seen := []
		it.choose(null)
		for i in n + 1:
			var d := b - a
			to.call(a.lerp(b, float(i) / n), atan2(d.x, d.y) + turn)
			var id := "" if it.pick == null else "%s %d" % [it.pick.id, it.list.find(it.pick)]
			if seen.is_empty() or seen[-1] != id: seen.append(id)
		var picks := seen.filter(func(x): return x != "")
		var again := 0
		for i in picks.size():
			if picks.find(picks[i]) < i: again += 1
		print("%s: 고른 것 %s, 다시 고른 것 %d" % [name, " > ".join(seen.map(func(x): return x if x != "" else "없음")), again])
		if again > 0 or picks.is_empty(): bad.append(name)
	# 한자리에 서서 몸이 2 cm, 카메라가 2도쯤 흔들리는 10초 동안 고른 것이 바뀐 횟수
	var still := func(name: String, p: Vector2, yaw: float, must: bool) -> void:
		var r := RandomNumberGenerator.new()
		r.seed = 3
		it.choose(null)
		for i in 300:
			if it.pick != null and i < 60 and it.changes > 0: it.changes = 0
			to.call(p + Vector2(r.randfn(0, 0.02), r.randfn(0, 0.02)), yaw + r.randfn(0, 0.03))
		print("%s에 10초: 바뀐 횟수 %d, 고른 것 %s" % [name, it.changes, "없음" if it.pick == null else it.pick.id])
		if it.changes > 0 or (must and it.pick == null): bad.append(name)
	for turn in [0.0, 0.6, -0.6]:
		walk.call("덕장과 통 앞 (%.1f)" % turn, Vector2(-17.0, 22.3), Vector2(-0.5, 22.3), turn)
	var seats: Array = it.list.filter(func(t): return t.has("spot") and t.spot.kind == "sit")
	var row := {} # 긴 의자마다 앉는 자리들의 줄
	for t in seats:
		if not row.has(t.id): row[t.id] = []
		row[t.id].append(t.at)
	for id in row:
		if row[id].size() < 2: continue
		var a: Vector2 = row[id][0]
		var b: Vector2 = row[id][-1]
		var d := (b - a).normalized()
		for turn in [0.0, 0.6, -0.6]: walk.call("의자 %s (%.1f)" % [id, turn], a - d * 0.4, b + d * 0.4, turn)
		# 두 자리의 꼭 가운데에서 의자를 똑바로 보면 두 자리의 점수가 같다. 숨 쉬듯 조금씩 흔들려도 고른 것이 바뀌지 않아야 한다
		var mid: Vector2 = (a + row[id][1]) * 0.5
		var pair: Array = seats.filter(func(t): return t.id == id)
		var c0: Vector3 = (pair[0].look + pair[1].look) * 0.5
		var look := Vector2(c0.x, c0.z) - mid
		still.call("의자 %s의 두 자리 사이" % id, mid, atan2(look.x, look.y) if look.length() > 0.05 else atan2(-d.y, d.x), true)
	# 닿는 거리의 끝에서 흔들려도 버튼이 깜박이지 않아야 한다
	var tub: Dictionary = it.list.filter(func(t): return t.id == "tubs")[0]
	var edge: Vector2 = tub.at + Vector2(0, -1) * (float(tub.r) + Interact.REACH - 0.02)
	still.call("통에서 닿는 거리의 끝", edge, 0.0, false)
	# 집의 벽 안쪽에 바짝 붙인 대상을 바깥에서 고르는지, 벽이 없는 쪽에 똑같이 놓은 대상은 고르는지 본다
	var half := w.house_half()
	var inner := Vector2(w.house_info.inner[0], w.house_info.inner[1])
	var n_out := 0
	var through := 0
	var seen_out := 0
	for i in 60:
		var u := TAU * i / 60.0
		var e := Vector2(cos(u), sin(u))
		var kin := minf(inner.x / maxf(absf(e.x), 1e-4), inner.y / maxf(absf(e.y), 1e-4))
		var kout := minf(half.x / maxf(absf(e.x), 1e-4), half.y / maxf(absf(e.y), 1e-4))
		var q := w.from_house(e.x * (kout + 0.45), e.y * (kout + 0.45))
		var into := w.from_house(e.x * (kin - 0.1), e.y * (kin - 0.1))
		if not w.can_be(q) or w.indoors(q.x, q.y) or q.distance_to(into) > Interact.REACH - 0.05: continue
		n_out += 1
		var c := into - q
		var t := it.add({"id": "wall", "name": "벽 안", "at": into, "acts": [{"id": "try", "text": "시험"}]})
		it.choose(null)
		it.left = 0.0
		to.call(q, atan2(c.x, c.y))
		if it.pick != null and is_same(it.pick, t): # 열린 문을 똑바로 지나는 것은 벽 너머가 아니다
			var door := w.from_house(w.house_info.door[0], half.y)
			if Geometry2D.get_closest_point_to_segment(door, q, into).distance_to(door) > 0.45: through += 1
			print("  안의 것을 고름: 집에서 %s, 문까지 %.2f m" % [w.to_house(q.x, q.y), Geometry2D.get_closest_point_to_segment(door, q, into).distance_to(door)])
		var out_at := q - c.normalized() * 0.8
		if w.can_be(out_at) and it.open_way(q, out_at):
			t.at = out_at
			it.choose(null)
			it.left = 0.0
			to.call(q, atan2(-c.x, -c.y))
			if it.pick != null and is_same(it.pick, t): seen_out += 1
			else: seen_out -= 1000
		it.list.erase(t)
	print("집 바깥 %d곳: 벽 너머의 것을 고름 %d, 벽이 없는 쪽의 것을 고름 %d" % [n_out, through, seen_out])
	if through > 0 or n_out < 15 or seen_out < 10: bad.append("벽 너머")
	# 움직이는 대상과 조건
	var body := {"pos": Vector2.ZERO}
	var said := []
	var one := it.add({"id": "mover", "name": "사람", "follow": body, "r": 0.25, "acts": [{"id": "hi", "text": "인사", "when": {"night": false}},
		{"id": "give", "text": "건네기", "when": {"hold": "fish"}}, {"id": "ski", "text": "눈", "when": {"season": ["winter"]}}], "run": func(id): said.append(id)})
	var base := Vector2(-4.0, -10.0)
	var got := [INF, 0.0]
	for i in 160:
		var x := -4.0 + i * 0.05
		body.pos = base + Vector2(x, 0.9)
		to.call(base, 0.0)
		if it.pick != null and is_same(it.pick, one): got = [minf(got[0], x), maxf(got[1], x)]
	print("지나가는 사람: %.2f m에서 고르고 %.2f m에서 놓음" % got)
	if got[0] < -2.0 or got[0] > -1.0 or got[1] < 1.0 or got[1] > 2.3: bad.append("움직이는 대상")
	body.pos = base + Vector2(0, 0.9)
	w.set_time("late")
	it.left = 0.0
	to.call(base, 0.0)
	var l1 := it.labels()
	it.run(0)
	it.hold = "fish"
	var l2 := it.labels()
	it.hold = ""
	w.set_time("night")
	it.left = 0.0
	to.call(base, 0.0)
	var none: bool = it.pick == null or not is_same(it.pick, one)
	w.set_time("late")
	print("낮 %s, 생선을 들면 %s, 밤에는 고르지 않음 %s, 누른 것 %s" % [l1, l2, none, said])
	if l1 != ["인사", ""] or l2 != ["인사", "건네기"] or not none or said != ["hi"]: bad.append("조건")
	print("상호 작용 시험: ", "통과" if bad.is_empty() else "::error::실패 " + ", ".join(bad))

# 상대의 시선(고개와 눈동자)이 주인공의 얼굴과 카메라 사이에서 벗어난 각(도)
func _gaze_off(p: Dictionary) -> float:
	var sk: Skeleton3D = p.sk
	var f := ((sk.global_transform.basis * sk.get_bone_global_pose(p.head).basis).orthonormalized() * sk.get_bone_global_rest(p.head).basis.orthonormalized().inverse()) * Vector3.BACK
	var g := Vector2(atan2(f.x, f.z) + p.eyes.x, asin(f.y) + p.eyes.y)
	var e := sk.global_transform * sk.get_bone_global_pose(p.head).origin + Vector3(0, 0.07, 0)
	var pts := []
	for q in [main.talk.hero_face(), main.camera.position]:
		var d: Vector3 = (q - e).normalized()
		pts.append(Vector2(g.x + angle_difference(g.x, atan2(d.x, d.z)), asin(d.y)))
	return rad_to_deg(g.distance_to(Geometry2D.get_closest_point_to_segment(g, pts[0], pts[1])))

# 말을 걸 사람의 둘레에서 설 수 있는 자리. 상대의 앞에서 off(도)만큼 돈 쪽부터 찾는다
func _beside(p: Dictionary, off: float, away: float) -> Vector2:
	for k in 24:
		var a: float = p.yaw + deg_to_rad(off) + TAU / 24.0 * ((k + 1) / 2) * (1 if k % 2 == 0 else -1)
		var q: Vector2 = p.pos + Vector2(sin(a), cos(a)) * away
		if main.world.can_be(q) and main.interact.open_way(q, p.pos, 0.6): return q
	return Vector2.INF

# 사람에게 집중하기 (#67): 버튼이 뜨는지, 할 일에 따라 얼굴이 커지는지, 주인공이 얼굴을 가리지 않는지, 카메라가 튀지 않는지,
# 조이스틱을 밀면 그만두고 상대가 하던 일로 돌아가는지를 낮의 네 쪽과 걷는 때, 밤의 집 안에서 본다
func _talk() -> void:
	var w: World = main.world
	var h: Hero = main.hero
	var tk: Talk = main.talk
	tk.lines.talks = [] # 카메라와 몸만 본다. 대화의 흐름은 --test=lines가 본다
	var dt := 1.0 / 30.0
	var bad := []
	for c in [["wife", "late", 0.0], ["wife", "late", 80.0], ["wife", "late", 180.0], ["lady", "late", 0.0], ["lady", "late", -100.0], ["wife", "walk", 0.0], ["lady", "walk", 0.0], ["wife", "night", 0.0], ["lady", "night", 0.0]]:
		var name: String = "%s %s %d" % c
		tk.cancel()
		w.set_time("night" if c[1] == "night" else "late")
		args["who"] = c[0]
		var p: Dictionary = _who(w.people)
		_reset_hero()
		h.place(0.0, 30.0 if w.can_be(Vector2(0, 30)) else 12.0, 0.0)
		_set_cam(0.0, 0.14, 4.2)
		var n0 := 0
		while n0 < 3600 and (p.state == "walk" or (c[1] == "night" and not p.inside)):
			_step(dt, IDLE)
			n0 += 1
		if c[1] == "walk":
			p.left = 0.0
			for i in 50: _step(dt, IDLE)
			if p.state != "walk": bad.append(name + ": 걷지 않음")
		var q := _beside(p, c[2], 1.4)
		if q == Vector2.INF:
			bad.append(name + ": 설 자리가 없음")
			continue
		_reset_hero()
		var d: Vector2 = p.pos - q
		h.place(q.x, q.y, atan2(d.x, d.y))
		_set_cam(h.yaw + PI + (0.4 if c[2] == 0.0 else -0.4), 0.14, 4.2) # 두 쪽의 어깨를 모두 본다
		for i in 4: _step(dt, IDLE)
		var it: Interact = main.interact
		if it.pick == null or it.pick.id != c[0] or it.labels()[0] != "말 걸기":
			bad.append("%s: 버튼 %s" % [name, "없음" if it.pick == null else it.pick.id])
			continue
		var was := {"p": main.camera.position, "v": Vector3.ZERO, "f": -main.camera.global_basis.z}
		var top := {"v": 0.0, "a": 0.0, "turn": 0.0, "slide": 0.0}
		# 한 프레임씩 가며 카메라의 빠르기, 빠르기의 변화, 돌아가는 빠르기의 가장 큰 값을 잰다
		var go := func(n: int, stick: Dictionary, fixed: bool) -> void:
			for i in n:
				var h0 := h.position
				_step(dt, stick)
				var v: Vector3 = (main.camera.position - was.p) / dt
				var f: Vector3 = -main.camera.global_basis.z
				top.v = maxf(top.v, v.length())
				top.a = maxf(top.a, (v - was.v).length() / dt)
				top.turn = maxf(top.turn, rad_to_deg(f.angle_to(was.f)) / dt)
				if fixed: top.slide = maxf(top.slide, h0.distance_to(h.position) * 1000.0)
				was.p = main.camera.position
				was.v = v
				was.f = f
		var got := []
		# 얼굴의 크기(화면의 높이에 대한 머리 24 cm의 몫), 화면에서의 자리, 시선에서 주인공의 몸까지의 거리, 상대가 이쪽을 보는 각도
		var see := func(what: String, room: float) -> void:
			var cam: Camera3D = main.camera
			var face: Vector3 = (p.sk as Skeleton3D).global_transform * (p.sk as Skeleton3D).get_bone_global_pose(p.head).origin + Vector3(0, 0.07, 0)
			var l := cam.global_transform.affine_inverse() * face
			var tv := tan(deg_to_rad(cam.fov) * 0.5)
			var big := 0.24 / (-l.z * tv * 2.0)
			var at := Vector2(l.x, l.y) / (-l.z * tv)
			var a := Vector2(cam.position.x, cam.position.z)
			var b := Vector2(face.x, face.z)
			var hp := Vector2(h.position.x, h.position.z)
			var free := Geometry2D.get_closest_point_to_segment(hp, a, b).distance_to(hp)
			var away := rad_to_deg(absf(angle_difference(p.yaw, atan2(hp.x - p.pos.x, hp.y - p.pos.y))))
			got.append(big)
			print("  %s: 얼굴 %.2f, 화면의 자리 %s, 시선과 주인공 %.2f m, 상대가 돌아선 각 %d도, 사이 %.2f m" % [what, big, at.snapped(Vector2.ONE * 0.01), free, away, hp.distance_to(p.pos)])
			if l.z > 0.0 or absf(at.x) > 0.7 or absf(at.y) > 0.6: bad.append(name + " " + what + ": 얼굴이 화면 밖")
			if free < room: bad.append(name + " " + what + ": 주인공이 가림")
			if away > 40.0: bad.append(name + " " + what + ": 상대가 돌아서지 않음")
		print(name)
		var from_side := signf((Vector2(was.p.x, was.p.z) - q).dot(Vector2(-d.y, d.x)))
		it.run(0)
		go.call(75, IDLE, false)
		see.call("어깨 너머", 0.22)
		if tk.side != from_side: bad.append(name + ": 카메라가 선을 넘음")
		main._press(0)
		go.call(50, IDLE, true)
		see.call("인사하기", 0.30)
		go.call(80, IDLE, true)
		if tk.act != null: bad.append(name + ": 인사가 끝나지 않음")
		main._press(1)
		go.call(60, IDLE, true)
		see.call("이야기하기", 0.30)
		# 20초 동안: 시선이 주인공과 카메라 사이에서 벗어난 각, 카메라가 움직인 길이, 주인공의 몸과의 거리
		var off_sum := 0.0
		var off_max := 0.0
		var road := 0.0
		var gap := INF
		for i in 600:
			var c0: Vector3 = main.camera.position
			go.call(1, IDLE, true)
			road += c0.distance_to(main.camera.position)
			gap = minf(gap, Vector2(main.camera.position.x - h.position.x, main.camera.position.z - h.position.z).length())
			var o := _gaze_off(p)
			off_sum += o
			off_max = maxf(off_max, o)
		print("  이야기 20초: 시선이 벗어난 각 평균 %.1f도, 가장 클 때 %.1f도, 카메라가 움직인 길이 %.2f m, 주인공과 %.2f m" % [off_sum / 600.0, off_max, road, gap])
		if off_sum / 600.0 > 2.5 or off_max > 7.0: bad.append(name + ": 이야기 중에 시선이 벗어남")
		if road < 0.4 or road > 4.0: bad.append(name + ": 카메라 워킹")
		if gap < 0.33: bad.append(name + ": 카메라가 주인공에게 닿음")
		# 손가락으로 끌면 한 바퀴를 돈다
		var turned := 0.0
		var last := 0.0
		var fc: Vector3 = tk.face
		for i in 90:
			var a0 := atan2(main.camera.position.x - fc.x, main.camera.position.z - fc.z)
			main.input.look_delta = Vector2(12, 0) * get_viewport().get_visible_rect().size.y / 720.0
			_step(dt, IDLE)
			last = angle_difference(a0, atan2(main.camera.position.x - fc.x, main.camera.position.z - fc.z))
			turned += last
		print("  끌어서 돈 각 %d도" % rad_to_deg(absf(turned)))
		if absf(turned) < 4.0 and not w.indoors(p.pos.x, p.pos.y): bad.append(name + ": 끌어도 돌지 않음")
		main.input.look_delta = Vector2.ZERO
		for i in 30: _step(dt, IDLE)
		was.p = main.camera.position
		was.v = Vector3.ZERO
		was.f = -main.camera.global_basis.z
		if not (got[0] * 1.3 < got[1] and got[1] * 1.3 < got[2]): bad.append(name + ": 다가가는 차례 %s" % [got])
		main._press(0)
		go.call(60, IDLE, true)
		if tk.act != null or not tk.busy(): bad.append(name + ": 돌아가기")
		go.call(10, _stick(0, 1, 0.5), false)
		var walked := h.state == "walk" # 울타리 곁에서는 비켜 가느라 느리다
		go.call(35, IDLE, false) # 계속 걸으면 벽에 막힌 평소의 카메라까지 함께 재게 된다
		if tk.busy() or tk.cam_on or absf(main.camera.fov - 48.0) > 0.01: bad.append(name + ": 조이스틱으로 그만두지 못함")
		if not walked and c[1] != "night": bad.append(name + ": 그만둔 뒤 걷지 않음")
		print("  카메라: 빠르기 %.1f m/s, 빠르기의 변화 %.0f m/s², 도는 빠르기 %.0f도/초, 선 채로 주인공이 밀린 거리 %.1f mm" % [top.v, top.a, top.turn, top.slide])
		if top.v > 11.0 or top.a > 130.0 or top.turn > 160.0: bad.append(name + ": 카메라가 튐")
		if top.slide > 0.5: bad.append(name + ": 주인공이 밀림")
		if c[1] == "walk":
			h.place(0.0, 12.0, 0.0)
			var n := 0
			while p.state != "walk" and n < 300:
				_step(dt, IDLE)
				n += 1
			print("  %.1f초 뒤에 다시 걷는다" % (n * dt))
			if n >= 300: bad.append(name + ": 다시 걷지 않음")
	print("말 걸기 시험: ", "통과" if bad.is_empty() else "::error::실패 " + ", ".join(bad))

# 대화의 흐름 (#84): 표가 온전한지, 줄이 차례로 넘어가는지, 짧게 누르면 넘어가고 끌거나 버튼을 누르면 넘어가지 않는지,
# 대답을 고를 수 있는지, 끊으면 자막이 사라지고 다시 걸면 이어지는지, 같은 말이 이어지지 않는지, 자막이 버튼과 조이스틱을 가리지 않는지를 본다
func _lines() -> void:
	var w: World = main.world
	var h: Hero = main.hero
	var tk: Talk = main.talk
	var ln: TalkLines = tk.lines
	var dt := 1.0 / 30.0
	var bad := []
	# 표
	var ids := {}
	var longest := 0.0
	var count := 0
	for k in ln.talks:
		var all: Array = k.lines.duplicate()
		var own := [k.id]
		for a in k.get("ask", []): all.append_array(a.lines)
		if k.get("ask", []).size() > 2: bad.append(k.id + ": 대답이 둘보다 많음")
		for l in all:
			own.append(l.id)
			count += 1
			longest = maxf(longest, TalkLines.read_secs(l))
			if not l.by in ["hero", k.who] or l.text == "" or l.tone == "": bad.append(l.id + ": 빠진 것이 있음")
			if TalkLines.read_secs(l) > 4.5: bad.append(l.id + ": 너무 긺")
		for d in own:
			if ids.has(d): bad.append(d + ": 번호가 겹침")
			ids[d] = true
		for key in k.get("when", {}).get("time", []):
			if not key in Daylight.ORDER: bad.append(k.id + ": 모르는 시각 " + key)
		for key in k.get("when", {}).get("season", []):
			if not key in World.SEASONS: bad.append(k.id + ": 모르는 계절 " + key)
	for who in ["wife", "lady"]:
		for act in ["greet", "chat"]:
			for tm in ["morning", "noon", "late", "evening", "night"]:
				for ss in World.SEASONS:
					for ins in [false, true]:
						if ln.talks.filter(func(k): return k.who == who and k.act == act and TalkLines.fits(k, {"time": tm, "season": ss, "in": ins})).size() < 2: bad.append("%s %s %s %s: 할 말이 둘이 안 됨" % [who, act, tm, ss])
	print("대화 %d개, 줄 %d개, 가장 긴 줄 %.1f초" % [ln.talks.size(), count, longest])
	# 말을 건다
	w.set_time("late")
	args["who"] = "wife"
	var p: Dictionary = _who(w.people)
	var n := 0
	while n < 3600 and (n < 30 or p.state == "walk"):
		_step(dt, IDLE)
		n += 1
	var meet := func() -> void:
		var q := _beside(p, 0.0, 1.4)
		_reset_hero()
		h.place(q.x, q.y, atan2(p.pos.x - q.x, p.pos.y - q.y))
		_set_cam(h.yaw + PI + 0.4, 0.14, 4.2)
		for i in 4: _step(dt, IDLE)
		main.interact.run(0)
		for i in 60: _step(dt, IDLE)
	var ui: InteractUI = main.act_ui
	var touch := func(i: int, at: Vector2, on: bool) -> void:
		var e := InputEventScreenTouch.new()
		e.index = i
		e.position = ui.get_global_transform_with_canvas() * at
		e.pressed = on
		for c in [main.input, tk.sub, ui]: c._input(e)
	var drag := func(i: int, at: Vector2) -> void:
		var e := InputEventScreenDrag.new()
		e.index = i
		e.position = ui.get_global_transform_with_canvas() * at
		for c in [main.input, tk.sub, ui]: c._input(e)
	var say := func() -> String: return ln.line().get("id", "")
	var wait := func(f: Callable, most := 300) -> bool:
		for i in most:
			if f.call(): return true
			_step(dt, IDLE)
		return false
	var only := func(id: String) -> void: ln.talks = ln.talks.filter(func(k): return k.id == id)
	var table := ln.talks
	meet.call()
	if not tk.busy():
		print("대화 시험: ::error::실패 말을 걸지 못함")
		return
	# 인사: 가만히 두면 두 줄이 차례로 지나고 어깨 너머로 돌아온다
	main._press(0)
	var seen := []
	var far := {"hero": 0.0, "wife": 0.0}
	for i in 400:
		_step(dt, IDLE)
		var s: String = say.call()
		if s != "": far[ln.line().by] = main.camera.position.distance_to(tk.face) # 그 줄의 끝에서 얼굴과의 거리
		if s != "" and (seen.is_empty() or seen[-1] != s): seen.append(s)
		if tk.act == null: break
	print("인사: ", seen)
	print("인사의 카메라: 내가 말할 때 %.2f m, 상대가 말할 때 %.2f m" % [far.hero, far.wife])
	if far.hero < far.wife + 0.5: bad.append("인사할 때 카메라가 상대의 말에 맞춰 다가가지 않음")
	if seen.size() != 2 or tk.act != null: bad.append("인사의 흐름 %s" % [seen])
	# 이야기: 화면을 눌러 넘기고, 대답을 고른다
	only.call("wife-chat-barley")
	main._press(1)
	for i in 12: _step(dt, IDLE)
	var mid := Vector2(ui.size.x * 0.62, ui.size.y * 0.35)
	var left := Vector2(ui.size.x * 0.3, ui.size.y * 0.45)
	var first: String = say.call()
	touch.call(0, mid, true)
	drag.call(0, mid + Vector2(60, 0))
	touch.call(0, mid + Vector2(60, 0), false)
	if say.call() != first: bad.append("끌었는데 넘어감")
	touch.call(0, mid, true)
	touch.call(1, mid + Vector2(90, 0), true)
	touch.call(1, mid + Vector2(90, 0), false)
	touch.call(0, mid, false)
	if say.call() != first: bad.append("두 손가락에 넘어감")
	touch.call(0, mid, true)
	tk.sub.fingers[0].ms -= 1000
	touch.call(0, mid, false)
	if say.call() != first: bad.append("오래 눌렀는데 넘어감")
	var top_btn: Vector2 = main.pause_ui.camera.get_global_rect().get_center()
	tk.sub._input(_tap_at(top_btn, true))
	tk.sub._input(_tap_at(top_btn, false))
	if say.call() != first: bad.append("위의 버튼을 눌렀는데 넘어감")
	touch.call(0, mid, true)
	touch.call(0, mid + Vector2(4, 3), false)
	for i in 18: _step(dt, IDLE)
	if say.call() != "wife-chat-barley-2": bad.append("눌러도 넘어가지 않음: " + say.call())
	touch.call(0, left, true) # 조이스틱 쪽을 눌러도 넘어가고, 이야기는 끊기지 않는다
	_step(dt, IDLE)
	touch.call(0, left, false)
	for i in 18: _step(dt, IDLE)
	if not tk.busy() or say.call() != "wife-chat-barley-3": bad.append("왼쪽을 눌러도 넘어가지 않음: " + say.call())
	touch.call(0, mid, true)
	touch.call(0, mid, false)
	_step(dt, IDLE)
	if tk.labels() != ["", ""]: bad.append("대답이 바로 뜸 %s" % [tk.labels()])
	for i in 200: _step(dt, IDLE) # 대답은 기다려 준다
	print("대답: %s, 자막 \"%s\"" % [tk.labels(), tk.sub.shown.get("text", "")])
	if tk.labels() != ["내일 합시다", "더 두고 봅시다"] or say.call() != "wife-chat-barley-3": bad.append("대답의 버튼 %s" % [tk.labels()])
	touch.call(0, mid, true)
	touch.call(0, mid, false)
	if not ln.waiting(): bad.append("화면을 눌러 대답을 지나침")
	var c1 := ui.pads[1].get_rect().get_center()
	touch.call(0, c1, true)
	touch.call(0, c1, false)
	for i in 10: _step(dt, IDLE)
	if say.call() != "wife-chat-barley-b1": bad.append("고른 대답: " + say.call())
	if not wait.call(func(): return not ln.on): bad.append("이야기가 끝나지 않음")
	for i in 10: _step(dt, IDLE)
	if tk.labels() != ["돌아가기", "더 이야기하기"] or tk.act == null or tk.sub.alpha > 0.0: bad.append("이야기가 끝난 뒤 %s" % [tk.labels()])
	# 끊기: 둘째 줄에서 조이스틱을 밀고, 다시 걸면 그 줄부터 잇는다. 오래 지나면 처음부터 한다
	for late in [false, true]:
		main._press(1)
		wait.call(func(): return say.call() == "wife-chat-barley-2")
		for i in 12: _step(dt, _stick(0, 1, 0.5))
		if tk.busy() or ln.on or tk.sub.alpha > 0.0 or say.call() != "": bad.append("조이스틱으로 끊기지 않음")
		for i in 40: _step(dt, IDLE)
		if late: ln.clock += TalkLines.RESUME
		meet.call()
		main._press(1)
		for i in 10: _step(dt, IDLE)
		print("%s 다시 걸면 %s" % ["오래 지나" if late else "바로", say.call()])
		if say.call() != ("wife-chat-barley-1" if late else "wife-chat-barley-2"): bad.append("다시 걸었을 때 " + say.call())
		main._press(0)
		for i in 10: _step(dt, IDLE)
		if ln.on or tk.act != null or tk.sub.alpha > 0.0: bad.append("돌아가기로 끊기지 않음")
		ln.cuts.clear()
	# 끄덕임은 주인공의 말이 끝날 때에만, 줄마다 한 번 있다. 상대가 말하는 동안에는 없다
	meet.call()
	tk.act = null
	main._press(1)
	var nods := {"hero": 0, "wife": 0, "gap": 0}
	var was := tk.hum_t
	for i in 600:
		_step(dt, IDLE)
		if was > 0.0 and tk.hum_t <= 0.0: nods[ln.line().get("by", "gap")] += 1
		was = tk.hum_t
		if ln.waiting(): break
	print("끄덕임: ", nods)
	if nods != {"hero": 1, "wife": 0, "gap": 0}: bad.append("끄덕임의 때 %s" % [nods])
	main._press(0)
	# 같은 말이 이어지지 않는다
	ln.talks = table
	for who in ["wife", "lady"]:
		for act in ["greet", "chat"]:
			var prev := ""
			for i in 40:
				ln.begin(who, act, {"time": "night", "season": "winter", "in": true})
				if ln.talk.id == prev: bad.append("같은 말이 이어짐 " + prev)
				prev = ln.talk.id
	tk.cancel()
	# 자막의 자리: 모든 줄을 폰과 태블릿의 비율, 좌우를 바꾼 화면에 놓아 본다
	for c in [[Vector2(1560, 720), false], [Vector2(1560, 720), true], [Vector2(1152, 720), false], [Vector2(1152, 720), true]]:
		for q in [main.input, ui, tk.sub]:
			q.set_anchors_and_offsets_preset(Control.PRESET_TOP_LEFT)
			q.size = c[0]
		main.input.set_swapped(c[1])
		var stick := Rect2(main.input.rest - Vector2.ONE * main.input.radius, Vector2.ONE * main.input.radius * 2.0)
		var most := 0
		var top := 1.0
		for k in ln.talks:
			var sets := [[k.lines, k.get("ask", [])]]
			for a in k.get("ask", []): sets.append([a.lines, []])
			for st in sets:
				for i in st[0].size():
					var l: Dictionary = st[0][i]
					var b := ["돌아가기", ""]
					if i == st[0].size() - 1 and st[1].size() == 2: b = [st[1][0].text, st[1][1].text]
					for z in 12: ui.update(dt, "", b)
					tk.sub.update(1.0, {"name": "아내", "text": l.text, "hero": false}, true)
					most = maxi(most, tk.sub.rows.size())
					top = minf(top, tk.sub.box.position.y / c[0].y)
					for pad in ui.pads:
						if pad.visible and tk.sub.box.intersects(pad.get_rect()): bad.append("%s: 버튼과 겹침 %s" % [l.id, c])
					if tk.sub.box.intersects(stick) or not Rect2(Vector2.ZERO, c[0]).encloses(tk.sub.box): bad.append("%s: 자리 %s" % [l.id, c])
		print("화면 %s%s: 자막은 %d줄까지, 가장 높은 곳이 위에서 %d%%" % [c[0], " (좌우 바꿈)" if c[1] else "", most, top * 100.0])
		if most > (2 if c[0].x > 1300 else 3) or top < 0.70: bad.append("자막이 얼굴을 가림 %s" % [c])
	print("대화 시험: ", "통과" if bad.is_empty() else "::error::실패 " + ", ".join(bad))

func _tap_at(at: Vector2, on: bool) -> InputEventScreenTouch:
	var e := InputEventScreenTouch.new()
	e.position = at
	e.pressed = on
	return e

# 말의 소리 (#86). --headless -- --test=voice --out=<폴더>: 물가와 화덕 옆에서 대화를 하나씩 실제 시간으로 하고,
# 말과 다른 소리를 따로 받아 적는다. 크기와 어긋남은 tools/check_voice.py가 잰다. 소리 파일이 없으면 그렇다고 적고 끝난다
func _voice() -> void:
	var out: String = args.get("out", "user://voice")
	DirAccess.make_dir_recursive_absolute(out)
	Engine.max_fps = 60
	var tk: Talk = main.talk
	var w: World = main.world
	if tk.voice.book.is_empty():
		print("목소리 시험: 소리가 없음 (make_voice.py를 먼저 돌린다)")
		return
	main.paused = true
	while not main.sound.awake: await get_tree().process_frame
	var rate := AudioServer.get_mix_rate()
	var info := []
	var bad := []
	for c in [["shore", "wife", "late", "wife-chat-barley"], ["hearth", "wife", "night", "wife-chat-sleep"], ["hall", "lady", "night", "lady-chat-bread"]]:
		tk.cancel()
		args["who"] = c[1]
		w.set_time(c[2])
		w.gusts = [{}, {}] as Array[Dictionary]
		w.gust_wait = INF
		main.hero.place(0.0, 12.0, 0.0)
		_set_cam(0.0, 0.14, 4.2)
		var p: Dictionary = _who(w.people)
		var n := 0
		while n < 3600 and (n < 30 or p.state == "walk" or (c[2] == "night" and not p.inside)):
			_step(1.0 / 30.0, IDLE)
			n += 1
		if c[0] == "shore": # 물가로 옮겨 세운다
			var at: Vector2 = main.sound._nearest2(Vector2(-6, 10))
			for k in 40:
				if w.can_be(at) and w.can_be(at + Vector2(0, -1.4)): break
				at.y -= 0.5
			p.pos = at
			w.people._place(p)
		var q := _beside(p, 0.0, 1.3)
		_reset_hero()
		main.hero.place(q.x, q.y, atan2(p.pos.x - q.x, p.pos.y - q.y))
		_set_cam(main.hero.yaw + PI + 0.4, 0.14, 4.2)
		for i in 4: _step(1.0 / 30.0, IDLE)
		var table := tk.lines.talks
		tk.lines.talks = table.filter(func(k): return k.id == c[3])
		main.interact.run(0)
		for i in 60:
			await get_tree().process_frame
			_step(1.0 / 60.0, IDLE)
		if not tk.busy():
			bad.append(c[0] + ": 말을 걸지 못함")
			tk.lines.talks = table
			continue
		tk.voice._wire()
		var caps := {}
		for b in ["Voice", "Outside", "Hearth"]:
			var cap := AudioEffectCapture.new()
			cap.buffer_length = 40.0
			AudioServer.add_bus_effect(AudioServer.get_bus_index(b), cap)
			caps[b] = cap
		var notes := []
		var last := Time.get_ticks_usec()
		var said := ""
		var rest := 1.5 # 앞뒤로 말이 없는 시간도 받아서 낮춘 정도를 잰다
		var state := "before"
		var cut := -1
		while true:
			await get_tree().process_frame
			var t := Time.get_ticks_usec()
			var dt := minf((t - last) / 1e6, 0.05)
			last = t
			_step(dt, IDLE)
			var l: Dictionary = tk.lines.line()
			if l.get("id", "") != said:
				if said != "": notes.append([(caps.Voice as AudioEffectCapture).get_pushed_frames(), "off", said])
				said = l.get("id", "")
				if said != "": notes.append([(caps.Voice as AudioEffectCapture).get_pushed_frames(), "on", said, tk.voice.secs(l)])
			if state == "before":
				rest -= dt
				if rest <= 0.0:
					main._press(1)
					state = "talk"
			elif state == "talk":
				if not tk.lines.answers().is_empty(): main._press(0)
				if not tk.lines.on:
					state = "after"
					rest = 1.5
			elif state == "after":
				rest -= dt
				if rest <= 0.0: # 다시 걸고, 말하는 도중에 끊는다
					main._press(1)
					state = "cut"
					rest = 1.2
			else:
				rest -= dt
				if rest <= 0.0 and cut < 0:
					cut = (caps.Voice as AudioEffectCapture).get_pushed_frames()
					main._press(0)
					rest = 0.6
				elif rest <= 0.0: break
		for b in caps:
			var f := FileAccess.open(out.path_join("%s-%s.f32" % [c[0], b]), FileAccess.WRITE)
			f.store_buffer((caps[b] as AudioEffectCapture).get_buffer((caps[b] as AudioEffectCapture).get_frames_available()).to_byte_array())
			f.close()
			var bi := AudioServer.get_bus_index(b)
			AudioServer.remove_bus_effect(bi, AudioServer.get_bus_effect_count(bi) - 1)
		info.append({"name": c[0], "rate": rate, "notes": notes, "cut": cut})
		tk.lines.talks = table
		tk.lines.cuts.clear()
	var f := FileAccess.open(out.path_join("voice.json"), FileAccess.WRITE)
	f.store_string(JSON.stringify(info))
	f.close()
	print("목소리를 받아 적음: ", "끝" if bad.is_empty() else "::error::실패 " + ", ".join(bad))

# 버튼을 누르는 시험 (#67): 화면의 크기마다 버튼의 실제 크기와 자리, 조이스틱을 민 채 다른 손가락으로 누르기, 밖으로 끌어 그만두기,
# 누르는 사이에 할 일이 바뀌면 실행하지 않기, 버튼 위에서 시작한 손가락이 카메라를 돌리지 않기를 본다
func _pads() -> void:
	var bad := []
	var ui: InteractUI = main.act_ui
	var hits := []
	ui.chosen.disconnect(main._press)
	ui.chosen.connect(func(i): hits.append(i))
	var touch := func(i: int, p: Vector2, on: bool) -> void:
		var e := InputEventScreenTouch.new()
		e.index = i
		e.position = ui.get_global_transform_with_canvas() * p
		e.pressed = on
		main.input._input(e)
		ui._input(e)
	var drag := func(i: int, p: Vector2) -> void:
		var e := InputEventScreenDrag.new()
		e.index = i
		e.position = ui.get_global_transform_with_canvas() * p
		main.input._input(e)
		ui._input(e)
	for c in [[Vector2(1560, 720), false], [Vector2(1560, 720), true], [Vector2(1152, 720), false], [Vector2(1152, 720), true]]:
		main.input.set_anchors_and_offsets_preset(Control.PRESET_TOP_LEFT)
		ui.set_anchors_and_offsets_preset(Control.PRESET_TOP_LEFT)
		main.input.size = c[0]
		ui.size = c[0]
		main.input.set_swapped(c[1])
		for i in 12: ui.update(1.0 / 30.0, "아내", ["인사하기", "이야기하기"])
		var a := ui.pads[0].get_rect()
		var b := ui.pads[1].get_rect()
		var stick := Rect2(main.input.rest - Vector2.ONE * main.input.radius, Vector2.ONE * main.input.radius * 2.0)
		print("화면 %s, 버튼 %s와 %s, 높이 %.1f mm" % [ui.size, a, b, a.size.y / ui._mm()])
		if a.size.y / ui._mm() < 9.6: bad.append("버튼이 작음")
		for q in [a, b]:
			if not Rect2(Vector2.ZERO, ui.size).encloses(q) or q.intersects(stick): bad.append("버튼의 자리")
		if a.intersects(b): bad.append("버튼이 겹침")
		if main.input._is_stick_side(a.get_center().x): bad.append("버튼이 조이스틱 쪽에 있음")
		hits.clear()
		touch.call(0, main.input.rest, true)
		drag.call(0, main.input.rest + Vector2(0, -50))
		touch.call(1, b.get_center(), true)
		drag.call(1, b.get_center() + Vector2(5, 3))
		touch.call(1, b.get_center(), false)
		if hits != [1] or main.input.stick == null: bad.append("조이스틱을 민 채 누르기 %s" % [hits])
		touch.call(0, main.input.rest, false)
		main.input.take_look()
		touch.call(0, a.get_center(), true)
		drag.call(0, a.get_center() + Vector2(0, -260))
		touch.call(0, a.get_center() + Vector2(0, -260), false)
		if hits != [1]: bad.append("밖으로 끌어 그만두기 %s" % [hits])
		if main.input.take_look().y != 0.0: bad.append("버튼을 누른 손가락이 카메라를 돌림")
		touch.call(0, a.get_center(), true)
		ui.update(1.0 / 30.0, "", ["눕기", ""])
		touch.call(0, a.get_center(), false)
		if hits != [1]: bad.append("바뀐 할 일을 실행함 %s" % [hits])
		for i in 12: ui.update(1.0 / 30.0, "", ["", ""])
		touch.call(0, a.get_center(), true)
		touch.call(0, a.get_center(), false)
		if hits != [1] or ui.shown[0] != "": bad.append("숨긴 버튼이 눌림")
	print("버튼 시험: ", "통과" if bad.is_empty() else "::error::실패 " + ", ".join(bad))

# 말을 거는 장면을 굽는다. --who=, --time=, --season=, --off=(상대의 앞에서 도는 각), --shots=near,over,bust,face
func _talkfilm() -> void:
	var out: String = args.get("out", "user://talk")
	DirAccess.make_dir_recursive_absolute(out)
	var dt := 1.0 / 30.0
	RenderingServer.render_loop_enabled = false # 그림을 남길 때만 그린다 (GPU가 없는 환경에서 빨라진다)
	main.paused = true
	if args.has("season"): main.world.set_season(args.season)
	main.world.set_time(args.get("time", "late"))
	var p: Dictionary = _who(main.world.people)
	var n := 0
	while n < 60 or (n < 3600 and (p.state == "walk" or (main.world.day_k < People.NIGHT and not p.inside))):
		_step(dt, IDLE)
		n += 1
	var q := _beside(p, float(args.get("off", "0")), 1.4)
	var d: Vector2 = p.pos - q
	_reset_hero()
	main.hero.place(q.x, q.y, atan2(d.x, d.y))
	_set_cam(main.hero.yaw + PI + float(args.get("yaw", "0.4")), 0.14, 4.2)
	for i in 30: _step(dt, IDLE)
	var tag := "%s-%s" % [args.get("who", "wife"), args.get("time", "late")]
	var tk: Talk = main.talk
	if args.has("say"): tk.lines.talks = tk.lines.talks.filter(func(k): return k.id == args.say) # --say=<대화의 id>: 그 대화만 한다
	for sh in String(args.get("shots", "near,over,bust,face")).split(","): # face:12는 이야기를 고르고 12초 뒤
		var s := sh.get_slice(":", 0)
		if s != "near" and not main.talk.busy():
			main.interact.run(0)
			for i in 75: _step(dt, IDLE)
		if s == "bust" or s == "face":
			main.talk.act = null
			main.talk.press(0 if s == "bust" else 1)
			for i in (int(float(sh.get_slice(":", 1)) * 30.0) if ":" in sh else (50 if s == "bust" else 65)): _step(dt, IDLE)
			if sh.get_slice_count(":") > 2: # face:2:-60은 이야기를 고르고 2초 뒤, 손가락으로 돌린 것처럼 카메라를 -60도 돌린다
				main.talk.orbit.x = deg_to_rad(float(sh.get_slice(":", 2)))
				for i in 75: _step(dt, IDLE)
		elif s == "over":
			main.talk.act = null
			for i in 60: _step(dt, IDLE)
		if s == "ask": # 대답을 고르는 때
			tk.act = null
			tk.press(1)
			for i in 900:
				_step(dt, IDLE)
				if not tk.lines.answers().is_empty(): break
			for i in 10: _step(dt, IDLE)
		RenderingServer.render_loop_enabled = true
		for i in 3:
			_step(0.0001, IDLE)
			await RenderingServer.frame_post_draw
		var file := "%s-%s.png" % [tag, sh.replace(":", "")]
		_save(out.path_join(file))
		_face_seen(p, file)
		RenderingServer.render_loop_enabled = false
	RenderingServer.render_loop_enabled = true

# 얼굴을 어디서 보고 있는지 적는다: 얼굴이 향한 쪽에서 카메라까지의 각(옆, 위아래), 화면에서 머리 가운데의 자리, 1 m의 화소.
# 영상이나 그림의 같은 각도와 나란히 놓을 때 쓴다 (pipeline/body/talkview.py)
func _face_seen(p: Dictionary, file: String) -> void:
	var sk: Skeleton3D = p.sk
	var at: Transform3D = sk.global_transform * sk.get_bone_global_pose(p.head) * sk.get_bone_global_rest(p.head).affine_inverse()
	var mid: Vector3 = at * (sk.get_bone_global_rest(p.head).origin + Vector3(0, 0.07, 0.03))
	var cam: Camera3D = main.camera
	var to: Vector3 = at.basis.orthonormalized().inverse() * (cam.global_position - mid).normalized()
	var px := cam.unproject_position(mid)
	print("SEEN %s yaw %.2f pitch %.2f x %.1f y %.1f px_per_m %.1f dist %.3f view %.0f" % [file, rad_to_deg(atan2(to.x, to.z)), rad_to_deg(asin(clampf(to.y, -1.0, 1.0))),
		px.x, px.y, (cam.unproject_position(mid + cam.global_basis.y * 0.1) - px).length() * 10.0, cam.global_position.distance_to(mid), main.get_viewport().get_visible_rect().size.y])

# 노 젓기의 조작을 시험한다 (#61): 빨라지고 느려지는 시간, 도는 시간, 손과 노의 사이, 아무렇게나 몰 때 뭍과 선착장과 바위를 뚫거나
# 끼지 않는지, 카메라가 튀지 않는지, 돌아와 내릴 수 있는지. --minutes=아무렇게나 모는 시간(분), --out=<파일>에 다닌 자리를 적는다
func _row() -> void:
	var r: BoatRide = main.ride
	var h: Hero = main.hero
	var dt := 1.0 / 30.0
	var bad := []
	var stick := {"x": 0.0, "y": 0.0, "m": 0.0, "run": false}
	h.place(r.stand.x, r.stand.y - 0.6, 0.0)
	main.input.override = stick
	main._update_camera(0.0, true)
	for i in 12: main.step(dt)
	if main.interact.labels() != ["원해로 나가기", ""] or not main.world.can_be(r.stand): bad.append("버튼 %s" % [main.interact.labels()])
	main._press(0)
	for i in int((BoatRide.FADE * 2.0 + BoatRide.HOLD) / dt) + 8: main.step(dt)
	if r.phase != "go" or r.dark > 0.0 or not main.sea.on: bad.append("타기")
	print("밝아질 때 배의 빠르기 %.2f m/s, 저절로 젓기 %s" % [r.v, r.going])
	var s := {"gap": 0.0, "gap_at": "", "deep": -INF, "deep_at": Vector2.ZERO, "jerk": 0.0, "jerk_at": "", "prev": null, "vel": null, "far": 0.0, "foot": null, "slip": 0.0, "skim": 9.0, "dip": [9.0, -9.0]}
	var track := []
	var go := func(x: float, y: float, run: bool, secs: float) -> void:
		stick.x = x
		stick.y = y
		stick.m = minf(Vector2(x, y).length(), 1.0)
		stick.run = run
		for i in int(secs / dt):
			main.step(dt)
			if maxf(r.row.gap[0], r.row.gap[1]) > s.gap:
				s.gap = maxf(r.row.gap[0], r.row.gap[1])
				s.gap_at = "젓는 때 %.2f 세기 %s v %.1f 도는 빠르기 %.2f 막힘 %s" % [r.row.phase, r.row.amp, r.v, r.turn, r.blocked]
			var ft: Vector3 = main.world.yard.boats[0][0].transform.affine_inverse() * h.bone_world("foot.L") # 발이 배의 바닥에 붙어 있는지
			if s.foot == null: s.foot = ft
			s.slip = maxf(s.slip, ft.distance_to(s.foot))
			for k in 2: # 날이 당길 때 물에 잠기고, 되돌릴 때 물결을 치지 않는지
				if absf(r.row.amp[k]) < 0.4: continue
				var gap: float = r.row.blade[k].y - main.sea.height(Vector2(r.row.blade[k].x, r.row.blade[k].z))
				var kd := Rowing.dip(r.row.phase)
				if kd <= 0.0: s.skim = minf(s.skim, gap)
				elif kd >= 1.0: s.dip = [minf(s.dip[0], -gap), maxf(s.dip[1], -gap)]
			for q in BoatRide.HULL:
				var p: Vector2 = r.at + Vector2(q.x * cos(r.yaw) + q.y * sin(r.yaw), -q.x * sin(r.yaw) + q.y * cos(r.yaw))
				var b: float = r.block(p)
				if b > s.deep:
					s.deep = b
					s.deep_at = p
			var c: Vector3 = main.camera.position
			if s.prev != null:
				var vel: Vector3 = (c - s.prev) / dt
				if s.vel != null and (vel - s.vel).length() > s.jerk:
					s.jerk = (vel - s.vel).length()
					s.jerk_at = "%.0f, %.0f 막힘 %s yaw %.2f cam %.2f dist %.2f clear %.2f ground %.2f eye %s v %.2f" % [r.at.x, r.at.y, r.blocked, r.yaw, main.cam.yaw, main.cam.dist, main.cam_clear, main.cam_ground, r.eye, r.v]
				s.vel = vel
			s.prev = c
			s.far = maxf(s.far, main.sea.outside(r.at))
			if i % 15 == 0: track.append([snappedf(r.at.x, 0.1), snappedf(r.at.y, 0.1)])
	# 곧장 나아가기
	go.call(0.0, -1.0, false, 1.0)
	var t0 := 1.0
	while r.v < 4.0 and t0 < 30.0:
		go.call(0.0, -1.0, false, 0.1)
		t0 += 0.1
	go.call(0.0, -1.0, false, 6.0)
	var a := r.at
	go.call(0.0, -1.0, false, 8.0)
	var mean := r.at.distance_to(a) / 8.0
	go.call(0.0, -1.0, true, 8.0)
	a = r.at
	go.call(0.0, -1.0, true, 8.0)
	var fast := r.at.distance_to(a) / 8.0
	a = r.at
	var t1 := 0.0
	while r.v > 1.3 and t1 < 60.0:
		go.call(0.0, 0.0, false, 0.1)
		t1 += 0.1
	print("4 m/s까지 %.1f초, 끝까지 밀 때 %.2f m/s, 달리기 %.2f m/s, 손을 놓고 낚시할 수 있는 1.3 m/s까지 %.1f초 %.0f m" % [t0, mean, fast, t1, r.at.distance_to(a)])
	if mean < 4.5 or t0 > 5.0 or t1 > 7.0: bad.append("빠르기")
	# 제자리에서 반 바퀴
	go.call(0.0, 0.0, false, 6.0)
	var y0 := r.yaw
	var tt := 0.0
	while absf(wrapf(r.yaw - y0, -PI, PI)) < 2.6 and tt < 40.0:
		go.call(0.0, 1.0, false, 0.1)
		tt += 0.1
	print("뒤로 돌기 %.1f초, 그동안 옮겨 간 거리와 빠르기 %.2f m/s" % [tt, r.vel.length()])
	print("벌어진 손 %.1f cm, 배에서 발이 움직인 거리 %.1f cm, 카메라의 빠르기가 한 장 사이에 바뀐 폭 %.3f m/s (%s)" % [s.gap * 100.0, s.slip * 100.0, s.jerk, s.jerk_at])
	print("날이 잠긴 깊이 %.0f~%.0f cm, 되돌릴 때 물 위로 %.0f cm" % [s.dip[0] * 100.0, s.dip[1] * 100.0, s.skim * 100.0])
	if s.slip > 0.03: bad.append("발")
	if s.dip[0] < 0.08 or s.dip[1] > 0.20 or s.skim < 0.04: bad.append("날")
	if s.gap > 0.02: bad.append("손")
	if s.jerk > 0.25: bad.append("카메라")
	# 아무렇게나 몰기: 2~9초마다 방향을 바꾼다. 다섯 번에 두 번은 바위섬을 향한다
	r.sail(Vector2(-250.0, -700.0), deg_to_rad(240.0))
	main.cam.yaw = r.yaw + PI
	s.prev = null
	s.vel = null
	s.foot = null
	var g := RandomNumberGenerator.new()
	g.seed = 61
	var left := float(args.get("minutes", "12")) * 60.0
	var stuck := []
	while left > 0.0:
		var secs := g.randf_range(2.0, 9.0)
		var an := g.randf() * TAU
		if g.randf() < 0.4: # 뭍이나 선착장 쪽
			var to := _nearest_rock(r.at, g.randf() * TAU) - r.at
			an = wrapf(main.cam.yaw + PI - atan2(to.x, to.y), -PI, PI)
		var p0 := r.at
		var y1 := r.yaw
		var to_go := Vector2(sin(main.cam.yaw + PI - an), cos(main.cam.yaw + PI - an)) # 미는 쪽. 바위를 향해 밀면 서 있는 것이 맞다
		var open := [3.0, 5.0, 8.0].all(func(d): return r.block(p0 + to_go * float(d)) < 0.0)
		go.call(sin(an), -cos(an), g.randf() < 0.3, secs)
		left -= secs
		if open and secs > 6.0 and p0.distance_to(r.at) < 0.3 and absf(wrapf(r.yaw - y1, -PI, PI)) < 0.1: stuck.append(r.at.snapped(Vector2.ONE * 0.1))
	print("아무렇게나 몰기: 막힌 곳으로 들어간 깊이 %.3f m (%.1f, %.1f), 가장 먼 곳 %.0f m, 벌어진 손 %.1f cm, 카메라 %.3f m/s (%s), 열린 쪽으로 밀어도 끼인 자리 %d %s" % [s.deep, s.deep_at.x, s.deep_at.y, s.far, s.gap * 100.0, s.jerk, s.jerk_at, stuck.size(), stuck.slice(0, 6)])
	if s.deep > 0.02: bad.append("뚫음")
	if s.gap > 0.02: bad.append("손(아무렇게나) " + s.gap_at)
	if not stuck.is_empty(): bad.append("끼임")
	stick.m = 0.0
	main.sea.menu.home()
	for i in int((BoatRide.FADE * 2.0 + BoatRide.HOLD) / dt) + 8: main.step(dt)
	var p1 := h.position
	if p1.distance_to(Vector3(r.stand.x, p1.y, r.stand.y)) > 0.3 or r.dark > 0.0: bad.append("선착장에 서기")
	stick.x = 0.0
	stick.y = -1.0
	stick.m = 0.5
	stick.run = false
	main.cam.yaw = 0.0
	for i in 60: main.step(dt)
	if h.position.distance_to(p1) < 0.8 or h.use_on or h.afloat or r.phase != "": bad.append("내린 뒤")
	if args.has("out"):
		var fa := FileAccess.open(args.out, FileAccess.WRITE)
		fa.store_string(JSON.stringify(track))
	print("노 젓기 시험: ", "통과" if bad.is_empty() else "::error::실패 " + ", ".join(bad))

# 둘레 여덟 쪽을 더듬어 가장 가까운 뭍의 자리를 찾는다. 없으면 a 쪽으로 멀리
func _nearest_rock(p: Vector2, a: float) -> Vector2:
	for d in [15.0, 30.0, 60.0, 120.0, 240.0]:
		for i in 16:
			var q := p + Vector2(cos(a + TAU * i / 16.0), sin(a + TAU * i / 16.0)) * float(d)
			if main.sea.ground(q) > 0.0: return q
	return p + Vector2(cos(a), sin(a)) * 100.0

# 노를 젓는 모습을 굽는다 (#61): --cams=방위:거리:높낮이,... (뱃머리에서 잰 도, m, 도), --n=장 수, --every=몇 프레임마다, --stick=x:y(세기 1), --at=길의 몇 m, --warm=굽기 전에 젓는 초
# --look=hand이면 +x 쪽 손을, oar이면 +x 쪽 날을 본다
func _rowfilm() -> void:
	var out: String = args.get("out", "user://row")
	DirAccess.make_dir_recursive_absolute(out)
	var r: BoatRide = main.ride
	var st := String(args.get("stick", "0:-1")).split_floats(":")
	var stick := {"x": st[0], "y": st[1], "m": minf(Vector2(st[0], st[1]).length(), 1.0), "run": args.get("run", "") == "1"}
	_to_sea()
	main.cam.yaw = r.yaw + PI
	var dt := 1.0 / 30.0
	for i in int(float(args.get("warm", "4")) * 30.0): _step(dt, stick)
	var cams := String(args.get("cams", "150:5:12")).split(",")
	for i in int(args.get("n", "8")):
		for j in int(args.get("every", "8")): _step(dt, stick)
		for c in cams.size():
			var q := cams[c].split_floats(":")
			var tf: Transform3D = main.world.yard.boats[0][0].transform
			var to: Vector3 = tf * Vector3(0, 0.75, -0.3)
			var what := String(args.get("look", ""))
			if what == "hand": to = main.hero.rig.sk.global_transform * main.hero.rig.sk.get_bone_global_pose(main.hero.rig.sk.find_bone("middle.01.R")).origin
			if what == "oar": to = r.row.blade[0]
			var a := r.yaw + deg_to_rad(q[0])
			main.camera.look_at_from_position(to + Vector3(sin(a) * cos(deg_to_rad(q[2])), sin(deg_to_rad(q[2])), cos(a) * cos(deg_to_rad(q[2]))) * q[1], to)
			main.world.update_reflection(main.camera)
			await RenderingServer.frame_post_draw
			await RenderingServer.frame_post_draw
			_save(out.path_join("c%d-%02d.png" % [c, i]))
		if args.get("wake", "") == "1": # 자취의 그림을 따로 저장하고 값의 범위를 적는다
			var wi: Image = r.wake.vp.get_texture().get_image()
			var hi := Vector3(-1e9, -1e9, -1e9)
			for y in range(0, wi.get_height(), 4):
				for x in range(0, wi.get_width(), 4):
					var cc := wi.get_pixel(x, y)
					hi = Vector3(maxf(hi.x, cc.r), maxf(hi.y, cc.g), maxf(hi.z, cc.b))
			print("자취 on %s 점 %d 고리 %d 형식 %d 큰 값 %s" % [r.wake.on, r.wake.pts.size(), r.wake.rings.size(), wi.get_format(), hi])
			wi.convert(Image.FORMAT_RGB8)
			wi.save_png(out.path_join("wake-%02d.png" % i))
		print("%02d phase %.2f amp %.2f %.2f v %.2f turn %.2f gap %.3f %.3f" % [i, r.row.phase, r.row.amp.x, r.row.amp.y, r.v, r.turn, r.row.gap[0], r.row.gap[1]])

# 낚시(#62)의 시험. 배를 물 가운데에 세우고 줄을 내려 여러 마리를 낚는다. 줄이 손에서 끊기거나 배를 뚫지 않는지, 놓쳤을 때와 그만둘 때,
# 낚아 온 것이 덕장에 걸리는지 본다
func _fish() -> void:
	var r: BoatRide = main.ride
	var f: Fishing = r.fish
	var dt := 1.0 / 30.0
	var bad := []
	var stick := {"x": 0.0, "y": 0.0, "m": 0.0, "run": false}
	main.input.override = stick
	_to_sea()
	f.rng.seed = int(args.get("seed", "62"))
	var s := {"gap": 0.0, "gap_at": "", "hull": 0.0, "hull_at": "", "deck": 0.0, "deck_at": "", "jump": 0.0, "jump_at": "", "cam": 0.0, "prev": null, "was": null, "vel": null}
	var boat: Dictionary = main.world.yard.boat_info
	var tick := func() -> void:
		main.step(dt)
		if not f.busy() or f.w < 1.0: 
			s.prev = null
			s.was = null
			return
		var at := "%s %.2f" % [f.phase, f.t]
		var g := maxf(r.row.gap[0], r.row.gap[1])
		if g > s.gap:
			s.gap = g
			s.gap_at = "%s 손 %d" % [at, 0 if r.row.gap[0] > r.row.gap[1] else 1]
		# 줄의 점이 배의 널보다 안쪽에 들어갔는지: 물낯과 뱃전 사이에서 뱃전의 바깥면까지 잰다
		var inv: Transform3D = main.world.yard.boats[0][0].transform.affine_inverse()
		for i in range(0, 14):
			for k in 4:
				var q: Vector3 = inv * (f.pts[i] as Vector3).lerp(f.pts[i + 1], k / 4.0)
				if q.y < 0.40 and q.y > -0.24 and not (f.phase == "lift" and f.t > 0.6):
					var wide := lerpf(0.665, 0.813, clampf(q.y / 0.40, 0.0, 1.0)) if q.y > 0.0 else 0.665 * sqrt(1.0 + q.y / 0.31)
					if wide - q.x > s.hull:
						s.hull = wide - q.x
						s.hull_at = "%s 점 %d %s" % [at, i, q]
		# 낚은 것이 배의 널을 뚫지 않는지: 뱃전을 넘는 동안 꼬리가 뱃전보다 위에 있어야 한다
		if f.phase == "lift" and not f.live.is_empty():
			var n: MeshInstance3D = f.live.node
			for z in [-0.5, -0.35, -0.2, 0.0, 0.3, 0.5]:
				var q: Vector3 = inv * (n.global_transform * Vector3(0, 0, z))
				if q.x > 0.72 and q.x < 0.90 and 0.43 - q.y > s.deck:
					s.deck = 0.43 - q.y
					s.deck_at = "%s z %.2f" % [at, z]
			var c: Vector3 = inv * n.global_position
			if s.prev != null and c.distance_to(s.prev) > s.jump:
				s.jump = c.distance_to(s.prev)
				s.jump_at = at
			s.prev = c
		else: s.prev = null
		var cp: Vector3 = main.camera.position
		if s.was != null:
			var v: Vector3 = (cp - s.was) / dt
			if s.vel != null: s.cam = maxf(s.cam, (v - (s.vel as Vector3)).length())
			s.vel = v
		else: s.vel = null
		s.was = cp
	var till := func(p: String, most: float) -> float:
		var n := 0.0
		while f.phase != p and n < most:
			tick.call()
			n += dt
		if f.phase != p: bad.append("%s에 이르지 못함 (%s)" % [p, f.phase])
		return n
	for i in 30: tick.call()
	if not f.can(): bad.append("줄 내리기의 단추가 뜨지 않음 (빠르기 %.2f, 깊이 %.1f)" % [r.v, -main.world.height(r.at.x, r.at.y)])
	if main.ride.labels()[0] != "줄 내리기": bad.append("단추 %s" % [main.ride.labels()])
	main._press(0)
	var names := []
	var times := []
	for k in int(args.get("n", "6")):
		if k > 0:
			till.call("hold", 10.0)
			main._press(0)
		var a: float = till.call("jig", 20.0)
		var b := 0.0
		if k == 1: # 한 번은 놓친다
			while f.bite <= 0.0 and b < 40.0:
				tick.call()
				b += dt
			while f.bite > 0.0: tick.call()
			if f.phase != "jig": bad.append("놓친 뒤 %s" % f.phase)
		while f.bite <= 0.0 and b < 60.0:
			tick.call()
			b += dt
		for i in 20: tick.call()
		main._press(0)
		if f.phase != "haul": bad.append("당겼는데 %s" % f.phase)
		names.append("%s %.0f cm" % [f.live.get("kind", "?"), 100.0 * float(f.live.get("len", 0.0))])
		var c: float = till.call("lift", 40.0)
		var d: float = till.call("land", 5.0)
		times.append("%.0f/%.0f/%.0f/%.1f" % [a, b, c, d])
	till.call("hold", 10.0)
	print("낚은 것 %s, 가라앉기/기다리기/끌어올리기/들이기 %s초" % [names, times])
	if f.caught.size() != int(args.get("n", "6")): bad.append("배에 실린 수 %d" % f.caught.size())
	# 줄을 내린 채로 조이스틱을 밀면 줄을 걷고 젓는다
	main._press(0)
	till.call("jig", 20.0)
	stick.y = -1.0
	stick.m = 1.0
	var e := 0.0
	while f.busy() and e < 20.0:
		main.step(dt)
		e += dt
	for i in 90: main.step(dt)
	print("줄을 걷고 노를 잡기까지 %.1f초, 3초 뒤의 빠르기 %.2f m/s, 줄 %s 추 %s" % [e, r.v, f.line.visible, f.sinker.visible])
	if f.busy() or r.v < 0.3: bad.append("노로 돌아가기")
	if f.line.visible or f.sinker.visible: bad.append("줄이 남음")
	stick.y = 0.0
	stick.m = 0.0
	r.go_home()
	for i in 60: main.step(dt)
	var hung := 0
	for q in main.world.perf_groups.beach:
		if q is MeshInstance3D and q.material_override == f.dry_mat: hung += 1
	print("덕장에 걸린 수 %d, 배에 남은 수 %d" % [hung, f.caught.size()])
	if hung != int(args.get("n", "6")): bad.append("덕장")
	print("벌어진 손 %.1f cm (%s), 줄이 널로 파고든 깊이 %.1f cm (%s), 꼬리가 뱃전에 걸린 깊이 %.1f cm (%s)" % [s.gap * 100.0, s.gap_at, s.hull * 100.0, s.hull_at, s.deck * 100.0, s.deck_at])
	print("물고기가 한 장에 옮겨 간 거리 %.1f cm (%s), 카메라의 빠르기가 한 장 사이에 바뀐 폭 %.3f m/s" % [s.jump * 100.0, s.jump_at, s.cam])
	if s.gap > 0.02: bad.append("손")
	if s.hull > 0.02: bad.append("줄이 배를 뚫음")
	if s.deck > 0.02: bad.append("꼬리")
	if s.jump > 0.12: bad.append("물고기가 튐")
	if s.cam > 0.25: bad.append("카메라")
	print("낚시 시험: %s" % ("통과" if bad.is_empty() else "실패 %s" % [bad]))

# 낚시의 모습을 굽는다. --shots=단계:그 단계에서 흐른 초,… (bite는 물기 시작한 뒤로), --cams=game 또는 방위:거리:높낮이,… --look=hand|water|deck
func _fishfilm() -> void:
	var out: String = args.get("out", "user://fish")
	DirAccess.make_dir_recursive_absolute(out)
	var r: BoatRide = main.ride
	var f: Fishing = r.fish
	var stick := {"x": 0.0, "y": 0.0, "m": 0.0, "run": false}
	_to_sea()
	f.rng.seed = int(args.get("seed", "62"))
	main.cam.yaw = r.yaw + PI + float(args.get("yaw", "0"))
	main.cam.pitch = 0.20
	main.cam.dist = 5.4
	var dt := 1.0 / 30.0
	main.input.override = stick
	for i in 60: _step(dt, stick)
	f.start()
	var n := 0
	for sh in String(args.get("shots", "set:0.6,sink:0.8,jig:2,bite:0.3,haul:2,lift:0.4,lift:1,land:0.5")).split(",", false):
		var q := sh.split(":")
		var guard := 0
		while guard < 4000:
			var on: bool = (f.bite > 0.0 and Fishing.NIBBLE - f.bite >= float(q[1])) if q[0] == "bite" else ((f.phase == "haul" and f.depth < float(q[1])) if q[0] == "deep" else (f.phase == q[0] and f.t >= float(q[1]) - 1e-4))
			if on: break
			if f.phase == "hold": f.press(0)
			if f.phase == "jig" and f.wait > 4.0: f.wait = 4.0
			if f.bite > 0.0 and f.bite < 1.2 and q[0] != "bite": f.press(0)
			_step(dt, stick)
			if f.phase in ["lift", "land"]: await RenderingServer.frame_post_draw # 튀는 물방울은 그린 장마다 나아간다
			guard += 1
		for k in (int(q[2]) if q.size() > 2 else 0): # 이어진 장: 깜박임을 잴 때 쓴다
			_step(dt, stick)
			await RenderingServer.frame_post_draw
			_save(out.path_join("s%03d.png" % k))
		for c in String(args.get("cams", "game")).split(","):
			if c != "game":
				var e := c.split_floats(":")
				var tf: Transform3D = main.world.yard.boats[0][0].transform
				var to: Vector3 = tf * Vector3(0.30, 0.55, -0.45)
				match String(args.get("look", "")):
					"hand": to = r.row.grip[0]
					"left": to = r.row.grip[1]
					"water": to = tf * f.enter
					"deck": to = tf * Vector3(0.05, 0.15, -1.0)
				var a := r.yaw + deg_to_rad(e[0])
				main.camera.look_at_from_position(to + Vector3(sin(a) * cos(deg_to_rad(e[2])), sin(deg_to_rad(e[2])), cos(a) * cos(deg_to_rad(e[2]))) * e[1], to)
				main.world.update_reflection(main.camera)
			await RenderingServer.frame_post_draw
			await RenderingServer.frame_post_draw
			_save(out.path_join("f%02d.png" % n))
			print("%02d %s %s t %.2f depth %.2f wait %.1f gap %.3f %.3f enter %s" % [n, sh, f.phase, f.t, f.depth, f.wait, r.row.gap[0], r.row.gap[1], f.enter])
			n += 1
	if args.has("haul"): await _fishhaul(out, int(args.haul))

# 원해(#75)로 나가 스틱을 준 채 흐르게 하고 굽는다: --from=초 --every=초 --count=장수 --stick=x:y:m --cams=game 또는 방위:거리:올려본각,...
# --seq=장수: 이어진 장도 굽는다 (지글거림을 잴 때). --rough=너울:바람, --head=뱃머리(도), --sea=이름:값,...
func _to_sea() -> void:
	var s: Sea = main.sea
	if args.has("rough"):
		var q := str(args.rough).split_floats(":")
		s.heave = q[0]
		s.breeze = q[1]
		s.fixed = true
	if args.has("ship") or args.get("test", "") == "crew": RaidShip.fit(main) # 낚싯배 대신 레이드 배 (#64)
	s.enter()
	for kv in String(args.get("sea", "")).split(",", false):
		var pv: PackedStringArray = kv.split(":")
		s.mat.set_shader_parameter(pv[0], float(pv[1]))
	if args.has("dry"): s.wx.visible = false # 비와 눈을 숨기고 물만 본다
	if args.has("eyek"): Sea.EYE_K = float(args.eyek)
	if args.has("fogk"): s._fog(float(args.fogk))
	for kv in String(args.get("coast", "")).split(",", false):
		var pv: PackedStringArray = kv.split(":")
		s.coast_mat.set_shader_parameter(pv[0], float(pv[1]))
	var e: Array = s.info.enter
	_sea_spot(str(args.get("at", "%f:%f" % [e[0], e[1]])) + ":" + str(args.get("head", str(180.0 - float(e[2])))))

# x:z:뱃머리의 각(도, 180이 북쪽, -90이 서쪽)
func _sea_spot(spot: String) -> void:
	var at := spot.split_floats(":")
	main.ride.sail(Vector2(at[0], at[1]), deg_to_rad(at[2]))
	main.cam.yaw = main.ride.yaw + PI + deg_to_rad(float(args.get("yaw", "0")))
	main.cam.pitch = float(args.get("pitch", "0.16"))
	main.cam.dist = float(args.get("dist", "5.8"))

# 레이드 배의 노 젓는 사람을 굽는다 (#64). 주인공의 뼈대에 노 하나를 쥔 자세를 잡고, 가벼운 모델(pipeline/crew/rower.py)의
# 꼭짓점이 간 자리를 때마다 적는다. crew.gd가 읽는다. --src=rower.glb --out=폴더
func _bakecrew() -> void:
	const FRAMES := 32
	const REST := 8
	_to_sea()
	for i in 20: _step(1.0 / 30.0, IDLE)
	var hero: Hero = main.hero
	var row: Rowing = main.ride.row
	var sk: Skeleton3D = hero.rig.sk
	var doc := GLTFDocument.new()
	var st := GLTFState.new()
	if doc.append_from_file(str(args.src), st) != OK:
		print("::error::모델을 읽지 못함")
		return
	var scene := doc.generate_scene(st)
	var body: MeshInstance3D = scene.find_children("*", "MeshInstance3D", true, false)[0]
	var arr: Array = body.mesh.surface_get_arrays(0)
	var skin: Skin = body.skin
	var own: Skeleton3D = body.get_parent()
	var bone := PackedInt32Array()
	for i in skin.get_bind_count():
		var n := String(skin.get_bind_name(i))
		if n == "": n = own.get_bone_name(skin.get_bind_bone(i))
		bone.append(sk.find_bone(n))
	if bone.has(-1): print("::error::뼈대가 다름")
	var vs: PackedVector3Array = arr[Mesh.ARRAY_VERTEX]
	var ns: PackedVector3Array = arr[Mesh.ARRAY_NORMAL]
	var bi: PackedInt32Array = arr[Mesh.ARRAY_BONES]
	var bw: PackedFloat32Array = arr[Mesh.ARRAY_WEIGHTS]
	var per := bi.size() / vs.size()
	var w := vs.size() + 1
	var h := 2 * (FRAMES + 1) + REST + 1
	var pos := Image.create(w, h, false, Image.FORMAT_RGBAF)
	var nor := Image.create(w, h, false, Image.FORMAT_RGBA8)
	# 앉은 자리의 가운데가 원점이고, 사람은 고물(-z)을 본다
	var tf := Transform3D(Basis(), -row.seat)
	var d: Array = main.use.info.seat.center
	hero.position = -(Basis(Vector3.UP, PI) * Vector3(d[0], float(main.use.info.seat.height), -d[1]))
	hero.yaw = PI
	hero.target_yaw = PI
	hero.rotation.y = PI
	var drop := row.seat.y - 0.36 - row.floor_y # 걸상에서 배 바닥까지 0.36 m
	var far := 0.0
	var low := INF
	for y in h:
		var hold := []
		var to := {}
		if y < 2 * (FRAMES + 1):
			var p := float(y % (FRAMES + 1)) / FRAMES
			var lim := Crew.span(fposmod(p, 1.0))
			var o := Crew.oar(1.0, Crew.LOCK, fposmod(p, 1.0), lim.y if y > FRAMES else lim.x)
			hold = Crew.hands(o)
			to = {"lean": deg_to_rad(6.0 + 24.0 * Rowing.body(p)), "twist": -deg_to_rad(12.0) * Rowing.swing(p), "tilt": 0.0, "feet": 0.0, "floor": drop}
			to["look"] = Vector2(0.0, to.lean * 0.2)
		else: # 쉴 때: 두 손을 무릎에 얹고 숨을 쉰다
			var b := sin(TAU * (y - 2 * (FRAMES + 1)) / REST)
			hold = [[Vector3(0.17, 0.215, -0.42), Vector3(1, 0, -0.35).normalized()], [Vector3(-0.17, 0.215, -0.42), Vector3(-1, 0, -0.35).normalized()]]
			to = {"lean": deg_to_rad(15.0 + 0.8 * b), "twist": 0.0, "tilt": 0.0, "feet": 0.0, "floor": drop, "look": Vector2(0.0, 0.05)}
		hero.hold_use(0.0)
		row._sit(tf, hold, to)
		if maxf(row.gap[0], row.gap[1]) > 0.02: print("줄 %d: 바깥 손 %.1f cm, 안쪽 손 %.1f cm" % [y, row.gap[0] * 100.0, row.gap[1] * 100.0])
		far = maxf(far, maxf(row.gap[0], row.gap[1]))
		var m: Array[Transform3D] = []
		for i in bone.size(): m.append(sk.global_transform * sk.get_bone_global_pose(bone[i]) * skin.get_bind_pose(i))
		var nk := (sk.global_transform * sk.get_bone_global_pose(sk.find_bone("neck"))).origin
		pos.set_pixel(0, y, Color(nk.x, nk.y, nk.z))
		for v in vs.size():
			var a := Vector3.ZERO
			var n := Vector3.ZERO
			for k in per:
				var q := bw[v * per + k]
				if q <= 0.0: continue
				var t := m[bi[v * per + k]]
				a += t * vs[v] * q
				n += t.basis * ns[v] * q
			n = n.normalized() * 0.5 + Vector3.ONE * 0.5
			low = minf(low, a.y)
			pos.set_pixel(v + 1, y, Color(a.x, a.y, a.z))
			nor.set_pixel(v + 1, y, Color(n.x, n.y, n.z))
	pos.convert(Image.FORMAT_RGBAH)
	var raw := PackedByteArray()
	var uv: PackedVector2Array = arr[Mesh.ARRAY_TEX_UV]
	var co: PackedColorArray = arr[Mesh.ARRAY_COLOR]
	raw.append_array(uv.to_byte_array())
	for c in co: raw.append_array([c.r8, c.g8, c.b8, c.a8])
	raw.append_array((arr[Mesh.ARRAY_INDEX] as PackedInt32Array).to_byte_array())
	raw.append_array(pos.get_data())
	raw.append_array(nor.get_data())
	var out: String = args.get("out", "user://crew")
	DirAccess.make_dir_recursive_absolute(out)
	FileAccess.open(out.path_join("crew.bin"), FileAccess.WRITE).store_buffer(raw)
	FileAccess.open(out.path_join("crew.json"), FileAccess.WRITE).store_string(JSON.stringify({"verts": vs.size(), "index": (arr[Mesh.ARRAY_INDEX] as PackedInt32Array).size(), "size": [w, h], "frames": FRAMES, "rest": REST}))
	scene.free()
	print("노 젓는 사람: 꼭짓점 %d, 때 %d, %d KB, 손과 노의 틈 %.1f cm, 가장 낮은 곳 %.3f m" % [vs.size(), h, raw.size() / 1024, far * 100.0, low])

# 레이드 배를 젓는 시험 (#64): 배의 빠르기와 돌기, 당길 때 날이 잠긴 깊이, 되돌릴 때 물에 닿은 몫, 셈하는 시간. --ship=1과 함께 쓴다
func _crew() -> void:
	_to_sea()
	var r: BoatRide = main.ride
	var c: Crew = r.crew
	var dt := 1.0 / 30.0
	var deep := []
	var wet := 0
	var back := 0
	var us := 0
	var n := 0
	var at0 := r.at
	var yaw0 := r.yaw
	var bent := 0.0 # 조이스틱을 곧게 민 40초 동안 뱃머리가 돌아간 각. 26도 비켜 선 카메라 때문에 끝없이 돌던 흠을 본다
	var far := 0.0
	for i in 1500:
		var turn := i >= 1200
		_step(dt, {"x": 0.0, "y": -1.0, "m": 1.0, "run": false} if not turn else {"x": 1.0, "y": 0.0, "m": 1.0, "run": false})
		if i == 1199:
			far = r.at.distance_to(at0)
			bent = absf(rad_to_deg(wrapf(r.yaw - yaw0, -PI, PI)))
			print("곧게 민 동안 돌아간 각 %.1f도" % bent)
			print("40초를 저어 %.1f m/s, 간 거리 %.0f m" % [r.v, far])
		var tf: Transform3D = main.world.yard.boats[0][0].transform
		var t0 := Time.get_ticks_usec()
		c.step(0.0, tf, 1.0)
		us += Time.get_ticks_usec() - t0
		n += 1
		if i < 300: continue
		for k in c.list.size():
			var b: Vector3 = tf * (c.list[k][8] as Vector3) # 화면 없이 돌면 MultiMesh가 자리를 돌려주지 않는다
			var d: float = main.sea.height(Vector2(b.x, b.z)) - b.y
			var p := fposmod(c.phase + float(c.list[k][4]), 1.0)
			if p > 0.08 and p < Rowing.PULL - 0.08: deep.append(d)
			elif p > Rowing.PULL + 0.08 and p < 0.9:
				back += 1
				wet += int(d > 0.0)
	deep.sort()
	print("10초를 돌려 %.2f rad/s, %.1f m/s" % [r.turn, r.v])
	print("당길 때 날이 잠긴 깊이: 10%% %.2f, 가운데 %.2f, 90%% %.2f m. 되돌릴 때 물에 닿은 몫 %.1f%%. 셈 %.2f ms" % [deep[deep.size() / 10], deep[deep.size() / 2], deep[deep.size() * 9 / 10], 100.0 * wet / back, us / 1000.0 / n])
	var bad := []
	if r.v < 6.0 or far < 230.0: bad.append("배가 느림")
	if bent > 12.0: bad.append("곧게 밀어도 배가 돎")
	if deep[deep.size() / 10] < -0.05: bad.append("날이 물에 들지 않음")
	if wet > back * 0.10: bad.append("되돌리는 날이 물에 끌림")
	print("노 젓는 사람 시험: ", "통과" if bad.is_empty() else str(bad))

# 겨울 눈보라의 큰 파도를 뱃머리로 들이받는다: --test=ram [--ship=1] [--sail=1] [--off=맞바로 받는 쪽에서 비킨 각] [--set=이름:값,...]
# 앞뒤 기울기와 오르내림의 폭과 박자, 뱃전으로 넘는 물, 카메라의 여유와 튐, 화면에서 배가 오르내리는 폭을 잰다
func _ram() -> void:
	main.world.set_season("winter")
	_to_sea()
	main.world.mood = "cloud"
	main.world.apply_mood("cloud")
	var s: Sea = main.sea
	s.wx.settle()
	if args.has("heave"): s.wx.swell = float(args.heave)
	for kv in String(args.get("set", "")).split(",", false):
		var q := kv.split(":")
		match q[0]:
			"nod": s.nod = float(q[1])
			"lead": Sea.LEAD = float(q[1])
			"slope": BoatRide.SLOPE = float(q[1])
			"cam": BoatRide.NOD = float(q[1])
			"back": BoatRide.BACK = float(q[1])
			"clear": BoatRide.CLEAR = float(q[1])
			"eye": Sea.EYE_WILD = float(q[1])
			"tight": s.buoy.x = float(q[1])
			"up": s.buoy.y = float(q[1])
			"swells": for i in 3: Sea.LEADER[i] = float(q[1 + i])
			"long":
				s._k[0] = s._dir[0] * TAU / float(q[1])
				s._w[0] = sqrt(Sea.G * TAU / float(q[1]))
			"slam": main.ride.spray.bang = Vector2(float(q[1]), float(q[2]))
	var r: BoatRide = main.ride
	r.going = false
	r.sail(Vector2(800.0, -200.0), atan2(-Sea.WIND.x, -Sea.WIND.y) + deg_to_rad(float(args.get("off", "0"))))
	main.cam.yaw = r.yaw + PI
	main.cam.pitch = 0.20
	var dt := 1.0 / 30.0
	var rail := _rail()
	var tips := []
	var ups := []
	var seen := []
	var vs := []
	var over := -9.0
	var spill := 0
	var low := 9.0
	var ys := []
	var acc := 0.0
	var dives := []
	var rolls := []
	var yaw0 := r.yaw
	var n := 0
	var fwd := AHEAD_STICK
	if args.has("sail"): # 돛을 올리고 바람을 비스듬히 받으며 달린다 (--off=60쯤)
		r.rig.start()
		fwd = {"x": 0.0, "y": 0.0, "m": 0.0, "run": false}
	for i in 30 * 60:
		_step(dt, fwd)
		if i < 240: continue
		n += 1
		var tf: Transform3D = main.world.yard.boats[0][0].transform
		tips.append(rad_to_deg(asin(clampf(tf.basis.z.normalized().y, -1.0, 1.0))))
		rolls.append(absf(rad_to_deg(asin(clampf(tf.basis.x.normalized().y, -1.0, 1.0)))))
		ups.append(tf.origin.y)
		vs.append(r.v)
		if args.has("log") and i % 6 == 0:
			var f := Vector2(sin(r.yaw), cos(r.yaw))
			print("L %.1f 각 %.1f 물 %.1f 높이 %.2f 물높이 %.2f 뱃머리 %.0f도 빠르기 %.1f 잠김 %.2f 잠겨듦 %.1f" % [i * dt, tips[-1], rad_to_deg(atan2(s.height(r.at + f * 6.0) - s.height(r.at - f * 6.0), 12.0)), tf.origin.y, s.height(r.at), rad_to_deg(wrapf(r.yaw - atan2(-Sea.WIND.x, -Sea.WIND.y), -PI, PI)), r.v, r.spray._gap, r.spray.dive])
		var w := -9.0
		for q in rail:
			var g: Vector3 = tf * q
			w = maxf(w, s.height(Vector2(g.x, g.z)) - g.y)
		over = maxf(over, w)
		spill += int(w > 0.0)
		var p: Vector3 = main.camera.global_position
		low = minf(low, p.y - s.height(Vector2(p.x, p.z)))
		var mid := tf * Vector3(0, 0.5, 0)
		var c: Vector3 = main.camera.global_transform.affine_inverse() * mid
		seen.append(rad_to_deg(atan2(c.y, -c.z)))
		ys.append(p.y)
		if ys.size() > 3: acc = maxf(acc, absf(ys[-1] - 3.0 * ys[-2] + 3.0 * ys[-3] - ys[-4])) # 큰 파도에서는 오르내리는 빠르기가 크게 바뀐다. 그 바뀜이 갑작스러운지만 본다
		dives.append(r.spray.dive)
	var turns := 0
	for i in range(1, tips.size()): turns += int(tips[i - 1] < 0.0 and tips[i] >= 0.0)
	var pick := func(a: Array, k: float) -> float:
		var b := a.duplicate()
		b.sort()
		return b[int((b.size() - 1) * k)]
	print("큰 파도: 너울 %.2f, 이물이 들리는 각 %.1f도(열에 한 번 %.1f도), 숙는 각 %.1f도(%.1f도), 한 번 넘는 시간 %.1f초, 오르내림 %.1f m" % [s.heave, pick.call(tips, 1.0), pick.call(tips, 0.9), -pick.call(tips, 0.0), -pick.call(tips, 0.1), n * dt / maxf(turns, 1), pick.call(ups, 1.0) - pick.call(ups, 0.0)])
	print("  빠르기 %.1f~%.1f m/s, 물이 뱃전보다 %.2f m 아래, 뱃전으로 넘는 때 %.1f%%, 들이받은 횟수 %d, 물보라 %d조각, 잠겨 드는 빠르기 %.1f(열에 한 번), %.1f(백에 한 번) m/s" % [pick.call(vs, 0.0), pick.call(vs, 1.0), -over, 100.0 * spill / n, r.spray.slams, r.spray.made, pick.call(dives, 0.9), pick.call(dives, 0.99)])
	print("  카메라: 물 위로 최소 %.2f m, 튐 %.1f mm, 오르내림 %.1f m, 화면에서 배의 자리 %.1f~%.1f도, 옆으로 %.1f도, 뱃머리가 돌아간 각 %.0f도" % [low, acc * 1000.0, pick.call(ys, 1.0) - pick.call(ys, 0.0), pick.call(seen, 0.02), pick.call(seen, 0.98), pick.call(rolls, 1.0), rad_to_deg(wrapf(r.yaw - yaw0, -PI, PI))])
	var bad := []
	var head := absf(float(args.get("off", "0"))) < 45.0 and not args.has("sail") # 기울기와 물보라는 맞바로 들이받을 때에만 따진다
	if head and pick.call(tips, 1.0) < 12.0 or head and -pick.call(tips, 0.0) < 12.0: bad.append("파도를 타고 넘는 기울기가 작음")
	if over > 0.35: bad.append("물이 뱃전을 넘음")
	if low < 0.5: bad.append("카메라가 물에 가까움")
	if acc > 0.0020: bad.append("카메라가 튐")
	if head and r.spray.slams < 5: bad.append("물보라가 튀지 않음")
	# 섬의 메시는 물 밑 5 m에서 끝난다. 물결이 모두 겹쳐 꺼져도 그 밑동이 드러나지 않아야 한다
	var dip := 0.0
	for w in s.packed: dip += w.w
	var c: Dictionary = s.info.calm
	var area := Rect2(c.x0, c.z0, (c.nx - 1) * c.step, (c.nz - 1) * c.step) # 배가 다니는 범위에서 700 m까지. 더 먼 물은 평평하게 그린다
	var bare := 0
	var most := 0.0
	for m in s.lands:
		for v in m.mesh.surface_get_arrays(0)[Mesh.ARRAY_VERTEX]:
			if v.y > -4.9 or not area.has_point(Vector2(v.x, v.z)): continue
			var d: float = dip * s.calm(Vector2(v.x, v.z))
			most = maxf(most, d)
			bare += int(d > 4.9)
	print("  섬의 밑동: 가장 깊은 골 %.1f m, 섬의 가장자리에서는 %.1f m, 드러날 수 있는 점 %d" % [dip, most, bare])
	if bare > 0: bad.append("파도의 골에서 섬의 밑동이 드러남")
	print("큰 파도 시험: ", "통과" if bad.is_empty() else str(bad))

const AHEAD_STICK := {"x": 0.0, "y": -1.0, "m": 1.0, "run": false}

# 뱃전을 따라 놓은 점들 (배의 자리로)
func _rail() -> Array:
	var rail := []
	if RaidShip.on():
		var hull := PackedVector3Array()
		var m: Mesh = main.world.yard.boats[0][0].mesh
		for k in m.get_surface_count(): hull.append_array(m.surface_get_arrays(k)[Mesh.ARRAY_VERTEX])
		for k in 25:
			var z := lerpf(-8.4, 8.4, k / 24.0)
			for sd in [-1.0, 1.0]:
				var wide := 0.0
				for v in hull: if absf(v.z - z) < 0.45 and v.y < 2.2: wide = maxf(wide, v.x * sd)
				var top := -9.0
				for v in hull: if absf(v.z - z) < 0.45 and v.x * sd > wide - 0.12: top = maxf(top, v.y)
				rail.append(Vector3(sd * wide, top, z))
	else:
		for k in 13:
			var z := lerpf(-2.6, 2.6, k / 12.0)
			var hb := pow(maxf(1.0 - pow(absf(z) / 3.1, 2.3), 0.0), 0.8)
			for sd in [-1.0, 1.0]: rail.append(Vector3(sd * 0.80 * hb, 0.45 + 0.55 * pow(absf(z) / 3.1, 2.0), z))
	return rail

# 배가 얼마나 빨리 붙고, 처음 보이는 새 떼의 거리(600 m)를 몇 초에 가는지. --ship=1은 레이드 배, --sail=1은 돛 (옆뒤 45도의 바람)
func _seapace() -> void:
	_to_sea()
	var dt := 1.0 / 30.0
	var r: BoatRide = main.ride
	main.sea.fixed = true
	main.sea.breeze = 0.72
	r.going = false
	r.sail(OPEN_SEA, atan2(Sea.WIND.x, Sea.WIND.y) - deg_to_rad(45.0) if args.has("sail") else r.yaw)
	main.cam.yaw = r.yaw + PI
	if args.has("sail"): r.rig.start()
	var go := {"x": 0.0, "y": -1.0, "m": 1.0, "run": args.has("run")}
	var line := ""
	var s := 0.0
	var peak := 0.0
	for i in 30 * 200:
		_step(dt, IDLE if args.has("sail") else go)
		s += r.vel.length() * dt
		peak = maxf(peak, r.v)
		if i in [59, 119, 179, 299, 449, 599, 899]: line += " %d초 %.1f m/s(%.0f m)" % [(i + 1) / 30, r.v, s]
		if s >= 600.0:
			line += ", 600 m까지 %.0f초" % ((i + 1) * dt)
			break
	print("빠르기:", line, ", 가장 빠를 때 %.1f m/s" % peak)
	var y0 := r.yaw
	var t := 0.0
	while absf(wrapf(r.yaw - y0, -PI, PI)) < PI / 2.0 and t < 40.0:
		_step(dt, {"x": 1.0, "y": 0.0, "m": 1.0, "run": false})
		t += dt
	print("90도를 도는 데 %.1f초, 그때 %.1f m/s, 자리 %.0f, %.0f" % [t, r.v, r.at.x, r.at.y])

# 자동 항해: 고른 곳까지 바위에 닿지 않고 가는지, 다 와서 서는지, 사람이 밀면 바로 멈추는지, 둘러보기가 이어지는지. --ship=1은 레이드 배
func _auto() -> void:
	_to_sea()
	var r: BoatRide = main.ride
	var a: Autopilot = r.auto
	var dt := 1.0 / 30.0
	var bad := []
	r.going = false
	var t0 := Time.get_ticks_msec()
	if not a.wander(): bad.append("들어오자마자 누른 둘러보기가 시작되지 않음") # 격자가 덜 만들어졌을 때 누른 것
	a.stop()
	print("격자를 기다린 시간 %d ms" % (Time.get_ticks_msec() - t0))
	var g := RandomNumberGenerator.new()
	g.seed = int(args.get("seed", "845"))
	a.rng.seed = g.seed
	var e: Array = main.sea.info.range
	var s := {"hits": 0, "worst": -99.0, "swing": 0.0, "weave": 0.0, "n": 1} # 람다는 바깥의 수를 베껴 쓰므로 사전에 모은다. worst는 얕은 곳까지 다가간 정도(block)
	var trips := int(args.get("trips", "8"))
	# 폰에서처럼 확대 지도를 펴고 물을 누른다: 누른 곳으로 가고, 지도는 저절로 닫힌다
	main.sheet.toggle(true)
	if main.sheet._tw: main.sheet._tw.custom_step(1.0)
	for i in 3: _step(dt, IDLE)
	var tap := Vector2(700.0, -160.0) # 어장의 아이콘 가까이를 누르면 그 어장으로 가므로, 떨어진 자리를 고른다
	for p in [Vector2(700.0, -700.0), Vector2(100.0, -150.0)]:
		if main.sheet.spots.any(func(q): return tap.distance_to(q.at) < 160.0): tap = p
	_sheet_tap(main.sheet.view.position + main.sheet.at(tap))
	print("지도를 누름: 자동 항해 %s, 고른 곳 %s (바란 곳 %s), 어장 %s" % [a.on, a.goal.round(), tap, main.sea.flock.sites])
	if not a.on or a.goal.distance_to(tap) > 25.0: bad.append("지도를 눌러도 가지 않음")
	if main.input.stick != null: bad.append("지도를 누른 손가락이 조이스틱이 됨")
	for i in 60: _step(dt, IDLE)
	if main.sheet.visible: bad.append("지도가 닫히지 않음")
	if not a.on: bad.append("지도가 닫히며 멈춤")
	a.stop()
	var follow := func(secs: float) -> float: # 다 갈 때까지 (길어야 secs초). 걸린 시간을 돌려준다
		var t := 0.0
		while a.on and t < secs:
			_step(dt, IDLE)
			t += dt
			if r.blocked: s.hits += 1
			s.swing = maxf(s.swing, absf(r.turn))
			if a.on and r.vel.length() > 3.0 and absf(a._err(40.0) + r.turn * Autopilot.CALM) < 0.35: # 곧은 길에서 좌우로 흔들리는 몫
				s.weave += r.turn * r.turn
				s.n += 1
			if int(t * 30.0) % 5 == 0:
				for h in r.hull: s.worst = maxf(s.worst, r.block(r.at + Vector2(h.x * cos(r.yaw) + h.y * sin(r.yaw), -h.x * sin(r.yaw) + h.y * cos(r.yaw))))
		return t
	# 들어선 자리에서 가장 가까운 섬까지: 사용자가 "한참을 가야" 한다고 해서 어장을 줄였다 (2026-12-29)
	var en: Array = main.sea.info.enter
	var isle := Vector2(INF, INF)
	var c0 := Vector2(en[0], en[1])
	for i in range(0, 1500, 10):
		for k in 72:
			var p := c0 + Vector2(cos(k * TAU / 72.0), sin(k * TAU / 72.0)) * i
			if main.sea.ground(p) > 0.5 and main.sea.outside(p) < -40.0:
				isle = p
				break
		if isle.x < INF: break
	r.sail(c0, PI - deg_to_rad(en[2]))
	a.go(isle)
	var road0 := a.left
	var took: float = follow.call(420.0)
	print("처음 자리에서 가장 가까운 섬: 곧은 거리 %.0f m, 길 %.0f m, %.0f초" % [c0.distance_to(isle), road0, took])
	if took > 75.0: bad.append("섬까지 %.0f초" % took)
	a.stop()
	r.sail(c0, PI - deg_to_rad(en[2]))
	for n in trips:
		var to := Vector2(float(e[0]) + float(e[2]) * g.randf_range(-0.9, 0.9), float(e[1]) + float(e[3]) * g.randf_range(-0.9, 0.9))
		if n == 0: to = r.at + Vector2(0.0, -60.0) # 가까운 곳
		main.cam.yaw = g.randf() * TAU # 카메라가 어디를 보든 같은 곳으로 간다
		var from := r.at
		t0 = Time.get_ticks_usec()
		if not a.go(to):
			bad.append("길 없음 %s" % to)
			continue
		var us := Time.get_ticks_usec() - t0
		var goal := a.goal
		var long := a.left
		var h0: int = s.hits
		var parts := a.path.size() - 1
		var t: float = follow.call(420.0)
		var miss := r.at.distance_to(goal)
		print("%d. 곧은 거리 %.0f m, 길 %.0f m(%d토막, %.1f ms), %.0f초(평균 %.1f m/s), 고른 곳에서 %.0f m, 그때 %.1f m/s, 바위에 닿음 %d장" % [n + 1, from.distance_to(to), long, parts, us / 1000.0, t, long / maxf(t, 0.1), miss, r.v, s.hits - h0])
		if a.on or miss > 45.0: bad.append("도착하지 못함 %s" % goal)
		a.stop()
	# 섬 사이의 좁은 물에서 시작해도 트인 바다로 나온다
	if RaidShip.on() == false:
		r.sail(Vector2(-370.0, -905.0), 0.0)
		if not a.go(OPEN_SEA): bad.append("섬 사이에서 길 없음")
		var out_t: float = follow.call(420.0)
		print("섬 사이에서 트인 바다까지: %.0f초, 고른 곳에서 %.0f m" % [out_t, r.at.distance_to(OPEN_SEA)])
		if a.on or r.at.distance_to(OPEN_SEA) > 45.0: bad.append("섬 사이에서 나오지 못함")
		a.stop()
	# 사람이 밀면 멈춘다
	a.go(Vector2(e[0], e[1]))
	if r.labels()[0] != "자동 항해 멈추기": bad.append("멈추기 버튼")
	for i in 90: _step(dt, IDLE)
	var was := a.on
	for i in 8: _step(dt, {"x": 0.0, "y": -1.0, "m": 0.9, "run": false})
	if not was or a.on: bad.append("밀어도 멈추지 않음")
	# 둘러보기: 6분 동안 멈추지 않고 돈다
	if not a.wander(): bad.append("둘러보기")
	var seen := [r.at]
	var near := 0
	var goals := {}
	var slow := 0
	var road := 0.0
	var h1: int = s.hits
	for i in 30 * 360:
		_step(dt, IDLE)
		road += r.vel.length() * dt
		slow += int(r.vel.length() < 1.0 and i > 300)
		goals[a.goal] = true
		near += int(a.isle(r.at) < 260.0)
		if r.blocked: s.hits += 1
		s.swing = maxf(s.swing, absf(r.turn))
	print("둘러보기 6분: %.0f m, 고른 자리 %d곳, 섬 곁(260 m 안) %.0f%%, 거의 서 있던 몫 %.1f%%, 바위에 닿음 %d장, 아직 가는 중 %s" % [road, goals.size(), near / 108.0, slow / 108.0, s.hits - h1, a.on])
	if not a.on or goals.size() < 2 or slow > 540: bad.append("둘러보기가 이어지지 않음")
	print("얕은 곳까지 남은 깊이 %.1f m, 가장 빨리 돈 때 %.2f rad/s, 곧은 길에서 좌우로 흔들림 %.1f도/초" % [-s.worst, s.swing, rad_to_deg(sqrt(s.weave / s.n))])
	if s.hits > 0: bad.append("바위에 닿음 %d장" % s.hits)
	print("자동 항해 시험: ", "통과" if bad.is_empty() else "::error::실패 " + ", ".join(PackedStringArray(bad)))

# 새 떼의 자리 고르기 (#80): 알맞은 물 위인지, 처음에 보이는 쪽인지, 찾으면 지도에 남는지
func _flock() -> void:
	_to_sea()
	var f: Flock = main.sea.flock
	var bad := []
	var from := Vector2(main.sea.info.enter[0], main.sea.info.enter[1])
	var head: float = PI - deg_to_rad(main.sea.info.enter[2])
	var near := []
	var apart := INF
	var shallow := INF
	var rim := INF
	var wide := 0.0
	var spots := {}
	for n in 400:
		f.pick(from, head)
		var a := Vector2(f.sites[0][0], f.sites[0][1])
		var b := Vector2(f.sites[1][0], f.sites[1][1])
		near.append(a.distance_to(from))
		wide = maxf(wide, absf(rad_to_deg(wrapf(atan2(a.x - from.x, a.y - from.y) - head, -PI, PI))))
		apart = minf(apart, minf(a.distance_to(b), b.distance_to(from)))
		for p in [a, b]:
			rim = minf(rim, -main.sea.outside(p))
			for i in 8: shallow = minf(shallow, -main.sea.ground(p + Vector2(cos(i * TAU / 8.0), sin(i * TAU / 8.0)) * Flock.RADIUS * 0.8))
			spots[Vector2i((p / 300.0).round())] = true
	print("자리 400번: 첫째 떼까지 %.0f~%.0f m, 뱃머리에서 %.0f도 안, 둘째 떼는 첫째와 처음 자리에서 %.0f m 넘게, 물의 깊이 %.0f m 넘게, 어장의 끝에서 %.0f m 넘게 안쪽, 300 m 칸으로 나눠 %d곳" % [near.min(), near.max(), wide, apart, shallow, rim, spots.size()])
	if near.min() < 250.0 or near.max() > 450.0 or wide > Flock.VIEW + 1.0: bad.append("첫째 떼의 자리")
	if apart < 375.0: bad.append("두 떼의 사이")
	if shallow < Flock.DEEP - 0.5 or rim < 125.0: bad.append("얕은 물이나 어장의 끝")
	var c := Vector2(f.sites[0][0], f.sites[0][1])
	if f.found[0] or f.found[1]: bad.append("찾기 전의 지도")
	if main.sea.bank(c) < 0.99 or main.sea.bank(c + Vector2(Flock.RADIUS * 1.4, 0)) > 0.0: bad.append("고기가 모인 범위")
	f.step(0.033, c + Vector2(400, 0))
	if f.found[0]: bad.append("멀리서 찾음")
	f.step(0.033, c + Vector2(100, 0))
	if not f.found[0] or f.found[1]: bad.append("찾은 자리")
	var t := Time.get_ticks_usec()
	for i in 1000: f.step(0.033, c)
	print("새 떼의 셈 %.0f us" % ((Time.get_ticks_usec() - t) / 1000.0))
	var was: Array = f.sites.duplicate(true)
	main.sea.leave()
	main.sea.enter()
	if was == f.sites: bad.append("다시 나갔을 때의 자리")
	# 소리: 떼의 곁에서 잦고, 멀면 드물고, 아주 멀거나 밤이면 울지 않는다
	if main.sound == null: # 돛의 시험과 같이, 끈 채로 만들어 언제 우는지만 적는다
		main.sound = Soundscape.new()
		main.sound.on = false
		main.add_child(main.sound)
		main.sound.setup(main)
		main.sound.set_process(false)
	var b: BoatSounds = main.sound.boat
	b.keep_log = true
	var cries := []
	for k in [[50.0, 1.0], [300.0, 1.0], [650.0, 1.0], [50.0, 0.0]]:
		var o := Vector2(f.sites[0][0], f.sites[0][1])
		var other := Vector2(f.sites[1][0], f.sites[1][1])
		main.ride.at = o + (o - other).normalized() * float(k[0])
		main.world.birds_awake = k[1]
		b.notes = []
		for i in 3600: b._gulls(1.0 / 30.0)
		cries.append(b.notes.size())
	print("2분 동안 우는 소리: 50 m에서 %d번, 300 m에서 %d번, 650 m에서 %d번, 밤에 50 m에서 %d번" % cries)
	if cries[0] < 30 or cries[0] > 80 or cries[1] >= cries[0] or cries[1] < 15 or cries[2] > 0 or cries[3] > 0: bad.append("우는 소리")
	print("새 떼 시험: ", "통과" if bad.is_empty() else "::error::실패 " + ", ".join(bad))
	main.get_tree().quit(0 if bad.is_empty() else 1)

func _seafilm() -> void:
	var out: String = args.get("out", "user://sea")
	DirAccess.make_dir_recursive_absolute(out)
	_to_sea()
	var dt := 1.0 / 30.0
	var q := str(args.get("stick", "0:0:0")).split_floats(":")
	var stick := {"x": q[0], "y": q[1], "m": q[2], "run": false}
	if args.has("ram"): # --ram=각 : 뱃머리를 물결이 오는 쪽에서 그만큼 비켜 놓고 시작한다
		main.ride.going = false
		main.ride.sail(Vector2(800.0, -200.0), atan2(-Sea.WIND.x, -Sea.WIND.y) + deg_to_rad(float(args.ram)))
		main.cam.yaw = main.ride.yaw + PI
		main.cam.pitch = 0.20
	if args.has("sail"): # 돛을 올리고 시작한다 (#79)
		main.ride.going = false
		main.ride.rig.start()
	if args.has("auto"): # --auto=x:z : 그곳으로 자동 항해를 하며 흐르게 한다. --auto=tour는 둘러보기
		main.ride.going = false
		var e := str(args.auto).split_floats(":")
		if args.auto == "tour": main.ride.auto.wander()
		else: main.ride.auto.go(Vector2(e[0], e[1]))
	for i in int(float(args.get("from", "4")) * 30.0):
		if args.has("lower") and i == int(float(args.lower) * 30.0): main.ride.rig.stop() # 그때 돛을 내린다
		if args.has("cast") and i == int(float(args.cast) * 30.0): main.ride.fish.start()
		_step(dt, stick)
	if args.has("sail"): print("돛: 배 %.2f m/s, 바람 %.0f도, 활대 %.0f도, 부풂 %.2f, 펄럭임 %.2f, 화면이 비킨 각 %.0f도, 거리 %.1f m, eye %.2f" % [main.ride.v, rad_to_deg(main.ride.rig.course), rad_to_deg(main.ride.rig.trim), main.ride.rig.fill, main.ride.rig.luff, rad_to_deg(wrapf(main.cam.yaw - main.ride.yaw - PI, -PI, PI)), main.cam.dist, main.ride.rig.eye_k])
	var n := 0
	# --spots=x:z:각,... : 여러 자리에서 게임의 카메라로 한 장씩 (불러오는 시간을 아낀다)
	if args.has("menu"): main.sea.menu.toggle(true)
	# --flock=거리:방위:앞으로 흐른 초 : 첫째 새 떼를 배에서 그만큼 떨어진 곳에 둔다 (#80)
	if args.has("flock"):
		var e := str(args.flock).split_floats(":")
		var fa: float = main.ride.yaw - deg_to_rad(e[1])
		var fp: Vector2 = main.ride.at + Vector2(sin(fa), cos(fa)) * e[0]
		main.sea.flock.sites[0] = [fp.x, fp.y, Flock.RADIUS]
		main.sea.flock.groups[0].position = Vector3(fp.x, 0, fp.y)
		if e.size() > 2: main.sea.flock.now += e[2]
		if args.has("one"): # 나는 새 한 마리와 앉은 새 한 마리만 남긴다: 나는 길과 모양을 본다
			for g in 2:
				var mm: MultiMesh = main.sea.flock.groups[0].get_child(g).multimesh
				mm.visible_instance_count = 2 if g == 0 else 1
				main.sea.flock.mats[g].set_shader_parameter("share", 1.0) # 바퀴마다 내리꽂는다
				mm.set_instance_transform(0, Transform3D(Basis.from_scale(Vector3.ONE), Vector3(0, 9, 0)))
				mm.set_instance_custom_data(0, Color(float(args.one), 10.0, 16.0, 0.0))
				if g == 0:
					mm.set_instance_transform(1, Transform3D(Basis.from_scale(Vector3.ONE), Vector3(-sin(0.4 * 77.0) * 6.0, 5, -cos(0.4 * 53.0) * 6.0))) # 떼의 가운데에 앉힌다
					mm.set_instance_custom_data(1, Color(0.4, 10.0, 16.0, 1.0))
	# --looks=계절:시각:날씨,... : 자리 하나(--at)를 여러 계절과 시각, 날씨에서 한 장씩
	for look in String(args.get("looks", "")).split(",", false):
		var e := look.split(":")
		main.world.set_season(e[0])
		main.world.apply_mood(e[2])
		_set_time(e[1])
		main.sea.wx.settle()
		main.world.apply_mood(e[2])
		for i in 60: _step(dt, stick)
		for i in 6: await RenderingServer.frame_post_draw # 하늘빛을 다시 굽는다
		_save(out.path_join("f%02d.png" % n))
		n += 1
	for spot in String(args.get("spots", "")).split(",", false):
		_sea_spot(spot)
		for i in 60: _step(dt, stick)
		await RenderingServer.frame_post_draw
		await RenderingServer.frame_post_draw
		_save(out.path_join("f%02d.png" % n))
		n += 1
	# --splash=세기: 뱃머리에서 물보라가 그만큼 튈 때까지 간 뒤에, 그 뒤의 장면을 차례로 굽는다 (#78)
	if args.has("splash"):
		var w := 0
		while main.ride.spray.gun < float(args.splash) and w < 3600:
			_step(dt, stick)
			w += 1
		print("물보라: %.1f초 뒤, 배 %.1f m/s" % [w * dt, main.ride.v])
		for k in 4:
			for i in [3, 4, 5, 7][k]: _step(dt, stick)
			await RenderingServer.frame_post_draw
			await RenderingServer.frame_post_draw
			_save(out.path_join("f%02d.png" % n))
			n += 1
	for k in int(args.get("count", "1")):
		for c in String(args.get("cams", "game")).split(","):
			if c != "game":
				var e := c.trim_prefix("flock").split_floats(":")
				var to: Vector3 = main.world.yard.boats[0][0].transform * Vector3(0, 0.6, 0)
				if c.begins_with("flock"): to = main.sea.flock.groups[0].position + Vector3(0, e[3] if e.size() > 3 else 5.0, 0) # 새 떼를 본다
				var a: float = main.ride.yaw + deg_to_rad(e[0])
				var from: Vector3 = to + Vector3(sin(a) * cos(deg_to_rad(e[2])), sin(deg_to_rad(e[2])), cos(a) * cos(deg_to_rad(e[2]))) * e[1]
				from.y = maxf(from.y, main.sea.height(Vector2(from.x, from.z)) + 0.5)
				main.camera.look_at_from_position(from, to)
				main.sea.follow(main.camera)
			await RenderingServer.frame_post_draw
			await RenderingServer.frame_post_draw
			_save(out.path_join("f%02d.png" % n))
			n += 1
		if k < int(args.get("count", "1")) - 1:
			for i in int(float(args.get("every", "1")) * 30.0): _step(dt, stick)
	# --films=이름:x:z:뱃머리:카메라를 돌린 각:젓기,... : 자리마다 이어진 장면을 --seq장씩 굽는다 (번쩍임을 잰다)
	for f in String(args.get("films", "")).split(",", false):
		var e := f.split(":")
		_sea_spot(":".join(e.slice(1, 4)))
		var row := {"x": 0.0, "y": -float(e[5]), "m": float(e[5]), "run": false}
		main.cam.yaw = main.ride.yaw + PI + deg_to_rad(float(e[4]))
		for i in 90: _step(dt, row)
		main.cam.yaw = main.ride.yaw + PI + deg_to_rad(float(e[4]))
		for i in 20: _step(dt, row)
		DirAccess.make_dir_recursive_absolute(out.path_join(e[0]))
		for k in int(args.get("seq", "0")):
			_step(dt, row)
			await RenderingServer.frame_post_draw
			_save(out.path_join(e[0]).path_join("s%03d.png" % k))
	if args.has("slam"): # --slam=N : 이물이 N번째로 물을 들이받을 때까지 간 뒤에 --seq를 굽는다
		var w := 0
		while main.ride.spray.slams < int(args.slam) and w < 4000:
			_step(dt, stick)
			w += 1
		print("들이받음: %.1f초 뒤, 잠겨 드는 빠르기 %.1f m/s, 배 %.1f m/s, 조각 %d" % [w * dt, main.ride.spray.dive, main.ride.v, main.ride.spray.bits.size()])
	for k in (0 if args.has("films") else int(args.get("seq", "0"))):
		_step(dt, stick)
		if args.has("chase"): # --chase=방위:거리:올려본각 : 배를 따라가는 카메라
			var e := str(args.chase).split_floats(":")
			var a: float = main.ride.yaw + deg_to_rad(e[0])
			var to: Vector3 = Vector3(main.ride.at.x, 0.8, main.ride.at.y)
			main.camera.look_at_from_position(to + Vector3(sin(a) * cos(deg_to_rad(e[2])), sin(deg_to_rad(e[2])), cos(a) * cos(deg_to_rad(e[2]))) * e[1], to)
			main.sea.follow(main.camera)
		await RenderingServer.frame_post_draw
		_save(out.path_join("s%03d.png" % k))
	var vp := get_viewport().get_viewport_rid()
	print("그리는 양 삼각형 %d, 호출 %d" % [RenderingServer.viewport_get_render_info(vp, RenderingServer.VIEWPORT_RENDER_INFO_TYPE_VISIBLE, RenderingServer.VIEWPORT_RENDER_INFO_PRIMITIVES_IN_FRAME), RenderingServer.viewport_get_render_info(vp, RenderingServer.VIEWPORT_RENDER_INFO_TYPE_VISIBLE, RenderingServer.VIEWPORT_RENDER_INFO_DRAW_CALLS_IN_FRAME)])

# 집과 원해를 열 번 오가며 메모리와 넘어가는 시간을 적는다 (#77). 그려야 그림의 메모리가 나온다
func _seamem() -> void:
	var dt := 1.0 / 30.0
	var none := {"x": 0.0, "y": 0.0, "m": 0.0, "run": false}
	var now := func(name: String, ms: int) -> void:
		for i in 3: await RenderingServer.frame_post_draw
		print("메모리 %s: 앱 %.1f MB, 그림 %.1f MB, 메시 %.1f MB, 물체 %d, %d ms" % [name, OS.get_static_memory_usage() / 1048576.0,
			RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_TEXTURE_MEM_USED) / 1048576.0,
			RenderingServer.get_rendering_info(RenderingServer.RENDERING_INFO_BUFFER_MEM_USED) / 1048576.0,
			Performance.get_monitor(Performance.OBJECT_COUNT), ms])
	await now.call("집", 0)
	for lap in int(args.get("laps", "10")):
		var t0 := Time.get_ticks_msec()
		main.ride.start()
		while not main.sea.on: _step(dt, none)
		var a := Time.get_ticks_msec() - t0
		if lap in [0, 9]: await now.call("원해 %d" % (lap + 1), a)
		main.sea.menu.home()
		t0 = Time.get_ticks_msec()
		while main.sea.on: _step(dt, none)
		var b := Time.get_ticks_msec() - t0
		if lap in [0, 9]: await now.call("집 %d" % (lap + 1), b)

# 집에서 원해로 나갔다가 돌아온다. 넘어갈 때 숨긴 것이 모두 돌아오는지 본다 (그리지 않는다)
func _seatrip() -> void:
	var seen := func() -> Dictionary:
		var d := {}
		for n in main.world.find_children("*", "Node3D", true, false): d[n.get_instance_id()] = n.visible
		return d
	var dt := 1.0 / 30.0
	var none := {"x": 0.0, "y": 0.0, "m": 0.0, "run": false}
	var fog0: float = main.world.env.fog_density
	var bad := []
	for lap in 2:
		main.hero.place(main.ride.stand.x, main.ride.stand.y, 0.0)
		for i in 30: _step(dt, none)
		var was: Dictionary = seen.call()
		var t0 := Time.get_ticks_msec()
		main.ride.start()
		for i in 90: _step(dt, none)
		var ms := Time.get_ticks_msec() - t0
		if not main.sea.on: bad.append("원해로 나가지 못함")
		for i in 300: _step(dt, {"x": 0.0, "y": -1.0, "m": 1.0, "run": false})
		var p: Vector2 = main.ride.at
		var gone := p.distance_to(Vector2(main.sea.info.enter[0], main.sea.info.enter[1]))
		if gone < 5.0: bad.append("배가 나아가지 않음")
		if not (main.sea.menu.button.visible or main.minimap.visible): bad.append("지도를 열 길이 없음")
		# 어장의 끝: 동쪽으로 끝까지 저어도 나가지 않고, 그 자리에서 메뉴로 돌아간다
		var r: Array = main.sea.info.range
		main.ride.at = Vector2(float(r[0]) + float(r[2]) - 12.0, float(r[1]))
		main.ride.yaw = PI * 0.5
		main.cam.yaw = PI * 0.5 + PI
		var far := -99.0
		for i in 600:
			_step(dt, {"x": 0.0, "y": -1.0, "m": 1.0, "run": true})
			far = maxf(far, main.sea.outside(main.ride.at))
		if far > 0.5 or far < -8.0: bad.append("어장의 끝에서 %.1f m" % far)
		# 레이드 배로 바꿔 타고, 되돌아오고, 다시 바꿔 탄 채로 집에 간다 (#64)
		var boat0 := str(RaidShip.values(main))
		var objs := []
		for turn in (7 if lap == 1 else 0): # 뒤의 넷은 바꿀 때마다 남는 것이 쌓이는지 본다
			main.sea.menu.toggle(true)
			main.sea.menu.swap()
			for i in 120: _step(dt, none)
			var raid: bool = turn % 2 == 0
			if RaidShip.on() != raid or (main.ride.crew != null) != raid: bad.append("배가 바뀌지 않음 (%d)" % turn)
			if not raid and str(RaidShip.values(main)) != boat0: bad.append("낚싯배의 값이 돌아오지 않음")
			var from: Vector2 = main.ride.at
			await get_tree().process_frame # 버린 노드는 장이 끝날 때 지워진다
			await get_tree().process_frame
			objs.append(int(Performance.get_monitor(Performance.OBJECT_COUNT)))
			print("    노드 %d, 자원 %d, 떨어진 노드 %d" % [Performance.get_monitor(Performance.OBJECT_NODE_COUNT), Performance.get_monitor(Performance.OBJECT_RESOURCE_COUNT), Performance.get_monitor(Performance.OBJECT_ORPHAN_NODE_COUNT)])
			if turn > 2: continue
			for i in 450: _step(dt, {"x": 0.0, "y": -1.0, "m": 1.0, "run": false})
			print("  배 바꾸기 %d: %s, 15초에 %.1f m, %.1f m/s" % [turn, "레이드 배" if raid else "낚싯배", from.distance_to(main.ride.at), main.ride.v])
			if from.distance_to(main.ride.at) < 8.0: bad.append("바꾼 배가 나아가지 않음")
		if objs.size() == 7:
			print("  바꿀 때마다 센 물체: ", objs)
			if objs[6] - objs[2] > 8: bad.append("배를 바꿀 때마다 물체가 쌓임")
		main.sea.menu.toggle(true)
		main.sea.menu.home()
		if main.sheet.visible: bad.append("지도가 닫히지 않음")
		for i in 90: _step(dt, none)
		if main.sea.on or main.ride.busy(): bad.append("집으로 돌아오지 못함")
		if RaidShip.on() or str(RaidShip.values(main)) != boat0: bad.append("집에 온 뒤에 낚싯배로 돌아오지 않음")
		var now: Dictionary = seen.call()
		var off := 0
		for k in was:
			if now.has(k) and now[k] != was[k] and not instance_from_id(k) is MultiMeshInstance3D: # 풀은 카메라를 따라 스스로 켜고 끈다
				off += 1
				print("  달라짐: ", instance_from_id(k).get_path(), " ", was[k], " -> ", now[k])
		if off > 0: bad.append("보이고 숨은 것이 %d개 달라짐" % off)
		if main.world.fog_k != 1.0 or absf(main.world.env.fog_density / fog0 - 1.0) > 0.2: bad.append("집의 안개가 돌아오지 않음")
		var b: Vector3 = main.world.yard.boats[0][0].position
		if b.distance_to(main.ride.home.origin) > 0.2: bad.append("배가 제자리에 없음")
		print("원해 다녀오기 %d: 나가는 데 %d ms, 나아간 거리 %.1f m, 바뀐 것 %d, 주인공 %s" % [lap + 1, ms, gone, off, str(main.hero.position)])
	print("원해 다녀오기 시험: ", "통과" if bad.is_empty() else str(bad))

# 원해의 날씨 (sea_weather.gd): 버튼을 눌러 계절마다 궂은 날로 바꾸고 되돌린다. 이름, 비와 눈, 바람과 너울이 표대로 가는지, 천천히 바뀌는지,
# 줄인 돛을 내릴 수 있는지, 집에 돌아오면 모두 제자리인지 본다
func _weather() -> void:
	var dt := 1.0 / 30.0
	var none := {"x": 0.0, "y": 0.0, "m": 0.0, "run": false}
	var bad := []
	var s: Sea = main.sea
	_to_sea()
	for i in 30: _step(dt, none)
	var shown := func() -> Dictionary: # 보이는 것 가운데 원해의 것이 아닌 것
		var d := {}
		for n in main.world.find_children("*", "GeometryInstance3D", true, false) + main.world.find_children("*", "Light3D", true, false):
			if n.is_visible_in_tree() and not s.is_ancestor_of(n): d[str(n.get_path())] = n
		return d
	var first: Dictionary = shown.call()
	var stray := func(name: String) -> void: # 집에 숨겨 둔 것이 다시 켜지면 수평선에 떠 보인다
		var late: Dictionary = shown.call()
		var n := 0
		for k in late:
			if first.has(k): continue
			n += 1
			if n == 1: print("  다시 켜진 것: ", k)
		if n > 0: bad.append("%s: 집의 것 %d개가 바다에 보임" % [name, n])
	for season in World.SEASONS:
		main.world.set_season(season)
		main._season_label()
		_step(dt, none)
		stray.call(season)
		for i in 60 * 30: _step(dt, none)
		var calm := s.heave
		if s.wx.rain + s.wx.snow > 0.02: bad.append("%s: 맑은 날에 비나 눈이 내림" % season)
		for turn in 2:
			var foul: bool = turn == 0
			main.btn_mood.pressed.emit()
			var jump := 0.0
			var was := s.heave
			var wind := s.breeze
			var gap := 0.0
			for i in 60 * 30:
				_step(dt, none)
				jump = maxf(jump, absf(s.heave - was))
				gap = maxf(gap, absf(s.breeze - wind))
				was = s.heave
				wind = s.breeze
			var f: Dictionary = SeaWeather.FOUL[season]
			if jump > 0.02 or gap > 0.05: bad.append("%s: 갑자기 바뀜 (너울 %.3f, 바람 %.3f)" % [season, jump, gap])
			if foul:
				if not main.btn_mood.text.ends_with(f.name): bad.append("%s: 버튼이 %s" % [season, main.btn_mood.text])
				if absf(s.wx.rain - f.rain) > 0.03 or absf(s.wx.snow - f.snow) > 0.03: bad.append("%s: 비 %.2f 눈 %.2f" % [season, s.wx.rain, s.wx.snow])
				if absf(s.heave - f.heave) > 0.05: bad.append("%s: 너울 %.2f" % [season, s.heave])
				var hs := 0.0
				for w in s.packed: hs += w.w * w.w * 0.5
				print("%s %s: 너울 %.2f 바람 %.2f, 유의파고 %.2f m, 거친 정도 %.2f" % [season, f.name, s.heave, s.breeze, 4.0 * sqrt(hs), s.wx.rough])
			elif absf(s.heave - calm) > 0.05 or s.wx.rain + s.wx.snow > 0.03 or not main.btn_mood.text.ends_with("해"): bad.append("%s: 개지 않음" % season)
	for time in ["night", "late"]:
		_set_time(time)
		_step(dt, none)
		stray.call(time)
	# 눈보라 속에서 돛을 올리고 내린다
	main.world.set_season("winter")
	main.ride.fish.start() # 낚던 중에 파도가 높아지면 줄을 걷고 노를 잡는다
	main.btn_mood.pressed.emit()
	for i in 60 * 30: _step(dt, none)
	if main.ride.fish.busy() or main.ride.fish.can(): bad.append("큰 파도에서 낚시를 함 (%s)" % main.ride.fish.phase)
	main.ride.press(main.ride._acts().find("sail"))
	for i in 25 * 30: _step(dt, none)
	var up: float = main.ride.rig.hoist
	if not main.ride.rig.on() or up < 0.5: bad.append("눈보라에서 돛이 오르지 않음 (%.2f)" % up)
	var down: int = main.ride._acts().find("row")
	if down < 0: bad.append("줄인 돛을 내리는 버튼이 없음")
	else:
		main.ride.press(down)
		for i in 20 * 30: _step(dt, none)
		if main.ride.rig.on(): bad.append("돛이 내려가지 않음")
	print("눈보라에서 올린 돛 %.2f" % up)
	stray.call("눈보라")
	var cost := {"집을 숨기는 셈": s._put_all_away.bind(false), "날씨의 셈": s.wx.step.bind(dt), "비와 눈의 자리": s.wx.draw.bind(dt, main.camera), "하늘과 빛을 새로 정하는 셈": main.world.apply_mood.bind(main.world.mood)}
	for k in cost:
		var t0 := Time.get_ticks_usec()
		for i in 60: cost[k].call()
		print("  %s %.0f us" % [k, (Time.get_ticks_usec() - t0) / 60.0])
	main.sea.menu.toggle(true)
	main.sea.menu.home()
	for i in 90: _step(dt, none)
	if s.on or main.world.wx != null or s.wx._veiled or not is_equal_approx(main.world.sun.light_specular, main.world.glint): bad.append("집에 바다의 날씨가 남음")
	if not main.btn_mood.text.ends_with("흐림"): bad.append("집의 버튼이 %s" % main.btn_mood.text)
	var home: Dictionary = shown.call()
	main.world.set_season("winter")
	for i in 5: _step(dt, none)
	var again: Dictionary = shown.call()
	for k in home:
		if not again.has(k): bad.append("집에 온 뒤에 다른 계절의 것이 보임: " + k)
	for k in again:
		if not home.has(k): bad.append("집에 온 뒤에 겨울의 것이 보이지 않음: " + k)
	if home.size() < 50: bad.append("집의 것이 %d개만 보임" % home.size())
	if s.wx.drops.is_visible_in_tree() or s.wx.sheet.is_visible_in_tree(): bad.append("집에 바다의 눈이 보임")
	print("원해의 날씨 시험: ", "통과" if bad.is_empty() else str(bad))

# 원해에서 배와 물이 맞는지: 물이 뱃전을 넘거나 배의 바닥이 물 위로 뜨지 않는지, 카메라가 물에 잠기거나 튀지 않는지 센다 (그리지 않는다)
# 돛 (#79): 바람마다의 빠르기, 손을 놓아도 곧게 가는지, 돛이 사람과 돛대를 지나지 않는지, 바람을 마주해도 빠져나오는지
func _sail() -> void:
	_to_sea()
	var dt := 1.0 / 30.0
	var r: BoatRide = main.ride
	var g: Sailing = r.rig
	var bad := []
	main.sea.fixed = true
	main.sea.breeze = 0.72
	var to: float = atan2(Sea.WIND.x, Sea.WIND.y) # 바람이 가는 쪽
	var s := {"gap": 0.0, "man": 9.0, "mast": 9.0, "yard": 9.0, "slip": 0.0, "foot": null, "jerk": 0.0, "prev": null, "vel": null, "man_at": "", "gun": 9.0}
	var sk: Skeleton3D = main.hero.rig.sk
	var see := func() -> void:
		s.gap = maxf(s.gap, maxf(r.row.gap[0], r.row.gap[1])) if g.aft else s.gap
		var boat: Transform3D = main.world.yard.boats[0][0].transform
		var inv := boat.affine_inverse()
		var bones := []
		for b in ["head", "neck", "upper_arm.L", "upper_arm.R", "forearm.L", "forearm.R", "hand.L", "hand.R", "shin.L", "shin.R", "thigh.L", "thigh.R", "chest"]: bones.append([b, inv * (sk.global_transform * sk.get_bone_global_pose(sk.find_bone(b)).origin)])
		bones.append(["top", (bones[0][1] as Vector3) + Vector3(0, 0.14, 0)])
		var yt := g.yard.transform
		for i in 9: # 활대와 사람, 활대와 돛대
			var a := yt * Vector3(lerpf(-Sailing.YARD, Sailing.YARD, i / 8.0), 0, 0)
			for b in bones:
				var d: float = a.distance_to(b[1])
				if d < s.yard:
					s.yard = d
					s.yard_at = "%s %s hoist %.2f" % [g.phase, b[0], g.hoist]
		if g.spread() > 0.02:
			for i in 9:
				for j in 7:
					var p := yt * g.surface(Vector2(i / 8.0, j / 6.0))
					for b in bones:
						if p.distance_to(b[1]) < s.man:
							s.man = p.distance_to(b[1])
							s.man_at = "%s %s hoist %.2f" % [g.phase, b[0], g.hoist]
					var m := (yt.basis.inverse() * (p - Vector3(Sailing.MAST.x, p.y, Sailing.MAST.z))).z # 돛대에서 돛의 앞쪽으로
					if absf((p - Sailing.MAST).x) < 0.12: s.mast = minf(s.mast, m)
			for k in 7: # 아랫단과 뱃전
				s.gun = minf(s.gun, (yt * g.surface(Vector2(k / 6.0, 1.0))).y - 1.05)
	var run := func(secs: float, x: float, y := 0.0) -> void:
		for i in int(secs / dt):
			_step(dt, _stick(x, y, minf(Vector2(x, y).length(), 1.0)))
			see.call()
			var c: Vector3 = main.camera.position
			if s.prev != null and r.dark < 0.01:
				var vel: Vector3 = (c - s.prev) / dt
				if s.vel != null and (vel - s.vel).length() > s.jerk:
					s.jerk = (vel - s.vel).length()
					s.jerk_at = "%s %.2f초 v %.2f 자리 %.0f, %.0f 막힘 %s 화면 %.2f clear %.2f ground %.2f" % [g.phase, g.t, r.v, r.at.x, r.at.y, r.blocked, main.cam.yaw, main.cam_clear, main.cam_ground]
				s.vel = vel
			else: s.vel = null
			s.prev = c
	r.going = false
	var line := ""
	for sd in [1.0, -1.0]:
		for deg in [0.0, 45.0, 90.0, 110.0, 125.0]:
			r.sail(OPEN_SEA, to - deg_to_rad(deg) * sd)
			main.cam.yaw = r.yaw + PI
			s.prev = null
			s.vel = null
			g.start()
			run.call(24.0, 0.0)
			var y0 := r.yaw
			run.call(8.0, 0.0)
			var off := rad_to_deg(wrapf(r.yaw - y0, -PI, PI))
			line += " %.0f도 %.1f m/s(%.0f도 틀어짐, 기움 %.1f도)" % [deg * sd, r.v, off, rad_to_deg(g.list_)]
			if absf(off) > 4.0: bad.append("손을 놓으면 %.0f도 틀어짐" % off)
			if deg <= 110.0 and r.v < 1.8 * r.boost: bad.append("%.0f도에서 느림" % deg)
	print("바람마다의 빠르기:", line)
	# 키: 끝까지 돌릴 때 반 바퀴에 걸리는 시간
	r.sail(OPEN_SEA, to)
	g.start()
	run.call(20.0, 0.0)
	var y1 := r.yaw
	var tt := 0.0
	while absf(wrapf(r.yaw - y1, -PI, PI)) < PI / 2.0 and tt < 30.0:
		run.call(0.2, 1.0)
		tt += 0.2
	print("끝까지 돌리면 90도에 %.1f초" % tt)
	# 바람을 마주했다가 빠져나오기
	r.sail(OPEN_SEA, to + PI - 0.05)
	g.start()
	run.call(8.0, 0.0)
	var stall := r.v
	tt = 0.0
	while r.v < 4.0 and tt < 60.0:
		run.call(0.5, 0.0)
		tt += 0.5
	print("바람을 마주하면 %.2f m/s, 손을 놓고 %.0f초 뒤에 4 m/s" % [stall, tt])
	if tt >= 60.0: bad.append("바람에서 빠져나오지 못함")
	# 줄을 늦추면 느려진다
	run.call(12.0, 0.0)
	var full := r.v
	run.call(12.0, 0.0, 1.0)
	print("줄을 늦추면 %.1f → %.1f m/s" % [full, r.v])
	# 소리: 바람을 잘 받은 돛은 조용하고, 바람을 잃거나 내릴 때 펄럭인다
	if main.sound == null: # 시험에서는 소리를 만들지 않으므로, 끈 채로 만들어 언제 울리는지만 적는다
		main.sound = Soundscape.new()
		main.sound.on = false
		main.add_child(main.sound)
		main.sound.setup(main)
		main.sound.set_process(false)
	if main.sound.boat != null:
		var b: BoatSounds = main.sound.boat
		b.keep_log = true
		var count := func(secs: float, x: float, y: float) -> int:
			b.notes = []
			for i in int(secs * 30.0):
				_step(dt, _stick(x, y, absf(y)))
				b.step(dt)
			return b.notes.filter(func(n): return n[1] == "sail_flap").size()
		run.call(20.0, 0.0)
		var quiet: int = count.call(20.0, 0.0, 0.0)
		var loose: int = count.call(20.0, 0.0, 1.0)
		print("20초 동안 펄럭이는 소리: 바람을 받을 때 %d번, 줄을 늦췄을 때 %d번" % [quiet, loose])
		if quiet > 0 or loose < 8: bad.append("펄럭이는 소리")
		s.prev = null # 소리를 세는 동안에는 카메라의 빠르기를 재지 않았다
		s.vel = null
	if r.v > full * 0.6: bad.append("줄을 늦춰도 빠름")
	# 내리고 노를 잡는다
	if r.labels() != ["돛 내리기", ""]: bad.append("버튼 %s" % [r.labels()])
	r.press(0)
	run.call(Sailing.LOWER + Sailing.DIP * 2.0 + 0.3, 0.0)
	if g.on() or g.aft or r.dark > 0.0: bad.append("내리기 %s" % g.phase)
	run.call(6.0, 0.0, -1.0)
	run.call(8.0, 0.0)
	if not "돛 올리기" in r.labels(): bad.append("버튼 %s" % [r.labels()])
	print("벌어진 손 %.1f cm, 돛과 사람 %.0f cm(%s), 활대와 사람 %.0f cm(%s), 돛이 돛대에서 %.0f cm 앞, 아랫단이 뱃전의 이물보다 %.0f cm 위, 카메라의 빠르기가 한 장 사이에 바뀐 폭 %.3f m/s(%s)" % [s.gap * 100.0, s.man * 100.0, s.man_at, s.yard * 100.0, s.yard_at, s.mast * 100.0, s.gun * 100.0, s.jerk, s.jerk_at])
	if s.gap > 0.02: bad.append("손")
	if s.man < 0.22: bad.append("돛이 사람에 닿음")
	if s.yard < 0.16: bad.append("활대가 사람에 닿음")
	if s.mast < 0.0: bad.append("돛이 돛대를 지남")
	if s.jerk > 0.30: bad.append("카메라")
	print("돛 시험: ", "통과" if bad.is_empty() else "::error::실패 " + ", ".join(PackedStringArray(bad)))

func _seaboat() -> void:
	_to_sea()
	if args.has("sail"):
		main.ride.going = false
		main.ride.rig.start()
	var dt := 1.0 / 30.0
	var r: BoatRide = main.ride
	var over := -9.0
	var dry := 9.0
	var tilt := Vector2.ZERO
	var low := 9.0
	var jerk := 0.0
	var jolt := 0.0 # 큰 파도(wx.wild)에서는 크게 오르내리는 것이 맞다. 그 빠르기가 갑자기 바뀌는지만 본다
	var ys := []
	var us := 0
	var N := int(args.get("n", "1800"))
	var wet := 0
	var most := 0
	var rail := []
	var holes := []
	var keel := -0.25
	rail = _rail() # 레이드 배는 뱃전의 선을 모델에서 읽고, 노를 내미는 구멍도 함께 본다 (#64)
	if RaidShip.on():
		var m: Mesh = main.world.yard.boats[0][0].mesh
		for q in JSON.parse_string(FileAccess.get_file_as_string(RaidShip.INFO)).ship.locks:
			for sd in [-1.0, 1.0]: holes.append(Vector3(sd * q[0], q[1], q[2]))
		for k in m.get_surface_count():
			for v in m.surface_get_arrays(k)[Mesh.ARRAY_VERTEX]: if absf(v.z) < 1.0: keel = minf(keel, v.y)
	var over_hole := -9.0
	var drowned := 0
	for i in N:
		var a := i * dt * 0.25
		var stick := {"x": sin(a) * 0.5, "y": -0.85, "m": 0.95, "run": false} if i > 120 else {"x": 0.0, "y": 0.0, "m": 0.0, "run": false}
		_step(dt, stick)
		wet += int(r.spray.gun > 0.05)
		most = maxi(most, r.spray.bits.size())
		var t0 := Time.get_ticks_usec()
		main.sea.ride(main.world.yard.boats[0][1], 0.0001)
		us += Time.get_ticks_usec() - t0
		var tf: Transform3D = main.world.yard.boats[0][0].transform
		for q in rail: # 뱃전을 따라: 물의 높이가 뱃전보다 얼마나 낮은가
			var g: Vector3 = tf * q
			over = maxf(over, main.sea.height(Vector2(g.x, g.z)) - g.y)
		var deep := -9.0
		for q in holes:
			var g: Vector3 = tf * q
			deep = maxf(deep, main.sea.height(Vector2(g.x, g.z)) - g.y)
		over_hole = maxf(over_hole, deep)
		drowned += int(deep > 0.0)
		var c: Vector3 = tf * Vector3(0, keel, 0) # 배의 바닥
		dry = minf(dry, main.sea.height(Vector2(c.x, c.z)) - c.y)
		var e := tf.basis.get_euler()
		tilt = Vector2(maxf(tilt.x, absf(e.x)), maxf(tilt.y, absf(e.z)))
		var p: Vector3 = main.camera.position
		low = minf(low, p.y - main.sea.height(Vector2(p.x, p.z)))
		ys.append(p.y)
		if maxf(r.dark, r.rig.dark) > 0.5: ys.clear() # 화면이 닫힌 사이에 자리를 옮기는 것은 보이지 않는다
		if ys.size() > 2: jerk = maxf(jerk, absf(ys[-1] - 2.0 * ys[-2] + ys[-3]))
		if ys.size() > 3: jolt = maxf(jolt, absf(ys[-1] - 3.0 * ys[-2] + 3.0 * ys[-3] - ys[-4]))
	print("원해의 배: 물이 뱃전보다 %.2f m 아래(가장 가까울 때), 바닥이 잠긴 깊이 최소 %.2f m, 기울기 앞뒤 %.1f도 옆 %.1f도, 카메라와 물 최소 %.2f m, 카메라의 튐 %.1f mm, 물결을 타는 셈 %.0f us, 나아간 거리 %.0f m" % [-over, dry, rad_to_deg(tilt.x), rad_to_deg(tilt.y), low, jerk * 1000.0, float(us) / N, r.at.length()])
	var bad := []
	if not holes.is_empty(): print("노 구멍: 물이 가장 가까울 때 %.2f m, 물에 잠긴 때 %.1f%%" % [-over_hole, 100.0 * drowned / N])
	print("물보라: 튀는 시간 %.0f%%, 모두 %d조각, 한꺼번에 많아야 %d조각" % [100.0 * wet / N, r.spray.made, most])
	var rough: float = 1.0 if args.has("rough") else main.sea.wx.rough # 풍랑 속에서는 배가 물마루를 차고 오르기도 하고, 노 구멍이 잠깐씩 잠긴다
	if over > lerpf(-0.03, 0.25, rough): bad.append("물이 뱃전을 넘음")
	if dry < lerpf(0.05, -0.30, rough): bad.append("배가 물 위로 뜸")
	if low < 0.3: bad.append("카메라가 물에 가까움")
	if main.sea.wx.wild > 0.5 and not args.has("rough"):
		if jolt > 0.0025: bad.append("큰 파도에서 카메라가 튐 (%.1f mm)" % (jolt * 1000.0))
	elif jerk > lerpf(0.0012, 0.0030 if main.sea.wx.bad() else 0.02, rough): bad.append("카메라가 튐") # 한 장 사이의 빠르기가 바뀐 폭. 0.1.170은 1.4~3.2 mm로 화면이 잘게 떨었고, 두 번 늦춘 뒤로 0.3~0.6 mm다
	if 100.0 * drowned / N > (1.0 if rough <= 0.0 else 12.0) and not args.has("rough"): bad.append("노 구멍으로 물이 듦")
	print("원해 시험: ", "통과" if bad.is_empty() else str(bad))

# 배의 바닥에 쌓인 고기와 덕장에 건 고기를 굽는다: --test=fishfilm --shots= --haul=마릿수
func _fishhaul(out: String, count: int) -> void:
	var r: BoatRide = main.ride
	var f: Fishing = r.fish
	if f.phase == "": f.start()
	for i in 40: _step(1.0 / 30.0, {"x": 0.0, "y": 0.0, "m": 0.0, "run": false})
	for i in count:
		f._hook()
		f.live.node.visible = true
		f._land()
	for i in 260: _step(1.0 / 30.0, {"x": 0.0, "y": 0.0, "m": 0.0, "run": false})
	var tf: Transform3D = main.world.yard.boats[0][0].transform
	await _shot_at(tf * Vector3(0.9, 1.7, -2.5), tf * Vector3(0.0, 0.1, -1.05), out.path_join("h0.png"))
	r.cancel()
	var k: Transform3D = main.world.yard.rack_at
	await _shot_at(k * Vector3(2.0, 1.9, 5.2), k * Vector3(0.0, 1.2, 0.0), out.path_join("h1.png"))
	await _shot_at(k * Vector3(-0.8, 1.6, 2.4), k * Vector3(0.2, 1.4, 0.0), out.path_join("h2.png"))
	print("덕장의 빈 자리 %d, 건 수 %d" % [main.world.yard.rack_gaps.size(), f.total])

func _shot_at(from: Vector3, to: Vector3, file: String) -> void:
	main.camera.look_at_from_position(from, to)
	main.world.update_reflection(main.camera)
	await RenderingServer.frame_post_draw
	await RenderingServer.frame_post_draw
	_save(file)

# 가구를 쓰는 모습을 굽는다: --spot=lie|sit|look, --every=몇 프레임마다, --cam=game(게임의 카메라, --yaw로 방향) 또는
# 방위:거리:높이(가구를 옆에서 본 고정 카메라), --sleep=1이면 아침까지 잔다, --time=시각, --stay=머무는 초, --ui=1이면 버튼도 보인다
func _usefilm() -> void:
	var out: String = args.get("out", "user://use")
	DirAccess.make_dir_recursive_absolute(out)
	var u: FurnitureUse = main.use
	var h: Hero = main.hero
	var s = null
	for q in u.spots:
		if q.kind == args.get("spot", "sit") and (s == null or args.get("nth", "") == ""): s = q
	main.world.set_time(args.get("time", "late"))
	main.paused = true
	if args.get("ui", "") != "1": main.ui_layer.visible = false
	var a := deg_to_rad(float(args.get("from", "60")))
	var p: Vector2 = s.stand + Vector2(sin(a), cos(a)) * float(args.get("away", "1.2"))
	for i in 24: # 벽 속이면 설 수 있는 쪽으로 돌려 세운다
		if main.world.can_be(p) and main.world.indoors(p.x, p.y) and main.interact.open_way(p, s.stand): break
		a += TAU / 24.0
		p = s.stand + Vector2(sin(a), cos(a)) * float(args.get("away", "1.2"))
	h.place(p.x, p.y, a + PI)
	main.cam.yaw = float(args.get("yaw", "0.6"))
	main.cam.pitch = float(args.get("pitch", "0.14"))
	main._update_camera(0.0, true)
	for i in 40: await _draw_frame(1.0 / 30.0, IDLE)
	var every := int(args.get("every", "6"))
	var warm := int(args.get("warm", "0"))
	var n := 0
	var cam: PackedStringArray = str(args.get("cam", "game")).split(":")
	var stay := float(args.get("stay", "1.5"))
	u.start(s)
	while (u.busy() or n == 0) and n < int(args.get("max", "900")):
		_step(1.0 / 30.0, IDLE)
		if u.phase == "stay" and not u.sleeping() and u.t > stay:
			if args.get("sleep", "") == "1" and not u.sleep_done: u.press_sleep()
			else: u.press()
		if cam.size() >= 3:
			var b := deg_to_rad(float(cam[0]))
			var f: Vector3 = s.focus
			f.y -= 0.25
			main.camera.look_at_from_position(f + Vector3(sin(b) * float(cam[1]), float(cam[2]), cos(b) * float(cam[1])), f)
		if n % every == 0 and n >= warm:
			await RenderingServer.frame_post_draw
			_save(out + "/%s-%04d.png" % [u.phase if u.phase != "" else "end", n])
		n += 1

# 시험할 사람: --who=lady면 영주의 아내, 적지 않으면 아내
func _who(ps: People) -> Dictionary:
	for q in ps.list:
		if q.who == str(args.get("who", "wife")): return q
	return ps.list[0]

# 얼굴과 걸음을 찍을 때에는 다른 사람을 화면에서 치운다. --all=1이면 그대로 둔다
func _alone(ps: People, p: Dictionary) -> void:
	for q in ps.list:
		if q.idx != p.idx and not args.has("all"):
			for mi in q.meshes: mi.visible = false

# 식구가 다니는 길과 걸음 (#46): 이어진 자리 사이에 막는 것이 없는지, 디딘 발이 땅에서 얼마나 미끄러지는지, 밤에 집 안에 있는지
func _people() -> void:
	var w: World = main.world
	var ps: People = w.people
	var out := {"edges": [], "days": {}}
	for a in People.NODES:
		for b in People.NODES[a].link:
			if a > b: continue
			var pa := ps.at(a)
			var pb := ps.at(b)
			var n := int(pa.distance_to(pb) / 0.05) + 1
			var room := INF
			var where := Vector2.ZERO
			for i in n + 1:
				var q := pa.lerp(pb, float(i) / n)
				for o in w.obstacles + w.near_walk(q):
					if o.has("person") or o.has("animal"): continue
					var nr := w._nearest(o, q)
					var g: float = -1.0 if nr[2] else (nr[0] as Vector2).distance_to(q) - nr[1]
					if g < room:
						room = g
						where = q
			out.edges.append([a, b, snappedf(pa.distance_to(pb), 0.01), snappedf(room, 0.01), [snappedf(where.x, 0.01), snappedf(where.y, 0.01)]])
	var p: Dictionary = _who(ps)
	var ids := []
	for b in ["foot.L", "toe.L", "foot.R", "toe.R"]: ids.append(p.sk.find_bone(b))
	var dt := 1.0 / 30.0
	p.fresh = false
	var steps := []
	var clock := [0.0]
	ps.stepped.connect(func(q: Dictionary, part: String, at: Vector3): steps.append([snappedf(clock[0], 0.001), part, snappedf(at.x, 0.01), snappedf(at.z, 0.01), w.ground_kind(at), snappedf(q.speed, 0.01)]))
	for tm in ["late", "night", "morning"]:
		w.set_time(tm)
		var secs := float(args.get("secs", "180"))
		var stats := {"day_k": snappedf(w.day_k, 0.001), "walk_s": 0.0, "path_m": 0.0, "min_room": INF, "in_s": 0.0, "stops": [], "dress": [], "night_out_s": 0.0}
		var slips := []
		var was := []
		for i in int(secs / dt):
			var a0: Vector2 = p.pos
			var st: String = p.state
			var wore: String = p.outfit
			ps.step(dt, Vector3(200, 0, 0), p.node.position + Vector3(0, 1, 5))
			clock[0] += dt
			if p.outfit != wore: stats.dress.append([p.outfit, snappedf(i * dt, 0.1), "안" if p.inside else "밖", p.state])
			if p.outfit == "night" and not p.inside: stats.night_out_s += dt # 밤 옷으로 밖에 있던 시간은 0이어야 한다
			stats.path_m += a0.distance_to(p.pos)
			if p.state == "walk": stats.walk_s += dt
			elif st == "walk": stats.stops.append([p.node_at, snappedf(p.pos.x, 0.01), snappedf(p.pos.y, 0.01), int(rad_to_deg(p.yaw)), snappedf(i * dt, 0.1), p.inside])
			if p.inside: stats.in_s += dt
			for o in w.obstacles + w.near_walk(p.pos):
				if o.has("person") or o.has("animal"): continue
				var nr := w._nearest(o, p.pos)
				stats.min_room = minf(stats.min_room, -1.0 if nr[2] else (nr[0] as Vector2).distance_to(p.pos) - nr[1])
			var now := []
			for k in ids: now.append((p.sk.global_transform * p.sk.get_bone_global_pose(k)).origin)
			if p.state == "walk" and st == "walk" and was.size() == 4:
				var best := 0
				for k in 4: # 두 프레임 모두에서 가장 낮은 점이 디딘 점이다
					if (now[k].y + was[k].y) - (0.0 if k % 2 == 1 else 0.055) < (now[best].y + was[best].y) - (0.0 if best % 2 == 1 else 0.055): best = k
				slips.append(Vector2(now[best].x - was[best].x, now[best].z - was[best].z).length() / dt)
			was = now
		slips.sort()
		if slips.size() > 0: stats.slip = [snappedf(slips[slips.size() / 2], 0.001), snappedf(slips[slips.size() * 9 / 10], 0.001)]
		out.days[tm] = stats
	out.steps = steps
	# 어느 때에 밤이 되어도 집으로 돌아가는가: 낮의 여러 순간에서 밤으로 바꾸고, 집에 닿기까지의 시간을 잰다
	var backs := []
	for t in 12:
		w.set_time("late")
		ps.dress(p, "day")
		p.home = false
		ps.put(p, p.stops[t % p.stops.size()])
		p.left = 0.0
		for i in int((2.0 + t * 1.9) / dt): ps.step(dt, Vector3(200, 0, 0), p.node.position + Vector3(0, 1, 5))
		w.set_time("night")
		var sec := 0.0
		while sec < 200.0 and not (p.inside and p.state == "stand" and p.node_at == p.nook):
			ps.step(dt, Vector3(200, 0, 0), p.node.position + Vector3(0, 1, 5))
			sec += dt
		backs.append(snappedf(sec, 0.1))
		if sec >= 200.0: # 못 들어갔으면 모두의 상태를 적는다
			for q in ps.list: print("못 들어감 ", t, " ", q.who, " ", q.state, " home=", q.home, " inside=", q.inside, " at=", q.node_at, " route=", q.route, " goal=", q.goal, " left=", snappedf(q.left, 0.1), " pos=", q.pos, " outfit=", q.outfit)
	out.backs = backs
	print("집에 닿기까지(초) ", backs)
	# 시선 (#56): 주인공이 앞과 옆에 서 있을 때, 한 번에 얼마나 오래 마주 보고, 곁눈(눈이 고개보다 12도 넘게 돌아감)이 얼마나 이어지고, 눈을 몇 번 깜박이는가
	out.gaze = []
	for deg in [0, 35, 70]:
		w.set_time("late")
		ps.put(p, p.nook)
		var g := {"옆": deg, "마주 봄": 0.0, "가장 긴 마주 봄": 0.0, "가장 긴 곁눈": 0.0, "분당 깜박임": 0}
		var secs2 := 120.0
		var run := 0.0
		var side := 0.0
		var shut0 := false
		for i in int(secs2 / dt):
			p.left = 99.0 # 걸어 나가지 않게 한다
			var b: float = p.yaw + deg_to_rad(deg)
			ps.step(dt, p.node.position + Vector3(sin(b), 0, cos(b)) * 1.5, p.node.position + Vector3(0, 1, 5))
			run = run + dt if p.met else 0.0
			side = side + dt if absf(p.eyes.x) > deg_to_rad(12.0) else 0.0
			g["마주 봄"] += dt / secs2 if p.met else 0.0
			g["가장 긴 마주 봄"] = maxf(g["가장 긴 마주 봄"], run)
			g["가장 긴 곁눈"] = maxf(g["가장 긴 곁눈"], side)
			var sh: bool = p.blink < 0.0
			if sh and not shut0: g["분당 깜박임"] += 60.0 / secs2
			shut0 = sh
		for k in g: g[k] = snappedf(g[k], 0.01)
		out.gaze.append(g)
	print("시선 ", JSON.stringify(out.gaze))
	# 바라보고 있는 동안에는 옷이 바뀌지 않고, 눈을 돌리면 바뀌는가
	var cam: Camera3D = main.get_viewport().get_camera_3d()
	ps.put(p, p.nook)
	p.home = true
	w.set_time("night")
	var from := w.from_house(1.8, 0.0)
	var watch := []
	for look in [true, false]:
		cam.global_position = Vector3(from.x, p.node.position.y + 1.6, from.y)
		cam.look_at(Vector3(p.pos.x, p.node.position.y + 1.0, p.pos.y) if look else Vector3(2.0 * from.x - p.pos.x, p.node.position.y + 1.0, 2.0 * from.y - p.pos.y))
		for i in int(12.0 / dt): ps.step(dt, Vector3(200, 0, 0), cam.global_position)
		watch.append([("보는 동안" if look else "돌아선 뒤"), p.outfit])
	out.watch = watch
	print(watch)
	var fa := FileAccess.open(args.get("out", "user://people.json"), FileAccess.WRITE)
	fa.store_string(JSON.stringify(out, "  "))
	fa.close()
	for e in out.edges: print(e)
	for d in out.days: print(d, " ", out.days[d])

# 얼굴의 시험대 (#52): 정한 자리와 빛에서 가까이, 말할 만한 거리, 조작 카메라의 거리로 굽는다. 고칠 때마다 같은 그림을 견준다
# --scenes=late,noon,…  --shots=near,side,talk,play  --look=1이면 카메라 쪽을 본다
const FACE_SCENES := {
	"late": ["late", "sun", "garden", 0.0], "noon": ["noon", "sun", "garden", 0.0], "morning": ["morning", "sun", "garden", 0.0],
	"evening": ["evening", "sun", "garden", 0.0], "cloud": ["late", "cloud", "garden", 0.0], "back": ["late", "sun", "garden", 180.0],
	"hall": ["night", "sun", "hearth", 0.0]}
const FACE_SHOTS := {"near": [0.0, 0.62, 0.0], "side": [38.0, 0.66, 0.02], "talk": [-22.0, 1.5, 0.05], "play": [12.0, 3.4, 0.25],
	"photo": [-1.7, 1.405, 0.0, 18.5], "photo40": [40.0, 1.405, 0.0, 15.9], "photo78": [75.8, 1.405, 0.0, 15.9], "photo84": [84.0, 1.405, 0.0, 15.9], "rphoto40": [-40.0, 1.405, 0.0, 15.9], "rphoto78": [-75.8, 1.405, 0.0, 15.9],
	"pairl": [80.0, 2.6, 0.1, 34.0], "pairr": [-80.0, 2.6, 0.1, 34.0], "backl": [28.0, 2.5, 0.12, 30.0], "backr": [-28.0, 2.5, 0.12, 30.0], "bust": [0.0, 7.0, 0.0, 7.0],
	"behind": [180.0, 0.95, 0.12], "over": [150.0, 0.95, 0.5], "follow": [180.0, 3.4, 1.1], "waist": [180.0, 1.5, -0.25]} # photo: 멀리서 좁은 화각으로, 입력 그림과 같은 원근 (닮음을 재는 데 쓴다)
# 카메라와 뼈의 자리를 적는다: 그림의 화소가 모형의 어느 점인지 바깥에서 셈하는 데 쓴다 (pipeline/people/turn/ingame.py)
func _dump_pose(p: Dictionary, to: String) -> void:
	var t := func(x: Transform3D) -> Array: return [x.basis.x.x, x.basis.y.x, x.basis.z.x, x.origin.x, x.basis.x.y, x.basis.y.y, x.basis.z.y, x.origin.y, x.basis.x.z, x.basis.y.z, x.basis.z.z, x.origin.z]
	var bones := {}
	for i in p.sk.get_bone_count(): bones[p.sk.get_bone_name(i)] = t.call(p.sk.global_transform * p.sk.get_bone_global_pose(i))
	var f := FileAccess.open(to, FileAccess.WRITE)
	f.store_string(JSON.stringify({"camera": t.call(main.camera.global_transform), "fov": main.camera.fov, "bones": bones}))

# 영상 속의 인물은 고개를 돌려도 눈이 카메라 쪽을 조금 따라온다. --video_gaze를 붙이면 견주는 장의 시선에 맞춘다 (rad, 왼쪽이 +)
const VIDEO_GAZE := {"photo": Vector2(0.06, 0.0), "photo40": Vector2(0.2, 0.0), "photo78": Vector2(0.34, 0.0)}

func _face() -> void:
	var dir: String = args.get("out", "user://face")
	DirAccess.make_dir_recursive_absolute(dir)
	var w: World = main.world
	var ps: People = w.people
	var p: Dictionary = _who(ps)
	var dt := 1.0 / 30.0
	for c in main.get_children():
		if c is CanvasLayer: c.visible = false
	_alone(ps, p)
	for sc in str(args.get("scenes", "late,noon,morning,evening,cloud,back,hall")).split(","):
		var e: Array = FACE_SCENES[sc]
		if w.mood != e[1]: w.apply_mood(e[1])
		if w.time_name != e[0]: w.set_time(e[0])
		p.home = sc == "hall"
		p.fresh = false
		ps.dress(p, "night" if sc == "hall" else "day")
		main.hero.place(-30.0, 0.0, 0.0)
		ps.put(p, p.nook if e[2] == "hearth" else e[2])
		p.yaw += deg_to_rad(e[3])
		p.left = 1e6
		p.calm = not args.has("look")
		if args.has("face_hero"):                           # 주인공이 이만큼 앞에 마주 서고, 인물은 고개를 들어 바라본다 (--shots=pairl,pairr,backl,backr와 함께)
			var to_hero := Vector2(sin(p.yaw), cos(p.yaw)) * float(args["face_hero"])
			main.hero.place(p.pos.x + to_hero.x, p.pos.y + to_hero.y, p.yaw + PI)
			p.calm = false
			p.met = true
			p.meet = 1e6
		p.fresh_light = true
		for i in 45: ps.step(dt, main.hero.position, p.node.position)
		for sp in str(args.get("shots", "near,side,talk,play")).split(","):
			var sh: String = sp.get_slice(":", 0)       # --shots=near:shut 처럼 뒤에 half, shut(감은 눈), glance(곁눈)를 붙인다
			var pose: String = sp.get_slice(":", 1) if ":" in sp else ""
			var q: Array = FACE_SHOTS.get(sh, [float(sh.substr(1)), 1.405, 0.0, 15.9])      # 목록에 없는 이름은 각도다: a-15는 오른쪽으로 15도
			p.glance = Vector2(0.26, 0.0) if pose == "glance" else Vector2.ZERO
			if args.has("video_gaze"): p.glance = VIDEO_GAZE.get(sh, p.glance)
			p.eyes = p.glance
			p.dart = 9.0
			p.blink = {"half": 0.055, "shut": 0.01}.get(pose, 3.0)      # 세 번 움직인 뒤에 반쯤, 또는 다 감긴다
			if not args.has("face_hero"): p.ap.seek(2.6, true)    # 서 있는 동작이 흐르는 만큼 고개가 돈다. 장마다 같은 때로 돌려놓아야 찍는 차례와 상관없이 같은 각도로 견준다
			for i in 3: main.step(dt)
			var hd: Vector3 = (p.sk.global_transform * p.sk.get_bone_global_pose(p.head)).origin + Vector3(0, 0.055, 0)
			var a: float = p.yaw + deg_to_rad(q[0])
			var fov: float = main.camera.fov
			if q.size() > 3: main.camera.fov = q[3]
			main.camera.look_at_from_position(hd + Vector3(sin(a) * q[1], q[2], cos(a) * q[1]), hd - Vector3(0, 0.0 if q[1] < 1.0 or q.size() > 3 else 0.12 * q[1], 0))
			if args.has("studio"):                          # 사진과 같은 고른 앞빛, 회색 배경, 선형 톤: 같은 모형과 셰이더가 빛만 바꾸면 어디까지 가는지 본다
				var st: PackedFloat64Array = str(args["studio"]).split_floats("/")   # 하늘빛/앞빛/노출/앞빛의 방위(도)/높이(도)
				var sv: Environment = w.env
				sv.background_mode = Environment.BG_COLOR
				sv.background_color = Color(0.5, 0.505, 0.49)
				sv.background_energy_multiplier = 1.0 / st[2]
				sv.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
				sv.ambient_light_color = Color(1, 1, 1)
				sv.ambient_light_energy = st[0]
				sv.tonemap_mode = Environment.TONE_MAPPER_LINEAR
				sv.tonemap_exposure = st[2]
				sv.adjustment_enabled = false
				sv.glow_enabled = false
				sv.fog_enabled = false
				sv.volumetric_fog_enabled = false
				sv.ssao_enabled = false
				for ch in w.get_children():
					if ch is Node3D and ch != p.node and ch != w.sun and not ch.is_ancestor_of(p.node): ch.visible = false
				w.sun.light_color = Color(1, 1, 1)
				w.sun.light_energy = st[1]
				var sa: float = p.yaw + deg_to_rad(st[3])
				w.sun.look_at_from_position(Vector3.ZERO, -Vector3(sin(sa) * cos(deg_to_rad(st[4])), sin(deg_to_rad(st[4])), cos(sa) * cos(deg_to_rad(st[4]))))
				p.mats.skin.set_shader_parameter("shade", 1.0)
				p.mats.hair.set_shader_parameter("shade", 1.0)
				p.mats.skin.set_shader_parameter("fill", 0.0)
				p.mats.hair.set_shader_parameter("fill", 0.0)
			main.world.update_reflection(main.camera)       # 카메라를 직접 옮겼으니 물에 비친 그림도 이 자리에서 다시 그린다
			for v: String in str(args.get("mats", "")).split("|"): # 재질의 값을 바꾼 가지마다 한 장씩: --mats="이름=skin:lift:3,skin:glint:0.1/-0.1/0.09/0.4|..."
				var nv: PackedStringArray = v.split("=")
				var was: Array = []
				if nv.size() > 1:
					for one: String in nv[1].split(",", false):
						var kv: PackedStringArray = one.split(":")
						var x: PackedFloat64Array = kv[2].split_floats("/")
						was.append([kv[0], kv[1], p.mats[kv[0]].get_shader_parameter(kv[1])])
						p.mats[kv[0]].set_shader_parameter(kv[1], x[0] if x.size() == 1 else (Vector2(x[0], x[1]) if x.size() == 2 else (Vector3(x[0], x[1], x[2]) if x.size() == 3 else Vector4(x[0], x[1], x[2], x[3]))))
				await RenderingServer.frame_post_draw
				await RenderingServer.frame_post_draw
				var to: String = dir if nv.size() < 2 else dir + "/" + nv[0]
				DirAccess.make_dir_recursive_absolute(to)
				_save("%s/%s-%s.png" % [to, sc, sp.replace(":", "-")])
				if args.has("dump"): _dump_pose(p, "%s/%s-%s.json" % [to, sc, sp.replace(":", "-")])
				for old: Array in was: p.mats[old[0]].set_shader_parameter(old[1], old[2])
			main.camera.fov = fov

# (--pose= 대신 --shots=near:shut,photo40:half 를 쓴다)
# 식구의 모습을 그린다: --test=film --out=<폴더> --cam=<몸에서 본 방위(도)>:<거리>:<높이>[:<보는 높이>],... --frames=36 --from=garden --to=yard
# --warm=1.2(먼저 걷는 시간) --times=late,night --beside=0.8(주인공을 옆에 나란히 세운다)
# --mats="skin:rim:0,cloth:roughness:0.9|..." 재질의 값을 |로 나눈 가지마다 바꿔 본다
# --fov=12 카메라의 세로 화각(도): 멀리서 좁게 찍어 입력 그림처럼 원근이 거의 없게 한다 (영주의 아내의 앞, 옆, 뒤를 그림과 견줄 때)
func _film() -> void:
	var dir: String = args.get("out", "user://film")
	DirAccess.make_dir_recursive_absolute(dir)
	var w: World = main.world
	var ps: People = w.people
	var p: Dictionary = _who(ps)
	var dt := 1.0 / 30.0
	for c in main.get_children():
		if c is CanvasLayer: c.visible = false
	_alone(ps, p)
	if args.has("fov"): main.camera.fov = float(args["fov"])
	for tm in str(args.get("times", w.time_name)).split(","):
		if tm != w.time_name: w.set_time(tm)
		p.home = w.day_k < People.NIGHT
		var vi := 0
		for v in str(args.get("mats", "")).split("|"):
			for q in v.split(",", false):
				var e := q.split(":")
				if e[1] == "albedo": p.mats[e[0]].albedo_color = Color(float(e[2]), float(e[2]), float(e[2]))
				else: p.mats[e[0]].set(e[1], float(e[2]))
			var k := 0
			for c in str(args.get("cam", "35:3.2:1.3")).split(","):
				var q := c.split(":")
				main.hero.place(-30.0, 0.0, 0.0)
				ps.put(p, args.get("from", "garden"))
				p.left = 1e6
				if args.get("to", "") != "": ps.go(p, args["to"])
				for i in int(float(args.get("warm", "1.0")) / dt): ps.step(dt, main.hero.position, p.node.position)
				if args.has("beside"):
					var s: Vector2 = p.pos + Vector2(cos(p.yaw), -sin(p.yaw)) * float(args["beside"])
					main.hero.place(s.x, s.y, p.yaw)
				for i in int(args.get("frames", "1")):
					main.step(dt)
					var a: float = p.yaw + deg_to_rad(float(q[0]))
					var t: Vector3 = p.node.position + Vector3(0, float(q[3]) if q.size() > 3 else 0.92, 0)
					if args.has("beside"): t += Vector3(cos(p.yaw), 0, -sin(p.yaw)) * float(args["beside"]) * 0.5
					main.camera.look_at_from_position(p.node.position + (t - p.node.position) * Vector3(1, 0, 1) + Vector3(sin(a) * float(q[1]), float(q[2]), cos(a) * float(q[1])), t)
					await RenderingServer.frame_post_draw
					_save("%s/%s-v%d-c%d-%03d.png" % [dir, tm, vi, k, i])
				k += 1
			vi += 1

func _herd_run(secs: float) -> Dictionary:
	var w: World = main.world
	var dt := 1.0 / 30.0
	var st := []
	for a in w.animals.list:
		st.append({"kind": a.kind, "home": a.pos, "path": 0.0, "far": 0.0, "min_room": INF, "states": {}, "stuck": 0, "overlap": INF, "slip": 0.0})
	var hero_min := INF
	var n := int(secs / dt)
	for i in n:
		var t := i * dt
		var hp := Vector3(0, 0, 0)
		if t > secs * 0.5:
			var u := fmod((t - secs * 0.5) * 1.1, 116.0)
			hp = Vector3(-30.0 + (u if u < 58.0 else 116.0 - u), 0, -42.0 + 6.0 * sin(t * 0.13))
		var was := []
		for a in w.animals.list: was.append(a.pos)
		w.animals.step(dt, hp, Vector3(0, 0, 1000))
		for k in st.size():
			var a: Dictionary = w.animals.list[k]
			var s: Dictionary = st[k]
			s.path += a.pos.distance_to(was[k])
			s.far = maxf(s.far, a.pos.distance_to(s.home))
			s.states[a.state] = s.states.get(a.state, 0) + 1
			if i % 10 == 0:
				var f := Vector2(sin(a.yaw), cos(a.yaw))
				for e in [-1.0, 0.0, 1.0]:
					var q: Vector2 = a.pos + f * e * a.len
					for o in w.near_bounds(q) + w.obstacles:
						if o == a.block or o.has("box"): continue
						var nr: Array = w._nearest(o, q)
						var gap: float = q.distance_to(nr[0]) - nr[1] - a.r
						if o.has("animal"): s.overlap = minf(s.overlap, gap)
						else: s.min_room = minf(s.min_room, gap)
				if t > secs * 0.5: hero_min = minf(hero_min, a.pos.distance_to(Vector2(hp.x, hp.z)))
	var out := {"secs": secs, "hero_min": snappedf(hero_min, 0.01), "animals": []}
	for k in st.size():
		var s: Dictionary = st[k]
		var a: Dictionary = w.animals.list[k]
		for q in s.states: s.states[q] = snappedf(float(s.states[q]) / n, 0.01)
		out.animals.append({"kind": s.kind, "end": [snappedf(a.pos.x, 0.1), snappedf(a.pos.y, 0.1)], "path_m": snappedf(s.path, 0.1), "far_m": snappedf(s.far, 0.1),
			"min_room_m": snappedf(s.min_room, 0.001), "animal_gap_m": snappedf(s.overlap, 0.001), "states": s.states})
	return out

# 그리지 않고, 똑바로 걷고 뛸 때 카메라가 좌우와 앞뒤로 얼마나 흔들리는지 잰다 (#27 넷째 판). 프레임마다 카메라, 몸의 자리
# (디딘 발 고정이 옮기는 뿌리), 골반의 자리를 적고, 셈은 tools/cam_sway.py가 한다.
func _camera_sway() -> void:
	var rows := {}
	for fps in [30.0, 60.0]:
		for sg in [["walk", _stick(0, -1, 0.5)], ["run", _stick(0, -1, 1.0)]]:
			main.hero.place(0.0, 0.0, 0.0)
			_set_cam(PI, 0.14, 4.2)
			var out := []
			for i in int(fps * 7.0):
				_step(1.0 / fps, sg[1])
				var c: Vector3 = main.camera.global_position
				var h: Vector3 = main.hero.position
				var b: Vector3 = main.hero.bone_world("hips")
				out.append([c.x, c.y, c.z, h.x, h.y, h.z, b.x, b.y, b.z])
			rows["%s-%d" % [sg[0], int(fps)]] = out
	# 출발, 멈춤, 뒤로 돌기, 벽 타기: 카메라가 몸보다 앞서 나갔다가 되돌아오거나 몸을 놓치지 않는지 본다
	var gs: Vector2 = main.world.from_house(10.0, -3.4)
	var gd: Vector2 = main.world.from_house(-1.0, 1.0) - main.world.from_house(0, 0)
	for sg in [["turns", Vector2.ZERO, 0.0, [[IDLE, 0.5], [_stick(0, -1, 1.0), 2.5], [IDLE, 1.5], [_stick(0, 1, 1.0), 2.0], [_stick(1, 0, 1.0), 2.0], [IDLE, 1.5]]],
			["wall", gs, atan2(gd.x, gd.y), [[_stick(0, -1, 1.0), 4.0], [IDLE, 1.5]]]]:
		main.hero.place(sg[1].x, sg[1].y, sg[2])
		_set_cam(sg[2] + PI, 0.14, 4.2)
		var out := []
		for st in sg[3]:
			for i in int(30.0 * st[1]):
				_step(1.0 / 30.0, st[0])
				var h: Vector3 = main.hero.position
				var tg: Vector3 = main.cam.target
				out.append([tg.x, tg.y, tg.z, h.x, h.y, h.z, main.hero.speed])
		rows[sg[0]] = out
	var fa := FileAccess.open(args.get("out", "user://camera.json"), FileAccess.WRITE)
	fa.store_string(JSON.stringify(rows))
	fa.close()

# 몸의 가장자리에서 집의 벽과 버팀목까지의 가장 짧은 거리(m). 음수면 몸이 파고들었다.
func _house_clear(p: Vector2) -> float:
	var best := INF
	for o in main.world.obstacles:
		if not (o.has("box") or o.has("seg")): continue
		var nr: Array = main.world._nearest(o, p)
		var d: float = (p - nr[0]).length()
		d = -d if nr[2] else d - nr[1]
		best = minf(best, d - Hero.BODY_RADIUS)
	return best

# 몸의 가장자리에서 울타리와 문기둥, 문짝까지의 가장 짧은 거리(m)
func _fence_clear(p: Vector2) -> float:
	var best := INF
	for o in main.world.near_bounds(p):
		if not o.has("fence"): continue
		var nr: Array = main.world._nearest(o, p)
		best = minf(best, p.distance_to(nr[0]) - nr[1] - Hero.BODY_RADIUS)
	for h in main.world.farm.info.get("haystacks", []): # 건초더미도 함께 잰다
		best = minf(best, p.distance_to(Vector2(h.x, h.z)) - 1.15 * float(h.scale) - Hero.BODY_RADIUS)
	return best

# 화면을 터치해서 조이스틱과 카메라, 버튼이 되는지 본다. 터치는 Input.parse_input_event로 넣는다.
func _touch() -> void:
	var out: String = args.get("out", "user://touch")
	DirAccess.make_dir_recursive_absolute(out)
	main.paused = false
	Engine.max_fps = 30
	var vp_size := get_viewport().get_visible_rect().size
	var res := {}
	var h: Hero = main.hero
	var st: Dictionary = main.world.terrain.start
	h.place(st.pos[0], st.pos[1], st.hero_yaw)
	main.cam.yaw = st.cam_yaw
	await _wait(0.5)
	# 1. 왼쪽 아래를 누르고 위로 조금 민다: 걷기
	var c := Vector2(vp_size.x * 0.18, vp_size.y * 0.7)
	_touch_ev(0, c, true)
	_drag_ev(0, c + Vector2(0, -0.5 * main.input.radius))
	var p0 := h.position
	await _wait(2.0)
	res["walk"] = {"state": h.state, "moved": snappedf((h.position - p0).length(), 0.01)}
	_save(out.path_join("touch-walk.png"))
	# 2. 끝까지 민다: 뛰기
	_drag_ev(0, c + Vector2(0, -1.2 * main.input.radius))
	p0 = h.position
	await _wait(1.5)
	res["run"] = {"state": h.state, "moved": snappedf((h.position - p0).length(), 0.01)}
	_save(out.path_join("touch-run.png"))
	# 3. 손을 뗀다: 선다
	_touch_ev(0, c, false)
	await _wait(1.5)
	res["release"] = {"state": h.state}
	# 4. 오른쪽을 끌어서 카메라를 돌린다 (조이스틱과 동시에)
	var yaw0: float = main.cam.yaw
	var r := Vector2(vp_size.x * 0.75, vp_size.y * 0.5)
	_touch_ev(1, r, true)
	for i in 10:
		_drag_ev(1, r + Vector2(-20 * (i + 1), 0))
		await _wait(0.05)
	_touch_ev(1, r + Vector2(-200, 0), false)
	res["look"] = {"yaw_change": snappedf(main.cam.yaw - yaw0, 0.01)}
	# 5. "디버그"를 누르면 흰 버튼들이 펴지고, 접힌 동안에는 그 자리의 터치가 카메라로 간다
	main.set_debug(false)
	var hidden: Vector2 = main.btn_swap.get_global_rect().get_center()
	res["debug"] = {"closed": not main.btn_swap.is_visible_in_tree(), "blocked_closed": main.input._blocked(hidden)}
	_save(out.path_join("touch-debug-off.png"))
	var dc: Vector2 = main.btn_debug.get_global_rect().get_center()
	main.pause_ui.open()
	await _wait(0.5)
	_touch_ev(4, dc, true)
	_mouse_ev(dc, true)
	await _wait(0.1)
	_touch_ev(4, dc, false)
	_mouse_ev(dc, false)
	await _wait(0.3)
	res["debug"]["opened"] = main.btn_swap.is_visible_in_tree()
	res["debug"]["blocked_open"] = main.input._blocked(main.btn_swap.get_global_rect().get_center())
	_save(out.path_join("touch-debug-on.png"))
	# 버튼 위의 터치는 조작으로 쓰지 않고 버튼을 누른다: 조작 좌우 바꾸기
	var b: Button = main.btn_swap
	var bc := b.get_global_rect().get_center()
	_touch_ev(2, bc, true)
	_mouse_ev(bc, true)
	await _wait(0.1)
	_touch_ev(2, bc, false)
	_mouse_ev(bc, false)
	await _wait(0.2)
	res["swap_button"] = {"swapped": main.input.swapped, "stick_started": main.input.stick != null}
	# 6. 바꾼 뒤에는 오른쪽이 조이스틱이다
	var c2 := Vector2(vp_size.x * 0.82, vp_size.y * 0.7)
	_touch_ev(3, c2, true)
	_drag_ev(3, c2 + Vector2(0, -0.5 * main.input.radius))
	p0 = h.position
	await _wait(1.5)
	res["swapped_walk"] = {"state": h.state, "moved": snappedf((h.position - p0).length(), 0.01)}
	_touch_ev(3, c2, false)
	_save(out.path_join("touch-swapped.png"))
	main.set_debug(false, true) # 시험이 고른 것을 남기지 않는다
	var f := FileAccess.open(out.path_join("touch.json"), FileAccess.WRITE)
	f.store_string(JSON.stringify(res, "  "))
	f.close()
	print(JSON.stringify(res))

func _wait(sec: float) -> void:
	await get_tree().create_timer(sec).timeout

func _touch_ev(i: int, p: Vector2, pressed: bool) -> void:
	var e := InputEventScreenTouch.new()
	e.index = i
	e.position = p
	e.pressed = pressed
	Input.parse_input_event(e)

func _drag_ev(i: int, p: Vector2) -> void:
	var e := InputEventScreenDrag.new()
	e.index = i
	e.position = p
	Input.parse_input_event(e)

func _mouse_ev(p: Vector2, pressed: bool) -> void:
	var e := InputEventMouseButton.new()
	e.button_index = MOUSE_BUTTON_LEFT
	e.position = p
	e.global_position = p
	e.pressed = pressed
	Input.parse_input_event(e)

# 그리는 양을 잰다. 이 환경의 GPU(lavapipe)로는 시간을 믿을 수 없으므로, 물체와 draw call, 삼각형의 수를 센다.
# 장면마다 한 가지씩 숨겨서, 그 몫이 얼마인지 본다.
# 이 환경에서 한 장을 그리는 시간(CPU로 그린다)을 무리를 하나씩 빼며 잰다 (#26). 폰의 GPU 시간과 단위는 다르지만, 셰이더를
# 고치기 전과 뒤의 비, 무리마다의 몫을 견줄 수 있다. --hides=all,no-terrain,no-ssao,no-reflect처럼 고르고, --frames로 장수를 정한다.
func _cost() -> void:
	var st: Dictionary = main.world.terrain.start
	var S := Vector3(st.pos[0], 0, st.pos[1])
	var views := [["play", S, st.hero_yaw, [st.cam_yaw, 0.14, 4.2]], ["shore", Vector3(-3, 0, 24), 0.0, [PI, 0.12, 5.0]],
		["forest", Vector3(6, 0, -26), PI, [0.0, 0.2, 5.0]]]
	var n := int(args.get("frames", "5"))
	var rep := {}
	for v in views:
		if args.has("views") and not v[0] in str(args["views"]).split(","): continue
		main.hero.place(v[1].x, v[1].z, v[2])
		_set_cam(v[3][0], v[3][1], v[3][2])
		for h in str(args.get("hides", "all,no-terrain,no-ssao,no-reflect")).split(","):
			var env: Environment = main.world.env
			var was := env.ssao_enabled
			var hid := []
			var mats := []
			var vals := []
			var flat := StandardMaterial3D.new()
			flat.albedo_color = Color(0.2, 0.25, 0.1)
			# no-ssao+terrain처럼 여럿을 함께 뺄 수 있다. 구석 그늘을 끈 때와 켠 때의 땅의 몫을 견준다
			for g in (h.substr(3).split("+") if h != "all" else PackedStringArray()):
				if g == "ssao": env.ssao_enabled = false
				elif g == "rest": # 땅만 남긴다
					for k in main.world.perf_groups:
						if k == "terrain": continue
						for q in main.world.perf_groups[k]:
							if q.visible:
								q.visible = false
								hid.append(q)
					for q in main.world.grass_chunks + [main.hero]:
						if q.visible:
							q.visible = false
							hid.append(q)
				elif g == "ground": # 땅의 셰이더를 한 가지 색으로 바꾼다
					for q in main.world.perf_groups.terrain:
						mats.append([q, q.material_override])
						q.material_override = flat
				elif "=" in g: # 땅의 셰이더의 값
					for m in [main.world.terrain_mat, main.world.terrain_far_mat, main.world.terrain_deep_mat, main.world.terrain_refl_mat]:
						var key: String = g.get_slice("=", 0)
						vals.append([m, key, m.get_shader_parameter(key)])
						m.set_shader_parameter(key, float(g.get_slice("=", 1)))
				elif g == "reflect": main.world.refl_wanted = false
				elif g == "glow": env.glow_enabled = false
				elif g == "sss": RenderingServer.sub_surface_scattering_set_quality(RenderingServer.SUB_SURFACE_SCATTERING_QUALITY_DISABLED)
				elif g == "shadow": main.world.sun.shadow_enabled = false
				else:
					for q in (main.world.grass_chunks if g == "grass" else main.world.perf_groups.get(g, [])):
						if q.visible:
							q.visible = false
							hid.append(q)
			for i in 3: await _draw_frame(0.0001, IDLE)
			var ms := []
			for i in n:
				var t := Time.get_ticks_usec()
				await _draw_frame(0.0001, IDLE)
				ms.append((Time.get_ticks_usec() - t) / 1000.0)
			ms.sort()
			rep["%s/%s" % [v[0], h]] = ms[ms.size() / 2]
			print("cost ", v[0], " ", h, " ", "%.0f ms" % ms[ms.size() / 2], "  ", ms.map(func(x): return int(x)))
			env.ssao_enabled = was
			main.world.refl_wanted = true
			env.glow_enabled = Settings.preset().glow
			main.world.sun.shadow_enabled = true
			RenderingServer.sub_surface_scattering_set_quality(int(ProjectSettings.get_setting("rendering/environment/subsurface_scattering/subsurface_scattering_quality")) as RenderingServer.SubSurfaceScatteringQuality)
			for q in hid: q.visible = true
			for q in mats: q[0].material_override = q[1]
			for q in vals: q[0].set_shader_parameter(q[1], q[2])
	var f := FileAccess.open(args.get("out", "user://cost.json"), FileAccess.WRITE)
	f.store_string(JSON.stringify(rep, " "))

func _perf() -> void:
	var out: String = args.get("out", "user://perf.json")
	var st: Dictionary = main.world.terrain.start
	var S := Vector3(st.pos[0], 0, st.pos[1])
	var views := [["play", S, st.hero_yaw, [st.cam_yaw, 0.14, 4.2]], ["wall", S, st.hero_yaw - 0.54, [st.cam_yaw - 0.54, 0.22, 4.2]], ["wide", S, st.hero_yaw, [st.cam_yaw, 0.32, 9.0]],
		["toward-house", S, 2.48, [2.48 + PI, 0.22, 4.2]], ["fjord", Vector3(-3, 0, 24), 0.0, [PI, 0.12, 5.0]],
		["east", Vector3(34, 0, 2), PI / 2.0, [-PI / 2.0, 0.16, 5.0]], ["forest", Vector3(6, 0, -26), PI, [0.0, 0.2, 5.0]]]
	# 집 안: 화덕 쪽을 보는 장면과 문 쪽을 보는 장면 (_house_views의 in-hall, in-door)
	for hv in _house_views():
		if hv[0] in ["in-hall", "in-door"]: views.append([hv[0], hv[1], hv[2], hv[3]])
	var hide := {"all": [], "no-grass": main.world.grass_chunks}
	for k in main.world.perf_groups: hide["no-" + k] = main.world.perf_groups[k]
	hide["no-hero"] = [main.hero]
	# --hides=all,no-grass처럼 고르면 그 경우만 센다 (자가 점검은 all만 센다)
	if args.has("hides"):
		var keep: PackedStringArray = str(args["hides"]).split(",")
		for k in hide.keys():
			if not k in keep: hide.erase(k)
	# --views=play,east처럼 고르면 그 장면만 센다
	if args.has("views"):
		var vk: PackedStringArray = str(args["views"]).split(",")
		views = views.filter(func(v): return v[0] in vk)
	# 밭 안에서 본 장면은 --views로 고를 때만 센다. 자가 점검의 기준선에는 아직 없다 (#19)
	for v in _view_list():
		if v[0] in ["jetty", "jetty-back", "beach-wide", "training", "sty", "pasture", "sheep"] and v[0] in str(args.get("views", "")).split(","): views.append([v[0], v[1], v[2], v[3]])
	if "field" in str(args.get("views", "")):
		views.append(["field", Vector3(104.0, 0, -27.0), 1.2, [1.5 + PI, 0.12, 3.8]])
	var report := {}
	for v in views:
		main.hero.place(v[1].x, v[1].z, v[2])
		_set_cam(v[3][0], v[3][1], v[3][2])
		for h in hide:
			for n in hide[h]: n.visible = false
			for i in 4:
				_step(0.0001, IDLE)
				await RenderingServer.frame_post_draw
			var r := {}
			for key in ["objects", "draw_calls", "primitives"]:
				var id: int = {"objects": RenderingServer.RENDERING_INFO_TOTAL_OBJECTS_IN_FRAME,
					"draw_calls": RenderingServer.RENDERING_INFO_TOTAL_DRAW_CALLS_IN_FRAME,
					"primitives": RenderingServer.RENDERING_INFO_TOTAL_PRIMITIVES_IN_FRAME}[key]
				r[key] = RenderingServer.get_rendering_info(id)
			report["%s/%s" % [v[0], h]] = r
			print(v[0], " ", h, " ", r)
			for n in hide[h]: n.visible = true
	var f := FileAccess.open(out, FileAccess.WRITE)
	f.store_string(JSON.stringify(report, " "))

# 집의 재질 가림 그림: 판자(빨강), 뗏장(초록), 지붕의 풀 카드(파랑), 돌(노랑)을 빛 없이 칠하고 나머지는 숨긴다.
# pipeline/structures/compare.py가 이 그림으로 게임 화면에서 벽과 지붕의 색을 잰다.
func _house_mask(path: String) -> void:
	var w = main.world
	var shown := []
	for c in w.get_children():
		if c != w.house and c is Node3D and c.visible:
			c.visible = false
			shown.append(c)
	main.hero.visible = false
	var env: Environment = w.env
	var saved := [env.background_mode, env.background_color, env.fog_enabled, env.ssao_enabled, env.glow_enabled,
		env.adjustment_enabled, env.tonemap_mode]
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color.BLACK
	env.fog_enabled = false
	env.ssao_enabled = false
	env.glow_enabled = false
	env.adjustment_enabled = false
	env.tonemap_mode = Environment.TONE_MAPPER_LINEAR
	var cols := {"wood": Color(1, 0, 0), "turf": Color(0, 1, 0), "grass": Color(0, 0, 1), "stone": Color(1, 1, 0)}
	var mis: Array = w.house.find_children("*", "MeshInstance3D", true, false)
	for mi in mis:
		var key := "wood"
		for k in cols:
			if mi.name.begins_with(k): key = k
		var m := StandardMaterial3D.new()
		m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		m.albedo_color = cols[key]
		if key == "grass":
			var src: StandardMaterial3D = mi.get_surface_override_material(0)
			m.albedo_texture = src.albedo_texture
			m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
			m.alpha_scissor_threshold = src.alpha_scissor_threshold
			m.albedo_color = Color(0, 0, 50) # 텍스처의 색을 지우고 파랑만 남긴다
		mi.material_overlay = null
		mi.material_override = m
	for i in 3: await RenderingServer.frame_post_draw
	_save(path)
	for mi in mis: mi.material_override = null
	for c in shown: c.visible = true
	main.hero.visible = true
	env.background_mode = saved[0]
	env.background_color = saved[1]
	env.fog_enabled = saved[2]
	env.ssao_enabled = saved[3]
	env.glow_enabled = saved[4]
	env.adjustment_enabled = saved[5]
	env.tonemap_mode = saved[6]


func _hide_ui() -> void:
	for c in main.get_children():
		if c is CanvasLayer: c.visible = false

# ---- 점검 구조 (tools/review.py, game/README.md의 "자가 점검 구조") ----
# 엽서 장면: 풍경을 보는 정해 둔 장면. 이름은 _view_list의 이름이다.
const REVIEW_VIEWS := ["play", "wall", "close", "fjord", "waterline", "shore", "forest", "sky-up", "toward-house",
	"west", "along-west", "in-hall", "cape", "ridge"]
# 움직이는 구간: 이름, 주인공의 자리(x, z)와 방향, 카메라(yaw, pitch, 거리), 조이스틱, 프레임 수,
# 프레임마다 카메라의 yaw에 더하는 값. 주인공의 방향과 카메라의 yaw가 null이면 처음 자리와 처음 화면의 값을 쓴다.
func _review_seqs() -> Array:
	var st: Dictionary = main.world.terrain.start
	var hy: float = st.hero_yaw
	var cy: float = st.cam_yaw
	var S := Vector2(st.pos[0], st.pos[1])
	var W := Vector2(-5.0, 29.8)
	return [
		# 물가로 달리기: 여섯째 판의 물을 고칠 때 쓴 장면과 같다(--test=shore-run의 기본값)
		["shore-run", Vector2(0, 17.6), 0.0, [PI, 0.14, 4.2], _stick(0, -1, 1.0), 36, 0.0],
		# 물가 바로 앞까지 뛰어가서 선다. 카메라는 가깝고 조금 내려다본다: 사용자가 "아주 가까이 가면 흔들린다"고 한 물 (#27)
		["shore-close", Vector2(-3, 24.5), 0.0, [PI - 0.35, 0.30, 3.0], _stick(0, -1, 1.0), 48, 0.0],
		# 처음 자리에서 건너편 벽을 따라 천천히 훑는다(프레임마다 0.003 rad, 화면 가운데에서 1화소쯤): 먼 숲과 벼랑 (#28)
		["pan-wall", S, hy - 0.54, [cy - 0.95, 0.10, 4.2], IDLE, 36, 0.003],
		# 서쪽의 바위 언덕과 등성이를 천천히 훑는다: 가까운 바위의 판과 틈 (#30). 자가 점검의 기본 구간은 아니다
		["pan-west", Vector2(-34, 8), -1.5708, [-1.5708 + PI - 0.05, 0.1, 5.0], IDLE, 36, 0.003],
		# 마당에서 개울 너머의 밭과 울타리를 천천히 훑는다: 되풀이되는 무늬가 멀리서 지글거리는지 (#19, 사용자가 0.1.76에서 찾음).
		# 봄의 이랑이 가장 잘 드러나므로 --season=spring으로 본다. 자가 점검의 기본 구간은 아니다
		["pan-field", Vector2(14, -5), 1.75, [4.86, 0.18, 4.6], IDLE, 24, 0.002],
		# 보리밭 가운데에서 먼 밭을 천천히 훑는다: 25 m 밖에 세운 이삭 띠가 지글거리는지 (#19). 자가 점검의 기본 구간은 아니다
		["pan-crop", Vector2(84, -19.0), 1.9, [1.9 + PI + 0.25, 0.14, 4.4], IDLE, 24, 0.002],
		# 개울을 걸어서 건넌다: 발 둘레의 물결 (#19). 자가 점검의 기본 구간은 아니다. --seq-step=8로 건너는 동안을 짧게 본다
		["brook-wade", Vector2(52.5, 8.5), PI / 2.0, [PI / 2.0 + PI + 0.45, 0.30, 3.8], _stick(0, -1, 0.5), 24, 0.0],
		# 수련장의 말뚝 앞에서 천천히 훑는다: 감긴 밧줄이 일렁이는지 (#22, 사용자가 0.1.121에서 찾음). 자가 점검의 기본 구간은 아니다
		["pan-pell", Vector2(19.0, -6.6), 2.55, [2.55 + PI, 0.14, 4.2], IDLE, 20, 0.0023],
		# 마당을 걷는다: 풀과 가까운 땅
		["yard-walk", S, hy, [cy, 0.16, 4.2], _stick(0, -1, 0.5), 36, 0.0],
		# 처음 화면을 멈춘 채로 본다: 물결, 구름, 풀의 바람처럼 저절로 움직이는 것만 남는다
		["still", S, hy, [cy, 0.14, 4.2], IDLE, 24, 0.0],
		# 지붕의 연기가 흐르는 모습 (#32). 자가 점검의 기본 구간은 아니다
		["smoke-still", Vector2(3.6, 4.0), PI + 0.15, [0.15, -0.16, 5.0], IDLE, 24, 0.0],
		# 보리밭 사이의 길을 달린다: 줄기가 세워지고 눕는 거리와 바람결 (#19). 자가 점검의 기본 구간은 아니다
		["field-run", Vector2(84, -19.0), 1.9, [1.9 + PI + 0.25, 0.14, 4.4], _stick(0, -1, 1.0), 24, 0.0],
		# 물가에 붙어 서서 본다(주인공도 카메라도 멈춘다): 사용자가 "물가에 서 있어도 시야에 따라 계속 떨린다"고 한 물 (#27).
		# 걸을 수 있는 땅의 남쪽 끝(z 30.1)에서 폭포 쪽, 해 쪽, 발밑의 물을 본다.
		["shore-still-fall", W, 0.0, [-2.71, 0.14, 4.2], IDLE, 30, 0.0],
		["shore-still-sun", W, 0.0, [2.06, 0.14, 4.2], IDLE, 30, 0.0],
		["shore-still-down", W, 0.0, [PI - 0.35, 0.30, 3.0], IDLE, 30, 0.0],
		# 물가에 서서 폭포 쪽을 천천히 돌아본다(프레임마다 0.01 rad, 손가락으로 천천히 끄는 빠르기): "시야에 따라 떨린다" (#27)
		["shore-pan", W, 0.0, [-2.89, 0.14, 4.2], IDLE, 36, 0.01],
		# 밤하늘을 천천히 훑는다: 별이 켜졌다 꺼지는지 (#41). --times=night --time-seqs=night-pan으로 본다. 자가 점검의 기본 구간은 아니다
		["night-pan", Vector2(6.9, 36.5), 1.30, [4.34, -0.10, 4.6], IDLE, 30, 0.003],
		# 가끔 부는 센 바람의 앞머리가 풀밭과 보리밭을 쓸고 지나간다. 마지막 값은 앞머리가 시작하는 자리(주인공에서 바람이 오는 쪽으로 몇 m)다.
		# 자가 점검의 기본 구간은 아니다. --seq-step=4로 네 걸음마다 그리면 지나가는 모습 전체를 짧게 본다 (#32)
		["gust-yard", S, hy, [cy, 0.12, 4.2], IDLE, 48, 0.0, 14.0],
		["gust-meadow", Vector2(-20, -26), 0.4, [0.4 + PI, 0.16, 4.2], IDLE, 48, 0.0, 14.0],
		["gust-field", Vector2(84, -19.0), 1.9, [1.9 + PI + 0.25, 0.16, 4.8], IDLE, 48, 0.0, 14.0],
	]

var _mask_saved := {}
var _mask_nodes := []
var _mask_over := []

# 가림 그림을 그릴 준비: 빛, 하늘의 빛, 안개, 화면 효과를 끄고 노출을 1로 둔다. 셰이더는 review_mask를 보고 겉면의
# 종류를 색으로 칠한다(shaders/review_mask.gdshaderinc). 주인공은 빨강, 집과 가구는 자홍으로 덮는다.
# 나머지 일반 재질(가까운 나무, 들꽃)은 빛이 없어 검게 나온다.
func _mask_begin() -> void:
	var e: Environment = main.world.env
	_mask_saved = {"fog_enabled": e.fog_enabled, "volumetric_fog_enabled": e.volumetric_fog_enabled,
		"glow_enabled": e.glow_enabled, "ssao_enabled": e.ssao_enabled, "ssil_enabled": e.ssil_enabled,
		"ssr_enabled": e.ssr_enabled, "sdfgi_enabled": e.sdfgi_enabled, "tonemap_mode": e.tonemap_mode,
		"tonemap_exposure": e.tonemap_exposure, "tonemap_white": e.tonemap_white,
		"adjustment_enabled": e.adjustment_enabled, "ambient_light_source": e.ambient_light_source,
		"reflected_light_source": e.reflected_light_source}
	_mask_saved["aa"] = get_viewport().screen_space_aa
	for k in ["fog_enabled", "volumetric_fog_enabled", "glow_enabled", "ssao_enabled", "ssil_enabled", "ssr_enabled",
			"sdfgi_enabled", "adjustment_enabled"]:
		e.set(k, false)
	e.tonemap_mode = Environment.TONE_MAPPER_LINEAR
	e.tonemap_exposure = 1.0
	e.tonemap_white = 1.0
	e.ambient_light_source = Environment.AMBIENT_SOURCE_DISABLED
	e.reflected_light_source = Environment.REFLECTION_SOURCE_DISABLED
	get_viewport().screen_space_aa = Viewport.SCREEN_SPACE_AA_DISABLED
	_mask_nodes = []
	for n in get_tree().root.find_children("*", "Light3D", true, false) + \
			get_tree().root.find_children("*", "ReflectionProbe", true, false):
		if n.visible:
			n.visible = false
			_mask_nodes.append(n)
	_mask_over = []
	_mask_cover(main.hero, Color(1, 0, 0))
	for g in ["house", "furniture", "animals", "people"]: # 울타리는 셰이더가 스스로 칠한다(잘라낸 자리를 지킨다)
		for n in main.world.perf_groups.get(g, []): _mask_cover(n, Color(1, 0, 1))
	RenderingServer.global_shader_parameter_set("review_mask", 1.0)

func _mask_cover(root: Node, c: Color) -> void:
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.albedo_color = c
	m.disable_fog = true
	var list: Array = root.find_children("*", "GeometryInstance3D", true, false)
	if root is GeometryInstance3D: list.append(root)
	for g in list:
		_mask_over.append([g, g.material_override])
		g.material_override = m

func _mask_end() -> void:
	RenderingServer.global_shader_parameter_set("review_mask", 0.0)
	var e: Environment = main.world.env
	for k in _mask_saved:
		if k == "aa": get_viewport().screen_space_aa = _mask_saved[k]
		else: e.set(k, _mask_saved[k])
	for n in _mask_nodes: n.visible = true
	for o in _mask_over: o[0].material_override = o[1]
	_mask_nodes = []
	_mask_over = []

func _save_mask(path: String) -> void:
	_mask_begin()
	for i in 2: await RenderingServer.frame_post_draw
	_save(path)
	_mask_end()

func _set_quality(q: String) -> void:
	while Settings.level != q: Settings.next_level()
	main._apply_quality()

# 하루를 한 자리에서 이어 본다 (#37). --day-view=set-west --day-n=48 --day-from=0 --day-to=24: 시각을 고르게 나눠 한 장씩 저장하고,
# 그때의 해의 높이와 빛의 세기를 day.json에 적는다. 빛이 튀는 곳이 있는지 tools 없이 이웃한 두 장의 차이로 본다.
func _day() -> void:
	var out: String = args.get("out", "user://day")
	DirAccess.make_dir_recursive_absolute(out)
	var views := {}
	for v in _view_list(): views[v[0]] = v
	_hide_ui()
	var n := int(args.get("day-n", "48"))
	var a := float(args.get("day-from", "0"))
	var b := float(args.get("day-to", "24"))
	await _pose_view(views[str(args.get("day-view", "play"))])
	var rec := []
	for i in n:
		_set_clock(lerpf(a, b, float(i) / n))
		for k in 4: await RenderingServer.frame_post_draw
		_save(out.path_join("%03d.png" % i))
		var m: Dictionary = main.world.mood_values(main.world.mood)
		rec.append({"clock": main.world.clock, "alt": m.sun_alt, "az": m.sun_az, "light": main.world.sun.light_energy, "exposure": main.world.exposure_out, "day": m.day})
	var f := FileAccess.open(out.path_join("day.json"), FileAccess.WRITE)
	f.store_string(JSON.stringify(rec))
	f.close()

# 색 보정의 판을 견준다 (#29). 자리마다 한 번만 자세를 잡고, 판마다 보정만 바꿔 저장한다.
# --variants="이름;exposure:1.1,saturation:0.9|이름;tonemap:4" --moods=sun,cloud --views=play,west
# 폴더: <out>/<판>/<날씨>/<장면>.png. 이름만 적은 판은 지금의 값이다. 쓸 수 있는 값은 world.gd의 _apply_grade에 있다. tonemap은 Environment.ToneMapper의 번호다.
func _tones() -> void:
	var set_f := []
	var set_t := []
	var set_l := []
	var set_w := []
	var out: String = args.get("out", "user://tones")
	var views := {}
	for v in _view_list(): views[v[0]] = v
	_hide_ui()
	for mood in str(args.get("moods", "sun,cloud")).split(",", false):
		main.world.grade_test = {}
		main.world.apply_mood(mood)
		for name in str(args.get("views", "play,west,wall,toward-house")).split(",", false):
			main.world.grade_test = {}
			main.world._apply_grade(main.world.mood_values(mood))
			await _pose_view(views[name])
			for va in str(args.get("variants", "now")).split("|", false):
				var parts := va.split(";")
				var g := {}
				if parts.size() > 1:
					for kv in parts[1].split(",", false): g[kv.split(":")[0]] = float(kv.split(":")[1])
				# f.이름:값은 숲(먼 그림)의, t.이름:값은 땅의, l.이름:값은 가까운 나무의 잎의, w.이름:값은 물의 셰이더 값이다. 다음 판에서는 기본값으로 되돌린다.
				for k in set_f: main.world.forest_mat.set_shader_parameter(k, null)
				for k in set_t: main.world.terrain_mat.set_shader_parameter(k, null)
				for k in set_l:
					for l in main.world.leaf_mats: l.set_shader_parameter(k, null)
				set_l = []
				for k in set_w: main.world.water_mat.set_shader_parameter(k, null)
				set_w = []
				set_f = []
				set_t = []
				for k in g:
					if String(k).begins_with("f."):
						main.world.forest_mat.set_shader_parameter(String(k).substr(2), g[k])
						set_f.append(String(k).substr(2))
					elif String(k).begins_with("t."):
						main.world.terrain_mat.set_shader_parameter(String(k).substr(2), g[k])
						set_t.append(String(k).substr(2))
					elif String(k).begins_with("l."):
						for l in main.world.leaf_mats: l.set_shader_parameter(String(k).substr(2), g[k])
						set_l.append(String(k).substr(2))
					elif String(k).begins_with("w."):
						main.world.water_mat.set_shader_parameter(String(k).substr(2), g[k])
						set_w.append(String(k).substr(2))
				main.world.grade_test = g
				main.world._apply_grade(main.world.mood_values(mood))
				for i in 6: await RenderingServer.frame_post_draw
				var dir := out.path_join(parts[0]).path_join(mood)
				DirAccess.make_dir_recursive_absolute(dir)
				_save(dir.path_join(name + ".png"))

# 점검 구조의 그림. --qualities=high,low --moods=sun,cloud --views=이름,이름 --seqs=이름,이름 --seq-low=이름,이름
# --mask-every=3. 폴더: <out>/<화질>-<날씨>/<장면>.png와 <장면>-mask.png,
# <out>/seq/<화질>-<날씨>/<구간>/000.png …, m000.png …(가림 그림), cams.json
# --times=morning,evening,night --time-views=play,along-west --time-seqs=still: 늦은 오후 다음에 이 시각들도 그린다 (#37).
# 폴더는 <화질>-<날씨>-<시각>이다. 시각은 h20.1처럼 몇 시인지로 적어도 된다
func _review() -> void:
	var out: String = args.get("out", "user://review")
	var qualities: PackedStringArray = str(args.get("qualities", "high,low")).split(",", false)
	var moods: PackedStringArray = str(args.get("moods", "sun,cloud")).split(",", false)
	var want_views: PackedStringArray = str(args.get("views", ",".join(REVIEW_VIEWS))).split(",", false)
	var want_seqs: PackedStringArray = str(args.get("seqs", "shore-run,shore-close,pan-wall,yard-walk,still,shore-still-fall,shore-still-sun,shore-still-down,shore-pan")).split(",", false)
	var low_seqs: PackedStringArray = str(args.get("seq-low", "shore-run,shore-close,pan-wall,shore-still-fall,shore-still-sun,shore-still-down,shore-pan")).split(",", false)
	var seq_mood: String = args.get("seq-mood", "sun")
	var every := int(args.get("mask-every", "3"))
	var views := {}
	for v in _view_list(): views[v[0]] = v
	var t0 := Time.get_ticks_msec()
	for q in qualities:
		_set_quality(q)
		# --scale=값: 그리는 해상도의 배율을 고정한다. 폰의 "자동" 화질은 0.5배까지 내려가 FSR로 키우므로,
		# 폰과 같은 조건으로 물의 깜박임을 잴 때 쓴다 (#27).
		if args.has("scale"):
			main.render_scale = float(args.scale)
			main._set_scale(main.render_scale)
		if args.has("fsr-sharp"): get_viewport().fsr_sharpness = float(args["fsr-sharp"])
		# --upscale=fsr2: 시간축으로 프레임을 모으는 FSR2로 키운다 (#27에서 폰의 깜박임을 견준다)
		if args.get("upscale", "") == "fsr2": get_viewport().scaling_3d_mode = Viewport.SCALING_3D_MODE_FSR2
		if args.get("upscale", "") == "taa": get_viewport().use_taa = true
		for mood in moods:
			main.world.apply_mood(mood)
			main._mood_label()
			var first: String = main.world.time_name
			for t: String in PackedStringArray([first]) + str(args.get("times", "")).split(",", false):
				var sub: String = "%s-%s" % [q, mood]
				# 다른 시각은 첫 화질에서만 다 그리고, 나머지 화질에서는 빛이 가장 센 저녁만 본다 (다 그리면 점검이 45분을 넘었다)
				if t != first and q != qualities[0] and (t != "evening" or mood != seq_mood): continue
				if t != first:
					sub += "-" + t
					_set_time(t)
				var dir := out.path_join(sub)
				DirAccess.make_dir_recursive_absolute(dir)
				for name in (want_views if t == first else str(args.get("time-views", "")).split(",", false)):
					if not views.has(name):
						push_warning("점검 구조: 없는 장면 " + name)
						continue
					await _pose_view(views[name])
					_save(dir.path_join(name + ".png"))
					if args.get("masks", "1") == "1": await _save_mask(dir.path_join(name + "-mask.png"))
				if mood != seq_mood: continue
				var time_seqs := str(args.get("time-seqs", "")).split(",", false)
				for sq in _review_seqs():
					if not (want_seqs if t == first else time_seqs).has(sq[0]): continue
					if t == first and q != qualities[0] and not low_seqs.has(sq[0]): continue
					await _review_seq(sq, out.path_join("seq").path_join(sub).path_join(sq[0]), every)
			if main.world.time_name != first: _set_time(first)
	print("review done in %.0f s" % ((Time.get_ticks_msec() - t0) / 1000.0))

func _set_time(t: String) -> void:
	if t.begins_with("h") and t.substr(1).is_valid_float(): # --times=h20.1: 그 시로 멈춘다
		_set_clock(float(t.substr(1)))
		return
	main.world.set_time(t)
	main.time_pick = t
	main._time_label()

func _set_clock(h: float) -> void:
	main.world.flow_speed = 0.0
	_set_time("flow")
	main.world.clock = fposmod(h, 24.0)
	main.world.apply_mood(main.world.mood)

# 움직이는 구간 하나: 먼저 그림을 모두 그리고, 같은 걸음을 처음부터 되풀이하며 every 프레임마다 가림 그림을 그린다.
# 가림 그림을 사이사이에 그리면 그만큼 물결과 구름의 시간이 더 흘러서, 깜박임을 재는 데 쓰는 고른 간격이 깨진다.
func _review_seq(sq: Array, dir: String, every: int) -> void:
	DirAccess.make_dir_recursive_absolute(dir)
	var dt := 1.0 / 30.0
	var rec := []
	for pass_i in 2:
		# 가림 그림을 그리는 둘째 걸음도 첫째와 같은 상태에서 시작해야 그림과 가림 그림이 맞는다
		_reset_hero()
		main.hero.place(sq[1].x, sq[1].y, sq[2])
		main.ride.cancel()
		_set_cam(sq[3][0], sq[3][1], sq[3][2])
		for i in 20: _step(dt, sq[4])
		# --pass=1: 시각이 흐를 때 해를 지나가는 구름을 바로 띄운다 (#37)
		if args.get("pass", "") == "1" and main.world.time_name == "flow": main.world.start_pass()
		if sq.size() > 7:
			main.world.blow(1, 0.95)
			var g: Dictionary = main.world.gusts[0]
			g.s = Vector2(sq[1]).dot(main.world.WIND_DIR) - float(sq[7])
			g.t = 3.0
		for i in int(args.get("seq-n", str(sq[5]))):
			for _k in int(args.get("seq-step", "1")) - 1: _step(dt, sq[4])
			main.cam.yaw += sq[6]
			if pass_i == 0:
				await _draw_frame(dt, sq[4])
				_save(dir.path_join("%03d.png" % i))
				var c: Camera3D = main.camera
				var f := -c.global_transform.basis.z
				var h: Vector3 = main.hero.position
				rec.append({"i": i, "cam": [c.global_position.x, c.global_position.y, c.global_position.z],
					"fwd": [f.x, f.y, f.z], "hero": [h.x, h.y, h.z], "speed": main.hero.speed})
			else:
				_step(dt, sq[4])
				if i % every == 0: await _save_mask(dir.path_join("m%03d.png" % i))
	var fa := FileAccess.open(dir.path_join("cams.json"), FileAccess.WRITE)
	fa.store_string(JSON.stringify({"every": every, "frames": rec}))
	fa.close()

# 폰의 "재기"와 "사진"을 이 환경에서 확인한다. 게임처럼 _process로 돌리고(멈추지 않는다), 결과를 out/bench.json에 적는다.
# 물이 보이는데 비친 그림을 끄는 일이 없는지 본다 (world.water_in_view). 걸을 수 있는 자리마다 카메라를 돌려 가며,
# 화면의 48×24 자리로 시선을 쏘아 땅보다 물에 먼저 닿는 것이 있는지 센다
func _waterview() -> void:
	main.paused = true
	var w = main.world
	var rng := RandomNumberGenerator.new()
	rng.seed = 7
	var n := {"all": 0, "on": 0, "seen": 0, "missed": 0}
	var miss := []
	while n.all < int(args.get("runs", "2500")):
		var x := rng.randf_range(-60.0, 160.0)
		var z := rng.randf_range(-60.0, 45.0)
		if not w.can_stand(Vector2(x, z), 0.0): continue
		main.hero.place(x, z, 0.0)
		main.cam.yaw = rng.randf() * TAU
		main.cam.pitch = rng.randf_range(-0.5, 0.7)
		main.cam.dist = 4.6
		main._update_camera(0.0, true)
		var c: Camera3D = main.camera
		var on: bool = w.water_in_view(c)
		var t := c.global_transform
		var tv := tan(deg_to_rad(c.fov) * 0.5)
		var vs := get_viewport().get_visible_rect().size
		var seen := false
		for i in 48:
			for j in 24:
				if seen: break
				var d := (-t.basis.z + t.basis.x * tv * vs.x / vs.y * (i / 23.5 - 1.0) + t.basis.y * tv * (j / 11.5 - 1.0)).normalized()
				if d.y > -0.0005: continue
				var far := t.origin.y / -d.y
				if far > 3400.0: continue
				var hit := t.origin + d * far
				if w.height(hit.x, hit.z) > -0.15: continue
				var s := 2.0
				var clear := true
				while s < far - 1.0:
					var q := t.origin + d * s
					if w.height(q.x, q.z) > q.y:
						clear = false
						break
					s *= 1.12
				seen = clear
		n.all += 1
		if on: n.on += 1
		if seen: n.seen += 1
		if seen and not on:
			n.missed += 1
			if miss.size() < 5: miss.append([x, z, main.cam.yaw, main.cam.pitch])
	print("WATERVIEW ", JSON.stringify(n), " ", miss)

func _bench() -> void:
	var out: String = args.get("out", "user://bench")
	DirAccess.make_dir_recursive_absolute(out)
	if args.has("window"): # 결과 창의 모양만 본다: 폰에서 받은 0.1.194의 값에 새로 적는 줄을 더해 가장 긴 글을 만든다
		var g := func(n, f, l, u, m): return {"name": n, "fps": f, "low1": l, "uneven": u, "gpu": m, "scale": 0.55}
		main.show_result(Bench.text({"fps": 30.0, "low1": 28.8, "goal": 30, "goal_sea": 60, "pick": 40, "why": "" if args.window == "cap" else "화면이 60 Hz에서 올라가지 않음", "cap": 60.0, "hz": 30.0, "told": 30.0,
			"uneven": 5.4, "raw_low1": 25.4, "raw_max": 42.0, "swappy": 0, "scale": 0.55, "scale_min": 0.55, "gpu_ms": 15.8, "breaks": 1,
			"segments": [g.call("처음 화면", 30.0, 30.0, 1.0, 18.9), g.call("물가", 30.0, 29.0, 5.0, 15.0), g.call("달리기", 30.0, 29.0, 4.0, 19.1), g.call("숲 비탈", 29.9, 29.0, 5.0, 19.1),
				g.call("원해", 30.0, 30.0, 4.0, 12.7), g.call("섬 근처", 29.9, 29.0, 14.0, 12.0), g.call("눈보라", 30.0, 29.0, 7.0, 13.1), g.call("집 안", 30.0, 29.0, 2.0, 16.2)],
			"ask": {"n": 1, "told": 30.0, "mode": 30.0, "err": "", "got": 60.0}, "rates": [10, 24, 30, 48, 60, 80, 96, 120],
			"trial": [{"want": 40, "fps": 33.0, "uneven": 100.0, "before": [30.0, 30.0], "after": [120.0, 120.0], "ok": true}, {"want": 60, "fps": 59.0, "uneven": 12.0, "before": [60.0, 60.0], "after": [120.0, 120.0], "ok": true}],
			"probe": [["전체", 20.0], ["미니맵", 19.8], ["전체", 20.2], ["미니맵", 20.0], ["전체", 20.0], ["비친 그림", 15.5], ["물", 17.4], ["풀", 16.6], ["땅", 16.7], ["숲과 나무", 18.7], ["농장", 18.9], ["해 그림자", 19.2], ["빛 번짐", 19.8], ["비껴 본 필터 2배로", 20.1], ["하늘빛 굽기", 20.2],
				["SMAA로 바꾸면", 20.5], ["사람", 20.6], ["횃불", 20.8], ["해상도 절반", 12.7], ["전체", 20.0], ["원해 전체", 10.6], ["원해의 물", 9.6], ["원해의 뭍", 10.1], ["배와 사람", 10.2], ["미니맵", 10.7], ["원해 전체", 10.6], ["눈보라 전체", 10.6], ["눈발", 10.7], ["눈보라의 물", 10.3], ["노 젓는 사람들", 10.3], ["눈보라 전체", 10.6]],
			"step_ms": 6.2, "step_p99": 11.2, "cpu_ms": 2.2, "when": "늦여름, 늦은 오후, 해", "quality": "자동", "screen": "3120×1440", "frames": 1323, "seconds": 48.0,
			"device": "SM-S926N", "os": "Android 35.S926NKSS9BYG8", "gpu": "Samsung Xclipse 940 (1.3.279)", "version": "0.1.194 (4424be3)", "time": "2026-12-29 10:03:06"}))
		for i in 3: await RenderingServer.frame_post_draw
		_save(out.path_join("window.png"))
		print("결과 창의 글자 크기 ", main.result_label.get_theme_font_size("font_size"), ", 창 ", main.result_panel.get_global_rect(), ", 화면 ", main.get_viewport().get_visible_rect().size)
		return
	main.paused = false
	if args.has("pace"): # 폰에서처럼 장수를 정한 채로 돈다: 원해의 목표가 60장으로 바뀌고, 끝나면 집의 장수로 돌아와야 한다
		main.pace_fps = 40
		main._set_smooth(40, false)
	main.start_bench()
	main.bench.seg_time = float(args.get("seg", "1.0"))
	main.bench.PROBE_SKIP = int(args.get("pskip", "14"))
	main.bench.PROBE_N = int(args.get("pn", "26"))
	var r: Array = [null]
	main.bench.finished.connect(func(x): r[0] = x)
	var map := {} # 자리마다 미니맵이 보였는가: 노는 화면과 같아야 드는 시간이 재기에 들어간다 (#91)
	var snap := false
	while r[0] == null:
		await get_tree().process_frame
		var b: Bench = main.bench
		if not b.running or b.trial >= 0: continue
		if b.probing and b.probe >= b.probes.size(): continue
		var k: String = b.probes[b.probe].name if b.probing else b.segs[b.seg].name
		map[k] = main.minimap.visible # 그 자리의 마지막 장이 남는다
		if not snap and k == "원해" and main.minimap.alpha >= 1.0 and not args.has("pace"):
			snap = true
			await RenderingServer.frame_post_draw
			_save(out.path_join("sea.png"))
	var want: bool = main.minimap.pick.show != "off"
	var seen: bool = map["원해"] == want and map["섬 근처"] == want and map["눈보라"] == want and map["원해의 물"] == want and not map["미니맵"] and not main.minimap.hold
	if main.minimap.pick.show == "auto": seen = seen and map["처음 화면"] and map["집 안"]
	print("재는 동안의 미니맵 ", map, ": ", "통과" if seen else "실패")
	if args.has("pace"):
		var goals: Array = r[0].segments.map(func(x): return x.goal)
		var ok: bool = goals[0] in [30, 40] and goals[4] == main.PACE_SEA and goals[7] in [30, 40] and main.pace_fps in [30, 40] and not main.sea.on
		print("자리마다의 목표 ", goals, ", 끝난 뒤 ", main.pace_fps, "장, 버튼 '", main.btn_smooth.text, "'\n", Bench.text(r[0]).left(400))
		print("재기의 장수 시험: ", "통과" if ok else "실패")
		return
	for i in 3: await RenderingServer.frame_post_draw
	_save(out.path_join("result.png"))
	var p1: String = await main.take_photo(true)
	var p2: String = await main.take_photo(false)
	var f := FileAccess.open(out.path_join("bench.json"), FileAccess.WRITE)
	f.store_string(JSON.stringify({"result": r[0], "photo_result": p1, "photo_scene": p2}, " "))
	f.close()

# 소리 (#38): 자리마다 게임을 실제 시간으로 돌리며 나오는 소리를 그대로 받아 적는다. 화면 없이(--headless) 돈다.
#   tools/godot.sh --headless -- --test=sound --out=...   그다음 tools/check_sound.py <폴더>
# 이름, x, z, 몸의 방향, 카메라의 방향, 초, 무엇을 하는가
# 발꿈치와 발끝의 점이 땅에서 얼마나 떠 있는지와, hero.gd가 발소리를 알린 때를 적는다 (#42). check_steps.py가 어긋남을 잰다
func _soles() -> void:
	main.paused = true
	var info := []
	var got := []
	main.hero.stepped.connect(func(part, _at, _run): got.append([part, part == "heel"]))
	for fps in [30.0, 60.0, 120.0]:
		for q in [["walk", 0.55], ["run", 1.0]]:
			for lead in [0.0, 0.068]:
				main.hero.place(-34.0, -8.0, 0.0)
				main.cam.yaw = PI
				main.hero.lead = lead
				var rows := []
				var ev := []
				for i in int(fps * 5.0):
					got.clear()
					_step(1.0 / fps, _stick(0.0, 1.0, q[1]))
					if i < fps * 1.0: continue
					var r := [snappedf(i / fps, 0.0001)]
					for k in ["Lheel", "Ltoe", "Rheel", "Rtoe"]: r.append(snappedf(main.hero.sole_y(k[0], k.substr(1)), 0.0001))
					rows.append(r)
					for g in got: ev.append([r[0], g[0], g[1]])
				info.append({"name": q[0], "fps": fps, "lead": lead, "rows": rows, "events": ev})
	var f := FileAccess.open(str(args.get("out", "user://soles.json")), FileAccess.WRITE)
	f.store_string(JSON.stringify(info))
	f.close()

const SOUND_SPOTS := [
	["yard", -10.0, -5.0, 0.98, -2.16, 10.0, ""],
	["yard-gust", -10.0, -5.0, 0.98, -2.16, 16.0, "gust"],
	["field", 96.0, -14.0, 0.0, 3.14, 8.0, ""],
	["brook", 51.0, 2.0, 1.57, -1.57, 10.0, ""],
	["shore", 20.0, 25.0, 0.0, 3.14, 12.0, ""],
	["jetty", 7.0, 38.0, 0.0, 3.14, 12.0, ""],
	["shore-turn", 20.0, 25.0, 0.0, 3.14, 12.0, "turn"],
	["hall", 1.0, -14.0, 1.57, -1.57, 12.0, ""],
	["hall-gust", 1.0, -14.0, 1.57, -1.57, 14.0, "gust"],
	["walk-in", 0.0, 0.0, 0.0, 0.0, 16.0, "enter"],
	["woods-gust", 51.0, 2.0, 1.57, -1.57, 16.0, "gust"],
	# 횃불(4.55, 18.1): 곁에 서서 카메라를 돌리는 것과, 7 m 떨어져서 카메라만 횃불 곁을 지나게 돌리는 것. --time=night로 잰다
	["torch-near", 5.6, 18.3, 0.0, 3.14, 10.0, "turn"],
	["torch-apart", 4.55, 11.1, 0.0, 3.14, 10.0, "turn"],
	# 발소리 (#42): 한 가지 땅을 똑바로 걷거나 뛴다. 바람과 물, 짐승은 끄고 발소리만 받아 적는다
	["step-grass", -34.0, -2.0, 0.0, 3.14, 6.0, "walk"],
	["step-path", 6.5, 2.0, 0.0, 3.14, 6.0, "walk"],
	["step-gravel", 22.0, 27.5, 1.57, -1.57, 6.0, "walk"],
	["step-wood", 7.0, 29.0, 0.0, 3.14, 6.0, "walk"],
	["step-water", 24.0, 33.0, 1.57, -1.57, 6.0, "walk"],
	["run-grass", -34.0, -8.0, 0.0, 3.14, 4.0, "run"],
	["run-gravel", 22.0, 27.5, 1.57, -1.57, 5.0, "run"],
	# 새와 짐승: 아침의 마당, 우리 앞, 방목지
	["birds", -10.0, 5.0, -1.25, 1.89, 40.0, "life"],
	["sty", -18.6, -13.2, -1.57, 1.47, 30.0, "life"],
	["pasture", 4.4, -33.6, 2.7, 5.5, 40.0, "life"],
	# 원해의 새 떼 (#80): 둘째 값은 배에서 떼까지의 거리(m)다
	["flock-near", 60.0, 0.0, 0.0, 0.0, 24.0, "flock"],
	["flock-far", 260.0, 0.0, 0.0, 0.0, 24.0, "flock"],
	# 배 (#63): 원해에서 끝까지 밀어 젓기, 노를 들고 떠 있기
	["row", 9.0, 34.0, 0.0, 3.14, 24.0, "row"],
	["drift", 9.0, 34.0, 0.0, 3.14, 24.0, "drift"],
]
# 켠 직후: 땅과 셰이더를 만드느라 화면이 멈춰 있는 것을 3초 동안 흉내 내고, 그동안 조용한지 받아 적는다
func _sound_start(rec: AudioEffectRecord, out: String) -> Dictionary:
	rec.set_recording_active(true)
	var t0 := Time.get_ticks_msec()
	for i in 5:
		await get_tree().process_frame
		OS.delay_msec(600)
	var stall := Time.get_ticks_msec() - t0
	while Time.get_ticks_msec() - t0 < stall + 5000: await get_tree().process_frame
	rec.set_recording_active(false)
	rec.get_recording().save_to_wav(out.path_join("start.wav"))
	return {"name": "start", "stall": stall / 1000.0, "woke": (main.sound.woke_ms - t0) / 1000.0, "track": [], "calls": [], "steps": [], "lead": 0.0, "rate": AudioServer.get_mix_rate()}

func _sound() -> void:
	var out: String = args.get("out", "user://sound")
	DirAccess.make_dir_recursive_absolute(out)
	Engine.max_fps = 60
	var want := str(args.get("spots", ""))
	var rec := AudioEffectRecord.new()
	AudioServer.add_bus_effect(0, rec)
	var cap := AudioEffectCapture.new() # 섞은 소리의 양을 센다. 화면 없이 돌 때에는 소리의 시계가 게임의 시계와 다르게 간다
	cap.buffer_length = 90.0
	AudioServer.add_bus_effect(0, cap)
	var info := []
	if want == "" or "start" in want.split(","): info.append(await _sound_start(rec, out))
	main.paused = true
	while not main.sound.awake: await get_tree().process_frame
	for q in SOUND_SPOTS:
		if want != "" and not str(q[0]) in want.split(","): continue
		main.world.gusts = [{}, {}] as Array[Dictionary]
		main.world.gust_wait = INF
		var stick := IDLE
		if q[6] == "enter": # 문 앞에서 걸어 들어간다
			var dr: Array = main.world.house_info.door
			var d0: Vector3 = main.world.house_tf * Vector3(dr[0], 0, dr[1])
			main.hero.place(d0.x, d0.z + 7.0, PI)
			main.cam.yaw = 0.0
			stick = _stick(0.0, -1.0, 0.6)
		else:
			main.hero.place(q[1], q[2], q[3])
			main.cam.yaw = q[4]
		var feet_only := str(q[6]) in ["walk", "run"]
		main.ride.cancel()
		if str(q[6]) in ["row", "drift", "flock"]:
			_to_sea()
			main.cam.yaw = main.ride.yaw + PI
			if q[6] == "flock": # 떼를 이물에서 오른쪽 앞으로 30도쯤에 둔다
				var c: Vector2 = main.ride.at + Vector2(sin(main.ride.yaw - 0.5), cos(main.ride.yaw - 0.5)) * float(q[1])
				main.sea.flock.sites[0] = [c.x, c.y, Flock.RADIUS]
				main.sea.flock.groups[0].position = Vector3(c.x, 0, c.y)
			if q[6] == "row": stick = {"x": 0.0, "y": -1.0, "m": 1.0, "run": false}
			main.sound.boat.keep_log = true
			main.sound.boat.notes = []
		if feet_only: stick = _stick(sin(q[3]), cos(q[3]), 0.55 if q[6] == "walk" else 1.0)
		AudioServer.set_bus_mute(AudioServer.get_bus_index("Outside"), feet_only)
		main.sound.life.quiet_animals = feet_only
		main.sound.life.keep_log = true
		main.sound.life.log_steps = []
		main.sound.life.log_calls = []
		main.sound.life.clock = cap
		main._update_camera(0.0, true)
		for i in 60: # 소리가 자리를 잡을 때까지
			await get_tree().process_frame
			_step(1.0 / 60.0, IDLE)
		rec.set_recording_active(true)
		cap.clear_buffer()
		var c0 := cap.get_pushed_frames() / AudioServer.get_mix_rate()
		if q[6] == "gust": main.world.blow(1, 1.0)
		var t0 := Time.get_ticks_usec()
		var last := t0
		var track := []
		while Time.get_ticks_usec() - t0 < float(q[5]) * 1e6:
			await get_tree().process_frame
			var now := Time.get_ticks_usec()
			var dt := minf((now - last) / 1e6, 0.05)
			last = now
			if q[6] == "turn": main.cam.yaw = q[4] + TAU * (now - t0) / 1e6 / float(q[5])
			_step(dt, stick)
			track.append([snappedf((now - t0) / 1e6, 0.001), snappedf(main.hero_in_k, 0.001), snappedf(main.sound.p_wind.volume_db, 0.01), snappedf(main.sound.p_gust[0].volume_db, 0.01), snappedf(main.sound.p_torch.volume_db, 0.01)])
		rec.set_recording_active(false)
		rec.get_recording().save_to_wav(out.path_join(str(q[0]) + ".wav"))
		if feet_only: # 녹음 효과는 앞의 몇십 ms를 빠뜨린다. 때를 잴 소리는 시계와 같은 곳에서 받는다
			var raw := FileAccess.open(out.path_join(str(q[0]) + ".f32"), FileAccess.WRITE)
			raw.store_buffer(cap.get_buffer(cap.get_frames_available()).to_byte_array())
			raw.close()
		var steps := []
		for l in main.sound.life.log_steps: steps.append([snappedf((l[0] - t0) / 1e6, 0.001), l[1], l[2], snappedf(l[3], 0.01), l[4], snappedf(l[5] - c0, 0.0001), snappedf(l[6], 0.0001)])
		var calls := []
		for l in main.sound.life.log_calls: calls.append([snappedf((l[0] - t0) / 1e6, 0.01), l[1], snappedf(l[2], 0.1)])
		info.append({"name": q[0], "track": track, "calls": calls, "clock": main.world.clock, "steps": steps, "boat": main.sound.boat.notes.duplicate(), "lead": snappedf(main.hero.lead, 0.0001), "rate": AudioServer.get_mix_rate()})
	var f := FileAccess.open(out.path_join("sound.json"), FileAccess.WRITE)
	f.store_string(JSON.stringify(info))
	f.close()

# --test=hitch: 달리는 동안 게임의 셈이 한 프레임에 몰리는지 잰다 (#26). 프레임마다 든 시간의 가운데 값, 느린 1%, 가장 느린 값과,
# 카메라가 움직이면 다시 고르는 일(풀, 울타리, 밭) 하나하나에 드는 시간을 적는다. 화면 없이(--headless) 돌려도 셈의 몫은 나온다.
func _hitch() -> void:
	var fps := float(args.get("fps", "40"))
	var dt := 1.0 / fps
	var all := []
	for leg in [["마당에서 물가로", -4.0, -6.0, 0.0], ["물가를 따라 동쪽으로", -20.0, 17.0, PI / 2.0], ["마당에서 비탈로", 6.0, -14.0, PI]]:
		main.hero.place(leg[1], leg[2], leg[3])
		main.cam.yaw = leg[3] + PI
		main._update_camera(0.0, true)
		main.input.override = {"x": 0.0, "y": -1.0, "m": 1.0, "run": true}
		var ms := []
		for i in int(4.0 * fps):
			var t0 := Time.get_ticks_usec()
			main.step(dt)
			ms.append((Time.get_ticks_usec() - t0) / 1000.0)
		ms = ms.slice(int(fps * 0.5))
		all.append_array(ms)
		print("달리기 ", leg[0], ": ", _spread(ms))
	main.input.override = null
	print("달리기 전체: ", _spread(all))
	var p: Vector3 = main.camera.global_position
	for job in [["풀", func(): main.world.update_grass(p, true)], ["울타리", func(): main.world.farm.update(p, true)], ["밭", func(): main.world.crops.update(p, main.world.grass_level, true)]]:
		var one := []
		for i in 30:
			var t0 := Time.get_ticks_usec()
			job[1].call()
			one.append((Time.get_ticks_usec() - t0) / 1000.0)
		print("다시 고르기 ", job[0], ": ", _spread(one))
	get_tree().quit()

func _spread(a: Array) -> String:
	var b := a.duplicate()
	b.sort()
	return "가운데 %.2f, 느린 1%% %.2f, 가장 느림 %.2f ms (%d번)" % [b[b.size() / 2], b[int(0.99 * (b.size() - 1))], b[-1], b.size()]

# --test=pace: 장마다 게임이 나아가는 시간이 얼마나 고른지, 폰과 비슷하게 흔들리는 시각을 만들어 잰다 (pace.gd, #26).
# 화면은 120 Hz의 칸에 맞춰 바뀌고, 재는 시각은 그 둘레에서 흔들리며(표준편차 1.2 ms), 스무 장에 한 장은 한 칸 늦는다(0.1.121의 고르지 않은 몫 4.7%)
func _pace() -> void:
	var ok := true
	for fps in [30, 40, 60]:
		var r := RandomNumberGenerator.new()
		r.seed = 5
		var hz := 120.0
		var c := Pace.new()
		var shown := 0.0
		var game := 0.0
		var last := 0.0
		var raw_err := []
		var new_err := []
		for i in 4000:
			var n := roundf(hz / fps) + (1.0 if r.randf() < 0.05 else 0.0)
			shown += n / hz
			var seen := shown + clampf(r.randfn(0.0, 0.0012), -0.0035, 0.0035)
			var dt := c.take(int(seen * 1e6) + 1000, fps, hz)
			if i > 5:
				raw_err.append(absf((seen - last) - n / hz) * fps * 100.0) # 화면에 떠 있던 시간과 게임이 나아간 시간의 차이, 한 장의 시간에 대한 %
				new_err.append(absf(dt - n / hz) * fps * 100.0)
				game += dt - n / hz
			last = seen
		print("%d장: 걸음의 폭이 어긋난 정도(한 장의 %%) 재던 대로 %s | 새 시계 %s | 쌓인 어긋남 %.1f ms" % [fps, _mean99(raw_err), _mean99(new_err), game * 1000.0])
		if _avg(new_err) > _avg(raw_err) * 0.2 or absf(game) > 0.1: ok = false
	# 120 Hz 화면을 30 Hz로 알고 세면, 한 칸씩 늦은 몫이 쌓였다가 한 장에 두 장만큼 나아간다 (S24+의 0.1.144)
	for hz in [30.0, 120.0]:
		var r := RandomNumberGenerator.new()
		r.seed = 5
		var c := Pace.new()
		var shown := 0.0
		var jumps := 0
		for i in 1800:
			shown += (5.0 if r.randf() < 0.045 else 4.0) / 120.0
			if c.take(int(shown * 1e6) + 1000, 30.0, hz) > 0.06: jumps += 1
		print("화면을 %.0f Hz로 알 때 1분 동안 두 장만큼 나아간 횟수: %d" % [hz, jumps])
		if jumps > 0: ok = false
	for q in [[40, 120.0, true], [40, 60.0, false], [40, 59.94, false], [60, 60.0, true], [30, 60.0, true], [60, 119.88, true], [40, 96.0, false], [40, 0.0, true]]:
		if Pace.fits(q[0], q[1]) != q[2]:
			ok = false
			print("::error::장수 %d와 %.2f Hz의 판정이 틀림" % [q[0], q[1]])
	# 고른 장수를 버티지 못하면 한 단계씩 낮아지고, 버티면 그대로 있다. 버튼을 다시 누르면 처음부터 다시 해 본다
	for q in [[60, 33.3, 0.5, 6, 40], [40, 33.3, 0.5, 6, 30], [40, 33.3, 0.7, 6, 40], [40, 33.3, 0.7, 31, 30], [40, 25.0, 0.5, 40, 40], [30, 41.7, 0.5, 40, 30]]:
		main.pace_fps = q[0]
		main._set_smooth(q[0], false)
		main.render_scale = q[2]
		Engine.max_fps = q[0]
		for i in q[3]:
			main.pace_ints.clear()
			for j in 60: main.pace_ints.append(q[1])
			main._check_pace()
			if main.pace_fps != q[0]: break
		print("%d장, 실제 간격 %.1f ms, 해상도 %d%%, %d초 뒤: %s" % [q[0], q[1], q[2] * 100, q[3], main.btn_smooth.text])
		if main.pace_fps != q[4]:
			ok = false
			print("::error::장수가 %d이 아니라 %d" % [q[4], main.pace_fps])
	# 화면이 30 Hz라고 답해도(S24+의 0.1.194) 곧바로 내려가지 않는다: 120 Hz를 청하고, 실제 간격이 고르면 40장에 남고, 고르지 않으면 여섯 번째 초에 30장이 된다
	Pace.fake = 30.0
	for q in [[25.0, 40, 0], [33.3, 30, 2]]:
		main._set_smooth(40, false)
		main.pace_fps = 40
		Engine.max_fps = 40
		var secs := 0
		for i in 12:
			main.pace_ints.clear()
			for j in 40: main.pace_ints.append(q[0])
			main._check_pace()
			secs += 1
			if main.pace_fps != 40: break
		var n: int = main.pace_ask.get("n", 0)
		print("화면이 30 Hz라고 답하고 실제 간격이 %.1f ms일 때: %d초 뒤 %d장, 120 Hz를 청한 횟수 %d, 까닭 '%s'" % [q[0], secs, main.pace_fps, n, main.pace_why])
		if main.pace_fps != q[1] or n != q[2] or (q[1] == 30 and secs != 6):
			ok = false
			print("::error::알려 준 주사율만 믿고 장수를 정함")
	# 원해에 나가면 60장, 돌아오면 집의 장수로 되돌아온다. 원해에서 버티지 못하면 그동안은 다시 해 보지 않는다. 지난번에 60 Hz까지만 올라간
	# 화면은 처음부터 30장으로 시작하고, 이제 120 Hz로 올라가면 다섯 번째 초에 40장이 된다
	var go := func(pick: int, cap: float, hz: float) -> Array:
		Pace.fake = hz
		main.pace_cap = cap
		main.pace_fps = 30
		main._set_smooth(pick, false)
		var got := [main.pace_fps]
		main.sea.on = true
		main.place_pace()
		got.append(main.pace_fps)
		main.sea.on = false
		main.place_pace()
		got.append(main.pace_fps)
		return got
	for q in [[40, 0.0, 120.0, [40, 60, 40]], [40, 60.0, 60.0, [30, 60, 30]], [30, 0.0, 120.0, [30, 30, 30]], [60, 0.0, 60.0, [60, 60, 60]]]:
		var got: Array = go.call(q[0], q[1], q[2])
		print("고른 장수 %d, 지난번 화면 %.0f Hz, 지금 %.0f Hz: 집 %d장, 원해 %d장, 다시 집 %d장" % ([q[0], q[1], q[2]] + got))
		if got != q[3]:
			ok = false
			print("::error::자리마다의 장수가 틀림")
	go.call(40, 60.0, 60.0)
	main.sea.on = true
	main.place_pace()
	main.render_scale = 0.5
	for i in 6:
		main.pace_ints.clear()
		for j in 60: main.pace_ints.append(33.3)
		main._check_pace()
	var low: int = main.pace_fps
	main.sea.on = false
	main.place_pace()
	main.sea.on = true
	main.place_pace()
	print("원해에서 버티지 못한 뒤: %d장, 집에 다녀온 뒤 %d장, 버튼 '%s'" % [low, main.pace_fps, main.btn_smooth.text])
	if low != 30 or main.pace_fps != 30: ok = false
	main.sea.on = false
	for hz in [60.0, 120.0]:
		go.call(40, 60.0, hz)
		main.pace_try = 0
		for i in 8: main._check_pace()
		print("30장으로 시작한 뒤 화면이 %.0f Hz로 답하면: %d장, 남긴 주사율 %.0f" % [hz, main.pace_fps, main.pace_cap])
		if main.pace_fps != (40 if hz > 100.0 else 30) or (main.pace_cap == 0.0) != (hz > 100.0): ok = false
	Pace.fake = 0.0
	main._keep_cap(0.0)
	main._set_smooth(40, false)
	# 40장에서 해상도를 낮추고 다시 올리지 않기로 한 뒤에 30장으로 내려가면, 30장의 자리에서 다시 시작하고 올리는 것도 다시 허락한다
	Settings.level = "auto"
	main._set_smooth(40, false)
	main.pace_fps = 40
	main.render_scale = 0.5
	main.auto_ceiling = 0.5
	Engine.max_fps = 40
	for i in 6:
		main.pace_ints.clear()
		for j in 60: main.pace_ints.append(33.3)
		main._check_pace()
	print("30장으로 내려간 뒤: 해상도 %d%%, 올릴 수 있는 끝 %d%%, 까닭 '%s'" % [main.render_scale * 100, main.auto_ceiling * 100, main.pace_why])
	if main.pace_fps != 30 or main.render_scale < 0.549 or main.auto_ceiling < 1.0 or main.pace_why == "":
		ok = false
		print("::error::낮은 장수에서 해상도를 다시 잡지 않음")
	# 재는 동안 전체의 시간이 18 ms에서 24 ms로 늘어도, 숨긴 것의 몫은 참값(1, 2, …, 7 ms)에 가깝게 나와야 한다
	var fake := []
	for i in 7: fake.append({"name": "무리%d" % (i + 1)})
	fake.push_front({"name": "전체"})
	fake.append({"name": "전체"})
	fake = Bench._with_base(fake, "전체")
	var told := []
	for i in fake.size():
		var full := lerpf(18.0, 24.0, pow(float(i) / (fake.size() - 1), 0.7))
		told.append([fake[i].name, full - (float(String(fake[i].name).substr(2)) if fake[i].name != "전체" else 0.0)])
	var worst := 0.0
	for x in Bench.savings(told, "전체"): worst = maxf(worst, absf(x[0] - float(String(x[1]).substr(2))))
	var ends := 0.0 # 예전처럼 처음과 끝의 평균에서 뺀 값
	for x in told:
		if x[0] != "전체": ends = maxf(ends, absf((told[0][1] + told[-1][1]) * 0.5 - x[1] - float(String(x[0]).substr(2))))
	print("숨긴 것의 몫이 참값에서 가장 어긋난 정도 %.2f ms, 처음과 끝의 평균에서 빼면 %.2f ms" % [worst, ends])
	if worst > 0.5:
		ok = false
		print("::error::숨긴 것의 몫을 잘못 셈")
	print("시계 시험: ", "통과" if ok else "::error::실패")
	get_tree().quit(0 if ok else 1)

func _avg(a: Array) -> float:
	var s := 0.0
	for x in a: s += x
	return s / maxf(a.size(), 1.0)

func _mean99(a: Array) -> String:
	var b := a.duplicate()
	b.sort()
	return "평균 %.2f, 느린 1%% %.2f" % [_avg(a), b[int(0.99 * (b.size() - 1))]]

# 지도 그림(home-map.png, #90)이 게임의 땅과 맞는지 본다. 게임에 놓인 물건과 땅의 높이에서 자리를 얻고, 그림에서는 같은 것의 색을 찾아
# 가운데를 잰다. 그림을 구운 스크립트의 셈을 쓰지 않으므로, 축이나 범위가 어긋나면 드러난다
func _minimap() -> void:
	var box: Dictionary = JSON.parse_string(FileAccess.get_file_as_string("res://data/home-map.json"))
	var img: Image = (load("res://assets/terrain/home-map.png") as Texture2D).get_image()
	if img.is_compressed(): img.decompress()
	var k := img.get_width() / float(box.w)
	var o := Vector2(box.x0, box.z0)
	var col := func(p: Vector2) -> Color:
		var q := Vector2i((p - o) * k)
		return img.get_pixel(clampi(q.x, 0, img.get_width() - 1), clampi(q.y, 0, img.get_height() - 1))
	# at 둘레 r m에서 want를 만족하는 화소의 가운데
	var middle := func(at: Vector2, r: float, want: Callable) -> Vector2:
		var sum := Vector2.ZERO
		var n := 0
		var c := int(r * k)
		for y in range(-c, c + 1):
			for x in range(-c, c + 1):
				var p := at + Vector2(x, y) / k
				if want.call(col.call(p)):
					sum += p
					n += 1
		return sum / n if n > 0 else Vector2.INF
	var roof := func(c: Color) -> bool: return c.r > 0.46 and c.r > c.g * 1.45 and c.g > c.b * 1.15
	var wood := func(c: Color) -> bool: return absf(c.r - 0.588) < 0.06 and absf(c.g - 0.439) < 0.06 and absf(c.b - 0.282) < 0.08
	var water := func(c: Color) -> bool: return c.b > c.r + 0.06
	var stone := func(c: Color) -> bool: return minf(c.r, minf(c.g, c.b)) > 0.68
	var list := [] # [이름, 게임의 자리, 지도의 자리]
	var hp: Array = main.world.terrain.house.pos
	var well: Vector2 = main.world.yard.footprints[0][0] # 밑자리의 차례는 farm.json의 yard와 같다: 우물, 장작더미, 창고
	var store: Vector2 = main.world.yard.footprints[2][0]
	list.append(["롱하우스", Vector2(hp[0], hp[2]), middle.call(Vector2(hp[0], hp[2]), 12.0, roof)])
	list.append(["창고", store, middle.call(store, 5.0, roof)])
	list.append(["우물", well, middle.call(well, 2.2, stone)])
	var br := AABB()
	for m in main.world.perf_groups.get("bridge", []):
		for mi in ([m] if m is MeshInstance3D else m.find_children("*", "MeshInstance3D", true, false)):
			var a: AABB = mi.global_transform * mi.get_aabb()
			br = a if br.size == Vector3.ZERO else br.merge(a)
	var bm := Vector2(br.get_center().x, br.get_center().z)
	list.append(["다리", bm, middle.call(bm, 6.0, wood)])
	# 물가: 땅의 높이가 물의 높이(0)를 지나는 곳과, 그림이 물빛으로 바뀌는 곳
	for x: float in [-30.0, -12.0, 30.0, 85.0, 130.0]:
		var zs := [INF, INF]
		var z := 10.0
		while z < 60.0 and zs.has(INF):
			if zs[0] == INF and main.world.height(x, z) < 0.0: zs[0] = z
			if zs[1] == INF and water.call(col.call(Vector2(x, z))): zs[1] = z
			z += 0.1
		list.append(["물가 x=%d" % int(x), Vector2(x, zs[0]), Vector2(x, zs[1])])
	# 개울: 게임이 그리는 물의 메시에서 그 줄의 가운데
	var flow := PackedVector3Array()
	for mi in main.world.find_children("*", "MeshInstance3D", true, false):
		if mi.mesh != null and mi.mesh.get_surface_count() > 0 and mi.mesh.surface_get_material(0) == main.world.stream_mat:
			flow = mi.mesh.surface_get_arrays(0)[Mesh.ARRAY_VERTEX]
	for z: float in [-40.0, 0.0]:
		var best := Vector2.ZERO
		var n := 0
		for v in flow:
			if absf(v.z - z) < 1.0:
				best += Vector2(v.x, v.z)
				n += 1
		best /= maxi(n, 1)
		var lo := INF
		var hi := -INF
		for i in 300:
			if water.call(col.call(Vector2(44.0 + i * 0.1, z))):
				lo = minf(lo, 44.0 + i * 0.1)
				hi = maxf(hi, 44.0 + i * 0.1)
		list.append(["개울 z=%d" % int(z), best, Vector2((lo + hi) * 0.5, best.y)])
	var bad := 0
	for e in list:
		var d: float = e[1].distance_to(e[2])
		if not d < 1.0: bad += 1
		print("  %s: 게임 %s, 지도 %s, 어긋남 %.2f m" % [e[0], e[1].snapped(Vector2.ONE * 0.1), e[2].snapped(Vector2.ONE * 0.1), d])
	print("지도 시험: ", "통과" if bad == 0 else "실패 %d" % bad)

# "디버그" 버튼: 처음에는 접혀 있고, 누르면 펴지고, 다시 누르면 접힌다. 접힌 자리의 터치는 카메라가 쓰고, 고른 것은 파일에 남는다
func _debugui() -> void:
	var bad := []
	main.set_debug(false, true)
	await get_tree().process_frame
	await get_tree().process_frame
	var click := func(at: Vector2) -> void:
		for down in [true, false]:
			var e := InputEventMouseButton.new()
			e.button_index = MOUSE_BUTTON_LEFT
			e.position = at
			e.global_position = at
			e.pressed = down
			get_viewport().push_input(e, true)
	main.pause_ui.open()
	await get_tree().process_frame
	await get_tree().process_frame
	var knob: Rect2 = main.btn_debug.get_global_rect()
	main.pause_ui.close()
	var area := Rect2(Vector2.ZERO, get_viewport().get_visible_rect().size)
	for want in [true, false]:
		var before: Vector2 = main.btn_swap.get_global_rect().get_center()
		if want and (main.status_label.is_visible_in_tree() or main.input._blocked(before)): bad.append("접혀 있는데 보이거나 터치를 막음")
		main.pause_ui.open()
		await get_tree().process_frame
		click.call(knob.get_center())
		await get_tree().process_frame
		await get_tree().process_frame
		if main.btn_swap.is_visible_in_tree() != want or main.status_label.is_visible_in_tree() != want: bad.append("누른 뒤 %s가 아님" % ("펴짐" if want else "접힘"))
		var cfg := ConfigFile.new()
		cfg.load(main.SETTINGS_PATH)
		if cfg.get_value("view", "debug", null) != want: bad.append("고른 것이 남지 않음")
		if want:
			if not main.input._blocked(main.btn_swap.get_global_rect().get_center()): bad.append("펴진 버튼이 터치를 막지 않음")
			for b in [main.btn_outfit, main.btn_model, main.btn_quality, main.btn_mood, main.btn_swap, main.btn_smooth, main.btn_season, main.btn_time, main.btn_sound, main.btn_photo, main.btn_bench]:
				var r: Rect2 = b.get_global_rect()
				if r.intersects(knob): bad.append("%s 버튼이 디버그 버튼과 겹침" % b.text)
				if not area.encloses(r): bad.append("%s 버튼이 화면 밖" % b.text)
	print("디버그 버튼 시험: ", "통과" if bad.is_empty() else str(bad), "  화면 ", area.size, " 버튼 ", knob)

# 미니맵의 놀이 시험 (#91, #92): 맵마다 보이고 숨는지, 자리가 버튼이나 조이스틱과 겹치지 않는지, 표시와 지도가 같은 자리를 가리키는지,
# 걸을 때 고르게 흐르는지, 조이스틱을 민 채 눌러 원해의 메뉴가 열리는지, 한 장에 드는 시간을 본다
func _mapui() -> void:
	var bad := []
	var mm: Minimap = main.minimap
	var was := mm.pick.duplicate()
	var dt := 1.0 / 30.0
	main.ui_root.set_anchors_and_offsets_preset(Control.PRESET_TOP_LEFT)
	main.ui_root.size = Vector2(1600, 720) # 화면 없는 시험의 화면은 정사각형이라, 폰의 비율로 맞춘다
	mm.pick = {"show": "auto", "up": "north", "side": "left"}
	main.set_debug(false)
	for i in 20: _step(dt, IDLE)
	if not mm.visible: bad.append("농장에서 보이지 않음")
	mm.pick.show = "off"
	for i in 20: _step(dt, IDLE)
	if mm.visible: bad.append("숨기기인데 보임")
	mm.pick.show = "on"
	for i in 20: _step(dt, IDLE)
	# 자리
	var pad: PlayerInput = main.input
	for side in ["left", "right"]:
		for open in [false, true]:
			mm.pick.side = side
			main.set_debug(open)
			await get_tree().process_frame
			_step(dt, IDLE)
			var r := mm.get_global_rect()
			if not main.ui_root.get_global_rect().encloses(r): bad.append("%s: 화면 밖" % side)
			for b in [main.pause_ui.bar, main.status_label.get_parent()] + pad.blockers.filter(func(x): return x is Button):
				if b.is_visible_in_tree() and b.get_global_rect().intersects(r): bad.append("%s, 디버그 %s: 버튼과 겹침 (%s)" % [side, open, b.get("text")])
	main.set_debug(false)
	mm.pick.side = "left"
	# 표시(at)와 셰이더가 읽는 자리가 같은가. 셰이더의 셈을 거꾸로 풀어 견준다
	for up in ["north", "view"]:
		mm.pick.up = up
		main.cam.yaw = 1.1
		_step(dt, IDLE)
		var want := mm.mid + Vector2(13.0, -21.0)
		var p := mm.at(want) / mm.size * 2.0 - Vector2.ONE
		var c := cos(mm.turn)
		var s := sin(mm.turn)
		var uv: Vector2 = mm.mat.get_shader_parameter("mid") + Vector2(p.x * c + p.y * s, -p.x * s + p.y * c) * mm.mat.get_shader_parameter("span")
		var got := mm._box().position + uv * mm._box().size
		if got.distance_to(want) > 0.05: bad.append("%s: 표시와 지도가 %.2f m 어긋남" % [up, got.distance_to(want)])
		var ahead := mm.at(mm.mid + Vector2(-sin(main.cam.yaw), -cos(main.cam.yaw)) * 20.0) - mm.size * 0.5
		if up == "view" and (absf(ahead.x) > 0.1 or ahead.y > -1.0): bad.append("보는 쪽이 위가 아님")
	mm.pick.up = "north"
	# 걸을 때: 지도가 한 장에 흐르는 거리가 고른가 (1초 뒤부터)
	var st: Dictionary = main.world.terrain.start
	main.hero.place(st.pos[0], st.pos[1], PI * 0.5)
	main.cam.yaw = PI * 0.5 + PI
	main._update_camera(0.0, true)
	var last := Vector2.ZERO
	var jerk := 0.0
	var way := 0.0
	var body := 0.0
	var body_v := Vector2.ZERO
	var old := mm.mid
	var old_b := Vector2(main.hero.position.x, main.hero.position.z)
	for i in 120:
		_step(dt, _stick(0, -1, 0.5))
		var v := (mm.mid - old) * mm.px
		var hb := Vector2(main.hero.position.x, main.hero.position.z)
		var bv := (hb - old_b) * mm.px
		if i > 45:
			jerk = maxf(jerk, (v - last).length())
			body = maxf(body, (bv - body_v).length())
			way += v.length()
		last = v
		body_v = bv
		old = mm.mid
		old_b = hb
	print("  걷기: 흐른 거리 %.1f단위, 한 장 사이의 튐 가장 큰 것 %.3f단위 (몸을 그대로 따라가면 %.3f)" % [way, jerk, body])
	if way < 5.0 or jerk > 0.1: bad.append("걸을 때 고르지 않음")
	var t0 := Time.get_ticks_usec()
	for i in 300: mm.step(dt)
	print("  셈 한 장: %.3f ms" % ((Time.get_ticks_usec() - t0) / 300000.0))
	var spent := [0, 0]
	mm.marks.draw.disconnect(mm._draw_marks)
	var timed := func() -> void:
		var t1 := Time.get_ticks_usec()
		mm._draw_marks()
		spent[0] += Time.get_ticks_usec() - t1
		spent[1] += 1
	mm.marks.draw.connect(timed)
	# 누르면 가운데에 확대 지도가 열린다 (#93). 바깥을 누르면 닫히고, 선착장의 도장은 물어본 뒤에 배를 태운다
	var sh: MapSheet = main.sheet
	var tap := func(p: Vector2) -> void:
		for down in [true, false]:
			var e := InputEventScreenTouch.new()
			e.position = main.ui_root.get_global_transform_with_canvas() * p
			e.pressed = down
			mm._input(e)
	tap.call(mm.position + mm.size * 0.5)
	for i in 20: _step(dt, IDLE)
	if sh._tw: sh._tw.custom_step(1.0)
	if not sh.visible or mm.visible or main.act_ui.visible: bad.append("눌러도 확대 지도가 열리지 않거나 밑의 것이 남음")
	var pr := Rect2(sh.paper.get_transform() * Vector2.ZERO, sh.sheet * sh.paper.scale)
	if not Rect2(Vector2.ZERO, sh.size).encloses(pr) or pr.get_center().distance_to(sh.size * 0.5) > 1.0: bad.append("확대 지도가 가운데에 있지 않음 %s" % pr)
	var least := INF
	for x in sh.spots:
		for y in sh.spots: if not is_same(x, y) and not x.has("follow") and not y.has("follow"): least = minf(least, sh.at(sh._pos(x)).distance_to(sh.at(sh._pos(y))))
	print("  미니맵 지름 %.0f단위 (%.0f mm), 확대 지도 %s, 가장 가까운 두 표시자 사이 %.0f단위 (%.1f mm)" % [mm.size.x, mm.size.x / main.act_ui._mm(), pr.size.round(), least, least * sh.paper.scale.x / main.act_ui._mm()])
	for s in sh.spots: if sh.art.icons.find(s.icon) < 0: bad.append("아이콘 없음 %s" % s.icon)
	_sheet_tap(Vector2(-40, 300))
	if sh.visible or not main.act_ui.visible: bad.append("바깥을 눌러도 닫히지 않음")
	sh.toggle(true)
	if sh._tw: sh._tw.custom_step(1.0)
	for i in 3: _step(dt, IDLE)
	_sheet_tap(sh.seal_at(sh.seals[0]))
	if not sh.ask.visible: bad.append("도장을 눌러도 묻지 않음")
	if sh.picks.map(func(b): return b.text) != ["원해", "대도시"]: bad.append("농장에서 고를 곳 %s" % [sh.picks.map(func(b): return b.text)])
	sh.picks[1].pressed.emit()
	if not sh.ask.visible or not "갈 수 없는" in sh.ask_text.text or sh.picks.size() != 1 or main.walker.on: bad.append("대도시를 골랐을 때 %s" % sh.ask_text.text)
	sh.picks[0].pressed.emit()
	if sh.ask.visible or not sh.visible: bad.append("확인을 누르면 지도로 돌아와야 함")
	_sheet_tap(sh.seal_at(sh.seals[0]))
	_sheet_tap(Vector2(4, 4))
	if sh.ask.visible or not sh.visible or main.walker.on: bad.append("바깥을 눌러도 그만두지 않음")
	# 밭에 있을 때에도 내가 지도 안에 있고, 도장이 창 안의 아래쪽에 남는다
	sh.toggle(false)
	main.hero.place(160.0, -30.0, 0.0)
	for i in 3: _step(dt, IDLE)
	sh.toggle(true)
	if sh._tw: sh._tw.custom_step(1.0)
	for i in 3: _step(dt, IDLE)
	if not Rect2(Vector2.ZERO, sh.view.size).has_point(sh.at(sh.here)): bad.append("밭에서 열면 내가 보이지 않음")
	sh.toggle(false)
	var inn: Vector2 = main.world.from_house(1.0, 1.2) # 집 안에서 골라도 된다
	main.hero.place(inn.x, inn.y, 0.0)
	for i in 3: _step(dt, IDLE)
	sh.toggle(true)
	if sh._tw: sh._tw.custom_step(1.0)
	for i in 3: _step(dt, IDLE)
	_sheet_tap(sh.seal_at(sh.seals[0]))
	sh.picks[0].pressed.emit()
	if sh.visible: bad.append("원해를 골라도 지도가 남음")
	var waited := 0
	while not main.sea.on and waited < 900:
		_step(dt, IDLE)
		waited += 1
		while main.walker._task >= 0 and not WorkerThreadPool.is_task_completed(main.walker._task): await get_tree().process_frame # 시험은 진짜 시간보다 빨리 돈다
	print("  고른 뒤 원해로 넘어가기까지 %.1f초" % (waited * dt))
	if not main.sea.on or waited * dt > 3.0: bad.append("원해로 바로 넘어가지 않음")
	for i in 60: _step(dt, IDLE)
	main.ride.go_home()
	for i in 120: _step(dt, IDLE)
	if main.sea.on: bad.append("집으로 돌아오지 못함")
	# 원해
	mm.pick.show = "auto"
	for i in 20: _step(dt, IDLE)
	_to_sea()
	main.ride.auto.go(Vector2(-190.0, -500.0))
	for i in 60:
		_step(dt, IDLE)
		await get_tree().process_frame
	if not mm.visible or mm.place() != "sea": bad.append("원해에서 보이지 않음")
	if main.sea.menu.button.visible: bad.append("미니맵이 있는데 지도 버튼이 보임")
	var touch := func(i: int, p: Vector2, on: bool) -> void:
		var e := InputEventScreenTouch.new()
		e.index = i
		e.position = main.ui_root.get_global_transform_with_canvas() * p
		e.pressed = on
		main.input._input(e)
		mm._input(e)
	var q := mm.position + mm.size * 0.5
	touch.call(0, pad.rest, true)
	touch.call(1, q, true)
	if pad.look.has(1) or pad.stick == null: bad.append("미니맵을 누른 손가락이 조작으로 샘")
	touch.call(1, q + Vector2(400, 200), false)
	if sh.visible: bad.append("밖으로 끌어도 눌림")
	touch.call(1, q, true)
	touch.call(1, q, false)
	touch.call(0, pad.rest, false)
	if not sh.visible: bad.append("원해에서 눌러도 열리지 않음")
	if sh._tw: sh._tw.custom_step(1.0)
	main.ride.auto.stop()
	for i in 3: _step(dt, IDLE)
	var fl := Vector2(main.sea.flock.sites[0][0], main.sea.flock.sites[0][1])
	if main.sea.flock.found.has(true) or sh.spots.size() != main.sea.flock.sites.size() or sh.spots[0].name != "어장": bad.append("찾기 전의 어장이 지도에 없음 %s" % [sh.spots])
	_sheet_tap(sh.view.position + sh.at(fl) + Vector2(4, 4))
	if not main.ride.auto.on or main.ride.auto.goal.distance_to(fl) > 60.0: bad.append("고기 떼를 눌러도 가지 않음 %s" % main.ride.auto.goal)
	for i in 60: _step(dt, IDLE)
	if sh.visible: bad.append("고른 뒤에 닫히지 않음")
	# 도장: 집, 배 바꾸기, 둘러보기
	for n in [2, 1, 0]:
		main.ride.auto.stop()
		sh.toggle(true)
		if sh._tw: sh._tw.custom_step(1.0)
		for i in 3: _step(dt, IDLE)
		_sheet_tap(sh.seal_at(sh.seals[n]))
		if not sh.ask.visible or main.ride.phase != "go": bad.append("%s: 묻지 않음" % sh.seals[n].icon)
		if n == 0:
			if sh.picks.map(func(b): return b.text) != ["집", "대도시"]: bad.append("원해에서 고를 곳")
			sh.picks[1].pressed.emit()
			if not "갈 수 없는" in sh.ask_text.text or main.ride.phase != "go": bad.append("원해에서 대도시를 골랐을 때")
			sh.picks[0].pressed.emit()
			_sheet_tap(sh.seal_at(sh.seals[0]))
		sh.picks[0].pressed.emit()
		for i in (30 if n == 2 else 150): _step(dt, IDLE)
		if n == 2 and not main.ride.auto.tour: bad.append("둘러보지 않음")
		if n == 1 and not RaidShip.on(): bad.append("배가 바뀌지 않음")
		if n == 0 and main.sea.on: bad.append("집으로 돌아오지 못함")
	_to_sea()
	for i in 30: _step(dt, IDLE)
	mm.pick.show = "off"
	for i in 20: _step(dt, IDLE)
	if mm.visible or not main.sea.menu.button.visible: bad.append("숨기면 지도 버튼이 있어야 함")
	mm.pick = was
	print("  표시 그리기 한 장: %.3f ms (%d장)" % [spent[0] / 1000.0 / maxi(spent[1], 1), spent[1]])
	if spent[1] < 5: bad.append("표시를 그리지 않음")
	print("미니맵 시험: ", "통과" if bad.is_empty() else str(bad))

# 미니맵의 그림: --looks=맵:계절:시각:위쪽:자리,... 마다 한 장. 맵은 farm 또는 sea다. --seq=N이면 걸으며 화면을 돌리는 동안의 지도를 북쪽 고정과 도는 방식으로 N장씩 굽는다
func _mapfilm() -> void:
	var out: String = args.get("out", "user://map")
	DirAccess.make_dir_recursive_absolute(out)
	var mm: Minimap = main.minimap
	var dt := 1.0 / 30.0
	var n := 0
	for look in String(args.get("looks", "farm:summer:late:north:left")).split(","):
		var e := look.split(":")
		mm.pick = {"show": "on", "up": e[3], "side": e[4]}
		main.world.set_season(e[1])
		_set_time(e[2])
		if e[0] == "sea" and not main.sea.on: _to_sea()
		if args.has("auto") and main.sea.on:
			var g := str(args.auto).split_floats(":")
			main.ride.going = false
			main.ride.auto.go(Vector2(g[0], g[1]))
		for i in 45: _step(dt, IDLE)
		for i in 4: await RenderingServer.frame_post_draw
		_save(out.path_join("m%02d.png" % n))
		n += 1
	if args.has("big"): # 확대 지도, 길을 그은 것, 묻는 창. --style=town이면 대도시의 테두리로 본다
		var sh: MapSheet = main.sheet
		if not main.sea.on:
			main.walker.prepare()
			while not main.walker.ready_now():
				_step(dt, IDLE)
				await get_tree().process_frame
		sh.toggle(true)
		if args.has("style"): sh._cut("frame-" + str(args.style))
		if sh._tw: sh._tw.custom_step(1.0)
		if not main.sea.on: main.walker.go({"at": Vector2(59.4, -11.5)})
		for i in 4:
			_step(dt, IDLE)
			await get_tree().create_timer(0.05).timeout
		for i in 2: await RenderingServer.frame_post_draw
		_save(out.path_join("big.png"))
		sh._question(sh.seals[0])
		_step(dt, IDLE)
		for i in 2: await RenderingServer.frame_post_draw
		_save(out.path_join("ask.png"))
		sh.picks[1].pressed.emit()
		for i in 2: await RenderingServer.frame_post_draw
		_save(out.path_join("no.png"))
		sh.toggle(false)
	if args.has("panel"):
		main.settings_ui.panel.visible = true
		for i in 3: await RenderingServer.frame_post_draw
		_save(out.path_join("panel.png"))
		main.settings_ui.panel.visible = false
	for up in ["north", "view"]: # 걸으면서 화면을 천천히 돌린다. 지도의 둘레만 남긴다
		mm.pick.up = up
		_reset_hero()
		main.hero.place(-10.0, -5.0, 0.0)
		main.cam.yaw = PI
		for i in 45: _step(dt, _stick(0, -1, 0.5))
		for k in int(args.get("seq", "0")):
			main.cam.yaw += 0.015
			_step(dt, _stick(0, -1, 0.5))
			await RenderingServer.frame_post_draw
			var img := get_viewport().get_texture().get_image()
			img.get_region(Rect2i(mm.get_global_rect().grow(4.0))).save_png(out.path_join("%s%03d.png" % [up, k]))

# 스스로 걸어가기 (#93): 지도를 눌러 시작하고, 모든 장소와 아무 곳까지 막히지 않고 가는지, 밀면 멈추는지, 지도를 끌고 키울 수 있는지,
# 한 장에 드는 시간이 튀지 않는지 본다. --trips=아무 곳의 수
func _walkto() -> void:
	var bad := []
	var dt := 1.0 / 30.0
	var wk: Walker = main.walker
	var sh: MapSheet = main.sheet
	var h: Hero = main.hero
	var st: Dictionary = main.world.terrain.start
	h.place(st.pos[0], st.pos[1], st.hero_yaw)
	for i in 30: _step(dt, IDLE)
	var t0 := Time.get_ticks_msec()
	sh.toggle(true)
	print("  지도를 여는 데 %d ms" % (Time.get_ticks_msec() - t0))
	while not wk.ready_now():
		_step(dt, IDLE)
		await get_tree().process_frame
	var solid := 0
	for v in wk._g.reach: solid += int(v)
	print("  격자 %d×%d, 갈 수 있는 넓이 %.0f m², 만드는 데 %d ms (다른 일꾼)" % [wk._g.w, wk._g.h, solid * Walker.CELL * Walker.CELL, Time.get_ticks_msec() - t0])
	if sh._tw: sh._tw.custom_step(1.0)
	for i in 3: _step(dt, IDLE)
	# 지도의 손가락: 벌리면 키우고, 끌면 옮기고, 누르면 그곳으로 간다
	var c := sh.sheet * 0.5
	var k0 := sh.k
	_sheet_touch(0, c + Vector2(-50, 0), true)
	_sheet_touch(1, c + Vector2(50, 0), true)
	_sheet_touch(1, c + Vector2(150, 0), true, true)
	_sheet_touch(1, c + Vector2(150, 0), false)
	_sheet_touch(0, c + Vector2(-50, 0), false)
	if absf(sh.k / k0 - 2.0) > 0.05 or wk.on: bad.append("두 손가락으로 키우기 (%.2f배, %s)" % [sh.k / k0, wk.on])
	var held := sh.world_at(c)
	_sheet_touch(0, c, true)
	for n in 6: _sheet_touch(0, c + Vector2(-20.0 * n, 0), true, true)
	_sheet_touch(0, c + Vector2(-100, 0), false)
	if wk.on: bad.append("끌었는데 걸어감")
	if sh.at(held).distance_to(c + Vector2(-80, 0)) > 2.0: bad.append("끈 만큼 옮겨지지 않음 %s" % (sh.at(held) - c).round())
	sh.toggle(false)
	sh.toggle(true)
	if sh._tw: sh._tw.custom_step(1.0)
	for i in 3: _step(dt, IDLE)
	var well := Vector2.ZERO
	for s in sh.spots: if s.name == "수련장": well = s.at
	_sheet_tap(sh.view.position + sh.at(well) + Vector2(6, 5))
	if not wk.on or wk.spot.get("look", Vector2.ZERO) != well: bad.append("수련장을 눌러도 가지 않음 %s" % wk.spot)
	if main.input.stick != null or not main.input.look.is_empty(): bad.append("지도를 누른 손가락이 조작으로 샘")
	var goal_now := [{}]
	var wk_aim := func() -> Vector2: return goal_now[0].follow.pos if goal_now[0].has("follow") else goal_now[0].get("at", Vector2.ZERO)
	# 다 갈 때까지. 걸린 시간, 가장 무거운 한 장(ms), 물이나 밭에 있던 몫을 돌려준다
	var follow := func(secs: float) -> Dictionary:
		var r := {"t": 0.0, "ms": 0.0, "way": 0.0, "wet": 0.0, "crop": 0.0, "jerk": 0.0, "stop": 0.0}
		var was := Vector2(h.position.x, h.position.z)
		var turn := 0.0
		while wk.on and r.t < secs:
			var u := Time.get_ticks_usec()
			wk.drive(0.0, IDLE)
			r.ms = maxf(r.ms, (Time.get_ticks_usec() - u) / 1000.0)
			var y0: float = main.cam.yaw
			_step(dt, IDLE)
			if wk._task >= 0: await get_tree().process_frame
			r.t += dt
			var p := Vector2(h.position.x, h.position.z)
			r.way += p.distance_to(was)
			was = p
			var kind := Walker._kind(main.world, p)
			r.wet += dt * int(kind == "water")
			r.crop += dt * int(kind == "crop")
			var now := wrapf(main.cam.yaw - y0, -PI, PI) / dt
			r.jerk = maxf(r.jerk, absf(now - turn) / dt)
			turn = now
		r["end"] = Vector2(h.position.x, h.position.z)
		r["aim"] = wk_aim.call()
		for i in 30: # 다 온 뒤에도 카메라가 뚝 멈추지 않는가
			var y0: float = main.cam.yaw
			_step(dt, IDLE)
			var now := wrapf(main.cam.yaw - y0, -PI, PI) / dt
			r.jerk = maxf(r.jerk, absf(now - turn) / dt)
			turn = now
		return r
	var res: Dictionary = await follow.call(60.0)
	if sh.visible: bad.append("지도가 닫히지 않음")
	print("  수련장까지: %.0f초, %.0f m, 남은 거리 %.1f m" % [res.t, res.way, Vector2(h.position.x, h.position.z).distance_to(well)])
	# 모든 장소를 차례로
	var worst := {"ms": 0.0, "jerk": 0.0}
	var all := []
	for s in Places.farm(main):
		var to := {"name": s.name}
		if s.has("follow"): to.follow = s.follow
		else:
			to.at = s.get("go", s.at)
			to.look = s.get("look", s.at)
		all.append(to)
	var g := RandomNumberGenerator.new()
	g.seed = int(args.get("seed", "93"))
	for n in int(args.get("trips", "12")): # 아무 곳: 막힌 곳이나 범위 밖이면 가장 가까운 곳까지 간다
		all.append({"name": "", "at": Vector2(g.randf_range(-60.0, 190.0), g.randf_range(-65.0, 40.0))})
	all.append({"name": "집 안", "at": main.world.from_house(1.0, 1.2)})
	all.append({"name": "집 안에서 나오기", "at": Vector2(-13.5, 2.0)})
	for to in all:
		var from := Vector2(h.position.x, h.position.z)
		goal_now[0] = to
		wk.go(to)
		var r: Dictionary = await follow.call(240.0)
		var p: Vector2 = r.end # 다 온 순간의 자리. 사람은 그 뒤에 걸어가 버린다
		var aim: Vector2 = r.aim
		var end := Walker._near(wk._g, aim, 400.0)
		var gap := p.distance_to(aim) - 1.0 if to.has("follow") else p.distance_to(wk._g.o + Vector2(end) * Walker.CELL)
		var ok: bool = not wk.on and gap < 0.9
		if not ok: bad.append("%s %s에 가지 못함 (%.1f m 남음)" % [to.name, aim.round(), gap])
		worst.ms = maxf(worst.ms, r.ms)
		worst.jerk = maxf(worst.jerk, r.jerk)
		print("  %s %s: 곧은 거리 %.0f m, 걸은 길 %.0f m, %.0f초, 물 %.0f초, 밭 %.0f초, 다시 찾음 %d%s" % [to.name, aim.round(), from.distance_to(aim), r.way, r.t, r.wet, r.crop, wk._tries, "" if ok else "  실패"])
		wk.stop()
	print("  가장 무거운 한 장 %.2f ms, 카메라가 도는 빠르기의 가장 큰 바뀜 %.2f rad/s²" % [worst.ms, worst.jerk])
	if worst.ms > 4.0: bad.append("한 장에 몰리는 셈")
	if worst.jerk > 3.0: bad.append("카메라가 갑자기 돌거나 멈춤")
	# 밀면 멈춘다
	wk.go({"at": Vector2(30.0, -10.0)})
	for i in 40:
		_step(dt, IDLE)
		await get_tree().process_frame
	var was_on := wk.on
	for i in 6: _step(dt, _stick(0, -1, 0.6))
	if not was_on or wk.on: bad.append("밀어도 멈추지 않음")
	print("걸어가기 시험: ", "통과" if bad.is_empty() else str(bad))

# 확대 지도의 손가락. 자리는 종이 위의 자리다
func _sheet_touch(i: int, q: Vector2, on: bool, slide := false) -> void:
	var e: InputEvent = InputEventScreenDrag.new() if slide else InputEventScreenTouch.new()
	e.index = i
	e.position = main.sheet.get_global_transform_with_canvas() * (main.sheet.paper.get_transform() * q)
	if not slide: e.pressed = on
	main.input._input(e)
	var e2 := e.duplicate()
	e2.position = main.sheet.paper.get_transform() * q
	main.sheet._gui_input(e2)

func _sheet_tap(q: Vector2) -> void:
	_sheet_touch(0, q, true)
	_sheet_touch(0, q, false)

# 화면의 시안을 얹을 바탕을 굽는다 (#98, game/design/ui_options.cjs). 화면 위의 것은 미니맵만 남긴다.
# title, title-snow, title-night: 메인 화면의 뒤에 둘 선착장의 저녁, 겨울 한낮, 밤, yard: 마당에 가만히 서 있을 때, near: 아내 곁, sea: 원해, snow: 겨울 한낮의 마당(글자가 읽히는지)
func _uifilm() -> void:
	var out: String = args.get("out", "user://ui")
	DirAccess.make_dir_recursive_absolute(out)
	for c in main.ui_root.get_children():
		if c != main.minimap and c is CanvasItem: c.modulate.a = 0.0
	var st: Dictionary = main.world.terrain.start
	var S := Vector3(st.pos[0], 0, st.pos[1])
	for name in String(args.get("only", "title,yard,near,snow,sea")).split(",", false):
		main.camera.h_offset = 0.0
		main.world.set_season("winter" if name.ends_with("snow") else "summer")
		_set_time({"title": "evening", "title-night": "night", "title-snow": "noon", "snow": "noon"}.get(name, "late"))
		match name:
			"title", "title-snow", "title-night":
				main.camera.h_offset = float(args.get("hoff", "1.6"))
				await _pose_view(["", Vector3(6.9, 0, 37.6), -1.3, [1.84, 0.02, 7.0], IDLE, 1.0])
			"yard", "snow": await _pose_view(["", S, st.hero_yaw, [st.cam_yaw, 0.14, 4.2], IDLE, 1.0])
			"near":
				var p: Dictionary = _who(main.world.people)
				var n := 0
				while n < 60 or (n < 3600 and p.state == "walk"):
					_step(1.0 / 30.0, IDLE)
					n += 1
				var q := _beside(p, 0.0, 1.4)
				var d: Vector2 = p.pos - q
				var yaw := atan2(d.x, d.y)
				await _pose_view(["", Vector3(q.x, 0, q.y), yaw, [yaw + PI + 0.4, 0.14, 4.2], IDLE, 1.0])
			"sea":
				_to_sea()
				for i in 90: _step(1.0 / 30.0, IDLE)
		main.hush() # 원해로 나갈 때 뜨는 안내 글을 지운다
		for i in 6: await RenderingServer.frame_post_draw # 하늘빛을 다시 굽는다
		_save(out.path_join(name + ".png"))

# 조작 안내의 시험 (#101): 오갈 때마다 못 본 것이 하나씩 뜨고, 글이 사라진 뒤에 자리를 옮기고, 다 보면 어두운 시간이 원래대로인지, 누르면 넘어가는지 본다
func _tips() -> void:
	var bad := []
	var dt := 1.0 / 30.0
	var t: TipsUI = main.tips
	t.off = false
	t.seen = []
	# 한 번 오가기: 본 안내, 다 어두운 채로 있던 시간, 자리를 옮기는 장에 글이 보였는지
	var trip := func(go: Callable, tap: bool) -> Array:
		var shown := ""
		var black := 0.0
		var ship := RaidShip.on()
		var was_on: bool = main.sea.on
		go.call()
		for i in 400:
			var before := t.alpha
			_step(dt, IDLE)
			if (main.sea.on != was_on or RaidShip.on() != ship) and before > 0.01: bad.append("글이 보이는 동안 자리를 옮김 (%.2f)" % before)
			was_on = main.sea.on
			ship = RaidShip.on()
			if t.alpha > 0.9: shown = str(t.tip.get("id", "없음"))
			if t.alpha > 0.0 and main.input.modulate.a > 0.01: bad.append("로딩 화면에 조이스틱이 보임")
			if main.ride.dark >= 1.0: black += dt
			if tap and t.alpha > 0.9: t.skip()
			if t.place == "" and main.ride.dark <= 0.0: break
		if main.input.modulate.a != 1.0 or main.pause_ui.bar.modulate.a != 1.0: bad.append("놀이의 버튼이 돌아오지 않음")
		return [shown, snappedf(black, 0.1)]
	var out := func() -> void:
		main.hero.place(main.ride.stand.x, main.ride.stand.y, 0.0)
		main.ride.start()
	main.world.birds_awake = 1.0
	var log := []
	for i in 6:
		log.append(trip.call(out, i == 1))
		log.append(trip.call(main.ride.go_home, false))
	print("  오간 차례: ", log)
	var cfg := ConfigFile.new()
	cfg.load(main.SETTINGS_PATH)
	if not "row" in cfg.get_value("tips", "seen", []): bad.append("본 것이 남지 않음")
	var ids := log.map(func(x): return x[0])
	var sea := [ids[0], ids[2], ids[4], ids[6]]
	if sea[0] != "row" or sea[2] != "auto" and sea[2] != "sail": bad.append("원해의 안내의 차례: %s" % [sea])
	for id in ids: if id != "없음" and ids.count(id) != 1: bad.append("같은 안내가 다시 뜸: %s" % id)
	if ids[1] != "talk" or ids[3] != "photo": bad.append("농장의 안내의 차례: %s" % [ids])
	if log[0][1] < TipsUI.TWO - 0.2 or log[2][1] > BoatRide.HOLD + 0.7: bad.append("안내의 시간: %s, 눌러서 넘긴 것 %s" % [log[0], log[2]])
	if ids[10] != "없음" or log[10][1] > BoatRide.HOLD + 0.2: bad.append("다 본 뒤에도 어두운 시간이 김: %s" % [log[10]])
	trip.call(out, false)
	var ship: Array = trip.call(main.ride.swap, false)
	if ship[0] != "crew": bad.append("레이드 배의 안내: %s" % [ship])
	trip.call(main.ride.swap, false)
	main.ride.cancel()
	for i in 4: _step(dt, IDLE)
	if t.place != "" or t.alpha > 0.0: bad.append("그만둔 뒤에 로딩 화면이 남음")
	print("조작 안내 시험: ", "통과" if bad.is_empty() else str(bad))

# 조작 안내를 굽는다: 오갈 때마다의 로딩 화면
func _tipsfilm() -> void:
	var out: String = args.get("out", "user://tips")
	DirAccess.make_dir_recursive_absolute(out)
	var dt := 1.0 / 30.0
	main.set_debug(false)
	var t: TipsUI = main.tips
	t.off = false
	t.seen = []
	RenderingServer.render_loop_enabled = false
	var n := 0
	for go in ["out", "home", "out"]:
		if go == "out":
			main.hero.place(main.ride.stand.x, main.ride.stand.y, 0.0)
			main.ride.start()
		else: main.ride.go_home()
		for i in 45: _step(dt, IDLE)
		RenderingServer.render_loop_enabled = true
		for i in 2: await RenderingServer.frame_post_draw
		_save(out.path_join("tip%d.png" % n))
		RenderingServer.render_loop_enabled = false
		n += 1
		for i in 200: _step(dt, IDLE)
	RenderingServer.render_loop_enabled = true

# 날짜의 시험 (#103): 달력의 셈, 하루에 한 번 해가 동쪽에서 뜨고 서쪽으로 지는지, 그때 날짜가 뜨는지, 저장과 깨진 저장, 다음 날까지 감기와 먼 날로 건너뛰기,
# 해와 계절이 바뀌는지, 길게 눌러야 감기는지, 바다에서는 감지 못하는지 본다
func _calendar() -> void:
	var bad := []
	var dt := 1.0 / 30.0
	var cal: Calendar = main.cal
	var w: World = main.world
	main.paused = true
	SaveFile.path = "user://save-test.cfg"
	DirAccess.remove_absolute(ProjectSettings.globalize_path(SaveFile.path))
	cal.keep = true
	if Calendar.date_text(226) != "8월 14일" or Calendar.date_text(1) != "1월 1일" or Calendar.date_text(365) != "12월 31일" or Calendar.date_text(59) != "2월 28일": bad.append("달력의 셈")
	if Calendar.shift(845, 365, 1) != [846, 1] or Calendar.shift(845, 226, 365) != [846, 226]: bad.append("해를 넘기는 셈")
	cal.begin()
	if w.season != "summer" or w.time_name != "flow" or not cal.hour_text() in ["오후 3시", "오후 4시", "오후 5시"]: bad.append("시작이 8월의 늦은 오후가 아님: %s %s" % [w.season, cal.hour_text()])
	for q in [[0.2, "오전 12시"], [5.9, "오전 5시"], [12.0, "오후 12시"], [23.9, "오후 11시"]]:
		var c0 := w.clock
		w.clock = q[0]
		if cal.hour_text() != q[1]: bad.append("시각의 글: %s" % cal.hour_text())
		w.clock = c0
	# 하루: 열 배 빠르게 흘려 해가 뜨고 지는 방위를 잰다
	w.flow_speed = World.FLOW_HOURS * 10.0
	var rise := []
	var fall := []
	var caps := 0
	var before: Dictionary = cal._sun()
	var cap0: float = main.dates._cap
	for i in 30 * 150:
		main.step(dt)
		main.dates._process(dt)
		var s: Dictionary = cal._sun()
		if before.alt < Daylight.SKYLINE and s.alt >= Daylight.SKYLINE: rise.append(snappedf(s.az, 0.1))
		if before.alt >= Daylight.SKYLINE and s.alt < Daylight.SKYLINE: fall.append(snappedf(s.az, 0.1))
		if main.dates._cap < cap0: caps += 1
		cap0 = main.dates._cap
		before = s
	w.flow_speed = World.FLOW_HOURS
	# 하루(24분)를 제 빠르기로 흘려, 빛을 다시 정한 횟수와 한 번에 바뀌는 밝기를 잰다. 띄엄띄엄 정해도 툭 튀지 않아야 한다
	var n0 := w.redone
	var b0: float = w._bake_n
	var bakes := 0
	var jump := [0.0, 0.0]
	var lum := w.exposure_out * (w.sun.light_energy + 0.4 * w.day_k)
	w.set_clock(0.5)
	for i in 1440 * 5:
		w._pass_wait = 30.0 # 구름이 지나는 동안은 빼고 센다
		w._tick_time(0.2)
		if w._bake_n != b0: bakes += 1
		b0 = w._bake_n
		var l := w.exposure_out * (w.sun.light_energy + 0.4 * w.day_k)
		if i > 5 and absf(l / lum - 1.0) > jump[0]: jump = [absf(l / lum - 1.0), w._alt_now]
		lum = l
	print("  하루에 빛을 다시 정한 횟수 %d, 하늘빛을 구운 횟수 %d, 한 번에 가장 크게 바뀐 밝기 %.1f%% (해의 높이 %.1f도)" % [w.redone - n0, bakes, jump[0] * 100.0, jump[1]])
	if jump[0] > 0.06: bad.append("빛이 한 번에 %.1f%% 튐" % (jump[0] * 100.0))
	cal._put(8.0)
	print("  해가 뜬 방위 %s, 진 방위 %s, 날짜가 뜬 횟수 %d, 날짜 %s" % [rise, fall, caps, Calendar.date_text(cal.day)])
	if rise.size() != 1 or fall.size() != 1 or caps != 1 or cal.day != 227: bad.append("하루가 한 번 지나지 않음")
	elif absf(rise[0] - 90.0) > 12.0 or absf(fall[0] - 262.0) > 12.0: bad.append("해가 동쪽에서 떠 서쪽으로 지지 않음")
	# 저장
	cal.save()
	var c2 := Calendar.new()
	c2.setup(main)
	if c2.day != cal.day or c2.year != 845 or absf(c2.clock - w.clock) > 0.001: bad.append("저장한 것과 다름: %s %s" % [c2.day, c2.clock])
	var f := FileAccess.open(SaveFile.path, FileAccess.WRITE)
	f.store_string("[save\nversion=")
	f.close()
	var c3 := Calendar.new()
	c3.setup(main)
	if c3.day != Calendar.START.day or c3.clock >= 0.0: bad.append("깨진 저장을 읽음")
	# 감기
	var run := func(kind: String) -> Dictionary:
		var r := {"rise": 0, "secs": 0.0, "from": w.clock, "worn": w.season}
		cal.skip(kind)
		var b: Dictionary = cal._sun()
		while not cal.wind.is_empty() and r.secs < 20.0:
			main.step(dt)
			main.dates._process(dt)
			r.secs += dt
			# 계절이 바뀌는 장은 다 어두울 때 지나간다
			if kind == "month" and w.season != r.worn:
				r.worn = w.season
				if not cal.wind.is_empty() and cal.wind.black < 1.0: bad.append("어두워지기 전에 계절이 바뀜")
			var s: Dictionary = cal._sun()
			if b.alt < Daylight.SKYLINE and s.alt >= Daylight.SKYLINE: r.rise += 1
			b = s
			if main.input.vector().m != 0.0: bad.append("감는 동안 조작이 먹음")
		for i in 60:
			main.step(dt)
			main.dates._process(dt)
		r["date"] = "%d %s" % [cal.year, Calendar.date_text(cal.day)]
		r["part"] = cal.hour_text()
		r["season"] = w.season
		return r
	var got := []
	got.append(run.call("day"))
	for i in 6: got.append(run.call("month"))
	for g in got: print("  ", g)
	if got[0].date != "845 8월 16일" or not got[0].part.begins_with("오전"): bad.append("다음 날: %s" % got[0])
	if got[1].date != "845 9월 1일" or got[1].season != "autumn": bad.append("다음 달: %s" % got[1])
	if got[2].date != "845 10월 1일" or got[3].season != "winter" or got[5].date != "846 1월 1일": bad.append("해를 넘기기: %s %s" % [got[2], got[5]])
	if got[0].rise != 1: bad.append("다음 날로 가는 동안 해가 %d번 뜸" % got[0].rise)
	for g in got.slice(1): if g.secs > 3.5: bad.append("건너뛰는 데 %.1f초" % g.secs)
	if main.input.asleep or main.pause_ui.bar.modulate.a != 1.0 or w.wind: bad.append("감은 뒤 놀이로 돌아오지 않음")
	# 길게 눌러야 감긴다
	var p: PauseUI = main.pause_ui
	for shape in [Vector2(1560, 720), Vector2(1600, 1000)]: # 안내 글은 화면의 가운데에 있고 날짜의 목록과 겹치지 않는다
		p.set_anchors_and_offsets_preset(Control.PRESET_TOP_LEFT)
		p.size = shape
		await get_tree().process_frame
		var list := Rect2(p.date.position, Vector2(p.date.size.x, PauseUI.LIST + PauseUI.ROW * 2.0 + 40.0))
		if absf(p.say.get_rect().get_center().x - shape.x * 0.5) > 1.0 or list.intersects(Rect2(shape.x * 0.5 - 150.0, p.say.position.y, 300.0, 40.0)): bad.append("%s에서 안내 글의 자리" % shape)
	p.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	for long in [false, true]:
		p.open()
		for i in 3: await get_tree().process_frame
		p.skips.day.button_down.emit()
		var at: Vector2 = p.skips.day.get_global_rect().get_center()
		for down in [true, false]:
			var e := InputEventScreenTouch.new()
			e.position = at
			e.pressed = down
			if down or not long: get_viewport().push_input(e, true)
			if down:
				for i in (4 if not long else 1): p._tick_date(0.1 if not long else 0.0)
				if long:
					for i in 8: if p.on: p._tick_date(0.1)
		if long == cal.wind.is_empty(): bad.append("%s 눌렀는데 %s" % ["길게" if long else "짧게", "감기지 않음" if long else "감김"])
		if not long and not p.on: bad.append("짧게 눌렀는데 일시정지가 풀림")
		if p.on: p.close()
	while not cal.wind.is_empty(): main.step(dt)
	for i in 60: main.dates._process(dt)
	# 몇 달 뒤: 손가락으로 달을 골라 건너뛴다. 밀기, 옆의 달 누르기, 빈 곳 눌러 돌아가기
	var mp: MonthPick = p.pick
	var finger := func(a: Vector2, b: Vector2, steps: int) -> void:
		for q in [true, false]:
			var e := InputEventScreenTouch.new()
			e.position = a if q else b
			e.pressed = q
			if not q:
				var last := a
				for i in steps:
					var d := InputEventScreenDrag.new()
					d.position = a.lerp(b, float(i + 1) / steps)
					d.relative = d.position - last
					last = d.position
					get_viewport().push_input(d, true)
					await get_tree().create_timer(0.016).timeout
				if steps > 0: await get_tree().create_timer(0.12).timeout # 멈추었다가 뗀다
			get_viewport().push_input(e, true)
			await get_tree().process_frame
	var settle := func() -> void:
		for i in 90: if mp.visible: mp._process(1.0 / 30.0)
	var d0 := cal.day
	var mid := p.size * 0.5
	p.open()
	for i in 3: await get_tree().process_frame
	await finger.call(p.skips.month.get_global_rect().get_center(), p.skips.month.get_global_rect().get_center(), 0)
	if not mp.visible: bad.append("몇 달 뒤를 눌러도 달의 줄이 뜨지 않음")
	await finger.call(mid + Vector2(300, 0), mid + Vector2(300 - DateUI.GAP * 2.0 - MonthPick.SLIP, 0), 20)
	settle.call()
	if mp.picked() != 3: bad.append("두 칸 밀었는데 %d달 뒤" % mp.picked())
	await finger.call(mid + Vector2(-500, 0), mid + Vector2(500, 0), 8)
	settle.call()
	if mp.picked() != 1 or mp.pos != 1.0: bad.append("끝에서 돌아오지 않음: %s" % mp.pos)
	await finger.call(mid + Vector2(DateUI.GAP, 0), mid + Vector2(DateUI.GAP, 0), 0)
	settle.call()
	if mp.picked() != 2: bad.append("옆의 달을 눌렀는데 %d달 뒤" % mp.picked())
	await finger.call(Vector2(60, p.size.y - 40), Vector2(60, p.size.y - 40), 0)
	if mp.visible or not p.on or cal.day != d0: bad.append("빈 곳을 눌러 돌아가지 못함")
	mp.open()
	for i in 2: # 밀기만으로 두 계절 넘게 간다 (한 번에 세 달 반씩)
		await finger.call(mid + Vector2(480, 0), mid + Vector2(480 - DateUI.GAP * 3.5 - MonthPick.SLIP, 0), 16)
		settle.call()
	var far := mp.picked()
	var want: String = Calendar.SEASON_OF[posmod(Calendar.month_day(cal.day).x - 1 + far, 12)]
	print("  두 번 밀어 고른 달 %d달 뒤, %s → %s" % [far, w.season, want])
	if far < 7: bad.append("두 번 밀었는데 %d달 뒤" % far)
	await finger.call(mp.go.get_global_rect().get_center(), mp.go.get_global_rect().get_center(), 0)
	settle.call()
	if p.on or cal.wind.is_empty() or main.dates._row.get("black", 0.0) < 1.0: bad.append("고른 뒤 어두운 화면으로 이어지지 않음")
	while not cal.wind.is_empty(): main.step(dt)
	if w.season != want or Calendar.month_day(cal.day).y != 1: bad.append("두 계절 넘게 건너뛰기: %s %s" % [w.season, Calendar.date_text(cal.day)])
	for i in 60: main.dates._process(dt)
	# 놀이 화면의 날짜와 날씨: 농장과 원해, 해와 궂은 날
	var sk: SkyUI = p.sky
	w.set_season("winter")
	for m in ["sun", "cloud"]:
		w.set_clock(12.0)
		w.apply_mood(m)
		sk.look()
		var md := Calendar.month_day(cal.day)
		if sk.kind != ("sun" if m == "sun" else "snow") or sk.date != "%d.%d" % [md.x, md.y] or sk.hour != 12 or absf(sk.u - 0.5) > 0.01: bad.append("문자판: %s %s %s %s" % [sk.kind, sk.date, sk.hour, sk.u])
	w.apply_mood("sun")
	for q in [["summer", 0.5, true], ["summer", 7.0, false], ["summer", 19.0, false], ["winter", 19.0, true]]:
		w.set_season(q[0])
		w.set_clock(q[1])
		sk.look()
		print("  문자판 %s %.1f시: %s, 지나온 길 %.2f, 해가 지는 때 %.1f시" % [q[0], q[1], sk.kind, sk.u, 12.0 + sk._half])
		if sk.night != q[2] or sk.hour != int(q[1]): bad.append("문자판의 낮밤 %s" % [q])
	w.set_season("summer")
	w.set_clock(12.0)
	_to_sea()
	w.apply_mood("cloud")
	sk.look()
	if sk.kind != "rain": bad.append("원해의 날씨 %s" % sk.kind)
	w.apply_mood("sun")
	if cal.can_skip(): bad.append("바다에서 감을 수 있음")
	main.ride.cancel()
	cal.leave()
	DirAccess.remove_absolute(ProjectSettings.globalize_path(SaveFile.path))
	print("날짜 시험: ", "통과" if bad.is_empty() else str(bad))

# 날짜의 화면을 굽는다: 해가 뜰 때, 일시정지, 한 달을 감는 동안
func _datefilm() -> void:
	var out: String = args.get("out", "user://date")
	DirAccess.make_dir_recursive_absolute(out)
	var dt := 1.0 / 30.0
	var cal: Calendar = main.cal
	main.set_debug(false)
	cal.day = int(args.get("day", "226"))
	cal.begin()
	RenderingServer.render_loop_enabled = false
	var shot := func(n: String) -> void:
		RenderingServer.render_loop_enabled = true
		for i in 4: await RenderingServer.frame_post_draw
		_save(out.path_join(n + ".png"))
		RenderingServer.render_loop_enabled = false
	if args.has("offshore"): # --offshore=1: 원해의 미니맵과 문자판
		_to_sea()
		for i in 60: main.step(dt)
		main.world.apply_mood("cloud")
		for i in 90: main.step(dt)
		main.pause_ui.sky.look()
		await shot.call("sea")
		RenderingServer.render_loop_enabled = true
		return
	# 해가 뜰 때 동쪽을 본다
	_set_cam(-PI * 0.5 + PI + float(args.get("yaw", "0.0")), 0.10, 4.6)
	main.cam.yaw = PI * 1.5
	var s := "summer"
	main.world.set_clock(Daylight.clock_of("morning", s, main.world.late_rot(s)) - 1.0)
	cal._last = main.world.clock
	cal._alt = cal._sun().alt
	main.world.flow_speed *= 6.0
	for i in 2000:
		main.step(dt)
		main.dates._process(dt)
		if main.dates._cap < 90.0: break
	main.world.flow_speed = World.FLOW_HOURS
	for i in 45:
		main.step(dt)
		main.dates._process(dt)
	await shot.call("dawn")
	cal.begin()
	main.dates._cap = 99.0
	_set_cam(main.world.terrain.start.cam_yaw, 0.14, 4.2)
	for i in 10: main.step(dt)
	RenderingServer.render_loop_enabled = true
	for q in [["sky-map", "summer", 16.0, "sun"], ["sky-sun", "summer", 16.0, "sun"], ["sky-snow", "winter", 12.0, "cloud"], ["sky-night", "summer", 23.0, "sun"], ["sky-dusk", "summer", 19.6, "sun"], ["sky-morn", "summer", 7.5, "sun"], ["sky-early", "summer", 2.0, "sun"]]:
		if main.world.season != q[1]: main.world.set_season(q[1])
		main.world.set_clock(q[2])
		main.cal._last = q[2] # 시각을 되돌린 것을 날이 바뀐 것으로 세지 않는다
		main.world.apply_mood(q[3])
		main.minimap.pick.show = "on" if q[0] == "sky-map" else "off"
		for i in 12: main.step(dt)
		main.pause_ui.sky.look()
		for i in 6: await RenderingServer.frame_post_draw
		_save(out.path_join(q[0] + ".png"))
	main.pause_ui.open()
	for i in 14: await RenderingServer.frame_post_draw
	_save(out.path_join("pause.png"))
	var mp: MonthPick = main.pause_ui.pick
	main.pause_ui._nudge = 99.0
	for i in 2: await RenderingServer.frame_post_draw
	_save(out.path_join("nudge.png"))
	mp.open()
	for q in [["pick1", 1.0], ["pick2", 2.5], ["pick3", 8.0]]:
		for i in 12: await RenderingServer.frame_post_draw
		mp.pos = q[1]
		mp.goal = q[1]
		for i in 3: await RenderingServer.frame_post_draw
		_save(out.path_join(q[0] + ".png"))
	main.pause_ui.close()
	if args.has("still"): return # --still=1: 일시정지까지만
	RenderingServer.render_loop_enabled = false
	cal.skip("month")
	for i in 6:
		for k in 15:
			main.step(dt)
			main.dates._process(dt)
		await shot.call("wind%d" % i)
	RenderingServer.render_loop_enabled = true

# 일시정지의 시험 (#102): 농장, 원해, 이야기에서 멈추면 아무것도 나아가지 않는지, 그대로 이어지는지, 뒤로 가기의 차례, 고른 설정이 남는지, 메인 화면으로 돌아갔다가 다시 시작되는지
func _pause() -> void:
	var bad := []
	var dt := 1.0 / 30.0
	var p: PauseUI = main.pause_ui
	var wait := func(n: int) -> void:
		for i in n: await get_tree().process_frame
	var tap := func(at: Vector2) -> void: # 손가락으로 누른다. 폰에는 마우스의 신호가 오지 않는다 (emulate_mouse_from_touch를 껐다). at은 화면에서의 비율
		for down in [true, false]:
			var e := InputEventScreenTouch.new()
			e.position = get_viewport().get_visible_rect().size * at
			e.pressed = down
			get_viewport().push_input(e, true)
	main.set_debug(false)
	main.paused = false
	Engine.max_fps = 0
	for where in ["farm", "sea", "talk"]:
		match where:
			"sea":
				_to_sea()
				main.input.override = {"x": 0.0, "y": -1.0, "m": 0.6, "run": false}
			"talk":
				main.ride.cancel()
				main.input.override = null
				var q: Dictionary = _who(main.world.people)
				var b := _beside(q, 0.0, 1.4)
				main.hero.place(b.x, b.y, atan2(q.pos.x - b.x, q.pos.y - b.y))
				_set_cam(main.hero.yaw + PI + 0.4, 0.14, 4.2)
				for i in 6: _step(dt, IDLE)
				main.interact.run(0)
				for i in 60: _step(dt, IDLE)
				if not main.talk.busy(): bad.append("이야기를 시작하지 못함")
		await wait.call(8)
		p.open()
		var was := [main.hero.global_transform, main.camera.global_transform, main.world.day_k, main.talk.t]
		await wait.call(20)
		if not p.on or not get_tree().paused or not p.menu.is_visible_in_tree(): bad.append("%s: 멈추지 않음" % where)
		if was != [main.hero.global_transform, main.camera.global_transform, main.world.day_k, main.talk.t]: bad.append("%s: 멈춘 동안 나아감" % where)
		if main.input.vector().m != 0.0 and main.input.override == null: bad.append("%s: 멈춘 동안 조작이 먹음" % where)
		var busy := [main.ride.busy(), main.talk.busy()]
		tap.call(Vector2(0.6, 0.4))
		if p.on or get_tree().paused or main.input.asleep or not p.bar.visible: bad.append("%s: 이어지지 않음" % where)
		await wait.call(8)
		if busy != [main.ride.busy(), main.talk.busy()]: bad.append("%s: 하던 일이 끊김" % where)
	main.input.override = null
	# 사진은 메뉴 밖에 있고, 두 버튼이 겹치지 않는다. 엄지로 누를 만큼 크다
	var cr := p.camera.get_global_rect()
	if cr.intersects(p.button.get_global_rect()) or not main.input._blocked(cr.get_center()) or cr.size.x < 78.0: bad.append("사진 버튼의 자리")
	# "메인 화면으로"의 바로 옆과 조이스틱의 자리는 이어지는 자리다
	for at in [Vector2(p.items[1].get_global_rect().end.x + 12.0, p.items[1].get_global_rect().get_center().y), main.input.rest]:
		p.open()
		await wait.call(1)
		tap.call(at / get_viewport().get_visible_rect().size)
		if p.on or main.at_title(): bad.append("%s를 눌러도 이어지지 않음" % at)
	# 뒤로 가기의 차례: 놀이 → 멈춤 → 설정 닫기 → 이어하기, 확대 지도 닫기
	main.talk.cancel()
	p.back()
	if not p.on: bad.append("뒤로 가기로 멈추지 않음")
	p.items[0].pressed.emit()
	await wait.call(2)
	if not main.settings_ui.panel.is_visible_in_tree() or p.say.visible: bad.append("설정이 열리지 않거나 차례표와 겹침")
	if main.settings_ui.panel.get_combined_minimum_size().y > 700.0: bad.append("설정 창이 화면보다 큼: %.0f" % main.settings_ui.panel.get_combined_minimum_size().y)
	tap.call(Vector2(0.97, 0.5))
	if main.settings_ui.panel.visible or not p.on: bad.append("설정의 바깥을 눌러도 설정만 닫히지 않음")
	p.items[0].pressed.emit()
	await wait.call(2)
	var pick: Button = main.settings_ui.picks["조이스틱"]
	pick.pressed.emit()
	var cfg := ConfigFile.new()
	cfg.load(main.SETTINGS_PATH)
	if not main.input.swapped or not cfg.get_value("view", "swapped", false): bad.append("조이스틱의 자리가 남지 않음")
	pick.pressed.emit()
	if main.input.swapped: bad.append("조이스틱의 자리가 되돌아오지 않음")
	p.back()
	if main.settings_ui.panel.visible or not p.on: bad.append("뒤로 가기가 설정만 닫지 않음")
	p.back()
	if p.on: bad.append("뒤로 가기로 이어지지 않음")
	for i in 20: _step(dt, IDLE)
	main.sheet.toggle(true)
	if main.sheet.visible:
		p.back()
		if main.sheet.visible or p.on: bad.append("뒤로 가기가 지도만 닫지 않음")
	else: bad.append("지도가 열리지 않음")
	# 다른 앱으로 넘어가기
	p.notification(NOTIFICATION_APPLICATION_PAUSED)
	if not p.on: bad.append("다른 앱으로 넘어가도 멈추지 않음")
	p.close()
	# 원해에서 메인 화면으로, 다시 시작
	_to_sea()
	await wait.call(4)
	p.open()
	p.items[1].pressed.emit()
	if p.on or get_tree().paused or not main.at_title() or main.sea.on or main.ride.busy(): bad.append("원해에서 메인 화면으로 가지 못함")
	if p.bar.visible or not main.input.asleep: bad.append("메인 화면에 놀이의 버튼이 남음")
	p.notification(NOTIFICATION_APPLICATION_PAUSED)
	if p.on: bad.append("메인 화면에서 멈춤")
	main.paused = true
	for i in 30: main.step(dt)
	main.title.btn_start.pressed.emit()
	for i in 600:
		main.step(dt)
		OS.delay_msec(2)
		if not main.at_title() and main.title.glide < 0.0: break
	if main.at_title() or main.input.asleep or not p.bar.visible: bad.append("다시 시작되지 않음")
	print("일시정지 시험: ", "통과" if bad.is_empty() else str(bad))

# 일시정지의 앞, 멈춘 화면, 설정, 이어서 한 화면을 굽는다
func _pausefilm() -> void:
	var out: String = args.get("out", "user://pause")
	DirAccess.make_dir_recursive_absolute(out)
	main.set_debug(false)
	for i in 30: _step(1.0 / 30.0, IDLE)
	if args.has("sea"):
		_to_sea()
		for i in 60: _step(1.0 / 30.0, IDLE)
	for i in 6: await RenderingServer.frame_post_draw
	_save(out.path_join("before.png"))
	var p: PauseUI = main.pause_ui
	# 사진: 누른 뒤의 장을 차례로 남긴다
	p.snap()
	for i in 12:
		await RenderingServer.frame_post_draw
		_save(out.path_join("snap%02d.png" % i))
	while p._busy: await get_tree().process_frame
	main.hush()
	main.shutter.done("갤러리에 저장했습니다") # 이 환경에는 갤러리가 없어서 글을 직접 띄운다
	for i in 12: await RenderingServer.frame_post_draw
	_save(out.path_join("photo.png"))
	p.open()
	for i in 14: await RenderingServer.frame_post_draw
	_save(out.path_join("pause.png"))
	p.items[0].pressed.emit()
	for i in 3: await RenderingServer.frame_post_draw
	_save(out.path_join("settings.png"))
	p.close()
	for i in 3:
		await RenderingServer.frame_post_draw
		_save(out.path_join("after%d.png" % i))
	for i in 6: await RenderingServer.frame_post_draw
	_save(out.path_join("after.png"))

# 조이스틱의 시험 (#99, #101): 대면 펴지고, 76%를 넘기면 금빛이 되고, 떼면 접히고, 가만히 있으면 다시 그리지 않는지. 쉬는 자리와 크기는 그대로인지
func _ring() -> void:
	var bad := []
	var pad := PlayerInput.new()
	add_child(pad)
	pad.set_anchors_and_offsets_preset(Control.PRESET_TOP_LEFT)
	pad.size = Vector2(1560, 720)
	pad.set_process(false)
	var run := func(n: int) -> void:
		for i in n:
			if pad.is_processing(): pad._process(1.0 / 30.0)
	var touch := func(p: Vector2, on: bool) -> void:
		var e := InputEventScreenTouch.new()
		e.index = 0; e.position = pad.get_global_transform_with_canvas() * p; e.pressed = on
		pad._input(e)
	var drag := func(p: Vector2) -> void:
		var e := InputEventScreenDrag.new()
		e.index = 0; e.position = pad.get_global_transform_with_canvas() * p
		pad._input(e)
	var c := Vector2(300, 480)
	if pad.radius != 95.0: bad.append("고리의 크기 %.1f" % pad.radius)
	if pad.open != 0.0 or pad.is_processing(): bad.append("처음부터 펴져 있음")
	touch.call(c, true)
	run.call(1)
	if pad.open <= 0.0 or pad.open >= 1.0: bad.append("펴지는 사이가 없음 %.2f" % pad.open)
	run.call(10)
	if pad.open != 1.0 or pad.ring_c != c: bad.append("손가락의 자리에서 펴지지 않음")
	if pad.is_processing(): bad.append("다 펴졌는데 계속 그림")
	drag.call(c + Vector2(0, -0.5 * pad.radius)); run.call(10)
	if pad.warm != 0.0 or pad.vector().run: bad.append("걷는데 금빛")
	drag.call(c + Vector2(0, -0.9 * pad.radius)); run.call(10)
	if pad.warm != 1.0 or not pad.vector().run: bad.append("뛰는데 금빛이 아님")
	touch.call(c, false); run.call(10)
	if pad.open != 0.0 or pad.warm != 0.0 or pad.is_processing(): bad.append("떼어도 접히지 않음")
	touch.call(c, true); run.call(10)
	pad.asleep = true; run.call(10)
	if pad.open != 0.0: bad.append("메인 화면에서 접히지 않음")
	pad.queue_free()
	print("조이스틱 시험: ", "통과" if bad.is_empty() else str(bad))

# 메인 화면의 시험 (#100): 장면마다 계절과 시각이 맞는지, 놀이의 화면이 숨고 조작이 막히는지, 버튼이 충분히 크고 겹치지 않는지,
# 무작위로 고를 때 같은 것이 잇달아 나오지 않는지, 시작을 누르면 카메라가 튀지 않고 놀이의 자리로 가는지, 재기가 늘 여름에서 도는지
func _title() -> void:
	var bad := []
	var dt := 1.0 / 30.0
	main.ui_root.set_anchors_and_offsets_preset(Control.PRESET_TOP_LEFT)
	main.ui_root.size = Vector2(1560, 720)
	for i in TitleUI.SCENES.size():
		main.open_title(i)
		var s: Array = TitleUI.SCENES[i]
		for k in 12: main.step(dt)
		if main.world.season != s[0] or main.time_pick != s[1]: bad.append("장면 %d의 계절과 시각이 %s %s" % [i, main.world.season, main.time_pick])
	if not TitleUI.SCENES.any(func(s): return s[0] == "winter" and s[1] == "night" and s[2] == "sun"): bad.append("겨울 밤의 오로라가 없음")
	var seen := {}
	var last := -1
	for i in 80:
		var r: int = main.title._roll()
		if r == last: bad.append("같은 장면이 잇달아 나옴")
		last = r
		seen[r] = true
	if seen.size() != TitleUI.SCENES.size(): bad.append("나오지 않는 장면이 있음: %s" % [seen.keys()])
	var t: TitleUI = main.title
	for shape in [Vector2(1560, 720), Vector2(1600, 1000)]: # 폰과 태블릿
		main.ui_root.size = shape
		await get_tree().process_frame
		await get_tree().process_frame
		var area := Rect2(Vector2.ZERO, shape)
		var l := [t.logo.get_global_rect(), t.btn_set.get_global_rect(), t.btn_start.get_global_rect()]
		var mm: float = main.act_ui._mm()
		for k in 3:
			if not area.encloses(l[k]): bad.append("%s에서 %d번이 화면 밖: %s" % [shape, k, l[k]])
			for j in k: if l[j].intersects(l[k]): bad.append("%s에서 %d번과 %d번이 겹침" % [shape, j, k])
		if l[1].size.y / mm < 9.6 or l[2].size.y / mm < 9.6: bad.append("%s에서 버튼이 작음: %.1f mm, %.1f mm" % [shape, l[1].size.y / mm, l[2].size.y / mm])
	main.ui_root.size = Vector2(1560, 720)
	await get_tree().process_frame
	# 떠 있는 동안: 손가락을 대도 움직이지 않고, 놀이의 화면이 보이지 않는다
	main.open_title(1)
	var at: Vector3 = main.hero.position
	var push := func(e: InputEvent) -> void: get_viewport().push_input(e, true)
	var e := InputEventScreenTouch.new()
	e.position = Vector2(300, 400)
	e.pressed = true
	push.call(e)
	var g := InputEventScreenDrag.new()
	g.position = Vector2(300, 300)
	push.call(g)
	for k in 60: main.step(dt)
	if main.hero.position.distance_to(at) > 0.02: bad.append("메인 화면에서 주인공이 움직임")
	if main.input.stick != null: bad.append("메인 화면에서 조이스틱이 잡힘")
	for c in [main.input, main.act_ui, main.debug_top, main.pause_ui.bar, main.minimap]:
		if c.is_visible_in_tree(): bad.append("메인 화면에서 보임: %s" % c)
	if t.dark.visible: bad.append("어둠이 걷히지 않음")
	t.btn_set.pressed.emit()
	if not main.settings_ui.panel.is_visible_in_tree(): bad.append("설정이 열리지 않음")
	# 프레임: 처음 값은 30이고, 설정과 디버그의 버튼이 같은 값을 보인다
	var ql: Button = main.settings_ui.picks["화질"]
	var cool0: bool = main.auto_cool
	var key0: String = main._scale_key()
	ql.pressed.emit()
	if main.auto_cool == cool0 or main._scale_key() == key0: print("::error::설정의 화질이 먹지 않음")
	ql.pressed.emit()
	if main.auto_cool != cool0 or (cool0 and main.render_scale > 0.9): print("::error::설정의 화질이 돌아오지 않음")
	var fr: Button = main.settings_ui.picks["프레임"]
	var said := []
	for k in 4:
		said.append([main.pace_pick, fr.text.left(2), main.btn_smooth.text.substr(5, 2)])
		if k % 2 == 0: fr.pressed.emit()
		else: main._on_smooth()
	if said != [[30, "30", "30"], [40, "40", "40"], [60, "60", "60"], [30, "30", "30"]]: bad.append("프레임을 고르기: %s" % [said])
	main._set_smooth(30, true)
	main.step(dt)
	if t.ui.visible: bad.append("설정 창과 로고가 겹쳐 보임")
	# 시작: 테두리가 되돌아가지 않고 차는지, 기다리는 시간, 카메라가 한 장에 튀는 거리와 다 간 뒤의 자리
	t.btn_start.pressed.emit()
	var was: Vector3 = main.camera.global_position
	var jump := 0.0
	var ring := 0.0
	var secs := 0.0
	var gone := -1.0
	while secs < TitleUI.WAIT + TitleUI.GLIDE + 1.0 and (t.on or t.glide >= 0.0):
		main.step(dt)
		OS.delay_msec(4) # 다른 일꾼이 셈할 틈을 준다
		secs += dt
		if t.ring < ring: bad.append("테두리가 되돌아감")
		ring = t.ring
		if gone < 0.0 and not t.on: gone = secs
		if t.on and main.input.vector().m != 0.0: bad.append("차는 동안 조작이 먹음")
		jump = maxf(jump, main.camera.global_position.distance_to(was))
		was = main.camera.global_position
	if gone < TitleUI.RING * 0.9 or gone > TitleUI.WAIT + 1.0: bad.append("테두리가 %.1f초 만에 참" % gone)
	if jump > 0.12: bad.append("시작할 때 카메라가 한 장에 %.2f m 튐" % jump)
	if t.ui.visible or main.at_title() or main.camera.h_offset != 0.0: bad.append("시작한 뒤에도 메인 화면이 남음")
	for c in [main.input, main.act_ui, main.pause_ui.bar]:
		if c.modulate.a != 1.0: bad.append("놀이의 버튼이 옅게 남음")
	for k in 900: # 미리 준비하기가 끝까지 가는지
		if t.warmed >= 1.0: break
		main.step(dt)
		OS.delay_msec(10)
	var t0 := Time.get_ticks_usec()
	main.sea._build()
	var left_ms := (Time.get_ticks_usec() - t0) / 1000.0
	var g0 := Time.get_ticks_msec()
	Sea._gather({})
	print("바다의 셈: %d ms" % (Time.get_ticks_msec() - g0))
	if t.warmed < 1.0 or left_ms > 5.0: bad.append("바다가 미리 준비되지 않음: %.2f, 남은 시간 %.0f ms" % [t.warmed, left_ms])
	if main.sea.on or main.sea.visible: bad.append("미리 만든 바다가 보임")
	if absf(main.cam.dist - TitleUI.PLAY_DIST) > 0.01 or absf(main.cam.pitch - TitleUI.PLAY_PITCH) > 0.01: bad.append("시작한 뒤의 카메라: 거리 %.2f, 각 %.2f" % [main.cam.dist, main.cam.pitch])
	if main.settings_ui.panel.visible or not main.pause_ui.bar.visible or not main.input.visible: bad.append("놀이의 화면이 돌아오지 않음")
	# 배 곁에서 시작하지만, 조금 걷기 전에는 할 일의 버튼이 뜨지 않는다. 걷고 나서 배 곁에 서면 뜬다
	if main.interact.pick != null: bad.append("걷기도 전에 버튼이 뜸: %s" % main.interact.title())
	at = main.hero.position
	for k in 60: _step(dt, _stick(1, 0, 0.5))
	if main.hero.position.distance_to(at) < 0.5: bad.append("시작한 뒤 걷지 못함")
	for k in 200:
		if not t.hush(): break
		_step(dt, _stick(sin(k * 0.1), cos(k * 0.1), 0.5))
	main.hero.place(main.ride.stand.x, main.ride.stand.y, 0.0)
	for k in 10: main.step(dt)
	if t.hush() or main.interact.labels()[0] != "원해로 나가기": bad.append("걸은 뒤에도 배의 버튼이 뜨지 않음: %.1f m" % t.walked)
	t.plain()
	if main.world.season != "summer" or main.time_pick != "late": bad.append("재기 앞에 여름으로 돌아가지 않음")
	main.open_title(0)
	main.world.set_season("autumn")
	t.plain()
	if main.world.season != "autumn": bad.append("사용자가 고른 계절을 재기가 바꿈")
	print("메인 화면 시험: ", "통과" if bad.is_empty() else str(bad), "  카메라 %.3f m/장, 테두리 %.1f초" % [jump, gone])

# 메인 화면을 굽는다. --only=0,1: 장면의 번호, --go=0.6,1.4: 시작을 누르고 그만큼 지난 뒤도, --set=1: 설정 창을 연 것도
func _titlefilm() -> void:
	var out: String = args.get("out", "user://title")
	DirAccess.make_dir_recursive_absolute(out)
	main.set_debug(false)
	var dt := 1.0 / 30.0
	for n in str(args.get("only", ",".join(range(TitleUI.SCENES.size()).map(func(i): return str(i))))).split(",", false):
		main.open_title(int(n))
		if args.has("up"): main.cam.pitch = TitleUI.PITCH + float(args.up)
		if args.has("yaw"): main.cam.yaw = float(args.yaw)
		main._update_camera(0.0, true)
		for i in 75: main.step(dt)
		for i in 6: await RenderingServer.frame_post_draw
		_save(out.path_join("t%s.png" % n))
		if args.has("set"):
			main.title.btn_set.pressed.emit()
			main.step(dt)
			for i in 2: await RenderingServer.frame_post_draw
			_save(out.path_join("t%s-set.png" % n))
		if not args.has("go"): continue
		main.title.warmed = 1.0 # 준비를 기다리지 않고 테두리가 차는 모습을 굽는다
		main.title.start()
		var now := 0.0
		for g in str(args.go).split_floats(","):
			while now < g:
				main.step(dt)
				now += dt
			for i in 2: await RenderingServer.frame_post_draw
			_save(out.path_join("t%s-go%.1f.png" % [n, g]))

# 처음 갈 때에만 드는 시간 (#100): 메인 화면에서 시작해 자리마다 두 번씩 가서, 셰이더를 준비한 횟수와 한 장의 가장 긴 시간을 견준다.
# 횟수는 기기와 상관없다. 시간은 이 환경의 CPU로 그린 것이라 처음과 둘째의 차이만 본다. --warm=1이면 미리 준비(preload_ui)를 끝낸 뒤에 잰다
func _compiled() -> Array:
	var l := []
	for k in [RenderingServer.RENDERING_INFO_PIPELINE_COMPILATIONS_SURFACE, RenderingServer.RENDERING_INFO_PIPELINE_COMPILATIONS_DRAW, RenderingServer.RENDERING_INFO_PIPELINE_COMPILATIONS_SPECIALIZATION, RenderingServer.RENDERING_INFO_PIPELINE_COMPILATIONS_MESH, RenderingServer.RENDERING_INFO_PIPELINE_COMPILATIONS_CANVAS]: l.append(RenderingServer.get_rendering_info(k))
	return l

func _firsttime() -> void:
	print("켜기: 여기까지 %.1f초" % (Time.get_ticks_msec() / 1000.0), "  준비한 셰이더 [겉면, 그릴 때, 다듬기, 메시, 화면] ", _compiled())
	var dt := 1.0 / 30.0
	var visit := func(name: String, go: Callable, n := 8) -> Dictionary:
		var c := _compiled()
		var ms := []
		var t0 := Time.get_ticks_usec()
		go.call()
		var call_ms := (Time.get_ticks_usec() - t0) / 1000.0
		for i in n:
			t0 = Time.get_ticks_usec()
			_step(dt, IDLE)
			await RenderingServer.frame_post_draw
			ms.append((Time.get_ticks_usec() - t0) / 1000.0)
		var d := _compiled()
		for i in d.size(): d[i] -= c[i]
		return {"name": name, "call": call_ms, "max": ms.max(), "new": d}
	if args.has("steps"): # 바다를 나눠 만드는 단계마다의 시간
		var t1 := Time.get_ticks_usec()
		main.sea.prepare()
		print("맡기기 %.1f ms" % ((Time.get_ticks_usec() - t1) / 1000.0))
		var wait := Time.get_ticks_msec()
		var k := 0.0
		var i := 0
		while k < 1.0:
			t1 = Time.get_ticks_usec()
			var was := k
			k = main.sea.prep_step()
			if k > was: print("  단계 %d: %.1f ms (%.0f%%)  시작부터 %d ms" % [i, (Time.get_ticks_usec() - t1) / 1000.0, k * 100.0, Time.get_ticks_msec() - wait])
			if k > was: i += 1
			await get_tree().process_frame
		return
	main.open_title(int(args.get("scene", "1")))
	for i in 12:
		main.step(dt)
		await RenderingServer.frame_post_draw
	print("메인 화면까지 ", _compiled())
	if args.has("warm"):
		var w0 := Time.get_ticks_msec()
		while main.title.warmed < 1.0 and Time.get_ticks_msec() - w0 < 120000:
			main.step(dt)
			await RenderingServer.frame_post_draw
		print("미리 준비 %.2f, %d ms" % [main.title.warmed, Time.get_ticks_msec() - w0])
	var views := {}
	for v in _view_list(): views[v[0]] = v
	var pose := func(v: Array) -> void:
		main.hero.place(v[1].x, v[1].z, v[2])
		_set_cam(v[3][0], v[3][1], v[3][2])
	var jobs := [["시작", func(): main.title.start()], ["걸어가기 격자", func(): main.walker.prepare()]]
	for n in ["play", "toward-house", "in-hall", "garden", "field-in", "pasture", "forest", "larder-in", "shore"]: jobs.append([n, pose.bind(views[n])])
	jobs.append(["확대 지도", func(): main.sheet.toggle(true)])
	jobs.append(["지도 닫기", func(): main.sheet.toggle(false)])
	jobs.append(["원해", func(): main.sea.enter()])
	jobs.append(["돌아오기", func(): main.sea.leave()])
	for round in 2:
		for j in jobs:
			if args.has("only") and not j[0] in str(args.only).split(","): continue
			if round == 1 and j[0] in ["시작", "걸어가기 격자"]: continue
			var r: Dictionary = await visit.call(j[0], j[1])
			print("%d번째 %-14s 부르기 %7.1f ms  가장 긴 장 %7.1f ms  새 셰이더 %s" % [round + 1, r.name, r.call, r.max, r.new])

const GLBS := ["longhouse.glb", "wattle.glb", "garden.glb", "sheaves.glb", "bridge.glb", "catch.glb", "birch.glb", "pine.glb", "spruce.glb"]

# 풀을 미리 심어 파일로 적는다. 농장을 견줄 숫자도 함께 적어서 --test=boot가 읽는다 (.github/workflows/hero-walk-android.yml)
func _plant() -> void:
	var out: String = args.get("out", World.PLANTED)
	main.world.planted["sum"] = main.world.made
	main.world.set_season("spring") # 봄꽃도 함께 심어 둔다
	main.world.set_season("summer")
	# 켤 때 미리 읽을 것: 지금 쓰고 있는 그림과 셰이더, 그리고 꺼내 쓰고 놓아주는 모델
	var loads := []
	var walk := func(me: Callable, d: String) -> void:
		for f in ResourceLoader.list_directory(d):
			var q := d.path_join(f)
			if f.ends_with("/"): me.call(me, q.trim_suffix("/"))
			elif ResourceLoader.has_cached(q) or f in GLBS: loads.append(q)
	for d in ["res://assets", "res://shaders"]: walk.call(walk, d)
	main.world.planted["loads"] = loads
	var ok: bool = main.world.save_planted(out)
	print("풀을 미리 심기: ", "통과" if ok else "적지 못함", "  %.1f MB, 미리 읽을 것 %d개, 켜는 시간 %d ms" % [FileAccess.get_file_as_bytes(out).size() / 1e6, loads.size(), Time.get_ticks_msec()])

# 켤 때처럼 쉬어 가며, 미리 심은 풀을 읽어 만든 농장이 한 번에 만든 농장(--test=plant)과 같은지, 로딩하는 동안 화면이 얼마나 자주
# 그려지는지 본다 (#100)
func _boot() -> void:
	var bad := []
	var b: BootUI = main.title.boot
	print("로딩: %d장, 가장 긴 장 %.0f ms, 메인 화면까지 %d ms" % [b.frames, b.worst, Time.get_ticks_msec()])
	if b.frames < 30: bad.append("로딩하는 동안 화면이 %d장만 그려짐" % b.frames)
	if Time.get_ticks_msec() < BootUI.LATE and b.say.visible != (args.get("say", "") == "1"): bad.append("셰이더를 준비한다는 글이 잘못 보임: %s" % b.say.visible)
	if not main.world.planted.has("sum"): bad.append("미리 심은 풀을 읽지 못함 (--test=plant를 먼저 돌린다)")
	else:
		var one: Dictionary = main.world.planted.sum
		var two: Dictionary = main.world.made
		if one != two: bad.append("나눠 만든 농장이 다름: %s, %s" % [one, two])
	if not main.at_title(): bad.append("메인 화면이 뜨지 않음")
	for k in TitleUI.WARM + 2: main.step(1.0 / 30.0)
	print(Spinner.note())
	if b.gone < 0.0: bad.append("로딩 화면이 걷히지 않음")
	print("로딩 화면 시험: ", "통과" if bad.is_empty() else str(bad))

# 메인 화면에서 시작해 선착장에서 집까지 달려가며, 장마다 게임의 셈, 새로 준비하는 셰이더, 그리는 양을 적는다 (#100).
# 사용자가 "게임에 진입했는데 집쪽을 바라보고 달려가는 순간 확 느려져"라고 했다. --rest=초: 메인 화면에 머무는 시간
func _runin() -> void:
	var dt := 1.0 / 30.0
	main.open_title(int(args.get("scene", "1")))
	for i in int(float(args.get("rest", "6")) / dt):
		main.step(dt)
		await RenderingServer.frame_post_draw
	print("메인 화면 ", _compiled(), " 준비 %.2f" % main.title.warmed)
	main.title.warmed = 1.0
	main.title.start()
	var vp := get_viewport().get_viewport_rid()
	var g0 := Time.get_ticks_usec()
	main.walker.prepare()
	print("길의 격자 모으기 %.1f ms" % ((Time.get_ticks_usec() - g0) / 1000.0))
	var t := 0.0
	var was := _compiled()
	var worst := 0.0
	var top := Vector2(main.world.house_pos.x, main.world.house_pos.z)
	for i in int(float(args.get("secs", "14")) / dt):
		t += dt
		if t > 3.0: # 집 쪽으로 돌아서 달린다
			var h := Vector2(main.hero.position.x, main.hero.position.z)
			var to := top - h
			main.cam.yaw = lerp_angle(main.cam.yaw, atan2(-to.x, -to.y), 0.12)
			main.input.override = _stick(0, -1, 1.0)
		var u := Time.get_ticks_usec()
		main.step(dt)
		var ms := (Time.get_ticks_usec() - u) / 1000.0
		worst = maxf(worst, ms)
		await RenderingServer.frame_post_draw
		var c := _compiled()
		if c != was or i % 30 == 0:
			var d := []
			for k in c.size(): d.append(c[k] - was[k])
			print("%5.1f초 (%.0f, %.0f) 셈 %.1f ms, 새 셰이더 %s, 그리기 %d, 삼각형 %d천" % [t, main.hero.position.x, main.hero.position.z, worst, d,
				RenderingServer.viewport_get_render_info(vp, RenderingServer.VIEWPORT_RENDER_INFO_TYPE_VISIBLE, RenderingServer.VIEWPORT_RENDER_INFO_DRAW_CALLS_IN_FRAME),
				RenderingServer.viewport_get_render_info(vp, RenderingServer.VIEWPORT_RENDER_INFO_TYPE_VISIBLE, RenderingServer.VIEWPORT_RENDER_INFO_PRIMITIVES_IN_FRAME) / 1000])
			was = c
			worst = 0.0
	main.input.override = null

# 준비한 셰이더의 파일을 지키는 차례(shader_keep.gd). 엔진의 몫은 흉내 낸다: 쓸 수 있을 때만 쓰고, 읽은 것이 있으면 작은 것으로 덮어쓴다.
# 이 환경은 root라서 읽기 전용에도 쓸 수 있으므로, 흉내 낸 엔진이 스스로 지킨다
func _keep() -> void:
	var bad := []
	var d := "user://keeptest"
	DirAccess.make_dir_recursive_absolute(d)
	var p := d.path_join("pipelines.test.cache")
	if FileAccess.file_exists(p):
		FileAccess.set_unix_permissions(p, ShaderKeep.OPEN)
		DirAccess.remove_absolute(p)
	var put := func(n: int) -> void:
		if FileAccess.file_exists(p) and FileAccess.get_unix_permissions(p) & 128 == 0: return
		var b := PackedByteArray()
		b.resize(n)
		var f := FileAccess.open(p, FileAccess.WRITE)
		f.store_buffer(b)
	var cold := [0.0]
	# 한 번 켰다 닫는다. 걸린 시간을 돌려준다. fit: 저장한 것이 지금의 앱과 드라이버에 맞는가
	var run := func(first: bool, fit := true, killed := false) -> float:
		var had := FileAccess.get_file_as_bytes(p).size() if FileAccess.file_exists(p) else 0
		var warm := had > 9000 and fit
		put.call(1000) # 엔진이 스크립트보다 먼저 쓴다
		var k := ShaderKeep.new()
		k.dir = d
		k.cold = cold[0]
		k.start(first)
		if not killed:
			put.call(1000 if warm else 17000)
			k.took = 5.0 if warm else 38.0
			k.full = true
			if k.mode == ShaderKeep.BUILD: cold[0] = k.took
		k.leave()
		return k.took
	var got := []
	for q in [[true], [false], [false], [false, false], [false], [false], [false]]: got.append(run.callv(q))
	if got != [38.0, 5.0, 5.0, 38.0, 38.0, 5.0, 5.0]: bad.append("처음 설치하고, 드라이버가 바뀐 뒤: %s" % [got])
	# 예전 판이 남긴 풀린 파일: 한 번 새로 만들고 나면 늘 빠르다
	FileAccess.set_unix_permissions(p, ShaderKeep.OPEN)
	put.call(17000)
	got = []
	for i in 4: got.append(run.call(false))
	if got != [5.0, 38.0, 5.0, 5.0]: bad.append("예전 판에서 올라온 뒤: %s" % [got])
	# 만들다가 닫혀도 다음에 온전히 만든다
	FileAccess.set_unix_permissions(p, ShaderKeep.OPEN)
	DirAccess.remove_absolute(p)
	got = [run.call(true, true, true), run.call(false), run.call(false)]
	if got != [0.0, 38.0, 5.0]: bad.append("켜다가 닫은 뒤: %s" % [got])
	# 뒤로 갔다가 돌아와도 이어서 채운다
	FileAccess.set_unix_permissions(p, ShaderKeep.OPEN)
	DirAccess.remove_absolute(p)
	put.call(1000)
	var k := ShaderKeep.new()
	k.dir = d
	k.start(true)
	k.took = 38.0
	k.full = true
	k.leave()
	if not k.locked(): bad.append("뒤로 갈 때 잠그지 않음")
	k.back()
	put.call(17000)
	k.leave()
	if k.size() != 17000 or not k.locked(): bad.append("돌아온 뒤에 이어서 채우지 못함: %d" % k.size())
	print("셰이더 지키기 시험: ", "통과" if bad.is_empty() else str(bad))
