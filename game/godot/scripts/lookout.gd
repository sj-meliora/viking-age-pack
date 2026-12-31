class_name Lookout
extends SubViewport
# 메인 화면 뒤에서 농장의 이곳저곳을 아주 작게 그려 본다 (#100, Claude가 정한 결정). 처음 보는 것을 그릴 때마다 엔진이 셰이더를 그 자리에서
# 다듬는데, 그동안 무거운 셰이더로 그려서 화면이 느려진다. 사용자가 "게임에 진입했는데 집쪽을 바라보고 달려가는 순간 확 느려져"라고 했다.
# 선착장에서 집 쪽으로 도는 0.8초에 여덟 개를 새로 다듬고 있었다. 셰이더는 화면의 크기와 상관이 없으므로 작은 화면에서 미리 보면 된다.
# 전에는 로고 화면에서 큰 화면으로 봐서 켜는 시간이 길어졌다.

const EVERY := 6 # 이만큼의 장마다 한 자리를 그린다. 시작을 눌러 기다리는 동안에는 두 장마다
# [카메라, 보는 곳]. h는 집의 좌표(x, 높이, y), w는 세계의 좌표(x, 땅에서의 높이, z)
const SPOTS := [
	["w", Vector3(8.0, 2.2, 41.5), Vector3(0.0, 2.0, 0.0)], ["w", Vector3(6.0, 2.2, 40.0), Vector3(-30.0, 2.0, 20.0)], ["w", Vector3(5.0, 2.2, 40.0), Vector3(50.0, 2.0, 10.0)],
	["w", Vector3(6.0, 2.2, 34.0), Vector3(-6.0, 1.5, -6.0)], ["w", Vector3(6.0, 2.2, 26.0), Vector3(-2.0, 1.5, -8.0)], ["w", Vector3(6.0, 2.2, 26.0), Vector3(-40.0, 2.0, 0.0)],
	["w", Vector3(6.0, 2.2, 16.0), Vector3(-6.0, 1.5, -8.0)], ["w", Vector3(6.0, 2.2, 6.5), Vector3(-8.0, 1.2, -8.0)], ["w", Vector3(-1.0, 2.5, 4.0), Vector3(12.0, 1.0, -18.0)],
	["h", Vector3(1.2, 3.0, 14.0), Vector3(0.0, 1.5, 0.0)], ["h", Vector3(-3.5, 2.0, 7.5), Vector3(-4.2, 1.2, 0.0)], ["h", Vector3(-6.0, 2.0, 0.8), Vector3(3.0, 1.0, 0.0)],
	["h", Vector3(6.0, 2.0, 0.4), Vector3(-4.0, 1.0, 0.0)], ["w", Vector3(-7.0, 2.6, -7.5), Vector3(-15.0, 0.5, 1.0)], ["w", Vector3(-20.0, 2.4, 6.0), Vector3(20.0, 1.0, -6.0)],
	["w", Vector3(30.0, 2.4, 10.0), Vector3(60.0, 1.0, -20.0)], ["w", Vector3(68.0, 3.0, -12.0), Vector3(90.0, 0.5, -26.0)]]

var world: World
var cam := Camera3D.new()
var at := 0
var _n := 0

func setup(w: World, like: Camera3D) -> void:
	world = w
	size = Vector2i(96, 54)
	render_target_update_mode = SubViewport.UPDATE_DISABLED
	gui_disable_input = true
	cam.fov = like.fov
	cam.near = like.near
	cam.far = like.far
	cam.cull_mask = like.cull_mask
	add_child(cam)
	cam.current = true

# 한 장에 한 번 부른다. 본 만큼(0~1)을 돌려준다
func step(busy: bool) -> float:
	_n += 1
	if at < SPOTS.size() and _n % (2 if busy else EVERY) == 0:
		var p: Array = SPOTS[at]
		var l := []
		for v: Vector3 in [p[1], p[2]]:
			var q: Vector2 = world.from_house(v.x, v.z) if p[0] == "h" else Vector2(v.x, v.z)
			l.append(Vector3(q.x, maxf(world.height(q.x, q.y), 0.0) + v.y, q.y))
		cam.look_at_from_position(l[0], l[1])
		render_target_update_mode = SubViewport.UPDATE_ONCE
		at += 1
	return float(at) / SPOTS.size()
