class_name Interact
extends RefCounted
# 가까이 있는 사람이나 물건 하나를 고른다 (#66, Claude가 정한 결정). 무엇을 하는지는 모르고, 고른 것과 할 수 있는 일만 안다.
# 대상은 사전 한 줄이다. add()로 넣는다.
#   name: 이름표에 적을 이름
#   at: 서는 자리나 물건의 가운데(세계의 x, z). 대신 seg: [a, b]면 길쭉한 물건, follow: 사전이면 그 사전의 pos를 따라간다(사람, 짐승)
#   r: 물건의 반지름(없으면 0). 거리를 여기까지 잰다
#   look: 이름표와 바라보는 쪽의 자리(Vector3). 없으면 at에서 top(m)만큼 위
#   reach: 닿는 거리(없으면 REACH)
#   acts: 할 수 있는 일. {id, text, when}의 목록이고, 비어 있으면 고르지 않는다
#     when: {"night": 참/거짓, "season": ["winter", ...], "hold": "들고 있는 것"}. 적은 것이 모두 맞을 때만 할 수 있다
#   run: func(id). 버튼을 눌렀을 때 부른다
# 고르는 규칙: 닿는 거리 안에서, 가깝고 카메라가 보는 쪽에 있는 것 하나. 벽 너머의 것은 뺀다.
# 고른 것은 다른 것이 뚜렷이 더 나을 때만 바꿔서, 나란히 있는 둘 사이에서 깜박이지 않는다.

const REACH := 1.7   # m
const SLACK := 0.2   # 고른 것은 이만큼 더 멀어져야 놓는다(m)
const TURN := 0.6    # 카메라의 등 뒤에 있는 것은 닿는 거리의 이 몫만큼 더 멀리 있는 것으로 친다
const KEEP := 0.15   # 다른 것이 이만큼 더 나아야 바꾼다(닿는 거리의 몫)
const EVERY := 0.1   # 고르는 간격(초). 길이 막혔는지 보는 셈이 무거워서 프레임마다 하지 않는다

# 농장의 물건 (자리는 data/farm.json). 할 수 있는 일은 #68에서 넣는다. half는 길쭉한 물건의 절반 길이
const FARM := {
	"well": {"name": "우물", "r": 0.9, "top": 2.15}, "woodpile": {"name": "장작더미", "r": 0.35, "half": 1.14, "top": 1.65},
	"trough": {"name": "여물통", "r": 0.3, "top": 0.9}, "chop": {"name": "모탕", "r": 0.3, "top": 1.1},
	"pell": {"name": "말뚝", "r": 0.2, "top": 2.05}, "pell_small": {"name": "작은 말뚝", "r": 0.17, "top": 1.55},
	"rack1": {"name": "덕장", "r": 0.34, "half": 1.72, "top": 2.6}, "rack2": {"name": "덕장", "r": 0.34, "half": 1.72, "top": 2.6},
	"rack3": {"name": "덕장", "r": 0.34, "half": 1.72, "top": 2.6}, "tubs": {"name": "통", "r": 0.5, "top": 1.2},
}

var main
var world: World
var list: Array = []
var pick = null      # 고른 대상
var hold := ""       # 손에 든 것
var changes := 0     # 고른 것이 바뀐 횟수 (시험이 읽는다)
var left := 0.0

func setup(m) -> void:
	main = m
	world = m.world
	for g in ["yard", "beach", "training"]:
		for it in world.farm.info.get(g, []):
			if not FARM.has(it.name): continue
			var f: Dictionary = FARM[it.name]
			var c := Vector2(it.x, it.z)
			var t := {"id": it.name, "name": f.name, "at": c, "r": f.r, "top": f.top, "acts": []}
			if f.has("half"):
				var ax := Vector2(cos(it.yaw), -sin(it.yaw)) * float(f.half)
				t["seg"] = [c - ax, c + ax]
			add(t)

func add(t: Dictionary) -> Dictionary:
	list.append(t)
	return t

