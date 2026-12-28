class_name MapView
extends Control
# 큰 지도 (#93): 원해의 메뉴(sea_menu.gd)와 걸어 다니는 맵(land_map.gd)이 함께 쓴다. 끌어서 옮기고, 두 손가락으로 키우고, 누르면 그 자리나 물건을
# 알린다. 위쪽이 언제나 북쪽이다. (모양과 수치는 Claude가 정한 결정이다)

signal picked(p: Vector2, spot: Dictionary) # 누른 자리(세계의 x, z)와 물건. 물건이 아니면 비어 있다

const INK := Color(0.10, 0.10, 0.09)
const RED := Color(0.89, 0.31, 0.18)
const GOLD := Color(1.0, 0.84, 0.36)
const SLOP := 14.0 # 손가락이 이만큼 움직이면 누른 것이 아니라 끈 것이다

var main
var image: Texture2D
var box := Rect2()       # 그림이 덮는 범위 (세계)
var mid := Vector2.ZERO  # 가운데의 자리
var k := 1.0             # 1 m의 화면 단위
var spots := []          # {name, at, follow, kind}. kind가 "town"이면 언제나 이름을 적고, "ring"이면 r(m)의 동그라미를 그린다
var lines: Callable      # 맵마다 다른 선을 그린다
var here := Vector2.ZERO
var yaw := 0.0
var way := PackedVector2Array() # 갈 길
var _hold := {}          # 손가락 -> 자리
var _from := Vector2.ZERO
var _moved := false
var _boxes := []         # [이름을 적은 자리, 물건]

func _init() -> void:
	clip_contents = true
	mouse_filter = MOUSE_FILTER_STOP
	texture_filter = TEXTURE_FILTER_LINEAR_WITH_MIPMAPS

func show_all() -> void:
	k = maxf(size.x / box.size.x, size.y / box.size.y)
	mid = box.get_center()
	_keep()

func look_at_place(p: Vector2, wide: float) -> void:
	k = size.x / wide
	mid = p
	_keep()

func _keep() -> void:
	if size.x < 1.0 or box.size.x < 1.0: return
	k = clampf(k, maxf(size.x / box.size.x, size.y / box.size.y), 9.0)
	var half := size * 0.5 / k
	mid = mid.clamp(box.position + half, box.end - half)

func at(p: Vector2) -> Vector2:
	return size * 0.5 + (p - mid) * k

func world_at(q: Vector2) -> Vector2:
	return mid + (q - size * 0.5) / k

func _pos(s: Dictionary) -> Vector2:
	return s.follow.pos if s.has("follow") else s.at

func hit(q: Vector2) -> Dictionary:
	var best := {}
	var d := 30.0 # 손가락의 굵기만큼 너그럽게 고른다
	for s in spots:
		var e := maxf(at(_pos(s)).distance_to(q) - (float(s.get("r", 0.0)) * k if s.get("kind", "") == "ring" else 0.0), 0.0)
		if e < d:
			d = e
			best = s
	if not best.is_empty(): return best
	for b in _boxes: if (b[0] as Rect2).has_point(q): return b[1]
	return {}

# 터치와 마우스가 함께 들어온다(터치에서 만들어 낸 마우스는 버린다)
func _gui_input(e: InputEvent) -> void:
	accept_event()
	if e is InputEventMouse and e.device == InputEvent.DEVICE_ID_EMULATION: return
	if e is InputEventScreenTouch: _finger(e.index, e.position, e.pressed)
	elif e is InputEventScreenDrag: _slide(e.index, e.position)
	elif e is InputEventMouseButton:
		if e.button_index == MOUSE_BUTTON_LEFT: _finger(-1, e.position, e.pressed)
		elif e.pressed and e.button_index in [MOUSE_BUTTON_WHEEL_UP, MOUSE_BUTTON_WHEEL_DOWN]: _zoom(1.15 if e.button_index == MOUSE_BUTTON_WHEEL_UP else 1.0 / 1.15, e.position)
	elif e is InputEventMouseMotion: _slide(-1, e.position)

func _finger(i: int, p: Vector2, on: bool) -> void:
	if on:
		if _hold.is_empty():
			_from = p
			_moved = false
		else: _moved = true # 두 손가락은 키우기다
		_hold[i] = p
		return
	if not _hold.erase(i) or _moved or not _hold.is_empty(): return
	picked.emit(world_at(p), hit(p))

