class_name BootUI
extends CanvasLayer
# 켤 때의 로딩 화면 (#100). 엔진이 띄운 그림(project.godot의 boot_splash)과 같은 색과 자리에 로고를 이어서 그리고, 오른쪽 아래에서
# 작은 방패를 돌린다(사용자가 정함: "로고 화면 오른쪽 하단 귀퉁이에 작은 아이콘을 두고 로딩하는 동안 뱅글뱅글 돌아가게"). 방패의 모양과
# 빠르기는 Claude가 정한 결정이다. 농장을 만드는 쪽(world.gd의 breathe)이 사이사이 화면을 그려 주어야 돌아간다.

const BG := Color(0.035, 0.043, 0.059) # project.godot의 boot_splash/bg_color
const SPLASH := preload("res://assets/title/splash.png")
const SHIELD := preload("res://assets/title/icon-shield.png")
const TURN := 2.4 # 한 바퀴 도는 시간(초)
const SIZE := 62.0
const FADE := 0.35

var root := Control.new()
var pic := TextureRect.new()
var icon := TextureRect.new()
var gone := -1.0
var spun := 0.0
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
	icon.texture = SHIELD
	icon.expand_mode = TextureRect.EXPAND_IGNORE_SIZE
	icon.size = Vector2.ONE * SIZE
	icon.pivot_offset = icon.size * 0.5
	icon.modulate.a = 0.0
	root.add_child(icon)
	var place := func() -> void:
		# 엔진은 그림을 늘리지 않고 화면의 점 하나에 하나씩 놓는다. 같은 크기로 놓아야 넘어올 때 튀지 않는다
		var k := get_viewport().get_screen_transform().get_scale().x
		pic.size = SPLASH.get_size() / k
		pic.position = (root.size - pic.size) * 0.5
		icon.position = root.size - icon.size - Vector2(60.0, 56.0)
	root.resized.connect(place)
	place.call()

func _process(dt: float) -> void:
	frames += 1
	if frames > 2: worst = maxf(worst, dt * 1000.0)
	# 무거운 장 뒤에 한꺼번에 많이 돌아 튀지 않게, 한 장에 도는 양을 묶는다
	spun += minf(dt, 0.05)
	icon.rotation = spun / TURN * TAU
	icon.modulate.a = minf(spun / 0.4, 1.0) * 0.85
	if gone < 0.0: return
	gone += dt
	var k := 1.0 - smoothstep(0.0, FADE, gone)
	pic.modulate.a = k
	icon.modulate.a *= k
	if gone >= FADE: queue_free()

# 메인 화면이 준비되면 부른다: 서서히 사라진다
func leave() -> void:
	if gone < 0.0:
		gone = 0.0
		root.mouse_filter = Control.MOUSE_FILTER_IGNORE
