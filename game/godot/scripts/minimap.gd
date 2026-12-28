class_name Minimap
extends Control
# 미니맵 (#91, #92). 농장에서는 숨기고 원해와 대도시, 약탈지에서는 보인다. 북쪽이 위인 것이 기본이고 설정에서 바꾼다 (사용자가 정함, 2026-12-28).
# 지도 그림은 pipeline/terrain/minimap.py와 bake_offshore.py가 게임의 땅에서 굽는다. (모양과 수치는 Claude가 정한 결정이다)
# 누르면 그 자리에서 면적이 두 배로 커져 길잡이가 된다 (사용자가 정함: 모양은 그대로, 버튼과 범례와 설명은 넣지 않는다). 커진 지도에서 물건의 점이나
# 아무 자리를 누르면 그곳으로 간다. 끌면 옮기고, 두 손가락으로 키운다. 바깥을 누르거나 갈 곳을 고르면 다시 작아진다.
# 새 맵을 만들면 SHOW에 한 줄, _chart()에 그림과 범위를 더한다.

const SHOW := {"farm": false, "sea": true, "town": true, "raid": true} # "자동"일 때 맵마다 보이는가
const REACH := {"farm": 48.0, "sea": 520.0}  # 가운데에서 가장자리까지의 거리(m)
const MM := 18.0         # 지름(mm)
const EDGE := 18.0
const FADE := 0.2
const WIDE := 1.4142     # 길잡이일 때 지름의 배수 (면적으로 두 배)
const SLOP := 12.0       # 손가락이 이만큼 움직이면 누른 것이 아니라 끈 것이다
const TOUCH := 26.0      # 물건을 고를 때 손가락의 굵기만큼 너그럽게 본다
const RED := Color(0.89, 0.31, 0.18)
const GOLD := Color(1.0, 0.84, 0.36)
const INK := Color(0.10, 0.10, 0.09)

var main
var pick := {"show": "auto", "up": "north", "side": "left"} # 설정 (settings_ui.gd)
var disc := ColorRect.new()
var marks := Control.new()
var mat := ShaderMaterial.new()
var alpha := 0.0
var turn := 0.0          # 지도를 돌린 각
var mid := Vector2.ZERO  # 가운데의 자리 (세계의 x, z)
var px := 1.0            # 1 m의 화면 단위
var _place := ""
var _season := ""
var _farm := {}
var _rim := PackedVector2Array()
var open := false        # 길잡이로 커져 있다
var grow := 0.0          # 커진 정도 (0~1)
var pan := Vector2.ZERO  # 끌어서 옮긴 만큼 (m)
var zoom := 1.0
var here := Vector2.ZERO # 내가 있는 자리
var spots := []          # 눌러 갈 수 있는 곳 (places.gd)
var _hold := {}          # 손가락(마우스는 -1) -> 자리
var _from := Vector2.ZERO
var _moved := false
var _shut := 0.0         # 이만큼 뒤에 작아진다 (초): 그어진 길을 한 번 보여 준다

func setup(m) -> void:
	main = m
	mouse_filter = MOUSE_FILTER_IGNORE
	mat.shader = load("res://shaders/minimap.gdshader")
	disc.material = mat
	for c: Control in [disc, marks]:
		c.mouse_filter = MOUSE_FILTER_IGNORE
		add_child(c)
		c.set_anchors_and_offsets_preset(PRESET_FULL_RECT)
	marks.draw.connect(_draw_marks)
	_farm = JSON.parse_string(FileAccess.get_file_as_string("res://data/home-map.json"))
	var cfg := ConfigFile.new()
	cfg.load(main.SETTINGS_PATH)
	for k in pick: pick[k] = str(cfg.get_value("map", k, pick[k]))
	main.input.blockers.append(self)
	visible = false

func set_pick(k: String, v: String) -> void:
	pick[k] = v
	var cfg := ConfigFile.new()
	cfg.load(main.SETTINGS_PATH)
	cfg.set_value("map", k, v)
	cfg.save(main.SETTINGS_PATH)

func place() -> String:
	return "sea" if main.sea != null and main.sea.on else "farm"

# 이 맵에서 보이기로 한 것인가. 이야기 중이라 잠깐 숨은 것은 따지지 않는다
func wanted() -> bool:
	return pick.show == "on" or (pick.show == "auto" and bool(SHOW.get(place(), true)))

func _away() -> bool:
	return main.talk.busy() or (main.bench != null and main.bench.running) or maxf(main.use.dark, main.ride.dark) > 0.3 \
		or (place() == "sea" and main.ride.phase != "go")

