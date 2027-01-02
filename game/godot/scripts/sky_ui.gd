class_name SkyUI
extends Control
# 놀이 화면의 날짜, 때, 날씨 (사용자가 정함, 2027-01-02: "날짜와 시간, 날씨를 적절한 위치에 표시하고 싶어").
# 오른쪽 위의 사진과 일시정지 버튼 바로 왼쪽에 두 줄로 쓴다. 왼쪽 위는 미니맵의 자리라 비워 두었다. 그 버튼들(pause_ui.gd의 bar)에 딸려 있어서
# 메인 화면, 이야기, 사진에서는 함께 사라진다. 시와 분은 적지 않고 "늦은 오후"처럼 말로 적는다. (자리와 모양은 Claude가 정한 결정이다)

const WIDE := 212.0  # 쓰는 폭. 미니맵을 오른쪽에 두면 이만큼 비켜난다
const ICON := 46.0
const EVERY := 0.5   # 글을 다시 살피는 간격(초). 바뀌었을 때만 다시 그린다

var main
var date := ""
var line := ""
var kind := ""       # sun, moon, cloud, rain, snow
var _left := 0.0
var _under := false

func setup(m) -> void:
	main = m
	mouse_filter = MOUSE_FILTER_IGNORE
	size = Vector2(WIDE, 78)
	_place()

# 디버그 버튼들이 펴져 있으면 그 아래로 내려간다
func _place() -> void:
	position = Vector2(PauseUI.WIDE - 18.0 - WIDE, 130.0) if _under else Vector2(-WIDE - 8.0, 0.0)

# 지금의 날씨를 [이름, 아이콘]으로. 농장의 흐린 겨울에는 눈이 내리고, 원해의 궂은 날은 계절마다 다르다 (sea_weather.gd)
static func weather(w: World, at_sea: bool, night: bool) -> Array:
	if w.mood == "sun": return ["맑음", "moon" if night else "sun"]
	if at_sea and w.wx != null:
		return [w.wx.title(), "snow" if w.season == "winter" else "rain"]
	return ["눈", "snow"] if w.season == "winter" else ["흐림", "cloud"]

func _process(dt: float) -> void:
	_left -= dt
	if _left > 0.0 or main == null or main.cal == null or not is_visible_in_tree(): return
	_left = EVERY
	look()

func look() -> void:
	var part: String = main.cal.part()
	var w := weather(main.world, main.sea != null and main.sea.on, part in ["밤", "깊은 밤", "새벽"])
	var now := [Calendar.date_text(main.cal.day), "%s · %s" % [part, w[0]], w[1], main.debug_top.visible]
	if now == [date, line, kind, _under]: return
	date = now[0]
	line = now[1]
	kind = now[2]
	_under = now[3]
	_place()
	queue_redraw()

func _draw() -> void:
	if date == "": return
	var f := get_theme_default_font()
	var right := size.x
	var most := 0.0
	for q in [[date, 36.0, 25, 1.0], [line, 64.0, 19, 0.86]]:
		var w := f.get_string_size(q[0], HORIZONTAL_ALIGNMENT_LEFT, -1, q[2]).x
		most = maxf(most, w)
		var at := Vector2(right - w, q[1])
		draw_string_outline(f, at, q[0], HORIZONTAL_ALIGNMENT_LEFT, -1, q[2], 8, Color(Look.INK, 0.42)) # 눈밭과 구름 위에서도 읽히게 한다
		draw_string(f, at, q[0], HORIZONTAL_ALIGNMENT_LEFT, -1, q[2], Color(1, 1, 1, q[3]))
	var c := Vector2(right - most - 10.0 - ICON * 0.5, 40.0)
	# 둥근 바탕을 깔면 옆의 사진기처럼 누르는 버튼으로 보인다. 글자처럼 둘레만 어둡게 한다
	_icon(c, Color(Look.INK, 0.34), 7.0)
	_icon(c, Color.WHITE, 2.4)

func _icon(c: Vector2, ink: Color, w: float) -> void:
	var s := ICON * 0.5
	if kind == "sun":
		draw_arc(c, s * 0.40, 0.0, TAU, 32, ink, w, true)
		for i in 8:
			var d := Vector2.from_angle(i * TAU / 8.0)
			draw_line(c + d * s * 0.62, c + d * s * 0.86, ink, w, true)
		return
	if kind == "moon":
		var p := PackedVector2Array()
		for i in 25: p.append(c + Vector2.from_angle(lerpf(-0.35, -0.35 + TAU * 0.69, i / 24.0) + 0.1) * s * 0.66)
		var a := p[p.size() - 1]
		var b := p[0]
		var mid := (a + b) * 0.5
		var into := (c - mid).normalized()
		for i in range(1, 16): # 안쪽의 굽은 선
			var u := i / 15.0
			p.append(a.lerp(b, u) + into * sin(u * PI) * s * 0.42)
		draw_polyline(p, ink, w, true)
		return
	# 구름의 윤곽: 세 덩이와 밑의 곧은 선
	var o := c + Vector2(0.0, 0.0 if kind == "cloud" else -s * 0.26)
	var q := PackedVector2Array()
	for e in [[Vector2(-0.44, 0.14), 0.26, 0.5, 1.28], [Vector2(-0.06, -0.14), 0.38, 1.10, 1.84], [Vector2(0.46, 0.12), 0.28, 1.62, 2.5]]:
		for i in 13: q.append(o + e[0] * s + Vector2.from_angle(lerpf(e[2], e[3], i / 12.0) * PI) * e[1] * s)
	q.append(q[0])
	draw_polyline(q, ink, w, true)
	for i in 3:
		var at := c + Vector2((i - 1) * 0.36, 0.44 + 0.10 * (i % 2)) * s
		if kind == "rain": draw_line(at + Vector2(0.06, -0.10) * s, at + Vector2(-0.10, 0.30) * s, ink, w, true)
		elif kind == "snow": draw_circle(at + Vector2(0.0, 0.10) * s, w * 0.95, ink, true, -1.0, true)
