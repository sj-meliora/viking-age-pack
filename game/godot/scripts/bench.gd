class_name Bench
extends Node
# 폰에서 한 번 눌러 그리는 빠르기를 재는 길 (#26). 정해 둔 여덟 자리(처음 화면, 물가, 달리기, 숲 비탈, 원해, 섬 근처, 눈보라, 집 안)를
# 6초씩 돌며 프레임마다 걸린 시간을 모은다. 자리를 옮긴 직후 0.5초는 풀과 그림자를 새로 만드느라 튀므로 세지 않는다.
# 끝나면 평균 fps, 느린 1%의 fps, 자동 화질이 머문 해상도의 비율, GPU 시간을 돌려준다. (길과 셈은 Claude가 정한 결정)
# Godot이 넘겨주는 delta는 고르게 다듬어진 값이라, 화면에 나가는 간격이 33/25/42 ms로 흔들려도 30 fps로 고르게 보인다.
# 그래서 실제 시계(Time.get_ticks_usec)로 잰 간격도 모아, 목표(33.3 ms)에서 4.2 ms(120 Hz 화면의 반 칸) 넘게
# 벗어난 프레임의 몫을 "고르지 않은 프레임"으로 센다. 움직이는 물결이 덜컥거리며 떨려 보이는지 가늠하는 값이다.

# 자리를 다 돈 뒤에는 처음 화면에 멈춰서, 무리를 하나씩 숨기며 GPU 시간이 얼마나 줄어드는지 잰다. 무엇이 무거운지는
# 폰에서만 알 수 있어서다. 이 환경에서는 CPU로 그리므로 GPU 시간이 뜻이 없다. 부하가 줄면 GPU가 빠르기를 스스로
# 낮춰 시간이 줄지 않은 것처럼 보이므로, 재는 동안에는 30 fps 제한을 풀어 GPU를 끝까지 쓰게 한다. (Claude가 정한 결정)

signal finished(result: Dictionary)

var PROBE_SKIP := 14 # 숨긴 뒤 세지 않는 프레임
var PROBE_N := 26 # 재는 프레임

const IDLE := {"x": 0.0, "y": 0.0, "m": 0.0, "run": false}
const RUN := {"x": 0.0, "y": -1.0, "m": 1.0, "run": true}
const WALK := {"x": 0.0, "y": -1.0, "m": 0.5, "run": false}
# 뱃머리를 눈이 날아오는 쪽으로 두고 파도를 맞받는다
const STORM := {"ship": true, "season": "winter", "at": Vector2(560, -260), "head": -106.0}
const SKIP := 0.5 # 자리를 옮긴 뒤 세지 않는 시간(초)

var main
var seg_time := 6.0
var running := false
var segs: Array = []
var seg := -1
var t := 0.0
var dts: Array[float] = []
var seg_dts: Array = []
var seg_gpu: Array = []
var seg_raw: Array = [] # 자리마다의 실제 간격(ms)
var seg_scale: Array = [] # 자리마다의 해상도 배율: 저장된 배율에서 시작해 도는 동안 바뀌므로, 이것이 다르면 fps를 바로 견줄 수 없다 (#91)
var seg_goal: Array = [] # 자리마다의 목표 장수: 원해는 집보다 높다 (main.gd의 PACE_SEA)
var scales: Array[float] = []
var gpus: Array[float] = []
var raws: Array[float] = [] # 실제 시계로 잰 프레임 사이의 간격(ms)
var last_us := 0
var breaks := 0 # 재는 도중에 앱이 뒤로 가는 등으로 1초 넘게 멈춘 횟수
var prev_gap := 0.0
var wait := 0.0 # 멈췄다가 돌아온 뒤 세지 않고 남은 시간(초)
var saved := {}
var probing := false
var probes: Array = [] # {name, off: 끄기, on: 되돌리기}
var probe := -1
var probe_f := 0
var probe_ms: Array[float] = []
var probe_out: Array = []
var cpu_ms: Array[float] = [] # 그리기를 준비하는 CPU 시간
var step_ms: Array[float] = [] # 게임의 계산에 쓰는 CPU 시간
# 장수 시험: 가벼운 원해에서 40장과 60장을 차례로 청해 보고, 실제로 몇 장이 나가고 화면이 몇 Hz가 되는지 적는다. 화면이 30 Hz에 묶이는 까닭을
# 폰에서만 알 수 있어서다 (#26, Claude가 정한 결정)
const TRY := [40, 60]
const TRY_WAIT := 1.2 # 청한 뒤 화면이 바뀌기를 기다리는 시간(초)
const TRY_T := 1.5    # 재는 시간(초)
var trial := -1
var trial_t := 0.0
var trial_ms: Array[float] = []
var trial_out: Array = []

