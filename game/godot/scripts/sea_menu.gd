class_name SeaMenu
extends Control
# 원해의 빠른 메뉴 (#77). 사용자가 2026-12-28에 "집으로 복귀하는 건 퀵메뉴 같은 걸 쓰자"고 했다. 배로 집까지 가지 않고, 어장 어디에서든
# 메뉴를 열어 돌아간다. 메뉴에는 어장의 작은 지도도 함께 둔다 (Claude가 정한 결정). 지도의 위쪽이 북쪽이다.

const SIZE := 430.0
var main
var sea
var button: Button
var panel: PanelContainer
var chart: TextureRect

func setup(m, s) -> void:
	main = m
	sea = s
	set_anchors_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	main.ui_root.add_child(self)
	button = main._button(self, "메뉴", func(): toggle(not panel.visible))
	button.position = Vector2(18, 74)
	button.custom_minimum_size = Vector2(128, 62)
	button.add_theme_font_size_override("font_size", 28)
	panel = PanelContainer.new()
	panel.add_theme_stylebox_override("panel", main._panel_style(0.86))
	panel.position = Vector2(18, 148)
	add_child(panel)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 16)
	panel.add_child(row)
	chart = TextureRect.new()
	chart.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	chart.stretch_mode = TextureRect.STRETCH_SCALE
	chart.draw.connect(_draw_chart)
	row.add_child(chart)
	var col := VBoxContainer.new()
	col.add_theme_constant_override("separation", 14)
	row.add_child(col)
	for b in [["집으로 돌아가기", home], ["계속 있기", func(): toggle(false)]]:
		var k: Button = main._button(col, b[0], b[1])
		k.custom_minimum_size = Vector2(210, 70)
		k.add_theme_font_size_override("font_size", 26)
		main.input.blockers.append(k)
	main.input.blockers.append_array([button, panel])
	hide()

func open() -> void:
	if chart.texture == null:
		var c: Dictionary = sea.info.chart
		chart.texture = load("res://assets/terrain/offshore-chart.png")
		chart.custom_minimum_size = Vector2(SIZE * float(c.w) / float(c.h), SIZE)
	toggle(false)
	show()

func toggle(on: bool) -> void:
	panel.visible = on

func home() -> void:
	toggle(false)
	main.ride.go_home()

func step() -> void:
	button.visible = main.ride.phase == "go" and not (main.bench and main.bench.running)
	if not button.visible: panel.visible = false
	if panel.visible: chart.queue_redraw()

func at(p: Vector2) -> Vector2:
	var c: Dictionary = sea.info.chart
	return Vector2((p.x - float(c.x0)) / float(c.w), (p.y - float(c.z0)) / float(c.h)) * chart.size

func _draw_chart() -> void:
	var k := chart.size.y / float(sea.info.chart.h)
	for b in sea.info.banks:
		chart.draw_arc(at(Vector2(b[0], b[1])), float(b[2]) * k, 0.0, TAU, 40, Color(1, 1, 1, 0.9), 2.0, true)
	var edge := PackedVector2Array()
	for i in 97: edge.append(at(sea.rim(TAU * i / 96.0)))
	chart.draw_polyline(edge, Color(1.0, 0.84, 0.36, 0.9), 2.0, true)
	var p := at(main.ride.at)
	var f := Vector2(sin(main.ride.yaw), cos(main.ride.yaw))
	var r := Vector2(-f.y, f.x)
	chart.draw_colored_polygon(PackedVector2Array([p + f * 15.0, p - f * 9.0 + r * 8.0, p - f * 9.0 - r * 8.0]), Color(0.90, 0.30, 0.18))
