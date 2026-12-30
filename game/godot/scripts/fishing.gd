class_name Fishing
extends RefCounted
# 손낚싯줄로 낚기 (#62, Claude가 정한 결정). 배를 세우고 뱃전 너머로 활석 추를 단 줄을 내린다. 근거는 wiki/world/fishing-and-raid.md에 있다.
# - 조작: "줄 내리기" → 기다린다 → 물면 "당기기". 끌어올리는 것은 저절로 된다. 놓쳐도 잃는 것이 없고, 줄은 물속에 그대로 있다.
# - 물었는지는 물과 손으로 안다: 줄이 톡톡 당겨지고, 줄이 물에 닿은 자리에서 고리가 퍼지고, 손이 끌려 내려간다.
# - 조이스틱을 밀면 줄을 걷고 다시 노를 잡는다.
# - 자리는 모두 배의 좌표(x 오른쪽, y 위, z 이물 쪽)로 정한다. 사람은 고물을 보고 앉아서 +x가 사람의 오른쪽이다.

const EYE := Vector3(0.42, 0.72, -0.50) # 낚는 동안 카메라가 보는 곳
const SIDE := 0.24          # 줄을 내리는 쪽으로 옮겨 앉는 거리 (m)
const RAIL := Vector3(0.866, 0.440, -0.36) # 줄이 스치는 뱃전
const DECK := Vector3(0.12, 0.075, -0.66)  # 걷어 올린 줄이 쌓이는 바닥
const HANG := 0.34          # 손에서 추까지 늘어뜨린 길이 (m)
const SINK := 3.6           # 추가 가라앉는 빠르기 (m/s)
const NIBBLE := 2.6         # 물고 있는 시간 (초). 이 안에 당겨야 낚는다
const PULL := 1.10          # 한 손이 한 번 당기는 데 걸리는 시간 (초)
const LOW := [Vector3(0.78, 0.54, -0.40), Vector3(0.62, 0.64, -0.45)]  # 당기는 손이 줄을 쥐는 자리: 오른손, 왼손
const HIGH := [Vector3(0.42, 0.79, -0.58), Vector3(0.27, 0.73, -0.64)] # 다 당긴 자리
const N := 32               # 줄의 점
const KEEP := 8             # 배에 보이는 물고기의 수
const SLOTS := [[0.05, -1.24, 0.10, 0], [0.45, -1.10, -0.16, 0], [0.25, -1.36, 0.42, 0], [0.47, -0.74, 0.10, 0], [-0.10, -1.40, -0.30, 1], [0.40, -1.22, 0.22, 1], [0.10, -1.32, 0.62, 1], [0.44, -0.92, -0.22, 1]] # 바닥에 놓는 자리: x, z, 돌린 각, 몇째 켜

var ride
var world: World
var phase := "" # "" | set | hold | sink | jig | haul | lift | land | reel | stow
var t := 0.0
var w := 0.0       # 노 젓는 자세(0)에서 낚는 자세(1)로 옮긴 몫
var life := 0.0    # 낚기 시작한 뒤로 흐른 시간
var depth := -HANG # 추의 깊이 (m). 음수면 물 위다
var bottom := 10.0
var wait := 8.0    # 물 때까지 남은 시간
var bite := 0.0    # 물고 있는 동안 남은 시간. 0이면 물지 않았다
var tug := 0.0     # 줄이 당겨진 정도 (0~1)
var cyc := 0.0     # 두 손을 번갈아 당기는 박자
var jerk := 0.0
var pan := 0.0     # 화면이 줄 쪽으로 도는 몫
var caught := []   # 배에 실은 것: {node, len, kind, slot}
var total := 0
var rng := RandomNumberGenerator.new()
var hand := [Vector3(0.93, 0.70, -0.38), Vector3(0.20, 0.55, -0.50)] # 두 손이 갈 자리 (배의 좌표): 오른손, 왼손
var both := 1.0    # 줄이 다른 손도 지나는 몫
var lead := 0      # 줄을 쥔 손: 0 오른손, 1 왼손
var enter := Vector3(0.93, 0.0, -0.38) # 줄이 물에 드는 자리 (배의 좌표)
var pull_at := Vector2.ZERO # 물고기가 줄을 끌고 간 거리
var live := {}     # 줄에 걸린 것
var line: MeshInstance3D
var line_mat: ShaderMaterial
var sinker: MeshInstance3D
var wet_mat: ShaderMaterial
var dry_mat: ShaderMaterial
var meshes := {}
var pts := PackedVector3Array()
var drops := []    # 물의 고리: [자리, 지난 시간, 세기]
var landed := 0 # 이번에 배에 실은 수
var splash: CPUParticles3D
var drip: CPUParticles3D
var _next := 0.0
var _beat := 0
var _stick := 0.0

