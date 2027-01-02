class_name MonthPick
extends Control
# 먼 날로 건너뛸 달을 고른다 (#103, 사용자가 정함 2027-01-02): 달의 줄을 좌우로 밀거나 계절을 눌러 고르고, 아래의 글자를 눌러 건너뛴다.
# 일시정지 화면의 "먼 날로"가 연다. 줄은 건너뛰는 어두운 화면(date_ui.gd)과 같은 자리에 같은 모습이라, 고른 달이 그대로 남아 이어진다.
# 고르는 것만으로는 아무것도 바뀌지 않으므로 길게 누르지 않아도 된다. 빈 곳을 누르면 일시정지로 돌아간다 (Claude가 정한 결정)

const FAR := 12        # 한 번에 갈 수 있는 가장 먼 달 (내년의 같은 달)
const SLIP := 16.0     # 이보다 적게 움직였으면 민 것이 아니라 누른 것이다
const OUT := 0.35      # 고른 뒤 다 어두워지는 시간(초)

var main
var pos := 1.0         # 가운데에 온 달 (이번 달에서 몇 달 뒤)
var goal := 1.0
var starts: Array[int] = [] # 계절이 시작하는 달 넷 (몇 달 뒤)
var go: Button
var seasons: Array[Button] = []
var _touch := -2       # 잡은 손가락. -1은 마우스, -2는 없음
var _from := Vector2.ZERO
var _at := Vector2.ZERO
var _pos0 := 1.0
var _moved := false
var _speed := 0.0      # 민 빠르기 (달/초)
var _when := 0
var _out := -1.0       # 고른 뒤 지난 시간

func setup(m) -> void:
	main = m
	mouse_filter = MOUSE_FILTER_STOP
	set_anchors_and_offsets_preset(PRESET_FULL_RECT)
	hide()
	for i in 4:
		var b: Button = main._button(self, "", func(): if _out < 0.0: goal = starts[i])
		Look.bare(b)
		b.draw.connect(func(): _draw_season(b, i))
		seasons.append(b)
	go = main._button(self, "", _pick)
	Look.bare(go)
	go.draw.connect(_draw_go)
	resized.connect(_layout)
	_layout()

func _layout() -> void:
	for i in 4:
		seasons[i].size = Vector2(150, 84)
		seasons[i].position = Vector2(size.x * 0.5 + (i - 2) * 150.0, size.y * 0.5 - 226.0)
	go.size = Vector2(380, 92)
	go.position = Vector2(size.x * 0.5 - 190.0, size.y * 0.5 + 138.0)

func open() -> void:
	starts.clear()
	var m := _month0()
	for k in range(1, FAR + 1):
		if Calendar.SEASON_OF[posmod(m + k, 12)] != Calendar.SEASON_OF[posmod(m + k - 1, 12)]: starts.append(k)
	pos = 1.0
	goal = 1.0
	_touch = -2
	_speed = 0.0
	_out = -1.0
	modulate.a = 0.0
	show()

func _month0() -> int:
	return Calendar.month_day(main.cal.day).x - 1

# 고른 달 (몇 달 뒤)
func picked() -> int:
	return clampi(roundi(goal if _touch == -2 else pos), 1, FAR)

func _pick() -> void:
	if _out < 0.0 and _touch == -2: _out = 0.0

func _gui_input(e: InputEvent) -> void:
	if _out >= 0.0: return
	var id := -2
	if e is InputEventScreenTouch or e is InputEventScreenDrag: id = e.index
	elif (e is InputEventMouseButton and e.button_index == MOUSE_BUTTON_LEFT) or e is InputEventMouseMotion: id = -1
	if id == -2: return
	accept_event()
	if e is InputEventScreenDrag or e is InputEventMouseMotion:
		if id == _touch: _drag(e.position)
	elif e.pressed:
		if _touch != -2: return
		_touch = id
		_from = e.position
		_at = e.position
		_pos0 = pos
		_moved = false
		_speed = 0.0
		_when = Time.get_ticks_usec()
	elif id == _touch: _drop(e.position)

