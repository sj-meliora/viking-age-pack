class_name InteractUI
extends Control
# 상호 작용의 화면 (#67). 사용자가 고른 방식 "바"다: 가까이 간 것의 이름과 할 일을 엄지 옆에 함께 띄우고, 풍경 위에는 아무것도 띄우지 않는다.
# 할 일은 둘까지다. 자주 하는 첫째 일을 아래에, 둘째 일을 그 위에 쌓는다. (모양과 수치는 Claude가 정한 결정이다)
# - 손을 뗄 때 실행한다. 잘못 눌렀으면 밖으로 끌어 그만둔다. 누르고 있는 사이에 할 일이 바뀌면 실행하지 않는다.
# - Godot의 Button은 첫 손가락의 터치만 듣는다. 조이스틱을 민 채 다른 손가락으로 눌러도 되도록 터치를 직접 받는다.

signal chosen(i: int)

const MM := 9.7          # 버튼의 높이(mm). 안드로이드의 기준 48dp(7.6 mm)와 게임 접근성 지침 9.6 mm보다 크다
const UNITS_MM := 10.36  # 화면의 높이가 720일 때 1 mm의 단위 수 (6.7인치 폰). 기기의 dpi를 모를 때 쓴다
const EDGE := 60.0       # 화면의 옆 가장자리에서 띄우는 거리
const GAP := 14.0
const FADE := 0.16       # 나타나고 사라지는 시간(초)
const SLOP := 18.0       # 손가락이 버튼 밖으로 이만큼 나가도 누른 것으로 친다

var input: PlayerInput
var pads: Array[Control] = []  # 버튼의 자리. 여기서 시작한 터치는 카메라를 돌리지 않는다
var text := ["", ""]           # 지금 할 수 있는 일
var shown := ["", ""]          # 그려진 글 (사라지는 동안에는 앞의 글이 남는다)
var name_shown := ""
var alpha := [0.0, 0.0]
var press_i := -1              # 눌린 버튼
var press_id := -2             # 누른 손가락 (마우스는 -1)
var press_text := ""
var press_in := false
var u := 98.0                  # 버튼의 높이(단위)

func setup(i: PlayerInput) -> void:
	input = i
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	for k in 2:
		var c := Control.new()
		c.mouse_filter = Control.MOUSE_FILTER_IGNORE
		c.visible = false
		add_child(c)
		pads.append(c)
		input.blockers.append(c)

# 1 mm의 단위 수. 태블릿에서는 버튼이 화면에 견주어 작아지고, 실제 크기는 폰과 같다
func _mm() -> float:
	var k := UNITS_MM * size.y / 720.0
	if OS.has_feature("mobile"):
		var dpi := DisplayServer.screen_get_dpi()
		var px := float(get_window().size.y)
		if dpi > 100 and px > 0.0: k = size.y / (px / dpi * 25.4)
	return clampf(k, 4.2, 12.5)

func update(dt: float, title: String, l: Array) -> void:
	text = l
	var mm := _mm()
	u = maxf(MM * mm, 62.0)
	var tall := size.y / mm # 화면의 높이(mm)
	# 폰에서는 아래쪽 버튼의 가운데를 화면 아래 18%에, 태블릿에서는 조이스틱과 같은 높이(30%)에 둔다
	var y := size.y * (1.0 - lerpf(0.18, 0.30, smoothstep(85.0, 130.0, tall)))
	var f := _font_size()
	for i in 2:
		var on: bool = l[i] != ""
		if on:
			if shown[i] != "" and shown[i] != l[i]: alpha[i] = minf(alpha[i], 0.35) # 할 일이 바뀐 것을 눈치채게 한다
			shown[i] = l[i]
		alpha[i] = move_toward(alpha[i], 1.0 if on else 0.0, dt / FADE)
		if alpha[i] <= 0.0: shown[i] = ""
		var c := pads[i]
		c.visible = on
		var w := maxf(u * 2.3, get_theme_default_font().get_string_size(shown[i], HORIZONTAL_ALIGNMENT_LEFT, -1, f).x + u * 0.9)
		c.size = Vector2(w, u)
		c.position = Vector2(EDGE if input.swapped else size.x - EDGE - w, y - u * 0.5 - i * (u + GAP))
	if title != "" and (text[0] != "" or text[1] != ""): name_shown = title
	elif text[0] != "" or text[1] != "": name_shown = ""
	if press_i >= 0 and text[press_i] != press_text: press_i = -1
	queue_redraw()