func step(dt: float) -> void:
	var on := wanted() and not _away()
	alpha = move_toward(alpha, 1.0 if on else 0.0, dt / FADE)
	if place() != _place: alpha = 0.0 # 맵이 바뀐 장에는 앞 맵의 지도를 비추지 않는다
	visible = alpha > 0.0
	if not on: toggle(false)
	if _shut > 0.0:
		_shut -= dt
		if _shut <= 0.0: toggle(false)
	grow = move_toward(grow, 1.0 if open else 0.0, dt / 0.16)
	if not open: # 작아지면 다시 내 둘레를 보인다
		pan *= exp(-dt * 16.0)
		zoom = lerpf(1.0, zoom, exp(-dt * 16.0))
	if place() != _place or main.world.season != _season: _chart()
	if not visible: return
	modulate.a = smoothstep(0.0, 1.0, alpha)
	_layout()
	var at_sea := _place == "sea"
	# 몸은 걸음마다 앞뒤로 튀므로 카메라가 따라가는 고른 자리(main.follow)를 가운데로 삼는다
	here = main.ride.at if at_sea else main.follow
	var box := _box()
	mid = here + pan
	if pan != Vector2.ZERO: mid = mid.clamp(box.position, box.end)
	pan = mid - here
	var ca := Vector2(-sin(main.cam.yaw), -cos(main.cam.yaw)) # 카메라가 보는 쪽 (x, z)
	turn = -atan2(ca.x, -ca.y) if pick.up == "view" else 0.0
	var reach := float(REACH.get(_place, 60.0)) / zoom
	px = size.x * 0.5 / reach
	mat.set_shader_parameter("mid", (mid - box.position) / box.size)
	mat.set_shader_parameter("span", Vector2.ONE * reach / box.size)
	mat.set_shader_parameter("turn", turn)
	mat.set_shader_parameter("look", ca.rotated(turn).angle())
	mat.set_shader_parameter("eye", (at(here) / size) * 2.0 - Vector2.ONE)
	mat.set_shader_parameter("dim", lerpf(0.55, 1.0, smoothstep(0.1, 0.7, main.world.day_k)))
	marks.queue_redraw()

# 평소의 지름
func small() -> float:
	return roundf(clampf(MM * main.act_ui._mm(), 140.0, 210.0))

func _layout() -> void:
	var d := small() * lerpf(1.0, WIDE, smoothstep(0.0, 1.0, grow))
	var s: Vector2 = main.ui_root.size
	var under: bool = main.debug_top.visible # 디버그 버튼들이 펴져 있으면 그 아래로 내려간다
	size = Vector2(d, d)
	position = Vector2(EDGE, 72.0 if under else EDGE) if pick.side == "left" else Vector2(s.x - EDGE - 96.0 - 14.0 - d, 132.0 if under else EDGE)

func _box() -> Rect2:
	var c: Dictionary = main.sea.info.chart if _place == "sea" else _farm
	return Rect2(float(c.x0), float(c.z0), float(c.w), float(c.h))

func _chart() -> void:
	_place = place()
	_season = main.world.season
	var f := "offshore-chart" if _place == "sea" else ("home-map-winter" if _season == "winter" else "home-map")
	mat.set_shader_parameter("chart", load("res://assets/terrain/%s.png" % f))
	if _place == "sea" and _rim.is_empty():
		for i in 241: _rim.append(main.sea.rim(TAU * i / 240.0))

# 세계의 자리를 미니맵 안의 자리로
func at(p: Vector2) -> Vector2:
	return size * 0.5 + ((p - mid) * px).rotated(turn)

# 가장자리 밖이면 테두리에 붙인다
func _held(p: Vector2) -> Vector2:
	return size * 0.5 + (at(p) - size * 0.5).limit_length(size.x * 0.5 - 13.0)

func _inside(p: Vector2, gap := 6.0) -> bool:
	return p.distance_to(size * 0.5) < size.x * 0.5 - gap

func _line(way: PackedVector2Array, col: Color, w: float) -> void:
	var c := size * 0.5
	var r := size.x * 0.5 - 6.0
	for i in way.size() - 1:
		var a := way[i]
		var b := way[i + 1]
		if Geometry2D.get_closest_point_to_segment(c, a, b).distance_to(c) >= r: continue
		var k := Geometry2D.segment_intersects_circle(a, b, c, r) # 동그라미를 지나는 자리의 비율. 지나지 않으면 -1
		var j := Geometry2D.segment_intersects_circle(b, a, c, r)
		marks.draw_line(a.lerp(b, k) if k >= 0.0 and not a.distance_to(c) < r else a, b.lerp(a, j) if j >= 0.0 and not b.distance_to(c) < r else b, col, w, true)

