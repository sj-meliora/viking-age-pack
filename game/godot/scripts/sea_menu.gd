class_name SeaMenu
extends Control
# 원해의 빠른 메뉴 (#77). 사용자가 2026-12-28에 "집으로 복귀하는 건 퀵메뉴 같은 걸 쓰자"고 했다. 배로 집까지 가지 않고, 어장 어디에서든
# 메뉴를 열어 돌아간다. 메뉴에는 어장의 작은 지도도 함께 둔다 (Claude가 정한 결정). 지도의 위쪽이 북쪽이다.
# 지도의 물을 누르면 그곳까지 배가 스스로 가고, "둘러보기"를 누르면 어장을 끝없이 돈다 (autopilot.gd).

const SIZE := 430.0
const INK := Color(0.12, 0.14, 0.17)
var main
var sea
var button: Button
var panel: PanelContainer
var chart: TextureRect
var tally: Label
var other: Button # 다른 배로 바꾸기 (#64)
var note: Label    # 자동 항해가 가는 곳
var _shut := 0.0   # 이만큼 뒤에 메뉴를 닫는다 (초): 그어진 길을 한 번 보여 준다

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
	chart.mouse_filter = Control.MOUSE_FILTER_STOP
	chart.gui_input.connect(_tap)
	row.add_child(chart)
	var col := VBoxContainer.new()
	col.add_theme_constant_override("separation", 14)
	row.add_child(col)
	for b in [["둘러보기", tour], ["집으로 돌아가기", home], ["", swap], ["계속 있기", func(): toggle(false)]]:
		var k: Button = main._button(col, b[0], b[1])
		k.custom_minimum_size = Vector2(210, 58)
		k.add_theme_font_size_override("font_size", 26)
		main.input.blockers.append(k)
		if b[0] == "": other = k
	# 지도의 표시를 풀어 쓴다
	for q in [["○", "찾은 고기 떼", Color(1, 1, 1)], ["―", "어장의 끝", Color(1.0, 0.84, 0.36)], ["▲", "내 배", Color(0.95, 0.42, 0.28)]]:
		var line := HBoxContainer.new()
		line.add_theme_constant_override("separation", 10)
		for i in 2:
			var l := Label.new()
			l.text = q[i]
			l.add_theme_font_size_override("font_size", 22)
			l.add_theme_color_override("font_color", q[2] if i == 0 else INK)
			if i == 0:
				var bg := StyleBoxFlat.new() # 지도의 바다와 같은 바탕에 표시를 얹는다
				bg.bg_color = Color(0.19, 0.34, 0.46)
				bg.set_corner_radius_all(4)
				l.add_theme_stylebox_override("normal", bg)
				l.custom_minimum_size.x = 34.0
				l.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
			line.add_child(l)
		col.add_child(line)
	note = Label.new()
	note.add_theme_font_size_override("font_size", 22)
	note.add_theme_color_override("font_color", INK)
	note.custom_minimum_size.x = 210.0
	note.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	col.add_child(note)
	tally = Label.new()
	tally.add_theme_font_size_override("font_size", 22)
	tally.add_theme_color_override("font_color", INK)
	col.add_child(tally)
	var gap := Control.new()
	gap.size_flags_vertical = Control.SIZE_EXPAND_FILL
	col.add_child(gap)
	var from := Label.new() # 구운 땅의 높이 자료의 사용 조건 (CC BY 4.0)
	from.text = "땅의 높이 자료\n© Kartverket, CC BY 4.0"
	from.add_theme_font_size_override("font_size", 14)
	from.add_theme_color_override("font_color", Color(INK, 0.75))
	col.add_child(from)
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
	_shut = 0.0
	other.text = "낚싯배 타기" if RaidShip.on() else "레이드 배 타기"

# 지도의 한 곳을 누르면 그곳으로 간다. 뭍을 누르면 가장 가까운 물로 간다
func _tap(e: InputEvent) -> void:
	if not ((e is InputEventScreenTouch or (e is InputEventMouseButton and e.button_index == MOUSE_BUTTON_LEFT)) and e.pressed) or _shut > 0.0: return
	var c: Dictionary = sea.info.chart
	if main.ride.auto.go(Vector2(float(c.x0), float(c.z0)) + e.position / chart.size * Vector2(float(c.w), float(c.h))):
		main.show_toast("고른 곳으로 가요. 조이스틱을 밀면 멈춰요.")
		_shut = 1.4
	else: main.show_toast("그곳에는 배로 갈 수 없어요.")
	chart.accept_event()

func tour() -> void:
	if not main.ride.auto.wander(): return
	main.show_toast("어장을 둘러봐요. 조이스틱을 밀면 멈춰요.")
	_shut = 1.4

func swap() -> void:
	toggle(false)
	main.ride.swap()

func home() -> void:
	toggle(false)
	main.ride.go_home()

func step(dt := 0.0) -> void:
	if _shut > 0.0:
		_shut -= dt
		if _shut <= 0.0: toggle(false)
	var ok: bool = main.ride.phase == "go" and not (main.bench and main.bench.running)
	button.visible = ok and not main.minimap.wanted() # 미니맵이 보이면 그것을 눌러 메뉴를 연다 (#92)
	panel.position.y = 148.0 if button.visible else 74.0
	if not ok: panel.visible = false
	if panel.visible:
		chart.queue_redraw()
		var a: Autopilot = main.ride.auto
		note.text = "지도를 누르면\n그곳까지 스스로 가요" if not a.on else ("둘러보는 중이에요" if a.tour else "고른 곳까지 %d m" % (roundi(a.left / 10.0) * 10))
		var n: int = main.ride.fish.caught.size()
		tally.text = "낚은 고기 %d마리" % n if n > 0 else "낚은 고기 없음"

func at(p: Vector2) -> Vector2:
	var c: Dictionary = sea.info.chart
	return Vector2((p.x - float(c.x0)) / float(c.w), (p.y - float(c.z0)) / float(c.h)) * chart.size

func _draw_chart() -> void:
	var k := chart.size.y / float(sea.info.chart.h)
	for i in sea.flock.sites.size():
		if not sea.flock.found[i]: continue # 찾은 자리만 지도에 남는다
		var b: Array = sea.flock.sites[i]
		chart.draw_arc(at(Vector2(b[0], b[1])), float(b[2]) * k, 0.0, TAU, 40, Color(1, 1, 1, 0.9), 2.0, true)
	var edge := PackedVector2Array()
	for i in 97: edge.append(at(sea.rim(TAU * i / 96.0)))
	chart.draw_polyline(edge, Color(1.0, 0.84, 0.36, 0.9), 2.0, true)
	var a: Autopilot = main.ride.auto
	if a.on and a.path.size() > 1: # 갈 길과 고른 곳
		var way := PackedVector2Array([at(main.ride.at)])
		for q in a.path.slice(a._i + 1): way.append(at(q))
		if way.size() > 1: chart.draw_polyline(way, Color(1, 1, 1, 0.95), 2.5, true)
		chart.draw_circle(way[-1], 6.0, Color(1.0, 0.84, 0.36))
		chart.draw_arc(way[-1], 6.0, 0.0, TAU, 24, INK, 1.5, true)
	var p := at(main.ride.at)
	var f := Vector2(sin(main.ride.yaw), cos(main.ride.yaw))
	var r := Vector2(-f.y, f.x)
	chart.draw_colored_polygon(PackedVector2Array([p + f * 15.0, p - f * 9.0 + r * 8.0, p - f * 9.0 - r * 8.0]), Color(0.90, 0.30, 0.18))
