class_name PlayerInput
extends Control
# 조작: 화면의 한쪽 절반은 떠 있는 조이스틱(움직이기), 다른 쪽 절반은 끌어서 카메라를 돌린다.
# 기본은 왼쪽이 조이스틱이고, 버튼으로 좌우를 바꿀 수 있다. 두 손가락을 벌리고 좁혀서 카메라를 당기고 민다.
# 데스크톱에서는 WASD나 화살표와 Shift(뛰기), 마우스 끌기와 휠도 된다. (Claude가 정한 결정)

const DEAD := 0.14 # 이보다 덜 밀면 서 있는다
const RUN_AT := 0.76 # 이보다 더 밀면 뛴다 (조이스틱의 점선 원)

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
		look.clear()
		look_delta = Vector2.ZERO
		zoom = 1.0
var override = null # 시험에서 조이스틱의 값을 직접 넣는다
var blockers: Array[Control] = [] # 이 위에서 시작한 터치는 조작으로 쓰지 않는다 (버튼)
var radius := 75.0
var rest := Vector2.ZERO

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
			else:
				look[e.index] = p
			queue_redraw()
		else:
			if stick != null and stick.id == e.index:
				stick = null
				queue_redraw()
			look.erase(e.index)
	elif e is InputEventScreenDrag:
		var p := _to_local(e.position)
		if stick != null and stick.id == e.index:
			stick.d = p - stick.c
			queue_redraw()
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

# 떠 있는 조이스틱: 손가락을 댄 자리에 받침이 생기고, 놓으면 처음 자리로 돌아가서 흐리게 남는다.
func _draw() -> void:
	var active := stick != null
	var c: Vector2 = stick.c if active else rest
	var k := Vector2.ZERO
	if active:
		k = stick.d
		if k.length() > radius: k = k.normalized() * radius
	var a := 1.0 if active else 0.45
	draw_circle(c, radius, Color(1, 1, 1, 0.16 * a))
	draw_arc(c, radius, 0, TAU, 64, Color(1, 1, 1, 0.55 * a), 2.0, true)
	# 뛰기가 시작되는 점선 원
	var n := 28
	for i in n:
		if i % 2 == 0:
			draw_arc(c, radius * RUN_AT, TAU * i / n, TAU * (i + 1) / n, 4, Color(1, 1, 1, 0.5 * a), 1.5, true)
	draw_circle(c + k, radius * 0.38, Color(1, 1, 1, 0.75 * a))
