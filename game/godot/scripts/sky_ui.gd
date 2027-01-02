class_name SkyUI
extends Control
# 미니맵의 오른쪽 아래에 얹은 작은 문자판 (#103, 사용자가 정함, 2027-01-02: "손목시계의 퍼페추얼 캘린더마냥"). 날짜와 시각과 날씨를 함께 보인다.
# - 해와 달: 낮에는 해, 밤에는 달이 왼쪽에서 떠서 오른쪽으로 진다. 궂은 날에는 구름과 비, 눈이 든다.
# - 시각: 테두리가 열두 칸이고 지금 시각의 칸만 노랗다. 위가 12시다. 오전(0~11시)에는 테두리가 밝고 오후에는 어둡다.
# - 날짜: 테두리 밑의 창. 설정에서 미니맵을 숨기면 이 문자판만 미니맵이 있던 구석에 남는다.
# 사진과 일시정지 버튼들(pause_ui.gd의 bar)에 딸려 있어서 메인 화면과 사진에서는 함께 사라진다. 시안은 game/design/ui_dial4.cjs다.
# (크기와 색은 Claude가 정한 결정이다)

const IN := 32.0      # 하늘의 반지름. 미니맵의 지름이 240일 때의 값이다
const RING := 11.0    # 열두 칸의 두께
const SIZE := 0.86   # 사용자가 "살짝 더 줄이자"고 해서 줄인 배율 (2027-01-02)
const AT := Vector2(201.0, 198.0) # 미니맵이 있을 때, 그 왼쪽 위 모서리에서 잰 가운데
const ALONE := 35.0  # 미니맵이 없을 때, 구석에서 잰 가운데
const EVERY := 0.5    # 다시 살피는 간격(초). 바뀌었을 때만 다시 그린다
const IVORY := Color(0.957, 0.945, 0.910)
const DARK := Color(0.055, 0.067, 0.086)
const LIT := Color(1.0, 0.80, 0.33)
const EMPTY := Color(0.17, 0.22, 0.29)
# 오전에는 테두리가 밝다 (사용자가 정함, 2027-01-02). 지금 시각의 칸은 오후보다 조금 더 밝은 노랑이다
const EMPTY_AM := Color(0.36, 0.47, 0.58) # 청회색 (사용자가 고름). 하늘색과 상아색을 거쳤다
const LIT_AM := Color(1.0, 0.82, 0.36)

var main
var date := ""
var hour := -1       # 0~23
var kind := ""       # sun, moon, cloud, rain, snow
var night := false
var u := 0.0         # 해나 달이 지나온 길. 0에서 떠서 1에 진다
var _day := 1.0      # 하늘의 밝기
var _left := 0.0
var _was := []
var _half := 8.0     # 한낮에서 해가 질 때까지의 시간
var _half_of := ""

func setup(m) -> void:
	main = m
	mouse_filter = MOUSE_FILTER_IGNORE

func _place() -> void:
	var mm: Minimap = main.minimap
	mm._layout()
	var k := mm.size.x / 240.0
	scale = Vector2.ONE * k * SIZE
	var at := AT
	if not mm.wanted(): at = Vector2(ALONE if mm.pick.side == "left" else 240.0 - ALONE, ALONE)
	position = mm.position + at * k - (get_parent() as Control).position

# 농장의 흐린 겨울에는 눈이 내리고, 원해의 궂은 날은 계절마다 다르다 (sea_weather.gd)
static func weather(w: World, at_sea: bool, dark: bool) -> String:
	if w.mood == "sun": return "moon" if dark else "sun"
	if w.season == "winter": return "snow"
	return "rain" if at_sea and w.wx != null else "cloud"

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
	var w: World = main.world
	var rot := w.late_rot(w.season)
	if _half_of != w.season + w.mood: # 그 계절에 해가 지는 때
		_half_of = w.season + w.mood
		_half = 2.0
		while _half < 11.0 and Daylight.sun_at(12.0 + _half, w.season, rot).alt > 0.0: _half += 0.05
	var t := fposmod(w.clock, 24.0) - 12.0
	night = absf(t) > _half
	u = fposmod(t - _half, 24.0) / (24.0 - _half * 2.0) if night else (t + _half) / (_half * 2.0)
	_day = smoothstep(-7.0, 7.0, Daylight.sun_at(w.clock, w.season, rot).alt)
	kind = weather(w, main.sea != null and main.sea.on, night)
	hour = int(w.clock) % 24
	var md := Calendar.month_day(main.cal.day)
	date = "%d.%d" % [md.x, md.y]
	var now := [date, hour, kind, night, int(u * 120.0), int(_day * 24.0)]
	if now == _was: return
	_was = now
	queue_redraw()

