class_name Pace
# 달릴 때의 부드러움 (#26, 사용자의 판정 2026-12-27 "달릴 때 … 약간 버벅이는 느낌"): 한 초에 몇 장을 그릴지와, 한 장마다 게임이 얼마나 나아갈지를 정한다.
#
# 장수: 30장에서는 달리는 동안 가까운 땅이 한 장에 20 cm 가까이 건너뛴다. 120 Hz 화면은 40장(세 칸에 한 장)도 고르게 낼 수 있어서 40장을 처음 값으로 둔다.
# 시계: 화면은 주사율의 칸(120 Hz면 8.3 ms)에 맞춰서만 바뀐다. 한 장이 한 칸 늦으면 다음 장도 그 한 칸만큼만 더 나아가야 고르게 보인다.
# 그래서 실제로 지난 시간을 칸의 수로 세고, 칸보다 작은 흔들림은 버린다. (Claude가 정한 결정)

const ORDER := [40, 60, 30]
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
static var _display = null
static var _asked := false

static func screen() -> float:
	var hz := DisplayServer.screen_get_refresh_rate()
	told = hz if is_finite(hz) and hz > 1.0 else 0.0
	return maxf(told, _panel())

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

# 이 주사율에서 이 장수를 고른 간격으로 낼 수 있는가
static func fits(fps: float, hz: float) -> bool:
	if hz <= 0.0: return true
	var k := hz / fps
	return k > 0.92 and absf(k - roundf(k)) < 0.08
