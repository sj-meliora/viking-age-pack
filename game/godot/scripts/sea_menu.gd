class_name SeaMenu
extends Control
# 원해의 빠른 메뉴 (#77). 사용자가 2026-12-28에 "집으로 복귀하는 건 퀵메뉴 같은 걸 쓰자"고 했다. 배로 집까지 가지 않고, 어장 어디에서든
# 메뉴를 열어 돌아간다. "둘러보기"를 누르면 어장을 끝없이 돈다 (autopilot.gd). 지도는 미니맵이 맡는다 (minimap.gd, #93): 사용자가 지도에서 버튼과
# 범례, 설명을 빼라고 해서, 지도에 붙어 있던 버튼만 여기에 남겼다.

var main
var sea
var button: Button
var panel: PanelContainer
var other: Button # 다른 배로 바꾸기 (#64)

func setup(m, s) -> void:
	main = m
	sea = s
	set_anchors_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	main.ui_root.add_child(self)
	button = main._button(self, "메뉴", func(): toggle(not panel.visible))
	button.custom_minimum_size = Vector2(110, 58)
	button.add_theme_font_size_override("font_size", 25)
	panel = PanelContainer.new()
	panel.add_theme_stylebox_override("panel", main._panel_style(0.86))
	add_child(panel)
	var col := VBoxContainer.new()
	col.add_theme_constant_override("separation", 12)
	panel.add_child(col)
	for b in [["둘러보기", tour], ["집으로 돌아가기", home], ["", swap]]:
		var k: Button = main._button(col, b[0], b[1])
		k.custom_minimum_size = Vector2(230, 60)
		k.add_theme_font_size_override("font_size", 26)
		if b[0] == "": other = k
	var from := Label.new() # 구운 땅의 높이 자료의 사용 조건 (CC BY 4.0)
	from.text = "땅의 높이 자료 © Kartverket, CC BY 4.0"
	from.add_theme_font_size_override("font_size", 13)
	from.add_theme_color_override("font_color", Color(0.12, 0.14, 0.17, 0.75))
	col.add_child(from)
	main.input.blockers.append_array([button, panel])
	hide()

func open() -> void:
	toggle(false)
	show()

func toggle(on: bool) -> void:
	panel.visible = on
	other.text = "낚싯배 타기" if RaidShip.on() else "레이드 배 타기"

func tour() -> void:
	toggle(false)
	if main.ride.auto.wander(): main.show_toast("어장을 둘러봐요. 조이스틱을 밀면 멈춰요.")

func swap() -> void:
	toggle(false)
	main.ride.swap()

func home() -> void:
	toggle(false)
	main.ride.go_home()

func step(_dt := 0.0) -> void:
	button.visible = main.ride.phase == "go" and not (main.bench and main.bench.running)
	if not button.visible: panel.visible = false
	# 미니맵이 왼쪽에 있으면 그 바로 아래에 둔다. 미니맵이 커지면 함께 내려간다
	var mm: Minimap = main.minimap
	var y: float = mm.position.y + mm.size.y + 12.0 if mm.wanted() and mm.pick.side == "left" else (74.0 if main.debug_top.visible else 18.0)
	button.position = Vector2(18.0, y)
	panel.position = Vector2(18.0 + button.size.x + 12.0, y)
