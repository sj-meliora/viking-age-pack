class_name Walker
extends RefCounted
# 스스로 걸어가기 (#93). 사용자가 2026-12-28에 "그안의 오브젝트 또는 위치를 클릭하면 그 위치로 움직이는거지"라고 했다. 아래의 방식은 Claude가 정했다.
# - 지도에서 고른 곳까지 벽과 울타리, 바위를 피해 걷는다. 멀면 뛰고, 다 와 가면 걷는다. 길을 따라가고, 밭과 물은 되도록 돌아간다.
# - 조이스틱을 밀면 바로 멈추고 사람이 이어서 걷는다. 카메라는 가는 쪽으로 천천히 돌고, 손가락으로 돌리면 잠시 그대로 둔다.
# - 자동 항해(autopilot.gd)처럼 조이스틱의 값을 만들어 hero.gd에 넘길 뿐, 몸을 직접 옮기지 않는다.
# - 길은 걸을 수 있는 땅을 0.3 m 칸으로 나눈 격자에서 찾는다(A*). 격자를 만들고 길을 찾는 셈은 다른 일꾼이 해서 화면이 멈추지 않는다.
# 농장에 매인 것은 _gather()뿐이다. 대도시도 막는 선(world.add_wall, obstacles)과 갈 수 있는 테두리(terrain.walk)를 주면 그대로 쓴다.

const CELL := 0.3        # 집의 문(폭 1.15 m)을 지나갈 만큼 곱다
const FAR := 0.9         # 막는 것에서 이만큼까지는 가까울수록 비싸다 (m)
const COST := {"path": 1.0, "grass": 1.35, "crop": 2.4, "water": 5.0}
const RUN_FROM := 12.0   # 이보다 멀면 뛴다 (m)
const NEAR := 0.45       # 이만큼 다가가면 다 온 것이다 (m)
const GIVE_UP := 2.5     # 이만큼의 시간(초) 동안 0.5 m도 못 가면 길을 다시 찾는다

var main
var on := false
var goal := Vector2.ZERO
var path := PackedVector2Array()
var left := 0.0
var spot := {}           # 고른 물건. follow가 있으면 움직이는 사람이다
var _g := {}             # 격자: a(AStarGrid2D), clear, cost, reach, w, h, o
var _key := ""
var _task := -1
var _job := {}
var _i := 0
var _mark := Vector2.ZERO
var _still := 0.0
var _tries := 0
var _push := 0.0
var _look := 9.0         # 손가락으로 화면을 돌린 뒤로 흐른 시간(초)
var _turn := 0.0
var _again := 0.0
var _old := false        # 다른 곳을 다시 골라서, 지금 찾고 있는 길은 버린다

func setup(m) -> void:
	main = m

func _here() -> Vector2:
	return Vector2(main.hero.position.x, main.hero.position.z)

# ---------------------------------------------------------------- 격자

# 지도를 열 때 부른다. 철이 바뀌어 막는 것이 달라졌으면 다시 만든다
func prepare() -> void:
	var w: World = main.world
	var key := "%s %d" % [w.season, w.obstacles.size()]
	if _task >= 0 or (key == _key and not _g.is_empty()): return
	_key = key
	_g = {}
	_job = {}
	_task = WorkerThreadPool.add_task(_build.bind(_gather(), _job))

func ready_now() -> bool:
	return _task < 0 and not _g.is_empty()

# 원해로 나갈 때 부른다: 격자는 30 MB쯤이다
func drop() -> void:
	stop()
	_finish()
	_g = {}

func _finish() -> void:
	if _task < 0: return
	WorkerThreadPool.wait_for_task_completion(_task)
	_task = -1
	if _job.has("g"): _g = _job.g

func _gather() -> Dictionary:
	var w: World = main.world
	var segs := {} # [a, b] -> 막는 반지름. 한 선이 여러 칸에 들어 있어서 한 번만 센다
	var boxes := []
	for o in w.obstacles:
		if o.has("person") or o.has("animal"): continue
		if o.has("box"): boxes.append([w.from_house(o.c.x, o.c.y), o.h.length()])
		elif o.has("seg"): segs[[o.a, o.b]] = maxf(float(o.r), float(segs.get([o.a, o.b], 0.0)))
		else: segs[[Vector2(o.x, o.z), Vector2(o.x, o.z)]] = float(o.r)
	for k in w._walk_cells:
		for o in w._walk_cells[k]: segs[[o.a, o.b]] = maxf(float(o.r), float(segs.get([o.a, o.b], 0.0)))
	var loop := PackedVector2Array()
	for q in w.terrain.walk: loop.append(Vector2(q[0], q[1]))
	return {"segs": segs, "boxes": boxes, "loop": loop, "world": w, "start": Vector2(w.terrain.start.pos[0], w.terrain.start.pos[1])}

