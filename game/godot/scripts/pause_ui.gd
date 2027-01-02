class_name PauseUI
extends Control
# 일시정지 (#102): 오른쪽 위의 버튼이나 안드로이드의 뒤로 가기로 열고, 다른 앱으로 넘어가면 저절로 열린다. (Claude가 정한 결정)
# - 놀이와 소리는 get_tree().paused로 멈춘다. 이 화면과 설정 창만 계속 돈다.
# - 멈춘 순간을 그림 한 장으로 찍어 깔고 3D 그리기를 끈다. 셰이더의 물과 풀이 혼자 흐르지 않고, 폰이 쉰다.

const WIDE := 18.0 + 84.0 * 2.0 # 두 버튼이 쓰는 폭 (오른쪽 끝에서)
const FADE := 0.16
const KEEP := 4 # 이어서 할 때 3D가 다시 그려질 때까지 그림을 남기는 장 수

var main
var bar := Control.new()   # 놀이 화면의 오른쪽 위: 사진과 멈춤
var button: Button
var camera: Button
var sky := SkyUI.new()     # 날짜, 때, 날씨
var on := false
var still := TextureRect.new()
var menu := Control.new()
var say := Label.new()
var items: Array[Button] = [] # 설정, 메인 화면으로
var _asleep := []          # [보이지 않는 화면, 하던 방식]
var _left := -1            # 그림을 걷기까지 남은 장 수
var _tw: Tween
var _n := 0                # 연 횟수. 빨리 닫고 다시 열어도 앞의 찍기가 이어지지 않게 한다

func setup(m) -> void:
	main = m
	process_mode = PROCESS_MODE_ALWAYS
	mouse_filter = MOUSE_FILTER_IGNORE
	set_anchors_and_offsets_preset(PRESET_FULL_RECT)
	bar.mouse_filter = MOUSE_FILTER_IGNORE
	add_child(bar)
	bar.set_anchors_and_offsets_preset(PRESET_TOP_RIGHT)
	bar.offset_left = -WIDE
	bar.offset_right = -18
	bar.offset_top = 10
	bar.offset_bottom = 10 + 78
	camera = main._button(bar, "", snap)
	button = main._button(bar, "", open)
	for b in [[camera, "camera"], [button, "pause"]]:
		Look.bare(b[0], b[1], 42.0)
		b[0].self_modulate.a = 0.85
		b[0].size = Vector2(84, 78)
		main.input.blockers.append(b[0])
	button.position.x = 84.0
	bar.add_child(sky)
	sky.setup(main)
	still.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	still.mouse_filter = MOUSE_FILTER_IGNORE
	add_child(still)
	still.set_anchors_and_offsets_preset(PRESET_FULL_RECT)
	still.hide()
	menu.mouse_filter = MOUSE_FILTER_STOP # 밑의 버튼이 눌리지 않게 한다
	add_child(menu)
	menu.set_anchors_and_offsets_preset(PRESET_FULL_RECT)
	menu.hide()
	menu.gui_input.connect(_tap)
	menu.add_child(_dim())
	say.text = "화면을 누르면 이어집니다"
	say.horizontal_alignment = HORIZONTAL_ALIGNMENT_CENTER
	say.add_theme_font_size_override("font_size", 28)
	menu.add_child(say)
	for it in [["설정", func(): main.settings_ui.panel.visible = true], ["메인 화면으로", home]]:
		var b: Button = main._button(menu, it[0], it[1])
		Look.bare(b)
		b.add_theme_font_size_override("font_size", 34)
		items.append(b)
	var d: Button = main._button(menu, "디버그", func():
		main.set_debug(not main.debug_on, true)
		close())
	Look.bare(d)
	d.self_modulate.a = 0.7
	main.btn_debug = d
	_build_date()
	menu.add_child(pick)
	pick.setup(main)
	resized.connect(_layout)
	_layout()

# 왼쪽의 메뉴와 오른쪽의 날짜 뒤를 어둡게 한다
func _dim() -> TextureRect:
	var g := Gradient.new()
	g.offsets = PackedFloat32Array([0.0, 0.38, 0.72, 1.0])
	g.colors = PackedColorArray([Color(Look.INK, 0.74), Color(Look.INK, 0.48), Color(Look.INK, 0.76), Color(Look.INK, 0.88)])
	var t := GradientTexture2D.new()
	t.gradient = g
	t.width = 256
	t.height = 4
	var r := TextureRect.new()
	r.texture = t
	r.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	r.mouse_filter = MOUSE_FILTER_IGNORE
	r.set_anchors_and_offsets_preset(PRESET_FULL_RECT)
	return r

