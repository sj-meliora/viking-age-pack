class_name Shutter
extends Control
# 사진을 찍는 효과 (사용자가 정함, 2026-12-31): 화면이 하얗게 번쩍인 뒤, 방금 찍은 사진이 사진기 버튼 아래에 작게 떴다가 사라진다. (모양과 수치는 Claude가 정한 결정)
# 버튼을 숨긴 한 장이 깜박임으로 보이지 않게, 플래시가 그 다음 장부터 덮는다

const FLASH := 0.42   # 플래시가 사라지는 시간(초)
const BRIGHT := Vector2(0.55, 0.85) # 가장 밝을 때의 짙기: 밤과 낮. 밤에는 눈이 부시지 않게 줄인다
const HOLD := 2.0     # 작은 사진이 머무는 시간(초)
const WIDE := 168.0   # 작은 사진의 폭. 위의 두 버튼을 합한 폭과 같다

var t := 99.0
var bright := 0.0
var pic: Texture2D = null
var pic_t := 99.0
var said := ""        # 저장이 정말 끝났을 때만 적는다

func _ready() -> void:
	mouse_filter = MOUSE_FILTER_IGNORE
	set_anchors_and_offsets_preset(PRESET_FULL_RECT)
	set_process(false)

func flash(day: float) -> void:
	t = 0.0
	bright = lerpf(BRIGHT.x, BRIGHT.y, clampf(day, 0.0, 1.0))
	pic = null
	said = ""
	set_process(true)
	queue_redraw()

func show_picture(small: Image) -> void:
	pic = ImageTexture.create_from_image(small)
	pic_t = 0.0
	set_process(true)

func done(text: String) -> void:
	said = text
	pic_t = minf(pic_t, HOLD * 0.5) # 저장이 늦게 끝나도 글을 읽을 틈을 준다

func _process(dt: float) -> void:
	t += minf(dt, 0.05)
	pic_t += minf(dt, 0.05)
	if t >= FLASH and (pic == null or pic_t > HOLD + 0.3):
		pic = null
		set_process(false)
	queue_redraw()

func _draw() -> void:
	if pic != null:
		var a := smoothstep(0.0, 0.18, pic_t) * (1.0 - smoothstep(HOLD, HOLD + 0.3, pic_t))
		var k := lerpf(1.18, 1.0, 1.0 - pow(1.0 - clampf(pic_t / 0.28, 0.0, 1.0), 3.0))
		var s := Vector2(WIDE, WIDE * pic.get_height() / pic.get_width())
		var r := Rect2(Vector2(size.x - 18.0 - WIDE, 98.0), s)
		r = Rect2(r.get_center() - s * k * 0.5, s * k)
		draw_rect(r.grow(5.0), Color(Look.INK, 0.28 * a))
		draw_rect(r.grow(2.0), Color(1, 1, 1, 0.92 * a))
		draw_texture_rect(pic, r, false, Color(1, 1, 1, a))
		if said != "":
			var f := get_theme_default_font()
			var at := Vector2(size.x - 18.0 - f.get_string_size(said, HORIZONTAL_ALIGNMENT_LEFT, -1, 19).x, 98.0 + s.y + 30.0)
			draw_string_outline(f, at, said, HORIZONTAL_ALIGNMENT_LEFT, -1, 19, 7, Color(Look.INK, 0.5 * a))
			draw_string(f, at, said, HORIZONTAL_ALIGNMENT_LEFT, -1, 19, Color(1, 1, 1, 0.95 * a))
	if t < FLASH: draw_rect(Rect2(Vector2.ZERO, size), Color(1, 1, 1, bright * pow(1.0 - t / FLASH, 1.8)))
