class_name Minimap
extends Control
# 미니맵 (#91, #92). 농장에서는 숨기고 원해와 대도시, 약탈지에서는 보인다. 북쪽이 위인 것이 기본이고 설정에서 바꾼다 (사용자가 정함, 2026-12-28).
# 지도 그림은 pipeline/terrain/minimap.py와 bake_offshore.py가 게임의 땅에서 굽는다. (모양과 수치는 Claude가 정한 결정이다)
# 누르면 화면 가운데에 확대 지도가 펼쳐진다 (map_sheet.gd). 크기는 사용자가 폰에서 18 mm가 너무 작다고 해서 23 mm로 키웠다.
# 새 맵을 만들면 SHOW에 한 줄, _chart()에 그림과 범위를 더한다.

const SHOW := {"farm": false, "sea": true, "town": true, "raid": true} # "자동"일 때 맵마다 보이는가
const REACH := {"farm": 48.0, "sea": 420.0}  # 가운데에서 가장자리까지의 거리(m)
const MM := 23.0         # 지름(mm)
const EDGE := 18.0
const FADE := 0.2
const RED := Color(0.89, 0.31, 0.18)
const GOLD := Color(1.0, 0.84, 0.36)
const INK := Color(0.10, 0.10, 0.09)

var main
var pick := {"show": "auto", "up": "north", "side": "left"} # 설정 (settings_ui.gd)
var disc := ColorRect.new()
var marks := Control.new()
var mat := ShaderMaterial.new()
var alpha := 0.0
var turn := 0.0          # 지도를 돌린 각
var mid := Vector2.ZERO  # 가운데의 자리 (세계의 x, z)
var px := 1.0            # 1 m의 화면 단위
var _place := ""
var _season := ""
var _farm := {}
var _icons: Texture2D
var _rim := PackedVector2Array()
var here := Vector2.ZERO # 내가 있는 자리
var hold := false        # 재기가 미니맵의 몫을 재느라 숨긴 동안 (bench.gd)
var _press := -2         # 누른 손가락 (마우스는 -1)

func setup(m) -> void:
	main = m
	mouse_filter = MOUSE_FILTER_IGNORE
	mat.shader = load("res://shaders/minimap.gdshader")
	disc.material = mat
	for c: Control in [disc, marks]:
		c.mouse_filter = MOUSE_FILTER_IGNORE
		add_child(c)
		c.set_anchors_and_offsets_preset(PRESET_FULL_RECT)
	marks.draw.connect(_draw_marks)
	marks.texture_filter = TEXTURE_FILTER_LINEAR_WITH_MIPMAPS
	_icons = load("res://assets/ui/map-icons.png")
	_farm = JSON.parse_string(FileAccess.get_file_as_string("res://data/home-map.json"))
	var cfg := ConfigFile.new()
	cfg.load(main.SETTINGS_PATH)
	for k in pick: pick[k] = str(cfg.get_value("map", k, pick[k]))
	main.input.blockers.append(self)
	visible = false

func set_pick(k: String, v: String) -> void:
	pick[k] = v
	var cfg := ConfigFile.new()
	cfg.load(main.SETTINGS_PATH)
	cfg.set_value("map", k, v)
	cfg.save(main.SETTINGS_PATH)

func place() -> String:
	return "sea" if main.sea != null and main.sea.on else "farm"

# 이 맵에서 보이기로 한 것인가. 이야기 중이라 잠깐 숨은 것은 따지지 않는다
func wanted() -> bool:
	return pick.show == "on" or (pick.show == "auto" and bool(SHOW.get(place(), true)))

func _away() -> bool:
	return main.talk.busy() or maxf(main.use.dark, main.ride.dark) > 0.3 \
		or main.sheet.visible or (place() == "sea" and main.ride.phase != "go")

func step(dt: float) -> void:
	var on := wanted() and not _away()
	alpha = move_toward(alpha, 1.0 if on else 0.0, dt / FADE)
	if hold: alpha = 0.0
	if place() != _place: alpha = 0.0 # 맵이 바뀐 장에는 앞 맵의 지도를 비추지 않는다
	visible = alpha > 0.0
	if not on: _press = -2
	if place() != _place or main.world.season != _season: _chart()
	if not visible: return
	modulate.a = smoothstep(0.0, 1.0, alpha)
	_layout()
	var at_sea := _place == "sea"
	# 몸은 걸음마다 앞뒤로 튀므로 카메라가 따라가는 고른 자리(main.follow)를 가운데로 삼는다
	here = main.ride.at if at_sea else main.follow
	var box := _box()
	mid = here
	var ca := Vector2(-sin(main.cam.yaw), -cos(main.cam.yaw)) # 카메라가 보는 쪽 (x, z)
	turn = -atan2(ca.x, -ca.y) if pick.up == "view" else 0.0
	var reach := float(REACH.get(_place, 60.0))
	px = size.x * 0.5 / reach
	mat.set_shader_parameter("mid", (mid - box.position) / box.size)
	mat.set_shader_parameter("span", Vector2.ONE * reach / box.size)
	mat.set_shader_parameter("turn", turn)
	mat.set_shader_parameter("look", ca.rotated(turn).angle())
	mat.set_shader_parameter("dim", lerpf(0.55, 1.0, smoothstep(0.1, 0.7, main.world.day_k)))
	marks.queue_redraw()

