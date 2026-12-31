class_name Autopilot
extends RefCounted
# 자동 항해. 사용자가 2026-12-28에 "오토파일럿 기능도 넣어야 할 것 같아"라고 했다. 아래의 방식은 Claude가 정했다.
# - 메뉴의 지도에서 물을 누르면 그곳까지 바위를 피해 스스로 간다. "둘러보기"를 누르면 어장을 끝없이 돌아서, 보고만 있어도 된다.
# - 조이스틱을 밀거나 버튼을 누르면 바로 멈추고 사람이 이어서 몬다. 카메라는 가는 동안에도 마음대로 돌릴 수 있다.
# - 바람이 좋은 긴 길에서는 돛을 올리고, 바람을 마주하거나 다 와 가면 내리고 젓는다.
# - 사람이 모는 것과 똑같이 배를 다룬다: 조이스틱의 값을 만들어 boat_ride.gd에 넘길 뿐, 배를 직접 옮기지 않는다.
# - 길은 어장을 14 m 칸으로 나눈 격자에서 찾는다(A*). 바위에서 멀수록 싸게 쳐서 넉넉히 비켜 간다. 격자는 어장에 들어올 때 뒤에서 만든다.

const CELL := 14.0
const SAIL_FROM := 150.0 # 이보다 짧게 남았으면 돛을 올리지 않는다 (m)
const REACH := {"boat": 800.0, "ship": 1200.0} # 둘러볼 때 한 번에 가는 가장 먼 거리 (m). 더 멀면 같은 바다를 오래 본다
const CALM := 1.6        # 돌고 있는 몫을 미리 빼는 시간 (초). 작으면 배가 갈지자로 간다
const GIVE_UP := 14.0    # 이만큼의 시간(초) 동안 10 m도 못 가면 길을 다시 찾는다

var ride
var sea
var on := false
var tour := false      # 끝없이 둘러본다
var goal := Vector2.ZERO
var path := PackedVector2Array()
var left := 0.0        # 남은 길 (m)
var grids := {}        # 배의 이름 -> [AStarGrid2D, 칸마다 얕은 곳까지의 거리 (m)]
var _task := -1
var _made := {}
var _i := 0            # 지금 지나는 토막
var _still := 0.0
var _mark := Vector2.ZERO
var _tries := 0
var _wait := 0.0       # 돛을 올리고 내린 뒤로 흐른 시간 (초)
var _push := 0.0
var _side := 0.0      # 크게 돌 때 고른 쪽 (+1은 yaw가 커지는 쪽)
var _seen := []        # 둘러본 자리
var rng := RandomNumberGenerator.new()

func setup(r) -> void:
	ride = r
	rng.randomize()

# ---------------------------------------------------------------- 격자

# 어장에 들어올 때 부른다. 폰에서 화면이 멈추지 않게 다른 일꾼에게 맡긴다
func prepare(s) -> void:
	sea = s
	if not grids.is_empty() or _task >= 0: return
	_made = {}
	_task = WorkerThreadPool.add_task(_build.bind(s._deep, s.info.depth, s.info.range, _made))

func _ready_now() -> bool:
	if _task >= 0:
		WorkerThreadPool.wait_for_task_completion(_task)
		_task = -1
		grids = _made
	return not grids.is_empty()

func drop() -> void:
	stop()
	_ready_now()
	grids = {}
	_made = {}

# 배마다: 필요한 깊이, 길이 지나도 되는 가장 가까운 거리, 이 거리까지는 가까울수록 비싸다
const NEEDS := {"boat": [0.9, 16.0, 70.0], "ship": [1.8, 48.0, 160.0]}

