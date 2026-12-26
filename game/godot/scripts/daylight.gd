class_name Daylight
# 하루의 시각 (#37, Claude가 정한 결정): 시각 하나로 해의 자리와 빛의 값을 정한다.
# - 판정을 받은 빛은 늦은 오후 하나다(world.gd의 MOODS). 이 빛을 기준으로 두고, 다른 시각은 해의 높이에 따라 정한 비율을
#   곱해서 만든다. 그래서 늦은 오후는 전과 화소까지 같고, 계절과 날씨마다 다른 값도 그대로 따라온다.
# - 해의 길: 북위 61.5도에서, 그 계절의 늦은 오후의 자리(sun_rot)를 지나는 길이다. 적위는 그 자리에서 거꾸로 구한다.
# - 피요르드의 양 끝: 농장에서 산등성이가 낮은 곳은 동쪽 90도(4.8도)와 서쪽 262도(6.8도)뿐이다(terrain의 높이로 잼).
#   실제 여름 해는 북서쪽 산 뒤로 지지만, 방위를 눌러서 피요르드의 동쪽 끝에서 뜨고 서쪽 끝의 물 위로 지게 한다.
# - 가을과 겨울: 늦은 오후의 그림을 지키면 해의 길이 실제(10월, 한겨울)보다 높고 길다. 그래서 낮의 길이를 줄이고
#   한낮의 높이를 눌러 둔다.

const LAT := 61.5
const RISE_AZ := 90.0
const SET_AZ := 262.0
const SKYLINE := 5.0 # 피요르드의 양 끝에서 해가 산에 가려지는 높이각
const LOW := 8.6 # 산등성이 바로 위에 걸린 해의 높이각
const SHORT := {"summer": 1.0, "autumn": 1.2, "winter": 1.5, "spring": 1.0} # 낮의 길이를 이만큼 나눈다
const NOON_CAP := {"autumn": 29.0, "winter": 20.0} # 한낮의 높이의 위 끝

const NAMES := {"morning": "아침", "noon": "낮", "late": "늦은 오후", "evening": "저녁", "night": "밤", "flow": "흐름"}
const ORDER := ["late", "evening", "night", "morning", "noon", "flow"]
const LOW_ALT := {"morning": 11.0, "evening": 7.4} # 아침과 저녁은 해의 높이로 정한다