func setup(r) -> void:
	ride = r
	world = r.world
	rng.randomize()
	if not ResourceLoader.exists("res://assets/farm/catch.glb"): return
	var scn: Node = (load("res://assets/farm/catch.glb") as PackedScene).instantiate()
	for mi in scn.find_children("*", "MeshInstance3D", true, false): meshes[String(mi.name)] = mi.mesh
	Spinner.toss(scn)
	for k in [["wet", "res://shaders/catch_wet.gdshader"], ["dry", "res://shaders/catch.gdshader"]]:
		var m: ShaderMaterial = world._shader_mat(k[1])
		m.set_shader_parameter("tex", load("res://assets/farm/catch.png"))
		if k[0] == "wet": wet_mat = m
		else: dry_mat = m
	wet_mat.render_priority = 2 # 물을 그린 뒤에 겹쳐 그린다: 깊은 물은 불투명해서 물속의 것이 가려진다
	sinker = _mesh(meshes.sinker, wet_mat)
	line_mat = world._shader_mat("res://shaders/line.gdshader")
	line_mat.render_priority = 3
	var vs := PackedVector3Array()
	var uv := PackedVector2Array()
	var ix := PackedInt32Array()
	for i in N:
		for e in [-1.0, 1.0]:
			vs.append(Vector3(i, e, 0))
			uv.append(Vector2(i, e))
		if i > 0: ix.append_array([i * 2 - 2, i * 2 - 1, i * 2, i * 2 - 1, i * 2 + 1, i * 2])
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = vs
	arr[Mesh.ARRAY_TEX_UV] = uv
	arr[Mesh.ARRAY_INDEX] = ix
	var am := ArrayMesh.new()
	am.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	line = _mesh(am, line_mat)
	line.custom_aabb = AABB(Vector3(-4000, -50, -4000), Vector3(8000, 100, 8000)) # 점의 자리는 셰이더가 정한다
	pts.resize(N)
	splash = ride.row._drops(34, 0.55, 0.12, 2.1)
	drip = ride.row._drops(16, 0.40, 0.03, 0.0)

func _mesh(m: Mesh, mat: Material) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	mi.mesh = m
	mi.material_override = mat
	mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	mi.top_level = true
	mi.visible = false
	ride.main.add_child(mi)
	return mi

# ---------------------------------------------------------------- 조작

func busy() -> bool:
	return phase != ""

# 줄을 내릴 수 있는가: 젓지 않고 있고, 배가 거의 멈췄고, 물이 깊다
func can() -> bool:
	return sinker != null and _stick < 0.05 and absf(ride.v) < 1.3 and -ride.ground(ride.at) > 2.5 and ride.main.sea.wx.wild < CHOP

const CHOP := 0.25 # 눈보라의 파도가 이만큼 커지면 줄을 걷는다. 배가 25도씩 솟고 꺼져서 줄을 손으로 다룰 수 없다 (Claude가 정한 결정)

func labels() -> Array:
	match phase:
		"hold": return ["줄 내리기", "노 잡기"]
		"sink", "jig": return ["당기기", "노 잡기"]
	return ["", ""]

func start() -> void:
	_to("set")
	life = 0.0
	depth = -HANG
	pan = 1.0
	both = 1.0
	lead = 0
	tug = 0.0

func press(i: int) -> void:
	if i == 1:
		if phase in ["hold", "sink", "jig"]: _away()
		return
	match phase:
		"hold": _to("sink")
		"sink", "jig":
			jerk = 1.0
			if bite > 0.0: _hook()

# 줄을 걷고 노를 잡는다
func _away() -> void:
	bite = 0.0
	_to("reel" if depth > 0.0 else "stow")

func _to(p: String) -> void:
	phase = p
	t = 0.0
	if p == "sink":
		bottom = clampf(-ride.ground(ride.at) - 0.5, 3.0, 16.0)
		wait = rng.randf_range(5.0, 13.0) * _eager()

# 고기가 모이는 곳에서는 입질이 두 배 빨리 온다 (#77, Claude가 정한 결정)
func _eager() -> float:
	return lerpf(1.0, 0.5, ride.main.sea.bank(ride.at))

func _hook() -> void:
	bite = 0.0
	var cod := rng.randf() < 0.65
	live = {"kind": "cod" if cod else "saithe", "len": rng.randf_range(0.46, 0.64) if cod else rng.randf_range(0.42, 0.58), "node": null, "spin": rng.randf() * TAU}
	var mi := _mesh(meshes[live.kind], wet_mat)
	live.node = mi
	cyc = 0.0
	_to("haul")

