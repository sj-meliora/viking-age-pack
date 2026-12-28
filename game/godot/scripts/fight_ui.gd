class_name FightUI
extends Control
# 싸움의 버튼 (#68). 사용자가 정했다: 활은 메뉴처럼 하나씩 누르지 않고 능동적으로 당기고 놓으며, 방패를 들고 막다가 공격을 누르면 친다.
# 지금은 수련장(training.gd)에서 쓰고, 나중의 전투도 이것을 쓴다. 모양과 수치는 Claude가 정한 결정이다.
# - 활: 누르고 있으면 당기고, 그 손가락을 끌어 겨누고, 떼면 쏜다. 위의 "거두기"에서 떼면 쏘지 않는다.
# - 막기: 누르고 있는 동안 든다. 베기는 댄 순간에 나간다. 막기를 누른 엄지를 베기로 밀어도 베고, 방패는 떼기 전까지 든 채다.
# - 누르고 있기 어려운 사람을 위해 "한 번 누르기"로 바꿀 수 있다(latch): 막기는 켜고 끄고, 활은 한 번에 당기고 다시 누르면 쏜다.

signal pressed(id: String)
signal released(id: String, go: bool) # go가 거짓이면 그만둔 것이다

const R_MM := {"cut": 8.2, "guard": 7.2, "bow": 8.6, "drop": 7.0} # 반지름(mm)
const TEXT := {"cut": "베기", "guard": "막기", "bow": "활", "drop": "거두기"}
const HELP := {"pell": "막기를 누른 채 베기 · 조이스틱을 밀면 그만두기", "bow": "누른 채 끌어 겨누고, 떼면 쏘기 · 조이스틱을 밀면 그만두기"}
const HELP_LATCH := {"pell": "막기를 눌러 들고 내리기 · 조이스틱을 밀면 그만두기", "bow": "눌러 당기고, 화면을 끌어 겨누고, 다시 눌러 쏘기"}

var input: PlayerInput
var latch := false
var mode := ""        # "", pell, bow
var pads := {}        # 이름 → Control (여기서 시작한 터치는 카메라를 돌리지 않는다)
var fingers := {}     # 손가락 → {id: 누른 버튼, at: 지난 자리, on: 지금 베기 위에 있는가}
var held := {}        # 이름 → 켜져 있는가
var alpha := 0.0
var help := 0.0       # 도움말의 남은 시간
var ready_k := 0.0    # 활이 당겨진 정도 (0~1)
var last := ""
var helped := {}

func setup(i: PlayerInput) -> void:
	input = i
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	for k in R_MM:
		var c := Control.new()
		c.mouse_filter = Control.MOUSE_FILTER_IGNORE
		c.visible = false
		add_child(c)
		pads[k] = c
		if k != "drop": input.blockers.append(c)

func is_held(id: String) -> bool:
	return held.get(id, false)

func set_latch(v: bool) -> void:
	drop_all()
	latch = v
	helped.clear()

# 누르고 있던 것을 모두 그만둔다. 활은 쏘지 않는다
func drop_all() -> void:
	fingers.clear()
	for k in held.keys(): _off(k, false)

func update(dt: float, m: String, mm: float, drawn := 0.0) -> void:
	ready_k = drawn
	if m != mode:
		drop_all()
		mode = m
		if m != "":
			last = m
			help = 0.0 if helped.has(m) else 7.0
			helped[m] = true
	alpha = move_toward(alpha, 1.0 if mode != "" else 0.0, dt / 0.16)
	help = maxf(help - dt, 0.0)
	var y := size.y * (1.0 - lerpf(0.18, 0.30, smoothstep(85.0, 130.0, size.y / mm)))
	var edge := InteractUI.EDGE
	var a := Vector2(size.x - edge - R_MM.cut * mm, y)
	_put("cut", a, mm, mode == "pell")
	_put("guard", a + Vector2(-18.0, -2.5) * mm, mm, mode == "pell")
	var b := Vector2(size.x - edge - (R_MM.bow + 7.0) * mm, y - 1.5 * mm) # 오른쪽으로도 끌 틈을 둔다
	_put("bow", b, mm, mode == "bow")
	_put("drop", Vector2(b.x, maxf(size.y * 0.27, 118.0 + R_MM.drop * mm)), mm, mode == "bow" and is_held("bow"))
	queue_redraw()

func _put(k: String, c: Vector2, mm: float, on: bool) -> void:
	var r: float = R_MM[k] * mm
	if input.swapped: c.x = size.x - c.x
	pads[k].size = Vector2.ONE * r * 2.0
	pads[k].position = c - Vector2.ONE * r
	pads[k].visible = on

func _over(k: String, q: Vector2, slop := 1.0) -> bool:
	return pads[k].visible and q.distance_to(pads[k].get_rect().get_center()) < pads[k].size.x * 0.5 * slop

func _on(k: String) -> void:
	held[k] = true
	pressed.emit(k)

func _off(k: String, go: bool) -> void:
	if not is_held(k): return
	held[k] = false
	released.emit(k, go)

