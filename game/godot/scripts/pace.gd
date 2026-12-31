class_name Pace
# 달릴 때의 부드러움 (#26, 사용자의 판정 2026-12-27 "달릴 때 … 약간 버벅이는 느낌"): 한 초에 몇 장을 그릴지와, 한 장마다 게임이 얼마나 나아갈지를 정한다.
#
# 장수: 30장에서는 달리는 동안 가까운 땅이 한 장에 20 cm 가까이 건너뛴다. 120 Hz 화면은 40장(세 칸에 한 장)도 고르게 낼 수 있어서 40장을 처음 값으로 둔다.
# 시계: 화면은 주사율의 칸(120 Hz면 8.3 ms)에 맞춰서만 바뀐다. 한 장이 한 칸 늦으면 다음 장도 그 한 칸만큼만 더 나아가야 고르게 보인다.
# 그래서 실제로 지난 시간을 칸의 수로 세고, 칸보다 작은 흔들림은 버린다. (Claude가 정한 결정)

const ORDER := [30, 40, 60] # 처음 값은 30이다. 40과 60에서 폰이 금세 뜨거워져서 되돌렸다 (사용자가 정함, 2026-12-30)
const HOLD := 0.75   # 목표에서 이 칸 안의 흔들림은 목표대로 센다
const DRAIN := 0.02  # 세지 못하고 남은 시간을 한 장마다 이만큼씩 버린다: 남은 시간이 경계에 걸려 칸의 수가 오가지 않게 한다

var left := 0.0 # 아직 세지 않은 시간(초)
var last_us := 0

# 이 장에서 게임이 나아갈 시간(초). now_us: 지금의 시각, fps: 목표, hz: 화면의 주사율
func take(now_us: int, fps: float, hz: float) -> float:
	var raw := (now_us - last_us) / 1e6 if last_us > 0 else 0.0
	last_us = now_us
	if raw <= 0.0 or raw > 0.25: # 처음이거나, 앱이 뒤로 갔다 왔다
		left = 0.0
		return 1.0 / fps
	# 50 Hz보다 낮다고 알려 주는 화면은 120 Hz의 칸으로 센다: S24+는 30 Hz라고 답하면서 늦은 장이 42 ms(120 Hz의 다섯 칸)였다 (0.1.194).
	# 정말 30 Hz로 도는 화면이어도 33.3 ms는 네 칸이라서 셈이 어긋나지 않는다
	if hz > 0.0 and hz < 50.0: hz = 120.0
	var unit := 1.0 / hz if hz > fps * 1.01 else 1.0 / fps
	var want := maxf(roundf(1.0 / (fps * unit)), 1.0)
	left += raw
	var n := want if absf(left - want * unit) < HOLD * unit else maxf(roundf(left / unit), 1.0)
	left = (left - n * unit) * (1.0 - DRAIN)
	return n * unit

# 화면의 주사율. 알려 주지 않는 화면(-1이나 무한대)에서는 0
# 안드로이드는 앱이 30장을 청하면 앱에는 30 Hz라고 알려 주는 것으로 보인다: S24+의 0.1.144 결과에 화면이 30 Hz로 적혔는데, 늦은 장은
# 41 ms(120 Hz의 다섯 칸)였다. 이 값을 그대로 쓰면 칸을 33.3 ms로 세어서, 8.3 ms씩 늦은 몫이 쌓였다가 두 장만큼 한꺼번에 나아갈 수 있다.
# 그래서 화면의 모드에 적힌 주사율도 물어서 큰 쪽을 쓴다. 폰에서 맞는지는 "재기"가 두 값을 함께 적어 확인한다 (#26, Claude가 정한 결정)
static var told := 0.0 # 앱에 알려진 값
static var mode_hz := 0.0 # 화면의 모드에 적힌 값
static var fake := 0.0 # 시험에서만 쓴다: 0보다 크면 화면이 이 값이라고 본다
static var _display = null
static var _asked := false

static func screen() -> float:
	if fake > 0.0:
		told = fake
		mode_hz = fake
		return fake
	var hz := DisplayServer.screen_get_refresh_rate()
	told = hz if is_finite(hz) and hz > 1.0 else 0.0
	mode_hz = _panel()
	return maxf(told, mode_hz)

static func _panel() -> float:
	if not _asked:
		_asked = true
		if Engine.has_singleton("AndroidRuntime"):
			var act = Engine.get_singleton("AndroidRuntime").getActivity()
			var wm = act.getWindowManager() if act != null else null
			if wm != null: _display = wm.getDefaultDisplay()
	if _display == null: return 0.0
	var mode = _display.getMode()
	if mode == null: return 0.0
	var v = mode.getRefreshRate()
	return v if v is float and is_finite(v) and v > 1.0 else 0.0

# 화면에 이 주사율을 청한다. S24+는 40장을 그리겠다고 알리면(Swappy의 ANativeWindow_setFrameRate) 화면을 30 Hz로 돌린다고 답했다(0.1.194).
# 30 Hz의 화면에서는 40장을 낼 수 없어서 게임이 30장으로 내려갔다. 그래서 그리는 창에 120 Hz를 직접 청한다. 같은 창에는 나중에 청한 값이 남고,
# Swappy는 자기가 청할 값이 바뀔 때에만 다시 청한다. 화면이 120 Hz가 되면 Swappy가 세 칸에 한 장씩 내보낸다. (#26, Claude가 정한 결정)
const WANT := 120.0
static var ask_err := "" # 청하지 못한 까닭
static func ask(hz: float) -> bool:
	ask_err = "안드로이드가 아님"
	if not Engine.has_singleton("AndroidRuntime"): return false
	var act = Engine.get_singleton("AndroidRuntime").getActivity()
	var godot = act.getGodot() if act != null else null
	var rv = godot.getRenderView() if godot != null else null
	var view = rv.getView() if rv != null else null
	var holder = view.getHolder() if view != null else null
	var surf = holder.getSurface() if holder != null else null
	ask_err = "그리는 창을 얻지 못함"
	if surf == null or not surf.isValid(): return false
	surf.setFrameRate(hz, 0) # 0: FRAME_RATE_COMPATIBILITY_DEFAULT
	ask_err = ""
	return true

# 화면이 낼 수 있는 주사율의 목록. "재기"의 결과에 적는다
static func rates() -> Array:
	if _display == null: return []
	var a = _display.getSupportedRefreshRates()
	var out := []
	if a is PackedFloat32Array or a is PackedFloat64Array or a is Array:
		for x in a:
			var v := int(roundf(float(x)))
			if not v in out: out.append(v)
	out.sort()
	return out

# 이 주사율에서 이 장수를 고른 간격으로 낼 수 있는가
# 알려 준 주사율이 틀릴 수도 있으므로, 실제로 고르게 나가고 있으면 이 판정보다 잰 것을 믿는다 (main.gd의 _check_pace)
static func fits(fps: float, hz: float) -> bool:
	if hz <= 0.0: return true
	var k := hz / fps
	return k > 0.92 and absf(k - roundf(k)) < 0.08
