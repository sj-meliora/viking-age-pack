class_name RaidShip
extends RefCounted
# 레이드 배 (#64의 싼 확인, Claude가 정한 결정). 낚싯배의 물, 돛, 항적, 물보라를 고치지 않고 값만 바꿔 긴 배에 쓴다.
# 지금은 시험(--test=seafilm --ship=1)에서만 부른다. 놀이에는 아직 넣지 않았다. 크기와 근거는 wiki/world/raid-ship.md에 있다.

const GLB := "res://assets/raid/raidship.glb"
const INFO := "res://assets/raid/raidship.json"

# 원해에 들어가기 전에 부른다. 돛대와 키는 원해에 들어갈 때 만들어지기 때문이다
static func fit(main) -> void:
	var d: Dictionary = JSON.parse_string(FileAccess.get_file_as_string(INFO)).ship
	var yard = main.world.yard
	var ride = main.ride
	var boat: MeshInstance3D = yard.boats[0][0]
	var scene: Node3D = load(GLB).instantiate()
	var part := {}
	for m in scene.find_children("*", "MeshInstance3D", true, false): part[String(m.name)] = m.mesh
	boat.mesh = part.ship
	_dress(boat, yard.mats)
	var sh := MeshInstance3D.new()
	sh.mesh = part.shields
	_dress(sh, yard.mats)
	boat.add_child(sh)
	for o in ride.row.oars: o.visible = false # 낚싯배의 노
	scene.free()
	# 물
	var wl := Vector2(d.water[0], d.water[1])
	yard.waterline = wl
	main.sea.arms = Vector2(wl.x * 0.72, wl.y * 0.75)
	main.sea.stiff = 2.6
	var w: Wake = ride.wake
	w.bow = wl.x
	w.stern = wl.x * 0.96
	w.beam = wl.y
	w.power = 4.0
	w.longest = 13.0
	w.feather = 0.22
	w.size = 112.0
	var s: Spray = ride.spray
	s.stem = wl.x
	s.beam = wl.y
	s.rail = Vector2(float(d.size[1]) * 0.5 + 0.05, float(d.size[0]) * 0.5)
	s.inst.custom_aabb = AABB(Vector3(-24, -5, -24), Vector3(48, 14, 48))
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
	Sailing.LAID = Vector3(-0.95, 1.5, 0.35)
	Sailing.THICK = 2.6
	Sailing.CLOTHS = 16
	Sailing.DYE = [Color(0.50, 0.44, 0.345), Color(0.335, 0.125, 0.085), 2] # 꼭두서니로 물들인 붉은 줄
	Sailing.RUDDER_MESH = part.rudder
	Sailing.STAYS = {"fore": Vector3(0.0, 1.95, 9.7), "side": [Vector3(2.45, 0.95, -0.9), Vector3(2.45, 0.95, 0.9)],
		"halyard": Vector3(-1.9, 0.9, -1.9), "sheet": Vector3(2.25, 1.15, -4.9), "tack": Vector3(2.1, 1.2, 5.4), "brace": Vector3(1.75, 1.45, -6.9)}
	Sailing.VMAX = 6.2
	Sailing.GAIN = 0.10
	Sailing.TURN = 0.035
	Sailing.HEEL = 4.0
	Sailing.EYE = Vector3(0.0, 3.4, -2.5)
	Sailing.DIST = 17.0
	main.cam_far = 24.0
	main.sea.look = {"hull_line": 0.13, "hull_foam": 0.62}

static func _dress(mi: MeshInstance3D, mats: Dictionary) -> void:
	for i in mi.mesh.get_surface_count():
		var n: String = mi.mesh.surface_get_material(i).resource_name
		if n == "wood" and mats.has("hull"): n = "hull"
		if mats.has(n): mi.set_surface_override_material(i, mats[n])
