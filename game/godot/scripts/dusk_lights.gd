class_name DuskLights
extends Node3D
# 저녁과 밤의 불빛 (#39, Claude가 정한 결정): 어두워지면 롱하우스의 문과 창, 연기 구멍에서 화덕의 빛이 새어 나오고, 마당과 물가에
# 세워 둔 횃불이 켜진다. 낮에는 볕이 훨씬 밝아 보이지 않으므로 끄고, 빛을 셈하지도 않는다.
# 그림자를 그리는 빛은 쓰지 않는다. 문에서 나오는 빛은 문의 모양을 그린 그림(projector)으로 비춰, 벽에 가린 것처럼 보이게 한다.

const FIRE := Color(1.0, 0.71, 0.36) # 더 붉게(0.52, 0.20) 하면 잿빛 판자와 푸른 밤빛에 섞여 분홍으로 보인다
const DOOR_ENERGY := 7.0
const TORCH_ENERGY := 3.0
# 횃불을 세운 자리 (세계의 x, z): 문 앞 길가, 해변으로 나가는 문의 바깥, 선착장의 발치
const TORCHES := [[-2.55, -8.7], [4.55, 18.1], [8.55, 26.7]]
const TORCH_H := 1.72

var world: World
var door: SpotLight3D
var louver: OmniLight3D
var torches := [] # [빛, 불꽃의 재질, 난수의 자리]
var windows: Array[MeshInstance3D] = []
var window_mat: ShaderMaterial
var flames: Array[MeshInstance3D] = []
var lit := 0.0 # 0: 꺼짐, 1: 다 켜짐

func build(w: World) -> void:
	world = w
	_door()
	_windows()
	_torches()
	apply(0.0)

# 문틀의 모양: 화덕 쪽에서 문을 바라본 각도의 탄젠트로 적는다. 화덕이 넓어서 가장자리가 번진다
func _door_mask(half: float, lo: float, hi: float, lim: float) -> ImageTexture:
	var n := 128
	var img := Image.create(n, n, true, Image.FORMAT_RGB8)
	for j in n:
		for i in n:
			var x := (float(i) + 0.5) / n * 2.0 - 1.0
			var y := 1.0 - (float(j) + 0.5) / n * 2.0
			var e := minf(half - absf(x * lim), minf(y * lim - lo, hi - y * lim))
			var v := smoothstep(-0.045, 0.045, e)
			img.set_pixel(i, j, Color(v, v, v))
	img.generate_mipmaps()
	return ImageTexture.create_from_image(img)

func _door() -> void:
	var g: Array = world.house_info.door_gap # x0, x1, 높이
	var wall: float = world.house_info.rect[1] * 0.5
	var from := Vector3((float(g[0]) + float(g[1])) * 0.5, 1.15, 0.6)
	var dist := wall - from.z
	door = SpotLight3D.new()
	door.transform = world.house_tf * Transform3D(Basis(Vector3.UP, PI), from) # 빛은 -z로 나가므로 문 쪽(+z)으로 돌린다
	door.spot_angle = 40.0
	door.spot_angle_attenuation = 5.0 # 작은 값은 가운데까지 어둡게 한다
	door.spot_range = 15.0
	door.spot_attenuation = 0.9
	door.light_color = FIRE
	door.light_specular = 0.15
	door.shadow_enabled = false
	door.light_cull_mask = 1 # 바깥만. 집 안은 화덕의 빛이 따로 있다
	door.light_projector = _door_mask((float(g[1]) - float(g[0])) * 0.5 / dist, (0.02 - from.y) / dist, (float(g[2]) - from.y) / dist, tan(deg_to_rad(40.0)))
	add_child(door)
	# 연기 구멍: 구멍의 덮개 안쪽과 용마루의 가장자리가 붉게 비친다. 연기는 셰이더(smoke.gdshader)가 비춘다
	var lv: Array = world.house_info.louver
	louver = OmniLight3D.new()
	louver.position = world.house_tf * Vector3(lv[0], float(world.house_info.ridge) + 0.42, lv[1])
	louver.light_color = FIRE
	louver.omni_range = 2.4
	louver.light_specular = 0.0
	louver.light_cull_mask = 1
	add_child(louver)