# 해의 높이를 "늦은 오후"를 1, 산에 가려지는 높이를 0으로 잰 값(p)마다의 빛. 해가 나는 여름날의 값으로 적고, 쓸 때에는
# 늦은 오후의 값에 대한 비율로 바꿔 그 계절과 날씨의 값에 곱한다. 색은 sRGB로 적는다.
# sun_energy, exposure, sky_light, saturation, shadow_opacity는 비율이다.
const KEYS := [
	[-1.9, {"zenith": Color(0.066, 0.094, 0.180), "horizon": Color(0.125, 0.160, 0.245), "ground_h": Color(0.070, 0.078, 0.100), "ground_b": Color(0.046, 0.050, 0.060),
		"cloud_lit": Color(0.175, 0.205, 0.285), "cloud_shade": Color(0.095, 0.115, 0.175), "sun_color": Color(1.0, 0.45, 0.30), "sun_glow": 0.0,
		"fog_color": Color(0.105, 0.135, 0.205), "haze_color": Color(0.098, 0.126, 0.195), "sun_energy": 0.0, "exposure": 3.4, "saturation": 0.54,
		"air": 0.80, "amb": 1.6, "far_light": 0.80}],
	[-1.0, {"zenith": Color(0.092, 0.135, 0.245), "horizon": Color(0.205, 0.255, 0.365), "ground_h": Color(0.105, 0.112, 0.138), "ground_b": Color(0.066, 0.070, 0.082),
		"cloud_lit": Color(0.220, 0.250, 0.345), "cloud_shade": Color(0.125, 0.150, 0.225), "sun_color": Color(1.0, 0.45, 0.30), "sun_glow": 0.10, "dusk": Vector3(0.060, 0.022, 0.006),
		"fog_color": Color(0.155, 0.192, 0.280), "haze_color": Color(0.145, 0.180, 0.265), "sun_energy": 0.0, "exposure": 3.3, "saturation": 0.62,
		"air": 0.55, "amb": 1.9, "far_light": 0.75}],
	[-0.55, {"zenith": Color(0.140, 0.200, 0.365), "horizon": Color(0.350, 0.385, 0.500), "ground_h": Color(0.200, 0.200, 0.220), "ground_b": Color(0.115, 0.112, 0.115),
		"cloud_lit": Color(0.385, 0.370, 0.455), "cloud_shade": Color(0.215, 0.240, 0.335), "sun_color": Color(1.0, 0.46, 0.28), "sun_glow": 0.40, "dusk": Vector3(0.420, 0.150, 0.030),
		"under": Vector3(0.060, 0.021, 0.022), "belt": Vector3(0.075, 0.038, 0.055), "haze_sun": Vector3(0.040, 0.016, 0.010), "haze_back": Vector3(0.90, 0.93, 1.0),
		"fog_color": Color(0.310, 0.345, 0.450), "haze_color": Color(0.290, 0.325, 0.435), "sun_energy": 0.0, "exposure": 3.2, "saturation": 0.76,
		"air": 0.36, "amb": 1.7, "far_light": 0.72}],
	[-0.10, {"zenith": Color(0.235, 0.325, 0.530), "horizon": Color(0.525, 0.520, 0.590), "ground_h": Color(0.360, 0.335, 0.320), "ground_b": Color(0.185, 0.168, 0.140),
		"cloud_lit": Color(0.880, 0.560, 0.450), "cloud_shade": Color(0.390, 0.375, 0.500), "sun_color": Color(1.0, 0.60, 0.35), "sun_glow": 0.90, "dusk": Vector3(0.600, 0.225, 0.045),
		"under": Vector3(0.550, 0.200, 0.105), "belt": Vector3(0.150, 0.070, 0.085), "haze_sun": Vector3(0.130, 0.052, 0.020), "haze_back": Vector3(0.80, 0.87, 1.0),
		"fog_color": Color(0.560, 0.550, 0.620), "haze_color": Color(0.520, 0.520, 0.620), "sun_energy": 0.0, "exposure": 2.25, "saturation": 0.90,
		"air": 0.40, "amb": 1.6, "far_light": 0.76}],
	[0.12, {"zenith": Color(0.285, 0.410, 0.650), "horizon": Color(0.700, 0.655, 0.665), "ground_h": Color(0.450, 0.420, 0.370), "ground_b": Color(0.225, 0.200, 0.150),
		"cloud_lit": Color(1.000, 0.790, 0.610), "cloud_shade": Color(0.500, 0.470, 0.560), "sun_color": Color(1.0, 0.785, 0.530), "sun_glow": 0.95, "dusk": Vector3(0.600, 0.235, 0.045),
		"under": Vector3(0.420, 0.170, 0.055), "belt": Vector3(0.060, 0.030, 0.032), "haze_sun": Vector3(0.190, 0.092, 0.032), "haze_back": Vector3(0.82, 0.89, 1.0),
		"fog_color": Color(0.660, 0.660, 0.705), "haze_color": Color(0.620, 0.640, 0.720), "sun_energy": 0.95, "exposure": 1.18, "saturation": 0.97,
		"air": 0.60, "amb": 1.3, "far_light": 0.90}],
	[0.45, {"zenith": Color(0.325, 0.495, 0.755), "horizon": Color(0.780, 0.800, 0.835), "ground_h": Color(0.500, 0.485, 0.415), "ground_b": Color(0.250, 0.228, 0.162),
		"cloud_lit": Color(1.000, 0.945, 0.865), "cloud_shade": Color(0.590, 0.615, 0.695), "sun_color": Color(1.0, 0.875, 0.695), "sun_glow": 0.75, "dusk": Vector3(0.110, 0.055, 0.020),
		"under": Vector3(0.050, 0.022, 0.010), "haze_sun": Vector3(0.060, 0.033, 0.014), "haze_back": Vector3(0.93, 0.96, 1.0),
		"fog_color": Color(0.725, 0.755, 0.800), "haze_color": Color(0.685, 0.725, 0.805), "sun_energy": 1.0, "exposure": 1.04, "saturation": 1.0,
		"air": 0.90}],
	[1.0, {}], # 늦은 오후: 판정을 받은 빛
	[1.5, {"zenith": Color(0.300, 0.500, 0.815), "horizon": Color(0.735, 0.830, 0.920), "sun_color": Color(1.0, 0.965, 0.900), "sun_glow": 0.5,
		"fog_color": Color(0.690, 0.785, 0.875), "haze_color": Color(0.650, 0.755, 0.875), "sun_energy": 1.05, "exposure": 0.98, "saturation": 1.0}],
]
# 아침의 낮은 해는 저녁보다 덜 붉고, 하늘은 더 맑다
const MORNING := {
	0.12: {"zenith": Color(0.335, 0.475, 0.710), "horizon": Color(0.785, 0.775, 0.800), "sun_color": Color(1.0, 0.830, 0.635), "cloud_lit": Color(1.0, 0.870, 0.790),
		"fog_color": Color(0.710, 0.720, 0.770), "haze_color": Color(0.675, 0.700, 0.775), "dusk": Vector3(0.300, 0.165, 0.090)},
	-0.10: {"horizon": Color(0.660, 0.645, 0.710), "cloud_lit": Color(0.900, 0.690, 0.660), "dusk": Vector3(0.420, 0.195, 0.130)},
}
const COLORS := ["zenith", "horizon", "ground_h", "ground_b", "cloud_lit", "cloud_shade", "sun_color", "fog_color", "haze_color"]
# air: 눈에 보이는 하늘과 안개의 밝기, amb: 땅이 받는 하늘빛의 세기, far_light: 먼 산의 밝기. 해가 지면 노출을 올려 땅을 밝히되
# 하늘은 그만큼 낮춰서, 노을이 하얗게 날아가지 않고 하늘이 낮처럼 밝아지지 않게 한다
const RATIOS := ["sun_energy", "exposure", "saturation", "air", "amb", "far_light"]
# 더하는 빛 (선형, 늦은 오후에는 0): 해 쪽의 지평선, 구름의 밑면, 해를 등진 하늘의 분홍 띠, 해 쪽의 공기 (#39)
const ADDS := ["dusk", "under", "belt", "haze_sun"]