func _font_size() -> int:
	return int(u * 0.36)

func _hit(q: Vector2, slop := 0.0) -> int:
	for i in 2:
		if pads[i].visible and Rect2(pads[i].position, pads[i].size).grow(slop).has_point(q): return i
	return -1

func _down(id: int, q: Vector2) -> void:
	var i := _hit(q)
	if i < 0 or press_i >= 0 or not is_visible_in_tree(): return
	press_i = i
	press_id = id
	press_text = text[i]
	press_in = true

func _move(id: int, q: Vector2) -> void:
	if press_i >= 0 and id == press_id: press_in = _hit(q, SLOP) == press_i

func _up(id: int, q: Vector2) -> void:
	if press_i < 0 or id != press_id: return
	_move(id, q)
	var i := press_i
	press_i = -1
	press_id = -2
	if press_in and text[i] == press_text: chosen.emit(i)

func _input(e: InputEvent) -> void:
	if e is InputEventScreenTouch:
		var q := input._to_local(e.position)
		if e.pressed: _down(e.index, q)
		else: _up(e.index, q)
	elif e is InputEventScreenDrag: _move(e.index, input._to_local(e.position))
	elif e is InputEventMouse and e.device != InputEvent.DEVICE_ID_EMULATION: # 터치에서 만들어 낸 마우스는 두 번 세지 않는다
		var q := input._to_local(e.position)
		if e is InputEventMouseMotion: _move(-1, q)
		elif e is InputEventMouseButton and e.button_index == MOUSE_BUTTON_LEFT:
			if e.pressed: _down(-1, q)
			else: _up(-1, q)

func _draw() -> void:
	var font := get_theme_default_font()
	var top := -1
	for i in 2:
		if alpha[i] <= 0.0 or shown[i] == "": continue
		if text[i] != "" or top < 0: top = i
		var a: float = smoothstep(0.0, 1.0, alpha[i])
		var r := Rect2(pads[i].position, pads[i].size)
		var hot := press_i == i and press_in
		var s := StyleBoxFlat.new()
		s.set_corner_radius_all(int(u * 0.5))
		s.corner_detail = 12
		s.bg_color = Color(0.92, 0.90, 0.84, 0.88 * a) if hot else Color(0.09, 0.09, 0.08, (0.66 if i == 0 else 0.54) * a)
		s.border_color = Color(1, 1, 1, (0.9 if i == 0 else 0.55) * a)
		s.set_border_width_all(3 if i == 0 else 2)
		draw_style_box(s, r)
		var f := _font_size()
		var w := font.get_string_size(shown[i], HORIZONTAL_ALIGNMENT_LEFT, -1, f).x
		var base := r.position.y + r.size.y * 0.5 + (font.get_ascent(f) - font.get_descent(f)) * 0.5
		draw_string(font, Vector2(r.get_center().x - w * 0.5, base), shown[i], HORIZONTAL_ALIGNMENT_LEFT, -1, f, Color(0.1, 0.1, 0.09, a) if hot else Color(1, 1, 1, a))
	if top < 0 or name_shown == "": return
	# 이름: 가장 위의 버튼 위에. 눈 쌓인 겨울에도 읽히게 옅은 바탕을 깐다
	var fn := int(u * 0.31)
	var c := pads[top]
	var a2: float = smoothstep(0.0, 1.0, maxf(alpha[0], alpha[1]))
	var wn := font.get_string_size(name_shown, HORIZONTAL_ALIGNMENT_LEFT, -1, fn).x
	var at := Vector2(pads[0].position.x + pads[0].size.x * 0.5 - wn * 0.5, c.position.y - u * 0.24)
	var plate := StyleBoxFlat.new()
	plate.set_corner_radius_all(int(fn * 0.45))
	plate.bg_color = Color(0.09, 0.09, 0.08, 0.5 * a2)
	draw_style_box(plate, Rect2(at.x - fn * 0.5, at.y - font.get_ascent(fn) - fn * 0.02, wn + fn, font.get_height(fn) + fn * 0.04))
	draw_string(font, at, name_shown, HORIZONTAL_ALIGNMENT_LEFT, -1, fn, Color(1.0, 0.94, 0.79, a2))
