class_name RaidShip
extends RefCounted
# 레이드 배 (#64, Claude가 정한 결정). 낚싯배의 물, 돛, 항적, 물보라를 고치지 않고 값만 바꿔 긴 배에 쓴다. 낚싯배로 돌아가면 값을 되돌린다.
# 원해의 메뉴에서 바꿔 탄다(boat_ride.gd의 swap). 약탈의 내용은 아직 없고, 배의 모습과 조작, 폰의 빠르기를 보는 자리다.
# 크기와 근거는 wiki/world/raid-ship.md에 있다.

const GLB := "res://assets/raid/raidship.glb"
const INFO := "res://data/raidship.json"

# 배마다 다른 값의 이름. 낚싯배의 값을 적어 두었다가 되돌린다
const SAIL := ["SHIFT", "MAST", "TOP", "OWN_MAST", "SPAN", "DROP", "YARD", "HIGH", "RAKE", "BELLY", "LAID", "THICK", "CLOTHS", "DYE", "RUDDER_MESH", "STAYS",
	"VMAX", "GAIN", "TURN", "HEEL", "EYE", "DIST", "BACK"]
const WAKE := ["bow", "stern", "beam", "power", "longest", "feather", "size", "crowd", "curl", "trail"]
const SPRAY := ["bang", "burst", "stem", "beam", "rail", "reach"]
const SEA := ["arms", "stiff", "buoy", "look"]
const RIDE := ["need", "hull", "crew", "boost"]
static var was := {} # 낚싯배의 값. 비어 있으면 낚싯배에 타고 있다

static func on() -> bool:
	return not was.is_empty()

static func _of(main) -> Array:
	return [[load("res://scripts/sailing.gd"), SAIL], [main.ride.wake, WAKE], [main.ride.spray, SPRAY], [main.sea, SEA], [main.ride, RIDE],
		[main.world.yard, ["waterline"]], [main, ["cam_far"]], [main.ride.spray.inst, ["custom_aabb"]]]

# 지금의 값. 시험에서도 읽는다
static func values(main) -> Array:
	var out := []
	for q in _of(main): out.append((q[1] as Array).map(func(n): return q[0].get(n)))
	return out

