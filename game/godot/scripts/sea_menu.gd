class_name SeaMenu
extends Control
# 원해의 빠른 메뉴 (#77). 집으로 돌아가기, 둘러보기, 배 바꾸기는 확대 지도의 도장이 대신한다 (map_sheet.gd, 사용자가 정함 2026-12-29).
# 설정에서 미니맵을 숨기면 지도를 열 길이 없으므로, 그때에만 "지도" 버튼을 보인다.

var main
var sea
var button: Button

func setup(m, s) -> void:
	main = m
	sea = s
	set_anchors_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	main.ui_root.add_child(self)
	main.ui_root.move_child(self, main.sheet.get_index()) # 지도가 버튼을 덮는다
	button = main._button(self, "지도", func(): toggle(true))
	button.custom_minimum_size = Vector2(110, 62)
	button.add_theme_font_size_override("font_size", 26)
	main.input.blockers.append(button)
	hide()

func open() -> void:
	toggle(false)
	show()

func toggle(on: bool) -> void:
	main.sheet.toggle(on)

func tour() -> void:
	toggle(false)
	main.ride.auto.wander()

func swap() -> void:
	toggle(false)
	main.ride.swap()

func home() -> void:
	toggle(false)
	main.ride.go_home()

func step(_dt := 0.0) -> void:
	button.visible = main.ride.phase == "go" and not main.minimap.wanted() and not (main.bench and main.bench.running)
	button.position = Vector2(18.0, 74.0 if main.debug_top.visible else 18.0)
