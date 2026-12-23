class_name Bench
extends Node
# 폰에서 한 번 눌러 그리는 빠르기를 재는 길 (#26). 정해 둔 네 자리(처음 화면, 물가, 숲 비탈, 집 안)를
# 7.5초씩 돌며 프레임마다 걸린 시간을 모은다. 자리를 옮긴 직후 0.5초는 풀과 그림자를 새로 만드느라 튀므로 세지 않는다.
# 끝나면 평균 fps, 느린 1%의 fps, 자동 화질이 머문 해상도의 비율, GPU 시간을 돌려준다. (길과 셈은 Claude가 정한 결정)
# Godot이 넘겨주는 delta는 고르게 다듬어진 값이라, 화면에 나가는 간격이 33/25/42 ms로 흔들려도 30 fps로 고르게 보인다.
# 그래서 실제 시계(Time.get_ticks_usec)로 잰 간격도 모아, 목표(33.3 ms)에서 4.2 ms(120 Hz 화면의 반 칸) 넘게
# 벗어난 프레임의 몫을 "고르지 않은 프레임"으로 센다. 움직이는 물결이 덜컥거리며 떨려 보이는지 가늠하는 값이다.

signal finished(result: Dictionary)

const IDLE := {"x": 0.0, "y": 0.0, "m": 0.0, "run": false}
const RUN := {"x": 0.0, "y": -1.0, "m": 1.0, "run": true}
const WALK := {"x": 0.0, "y": -1.0, "m": 0.5, "run": false}
const SKIP := 0.5 # 자리를 옮긴 뒤 세지 않는 시간(초)

var main
var seg_time := 7.5
var running := false
var segs: Array = []
var seg := -1
var t := 0.0
var dts: Array[float] = []
var seg_dts: Array = []
var scales: Array[float] = []
var gpus: Array[float] = []
var raws: Array[float] = [] # 실제 시계로 잰 프레임 사이의 간격(ms)
var last_us := 0
var saved := {}

func start() -> void:
	var w = main.world
	var st: Dictionary = w.terrain.start
	var hall: Vector2 = w.from_house(-2.4, 0.6) # 긴 방에서 화덕 쪽을 본다 (시험의 in-hall 장면과 같은 자리)
	var hy: float = w.house_yaw
	segs = [
		{"name": "처음 화면", "pos": Vector2(st.pos[0], st.pos[1]), "yaw": st.hero_yaw, "cam": [st.cam_yaw, 0.14, 4.2], "stick": IDLE, "spin": 0.10},
		{"name": "물가", "pos": Vector2(0, 17.6), "yaw": 0.0, "cam": [PI, 0.14, 4.2], "stick": RUN, "spin": 0.0},
		{"name": "숲 비탈", "pos": Vector2(6, -26), "yaw": PI, "cam": [0.0, 0.2, 5.0], "stick": WALK, "spin": 0.0},
		{"name": "집 안", "pos": hall, "yaw": PI / 2.0 + hy, "cam": [-PI / 2.0 + 0.25 + hy, 0.18, 4.2], "stick": IDLE, "spin": 0.08},
	]
	saved = {"pos": main.hero.position, "yaw": main.hero.yaw, "cam": main.cam.duplicate()}
	dts.clear()
	scales.clear()
	gpus.clear()
	raws.clear()
	last_us = 0
	seg_dts = []
	for s in segs: seg_dts.append([])
	seg = -1
	running = true
	_next()

func _next() -> void:
	seg += 1
	t = 0.0
	if seg >= segs.size():
		_finish()
		return
	var s: Dictionary = segs[seg]
	main.hero.place(s.pos.x, s.pos.y, s.yaw)
	main.cam.yaw = s.cam[0]
	main.cam.pitch = s.cam[1]
	main.cam.dist = s.cam[2]
	main._update_camera(0.0, true)
	main.input.override = s.stick