# 곧바로 그만둔다: 배에서 내리거나 시험이 자리를 옮길 때. 낚은 것은 덕장에 건다
func stop() -> void:
	if sinker == null: return
	phase = ""
	w = 0.0
	if not live.is_empty() and live.node != null: live.node.queue_free()
	live = {}
	line.visible = false
	sinker.visible = false
	drops.clear()
	ride.wake.water.set_shader_parameter("drops", 0)
	splash.emitting = false
	drip.emitting = false
	_unload()

# 낚아 온 것을 덕장의 빈 자리에 꼬리로 매단다. 한 자리에 두 마리씩 장대의 양쪽에 건다
func _unload() -> void:
	var yard = ride.yard
	for c in caught:
		var i := total
		total += 1
		var n: MeshInstance3D = c.node
		n.get_parent().remove_child(n)
		n.visible = true
		if i >= yard.rack_gaps.size() * 2:
			n.queue_free()
			continue
		var g: Array = yard.rack_gaps[i / 2]
		var sd := 1.0 if i % 2 == 0 else -1.0
		var y := Vector3(0.25 * (1.0 if i % 3 else -1.0), 0, sd).normalized() # 등이 바깥을 본다
		var z := Vector3(0, -1, 0.05 * sd).normalized() # 머리가 아래다
		var b := Basis(y.cross(z).normalized(), y, z).orthonormalized()
		n.transform = yard.rack_at * Transform3D(b.scaled_local(Vector3.ONE * float(c.len)), Vector3(g[0], g[1], 0.075 * sd) + z * (0.5 * float(c.len) - 0.04))
		n.set_instance_shader_parameter("swim", Vector3.ZERO)
		world._add("beach", n)
	caught.clear()
	landed = 0

# ---------------------------------------------------------------- 흐름

func step(dt: float, stick: Dictionary) -> void:
	_stick = float(stick.get("m", 0.0))
	_rings(dt)
	if phase == "": return
	t += dt
	life += dt
	ride.vel *= exp(-dt * 0.9) # 배를 세운다
	ride.turn *= exp(-dt * 0.9)
	jerk = maxf(jerk - dt / 0.55, 0.0)
	w = move_toward(w, 0.0 if phase == "stow" else 1.0, dt / 1.1)
	if _stick > 0.4 and phase in ["hold", "sink", "jig"] and t > 0.3: _away()
	if ride.main.sea.wx.wild > CHOP and phase in ["hold", "sink", "jig"]:
		_away()
		ride.main.show_toast("파도가 높아져 줄을 걷습니다.")
	var before := depth
	match phase:
		"set":
			if w >= 1.0: _to("sink") # 처음에는 바로 내린다
		"sink":
			depth = minf(depth + dt * minf(0.35 + t * 1.2, 0.9 if depth < 0.0 else SINK), bottom)
			if depth >= bottom: _to("jig")
		"jig": _jig(dt)
		"haul":
			var k := smoothstep(0.3, 1.2, t)
			cyc += dt / PULL * k
			# 손이 줄을 당기는 동안 올라오고, 손을 바꿀 때 물고기가 조금 되끌고 간다
			var g := sin(TAU * (cyc * 2.0 - 0.25)) * 0.5 + 0.5
			depth -= dt * k * lerpf(-0.15, 4.2 if depth > 3.0 else 1.5, g)
			tug = lerpf(tug, 0.45 + 0.35 * sin(life * 5.3) * sin(life * 2.1), 1.0 - exp(-dt * 6.0))
			if depth < 0.55 and life > _next:
				_next = life + rng.randf_range(0.20, 0.42)
				_burst(rng.randf_range(0.5, 1.0))
			if depth <= 0.10: _to("lift")
		"lift":
			tug = lerpf(tug, 0.35, 1.0 - exp(-dt * 5.0))
			if t < 0.60 and life > _next:
				_next = life + 0.16
				_burst(0.8)
			if t > 2.42: _land()
		"land":
			tug = lerpf(tug, 0.0, 1.0 - exp(-dt * 5.0))
			if t > 2.4: _to("hold")
		"reel":
			tug = lerpf(tug, 0.1, 1.0 - exp(-dt * 5.0))
			cyc += dt / 0.62
			depth -= dt * (4.5 if depth > 1.0 else 1.6)
			if depth <= -HANG * 0.8: _to("stow" if _stick > 0.1 or t > 0.0 else "hold")
		"stow":
			tug = 0.0
			if w <= 0.0:
				phase = ""
				line.visible = false
				sinker.visible = false
				return
	if before < 0.0 and depth >= 0.0: _hit(0.55)
	if before > 0.0 and depth <= 0.0 and phase == "reel": _hit(0.35)
	# 물고기가 줄을 끌고 다닌다
	var far := 0.0
	if phase == "haul": far = smoothstep(0.0, 2.0, depth) * smoothstep(0.0, 1.0, t)
	# 물낯에 가까워지면 뱃전에서 10 cm 떨어진 곳으로 온다. 몸이 뱃전에 닿지 않게 들어 올리기 위해서다
	pull_at = pull_at.lerp(Vector2(0.18 + 0.22 * sin(life * 1.13), 0.34 * sin(life * 0.83 + 1.0) + 0.14 * sin(life * 2.3)) * far + Vector2(0.11 if phase in ["haul", "lift"] else 0.0, 0.0), 1.0 - exp(-dt * 2.5))
	if phase in ["sink", "haul", "reel"] and depth > 0.0 and life > _beat * 0.45:
		_beat = int(life / 0.45) + 1
		_ring(Vector2(enter.x, enter.z), 0.22 if phase != "haul" else 0.40)
	_camera(dt)