const MOON_COLOR := Color(0.68, 0.78, 1.0)
const MOON_ENERGY := 0.50

# 늦은 오후의 자리에서 그 계절의 해의 길을 구한다. rot은 MOODS의 sun_rot (x: -높이, y: 180-방위)
static func path(rot: Vector3) -> Dictionary:
	var phi := deg_to_rad(LAT)
	var alt := deg_to_rad(-rot.x)
	var az := deg_to_rad(180.0 - rot.y)
	var dec := asin(sin(phi) * sin(alt) + cos(phi) * cos(alt) * cos(az))
	var h := rad_to_deg(asin(clampf(-sin(az) * cos(alt) / cos(dec), -1.0, 1.0)))
	var h0 := rad_to_deg(acos(clampf(-tan(phi) * tan(dec), -1.0, 1.0)))
	var set_az := 360.0 - rad_to_deg(acos(clampf(sin(dec) / cos(phi), -1.0, 1.0)))
	return {"dec": dec, "h_late": h, "h_set": h0, "alt_late": -rot.x, "az_late": 180.0 - rot.y, "set_az": set_az}

# 시각(0~24, 해가 가장 높은 때가 12)을 해의 시간각(도)으로. 낮은 줄이고 밤은 그만큼 늘린다
static func _hour_angle(clock: float, h_set: float, short: float) -> float:
	var t := fposmod(clock, 24.0) - 12.0
	var a := absf(t) * 15.0 * short
	if a > h_set: # 밤: 진 때부터 자정까지를 남은 각으로 편다
		var t0 := h_set / (15.0 * short)
		a = h_set + (180.0 - h_set) * (absf(t) - t0) / (12.0 - t0)
	return a * signf(t)

static func _clock_of(h: float, h_set: float, short: float) -> float:
	var a := absf(h)
	var t := a / (15.0 * short)
	if a > h_set:
		var t0 := h_set / (15.0 * short)
		t = t0 + (12.0 - t0) * (a - h_set) / (180.0 - h_set)
	return 12.0 + t * signf(h)

# 그 시각의 해: alt(높이각), az(방위, 북=0 동=90), p(빛의 값을 고르는 자리), am(오전인가)
static func sun_at(clock: float, season: String, rot: Vector3) -> Dictionary:
	var q := path(rot)
	return _sun(_hour_angle(clock, q.h_set, SHORT[season]), season, q)