func start() -> void:
	main.use.cancel()
	main.ride.cancel()
	var w = main.world
	var st: Dictionary = w.terrain.start
	var hall: Vector2 = w.from_house(-2.4, 0.6) # 긴 방에서 화덕 쪽을 본다 (시험의 in-hall 장면과 같은 자리)
	var hy: float = w.house_yaw
	segs = [
		{"name": "처음 화면", "pos": Vector2(st.pos[0], st.pos[1]), "yaw": st.hero_yaw, "cam": [st.cam_yaw, 0.14, 4.2], "stick": IDLE, "spin": 0.10},
		{"name": "물가", "pos": Vector2(0, 17.6), "yaw": 0.0, "cam": [PI, 0.14, 4.2], "stick": RUN, "spin": 0.0},
		# 물가를 따라 6초 동안 줄곧 달린다: 물가 자리는 곧 물에 막혀 멈춰서, 달리는 동안의 끊김을 잴 수 없었다 (사용자, 2026-12-27)
		{"name": "달리기", "pos": Vector2(-20, 17), "yaw": PI / 2.0, "cam": [PI * 1.5, 0.14, 4.2], "stick": RUN, "spin": 0.0},
		{"name": "숲 비탈", "pos": Vector2(6, -26), "yaw": PI, "cam": [0.0, 0.2, 5.0], "stick": WALK, "spin": 0.0},
		# 원해: 솟는 물이 화면의 절반이고, 집의 것은 모두 숨는다. 노를 저으며 산 쪽으로 간다 (#75)
		{"name": "원해", "sea": {}, "pos": Vector2(st.pos[0], st.pos[1]), "yaw": st.hero_yaw, "cam": [0.0, 0.20, 5.4], "stick": WALK, "spin": 0.05},
		# 바닥이 비치는 얕은 물 (#78)과, 가장 무거울 겨울의 눈보라 속 레이드 배 (#64). 끝나면 계절과 날씨를 되돌린다 (Claude가 정한 결정)
		{"name": "섬 근처", "sea": {"at": Vector2(-640, -500), "head": -90.0, "look": -50.0}, "pos": Vector2(st.pos[0], st.pos[1]), "yaw": st.hero_yaw, "cam": [0.0, 0.20, 5.4], "stick": IDLE, "spin": 0.05},
		{"name": "눈보라", "sea": STORM, "pos": Vector2(st.pos[0], st.pos[1]), "yaw": st.hero_yaw, "cam": [0.0, 0.20, 17.0], "stick": WALK, "spin": 0.0},
		{"name": "집 안", "pos": hall, "yaw": PI / 2.0 + hy, "cam": [-PI / 2.0 + 0.25 + hy, 0.18, 4.2], "stick": IDLE, "spin": 0.08},
	]
	saved = {"pos": main.hero.position, "yaw": main.hero.yaw, "cam": main.cam.duplicate()}
	dts.clear()
	scales.clear()
	gpus.clear()
	cpu_ms.clear()
	step_ms.clear()
	raws.clear()
	last_us = 0
	breaks = 0
	prev_gap = 0.0
	wait = 0.0
	seg_dts = []
	seg_gpu = []
	seg_raw = []
	seg_goal = []
	seg_scale = []
	for s in segs:
		seg_raw.append([])
		seg_goal.append(30)
		seg_scale.append([])
		seg_dts.append([])
		seg_gpu.append([])
	seg = -1
	running = true
	_next()

