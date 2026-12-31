class_name PauseUI
extends Control
# 일시정지 (#102): 오른쪽 위의 버튼이나 안드로이드의 뒤로 가기로 열고, 다른 앱으로 넘어가면 저절로 열린다. (Claude가 정한 결정)
# - 놀이와 소리는 get_tree().paused로 멈춘다. 이 화면과 설정 창만 계속 돈다.
# - 멈춘 순간을 그림 한 장으로 찍어 깔고 3D 그리기를 끈다. 셰이더의 물과 풀이 혼자 흐르지 않고, 폰이 쉰다.
# - "사진"은 그 그림을 저장한다. 놀이의 버튼이 들어가지 않는다.

const FADE := 0.16
const KEEP := 4 # 이어서 할 때 3D가 다시 그려질 때까지 그림을 남기는 장 수

var main
var button: Button         # 놀이 화면의 오른쪽 위
var on := false
var still := TextureRect.new()
var menu := Control.new()
var note := Label.new()
var items: Array[Button] = []
var shot: Image = null
var _asleep := []          # [보이지 않는 화면, 하던 방식]
var _left := -1            # 그림을 걷기까지 남은 장 수
var _tw: Tween
var _n := 0                # 연 횟수. 빨리 닫고 다시 열어도 앞의 찍기가 이어지지 않게 한다

func setup(m) -> void:
	main = m
	process_mode = PROCESS_MODE_ALWAYS
	mouse_filter = MOUSE_FILTER_IGNORE
	set_anchors_and_offsets_preset(PRESET_FULL_RECT)
	button = main._button(self, "", open)
	Look.bare(button, "pause", 42.0)
	button.self_modulate.a = 0.85
	button.set_anchors_and_offsets_preset(PRESET_TOP_RIGHT)
	button.offset_left = -18 - 96
	button.offset_right = -18
	button.offset_top = 10
	button.offset_bottom = 10 + 78
	still.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	still.mouse_filter = MOUSE_FILTER_IGNORE
	add_child(still)
	still.set_anchors_and_offsets_preset(PRESET_FULL_RECT)
	still.hide()
	menu.mouse_filter = MOUSE_FILTER_STOP # 밑의 버튼이 눌리지 않게 한다
	add_child(menu)
	menu.set_anchors_and_offsets_preset(PRESET_FULL_RECT)
	menu.hide()
	menu.add_child(_dim())
	for it in [["계속하기", close], ["사진", photo], ["설정", func(): main.settings_ui.panel.visible = true], ["메인 화면으로", home]]:
		var b: Button = main._button(menu, it[0], it[1])
		Look.bare(b)
		b.alignment = HORIZONTAL_ALIGNMENT_LEFT
		b.add_theme_font_size_override("font_size", 34)
		items.append(b)
	items[0].draw.connect(func(): items[0].draw_line(Vector2(0, items[0].size.y - 12), Vector2(300, items[0].size.y - 12), Look.GOLD, 2.0, true))
	var d: Button = main._button(menu, "디버그", func():
		main.set_debug(not main.debug_on, true)
		close())
	Look.bare(d)
	d.self_modulate.a = 0.7
	main.btn_debug = d
	note.add_theme_font_size_override("font_size", 24)
	menu.add_child(note)
	main.input.blockers.append(button)
	resized.connect(_layout)
	_layout()

func _dim() -> TextureRect:
	var g := Gradient.new()
	g.set_color(0, Color(Look.INK, 0.86))
	g.set_color(1, Color(Look.INK, 0.42))
	var t := GradientTexture2D.new()
	t.gradient = g
	t.fill_to = Vector2(0.75, 0.0)
	t.width = 256
	t.height = 4
	var r := TextureRect.new()
	r.texture = t
	r.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	r.mouse_filter = MOUSE_FILTER_IGNORE
	r.set_anchors_and_offsets_preset(PRESET_FULL_RECT)
	return r

