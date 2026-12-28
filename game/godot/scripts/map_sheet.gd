class_name MapSheet
extends Control
# 확대 지도 (#93). 미니맵을 누르면 화면 가운데에 사각형 지도가 펼쳐진다 (사용자가 정함, 2026-12-29).
# - 땅의 표시자나 아무 자리를 누르면 그곳으로 간다. 붉은 밀랍 도장은 다른 맵으로 나가는 곳이고, 맵마다 하나다.
#   누르면 어디로 갈지 고른다: 농장은 선착장에서 원해와 대도시, 원해는 뱃길에서 집과 대도시 (사용자가 정함).
# - 가장자리의 초록 도장은 배 바꾸기와 둘러보기다. 원해의 메뉴를 지도의 도장이 대신한다 (사용자가 정함).
# - 테두리는 맵마다 다르다 (사용자가 정함): 원해는 낡은 양피지에 미니맵과 같은 색의 정사각형 지도, 농장은 꼰 무늬를 새긴 나무 틀, 대도시는 금박을 입힌 가죽. pipeline/ui/map_art.py가 그린다.
# - 끌면 옮기고 두 손가락으로 키운다. 지도의 바깥을 누르면 닫힌다. 위쪽이 언제나 북쪽이다.
# (모양과 수치는 Claude가 정한 결정이다)

const FRAME := {"sea": "frame-sea", "farm": "frame-farm", "town": "frame-town", "raid": "frame-town"}
const INK := Color(0.24, 0.15, 0.09)
const RED := Color(0.80, 0.20, 0.13)
const SLOP := 14.0
const NO := ["아니요", null]
const CITY := ["대도시", "아직은 갈 수 없는 지역이에요."] # 갈 수 없는 곳은 할 일 대신 알릴 말을 적는다. 맵을 만들면 할 일로 바꾼다
const FARM_WIDE := 140.0 # 농장에서 처음 보이는 너비(m). 동서 230 m를 다 넣으면 표시자가 겹쳐서, 내 둘레만 보이고 끌어서 옮긴다
const SPOT := 44.0  # 표시자의 지름
const SEAL := 80.0  # 가장자리의 도장의 지름
const GATE := 70.0  # 다른 맵으로 나가는 도장의 지름

var main
var sheet := Vector2(712, 680) # 종이의 크기 (map-art.json의 frames)
var paper := Control.new()
var view := Control.new()  # 지도가 보이는 창
var frame := TextureRect.new()
var top := Control.new()   # 테두리 위에 놓는 도장
var ask := PanelContainer.new()
var ask_text := Label.new()
var ask_row := HBoxContainer.new()
var picks := [] # 묻는 창의 버튼들
var art := {}
var icons: Texture2D
var place := ""
var image: Texture2D
var box := Rect2()
var mid := Vector2.ZERO
var k := 1.0
var spots := []            # 눌러 갈 곳 (places.gd)
var seals := []            # {icon, edge(창의 자리 0~1), text, run}
var here := Vector2.ZERO
var yaw := 0.0
var way := PackedVector2Array()
var _hold := {}
var _from := Vector2.ZERO
var _moved := false
var _shut := 0.0
var _rim := PackedVector2Array()
var _tw: Tween