static func _build(deep: PackedFloat32Array, g: Dictionary, r: Array, out: Dictionary) -> void:
	var nx := int(g.nx)
	var w := int((nx - 1) / 2.0)
	var h := int((int(g.nz) - 1) / 2.0)
	var x0 := float(g.x0) + CELL * 0.5
	var z0 := float(g.z0) + CELL * 0.5
	var top := PackedFloat32Array() # 칸 안에서 가장 얕은 곳의 높이
	top.resize(w * h)
	for j in h:
		for i in w:
			var k := j * 2 * nx + i * 2
			top[j * w + i] = maxf(maxf(maxf(maxf(deep[k], deep[k + 1]), maxf(deep[k + 2], deep[k + nx])), maxf(maxf(deep[k + nx + 1], deep[k + nx + 2]), maxf(deep[k + 2 * nx], deep[k + 2 * nx + 1]))), deep[k + 2 * nx + 2])
	var edge := PackedByteArray() # 어장의 끝 가까이
	edge.resize(w * h)
	for j in h:
		var b := pow(absf((z0 + j * CELL - float(r[1])) / float(r[3])), 4.0)
		for i in w: edge[j * w + i] = int(pow(absf((x0 + i * CELL - float(r[0])) / float(r[2])), 4.0) + b > 0.86)
	var isle := PackedFloat32Array() # 물 위로 보이는 섬까지의 거리
	isle.resize(w * h)
	for k in w * h: isle[k] = 0.0 if top[k] > 1.0 else 1e4
	_spread(isle, w, h)
	out.isle = isle
	for n in NEEDS:
		var q: Array = NEEDS[n]
		var far := PackedFloat32Array()
		far.resize(w * h)
		for k in w * h: far[k] = 0.0 if top[k] > -float(q[0]) or edge[k] == 1 else 1e4
		_spread(far, w, h)
		var a := AStarGrid2D.new()
		a.region = Rect2i(0, 0, w, h)
		a.cell_size = Vector2(CELL, CELL)
		a.offset = Vector2(x0, z0)
		a.diagonal_mode = AStarGrid2D.DIAGONAL_MODE_ONLY_IF_NO_OBSTACLES
		a.default_estimate_heuristic = AStarGrid2D.HEURISTIC_OCTILE
		a.default_compute_heuristic = AStarGrid2D.HEURISTIC_OCTILE
		a.update()
		for j in h:
			for i in w:
				var f := far[j * w + i]
				if f < float(q[1]) or i == 0 or j == 0 or i == w - 1 or j == h - 1: a.set_point_solid(Vector2i(i, j))
				elif f < float(q[2]): a.set_point_weight_scale(Vector2i(i, j), 1.0 + 5.0 * pow(1.0 - f / float(q[2]), 2.0))
		_only_open(a, far, w, h)
		var by := PackedVector2Array() # 섬 곁의 볼 만한 자리
		for j in range(0, h, 2):
			for i in range(0, w, 2):
				var k := j * w + i
				if far[k] > float(q[1]) + 14.0 and not a.is_point_solid(Vector2i(i, j)) and isle[k] < float(q[1]) + 110.0: by.append(Vector2(x0 + i * CELL, z0 + j * CELL))
		out[n] = [a, far, w, h, by]

# 트인 바다와 이어지지 않은 칸을 막는다. 섬 사이의 외딴 칸을 고르면 길이 없다
static func _only_open(a: AStarGrid2D, far: PackedFloat32Array, w: int, h: int) -> void:
	var top := 0
	for k in w * h:
		if far[k] > far[top]: top = k
	var seen := PackedByteArray()
	seen.resize(w * h)
	seen[top] = 1
	var todo := PackedInt32Array([top])
	while not todo.is_empty():
		var k := todo[-1]
		todo.remove_at(todo.size() - 1)
		for o in [1, -1, w, -w]: # 막힌 칸이 테두리를 두르고 있어서 밖으로 나가지 않는다
			var n: int = k + o
			if seen[n] == 1 or a.is_point_solid(Vector2i(n % w, n / w)): continue
			seen[n] = 1
			todo.append(n)
	for k in w * h: if seen[k] == 0: a.set_point_solid(Vector2i(k % w, k / w))

# 0인 칸까지의 거리를 두 번 훑어 채운다 (m)
static func _spread(far: PackedFloat32Array, w: int, h: int) -> void:
	var d := CELL * 1.4142
	for j in range(1, h - 1):
		for i in range(1, w - 1):
			var k := j * w + i
			far[k] = minf(far[k], minf(minf(far[k - 1], far[k - w]) + CELL, minf(far[k - w - 1], far[k - w + 1]) + d))
	for j in range(h - 2, 0, -1):
		for i in range(w - 2, 0, -1):
			var k := j * w + i
			far[k] = minf(far[k], minf(minf(far[k + 1], far[k + w]) + CELL, minf(far[k + w + 1], far[k + w - 1]) + d))

func _grid() -> Array:
	return grids["ship" if ride.crew != null else "boat"]

func _cell(p: Vector2) -> Vector2i:
	var a: AStarGrid2D = _grid()[0]
	return Vector2i(((p - a.offset) / CELL).round())

