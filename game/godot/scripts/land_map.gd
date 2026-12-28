class_name LandMap
extends PanelContainer
# 걸어 다니는 맵의 큰 지도 (#93). 미니맵을 누르면 열린다. 땅이나 물건, 사람을 누르면 그곳까지 스스로 걸어간다 (walker.gd).
# 대도시를 만들면 _spots()에 그 맵의 장소를 더한다. (Claude가 정한 결정)

const CHART := Vector2(820, 570)
const WIDE := 215.0 # 처음 열었을 때 보이는 동서의 너비(m)

var main
var chart := MapView.new()
var _shut := 0.0

func setup(m) -> void:
	main = m
	add_theme_stylebox_override("panel", main._panel_style(0.86))
	main.ui_root.add_child(self)
	var row := HBoxContainer.new()
	row.add_theme_constant_override("separation", 14)
	add_child(row)
	chart.custom_minimum_size = CHART
	chart.main = main
	row.add_child(chart)
	chart.picked.connect(_go)
	var col := VBoxContainer.new()
	col.add_theme_constant_override("separation", 12)
	row.add_child(col)
	for b in [["내 자리", func(): chart.look_at_place(_me(), WIDE)], ["닫기", func(): toggle(false)]]:
		var q: Button = main._button(col, b[0], b[1])
		q.custom_minimum_size = Vector2(130, 62)
		q.add_theme_font_size_override("font_size", 24)
	var note := Label.new()
	note.text = "누르면\n그곳까지\n걸어가요"
	note.add_theme_font_size_override("font_size", 21)
	col.add_child(note)
	main.input.blockers.append(self)
	visible = false

func _me() -> Vector2:
	return main.follow

func toggle(on: bool) -> void:
	_shut = 0.0
	if on == visible: return
	visible = on
	if not on: return
	main.walker.prepare()
	var c: Dictionary = main.minimap._farm
	chart.image = load("res://assets/terrain/home-map%s.png" % ("-winter" if main.world.season == "winter" else ""))
	chart.box = Rect2(float(c.x0), float(c.z0), float(c.w), float(c.h))
	chart.spots = _spots()
	chart.size = CHART
	chart.look_at_place(_me(), WIDE)
	MapView.pop(main, self)

# 장소. 앞에 있을수록 이름을 먼저 적는다. go는 갈 자리(없으면 at에서 걸을 수 있는 가장 가까운 곳), at은 표시를 찍을 자리다
func _spots() -> Array:
	var w: World = main.world
	var f: Dictionary = w.farm.info
	var l := [{"name": "집", "at": Vector2(w.terrain.house.pos[0], w.terrain.house.pos[2]), "go": w.from_house(-4.2, 4.4)}]
	l.append({"name": "선착장", "at": Vector2(7.0, 38.0), "go": main.ride.stand, "look": Vector2(main.ride.home.origin.x, main.ride.home.origin.z)})
	for p in w.people.list: l.append({"name": Talk.NAME.get(p.who, "사람"), "follow": p})
	var b: Dictionary = w.terrain.bridge
	l.append({"name": "다리", "at": (Vector2(b.a[0], b.a[1]) + Vector2(b.b[0], b.b[1])) * 0.5})
	var put := func(title: String, group: String, id: String) -> void:
		for q in f.get(group, []):
			if q.name == id: l.append({"name": title, "at": Vector2(q.x, q.z)})
	put.call("창고", "yard", "storehouse")
	put.call("우물", "yard", "well")
	put.call("훈제막", "beach", "smokehouse")
	put.call("수련장", "training", "pell")
	for q in f.get("plots", []): l.append({"name": "텃밭" if q.name == "garden" else "돼지우리", "at": Vector2(q.rect[0] + q.rect[2], q.rect[1] + q.rect[3]) * 0.5})
	put.call("덕장", "beach", "rack1")
	for kind in [["barley", "보리밭"], ["oats", "귀리밭"]]:
		for q in f.get("fields", []):
			if q.kind != kind[0]: continue
			var c := Vector2.ZERO
			for v in q.poly: c += Vector2(v[0], v[1]) / q.poly.size()
			l.append({"name": kind[1], "at": c})
			break
	for q in f.get("gates", []): if q.name == "pasture": l.append({"name": "방목지", "at": Vector2(q.center[0], q.center[1] - 6.0)})
	if not f.get("haystacks", []).is_empty(): l.append({"name": "건초더미", "at": Vector2(f.haystacks[1].x, f.haystacks[1].z)})
	return l

func _go(p: Vector2, s: Dictionary) -> void:
	if _shut > 0.0: return
	if s.is_empty(): main.walker.go({"at": p})
	else:
		var t := {"name": s.name}
		if s.has("follow"): t.follow = s.follow
		else:
			t.at = s.get("go", s.at)
			t.look = s.get("look", s.at)
		main.walker.go(t)
	main.show_toast(("%s 쪽으로 가요." % s.name if not s.is_empty() else "고른 곳으로 가요.") + " 조이스틱을 밀면 멈춰요.")
	_shut = 1.2 # 그어진 길을 한 번 보여 주고 닫는다

func step(dt: float) -> void:
	if not visible: return
	if _shut > 0.0:
		_shut -= dt
		if _shut <= 0.0: toggle(false)
	if main.sea.on or main.ride.busy() or main.use.busy() or main.talk.busy(): toggle(false)
	chart.here = _me()
	chart.yaw = main.hero.yaw
	chart.way = main.walker.line()
	chart.queue_redraw()