func _layout() -> void:
	var d := roundf(clampf(MM * main.act_ui._mm(), 180.0, 270.0))
	var s: Vector2 = main.ui_root.size
	var under: bool = main.debug_top.visible # 디버그 버튼들이 펴져 있으면 그 아래로 내려간다
	size = Vector2(d, d)
	position = Vector2(EDGE, 72.0 if under else EDGE) if pick.side == "left" else Vector2(s.x - PauseUI.WIDE - 14.0 - d, 132.0 if under else EDGE)

func _box() -> Rect2:
	var c: Dictionary = main.sea.info.chart if _place == "sea" else _farm
	return Rect2(float(c.x0), float(c.z0), float(c.w), float(c.h))

func _chart() -> void:
	_place = place()
	_season = main.world.season
	var f := "offshore-chart" if _place == "sea" else ("home-map-winter" if _season == "winter" else "home-map")
	mat.set_shader_parameter("chart", load("res://assets/terrain/%s.png" % f))
	if _place == "sea" and _rim.is_empty():
		for i in 241: _rim.append(main.sea.rim(TAU * i / 240.0))

# 세계의 자리를 미니맵 안의 자리로
func at(p: Vector2) -> Vector2:
	return size * 0.5 + ((p - mid) * px).rotated(turn)

# 가장자리 밖이면 테두리에 붙인다
func _held(p: Vector2) -> Vector2:
	return size * 0.5 + (at(p) - size * 0.5).limit_length(size.x * 0.5 - 13.0)

func _inside(p: Vector2, gap := 6.0) -> bool:
	return p.distance_to(size * 0.5) < size.x * 0.5 - gap

func _line(way: PackedVector2Array, col: Color, w: float) -> void:
	var c := size * 0.5
	var r := size.x * 0.5 - 6.0
	for i in way.size() - 1:
		var a := way[i]
		var b := way[i + 1]
		if Geometry2D.get_closest_point_to_segment(c, a, b).distance_to(c) >= r: continue
		var k := Geometry2D.segment_intersects_circle(a, b, c, r) # 동그라미를 지나는 자리의 비율. 지나지 않으면 -1
		var j := Geometry2D.segment_intersects_circle(b, a, c, r)
		marks.draw_line(a.lerp(b, k) if k >= 0.0 and not a.distance_to(c) < r else a, b.lerp(a, j) if j >= 0.0 and not b.distance_to(c) < r else b, col, w, true)

func _dot(p: Vector2, r: float, col: Color, edge: Color) -> void:
	marks.draw_circle(p, r + 1.2, edge, true, -1.0, true)
	marks.draw_circle(p, r, col, true, -1.0, true)

# 사람: 확대 지도와 같은 그림 (pipeline/ui/map_art.py)
func _person(q: Vector2, who: String) -> void:
	var i: int = maxi(main.sheet.art.icons.find(who), 0)
	marks.draw_texture_rect_region(_icons, Rect2(q - Vector2.ONE * 13.0, Vector2.ONE * 26.0), Rect2((i % 8) * 128, int(i / 8.0) * 128, 128, 128))