func _process(delta: float) -> void:
	if not running: return
	var s: Dictionary = segs[seg]
	t += delta
	main.cam.yaw += s.spin * delta
	var now := Time.get_ticks_usec()
	if t > SKIP and last_us > 0: raws.append((now - last_us) / 1000.0)
	last_us = now
	if t > SKIP:
		dts.append(delta)
		seg_dts[seg].append(delta)
		scales.append(main.render_scale)
		if main.gpu_ms > 0.0: gpus.append(main.gpu_ms)
	if t >= seg_time: _next()

func progress() -> String:
	return "재는 중: %s (%d/%d) %.0f초 남음" % [segs[seg].name, seg + 1, segs.size(), seg_time * (segs.size() - seg) - t]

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
		r["segments"].append({"name": segs[i].name, "fps": _fps(seg_dts[i])})
	r["scale"] = _mean(scales)
	r["scale_min"] = scales.min() if scales.size() > 0 else 0.0
	r["gpu_ms"] = _mean(gpus)
	r["frames"] = dts.size()
	var target := 1000.0 / Engine.max_fps if Engine.max_fps > 0 else 1000.0 / 30.0
	var off := 0
	for d in raws:
		if absf(d - target) > 4.2: off += 1
	r["uneven"] = 100.0 * off / raws.size() if raws.size() > 0 else 0.0
	var rs := raws.duplicate()
	rs.sort()
	r["raw_low1"] = 1000.0 / rs[int(floor(0.99 * (rs.size() - 1)))] if rs.size() > 0 else 0.0
	r["raw_max"] = rs.back() if rs.size() > 0 else 0.0
	r["swappy"] = int(ProjectSettings.get_setting("display/window/frame_pacing/android/swappy_mode", -1))
	r["seconds"] = seg_time * segs.size()
	r["quality"] = Settings.LABEL[Settings.level]
	var win := DisplayServer.window_get_size()
	r["screen"] = "%d×%d" % [win.x, win.y]
	r["device"] = OS.get_model_name()
	r["os"] = "%s %s" % [OS.get_name(), OS.get_version()]
	r["gpu"] = "%s (%s)" % [RenderingServer.get_video_adapter_name(), RenderingServer.get_video_adapter_api_version()]
	r["version"] = str(ProjectSettings.get_setting("application/config/version", "dev"))
	r["time"] = Time.get_datetime_string_from_system(false, true)
	finished.emit(r)

func _fps(a: Array) -> float:
	var s := 0.0
	for d in a: s += d
	return a.size() / s if s > 0.0 else 0.0

func _mean(a: Array) -> float:
	if a.is_empty(): return 0.0
	var s := 0.0
	for x in a: s += x
	return s / a.size()

# 결과를 화면에 띄울 글: 사용자가 그대로 읽어 주거나 사진으로 보낸다
static func text(r: Dictionary) -> String:
	var lines := [
		"평균 %.1f fps   느린 1%% %.1f fps" % [r.fps, r.low1],
		"고르지 않은 프레임 %.1f%%   실제 간격의 느린 1%% %.1f fps (가장 긴 간격 %.0f ms)   Swappy %d" % [
			r.get("uneven", 0.0), r.get("raw_low1", 0.0), r.get("raw_max", 0.0), r.get("swappy", -1)],
		"해상도 평균 %d%% (가장 낮을 때 %d%%)   GPU %s" % [int(round(r.scale * 100)), int(round(r.scale_min * 100)),
			("%.1f ms" % r.gpu_ms) if r.gpu_ms > 0.0 else "잴 수 없음"],
	]
	var parts := []
	for s in r.segments: parts.append("%s %.1f" % [s.name, s.fps])
	lines.append("자리마다 fps: " + ", ".join(parts))
	lines.append("화질 %s   화면 %s   %d프레임, %.0f초" % [r.quality, r.screen, r.frames, r.seconds])
	lines.append("기기 %s   %s" % [r.device, r.os])
	lines.append("GPU %s" % r.gpu)
	lines.append("판 %s   %s" % [r.version, r.time])
	return "\n".join(lines)