func _next() -> void:
	seg += 1
	t = 0.0
	if seg >= segs.size():
		_probe_start()
		return
	var s: Dictionary = segs[seg]
	_calm()
	main.ride.cancel()
	main.hero.place(s.pos.x, s.pos.y, s.yaw)
	main.cam.yaw = s.cam[0]
	if s.has("sea"): _to_sea(s.sea)
	main.cam.pitch = s.cam[1]
	main.cam.dist = s.cam[2]
	last_us = 0 # 자리를 옮기느라 든 시간은 그리는 간격이 아니다
	main._update_camera(0.0, true)
	main.input.override = s.stick

# 배, 계절, 자리(x, z), 뱃머리의 각(도, 180이 북쪽), 배에서 본 카메라의 각(도)
var _was := [] # 눈보라를 만들기 전의 계절과 날씨
func _to_sea(o := {}) -> void:
	if o.has("ship"): RaidShip.fit(main)
	main.sea.enter()
	if o.has("season"):
		_was = [main.world.season, main.world.mood]
		main.world.set_season(o.season)
		main.world.apply_mood("cloud")
		main.sea.wx.settle()
	if o.has("at"): main.ride.sail(o.at, deg_to_rad(o.head))
	main.cam.yaw = main.ride.yaw + PI + deg_to_rad(o.get("look", 0.0))
	main.cam.pitch = 0.20
	main.cam.dist = 17.0 if o.has("ship") else 5.4
	main._update_camera(0.0, true)
	main.input.override = IDLE

func _calm() -> void:
	if _was.is_empty(): return
	main.world.set_season(_was[0])
	main.world.apply_mood(_was[1])
	main.sea.wx.settle()
	_was = []

func _process(delta: float) -> void:
	if not running: return
	if trial >= 0:
		_trial_step(delta)
		return
	if probing:
		_probe_step()
		return
	var s: Dictionary = segs[seg]
	t += delta
	main.cam.yaw += s.spin * delta
	var now := Time.get_ticks_usec()
	var gap := (now - last_us) / 1000.0 if last_us > 0 else 0.0
	last_us = now
	# 앱이 뒤로 갔다 오면 한 장이 몇십 초로 재어지고(0.1.121의 54초), 돌아온 직후의 몇 장도 느리다. 그린 빠르기가 아니므로 세지 않는다
	# 앞의 한 장이 빨랐을 때만 멈춤으로 본다: 한 장에 1초가 넘게 걸리는 이 환경의 시험에서 끝나지 않는 것을 막는다
	var paused := gap > 1000.0 and prev_gap > 0.0 and prev_gap < 200.0
	prev_gap = gap
	if paused:
		breaks += 1
		wait = 1.0
	if wait > 0.0:
		wait -= delta
		t -= delta # 못 센 만큼 그 자리에서 더 잰다
		return
	if t > SKIP and gap > 0.0:
		raws.append(gap)
		seg_raw[seg].append(gap)
		seg_goal[seg] = Engine.max_fps
	if t > SKIP:
		dts.append(delta)
		seg_dts[seg].append(delta)
		scales.append(main.render_scale)
		seg_scale[seg].append(main.render_scale)
		if main.gpu_ms > 0.0:
			gpus.append(main.gpu_ms)
			if t > 2.0: seg_gpu[seg].append(main.gpu_ms) # 1초마다 고치는 값이라, 앞자리의 값이 남은 첫 2초는 뺀다
		cpu_ms.append(RenderingServer.viewport_get_measured_render_time_cpu(main.get_viewport().get_viewport_rid()) + RenderingServer.get_frame_setup_time_cpu())
		step_ms.append(main.step_ms) # TIME_PROCESS는 1초마다 가장 느린 프레임의 값이고 기다린 시간도 섞여서, 0.1.95에서 43.7 ms로 나왔다
	if t >= seg_time: _next()

func progress() -> String:
	if probing: return "재는 중: 무엇이 무거운지 (%d/%d)" % [probe + 1, probes.size()]
	return "재는 중: %s (%d/%d) %.0f초 남음" % [segs[seg].name, seg + 1, segs.size(), seg_time * (segs.size() - seg) - t]