# 줄을 천천히 들었다 놓으며 기다린다
func _jig(dt: float) -> void:
	tug = move_toward(tug, 0.0, dt * 2.6)
	wait -= dt
	if bite > 0.0:
		bite -= dt
		if life > _next: # 톡, 톡톡
			_next = life + ([0.55, 0.24, 0.62, 0.28][_beat % 4])
			_beat += 1
			tug = 1.0
			_hit(0.75)
		if bite <= 0.0:
			bite = 0.0
			wait = rng.randf_range(5.0, 12.0) * _eager()
	elif wait <= 0.0:
		bite = NIBBLE
		_next = life
		_beat = 0
	elif wait < 3.0 and wait + dt >= 3.0 and rng.randf() < 0.6: # 물기 조금 앞에 한 번 건드린다
		tug = 0.4
		_hit(0.35)
	elif fposmod(life + dt, 3.2) < fposmod(life, 3.2): _ring(Vector2(enter.x, enter.z), 0.20)

func _land() -> void:
	var n: MeshInstance3D = live.node
	n.material_override = dry_mat
	n.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON
	n.top_level = false
	n.get_parent().remove_child(n)
	ride.yard.boats[0][0].add_child(n)
	if caught.size() >= KEEP: caught[caught.size() - KEEP].node.visible = false # 밑에 깔린 것은 그리지 않는다. 덕장에는 걸린다
	caught.append(live)
	live.slot = _slot(landed % KEEP, live.len) # 가장 오래된 것이 비운 자리다
	landed += 1
	var s = ride.main.sound
	if s != null and s.boat != null: s.boat.thump(live.slot.origin + ride.yard.boats[0][0].transform.origin)
	live.born = life
	n.transform = live.slot
	live = {}
	_to("land")

# i번째 물고기가 바닥에 누운 자리 (배의 좌표). 머리가 고물 쪽이고 옆으로 눕는다
func _slot(i: int, L: float) -> Transform3D:
	var q: Array = SLOTS[i % SLOTS.size()]
	var z := Vector3(sin(q[2]), 0, -cos(q[2]))
	var x := Vector3(0, 1.0 if i % 2 == 0 else -1.0, 0)
	return Transform3D(Basis(x, z.cross(x), z).scaled_local(Vector3.ONE * L), Vector3(q[0], ride.row.floor_y + (0.055 + 0.085 * float(q[3])) * L / 0.6, q[1]))

# ---------------------------------------------------------------- 물

func _ring(at: Vector2, k: float) -> void:
	var tf: Transform3D = ride.yard.boats[0][0].transform
	var p := tf * Vector3(at.x, 0, at.y)
	drops.push_front([Vector2(p.x, p.z), 0.0, k])
	if drops.size() > 8: drops.pop_back()

func _hit(k: float) -> void:
	_ring(Vector2(enter.x, enter.z), k)
	var tf: Transform3D = ride.yard.boats[0][0].transform
	_sound(tf * enter, k)

# 물고기가 물낯을 친다
func _burst(k: float) -> void:
	var at := Vector2(enter.x + rng.randf_range(-0.04, 0.16), enter.z + rng.randf_range(-0.14, 0.14))
	_ring(at, k)
	var tf: Transform3D = ride.yard.boats[0][0].transform
	var p := tf * Vector3(at.x, enter.y, at.y)
	p.y = ride.water(Vector2(p.x, p.z)) + 0.02
	splash.global_transform = Transform3D(Basis(), p)
	splash.restart()
	ride.wake.puddle(Vector2(p.x, p.z), 0.22 * k, 0.40)
	_sound(p, k * 1.2)