static func _sun(h: float, season: String, q: Dictionary) -> Dictionary:
	var phi := deg_to_rad(LAT)
	var dec: float = q.dec
	var hr := deg_to_rad(h)
	var s := sin(phi) * sin(dec) + cos(phi) * cos(dec) * cos(hr)
	var alt := rad_to_deg(asin(clampf(s, -1.0, 1.0)))
	var az := fposmod(rad_to_deg(atan2(-cos(dec) * sin(hr), sin(dec) * cos(phi) - cos(dec) * cos(hr) * sin(phi))), 360.0)
	# 한낮의 높이를 누른다. 늦은 오후보다 낮은 해는 바꾸지 않는다
	var j: float = q.alt_late
	if NOON_CAP.has(season) and alt > j:
		var room: float = NOON_CAP[season] - j
		alt = j + room * (1.0 - exp(-(alt - j) / room))
	# 방위를 눌러 피요르드의 양 끝에서 뜨고 지게 한다
	var late: float = q.az_late
	var sa: float = q.set_az
	if az >= sa: az = remap(az, sa, 360.0, SET_AZ, 360.0)
	elif az > late: # 해가 낮아지기 전에 피요르드의 끝에 닿게, 먼저 빠르게 돌고 끝에서는 곧게 내려간다
		var x := (az - late) / (sa - late)
		az = lerpf(late, SET_AZ, 1.0 - (1.0 - x) * (1.0 - x))
	elif az < 360.0 - late: az = remap(az, 360.0 - sa, 360.0 - late, RISE_AZ, 360.0 - late) if az > 360.0 - sa else remap(az, 0.0, 360.0 - sa, 0.0, RISE_AZ)
	# 겨울처럼 늦은 오후의 해가 낮은 계절에도, 산에 걸린 해는 여름과 같은 노을빛이다
	var p := 0.12 + 0.88 * (alt - LOW) / (j - LOW)
	if alt < SKYLINE: p = (alt - SKYLINE) / 15.0
	elif alt < LOW: p = 0.12 * (alt - SKYLINE) / (LOW - SKYLINE)
	return {"alt": alt, "az": az, "p": p, "am": h < 0.0}

# 항성시(라디안): 별이 도는 각. 해의 적경에 해의 시간각을 더한 것이라, 계절마다 밤에 보이는 별자리가 달라진다 (#41).
# 계절의 날짜는 늦여름 8월 20일, 가을 10월 5일, 겨울 1월 10일, 봄 5월 1일이다 (Claude가 정한 결정)
const SUN_RA := {"summer": 149.6, "autumn": 191.0, "winter": 291.5, "spring": 38.5}
static func sidereal(clock: float, season: String, rot: Vector3) -> float:
	return deg_to_rad(fposmod(float(SUN_RA[season]) + _hour_angle(clock, path(rot).h_set, SHORT[season]), 360.0))

# 달 (#41, Claude가 정한 결정): 해가 지면 피요르드의 동쪽 끝에서 뜨고, 밤새 남쪽 벽 위로 올라간다. 달이 실제로 지나는 길 대신,
# 농장에서 본 산등성이(동 5도, 남 28~33도)보다 늘 높은 길을 골랐다. 밤의 시작 화면에서 동쪽 골짜기 위에 달이 보인다.
static func moon_at(sun: Dictionary) -> Dictionary:
	var v := clampf(fposmod(float(sun.az) - SET_AZ + 20.0, 360.0) - 20.0, 0.0, 188.0) / 188.0 # 해가 진 때 0, 뜨는 때 1
	if v > 0.0 and fposmod(float(sun.az) - SET_AZ, 360.0) > 188.0: v = 0.0 # 낮
	return {"alt": 8.0 + 34.0 * pow(v, 3.0), "az": 101.0 + 119.0 * pow(v, 6.0)}

static func dir(alt: float, az: float) -> Vector3: # 게임의 축: x 동쪽, z 남쪽
	var a := deg_to_rad(alt)
	var b := deg_to_rad(az)
	return Vector3(sin(b) * cos(a), sin(a), -cos(b) * cos(a))

