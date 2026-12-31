class_name PlayerInput
extends Control
# 조작: 화면의 한쪽 절반은 떠 있는 조이스틱(움직이기), 다른 쪽 절반은 끌어서 카메라를 돌린다.
# 기본은 왼쪽이 조이스틱이고, 버튼으로 좌우를 바꿀 수 있다. 두 손가락을 벌리고 좁혀서 카메라를 당기고 민다.
# 데스크톱에서는 WASD나 화살표와 Shift(뛰기), 마우스 끌기와 휠도 된다. (Claude가 정한 결정)

const GOLD := Color(0.93, 0.85, 0.66) # 메인 화면의 금빛과 같다
const INK := Color(0.03, 0.04, 0.055) # 눈밭에서도 흰 선이 보이게 하는 어두운 바탕
const REST_R := 0.29 # 가만히 있을 때의 작은 동그라미 (radius의 몇 배)
const OPEN_S := 0.13 # 고리가 펴지고 접히는 시간(초)
const DEAD := 0.14 # 이보다 덜 밀면 서 있는다
const RUN_AT := 0.76 # 이보다 더 밀면 뛴다 (고리가 금빛이 된다)

var swapped := false
var stick = null # {id, c: 받침의 가운데, d: 손가락까지의 거리}
var look := {} # 손가락 번호 -> 지난 자리
var look_delta := Vector2.ZERO
var zoom := 1.0
var used := false
var asleep := false: # 메인 화면이 떠 있는 동안에는 조이스틱과 화면 돌리기를 받지 않는다
	set(v):
		asleep = v
		stick = null
		set_process(true)
		look.clear()
		look_delta = Vector2.ZERO
		zoom = 1.0
var override = null # 시험에서 조이스틱의 값을 직접 넣는다
var blockers: Array[Control] = [] # 이 위에서 시작한 터치는 조작으로 쓰지 않는다 (버튼)
var radius := 75.0
var rest := Vector2.ZERO
var open := 0.0 # 고리가 펴진 정도 (0은 작은 동그라미, 1은 큰 고리)
var warm := 0.0 # 금빛이 된 정도
var ring_c := Vector2.ZERO # 고리의 가운데. 손을 떼면 그 자리에서 접힌다

func _ready() -> void:
	mouse_filter = Control.MOUSE_FILTER_IGNORE
	set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	resized.connect(_layout)
	_layout()

func _layout() -> void:
	var s := size
	radius = clampf(minf(s.x, s.y) * 0.18, 60.0, 95.0)
	var x := maxf(s.x * 0.15, radius * 1.6)
	rest = Vector2(s.x - x if swapped else x, s.y - maxf(s.y * 0.3, radius * 1.6))
	queue_redraw()

func set_swapped(v: bool) -> void:
	swapped = v
	_layout()

func _is_stick_side(x: float) -> bool:
	var left := x < size.x / 2.0
	return not left if swapped else left

func _blocked(p: Vector2) -> bool:
	for b in blockers:
		if b.is_visible_in_tree() and b.get_global_rect().has_point(p): return true
	return false

func _input(e: InputEvent) -> void:
	if asleep: return
	if e is InputEventScreenTouch:
		var p := _to_local(e.position)
		if e.pressed:
			if _blocked(p): return
			used = true
			if _is_stick_side(p.x) and stick == null:
				# 받침이 화면 밖으로 나가지 않게 한다
				var c := Vector2(clampf(p.x, radius + 8, size.x - radius - 8), clampf(p.y, radius + 8, size.y - radius - 8))
				stick = {"id": e.index, "c": c, "d": p - c}
				ring_c = c
				set_process(true)
			else:
				look[e.index] = p
			queue_redraw()
		else:
			if stick != null and stick.id == e.index:
				stick = null
				set_process(true)
			look.erase(e.index)
	elif e is InputEventScreenDrag:
		var p := _to_local(e.position)
		if stick != null and stick.id == e.index:
			stick.d = p - stick.c
			set_process(true)
			return
		if not look.has(e.index): return
		if look.size() == 2:
			var ks := look.keys()
			var other: Vector2 = look[ks[0] if ks[1] == e.index else ks[1]]
			var before := other.distance_to(look[e.index])
			var after := other.distance_to(p)
			if before > 10 and after > 10: zoom *= before / after
			look[e.index] = p
			return
		look_delta += p - look[e.index]
		look[e.index] = p
	elif e is InputEventMouseButton and e.pressed:
		if e.button_index == MOUSE_BUTTON_WHEEL_UP: zoom *= 0.9
		elif e.button_index == MOUSE_BUTTON_WHEEL_DOWN: zoom /= 0.9
	elif e is InputEventKey:
		used = true

func _to_local(p: Vector2) -> Vector2:
	return get_global_transform_with_canvas().affine_inverse() * p

