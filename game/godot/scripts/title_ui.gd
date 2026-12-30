class_name TitleUI
extends Control
# 메인 화면 (#100): 게임의 실제 선착장을 그대로 비추고, 그 위에 로고와 버튼만 얹는다. 모습은 game/design/ui-logo-size.jpg의 "조금 작게"다.
# - 켤 때마다 SCENES에서 계절과 시각을 무작위로 고른다(사용자가 정함). 바로 앞에 본 것은 다시 고르지 않는다.
# - 시작을 누르면 버튼의 테두리가 차오르고, 다 차면 카메라가 놀이의 자리로 다가간다. 보던 계절과 시각이 그대로 이어진다 (Claude가 정한 결정).
# - 처음 볼 때 끊기는 것을 이 화면이 떠 있는 동안 미리 준비한다 (사용자가 정함):
#   켠 뒤의 어두운 동안에는 집과 밭을 한 장씩 그려 셰이더를 준비하고(PEEKS), 풍경을 보는 동안에는 바다를 조금씩 만들고(IDLE_MS),
#   설정을 열었거나 시작을 누른 동안에는 더 많이 한다(BUSY_MS).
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
const GLIDE := 3.0 # 시작을 누른 뒤 카메라가 다가가는 시간(초)
const OPEN := 1.4 # 켠 뒤 어둠이 걷히는 시간(초)
const WARM := 12 # 어둠을 걷기 전에 그려 두는 장수. 첫 몇 장은 셰이더를 준비하느라 끊긴다
const HAND := 1.5 # 카메라가 다가가기 시작하고 이만큼 뒤에 조작을 넘기고 놀이의 버튼을 보인다(초)
const IDLE_MS := 1.5 # 한 장에 미리 준비하는 데 쓰는 시간(ms)
const BUSY_MS := 5.0 # 테두리가 차는 동안과 설정 창이 열린 동안. 길게 잡으면 테두리가 버벅인다
const RING := 0.9 # 준비가 이미 끝났어도 테두리가 차는 데 걸리는 시간(초)
const WAIT := 5.0 # 준비가 이보다 오래 걸리면 기다리지 않고 들어간다. 남은 것은 놀이 중에 조금씩 한다(초)
const STROLL := 3.0 # 시작한 뒤 이만큼 걸을 때까지 할 일의 버튼을 띄우지 않는다(m). 먼저 움직여 보게 한다 (사용자가 정함, 거리는 Claude)
const PULSE := 0.45 # 다 찬 테두리가 퍼지며 사라지는 시간(초)
const FACE := preload("res://assets/font/IBMPlexSansKR-Regular.ttf")
const SHIP := preload("res://assets/title/icon-ship.png")
const LOGO := preload("res://assets/title/logo.png")
const GOLD := Color(0.93, 0.85, 0.66)

var main
var on := false # 메인 화면이 떠 있다
var glide := -1.0 # 카메라가 다가가기 시작한 뒤 지난 시간. 음수면 아직이다
var held := -1.0 # 시작을 누른 뒤 지난 시간. 음수면 아직 누르지 않았다
var ring := 0.0 # 테두리가 찬 만큼 (0~1)
var warmed := 0.0 # 미리 준비한 만큼 (0~1)
var pick := 0
var boot: BootUI = null # 켤 때의 로딩 화면. 어둠을 걷기 시작할 때 함께 사라진다
var walked := STROLL # 시작한 뒤 걸은 거리(m)
var _was := Vector3.ZERO
var dark := ColorRect.new()
var ui := Control.new()
var shades: Array[TextureRect] = []
var logo := TextureRect.new()
var btn_start: Button
var btn_set: Button
var _face := FontVariation.new() # 자간을 벌린 글꼴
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
	_face.base_font = FACE
	_face.spacing_glyph = 4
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
	held = -1.0
	ring = 0.0
	btn_start.queue_redraw()
	_frames = 0
	_up = s[3]
	main.world.set_season(s[0])
	main.world.apply_mood(s[2])
	main.world.set_time(s[1])
	main.time_pick = s[1]
	main._season_label()
	main._time_label()
	main.hero.place(AT.x, AT.z, AT.y)
	walked = 0.0
	_was = main.hero.position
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
	if not on or held >= 0.0: return
	held = 0.0
	main.settings_ui.panel.hide()
	ui.visible = true