func _sound(p: Vector3, k: float) -> void:
	var s = ride.main.sound
	if s == null or s.boat == null: return
	s.boat.plop(p, k)

func _rings(dt: float) -> void:
	if drops.is_empty(): return
	var a := []
	for d in drops:
		d[1] += dt
		if d[1] < 3.6: a.append(d)
	drops = a
	var u := []
	for i in 8: u.append(Vector4(a[i][0].x, a[i][0].y, a[i][1], a[i][2]) if i < a.size() else Vector4.ZERO)
	ride.wake.water.set_shader_parameter("drop", u)
	ride.wake.water.set_shader_parameter("drops", a.size())

# ---------------------------------------------------------------- 자세

func shift() -> float:
	return SIDE * smoothstep(0.1, 1.0, w)

# 옮겨 앉은 쪽으로 배가 기울고, 물고기가 당기면 조금 더 기운다
func heel() -> float:
	return -(deg_to_rad(2.0) * smoothstep(0.1, 1.0, w) + deg_to_rad(1.1) * tug * w)

func _grab(i: int, p: float) -> Vector3: # 한 손의 당기기: 0~0.56은 줄을 쥐고 당기고, 나머지는 돌아가 다시 쥔다
	var a: Vector3 = LOW[i]
	var b: Vector3 = HIGH[i]
	if p < 0.56: return a.lerp(b, smoothstep(0.0, 1.0, p / 0.56))
	var q := (p - 0.56) / 0.44
	return b.lerp(a, smoothstep(0.0, 1.0, q)) + Vector3(-0.05, 0.05, -0.11) * sin(PI * q)

