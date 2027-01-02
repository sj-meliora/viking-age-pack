class_name SkyUI
extends Control
# 놀이 화면의 날짜, 때, 날씨 (사용자가 정함, 2027-01-02: "날짜와 시간, 날씨를 적절한 위치에 표시하고 싶어").
# 미니맵의 바로 아래에 붙인다(사용자가 정함, 2027-01-02). 미니맵을 숨기는 농장에서는 미니맵이 있을 구석에 둔다. 처음에는 사진 버튼의 왼쪽에 두었다.
# 사진과 일시정지 버튼들(pause_ui.gd의 bar)에 딸려 있어서 메인 화면과 사진에서는 함께 사라진다.
# 시와 분은 적지 않고 "늦은 오후"처럼 말로 적는다. (모양은 Claude가 정한 결정이다)

const ICON := 46.0
const EVERY := 0.5   # 글을 다시 살피는 간격(초). 바뀌었을 때만 다시 그린다

var main
var date := ""
var line := ""
var kind := ""       # sun, moon, cloud, rain, snow
var _left := 0.0
var _wide := 0.0     # 그림과 글을 합한 폭

func setup(m) -> void:
	main = m
	mouse_filter = MOUSE_FILTER_IGNORE

# 미니맵의 가운데 아래. 미니맵이 없으면 그 구석에 붙인다
func _place() -> void:
	var mm: Minimap = main.minimap
	mm._layout()
	var at := mm.position + Vector2((mm.size.x - _wide) * 0.5, mm.size.y + 4.0)
	if not mm.wanted(): at = Vector2(mm.position.x if mm.pick.side == "left" else mm.position.x + mm.size.x - _wide, mm.position.y - 6.0)
	position = at - (get_parent() as Control).position

# 지금의 날씨를 [이름, 아이콘]으로. 농장의 흐린 겨울에는 눈이 내리고, 원해의 궂은 날은 계절마다 다르다 (sea_weather.gd)
static func weather(w: World, at_sea: bool, night: bool) -> Array:
	if w.mood == "sun": return ["맑음", "moon" if night else "sun"]
	if at_sea and w.wx != null:
		return [w.wx.title(), "snow" if w.season == "winter" else "rain"]
	return ["눈", "snow"] if w.season == "winter" else ["흐림", "cloud"]

func _process(dt: float) -> void:
	if main == null or main.cal == null or main.minimap == null or not (get_parent() as Control).is_visible_in_tree(): return
	visible = not main.minimap._away() # 이야기, 확대 지도, 오가는 어둠에서는 미니맵과 함께 숨는다
	if not visible: return
	_left -= dt
	if _left <= 0.0:
		_left = EVERY
		look()
	_place()

func look() -> void:
	var part: String = main.cal.part()
	var w := weather(main.world, main.sea != null and main.sea.on, part in ["밤", "깊은 밤", "새벽"])
	var now := [Calendar.date_text(main.cal.day), "%s · %s" % [part, w[0]], w[1]]
	if now == [date, line, kind]: return
	date = now[0]
	line = now[1]
	kind = now[2]
	var f := get_theme_default_font()
	_wide = ICON + 12.0 + maxf(f.get_string_size(date, HORIZONTAL_ALIGNMENT_LEFT, -1, 25).x, f.get_string_size(line, HORIZONTAL_ALIGNMENT_LEFT, -1, 19).x)
	size = Vector2(_wide, 78)
	queue_redraw()

func _draw() -> void:
	if date == "": return
	var f := get_theme_default_font()
	for q in [[date, 36.0, 25, 1.0], [line, 64.0, 19, 0.86]]:
		var at := Vector2(ICON + 12.0, q[1])
		draw_string_outline(f, at, q[0], HORIZONTAL_ALIGNMENT_LEFT, -1, q[2], 8, Color(Look.INK, 0.42)) # 눈밭과 구름 위에서도 읽히게 한다
		draw_string(f, at, q[0], HORIZONTAL_ALIGNMENT_LEFT, -1, q[2], Color(1, 1, 1, q[3]))
	var c := Vector2(ICON * 0.5, 40.0)
	# 둥근 바탕을 깔면 누르는 버튼으로 보인다. 글자처럼 둘레만 어둡게 한다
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
