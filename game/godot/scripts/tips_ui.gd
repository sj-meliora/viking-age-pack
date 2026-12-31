class_name TipsUI
extends Control
# 조작 안내 (#101). 사용자가 정함(2026-12-31): 농장과 원해를 오가는 로딩 화면에 자막처럼 하나씩 띄우고, 앱을 켤 때의 로고에는 넣지 않는다.
# - 아직 못 본 것 하나를 고른다. 본 것은 기억해서 다시 띄우지 않고, 다 보면 어두운 시간도 원래대로 짧아진다. 화면을 누르면 넘어간다. (Claude가 정한 결정)
# - 시작하자마자 뜨는 걷기와 둘러보기의 안내는 넣지 않는다. 나중에 튜토리얼을 만들면 거기에서 다룬다 (사용자가 정함, 2026-12-31)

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

func setup(m) -> void:
	main = m
	off = main.testing()
	mouse_filter = MOUSE_FILTER_IGNORE
	set_anchors_and_offsets_preset(PRESET_FULL_RECT)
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

func step(dt: float) -> void:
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

func _line(t: String, y: float, f: int, c: Color) -> void:
	var font := get_theme_default_font()
	var w := font.get_string_size(t, HORIZONTAL_ALIGNMENT_LEFT, -1, f).x
	var at := Vector2((size.x - w) * 0.5, y)
	draw_string(font, at, t, HORIZONTAL_ALIGNMENT_LEFT, -1, f, c)

func _draw() -> void:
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