# 물 위로 보이는 섬까지의 거리 (m)
func isle(p: Vector2) -> float:
	var g := _grid()
	var c := _cell(p)
	if c.x < 0 or c.y < 0 or c.x >= int(g[2]) or c.y >= int(g[3]): return 1e4
	return grids.isle[c.y * int(g[2]) + c.x]

# 얕은 곳까지의 거리 (m)
func clear(p: Vector2) -> float:
	var g := _grid()
	var c := _cell(p)
	if c.x < 0 or c.y < 0 or c.x >= int(g[2]) or c.y >= int(g[3]): return 0.0
	return g[1][c.y * int(g[2]) + c.x]

# 갈 수 있는 가장 가까운 칸. 없으면 (-1, -1)
func _near(p: Vector2, reach: int) -> Vector2i:
	var a: AStarGrid2D = _grid()[0]
	var c := _cell(p)
	var best := Vector2i(-1, -1)
	var d := INF
	for r in reach + 1:
		for j in range(-r, r + 1):
			for i in range(-r, r + 1):
				if maxi(absi(i), absi(j)) != r: continue
				var q := c + Vector2i(i, j)
				if not a.is_in_boundsv(q) or a.is_point_solid(q): continue
				var e := a.get_point_position(q).distance_to(p)
				if e < d:
					d = e
					best = q
		if best.x >= 0 and d <= (r + 0.5) * CELL: break
	return best

# from에서 to까지의 길. 모퉁이를 줄여 곧은 토막으로 만든다. 갈 수 없으면 비어 있다
func route(from: Vector2, to: Vector2) -> PackedVector2Array:
	if not _ready_now(): return PackedVector2Array()
	var a: AStarGrid2D = _grid()[0]
	var s := _near(from, 12)
	var e := _near(to, 40)
	if s.x < 0 or e.x < 0: return PackedVector2Array()
	var raw := a.get_point_path(s, e)
	if raw.is_empty(): return raw
	var out := PackedVector2Array([from])
	var last := to if e == _cell(to) else raw[-1]
	var room := float(NEEDS["ship" if ride.crew != null else "boat"][1]) * 1.6
	var k := 0
	while k < raw.size() - 1:
		var n := mini(k + 60, raw.size() - 1)
		while n > k + 1 and not _open(raw[k], raw[n], room): n -= 1 if n - k < 8 else 3
		k = n
		out.append(raw[k] if k < raw.size() - 1 else last)
	if raw.size() == 1: out.append(last)
	return out

# 두 자리를 곧게 이어도 얕은 곳에 다가가지 않는가. 두 끝이 이미 가까우면 그만큼만 바란다
func _open(p: Vector2, q: Vector2, room: float) -> bool:
	var need := minf(room, minf(clear(p), clear(q)))
	var n := int(p.distance_to(q) / (CELL * 0.7)) + 1
	for i in range(1, n): if clear(p.lerp(q, float(i) / n)) < need - 1.0: return false
	return true

# ---------------------------------------------------------------- 시작과 끝

# 지도에서 고른 곳으로 간다. 길이 없으면 false
func go(to: Vector2) -> bool:
	if ride.phase != "go": return false
	tour = false
	return _plan(to)

# 어장을 끝없이 둘러본다
func wander() -> bool:
	if ride.phase != "go" or not _ready_now(): return false # 들어오자마자 누르면 격자가 다 만들어지기를 기다린다
	_seen = [ride.at]
	tour = _next()
	return tour

func _plan(to: Vector2) -> bool:
	var p := route(ride.at, to)
	if p.size() < 2: return false
	if ride.fish.busy(): ride.fish.stop()
	path = p
	goal = p[-1]
	_i = 0
	_still = 0.0
	_mark = ride.at
	_push = 0.0
	_side = 0.0
	if not on:
		_wait = 9.0
		_tries = 0
	on = true
	left = _rest()
	return true

func stop() -> void:
	on = false
	tour = false
	path = PackedVector2Array()
	left = 0.0

