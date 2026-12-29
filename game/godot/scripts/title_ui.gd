class_name TitleUI
extends Control
# 메인 화면 (#100): 게임의 실제 선착장을 그대로 비추고, 그 위에 로고와 버튼만 얹는다. 모습은 game/design/ui-logo-size.jpg의 "조금 작게"다.
# - 켤 때마다 SCENES에서 계절과 시각을 무작위로 고른다(사용자가 정함). 바로 앞에 본 것은 다시 고르지 않는다.
# - 시작을 누르면 화면을 끊지 않고 카메라만 놀이의 자리로 다가간다. 보던 계절과 시각이 그대로 이어진다 (Claude가 정한 결정).
# - 게임의 저장은 다른 마일스톤에서 한다(사용자가 정함). 그때 "이어하기"와 "새 게임"을 넣는다. 자리는 위키의 "화면의 흐름과 모습"에 있다.
# - 시험(--test, --device-test)에서는 main.gd가 이 화면을 띄우지 않는다.

# 계절, 시각, 날씨, 카메라가 더 올려다보는 각
const SCENES := [
	["winter", "night", "sun", -0.13], # 겨울 밤의 오로라 (사용자가 꼭 넣으라고 함)
	["summer", "evening", "sun", 0.0],
	["winter", "noon", "sun", 0.0],
	["autumn", "evening", "sun", 0.0],
	["spring", "morning", "sun", 0.0],
	["summer", "night", "sun", 0.0],
]
const AT := Vector3(6.9, -1.3, 37.6) # 주인공이 서는 곳: x, 몸의 방향, z
const YAW := 1.84
const PITCH := 0.02
const DIST := 7.0
const SIDE := 1.6 # 카메라를 옆으로 비켜 주인공을 왼쪽에 둔다 (m)
const PLAY_PITCH := 0.14 # 놀이의 카메라 (main.gd의 처음 값)
const PLAY_DIST := 4.2
const GLIDE := 2.6 # 시작을 누른 뒤 카메라가 다가가는 시간(초)
const OPEN := 1.4 # 켠 뒤 어둠이 걷히는 시간(초)
const WARM := 8 # 어둠을 걷기 전에 그려 두는 장수. 첫 몇 장은 셰이더를 준비하느라 끊긴다
const BOLD := preload("res://assets/font/IBMPlexSansKR-Bold.ttf")
const LOGO := preload("res://assets/title/logo.png")
const GOLD := Color(0.93, 0.85, 0.66)

var main
var on := false # 메인 화면이 떠 있다
var glide := -1.0 # 시작을 누른 뒤 지난 시간. 음수면 아직 누르지 않았다
var pick := 0
var dark := ColorRect.new()
var ui := Control.new()
var shades: Array[TextureRect] = []
var logo := TextureRect.new()
var btn_start: Button
var btn_set: Button
var _frames := 0
var _up := 0.0

func setup(m, which := -1) -> void:
	main = m
	mouse_filter = MOUSE_FILTER_IGNORE
	set_anchors_and_offsets_preset(PRESET_FULL_RECT)
	ui.mouse_filter = MOUSE_FILTER_IGNORE
	add_child(ui)
	ui.set_anchors_and_offsets_preset(PRESET_FULL_RECT)
	for a in [0.60, 0.70, 0.72]: shades.append(_shade(a)) # 로고, 설정, 시작의 뒤
	logo.texture = LOGO
	logo.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	logo.mouse_filter = MOUSE_FILTER_IGNORE
	ui.add_child(logo)
	btn_set = _bare("설정", func(): main.settings_ui.panel.visible = true)
	btn_start = _bare("", start)
	btn_start.draw.connect(_draw_start)
	dark.color = Color(0.035, 0.043, 0.059) # 켤 때의 화면과 같은 색 (project.godot의 boot_splash)
	dark.mouse_filter = MOUSE_FILTER_IGNORE
	add_child(dark)
	dark.set_anchors_and_offsets_preset(PRESET_FULL_RECT)
	resized.connect(_layout)
	_open(which if which >= 0 else _roll())
	_layout()

# 바로 앞에 본 것을 빼고 고른다
func _roll() -> int:
	var cfg := ConfigFile.new()
	cfg.load(main.SETTINGS_PATH)
	var last := int(cfg.get_value("title", "last", -1))
	var l := range(SCENES.size()).filter(func(i): return i != last)
	var i: int = l.pick_random()
	cfg.set_value("title", "last", i)
	cfg.save(main.SETTINGS_PATH)
	return i