static func _build(d: Dictionary, out: Dictionary) -> void:
	var loop: PackedVector2Array = d.loop
	var w: World = d.world
	var lo := loop[0]
	var hi := loop[0]
	for q in loop:
		lo = lo.min(q)
		hi = hi.max(q)
	var nx := int((hi.x - lo.x) / CELL) + 1
	var nz := int((hi.y - lo.y) / CELL) + 1
	var clear := PackedFloat32Array() # 몸을 뺀 빈틈 (m). 음수이면 설 수 없다
	clear.resize(nx * nz)
	clear.fill(-1.0)
	for j in nz: # 테두리의 안쪽
		var z := lo.y + j * CELL
		var xs := []
		var b := loop[loop.size() - 1]
		for a in loop:
			if (a.y > z) != (b.y > z): xs.append((b.x - a.x) * (z - a.y) / (b.y - a.y) + a.x)
			b = a
		xs.sort()
		for k in range(0, xs.size() - 1, 2):
			for i in range(maxi(ceili((xs[k] - lo.x) / CELL), 0), mini(floori((xs[k + 1] - lo.x) / CELL), nx - 1) + 1): clear[j * nx + i] = FAR
	for s in d.segs:
		var a: Vector2 = s[0]
		var b: Vector2 = s[1]
		var r: float = d.segs[s] + Hero.BODY_RADIUS
		var m := Vector2.ONE * (r + FAR)
		var p := ((a.min(b) - m - lo) / CELL).ceil()
		var q := ((a.max(b) + m - lo) / CELL).floor()
		var ab := b - a
		var l2 := maxf(ab.length_squared(), 1e-9)
		for j in range(maxi(int(p.y), 0), mini(int(q.y), nz - 1) + 1):
			for i in range(maxi(int(p.x), 0), mini(int(q.x), nx - 1) + 1):
				var c := lo + Vector2(i, j) * CELL
				var e := c.distance_to(a + ab * clampf((c - a).dot(ab) / l2, 0.0, 1.0)) - r
				if e < clear[j * nx + i]: clear[j * nx + i] = e
	for bx in d.boxes:
		var c0: Vector2 = bx[0]
		var r: float = bx[1] + Hero.BODY_RADIUS
		for j in range(maxi(int((c0.y - r - lo.y) / CELL), 0), mini(int((c0.y + r - lo.y) / CELL) + 1, nz - 1) + 1):
			for i in range(maxi(int((c0.x - r - lo.x) / CELL), 0), mini(int((c0.x + r - lo.x) / CELL) + 1, nx - 1) + 1):
				clear[j * nx + i] = minf(clear[j * nx + i], (lo + Vector2(i, j) * CELL).distance_to(c0) - r)
	# 처음 자리에서 이어진 땅만 남긴다: 닫힌 우리 안을 누르면 우리 앞까지만 간다
	var reach := PackedByteArray()
	reach.resize(nx * nz)
	var s0 := Vector2i(((d.start - lo) / CELL).round())
	var todo := PackedInt32Array([s0.y * nx + s0.x])
	reach[todo[0]] = 1
	var n := 0
	while n < todo.size():
		var k := todo[n]
		n += 1
		var x := k % nx
		for t in [k - 1 if x > 0 else -1, k + 1 if x < nx - 1 else -1, k - nx, k + nx]:
			if t >= 0 and t < reach.size() and reach[t] == 0 and clear[t] >= 0.0:
				reach[t] = 1
				todo.append(t)
	var a := AStarGrid2D.new()
	a.region = Rect2i(0, 0, nx, nz)
	a.cell_size = Vector2(CELL, CELL)
	a.offset = lo
	a.diagonal_mode = AStarGrid2D.DIAGONAL_MODE_ONLY_IF_NO_OBSTACLES
	a.default_estimate_heuristic = AStarGrid2D.HEURISTIC_OCTILE
	a.default_compute_heuristic = AStarGrid2D.HEURISTIC_OCTILE
	a.update()
	a.fill_solid_region(a.region, true)
	var cost := PackedFloat32Array()
	cost.resize(nx * nz)
	cost.fill(INF)
	for k in todo:
		var at := Vector2i(k % nx, int(k / float(nx)))
		var p := lo + Vector2(at) * CELL
		var c: float = COST[_kind(w, p)] + 1.5 * pow(1.0 - minf(clear[k], FAR) / FAR, 2.0)
		cost[k] = c
		a.set_point_solid(at, false)
		a.set_point_weight_scale(at, c)
	out.g = {"a": a, "clear": clear, "cost": cost, "reach": reach, "w": nx, "h": nz, "o": lo}