func _go() -> void:
	glide = 0.0
	on = false

# 시작한 자리가 배 곁이라, 막지 않으면 "원해로 나가기"가 조작을 넘겨받자마자 뜬다
func hush() -> bool:
	return walked < STROLL

func step(dt: float) -> void:
	_frames += 1
	if hush():
		walked += main.hero.position.distance_to(_was)
		_was = main.hero.position
	# 로딩 화면의 큰 로고가 다 사라진 뒤에 어둠을 걷는다. 함께 하면 큰 로고와 작은 로고가 겹쳐 보인다
	if _frames > WARM and is_instance_valid(boot): boot.leave()
	elif _frames > WARM and dark.visible:
		dark.modulate.a = move_toward(dark.modulate.a, 0.0, dt / OPEN)
		dark.visible = dark.modulate.a > 0.0
	if not dark.visible: _prepare()
	if on: ui.visible = not main.settings_ui.panel.visible # 설정 창이 로고와 겹치지 않게 한다
	if held >= 0.0 and glide < 0.0:
		held += dt
		# 셈을 기다리는 동안에도 천천히 차고, 준비가 한꺼번에 끝나도 고르게 찬다
		var sure := 1.0 if held > WAIT else lerpf(warmed, 1.0, 0.7 * (1.0 - exp(-held / 1.5)) if warmed < 1.0 else 0.0)
		ring = maxf(ring, move_toward(ring, minf(held / RING, sure), dt * 2.5))
		btn_start.queue_redraw()
		if ring >= 1.0: _go()
	if glide < 0.0: return
	# 지난 장보다 나아간 만큼만 더해서, 다가가는 동안 손가락으로 돌리고 당겨도 되게 한다
	var a := smoothstep(0.0, 1.0, glide / GLIDE)
	var was := glide
	glide += dt
	var d := smoothstep(0.0, 1.0, glide / GLIDE) - a
	main.cam.dist += (PLAY_DIST - DIST) * d
	main.cam.pitch += (PLAY_PITCH - PITCH - _up) * d
	main.camera.h_offset = SIDE * (1.0 - smoothstep(0.0, 1.0, glide / GLIDE))
	ui.modulate.a = 1.0 - smoothstep(0.1, 0.8, glide)
	btn_start.queue_redraw()
	if was < HAND and glide >= HAND:
		main.input.asleep = false
		_play_ui(true)
		main.hint_later()
	var k := smoothstep(HAND, HAND + 0.8, glide)
	for c in [main.input, main.act_ui, main.btn_debug, main.settings_ui.button]: c.modulate.a = k if glide < GLIDE else 1.0
	if glide >= GLIDE:
		main.camera.h_offset = 0.0
		ui.hide()
		glide = -1.0
		held = -1.0

# 미리 준비하기. 시작한 뒤에도 남은 것이 있으면 조금씩 이어서 한다
func _prepare() -> void:
	if warmed >= 1.0: return
	main.sea.prepare()
	var busy: bool = held >= 0.0 and glide < 0.0 or main.settings_ui.panel.visible
	var end := Time.get_ticks_usec() + int((BUSY_MS if busy else IDLE_MS) * 1000.0)
	while true:
		var r: float = main.sea.prep_step()
		if r >= 1.0:
			main.walker.prepare() # 지도에서 고른 곳까지 걸어가는 길의 격자. 셈은 다른 일꾼이 한다
			warmed = 1.0
			return
		if r <= warmed or Time.get_ticks_usec() > end: # 아직 셈을 기다리거나, 이번 장의 몫을 다 썼다
			warmed = maxf(warmed, r)
			return
		warmed = r