func _open(i: int) -> void:
	pick = i
	var s: Array = SCENES[i]
	on = true
	glide = -1.0
	_frames = 0
	_up = s[3]
	main.world.set_season(s[0])
	main.world.apply_mood(s[2])
	main.world.set_time(s[1])
	main.time_pick = s[1]
	main._season_label()
	main._time_label()
	main.hero.place(AT.x, AT.z, AT.y)
	main.cam.yaw = YAW
	main.cam.pitch = PITCH + _up
	main.cam.dist = DIST
	main.camera.h_offset = SIDE
	main._update_camera(0.0, true)
	main.input.asleep = true
	_play_ui(false)
	ui.modulate.a = 1.0
	ui.visible = true
	dark.modulate.a = 1.0
	dark.show()
	show()

# 놀이의 화면에 뜨는 것들을 숨기고 되돌린다
func _play_ui(v: bool) -> void:
	for c in [main.input, main.act_ui, main.btn_debug, main.settings_ui.button, main.hint]: c.visible = v
	main.minimap.hold = not v
	main.set_debug(main.debug_on)

func start() -> void:
	if not on or glide >= 0.0: return
	glide = 0.0
	on = false
	main.settings_ui.panel.hide()
	ui.visible = true
	main.input.asleep = false
	_play_ui(true)
	main.hint_later()

func step(dt: float) -> void:
	_frames += 1
	if _frames > WARM and dark.visible:
		dark.modulate.a = move_toward(dark.modulate.a, 0.0, dt / OPEN)
		dark.visible = dark.modulate.a > 0.0
	if on: ui.visible = not main.settings_ui.panel.visible # 설정 창이 로고와 겹치지 않게 한다
	if glide < 0.0: return
	# 지난 장보다 나아간 만큼만 더해서, 다가가는 동안 손가락으로 돌리고 당겨도 되게 한다
	var a := smoothstep(0.0, 1.0, glide / GLIDE)
	glide += dt
	var d := smoothstep(0.0, 1.0, glide / GLIDE) - a
	main.cam.dist += (PLAY_DIST - DIST) * d
	main.cam.pitch += (PLAY_PITCH - PITCH - _up) * d
	main.camera.h_offset = SIDE * (1.0 - smoothstep(0.0, 1.0, glide / GLIDE))
	ui.modulate.a = 1.0 - smoothstep(0.0, 0.5, glide)
	if glide >= GLIDE:
		main.camera.h_offset = 0.0
		hide()
		glide = -1.0

# 폰의 재기는 늘 같은 조건에서 재야 한다. 메인 화면이 고른 계절 그대로면 처음의 여름으로 되돌린다
func plain() -> void:
	var s: Array = SCENES[pick]
	if main.world.season != s[0] or main.time_pick != s[1] or main.world.mood != s[2]: return # 사용자가 따로 골랐다
	main.world.set_season("summer")
	main.world.set_time("late")
	main.time_pick = "late"
	main._season_label()
	main._time_label()

func _shade(a: float) -> TextureRect:
	var g := Gradient.new()
	g.set_color(0, Color(0.03, 0.04, 0.07, a))
	g.set_color(1, Color(0.03, 0.04, 0.07, 0.0))
	g.interpolation_mode = Gradient.GRADIENT_INTERPOLATE_CUBIC
	var t := GradientTexture2D.new()
	t.gradient = g
	t.fill = GradientTexture2D.FILL_RADIAL
	t.fill_from = Vector2(0.5, 0.5)
	t.fill_to = Vector2(1.0, 0.5)
	t.width = 128
	t.height = 128
	var r := TextureRect.new()
	r.texture = t
	r.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	r.mouse_filter = MOUSE_FILTER_IGNORE
	ui.add_child(r)
	return r

# 상자가 없는 버튼. 누르는 자리는 글자보다 크다
func _bare(text: String, cb: Callable) -> Button:
	var b := Button.new()
	b.text = text
	b.focus_mode = FOCUS_NONE
	for s in ["normal", "hover", "pressed", "hover_pressed", "disabled", "focus"]: b.add_theme_stylebox_override(s, StyleBoxEmpty.new())
	b.add_theme_color_override("font_color", Color.WHITE)
	b.add_theme_color_override("font_hover_color", Color.WHITE)
	b.add_theme_color_override("font_pressed_color", GOLD)
	b.add_theme_color_override("font_shadow_color", Color(0, 0, 0, 0.75))
	b.add_theme_constant_override("shadow_offset_x", 0)
	b.add_theme_constant_override("shadow_offset_y", 2)
	b.add_theme_constant_override("shadow_outline_size", 6)
	b.pressed.connect(cb)
	b.button_down.connect(b.queue_redraw)
	b.button_up.connect(b.queue_redraw)
	ui.add_child(b)
	return b