# 무리를 숨겼다가 되돌리는 한 쌍. 이미 숨어 있던 것은 건드리지 않는다
func _hide(name: String, groups: Array) -> Dictionary:
	var nodes := []
	for g in groups:
		if g is String: nodes += main.world.perf_groups.get(g, [])
		else: nodes += g
	var was := []
	var off := func():
		for n in nodes:
			if is_instance_valid(n) and n.visible:
				was.append(n)
				n.visible = false
	var on := func():
		for n in was: n.visible = true
		was.clear()
	return {"name": name, "off": off, "on": on}

func _torches(mask: int) -> void:
	for l in main.world.dusk.torches: l.light_cull_mask = mask

func _probe_start() -> void:
	seg = 0
	var s: Dictionary = segs[0]
	main.hero.place(s.pos.x, s.pos.y, s.yaw)
	main.cam.yaw = s.cam[0]
	main.cam.pitch = s.cam[1]
	main.cam.dist = s.cam[2]
	main._update_camera(0.0, true)
	main.input.override = IDLE
	saved["fps"] = Engine.max_fps
	saved["pace"] = main.pace_fps
	main.pace_fps = 0
	Engine.max_fps = 0
	var w = main.world
	var env: Environment = w.env
	var nop := func(): pass
	probes = [
		{"name": "전체", "off": nop, "on": nop},
		{"name": "비친 그림", "off": func(): w.refl_wanted = false, "on": func(): w.refl_wanted = true},
		_hide("물", ["water"]),
		_hide("풀", [w.grass_chunks, "undergrowth", "talltufts", "flowers", "roofgrass"]),
		_hide("땅", ["terrain"]),
		_hide("숲과 나무", ["forest", "trees", "shrubs"]),
		_hide("농장", ["house", "yard", "fence", "crops", "garden", "beach", "training", "animals", "bridge", "rocks", "outcrops", "furniture", "interior"]),
		_hide("사람", [[main.hero], "people"]),
		{"name": "해 그림자", "off": func(): w.sun.shadow_enabled = false, "on": func(): w.sun.shadow_enabled = true},
		# 하늘빛 굽기는 다른 것과 반대로, 땅을 비추는 큐브맵을 프레임마다 다시 굽게 해서 늘어나는 시간을 잰다. 결과에는 빼기 부호로 나온다 (#26)
		{"name": "하늘빛 굽기", "off": nop, "on": nop, "step": func(i): w.sky_mat.set_shader_parameter("bake", 2000.0 + i)},
		{"name": "빛 번짐", "off": func(): env.glow_enabled = false, "on": func(): env.glow_enabled = Settings.preset().glow},
		{"name": "횃불", "off": _torches.bind(0), "on": _torches.bind(1)},
		# 비스듬히 본 텍스처를 4번까지 읽는 필터를 2번까지로 줄였을 때의 차이: 먼 길과 풀밭이 조금 흐려져서, 폰에서 많이 들 때에만 줄인다 (#26)
		{"name": "비껴 본 필터 2배로", "off": func(): get_viewport().anisotropic_filtering_level = Viewport.ANISOTROPY_2X, "on": func(): get_viewport().anisotropic_filtering_level = Viewport.ANISOTROPY_4X},
		# 가장자리를 부드럽게 하는 방식을 FXAA에서 SMAA로 바꿨을 때의 차이: 빼기 부호로 나온 만큼 더 든다. SMAA는 풀잎과 판자, 얼굴의 결이
		# 뭉개지지 않지만 폰에서 드는 시간을 몰라서, 재고 나서 바꿀지 정한다 (#26, #31, Claude가 정한 결정)
		{"name": "SMAA로 바꾸면", "off": func(): get_viewport().screen_space_aa = Viewport.SCREEN_SPACE_AA_SMAA, "on": func(): get_viewport().screen_space_aa = Viewport.SCREEN_SPACE_AA_FXAA},
		{"name": "해상도 절반", "off": func(): main._set_scale(main.render_scale * 0.5), "on": func(): main._set_scale(main.render_scale)},
		{"name": "전체", "off": nop, "on": nop},
		# 원해에서 한 번 더 (#75): 집의 것이 없을 때 물과 뭍이 얼마나 드는지 잰다
		{"name": "원해 전체", "off": _to_sea, "on": nop},
		_hide("원해의 물", [main.sea.parts]),
		_hide("원해의 뭍", [main.sea.lands]),
		_hide("배와 사람", [[main.hero, main.world.yard.boats[0][0]]]),
		{"name": "미니맵", "off": func(): main.minimap.hold = true, "on": func(): main.minimap.hold = false}, # 설정에서 끈 채로 재면 0에 가깝게 나온다 (#91)
		{"name": "원해 전체", "off": nop, "on": func(): main.ride.cancel()},
		{"name": "눈보라 전체", "off": _to_sea.bind(STORM), "on": nop},
		{"name": "눈발", "off": func(): main.sea.wx.visible = false, "on": func(): main.sea.wx.visible = true},
		_hide("눈보라의 물", [main.sea.parts]),
		{"name": "노 젓는 사람들", "off": func(): main.ride.crew.visible = false, "on": func(): main.ride.crew.visible = true},
		{"name": "눈보라 전체", "off": nop, "on": func():
			_calm()
			main.ride.cancel()},
	]
	probes = _with_base(probes, "전체")
	# 농장의 미니맵: 몫이 흔들림보다 작아서, 보이는 장과 숨긴 장을 네 번 번갈아 재고 평균을 낸다. 농장에서 끄고 재면 0에 가깝게 나온다 (#91)
	var pairs := []
	for i in 4:
		pairs.append({"name": "미니맵", "off": func(): main.minimap.hold = true, "on": func(): main.minimap.hold = false})
		pairs.append({"name": "전체", "off": nop, "on": nop})
	for i in pairs.size(): probes.insert(1 + i, pairs[i])
	probe_out = []
	probe = 0
	probe_f = 0
	probe_ms.clear()
	probing = true
	probes[0].off.call()