# 화면이 어두운 동안 카메라를 집과 밭으로 돌려 한 장씩 그린다. 처음 볼 때 준비할 셰이더와 그림을 미리 올린다
# [카메라, 보는 곳]: 집의 좌표(x, 높이, y)는 h, 세계의 좌표(x, 높이, z)는 w
const PEEKS := [["h", Vector3(1.2, 3.0, 14.0), Vector3(0, 1.5, 0)], ["h", Vector3(-3.5, 2.0, 7.5), Vector3(-4.2, 1.2, 0)], ["w", Vector3(6.0, 2.2, 6.5), Vector3(-8.0, 1.2, -8.0)], ["h", Vector3(-6.0, 2.0, 0.8), Vector3(3.0, 1.0, 0.0)], ["h", Vector3(6.0, 2.0, 0.4), Vector3(-4.0, 1.0, 0.0)],
	["w", Vector3(-7.0, 2.6, -7.5), Vector3(-15.0, 0.5, 1.0)], ["w", Vector3(68.0, 3.0, -12.0), Vector3(90.0, 0.5, -26.0)], ["w", Vector3(-1.0, 2.5, 4.0), Vector3(12.0, 1.0, -18.0)]]
func peek() -> void:
	if not on or _frames > PEEKS.size(): return
	var p: Array = PEEKS[_frames - 1]
	var l := []
	for v: Vector3 in [p[1], p[2]]:
		var q: Vector2 = main.world.from_house(v.x, v.z) if p[0] == "h" else Vector2(v.x, v.z)
		l.append(Vector3(q.x, main.world.height(q.x, q.y) + v.y, q.y))
	main.camera.look_at_from_position(l[0], l[1])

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
	btn_set.add_theme_font_override("font", _face)
	btn_set.add_theme_font_size_override("font_size", int(30 * _k))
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

# 가는 고리 안에 선으로 그린 배, 그 옆에 자간을 벌린 가는 글자 (사용자가 "시작하기랑 아이콘이 너무 투박해"라고 해서 고쳤다.
# 견준 그림은 game/design/ui-start.jpg의 "가"). 누르는 자리(btn_start.size)는 보이는 것보다 넓다
func _draw_start() -> void:
	var b := btn_start
	var hot := (b.is_pressed() or b.button_pressed) and held < 0.0
	var r := 56.0 * _k
	var c := Vector2(b.size.x - r, b.size.y * 0.5)
	b.draw_circle(c, r, Color(0.03, 0.04, 0.055, 0.5 if hot else 0.3), true, -1.0, true)
	b.draw_arc(c, r - 1.0, 0, TAU, 96, GOLD if hot else Color(1, 1, 1, 0.55 if held < 0.0 else 0.2), 1.6, true)
	if held >= 0.0:
		var to := -PI / 2.0 + TAU * ring
		if ring > 0.0: b.draw_arc(c, r - 1.0, -PI / 2.0, to, 96, GOLD, 2.6, true)
		if ring > 0.0 and ring < 1.0:
			b.draw_circle(c + Vector2.from_angle(to) * (r - 1.0), 8.0 * _k, Color(GOLD, 0.22), true, -1.0, true)
			b.draw_circle(c + Vector2.from_angle(to) * (r - 1.0), 3.4 * _k, Color.WHITE, true, -1.0, true)
		if glide >= 0.0 and glide < PULSE:
			var q := glide / PULSE
			b.draw_arc(c, r * (1.0 + 0.55 * smoothstep(0.0, 1.0, q)), 0, TAU, 96, Color(GOLD, 0.7 * (1.0 - q)), 2.0, true)
	var ink := GOLD if hot else Color(1, 1, 1, 0.96)
	var e := Vector2.ONE * 66.0 * _k
	b.draw_texture_rect(SHIP, Rect2(c - e * 0.5, e), false, ink)
	var f := int(36 * _k)
	var t := "시작하기"
	var w := _face.get_string_size(t, HORIZONTAL_ALIGNMENT_LEFT, -1, f).x - _face.spacing_glyph
	var at := Vector2(c.x - r - 26.0 * _k - w, c.y + (_face.get_ascent(f) - _face.get_descent(f)) * 0.5)
	b.draw_string_outline(_face, at + Vector2(0, 1), t, HORIZONTAL_ALIGNMENT_LEFT, -1, f, 6, Color(0, 0, 0, 0.3))
	b.draw_string(_face, at, t, HORIZONTAL_ALIGNMENT_LEFT, -1, f, ink)