func pose(_tf: Transform3D, dt: float) -> Dictionary:
	if w <= 0.0: return {}
	var lift := 0.5 + 0.5 * sin(TAU * life / 3.2)
	var r := Vector3(0.93, 0.68 + 0.13 * lift, -0.38)
	var l := Vector3(0.22, 0.56, -0.52)
	var rate := 7.0
	var lean := deg_to_rad(13.0)
	var twist := deg_to_rad(-30.0)
	var tilt := deg_to_rad(6.0)
	var look := Vector2(deg_to_rad(-26.0), deg_to_rad(17.0))
	var gaze := smoothstep(-0.2, 0.5, sin(life * 0.21)) # 기다리는 동안에는 이따금 먼 곳을 본다
	lead = 0
	both = lerpf(both, 1.0, 1.0 - exp(-dt * 6.0))
	match phase:
		"set", "hold", "stow":
			r = Vector3(0.93, 0.68, -0.38)
		"sink":
			l = Vector3(0.34 + 0.16 * sin(life * 4.2), 0.60, -0.46) # 줄을 풀어 준다
			r.y = 0.62
		"jig":
			look = look.lerp(Vector2(deg_to_rad(-8.0), deg_to_rad(2.0)), gaze * (1.0 if bite <= 0.0 else 0.0))
			r.y -= 0.17 * tug
			lean += deg_to_rad(5.0) * tug
			rate = 16.0
		"haul", "reel":
			var k := smoothstep(0.35, 0.9, t) if phase == "haul" else smoothstep(0.0, 0.3, t)
			var pr := fposmod(cyc, 1.0)
			var pl := fposmod(cyc + 0.5, 1.0)
			r = r.lerp(_grab(0, pr), k)
			l = l.lerp(_grab(1, pl), k)
			lead = 0 if k < 0.5 or pr < 0.5 else 1
			both = lerpf(both, 1.0 if k < 0.5 else 0.0, 1.0 - exp(-dt * 14.0))
			rate = 18.0
			var s := sin(TAU * cyc * 2.0)
			lean = deg_to_rad(13.0 + 6.0 * s * k + 5.0 * tug)
			twist = deg_to_rad(-34.0 + 9.0 * k * (1.0 if lead == 0 else -1.0) * absf(s))
			look.y = deg_to_rad(24.0)
		"lift":
			var a := Vector3(0.965, 1.17, -0.39)
			var b := Vector3(0.30, 1.17, -0.62)
			var c := Vector3(0.10, 0.50, -0.92)
			r = Vector3(0.96, 0.58, -0.38).lerp(a, smoothstep(0.0, 0.95, t)).lerp(b, smoothstep(0.92, 1.60, t)).lerp(c, smoothstep(1.55, 2.35, t))
			l = Vector3(0.24, 0.60, -0.50)
			rate = 22.0
			var in_k := smoothstep(0.9, 1.7, t)
			var down := smoothstep(1.55, 2.35, t)
			lean = deg_to_rad(lerpf(4.0, 24.0, down))
			twist = deg_to_rad(lerpf(-30.0, -4.0, in_k))
			tilt *= 1.0 - in_k
			look = Vector2(deg_to_rad(-24.0) * (1.0 - in_k), deg_to_rad(lerpf(8.0, 30.0, in_k)))
		"land":
			var back := smoothstep(0.5, 1.5, t)
			r = Vector3(0.10, 0.50, -0.92).lerp(Vector3(0.93, 0.68, -0.38) , back) + Vector3(-0.05, 0.22, 0.05) * sin(PI * back)
			rate = 14.0
			lean = deg_to_rad(lerpf(24.0, 13.0, back))
			twist = deg_to_rad(lerpf(-4.0, -30.0, back))
			tilt *= back
			look = Vector2(deg_to_rad(4.0), deg_to_rad(32.0)).lerp(look, smoothstep(1.6, 2.4, t))
	r.y += 0.24 * sin(PI * jerk) * (1.0 if phase in ["jig", "sink", "haul"] else 0.0)
	var k2 := 1.0 - exp(-dt * rate) if life > dt * 2.0 else 1.0
	hand[0] = (hand[0] as Vector3).lerp(r, k2)
	hand[1] = (hand[1] as Vector3).lerp(l, k2)
	_body.lean = lerpf(_body.lean, lean, 1.0 - exp(-dt * 6.0))
	_body.twist = lerpf(_body.twist, twist, 1.0 - exp(-dt * 6.0))
	_body.tilt = lerpf(_body.tilt, tilt, 1.0 - exp(-dt * 6.0))
	_body.look = (_body.look as Vector2).lerp(look, 1.0 - exp(-dt * 2.6))
	# 쥔 것의 방향: 줄은 새끼손가락 쪽으로 들어와 엄지 쪽으로 나간다
	var from := enter if hand[0].x > RAIL.x else RAIL
	var ax: Vector3 = ((hand[0] as Vector3) - from).normalized()
	var al := Vector3(0.35, 0.85, -0.2).normalized()
	if phase in ["haul", "reel"]: al = al.lerp(((hand[1] as Vector3) - RAIL).normalized(), smoothstep(0.35, 0.9, t)).normalized()
	if phase in ["lift", "land"]: ax = ax.lerp(Vector3.UP, 0.9 if phase == "lift" else 0.9 * (1.0 - smoothstep(0.5, 1.5, t))).normalized()
	# 물결에 배가 기울어도 사람은 곧게 앉아 균형을 잡는다. 뱃전에 줄을 걸치지 않는 동안에는 손의 자리도 배가 아니라 몸을 따른다 (#63)
	_up = lerpf(_up, 1.0 if phase in ["lift", "land"] else 0.0, 1.0 - exp(-dt * 6.0))
	var tf := _tf
	if _up > 0.01:
		var even := Basis(Vector3.UP, atan2(_tf.basis.z.x, _tf.basis.z.z))
		tf.basis = _tf.basis.slerp(even, _up)
		tf.origin = _tf * ride.row.seat - tf.basis * ride.row.seat
	# 왼손은 뱃전에 닿지 않으므로 늘 몸을 더 따른다. 배가 크게 기울 때 팔이 모자라지 않는다
	var body := tf
	if _up < 0.6:
		body.basis = _tf.basis.slerp(Basis(Vector3.UP, atan2(_tf.basis.z.x, _tf.basis.z.z)), 0.6)
		body.origin = _tf * ride.row.seat - body.basis * ride.row.seat
	return {"w": smoothstep(0.0, 1.0, w), "hold": [[tf * (hand[0] as Vector3), tf.basis * ax], [body * (hand[1] as Vector3), body.basis * al]],
		"lean": _body.lean, "twist": _body.twist, "tilt": _body.tilt, "look": _body.look, "feet": SIDE * 0.75}

var _up := 0.0
var _body := {"lean": 0.2, "twist": -0.5, "tilt": 0.1, "look": Vector2(-0.4, 0.3)}

# ---------------------------------------------------------------- 줄과 물고기를 놓는다 (자세를 맞춘 뒤에 부른다)