# 다음에 볼 자리: 새 떼와 아무 곳을 섞되, 섬 곁, 바람을 받는 쪽, 가 보지 않은 쪽을 먼저 고른다
func _next() -> bool:
	var best := Vector2.ZERO
	var top := -INF
	var r: Array = sea.info.range
	var by: PackedVector2Array = _grid()[4]
	var reach: float = REACH["ship" if ride.crew != null else "boat"]
	for n in 32:
		var p := Vector2(float(r[0]) + float(r[2]) * rng.randf_range(-0.85, 0.85), float(r[1]) + float(r[3]) * rng.randf_range(-0.85, 0.85))
		var plus := 0.0
		if n < sea.flock.sites.size():
			p = Vector2(sea.flock.sites[n][0], sea.flock.sites[n][1])
			plus = 0.8
		elif n % 2 == 0 and not by.is_empty(): # 섬 곁
			p = by[rng.randi_range(0, by.size() - 1)]
			plus = 0.9
		var d: float = p.distance_to(ride.at)
		if d < 250.0 or d > reach or sea.outside(p) > -120.0 or sea.ground(p) > -6.0: continue
		var k := plus + 0.8 * Sailing.drive(rad_to_deg(absf(wrapf(_wind() - (p - ride.at).angle(), -PI, PI))))
		for q in _seen: k -= 0.7 * (1.0 - smoothstep(120.0, 480.0, p.distance_to(q)))
		k -= 0.4 * absf(wrapf((p - ride.at).angle() - Vector2(sin(ride.yaw), cos(ride.yaw)).angle(), -PI, PI)) / PI # 뒤로 돌아가지 않는다
		if k > top:
			top = k
			best = p
	if top == -INF or not _plan(best): return false
	_seen.append(best)
	if _seen.size() > 6: _seen.pop_front()
	return true

func _wind() -> float:
	return Sea.WIND.angle()

func _rest() -> float:
	if path.size() < 2: return 0.0
	var s: float = ride.at.distance_to(path[_i + 1])
	for k in range(_i + 1, path.size() - 1): s += path[k].distance_to(path[k + 1])
	return s

# 길을 따라 d만큼 앞의 자리
func _ahead(d: float) -> Vector2:
	var a: Vector2 = path[_i]
	var b: Vector2 = path[_i + 1]
	var p := Geometry2D.get_closest_point_to_segment(ride.at, a, b)
	for k in range(_i + 1, path.size()):
		var s := p.distance_to(path[k])
		if s >= d: return p.lerp(path[k], d / s)
		d -= s
		p = path[k]
	return p

# ---------------------------------------------------------------- 몰기

# 손을 놓고 미끄러지는 거리는 빠르기에 비례한다: [젓다가, 돛을 내리기 시작해서] (초)
func _coast() -> Vector2:
	return Vector2(5.0, 7.0) if ride.crew != null else Vector2(2.2, 3.8)