func _layout() -> void:
	var left := maxf(76.0, Look.inset(self).x + 24.0)
	var h := maxf(92.0, 9.7 * main.act_ui._mm()) # 엄지로 누를 크기 (interact_ui.gd의 MM)
	for i in items.size():
		items[i].size = Vector2(420, h)
		items[i].position = Vector2(left, size.y * 0.5 + (i - items.size() * 0.5) * h)
	note.position = Vector2(left + 440.0, items[1].position.y + h * 0.5 - 17.0)
	main.btn_debug.size = Vector2(130, 78)
	main.btn_debug.position = Vector2(size.x - 18.0 - 130.0, size.y - 18.0 - 78.0)

func can() -> bool:
	return main.booted and not on and not main.at_title() and not (main.bench != null and main.bench.running)

func open() -> void:
	if not can(): return
	on = true
	_left = -1
	note.text = ""
	shot = null
	main.input.asleep = true # 누르고 있던 손가락을 놓는다
	main.act_ui.press_i = -1
	get_tree().paused = true
	button.hide()
	_n += 1
	var n := _n
	if DisplayServer.get_name() != "headless": await _freeze(n)
	if not on or n != _n: return # 찍는 사이에 닫았다
	menu.modulate.a = 0.0
	menu.show()
	_fade(1.0)

func _fade(to: float) -> void:
	if _tw: _tw.kill()
	_tw = create_tween()
	_tw.tween_property(menu, "modulate:a", to, FADE)

func _freeze(n: int) -> void:
	main.ui_layer.hide()
	for i in 2: await RenderingServer.frame_post_draw
	if n != _n: return
	main.ui_layer.show()
	if not on: return
	shot = get_viewport().get_texture().get_image()
	still.texture = ImageTexture.create_from_image(shot)
	still.show()
	get_viewport().disable_3d = true
	for v: SubViewport in main.find_children("*", "SubViewport", true, false):
		_asleep.append([v, v.render_target_update_mode])
		v.render_target_update_mode = SubViewport.UPDATE_DISABLED

func _thaw() -> void:
	get_viewport().disable_3d = false
	for a in _asleep: if is_instance_valid(a[0]): a[0].render_target_update_mode = a[1]
	_asleep.clear()

func close() -> void:
	if not on: return
	on = false
	main.settings_ui.panel.hide()
	_thaw()
	_left = KEEP
	menu.hide()
	button.show()
	main.pace_last_us = 0 # 멈춰 있던 시간을 늦은 장으로 세지 않는다
	get_tree().paused = false
	main.input.asleep = false

func home() -> void:
	close()
	main.sheet.toggle(false)
	main.walker.stop()
	main.talk.cancel()
	main.use.cancel()
	main.ride.cancel()
	main.hush()
	main.open_title() # 어둠에서 다시 열리므로 자리를 옮기는 것이 보이지 않는다

func photo() -> void:
	if shot == null: return
	var name := "herowalk-%s.png" % Time.get_datetime_string_from_system(false, false).replace("-", "").replace(":", "").replace("T", "-")
	note.text = main.save_picture(shot.save_png_to_buffer(), name).msg

# 뒤로 가기: 가장 위에 뜬 것부터 닫는다. 놀이에서는 멈추고, 메인 화면에서는 앱을 닫는다
func back() -> void:
	if not main.booted: return
	if main.settings_ui.panel.visible: main.settings_ui.panel.hide()
	elif on: close()
	elif main.result_panel.visible: main.result_panel.hide()
	elif main.sheet.visible: main.sheet.toggle(false)
	elif main.at_title(): get_tree().quit()
	else: open()

func _notification(what: int) -> void:
	if main == null: return
	if what == NOTIFICATION_WM_GO_BACK_REQUEST: back()
	elif what == NOTIFICATION_APPLICATION_PAUSED: open()

func _unhandled_key_input(e: InputEvent) -> void:
	if e.is_action_pressed("ui_cancel"): back()

func _process(_dt: float) -> void:
	if on: for c in items + [main.btn_debug, note]: c.visible = not main.settings_ui.panel.visible
	if _left > 0:
		_left -= 1
		if _left == 0:
			still.hide()
			still.texture = null