func setup(m) -> void:
	main = m
	mouse_filter = MOUSE_FILTER_STOP
	set_anchors_and_offsets_preset(PRESET_FULL_RECT)
	art = JSON.parse_string(FileAccess.get_file_as_string("res://data/map-art.json"))
	add_child(paper)
	view.clip_contents = true
	view.texture_filter = TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	view.draw.connect(_draw_view)
	frame.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	top.draw.connect(_draw_top)
	for c: Control in [paper, view, frame, top]:
		c.mouse_filter = MOUSE_FILTER_IGNORE
		if c != view: c.texture_filter = TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
		if c != paper: paper.add_child(c)
	# 묻는 창
	var s := StyleBoxFlat.new()
	s.bg_color = Color(0.93, 0.85, 0.69)
	s.border_color = INK
	s.set_border_width_all(3)
	s.set_corner_radius_all(8)
	s.set_content_margin_all(24)
	s.shadow_color = Color(0, 0, 0, 0.4)
	s.shadow_size = 14
	ask.add_theme_stylebox_override("panel", s)
	paper.add_child(ask)
	var col := VBoxContainer.new()
	col.add_theme_constant_override("separation", 22)
	ask.add_child(col)
	ask_text.add_theme_font_size_override("font_size", 30)
	ask_text.add_theme_color_override("font_color", INK)
	ask_text.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	col.add_child(ask_text)
	ask_row.alignment = BoxContainer.ALIGNMENT_CENTER
	ask_row.add_theme_constant_override("separation", 18)
	col.add_child(ask_row)
	ask.visible = false
	main.input.blockers.append(self)
	visible = false

func _choice(text: String, back: Color, ink: Color, cb: Callable) -> Button:
	var b: Button = main._button(ask_row, text, cb)
	b.custom_minimum_size = Vector2(170, 72)
	b.add_theme_font_size_override("font_size", 28)
	for n in ["normal", "hover", "pressed"]:
		var s := StyleBoxFlat.new()
		s.bg_color = back.darkened(0.15) if n == "pressed" else back
		s.border_color = INK
		s.set_border_width_all(2)
		s.set_corner_radius_all(8)
		b.add_theme_stylebox_override(n, s)
	for c in ["font_color", "font_hover_color", "font_pressed_color"]: b.add_theme_color_override(c, ink)
	return b

# ---------------------------------------------------------------- 열고 닫기

func toggle(on: bool) -> void:
	_shut = 0.0
	_hold.clear()
	ask.visible = false
	if on == visible: return
	if on and _busy(): return
	visible = on
	main.act_ui.visible = not on # 지도 밑에 깔린 버튼이 눌리지 않게 한다
	if not on: return
	main.hush() # 안내 글이 도장을 가리지 않게 한다
	place = main.minimap.place()
	_cut(str(FRAME.get(place, "frame-farm")))
	icons = load("res://assets/ui/map-icons.png")
	if place == "sea":
		var c: Dictionary = art.sea
		image = load("res://assets/ui/sea-chart.png")
		box = Rect2(float(c.x0), float(c.z0), float(c.w), float(c.h))
		_look(box.get_center(), box.size.x)
		if _rim.is_empty(): _round()
		var ship := not RaidShip.on()
		var g: Array = main.sea.info.range
		seals = [
			{"icon": "sail", "at": Vector2(float(g[0]) + float(g[2]) - 35.0, float(g[1])), "text": "어디로 갈까요?", "to": [["집", main.ride.go_home], CITY]}, # 뭍은 동쪽에 있다
			{"icon": "ship" if ship else "boat", "edge": Vector2(0.5, 1.0), "text": "레이드 배로 갈아탈까요?" if ship else "낚싯배로 갈아탈까요?", "to": [["네", main.ride.swap], NO]},
			{"icon": "tour", "edge": Vector2(0.0, 0.72), "text": "어장을 한 바퀴 둘러볼까요?", "to": [["네", main.ride.auto.wander], NO]},
		]
	else:
		var c: Dictionary = main.minimap._farm
		image = load("res://assets/terrain/home-map%s.png" % ("-winter" if main.world.season == "winter" else ""))
		box = Rect2(float(c.x0), float(c.z0), float(c.w), float(c.h))
		_look(Vector2(clampf(main.follow.x, 20.0, 125.0), -14.0), FARM_WIDE) # 마당에 있으면 마당 전체와 다리, 밭에 있으면 밭이 보인다
		main.walker.prepare()
		seals = [{"icon": "sail", "at": Vector2(7.0, 38.0), "text": "어디로 갈까요?", "to": [["원해", _set_sail], CITY]}] # 선착장
	_fit()
	modulate.a = 0.0
	paper.scale = _scale() * (Vector2(0.12, 1.0) if place == "sea" else Vector2(0.9, 0.9)) # 항해 지도는 양옆으로 펼쳐진다
	if _tw: _tw.kill()
	_tw = create_tween().set_parallel()
	_tw.tween_property(self, "modulate:a", 1.0, 0.12)
	_tw.tween_property(paper, "scale", _scale(), 0.28 if place == "sea" else 0.16).set_ease(Tween.EASE_OUT).set_trans(Tween.TRANS_CUBIC)