# 화면의 구멍과 둥근 모서리를 피하는 폭 (단위). [왼쪽, 오른쪽]
func _inset() -> Vector2:
	if not OS.has_feature("mobile"): return Vector2.ZERO
	var a := DisplayServer.get_display_safe_area()
	var w := Vector2(DisplayServer.screen_get_size())
	if a.size.x <= 0 or w.x <= 0.0: return Vector2.ZERO
	return Vector2(a.position.x, w.x - a.end.x).max(Vector2.ZERO) * size.x / w.x

var _k := 1.0
func _layout() -> void:
	if size.x < 10.0: return
	# 폰에서는 720에 맞춘 크기 그대로. 태블릿은 화면이 커서 단위가 작으므로 조금만 줄인다
	_k = sqrt(main.act_ui._mm() / InteractUI.UNITS_MM)
	var ins := _inset()
	var left := maxf(60.0, ins.x + 16.0)
	var right := size.x - maxf(60.0, ins.y + 16.0)
	var w := size.x * 440.0 / 1560.0
	logo.size = Vector2(w, w * LOGO.get_height() / LOGO.get_width())
	logo.position = Vector2(left, 34.0)
	_put(shades[0], Vector2(left, 40.0), Vector2(900, 380))
	btn_set.add_theme_font_size_override("font_size", int(32 * _k))
	btn_set.size = Vector2(150.0 * _k, maxf(100.0 * _k, 9.7 * main.act_ui._mm())) # 엄지로 누를 크기 (interact_ui.gd의 MM)
	btn_set.position = Vector2(left - 10.0, size.y - 56.0 - btn_set.size.y)
	_put(shades[1], Vector2(left, size.y), Vector2(620, 260))
	btn_start.size = Vector2(460, 148) * _k
	btn_start.position = Vector2(right, size.y - 56.0) - btn_start.size
	_put(shades[2], Vector2(right, size.y - 110.0), Vector2(880, 420))
	btn_start.queue_redraw()

func _put(r: Control, c: Vector2, half: Vector2) -> void:
	r.size = half * 2.0
	r.position = c - half

func _draw_start() -> void:
	var b := btn_start
	var hot := b.is_pressed() or b.button_pressed
	var r := b.size.y * 0.5
	var c := Vector2(b.size.x - r, r)
	b.draw_circle(c, r, Color(0.92, 0.90, 0.84, 0.88) if hot else Color(0.07, 0.08, 0.10, 0.60), true, -1.0, true)
	b.draw_arc(c, r - 1.5, 0, TAU, 96, Color(1, 1, 1, 0.7), 3.0, true)
	var ink := Color(0.1, 0.1, 0.09) if hot else Color.WHITE
	var u := r * 2.0 * 0.5 / 24.0 # 24 × 24로 그린 돛배
	for p in [[6, 4.5, 18, 4.5, 18, 13, 6, 13], [11, 2.5, 12.8, 2.5, 12.8, 16, 11, 16], [3, 15.5, 21, 15.5, 19.6, 18.4, 16.6, 20.3, 12, 20.8, 7.4, 20.3, 4.4, 18.4]]:
		var q := PackedVector2Array()
		for i in range(0, p.size(), 2): q.append(c + (Vector2(p[i], p[i + 1]) - Vector2(12, 11.7)) * u)
		b.draw_colored_polygon(q, ink)
		q.append(q[0])
		b.draw_polyline(q, ink, 1.5, true) # 비스듬한 가장자리의 계단을 지운다
	var f := int(50 * _k)
	var t := "시작하기"
	var w := BOLD.get_string_size(t, HORIZONTAL_ALIGNMENT_LEFT, -1, f).x
	var at := Vector2(c.x - r - 26.0 * _k - w, r + (BOLD.get_ascent(f) - BOLD.get_descent(f)) * 0.5)
	b.draw_string_outline(BOLD, at + Vector2(0, 2), t, HORIZONTAL_ALIGNMENT_LEFT, -1, f, 8, Color(0, 0, 0, 0.35))
	b.draw_string(BOLD, at, t, HORIZONTAL_ALIGNMENT_LEFT, -1, f, GOLD if hot else Color.WHITE)
