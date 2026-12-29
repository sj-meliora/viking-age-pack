class_name SettingsUI
extends Control
# 설정 창 (#91). 오른쪽 위의 "설정"을 누르면 열린다. 한 줄이 설정 하나이고, 버튼을 누를 때마다 다음 값으로 넘어간다.
# 만드는 동안에만 쓰는 버튼은 여기가 아니라 "디버그"에 둔다. (Claude가 정한 결정)

var main
var button: Button
var panel := PanelContainer.new()
var rows := VBoxContainer.new()
var picks := {} # 이름 -> 버튼 (시험이 누른다)

func setup(m) -> void:
	main = m
	mouse_filter = MOUSE_FILTER_IGNORE
	set_anchors_and_offsets_preset(PRESET_FULL_RECT)
	button = main._button(self, "설정", func(): panel.visible = not panel.visible)
	button.self_modulate.a = 0.55
	button.set_anchors_and_offsets_preset(PRESET_TOP_RIGHT)
	button.offset_left = -18 - 96
	button.offset_right = -18
	button.offset_top = 18
	button.offset_bottom = 18 + 62
	panel.add_theme_stylebox_override("panel", main._panel_style(0.9))
	panel.visible = false
	add_child(panel)
	panel.set_anchors_and_offsets_preset(PRESET_CENTER)
	panel.grow_horizontal = GROW_DIRECTION_BOTH
	panel.grow_vertical = GROW_DIRECTION_BOTH
	rows.add_theme_constant_override("separation", 12)
	panel.add_child(rows)
	var mm: Minimap = main.minimap
	pick("미니맵", [["auto", "자동 (농장에서만 숨김)"], ["on", "늘 보기"], ["off", "숨기기"]], mm.pick.show, func(v): mm.set_pick("show", v))
	pick("지도의 위쪽", [["north", "북쪽"], ["view", "보는 쪽"]], mm.pick.up, func(v): mm.set_pick("up", v))
	pick("지도의 자리", [["left", "왼쪽 위"], ["right", "오른쪽 위"]], mm.pick.side, func(v): mm.set_pick("side", v))
	pick("막기와 활", [["hold", "누르고 있기"], ["tap", "한 번 누르기"]], "tap" if main.fight_ui.latch else "hold", func(v): main.set_latch(v == "tap"))
	var close: Button = main._button(rows, "닫기", func(): panel.visible = false)
	close.custom_minimum_size.y = 62
	main.input.blockers.append_array([button, panel])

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