func draw(dt: float, tf: Transform3D) -> void:
	for c in caught: _flap(c)
	if phase == "" or sinker == null: return
	var inv := tf.affine_inverse()
	var g := [inv * (ride.row.grip[0] as Vector3), inv * (ride.row.grip[1] as Vector3)] # 손이 실제로 쥔 자리
	var h: Vector3 = g[lead]
	var o: Vector3 = g[1 - lead]
	var out_x := maxf(h.x, RAIL.x + 0.015)
	var want := Vector3(out_x + pull_at.x, 0.0, (h.z if h.x > RAIL.x else RAIL.z) + pull_at.y)
	enter = enter.lerp(want, 1.0 - exp(-dt * 7.0)) if life > dt * 2.0 else want
	_float(tf, inv)
	var a := []
	if depth < 0.0: # 추가 물 위에 매달려 있다
		var s := Vector3(out_x if h.x > RAIL.x else enter.x, minf(enter.y - depth, h.y - 0.05), h.z if h.x > RAIL.x else enter.z)
		a = [s, s.lerp(h, 0.33), s.lerp(h, 0.66)]
	else:
		var k := clampf((h.y - RAIL.y) / maxf(h.y, 0.05), 0.0, 1.0)
		var r := h.lerp(enter, k)
		r = Vector3(maxf(r.x, RAIL.x), RAIL.y if h.y > RAIL.y else h.y, clampf(r.z, -0.46, -0.24))
		a = [enter + Vector3(pull_at.x * 0.5, -minf(depth, 1.6), pull_at.y * 0.5), enter, r]
	var fish: bool = not live.is_empty() and live.node != null
	if fish and phase == "lift":
		var hd := (enter - Vector3(0, 0.10, 0)).lerp(h - Vector3(0, 0.05, 0), smoothstep(0.0, 0.75, t))
		a = [hd, hd.lerp(h, 0.33), hd.lerp(h, 0.66)]
	var end := DECK + Vector3(0.05 * sin(life * 0.7), 0, 0)
	var sag := h.lerp(end, 0.45) - Vector3(0, 0.10, 0)
	var p4 := sag.lerp(o, both) # 다른 손을 지나거나, 손에서 바로 늘어진다
	var seg := [[a[0], a[1], 0.0, 6], [a[1], a[2], 0.0, 4], [a[2], h, 0.0, 3], [h, p4, lerpf(0.02, 0.11, both), 9], [p4, end, 0.04, 9]]
	var n := 0
	for q in seg:
		for i in int(q[3]):
			var u := float(i) / float(q[3])
			var p: Vector3 = (q[0] as Vector3).lerp(q[1], u)
			p.y -= float(q[2]) * 4.0 * u * (1.0 - u)
			pts[n] = tf * p
			n += 1
	pts[n] = tf * end
	var show := smoothstep(0.15, 0.6, w)
	line.visible = show > 0.01
	line_mat.set_shader_parameter("pts", pts)
	line_mat.set_shader_parameter("fade", show)
	sinker.visible = not fish and depth < 1.6 and show > 0.3 and phase != "land"
	if sinker.visible: sinker.global_transform = Transform3D(Basis(), tf * (a[0] as Vector3) - Vector3(0, 0.05, 0))
	if fish: _fish(tf, h)
	else: drip.emitting = false

# 줄이 물에 드는 자리의 물의 높이와 기울기 (#77). 배는 물결보다 조금 늦게 움직이므로 물낯이 배의 물선과 늘 같지는 않다
func _float(tf: Transform3D, inv: Transform3D) -> void:
	var p := tf * Vector3(enter.x, 0.0, enter.z)
	var at := Vector2(p.x, p.z)
	p.y = ride.water(at)
	enter.y = (inv * p).y
	var sl := Vector2(ride.water(at + Vector2(0.3, 0.0)) - ride.water(at - Vector2(0.3, 0.0)), ride.water(at + Vector2(0.0, 0.3)) - ride.water(at - Vector2(0.0, 0.3))) / 0.6
	for m in [wet_mat, line_mat]:
		m.set_shader_parameter("water_at", p)
		m.set_shader_parameter("water_sl", sl)