# 아무것도 숨기지 않은 "전체"를 셋마다 한 번씩 끼운다. S24+의 0.1.144 결과에서 재는 동안 전체가 18.0 ms에서 24.0 ms로 늘었다(부하가 줄면
# GPU가 스스로 느려지는 탓으로 본다). 처음과 끝의 평균에서 빼면 앞에서 잰 것은 부풀고 뒤에서 잰 것은 줄어서, 바로 앞뒤의 전체에서 뺀다 (#26)
static func _with_base(a: Array, base: String) -> Array:
	var nop := func(): pass
	var out := []
	var n := 0
	for p in a:
		if p.name == base: n = 0
		elif String(p.name).begins_with("원해") or n < 0: n = -1
		elif n == 3:
			out.append({"name": base, "off": nop, "on": nop})
			n = 0
		out.append(p)
		if p.name != base and n >= 0: n += 1
	return out

# 숨겨서 줄어든 시간: 바로 앞과 뒤에서 잰 전체를 그 사이의 차례에 맞춰 이은 값에서 뺀다. [[줄어든 ms, 이름], …]
static func savings(a: Array, base: String) -> Array:
	var at := []
	for i in a.size():
		if a[i][0] == base: at.append(i)
	var out := []
	for i in a.size():
		if a[i][0] == base or at.is_empty(): continue
		var lo: int = at[0]
		var hi: int = at[-1]
		for k in at:
			if k < i: lo = k
		for k in range(at.size() - 1, -1, -1):
			if at[k] > i: hi = at[k]
		var w := float(i - lo) / (hi - lo) if hi != lo else 0.0
		out.append([lerpf(float(a[lo][1]), float(a[hi][1]), w) - float(a[i][1]), a[i][0]])
	var one := {} # 여러 번 잰 것은 평균을 낸다
	for x in out: one.get_or_add(x[1], []).append(x[0])
	return one.keys().map(func(k): return [one[k].reduce(func(p, q): return p + q) / one[k].size(), k])

static func _base_range(a: Array, base: String) -> Array:
	var v := []
	for x in a:
		if x[0] == base: v.append(float(x[1]))
	return [v.min(), v.max()]

func _probe_step() -> void:
	probe_f += 1
	if probes[probe].has("step"): probes[probe].step.call(probe_f)
	if probe_f > PROBE_SKIP: probe_ms.append(main.gpu_now())
	if probe_f < PROBE_SKIP + PROBE_N: return
	probe_ms.sort()
	probe_out.append([probes[probe].name, probe_ms[probe_ms.size() / 2]]) # 가운데 값
	probes[probe].on.call()
	probe += 1
	probe_f = 0
	probe_ms.clear()
	if probe < probes.size():
		probes[probe].off.call()
		return
	_to_sea()
	trial = 0
	trial_out = []
	_trial_begin()

