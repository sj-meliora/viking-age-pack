class_name Look
extends RefCounted
# 놀이 화면이 함께 쓰는 모습 한 벌 (#99): 상자 대신 어두운 반투명 바탕과 흰 글자, 선으로 그린 아이콘. 메인 화면(title_ui.gd)과 조이스틱(input.gd)에 맞춘다.
# 아이콘은 game/design/ui_icons.cjs가 그린다. 한 칸은 128, 한 줄에 여섯이고 차례는 ICONS와 같다

const GOLD := Color(0.93, 0.85, 0.66)
const INK := Color(0.03, 0.04, 0.055)
const SHEET := preload("res://assets/title/icon-acts.png")
const ICONS := ["ship", "talk", "hello", "chat", "cast", "pull", "oar", "sail", "furl", "anchor", "back", "up", "moon", "sit", "lie", "look", "gear", "map", "pause", "camera"]

static func icon(to: CanvasItem, name: String, c: Vector2, s: float, col: Color) -> void:
	var i := ICONS.find(name)
	if i < 0: return
	to.draw_texture_rect_region(SHEET, Rect2(c - Vector2.ONE * s * 0.5, Vector2.ONE * s), Rect2(i % 6 * 128, i / 6 * 128, 128, 128), col)

static func panel(alpha: float) -> StyleBoxFlat:
	var s := StyleBoxFlat.new()
	s.bg_color = Color(INK, alpha)
	s.set_corner_radius_all(14)
	s.content_margin_left = 16
	s.content_margin_right = 16
	s.content_margin_top = 7
	s.content_margin_bottom = 7
	return s

static func theme() -> Theme:
	var t := Theme.new()
	t.default_font = preload("res://assets/font/IBMPlexSansKR-Medium.ttf")
	t.default_font_size = 22
	t.set_stylebox("panel", "PanelContainer", panel(0.5))
	for s in [["normal", 0.5], ["hover", 0.5], ["pressed", 0.75]]: t.set_stylebox(s[0], "Button", panel(s[1]))
	t.set_stylebox("focus", "Button", StyleBoxEmpty.new())
	for c in ["font_color", "font_hover_color", "font_focus_color"]: t.set_color(c, "Button", Color(1, 1, 1, 0.95))
	t.set_color("font_pressed_color", "Button", GOLD)
	t.set_color("font_color", "Label", Color(1, 1, 1, 0.95))
	return t

# 바탕이 없는 버튼: 아이콘이 있으면 아이콘만, 없으면 글자만 보인다. 누르는 자리는 보이는 것보다 넓다
static func bare(b: Button, name := "", s := 44.0) -> void:
	for n in ["normal", "hover", "pressed", "hover_pressed", "disabled", "focus"]: b.add_theme_stylebox_override(n, StyleBoxEmpty.new())
	b.add_theme_color_override("font_outline_color", Color(INK, 0.45))
	b.add_theme_constant_override("outline_size", 7)
	if name == "": return
	b.text = ""
	b.button_down.connect(b.queue_redraw)
	b.button_up.connect(b.queue_redraw)
	b.draw.connect(func():
		var c := b.size * 0.5
		b.draw_circle(c, s * 0.72, Color(INK, 0.34), true, -1.0, true) # 눈밭과 밝은 하늘에서도 흰 선이 보이게 한다
		icon(b, name, c, s, GOLD if b.is_pressed() else Color.WHITE))

# 화면의 구멍과 둥근 모서리를 피하는 폭 (단위). [왼쪽, 오른쪽]
static func inset(of: Control) -> Vector2:
	if not OS.has_feature("mobile"): return Vector2.ZERO
	var a := DisplayServer.get_display_safe_area()
	var w := Vector2(DisplayServer.screen_get_size())
	if a.size.x <= 0 or w.x <= 0.0: return Vector2.ZERO
	return Vector2(a.position.x, w.x - a.end.x).max(Vector2.ZERO) * of.size.x / w.x