func _drag(at: Vector2) -> void:
	if not _moved and absf(at.x - _from.x) < SLIP: return
	if not _moved: # 밀기 시작한 자리에서 이어서, 줄이 툭 뛰지 않게 한다
		_moved = true
		_from.x = at.x
		_at = at
	var now := Time.get_ticks_usec()
	var dt := maxf((now - _when) / 1e6, 0.004)
	_speed = lerpf(_speed, -(at.x - _at.x) / DateUI.GAP / dt, 0.4)
	_when = now
	_at = at
	var p := _pos0 - (at.x - _from.x) / DateUI.GAP
	var c := clampf(p, 1.0, FAR)
	pos = c + (p - c) * 0.3 # 끝을 지나면 뻑뻑해진다

func _drop(at: Vector2) -> void:
	_touch = -2
	if _moved:
		if Time.get_ticks_usec() - _when > 80000: _speed = 0.0 # 멈추었다가 뗐다
		goal = clampf(roundf(pos + clampf(_speed * 0.22, -4.0, 4.0)), 1.0, FAR)
		return
	if absf(at.y - size.y * 0.5) > 100.0: # 줄의 바깥
		hide()
		return
	goal = clampf(roundf(pos + (at.x - size.x * 0.5) / DateUI.GAP), 1.0, FAR)

func _process(dt: float) -> void:
	if not visible: return
	dt = minf(dt, 0.05)
	modulate.a = move_toward(modulate.a, 1.0, dt / 0.16)
	if _touch == -2:
		pos = lerpf(pos, goal, 1.0 - exp(-dt * 11.0))
		if absf(pos - goal) < 0.003: pos = goal
	if _out >= 0.0:
		_out += dt
		if _out >= OUT and pos == goal:
			var k := picked()
			hide()
			main.pause_ui.close()
			main.cal.skip("month", k)
			return
	for b in seasons + [go]:
		b.modulate.a = 1.0 - _fade()
		b.queue_redraw()
	queue_redraw()

func _fade() -> float:
	return clampf(_out / OUT, 0.0, 1.0)

func _draw() -> void:
	if main == null or main.cal == null: return
	var med := get_theme_default_font()
	draw_rect(Rect2(Vector2.ZERO, size), Color(0, 0, 0, lerpf(0.80, 1.0, _fade())))
	var mid := size.x * 0.5
	var a := 1.0 - _fade()
	DateUI.say(self, med, "옆으로 밀어 달을 고르세요", Vector2(mid, size.y * 0.5 - 258.0), 22.0, Color(1, 1, 1, 0.6 * a))
	DateUI.strip(self, med, {"kind": "month", "day": main.cal.day, "year": main.cal.year}, size.y * 0.5, pos, 1.0)
	var k := picked()
	DateUI.say(self, med, "다음 달" if k == 1 else ("1년 뒤" if k == 12 else "%d달 뒤" % k), Vector2(mid, size.y * 0.5 + 84.0), 22.0, Color(1, 1, 1, 0.6 * a))

func _draw_season(b: Button, i: int) -> void:
	if i >= starts.size(): return
	var s: String = Calendar.SEASON_OF[posmod(_month0() + starts[i], 12)]
	var now: bool = Calendar.SEASON_OF[posmod(_month0() + picked(), 12)] == s
	var col := Look.GOLD if now or b.is_pressed() else Color(1, 1, 1, 0.62)
	DateUI.say(b, get_theme_default_font(), Calendar.NAME[s], Vector2(b.size.x * 0.5, b.size.y * 0.5 + 10.0), 28.0, col)
	if now: b.draw_line(Vector2(b.size.x * 0.5 - 26.0, b.size.y * 0.5 + 26.0), Vector2(b.size.x * 0.5 + 26.0, b.size.y * 0.5 + 26.0), Look.GOLD, 2.0)

func _draw_go() -> void:
	var t := "%d월로 건너뛰기" % (posmod(_month0() + picked(), 12) + 1)
	var med := get_theme_default_font()
	var w := med.get_string_size(t, HORIZONTAL_ALIGNMENT_LEFT, -1, 32).x
	var c := go.size * 0.5
	var ink := Look.GOLD if go.is_pressed() else Color.WHITE
	DateUI.say(go, med, t, Vector2(c.x - 14.0, c.y + 11.0), 32.0, ink)
	for i in 2:
		var x := c.x - 14.0 + w * 0.5 + 26.0 + i * 13.0
		go.draw_polyline(PackedVector2Array([Vector2(x - 9.0, c.y - 10.0), Vector2(x, c.y), Vector2(x - 9.0, c.y + 10.0)]), ink, 2.6, true)