func _trial_begin() -> void:
	trial_t = 0.0
	trial_ms.clear()
	last_us = 0
	Engine.max_fps = TRY[trial]
	trial_out.append({"want": TRY[trial], "asked": false})

func _trial_step(delta: float) -> void:
	trial_t += delta
	var o: Dictionary = trial_out[-1]
	if not o.asked and trial_t > 0.3: # Swappy가 먼저 청하게 두고, 그 값을 적은 뒤에 120 Hz를 청한다
		Pace.screen()
		o["before"] = [Pace.told, Pace.mode_hz]
		o["asked"] = true
		o["ok"] = Pace.ask(Pace.WANT)
	var now := Time.get_ticks_usec()
	if trial_t > TRY_WAIT and last_us > 0: trial_ms.append((now - last_us) / 1000.0)
	last_us = now
	if trial_t < TRY_WAIT + TRY_T or trial_ms.is_empty(): return
	Pace.screen()
	o["after"] = [Pace.told, Pace.mode_hz]
	var sum := 0.0
	for d in trial_ms: sum += d
	o["fps"] = 1000.0 * trial_ms.size() / sum
	o["uneven"] = _uneven(trial_ms)
	trial += 1
	if trial < TRY.size():
		_trial_begin()
		return
	trial = -1
	main.ride.cancel()
	probing = false
	main.pace_fps = saved.pace
	Engine.max_fps = saved.fps
	_finish()

func _finish() -> void:
	running = false
	main.input.override = null
	main.hero.place(saved.pos.x, saved.pos.z, saved.yaw)
	main.cam = saved.cam
	main._update_camera(0.0, true)
	var r := {}
	r["fps"] = _fps(dts)
	var sorted := dts.duplicate()
	sorted.sort()
	r["low1"] = 1.0 / sorted[int(floor(0.99 * (sorted.size() - 1)))] if sorted.size() > 0 else 0.0
	r["segments"] = []
	for i in segs.size():
		r["segments"].append({"name": segs[i].name, "fps": _fps(seg_dts[i]), "gpu": _mean(seg_gpu[i]), "low1": _low(seg_dts[i]), "uneven": _uneven(seg_raw[i], seg_goal[i]), "goal": seg_goal[i], "scale": _mean(seg_scale[i])})
	r["scale"] = _mean(scales)
	r["scale_min"] = scales.min() if scales.size() > 0 else 0.0
	r["gpu_ms"] = _mean(gpus)
	r["cpu_ms"] = _mean(cpu_ms)
	r["step_ms"] = _mean(step_ms)
	var ss := step_ms.duplicate()
	ss.sort()
	r["step_p99"] = ss[int(floor(0.99 * (ss.size() - 1)))] if ss.size() > 0 else 0.0
	r["probe"] = probe_out.duplicate(true)
	r["frames"] = dts.size()
	var odd := 0.0 # 자리마다 목표가 달라서, 자리마다 센 것을 합친다
	for i in segs.size(): odd += _uneven(seg_raw[i], seg_goal[i]) * seg_raw[i].size()
	r["uneven"] = odd / raws.size() if raws.size() > 0 else 0.0
	r["goal"] = Engine.max_fps
	r["goal_sea"] = seg_goal.max() if not seg_goal.is_empty() else 0 # 원해는 집보다 목표가 높다
	r["cap"] = main.pace_cap
	r["hz"] = main.screen_hz
	r["told"] = Pace.told
	r["pick"] = main.pace_pick
	r["why"] = main.pace_why
	r["ask"] = main.pace_ask.duplicate()
	r["trial"] = trial_out.duplicate(true)
	r["rates"] = Pace.rates()
	var rs := raws.duplicate()
	rs.sort()
	r["raw_low1"] = 1000.0 / rs[int(floor(0.99 * (rs.size() - 1)))] if rs.size() > 0 else 0.0
	r["breaks"] = breaks
	r["raw_max"] = rs.back() if rs.size() > 0 else 0.0
	r["swappy"] = int(ProjectSettings.get_setting("display/window/frame_pacing/android/swappy_mode", -1))
	r["seconds"] = seg_time * segs.size()
	r["quality"] = Settings.LABEL[Settings.level]
	# 계절과 시각, 날씨가 다르면 무게도 달라진다. 0.1.95와 0.1.100은 조건을 적지 않아서 바로 견줄 수 없었다 (#26)
	r["when"] = "%s, %s, %s" % [main.world.SEASON_NAMES[main.world.season], Daylight.NAMES[main.world.time_name], "해" if main.world.mood == "sun" else "흐림"]
	var win := DisplayServer.window_get_size()
	r["screen"] = "%d×%d" % [win.x, win.y]
	r["device"] = OS.get_model_name()
	r["os"] = "%s %s" % [OS.get_name(), OS.get_version()]
	r["gpu"] = "%s (%s)" % [RenderingServer.get_video_adapter_name(), RenderingServer.get_video_adapter_api_version()]
	r["version"] = str(ProjectSettings.get_setting("application/config/version", "dev"))
	r["time"] = Time.get_datetime_string_from_system(false, true)
	finished.emit(r)