# ---------------------------------------------------------------- 날짜와 감을 곳 (#103)

const ROW := 84.0      # 한 줄의 높이
const COL := 340.0     # 목록의 폭
const LIST := 204.0    # 목록이 시작하는 높이
const HOLD := 0.55     # 이만큼 눌러야 감긴다(초). 감은 날은 되돌리지 못한다

var date := Control.new()
var skips := {}        # "day", "month" -> 버튼
var pick := MonthPick.new() # "몇 달 뒤"가 여는, 달을 고르는 화면
var _held := {"day": 0.0, "month": 0.0}
var _nudge := 0.0      # 짧게 눌렀을 때 "길게 누르세요"를 띄우는 남은 시간

func _build_date() -> void:
	date.mouse_filter = MOUSE_FILTER_IGNORE
	menu.add_child(date)
	date.draw.connect(_draw_date)
	for k in ["day", "month"]:
		var b: Button = main._button(date, "", func(): if k == "month": pick.open())
		Look.bare(b)
		b.button_up.connect(func(): if k == "day" and _held[k] < HOLD: _nudge = 1.6)
		b.draw.connect(func(): _draw_skip(b, k))
		skips[k] = b

func _draw_date() -> void:
	var cal: Calendar = main.cal
	var med := get_theme_default_font()
	var right := date.size.x
	var put := func(f: Font, t: String, y: float, s: int, c: Color) -> void:
		date.draw_string(f, Vector2(right - f.get_string_size(t, HORIZONTAL_ALIGNMENT_LEFT, -1, s).x, y), t, HORIZONTAL_ALIGNMENT_LEFT, -1, s, c)
	put.call(med, cal.year_text(), 26.0, 26, Look.GOLD)
	put.call(DateUI.THIN, Calendar.date_text(cal.day), 110.0, 78, Color.WHITE)
	put.call(med, cal.hour_text(), 152.0, 26, Color(1, 1, 1, 0.8))
	if not cal.can_skip(): put.call(med, "농장에서만 건너뛸 수 있습니다", LIST + 32.0, 20, Color(1, 1, 1, 0.45))

func _draw_skip(b: Button, k: String) -> void:
	var med := get_theme_default_font()
	var u: float = clampf(_held[k] / HOLD, 0.0, 1.0)
	var ink := Look.GOLD if u > 0.0 or b.is_pressed() else Color(1, 1, 1, 0.95)
	var y := b.size.y * 0.5 + 10.0
	b.draw_line(Vector2(0, 0), Vector2(b.size.x, 0), Color(1, 1, 1, 0.16), 1.0)
	if u > 0.0: b.draw_line(Vector2(0, b.size.y - 1.0), Vector2(b.size.x * u, b.size.y - 1.0), Look.GOLD, 3.0)
	b.draw_string(med, Vector2(0, y), "다음 날" if k == "day" else "몇 달 뒤", HORIZONTAL_ALIGNMENT_LEFT, -1, 28, ink)
	var t := "%d일 아침" % Calendar.month_day(main.cal.after(1)[1]).y if k == "day" else "%d월부터" % Calendar.month_day(main.cal.after(main.cal.to_month())[1]).x
	var told := k == "day" and _nudge > 0.0 # 짧게 눌렀을 때만 알려 준다
	if told: t = "길게 누르세요"
	var n := 1 if k == "day" else 2
	b.draw_string(med, Vector2(b.size.x - 62.0 - med.get_string_size(t, HORIZONTAL_ALIGNMENT_LEFT, -1, 23).x, y - 2.0), t, HORIZONTAL_ALIGNMENT_LEFT, -1, 23, Look.GOLD if told else Color(1, 1, 1, 0.58))
	for i in n:
		var x := b.size.x - 12.0 - (n - 1 - i) * 13.0
		b.draw_polyline(PackedVector2Array([Vector2(x - 9.0, y - 19.0), Vector2(x, y - 10.0), Vector2(x - 9.0, y - 1.0)]), ink, 2.4, true)

func _tick_date(dt: float) -> void:
	_nudge = maxf(_nudge - dt, 0.0)
	for k in skips:
		var b: Button = skips[k]
		b.visible = main.cal.can_skip()
		_held[k] = _held[k] + dt if k == "day" and b.visible and b.is_pressed() else 0.0
		b.queue_redraw()
		if _held[k] >= HOLD:
			_held[k] = 0.0
			close()
			main.cal.skip(k)
			return
	date.queue_redraw()

