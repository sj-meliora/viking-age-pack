extends Node
# 시험용 실행기 (game/tests/). 명령줄에 --test=... 가 있을 때만 붙는다. 게임에는 영향이 없다.
#   --test=shots  --out=폴더        정해 둔 장면의 그림을 저장한다
#   --test=frames --out=폴더 --clip=walk|run  움직이는 그림의 프레임을 저장한다
#   --test=motion --out=파일.json   그리지 않고 고정된 시간 간격으로 걷고 뛰어서 발 미끄러짐 등을 잰다
#   --test=touch  --out=폴더        화면 터치를 흉내 내서 조작이 되는지 본다

var main
var args := {}

func _ready() -> void:
	for a in OS.get_cmdline_user_args():
		if a.begins_with("--") and a.contains("="):
			var kv := a.substr(2).split("=", true, 1)
			args[kv[0]] = kv[1]
	Engine.max_fps = 0
	main.paused = true
	if args.has("quality"):
		while Settings.level != args.quality: Settings.next_level()
		main._apply_quality()
	if args.has("model") and args.model == "lod": main._on_model()
	if args.has("outfit") and args.outfit == "bare": main._on_outfit()
	# --grass=0: 풀을 숨겨서 신발처럼 풀에 가려지는 곳의 재질을 본다
	if args.get("grass", "") == "0":
		for c in main.world.grass_chunks: c.visible = false
	# 노이즈 그림이 다 만들어질 때까지 기다린다 (화면 없이 도는 동작 시험은 그리지 않으므로 기다리지 않는다)
	if args.get("test", "") != "motion":
		for i in 30: await RenderingServer.frame_post_draw
	match args.get("test", ""):
		"shots": await _shots()
		"frames": await _frames()
		"motion": _motion()
		"touch": await _touch()
	get_tree().quit()

func _stick(x: float, y: float, m: float) -> Dictionary:
	return {"x": x, "y": y, "m": m, "run": m > PlayerInput.RUN_AT}

const IDLE := {"x": 0.0, "y": 0.0, "m": 0.0, "run": false}

func _step(dt: float, stick: Dictionary) -> void:
	main.input.override = stick
	main.step(dt)
	main.input.override = null

func _draw_frame(dt: float, stick: Dictionary) -> void:
	_step(dt, stick)
	await RenderingServer.frame_post_draw

func _save(path: String) -> void:
	get_viewport().get_texture().get_image().save_png(path)
	print("saved ", path)

func _set_cam(yaw: float, pitch: float, dist: float) -> void:
	main.cam.yaw = yaw
	main.cam.pitch = pitch
	main.cam.dist = dist
	main._update_camera(0.0, true)