# 원해에 들어가기 전이나, 화면이 어두운 동안에 부른다. 돛대와 키는 배에 탈 때 새로 만들어진다
static func fit(main) -> void:
	if on(): return
	var d: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(INFO)).ship
	var yard = main.world.yard
	var ride = main.ride
	var boat: MeshInstance3D = yard.boats[0][0]
	ride.rig.scrap()
	was = {"values": values(main), "mesh": boat.mesh, "mats": range(boat.mesh.get_surface_count()).map(func(i): return boat.get_surface_override_material(i)),
		"kids": boat.get_children().filter(func(n): return n is Node3D and n.visible), "dist": main.cam.dist}
	for n in was.kids: n.visible = false # 낚싯배에 실린 것 (노, 낚은 물고기, 눕힌 돛대)
	var scene: Node3D = load(GLB).instantiate()
	var part := {}
	for m in scene.find_children("*", "MeshInstance3D", true, false): part[String(m.name)] = m.mesh
	boat.mesh = part.ship
	_dress(boat, yard.mats)
	var sh := MeshInstance3D.new()
	sh.mesh = part.shields
	_dress(sh, yard.mats)
	boat.add_child(sh)
	Spinner.toss(scene)
	# 물
	var wl := Vector2(d.water[0], d.water[1])
	yard.waterline = wl
	main.sea.arms = Vector2(wl.x * 0.72, wl.y * 0.75)
	main.sea.stiff = 3.0
	main.sea.buoy = Vector2(1.7, 0.30)
	var w: Wake = ride.wake
	w.bow = wl.x
	w.stern = wl.x * 0.96
	w.beam = wl.y
	w.power = 4.0
	w.longest = 13.0
	w.feather = 0.22
	w.size = 112.0
	w.crowd = 90
	w.curl = 1.0
	w.trail = 15.0
	var s: Spray = ride.spray
	s.stem = wl.x
	s.beam = wl.y
	s.rail = Vector2(float(d.size[1]) * 0.5 + 0.05, float(d.size[0]) * 0.5)
	s.burst = 2.2
	s.reach = 0.75
	s.bang = Vector2(1.6, 4.5) # 긴 배의 이물은 크게 오르내려서 더 빠르게 잠긴다
	s.inst.custom_aabb = AABB(Vector3(-30, -8, -30), Vector3(60, 26, 60))
	# 돛
	var v3 := func(a: Array) -> Vector3: return Vector3(a[0], a[1], a[2])
	Sailing.SHIFT = v3.call(d.shift)
	Sailing.MAST = Vector3(0.0, 0.1, d.mast[2])
	Sailing.TOP = d.mast[1]
	Sailing.OWN_MAST = false
	Sailing.SPAN = 9.6
	Sailing.DROP = 7.3
	Sailing.YARD = 5.0
	Sailing.HIGH = 9.35
	Sailing.RAKE = 0.17
	Sailing.BELLY = 1.75
	Sailing.LAID = Vector3(-0.42, 1.55, 0.35) # 두 줄로 앉은 사람들의 사이
	Sailing.THICK = 2.6
	Sailing.CLOTHS = 16
	Sailing.DYE = [Color(0.50, 0.44, 0.345), Color(0.335, 0.125, 0.085), 2] # 꼭두서니로 물들인 붉은 줄
	Sailing.RUDDER_MESH = part.rudder
	Sailing.STAYS = {"fore": Vector3(0.0, 1.95, 9.7), "side": [Vector3(2.45, 0.95, -0.9), Vector3(2.45, 0.95, 0.9)],
		"halyard": Vector3(-1.9, 0.9, -1.9), "sheet": Vector3(2.25, 1.15, -4.9), "tack": Vector3(2.1, 1.2, 5.4), "brace": Vector3(1.75, 1.45, -6.9)}
	Sailing.VMAX = 5.2
	Sailing.GAIN = 0.18
	Sailing.TURN = 0.055
	Sailing.HEEL = 4.0
	Sailing.EYE = Vector3(0.0, 3.4, -2.5)
	Sailing.DIST = 17.0
	Sailing.BACK = 8.5 # 바짝 붙으면 고물의 널만 보인다. 물러서야 배가 물마루에 걸터앉았다 내리꽂히는 것이 보인다 (사용자의 요청)
	main.cam_far = 24.0
	# 노 젓는 사람들
	ride.crew = Crew.new()
	boat.add_child(ride.crew)
	var om: ShaderMaterial = yard.mats.oar.duplicate()
	om.set_shader_parameter("oar_wet", Vector2(3.1, 3.6))
	om.set_shader_parameter("oar_px", 2.6)
	om.set_shader_parameter("soak", 1.0)
	om.set_shader_parameter("swept", 1.0)
	yard.mats["oars"] = om
	ride.crew.setup(main.world, d, part.ship_oar, om)
	ride.crew.sea = main.sea
	ride.crew.wake = w
	ride.crew.voice = main.sound.boat if main.sound != null else null
	# 막히는 곳: 배의 물선을 따라가는 점과 잠긴 깊이
	ride.need = 1.1
	ride.boost = 3.4
	ride.hull = []
	for q in [[0.0, 9.6], [0.9, 8.2], [1.7, 5.6], [2.3, 2.8], [2.5, 0.0]]:
		for sx in ([1.0] if q[0] == 0.0 else [1.0, -1.0]):
			for sz in ([1.0] if q[1] == 0.0 else [1.0, -1.0]): ride.hull.append(Vector2(q[0] * sx, q[1] * sz))
	main.sea.look = {"hull_line": 0.13, "hull_foam": 0.62, "hull_form": Vector4(2.0, 1.0, 1.15, 1.0), "hull_span": Vector2(-0.55, 0.60)} # 선체의 단면을 재서 맞춘 값
	if main.sea.mat != null: for k in main.sea.look: main.sea.mat.set_shader_parameter(k, main.sea.look[k])
	was.added = [sh, ride.crew]

# 낚싯배로 되돌린다
static func unfit(main) -> void:
	if not on(): return
	var ride = main.ride
	var boat: MeshInstance3D = main.world.yard.boats[0][0]
	ride.rig.scrap()
	for n in was.added:
		boat.remove_child(n)
		n.queue_free()
	if main.sea.mat != null: for k in main.sea.look: main.sea.mat.set_shader_parameter(k, null) # 셰이더의 처음 값
	var i := 0
	for q in _of(main):
		for j in q[1].size(): q[0].set(q[1][j], was.values[i][j])
		i += 1
	boat.mesh = was.mesh
	for k in was.mats.size(): boat.set_surface_override_material(k, was.mats[k])
	for n in was.kids: if is_instance_valid(n): n.visible = true
	main.world.yard.mats.erase("oars")
	main.cam.dist = was.dist
	was = {}

static func _dress(mi: MeshInstance3D, mats: Dictionary) -> void:
	for i in mi.mesh.get_surface_count():
		var n: String = mi.mesh.surface_get_material(i).resource_name
		if n == "wood" and mats.has("hull"): n = "hull"
		if mats.has(n): mi.set_surface_override_material(i, mats[n])