# 이름 붙인 시각이 몇 시인가. 계절과 날씨마다 해의 길이 달라서 그때그때 구한다
static func clock_of(name: String, season: String, rot: Vector3) -> float:
	var q := path(rot)
	var short: float = SHORT[season]
	match name:
		"late": return _clock_of(q.h_late, q.h_set, short)
		"noon": return 12.0
		"night": return 23.5
	var want: float = LOW_ALT[name]
	var lo := 0.0 # 낮은 해: 정오에서 자정으로 갈수록 해가 내려가므로 둘로 나눠 찾는다
	var hi := 180.0
	for i in 40:
		var mid := (lo + hi) * 0.5
		if float(_sun(mid, season, q).alt) > want: lo = mid
		else: hi = mid
	return _clock_of(lo if name == "evening" else -lo, q.h_set, short)

static func _lin(c: Color) -> Vector3:
	var l := c.srgb_to_linear()
	return Vector3(l.r, l.g, l.b)

static func _key(i: int, am: bool, base: Dictionary) -> Dictionary:
	var k: Dictionary = KEYS[i][1].duplicate()
	if am and MORNING.has(KEYS[i][0]): k.merge(MORNING[KEYS[i][0]], true)
	var r := {}
	for c in COLORS:
		var b := _lin(base[c])
		r[c] = _lin(k[c]) / b if k.has(c) else Vector3.ONE
	for c in RATIOS: r[c] = float(k.get(c, 1.0))
	for c in ADDS: r[c] = k.get(c, Vector3.ZERO)
	r["haze_back"] = k.get("haze_back", Vector3.ONE)
	r["sun_glow"] = float(k.get("sun_glow", base.sun_glow)) / float(base.sun_glow)
	return r

# 늦은 오후의 값 m에 그 시각의 비율을 곱한다. base는 해가 나는 여름날의 값(MOODS.sun)이고, warm은 노을의 색을 얼마나
# 살리는지다(흐린 날에는 구름이 노을을 가려 옅다). 돌려주는 값에는 day(하늘빛의 비율)와 key(직사광의 비율)를 더한다.
static func apply(m: Dictionary, base: Dictionary, sun: Dictionary, warm: float) -> Dictionary:
	var p: float = clampf(sun.p, KEYS[0][0], KEYS[-1][0])
	var i := 0
	while i < KEYS.size() - 2 and p > float(KEYS[i + 1][0]): i += 1
	var t := inverse_lerp(float(KEYS[i][0]), float(KEYS[i + 1][0]), p)
	t = t * t * (3.0 - 2.0 * t)
	var a := _key(i, sun.am, base)
	var b := _key(i + 1, sun.am, base)
	var o := m.duplicate()
	var lum := Vector3(0.2126, 0.7152, 0.0722)
	for c in COLORS:
		# 밝기가 크게 달라지는 해질녘에는 비율을 로그로 섞어야 고르게 어두워진다
		var ra: Vector3 = a[c]
		var rb: Vector3 = b[c]
		var r := Vector3(exp(lerpf(log(ra.x), log(rb.x), t)), exp(lerpf(log(ra.y), log(rb.y), t)), exp(lerpf(log(ra.z), log(rb.z), t)))
		if c != "sun_color": r = Vector3.ONE * r.dot(lum) * (1.0 - warm) + r * warm
		var v := _lin(m[c]) * r
		o[c] = Color(minf(v.x, 1.0), minf(v.y, 1.0), minf(v.z, 1.0)).linear_to_srgb()
		if c == "horizon": o["day_tint"] = r
	for c in RATIOS + ["sun_glow"]: o[c] = float(m.get(c, 1.0)) * lerpf(a[c], b[c], t)
	for c in ADDS: o[c] = (a[c] as Vector3).lerp(b[c], t) * warm * float(m.get("air", 1.0))
	o["haze_back"] = Vector3.ONE.lerp((a.haze_back as Vector3).lerp(b.haze_back, t), warm)
	o["p"] = p
	# 물안개: 새벽에 차올라 해가 산등성이를 넘을 때 가장 짙고, 해가 오르면 걷힌다 (#40)
	o["mist"] = smoothstep(-1.1, -0.45, p) * (1.0 - smoothstep(0.15, 0.80, p)) if sun.am else 0.0
	o["day"] = (o.day_tint as Vector3).dot(lum)
	o["key"] = lerpf(a.sun_energy, b.sun_energy, t)
	# 흐린 밤에는 달빛이 거의 없어서 화면이 까맣다. 눈이 어둠에 익은 만큼 노출을 더 올린다
	o["exposure"] = float(o.exposure) * (1.0 + 0.9 * smoothstep(-0.25, -0.75, p) * (1.0 - warm))
	return o
