class_name Subtitle
extends Control
# 말 걸기의 자막 (#84). 말하는 사람과 대사를 보이고, 화면을 짧게 누른 것을 알린다.
# 화면 위의 다른 글과 같은 층에 있어서 "사진"을 찍을 때 함께 숨는다. (모양과 수치는 Claude가 정한 결정이다)
# 자리의 후보는 셋이다. 사용자가 고르면 나머지를 지운다
#   low:  아래 가운데. 바탕 없이 글자에 어두운 테를 두른다
#   band: 아래 가운데. 화면의 아래를 옅게 어둡힌다
#   side: 얼굴의 옆, 버튼의 위

signal tapped

const MM := 3.4       # 글자의 크기(mm)
const NAME_MM := 2.5
const FADE := 0.16
const PAD := 26.0     # 조이스틱과 버튼에서 띄우는 거리
const TAP_MM := 2.0   # 손가락이 이보다 움직이면 카메라를 돌린 것으로 본다
const TAP_MS := 350   # 이보다 오래 누르면 쉬고 있는 손가락으로 본다

var ui: InteractUI
var input: PlayerInput
var spot := "band"
var want := {}        # 보일 줄 {name, text, hero}
var shown := {}       # 그려진 줄 (사라지는 동안 남는다)
var alpha := 0.0
var dim := 0.0        # band의 어두운 정도. 줄 사이에서 깜박이지 않게 천천히 바뀐다
var rows: PackedStringArray = []
var box := Rect2()    # 글이 놓인 자리
var fingers := {}     # 눌린 손가락 -> {at, ms, ok}

func setup(i: PlayerInput, a: InteractUI) -> void:
	input = i
	ui = a
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)

func font_size() -> int:
	return int(clampf(MM * ui._mm(), 24.0, size.y * 0.055))

func update(dt: float, line: Dictionary, talking: bool) -> void:
	var was := [alpha, dim]
	want = line
	if not want.is_empty() and shown != want:
		shown = want
		alpha = 0.0
	alpha = move_toward(alpha, 0.0 if want.is_empty() else 1.0, dt / FADE)
	dim = move_toward(dim, 1.0 if talking else 0.0, dt / 0.4)
	if alpha <= 0.0 and want.is_empty(): shown = {}
	if not shown.is_empty(): _layout()
	if was != [alpha, dim] or alpha > 0.0: queue_redraw()

# 조이스틱과 버튼의 사이에서 글을 놓을 수 있는 자리 [왼쪽, 오른쪽]. 버튼이 있든 없든 같아서, 글이 옆으로 움직이지 않는다
func room() -> Vector2:
	var near := input.radius * 1.0 + (size.x - input.rest.x if input.swapped else input.rest.x) + PAD
	var far := InteractUI.EDGE + ui.u * 3.1 + PAD
	return Vector2(far, size.x - near) if input.swapped else Vector2(near, size.x - far)

# 낱말에서 줄을 바꾸고, 줄의 길이를 비슷하게 맞춘다
static func break_rows(font: Font, text: String, width: float, f: int) -> PackedStringArray:
	var out := _greedy(font, text, width, f)
	if out.size() < 2: return out
	if out.size() == 2: # 문장이 끝나는 자리에서 나눌 수 있으면 거기에서 나눈다
		for m in [". ", "? ", "! "]:
			var at := text.find(m)
			if at < 0: continue
			var two := PackedStringArray([text.left(at + 1), text.substr(at + 2)])
			if maxf(font.get_string_size(two[0], HORIZONTAL_ALIGNMENT_LEFT, -1, f).x, font.get_string_size(two[1], HORIZONTAL_ALIGNMENT_LEFT, -1, f).x) <= width: return two
	var lo := width * 0.4
	var hi := width
	for k in 7:
		var mid := (lo + hi) * 0.5
		if _greedy(font, text, mid, f).size() <= out.size(): hi = mid
		else: lo = mid
	return _greedy(font, text, hi, f)

static func _greedy(font: Font, text: String, width: float, f: int) -> PackedStringArray:
	var out := PackedStringArray()
	var row := ""
	for w in text.split(" ", false):
		var more := w if row == "" else row + " " + w
		if row != "" and font.get_string_size(more, HORIZONTAL_ALIGNMENT_LEFT, -1, f).x > width:
			out.append(row)
			row = w
		else: row = more
	out.append(row)
	return out