# 고르지 않은 프레임의 몫(%): 목표에서 120 Hz 화면의 반 칸(4.2 ms) 넘게 벗어난 것
func _uneven(a: Array, goal := Engine.max_fps) -> float:
	var target := 1000.0 / goal if goal > 0 else 1000.0 / 30.0
	var off := 0
	for d in a:
		if absf(d - target) > 4.2: off += 1
	return 100.0 * off / a.size() if a.size() > 0 else 0.0

func _fps(a: Array) -> float:
	var s := 0.0
	for d in a: s += d
	return a.size() / s if s > 0.0 else 0.0

func _low(a: Array) -> float: # 느린 1%의 fps
	if a.is_empty(): return 0.0
	var b := a.duplicate()
	b.sort()
	return 1.0 / b[int(floor(0.99 * (b.size() - 1)))]

func _mean(a: Array) -> float:
	if a.is_empty(): return 0.0
	var s := 0.0
	for x in a: s += x
	return s / a.size()

# 화면의 주사율에 관한 줄들: 120 Hz를 청한 기록과 장수 시험
static func _rate_lines(r: Dictionary) -> Array:
	var out := []
	var a: Dictionary = r.get("ask", {})
	var asked := "" if a.is_empty() else "120 Hz를 %d번 청함%s: %.0f/%.0f → %.0f Hz" % [a.n, "" if a.get("err", "") == "" else "(못 함: %s)" % a.err, a.told, a.mode, a.get("got", r.get("hz", 0.0))]
	if r.get("why", "") != "": out.append("%d장에서 낮춘 까닭: %s%s" % [r.pick, r.why, " (%s)" % asked if asked != "" else ""])
	elif r.get("cap", 0.0) > 0.0: out.append("지난번에 화면이 %.0f Hz까지만 올라가서 %d장으로 시작함%s" % [r.cap, r.goal, " (%s)" % asked if asked != "" else ""])
	elif asked != "": out.append("화면에 " + asked)
	var w := []
	for o in r.get("trial", []):
		w.append("%d장 → %.0f장 (고르지 않은 몫 %.0f%%), %.0f/%.0f → %.0f/%.0f Hz%s" % [o.want, o.get("fps", 0.0), o.get("uneven", 0.0), o.before[0], o.before[1], o.after[0], o.after[1], "" if o.get("ok", false) else " (청하지 못함)"])
	var h: Array = r.get("rates", [])
	if not w.is_empty():
		out.append("장수 시험 (화면은 알려진 값/모드%s):" % (", 낼 수 있는 값 %s Hz" % ", ".join(h.map(func(x): return str(x))) if not h.is_empty() else ""))
		out.append("  " + ";   ".join(w))
	return out