# 사람이 준 조이스틱 대신 쓸 값. 사람이 밀면 멈추고 그 값을 그대로 돌려준다
func drive(dt: float, stick: Dictionary) -> Dictionary:
	_push = _push + dt if float(stick.get("m", 0.0)) > 0.3 else 0.0
	if _push > 0.12:
		stop()
		ride.main.show_toast("자동 항해를 멈췄습니다.")
		return stick
	var rig: Sailing = ride.rig
	var big: bool = ride.crew != null
	# 지난 토막을 넘긴다
	while _i < path.size() - 2:
		var a: Vector2 = path[_i]
		var b: Vector2 = path[_i + 1]
		if (ride.at - b).dot(b - a) < 0.0 and ride.at.distance_to(b) > (20.0 if big else 10.0): break
		_i += 1
	left = _rest()
	var v := absf(ride.v)
	if tour and left < 130.0 and _next(): left = _rest()
	# 고른 곳을 바로 옆으로 지나치면 그만 간다. 배가 도는 폭보다 가까워서, 그대로 두면 그 둘레를 끝없이 맴돈다
	var by: Vector2 = goal - ride.at
	var past: bool = _i >= path.size() - 2 and by.length() < (44.0 if big else 20.0) and absf(wrapf(atan2(by.x, by.y) - ride.yaw, -PI, PI)) > 1.2
	if not tour and (left < (22.0 if big else 9.0) or past or (v < 0.6 and left < 30.0 and not rig.on())) and not rig.on():
		stop()
		ride.main.show_toast("도착했습니다." + (" 새 떼 아래입니다. 줄을 내릴 수 있습니다." if not big and sea.bank(ride.at) > 0.5 else ""))
		return {}
	# 나아가지 못하면 길을 다시 찾는다
	_still += dt
	if ride.at.distance_to(_mark) > 10.0:
		_mark = ride.at
		_still = 0.0
		_tries = 0
	elif _still > GIVE_UP:
		_tries += 1
		if _tries > 2 or not _plan(goal):
			stop()
			ride.main.show_toast("길이 막혔습니다. 직접 몰아야 합니다.")
			return {}
	_wait += dt
	var coast := _coast()
	if rig.on():
		if rig.phase == "up" and rig.hoist >= rig._full() - 0.02 and _wait > 6.0 and ((not tour and left < v * coast.y + 12.0) or minf(_pull(60.0), _pull(170.0)) < 0.38 or (v < 2.5 and _here() < 0.25)):
			rig.stop()
			_wait = 0.0
	elif rig.can() and _wait > 8.0 and left > SAIL_FROM + 100.0 and minf(_pull(60.0), _pull(320.0)) > 0.60 and _here() > 0.45 and absf(_err(40.0)) < 0.45 and v > 2.0:
		rig.start()
		_wait = 0.0
	var e := _around(_err(maxf(30.0 if big else 14.0, v * (3.0 if big else 3.4))), v)
	if rig.on():
		var ease_ := smoothstep(0.6, 1.4, absf(e)) * 0.85 # 크게 돌 때에는 줄을 늦춰 천천히 돈다
		var x := -clampf(e * (2.0 if big else 1.7), -1.0, 1.0)
		return {"x": x, "y": ease_, "m": maxf(Vector2(x, ease_).length(), 0.06), "run": false}
	if not tour and left < v * coast.x: return {} # 손을 놓고 미끄러져 들어간다
	# 조이스틱은 카메라가 보는 쪽이 앞이다. 카메라를 어디로 돌려 놓았든 가려는 쪽으로 바꿔 준다
	var an: float = ride.main.cam.yaw + PI - (ride.yaw + clampf(e, -1.7, 1.7))
	return {"x": sin(an), "y": -cos(an), "m": clampf(left / 40.0, 0.45, 1.0), "run": left > 60.0}

# 길에서 d만큼 앞을 보려면 뱃머리를 얼마나 돌려야 하는가 (rad). 이미 돌고 있는 몫은 뺀다
func _err(d: float) -> float:
	var to: Vector2 = _ahead(d) - ride.at
	return wrapf(atan2(to.x, to.y) - ride.yaw - ride.turn * CALM, -PI, PI)

# 크게 돌아야 하면 어느 쪽으로 돌지 고른다. 긴 배는 뒤로 도는 데 80 m가 들어서, 가까운 쪽으로만 돌면 얕은 곳에 올라간다
func _around(e: float, v: float) -> float:
	if absf(e) < 1.0:
		_side = 0.0
		return e
	if _side == 0.0:
		_side = signf(e)
		var big: bool = ride.crew != null
		var r := clampf(v / (0.14 if big else 0.32), 26.0 if big else 8.0, 90.0)
		var near := _arc(_side, absf(e), r)
		if near < float(NEEDS["ship" if big else "boat"][1]) and _arc(-_side, TAU - absf(e), r) > near + CELL: _side = -_side
	return e if signf(e) == _side else e + TAU * _side

# 반지름 r로 an만큼 도는 동안 얕은 곳에 가장 다가간 거리
func _arc(side: float, an: float, r: float) -> float:
	var c: Vector2 = ride.at + Vector2(cos(ride.yaw), -sin(ride.yaw)) * side * r
	var m := INF
	for i in 9:
		var y: float = ride.yaw + side * an * i / 8.0
		m = minf(m, clear(c - Vector2(cos(y), -sin(y)) * side * r))
	return m

# 지금 뱃머리가 보는 쪽으로 돛이 받는 힘 (0~1)
func _here() -> float:
	return Sailing.drive(rad_to_deg(absf(wrapf(_wind() - Vector2(sin(ride.yaw), cos(ride.yaw)).angle(), -PI, PI))))

# 앞으로 d만큼 가는 동안 돛이 받는 힘의 평균 (0~1)
func _pull(d: float) -> float:
	d = minf(d, left)
	var n := int(d / 30.0) + 1
	var sum := 0.0
	var p: Vector2 = ride.at
	for i in n:
		var q := _ahead(d * (i + 1) / n)
		sum += Sailing.drive(rad_to_deg(absf(wrapf(_wind() - (q - p).angle(), -PI, PI)))) if q.distance_to(p) > 0.5 else 0.5
		p = q
	return sum / n