# 어장의 끝: 점선이 고르도록 같은 거리(35 m)마다 점을 둔다
func _round() -> void:
	var last: Vector2 = main.sea.rim(0.0)
	_rim.append(last)
	for i in range(1, 2881):
		var q: Vector2 = main.sea.rim(TAU * i / 2880.0)
		if q.distance_to(last) >= 35.0:
			_rim.append(q)
			last = q

# 테두리의 그림에 맞춰 종이와 창의 크기를 정한다
func _cut(f: String) -> void:
	frame.texture = load("res://assets/ui/%s.png" % f)
	var g: Dictionary = art.frames[f.trim_prefix("frame-")]
	sheet = Vector2(g.size[0], g.size[1]) * 0.5
	view.position = Vector2(g.window[0], g.window[1]) * 0.5
	view.size = Vector2(g.window[2], g.window[3]) * 0.5
	for c: Control in [paper, frame, top]: c.size = sheet
	paper.pivot_offset = sheet * 0.5

func _scale() -> Vector2:
	return Vector2.ONE * minf(size.y * 0.965 / sheet.y, size.x * 0.94 / sheet.x)

func _fit() -> void:
	paper.position = (size - sheet) * 0.5

func _busy() -> bool:
	return main.use.busy() or main.talk.busy() or not main.ride.phase in ["", "go"] or (main.bench != null and main.bench.running)

# 걸어가지 않고 바로 나간다 (사용자가 정함)
func _set_sail() -> void:
	main.walker.stop()
	main.ride.start()

func step(dt: float) -> void:
	if not visible: return
	if _shut > 0.0:
		_shut -= dt
		if _shut <= 0.0: toggle(false)
	if _busy() or place != main.minimap.place():
		toggle(false)
		return
	here = main.ride.at if place == "sea" else main.follow
	yaw = main.ride.yaw if place == "sea" else main.hero.yaw
	if place == "sea":
		spots = Places.sea(main)
		var a: Autopilot = main.ride.auto
		way = PackedVector2Array([here]) if a.on else PackedVector2Array()
		if a.on: way.append_array(a.path.slice(a._i + 1))
	else:
		if spots.is_empty() or not spots[0].has("farm"): spots = Places.farm(main)
		way = main.walker.line()
	paper.modulate = Color.WHITE.lerp(Color(0.62, 0.60, 0.66), 1.0 - smoothstep(0.1, 0.7, main.world.day_k)) # 밤에는 눈부시지 않게 한다
	queue_redraw()
	view.queue_redraw()
	top.queue_redraw()

# ---------------------------------------------------------------- 자리

func _look(p: Vector2, wide: float) -> void:
	k = view.size.x / wide
	mid = p
	_keep()

func _keep() -> void:
	var least := maxf(view.size.x / box.size.x, view.size.y / box.size.y)
	k = clampf(k, least, least * 6.0)
	var half := view.size * 0.5 / k
	mid = mid.clamp(box.position + half, box.end - half)

func at(p: Vector2) -> Vector2:
	return view.size * 0.5 + (p - mid) * k

func world_at(q: Vector2) -> Vector2:
	return mid + (q - view.size * 0.5) / k

func _pos(s: Dictionary) -> Vector2:
	return s.follow.pos if s.has("follow") else s.at

func seal_at(s: Dictionary) -> Vector2: # 종이의 자리. 땅에 놓인 것(at)은 지도와 함께 움직인다
	return view.position + (at(s.at) if s.has("at") else s.edge * view.size)

# ---------------------------------------------------------------- 누르기