func _layout() -> void:
	var font := get_theme_default_font()
	var f := font_size()
	var r := room()
	if spot == "side":
		r = Vector2(ui.pads[0].position.x + ui.pads[0].size.x - size.x * 0.29, size.x - InteractUI.EDGE) if not input.swapped else Vector2(InteractUI.EDGE, InteractUI.EDGE + size.x * 0.29)
	rows = break_rows(font, shown.text, r.y - r.x, f)
	var wide := 0.0
	for q in rows: wide = maxf(wide, font.get_string_size(q, HORIZONTAL_ALIGNMENT_LEFT, -1, f).x)
	var tall := rows.size() * f * 1.34 + ui._mm() * NAME_MM * 1.5
	var mid := clampf(size.x * 0.5, r.x + wide * 0.5, maxf(r.y - wide * 0.5, r.x + wide * 0.5)) # 되도록 화면의 가운데에 둔다
	box = Rect2(mid - wide * 0.5, size.y * 0.955 - tall, wide, tall)
	if spot == "side": box.position = Vector2(r.x, size.y * 0.40 - tall * 0.5)

func _draw() -> void:
	if spot == "band" and dim > 0.0:
		var top := size.y * 0.66
		var c := Color(0.03, 0.03, 0.03, 0.0)
		var d := Color(0.03, 0.03, 0.03, 0.72 * smoothstep(0.0, 1.0, dim))
		draw_polygon([Vector2(0, top), Vector2(size.x, top), size, Vector2(0, size.y)], [c, c, d, d])
	if shown.is_empty() or alpha <= 0.0: return
	var font := get_theme_default_font()
	var a := smoothstep(0.0, 1.0, alpha)
	var f := font_size()
	var fn := int(ui._mm() * NAME_MM)
	var y := box.position.y + font.get_ascent(fn) * 0.95
	_row(font, shown.name, y, fn, Color(1.0, 0.86, 0.58, a) if not shown.hero else Color(0.74, 0.87, 1.0, a))
	y = box.position.y + fn * 1.5 + f * 0.98
	for q in rows:
		_row(font, q, y, f, Color(1, 1, 1, a))
		y += f * 1.34

func _row(font: Font, s: String, y: float, f: int, c: Color) -> void:
	var w := font.get_string_size(s, HORIZONTAL_ALIGNMENT_LEFT, -1, f).x
	var p := Vector2(box.position.x if spot == "side" else box.get_center().x - w * 0.5, y)
	# 어두운 테를 넓고 옅게, 좁고 짙게 두 번 두른다. 눈밭과 하늘에서도 글자의 가장자리가 보인다
	draw_string_outline(font, p, s, HORIZONTAL_ALIGNMENT_LEFT, -1, f, int(f * 0.42), Color(0.05, 0.05, 0.04, 0.30 * c.a))
	draw_string_outline(font, p, s, HORIZONTAL_ALIGNMENT_LEFT, -1, f, int(f * 0.20), Color(0.05, 0.05, 0.04, 0.80 * c.a))
	draw_string(font, p, s, HORIZONTAL_ALIGNMENT_LEFT, -1, f, c)

# 짧게 누르고 뗀 한 손가락만 듣는다. 끌면 카메라를 돌린 것이고, 두 손가락은 당기고 미는 것이고, 버튼에서 시작한 것은 버튼의 것이다
func _input(e: InputEvent) -> void:
	if e is InputEventScreenTouch:
		var q := input._to_local(e.position)
		if e.pressed:
			fingers[e.index] = {"at": q, "ms": Time.get_ticks_msec(), "ok": not input._blocked(q)}
			if fingers.size() > 1:
				for k in fingers: fingers[k].ok = false
		elif fingers.has(e.index):
			var g: Dictionary = fingers[e.index]
			fingers.erase(e.index)
			if g.ok and q.distance_to(g.at) <= TAP_MM * ui._mm() and Time.get_ticks_msec() - g.ms <= TAP_MS: tapped.emit()
	elif e is InputEventScreenDrag and fingers.has(e.index):
		if input._to_local(e.position).distance_to(fingers[e.index].at) > TAP_MM * ui._mm(): fingers[e.index].ok = false
