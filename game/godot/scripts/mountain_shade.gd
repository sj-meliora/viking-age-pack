class_name MountainShade
# 산이 드리우는 그늘 (#39, Claude가 정한 결정): 엔진의 그림자는 집 둘레의 몇십 미터에만 지고, 수백 미터 밖의 벽은 해가 낮아도
# 통째로 볕을 받는다. 그래서 먼 땅의 높이(32 m 격자)를 해가 있는 쪽에서부터 훑어, 자리마다 "이 높이 아래는 그늘"인 높이를
# 구한다. 셰이더(mountain_shade.gdshaderinc)는 그 높이와 견줘 볕을 가린다. 해가 지면 그늘이 골짜기에서 벽을 타고 차오른다.
# 한 번 훑는 데 수십 밀리초가 걸려서, 시각이 흐르는 동안에는 다른 스레드에서 셈하고 다 되면 바꿔 끼운다.

const NONE := -1000.0 # 가리는 산이 없는 자리

# to_sun: 해가 있는 쪽 (단위 벡터, y가 위). 돌려주는 값은 h와 같은 격자다
static func sweep(h: PackedFloat32Array, nx: int, nz: int, step: float, to_sun: Vector3) -> PackedFloat32Array:
	var s := PackedFloat32Array()
	s.resize(nx * nz)
	var flat := Vector2(to_sun.x, to_sun.z)
	var fl := maxf(flat.length(), 1e-4)
	var tan_alt := to_sun.y / fl
	var along_x := absf(flat.x) >= absf(flat.y)
	var main := absf(flat.x) if along_x else absf(flat.y)
	var side := (flat.y if along_x else flat.x) / main # 해 쪽으로 한 줄 갈 때 옆으로 비끼는 칸 수
	var drop := tan_alt * step * fl / main             # 그 사이에 햇살이 내려오는 높이
	var up := (flat.x if along_x else flat.y) > 0.0
	var n := nx if along_x else nz
	var m := nz if along_x else nx
	var a := 1 if along_x else nx  # 해 쪽으로 가는 축의 걸음
	var b := nx if along_x else 1  # 옆으로 가는 축의 걸음
	var prev := PackedFloat32Array() # 앞줄(해 쪽)에서 볕을 가리는 높이: 땅과 그늘 가운데 높은 쪽
	prev.resize(m)
	for q in n:
		var i := n - 1 - q if up else q
		var row := PackedFloat32Array()
		row.resize(m)
		for j in m:
			var c := i * a + j * b
			var v := NONE
			if q > 0:
				var t := clampf(j + side, 0.0, m - 1.0)
				var j0 := mini(int(t), m - 2)
				v = maxf(lerpf(prev[j0], prev[j0 + 1], t - j0) - drop, NONE)
			s[c] = v
			row[j] = maxf(v, h[c])
		prev = row
	return s

static func image(s: PackedFloat32Array, nx: int, nz: int) -> Image:
	var img := Image.create_from_data(nx, nz, false, Image.FORMAT_RF, s.to_byte_array())
	img.convert(Image.FORMAT_RH) # 폰의 GPU는 32비트 실수 그림을 부드럽게 읽지 못하는 것이 있다
	return img