# 줄에 걸린 물고기: 물속에서는 맴돌며 올라오고, 물 위에서는 손에 매달려 배 안으로 들어온다
func _fish(tf: Transform3D, h: Vector3) -> void:
	var n: MeshInstance3D = live.node
	var L: float = live.len
	var up := Vector3.UP
	n.visible = phase == "lift" or depth < 3.0
	var amp := 0.10
	var ph := life * 15.0
	var hang := Basis()
	if phase == "haul":
		var near := smoothstep(1.0, 0.25, depth)
		var a := lerp_angle(float(live.spin) + life * 1.9, -PI / 2.0, near) # 다 올라오면 머리를 뱃전 쪽으로 돌린다. 꼬리가 배 밑으로 들지 않는다
		var z := Vector3(sin(a), lerpf(0.35, 1.7, near), cos(a)).normalized() # 물낯에 가까우면 머리를 든다
		var x := up.cross(z).normalized()
		hang = tf.basis.orthonormalized() * Basis(x, z.cross(x), z)
		var head := tf * enter + Vector3(0, -depth, 0)
		n.global_transform = Transform3D(hang.scaled_local(Vector3.ONE * L), head - z * 0.5 * L)
		live.from = (tf.basis.orthonormalized().inverse() * hang).orthonormalized()
		amp = 0.12
	else:
		# 매달린 몸: 꼬리를 털면서 조금 흔들린다
		var sw := 0.16 * sin(t * 6.0) * exp(-t * 0.8)
		var z := Vector3(0.10 + sw, 1.0, 0.06 * sin(t * 4.0)).normalized()
		var y := (Vector3(0.75, 0.0, -0.65) - z * Vector3(0.75, 0.0, -0.65).dot(z)).normalized() # 등이 바깥 고물 쪽: 카메라에 옆모습이 보인다
		hang = Basis(y.cross(z), y, z)
		var head := h - Vector3(0, 0.05, 0)
		var out := smoothstep(0.0, 0.80, t)
		if out < 1.0:
			hang = Basis((live.from as Basis).get_rotation_quaternion().slerp(hang.get_rotation_quaternion(), out))
			z = hang.z
			head = (enter - Vector3(0, 0.10, 0)).lerp(head, smoothstep(0.0, 0.75, t))
		var b := hang
		var c := head - z * 0.5 * L
		if t < 0.95: # 배가 물결에 기울면 꼬리가 뱃전에 걸린다. 꼬리가 뱃전보다 낮은 동안에는 그만큼 바깥으로 비킨다
			var q := head - z * L
			c.x += smoothstep(0.52, 0.42, q.y) * clampf(0.92 - q.x, 0.0, 0.25) * smoothstep(0.95, 0.80, t)
		var k := smoothstep(1.62, 2.38, t)
		if k > 0.0:
			var to := _slot(landed % KEEP, L)
			b = Basis(hang.get_rotation_quaternion().slerp(to.basis.orthonormalized().get_rotation_quaternion(), k))
			c = (head - b.z * 0.5 * L).lerp(to.origin, k * k)
			c.y = maxf(c.y, ride.row.floor_y + 0.055 + 0.5 * L * absf(b.z.y)) # 꼬리가 바닥을 뚫지 않는다
		n.transform = tf * Transform3D(b.scaled_local(Vector3.ONE * L), c)
		amp = 0.13 * (0.35 + 0.65 * absf(sin(t * 2.7)))
		ph = life * 21.0
		drip.global_transform = Transform3D(Basis(), n.global_transform * Vector3(0, 0, -0.42))
	drip.emitting = phase == "lift" and t > 0.35
	n.set_instance_shader_parameter("swim", Vector3(amp, ph, 0.0))

# 배에 실린 물고기: 처음에는 세게 퍼덕이고, 이따금 꼬리를 친 뒤 잠잠해진다
func _flap(c: Dictionary) -> void:
	var a: float = life - float(c.born)
	if a < 0.0 or a > 7.0 or phase == "":
		if c.get("still", false): return
		c.still = true
		c.node.set_instance_shader_parameter("swim", Vector3.ZERO)
		c.node.transform = c.slot
		return
	var k := exp(-a / 1.1) + 0.55 * exp(-pow((a - 3.1) / 0.22, 2.0)) + 0.35 * exp(-pow((a - 5.2) / 0.18, 2.0))
	c.node.set_instance_shader_parameter("swim", Vector3(0.16 * k, a * 24.0, 1.0))
	var s: Transform3D = c.slot
	s.origin.y += 0.035 * k * absf(sin(a * 12.0))
	c.node.transform = s

# 화면을 한 번 천천히 줄 쪽으로 돌린다. 손가락으로 돌리면 그만둔다
func _camera(dt: float) -> void:
	var cam = ride.main.cam
	if ride.main.cam_look > 0.001: pan = 0.0
	if pan <= 0.0: return
	pan = maxf(pan - dt / 3.4, 0.0)
	var k := 1.0 - exp(-dt * 1.5 * smoothstep(0.0, 0.25, 1.0 - pan) * smoothstep(0.0, 0.2, pan))
	cam.yaw += wrapf(ride.yaw + 2.50 - cam.yaw, -PI, PI) * k
	cam.pitch = lerpf(cam.pitch, 0.25, k)
	cam.dist = lerpf(cam.dist, minf(cam.dist, 4.3), k)