func _draw_marks() -> void:
	var c := at(here)
	var yaw: float = main.hero.yaw
	if _place == "sea":
		yaw = main.ride.yaw
		var edge := PackedVector2Array()
		if main.sea.outside(mid) > -470.0:
			for q in _rim: edge.append(at(q))
			_line(edge, Color(GOLD, 0.9), 2.0)
		for i in main.sea.flock.sites.size():
			var b: Array = main.sea.flock.sites[i]
			var q := at(Vector2(b[0], b[1]))
			if _inside(q, float(b[2]) * px + 6.0): marks.draw_arc(q, float(b[2]) * px, 0.0, TAU, 40, Color(1, 1, 1, 0.9), 2.0, true)
			else: marks.draw_arc(_held(Vector2(b[0], b[1])), 6.0, 0.0, TAU, 20, Color(1, 1, 1, 0.9), 2.0, true) # 멀리 있으면 방향만 알린다
		var a: Autopilot = main.ride.auto
		if a.on and a.path.size() > 1:
			var way := PackedVector2Array([c])
			for q in a.path.slice(a._i + 1): way.append(at(q))
			_line(way, Color(1, 1, 1, 0.95), 2.5)
			_dot(_held(a.path[-1]), 4.5, GOLD, INK)
		# 바람: 불어오는 쪽의 테두리에서 안을 가리킨다. 네모돛은 바람을 거슬러 가지 못한다
		var w: Vector2 = Sea.WIND.normalized().rotated(turn)
		var n := w.orthogonal()
		var o := size * 0.5 - w * (size.x * 0.5 - 9.0)
		if o.distance_to(Vector2(40.0, 62.0) * size.x / 240.0) < 66.0 * size.x / 240.0: o = size * 0.5 + w * (size.x * 0.5 - 27.0) # 왼쪽 위의 문자판(sky_ui.gd)에 가리면 바람이 나가는 쪽에 그린다
		for k in 2:
			var h := o + w * (6.0 * k + 6.0)
			marks.draw_polyline(PackedVector2Array([h - w * 6.0 + n * 7.0, h, h - w * 6.0 - n * 7.0]), INK, 5.0, true)
		for k in 2:
			var h := o + w * (6.0 * k + 6.0)
			marks.draw_polyline(PackedVector2Array([h - w * 6.0 + n * 7.0, h, h - w * 6.0 - n * 7.0]), Color(0.72, 0.92, 1.0), 2.5, true)
	else:
		var b: Vector3 = main.ride.home.origin
		if _inside(at(Vector2(b.x, b.z)), 9.0): _dot(at(Vector2(b.x, b.z)), 4.5, Color(0.47, 0.29, 0.16), Color.WHITE)
		for p in main.world.people.list:
			var q := at(Vector2(p.node.position.x, p.node.position.z))
			if _inside(q, 15.0): _person(q, p.who)
		var l := PackedVector2Array()
		for q in main.walker.line(): l.append(at(q))
		if l.size() > 1:
			l[0] = c
			_line(l, Color(1, 1, 1, 0.95), 2.5)
			_dot(_held(main.walker.path[-1]), 4.5, GOLD, INK)
		var hp: Array = main.world.terrain.house.pos
		var h := _held(Vector2(hp[0], hp[2]))
		var roof := PackedVector2Array([h + Vector2(-8, 0), h + Vector2(0, -8), h + Vector2(8, 0), h + Vector2(5.5, 0), h + Vector2(5.5, 6.5), h + Vector2(-5.5, 6.5), h + Vector2(-5.5, 0)])
		marks.draw_colored_polygon(roof, Color.WHITE)
		roof.append(roof[0])
		marks.draw_polyline(roof, INK, 1.4, true)
	var f := Vector2(sin(yaw), cos(yaw)).rotated(turn)
	var s := f.orthogonal()
	var arrow := PackedVector2Array([c + f * 11.0, c - f * 8.0 + s * 8.0, c - f * 4.0, c - f * 8.0 - s * 8.0])
	marks.draw_colored_polygon(arrow, RED)
	arrow.append(arrow[0])
	marks.draw_polyline(arrow, Color.WHITE, 2.0, true)
	# 북쪽
	var u := size * 0.5 + Vector2(0, -1).rotated(turn) * (size.x * 0.5 - 10.0)
	_dot(u, 9.0, INK, Color.WHITE)
	var font := get_theme_default_font()
	var fs := 13
	var wide := font.get_string_size("N", HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x
	marks.draw_string(font, u + Vector2(-wide * 0.5, (font.get_ascent(fs) - font.get_descent(fs)) * 0.5), "N", HORIZONTAL_ALIGNMENT_LEFT, -1, fs, Color.WHITE)

# 누르면 확대 지도가 열린다. 터치를 직접 받아 조이스틱을 민 채로도 눌린다
func _input(e: InputEvent) -> void:
	var id := -2
	if e is InputEventScreenTouch: id = e.index
	elif e is InputEventMouseButton and e.button_index == MOUSE_BUTTON_LEFT and e.device != InputEvent.DEVICE_ID_EMULATION: id = -1
	if id == -2 or not is_visible_in_tree(): return
	var hit := Rect2(position, size).has_point(main.input._to_local(e.position))
	if e.pressed:
		if hit and _press == -2: _press = id
	elif id == _press:
		_press = -2
		if hit: main.sheet.toggle(true)