func _layout() -> void:
	var left := maxf(76.0, Look.inset(self).x + 24.0)
	var h := maxf(92.0, 9.7 * main.act_ui._mm()) # 엄지로 누를 크기 (interact_ui.gd의 MM)
	for i in items.size():
		# 누르는 자리를 글자의 폭에 맞춘다. 옆을 눌렀을 때 메인 화면으로 가지 않고 이어지게 한다
		items[i].size = Vector2(items[i].get_theme_default_font().get_string_size(items[i].text, HORIZONTAL_ALIGNMENT_LEFT, -1, 34).x + 48.0, h)
		items[i].position = Vector2(left - 24.0, 40.0 + i * h) # 엄지가 쉬는 아래쪽을 피해 왼쪽 위에 둔다
	say.size = Vector2(size.x, 40)
	say.position = Vector2(0, size.y * 0.86 - 20.0)
	# 오른쪽: 날짜와 감을 곳
	var ins := maxf(76.0, Look.inset(self).y + 24.0)
	date.size = Vector2(COL + 120.0, 460.0)
	date.position = Vector2(size.x - ins - date.size.x, maxf(size.y * 0.5 - 212.0, 60.0))
	for i in 2:
		skips[["day", "month"][i]].size = Vector2(COL, ROW)
		skips[["day", "month"][i]].position = Vector2(date.size.x - COL, LIST + i * ROW)
	main.btn_debug.size = Vector2(130, 78)
	main.btn_debug.position = Vector2(left - 35.0, 40.0 + items.size() * h + 8.0)

# 아무 데나 누르면 이어진다 (사용자가 정함, 2026-12-31): "계속하기"를 따로 두었더니 "메인 화면으로"를 잘못 누르는 일이 잦았다.
# 뗄 때 이어서, 누른 손가락이 조이스틱이나 카메라를 잡지 않는다. 설정이 떠 있으면 설정만 닫는다
var _down := false
func _tap(e: InputEvent) -> void:
	# 폰에서는 손가락(ScreenTouch)만 온다. 마우스로 바꾸어 주는 기능은 꺼져 있다 (project.godot)
	if not (e is InputEventScreenTouch or (e is InputEventMouseButton and e.button_index == MOUSE_BUTTON_LEFT)): return
	if e.pressed: _down = true
	elif _down:
		_down = false
		back()

func can() -> bool:
	return main.booted and not on and not main.dates.busy() and not main.at_title() and not (main.bench != null and main.bench.running)

func open() -> void:
	if not can(): return
	on = true
	_down = false
	_left = -1
	main.input.asleep = true # 누르고 있던 손가락을 놓는다
	main.act_ui.press_i = -1
	main.cal.save()
	get_tree().paused = true
	bar.hide()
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
	still.texture = ImageTexture.create_from_image(get_viewport().get_texture().get_image())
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
	pick.hide()
	_thaw()
	_left = KEEP
	menu.hide()
	bar.show()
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

# 사진: 메뉴를 거치지 않고 바로 찍는다 (사용자가 정함, 2026-12-31). 저장하는 동안 또 누른 것은 버린다
var _busy := false
func snap() -> void:
	if _busy: return
	_busy = true
	await main.take_photo(false)
	_busy = false

# 뒤로 가기: 가장 위에 뜬 것부터 닫는다. 놀이에서는 멈추고, 메인 화면에서는 앱을 닫는다
func back() -> void:
	if not main.booted: return
	if main.settings_ui.panel.visible: main.settings_ui.panel.hide()
	elif on and pick.visible: pick.hide()
	elif on: close()
	elif main.result_panel.visible: main.result_panel.hide()
	elif main.sheet.visible: main.sheet.toggle(false)
	elif main.at_title(): get_tree().quit()
	else: open()

func _notification(what: int) -> void:
	if main == null: return
	if what == NOTIFICATION_WM_GO_BACK_REQUEST: back()
	elif what == NOTIFICATION_APPLICATION_PAUSED:
		if main.cal != null: main.cal.save()
		open()

func _unhandled_key_input(e: InputEvent) -> void:
	if e.is_action_pressed("ui_cancel"): back()

func _process(dt: float) -> void:
	if on and menu.visible and not pick.visible and not main.settings_ui.panel.visible: _tick_date(dt)
	if on: for c in items + [main.btn_debug, say, date]: c.visible = not main.settings_ui.panel.visible and not pick.visible
	if _left > 0:
		_left -= 1
		if _left == 0:
			still.hide()
			still.texture = null