# 움직이는 방향(화면 기준: x는 오른쪽, y는 아래)과 미는 정도(0~1), 뛰는지
func vector() -> Dictionary:
	if override != null: return override
	if asleep: return {"x": 0.0, "y": 0.0, "m": 0.0, "run": false}
	if stick != null:
		var v: Vector2 = stick.d / radius
		var m := minf(1.0, v.length())
		if v.length() > 0: v = v.normalized()
		return {"x": v.x, "y": v.y, "m": m, "run": m > RUN_AT}
	var x := Input.get_axis("ui_left", "ui_right")
	var y := Input.get_axis("ui_up", "ui_down")
	if Input.is_physical_key_pressed(KEY_A): x -= 1
	if Input.is_physical_key_pressed(KEY_D): x += 1
	if Input.is_physical_key_pressed(KEY_W): y -= 1
	if Input.is_physical_key_pressed(KEY_S): y += 1
	var v2 := Vector2(clampf(x, -1, 1), clampf(y, -1, 1))
	if v2.length() < 0.01: return {"x": 0.0, "y": 0.0, "m": 0.0, "run": false}
	var run := Input.is_physical_key_pressed(KEY_SHIFT)
	v2 = v2.normalized()
	return {"x": v2.x, "y": v2.y, "m": 1.0 if run else 0.5, "run": run}

func take_look() -> Dictionary:
	var d := {"x": look_delta.x, "y": look_delta.y, "zoom": zoom}
	look_delta = Vector2.ZERO
	zoom = 1.0
	return d

# 떠 있는 조이스틱 (#99, #101): 가만히 있으면 작은 동그라미만 있고, 손가락을 대면 그 자리에서 큰 고리로 펴진다.
# 민 쪽의 테두리가 빛나고, 뛰면 금빛이 된다. 손잡이는 엄지에 가리므로 그리지 않는다.
# 움직이는 동안에만 다시 그린다
func _process(dt: float) -> void:
	var to := 1.0 if stick != null else 0.0
	var hot := 1.0 if stick != null and stick.d.length() > radius * RUN_AT else 0.0
	open = move_toward(open, to, dt / OPEN_S)
	warm = move_toward(warm, hot, dt / OPEN_S)
	queue_redraw()
	if open == to and warm == hot: set_process(false)

func _line(c: Vector2, r: float, w: float, a: float) -> void:
	draw_arc(c, r, 0, TAU, 72, Color(INK, 0.22 * a), w + 3.2, true)
	draw_arc(c, r, 0, TAU, 72, Color(1, 1, 1, a), w, true)

func _draw() -> void:
	var k := 1.0 - pow(1.0 - open, 3.0)
	var small := radius * REST_R
	if k < 1.0: # 쉬는 자리의 작은 동그라미
		var a := 1.0 - k
		draw_circle(rest, small, Color(INK, 0.26 * a), true, -1.0, true)
		_line(rest, small, 2.4, 0.7 * a)
		draw_circle(rest, 3.0, Color(1, 1, 1, 0.7 * a), true, -1.0, true)
	if k <= 0.0: return
	var r := lerpf(small, radius, k)
	draw_circle(ring_c, r, Color(INK, 0.16 * k), true, -1.0, true)
	_line(ring_c, r, 2.6, 0.5 * k)
	draw_arc(ring_c, small, 0, TAU, 48, Color(1, 1, 1, 0.3 * k), 2.0, true)
	if stick == null: return
	var push := smoothstep(DEAD * 0.6, DEAD * 1.6, stick.d.length() / radius) * k
	if push <= 0.0: return
	# 민 쪽의 테두리: 가운데가 밝고 양 끝으로 옅어진다
	var g: float = stick.d.angle()
	var span := lerpf(0.7, 1.0, warm)
	var col := Color.WHITE.lerp(GOLD, warm)
	var pts := PackedVector2Array()
	var ink := PackedColorArray()
	var lit := PackedColorArray()
	for i in 33:
		var u := i / 16.0 - 1.0
		var f := pow(1.0 - absf(u), 0.8) * push
		pts.append(ring_c + Vector2.from_angle(g + u * span) * r)
		ink.append(Color(INK, 0.26 * f))
		lit.append(Color(col, f))
	draw_polyline_colors(pts, ink, lerpf(8.6, 10.4, warm), true)
	draw_polyline_colors(pts, lit, lerpf(5.0, 6.6, warm), true)
	var d := Vector2.from_angle(g)
	var n := d.orthogonal()
	var tip := ring_c + d * (r + 15.0)
	var foot := ring_c + d * (r + 6.0)
	var tri := PackedVector2Array([tip, foot + n * 7.0, foot - n * 7.0, tip])
	draw_polyline(tri, Color(INK, 0.28 * push), 4.5, true)
	draw_colored_polygon(tri.slice(0, 3), Color(col, push))
	draw_polyline(tri, Color(col, push), 1.6, true) # 가장자리를 매끄럽게 한다
