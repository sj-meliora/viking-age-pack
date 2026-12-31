class_name TipsUI
extends Control
# 조작 안내 (#101). 사용자가 정함(2026-12-31): 농장과 원해를 오가는 로딩 화면에 자막처럼 하나씩 띄우고, 앱을 켤 때의 로고에는 넣지 않는다.
# - 아직 못 본 것 하나를 고른다. 본 것은 기억해서 다시 띄우지 않고, 다 보면 어두운 시간도 원래대로 짧아진다. 화면을 누르면 넘어간다. (Claude가 정한 결정)
# - 걷기와 둘러보기는 로딩 화면이 없는 첫 농장에서 필요하다. 처음 한 번만 풍경 위에 띄우고, 해 보면 사라진다. (Claude가 정한 결정)

const ONE := 3.4  # 한 줄짜리를 띄우는 시간(초)
const TWO := 4.6  # 두 줄짜리
const NAME := {"sea": "원해", "ship": "레이드 배", "boat": "낚싯배", "home": "농장"}
# 아이콘(look.gd), 큰 줄, 작은 줄. when: "day"는 새가 나는 낮에만, "night"는 밤에만
const TIPS := {
	"sea": [
		{"id": "row", "icon": "oar", "text": "조이스틱을 민 쪽으로 노를 젓습니다", "more": "돌아갈 때는 지도를 열고 붉은 도장을 누릅니다"},
		{"id": "fish", "icon": "cast", "text": "새가 모여 도는 곳에 고기가 있습니다", "more": "배를 멈추면 줄을 내릴 수 있습니다", "when": "day"},
		{"id": "fish-night", "icon": "cast", "text": "밤에는 새가 날지 않습니다", "more": "배를 멈추면 어디서나 줄을 내릴 수 있습니다", "when": "night"},
		{"id": "sail", "icon": "sail", "text": "돛을 올리면 조이스틱의 좌우가 키가 됩니다", "more": "맞바람에는 돛이 힘을 잃습니다"},
		{"id": "auto", "icon": "map", "text": "지도에서 물을 누르면 그곳까지 스스로 갑니다"},
	],
	"ship": [{"id": "crew", "icon": "ship", "text": "조이스틱을 민 쪽으로 모두가 노를 젓습니다", "more": "돛을 올리면 노를 거두고 쉽니다"}],
	"boat": [],
	"home": [
		{"id": "talk", "icon": "talk", "text": "사람에게 다가가면 말을 걸 수 있습니다"},
		{"id": "photo", "icon": "camera", "text": "오른쪽 위의 사진기로 풍경을 남깁니다"},
		{"id": "zoom", "icon": "look", "text": "두 손가락을 벌리면 가까이 보입니다"},
		{"id": "sleep", "icon": "moon", "text": "침대에 누우면 아침까지 잘 수 있습니다"},
	],
}
const SOFT := Color(0.86, 0.89, 0.93)

var main
var off := false          # 시험에서는 어두운 시간을 늘리지 않는다
var seen: Array = []      # 본 안내의 이름
var tip := {}
var place := ""
var alpha := 0.0          # 로딩 화면의 짙기
var spun := 0.0
var coach := ""           # 농장에서 띄운 것: "walk", "look"
var coach_a := 0.0
var _done := 0.0          # 해 본 만큼
var _was := Vector3.ZERO
var _wait := 0.0
var _soft := StyleBoxFlat.new()

func setup(m) -> void:
	main = m
	off = main.testing()
	mouse_filter = MOUSE_FILTER_IGNORE
	set_anchors_and_offsets_preset(PRESET_FULL_RECT)
	_soft.bg_color = Color(Look.INK, 0.0)
	_soft.set_corner_radius_all(24)
	_soft.shadow_size = 34
	var cfg := ConfigFile.new()
	cfg.load(main.SETTINGS_PATH)
	seen = cfg.get_value("tips", "seen", [])

func _saw(id: String) -> void:
	if id in seen: return
	seen.append(id)
	var cfg := ConfigFile.new()
	cfg.load(main.SETTINGS_PATH)
	cfg.set_value("tips", "seen", seen)
	cfg.save(main.SETTINGS_PATH)

# 어두워지기 시작할 때 부른다. 어둡게 둘 시간(초)을 돌려준다
func begin(where: String) -> float:
	tip = {}
	place = "" if off else where
	if off: return BoatRide.HOLD
	var night: bool = main.world.birds_awake <= 0.5
	for q in TIPS[where]:
		if q.id in seen or (q.has("when") and (q.when == "night") != night): continue
		tip = q
		return TWO if q.has("more") else ONE
	return BoatRide.HOLD