func _dot(p: Vector2, r: float, col: Color, edge: Color) -> void:
	marks.draw_circle(p, r + 1.2, edge, true, -1.0, true)
	marks.draw_circle(p, r, col, true, -1.0, true)

func _draw_marks() -> void:
	var c := at(here)
	var yaw: float = main.hero.yaw
	if _place == "sea":
		yaw = main.ride.yaw
		var edge := PackedVector2Array()
		if main.sea.outside(mid) > -620.0:
			for q in _rim: edge.append(at(q))
			_line(edge, Color(GOLD, 0.9), 2.0)
		for i in main.sea.flock.sites.size():
			if not main.sea.flock.found[i]: continue
			var b: Array = main.sea.flock.sites[i]
			var q := at(Vector2(b[0], b[1]))
			if _inside(q, float(b[2]) * px + 6.0): marks.draw_arc(q, float(b[2]) * px, 0.0, TAU, 40, Color(1, 1, 1, 0.9), 2.0, true)
			else: marks.draw_arc(_held(Vector2(b[0], b[1])), 6.0, 0.0, TAU, 20, Color(1, 1, 1, 0.9), 2.0, true) # 멀리 있으면 방향만 알린다
		var a: Autopilot = main.ride.auto
		if a.on and a.path.size() > 1:
			var way := PackedVector2Array([c])
			for q in a.path.slice(a._i + 1): way.append(at(q))
			_line(way, Color(1, 1, 1, 0.95), 2.5)
			_dot(_held(a.path[-1]), 4.5, GOLD, INK)
		# 바람: 불어오는 쪽의 테두리에서 안을 가리킨다. 네모돛은 바람을 거슬러 가지 못한다
		var w: Vector2 = Sea.WIND.normalized().rotated(turn)
		var n := w.orthogonal()
		var o := size * 0.5 - w * (size.x * 0.5 - 9.0)
		for k in 2:
			var h := o + w * (6.0 * k + 6.0)
			marks.draw_polyline(PackedVector2Array([h - w * 6.0 + n * 7.0, h, h - w * 6.0 - n * 7.0]), INK, 5.0, true)
		for k in 2:
			var h := o + w * (6.0 * k + 6.0)
			marks.draw_polyline(PackedVector2Array([h - w * 6.0 + n * 7.0, h, h - w * 6.0 - n * 7.0]), Color(0.72, 0.92, 1.0), 2.5, true)
	else:
		var b: Vector3 = main.ride.home.origin
		if _inside(at(Vector2(b.x, b.z)), 9.0): _dot(at(Vector2(b.x, b.z)), 4.5, Color(0.47, 0.29, 0.16), Color.WHITE)
		for p in main.world.people.list:
			var q := at(Vector2(p.node.position.x, p.node.position.z))
			if _inside(q, 9.0): _dot(q, 4.5, GOLD, INK)
		var l := PackedVector2Array()
		for q in main.walker.line(): l.append(at(q))
		if l.size() > 1:
			l[0] = c
			_line(l, Color(1, 1, 1, 0.95), 2.5)
			_dot(_held(main.walker.path[-1]), 4.5, GOLD, INK)
		var hp: Array = main.world.terrain.house.pos
		var h := _held(Vector2(hp[0], hp[2]))
		var roof := PackedVector2Array([h + Vector2(-8, 0), h + Vector2(0, -8), h + Vector2(8, 0), h + Vector2(5.5, 0), h + Vector2(5.5, 6.5), h + Vector2(-5.5, 6.5), h + Vector2(-5.5, 0)])
		marks.draw_colored_polygon(roof, Color.WHITE)
		roof.append(roof[0])
		marks.draw_polyline(roof, INK, 1.4, true)
	if grow > 0.0: # 길잡이: 눌러 갈 수 있는 것에 점을 찍는다. 사람과 집에는 이미 표시가 있다
		for q in spots:
			var p := at(_pos(q))
			if _inside(p, 9.0) and not q.has("follow") and q.name != "집": _dot(p, 4.6 * grow, Color.WHITE, Color(INK, grow))
	var f := Vector2(sin(yaw), cos(yaw)).rotated(turn)
	var s := f.orthogonal()
	var arrow := PackedVector2Array([c + f * 11.0, c - f * 8.0 + s * 8.0, c - f * 4.0, c - f * 8.0 - s * 8.0])
	if _inside(c, 11.0): # 지도를 멀리 끌면 화면 밖이다
		marks.draw_colored_polygon(arrow, RED)
		arrow.append(arrow[0])
		marks.draw_polyline(arrow, Color.WHITE, 2.0, true)
	# 북쪽
	var u := size * 0.5 + Vector2(0, -1).rotated(turn) * (size.x * 0.5 - 10.0)
	_dot(u, 9.0, INK, Color.WHITE)
	var font := get_theme_default_font()
	var fs := 13
	var wide := font.get_string_size("N", HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
	marks.draw_string(font, u + Vector2(-wide * 0.5, (font.get_ascent(fs) - font.get_descent(fs)) * 0.5), "N", HORIZONTAL_ALIGNMENT_LEFT, -1, fs, Color.WHITE)

# ---------------------------------------------------------------- 길잡이 (#93)

func toggle(on: bool) -> void:
	_shut = 0.0
	_hold.clear()
	if on == open: return
	open = on
	if not on: return
	pan = Vector2.ZERO
	zoom = 1.0
	if _place == "sea": spots = Places.sea(main)
	else:
		spots = Places.farm(main)
		main.walker.prepare()

func _pos(s: Dictionary) -> Vector2:
	return s.follow.pos if s.has("follow") else s.at

# 미니맵 안의 자리를 세계의 자리로
func world_at(q: Vector2) -> Vector2:
	return mid + ((q - size * 0.5) / px).rotated(-turn)

func hit(q: Vector2) -> Dictionary:
	var best := {}
	var d := TOUCH
	for s in spots:
		var far: bool = _place == "sea" # 먼 고기 떼는 테두리에 붙어 보이므로 거기를 눌러도 된다
		var e := (_held(_pos(s)) if far else at(_pos(s))).distance_to(q)
		if e < d and (far or _inside(at(_pos(s)), 0.0)):
			d = e
			best = s
	return best

func _tap(q: Vector2) -> void:
	if not open:
		toggle(true)
		return
	if _shut > 0.0: return
	var s := hit(q)
	if s.is_empty() and at(here).distance_to(q) < 16.0: # 나를 누르면 그만둔다
		toggle(false)
		return
	if _place == "sea":
		if not main.ride.auto.go(s.get("at", world_at(q))):
			main.show_toast("그곳에는 배로 갈 수 없어요.")
			return
	elif s.is_empty(): main.walker.go({"at": world_at(q)})
	elif s.has("follow"): main.walker.go({"follow": s.follow})
	else: main.walker.go({"at": s.get("go", s.at), "look": s.get("look", s.at)})
	if not s.is_empty(): main.show_toast(s.name) # 무엇을 골랐는지만 알린다
	_shut = 1.2

# 터치를 직접 받아 조이스틱을 민 채로도 눌린다. 커져 있을 때 바깥을 누르면 작아지고, 그 터치는 하던 대로 쓰인다
func _input(e: InputEvent) -> void:
	if not is_visible_in_tree(): return
	if e is InputEventMouse and e.device == InputEvent.DEVICE_ID_EMULATION: return
	if e is InputEventScreenTouch: _finger(e.index, main.input._to_local(e.position) - position, e.pressed)
	elif e is InputEventScreenDrag: _slide(e.index, main.input._to_local(e.position) - position)
	elif e is InputEventMouseMotion: _slide(-1, main.input._to_local(e.position) - position)
	elif e is InputEventMouseButton:
		var q: Vector2 = main.input._to_local(e.position) - position
		if e.button_index == MOUSE_BUTTON_LEFT: _finger(-1, q, e.pressed)

func _finger(i: int, q: Vector2, on: bool) -> void:
	if on:
		if not Rect2(Vector2.ZERO, size).has_point(q):
			if open and _shut <= 0.0: toggle(false)
			return
		_moved = not _hold.is_empty() # 두 손가락은 키우기다
		if _hold.is_empty(): _from = q
		_hold[i] = q
	elif _hold.erase(i) and not _moved and _hold.is_empty() and Rect2(Vector2.ZERO, size).has_point(q): _tap(q)

func _slide(i: int, q: Vector2) -> void:
	if not _hold.has(i): return
	var was: Vector2 = _hold[i]
	if not _moved and q.distance_to(_from) < SLOP: return
	if not _moved: was = q # 누르기로 보던 만큼은 건너뛰지 않는다
	_moved = true
	_hold[i] = q
	if not open or _shut > 0.0: return
	if _hold.size() == 1: pan -= ((q - was) / px).rotated(-turn)
	elif _hold.size() == 2:
		for j in _hold:
			if j != i and (_hold[j] as Vector2).distance_to(was) > 15.0:
				zoom = clampf(zoom * (_hold[j] as Vector2).distance_to(q) / (_hold[j] as Vector2).distance_to(was), 0.4, 3.0)