# 대상에서 주인공에게 가장 가까운 점
func point(t: Dictionary, h: Vector2) -> Vector2:
	if t.has("follow"): return t.follow.pos
	if t.has("seg"): return Geometry2D.get_closest_point_to_segment(h, t.seg[0], t.seg[1])
	return t.at

func gap(t: Dictionary, h: Vector2) -> float:
	return maxf(h.distance_to(point(t, h)) - float(t.get("r", 0.0)), 0.0)

# 이름표를 놓을 자리
func label_at(t: Dictionary) -> Vector3:
	if t.has("look"): return t.look
	var q: Vector2 = t.follow.pos if t.has("follow") else t.at
	return Vector3(q.x, world.floor_y(q.x, q.y) + float(t.get("top", 1.9)), q.y)

func can(a: Dictionary) -> bool:
	var w: Dictionary = a.get("when", {})
	if w.has("night") and (world.day_k < People.NIGHT) != bool(w.night): return false
	if w.has("season") and not world.season in w.season: return false
	return not w.has("hold") or w.hold == hold

func acts(t: Dictionary) -> Array:
	return t.acts.filter(can)

# 작을수록 낫다. 0은 카메라가 보는 쪽으로 닿아 있는 것이고, 1은 닿는 거리의 끝이다
func score(t: Dictionary, h: Vector2, ahead: Vector2) -> float:
	var s := gap(t, h) / float(t.get("reach", REACH))
	var q := point(t, h)
	if t.has("look"): q = Vector2(t.look.x, t.look.z)
	var d := q - h
	if d.length() > 0.2: s += TURN * (1.0 - d.normalized().dot(ahead)) * 0.5
	return s

# a에서 b까지 곧게 걸어갈 수 있는가. 물건이면 그 앞(stop)까지만 본다
func open_way(a: Vector2, b: Vector2, stop := 0.0) -> bool:
	var n := int(a.distance_to(b) / 0.1) + 1
	for i in range(1, n + 1):
		var q := a.lerp(b, float(i) / n)
		if stop > 0.0 and q.distance_to(b) < stop: return true
		for o in world.obstacles + world.near_walk(q):
			if o.has("person") or o.has("animal"): continue
			var nr := world._nearest(o, q)
			if nr[2] or (nr[0] as Vector2).distance_to(q) < nr[1] + Hero.BODY_RADIUS * 0.55: return false # 모서리를 스치는 만큼은 걸으면서 비켜 간다
	return true

func _open(t: Dictionary, h: Vector2) -> bool:
	var solid := float(t.get("r", 0.0))
	return open_way(h, point(t, h), solid + Hero.BODY_RADIUS if solid > 0.0 else 0.0)

func step(dt: float, on: bool) -> void:
	if not on:
		choose(null)
		left = 0.0
		return
	left -= dt
	if left > 0.0: return
	left = EVERY
	var h := Vector2(main.hero.position.x, main.hero.position.z)
	var f: Vector3 = -main.camera.global_basis.z
	var ahead := Vector2(f.x, f.z).normalized()
	var ok := [] # [점수, 대상]
	for t in list:
		if gap(t, h) > float(t.get("reach", REACH)) + (SLACK if is_same(t, pick) else 0.0) or acts(t).is_empty(): continue
		ok.append([score(t, h, ahead) - (KEEP if is_same(t, pick) else 0.0), t])
	ok.sort_custom(func(x, y): return x[0] < y[0])
	for q in ok:
		if _open(q[1], h):
			choose(q[1])
			return
	choose(null)

func choose(t) -> void:
	if (t == null and pick == null) or (t != null and pick != null and is_same(t, pick)): return
	pick = t
	changes += 1

func run(i: int) -> void:
	if pick == null: return
	var a := acts(pick)
	if i < a.size() and pick.has("run"): pick.run.call(a[i].id)

# 고른 것의 이름
func title() -> String:
	return str(pick.get("name", "")) if pick != null else ""

# 버튼에 적을 글 (둘까지)
func labels() -> Array:
	var l := ["", ""]
	if pick != null:
		var a := acts(pick)
		for i in mini(a.size(), 2): l[i] = a[i].text
	return l
