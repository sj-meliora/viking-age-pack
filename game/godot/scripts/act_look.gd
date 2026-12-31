class_name ActLook
extends InteractUI
# 할 일의 버튼의 새 모습 (#99, #101): 엄지 쪽에 아이콘이 든 동그란 고리, 그 옆에 바탕 없는 글자.
# 누르는 규칙은 InteractUI의 것을 그대로 쓰고, 자리의 폭과 그림만 바꾼다. 글자를 눌러도 된다

const ICON := {
	"원해로 나가기": "ship", "말 걸기": "talk", "인사하기": "hello", "이야기하기": "chat", "더 이야기하기": "chat",
	"줄 내리기": "cast", "당기기": "pull", "노 잡기": "oar", "돛 올리기": "sail", "돛 내리기": "furl", "자동 항해 멈추기": "anchor",
	"돌아가기": "back", "일어나기": "up", "아침까지 자기": "moon", "앉기": "sit", "눕기": "lie", "보기": "look",
}
const ELSE := "talk" # 목록에 없는 글은 이야기의 대답이다 (talk_lines.gd)

const INK_ := Look.INK

var soft := StyleBoxFlat.new() # 글자 뒤의 번진 그늘

func _init() -> void:
	soft.shadow_size = 30
	soft.set_corner_radius_all(20)

func _disc() -> float:
	return u * 0.45

func _text_w(t: String, f: int) -> float:
	return get_theme_default_font().get_string_size(t, HORIZONTAL_ALIGNMENT_LEFT, -1, f).x

func update(dt: float, title: String, l: Array) -> void:
	super.update(dt, title, l)
	for i in 2:
		var c := pads[i]
		c.size.x = u + u * 0.16 + _text_w(shown[i], _font_size()) + u * 0.12
		c.position.x = EDGE if input.swapped else size.x - EDGE - c.size.x

# 글을 고리 옆에 붙여 쓴다. y는 글줄의 가운데
func _say(t: String, i: int, y: float, f: int, col: Color) -> void:
	var font := get_theme_default_font()
	var w := _text_w(t, f)
	var r := pads[i].get_rect()
	var x := r.position.x + u * 1.16 if input.swapped else r.end.x - u * 1.16 - w
	soft.bg_color = Color(INK_, 0.0)
	soft.shadow_color = Color(INK_, 0.34 * col.a)
	draw_style_box(soft, Rect2(x + 4, y - f * 0.22, w - 8, f * 0.44))
	var at := Vector2(x, y + (font.get_ascent(f) - font.get_descent(f)) * 0.5)
	draw_string_outline(font, at, t, HORIZONTAL_ALIGNMENT_LEFT, -1, f, 7, Color(INK_, 0.4 * col.a))
	draw_string(font, at, t, HORIZONTAL_ALIGNMENT_LEFT, -1, f, col)

func _draw() -> void:
	var top := -1
	for i in 2:
		if alpha[i] <= 0.0 or shown[i] == "": continue
		if text[i] != "" or top < 0: top = i
		var a: float = smoothstep(0.0, 1.0, alpha[i])
		var hot := press_i == i and press_in
		var r := pads[i].get_rect()
		var c := Vector2(r.position.x + u * 0.5 if input.swapped else r.end.x - u * 0.5, r.get_center().y)
		var ink := Color(Look.GOLD if hot else Color.WHITE, a)
		var d := _disc() * (0.95 if hot else 1.0)
		draw_circle(c, d, Color(INK_, (0.62 if hot else 0.42) * a), true, -1.0, true)
		draw_arc(c, d, 0, TAU, 72, Color(INK_, 0.22 * a), 5.8, true)
		draw_arc(c, d, 0, TAU, 72, Color(ink, (0.95 if hot else 0.6) * a), 2.6, true)
		Look.icon(self, ICON.get(shown[i], ELSE), c, u * 0.62, ink)
		_say(shown[i], i, c.y, _font_size(), ink)
	if top < 0 or name_shown == "": return
	var a2: float = smoothstep(0.0, 1.0, maxf(alpha[0], alpha[1]))
	_say(name_shown, top, pads[top].get_rect().get_center().y - u * 0.43, int(u * 0.25), Color(Look.GOLD, a2))