func step(dt: float, look: float) -> void:
	_load(dt)
	_teach(dt, look)

func _load(dt: float) -> void:
	if place == "": return
	var ride: BoatRide = main.ride
	# 무거운 셈(원해를 펴고 접는 것)은 글이 보이지 않는 때에 하도록, 다 어두워진 뒤에 나타나고 옮기기 앞에 사라진다
	var s := -1.0
	if ride.phase == "out": s = ride.t - BoatRide.FADE
	elif ride.phase == "go" and ride.going: s = ride.t
	elif ride.phase in ["", "go"]: # 끝났다
		place = ""
	alpha = smoothstep(0.05, 0.35, s) * (1.0 - smoothstep(ride.hold - 0.3, ride.hold - 0.05, s)) if place != "" else 0.0
	spun += dt
	if s > 1.0 and not tip.is_empty(): _saw(tip.id)
	var k := 1.0 - maxf(ride.dark, alpha) if place != "" else 1.0
	for c in [main.input, main.pause_ui.bar]: c.modulate.a = k
	queue_redraw()

func skip() -> void:
	if alpha > 0.5: main.ride.hurry()

func _input(e: InputEvent) -> void:
	if alpha > 0.0 and e is InputEventScreenTouch and e.pressed: skip()

# 첫 농장의 걷기와 둘러보기
func _teach(dt: float, look: float) -> void:
	var on: bool = not off and not main.at_title() and not (main.title != null and main.title.glide >= 0.0) and not main.ride.busy() \
		and not main.use.busy() and not main.talk.busy() and not (main.bench != null and main.bench.running)
	if coach == "" and coach_a <= 0.0:
		if not on or ("walk" in seen and "look" in seen): return
		_wait += dt
		if _wait < 0.5: return
		coach = "look" if "walk" in seen else "walk"
		_done = 0.0
		_was = main.hero.position
	if coach != "":
		if coach == "walk": _done += main.hero.position.distance_to(_was) / 2.0
		else: _done += look / 260.0
		_was = main.hero.position
		if _done >= 1.0:
			_saw(coach)
			coach = ""
			_wait = 0.0
		else: _text = _lesson()
	coach_a = move_toward(coach_a, 1.0 if coach != "" and on else 0.0, dt / 0.35)
	queue_redraw()

var _text := ""
func _lesson() -> String:
	if coach == "walk": return "조이스틱을 밀면 걷고, 끝까지 밀면 달립니다"
	return "화면의 %s을 끌면 둘러봅니다" % ("왼쪽" if main.input.swapped else "오른쪽")

func _line(t: String, y: float, f: int, c: Color, shade := false) -> void:
	var font := get_theme_default_font()
	var w := font.get_string_size(t, HORIZONTAL_ALIGNMENT_LEFT, -1, f).x
	var at := Vector2((size.x - w) * 0.5, y)
	if shade:
		_soft.shadow_color = Color(Look.INK, 0.4 * c.a)
		draw_style_box(_soft, Rect2(at.x, y - f * 0.6, w, f * 0.5))
		draw_string_outline(font, at, t, HORIZONTAL_ALIGNMENT_LEFT, -1, f, 7, Color(Look.INK, 0.4 * c.a))
	draw_string(font, at, t, HORIZONTAL_ALIGNMENT_LEFT, -1, f, c)

func _draw() -> void:
	if coach_a > 0.0: _line(_text, size.y * 0.86, 28, Color(1, 1, 1, smoothstep(0.0, 1.0, coach_a)), true)
	if alpha <= 0.0: return
	_line(NAME[place], size.y * 0.30, 30, Color(Look.GOLD, alpha))
	if not tip.is_empty():
		Look.icon(self, tip.icon, Vector2(size.x * 0.5, size.y * 0.49), 110.0, Color(SOFT, 0.9 * alpha))
		_line(tip.text, size.y * 0.73, 30, Color(1, 1, 1, 0.95 * alpha))
		if tip.has("more"): _line(tip.more, size.y * 0.73 + 42.0, 23, Color(SOFT, 0.62 * alpha))
	# 켤 때와 같은 고리, 같은 자리
	var e := Vector2.ONE * Spinner.SIZE
	draw_set_transform(size - e * 0.5 - Spinner.EDGE, spun / Spinner.TURN * TAU, Vector2.ONE)
	draw_texture_rect(Spinner.RING, Rect2(-e * 0.5, e), false, Color(1, 1, 1, alpha))
	draw_set_transform(Vector2.ZERO)
