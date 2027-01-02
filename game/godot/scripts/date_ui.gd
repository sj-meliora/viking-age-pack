class_name DateUI
extends Control
# 날짜를 화면에 보인다 (#103). 놀 때는 해가 뜰 때 몇 초 떴다 사라지고, 감는 동안에는 날이나 달이 옆으로 흘러간다.
# 멈췄을 때의 날짜와 감을 곳은 pause_ui.gd가 보인다. (시안은 game/design/ui-time3.jpg)

const THIN := preload("res://assets/font/IBMPlexSansKR-Light.ttf")
const SHOW := 4.2   # 날짜가 떠 있는 시간(초)
const GAP := 265.0  # 달과 달의 사이
const DIP := 0.35   # 계절이 바뀔 때 어두워지고 밝아지는 시간(초)

var main
var cal: Calendar
var _cap := 99.0
var _cap_wait := false # 자는 동안의 어둠이 걷히기를 기다린다
var _a := 0.0          # 감는 화면의 짙기
var _on := false
var _was_a := 0.0
var _row := {}         # 그리던 줄. 끝난 뒤 사라지는 동안에도 남는다
var _dip := 99.0
var _job: Callable
var _shade: GradientTexture2D
var _wide := FontVariation.new()

func setup(m) -> void:
	main = m
	cal = m.cal
	mouse_filter = MOUSE_FILTER_IGNORE
	set_anchors_and_offsets_preset(PRESET_FULL_RECT)
	_wide.base_font = THIN
	_wide.spacing_glyph = 5
	var g := Gradient.new()
	g.set_color(0, Color(Look.INK, 0.62))
	g.set_color(1, Color(Look.INK, 0.0))
	_shade = GradientTexture2D.new()
	_shade.gradient = g
	_shade.fill_to = Vector2(0.0, 1.0)
	_shade.width = 4
	_shade.height = 128

func caption() -> void:
	_cap_wait = true

func wind(v: bool) -> void:
	_on = v
	if v: _cap = 99.0

func dip(f: Callable) -> void:
	_dip = 0.0
	_job = f

func busy() -> bool:
	return _on or _a > 0.0

func _process(dt: float) -> void:
	dt = minf(dt, 0.05)
	if _cap_wait and maxf(main.use.dark, main.ride.dark) < 0.1 and not _on:
		_cap_wait = false
		_cap = 0.0
	_cap += dt
	_a = move_toward(_a, 1.0 if _on else 0.0, dt / 0.5)
	if _on: _row = {"kind": cal.wind.kind, "done": cal.wind.done, "slide": cal.wind.slide, "black": cal.wind.black, "day": cal.wind.day, "year": cal.wind.year}
	elif _row.get("black", 0.0) > 0.0: _row.black = 0.0
	if _dip < DIP * 3.0:
		_dip += dt
		if _dip >= DIP and _job.is_valid():
			var f := _job
			_job = Callable()
			f.call()
	if _a > 0.0 or _was_a > 0.0:
		for c in [main.input, main.act_ui, main.pause_ui.bar]: c.modulate.a = 1.0 - _a
	_was_a = _a
	queue_redraw()

# 가운데를 맞춰 쓴다. 글자의 크기가 부드럽게 바뀔 때 크기마다 글자를 새로 굽지 않도록, 8의 배수로 구운 것을 줄여 그린다
static func say(to: CanvasItem, font: Font, t: String, c: Vector2, f: float, col: Color) -> void:
	var n := ceili(f / 8.0) * 8
	var k := f / n
	var w := font.get_string_size(t, HORIZONTAL_ALIGNMENT_LEFT, -1, n).x
	to.draw_set_transform(Vector2(c.x - w * 0.5 * k, c.y), 0.0, Vector2(k, k))
	to.draw_string_outline(font, Vector2(0, 1), t, HORIZONTAL_ALIGNMENT_LEFT, -1, n, 9, Color(Look.INK, 0.20 * col.a))
	to.draw_string_outline(font, Vector2(0, 1), t, HORIZONTAL_ALIGNMENT_LEFT, -1, n, 4, Color(Look.INK, 0.30 * col.a))
	to.draw_string(font, Vector2.ZERO, t, HORIZONTAL_ALIGNMENT_LEFT, -1, n, col)
	to.draw_set_transform(Vector2.ZERO)

func _draw() -> void:
	var mid := size.x * 0.5
	var med := get_theme_default_font()
	if _cap < SHOW:
		var a := smoothstep(0.0, 0.7, _cap) * (1.0 - smoothstep(SHOW - 0.9, SHOW, _cap))
		say(self, _wide, Calendar.date_text(cal.day), Vector2(mid, size.y * 0.23), 50, Color(1, 1, 1, a))
		say(self, med, cal.year_text(), Vector2(mid, size.y * 0.23 + 42.0), 24, Color(0.96, 0.90, 0.75, a))
	if not _row.is_empty() and _row.kind == "day" and _a > 0.0:
		draw_texture_rect(_shade, Rect2(0, 0, size.x, size.y * 0.5), false, Color(1, 1, 1, _a))
		strip(self, med, _row, size.y * 0.235, _row.done, _a)
	elif not _row.is_empty() and _row.kind != "day" and _row.black > 0.0:
		draw_rect(Rect2(Vector2.ZERO, size), Color(0, 0, 0, _row.black))
		strip(self, med, _row, size.y * 0.5, _row.slide, _row.black)
	if _dip < DIP * 3.0:
		draw_rect(Rect2(Vector2.ZERO, size), Color(0, 0, 0, smoothstep(0.0, DIP, _dip) * (1.0 - smoothstep(DIP * 1.5, DIP * 3.0, _dip))))

# 앞뒤의 날이나 달 사이로 지금이 지나간다. 가운데가 가장 크다
static func strip(to: Control, med: Font, row: Dictionary, y: float, pos: float, alpha: float) -> void:
	var mid := to.size.x * 0.5
	var month: bool = row.kind != "day"
	var first := Calendar.month_day(row.day).x - 1
	var gap := GAP if month else 360.0
	var big := 96.0 if month else 78.0
	for k in range(floori(pos) - 2, floori(pos) + 4):
		var d := absf(k - pos)
		if d > 2.4 or (month and (k < 0 or k > MonthPick.FAR)): continue
		var s := lerpf(big, big * 0.46, minf(d, 1.0)) if d <= 1.0 else lerpf(big * 0.46, big * 0.30, minf(d - 1.0, 1.0))
		var a := lerpf(1.0, 0.5, minf(d, 1.0)) if d <= 1.0 else lerpf(0.5, 0.0, clampf((d - 1.0) / 1.4, 0.0, 1.0))
		var t := "%d월" % (posmod(first + k, 12) + 1) if month else Calendar.date_text(Calendar.shift(row.year, row.day, k)[1])
		say(to, THIN, t, Vector2(mid + (k - pos) * gap, y - (big - s) * 0.22), s, Color(1, 1, 1, a * alpha))
	# 해와 계절은 가운데에 온 것을 따른다
	var near := roundi(pos)
	var year: int = row.year
	var season := ""
	if month:
		year += (first + near) / 12
		season = Calendar.SEASON_OF[posmod(first + near, 12)]
	else:
		var at := Calendar.shift(year, row.day, near)
		year = at[0]
		season = Calendar.season_of(at[1])
	say(to, med, "%d년 %s" % [year, Calendar.NAME[season]], Vector2(mid, y + 46.0), 24, Color(0.96, 0.90, 0.75, alpha))