# 창: 어두운 구멍 안쪽에 불빛이 고인다. 집 안에서는 끈다(밖을 가린다)
const WINDOWS := [[-6.6, 1.0], [0.2, 1.0], [4.6, 1.0], [-3.0, -1.0], [1.8, -1.0], [5.6, -1.0]]
func _windows() -> void:
	window_mat = ShaderMaterial.new()
	window_mat.shader = load("res://shaders/window_glow.gdshader")
	var q := QuadMesh.new()
	q.size = Vector2(0.36, 0.32)
	for e in WINDOWS:
		var mi := MeshInstance3D.new()
		mi.mesh = q
		mi.material_override = window_mat
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.transform = world.house_tf * Transform3D(Basis(Vector3.UP, 0.0 if e[1] > 0.0 else PI), Vector3(e[0], 1.57, e[1] * (float(world.house_info.rect[1]) * 0.5 - 0.13)))
		add_child(mi)
		windows.append(mi)

func _torches() -> void:
	var wood := StandardMaterial3D.new()
	wood.albedo_color = Color(0.30, 0.25, 0.19)
	wood.roughness = 0.9
	wood.metallic_specular = 0.2
	var tar := StandardMaterial3D.new() # 송진을 먹인 삼베를 감은 머리
	tar.albedo_color = Color(0.075, 0.062, 0.052)
	tar.roughness = 0.75
	var post := CylinderMesh.new()
	post.top_radius = 0.028
	post.bottom_radius = 0.042
	post.height = TORCH_H + 0.35
	post.radial_segments = 7
	post.rings = 1
	var head := CylinderMesh.new()
	head.top_radius = 0.062
	head.bottom_radius = 0.045
	head.height = 0.26
	head.radial_segments = 8
	head.rings = 1
	var q := QuadMesh.new()
	q.size = Vector2(0.30, 0.46)
	for i in TORCHES.size():
		var x: float = TORCHES[i][0]
		var z: float = TORCHES[i][1]
		var base := Vector3(x, world.height(x, z), z)
		var lean := Basis(Vector3.RIGHT, 0.035 * sin(i * 2.1 + 0.7)) * Basis(Vector3.BACK, 0.045 * cos(i * 1.7))
		var tf := Transform3D(lean, base)
		for part in [[post, wood, (TORCH_H - 0.35) * 0.5], [head, tar, TORCH_H + 0.06]]:
			var mi := MeshInstance3D.new()
			mi.mesh = part[0]
			mi.material_override = part[1]
			mi.transform = tf * Transform3D(Basis(), Vector3(0, part[2], 0))
			mi.layers = 1 | World.REFLECT_LAYER
			mi.visibility_range_end = 120.0
			add_child(mi)
		var fm: ShaderMaterial = ShaderMaterial.new()
		fm.shader = load("res://shaders/torch_flame.gdshader")
		fm.set_shader_parameter("noise_b", world.noise_b)
		fm.set_shader_parameter("seed", i * 0.37)
		var fl := MeshInstance3D.new()
		fl.mesh = q
		fl.material_override = fm
		fl.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		fl.position = tf * Vector3(0, TORCH_H + 0.33, 0)
		fl.layers = 1 | World.REFLECT_LAYER
		add_child(fl)
		flames.append(fl)
		var l := OmniLight3D.new()
		l.position = tf * Vector3(0, TORCH_H + 0.42, 0)
		l.light_color = FIRE
		l.omni_range = 8.5
		l.omni_attenuation = 1.25
		l.light_specular = 0.2
		l.shadow_enabled = false
		l.light_cull_mask = 1
		add_child(l)
		torches.append(l)
		world._late.append({"seg": true, "a": Vector2(x, z), "b": Vector2(x, z), "r": 0.06})

# day: 늦은 오후에 견준 하늘빛. 노을이 지나면서 켜진다
func apply(day: float) -> void:
	lit = 1.0 - smoothstep(0.22, 0.62, day)
	var on := lit > 0.001
	visible = true
	door.visible = on
	louver.visible = on
	for l in torches: l.visible = on
	for f in flames: f.visible = on
	window_mat.set_shader_parameter("k", lit)
	for sm in world.smoke_mats: sm.set_shader_parameter("fire", Vector3.ZERO)
	if world.smoke_mats.size() > 0: world.smoke_mats[0].set_shader_parameter("fire", Vector3(0.30, 0.115, 0.035) * lit)

func tick(t: float, noise: FastNoiseLite, hearth: float) -> void:
	for w in windows: w.visible = lit > 0.001 and not world._grass_inside
	if lit <= 0.001: return
	door.light_energy = DOOR_ENERGY * lit * hearth
	louver.light_energy = 0.7 * lit * hearth
	for i in torches.size():
		var o := i * 71.0
		var f := 0.86 + 0.16 * noise.get_noise_1d(t * 6.0 + o) + 0.08 * noise.get_noise_1d(t * 19.0 + o + 9.0)
		torches[i].light_energy = TORCH_ENERGY * lit * f
