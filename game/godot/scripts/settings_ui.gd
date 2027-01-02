class_name SettingsUI
extends Control
# 설정 창 (#91). 메인 화면과 일시정지의 "설정"을 누르면 열린다. 한 줄이 설정 하나이고, 버튼을 누를 때마다 다음 값으로 넘어간다.
# 만드는 동안에만 쓰는 버튼은 여기가 아니라 "디버그"에 둔다. (Claude가 정한 결정)

var main
var panel := PanelContainer.new()
var rows := VBoxContainer.new()
var picks := {} # 이름 -> 버튼 (시험이 누른다)

func setup(m) -> void:
	main = m
	mouse_filter = MOUSE_FILTER_IGNORE
	set_anchors_and_offsets_preset(PRESET_FULL_RECT)
	process_mode = PROCESS_MODE_ALWAYS # 일시정지에서도 눌린다 (pause_ui.gd)
	var look := StyleBoxFlat.new() # 메인 화면과 같은 어두운 바탕에 흰 글자 (#100)
	look.bg_color = Color(0.055, 0.063, 0.082, 0.92)
	look.set_corner_radius_all(18)
	look.set_content_margin_all(30)
	panel.add_theme_stylebox_override("panel", look)
	panel.theme = _dark()
	panel.visible = false
	add_child(panel)
	panel.set_anchors_and_offsets_preset(PRESET_CENTER)
	panel.grow_horizontal = GROW_DIRECTION_BOTH
	panel.grow_vertical = GROW_DIRECTION_BOTH
	rows.add_theme_constant_override("separation", 12)
	panel.add_child(rows)
	var mm: Minimap = main.minimap
	pick("프레임", [["30", "30 (폰이 덜 뜨거움)"], ["40", "40 (원해는 60)"], ["60", "60 (가장 부드럽게)"]], str(main.pace_pick), func(v): main._set_smooth(int(v), true))
	var cfg := ConfigFile.new()
	cfg.load(main.SETTINGS_PATH)
	pick("화질", [["cool", "시원하게 (폰이 덜 뜨거움)"], ["sharp", "선명하게"]], "cool" if cfg.get_value("view", "cool", true) else "sharp", func(v): main.set_cool(v == "cool"))
	pick("소리", [["on", "켬"], ["off", "끔"]], "on" if cfg.get_value("sound", "on", true) else "off", func(v): if main.sound != null and main.sound.on != (v == "on"): main._on_sound())
	pick("조이스틱", [["left", "왼쪽"], ["right", "오른쪽"]], "right" if main.input.swapped else "left", func(v): main.set_swap(v == "right"))
	pick("미니맵", [["auto", "자동 (농장에서만 숨김)"], ["on", "늘 보기"], ["off", "숨기기"]], mm.pick.show, func(v): mm.set_pick("show", v))
	pick("지도의 위쪽", [["north", "북쪽"], ["view", "보는 쪽"]], mm.pick.up, func(v): mm.set_pick("up", v))
	pick("지도의 자리", [["left", "왼쪽 위"], ["right", "오른쪽 위"]], mm.pick.side, func(v): mm.set_pick("side", v))
	var close: Button = main._button(rows, "닫기", func(): panel.visible = false)
	close.custom_minimum_size.y = 62
	main.input.blockers.append(panel)

func _dark() -> Theme:
	var t := Theme.new()
	t.set_color("font_color", "Label", Color(1, 1, 1, 0.9))
	for s in ["normal", "hover", "pressed"]:
		var b := StyleBoxFlat.new()
		b.bg_color = Color(1, 1, 1, 0.85 if s == "pressed" else 0.08)
		b.border_color = Color(1, 1, 1, 0.28)
		b.set_border_width_all(2)
		b.set_corner_radius_all(31)
		b.content_margin_left = 24
		b.content_margin_right = 24
		t.set_stylebox(s, "Button", b)
	for c in ["font_color", "font_hover_color", "font_focus_color"]: t.set_color(c, "Button", Color.WHITE)
	t.set_color("font_pressed_color", "Button", Color(0.1, 0.1, 0.1))
	return t

func pick(title: String, all: Array, now: String, done: Callable) -> void:
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 18)
	rows.add_child(row)
	var l := Label.new()
	l.text = title
	l.custom_minimum_size.x = 170
	l.add_theme_font_size_override("font_size", 26)
	row.add_child(l)
	var state := [0]
	for i in all.size():
		if all[i][0] == now: state[0] = i
	var b: Button = main._button(row, all[state[0]][1], func(): pass)
	b.custom_minimum_size = Vector2(330, 62)
	b.add_theme_font_size_override("font_size", 26)
	b.pressed.connect(func():
		state[0] = (state[0] + 1) % all.size()
		b.text = all[state[0]][1]
		done.call(all[state[0]][0]))
	picks[title] = b
	b.set_meta("show", func(v: String) -> void: # 다른 곳(디버그의 버튼)에서 바꾼 값을 보인다
		for i in all.size():
			if all[i][0] == v:
				state[0] = i
				b.text = all[i][1])

func show_pick(title: String, now: String) -> void:
	if picks.has(title): picks[title].get_meta("show").call(now)