# 결과를 화면에 띄울 글: 사용자가 그대로 읽어 주거나 사진으로 보낸다
static func text(r: Dictionary) -> String:
	var lines := [
		"평균 %.1f fps   느린 1%% %.1f fps   (목표 %s, 고른 것은 %d장, 화면 %.0f Hz%s)" % [r.fps, r.low1,
			"집 %d장, 원해 %d장" % [r.goal, r.goal_sea] if r.get("goal_sea", 0) > r.get("goal", 0) else "%d장" % r.get("goal", 0), r.get("pick", 0), r.get("hz", 0.0),
			(", 앱에 알려진 값 %.0f" % r.told) if absf(r.get("told", 0.0) - r.get("hz", 0.0)) > 1.0 else ""],
		"고르지 않은 프레임 %.1f%%   실제 간격의 느린 1%% %.1f fps (가장 긴 간격 %.0f ms)   Swappy %d" % [
			r.get("uneven", 0.0), r.get("raw_low1", 0.0), r.get("raw_max", 0.0), r.get("swappy", -1)],
		"해상도 평균 %d%% (가장 낮을 때 %d%%)   GPU %s" % [int(round(r.scale * 100)), int(round(r.scale_min * 100)),
			("%.1f ms" % r.gpu_ms) if r.gpu_ms > 0.0 else "잴 수 없음"],
	]
	var parts := []
	for s in r.segments: parts.append("%s %.1f/%.0f/%.0f%% (%.1f)" % [s.name, s.fps, s.get("low1", 0.0), s.get("uneven", 0.0), s.get("gpu", 0.0)])
	lines.append("자리마다 평균/느린 1%% fps/고르지 않은 몫 (GPU ms): %s," % ", ".join(parts.slice(0, 3)))
	for i in range(3, parts.size(), 4): lines.append("    " + ", ".join(parts.slice(i, i + 4)))
	if r.segments.all(func(s): return s.has("scale")):
		lines.append("자리마다 해상도: " + ", ".join(r.segments.map(func(s): return "%s %.0f%%" % [s.name, s.scale * 100.0])))
	lines.append_array(_rate_lines(r))
	if r.get("breaks", 0) > 0: lines.append("재는 도중에 멈춘 횟수 %d (멈춘 동안은 세지 않음)" % r.breaks)
	var all: Array = r.get("probe", [])
	var cut := all.size()
	for i in all.size():
		if all[i][0] == "원해 전체":
			cut = i
			break
	var pr := all.slice(0, cut)
	var end := all.size()
	for i in range(all.size() - 1, -1, -1):
		if all[i][0] == "눈보라 전체": end = i
	var out := all.slice(cut, end)
	var storm := all.slice(end)
	if pr.size() > 2 and float(pr[0][1]) > 0.0:
		var q := savings(pr, "전체")
		var b := _base_range(pr, "전체")
		q.sort_custom(func(a, b): return a[0] > b[0])
		var words := []
		for x in q: words.append("%s %.1f" % [x[1], x[0]])
		lines.append("무거운 차례 (전체 %.1f~%.1f ms에서 빼면 줄어드는 ms):" % b)
		lines.append("  " + ", ".join(words.slice(0, 6)))
		lines.append("  " + ", ".join(words.slice(6)))
	if out.size() > 2 and float(out[0][1]) > 0.0:
		var w := []
		for x in savings(out, "원해 전체"): w.append("%s %.1f" % [x[1], x[0]])
		lines.append("원해 (전체 %.1f~%.1f ms): %s" % [out[0][1], out[-1][1], ", ".join(w)])
	if storm.size() > 2 and float(storm[0][1]) > 0.0:
		var w := []
		for x in savings(storm, "눈보라 전체"): w.append("%s %.1f" % [x[1], x[0]])
		lines[-1] += "   눈보라 (전체 %.1f~%.1f ms): %s" % [storm[0][1], storm[-1][1], ", ".join(w)]
	lines.append("CPU: 계산 %.1f ms (느린 1%% %.1f ms), 그리기 준비 %.1f ms" % [r.get("step_ms", 0.0), r.get("step_p99", 0.0), r.get("cpu_ms", 0.0)])
	lines.append("%s   화질 %s   화면 %s   %d프레임, %.0f초" % [r.get("when", ""), r.quality, r.screen, r.frames, r.seconds])
	lines.append("기기 %s   %s   GPU %s" % [r.device, r.os, r.gpu])
	lines.append("판 %s   %s" % [r.version, r.time])
	return "\n".join(lines)