static func _kind(w: World, p: Vector2) -> String:
	var y := w.height(p.x, p.y)
	if w.deck_y(p.x, p.y) > y: return "path"
	if y < -0.05 or w.brook_y(p.x, p.y) > y + 0.03: return "water"
	var g := w.farm._at(p.x, p.y)
	if g.r > 0.4: return "path"
	return "crop" if g.g > 0.5 else "grass"

static func _at(g: Dictionary, p: Vector2) -> int:
	var c := Vector2i(((p - (g.o as Vector2)) / CELL).round())
	return c.y * int(g.w) + c.x if c.x >= 0 and c.y >= 0 and c.x < int(g.w) and c.y < int(g.h) else -1

# 걸어서 갈 수 있는 가장 가까운 칸. 없으면 (-1, -1)
static func _near(g: Dictionary, p: Vector2, reach: float) -> Vector2i:
	var c := Vector2i(((p - (g.o as Vector2)) / CELL).round())
	var best := Vector2i(-1, -1)
	var d := INF
	for r in int(reach / CELL) + 1:
		if (r - 1) * CELL > d: break
		for j in range(-r, r + 1):
			for i in (range(-r, r + 1) if absi(j) == r else [-r, r]):
				var q := c + Vector2i(i, j)
				if q.x < 0 or q.y < 0 or q.x >= int(g.w) or q.y >= int(g.h) or g.reach[q.y * int(g.w) + q.x] == 0: continue
				var e := Vector2(i, j).length() * CELL
				if e < d:
					d = e
					best = q
	return best

# from에서 to까지의 길. 모퉁이를 줄여 곧은 토막으로 만든다. 갈 수 없으면 비어 있다
static func route(g: Dictionary, from: Vector2, to: Vector2, out: Dictionary) -> void:
	out.path = PackedVector2Array()
	var a: AStarGrid2D = g.a
	var s := _near(g, from, 3.0)
	var e := _near(g, to, 400.0)
	if s.x < 0 or e.x < 0: return
	var raw := a.get_point_path(s, e)
	if raw.is_empty(): return
	var sum := PackedFloat32Array([0.0]) # 그 칸까지의 값
	for k in range(1, raw.size()): sum.append(sum[k - 1] + raw[k - 1].distance_to(raw[k]) * 0.5 * (g.cost[_at(g, raw[k - 1])] + g.cost[_at(g, raw[k])]))
	var way := PackedVector2Array([from])
	var k := 0
	while k < raw.size() - 1:
		var n := mini(k + 64, raw.size() - 1)
		while n > k + 1 and not _open(g, raw[k], raw[n], (sum[n] - sum[k]) * 1.03 + 0.05): n -= 1 if n - k < 9 else 4
		k = n
		way.append(raw[k])
	if way.size() == 1: way.append(raw[-1])
	out.path = way

# 곧게 이어도 막히지 않고, 칸을 따라가는 것보다 비싸지 않은가
static func _open(g: Dictionary, p: Vector2, q: Vector2, most: float) -> bool:
	var l := p.distance_to(q)
	var n := int(l / 0.2) + 1
	var c := 0.0
	for i in n:
		var k := _at(g, p.lerp(q, (i + 0.5) / n))
		if k < 0 or g.clear[k] < 0.0: return false
		c += float(g.cost[k]) * l / n
		if c > most: return false
	return true

# ---------------------------------------------------------------- 시작과 끝

# 지도에서 고른 곳으로 간다. to는 {at, follow(움직이는 것의 사전), look(다 와서 바라볼 자리), then(다 와서 할 일)}
func go(to: Dictionary) -> void:
	spot = to
	on = true
	_tries = 0
	_push = 0.0
	_again = 0.0
	path = PackedVector2Array()
	left = 0.0
	_old = _task >= 0 and not _g.is_empty()
	prepare()

func _target() -> Vector2:
	return spot.follow.pos if spot.has("follow") else spot.at

func _plan() -> void:
	goal = _target()
	_job = {}
	_task = WorkerThreadPool.add_task(route.bind(_g, _here(), goal, _job))

func stop() -> void:
	on = false
	path = PackedVector2Array()
	left = 0.0
	spot = {}

func _halt(text := "") -> Dictionary:
	stop()
	if text != "": main.show_toast(text)
	return {"x": 0.0, "y": 0.0, "m": 0.0, "run": false}

# 지도에 그을 남은 길
func line() -> PackedVector2Array:
	if not on or path.size() < 2: return PackedVector2Array()
	var l := PackedVector2Array([_here()])
	l.append_array(path.slice(_i + 1))
	return l