func _shots() -> void:
	var out: String = args.get("out", "user://shots")
	DirAccess.make_dir_recursive_absolute(out)
	var views := [
		# 이름, 주인공의 자리와 방향, 카메라(yaw, pitch, 거리), 조이스틱, 미리 움직이는 시간
		["play", Vector3(0, 0, 0), 0.0, [0.55, 0.22, 4.2], IDLE, 1.0],
		["close", Vector3(0, 0, 0), 0.4, [0.3, 0.12, 2.6], IDLE, 1.0],
		["back", Vector3(0, 0, 0), 0.4, [0.3 + PI, 0.12, 2.6], IDLE, 1.0],
		["wide", Vector3(2, 0, -4), 2.6, [2.2, 0.32, 9.0], IDLE, 1.0],
		["walk", Vector3(-6, 0, 4), 1.2, [2.4, 0.2, 4.2], _stick(0, -1, 0.5), 2.0],
		["run", Vector3(-8, 0, -6), 0.6, [3.6, 0.18, 4.6], _stick(0, -1, 1.0), 2.0],
		["low", Vector3(5, 0, 5), -2.4, [0.7, 0.04, 5.0], IDLE, 1.0],
		# 옷의 결과 재질을 보는 가까운 그림 (게임에서 카메라를 가장 당긴 거리)
		["near", Vector3(0, 0, 0), 0.4, [0.2, 0.1, 2.0], IDLE, 1.0],
		["near-back", Vector3(0, 0, 0), 0.4, [0.2 + PI, 0.1, 2.0], IDLE, 1.0],
		["near-run", Vector3(-8, 0, -6), 0.6, [3.6, 0.1, 2.0], _stick(0, -1, 1.0), 2.0],
		# 신발을 보는 시험용 그림. 게임의 카메라는 발까지 내려다보지 않으므로, 마지막 칸(몸의 방향에 더한 yaw, pitch,
		# 거리)으로 발목 높이를 겨눈다. 풀에 가려지므로 --grass=0과 함께 쓴다.
		["feet", Vector3(0, 0, 0), 0.4, [0.3, 0.12, 2.6], IDLE, 1.0, [0.5, 0.3, 0.9]],
		["feet-side", Vector3(0, 0, 0), 0.4, [0.3, 0.12, 2.6], IDLE, 1.0, [1.57, 0.15, 0.9]],
		["feet-run", Vector3(-8, 0, -6), 0.6, [3.6, 0.1, 2.0], _stick(0, -1, 1.0), 2.0, [1.3, 0.2, 1.2]],
	]
	var only: String = args.get("only", "")
	for v in views:
		if only != "" and not only.split(",").has(v[0]): continue
		main.hero.place(v[1].x, v[1].z, v[2])
		_set_cam(v[3][0], v[3][1], v[3][2])
		var t := 0.0
		while t < v[5]:
			# 카메라가 주인공의 뒤를 따라가도록 조이스틱의 위를 몸의 방향으로 둔다
			main.cam.yaw = v[3][0] if v[4].m == 0.0 else main.hero.yaw + PI + 0.9
			_step(1.0 / 30.0, v[4])
			t += 1.0 / 30.0
		for i in 3:
			_step(0.0001, v[4])
			if v.size() > 6: _feet_cam(v[6])
			await RenderingServer.frame_post_draw
		_save(out.path_join(v[0] + ".png"))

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
	main.hero.place(-6, 6 if clip == "walk" else -4, 2.3)
	_set_cam(1.2, 0.16, 4.4)
	var stick := _stick(0, -1, m)
	for i in 60: _step(1.0 / 30.0, stick) # 걸음이 자리를 잡을 때까지
	for i in n:
		main.cam.yaw = main.hero.yaw + PI - 1.2
		await _draw_frame(1.0 / 30.0, stick)
		_save(out.path_join("%03d.png" % i))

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
		["fence", _stick(0, -1, 1.0), 6.0, [0.0, 12.0, 0.0]],
	]
	var report := {}
	for s in segs:
		if s[3] != null:
			h.place(s[3][0], s[3][1], s[3][2])
			main.cam.yaw = s[3][2] + PI
		var frames := []
		var t := 0.0
		var prev = h.feet()
		var p0 := h.position
		while t < s[2] - 1e-9:
			# 조이스틱의 위가 늘 몸의 앞이 되도록 카메라를 몸 뒤에 둔다 (circle은 카메라를 고정)
			if s[0] != "circle": main.cam.yaw = h.yaw + PI
			h.step(dt, s[1], main.cam.yaw)
			var f = h.feet()
			frames.append({"state": h.state, "speed": h.speed, "feet": f, "prev": prev})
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
		var states := {}
		for fr in frames: states[fr.state] = states.get(fr.state, 0) + 1
		report[s[0]] = {
			"travel_m_s": snappedf(Vector2(h.position.x - p0.x, h.position.z - p0.z).length() / s[2], 0.001),
			"states": states,
			"slip_median": snappedf(slips[slips.size() / 2], 0.001) if slips.size() > 0 else 0.0,
			"slip_p90": snappedf(slips[int(slips.size() * 0.9)], 0.001) if slips.size() > 0 else 0.0,
			"planted_frames": slips.size(),
		}
	report["model"] = h.kind
	report["outfit"] = h.outfit
	var out: String = args.get("out", "user://motion.json")
	var f := FileAccess.open(out, FileAccess.WRITE)
	f.store_string(JSON.stringify(report, "  "))
	f.close()
	print(JSON.stringify(report))

# 화면을 터치해서 조이스틱과 카메라, 버튼이 되는지 본다. 터치는 Input.parse_input_event로 넣는다.
func _touch() -> void:
	var out: String = args.get("out", "user://touch")
	DirAccess.make_dir_recursive_absolute(out)
	main.paused = false
	Engine.max_fps = 30
	var vp_size := get_viewport().get_visible_rect().size
	var res := {}
	var h: Hero = main.hero
	h.place(0, 0, 0)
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
	# 5. 버튼 위의 터치는 조작으로 쓰지 않고 버튼을 누른다: 조작 좌우 바꾸기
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
