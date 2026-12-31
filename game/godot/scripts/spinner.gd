extends Node
# 로딩하는 동안 도는 고리 (자동 로드: Spinner, #100). 폰에서는 게임이 그리지 않고 안드로이드가 자기 화면 위에 띄워 돌린다.
# 게임이 그리면, 농장을 만들고 셰이더를 준비하느라 바쁜 장마다 고리도 함께 멈춘다. 사용자가 "로딩 효과 자체가 버벅이고 있어"라고 했다.
# 안드로이드의 화면은 게임과 다른 스레드가 그리므로 게임이 멈춰 있어도 돈다. 띄우지 못하면 boot_ui.gd가 전처럼 직접 돌린다.
# (고리의 모양은 사용자가, 방법과 빠르기는 Claude가 정했다)
#
# 자바의 물건은 모두 게임의 스레드에서 미리 만들고, 화면을 만지는 스레드에서는 붙이기와 떼기만 한다(_attach, _fade, _detach).
# JavaClassWrapper가 새 클래스를 적어 두는 표를 두 스레드가 함께 고치지 않게 하려는 것이다.

const RING := preload("res://assets/title/icon-ring.png")
const TURN := 2.2   # 한 바퀴 도는 시간(초)
const SIZE := 78.0  # 높이 720의 화면에서의 크기. 그림의 둘레에 빛이 번질 자리가 있어 고리는 이보다 작다
const EDGE := Vector2(46.0, 40.0) # 오른쪽과 아래에서 떨어진 거리
const FADE := 0.35

var on := false   # 안드로이드가 돌리고 있다
var why := ""     # 띄우지 못한 까닭
var _act
var _box
var _view
var _place
var _spin
var _in
var _out

# 켜는 시간의 기록: [이름, 앱의 엔진이 켜진 뒤 지난 ms]. "디버그"를 펴면 화면 위에 보인다 (main.gd의 boot_note)
var marks := []
func mark(name: String) -> void:
	marks.append([name, Time.get_ticks_msec()])

# 폰이 저장해 둔, 준비한 셰이더의 양. 두 번째로 켤 때부터 이것을 읽어 빨리 켠다
var saved := ""
var keep := ShaderKeep.new() # 엔진이 그 파일을 덮어쓰지 못하게 지킨다 (shader_keep.gd)
func _saved() -> String:
	return "저장된 셰이더 %.1f MB" % (keep.size0 / 1048576.0)

func _notification(what: int) -> void:
	if what in [NOTIFICATION_APPLICATION_PAUSED, NOTIFICATION_APPLICATION_FOCUS_OUT]: keep.leave()
	elif what in [NOTIFICATION_APPLICATION_RESUMED, NOTIFICATION_APPLICATION_FOCUS_IN]: keep.back()

# 놀이로 들어간 뒤 12초 동안 가장 길었던 장 셋: [ms, 들어간 뒤 지난 초]
var slow := []
var _since := -1.0
var _last := 0
func watch() -> void:
	slow = []
	_since = 0.0
	_last = Time.get_ticks_usec()

func _process(_dt: float) -> void:
	if _since < 0.0: return
	var now := Time.get_ticks_usec()
	var ms := (now - _last) / 1000.0
	_last = now
	_since += ms / 1000.0
	slow.append([ms, _since])
	slow.sort_custom(func(a, b): return a[0] > b[0])
	slow.resize(mini(slow.size(), 3))
	if _since > 12.0: _since = -1.0

# 켤 때마다의 시간과 그때 저장되어 있던 셰이더의 양을 다섯 번까지 남긴다. 캐시가 듣는지는 여러 번을 견줘야 보인다
const HISTORY := "user://boots.cfg"
var first := false # 설치하고 처음 켰다
var past := ""
func remember() -> void:
	print("BOOT ", note().replace("\n", " "))
	if not OS.has_feature("android"): return
	var c := ConfigFile.new()
	c.load(HISTORY)
	var l: Array = c.get_value("boot", "list", [])
	var ver := str(ProjectSettings.get_setting("application/config/version")).get_slice(" ", 0).get_slice(".", 2)
	l.append("%s판 %.0f초(%s)" % [ver, marks[-1][1] / 1000.0, saved.get_slice(" ", 2) + "MB"])
	l = l.slice(-5)
	c.set_value("boot", "list", l)
	keep.took = marks[-1][1] / 1000.0
	if keep.mode == ShaderKeep.BUILD: c.set_value("boot", "cold", keep.took)
	c.save(HISTORY)
	past = ", ".join(l)

func note() -> String:
	var l := []
	var was := 0
	for m in marks:
		l.append("%s %.1f" % [m[0], (m[1] - was) / 1000.0])
		was = m[1]
		if l.size() == 6: l.append("\n") # 한 줄에 다 들어가지 않는다
	var s := "켜기 %.1f초 (%s)" % [was / 1000.0, ", ".join(l).replace(", \n, ", ",\n")]
	if not slow.is_empty(): s += "\n시작 뒤 긴 장: " + ", ".join(slow.map(func(q): return "%.0f ms(%.1f초)" % q))
	if past != "": s += "\n켤 때마다: " + past
	return s

