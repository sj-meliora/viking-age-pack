class_name RoofSnow
# 지붕에 쌓인 눈 (#33, Claude가 정한 결정). 지붕면에 흰 칠만 하면 두께가 없어서, 납작한 판에 풀잎 얼룩을 붙인 것처럼 보였다(독립 평가).
# 지붕의 단면을 따라 두께가 있는 눈의 겉면을 만들어 얹는다. 처마와 박공에서는 둥글게 말리며 끝나고, 용마루는 바람에 깎여 얇고,
# 연기 구멍의 둘레는 녹아서 뗏장이 드러난다. 뗏장의 풀은 이 겉면을 뚫고 나온 만큼만 보인다.
# 단면(가운데에서 잰 거리, 높이)은 pipeline/results의 GLB에서 뗏장의 겉면을 재서 적었다.
const HOUSE := {"prof": [[0.0, 6.24], [0.5, 5.96], [2.5, 3.49], [3.0, 2.97], [3.50, 2.40]], "len": [-8.27, 8.27], "ridge_x": true, "melt": [0.8, 0.62], "th": 0.24}
const STORE := {"prof": [[0.0, 4.94], [0.4, 4.68], [2.92, 2.61]], "len": [-3.52, 4.09], "ridge_x": false, "th": 0.21}
const SMOKE := {"prof": [[0.0, 3.97], [0.35, 3.76], [1.5, 2.80], [2.42, 1.89]], "len": [-2.32, 2.44], "ridge_x": false, "th": 0.18}
const LIP := 0.05       # 처마 밖으로 내민 길이(m)
const ROUND := 0.24     # 가장자리가 둥글게 말리는 폭(m)

static func _base(prof: Array, c: float) -> Vector2: # (높이, 기울기의 크기)
	var a := absf(c)
	for i in range(1, prof.size()):
		if a <= prof[i][0] or i == prof.size() - 1:
			var s: float = (prof[i][1] - prof[i - 1][1]) / (prof[i][0] - prof[i - 1][0])
			return Vector2(prof[i - 1][1] + s * (a - prof[i - 1][0]), -s)
	return Vector2.ZERO

static func _rows(lo: float, hi: float, step: float) -> PackedFloat32Array:
	var out := PackedFloat32Array()
	for d in [0.0, 0.025, 0.07, 0.14, 0.24]: out.append(lo + d)
	var n := maxi(int((hi - lo - 0.6) / step), 1)
	for i in n + 1: out.append(lerpf(lo + 0.36, hi - 0.36, float(i) / n))
	for d in [0.24, 0.14, 0.07, 0.025, 0.0]: out.append(hi - d)
	return out

static func mesh(d: Dictionary, noise: FastNoiseLite, tf: Transform3D) -> ArrayMesh:
	var prof: Array = d.prof
	var hw: float = prof[-1][0] + LIP
	var cs := _rows(-hw, hw, 0.28)
	var ls := _rows(d.len[0] - 0.02, d.len[1] + 0.02, 0.42)
	var vs := PackedVector3Array()
	var ns := PackedVector3Array()
	var idx := PackedInt32Array()
	for l in ls:
		for c in cs:
			var b := _base(prof, c)
			var sg := signf(c)
			# 용마루 둘레에서는 두 비탈의 법선을 이어서 둥글게 넘어간다
			var tilt: float = b.y * smoothstep(0.0, 0.45, absf(c)) * sg
			var nrm := Vector2(tilt, 1.0).normalized() # (가로, 위)
			var w := tf * (Vector3(l, b.x, c) if d.ridge_x else Vector3(c, b.x, l))
			var nz := noise.get_noise_3d(w.x * 1.1, w.y * 1.1, w.z * 1.1) + 0.35 * noise.get_noise_3d(w.x * 1.9 + 40.0, w.y * 1.9, w.z * 1.9)
			var ed: float = minf(hw - absf(c), minf(l - ls[0], ls[-1] - l))
			var q := clampf(ed / ROUND, 0.0, 1.0)
			var t: float = d.th * sqrt(maxf(1.0 - (1.0 - q) * (1.0 - q), 0.0)) * (0.92 + 0.42 * nz)
			t *= lerpf(0.72, 1.0, smoothstep(0.1, 0.9, absf(c))) * lerpf(1.0, 1.18, smoothstep(0.5, 1.0, absf(c) / hw))
			if d.has("melt"): # 연기 구멍
				var md := Vector2(l - float(d.melt[0]), c * 1.25).length() + nz * 0.16
				t = lerpf(-0.12, t, smoothstep(float(d.melt[1]) * 0.75, float(d.melt[1]) * 1.55, md))
			var y: float = b.x + nrm.y * t - 0.03 * (1.0 - q)
			var cc: float = c + nrm.x * t
			vs.append(Vector3(l, y, cc) if d.ridge_x else Vector3(cc, y, l))
			ns.append(Vector3.ZERO)
	var nc := cs.size()
	for i in ls.size() - 1:
		for j in nc - 1:
			var a := i * nc + j
			var q4 := [a, a + 1, a + nc + 1, a + nc]
			for t3 in [[0, 1, 2], [0, 2, 3]]:
				var k := [q4[t3[0]], q4[t3[1]], q4[t3[2]]]
				if d.ridge_x: k = [k[0], k[2], k[1]]
				var f := (vs[k[2]] - vs[k[0]]).cross(vs[k[1]] - vs[k[0]])
				for v in k:
					ns[v] += f
					idx.append(v)
	for i in ns.size(): ns[i] = ns[i].normalized()
	var arr := []
	arr.resize(Mesh.ARRAY_MAX)
	arr[Mesh.ARRAY_VERTEX] = vs
	arr[Mesh.ARRAY_NORMAL] = ns
	arr[Mesh.ARRAY_INDEX] = idx
	var m := ArrayMesh.new()
	m.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arr)
	return m
