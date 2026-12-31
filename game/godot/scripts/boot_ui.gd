class_name BootUI
extends CanvasLayer
# 켤 때의 로딩 화면 (#100). 엔진이 띄운 그림(project.godot의 boot_splash)과 같은 색과 자리에 로고를 이어서 그린다. 오른쪽 아래에서 도는
# 고리(사용자가 정함)는 폰에서는 spinner.gd가 안드로이드에게 맡기고, 폰이 아니거나 맡기지 못했을 때에만 여기서 직접 돌린다.

const BG := Color(0.035, 0.043, 0.059) # project.godot의 boot_splash/bg_color
const SPLASH := preload("res://assets/title/splash.png")
const FADE := 0.35
# 셰이더를 새로 만드느라 오래 걸릴 때만 고리의 왼쪽에 까닭을 적는다 (사용자가 정함, 글도). 처음 설치했을 때와, 앱이나 드라이버가
# 바뀌어 저장해 둔 것이 낡았을 때다. 평소처럼 4초쯤에 켜질 때에는 띄우지 않는다
const SAY := "셰이더를 준비 중입니다"
const SAY_MORE := "처음 실행" # 정말 처음일 때만. 드라이버가 바뀌어 다시 만들 때에는 윗줄만 띄운다
const LATE := 9000 # 새로 만드는 줄 몰랐더라도 이만큼(ms) 지났으면 띄운다

var root := Control.new()
var pic := TextureRect.new()
var icon := TextureRect.new()
var say := VBoxContainer.new()
var gone := -1.0
var handed := false # 안드로이드가 돌렸다. 사라지는 동안 여기서 다시 그리지 않는다
var spun := 0.0
var _checked := false
var frames := 0   # 로딩하는 동안 그린 장수와 가장 긴 장(ms). 재기와 시험이 읽는다
var worst := 0.0

func _ready() -> void:
	layer = 50
	root.mouse_filter = Control.MOUSE_FILTER_STOP
	add_child(root)
	root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	var back := ColorRect.new()
	back.color = BG
	root.add_child(back)
	back.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	back.mouse_filter = Control.MOUSE_FILTER_IGNORE
	pic.texture = SPLASH
	pic.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	root.add_child(pic)
	icon.texture = Spinner.RING
	icon.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	icon.size = Vector2.ONE * Spinner.SIZE
	icon.pivot_offset = icon.size * 0.5
	icon.modulate.a = 0.0
	root.add_child(icon)
	say.alignment = BoxContainer.ALIGNMENT_CENTER
	say.add_theme_constant_override("separation", 0)
	say.visible = false
	for q in [[SAY, 24, 0.92], [SAY_MORE, 19, 0.55]]:
		var l := Label.new()
		l.text = q[0]
		l.horizontal_alignment = HORIZONTAL_ALIGNMENT_RIGHT
		l.add_theme_font_override("font", preload("res://assets/font/IBMPlexSansKR-Regular.ttf"))
		l.add_theme_font_size_override("font_size", q[1])
		l.add_theme_color_override("font_color", Color(0.86, 0.89, 0.93, q[2]))
		l.visible = q[0] == SAY or Spinner.first or "--say=1" in OS.get_cmdline_user_args()
		say.add_child(l)
	root.add_child(say)
	var place := func() -> void:
		# 엔진은 그림을 늘리지 않고 화면의 점 하나에 하나씩 놓는다. 같은 크기로 놓아야 넘어올 때 튀지 않는다
		var k := get_viewport().get_screen_transform().get_scale().x
		pic.size = SPLASH.get_size() / k
		pic.position = (root.size - pic.size) * 0.5
		icon.position = root.size - icon.size - Spinner.EDGE
		say.size = Vector2(520.0, icon.size.y)
		say.position = icon.position - Vector2(say.size.x + 12.0, 0.0)
	root.resized.connect(place)
	place.call()

func _process(dt: float) -> void:
	frames += 1
	if frames > 2: worst = maxf(worst, dt * 1000.0)
	# 무거운 장 뒤에 한꺼번에 많이 돌아 튀지 않게, 한 장에 도는 양을 묶는다
	spun += minf(dt, 0.05)
	if spun > 1.5 and not _checked:
		_checked = true
		Spinner.check()
	icon.rotation = spun / Spinner.TURN * TAU
	icon.modulate.a = 0.0 if Spinner.on or handed else minf(spun / 0.4, 1.0)
	if gone < 0.0 and not say.visible: say.visible = Spinner.keep.mode == ShaderKeep.BUILD or Time.get_ticks_msec() > LATE or "--say=1" in OS.get_cmdline_user_args()
	if gone < 0.0: return
	gone += dt
	var k := 1.0 - smoothstep(0.0, FADE, gone)
	pic.modulate.a = k
	say.modulate.a = k
	icon.modulate.a *= k
	if gone >= FADE: queue_free()

# 메인 화면이 준비되면 부른다: 서서히 사라진다
func leave() -> void:
	if gone < 0.0:
		gone = 0.0
		handed = Spinner.on
		Spinner.hide_ring()
		root.mouse_filter = Control.MOUSE_FILTER_IGNORE