func _rest() -> float:
	var s := _here().distance_to(path[_i + 1])
	for k in range(_i + 1, path.size() - 1): s += path[k].distance_to(path[k + 1])
	return s

# 길을 따라 d만큼 앞의 자리
func _ahead(d: float) -> Vector2:
	var p := Geometry2D.get_closest_point_to_segment(_here(), path[_i], path[_i + 1])
	for k in range(_i + 1, path.size()):
		var s := p.distance_to(path[k])
		if s >= d: return p.lerp(path[k], d / s)
		d -= s
		p = path[k]
	return p

# ---------------------------------------------------------------- 걷기

# 사람이 준 조이스틱 대신 쓸 값. 사람이 밀면 멈추고 그 값을 그대로 돌려준다
func drive(dt: float, stick: Dictionary) -> Dictionary:
	if _task >= 0 and WorkerThreadPool.is_task_completed(_task):
		_finish()
		if _old: _old = false
		elif on and _job.has("path"):
			if _job.path.size() < 2: return _halt("그곳까지 가는 길이 없어요.")
			path = _job.path
			_i = 0
			_mark = _here()
			_still = 0.0
	if main.sea.on and not _g.is_empty(): drop()
	if not on:
		_turn = move_toward(_turn, 0.0, dt * 1.2) if main.cam_look <= 0.5 else 0.0 # 다 온 뒤에 카메라가 뚝 멈추지 않게 한다
		if _turn != 0.0: main.cam.yaw += _turn * dt
		return stick
	if main.ride.busy() or main.use.busy() or main.talk.busy():
		_turn = 0.0
		return _halt()
	_push = _push + dt if float(stick.get("m", 0.0)) > 0.3 else 0.0
	if _push > 0.12:
		stop()
		return stick
	if _task < 0 and path.is_empty() and not _g.is_empty(): _plan()
	if path.size() < 2: return {"x": 0.0, "y": 0.0, "m": 0.0, "run": false} # 길을 찾는 동안에는 서 있는다
	var h := _here()
	if spot.has("follow"): # 사람은 움직이므로 가끔 길을 고친다
		_again += dt
		if h.distance_to(_target()) < 1.35: return _arrive()
		if _again > 1.0 and _task < 0 and goal.distance_to(_target()) > 0.8:
			_again = 0.0
			_plan()
	while _i < path.size() - 2 and ((h - path[_i + 1]).dot(path[_i + 1] - path[_i]) >= 0.0 or h.distance_to(path[_i + 1]) < 0.35): _i += 1
	left = _rest()
	if left < NEAR + main.hero.speed * 0.18 and not (spot.has("follow") and h.distance_to(_target()) > 1.8): return _arrive()
	_still += dt
	if h.distance_to(_mark) > 0.5:
		_mark = h
		_still = 0.0
	elif _still > GIVE_UP and _task < 0:
		_tries += 1
		_still = 0.0
		if _tries > 3: return _halt("길이 막혔어요. 직접 걸어 주세요.")
		_plan()
	var k := _at(_g, h)
	var room := float(_g.clear[k]) if k >= 0 else 0.0
	var run: bool = left > RUN_FROM or (main.hero.state == "run" and left > 4.0)
	if main.hero.inside: run = false
	var to := _ahead(clampf(room * 1.6, 0.45, 1.8 if run else 1.0)) - h
	var yaw := atan2(to.x, to.y)
	_camera(dt, yaw)
	# 조이스틱은 카메라가 보는 쪽이 앞이다
	var an: float = main.cam.yaw + PI - yaw
	return {"x": sin(an), "y": -cos(an), "m": 1.0 if run else 0.5, "run": run}

# 다 왔다: 고른 것을 바라보고 선다
func _arrive() -> Dictionary:
	var then: Callable = spot.get("then", Callable())
	var to: Vector2 = _target() if spot.has("follow") else spot.get("look", spot.at)
	var d := to - _here()
	if d.length() > 0.5: main.hero.target_yaw = atan2(d.x, d.y)
	var r := _halt()
	if then.is_valid(): then.call()
	return r

# 카메라를 가는 쪽의 뒤로 천천히 돌린다. 손가락으로 돌린 뒤 3초 동안은 그대로 둔다
func _camera(dt: float, yaw: float) -> void:
	_look = 0.0 if main.cam_look > 0.5 else _look + dt
	var e := wrapf(yaw + PI - main.cam.yaw, -PI, PI)
	var want := clampf(e * 0.8, -0.7, 0.7) if _look > 3.0 and absf(e) > 0.12 else 0.0
	_turn = move_toward(_turn, want, dt * 0.9)
	main.cam.yaw += _turn * dt
