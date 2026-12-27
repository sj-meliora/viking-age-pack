class_name Swell
extends RefCounted
# 바람이 일으키는 물결 (#63, Claude가 정한 결정). 물의 셰이더(water.gdshader의 swell)와 배의 흔들림(yard.gd)이 같은 물결을 읽는다.
# - 세기(chop)는 0에서 1까지다. 0이면 #63 전의 물과 같다. 세기만 바뀌고 물결의 자리와 빠르기는 그대로라서, 바람이 바뀌는 동안 무늬가 뛰지 않는다.
# - 물결의 빠르기는 깊은 물의 식을 따른다: 각진동수 = sqrt(g × 2π / 길이). 긴 물결이 빠르다.
# - 피요르드는 좁아서 물결이 자랄 거리가 짧다. 초속 5~6 m의 바람에서 길이 3~9 m, 높이 10여 cm를 넘지 않는다고 보았다.

# 길이(m), 바람에서 벗어난 각(도), chop이 1일 때의 진폭(m)
const WAVES := [[8.6, -14.0, 0.034], [6.1, 21.0, 0.034], [4.7, -33.0, 0.027], [3.5, 8.0, 0.021], [2.6, 40.0, 0.013]]
const WIND := Vector2(0.96, 0.28) # 물 위의 바람: 피요르드를 따라 동쪽으로
const G := 9.81

var chop := 0.0
var packed := PackedVector4Array() # 셰이더에 넘기는 값: 파수 x, z, 위상, 진폭
var _k := []
var _w := []
var _ph := []

func _init() -> void:
	for i in WAVES.size():
		var k: float = TAU / WAVES[i][0]
		_k.append(WIND.normalized().rotated(deg_to_rad(WAVES[i][1])) * k)
		_w.append(sqrt(G * k))
		_ph.append(1.7 * i)
		packed.append(Vector4.ZERO)

func tick(dt: float) -> void:
	for i in _k.size():
		_ph[i] = fposmod(_ph[i] - _w[i] * dt, TAU)
		packed[i] = Vector4(_k[i].x, _k[i].y, _ph[i], WAVES[i][2] * chop)

# 그 자리의 물의 높이(m)
func height(p: Vector2) -> float:
	var h := 0.0
	for q in packed: h += q.w * sin(q.x * p.x + q.y * p.y + q.z)
	return h