func _gui_input(e: InputEvent) -> void:
	accept_event()
	if e is InputEventMouse and e.device == InputEvent.DEVICE_ID_EMULATION: return
	if e is InputEventScreenTouch: _finger(e.index, e.position, e.pressed)
	elif e is InputEventScreenDrag: _slide(e.index, e.position)
	elif e is InputEventMouseMotion: _slide(-1, e.position)
	elif e is InputEventMouseButton:
		if e.button_index == MOUSE_BUTTON_LEFT: _finger(-1, e.position, e.pressed)
		elif e.pressed and e.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]: _zoom(1.15 if e.button_index == MOUSE_BUTTON_WHEEL_UP else 1.0 / 1.15, _on_paper(e.position) - view.position)

func _on_paper(p: Vector2) -> Vector2:
	return paper.get_transform().affine_inverse() * p

func _finger(i: int, p: Vector2, on: bool) -> void:
	var q := _on_paper(p)
	if on:
		_moved = not _hold.is_empty() # 두 손가락은 키우기다
		if _hold.is_empty(): _from = q
		_hold[i] = q
	elif _hold.erase(i) and not _moved and _hold.is_empty(): _tap(q)

func _slide(i: int, p: Vector2) -> void:
	if not _hold.has(i): return
	var q := _on_paper(p)
	var was: Vector2 = _hold[i]
	if not _moved and q.distance_to(_from) < SLOP: return
	if not _moved: was = q # 누르기로 보던 만큼은 건너뛰지 않는다
	_moved = true
	_hold[i] = q
	if ask.visible: return
	if _hold.size() == 1:
		mid -= (q - was) / k
		_keep()
	elif _hold.size() == 2:
		for j in _hold:
			var o: Vector2 = _hold[j]
			if j != i and o.distance_to(was) > 20.0: _zoom(o.distance_to(q) / o.distance_to(was), (o + q) * 0.5 - view.position)

func _zoom(f: float, q: Vector2) -> void:
	var w := world_at(q)
	k *= f
	_keep()
	mid = w - (q - view.size * 0.5) / k
	_keep()

func _tap(q: Vector2) -> void:
	if ask.visible: # 묻는 창의 바깥을 누르면 그만둔다
		if not Rect2(ask.position, ask.size).has_point(q): _close_ask()
		return
	if _shut > 0.0: return
	for s in seals:
		if s.has("at") and not Rect2(view.position, view.size).grow(10.0).has_point(q): continue
		if seal_at(s).distance_to(q) < (GATE if s.has("at") else SEAL) * 0.6:
			_question(s)
			return
	if not Rect2(Vector2.ZERO, sheet).has_point(q):
		toggle(false)
		return
	if not Rect2(view.position, view.size).has_point(q): return
	q -= view.position
	var best := {}
	var d := SPOT * 0.75
	for s in spots:
		var e := at(_pos(s)).distance_to(q)
		if e < d - (0.0 if s.has("follow") or not best.has("follow") else 8.0): # 겹쳐 있으면 위에 보이는 사람이 먼저다
			d = e
			best = s
	if place == "sea":
		if not main.ride.auto.go(best.get("at", world_at(q))):
			main.show_toast("그곳에는 배로 갈 수 없어요.")
			return
	elif best.is_empty(): main.walker.go({"at": world_at(q)})
	elif best.has("follow"): main.walker.go({"follow": best.follow})
	else: main.walker.go({"at": best.get("go", best.at), "look": best.get("look", best.at)})
	if not best.is_empty(): main.show_toast(best.name)
	_shut = 1.0 # 그어진 길을 한 번 보여 주고 닫는다

func _question(s: Dictionary) -> void:
	_say(s.text, s.to)