# 메시만 꺼내 쓰고 버리는 모델. 켜는 동안에는 바로 지우지 않고 모아 두었다가 앱을 끌 때 지운다. 엔진은 메시가 든 마디를 지우기 전에,
# 뒤에서 준비하던 셰이더가 모두 끝나기를 기다린다. 아직 보이지 않는 것까지 기다리느라 S24+에서 4초쯤 멈췄다 (0.1.221의 기록)
var loading := false
var _bin: Array[Node] = []
func toss(n: Node) -> void:
	if loading: _bin.append(n)
	else: n.free()

func _exit_tree() -> void:
	for n in _bin: n.free()
	_bin.clear()

func _init() -> void:
	mark("엔진")
	if OS.has_feature("android"):
		var c := ConfigFile.new()
		first = c.load(HISTORY) != OK
		keep.cold = float(c.get_value("boot", "cold", 0.0))
		keep.start(first)
	saved = _saved()
	show_ring() # 주 장면을 읽기 전이다. 읽는 1초 동안에도 돌게 한다

func show_ring() -> void:
	if on: return
	why = _make()
	if why != "": return
	on = true
	_run(_attach)

# 붙이라고 맡긴 뒤 정말 화면에 떴는지 본다. 뜬 적이 없으면 떼어 내고 boot_ui.gd가 직접 돌리게 한다.
# 떼지 않으면, 늦게 붙은 고리가 지워지지 않고 놀이의 화면에 남는다
func check() -> void:
	if on and not _view.isShown():
		on = false
		why = "붙이지 못함"
		_run(_detach)

func hide_ring() -> void:
	if not on: return
	on = false
	_run(_fade)
	await get_tree().create_timer(FADE + 0.1).timeout
	_run(_detach)

func _run(f: Callable) -> void:
	_act.runOnUiThread(Engine.get_singleton("AndroidRuntime").createRunnableFromGodotCallable(f))

func _make() -> String:
	if not Engine.has_singleton("AndroidRuntime"): return "안드로이드가 아님"
	_act = Engine.get_singleton("AndroidRuntime").getActivity()
	if _act == null: return "activity가 없음"
	var c := {}
	for n in ["android.graphics.BitmapFactory", "android.widget.ImageView", "android.widget.FrameLayout", "android.widget.FrameLayout$LayoutParams",
			"android.view.animation.RotateAnimation", "android.view.animation.AlphaAnimation", "android.view.animation.LinearInterpolator"]:
		c[n.get_slice(".", n.get_slice_count(".") - 1)] = JavaClassWrapper.wrap(n)
	for n in c: if c[n] == null: return "%s를 찾지 못함" % n
	var png := RING.get_image().save_png_to_buffer()
	var bmp = c.BitmapFactory.decodeByteArray(png, 0, png.size())
	if bmp == null: return "그림을 읽지 못함"
	_view = c.ImageView.ImageView(_act)
	_box = c.FrameLayout.FrameLayout(_act)
	if _view == null or _box == null: return "뷰를 만들지 못함"
	_view.setImageBitmap(bmp)
	var win := DisplayServer.window_get_size()
	var h := mini(win.x, win.y)
	if h < 100: h = mini(DisplayServer.screen_get_size().x, DisplayServer.screen_get_size().y)
	var k := h / 720.0
	var side := int(SIZE * k)
	var lp: JavaClass = c["FrameLayout$LayoutParams"]
	var inner = lp.call("FrameLayout$LayoutParams", side, side, 80 | 5) # 아래, 오른쪽
	_place = lp.call("FrameLayout$LayoutParams", -1, -1) # 화면 가득
	if inner == null or _place == null: return "자리를 만들지 못함"
	inner.setMargins(0, 0, int(EDGE.x * k), int(EDGE.y * k))
	_box.addView(_view, inner)
	_box.setClickable(false)
	_spin = c.RotateAnimation.RotateAnimation(0.0, 360.0, 1, 0.5, 1, 0.5) # 1: 자기 크기에 대한 몫
	_in = c.AlphaAnimation.AlphaAnimation(0.0, 1.0)
	_out = c.AlphaAnimation.AlphaAnimation(1.0, 0.0)
	var even = c.LinearInterpolator.LinearInterpolator()
	if _spin == null or _in == null or _out == null or even == null: return "움직임을 만들지 못함"
	_spin.setDuration(int(TURN * 1000.0))
	_spin.setRepeatCount(-1)
	_spin.setInterpolator(even)
	_in.setDuration(400)
	_out.setDuration(int(FADE * 1000.0))
	_out.setFillAfter(true)
	return ""

func _attach() -> void:
	if not on: return # 붙이기 전에 그만두었다
	_act.addContentView(_box, _place)
	_box.startAnimation(_in)
	_view.startAnimation(_spin)

func _fade() -> void:
	_box.startAnimation(_out)

func _detach() -> void:
	_view.clearAnimation()
	_box.removeAllViews()
	_box.setVisibility(8) # GONE