func _down(id: int, q: Vector2) -> void:
	if not is_visible_in_tree(): return
	if latch and _over("drop", q):
		_off("bow", false)
		return
	for k in ["cut", "guard", "bow"]:
		if not _over(k, q, 1.1): continue
		for f in fingers.values():
			if f.id == k: return
		fingers[id] = {"id": k, "at": q, "on": k == "cut"}
		if latch and k != "cut" and is_held(k): _off(k, true)
		else: _on(k)
		return

func _move(id: int, q: Vector2) -> void:
	if not fingers.has(id): return
	var f: Dictionary = fingers[id]
	if f.id == "bow": input.look_delta += q - f.at # 당긴 손가락으로 겨눈다
	elif f.id == "guard":
		var on := _over("cut", q, 1.0 if not f.on else 1.15)
		if on and not f.on: pressed.emit("cut") # 엄지를 베기로 밀었다. 들어갈 때마다 한 번이다
		f.on = on
	f.at = q

func _up(id: int, q: Vector2, broken := false) -> void:
	if not fingers.has(id): return
	var k: String = fingers[id].id
	fingers.erase(id)
	if k == "cut": held[k] = false
	elif not latch or broken: _off(k, not broken and not (k == "bow" and _over("drop", q, 1.15)))

func _input(e: InputEvent) -> void:
	if mode == "" and fingers.is_empty(): return
	if e is InputEventScreenTouch:
		var q := input._to_local(e.position)
		if e.pressed and not e.canceled: _down(e.index, q)
		else: _up(e.index, q, e.canceled)
	elif e is InputEventScreenDrag: _move(e.index, input._to_local(e.position))
	elif e is InputEventMouse and e.device != InputEvent.DEVICE_ID_EMULATION:
		var q := input._to_local(e.position)
		if e is InputEventMouseMotion: _move(-1, q)
		elif e is InputEventMouseButton and e.button_index == MOUSE_BUTTON_LEFT:
			if e.pressed: _down(-1, q)
			else: _up(-1, q)

func _notification(what: int) -> void:
	if what == NOTIFICATION_APPLICATION_PAUSED or what == NOTIFICATION_APPLICATION_FOCUS_OUT: drop_all() # 전화가 오면 손을 뗀 것을 듣지 못한다

func _draw() -> void:
	if alpha <= 0.0: return
	var font := get_theme_default_font()
	var a := smoothstep(0.0, 1.0, alpha)
	for k in (["guard", "cut"] if last == "pell" else ["bow", "drop"]):
		if k == "drop" and not is_held("bow"): continue
		var c: Vector2 = pads[k].get_rect().get_center()
		var r: float = pads[k].size.x * 0.5
		var hot := is_held(k)
		for f in fingers.values():
			if k == "cut" and f.on: hot = true
			if k == "drop" and _over("drop", f.at, 1.15): hot = true
		draw_circle(c, r, Color(0.92, 0.90, 0.84, 0.86 * a) if hot else Color(0.09, 0.09, 0.08, 0.56 * a), true, -1.0, true)
		draw_arc(c, r, 0.0, TAU, 56, Color(1, 1, 1, (0.9 if k in ["cut", "bow"] else 0.6) * a), 3.0 if k in ["cut", "bow"] else 2.0, true)
		if k == "bow" and hot and ready_k > 0.0: # 당긴 만큼 테가 차고, 다 차면 쏠 수 있다
			draw_arc(c, r + 9.0, -PI / 2.0, -PI / 2.0 + TAU * ready_k, 56, Color(1.0, 0.86, 0.45, a) if ready_k >= 1.0 else Color(1, 1, 1, 0.8 * a), 6.0, true)
		var fs := int(r * (0.50 if k in ["cut", "guard"] else 0.60 if k == "bow" else 0.40))
		var w := font.get_string_size(TEXT[k], HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
		draw_string(font, c + Vector2(-w * 0.5, (font.get_ascent(fs) - font.get_descent(fs)) * 0.5), TEXT[k], HORIZONTAL_ALIGNMENT_LEFT, -1, fs, Color(0.1, 0.1, 0.09, a) if hot else Color(1, 1, 1, a))
	var ha := a * smoothstep(0.0, 0.6, help)
	if ha <= 0.0 or mode == "": return
	var s: String = (HELP_LATCH if latch else HELP)[mode]
	var w := font.get_string_size(s, HORIZONTAL_ALIGNMENT_LEFT, -1, 24).x
	var at := Vector2((size.x - w) * 0.5, size.y - 40.0)
	var plate := StyleBoxFlat.new()
	plate.set_corner_radius_all(10)
	plate.bg_color = Color(0.09, 0.09, 0.08, 0.55 * ha)
	draw_style_box(plate, Rect2(at.x - 16.0, at.y - font.get_ascent(24) - 6.0, w + 32.0, font.get_height(24) + 12.0))
	draw_string(font, at, s, HORIZONTAL_ALIGNMENT_LEFT, -1, 24, Color(1, 1, 1, ha))