# 묻는 창. to는 [버튼의 글, 할 일]의 목록이다. 할 일이 글이면 그 글을 알리고, 없으면 닫는다
func _say(text: String, to: Array) -> void:
	for b in picks: b.queue_free()
	picks.clear()
	ask_text.text = text
	for t in to:
		var calm: bool = t[1] == null
		picks.append(_choice(t[0], Color(0.84, 0.74, 0.56) if calm else RED, INK if calm else Color(1, 0.95, 0.86), _answer.bind(t[1])))
	for b in ask_row.get_children(): b.visible = b in picks # 지워질 버튼이 자리를 차지하지 않게 한다
	ask.visible = true
	ask.reset_size()
	ask.position = (sheet - ask.size) * 0.5

func _close_ask() -> void:
	ask.visible = false

func _answer(run) -> void:
	_close_ask()
	if run is String: _say(run, [["확인", null]])
	elif run is Callable:
		toggle(false)
		run.call()

# ---------------------------------------------------------------- 그리기

func _draw() -> void:
	draw_rect(Rect2(Vector2.ZERO, size), Color(0, 0, 0, 0.34))

func _icon(on: Control, icon: String, p: Vector2, d: float) -> void:
	var i: int = art.icons.find(icon)
	if i < 0: i = art.icons.find("pin")
	on.draw_texture_rect_region(icons, Rect2(p - Vector2.ONE * d * 0.5, Vector2.ONE * d), Rect2((i % 8) * 128, int(i / 8.0) * 128, 128, 128))

func _dashed(l: PackedVector2Array, col: Color, w: float, dash: float) -> void:
	for i in l.size() - 1: view.draw_dashed_line(l[i], l[i + 1], col, w, dash, true, true)

func _draw_view() -> void:
	if image == null: return
	view.draw_texture_rect(image, Rect2(at(box.position), box.size * k), false)
	if place == "sea":
		var l := PackedVector2Array()
		for q in _rim: l.append(at(q))
		for i in range(0, l.size() - 1, 2): view.draw_line(l[i], l[i + 1], Color(1.0, 0.84, 0.36, 0.95), 2.5, true) # 어장의 끝
		for i in main.sea.flock.sites.size():
			var b: Array = main.sea.flock.sites[i]
			if main.sea.flock.found[i]: view.draw_arc(at(Vector2(b[0], b[1])), float(b[2]) * k, 0.0, TAU, 48, Color(1, 1, 1, 0.9), 2.0, true)
	if way.size() > 1:
		var l := PackedVector2Array()
		for q in way: l.append(at(q))
		view.draw_polyline(l, Color(1, 0.97, 0.9, 0.9), 6.0, true)
		_dashed(l, RED, 3.5, 11.0)
		var e := l[-1] # 갈 곳에는 가위표를 친다
		for s in [Vector2(9, 9), Vector2(9, -9)]:
			view.draw_line(e - s, e + s, Color(1, 0.97, 0.9), 8.0, true)
			view.draw_line(e - s, e + s, RED, 4.5, true)
	for people in [false, true]: # 사람은 장소의 위에 그린다
		for s in spots: if s.has("follow") == people: _icon(view, s.get("icon", "pin"), at(_pos(s)), SPOT)
	for s in seals: if s.has("at"): _icon(view, s.icon, at(s.at), GATE)
	var p := at(here)
	var f := Vector2(sin(yaw), cos(yaw))
	var n := f.orthogonal()
	var arrow := PackedVector2Array([p + f * 17.0, p - f * 12.0 + n * 12.0, p - f * 6.0, p - f * 12.0 - n * 12.0])
	view.draw_colored_polygon(arrow, RED)
	arrow.append(arrow[0])
	view.draw_polyline(arrow, Color.WHITE, 2.5, true)

func _draw_top() -> void:
	for s in seals: if s.has("edge"): _icon(top, s.icon, seal_at(s), SEAL)
	if place == "sea": # 높이 자료의 사용 조건 (CC BY 4.0). 지도 여백의 글씨처럼 적는다
		top.draw_string(get_theme_default_font(), Vector2(view.position.x + 24.0, view.position.y + view.size.y + 27.0), "© Kartverket, CC BY 4.0", HORIZONTAL_ALIGNMENT_LEFT, 270, 11, Color(INK, 0.75))
