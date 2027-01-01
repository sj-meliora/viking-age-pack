class_name Calendar
extends RefCounted
# 날짜와 세월 (#103, 사용자가 정함 2027-01-01): 노는 동안 하루가 24분에 흐르고(world.gd), 다음 날과 다음 달까지 빨리 감는다.
# - 진짜 달력이다: 한 해 열두 달, 365일(윤년은 세지 않는다). 845년 8월 14일 늦은 오후에서 시작한다.
# - 일시정지, 메인 화면, 앱을 끈 동안에는 흐르지 않는다. 날이 바뀔 때와 멈출 때 저절로 저장한다.
# - 해는 동쪽 끝(90도)에서 떠서 서쪽 끝(262도)으로 진다(daylight.gd). 날짜는 해가 동쪽 산등성이 위로 올라올 때 화면에 뜬다.
# - 다음 날로 갈 때 해는 실제로 도는 길을 지나간다: 서쪽으로 지고, 동쪽에서 뜬다.
# (값과 규칙은 Claude가 정한 결정이다)

const MONTHS := [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
const START := {"year": 845, "day": 226} # 8월 14일
# 눈 덮인 겨울이 11월부터 3월까지다. 서노르웨이의 농장에 맞추고, 별자리의 날짜(daylight.gd의 SUN_RA)와도 맞다
const SEASON_OF := ["winter", "winter", "winter", "spring", "spring", "summer", "summer", "summer", "autumn", "autumn", "winter", "winter"]
const NAME := {"summer": "여름", "autumn": "가을", "winter": "겨울", "spring": "봄"}
const SHOW := {"summer": 232, "autumn": 278, "winter": 10, "spring": 121} # 디버그의 계절 버튼이 옮겨 가는 날
const DAY_S := 4.5    # 다음 날까지 감는 시간(초)
const CARD_S := 3.2   # 먼 날로 건너뛰는 시간(초). 몇 달이든 같다
const CARD_IN := 0.45 # 어두워지는 시간
const CARD_OUT := 0.8 # 밝아지는 시간

var main
var world: World
var on := false       # 날짜가 흐르는 중 (놀이)
var year: int = START.year
var day: int = START.day # 1~365
var clock := -1.0     # 시각. 음수면 아직 시작하지 않았다
var wind := {}        # 감는 중이면 {n: 감을 날수, done: 지나간 날수, ...}
var keep := false     # 시험에서도 저장한다
var _last := 0.0
var _alt := 0.0

func setup(m) -> void:
	main = m
	world = m.world
	var d := SaveFile.read("time")
	if d.get("day") is int and d.day >= 1 and d.day <= 365 and d.get("year") is int and d.year >= START.year and d.get("clock") is float and d.clock >= 0.0 and d.clock < 24.0:
		year = d.year
		day = d.day
		clock = d.clock

func save() -> void:
	if on: clock = world.clock
	if clock >= 0.0 and (keep or not main.testing()): SaveFile.write("time", {"year": year, "day": day, "clock": clock})

static func month_day(d: int) -> Vector2i:
	for m in 12:
		if d <= MONTHS[m]: return Vector2i(m + 1, d)
		d -= MONTHS[m]
	return Vector2i(12, 31)

# n날 뒤의 [해, 그해의 며칠째]
func after(n: int) -> Array:
	return shift(year, day, n)

static func shift(y: int, d: int, n: int) -> Array:
	d += n
	while d > 365:
		d -= 365
		y += 1
	while d < 1:
		d += 365
		y -= 1
	return [y, d]

static func season_of(d: int) -> String:
	return SEASON_OF[month_day(d).x - 1]

static func date_text(d: int) -> String:
	var q := month_day(d)
	return "%d월 %d일" % [q.x, q.y]

func year_text(y := year, d := day) -> String:
	return "%d년 %s" % [y, NAME[season_of(d)]]

# 다음 달 첫날까지의 날수
func to_month() -> int:
	var q := month_day(day)
	return MONTHS[q.x - 1] - q.y + 1

func _sun() -> Dictionary:
	return Daylight.sun_at(world.clock, world.season, world.late_rot(world.season))

# 지금의 때를 말로. 시와 분은 적지 않는다
func part() -> String:
	var s := _sun()
	var c := world.clock
	if s.alt < -3.0: return "깊은 밤" if c > 21.5 or c < 2.5 else ("새벽" if c < 12.0 else "밤")
	if s.alt < Daylight.LOW: return "해 뜰 녘" if s.am else "해 질 녘"
	if absf(c - 12.0) < 1.5: return "한낮"
	if s.am: return "아침"
	return "늦은 오후" if s.p < 1.15 else "오후"

# 놀이를 시작한다: 세계를 적어 둔 날짜와 시각으로 맞춘다
func begin() -> void:
	on = true
	wind = {}
	var s := season_of(day)
	if world.season != s: world.set_season(s)
	if clock < 0.0: clock = Daylight.clock_of("late", s, world.late_rot(s))
	_put(clock)
	main.time_pick = "flow"
	main._season_label()
	main._time_label()

func _put(c: float) -> void:
	world.set_clock(c)
	_last = c
	_alt = _sun().alt

# 메인 화면이나 재기로 넘어간다
func leave() -> void:
	if not on: return
	if not wind.is_empty(): _finish()
	save()
	on = false

func step(dt: float) -> void:
	if not on: return
	if not wind.is_empty():
		_wind(dt)
		return
	if world.time_name != "flow" or world._flow_to != "": return # 디버그의 시각 버튼으로 멈춰 두었다
	var c := world.clock
	var gone := c < _last - 0.01
	var jumped := gone or c > _last + 0.5 # 잤다
	if gone: _pass_days(1)
	_last = c
	var s := _sun()
	if s.am and s.alt >= Daylight.SKYLINE and (_alt < Daylight.SKYLINE or jumped): main.dates.caption()
	_alt = s.alt

func _pass_days(n: int) -> void:
	var a := after(n)
	year = a[0]
	day = a[1]
	_dress()
	save()

# 계절이 바뀌었으면 세계를 갈아입힌다. 눈이 한 장 만에 덮이지 않게 잠깐 어두워진 사이에 한다
func _dress() -> void:
	if season_of(day) != world.season: main.dates.dip(func():
		if on and season_of(day) != world.season:
			world.set_season(season_of(day))
			main._season_label())

# ---------------------------------------------------------------- 빨리 감기

func can_skip() -> bool:
	return on and wind.is_empty() and world.time_name == "flow" and world._flow_to == "" and not main.sea.on and not main.ride.busy() and not main.talk.busy() and not main.use.sleeping()

# 다음 날은 해가 지고 뜨는 것을 지켜본다. 다음 달처럼 먼 날은 어두운 화면에서 달의 이름만 넘기고 바로 그날 아침으로 간다.
# 몇 달을 건너뛰어도 걸리는 시간과 그리는 일은 같다 (사용자가 정함, 2027-01-01)
func skip(kind: String) -> void:
	if not can_skip(): return
	var n := 1 if kind == "day" else to_month()
	var to := after(n)
	var s := season_of(to[1])
	wind = {"kind": kind, "n": n, "t": 0.0, "year": year, "day": day, "to": to, "done": 0.0, "slide": 0.0, "black": 0.0, "crossed": false,
		"c0": world.clock, "end": Daylight.clock_of("morning", s, world.late_rot(s))}
	world.wind = kind == "day"
	main.input.asleep = true
	main.dates.wind(true)

func _wind(dt: float) -> void:
	wind.t += dt
	if wind.kind == "day": _wind_day()
	else: _wind_card()

# 지금의 시각에서, 밤을 한 번 지나 아침까지 간다
func _wind_day() -> void:
	var u := clampf(wind.t / DAY_S, 0.0, 1.0)
	u = lerpf(u, smoothstep(0.0, 1.0, u), 0.8) # 천천히 시작하고 천천히 멎는다
	wind.done = u
	var c: float = lerpf(wind.c0, wind.end + 24.0, u)
	if c >= 24.0 and not wind.crossed: # 한밤: 가장 어두울 때 계절을 바꾼다
		wind.crossed = true
		var s := season_of(wind.to[1])
		if s != world.season: main.dates.dip(func(): _wear(s))
	world.clock = fposmod(c, 24.0)
	if u >= 1.0: _finish()

func _wind_card() -> void:
	var t: float = wind.t
	wind.black = smoothstep(0.0, CARD_IN, t) * (1.0 - smoothstep(CARD_S - CARD_OUT, CARD_S, t))
	var a := Calendar.month_day(wind.day).x + 12 * int(wind.year)
	var b := Calendar.month_day(wind.to[1]).x + 12 * int(wind.to[0])
	wind.slide = smoothstep(CARD_IN + 0.25, CARD_S - CARD_OUT - 0.35, t) * (b - a)
	if t > CARD_IN + 0.1 and not wind.crossed: # 다 어두워진 뒤에 옮긴다. 눈을 까는 무거운 장이 보이지 않는다
		wind.crossed = true
		_arrive()
	if t >= CARD_S: _finish()

func _wear(s: String) -> void:
	world.set_season(s)
	main._season_label()

func _arrive() -> void:
	year = wind.to[0]
	day = wind.to[1]
	if season_of(day) != world.season and wind.kind != "day": _wear(season_of(day))
	_put(wind.end)
	_dress()
	save()

func _finish() -> void:
	world.wind = false
	if wind.kind == "day" or not wind.crossed: _arrive()
	wind = {}
	_last = world.clock
	_alt = _sun().alt
	main.input.asleep = false
	main.dates.wind(false)

# 디버그의 계절 버튼: 날짜도 그 계절로 옮긴다
func to_season(s: String) -> void:
	day = SHOW[s]
	_last = world.clock
	save()