func _draw() -> void:
	if date == "": return
	var wet := kind in ["cloud", "rain", "snow"]
	var low := 1.0 - smoothstep(0.0, 0.22, minf(u, 1.0 - u)) if not night else 0.0
	var top := Color(0.055, 0.09, 0.19).lerp(Color(0.52, 0.58, 0.64) if wet else Color(0.33, 0.58, 0.83), _day)
	var bottom := Color(0.20, 0.27, 0.43).lerp(Color(0.76, 0.80, 0.83) if wet else Color(0.80, 0.89, 0.94).lerp(Color(0.98, 0.74, 0.48), low), _day)
	var pts := PackedVector2Array()
	var cols := PackedColorArray()
	for i in 48:
		var p := Vector2.from_angle(TAU * i / 48.0)
		pts.append(p * (IN + 1.0))
		cols.append(top.lerp(bottom, p.y * 0.5 + 0.5))
	draw_circle(Vector2.ZERO, IN + RING + 4.5, DARK, true, -1.0, true)
	draw_polygon(pts, cols)
	if night and not wet:
		for q in [[-22, -12, 1.5], [-11, -25, 1.0], [17, -20, 1.5], [25, -3, 1.0], [3, -28, 1.2], [-26, 4, 1.0], [14, 17, 1.0]]:
			draw_circle(Vector2(q[0], q[1]), q[2], Color(0.94, 0.85, 0.63), true, -1.0, true)
	var a := (1.0 - u) * PI
	var c := Vector2(cos(a) * 17.0, 9.0 - sin(a) * 15.0)
	if night: _moon(c, 13.0)
	else: _sun(c, 12.5)
	if wet: _cloud(c * 0.45 + Vector2(6.0 if u < 0.5 else -6.0, 8.0))
	_ring()
	# 날짜의 창
	var f := get_theme_default_font()
	var box := Rect2(-29.0, IN + RING - 1.0, 58.0, 25.0) # 문자판을 줄여도 날짜는 읽히게 글자를 덜 줄인다
	_plate(box.grow(2.4), DARK, 8.0)
	_plate(box, IVORY, 6.0)
	var w := f.get_string_size(date, HORIZONTAL_ALIGNMENT_LEFT, -1, 20).x
	draw_string(f, Vector2(-w * 0.5, box.position.y + 19.5), date, HORIZONTAL_ALIGNMENT_LEFT, -1, 20, Color(0.10, 0.11, 0.14))

func _plate(r: Rect2, col: Color, round: float) -> void:
	var s := StyleBoxFlat.new()
	s.bg_color = col
	s.set_corner_radius_all(int(round))
	draw_style_box(s, r)

# 열두 칸. 칸과 칸 사이는 바탕의 어두운 색이 비친다
func _ring() -> void:
	var r := IN + RING * 0.5
	draw_arc(Vector2.ZERO, r, 0.0, TAU, 72, DARK, RING + 1.0, true) # 테두리까지 번진 햇살을 덮는다
	for i in 12:
		var from := (i * 30.0 - 90.0 + 2.2) * PI / 180.0
		var on := i == hour % 12
		draw_arc(Vector2.ZERO, r, from, from + deg_to_rad(25.6), 10, (LIT_AM if on else EMPTY_AM) if hour < 12 else (LIT if on else EMPTY), RING - 2.5, true)
	draw_arc(Vector2.ZERO, IN, 0.0, TAU, 64, IVORY, 1.4, true)
	draw_arc(Vector2.ZERO, IN + RING + 1.2, 0.0, TAU, 72, IVORY, 2.2, true)

func _sun(c: Vector2, r: float) -> void:
	draw_circle(c, r * 1.7, Color(1.0, 0.89, 0.63, 0.25), true, -1.0, true)
	for i in 16:
		var d := i * TAU / 16.0
		draw_colored_polygon(PackedVector2Array([c + Vector2.from_angle(d) * r * (1.28 if i % 2 else 1.46), c + Vector2.from_angle(d - 0.17) * r * 0.94, c + Vector2.from_angle(d + 0.17) * r * 0.94]), Color(0.965, 0.77, 0.40))
	draw_circle(c, r, Color(0.91, 0.68, 0.29), true, -1.0, true)
	draw_circle(c, r - 1.0, Color(1.0, 0.875, 0.58), true, -1.0, true)

func _moon(c: Vector2, r: float) -> void:
	draw_circle(c, r * 1.45, Color(0.87, 0.90, 1.0, 0.14), true, -1.0, true)
	draw_circle(c, r, Color(0.953, 0.937, 0.886), true, -1.0, true)
	for q in [[-0.35, -0.25, 0.26], [0.30, 0.10, 0.32], [-0.15, 0.45, 0.20], [0.25, -0.50, 0.14]]:
		draw_circle(c + Vector2(q[0], q[1]) * r, q[2] * r, Color(0.81, 0.79, 0.72), true, -1.0, true)

func _cloud(c: Vector2) -> void:
	var white := Color(0.96, 0.97, 0.98).lerp(Color(0.52, 0.57, 0.68), 1.0 - _day)
	for q in [[-9.0, 0.0, 6.5], [0.0, -4.5, 9.0], [9.5, -0.5, 7.0]]: draw_circle(c + Vector2(q[0], q[1]), q[2], white, true, -1.0, true)
	draw_rect(Rect2(c + Vector2(-9.0, -1.0), Vector2(18.5, 7.5)), white)
	for i in 3:
		var at := c + Vector2((i - 1) * 8.0, 10.0 + 2.0 * (i % 2))
		if kind == "rain": draw_line(at + Vector2(1.0, 0.0), at + Vector2(-1.5, 6.5), Color(0.88, 0.94, 1.0), 2.0, true)
		elif kind == "snow": draw_circle(at + Vector2(0.0, 3.0), 2.0, Color.WHITE, true, -1.0, true)