func _slide(i: int, p: Vector2) -> void:
	if not _hold.has(i): return
	var was: Vector2 = _hold[i]
	if _hold.size() == 1:
		if not _moved and p.distance_to(_from) < SLOP: return
		if not _moved: was = p # 누르기로 보던 만큼은 건너뛰지 않는다
		_moved = true
		mid -= (p - was) / k
		_keep()
	elif _hold.size() == 2:
		for j in _hold:
			if j == i: continue
			var o: Vector2 = _hold[j]
			if o.distance_to(was) > 20.0: _zoom(o.distance_to(p) / o.distance_to(was), (o + p) * 0.5)
	_hold[i] = p
	queue_redraw()

func _zoom(f: float, p: Vector2) -> void:
	var w := world_at(p)
	k *= f
	_keep()
	mid = w - (p - size * 0.5) / k
	_keep()
	queue_redraw()

func _dot(p: Vector2, r: float, col: Color, edge: Color) -> void:
	draw_circle(p, r + 1.5, edge, true, -1.0, true)
	draw_circle(p, r, col, true, -1.0, true)

func _draw() -> void:
	if image == null: return
	draw_texture_rect(image, Rect2(at(box.position), box.size * k), false)
	if lines.is_valid(): lines.call(self)
	if way.size() > 1:
		var l := PackedVector2Array()
		for q in way: l.append(at(q))
		draw_polyline(l, INK, 6.0, true)
		draw_polyline(l, Color.WHITE, 3.0, true)
		_dot(l[-1], 6.5, GOLD, INK)
	# 이름은 겹치지 않는 것만 적는다. 앞에 있는 것이 먼저다. 키우면 나머지도 보인다
	_boxes.clear()
	var font := get_theme_default_font()
	var fs := 21
	var seen := [] # [화면의 자리, 물건]
	for s in spots:
		var q := at(_pos(s))
		if not Rect2(Vector2.ZERO, size).grow(-4.0).has_point(q): continue
		seen.append([q, s])
		if s.get("kind", "") == "ring": draw_arc(q, float(s.r) * k, 0.0, TAU, 48, Color(1, 1, 1, 0.9), 2.5, true)
		else: _dot(q, 6.0 if s.has("follow") else 5.0, GOLD if s.has("follow") else Color.WHITE, INK)
	for e in seen:
		var q: Vector2 = e[0]
		var s: Dictionary = e[1]
		var wide := font.get_string_size(s.name, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x + 10.0
		for o in [Vector2(-wide * 0.5, 9.0), Vector2(-wide * 0.5, -35.0), Vector2(9.0, -13.0), Vector2(-wide - 9.0, -13.0)]: # 아래, 위, 오른쪽, 왼쪽
			var r := Rect2(q + o, Vector2(wide, 26.0))
			if not Rect2(Vector2.ZERO, size).grow(-3.0).encloses(r): continue
			if _boxes.any(func(b): return (b[0] as Rect2).intersects(r)) or seen.any(func(b): return r.grow(4.0).has_point(b[0])): continue
			_boxes.append([r, s])
			var base := r.position + Vector2(5.0, 20.0)
			draw_string_outline(font, base, s.name, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, 6, Color(INK, 0.85))
			draw_string(font, base, s.name, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, Color.WHITE)
			break
	var p := at(here)
	var f := Vector2(sin(yaw), cos(yaw))
	var n := f.orthogonal()
	var arrow := PackedVector2Array([p + f * 15.0, p - f * 11.0 + n * 11.0, p - f * 5.5, p - f * 11.0 - n * 11.0])
	draw_colored_polygon(arrow, RED)
	arrow.append(arrow[0])
	draw_polyline(arrow, Color.WHITE, 2.5, true)

# 미니맵의 자리에서 커지며 열린다. 그쪽 귀퉁이에 붙인다
static func pop(m, panel: Control, y := 18.0) -> void:
	var right: bool = m.minimap.pick.side == "right"
	panel.reset_size()
	panel.pivot_offset = Vector2(panel.size.x if right else 0.0, 0.0)
	panel.position = Vector2(m.ui_root.size.x - 124.0 - panel.size.x if right else 18.0, y)
	panel.scale = Vector2.ONE * 0.3
	panel.modulate.a = 0.0
	var tw: Tween = m.create_tween().set_parallel()
	tw.tween_property(panel, "scale", Vector2.ONE, 0.18).set_ease(Tween.EASE_OUT).set_trans(Tween.TRANS_CUBIC)
	tw.tween_property(panel, "modulate:a", 1.0, 0.12)
